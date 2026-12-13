/* =============================================================================
   한판 리듬 — 음악 분석·채보 자동 생성  analyzer.js
   -----------------------------------------------------------------------------
   브라우저(Web Audio 로 푼 PCM)와 시험 화면에서 똑같이 도는 순수 계산 코드.
   DOM·오디오 장치를 모른다. float32 PCM + 샘플레이트를 받는다.

   v4 — 스테레오 음원은 analyze(pcm, sr, { left, right }) 로 L·R 을 넘긴다
        (pcm 만 주면 모노로 본다).

   1) 스펙트럼 분석   STFT(1024, hop 441≈20ms)
                      · 보컬 대역(250~3,200Hz, 포먼트 중심 350~2,400Hz)에 높은 가중치,
                        저역 드럼(20~150Hz)은 낮은 가중치를 준 가중 플럭스
                      · 보컬 지속 에너지 포락선(250~3,200Hz 크기 합) — 롱 노트 판단
   2) 온셋 검출       가중 플럭스 → 적응 임계값 피크. 피크마다 보컬 무게(vac)와
                      지속 길이(sus)를 함께 잰다.
   3) BPM 추정        리듬(전체 대역) 온셋 포락선 자기상관 + 위상(원형 평균)
   4) 채보 생성       보컬 음절 시작에 노트, 보컬 피크 세기 → 일반/크리티컬,
                      지속 에너지 → 롱 노트, 프레이즈 끝 상승음 → 플릭.
                      난이도 8단계(1 EASY ~ 8 OVERDRIVE).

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
  /* ── v4 보컬 추출 설정 ───────────────────────────────────────────────────
     SIDE_KILL — 스테레오 중앙(Mid)에서 좌우(Side) 성분을 얼마나 빼는가.
       |M| - 0.65|S| 를 '중앙 정위' 스펙트럼으로 쓴다. 보컬은 정중앙, 기타·신스·
       코러스 리버브는 좌우로 퍼져 있어 이 값이 클수록 반주가 크게 줄어든다.
     ONSET_LEAD — 에너지 어택 시작에서 노트 시각을 미세 보정하는 값(초).
       합성 시험(중앙 보컬 + 좌우 반주)에서 실제 어택 시작과의 평균 오차를
       0ms 로 맞춘 값이다(창 중심 보정 +23ms 를 더한 뒤 +15ms).
     WIN_CENTER — STFT 프레임의 실제 시각 = 창 시작 + 512샘플(창 중심). */
  var SIDE_KILL = 0.65;
  var ONSET_LEAD = 0.015;
  var ATTACK_BACK = 0.10;      /* 어택 시작을 거슬러 찾는 최대 거리(초) */
  var ATTACK_CROSS = 0.22;     /* 어택 시작으로 볼 상승폭 비율(주변 바닥~피크) */

  /* ── 보컬 중심 대역 ─────────────────────────────────────────────────────
     가수의 음절·포먼트가 사는 250~3,200Hz(특히 350~2,400Hz)에 무게를 싣고,
     킥·베이스가 사는 20~150Hz 는 0.22 로 눌러 드럼에 채보가 끌려가지 않게 한다.
     (band.w = 플럭스 가중치, kind = vocal/low/high 구분) */
  var FBANDS = [
    { lo: 20, hi: 150, w: 0.22, kind: 'low' },
    { lo: 150, hi: 250, w: 0.50, kind: 'low' },
    { lo: 250, hi: 350, w: 1.30, kind: 'vocal' },
    { lo: 350, hi: 700, w: 1.95, kind: 'vocal' },
    { lo: 700, hi: 1300, w: 2.10, kind: 'vocal' },
    { lo: 1300, hi: 2400, w: 1.95, kind: 'vocal' },
    { lo: 2400, hi: 3200, w: 1.55, kind: 'vocal' },
    { lo: 3200, hi: 5000, w: 0.85, kind: 'high' },
    { lo: 5000, hi: 8000, w: 0.55, kind: 'high' },
    { lo: 8000, hi: 11000, w: 0.40, kind: 'high' }
  ];
  var VOC_LO = 250, VOC_HI = 3200, FRM_LO = 350, FRM_HI = 2400;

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

  /* 로그 밴드 경계(빈) — BPM·음높이 무게중심용(24밴드) */
  function makeBands(sr, n) {
    var out = [], b;
    for (b = 0; b <= BANDS; b++) {
      var f = MIN_F * Math.pow(MAX_F / MIN_F, b / BANDS);
      out.push(clamp(Math.round(f * n / sr), 1, n / 2 - 1));
    }
    return out;
  }
  /* 보컬 대역 경계(빈) */
  function makeFBands(sr, n) {
    var out = [], b;
    for (b = 0; b < FBANDS.length; b++) {
      var lo = clamp(Math.round(FBANDS[b].lo * n / sr), 1, n / 2 - 2);
      var hi = clamp(Math.round(FBANDS[b].hi * n / sr), lo + 1, n / 2 - 1);
      out.push({ lo: lo, hi: hi, w: FBANDS[b].w, kind: FBANDS[b].kind });
    }
    return out;
  }

  /* ── 1~2단계: 스펙트럼 → 보컬 중심 온셋 포락선 (v4: 스테레오 Mid/Side) ────
     right 가 주어지면(스테레오 음원) 프레임마다 L·R 두 번 FFT 하고
        M = (L+R)/2,  S = (L-R)/2
        중앙 성분 = max(0, |M| - SIDE_KILL × |S|)
     를 보컬 신호로 쓴다. 정중앙에 선 가수 목소리는 그대로 남고, 좌우로 퍼진
     기타·신스·리버브·코러스는 |S| 가 커서 지워진다. 모노 음원이면 전체를 쓴다. */
  function spectral(pcm, sr, onProgress, right) {
    var n = FFT_N, hop = HOP;
    var hasSide = !!(right && right.length === pcm.length);
    var frames = Math.max(1, Math.floor((pcm.length - n) / hop) + 1);
    var win = new Float32Array(n);
    for (var i = 0; i < n; i++) win[i] = 0.5 - 0.5 * Math.cos(2 * Math.PI * i / (n - 1));
    var fft = makeFFT(n);
    var re = new Float32Array(n), im = new Float32Array(n);
    var re2 = new Float32Array(n), im2 = new Float32Array(n);
    var mag = new Float32Array(n / 2);          /* 중앙(보컬) 크기 */
    var midMag = new Float32Array(n / 2);       /* Mid(모노 합) 크기 — 박자·비중 */
    var sideMag = new Float32Array(n / 2);      /* Side 크기 — 스테레오 폭 */
    var bands = makeBands(sr, n);
    var fb = makeFBands(sr, n);
    var prev = new Float32Array(fb.length);
    var env = new Float32Array(frames);          /* 중앙 보컬 가중 플럭스 */
    var rhythm = new Float32Array(frames);       /* 전체(Mid) 플럭스(박자 추정용) */
    var vocFlux = new Float32Array(frames);      /* 보컬 대역 중앙 플럭스만 */
    var lowFlux = new Float32Array(frames);      /* 저역(드럼) 플럭스만 */
    var vocEnergy = new Float32Array(frames);    /* 250~3,200Hz 중앙 지속 에너지(로그) */
    var vocShare = new Float32Array(frames);     /* 보컬 대역이 Mid 전체에서 차지하는 비율 */
    var cenShare = new Float32Array(frames);     /* 보컬 대역이 중앙 성분인 비율(1=완전 중앙) */
    var sideShare = new Float32Array(frames);    /* 보컬 대역 Side/Mid — 좌우로 퍼진 정도 */
    var totEnergy = new Float32Array(frames);
    var hiRatio = new Float32Array(frames);
    var centroid = new Float32Array(frames);
    var hiBin = Math.max(2, Math.round(4000 * n / sr));
    var vlo = Math.max(2, Math.round(VOC_LO * n / sr));
    var vhi = Math.min(n / 2 - 1, Math.round(VOC_HI * n / sr));
    var frame = 0;
    var step = 220;

    function runChunk() {
      var end = Math.min(frames, frame + step);
      for (; frame < end; frame++) {
        var off = frame * hop;
        for (var i2 = 0; i2 < n; i2++) {
          var s = (off + i2 < pcm.length ? pcm[off + i2] : 0) * win[i2];
          re[i2] = s; im[i2] = 0;
        }
        fft(re, im);
        if (hasSide) {
          for (var i3 = 0; i3 < n; i3++) {
            re2[i3] = (off + i3 < right.length ? right[off + i3] : 0) * win[i3];
            im2[i3] = 0;
          }
          fft(re2, im2);
        }
        var tot = 0, hi = 0, cen = 0, k2;
        for (k2 = 2; k2 < n / 2; k2++) {
          var mCen, mMid, mSide;
          if (hasSide) {
            var mr = (re[k2] + re2[k2]) * 0.5, mi = (im[k2] + im2[k2]) * 0.5;
            var nrr = (re[k2] - re2[k2]) * 0.5, nii = (im[k2] - im2[k2]) * 0.5;
            mMid = Math.sqrt(mr * mr + mi * mi);
            mSide = Math.sqrt(nrr * nrr + nii * nii);
            mCen = Math.max(0, mMid - SIDE_KILL * mSide);
          } else {
            mMid = Math.sqrt(re[k2] * re[k2] + im[k2] * im[k2]);
            mSide = 0;
            mCen = mMid;
          }
          mag[k2] = mCen; midMag[k2] = mMid; sideMag[k2] = mSide;
          tot += mMid;
          if (k2 >= hiBin) hi += mMid;
          cen += mMid * k2;
        }
        var fluxW = 0, fluxAll = 0, fv = 0, fl = 0;
        for (var b = 0; b < fb.length; b++) {
          var sum = 0;
          for (var k = fb[b].lo; k < fb[b].hi; k++) sum += mag[k];
          var lg = Math.log(1 + sum * 8);
          var d = lg - prev[b];
          if (d > 0) {
            fluxW += d * fb[b].w; fluxAll += d;
            if (fb[b].kind === 'vocal') fv += d; else if (fb[b].kind === 'low') fl += d;
          }
          prev[b] = lg;
        }
        var vsum = 0, mvsum = 0, ssum = 0;
        for (k2 = vlo; k2 < vhi; k2++) { vsum += mag[k2]; mvsum += midMag[k2]; ssum += sideMag[k2]; }
        env[frame] = fv + 0.20 * fluxW;   /* 보컬 대역 플럭스가 중심, 나머지는 살짝만 */
        rhythm[frame] = fluxAll;
        vocFlux[frame] = fv;
        lowFlux[frame] = fl;
        vocEnergy[frame] = Math.log(1 + vsum * 6);
        vocShare[frame] = tot > 1e-9 ? clamp(mvsum / tot, 0, 1) : 0;
        cenShare[frame] = mvsum > 1e-9 ? clamp(vsum / mvsum, 0, 1) : 0;
        sideShare[frame] = mvsum > 1e-9 ? clamp(ssum / mvsum, 0, 1) : 0;
        totEnergy[frame] = tot;
        hiRatio[frame] = tot > 1e-9 ? hi / tot : 0;
        centroid[frame] = tot > 1e-9 ? (cen / tot) * sr / n : 0;
      }
      if (onProgress) onProgress(Math.min(1, frame / frames) * 0.62);
      if (frame < frames) return false;
      return true;
    }
    return {
      env: env, rhythm: rhythm, vocFlux: vocFlux, lowFlux: lowFlux,
      vocEnergy: vocEnergy, vocShare: vocShare, cenShare: cenShare, sideShare: sideShare,
      totEnergy: totEnergy, hiRatio: hiRatio, centroid: centroid,
      frames: frames, hop: hop, sr: sr, stereo: hasSide,
      runChunk: runChunk, total: frames
    };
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

  /* ── 온셋 피크 · 어택 시작 ───────────────────────────────────────────────
     v4 — 피크 시각이 아니라 '에너지가 솟아오르기 시작한 어택 시작점'을 찾는다.
       1) 피크 프레임 i 에서 뒤로 거슬러 올라가며 상승이 시작된 프레임 j 를 찾고
       2) 주변 바닥(base)에서 피크까지 상승폭의 ATTACK_CROSS(22%) 지점을
          프레임 사이 선형 보간으로 잡는다 — 가수가 입을 떼는 순간에 가장 가깝다.
       3) STFT 프레임의 실제 시각은 창 중심(+512샘플)이므로 그만큼 더하고,
          ONSET_LEAD 만큼 앞당겨 노트가 목의 울림보다 살짝 먼저 떨어지게 한다. */
  function pickOnsets(sp, onProgress) {
    var env = sp.env, hopT = sp.hop / sp.sr, n = env.length;
    var vocE = sp.vocEnergy || env;
    var en = sp.vocEnergy || env;                    /* 보컬 에너지 포락선(로그) — 어택 시작 탐색용 */
    var cenT = (FFT_N / 2) / sp.sr;                 /* 창 중심 보정(초) */
    /* 지역 평균으로 적응 임계값 */
    var w = Math.max(2, Math.round(0.14 / hopT));
    var out = [];
    var acc = 0;
    var pre = new Float32Array(n + 1);
    for (var i = 0; i < n; i++) pre[i + 1] = pre[i] + env[i];
    var globalMean = pre[n] / Math.max(1, n);
    var vw = Math.max(3, Math.round(0.30 / hopT));      /* 보컬 무게를 재는 창(±0.3초) */
    var backMax = Math.max(2, Math.round(ATTACK_BACK / hopT));
    for (i = 1; i < n - 1; i++) {
      var lo = Math.max(0, i - w), hi = Math.min(n, i + w);
      var lm = (pre[hi] - pre[lo]) / Math.max(1, hi - lo);
      var thr = lm * 1.45 + globalMean * 0.10;
      var v = env[i];
      if (v < thr) continue;
      if (v < env[i - 1] || v < env[i + 1]) continue;
      var strength = v / Math.max(1e-6, lm + globalMean);
      if (strength < 0.9) continue;
      /* 보컬 무게 — 이 순간의 보컬 대역 에너지가 주변 최고치의 얼마인가(0~1) */
      var vmax = 1e-6;
      for (var d = -vw; d <= vw; d++) {
        var jj = i + d;
        if (jj >= 0 && jj < n && vocE[jj] > vmax) vmax = vocE[jj];
      }
      var vac = clamp(vocE[i] / vmax, 0, 1);
      /* 피크 주변 포물선 보간 — 20ms 프레임보다 촘촘한 시각 */
      var a0 = env[i - 1], b0 = env[i], c0 = env[i + 1];
      var den = a0 - 2 * b0 + c0;
      var frac = Math.abs(den) > 1e-9 ? 0.5 * (a0 - c0) / den : 0;
      frac = frac < -0.5 ? -0.5 : (frac > 0.5 ? 0.5 : frac);
      var tPeak = (i + frac) * hopT;
      /* ① 어택 시작 프레임 찾기 — 피크에서 뒤로, 더 이상 오르지 않을 때까지 */
      var j = i;
      while (j > 1 && i - j < backMax && env[j - 1] < env[j]) j--;
      var base = env[Math.max(0, j - 1)];
      /* ② 상승폭의 ATTACK_CROSS 지점(프레임 사이 보간) */
      var aThr = base + (v - base) * ATTACK_CROSS;
      var m = Math.max(j, 1);
      while (m < i && env[m] < aThr) m++;
      var tAtt;
      if (m > 0 && env[m] - env[m - 1] > 1e-9) {
        tAtt = (m - 1 + (aThr - env[m - 1]) / (env[m] - env[m - 1])) * hopT;
      } else {
        tAtt = j * hopT;
      }
      if (!(tAtt <= tPeak) || !isFinite(tAtt)) tAtt = tPeak;
      /* ③ 보컬 '에너지' 포락선에서 어택 시작 — 플럭스는 에너지보다 먼저 솟으므로
         실제 입 떼는 순간은 에너지 포락선이 오르기 시작한 곳이다. */
      var ie = i, eMax = en[i], d2, qi;
      for (d2 = -5; d2 <= 5; d2++) { qi = i + d2; if (qi >= 0 && qi < n && en[qi] > eMax) { eMax = en[qi]; ie = qi; } }
      var je = ie;
      while (je > 1 && ie - je < backMax && en[je - 1] < en[je]) je--;
      var eBase = en[Math.max(0, je - 1)];
      var eThr = eBase + (eMax - eBase) * ATTACK_CROSS;
      var me = Math.max(je, 1), tAttE;
      while (me < ie && en[me] < eThr) me++;
      if (me > 0 && en[me] - en[me - 1] > 1e-9) {
        tAttE = (me - 1 + (eThr - en[me - 1]) / (en[me] - en[me - 1])) * hopT;
      } else {
        tAttE = je * hopT;
      }
      if (!isFinite(tAttE) || tAttE > tPeak) tAttE = tAtt;
      /* ④ 노트 시각 = 에너지 어택 시작 + 창 중심 보정 − 살짝 앞당김 */
      var t = tAttE + cenT + ONSET_LEAD;
      if (t < 0) t = 0;
      if (out.length && t - out[out.length - 1].t < 0.07) {
        if (strength > out[out.length - 1].s) {
          out[out.length - 1] = { t: t, s: strength, hi: sp.hiRatio[i], cen: sp.centroid[i], vac: vac, i: i, tPeak: tPeak, tAtt: tAtt, tAttE: tAttE };
        }
        continue;
      }
      out.push({ t: t, s: strength, hi: sp.hiRatio[i], cen: sp.centroid[i], vac: vac, i: i, tPeak: tPeak, tAtt: tAtt, tAttE: tAttE });
    }
    if (onProgress) onProgress(0.7);
    return out;
  }

  /* 보컬 지속 길이 — 이 음절이 얼마나 길게 끌리는가(초). 롱 노트 판단에 쓴다. */
  function attachSustain(onsets, env, hopT) {
    var n = env.length;
    for (var o = 0; o < onsets.length; o++) {
      var i0 = clamp(Math.round(onsets[o].t / hopT), 0, n - 1);
      var peak = 0, j;
      var look = Math.max(2, Math.round(0.28 / hopT));
      for (j = i0; j < Math.min(n, i0 + look); j++) if (env[j] > peak) peak = env[j];
      peak = Math.max(peak, 0.30);
      var thr = peak * 0.55;
      var end = i0, maxF = Math.max(3, Math.round(2.4 / hopT));
      for (j = i0; j < Math.min(n, i0 + maxF); j++) {
        if (env[j] < thr) break;
        end = j;
      }
      onsets[o].sus = Math.max(0, (end - i0) * hopT);
    }
    return onsets;
  }

  /* ── 전체 분석 ─────────────────────────────────────────────────────── */
  function zNorm(arr) {
    var mean = 0, i;
    for (i = 0; i < arr.length; i++) mean += arr[i];
    mean /= Math.max(1, arr.length);
    var sd = 0;
    for (i = 0; i < arr.length; i++) sd += (arr[i] - mean) * (arr[i] - mean);
    sd = Math.sqrt(sd / Math.max(1, arr.length));
    var out = new Float32Array(arr.length);
    for (i = 0; i < arr.length; i++) out[i] = (arr[i] - mean) / Math.max(1e-9, sd);
    return out;
  }
  function smooth3(arr) {
    var out = new Float32Array(arr.length);
    for (var i = 0; i < arr.length; i++) {
      var a = arr[Math.max(0, i - 1)], b = arr[i], c = arr[Math.min(arr.length - 1, i + 1)];
      out[i] = (a + 2 * b + c) / 4;
    }
    return out;
  }
  /* 0~1 로 펴기 — 10%·95% 백분위를 기준으로 */
  function pctNorm(arr) {
    if (!arr.length) return new Float32Array(1);
    var p10 = quantile(Array.prototype.slice.call(arr), 0.10);
    var p95 = quantile(Array.prototype.slice.call(arr), 0.95);
    var span = Math.max(1e-6, p95 - p10);
    var out = new Float32Array(arr.length);
    for (var i = 0; i < arr.length; i++) out[i] = clamp((arr[i] - p10) / span, 0, 1);
    return out;
  }

  /* 스펙트럼 → (가중 온셋 포락선, 리듬 포락선, 보컬 에너지, 온셋들, 박자) */
  function finishAnalysis(sp, sr, pcm, onProgress) {
    var envN = zNorm(sp.env);
    var rhythmN = zNorm(sp.rhythm);
    var vocRaw = smooth3(sp.vocEnergy);
    var vocN = pctNorm(vocRaw);
    /* 보컬이 실제로 있는 트랙인가 — 보컬 대역이 Mid 전체 크기의 28% 이상인 프레임이
       절반을 넘으면 보컬 중심 채보, 아니면(연주곡) 전체 대역으로 채보한다. */
    var shares = [];
    for (var i = 0; i < sp.vocShare.length; i += 3) shares.push(sp.vocShare[i]);
    var vocalRatio = median(shares);
    var vocal = vocalRatio >= 0.28;
    var view = {
      env: vocal ? envN : rhythmN, rhythm: rhythmN, vocEnergy: sp.vocEnergy, vocShare: sp.vocShare,
      hiRatio: sp.hiRatio, centroid: sp.centroid, hop: sp.hop, sr: sp.sr, frames: sp.frames
    };
    var onsets = pickOnsets(view, onProgress);
    /* 리듬 레이어 — 전체(Mid) 대역 온셋. 5~8단계에서 보컬 위에 더해 밀도를 올린다. */
    var rhythmOnsets = vocal ? pickOnsets({
      env: rhythmN, vocEnergy: sp.vocEnergy, hiRatio: sp.hiRatio, centroid: sp.centroid,
      hop: sp.hop, sr: sp.sr, frames: sp.frames
    }, null) : [];
    attachSustain(onsets, vocal ? vocN : rhythmN, sp.hop / sr);
    var tempo = tempoFromEnv(rhythmN, sp.hop, sr, onsets);
    var duration = pcm.length / sr;
    var spans = vocal ? vocalSpans(vocN, sp.hop / sr) : [];
    var cenShares = [];
    for (i = 0; i < sp.cenShare.length; i += 3) cenShares.push(sp.cenShare[i]);
    return {
      duration: duration,
      bpm: tempo.bpm,
      phase: tempo.phase,
      beat: tempo.beat,
      fit: tempo.fit,
      env: rhythmN,          /* 전체 대역 온셋(박자·호흡 판단) */
      rhythmEnv: rhythmN,
      vocEnv: vocN,          /* 보컬 지속 에너지 0~1 */
      hopTime: sp.hop / sr,
      onsets: onsets,
      rhythmOnsets: rhythmOnsets,
      sampleRate: sr,
      vocal: vocal,
      vocalRatio: Math.round(vocalRatio * 1000) / 1000,
      /* ── v4 ── */
      stereo: !!sp.stereo,
      sideRatio: Math.round(median(sp.sideShare ? Array.prototype.slice.call(sp.sideShare) : [0]) * 1000) / 1000,
      centerShare: Math.round(median(cenShares) * 1000) / 1000,
      spans: spans,           /* 가수가 실제로 부르는 구간 [t0,t1] — 낮은 난이도 게이트 */
      vocalAct: vocN          /* 프레임별 보컬 활동도(0~1) */
    };
  }

  /* 프레임별 보컬 에너지 → '가수가 부르는 구간' [t0,t1] 목록.
     문턱(0.30)을 넘는 프레임을 묶고, 0.28초 이내 숨은 이어 붙인다.
     짧은 튐(0.08초 미만)은 버린다. */
  function vocalSpans(vocN, hopT) {
    var act = vocalSpanThreshold(vocN);
    var merge = 0.28, minLen = 0.08;
    var spans = [], i, n = vocN.length;
    var start = -1;
    for (i = 0; i <= n; i++) {
      var on = i < n && vocN[i] >= act;
      if (on && start < 0) start = i;
      else if (!on && start >= 0) {
        spans.push([start * hopT, i * hopT]);
        start = -1;
      }
    }
    spans = spans.filter(function (s) { return s[1] - s[0] >= minLen; });
    var out = [];
    for (i = 0; i < spans.length; i++) {
      if (out.length && spans[i][0] - out[out.length - 1][1] <= merge) out[out.length - 1][1] = spans[i][1];
      else out.push([spans[i][0], spans[i][1]]);
    }
    return out;
  }
  function vocalSpanThreshold(vocN) {
    var q = quantile(Array.prototype.slice.call(vocN), 0.55);
    return Math.max(0.26, Math.min(0.42, q));
  }

  function analyze(pcm, sr, opt) {
    opt = opt || {};
    var left = (opt.left && opt.left.length === pcm.length) ? opt.left : pcm;
    var sp = spectral(left, sr, null, opt.right);
    while (!sp.runChunk()) { /* 동기 실행 */ }
    return finishAnalysis(sp, sr, pcm, null);
  }

  function analyzeAsync(pcm, sr, opt) {
    opt = opt || {};
    return new Promise(function (resolve, reject) {
      try {
        var left = (opt.left && opt.left.length === pcm.length) ? opt.left : pcm;
        var sp = spectral(left, sr, opt.onProgress, opt.right);
        function step() {
          var done = sp.runChunk();
          if (!done) { setTimeout(step, 0); return; }
          if (opt.onProgress) opt.onProgress(0.72);
          resolve(finishAnalysis(sp, sr, pcm, opt.onProgress));
          if (opt.onProgress) opt.onProgress(1);
        }
        setTimeout(step, 0);
      } catch (e) { reject(e); }
    });
  }

  /* ── 4단계: 채보 생성 ─────────────────────────────────────────────────── */
  var DIFF = {
    EASY: { nps: 1.10, minGap: 0.300, chord: 0.00, long: 0.42, flick: 0.000, flickEnd: 0.00, crit: 0.012, maxJump: 4, q: 0.58, blur: 0.32, fill: 0, sub: 4 },
    BASIC: { nps: 1.70, minGap: 0.220, chord: 0.02, long: 0.38, flick: 0.015, flickEnd: 0.10, crit: 0.022, maxJump: 4, q: 0.50, blur: 0.26, fill: 0, sub: 4 },
    NORMAL: { nps: 2.30, minGap: 0.170, chord: 0.05, long: 0.30, flick: 0.040, flickEnd: 0.24, crit: 0.032, maxJump: 5, q: 0.26, blur: 0.20, fill: 0, sub: 4 },
    HARD: { nps: 3.40, minGap: 0.115, chord: 0.10, long: 0.26, flick: 0.075, flickEnd: 0.36, crit: 0.045, maxJump: 6, q: 0.16, blur: 0.14, fill: 0, sub: 4 },
    EXPERT: { nps: 4.90, minGap: 0.085, chord: 0.16, long: 0.20, flick: 0.105, flickEnd: 0.45, crit: 0.055, maxJump: 7, q: 0.26, blur: 0.11, fill: 2, sub: 4 },
    MASTER: { nps: 6.60, minGap: 0.072, chord: 0.22, long: 0.19, flick: 0.140, flickEnd: 0.52, crit: 0.065, maxJump: 8, q: 0.20, blur: 0.09, fill: 2, sub: 4 },
    INSANE: { nps: 8.60, minGap: 0.062, chord: 0.28, long: 0.19, flick: 0.180, flickEnd: 0.60, crit: 0.075, maxJump: 9, q: 0.15, blur: 0.07, fill: 3, sub: 4 },
    OVERDRIVE: { nps: 11.00, minGap: 0.055, chord: 0.34, long: 0.20, flick: 0.230, flickEnd: 0.66, crit: 0.085, maxJump: 10, q: 0.11, blur: 0.05, fill: 4, sub: 4 }
  };
  var DIFF_ORDER = ['EASY', 'BASIC', 'NORMAL', 'HARD', 'EXPERT', 'MASTER', 'INSANE', 'OVERDRIVE'];
  var PATTERNS = ['step', 'stairs', 'zigzag', 'trill', 'jump', 'sweep', 'mirror'];

  /* ── 채보 생성 (보컬 중심) ───────────────────────────────────────────────
     · 노트 시각 — 보컬 음절 시작(보컬 대역 온셋). 보컬 무게(vac)가 낮은
       드럼·반주 온셋은 높은 단계에서만 약하게 섞는다.
     · 종류 — 보컬 피크 세기(accent) → 보통/크리티컬, 보컬 지속(sus) → 롱 노트,
       프레이즈 끝(숨)에서 음이 올라가는 곳 → 플릭.
     · 5~8단계 — 16분 채움(fill)·계단·트릴·동시치기·교차 롱·연속 플릭. */
  function eventOf(o, wgt) {
    return {
      t: o.t, s: o.s, w: wgt, vac: o.vac == null ? 0.6 : o.vac,
      cen: o.cen || 800, hi: o.hi || 0, sus: o.sus || 0, fill: false
    };
  }

  /* 사이가 빈 곳을 보컬이 살아 있는 동안 16분 격자로 채운다 — 16비트 연타·계단.
     보컬이 끊긴 곳(숨)에는 채우지 않는다. */
  function fillGaps(list, A, cfg, phase, beat, env, hopT) {
    if (!list.length || !env) return list;
    var step = beat / Math.max(2, cfg.sub || 4);
    var out = [list[0]];
    var vocalOn = A.vocal !== false;
    for (var i = 0; i + 1 < list.length; i++) {
      var a = list[i], b = list[i + 1];
      var gap = b.t - a.t;
      if (gap > cfg.minGap * 2.2 && cfg.fill > 0) {
        var slots = Math.floor((gap - cfg.minGap * 2) / step);
        var n = Math.min(cfg.fill, slots);
        var made = 0;
        var k0 = Math.ceil((a.t + cfg.minGap * 0.9 - phase) / step);
        var k1 = Math.floor((b.t - cfg.minGap * 0.9 - phase) / step);
        for (var k = k0; k <= k1 && made < n; k++) {
          var t = phase + k * step;
          if (t <= a.t + cfg.minGap * 0.6 || t >= b.t - cfg.minGap * 0.6) continue;
          var v = envAt(env, hopT, t);
          if (vocalOn && v < 0.26) continue;
          var f = (t - a.t) / gap;
          out.push({
            t: round3(t), s: a.s * (0.5 + 0.5 * (1 - Math.abs(f - 0.5) * 2)) * 0.86,
            w: 0.5, vac: 0.5, cen: a.cen, hi: a.hi, sus: 0, fill: true, gapOn: 0
          });
          made++;
        }
      }
      out.push(b);
    }
    return out;
  }

  function generate(A, difficulty, opt) {
    opt = opt || {};
    var diff = String(difficulty || 'NORMAL').toUpperCase();
    var cfg = DIFF[diff] || DIFF.NORMAL;
    var stage = Math.max(1, DIFF_ORDER.indexOf(diff) + 1);
    var density = clamp(opt.density == null ? 1 : opt.density, 0.4, 1.8);
    var rnd = mulberry32((opt.seed == null ? 7403 : opt.seed) + stage * 977 + diff.charCodeAt(0) * 31);
    var beat = 60 / (A.bpm || 120);
    var phase = ((A.phase || 0) % beat + beat) % beat;
    var dur = A.duration || 0;
    var onsets = (A.onsets || []).slice();
    if (!onsets.length) return emptyChart(A, diff);

    var vocal = A.vocal !== false;
    var hopT = A.hopTime || 0.02;
    var susEnv = (vocal && A.vocEnv) ? A.vocEnv : (A.env || null);
    var i, o;

    /* ── v4: 난이도별 보컬 게이트 ─────────────────────────────────────────
       1~4단계 — 가수가 실제로 부르는 구간(A.spans) 밖의 노트(전주·간주·반주)는
         아예 버린다. 그 안에서도 중앙 보컬 성분(vac)이 확실한 음절만 남겨
         '노래 따라 치는' 느낌을 만든다.
       5~8단계 — 보컬 위에 리듬 레이어(A.rhythmOnsets: 반주·드럼 온셋)를 더해
         고난이도 밀도를 지킨다. */
    var spans = A.spans || [];
    var gate = vocal && stage <= 4 && spans.length > 0;
    var spanVac = (opt.spanVac == null ? 0.18 : clamp(opt.spanVac, 0, 1));
    if (vocal && stage >= 5 && A.rhythmOnsets && A.rhythmOnsets.length) {
      var vocT = [];
      for (i = 0; i < onsets.length; i++) vocT.push(onsets[i].t);
      var extra = [];
      for (i = 0; i < A.rhythmOnsets.length; i++) {
        var ro = A.rhythmOnsets[i];
        if (nearSorted(vocT, ro.t, 0.085)) continue;
        extra.push({ t: ro.t, s: ro.s, vac: 0.12, cen: ro.cen, hi: ro.hi, sus: 0, rhythm: true });
      }
      onsets = onsets.concat(extra).sort(function (a, b) { return a.t - b.t; });
    }

    /* ── 1) 후보 시각 — 보컬 음절 시작 중심 ── */
    var weights = [];
    for (i = 0; i < onsets.length; i++) {
      o = onsets[i];
      var vac0 = clamp(o.vac == null ? 0.6 : o.vac, 0, 1);
      weights.push(o.s * (o.rhythm ? 0.88 : (vocal ? (0.35 + 0.65 * vac0) : 1)));
    }
    var thr = quantile(weights, cfg.q);
    var maxS = quantile(weights, 0.97) || 1;
    var vacFloor = vocal
      ? Math.max(0.06, quantile(onsets.map(function (x) { return x.vac || 0; }), 0.30) * 0.7)
      : 0;

    var picked = [], lastT = -9;
    var gapScale = 1 / density;
    for (i = 0; i < onsets.length; i++) {
      o = onsets[i];
      var wgt = weights[i];
      if (wgt < thr) continue;
      if (o.t < 1.2 || o.t > dur - 1.0) continue;
      /* 1~4단계 — 가수가 부르는 구간·음절만 */
      if (gate && (!inSpans(spans, o.t) || (o.vac || 0) < spanVac)) continue;
      /* 보컬이 거의 없는 순간(드럼만) — 높은 단계에서만, 그것도 약하게 */
      if (vocal && (o.vac || 0) < vacFloor && wgt < thr * 1.5 && stage < 5) continue;
      var pos = (o.t - phase) / beat;
      var offBeat = Math.abs(pos - Math.round(pos));
      /* 박에서 벗어난 약한 온셋은 건너뛴다 — 단, 보컬 곡에서는 가수가 박을
         비켜 부르는 경우가 많으므로 보컬 온셋은 그대로 살린다. */
      if (cfg.blur > 0 && !vocal && offBeat > cfg.blur && wgt < thr * 1.6) continue;
      if (cfg.blur > 0 && vocal && offBeat > cfg.blur && wgt < thr * 0.8 && (o.vac || 0) < vacFloor) continue;
      var minGap = cfg.minGap * gapScale;
      if (o.t - lastT < minGap) {
        /* 바로 앞 후보와 너무 가까우면 센 쪽을 남긴다 */
        if (picked.length && wgt > (picked[picked.length - 1].w || 0) * 1.2) {
          picked[picked.length - 1] = eventOf(o, wgt);
          lastT = o.t;
        }
        continue;
      }
      var allowed = Math.floor((o.t - 1.2) * cfg.nps * density) + 1;
      if (picked.length >= allowed + 2) continue;
      picked.push(eventOf(o, wgt));
      lastT = o.t;
    }

    /* ── 2) 빈 곳에 16분 채움 노트(연타·계단) ── */
    /* 프레이즈 끝(숨)을 가리기 위해 채움 전에 '다음 보컬 온셋까지의 거리'를 적어 둔다 */
    for (i = 0; i < picked.length; i++) {
      picked[i].gapOn = (i + 1 < picked.length) ? Math.max(0, picked[i + 1].t - picked[i].t) : 2;
    }
    picked = fillGaps(picked, A, cfg, phase, beat, susEnv, hopT);

    /* ── 3) 레인·종류 배치 ── */
    var notes = [];
    var occ = occMake(2.2);
    var posC = 5.5, dir = 1, pattern = 'step', phraseNo = -1, notesInPhrase = 0;
    var trillBase = 3, lastCenter = 5.5, lastType = '';
    var cenMin = quantile(onsets.map(function (x) { return x.cen || 800; }), 0.15) || 200;
    var cenMax = quantile(onsets.map(function (x) { return x.cen || 800; }), 0.9) || 3000;
    var hiMed = median(onsets.map(function (x) { return x.hi || 0; }));
    var prevCen = cenMin;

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

      var accent = on.s / Math.max(1e-6, maxS);
      var w = accent > 0.86 ? 3 : 2;
      var barStart = Math.abs(beatPos - Math.round(beatPos / 4) * 4) < 0.09;
      var nextT = (i + 1 < picked.length) ? picked[i + 1].t : t + 2;
      var gapNext = nextT - t;
      var gapOn = (on.gapOn == null ? gapNext : on.gapOn);
      /* 프레이즈 끝 = 다음 보컬 음절까지 충분히 쉼(숨) */
      var breath = gapOn > Math.max(0.38, beat * 0.8);
      var sus = on.sus || 0;

      /* 종류 — 보컬 피크 세기 / 지속 / 프레이즈 끝 상승 */
      var type = 'tap';
      var isCrit = rnd() < cfg.crit + (accent > 0.92 ? cfg.crit : 0)
        + (barStart && accent > 0.66 ? cfg.crit * 2.2 : 0);
      if (isCrit) {
        type = 'critical';
        w = accent > 0.9 ? 4 : 3;
      } else if (sus >= 0.40 && t > 2.5 && rnd() < cfg.long * (dense ? 0.55 : 1)) {
        type = 'long';                                         /* 길게 끄는 보컬 → 롱 노트 */
      } else if (vocal && breath && rnd() < cfg.flickEnd) {
        type = 'flick';                                        /* 프레이즈 끝 상승음 */
      } else if (rnd() < cfg.flick && gapOn > 0.10) {
        type = 'flick';
      } else if (lastType === 'flick' && rnd() < cfg.flick * 0.6) {
        type = 'flick';                                        /* 연속 플릭 */
      }

      /* 목표 위치: 소리 높이(무게중심) → 왼쪽(낮음)·오른쪽(높음) */
      var cn = clamp(((on.cen || 800) - cenMin) / Math.max(1, cenMax - cenMin), 0, 1);
      var pitchPos = w / 2 + cn * (12 - w);

      /* 패턴 이동 — 빽빽한 구간은 계단·트릴로 좁게 */
      var dense = gapNext < 0.145;
      var next = posC;
      var stepAmt = Math.min(2.4 + accent * 1.2, dense ? 2.2 : 3.4);
      if (pattern === 'step' || pattern === 'stairs') {
        next = posC + dir * stepAmt;
        if (pattern === 'stairs' && notesInPhrase % 4 === 0) dir *= -1;
      } else if (pattern === 'zigzag') {
        next = posC + dir * (2.2 + rnd() * 1.2);
        dir *= -1;
      } else if (pattern === 'trill') {
        next = (notesInPhrase % 2 ? trillBase + 3 : trillBase) + w / 2;
      } else if (pattern === 'jump') {
        next = posC + dir * (dense ? 2.6 : (3.2 + rnd() * 2.6));
        if (rnd() < 0.4) dir *= -1;
      } else if (pattern === 'sweep') {
        next = posC + dir * (dense ? 1.8 : 2.6);
      } else if (pattern === 'mirror') {
        next = 12 - posC;
      }
      var target = next * 0.55 + pitchPos * 0.45;
      var jump = target - lastCenter;
      var lim = cfg.maxJump;
      if (Math.abs(jump) > lim) target = lastCenter + (jump > 0 ? lim : -lim);
      target = clamp(target, w / 2, 12 - w / 2);

      var lane0 = clamp(Math.round(target - w / 2), 0, 12 - w);

      /* 롱 노트 길이·곡선 */
      var hold = 0, curves = [0];
      if (type === 'long') {
        hold = Math.min(Math.max(0.42, sus * 0.8), stage >= 6 ? 1.15 : 1.7);
        if (hold < 0.40) type = 'tap';
        else {
          var curve0 = 0;
          if (stage >= 6 && rnd() < 0.34) {
            curve0 = (posC < 6 ? 1 : -1) * (2 + Math.floor(rnd() * 2));   /* 교차 롱 노트 */
          } else if (rnd() < 0.45) {
            curve0 = (rnd() < 0.5 ? -1 : 1) * Math.round(0.5 + rnd() * 1.4);
          }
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
      lastType = type;
      prevCen = on.cen || prevCen;
      occAdd(occ, pick.lane, w, type === 'long' ? pick.endLane : null, t, type === 'long' ? t + hold : t);
      notes.push(note);

      /* 동시치기 — 같은 시각에 레인을 한 칸 띄운 폭 다른 노트를 하나 더 */
      if (note.type !== 'long' && rnd() < cfg.chord) {
        var extra = stage >= 7 ? (rnd() < 0.35 ? 2 : 1) : 1;
        for (var e2 = 0; e2 < extra; e2++) {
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
      }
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
      vocal: vocal,
      gen: { version: 4, seed: opt.seed == null ? 7403 : opt.seed, density: density, onsets: onsets.length, vocal: vocal }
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

  /* 시각 t 가 보컬 구간([t0,t1] 목록) 안에 있는가 — 이진 탐색 */
  function inSpans(spans, t) {
    var lo = 0, hi = spans.length - 1;
    while (lo <= hi) {
      var mid = (lo + hi) >> 1;
      if (t < spans[mid][0]) hi = mid - 1;
      else if (t > spans[mid][1]) lo = mid + 1;
      else return true;
    }
    return false;
  }
  /* 정렬된 시각 목록에서 tol 안에 가까운 값이 있는가 */
  function nearSorted(list, t, tol) {
    var lo = 0, hi = list.length - 1;
    while (lo <= hi) {
      var mid = (lo + hi) >> 1;
      if (list[mid] < t - tol) lo = mid + 1;
      else if (list[mid] > t + tol) hi = mid - 1;
      else return true;
    }
    return false;
  }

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
    version: 4,
    FFT_N: FFT_N, HOP: HOP, BANDS: BANDS,
    FBANDS: FBANDS, VOC_LO: VOC_LO, VOC_HI: VOC_HI, FRM_LO: FRM_LO, FRM_HI: FRM_HI,
    DIFF: DIFF, DIFF_ORDER: DIFF_ORDER,
    analyze: analyze,
    analyzeAsync: analyzeAsync,
    generate: generate,
    generateAll: generateAll,
    makeFFT: makeFFT,
    quantile: quantile,
    _internal: {
      spectral: spectral, pickOnsets: pickOnsets, tempoFromEnv: tempoFromEnv,
      attachSustain: attachSustain, fillGaps: fillGaps, zNorm: zNorm, pctNorm: pctNorm
    }
  };
});
