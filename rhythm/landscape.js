/* =============================================================================
   한판 리듬 — 화면 모드 (landscape.js)
   -----------------------------------------------------------------------------
   홈에서 고른 화면 모드 하나로 고정된다. 기기를 돌려도 모드가 저절로 바뀌지 않는다.

   · 🖥️ 가로모드 (기본)
       세로 화면(폰을 세로로 들고 있음)에서는 #app 컨테이너를 통째로 90도 돌려
       '가로 화면'으로 만든다. screen.orientation.lock('landscape') 도 시도한다.
       #app { width:100vh; height:100vw; transform: rotate(90deg) translateY(-100vw) }
   · 👍 엄지 세로모드
       회전을 끄고 세로 화면 그대로 쓴다(한 손 엄지용 레이아웃).
       가로로 넓은 화면에서도 모드는 세로로 고정 — 세로 비율 프레임(430×900)을
       화면에 맞게 줄여 가운데 둔다. 터치 좌표는 프레임 좌표로 역변환한다.

   · 회전 상태의 터치 좌표는 toLocal() 로 게임 좌표계에 정확히 역변환한다.
       가로모드 화면(sx, sy) ← 로컬(x, y) : sx = vw - y, sy = x
   · 크기·회전·모드가 바뀔 때마다 window 에 'rhythm:landscape' 이벤트를 보낸다
     (캔버스·레이아웃이 이 이벤트로 다시 잰다).
   ============================================================================= */
