/* =============================================================================
   한판 오오목 (五五木) · 엔진  engine.js
   -----------------------------------------------------------------------------
   규칙 (정석호 님 시안 기준)
   · 보드 22×22 (484칸). 흑·백 모두 쌍삼·금수 제한 없음.
   · 자신의 '오목'(가로·세로·대각선 5돌 연속)을 먼저 5개 완성하면 최종 승리.
     - 한 번 센 오목 줄은 잠기고 다시 세지 않는다(중복 카운트 금지).
     - 한 수로 서로 다른 방향의 오목 두 개가 동시에 완성되면 2개로 센다.
   · 오목을 완성하면(1~4번째), 상대는 다음 수에 그 오목의 '빈 끝점'(최대 2칸)만
     둘 수 있다(강제 방어). 끝점이 1칸이면 1칸, 0칸이면 방어 없이 턴이 넘어간다.
     방어로 놓은 돌이 새 오목을 만들면 그 오목도 상대에게 강제 방어를 건다(연쇄).
   · 5번째 오목이 완성되는 순간은 방어 없이 즉시 끝난다.

   이 파일은 화면(DOM)을 전혀 모른다 — 브라우저·시험(Node 없이도 브라우저에서)에서
   같은 코드를 그대로 돌려 검증한다.
   ============================================================================= */
