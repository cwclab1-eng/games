/* =============================================================================
   한판 상하이 — 스테이지 배경 12종 (scenes.js)
   -----------------------------------------------------------------------------
   · 외부 이미지·유료 API 없이 Canvas 2D 로 그리는 '살아 움직이는' 동양화 풍경.
     (하늘 그라데이션 · 원근 산수 · 구름 · 등불 · 벚꽃 · 대나무 · 달 · 물결 ·
      반딧불 · 단풍 · 눈 · 오로라 · 봉황 · 은하수 레이어)
   · SH_SCENES.draw(ctx, W, H, themeId, t) — t 는 초 단위 시간(애니메이션).
   · 포털 관리자 [🎴 게임 그림] 의 bg:1~12 캔버스 그림이 있으면 app.js 가
     장면 대신 그 그림을 그대로 깐다(이 파일은 기본 장면만 그린다).
   ============================================================================= */
(function (root) {
  'use strict';
  var TAU = Math.PI * 2;

  var THEMES = [
    { id: 'turtle', name: '거북이 · 클래식', icon: '🀄' },
    { id: 'bamboo', name: '안개 대나무숲', icon: '🎋' },
    { id: 'desert', name: '황혼 사막 오아시스', icon: '🏜️' },
    { id: 'sakura', name: '봄 벚꽃 정원', icon: '🌸' },
    { id: 'dragon', name: '청룡 밤하늘', icon: '🐉' },
    { id: 'lotus', name: '달빛 연꽃 연못', icon: '🪷' },
    { id: 'autumn', name: '가을 단풍 고궁', icon: '🍁' },
    { id: 'lavender', name: '라벤더 노을', icon: '🦋' },
    { id: 'lantern', name: '홍등 야시장', icon: '🏮' },
    { id: 'ice', name: '오로라 얼음 성채', icon: '🧊' },
    { id: 'phoenix', name: '금박 봉황 전당', icon: '🐦‍🔥' },
    { id: 'moon', name: '보름달 은하수', icon: '🌕' }
  ];

  /* ── 작은 도우미 ─────────────────────────────────────────────────────── */
  function lgrad(c, x0, y0, x1, y1, stops) {
    var g = c.createLinearGradient(x0, y0, x1, y1);
    for (var i = 0; i < stops.length; i++) g.addColorStop(stops[i][0], stops[i][1]);
    return g;
  }
  function rgrad(c, x, y, r0, r1, stops) {
    var g = c.createRadialGradient(x, y, r0, x, y, r1);
    for (var i = 0; i < stops.length; i++) g.addColorStop(stops[i][0], stops[i][1]);
    return g;
  }
  function hash(n) { var x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); }
  function fill(c, color) { c.fillStyle = color; }
  function circle(c, x, y, r) { c.beginPath(); c.arc(x, y, r, 0, TAU); }
  function glowy(c, x, y, r, col, a) {
    c.fillStyle = rgrad(c, x, y, 0, r, [[0, col], [1, 'rgba(0,0,0,0)']]);
    c.globalAlpha = a == null ? 1 : a;
    circle(c, x, y, r); c.fill();
    c.globalAlpha = 1;
  }

  function stars(c, W, H, n, seed, t, maxY, col) {
    col = col || '255,255,255';
    for (var i = 0; i < n; i++) {
      var x = hash(seed + i * 3.1) * W;
      var y = hash(seed + i * 7.7 + 1) * (maxY || H * 0.7);
      var r = 0.5 + hash(seed + i * 1.3) * 1.3;
      var tw = 0.35 + 0.65 * Math.abs(Math.sin(t * (0.6 + hash(seed + i) * 1.7) + i));
      c.fillStyle = 'rgba(' + col + ',' + (tw * 0.9).toFixed(3) + ')';
      circle(c, x, y, r); c.fill();
      if (r > 1.5) { glowy(c, x, y, r * 4, 'rgba(' + col + ',0.5)', tw); }
    }
  }

  function ridge(c, W, H, baseY, amp, freq, phase, color, seed, step) {
    step = step || 10;
    c.beginPath(); c.moveTo(-4, H);
    for (var x = -4; x <= W + 4; x += step) {
      var y = baseY
        + Math.sin(x * freq + phase + seed) * amp
        + Math.sin(x * freq * 2.3 + seed * 1.7 + phase * 0.7) * amp * 0.45
        + Math.sin(x * freq * 0.45 + seed * 0.3) * amp * 0.8;
      c.lineTo(x, y);
    }
    c.lineTo(W + 4, H); c.closePath();
    c.fillStyle = color; c.fill();
  }

  function vignette(c, W, H, power) {
    var g = c.createRadialGradient(W / 2, H / 2, Math.min(W, H) * 0.42, W / 2, H / 2, Math.max(W, H) * 0.78);
    g.addColorStop(0, 'rgba(0,0,0,0)');
    g.addColorStop(1, 'rgba(0,0,0,' + (power || 0.42) + ')');
    c.fillStyle = g; c.fillRect(0, 0, W, H);
  }

  /* ── 1. 거북이(클래식) — 옥빛 비취 테이블 + 은은한 물결 ─────────────── */
  function scTurtle(c, W, H, t) {
    c.fillStyle = lgrad(c, 0, 0, 0, H, [[0, '#12836a'], [0.45, '#0f6b57'], [1, '#083c33']]);
    c.fillRect(0, 0, W, H);
    /* 은은한 비취 광채 */
    glowy(c, W * 0.28, H * 0.18, Math.max(W, H) * 0.75, 'rgba(120,255,205,0.30)', 1);
    glowy(c, W * 0.8, H * 0.9, Math.max(W, H) * 0.6, 'rgba(0,20,16,0.55)', 1);
    /* 1988 오락실 테이블의 물비늘(스캘럽) 무늬 */
    var s = Math.max(30, Math.min(W, H) * 0.075);
    var drift = (t * s * 6) % (s * 2);
    c.lineWidth = 1.4;
    for (var row = -1; row * s * 0.62 < H + s; row++) {
      var y = row * s * 0.62 + (drift * 0.12);
      var off = (row % 2) ? s * 0.5 : 0;
      c.strokeStyle = 'rgba(190,255,230,' + (row % 2 ? 0.085 : 0.07) + ')';
      c.beginPath();
      for (var x = -s + ((off + drift) % (s * 2)) - s; x < W + s; x += s) {
        c.moveTo(x, y); c.arc(x + s / 2, y, s / 2, Math.PI, 0, true);
      }
      c.stroke();
    }
    /* 흐르는 물빛 결 */
    for (var k = 0; k < 3; k++) {
      c.beginPath();
      for (var xx = 0; xx <= W; xx += 16) {
        var yy = H * (0.3 + k * 0.22) + Math.sin(xx * 0.008 + t * (0.35 + k * 0.12) + k * 2) * H * 0.035;
        if (xx === 0) c.moveTo(xx, yy); else c.lineTo(xx, yy);
      }
      c.strokeStyle = 'rgba(170,255,220,' + (0.10 - k * 0.025) + ')';
      c.lineWidth = 10 - k * 2; c.stroke();
    }
    /* 천천히 오르는 물방울 */
    for (var b = 0; b < 10; b++) {
      var bx = hash(b * 5.1) * W + Math.sin(t * 0.5 + b) * 10;
      var by = H - ((t * (14 + hash(b) * 16) + hash(b * 2.2) * H) % (H + 30));
      var br = 2 + hash(b * 3.3) * 3.5;
      c.strokeStyle = 'rgba(200,255,235,' + (0.22 + 0.12 * Math.sin(t * 2 + b)) + ')';
      c.lineWidth = 1.2; circle(c, bx, by, br); c.stroke();
    }
    vignette(c, W, H, 0.5);
  }

  /* ── 2. 쌍둥이 탑 — 새벽 안개 대나무숲 ───────────────────────────────── */
  function scBamboo(c, W, H, t) {
    c.fillStyle = lgrad(c, 0, 0, 0, H, [[0, '#f7e4cb'], [0.35, '#e3efe0'], [0.7, '#bfe0d3'], [1, '#8fbfae']]);
    c.fillRect(0, 0, W, H);
    glowy(c, W * 0.72, H * 0.26, Math.max(W, H) * 0.5, 'rgba(255,244,205,0.9)', 1);
    circle(c, W * 0.72, H * 0.26, Math.min(W, H) * 0.075); c.fillStyle = 'rgba(255,250,228,0.95)'; c.fill();
    /* 먼 산 안개 능선 */
    ridge(c, W, H, H * 0.52, H * 0.05, 0.012, 0.4, 'rgba(120,170,160,0.35)', 3.1);
    ridge(c, W, H, H * 0.60, H * 0.045, 0.016, 1.2, 'rgba(86,140,128,0.45)', 7.7);
    /* 안개 띠 */
    for (var m = 0; m < 3; m++) {
      var my = H * (0.50 + m * 0.09) + Math.sin(t * 0.25 + m) * 6;
      c.fillStyle = lgrad(c, 0, my - H * 0.05, 0, my + H * 0.05, [[0, 'rgba(255,255,255,0)'], [0.5, 'rgba(255,255,255,0.30)'], [1, 'rgba(255,255,255,0)']]);
      c.fillRect(0, my - H * 0.05, W, H * 0.1);
    }
    /* 대나무 숲 — 먼 것(연한) → 가까운 것(진한) */
    for (var layer = 0; layer < 3; layer++) {
      var n = [22, 15, 9][layer];
      var alpha = [0.20, 0.34, 0.60][layer];
      var col = [['#7fae9c'], ['#3f7d66'], ['#1d5442']][layer][0];
      for (var i = 0; i < n; i++) {
        var bx = (i + 0.5 + (hash(i * 3.7 + layer * 11) - 0.5) * 0.8) / n * W;
        var sway = Math.sin(t * 0.55 + i * 0.7 + layer) * (3 + layer * 3.5);
        var wdt = [2.5, 4.5, 8][layer];
        c.strokeStyle = col; c.globalAlpha = alpha;
        c.lineWidth = wdt; c.lineCap = 'round';
        c.beginPath();
        c.moveTo(bx + sway * 0.2, H + 10);
        c.quadraticCurveTo(bx, H * 0.5, bx + sway * 1.6, -10);
        c.stroke();
        /* 마디 */
        var seg = 46 + layer * 16;
        for (var yy = (i * 13) % seg; yy < H; yy += seg) {
          var sxx = bx + sway * (1 - yy / H) * 1.1 + sway * 0.2;
          c.beginPath(); c.moveTo(sxx - wdt * 0.75, yy); c.lineTo(sxx + wdt * 0.75, yy);
          c.strokeStyle = col; c.lineWidth = Math.max(1, wdt * 0.3); c.stroke();
        }
        /* 잎 — 위쪽에 몇 개 */
        if (hash(i * 9.1 + layer) > 0.25) {
          for (var lf = 0; lf < 4; lf++) {
            var ly = H * (0.08 + hash(i * 2.3 + lf * 4.1 + layer) * 0.42);
            var lx = bx + sway * (1 - ly / H) * 1.1 + sway * 0.2;
            var ang = -0.6 + hash(i + lf * 3.3 + layer) * 1.2 + Math.sin(t * 1.1 + lf + i) * 0.08;
            c.save(); c.translate(lx, ly); c.rotate(ang);
            c.beginPath(); c.ellipse(wdt * 2.4, 0, wdt * 2.8, wdt * 0.62, 0, 0, TAU);
            c.fillStyle = col; c.globalAlpha = alpha * 0.9; c.fill(); c.restore();
          }
        }
        c.globalAlpha = 1;
      }
    }
    /* 앞 안개 */
    c.fillStyle = lgrad(c, 0, H * 0.72, 0, H, [[0, 'rgba(235,245,240,0)'], [1, 'rgba(235,245,240,0.36)']]);
    c.fillRect(0, H * 0.72, W, H * 0.28);
    vignette(c, W, H, 0.28);
  }

  /* ── 3. 황금 피라미드 — 황혼 사막 오아시스 ───────────────────────────── */
  function scDesert(c, W, H, t) {
    c.fillStyle = lgrad(c, 0, 0, 0, H, [[0, '#2a1a4d'], [0.3, '#6e3060'], [0.52, '#d1623f'], [0.66, '#f4a44e'], [0.8, '#c96a3c'], [1, '#3c1d2a']]);
    c.fillRect(0, 0, W, H);
    stars(c, W, H, 40, 11, t, H * 0.3);
    glowy(c, W * 0.52, H * 0.62, Math.min(W, H) * 0.42, 'rgba(255,210,120,0.85)', 1);
    circle(c, W * 0.52, H * 0.62, Math.min(W, H) * 0.105); c.fillStyle = '#ffeab0'; c.fill();
    /* 먼 피라미드 실루엣 */
    function pyr(cx, base, w, h, col, edge) {
      c.beginPath(); c.moveTo(cx - w / 2, base); c.lineTo(cx, base - h); c.lineTo(cx + w / 2, base); c.closePath();
      c.fillStyle = col; c.fill();
      c.beginPath(); c.moveTo(cx, base - h); c.lineTo(cx + w / 2, base); c.lineTo(cx + w * 0.12, base); c.closePath();
      c.fillStyle = edge; c.fill();
    }
    pyr(W * 0.26, H * 0.665, W * 0.26, H * 0.17, '#4a2140', 'rgba(255,170,90,0.35)');
    pyr(W * 0.42, H * 0.665, W * 0.32, H * 0.22, '#3d1a38', 'rgba(255,180,100,0.32)');
    pyr(W * 0.78, H * 0.665, W * 0.2, H * 0.12, '#4a2140', 'rgba(255,170,90,0.3)');
    /* 모래언덕 */
    ridge(c, W, H, H * 0.68, H * 0.035, 0.009, 0.6, '#7a3a34', 2.2);
    ridge(c, W, H, H * 0.75, H * 0.045, 0.007, 2.1, '#5a2830', 5.5);
    /* 오아시스 물 */
    var wy = H * 0.80;
    c.fillStyle = lgrad(c, 0, wy - 6, 0, H, [[0, 'rgba(250,170,90,0.55)'], [0.5, 'rgba(120,60,80,0.75)'], [1, '#221222']]);
    c.beginPath(); c.ellipse(W * 0.5, wy + H * 0.09, W * 0.42, H * 0.115, 0, 0, TAU); c.fill();
    for (var i = 0; i < 14; i++) {
      var yy = wy + 8 + i * (H * 0.02);
      var ww = W * (0.20 - i * 0.008) * (0.7 + 0.3 * Math.sin(t * 2 + i));
      c.strokeStyle = 'rgba(255,205,130,' + (0.24 - i * 0.012) + ')';
      c.lineWidth = 2; c.beginPath(); c.moveTo(W * 0.5 - ww, yy); c.lineTo(W * 0.5 + ww, yy); c.stroke();
    }
    /* 야자수 실루엣 */
    function palm(px, py, sc, flip) {
      c.strokeStyle = '#1c0e16'; c.lineWidth = sc * 0.09; c.lineCap = 'round';
      c.beginPath(); c.moveTo(px, py); c.quadraticCurveTo(px + flip * sc * 0.1, py - sc * 0.5, px + flip * sc * 0.22, py - sc);
      c.stroke();
      for (var f = 0; f < 6; f++) {
        var a = -Math.PI / 2 + (f - 2.5) * 0.5;
        var lx = px + flip * sc * 0.22, ly = py - sc;
        c.beginPath(); c.moveTo(lx, ly);
        c.quadraticCurveTo(lx + Math.cos(a) * sc * 0.4, ly + Math.sin(a) * sc * 0.45, lx + Math.cos(a) * sc * 0.72 + Math.sin(t + f) * 4, ly + Math.sin(a) * sc * 0.35 + sc * 0.22);
        c.strokeStyle = '#1c0e16'; c.lineWidth = sc * 0.06; c.stroke();
      }
    }
    palm(W * 0.14, H * 0.9, H * 0.26, 1);
    palm(W * 0.87, H * 0.9, H * 0.22, -1);
    ridge(c, W, H, H * 0.955, H * 0.025, 0.012, 0.2, '#170a12', 8.8);
    vignette(c, W, H, 0.42);
  }

  /* ── 4. 벚꽃 정원 — 봄 벚꽃잎 흩날리는 누각 ───────────────────────────── */
  function scSakura(c, W, H, t) {
    c.fillStyle = lgrad(c, 0, 0, 0, H, [[0, '#ffe6ef'], [0.42, '#ffcfe0'], [0.78, '#f5b4cf'], [1, '#d98fb4']]);
    c.fillRect(0, 0, W, H);
    glowy(c, W * 0.24, H * 0.2, Math.max(W, H) * 0.5, 'rgba(255,250,225,0.9)', 1);
    /* 부드러운 구름 */
    for (var cl = 0; cl < 5; cl++) {
      var cx = ((hash(cl * 3.1) * W + t * (6 + cl * 2)) % (W + 240)) - 120;
      var cy = H * (0.12 + hash(cl * 7.7) * 0.28);
      c.fillStyle = 'rgba(255,255,255,0.45)';
      for (var q = 0; q < 4; q++) { c.beginPath(); c.ellipse(cx + q * 26 - 40, cy + (q % 2) * 6, 34 - q * 4, 16 - q * 2, 0, 0, TAU); c.fill(); }
    }
    /* 연못가 누각 실루엣 (멀리) */
    c.save();
    var px = W * 0.7, py = H * 0.52, ps = H * 0.30;
    c.globalAlpha = 0.42; c.fillStyle = '#8a4a68';
    c.fillRect(px - ps * 0.5, py, ps * 1.0, ps * 0.5);
    for (var p = 0; p < 4; p++) c.fillRect(px - ps * 0.5 + p * ps * 0.3, py + ps * 0.08, ps * 0.05, ps * 0.42);
    /* 팔작지붕 — 처마가 위로 휘는 곡선 */
    function roof(yy, ww, hh) {
      c.beginPath(); c.moveTo(px - ww, yy);
      c.quadraticCurveTo(px - ww * 0.55, yy - hh * 0.35, px - ww * 0.28, yy - hh);
      c.lineTo(px + ww * 0.28, yy - hh);
      c.quadraticCurveTo(px + ww * 0.55, yy - hh * 0.35, px + ww, yy);
      c.quadraticCurveTo(px, yy + hh * 0.22, px - ww, yy); c.closePath(); c.fill();
    }
    roof(py, ps * 0.78, ps * 0.30);
    roof(py - ps * 0.34, ps * 0.5, ps * 0.24);
    c.restore();
    /* 벚나무 가지 (왼쪽·위) */
    c.save(); c.globalAlpha = 0.6; c.strokeStyle = '#6b3b4a'; c.lineCap = 'round';
    c.lineWidth = H * 0.022; c.beginPath(); c.moveTo(-10, H * 0.88); c.quadraticCurveTo(W * 0.1, H * 0.42, W * 0.3, H * 0.2); c.stroke();
    c.lineWidth = H * 0.012; c.beginPath(); c.moveTo(W * 0.1, H * 0.5); c.quadraticCurveTo(W * 0.22, H * 0.42, W * 0.42, H * 0.34); c.stroke();
    c.beginPath(); c.moveTo(W * 0.18, H * 0.32); c.quadraticCurveTo(W * 0.06, H * 0.2, W * 0.02, H * 0.1); c.stroke();
    c.restore();
    /* 벚꽃 송이 */
    function blossom(x, y, r, a) {
      c.fillStyle = 'rgba(255,214,230,' + a + ')';
      for (var p2 = 0; p2 < 5; p2++) {
        var an = p2 / 5 * TAU + x * 0.01;
        c.beginPath(); c.ellipse(x + Math.cos(an) * r * 0.8, y + Math.sin(an) * r * 0.8, r * 0.62, r * 0.45, an, 0, TAU); c.fill();
      }
      c.fillStyle = 'rgba(255,160,195,' + a + ')'; circle(c, x, y, r * 0.34); c.fill();
    }
    var spots = [[0.06, 0.2, 1.0], [0.14, 0.12, 0.9], [0.22, 0.24, 1.1], [0.3, 0.16, 0.8], [0.1, 0.34, 1.0], [0.2, 0.36, 0.85], [0.36, 0.28, 0.9], [0.42, 0.2, 0.75], [0.04, 0.42, 0.8], [0.28, 0.08, 0.7], [0.16, 0.46, 0.7], [0.46, 0.12, 0.7], [0.9, 0.16, 0.8], [0.96, 0.28, 0.9], [0.84, 0.1, 0.7]];
    for (var s = 0; s < spots.length; s++) {
      var sx = W * spots[s][0] + Math.sin(t * 0.9 + s) * 4, sy = H * spots[s][1] + Math.cos(t * 0.7 + s * 1.3) * 3;
      blossom(sx, sy, Math.min(W, H) * 0.052 * spots[s][2], 0.72);
      blossom(sx + 16, sy + 10, Math.min(W, H) * 0.032 * spots[s][2], 0.6);
      blossom(sx - 14, sy + 12, Math.min(W, H) * 0.028 * spots[s][2], 0.55);
    }
    /* 흩날리는 벚꽃잎 */
    for (var i = 0; i < 46; i++) {
      var seed = i * 5.3;
      var speed = 26 + hash(seed) * 40;
      var fy = (hash(seed + 1) * (H + 60) + t * speed) % (H + 60) - 30;
      var fx = (hash(seed + 2) * W + Math.sin(t * (0.9 + hash(seed + 3)) + i) * 46 + t * 14) % (W + 40) - 20;
      if (fx < -20) fx += W + 40;
      var fs = Math.min(W, H) * (0.008 + hash(seed + 4) * 0.01);
      c.save(); c.translate(fx, fy); c.rotate(t * (0.8 + hash(seed + 5)) + i);
      c.fillStyle = 'rgba(255,' + (170 + Math.floor(hash(seed + 6) * 50)) + ',215,' + (0.5 + hash(seed + 7) * 0.4).toFixed(2) + ')';
      c.beginPath(); c.ellipse(0, 0, fs * 1.6, fs, 0, 0, TAU); c.fill(); c.restore();
    }
    vignette(c, W, H, 0.22);
  }

  /* ── 5. 용의 등뼈 — 청룡 밤하늘과 별빛 능선 ───────────────────────────── */
  function scDragon(c, W, H, t) {
    c.fillStyle = lgrad(c, 0, 0, 0, H, [[0, '#040a20'], [0.45, '#0a1c48'], [0.8, '#123262'], [1, '#0a1a34']]);
    c.fillRect(0, 0, W, H);
    /* 은하수 띠 */
    c.save(); c.translate(W * 0.5, H * 0.3); c.rotate(-0.42);
    c.fillStyle = lgrad(c, 0, -H * 0.12, 0, H * 0.12, [[0, 'rgba(110,150,255,0)'], [0.5, 'rgba(140,180,255,0.20)'], [1, 'rgba(110,150,255,0)']]);
    c.fillRect(-W, -H * 0.12, W * 2, H * 0.24); c.restore();
    stars(c, W, H, 150, 21, t, H * 0.8);
    /* 달 */
    glowy(c, W * 0.84, H * 0.16, Math.min(W, H) * 0.2, 'rgba(200,225,255,0.7)', 1);
    circle(c, W * 0.84, H * 0.16, Math.min(W, H) * 0.062); c.fillStyle = '#eef3ff'; c.fill();
    /* 청룡 — 구불구불한 몸통(점점 가늘어짐) + 등가시 + 머리 */
    var N = 46;
    var pts = [];
    for (var i = 0; i <= N; i++) {
      var s = i / N;
      var x = W * (0.06 + 0.88 * s);
      var y = H * (0.40 + 0.13 * Math.sin(s * 7.2 - t * 0.5) + 0.05 * Math.sin(s * 15 + t * 0.3) - (s < 0.25 ? (0.25 - s) * 0.7 : 0));
      var r = Math.min(W, H) * (0.048 * (1 - s * 0.72));
      pts.push({ x: x, y: y, r: r });
    }
    /* 발광 후광 */
    c.globalCompositeOperation = 'lighter';
    for (var pass = 0; pass < 2; pass++) {
      for (var j = 0; j <= N; j++) {
        var rr = pass === 0 ? pts[j].r * 2.6 : pts[j].r;
        c.fillStyle = pass === 0 ? 'rgba(40,150,200,0.10)' : 'rgba(60,200,230,0.9)';
        circle(c, pts[j].x, pts[j].y, rr); c.fill();
      }
    }
    c.globalCompositeOperation = 'source-over';
    for (var j2 = 0; j2 <= N; j2++) {
      var p = pts[j2];
      c.fillStyle = 'rgba(8,40,70,0.55)';
      circle(c, p.x, p.y - p.r * 0.18, p.r * 0.78); c.fill();
    }
    /* 등가시(삼각) */
    c.fillStyle = 'rgba(90,230,255,0.85)';
    for (var k = 2; k < N - 1; k += 2) {
      var a = pts[k], b = pts[k + 1];
      var nx = -(b.y - a.y), ny = (b.x - a.x);
      var nl = Math.hypot(nx, ny) || 1; nx /= nl; ny /= nl;
      if (ny > 0) { nx = -nx; ny = -ny; }
      c.beginPath(); c.moveTo(a.x + nx * a.r * 0.9 - nx * a.r * 0.3, a.y + ny * a.r * 0.9 - ny * a.r * 0.3);
      c.lineTo(a.x + nx * (a.r * 2.1), a.y + ny * (a.r * 2.1));
      c.lineTo(a.x + nx * a.r * 0.9 + nx * a.r * 0.3, a.y + ny * a.r * 0.9 + ny * a.r * 0.3);
      c.closePath(); c.fill();
    }
    /* 머리 — 눈·뿔·수염 */
    var hd = pts[0], hd2 = pts[2];
    var ang = Math.atan2(hd2.y - hd.y, hd2.x - hd.x) + Math.PI;
    c.save(); c.translate(hd.x, hd.y); c.rotate(ang);
    c.fillStyle = 'rgba(60,200,235,0.95)';
    c.beginPath(); c.ellipse(-hd.r * 0.6, 0, hd.r * 1.7, hd.r * 1.25, 0, 0, TAU); c.fill();
    c.strokeStyle = 'rgba(150,240,255,0.9)'; c.lineWidth = 2.4; c.lineCap = 'round';
    /* 뿔 */
    c.beginPath(); c.moveTo(-hd.r * 0.8, -hd.r * 1.0); c.quadraticCurveTo(-hd.r * 2.4, -hd.r * 2.1, -hd.r * 3.2, -hd.r * 1.6); c.stroke();
    c.beginPath(); c.moveTo(-hd.r * 0.8, hd.r * 1.0); c.quadraticCurveTo(-hd.r * 2.4, hd.r * 2.1, -hd.r * 3.2, hd.r * 1.6); c.stroke();
    /* 수염 */
    c.beginPath(); c.moveTo(-hd.r * 2.2, hd.r * 0.5); c.quadraticCurveTo(-hd.r * 3.4, hd.r * (1.2 + 0.3 * Math.sin(t * 2)), -hd.r * 4.4, hd.r * (0.6 + 0.4 * Math.sin(t * 2))); c.stroke();
    /* 눈 */
    c.fillStyle = '#fff36b'; circle(c, -hd.r * 1.35, -hd.r * 0.45, hd.r * 0.32); c.fill();
    c.fillStyle = '#102'; circle(c, -hd.r * 1.42, -hd.r * 0.45, hd.r * 0.14); c.fill();
    c.restore();
    /* 별빛 능선 */
    ridge(c, W, H, H * 0.74, H * 0.055, 0.014, 0.3, '#071128', 4.4);
    ridge(c, W, H, H * 0.84, H * 0.05, 0.011, 1.7, '#040b1c', 8.2);
    ridge(c, W, H, H * 0.94, H * 0.03, 0.018, 0.9, '#02060f', 1.9);
    /* 능선의 별가루 */
    for (var d = 0; d < 30; d++) {
      var dx = hash(d * 4.4) * W, dy = H * (0.76 + hash(d * 2.1) * 0.2);
      c.fillStyle = 'rgba(150,220,255,' + (0.25 + 0.5 * Math.abs(Math.sin(t * 1.4 + d))) + ')';
      circle(c, dx, dy, 1.2); c.fill();
    }
    vignette(c, W, H, 0.45);
  }

  /* ── 6. 연꽃 연못 — 잔잔한 수면 위 달빛과 연잎 ─────────────────────────── */
  function scLotus(c, W, H, t) {
    var hy = H * 0.46;
    c.fillStyle = lgrad(c, 0, 0, 0, hy, [[0, '#06142a'], [0.6, '#0e2c50'], [1, '#1a4466']]);
    c.fillRect(0, 0, W, hy);
    c.fillStyle = lgrad(c, 0, hy, 0, H, [[0, '#123a5a'], [0.4, '#0a2844'], [1, '#04121f']]);
    c.fillRect(0, hy, W, H - hy);
    stars(c, W, H, 70, 33, t, hy * 0.86);
    var mx = W * 0.5, my = H * 0.24, mr = Math.min(W, H) * 0.1;
    glowy(c, mx, my, mr * 4.6, 'rgba(240,240,200,0.5)', 1);
    circle(c, mx, my, mr); c.fillStyle = '#f6f2cf'; c.fill();
    circle(c, mx - mr * 0.28, my - mr * 0.18, mr * 0.16); c.fillStyle = 'rgba(210,205,170,0.55)'; c.fill();
    circle(c, mx + mr * 0.22, my + mr * 0.24, mr * 0.12); c.fillStyle = 'rgba(210,205,170,0.5)'; c.fill();
    /* 달빛 반사 기둥 */
    for (var i = 0; i < 26; i++) {
      var ry = hy + 6 + i * ((H - hy) * 0.038);
      var rw = (mr * (0.7 + i * 0.08)) * (0.75 + 0.25 * Math.sin(t * 1.8 + i * 0.9));
      c.strokeStyle = 'rgba(250,245,205,' + (0.34 - i * 0.011) + ')';
      c.lineWidth = 3; c.beginPath(); c.moveTo(mx - rw, ry); c.lineTo(mx + rw, ry); c.stroke();
    }
    /* 수면 잔물결 */
    for (var w2 = 0; w2 < 8; w2++) {
      var wy = hy + (w2 + 0.6) * (H - hy) / 8.5;
      c.strokeStyle = 'rgba(150,210,240,0.10)'; c.lineWidth = 1.4;
      c.beginPath();
      for (var xx = 0; xx <= W; xx += 18) {
        var yy = wy + Math.sin(xx * 0.02 + t * 0.8 + w2) * 2.5;
        if (xx === 0) c.moveTo(xx, yy); else c.lineTo(xx, yy);
      }
      c.stroke();
    }
    /* 연잎 */
    function pad(px, py, rx, ry, a, col) {
      c.save(); c.translate(px, py); c.scale(1, ry / rx);
      c.beginPath(); c.arc(0, 0, rx, 0.22, TAU - 0.22); c.lineTo(0, 0); c.closePath();
      c.fillStyle = col; c.globalAlpha = a; c.fill();
      c.strokeStyle = 'rgba(150,230,180,0.28)'; c.lineWidth = 1.2;
      for (var v = 0; v < 6; v++) { var va = 0.5 + v * 0.95; c.beginPath(); c.moveTo(0, 0); c.lineTo(Math.cos(va) * rx * 0.85, Math.sin(va) * rx * 0.85); c.stroke(); }
      c.restore(); c.globalAlpha = 1;
    }
    var pads = [[0.14, 0.66, 0.11], [0.28, 0.78, 0.14], [0.84, 0.68, 0.12], [0.68, 0.82, 0.15], [0.5, 0.9, 0.13], [0.9, 0.88, 0.1], [0.1, 0.9, 0.12], [0.4, 0.6, 0.07], [0.62, 0.62, 0.06]];
    for (var p = 0; p < pads.length; p++) {
      var bx = W * pads[p][0] + Math.sin(t * 0.5 + p) * 4;
      var by = H * pads[p][1] + Math.cos(t * 0.4 + p * 1.3) * 2;
      pad(bx, by, Math.min(W, H) * pads[p][2], Math.min(W, H) * pads[p][2] * 0.42, 0.82, p % 2 ? '#1d5e46' : '#174b3b');
    }
    /* 연꽃 */
    function lotus(px, py, sc) {
      for (var ring = 2; ring >= 0; ring--) {
        var n = ring === 2 ? 8 : (ring === 1 ? 6 : 4);
        for (var q = 0; q < n; q++) {
          var an = -Math.PI / 2 + (q - (n - 1) / 2) * (ring === 2 ? 0.42 : 0.5);
          var len = sc * (ring === 2 ? 1.25 : (ring === 1 ? 0.95 : 0.62));
          c.save(); c.translate(px, py); c.rotate(an + Math.PI / 2 + Math.sin(t + q) * 0.03);
          c.beginPath(); c.ellipse(0, -len * 0.5, sc * 0.26, len * 0.55, 0, 0, TAU);
          c.fillStyle = ring === 2 ? 'rgba(246,170,200,0.92)' : (ring === 1 ? 'rgba(252,200,220,0.95)' : 'rgba(255,232,240,0.98)');
          c.fill(); c.restore();
        }
      }
      c.fillStyle = '#f7d774'; circle(c, px, py - sc * 0.1, sc * 0.16); c.fill();
    }
    lotus(W * 0.28 + Math.sin(t * 0.5 + 1) * 3, H * 0.80, Math.min(W, H) * 0.042);
    lotus(W * 0.7 + Math.sin(t * 0.5 + 3) * 3, H * 0.80, Math.min(W, H) * 0.05);
    lotus(W * 0.52 + Math.sin(t * 0.5 + 5) * 3, H * 0.68, Math.min(W, H) * 0.028);
    /* 반딧불 */
    for (var f = 0; f < 26; f++) {
      var fx = (hash(f * 3.7) + Math.sin(t * 0.35 + f) * 0.06) * W;
      var fy = hy - H * 0.06 + hash(f * 5.9) * H * 0.52 + Math.sin(t * 0.8 + f * 1.7) * 14;
      var blink = Math.max(0, Math.sin(t * 1.9 + f * 2.3));
      if (blink > 0.15) { glowy(c, fx, fy, 12, 'rgba(240,255,150,0.9)', blink * 0.8); circle(c, fx, fy, 1.6); c.fillStyle = 'rgba(255,255,210,' + blink + ')'; c.fill(); }
    }
    vignette(c, W, H, 0.42);
  }

  /* ── 7. 단풍 고궁 — 가을 단풍 물든 기와지붕 ───────────────────────────── */
  function scAutumn(c, W, H, t) {
    c.fillStyle = lgrad(c, 0, 0, 0, H, [[0, '#ffd79a'], [0.34, '#f7a55c'], [0.62, '#d96a3f'], [1, '#7a2f24']]);
    c.fillRect(0, 0, W, H);
    glowy(c, W * 0.78, H * 0.24, Math.max(W, H) * 0.42, 'rgba(255,238,180,0.9)', 1);
    circle(c, W * 0.78, H * 0.24, Math.min(W, H) * 0.085); c.fillStyle = 'rgba(255,246,206,0.95)'; c.fill();
    ridge(c, W, H, H * 0.5, H * 0.05, 0.011, 0.8, 'rgba(150,70,50,0.42)', 3.3);
    ridge(c, W, H, H * 0.58, H * 0.04, 0.014, 2.2, 'rgba(110,46,38,0.55)', 6.1);
    /* 고궁 기와지붕 silhouettes */
    function hanok(cx, base, w, h, col) {
      c.fillStyle = col;
      /* 몸체 기둥 */
      c.fillRect(cx - w * 0.36, base - h * 0.42, w * 0.72, h * 0.42);
      for (var p = 0; p < 5; p++) { c.clearRect ? 0 : 0; }
      /* 지붕 */
      c.beginPath(); c.moveTo(cx - w * 0.62, base - h * 0.36);
      c.quadraticCurveTo(cx - w * 0.42, base - h * 0.52, cx - w * 0.3, base - h * 0.78);
      c.lineTo(cx + w * 0.3, base - h * 0.78);
      c.quadraticCurveTo(cx + w * 0.42, base - h * 0.52, cx + w * 0.62, base - h * 0.36);
      c.quadraticCurveTo(cx, base - h * 0.26, cx - w * 0.62, base - h * 0.36);
      c.closePath(); c.fill();
      /* 기와 골 */
      c.strokeStyle = 'rgba(255,190,120,0.16)'; c.lineWidth = 1.3;
      for (var i = -3; i <= 3; i++) {
        c.beginPath(); c.moveTo(cx + i * w * 0.085, base - h * 0.74);
        c.quadraticCurveTo(cx + i * w * 0.11, base - h * 0.55, cx + i * w * 0.15, base - h * 0.38); c.stroke();
      }
    }
    hanok(W * 0.5, H * 0.8, W * 0.62, H * 0.52, '#33191b');
    hanok(W * 0.2, H * 0.74, W * 0.26, H * 0.3, 'rgba(51,25,27,0.82)');
    hanok(W * 0.82, H * 0.74, W * 0.26, H * 0.3, 'rgba(51,25,27,0.82)');
    /* 담장 */
    c.fillStyle = '#2a1416'; c.fillRect(0, H * 0.82, W, H * 0.18);
    /* 단풍나무 — 잎 뭉치 */
    function mapleTree(px, py, sc, seed) {
      c.strokeStyle = '#3a1a14'; c.lineWidth = sc * 0.09; c.lineCap = 'round';
      c.beginPath(); c.moveTo(px, py); c.quadraticCurveTo(px - sc * 0.08, py - sc * 0.5, px, py - sc * 0.9); c.stroke();
      var cols = ['#e0572b', '#f08a2e', '#c9352b', '#f6b23e', '#a62a2a'];
      for (var b = 0; b < 16; b++) {
        var an = hash(seed + b * 2.1) * TAU, rr = hash(seed + b * 4.7) * sc * 0.62;
        var bx = px + Math.cos(an) * rr + Math.sin(t * 0.7 + b) * 2.5;
        var by = py - sc * 0.85 + Math.sin(an) * rr * 0.62;
        c.fillStyle = cols[b % cols.length]; c.globalAlpha = 0.86;
        circle(c, bx, by, sc * (0.16 + hash(seed + b) * 0.12)); c.fill();
      }
      c.globalAlpha = 1;
    }
    mapleTree(W * 0.1, H * 0.98, H * 0.62, 1.1);
    mapleTree(W * 0.9, H * 0.98, H * 0.58, 5.4);
    mapleTree(W * 0.3, H * 0.95, H * 0.36, 9.7);
    mapleTree(W * 0.72, H * 0.95, H * 0.4, 13.2);
    /* 흩날리는 단풍잎 */
    for (var i = 0; i < 34; i++) {
      var seed2 = i * 6.1;
      var fy = (hash(seed2) * (H + 50) + t * (30 + hash(seed2 + 1) * 40)) % (H + 50) - 25;
      var fx = (hash(seed2 + 2) * W + Math.sin(t * 1.1 + i) * 52 + t * 18) % (W + 40) - 20;
      if (fx < -20) fx += W + 40;
      var fs = Math.min(W, H) * (0.012 + hash(seed2 + 3) * 0.012);
      c.save(); c.translate(fx, fy); c.rotate(t * (1.2 + hash(seed2 + 4)) + i);
      c.fillStyle = ['#e2502a', '#f08a2e', '#c9352b', '#f6b23e'][i % 4]; c.globalAlpha = 0.9;
      for (var l = 0; l < 5; l++) {
        var la = l / 5 * TAU;
        c.beginPath(); c.ellipse(Math.cos(la) * fs * 0.6, Math.sin(la) * fs * 0.6, fs * 0.62, fs * 0.3, la, 0, TAU); c.fill();
      }
      c.restore(); c.globalAlpha = 1;
    }
    vignette(c, W, H, 0.36);
  }

  /* ── 8. 나비 날개 — 라벤더 노을 초원 ──────────────────────────────────── */
  function scLavender(c, W, H, t) {
    c.fillStyle = lgrad(c, 0, 0, 0, H, [[0, '#33245f'], [0.3, '#7a4fa8'], [0.55, '#d989b8'], [0.72, '#f7b695'], [1, '#6b4a8a']]);
    c.fillRect(0, 0, W, H);
    glowy(c, W * 0.5, H * 0.66, Math.min(W, H) * 0.5, 'rgba(255,215,170,0.9)', 1);
    circle(c, W * 0.5, H * 0.68, Math.min(W, H) * 0.12); c.fillStyle = '#ffe2b8'; c.fill();
    /* 노을 구름 */
    for (var i = 0; i < 7; i++) {
      var cx = ((hash(i * 3.3) * W + t * (5 + i)) % (W + 300)) - 150;
      var cy = H * (0.1 + hash(i * 7.1) * 0.36);
      c.fillStyle = 'rgba(255,' + (170 + i * 8) + ',200,0.34)';
      for (var q = 0; q < 4; q++) { c.beginPath(); c.ellipse(cx + q * 34 - 50, cy + (q % 2) * 7, 46 - q * 5, 18 - q * 2, 0, 0, TAU); c.fill(); }
    }
    /* 초원 언덕 + 라벤더 밭 */
    ridge(c, W, H, H * 0.72, H * 0.035, 0.008, 0.5, '#4b3272', 2.7);
    ridge(c, W, H, H * 0.79, H * 0.035, 0.011, 1.6, '#3a2760', 6.4);
    ridge(c, W, H, H * 0.87, H * 0.03, 0.014, 0.2, '#2a1c48', 9.9);
    /* 라벤더 줄기 — 물결치는 보라 이삭 */
    for (var r = 0; r < 5; r++) {
      var baseY = H * (0.78 + r * 0.048);
      var stepX = Math.max(8, W / (60 - r * 6));
      for (var x = -10; x < W + 10; x += stepX) {
        var sway = Math.sin(t * 0.9 + x * 0.02 + r) * (3 + r * 2);
        var len = H * (0.035 + r * 0.012) * (0.8 + hash(x + r) * 0.5);
        c.strokeStyle = r < 2 ? 'rgba(150,110,210,0.5)' : (r < 4 ? 'rgba(120,80,190,0.62)' : 'rgba(96,60,160,0.72)');
        c.lineWidth = 2.4 + r * 0.7; c.lineCap = 'round';
        c.beginPath(); c.moveTo(x, baseY); c.quadraticCurveTo(x + sway * 0.4, baseY - len * 0.6, x + sway, baseY - len); c.stroke();
      }
    }
    /* 나비 */
    function butterfly(bx, by, sc, col, ph) {
      var flap = Math.abs(Math.sin(t * 9 + ph));
      c.save(); c.translate(bx, by); c.rotate(Math.sin(t * 1.3 + ph) * 0.3);
      c.fillStyle = col;
      c.save(); c.scale(0.3 + flap * 0.7, 1);
      c.beginPath(); c.ellipse(-sc * 0.55, -sc * 0.22, sc * 0.55, sc * 0.42, -0.4, 0, TAU); c.fill();
      c.beginPath(); c.ellipse(sc * 0.55, -sc * 0.22, sc * 0.55, sc * 0.42, 0.4, 0, TAU); c.fill();
      c.beginPath(); c.ellipse(-sc * 0.42, sc * 0.3, sc * 0.38, sc * 0.28, 0.3, 0, TAU); c.fill();
      c.beginPath(); c.ellipse(sc * 0.42, sc * 0.3, sc * 0.38, sc * 0.28, -0.3, 0, TAU); c.fill();
      c.restore();
      c.fillStyle = '#2b1b3a'; c.beginPath(); c.ellipse(0, 0, sc * 0.12, sc * 0.46, 0, 0, TAU); c.fill();
      c.restore();
    }
    var bcols = ['rgba(255,240,170,0.95)', 'rgba(190,230,255,0.95)', 'rgba(255,190,225,0.95)', 'rgba(240,255,210,0.95)', 'rgba(220,190,255,0.95)', 'rgba(255,215,150,0.95)'];
    for (var b = 0; b < 6; b++) {
      var bx = W * (0.18 + 0.13 * b) + Math.sin(t * (0.5 + b * 0.08) + b * 2) * W * 0.09;
      var by = H * (0.34 + 0.07 * (b % 3)) + Math.cos(t * (0.7 + b * 0.1) + b) * H * 0.09;
      butterfly(bx, by, Math.min(W, H) * (0.032 + (b % 2) * 0.012), bcols[b], b * 1.7);
    }
    vignette(c, W, H, 0.34);
  }

  /* ── 9. 등불 야시장 — 따뜻한 붉은 홍등 거리 ────────────────────────────── */
  function scLantern(c, W, H, t) {
    c.fillStyle = lgrad(c, 0, 0, 0, H, [[0, '#1a0709'], [0.4, '#3c110f'], [0.75, '#5e1d13'], [1, '#2a0a08']]);
    c.fillRect(0, 0, W, H);
    /* 은은한 보케 */
    for (var b = 0; b < 26; b++) {
      var bx = hash(b * 3.7) * W, by = hash(b * 7.3) * H * 0.8;
      var br = 10 + hash(b * 1.9) * 26;
      glowy(c, bx, by, br * 2.2, 'rgba(255,150,70,0.5)', 0.22 + 0.12 * Math.sin(t * 1.2 + b));
    }
    /* 등 줄 3개 — 줄에 매달린 홍등 */
    for (var row = 0; row < 3; row++) {
      var ly = H * (0.14 + row * 0.17);
      var s = [1.0, 0.82, 0.68][row];
      c.strokeStyle = 'rgba(40,18,10,0.9)'; c.lineWidth = 2;
      c.beginPath(); c.moveTo(0, ly); c.quadraticCurveTo(W / 2, ly + H * 0.035, W, ly); c.stroke();
      var n = Math.max(4, Math.round(W / (86 * s)));
      for (var i = 0; i < n; i++) {
        var lx = (i + 0.5) / n * W + Math.sin(t * 0.7 + i + row) * 4;
        var sag = Math.sin((i + 0.5) / n * Math.PI) * H * 0.035;
        var top = ly + sag;
        var rx = Math.min(W, H) * 0.038 * s, ry = rx * 1.28;
        var cy = top + ry + 8;
        var swing = Math.sin(t * 1.1 + i * 1.3 + row * 2) * 0.07;
        c.save(); c.translate(lx, top); c.rotate(swing);
        /* 빛무리 */
        glowy(c, 0, 8 + ry, ry * 3.4, 'rgba(255,120,60,0.85)', 0.5);
        /* 매다는 줄·꼭지 */
        c.strokeStyle = '#2a120c'; c.lineWidth = 2; c.beginPath(); c.moveTo(0, 0); c.lineTo(0, 8); c.stroke();
        c.fillStyle = '#d8a23a'; c.fillRect(-rx * 0.36, 8, rx * 0.72, ry * 0.16);
        /* 등 본체 */
        c.fillStyle = rgrad(c, -rx * 0.25, 8 + ry * 0.8, rx * 0.1, ry * 1.5, [[0, '#ffb054'], [0.45, '#ee3d24'], [1, '#8e170f']]);
        c.beginPath(); c.ellipse(0, 8 + ry, rx, ry, 0, 0, TAU); c.fill();
        /* 골 */
        c.strokeStyle = 'rgba(90,15,10,0.45)'; c.lineWidth = 1;
        for (var g = -2; g <= 2; g++) { c.beginPath(); c.ellipse(g * rx * 0.3, 8 + ry, rx * 0.16, ry, 0, 0, TAU); c.stroke(); }
        /* 꼬리 술 */
        c.fillStyle = '#d8a23a'; c.fillRect(-rx * 0.36, 8 + ry * 1.9, rx * 0.72, ry * 0.16);
        c.strokeStyle = '#c43a26'; c.lineWidth = 2.2;
        for (var q = -1; q <= 1; q++) { c.beginPath(); c.moveTo(q * 2, 8 + ry * 2.06); c.lineTo(q * 3 + Math.sin(t * 2 + i) * 3, 8 + ry * 2.8); c.stroke(); }
        c.restore();
      }
    }
    /* 노점 지붕 실루엣(아래) */
    for (var st = 0; st < 4; st++) {
      var sx0 = st / 4 * W - 20, sw = W / 4 + 40;
      c.fillStyle = st % 2 ? '#200a08' : '#2a0d0a';
      c.beginPath(); c.moveTo(sx0, H); c.lineTo(sx0 + 10, H * 0.8); c.lineTo(sx0 + sw - 10, H * 0.8); c.lineTo(sx0 + sw, H); c.closePath(); c.fill();
      /* 노점 등불 */
      glowy(c, sx0 + sw * 0.5, H * 0.88, 46, 'rgba(255,190,90,0.85)', 0.5);
      circle(c, sx0 + sw * 0.5, H * 0.88, 5); c.fillStyle = 'rgba(255,225,150,0.95)'; c.fill();
    }
    /* 떠오르는 불티 */
    for (var f = 0; f < 24; f++) {
      var fx = hash(f * 4.1) * W + Math.sin(t * 0.8 + f) * 12;
      var fy = H - ((t * (22 + hash(f) * 26) + hash(f * 2.9) * H) % (H * 0.95));
      c.fillStyle = 'rgba(255,' + (160 + Math.floor(hash(f * 3.3) * 70)) + ',80,' + (0.35 + 0.4 * Math.abs(Math.sin(t * 2 + f))) + ')';
      circle(c, fx, fy, 1.6 + hash(f * 1.7) * 1.6); c.fill();
    }
    vignette(c, W, H, 0.5);
  }

  /* ── 10. 얼음 성채 — 겨울 설산과 오로라 ───────────────────────────────── */
  function scIce(c, W, H, t) {
    c.fillStyle = lgrad(c, 0, 0, 0, H, [[0, '#03081a'], [0.4, '#081a3c'], [0.75, '#123058'], [1, '#0a1c34']]);
    c.fillRect(0, 0, W, H);
    stars(c, W, H, 90, 41, t, H * 0.62);
    /* 오로라 — 세 겹의 커튼 */
    c.save(); c.globalCompositeOperation = 'lighter';
    for (var band = 0; band < 3; band++) {
      var pts = [], N = 42, x, y;
      for (var i = 0; i <= N; i++) {
        x = i / N * W;
        y = H * (0.20 + band * 0.07) + Math.sin(x * 0.007 + t * (0.35 + band * 0.1) + band * 1.9) * H * 0.05 + Math.sin(x * 0.02 + t * 0.6) * H * 0.012;
        pts.push({ x: x, y: y });
      }
      var cols = [['rgba(90,255,190,', 'rgba(80,190,255,'], ['rgba(120,220,255,', 'rgba(170,120,255,'], ['rgba(130,255,170,', 'rgba(80,150,255,']][band];
      for (var q = 0; q <= N; q++) {
        var len = H * (0.16 + 0.07 * Math.sin(pts[q].x * 0.013 + t * 0.8 + band) + band * 0.03);
        var g = c.createLinearGradient(0, pts[q].y, 0, pts[q].y + len);
        var a = 0.30 - band * 0.06;
        g.addColorStop(0, cols[0] + a + ')');
        g.addColorStop(0.35, cols[1] + (a * 0.7) + ')');
        g.addColorStop(1, cols[1] + '0)');
        c.strokeStyle = g; c.lineWidth = W / N + 3;
        c.beginPath(); c.moveTo(pts[q].x, pts[q].y); c.lineTo(pts[q].x + Math.sin(t * 0.5 + q * 0.3 + band) * 8, pts[q].y + len); c.stroke();
      }
    }
    c.restore();
    /* 설산 3겹 */
    ridge(c, W, H, H * 0.62, H * 0.075, 0.011, 0.8, '#28466c', 2.4);
    ridge(c, W, H, H * 0.68, H * 0.065, 0.014, 2.2, '#1a3155', 6.8);
    /* 눈 덮인 앞 능선 */
    ridge(c, W, H, H * 0.80, H * 0.05, 0.017, 0.3, '#0e2038', 9.1);
    /* 얼음 성채 실루엣 */
    function tower(cx, base, w, h, col) {
      c.fillStyle = col;
      c.fillRect(cx - w / 2, base - h, w, h);
      c.beginPath(); c.moveTo(cx - w * 0.72, base - h); c.lineTo(cx, base - h * 1.55); c.lineTo(cx + w * 0.72, base - h); c.closePath(); c.fill();
      /* 창 불빛 */
      for (var k = 0; k < 3; k++) {
        var wy = base - h * (0.72 - k * 0.2), wx = cx + (k % 2 ? w * 0.16 : -w * 0.12);
        c.fillStyle = 'rgba(255,214,120,' + (0.6 + 0.35 * Math.sin(t * 2 + k + cx)) + ')';
        c.fillRect(wx - w * 0.06, wy - w * 0.12, w * 0.12, w * 0.2);
      }
    }
    var gy = H * 0.92;
    c.fillStyle = '#0a1728';
    c.fillRect(W * 0.32, gy - H * 0.10, W * 0.36, H * 0.10);
    for (var cr = 0; cr < 9; cr++) c.fillRect(W * 0.32 + cr * W * 0.04, gy - H * 0.115, W * 0.02, H * 0.015);
    tower(W * 0.32, gy, W * 0.06, H * 0.20, '#0d1d33');
    tower(W * 0.68, gy, W * 0.06, H * 0.20, '#0d1d33');
    tower(W * 0.5, gy, W * 0.085, H * 0.27, '#10233c');
    tower(W * 0.42, gy, W * 0.04, H * 0.14, '#0c1c31');
    tower(W * 0.58, gy, W * 0.04, H * 0.14, '#0c1c31');
    /* 얼음 호수 반짝임 */
    c.fillStyle = lgrad(c, 0, H * 0.92, 0, H, [[0, 'rgba(120,200,255,0.22)'], [1, 'rgba(10,26,48,0.9)']]);
    c.fillRect(0, H * 0.92, W, H * 0.08);
    for (var g2 = 0; g2 < 20; g2++) {
      var gx = hash(g2 * 3.1) * W, gyy = H * (0.93 + hash(g2 * 5.3) * 0.06);
      c.fillStyle = 'rgba(190,235,255,' + (0.15 + 0.4 * Math.abs(Math.sin(t * 1.6 + g2))) + ')';
      c.fillRect(gx, gyy, 10 + hash(g2) * 16, 1.6);
    }
    /* 눈 내림 */
    for (var sn = 0; sn < 70; sn++) {
      var seed = sn * 3.3;
      var sy = (hash(seed) * (H + 30) + t * (24 + hash(seed + 1) * 40)) % (H + 30) - 15;
      var sx = (hash(seed + 2) * W + Math.sin(t * 0.9 + sn) * 22) % (W + 20) - 10;
      if (sx < 0) sx += W + 20;
      var sr = 0.8 + hash(seed + 3) * 2.0;
      c.fillStyle = 'rgba(235,245,255,' + (0.4 + hash(seed + 4) * 0.5) + ')';
      circle(c, sx, sy, sr); c.fill();
    }
    vignette(c, W, H, 0.42);
  }

  /* ── 11. 봉황의 전당 — 진홍빛 금박 동양화 ─────────────────────────────── */
  function scPhoenix(c, W, H, t) {
    c.fillStyle = rgrad(c, W / 2, H * 0.42, 10, Math.max(W, H) * 0.85, [[0, '#8a1622'], [0.45, '#5a0d16'], [1, '#1f0508']]);
    c.fillRect(0, 0, W, H);
    /* 금박 테두리 문양 */
    c.strokeStyle = 'rgba(255,205,110,0.32)'; c.lineWidth = 2;
    var m = Math.min(W, H) * 0.035;
    c.strokeRect(m, m, W - m * 2, H - m * 2);
    c.strokeStyle = 'rgba(255,205,110,0.16)'; c.lineWidth = 1;
    c.strokeRect(m * 1.5, m * 1.5, W - m * 3, H - m * 3);
    /* 상서로운 구름 문양 */
    function cloudMotif(cx, cy, sc, rot, alpha) {
      c.save(); c.translate(cx, cy); c.rotate(rot + Math.sin(t * 0.4 + cx) * 0.03);
      c.strokeStyle = 'rgba(255,200,110,' + alpha + ')'; c.lineWidth = Math.max(1.4, sc * 0.07); c.lineCap = 'round';
      c.beginPath(); c.arc(0, 0, sc, 0.3, Math.PI * 1.75); c.stroke();
      c.beginPath(); c.arc(sc * 0.9, -sc * 0.15, sc * 0.62, 0.2, Math.PI * 1.7); c.stroke();
      c.beginPath(); c.arc(-sc * 0.95, -sc * 0.1, sc * 0.56, 0.1, Math.PI * 1.6); c.stroke();
      c.beginPath(); c.moveTo(-sc * 1.5, sc * 0.75); c.lineTo(sc * 1.55, sc * 0.75); c.stroke();
      c.restore();
    }
    for (var i = 0; i < 7; i++) {
      var cx = W * (0.12 + hash(i * 3.1) * 0.76) + Math.sin(t * 0.3 + i) * 8;
      var cy = H * (0.1 + hash(i * 5.7) * 0.8);
      cloudMotif(cx, cy, Math.min(W, H) * (0.028 + hash(i) * 0.02), hash(i * 2.2) * 2 - 1, 0.26);
    }
    /* 금빛 해 */
    var sx = W * 0.5, sy = H * 0.34, sr = Math.min(W, H) * 0.13;
    glowy(c, sx, sy, sr * 4.4, 'rgba(255,190,80,0.8)', 1);
    circle(c, sx, sy, sr); c.fillStyle = rgrad(c, sx - sr * 0.3, sy - sr * 0.3, sr * 0.1, sr * 1.2, [[0, '#ffeaa8'], [0.5, '#f2b64a'], [1, '#b06a1c']]); c.fill();
    /* 봉황 — 활짝 편 날개 */
    c.save(); c.translate(W * 0.5, H * 0.52 + Math.sin(t * 1.1) * H * 0.012);
    var fs = Math.min(W, H) * 0.17;
    c.fillStyle = rgrad(c, 0, 0, fs * 0.1, fs * 2.2, [[0, 'rgba(255,238,170,0.98)'], [0.5, 'rgba(255,190,70,0.92)'], [1, 'rgba(180,90,20,0.25)']]);
    /* 왼쪽 날개 */
    c.beginPath(); c.moveTo(-fs * 0.18, 0);
    c.quadraticCurveTo(-fs * 1.0, -fs * 1.0, -fs * 2.2, -fs * 0.7);
    c.quadraticCurveTo(-fs * 1.6, -fs * 0.42, -fs * 1.9, -fs * 0.1);
    c.quadraticCurveTo(-fs * 1.3, -fs * 0.05, -fs * 1.5, fs * 0.24);
    c.quadraticCurveTo(-fs * 0.9, fs * 0.18, -fs * 0.2, fs * 0.34);
    c.closePath(); c.fill();
    /* 오른쪽 날개 */
    c.beginPath(); c.moveTo(fs * 0.18, 0);
    c.quadraticCurveTo(fs * 1.0, -fs * 1.0, fs * 2.2, -fs * 0.7);
    c.quadraticCurveTo(fs * 1.6, -fs * 0.42, fs * 1.9, -fs * 0.1);
    c.quadraticCurveTo(fs * 1.3, -fs * 0.05, fs * 1.5, fs * 0.24);
    c.quadraticCurveTo(fs * 0.9, fs * 0.18, fs * 0.2, fs * 0.34);
    c.closePath(); c.fill();
    /* 몸통 */
    c.fillStyle = 'rgba(255,225,140,0.98)';
    c.beginPath(); c.ellipse(0, fs * 0.1, fs * 0.24, fs * 0.48, 0, 0, TAU); c.fill();
    /* 꼬리 깃 */
    c.strokeStyle = 'rgba(255,170,70,0.85)'; c.lineCap = 'round';
    for (var tl = -2; tl <= 2; tl++) {
      c.lineWidth = fs * 0.075;
      c.beginPath(); c.moveTo(tl * fs * 0.05, fs * 0.5);
      c.quadraticCurveTo(tl * fs * 0.4, fs * 0.95, tl * fs * 0.5 + Math.sin(t * 1.7 + tl) * fs * 0.08, fs * 1.55); c.stroke();
    }
    /* 머리·부리·볏 */
    c.fillStyle = 'rgba(255,232,150,0.98)';
    circle(c, 0, -fs * 0.46, fs * 0.17); c.fill();
    c.beginPath(); c.moveTo(fs * 0.14, -fs * 0.5); c.lineTo(fs * 0.34, -fs * 0.44); c.lineTo(fs * 0.14, -fs * 0.38); c.closePath(); c.fill();
    c.strokeStyle = 'rgba(255,120,60,0.95)'; c.lineWidth = fs * 0.05;
    for (var cr2 = -1; cr2 <= 1; cr2++) { c.beginPath(); c.moveTo(cr2 * fs * 0.05, -fs * 0.6); c.quadraticCurveTo(cr2 * fs * 0.14, -fs * 0.78, cr2 * fs * 0.2 + Math.sin(t * 2 + cr2) * 4, -fs * 0.9); c.stroke(); }
    circle(c, -fs * 0.02, -fs * 0.48, fs * 0.035); c.fillStyle = '#3a1408'; c.fill();
    /* 날개 깃줄 */
    c.strokeStyle = 'rgba(150,70,20,0.4)'; c.lineWidth = 1.5;
    for (var q = -2; q <= 2; q++) if (q !== 0) {
      c.beginPath(); c.moveTo(q * fs * 0.14, -fs * 0.08); c.lineTo(q * fs * 0.62, -fs * (0.42 - Math.abs(q) * 0.08)); c.stroke();
    }
    c.restore();
    /* 금가루 */
    for (var g = 0; g < 34; g++) {
      var gx = hash(g * 3.7) * W + Math.sin(t * 0.6 + g) * 16;
      var gy = H - ((t * (10 + hash(g) * 20) + hash(g * 2.3) * H) % (H + 20));
      var ga = 0.25 + 0.55 * Math.abs(Math.sin(t * 1.6 + g * 1.2));
      glowy(c, gx, gy, 9, 'rgba(255,215,120,0.9)', ga * 0.7);
      c.fillStyle = 'rgba(255,240,190,' + ga + ')'; circle(c, gx, gy, 1.4); c.fill();
    }
    vignette(c, W, H, 0.5);
  }

  /* ── 12. 만월의 성 — 보름달 아래 푸른 은하수 ──────────────────────────── */
  function scMoon(c, W, H, t) {
    c.fillStyle = lgrad(c, 0, 0, 0, H, [[0, '#02050f'], [0.4, '#081634'], [0.72, '#122a55'], [1, '#0a1a33']]);
    c.fillRect(0, 0, W, H);
    /* 은하수 — 비스듬한 띠 + 촘촘한 별 */
    c.save(); c.translate(W * 0.45, H * 0.30); c.rotate(-0.52);
    for (var b = 0; b < 4; b++) {
      c.fillStyle = lgrad(c, 0, -H * (0.09 + b * 0.02), 0, H * (0.09 + b * 0.02), [[0, 'rgba(120,150,255,0)'], [0.5, 'rgba(' + (140 + b * 15) + ',' + (160 + b * 10) + ',255,' + (0.10 - b * 0.018) + ')'], [1, 'rgba(120,150,255,0)']]);
      c.fillRect(-W * 1.3, -H * (0.09 + b * 0.02), W * 2.6, H * (0.18 + b * 0.04));
    }
    for (var s = 0; s < 150; s++) {
      var sx = (hash(s * 3.1) - 0.5) * W * 2.2, sy = (hash(s * 7.7) - 0.5) * H * 0.34;
      var tw = 0.3 + 0.6 * Math.abs(Math.sin(t * (0.5 + hash(s) * 1.3) + s));
      c.fillStyle = 'rgba(220,230,255,' + tw + ')';
      circle(c, sx, sy, 0.6 + hash(s * 1.7) * 1.1); c.fill();
    }
    c.restore();
    stars(c, W, H, 130, 57, t, H * 0.72);
    /* 보름달 */
    var mx = W * 0.66, my = H * 0.24, mr = Math.min(W, H) * 0.13;
    glowy(c, mx, my, mr * 4.6, 'rgba(220,230,255,0.75)', 1);
    circle(c, mx, my, mr); c.fillStyle = rgrad(c, mx - mr * 0.25, my - mr * 0.25, mr * 0.15, mr * 1.15, [[0, '#fffdf0'], [0.6, '#f3ecc8'], [1, '#d7cba0']]); c.fill();
    c.fillStyle = 'rgba(190,180,140,0.45)';
    circle(c, mx - mr * 0.3, my - mr * 0.15, mr * 0.2); c.fill();
    circle(c, mx + mr * 0.25, my + mr * 0.25, mr * 0.15); c.fill();
    circle(c, mx + mr * 0.3, my - mr * 0.3, mr * 0.09); c.fill();
    circle(c, mx - mr * 0.15, my + mr * 0.4, mr * 0.11); c.fill();
    /* 언덕 위 성 */
    ridge(c, W, H, H * 0.74, H * 0.04, 0.012, 0.4, '#0a1730', 3.5);
    var gy = H * 0.8;
    c.fillStyle = '#071124';
    c.fillRect(W * 0.22, gy - H * 0.1, W * 0.4, H * 0.1);
    function st(x, w, h) {
      c.fillStyle = '#071124';
      c.fillRect(x - w / 2, gy - H * 0.1 - h, w, h);
      c.beginPath(); c.moveTo(x - w * 0.72, gy - H * 0.1 - h); c.lineTo(x, gy - H * 0.1 - h * 1.6); c.lineTo(x + w * 0.72, gy - H * 0.1 - h); c.closePath(); c.fill();
      for (var k = 0; k < 2; k++) {
        c.fillStyle = 'rgba(255,214,120,' + (0.55 + 0.4 * Math.sin(t * 2.2 + k + x)) + ')';
        c.fillRect(x - 2, gy - H * 0.1 - h * (0.66 - k * 0.32), 4, 6);
      }
    }
    st(W * 0.24, W * 0.05, H * 0.1);
    st(W * 0.6, W * 0.05, H * 0.1);
    st(W * 0.42, W * 0.075, H * 0.16);
    st(W * 0.33, W * 0.035, H * 0.06);
    st(W * 0.51, W * 0.035, H * 0.06);
    /* 호수 반사 */
    c.fillStyle = lgrad(c, 0, H * 0.84, 0, H, [[0, 'rgba(60,100,170,0.45)'], [1, '#040b18']]);
    c.fillRect(0, H * 0.84, W, H * 0.16);
    for (var i = 0; i < 16; i++) {
      var ry = H * 0.855 + i * H * 0.009;
      var rw = mr * (0.9 - i * 0.03) * (0.7 + 0.3 * Math.sin(t * 2 + i * 1.1));
      c.strokeStyle = 'rgba(240,235,200,' + (0.3 - i * 0.016) + ')';
      c.lineWidth = 2.2; c.beginPath(); c.moveTo(mx - rw, ry); c.lineTo(mx + rw, ry); c.stroke();
    }
    vignette(c, W, H, 0.46);
  }

  var DRAW = {
    turtle: scTurtle, bamboo: scBamboo, desert: scDesert, sakura: scSakura, dragon: scDragon,
    lotus: scLotus, autumn: scAutumn, lavender: scLavender, lantern: scLantern, ice: scIce,
    phoenix: scPhoenix, moon: scMoon
  };

  function draw(c, W, H, themeId, t) {
    var fn = DRAW[themeId] || DRAW.turtle;
    c.save();
    try { fn(c, W, H, t || 0); } catch (e) { c.restore(); c.fillStyle = '#0c3d33'; c.fillRect(0, 0, W, H); return; }
    c.restore();
  }

  root.SH_SCENES = { THEMES: THEMES, draw: draw, has: function (id) { return !!DRAW[id]; }, themeName: function (id) { for (var i = 0; i < THEMES.length; i++) if (THEMES[i].id === id) return THEMES[i].name; return id; } };
})(window);
