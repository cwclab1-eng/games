/* =============================================================================
   한판 리듬 — 판정·점수 엔진  engine.js
   -----------------------------------------------------------------------------
   이 파일은 화면(DOM)·소리를 전혀 모른다. 채보(노트 목록)와 시각(초)만 받아
   판정·콤보·점수·라이프를 계산한다. 그래서 브라우저·시험 화면에서 같은 코드를
   그대로 돌려 검증한다.

   ── 채보(chart) 형식 ────────────────────────────────────────────────────────
     {
       id, title, artist, bpm, offset(초), duration(초), difficulty,
       notes: [
         { t:3.20, lane:4, w:2, type:'tap' },
         { t:5.00, lane:3, w:2, type:'long', to:6.20, curve:0 },   // curve: 끝에서 옆으로
         { t:7.00, lane:8, w:2, type:'flick', dir:'left' },
         { t:9.00, lane:0, w:2, type:'critical' }
       ]
     }
     · lane 0~11 (12레인), w 는 **2칸 고정**(2026-12-22). 예전 1~4칸 노트를 불러오면
       제 중심 레인을 유지하도록 lane 을 옮겨 2칸으로 맞춘다(fixedLane).
     · t·to 는 곡 시작 기준 초.
     · 노트 종류: tap(일반) / long(롱·슬라이드) / flick(플릭) / critical(크리티컬).

   ── 판정 ────────────────────────────────────────────────────────────────────
     PERFECT / GREAT / GOOD / BAD / MISS. 창(ms)은 노트 종류마다 다르고
     크리티컬이 가장 엄격하다. BAD·MISS 는 콤보를 끊는다.
     · 싱크(ms)는 app 의 sync 값을 초로 바꿔 run.sync 에 넣는다(양수 = 판정선이 늦게).
   ── 플릭 노트 판정 (2026-12-22 정석호 님 지시) ────────────────────────────────
     플릭 노트는 화살표(dir) 방향으로 실제로 밀었을 때만 상위 판정이 나온다.
       · 정방향으로 밈 (opt.flicked && opt.flickDir === note.dir): 타이밍 판정 그대로
         → PERFECT 구간이면 PERFECT(네온 슬래시), GREAT/GOOD 구간이면 그 판정.
       · 반대 방향으로 밈: MISS (콤보 끊김·라이프 감소, 방향 안내는 앱이 표시).
       · 그냥 탭만 함(밀기 없음 / 이동 부족): PERFECT·GREAT 가 나오지 않고 GOOD 으로 낮춘다.
     판정 이벤트에는 flick: 'ok' | 'tap' | 'wrong' 과 needDir('left'|'right') 가 붙는다.
     한 노트는 정확히 한 번만 판정된다(state 2 로 닫힘).
   ============================================================================= */