(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.OMOK_ENGINE = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  var N = 22;
  var EMPTY = 0, BLACK = 1, WHITE = 2;
  var NEED = 5;                                 /* 이만큼 오목을 모으면 최종 승리 */
  var DIRS = [[0, 1], [1, 0], [1, 1], [1, -1]];  /* H, V, ＼, ／ */

  function idx(r, c) { return r * N + c; }
  function rowOf(i) { return Math.floor(i / N); }
  function colOf(i) { return i % N; }
  function other(p) { return 3 - p; }
  function inb(r, c) { return r >= 0 && r < N && c >= 0 && c < N; }

  /* ── 상태 ────────────────────────────────────────────────
     board   : Uint8Array(484)  0 빈칸 / 1 흑 / 2 백
     turn    : 지금 둘 차례(1|2)
     sc      : {1:n, 2:n} 센 오목 개수
     lines   : [{p, a, s, n, cells}] 센 오목 줄(잠금 표시용). p 색, a 방향, s 시작 칸, n 길이
     pend    : {1:[칸...], 2:[칸...]} 강제 방어로 막아야 하는 칸
     last    : 마지막 착수 칸
     over    : null | {winner, reason}
     mv      : 수 번호(순서 어긋난 메시지 걸러내기)
     ──────────────────────────────────────────────────────── */
  function create(opts) {
    opts = opts || {};
    return {
      n: N,
      board: new Uint8Array(N * N),
      turn: opts.first === WHITE ? WHITE : BLACK,
      sc: { 1: 0, 2: 0 },
      lines: [],
      pend: { 1: [], 2: [] },
      pdt: { 1: 0, 2: 0 },          /* 이번 강제 방어에서 막아야 하는 전체 칸 수(1/2 표시용) */
      last: -1,
      over: null,
      mv: 0
    };
  }

  function clone(st) {
    var lines = new Array(st.lines.length);
    for (var i = 0; i < st.lines.length; i++) {
      var L = st.lines[i];
      lines[i] = { p: L.p, a: L.a, s: L.s, n: L.n, cells: L.cells.slice() };
    }
    return {
      n: st.n,
      board: st.board.slice(),
      turn: st.turn,
      sc: { 1: st.sc[1], 2: st.sc[2] },
      lines: lines,
      pend: { 1: st.pend[1].slice(), 2: st.pend[2].slice() },
      pdt: { 1: st.pdt[1], 2: st.pdt[2] },
      last: st.last,
      over: st.over ? { winner: st.over.winner, reason: st.over.reason } : null,
      mv: st.mv
    };
  }

  /* ── 줄 찾기 ──────────────────────────────────────────────
     한 색의 '최대 연속 줄'이 5 이상이면 오목 줄 하나로 본다.
     (6돌 연속은 오목 하나 — 늘어나도 다시 세지 않는다) */
  function runsOf(board, p) {
    var out = [];
    for (var a = 0; a < 4; a++) {
      var dr = DIRS[a][0], dc = DIRS[a][1];
      for (var r = 0; r < N; r++) {
        for (var c = 0; c < N; c++) {
          if (board[idx(r, c)] !== p) continue;
          if (inb(r - dr, c - dc) && board[idx(r - dr, c - dc)] === p) continue;  /* 줄의 시작이 아님 */
          var cells = [], rr = r, cc = c;
          while (inb(rr, cc) && board[idx(rr, cc)] === p) { cells.push(idx(rr, cc)); rr += dr; cc += dc; }
          if (cells.length >= 5) out.push({ a: a, s: cells[0], n: cells.length, cells: cells, p: p });
        }
      }
    }
    return out;
  }

  function sharesCell(x, y) {
    for (var i = 0; i < x.length; i++) if (y.indexOf(x[i]) >= 0) return true;
    return false;
  }

  /* 새로 센 줄만 돌려준다. 이미 센 줄이 늘어난 것이면 표시만 갱신(중복 계산 금지). */
  function registerRuns(st, p) {
    var runs = runsOf(st.board, p);
    var fresh = [];
    for (var i = 0; i < runs.length; i++) {
      var run = runs[i], hit = null;
      for (var k = 0; k < st.lines.length; k++) {
        var L = st.lines[k];
        if (L.p !== p || L.a !== run.a) continue;
        if (sharesCell(L.cells, run.cells)) { hit = L; break; }
      }
      if (hit) {
        hit.s = run.s; hit.n = run.n; hit.cells = run.cells;   /* 잠근 줄이 늘어남 — 점수 그대로 */
      } else {
        var L2 = { p: p, a: run.a, s: run.s, n: run.n, cells: run.cells };
        st.lines.push(L2);
        fresh.push(L2);
      }
    }
    return fresh;
  }

  /* 줄의 빈 끝점(최대 2칸) */
  function endsOf(st, L) {
    var dr = DIRS[L.a][0], dc = DIRS[L.a][1];
    var r0 = rowOf(L.s), c0 = colOf(L.s);
    var r1 = r0 + dr * (L.n - 1), c1 = c0 + dc * (L.n - 1);
    var out = [];
    if (inb(r0 - dr, c0 - dc) && st.board[idx(r0 - dr, c0 - dc)] === EMPTY) out.push(idx(r0 - dr, c0 - dc));
    if (inb(r1 + dr, c1 + dc) && st.board[idx(r1 + dr, c1 + dc)] === EMPTY) out.push(idx(r1 + dr, c1 + dc));
    return out;
  }

  function prune(st) {
    for (var p = 1; p <= 2; p++) {
      st.pend[p] = st.pend[p].filter(function (i) { return st.board[i] === EMPTY; });
      if (!st.pend[p].length) st.pdt[p] = 0;
    }
  }

  /* ── 둘 수 있는 칸 ─────────────────────────────────────── */
  function legalCells(st) {
    if (st.over) return [];
    var must = st.pend[st.turn];
    if (must.length) return must.slice();
    var out = [];
    for (var i = 0; i < st.board.length; i++) if (st.board[i] === EMPTY) out.push(i);
    return out;
  }

  function mustDefend(st) {
    if (st.over) return [];
    return st.pend[st.turn].slice();
  }

  /* ── 착수 ───────────────────────────────────────────────── */
  function play(st, r, c) {
    if (st.over) return { ok: false, code: 'over' };
    if (!inb(r, c)) return { ok: false, code: 'oob' };
    var i = idx(r, c);
    if (st.board[i] !== EMPTY) return { ok: false, code: 'occupied' };
    var actor = st.turn;
    var must = st.pend[actor];
    if (must.length && must.indexOf(i) < 0) return { ok: false, code: 'defend', cells: must.slice() };

    st.board[i] = actor;
    st.mv++;
    st.last = i;
    if (must.length) {
      st.pend[actor] = must.filter(function (x) { return x !== i; });
      if (!st.pend[actor].length) st.pdt[actor] = 0;
    }
    prune(st);

    var fresh = registerRuns(st, actor);
    st.sc[actor] += fresh.length;

    var ev = {
      placed: i, actor: actor, fresh: fresh.map(function (L) { return { a: L.a, s: L.s, n: L.n, cells: L.cells.slice() }; }),
      gained: fresh.length, forcedCells: []
    };

    /* 5번째 오목 — 방어 없이 즉시 종료 */
    if (st.sc[actor] >= NEED) {
      st.over = { winner: actor, reason: 'five' };
      ev.win = true;
      return { ok: true, ev: ev };
    }

    var opp = other(actor), cells = [];
    for (var k = 0; k < fresh.length; k++) {
      var e = endsOf(st, fresh[k]);
      for (var j = 0; j < e.length; j++) if (cells.indexOf(e[j]) < 0) cells.push(e[j]);
    }
    if (cells.length) {
      var wasEmpty = !st.pend[opp].length;
      var before = st.pend[opp].length;
      var merged = st.pend[opp].slice();
      for (var m = 0; m < cells.length; m++) if (merged.indexOf(cells[m]) < 0) merged.push(cells[m]);
      st.pend[opp] = merged;
      st.pdt[opp] = (wasEmpty ? 0 : st.pdt[opp]) + (merged.length - before);
      ev.forcedFor = opp;
      ev.forcedCells = cells.slice();
    }
    /* 방어 중이던 사람은 남은 방어를 마저 한다 */
    st.turn = st.pend[actor].length ? actor : opp;
    return { ok: true, ev: ev };
  }

  /* ── 판세(읽기 전용 도우미) ─────────────────────────────── */
  function cellInfo(st, i) { return st.board[i]; }
  function scoreOf(st, p) { return st.sc[p]; }
  function isOver(st) { return !!st.over; }

  /* ── AI ─────────────────────────────────────────────────── */
  function lineShape(board, i, p, a) {
    var dr = DIRS[a][0], dc = DIRS[a][1];
    var r = rowOf(i), c = colOf(i), len = 1, open = 0;
    var rr = r + dr, cc = c + dc;
    while (inb(rr, cc) && board[idx(rr, cc)] === p) { len++; rr += dr; cc += dc; }
    if (inb(rr, cc) && board[idx(rr, cc)] === EMPTY) open++;
    rr = r - dr; cc = c - dc;
    while (inb(rr, cc) && board[idx(rr, cc)] === p) { len++; rr -= dr; cc -= dc; }
    if (inb(rr, cc) && board[idx(rr, cc)] === EMPTY) open++;
    return { len: len, open: open };
  }

  function shapeValue(t) {
    if (t.len >= 5) return 100000;
    if (t.len === 4) return t.open >= 2 ? 6500 : (t.open === 1 ? 1600 : 0);
    if (t.len === 3) return t.open >= 2 ? 900 : (t.open === 1 ? 140 : 0);
    if (t.len === 2) return t.open >= 2 ? 90 : (t.open === 1 ? 22 : 0);
    if (t.len === 1) return t.open >= 2 ? 12 : 4;
    return 0;
  }

  function evalCell(st, i, me) {
    var opp = other(me), b = st.board;
    if (b[i] !== EMPTY) return -Infinity;
    var off = 0, def = 0, myOmok = 0, oppOmok = 0, a, t;
    b[i] = me;
    for (a = 0; a < 4; a++) { t = lineShape(b, i, me, a); if (t.len >= 5) myOmok++; off += shapeValue(t); }
    b[i] = opp;
    for (a = 0; a < 4; a++) { t = lineShape(b, i, opp, a); if (t.len >= 5) oppOmok++; def += shapeValue(t); }
    b[i] = EMPTY;

    var v = off + def * 0.86;
    /* 내 오목은 곧 점수 — 5개째면 곧바로 승리 */
    if (myOmok) v += 42000 * myOmok + (st.sc[me] >= NEED - 1 ? 800000 : 0);
    /* 상대가 그 자리에 두면 오목 — 상대가 4개째면 반드시 막는다 */
    if (oppOmok) v += (st.sc[opp] >= NEED - 1 ? 260000 : 26000) * oppOmok;
    /* 초반엔 가운데가 좋다 */
    if (st.mv < 8) v += 6 - Math.abs(rowOf(i) - 10.5) * 0.3 - Math.abs(colOf(i) - 10.5) * 0.3;
    return v;
  }

  /* 후보 칸 ── 돌 주변 2칸 이내 빈 칸만 모은다.
     484칸 × 5×5 를 매번 도는 대신, 돌마다 5×5 만 찍어 표시 배열(Uint8Array)에
     체크하고 한 번만 훑는다. 수가 많아져도 비용이 칸 수에 거의 비례하게 유지된다. */
  var NEI = new Uint8Array(N * N);
  function candidates(st, out) {
    var b = st.board, list = out || [], any = false, i, r, c, dr, dc, rr, cc, j;
    NEI.fill(0);
    for (i = 0; i < b.length; i++) {
      if (b[i] === EMPTY) continue;
      any = true;
      r = rowOf(i); c = colOf(i);
      var r0 = r - 2 < 0 ? 0 : r - 2, r1 = r + 2 > N - 1 ? N - 1 : r + 2;
      var c0 = c - 2 < 0 ? 0 : c - 2, c1 = c + 2 > N - 1 ? N - 1 : c + 2;
      for (rr = r0; rr <= r1; rr++) {
        var base = rr * N;
        for (cc = c0; cc <= c1; cc++) {
          j = base + cc;
          if (b[j] === EMPTY) NEI[j] = 1;
        }
      }
    }
    list.length = 0;
    if (!any) { list.push(idx(10, 10)); return list; }
    for (j = 0; j < NEI.length; j++) if (NEI[j]) list.push(j);
    return list;
  }

  function nowMs() {
    return (typeof performance !== 'undefined' && performance.now) ? performance.now() : Date.now();
  }

  /* 한 수 평가 — 시간 예산을 넘기면 즉시 멈추고 지금까지의 최선수를 돌려준다.
     opts.budget (ms, 기본 200) · opts.depth (기본 2: 상위 후보만 한 수 더 본다) */
  var TOP_N = 14;          /* 깊이 탐색에 올릴 후보 수 */

  function aiMove(st, opts) {
    if (st.over) return null;
    opts = opts || {};
    var budget = opts.budget > 0 ? opts.budget : 200;
    var depth = opts.depth == null ? 2 : opts.depth;
    var t0 = nowMs();
    var me = st.turn, opp = other(me), list, i, k, v;

    /* ① 강제 방어 — 막을 칸이 1~2개뿐이므로 그 안에서만 고른다(즉시) */
    var must = st.pend[me];
    if (must.length) {
      list = [];
      for (k = 0; k < must.length; k++) if (st.board[must[k]] === EMPTY) list.push(must[k]);
      if (!list.length) return null;
      var bmc = list[0], bmv = -Infinity, bt = Infinity;
      for (k = 0; k < list.length; k++) {
        v = evalCell(st, list[k], me);
        if (v > bmv + 0.0001 || (Math.abs(v - bmv) < 0.0001 && list[k] < bt)) { bmv = v; bmc = list[k]; bt = list[k]; }
      }
      return { r: rowOf(bmc), c: colOf(bmc), i: bmc, value: bmv, ms: nowMs() - t0 };
    }

    list = candidates(st);
    if (!list.length) return null;

    /* ② 1수 휴리스틱 점수로 후보를 줄 세운다 (시간 예산 안에서) */
    var scored = new Array(list.length);
    var best = list[0], bestV = -Infinity, bestTie = Infinity, cut = false;
    for (k = 0; k < list.length; k++) {
      i = list[k];
      if (st.board[i] !== EMPTY) { scored[k] = { i: i, v: -Infinity }; continue; }
      v = evalCell(st, i, me);
      scored[k] = { i: i, v: v };
      if (v > bestV + 0.0001 || (Math.abs(v - bestV) < 0.0001 && i < bestTie)) { bestV = v; best = i; bestTie = i; }
      if ((k & 31) === 31 && nowMs() - t0 > budget) { cut = true; break; }
    }
    if (cut || depth < 2 || scored.length < 2) {
      return { r: rowOf(best), c: colOf(best), i: best, value: bestV, ms: nowMs() - t0, cut: !!cut };
    }

    /* ③ 상위 14개만 한 수 더 본다 — 내가 둔 뒤 상대 최선 응수를 빼서 고른다 */
    scored.sort(function (x, y) { return (y.v - x.v) || (x.i - y.i); });
    var top = scored.length > TOP_N ? scored.slice(0, TOP_N) : scored;
    var deepBest = top[0].i, deepV = -Infinity, child, oppList, oppBest, j, n;
    for (n = 0; n < top.length; n++) {
      if (nowMs() - t0 > budget) break;
      child = clone(st);
      if (!play(child, top[n].i / N | 0, top[n].i % N).ok) continue;
      if (child.over) {                       /* 내가 그 수로 이긴다 */
        deepV = Infinity; deepBest = top[n].i; break;
      }
      oppList = child.pend[child.turn].length ? child.pend[child.turn] : candidates(child);
      oppBest = -Infinity;
      for (j = 0; j < oppList.length; j++) {
        if (child.board[oppList[j]] !== EMPTY) continue;
        v = evalCell(child, oppList[j], child.turn);
        if (v > oppBest) oppBest = v;
        if ((j & 31) === 31 && nowMs() - t0 > budget) break;
      }
      if (oppBest === -Infinity) oppBest = 0;
      v = top[n].v - oppBest * 0.9;
      if (v > deepV + 0.0001 || (Math.abs(v - deepV) < 0.0001 && top[n].i < deepBest)) { deepV = v; deepBest = top[n].i; }
    }
    var pick = (deepV === -Infinity) ? best : deepBest;
    return { r: rowOf(pick), c: colOf(pick), i: pick, value: (deepV === -Infinity ? bestV : deepV), ms: nowMs() - t0 };
  }

  /* ── 전송용 직렬화 ─────────────────────────────────────── */
  function encodeBoard(board) {
    var s = '';
    for (var i = 0; i < board.length; i++) s += board[i] === EMPTY ? '.' : (board[i] === BLACK ? 'b' : 'w');
    return s;
  }
  function decodeBoard(str) {
    var b = new Uint8Array(N * N);
    for (var i = 0; i < N * N; i++) {
      var c = str.charAt(i);
      b[i] = c === 'b' ? BLACK : (c === 'w' ? WHITE : EMPTY);
    }
    return b;
  }
  /* 방송용 요약 — 판·점수·잠근 줄·방어 칸·차례만 담는다 */
  function pack(st) {
    return {
      b: encodeBoard(st.board),
      t: st.turn,
      s: [st.sc[1], st.sc[2]],
      l: st.lines.map(function (L) { return [L.p, L.a, L.s, L.n]; }),
      p: { 1: st.pend[1].slice(), 2: st.pend[2].slice() },
      pd: [st.pdt[1], st.pdt[2]],
      k: st.last,
      o: st.over ? [st.over.winner, st.over.reason] : null,
      m: st.mv
    };
  }
  function unpack(v) {
    var st = create();
    st.board = decodeBoard(String(v.b || ''));
    st.turn = v.t === WHITE ? WHITE : BLACK;
    st.sc = { 1: (v.s && v.s[0]) | 0, 2: (v.s && v.s[1]) | 0 };
    st.lines = (v.l || []).map(function (L) {
      var cells = [], dr = DIRS[L[1]][0], dc = DIRS[L[1]][1];
      var r = rowOf(L[2]), c = colOf(L[2]);
      for (var i = 0; i < L[3]; i++) { cells.push(idx(r, c)); r += dr; c += dc; }
      return { p: L[0], a: L[1], s: L[2], n: L[3], cells: cells };
    });
    st.pend = { 1: ((v.p && v.p[1]) || []).slice(), 2: ((v.p && v.p[2]) || []).slice() };
    st.pdt = { 1: (v.pd && v.pd[0]) | 0, 2: (v.pd && v.pd[1]) | 0 };
    if (!st.pend[1].length) st.pdt[1] = 0;
    if (!st.pend[2].length) st.pdt[2] = 0;
    st.last = typeof v.k === 'number' ? v.k : -1;
    st.over = v.o ? { winner: v.o[0], reason: v.o[1] } : null;
    st.mv = v.m | 0;
    return st;
  }

  return {
    N: N, BLACK: BLACK, WHITE: WHITE, EMPTY: EMPTY, NEED: NEED, DIRS: DIRS,
    idx: idx, rowOf: rowOf, colOf: colOf, other: other, inb: inb,
    create: create, clone: clone,
    play: play, legalCells: legalCells, mustDefend: mustDefend,
    runsOf: runsOf, endsOf: endsOf, scoreOf: scoreOf, cellInfo: cellInfo, isOver: isOver,
    aiMove: aiMove, evalCell: evalCell, candidates: candidates,
    encodeBoard: encodeBoard, decodeBoard: decodeBoard, pack: pack, unpack: unpack
  };
});
