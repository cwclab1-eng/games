/* =============================================================================
   gameZONE — 📊 접속 모니터 (portal_monitor.js)

   1) 접속 기록 수집기 — 포털·모든 게임 페이지가 함께 쓴다.
      · 페이지에 들어오면 한 번: 페이지(게임 이름·경로), 유입 경로(referrer 분류),
        닉네임, 기기(모바일/PC·OS), IP(무료 경량 조회 — 실패/시간초과 시 조용히
        unknown), 시각을 작은 기록 하나로 만들어 공용 MQTT 보존 메시지로 올린다.
      · 화면을 보고 있는 동안 40초마다 작은 live 신호(보존 안 함)를 보내
        대시보드에서 실시간 접속자 수를 센다.
      · 외부 유입 주소는 호스트 이름만 기록한다(전체 경로·검색어·쿼리 없음).
      · 이상 징후(대시보드에서 계산):
          ① 초단기 폭주   — 같은 IP에서 1분 안에 15회 이상
          ② 단시간 과다   — 같은 IP에서 10분 안에 40회 이상
          ③ 닉네임 돌려쓰기 — 같은 IP에서 10분 안에 서로 다른 닉네임 4개 이상
      · 차단 목록(IP 또는 기기)이 공용 보존 메시지로 공유되면, 차단된 IP/기기가
        페이지에 들어올 때 앱 레벨 잠금 화면('접근이 제한되었습니다')을 띄운다.
        (GitHub Pages 정적 호스팅 — 서버 방화벽 차단이 아닌 앱 레벨 차단)
      · 관리자(닉네임 '석호'·관리자 세션)와 면제 목록(allow)의 IP는
        이상 징후·자동 차단·잠금에서 항상 제외한다.

   2) 📊 접속 모니터 대시보드 (관리자 전용)
      · 포털 관리자 패널 [📊 접속 모니터] 탭과 /games/monitor/ 전용 주소가
        같은 대시보드(PortalMonitor.dashboard.mount)를 그린다.
      · 실시간 접속자, 오늘 방문/순 방문자(UV), 최근 7일 추이, 유입 경로·게임별
        분포, 기기/OS 분포, 최근 접속 로그, CSV/JSON 내보내기, 초기화,
        이상 징후 경고, IP 차단/해제, 자동 차단(기본 OFF), 내 IP 면제.

   토픽 — portal_presence.js 와 같은 공용 브로커 4곳·같은 버스
      gamezone/v1/cwclab1/mon<NS>            (NS = ?pans= 시험용 접두)
      .../ev/<YYYY-MM-DD>/<eventId>          방문 기록 1건 (retained)
      .../live/<sid>                         실시간 접속 신호 (retained 아님)
      .../ctl                                초기화 시각 (retained)
      .../block                              차단 목록·자동차단 스위치 (retained)
   ============================================================================= */