(function (root) {
  'use strict';
  if (typeof document === 'undefined') return;

  var LS_MODE = 'rhythm.screenmode.v1';      /* 'land' | 'thumb' */
  var THUMB_W = 430, THUMB_H = 900;          /* 세로 프레임 기준 크기(가로 화면에서 줄여 쓴다) */

  var L = {
    mode: 'land',      /* 사용자가 홈에서 고른 모드 — 회전해도 바뀌지 않는다 */
    rotated: false,
    flip: false,       /* 가로모드에서 회전 방향을 180도 뒤집기 — 손에 쥔 방향에 맞춘다 */
    W: 0, H: 0,        /* #app(게임 좌표계) 크기 — 가로모드에서는 항상 W > H */
    vw: 0, vh: 0,      /* 실제 뷰포트 */
    scale: 1,          /* 세로 프레임을 줄인 비율(세로모드·가로 화면에서만 1이 아님) */
    left: 0, top: 0,   /* 프레임이 화면에서 시작하는 자리(화면 좌표) */
    locked: false
  };
  var app = null;
  var gotGesture = false;

  function el() {
    if (!app || !document.body.contains(app)) app = document.getElementById('app');
    return app;
  }

  function viewport() {
    var vw = Math.max(1, window.innerWidth || document.documentElement.clientWidth || 1);
    var vh = Math.max(1, window.innerHeight || document.documentElement.clientHeight || 1);
    if (window.visualViewport) {
      vw = Math.max(vw, Math.round(window.visualViewport.width) || 0);
      vh = Math.max(vh, Math.round(window.visualViewport.height) || 0);
    }
    return { vw: vw, vh: vh };
  }

  function readMode() {
    try { return localStorage.getItem(LS_MODE) === 'thumb' ? 'thumb' : 'land'; } catch (e) { return 'land'; }
  }

  /* 홈에서 고른 모드를 저장하고 바로 적용한다 — 이후 기기를 돌려도 이 모드로 고정 */
  function setMode(m) {
    L.mode = (m === 'thumb') ? 'thumb' : 'land';
    try { localStorage.setItem(LS_MODE, L.mode); } catch (e) { }
    if (L.mode === 'thumb') unlock();
    else lock();
    update();
    return L.mode;
  }

  /* 세로모드 — 회전 없이 세로 화면. 넓은 화면이면 세로 프레임을 줄여 가운데 둔다. */
  function measureThumb() {
    var a = el();
    L.rotated = false;
    var vw = L.vw, vh = L.vh;
    var ratio = vw / vh;
    var portraitish = ratio <= 0.94 && ratio >= 0.28;
    var w, h, sc, left, top;
    if (portraitish) {
      /* 폰을 세로로 들고 있음 — 화면을 그대로 다 쓴다 */
      w = vw; h = vh; sc = 1; left = 0; top = 0;
    } else {
      /* 가로·정사각 화면 — 430×900 세로 프레임을 화면에 맞게 줄여 가운데 */
      sc = Math.min(vw / THUMB_W, vh / THUMB_H);
      sc = Math.max(0.15, Math.min(sc, 1.35));
      w = THUMB_W; h = THUMB_H;
      left = Math.round((vw - w * sc) / 2);
      top = Math.round((vh - h * sc) / 2);
    }
    L.W = w; L.H = h; L.scale = sc; L.left = left; L.top = top;
    if (a) {
      a.style.left = '0px';
      a.style.top = '0px';
      a.style.right = 'auto';
      a.style.bottom = 'auto';
      a.style.width = w + 'px';
      a.style.height = h + 'px';
      a.style.transformOrigin = '0 0';
      a.style.transform = (sc === 1 && !left && !top) ? '' : ('translate(' + left + 'px,' + top + 'px) scale(' + sc + ')');
      a.classList.remove('rot90');
      a.classList.remove('rotflip');
      a.classList.remove('land');
      a.classList.add('thumbapp');
      a.setAttribute('data-rotated', '0');
      a.setAttribute('data-mode', 'thumb');
      a.style.setProperty('--cw', w + 'px');
      a.style.setProperty('--ch', h + 'px');
    }
  }

  /* 가로모드 — 세로로 서 있으면 90도 돌린다 */
  function measureLand() {
    var a = el();
    var rot = L.vh > L.vw;
    L.rotated = rot;
    L.scale = 1; L.left = 0; L.top = 0;
    L.W = rot ? L.vh : L.vw;
    L.H = rot ? L.vw : L.vh;
    if (a) {
      a.classList.remove('thumbapp');
      if (rot) {
        a.style.left = '0px';
        a.style.top = '0px';
        a.style.right = 'auto';
        a.style.bottom = 'auto';
        a.style.width = L.vh + 'px';
        a.style.height = L.vw + 'px';
        a.style.transformOrigin = '0 0';
        if (L.flip) {
          /* 180도 뒤집은 회전 — 게임 화면이 반대로 눕는다 */
          a.style.transform = 'translate(0px, ' + L.vh + 'px) rotate(-90deg)';
        } else {
          a.style.transform = 'rotate(90deg) translateY(-' + L.vw + 'px)';
        }
        a.classList.add('rot90');
        a.classList.toggle('rotflip', !!L.flip);
      } else {
        a.style.left = '';
        a.style.top = '';
        a.style.right = '';
        a.style.bottom = '';
        a.style.width = '';
        a.style.height = '';
        a.style.transform = '';
        a.style.transformOrigin = '';
        a.classList.remove('rot90');
        a.classList.remove('rotflip');
      }
      a.classList.toggle('land', L.W > L.H);
      a.setAttribute('data-rotated', rot ? '1' : '0');
      a.setAttribute('data-mode', 'land');
      a.style.setProperty('--cw', L.W + 'px');
      a.style.setProperty('--ch', L.H + 'px');
    }
  }

  function measure() {
    var v = viewport();
    L.vw = v.vw; L.vh = v.vh;
    if (L.mode === 'thumb') measureThumb();
    else measureLand();
    return L;
  }

  function fire() {
    try {
      window.dispatchEvent(new CustomEvent('rhythm:landscape', {
        detail: { mode: L.mode, rotated: L.rotated, W: L.W, H: L.H, vw: L.vw, vh: L.vh, scale: L.scale }
      }));
    } catch (e) {
      try { window.dispatchEvent(new Event('rhythm:landscape')); } catch (e2) { }
    }
  }

  function update() { measure(); fire(); return L; }

  function unlock() {
    try {
      var so = root.screen && root.screen.orientation;
      if (so && typeof so.unlock === 'function') so.unlock();
      else if (root.screen && typeof root.screen.unlockOrientation === 'function') root.screen.unlockOrientation();
    } catch (e) { }
    L.locked = false;
  }

  /* 화면 잠금 시도 — 가로모드에서만, 사용자 손짓 뒤에(브라우저 규칙) 한 번 */
  function lock() {
    if (L.mode !== 'land') return;
    try {
      var so = root.screen && root.screen.orientation;
      if (so && typeof so.lock === 'function') {
        var p = so.lock('landscape');
        if (p && p.then) p.then(function () { L.locked = true; }, function () { L.locked = false; });
      } else if (root.screen && typeof root.screen.lockOrientation === 'function') {
        root.screen.lockOrientation('landscape');
      }
    } catch (e) { L.locked = false; }
  }

  function gesture() {
    if (gotGesture) return;
    gotGesture = true;
    lock();
  }

  /* 화면 좌표 → 게임 좌표 (가로모드 회전 · 세로모드 프레임 축소 모두 반영) */
  function toLocal(cx, cy) {
    if (L.rotated) {
      if (L.flip) return { x: L.vh - cy, y: cx };
      return { x: cy, y: L.vw - cx };
    }
    var sc = L.scale || 1;
    return { x: (cx - (L.left || 0)) / sc, y: (cy - (L.top || 0)) / sc };
  }
  /* 게임 좌표 → 화면 좌표 — 시험·스크린샷 위치 계산용 */
  function toScreen(lx, ly) {
    if (L.rotated) {
      if (L.flip) return { x: ly, y: L.vh - lx };
      return { x: L.vw - ly, y: lx };
    }
    var sc = L.scale || 1;
    return { x: lx * sc + (L.left || 0), y: ly * sc + (L.top || 0) };
  }

  /* 가로모드에서 회전 방향 뒤집기 — 세로로 들고 있을 때 화면이 반대로 보이면 한 번 누른다 */
  function flip() {
    if (L.mode !== 'land') return false;
    L.flip = !L.flip;
    try { localStorage.setItem('rhythm.flip', L.flip ? '1' : '0'); } catch (e) { }
    update();
    return L.flip;
  }
  try { L.flip = localStorage.getItem('rhythm.flip') === '1'; } catch (e) { }
  L.mode = readMode();

  function init() {
    update();
    window.addEventListener('resize', update);
    window.addEventListener('orientationchange', function () {
      update();
      [60, 180, 400, 800].forEach(function (ms) { setTimeout(update, ms); });
    });
    if (window.visualViewport) {
      window.visualViewport.addEventListener('resize', update);
    }
    window.addEventListener('fullscreenchange', function () {
      setTimeout(function () { update(); if (document.fullscreenElement) lock(); }, 80);
    });
    window.addEventListener('pointerdown', gesture, { once: true, capture: true });
    window.addEventListener('keydown', gesture, { once: true, capture: true });
    window.addEventListener('touchstart', gesture, { once: true, capture: true, passive: true });
    document.addEventListener('visibilitychange', function () {
      if (!document.hidden) setTimeout(update, 80);
    });
  }

  root.RHYTHM_LAND = {
    init: init,
    update: update,
    lock: lock,
    unlock: unlock,
    measure: measure,
    setMode: setMode,
    mode: function () { return L.mode; },
    toLocal: toLocal,
    toScreen: toScreen,
    flip: flip,
    state: function () {
      return {
        mode: L.mode, rotated: L.rotated, flip: L.flip, W: L.W, H: L.H,
        vw: L.vw, vh: L.vh, scale: L.scale, left: L.left, top: L.top, locked: L.locked
      };
    }
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})(typeof globalThis !== 'undefined' ? globalThis : this);
