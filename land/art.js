/* =============================================================================
   한판 땅따먹기 · art.js — 숨겨진 그림 10장 + 덮개(커버) 절차적 아트 (Canvas 2D)
   -----------------------------------------------------------------------------
   · 외부 이미지·유료 생성 없이 브라우저 안에서 그리는 고해상도 일러스트(960×720).
   · 일반 공개용: 건전한 풍경·판타지 일러스트 10장.
   · 관리자(portal_admin.js)가 성인용 그림 셋·개별 그림(art:1~10)을 주면
     app.js 가 LandRenderer.setArtImage 로 그 그림을 덮어쓴다(이 파일은 기본 그림만).
   · window.LandArt.makeArt(i) / makeCover(i, w, h) / makeEmblem(...)
   ============================================================================= */
(function (root) {
  'use strict';
  var LW = 960, LH = 720;

  function mk(w, h) { var c = document.createElement('canvas'); c.width = w; c.height = h; return c; }
  function rng(seed) {
    var a = seed >>> 0;
    return function () {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function lin(ctx, x0, y0, x1, y1, stops) {
    var g = ctx.createLinearGradient(x0, y0, x1, y1);
    for (var i = 0; i < stops.length; i++) g.addColorStop(stops[i][0], stops[i][1]);
    return g;
  }
  function rad(ctx, x, y, r0, r1, stops, fx, fy) {
    var g = ctx.createRadialGradient(fx == null ? x : fx, fy == null ? y : fy, r0, x, y, r1);
    for (var i = 0; i < stops.length; i++) g.addColorStop(stops[i][0], stops[i][1]);
    return g;
  }
  function glow(ctx, x, y, r, color, a) {
    ctx.save();
    ctx.globalAlpha = a == null ? 0.5 : a;
    ctx.fillStyle = rad(ctx, x, y, 0, r, [[0, color], [1, 'rgba(0,0,0,0)']]);
    ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill();
    ctx.restore();
  }
  function poly(ctx, pts, fill, stroke, lw) {
    ctx.beginPath();
    for (var i = 0; i < pts.length; i++) { if (i) ctx.lineTo(pts[i][0], pts[i][1]); else ctx.moveTo(pts[i][0], pts[i][1]); }
    ctx.closePath();
    if (fill) { ctx.fillStyle = fill; ctx.fill(); }
    if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = lw || 2; ctx.stroke(); }
  }
  function circle(ctx, x, y, r, fill, stroke, lw) {
    ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2);
    if (fill) { ctx.fillStyle = fill; ctx.fill(); }
    if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = lw || 2; ctx.stroke(); }
  }
  function stars(ctx, n, r, x0, y0, x1, y1, cols, big) {
    var rr = rng(((x0 * 13 + y0 * 7 + n) ^ 0x9e37) >>> 0);
    cols = cols || ['#ffffff', '#cfe2ff', '#ffecc4'];
    for (var i = 0; i < n; i++) {
      var x = x0 + rr() * (x1 - x0), y = y0 + rr() * (y1 - y0);
      var s = 0.4 + rr() * (big ? 1.9 : 1.2);
      ctx.globalAlpha = 0.35 + rr() * 0.65;
      ctx.fillStyle = cols[Math.floor(rr() * cols.length)];
      ctx.beginPath(); ctx.arc(x, y, s, 0, Math.PI * 2); ctx.fill();
      if (big && rr() < 0.045) {
        ctx.globalAlpha = 0.9;
        ctx.strokeStyle = '#ffffff'; ctx.lineWidth = 1.2;
        ctx.beginPath(); ctx.moveTo(x - 6, y); ctx.lineTo(x + 6, y); ctx.moveTo(x, y - 6); ctx.lineTo(x, y + 6); ctx.stroke();
      }
    }
    ctx.globalAlpha = 1;
  }
  function clouds(ctx, y, col, alpha, seed, scale) {
    var rr = rng(seed);
    ctx.save(); ctx.globalAlpha = alpha == null ? 0.85 : alpha; ctx.fillStyle = col;
    for (var i = 0; i < 22; i++) {
      var cx = rr() * 1100 - 70, cy = y + (rr() - 0.5) * 50, s = (60 + rr() * 90) * (scale || 1);
      ctx.beginPath();
      ctx.arc(cx, cy, s * 0.55, 0, Math.PI * 2);
      ctx.arc(cx + s * 0.5, cy + s * 0.1, s * 0.42, 0, Math.PI * 2);
      ctx.arc(cx - s * 0.5, cy + s * 0.12, s * 0.38, 0, Math.PI * 2);
      ctx.arc(cx + s * 0.15, cy - s * 0.22, s * 0.4, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }

  /* ═════════════ 1. 별밤 등대 ═════════════ */
  function scene1(ctx) {
    ctx.fillStyle = lin(ctx, 0, 0, 0, LH, [[0, '#040a20'], [0.45, '#0a1e48'], [0.66, '#17427c'], [0.67, '#0a2a5a'], [1, '#04122e']]);
    ctx.fillRect(0, 0, LW, LH);
    // 은하수 띠
    ctx.save(); ctx.translate(330, 130); ctx.rotate(-0.42);
    ctx.globalAlpha = 0.5; ctx.fillStyle = rad(ctx, 0, 0, 0, 420, [[0, 'rgba(160,190,255,.55)'], [0.5, 'rgba(110,120,230,.22)'], [1, 'rgba(0,0,0,0)']]);
    ctx.scale(1, 0.36); ctx.beginPath(); ctx.arc(0, 0, 420, 0, Math.PI * 2); ctx.fill();
    ctx.restore();
    var rr = rng(101);
    for (var i = 0; i < 380; i++) {           // 은하수 별가루
      var t = rr() * 2 - 1, dx = t * 430, dy = (rr() - 0.5) * 150;
      var x = 330 + dx * Math.cos(-0.42) - dy * Math.sin(-0.42);
      var y = 130 + dx * Math.sin(-0.42) + dy * Math.cos(-0.42);
      ctx.globalAlpha = 0.25 + rr() * 0.6;
      ctx.fillStyle = rr() < 0.3 ? '#ffd9a8' : '#dfe9ff';
      ctx.beginPath(); ctx.arc(x, y, 0.5 + rr() * 1.1, 0, Math.PI * 2); ctx.fill();
    }
    ctx.globalAlpha = 1;
    stars(ctx, 260, 1, 0, 0, LW, 460, ['#ffffff', '#bcd4ff', '#ffe9b0'], true);
    // 초승달
    glow(ctx, 790, 120, 130, 'rgba(255,236,170,.55)', 0.5);
    circle(ctx, 790, 120, 52, '#fff4cf');
    circle(ctx, 812, 106, 46, '#0a1e48');
    // 유성
    ctx.save(); ctx.strokeStyle = 'rgba(255,255,255,.9)'; ctx.lineWidth = 2.5; ctx.lineCap = 'round';
    var gg = lin(ctx, 560, 70, 660, 150, [[0, 'rgba(255,255,255,.95)'], [1, 'rgba(255,255,255,0)']]);
    ctx.strokeStyle = gg; ctx.beginPath(); ctx.moveTo(660, 150); ctx.lineTo(560, 70); ctx.stroke(); ctx.restore();
    // 바다 수평선과 반사
    ctx.fillStyle = lin(ctx, 0, 470, 0, 720, [[0, '#123c78'], [0.5, '#0a2a5c'], [1, '#03102a']]);
    ctx.fillRect(0, 470, LW, 250);
    var rr2 = rng(102);
    for (var j = 0; j < 60; j++) {
      var yy = 476 + rr2() * 240, ww = 30 + rr2() * 180;
      ctx.globalAlpha = 0.08 + rr2() * 0.22; ctx.fillStyle = '#9fd0ff';
      ctx.fillRect(rr2() * 960 - 40, yy, ww, 1.6 + rr2() * 1.6);
    }
    ctx.globalAlpha = 1;
    // 먼 산
    poly(ctx, [[0, 470], [120, 420], [220, 452], [330, 405], [470, 470]], '#0b2450');
    poly(ctx, [[520, 470], [650, 428], [760, 452], [860, 420], [960, 470]], '#0c2856');
    // 절벽
    poly(ctx, [[0, 560], [60, 500], [150, 470], [260, 468], [320, 500], [350, 560], [380, 720], [0, 720]],
      lin(ctx, 0, 460, 0, 720, [[0, '#123a64'], [1, '#051428']]));
    // 등대 불빛 기둥
    glow(ctx, 246, 300, 260, 'rgba(255,224,120,.55)', 0.55);
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    poly(ctx, [[246, 292], [960, 180], [960, 390]], lin(ctx, 246, 292, 960, 290, [[0, 'rgba(255,235,150,.55)'], [1, 'rgba(255,235,150,0)']]));
    poly(ctx, [[246, 292], [0, 210], [0, 360]], lin(ctx, 246, 292, 0, 280, [[0, 'rgba(255,235,150,.35)'], [1, 'rgba(255,235,150,0)']]));
    ctx.restore();
    // 등대 몸통
    ctx.save();
    poly(ctx, [[216, 470], [278, 470], [258, 320], [236, 320]], '#f4f7ff');
    poly(ctx, [[216, 470], [278, 470], [272, 430], [222, 430]], '#e2485a');
    poly(ctx, [[228, 392], [267, 392], [263, 362], [232, 362]], '#e2485a');
    poly(ctx, [[223, 340], [271, 340], [270, 352], [224, 352]], '#2a3a5c');
    poly(ctx, [[236, 320], [258, 320], [258, 282], [236, 282]], '#1b2a4a');
    ctx.fillStyle = lin(ctx, 236, 282, 258, 282, [[0, '#ffe98a'], [0.5, '#fffbe0'], [1, '#ffd05a']]);
    ctx.fillRect(239, 286, 16, 30);
    poly(ctx, [[228, 282], [247, 250], [266, 282]], '#c22f44');
    circle(ctx, 247, 248, 4, '#ffd76a');
    // 창문
    circle(ctx, 247, 412, 6, '#ffdf7a');
    circle(ctx, 247, 452, 5, '#ffdf7a');
    ctx.restore();
    // 바다 위 등대 빛 반사
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    for (var k = 0; k < 22; k++) {
      ctx.globalAlpha = 0.30 - k * 0.012; ctx.fillStyle = '#ffd86a';
      ctx.fillRect(214 + Math.sin(k * 1.7) * 14 - k, 480 + k * 10, 70 - k * 1.2, 4);
    }
    ctx.restore();
    // 풀숲 실루엣
    poly(ctx, [[0, 720], [0, 640], [70, 620], [140, 650], [230, 610], [330, 640], [400, 720]], '#04101f');
  }

  /* ═════════════ 2. 벚꽃 달빛 ═════════════ */
  function sakuraFlower(ctx, x, y, r, rot, col) {
    ctx.save(); ctx.translate(x, y); ctx.rotate(rot || 0);
    ctx.fillStyle = col || '#ffb7d5';
    for (var i = 0; i < 5; i++) {
      ctx.rotate(Math.PI * 2 / 5);
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.quadraticCurveTo(r * 0.55, -r * 0.85, 0, -r * 1.35);
      ctx.quadraticCurveTo(-r * 0.55, -r * 0.85, 0, 0);
      ctx.fill();
    }
    circle(ctx, 0, 0, r * 0.25, '#ffe9a8');
    ctx.restore();
  }
  function scene2(ctx) {
    ctx.fillStyle = lin(ctx, 0, 0, 0, LH, [[0, '#200c30'], [0.4, '#4c1c54'], [0.62, '#8a3a70'], [0.63, '#3a1a4c'], [1, '#170a2a']]);
    ctx.fillRect(0, 0, LW, LH);
    stars(ctx, 170, 1, 0, 0, LW, 380, ['#ffffff', '#ffd6ec', '#e2d4ff'], true);
    // 큰 달
    glow(ctx, 700, 190, 280, 'rgba(255,190,220,.5)', 0.55);
    circle(ctx, 700, 190, 108, rad(ctx, 700, 190, 8, 108, [[0, '#fffbe9'], [0.7, '#ffe8d6'], [1, '#ffd2c4']]));
    var cr = rng(201);
    for (var i = 0; i < 12; i++) {
      ctx.globalAlpha = 0.10 + cr() * 0.10; ctx.fillStyle = '#d08aa0';
      ctx.beginPath(); ctx.arc(700 + (cr() - 0.5) * 150, 190 + (cr() - 0.5) * 150, 6 + cr() * 20, 0, Math.PI * 2); ctx.fill();
    }
    ctx.globalAlpha = 1;
    // 먼 산
    poly(ctx, [[0, 470], [110, 415], [230, 455], [360, 400], [480, 455], [600, 420], [760, 465], [880, 425], [960, 460], [960, 520], [0, 520]],
      lin(ctx, 0, 400, 0, 520, [[0, '#5a2a68'], [1, '#3c1a52']]));
    // 오층석탑 실루엣
    ctx.save(); ctx.fillStyle = '#2a123c';
    var bx = 240, by = 520;
    ctx.fillRect(bx - 52, by - 16, 104, 16);
    for (var t = 0; t < 5; t++) {
      var tw = 88 - t * 12, ty = by - 16 - t * 46;
      ctx.fillRect(bx - tw * 0.28, ty - 30, tw * 0.56, 30);
      poly(ctx, [[bx - tw / 2, ty - 30], [bx, ty - 42], [bx + tw / 2, ty - 30]], '#2a123c');
    }
    ctx.fillRect(bx - 2, by - 16 - 5 * 46 - 12, 4, 26);
    ctx.restore();
    // 호수
    ctx.fillStyle = lin(ctx, 0, 520, 0, 720, [[0, '#3a1c58'], [0.5, '#26123e'], [1, '#140a24']]);
    ctx.fillRect(0, 520, LW, 200);
    // 달 반사
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    var rr = rng(202);
    for (var k = 0; k < 30; k++) {
      ctx.globalAlpha = 0.3 - k * 0.008; ctx.fillStyle = '#ffd6e4';
      ctx.fillRect(700 - (60 + rr() * 40) + rr() * 30, 530 + k * 6, 120 + rr() * 30 - k * 2, 2.5);
    }
    ctx.restore();
    // 둑과 풀
    poly(ctx, [[0, 600], [120, 570], [280, 590], [420, 600], [420, 720], [0, 720]], '#1a0c2e');
    poly(ctx, [[580, 620], [720, 590], [860, 600], [960, 570], [960, 720], [560, 720]], '#1a0c2e');
    // 붉은 다리
    ctx.save();
    ctx.strokeStyle = '#c8304e'; ctx.lineWidth = 10; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(330, 610); ctx.quadraticCurveTo(500, 540, 670, 610); ctx.stroke();
    ctx.strokeStyle = '#e2486a'; ctx.lineWidth = 4;
    ctx.beginPath(); ctx.moveTo(340, 592); ctx.quadraticCurveTo(500, 524, 660, 592); ctx.stroke();
    for (var p = 0; p <= 10; p++) {
      var u = p / 10, px = 340 + u * 320, py = (1 - u) * (1 - u) * 592 + 2 * (1 - u) * u * 524 + u * u * 592;
      ctx.strokeStyle = '#c8304e'; ctx.lineWidth = 5;
      ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(px, py + 26); ctx.stroke();
    }
    ctx.restore();
    // 벚꽃 나뭇가지 (왼쪽 위)
    function branch(x, y, ang, len, w, depth) {
      if (depth <= 0 || len < 12) return;
      var x2 = x + Math.cos(ang) * len, y2 = y + Math.sin(ang) * len;
      ctx.strokeStyle = '#2b1424'; ctx.lineWidth = w; ctx.lineCap = 'round';
      ctx.beginPath(); ctx.moveTo(x, y); ctx.quadraticCurveTo(x + Math.cos(ang + 0.25) * len * 0.5, y + Math.sin(ang + 0.25) * len * 0.5, x2, y2); ctx.stroke();
      if (depth <= 2 && len > 16) {
        var rr3 = rng((x * 31 + y * 17 + depth * 7) | 0);
        for (var f = 0; f < 4; f++) {
          sakuraFlower(ctx, x2 + (rr3() - 0.5) * 60, y2 + (rr3() - 0.5) * 60, 15 + rr3() * 12, rr3() * 6,
            ['#ffb7d5', '#ffcfe2', '#ff9cc4', '#ffe1ee'][Math.floor(rr3() * 4)]);
        }
      }
      branch(x2, y2, ang - 0.42, len * 0.74, w * 0.66, depth - 1);
      branch(x2, y2, ang + 0.46, len * 0.7, w * 0.66, depth - 1);
      if (depth > 3) branch(x2, y2, ang + 0.05, len * 0.7, w * 0.6, depth - 2);
    }
    branch(-10, 110, 0.42, 210, 22, 6);
    branch(-20, 30, 0.2, 150, 15, 5);
    branch(960, 40, Math.PI - 0.35, 150, 14, 5);
    // 떨어지는 꽃잎
    var rp = rng(207);
    for (var q = 0; q < 70; q++) {
      var fx = rp() * LW, fy = 140 + rp() * 520, fr = 3 + rp() * 5;
      ctx.save(); ctx.translate(fx, fy); ctx.rotate(rp() * 6);
      ctx.globalAlpha = 0.55 + rp() * 0.4; ctx.fillStyle = rp() < 0.5 ? '#ffc2dc' : '#ffe0ee';
      ctx.beginPath(); ctx.ellipse(0, 0, fr, fr * 0.55, 0, 0, Math.PI * 2); ctx.fill(); ctx.restore();
    }
    ctx.globalAlpha = 1;
  }

  /* ═════════════ 3. 네온 도쿄 ═════════════ */
  function scene3(ctx) {
    ctx.fillStyle = lin(ctx, 0, 0, 0, LH, [[0, '#080622'], [0.4, '#1f0f5c'], [0.62, '#5a1a8a'], [0.72, '#ff3fa0'], [0.73, '#1a0c36'], [1, '#0a0620']]);
    ctx.fillRect(0, 0, LW, LH);
    stars(ctx, 80, 1, 0, 0, LW, 300, ['#ffffff', '#ffb8f0', '#9ff0ff']);
    // 네온 태양 링
    glow(ctx, 480, 330, 260, 'rgba(255,80,190,.55)', 0.6);
    circle(ctx, 480, 330, 120, lin(ctx, 0, 210, 0, 450, [[0, '#ffe45a'], [0.5, '#ff6aa8'], [1, '#ff2f92']]));
    circle(ctx, 480, 330, 96, 'rgba(20,8,52,.86)');
    for (var s = 0; s < 5; s++) {
      ctx.fillStyle = 'rgba(255,60,160,.8)';
      ctx.fillRect(480 - 120, 300 + s * 22, 240, 6 + s * 2);
    }
    // 먼 빌딩
    var rr = rng(301);
    function tower(x, w, top, col, winCol) {
      ctx.fillStyle = col; ctx.fillRect(x, top, w, 520 - top);
      for (var yy = top + 10; yy < 510; yy += 18) {
        for (var xx = x + 6; xx < x + w - 6; xx += 14) {
          if (rr() < 0.45) continue;
          ctx.fillStyle = rr() < 0.35 ? winCol : (rr() < 0.5 ? '#ffd86a' : '#63f0ff');
          ctx.globalAlpha = 0.5 + rr() * 0.5;
          ctx.fillRect(xx, yy, 7, 9);
        }
      }
      ctx.globalAlpha = 1;
    }
    for (var i = 0; i < 12; i++) tower(i * 82 + 8, 62 + Math.floor(rr() * 24), 260 + rr() * 130, '#1a1050', '#ff6ad6');
    // 도쿄 타워 풍 격자탑
    ctx.save();
    ctx.strokeStyle = '#ff7ad0'; ctx.lineWidth = 3;
    ctx.shadowColor = '#ff4fc0'; ctx.shadowBlur = 16;
    ctx.beginPath(); ctx.moveTo(140, 520); ctx.lineTo(168, 250); ctx.lineTo(112, 250); ctx.closePath(); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(168, 250); ctx.lineTo(150, 140); ctx.lineTo(130, 250); ctx.stroke();
    ctx.fillStyle = '#ffd0f4'; ctx.fillRect(146, 110, 8, 44);
    for (var yy2 = 280; yy2 < 520; yy2 += 30) {
      var ww = 112 + (yy2 - 250) / 270 * 48;
      ctx.beginPath(); ctx.moveTo(ww / 2 + 140 - ww / 2, yy2); ctx.lineTo(140 + (140 - ww / 2) * -1, yy2); ctx.stroke();
    }
    ctx.restore();
    // 앞쪽 빌딩(진한 색)
    for (var j = 0; j < 8; j++) {
      var bx = j * 128 - 20, bw = 96 + (j % 3) * 18, bt = 360 + (j % 4) * 34;
      ctx.fillStyle = '#0f0a2e'; ctx.fillRect(bx, bt, bw, 520 - bt);
      for (var yy3 = bt + 14; yy3 < 500; yy3 += 22) {
        for (var xx3 = bx + 8; xx3 < bx + bw - 8; xx3 += 18) {
          if (rr() < 0.4) continue;
          ctx.fillStyle = ['#ff5ec8', '#5ef0ff', '#ffe06a'][Math.floor(rr() * 3)];
          ctx.globalAlpha = 0.75; ctx.fillRect(xx3, yy3, 10, 12);
        }
      }
      ctx.globalAlpha = 1;
    }
    // 네온 간판
    function sign(x, y, w, h, col, col2) {
      ctx.save();
      ctx.shadowColor = col; ctx.shadowBlur = 22;
      ctx.strokeStyle = col; ctx.lineWidth = 4;
      ctx.strokeRect(x, y, w, h);
      ctx.fillStyle = 'rgba(10,6,30,.55)'; ctx.fillRect(x, y, w, h);
      ctx.fillStyle = col2 || col;
      for (var k = 0; k < 4; k++) ctx.fillRect(x + 8, y + 10 + k * (h - 20) / 4, w - 16 - (k % 2) * 8, (h - 20) / 9);
      ctx.restore();
    }
    sign(620, 380, 46, 110, '#ff4fd8', '#ffd0f4');
    sign(690, 420, 60, 40, '#4fe8ff', '#c8f8ff');
    sign(60, 420, 40, 84, '#ffe45a', '#fff3b0');
    sign(820, 360, 54, 120, '#7cff7a', '#d8ffd6');
    // 젖은 도로
    ctx.fillStyle = lin(ctx, 0, 520, 0, 720, [[0, '#1c0f3c'], [1, '#06041a']]);
    ctx.fillRect(0, 520, LW, 200);
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    var r2 = rng(303);
    for (var n = 0; n < 46; n++) {
      var rx = r2() * LW, rw = 6 + r2() * 26;
      var col = ['rgba(255,80,210,.28)', 'rgba(80,230,255,.24)', 'rgba(255,220,90,.24)'][Math.floor(r2() * 3)];
      ctx.fillStyle = col; ctx.fillRect(rx, 524 + r2() * 40, rw, 100 + r2() * 90);
    }
    ctx.restore();
    // 도로 중앙선
    ctx.fillStyle = 'rgba(255,255,255,.35)';
    for (var d = 0; d < 8; d++) ctx.fillRect(30 + d * 120, 640 + (d % 2) * 6, 60, 6);
    // 발광 테두리
    ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha = 0.35;
    ctx.fillStyle = lin(ctx, 0, 510, 0, 540, [[0, 'rgba(255,60,170,.9)'], [1, 'rgba(255,60,170,0)']]);
    ctx.fillRect(0, 510, LW, 30); ctx.restore();
  }

  /* ═════════════ 4. 에메랄드 산호초 ═════════════ */
  function scene4(ctx) {
    ctx.fillStyle = lin(ctx, 0, 0, 0, LH, [[0, '#0a6f86'], [0.35, '#0a8a8c'], [0.7, '#0a4f68'], [1, '#052a40']]);
    ctx.fillRect(0, 0, LW, LH);
    // 물빛 기둥
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    for (var i = 0; i < 7; i++) {
      var x = 60 + i * 140 + (i % 2) * 30;
      poly(ctx, [[x, 0], [x + 60, 0], [x + 150 + i * 12, 640], [x - 40 + i * 12, 640]],
        lin(ctx, 0, 0, 0, 640, [[0, 'rgba(190,255,245,.30)'], [1, 'rgba(190,255,245,0)']]));
    }
    ctx.restore();
    // 먼 산호 실루엣
    ctx.fillStyle = 'rgba(8,60,80,.55)';
    for (var m = 0; m < 9; m++) {
      var mx = m * 120 + 20, mh = 90 + ((m * 37) % 70);
      ctx.beginPath(); ctx.moveTo(mx - 50, 520); ctx.quadraticCurveTo(mx, 520 - mh, mx + 50, 520); ctx.fill();
    }
    // 바닥 모래
    ctx.fillStyle = lin(ctx, 0, 500, 0, 720, [[0, '#1a6f72'], [1, '#e0c98a']]);
    ctx.beginPath(); ctx.moveTo(0, 600);
    for (var bx = 0; bx <= LW; bx += 40) ctx.lineTo(bx, 580 + Math.sin(bx * 0.02) * 28 + Math.sin(bx * 0.05) * 10);
    ctx.lineTo(LW, LH); ctx.lineTo(0, LH); ctx.closePath(); ctx.fill();
    // 해초
    function weed(x, h, col) {
      ctx.save(); ctx.strokeStyle = col; ctx.lineWidth = 10; ctx.lineCap = 'round';
      for (var k = 0; k < 3; k++) {
        ctx.beginPath(); ctx.moveTo(x + k * 10 - 10, 640);
        for (var q = 1; q <= 8; q++) ctx.lineTo(x + k * 10 - 10 + Math.sin(q * 0.9 + k * 2) * 22, 640 - (h * q / 8));
        ctx.stroke();
      }
      ctx.restore();
    }
    weed(120, 190, '#19a46a'); weed(190, 130, '#12725a'); weed(820, 200, '#19a46a'); weed(880, 140, '#2ac47a');
    // 산호 가지
    function coral(x, y, size, col, col2) {
      ctx.save();
      ctx.strokeStyle = col; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
      function br(px, py, ang, len, w, d) {
        if (d <= 0) return;
        var ex = px + Math.cos(ang) * len, ey = py + Math.sin(ang) * len;
        ctx.lineWidth = w; ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(ex, ey); ctx.stroke();
        circle(ctx, ex, ey, w * 0.55, col2 || col);
        br(ex, ey, ang - 0.5, len * 0.72, w * 0.72, d - 1);
        br(ex, ey, ang + 0.5, len * 0.72, w * 0.72, d - 1);
        br(ex, ey, ang, len * 0.66, w * 0.7, d - 1);
      }
      br(x, y, -Math.PI / 2, size * 0.5, size * 0.22, 4);
      ctx.restore();
    }
    coral(300, 690, 250, '#ff5e7a', '#ffa0b2');
    coral(560, 700, 270, '#ff9a3c', '#ffd07a');
    coral(700, 690, 190, '#c26bff', '#e8c2ff');
    coral(70, 690, 150, '#ffcf4a', '#fff0a8');
    // 둥근 산호 덩어리
    circle(ctx, 440, 660, 62, '#ff7a5c'); circle(ctx, 405, 640, 28, '#ffb08a'); circle(ctx, 470, 640, 24, '#ff9a7a');
    circle(ctx, 640, 668, 46, '#4fd1ff'); circle(ctx, 665, 640, 20, '#9fe8ff');
    // 물고기 떼
    function fish(x, y, s, col, dir) {
      ctx.save(); ctx.translate(x, y); ctx.scale(dir || 1, 1);
      ctx.fillStyle = col;
      ctx.beginPath(); ctx.ellipse(0, 0, s, s * 0.52, 0, 0, Math.PI * 2); ctx.fill();
      poly(ctx, [[-s * 0.8, 0], [-s * 1.5, -s * 0.5], [-s * 1.5, s * 0.5]], col);
      circle(ctx, s * 0.45, -s * 0.1, s * 0.14, '#0a2a3a');
      ctx.restore();
    }
    var rf = rng(404);
    for (var f = 0; f < 26; f++) {
      var fx = 180 + rf() * 640, fy = 180 + rf() * 380;
      fish(fx, fy, 12 + rf() * 16, ['#ffd24a', '#ff7a4a', '#5fe8ff', '#ff9ad8'][Math.floor(rf() * 4)], rf() < 0.5 ? 1 : -1);
    }
    fish(300, 240, 46, '#ffb03c', 1); fish(720, 320, 54, '#ff5e8a', -1);
    // 거북이
    ctx.save(); ctx.translate(690, 180);
    ctx.fillStyle = '#2a9a6a'; ctx.beginPath(); ctx.ellipse(0, 0, 62, 44, 0, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = '#7ad9a0'; ctx.beginPath(); ctx.ellipse(0, 0, 46, 30, 0, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = '#2a9a6a';
    ctx.beginPath(); ctx.ellipse(70, 0, 20, 14, 0, 0, Math.PI * 2); ctx.fill();
    for (var fl = 0; fl < 4; fl++) {
      ctx.save(); ctx.rotate(0.7 + fl * 1.45); ctx.beginPath(); ctx.ellipse(50, 0, 30, 12, 0, 0, Math.PI * 2); ctx.fill(); ctx.restore();
    }
    ctx.restore();
    // 해파리
    function jelly(x, y, s, col) {
      ctx.save(); ctx.globalAlpha = 0.85; glow(ctx, x, y, s * 2, col, 0.45);
      ctx.fillStyle = col; ctx.beginPath(); ctx.arc(x, y, s, Math.PI, 0); ctx.quadraticCurveTo(x, y + s * 0.35, x, y); ctx.fill();
      ctx.strokeStyle = col; ctx.lineWidth = 2.5; ctx.lineCap = 'round';
      for (var k = -2; k <= 2; k++) { ctx.beginPath(); ctx.moveTo(x + k * s * 0.35, y); ctx.quadraticCurveTo(x + k * s * 0.35 + 10, y + s, x + k * s * 0.35 - 6, y + s * 1.9); ctx.stroke(); }
      ctx.restore();
    }
    jelly(150, 220, 34, 'rgba(255,150,235,.85)'); jelly(860, 250, 28, 'rgba(140,220,255,.85)'); jelly(500, 120, 22, 'rgba(255,220,140,.8)');
    // 물방울
    var rb = rng(405);
    for (var b = 0; b < 46; b++) {
      var qx = rb() * LW, qy = rb() * LH, qr = 2 + rb() * 7;
      ctx.globalAlpha = 0.3 + rb() * 0.4; ctx.strokeStyle = '#d8fbff'; ctx.lineWidth = 1.6;
      ctx.beginPath(); ctx.arc(qx, qy, qr, 0, Math.PI * 2); ctx.stroke();
      ctx.fillStyle = '#ffffff'; ctx.globalAlpha = 0.35; ctx.beginPath(); ctx.arc(qx - qr * 0.3, qy - qr * 0.3, qr * 0.28, 0, Math.PI * 2); ctx.fill();
    }
    ctx.globalAlpha = 1;
    // 불가사리
    ctx.save(); ctx.translate(500, 640);
    ctx.fillStyle = '#ff7a4a';
    ctx.beginPath();
    for (var s5 = 0; s5 < 10; s5++) { var a5 = -Math.PI / 2 + s5 * Math.PI / 5, r5 = s5 % 2 ? 16 : 40; ctx.lineTo(Math.cos(a5) * r5, Math.sin(a5) * r5); }
    ctx.closePath(); ctx.fill(); ctx.restore();
  }

  /* ═════════════ 5. 황금 사막 피라미드 ═════════════ */
  function scene5(ctx) {
    ctx.fillStyle = lin(ctx, 0, 0, 0, 480, [[0, '#ff8a3c'], [0.35, '#ffb04a'], [0.75, '#ffd88a'], [1, '#fff0c0']]);
    ctx.fillRect(0, 0, LW, LH);
    // 해
    glow(ctx, 690, 300, 320, 'rgba(255,230,150,.65)', 0.6);
    circle(ctx, 690, 300, 92, rad(ctx, 690, 300, 10, 92, [[0, '#fffdf0'], [0.6, '#ffe9a8'], [1, '#ffc860']]));
    // 먼 피라미드
    poly(ctx, [[80, 470], [230, 300], [380, 470]], lin(ctx, 80, 300, 380, 470, [[0, '#f0b65a'], [1, '#c9802e']]));
    poly(ctx, [[230, 300], [380, 470], [300, 470]], '#a3621f');
    // 주 피라미드
    poly(ctx, [[360, 480], [560, 210], [760, 480]], lin(ctx, 360, 210, 760, 480, [[0, '#ffd67a'], [0.6, '#f0a83c'], [1, '#c97c22']]));
    poly(ctx, [[560, 210], [760, 480], [640, 480]], lin(ctx, 560, 210, 760, 480, [[0, '#b9701c'], [1, '#8a4e12']]));
    // 돌결
    ctx.save(); ctx.strokeStyle = 'rgba(120,70,20,.35)'; ctx.lineWidth = 2;
    for (var s = 1; s < 12; s++) {
      var yy = 210 + s * 22;
      var half = (yy - 210) / 270 * 200;
      ctx.beginPath(); ctx.moveTo(560 - half, yy); ctx.lineTo(560 + half, yy); ctx.stroke();
    }
    ctx.restore();
    // 인접 피라미드
    poly(ctx, [[700, 480], [820, 330], [940, 480]], lin(ctx, 700, 330, 940, 480, [[0, '#f2b24e'], [1, '#b96e22']]));
    poly(ctx, [[820, 330], [940, 480], [860, 480]], '#93531a');
    // 모래언덕
    ctx.fillStyle = lin(ctx, 0, 440, 0, 620, [[0, '#f4bc58'], [1, '#d89232']]);
    ctx.beginPath(); ctx.moveTo(0, 520);
    ctx.bezierCurveTo(180, 440, 330, 530, 520, 500);
    ctx.bezierCurveTo(700, 470, 820, 540, 960, 490);
    ctx.lineTo(960, 720); ctx.lineTo(0, 720); ctx.closePath(); ctx.fill();
    ctx.fillStyle = lin(ctx, 0, 520, 0, 720, [[0, '#d68f30'], [1, '#9c5f18']]);
    ctx.beginPath(); ctx.moveTo(0, 600);
    ctx.bezierCurveTo(220, 540, 420, 640, 640, 580);
    ctx.bezierCurveTo(780, 545, 880, 600, 960, 580);
    ctx.lineTo(960, 720); ctx.lineTo(0, 720); ctx.closePath(); ctx.fill();
    // 모래 능선 하이라이트
    ctx.save(); ctx.strokeStyle = 'rgba(255,240,190,.5)'; ctx.lineWidth = 3;
    ctx.beginPath(); ctx.moveTo(0, 522); ctx.bezierCurveTo(180, 442, 330, 532, 520, 502); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(0, 602); ctx.bezierCurveTo(220, 542, 420, 642, 640, 582); ctx.stroke();
    ctx.restore();
    // 오아시스
    ctx.fillStyle = lin(ctx, 540, 610, 540, 690, [[0, '#4fc8e8'], [1, '#1a6a9a']]);
    ctx.beginPath(); ctx.ellipse(610, 650, 150, 36, 0, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = 'rgba(255,240,180,.35)'; ctx.beginPath(); ctx.ellipse(590, 644, 80, 12, 0, 0, Math.PI * 2); ctx.fill();
    // 야자수
    function palm(x, y, s, lean) {
      ctx.save(); ctx.translate(x, y);
      ctx.strokeStyle = '#5a3214'; ctx.lineWidth = 12 * s; ctx.lineCap = 'round';
      ctx.beginPath(); ctx.moveTo(0, 0); ctx.quadraticCurveTo(lean * 40 * s, -90 * s, lean * 70 * s, -170 * s); ctx.stroke();
      ctx.strokeStyle = '#1f7a4a'; ctx.lineWidth = 11 * s;
      for (var k = -3; k <= 3; k++) {
        ctx.beginPath(); ctx.moveTo(lean * 70 * s, -170 * s);
        ctx.quadraticCurveTo(lean * 70 * s + k * 40 * s, -230 * s, lean * 70 * s + k * 70 * s, -160 * s - Math.abs(k) * 8 * s);
        ctx.stroke();
      }
      circle(ctx, lean * 70 * s, -160 * s, 12 * s, '#7a4a1a');
      ctx.restore();
    }
    palm(470, 640, 1.0, -0.3); palm(760, 648, 0.9, 0.35); palm(830, 660, 0.7, 0.1);
    // 낙타 실루엣 (작게)
    ctx.save(); ctx.fillStyle = '#5a3414'; ctx.translate(230, 596); ctx.scale(0.75, 0.75);
    ctx.beginPath(); ctx.ellipse(0, 0, 34, 16, 0, 0, Math.PI * 2); ctx.fill();
    ctx.beginPath(); ctx.ellipse(-6, -14, 13, 10, 0, 0, Math.PI * 2); ctx.ellipse(10, -14, 12, 9, 0, 0, Math.PI * 2); ctx.fill();
    ctx.fillRect(24, -22, 7, 34); ctx.beginPath(); ctx.ellipse(29, -24, 10, 6, 0.3, 0, Math.PI * 2); ctx.fill();
    ctx.fillRect(-22, 8, 5, 26); ctx.fillRect(16, 8, 5, 26);
    ctx.restore();
    // 새
    ctx.strokeStyle = 'rgba(90,50,20,.7)'; ctx.lineWidth = 2.5;
    [[140, 160], [200, 130], [260, 170], [820, 190]].forEach(function (b) {
      ctx.beginPath(); ctx.moveTo(b[0] - 12, b[1]); ctx.quadraticCurveTo(b[0] - 5, b[1] - 8, b[0], b[1]); ctx.quadraticCurveTo(b[0] + 5, b[1] - 8, b[0] + 12, b[1]); ctx.stroke();
    });
  }

  /* ═════════════ 6. 단풍 호수 ═════════════ */
  function mapleLeaf(ctx, x, y, r, rot, col) {
    ctx.save(); ctx.translate(x, y); ctx.rotate(rot); ctx.fillStyle = col;
    ctx.beginPath(); ctx.moveTo(0, r);
    ctx.lineTo(r * 0.35, r * 0.25); ctx.lineTo(r * 0.95, r * 0.4); ctx.lineTo(r * 0.6, -r * 0.15);
    ctx.lineTo(r * 1.0, -r * 0.5); ctx.lineTo(r * 0.3, -r * 0.5); ctx.lineTo(0, -r * 1.05);
    ctx.lineTo(-r * 0.3, -r * 0.5); ctx.lineTo(-r * 1.0, -r * 0.5); ctx.lineTo(-r * 0.6, -r * 0.15);
    ctx.lineTo(-r * 0.95, r * 0.4); ctx.lineTo(-r * 0.35, r * 0.25); ctx.closePath(); ctx.fill();
    ctx.strokeStyle = 'rgba(90,30,10,.5)'; ctx.lineWidth = Math.max(1, r * 0.08);
    ctx.beginPath(); ctx.moveTo(0, r); ctx.lineTo(0, -r * 0.6); ctx.stroke();
    ctx.restore();
  }
  function scene6(ctx) {
    ctx.fillStyle = lin(ctx, 0, 0, 0, 420, [[0, '#ffd08a'], [0.4, '#ffb060'], [0.8, '#ff8a4a'], [1, '#ffe0b0']]);
    ctx.fillRect(0, 0, LW, LH);
    glow(ctx, 690, 230, 260, 'rgba(255,230,160,.6)', 0.55);
    circle(ctx, 690, 230, 62, rad(ctx, 690, 230, 5, 62, [[0, '#fffbe6'], [1, '#ffd27a']]));
    // 먼 산
    poly(ctx, [[0, 340], [120, 250], [250, 320], [400, 230], [560, 330], [700, 260], [840, 325], [960, 270], [960, 420], [0, 420]],
      lin(ctx, 0, 230, 0, 420, [[0, '#9a5a86'], [1, '#6a3e6e']]));
    poly(ctx, [[0, 380], [160, 310], [320, 370], [480, 320], [660, 380], [820, 330], [960, 380], [960, 440], [0, 440]],
      lin(ctx, 0, 310, 0, 440, [[0, '#7a3e64'], [1, '#54284a']]));
    ctx.fillStyle = 'rgba(255,220,170,.5)'; ctx.fillRect(0, 420, LW, 26);
    // 호수
    ctx.fillStyle = lin(ctx, 0, 430, 0, 720, [[0, '#ffb46a'], [0.25, '#e8743c'], [0.6, '#a83a2c'], [1, '#3c1420']]);
    ctx.fillRect(0, 430, LW, 290);
    // 단풍 반사
    var rr = rng(601);
    for (var i = 0; i < 90; i++) {
      var ry = 440 + rr() * 250, rx = rr() * LW, rw = 20 + rr() * 90;
      ctx.globalAlpha = 0.12 + rr() * 0.2;
      ctx.fillStyle = ['#ffd24a', '#ff7a3c', '#e83a3a', '#ffb060'][Math.floor(rr() * 4)];
      ctx.fillRect(rx, ry, rw, 3 + rr() * 5);
    }
    ctx.globalAlpha = 1;
    // 수평선 하이라이트
    ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.fillStyle = 'rgba(255,240,190,.35)'; ctx.fillRect(0, 430, LW, 6); ctx.restore();
    // 단풍나무 숲
    function tree(x, y, s, cols, seed) {
      var rt = rng(seed);
      ctx.save();
      ctx.fillStyle = '#3a1c14';
      ctx.beginPath(); ctx.moveTo(x - 12 * s, y); ctx.lineTo(x - 5 * s, y - 120 * s); ctx.lineTo(x + 5 * s, y - 120 * s); ctx.lineTo(x + 12 * s, y); ctx.closePath(); ctx.fill();
      ctx.strokeStyle = '#3a1c14'; ctx.lineWidth = 6 * s; ctx.lineCap = 'round';
      ctx.beginPath(); ctx.moveTo(x, y - 100 * s); ctx.lineTo(x - 46 * s, y - 165 * s); ctx.moveTo(x, y - 110 * s); ctx.lineTo(x + 44 * s, y - 175 * s); ctx.stroke();
      for (var k = 0; k < 46; k++) {
        var a = rt() * Math.PI * 2, d = Math.sqrt(rt()) * 95 * s;
        ctx.globalAlpha = 0.78 + rt() * 0.22;
        ctx.fillStyle = cols[Math.floor(rt() * cols.length)];
        ctx.beginPath(); ctx.arc(x + Math.cos(a) * d * 1.15, y - 180 * s + Math.sin(a) * d * 0.85, (16 + rt() * 26) * s, 0, Math.PI * 2); ctx.fill();
      }
      ctx.restore();
    }
    var C = ['#ff5a2a', '#ff8a3c', '#ffd24a', '#e83a3a', '#ffb04a'];
    tree(70, 470, 1.25, C, 611); tree(190, 450, 1.0, C, 612); tree(300, 470, 0.85, C, 613);
    tree(880, 470, 1.2, C, 614); tree(770, 450, 0.95, C, 615); tree(660, 480, 0.8, C, 616);
    // 붉은 다리
    ctx.save();
    ctx.strokeStyle = '#b8242e'; ctx.lineWidth = 16; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(240, 520); ctx.quadraticCurveTo(480, 470, 720, 520); ctx.stroke();
    ctx.strokeStyle = '#e2404a'; ctx.lineWidth = 6;
    ctx.beginPath(); ctx.moveTo(252, 496); ctx.quadraticCurveTo(480, 446, 708, 496); ctx.stroke();
    for (var p = 0; p <= 12; p++) {
      var u = p / 12, px = 252 + u * 456, py = (1 - u) * (1 - u) * 496 + 2 * (1 - u) * u * 446 + u * u * 496;
      ctx.strokeStyle = '#b8242e'; ctx.lineWidth = 7; ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(px, py + 30); ctx.stroke();
    }
    ctx.restore();
    // 배
    ctx.save(); ctx.translate(560, 610);
    ctx.fillStyle = '#4a2414'; ctx.beginPath(); ctx.moveTo(-60, 0); ctx.quadraticCurveTo(0, 34, 60, 0); ctx.closePath(); ctx.fill();
    ctx.fillStyle = '#ffe6b8'; ctx.beginPath(); ctx.moveTo(-20, 0); ctx.lineTo(0, -34); ctx.lineTo(22, 0); ctx.closePath(); ctx.fill();
    ctx.restore();
    // 떨어지는 단풍잎
    var rm = rng(603);
    for (var q = 0; q < 34; q++) {
      mapleLeaf(ctx, 40 + rm() * 880, 60 + rm() * 560, 9 + rm() * 11, rm() * 6.3, ['#ff5a2a', '#ffb03c', '#e83a3a', '#ffd24a'][Math.floor(rm() * 4)]);
    }
    // 수면 위 잎
    for (var w = 0; w < 12; w++) mapleLeaf(ctx, 60 + rm() * 840, 470 + rm() * 220, 8 + rm() * 7, rm() * 6.3, ['#ff7a3c', '#ffd24a', '#e83a3a'][Math.floor(rm() * 3)]);
  }

  /* ═════════════ 7. 오로라 설산 ═════════════ */
  function scene7(ctx) {
    ctx.fillStyle = lin(ctx, 0, 0, 0, LH, [[0, '#020c14'], [0.45, '#082430'], [0.68, '#0e3a48'], [0.69, '#0a2230'], [1, '#06141e']]);
    ctx.fillRect(0, 0, LW, LH);
    stars(ctx, 300, 1, 0, 0, LW, 420, ['#ffffff', '#bff4ff', '#ffe6b0'], true);
    // 오로라 커튼
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    function curtain(seed, yBase, amp, freq, phase, cols, alpha) {
      var rc = rng(seed);
      for (var x = -20; x < LW + 20; x += 5) {
        var y = yBase + Math.sin(x * freq + phase) * amp + Math.sin(x * freq * 2.3 + phase * 1.7) * amp * 0.4;
        var h = 150 + Math.sin(x * 0.012 + phase) * 60 + rc() * 26;
        var gg = ctx.createLinearGradient(0, y - h, 0, y + 20);
        gg.addColorStop(0, 'rgba(0,0,0,0)');
        gg.addColorStop(0.45, cols[0]); gg.addColorStop(0.8, cols[1]); gg.addColorStop(1, cols[2]);
        ctx.globalAlpha = alpha * (0.55 + 0.45 * Math.sin(x * 0.03 + phase));
        ctx.fillStyle = gg; ctx.fillRect(x, y - h, 7, h + 24);
      }
    }
    curtain(701, 260, 70, 0.006, 0.4, ['rgba(90,255,170,.30)', 'rgba(90,255,200,.55)', 'rgba(140,120,255,.25)'], 0.9);
    curtain(702, 190, 55, 0.008, 2.1, ['rgba(120,255,190,.24)', 'rgba(160,255,150,.45)', 'rgba(80,200,255,.22)'], 0.75);
    curtain(703, 300, 90, 0.005, 4.4, ['rgba(180,120,255,.20)', 'rgba(120,200,255,.42)', 'rgba(90,255,190,.20)'], 0.65);
    ctx.restore();
    // 별빛 아래 먼 설산
    poly(ctx, [[0, 470], [130, 360], [250, 430], [370, 320], [520, 440], [640, 350], [780, 430], [900, 340], [960, 420], [960, 560], [0, 560]],
      lin(ctx, 0, 320, 0, 560, [[0, '#4a7aa8'], [1, '#1a3654']]));
    // 주 설산 (눈빛)
    function peak(x, y, w, h) {
      poly(ctx, [[x, y - h], [x + w * 0.5, y], [x, y - h * 0.18], [x - w * 0.5, y]], '#dff0ff');
      poly(ctx, [[x, y - h], [x + w * 0.5, y], [x, y - h * 0.18]], '#9fc4e8');
      poly(ctx, [[x, y - h], [x - w * 0.5, y], [x - w * 0.18, y - h * 0.32]], '#ffffff');
    }
    peak(230, 560, 420, 300); peak(700, 560, 460, 320); peak(470, 560, 300, 190); peak(880, 560, 260, 160);
    // 눈 터
    poly(ctx, [[0, 560], [0, 500], [180, 520], [420, 540], [660, 510], [960, 540], [960, 720], [0, 720]],
      lin(ctx, 0, 500, 0, 720, [[0, '#cfe6ff'], [0.4, '#8fb8e0'], [1, '#2a4a6a']]));
    // 얼음 호수
    ctx.fillStyle = lin(ctx, 0, 600, 0, 720, [[0, 'rgba(140,220,255,.55)'], [1, 'rgba(20,50,80,.9)']]);
    ctx.beginPath(); ctx.moveTo(260, 640); ctx.quadraticCurveTo(520, 590, 780, 630); ctx.quadraticCurveTo(820, 680, 760, 720); ctx.lineTo(280, 720); ctx.quadraticCurveTo(220, 680, 260, 640); ctx.fill();
    ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.strokeStyle = 'rgba(120,255,200,.35)'; ctx.lineWidth = 3;
    ctx.beginPath(); ctx.moveTo(320, 655); ctx.quadraticCurveTo(520, 615, 720, 650); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(340, 690); ctx.quadraticCurveTo(520, 655, 700, 686); ctx.stroke(); ctx.restore();
    // 오두막
    ctx.save(); ctx.translate(120, 590);
    ctx.fillStyle = '#3a2418'; ctx.fillRect(-56, -70, 112, 70);
    poly(ctx, [[-66, -70], [0, -126], [66, -70]], '#5a3222');
    poly(ctx, [[-66, -70], [0, -126], [66, -70]], '#e8f4ff');
    ctx.fillStyle = '#ffd46a'; ctx.fillRect(-34, -48, 24, 26); ctx.fillRect(10, -48, 24, 26);
    ctx.fillStyle = '#5a3a22'; ctx.fillRect(-10, -30, 20, 30);
    glow(ctx, -22, -35, 60, 'rgba(255,200,90,.55)', 0.6); glow(ctx, 22, -35, 60, 'rgba(255,200,90,.55)', 0.6);
    ctx.fillStyle = '#6a4428'; ctx.fillRect(20, -150, 18, 44);
    ctx.restore();
    // 눈 덮인 소나무
    function pine(x, y, s) {
      ctx.save(); ctx.translate(x, y); ctx.scale(s, s);
      ctx.fillStyle = '#2a1c14'; ctx.fillRect(-6, -24, 12, 24);
      for (var k = 0; k < 4; k++) {
        var w = 70 - k * 12, top = -30 - k * 40;
        poly(ctx, [[0, top - 50], [w * 0.55, top], [-w * 0.55, top]], '#154a44');
        poly(ctx, [[0, top - 50], [w * 0.55, top], [0, top - 14], [-w * 0.2, top - 20]], '#e6f4ff');
      }
      ctx.restore();
    }
    pine(60, 640, 1.1); pine(250, 630, 0.8); pine(830, 640, 1.2); pine(920, 660, 0.9); pine(700, 620, 0.65);
  }

  /* ═════════════ 8. 우주 성운 ═════════════ */
  function scene8(ctx) {
    ctx.fillStyle = lin(ctx, 0, 0, LW, LH, [[0, '#05021a'], [0.5, '#12063a'], [1, '#2a0a4a']]);
    ctx.fillRect(0, 0, LW, LH);
    // 성운 구름
    var rn = rng(801);
    var cols = ['rgba(255,80,210,', 'rgba(130,80,255,', 'rgba(50,190,255,', 'rgba(255,140,80,', 'rgba(90,255,220,'];
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    for (var i = 0; i < 26; i++) {
      var cx = 80 + rn() * 800, cy = 120 + rn() * 440, r = 120 + rn() * 220;
      var c = cols[Math.floor(rn() * cols.length)];
      ctx.globalAlpha = 0.5;
      ctx.fillStyle = rad(ctx, cx, cy, 0, r, [[0, c + '0.42)'], [0.5, c + '0.16)'], [1, c + '0)']]);
      ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2); ctx.fill();
    }
    ctx.restore();
    // 짙은 먼지 띠
    ctx.save(); ctx.translate(480, 360); ctx.rotate(-0.4);
    ctx.fillStyle = rad(ctx, 0, 0, 0, 420, [[0, 'rgba(4,2,16,.75)'], [1, 'rgba(4,2,16,0)']]);
    ctx.scale(1, 0.22); ctx.beginPath(); ctx.arc(0, 0, 420, 0, Math.PI * 2); ctx.fill(); ctx.restore();
    stars(ctx, 420, 1, 0, 0, LW, LH, ['#ffffff', '#ffd9f0', '#bfe4ff', '#fff0b0'], true);
    // 고리 행성
    ctx.save(); ctx.translate(250, 500); ctx.rotate(-0.35);
    ctx.strokeStyle = 'rgba(255,210,150,.75)'; ctx.lineWidth = 16;
    ctx.beginPath(); ctx.ellipse(0, 0, 190, 52, 0, 0, Math.PI * 2); ctx.stroke();
    ctx.strokeStyle = 'rgba(255,240,200,.45)'; ctx.lineWidth = 6;
    ctx.beginPath(); ctx.ellipse(0, 0, 222, 64, 0, 0, Math.PI * 2); ctx.stroke();
    circle(ctx, 0, 0, 104, rad(ctx, -30, -36, 8, 140, [[0, '#ffe2b0'], [0.4, '#ff8a6a'], [0.8, '#a03a8a'], [1, '#3a1058']]));
    ctx.fillStyle = 'rgba(255,230,190,.25)';
    ctx.beginPath(); ctx.ellipse(-20, -30, 70, 16, -0.3, 0, Math.PI * 2); ctx.fill();
    ctx.beginPath(); ctx.ellipse(30, 22, 56, 12, -0.3, 0, Math.PI * 2); ctx.fill();
    ctx.restore();
    // 고리 앞쪽 가림
    ctx.save(); ctx.translate(250, 500); ctx.rotate(-0.35);
    ctx.strokeStyle = 'rgba(255,210,150,.85)'; ctx.lineWidth = 16;
    ctx.beginPath(); ctx.ellipse(0, 0, 190, 52, 0, 0.15, Math.PI - 0.15); ctx.stroke();
    ctx.restore();
    // 작은 푸른 행성
    circle(ctx, 790, 150, 46, rad(ctx, 776, 136, 4, 60, [[0, '#d6f6ff'], [0.5, '#4aa8ff'], [1, '#1a3a9a']]));
    glow(ctx, 790, 150, 110, 'rgba(110,190,255,.45)', 0.5);
    circle(ctx, 840, 250, 13, '#cfd8ff');
    // 혜성
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    var tg = lin(ctx, 620, 300, 470, 200, [[0, 'rgba(255,255,255,.95)'], [1, 'rgba(255,200,255,0)']]);
    ctx.strokeStyle = tg; ctx.lineWidth = 6; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(620, 300); ctx.lineTo(470, 200); ctx.stroke();
    glow(ctx, 620, 300, 26, 'rgba(255,255,255,.95)', 0.95);
    ctx.restore();
    // 별가루 십자
    var rs = rng(803);
    for (var k = 0; k < 12; k++) {
      var sx = rs() * LW, sy = rs() * LH, sz = 6 + rs() * 10;
      ctx.save(); ctx.translate(sx, sy); ctx.globalAlpha = 0.9; ctx.strokeStyle = '#ffffff'; ctx.lineWidth = 1.6;
      ctx.beginPath(); ctx.moveTo(-sz, 0); ctx.lineTo(sz, 0); ctx.moveTo(0, -sz); ctx.lineTo(0, sz); ctx.stroke();
      glow(ctx, 0, 0, sz * 2.2, 'rgba(255,220,255,.8)', 0.7); ctx.restore();
    }
  }

  /* ═════════════ 9. 크리스탈 동굴 ═════════════ */
  function scene9(ctx) {
    ctx.fillStyle = lin(ctx, 0, 0, 0, LH, [[0, '#05071a'], [0.4, '#0c1236'], [0.75, '#141a4a'], [1, '#05071a']]);
    ctx.fillRect(0, 0, LW, LH);
    // 동굴 위 천장
    poly(ctx, [[0, 0], [960, 0], [960, 90], [880, 150], [800, 80], [700, 170], [600, 90], [500, 190], [400, 100], [300, 160], [200, 80], [110, 150], [0, 90]], '#0a1030');
    for (var i = 0; i < 12; i++) {
      var sx = 40 + i * 82, sl = 60 + ((i * 53) % 90);
      poly(ctx, [[sx - 16, 100], [sx, 100 + sl], [sx + 16, 100]], '#111a44');
    }
    // 빛줄기
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    poly(ctx, [[640, 0], [780, 0], [620, 640], [380, 640]], lin(ctx, 0, 0, 0, 640, [[0, 'rgba(170,220,255,.35)'], [1, 'rgba(170,220,255,0)']]));
    poly(ctx, [[820, 0], [900, 0], [880, 620], [700, 620]], lin(ctx, 0, 0, 0, 640, [[0, 'rgba(190,170,255,.28)'], [1, 'rgba(190,170,255,0)']]));
    ctx.restore();
    // 크리스탈
    function crystal(x, y, h, w, colA, colB, glowCol, lean) {
      ctx.save(); ctx.translate(x, y); ctx.rotate(lean || 0);
      glow(ctx, 0, -h * 0.45, h * 0.9, glowCol, 0.45);
      poly(ctx, [[0, -h], [w, -h * 0.72], [w * 0.75, 0], [-w * 0.75, 0], [-w, -h * 0.72]], lin(ctx, -w, -h, w, 0, [[0, colA], [1, colB]]));
      poly(ctx, [[0, -h], [w, -h * 0.72], [w * 0.75, 0], [0, -h * 0.18]], lin(ctx, 0, -h, w, 0, [[0, 'rgba(255,255,255,.85)'], [1, 'rgba(255,255,255,.12)']]));
      poly(ctx, [[0, -h], [-w, -h * 0.72], [-w * 0.75, 0], [0, -h * 0.18]], 'rgba(20,26,80,.35)');
      ctx.strokeStyle = 'rgba(255,255,255,.8)'; ctx.lineWidth = 2; ctx.stroke();
      ctx.restore();
    }
    crystal(200, 640, 260, 54, '#7fe6ff', '#2a6ad8', 'rgba(110,230,255,.8)', -0.16);
    crystal(120, 640, 160, 40, '#c48cff', '#5a3ac0', 'rgba(190,140,255,.8)', -0.32);
    crystal(280, 650, 170, 38, '#8ff0ff', '#2a7ad8', 'rgba(110,230,255,.8)', 0.2);
    crystal(760, 650, 300, 60, '#b48cff', '#4a2ab8', 'rgba(180,140,255,.8)', 0.12);
    crystal(860, 650, 180, 42, '#7fe6ff', '#2a6ad8', 'rgba(110,230,255,.8)', 0.3);
    crystal(680, 660, 140, 34, '#ff9ad8', '#a83a98', 'rgba(255,150,220,.8)', -0.12);
    crystal(480, 660, 120, 30, '#9fe8ff', '#3a7ad0', 'rgba(110,230,255,.8)', 0.04);
    // 바닥 웅덩이
    ctx.fillStyle = lin(ctx, 0, 640, 0, 720, [[0, 'rgba(90,190,255,.45)'], [1, 'rgba(10,20,60,.9)']]);
    ctx.beginPath(); ctx.ellipse(480, 690, 300, 34, 0, 0, Math.PI * 2); ctx.fill();
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    for (var k = 0; k < 14; k++) {
      ctx.globalAlpha = 0.22; ctx.fillStyle = k % 2 ? '#9fe8ff' : '#c8a8ff';
      ctx.fillRect(250 + (k * 37) % 420, 676 + (k % 4) * 9, 40 + (k * 13) % 60, 3);
    }
    ctx.restore();
    // 반짝이
    var rk = rng(901);
    for (var q = 0; q < 40; q++) {
      var kx = rk() * LW, ky = 60 + rk() * 560, ks = 3 + rk() * 6;
      ctx.save(); ctx.translate(kx, ky); ctx.globalAlpha = 0.6 + rk() * 0.4; ctx.strokeStyle = '#e8f6ff'; ctx.lineWidth = 1.6;
      ctx.beginPath(); ctx.moveTo(-ks, 0); ctx.lineTo(ks, 0); ctx.moveTo(0, -ks); ctx.lineTo(0, ks); ctx.stroke(); ctx.restore();
    }
    // 바위
    poly(ctx, [[0, 720], [0, 610], [90, 590], [180, 630], [240, 720]], '#090e28');
    poly(ctx, [[720, 720], [800, 620], [900, 600], [960, 620], [960, 720]], '#090e28');
  }

  /* ═════════════ 10. 천공의 성 ═════════════ */
  function scene10(ctx) {
    ctx.fillStyle = lin(ctx, 0, 0, 0, LH, [[0, '#2f8fe8'], [0.45, '#7fc8ff'], [0.8, '#c8ecff'], [1, '#eaf8ff']]);
    ctx.fillRect(0, 0, LW, LH);
    glow(ctx, 140, 120, 320, 'rgba(255,250,220,.8)', 0.7);
    circle(ctx, 140, 120, 56, rad(ctx, 140, 120, 4, 56, [[0, '#ffffff'], [1, '#fff2b0']]));
    // 무지개
    ctx.save(); ctx.lineWidth = 12; ctx.globalAlpha = 0.55;
    var rb = ['#ff5e6a', '#ffa24a', '#ffe25a', '#6fe08a', '#5fc2ff', '#8f8cff', '#c77bff'];
    for (var i = 0; i < 7; i++) {
      ctx.strokeStyle = rb[i];
      ctx.beginPath(); ctx.arc(820, 700, 420 - i * 12, Math.PI * 1.02, Math.PI * 1.72); ctx.stroke();
    }
    ctx.restore();
    // 먼 구름
    clouds(ctx, 520, '#ffffff', 0.75, 1001, 1.25);
    clouds(ctx, 640, '#e8f4ff', 0.9, 1002, 1.5);
    // 멀리 떠 있는 작은 섬
    function isle(x, y, w) {
      poly(ctx, [[x - w, y], [x + w, y], [x + w * 0.4, y + w * 0.5], [x, y + w * 0.95], [x - w * 0.5, y + w * 0.45]], '#8a6a4a');
      ctx.fillStyle = '#63c86a'; ctx.beginPath(); ctx.ellipse(x, y, w, w * 0.16, 0, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = '#4aa858'; ctx.beginPath(); ctx.ellipse(x - w * 0.2, y + 2, w * 0.6, w * 0.1, 0, 0, Math.PI * 2); ctx.fill();
    }
    isle(130, 420, 60); isle(850, 360, 46);
    // 주 천공섬
    var ix = 480, iy = 470;
    glow(ctx, ix, iy + 40, 340, 'rgba(255,250,200,.45)', 0.5);
    poly(ctx, [[ix - 250, iy], [ix + 250, iy], [ix + 150, iy + 90], [ix + 60, iy + 180], [ix + 10, iy + 250], [ix - 50, iy + 170], [ix - 140, iy + 110], [ix - 200, iy + 60]],
      lin(ctx, 0, iy, 0, iy + 250, [[0, '#b58a5e'], [0.5, '#8a6242'], [1, '#5a3e2c']]));
    // 절벽 결
    ctx.strokeStyle = 'rgba(60,40,25,.4)'; ctx.lineWidth = 3;
    for (var k = 0; k < 8; k++) { ctx.beginPath(); ctx.moveTo(ix - 220 + k * 56, iy + 6); ctx.lineTo(ix - 150 + k * 40, iy + 110 + (k % 3) * 30); ctx.stroke(); }
    // 폭포
    ctx.save();
    ctx.fillStyle = lin(ctx, 0, iy, 0, iy + 260, [[0, 'rgba(230,250,255,.95)'], [1, 'rgba(160,220,255,0)']]);
    ctx.beginPath(); ctx.moveTo(ix - 150, iy + 6); ctx.lineTo(ix - 110, iy + 6); ctx.lineTo(ix - 116, iy + 250); ctx.lineTo(ix - 146, iy + 250); ctx.closePath(); ctx.fill();
    ctx.restore();
    // 잔디
    ctx.fillStyle = '#5fd06a'; ctx.beginPath(); ctx.ellipse(ix, iy + 2, 250, 34, 0, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = '#7ee088'; ctx.beginPath(); ctx.ellipse(ix - 60, iy - 2, 150, 18, 0, 0, Math.PI * 2); ctx.fill();
    // 성
    ctx.save();
    function tower(x, base, w, h, roofCol) {
      ctx.fillStyle = '#f4ecd8'; ctx.fillRect(x - w / 2, base - h, w, h);
      ctx.fillStyle = 'rgba(160,140,110,.35)'; ctx.fillRect(x + w * 0.2, base - h, w * 0.3, h);
      poly(ctx, [[x - w * 0.62, base - h], [x, base - h - w * 1.5], [x + w * 0.62, base - h]], roofCol);
      ctx.fillStyle = '#5a3a9a'; ctx.fillRect(x - 1.5, base - h - w * 1.5 - 26, 3, 26);
      poly(ctx, [[x + 1.5, base - h - w * 1.5 - 26], [x + 22, base - h - w * 1.5 - 18], [x + 1.5, base - h - w * 1.5 - 10]], '#ff5e6a');
      ctx.fillStyle = '#ffd86a';
      for (var q = 0; q < Math.floor(h / 50); q++) { ctx.beginPath(); ctx.arc(x, base - h + 30 + q * 44, 7, 0, Math.PI * 2); ctx.fill(); }
    }
    tower(ix - 110, iy, 50, 150, '#5a4ab8');
    tower(ix + 110, iy, 50, 170, '#5a4ab8');
    tower(ix, iy, 70, 230, '#6a58c8');
    tower(ix - 50, iy, 34, 110, '#4a3aa8');
    tower(ix + 50, iy, 34, 120, '#4a3aa8');
    // 성벽
    ctx.fillStyle = '#efe4cc'; ctx.fillRect(ix - 140, iy - 80, 280, 80);
    ctx.fillStyle = 'rgba(160,140,110,.3)'; ctx.fillRect(ix + 40, iy - 80, 100, 80);
    for (var c = 0; c < 12; c++) ctx.fillRect(ix - 140 + c * 24, iy - 94, 14, 16);
    // 성문
    ctx.fillStyle = '#4a2e6a'; ctx.beginPath(); ctx.moveTo(ix - 22, iy); ctx.lineTo(ix - 22, iy - 40); ctx.arc(ix, iy - 40, 22, Math.PI, 0); ctx.lineTo(ix + 22, iy); ctx.closePath(); ctx.fill();
    ctx.fillStyle = '#ffd86a'; ctx.beginPath(); ctx.arc(ix, iy - 52, 8, 0, Math.PI * 2); ctx.fill();
    ctx.restore();
    // 새들
    ctx.strokeStyle = 'rgba(40,60,90,.75)'; ctx.lineWidth = 3; ctx.lineCap = 'round';
    [[300, 170, 16], [350, 200, 12], [560, 130, 14], [600, 160, 10], [760, 220, 12]].forEach(function (b) {
      ctx.beginPath(); ctx.moveTo(b[0] - b[2], b[1]); ctx.quadraticCurveTo(b[0] - b[2] * 0.4, b[1] - b[2] * 0.8, b[0], b[1]); ctx.quadraticCurveTo(b[0] + b[2] * 0.4, b[1] - b[2] * 0.8, b[0] + b[2], b[1]); ctx.stroke();
    });
    // 앞 구름
    clouds(ctx, 690, '#ffffff', 0.95, 1003, 1.35);
  }

  var SCENES = [scene1, scene2, scene3, scene4, scene5, scene6, scene7, scene8, scene9, scene10];

  /* ── 스테이지 숨겨진 그림 ─────────────────────────────── */
  var artCache = {};
  function makeArt(si) {
    if (artCache[si]) return artCache[si];
    var c = mk(LW, LH), ctx = c.getContext('2d');
    try { (SCENES[si] || scene1)(ctx); } catch (e) { ctx.fillStyle = '#123'; ctx.fillRect(0, 0, LW, LH); }
    // 은은한 비네트 + 하이라이트
    ctx.save();
    ctx.fillStyle = rad(ctx, LW / 2, LH / 2, LH * 0.42, LW * 0.62, [[0, 'rgba(0,0,0,0)'], [1, 'rgba(0,0,30,.38)']]);
    ctx.fillRect(0, 0, LW, LH);
    ctx.restore();
    artCache[si] = c;
    return c;
  }

  /* ── 덮개(커버) ─────────────────────────────────────────
     어두운 벨벳 바탕 + 대각선 무늬 + 물음표 + 스테이지 문양 + 큰 스테이지 숫자 */
  var EMBLEM_COLS = ['#7fe0ff', '#ff9ad0', '#ff6ae0', '#5fffe0', '#ffc85a', '#ff8a4a', '#7cffc0', '#c49aff', '#8fe0ff', '#ffe07a'];
  function makeEmblem(ctx, si, cx, cy, s) {
    /* s = 반지름(px) 기준 크기 */
    ctx.save(); ctx.translate(cx, cy);
    var col = EMBLEM_COLS[si] || '#ffffff';
    ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineWidth = Math.max(2, s * 0.045);
    ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    if (si === 0) {                 // 등대
      poly(ctx, [[-s * 0.16, s * 0.55], [s * 0.16, s * 0.55], [s * 0.10, -s * 0.12], [-s * 0.10, -s * 0.12]], null, col);
      ctx.fillStyle = 'rgba(255,255,255,.25)'; ctx.fillRect(-s * 0.22, -s * 0.32, s * 0.44, s * 0.2);
      poly(ctx, [[-s * 0.16, -s * 0.32], [0, -s * 0.58], [s * 0.16, -s * 0.32]], col);
      ctx.beginPath(); ctx.moveTo(s * 0.28, -s * 0.24); ctx.lineTo(s * 0.72, -s * 0.4); ctx.moveTo(s * 0.28, -s * 0.22); ctx.lineTo(s * 0.72, -s * 0.08); ctx.stroke();
      ctx.fillStyle = 'rgba(255,255,255,.5)'; ctx.fillRect(-s * 0.25, s * 0.55, s * 0.5, s * 0.08);
    } else if (si === 1) {          // 달 + 벚꽃
      ctx.beginPath(); ctx.arc(0, 0, s * 0.5, 0.6, Math.PI * 2 - 0.6); ctx.stroke();
      sakuraFlower(ctx, s * 0.05, s * 0.05, s * 0.3, 0.3, col);
    } else if (si === 2) {          // 네온 타워
      ctx.beginPath(); ctx.moveTo(-s * 0.3, s * 0.55); ctx.lineTo(0, -s * 0.6); ctx.lineTo(s * 0.3, s * 0.55); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(-s * 0.2, s * 0.1); ctx.lineTo(s * 0.2, s * 0.1); ctx.moveTo(-s * 0.25, s * 0.32); ctx.lineTo(s * 0.25, s * 0.32); ctx.moveTo(-s * 0.15, -s * 0.12); ctx.lineTo(s * 0.15, -s * 0.12); ctx.stroke();
      ctx.beginPath(); ctx.arc(0, -s * 0.42, s * 0.1, 0, Math.PI * 2); ctx.fill();
    } else if (si === 3) {          // 산호 + 물고기
      function br(x, y, a, l, w, d) { if (d <= 0) return; var ex = x + Math.cos(a) * l, ey = y + Math.sin(a) * l;
        ctx.lineWidth = w; ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(ex, ey); ctx.stroke();
        br(ex, ey, a - 0.5, l * 0.7, w * 0.7, d - 1); br(ex, ey, a + 0.5, l * 0.7, w * 0.7, d - 1); br(ex, ey, a, l * 0.66, w * 0.7, d - 1); }
      br(-s * 0.15, s * 0.55, -Math.PI / 2, s * 0.4, s * 0.12, 3);
      ctx.beginPath(); ctx.ellipse(s * 0.35, -s * 0.2, s * 0.2, s * 0.11, 0, 0, Math.PI * 2); ctx.fill();
      poly(ctx, [[s * 0.17, -s * 0.2], [s * 0.02, -s * 0.32], [s * 0.02, -s * 0.08]], col);
    } else if (si === 4) {          // 피라미드 + 해
      poly(ctx, [[-s * 0.62, s * 0.5], [0, -s * 0.35], [s * 0.62, s * 0.5]], null, col);
      ctx.beginPath(); ctx.moveTo(0, -s * 0.35); ctx.lineTo(s * 0.16, s * 0.5); ctx.stroke();
      ctx.beginPath(); ctx.arc(s * 0.5, -s * 0.45, s * 0.16, 0, Math.PI * 2); ctx.fill();
    } else if (si === 5) {          // 단풍잎
      mapleLeaf(ctx, 0, s * 0.05, s * 0.62, 0, col);
    } else if (si === 6) {          // 오로라 설산
      ctx.beginPath(); ctx.moveTo(-s * 0.6, s * 0.5); ctx.lineTo(0, -s * 0.3); ctx.lineTo(s * 0.6, s * 0.5); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(-s * 0.5, -s * 0.35); ctx.bezierCurveTo(-s * 0.1, -s * 0.75, s * 0.1, -s * 0.05, s * 0.55, -s * 0.4); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(-s * 0.35, -s * 0.5); ctx.bezierCurveTo(0, -s * 0.85, s * 0.25, -s * 0.25, s * 0.62, -s * 0.55); ctx.stroke();
    } else if (si === 7) {          // 행성 + 고리
      ctx.beginPath(); ctx.arc(0, 0, s * 0.34, 0, Math.PI * 2); ctx.stroke();
      ctx.save(); ctx.rotate(-0.35); ctx.beginPath(); ctx.ellipse(0, 0, s * 0.62, s * 0.18, 0, 0, Math.PI * 2); ctx.stroke(); ctx.restore();
      ctx.beginPath(); ctx.arc(-s * 0.45, -s * 0.4, s * 0.07, 0, Math.PI * 2); ctx.fill();
    } else if (si === 8) {          // 크리스탈
      function cr(x, y, h, w) { poly(ctx, [[x, y - h], [x + w, y - h * 0.72], [x + w * 0.75, y], [x - w * 0.75, y], [x - w, y - h * 0.72]], null, col);
        ctx.beginPath(); ctx.moveTo(x, y - h); ctx.lineTo(x, y); ctx.stroke(); }
      cr(-s * 0.25, s * 0.5, s * 0.8, s * 0.18); cr(s * 0.22, s * 0.5, s * 0.55, s * 0.14); cr(s * 0.48, s * 0.5, s * 0.36, s * 0.1);
    } else {                         // 천공의 성
      ctx.strokeRect(-s * 0.42, -s * 0.05, s * 0.84, s * 0.5);
      poly(ctx, [[-s * 0.2, -s * 0.05], [-s * 0.2, -s * 0.5], [0, -s * 0.68], [s * 0.2, -s * 0.5], [s * 0.2, -s * 0.05]], null, col);
      ctx.beginPath(); ctx.arc(0, s * 0.45, s * 0.12, Math.PI, 0); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(-s * 0.36, s * 0.45); ctx.lineTo(s * 0.36, s * 0.45); ctx.stroke();
    }
    ctx.restore();
  }

  var coverCache = {};
  /* 덮개(커버) — w×h 에 맞춰 네이티브로 그린다. 기준 960×720 에서 배율 u = min(w,h)/720
     (가로 960×720 → 기존과 동일, 세로 720×1080 → 세로형 덮개) */
  function makeCover(si, w, h) {
    var key = si + '|' + w + '|' + h;
    if (coverCache[key]) return coverCache[key];
    var S = root.LandEngine ? root.LandEngine.STAGES[si] : null;
    var col = (S && S.cover) || '#101a3a', col2 = (S && S.cover2) || '#1c2c5a', acc = (S && S.color) || '#7fd8ff';
    var c = mk(w, h), ctx = c.getContext('2d');
    var u = Math.min(w, h) / 720;
    var cx = w / 2, cy = h / 2;
    var areaK = (w * h) / (960 * 720);
    ctx.save();
    ctx.fillStyle = lin(ctx, 0, 0, w, h, [[0, col], [0.55, col2], [1, col]]);
    ctx.fillRect(0, 0, w, h);
    // 대각선 무늬
    ctx.save(); ctx.globalAlpha = 0.10; ctx.strokeStyle = '#ffffff'; ctx.lineWidth = 2 * u;
    for (var d = -h; d < w + h; d += 34 * u) { ctx.beginPath(); ctx.moveTo(d, 0); ctx.lineTo(d + h, h); ctx.stroke(); }
    ctx.restore();
    // 벨벳 점무늬
    var rr = rng(5000 + si * 17);
    var dots = Math.max(120, Math.round(260 * areaK));
    for (var i = 0; i < dots; i++) {
      ctx.globalAlpha = 0.10 + rr() * 0.22; ctx.fillStyle = rr() < 0.5 ? '#ffffff' : acc;
      ctx.beginPath(); ctx.arc(rr() * w, rr() * h, (0.8 + rr() * 2.2) * u, 0, Math.PI * 2); ctx.fill();
    }
    ctx.globalAlpha = 1;
    // 스테이지 색 발광
    glow(ctx, cx, cy, 380 * u, acc, 0.30);
    // 큰 스테이지 숫자 (배경)
    ctx.save();
    ctx.globalAlpha = 0.16; ctx.fillStyle = '#ffffff';
    ctx.font = '900 ' + Math.round(380 * u) + 'px "Pretendard","Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",system-ui,sans-serif';
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText(String(si + 1), cx, cy + 24 * u);
    ctx.restore();
    // 물음표 몇 개
    var qs = ['?', '?', '?', '??', '?'];
    var nq = Math.max(10, Math.round(26 * areaK));
    for (var q = 0; q < nq; q++) {
      ctx.save();
      ctx.globalAlpha = 0.10 + rr() * 0.22;
      ctx.fillStyle = '#ffffff'; ctx.translate(rr() * w, rr() * h); ctx.rotate((rr() - 0.5) * 0.8);
      ctx.font = '900 ' + Math.round((26 + rr() * 70) * u) + 'px system-ui,sans-serif';
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText(qs[Math.floor(rr() * qs.length)], 0, 0);
      ctx.restore();
    }
    // 가운데 문양 + 고리
    ctx.save();
    ctx.strokeStyle = acc; ctx.globalAlpha = 0.85; ctx.lineWidth = 5 * u;
    ctx.beginPath(); ctx.arc(cx, cy, 176 * u, 0, Math.PI * 2); ctx.stroke();
    ctx.globalAlpha = 0.35; ctx.lineWidth = 2 * u;
    ctx.beginPath(); ctx.arc(cx, cy, 200 * u, 0, Math.PI * 2); ctx.stroke();
    ctx.beginPath(); ctx.arc(cx, cy, 152 * u, 0, Math.PI * 2); ctx.stroke();
    ctx.restore();
    glow(ctx, cx, cy, 190 * u, acc, 0.35);
    makeEmblem(ctx, si, cx, cy, 118 * u);
    // 아래 이름표
    ctx.save();
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    var lw = Math.min(w - 28 * u, 420 * u), lh = 62 * u, ly = h - 118 * u;
    ctx.fillStyle = 'rgba(6,10,24,.55)'; ctx.fillRect(cx - lw / 2, ly, lw, lh);
    ctx.strokeStyle = acc; ctx.globalAlpha = 0.7; ctx.lineWidth = 2 * u; ctx.strokeRect(cx - lw / 2, ly, lw, lh); ctx.globalAlpha = 1;
    ctx.fillStyle = '#ffffff'; ctx.font = '800 ' + Math.round(30 * u) + 'px "Pretendard","Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",system-ui,sans-serif';
    ctx.fillText('STAGE ' + (si + 1) + '  ???', cx, ly + lh / 2 + 1);
    ctx.restore();
    // 비네트
    ctx.fillStyle = rad(ctx, cx, cy, 240 * u, 600 * u, [[0, 'rgba(0,0,0,0)'], [1, 'rgba(0,0,10,.55)']]);
    ctx.fillRect(0, 0, w, h);
    ctx.restore();
    coverCache[key] = c;
    return c;
  }

  root.LandArt = {
    W: LW, H: LH,
    makeArt: makeArt,
    makeCover: makeCover,
    makeEmblem: makeEmblem,
    emblemColor: function (si) { return EMBLEM_COLS[si] || '#ffffff'; }
  };
})(typeof window !== 'undefined' ? window : this);
