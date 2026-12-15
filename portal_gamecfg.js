/* =============================================================================
   gameZONE 게임 설정 읽기 (portal_gamecfg.js)
   -----------------------------------------------------------------------------
   관리자 페이지(portal_admin.js)가 정한 게임 설정을 게임 페이지가 읽는다.
   지금은 '무르기 횟수'(게임 id -> 횟수) 하나다.

   저장·동기화 방식은 관리자 페이지와 같은 것을 쓴다.
     · 이 기기  : localStorage 'gamezone.admin.cfg.v2'   (관리자가 바꾸면 즉시 저장)
     · 모든 기기: 공용 보존 메시지 gamezone/v1/cwclab1/cfg (portal_admin.js publishCfg)
                  → 포털 접속 표시 모듈(portal_presence.js)의 같은 버스로 구독한다.

   값 규칙
     0,1,2,3,5,10 …  무르기 가능 횟수
     -1              무제한
     없음            기본 3회
   ============================================================================= */
(function (root) {
  'use strict';
  if (root.PortalGameCfg) return;

  var KEY = 'gamezone.admin.cfg.v2';
  var BASE_TOPIC = 'gamezone/v1/cwclab1/cfg';
  var TOPIC = BASE_TOPIC;
  var DEF = 3;
  var cfg = { at: 0, undo: {} };
  var subs = [];

  try {
    var nsm = /[?&]pans=([A-Za-z0-9]{1,12})/.exec(location.search);
    var NS = nsm ? ('-' + nsm[1].toLowerCase()) : '';
    if (!NS) { try { NS = sessionStorage.getItem('gz.ns') || ''; } catch (e) { NS = ''; } }
    if (NS) TOPIC = BASE_TOPIC + NS;
  } catch (e) { }

  function intOf(v, d) {
    if (v === 'inf' || v === '무제한' || v === true) return -1;
    var n = parseInt(v, 10);
    if (!isFinite(n)) return d;
    if (n < 0) return -1;
    if (n > 99) n = 99;
    return n;
  }
  function fire() {
    for (var i = 0; i < subs.length; i++) { try { subs[i](api); } catch (e) { } }
  }
  function apply(rec) {
    if (!rec) return false;
    var at = rec.at || 0;
    if (at && at < (cfg.at || 0)) return false;
    cfg = { at: Math.max(at, cfg.at || 0), undo: rec.undo || {} };
    fire();
    return true;
  }
  function readLocal() {
    try {
      var c = JSON.parse(root.localStorage.getItem(KEY) || 'null');
      if (c && c.undo) apply({ at: c.at || 0, undo: c.undo });
    } catch (e) { }
  }

  var api = {
    version: 1,
    topic: TOPIC,
    /* 게임 id('janggi'|'omok') 의 무르기 횟수 — -1 이면 무제한 */
    undo: function (game) {
      var v = (cfg.undo && game in cfg.undo) ? cfg.undo[game] : null;
      return v == null ? DEF : intOf(v, DEF);
    },
    counts: function () {
      var o = {};
      for (var k in (cfg.undo || {})) o[k] = intOf(cfg.undo[k], DEF);
      return o;
    },
    at: function () { return cfg.at || 0; },
    onChange: function (fn) {
      if (typeof fn !== 'function') return function () { };
      subs.push(fn);
      return function () {
        var i = subs.indexOf(fn);
        if (i >= 0) subs.splice(i, 1);
      };
    },
    refresh: readLocal
  };

  root.PortalGameCfg = api;
  readLocal();
  try {
    root.addEventListener('storage', function (e) {
      if (e && e.key === KEY) readLocal();
    });
  } catch (e) { }

  /* 공용 보존 메시지 구독 — 버스가 늦게 준비되면 잠깐 기다린다(관리자 페이지와 같은 방식) */
  (function waitBus(n) {
    var b = null;
    try { b = root.PortalPresence && root.PortalPresence.bus; } catch (e) { b = null; }
    if (b && typeof b.watch === 'function') {
      try {
        b.watch(TOPIC, function (text) {
          var r = null;
          try { r = JSON.parse(text); } catch (e) { return; }
          if (!r || r.t !== 'cfg') return;
          apply({ at: r.at || 0, undo: r.undo || {} });
          /* 관리자 페이지가 같은 열쇠에 성인용 지정·이미지 셋도 함께 저장한다.
             덮어쓰지 말고 무르기 값만 얹어 둔다. */
          try {
            var cur = JSON.parse(root.localStorage.getItem(KEY) || 'null') || {};
            if (!cur.at || (r.at || 0) >= (cur.at || 0)) {
              cur.at = Math.max(r.at || 0, cur.at || 0);
              cur.undo = r.undo || {};
              root.localStorage.setItem(KEY, JSON.stringify(cur));
            }
          } catch (e) { }
        });
      } catch (e) { }
      return;
    }
    if (n > 40) return;
    setTimeout(function () { waitBus(n + 1); }, 180);
  })(0);
})(typeof globalThis !== 'undefined' ? globalThis : this);
