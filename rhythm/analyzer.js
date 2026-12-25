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
  var KICK_LO = 40, KICK_HI = 200;   /* v5 — 박자 기준 저역(킥·스네어) 대역 */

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
    var bassEnergy = new Float32Array(frames);
    var hiRatio = new Float32Array(frames);
    var centroid = new Float32Array(frames);
    var hiBin = Math.max(2, Math.round(4000 * n / sr));
    var vlo = Math.max(2, Math.round(VOC_LO * n / sr));
    var vhi = Math.min(n / 2 - 1, Math.round(VOC_HI * n / sr));
    /* v5 — 킥·스네어가 사는 40~200Hz 저역 플럭스. 박자(BPM·위상)의 기준선이다. */
    var klo = Math.max(2, Math.round(KICK_LO * n / sr));
    var khi = Math.min(n / 2 - 1, Math.round(KICK_HI * n / sr));
    var kPrev = 0;
    var kickFlux = new Float32Array(frames);
    /* ── 2026-12-23 채보 모드 3종 — 건반(피아노)·큰북(드럼) 분석용 ───────────
       melFlux/melEnergy  멜로디·화성(140~4,500Hz) 플럭스·에너지 — 건반 온셋·롱노트
       snareFlux/snareEnergy 스네어·타악(1,200~8,000Hz) 플럭스·에너지 — 큰북 스네어
       chroma  프레임별 12음계(피치 클래스) 에너지 — 건반 레인(음높이) 결정 */
    var melFlux = new Float32Array(frames);
    var melEnergy = new Float32Array(frames);
    var snareFlux = new Float32Array(frames);
    var snareEnergy = new Float32Array(frames);
    var chroma = new Float32Array(frames * 12);
    var mlo = Math.max(2, Math.round(140 * n / sr)), mhi = Math.min(n / 2 - 1, Math.round(4500 * n / sr));
    var slo = Math.max(2, Math.round(1200 * n / sr)), shi = Math.min(n / 2 - 1, Math.round(8000 * n / sr));
    var clo = Math.max(2, Math.round(65 * n / sr)), chi = Math.min(n / 2 - 1, Math.round(2200 * n / sr));
    var binPc = new Int8Array(n / 2);
    for (var bk = 2; bk < n / 2; bk++) {
      var bf = bk * sr / n;
      if (bf < 55) { binPc[bk] = -1; continue; }
      var bm = 69 + 12 * Math.log(bf / 440) / Math.LN2;
      binPc[bk] = ((Math.round(bm) % 12) + 12) % 12;
    }
    /* 멜로디 음높이 추정 — 150~1,600Hz 에서 가장 센 빈의 MIDI 음번호(건반 채보의 계단 흐름) */
    var dlo = Math.max(2, Math.round(150 * n / sr)), dhi = Math.min(n / 2 - 1, Math.round(1600 * n / sr));
    var domMidi = new Float32Array(frames);
    var mPrev = 0, sPrev = 0;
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
        var ksum = 0;
        for (k2 = klo; k2 < khi; k2++) ksum += midMag[k2];
        var kLg = Math.log(1 + ksum * 8);
        var kd = kLg - kPrev;
        kPrev = kLg;
        kickFlux[frame] = kd > 0 ? kd : 0;
        bassEnergy[frame] = kLg;
        /* 건반·큰북용 — 멜로디/화성 플럭스·에너지, 스네어 대역 플럭스·에너지, 12음계 크로마 */
        var msum = 0, ssum2 = 0;
        for (k2 = mlo; k2 < mhi; k2++) msum += midMag[k2];
        for (k2 = slo; k2 < shi; k2++) ssum2 += midMag[k2];
        var dbest = 0, dbin = dlo;
        for (k2 = dlo; k2 < dhi; k2++) if (midMag[k2] > dbest) { dbest = midMag[k2]; dbin = k2; }
        domMidi[frame] = 69 + 12 * Math.log((dbin * sr / n) / 440) / Math.LN2;
        var mLg = Math.log(1 + msum * 8), sLg = Math.log(1 + ssum2 * 8);
        var md = mLg - mPrev, sd = sLg - sPrev;
        mPrev = mLg; sPrev = sLg;
        melFlux[frame] = md > 0 ? md : 0;
        snareFlux[frame] = sd > 0 ? sd : 0;
        melEnergy[frame] = Math.log(1 + msum * 6);
        snareEnergy[frame] = Math.log(1 + ssum2 * 6);
        var co = frame * 12;
        for (k2 = clo; k2 < chi; k2++) {
          var pcB = binPc[k2];
          if (pcB >= 0) chroma[co + pcB] += Math.sqrt(midMag[k2]);
        }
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
      env: env, rhythm: rhythm, vocFlux: vocFlux, lowFlux: lowFlux, kickFlux: kickFlux,
      vocEnergy: vocEnergy, vocShare: vocShare, cenShare: cenShare, sideShare: sideShare,
      totEnergy: totEnergy, bassEnergy: bassEnergy, hiRatio: hiRatio, centroid: centroid,
      melFlux: melFlux, melEnergy: melEnergy, snareFlux: snareFlux, snareEnergy: snareEnergy, chroma: chroma,
      domMidi: domMidi,
      frames: frames, hop: hop, sr: sr, stereo: hasSide,
      runChunk: runChunk, total: frames
    };
  }

  /* ── 3단계: BPM·박자 위상 (v5) ───────────────────────────────────────────
     v4 까지는 보컬 온셋만의 자기상관 + 위상 원형평균이라 배수(2배·1.5배)로 튀거나
     첫 박이 반 박 밀리는 일이 있었다. v5 는 넷을 바꿨다.
       1) 비트 포락선 = 전체(Mid) 플럭스 + 저역 킥·스네어(40~200Hz) 플럭스.
       2) 그 자기상관으로 후보 BPM 을 뽑고 옥타브 배수(×1/2·×2·×1.5·×2/3)까지 펼친다.
       3) 후보마다 '온셋이 박 위에 얼마나 모이는가'(격자 정합)^1.5 ×
          자연 박자 대역(70~155 BPM) 선호 로 점수를 매긴다. → 배수 오검출이 사라진다.
       4) 0.004 BPM 까지 다듬은 뒤, 1박을 32등분해 **저역이 가장 센 위상**을
          beatOffset 으로 잡는다(강박·백비트가 화면 박자선과 맞는다). */
  var NAT_LO = 70, NAT_HI = 155;      /* 사람이 걷는 듯한 자연 박자 대역 */

  /* 자연 박자 대역 선호 — 104 BPM(70~155 의 기하 중간)을 중심으로 부드럽게 깎는다.
     70~155 안이 가장 세고, 밖으로 나가도 급하게 0 이 되지는 않는다. */
  function tempoPrior(bpm) {
    if (!(bpm > 55 && bpm < 205)) return 0;
    var c = Math.sqrt(NAT_LO * NAT_HI);                /* 104.2 */
    var lg = Math.log2(bpm / c);
    return Math.exp(-0.5 * Math.pow(lg / 0.55, 2));
  }

  function tempoFromEnv(env, hop, sr, onsets, kickEnv) {
    var hopT = hop / sr;
    var m = env.length, i, j;
    /* 1) 비트 포락선 — 전체 플럭스 0.6 + 저역(킥·스네어) 0.4 */
    var beat = new Float32Array(m);
    var lowSrc = kickEnv && kickEnv.length === m ? kickEnv : null;
    for (i = 0; i < m; i++) beat[i] = lowSrc ? env[i] * 0.60 + lowSrc[i] * 0.40 : env[i];

    /* 2) BPM 전 구간(55~205) 훑기 — 격자 정합(fit)을 '우연히 맞을 확률'로 보정한 값.
          빠른 BPM 은 격자선이 많아 아무렇게나 잘 맞으므로, 그 기대치를 빼고 비교한다. */
    var list = onsets && onsets.length ? onsets : [];
    if (list.length > 2400) {
      var stepq = Math.ceil(list.length / 2400), pick = [];
      for (var q0 = 0; q0 < list.length; q0 += stepq) pick.push(list[q0]);
      list = pick;
    }
    var coarse = [];
    for (var b = 55; b <= 205.001; b += 0.5) {
      var r0 = fitOf(list, b);
      coarse.push({ bpm: b, fit: r0.fit, fitN: normFit(r0.fit, b), phase: r0.phase });
    }
    /* 지역 최대 후보만 남긴다 */
    var cands = [];
    for (i = 1; i < coarse.length - 1; i++) {
      var c0 = coarse[i];
      if (c0.fitN >= coarse[i - 1].fitN && c0.fitN >= coarse[i + 1].fitN && c0.fitN > 0) cands.push(c0);
    }
    cands.sort(function (a, b2) { return b2.fitN - a.fitN; });
    cands = cands.slice(0, 8);
    if (!cands.length) cands = [{ bpm: 120, fit: 0, fitN: 0, phase: 0 }];

    /* 3) 후보마다 0.004 BPM 까지 다듬고, 자연 박자 대역(70~155) 선호를 곱한다 */
    var best = null, topList = [];
    for (i = 0; i < cands.length; i++) {
      var f = refineFit(list, cands[i].bpm);
      var score = f.fitN * Math.pow(tempoPrior(f.bpm), 0.55);
      /* 반 박(2배 박의 중간)이 박과 똑같이 세면 진짜 박은 2배 — 그 후보를 깎는다 */
      if (f.bpm * 2 <= 200 && offOn(lowSrc || beat, hopT, f.bpm, f.phase) > 0.80) score *= 0.72;
      topList.push({ bpm: Math.round(f.bpm * 100) / 100, fitN: Math.round(f.fitN * 1000) / 1000, score: Math.round(score * 1000) / 1000 });
      if (!best || score > best.score) best = { bpm: f.bpm, fit: f.fit, fitN: f.fitN, phase: f.phase, score: score };
    }
    topList.sort(function (a, b3) { return b3.score - a.score; });
    /* 4) 위상 — 1박 32등분 스캔(저역 우선) + 5배 미세 조정 */
    var ph = beatPhaseScan(beat, lowSrc, hopT, best.bpm, 32);
    var stepP = (60 / best.bpm) / 32;
    var fine2 = beatPhaseScan(beat, lowSrc, hopT, best.bpm, 25, ph.phase - stepP, ph.phase + stepP);
    var phOut = fine2.strength >= ph.strength ? fine2.phase : ph.phase;
    /* STFT 프레임의 시각은 '창 시작'이다. 실제 소리는 창 중심(+512샘플)에 있으므로
       그만큼 뒤로 옮겨야 첫 박이 귀에 들리는 소리와 맞는다. */
    var cenT = (FFT_N / 2) / sr;
    best.phase = ((phOut + cenT) % (60 / best.bpm) + (60 / best.bpm)) % (60 / best.bpm);
    return {
      bpm: Math.round(best.bpm * 100) / 100, phase: best.phase, fit: best.fit,
      fitN: Math.round(best.fitN * 1000) / 1000, beat: 60 / best.bpm, score: best.score,
      acfTop: acfTop(beat, hopT), top: topList.slice(0, 6)
    };
  }

  /* 프레임 사이를 선형 보간해 읽는다 — max-of-3 은 봉우리가 ±1프레임(20ms) 넓어져
     위상이 한 프레임 앞당겨 잡히는 원인이었다. */
  function envLin(env, hopT, t) {
    var x = t / hopT, i = Math.floor(x), f = x - i;
    if (i < 0) return env[0] || 0;
    if (i >= env.length - 1) return env[env.length - 1] || 0;
    var a = env[i] || 0, b = env[i + 1] || 0;
    return a + (b - a) * f;
  }

  /* 박(beat)과 그 반 박(beat+½)의 세기 비 — 1에 가까우면 진짜 박은 2배 */
  function offOn(env, hopT, bpm, phase) {
    var beat = 60 / bpm, dur = env.length * hopT;
    var on = 0, off = 0, c = 0;
    for (var t = phase; t < dur; t += beat) {
      on += envAt(env, hopT, t);
      off += envAt(env, hopT, t + beat / 2);
      c++;
    }
    return c ? off / Math.max(1e-9, on) : 0;
  }

  /* 격자 정합 기대치 보정 — 무작위 온셋이 우연히 박 위에 걸릴 비율을 빼고 0~1 로 편다 */
  function normFit(fit, bpm) {
    var beat = 60 / bpm;
    var rand = Math.min(0.85, (2 * 0.045) / beat);
    return clamp((fit - rand) / Math.max(1e-6, 1 - rand), 0, 1);
  }

  /* 후보 BPM 주변(±0.6)을 0.02, 다시 ±0.04 를 0.004 씩 다듬는다 */
  function refineFit(onsets, bpm0) {
    var best = fitOf(onsets, bpm0);
    best.bpm = bpm0;
    best.fitN = normFit(best.fit, bpm0);
    var span = 0.6, steps = 60;
    for (var pass = 0; pass < 2; pass++) {
      var around = best.bpm;
      for (var k = -steps; k <= steps; k++) {
        var bp = around + span * k / steps;
        if (!(bp > 55 && bp < 205)) continue;
        var r = fitOf(onsets, bp);
        var fn = normFit(r.fit, bp);
        if (fn > best.fitN) { best = { bpm: bp, fit: r.fit, fitN: fn, phase: r.phase }; }
      }
      span = 0.04; steps = 20;
    }
    return best;
  }

  /* 진단용 — 비트 포락선 자기상관의 가장 센 지연 */
  function acfTop(beat, hopT) {
    var m = beat.length, mean = 0, i;
    for (i = 0; i < m; i++) mean += beat[i];
    mean /= Math.max(1, m);
    var x = new Float32Array(m);
    for (i = 0; i < m; i++) x[i] = beat[i] - mean;
    var lagMin = Math.max(3, Math.round(0.27 / hopT));
    var lagMax = Math.min(m - 3, Math.round(1.35 / hopT));
    var bestLag = 0, bestV = -1;
    for (var lag = lagMin; lag <= lagMax; lag++) {
      var ac = 0, nrm = 0;
      for (i = 0; i + lag < m; i += 2) { ac += x[i] * x[i + lag]; nrm += x[i] * x[i]; }
      var v = ac / Math.max(1e-9, nrm);
      if (v > bestV) { bestV = v; bestLag = lag; }
    }
    return bestLag ? Math.round(60 / (bestLag * hopT) * 10) / 10 : 0;
  }

  /* 1박을 div 등분해 '저역+전체 플럭스'가 가장 센 위상을 찾는다.
     from·to 를 주면 그 구간만 5배 촘촘히 훑는다(32등분 뒤 미세 조정). */
  function beatPhaseScan(beatEnv, lowEnv, hopT, bpm, div, from, to) {
    var beat = 60 / bpm;
    var dur = beatEnv.length * hopT;
    var a = (from == null) ? 0 : from;
    var span = (from == null) ? beat : (to - from);
    var n = (from == null) ? div : div;
    var bestPh = ((a % beat) + beat) % beat, bestSc = -1;
    for (var k = 0; k < n; k++) {
      var ph = a + span * k / n;
      var p2 = ((ph % beat) + beat) % beat;
      var s = 0, c = 0;
      for (var t = p2; t < dur; t += beat) {
        s += envLin(beatEnv, hopT, t) + (lowEnv ? envLin(lowEnv, hopT, t) * 0.60 : 0);
        c++;
      }
      var sc = c ? s / c : 0;
      if (sc > bestSc) { bestSc = sc; bestPh = p2; }
    }
    return { phase: bestPh, strength: bestSc };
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
    /* ① 먼저 후보 피크만 모은다 — 세기의 기준은 '이 곡의 보통 피크 높이'다.
       (지속음 사이의 작은 튐이 주변 평균 0 때문에 무한정 세게 보이던 문제 방지) */
    var raw = [];
    for (i = 1; i < n - 1; i++) {
      var lo = Math.max(0, i - w), hi = Math.min(n, i + w);
      var lm = (pre[hi] - pre[lo]) / Math.max(1, hi - lo);
      var thr = lm * 1.45 + globalMean * 0.10;
      var v = env[i];
      if (v < thr) continue;
      if (v < env[i - 1] || v < env[i + 1]) continue;
      raw.push({ i: i, v: v });
    }
    var peakRef = median(raw.map(function (r) { return r.v; })) * 0.55;
    if (!(peakRef > 0)) peakRef = 1e-6;
    for (var ri = 0; ri < raw.length; ri++) {
      i = raw[ri].i;
      v = raw[ri].v;
      var strength = v / peakRef;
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
    var tempo = tempoFromEnv(rhythmN, sp.hop, sr, onsets, sp.kickFlux ? zNorm(sp.kickFlux) : null);
    var duration = pcm.length / sr;
    var spans = vocal ? vocalSpans(vocN, sp.hop / sr) : [];
    /* v5 — 보컬 음절 밀도(가수가 부르는 동안 1초에 음절이 몇 개인가).
       곡 자체 난이도(LV)와 채보 밀도를 정하는 값이다. */
    var spanSecs = 0, vocOnsets = 0, si;
    for (si = 0; si < spans.length; si++) spanSecs += spans[si][1] - spans[si][0];
    for (si = 0; si < onsets.length; si++) if (inSpans(spans, onsets[si].t)) vocOnsets++;
    var vocalNps = spanSecs > 1 ? vocOnsets / spanSecs : onsets.length / Math.max(1, duration);
    /* 소리 크기(볼륨) 포락선 — 클라이맥스(가장 시끄러운 하이라이트) 찾기에 쓴다.
       totEnergy 는 프레임마다 Mid 전체 크기 합이라 그대로는 값이 크게 흔들려
       로그를 씌우고 10%~95% 백분위로 0~1 로 펴 둔다. */
    var loudLog = new Float32Array(sp.totEnergy ? sp.totEnergy.length : 0);
    for (i = 0; i < loudLog.length; i++) loudLog[i] = Math.log(1 + (sp.totEnergy[i] || 0) * 0.6);
    var loudN = loudLog.length ? smooth3(pctNorm(smooth3(loudLog))) : new Float32Array(0);
    var cenShares = [];
    for (i = 0; i < sp.cenShare.length; i += 3) cenShares.push(sp.cenShare[i]);

    /* ── 2026-12-23 건반·큰북 채보용 온셋·피치 ───────────────────────────
       pianoOnsets — 멜로디·화성(140~4,500Hz) 플럭스 피크. 어택 시작은 같은 대역
                     에너지(melEnergy)로 잡고, 온셋마다 우세 피치 클래스(pc 0=C…11=B)를
                     chroma 최댓값으로 붙인다.
       kickOnsets  — 저역 킥(40~200Hz) 피크, snareOnsets — 스네어·타악(1.2~8kHz) 피크 */
    var pianoView = {
      env: zNorm(sp.melFlux), vocEnergy: sp.melEnergy, hiRatio: sp.hiRatio, centroid: sp.centroid,
      hop: sp.hop, sr: sp.sr, frames: sp.frames
    };
    var pianoOnsets = pickOnsets(pianoView, null);
    var pianoSusEnv = pctNorm(smooth3(sp.melEnergy));
    attachSustain(pianoOnsets, pianoSusEnv, sp.hop / sr);
    for (i = 0; i < pianoOnsets.length; i++) {
      var pOn = pianoOnsets[i];
      var fPk = clamp(pOn.i == null ? Math.round(pOn.t / (sp.hop / sr)) : pOn.i, 0, sp.frames - 1);
      var acc12 = new Float32Array(12), fa, pc2;
      for (fa = Math.max(0, fPk - 1); fa <= Math.min(sp.frames - 1, fPk + 1); fa++) {
        for (pc2 = 0; pc2 < 12; pc2++) acc12[pc2] += sp.chroma[fa * 12 + pc2];
      }
      var bestPc = 0;
      for (pc2 = 1; pc2 < 12; pc2++) if (acc12[pc2] > acc12[bestPc]) bestPc = pc2;
      var totC = 0;
      for (pc2 = 0; pc2 < 12; pc2++) totC += acc12[pc2];
      pOn.pc = bestPc;
      pOn.pitchClarity = totC > 1e-9 ? acc12[bestPc] / totC : 0;
      if (sp.domMidi) {
        var dm = 0, dn = 0;
        for (fa = Math.max(0, fPk - 1); fa <= Math.min(sp.frames - 1, fPk + 1); fa++) { dm += sp.domMidi[fa]; dn++; }
        pOn.midi = dn ? Math.round((dm / dn) * 10) / 10 : 60;
      }
    }
    var kickOnsets = pickOnsets({
      env: zNorm(sp.kickFlux), vocEnergy: sp.bassEnergy, hiRatio: sp.hiRatio, centroid: sp.centroid,
      hop: sp.hop, sr: sp.sr, frames: sp.frames
    }, null);
    var snareOnsets = pickOnsets({
      env: zNorm(sp.snareFlux), vocEnergy: sp.snareEnergy, hiRatio: sp.hiRatio, centroid: sp.centroid,
      hop: sp.hop, sr: sp.sr, frames: sp.frames
    }, null);
    /* ── 곡 조성(Key) — 크로마 12음계 에너지 합 × Krumhansl-Schmuckler 프로파일 ──
       (2026-12-25) 건반 채보 피아노음을 곡 음계에 맞춰 잡는 기준 */
    var chromaSum = new Array(12);
    for (var ck = 0; ck < 12; ck++) chromaSum[ck] = 0;
    for (i = 0; i < sp.frames; i++) {
      var cOff = i * 12;
      for (var cj = 0; cj < 12; cj++) chromaSum[cj] += sp.chroma[cOff + cj];
    }
    var keyInfo = estimateKey(chromaSum);
    return {
      duration: duration,
      bpm: tempo.bpm,
      tempoTop: tempo.top || [],
      fitN: tempo.fitN,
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
      vocalNps: Math.round(vocalNps * 100) / 100,
      vocalOnsets: vocOnsets,
      vocalSecs: Math.round(spanSecs * 10) / 10,
      /* ── v4 ── */
      stereo: !!sp.stereo,
      sideRatio: Math.round(median(sp.sideShare ? Array.prototype.slice.call(sp.sideShare) : [0]) * 1000) / 1000,
      centerShare: Math.round(median(cenShares) * 1000) / 1000,
      spans: spans,           /* 가수가 실제로 부르는 구간 [t0,t1] — 낮은 난이도 게이트 */
      vocalAct: vocN,         /* 프레임별 보컬 활동도(0~1) */
      loudEnv: loudN,         /* 프레임별 소리 크기(0~1) — 클라이맥스 판단 */
      /* ── 2026-12-23 건반·큰북 채보 ── */
      pianoOnsets: pianoOnsets, /* 멜로디·화성 온셋 {t,s,pc,pitchClarity,sus,...} */
      kickOnsets: kickOnsets,   /* 저역 킥 온셋 */
      snareOnsets: snareOnsets,  /* 스네어·타악 온셋 */
      /* ── 2026-12-25 곡 조성(키) ── */
      key: keyInfo,             /* { root 0~11, mode 'major'|'minor', name 'C major'…, confidence } */
      chromaSum: chromaSum      /* 12음계 크로마 에너지 합 */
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
  /* ── 채보 생성 (v5 — 곡당 보컬 맞춤 채보 1개) ────────────────────────────
     난이도 1~8단계를 없애고, 곡마다 가수 목소리를 그대로 따라가는 채보 하나만
     만든다. 곡의 빠르기(BPM)와 보컬 음절 밀도가 그 곡의 난이도(LV)를 정한다.

     · 노트 시각 — 보컬 음절 시작(가수 어택). 가수가 쉬는 전주·간주만 박 위의
       반주 온셋을 0.22초 이상 띄엄띄엄 이어 준다(억지 연타 없음).
     · 동시치기 0건 — 어떤 순간에도 두 노트가 함께 판정선에 오지 않는다.
       시작 간격 45ms 이상 + 롱 노트가 진행 중이면 다음 노트 금지(makeSequential).
     · 빠른 곡은 음절이 이미 촘촘해 그 자체로 어렵다 → 빈 구간 채우기(16분 연타)를
       넣지 않는다. 느린 곡도 보컬이 없는 곳은 박 위 반주만 따라간다.
     · 종류 — 보컬 피크 세기(accent) → 크리티컬, 지속(sus) → 짧은 롱 노트,
       프레이즈 끝(숨)에서 음이 올라가는 곳 → 플릭. */
  var SEQ_MIN = 0.045;            /* 두 노트 시작 최소 간격(초) — 45ms */
  var PROFILES = {
    SONG: {
      nps: 5.8,          /* 초당 노트 상한(밀도 1 기준) */
      minGap: 0.095,     /* 노트 사이 최소 간격 */
      long: 0.34,        /* 지속 음절 → 롱 노트 비율 */
      flick: 0.09,
      flickEnd: 0.26,
      crit: 0.045,
      maxJump: 7,
      q: 0.30            /* 후보 무게 하위 30% 는 버린다 */
    }
  };
  var DIFF_ORDER = ['SONG'];
  var PATTERNS = ['step', 'stairs', 'zigzag', 'trill', 'jump', 'sweep', 'mirror'];

  function eventOf(o, wgt) {
    return {
      t: o.t, s: o.s, w: wgt, vac: o.vac == null ? 0.6 : o.vac,
      cen: o.cen || 800, hi: o.hi || 0, sus: o.sus || 0
    };
  }

  /* ── 1노트씩 순차 진행 보장 ──────────────────────────────────────────────
     앞에서부터 놓으면서
       · 직전에 놓은 노트와 시작 간격이 minGap(45ms)보다 가까우면 버리고
       · 롱 노트가 [t, to] 로 진행 중인 동안에 시작하는 노트도 버린다.
     → 원칙은 '판정선에 노트가 하나'지만, 클라이맥스에서 짝지어진 두 노트(pair)는
       예외로 둘 다 남긴다(정확히 2노트 동시치기). */
  function makeSequential(notes, minGap) {
    var gap = (minGap == null ? SEQ_MIN : minGap);
    var out = [], lastT = -1e9, holdEnd = -1e9, dropped = 0, last = null;
    for (var i = 0; i < notes.length; i++) {
      var n = notes[i];
      if (!n || !isFinite(n.t)) continue;
      if (n.t < holdEnd - 1e-9) { dropped++; continue; }
      if (n.t - lastT < gap - 1e-9) {
        var twin = n.pair != null && last && last.pair === n.pair &&
          Math.abs(n.t - last.t) <= 1e-6 && n.type !== 'long' && last.type !== 'long';
        if (!twin) { dropped++; continue; }
      }
      out.push(n);
      lastT = n.t;
      last = n;
      if (n.type === 'long') holdEnd = Math.max(holdEnd, (n.to != null ? n.to : n.t));
    }
    out.dropped = dropped;
    return out;
  }

  /* ── 클라이맥스(하이라이트) 구간 ────────────────────────────────────────
     곡 전체의 소리 에너지(저역+전체 플럭스)를 2초 창으로 풀어 가장 큰 곳을 찾는다.
     그 지점 앞 2초·뒤 5초를 하이라이트 구간으로 본다(보통 후렴 한 번).
     두 손 동시치기는 이 구간 안에서만 놓는다. */
  var CLIMAX_WIN = 2.0, CLIMAX_BEFORE = 2.0, CLIMAX_AFTER = 5.0;
  function climaxWindow(A, opt) {
    opt = opt || {};
    var env = (A && (A.rhythmEnv || A.env)) || [];
    var hop = (A && A.hopTime > 0) ? A.hopTime : 0.01;
    var dur = (A && A.duration > 0) ? A.duration : env.length * hop;
    if (env.length < 8 || !(dur > 4)) return null;
    var w = Math.max(4, Math.round((opt.win || CLIMAX_WIN) / hop));
    if (env.length <= w) return null;
    /* 클라이맥스 = '소리가 크고(보컬이 차 있고) 온셋이 촘촘한' 구간.
       env(전체 온셋)는 평균 0 으로 정규화돼 있어 제곱으로 세기를 보고,
       보컬 지속 에너지(vocEnv 0~1)를 함께 섞어 후렴을 고른다. */
    var voc = (A && (A.vocEnv || A.vocalAct)) || [];
    var loud = (A && A.loudEnv) || [];
    var n = env.length, i, v, sq = [];
    var p90 = 1;
    for (i = 0; i < n; i++) { v = env[i] || 0; sq.push(v * v); }
    var sorted = sq.slice().sort(function (a, b) { return a - b; });
    p90 = sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * 0.90))] || 0;
    if (!(p90 > 1e-9)) p90 = 1;
    /* 소리 크기(loudEnv)가 가장 큰 곳이 곡의 하이라이트다. 보컬이 차 있고
       온셋이 촘촘한 정도를 조금씩 보태 후렴 한 곳으로 모이게 한다. */
    var score = [];
    for (i = 0; i < n; i++) {
      var vv = (voc.length ? (voc[i] || 0) : 0);
      var ll = (loud.length ? (loud[i] || 0) : 0);
      var fl = clamp(sq[i] / p90, 0, 1);
      score.push(loud.length ? (0.60 * ll + 0.22 * vv + 0.18 * fl)
        : (0.62 * vv + 0.38 * fl));
    }
    /* 창을 밀며 평균 → 국소 최댓값(후보)을 모은다 */
    var acc = 0, mean = new Float64Array(Math.max(0, n - w + 1)), i0;
    for (i = 0; i < w; i++) acc += score[i] || 0;
    for (i = 0; i + w <= n; i++) {
      if (i > 0) { acc += (score[i + w - 1] || 0) - (score[i - 1] || 0); }
      mean[i] = acc / w;
    }
    var cands = [];
    for (i = 0; i < mean.length; i++) {
      /* 곡 첫머리·끝머리(페이드 인/아웃·필터 초반 튐)는 클라이맥스가 아니다 */
      if (i * hop < 3 || (i + w) * hop > dur - 1.5) continue;
      var pv = mean[i - 1] == null ? -1e18 : mean[i - 1], nv = mean[i + 1] == null ? -1e18 : mean[i + 1];
      if (mean[i] >= pv && mean[i] >= nv) cands.push({ i: i, v: mean[i] });
    }
    if (!cands.length) {
      /* 평평한 곡 — 국소 최댓값이 없으면 전체 최댓값 한 곳 */
      var bi = 0;
      for (i = 1; i < mean.length; i++) if (mean[i] > mean[bi]) bi = i;
      cands.push({ i: bi, v: mean[bi] });
    }
    cands.sort(function (a, b) { return b.v - a.v; });
    cands = cands.slice(0, 14);

    /* 후보 중에서 고른다 — 소리가 큰 곳이 우선이되, 그 구간에 칠 노트가
       충분히 있어야 두 손 동시치기가 의미 있다(마지막 롱톤만 늘어진 곳은 제외). */
    var notes = opt.notes || null;
    function notesIn(t0, t1) {
      if (!notes) return 18;
      var c2 = 0;
      for (var q = 0; q < notes.length; q++) {
        var nt = notes[q].t;
        if (nt >= t0 && nt <= t1) c2++;
      }
      return c2;
    }
    var pick = null;
    for (i = 0; i < cands.length; i++) {
      var pk = (cands[i].i + w / 2) * hop;
      var a0 = Math.max(2.2, pk - (opt.before == null ? CLIMAX_BEFORE : opt.before));
      var a1 = Math.min(dur - 1.2, pk + (opt.after == null ? CLIMAX_AFTER : opt.after));
      if (!(a1 - a0 >= 3)) continue;
      var cnt = notesIn(a0, a1);
      var sc = cands[i].v * (0.62 + 0.38 * clamp(cnt / 16, 0, 1));
      if (!pick || sc > pick.sc) pick = { sc: sc, v: cands[i].v, t0: a0, t1: a1, peak: pk, notes: cnt };
    }
    if (!pick) return null;
    return {
      t0: round3(pick.t0), t1: round3(pick.t1), peak: round3(pick.peak),
      energy: Math.round(pick.v * 100) / 100, notes: pick.notes
    };
  }

  /* ── 클라이맥스 두 손 동시치기 추가 ─────────────────────────────────────
     구간 안의 강한 박자에 놓인 일반/크리티컬 노트 하나를 기준으로, 반대편 손(다른
     반쪽 6레인)에 같은 시각의 짝 노트를 붙인다. 지키는 것:
       · 정확히 2노트만 (3개 이상 동시 시작 없음)
       · 한쪽은 1~6레인, 다른 쪽은 7~12레인 — 두 엄지로 치기 좋게 사이를 벌린다
       · 롱 노트 진행 중에는 붙이지 않고, 롱 노트에는 짝을 붙이지 않는다
       · 두 동시치기 사이는 0.7초 이상 띄운다(연타처럼 보이지 않게)
     같은 입력이면 언제나 같은 결과가 나온다. */
  var PAIR_MIN_GAP = 0.7, PAIR_MAX = 8, PAIR_TOL_BEATS = 0.18, PAIR_HALF = 6;
  function addClimaxPairs(notes, win, opt) {
    opt = opt || {};
    var src = Array.prototype.slice.call(notes || []);
    var res = [];
    for (var q0 = 0; q0 < src.length; q0++) res.push(src[q0]);
    res.pairs = 0;
    res.climax = win || null;
    if (!win || !(win.t1 > win.t0)) return res;
    var beat = (opt.beat > 0) ? opt.beat : 0.5;
    var phase = opt.phase || 0;
    var minGap = (opt.minGap == null) ? PAIR_MIN_GAP : opt.minGap;
    var maxPairs = (opt.maxPairs == null) ? PAIR_MAX : opt.maxPairs;
    var tol = (opt.tolBeats == null) ? PAIR_TOL_BEATS : opt.tolBeats;

    /* 지금 있는 노트가 차지한 자리 — 짝을 놓을 빈 곳을 찾는 데 쓴다 */
    var occ = occMake(2);
    for (var i = 0; i < res.length; i++) {
      var n0 = res[i];
      if (!n0 || !isFinite(n0.t)) continue;
      var end0 = (n0.type === 'long') ? Math.max(n0.to, n0.t) : n0.t;
      occAdd(occ, n0.lane, n0.w, n0.type === 'long' ? n0.endLane : null, n0.t, end0);
    }

    /* 후보 — 구간 안, 강한 박자 근처, 한쪽 손에 완전히 들어가는 단타 노트 */
    var cands = [];
    for (i = 0; i < res.length; i++) {
      var n = res[i];
      if (!n || n.pair != null) continue;
      if (n.t < win.t0 || n.t > win.t1) continue;
      if (n.type !== 'tap' && n.type !== 'critical') continue;
      var h = (n.lane + n.w <= PAIR_HALF) ? 'L' : (n.lane >= PAIR_HALF ? 'R' : '');
      if (!h) continue;
      var bp = (n.t - phase) / beat;
      var d = Math.abs(bp - Math.round(bp));
      if (d > tol) continue;
      /* 강세 — 박자에 정확할수록, 크리티컬일수록 먼저 고른다 */
      cands.push({ i: i, n: n, h: h, d: d, s: (n.type === 'critical' ? 1.0 : 0) + (1 - d / tol) });
    }
    cands.sort(function (a, b) { return (b.s - a.s) || (a.n.t - b.n.t); });

    /* 고른 후보 — 시간 순서로 다시 돌면서 간격을 지키며 짝을 붙인다 */
    var accept = [];
    for (i = 0; i < cands.length && accept.length < maxPairs; i++) {
      var c = cands[i], t = c.n.t, okGap = true;
      for (var j = 0; j < accept.length; j++) {
        if (Math.abs(accept[j].n.t - t) < minGap - 1e-9) { okGap = false; break; }
      }
      if (!okGap) continue;
      accept.push(c);
    }
    accept.sort(function (a, b) { return a.n.t - b.n.t; });

    var id = 0, added = 0;
    for (i = 0; i < accept.length; i++) {
      var a = accept[i].n, ah = accept[i].h, w = a.w, lane;
      /* 대칭 자리 → 상대 손. 두 엄지 사이가 최소 2칸 비도록 벌린다 */
      var mirrored = 12 - (a.lane + w);
      if (ah === 'L') {
        lane = Math.max(mirrored, a.lane + w + 2);
        if (lane + w > 12) lane = 12 - w;
        if (lane < PAIR_HALF) lane = PAIR_HALF;
        if (lane - (a.lane + w) < 2) continue;
      } else {
        lane = Math.min(mirrored, a.lane - 2 - w);
        if (lane < 0) continue;
        if (lane + w > PAIR_HALF) lane = PAIR_HALF - w;
        if (lane < 0 || (a.lane) - (lane + w) < 2) continue;
      }
      if (!occFree(occ, lane, w, null, a.t, a.t)) continue;
      id++;
      a.pair = id;
      var partner = { t: a.t, lane: lane, w: w, type: 'tap', pair: id };
      occAdd(occ, lane, w, null, a.t, a.t);
      res.push(partner);
      added++;
    }
    /* 시각 순서 다시 정렬(같은 시각이면 앞에 있던 노트가 먼저) */
    res.sort(function (a, b) { return a.t - b.t; });
    res.pairs = added;
    return res;
  }

  /* ── 클라이맥스 X자 쌍 롱노트 (2026-12-22 "엑스자로") ──────────────────
     클라이맥스 안에서 다른 노트가 비는 0.6~0.8초 창을 찾아 와쪽 롱노트(0→10)와
     오른쪽 롱노트(10→0)를 같은 pair·같은 시각으로 넣는다. 창에 낀 일반 노트는 비우고(전환),
     단발 동시치기 쌍(pair)은 건드리지 않는다. 좌우 균형·연속(≤4)·12노트 창(≤8)을 지키는 창을 고른다. */
  function addClimaxXLongs(notes, win, opt) {
    opt = opt || {};
    var src = Array.prototype.slice.call(notes || []);
    var res = src.slice();
    res.xPairs = 0;
    if (!win || !(win.t1 > win.t0)) return res;
    var dur = opt.dur > 0 ? opt.dur : 1e9;
    var t0 = win.t0, t1 = win.t1, peak = (win.peak != null) ? win.peak : (t0 + t1) / 2;
    function sideOf(x) { return (x.lane + 1 < 6) ? 'L' : 'R'; }
    function met(arr) {
      var n = arr.length, L = 0, cur = 0, prev = null, mx = 0, worst = 0, i, j;
      for (i = 0; i < n; i++) {
        var s = sideOf(arr[i]); if (s === 'L') L++;
        cur = (s === prev) ? cur + 1 : 1; prev = s; if (cur > mx) mx = cur;
        if (i >= 11) { var l = 0; for (j = i - 11; j <= i; j++) if (sideOf(arr[j]) === 'L') l++; worst = Math.max(worst, l, 12 - l); }
      }
      return { leftPct: L * 100 / Math.max(1, n), maxStreak: mx, worst12: worst };
    }
    var base = met(src);
    var maxPair = 0;
    for (var q = 0; q < src.length; q++) if (typeof src[q].pair === 'number' && src[q].pair > maxPair) maxPair = src[q].pair;
    var pid = maxPair + 1;
    var best = null, tt = t0 + 0.2, durs = [0.6, 0.7, 0.8];
    while (tt <= t1 - 0.3 + 1e-9) {
      for (var di = 0; di < durs.length; di++) {
        var d = durs[di], to = tt + d;
        if (to > Math.min(t1 + 0.4, dur - 0.2)) continue;
        var inside = [], rem = [], i, ok = true;
        for (i = 0; i < src.length; i++) {
          var m = src[i];
          var mt0 = m.t, mt1 = (m.type === 'long') ? Math.max(m.to == null ? m.t : m.to, m.t) : m.t;
          if (mt0 < to + 0.12 && mt1 > tt - 0.12) {
            if (m.pair != null) { ok = false; break; }
            inside.push(m);
          } else rem.push(m);
        }
        if (!ok) continue;
        rem.push({ t: round3(tt), lane: 0, w: 2, type: 'long', to: round3(to), curve: 10, endLane: 10, pair: pid });
        rem.push({ t: round3(tt), lane: 10, w: 2, type: 'long', to: round3(to), curve: -10, endLane: 0, pair: pid });
        rem.sort(function (a, b) { return a.t - b.t || a.lane - b.lane; });
        var mm = met(rem);
        if (mm.leftPct < 45.5 || mm.leftPct > 54.5 || mm.maxStreak > 4 || mm.worst12 > 8) continue;
        var delCost = 0;
        for (i = 0; i < inside.length; i++) delCost += (inside[i].type === 'long' ? 4 : 1);
        var score = delCost * 3 + Math.abs((tt + to) / 2 - peak) * 0.5 + Math.abs(mm.leftPct - base.leftPct) * 2 + Math.abs(d - 0.7) * 4;
        if (!best || score < best.score) best = { score: score, t: tt, to: to, rem: rem };
      }
      tt += 0.05;
    }
    if (!best) return res;
    res = best.rem;
    res.xPairs = 1;
    res.xT = round3(best.t);
    return res;
  }

  /* ══════════════════════════════════════════════════════════════════════════
     2026-12-23 — 채보 모드 3종 (보컬 / 🎹 건반 / 🥁 큰북)
     기존 generate()(보컬)는 그대로 두고, 같은 분석 결과 A 로 건반·큰북 채보를
     따로 만든다. 셋 다 w=2 고정 너비·레인 0~10·시간 순·겹침 0·좌우 균형 규칙을 지킨다.
     ══════════════════════════════════════════════════════════════════════════ */

  /* 좌우 균형 상태(보컬 generate 와 같은 규칙) — 연속 같은 쪽 3노트·12노트 창 6개까지,
     전체로도 한 쪽이 기울면 적은 쪽으로 민다. */
  function balMake() {
    var STREAK = 3, WIN = 12, WINMAX = 6, TOL = 0.04;
    var hist = [], L = 0, R = 0;
    var o = {
      hist: hist,
      allowed: function (side) {
        if (hist.length) {
          var k = 0;
          for (var q = hist.length - 1; q >= 0; q--) { if (hist[q] === side) k++; else break; }
          if (k >= STREAK) return false;
        }
        var from = Math.max(0, hist.length - (WIN - 1)), cnt = 0;
        for (var q2 = from; q2 < hist.length; q2++) if (hist[q2] === side) cnt++;
        return cnt + 1 <= WINMAX;
      },
      add: function (side) {
        hist.push(side);
        if (hist.length > 48) hist.shift();
        if (side === 'L') L++; else R++;
      },
      pick: function (origSide) {
        var alt = origSide === 'L' ? 'R' : 'L';
        var okOrig = o.allowed(origSide), okAlt = o.allowed(alt);
        if (okOrig && !okAlt) return origSide;
        if (okAlt && !okOrig) return alt;
        if (okOrig && okAlt) {
          var tol = Math.max(1, TOL * hist.length);
          var biasL = L - R;
          if ((origSide === 'L' && biasL > tol) || (origSide === 'R' && -biasL > tol)) return alt;
          return origSide;
        }
        var from = Math.max(0, hist.length - (WIN - 1)), co = 0, ca = 0;
        for (var q = from; q < hist.length; q++) {
          if (hist[q] === origSide) co++; else if (hist[q] === alt) ca++;
        }
        return co <= ca ? origSide : alt;
      },
      /* 동시치기 쌍용 — 두 쪽을 한 시각에 놓아도 12노트 창에 한 쪽이 8개를 넘지 않는지.
         (연쇄 규칙은 한 쪽만 보므로, 쌍은 따로 잰다. 최종 검증 기준 worst12 ≤ 8) */
      pairOk: function (side) {
        if (hist.length) {
          var k = 0;
          for (var q = hist.length - 1; q >= 0; q--) { if (hist[q] === side) k++; else break; }
          if (k >= STREAK) return false;
        }
        var from = Math.max(0, hist.length - (WIN - 1)), cnt = 0;
        for (var q2 = from; q2 < hist.length; q2++) if (hist[q2] === side) cnt++;
        return cnt + 1 <= 8;
      },
      winCount: function (side) {
        var from = Math.max(0, hist.length - (WIN - 1)), c = 0;
        for (var q2 = from; q2 < hist.length; q2++) if (hist[q2] === side) c++;
        return c;
      }
    };
    return o;
  }
  function sideOfLane(lane) { return (lane + 1 < 6) ? 'L' : 'R'; }
  /* engine 의 halfOfLane 과 같은 정의 — 두 손 동시치기 쌍은 0~4(왼손)·6~10(오른손)만 허용(5는 경계) */
  function halfSide(lane) { return lane <= 4 ? 'L' : (lane >= 6 ? 'R' : ''); }

  /* ── 🎹 건반(피아노) 채보 ─────────────────────────────────────────────────
     · 멜로디·화성 온셋(A.pianoOnsets)을 따라가고, 온셋마다 우세 피치 클래스(pc)를
       12레인 피아노 건반 자리(lane 0~10)로 옮긴다 → 음높이 흐름이 계단처럼 보인다.
     · 강한 박자·강세에 코드(두 손) 쌍을 가끔 놓아 '코드감'을 준다(왼손·오른손 반대편).
     · 길게 지속되는 음은 롱 노트, 프레이즈 끝엔 가끔 플릭(최소 간격 0.75초).
     · 모든 노트 w=2 · 레인 0~10 · 좌우 균형(연속 3·창 6) · 겹침 0. */
  var PIANO_CFG = { nps: 3.4, minGap: 0.13, q: 0.28, crit: 0.05, long: 0.30, flick: 0.055, pair: 0.26, flickMin: 0.75 };
  var PIANO_PC_LANE = [0, 1, 2, 3, 4, 5, 5, 6, 7, 8, 9, 10];   /* pc 0=C … 11=B → 건반 자리(lane 0~10) */
  function pcNorm(pc) { return ((Math.round(pc) % 12) + 12) % 12; }
  function pianoLaneOf(pc) { return PIANO_PC_LANE[pcNorm(pc)]; }

  /* ── 곡 조성(Key) 추정 · 음계 스냅 — 2026-12-25 정석호 님 선택 "곡 조성(키) 보정 피아노음" ──
     · 크로마(12음계 에너지 합) × Krumhansl-Schmuckler Major/Minor 프로파일의 피어슨 상관이
       가장 높은 (근음, 장/단조)를 그 곡의 조성으로 고른다.
     · PIANO 노트의 추정 음높이(midi)는 그 조성의 음계(다이어토닉) 안에서 가장 가까운 피아노
       중음역(C4=60 ~ C6=84) MIDI 음번호로 스냅한다 → 비음계(불협화음) 노트 0건.
     · 채보 메타에 key: { root, mode, name } · pianoVer: 2, 노트마다 정수 m(MIDI). */
  var KS_MAJOR = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88];
  var KS_MINOR = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17];
  var KEY_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
  var MAJOR_STEPS = [0, 2, 4, 5, 7, 9, 11];
  var MINOR_STEPS = [0, 2, 3, 5, 7, 8, 10];        /* 자연 단음계 */
  var PIANO_M_LO = 60, PIANO_M_HI = 84;            /* C4 ~ C6 — 듣기 좋은 피아노 중음역 */
  var PIANO_VER = 2;

  function keyNameOf(root, mode) {
    return KEY_NAMES[pcNorm(root)] + (mode === 'minor' ? ' minor' : ' major');
  }
  /* 조성의 음계(피치 클래스 7개, 근음부터 차례대로) */
  function keyScale(key) {
    var root = pcNorm(key && key.root != null ? key.root : 0);
    var steps = (key && key.mode === 'minor') ? MINOR_STEPS : MAJOR_STEPS;
    var out = [];
    for (var i = 0; i < steps.length; i++) out.push((root + steps[i]) % 12);
    return out;
  }
  function pearson(a, b) {
    var n = a.length, ma = 0, mb = 0, i;
    for (i = 0; i < n; i++) { ma += a[i]; mb += b[i]; }
    ma /= n; mb /= n;
    var num = 0, da = 0, db = 0;
    for (i = 0; i < n; i++) {
      var x = a[i] - ma, y = b[i] - mb;
      num += x * y; da += x * x; db += y * y;
    }
    return (da > 1e-18 && db > 1e-18) ? num / Math.sqrt(da * db) : 0;
  }
  /* 크로마 12음계 에너지(또는 피치 클래스 분포) → { root, mode, name, confidence } */
  function estimateKey(chroma) {
    var v = new Array(12), i, r, any = 0;
    for (i = 0; i < 12; i++) {
      v[i] = +(chroma && chroma[i]) || 0;
      if (!(v[i] > 0)) v[i] = 0;
      any += v[i];
    }
    if (!(any > 1e-12)) return { root: 0, mode: 'major', name: keyNameOf(0, 'major'), confidence: 0 };
    var best = -2, best2 = -2, broot = 0, bmode = 'major';
    for (r = 0; r < 12; r++) {
      for (var mi = 0; mi < 2; mi++) {
        var prof = mi === 0 ? KS_MAJOR : KS_MINOR;
        var rot = new Array(12);
        for (i = 0; i < 12; i++) rot[i] = prof[(i - r + 12) % 12];
        var c = pearson(v, rot);
        if (c > best) { best2 = best; best = c; broot = r; bmode = mi === 0 ? 'major' : 'minor'; }
        else if (c > best2) best2 = c;
      }
    }
    return {
      root: broot, mode: bmode, name: keyNameOf(broot, bmode),
      confidence: Math.round(best * 1000) / 1000
    };
  }
  /* pc 에서 음계 안의 가장 가까운 음(피치 클래스) — 같은 거리면 아래 음 */
  function nearestScalePc(pc, pcs) {
    pc = pcNorm(pc == null ? 0 : pc);
    for (var d = 0; d <= 6; d++) {
      var a = pcNorm(pc - d), b = pcNorm(pc + d);
      if (pcs.indexOf(a) >= 0) return a;
      if (pcs.indexOf(b) >= 0) return b;
    }
    return pcs[0];
  }
  /* 피아노 중음역(60~84) 안에서 조성 음계에 맞는 가장 가까운 MIDI 음번호.
     midi 가 없으면 pcFallback(우세 피치 클래스)으로 중음역(C4~B4)의 음계 음을 고른다. */
  function snapMidiToKey(midi, key, pcFallback) {
    var pcs = keyScale(key), base;
    if (midi != null && isFinite(+midi)) {
      base = Math.round(+midi);
      while (base > PIANO_M_HI) base -= 12;
      while (base < PIANO_M_LO) base += 12;
    } else {
      base = PIANO_M_LO + nearestScalePc(pcFallback, pcs);
    }
    for (var d = 0; d <= 12; d++) {
      var a = base - d, b = base + d;
      if (a >= PIANO_M_LO && pcs.indexOf(pcNorm(a)) >= 0) return a;
      if (b <= PIANO_M_HI && pcs.indexOf(pcNorm(b)) >= 0) return b;
    }
    return base;
  }
  /* 조성 음계 안에서 diatonic steps 칸 위(또는 범위를 벗어나면 아래)의 MIDI — 코드 쌍 화성음 */
  function keyChordMidi(midi, key, steps) {
    var pcs = keyScale(key), list = [];
    for (var m = PIANO_M_LO; m <= PIANO_M_HI; m++) if (pcs.indexOf(pcNorm(m)) >= 0) list.push(m);
    if (!list.length) return midi;
    var idx = list.indexOf(midi);
    if (idx < 0) return snapMidiToKey(midi, key);
    var st = steps == null ? 2 : Math.round(steps);
    /* 위 칸이 음역 밖이면 — 반대 방향 3도(-2) → 3도(+2) → 반대 5도(-st) → 4도 순으로 고른다
       (4도 위 음이 맨 꼭대기일 때 반대 5도가 삼온음이 되어 불협한 것을 피한다) */
    var tries = [st, -2, 2, -st, 4, -4];
    for (var t = 0; t < tries.length; t++) {
      var j = idx + tries[t];
      if (j >= 0 && j < list.length) return list[j];
    }
    return list[Math.max(0, Math.min(list.length - 1, idx + st))];
  }
  /* 분석 결과 A → 조성 { root, mode, name } (A.key 가 없으면 온셋 피치 분포로 추정) */
  function keyOfAnalysis(A) {
    if (A && A.key && A.key.name != null && A.key.root != null && A.key.mode) {
      return { root: pcNorm(A.key.root), mode: A.key.mode === 'minor' ? 'minor' : 'major',
               name: keyNameOf(A.key.root, A.key.mode) };
    }
    var hist = new Array(12), i;
    for (i = 0; i < 12; i++) hist[i] = 0;
    var src = (A && A.pianoOnsets) || [];
    for (i = 0; i < src.length; i++) hist[pcNorm(src[i].pc == null ? 0 : src[i].pc)] += (src[i].s || 0) + 0.1;
    var k = estimateKey(hist);
    return { root: k.root, mode: k.mode, name: k.name };
  }
  function pianoMidiOf(o, key) {
    if (o && o.midi != null && isFinite(+o.midi)) return snapMidiToKey(o.midi, key);
    return snapMidiToKey(null, key, o ? o.pc : 0);
  }

  function generatePiano(A, opt) {
    opt = opt || {};
    var cfg = PIANO_CFG;
    var density = clamp(opt.density == null ? 1 : opt.density, 0.5, 1.8);
    var bpm = A.bpm || 120, beat = 60 / bpm;
    var phase = ((A.phase || 0) % beat + beat) % beat;
    var dur = A.duration || 0;
    var key = keyOfAnalysis(A);          /* 곡 조성(키) — 피아노음 음계 스냅 기준 */
    var keyOut = { root: key.root, mode: key.mode, name: key.name };
    var src = (A.pianoOnsets || []).slice().sort(function (a, b) { return a.t - b.t; });
    if (!src.length) {
      /* 폴백 — 멜로디 온셋이 없으면 보컬 온셋의 무게중심으로 계단식 피치를 만든다 */
      src = (A.onsets || []).map(function (o) {
        var c = {}; for (var k in o) c[k] = o[k];
        c.pc = pcNorm(Math.floor((o.cen || 600) / 110)); c.pitchClarity = 0.5;
        return c;
      });
    }
    var rnd = mulberry32((opt.seed == null ? 7403 : opt.seed) + 3107);
    var i, o;
    var cand = [];
    for (i = 0; i < src.length; i++) {
      o = src[i];
      if (!(o.t >= 1.0 && o.t <= dur - 0.6)) continue;
      var clar = o.pitchClarity == null ? 1 : clamp(o.pitchClarity * 1.8, 0, 1);
      cand.push({
        t: o.t, s: o.s || 0, pc: pcNorm(o.pc == null ? 0 : o.pc), sus: o.sus || 0,
        midi: o.midi == null ? null : +o.midi,
        w: (o.s || 0) * (0.72 + 0.28 * clar)
      });
    }
    if (!cand.length) return Object.assign(emptyChart(A, 'PIANO'), { key: keyOut, pianoVer: PIANO_VER });
    /* 멜로디 음높이(MIDI) 5~95% 범위를 11개 건반 자리(0~10)로 펼쳐 — 높을수록 오른쪽,
       낮을수록 왼쪽으로 계단처럼 이어진다. 범위가 1옥타브보다 좁으면 1옥타브로 넓힌다. */
    var midiList = [];
    for (i = 0; i < cand.length; i++) if (isFinite(cand[i].midi)) midiList.push(cand[i].midi);
    var mLo = 55, mHi = 67;
    if (midiList.length >= 8) {
      mLo = quantile(midiList, 0.05); mHi = quantile(midiList, 0.95);
      if (mHi - mLo < 12) { var mC = (mHi + mLo) / 2; mLo = mC - 6; mHi = mC + 6; }
    }
    function laneOfMidi(m) { return clamp(Math.round((m - mLo) / Math.max(1e-6, mHi - mLo) * 10), 0, 10); }
    var wl = cand.map(function (x) { return x.w; });
    var thr = quantile(wl, cfg.q);
    var maxS = quantile(wl, 0.97) || 1;
    var minGap = cfg.minGap / clamp(density, 0.5, 2);
    var npsMax = cfg.nps * density;
    var picked = [], lastT = -9;
    for (i = 0; i < cand.length; i++) {
      o = cand[i];
      if (o.w < thr) continue;
      if (o.t - lastT < minGap) {
        if (picked.length && o.w > (picked[picked.length - 1].w || 0) * 1.25) {
          picked[picked.length - 1] = o; lastT = o.t;
        }
        continue;
      }
      if (picked.length >= Math.floor((o.t - 1.0) * npsMax) + 2) continue;
      picked.push(o); lastT = o.t;
    }

    var notes = [], occ = occMake(1.0);
    var bal = balMake();
    var lastFlickT = -1e9, pairId = 0, prevLane = null;

    for (i = 0; i < picked.length; i++) {
      o = picked[i];
      var t = o.t;
      var accent = clamp(o.s / Math.max(1e-6, maxS), 0, 1.5);
      var nextT = (i + 1 < picked.length) ? picked[i + 1].t : t + 2;
      var gapNext = nextT - t;
      var beatPos = (t - phase) / beat;
      var barStart = Math.abs(beatPos - Math.round(beatPos / 4) * 4) < 0.10;
      var onBeat = Math.abs(beatPos - Math.round(beatPos)) < 0.09;

      var type = 'tap', hold = 0;
      if (accent > 0.80 || (barStart && accent > 0.50)) {
        if (rnd() < cfg.crit * 1.6 + (accent > 0.95 ? cfg.crit : 0) + (barStart ? cfg.crit : 0)) type = 'critical';
      }
      if (type === 'tap' && o.sus >= 0.36 && gapNext >= 0.50 && t > 2.5 && rnd() < cfg.long) {
        hold = Math.min(clamp(o.sus * 0.7, 0.36, 0.85), gapNext - 0.14, dur - t - 0.15);
        if (hold >= 0.36) type = 'long'; else hold = 0;
      }
      if (type === 'tap' && t - lastFlickT >= cfg.flickMin && rnd() < cfg.flick * (gapNext > 0.42 ? 1.5 : 1)) {
        type = 'flick';
      }

      /* 음높이 자리 → 큰 도약은 이웃 음높이 쪽으로 4칸 안으로 눌러 계단 흐름을 만든다 */
      var base = (o.midi != null && isFinite(o.midi)) ? laneOfMidi(o.midi) : pianoLaneOf(o.pc);
      if (prevLane != null && Math.abs(base - prevLane) > 4) base = prevLane + (base > prevLane ? 4 : -4);
      base = clamp(base, 0, 10);
      var origSide = sideOfLane(base);
      var wantSide = bal.pick(origSide);
      var searchC = base;
      if (wantSide !== origSide) {
        var mir = 10 - base;
        searchC = (wantSide === 'L') ? Math.min(mir, 4) : Math.max(mir, 5);
      }
      var pick = null;
      for (var pass = 0; pass < 2 && !pick; pass++) {
        var ctr = pass === 0 ? searchC : base;
        for (var k = 0; k < 11; k++) {
          var d = k === 0 ? 0 : (k % 2 ? Math.ceil(k / 2) : -k / 2);
          var lane = ctr + d;
          if (lane < 0 || lane > 10) continue;
          if (pass === 0 && sideOfLane(lane) !== wantSide) continue;
          if (occFree(occ, lane, 2, null, t, t + hold)) { pick = { lane: lane }; break; }
        }
      }
      if (!pick) continue;

      /* 코드감 — 강한 박자·강세에 반대 손 코드 톤을 한 노트 더(쌍).
         쌍은 왼손 0~4 · 오른손 6~10 안에 완전히 들어가야 한다(5는 경계라 쌍 불가) */
      var partner = null;
      var wantPair = (type === 'tap' || type === 'critical') && halfSide(pick.lane) !== '' &&
        accent > 0.72 && onBeat && gapNext > 0.24 &&
        rnd() < cfg.pair * (barStart ? 1.35 : 1);
      if (wantPair) {
        var pSide = sideOfLane(pick.lane) === 'L' ? 'R' : 'L';
        if (bal.pairOk(pSide)) {
          var chordPc = pcNorm(o.pc + (rnd() < 0.5 ? 4 : 7));
          var cl = pianoLaneOf(chordPc);
          if (halfSide(cl) !== pSide) cl = 10 - cl;
          if (halfSide(cl) !== pSide) cl = (pSide === 'L') ? 2 : 8;
          var pl = -1;
          for (var pk = 0; pk < 11 && pl < 0; pk++) {
            var pd = pk === 0 ? 0 : (pk % 2 ? Math.ceil(pk / 2) : -pk / 2);
            var pln = cl + pd;
            if (pln < 0 || pln > 10) continue;
            if (halfSide(pln) !== pSide) continue;
            if (Math.abs(pln - pick.lane) < 3) continue;
            if (occFree(occ, pln, 2, null, t, t)) pl = pln;
          }
          if (pl >= 0) partner = { lane: pl };
        }
      }

      /* 피아노 음높이 — 조성(키) 음계 안의 가장 가까운 피아노 중음역 MIDI(C4~C6) */
      var midiM = pianoMidiOf(o, key);
      if (partner) {
        pairId++;
        /* 코드 쌍 화성음 — 같은 조성 음계 안에서 diatonic 5도(위 칸) 또는 3도 위 */
        var partnerM = keyChordMidi(midiM, key, (partner.lane > pick.lane) ? 4 : 2);
        var n1 = { t: round3(t), lane: pick.lane, w: 2, type: (type === 'critical' ? 'critical' : 'tap'), m: midiM, pair: pairId };
        var n2 = { t: round3(t), lane: partner.lane, w: 2, type: 'tap', m: partnerM, pair: pairId };
        if (n1.lane > n2.lane) { var tmpN = n1; n1 = n2; n2 = tmpN; }
        notes.push(n1); notes.push(n2);
        occAdd(occ, n1.lane, 2, null, t, t); occAdd(occ, n2.lane, 2, null, t, t);
        bal.add(sideOfLane(n1.lane)); bal.add(sideOfLane(n2.lane));
      } else {
        var note = { t: round3(t), lane: pick.lane, w: 2, type: type, m: midiM };
        if (type === 'long') note.to = round3(t + hold);
        if (type === 'flick') note.dir = (pick.lane >= prevLane) ? 'right' : 'left';
        notes.push(note);
        occAdd(occ, pick.lane, 2, type === 'long' ? pick.lane : null, t, t + hold);
        bal.add(sideOfLane(pick.lane));
        if (type === 'flick') lastFlickT = t;
      }
      prevLane = pick.lane;
    }

    notes.sort(function (a, b) { return a.t - b.t || a.lane - b.lane; });
    var clean = Array.prototype.slice.call(makeSequential(notes, SEQ_MIN));
    var ENG = (typeof RHYTHM_ENGINE !== 'undefined') ? RHYTHM_ENGINE : null;
    if (ENG && ENG.sanitizeNotes) clean = Array.prototype.slice.call(ENG.sanitizeNotes(clean));
    clean = Array.prototype.slice.call(makeSequential(clean, SEQ_MIN));
    var pairN = 0, flickN = 0, longN = 0;
    for (i = 0; i < clean.length; i++) {
      if (clean[i].pair != null) pairN++;
      if (clean[i].type === 'flick') flickN++;
      if (clean[i].type === 'long') longN++;
    }
    return {
      bpm: A.bpm, offset: 0, duration: round3(dur), difficulty: 'PIANO', notes: clean,
      key: keyOut, pianoVer: PIANO_VER,     /* 조성(키) · 피아노음 버전(2 = m·key 포함) */
      gen: {
        version: 5, mode: 'piano', seed: opt.seed == null ? 7403 : opt.seed, density: density,
        onsets: (A.pianoOnsets || []).length, picked: picked.length, pairs: Math.round(pairN / 2),
        flicks: flickN, longs: longN, bpm: A.bpm, key: key.name
      }
    };
  }

  /* ── 🥁 큰북(드럼·비트) 채보 ─────────────────────────────────────────────
     · 8분음표 박자 격자(BPM·위상)를 뼈대로 정박 kick(1·3박)·snare(2·4박)를 놓는다.
       — 킥·스네어가 함께 잡히는 2·4박에는 왼손 kick + 오른손 snare 쌍(묵직한 타격).
     · 실제 저역 kickOnsets·스네어 snareOnsets 로 강세(크리티컬)를 정하고,
       박 사이에 감지된 킥은 싱커페이션으로, 힘 있는 구간의 반 박은 햇(가운데 레인)으로.
     · 과한 연타 없이 1초 2~3.5타 · 모든 노트 w=2 · 레인 0~10 · 좌우 균형. */
  var DRUM_CFG = { maxNps: 3.2, hat: 0.42, syncKick: 0.45, crit: 0.13, pairBack: 0.30 };
  function generateDrum(A, opt) {
    opt = opt || {};
    var cfg = DRUM_CFG;
    var density = clamp(opt.density == null ? 1 : opt.density, 0.5, 1.8);
    var bpm = A.bpm || 120, beat = 60 / bpm, step = beat / 2;
    var phase = ((A.phase || 0) % beat + beat) % beat;
    var dur = A.duration || 0;
    if (!(dur > 2.5) || !(beat > 0.1)) return emptyChart(A, 'DRUM');
    var rnd = mulberry32((opt.seed == null ? 7403 : opt.seed) + 5219);
    var kicks = (A.kickOnsets || []).slice(), snares = (A.snareOnsets || []).slice();
    var kAll = kicks.map(function (o) { return o.s || 0; }).sort(function (a, b) { return a - b; });
    var sAll = snares.map(function (o) { return o.s || 0; }).sort(function (a, b) { return a - b; });
    /* 기준 세기 — 최댓값은 이상치에 끌리므로 90% 분위수를 1.0 으로 둔다 */
    var kMax = kAll.length ? (quantile(kAll, 0.90) || 1e-6) : 1e-6;
    var sMax = sAll.length ? (quantile(sAll, 0.90) || 1e-6) : 1e-6;
    function nearStrength(list, mx, t, tol) {
      var best = 0;
      for (var q = 0; q < list.length; q++) {
        var o = list[q];
        if (Math.abs(o.t - t) <= tol && (o.s || 0) > best) best = o.s;
      }
      return clamp(best / mx, 0, 1.3);
    }
    var hopT = A.hopTime > 0 ? A.hopTime : 0.02;
    function loudAt(t) {
      if (!A.loudEnv || !A.loudEnv.length) return 0.6;
      var i0 = clamp(Math.round(t / hopT), 0, A.loudEnv.length - 1), mx = 0;
      for (var q = Math.max(0, i0 - 2); q <= Math.min(A.loudEnv.length - 1, i0 + 2); q++) if (A.loudEnv[q] > mx) mx = A.loudEnv[q];
      return mx;
    }
    var notes = [], occ = occMake(0.8);
    var bal = balMake();
    var pairId = 0;
    var KICK_LANES = [1, 2, 3, 0, 4, 2, 1, 3];
    var SNARE_LANES = [8, 9, 7, 10, 8, 6, 9, 7];
    var HAT_LANES = [5, 6, 5, 6, 4, 7];
    var kSeq = 0, sSeq = 0, hSeq = 0;

    function placeOne(kind, t, wantCrit) {
      var targets = kind === 'kick' ? KICK_LANES : (kind === 'snare' ? SNARE_LANES : HAT_LANES);
      var seq = kind === 'kick' ? kSeq++ : (kind === 'snare' ? sSeq++ : hSeq++);
      var base = targets[seq % targets.length];
      var origSide = sideOfLane(base);
      var wantSide = bal.pick(origSide);
      var searchC = base;
      if (wantSide !== origSide) searchC = (wantSide === 'L') ? Math.min(10 - base, 4) : Math.max(10 - base, 5);
      for (var pass = 0; pass < 2; pass++) {
        var ctr = pass === 0 ? searchC : base;
        for (var k = 0; k < 11; k++) {
          var d = k === 0 ? 0 : (k % 2 ? Math.ceil(k / 2) : -k / 2);
          var lane = ctr + d;
          if (lane < 0 || lane > 10) continue;
          if (pass === 0 && sideOfLane(lane) !== wantSide) continue;
          if (occFree(occ, lane, 2, null, t, t)) {
            occAdd(occ, lane, 2, null, t, t);
            bal.add(sideOfLane(lane));
            var n = { t: round3(t), lane: lane, w: 2, type: wantCrit ? 'critical' : 'tap' };
            notes.push(n);
            return n;
          }
        }
      }
      return null;
    }
    function placePair(t, wantCrit) {
      if (!bal.pairOk('L') || !bal.pairOk('R')) return false;
      var kBase = KICK_LANES[kSeq % KICK_LANES.length];
      var sBase = SNARE_LANES[sSeq % SNARE_LANES.length];
      var kl = -1, sl = -1, k, d, lane;
      for (k = 0; k < 11 && kl < 0; k++) {
        d = k === 0 ? 0 : (k % 2 ? Math.ceil(k / 2) : -k / 2); lane = kBase + d;
        if (lane < 0 || lane > 4) continue;
        if (occFree(occ, lane, 2, null, t, t)) kl = lane;
      }
      for (k = 0; k < 11 && sl < 0; k++) {
        d = k === 0 ? 0 : (k % 2 ? Math.ceil(k / 2) : -k / 2); lane = sBase + d;
        if (lane < 5 || lane > 10) continue;
        if (kl >= 0 && lane - kl < 3) continue;
        if (occFree(occ, lane, 2, null, t, t)) sl = lane;
      }
      if (kl < 0 || sl < 0) return false;
      kSeq++; sSeq++;
      pairId++;
      occAdd(occ, kl, 2, null, t, t); occAdd(occ, sl, 2, null, t, t);
      bal.add('L'); bal.add('R');
      notes.push({ t: round3(t), lane: kl, w: 2, type: 'tap', pair: pairId });
      notes.push({ t: round3(t), lane: sl, w: 2, type: wantCrit ? 'critical' : 'tap', pair: pairId });
      return true;
    }

    var npsMax = cfg.maxNps * density;
    var startT = Math.max(0.9, phase);
    var g = Math.max(0, Math.ceil((startT - phase) / step - 1e-9));
    for (; ; g++) {
      var t = phase + g * step;
      if (t > dur - 0.55) break;
      if (t < startT) continue;
      if (notes.length >= Math.floor((t - 0.9) * npsMax) + 2) continue;
      var beatNo = Math.floor(g / 2);
      var sub = g % 2;
      var barPos = ((beatNo % 4) + 4) % 4;
      var ks = nearStrength(kicks, kMax, t, 0.075);
      var ss = nearStrength(snares, sMax, t, 0.075);
      var loud = loudAt(t);
      if (sub === 0) {
        if (barPos === 0) {
          /* 1박 — 묵직한 kick. 강하면 크리티컬, 가끔 snare(clap) 쌍 */
          var crit0 = (ks >= 0.55 || loud > 0.72) && rnd() < cfg.crit * 1.6;
          if (ss > 0.45 && loud > 0.58 && rnd() < 0.16) {
            if (!placePair(t, crit0)) placeOne('kick', t, crit0);
          } else placeOne('kick', t, crit0);
        } else if (barPos === 2) {
          /* 3박 — kick. 가끔 3박에 snare 가 세면 쌍 */
          var crit2 = (ks >= 0.55 || loud > 0.78) && rnd() < cfg.crit * 1.25;
          if (ss > 0.55 && rnd() < 0.12) {
            if (!placePair(t, crit2)) placeOne('kick', t, crit2);
          } else placeOne('kick', t, crit2);
        } else {
          /* 2·4박 — 스네어(백비트). kick 이 함께 잡히면 왼손 kick + 오른손 snare 쌍 */
          var critB = (ss >= 0.50 || loud > 0.70) && rnd() < cfg.crit * 1.5;
          var withKick = ks > 0.42 && rnd() < cfg.pairBack;
          if (withKick) {
            if (!placePair(t, critB)) placeOne('snare', t, critB);
          } else placeOne('snare', t, critB);
        }
      } else {
        /* 반 박(8분음표) — 힘 있는 구간의 햇, 또는 감지된 싱커페이션 kick */
        var critO = false;
        if (ks > 0.55 && loud > 0.42 && rnd() < cfg.syncKick * density) {
          placeOne('kick', t, critO);
        } else if (loud > 0.34 && rnd() < cfg.hat * density * (0.65 + loud * 0.6)) {
          placeOne('hat', t, critO);
        }
      }
    }

    notes.sort(function (a, b) { return a.t - b.t || a.lane - b.lane; });
    var clean = Array.prototype.slice.call(makeSequential(notes, SEQ_MIN));
    var ENG = (typeof RHYTHM_ENGINE !== 'undefined') ? RHYTHM_ENGINE : null;
    if (ENG && ENG.sanitizeNotes) clean = Array.prototype.slice.call(ENG.sanitizeNotes(clean));
    clean = Array.prototype.slice.call(makeSequential(clean, SEQ_MIN));
    var pairN = 0, critN = 0;
    for (var q2 = 0; q2 < clean.length; q2++) {
      if (clean[q2].pair != null) pairN++;
      if (clean[q2].type === 'critical') critN++;
    }
    return {
      bpm: A.bpm, offset: 0, duration: round3(dur), difficulty: 'DRUM', notes: clean,
      gen: {
        version: 5, mode: 'drum', seed: opt.seed == null ? 7403 : opt.seed, density: density,
        kickOnsets: kicks.length, snareOnsets: snares.length, pairs: Math.round(pairN / 2),
        criticals: critN, bpm: A.bpm
      }
    };
  }

  function generate(A, difficulty, opt) {
    opt = opt || {};
    var cfg = PROFILES.SONG;
    var density = clamp(opt.density == null ? 1 : opt.density, 0.5, 1.8);
    var beat = 60 / (A.bpm || 120);
    var phase = ((A.phase || 0) % beat + beat) % beat;
    var dur = A.duration || 0;
    var onsets = (A.onsets || []).slice().sort(function (a, b) { return a.t - b.t; });
    if (!onsets.length) return emptyChart(A, 'SONG');
    var rnd = mulberry32((opt.seed == null ? 7403 : opt.seed) + 977);
    var vocal = A.vocal !== false;
    var spans = A.spans || [];
    var i, o;

    /* ── 1) 후보 시각 — 가수 음절이 1순위, 가수가 쉬는 곳만 박 위 반주로 잇는다 ── */
    /* 가수 구간 안 온셋의 '보통 세기' — 이보다 훨씬 약한 튐(반주 누출·숨소리)은 버린다. */
    var spanStrength = 1;
    if (vocal && spans.length) {
      var sps = [];
      for (i = 0; i < onsets.length; i++) if (inSpans(spans, onsets[i].t)) sps.push(onsets[i].s || 0);
      if (sps.length) spanStrength = Math.max(1, median(sps));
    }
    var cand = [];
    for (i = 0; i < onsets.length; i++) {
      o = onsets[i];
      var vac0 = clamp(o.vac == null ? 0.6 : o.vac, 0, 1);
      /* 가수가 부르는 구간인데 중앙(보컬) 성분이 약하거나 세기가 약한 온셋은
         반주가 새어든 것 — 그런 곳에는 노트를 놓지 않는다(가수 음절에만). */
      if (vocal && inSpans(spans, o.t) && (vac0 < 0.25 || (o.s || 0) < spanStrength * 0.45)) continue;
      cand.push({
        t: o.t, s: o.s, vac: vac0, cen: o.cen, hi: o.hi,
        sus: o.sus || 0, w: o.s * (0.45 + 0.55 * vac0)
      });
    }
    if (vocal && A.rhythmOnsets && A.rhythmOnsets.length) {
      var vocTimes = [];
      for (i = 0; i < onsets.length; i++) vocTimes.push(onsets[i].t);
      var lastAdd = -9;
      for (i = 0; i < A.rhythmOnsets.length; i++) {
        var ro = A.rhythmOnsets[i];
        if (inSpans(spans, ro.t)) continue;                 /* 보컬 구간은 음절만 */
        if (nearSorted(vocTimes, ro.t, 0.13)) continue;     /* 음절과 겹치면 음절 쪽 */
        if (ro.t - lastAdd < 0.22) continue;                /* 띄엄띄엄 */
        cand.push({ t: ro.t, s: ro.s, vac: 0.1, cen: ro.cen, hi: ro.hi, sus: 0, w: ro.s * 0.72 });
        lastAdd = ro.t;
      }
    }
    cand.sort(function (a, b) { return a.t - b.t; });

    /* ── 2) 무게 하위 q 를 버리고 간격·밀도 상한 안에서 고른다 ── */
    var wl = cand.map(function (x) { return x.w; });
    var thr = quantile(wl, cfg.q);
    var maxS = quantile(wl, 0.97) || 1;
    var minGap = cfg.minGap / clamp(density, 0.5, 2);
    var npsMax = cfg.nps * density;
    var picked = [], lastT = -9;
    for (i = 0; i < cand.length; i++) {
      o = cand[i];
      if (o.w < thr) continue;
      if (o.t < 1.0 || o.t > dur - 0.6) continue;
      if (o.t - lastT < minGap) {
        /* 바로 앞 후보와 너무 가까우면 센 쪽을 남긴다 */
        if (picked.length && o.w > (picked[picked.length - 1].w || 0) * 1.25) {
          picked[picked.length - 1] = eventOf(o, o.w);
          lastT = o.t;
        }
        continue;
      }
      if (picked.length >= Math.floor((o.t - 1.0) * npsMax) + 2) continue;
      picked.push(eventOf(o, o.w));
      lastT = o.t;
    }

    /* ── 3) 레인·종류 배치 ── */
    var notes = [];
    var occ = occMake(1.0);
    var posC = 5.5, dir = 1, pattern = 'step', phraseNo = -1, notesInPhrase = 0;
    var trillBase = 3, lastCenter = 5.5, lastType = '';
    var cenMin = quantile(onsets.map(function (x) { return x.cen || 800; }), 0.15) || 200;
    var cenMax = quantile(onsets.map(function (x) { return x.cen || 800; }), 0.9) || 3000;

    /* ── 좌우 균형 (2026-12-22) — 한쪽으로 쏠리지 않게 배치한다 ──
       좌/우는 노트 중심(lane + 1) < 6 이면 왼쪽, >= 6 이면 오른쪽(2칸 고정 폭 → 왼쪽 자리
       0~4·오른쪽 자리 5~10). 최근 노트와 합쳐 12노트 창 안에서 한쪽이 BAL_WIN_MAX(6)개를
       넘지 않게(클라이맥스 쌍 노트가 더해져도 8을 넘지 않게), 연속 같은 쪽은 BAL_STREAK(3)노트까지로 제한한다. 곡 전체로도 좌우 차가
       BAL_TOL 을 넘으면 적은 쪽으로 민다. 원래 패턴·음높이 방향은 살리되, 쪽을 바꿔야
       하면 중심 거울 자리(10 - lane) 쪽에서 가장 가까운 빈 레인을 고른다.
       업로드한 MP3 자동 생성과 관리자 자동 생성 모두 이 generate() 를 쓴다. */
    var BAL_STREAK = 3, BAL_WIN = 12, BAL_WIN_MAX = 6, BAL_TOL = 0.04;
    var balHist = [], balL = 0, balR = 0;
    /* ── 플릭 최소 간격 (2026-12-22) — engine.js FLICK_MIN_GAP(0.75초)와 같은 규칙 ──
       화살표가 빠르게 연달아 내려오면 손가락으로 밀기 힘드니, 앞 플릭과 0.75초보다
       가까운 자리는 일반 탭으로 낸다. 마지막 안전망인 ENG.sanitizeNotes 도 같은 규칙을 쓴다. */
    var FLICK_MIN = 0.75;
    var lastFlickT = -1e9;
    function sideOfLane(lane) { return (lane + 1 < 6) ? 'L' : 'R'; }
    function balAllowed(side) {
      if (balHist.length) {
        var k = 0;
        for (var q = balHist.length - 1; q >= 0; q--) {
          if (balHist[q] === side) k++; else break;
        }
        if (k >= BAL_STREAK) return false;
      }
      var from = Math.max(0, balHist.length - (BAL_WIN - 1)), cnt = 0;
      for (var q2 = from; q2 < balHist.length; q2++) if (balHist[q2] === side) cnt++;
      return cnt + 1 <= BAL_WIN_MAX;
    }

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
      /* 2칸 고정 너비 — 강세와 무관하게 모든 노트가 2칸(2026-12-22) */
      var w = 2;
      var barStart = Math.abs(beatPos - Math.round(beatPos / 4) * 4) < 0.09;
      var nextT = (i + 1 < picked.length) ? picked[i + 1].t : t + 2;
      var gapNext = nextT - t;
      var breath = gapNext > Math.max(0.38, beat * 0.8);      /* 프레이즈 끝(숨) */
      var sus = on.sus || 0;

      /* 종류 — 보컬 피크 세기 / 지속 / 프레이즈 끝 상승 */
      var type = 'tap';
      var isCrit = rnd() < cfg.crit + (accent > 0.92 ? cfg.crit : 0)
        + (barStart && accent > 0.66 ? cfg.crit * 1.6 : 0);
      if (isCrit) {
        type = 'critical';
      } else if (sus >= 0.40 && t > 2.5 && rnd() < cfg.long) {
        type = 'long';                                        /* 길게 끄는 보컬 → 롱 노트 */
      } else if (breath && rnd() < cfg.flickEnd) {
        type = 'flick';                                       /* 프레이즈 끝 상승음 */
      } else if (rnd() < cfg.flick && gapNext > 0.10) {
        type = 'flick';
      } else if (lastType === 'flick' && rnd() < cfg.flick * 0.6) {
        type = 'flick';                                       /* 연속 플릭 */
      }

      /* 앞 플릭과 너무 가까우면 일반 탭 (리듬·자리·노트 수는 그대로) */
      if (type === 'flick' && t - lastFlickT < FLICK_MIN - 1e-9) type = 'tap';

      /* 목표 위치: 소리 높이(무게중심) → 왼쪽(낮음)·오른쪽(높음) */
      var cn = clamp(((on.cen || 800) - cenMin) / Math.max(1, cenMax - cenMin), 0, 1);
      var pitchPos = w / 2 + cn * (12 - w);
      var dense = gapNext < 0.20;
      var next = posC;
      var stepAmt = Math.min(2.2 + accent * 1.2, dense ? 2.0 : 3.2);
      if (pattern === 'step' || pattern === 'stairs') {
        next = posC + dir * stepAmt;
        if (pattern === 'stairs' && notesInPhrase % 4 === 0) dir *= -1;
      } else if (pattern === 'zigzag') {
        next = posC + dir * (2.2 + rnd() * 1.2);
        dir *= -1;
      } else if (pattern === 'trill') {
        next = (notesInPhrase % 2 ? trillBase + 3 : trillBase) + w / 2;
      } else if (pattern === 'jump') {
        next = posC + dir * (dense ? 2.4 : (3.0 + rnd() * 2.4));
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

      /* 롱 노트 길이·곡선 — 롱 노트가 진행되는 동안에는 다른 노트를 놓을 수 없으므로
         (동시치기 금지) '다음 음절까지의 숨'보다 짧게 잡는다. 즉 가수가 음을 끄는
         동안만 롱 노트가 차지하고, 다음 음절은 그대로 살아난다. */
      var hold = 0, curves = [0];
      if (type === 'long') {
        hold = Math.min(clamp(sus * 0.8, 0.42, 0.70), gapNext - 0.16);
        if (hold < 0.40) type = 'tap';
        else {
          /* 2026-12-22 — 롱노트 물결 확대: 길이에 비례해 이동 폭을 크게.
             짧은(0.45초 미만) 3~4칸 · 중간(0.60초 미만) 5~7칸 · 긴(0.60초 이상)은 끝↔끝(0↔10) */
          if (hold >= 0.60) {
            curves = [10, -10];
          } else {
            var wdist = (hold >= 0.45) ? (5 + Math.floor(rnd() * 3)) : (3 + Math.floor(rnd() * 2));
            var sgn = rnd() < 0.5 ? -1 : 1;
            curves = [sgn * wdist, -sgn * wdist, 0];
          }
        }
      }
      var flickDir;
      if (type === 'flick') flickDir = (dir >= 0 || rnd() < 0.3) ? 'right' : 'left';

      /* 자리 찾기 — 목표 쪽(좌우 균형) 안에서 가장 가까운 레인부터, 롱 노트는 곡선 경로까지 비었는지 */
      var origSide = sideOfLane(lane0), altSide = origSide === 'L' ? 'R' : 'L';
      var okOrig = balAllowed(origSide), okAlt = balAllowed(altSide);
      var wantSide = origSide;
      if (okOrig && !okAlt) wantSide = origSide;
      else if (okAlt && !okOrig) wantSide = altSide;
      else if (okOrig && okAlt) {
        var tol = Math.max(1, BAL_TOL * balHist.length);
        var biasL = balL - balR;             /* 양수 = 왼쪽이 더 많음 */
        if ((origSide === 'L' && biasL > tol) || (origSide === 'R' && -biasL > tol)) wantSide = altSide;
      } else {
        var fromH = Math.max(0, balHist.length - (BAL_WIN - 1)), co = 0, ca = 0;
        for (var qh = fromH; qh < balHist.length; qh++) {
          if (balHist[qh] === origSide) co++; else if (balHist[qh] === altSide) ca++;
        }
        wantSide = co <= ca ? origSide : altSide;
      }
      var searchC = lane0;
      if (wantSide !== origSide) {
        var mir = 10 - lane0;
        searchC = (wantSide === 'L') ? Math.min(mir, 4) : Math.max(mir, 5);
      }
      var pick = null;
      var isLong = (type === 'long');
      for (var pass = 0; pass < 2 && !pick; pass++) {
        var ctr = pass === 0 ? searchC : lane0;
        if (isLong) {
          for (var ci = 0; ci < curves.length && !pick; ci++) {
            var cv = curves[ci];
            var starts = [];
            if (cv === 10) starts = [0];
            else if (cv === -10) starts = [12 - w];
            else {
              var loL = Math.max(0, -cv), hiL = Math.min(12 - w, 12 - w - cv);
              for (var sl = loL; sl <= hiL; sl++) starts.push(sl);
              starts.sort(function (a, b) { return Math.abs(a - ctr) - Math.abs(b - ctr) || a - b; });
            }
            for (var si = 0; si < starts.length; si++) {
              var laneL = starts[si];
              if (laneL < 0 || laneL + w > 12) continue;
              if (pass === 0 && sideOfLane(laneL) !== wantSide) continue;
              var endL = laneL + cv;
              if (endL < 0 || endL + w > 12) continue;
              if (occFree(occ, laneL, w, endL, t, t + hold)) {
                pick = { lane: laneL, endLane: endL, curve: cv };
                break;
              }
            }
          }
        } else {
          for (var ci2 = 0; ci2 < curves.length && !pick; ci2++) {
            var cv2 = curves[ci2];
            for (var k = 0; k < 12; k++) {
              var d = k === 0 ? 0 : (k % 2 ? Math.ceil(k / 2) : -k / 2);
              var lane = ctr + d;
              if (lane < 0 || lane + w > 12) continue;
              if (pass === 0 && sideOfLane(lane) !== wantSide) continue;
              var endLane = lane + cv2;
              if (endLane < 0 || endLane + w > 12) continue;
              if (occFree(occ, lane, w, cv2 ? endLane : null, t, cv2 ? t + hold : t)) {
                pick = { lane: lane, endLane: endLane, curve: cv2 };
                break;
              }
            }
          }
        }
      }
      if (!pick && isLong) {
        /* 물결 롱노트 놓을 자리가 없으면 일반 탭으로 내린다 — 물결 규칙을 깨지 않게 */
        type = 'tap'; hold = 0; isLong = false; curves = [0];
        for (var passT = 0; passT < 2 && !pick; passT++) {
          var ctrT = passT === 0 ? searchC : lane0;
          for (var kt = 0; kt < 12 && !pick; kt++) {
            var dT = kt === 0 ? 0 : (kt % 2 ? Math.ceil(kt / 2) : -kt / 2);
            var laneT = ctrT + dT;
            if (laneT < 0 || laneT + w > 12) continue;
            if (passT === 0 && sideOfLane(laneT) !== wantSide) continue;
            if (occFree(occ, laneT, w, null, t, t)) pick = { lane: laneT, endLane: laneT, curve: 0 };
          }
        }
      }
      if (!pick) continue;               /* 12레인 어디에도 자리가 없다 → 이 노트는 넣지 않는다 */
      /* 좌우 기록 — 실제로 놓인 레인 기준 */
      var placedSide = sideOfLane(pick.lane);
      balHist.push(placedSide);
      if (balHist.length > 48) balHist.shift();
      if (placedSide === 'L') balL++; else balR++;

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
      occAdd(occ, pick.lane, w, type === 'long' ? pick.endLane : null, t, type === 'long' ? t + hold : t);
      if (type === 'flick') lastFlickT = note.t;
      notes.push(note);
    }

    /* 같은 시각·같은 레인·같은 폭 정리 → 1노트씩 순차 진행 보장 */
    notes.sort(function (a, b) { return a.t - b.t || a.lane - b.lane || a.w - b.w; });
    var clean = [];
    var seen = {};
    for (i = 0; i < notes.length; i++) {
      var key = Math.round(notes[i].t * 200) + ':' + notes[i].lane + ':' + notes[i].w;
      if (seen[key]) continue;
      seen[key] = 1;
      clean.push(notes[i]);
    }
    clean = Array.prototype.slice.call(makeSequential(clean, SEQ_MIN));
    /* 마지막 안전망 — 엔진이 있으면 겹침을 한 번 더 정리해 0건으로 만든다 */
    var ENG = (typeof RHYTHM_ENGINE !== 'undefined') ? RHYTHM_ENGINE : null;
    if (ENG && ENG.sanitizeNotes) clean = Array.prototype.slice.call(ENG.sanitizeNotes(clean));
    clean = Array.prototype.slice.call(makeSequential(clean, SEQ_MIN));

    /* ── 클라이맥스 두 손 동시치기 ──
       곡 에너지가 가장 높은 하이라이트 구간에서만, 강한 박자에 왼손·오른손 한 쌍
       (정확히 2노트)을 붙인다. 그 밖의 구간은 예전처럼 한 노트씩이다. */
    var cw = climaxWindow(A, { win: opt.climaxWin, before: opt.climaxBefore, after: opt.climaxAfter, notes: clean });
    var pairN = 0;
    if (cw) {
      var paired = addClimaxPairs(clean, cw, {
        beat: beat, phase: phase,
        minGap: opt.pairGap, maxPairs: opt.pairMax
      });
      pairN = paired.pairs || 0;
      clean = Array.prototype.slice.call(paired);
    }
    /* 클라이맥스 X자 쌍 롱노트 — 보컬 곡의 단발 동시치기 위에 한 쌍 (드럼만 있는 반주 트랙은 롱 노트 없음) */
    var xPairN = 0;
    if (cw && vocal) {
      var xp = addClimaxXLongs(clean, cw, { dur: dur });
      if (xp && xp.xPairs) { clean = Array.prototype.slice.call(xp); xPairN = xp.xPairs; }
    }

    return {
      bpm: A.bpm,
      offset: 0,
      duration: round3(dur),
      difficulty: 'SONG',
      notes: clean,
      vocal: vocal,
      gen: {
        version: 5, seed: opt.seed == null ? 7403 : opt.seed, density: density,
        onsets: onsets.length, vocal: vocal, mode: 'song',
        vocalNps: A.vocalNps || 0, bpm: A.bpm,
        cand: cand.length, picked: picked.length,
        climax: cw ? { t0: cw.t0, t1: cw.t1, peak: cw.peak, pairs: pairN, xPairs: xPairN } : null
      }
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
    version: 5,
    FFT_N: FFT_N, HOP: HOP, BANDS: BANDS,
    FBANDS: FBANDS, VOC_LO: VOC_LO, VOC_HI: VOC_HI, FRM_LO: FRM_LO, FRM_HI: FRM_HI,
    PROFILES: PROFILES, DIFF_ORDER: DIFF_ORDER, SEQ_MIN: SEQ_MIN,
    NAT_LO: NAT_LO, NAT_HI: NAT_HI,
    analyze: analyze,
    analyzeAsync: analyzeAsync,
    generate: generate,
    generatePiano: generatePiano,
    generateDrum: generateDrum,
    estimateKey: estimateKey,
    keyScale: keyScale,
    keyNameOf: keyNameOf,
    snapMidiToKey: snapMidiToKey,
    keyChordMidi: keyChordMidi,
    PIANO_VER: PIANO_VER, PIANO_M_LO: PIANO_M_LO, PIANO_M_HI: PIANO_M_HI,
    generateAll: generateAll,
    makeSequential: makeSequential,
    climaxWindow: climaxWindow,
    addClimaxPairs: addClimaxPairs,
    tempoPrior: tempoPrior,
    makeFFT: makeFFT,
    quantile: quantile,
    _internal: {
      spectral: spectral, pickOnsets: pickOnsets, tempoFromEnv: tempoFromEnv,
      beatPhaseScan: beatPhaseScan, makeSequential: makeSequential,
      climaxWindow: climaxWindow, addClimaxPairs: addClimaxPairs,
      attachSustain: attachSustain, zNorm: zNorm, pctNorm: pctNorm
    }
  };
});
