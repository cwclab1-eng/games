/* =============================================================================
   gameZONE — 포털 공용 접속 표시 모듈 (portal_presence.js)
   -----------------------------------------------------------------------------
   포털(index.html)과 6종 게임 페이지가 함께 쓴다.

   · 회원 정보 : localStorage('gamezone.profile.v1') — 같은 주소(origin) 안의
                 포털·게임 페이지가 닉네임과 uid를 그대로 나눠 쓴다.
   · 통신      : 공개 MQTT 브로커 4곳(MQTT 3.1.1 over WSS, 443) + BroadcastChannel.
                 기존 게임들이 쓰는 방식과 같다. 외부 라이브러리는 쓰지 않는다.
   · 하트비트  : 3초마다 { uid, nick, loc, st, ts } 를 보낸다.
                 11초 넘게 소식이 없는 사람은 목록에서 뺀다(탭을 닫으면 즉시 bye).
   · 상태      : st='online'(로비·대기) / st='playing'(상대와 대전 중)
   · 초대      : 목록에서 사람을 눌러 [대전 신청] → 보낸 사람은 그 게임 방을 열고
                 (?r=코드&host=1), 받은 사람이 수락하면 같은 방으로 들어간다(?r=코드).
   ============================================================================= */
(function (root) {
  'use strict';
  if (root.PortalPresence && root.PortalPresence.__gz) return;

  var CFG = root.GZ_CFG || {};
  var GAME_ID = CFG.game || '';
  var IS_PORTAL = CFG.ui ? (CFG.ui === 'portal') : !GAME_ID;
  var QUIET = !!CFG.quiet;        /* 게임 페이지에서 닉네임 입력창·초대 UI 없이 접속 표시·관리자 배경만 쓸 때 */
  var LOC = GAME_ID || 'portal';

  var GAMES = {
    matgo: { name: '한판 맞고', icon: '🎴', host: true, watch: true },
    poker7: { name: '한판 7포커', icon: '🃏', host: true, watch: true },
    jigsaw: { name: '한판 직소', icon: '🧩', host: true },
    omok: { name: '한판 오목', icon: '⚫', host: true, watch: true },
    janggi: { name: '한판 장기', icon: '♟️', host: true, watch: true },
    crossword: { name: '한판 한국사 낱말퍼즐', icon: '📜', host: true, watch: true },
    rhythm: { name: '한판 리듬', icon: '🎵', solo: true, watch: true },
    ladder: { name: '한판 사다리', icon: '🪜', host: true },
    'block-duel': { name: '블록 듀얼', icon: '🧱', host: true },
    match3: { name: 'Match3 낙하형', icon: '💎', host: true },
    'match3-swap': { name: 'Match3 스왑형', icon: '💠', host: true },
    'slot777': { name: '한판 777 슬롯', icon: '🎰', solo: true },
    strike1945: { name: '한판 1945', icon: '✈️', host: true },
    shanghai: { name: '한판 상하이', icon: '🀄', solo: true },
    land: { name: '한판 땅따먹기', icon: '🗺️', solo: true },
    monitor: { name: '접속 모니터', icon: '📊', solo: true }
  };

  var LS_KEY = 'gamezone.profile.v1';
  var LS_ALERT = 'gamezone.inviteAlert.v1';
  var LS_REG = 'gamezone.nickreg.v1';
  var BEAT_MS = 3000;
  var DEAD_MS = 11000;
  var TOPIC = 'gamezone/v1/cwclab1/presence';
  /* 닉네임 명부 — 브로커에 보존(retained)되는 한 줄짜리 기록. 같은 닉네임을 두 사람이 쓰지 못하게 한다. */
  var NICK_TOPIC = 'gamezone/v1/cwclab1/nicks';
  /* 시험용 이름공간 — 주소에 ?pans=시험이름 을 주면 그 탭에서만 쓰는 주제로 바꿔
     실제 사용자들의 접속·닉네임 명부를 건드리지 않는다. */
  var NS = '';
  try {
    var nsm = /[?&]pans=([A-Za-z0-9]{1,12})/.exec(location.search);
    if (nsm) NS = '-' + nsm[1].toLowerCase();
    if (NS) { try { sessionStorage.setItem('gz.ns', NS); } catch (e) {} }
    else { try { NS = sessionStorage.getItem('gz.ns') || ''; } catch (e) { NS = ''; } }
  } catch (e) { NS = ''; }
  if (NS) { TOPIC += NS; NICK_TOPIC += NS; }
  var BROKERS = [
    { name: 'TBMQ', url: 'wss://demo.tbmq.io/mqtt', user: 'demo' },
    { name: 'EMQX', url: 'wss://broker.emqx.io:8084/mqtt' },
    { name: 'HiveMQ', url: 'wss://broker.hivemq.com:8884/mqtt' },
    { name: 'Mosquitto', url: 'wss://test.mosquitto.org:8081/mqtt' }
  ];
  var CODE_CHARS = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
  /* 테스트용: 주소에 ?gzbroker=0 처럼 하나만 지정하면 그 브로커만 쓴다(게임 자체의 ?broker= 와 섞이지 않게 이름을 따로 둔다) */
  var ONLY_BROKER = null;
  try {
    var bp = /[?&]gzbroker=(\d+)/.exec(location.search);
    if (bp) ONLY_BROKER = parseInt(bp[1], 10);
  } catch (e) { ONLY_BROKER = null; }

  /* ── 작은 도우미 ─────────────────────────────────────────── */
  function $(s, r) { return (r || document).querySelector(s); }
  function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function randCode(n) {
    var s = '', buf = null;
    try {
      if (root.crypto && root.crypto.getRandomValues) { buf = new Uint32Array(n); root.crypto.getRandomValues(buf); }
    } catch (e) { buf = null; }
    for (var i = 0; i < n; i++) {
      var v = buf ? buf[i] : Math.floor(Math.random() * 4294967296);
      s += CODE_CHARS.charAt(v % CODE_CHARS.length);
    }
    return s;
  }
  function randUid() { return 'u' + randCode(4).toLowerCase() + randCode(8).toLowerCase(); }
  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); return true; } catch (e) { return false; } }
  function lsDel(k) { try { localStorage.removeItem(k); } catch (e) {} }
  function jget(k) { var v = lsGet(k); if (!v) return null; try { return JSON.parse(v); } catch (e) { return null; } }
  function jset(k, o) { return lsSet(k, JSON.stringify(o)); }
  function visible(el) {
    if (!el) return false;
    if (el.classList && el.classList.contains('hidden')) return false;
    try {
      var st = getComputedStyle(el);
      if (st.display === 'none' || st.visibility === 'hidden' || st.opacity === '0') return false;
    } catch (e) {}
    return el.getClientRects().length > 0;
  }

  /* ── MQTT 3.1.1 over WebSocket (필요한 패킷만 직접 만든다) ───── */
  var TD = (typeof TextDecoder !== 'undefined') ? new TextDecoder('utf-8') : null;
  function utf8(s) {
    if (typeof TextEncoder !== 'undefined') return new TextEncoder().encode(s);
    var out = [], e = unescape(encodeURIComponent(s));
    for (var i = 0; i < e.length; i++) out.push(e.charCodeAt(i));
    return out;
  }
  function mqStr(s) { var b = utf8(s); return [b.length >> 8, b.length & 255].concat(Array.prototype.slice.call(b)); }
  function mqLen(n) { var o = []; do { var d = n % 128; n = Math.floor(n / 128); if (n > 0) d |= 128; o.push(d); } while (n > 0); return o; }
  function mqPkt(t, f, body) {
    var rl = mqLen(body.length), out = new Uint8Array(1 + rl.length + body.length);
    out[0] = (t << 4) | (f & 15); out.set(rl, 1); out.set(body, 1 + rl.length); return out;
  }

  function MqClient(opt) {
    this.opt = opt; this.ws = null; this.buf = new Uint8Array(0);
    this.ready = false; this.pid = 1; this.waiters = {}; this.ka = null; this.dead = false;
    /* 재접속은 이 클라이언트 혼자 관리한다 — 예약은 언제나 한 개, 시도도 한 번에 하나.
       2026-12-12 수정: 예전에는 접속 실패 때 onerror(거부)와 onclose(복구)가 각각 다시 붙어
       시도가 2배씩 늘었다. 브로커 한 곳이 막히면(휴대폰 통신망·방화벽) 1~2분 만에
       소켓 시도가 수백 개로 불어나 게임 화면이 얼어붙고 렌더러가 죽었다. */
    this.gen = 0; this.pending = false; this.retryT = null; this.tryN = 0; this.wake = false;
  }
  MqClient.prototype.connect = function () {
    var self = this, o = this.opt;
    if (self.dead) return Promise.reject(new Error('dead'));
    if (self.ready) return Promise.resolve(true);
    if (self.pending) return Promise.reject(new Error('pending'));
    self.pending = true;
    self.buf = new Uint8Array(0);      /* 새 소켓은 바이트 열을 처음부터 시작한다 */
    var gen = ++self.gen;
    return new Promise(function (resolve, reject) {
      var settled = false, ws;
      function fail(e) {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        if (gen === self.gen) self.pending = false;
        reject(e);
      }
      var timer = setTimeout(function () {
        try { ws && ws.close(); } catch (e) {}
        fail(new Error('timeout'));
      }, 7000);
      try { ws = new WebSocket(o.url, 'mqtt'); } catch (e) { fail(e); return; }
      self.ws = ws;
      try { ws.binaryType = 'arraybuffer'; } catch (e) {}
      ws.onopen = function () {
        if (gen !== self.gen) return;
        try {
          var flags = 2 | (o.user ? 0x80 : 0);
          var body = [0, 4, 77, 81, 84, 84, 4, flags, 0, 45].concat(mqStr(o.clientId));
          if (o.user) body = body.concat(mqStr(o.user));
          ws.send(mqPkt(1, 0, body));
        } catch (e) { fail(e); }
      };
      ws.onmessage = function (ev) { if (gen === self.gen) self.feed(ev.data); };
      ws.onerror = function () { fail(new Error('error')); };
      ws.onclose = function () {
        if (gen !== self.gen) return;                 /* 이미 버린 소켓의 늦은 이벤트는 무시 */
        var wasReady = self.ready;
        self.ready = false; self.stopKa();
        if (!settled) { fail(new Error('closed')); return; }
        self.pending = false;
        if (wasReady && !self.dead) self.schedule();  /* 붙어 있던 연결이 끊김 → 한 번만 예약 */
      };
      self._connack = function (code) {
        if (gen !== self.gen) return;
        if (code === 0) {
          settled = true; clearTimeout(timer);
          self.ready = true; self.pending = false; self.tryN = 0; self.wake = false;
          self.startKa(); resolve(true);
        } else {
          fail(new Error('refused' + code));
          try { ws.close(); } catch (e) {}
        }
      };
    });
  };
  /* 다시 붙을 때까지의 예약 — 한 번에 하나만, 1.5초→3→6→12→24→30초(상한)로 늘린다 */
  MqClient.prototype.schedule = function (delay) {
    var self = this;
    if (self.dead || self.retryT) return;
    var n = self.tryN++;
    var d = (delay != null) ? delay : Math.min(30000, 1500 * Math.pow(2, Math.min(n, 5)));
    d += Math.floor(Math.random() * 600);
    self.retryT = setTimeout(function () {
      self.retryT = null;
      if (self.dead) return;
      /* 화면이 꺼졌거나 다른 앱을 보고 있으면 쉬었다가 돌아왔을 때 한 번에 붙는다 */
      try { if (document.hidden) { self.wake = true; return; } } catch (e) {}
      Bus.up(self);
    }, d);
  };
  MqClient.prototype.subscribe = function (topic) {
    var self = this;
    return new Promise(function (resolve, reject) {
      if (!self.ready || !self.ws) return reject(new Error('not ready'));
      var id = self.pid++; if (self.pid > 60000) self.pid = 1;
      self.waiters[id] = { resolve: resolve, reject: reject };
      try { self.ws.send(mqPkt(8, 2, [id >> 8, id & 255].concat(mqStr(topic)).concat([0]))); }
      catch (e) { delete self.waiters[id]; return reject(e); }
      setTimeout(function () { if (self.waiters[id]) { delete self.waiters[id]; reject(new Error('suback')); } }, 7000);
    });
  };
  MqClient.prototype.publish = function (topic, text, retain) {
    if (!this.ready || !this.ws || this.ws.readyState !== 1) return false;
    try { this.ws.send(mqPkt(3, retain ? 1 : 0, mqStr(topic).concat(Array.prototype.slice.call(utf8(text))))); return true; }
    catch (e) { return false; }
  };
  MqClient.prototype.startKa = function () {
    var self = this; this.stopKa();
    this.ka = setInterval(function () {
      if (self.ready && self.ws && self.ws.readyState === 1) { try { self.ws.send(new Uint8Array([0xc0, 0])); } catch (e) {} }
    }, 22000);
  };
  MqClient.prototype.stopKa = function () { if (this.ka) { clearInterval(this.ka); this.ka = null; } };
  MqClient.prototype.feed = function (data) {
    var chunk;
    if (typeof data === 'string') chunk = new Uint8Array(utf8(data));
    else if (data && data.byteLength != null) chunk = new Uint8Array(data);
    else return;
    if (this.buf.length) {
      var m = new Uint8Array(this.buf.length + chunk.length);
      m.set(this.buf, 0); m.set(chunk, this.buf.length); this.buf = m;
    } else this.buf = chunk;
    var off = 0;
    while (this.buf.length - off >= 2) {
      var mult = 1, len = 0, i = off + 1, ok = false;
      for (var k = 0; k < 4 && i < this.buf.length; k++) {
        var d = this.buf[i++]; len += (d & 127) * mult; mult *= 128;
        if ((d & 128) === 0) { ok = true; break; }
      }
      if (!ok || this.buf.length < i + len) break;
      var type = this.buf[off] >> 4, body = this.buf.subarray(i, i + len);
      off = i + len; this.packet(type, body);
    }
    if (off > 0) this.buf = this.buf.slice(off);
  };
  MqClient.prototype.packet = function (type, body) {
    if (type === 2) { var c = body.length > 1 ? body[1] : 255, f = this._connack; this._connack = null; if (f) f(c); return; }
    if (type === 9) {
      var id = (body[0] << 8) | body[1], w = this.waiters[id]; if (!w) return;
      delete this.waiters[id];
      if (body[2] === 128) w.reject(new Error('subfail')); else w.resolve(true);
      return;
    }
    if (type === 3) {
      if (body.length < 2) return;
      var tl = (body[0] << 8) | body[1]; if (body.length < 2 + tl) return;
      var topic = '', text = '';
      try {
        topic = TD ? TD.decode(body.subarray(2, 2 + tl)) : decodeURIComponent(escape(String.fromCharCode.apply(null, body.subarray(2, 2 + tl))));
        text = TD ? TD.decode(body.subarray(2 + tl)) : decodeURIComponent(escape(String.fromCharCode.apply(null, body.subarray(2 + tl))));
      } catch (e) { return; }
      if (text && this.opt.onMsg) this.opt.onMsg(topic, text);
    }
  };
  MqClient.prototype.close = function () {
    this.dead = true; this.ready = false; this.pending = false; this.gen++;
    if (this.retryT) { clearTimeout(this.retryT); this.retryT = null; }
    this.stopKa();
    try { this.ws && this.ws.close(); } catch (e) {}
    this.ws = null;
  };

  /* ── 버스(브로커 4곳 + 같은 브라우저 탭) ─────────────────── */
  var Bus = {
    clients: [], started: false, bc: null, name: 'gamezone-presence-v1',
    topics: [TOPIC, NICK_TOPIC],     /* 구독하는 주제(portal_admin 도 여기에 더한다) */
    hands: [],                        /* { pattern, fn } */
    last: {},                         /* topic -> 마지막 메시지 문자열 */
    join: function () {
      var self = this;
      if (self.started) return; self.started = true;
      if (typeof BroadcastChannel === 'function') {
        try {
          self.bc = new BroadcastChannel(self.name);
          self.bc.onmessage = function (ev) { var d = ev.data; if (d && d.x) onText(d.x); };
        } catch (e) { self.bc = null; }
      }
      var only = ONLY_BROKER;
      self.clients = BROKERS.map(function (b, i) {
        if (only != null && only !== i) return null;
        var c = new MqClient({
          url: b.url, user: b.user || '',
          clientId: 'gz' + (ME ? ME.uid.slice(-5) : randCode(5)) + i + randCode(3),
          onMsg: function (topic, text) {
            if (topic === TOPIC) { onText(text); return; }
            self.route(topic, text);
          }
        });
        c.bi = i;
        self.up(c);
        return c;
      }).filter(Boolean);
      setTimeout(function () { publish('who'); }, 900);
      setInterval(function () { self.clients.forEach(function (c) { if (!c.ready) self.revive(c); }); }, 12000);
    },
    up: function (c) {
      var self = this;
      if (!c || c.dead || c.ready || c.pending) return;
      c.connect().then(function () {
        if (c.dead) return;
        self.topics.forEach(function (t) { c.subscribe(t).catch(function () {}); });
        self.flush();
      }, function () {
        if (!c.dead && !c.ready) c.schedule();     /* 실패는 이 한 갈래로만 다시 예약 */
      });
    },
    /* 주제 구독 + 받은 메시지 처리 — 보존(retained) 메시지는 구독 즉시 한 번 온다 */
    watch: function (pattern, fn) {
      if (!pattern || typeof fn !== 'function') return;
      var seen = false;
      for (var i = 0; i < this.hands.length; i++) {
        if (this.hands[i].pattern === pattern && this.hands[i].fn === fn) { seen = true; break; }
      }
      if (!seen) this.hands.push({ pattern: pattern, fn: fn });
      if (this.topics.indexOf(pattern) < 0) {
        this.topics.push(pattern);
        this.clients.forEach(function (c) { if (c.ready) c.subscribe(pattern).catch(function () {}); });
      }
      if (this.started === false) this.join();
      for (var k in this.last) {
        if (topicMatch(pattern, k)) { try { fn(this.last[k], k); } catch (e) {} }
      }
    },
    route: function (topic, text) {
      this.last[topic] = text;
      for (var i = 0; i < this.hands.length; i++) {
        if (!topicMatch(this.hands[i].pattern, topic)) continue;
        try { this.hands[i].fn(text, topic); } catch (e) {}
      }
    },
    publish: function (topic, obj, retain) {
      var text = typeof obj === 'string' ? obj : JSON.stringify(obj);
      var n = 0;
      this.clients.forEach(function (c) { if (c.ready && c.publish(topic, text, retain)) n++; });
      this.last[topic] = text;
      return n;
    },
    revive: function (c) {
      if (!c || c.dead || c.ready || c.pending || c.retryT) return;
      if (c.ws && c.ws.readyState === 1) return;   /* 아직 붙어 있는 소켓은 건드리지 않는다 */
      this.up(c);
    },
    wakeAll: function () {
      for (var i = 0; i < this.clients.length; i++) {
        var c = this.clients[i];
        if (!c) continue;
        if (c.wake) { c.wake = false; this.up(c); continue; }
        if (!c.ready && !c.pending && !c.retryT) c.schedule(300);
      }
    },
    pub: function (obj) {
      var text = JSON.stringify(obj);
      var n = 0;
      this.clients.forEach(function (c) { if (c.ready && c.publish(TOPIC, text)) n++; });
      if (this.bc) { try { this.bc.postMessage({ x: text }); n++; } catch (e) {} }
      return n;
    },
    queue: [],
    later: function (obj) { this.queue.push(obj); if (this.queue.length > 30) this.queue.shift(); },
    flush: function () { var q = this.queue; this.queue = []; for (var i = 0; i < q.length; i++) this.pub(q[i]); },
    ready: function () { return this.clients.filter(function (c) { return c.ready; }).length; }
  };

  function topicMatch(pattern, topic) {
    if (pattern === topic) return true;
    if (!pattern) return false;
    if (pattern.charAt(pattern.length - 1) === '#') return topic.indexOf(pattern.slice(0, -1)) === 0;
    var ps = pattern.split('/'), ts = topic.split('/');
    if (ps.length !== ts.length) return false;
    for (var i = 0; i < ps.length; i++) if (ps[i] !== '+' && ps[i] !== ts[i]) return false;
    return true;
  }

  /* ── 회원 정보 ──────────────────────────────────────────── */
  var ME = jget(LS_KEY);
  if (ME && (!ME.uid || !ME.nick)) ME = null;
  var STATUS = 'online';
  /* 지금 내가 들어가 있는 방 코드 — 대전 중일 때 하트비트에 실어 보낸다(포털 [👀 관전]) */
  var ROOM = '';
  var PEERS = {};       /* uid -> { uid, nick, loc, st, ts, seen } */
  var STATUS_LOCK = 0;  /* setStatus() 로 직접 지정한 시각 */

  function saveMe() { jset(LS_KEY, ME); }
  /* 닉네임이 바뀌었다고 알린다 — 관리자 권한(portal_admin)은 이 신호에 권한을 다시 판단한다.
     (예전처럼 1.5초마다 화면을 확인하지 않게) */
  function nickChanged() {
    try {
      root.dispatchEvent(new CustomEvent('gz-nick', { detail: { uid: ME && ME.uid, nick: ME && ME.nick } }));
    } catch (e) {}
  }
  function cleanNick(v) {
    return String(v == null ? '' : v).replace(/\s+/g, ' ').trim().slice(0, 10);
  }
  /* 비교용 이름 — 앞뒤 공백·연속 공백을 없애고 대소문자를 구분하지 않는다 */
  function normNick(v) { return cleanNick(v).replace(/\s+/g, ' ').toLowerCase(); }

  /* ── 닉네임 명부 (같은 닉네임 사용 금지) ─────────────────────
     { uid: { nick, ts } } — 가장 먼저 등록한 사람이 그 이름의 주인이다.
     명부는 MQTT 보존 메시지로 4개 브로커에 남아, 앱을 껐다 켜거나 다른 폰으로 접속해도 유지된다. */
  var REG = {};
  var REG_AT = 0;          /* 명부를 마지막으로 받은/보낸 시각 */
  var REG_READY = false;   /* 보존 명부를 한 번이라도 받았는가 */
  (function () {
    var c = jget(LS_REG);
    if (c && c.map && typeof c.map === 'object') {
      for (var u in c.map) {
        var e = c.map[u];
        if (e && e.nick) {
          REG[u] = { nick: cleanNick(e.nick), ts: Number(e.ts) || 0 };
          if (e.ph) REG[u].ph = String(e.ph);
        }
      }
    }
  })();
  function regSave() { try { jset(LS_REG, { map: REG, at: REG_AT }); } catch (e) {} }
  function regMerge(map) {
    if (!map || typeof map !== 'object') return false;
    var changed = false;
    for (var u in map) {
      var e = map[u];
      if (!e || !e.nick) continue;
      var ts = Number(e.ts) || 0;
      var cur = REG[u];
      if (!cur || ts > cur.ts) {
        REG[u] = { nick: cleanNick(e.nick), ts: ts };
        if (e.ph) REG[u].ph = String(e.ph);
        changed = true;
      } else if (e.ph && !cur.ph) {
        cur.ph = String(e.ph); changed = true;   /* 예전 명부에 비밀번호가 없던 계정 — 한 번 채워 둔다 */
      }
    }
    if (changed) regSave();
    return changed;
  }
  function regPublish() {
    REG_AT = Date.now();
    regSave();
    Bus.publish(NICK_TOPIC, { t: 'nicks', v: 1, at: REG_AT, map: REG }, true);
  }
  function regSet(uid, nick, ph) {
    if (!uid || !nick) return;
    var prev = REG[uid] || {};
    REG[uid] = { nick: cleanNick(nick), ts: Date.now() };
    if (ph) REG[uid].ph = String(ph);
    else if (prev.ph) REG[uid].ph = prev.ph;
    regPublish();
  }
  /* 이름으로 등록 계정 찾기 — 가장 먼저 등록한 사람 */
  function regByNick(nick, exceptUid) {
    var owner = nickOwner(nick, exceptUid);
    if (!owner) return null;
    return { uid: owner, entry: REG[owner] || null };
  }
  function hashPw(pw) {
    try {
      if (root.PortalAdmin && root.PortalAdmin.sha256) return root.PortalAdmin.sha256(String(pw == null ? '' : pw));
    } catch (e) {}
    return Promise.resolve('');
  }
  function regDel(uid) {
    if (!uid || !REG[uid]) return;
    delete REG[uid];
    regPublish();
  }
  /* 이 이름의 주인(다른 uid) — 없으면 ''. 가장 먼저 등록한 사람이 주인이다. */
  function nickOwner(nick, exceptUid) {
    var n = normNick(nick);
    if (!n) return '';
    var best = '', bestTs = Infinity;
    for (var u in REG) {
      if (u === exceptUid) continue;
      if (normNick(REG[u].nick) !== n) continue;
      if (REG[u].ts < bestTs) { bestTs = REG[u].ts; best = u; }
    }
    for (var k in PEERS) {                       /* 아직 명부에 안 올라온 접속자도 막는다 */
      if (k === exceptUid || k === best) continue;
      if (normNick(PEERS[k].nick) !== n) continue;
      if (!best) { best = k; bestTs = 0; }
    }
    return best;
  }
  function onNicks(text) {
    var m = null;
    try { m = JSON.parse(text); } catch (e) { return; }
    if (!m || m.t !== 'nicks' || !m.map) return;
    REG_READY = true;
    var at = Number(m.at) || 0;
    if (at >= REG_AT) {
      /* 전체 명부 스냅샷 — 지운 이름도 그대로 반영한다(관리자가 시험 닉네임을 지울 수 있게) */
      var next = {};
      for (var u in m.map) {
        var e = m.map[u];
        if (!e || !e.nick) continue;
        next[u] = { nick: cleanNick(e.nick), ts: Number(e.ts) || 0 };
        if (e.ph) next[u].ph = String(e.ph);
        else if (REG[u] && REG[u].ph && normNick(REG[u].nick) === normNick(next[u].nick)) next[u].ph = REG[u].ph;
      }
      /* 스냅샷을 만든 뒤에 이 기기에서 더한 이름(ts가 더 큼)은 살려 둔다 */
      for (var u2 in REG) {
        var mine = REG[u2];
        if (mine && !next[u2] && (mine.ts || 0) > at) next[u2] = mine;
      }
      REG = next;
      REG_AT = at;
      regSave();
    } else {
      REG_AT = Math.max(REG_AT, at);
      regMerge(m.map);
    }
    /* 내가 아직 명부에 없으면(이 기기 첫 접속) 지금 이름으로 한 번 올린다 */
    if (ME && ME.uid && !REG[ME.uid]) regSet(ME.uid, ME.nick);
    if (typeof onRegChange === 'function') onRegChange();
  }
  var onRegChange = null;

  /* ── 메시지 처리 ────────────────────────────────────────── */
  function onText(text) {
    var m = null;
    try { m = JSON.parse(text); } catch (e) { return; }
    if (!m || !m.t) return;

    if (m.t === 'beat' || m.t === 'hi') {
      if (!m.uid) return;
      if (ME && m.uid === ME.uid) return;        /* 내가 보낸 것이 되돌아온 것 */
      var p = PEERS[m.uid] || {};
      p.uid = m.uid;
      p.nick = cleanNick(m.nick) || '이름없음';
      p.loc = m.loc || 'portal';
      p.st = m.st === 'playing' ? 'playing' : 'online';
      p.ts = m.ts || Date.now();
      p.seen = Date.now();
      /* 관전할 방 코드 — 4자리만 받는다. 대기 중인 방(한판 리듬 방 만들기)도 코드를 싣는다 */
      p.code = /^[A-Za-z0-9]{4}$/.test(String(m.c || '')) ? String(m.c).toUpperCase() : '';
      PEERS[m.uid] = p;
      paint();
      return;
    }
    if (m.t === 'bye') {
      if (m.uid && PEERS[m.uid]) { delete PEERS[m.uid]; paint(); }
      return;
    }
    if (m.t === 'who') { if (ME) sendBeat(); return; }    if (m.t === 'invite') {
      if (!ME || m.to !== ME.uid) return;
      showInvite(m);
      return;
    }
    if (m.t === 'invite-yes') {
      if (!ME || m.to !== ME.uid || !PENDING) return;
      if (m.from && m.from.uid && m.from.uid !== PENDING.uid) return;
      if (m.code && m.code !== PENDING.code) return;
      var gp = PENDING.game, cdp = PENDING.code, nk = PENDING.nick;
      endPending();
      toast('🤝 ' + esc(nk) + ' 님이 참여했어요 — 방으로 들어갑니다.', 2500);
      go(enterUrl(gp, cdp, true));
      return;
    }
    if (m.t === 'invite-no') {
      if (!ME || m.to !== ME.uid) return;
      if (!PENDING) return;
      if (m.from && m.from.uid && m.from.uid !== PENDING.uid) return;
      endPending((m.from && m.from.nick ? m.from.nick + ' 님이' : '상대가') + ' 이번엔 어렵다고 해요.', 4200);
      return;
    }
    if (m.t === 'invite-cancel') {
      if (!ME || m.to !== ME.uid) return;
      var c = m.code;
      INBOX = INBOX.filter(function (x) { return x.code !== c; });
      if (CURRENT && CURRENT.code === c) {
        var wv = document.getElementById('gzInvite');
        if (wv && wv.parentNode) wv.parentNode.removeChild(wv);
        INVITE_OPEN = false; CURRENT = null;
        nextInvite();
      }
      return;
    }
  }

  function publish(obj) {
    var n = Bus.pub(obj);
    if (!n) Bus.later(obj);
    return n;
  }
  function sendBeat() {
    if (!ME) return;
    var m = { t: 'beat', uid: ME.uid, nick: ME.nick, loc: LOC, st: STATUS, ts: Date.now() };
    /* 방을 연 사람이면 방 코드를 같이 보낸다 — 포털의 [👀 관전] 버튼과 리듬 열린 방 목록이 이 코드를 쓴다.
       대기 중(온라인)인 방도 코드가 있어야 관전 목록에 뜨므로 st 와 상관없이 싣는다. */
    if (ROOM) m.c = ROOM;
    publish(m);
  }

  /* ── 상태 감지(게임 페이지) ─────────────────────────────── */
  function txt(el) { return el ? String(el.textContent || '') : ''; }

  /* Match3 낙하형·스왑형 공통: 상대와 연결되면 배지가 🟢 연결됨(또는 🟢 연결)으로 바뀐다 */
  function onlineConnected() {
    var p = $('#netPill');
    if (p && visible(p) && /🟢\s*연결/.test(txt(p))) return true;
    var b = $('#netBadge');
    if (b && visible(b) && /연결됨/.test(txt(b))) return true;
    var w = $('#waitLine');
    return !!w && visible(w) && /연결되었습니다/.test(txt(w));
  }

  var RULES = {
    matgo: function () {
      /* 온라인 판이 시작되면 oppBal 이 '온라인 대전'으로 바뀐다 (관전자는 대전 중으로 치지 않는다) */
      return /온라인/.test(txt($('#oppBal'))) && !document.body.classList.contains('watch');
    },
    jigsaw: function () {
      var h = $('#olRoomHint');
      if (!visible(h)) return false;
      /* 방장: '시작을 누르면…'(상대 입장) · 참가자: '방장이 시작하면…' */
      return /시작을 누르면|방장이 시작하면/.test(txt(h));
    },
    ladder: function () {
      return visible($('#scr-play'));
    },
    /* 한판 오목은 대국 화면에서 body.in-game 을 켠다 */
    omok: function () { return document.body.classList.contains('in-game') && !document.body.classList.contains('watch'); },
    /* 한판 장기 — 대국 화면(body.in-game). 관전자(body.watch)는 대전 중으로 치지 않는다 */
    janggi: function () { return document.body.classList.contains('in-game') && !document.body.classList.contains('watch'); },
    /* 한판 한국사 낱말퍼즐 — 온라인 같이풀기 판 진행 중(body.in-game). 관전자는 치지 않는다 */
    crossword: function () { return document.body.classList.contains('in-game') && !document.body.classList.contains('watch'); },
    /* 한판 리듬 — 곡을 플레이하며 관전 송출 중(body.streaming). 관전자·미리보기는 치지 않는다 */
    rhythm: function () { return document.body.classList.contains('streaming') && !document.body.classList.contains('watch'); },
    'block-duel': function () {
      var g = $('#gameScreen');
      return !!g && visible(g) && g.classList.contains('onlineMode');
    },
    match3: function () { return onlineConnected(); },
    'match3-swap': function () { return onlineConnected(); },
    /* 7포커는 판이 시작되면 게임이 body.inMatch 를 켜고 끈다 */
    poker7: function () { return document.body.classList.contains('inMatch') && !document.body.classList.contains('watch'); },
    /* 한판 1945 는 전투 화면에서 body.in-game 을 켠다 */
    strike1945: function () { return document.body.classList.contains('in-game'); },
    /* 한판 땅따먹기 — 스테이지 플레이/일시정지/결과 화면에서 body.in-game 을 켠다 */
    land: function () { return document.body.classList.contains('in-game'); }
  };

  function detectPlaying() {
    if (!GAME_ID) return false;
    var f = RULES[GAME_ID];
    if (!f) return false;
    try { return !!f(); } catch (e) { return false; }
  }

  function tickStatus() {
    if (Date.now() - STATUS_LOCK < 4000) return;      /* setStatus() 우선 */
    var st = detectPlaying() ? 'playing' : 'online';
    if (st !== STATUS) { STATUS = st; sendBeat(); }
  }

  /* ── 상태 감시(게임 페이지) ────────────────────────────────
     예전에는 1.5초마다 detectPlaying() 을 돌렸다. 그 함수는 getComputedStyle·
     getClientRects 로 화면 배치를 매번 강제로 계산해서, 게임이 60fps 로 도는
     중에 끊김을 만들었다(2026-12-11 최적화). 이제는
       · body class 가 바뀔 때(MutationObserver)
       · 탭이 다시 보일 때
       · 손가락으로 화면을 눌렀을 때(대국 시작·화면 전환은 대개 탭으로 일어난다)
       · 12초에 한 번(다른 경로로 바뀐 경우의 안전망)
     에만 확인한다. 탭이 가려져 있으면 아예 돌지 않는다. */
  var STATUS_T = 0, STATUS_MO = null, STATUS_AT = 0;
  function statusCheck() {
    try { if (document.hidden) return; } catch (e) {}
    var now = Date.now();
    if (now - STATUS_AT < 900) return;          /* 연속 호출은 묶는다 */
    STATUS_AT = now;
    tickStatus();
  }
  function watchStatus() {
    if (STATUS_T) return;
    if (document.body && typeof MutationObserver === 'function') {
      try {
        STATUS_MO = new MutationObserver(statusCheck);
        STATUS_MO.observe(document.body, { attributes: true, attributeFilter: ['class'] });
      } catch (e) { STATUS_MO = null; }
    }
    document.addEventListener('click', statusCheck, true);
    STATUS_T = setInterval(statusCheck, 12000);
  }

  /* ── 화면 그리기 ────────────────────────────────────────── */
  function nick2(p) {
    /* 같은 닉네임이 둘이면 뒤 두 글자로 구분한다 */
    var n = p.nick, dup = false;
    for (var k in PEERS) {
      if (k !== p.uid && PEERS[k].nick === n) { dup = true; break; }
    }
    return dup ? n + '·' + String(p.uid).slice(-2) : n;
  }

  function peopleIn(loc) {
    var a = [];
    for (var k in PEERS) {
      var p = PEERS[k];
      if (loc && p.loc !== loc) continue;
      a.push(p);
    }
    a.sort(function (x, y) {
      if (x.st !== y.st) return x.st === 'playing' ? -1 : 1;
      return String(x.nick).localeCompare(String(y.nick));
    });
    return a;
  }

  function chip(p, inviteGame, seenCodes) {
    var g = GAMES[p.loc];
    var play = p.st === 'playing';
    var tag = play ? ((g && g.solo) ? '🎮 플레이 중' : '⚔️ 대전 중') : '🟢 접속 중';
    var where = (inviteGame === '') && g ? ' · ' + esc(g.name) : '';
    var act = inviteGame != null && !play;
    var cls = 'gzchip' + (play ? ' playing' : '') + (act ? ' act' : '');
    var label = '<b>' + esc(nick2(p)) + '</b><span>' + tag + where + '</span>';
    if (act) {
      return '<button type="button" class="' + cls + '" data-gz-invite="' + esc(p.uid) + '" data-gz-game="' + esc(inviteGame) + '" title="' + esc(p.nick) + ' 님에게 대전 신청">' + label + '</button>';
    }
    /* 👀 관전 — 관전을 받는 게임에서 대전 중이고 방 코드를 알 때만.
       같은 방에 둘이 있어도 버튼은 방마다 하나만 보인다. */
    var canWatch = play && g && g.watch && p.code && p.loc;
    if (canWatch && seenCodes) {
      if (seenCodes[p.loc + ':' + p.code]) canWatch = false;
      else seenCodes[p.loc + ':' + p.code] = 1;
    }
    if (canWatch) {
      return '<span class="' + cls + '">' + label
        + '<button type="button" class="gzwatch" data-gz-watch="' + esc(p.loc) + '" data-gz-code="' + esc(p.code) + '" title="' + esc(p.nick) + ' 님의 대국을 관전">👀 관전</button></span>';
    }
    return '<span class="' + cls + '">' + label + '</span>';
  }

  function countLine(list) {
    var play = 0;
    for (var i = 0; i < list.length; i++) if (list[i].st === 'playing') play++;
    var on = list.length - play;
    var bits = [];
    if (on) bits.push('🟢 접속 중 ' + on + '명');
    if (play) bits.push('⚔️ 대전 중 ' + play + '명');
    return bits.join(' · ');
  }

  var LAST_HTML = {};
  function paint() {
    if (!IS_PORTAL) return;
    $$('[data-gz-who]').forEach(function (box) {
      var loc = box.getAttribute('data-gz-who');
      var list = loc === 'all' ? peopleIn(null) : peopleIn(loc);
      if (!list.length) {
        box.hidden = true;
        if (LAST_HTML[loc]) { box.innerHTML = ''; LAST_HTML[loc] = ''; }
        return;
      }
      var html = '';
      if (loc === 'all') html += '<span class="gzcount">' + countLine(list) + '</span>';
      var seen = {};
      html += list.map(function (p) { return chip(p, loc === 'all' ? '' : (p.loc === loc ? loc : null), seen); }).join('');
      if (LAST_HTML[loc] !== html) { box.innerHTML = html; LAST_HTML[loc] = html; }
      box.hidden = false;
    });
    var me = $('#gzNick');
    if (me) me.textContent = ME ? ME.nick : '';
    var bar = $('#gzMe');
    if (bar) bar.hidden = !ME;
    var sub = $('#gzSub');
    if (sub && ME) {
      var other = peopleIn(null).length;
      sub.textContent = other ? '나 말고 ' + other + '명 접속 중' : '혼자 접속 중 — 친구에게 링크를 보내 보세요';
    }
    var ava = $('#gzAva');
    if (ava && ME) ava.textContent = ME.nick.slice(0, 1).toUpperCase();
  }

  /* ── 스타일·모달·토스트 ─────────────────────────────────── */
  var CSS = ''
    + '.gzchip{display:inline-flex;align-items:center;gap:5px;font:inherit;font-size:12px;font-weight:700;'
    + 'color:#dbe6ff;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.12);'
    + 'border-radius:999px;padding:5px 10px;line-height:1;text-decoration:none}'
    + '.gzchip b{font-weight:800}'
    + '.gzchip span{font-size:11px;font-weight:700;color:#9fb0d6}'
    + '.gzchip.playing{background:rgba(255,138,92,.16);border-color:rgba(255,138,92,.45)}'
    + '.gzchip.playing span{color:#ffbfa0}'
    + '.gzchip.act{cursor:pointer}'
    + '.gzwatch{font:inherit;font-size:10.5px;font-weight:900;color:#0d1116;background:linear-gradient(180deg,#ffe1a0,#ffcb4d);'
    + 'border:0;border-radius:999px;padding:4px 8px;margin-left:2px;line-height:1;cursor:pointer;white-space:nowrap}'
    + '.gzwatch:active{transform:scale(.96)}'
    + '.gzchip.act:hover{background:rgba(255,203,77,.18);border-color:rgba(255,203,77,.5)}'
    + '.gzwho{display:flex;flex-wrap:wrap;gap:6px;align-items:center}'
    + '.card>.gzwho{position:relative;z-index:4;margin-top:2px}'
    + '.gzcount{font-size:11.5px;font-weight:800;color:#8b9ac0;margin-right:2px}'
    + '.gzsect{display:flex;flex-direction:column;gap:8px;padding:12px 14px;border-radius:16px;'
    + 'background:linear-gradient(150deg,rgba(255,255,255,.06),rgba(255,255,255,.015)),linear-gradient(180deg,#141c2e,#101728);'
    + 'border:1px solid rgba(255,255,255,.09)}'
    + '.gzsect[hidden]{display:none}'
    + '.gzme{display:flex;align-items:center;gap:10px;flex-wrap:wrap}'
    + '.gzava{width:36px;height:36px;flex:0 0 auto;border-radius:12px;display:grid;place-items:center;font-size:15px;font-weight:900;'
    + 'color:#0a0d15;background:linear-gradient(140deg,#ffcb4d,#ffe9a8)}'
    + '.gzmetxt{min-width:0;flex:1 1 120px;display:flex;flex-direction:column;gap:2px}'
    + '.gzmetxt b{font-size:14px}'
    + '.gzmetxt span{font-size:11.5px;color:#9aa6c4}'
    + '.gzbtn{font:inherit;font-size:11.5px;font-weight:800;color:#dbe6ff;background:rgba(255,255,255,.08);'
    + 'border:1px solid rgba(255,255,255,.14);border-radius:10px;padding:6px 10px;cursor:pointer}'
    + '.gzbtn:hover{background:rgba(255,255,255,.16)}'
    + '.gzwrap{position:fixed;inset:0;z-index:2147483000;display:flex;align-items:center;justify-content:center;'
    + 'padding:20px;background:rgba(4,7,14,.72);backdrop-filter:blur(6px)}'
    + '.gzwrap[hidden]{display:none}'
    + '.gzcard{width:100%;max-width:360px;border-radius:22px;padding:22px 20px 18px;text-align:center;'
    + 'background:linear-gradient(160deg,#1b2540,#121a2b);border:1px solid rgba(255,255,255,.14);'
    + 'box-shadow:0 24px 60px rgba(0,0,0,.6)}'
    + '.gzcard .gzemoji{font-size:34px;line-height:1}'
    + '.gzcard h3{margin:10px 0 4px;font-size:19px;font-weight:900;letter-spacing:-.01em;color:#eef2ff}'
    + '.gzcard p{margin:0 0 14px;font-size:12.5px;line-height:1.6;color:#9aa6c4}'
    + '.gzinput{width:100%;box-sizing:border-box;font:inherit;font-size:16px;font-weight:800;text-align:center;color:#eef2ff;'
    + 'background:rgba(0,0,0,.3);border:1px solid rgba(255,255,255,.18);border-radius:14px;padding:13px 12px;outline:none}'
    + '.gzinput:focus{border-color:#ffcb4d;box-shadow:0 0 0 3px rgba(255,203,77,.18)}'
    + '.gzgo{width:100%;margin-top:12px;font:inherit;font-size:15px;font-weight:900;color:#0a0d15;border:0;border-radius:14px;'
    + 'padding:13px;cursor:pointer;background:linear-gradient(140deg,#ffcb4d,#ffe9a8)}'
    + '.gzgo:active{transform:scale(.99)}'
    + '.gzskip{margin-top:10px;font:inherit;font-size:11.5px;font-weight:700;color:#8b9ac0;background:none;border:0;cursor:pointer;text-decoration:underline}'
    + '.gzerr{min-height:16px;margin-top:8px;font-size:11.5px;font-weight:700;color:#ff9a9a}'
    + '.gztoast{position:fixed;left:50%;top:calc(12px + env(safe-area-inset-top));transform:translateX(-50%);z-index:2147483100;'
    + 'display:flex;align-items:center;gap:10px;flex-wrap:wrap;justify-content:center;max-width:min(94vw,520px);'
    + 'padding:11px 14px;border-radius:16px;font-size:13px;font-weight:700;color:#eef2ff;'
    + 'background:linear-gradient(160deg,#243050,#161f33);border:1px solid rgba(255,203,77,.5);'
    + 'box-shadow:0 16px 40px rgba(0,0,0,.55)}'
    + '.gztoast .gzbtn{background:linear-gradient(140deg,#ffcb4d,#ffe9a8);color:#0a0d15;border:0}'
    + '.gztoast.gwarn{border-color:rgba(255,138,92,.5)}'
    + '.gzwait{position:fixed;left:50%;bottom:calc(14px + env(safe-area-inset-bottom));transform:translateX(-50%);z-index:2147483050;'
    + 'display:flex;align-items:center;gap:10px;width:min(94vw,470px);box-sizing:border-box;padding:11px 14px;border-radius:16px;'
    + 'background:linear-gradient(160deg,#243050,#161f33);border:1px solid rgba(90,209,255,.45);color:#eef2ff;'
    + 'font-size:12.5px;font-weight:700;box-shadow:0 16px 40px rgba(0,0,0,.55)}'
    + '.gzwtxt{display:block;flex:1 1 auto;min-width:0;line-height:1.45}'
    + '.gzwtxt i{display:block;margin-top:2px;font-style:normal;font-size:11.5px;color:#9fb0d6}'
    + '.gzwait .gzbtn{flex:0 0 auto;white-space:nowrap}'
    + '.gzwdot{width:9px;height:9px;border-radius:50%;background:#5ad1ff;box-shadow:0 0 10px #5ad1ff;flex:0 0 auto;'
    + 'animation:gzpulse 1.2s infinite}'
    + '@keyframes gzpulse{0%,100%{opacity:1}50%{opacity:.25}}'
    + '.gzpicklist{display:flex;flex-direction:column;gap:6px;margin:4px 0 2px}'
    + '.gzpickrow{display:flex;align-items:center;gap:10px;width:100%;font:inherit;font-size:13.5px;font-weight:700;'
    + 'color:#eef2ff;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.12);border-radius:12px;'
    + 'padding:10px 12px;cursor:pointer;text-align:left}'
    + '.gzpickrow:hover{background:rgba(255,203,77,.16);border-color:rgba(255,203,77,.45)}'
    + '.gzpickico{font-size:17px}'
    + '.gzpickgo{margin-left:auto;font-size:11.5px;color:#9fb0d6}';

  function injectCss() {
    if (document.getElementById('gzStyle')) return;
    var st = document.createElement('style');
    st.id = 'gzStyle';
    st.textContent = CSS;
    (document.head || document.documentElement).appendChild(st);
  }

  var toastT = null;
  function toast(html, ms) {
    var old = document.getElementById('gzToast');
    if (old && old.parentNode) old.parentNode.removeChild(old);
    var d = document.createElement('div');
    d.id = 'gzToast';
    d.className = 'gztoast';
    d.innerHTML = html;
    document.body.appendChild(d);
    if (toastT) clearTimeout(toastT);
    toastT = setTimeout(function () { if (d.parentNode) d.parentNode.removeChild(d); }, ms || 4200);
    return d;
  }

  function renameModal(first) {
    injectCss();
    var w = document.createElement('div');
    w.className = 'gzwrap';
    w.id = 'gzModal';
    w.innerHTML = ''
      + '<div class="gzcard">'
      + '<div class="gzemoji">🎮</div>'
      + '<h3>' + (first ? '닉네임을 정해 주세요' : '닉네임 바꾸기') + '</h3>'
      + '<p>' + (first ? '닉네임과 비밀번호를 정하면 끝이에요.<br>다음부터는 같은 닉네임으로 다시 로그인할 수 있어요.'
        : '포털과 게임에서 이 이름으로 보여요.<br>이미 있는 닉네임이면 그 계정으로 로그인됩니다.') + '</p>'
      + '<input class="gzinput" id="gzNickIn" maxlength="10" placeholder="예: 석호" autocomplete="off">'
      + '<div class="gzerr" id="gzErr"></div>'
      + '<div id="gzPwBox" hidden style="margin-top:10px;padding-top:10px;border-top:1px dashed rgba(255,255,255,.16)">'
      + '<div id="gzPwTitle" style="font-size:11.5px;font-weight:700;color:#ffd9a0;line-height:1.6;margin:0 0 8px"></div>'
      + '<input class="gzinput" id="gzPwIn" type="password" autocomplete="current-password" placeholder="비밀번호">'
      + '<div class="gzerr" id="gzPwErr"></div>'
      + '<button class="gzgo" id="gzPwGo" type="button">확인</button>'
      + '<button class="gzskip" id="gzPwNo" type="button">취소</button>'
      + '</div>'
      + '<button class="gzgo" id="gzNickGo" type="button">' + (first ? '시작하기' : '저장') + '</button>'
      + (first ? '<button class="gzskip" id="gzSkip" type="button">나중에 (접속 표시 없이 할게요)</button>' : '')
      + '</div>';
    document.body.appendChild(w);
    var inp = $('#gzNickIn', w), err = $('#gzErr', w), goBtn = $('#gzNickGo', w);
    var box = $('#gzPwBox', w), pwIn = $('#gzPwIn', w), pwErr = $('#gzPwErr', w),
      pwGo = $('#gzPwGo', w), pwNo = $('#gzPwNo', w), pwTitle = $('#gzPwTitle', w);
    if (ME) inp.value = ME.nick;
    setTimeout(function () { try { inp.focus(); inp.select(); } catch (e) {} }, 60);

    function resetPw() { box.hidden = true; pwIn.value = ''; pwErr.textContent = ''; pwGo.disabled = false; }

    /* 비밀번호 한 칸짜리 확인 창 — 로그인·새 비밀번호·관리자 암호에 함께 쓴다 */
    function askPw(opt) {
      box.hidden = false;
      pwTitle.innerHTML = opt.title;
      pwIn.placeholder = opt.placeholder || '비밀번호';
      pwIn.setAttribute('autocomplete', opt.autocomplete || 'current-password');
      pwGo.textContent = opt.btn || '확인';
      pwErr.textContent = '';
      pwErr.style.color = '#ff9a9a';
      pwIn.value = '';
      try { pwIn.focus(); } catch (e) {}
      function run() {
        if (pwGo.disabled) return;
        var pw = String(pwIn.value || '');
        var min = opt.min || 1;
        if (pw.length < min) { pwErr.textContent = opt.minMsg || ('비밀번호를 ' + min + '자 이상 넣어 주세요.'); pwIn.focus(); return; }
        pwGo.disabled = true;
        pwErr.style.color = '#9fb0d6';
        pwErr.textContent = '확인 중…';
        opt.submit(pw, function () { resetPw(); }, function (msg) {
          pwGo.disabled = false;
          pwErr.style.color = '#ff9a9a';
          pwErr.textContent = msg;
          try { pwIn.select(); } catch (e) {}
        });
      }
      pwGo.onclick = run;
      pwIn.onkeydown = function (e) { if (e.key === 'Enter') { e.preventDefault(); run(); } };
      pwNo.onclick = function () {
        resetPw();
        goBtn.disabled = false;
        err.style.color = '#ff9a9a';
        err.textContent = '취소했습니다 — 이 닉네임으로는 로그인되지 않았어요.';
        try { inp.focus(); } catch (e) {}
      };
    }

    function closeModal() {
      var ww = document.getElementById('gzModal');
      if (ww && ww.parentNode) ww.parentNode.removeChild(ww);
    }

    function finishLogin(nick, uid, prot) {
      ME = { uid: uid, nick: nick, since: Date.now() };
      saveMe(); startPresence(); paint();
      try { if (prot && root.PortalAdmin && root.PortalAdmin.grantSession) root.PortalAdmin.grantSession(); } catch (e) {}
      var pend = jget(LS_ALERT);
      if (pend && ME) { lsDel(LS_ALERT); showInvite(pend); }
      closeModal();
    }

    /* 이미 등록된 닉네임 — 비밀번호가 맞아야 그 계정으로 로그인된다 */
    function loginStep(v, ownerUid) {
      var e = REG[ownerUid] || {};
      var prot = root.PortalAdmin && root.PortalAdmin.isProtectedNick && root.PortalAdmin.isProtectedNick(v);
      askPw({
        title: prot ? '‘석호’는 관리자 닉네임이에요.<br>관리자 암호를 넣어 주세요.'
          : '<b>' + esc(e.nick || v) + '</b> 닉네임은 이미 등록돼 있어요.<br>비밀번호를 넣으면 그 계정으로 로그인됩니다.',
        placeholder: prot ? '관리자 암호' : '비밀번호',
        btn: prot ? '관리자로 로그인' : '로그인',
        submit: function (pw, ok, fail) {
          function done(good) {
            if (!good) { fail(prot ? '관리자 암호가 맞지 않습니다.' : '비밀번호가 맞지 않습니다.'); return; }
            finishLogin(e.nick || v, ownerUid, prot);
            ok();
          }
          if (prot) {
            root.PortalAdmin.adminCheck(pw).then(function (good) {
              if (good && !e.ph) regSet(ownerUid, e.nick || v, root.PortalAdmin.adminHash);
              done(good);
            }, function () { fail('확인하지 못했어요. 다시 눌러 주세요.'); });
            return;
          }
          hashPw(pw).then(function (h) {
            if (e.ph) { done(h === e.ph); return; }
            /* 예전에 비밀번호 없이 만들어진 이름 — 이번 비밀번호로 잠근다 */
            regSet(ownerUid, e.nick || v, h);
            done(true);
          });
        }
      });
    }

    /* 새 닉네임 — 쓸 비밀번호를 정한다 */
    function signupStep(v) {
      askPw({
        title: '새 닉네임이에요.<br>다음에 다시 로그인할 때 쓸 <b>비밀번호</b>를 정해 주세요.',
        placeholder: '비밀번호 (4자 이상)',
        btn: '가입하고 시작',
        min: 4,
        minMsg: '비밀번호는 4자 이상으로 정해 주세요.',
        autocomplete: 'new-password',
        submit: function (pw, ok, fail) {
          hashPw(pw).then(function (h) { signUp(v, h); ok(); },
            function () { fail('비밀번호를 준비하지 못했어요. 다시 눌러 주세요.'); });
        }
      });
    }

    function signUp(v, ph) {
      err.style.color = '#9fb0d6';
      err.textContent = '가입하는 중…';
      var prev = ME ? { uid: ME.uid, nick: ME.nick } : null;
      if (ME) {
        ME.nick = v; saveMe(); nickChanged(); sendBeat(); paint(); regSet(ME.uid, v, ph);
      } else {
        ME = { uid: randUid(), nick: v, since: Date.now() };
        saveMe(); startPresence(); paint(); regSet(ME.uid, v, ph);
      }
      /* 닉네임 ‘석호’ + 암호 확인을 마친 경우 — 관리자 세션도 함께 켠다 */
      try {
        if (root.PortalAdmin && root.PortalAdmin.isProtectedNick && root.PortalAdmin.isProtectedNick(v)) {
          root.PortalAdmin.grantSession();
        }
      } catch (e) {}
      /* 올린 뒤 한 번 더 본다 — 동시에 같은 이름을 올린 사람이 있으면 늦은 쪽이 물러난다 */
      setTimeout(function () {
        var own = REG[ME && ME.uid];
        var other = nickOwner(v, ME && ME.uid);
        if (other && own && REG[other] && REG[other].ts < own.ts) {
          if (prev) { ME.nick = prev.nick; saveMe(); sendBeat(); paint(); regSet(prev.uid, prev.nick); }
          else { regDel(ME.uid); lsDel(LS_KEY); ME = null; paint(); }
          var w2 = $('#gzModal');
          if (!w2) { renameModal(!prev); }
          var e2 = $('#gzErr');
          if (e2) { e2.style.color = '#ff9a9a'; e2.textContent = '방금 같은 닉네임을 먼저 등록한 사람이 있어요. 다른 이름으로 다시 정해 주세요.'; }
          return;
        }
        var pend = jget(LS_ALERT);
        if (pend && ME) { lsDel(LS_ALERT); showInvite(pend); }
        closeModal();
      }, 900);
    }

    /* 명부(보존 메시지)가 도착할 때까지 잠깐 기다린다 — 안 기다리면 같은 이름이 동시에 통과한다 */
    function whenReady(fn) {
      var waited = 0;
      (function check() {
        if (!REG_READY && waited < 2000 && Bus.started) { waited += 200; setTimeout(check, 200); return; }
        fn();
      })();
    }

    function submit() {
      var v = cleanNick(inp.value);
      if (v.length < 2) { err.textContent = '두 글자 이상으로 적어 주세요.'; inp.focus(); return; }
      if (v.length > 10) { err.textContent = '열 글자까지 쓸 수 있어요.'; inp.focus(); return; }
      if (goBtn.disabled) return;
      var PA = root.PortalAdmin;
      var prot = !!(PA && PA.isProtectedNick && PA.isProtectedNick(v));
      goBtn.disabled = true;
      /* 닉네임 ‘석호’ — 확인을 누르면 곧바로 관리자 암호를 묻는다 */
      if (prot) {
        askPw({
          title: '‘석호’는 관리자 닉네임이에요.<br>관리자 암호를 넣어야 이 이름으로 로그인됩니다.',
          placeholder: '관리자 암호',
          btn: '관리자로 로그인',
          submit: function (pw, ok, fail) {
            PA.adminCheck(pw).then(function (good) {
              if (!good) { fail('관리자 암호가 맞지 않습니다.'); return; }
              whenReady(function () {
                var owner = nickOwner(v, ME && ME.uid);
                if (owner) finishLogin((REG[owner] && REG[owner].nick) || v, owner, true);
                else signUp(v, PA.adminHash);
              });
              ok();
            }, function () { fail('확인하지 못했어요. 다시 눌러 주세요.'); });
          }
        });
        return;
      }
      err.style.color = '#9fb0d6';
      err.textContent = '닉네임 명부를 확인하고 있어요…';
      whenReady(function () {
        err.textContent = '';
        var owner = nickOwner(v, ME && ME.uid);
        if (owner) {
          if (REG[owner]) { loginStep(v, owner); return; }
          /* 접속 중인 사람에게만 보이는 이름 — 명부(비밀번호 포함)가 도착할 때까지 잠깐 기다린다 */
          var tries = 0;
          (function waitReg() {
            if (REG[owner]) { loginStep(v, owner); return; }
            if (tries++ > 12) {
              err.style.color = '#ff9a9a';
              err.textContent = '닉네임 명부를 확인하지 못했어요. 잠시 뒤 다시 시도해 주세요.';
              goBtn.disabled = false;
              return;
            }
            setTimeout(waitReg, 300);
          })();
          return;
        }
        if (ME) { signUp(v); return; }     /* 닉네임 변경 — 기존 비밀번호를 그대로 둔다 */
        signupStep(v);
      });
    }

    goBtn.addEventListener('click', submit);
    var sk = $('#gzSkip', w);
    if (sk) sk.addEventListener('click', function () { if (w.parentNode) w.parentNode.removeChild(w); });
    inp.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); submit(); } });
  }

  /* ── 초대(대전 신청) ───────────────────────────────────────
     ① 신청자: 4자리 코드 생성 → invite 전송 → 수락을 기다리는 표시(하단 카드)
     ② 받은 사람: 화면 가운데 모달(누가·무슨 게임) + [참여][거절]
     ③ [참여] → invite-yes 전송 + 자기 화면은 게스트로 그 방에 입장
        신청자는 invite-yes 를 받는 순간 방장(host=1)으로 같은 방에 입장     */
  var INVITE_TTL = 90000;
  var PENDING = null;        /* 내가 보낸 신청 { uid, nick, game, code, ts, timer } */
  var INBOX = [];            /* 받은 신청 대기열 */
  var INVITE_OPEN = false;
  var CURRENT = null;        /* 지금 띄워 둔 받은 신청 */
  var DECLINED = {};         /* 거절한 코드(같은 신청을 다시 띄우지 않는다) */

  function gameUrl(id, params) {
    var p = location.pathname, base;
    if (GAME_ID) {
      var i = p.indexOf('/' + GAME_ID + '/');
      base = i >= 0 ? p.slice(0, i + 1) : p.replace(/[^/]*$/, '');
    } else {
      base = p.replace(/[^/]*$/, '');
    }
    return base + id + '/index.html' + (params || '');
  }
  function go(url) { try { location.href = url; } catch (e) { location.replace(url); } }

  /* 같은 방으로 들어가는 주소 — 게임별 자동 입장 파라미터까지 붙인다
     · host=1 : 이 4자리 코드로 방장이 된다(참가자는 없이 입장)
     · name=  : 게임 안의 닉네임칸을 포털 닉네임으로 채운다(한판 사다리는 이름이 없으면 방을 안 연다)
     · auto=1 : 한판 사다리에서 이름 적고 누를 필요 없이 바로 입장 */
  function enterUrl(game, code, asHost) {
    var u = gameUrl(game, '?r=' + encodeURIComponent(code) + (asHost ? '&host=1' : ''));
    if (ME && ME.nick) u += '&name=' + encodeURIComponent(ME.nick);
    if (game === 'ladder') u += '&auto=1';
    return u;
  }

  function endPending(html, ms) {
    if (PENDING && PENDING.timer) clearTimeout(PENDING.timer);
    if (PENDING && PENDING.rep) clearInterval(PENDING.rep);
    PENDING = null;
    var el = document.getElementById('gzWait');
    if (el && el.parentNode) el.parentNode.removeChild(el);
    if (html) toast(html, ms || 4000);
  }

  function startPending(m) {
    if (!ME) return;
    endPending();
    var g = GAMES[m.game] || { name: m.game, icon: '🎮' };
    PENDING = { uid: m.uid, nick: m.nick, game: m.game, code: m.code, ts: Date.now() };
    var d = document.createElement('div');
    d.id = 'gzWait';
    d.className = 'gzwait';
    d.innerHTML = '<span class="gzwdot"></span>'
      + '<span class="gzwtxt"><b>' + esc(m.nick) + '</b> 님의 수락을 기다리고 있어요'
      + '<i>' + g.icon + ' ' + esc(g.name) + ' · 방 코드 <b>' + esc(m.code) + '</b></i></span>'
      + '<button class="gzbtn" type="button" id="gzWaitNo">취소</button>';
    document.body.appendChild(d);
    $('#gzWaitNo', d).addEventListener('click', function () {
      publish({ t: 'invite-cancel', to: m.uid, from: { uid: ME.uid, nick: ME.nick }, code: m.code });
      endPending();
    });
    PENDING.timer = setTimeout(function () {
      if (!PENDING) return;
      endPending('⏱ ' + esc(m.nick) + ' 님이 응답하지 않아 대전 신청을 닫았어요.', 4200);
    }, INVITE_TTL);
    /* 메시지가 한 번 유실될 수 있으니 수락이 올 때까지 몇 번 다시 보낸다 */
    PENDING.rep = setInterval(function () {
      if (!PENDING) return;
      publish({ t: 'invite', to: PENDING.uid, from: { uid: ME.uid, nick: ME.nick }, game: PENDING.game, code: PENDING.code, ts: Date.now() });
    }, 4000);
  }

  function inviteUser(uid, gameId) {
    var p = PEERS[uid], g = GAMES[gameId];
    if (!p || !g || !ME) return;
    if (p.st === 'playing') { toast('⚔️ ' + esc(p.nick) + ' 님은 지금 대전 중이에요.', 3000); return; }
    if (PENDING) { toast('이미 ' + esc(PENDING.nick) + ' 님의 수락을 기다리고 있어요.', 3000); return; }
    var code = randCode(4);
    publish({ t: 'invite', to: uid, from: { uid: ME.uid, nick: ME.nick }, game: gameId, code: code, ts: Date.now() });
    startPending({ uid: uid, nick: p.nick, game: gameId, code: code });
  }

  /* ── 👀 관전 초대 — 지금 접속 중인 사람에게 방 코드로 관전 링크를 보낸다 ─────
     ① 보낸 사람: 게임이 inviteWatch(uid, 'rhythm', 방코드) 를 부른다(수락을 기다리지 않는다).
     ② 받은 사람: “○○ 님이 《한판 리듬》 관전에 초대했습니다” 팝업 → [👀 관전 참여] → ?watch=방코드 */
  function inviteWatch(uid, gameId, code, opt) {
    opt = opt || {};
    var p = PEERS[uid];
    var gid = gameId || GAME_ID;
    var g = GAMES[gid];
    var c = String(code || '').toUpperCase();
    if (!p || !g || !/^[A-Za-z0-9]{4}$/.test(c)) return false;
    var from = ME ? { uid: ME.uid, nick: ME.nick } : (opt.from || null);
    if (!from) return false;
    publish({ t: 'invite', kind: 'watch', to: uid, from: from, game: gid, code: c, title: String(opt.title || '').slice(0, 40), ts: Date.now() });
    return true;
  }

  /* 신청을 받은 화면: 모달 팝업 */
  function showInvite(m) {
    if (!m.code || !GAMES[m.game]) return;
    if (Date.now() - (m.ts || 0) > INVITE_TTL) return;
    if (!ME) { jset(LS_ALERT, m); renameModal(true); return; }
    var fromUid = m.from && m.from.uid;
    if (DECLINED[m.code] && Date.now() - DECLINED[m.code] < 120000) return;
    if (CURRENT && CURRENT.code === m.code && (CURRENT.from && CURRENT.from.uid) === fromUid) return;
    for (var i = 0; i < INBOX.length; i++) {
      if (INBOX[i].code === m.code && (INBOX[i].from && INBOX[i].from.uid) === fromUid) return;
    }
    INBOX.push(m);
    if (!INVITE_OPEN) nextInvite();
  }

  function nextInvite() {
    var old = document.getElementById('gzInvite');
    if (old && old.parentNode) old.parentNode.removeChild(old);
    INVITE_OPEN = false;
    var m = INBOX.shift();
    if (!m) { CURRENT = null; return; }
    INVITE_OPEN = true;
    CURRENT = m;
    var g = GAMES[m.game];
    var nick = (m.from && m.from.nick) || '친구';
    var isWatch = m.kind === 'watch';
    var w = document.createElement('div');
    w.className = 'gzwrap';
    w.id = 'gzInvite';
    if (isWatch) {
      w.innerHTML = '<div class="gzcard">'
        + '<div class="gzemoji">' + g.icon + '</div>'
        + '<h3><b>' + esc(nick) + '</b> 님이 《' + esc(g.name) + '》 관전에 초대했습니다</h3>'
        + '<p>방 코드 <b>' + esc(m.code) + '</b>' + (m.title ? ' · 🎵 ' + esc(m.title) : '') + '<br>관전 참여를 누르면 바로 관전 화면으로 들어갑니다.</p>'
        + '<button class="gzgo" type="button" id="gzJoin">👀 관전 참여</button>'
        + '<button class="gzskip" type="button" id="gzDecline">거절</button>'
        + '</div>';
    } else {
      w.innerHTML = '<div class="gzcard">'
        + '<div class="gzemoji">' + g.icon + '</div>'
        + '<h3><b>' + esc(nick) + '</b> 님의 대전 신청</h3>'
        + '<p><b>' + esc(g.name) + '</b> 한 판 하실래요?<br>참여를 누르면 두 사람 모두 같은 방으로 들어갑니다.<br>방 코드 <b>' + esc(m.code) + '</b></p>'
        + '<button class="gzgo" type="button" id="gzJoin">참여</button>'
        + '<button class="gzskip" type="button" id="gzDecline">거절</button>'
        + '</div>';
    }
    document.body.appendChild(w);
    $('#gzJoin', w).addEventListener('click', function () {
      if (w.parentNode) w.parentNode.removeChild(w);
      INVITE_OPEN = false; CURRENT = null;
      if (isWatch) {
        /* 관전 초대 — 방장의 수락을 기다리지 않고 바로 그 방의 관전 화면(?watch=방코드)으로 간다 */
        INBOX = [];
        go(gameUrl(m.game, '?watch=' + encodeURIComponent(String(m.code).toUpperCase())));
        return;
      }
      publish({ t: 'invite-yes', to: m.from && m.from.uid, from: { uid: ME.uid, nick: ME.nick }, game: m.game, code: m.code });
      INBOX = [];
      go(enterUrl(m.game, m.code, false));
    });
    $('#gzDecline', w).addEventListener('click', function () {
      if (w.parentNode) w.parentNode.removeChild(w);
      INVITE_OPEN = false; CURRENT = null;
      DECLINED[m.code] = Date.now();
      if (!isWatch) publish({ t: 'invite-no', to: m.from && m.from.uid, from: { uid: ME.uid, nick: ME.nick }, code: m.code });
      nextInvite();
    });
  }

  /* 게임 고르기(포털 위쪽 전체 목록에서 이름을 눌렀을 때) */
  function pickGame(uid) {
    var p = PEERS[uid];
    if (!p || !ME) return;
    var old = document.getElementById('gzPick');
    if (old && old.parentNode) old.parentNode.removeChild(old);
    var rows = Object.keys(GAMES).filter(function (id) { return !GAMES[id].solo; }).map(function (id) {
      var g = GAMES[id];
      return '<button class="gzpickrow" type="button" data-gz-pick="' + id + '">'
        + '<span class="gzpickico">' + g.icon + '</span><b>' + esc(g.name) + '</b><span class="gzpickgo">신청 →</span></button>';
    }).join('');
    var w = document.createElement('div');
    w.className = 'gzwrap';
    w.id = 'gzPick';
    w.innerHTML = '<div class="gzcard" style="max-width:340px">'
      + '<div class="gzemoji">⚔️</div>'
      + '<h3><b>' + esc(p.nick) + '</b> 님과 한 판</h3>'
      + '<p>어떤 게임으로 신청할까요?</p>'
      + '<div class="gzpicklist">' + rows + '</div>'
      + '<button class="gzskip" type="button" id="gzPickNo">닫기</button>'
      + '</div>';
    document.body.appendChild(w);
    $$('[data-gz-pick]', w).forEach(function (b) {
      b.addEventListener('click', function () {
        if (w.parentNode) w.parentNode.removeChild(w);
        inviteUser(uid, b.getAttribute('data-gz-pick'));
      });
    });
    $('#gzPickNo', w).addEventListener('click', function () { if (w.parentNode) w.parentNode.removeChild(w); });
  }

  /* 게임 안에서도 포털 닉네임을 그대로 쓰게 — 비어 있는 칸·저장값만 채운다 */
  function prefillNick() {
    if (!ME || !ME.nick) return;
    ['nickInput', 'inName', 'olName'].forEach(function (id) {
      var el = document.getElementById(id);
      if (!el || !('value' in el)) return;
      var v = String(el.value || '').trim();
      if (v && v !== '플레이어' && v !== '친구') return;   /* 게임 기본값이면 포털 닉네임으로 */
      el.value = ME.nick;
      try { el.dispatchEvent(new Event('input', { bubbles: true })); } catch (e) {}
    });
    /* 게임이 자기 저장소에 기본값을 넣어 두는 경우 */
    try {
      if (localStorage.getItem('blockduel.nick') === '플레이어') localStorage.setItem('blockduel.nick', ME.nick);
    } catch (e) {}
    /* 게임이 자기 저장소에서 이름을 읽는 경우 (한판 맞고) — 이미 정한 이름은 건드리지 않는다 */
    if (GAME_ID === 'matgo') {
      try { if (!localStorage.getItem('hanpan2.nick')) localStorage.setItem('hanpan2.nick', ME.nick); } catch (e) {}
    }
    if (GAME_ID === 'poker7') {
      try { if (!localStorage.getItem('poker7.nick.v1')) localStorage.setItem('poker7.nick.v1', ME.nick); } catch (e) {}
    }
  }

  /* ── 시작 ───────────────────────────────────────────────── */
  var BEAT_T = 0, SWEEP_T = 0, LISTENERS_ON = false;
  /* 하트비트 — 화면이 꺼졌거나 다른 탭을 보고 있으면 보내지 않는다.
     (돌아오면 visibilitychange 에서 즉시 한 번 보내므로 목록에서 잠깐 빠졌다 돌아온다) */
  function beat() { try { if (document.hidden) return; } catch (e) {} sendBeat(); }
  function startPresence() {
    if (!ME) return;
    Bus.join();
    Bus.watch(NICK_TOPIC, onNicks);
    /* 예전에 정한 이름은 명부에 아직 없다 — 아무도 안 쓰고 있으면 이때 한 번 등록해 둔다 */
    setTimeout(function claimExisting() {
      if (!ME || !ME.uid || REG[ME.uid]) return;
      if (!REG_READY && Bus.ready() > 0) { setTimeout(claimExisting, 1200); return; }
      if (!nickOwner(ME.nick, ME.uid)) regSet(ME.uid, ME.nick);
    }, 1500);
    sendBeat();
    setTimeout(beat, 700);
    setTimeout(beat, 2000);
    if (!BEAT_T) BEAT_T = setInterval(beat, BEAT_MS);
    if (!SWEEP_T) SWEEP_T = setInterval(function () {
      if (document.hidden) return;                    /* 화면이 꺼져 있으면 쉰다 */
      var now = Date.now(), changed = false;
      for (var k in PEERS) {
        if (now - (PEERS[k].seen || 0) > DEAD_MS) { delete PEERS[k]; changed = true; }
      }
      if (changed) paint();
    }, BEAT_MS);
    if (GAME_ID) watchStatus();
    if (!LISTENERS_ON) {                  /* 이름을 바꾸거나 다시 로그인해도 한 번만 건다 */
      LISTENERS_ON = true;
      document.addEventListener('visibilitychange', function () {
        if (!document.hidden) { sendBeat(); statusCheck(); try { Bus.wakeAll(); } catch (e) {} }
      });
      root.addEventListener('pagehide', function () { if (ME) publish({ t: 'bye', uid: ME.uid }); });
      root.addEventListener('focus', function () { sendBeat(); });
      root.addEventListener('online', function () { sendBeat(); try { Bus.wakeAll(); } catch (e) {} });
    }
  }
  function wirePortal() {
    injectCss();
    if (!ME) { renameModal(true); }
    else { paint(); }
    document.addEventListener('click', function (e) {
      var t = e.target && e.target.closest ? e.target.closest('[data-gz-watch]') : null;
      if (!t) return;
      e.preventDefault(); e.stopPropagation();
      var game = t.getAttribute('data-gz-watch');
      var code = t.getAttribute('data-gz-code');
      if (!game || !code) return;
      go(gameUrl(game, '?watch=' + encodeURIComponent(code)));
    });
    document.addEventListener('click', function (e) {
      var t = e.target && e.target.closest ? e.target.closest('[data-gz-invite]') : null;
      if (!t) return;
      e.preventDefault(); e.stopPropagation();
      var uid = t.getAttribute('data-gz-invite');
      var game = t.getAttribute('data-gz-game');
      var p = PEERS[uid];
      if (!ME) { renameModal(true); return; }
      if (!p) return;
      if (!game) { pickGame(uid); return; }
      inviteUser(uid, game);
    });
    var rb = $('#gzRename');
    if (rb) rb.addEventListener('click', function () { renameModal(false); });
    var lb = $('#gzLogout');
    if (lb) lb.addEventListener('click', function () {
      if (!confirm('로그아웃하면 이 기기에서 닉네임이 지워져요. 계속할까요?')) return;
      publish({ t: 'bye', uid: ME.uid });
      lsDel(LS_KEY); lsDel(LS_ALERT);
      setTimeout(function () { location.reload(); }, 120);
    });
  }

  /* 게임 페이지에서도 초대 토스트는 받을 수 있게 문서 클릭 위임은 걸지 않는다 */
  injectCss();
  /* 로그인 전에도 닉네임 명부를 미리 받아 둔다 — 가입 창에서 '이미 있는 이름'인지,
     비밀번호가 무엇인지 바로 확인하려면 명부가 필요하다. */
  try { Bus.watch(NICK_TOPIC, onNicks); } catch (e) {}
  if (IS_PORTAL) wirePortal();
  if (ME) startPresence();
  else if (!IS_PORTAL && !QUIET) setTimeout(function () { if (!ME) renameModal(true); }, 2500);
  if (GAME_ID) { prefillNick(); setTimeout(prefillNick, 600); setTimeout(prefillNick, 1800); }

  root.PortalPresence = {
    __gz: 1,
    version: 1,
    me: function () { return ME; },
    peers: function () { return peopleIn(null); },
    bus: {
      watch: function (t, fn) { Bus.watch(t, fn); },
      publish: function (t, o, retain) { return Bus.publish(t, o, retain); },
      ready: function () { return Bus.ready(); },
      topics: function () { return Bus.topics.slice(); }
    },
    nickTaken: function (nick) { return !!nickOwner(nick, ME && ME.uid); },
    nickAccount: function (nick) { return regByNick(nick, ME && ME.uid); },
    hashPw: hashPw,
    /* 닉네임+비밀번호 로그인 — 남이 등록한 이름은 비밀번호가 맞아야 한다 */
    loginAccount: function (nick, pw) {
      var acc = regByNick(nick, null);
      if (!acc) return Promise.resolve({ ok: false, error: 'none' });
      return hashPw(pw).then(function (h) {
        if (acc.entry && acc.entry.ph && h !== acc.entry.ph) return { ok: false, error: 'pw' };
        ME = { uid: acc.uid, nick: (acc.entry && acc.entry.nick) || cleanNick(nick), since: Date.now() };
        saveMe(); nickChanged();
        if (!acc.entry.ph && h) regSet(acc.uid, ME.nick, h);   /* 옛 계정 — 이번 비밀번호로 잠근다 */
        startPresence(); paint();
        var w = $('#gzModal'); if (w && w.parentNode) w.parentNode.removeChild(w);
        return { ok: true, nick: ME.nick, uid: ME.uid };
      });
    },
    nickOwner: function (nick) { return nickOwner(nick, ME && ME.uid); },
    nickRegistry: function () { return REG; },
    nickReady: function () { return REG_READY; },
    setStatus: function (st) {
      STATUS = st === 'playing' ? 'playing' : 'online';
      STATUS_LOCK = Date.now();
      sendBeat();
      paint();
    },
    /* 게임 페이지가 방을 열거나 닫을 때 알린다 — 대전 중이면 이 코드로 관전할 수 있다 */
    setRoom: function (code) {
      ROOM = /^[A-Za-z0-9]{4}$/.test(String(code || '')) ? String(code).toUpperCase() : '';
      sendBeat();
      return ROOM;
    },
    room: function () { return ROOM; },
    watchUrl: function (game, code) {
      return gameUrl(game || GAME_ID, '?watch=' + encodeURIComponent(String(code || '').toUpperCase()));
    },
    status: function () { return STATUS; },
    refresh: sendBeat,
    debug: function () {
      return {
        ready: Bus.ready(),
        clients: Bus.clients.map(function (c) { return { broker: c.bi, ready: c.ready, ws: c.ws ? c.ws.readyState : -1 }; })
      };
    },
    invite: inviteUser,
    inviteWatch: inviteWatch,
    gameUrl: gameUrl,
    login: function (nick) {
      var v = cleanNick(nick);
      if (v.length < 2) return null;
      if (ME) return ME;
      if (nickOwner(v, null)) return null;     /* 다른 사람이 쓰는 이름이면 거절 */
      ME = { uid: randUid(), nick: v, since: Date.now() };
      saveMe(); nickChanged(); startPresence(); paint(); regSet(ME.uid, v);
      if (IS_PORTAL) { var w = $('#gzModal'); if (w && w.parentNode) w.parentNode.removeChild(w); }
      return ME;
    },
    rename: function (nick) {
      var v = cleanNick(nick);
      if (!ME || v.length < 2) return false;
      if (nickOwner(v, ME.uid)) return false;
      ME.nick = v; saveMe(); nickChanged(); sendBeat(); paint(); regSet(ME.uid, v);
      return true;
    }
  };
})(window);