(function (root) {
  'use strict';
  if (root.PortalMonitor) return;

  var DOC = document;
  var CFG = root.GZ_CFG || {};

  /* ── 시험용 이름공간 (?pans=) — portal_presence.js 와 같은 규칙 ── */
  var NS = '';
  try {
    var nsm = /[?&]pans=([A-Za-z0-9]{1,12})/.exec(location.search);
    if (nsm) NS = '-' + nsm[1].toLowerCase();
    if (NS) { try { sessionStorage.setItem('gz.ns', NS); } catch (e) {} }
    else { try { NS = sessionStorage.getItem('gz.ns') || ''; } catch (e) { NS = ''; } }
  } catch (e) { NS = ''; }

  var BASE = 'gamezone/v1/cwclab1/mon' + NS;
  var EV_PREFIX = BASE + '/ev/';
  var LIVE_PREFIX = BASE + '/live/';
  var CTL_TOPIC = BASE + '/ctl';
  var BLK_TOPIC = BASE + '/block';

  var LS_DID = 'gzmon.did.v1';
  var LS_IP = 'gzmon.ip.v1';
  var LS_PEND = 'gzmon.pend.v1' + (NS || '');
  var LS_RESET = 'gzmon.reset.v1' + (NS || '');
  var LS_BLK = 'gzmon.block.v1' + (NS || '');
  var SS_SID = 'gzmon.sid';
  var SS_PREV = 'gzmon.prev';

  var ADMIN_NICK = '석호';
  var ADMIN_HASH = '53dc2723fb7330433d99f6b934d4f2db1f1223d086975ed25885baf51eacf296';
  var SESS_KEY = 'gamezone.admin.v2';
  var IP_API = 'https://api.ipify.org?format=json';
  var IP_TTL = 10 * 60 * 1000;      /* 같은 기기에서 10분 동안은 다시 조회하지 않는다 */

  /* portal_presence.js 와 같은 공개 브로커 (시험에서는 이 목록을 로컬 주소로 바꿔 끼운다) */
  var BROKERS = [
    { name: 'TBMQ', url: 'wss://demo.tbmq.io/mqtt', user: 'demo' },
    { name: 'EMQX', url: 'wss://broker.emqx.io:8084/mqtt' },
    { name: 'HiveMQ', url: 'wss://broker.hivemq.com:8884/mqtt' },
    { name: 'Mosquitto', url: 'wss://test.mosquitto.org:8081/mqtt' }
  ];
  try { if (root.GZMON_BROKERS && root.GZMON_BROKERS.length) BROKERS = root.GZMON_BROKERS; } catch (e) {}

  var HAS_PRESENCE = !!(root.PortalPresence && root.PortalPresence.bus);

  /* ── 작은 도우미 ─────────────────────────────────────────── */
  function $(s, r) { return (r || DOC).querySelector(s); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function pad2(n) { return (n < 10 ? '0' : '') + n; }
  function dayStr(ts) {
    var d = new Date(ts);
    return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate());
  }
  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { localStorage.setItem(k, v); return true; } catch (e) { return false; } }
  function jget(k) { var v = lsGet(k); if (v == null) return null; try { return JSON.parse(v); } catch (e) { return null; } }
  function jset(k, o) { return lsSet(k, JSON.stringify(o)); }
  function randCode(n) {
    var s = '', buf = null, chars = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
    try { if (root.crypto && root.crypto.getRandomValues) { buf = new Uint32Array(n); root.crypto.getRandomValues(buf); } } catch (e) { buf = null; }
    for (var i = 0; i < n; i++) {
      var v = buf ? buf[i] : Math.floor(Math.random() * 4294967296);
      s += chars.charAt(v % chars.length);
    }
    return s;
  }
  function num(v, d) { var n = Number(v); return isFinite(n) ? n : d; }
  function isIpLike(s) { return /^\d{1,3}(\.\d{1,3}){3}$/.test(String(s || '')) || /^[0-9a-fA-F:]{3,45}$/.test(String(s || '')) && String(s).indexOf(':') >= 0; }
  function bus() { return root.PortalPresence && root.PortalPresence.bus; }
  function busReady() { try { return bus() ? bus().ready() : 0; } catch (e) { return 0; } }

  /* ── 페이지 알아보기 ─────────────────────────────────────── */
  var PAGES = {
    home: { name: '포털 홈', icon: '🏠' },
    matgo: { name: '한판 맞고', icon: '🎴' },
    poker7: { name: '한판 7포커', icon: '🃏' },
    'block-duel': { name: '블록 듀얼', icon: '🧱' },
    match3: { name: 'Match3 낙하형', icon: '💎' },
    'match3-swap': { name: 'Match3 스왑형', icon: '💠' },
    jigsaw: { name: '한판 직소', icon: '🧩' },
    ladder: { name: '한판 사다리', icon: '🪜' },
    letter: { name: '한판 편지지', icon: '💌' },
    slot777: { name: '한판 777 슬롯', icon: '🎰' },
    strike1945: { name: '한판 1945', icon: '✈️' },
    rhythm: { name: '한판 리듬', icon: '🎵' },
    omok: { name: '한판 오목', icon: '⚫' },
    janggi: { name: '한판 장기', icon: '♟️' },
    crossword: { name: '한판 한국사 낱말퍼즐', icon: '📜' },
    shanghai: { name: '한판 상하이', icon: '🀄' },
    land: { name: '한판 땅따먹기', icon: '🗺️' },
    board: { name: '자유게시판', icon: '📝' },
    music: { name: '달빛그대 OST', icon: '🎶' },
    yangitalk: { name: '양이톡', icon: '💬' },
    abalone: { name: '임금님 전복', icon: '🦪' },
    'post-scanner': { name: '우편물 판독기', icon: '📮' },
    whisper: { name: '이어폰 AI 비서', icon: '🎧' },
    monitor: { name: '접속 모니터', icon: '📊' }
  };

  function pageOf(pathname) {
    var p = String(pathname || '/');
    var q = p.replace(/^\/games(?=\/|$)/i, '');       /* GitHub Pages: /games/... → /... */
    if (!q || q === '/' || /^\/index\.html?$/i.test(q)) return { id: 'home', name: PAGES.home.name, icon: PAGES.home.icon };
    var m = /^\/([a-z0-9-]+)(?:\/|$)/i.exec(q);
    var seg = m ? m[1].toLowerCase() : '';
    if (!seg) return { id: 'home', name: PAGES.home.name, icon: PAGES.home.icon };
    var def = PAGES[seg];
    var isAi = /\/ai\.html?$/i.test(q);
    if (isAi) return { id: seg + '-ai', name: (def ? def.name : seg) + ' AI', icon: def ? def.icon : '🎮' };
    if (def) return { id: seg, name: def.name, icon: def.icon };
    return { id: seg, name: seg, icon: '🎮' };
  }
  function pageName(id) {
    if (!id) return '';
    var base = String(id).replace(/-ai$/, '');
    var def = PAGES[base];
    if (!def) return String(id);
    return def.icon + ' ' + def.name + (/-ai$/.test(id) ? ' AI' : '');
  }

  /* ── 유입 경로 분류 ─────────────────────────────────────── */
  var SRC = {
    direct: { label: '직접 접속', icon: '⌨️', color: '#9aa6c4' },
    portal: { label: '포털 홈 경유', icon: '🏠', color: '#ffcb4d' },
    inner: { label: '포털 내 이동', icon: '🔁', color: '#5ad1ff' },
    kakao: { label: '카카오톡', icon: '💬', color: '#ffe066' },
    search: { label: '검색', icon: '🔎', color: '#4ee6a8' },
    external: { label: '외부 링크', icon: '🔗', color: '#b18cff' }
  };
  function rootPath() {
    try { return /^\/games(\/|$)/i.test(location.pathname) ? '/games/' : '/'; } catch (e) { return '/'; }
  }
  function classifyRef(ref) {
    if (!ref) return { src: 'direct', host: '' };
    var u;
    try { u = new URL(ref, location.href); } catch (e) { return { src: 'external', host: '' }; }
    var host = String(u.hostname || '').slice(0, 60);
    try {
      if (u.origin === location.origin) {
        var path = u.pathname || '/';
        var pt = path.replace(/\/index\.html?$/i, '/');
        var rp = rootPath();
        if (pt === rp || pt === '/' || pt === rp.replace(/\/$/, '')) return { src: 'portal', host: '' };
        return { src: 'inner', host: '' };
      }
    } catch (e) {}
    var h = host.toLowerCase();
    if (/kakao|kko\.to|kakaotalk/.test(h)) return { src: 'kakao', host: host };
    if (/(^|\.)(google|naver|daum|bing|yahoo|yandex|zum|nate)\./.test(h) || h === 'google.com' || h === 'naver.com') return { src: 'search', host: host };
    return { src: 'external', host: host };
  }

  /* ── 기기 구분 ──────────────────────────────────────────── */
  var OS = {
    android: { label: 'Android', icon: '📱', k: 'm' },
    ios: { label: 'iOS', icon: '📱', k: 'm' },
    windows: { label: 'Windows', icon: '💻', k: 'p' },
    mac: { label: 'macOS', icon: '💻', k: 'p' },
    linux: { label: 'Linux', icon: '💻', k: 'p' },
    other: { label: '기타', icon: '❓', k: 'p' }
  };
  function deviceInfo() {
    var ua = String((root.navigator && navigator.userAgent) || '');
    var os = 'other';
    if (/Android/i.test(ua)) os = 'android';
    else if (/iPhone|iPad|iPod/i.test(ua)) os = 'ios';
    else if (/Windows/i.test(ua)) os = 'windows';
    else if (/Mac OS X|Macintosh/i.test(ua)) os = (navigator.maxTouchPoints > 1) ? 'ios' : 'mac';
    else if (/Linux|X11|CrOS/i.test(ua)) os = 'linux';
    return { k: OS[os].k, os: os };
  }

  /* ── 세션·기기·IP ───────────────────────────────────────── */
  function sessionId() {
    try {
      var s = sessionStorage.getItem(SS_SID);
      if (s) return s;
      s = 's' + randCode(8).toLowerCase();
      sessionStorage.setItem(SS_SID, s);
      return s;
    } catch (e) { return 's' + randCode(8).toLowerCase(); }
  }
  function deviceId() {
    var d = lsGet(LS_DID);
    if (d && /^d[0-9a-z]{6,}$/.test(d)) return d;
    d = 'd' + randCode(10).toLowerCase();
    lsSet(LS_DID, d);
    return d;
  }
  var MY_IP = '';
  function readIpCache() {
    var c = jget(LS_IP);
    if (c && c.ip && typeof c.ip === 'string' && (Date.now() - (c.ts || 0)) < IP_TTL) return c.ip;
    return '';
  }
  function parseIpText(t) {
    t = String(t || '').trim();
    try { var j = JSON.parse(t); if (j && j.ip) t = String(j.ip).trim(); } catch (e) {}
    return isIpLike(t) ? t.slice(0, 45) : '';
  }
  var IP_WAITERS = [], IP_BUSY = false;
  /* IP 를 조용히 조회한다. 실패·차단·시간초과는 '' (unknown) — 페이지에는 아무 영향 없다. */
  function fetchIp(cb) {
    var cached = readIpCache();
    if (cached) { MY_IP = cached; if (cb) setTimeout(function () { cb(cached); }, 0); return; }
    if (typeof cb === 'function') IP_WAITERS.push(cb);
    if (IP_BUSY) return;
    IP_BUSY = true;
    function finish(ip) {
      IP_BUSY = false;
      if (ip) { MY_IP = ip; jset(LS_IP, { ip: ip, ts: Date.now() }); }
      var ws = IP_WAITERS; IP_WAITERS = [];
      for (var i = 0; i < ws.length; i++) { try { ws[i](ip || ''); } catch (e) {} }
    }
    if (!root.fetch) { finish(''); return; }
    var ctl = null, done = false;
    var timer = setTimeout(function () { if (done) return; done = true; try { ctl && ctl.abort(); } catch (e) {} finish(''); }, 2500);
    try {
      ctl = typeof AbortController === 'function' ? new AbortController() : null;
      root.fetch(IP_API, { method: 'GET', cache: 'no-store', signal: ctl ? ctl.signal : undefined })
        .then(function (r) { return r && r.ok ? r.text() : ''; })
        .then(function (t) { if (done) return; done = true; clearTimeout(timer); finish(parseIpText(t)); },
              function () { if (done) return; done = true; clearTimeout(timer); finish(''); });
    } catch (e) { if (!done) { done = true; clearTimeout(timer); finish(''); } }
  }

  /* ── 기존 버스가 없을 때의 1회용 MQTT (letter·slot777·board·music) ── */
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
  function brokerOnce(br, mode, payload, cb) {
    /* mode 'pub'  : CONNACK 뒤 payload([{topic,text,retain}]) 를 올리고 닫는다
       mode 'sub'  : CONNACK 뒤 topic 을 구독해 첫 메시지를 cb(text, ok) 로 넘기고 닫는다 */
    var done = false, ws = null;
    var timer = setTimeout(function () { finish(false, ''); }, mode === 'sub' ? 4200 : 4500);
    function finish(ok, text) { if (done) return; done = true; clearTimeout(timer); try { ws && ws.close(); } catch (e) {} cb(ok, text); }
    try { ws = new WebSocket(br.url, 'mqtt'); } catch (e) { finish(false, ''); return; }
    try { ws.binaryType = 'arraybuffer'; } catch (e) {}
    ws.onopen = function () {
      try {
        var flags = 2 | (br.user ? 0x80 : 0);
        var body = [0, 4, 77, 81, 84, 84, 4, flags, 0, 45].concat(mqStr('gzm' + randCode(10)));
        if (br.user) body = body.concat(mqStr(br.user));
        ws.send(mqPkt(1, 0, body));
      } catch (e) { finish(false, ''); }
    };
    ws.onmessage = function (ev) {
      try {
        var d = ev.data, b = (d && d.byteLength != null) ? new Uint8Array(d) : null;
        if (!b || b.length < 2) return;
        var type = b[0] >> 4;
        if (type === 2) {                                  /* CONNACK — 고정 헤더 뒤 [flags, return code] */
          var co = 1;
          while (co < b.length && (b[co] & 0x80)) co++;
          co++;
          var rc = b.length > co + 1 ? b[co + 1] : 0;
          if (rc !== 0) { finish(false, ''); return; }
          if (mode === 'pub') {
            for (var i = 0; i < payload.length; i++) {
              var p = payload[i];
              ws.send(mqPkt(3, p.retain ? 1 : 0, mqStr(p.topic).concat(Array.prototype.slice.call(utf8(p.text)))));
            }
            setTimeout(function () { try { ws.send(new Uint8Array([0xe0, 0])); } catch (e) {} finish(true, ''); }, 180);
          } else {
            ws.send(mqPkt(8, 2, [0, 1].concat(mqStr(payload)).concat([0])));
          }
        } else if (type === 3 && mode === 'sub') {         /* PUBLISH */
          if (b.length < 2) return;
          var off = 2;                                     /* QoS0 — 남은 길이(varint) 뒤부터 */
          var mult = 1, val = 0, k = 1;
          while (k < b.length) { var dd = b[k++]; val += (dd & 127) * mult; mult *= 128; if (!(dd & 128)) break; }
          off = k;
          if (b.length < off + 2) return;
          var tl = (b[off] << 8) | b[off + 1]; off += 2 + tl;
          var txt = '';
          try {
            var pl = b.subarray(off);
            txt = TD ? TD.decode(pl) : decodeURIComponent(escape(String.fromCharCode.apply(null, pl)));
          } catch (e) { txt = ''; }
          finish(true, txt);
        }
      } catch (e) { finish(false, ''); }
    };
    ws.onerror = function () { finish(false, ''); };
    ws.onclose = function () { finish(false, ''); };
  }
  function oneShotPublish(pubs, cb) {
    var i = 0, ok = 0, cbDone = false;
    function end() { if (cbDone) return; cbDone = true; if (cb) cb(ok); }
    (function next() {
      if (i >= BROKERS.length || ok >= 2) return end();
      var br = BROKERS[i++];
      brokerOnce(br, 'pub', pubs, function (success) { if (success) ok++; next(); });
    })();
  }
  function oneShotRead(topic, cb) {
    var i = 0;
    (function next() {
      if (i >= BROKERS.length) { cb('', false); return; }
      var br = BROKERS[i++];
      brokerOnce(br, 'sub', topic, function (ok, text) {
        if (ok && text) cb(text, true); else next();
      });
    })();
  }

  /* ── 밀린 기록(pending) — 올리지 못한 기록은 다음 페이지에서 다시 올린다 ── */
  function loadPending() {
    var a = jget(LS_PEND);
    return (a && a.length) ? a : [];
  }
  function savePending(ev) {
    var a = loadPending();
    for (var i = 0; i < a.length; i++) if (a[i] && a[i].id === ev.id) return;
    a.push(ev);
    if (a.length > 25) a = a.slice(-25);
    jset(LS_PEND, a);
  }
  function dropPending(id) {
    var a = loadPending(), b = [];
    for (var i = 0; i < a.length; i++) if (a[i] && a[i].id !== id) b.push(a[i]);
    jset(LS_PEND, b);
  }
  function clearPending() { jset(LS_PEND, []); }
  function evTopic(ev) { return EV_PREFIX + String(ev.day || dayStr(ev.ts)).slice(0, 10) + '/' + ev.id; }
  function evText(ev) { return JSON.stringify(ev); }
  function pendingPubs() {
    var a = loadPending(), out = [];
    for (var i = 0; i < a.length; i++) {
      if (!a[i] || !a[i].id) continue;
      out.push({ topic: evTopic(a[i]), text: evText(a[i]), retain: true });
    }
    return out;
  }

  /* ── 차단 목록 상태 (모든 페이지 공통) ─────────────────────── */
  var BLK = { at: 0, auto: false, list: {}, allow: {} };
  function cleanKey(k) { return String(k || '').trim().slice(0, 64); }
  function cleanBlock(r) {
    var out = { at: num(r && r.at, 0), auto: !!(r && r.auto), list: {}, allow: {} };
    if (r && r.list && typeof r.list === 'object') {
      var n = 0;
      for (var k in r.list) {
        if (n++ > 200) break;
        var kk = cleanKey(k); if (!kk) continue;
        var e = r.list[k] || {};
        out.list[kk] = { at: num(e.at, 0), why: String(e.why || '').slice(0, 160), src: e.src === 'auto' ? 'auto' : 'manual' };
      }
    }
    if (r && r.allow && typeof r.allow === 'object') {
      var m = 0;
      for (var k2 in r.allow) {
        if (m++ > 200) break;
        var ak = cleanKey(k2); if (!ak) continue;
        out.allow[ak] = { at: num((r.allow[k2] || {}).at, 0) };
      }
    }
    return out;
  }
  function loadBlockCache() { var c = jget(LS_BLK); return c ? cleanBlock(c) : null; }
  function saveBlockCache() { jset(LS_BLK, BLK); }

  function currentProfile() {
    var p = null;
    try { if (root.PortalPresence && root.PortalPresence.me) p = root.PortalPresence.me(); } catch (e) {}
    if (p && p.nick) return p;
    try { var raw = jget('gamezone.profile.v1'); if (raw && raw.nick) return raw; } catch (e) {}
    return null;
  }
  function isAdminClient() {
    var p = currentProfile();
    if (!p || String(p.nick || '').trim() !== ADMIN_NICK) return false;
    try { if (root.PortalAdmin && root.PortalAdmin.isAdmin) return !!root.PortalAdmin.isAdmin(); } catch (e) {}
    try {
      var s = jget(SESS_KEY);
      return !!(s && s.ok && s.hash === ADMIN_HASH && String(s.nick || '') === ADMIN_NICK);
    } catch (e) { return false; }
  }
  function isExemptNick(nick) { return String(nick || '').trim() === ADMIN_NICK; }
  function isBlockedSelf(ip, did) {
    if (isAdminClient()) return false;                    /* 관리자(석호 로그인 세션)는 절대 차단하지 않는다 */
    var p = currentProfile();
    if (p && isExemptNick(p.nick)) return false;          /* 닉네임 '석호'는 잠금 대상에서 제외 */
    if (ip && BLK.allow[ip]) return false;
    if (did && BLK.allow['dev:' + did]) return false;
    if (ip && BLK.list[ip]) return true;
    if (did && BLK.list['dev:' + did]) return true;
    return false;
  }
  function showLock(why) {
    if (DOC.getElementById('gzmonLock')) return;
    var prev = DOC.getElementById('gzmonLockStyle');
    if (!prev) {
      var st = DOC.createElement('style'); st.id = 'gzmonLockStyle';
      st.textContent = '#gzmonLock{position:fixed;inset:0;z-index:2147483646;display:flex;align-items:center;justify-content:center;padding:28px;'
        + 'background:radial-gradient(900px 600px at 50% 0%,rgba(255,138,92,.16),transparent 60%),#070a12;color:#eef2ff;'
        + 'font:15px/1.6 "Pretendard","Apple SD Gothic Neo","Malgun Gothic",system-ui,sans-serif;text-align:center}'
        + '#gzmonLock .box{max-width:340px}#gzmonLock .ico{font-size:44px;line-height:1}'
        + '#gzmonLock h2{margin:14px 0 8px;font-size:21px;font-weight:900}'
        + '#gzmonLock p{margin:0 0 10px;font-size:13px;color:#9aa6c4}';
      (DOC.head || DOC.documentElement).appendChild(st);
    }
    var d = DOC.createElement('div');
    d.id = 'gzmonLock';
    d.setAttribute('role', 'alertdialog');
    d.innerHTML = '<div class="box"><div class="ico">🚫</div>'
      + '<h2>접근이 제한되었습니다</h2>'
      + '<p>관리자가 이 접속(IP·기기)의 이용을 제한했습니다.<br>게임·대전·게시판을 이용할 수 없습니다.</p>'
      + '<p style="font-size:11.5px;color:#6d789a">정적 호스팅(GitHub Pages) 위에서 페이지가 스스로 띄우는 앱 레벨 차단입니다.<br>문의: 포털 관리자</p></div>';
    (DOC.body || DOC.documentElement).appendChild(d);
    try { DOC.documentElement.style.overflow = 'hidden'; } catch (e) {}
    root.__gzmonLocked = true;
    if (why) d.setAttribute('data-why', String(why).slice(0, 80));
  }
  function applyBlockDoc(r) {
    var doc = cleanBlock(r);
    if (doc.at && doc.at < BLK.at) return false;          /* 더 새로운 문서만 반영 */
    BLK = doc;
    saveBlockCache();
    checkBlock();
    return true;
  }
  function onBlockMsg(text) {
    var r = null;
    try { r = JSON.parse(text); } catch (e) { return; }
    if (!r || r.t !== 'block') return;
    applyBlockDoc(r);
    scheduleRender();
  }
  function checkBlock() {
    var did = '';
    try { did = lsGet(LS_DID) || ''; } catch (e) {}
    var ip = MY_IP || readIpCache();
    if (isBlockedSelf(ip, did)) showLock('');
  }

  /* ── 방문 기록 1건 만들기·올리기 ─────────────────────────── */
  var LAST_EV = null, PUB_COUNT = 0;
  function buildEvent(pg, ip) {
    var now = Date.now();
    var prof = currentProfile();
    var prev = null;
    try { prev = JSON.parse(sessionStorage.getItem(SS_PREV) || 'null'); } catch (e) {}
    var fr = (prev && prev.id && prev.id !== pg.id) ? String(prev.name || '').slice(0, 40) : '';
    var ref = '';
    try { ref = DOC.referrer || ''; } catch (e) {}
    var cls = classifyRef(ref);
    var dev = deviceInfo();
    var sid = sessionId();
    var did = deviceId();
    var uid = (prof && prof.uid) ? String(prof.uid).slice(0, 32) : '';
    var nick = (prof && prof.nick) ? String(prof.nick).replace(/\s+/g, ' ').trim().slice(0, 24) : '';
    var ev = {
      t: 'v', v: 1,
      id: String(now).slice(-9) + randCode(4).toLowerCase(),
      ts: now,
      day: dayStr(now),
      g: pg.id,
      n: pg.name,
      p: String(location.pathname || '').slice(0, 80),
      fr: fr,
      src: cls.src,
      rh: cls.host,
      uid: uid,
      nick: nick,
      vk: uid || (did ? 'd:' + did : 's:' + sid),
      did: did,
      ip: ip && isIpLike(ip) ? ip : '',
      dk: dev.k,
      dos: dev.os,
      sid: sid,
      adm: isAdminClient() ? 1 : 0
    };
    try { sessionStorage.setItem(SS_PREV, JSON.stringify({ id: pg.id, name: pg.name })); } catch (e) {}
    return ev;
  }
  function liveText(ev) {
    return JSON.stringify({ t: 'p', sid: ev.sid, nick: ev.nick, g: ev.g, n: ev.n, ts: ev.ts });
  }
  function startLiveLoop(ev) {
    var sid = ev.sid, lastPing = 0;
    function ping() {
      try { if (DOC.hidden) return; } catch (e) {}
      var b = bus();
      if (!b || b.ready() <= 0) return;
      lastPing = Date.now();
      b.publish(LIVE_PREFIX + sid, JSON.stringify({ t: 'p', sid: sid, nick: ev.nick, g: ev.g, n: ev.n, ts: Date.now() }), false);
    }
    /* 대시보드가 [누구 있나요?] 신호(who)를 보내면 바로 응답한다 — 실시간 접속자 수 즉시 반영 */
    try {
      bus().watch(LIVE_PREFIX + 'who', function (text) {
        if (Date.now() - lastPing < 400) return;
        ping();
      });
    } catch (e) {}
    setInterval(ping, 40000);
    try {
      DOC.addEventListener('visibilitychange', function () { if (!DOC.hidden) ping(); });
      root.addEventListener('pagehide', function () {
        var b = bus();
        if (b && b.ready() > 0) b.publish(LIVE_PREFIX + sid, JSON.stringify({ t: 'b', sid: sid }), false);
      });
    } catch (e) {}
  }
  function flushPendingViaBus(b) {
    var a = loadPending();
    for (var i = 0; i < a.length; i++) {
      var ev = a[i]; if (!ev || !ev.id) continue;
      var n = b.publish(evTopic(ev), evText(ev), true);
      if (n > 0) { dropPending(ev.id); PUB_COUNT++; }
    }
  }
  function waitBusReady(ms, cb) {
    var t0 = Date.now();
    (function loop() {
      var b = bus();
      if (b && b.ready() > 0) { cb(true); return; }
      if (Date.now() - t0 >= ms) { cb(false); return; }
      setTimeout(loop, 250);
    })();
  }

  function startCollector() {
    var pg = pageOf(location.pathname);
    if (!pg || pg.id === 'monitor') return;              /* 관리자 대시보드 자체는 기록하지 않는다 */

    /* 차단 목록 캐시를 먼저 읽고, 공용 차단 문서를 구독한다 */
    var cachedBlk = loadBlockCache();
    if (cachedBlk) BLK = cachedBlk;
    if (HAS_PRESENCE) {
      try { bus().watch(BLK_TOPIC, onBlockMsg); } catch (e) {}
    } else {
      oneShotRead(BLK_TOPIC, function (text) { if (text) onBlockMsg(text); });
    }
    checkBlock();

    fetchIp(function (ip) {
      var ev = buildEvent(pg, ip);
      LAST_EV = ev;
      savePending(ev);                                   /* 먼저 챙겨 둔다 — 연결 전에 나가더라도 다음 페이지에서 올라간다 */
      checkBlock();
      if (HAS_PRESENCE) {
        waitBusReady(45000, function (ok) {
          if (!ok) return;
          var b = bus();
          flushPendingViaBus(b);
          var n = b.publish(evTopic(ev), evText(ev), true);
          if (n > 0) { dropPending(ev.id); PUB_COUNT++; }
          b.publish(LIVE_PREFIX + ev.sid, liveText(ev), false);
        });
        startLiveLoop(ev);
      } else {
        var pubs = pendingPubs();
        var has = false;
        for (var i = 0; i < pubs.length; i++) if (pubs[i].topic === evTopic(ev)) has = true;
        if (!has) pubs.push({ topic: evTopic(ev), text: evText(ev), retain: true });
        pubs.push({ topic: LIVE_PREFIX + ev.sid, text: liveText(ev), retain: false });
        oneShotPublish(pubs, function (n) {
          if (n > 0) { clearPending(); PUB_COUNT++; }
        });
      }
    });
  }

  /* ══════════════════════════════════════════════════════════
     이상 징후 탐지 (순수 함수 — 시험에서 직접 부를 수 있다)
     ══════════════════════════════════════════════════════════ */
  var R_BURST1 = 15, W_BURST1 = 60 * 1000;
  var R_BURST10 = 40, W_BURST10 = 10 * 60 * 1000;
  var R_NICK = 4, W_NICK = 10 * 60 * 1000;

  function maxWindowCount(evs, win) {
    var j = 0, best = 0;
    for (var i = 0; i < evs.length; i++) {
      while (evs[i].ts - evs[j].ts >= win) j++;
      if (i - j + 1 > best) best = i - j + 1;
    }
    return best;
  }
  function maxWindowDistinctNicks(evs, win) {
    var j = 0, best = 0, cnt = {}, distinct = 0;
    for (var i = 0; i < evs.length; i++) {
      var nk = evs[i].nick;
      if (nk) { if (!cnt[nk]) { cnt[nk] = 0; distinct++; } cnt[nk]++; }
      while (evs[i].ts - evs[j].ts >= win) {
        var rn = evs[j].nick;
        if (rn) { cnt[rn]--; if (cnt[rn] <= 0) { delete cnt[rn]; distinct--; } }
        j++;
      }
      if (distinct > best) best = distinct;
    }
    return best;
  }
  function groupKeyOf(e) {
    if (e.ip && e.ip !== 'unknown') return e.ip;
    return 'dev:' + String(e.did || e.vk || e.sid || '?').slice(0, 40);
  }
  /* events: 방문 기록 배열 · opt: { now, resetAt, allow, list } */
  function anomalies(events, opt) {
    opt = opt || {};
    var now = num(opt.now, Date.now());
    var resetAt = num(opt.resetAt, 0);
    var allow = opt.allow || {}, list = opt.list || {};
    var minTs = now - 10 * 60 * 1000;
    var groups = {};
    for (var i = 0; i < events.length; i++) {
      var e = events[i];
      if (!e || e.t !== 'v') continue;
      if (e.ts <= resetAt || e.ts < minTs) continue;
      if (e.adm || isExemptNick(e.nick)) continue;        /* 관리자(석호)는 언제나 제외 */
      var key = groupKeyOf(e);
      if (allow[key]) continue;
      if (e.ip && allow[e.ip]) continue;
      (groups[key] = groups[key] || []).push(e);
    }
    var out = [];
    for (var k in groups) {
      var evs = groups[k].slice().sort(function (a, b) { return a.ts - b.ts; });
      var c1 = maxWindowCount(evs, W_BURST1);
      var c10 = maxWindowCount(evs, W_BURST10);
      var nk = maxWindowDistinctNicks(evs, W_NICK);
      var reasons = [];
      if (c1 >= R_BURST1) reasons.push({ code: 'burst1', label: '초단기 폭주', text: '1분 안에 ' + c1 + '회 접속' });
      if (c10 >= R_BURST10) reasons.push({ code: 'burst10', label: '단시간 과다', text: '10분 안에 ' + c10 + '회 접속' });
      if (nk >= R_NICK) reasons.push({ code: 'nick4', label: '닉네임 돌려쓰기', text: '10분 안에 닉네임 ' + nk + '개' });
      if (!reasons.length) continue;
      var nicks = [], seen = {};
      for (var j = evs.length - 1; j >= 0 && nicks.length < 6; j--) {
        var nn = evs[j].nick || '';
        if (nn && !seen[nn]) { seen[nn] = 1; nicks.push(nn); }
      }
      out.push({
        key: k,
        isIp: k.indexOf('dev:') !== 0,
        c1: c1, c10: c10, nk: nk,
        reasons: reasons,
        lastTs: evs[evs.length - 1].ts,
        blocked: !!(list[k] && !allow[k]),
        nicks: nicks
      });
    }
    out.sort(function (a, b) { return b.lastTs - a.lastTs; });
    return out;
  }

  /* ══════════════════════════════════════════════════════════
     📊 접속 모니터 대시보드
     ══════════════════════════════════════════════════════════ */
  var D = {
    mountedEl: null, opts: null, subscribed: false, timer: 0, renderT: 0,
    events: {}, topics: {}, live: {}, held: {},
    resetAt: num(jget(LS_RESET) && jget(LS_RESET).at, 0),
    range: '7d', game: '', clearArm: 0, autoBusy: 0,
    selfIp: '', lastAnomalies: [], block: { at: 0, auto: false, list: {}, allow: {} }
  };
  (function () {
    var c = loadBlockCache();
    if (c) D.block = c;
    var r = jget(LS_RESET);
    if (r && r.at) D.resetAt = Math.max(D.resetAt, num(r.at, 0));
  })();

  function isAdminOk() { try { return !!(root.PortalAdmin && root.PortalAdmin.isAdmin && root.PortalAdmin.isAdmin()); } catch (e) { return false; } }

  function cleanEvent(x) {
    if (!x || typeof x !== 'object' || x.t !== 'v') return null;
    var ts = num(x.ts, 0); if (!ts) return null;
    var g = String(x.g || '?').slice(0, 32);
    var n = String(x.n || g).slice(0, 40);
    var src = SRC[String(x.src || '')] ? String(x.src) : 'direct';
    var dos = OS[String(x.dos || '')] ? String(x.dos) : 'other';
    return {
      t: 'v', id: String(x.id || '').slice(0, 40), ts: ts, day: String(x.day || dayStr(ts)).slice(0, 10),
      g: g, n: n, p: String(x.p || '').slice(0, 80), fr: String(x.fr || '').slice(0, 40),
      src: src, rh: String(x.rh || '').slice(0, 60),
      uid: String(x.uid || '').slice(0, 32), nick: String(x.nick || '').slice(0, 24),
      vk: String(x.vk || x.sid || '').slice(0, 48), did: String(x.did || '').slice(0, 32),
      ip: isIpLike(x.ip) ? String(x.ip).slice(0, 45) : '',
      dk: x.dk === 'p' ? 'p' : 'm', dos: dos,
      sid: String(x.sid || '').slice(0, 40), adm: x.adm ? 1 : 0
    };
  }
  function ensureSubscribed() {
    if (D.subscribed) return;
    D.subscribed = true;
    if (!HAS_PRESENCE) return;
    var b = bus();
    b.watch(EV_PREFIX + '#', onEvMsg);
    b.watch(LIVE_PREFIX + '+', onLiveMsg);
    b.watch(CTL_TOPIC, onCtlMsg);
    b.watch(BLK_TOPIC, onDashBlock);
    fetchIp(function (ip) { D.selfIp = ip || ''; scheduleRender(); });
  }
  /* 대시보드의 차단 목록 — 전역 BLK(잠금 판정용)와 같은 내용을 이 화면에도 반영한다 */
  function onDashBlock(text) {
    var r = null;
    try { r = JSON.parse(text); } catch (e) { return; }
    if (!r || r.t !== 'block') return;
    var doc = cleanBlock(r);
    if (doc.at && doc.at < D.block.at) return;
    D.block = doc;
    saveBlockCache();
    if (doc.at && doc.at >= BLK.at) BLK = doc;
    scheduleRender();
  }
  function onEvMsg(text, topic) {
    if (!topic || topic.indexOf(EV_PREFIX) !== 0) return;
    if (D.topics[topic] === text) return;
    D.topics[topic] = text;
    var ev = null;
    try { ev = cleanEvent(JSON.parse(text)); } catch (e) { ev = null; }
    if (!ev || !ev.id) return;
    if (ev.ts <= D.resetAt) return;
    if (D.events[ev.id] && D.events[ev.id].ts >= ev.ts) return;
    D.events[ev.id] = ev;
    scheduleRender();
  }
  function onLiveMsg(text, topic) {
    var m = null;
    try { m = JSON.parse(text); } catch (e) { return; }
    if (!m || !m.sid) return;
    var sid = String(m.sid).slice(0, 40);
    if (m.t === 'b') { if (D.live[sid]) { delete D.live[sid]; scheduleRender(); } return; }
    if (m.t !== 'p') return;
    D.live[sid] = { seen: Date.now(), nick: String(m.nick || '').slice(0, 24), g: String(m.g || '').slice(0, 32), n: String(m.n || '').slice(0, 40) };
    scheduleRender();
  }
  function onCtlMsg(text) {
    var r = null; try { r = JSON.parse(text); } catch (e) { return; }
    if (r && r.t === 'ctl' && num(r.resetAt, 0) > D.resetAt) {
      D.resetAt = num(r.resetAt, 0);
      jset(LS_RESET, { at: D.resetAt });
      pruneOld();
      scheduleRender();
    }
  }
  function pruneOld() {
    for (var id in D.events) if (!D.events[id] || D.events[id].ts <= D.resetAt) delete D.events[id];
  }
  function scheduleRender() {
    if (!D.mountedEl || D.renderT) return;
    D.renderT = setTimeout(function () { D.renderT = 0; try { render(); } catch (e) {} }, 220);
  }

  function allEvents() {
    var out = [];
    for (var id in D.events) { var e = D.events[id]; if (e && e.ts > D.resetAt) out.push(e); }
    out.sort(function (a, b) { return b.ts - a.ts; });
    return out;
  }
  function last7Keys(now) {
    var arr = [], d = new Date(now);
    for (var i = 6; i >= 0; i--) {
      var t = new Date(d.getFullYear(), d.getMonth(), d.getDate() - i, 12, 0, 0);
      arr.push(dayStr(t.getTime()));
    }
    return arr;
  }
  function liveAlive(now) {
    var n = 0, cut = now - 90000;
    for (var sid in D.live) if (D.live[sid] && D.live[sid].seen >= cut) n++;
    return n;
  }
  function inRange(e, range, today, d7) {
    if (range === 'today') return e.day === today;
    if (range === '7d') return d7.indexOf(e.day) >= 0;
    return true;
  }
  function uniq(arr) { var o = {}, n = 0; for (var i = 0; i < arr.length; i++) { if (!o[arr[i]]) { o[arr[i]] = 1; n++; } } return n; }

  function statsNow(now) {
    var evs = allEvents();
    var today = dayStr(now), d7 = last7Keys(now);
    var tEvs = [], d7Evs = [];
    for (var i = 0; i < evs.length; i++) {
      if (evs[i].day === today) tEvs.push(evs[i]);
      if (d7.indexOf(evs[i].day) >= 0) d7Evs.push(evs[i]);
    }
    var byDay = {};
    for (var k = 0; k < d7.length; k++) byDay[d7[k]] = { pv: 0, uvs: {} };
    for (var j = 0; j < evs.length; j++) {
      var e = evs[j];
      if (byDay[e.day]) { byDay[e.day].pv++; byDay[e.day].uvs[e.vk || e.sid || '?'] = 1; }
    }
    var live = liveAlive(now);
    var todayUV = {}, allUV = {};
    for (var a = 0; a < tEvs.length; a++) todayUV[tEvs[a].vk || tEvs[a].sid || '?'] = 1;
    for (var b = 0; b < evs.length; b++) allUV[evs[b].vk || evs[b].sid || '?'] = 1;
    var d7UV = {};
    for (var c = 0; c < d7Evs.length; c++) d7UV[d7Evs[c].vk || d7Evs[c].sid || '?'] = 1;
    return {
      now: now, today: today, d7: d7, events: evs,
      live: live, todayPV: tEvs.length, todayUV: Object.keys(todayUV).length,
      d7PV: d7Evs.length, d7UV: Object.keys(d7UV).length,
      allPV: evs.length, allUV: Object.keys(allUV).length,
      byDay: byDay
    };
  }

  /* ── 이상 징후·차단 상태 ─────────────────────────────────── */
  function curAnomalies(now) {
    return anomalies(allEvents(), { now: now, resetAt: D.resetAt, allow: D.block.allow, list: D.block.list });
  }
  function publishBlock() {
    D.block.at = Date.now();
    saveBlockCache();
    try { BLK = cleanBlock(D.block); } catch (e) {}
    var b = bus();
    if (!b || b.ready() <= 0) return 0;
    return b.publish(BLK_TOPIC, { t: 'block', at: D.block.at, auto: !!D.block.auto, list: D.block.list, allow: D.block.allow }, true);
  }
  function setBlockedKey(key, on, why, src) {
    key = cleanKey(key); if (!key) return false;
    if (!isAdminOk()) return false;
    if (on) {
      if (key === D.selfIp) return false;                    /* 내 IP 는 자동으로 막지 않는다 */
      D.block.list[key] = { at: Date.now(), why: String(why || '').slice(0, 160), src: src === 'auto' ? 'auto' : 'manual' };
    } else {
      delete D.block.list[key];
    }
    publishBlock();
    scheduleRender();
    return true;
  }
  function toggleAuto(on) {
    if (!isAdminOk()) return false;
    D.block.auto = !!on;
    publishBlock();
    scheduleRender();
    return true;
  }
  function addAllow(key) {
    key = cleanKey(key); if (!key || !isAdminOk()) return false;
    D.block.allow[key] = { at: Date.now() };
    publishBlock();
    scheduleRender();
    return true;
  }
  function delAllow(key) {
    key = cleanKey(key); if (!key || !isAdminOk()) return false;
    delete D.block.allow[key];
    publishBlock();
    scheduleRender();
    return true;
  }
  function maybeAutoBlock(anoms) {
    if (!D.block.auto) return;
    for (var i = 0; i < anoms.length; i++) {
      var a = anoms[i];
      if (a.blocked) continue;
      if (a.key === D.selfIp) continue;
      if (D.block.allow[a.key]) continue;
      var why = a.reasons.map(function (r) { return r.label + '(' + r.text + ')'; }).join(' · ');
      D.block.list[a.key] = { at: Date.now(), why: why.slice(0, 160), src: 'auto' };
      publishBlock();
    }
  }

  /* ── 화면 그리기 ────────────────────────────────────────── */
  function css() {
    if (DOC.getElementById('gzmStyle')) return;
    var s = DOC.createElement('style');
    s.id = 'gzmStyle';
    s.textContent = [
      '.gzm{container-type:inline-size;color:#eef2ff;font:13.5px/1.5 "Pretendard","Apple SD Gothic Neo","Malgun Gothic",system-ui,sans-serif;display:flex;flex-direction:column;gap:12px}',
      '.gzm *{box-sizing:border-box}',
      '.gzm-head{display:flex;align-items:flex-start;gap:10px;flex-wrap:wrap}',
      '.gzm-ttl{display:flex;align-items:center;gap:9px;flex:1 1 180px;min-width:0}',
      '.gzm-ttl .ico{width:40px;height:40px;flex:0 0 auto;border-radius:13px;display:grid;place-items:center;font-size:21px;background:linear-gradient(150deg,rgba(255,203,77,.28),rgba(90,209,255,.16));border:1px solid rgba(255,203,77,.4)}',
      '.gzm-ttl h2{margin:0;font-size:18px;font-weight:900;letter-spacing:-.01em;line-height:1.2}',
      '.gzm-ttl p{margin:2px 0 0;font-size:11.5px;color:#9aa6c4}',
      '.gzm.compact .gzm-ttl h2{font-size:15.5px}.gzm.compact .gzm-ttl .ico{width:34px;height:34px;font-size:18px;border-radius:11px}',
      '.gzm-acts{display:flex;gap:6px;flex-wrap:wrap;align-items:center}',
      '.gzm-b{font:inherit;font-size:11.5px;font-weight:800;color:#dbe6ff;background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.15);border-radius:999px;padding:6px 10px;cursor:pointer;white-space:nowrap}',
      '.gzm-b:hover{background:rgba(255,255,255,.12)}',
      '.gzm-b.on{background:linear-gradient(140deg,#ffcb4d,#ffe9a8);color:#0a0d15;border-color:transparent}',
      '.gzm-b.danger{color:#ffb3b3;border-color:rgba(255,120,120,.4)}',
      '.gzm-b.arm{background:linear-gradient(140deg,#ff6b6b,#ffb3b3);color:#1a0505;border-color:transparent}',
      '.gzm-b.ok{color:#9ef0c4;border-color:rgba(78,230,168,.38)}',
      '.gzm-b[disabled]{opacity:.45;cursor:default}',
      '.gzm-conn{font-size:11px;font-weight:800;color:#9ef0c4;display:inline-flex;align-items:center;gap:4px;padding:5px 9px;border-radius:999px;background:rgba(78,230,168,.09);border:1px solid rgba(78,230,168,.24);white-space:nowrap}',
      '.gzm-conn.off{color:#ffd479;background:rgba(255,203,77,.08);border-color:rgba(255,203,77,.25)}',
      '.gzm-anom{border-radius:16px;padding:12px 13px;background:linear-gradient(140deg,rgba(255,107,107,.16),rgba(255,203,77,.07));border:1px solid rgba(255,107,107,.42);display:flex;flex-direction:column;gap:9px}',
      '.gzm-anom.none{background:rgba(255,255,255,.035);border:1px dashed rgba(255,255,255,.14);flex-direction:row;align-items:center;gap:8px;flex-wrap:wrap;padding:9px 12px}',
      '.gzm-anom h3{margin:0;font-size:13.5px;font-weight:900;display:flex;align-items:center;gap:6px;flex-wrap:wrap}',
      '.gzm-anom h3 .cnt{font-size:10.5px;font-weight:900;color:#1a0505;background:#ffb3b3;border-radius:999px;padding:2px 8px}',
      '.gzm-anom .row{border-radius:11px;background:rgba(0,0,0,.24);border:1px solid rgba(255,255,255,.09);padding:8px 10px;display:flex;gap:8px;align-items:center;flex-wrap:wrap}',
      '.gzm-anom .key{font-weight:900;font-size:12.5px;font-family:ui-monospace,Menlo,Consolas,monospace}',
      '.gzm-anom .why{flex:1 1 160px;min-width:0;font-size:11.5px;color:#ffd2d2;line-height:1.45}',
      '.gzm-anom .why b{color:#fff}',
      '.gzm-anom .muted{font-size:11.5px;color:#9aa6c4;flex:1 1 120px}',
      '.gzm-auto{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:11.5px;color:#ffd9a0}',
      '.gzm-sw{display:inline-flex;align-items:center;gap:6px;cursor:pointer;border-radius:999px;padding:5px 11px 5px 7px;border:1px solid rgba(255,255,255,.2);background:rgba(0,0,0,.25);font-weight:900;font-size:11.5px;color:#cbd6f0}',
      '.gzm-sw i{width:28px;height:16px;border-radius:999px;background:rgba(255,255,255,.2);position:relative;display:inline-block;transition:.15s}',
      '.gzm-sw i::after{content:"";position:absolute;left:2px;top:2px;width:12px;height:12px;border-radius:50%;background:#fff;transition:.15s}',
      '.gzm-sw.on{color:#9ef0c4;border-color:rgba(78,230,168,.45)}',
      '.gzm-sw.on i{background:#4ee6a8}.gzm-sw.on i::after{left:14px}',
      '.gzm-cards{display:grid;grid-template-columns:1fr 1fr;gap:9px}',
      '@container (min-width:640px){.gzm-cards{grid-template-columns:repeat(4,1fr)}}',
      '.gzm-card{border-radius:15px;padding:11px 12px;background:linear-gradient(160deg,rgba(255,255,255,.07),rgba(255,255,255,.02)),linear-gradient(180deg,#141c2e,#101728);border:1px solid rgba(255,255,255,.09);display:flex;flex-direction:column;gap:2px;min-width:0}',
      '.gzm-card .k{font-size:11px;font-weight:800;color:#9aa6c4}',
      '.gzm-card .v{font-size:25px;font-weight:900;letter-spacing:-.03em;line-height:1.15;font-variant-numeric:tabular-nums}',
      '.gzm-card .v small{font-size:11.5px;font-weight:800;color:#9aa6c4;margin-left:2px}',
      '.gzm-card .s{font-size:10.5px;color:#8b9ac0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
      '.gzm-card.live{border-color:rgba(78,230,168,.42);background:linear-gradient(160deg,rgba(78,230,168,.16),rgba(255,255,255,.02)),linear-gradient(180deg,#12251f,#0e1a1c)}',
      '.gzm-card.live .v{color:#7dffc8}',
      '.gzm-card.today{border-color:rgba(255,203,77,.4)}.gzm-card.today .v{color:#ffe08a}',
      '.gzm-sec{border-radius:16px;padding:12px 13px;background:linear-gradient(180deg,#141c2e,#0f1626);border:1px solid rgba(255,255,255,.09);display:flex;flex-direction:column;gap:9px;min-width:0}',
      '.gzm-shead{display:flex;align-items:baseline;gap:8px;flex-wrap:wrap}',
      '.gzm-shead h3{margin:0;font-size:13px;font-weight:900;letter-spacing:-.01em;flex:1 1 auto}',
      '.gzm-shead .sub{font-size:10.5px;color:#8b9ac0}',
      '.gzm-chart{display:flex;align-items:flex-end;gap:6px;height:128px;padding-top:4px}',
      '.gzm-barcol{flex:1 1 0;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;gap:3px;height:100%;min-width:0}',
      '.gzm-barcol .cnt{font-size:10.5px;font-weight:900;color:#cbd6f0;font-variant-numeric:tabular-nums}',
      '.gzm-barcol .track{width:100%;flex:1 1 auto;display:flex;align-items:flex-end;justify-content:center}',
      '.gzm-barcol .track i{display:block;width:min(74%,26px);border-radius:6px 6px 3px 3px;background:linear-gradient(180deg,#5ad1ff,#3a6fd8);min-height:2px;transition:height .25s}',
      '.gzm-barcol.today .track i{background:linear-gradient(180deg,#ffcb4d,#ff9a5c)}',
      '.gzm-barcol.zero .track i{background:rgba(255,255,255,.12)}',
      '.gzm-barcol .dl{font-size:10px;color:#8b9ac0;white-space:nowrap;font-variant-numeric:tabular-nums}',
      '.gzm-barcol.today .dl{color:#ffe08a;font-weight:900}',
      '.gzm-dist{display:grid;grid-template-columns:1fr;gap:10px}',
      '@container (min-width:640px){.gzm-dist{grid-template-columns:1fr 1fr}.gzm-dist .gzm-sec.wide{grid-column:1/-1}}',
      '.gzm-row{display:flex;align-items:center;gap:7px;font-size:12px;min-width:0}',
      '.gzm-row .lbl{flex:0 1 44%;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#dbe6ff;font-weight:700}',
      '.gzm-row .bar{flex:1 1 30%;height:8px;border-radius:999px;background:rgba(255,255,255,.08);overflow:hidden;min-width:24px}',
      '.gzm-row .bar i{display:block;height:100%;border-radius:999px;min-width:2px}',
      '.gzm-row b{flex:0 0 auto;min-width:22px;text-align:right;font-weight:900;font-variant-numeric:tabular-nums}',
      '.gzm-row em{flex:0 0 34px;text-align:right;font-style:normal;font-size:10.5px;color:#8b9ac0;font-variant-numeric:tabular-nums}',
      '.gzm-empty{font-size:11.5px;color:#8b9ac0;padding:6px 0}',
      '.gzm-stack{display:flex;height:14px;border-radius:999px;overflow:hidden;background:rgba(255,255,255,.08);margin-bottom:2px}',
      '.gzm-stack i{display:block;height:100%}',
      '.gzm-os{display:flex;flex-wrap:wrap;gap:5px;margin-top:2px}',
      '.gzm-os span{font-size:10.5px;font-weight:700;color:#cbd6f0;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.1);border-radius:999px;padding:3px 8px}',
      '.gzm-blk .item{display:flex;align-items:center;gap:7px;flex-wrap:wrap;border-radius:11px;background:rgba(0,0,0,.22);border:1px solid rgba(255,255,255,.08);padding:7px 9px;font-size:11.5px}',
      '.gzm-blk .item .ip{font-weight:900;font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px}',
      '.gzm-blk .item .why{flex:1 1 140px;min-width:0;color:#c9d4ee;line-height:1.4}',
      '.gzm-blk .item small{color:#8b9ac0;font-size:10px}',
      '.gzm-blk .self{display:flex;align-items:center;gap:7px;flex-wrap:wrap;font-size:11.5px;color:#c9d4ee;border-radius:11px;background:rgba(90,209,255,.07);border:1px solid rgba(90,209,255,.22);padding:7px 9px}',
      '.gzm-blk .self code{font-family:ui-monospace,Menlo,Consolas,monospace;font-weight:900;font-size:12px;color:#9adfff}',
      '.gzm-chips{display:flex;gap:5px;flex-wrap:wrap}',
      '.gzm-chip{font:inherit;font-size:11px;font-weight:800;color:#cbd6f0;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.13);border-radius:999px;padding:5px 10px;cursor:pointer}',
      '.gzm-chip.on{background:linear-gradient(140deg,#ffcb4d,#ffe9a8);color:#0a0d15;border-color:transparent}',
      '.gzm-filters{display:flex;gap:7px;align-items:center;flex-wrap:wrap}',
      '.gzm-sel{font:inherit;font-size:11.5px;font-weight:800;color:#eef2ff;background:#0b111d;border:1px solid rgba(255,255,255,.18);border-radius:10px;padding:6px 8px;max-width:54%;outline:none}',
      '.gzm-log{display:flex;flex-direction:column;gap:5px}',
      '.gzm-logrow{display:flex;align-items:center;gap:7px;flex-wrap:wrap;font-size:11.5px;border-radius:10px;background:rgba(255,255,255,.035);border:1px solid rgba(255,255,255,.06);padding:6px 8px}',
      '.gzm-logrow .t{flex:0 0 auto;font-variant-numeric:tabular-nums;color:#8b9ac0;font-size:10.5px;min-width:38px}',
      '.gzm-logrow .nk{flex:0 0 auto;max-width:96px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:900;color:#eef2ff}',
      '.gzm-logrow .nk.anon{color:#8b9ac0;font-weight:700}',
      '.gzm-logrow .rt{flex:1 1 140px;min-width:0;color:#c9d4ee;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}',
      '.gzm-logrow .bdg{flex:0 0 auto;font-size:10px;font-weight:800;border-radius:999px;padding:3px 7px;color:#0a0d15;white-space:nowrap}',
      '.gzm-logrow .dv{flex:0 0 auto;font-size:10px;color:#9aa6c4;white-space:nowrap}',
      '.gzm-foot{font-size:10.5px;color:#6d789a;line-height:1.6;padding:0 2px 2px}',
      '@media (prefers-reduced-motion:reduce){.gzm *{transition:none!important}}'
    ].join('\n');
    (DOC.head || DOC.documentElement).appendChild(s);
  }

  function fmtTime(ts, today) {
    var d = new Date(ts);
    var hm = pad2(d.getHours()) + ':' + pad2(d.getMinutes());
    if (dayStr(ts) === today) return hm;
    return pad2(d.getMonth() + 1) + '/' + pad2(d.getDate()) + ' ' + hm;
  }
  function routeText(e) {
    /* 이전 페이지(sessionStorage)는 같은 탭 안 이동(포털 경유·내부 이동·직접)에만 쓴다.
       검색·카카오톡·외부 링크로 새로 들어온 경우는 유입 경로를 보여 준다. */
    var sameTab = (e.src === 'portal' || e.src === 'inner' || e.src === 'direct');
    var via = (e.fr && sameTab) ? e.fr
      : e.src === 'portal' ? '포털 홈'
        : e.src === 'inner' ? '포털 내'
          : e.src === 'direct' ? '직접'
            : e.src === 'kakao' ? '카카오톡'
              : e.src === 'search' ? '검색'
                : (e.rh || '외부');
    return via + ' → ' + (e.n || e.g);
  }
  function keyLabel(a) {
    return a.isIp ? a.key : ('기기 ' + a.key.replace(/^dev:/, '').slice(-8));
  }
  function reasonsText(a) { return a.reasons.map(function (r) { return r.label + ' (' + r.text + ')'; }).join(' · '); }

  function render() {
    var el = D.mountedEl;
    if (!el) return;
    if (!el.isConnected) { unmount(el); return; }
    if (!isAdminOk()) { el.innerHTML = ''; unmount(el); return; }
    css();
    var now = Date.now();
    var stats = statsNow(now);
    var evs = stats.events;
    var anoms = curAnomalies(now);
    D.lastAnomalies = anoms;
    if (D.block.auto) maybeAutoBlock(anoms);     /* 자동 차단(기본 OFF) — 켜져 있을 때만 */

    var d7 = stats.d7, today = stats.today;
    var rangeEvs = [];
    for (var i = 0; i < evs.length; i++) if (inRange(evs[i], D.range, today, d7)) rangeEvs.push(evs[i]);

    /* 분포 */
    var srcCnt = {}, gameCnt = {}, gameName = {}, devCnt = { m: 0, p: 0 }, osCnt = {};
    for (var a = 0; a < rangeEvs.length; a++) {
      var e = rangeEvs[a];
      srcCnt[e.src] = (srcCnt[e.src] || 0) + 1;
      gameCnt[e.g] = (gameCnt[e.g] || 0) + 1;
      gameName[e.g] = e.n || e.g;
      devCnt[e.dk === 'p' ? 'p' : 'm']++;
      osCnt[e.dos] = (osCnt[e.dos] || 0) + 1;
    }
    var total = rangeEvs.length;

    /* 로그 */
    var logEvs = [];
    for (var b = 0; b < rangeEvs.length; b++) if (!D.game || rangeEvs[b].g === D.game) logEvs.push(rangeEvs[b]);
    logEvs.sort(function (x, y) { return y.ts - x.ts; });
    var logShown = logEvs.slice(0, 100);

    /* ── 헤더 ── */
    var dbg = null; try { dbg = root.PortalPresence && root.PortalPresence.debug ? root.PortalPresence.debug() : null; } catch (err) {}
    var readyN = dbg && dbg.clients ? dbg.clients.filter(function (c) { return c.ready; }).length : busReady();
    var totN = dbg && dbg.clients ? dbg.clients.length : 4;
    var connCls = 'gzm-conn' + (readyN > 0 ? '' : ' off');
    var connTxt = readyN > 0 ? ('🟢 실시간 연결 ' + readyN + '/' + totN) : '🟡 연결 중…';

    var h = [];
    h.push('<div class="gzm' + (D.opts && D.opts.compact ? ' compact' : '') + '">');

    h.push('<div class="gzm-head"><div class="gzm-ttl"><span class="ico">📊</span><div>'
      + '<h2>접속 모니터</h2>'
      + '<p>실시간 접속 · 유입 경로 · 게임별 분포 · 이상 징후 · IP 차단</p>'
      + '</div></div><div class="gzm-acts">'
      + '<span class="' + connCls + '" title="공용 브로커 연결 상태">' + connTxt + '</span>'
      + (D.opts && D.opts.compact
        ? '<a class="gzm-b" href="' + esc((D.opts && D.opts.fullHref) || './monitor/') + '" style="text-decoration:none">↗ 전체 화면</a>'
        : (D.opts && D.opts.portalHref ? '<a class="gzm-b" href="' + esc(D.opts.portalHref) + '" style="text-decoration:none">🏠 포털</a>' : ''))
      + '<button type="button" class="gzm-b" data-gzm-act="refresh" title="다시 그리기">🔄</button>'
      + '<button type="button" class="gzm-b" data-gzm-act="csv" title="지금 목록을 CSV로 내려받기">⬇ CSV</button>'
      + '<button type="button" class="gzm-b" data-gzm-act="json" title="지금 목록을 JSON으로 내려받기">⬇ JSON</button>'
      + '<button type="button" class="gzm-b danger' + (D.clearArm ? ' arm' : '') + '" data-gzm-act="reset">'
      + (D.clearArm ? '⚠️ 한 번 더 누르면 지워집니다' : '🧹 기록 초기화') + '</button>'
      + ((D.opts && D.opts.onLogout) ? '<button type="button" class="gzm-b" data-gzm-act="logout">로그아웃</button>' : '')
      + '</div></div>');

    /* ── 이상 징후 카드 ── */
    if (anoms.length) {
      h.push('<div class="gzm-anom" id="gzmAnom"><h3>⚠️ 이상 징후 <span class="cnt">' + anoms.length + '건</span>'
        + '<span style="font-size:10.5px;font-weight:700;color:#ffd2d2">최근 10분 · 관리자(석호)와 면제 IP는 제외</span></h3>');
      for (var q = 0; q < anoms.length; q++) {
        var an = anoms[q];
        h.push('<div class="row" data-anom-key="' + esc(an.key) + '">'
          + '<span class="key">' + (an.isIp ? '🌐 ' : '📱 ') + esc(keyLabel(an)) + '</span>'
          + '<span class="why"><b>' + esc(reasonsText(an)) + '</b>'
          + (an.nicks.length ? '<br>닉네임: ' + esc(an.nicks.join(', ')) : '')
          + ' · 최근 ' + esc(fmtTime(an.lastTs, today)) + '</span>'
          + (an.blocked
            ? '<button type="button" class="gzm-b ok" data-gzm-act="unblock:' + esc(an.key) + '">✅ 차단 해제</button>'
            : '<button type="button" class="gzm-b danger" data-gzm-act="block:' + esc(an.key) + '">🚫 ' + (an.isIp ? 'IP 차단' : '기기 차단') + '</button>')
          + '</div>');
      }
      h.push('<div class="gzm-auto"><button type="button" class="gzm-sw' + (D.block.auto ? ' on' : '') + '" data-gzm-act="autoblock" role="switch" aria-checked="' + (D.block.auto ? 'true' : 'false') + '"><i></i>자동 차단 ' + (D.block.auto ? '켜짐' : '꺼짐') + '</button>'
        + '<span>기본 OFF — 켜면 이상 징후가 잡힌 IP/기기를 자동으로 차단 목록에 넣습니다(대시보드가 열려 있을 때 동작).</span></div>');
      h.push('</div>');
    } else {
      h.push('<div class="gzm-anom none" id="gzmAnom"><h3 style="font-size:12.5px">✅ 이상 징후 없음</h3>'
        + '<span class="muted">최근 10분 — 1분 15회 폭주 · 10분 40회 과다 · 10분 닉네임 4개 돌려쓰기 기준</span>'
        + '<button type="button" class="gzm-sw' + (D.block.auto ? ' on' : '') + '" data-gzm-act="autoblock" role="switch" aria-checked="' + (D.block.auto ? 'true' : 'false') + '"><i></i>자동 차단 ' + (D.block.auto ? '켜짐' : '꺼짐') + '</button></div>');
    }

    /* ── 요약 카드 ── */
    h.push('<div class="gzm-cards">'
      + '<div class="gzm-card live"><span class="k">🟢 실시간 접속자</span><b class="v" id="gzmLive">' + stats.live + '<small>명</small></b><span class="s">지금 페이지를 보고 있는 사람</span></div>'
      + '<div class="gzm-card today"><span class="k">오늘 접속</span><b class="v" id="gzmTodayPV">' + stats.todayPV + '<small>회</small></b><span class="s">' + esc(today) + ' 페이지 방문</span></div>'
      + '<div class="gzm-card"><span class="k">오늘 순 방문자 (UV)</span><b class="v" id="gzmTodayUV">' + stats.todayUV + '<small>명</small></b><span class="s">오늘 처음/재방문 합친 고유 방문자</span></div>'
      + '<div class="gzm-card"><span class="k">누적 접속</span><b class="v" id="gzmAllPV">' + stats.allPV + '<small>회</small></b><span class="s">누적 UV ' + stats.allUV + '명</span></div>'
      + '</div>');

    /* ── 최근 7일 막대 그래프 ── */
    var maxPv = 1, k7;
    for (k7 = 0; k7 < d7.length; k7++) if (stats.byDay[d7[k7]].pv > maxPv) maxPv = stats.byDay[d7[k7]].pv;
    h.push('<section class="gzm-sec" id="gzmChart"><div class="gzm-shead"><h3>📈 최근 7일 일별 접속</h3>'
      + '<span class="sub">7일 방문 ' + stats.d7PV + '회 · UV ' + stats.d7UV + '명</span></div><div class="gzm-chart">');
    for (k7 = 0; k7 < d7.length; k7++) {
      var dk7 = d7[k7], dd = stats.byDay[dk7];
      var uvn = Object.keys(dd.uvs).length;
      var hp = dd.pv > 0 ? Math.max(6, Math.round(96 * dd.pv / maxPv)) : 2;
      var parts = dk7.split('-');
      var lbl = parts[1] + '/' + parts[2] + (dk7 === today ? ' 오늘' : '');
      h.push('<div class="gzm-barcol' + (dk7 === today ? ' today' : '') + (dd.pv ? '' : ' zero') + '" title="' + esc(dk7 + ': 방문 ' + dd.pv + '회 · UV ' + uvn + '명') + '">'
        + '<span class="cnt">' + dd.pv + '</span>'
        + '<span class="track"><i style="height:' + hp + 'px"></i></span>'
        + '<span class="dl">' + esc(lbl) + '</span></div>');
    }
    h.push('</div></section>');

    /* ── 분포 (유입 경로 · 기기 · 게임별) ── */
    var srcOrder = ['portal', 'direct', 'kakao', 'search', 'inner', 'external'];
    var srcRows = '';
    for (var s = 0; s < srcOrder.length; s++) {
      var sk = srcOrder[s], sv = srcCnt[sk] || 0;
      if (!sv && sk !== 'direct' && sk !== 'portal') continue;
      var spct = total ? Math.round(100 * sv / total) : 0;
      var sd = SRC[sk];
      srcRows += '<div class="gzm-row"><span class="lbl">' + sd.icon + ' ' + esc(sd.label) + '</span>'
        + '<span class="bar"><i style="width:' + spct + '%;background:' + sd.color + '"></i></span>'
        + '<b>' + sv + '</b><em>' + spct + '%</em></div>';
    }
    if (!total) srcRows = '<div class="gzm-empty">선택한 기간의 기록이 없습니다.</div>';

    var gKeys = Object.keys(gameCnt).sort(function (x, y) { return gameCnt[y] - gameCnt[x]; });
    var gameRows = '';
    for (var g = 0; g < gKeys.length && g < 12; g++) {
      var gk = gKeys[g], gv = gameCnt[gk];
      var gpct = total ? Math.round(100 * gv / total) : 0;
      gameRows += '<div class="gzm-row"><span class="lbl">' + esc(gameName[gk] || gk) + '</span>'
        + '<span class="bar"><i style="width:' + gpct + '%;background:linear-gradient(90deg,#b18cff,#5ad1ff)"></i></span>'
        + '<b>' + gv + '</b><em>' + gpct + '%</em></div>';
    }
    if (!gameRows) gameRows = '<div class="gzm-empty">선택한 기간의 기록이 없습니다.</div>';

    var devRows = '';
    if (total) {
      var mp = Math.round(100 * devCnt.m / total), pp = 100 - mp;
      devRows += '<div class="gzm-stack"><i style="width:' + mp + '%;background:linear-gradient(90deg,#4ee6a8,#5ad1ff)"></i><i style="width:' + pp + '%;background:linear-gradient(90deg,#ffcb4d,#ff9a5c)"></i></div>'
        + '<div class="gzm-row"><span class="lbl">📱 모바일</span><span class="bar"><i style="width:' + mp + '%;background:#4ee6a8"></i></span><b>' + devCnt.m + '</b><em>' + mp + '%</em></div>'
        + '<div class="gzm-row"><span class="lbl">💻 PC</span><span class="bar"><i style="width:' + pp + '%;background:#ffcb4d"></i></span><b>' + devCnt.p + '</b><em>' + pp + '%</em></div>';
      var osKeys = Object.keys(osCnt).sort(function (x, y) { return osCnt[y] - osCnt[x]; });
      devRows += '<div class="gzm-os">';
      for (var o = 0; o < osKeys.length; o++) {
        var ok = OS[osKeys[o]] ? osKeys[o] : 'other';
        devRows += '<span>' + OS[ok].icon + ' ' + esc(OS[ok].label) + ' ' + osCnt[osKeys[o]] + '</span>';
      }
      devRows += '</div>';
    } else devRows = '<div class="gzm-empty">선택한 기간의 기록이 없습니다.</div>';

    h.push('<div class="gzm-dist">'
      + '<section class="gzm-sec" id="gzmSrc"><div class="gzm-shead"><h3>🧭 유입 경로 분포</h3><span class="sub">' + total + '회</span></div>' + srcRows + '</section>'
      + '<section class="gzm-sec" id="gzmDev"><div class="gzm-shead"><h3>📱 기기 · 환경 분포</h3><span class="sub">' + total + '회</span></div>' + devRows + '</section>'
      + '<section class="gzm-sec wide" id="gzmGame"><div class="gzm-shead"><h3>🎮 게임 · 페이지별 순위</h3><span class="sub">TOP ' + Math.min(gKeys.length, 12) + '</span></div>' + gameRows + '</section>'
      + '</div>');

    /* ── IP 차단·면제 목록 ── */
    var blkKeys = Object.keys(D.block.list).sort(function (x, y) { return (D.block.list[y].at || 0) - (D.block.list[x].at || 0); });
    var allowKeys = Object.keys(D.block.allow);
    h.push('<section class="gzm-sec gzm-blk" id="gzmBlock"><div class="gzm-shead"><h3>🚫 IP 차단 목록</h3>'
      + '<span class="sub">차단 ' + blkKeys.length + '개 · 면제 ' + allowKeys.length + '개</span></div>');
    h.push('<div class="self"><span>🖥️ 이 기기(관리자) IP: <code>' + esc(D.selfIp || '확인 중…') + '</code></span>'
      + (D.selfIp
        ? (D.block.allow[D.selfIp]
          ? '<button type="button" class="gzm-b ok" data-gzm-act="delallow:' + esc(D.selfIp) + '">✅ 내 IP 면제 중 — 해제</button>'
          : '<button type="button" class="gzm-b ok" data-gzm-act="allow:' + esc(D.selfIp) + '">✅ 내 IP 면제</button>')
        : '')
      + '</div>');
    if (!blkKeys.length) h.push('<div class="gzm-empty">차단된 IP/기기가 없습니다. 이상 징후 카드의 [🚫 IP 차단]으로 추가할 수 있습니다.</div>');
    for (var bi = 0; bi < blkKeys.length; bi++) {
      var bk = blkKeys[bi], be = D.block.list[bk];
      var isIpKey = bk.indexOf('dev:') !== 0;
      h.push('<div class="item" data-block-key="' + esc(bk) + '">'
        + '<span class="ip">' + (isIpKey ? '🌐 ' : '📱 ') + esc(isIpKey ? bk : ('기기 ' + bk.replace(/^dev:/, '').slice(-8))) + '</span>'
        + '<span class="why">' + esc(be.why || '관리자 차단') + ' <small>· ' + (be.src === 'auto' ? '자동' : '수동') + ' ' + esc(fmtTime(be.at, today)) + '</small></span>'
        + '<button type="button" class="gzm-b ok" data-gzm-act="unblock:' + esc(bk) + '">✅ 차단 해제</button></div>');
    }
    if (allowKeys.length) {
      h.push('<div class="gzm-shead" style="margin-top:2px"><h3 style="font-size:12px">✅ 면제 목록 (이상 징후 · 자동 차단 · 잠금 제외)</h3></div>');
      for (var ai = 0; ai < allowKeys.length; ai++) {
        var ak = allowKeys[ai];
        h.push('<div class="item" data-allow-key="' + esc(ak) + '"><span class="ip">✅ ' + esc(ak) + '</span>'
          + '<span class="why"><small>관리자가 지정한 면제 IP</small></span>'
          + '<button type="button" class="gzm-b" data-gzm-act="delallow:' + esc(ak) + '">면제 해제</button></div>');
      }
    }
    h.push('<div class="gzm-foot" style="padding:0">⚠️ GitHub Pages 정적 호스팅이라 서버 방화벽 차단이 아닌 <b>앱 레벨 차단</b>입니다(차단된 IP/기기가 페이지에 들어오면 잠금 화면을 띄움). IP는 무료 조회(ipify)로 확인하며 실패 시 기기 ID로 대신합니다. <b>관리자(석호)·면제 IP는 이상 징후·자동 차단·잠금에서 항상 제외</b>됩니다. 자동 차단은 이 대시보드가 열려 있을 때만 동작합니다.</div>');
    h.push('</section>');

    /* ── 최근 접속 로그 ── */
    var gAll = Object.keys(gameCnt).sort(function (x, y) { return gameCnt[y] - gameCnt[x]; });
    var opts = '<option value="">전체 게임 · 페이지</option>';
    for (var gi = 0; gi < gAll.length; gi++) {
      opts += '<option value="' + esc(gAll[gi]) + '"' + (D.game === gAll[gi] ? ' selected' : '') + '>' + esc((gameName[gAll[gi]] || gAll[gi]) + ' (' + gameCnt[gAll[gi]] + ')') + '</option>';
    }
    h.push('<section class="gzm-sec" id="gzmLog"><div class="gzm-shead"><h3>🕒 최근 접속 로그</h3>'
      + '<span class="sub">' + logEvs.length + '건' + (logEvs.length > 100 ? ' (최근 100건 표시)' : '') + '</span></div>'
      + '<div class="gzm-filters"><div class="gzm-chips">'
      + '<button type="button" class="gzm-chip' + (D.range === 'today' ? ' on' : '') + '" data-gzm-act="range:today">오늘</button>'
      + '<button type="button" class="gzm-chip' + (D.range === '7d' ? ' on' : '') + '" data-gzm-act="range:7d">7일</button>'
      + '<button type="button" class="gzm-chip' + (D.range === 'all' ? ' on' : '') + '" data-gzm-act="range:all">전체</button>'
      + '</div><select class="gzm-sel" id="gzmGameSel" aria-label="게임별 필터">' + opts + '</select></div>'
      + '<div class="gzm-log" id="gzmLogList">');
    if (!logShown.length) h.push('<div class="gzm-empty">아직 기록이 없습니다. 포털·게임에 들어가면 여기에 바로 집계됩니다.</div>');
    for (var li = 0; li < logShown.length; li++) {
      var le = logShown[li], sd2 = SRC[le.src] || SRC.direct, od = OS[le.dos] || OS.other;
      h.push('<div class="gzm-logrow" data-ev-id="' + esc(le.id) + '">'
        + '<span class="t">' + esc(fmtTime(le.ts, today)) + '</span>'
        + '<span class="nk' + (le.nick ? '' : ' anon') + '">' + esc(le.nick || '익명') + '</span>'
        + '<span class="rt" title="' + esc(routeText(le)) + '">' + esc(routeText(le)) + '</span>'
        + '<span class="bdg" style="background:' + sd2.color + '">' + sd2.icon + ' ' + esc(sd2.label) + '</span>'
        + '<span class="dv">' + od.icon + ' ' + esc(od.label) + (le.ip ? ' · ' + esc(le.ip) : '') + '</span>'
        + '</div>');
    }
    h.push('</div></section>');

    h.push('<div class="gzm-foot">기록은 닉네임·페이지·유입 경로(호스트)·기기 종류·IP만 담습니다(실명 없음 · 외부 주소 전체 경로 없음). '
      + '공용 MQTT 보존 메시지(무료)라 여러 기기의 접속이 한곳에 모입니다 — 오래된 기록은 브로커 보존 정책에 따라 사라질 수 있고, [🧹 기록 초기화]로 지울 수 있습니다.</div>');
    h.push('</div>');

    el.innerHTML = h.join('');
    wire(el.firstElementChild);
  }

  var ACT_HANDLERS = {
    refresh: function () { scheduleRender(); },
    csv: function () { download('csv'); },
    json: function () { download('json'); },
    logout: function () { if (D.opts && typeof D.opts.onLogout === 'function') D.opts.onLogout(); },
    autoblock: function () { toggleAuto(!D.block.auto); }
  };
  function wire(wrap) {
    if (!wrap) return;
    wrap.addEventListener('click', function (ev) {
      var t = ev.target && ev.target.closest ? ev.target.closest('[data-gzm-act]') : null;
      if (!t) return;
      ev.preventDefault();
      var act = t.getAttribute('data-gzm-act');
      var c = act.indexOf(':');
      var cmd = c >= 0 ? act.slice(0, c) : act;
      var arg = c >= 0 ? act.slice(c + 1) : '';
      if (cmd === 'range') { D.range = (arg === 'today' || arg === 'all') ? arg : '7d'; D.clearArm = 0; render(); return; }
      if (cmd === 'reset') {
        if (D.clearArm && Date.now() - D.clearArm < 5000) { D.clearArm = 0; doReset(); }
        else { D.clearArm = Date.now(); render(); }
        return;
      }
      if (cmd === 'block') {
        var an = null;
        for (var i = 0; i < D.lastAnomalies.length; i++) if (D.lastAnomalies[i].key === arg) an = D.lastAnomalies[i];
        setBlockedKey(arg, true, an ? reasonsText(an) : '관리자 차단', 'manual');
        return;
      }
      if (cmd === 'unblock') { setBlockedKey(arg, false); return; }
      if (cmd === 'allow') { addAllow(arg); return; }
      if (cmd === 'delallow') { delAllow(arg); return; }
      if (ACT_HANDLERS[cmd]) { ACT_HANDLERS[cmd](); return; }
    });
    wrap.addEventListener('change', function (ev) {
      var t = ev.target;
      if (t && t.id === 'gzmGameSel') { D.game = t.value || ''; render(); }
    });
  }

  /* ── 내보내기 · 초기화 ───────────────────────────────────── */
  function filteredForExport() {
    var now = Date.now(), d7 = last7Keys(now), today = dayStr(now);
    var out = [];
    var evs = allEvents();
    for (var i = 0; i < evs.length; i++) {
      var e = evs[i];
      if (!inRange(e, D.range, today, d7)) continue;
      if (D.game && e.g !== D.game) continue;
      out.push(e);
    }
    return out;
  }
  function csvCell(v) { return '"' + String(v == null ? '' : v).replace(/"/g, '""') + '"'; }
  function csvText() {
    var rows = filteredForExport();
    var lines = [['시각', '날짜', '닉네임', '페이지ID', '페이지', '들어간경로', '유입경로', '유입호스트', '기기', 'OS', 'IP', '방문자', '세션'].map(csvCell).join(',')];
    for (var i = 0; i < rows.length; i++) {
      var e = rows[i];
      var d = new Date(e.ts);
      var tt = d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()) + ' ' + pad2(d.getHours()) + ':' + pad2(d.getMinutes()) + ':' + pad2(d.getSeconds());
      lines.push([tt, e.day, e.nick || '익명', e.g, e.n, routeText(e), (SRC[e.src] || SRC.direct).label, e.rh || '', (e.dk === 'p' ? 'PC' : '모바일'), (OS[e.dos] || OS.other).label, e.ip || 'unknown', e.vk || '', e.sid || ''].map(csvCell).join(','));
    }
    return '\ufeff' + lines.join('\r\n') + '\r\n';
  }
  function jsonText() {
    var rows = filteredForExport();
    return JSON.stringify({
      exportedAt: new Date().toISOString(), range: D.range, game: D.game || 'all',
      resetAt: D.resetAt, count: rows.length, events: rows
    }, null, 2);
  }
  function stampNow() {
    var d = new Date();
    return d.getFullYear() + pad2(d.getMonth() + 1) + pad2(d.getDate()) + '-' + pad2(d.getHours()) + pad2(d.getMinutes());
  }
  function download(kind) {
    var txt = kind === 'json' ? jsonText() : csvText();
    var type = kind === 'json' ? 'application/json;charset=utf-8' : 'text/csv;charset=utf-8';
    var name = '게임포털-접속기록-' + stampNow() + (kind === 'json' ? '.json' : '.csv');
    try {
      var blob = new Blob([txt], { type: type });
      var url = URL.createObjectURL(blob);
      var a = DOC.createElement('a');
      a.href = url; a.download = name;
      DOC.body.appendChild(a); a.click();
      setTimeout(function () { try { a.remove(); URL.revokeObjectURL(url); } catch (e) {} }, 300);
      return name;
    } catch (e) { return ''; }
  }
  function doReset() {
    if (!isAdminOk()) return false;
    var now = Date.now();
    D.resetAt = now;
    jset(LS_RESET, { at: now });
    var b = bus();
    if (b) {
      b.publish(CTL_TOPIC, { t: 'ctl', resetAt: now }, true);
      for (var tp in D.topics) {
        if (tp.indexOf(EV_PREFIX) === 0 && D.topics[tp]) b.publish(tp, '', true);
      }
      for (var id in D.events) {
        var e = D.events[id];
        if (!e) continue;
        var t2 = EV_PREFIX + e.day + '/' + e.id;
        if (!D.topics[t2]) b.publish(t2, '', true);
      }
    }
    D.events = {}; D.topics = {}; D.live = {}; D.clearArm = 0;
    render();
    return true;
  }

  /* ── 붙이기 / 떼기 ──────────────────────────────────────── */
  function pingWho() {
    var b = bus();
    if (b && b.ready() > 0) { try { b.publish(LIVE_PREFIX + 'who', '{"t":"who"}', false); } catch (e) {} }
  }
  function startTimer() {
    if (D.timer) return;
    D.timer = setInterval(function () {
      if (!D.mountedEl) return;
      if (!D.mountedEl.isConnected) { unmount(); return; }
      pingWho();
      render();
    }, 7000);
  }
  function mount(el, opts) {
    if (!el || !isAdminOk()) return false;
    css();
    D.mountedEl = el;
    D.opts = opts || {};
    ensureSubscribed();
    startTimer();
    setTimeout(pingWho, 600);
    setTimeout(pingWho, 1800);
    render();
    return true;
  }
  function unmount(el) {
    if (el && D.mountedEl !== el) return;
    D.mountedEl = null;
    if (D.renderT) { clearTimeout(D.renderT); D.renderT = 0; }
    if (D.timer) { clearInterval(D.timer); D.timer = 0; }
  }

  function blockStateCopy() {
    var o = { at: D.block.at, auto: !!D.block.auto, list: {}, allow: {} };
    for (var k in D.block.list) o.list[k] = D.block.list[k];
    for (var a in D.block.allow) o.allow[a] = D.block.allow[a];
    return o;
  }

  offsetResetIfNeeded();
  function offsetResetIfNeeded() { pruneOld(); }

  root.PortalMonitor = {
    version: 1,
    ns: NS,
    topics: { base: BASE, ev: EV_PREFIX, live: LIVE_PREFIX, ctl: CTL_TOPIC, block: BLK_TOPIC },
    pageOf: pageOf,
    classifyRef: classifyRef,
    deviceInfo: deviceInfo,
    dayStr: dayStr,
    anomalies: anomalies,
    thresholds: { burst1: R_BURST1, w1: W_BURST1, burst10: R_BURST10, w10: W_BURST10, nicks: R_NICK, wN: W_NICK },
    myIp: function () { return MY_IP || readIpCache(); },
    fetchIp: fetchIp,
    showLock: showLock,
    dashboard: {
      mount: mount,
      unmount: unmount,
      isMounted: function () { return !!D.mountedEl; },
      exportCsv: csvText,
      exportJson: jsonText,
      download: download,
      resetAll: doReset,
      block: setBlockedKey,
      toggleAuto: toggleAuto,
      addAllow: addAllow,
      delAllow: delAllow,
      state: function () {
        var now = Date.now();
        var st = statsNow(now);
        return {
          events: st.allPV, todayPV: st.todayPV, todayUV: st.todayUV, live: st.live,
          range: D.range, game: D.game, resetAt: D.resetAt,
          selfIp: D.selfIp, block: blockStateCopy(),
          anomalies: curAnomalies(now)
        };
      }
    },
    debug: function () {
      return {
        ns: NS, ip: MY_IP || readIpCache(), recorded: LAST_EV, published: PUB_COUNT,
        pending: loadPending().length, blocked: !!root.__gzmonLocked,
        hasPresence: HAS_PRESENCE, busReady: busReady(), resetAt: D.resetAt,
        block: blockStateCopy()
      };
    }
  };

  /* ── 페이지에 들어오면 자동으로 기록 시작 ───────────────── */
  try { startCollector(); } catch (e) {}
})(window);
