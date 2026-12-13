/* =============================================================================
   한판 리듬 — 음악 분석·채보 자동 생성  analyzer.js
   -----------------------------------------------------------------------------
   브라우저(Web Audio 로 푼 PCM)와 시험 화면에서 똑같이 도는 순수 계산 코드.
   DOM·오디오 장치를 모른다. float32 모노 PCM + 샘플레이트만 받는다.

   1) 스펙트럼 분석   STFT(1024, hop 441≈20ms) → 24개 로그 밴드
   2) 온셋 검출       밴드별 스펙트럼 플럭스(양의 변화) 합 → 적응 임계값 피크
   3) BPM 추정        온셋 포락선 자기상관 + 온셋 위상(원형 평균)으로 박자 격자
   4) 채보 생성       난이도별 밀도·동시치기·롱·플릭·크리티컬 배치
                      (음높이 무게중심으로 좌우 이동 + 패턴 엔진)

   자동 생성은 씨앗(seed)이 같으면 언제나 같은 채보를 만든다 — 시험·재현용.
   ============================================================================= */
(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.RHYTHM_ANALYZER = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  var FFT_N = 1024, HOP = 441, BANDS = 24;
  var MIN_F = 45, MAX_F = 10500;

  /* ── 작은 도구 ─────────────────────────────────────────────────────────── */
  function clamp(v, a, b) { return v < a ? a : (v > b ? b : v); }
  function mulberry32(a) {
    return function () {
      a |= 0; a = a + 0x6D2B79F5 | 0;
      var t = Math.imul(a ^ a >>> 15, 1 | a);
      t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
      return ((t ^ t >>> 14) >>> 0) / 4294967296;
    };
  }
  function quantile(arr, q) {
    if (!arr.length) return 0;
    var a = arr.slice().sort(function (x, y) { return x - y; });
    var i = clamp(Math.floor(q * (a.length - 1)), 0, a.length - 1);
    return a[i];
  }
  function median(arr) { return quantile(arr, 0.5); }

  /* ── FFT (radix-2) ─────────────────────────────────────────────────────── */
  function makeFFT(n) {
    var rev = new Uint16Array(n), bits = Math.round(Math.log(n) / Math.LN2);
    for (var i = 0; i < n; i++) {
      var r = 0, x = i;
      for (var b = 0; b < bits; b++) { r = (r << 1) | (x & 1); x >>= 1; }
      rev[i] = r;
    }
    var cosT = new Float32Array(n / 2), sinT = new Float32Array(n / 2);
    for (var k = 0; k < n / 2; k++) {
      cosT[k] = Math.cos(-2 * Math.PI * k / n);
      sinT[k] = Math.sin(-2 * Math.PI * k / n);
    }
    return function (re, im) {
      var i2, j, tmp;
      for (i2 = 0; i2 < n; i2++) {
        j = rev[i2];
        if (j > i2) {
          tmp = re[i2]; re[i2] = re[j]; re[j] = tmp;
          tmp = im[i2]; im[i2] = im[j]; im[j] = tmp;
        }
      }
      for (var size = 2; size <= n; size <<= 1) {
        var half = size >> 1, step = n / size;
        for (var start = 0; start < n; start += size) {
          for (var m = 0, kk = 0; m < half; m++, kk += step) {
            var a = start + m, b2 = a + half;
            var tr = re[b2] * cosT[kk] - im[b2] * sinT[kk];
            var ti = re[b2] * sinT[kk] + im[b2] * cosT[kk];
            re[b2] = re[a] - tr; im[b2] = im[a] - ti;
            re[a] += tr; im[a] += ti;
          }
        }
      }
    };
  }

  /* 로그 밴드 경계(빈) */
  function makeBands(sr, n) {
    var out = [], b;
    for (b = 0; b <= BANDS; b++) {
      var f = MIN_F * Math.pow(MAX_F / MIN_F, b / BANDS);
      out.push(clamp(Math.round(f * n / sr), 1, n / 2 - 1));
    }
    return out;
  }

  /* ── 1~2단계: 스펙트럼 → 온셋 포락선 ──────────────────────────────────── */
  function spectral(pcm, sr, onProgress) {
    var n = FFT_N, hop = HOP;
    var frames = Math.max(1, Math.floor((pcm.length - n) / hop) + 1);
    var win = new Float32Array(n);
    for (var i = 0; i < n; i++) win[i] = 0.5 - 0.5 * Math.cos(2 * Math.PI * i / (n - 1));
    var fft = makeFFT(n);
    var re = new Float32Array(n), im = new Float32Array(n);
    var bands = makeBands(sr, n);
    var prev = new Float32Array(BANDS);
    var env = new Float32Array(frames);
    var hiRatio = new Float32Array(frames);
    var centroid = new Float32Array(frames);
    var hiBin = Math.max(2, Math.round(4000 * n / sr));
    var frame = 0;
    var step = 260;

    function runChunk() {
      var end = Math.min(frames, frame + step);
      for (; frame < end; frame++) {
        var off = frame * hop;
        for (var i2 = 0; i2 < n; i2++) {
          re[i2] = (off + i2 < pcm.length ? pcm[off + i2] : 0) * win[i2];
          im[i2] = 0;
        }
        fft(re, im);
        var fluxSum = 0, tot = 0, hi = 0, cen = 0;
        for (var b = 0; b < BANDS; b++) {
          var sum = 0;
          for (var k = bands[b]; k < bands[b + 1]; k++) {
            sum += Math.sqrt(re[k] * re[k] + im[k] * im[k]);
          }
          var lg = Math.log(1 + sum * 8);
          var d = lg - prev[b];
          if (d > 0) fluxSum += d * (0.6 + 0.4 * (b / BANDS));   /* 고역 플럭스에 살짝 무게 */
          prev[b] = lg;
        }
        for (var k2 = 2; k2 < n / 2; k2++) {
          var m = Math.sqrt(re[k2] * re[k2] + im[k2] * im[k2]);
          tot += m;
          if (k2 >= hiBin) hi += m;
          cen += m * k2;
        }
        env[frame] = fluxSum;
        hiRatio[frame] = tot > 1e-9 ? hi / tot : 0;
        centroid[frame] = tot > 1e-9 ? (cen / tot) * sr / n : 0;
      }
      if (onProgress) onProgress(Math.min(1, frame / frames) * 0.62);
      if (frame < frames) return false;
      return true;
    }
    return { env: env, hiRatio: hiRatio, centroid: centroid, frames: frames, hop: hop, sr: sr, runChunk: runChunk, total: frames };
  }

  /* ── 3단계: BPM·박자 위상 ───────────────────────────────────────────────
     1) 온셋 포락선의 자기상관으로 후보 박자를 여럿 뽑고
     2) 후보마다 BPM 을 촘촘히 훑어 '온셋이 박 위에 가장 잘 모이는' 값을 찾고
     3) 2배·절반 옥타브 후보를 박 세기(반 박이 얼마나 센가)와 선호도로 고른다. */
  function tempoFromEnv(env, hop, sr, onsets) {
    var hopT = hop / sr;
    var m = env.length, i, j;
    var x = new Float32Array(m), mean = 0;
    for (i = 0; i < m; i++) mean += env[i];
    mean /= Math.max(1, m);
    for (i = 0; i < m; i++) x[i] = env[i] - mean;

    var lagMin = Math.max(3, Math.round(0.27 / hopT));
    var lagMax = Math.min(m - 3, Math.round(1.35 / hopT));
    var acf = new Float32Array(lagMax + 2);
    for (var lag = lagMin - 1; lag <= lagMax + 1; lag++) {
      var ac = 0, norm = 0;
      for (i = 0; i + lag < m; i++) { ac += x[i] * x[i + lag]; norm += x[i] * x[i]; }
      acf[lag] = ac / Math.max(1e-9, norm);
    }
    /* 지역 최대 후보 */
    var peaks = [];
    for (lag = lagMin; lag <= lagMax; lag++) {
      if (acf[lag] >= acf[lag - 1] && acf[lag] >= acf[lag + 1] && acf[lag] > 0) {
        peaks.push({ lag: lag, v: acf[lag] });
      }
    }
    peaks.sort(function (a, b) { return b.v - a.v; });
    peaks = peaks.slice(0, 6);

    var cand = [];
    for (i = 0; i < peaks.length; i++) {
      var lf = refineLag(acf, peaks[i].lag);
      var bp = 60 / (lf * hopT);
      if (bp < 45 || bp > 230) continue;
      [1, 2, 0.5, 1.5, 2 / 3].forEach(function (mul) {
        var b = bp * mul;
        if (b >= 55 && b <= 205) cand.push(b);
      });
    }
    if (!cand.length) cand = [120];

    var best = null;
    for (i = 0; i < cand.length; i++) {
      var r = refineTempo(onsets, env, hopT, cand[i]);
      var prior = Math.exp(-0.5 * Math.pow(Math.log2(r.bpm / 124) / 0.60, 2));
      var score = r.fit * (0.42 + 0.58 * prior);
      if (!best || score > best.score) best = { bpm: r.bpm, phase: r.phase, fit: r.fit, score: score };
    }
    /* 반 박이 거의 같은 세기면 실제 박은 2배 — 한 번 더 확인 */
    if (best.bpm * 2 <= 205) {
      var s2 = pulseAt(env, hopT, best.bpm, best.phase);
      if (s2.off > s2.on * 0.82) {
        var r2 = refineTempo(onsets, env, hopT, best.bpm * 2);
        if (r2.fit > best.fit * 1.02) best = { bpm: r2.bpm, phase: r2.phase, fit: r2.fit, score: best.score };
      }
    }
    return { bpm: Math.round(best.bpm * 10) / 10, phase: best.phase, fit: best.fit, beat: 60 / best.bpm };
  }

  function refineLag(acf, lag) {
    var a = acf[lag - 1], b = acf[lag], c = acf[lag + 1];
    var den = a - 2 * b + c;
    if (Math.abs(den) < 1e-9) return lag;
    var d = 0.5 * (a - c) / den;
    if (Math.abs(d) > 1) return lag;
    return lag + d;
  }

  /* 후보 BPM 주변을 촘촘히 훑어 온셋 정렬이 가장 좋은 BPM·위상을 찾는다 */
  function refineTempo(onsets, env, hopT, bpm0) {
    var list = onsets && onsets.length ? onsets : [];
    if (list.length > 420) {
      var step = Math.ceil(list.length / 420), pick = [];
      for (var q = 0; q < list.length; q += step) pick.push(list[q]);
      list = pick;
    }
    var lo = bpm0 * 0.935, hi = bpm0 * 1.065;
    var best = { bpm: bpm0, phase: 0, fit: -1 };
    if (!list.length) {
      var ph0 = phaseOf(env, hopT, bpm0);
      return { bpm: bpm0, phase: ph0.phase, fit: ph0.fit };
    }
    var steps = Math.max(40, Math.min(240, Math.round((hi - lo) / 0.08)));
    for (var k = 0; k <= steps; k++) {
      var bp = lo + (hi - lo) * k / steps;
      var r = fitOf(list, bp);
      if (r.fit > best.fit) best = { bpm: bp, phase: r.phase, fit: r.fit };
    }
    /* 찾은 값 주변을 한 번 더 (0.01 BPM) */
    var b1 = best.bpm, span = (hi - lo) / steps;
    for (var k2 = -6; k2 <= 6; k2++) {
      var bp2 = b1 + span * k2 / 6;
      if (bp2 < 45 || bp2 > 230) continue;
      var r2 = fitOf(list, bp2);
      if (r2.fit > best.fit) best = { bpm: bp2, phase: r2.phase, fit: r2.fit };
    }
    return best;
  }

  /* 온셋들이 박 위(또는 반 박)에 얼마나 모이는지 — 0~1 */
  function fitOf(onsets, bpm) {
    var beat = 60 / bpm;
    var ph = phaseFromOnsets(onsets, bpm);
    var s = 0, wsum = 0;
    for (var i = 0; i < onsets.length; i++) {
      var o = onsets[i], w = Math.max(0.25, o.s || 1);
      var d = ((o.t - ph.phase) % beat + beat) % beat;
      if (d > beat / 2) d -= beat;
      var g = Math.exp(-0.5 * Math.pow(d / 0.045, 2));
      s += w * g; wsum += w;
    }
    return { fit: wsum > 0 ? s / wsum : 0, phase: ph.phase };
  }

  /* 온셋 시각들로 박 위상 맞추기 — 소리가 난 곳에 박을 맞춘다 */
  function phaseFromOnsets(onsets, bpm) {
    var beat = 60 / bpm, sx = 0, sy = 0, tot = 0;
    for (var i = 0; i < onsets.length; i++) {
      var o = onsets[i];
      var w = Math.max(0.2, o.s || 1);
      var a = 2 * Math.PI * ((o.t % beat) / beat);
      sx += w * Math.cos(a); sy += w * Math.sin(a); tot += w;
    }
    if (tot < 1e-9) return { phase: 0, fit: 0 };
    var ph = Math.atan2(sy, sx) / (2 * Math.PI) * beat;
    ph = ((ph % beat) + beat) % beat;
    return { phase: ph, fit: Math.sqrt(sx * sx + sy * sy) / tot };
  }

  /* 박 위(on)·반 박(off)·짝수/홀수 박의 세기 — 옥타브 오류 판단용 */
  function pulseAt(env, hopT, bpm, phase) {
    var beat = 60 / bpm;
    var on = 0, off = 0, even = 0, odd = 0, nOn = 0, nOff = 0, nE = 0, nO = 0;
    var dur = env.length * hopT;
    for (var k = 0; k < 4000; k++) {
      var t = phase + k * beat;
      if (t > dur) break;
      var v = envAt(env, hopT, t);
      on += v; nOn++;
      if (k % 2 === 0) { even += v; nE++; } else { odd += v; nO++; }
      var v2 = envAt(env, hopT, t + beat / 2);
      off += v2; nOff++;
    }
    return { on: on / Math.max(1, nOn), off: off / Math.max(1, nOff), even: even / Math.max(1, nE), odd: odd / Math.max(1, nO) };
  }

  function envAt(env, hopT, t) {
    var i = Math.round(t / hopT);
    var best = 0;
    for (var d = -1; d <= 1; d++) {
      var j = i + d;
      if (j >= 0 && j < env.length && env[j] > best) best = env[j];
    }
    return best;
  }

  /* 온셋 무게를 박 위상에 맞춰 원형 평균 — 가장 잘 맞는 시작 위상(초) */
  function phaseOf(env, hopT, bpm) {
    var beat = 60 / bpm;
    var sx = 0, sy = 0, total = 0;
    var n = env.length;
    for (var i = 0; i < n; i++) {
      var v = env[i];
      if (v <= 0) continue;
      var t = i * hopT;
      var a = 2 * Math.PI * (t / beat);
      sx += v * Math.cos(a); sy += v * Math.sin(a); total += v;
    }
    if (total < 1e-9) return { phase: 0, fit: 0 };
    var ang = Math.atan2(sy, sx);
    var phase = (ang / (2 * Math.PI)) * beat;
    if (phase < 0) phase += beat;
    var fit = Math.sqrt(sx * sx + sy * sy) / total;
    return { phase: phase, fit: fit };
  }

  /* ── 온셋 피크 ─────────────────────────────────────────────────────────── */
  function pickOnsets(sp, onProgress) {
    var env = sp.env, hopT = sp.hop / sp.sr, n = env.length;
    /* 지역 평균으로 적응 임계값 */
    var w = Math.max(2, Math.round(0.14 / hopT));
    var out = [];
    var acc = 0;
    var pre = new Float32Array(n + 1);
    for (var i = 0; i < n; i++) pre[i + 1] = pre[i] + env[i];
    var globalMean = pre[n] / Math.max(1, n);
    for (i = 1; i < n - 1; i++) {
      var lo = Math.max(0, i - w), hi = Math.min(n, i + w);
      var lm = (pre[hi] - pre[lo]) / Math.max(1, hi - lo);
      var thr = lm * 1.45 + globalMean * 0.10;
      var v = env[i];
      if (v < thr) continue;
      if (v < env[i - 1] || v < env[i + 1]) continue;
      var strength = v / Math.max(1e-6, lm + globalMean);
      if (strength < 0.9) continue;
      /* 피크 주변 포물선 보간 — 20ms 프레임보다 촘촘한 시각 */
      var a0 = env[i - 1], b0 = env[i], c0 = env[i + 1];
      var den = a0 - 2 * b0 + c0;
      var frac = Math.abs(den) > 1e-9 ? 0.5 * (a0 - c0) / den : 0;
      frac = frac < -0.5 ? -0.5 : (frac > 0.5 ? 0.5 : frac);
      var t = (i + frac) * hopT;
      if (out.length && t - out[out.length - 1].t < 0.07) {
        if (strength > out[out.length - 1].s) { out[out.length - 1] = { t: t, s: strength, hi: sp.hiRatio[i], cen: sp.centroid[i], i: i }; }
        continue;
      }
      out.push({ t: t, s: strength, hi: sp.hiRatio[i], cen: sp.centroid[i], i: i });
    }
    if (onProgress) onProgress(0.7);
    return out;
  }

  /* ── 전체 분석 ─────────────────────────────────────────────────────────── */
  function analyze(pcm, sr, opt) {
    opt = opt || {};
    var sp = spectral(pcm, sr, null);
    while (!sp.runChunk()) { /* 동기 실행 */ }
    var env = sp.env;
    /* 포락선 정규화 — 곡 전체 크기에 상관없이 같은 기준 */
    var mean = 0, i;
    for (i = 0; i < env.length; i++) mean += env[i];
    mean /= Math.max(1, env.length);
    var sd = 0;
    for (i = 0; i < env.length; i++) sd += (env[i] - mean) * (env[i] - mean);
    sd = Math.sqrt(sd / Math.max(1, env.length));
    var norm = new Float32Array(env.length);
    for (i = 0; i < env.length; i++) norm[i] = (env[i] - mean) / Math.max(1e-9, sd);
    sp.env = norm;

    var onsets = pickOnsets(sp, null);
    var tempo = tempoFromEnv(norm, sp.hop, sr, onsets);
    var duration = pcm.length / sr;
    return {
      duration: duration,
      bpm: tempo.bpm,
      phase: tempo.phase,
      beat: tempo.beat,
      fit: tempo.fit,
      env: norm,
      hopTime: sp.hop / sr,
      onsets: onsets,
      sampleRate: sr
    };
  }

  function analyzeAsync(pcm, sr, opt) {
    opt = opt || {};
    return new Promise(function (resolve, reject) {
      try {
        var sp = spectral(pcm, sr, opt.onProgress);
        var chunks = 0;
        function step() {
          var done = sp.runChunk();
          chunks++;
          if (!done) { setTimeout(step, 0); return; }
          var env = sp.env, mean = 0, i;
          for (i = 0; i < env.length; i++) mean += env[i];
          mean /= Math.max(1, env.length);
          var sd = 0;
          for (i = 0; i < env.length; i++) sd += (env[i] - mean) * (env[i] - mean);
          sd = Math.sqrt(sd / Math.max(1, env.length));
          var norm = new Float32Array(env.length);
          for (i = 0; i < env.length; i++) norm[i] = (env[i] - mean) / Math.max(1e-9, sd);
          sp.env = norm;
          if (opt.onProgress) opt.onProgress(0.72);
          var onsets = pickOnsets(sp, opt.onProgress);
          var tempo = tempoFromEnv(norm, sp.hop, sr, onsets);
          if (opt.onProgress) opt.onProgress(1);
          resolve({
            duration: pcm.length / sr,
            bpm: tempo.bpm, phase: tempo.phase, beat: tempo.beat, fit: tempo.fit,
            env: norm, hopTime: sp.hop / sr, onsets: onsets, sampleRate: sr
          });
        }
        setTimeout(step, 0);
      } catch (e) { reject(e); }
    });
  }

  /* ── 4단계: 채보 생성 ─────────────────────────────────────────────────── */
  var DIFF = {
    EASY: { nps: 1.25, minGap: 0.30, chord: 0.00, long: 0.09, flick: 0.00, crit: 0.015, maxJump: 4, q: 0.55, blur: 0.30 },
    NORMAL: { nps: 2.15, minGap: 0.185, chord: 0.05, long: 0.12, flick: 0.035, crit: 0.03, maxJump: 5, q: 0.44, blur: 0.20 },
    HARD: { nps: 3.55, minGap: 0.115, chord: 0.10, long: 0.14, flick: 0.075, crit: 0.04, maxJump: 6, q: 0.33, blur: 0.14 },
    EXPERT: { nps: 5.30, minGap: 0.080, chord: 0.17, long: 0.16, flick: 0.105, crit: 0.05, maxJump: 7, q: 0.24, blur: 0.10 }
  };
  var DIFF_ORDER = ['EASY', 'NORMAL', 'HARD', 'EXPERT'];
  var PATTERNS = ['step', 'stairs', 'zigzag', 'trill', 'jump', 'sweep', 'mirror'];

  function generate(A, difficulty, opt) {
    opt = opt || {};
    var diff = String(difficulty || 'NORMAL').toUpperCase();
    var cfg = DIFF[diff] || DIFF.NORMAL;
    var density = clamp(opt.density == null ? 1 : opt.density, 0.4, 1.8);
    var rnd = mulberry32((opt.seed == null ? 7403 : opt.seed) + diff.length * 977 + diff.charCodeAt(0) * 31);
    var beat = 60 / (A.bpm || 120);
    var phase = ((A.phase || 0) % beat + beat) % beat;
    var dur = A.duration || 0;
    var onsets = (A.onsets || []).slice();
    if (!onsets.length) return emptyChart(A, diff);

    var strengths = onsets.map(function (o) { return o.s; });
    var thr = quantile(strengths, cfg.q);
    var maxS = quantile(strengths, 0.97) || 1;
    var cands = onsets.filter(function (o) { return o.s >= thr && o.t > 1.6 && o.t < dur - 1.2; });

    /* ── 1) 시간 선택: 난이도별 최소 간격 + 전체 밀도 예산 ── */
    var picked = [];
    var lastT = -9;
    var gapScale = 1 / density;
    for (var i = 0; i < cands.length; i++) {
      var o = cands[i];
      var minGap = cfg.minGap * gapScale;
      /* 박에서 너무 벗어난 약한 온셋은 EASY·NORMAL 에서는 건너뛴다 */
      var pos = (o.t - phase) / beat;
      var offBeat = Math.abs(pos - Math.round(pos));
      if (cfg.blur > 0 && offBeat > cfg.blur && o.s < thr * 1.5) continue;
      if (o.t - lastT < minGap) {
        /* 바로 앞 후보와 너무 가까우면 센 쪽을 남긴다 */
        if (picked.length && o.s > picked[picked.length - 1].s * 1.35) {
          picked[picked.length - 1] = o;
          lastT = o.t;
        }
        continue;
      }
      var allowed = Math.floor((o.t - 1.6) * cfg.nps * density) + 1;
      if (picked.length >= allowed + 2) continue;
      picked.push(o);
      lastT = o.t;
    }

    /* ── 2) 레인·종류 배치 ── */
    var notes = [];
    /* 레인별 점유 — 이미 놓은 노트가 차지한 [시각 시작, 시각 끝] 목록.
       롱 노트는 곡선으로 지나가는 레인까지 모두 차지한다. */
    var occ = occMake(2.2);
    var posC = 5.5, dir = 1, pattern = 'step', phraseNo = -1, notesInPhrase = 0;
    var trillBase = 3;
    var lastCenter = 5.5;
    var cenMin = quantile(A.onsets.map(function (x) { return x.cen || 800; }), 0.15) || 200;
    var cenMax = quantile(A.onsets.map(function (x) { return x.cen || 800; }), 0.9) || 3000;
    var hiMed = median(A.onsets.map(function (x) { return x.hi || 0; }));

    for (i = 0; i < picked.length; i++) {
      var on = picked[i];
      var t = on.t;
      var beatPos = (t - phase) / beat;
      var phrase = Math.floor(beatPos / 8);
      if (phrase !== phraseNo) {
        phraseNo = phrase;
        notesInPhrase = 0;
        pattern = PATTERNS[Math.floor(rnd() * PATTERNS.length)];
        dir = rnd() < 0.5 ? -1 : 1;
        trillBase = 1 + Math.floor(rnd() * 7);
      }
      notesInPhrase++;

      /* 이 노트의 폭 */
      var accent = on.s / Math.max(1e-6, maxS);
      var w = accent > 0.86 ? 3 : 2;
      var barStart = Math.abs(beatPos - Math.round(beatPos / 4) * 4) < 0.09;
      var isCrit = rnd() < cfg.crit || (barStart && accent > 0.62 && rnd() < 0.45);
      if (isCrit) { w = accent > 0.9 ? 4 : 3; }

      /* 목표 위치: 소리 높이(무게중심) → 왼쪽(낮음)·오른쪽(높음) */
      var cn = clamp(((on.cen || 800) - cenMin) / Math.max(1, cenMax - cenMin), 0, 1);
      var pitchPos = w / 2 + cn * (12 - w);

      /* 패턴 이동 */
      var next = posC;
      var stepAmt = 1.9 + accent * 1.4;
      if (pattern === 'step' || pattern === 'stairs') {
        next = posC + dir * stepAmt;
        if (pattern === 'stairs' && notesInPhrase % 4 === 0) dir *= -1;
      } else if (pattern === 'zigzag') {
        next = posC + dir * (2.4 + rnd() * 1.2);
        dir *= -1;
      } else if (pattern === 'trill') {
        next = (notesInPhrase % 2 ? trillBase + 3 : trillBase) + w / 2;
      } else if (pattern === 'jump') {
        next = posC + dir * (3.2 + rnd() * 2.6);
        if (rnd() < 0.4) dir *= -1;
      } else if (pattern === 'sweep') {
        next = posC + dir * 2.6;
      } else if (pattern === 'mirror') {
        next = 12 - posC;
      }
      var target = next * 0.55 + pitchPos * 0.45;
      /* 너무 멀리 뛰지 않게 */
      var jump = target - lastCenter;
      var lim = cfg.maxJump;
      if (Math.abs(jump) > lim) target = lastCenter + (jump > 0 ? lim : -lim);
      target = clamp(target, w / 2, 12 - w / 2);

      var lane0 = clamp(Math.round(target - w / 2), 0, 12 - w);

      /* 다음 노트 시각 — 롱 노트 길이의 상한으로 쓴다 */
      var nextT = (i + 1 < picked.length) ? picked[i + 1].t : t + 2;

      /* 노트 종류 */
      var type = 'tap';
      if (isCrit) type = 'critical';
      else if (rnd() < cfg.long && nextT - t > 0.34 && t > 3.5) type = 'long';
      else if (rnd() < cfg.flick && (on.hi || 0) >= hiMed * 0.92 && nextT - t > 0.22) type = 'flick';

      var hold = 0, curves = [0];
      if (type === 'long') {
        hold = Math.min(0.55 + rnd() * 0.95, Math.max(0.42, nextT - t + 0.25));
        if (hold < 0.36) type = 'tap';
        else {
          var curve0 = 0;
          if (rnd() < 0.45) curve0 = (rnd() < 0.5 ? -1 : 1) * Math.round(0.5 + rnd() * 1.4);
          curves = curve0 ? [curve0, 0] : [0];
        }
      }
      if (type === 'flick') var flickDir = (dir >= 0 || rnd() < 0.3) ? 'right' : 'left';

      /* 자리 찾기 — 목표 레인에서 가까운 순서로, 롱 노트는 곡선 경로까지 비었는지 */
      var pick = null;
      for (var ci = 0; ci < curves.length && !pick; ci++) {
        var cv = curves[ci];
        for (var k = 0; k < 12; k++) {
          var d = k === 0 ? 0 : (k % 2 ? Math.ceil(k / 2) : -k / 2);
          var lane = lane0 + d;
          if (lane < 0 || lane + w > 12) continue;
          var endLane = lane;
          if (type === 'long') {
            endLane = clamp(lane + cv, 0, 12 - w);
            if (endLane - lane !== cv) continue;
          }
          if (occFree(occ, lane, w, type === 'long' ? endLane : null, t, type === 'long' ? t + hold : t)) {
            pick = { lane: lane, endLane: endLane, curve: cv };
            break;
          }
        }
      }
      if (!pick) continue;               /* 12레인 어디에도 자리가 없다 → 이 노트는 넣지 않는다 */

      var note = { t: round3(t), lane: pick.lane, w: w, type: type };
      if (type === 'long') {
        note.to = round3(t + hold);
        note.curve = pick.curve;
        note.endLane = pick.endLane;
      } else if (type === 'flick') {
        note.dir = flickDir;
      }
      posC = pick.lane + w / 2;
      lastCenter = posC;
      occAdd(occ, pick.lane, w, type === 'long' ? pick.endLane : null, t, type === 'long' ? t + hold : t);
      notes.push(note);

      /* 동시치기 — 같은 시각에 레인을 한 칸 띄운 폭 다른 노트 하나 더 */
      if (note.type !== 'long' && rnd() < cfg.chord && t - lastT > 0.24) {
        var w2 = 2;
        var right = note.lane + note.w + 1, left = note.lane - 1 - w2;
        var cand2 = note.lane < 6 ? [right, right + 1, left, left - 1] : [left, left - 1, right, right + 1];
        for (var q = 0; q < cand2.length; q++) {
          var lane2 = cand2[q];
          if (lane2 < 0 || lane2 + w2 > 12) continue;
          if (!occFree(occ, lane2, w2, null, t, t)) continue;
          notes.push({ t: note.t, lane: lane2, w: w2, type: 'tap' });
          occAdd(occ, lane2, w2, null, t, t);
          break;
        }
      }
      lastT = t;
    }

    /* 같은 시각·같은 레인·같은 폭 정리 */
    notes.sort(function (a, b) { return a.t - b.t || a.lane - b.lane || a.w - b.w; });
    var clean = [];
    var seen = {};
    for (i = 0; i < notes.length; i++) {
      var key = Math.round(notes[i].t * 200) + ':' + notes[i].lane + ':' + notes[i].w;
      if (seen[key]) continue;
      seen[key] = 1;
      clean.push(notes[i]);
    }
    /* 마지막 안전망 — 엔진이 있으면 겹침을 한 번 더 정리해 0건으로 만든다 */
    var ENG = (typeof RHYTHM_ENGINE !== 'undefined') ? RHYTHM_ENGINE : null;
    if (ENG && ENG.sanitizeNotes) clean = Array.prototype.slice.call(ENG.sanitizeNotes(clean));

    return {
      bpm: A.bpm,
      offset: 0,
      duration: round3(dur),
      difficulty: diff,
      notes: clean,
      gen: { version: 2, seed: opt.seed == null ? 7403 : opt.seed, density: density, onsets: onsets.length }
    };
  }

  /* ── 겹침 방지 도구 ─────────────────────────────────────────────────────
     노트 하나는 레인 폭 [lane, lane+w) 를 쓴다. 롱 노트는 [t, to] 동안 끝 레인까지
     곡선으로 지나가므로 [min(lane,endLane), max(lane,endLane)+w) 를 모두 차지한다.
     두 노트의 시간 창이 0.12초 안으로 붙으면서 레인 폭이 겹치면 한 막대처럼 붙어
     보이므로, 채보를 만들 때부터 빈 레인으로 피해 놓는다. */
  var OV_MARGIN = 0.12, OV_NEAR = 0.05, OV_GAP = 1;

  function occMake(maxLen) {
    var a = [];
    for (var i = 0; i < 12; i++) a.push([]);
    a.maxLen = maxLen || 2;
    return a;
  }
  function laneBox(lane, w, endLane) {
    var lo = lane, hi = lane + w;
    if (endLane != null) { lo = Math.min(lo, endLane); hi = Math.max(hi, endLane + w); }
    return [lo, hi];
  }
  function occAdd(occ, lane, w, endLane, t0, t1) {
    var box = laneBox(lane, w, endLane);
    var e = { a: t0, b: t1, lo: box[0], hi: box[1] };
    for (var L = box[0]; L < box[1]; L++) occ[L].push(e);
  }
  function occFree(occ, lane, w, endLane, t0, t1) {
    var box = laneBox(lane, w, endLane);
    var lo = box[0], hi = box[1];
    /* 한 칸 띄우기 규칙 — 양옆 gap 칸까지 훑어야 이웃 노트를 본다 */
    var L0 = Math.max(0, lo - OV_GAP), L1 = Math.min(12, hi + OV_GAP);
    for (var L = L0; L < L1; L++) {
      var list = occ[L];
      for (var k = list.length - 1; k >= 0; k--) {
        var e = list[k];
        if (e.a > t1 + OV_MARGIN) continue;
        if (e.b < t0 - OV_MARGIN - occ.maxLen) break;
        if (!(e.a < t1 + OV_MARGIN && e.b > t0 - OV_MARGIN)) continue;
        var g = (t0 <= e.b + OV_NEAR && e.a <= t1 + OV_NEAR) ? OV_GAP : 0;
        if (!(hi + g <= e.lo || e.hi + g <= lo)) return false;
      }
    }
    return true;
  }

  function round3(v) { return Math.round(v * 1000) / 1000; }

  function emptyChart(A, diff) {
    return { bpm: A.bpm, offset: 0, duration: round3(A.duration || 0), difficulty: diff, notes: [] };
  }

  function generateAll(A, opt) {
    opt = opt || {};
    var out = {};
    for (var i = 0; i < DIFF_ORDER.length; i++) {
      out[DIFF_ORDER[i]] = generate(A, DIFF_ORDER[i], { seed: opt.seed, density: opt.density });
    }
    return out;
  }

  return {
    version: 2,
    FFT_N: FFT_N, HOP: HOP, BANDS: BANDS,
    DIFF: DIFF, DIFF_ORDER: DIFF_ORDER,
    analyze: analyze,
    analyzeAsync: analyzeAsync,
    generate: generate,
    generateAll: generateAll,
    makeFFT: makeFFT,
    quantile: quantile,
    _internal: { spectral: spectral, pickOnsets: pickOnsets, tempoFromEnv: tempoFromEnv }
  };
});
