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
*/
(function (root) {
  'use strict';
  if (root.PFS && root.PFS.version >= 1) return;

  var KEY = 'gamezone.pfs.v1';
  var on = true;                       /* 기본: 시작할 때 전체화면 */
  var listeners = [];
  var bound = [];                      /* [{el, render}] */
  var btn = null;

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

  /* ── 공개 API ───────────────────────────────────────── */
  function set(v) { on = !!v; save(); apply(); return on; }

  var PFS = {
    version: 1,
    isOn: function () { return on; },
    set: set,
    on: function () { return set(true); },
    off: function () { return set(false); },
    toggle: function () { return set(!on); },
    /* 게임의 기존 버튼을 전체화면 버튼으로 쓴다 (중복 버튼을 만들지 않는다) */
    bind: function (el, render) {
      if (!el) return null;
      for (var i = 0; i < bound.length; i++) if (bound[i].el === el) return el;
      /* 게임이 이미 자기 버튼을 쓰면, 자동으로 만든 버튼은 지운다(중복 방지) */
      if (btn && el.getAttribute && el.getAttribute('data-pfs-own') !== null) {
        try { btn.parentNode.removeChild(btn); } catch (e) { }
        btn = null;
      }
      bound.push({ el: el, render: render || null });
      el.addEventListener('click', function (e) {
        if (e) { e.preventDefault(); }
        PFS.toggle();
      });
      try { (render || defaultRender)(el, on); } catch (e) { }
      return el;
    },
    attach: function (selector, render) {
      var list = document.querySelectorAll(selector || '[data-pfs]');
      for (var i = 0; i < list.length; i++) PFS.bind(list[i], render);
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
      btn.addEventListener('click', function (e) { e.preventDefault(); PFS.toggle(); });
      document.body.appendChild(btn);
      apply();
      return btn;
    },
    autoButton: true,
    render: apply
  };
  root.PFS = PFS;

  /* ── 기본 버튼 표시 여부 ──────────────────────────────────
     게임이 자기 상단 버튼(data-pfs-own)을 화면에 보여 주고 있으면 기본 버튼은 숨긴다.
     자기 버튼이 없는 화면(예: 1945 기체 선택)에서는 기본 버튼이 위쪽에 뜬다. */
  function ownVisible() {
    var list = document.querySelectorAll('[data-pfs-own]');
    var w = root.innerWidth, h = root.innerHeight;
    for (var i = 0; i < list.length; i++) {
      var el = list[i];
      var r = el.getBoundingClientRect();
      if (r.width < 5 || r.height < 5) continue;
      if (r.bottom < 0 || r.top > h || r.right < 0 || r.left > w) continue;
      var st = root.getComputedStyle(el);
      if (st.visibility === 'hidden' || st.display === 'none' || st.opacity === '0') continue;
      return true;
    }
    return false;
  }

  function syncAuto() {
    if (!PFS.autoButton) return;
    if (!btn) {
      if (!document.body) return;
      PFS.button();
      if (!btn) return;
    }
    btn.style.display = ownVisible() ? 'none' : '';
  }
  PFS.syncAuto = syncAuto;

  /* ── 부팅: 가능한 한 빨리 클래스를 건다(깜빡임 방지) ──── */
  injectCSS();
  apply();
  var _autoT = 0;
  function boot() {
    injectCSS();
    apply();
    syncAuto();
  }
  function tick() {
    if (!document.body) return;
    syncAuto();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
  root.addEventListener('load', boot);
  /* 화면이 바뀔 때(게임 화면 전환) 기본 버튼을 다시 판단한다 — 아주 가볍게 */
  ['click', 'pointerup', 'resize', 'orientationchange'].forEach(function (ev) {
    root.addEventListener(ev, function () {
      clearTimeout(_autoT);
      _autoT = setTimeout(tick, 120);
    }, true);
  });
  setInterval(tick, 700);
})(window);
