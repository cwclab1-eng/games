/* =============================================================================
   한판 땅따먹기 · engine.js — 순수 로직 (DOM·캔버스 없음)
   -----------------------------------------------------------------------------
   Qix / Gals Panic 방식의 격자 영역 점령 엔진.

   · 논리 격자 160 × 120 (4:3 아케이드 비율)
       상태  0 = 미점령(덮개)   1 = 점령됨(오픈, 그림 드러남)
             2 = 경계(안전선)   3 = 그리는 중인 선(트레일)
   · 플레이어는 경계(2)·열린 영역(1) 위에서 안전하게 이동한다.
     미점령(0)으로 들어가면 트레일(3)을 그리며 진출하고, 다시 경계/열린 영역에
     닿는 순간 BFS 플러드 필로 **보스가 없는 영역만** 한 번에 점령한다.
   · 보스가 갇힌 영역이 아주 좁아지면(보스 몸집만 한 크기) 보스를 포획하고
     그 영역도 점령한다 → 100% 퍼펙트 도달 가능.
   · 클리어 80% 이상 · S랭크 90% 이상 · PERFECT 100%.
   · 이 파일은 브라우저(window.LandEngine)와 Node(module.exports) 모두에서 쓴다.
   ============================================================================= */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.LandEngine = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  var W = 160, H = 120;
  var S0 = 0, S1 = 1, S2 = 2, S3 = 3;
  var DIRS = { up: [0, -1], down: [0, 1], left: [-1, 0], right: [1, 0] };
  var DIR_LIST = ['up', 'down', 'left', 'right'];
  var ITEM_KINDS = ['SPD', 'FREEZE', 'SHIELD', 'TIME', 'BONUS'];
  var ITEM_INFO = {
    SPD:    { name: 'SPD',    label: '스피드 업', color: '#ffd24a' },
    FREEZE: { name: 'FREEZE', label: '적 5초 정지', color: '#7fe3ff' },
    SHIELD: { name: 'SHIELD', label: '보호막 1회', color: '#8fffa8' },
    TIME:   { name: 'TIME',   label: '시간 +20초', color: '#ff9f6e' },
    BONUS:  { name: 'BONUS',  label: '보너스 점수', color: '#ff8ad0' }
  };

  var CLEAR_PCT = 80, RANK_S_PCT = 90, PERFECT_PCT = 99.95;
  var BASE_SPEED = 48;          /* 플레이어 기본 이동 (칸/초) */
  var DRAW_FACTOR = 0.9;        /* 그리는 동안 속도 배율 */
  var SPD_FACTOR = 1.35;        /* SPD 아이템 배율 */
  var ITEM_SPD_MS = 12000, ITEM_FREEZE_MS = 5000, ITEM_TIME_MS = 20000;

  /* ── 10 스테이지 ─────────────────────────────────────────
     bossR (칸) · bossSpeed (칸/초) · bullets {every(ms), count, speed} · splitAt(%) */
  var STAGES = [
    { id: 1,  name: '별밤 등대',        en: 'Starlit Lighthouse',   time: 95000, bossR: 4.6, bossSpeed: 19, splitAt: 0,
      bullets: null,                              minions: { border: 1, wander: 0, speed: 10 }, items: { max: 5, every: 9000 },
      color: '#5fd3ff', color2: '#ffd36e', cover: '#0a1736', cover2: '#15305c' },
    { id: 2,  name: '벚꽃 달빛',        en: 'Sakura Moonlight',     time: 95000, bossR: 4.8, bossSpeed: 22, splitAt: 0,
      bullets: null,                              minions: { border: 1, wander: 1, speed: 11 }, items: { max: 5, every: 8500 },
      color: '#ff8fc0', color2: '#ffe0ee', cover: '#2a1230', cover2: '#4a1d45' },
    { id: 3,  name: '네온 도쿄',        en: 'Neon Tokyo',           time: 92000, bossR: 5.0, bossSpeed: 25, splitAt: 0,
      bullets: { every: 5200, count: 1, speed: 30 }, minions: { border: 1, wander: 1, speed: 12 }, items: { max: 5, every: 8000 },
      color: '#ff4fd8', color2: '#4fe8ff', cover: '#0c0b25', cover2: '#231a55' },
    { id: 4,  name: '에메랄드 산호초',  en: 'Emerald Coral Reef',   time: 92000, bossR: 5.2, bossSpeed: 27, splitAt: 0,
      bullets: { every: 4600, count: 1, speed: 32 }, minions: { border: 2, wander: 1, speed: 13 }, items: { max: 5, every: 8000 },
      color: '#3fe8c0', color2: '#ffe57a', cover: '#052430', cover2: '#0b4650' },
    { id: 5,  name: '황금 사막 피라미드', en: 'Golden Pyramid',      time: 90000, bossR: 5.4, bossSpeed: 29, splitAt: 0,
      bullets: { every: 4200, count: 2, speed: 34 }, minions: { border: 2, wander: 1, speed: 14 }, items: { max: 6, every: 7500 },
      color: '#ffb23e', color2: '#fff0a8', cover: '#2b1a0c', cover2: '#523314' },
    { id: 6,  name: '단풍 호수',        en: 'Maple Lake',           time: 90000, bossR: 5.4, bossSpeed: 31, splitAt: 45,
      bullets: { every: 4200, count: 2, speed: 36 }, minions: { border: 2, wander: 2, speed: 15 }, items: { max: 6, every: 7500 },
      color: '#ff7a3c', color2: '#ffd27a', cover: '#2a1208', cover2: '#55230f' },
    { id: 7,  name: '오로라 설산',      en: 'Aurora Snowpeak',      time: 88000, bossR: 5.6, bossSpeed: 33, splitAt: 45,
      bullets: { every: 3800, count: 2, speed: 38 }, minions: { border: 2, wander: 2, speed: 16 }, items: { max: 6, every: 7200 },
      color: '#5cffb0', color2: '#b28cff', cover: '#061a20', cover2: '#0d3a44' },
    { id: 8,  name: '우주 성운',        en: 'Cosmic Nebula',        time: 88000, bossR: 5.4, bossSpeed: 35, splitAt: 45,
      bullets: { every: 3400, count: 3, speed: 40 }, minions: { border: 3, wander: 2, speed: 17 }, items: { max: 6, every: 7000 },
      color: '#b07cff', color2: '#ff7ad9', cover: '#0e0726', cover2: '#26145a' },
    { id: 9,  name: '크리스탈 동굴',    en: 'Crystal Cave',         time: 86000, bossR: 5.8, bossSpeed: 37, splitAt: 40,
      bullets: { every: 3200, count: 3, speed: 42 }, minions: { border: 3, wander: 3, speed: 18 }, items: { max: 6, every: 7000 },
      color: '#6ad8ff', color2: '#c28cff', cover: '#0a0d22', cover2: '#1c2352' },
    { id: 10, name: '천공의 성',        en: 'Castle in the Sky',    time: 84000, bossR: 6.0, bossSpeed: 39, splitAt: 40,
      bullets: { every: 2800, count: 4, speed: 44 }, minions: { border: 3, wander: 3, speed: 19 }, items: { max: 7, every: 6800 },
      color: '#ffd76a', color2: '#7fd0ff', cover: '#10204a', cover2: '#2a4c8f' }
  ];

  /* ── 작은 도구 ─────────────────────────────────────────── */
  function mulberry32(a) {
    return function () {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function clamp(v, a, b) { return v < a ? a : (v > b ? b : v); }

  /* ═════════════════════════════════════════════════════════
     createGame(stageIndex, opts)
       opts: seed · casual(안전모드) · autoDraw(기본 true) · lives(기본 3)
             w · h — 격자 크기(기본 160×120 4:3 · 세로 화면은 예: 120×176 세로형 격자)
     ═════════════════════════════════════════════════════════ */
  function createGame(stageIndex, opts) {
    opts = opts || {};
    var si = clamp(stageIndex | 0, 0, STAGES.length - 1);
    var stage = STAGES[si];
    /* 격자 크기 — 기본 4:3(160×120), 세로 화면은 opts.w/opts.h 로 세로형 격자를 쓴다 */
    var W = clamp(opts.w | 0 || 160, 32, 400);
    var H = clamp(opts.h | 0 || 120, 32, 400);
    var seed = (opts.seed == null) ? (((Date.now() & 0x7fffffff) ^ ((si + 1) * 7919)) >>> 0) : (opts.seed >>> 0);
    var rnd = mulberry32(seed);
    var itemSeq = 0;

    var game = {
      version: 1,
      stageIndex: si, stage: stage,
      w: W, h: H,
      grid: new Uint8Array(W * H),
      player: { x: (W >> 1), y: H - 1, dir: null, drawing: false, trailStart: { x: (W >> 1), y: H - 1 }, trail: [] },
      bosses: [], minions: [], bullets: [], items: [],
      lives: opts.lives == null ? 3 : (opts.lives | 0),
      startLives: opts.lives == null ? 3 : (opts.lives | 0),
      score: 0,
      timeLeft: stage.time, timeTotal: stage.time, elapsed: 0,
      status: 'playing',        /* playing | clear | gameover */
      paused: false,
      rank: '', percent: 0, claimed: 0, total: W * H,
      invincible: 0, freeze: 0, speedT: 0, shield: false,
      casual: !!opts.casual, autoDraw: opts.autoDraw !== false,
      moveAcc: 0, gridVer: 0,
      events: [],
      lastClaim: null,
      splitDone: false,
      bossFireT: stage.bullets ? Math.round(stage.bullets.every * 0.55) : 0,
      itemT: Math.round(stage.items.every * 0.45),
      stats: { hits: 0, claims: 0, items: 0, captured: 0, timeBonus: 0, rankBonus: 0 },
      hitFlash: 0,
      seed: seed, _drawHeld: false, _rnd: rnd, _itemSeq: 0
    };

    var grid = game.grid, player = game.player;

    /* 테두리 한 줄 = 처음 안전선(2) */
    (function initGrid() {
      for (var x = 0; x < W; x++) { grid[x] = S2; grid[(H - 1) * W + x] = S2; }
      for (var y = 0; y < H; y++) { grid[y * W] = S2; grid[y * W + W - 1] = S2; }
    })();

    /* 주 보스 */
    (function initBoss() {
      var ang = 0.65 + si * 0.37;
      game.bosses.push({
        x: W * 0.5, y: H * 0.40,
        vx: Math.cos(ang) * stage.bossSpeed, vy: Math.sin(ang) * stage.bossSpeed,
        r: stage.bossR, kind: 'main', t: 0
      });
    })();

    /* 부하 몹 */
    function borderCellsList() {
      var out = [];
      for (var x = 0; x < W; x++) { if (grid[x] === S2) out.push(x); if (grid[(H - 1) * W + x] === S2) out.push((H - 1) * W + x); }
      for (var y = 1; y < H - 1; y++) { if (grid[y * W] === S2) out.push(y * W); if (grid[y * W + W - 1] === S2) out.push(y * W + W - 1); }
      return out;
    }
    function randomBorderCell(minDistFromPlayer) {
      var list = borderCellsList();
      for (var tries = 0; tries < 60; tries++) {
        var i = list[Math.floor(rnd() * list.length)];
        if (i === undefined) break;
        var bx = i % W, by = (i - bx) / W;
        if (Math.abs(bx - player.x) + Math.abs(by - player.y) >= (minDistFromPlayer || 14)) return { x: bx, y: by };
      }
      var i2 = list[Math.floor(rnd() * list.length)] || 0;
      return { x: i2 % W, y: Math.floor(i2 / W) };
    }
    function spawnBorderMinion() {
      var c = randomBorderCell(16);
      game.minions.push({ type: 'border', x: c.x, y: c.y, px: -1, py: -1, dir: DIR_LIST[Math.floor(rnd() * 4)],
        acc: Math.floor(rnd() * 400), stepMs: 1000 / stage.minions.speed, t: 0 });
    }
    function randomFreeCell(minDistFromBoss) {
      for (var tries = 0; tries < 400; tries++) {
        var x = 3 + Math.floor(rnd() * (W - 6)), y = 3 + Math.floor(rnd() * (H - 6));
        if (grid[y * W + x] !== S0) continue;
        var ok = true;
        for (var i = 0; i < game.bosses.length; i++) {
          var b = game.bosses[i];
          if (Math.hypot(b.x - (x + 0.5), b.y - (y + 0.5)) < b.r + (minDistFromBoss || 4)) { ok = false; break; }
        }
        if (ok) return { x: x, y: y };
      }
      return null;
    }
    function spawnWanderMinion() {
      var c = randomFreeCell(6);
      if (!c) return;
      var a = rnd() * Math.PI * 2, sp = 8 + si * 1.1;
      game.minions.push({ type: 'wander', x: c.x + 0.5, y: c.y + 0.5, vx: Math.cos(a) * sp, vy: Math.sin(a) * sp,
        r: 1.15, acc: 0, stepMs: 0, t: 0 });
    }
    (function initMinions() {
      var i;
      for (i = 0; i < stage.minions.border; i++) spawnBorderMinion();
      for (i = 0; i < stage.minions.wander; i++) spawnWanderMinion();
    })();

    /* ── 이벤트 ─────────────────────────────────────────── */
    function emit(type, data) {
      var ev = { type: type };
      if (data) for (var k in data) ev[k] = data[k];
      game.events.push(ev);
    }
    game.drainEvents = function () {
      if (!game.events.length) return [];
      var out = game.events.slice();
      game.events.length = 0;
      return out;
    };
    function touchGrid() { game.gridVer++; }

    /* ── 격자 도우미 ────────────────────────────────────── */
    function inB(x, y) { return x >= 0 && y >= 0 && x < W && y < H; }

    /* 원(x,y,r)이 '0이 아닌' 칸과 겹치는가 — ignoreTrail 이면 트레일(3)은 통과 */
    function circleHitsWall(x, y, r, ignoreTrail) {
      if (x - r < 0 || y - r < 0 || x + r > W || y + r > H) return true;
      var x0 = Math.floor(x - r), x1 = Math.floor(x + r), y0 = Math.floor(y - r), y1 = Math.floor(y + r);
      for (var yy = y0; yy <= y1; yy++) {
        for (var xx = x0; xx <= x1; xx++) {
          var s = grid[yy * W + xx];
          if (s === S0) continue;
          if (ignoreTrail && s === S3) continue;
          if (s !== S0) {
            var nxp = Math.max(xx, Math.min(x, xx + 1)), nyp = Math.max(yy, Math.min(y, yy + 1));
            var ddx = nxp - x, ddy = nyp - y;
            if (ddx * ddx + ddy * ddy < r * r) return true;
          }
        }
      }
      return false;
    }
    /* 원(x,y,r)이 트레일(3) 칸과 겹치는가 */
    function circleTouchesTrail(x, y, r) {
      var x0 = Math.max(0, Math.floor(x - r)), x1 = Math.min(W - 1, Math.floor(x + r));
      var y0 = Math.max(0, Math.floor(y - r)), y1 = Math.min(H - 1, Math.floor(y + r));
      for (var yy = y0; yy <= y1; yy++) {
        for (var xx = x0; xx <= x1; xx++) {
          if (grid[yy * W + xx] !== S3) continue;
          var nxp = Math.max(xx, Math.min(x, xx + 1)), nyp = Math.max(yy, Math.min(y, yy + 1));
          var ddx = nxp - x, ddy = nyp - y;
          if (ddx * ddx + ddy * ddy < r * r) return true;
        }
      }
      return false;
    }
    function circleTouchesCell(x, y, r, cx, cy) {
      var nxp = Math.max(cx, Math.min(x, cx + 1)), nyp = Math.max(cy, Math.min(y, cy + 1));
      var ddx = nxp - x, ddy = nyp - y;
      return ddx * ddx + ddy * ddy < r * r;
    }
    function playerCenter() { return [player.x + 0.5, player.y + 0.5]; }

    /* ── 한 칸 이동 ─────────────────────────────────────── */
    function stepDir(dir) {
      if (game.status !== 'playing' || game.paused) return false;
      var d = DIRS[dir]; if (!d) return false;
      var nx = player.x + d[0], ny = player.y + d[1];
      if (!inB(nx, ny)) return false;
      var i = ny * W + nx, s = grid[i];
      if (!player.drawing) {
        if (s === S1 || s === S2) { player.x = nx; player.y = ny; player.dir = dir; return true; }
        if (s === S0) {
          if (!game.autoDraw && !game._drawHeld) return false;
          player.drawing = true;
          player.trailStart.x = player.x; player.trailStart.y = player.y;
          player.trail.length = 0;
          player.x = nx; player.y = ny; player.dir = dir;
          grid[i] = S3; player.trail.push(i); touchGrid();
          emit('trailStart');
          return true;
        }
        return false;
      }
      /* 그리는 중 */
      if (s === S0) {
        player.x = nx; player.y = ny; player.dir = dir;
        grid[i] = S3; player.trail.push(i); touchGrid();
        emit('trailStep');
        return true;
      }
      if (s === S1 || s === S2) {
        player.x = nx; player.y = ny; player.dir = dir;
        closeTrail();
        return true;
      }
      return false;      /* 자기 트레일(3)은 통과 불가 */
    }
    game.stepDir = stepDir;

    /* ── 트레일 닫기: 플러드 필 → 보스 없는 영역 점령 ────── */
    function closeTrail() {
      var trail = player.trail;
      var n = trail.length, i, k;
      player.drawing = false;
      if (!n) { emit('close', { newly: 0, percent: game.percent }); return; }

      /* 1) 트레일을 벽(2)으로 바꿔 둔다 */
      for (i = 0; i < n; i++) grid[trail[i]] = S2;

      /* 2) 남은 미점령(0) 칸을 4방향으로 나눠 컴포넌트로 */
      var comp = new Int32Array(W * H);
      var comps = [];
      for (var s = 0; s < W * H; s++) {
        if (grid[s] !== S0 || comp[s] !== 0) continue;
        var id = comps.length + 1, cells = [], stack = [s];
        comp[s] = id;
        while (stack.length) {
          var c = stack.pop(); cells.push(c);
          var cx = c % W, cy = (c - cx) / W;
          if (cx > 0 && grid[c - 1] === S0 && comp[c - 1] === 0) { comp[c - 1] = id; stack.push(c - 1); }
          if (cx < W - 1 && grid[c + 1] === S0 && comp[c + 1] === 0) { comp[c + 1] = id; stack.push(c + 1); }
          if (cy > 0 && grid[c - W] === S0 && comp[c - W] === 0) { comp[c - W] = id; stack.push(c - W); }
          if (cy < H - 1 && grid[c + W] === S0 && comp[c + W] === 0) { comp[c + W] = id; stack.push(c + W); }
        }
        comps.push({ id: id, cells: cells });
      }

      /* 3) 각 보스가 어느 컴포넌트에 있는지 (가운데가 트레일에 걸쳤으면 가까운 0 칸 탐색) */
      var bossIn = {};
      function nearestComp(bx, by, rad) {
        var R = Math.ceil(rad) + 2, best = 0, bestD = 1e9;
        for (var yy = Math.max(0, by - R); yy <= Math.min(H - 1, by + R); yy++) {
          for (var xx = Math.max(0, bx - R); xx <= Math.min(W - 1, bx + R); xx++) {
            if (grid[yy * W + xx] !== S0) continue;
            var cc = comp[yy * W + xx];
            if (!cc) continue;
            var dd = (xx - bx) * (xx - bx) + (yy - by) * (yy - by);
            if (dd < bestD) { bestD = dd; best = cc; }
          }
        }
        return best;
      }
      for (i = 0; i < game.bosses.length; i++) {
        var b = game.bosses[i];
        var bx = clamp(Math.floor(b.x), 0, W - 1), by = clamp(Math.floor(b.y), 0, H - 1);
        var bc = comp[by * W + bx];
        if (bc === 0) bc = nearestComp(bx, by, b.r);
        if (bc > 0) { (bossIn[bc] = bossIn[bc] || []).push(b); }
      }

      /* 4) 보스가 없는 컴포넌트는 점령. 보스가 있어도 아주 좁으면 포획하고 점령 */
      var claimedSet = new Uint8Array(W * H);
      var captured = [];
      for (k = 0; k < comps.length; k++) {
        var cm = comps[k], has = bossIn[cm.id] || [], limit = 0;
        for (i = 0; i < has.length; i++) limit = Math.max(limit, Math.round(Math.PI * has[i].r * has[i].r * 1.4));
        limit = Math.max(limit, 24);
        if (!has.length || cm.cells.length <= limit) {
          for (i = 0; i < cm.cells.length; i++) { grid[cm.cells[i]] = S1; claimedSet[cm.cells[i]] = 1; }
          for (i = 0; i < has.length; i++) captured.push(has[i]);
        }
      }

      /* 5) 트레일 칸: 점령 영역(1)에 닿아 있으면 경계(2)로 남기고, 아니면 미점령(0)으로 되돌림 */
      for (i = 0; i < n; i++) {
        var ti = trail[i], tx = ti % W, ty = (ti - tx) / W, adj = false;
        for (var dy = -1; dy <= 1 && !adj; dy++) {
          for (var dx = -1; dx <= 1; dx++) {
            if (!dx && !dy) continue;
            var xx = tx + dx, yy = ty + dy;
            if (!inB(xx, yy)) continue;
            if (grid[yy * W + xx] === S1) { adj = true; break; }
          }
        }
        if (!adj) grid[ti] = S0;
      }

      /* 6) 경계 다듬기: 8방향 어디에도 미점령(0)이 없는 경계(2)는 점령(1)으로 */
      var queue = [];
      for (i = 0; i < W * H; i++) if (grid[i] === S2) queue.push(i);
      while (queue.length) {
        var ci = queue.pop();
        if (grid[ci] !== S2) continue;
        var cx2 = ci % W, cy2 = (ci - cx2) / W, has0 = false;
        for (var ddy = -1; ddy <= 1 && !has0; ddy++) {
          for (var ddx = -1; ddx <= 1; ddx++) {
            if (!ddx && !ddy) continue;
            var ax = cx2 + ddx, ay = cy2 + ddy;
            if (ax < 0 || ay < 0 || ax >= W || ay >= H) continue;
            if (grid[ay * W + ax] === S0) { has0 = true; break; }
          }
        }
        if (has0) continue;
        grid[ci] = S1; claimedSet[ci] = 1;
        for (var py = -1; py <= 1; py++) {
          for (var px = -1; px <= 1; px++) {
            if (!px && !py) continue;
            var qx = cx2 + px, qy = cy2 + py;
            if (qx < 0 || qy < 0 || qx >= W || qy >= H) continue;
            var qi = qy * W + qx;
            if (grid[qi] === S2) queue.push(qi);
          }
        }
      }

      /* 7) 새로 점령된 칸 집계 */
      var newly = 0, cells = [];
      for (i = 0; i < W * H; i++) if (claimedSet[i]) { newly++; cells.push(i); }
      if (newly) {
        game.claimed += newly;
        game.score += newly * (1 + (si + 1));
        game.stats.claims++;
        game.lastClaim = { cells: cells, at: 0 };
      }

      /* 8) 점령 영역 안의 아이템 자동 획득 */
      for (i = game.items.length - 1; i >= 0; i--) {
        var it = game.items[i];
        if (claimedSet[it.y * W + it.x]) { game.items.splice(i, 1); applyItem(it.kind); }
      }
      /* 9) 점령 영역에 갇힌 부하 몹 정리 */
      for (i = game.minions.length - 1; i >= 0; i--) {
        var m = game.minions[i];
        if (m.type === 'wander') {
          var mx = clamp(Math.floor(m.x), 0, W - 1), my = clamp(Math.floor(m.y), 0, H - 1);
          if (claimedSet[my * W + mx]) { game.minions.splice(i, 1); game.score += 50; emit('minionClear'); }
        } else if (grid[m.y * W + m.x] !== S2) {
          relocateBorderMinion(m);
        }
      }
      /* 10) 포획된 보스 제거 */
      for (i = 0; i < captured.length; i++) removeBoss(captured[i]);

      trail.length = 0;
      updatePercent();
      touchGrid();
      emit('close', { newly: newly, percent: game.percent });
      if (captured.length) emit('bossCapture', { n: captured.length });

      if (game.percent >= CLEAR_PCT - 1e-9 && game.status === 'playing') finishClear();
    }

    /* ── 확률/점수 ──────────────────────────────────────── */
    function updatePercent() {
      game.percent = Math.min(100, (game.claimed * 100) / game.total);
    }
    function removeBoss(b) {
      var i = game.bosses.indexOf(b);
      if (i >= 0) {
        game.bosses.splice(i, 1);
        game.stats.captured++;
        game.score += 3000 * (si + 1);
      }
    }
    function finishClear() {
      var pct = game.percent;
      var rank = pct >= PERFECT_PCT ? 'PERFECT' : (pct >= RANK_S_PCT ? 'S' : 'A');
      var timeBonus = Math.ceil(game.timeLeft / 1000) * 20 * (si + 1);
      var rankBonus = (rank === 'PERFECT' ? 8000 : (rank === 'S' ? 3000 : 1000)) * (si + 1);
      game.stats.timeBonus = timeBonus; game.stats.rankBonus = rankBonus;
      game.score += timeBonus + rankBonus;
      game.rank = rank;
      game.status = 'clear';
      emit('clear', { rank: rank, percent: pct });
    }
    function applyItem(kind) {
      game.stats.items++;
      var step = si + 1;
      if (kind === 'SPD') { game.speedT = ITEM_SPD_MS; game.score += 300 * step; }
      else if (kind === 'FREEZE') { game.freeze = ITEM_FREEZE_MS; game.score += 200 * step; }
      else if (kind === 'SHIELD') { game.shield = true; game.score += 200 * step; }
      else if (kind === 'TIME') { game.timeLeft += ITEM_TIME_MS; game.score += 100 * step; }
      else if (kind === 'BONUS') { game.score += 1500 * step; }
      emit('item', { kind: kind });
    }
    game.applyItem = applyItem;      /* 테스트용 */

    /* ── 피격 ───────────────────────────────────────────── */
    function clearTrail() {
      var tr = player.trail;
      for (var i = 0; i < tr.length; i++) if (grid[tr[i]] === S3) grid[tr[i]] = S0;
      tr.length = 0;
      if (player.drawing) { player.x = player.trailStart.x; player.y = player.trailStart.y; }
      player.drawing = false;
      touchGrid();
    }
    function hit(reason) {
      if (game.status !== 'playing' || game.invincible > 0) return false;
      game.hitFlash = 1;
      if (game.shield) {
        game.shield = false; game.invincible = 2200;
        clearTrail();
        emit('shield');
        return false;
      }
      game.lives--; game.stats.hits++;
      clearTrail();
      game.invincible = 1500;
      emit('hit', { reason: reason || 'hit', lives: game.lives });
      if (game.lives <= 0) { game.lives = 0; game.status = 'gameover'; emit('gameover'); }
      return true;
    }
    game.hit = hit;                 /* 테스트용 */

    function timeUp() {
      if (game.status !== 'playing') return;
      game.timeLeft = 0;
      game.hitFlash = 1;
      emit('timeup');
      if (game.shield) { game.shield = false; game.invincible = Math.max(game.invincible, 1500); game.timeLeft = game.timeTotal; clearTrail(); return; }
      game.lives--; game.stats.hits++;
      if (game.lives <= 0) { game.lives = 0; game.status = 'gameover'; emit('gameover'); return; }
      clearTrail();
      game.timeLeft = game.timeTotal;
      game.invincible = Math.max(game.invincible, 1500);
    }

    /* ── 아이템 스폰 ────────────────────────────────────── */
    function spawnItem() {
      if (game.items.length >= stage.items.max) return null;
      for (var tries = 0; tries < 300; tries++) {
        var x = 3 + Math.floor(rnd() * (W - 6)), y = 3 + Math.floor(rnd() * (H - 6));
        if (grid[y * W + x] !== S0) continue;
        var ok = true, i;
        for (i = 0; i < game.bosses.length; i++) {
          var b = game.bosses[i];
          if (Math.hypot(b.x - (x + 0.5), b.y - (y + 0.5)) < b.r + 3) { ok = false; break; }
        }
        if (ok) for (i = 0; i < game.items.length; i++) {
          if (Math.abs(game.items[i].x - x) + Math.abs(game.items[i].y - y) < 7) { ok = false; break; }
        }
        if (ok && Math.abs(x - player.x) + Math.abs(y - player.y) < 12) ok = false;
        if (!ok) continue;
        var kind = ITEM_KINDS[Math.floor(rnd() * ITEM_KINDS.length)];
        var it = { x: x, y: y, kind: kind, id: ++game._itemSeq, born: 0 };
        game.items.push(it);
        emit('itemSpawn', { kind: kind });
        return it;
      }
      return null;
    }
    game.spawnItem = spawnItem;      /* 테스트용 */

    /* ── 보스 ───────────────────────────────────────────── */
    function updateBosses(dt) {
      var s = dt / 1000;
      for (var i = 0; i < game.bosses.length; i++) {
        var b = game.bosses[i];
        b.t += dt;
        var nx = b.x + b.vx * s;
        if (circleHitsWall(nx, b.y, b.r)) b.vx = -b.vx; else b.x = nx;
        var ny = b.y + b.vy * s;
        if (circleHitsWall(b.x, ny, b.r)) b.vy = -b.vy; else b.y = ny;
        b.x = clamp(b.x, b.r, W - b.r); b.y = clamp(b.y, b.r, H - b.r);
      }
    }
    function fireBullets() {
      var b = game.bosses[0]; if (!b || !stage.bullets) return;
      var cnt = stage.bullets.count, sp = stage.bullets.speed;
      var base = Math.atan2(b.vy, b.vx) || 0;
      for (var i = 0; i < cnt; i++) {
        var ang = cnt === 1 ? base : (Math.PI * 2 * i / cnt + base * 0.5);
        game.bullets.push({ x: b.x, y: b.y, vx: Math.cos(ang) * sp, vy: Math.sin(ang) * sp, r: 0.7, life: 7000 });
      }
      emit('shoot');
    }
    function updateBullets(dt) {
      var s = dt / 1000;
      for (var i = game.bullets.length - 1; i >= 0; i--) {
        var bl = game.bullets[i];
        bl.life -= dt;
        if (bl.life <= 0) { game.bullets.splice(i, 1); continue; }
        var nx = bl.x + bl.vx * s;
        if (circleHitsWall(nx, bl.y, bl.r, true)) bl.vx = -bl.vx; else bl.x = nx;
        var ny = bl.y + bl.vy * s;
        if (circleHitsWall(bl.x, ny, bl.r, true)) bl.vy = -bl.vy; else bl.y = ny;
      }
    }
    function splitBoss() {
      game.splitDone = true;
      var b = game.bosses[0]; if (!b) return;
      var ang = Math.atan2(b.vy, b.vx), sp = Math.hypot(b.vx, b.vy);
      for (var k = 0; k < 2; k++) {
        var a = ang + (k ? Math.PI / 2 : -Math.PI / 2);
        game.bosses.push({ x: b.x, y: b.y, vx: Math.cos(a) * sp * 1.12, vy: Math.sin(a) * sp * 1.12,
          r: b.r * 0.66, kind: 'clone', t: 0 });
      }
      b.r = b.r * 0.82;
      emit('split');
    }

    /* ── 부하 몹 ────────────────────────────────────────── */
    function relocateBorderMinion(m) {
      var c = randomBorderCell(14);
      m.x = c.x; m.y = c.y; m.px = -1; m.py = -1; m.dir = DIR_LIST[Math.floor(rnd() * 4)];
    }
    function stepBorderMinion(m) {
      if (grid[m.y * W + m.x] !== S2) { relocateBorderMinion(m); return; }
      var cands = [], revs = [], i;
      for (i = 0; i < 4; i++) {
        var dir = DIR_LIST[i], d = DIRS[dir];
        var nx = m.x + d[0], ny = m.y + d[1];
        if (!inB(nx, ny) || grid[ny * W + nx] !== S2) continue;
        var isRev = (nx === m.px && ny === m.py);
        (isRev ? revs : cands).push({ dir: dir, x: nx, y: ny });
      }
      var pool = cands.length ? cands : revs;
      if (!pool.length) { relocateBorderMinion(m); return; }
      var pick = null;
      for (i = 0; i < pool.length; i++) if (pool[i].dir === m.dir && rnd() < 0.7) { pick = pool[i]; break; }
      if (!pick) pick = pool[Math.floor(rnd() * pool.length)];
      m.px = m.x; m.py = m.y; m.x = pick.x; m.y = pick.y; m.dir = pick.dir;
    }
    function updateMinions(dt) {
      var s = dt / 1000;
      for (var i = 0; i < game.minions.length; i++) {
        var m = game.minions[i];
        m.t = (m.t || 0) + dt;
        if (m.type === 'border') {
          m.acc += dt;
          var guard = 0;
          while (m.acc >= m.stepMs && guard++ < 8) { m.acc -= m.stepMs; stepBorderMinion(m); }
        } else {
          var nx = m.x + m.vx * s;
          if (circleHitsWall(nx, m.y, m.r)) m.vx = -m.vx; else m.x = nx;
          var ny = m.y + m.vy * s;
          if (circleHitsWall(m.x, ny, m.r)) m.vy = -m.vy; else m.y = ny;
        }
      }
    }

    /* ── 충돌 검사 ──────────────────────────────────────── */
    function collisions() {
      if (game.invincible > 0 || game.status !== 'playing') return;
      var i;
      var pc = playerCenter();
      /* 보스: 그리는 동안(player.drawing)에만 위험 — 트레일 또는 플레이어 몸에 닿으면 피격 */
      if (player.drawing) {
        for (i = 0; i < game.bosses.length; i++) {
          var b = game.bosses[i];
          if (circleTouchesTrail(b.x, b.y, b.r) || circleTouchesCell(b.x, b.y, b.r, player.x, player.y)) {
            if (hit('boss')) return;
          }
        }
      }
      /* 총알: 트레일에 닿거나 그리는 플레이어에 닿으면 피격 */
      if (player.drawing) {
        for (i = game.bullets.length - 1; i >= 0; i--) {
          var bl = game.bullets[i];
          var bx = Math.floor(bl.x), by = Math.floor(bl.y);
          var hitTrail = false;
          if (inB(bx, by) && grid[by * W + bx] === S3) hitTrail = true;
          if (!hitTrail) {
            for (var dy = -1; dy <= 1 && !hitTrail; dy++) for (var dx = -1; dx <= 1; dx++) {
              var xx = bx + dx, yy = by + dy;
              if (!inB(xx, yy) || grid[yy * W + xx] !== S3) continue;
              if (circleTouchesCell(bl.x, bl.y, bl.r + 0.25, xx, yy)) { hitTrail = true; break; }
            }
          }
          var hitPlayer = Math.hypot(bl.x - pc[0], bl.y - pc[1]) < bl.r + 0.7;
          if (hitTrail || hitPlayer) {
            game.bullets.splice(i, 1);
            if (hit('bullet')) return;
          }
        }
      }
      /* 부하 몹 */
      for (i = 0; i < game.minions.length; i++) {
        var m = game.minions[i];
        if (m.type === 'border') {
          if (player.x === m.x && player.y === m.y) {
            if (!(game.casual && !player.drawing)) { if (hit('minion')) return; }
          }
        } else {
          if (player.drawing && (circleTouchesTrail(m.x, m.y, m.r) || Math.hypot(m.x - pc[0], m.y - pc[1]) < m.r + 0.8)) {
            if (hit('minion')) return;
          }
        }
      }
    }

    /* ── 업데이트 ───────────────────────────────────────── */
    function update(dt, input) {
      if (game.status !== 'playing' || game.paused) return;
      if (!(dt > 0)) return;
      if (dt > 100) dt = 100;
      game.elapsed += dt;

      game.timeLeft -= dt;
      if (game.invincible > 0) game.invincible = Math.max(0, game.invincible - dt);
      if (game.speedT > 0) game.speedT = Math.max(0, game.speedT - dt);
      if (game.hitFlash > 0) game.hitFlash = Math.max(0, game.hitFlash - dt / 450);
      var frozen = game.freeze > 0;
      if (frozen) game.freeze = Math.max(0, game.freeze - dt);

      /* 플레이어 이동 */
      var dir = input && input.dir ? input.dir : null;
      game._drawHeld = !!(input && input.draw);
      if (dir && DIRS[dir]) {
        var spd = BASE_SPEED * (game.speedT > 0 ? SPD_FACTOR : 1) * (player.drawing ? DRAW_FACTOR : 1);
        var stepMs = 1000 / spd;
        game.moveAcc += dt;
        var guard = 0;
        while (game.moveAcc >= stepMs && guard++ < 24 && game.status === 'playing') {
          game.moveAcc -= stepMs;
          if (!stepDir(dir)) { game.moveAcc = 0; break; }
        }
      } else {
        game.moveAcc = 0;
      }
      if (game.status !== 'playing') return;

      /* 적 갱신 */
      if (!frozen) {
        updateBosses(dt);
        updateMinions(dt);
        updateBullets(dt);
        if (stage.bullets && game.bosses.length) {
          game.bossFireT -= dt;
          if (game.bossFireT <= 0) { game.bossFireT += stage.bullets.every; fireBullets(); }
        }
      }
      /* 아이템 스폰 */
      game.itemT -= dt;
      if (game.itemT <= 0) { game.itemT += stage.items.every; spawnItem(); }

      /* 분열 */
      if (stage.splitAt && !game.splitDone && game.percent >= stage.splitAt && game.bosses.length === 1) splitBoss();

      /* 충돌 */
      collisions();
      if (game.status !== 'playing') return;

      /* 시간 초과 */
      if (game.timeLeft <= 0) timeUp();
    }
    game.update = update;

    game.setPaused = function (p) { game.paused = !!p; };
    game.percentText = function () { return (Math.floor(game.percent * 10) / 10).toFixed(1); };
    game.gridAt = function (x, y) { return (x < 0 || y < 0 || x >= W || y >= H) ? -1 : grid[y * W + x]; };

    updatePercent();
    return game;
  }

  return {
    W: W, H: H, STATES: { EMPTY: S0, CLAIMED: S1, BORDER: S2, TRAIL: S3 },
    DIRS: DIRS, DIR_LIST: DIR_LIST,
    STAGES: STAGES, ITEM_KINDS: ITEM_KINDS, ITEM_INFO: ITEM_INFO,
    CLEAR_PCT: CLEAR_PCT, RANK_S_PCT: RANK_S_PCT, PERFECT_PCT: PERFECT_PCT,
    BASE_SPEED: BASE_SPEED, ITEM_SPD_MS: ITEM_SPD_MS, ITEM_FREEZE_MS: ITEM_FREEZE_MS, ITEM_TIME_MS: ITEM_TIME_MS,
    createGame: createGame,
    rankFor: function (pct) { return pct >= PERFECT_PCT ? 'PERFECT' : (pct >= RANK_S_PCT ? 'S' : (pct >= CLEAR_PCT ? 'A' : '')); },
    mulberry32: mulberry32
  };
});
