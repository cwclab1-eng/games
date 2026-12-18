/* ===== 한판 리듬 · net: 4자리 방 코드 · 공개 MQTT 브로커 4곳(WSS 443) · BroadcastChannel =====
   한판 장기·오목·한국사 낱말퍼즐에서 검증한 전송 구조를 리듬 관전 송출에 쓴다.

   · 1순위: WSS 중계(MQTT over WebSocket) — 각 폰이 브로커 4곳에 동시에 붙어
            같은 방 토픽(rhythm/v1/{CODE})으로 주고받는다. 한 곳이 막히거나 조용히
            끊겨도 다른 곳으로 계속 간다. 443 포트만 쓴다.
   · 2순위: BroadcastChannel — 같은 브라우저 탭끼리(테스트·폴백). ?test=bc

   방 안에는 플레이어(방장 h) 한 명과 관전자(w) 여럿.
   플레이어는 곡 메타·실시간 판정 프레임·결과를 보내고, 관전자는 아무것도 보내지 않고
   읽기만 한다(관전자가 몇 명이든 발행은 한 번).
   외부 라이브러리 없이 필요한 MQTT 패킷만 직접 만든다. */
(function (root) {
  'use strict';
  var OK = root.OK || (root.OK = {});

  var NET = {
    version: 1,
    topicBase: 'rhythm/v1/',
    bcPrefix: 'rhythm-v1-',
    alphabet: 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789',   // 0·O·1·I 제외 32자
    codeLen: 4,
    relay: {
      brokers: [
        { name: 'TBMQ', url: 'wss://demo.tbmq.io/mqtt', user: 'demo' },      // 443
        { name: 'EMQX', url: 'wss://broker.emqx.io:8084/mqtt' },
        { name: 'HiveMQ', url: 'wss://broker.hivemq.com:8884/mqtt' },
        { name: 'Mosquitto', url: 'wss://test.mosquitto.org:8081/mqtt' }
      ],
      connectMs: 7000,
      beatMs: 2000,
      deadMs: 16000,
      keepaliveS: 45,
      only: null
    }
  };

  /* 테스트용 유예 시간 단축 (?dead=3000) — 배포본에서는 아무도 쓰지 않는다 */
  try {
    var dm = /[?&]dead=(\d+)/.exec(location.search);
    if (dm) NET.relay.deadMs = Math.min(60000, Math.max(1200, +dm[1]));
  } catch (e) { }

  /* ── 방 코드 ─────────────────────────────────────────── */
  function netNewCode() {
    var s = '', buf = null;
    try {
      if (window.crypto && window.crypto.getRandomValues) {
        buf = new Uint32Array(NET.codeLen);
        window.crypto.getRandomValues(buf);
      }
    } catch (e) { buf = null; }
    for (var i = 0; i < NET.codeLen; i++) {
      var v = buf ? buf[i] : Math.floor(Math.random() * 4294967296);
      s += NET.alphabet.charAt(v % NET.alphabet.length);
    }
    return s;
  }

  function netNormalizeCode(v) {
    if (!v) return '';
    var up = String(v).toUpperCase(), out = '';
    for (var i = 0; i < up.length && out.length < NET.codeLen; i++) {
      var c = up.charAt(i);
      if (NET.alphabet.indexOf(c) >= 0) out += c;
    }
    return out;
  }

  function netRoomLink(code) {
    var base = location.href.split('#')[0].split('?')[0];
    return base + '?r=' + code;
  }

  function netUid() {
    var s = '', chars = 'abcdefghijklmnopqrstuvwxyz0123456789', buf = null;
    try {
      if (window.crypto && window.crypto.getRandomValues) {
        buf = new Uint32Array(12);
        window.crypto.getRandomValues(buf);
      }
    } catch (e) { buf = null; }
    for (var i = 0; i < 12; i++) {
      var v = buf ? buf[i] : Math.floor(Math.random() * 4294967296);
      s += chars.charAt(v % chars.length);
    }
    return s;
  }

  function netErr(type, cause) {
    var e = new Error(String(type));
    e.type = type;
    if (cause) e.cause = cause;
    return e;
  }

  /* ═════════════════════════════════════════════════════════
     전송 계층 1 — WSS 중계 (MQTT 3.1.1 over WebSocket)
     ═════════════════════════════════════════════════════════ */
  var NET_TXT = (typeof TextDecoder === 'function') ? new TextDecoder('utf-8') : null;

  function netBytes(s) {
    var enc = (typeof TextEncoder === 'function') ? new TextEncoder() : null;
    var arr = enc ? enc.encode(s) : (function () {
      var out = [], esc = unescape(encodeURIComponent(s));
      for (var i = 0; i < esc.length; i++) out.push(esc.charCodeAt(i));
      return out;
    })();
    return Array.prototype.slice.call(arr);
  }

  function netMqttStr(s) {
    var b = netBytes(s);
    return [b.length >> 8, b.length & 0xff].concat(b);
  }

  function netMqttLen(n) {
    var out = [];
    do {
      var d = n % 128;
      n = Math.floor(n / 128);
      if (n > 0) d |= 0x80;
      out.push(d);
    } while (n > 0);
    return out;
  }

  function netMqttPacket(type, flags, body) {
    var rl = netMqttLen(body.length);
    var out = new Uint8Array(1 + rl.length + body.length);
    out[0] = (type << 4) | (flags & 0x0f);
    out.set(rl, 1);
    out.set(body, 1 + rl.length);
    return out;
  }

  function MqttWs(opt) {
    this.url = opt.url;
    this.clientId = opt.clientId;
    this.username = opt.username || '';
    this.onPacket = opt.onPacket || function () {};
    this.onClose = opt.onClose || function () {};
    this.ws = null;
    this.buf = new Uint8Array(0);
    this.ready = false;
    this.wasReady = false;
    this._dead = false;
    this.pid = 1;
    this.waiters = {};
    this.kaTimer = null;
    this._connack = null;
  }

  MqttWs.prototype.connect = function (ms) {
    var self = this;
    var limit = ms || NET.relay.connectMs;
    return new Promise(function (resolve, reject) {
      var settled = false, timer = null;
      var fin = function (fn, v) {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        fn(v);
      };
      timer = setTimeout(function () {
        fin(reject, netErr('relay-timeout'));
        self.close();
      }, limit);
      var ws;
      try { ws = new WebSocket(self.url, 'mqtt'); }
      catch (e) { fin(reject, netErr('relay-blocked', e)); return; }
      self.ws = ws;
      try { ws.binaryType = 'arraybuffer'; } catch (e) {}
      self._connack = function (code) {
        if (code === 0) {
          self.ready = true;
          self.wasReady = true;
          fin(resolve, true);
          self._startKeepalive();
        } else {
          fin(reject, netErr('relay-refused'));
          self.close();
        }
      };
      ws.onopen = function () {
        try { ws.send(self._connectPacket()); }
        catch (e) { fin(reject, netErr('relay-send', e)); }
      };
      ws.onmessage = function (ev) { self._feed(ev.data); };
      ws.onerror = function () { fin(reject, netErr('relay-error')); };
      ws.onclose = function () {
        fin(reject, netErr('relay-closed'));
        self._down();
      };
    });
  };

  MqttWs.prototype._connectPacket = function () {
    var flags = 0x02 | (this.username ? 0x80 : 0);
    var body = [0, 4, 77, 81, 84, 84, 4, flags]
      .concat([(NET.relay.keepaliveS >> 8) & 0xff, NET.relay.keepaliveS & 0xff])
      .concat(netMqttStr(this.clientId));
    if (this.username) Array.prototype.push.apply(body, netMqttStr(this.username));
    return netMqttPacket(1, 0, body);
  };

  MqttWs.prototype.subscribe = function (topic) {
    var self = this;
    return new Promise(function (resolve, reject) {
      if (!self.ready || !self.ws) { reject(netErr('relay-not-ready')); return; }
      var id = self.pid++;
      if (self.pid > 60000) self.pid = 1;
      self.waiters[id] = { resolve: resolve, reject: reject };
      var body = [id >> 8, id & 0xff].concat(netMqttStr(topic)).concat([0]);
      try { self.ws.send(netMqttPacket(8, 2, body)); }
      catch (e) { delete self.waiters[id]; reject(netErr('relay-send', e)); return; }
      setTimeout(function () {
        if (!self.waiters[id]) return;
        delete self.waiters[id];
        reject(netErr('relay-suback'));
      }, 6000);
    });
  };

  MqttWs.prototype.publish = function (topic, text) {
    if (!this.ready || !this.ws || this.ws.readyState !== 1) return false;
    var body = netMqttStr(topic).concat(netBytes(text));
    try { this.ws.send(netMqttPacket(3, 0, body)); return true; }
    catch (e) { return false; }
  };

  MqttWs.prototype._startKeepalive = function () {
    var self = this;
    this._stopKeepalive();
    this.kaTimer = setInterval(function () {
      if (!self.ready || !self.ws || self.ws.readyState !== 1) return;
      try { self.ws.send(new Uint8Array([0xc0, 0x00])); } catch (e) {}
    }, 20000);
  };

  MqttWs.prototype._stopKeepalive = function () {
    if (this.kaTimer) { clearInterval(this.kaTimer); this.kaTimer = null; }
  };

  MqttWs.prototype._feed = function (data) {
    var chunk;
    if (data && typeof data === 'string') chunk = netBytes(data);
    else if (data && data.byteLength != null) chunk = new Uint8Array(data);
    else return;
    if (this.buf.length) {
      var merged = new Uint8Array(this.buf.length + chunk.length);
      merged.set(this.buf, 0);
      merged.set(chunk, this.buf.length);
      this.buf = merged;
    } else {
      this.buf = chunk;
    }
    var off = 0;
    while (this.buf.length - off >= 2) {
      var mult = 1, len = 0, i = off + 1, ok = false;
      for (var k = 0; k < 4 && i < this.buf.length; k++) {
        var d = this.buf[i++];
        len += (d & 0x7f) * mult;
        mult *= 128;
        if ((d & 0x80) === 0) { ok = true; break; }
      }
      if (!ok || this.buf.length < i + len) break;
      var type = this.buf[off] >> 4;
      var body = this.buf.subarray(i, i + len);
      off = i + len;
      this._packet(type, body);
    }
    if (off > 0) this.buf = this.buf.slice(off);
  };

  MqttWs.prototype._packet = function (type, body) {
    if (type === 2) {                                  // CONNACK
      var code = body.length > 1 ? body[1] : 255;
      var f = this._connack;
      this._connack = null;
      if (f) f(code);
      return;
    }
    if (type === 9) {                                  // SUBACK
      var id = (body[0] << 8) | body[1];
      var w = this.waiters[id];
      if (!w) return;
      delete this.waiters[id];
      if (body[2] === 0x80) w.reject(netErr('relay-subfail'));
      else w.resolve(true);
      return;
    }
    if (type === 3) {                                  // PUBLISH (QoS 0)
      if (body.length < 2) return;
      var tl = (body[0] << 8) | body[1];
      if (body.length < 2 + tl) return;
      var topic = '', text = '';
      try {
        topic = NET_TXT ? NET_TXT.decode(body.subarray(2, 2 + tl))
          : decodeURIComponent(escape(String.fromCharCode.apply(null, body.subarray(2, 2 + tl))));
      } catch (e) { topic = ''; }
      try {
        text = NET_TXT ? NET_TXT.decode(body.subarray(2 + tl))
          : decodeURIComponent(escape(String.fromCharCode.apply(null, body.subarray(2 + tl))));
      } catch (e) { text = ''; }
      if (text) this.onPacket(topic, text);
    }
  };

  MqttWs.prototype._down = function () {
    var was = this.wasReady;
    this.ready = false;
    this._stopKeepalive();
    for (var k in this.waiters) {
      try { this.waiters[k].reject(netErr('relay-closed')); } catch (e) {}
    }
    this.waiters = {};
    if (was && !this._dead) this.onClose();
  };

  MqttWs.prototype.close = function () {
    this._dead = true;
    this.ready = false;
    this._stopKeepalive();
    try { if (this.ws) this.ws.close(); } catch (e) {}
    this.ws = null;
  };

  /* ═════════════════════════════════════════════════════════
     버스 — 여러 명이 같은 방 토픽으로 주고받는 통로
     ═════════════════════════════════════════════════════════ */
  function Bus(opt) {
    opt = opt || {};
    this.code = opt.code;
    this.sid = opt.sid || ('m' + netUid());
    this.role = opt.role === 'guest' ? 'guest' : (opt.role === 'watch' ? 'watch' : 'host');
    this.name = String(opt.name || '').slice(0, 12);
    this.forceBc = !!opt.forceBc;
    /* opt.topic — 로비처럼 정해진 주제를 함께 쓰는 버스(방 코드 대신 주제를 직접 준다) */
    this.topic = opt.topic || (NET.topicBase + this.code);
    this.mode = null;
    this.connected = false;
    this.clients = [];
    this.seq = 0;
    this.seen = {};
    this.seenN = 0;
    this.beatTimer = null;
    this.watchTimer = null;
    this.visBound = false;
    this.dead = false;
    this.busy = false;
    this.lastPeerAt = 0;
    this.peerSeen = {};
    this.onData = opt.onData || function () {};
    this.onPresence = opt.onPresence || function () {};
    this.onUp = opt.onUp || function () {};
    this.onDown = opt.onDown || function () {};
    this.bc = null;
  }

  Bus.prototype.open = function () {
    var self = this;
    if (this.forceBc) return this._openBc();
    return this._connectAll().then(function (any) {
      if (self.dead) return false;
      if (any) {
        self.mode = 'relay';
        self.connected = true;
        self._startTimers();
        self.beacon();
        self.onUp({ mode: 'relay' });
        return true;
      }
      return self._openBc();
    });
  };

  Bus.prototype._openBc = function () {
    var self = this;
    return new Promise(function (resolve, reject) {
      if (typeof window.BroadcastChannel !== 'function') { reject(netErr('no-bc')); return; }
      var ch;
      try { ch = new BroadcastChannel(NET.bcPrefix + self.code); }
      catch (e) { reject(netErr('no-bc', e)); return; }
      self.bc = ch;
      self.mode = 'bc';
      self.connected = true;
      ch.onmessage = function (ev) {
        var d = ev.data;
        self._onText(typeof d === 'string' ? d : JSON.stringify(d));
      };
      self._startTimers();
      self.beacon();
      self.onUp({ mode: 'bc' });
      resolve(true);
    });
  };

  Bus.prototype._idxs = function () {
    var out = [];
    for (var i = 0; i < NET.relay.brokers.length; i++) {
      if (NET.relay.only == null || NET.relay.only === i) out.push(i);
    }
    return out;
  };

  Bus.prototype._connectAll = function () {
    var self = this, idxs = this._idxs();
    if (!idxs.length) return Promise.resolve(false);
    return new Promise(function (resolve) {
      var left = idxs.length, done = false;
      var finish = function (v) { if (!done) { done = true; resolve(v); } };
      idxs.forEach(function (i) {
        self._connectOne(i).then(function () { finish(true); }, function () {})
          .then(function () { if (--left === 0) finish(false); });
      });
    });
  };

  Bus.prototype._connectOne = function (i) {
    var self = this, b = NET.relay.brokers[i], cur = this.clients[i];
    if (cur && cur.ready) return Promise.resolve(true);
    var mq = new MqttWs({
      url: b.url,
      username: b.user || '',
      clientId: 'rh1' + this.sid + i,
      onPacket: function (topic, text) { self._onText(text); },
      onClose: function () { self._onClientDown(i); }
    });
    this.clients[i] = { mq: mq, ready: false };
    return mq.connect(NET.relay.connectMs).then(function () {
      return mq.subscribe(self.topic);
    }).then(function () {
      if (self.clients[i]) self.clients[i].ready = true;
      self._beatOne(i);
      return true;
    }, function (e) {
      if (self.clients[i]) self.clients[i].ready = false;
      try { mq.close(); } catch (err) {}
      throw e;
    });
  };

  Bus.prototype._onText = function (text) {
    if (this.dead) return;
    var m = null;
    try { m = JSON.parse(text); } catch (e) { return; }
    if (!m || typeof m !== 'object') return;
    if (m.s === this.sid) return;                    // 내가 보낸 것
    if (m.k === 'h' || m.k === 'p' || m.k === 'w') {  // 존재 신호(방장·참가자·관전자)
      var now = Date.now();
      var was = !!this.peerSeen[m.s];
      this.peerSeen[m.s] = now;
      this.lastPeerAt = now;
      if (!was) this._beat();                        // 새로 온 사람에게 바로 내 존재를 알린다
      try { this.onPresence({ sid: m.s, kind: m.k, name: String(m.n || m.nick || '').slice(0, 12), nick: String(m.nick || m.n || '').slice(0, 12) }); } catch (e) {}
      return;
    }
    if (!m.d || typeof m.d !== 'object') return;
    if (typeof m.q === 'number') {
      var key = m.s + ':' + m.q;
      if (this.seen[key]) return;
      this.seen[key] = 1;
      if (++this.seenN > 500) { this.seen = {}; this.seenN = 0; }
    }
    this.lastPeerAt = Date.now();
    if (!this.peerSeen[m.s]) this._beat();
    this.peerSeen[m.s] = Date.now();
    try { this.onData(m.d, m.s); } catch (e) { if (root.console) console.error('[net] data', e); }
  };

  Bus.prototype._presence = function () {
    var k = this.role === 'host' ? 'h' : (this.role === 'watch' ? 'w' : 'p');
    /* nick — 관전자 하트비트에 실려 가는 닉네임(PortalPresence·프로필, 없으면 게스트) */
    return JSON.stringify({ s: this.sid, k: k, n: this.name, nick: this.name });
  };

  Bus.prototype._beatOne = function (i) {
    var c = this.clients[i];
    if (c && c.ready) c.mq.publish(this.topic, this._presence());
  };

  Bus.prototype._beat = function () { this.beacon(); };

  Bus.prototype.beacon = function () {
    if (this.dead) return;
    if (this.mode === 'bc') {
      if (this.bc) { try { this.bc.postMessage(this._presence()); } catch (e) {} }
      return;
    }
    for (var i = 0; i < this.clients.length; i++) this._beatOne(i);
  };

  Bus.prototype._startTimers = function () {
    var self = this;
    if (!this.beatTimer) {
      this.beatTimer = setInterval(function () { if (!self.dead) self.beacon(); }, NET.relay.beatMs);
    }
    if (!this.watchTimer) {
      this.watchTimer = setInterval(function () {
        if (self.dead || self.mode === 'bc') return;
        if (typeof document !== 'undefined' && document.hidden) { self.lastPeerAt = Date.now(); return; }
        var ready = 0;
        for (var i = 0; i < self.clients.length; i++) if (self.clients[i] && self.clients[i].ready) ready++;
        if (!ready) self._recover();
        var now = Date.now();
        for (var k in self.peerSeen) if (now - self.peerSeen[k] > NET.relay.deadMs) delete self.peerSeen[k];
      }, 1000);
    }
    this._bindVisibility();
  };

  Bus.prototype._bindVisibility = function () {
    if (this.visBound || typeof document === 'undefined') return;
    this.visBound = true;
    var self = this;
    document.addEventListener('visibilitychange', function () {
      if (self.dead || document.hidden) return;
      self.beacon();
      if (self.mode === 'relay') {
        var ready = 0;
        for (var i = 0; i < self.clients.length; i++) if (self.clients[i] && self.clients[i].ready) ready++;
        if (!ready) self._recover();
      }
    });
  };

  Bus.prototype._recover = function () {
    if (this.busy || this.dead || this.mode === 'bc') return;
    var self = this;
    this.busy = true;
    this._connectAll().then(function (any) {
      self.busy = false;
      if (!any || self.dead) return;
      self.connected = true;
      self._startTimers();
      self.beacon();
      self.onUp({ mode: self.mode });
    }, function () { self.busy = false; });
  };

  Bus.prototype._onClientDown = function (i) {
    var c = this.clients[i];
    if (c) c.ready = false;
    var ready = 0;
    for (var k = 0; k < this.clients.length; k++) if (this.clients[k] && this.clients[k].ready) ready++;
    if (!ready) {
      this.connected = false;
      this.onDown({});
      this._recover();
    }
  };

  Bus.prototype.send = function (obj) {
    if (this.dead) return false;
    var text = JSON.stringify({ s: this.sid, q: ++this.seq, d: obj });
    if (this.mode === 'bc') {
      try { this.bc.postMessage({ s: this.sid, q: this.seq, d: obj }); return true; } catch (e) { return false; }
    }
    var sent = 0;
    for (var i = 0; i < this.clients.length; i++) {
      var c = this.clients[i];
      if (c && c.ready && c.mq.publish(this.topic, text)) sent++;
    }
    return sent > 0;
  };

  Bus.prototype.reconnect = function () {
    if (this.dead) return false;
    if (this.mode === 'bc') { this.beacon(); return true; }
    var ready = 0;
    for (var i = 0; i < this.clients.length; i++) if (this.clients[i] && this.clients[i].ready) ready++;
    if (ready) { this.beacon(); return true; }
    this._recover();
    return true;
  };

  Bus.prototype.close = function () {
    this.dead = true;
    if (this.beatTimer) { clearInterval(this.beatTimer); this.beatTimer = null; }
    if (this.watchTimer) { clearInterval(this.watchTimer); this.watchTimer = null; }
    for (var i = 0; i < this.clients.length; i++) {
      var c = this.clients[i];
      if (c && c.mq) { try { c.mq.close(); } catch (e) {} }
    }
    this.clients = [];
    if (this.bc) { try { this.bc.close(); } catch (e) {} this.bc = null; }
    this.connected = false;
  };

  root.RHNET = {
    NET: NET,
    newCode: netNewCode,
    normalize: netNormalizeCode,
    roomLink: netRoomLink,
    uid: netUid,
    Bus: function (opt) { return new Bus(opt); },
    MqttWs: MqttWs
  };
})(typeof globalThis !== 'undefined' ? globalThis : this);
