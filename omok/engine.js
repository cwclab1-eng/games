/* =============================================================================
   한판 오목 (五五木) · 엔진  engine.js
   -----------------------------------------------------------------------------
   규칙 (2026-12-12 정석호 님 개편)
   · 보드 22×22 (484칸). 흑·백 모두 쌍삼·금수 제한 없음.
   · 한 판(국)은 5목(가로·세로·대각선 5돌 이상 연속)을 먼저 완성한 사람이 이긴다 → 1승.
   · 매치는 3판 2선승제 — 먼저 2승을 올리면 최종 승리.
   · 선공은 판마다 바뀐다(1국 흑 선공 → 2국 백 선공 → 3국 흑 선공). 선공 색은 화면(app)이 정한다.
   · 5목이 완성되는 순간 그 판이 끝난다. 예전의 '오목 5개 모으기·강제 방어·잠금 줄'은 쓰지 않는다.
   · 시간 초과는 그 판 패배, 기권은 매치 기권(즉시 종료) — 판정도 이 파일이 한다.

   이 파일은 화면(DOM)을 전혀 모른다 — 브라우저·시험에서 같은 코드를 그대로 돌려 검증한다.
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
  var NEED = 5;                                 /* 한 판 = 5목 연속 */
  var WINS = 2;                                 /* 매치 = 3판 2선승 */
  var DIRS = [[0, 1], [1, 0], [1, 1], [1, -1]];  /* H, V, ＼, ／ */

  function idx(r, c) { return r * N + c; }
  function rowOf(i) { return Math.floor(i / N); }
  function colOf(i) { return i % N; }
  function other(p) { return 3 - p; }
  function inb(r, c) { return r >= 0 && r < N && c >= 0 && c < N; }

  /* ── 상태 ────────────────────────────────────────────────
     board   : Uint8Array(484)  0 빈칸 / 1 흑 / 2 백
     turn    : 지금 둘 차례(1|2)
     last    : 마지막 착수 칸
     over    : null | {winner, reason, line}
               reason 'five'(5목) | 'time'(시간 초과) | 'resign'(기권)
               line   {a, s, n, p, cells} — 이긴 5목 줄(하이라이트용)
     mv      : 이번 판 수 번호
     ──────────────────────────────────────────────────────── */
  function create(opts) {
    opts = opts || {};
    return {
      n: N,
      board: new Uint8Array(N * N),
      turn: opts.first === WHITE ? WHITE : BLACK,
      last: -1,
      over: null,
      mv: 0
    };
  }

  function clone(st) {
    return {
      n: st.n,
      board: st.board.slice(),
      turn: st.turn,
      last: st.last,
      over: st.over ? {
        winner: st.over.winner, reason: st.over.reason,
        line: st.over.line ? {
          a: st.over.line.a, s: st.over.line.s, n: st.over.line.n,
          p: st.over.line.p, cells: st.over.line.cells.slice()
        } : null
      } : null,
      mv: st.mv
    };
  }

  /* ── 5목 줄 찾기 ───────────────────────────────────────────
     i 를 지나는 p 의 연속 줄을 방향별로 재고, 5 이상인 가장 긴 줄을 돌려준다. */
  function lineAt(board, i, p, a) {
    var dr = DIRS[a][0], dc = DIRS[a][1];
    var r = rowOf(i), c = colOf(i), s = i, n = 1;
    var rr = r - dr, cc = c - dc;
    while (inb(rr, cc) && board[idx(rr, cc)] === p) { s = idx(rr, cc); n++; rr -= dr; cc -= dc; }
    rr = r + dr; cc = c + dc;
    while (inb(rr, cc) && board[idx(rr, cc)] === p) { n++; rr += dr; cc += dc; }
    return { a: a, s: s, n: n };
  }

  function cellsOf(a, s, n) {
    var dr = DIRS[a][0], dc = DIRS[a][1], r = rowOf(s), c = colOf(s), out = [];
    for (var k = 0; k < n; k++) { out.push(idx(r, c)); r += dr; c += dc; }
    return out;
  }

  function winLineAt(board, i, p) {
    var best = null;
    for (var a = 0; a < 4; a++) {
      var L = lineAt(board, i, p, a);
      if (L.n >= NEED && (!best || L.n > best.n)) best = L;
    }
    if (!best) return null;
    best.p = p;
    best.cells = cellsOf(best.a, best.s, best.n);
    return best;
  }

  /* 그 자리에 p 를 놓으면 가장 긴 연속이 몇 개인가(5 이상이면 그 자리가 승리 자리) */
  function longestAt(board, i, p) {
    var best = 0;
    for (var a = 0; a < 4; a++) { var n = lineAt(board, i, p, a).n; if (n > best) best = n; }
    return best;
  }

  /* ── 착수 ───────────────────────────────────────────────── */
  function play(st, r, c) {
    if (st.over) return { ok: false, code: 'over' };
    if (!inb(r, c)) return { ok: false, code: 'oob' };
    var i = idx(r, c);
    if (st.board[i] !== EMPTY) return { ok: false, code: 'occupied' };
    var actor = st.turn;
    st.board[i] = actor;
    st.mv++;
    st.last = i;
    var L = winLineAt(st.board, i, actor);
    if (L) {
      st.over = { winner: actor, reason: 'five', line: L };
      return { ok: true, ev: { placed: i, actor: actor, win: true, line: L } };
    }
    st.turn = other(actor);
    return { ok: true, ev: { placed: i, actor: actor } };
  }

  /* 시간 초과·기권처럼 판을 중간에 끝낼 때 */
  function finish(st, winner, reason) {
    if (st.over) return st.over;
    st.over = { winner: winner, reason: reason || 'resign', line: null };
    return st.over;
  }

  function legalCells(st) {
    if (st.over) return [];
    var out = [];
    for (var i = 0; i < st.board.length; i++) if (st.board[i] === EMPTY) out.push(i);
    return out;
  }

  function isOver(st) { return !!st.over; }
  function isEmpty(st, i) { return st.board[i] === EMPTY; }

  /* ── AI ─────────────────────────────────────────────────── */
  /* i 에 p 를 놓았을 때 그 방향의 (연속 길이, 열린 끝 수) */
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

  /* 5목 한 판 — 4는 '다음 수 5목', 열린 4는 막을 수 없다 */
  function shapeValue(t) {
    if (t.len >= NEED) return 1000000;
    if (t.len === 4) return t.open >= 2 ? 150000 : (t.open === 1 ? 26000 : 0);
    if (t.len === 3) return t.open >= 2 ? 4800 : (t.open === 1 ? 720 : 0);
    if (t.len === 2) return t.open >= 2 ? 300 : (t.open === 1 ? 60 : 0);
    if (t.len === 1) return t.open >= 2 ? 14 : 5;
    return 0;
  }

  /* 여기에 두면 양쪽이 열린 4(막을 수 없는 한 수 앞 위협)가 되는가 */
  function openFourAt(board, i, p) {
    for (var a = 0; a < 4; a++) {
      var t = lineShape(board, i, p, a);
      if (t.len === 4 && t.open >= 2) return true;
    }
    return false;
  }

  function evalCell(st, i, me) {
    var opp = other(me), b = st.board;
    if (b[i] !== EMPTY) return -Infinity;
    var off = 0, def = 0, myFive = 0, oppFive = 0, myFour = 0, oppFour = 0, a, t;
    for (a = 0; a < 4; a++) {
      t = lineShape(b, i, me, a);
      if (t.len >= NEED) myFive++;
      else if (t.len === 4) myFour++;
      off += shapeValue(t);
    }
    for (a = 0; a < 4; a++) {
      t = lineShape(b, i, opp, a);
      if (t.len >= NEED) oppFive++;
      else if (t.len === 4) oppFour++;
      def += shapeValue(t);
    }
    var v = off + def * 0.86;
    if (myFive) v += 900000 * myFive;                 /* 내가 두면 그 판 승리 */
    if (oppFive) v += 700000 * oppFive;               /* 상대가 두면 그 판 패배 — 반드시 막는다 */
    if (myFour >= 2) v += 420000;                     /* 한 수로 두 방향 4 → 막을 수 없음 */
    if (oppFour >= 2) v += 240000;
    if (st.mv < 12) v += 7 - Math.abs(rowOf(i) - 10.5) - Math.abs(colOf(i) - 10.5);
    return v;
  }

  /* 후보 칸 ── 돌 주변 2칸 이내 빈 칸만 모은다(484칸 전수 계산을 피한다). */
  var NEI = new Uint8Array(N * N);
  function candidates(st) {
    var b = st.board, list = [], any = false, i, r, c, dr, dc, rr, cc, j;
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
    if (!any) { list.push(idx(10, 10)); return list; }
    for (j = 0; j < NEI.length; j++) if (NEI[j]) list.push(j);
    return list;
  }

  function nowMs() {
    return (typeof performance !== 'undefined' && performance.now) ? performance.now() : Date.now();
  }

  function mk(st, i, value, t0) {
    return { r: rowOf(i), c: colOf(i), i: i, value: value, ms: nowMs() - t0 };
  }

  /* 한 수 — 시간 예산(기본 200ms)을 넘기면 지금까지의 최선수를 돌려준다.
     opts.depth 1: 한 수 평가만, 2(기본): 상위 후보만 상대 응수를 한 수 더 본다 */
  var TOP_N = 12;

  function aiMove(st, opts) {
    if (st.over) return null;
    opts = opts || {};
    var budget = opts.budget > 0 ? opts.budget : 200;
    var depth = opts.depth == null ? 2 : opts.depth;
    var t0 = nowMs();
    var me = st.turn, opp = other(me), list = candidates(st), k, i, v;

    /* ① 내가 바로 5목을 완성할 수 있으면 둔다 */
    var winCell = -1;
    for (k = 0; k < list.length; k++) {
      i = list[k];
      if (st.board[i] !== EMPTY) continue;
      if (longestAt(st.board, i, me) >= NEED) { winCell = i; break; }
    }
    if (winCell >= 0) return mk(st, winCell, 1e9, t0);

    /* ② 상대가 다음 수에 5목을 완성한다 → 그 자리를 막는다(여러 곳이면 가장 값 큰 곳) */
    var blocks = [], bmc = -1, bmv = -Infinity;
    for (k = 0; k < list.length; k++) {
      i = list[k];
      if (st.board[i] !== EMPTY) continue;
      if (longestAt(st.board, i, opp) >= NEED) {
        blocks.push(i);
        v = evalCell(st, i, me);
        if (v > bmv) { bmv = v; bmc = i; }
      }
    }
    if (blocks.length) return mk(st, bmc, bmv, t0);

    /* ③ 내가 열린 4를 만들 수 있으면 만든다 — 상대가 한쪽만 막아도 다음 수에 5목 */
    var fourCell = -1, fourV = -Infinity;
    for (k = 0; k < list.length; k++) {
      i = list[k];
      if (st.board[i] !== EMPTY) continue;
      if (!openFourAt(st.board, i, me)) continue;
      v = evalCell(st, i, me);
      if (v > fourV) { fourV = v; fourCell = i; }
    }
    if (fourCell >= 0) return mk(st, fourCell, fourV, t0);

    /* ④ 상대가 열린 4를 만들 수 있으면 그 자리를 미리 막는다(열린 3 차단) */
    var theirFour = [], tmc = -1, tmv = -Infinity;
    for (k = 0; k < list.length; k++) {
      i = list[k];
      if (st.board[i] !== EMPTY) continue;
      if (openFourAt(st.board, i, opp)) {
        theirFour.push(i);
        v = evalCell(st, i, me);
        if (v > tmv) { tmv = v; tmc = i; }
      }
    }
    if (theirFour.length) return mk(st, tmc, tmv, t0);

    /* ⑤ 1수 점수로 후보 줄 세우기 (시간 예산 안에서) */
    var scored = [];
    var best = -1, bestV = -Infinity, bestTie = Infinity, cut = false;
    for (k = 0; k < list.length; k++) {
      i = list[k];
      if (st.board[i] !== EMPTY) continue;
      v = evalCell(st, i, me);
      scored.push({ i: i, v: v });
      if (v > bestV + 0.0001 || (Math.abs(v - bestV) < 0.0001 && i < bestTie)) { bestV = v; best = i; bestTie = i; }
      if ((k & 31) === 31 && nowMs() - t0 > budget) { cut = true; break; }
    }
    if (best < 0) return null;
    if (cut || depth < 2 || scored.length < 2) return mk(st, best, bestV, t0);

    /* ⑥ 상위 후보만 두어 보고, 그 수 뒤에 상대가 '바로 5목' 또는 '열린 4'를 만들 수 있으면 감점.
       (모든 응수를 점수로 빼면 잡음이 커서, 확실한 위협만 본다) */
    scored.sort(function (x, y) { return (y.v - x.v) || (x.i - y.i); });
    var top = scored.length > TOP_N ? scored.slice(0, TOP_N) : scored;
    var deepBest = top[0].i, deepV = -Infinity, n, child, oppList, j, oppWin, oppFour;
    for (n = 0; n < top.length; n++) {
      if (nowMs() - t0 > budget) break;
      child = clone(st);
      if (!play(child, rowOf(top[n].i), colOf(top[n].i)).ok) continue;
      if (child.over) { deepV = Infinity; deepBest = top[n].i; break; }   /* 그 수로 판을 이긴다 */
      oppList = candidates(child);
      oppWin = false; oppFour = false;
      for (j = 0; j < oppList.length; j++) {
        i = oppList[j];
        if (child.board[i] !== EMPTY) continue;
        if (longestAt(child.board, i, child.turn) >= NEED) { oppWin = true; break; }
        if (!oppFour && openFourAt(child.board, i, child.turn)) oppFour = true;
        if ((j & 31) === 31 && nowMs() - t0 > budget) break;
      }
      if (oppWin) continue;                      /* 두면 상대가 바로 5목 — 후보에서 뺀다 */
      v = top[n].v - (oppFour ? 120000 : 0);
      if (v > deepV + 0.0001 || (Math.abs(v - deepV) < 0.0001 && top[n].i < deepBest)) { deepV = v; deepBest = top[n].i; }
    }
    if (deepV === -Infinity) return mk(st, best, bestV, t0);
    return mk(st, deepBest, deepV, t0);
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
  /* 방송용 요약 — 판·차례·마지막 수·끝난 판 결과(이긴 줄)만 담는다 */
  function pack(st) {
    var o = st.over;
    return {
      b: encodeBoard(st.board),
      t: st.turn,
      k: st.last,
      m: st.mv,
      o: o ? [o.winner, o.reason,
              o.line ? o.line.a : -1,
              o.line ? o.line.s : -1,
              o.line ? o.line.n : 0] : null
    };
  }
  function unpack(v) {
    var st = create();
    st.board = decodeBoard(String(v.b || ''));
    st.turn = v.t === WHITE ? WHITE : BLACK;
    st.last = typeof v.k === 'number' ? v.k : -1;
    st.mv = v.m | 0;
    if (v.o) {
      var line = null;
      if (v.o[2] >= 0) {
        line = { a: v.o[2], s: v.o[3], n: v.o[4], p: v.o[0], cells: cellsOf(v.o[2], v.o[3], v.o[4]) };
      }
      st.over = { winner: v.o[0], reason: v.o[1], line: line };
    }
    return st;
  }

  return {
    N: N, BLACK: BLACK, WHITE: WHITE, EMPTY: EMPTY, NEED: NEED, WINS: WINS, DIRS: DIRS,
    idx: idx, rowOf: rowOf, colOf: colOf, other: other, inb: inb,
    create: create, clone: clone,
    play: play, finish: finish, legalCells: legalCells, isOver: isOver, isEmpty: isEmpty,
    lineAt: lineAt, cellsOf: cellsOf, winLineAt: winLineAt, longestAt: longestAt,
    aiMove: aiMove, evalCell: evalCell, candidates: candidates, shapeValue: shapeValue,
    encodeBoard: encodeBoard, decodeBoard: decodeBoard, pack: pack, unpack: unpack
  };
});
