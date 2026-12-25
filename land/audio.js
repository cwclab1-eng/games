/* =============================================================================
   한판 땅따먹기 · audio.js — WebAudio 아케이드 효과음 (외부 음원 0)
   -----------------------------------------------------------------------------
   tick(선 긋기) · claim(영역 점령 "촤아악!") · clear(80% 팡파르) · item · hit · gameover …
   ============================================================================= */
(function (root) {
  'use strict';
  var AC = root.AudioContext || root.webkitAudioContext;
  var ctx = null, master = null, noiseBuf = null;
  var enabled = true;

  function ensure() {
    if (!AC) return null;
    if (!ctx) {
      try {
        ctx = new AC();
        master = ctx.createGain();
        master.gain.value = 0.5;
        master.connect(ctx.destination);
      } catch (e) { ctx = null; return null; }
    }
    if (ctx.state === 'suspended') { try { ctx.resume(); } catch (e) {} }
    return ctx;
  }
  function now() { return ctx.currentTime; }
  function tone(freq, dur, opt) {
    if (!enabled) return;
    var c = ensure(); if (!c) return;
    opt = opt || {};
    try {
      var t0 = now() + (opt.delay || 0);
      var o = c.createOscillator(), g = c.createGain();
      o.type = opt.type || 'square';
      o.frequency.setValueAtTime(freq, t0);
      if (opt.to) o.frequency.exponentialRampToValueAtTime(Math.max(20, opt.to), t0 + dur);
      var v = (opt.gain == null ? 0.16 : opt.gain);
      g.gain.setValueAtTime(0.0001, t0);
      g.gain.exponentialRampToValueAtTime(v, t0 + Math.min(0.02, dur * 0.25));
      g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
      o.connect(g); g.connect(master);
      o.start(t0); o.stop(t0 + dur + 0.02);
    } catch (e) {}
  }
  function noise(dur, opt) {
    if (!enabled) return;
    var c = ensure(); if (!c) return;
    opt = opt || {};
    try {
      if (!noiseBuf) {
        noiseBuf = c.createBuffer(1, c.sampleRate * 1.2, c.sampleRate);
        var d = noiseBuf.getChannelData(0);
        for (var i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
      }
      var t0 = now() + (opt.delay || 0);
      var src = c.createBufferSource(); src.buffer = noiseBuf; src.loop = true;
      var f = c.createBiquadFilter(); f.type = opt.filter || 'bandpass';
      f.frequency.setValueAtTime(opt.freq || 1200, t0);
      if (opt.to) f.frequency.exponentialRampToValueAtTime(Math.max(60, opt.to), t0 + dur);
      f.Q.value = opt.q == null ? 0.9 : opt.q;
      var g = c.createGain();
      var v = (opt.gain == null ? 0.22 : opt.gain);
      g.gain.setValueAtTime(0.0001, t0);
      g.gain.exponentialRampToValueAtTime(v, t0 + (opt.attack || 0.01));
      g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
      src.connect(f); f.connect(g); g.connect(master);
      src.start(t0); src.stop(t0 + dur + 0.05);
    } catch (e) {}
  }

  var lastTick = 0;
  var API = {
    setEnabled: function (b) { enabled = !!b; if (enabled) ensure(); },
    enabled: function () { return enabled; },
    unlock: function () { ensure(); },
    /* 이름별 효과음 */
    play: function (name, opt) {
      if (!enabled) return;
      opt = opt || {};
      switch (name) {
        case 'click': tone(660, 0.05, { type: 'triangle', gain: 0.10 }); break;
        case 'trailStart': tone(520, 0.06, { type: 'square', gain: 0.08 }); break;
        case 'tick': {
          var t = (root.performance && performance.now) ? performance.now() : Date.now();
          if (t - lastTick < 55) break;
          lastTick = t;
          tone(1100 + Math.random() * 200, 0.035, { type: 'square', gain: 0.045 }); break;
        }
        case 'claim': {
          /* "촤아악!" — 상승 스윕 + 노이즈 버스트 + 반짝임 */
          noise(0.5, { freq: 500, to: 4200, gain: 0.28, attack: 0.02 });
          tone(220, 0.42, { type: 'sawtooth', to: 1320, gain: 0.14 });
          tone(660, 0.3, { type: 'triangle', to: 1980, gain: 0.10, delay: 0.06 });
          tone(1320, 0.16, { type: 'sine', gain: 0.10, delay: 0.22 });
          break;
        }
        case 'item': {
          [784, 988, 1175, 1568].forEach(function (f, i) { tone(f, 0.12, { type: 'triangle', gain: 0.14, delay: i * 0.055 }); });
          break;
        }
        case 'freeze': {
          [1568, 1319, 1047, 880].forEach(function (f, i) { tone(f, 0.16, { type: 'sine', gain: 0.12, delay: i * 0.05 }); });
          noise(0.35, { freq: 5000, to: 2500, gain: 0.08, filter: 'highpass' });
          break;
        }
        case 'shield': {
          tone(523, 0.2, { type: 'triangle', gain: 0.16, to: 1047 });
          tone(1047, 0.25, { type: 'sine', gain: 0.12, delay: 0.08 });
          break;
        }
        case 'hit': {
          noise(0.3, { freq: 700, to: 120, gain: 0.32, filter: 'lowpass' });
          tone(180, 0.3, { type: 'sawtooth', to: 50, gain: 0.22 });
          break;
        }
        case 'timeup': {
          tone(440, 0.2, { type: 'square', gain: 0.14, to: 220 });
          tone(220, 0.3, { type: 'square', gain: 0.12, delay: 0.18 });
          break;
        }
        case 'bossCapture': {
          noise(0.6, { freq: 300, to: 5000, gain: 0.3, attack: 0.03 });
          [392, 523, 659, 784, 1047].forEach(function (f, i) { tone(f, 0.22, { type: 'sawtooth', gain: 0.13, delay: 0.05 + i * 0.06 }); });
          break;
        }
        case 'split': {
          tone(320, 0.18, { type: 'sawtooth', to: 640, gain: 0.12 });
          tone(640, 0.18, { type: 'sawtooth', to: 320, gain: 0.12, delay: 0.14 });
          break;
        }
        case 'clear': {
          /* 80% 클리어 팡파르 */
          var seq = [523.25, 659.25, 783.99, 1046.5, 783.99, 1046.5, 1318.5];
          seq.forEach(function (f, i) {
            tone(f, i === seq.length - 1 ? 0.7 : 0.18, { type: 'square', gain: 0.15, delay: i * 0.11 });
            tone(f / 2, i === seq.length - 1 ? 0.7 : 0.18, { type: 'triangle', gain: 0.10, delay: i * 0.11 });
          });
          noise(0.5, { freq: 3000, gain: 0.08, filter: 'highpass', delay: 0.77, attack: 0.01 });
          break;
        }
        case 'gameover': {
          [440, 392, 330, 262, 196].forEach(function (f, i) { tone(f, 0.34, { type: 'triangle', gain: 0.16, delay: i * 0.2 }); });
          break;
        }
        case 'shoot': tone(880, 0.06, { type: 'sine', gain: 0.03, to: 440 }); break;
        case 'minionClear': tone(740, 0.07, { type: 'triangle', gain: 0.09 }); break;
      }
    }
  };
  root.LandAudio = API;
})(typeof window !== 'undefined' ? window : this);
