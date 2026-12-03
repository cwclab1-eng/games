# -*- coding: utf-8 -*-
"""시험용 MQTT-over-WebSocket 중계 서버 (표준 라이브러리만 사용)

이 작업 환경은 바깥 공개 MQTT 브로커(demo.tbmq.io·EMQX·HiveMQ·Mosquitto)로
나가는 길이 막혀 있다. 그래서 포털의 공용 저장(보존 메시지) 경로를 실브라우저로
확인하려고, 게임·포털이 쓰는 ws 중계 경로만 그대로 두고 브로커를 로컬로 바꿔 끼운다.

지원: CONNECT/CONNACK, SUBSCRIBE/SUBACK(+보존 메시지 전달), PUBLISH(QoS0, retain),
      PINGREQ/PINGRESP, UNSUBSCRIBE/UNSUBACK, DISCONNECT.
구독 필터는 '+' 와 '#' 를 지원한다( portal_presence 가 `…/bg/#` 로 구독한다 ).
"""
import base64, hashlib, socket, struct, threading

GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11'


def _handshake(conn):
    buf = b''
    while b'\r\n\r\n' not in buf:
        chunk = conn.recv(4096)
        if not chunk:
            return None
        buf += chunk
    head = buf.split(b'\r\n\r\n')[0].decode('latin-1')
    key = None
    for line in head.split('\r\n'):
        if line.lower().startswith('sec-websocket-key:'):
            key = line.split(':', 1)[1].strip()
    if not key:
        return None
    acc = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
    resp = ('HTTP/1.1 101 Switching Protocols\r\n'
            'Upgrade: websocket\r\nConnection: Upgrade\r\n'
            'Sec-WebSocket-Accept: ' + acc + '\r\n'
            'Sec-WebSocket-Protocol: mqtt\r\n\r\n')
    conn.sendall(resp.encode())
    return buf.split(b'\r\n\r\n', 1)[1]


def _recv_exact(conn, n, pre=b''):
    data = pre
    while len(data) < n:
        chunk = conn.recv(n - len(data))
        if not chunk:
            raise ConnectionError('closed')
        data += chunk
    return data[:n], data[n:]


def _read_frame(conn, pre=b''):
    hdr, rest = _recv_exact(conn, 2, pre)
    b1, b2 = hdr[0], hdr[1]
    opcode = b1 & 0x0f
    masked = b2 & 0x80
    ln = b2 & 0x7f
    if ln == 126:
        ext, rest = _recv_exact(conn, 2, rest)
        ln = struct.unpack('>H', ext)[0]
    elif ln == 127:
        ext, rest = _recv_exact(conn, 8, rest)
        ln = struct.unpack('>Q', ext)[0]
    mask = b''
    if masked:
        mask, rest = _recv_exact(conn, 4, rest)
    payload, rest = _recv_exact(conn, ln, rest)
    if masked:
        payload = bytes(payload[i] ^ mask[i % 4] for i in range(len(payload)))
    return opcode, payload, rest


def _frame(payload, opcode=2):
    n = len(payload)
    if n < 126:
        head = bytes([0x80 | opcode, n])
    elif n < 65536:
        head = bytes([0x80 | opcode, 126]) + struct.pack('>H', n)
    else:
        head = bytes([0x80 | opcode, 127]) + struct.pack('>Q', n)
    return head + payload


def _varint(n):
    out = b''
    while True:
        d = n % 128
        n //= 128
        out += bytes([d | (0x80 if n else 0)])
        if not n:
            return out


def _mqtt(pkt_type, flags, body):
    return bytes([(pkt_type << 4) | flags]) + _varint(len(body)) + body


def topic_match(flt, topic):
    f = flt.split('/')
    t = topic.split('/')
    i = 0
    while i < len(f):
        if f[i] == '#':
            return True
        if i >= len(t):
            return False
        if f[i] != '+' and f[i] != t[i]:
            return False
        i += 1
    return i == len(t)


