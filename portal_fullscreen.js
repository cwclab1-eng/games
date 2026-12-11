/* ===== 공용 · 인앱 전체화면 (portal_fullscreen.js) =====
   정석호 님 요청 (2026-12-05): "시작시 전체화면 / 화면상단 전체화면 해제버튼 / 하단안내 금지"

   · 브라우저 전체화면 API(요청 함수)는 쓰지 않는다 — 안드로이드 크롬이
     화면 아래에 "전체 화면을 종료하려면 상단에서 드래그…" 시스템 안내를 띄우고
     이 안내는 자바스크립트로 끌 수 없기 때문이다.
   · 대신 페이지 안에서 스스로 '전체화면 모드'를 만든다.
     - 켜짐(기본): 위아래 바깥 여백 없이 화면을 꽉 채우고, 장식용 제목·안내문
       (.pfs-hide)은 감춘다.
     - 꺼짐: 일반 웹페이지처럼 위아래 여백과 안내문이 함께 보인다.
   · 상태는 같은 주소(origin)의 localStorage('gamezone.pfs.v1')에 남겨
     포털 → 게임 → 포털로 옮겨도 그대로 이어진다. 기본값은 '켜짐'.
   · 화면 위쪽에 전체화면 해제/복귀 버튼을 둔다. 게임이 이미 자기 상단 버튼을
     가지고 있으면 PFS.bind(그 버튼)으로 그 버튼을 그대로 쓴다(중복 버튼 없음).

   ── v2 (2026-12-05 긴급 수정) ───────────────────────────────
   · **클릭 1회 = 토글 1회 보장.** 게임 자체 클릭 처리와 이 모듈이 같은 버튼에
     함께 붙어 있으면 한 번 누를 때 토글이 두 번 실행되어 제자리로 돌아갔다.
     이제 toggle()은 (a) 같은 이벤트 처리 안에서 두 번째 호출을 무시하고
     (b) 아주 짧은 시간(80ms) 안의 겹친 호출도 무시한다. 핸들러가 몇 개 붙어
     있든 사용자가 한 번 누르면 정확히 한 번만 바뀐다.
   · PFS.bind(el, render, { noClick: true }) — 게임이 이미 자기 클릭 처리를
     갖고 있을 때는 이 모듈이 클릭 핸들러를 붙이지 않는다(그리기만 담당).
   · 게임의 자기 버튼이 다른 창(시작 안내·모달)에 **가려져 있으면** 공용 버튼을
     대신 띄운다(예전에는 가려진 줄 모르고 공용 버튼을 숨겨, 위쪽 전체화면
     버튼이 아예 눌리지 않는 화면이 있었다).
   · 전체화면이 실제로 바뀌었다는 것을 알 수 있게 아주 짧은 안내를 띄울 수 있다
     (0.9초, 터치는 통과). 게임 화면에서는 8px 여백 차이만으로는 바뀐 것을 알 수
     없어서 이 안내가 기본으로 켜져 있다(PFS.feedback = false 로 끔).
   · ── 알약 안내 겹침 정리 (2026-12-05 저녁, 정석호 님 영상) ──────
     게임이 이미 자기 안내(1945 "전체화면으로 꽉 채웠어요", 사다리 "일반 화면으로
     바꿨어요" 등)를 띄우는 화면에서는 이 알약이 **두 개 겹쳐** 보였다(정석호 님 영상).
     그런 게임은 상태를 바꾸는 그 순간만 안내를 끄면 된다:
       PFS.silent(function () { PFS.toggle(); });
     — PFS.silent 는 하는 동안만 PFS.feedback 을 꺼 두고 끝나면 원래대로 돌린다.
     안내가 따로 없는 게임은 그대로 두면 알약 하나만 뜬다(중복 없음).
*/
(function (root) {
  'use strict';
  if (root.PFS && root.PFS.version >= 2) return;

  var KEY = 'gamezone.pfs.v1';
  var on = true;                       /* 기본: 시작할 때 전체화면 */
  var listeners = [];
  var bound = [];                      /* [{el, render, noClick}] */
  var btn = null;
  var busy = false;                    /* 한 번의 클릭 안에서 겹친 토글 차단 */
  var lastAt = 0;                      /* 짧은 간격의 겹친 토글 차단 */

  /* ── 저장된 상태 ─────────────────────────────────────── */
  try {
    var saved = root.localStorage.getItem(KEY);
    if (saved === '0') on = false;
    else if (saved === '1') on = true;
  } catch (e) { }

  function save() { try { root.localStorage.setItem(KEY, on ? '1' : '0'); } catch (e) { } }

  /* ── 스타일 (한 번만) ─────────────────────────────────── */
  var CSS = [
    'html{--pfs-top:6px;--pfs-right:8px}',
    '#pfsBtn{position:fixed;z-index:2147483000;top:calc(var(--pfs-top) + env(safe-area-inset-top));',
    'right:calc(var(--pfs-right) + env(safe-area-inset-right));display:inline-flex;align-items:center;gap:5px;',
    'height:30px;padding:0 10px 0 9px;border-radius:999px;margin:0;',
    'font:800 11.5px/1 "Pretendard","Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",system-ui,-apple-system,sans-serif;',
    'color:#f2f6ff;background:rgba(10,15,26,.64);border:1px solid rgba(255,255,255,.3);',
    '-webkit-backdrop-filter:blur(6px);backdrop-filter:blur(6px);box-shadow:0 4px 14px rgba(0,0,0,.38);',
    'cursor:pointer;opacity:.92;transition:opacity .15s ease,background .15s ease,border-color .15s ease;',
    'letter-spacing:-.01em;text-decoration:none;-webkit-tap-highlight-color:transparent;white-space:nowrap}',
    '#pfsBtn:hover,#pfsBtn:active{opacity:1}',
    '#pfsBtn .pfs-i{font-size:13px;line-height:1;font-weight:700}',
    '#pfsBtn.on{background:rgba(255,203,77,.18);border-color:rgba(255,203,77,.66);color:#ffe9a8}',
    '@media (max-width:339px){#pfsBtn .pfs-t{display:none}#pfsBtn{padding:0 8px}}',
    '#pfsToast{position:fixed;left:50%;bottom:calc(18px + env(safe-area-inset-bottom));z-index:2147483100;',
    'transform:translateX(-50%) translateY(10px);pointer-events:none;opacity:0;',
    'padding:7px 14px;border-radius:999px;background:rgba(8,12,20,.88);border:1px solid rgba(255,255,255,.24);',
    'color:#eaf1ff;font:800 12px/1 "Pretendard","Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",system-ui,-apple-system,sans-serif;',
    'letter-spacing:-.01em;box-shadow:0 6px 20px rgba(0,0,0,.45);',
    'transition:opacity .18s ease,transform .18s ease}',
    '#pfsToast.show{opacity:1;transform:translateX(-50%) translateY(0)}',
    /* 켜짐 — 화면을 꽉 채운다 */
    'html.pfs-on body{padding-top:env(safe-area-inset-top) !important;padding-bottom:env(safe-area-inset-bottom) !important}',
    'html.pfs-on .pfs-hide{display:none !important}',
    /* 꺼짐 — 일반 페이지처럼 위아래 숨통 */
    'html.pfs-off body{padding-top:calc(env(safe-area-inset-top) + 8px) !important;',
    'padding-bottom:calc(env(safe-area-inset-bottom) + 8px) !important}'
  ].join('');

  function injectCSS() {
    if (document.getElementById('pfsCss')) return;
    var st = document.createElement('style');
    st.id = 'pfsCss';
    st.textContent = CSS;
    (document.head || document.documentElement).appendChild(st);
  }

  /* ── 상태 반영 ───────────────────────────────────────── */
  function defaultRender(el, isOn) {
    el.textContent = isOn ? '⤡' : '⛶';
    el.setAttribute('aria-pressed', isOn ? 'true' : 'false');
    el.setAttribute('aria-label', isOn ? '전체화면 해제' : '전체화면');
    el.title = isOn ? '전체화면 해제' : '전체화면';
    el.classList.toggle('on', isOn);
  }

  function apply() {
    var h = document.documentElement;
    if (!h) return;
    h.classList.toggle('pfs-on', on);
    h.classList.toggle('pfs-off', !on);
    if (document.body) {
      document.body.classList.toggle('pfs-on', on);
      document.body.classList.toggle('pfs-off', !on);
    }
    /* 기본 버튼 */
    if (btn) {
      btn.className = on ? 'on' : '';
      btn.innerHTML = '<span class="pfs-i">' + (on ? '⤡' : '⛶') + '</span>'
        + '<span class="pfs-t">' + (on ? '전체화면 해제' : '전체화면') + '</span>';
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      btn.setAttribute('aria-label', on ? '전체화면 해제' : '전체화면');
      btn.title = on ? '전체화면 해제 · 일반 화면으로 보기' : '전체화면으로 보기';
    }
    /* 게임이 가진 자기 버튼 */
    for (var i = 0; i < bound.length; i++) {
      try { (bound[i].render || defaultRender)(bound[i].el, on); } catch (e) { }
    }
    /* 알림 */
    for (var k = 0; k < listeners.length; k++) {
      try { listeners[k](on); } catch (e) { }
    }
    try {
      root.dispatchEvent(new CustomEvent('pfs:change', { detail: { on: on } }));
    } catch (e) { }
  }

  /* ── 화면에 잠깐 뜨는 안내(터치는 통과) ───────────────── */
  var toastEl = null, toastT = 0;
  function toast(text) {
    if (!document.body) return;
    if (!toastEl || !toastEl.parentNode) {
      toastEl = document.createElement('div');
      toastEl.id = 'pfsToast';
      toastEl.setAttribute('aria-live', 'polite');
      document.body.appendChild(toastEl);
    }
    toastEl.textContent = text;
    toastEl.classList.add('show');
    clearTimeout(toastT);
    toastT = setTimeout(function () { if (toastEl) toastEl.classList.remove('show'); }, 900);
  }

  /* ── 공개 API ───────────────────────────────────────── */
  /* 한 번의 사용자 동작 = 상태 변화 한 번.
     게임 자체 클릭 처리와 이 모듈이 같은 버튼에 붙어 있어도(게임이 toggle 이 아니라
     on/off 를 부르더라도) 같은 클릭 안에서 상태가 두 번 바뀌지 않는다. */
  function guard(force) {
    if (force) return true;
    var now = (root.Date && Date.now) ? Date.now() : 0;
    if (busy) return false;                     /* 같은 클릭 처리 안의 두 번째 호출 */
    if (now && now - lastAt < 60) return false; /* 붙어 있는 이벤트(pointerup→click) 중복 */
    busy = true;
    lastAt = now;
    if (root.Promise) root.Promise.resolve().then(function () { busy = false; });
    else setTimeout(function () { busy = false; }, 0);
    return true;
  }

  function set(v, force) {
    if (!guard(force)) return on;
    on = !!v;
    save();
    apply();
    return on;
  }

  function toggle(userGesture) {
    var was = on;
    var v = set(!on);
    if (v === was) return on;                    /* 겹친 호출로 막힌 경우 — 그대로 */
    if (PFS.feedback !== false && userGesture !== false) {
      toast(v ? '전체화면' : '전체화면 해제 · 일반 화면');
    }
    return v;
  }

  var PFS = {
    version: 2,
    feedback: true,           /* 기본 켜짐 — 게임이 자기 안내를 띄우면 silent() 로 그 순간만 끈다 */
    isOn: function () { return on; },
    set: set,
    on: function () { return set(true); },
    off: function () { return set(false); },
    toggle: function () { return toggle(true); },
    /* 게임이 자기 안내를 띄우는 화면에서 겹치지 않게 — 이 함수 동안만 알약 안내를 끈다 */
    silent: function (fn) {
      var prev = PFS.feedback;
      PFS.feedback = false;
      try { return (typeof fn === 'function') ? fn() : undefined; }
      finally { PFS.feedback = prev; }
    },
    /* 게임의 기존 버튼을 전체화면 버튼으로 쓴다 (중복 버튼을 만들지 않는다)
       opts.noClick=true — 게임이 이미 클릭 처리를 갖고 있을 때(그리기만 맡는다) */
    bind: function (el, render, opts) {
      if (!el) return null;
      opts = opts || {};
      var i;
      for (i = 0; i < bound.length; i++) {
        if (bound[i].el === el) {
          if (render) bound[i].render = render;
          return el;
        }
      }
      /* 이 버튼이 이 게임의 '자기 버튼'임을 표시 — 공용 버튼이 겹쳐 뜨지 않게 */
      try {
        if (opts.own !== false && el.setAttribute && !el.hasAttribute('data-pfs-own')) {
          el.setAttribute('data-pfs-own', '');
        }
      } catch (e) { }
      /* 게임이 이미 자기 버튼을 쓰면, 자동으로 만든 버튼은 지운다(중복 방지) */
      if (btn && el.getAttribute && el.getAttribute('data-pfs-own') !== null) {
        try { btn.parentNode.removeChild(btn); } catch (e) { }
        btn = null;
      }
      bound.push({ el: el, render: render || null, noClick: !!opts.noClick });
      if (!opts.noClick) {
        el.addEventListener('click', function (e) {
          if (e && e.preventDefault) e.preventDefault();
          toggle(true);
        });
      }
      try { (render || defaultRender)(el, on); } catch (e) { }
      return el;
    },
    attach: function (selector, render, opts) {
      var list = document.querySelectorAll(selector || '[data-pfs]');
      for (var i = 0; i < list.length; i++) PFS.bind(list[i], render, opts);
      return list.length;
    },
    onChange: function (fn) { if (typeof fn === 'function') { listeners.push(fn); try { fn(on); } catch (e) { } } },
    /* 화면 위쪽에 뜨는 기본 버튼 — 게임에 자기 버튼이 없을 때만 쓴다 */
    button: function (opts) {
      opts = opts || {};
      if (btn) return btn;
      if (!document.body) return null;
      btn = document.createElement('button');
      btn.id = 'pfsBtn';
      btn.type = 'button';
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      if (opts.top) document.documentElement.style.setProperty('--pfs-top', opts.top);
      if (opts.right) document.documentElement.style.setProperty('--pfs-right', opts.right);
      btn.addEventListener('click', function (e) { e.preventDefault(); toggle(true); });
      document.body.appendChild(btn);
      apply();
      return btn;
    },
    autoButton: true,
    render: apply
  };
  root.PFS = PFS;

  /* ── 기본 버튼 표시 여부 ──────────────────────────────────
     게임이 자기 상단 버튼(data-pfs-own)을 화면에 보여 주고 '실제로 눌릴 수 있으면'
     기본 버튼은 숨긴다. 시작 안내·모달에 가려져 있으면 기본 버튼을 대신 띄운다.
     자기 버튼이 없는 화면(예: 1945 기체 선택)에서도 기본 버튼이 위쪽에 뜬다. */
  function hitTest(el) {
    if (!document.elementFromPoint) return true;   /* 판단 불가 — 보이는 것으로 본다 */
    var r = el.getBoundingClientRect();
    var w = root.innerWidth, h = root.innerHeight;
    var x = Math.min(w - 1, Math.max(0, r.left + r.width / 2));
    var y = Math.min(h - 1, Math.max(0, r.top + r.height / 2));
    var top = document.elementFromPoint(x, y);
    if (!top) return true;
    if (top === el || el.contains(top) || top.contains(el)) return true;
    try {
      if (top.closest && top.closest('[data-pfs-own]')) return true;
    } catch (e) { }
    return false;                                   /* 다른 창에 가려져 눌리지 않는다 */
  }

  function ownVisible() {
    var list = document.querySelectorAll('[data-pfs-own]');
    if (!list.length) return false;
    /* 공용 버튼이 같은 자리에 떠 있으면 그 자신이 '가림'으로 잡혀 판단이 흔들린다.
       잠깐 감춰 두고(화면에는 그리지 않음) 순수하게 게임 버튼만 본다. */
    var prev = btn ? btn.style.display : null;
    if (btn && prev !== 'none') btn.style.display = 'none';
    var w = root.innerWidth, h = root.innerHeight, found = false;
    try {
      for (var i = 0; i < list.length; i++) {
        var el = list[i];
        if (el.id === 'pfsBtn') continue;
        var r = el.getBoundingClientRect();
        if (r.width < 5 || r.height < 5) continue;
        if (r.bottom < 0 || r.top > h || r.right < 0 || r.left > w) continue;
        var st = root.getComputedStyle(el);
        if (st.visibility === 'hidden' || st.display === 'none' || st.opacity === '0') continue;
        if (!hitTest(el)) continue;               /* 가려진 버튼은 없는 것으로 본다 */
        found = true;
        break;
      }
    } finally {
      if (btn && prev !== null) btn.style.display = prev;
    }
    return found;
  }

  function syncAuto() {
    if (!PFS.autoButton) return;
    if (!btn) {
      if (!document.body) return;
      PFS.button();
      if (!btn) return;
    }
    var want = ownVisible() ? 'none' : '';
    if (btn.style.display !== want) btn.style.display = want;   /* 바뀔 때만 쓴다 */
  }
  PFS.syncAuto = syncAuto;

  /* ── 부팅: 가능한 한 빨리 클래스를 건다(깜빡임 방지) ──── */
  injectCSS();
  apply();
  var _autoT = 0, _autoAt = 0;
  function boot() {
    injectCSS();
    apply();
    syncAuto();
  }
  /* 기본 버튼 표시 판단은 화면 배치를 강제로 계산한다(getBoundingClientRect·
     elementFromPoint). 2026-12-11 최적화: 0.7초마다 계속 돌리지 않고
       · 화면이 바뀌는 계기(클릭·화면 크기·탭 복귀)에서만
       · 그마저도 1.2초에 한 번을 넘지 않게 묶어서
     돌린다. 게임이 60fps 로 도는 중에 매번 배치를 다시 계산하던 것이
     '하다 보면 느려진다'의 한 원인이었다. */
  function tick(force) {
    if (!document.body) return;
    var now = Date.now();
    if (!force && now - _autoAt < 1200) return;
    if (document.hidden) return;                 /* 화면이 꺼져 있으면 쉰다 */
    _autoAt = now;
    syncAuto();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
  root.addEventListener('load', boot);
  /* 화면이 바뀔 때(게임 화면 전환) 기본 버튼을 다시 판단한다 — 아주 가볍게 */
  ['click', 'pointerup', 'resize', 'orientationchange', 'transitionend', 'animationend'].forEach(function (ev) {
    root.addEventListener(ev, function () {
      clearTimeout(_autoT);
      _autoT = setTimeout(tick, 160);
    }, true);
  });
  document.addEventListener('visibilitychange', function () { if (!document.hidden) { clearTimeout(_autoT); _autoT = setTimeout(tick, 200); } });
  /* 안전망 — 다른 경로로 화면이 바뀐 경우를 4초에 한 번만 확인한다 */
  setInterval(tick, 4000);
})(window);