(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.RHYTHM_ENGINE = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  var LANES = 12;
  var MIN_W = 2, MAX_W = 2;        /* 2칸 고정 너비 — 1칸은 너무 좁았다(2026-12-22) */
  var RAW_W_MAX = 4;               /* 예전 채보의 최대 폭(1~4칸) — 2칸으로 맞출 때만 읽는다 */
  var TYPES = { tap: 1, long: 1, flick: 1, critical: 1 };
  var ORDER = ['tap', 'long', 'flick', 'critical'];

  /* 판정 창 (ms) — 노트 종류별 */
  var WIN = {
    tap: { perfect: 55, great: 105, good: 155, bad: 215 },
    long: { perfect: 60, great: 110, good: 160, bad: 220 },
    flick: { perfect: 62, great: 115, good: 168, bad: 225 },
    critical: { perfect: 42, great: 82, good: 128, bad: 180 }
  };
  /* 판정 가중치(정확도·점수) */
  var JW = { perfect: 1, great: 0.7, good: 0.4, bad: 0.05, miss: 0 };
  /* 라이프 변화 */
  var LIFE = { perfect: 0.7, great: 0.45, good: 0.2, bad: -2.5, miss: -5.5 };
  var LIFE_MAX = 100;
  /* 롱 노트: 머리 0.55 + 꼬리 0.45 */
  var LONG_HEAD = 0.55, LONG_TAIL = 0.45;
  /* 노트끼리 겹침 허용치
       margin — 두 노트의 시간 창(롱 노트는 [t, to])이 이만큼도 떨어지지 않으면 겹침
       near   — 시간이 이보다 가까운 두 노트는 한 덩어리로 보이므로 레인도 띄운다
       gap    — near 안의 두 노트는 레인 폭 사이에 최소 이만큼 빈 칸을 둔다 */
  var OVERLAP = { margin: 0.12, near: 0.05, gap: 1 };
  /* 동시치기 금지 — 두 노트 시작 최소 간격(초). 이보다 가까우면 뒤 노트를 버린다.
     롱 노트가 [t, to] 로 진행 중일 때 시작하는 노트도 버려, 어떤 순간에도
     판정선에 노트가 하나만 있게 한다(1노트씩 순차 진행). */
  var SEQ_MIN = 0.045;
  /* 플릭(화살표) 노트 최소 간격(초) — 2026-12-22 정석호 님 지시:
     "화살표가 빠르게 여러 개 내려오면 힘든 것 같아. 화살표 연속도 괜찮긴 한데 빠르게 같이는 없게."
     앞 플릭과 이 간격보다 가까운 뒤 플릭은 일반 탭으로 바꾼다(노트 수·자리·시각은 그대로).
     0.75초 = 140BPM 기준 1.75박 — 손가락으로 밀고 다시 대기에 무리 없는 최소 간격. */
  var FLICK_MIN_GAP = 0.75;

  function clamp(v, a, b) { return v < a ? a : (v > b ? b : v); }
  function num(v, d) { return (typeof v === 'number' && isFinite(v)) ? v : d; }
  function win(type, kind) { return (WIN[type] || WIN.tap)[kind]; }

  /* ── 2칸 고정 너비 — 예전 노트(1~4칸)를 2칸으로 맞출 때의 자리 ───────────
     lane 은 [lane, lane+w) 의 왼쪽 끝이고 노트 중심은 lane + w/2 다.
     2칸 노트의 중심은 lane' + 1 이므로 lane' = lane + (w-2)/2 를 반올림한다.
     (w=2 이면 그대로 — 이미 2칸인 채보는 돌려도 자리가 바뀌지 않는다.) */
  function fixedLane(lane, w) {
    return clamp(Math.round(lane + (w - 2) / 2), 0, LANES - MAX_W);
  }
  /* 원본 폭 — 없는 값은 2칸(새 형식), 1~4칸 밖은 잘라 쓴다 */
  function rawWidth(v) {
    return clamp(Math.round(num(v, 2)), 1, RAW_W_MAX);
  }

  /* ── 노트가 차지하는 자리 ─────────────────────────────────────────────────
     레인: [lane, lane+w). 롱 노트는 끝 레인(endLane)까지 곡선으로 미끄러지므로
     그 사이 레인을 모두 지나간다 → [min(lane,endLane), max(lane,endLane)+w).
     시간: 일반 노트는 한 순간 t, 롱 노트는 [t, to]. */
  function laneSpan(n) {
    var lo = n.lane, hi = n.lane + n.w;
    if (n.type === 'long') {
      var el = (n.endLane != null ? n.endLane : n.lane + Math.round(num(n.curve, 0)));
      lo = Math.min(lo, el);
      hi = Math.max(hi, el + n.w);
    }
    return [lo, hi];
  }
  function timeSpan(n) {
    var t = n.t;
    return [t, n.type === 'long' ? Math.max(num(n.to, t), t) : t];
  }

  /* 두 노트가 겹치는가 — 시간 창이 margin 안으로 붙고, 레인 폭이 같은 칸을 쓴다.
     시간이 near 보다 가까우면 레인도 gap 칸은 떨어져야 한다(한 막대처럼 붙는 것 방지). */
  function collide(a, b, opt) {
    opt = opt || OVERLAP;
    var at = timeSpan(a), bt = timeSpan(b);
    /* 시간 창이 margin(0.12초) 이상 떨어져 있으면 겹침이 아니다(경계값은 허용) */
    if (!(at[0] < bt[1] + opt.margin && bt[0] < at[1] + opt.margin)) return false;
    var g = (at[0] <= bt[1] + opt.near && bt[0] <= at[1] + opt.near) ? opt.gap : 0;
    var al = laneSpan(a), bl = laneSpan(b);
    return !(al[1] + g <= bl[0] || bl[1] + g <= al[0]);
  }

  /* 겹침 자리를 빠르게 찾기 위한 레인별 색인 — 레인마다 [a,b] 시간 창 목록 */
  function makeIndex(maxLen) {
    var idx = [];
    for (var L = 0; L < LANES; L++) idx.push([]);
    idx.maxLen = maxLen || 2;
    return idx;
  }
  function maxHoldLen(notes) {
    var m = 2;
    for (var i = 0; i < notes.length; i++) {
      var n = notes[i];
      if (n.type === 'long') m = Math.max(m, (n.to || n.t) - n.t);
    }
    return m;
  }
  function indexAdd(idx, n, lo, hi, ref) {
    var ts = timeSpan(n);
    var e = { a: ts[0], b: ts[1], lo: lo, hi: hi, n: n, ref: ref };
    for (var L = lo; L < hi; L++) idx[L].push(e);
  }
  /* 후보 자리(c)가 이미 놓인 노트와 겹치지 않는가 — skip 이 있으면 그 노트는 무시한다
     (X자 쌍 롱노트는 자기 pair 상대와 중앙에서 겹치는 것이 의도된 모양이다) */
  function indexFree(idx, c, opt, span, skip) {
    var lo = span[0], hi = span[1];
    var t0 = c.t, t1 = c.type === 'long' ? Math.max(num(c.to, c.t), c.t) : c.t;
    /* gap 칸 띄우기 규칙은 '한 칸 옆' 노트까지 봐야 하므로 양옆으로 gap 만큼 더 훑는다 */
    var L0 = Math.max(0, lo - opt.gap), L1 = Math.min(LANES, hi + opt.gap);
    for (var L = L0; L < L1; L++) {
      var list = idx[L];
      for (var k = list.length - 1; k >= 0; k--) {
        var e = list[k];
        if (skip && e.n === skip) continue;
        if (e.a > t1 + opt.margin) continue;             /* 아직 멀리 뒤 */
        if (e.b < t0 - opt.margin - idx.maxLen) break;   /* a 가 앞선 것들은 더 짧다 */
        if (!(e.a < t1 + opt.margin && e.b > t0 - opt.margin)) continue;
        var g = (t0 <= e.b + opt.near && e.a <= t1 + opt.near) ? opt.gap : 0;
        if (!(hi + g <= e.lo || e.hi + g <= lo)) return false;
      }
    }
    return true;
  }

  /* ── 클라이맥스 두 손 동시치기(2노트) ─────────────────────────────────────
     쌍으로 묶인 노트는 같은 pair 키를 갖고, 시작 시각이 같으며, 한쪽은 왼손
     (0~5레인) 다른 쪽은 오른손(6~11레인)에 있다. 두 손가락으로 치기 좋게
     사이를 벌려 두고, 3개 이상이 한 순간에 시작하는 일은 없다. */
  var HALF = LANES / 2;                 /* 6 — 왼손 | 오른손 경계 */

  /* 노트가 어느 손 쪽에 완전히 들어가는가 — 경계를 걸친 노트는 동시치기에 쓰지 않는다 */
  function halfOfLane(lane, w) {
    if (lane + w <= HALF) return 'L';
    if (lane >= HALF) return 'R';
    return '';
  }
  function halfOf(n) { return halfOfLane(n.lane, n.w); }

  /* 두 노트가 '허용된 동시치기 한 쌍'인가 */
  function pairOk(a, b) {
    if (!a || !b || a === b) return false;
    if (a.pair == null || b.pair == null || a.pair !== b.pair) return false;
    if (Math.abs(a.t - b.t) > 1e-6) return false;
    if (a.type === 'long' || b.type === 'long') return false;
    var ha = halfOf(a), hb = halfOf(b);
    if (!ha || !hb || ha === hb) return false;
    return !collide(a, b, OVERLAP);      /* 두 손 자리가 겹치면 동시치기가 아니다 */
  }

  /* 롱 노트의 끝 레인 — endLane 이 없으면 lane + curve */
  function endLaneOf(n) {
    return n.endLane != null ? Math.round(num(n.endLane, n.lane)) : n.lane + Math.round(num(n.curve, 0));
  }
  /* 롱 노트가 시각 t 에 지나가는 왼쪽 레인(소수) — 시작 lane 에서 끝 레인까지 일정하게 미끄러진다.
     [0, LANES - w] 안으로 클램프한다. 판정·연출·중계가 모두 이 함수 하나를 본다. */
  function longLaneAt(n, t) {
    if (!n) return 0;
    if (n.type !== 'long') return n.lane;
    var t0 = n.t, t1 = num(n.to, n.t);
    var end = endLaneOf(n);
    var p = (t1 > t0) ? clamp((t - t0) / (t1 - t0), 0, 1) : 0;
    return clamp(n.lane + (end - n.lane) * p, 0, LANES - MAX_W);
  }
  /* ── X자 쌍 롱노트(2026-12-22 정석호 님 지시 "엑스자로") ──
     같은 pair 로 묶인 두 롱노트가 같은 시각에 시작·종료하며, 한쪽은 왼끝(0~1)→오른끝(9~10),
     다른 쪽은 오른끝(9~10)→왼끝(0~1)로 대각선 물결을 그린다. 둘은 중앙에서만 서로 겹치는
     것이 의도된 X자 모양이라, 겹침·동시치기 검사에서 이 쌍만 예외로 허용한다. */
  var CROSS_EDGE = LANES - 1 - MAX_W;    /* 9 — 왼끝 0~1 · 오른끝 9~10 */
  function crossPairOk(a, b) {
    if (!a || !b || a === b) return false;
    if (a.pair == null || b.pair == null || a.pair !== b.pair) return false;
    if (a.type !== 'long' || b.type !== 'long') return false;
    if (Math.abs(a.t - b.t) > 1e-6) return false;
    if (Math.abs(num(a.to, a.t) - num(b.to, b.t)) > 1e-6) return false;
    var ae = endLaneOf(a), be = endLaneOf(b);
    var aLR = a.lane <= 1 && ae >= CROSS_EDGE, bRL = b.lane >= CROSS_EDGE && be <= 1;
    var aRL = a.lane >= CROSS_EDGE && ae <= 1, bLR = b.lane <= 1 && be >= CROSS_EDGE;
    return (aLR && bRL) || (aRL && bLR);
  }
  /* X자 쌍 롱노트 목록 — [{ pair, t, to, a, b }] (검사·관리자·중계 확인용) */
  function crossPairList(notes) {
    var byKey = {}, i, n, list = [], k, g;
    for (i = 0; i < (notes || []).length; i++) {
      n = notes[i];
      if (!n || n.pair == null || n.type !== 'long' || !isFinite(n.t)) continue;
      (byKey[n.pair] = byKey[n.pair] || []).push(n);
    }
    for (k in byKey) {
      g = byKey[k];
      if (g.length !== 2 || !crossPairOk(g[0], g[1])) continue;
      var a = g[0].lane <= 1 ? g[0] : g[1], b = a === g[0] ? g[1] : g[0];
      list.push({ pair: g[0].pair, t: Math.round(g[0].t * 1000) / 1000, to: Math.round(num(g[0].to, g[0].t) * 1000) / 1000, a: a, b: b });
    }
    list.sort(function (x, y) { return x.t - y.t; });
    return list;
  }

  /* ── 겹침 정리(sanitize) ───────────────────────────────────────────────────
     채보의 노트를 앞에서부터 놓아 가며, 이미 놓은 노트와 레인 폭이 겹치면
     가까운 빈 레인으로 비켜 준다. 12레인 어디에도 자리가 없으면 그 노트를 버린다.
     같은 입력이면 언제나 같은 결과가 나오고, 한 번 정리한 채보는 다시 돌려도 그대로다. */
  function sanitizeNotes(notes, opt) {
    opt = Object.assign({}, OVERLAP, opt || {});
    var src = [];
    for (var i = 0; i < (notes || []).length; i++) {
      var raw = notes[i];
      if (!raw || typeof raw !== 'object') continue;
      /* 2칸 고정 너비 — 원래 폭(w칸)의 중심을 유지하도록 레인을 옮겨 2칸으로 맞춘다 */
      var rawW = rawWidth(raw.w);
      var rawLane = clamp(Math.round(num(raw.lane, 0)), 0, LANES - rawW);
      var o = { t: raw.t, lane: fixedLane(rawLane, rawW), w: 2, type: TYPES[raw.type] ? raw.type : 'tap' };    /* w = MIN_W = MAX_W = 2 */
      if (!isFinite(o.t)) continue;
      if (raw.to != null) o.to = raw.to;
      if (o.type === 'long') {
        /* 롱 노트 끝 레인도 같은 규칙으로 2칸 폭 자리로 옮긴다 */
        var rawEnd = raw.endLane != null ? Math.round(num(raw.endLane, rawLane))
          : rawLane + Math.round(num(raw.curve, 0));
        rawEnd = clamp(rawEnd, 0, LANES - rawW);
        o.endLane = fixedLane(rawEnd, rawW);
        o.curve = o.endLane - o.lane;
      }
      if (raw.dir != null) o.dir = raw.dir;
      /* 클라이맥스 동시치기 쌍 표시 */
      if (raw.pair != null && (typeof raw.pair === 'number' || typeof raw.pair === 'string')) o.pair = raw.pair;
      /* 🎹 건반 피아노음 MIDI(m) — 정리하면서 레인이 옮겨져도 음높이는 그대로 간직한다 */
      if (raw.m != null && isFinite(+raw.m)) o.m = Math.round(+raw.m);
      if (o.type === 'long' && !(num(o.to, o.t) > o.t + 0.06)) {
        o.type = 'tap';
        delete o.curve; delete o.endLane;
      }
      o._i = i;
      src.push(o);
    }
    /* 시간 순(같은 시각이면 원래 순서) — 레인으로 다시 정렬하지 않는다.
       그래야 한 번 정리한 채보를 또 정리해도 같은 결과가 나온다. */
    src.sort(function (a, b) { return a.t - b.t || a._i - b._i; });

    var idx = makeIndex(maxHoldLen(src));
    var out = [], moved = 0, dropped = 0;
    var seqMin = (opt.seqMin == null ? SEQ_MIN : opt.seqMin);
    var lastStart = -1e9, holdUntil = -1e9;
    var lastPlaced = null, pairSeen = {};
    var allowPairs = opt.pairs !== false;      /* 클라이맥스 2노트 동시치기 허용(기본) */
    /* 플릭 최소 간격 — 실제로 놓인(버려지지 않은) 플릭끼리만 잰다 */
    var flickMin = (opt.flickMin == null ? FLICK_MIN_GAP : num(opt.flickMin, FLICK_MIN_GAP));
    var lastFlickT = -1e9, flickToTap = 0;
    for (i = 0; i < src.length; i++) {
      var n = src[i];
      /* ── 동시치기 ──
         직전 노트와 45ms 안이거나 앞 롱 노트가 진행 중이면 버린다.
         단, 클라이맥스에서 짝지어진 두 번째 노트(pair) 한 개만 같은 시각에 허용한다. */
      var twin = false;
      if (allowPairs && n.pair != null && lastPlaced && (pairSeen[n.pair] || 0) === 1 &&
        lastPlaced.pair === n.pair && Math.abs(n.t - lastPlaced.t) <= 1e-6 &&
        n.type !== 'long' && lastPlaced.type !== 'long' && n.t >= holdUntil - 1e-9) twin = true;
      /* X자 쌍 롱노트의 두 번째 — 같은 pair·같은 시작/종료 시각·0↔10 반대 대각선.
         앞 롱노트가 holdUntil 을 채워 두었어도, 자기 상대와만 중앙에서 겹치는 것이라 함께 놓는다. */
      var crossTwin = false;
      if (!twin && allowPairs && n.pair != null && lastPlaced && (pairSeen[n.pair] || 0) === 1 &&
        lastPlaced.pair === n.pair && Math.abs(n.t - lastPlaced.t) <= 1e-6 &&
        crossPairOk(lastPlaced, n)) crossTwin = true;
      if (!twin && !crossTwin && n.t - lastStart < seqMin - 1e-9) { dropped++; continue; }
      if (!crossTwin && n.t < holdUntil - 1e-9) { dropped++; continue; }
      var twinHalf = twin ? (halfOf(lastPlaced) === 'L' ? 'R' : 'L') : '';
      var w = n.w, baseLane = n.lane, baseEnd = baseLane;
      if (n.type === 'long') {
        baseEnd = (n.endLane != null ? Math.round(num(n.endLane, baseLane)) : baseLane + Math.round(num(n.curve, 0)));
        baseEnd = clamp(baseEnd, 0, LANES - w);
      }
      var placed = -1, endAt = baseEnd, usedCurve = 0;
      var curveOpts = [0];
      if (n.type === 'long') {
        usedCurve = baseEnd - baseLane;
        /* X자 쌍은 대각선 그대로만 — 모양을 직선으로 바꾸지 않는다 */
        curveOpts = usedCurve ? (crossTwin ? [usedCurve] : [usedCurve, 0]) : [0];
      }
      for (var ci = 0; ci < curveOpts.length && placed < 0; ci++) {
        var cv = curveOpts[ci];
        for (var k = 0; k < LANES && placed < 0; k++) {
          var d = k === 0 ? 0 : (k % 2 ? Math.ceil(k / 2) : -k / 2);
          var lane = baseLane + d, endLane = lane + cv;
          if (lane < 0 || lane + w > LANES) continue;
          if (n.type === 'long' && (endLane < 0 || endLane + w > LANES)) continue;
          /* 동시치기 짝은 반드시 반대편 손 자리로 — 같은 손에 두 개가 오면 안 된다 */
          if (twinHalf && halfOfLane(lane, w) !== twinHalf) continue;
          var cand = { t: n.t, lane: lane, w: w, type: n.type, to: n.to, endLane: endLane };
          if (indexFree(idx, cand, opt, laneSpan(cand), crossTwin ? lastPlaced : null)) {
            placed = lane; endAt = endLane; usedCurve = cv;
          }
        }
      }
      if (placed < 0) { dropped++; continue; }
      if (placed !== baseLane || (n.type === 'long' && (endAt - placed) !== (baseEnd - baseLane))) moved++;
      /* 플릭 최소 간격 — 앞 플릭과 너무 가까운 뒤 플릭은 일반 탭으로 바꾼다(방향 표시도 지운다) */
      var ktype = n.type;
      if (n.type === 'flick') {
        if (n.t - lastFlickT < flickMin - 1e-9) { ktype = 'tap'; flickToTap++; }
        else lastFlickT = n.t;
      }
      var keep = { t: n.t, lane: placed, w: w, type: ktype };
      if (n.type === 'long') {
        keep.to = n.to;
        keep.curve = endAt - placed;
        keep.endLane = endAt;
      }
      if (ktype === 'flick' && n.dir) keep.dir = n.dir;
      if (n.pair != null) keep.pair = n.pair;
      if (n.m != null) keep.m = n.m;
      indexAdd(idx, keep, laneSpan(keep)[0], laneSpan(keep)[1]);
      lastStart = n.t;
      if (n.type === 'long') holdUntil = Math.max(holdUntil, num(n.to, n.t));
      if (keep.pair != null) pairSeen[keep.pair] = (pairSeen[keep.pair] || 0) + 1;
      lastPlaced = keep;
      out.push(keep);
    }
    /* 짝이 사라진 노트(한쪽이 버려짐)는 pair 표시를 지운다 — pair 는 언제나 둘 */
    for (i = 0; i < out.length; i++) {
      if (out[i].pair != null && (pairSeen[out[i].pair] || 0) < 2) delete out[i].pair;
    }
    out.moved = moved;
    out.dropped = dropped;
    out.pairs = pairList(out).length;
    out.flickToTap = flickToTap;
    return out;
  }

  /* 플릭 노트 사이 최소 간격(초) — 시간 순 두 플릭 사이 거리의 최솟값(플릭 2개 미만이면 Infinity) */
  function minFlickGap(notes) {
    var list = (notes || []).filter(function (n) { return n && n.type === 'flick' && isFinite(n.t); });
    list.sort(function (a, b) { return a.t - b.t; });
    var m = Infinity;
    for (var i = 1; i < list.length; i++) m = Math.min(m, list[i].t - list[i - 1].t);
    return m;
  }
  /* 최소 간격을 어기는 이웃 플릭 쌍 — [{ dt }] (검사·관리자 표시용) */
  function flickViolations(notes, minGap) {
    var g = (minGap == null ? FLICK_MIN_GAP : num(minGap, FLICK_MIN_GAP));
    var list = (notes || []).filter(function (n) { return n && n.type === 'flick' && isFinite(n.t); });
    list.sort(function (a, b) { return a.t - b.t; });
    var bad = [];
    for (var i = 1; i < list.length; i++) {
      var dt = list[i].t - list[i - 1].t;
      if (dt < g - 1e-9) bad.push({ dt: Math.round(dt * 1000) / 1000, t: list[i].t });
    }
    return bad;
  }

  /* 이 채보의 동시치기 쌍 목록 — [{ pair, t, a, b, hands }] (검사·관리자 표시용) */
  function pairList(notes) {
    var byKey = {}, i, n, list = [], k, g;
    for (i = 0; i < (notes || []).length; i++) {
      n = notes[i];
      if (!n || n.pair == null || !isFinite(n.t)) continue;
      (byKey[n.pair] = byKey[n.pair] || []).push(n);
    }
    for (k in byKey) {
      g = byKey[k];
      if (g.length !== 2 || !pairOk(g[0], g[1])) continue;
      var a = halfOf(g[0]) === 'L' ? g[0] : g[1], b = a === g[0] ? g[1] : g[0];
      list.push({ pair: g[0].pair, t: Math.round(g[0].t * 1000) / 1000, a: a, b: b, hands: 'L→R' });
    }
    list.sort(function (x, y) { return x.t - y.t; });
    return list;
  }

  /* 동시 시작 규칙 위반 — 3개 이상, 같은 손 두 개·룱 노트 겹침, 짝 없는 pair */
  function simulViolations(notes) {
    var arr = (notes || []).filter(function (n) { return n && isFinite(n.t); });
    var order = arr.slice().sort(function (a, b) { return a.t - b.t; });
    var bad = [], i, j, k, cnt = {};
    for (i = 0; i < arr.length; i++) {
      if (arr[i].pair != null) cnt[arr[i].pair] = (cnt[arr[i].pair] || 0) + 1;
    }
    for (k in cnt) if (cnt[k] < 2) bad.push('짝 없는 pair ' + k);
    for (i = 0; i < order.length; i = j) {
      j = i + 1;
      while (j < order.length && Math.abs(order[j].t - order[i].t) <= 1e-6) j++;
      var grp = order.slice(i, j);
      var tt = Math.round(order[i].t * 1000) / 1000;
      if (grp.length > 2) bad.push('동시 ' + grp.length + '개 @' + tt);
      else if (grp.length === 2 && !pairOk(grp[0], grp[1]) && !crossPairOk(grp[0], grp[1])) bad.push('허용되지 않은 동시 @' + tt);
    }
    return bad;
  }

  /* 겹치는 노트 찾기 — 관리자·검사용. [{ i, j, dt, a, b }] */
  function findOverlaps(notes, opt) {
    opt = Object.assign({}, OVERLAP, opt || {});
    var list = (notes || []).filter(function (n) { return n && isFinite(n.t); });
    var order = list.slice().sort(function (a, b) { return a.t - b.t; });
    var idx = makeIndex(maxHoldLen(order));
    var pairs = [], seen = {};
    for (var i = 0; i < order.length; i++) {
      var n = order[i];
      var span = laneSpan(n), ts = timeSpan(n);
      var L0 = Math.max(0, span[0] - opt.gap), L1 = Math.min(LANES, span[1] + opt.gap);
      for (var L = L0; L < L1; L++) {
        var arr = idx[L];
        for (var k = arr.length - 1; k >= 0; k--) {
          var e = arr[k];
          if (e.a > ts[1] + opt.margin) continue;
          if (e.b < ts[0] - opt.margin - idx.maxLen) break;
          var key = e.ref + ':' + i;
          if (seen[key]) continue;
          if (collide(e.n, n, opt)) {
            /* X자 쌍 롱노트가 중앙에서 서로 겹치는 것은 의도된 모양 — 겹침으로 세지 않는다 */
            if (crossPairOk(e.n, n)) continue;
            seen[key] = 1;
            var a = timeSpan(e.n), b = timeSpan(n);
            pairs.push({ i: e.ref, j: i, dt: Math.round(Math.max(b[0] - a[1], a[0] - b[1]) * 1000) / 1000, a: e.n, b: n });
          }
        }
      }
      indexAdd(idx, n, span[0], span[1], i);
    }
    return pairs;
  }

  function normalizeChart(chart, opt) {
    opt = opt || {};
    var c = chart || {};
    var out = {
      id: String(c.id || 'chart'),
      title: String(c.title || '제목 없음'),
      artist: String(c.artist || ''),
      bpm: clamp(num(c.bpm, 120), 30, 320),
      offset: clamp(num(c.offset, 0), -30, 30),
      phase: num(c.phase, 0),
      duration: Math.max(1, num(c.duration, 0)),
      difficulty: String(c.difficulty || 'NORMAL').toUpperCase(),
      level: clamp(Math.round(num(c.level, 1)), 1, 40),
      laneCount: LANES,
      notes: []
    };
    /* 생성 정보(gen)·보컬 여부·에디터 수정 표시는 그대로 옴긴다 — 예전/새 채보 판별에 쓴다 */
    if (c.gen && typeof c.gen === 'object') out.gen = c.gen;
    if (c.vocal != null) out.vocal = !!c.vocal;
    if (c.edited) out.edited = true;
    /* 🎹 건반 채보 메타 — 조성(key) · 피아노음 버전(pianoVer). 노트의 m(MIDI)도 그대로 옴긴다 */
    if (c.key && typeof c.key === 'object' && c.key.root != null && c.key.mode) {
      out.key = { root: ((Math.round(+c.key.root) % 12) + 12) % 12, mode: c.key.mode === 'minor' ? 'minor' : 'major' };
      if (c.key.name != null) out.key.name = String(c.key.name);
      if (c.key.confidence != null && isFinite(+c.key.confidence)) out.key.confidence = +c.key.confidence;
    }
    if (c.pianoVer != null && isFinite(+c.pianoVer)) out.pianoVer = +c.pianoVer;
    var src = Array.isArray(c.notes) ? c.notes : [];
    var list = [], i, n;
    for (i = 0; i < src.length; i++) {
      n = src[i];
      if (!n || typeof n !== 'object') continue;
      var t = num(n.t, NaN);
      if (!isFinite(t) || t < 0) continue;
      var type = TYPES[n.type] ? n.type : 'tap';
      /* 2칸 고정 너비 — 원래 폭(w칸)의 중심 레인을 유지하며 2칸으로 맞춘다 */
      var rawW = rawWidth(n.w);
      var rawLane = clamp(Math.round(num(n.lane, 0)), 0, LANES - rawW);
      var w = 2;
      var lane = fixedLane(rawLane, rawW);
      var o = { t: t, lane: lane, w: w, type: type };
      if (type === 'long') {
        var to = num(n.to, t + 0.5);
        if (!(to > t + 0.06)) { o.type = 'tap'; to = 0; }
        else {
          /* 끝이 곡 밖으로 나가지 않게, 최소 길이 0.1초 */
          if (out.duration > 0) to = Math.min(to, out.duration);
          if (to <= t + 0.06) { o.type = 'tap'; to = 0; }
          else {
            o.to = to;
            var rawCurve = n.curve != null ? Math.round(num(n.curve, 0))
              : (n.endLane != null ? Math.round(num(n.endLane, rawLane)) - rawLane : 0);
            /* 2026-12-22 — 롱노트 물결 확대: 끝에서 끝까지(±10칸)까지 허용 */
            rawCurve = clamp(rawCurve, -(LANES - rawW), LANES - rawW);
            var rawEnd = clamp(rawLane + rawCurve, 0, LANES - rawW);
            var endLane = fixedLane(rawEnd, rawW);
            o.curve = endLane - lane;
            o.endLane = endLane;
          }
        }
      }
      if (o.type === 'flick') o.dir = (n.dir === 'left' || n.dir === 'right') ? n.dir : 'right';
      /* 클라이맥스 동시치기 쌍 표시는 그대로 옮긴다(정리 단계에서 재검사) */
      if (n.pair != null && (typeof n.pair === 'number' || typeof n.pair === 'string')) o.pair = n.pair;
      /* 🎹 건반 피아노음 MIDI(m) — 정수 MIDI 음번호만 보존 */
      if (n.m != null && isFinite(+n.m)) o.m = Math.round(+n.m);
      list.push(o);
    }
    /* 시간 순으로 정렬(같은 시각이면 들어온 순서 유지 — 정리 결과가 매번 같게) */
    list.sort(function (a, b) { return a.t - b.t; });

    /* 같은 시각·같은 레인·같은 폭은 하나만 남긴다 */
    var dedup = [];
    var seen = {};
    for (i = 0; i < list.length; i++) {
      n = list[i];
      var key = Math.round(n.t * 100) + ':' + n.lane + ':' + n.w + ':' + n.type;
      if (seen[key]) continue;
      seen[key] = 1;
      dedup.push(n);
    }
    /* 롱 노트가 다음 노트 위로 뻗지 않게 그 앞에서 끊는다(같은 레인 폭·곡선 경로)
       — 이제는 아래 sanitize 가 뒤 노트를 빈 레인으로 옮기므로 자르지 않는다. */
    /* 레인 폭·곡선 경로가 겹치는 노트 정리 — 옮기거나 버린다 */
    var kept = sanitizeNotes(dedup);
    out.notes = kept;
    if (!(out.duration > 0)) {
      var end2 = 0;
      for (i = 0; i < kept.length; i++) end2 = Math.max(end2, kept[i].to || kept[i].t);
      out.duration = end2 + 2;
    }
    return out;
  }

  /* 잘못된 점을 사람이 읽을 수 있게 돌려준다(시험용) */
  function validateChart(chart) {
    var errors = [];
    var c = chart || {};
    if (!Array.isArray(c.notes)) errors.push('notes 배열이 없습니다');
    else {
      var notes = c.notes, lastT = -1;
      for (var i = 0; i < notes.length; i++) {
        var n = notes[i] || {};
        if (!TYPES[n.type]) errors.push(i + ': 알 수 없는 종류 ' + n.type);
        if (!(n.t >= 0) || !isFinite(n.t)) errors.push(i + ': 시각이 잘못됨');
        if (n.t < lastT - 1e-6) errors.push(i + ': 시간 순서가 뒤집힘');
        lastT = Math.max(lastT, n.t);
        if (!(n.lane >= 0 && n.lane <= LANES - 1)) errors.push(i + ': 레인 범위 밖 ' + n.lane);
        if (!(n.w >= MIN_W && n.w <= MAX_W)) errors.push(i + ': 2칸 고정 너비가 아님 ' + n.w);
        if (n.lane + n.w > LANES) errors.push(i + ': 레인+폭이 12를 넘음');
        if (n.type === 'long') {
          if (!(n.to > n.t)) errors.push(i + ': 롱 노트 끝이 시작보다 앞');
          var el = clamp(n.lane + Math.round(n.curve || 0), 0, LANES - n.w);
          if (el + n.w > LANES) errors.push(i + ': 롱 노트 끝 레인 범위 밖');
        }
      }
      /* 동시 시작은 클라이맥스 두 손 동시치기(정확히 2노트)만 허용한다 */
      var sim = simulViolations(notes);
      for (var s = 0; s < sim.length && s < 6; s++) errors.push('동시치기: ' + sim[s]);
    }
    return { ok: errors.length === 0, errors: errors, chart: chart };
  }

  /* ── 채보 통계 ─────────────────────────────────────────────────────────── */
  function chartStats(chart) {
    var notes = (chart && chart.notes) || [];
    var st = { total: notes.length, tap: 0, long: 0, flick: 0, critical: 0, maxCombo: notes.length, nps: 0 };
    var end = 0;
    for (var i = 0; i < notes.length; i++) {
      var n = notes[i];
      st[n.type] = (st[n.type] || 0) + 1;
      end = Math.max(end, n.to || n.t);
    }
    var dur = (chart && chart.duration) || end;
    st.nps = dur > 1 ? notes.length / dur : 0;
    return st;
  }

  /* ── 곡 자체 난이도(LV) ─────────────────────────────────────────────────
     v5 부터는 난이도 8단계가 없다. 곡 하나에 LV 하나다.
     곡의 실제 빠르기(BPM) + 보컬 음절 밀도 + 채보 밀도로 매긴다:
       · 느린 발라드(120 BPM 안팎) → LV 12~16
       · 보통(130~145)            → LV 20~28
       · 빠른 곡(150~170+)        → LV 30~38
     빠른 곡은 보컬 음절만 그대로 따라가도 그 자체로 어렵기 때문에, 노트를
     억지로 늘리지 않고도 높은 LV 가 자연스럽게 나온다. */
  function estimateLevel(chart, difficulty) {
    /* 두 번째 인자로 { bpm, vocalNps } 를 받는다(예전 문자열 난이도도 받아 둔다) */
    var opt = (difficulty && typeof difficulty === 'object') ? difficulty : {};
    var notes = (chart && chart.notes) || [];
    var st = chartStats(chart);
    var end = 0, i;
    for (i = 0; i < notes.length; i++) end = Math.max(end, notes[i].to || notes[i].t);
    var dur = num(chart && chart.duration, 0) || end || 1;
    var bpm = num(opt.bpm, num(chart && chart.bpm, 120));
    var vocalNps = num(opt.vocalNps, 0);
    var nps = st.total / Math.max(1, dur);
    var lv = 10 + (bpm - 120) * 0.50;
    if (vocalNps > 0) lv += clamp((vocalNps - 2.5) * 1.6, -3, 4);
    lv += clamp((nps - 3.0) * 1.6, -2.5, 6);
    if (st.total) lv += (st.flick / st.total) * 4;
    return clamp(Math.round(lv), 1, 40);
  }

  /* ── 판(run) ─────────────────────────────────────────────────────────────
     createRun(chart, {syncMs, fail, autoplay}) */
  function createRun(chart, opt) {
    opt = opt || {};
    var c = chart.__normalized ? chart : normalizeChart(chart);
    c.__normalized = true;
    var notes = c.notes;
    var run = {
      chart: c,
      notes: notes,
      total: notes.length,
      time: 0,
      sync: num(opt.syncMs, 0) / 1000,
      autoplay: !!opt.autoplay,
      fail: opt.fail !== false,
      state: new Uint8Array(notes.length),        /* 0 대기 / 1 롱 진행 / 2 완료 */
      laneIndex: [],
      events: [],
      combo: 0, maxCombo: 0, breaks: 0,
      counts: { perfect: 0, great: 0, good: 0, bad: 0, miss: 0 },
      life: LIFE_MAX,
      failed: false,
      ended: false,
      accSum: 0, scoreSum: 0, unitSum: 0, maxScoreSum: 1,
      judgedUnits: 0,
      result: null
    };
    var i, L;
    for (L = 0; L < LANES; L++) run.laneIndex.push([]);
    for (i = 0; i < notes.length; i++) {
      noteUnit(notes[i]);
      for (L = notes[i].lane; L < notes[i].lane + notes[i].w; L++) run.laneIndex[L].push(i);
      run.unitSum += 1;
    }
    /* 노트 머리/꼬리 무게를 미리 붙여 둔다 */
    function noteUnit(n) {
      if (n.type === 'long') { n._hw = LONG_HEAD; n._tw = LONG_TAIL; }
      else { n._hw = 1; n._tw = 0; }
    }
    /* 만점 기준 — 모두 PERFECT 으로 끝까지 쳤을 때의 점수 합.
       (콤보 보너스는 콤보 50에서 멈추므로 채보마다 만점이 1,000,000 이 된다) */
    var k = 0, mx = 0;
    for (i = 0; i < notes.length; i++) {
      var nn = notes[i];
      k += 1; mx += nn._hw * (1 + 0.10 * Math.min(k, 50) / 50);
      if (nn.type === 'long') { k += 1; mx += nn._tw * (1 + 0.10 * Math.min(k, 50) / 50); }
    }
    run.maxScoreSum = Math.max(1e-6, mx);
    return run;
  }

  /* 한 판정을 점수·콤보·라이프에 반영 */
  function applyJudge(run, noteIdx, judge, weight, ev, lane, tail, extra) {
    var c = run.counts;
    /* 롱 노트 꼬리는 점수·콤보에만 반영하고 노트 수 집계에는 넣지 않는다
       (PERFECT+GREAT+GOOD+BAD+MISS 합계 = 노트 수) */
    if (!tail) c[judge] = (c[judge] || 0) + 1;
    if (judge === 'bad' || judge === 'miss') {
      run.combo = 0;
      run.breaks += 1;
    } else {
      run.combo += 1;
      if (run.combo > run.maxCombo) run.maxCombo = run.combo;
      if (run.life > 0) run.life = Math.min(LIFE_MAX, run.life + LIFE[judge] * (tail ? 0.5 : 1));
    }
    if (judge === 'bad' || judge === 'miss') {
      run.life = Math.max(0, run.life + LIFE[judge] * (tail ? 0.7 : 1));
    }
    var jw = JW[judge];
    var comboFactor = 1 + 0.10 * Math.min(run.combo, 50) / 50;
    run.accSum += weight * jw;
    run.scoreSum += weight * jw * comboFactor;
    run.judgedUnits += 1;
    if (ev) {
      var e0 = {
        kind: 'judge', note: noteIdx, judge: judge, lane: lane,
        t: run.time, tail: !!tail,
        note2: run.notes[noteIdx]
      };
      if (extra) for (var ek in extra) e0[ek] = extra[ek];
      ev.push(e0);
    }
    if (run.fail && run.life <= 0 && !run.failed) {
      run.failed = true;
      if (ev) ev.push({ kind: 'fail', t: run.time });
    }
  }

  function judgeFor(type, deltaMs) {
    var d = Math.abs(deltaMs);
    var w = WIN[type] || WIN.tap;
    if (d <= w.perfect) return 'perfect';
    if (d <= w.great) return 'great';
    if (d <= w.good) return 'good';
    if (d <= w.bad) return 'bad';
    return 'miss';
  }

  function missNote(run, i, ev) {
    var n = run.notes[i];
    if (run.state[i] === 2) return;
    run.state[i] = 2;
    applyJudge(run, i, 'miss', n._hw, ev, n.lane, false);
    if (n.type === 'long' && n._tw) {
      applyJudge(run, i, 'miss', n._tw, ev, n.lane, true);
    }
  }

  /* ── 입력: 한 레인을 눌렀다 ─────────────────────────────────────────────
     now(초), lane(0~11). opt.flicked / opt.dir 는 플릭 감지 결과.
     돌려주는 값 {hit:bool, idx, judge, delta, type} */
  function hit(run, lane, now, opt) {
    opt = opt || {};
    lane = clamp(Math.round(lane), 0, LANES - 1);
    var list = run.laneIndex[lane] || [];
    var best = -1, bestAbs = 1e9, bestDelta = 0;
    for (var k = 0; k < list.length; k++) {
      var i = list[k];
      if (run.state[i] !== 0) continue;
      var n = run.notes[i];
      var t = n.t + run.sync;
      var delta = (now - t) * 1000;
      var w = win(n.type, 'bad');
      if (delta < -w || delta > w) continue;
      /* 이미 지나간 노트는 update 가 놓친 것 — 여기서 집지 않는다 */
      var a = Math.abs(delta);
      if (a < bestAbs) { bestAbs = a; best = i; bestDelta = delta; }
    }
    if (best < 0) return { hit: false, idx: -1, judge: 'none', delta: 0 };
    return resolveHit(run, best, bestDelta, opt);
  }

  /* 손가락 위치 보정 — 터치한 곳(레인 좌표는 소수)에서 좌우 ±fuzzy 레인 안의
     '지금 판정 창에 들어온' 미처리 노트 중 가장 자연스러운 하나를 집는다.
     노트는 2칸 고정 폭이라 [lane, lane+2) 안이면 거리 0 — 그 밖은 레인 거리만큼
     약해진다. 손가락이 살짝 빗나가도(한 칸 이내) 맞고, 정확히 누른 레인은 우선한다.
     점수 = |시간 오차| + 레인 거리 × LANE_PENALTY(ms) — 시간이 훨씬 가까운 쪽이 이긴다. */
  var LANE_PENALTY = 42;
  /* 손가락 위치 보정 후보 찾기 — 상태를 바꾸지 않고 가장 잘 맞는 노트만 고른다 */
  function findHitAt(run, laneFloat, now, opt) {
    opt = opt || {};
    var fuzzy = opt.fuzzy == null ? 1.0 : clamp(+opt.fuzzy, 0, 3);
    var pos = clamp(+laneFloat, -0.5, LANES - 0.5);
    var base = clamp(Math.round(pos), 0, LANES - 1);
    var lo = clamp(Math.floor(pos - fuzzy), 0, LANES - 1);
    var hi = clamp(Math.ceil(pos + fuzzy), 0, LANES - 1);
    var best = -1, bestScore = 1e9, bestDelta = 0, bestLane = base;
    var only = (opt.onlyIdx == null) ? -1 : (opt.onlyIdx | 0);
    function consider(i) {
      var n = run.notes[i];
      /* 롱노트는 머리 시각이 지나면 곡선을 따라 레인이 움직인다 — 지금 시각의 레인을 본다 */
      var laneNow = (n.type === 'long') ? longLaneAt(n, now - run.sync) : n.lane;
      /* 노트가 차지한 레인 폭 안이면 거리 0 */
      var d = 0;
      if (pos < laneNow) d = laneNow - pos;
      else if (pos >= laneNow + n.w) d = pos - (laneNow + n.w);
      else d = 0;
      if (d > fuzzy) return;
      var delta = (now - (n.t + run.sync)) * 1000;
      var w = win(n.type, 'bad');
      if (delta < -w || delta > w) return;
      var score = Math.abs(delta) + d * LANE_PENALTY;
      if (score < bestScore) { bestScore = score; best = i; bestDelta = delta; bestLane = clamp(Math.floor(pos), 0, LANES - 1); }
    }
    for (var lane = lo; lane <= hi; lane++) {
      var list = run.laneIndex[lane] || [];
      for (var k = 0; k < list.length; k++) {
        var i = list[k];
        if (run.state[i] !== 0) continue;
        if (only >= 0 && i !== only) continue;
        consider(i);
      }
    }
    /* 입력한 자리가 머리 레인 색인 밖일 수 있는 움직이는 롱노트 — 전체에서 한 번 더 살핀다 */
    for (var q = 0; q < run.notes.length; q++) {
      if (run.notes[q].type !== 'long' || run.state[q] !== 0) continue;
      if (only >= 0 && q !== only) continue;
      var ln = run.notes[q];
      var lnNow = longLaneAt(ln, now - run.sync);
      if (pos < lnNow - fuzzy || pos > lnNow + ln.w + fuzzy) continue;
      consider(q);
    }
    return { best: best, delta: bestDelta };
  }
  function hitAt(run, laneFloat, now, opt) {
    opt = opt || {};
    var f = findHitAt(run, laneFloat, now, opt);
    if (f.best < 0) return { hit: false, idx: -1, delta: 0, judge: 'none' };
    return resolveHit(run, f.best, f.delta, opt);
  }
  /* 판정 전에 '지금 누른 곳에 어떤 노트가 있나'만 본다 — 플릭이면 누른 순간 바로
     판정하지 않고 손가락이 방향대로 밀릴 때까지 기다리기 위해서(hitAt 과 같은 고르기). */
  function peekHitAt(run, laneFloat, now, opt) {
    opt = opt || {};
    var f = findHitAt(run, laneFloat, now, opt);
    if (f.best < 0) return { hit: false, idx: -1, judge: 'none', delta: 0, type: '', dir: null, lane: 0, w: 2 };
    var n = run.notes[f.best];
    return {
      hit: true, idx: f.best, judge: 'none', delta: f.delta, type: n.type,
      dir: n.dir === 'left' ? 'left' : (n.dir === 'right' ? 'right' : null), lane: n.lane, w: n.w
    };
  }

  /* 키보드 ←/→ — 지금 판정 창 안의 가장 가까운 플릭 노트 하나를 그 방향으로 민다 */
  function hitFlick(run, now, dir) {
    var fdir = dir === 'left' ? 'left' : 'right';
    var notes = run.notes, best = -1, bestAbs = 1e9, bestDelta = 0;
    for (var i = 0; i < notes.length; i++) {
      if (run.state[i] !== 0) continue;
      var n = notes[i];
      if (n.type !== 'flick') continue;
      var delta = (now - (n.t + run.sync)) * 1000;
      var w = win('flick', 'bad');
      if (delta < -w || delta > w) continue;
      var a = Math.abs(delta);
      if (a < bestAbs) { bestAbs = a; best = i; bestDelta = delta; }
    }
    if (best < 0) return { hit: false, idx: -1, judge: 'none', delta: 0, type: '' };
    return resolveHit(run, best, bestDelta, { flicked: true, flickDir: fdir });
  }

  /* 판정 확정 — 일반 노트는 즉시 끝, 롱 노트는 머리만 처리하고 잡고 있게 한다 */
  function resolveHit(run, best, bestDelta, opt) {
    opt = opt || {};
    var note = run.notes[best];
    var judge = judgeFor(note.type, bestDelta);
    if (note.type === 'long') {
      if (judge === 'miss') return { hit: false, idx: -1, judge: 'none', delta: 0 };
      run.state[best] = 1;
      applyJudge(run, best, judge, note._hw, run.events, note.lane, false);
      return { hit: true, idx: best, judge: judge, delta: bestDelta, type: note.type, head: true };
    }
    run.state[best] = 2;               /* 한 노트는 정확히 한 번만 판정된다 */
    var j = judge;
    var fk = null, needDir = null;
    if (note.type === 'flick') {
      needDir = (note.dir === 'left') ? 'left' : 'right';
      var got = opt.flicked ? (opt.flickDir === 'left' || opt.flickDir === 'right' ? opt.flickDir : null) : null;
      if (!got) {
        /* 그냥 탭 — 방향 이동이 없거나 모자라다. PERFECT·GREAT 불가, GOOD 이 상한 */
        fk = 'tap';
        if (j === 'perfect' || j === 'great') j = 'good';
      } else if (got !== needDir) {
        /* 반대 방향으로 밈 — MISS */
        fk = 'wrong';
        j = 'miss';
      } else {
        fk = 'ok';                     /* 정방향 — 타이밍 판정 그대로(PERFECT 구간이면 PERFECT) */
      }
    }
    var extra = fk ? { flick: fk, needDir: needDir } : null;
    applyJudge(run, best, j, 1, run.events, note.lane, false, extra);
    var out = { hit: true, idx: best, judge: j, delta: bestDelta, type: note.type };
    if (fk) { out.flick = fk; out.needDir = needDir; }
    return out;
  }

  /* ── 입력: 롱 노트를 놓았다 ────────────────────────────────────────────
     앱이 손가락을 뗀 시각을 넘긴다. 끝보다 일찍 놓으면 그만큼 판정이 나빠진다. */
  function releaseLong(run, idx, now) {
    var n = run.notes[idx];
    if (!n || n.type !== 'long') return null;
    if (run.state[idx] !== 1) return null;
    var end = n.to + run.sync;
    var delta = (now - end) * 1000;
    var judge = judgeFor('long', Math.min(0, delta));   /* 일찍 놓은 만큼만 */
    if (now < end - win('long', 'bad') / 1000) judge = 'miss';
    run.state[idx] = 2;
    applyJudge(run, idx, judge, n._tw, run.events, n.lane, true);
    return { hit: true, idx: idx, judge: judge, delta: delta, tail: true };
  }

  /* ── 시간 진행: 놓친 노트·롱 끝 처리 ────────────────────────────────── */
  function update(run, now) {
    var ev = run.events;
    ev.length = 0;
    run.time = now;
    var notes = run.notes, i;
    for (i = 0; i < notes.length; i++) {
      var n = notes[i];
      if (run.state[i] === 2) continue;
      var t = n.t + run.sync;
      if (run.state[i] === 0) {
        if (!(n.type === 'long') && now > t + win(n.type, 'bad') / 1000) {
          missNote(run, i, ev);
        } else if (n.type === 'long' && now > t + win('long', 'bad') / 1000) {
          missNote(run, i, ev);
        }
      } else if (run.state[i] === 1) {
        /* 끝까지 잡고 있으면 끝 시각에 맞춰 꼬리를 perfect 로 마무리 */
        if (now >= n.to + run.sync) {
          run.state[i] = 2;
          applyJudge(run, i, 'perfect', n._tw, ev, n.lane, true);
        }
      }
    }
    /* 자동 연주(에디터 미리듣기·시험) — 노트 시각이 되면 스스로 친다 */
    if (run.autoplay) {
      for (i = 0; i < notes.length; i++) {
        if (run.state[i] !== 0) continue;
        var nn = notes[i], tt = nn.t + run.sync;
        if (now >= tt - 0.004) {
          /* 자동 연주는 플릭 노트를 화살표 방향 그대로 밀어 정상 PERFECT 를 받는다 */
          var aopt = nn.type === 'flick' ? { flicked: true, flickDir: (nn.dir === 'left' ? 'left' : 'right') } : {};
          var r = hit(run, nn.lane, tt, aopt);
          if (!r.hit) missNote(run, i, ev);
        }
      }
    }
    return ev;
  }

  /* ── 강제 정리 ───────────────────────────────────────────────────────────
     곡이 끝났는데 아직 판정하지 않은 노트(끝자락·롱 노트 꼬리)를 MISS 로 마무리한다.
     이렇게 해야 PERFECT+GREAT+GOOD+BAD+MISS 합계가 노트 수와 맞고, 정확도 계산의
     분모(unitSum)가 비지 않는다. 이미 다 처리된 판에서는 아무 일도 하지 않는다. */
  function settle(run) {
    var n = 0;
    for (var i = 0; i < run.notes.length; i++) {
      if (run.state[i] === 2) continue;
      var note = run.notes[i];
      if (run.state[i] === 1) {
        run.state[i] = 2;
        applyJudge(run, i, 'miss', note._tw, null, note.lane, true);
      } else {
        run.state[i] = 2;
        applyJudge(run, i, 'miss', note._hw, null, note.lane, false);
      }
      n++;
    }
    return n;
  }

  /* ── 결과 ──────────────────────────────────────────────────────────────── */
  function finish(run) {
    var total = run.unitSum || 1;
    var acc = total ? clamp(run.accSum / total, 0, 1) : 0;
    var score = Math.round(1e6 * (run.scoreSum / Math.max(1e-9, run.maxScoreSum)));
    score = clamp(score, 0, 1000000);
    var failed = run.failed;
    run.ended = true;
    var res = {
      score: score,
      accuracy: acc,
      rank: rankOf(score, acc, failed),
      maxCombo: run.maxCombo,
      counts: {
        perfect: run.counts.perfect, great: run.counts.great, good: run.counts.good,
        bad: run.counts.bad, miss: run.counts.miss
      },
      total: run.total,
      failed: failed,
      fullCombo: !failed && run.breaks === 0 && run.total > 0,
      allPerfect: !failed && run.total > 0 && run.counts.perfect === run.total && run.breaks === 0
    };
    run.result = res;
    return res;
  }

  function rankOf(score, acc, failed) {
    if (failed) return 'F';
    if (score >= 995000 || acc >= 0.995) return 'S+';
    if (score >= 975000 || acc >= 0.975) return 'S';
    if (score >= 930000 || acc >= 0.93) return 'A';
    if (score >= 880000 || acc >= 0.88) return 'B';
    if (score >= 780000 || acc >= 0.78) return 'C';
    return 'D';
  }

  /* 시험용: 정해진 판정 오차로 한 노트를 치는 값 */
  function judgeDelta(type, deltaMs) { return judgeFor(type, deltaMs); }

  return {
    version: 1,
    LANES: LANES, MIN_W: MIN_W, MAX_W: MAX_W, RAW_W_MAX: RAW_W_MAX,
    TYPES: TYPES, TYPE_ORDER: ORDER, WIN: WIN, JW: JW,
    OVERLAP: OVERLAP, SEQ_MIN: SEQ_MIN, FLICK_MIN_GAP: FLICK_MIN_GAP,
    clamp: clamp, fixedLane: fixedLane, rawWidth: rawWidth,
    minFlickGap: minFlickGap,
    flickViolations: flickViolations,
    noteLaneSpan: laneSpan,
    noteTimeSpan: timeSpan,
    collide: collide,
    sanitizeNotes: sanitizeNotes,
    pairOk: pairOk,
    pairList: pairList,
    crossPairOk: crossPairOk,
    crossPairList: crossPairList,
    endLaneOf: endLaneOf,
    longLaneAt: longLaneAt,
    halfOf: halfOf,
    simulViolations: simulViolations,
    findOverlaps: findOverlaps,
    normalizeChart: normalizeChart,
    validateChart: validateChart,
    chartStats: chartStats,
    estimateLevel: estimateLevel,
    createRun: createRun,
    update: update,
    hit: hit,
    hitAt: hitAt,
    peekHitAt: peekHitAt,
    hitFlick: hitFlick,
    releaseLong: releaseLong,
    settle: settle,
    finish: finish,
    rankOf: rankOf,
    judgeDelta: judgeDelta,
    winFor: win
  };
});
