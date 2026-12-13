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
         { t:9.00, lane:0, w:3, type:'critical' }
       ]
     }
     · lane 0~11 (12레인), w 2~4칸 (노트 폭), t·to 는 곡 시작 기준 초.
     · 노트 종류: tap(일반) / long(롱·슬라이드) / flick(플릭) / critical(크리티컬).

   ── 판정 ────────────────────────────────────────────────────────────────────
     PERFECT / GREAT / GOOD / BAD / MISS. 창(ms)은 노트 종류마다 다르고
     크리티컬이 가장 엄격하다. BAD·MISS 는 콤보를 끊는다.
     · 싱크(ms)는 app 의 sync 값을 초로 바꿔 run.sync 에 넣는다(양수 = 판정선이 늦게).
   ============================================================================= */
(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.RHYTHM_ENGINE = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  var LANES = 12;
  var MIN_W = 2, MAX_W = 4;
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

  function clamp(v, a, b) { return v < a ? a : (v > b ? b : v); }
  function num(v, d) { return (typeof v === 'number' && isFinite(v)) ? v : d; }
  function win(type, kind) { return (WIN[type] || WIN.tap)[kind]; }

  /* ── 채보 정리·검증 ────────────────────────────────────────────────────────
     밖에서 들어온 채보(직접 만든 것·불러온 JSON·자동 생성)를 게임이 믿고 쓸 수
     있는 형태로 다듬는다. 잘못된 노트는 버리지 않고 고칠 수 있는 만큼 고친다. */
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
      level: clamp(Math.round(num(c.level, 1)), 1, 20),
      laneCount: LANES,
      notes: []
    };
    var src = Array.isArray(c.notes) ? c.notes : [];
    var list = [], i, n;
    for (i = 0; i < src.length; i++) {
      n = src[i];
      if (!n || typeof n !== 'object') continue;
      var t = num(n.t, NaN);
      if (!isFinite(t) || t < 0) continue;
      var type = TYPES[n.type] ? n.type : 'tap';
      var w = clamp(Math.round(num(n.w, MIN_W)), MIN_W, MAX_W);
      var lane = clamp(Math.round(num(n.lane, 0)), 0, LANES - w);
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
            var curve = clamp(num(n.curve, 0), -3, 3);
            o.curve = Math.round(curve * 100) / 100;
            var endLane = clamp(o.lane + Math.round(o.curve), 0, LANES - w);
            o.curve = endLane - o.lane;
            o.endLane = endLane;
          }
        }
      }
      if (o.type === 'flick') o.dir = (n.dir === 'left' || n.dir === 'right') ? n.dir : 'right';
      list.push(o);
    }
    /* 시간 → 레인 순으로 정렬 */
    list.sort(function (a, b) { return a.t - b.t || a.lane - b.lane || a.w - b.w; });

    /* 같은 시각·같은 레인 중복 제거, 같은 레인에서 겹치는 롱 노트는 줄인다 */
    var kept = [];
    var lastAt = {};                       /* lane -> 마지막 노트 인덱스 */
    var laneBusyUntil = {};                /* lane -> 롱 노트가 끝나는 시각 */
    for (i = 0; i < list.length; i++) {
      n = list[i];
      var clash = false;
      for (var L = n.lane; L < n.lane + n.w; L++) {
        if (laneBusyUntil[L] != null && n.t < laneBusyUntil[L] + 0.06) { clash = true; break; }
      }
      if (clash) {
        /* 같은 레인에 롱 노트가 아직 지나가는 중 — 겹치는 노트는 버린다 */
        continue;
      }
      if (n.type === 'long') {
        var end = n.to;
        /* 같은 레인에서 다음에 오는 노트가 있으면 그 앞에서 끊는다 */
        for (var k = i + 1; k < list.length; k++) {
          var nx = list[k];
          if (nx.t >= end) break;
          var shared = false;
          for (var L2 = n.lane; L2 < n.lane + n.w; L2++) {
            if (L2 >= nx.lane && L2 < nx.lane + nx.w) { shared = true; break; }
          }
          if (shared) { end = Math.min(end, nx.t - 0.08); break; }
        }
        if (end <= n.t + 0.06) n.type = 'tap';
        else n.to = end;
        if (n.type === 'long') {
          for (var L3 = n.lane; L3 < n.lane + n.w; L3++) laneBusyUntil[L3] = n.to;
        }
      }
      kept.push(n);
      for (var L4 = n.lane; L4 < n.lane + n.w; L4++) lastAt[L4] = kept.length - 1;
    }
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
        if (!(n.w >= MIN_W && n.w <= MAX_W)) errors.push(i + ': 폭 범위 밖 ' + n.w);
        if (n.lane + n.w > LANES) errors.push(i + ': 레인+폭이 12를 넘음');
        if (n.type === 'long') {
          if (!(n.to > n.t)) errors.push(i + ': 롱 노트 끝이 시작보다 앞');
          var el = clamp(n.lane + Math.round(n.curve || 0), 0, LANES - n.w);
          if (el + n.w > LANES) errors.push(i + ': 롱 노트 끝 레인 범위 밖');
        }
      }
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

  /* 채보의 난이도(레벨)를 밀도·동시치기·롱·플릭으로 매긴다 — 자동 생성이 쓴다 */
  function estimateLevel(chart, difficulty) {
    var st = chartStats(chart);
    var chord = 0, byT = {};
    for (var i = 0; i < chart.notes.length; i++) {
      var k = Math.round(chart.notes[i].t * 100);
      byT[k] = (byT[k] || 0) + 1;
    }
    for (var kk in byT) if (byT[kk] > 1) chord += byT[kk] - 1;
    var base = { EASY: 1.0, NORMAL: 4.0, HARD: 8.0, EXPERT: 12.0 }[String(difficulty || chart.difficulty).toUpperCase()] || 4;
    var lv = base + st.nps * 0.9 + (st.total ? chord / st.total * 3.2 : 0) + (st.total ? (st.flick + st.long) / st.total * 2.0 : 0);
    return clamp(Math.round(lv), 1, 20);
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
  function applyJudge(run, noteIdx, judge, weight, ev, lane, tail) {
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
      ev.push({
        kind: 'judge', note: noteIdx, judge: judge, lane: lane,
        t: run.time, tail: !!tail,
        note2: run.notes[noteIdx]
      });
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
    var note = run.notes[best];
    var judge = judgeFor(note.type, bestDelta);
    if (note.type === 'long') {
      if (judge === 'miss') return { hit: false, idx: -1, judge: 'none', delta: 0 };
      run.state[best] = 1;
      applyJudge(run, best, judge, note._hw, run.events, lane, false);
      return { hit: true, idx: best, judge: judge, delta: bestDelta, type: note.type, head: true };
    }
    run.state[best] = 2;
    var j = judge;
    /* 플릭 노트는 밀어서 치면 살짝 더 좋게(탭도 인정) */
    var weight = 1;
    if (note.type === 'flick' && opt.flicked && (j === 'perfect' || j === 'great')) {
      weight = 1.06;
      if (j === 'great' && opt.strong) j = 'perfect';
    }
    applyJudge(run, best, j, weight, run.events, lane, false);
    return { hit: true, idx: best, judge: j, delta: bestDelta, type: note.type };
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
          var r = hit(run, nn.lane, tt, {});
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
    LANES: LANES, MIN_W: MIN_W, MAX_W: MAX_W,
    TYPES: TYPES, TYPE_ORDER: ORDER, WIN: WIN, JW: JW,
    clamp: clamp,
    normalizeChart: normalizeChart,
    validateChart: validateChart,
    chartStats: chartStats,
    estimateLevel: estimateLevel,
    createRun: createRun,
    update: update,
    hit: hit,
    releaseLong: releaseLong,
    settle: settle,
    finish: finish,
    rankOf: rankOf,
    judgeDelta: judgeDelta,
    winFor: win
  };
});
