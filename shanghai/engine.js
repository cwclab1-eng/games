/* =============================================================================
   한판 상하이 — 순수 게임 로직 (engine.js)   ※ DOM·Canvas 에 의존하지 않는다
   -----------------------------------------------------------------------------
   · 표준 144패: 만수(1~9×4)·통수(1~9×4)·삭수(1~9×4) = 108
                 풍패(東南西北×4) = 16 · 삼원패(中發白×4) = 12
                 화패(春·夏·秋·冬 4장 — 한 그룹 서로 짝 가능) +
                 화패(梅·蘭·菊·竹 4장 — 한 그룹 서로 짝 가능) = 8   → 144패(72쌍)
   · 좌표: x·y 는 '반칸(half-tile)' 단위 정수, 패 하나는 가로 2·세로 2 반칸.
   · 자유패(free): 위층(z+1)에 |dx|<2 && |dy|<2 로 겹치는 패가 없고,
                   같은 층(z)의 왼쪽(dx==-2, |dy|<2) 또는 오른쪽(dx==+2, |dy|<2) 중
                   적어도 한쪽이 완전히 비어 있으면 자유패.
   · 역생성 보장: 지금 상태에서 '동시에 자유'인 두 패를 골라 지워 가며 72쌍 순서를 만든 뒤
                  그 순서에 맞춰 같은 짝의 패(화패는 그룹 안)를 배정 → 100% 풀이 가능.
   ============================================================================= */
