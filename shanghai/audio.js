/* =============================================================================
   한판 상하이 — 효과음 (audio.js) · WebAudio 합성 (외부 파일 0)
   · 마작패 부딪히는 "딱! 차르르" (딱 = 짧은 나무·뼈 클랙, 차르르 = 흩어지는 여러 클랙)
   · 선택 톡 · 불일치 툭 · 힌트 차임 · 되돌리기 · 섞기 · 클리어 팝 (동양 5음계)
   ============================================================================= */
(function (root) {
  'use strict';
  var ctx = null, enabled = true, master = null, noiseBuf = null;

  function ensure() {
    if (ctx) return ctx;
    var AC = root.AudioContext || root.webkitAudioContext;
    if (!AC) return null;
    try { ctx = new AC(); } catch (e) { return null; }
    master = ctx.createGain(); master.gain.value = 0.5; master.connect(ctx.destination);
    /* 짧은 화이트노이즈 버퍼(한 번 만들어 재사용) */
    var len = Math.floor(ctx.sampleRate * 0.25);
    noiseBuf = ctx.createBuffer(1, len, ctx.sampleRate);
    var d = noiseBuf.getChannelData(0);
    for (var i = 0; i < len; i++) d[i] = Math.random() * 2 - 1;
    return ctx;
  }
  function resume() { var c = ensure(); if (c && c.state === 'suspended') { try { c.resume(); } catch (e) {} } return c; }
  function setEnabled(v) { enabled = !!v; }

  function tone(freq, dur, type, gain, when, slideTo) {
    var c = ensure(); if (!c) return;
    var t0 = c.currentTime + (when || 0);
    var o = c.createOscillator(), g = c.createGain();
    o.type = type || 'sine'; o.frequency.setValueAtTime(freq, t0);
    if (slideTo) o.frequency.exponentialRampToValueAtTime(Math.max(20, slideTo), t0 + dur);
    g.gain.setValueAtTime(0.0001, t0);
    g.gain.exponentialRampToValueAtTime(Math.max(0.0002, gain || 0.2), t0 + 0.008);
    g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    o.connect(g); g.connect(master);
    o.start(t0); o.stop(t0 + dur + 0.03);
  }
  function noise(dur, f0, f1, gain, when, q) {
    var c = ensure(); if (!c) return;
    var t0 = c.currentTime + (when || 0);
    var src = c.createBufferSource(); src.buffer = noiseBuf;
    var flt = c.createBiquadFilter(); flt.type = 'bandpass';
    flt.frequency.setValueAtTime(f0, t0);
    flt.frequency.exponentialRampToValueAtTime(Math.max(60, f1 || f0), t0 + dur);
    flt.Q.value = q || 1.6;
    var g = c.createGain();
    g.gain.setValueAtTime(0.0001, t0);
    g.gain.exponentialRampToValueAtTime(Math.max(0.0002, gain || 0.2), t0 + 0.004);
    g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    src.connect(flt); flt.connect(g); g.connect(master);
    src.start(t0); src.stop(t0 + dur + 0.02);
  }

  /* 마작패 '딱' 한 번 */
  function clack(when, pitch, gain) {
    pitch = pitch || 1; gain = gain || 0.34;
    noise(0.035, 2200 * pitch, 900 * pitch, gain, when, 2.2);
    tone(760 * pitch, 0.055, 'triangle', gain * 0.6, when, 420 * pitch);
    tone(2050 * pitch, 0.03, 'square', gain * 0.14, when, 1500 * pitch);
  }

  var SFX = {
    resume: resume,
    setEnabled: setEnabled,
    enabled: function () { return enabled; },
    select: function () { if (!enabled) return; resume(); tone(1180, 0.045, 'triangle', 0.16, 0, 900); noise(0.02, 3200, 1800, 0.1, 0, 2); },
    /* 매칭 성공 — "딱! 차르르" */
    match: function (combo) {
      if (!enabled) return; resume();
      clack(0, 1, 0.36);
      clack(0.06, 1.12, 0.3);
      var n = 5 + Math.min(4, combo || 0);
      for (var i = 0; i < n; i++) clack(0.12 + i * 0.032 + Math.random() * 0.012, 0.85 + Math.random() * 0.5, 0.12 + Math.random() * 0.1);
      var base = [523.25, 587.33, 659.25, 783.99, 880][Math.min(4, combo || 0)];
      tone(base, 0.22, 'sine', 0.1, 0.1);
      tone(base * 1.5, 0.26, 'sine', 0.07, 0.14);
    },
    nope: function () { if (!enabled) return; resume(); tone(170, 0.11, 'sawtooth', 0.1, 0, 120); noise(0.05, 300, 160, 0.12, 0, 1); },
    blocked: function () { if (!enabled) return; resume(); tone(140, 0.07, 'triangle', 0.09, 0, 110); },
    hint: function () { if (!enabled) return; resume(); tone(1174.7, 0.12, 'sine', 0.12, 0); tone(1568, 0.18, 'sine', 0.1, 0.09); },
    undo: function () { if (!enabled) return; resume(); tone(500, 0.09, 'triangle', 0.12, 0, 340); tone(380, 0.1, 'triangle', 0.08, 0.06, 300); },
    shuffle: function () {
      if (!enabled) return; resume();
      for (var i = 0; i < 14; i++) clack(i * 0.038 + Math.random() * 0.015, 0.8 + Math.random() * 0.7, 0.14 + Math.random() * 0.12);
      for (var j = 0; j < 5; j++) tone(880 + j * 120, 0.08, 'sine', 0.05, 0.1 + j * 0.05);
    },
    start: function () { if (!enabled) return; resume(); tone(659.25, 0.14, 'sine', 0.12, 0); tone(783.99, 0.16, 'sine', 0.11, 0.08); tone(1046.5, 0.22, 'sine', 0.1, 0.16); },
    clear: function () {
      if (!enabled) return; resume();
      var notes = [523.25, 587.33, 659.25, 783.99, 880, 1046.5, 1174.7];
      notes.forEach(function (f, i) { tone(f, 0.42, 'triangle', 0.14, i * 0.09); tone(f * 2, 0.3, 'sine', 0.05, i * 0.09); });
      for (var i2 = 0; i2 < 10; i2++) clack(0.7 + i2 * 0.04, 0.9 + Math.random() * 0.6, 0.1 + Math.random() * 0.08);
      tone(1046.5, 0.9, 'sine', 0.1, 0.72); tone(1318.5, 0.9, 'sine', 0.08, 0.76);
    },
    fail: function () { if (!enabled) return; resume(); tone(392, 0.25, 'triangle', 0.1, 0, 300); tone(311, 0.3, 'triangle', 0.09, 0.18, 240); }
  };
  root.SH_AUDIO = SFX;
})(window);
