/* =============================================================================
   gameZONE — 🛡️ 관리자 (portal_admin.js)
   -----------------------------------------------------------------------------
   정석호 님 전용 관리자 기능. 포털(index.html)과 모든 게임 페이지가 함께 쓴다.

   · 로그인        암호는 SHA-256 해시로만 비교한다(소스에 평문 없음).
                   한 번 로그인하면 localStorage 에 남아 새로고침·게임 이동·재접속에도
                   유지되고, [관리자 로그아웃] 을 눌러야 풀린다.
   · 게임별 배경   관리자가 게임을 골라 사진을 올리고
                   적용 대상(나에게 = 이 기기 IndexedDB / 모두에게 = 공용 보존 메시지)
                   공개 등급(일반용 / 성인용)을 골라 적용한다.
   · 일반용/성인용 일반 사용자에게는 일반용만 보이고, 성인용은 관리자에게만 보인다.
                   게임 하나를 통째로 '성인용'으로 지정하면 일반 사용자에게는
                   포털 카드가 숨고 주소로 들어와도 안내 화면이 뜬다.
   · 게임 안 적용 CustomBG(내 사진 배경)를 감싸서, 이 기기 사진이 없으면
                   관리자가 정한 배경을 쓴다. CustomBG 가 없는 게임은 페이지 배경으로.
   ============================================================================= */