class Broker:
    def __init__(self):
        self.lock = threading.Lock()
        self.clients = []          # [{sock, subs:set()}]
        self.retained = {}         # topic -> payload
        self.log = []

    def _publish_out(self, client, topic, payload, retain=0):
        body = struct.pack('>H', len(topic)) + topic.encode() + payload
        try:
            client['sock'].sendall(_frame(_mqtt(3, retain, body)))
        except Exception:
            pass

    def _fanout(self, topic, payload, sender, retain=0):
        with self.lock:
            targets = [c for c in self.clients
                       if c is not sender and any(topic_match(f, topic) for f in c['subs'])]
        for c in targets:
            self._publish_out(c, topic, payload, retain)

    def handle(self, conn):
        try:
            pre = _handshake(conn)
            if pre is None:
                return
            client = {'sock': conn, 'subs': set()}
            with self.lock:
                self.clients.append(client)
            rest = pre
            while True:
                if rest:
                    # 이미 읽어 둔 바이트가 있으면 그대로 이어 쓴다
                    op, payload, tail = _read_frame(conn, rest)
                    rest = b''
                else:
                    op, payload, tail = _read_frame(conn)
                if op == 8:
                    break
                if op == 9:
                    conn.sendall(_frame(payload, 10))
                    continue
                if op not in (1, 2):
                    continue
                ptype = payload[0] >> 4
                flags = payload[0] & 0x0f
                body = payload[1:]
                # 남은 길이(varint) 건너뛰기
                mult, val, i = 1, 0, 0
                while i < len(body):
                    b = body[i]
                    val += (b & 127) * mult
                    mult *= 128
                    i += 1
                    if not (b & 0x80):
                        break
                body = body[i:]
                if ptype == 1:                              # CONNECT
                    conn.sendall(_frame(_mqtt(2, 0, b'\x00\x00')))
                elif ptype == 8:                            # SUBSCRIBE
                    pid = body[0:2]
                    j = 2
                    subs = []
                    while j < len(body):
                        tl = struct.unpack('>H', body[j:j + 2])[0]
                        flt = body[j + 2:j + 2 + tl].decode()
                        j += 2 + tl + 1
                        subs.append(flt)
                    with self.lock:
                        client['subs'].update(subs)
                        snap = [(t, p) for t, p in self.retained.items()
                                if any(topic_match(f, t) for f in subs)]
                    conn.sendall(_frame(_mqtt(9, 0, pid + bytes([0] * len(subs)))))
                    for t, p in snap:
                        self._publish_out(client, t, p, 1)
                    self.log.append(('sub', subs))
                elif ptype == 10:                           # UNSUBSCRIBE
                    pid = body[0:2]
                    j = 2
                    while j < len(body):
                        tl = struct.unpack('>H', body[j:j + 2])[0]
                        flt = body[j + 2:j + 2 + tl].decode()
                        j += 2 + tl + 1
                        client['subs'].discard(flt)
                    conn.sendall(_frame(_mqtt(11, 0, pid)))
                elif ptype == 3:                            # PUBLISH (QoS0)
                    tl = struct.unpack('>H', body[0:2])[0]
                    topic = body[2:2 + tl].decode()
                    pl = body[2 + tl:]
                    retain = flags & 1
                    if retain:
                        with self.lock:
                            if pl:
                                self.retained[topic] = pl
                            else:
                                self.retained.pop(topic, None)
                    self._fanout(topic, pl, client, 0)
                elif ptype == 12:                           # PINGREQ
                    conn.sendall(_frame(_mqtt(13, 0, b'')))
                elif ptype == 14:                           # DISCONNECT
                    break
        except Exception:
            pass
        finally:
            with self.lock:
                for c in list(self.clients):
                    if c.get('sock') is conn:
                        self.clients.remove(c)
            try:
                conn.close()
            except Exception:
                pass


def serve(port=9026):
    broker = Broker()
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(('127.0.0.1', port))
    srv.listen(32)

    def loop():
        while True:
            try:
                conn, _ = srv.accept()
            except Exception:
                return
            threading.Thread(target=broker.handle, args=(conn,), daemon=True).start()

    threading.Thread(target=loop, daemon=True).start()
    broker.srv = srv
    return broker
