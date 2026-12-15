/* =============================================================================
   한판 장기 (韓將棋) · 엔진  engine.js
   -----------------------------------------------------------------------------
   정통 한국 장기 규칙을 담은 순수 계산 모듈. 화면(DOM)을 전혀 모르므로
   브라우저와 시험에서 같은 코드를 그대로 돌려 검증한다.

   판     : 9열 × 10행 (x 0~8 왼→오른쪽, y 0~9 위→아래)
   진영   : 초(楚) = 1, 위쪽(파란색), 선공
            한(漢) = 2, 아래쪽(빨간색), 후공 + 덤 1.5점
   궁성   : 초 (3~5, 0~2) / 한 (3~5, 7~9)

   기물   : 궁(1) 사(2) 차(3) 포(4) 마(5) 상(6) 졸/병(7)
   행마
     · 궁·사 : 궁성 안에서 한 칸 — 직선(상하좌우)과 궁성 대각선
     · 차     : 직선으로 끝까지. 궁성 안에서는 대각선으로도 끝까지
     · 포     : 직선(궁성 대각선 포함)으로, 기물 하나를 넘어서만 이동·잡기.
                넘는 기물이 포이거나, 잡으려는 기물이 포이면 안 된다.
     · 마     : 한 칸 직선 + 한 칸 대각선. 첫 직선 칸(멱)이 비어야 한다.
     · 상     : 한 칸 직선 + 두 칸 대각선. 멱 두 칸이 비어야 한다.
                한국 장기는 중국 장기와 달리 강이 없어 강을 자유로이 넘나든다.
     · 졸·병  : 앞으로 한 칸 또는 옆으로 한 칸. 상대 궁성 안에서는 대각선 앞으로도 한 칸.
   금지
     · 자충수 : 자기 궁이 잡히는 수
     · 빅장   : 두 궁이 같은 열에서 마주 보게 되는 수
     · 장군일 때 한수 쉼 금지
   종료
     · 외통수(장군 + 둘 수 없음) · 궁이 잡힘 · 기권 · 시간 초과
   ============================================================================= */