(function (root) {
  'use strict';
  if (root.PortalAdmin) return;

  var DOC = document;
  var ADMIN_HASH = '53dc2723fb7330433d99f6b934d4f2db1f1223d086975ed25885baf51eacf296';
  var ADMIN_NICK = '석호';      /* 관리자는 이 닉네임으로 로그인한 사람만 — 암호와 함께 확인한다 */
  var SESS_KEY = 'gamezone.admin.v2';
  var CFG_TOPIC = 'gamezone/v1/cwclab1/cfg';
  var BG_TOPIC = 'gamezone/v1/cwclab1/bg/';          /* + <게임 id> */
  var NS = '';
  try {
    var nsm = /[?&]pans=([A-Za-z0-9]{1,12})/.exec(location.search);
    if (nsm) NS = '-' + nsm[1].toLowerCase();
    if (NS) { try { sessionStorage.setItem('gz.ns', NS); } catch (e) {} }
    else { try { NS = sessionStorage.getItem('gz.ns') || ''; } catch (e) { NS = ''; } }
  } catch (e) { NS = ''; }
  if (NS) { CFG_TOPIC += NS; BG_TOPIC = 'gamezone/v1/cwclab1/bg' + NS + '/'; }
  var DEV_DB = 'gz_admin_bg_v2', ST_DEV = 'bg', ST_SHARED = 'shared';
  var MAX_LIST = 6;                                   /* 게임별로 보관하는 배경 수 */
  var MAX_SIDE = 1000, QUALITY = 0.72;

  var GAMES = [
    { id: 'strike1945', name: '한판 1945', icon: '✈️', bg: 'cbg' },
    { id: 'matgo', name: '한판 맞고', icon: '🎴', bg: 'cbg' },
    { id: 'poker7', name: '한판 7포커', icon: '🃏', bg: 'cbg' },
    { id: 'slot777', name: '한판 777 슬롯', icon: '🎰', bg: 'cbg' },
    { id: 'block-duel', name: '블록 듀얼', icon: '🧱', bg: 'body' },
    { id: 'match3', name: 'Match3 낙하형', icon: '💎', bg: 'cbg' },
    { id: 'match3-swap', name: 'Match3 스왑형', icon: '💠', bg: 'cbg' },
    { id: 'jigsaw', name: '한판 직소', icon: '🧩', bg: 'body' },
    { id: 'ladder', name: '한판 사다리', icon: '🪜', bg: 'body' },
    { id: 'letter', name: '한판 편지지', icon: '💌', bg: 'portal' }
  ];
  var GAME = {};
  GAMES.forEach(function (g) { GAME[g.id] = g; });

  var CFG = root.GZ_CFG || {};
  var PAGE_GAME = '';
  if (!CFG.ui && CFG.game && GAME[CFG.game]) PAGE_GAME = CFG.game;
  if (!PAGE_GAME) {
    var m = /^\/([a-z0-9-]+)\//i.exec(location.pathname || '');
    if (m && GAME[m[1].toLowerCase()]) PAGE_GAME = m[1].toLowerCase();
  }
  var IS_PORTAL = !PAGE_GAME;

  /* ── 상태 ───────────────────────────────────────────────── */
  var shared = { games: {} };        /* 게임 id -> { at, activeId, list:[...] } */
  var cfg = { at: 0, adultGames: {} };
  var dev = {};                      /* 게임 id -> { activeId, list:[...] } */
  var deviceReady = false;
  var subsDone = false;

  function nowId() { return Date.now().toString(36) + Math.random().toString(36).slice(2, 6); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function pick(list, id) {
    if (!list || !id) return null;
    for (var i = 0; i < list.length; i++) if (list[i].id === id) return list[i];
    return null;
  }

  /* ── SHA-256 (crypto.subtle 이 없는 환경용 순수 JS) ───────── */
  function sha256js(msg) {
    function rr(v, n) { return (v >>> n) | (v << (32 - n)); }
    var K = [], H = [1779033703, 3144134277, 1013904242, 2773480762, 1359893119, 2600822924, 528734635, 1541459225];
    (function () {
      var n = 2;
      while (K.length < 64) {
        var prime = true;
        for (var f = 2; f * f <= n; f++) if (n % f === 0) { prime = false; break; }
        if (prime) {
          if (K.length < 64) K.push((Math.pow(n, 1 / 3) * 4294967296) | 0);
        }
        n++;
      }
    })();
    var bytes = [];
    for (var i = 0; i < msg.length; i++) {
      var c = msg.charCodeAt(i);
      if (c < 128) bytes.push(c);
      else if (c < 2048) { bytes.push(192 | (c >> 6), 128 | (c & 63)); }
      else { bytes.push(224 | (c >> 12), 128 | ((c >> 6) & 63), 128 | (c & 63)); }
    }
    var bitLen = bytes.length * 8;
    bytes.push(128);
    while (bytes.length % 64 !== 56) bytes.push(0);
    for (var i2 = 7; i2 >= 0; i2--) bytes.push((bitLen / Math.pow(2, i2 * 8)) & 255);
    var w = new Array(64);
    for (var off = 0; off < bytes.length; off += 64) {
      for (var j = 0; j < 16; j++) {
        w[j] = (bytes[off + j * 4] << 24) | (bytes[off + j * 4 + 1] << 16) | (bytes[off + j * 4 + 2] << 8) | bytes[off + j * 4 + 3];
      }
      for (var j2 = 16; j2 < 64; j2++) {
        var s0 = rr(w[j2 - 15], 7) ^ rr(w[j2 - 15], 18) ^ (w[j2 - 15] >>> 3);
        var s1 = rr(w[j2 - 2], 17) ^ rr(w[j2 - 2], 19) ^ (w[j2 - 2] >>> 10);
        w[j2] = (w[j2 - 16] + s0 + w[j2 - 7] + s1) | 0;
      }
      var a = H[0], b = H[1], c = H[2], d = H[3], e = H[4], f = H[5], g = H[6], h = H[7];
      for (var k = 0; k < 64; k++) {
        var S1 = rr(e, 6) ^ rr(e, 11) ^ rr(e, 25);
        var ch = (e & f) ^ (~e & g);
        var t1 = (h + S1 + ch + K[k] + w[k]) | 0;
        var S0 = rr(a, 2) ^ rr(a, 13) ^ rr(a, 22);
        var mj = (a & b) ^ (a & c) ^ (b & c);
        var t2 = (S0 + mj) | 0;
        h = g; g = f; f = e; e = (d + t1) | 0; d = c; c = b; b = a; a = (t1 + t2) | 0;
      }
      H[0] = (H[0] + a) | 0; H[1] = (H[1] + b) | 0; H[2] = (H[2] + c) | 0; H[3] = (H[3] + d) | 0;
      H[4] = (H[4] + e) | 0; H[5] = (H[5] + f) | 0; H[6] = (H[6] + g) | 0; H[7] = (H[7] + h) | 0;
    }
    return H.map(function (x) { return ('00000000' + (x >>> 0).toString(16)).slice(-8); }).join('');
  }
  function sha256(text) {
    if (root.crypto && root.crypto.subtle && root.TextEncoder) {
      try {
        return root.crypto.subtle.digest('SHA-256', new TextEncoder().encode(text)).then(function (buf) {
          var b = new Uint8Array(buf), s = '';
          for (var i = 0; i < b.length; i++) s += ('0' + b[i].toString(16)).slice(-2);
          return s;
        }, function () { return sha256js(text); });
      } catch (e) { /* 아래 순수 JS */ }
    }
    return Promise.resolve(sha256js(text));
  }

  /* ── 관리자 세션 (닉네임 + 암호) ───────────────────────────── */
  function currentNick() {
    try {
      if (root.PortalPresence && root.PortalPresence.me) {
        var m = root.PortalPresence.me();
        if (m && m.nick) return String(m.nick).trim();
      }
    } catch (e) {}
    try {
      var p = JSON.parse(root.localStorage.getItem('gamezone.profile.v1') || 'null');
      if (p && p.nick) return String(p.nick).trim();
    } catch (e) {}
    return '';
  }
  function nickOk() { return currentNick() === ADMIN_NICK; }
  function rawSession() {
    try {
      var s = JSON.parse(root.localStorage.getItem(SESS_KEY) || 'null');
      if (s && s.ok && s.hash === ADMIN_HASH) return s;
    } catch (e) {}
    return null;
  }
  /* 관리자 권한은 지금 닉네임이 '석호'일 때만 — 아니면 저장된 세션도 즉시 무효로 한다 */
  function isAdmin() {
    var s = rawSession();
    if (!s) return false;
    if (!nickOk()) {
      try { root.localStorage.removeItem(SESS_KEY); } catch (e) {}
      return false;
    }
    return true;
  }
  function loginDetail(pw) {
    if (!nickOk()) {
      return Promise.resolve({ ok: false, error: 'nick', nick: currentNick() });
    }
    return sha256(String(pw == null ? '' : pw)).then(function (h) {
      if (h !== ADMIN_HASH) return { ok: false, error: 'pw' };
      try { root.localStorage.setItem(SESS_KEY, JSON.stringify({ ok: true, hash: h, nick: ADMIN_NICK, at: Date.now() })); } catch (e) {}
      paintAll();
      return { ok: true };
    });
  }
  function login(pw) { return loginDetail(pw).then(function (r) { return !!r.ok; }); }
  function logout() {
    try { root.localStorage.removeItem(SESS_KEY); } catch (e) {}
    var w = DOC.getElementById('paPanel'); if (w && w.parentNode) w.parentNode.removeChild(w);
    paintAll();
  }

  /* ── IndexedDB (이 기기 저장) ───────────────────────────── */
  var dbp = null;
  function openDB() {
    if (dbp) return dbp;
    dbp = new Promise(function (res, rej) {
      if (!root.indexedDB) return rej(new Error('no-idb'));
      var r;
      try { r = root.indexedDB.open(DEV_DB, 1); } catch (e) { return rej(e); }
      r.onupgradeneeded = function () {
        var db = r.result;
        if (!db.objectStoreNames.contains(ST_DEV)) db.createObjectStore(ST_DEV, { keyPath: 'game' });
        if (!db.objectStoreNames.contains(ST_SHARED)) db.createObjectStore(ST_SHARED, { keyPath: 'game' });
      };
      r.onsuccess = function () { res(r.result); };
      r.onerror = function () { rej(r.error || new Error('idb')); };
    });
    return dbp;
  }
  function idbGet(store, key) {
    return openDB().then(function (db) {
      return new Promise(function (res, rej) {
        var t = db.transaction(store, 'readonly'), q = t.objectStore(store).get(key);
        q.onsuccess = function () { res(q.result || null); };
        q.onerror = function () { rej(q.error); };
      });
    });
  }
  function idbPut(store, val) {
    return openDB().then(function (db) {
      return new Promise(function (res, rej) {
        var t = db.transaction(store, 'readwrite');
        t.objectStore(store).put(val);
        t.oncomplete = function () { res(val); };
        t.onerror = function () { rej(t.error); };
      });
    });
  }
  function idbAll(store) {
    return openDB().then(function (db) {
      return new Promise(function (res, rej) {
        var t = db.transaction(store, 'readonly'), q = t.objectStore(store).getAll();
        q.onsuccess = function () { res(q.result || []); };
        q.onerror = function () { rej(q.error); };
      });
    });
  }
  function loadDevice() {
    return idbAll(ST_DEV).then(function (arr) {
      (arr || []).forEach(function (r) { if (r && r.game) dev[r.game] = r; });
      deviceReady = true;
      return arr;
    }).catch(function () { deviceReady = true; return []; });
  }
  function saveDevice(gameId) {
    var rec = dev[gameId] || { game: gameId, activeId: '', list: [] };
    dev[gameId] = rec;
    return idbPut(ST_DEV, rec).catch(function () {});
  }

  /* ── 공용 저장 (MQTT 보존 메시지 + 이 기기 캐시) ─────────── */
  function bus() { return root.PortalPresence && root.PortalPresence.bus; }
  function onBgRec(text, topic) {
    var r = null;
    try { r = JSON.parse(text); } catch (e) { return; }
    if (!r || r.t !== 'bg' || !r.game || !GAME[r.game]) return;
    var cur = shared.games[r.game];
    if (cur && (cur.at || 0) > (r.at || 0)) return;
    var rec = { at: r.at || 0, activeId: r.activeId || '', list: r.list || [] };
    shared.games[r.game] = rec;
    idbPut(ST_SHARED, { game: r.game, at: rec.at, activeId: rec.activeId, list: rec.list }).catch(function () {});
    paintAll(r.game);
  }
  function onCfgRec(text) {
    var r = null;
    try { r = JSON.parse(text); } catch (e) { return; }
    if (!r || r.t !== 'cfg') return;
    if ((cfg.at || 0) > (r.at || 0)) return;
    cfg = { at: r.at || 0, adultGames: r.adultGames || {} };
    try { root.localStorage.setItem('gamezone.admin.cfg.v2', JSON.stringify(cfg)); } catch (e) {}
    paintAll();
  }
  function subscribe() {
    var b = bus();
    if (!b || subsDone) return;
    subsDone = true;
    b.watch(BG_TOPIC + '#', onBgRec);
    b.watch(CFG_TOPIC, onCfgRec);
  }
  function publishBg(gameId) {
    var b = bus();
    var rec = shared.games[gameId];
    if (!b || !rec) return 0;
    rec.at = Date.now();
    return b.publish(BG_TOPIC + gameId, { t: 'bg', game: gameId, at: rec.at, activeId: rec.activeId, list: rec.list }, true);
  }
  function publishCfg() {
    var b = bus();
    cfg.at = Date.now();
    if (!b) return 0;
    return b.publish(CFG_TOPIC, { t: 'cfg', at: cfg.at, adultGames: cfg.adultGames }, true);
  }

  /* ── 배경 고르기 ────────────────────────────────────────── */
  function isAdultGame(gameId) { return !!(cfg.adultGames && cfg.adultGames[gameId]); }
  function findBg(gameId) {
    var adm = isAdmin();
    var d = dev[gameId];
    if (adm && d && d.activeId) {
      var a = pick(d.list, d.activeId);
      if (a) return { url: a.data, grade: a.grade || 'general', src: 'device', item: a };
    }
    var s = shared.games[gameId];
    if (s && s.activeId) {
      var a2 = pick(s.list, s.activeId);
      if (a2 && (adm || (a2.grade || 'general') !== 'adult')) {
        return { url: a2.data, grade: a2.grade || 'general', src: 'shared', item: a2 };
      }
    }
    return null;
  }
  function bgUrlFor(gameId) { var b = findBg(gameId); return b ? b.url : ''; }
  function listFor(gameId, src) {
    var rec = src === 'device' ? dev[gameId] : shared.games[gameId];
    var arr = (rec && rec.list) ? rec.list.slice() : [];
    if (src === 'shared' && !isAdmin()) arr = arr.filter(function (x) { return (x.grade || 'general') !== 'adult'; });
    return arr;
  }

  /* ── 그림 줄이기 ────────────────────────────────────────── */
  function compress(file) {
    return new Promise(function (res, rej) {
      var url = URL.createObjectURL(file), im = new Image();
      im.onload = function () {
        try {
          var w = im.naturalWidth || im.width, h = im.naturalHeight || im.height;
          var s = Math.min(1, MAX_SIDE / Math.max(w, h));
          var cw = Math.max(1, Math.round(w * s)), ch = Math.max(1, Math.round(h * s));
          var cv = DOC.createElement('canvas');
          cv.width = cw; cv.height = ch;
          var cx = cv.getContext('2d');
          cx.fillStyle = '#000'; cx.fillRect(0, 0, cw, ch);
          cx.drawImage(im, 0, 0, cw, ch);
          URL.revokeObjectURL(url);
          res({ data: cv.toDataURL('image/jpeg', QUALITY), w: cw, h: ch });
        } catch (e) { URL.revokeObjectURL(url); rej(e); }
      };
      im.onerror = function () { URL.revokeObjectURL(url); rej(new Error('decode')); };
      im.src = url;
    });
  }

  /* ── 게임 페이지: 배경 적용 ─────────────────────────────── */
  var gameWrap = {};
  function wrapped() { return !!gameWrap.done; }
  function applyToGamePage() {
    if (!PAGE_GAME) return;
    var g = GAME[PAGE_GAME];
    if (isAdultGame(PAGE_GAME) && !isAdmin()) { showAdultBlock(); return; }
    var url = bgUrlFor(PAGE_GAME);
    if (g.bg === 'cbg') {
      wrapCustomBG();
      if (gameWrap.pending && gameWrap.pending[PAGE_GAME] && url && !gameWrap.customSeen) {
        try { gameWrap.pending[PAGE_GAME](url); } catch (e) {}
      }
    } else if (g.bg === 'body') {
      applyBodyBg(url);
    }
  }
  function wrapCustomBG() {
    var C = root.CustomBG;
    if (!C || C.__pa) return;
    gameWrap.done = true;
    var origUrl = C.activeUrl, origApply = C.applyActive;
    gameWrap.pending = {};
    C.activeUrl = function (g) {
      var u = '';
      try { u = origUrl.call(C, g); } catch (e) { u = ''; }
      if (u) { gameWrap.customSeen = true; return u; }
      return bgUrlFor(g || PAGE_GAME) || '';
    };
    C.applyActive = function (g, cb) {
      var key = g || PAGE_GAME;
      gameWrap.pending[key] = cb;
      return origApply.call(C, g, function (u) {
        if (u) { gameWrap.customSeen = true; if (cb) cb(u); return; }
        var x = bgUrlFor(key);
        if (cb) cb(x || null);
      });
    };
    C.__pa = 1;
  }
  function applyBodyBg(url) {
    var html = DOC.documentElement, body = DOC.body;
    if (!url) {
      if (html.dataset.paBg) { html.style.backgroundImage = ''; html.style.background = ''; delete html.dataset.paBg; }
      return;
    }
    html.dataset.paBg = '1';
    html.style.backgroundImage = 'linear-gradient(rgba(4,7,14,.55),rgba(4,7,14,.72)), url("' + url + '")';
    html.style.backgroundSize = 'cover, cover';
    html.style.backgroundPosition = 'center, center';
    html.style.backgroundAttachment = 'fixed, fixed';
    if (body) body.style.backgroundColor = 'transparent';
  }
  function showAdultBlock() {
    var old = DOC.getElementById('paAdultBlock');
    if (old) return;
    var d = DOC.createElement('div');
    d.id = 'paAdultBlock';
    d.setAttribute('style', 'position:fixed;inset:0;z-index:2147483200;display:flex;align-items:center;justify-content:center;padding:24px;background:radial-gradient(900px 600px at 50% 0%,rgba(177,140,255,.18),transparent 60%),#080b13;color:#eef2ff;font:15px/1.6 "Pretendard","Malgun Gothic","Apple SD Gothic Neo",system-ui,sans-serif;text-align:center');
    d.innerHTML = '<div style="max-width:330px">'
      + '<div style="font-size:40px;line-height:1">🌙</div>'
      + '<h2 style="margin:12px 0 6px;font-size:20px">성인용으로 지정된 게임이에요</h2>'
      + '<p style="margin:0 0 16px;font-size:13px;color:#9aa6c4">관리자가 성인용으로 지정한 게임이라 일반 사용자에게는 공개되지 않습니다.<br>관리자로 로그인하면 열 수 있어요.</p>'
      + '<button type="button" id="paAdultHome" style="font:inherit;font-weight:800;color:#0a0d15;border:0;border-radius:14px;padding:12px 18px;cursor:pointer;background:linear-gradient(140deg,#ffcb4d,#ffe9a8)">포털로 돌아가기</button>'
      + '</div>';
    DOC.body.appendChild(d);
    DOC.getElementById('paAdultHome').addEventListener('click', function () { location.href = '../index.html'; });
  }

  /* ── 포털: 카드 배경·성인용 표시·필터 ───────────────────── */
  var filterMode = 'all';   /* all | general | adult */
  function cardOf(gameId) { return DOC.querySelector('[data-gz-card="' + gameId + '"]'); }
  function paintPortal() {
    var adm = isAdmin();
    var btn = DOC.getElementById('gzAdminBtn');
    if (btn) {
      btn.classList.toggle('on', adm);
      btn.innerHTML = adm ? '🛡️ 관리자 <b>켜짐</b>' : '🛡️ 관리자';
    }
    var st = DOC.getElementById('gzAdminState');
    if (st) st.textContent = adm ? '관리자 권한 사용 중 — 성인용 공개·배경 관리' : '';
    var bar = DOC.getElementById('gzFilter');
    if (bar) bar.hidden = !adm;
    GAMES.forEach(function (g) {
      var card = cardOf(g.id);
      if (!card) return;
      var adultGame = isAdultGame(g.id);
      var adultView = adultGame && !adm;
      card.hidden = adultView;
      card.classList.toggle('gz-adult', adultGame);
      var badge = card.querySelector('.gzAdultBadge');
      if (adultGame) {
        if (!badge) {
          badge = DOC.createElement('span');
          badge.className = 'gzAdultBadge';
          card.appendChild(badge);
        }
        badge.textContent = adm ? '🌙 성인용' : '';
        badge.hidden = !adm;
      } else if (badge) {
        badge.remove();
      }
      var b = findBg(g.id);
      var old = card.querySelector('.gzCover');
      if (b) {
        if (!old) {
          old = DOC.createElement('img');
          old.className = 'gzCover';
          old.alt = '';
          card.insertBefore(old, card.firstChild);
        }
        if (old.getAttribute('src') !== b.url) old.src = b.url;
        card.classList.add('has-cover');
      } else {
        if (old) old.remove();
        card.classList.remove('has-cover');
      }
    });
    applyFilter();
  }
  function applyFilter() {
    var adm = isAdmin();
    GAMES.forEach(function (g) {
      var card = cardOf(g.id);
      if (!card) return;
      var adult = isAdultGame(g.id);
      var show = true;
      if (!adm) show = !adult;
      else if (filterMode === 'general') show = !adult;
      else if (filterMode === 'adult') show = adult;
      card.hidden = !show;
    });
    var bar = DOC.getElementById('gzFilter');
    if (bar && adm) {
      Array.prototype.forEach.call(bar.querySelectorAll('[data-pa-filter]'), function (b) {
        b.classList.toggle('on', b.getAttribute('data-pa-filter') === filterMode);
      });
    }
  }
  function paintAll(gameId) {
    if (IS_PORTAL) paintPortal();
    else if (!gameId || gameId === PAGE_GAME) applyToGamePage();
  }

  /* ── 스타일 ─────────────────────────────────────────────── */
  function css() {
    if (DOC.getElementById('paStyle')) return;
    var s = DOC.createElement('style');
    s.id = 'paStyle';
    s.textContent = [
      '.gzCover{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;opacity:.30;z-index:0;pointer-events:none}',
      '.card.has-cover::after{opacity:.05}',
      '.card.has-cover .top,.card.has-cover .tags,.card.has-cover .foot{text-shadow:0 1px 8px rgba(0,0,0,.75)}',
      '.gz-adult{border-color:rgba(177,140,255,.5)!important}',
      '.gzAdultBadge{position:absolute;right:12px;top:12px;z-index:4;font-size:10.5px;font-weight:800;letter-spacing:.04em;color:#0a0d15;background:linear-gradient(140deg,#c9a6ff,#efe2ff);border-radius:999px;padding:4px 9px}',
      '.gzAdultBadge[hidden]{display:none}',
      '.admbar{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:2px}',
      '.admbtn{font:inherit;font-size:12px;font-weight:800;color:#dbe6ff;background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.16);border-radius:999px;padding:7px 12px;cursor:pointer}',
      '.admbtn b{color:#ffcb4d;font-weight:900}',
      '.admbtn.on{background:linear-gradient(140deg,rgba(177,140,255,.3),rgba(255,203,77,.22));border-color:rgba(255,203,77,.55);color:#fff}',
      '.admstate{font-size:11.5px;color:#8b9ac0}',
      '.gzfilter{display:flex;gap:6px;flex-wrap:wrap;align-items:center;padding:10px 12px;border-radius:14px;background:rgba(255,255,255,.04);border:1px dashed rgba(255,255,255,.14)}',
      '.gzfilter[hidden]{display:none}',
      '.gzfilter .lb{font-size:11.5px;font-weight:800;color:#8b9ac0;margin-right:2px}',
      '.gzfilter button{font:inherit;font-size:11.5px;font-weight:800;color:#cbd6f0;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.13);border-radius:999px;padding:6px 11px;cursor:pointer}',
      '.gzfilter button.on{background:linear-gradient(140deg,#ffcb4d,#ffe9a8);color:#0a0d15;border-color:transparent}',
      /* 관리자 패널 */
      '.paWrap{position:fixed;inset:0;z-index:2147483300;display:flex;align-items:flex-end;justify-content:center;background:rgba(3,5,12,.78);backdrop-filter:blur(6px)}',
      '.paSheet{width:100%;max-width:520px;max-height:92vh;overflow:auto;border-radius:20px 20px 0 0;border:1px solid rgba(255,255,255,.13);border-bottom:0;padding:16px 16px calc(20px + env(safe-area-inset-bottom));background:linear-gradient(180deg,#151d30,#0b111d);color:#eef2ff;font:13.5px/1.5 "Pretendard","Malgun Gothic","Apple SD Gothic Neo",system-ui,sans-serif;box-shadow:0 -20px 60px rgba(0,0,0,.7)}',
      '.paHead{display:flex;align-items:center;gap:8px;margin-bottom:12px}',
      '.paHead h3{margin:0;font-size:16px;font-weight:900;letter-spacing:-.01em;flex:1 1 auto}',
      '.paX{width:34px;height:34px;flex:0 0 auto;border-radius:50%;border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.06);color:#eef2ff;font-size:14px;cursor:pointer}',
      '.paLbl{font-size:11.5px;font-weight:800;color:#8b9ac0;margin:12px 0 6px;letter-spacing:.02em}',
      '.paChips{display:flex;gap:6px;overflow-x:auto;padding-bottom:4px;-webkit-overflow-scrolling:touch}',
      '.paChip{flex:0 0 auto;font:inherit;font-size:12px;font-weight:800;color:#cbd6f0;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.13);border-radius:999px;padding:8px 11px;cursor:pointer;white-space:nowrap}',
      '.paChip.on{background:linear-gradient(140deg,#ffcb4d,#ffe9a8);color:#0a0d15;border-color:transparent}',
      '.paPrev{position:relative;margin-top:10px;height:132px;border-radius:14px;overflow:hidden;border:1px solid rgba(255,255,255,.14);background:linear-gradient(150deg,#1b2440,#101728);display:grid;place-items:center}',
      '.paPrev img{width:100%;height:100%;object-fit:cover}',
      '.paPrev .none{font-size:11.5px;color:#8b9ac0;text-align:center;line-height:1.6;padding:0 16px}',
      '.paPrev .tag{position:absolute;left:8px;top:8px;font-size:10px;font-weight:900;border-radius:999px;padding:3px 8px;background:rgba(0,0,0,.6);border:1px solid rgba(255,255,255,.25);color:#ffe7a1}',
      '.paRow{display:flex;gap:8px;margin-top:10px;flex-wrap:wrap}',
      '.paFile{position:relative;flex:1 1 150px;display:flex;align-items:center;justify-content:center;gap:7px;min-height:44px;border-radius:12px;cursor:pointer;font-weight:900;font-size:13px;color:#08101f;background:linear-gradient(180deg,#ffe7a1,#f6c561 60%,#e2ac3d)}',
      '.paFile input{position:absolute;width:1px;height:1px;opacity:0;pointer-events:none}',
      '.paGo{flex:1 1 150px;min-height:44px;border:0;border-radius:12px;font:inherit;font-size:14px;font-weight:900;color:#08101f;background:linear-gradient(180deg,#9ef0c4,#4ee6a8 60%,#2ec98c);cursor:pointer}',
      '.paGo:disabled{opacity:.45}',
      '.paRadio{display:flex;gap:6px;flex-wrap:wrap}',
      '.paRadio label{flex:1 1 120px;display:flex;align-items:center;gap:7px;font-size:12.5px;font-weight:800;color:#cbd6f0;background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.12);border-radius:12px;padding:10px 11px;cursor:pointer}',
      '.paRadio label.on{border-color:#ffcb4d;background:rgba(255,203,77,.14);color:#fff}',
      '.paRadio input{accent-color:#ffcb4d}',
      '.paGrid{display:grid;grid-template-columns:repeat(3,1fr);gap:7px;margin-top:8px}',
      '.paItem{position:relative;border-radius:11px;overflow:hidden;border:1px solid rgba(255,255,255,.14);background:#101828;aspect-ratio:3/4;padding:0;cursor:pointer}',
      '.paItem img{width:100%;height:100%;object-fit:cover;display:block}',
      '.paItem.on{outline:2px solid #ffd45c;outline-offset:-2px}',
      '.paItem .g{position:absolute;left:3px;top:3px;font-size:9px;font-weight:900;border-radius:999px;padding:2px 6px;background:rgba(0,0,0,.66);color:#ffe7a1;border:1px solid rgba(255,255,255,.2)}',
      '.paItem .g.adult{color:#e6d4ff;border-color:rgba(177,140,255,.6)}',
      '.paItem .d{position:absolute;right:3px;top:3px;width:22px;height:22px;border-radius:50%;border:1px solid rgba(255,255,255,.3);background:rgba(0,0,0,.62);color:#ffd0d0;font-size:12px;line-height:1;cursor:pointer}',
      '.paItem .now{position:absolute;left:3px;bottom:3px;font-size:9px;font-weight:900;border-radius:999px;padding:2px 6px;background:rgba(0,0,0,.66);color:#9ef0c4}',
      '.paEmpty{grid-column:1/-1;padding:14px 10px;border:1px dashed rgba(255,255,255,.16);border-radius:12px;text-align:center;font-size:11.5px;color:#8b9ac0;line-height:1.6}',
      '.paMsg{min-height:16px;margin-top:8px;font-size:11.5px;font-weight:700;color:#9fb0d6}',
      '.paMsg.bad{color:#ff9a9a}',
      '.paMsg.good{color:#9ef0c4}',
      '.paAdultRow{display:flex;align-items:center;gap:9px;margin-top:12px;padding:11px 12px;border-radius:12px;background:rgba(177,140,255,.1);border:1px solid rgba(177,140,255,.32);font-size:12.5px;font-weight:700;color:#ded0ff}',
      '.paAdultRow input{width:18px;height:18px;accent-color:#b18cff}',
      '.paFoot{display:flex;gap:8px;margin-top:14px}',
      '.paFoot button{flex:1 1 auto;min-height:40px;border-radius:12px;border:1px solid rgba(255,255,255,.16);background:rgba(255,255,255,.06);color:#dbe6ff;font:inherit;font-size:12.5px;font-weight:800;cursor:pointer}',
      '.paNote{font-size:10.5px;color:#7d89ab;line-height:1.6;margin-top:8px}'
    ].join('\n');
    DOC.head.appendChild(s);
  }

  /* ── 로그인 창 ──────────────────────────────────────────── */
  function openLogin() {
    css();
    var old = DOC.getElementById('paLogin');
    if (old && old.parentNode) old.parentNode.removeChild(old);
    var nick = currentNick();
    var can = nick === ADMIN_NICK;
    var w = DOC.createElement('div');
    w.className = 'paWrap';
    w.id = 'paLogin';
    w.innerHTML = '<div class="paSheet" style="max-width:380px;border-radius:20px;border-bottom:1px solid rgba(255,255,255,.13);padding-bottom:20px">'
      + '<div class="paHead"><h3>🛡️ 관리자 로그인</h3><button class="paX" type="button" id="paLoginX" aria-label="닫기">✕</button></div>'
      + '<p style="margin:0 0 8px;font-size:12px;color:#9aa6c4;line-height:1.6">관리자는 <b>닉네임 ‘석호’</b>와 <b>관리자 암호</b>가 모두 맞아야 열립니다.<br>한 번 로그인하면 <b>로그아웃하기 전까지</b> 이 기기에서 권한이 유지돼요.</p>'
      + '<div style="margin:0 0 10px;font-size:11.5px;font-weight:800;color:' + (can ? '#9ef0c4' : '#ff9a9a') + '">'
      + (can ? '✔ 지금 닉네임: 석호 — 관리자 조건을 만족합니다'
        : '✖ 지금 닉네임: ' + (nick ? esc(nick) : '(없음)') + ' — 닉네임이 ‘석호’인 계정만 관리자 권한을 사용할 수 있습니다.') + '</div>'
      + '<input class="paInp" id="paPw" type="password" inputmode="text" autocomplete="current-password" placeholder="관리자 암호"'
      + (can ? '' : ' disabled')
      + ' style="width:100%;box-sizing:border-box;font:inherit;font-size:16px;font-weight:800;text-align:center;color:#eef2ff;background:rgba(0,0,0,.32);border:1px solid rgba(255,255,255,.18);border-radius:14px;padding:13px 12px;outline:none">'
      + '<div class="paMsg bad" id="paLoginErr">' + (can ? '' : '닉네임이 ‘석호’인 계정만 관리자 권한을 사용할 수 있습니다.') + '</div>'
      + '<button class="paGo" id="paLoginGo" type="button" style="width:100%;margin-top:6px"' + (can ? '' : ' disabled') + '>로그인</button>'
      + '</div>';
    DOC.body.appendChild(w);
    var inp = DOC.getElementById('paPw'), err = DOC.getElementById('paLoginErr'), go = DOC.getElementById('paLoginGo');
    setTimeout(function () { try { if (can) inp.focus(); } catch (e) {} }, 80);
    function submit() {
      if (go.disabled) return;
      go.disabled = true; err.textContent = '확인 중…';
      loginDetail(inp.value).then(function (r) {
        if (!r.ok) {
          err.textContent = r.error === 'nick'
            ? '닉네임이 ‘석호’인 계정만 관리자 권한을 사용할 수 있습니다.'
            : '암호가 맞지 않습니다.';
          go.disabled = false; try { inp.select(); } catch (e) {}
          return;
        }
        if (w.parentNode) w.parentNode.removeChild(w);
        paintAll();
        openPanel();
      });
    }
    go.addEventListener('click', submit);
    DOC.getElementById('paLoginX').addEventListener('click', function () { if (w.parentNode) w.parentNode.removeChild(w); });
    inp.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); submit(); } });
    w.addEventListener('click', function (e) { if (e.target === w) w.parentNode.removeChild(w); });
  }

  /* ── 관리자 패널 ────────────────────────────────────────── */
  var panelGame = GAMES[0].id;
  var pending = null;        /* { data, w, h, name } */
  function openPanel() {
    if (!isAdmin()) { openLogin(); return; }
    css();
    var old = DOC.getElementById('paPanel');
    if (old && old.parentNode) old.parentNode.removeChild(old);
    var w = DOC.createElement('div');
    w.className = 'paWrap';
    w.id = 'paPanel';
    DOC.body.appendChild(w);
    renderPanel();
    w.addEventListener('click', function (e) { if (e.target === w) closePanel(); });
  }
  function closePanel() {
    pending = null;
    var w = DOC.getElementById('paPanel');
    if (w && w.parentNode) w.parentNode.removeChild(w);
  }
  function renderPanel() {
    var w = DOC.getElementById('paPanel');
    if (!w) return;
    var g = GAME[panelGame] || GAMES[0];
    var devRec = dev[g.id] || (dev[g.id] = { game: g.id, activeId: '', list: [] });
    var shRec = shared.games[g.id] || (shared.games[g.id] = { at: 0, activeId: '', list: [] });
    var curDev = pick(devRec.list, devRec.activeId);
    var curSh = pick(shRec.list, shRec.activeId);
    var bg = findBg(g.id);
    var chips = GAMES.map(function (x) {
      return '<button type="button" class="paChip' + (x.id === g.id ? ' on' : '') + '" data-pa-game="' + x.id + '">' + x.icon + ' ' + esc(x.name) + '</button>';
    }).join('');
    var items = [];
    listForDev(g.id).forEach(function (it) {
      items.push('<button type="button" class="paItem' + (devRec.activeId === it.id ? ' on' : '') + '" data-pa-dev="' + it.id + '">'
        + '<img alt="" src="' + it.data + '">'
        + '<span class="g' + (it.grade === 'adult' ? ' adult' : '') + '">' + (it.grade === 'adult' ? '성인' : '일반') + ' · 나</span>'
        + (devRec.activeId === it.id ? '<span class="now">적용 중</span>' : '')
        + '<span class="d" role="button" aria-label="삭제" data-pa-deldev="' + it.id + '">✕</span></button>');
    });
    listFor(g.id, 'shared').forEach(function (it) {
      items.push('<button type="button" class="paItem' + (shRec.activeId === it.id && !curDev ? ' on' : '') + '" data-pa-sh="' + it.id + '">'
        + '<img alt="" src="' + it.data + '">'
        + '<span class="g' + (it.grade === 'adult' ? ' adult' : '') + '">' + (it.grade === 'adult' ? '성인' : '일반') + ' · 모두</span>'
        + (shRec.activeId === it.id && !curDev ? '<span class="now">적용 중</span>' : '')
        + '<span class="d" role="button" aria-label="삭제" data-pa-delsh="' + it.id + '">✕</span></button>');
    });
    if (!items.length) items.push('<div class="paEmpty">아직 올린 배경이 없습니다.<br>아래에서 사진을 골라 [적용]을 누르면 바로 바뀝니다.</div>');

    w.innerHTML = '<div class="paSheet">'
      + '<div class="paHead"><h3>🛡️ 관리자 — 배경·사진 관리</h3><button class="paX" type="button" id="paClose" aria-label="닫기">✕</button></div>'
      + '<div class="paLbl">게임 고르기</div>'
      + '<div class="paChips">' + chips + '</div>'
      + '<div class="paPrev">'
      + (bg ? '<img alt="" src="' + bg.url + '"><span class="tag">' + (bg.grade === 'adult' ? '🌙 성인용' : '일반용') + ' · ' + (bg.src === 'device' ? '나에게' : '모두에게') + '</span>'
        : '<div class="none">' + esc(g.name) + '에 적용 중인 관리자 배경이 없습니다.<br>기본 배경으로 동작해요.</div>')
      + '</div>'
      + '<div class="paRow">'
      + '<label class="paFile">📷 사진 고르기<input type="file" accept="image/*" id="paFile" multiple></label>'
      + '<button class="paGo" id="paApply" type="button"' + (pending ? '' : ' disabled') + '>적용</button>'
      + '</div>'
      + '<div class="paMsg" id="paMsg">' + (pending ? '고른 사진: ' + esc(pending.name) + ' — 적용 대상을 고르고 [적용]을 누르세요' : '') + '</div>'
      + '<div class="paLbl">적용 대상</div>'
      + '<div class="paRadio" id="paWhere">'
      + '<label class="on"><input type="radio" name="paWhere" value="device" checked> 📱 나에게 <span style="font-size:10.5px;color:#8b9ac0">(이 기기만)</span></label>'
      + '<label><input type="radio" name="paWhere" value="shared"> 🌐 모두에게 <span style="font-size:10.5px;color:#8b9ac0">(공용)</span></label>'
      + '</div>'
      + '<div class="paLbl">공개 등급</div>'
      + '<div class="paRadio" id="paGrade">'
      + '<label class="on"><input type="radio" name="paGrade" value="general" checked> 일반용 <span style="font-size:10.5px;color:#8b9ac0">(누구나)</span></label>'
      + '<label><input type="radio" name="paGrade" value="adult"> 🌙 성인용 <span style="font-size:10.5px;color:#8b9ac0">(관리자만)</span></label>'
      + '</div>'
      + '<div class="paLbl">보관된 배경 (' + esc(g.name) + ')</div>'
      + '<div class="paGrid">' + items.join('') + '</div>'
      + '<div class="paAdultRow"><input type="checkbox" id="paAdultGame"' + (isAdultGame(g.id) ? ' checked' : '') + '>'
      + '<span>이 게임을 <b>성인용</b>으로 지정 — 일반 사용자에게 카드가 숨고 주소로 들어와도 잠깁니다</span></div>'
      + '<div class="paFoot"><button type="button" id="paLogout">관리자 로그아웃</button></div>'
      + '<div class="paNote">' + (g.bg === 'portal' ? '이 게임은 종이 화면이라 게임 안에는 배경을 깔지 않고 포털 카드에만 적용됩니다.'
        : g.bg === 'body' ? '이 게임은 페이지 배경으로 적용됩니다(게임 화면이 덮으면 안 보일 수 있어요).'
          : '게임 안에서는 [내 사진 배경]이 없을 때 관리자 배경이 먼저 보입니다.') + '<br>“나에게”는 이 기기 IndexedDB에만 저장되고, “모두에게”는 공용 보존 메시지로 모든 기기에 전달됩니다.</div>'
      + '</div>';

    DOC.getElementById('paClose').addEventListener('click', closePanel);
    Array.prototype.forEach.call(w.querySelectorAll('[data-pa-game]'), function (b) {
      b.addEventListener('click', function () { panelGame = b.getAttribute('data-pa-game'); pending = null; renderPanel(); });
    });
    var file = DOC.getElementById('paFile');
    file.addEventListener('change', function () {
      var f = file.files && file.files[0];
      file.value = '';
      if (!f) return;
      say('사진 준비 중…');
      compress(f).then(function (out) {
        pending = { data: out.data, w: out.w, h: out.h, name: (f.name || '사진').slice(0, 30) };
        renderPanel();
        var m = DOC.getElementById('paMsg');
        if (m) m.textContent = '고른 사진: ' + pending.name + ' — 적용 대상을 고르고 [적용]을 누르세요';
      }).catch(function () { say('이 사진은 브라우저가 열지 못했어요 (HEIC 등) — JPG로 바꿔 주세요', 'bad'); });
    });
    if (pending) {
      var ap = DOC.getElementById('paApply');
      if (ap) ap.disabled = false;
    }
    Array.prototype.forEach.call(w.querySelectorAll('#paWhere label, #paGrade label'), function (lb) {
      lb.addEventListener('click', function () {
        var box = lb.parentNode;
        Array.prototype.forEach.call(box.querySelectorAll('label'), function (x) { x.classList.remove('on'); });
        lb.classList.add('on');
      });
    });
    var applyBtn = DOC.getElementById('paApply');
    applyBtn.addEventListener('click', function () {
      if (!pending) { say('먼저 사진을 골라 주세요', 'bad'); return; }
      var where = (w.querySelector('input[name=paWhere]:checked') || {}).value || 'device';
      var grade = (w.querySelector('input[name=paGrade]:checked') || {}).value || 'general';
      var img = pending;
      pending = null;
      renderPanel();
      applyBg(g.id, img, where, grade);
    });
    w.querySelectorAll('[data-pa-dev]');
    Array.prototype.forEach.call(w.querySelectorAll('[data-pa-dev]'), function (b) {
      b.addEventListener('click', function (e) {
        if (e.target && e.target.getAttribute && e.target.getAttribute('data-pa-deldev')) return;
        devRec.activeId = b.getAttribute('data-pa-dev');
        saveDevice(g.id).then(function () { paintAll(g.id); renderPanel(); say('이 기기에서 적용했습니다', 'good'); });
      });
    });
    Array.prototype.forEach.call(w.querySelectorAll('[data-pa-sh]'), function (b) {
      b.addEventListener('click', function (e) {
        if (e.target && e.target.getAttribute && e.target.getAttribute('data-pa-delsh')) return;
        shRec.activeId = b.getAttribute('data-pa-sh');
        shared.games[g.id] = shRec;
        publishBg(g.id);
        paintAll(g.id); renderPanel(); say('모두에게 적용했습니다', 'good');
      });
    });
    Array.prototype.forEach.call(w.querySelectorAll('[data-pa-deldev]'), function (b) {
      b.addEventListener('click', function (e) {
        e.preventDefault(); e.stopPropagation();
        delBg(g.id, 'device', b.getAttribute('data-pa-deldev'));
      });
    });
    Array.prototype.forEach.call(w.querySelectorAll('[data-pa-delsh]'), function (b) {
      b.addEventListener('click', function (e) {
        e.preventDefault(); e.stopPropagation();
        delBg(g.id, 'shared', b.getAttribute('data-pa-delsh'));
      });
    });
    DOC.getElementById('paAdultGame').addEventListener('change', function () {
      var on = this.checked;
      if (on) cfg.adultGames[g.id] = 1; else delete cfg.adultGames[g.id];
      publishCfg();
      paintAll();
      say(on ? '이 게임을 성인용으로 지정했습니다 — 일반 사용자에게는 숨겨집니다' : '일반용으로 되돌렸습니다 — 누구나 볼 수 있습니다', 'good');
    });
    DOC.getElementById('paLogout').addEventListener('click', function () { logout(); });
  }
  function listForDev(gameId) { return listFor(gameId, 'device'); }
  function say(msg, cls) {
    var m = DOC.getElementById('paMsg');
    if (!m) return;
    m.className = 'paMsg' + (cls ? ' ' + cls : '');
    m.textContent = msg;
  }
  function applyBg(gameId, img, where, grade) {
    var item = { id: nowId(), grade: grade, data: img.data, w: img.w, h: img.h, ts: Date.now(), name: img.name || '사진' };
    if (where === 'device') {
      var rec = dev[gameId] || { game: gameId, activeId: '', list: [] };
      rec.list = (rec.list || []).slice(-(MAX_LIST - 1)).concat([item]);
      rec.activeId = item.id;
      dev[gameId] = rec;
      saveDevice(gameId).then(function () { paintAll(gameId); renderPanel(); say('나에게 적용했습니다 — 이 기기에서만 보입니다', 'good'); });
    } else {
      var s = shared.games[gameId] || { at: 0, activeId: '', list: [] };
      s.list = (s.list || []).slice(-(MAX_LIST - 1)).concat([item]);
      s.activeId = item.id;
      shared.games[gameId] = s;
      /* 모두에게 = 이 기기의 개인 배경보다 우선 — 예전 “나에게” 적용은 꺼 둔다 */
      if (dev[gameId] && dev[gameId].activeId) {
        dev[gameId].activeId = '';
        saveDevice(gameId);
      }
      var n = publishBg(gameId);
      paintAll(gameId);
      renderPanel();
      say(n ? '모두에게 적용했습니다 — 공용 저장소에 올렸습니다' : '공용 저장소에 연결하지 못했습니다 — 잠시 뒤 다시 시도해 주세요', n ? 'good' : 'bad');
    }
  }
  function delBg(gameId, where, id) {
    if (where === 'device') {
      var rec = dev[gameId] || { activeId: '', list: [] };
      rec.list = (rec.list || []).filter(function (x) { return x.id !== id; });
      if (rec.activeId === id) rec.activeId = rec.list.length ? rec.list[rec.list.length - 1].id : '';
      dev[gameId] = rec;
      saveDevice(gameId).then(function () { paintAll(gameId); renderPanel(); say('삭제했습니다'); });
    } else {
      var s = shared.games[gameId] || { at: 0, activeId: '', list: [] };
      s.list = (s.list || []).filter(function (x) { return x.id !== id; });
      if (s.activeId === id) s.activeId = s.list.length ? s.list[s.list.length - 1].id : '';
      shared.games[gameId] = s;
      publishBg(gameId);
      paintAll(gameId); renderPanel(); say('삭제했습니다');
    }
  }

  /* ── 포털 부착 ──────────────────────────────────────────── */
  function wirePortal() {
    css();
    var btn = DOC.getElementById('gzAdminBtn');
    if (btn) btn.addEventListener('click', function () {
      if (isAdmin()) openPanel(); else openLogin();
    });
    var bar = DOC.getElementById('gzFilter');
    if (bar) {
      Array.prototype.forEach.call(bar.querySelectorAll('[data-pa-filter]'), function (b) {
        b.addEventListener('click', function () {
          filterMode = b.getAttribute('data-pa-filter');
          applyFilter();
        });
      });
    }
    paintPortal();
  }

  /* ── 시작 ───────────────────────────────────────────────── */
  /* 닉네임이 바뀌면(로그아웃·닉네임 변경) 권한을 다시 판단한다 */
  var lastNick = '';
  setInterval(function () {
    var n = currentNick();
    if (n === lastNick) return;
    lastNick = n;
    paintAll();
    if (!isAdmin()) {
      var p = DOC.getElementById('paPanel');
      if (p && p.parentNode) p.parentNode.removeChild(p);
    }
  }, 1500);
  try {
    var c = JSON.parse(root.localStorage.getItem('gamezone.admin.cfg.v2') || 'null');
    if (c && c.adultGames) cfg = { at: c.at || 0, adultGames: c.adultGames };
  } catch (e) {}
  loadDevice().then(function () {
    if (IS_PORTAL) paintPortal(); else applyToGamePage();
  });
  /* 공용 저장소 구독 — 포털·게임 모두 */
  (function waitBus(n) {
    if (bus()) { subscribe(); return; }
    if (n > 40) return;
    setTimeout(function () { waitBus(n + 1); }, 150);
  })(0);

  /* 게임 화면 안 적용 — 게임 스크립트가 DOMContentLoaded 에서 CustomBG.applyActive 를
     부르기 전에 감싸 두어야, 나중에 도착한 관리자 배경도 게임 화면에 걸린다. */
  if (PAGE_GAME && GAME[PAGE_GAME] && GAME[PAGE_GAME].bg === 'cbg') wrapCustomBG();

  if (DOC.readyState === 'loading') {
    DOC.addEventListener('DOMContentLoaded', function () {
      if (IS_PORTAL) wirePortal(); else setTimeout(applyToGamePage, 400);
    });
  } else {
    if (IS_PORTAL) wirePortal(); else setTimeout(applyToGamePage, 400);
  }

  root.PortalAdmin = {
    version: 1,
    games: GAMES,
    isAdmin: isAdmin,
    login: login,
    loginDetail: loginDetail,
    logout: logout,
    openLogin: openLogin,
    openPanel: openPanel,
    isAdultGame: isAdultGame,
    adultGames: function () { return cfg.adultGames || {}; },
    findBg: findBg,
    bgUrlFor: bgUrlFor,
    sharedRecord: function (id) { return shared.games[id] || null; },
    deviceRecord: function (id) { return dev[id] || null; },
    refresh: paintAll,
    sha256: sha256,
    adminHash: ADMIN_HASH,
    applyBgNow: function (gameId) { if (IS_PORTAL) paintPortal(); else applyToGamePage(); },
    pageGame: function () { return PAGE_GAME; }
  };
})(window);
