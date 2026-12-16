/* =============================================================================
   🙏 무르기 청하기 (undo_beg.js) — 한판 장기 · 한판 오목 공용
   -----------------------------------------------------------------------------
   정석호 님 요청(2026-12-15): "무르기 클릭시 한번만 물러줘 비굴한 목소리로
   청하기" — 무르기 버튼을 누르면
     ① 비굴한 목소리(Web Speech API · 한국어 · 높은 피치/느린 속도)로 빌고
     ② 굽신거리는 효과음(Web Audio API)을 내고
     ③ 화면에 비굴한 말풍선을 띄운다.

   · 음성 합성이 없는 브라우저에서도 말풍선과 효과음은 그대로 동작한다(안전 폴백).
     speak() 는 지원 여부를 돌려주기만 하고 예외를 밖으로 던지지 않는다.
   · 게임 쪽에서는 UndoBeg.beg({muted:!SET.sound}) 로 부르고, 돌려받은 대사를
     상대 화면(온라인)에 그대로 보여 주면 양쪽이 같은 빌림 문구를 본다.
   ============================================================================= */
(function (root) {
  'use strict';
  if (root.UndoBeg) return;

  /* 비굴한 대사 8종 — 누를 때마다 겹치지 않게 랜덤으로 고른다 */
  var LINES = [
    '아이고 형님~ 제발 딱 한 번만 물러주십쇼! 손이 미끄러졌어요~!',
    '제발요~ 이번 한 수만 눈 감아 주시면 평생 은혜 잊지 않겠습니다~!',
    '형님~ 제가 못나서 그렇습니다. 딱 한 수만 다시 둘 수 있게 해주십쇼~!',
    '아이고~ 이거 큰일 났네요. 한 번만, 정말 한 번만 물러주십쇼~!',
    '제가 죽을 죄를 지었습니다~ 한 수만 봐주시면 안 되겠습니까~!',
    '형님 발등에 눈물이 나도록 빌겠습니다~ 딱 한 수만요~!',
    '손모가지 비틀어 잡고 빌겠습니다~ 제발 한 번만 물러주십쇼~!',
    '이번 한 판은 형님 은혜로 살겠습니다~ 한 수만 눈 감아 주십쇼~!'
  ];
  var lastLine = '';
  function pick() {
    if (!LINES.length) return '';
    for (var i = 0; i < 12; i++) {
      var s = LINES[Math.floor(Math.random() * LINES.length)];
      if (s !== lastLine || LINES.length < 2) { lastLine = s; return s; }
    }
    lastLine = LINES[0];
    return lastLine;
  }

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c];
    });
  }

  /* ── 효과음(굽신) ─────────────────────────────────────────
     내려가는 스윽(밴드패스 노이즈) + 낮게 꺾이는 소리 + 작은 쿵.
     게임의 효과음 설정을 존중하려고 muted 를 받는다. */
  var AC = null;
  function ac() {
    if (AC) return AC;
    try { AC = new (root.AudioContext || root.webkitAudioContext)(); } catch (e) { AC = null; }
    return AC;
  }
  function tone(a, f0, f1, dur, vol, type, delay) {
    var t0 = a.currentTime + (delay || 0);
    var o = a.createOscillator(), g = a.createGain();
    o.type = type || 'sine';
    o.frequency.setValueAtTime(f0, t0);
    o.frequency.exponentialRampToValueAtTime(Math.max(30, f1), t0 + dur);
    g.gain.setValueAtTime(0.0001, t0);
    g.gain.exponentialRampToValueAtTime(vol, t0 + 0.02);
    g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    o.connect(g); g.connect(a.destination);
    o.start(t0); o.stop(t0 + dur + 0.03);
  }
  function bow() {
    var a = ac();
    if (!a) return false;
    try {
      if (a.state === 'suspended') { var p = a.resume(); if (p && p.catch) p.catch(function () { }); }
      var t0 = a.currentTime;
      /* ① 스윽 — 아래로 내려가는 숨소리 */
      var len = Math.floor(a.sampleRate * 0.34);
      var buf = a.createBuffer(1, len, a.sampleRate);
      var d = buf.getChannelData(0);
      for (var i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / len, 1.7);
      var s = a.createBufferSource(); s.buffer = buf;
      var bp = a.createBiquadFilter();
      bp.type = 'bandpass'; bp.Q.value = 1.3;
      bp.frequency.setValueAtTime(1500, t0);
      bp.frequency.exponentialRampToValueAtTime(340, t0 + 0.32);
      var g = a.createGain(); g.gain.value = 0.16;
      s.connect(bp); bp.connect(g); g.connect(a.destination); s.start(t0);
      /* ② 아이고~ — 꺾이며 떨어지는 두 음 */
      tone(a, 620, 300, 0.20, 0.085, 'triangle', 0.02);
      tone(a, 430, 190, 0.26, 0.075, 'triangle', 0.16);
      /* ③ 이마를 조아리는 작은 쿵 */
      tone(a, 150, 70, 0.12, 0.11, 'sine', 0.30);
      return true;
    } catch (e) { return false; }
  }

  /* ── 발음용 글 정제 ───────────────────────────────────────
     2026-12-16 정석호 님: "장기랑 바둑 특수기호 ! 같은거는 발음하지 않도록"
     화면의 말풍선·팝업 문구는 그대로 두고, 소리로 읽을 때만 한글·숫자·영문·공백만
     남긴다. ~ ! ? · … - ( ) [ ] " ' , . : ; 등 모든 특수기호는 공백으로 바꾼다. */
  function cleanSpeech(text) {
    var s = String(text == null ? '' : text);
    s = s.replace(/[^0-9A-Za-z\uAC00-\uD7A3\u1100-\u11FF\u3130-\u318F\s]/g, ' ');
    return s.replace(/\s+/g, ' ').trim();
  }

  /* ── 목소리(비굴) ─────────────────────────────────────────
     pitch 를 아주 높이고(2.0) 말끝을 늘여 애원하는 느낌. */
  function speak(text) {
    try {
      var S = root.speechSynthesis;
      if (!S || !root.SpeechSynthesisUtterance) return false;
      if (S.speaking || S.pending) { try { S.cancel(); } catch (e) { } }
      var line = cleanSpeech(text || lastLine || LINES[0] || '');
      if (!line) line = cleanSpeech(LINES[0] || '제발 한 번만 물러주십쇼');
      var u = new root.SpeechSynthesisUtterance(line);
      u.lang = 'ko-KR';
      u.pitch = 2;          /* 최대한 높고 가는 목소리 */
      u.rate = 0.96;        /* 조금 느리게 — 애원하듯 */
      u.volume = 1;
      try {
        var vs = S.getVoices() || [], ko = null;
        for (var i = 0; i < vs.length; i++) {
          var lg = String(vs[i].lang || '').toLowerCase();
          if (lg.indexOf('ko') === 0) { ko = vs[i]; if (/female|여|Yuna|Goun|Sora/i.test(vs[i].name || '')) break; }
        }
        if (ko) u.voice = ko;
      } catch (e) { }
      S.speak(u);
      return true;
    } catch (e) { return false; }
  }

  /* ── 말풍선 ───────────────────────────────────────────── */
  var STYLE_ID = 'ubgStyle';
  function styles() {
    if (!root.document || root.document.getElementById(STYLE_ID)) return;
    var st = root.document.createElement('style');
    st.id = STYLE_ID;
    st.textContent = [
      '.ubg-bubble{position:fixed;left:50%;top:calc(62px + env(safe-area-inset-top));transform:translateX(-50%) scale(.82);',
      'z-index:2147483100;display:none;align-items:flex-start;gap:8px;max-width:min(88vw,430px);',
      'padding:11px 14px 12px;border-radius:16px 16px 16px 5px;',
      'background:linear-gradient(180deg,#fff8e6,#ffe6b8);color:#3a2405;',
      'border:1.5px solid rgba(150,100,20,.55);box-shadow:0 12px 34px rgba(0,0,0,.5),inset 0 1px 0 rgba(255,255,255,.8);',
      'font:800 12.5px/1.45 "Pretendard","Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",system-ui,sans-serif;',
      'opacity:0;pointer-events:none;transition:opacity .16s ease,transform .16s cubic-bezier(.2,1.5,.4,1);text-align:left}',
      '.ubg-bubble.show{display:flex;opacity:1;transform:translateX(-50%) scale(1);animation:ubgWob .52s ease-in-out .2s 1}',
      '.ubg-bubble.ok{background:linear-gradient(180deg,#e9fff3,#bdf4d6);color:#0c3b24;border-color:rgba(20,120,70,.5)}',
      '.ubg-bubble .ubg-ic{font-size:19px;line-height:1.15;flex:0 0 auto;filter:drop-shadow(0 2px 3px rgba(0,0,0,.2))}',
      '.ubg-bubble .ubg-tx{flex:1 1 auto;word-break:keep-all}',
      '.ubg-bubble::after{content:"";position:absolute;left:26px;bottom:-9px;width:14px;height:14px;',
      'background:inherit;border-right:1.5px solid rgba(150,100,20,.55);border-bottom:1.5px solid rgba(150,100,20,.55);',
      'transform:rotate(45deg);border-radius:0 0 4px 0}',
      '.ubg-bubble.ok::after{border-color:rgba(20,120,70,.5)}',
      '@keyframes ubgWob{0%,100%{transform:translateX(-50%) scale(1) rotate(0)}30%{transform:translateX(-50%) scale(1.03) rotate(-1.2deg)}65%{transform:translateX(-50%) scale(1.02) rotate(1deg)}}',
      '@media (prefers-reduced-motion: reduce){.ubg-bubble.show{animation:none}}'
    ].join('');
    (root.document.head || root.document.documentElement).appendChild(st);
  }
  var el = null, tHide = 0;
  function bubble(text, ms, kind) {
    if (!root.document || !root.document.body) return false;
    styles();
    if (!el || !el.parentNode) {
      el = root.document.createElement('div');
      el.id = 'ubgBubble';
      el.className = 'ubg-bubble';
      root.document.body.appendChild(el);
    }
    el.className = 'ubg-bubble' + (kind === 'ok' ? ' ok' : '');
    el.innerHTML = '<span class="ubg-ic">' + (kind === 'ok' ? '🤝' : '🙏') + '</span>'
      + '<span class="ubg-tx">' + esc(text) + '</span>';
    void el.offsetWidth;            /* 애니메이션 다시 시작 */
    el.classList.add('show');
    clearTimeout(tHide);
    tHide = setTimeout(function () { if (el) el.classList.remove('show'); }, ms || 2800);
    return true;
  }
  function hide() { clearTimeout(tHide); if (el) el.classList.remove('show'); }

  /* ── 한 번에: 목소리 + 효과음 + 말풍선 ───────────────────── */
  function beg(opts) {
    opts = opts || {};
    var line = opts.line || pick();
    bubble(line, opts.ms || 2900, opts.kind);
    var sound = true;
    if (opts.muted === true) sound = false;
    if (sound) { try { bow(); } catch (e) { } }
    var said = false;
    if (opts.voice !== false) { try { said = speak(line); } catch (e) { said = false; } }
    return { line: line, voice: said };
  }

  root.UndoBeg = {
    version: 2,
    lines: LINES,
    pick: pick,
    beg: beg,
    bubble: bubble,
    hide: hide,
    speak: speak,
    cleanSpeech: cleanSpeech,
    bow: bow,
    lastLine: function () { return lastLine; },
    voiceSupported: function () { try { return !!(root.speechSynthesis && root.SpeechSynthesisUtterance); } catch (e) { return false; } }
  };
})(typeof globalThis !== 'undefined' ? globalThis : this);