(function (root) {
  'use strict';
  if (root.SH_ENGINE) return;

  var SUITS = ['m', 'p', 's'];                 // 만(m) · 통(p) · 삭(s)
  var WINDS = ['E', 'S', 'W', 'N'];            // 東 南 西 北
  var DRAGONS = ['R', 'G', 'B'];               // 中 發 白
  var SEASONS = ['sp', 'su', 'au', 'wi'];      // 春夏秋冬
  var FLOWERS = ['pl', 'or', 'ch', 'ba'];      // 梅蘭菊竹

  /* ── 난수 (seed 고정 가능) ───────────────────────────────────────────── */
  function mulberry32(a) {
    a = a >>> 0;
    return function () {
      a = (a + 0x6D2B79F5) | 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function shuffleArr(arr, rng) {
    for (var i = arr.length - 1; i > 0; i--) {
      var j = Math.floor(rng() * (i + 1));
      var t = arr[i]; arr[i] = arr[j]; arr[j] = t;
    }
    return arr;
  }

  /* ── 패 종류 ───────────────────────────────────────────────────────────── */
  function groupOf(k) {
    if (k.charAt(0) === 'f') return 'season';
    if (k.charAt(0) === 'h') return 'flower';
    return k;
  }
  function isSeason(k) { return k.charAt(0) === 'f'; }
  function isFlower(k) { return k.charAt(0) === 'h'; }
  function canMatch(a, b) {
    if (!a || !b) return false;
    if (a === b) return true;
    if (isSeason(a) && isSeason(b)) return true;
    if (isFlower(a) && isFlower(b)) return true;
    return false;
  }
  function fullDeck() {
    var d = [], s, n, i, k;
    for (s = 0; s < SUITS.length; s++) for (n = 1; n <= 9; n++) for (i = 0; i < 4; i++) d.push(SUITS[s] + n);
    for (k = 0; k < WINDS.length; k++) for (i = 0; i < 4; i++) d.push('w' + WINDS[k]);
    for (k = 0; k < DRAGONS.length; k++) for (i = 0; i < 4; i++) d.push('d' + DRAGONS[k]);
    for (k = 0; k < SEASONS.length; k++) d.push('f' + SEASONS[k]);
    for (k = 0; k < FLOWERS.length; k++) d.push('h' + FLOWERS[k]);
    return d;
  }
  /* 짝 정체성 72개 — 일반 패 27종×2쌍 + 풍패 4종×2쌍 + 삼원패 3종×2쌍 + 계절 2쌍 + 화초 2쌍 = 72 */
  function pairIdentities() {
    var out = [], s, n, k, i;
    for (s = 0; s < SUITS.length; s++) for (n = 1; n <= 9; n++) for (i = 0; i < 2; i++) out.push({ t: 'same', id: SUITS[s] + n });
    for (k = 0; k < WINDS.length; k++) for (i = 0; i < 2; i++) out.push({ t: 'same', id: 'w' + WINDS[k] });
    for (k = 0; k < DRAGONS.length; k++) for (i = 0; i < 2; i++) out.push({ t: 'same', id: 'd' + DRAGONS[k] });
    out.push({ t: 'season' }); out.push({ t: 'season' });
    out.push({ t: 'flower' }); out.push({ t: 'flower' });
    return out;
  }

  /* ── 좌표·점유 ─────────────────────────────────────────────────────────── */
  function pkey(x, y, z) { return (z << 12) | (y << 6) | x; }   // x,y < 64, z < 16
  function positionsOf(layout) {
    var pos = [];
    layout.layers.forEach(function (ly, z) {
      ly.rows.forEach(function (row, r) {
        for (var c = 0; c < row.length; c++) {
          if (row.charAt(c) === '#') pos.push({ x: ly.ox + 2 * c, y: ly.oy + 2 * r, z: z });
        }
      });
    });
    return pos;
  }
  /* 점유 Set(occ)으로 자유패 여부 — 규칙 그대로 */
  function isFreeXYZ(occ, x, y, z) {
    var dx, dy;
    for (dx = -1; dx <= 1; dx++) for (dy = -1; dy <= 1; dy++) {
      if (occ.has(pkey(x + dx, y + dy, z + 1))) return false;        // 위층에 겹치는 패
    }
    var left = occ.has(pkey(x - 2, y - 1, z)) || occ.has(pkey(x - 2, y, z)) || occ.has(pkey(x - 2, y + 1, z));
    if (!left) return true;                                           // 왼쪽이 완전히 비어 있음
    var right = occ.has(pkey(x + 2, y - 1, z)) || occ.has(pkey(x + 2, y, z)) || occ.has(pkey(x + 2, y + 1, z));
    return !right;                                                    // 오른쪽도 막혀 있으면 못 누름
  }
  function occOf(tiles, alive) {
    var occ = new Set();
    for (var i = 0; i < tiles.length; i++) if (alive[i]) occ.add(pkey(tiles[i].x, tiles[i].y, tiles[i].z));
    return occ;
  }

  /* 역생성: '동시에 자유'인 두 패를 골라 지워 가며 쌍 순서를 만든다 (무작위 백트래킹).
     posList: [{x,y,z}] — 반환: [[i,j], ...] (posList 인덱스), 실패 시 null */
  function findSequence(posList, rng, budget, tries) {
    var n = posList.length;
    if (n % 2 !== 0) return null;
    budget = budget || 90000; tries = tries || 40;
    var xs = new Array(n), ys = new Array(n), zs = new Array(n), i;
    for (i = 0; i < n; i++) { xs[i] = posList[i].x; ys[i] = posList[i].y; zs[i] = posList[i].z; }
    for (var attempt = 0; attempt < tries; attempt++) {
      var alive = new Uint8Array(n); alive.fill(1);
      var occ = new Set();
      for (i = 0; i < n; i++) occ.add(pkey(xs[i], ys[i], zs[i]));
      var nodes = 0, aborted = false;
      var frees = function () {
        var out = [];
        for (var t = 0; t < n; t++) if (alive[t] && isFreeXYZ(occ, xs[t], ys[t], zs[t])) out.push(t);
        return out;
      };
      var dfs = function (rem) {
        if (rem === 0) return [];
        if (++nodes > budget) { aborted = true; return null; }
        var fr = frees();
        shuffleArr(fr, rng);
        var lim = Math.min(fr.length, 12);
        for (var a = 0; a < lim; a++) {
          var ia = fr[a];
          alive[ia] = 0; occ.delete(pkey(xs[ia], ys[ia], zs[ia]));
          var lim2 = Math.min(fr.length, a + 13);
          for (var b = a + 1; b < lim2; b++) {
            var ib = fr[b];
            alive[ib] = 0; occ.delete(pkey(xs[ib], ys[ib], zs[ib]));
            var r = dfs(rem - 2);
            if (r) { r.unshift([ia, ib]); alive[ia] = 1; alive[ib] = 1; occ.add(pkey(xs[ia], ys[ia], zs[ia])); occ.add(pkey(xs[ib], ys[ib], zs[ib])); return r; }
            alive[ib] = 1; occ.add(pkey(xs[ib], ys[ib], zs[ib]));
            if (aborted) break;
          }
          alive[ia] = 1; occ.add(pkey(xs[ia], ys[ia], zs[ia]));
          if (aborted) return null;
        }
        return null;
      };
      var res = dfs(n);
      if (res) return res;
    }
    return null;
  }

  function computeDims(tiles) {
    var maxX = 0, maxY = 0, maxZ = 0;
    for (var i = 0; i < tiles.length; i++) {
      if (tiles[i].x + 2 > maxX) maxX = tiles[i].x + 2;
      if (tiles[i].y + 2 > maxY) maxY = tiles[i].y + 2;
      if (tiles[i].z > maxZ) maxZ = tiles[i].z;
    }
    return { w: maxX, h: maxY, maxZ: maxZ };
  }

  /* ── 보드 생성 (역생성 · 100% 풀이 보장) ──────────────────────────────── */
  function generateBoard(layout, opts) {
    opts = opts || {};
    var seed = (opts.seed == null) ? ((Date.now() ^ Math.floor(Math.random() * 0x7fffffff)) >>> 0) : (opts.seed >>> 0);
    var rng = mulberry32(seed);
    var all = positionsOf(layout);
    if (all.length !== 144 && all.length % 2 !== 0) return null;
    var seq = findSequence(all, rng);
    if (!seq) return null;
    var light = (opts.tiles === 72) && all.length === 144;
    var newPos = [], seq2 = [], k;
    if (light) {
      var keep = seq.slice(36);                    // 앞 36쌍(72패)을 덜어 낸 자리 = 남은 72패
      keep.forEach(function (p) {
        seq2.push([newPos.length, newPos.length + 1]);
        newPos.push(all[p[0]]); newPos.push(all[p[1]]);
      });
    } else {
      newPos = all;
      seq2 = seq;
    }
    var pairs = seq2.length;
    var ids = shuffleArr(pairIdentities(), rng).slice(0, pairs);
    var seasonPool = shuffleArr(SEASONS.slice(), rng);
    var flowerPool = shuffleArr(FLOWERS.slice(), rng);
    var tiles = newPos.map(function (p, idx) { return { i: idx, x: p.x, y: p.y, z: p.z, kind: '', alive: true }; });
    ids.forEach(function (id, q) {
      var a = seq2[q][0], b = seq2[q][1];
      if (id.t === 'same') { tiles[a].kind = id.id; tiles[b].kind = id.id; }
      else if (id.t === 'season') { tiles[a].kind = 'f' + seasonPool.pop(); tiles[b].kind = 'f' + seasonPool.pop(); }
      else { tiles[a].kind = 'h' + flowerPool.pop(); tiles[b].kind = 'h' + flowerPool.pop(); }
    });
    return {
      stageId: layout.id, theme: layout.theme, layout: layout,
      tiles: tiles, solution: seq2.map(function (p) { return [p[0], p[1]]; }),
      dims: computeDims(tiles), mode: light ? 'light' : 'full', seed: seed, total: tiles.length
    };
  }

  /* 생성한 보드의 해답 순서를 그대로 재생해 '풀이 가능'을 검증 (구성적 증명) */
  function verifyConstructive(board) {
    var t = board.tiles, n = t.length;
    var alive = new Uint8Array(n);
    var remain = 0;
    for (var ai = 0; ai < n; ai++) { alive[ai] = t[ai].alive ? 1 : 0; if (alive[ai]) remain++; }
    var occ = occOf(t, alive);
    if (!board.solution || board.solution.length * 2 !== remain) return false;
    for (var k = 0; k < board.solution.length; k++) {
      var a = board.solution[k][0], b = board.solution[k][1];
      if (a === b || !alive[a] || !alive[b]) return false;
      if (!isFreeXYZ(occ, t[a].x, t[a].y, t[a].z)) return false;
      if (!isFreeXYZ(occ, t[b].x, t[b].y, t[b].z)) return false;
      if (!canMatch(t[a].kind, t[b].kind)) return false;
      alive[a] = 0; alive[b] = 0;
      occ.delete(pkey(t[a].x, t[a].y, t[a].z)); occ.delete(pkey(t[b].x, t[b].y, t[b].z));
      remain -= 2;
    }
    return remain === 0;
  }

  /* 독립 해법 — 역생성 보장과 별개로 보드가 정말 풀리는지 교차 검증하는 몬테카를로 풀이.
     매 시도마다 자유패 쌍을 무작위로 골라 끝까지 지워 본다. 매칭 선택 성향을 3가지로
     번갈아(① 짝 적은 패 우선 ② 위층 패 우선 ③ 완전 무작위) 여러 번 시도한다. */
  function solveBoard(board, opts) {
    opts = opts || {};
    var restarts = opts.restarts || 300;
    var rounds = opts.rounds || 3;
    var baseSeed = opts.seed == null ? 0x51ed270b : (opts.seed >>> 0);
    var t = board.tiles, n = t.length;
    var xs = new Array(n), ys = new Array(n), zs = new Array(n), cls = new Array(n), i, q;
    for (i = 0; i < n; i++) { xs[i] = t[i].x; ys[i] = t[i].y; zs[i] = t[i].z; cls[i] = groupOf(t[i].kind); }
    var tries = 0;
    for (var round = 0; round < rounds; round++) {
      var rng = mulberry32((baseSeed + Math.imul(round, 0x9e3779b1)) >>> 0);
      for (var r = 0; r < restarts; r++) {
        tries++;
        var mode = (r + round) % 3;
        var alive = new Uint8Array(n); alive.fill(1);
        var occ = new Set(); for (i = 0; i < n; i++) occ.add(pkey(xs[i], ys[i], zs[i]));
        var remain = n, ok = true;
        while (remain > 0) {
          var free = [];
          for (q = 0; q < n; q++) if (alive[q] && isFreeXYZ(occ, xs[q], ys[q], zs[q])) free.push(q);
          shuffleArr(free, rng);
          var by = {}, kk;
          for (q = 0; q < free.length; q++) { kk = cls[free[q]]; (by[kk] = by[kk] || []).push(free[q]); }
          var pairs = [];
          for (var g in by) {
            var L = by[g];
            if (L.length < 2) continue;
            for (var a = 0; a < L.length; a++) for (var c = a + 1; c < L.length; c++) pairs.push([L[a], L[c], L.length]);
          }
          if (!pairs.length) { ok = false; break; }
          var pick;
          if (mode === 2) {
            pick = pairs[Math.floor(rng() * pairs.length)];
          } else if (mode === 1) {
            var best = null, bs = 1e9;
            for (var pi = 0; pi < pairs.length; pi++) {
              var pr = pairs[pi];
              var sc = pr[2] - (zs[pr[0]] + zs[pr[1]]) * 1.2 + rng() * 2;
              if (sc < bs) { bs = sc; best = pr; }
            }
            pick = best;
          } else {
            var bestA = null, bsA = 1e9;
            for (var pj = 0; pj < pairs.length; pj++) {
              var p2 = pairs[pj];
              var scA = p2[2] + rng() * 1.5;
              if (scA < bsA) { bsA = scA; bestA = p2; }
            }
            pick = bestA;
          }
          alive[pick[0]] = 0; alive[pick[1]] = 0; remain -= 2;
          occ.delete(pkey(xs[pick[0]], ys[pick[0]], zs[pick[0]])); occ.delete(pkey(xs[pick[1]], ys[pick[1]], zs[pick[1]]));
        }
        if (ok) return { ok: true, tries: tries, mode: mode, aborted: false };
      }
    }
    return { ok: false, tries: tries, mode: -1, aborted: true };
  }

  /* ── 현재 상태의 자유패 · 짝 ───────────────────────────────────────────── */
  function freeFlags(board) {
    var t = board.tiles, n = t.length;
    var alive = new Uint8Array(n); for (var i = 0; i < n; i++) alive[i] = t[i].alive ? 1 : 0;
    var occ = occOf(t, alive);
    var f = new Uint8Array(n);
    for (i = 0; i < n; i++) if (t[i].alive && isFreeXYZ(occ, t[i].x, t[i].y, t[i].z)) f[i] = 1;
    return f;
  }
  function countPairs(board, freeArr) {
    var t = board.tiles, n = t.length, f = freeArr || freeFlags(board);
    var cnt = {};
    for (var i = 0; i < n; i++) if (t[i].alive && f[i]) { var g = groupOf(t[i].kind); cnt[g] = (cnt[g] || 0) + 1; }
    var pairs = 0;
    for (var g2 in cnt) pairs += Math.floor(cnt[g2] / 2);
    return pairs;
  }
  function matchablePairs(board, freeArr) {
    var t = board.tiles, n = t.length, f = freeArr || freeFlags(board);
    var by = {}, i;
    for (i = 0; i < n; i++) if (t[i].alive && f[i]) { var g = groupOf(t[i].kind); (by[g] = by[g] || []).push(i); }
    var out = [];
    for (var g2 in by) {
      var l = by[g2];
      for (i = 0; i + 1 < l.length; i += 2) out.push([l[i], l[i + 1]]);
    }
    return out;
  }
  function aliveCount(board) { var c = 0; for (var i = 0; i < board.tiles.length; i++) if (board.tiles[i].alive) c++; return c; }
  /* 힌트 — 해답 순서에서 아직 살아 있고 둘 다 자유로운 첫 쌍(항상 유효) → 없으면 아무 자유 짝 */
  function findHint(board) {
    var t = board.tiles, f = freeFlags(board), k;
    for (k = 0; k < board.solution.length; k++) {
      var a = board.solution[k][0], b = board.solution[k][1];
      if (t[a].alive && t[b].alive && f[a] && f[b] && canMatch(t[a].kind, t[b].kind)) return [a, b];
    }
    var mp = matchablePairs(board, f);
    return mp.length ? mp[0] : null;
  }

  /* ── 섞기 — 남은 패의 위치 위에 '풀리는 순서'를 새로 만들어 패를 다시 배정 ─ */
  function shuffleBoard(board, seed) {
    var t = board.tiles, n = t.length, i;
    var aliveIdx = [];
    for (i = 0; i < n; i++) if (t[i].alive) aliveIdx.push(i);
    if (aliveIdx.length < 4) return false;
    var rng = mulberry32(seed == null ? ((Date.now() ^ 0x5bd1e995) >>> 0) : (seed >>> 0));
    var posList = aliveIdx.map(function (q) { return { x: t[q].x, y: t[q].y, z: t[q].z }; });
    var seq = findSequence(posList, rng, 120000, 50);
    if (!seq) return false;
    var sameCnt = {}, seasonL = [], flowerL = [];
    aliveIdx.forEach(function (q) {
      var kind = t[q].kind;
      if (isSeason(kind)) seasonL.push(kind);
      else if (isFlower(kind)) flowerL.push(kind);
      else sameCnt[kind] = (sameCnt[kind] || 0) + 1;
    });
    var ids = [];
    for (var kind2 in sameCnt) for (i = 0; i < Math.floor(sameCnt[kind2] / 2); i++) ids.push({ t: 'same', id: kind2 });
    shuffleArr(seasonL, rng); for (i = 0; i + 1 < seasonL.length; i += 2) ids.push({ t: 'pair', a: seasonL[i], b: seasonL[i + 1] });
    shuffleArr(flowerL, rng); for (i = 0; i + 1 < flowerL.length; i += 2) ids.push({ t: 'pair', a: flowerL[i], b: flowerL[i + 1] });
    shuffleArr(ids, rng);
    seq.forEach(function (p, q) {
      var a = aliveIdx[p[0]], b = aliveIdx[p[1]], id = ids[q];
      if (id.t === 'same') { t[a].kind = id.id; t[b].kind = id.id; }
      else { t[a].kind = id.a; t[b].kind = id.b; }
    });
    board.solution = seq.map(function (p) { return [aliveIdx[p[0]], aliveIdx[p[1]]]; });
    return true;
  }

  root.SH_ENGINE = {
    SUITS: SUITS, WINDS: WINDS, DRAGONS: DRAGONS, SEASONS: SEASONS, FLOWERS: FLOWERS,
    mulberry32: mulberry32, shuffleArr: shuffleArr,
    groupOf: groupOf, isSeason: isSeason, isFlower: isFlower, canMatch: canMatch,
    fullDeck: fullDeck, pairIdentities: pairIdentities,
    positionsOf: positionsOf, isFreeXYZ: isFreeXYZ, pkey: pkey,
    findSequence: findSequence,
    generateBoard: generateBoard, verifyConstructive: verifyConstructive, solveBoard: solveBoard,
    freeFlags: freeFlags, countPairs: countPairs, matchablePairs: matchablePairs, aliveCount: aliveCount,
    findHint: findHint, shuffleBoard: shuffleBoard
  };
})(typeof window !== 'undefined' ? window : this);
