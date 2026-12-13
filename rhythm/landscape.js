/* =============================================================================
   한판 리듬 — 무조건 가로모드 (landscape.js)
   -----------------------------------------------------------------------------
   세로 화면(폰을 세로로 들고 있음)에서는 #app 컨테이너를 통째로 90도 돌려
   '가로 화면'으로 만든다. 어떤 경우에도 세로모드 UI 가 나오지 않는다.

   · screen.orientation.lock('landscape') 를 먼저 시도(전체화면·안드로이드 크롬 등)
   · 잠금이 안 먹히거나 세로로 들고 있으면
       #app { width:100vh; height:100vw; transform: rotate(90deg) translateY(-100vw) }
     로 회전 — 회전 뒤에도 화면을 꽉 채운다.
   · 회전 상태의 터치 좌표는 toLocal() 로 가로 좌표계에 정확히 역변환한다.
       화면(sx, sy) ← 로컬(x, y) : sx = vw - y, sy = x
       로컬(x, y) ← 화면(sx, sy) : x = sy, y = vw - sx
   · 크기·회전이 바뀔 때마다 window 에 'rhythm:landscape' 이벤트를 보낸다
     (캔버스·레이아웃이 이 이벤트로 다시 잰다).
   ============================================================================= */
(function (root) {
  'use strict';
  if (typeof document === 'undefined') return;

  var L = {
    rotated: false,
    flip: false,       /* 회전 방향을 180도 뒤집기 — 손에 쥔 방향에 맞춘다 */
    W: 0, H: 0,        /* #app(게임 좌표계) 크기 — 항상 W > H */
    vw: 0, vh: 0,      /* 실제 뷰포트 */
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

  /* 화면이 세로로 서 있으면(높이 > 너비) 90도 돌린다 */
  function measure() {
    var v = viewport();
    L.vw = v.vw; L.vh = v.vh;
    var rot = L.vh > L.vw;
    L.rotated = rot;
    L.W = rot ? L.vh : L.vw;
    L.H = rot ? L.vw : L.vh;
    var a = el();
    if (a) {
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
    }
    return L;
  }

  function fire() {
    try {
      window.dispatchEvent(new CustomEvent('rhythm:landscape', { detail: { rotated: L.rotated, W: L.W, H: L.H, vw: L.vw, vh: L.vh } }));
    } catch (e) {
      try { window.dispatchEvent(new Event('rhythm:landscape')); } catch (e2) { }
    }
  }

  function update() { measure(); fire(); return L; }

  /* 화면 잠금 시도 — 사용자 손짓 뒤에(브라우저 규칙) 한 번 */
  function lock() {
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

  /* 화면 좌표 → 게임(가로) 좌표 */
  function toLocal(cx, cy) {
    if (!L.rotated) return { x: cx, y: cy };
    if (L.flip) return { x: L.vh - cy, y: cx };
    return { x: cy, y: L.vw - cx };
  }
  /* 게임(가로) 좌표 → 화면 좌표 — 시험·스크린샷 위치 계산용 */
  function toScreen(lx, ly) {
    if (!L.rotated) return { x: lx, y: ly };
    if (L.flip) return { x: ly, y: L.vh - lx };
    return { x: L.vw - ly, y: lx };
  }

  /* 회전 방향 뒤집기 — 세로로 들고 있을 때 화면이 반대로 보이면 한 번 누른다 */
  function flip() {
    L.flip = !L.flip;
    try { localStorage.setItem('rhythm.flip', L.flip ? '1' : '0'); } catch (e) { }
    update();
    return L.flip;
  }
  try { L.flip = localStorage.getItem('rhythm.flip') === '1'; } catch (e) { }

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
    measure: measure,
    toLocal: toLocal,
    toScreen: toScreen,
    flip: flip,
    state: function () { return { rotated: L.rotated, flip: L.flip, W: L.W, H: L.H, vw: L.vw, vh: L.vh, locked: L.locked }; }
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})(typeof globalThis !== 'undefined' ? globalThis : this);