(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.JANGGI_ENGINE = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  var W = 9, H = 10, N = 90;
  var CHO = 1, HAN = 2;
  var K = 1, A = 2, R = 3, C = 4, M = 5, E = 6, P = 7;

  var VAL = { 1: 0, 2: 3, 3: 13, 4: 7, 5: 5, 6: 3, 7: 2 };
  var DANG = 1.5;                       /* 한(漢) 후공 덤 */

  var GLYPH = {
    1: { 1: '楚', 2: '漢' },
    2: { 1: '士', 2: '士' },
    3: { 1: '車', 2: '車' },
    4: { 1: '包', 2: '包' },
    5: { 1: '馬', 2: '馬' },
    6: { 1: '象', 2: '象' },
    7: { 1: '卒', 2: '兵' }
  };
  var KOR = { 1: '궁', 2: '사', 3: '차', 4: '포', 5: '마', 6: '상', 7: '졸' };

  var SC_LIST = ['마상마상', '상마상마', '마상상마', '상마마상'];
  var SC_CH = { '마': M, '상': E };

  var ORTHO = [[0, -1], [0, 1], [-1, 0], [1, 0]];

  /* ── 기본 도우미 ─────────────────────────────────────────── */
  function idx(x, y) { return y * W + x; }
  function xOf(i) { return i % W; }
  function yOf(i) { return (i / W) | 0; }
  function onBoard(x, y) { return x >= 0 && x < W && y >= 0 && y < H; }
  function sideOf(p) { return p >> 4; }
  function typeOf(p) { return p & 15; }
  function mk(s, t) { return (s << 4) | t; }
  function other(s) { return 3 - s; }

  function palaceOrigin(x, y) {
    if (x < 3 || x > 5) return null;
    if (y <= 2) return [3, 0];
    if (y >= 7) return [3, 7];
    return null;
  }
  function onDiag(px, py, x, y) { var a = x - px, b = y - py; return a === b || a + b === 2; }
  /* (x,y)에서 쓸 수 있는 궁성 대각선 방향(단위 벡터) — 궁성 대각선 위의 칸에서만 */
  function diagDirs(x, y) {
    var o = palaceOrigin(x, y);
    if (!o) return [];
    if (!onDiag(o[0], o[1], x, y)) return [];
    var out = [];
    if (x > o[0] && y > o[1]) out.push([-1, -1]);
    if (x < o[0] + 2 && y < o[1] + 2) out.push([1, 1]);
    if (x > o[0] && y < o[1] + 2) out.push([-1, 1]);
    if (x < o[0] + 2 && y > o[1]) out.push([1, -1]);
    return out;
  }
  function inPalaceOf(o, x, y) { return o && x >= o[0] && x <= o[0] + 2 && y >= o[1] && y <= o[1] + 2; }

  /* ── 마·상·졸 공격 표 (도착 칸 → 공격해 올 수 있는 출발 칸) ──────────
     역산 실수를 없애려고, 모든 칸에서 실제 행마를 만들어 표로 뒤집어 둔다. */
  var HATK = [], EATK = [], PATK = [];
  (function buildAttack() {
    var i, d;
    for (i = 0; i < N; i++) { HATK[i] = []; EATK[i] = []; PATK[i] = []; }
    for (i = 0; i < N; i++) {
      var x = xOf(i), y = yOf(i);
      /* 마 — 8방향, 멱 1칸 */
      var ho = [[2, 1], [2, -1], [-2, 1], [-2, -1], [1, 2], [1, -2], [-1, 2], [-1, -2]];
      for (d = 0; d < 8; d++) {
        var dx = ho[d][0], dy = ho[d][1];
        var gx = Math.abs(dx) === 2 ? x + dx / 2 : x;
        var gy = Math.abs(dx) === 2 ? y : y + dy / 2;
        if (!onBoard(gx, gy) || !onBoard(x + dx, y + dy)) continue;
        HATK[idx(x + dx, y + dy)].push({ p: i, g1: idx(gx, gy), g2: -1 });
      }
      /* 상 — 8방향, 멱 2칸 */
      var eo = [[2, 3], [2, -3], [-2, 3], [-2, -3], [3, 2], [3, -2], [-3, 2], [-3, -2]];
      for (d = 0; d < 8; d++) {
        var ex = eo[d][0], ey = eo[d][1];
        var sx = ex > 0 ? 1 : -1, sy = ey > 0 ? 1 : -1;
        var g1x, g1y, g2x, g2y;
        if (Math.abs(ey) === 3) { g1x = x; g1y = y + sy; g2x = x + sx; g2y = y + 2 * sy; }
        else { g1x = x + sx; g1y = y; g2x = x + 2 * sx; g2y = y + sy; }
        var tx = x + ex, ty = y + ey;
        if (!onBoard(g1x, g1y) || !onBoard(g2x, g2y) || !onBoard(tx, ty)) continue;
        EATK[idx(tx, ty)].push({ p: i, g1: idx(g1x, g1y), g2: idx(g2x, g2y), y: ty });
      }
      /* 졸·병 — 양 진영 모두 */
      var sides = [CHO, HAN];
      for (var si = 0; si < 2; si++) {
        var s = sides[si], fwd = s === CHO ? 1 : -1;
        var tg = [[x, y + fwd], [x - 1, y], [x + 1, y]];
        var eo2 = palaceOrigin(x, y);
        var enemyPal = s === CHO ? [3, 7] : [3, 0];
        if (eo2 && onDiag(eo2[0], eo2[1], x, y)) {
          /* 상대 궁성 안에서는 대각선 앞으로도 한 칸 */
          var dirs4 = [[-1, fwd], [1, fwd]];
          for (var dd = 0; dd < 2; dd++) {
            var nx = x + dirs4[dd][0], ny = y + dirs4[dd][1];
            if (inPalaceOf(enemyPal, nx, ny) && inPalaceOf(enemyPal, x, y)) tg.push([nx, ny]);
          }
        }
        for (var t = 0; t < tg.length; t++) {
          if (!onBoard(tg[t][0], tg[t][1])) continue;
          PATK[idx(tg[t][0], tg[t][1])].push({ p: i, s: s });
        }
      }
    }
  })();

  /* ── 판 만들기 ───────────────────────────────────────────── */
  function parseSc(sc) {
    var s = String(sc || '').replace(/[^마상]/g, '');
    if (s.length !== 4) s = '마상마상';
    return [SC_CH[s.charAt(0)], SC_CH[s.charAt(1)], SC_CH[s.charAt(2)], SC_CH[s.charAt(3)]];
  }
  function normalizeSc(sc) {
    var s = String(sc || '').replace(/[^마상]/g, '');
    return s.length === 4 ? s : '마상마상';
  }

  function placeBackRow(b, side, y, sc) {
    var pat = parseSc(sc);
    var row = [R, pat[0], pat[1], A, 0, A, pat[2], pat[3], R];
    for (var x = 0; x < W; x++) if (row[x]) b[idx(x, y)] = mk(side, row[x]);
  }

  function create(sc, opts) {
    opts = opts || {};
    var b = new Int8Array(N);
    var scBy = { 1: normalizeSc(sc && sc[1]), 2: normalizeSc(sc && sc[2]) };
    /* 초 — 위쪽 */
    placeBackRow(b, CHO, 0, scBy[1]);
    b[idx(4, 1)] = mk(CHO, K);
    b[idx(1, 2)] = mk(CHO, C);
    b[idx(7, 2)] = mk(CHO, C);
    [0, 2, 4, 6, 8].forEach(function (x) { b[idx(x, 3)] = mk(CHO, P); });
    /* 한 — 아래쪽 */
    placeBackRow(b, HAN, 9, scBy[2]);
    b[idx(4, 8)] = mk(HAN, K);
    b[idx(1, 7)] = mk(HAN, C);
    b[idx(7, 7)] = mk(HAN, C);
    [0, 2, 4, 6, 8].forEach(function (x) { b[idx(x, 6)] = mk(HAN, P); });

    var kp = [0, 0, 0];
    for (var i = 0; i < N; i++) if (b[i] && typeOf(b[i]) === K) kp[sideOf(b[i])] = i;

    return {
      b: b, turn: opts.first === HAN ? HAN : CHO, last: -1, mv: 0,
      over: null, pass: 0, kp: kp, sc: scBy
    };
  }

  function clone(st) {
    return {
      b: st.b.slice(), turn: st.turn, last: st.last, mv: st.mv,
      over: st.over ? { winner: st.over.winner, reason: st.over.reason } : null,
      pass: st.pass, kp: st.kp.slice(), sc: { 1: st.sc[1], 2: st.sc[2] }
    };
  }

  /* ── 행마 생성 ───────────────────────────────────────────── */
  function push(b, i, j, out) {
    var q = b[j];
    if (q && sideOf(q) === sideOf(b[i])) return;
    out.push({ f: i, t: j });
  }

  function genPalaceStep(b, i, out) {
    var x = xOf(i), y = yOf(i), o = palaceOrigin(x, y);
    if (!o) return;
    for (var d = 0; d < 4; d++) {
      var nx = x + ORTHO[d][0], ny = y + ORTHO[d][1];
      if (inPalaceOf(o, nx, ny)) push(b, i, idx(nx, ny), out);
    }
    var dd = diagDirs(x, y);
    for (var k = 0; k < dd.length; k++) {
      var mx = x + dd[k][0], my = y + dd[k][1];
      if (inPalaceOf(o, mx, my)) push(b, i, idx(mx, my), out);
    }
  }

  function genSlide(b, i, out) {
    var x = xOf(i), y = yOf(i), s = sideOf(b[i]);
    for (var d = 0; d < 4; d++) {
      var dx = ORTHO[d][0], dy = ORTHO[d][1];
      for (var st = 1; st < 10; st++) {
        var nx = x + dx * st, ny = y + dy * st;
        if (!onBoard(nx, ny)) break;
        var j = idx(nx, ny), q = b[j];
        if (!q) { out.push({ f: i, t: j }); continue; }
        if (sideOf(q) !== s) out.push({ f: i, t: j });
        break;
      }
    }
    /* 궁성 대각선 — 차는 대각선으로도 끝까지 */
    var o = palaceOrigin(x, y), dd = diagDirs(x, y);
    for (var k = 0; k < dd.length; k++) {
      for (var st2 = 1; st2 <= 2; st2++) {
        var mx = x + dd[k][0] * st2, my = y + dd[k][1] * st2;
        if (!inPalaceOf(o, mx, my)) break;
        var mj = idx(mx, my), mq = b[mj];
        if (!mq) { out.push({ f: i, t: mj }); continue; }
        if (sideOf(mq) !== s) out.push({ f: i, t: mj });
        break;
      }
    }
  }

  function genCannon(b, i, out) {
    var x = xOf(i), y = yOf(i), s = sideOf(b[i]);
    function ray(dx, dy, maxSt, o) {
      var screen = 0, screenT = 0;
      for (var st = 1; st <= maxSt; st++) {
        var nx = x + dx * st, ny = y + dy * st;
        if (!onBoard(nx, ny)) return;
        if (o && !inPalaceOf(o, nx, ny)) return;
        var j = idx(nx, ny), q = b[j];
        if (!screen) {
          if (q) {
            if (typeOf(q) === C) return;        /* 포는 포를 넘지 못한다 */
            screen = 1; screenT = typeOf(q);
          }
          continue;
        }
        if (!q) { out.push({ f: i, t: j }); continue; }
        if (typeOf(q) !== C && sideOf(q) !== s) out.push({ f: i, t: j });
        return;
      }
    }
    for (var d = 0; d < 4; d++) ray(ORTHO[d][0], ORTHO[d][1], 10, null);
    var o = palaceOrigin(x, y), dd = diagDirs(x, y);
    for (var k = 0; k < dd.length; k++) ray(dd[k][0], dd[k][1], 2, o);
  }

  function genHorse(b, i, out) {
    var x = xOf(i), y = yOf(i);
    var ho = [[2, 1], [2, -1], [-2, 1], [-2, -1], [1, 2], [1, -2], [-1, 2], [-1, -2]];
    for (var d = 0; d < 8; d++) {
      var dx = ho[d][0], dy = ho[d][1];
      var gx = Math.abs(dx) === 2 ? x + dx / 2 : x;
      var gy = Math.abs(dx) === 2 ? y : y + dy / 2;
      var tx = x + dx, ty = y + dy;
      if (!onBoard(tx, ty) || !onBoard(gx, gy)) continue;
      if (b[idx(gx, gy)]) continue;              /* 멱 */
      push(b, i, idx(tx, ty), out);
    }
  }

  function genElephant(b, i, out) {
    var x = xOf(i), y = yOf(i);
    var eo = [[2, 3], [2, -3], [-2, 3], [-2, -3], [3, 2], [3, -2], [-3, 2], [-3, -2]];
    for (var d = 0; d < 8; d++) {
      var ex = eo[d][0], ey = eo[d][1];
      var sx = ex > 0 ? 1 : -1, sy = ey > 0 ? 1 : -1;
      var g1x, g1y, g2x, g2y;
      if (Math.abs(ey) === 3) { g1x = x; g1y = y + sy; g2x = x + sx; g2y = y + 2 * sy; }
      else { g1x = x + sx; g1y = y; g2x = x + 2 * sx; g2y = y + sy; }
      var tx = x + ex, ty = y + ey;
      if (!onBoard(tx, ty) || !onBoard(g1x, g1y) || !onBoard(g2x, g2y)) continue;
      if (b[idx(g1x, g1y)] || b[idx(g2x, g2y)]) continue;      /* 멱 두 칸 */
      /* 한국 장기는 중국 장기와 달리 강이 없어 멱만 비면 강을 넘어도 된다 */
      push(b, i, idx(tx, ty), out);
    }
  }

  function genSoldier(b, i, out) {
    var x = xOf(i), y = yOf(i), s = sideOf(b[i]);
    var fwd = s === CHO ? 1 : -1;
    var tg = [[x, y + fwd], [x - 1, y], [x + 1, y]];
    var enemyPal = s === CHO ? [3, 7] : [3, 0];
    var mine = palaceOrigin(x, y);
    if (mine && onDiag(mine[0], mine[1], x, y) && inPalaceOf(enemyPal, x, y)) {
      /* 상대 궁성 안에서는 궁성 대각선 앞으로만 한 칸 (궁성 밖으로는 못 나간다) */
      if (inPalaceOf(enemyPal, x - 1, y + fwd)) tg.push([x - 1, y + fwd]);
      if (inPalaceOf(enemyPal, x + 1, y + fwd)) tg.push([x + 1, y + fwd]);
    }
    for (var t = 0; t < tg.length; t++) {
      if (!onBoard(tg[t][0], tg[t][1])) continue;
      push(b, i, idx(tg[t][0], tg[t][1]), out);
    }
  }

  function pieceMoves(b, i, out) {
    var p = b[i];
    if (!p) return out;
    switch (typeOf(p)) {
      case K: case A: genPalaceStep(b, i, out); break;
      case R: genSlide(b, i, out); break;
      case C: genCannon(b, i, out); break;
      case M: genHorse(b, i, out); break;
      case E: genElephant(b, i, out); break;
      case P: genSoldier(b, i, out); break;
    }
    return out;
  }

  function pseudoMoves(b, side) {
    var out = [];
    for (var i = 0; i < N; i++) {
      var p = b[i];
      if (p && sideOf(p) === side) pieceMoves(b, i, out);
    }
    return out;
  }

  /* ── 장군 판정 ───────────────────────────────────────────── */
  function atk(b, s, k) {
    if (!b[k] || sideOf(b[k]) !== s) return true;          /* 궁이 이미 없다 */
    var x0 = xOf(k), y0 = yOf(k), enemy = other(s), i, e, q;
    /* 직선 — 차, 포(기물 하나를 넘어서) */
    for (var d = 0; d < 4; d++) {
      var dx = ORTHO[d][0], dy = ORTHO[d][1], screen = 0, screenT = 0;
      for (var st = 1; st < 10; st++) {
        var nx = x0 + dx * st, ny = y0 + dy * st;
        if (!onBoard(nx, ny)) break;
        q = b[idx(nx, ny)];
        if (!q) continue;
        if (!screen) {
          if (sideOf(q) === enemy && typeOf(q) === R) return true;
          screen = 1; screenT = typeOf(q);
        } else {
          if (sideOf(q) === enemy && typeOf(q) === C && screenT !== C) return true;
          break;
        }
      }
    }
    /* 궁성 대각선 — 차, 포 */
    var dd = diagDirs(x0, y0);
    for (var d2 = 0; d2 < dd.length; d2++) {
      var dx2 = dd[d2][0], dy2 = dd[d2][1], scr = 0, scrT = 0;
      for (var s2 = 1; s2 <= 2; s2++) {
        var nx2 = x0 + dx2 * s2, ny2 = y0 + dy2 * s2;
        if (!onBoard(nx2, ny2)) break;
        q = b[idx(nx2, ny2)];
        if (!q) continue;
        if (!scr) {
          if (sideOf(q) === enemy && typeOf(q) === R) return true;
          scr = 1; scrT = typeOf(q);
        } else {
          if (sideOf(q) === enemy && typeOf(q) === C && scrT !== C) return true;
          break;
        }
      }
    }
    /* 마 */
    var L = HATK[k];
    for (i = 0; i < L.length; i++) {
      e = L[i]; q = b[e.p];
      if (q && sideOf(q) === enemy && typeOf(q) === M && !b[e.g1]) return true;
    }
    /* 상 — 멱 두 칸만 비어 있으면 강 건너에서도 궁을 노린다 */
    L = EATK[k];
    for (i = 0; i < L.length; i++) {
      e = L[i]; q = b[e.p];
      if (!q || sideOf(q) !== enemy || typeOf(q) !== E) continue;
      if (b[e.g1] || b[e.g2]) continue;
      return true;
    }
    /* 졸·병 */
    L = PATK[k];
    for (i = 0; i < L.length; i++) {
      e = L[i]; q = b[e.p];
      if (q && sideOf(q) === enemy && typeOf(q) === P && e.s === enemy) return true;
    }
    /* 궁·사 — 궁성 안에서 한 칸 붙으면 궁을 잡을 수 있다 */
    var pal = palaceOrigin(x0, y0);
    if (pal) {
      for (i = 0; i < 4; i++) {
        var ax = x0 + ORTHO[i][0], ay = y0 + ORTHO[i][1];
        if (!inPalaceOf(pal, ax, ay)) continue;
        q = b[idx(ax, ay)];
        if (q && sideOf(q) === enemy && (typeOf(q) === A || typeOf(q) === K)) return true;
      }
      var dg = diagDirs(x0, y0);
      for (i = 0; i < dg.length; i++) {
        var bx = x0 + dg[i][0], by = y0 + dg[i][1];
        if (!inPalaceOf(pal, bx, by)) continue;
        q = b[idx(bx, by)];
        if (q && sideOf(q) === enemy && (typeOf(q) === A || typeOf(q) === K)) return true;
      }
    }
    return false;
  }

  /* 빅장 — 두 궁이 같은 열에서 사이에 아무것도 없이 마주 봄 */
  function facing(b, kp) {
    var k1 = kp[1], k2 = kp[2];
    if (!b[k1] || !b[k2]) return false;
    var x1 = xOf(k1), x2 = xOf(k2);
    if (x1 !== x2) return false;
    var y1 = yOf(k1), y2 = yOf(k2);
    var lo = Math.min(y1, y2), hi = Math.max(y1, y2);
    for (var y = lo + 1; y < hi; y++) if (b[idx(x1, y)]) return false;
    return true;
  }

  function inCheck(st) {
    return atk(st.b, st.turn, st.kp[st.turn]);
  }
  function inCheckSide(st, s) {
    return atk(st.b, s, st.kp[s]);
  }

  /* ── 수 두기 ─────────────────────────────────────────────── */
  function make(st, mv) {
    var b = st.b, p = b[mv.f], cap = b[mv.t];
    b[mv.f] = 0; b[mv.t] = p;
    var s = sideOf(p), kpOld = -1;
    if (typeOf(p) === K) { kpOld = st.kp[s]; st.kp[s] = mv.t; }
    return { p: p, cap: cap, kpOld: kpOld };
  }
  function unmake(st, mv, u) {
    st.b[mv.f] = u.p; st.b[mv.t] = u.cap;
    if (u.kpOld >= 0) st.kp[sideOf(u.p)] = u.kpOld;
  }

  function legalMoves(st) {
    var s = st.turn, ps = pseudoMoves(st.b, s), out = [];
    for (var i = 0; i < ps.length; i++) {
      var mv = ps[i], u = make(st, mv);
      if (!facing(st.b, st.kp) && !atk(st.b, s, st.kp[s])) out.push(mv);
      unmake(st, mv, u);
    }
    return out;
  }
  function legalTargets(st, f) {
    var ps = [], out = [], s = st.turn;
    if (!st.b[f] || sideOf(st.b[f]) !== s) return out;
    pieceMoves(st.b, f, ps);
    for (var i = 0; i < ps.length; i++) {
      var mv = ps[i], u = make(st, mv);
      if (!facing(st.b, st.kp) && !atk(st.b, s, st.kp[s])) out.push(mv.t);
      unmake(st, mv, u);
    }
    return out;
  }
  function isLegalMove(st, f, t) { return legalTargets(st, f).indexOf(t) >= 0; }

  /* 수를 둔다 — 실제 대국용. 끝났으면 st.over 를 채운다. */
  function apply(st, mv) {
    if (st.over) return { ok: false, why: 'over' };
    if (!mv || mv.f == null || mv.t == null) return { ok: false, why: 'bad' };
    if (!isLegalMove(st, mv.f, mv.t)) return { ok: false, why: 'illegal' };
    var mover = st.turn;
    var u = make(st, mv);
    var capT = u.cap ? typeOf(u.cap) : 0;
    st.last = mv.t; st.mv++; st.pass = 0;
    st.turn = other(mover);
    var res = { ok: true, mover: mover, cap: u.cap, capT: capT, check: false };
    if (u.cap && capT === K) {
      st.over = { winner: mover, reason: 'capture' };
      res.over = st.over; return res;
    }
    var checked = atk(st.b, st.turn, st.kp[st.turn]);
    res.check = checked;
    var lm = legalMoves(st);
    if (!lm.length) {
      st.over = { winner: mover, reason: checked ? 'mate' : 'stale' };
      res.over = st.over;
    }
    return res;
  }

  /* 한수 쉼 — 장군이 아닐 때만 */
  function passTurn(st) {
    if (st.over) return { ok: false, why: 'over' };
    if (atk(st.b, st.turn, st.kp[st.turn])) return { ok: false, why: 'check' };
    st.pass = (st.pass || 0) + 1;
    st.turn = other(st.turn);
    if (st.pass >= 3) {
      st.over = { winner: 0, reason: 'pass' };
      return { ok: true, over: st.over };
    }
    return { ok: true };
  }

  function finish(st, winner, reason) {
    st.over = { winner: winner | 0, reason: reason || 'resign' };
    return st.over;
  }

  /* ── 점수 ─────────────────────────────────────────────────── */
  function rawScore(b) {
    var sc = { 1: 0, 2: 0 };
    for (var i = 0; i < N; i++) {
      var p = b[i];
      if (!p) continue;
      var t = typeOf(p);
      if (t === K) continue;
      sc[sideOf(p)] += VAL[t] || 0;
    }
    return sc;
  }
  function score(st) {
    var sc = rawScore(st.b);
    return { cho: sc[1], han: sc[2] + DANG };
  }
  function scoreText(st) {
    var s = score(st);
    return { cho: s.cho.toFixed(1), han: s.han.toFixed(1) };
  }

  /* ── 기보 표기 ───────────────────────────────────────────── */
  function notate(pieceP, f, t, cap) {
    var s = sideOf(pieceP), gl = GLYPH[typeOf(pieceP)][s];
    var head = gl + ' ' + (xOf(f) + 1) + '·' + (yOf(f) + 1);
    var tail = '→' + (xOf(t) + 1) + '·' + (yOf(t) + 1);
    return head + tail + (cap ? 'x' : '');
  }

  /* ── 압축(온라인 전송) ───────────────────────────────────── */
  function pack(st) {
    var s = '';
    for (var i = 0; i < N; i++) s += String.fromCharCode(48 + st.b[i]);
    return {
      b: s, t: st.turn, l: st.last, m: st.mv, p: st.pass,
      o: st.over ? [st.over.winner, st.over.reason] : null,
      s1: st.sc[1], s2: st.sc[2]
    };
  }
  function unpack(o) {
    if (!o || typeof o.b !== 'string' || o.b.length !== N) return null;
    var b = new Int8Array(N);
    for (var i = 0; i < N; i++) b[i] = o.b.charCodeAt(i) - 48;
    var kp = [0, 0, 0];
    for (i = 0; i < N; i++) if (b[i] && typeOf(b[i]) === K) kp[sideOf(b[i])] = i;
    return {
      b: b, turn: o.t === HAN ? HAN : CHO, last: o.l == null ? -1 : o.l,
      mv: o.m | 0, pass: o.p | 0,
      over: o.o ? { winner: o.o[0] | 0, reason: o.o[1] } : null,
      kp: kp, sc: { 1: normalizeSc(o.s1), 2: normalizeSc(o.s2) }
    };
  }

  /* ── 평가 · 탐색(AI) ─────────────────────────────────────── */
  var MATE = 100000;

  function evalFor(st, s) {
    var b = st.b, v = 0;
    for (var i = 0; i < N; i++) {
      var p = b[i];
      if (!p) continue;
      var t = typeOf(p), sd = sideOf(p), val = VAL[t] || 0;
      if (t === P) {
        var y = yOf(i);
        var adv = sd === CHO ? y : (9 - y);
        val += adv * 0.3;
        if (xOf(i) === 4) val += 0.2;
      } else if (t === R || t === C) {
        var xx = xOf(i);
        if (xx === 4) val += 0.6;
      } else if (t === M || t === E) {
        val += (4 - Math.abs(xOf(i) - 4)) * 0.08;
      }
      v += (sd === s ? 1 : -1) * val;
    }
    return v;
  }

  function orderMoves(b, moves, s) {
    for (var i = 0; i < moves.length; i++) {
      var mv = moves[i], q = b[mv.t];
      mv._s = q ? (VAL[typeOf(q)] || 0) * 16 - (VAL[typeOf(b[mv.f])] || 0) : 0;
    }
    moves.sort(function (a, c) { return c._s - a._s; });
    return moves;
  }

  function negamax(st, depth, alpha, beta, s, ctx) {
    ctx.nodes++;
    if ((ctx.nodes & 255) === 0 && Date.now() > ctx.deadline) { ctx.stop = true; }
    if (ctx.stop) return 0;
    if (depth <= 0) return evalFor(st, s);
    var moves = legalMoves(st);
    if (!moves.length) return -MATE + (12 - depth);
    orderMoves(st.b, moves, s);
    var best = -MATE * 2;
    for (var i = 0; i < moves.length; i++) {
      var mv = moves[i], u = make(st, mv), sc;
      if (u.cap && typeOf(u.cap) === K) sc = MATE - (12 - depth);
      else sc = -negamax(st, depth - 1, -beta, -alpha, other(s), ctx);
      unmake(st, mv, u);
      if (ctx.stop) return best === -MATE * 2 ? 0 : best;
      if (sc > best) best = sc;
      if (best > alpha) alpha = best;
      if (alpha >= beta) break;
    }
    return best;
  }

  var LEVEL_DEPTH = { '초급': 2, '중급': 4, '고급': 6 };
  var LEVEL_MS = { '초급': 450, '중급': 900, '고급': 1600 };

  function bestMove(st, opt) {
    opt = opt || {};
    var level = opt.level || '중급';
    var maxDepth = opt.depth || LEVEL_DEPTH[level] || 3;
    var ms = opt.ms || LEVEL_MS[level] || 900;
    var root = legalMoves(st);
    if (!root.length) return null;
    if (root.length === 1) return root[0];
    orderMoves(st.b, root, st.turn);
    var t0 = Date.now();
    var ctx = { deadline: t0 + ms, nodes: 0, stop: false };
    var best = root[0];
    for (var d = 1; d <= maxDepth; d++) {
      var alpha = -MATE * 2, beta = MATE * 2, cur = null, curSc = -MATE * 2;
      for (var i = 0; i < root.length; i++) {
        var mv = root[i], u = make(st, mv), sc;
        if (u.cap && typeOf(u.cap) === K) sc = MATE;
        else sc = -negamax(st, d - 1, -beta, -alpha, other(st.turn), ctx);
        unmake(st, mv, u);
        if (ctx.stop) break;
        if (sc > curSc) { curSc = sc; cur = mv; }
        if (sc > alpha) alpha = sc;
      }
      if (ctx.stop) break;
      if (cur) {
        best = cur;
        var at = root.indexOf(cur);
        if (at > 0) { root.splice(at, 1); root.unshift(cur); }
      }
      if (curSc >= MATE - 100) break;
    }
    if (opt.debug) return { mv: best, nodes: ctx.nodes, ms: Date.now() - t0, depth: maxDepth };
    /* 초급은 가끔 다른 수도 둔다 — 사람처럼 */
    if (level === '초급' && Math.random() < 0.30 && root.length > 1) {
      return root[1 + Math.floor(Math.random() * (root.length - 1))];
    }
    return best;
  }

  /* ── 바깥에 내보내는 것 ──────────────────────────────────── */
  return {
    W: W, H: H, N: N, CHO: CHO, HAN: HAN,
    K: K, A: A, R: R, C: C, M: M, E: E, P: P,
    VAL: VAL, DANG: DANG, GLYPH: GLYPH, KOR: KOR, SC_LIST: SC_LIST,
    idx: idx, xOf: xOf, yOf: yOf, sideOf: sideOf, typeOf: typeOf, mk: mk, other: other,
    create: create, clone: clone,
    pseudoMoves: pseudoMoves, legalMoves: legalMoves, legalTargets: legalTargets,
    isLegalMove: isLegalMove, apply: apply, passTurn: passTurn, finish: finish,
    atk: atk, inCheck: inCheck, inCheckSide: inCheckSide, facing: facing,
    rawScore: rawScore, score: score, scoreText: scoreText,
    notate: notate, normalizeSc: normalizeSc,
    pack: pack, unpack: unpack,
    bestMove: bestMove, evalFor: evalFor,
    palaceOrigin: palaceOrigin, diagDirs: diagDirs
  };
});
