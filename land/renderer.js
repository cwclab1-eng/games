/* =============================================================================
   한판 땅따먹기 · renderer.js — Canvas 2D 렌더링 (4:3 논리 화면 960×720)
   -----------------------------------------------------------------------------
   · 숨겨진 그림(절차적 아트 또는 관리자·내 사진 그림) + 덮개 마스크(160×120)
   · 경계(2) 네온 라인 · 트레일(3) · 점령 플래시 · 보스/총알/부하 몹/아이템/플레이어
   ============================================================================= */
(function (root) {
  'use strict';
  var CELL = 6;
  var LW = 960, LH = 720, W = 160, H = 120, CW = CELL, CH = CELL;
  var cv = null, ctx = null;
  var stageIdx = 0;
  var artCv = {}, coverCv = {};
  var overrides = {};          /* stageIndex -> Image/canvas (관리자·내 사진) */
  var customImg = null;        /* 내 사진 배경(기기 전용) — 모든 스테이지에 우선 적용 */
  var maskCv, maskCtx, maskImg, maskVer = -1;
  var edgeCv, edgeCtx, edgeImg;
  var flashCv, flashCtx, flashImg, flashRef = null, flashAt = -1;
  var coverLayer, coverLctx;
  var solidCv, solidCtx;       /* 단색 마스크용 */
  var pArt = null;             /* 세로 필드용 합성 그림 캐시 { img, LW, LH, cv } */

  function mk(w, h) { var c = document.createElement('canvas'); c.width = w; c.height = h; return c; }
  function hexRgb(hex) {
    var h = String(hex || '#7fd8ff').replace('#', '');
    if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
    var n = parseInt(h, 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }

  /* 격자 크기에 맞춰 마스크·경계·플래시·커버 버퍼를 다시 만든다 (칸은 항상 정사각형 6px) */
  function buildBuffers() {
    maskCv = mk(W, H); maskCtx = maskCv.getContext('2d'); maskImg = maskCtx.createImageData(W, H);
    edgeCv = mk(W, H); edgeCtx = edgeCv.getContext('2d'); edgeImg = edgeCtx.createImageData(W, H);
    flashCv = mk(W, H); flashCtx = flashCv.getContext('2d'); flashImg = flashCtx.createImageData(W, H);
    solidCv = mk(W, H); solidCtx = solidCv.getContext('2d');
    coverLayer = mk(LW, LH); coverLctx = coverLayer.getContext('2d');
    maskVer = -1; flashRef = null; flashAt = -1; pArt = null;
  }

  function init(canvas) {
    cv = canvas; ctx = cv.getContext('2d');
    buildBuffers();
  }

  /* 화면 방향에 따라 격자 크기를 바꾼다 — 기본 160×120(4:3, 960×720), 세로는 120×H(720×6H) */
  function setGrid(gw, gh) {
    gw = Math.max(16, gw | 0); gh = Math.max(16, gh | 0);
    if (gw === W && gh === H) return;
    W = gw; H = gh; CW = CELL; CH = CELL; LW = W * CELL; LH = H * CELL;
    buildBuffers();
  }
  function isPortrait() { return LH > LW; }

  function resize(cssW, cssH) {
    if (!cv) return;
    var dpr = Math.min(root.devicePixelRatio || 1, 2);
    var bw = Math.max(2, Math.round(cssW * dpr)), bh = Math.max(2, Math.round(cssH * dpr));
    if (cv.width !== bw || cv.height !== bh) { cv.width = bw; cv.height = bh; }
  }
  function size() { return { w: cv ? cv.width : LW, h: cv ? cv.height : LH, cssW: cv ? cv.clientWidth : 0, cssH: cv ? cv.clientHeight : 0 }; }

  function artFor(si) {
    if (customImg) return customImg;
    if (overrides[si]) return overrides[si];
    if (!artCv[si]) artCv[si] = (root.LandArt ? root.LandArt.makeArt(si) : mk(LW, LH));
    return artCv[si];
  }
  function coverFor(si) {
    var k = si + '|' + LW + 'x' + LH;
    if (!coverCv[k]) coverCv[k] = (root.LandArt ? root.LandArt.makeCover(si, LW, LH) : mk(LW, LH));
    return coverCv[k];
  }
  function setStage(si) {
    stageIdx = si | 0;
    maskVer = -1; flashRef = null;
    coverLctx = coverLayer.getContext('2d');
  }
  function setArtOverride(si, img) {
    if (img) overrides[si] = img; else delete overrides[si];
  }
  function setCustomPhoto(img) { customImg = img || null; }

  /* 세로 필드용 그림 합성 — 그림이 찌그러지지 않게:
     · 세로 사진(관리자 화보·내 사진)은 꽉 채워 잘라 그린다(위쪽 30% 기준)
     · 가로 그림(절차적 아트 4:3)은 폭에 맞춰 온전히 아래쪽에 그리고, 남는 위쪽은 같은 그림을
       확대·블러로 채워 세로 필드를 가득 메운다 */
  function portraitArtFor(si, img, iw, ih) {
    if (pArt && pArt.img === img && pArt.LW === LW && pArt.LH === LH) return pArt.cv;
    var c = mk(LW, LH), x = c.getContext('2d');
    if (ih / iw > 1.05) {
      var sc = Math.max(LW / iw, LH / ih), dw = iw * sc, dh = ih * sc;
      var ay = (ih / iw > 1.15) ? 0.30 : 0.5;
      try { x.drawImage(img, (LW - dw) / 2, (LH - dh) * ay, dw, dh); } catch (e) {}
    } else {
      var bsc = Math.max(LW / iw, LH / ih) * 1.12, bw = iw * bsc, bh = ih * bsc;
      x.save();
      try { x.filter = 'blur(16px) brightness(.62) saturate(1.05)'; } catch (e) {}
      try { x.drawImage(img, (LW - bw) / 2, (LH - bh) / 2, bw, bh); } catch (e) {}
      x.restore();
      try { x.filter = 'none'; } catch (e) {}
      x.fillStyle = 'rgba(4,7,16,.30)'; x.fillRect(0, 0, LW, LH);
      var fh = LW * ih / iw, fy = LH - fh;          /* 원본 가로 그림은 아래쪽에 온전히 */
      try { x.drawImage(img, 0, fy, LW, fh); } catch (e) {}
      var sh = x.createLinearGradient(0, fy - 22, 0, fy + 4);
      sh.addColorStop(0, 'rgba(0,0,0,0)'); sh.addColorStop(1, 'rgba(0,0,0,.45)');
      x.fillStyle = sh; x.fillRect(0, fy - 22, LW, 26);
    }
    pArt = { img: img, LW: LW, LH: LH, cv: c };
    return c;
  }

  /* 그림 그리기 — 4:3 밖의 그림(세로 사진 등)은 가운데 기준으로 꽉 채워 잘라 그린다 */
  function drawArt(si) {
    var img = artFor(si);
    if (!img) return;
    var iw = img.naturalWidth || img.width || LW, ih = img.naturalHeight || img.height || LH;
    if (LH > LW) {
      var pc = portraitArtFor(si, img, iw, ih);
      if (pc) { try { ctx.drawImage(pc, 0, 0, LW, LH); } catch (e) {} return; }
    }
    var sc = Math.max(LW / iw, LH / ih);
    var dw = iw * sc, dh = ih * sc;
    /* 세로 사진(관리자 화보·내 사진)은 얼굴이 있는 위쪽 30% 부근을 기준으로 잘라 보여 준다 */
    var ay = (ih / iw > 1.15) ? 0.30 : 0.5;
    try { ctx.drawImage(img, (LW - dw) / 2, (LH - dh) * ay, dw, dh); } catch (e) {}
  }

  function rebuildMask(grid) {
    var d = maskImg.data;
    for (var i = 0; i < W * H; i++) {
      var a = grid[i] === 0 ? 255 : 0;
      var o = i * 4; d[o] = 0; d[o + 1] = 0; d[o + 2] = 0; d[o + 3] = a;
    }
    maskCtx.putImageData(maskImg, 0, 0);
  }
  function rebuildEdge(grid, rgb) {
    var d = edgeImg.data;
    for (var i = 0; i < W * H; i++) {
      var o = i * 4, s = grid[i];
      if (s === 2) { d[o] = rgb[0]; d[o + 1] = rgb[1]; d[o + 2] = rgb[2]; d[o + 3] = 235; }
      else { d[o + 3] = 0; }
    }
    edgeCtx.putImageData(edgeImg, 0, 0);
  }
  function rebuildFlash(cells) {
    var d = flashImg.data;
    for (var i = 0; i < d.length; i += 4) { d[i] = 255; d[i + 1] = 255; d[i + 2] = 255; d[i + 3] = 0; }
    if (cells) for (var k = 0; k < cells.length; k++) { var o = cells[k] * 4; d[o + 3] = 255; }
    flashCtx.putImageData(flashImg, 0, 0);
  }

  function drawCoverAndField(game, now) {
    var grid = game.grid, si = game.stageIndex;
    drawArt(si);
    if (maskVer !== game.gridVer) { rebuildMask(grid); maskVer = game.gridVer; }
    /* 덮개 합성: 커버 그림 × (미점령 칸만) */
    coverLctx.save();
    coverLctx.setTransform(1, 0, 0, 1, 0, 0);
    coverLctx.globalCompositeOperation = 'source-over';
    coverLctx.clearRect(0, 0, LW, LH);
    coverLctx.drawImage(coverFor(si), 0, 0, LW, LH);
    coverLctx.globalCompositeOperation = 'destination-in';
    coverLctx.imageSmoothingEnabled = true; coverLctx.imageSmoothingQuality = 'high';
    coverLctx.drawImage(maskCv, 0, 0, LW, LH);
    coverLctx.restore();
    ctx.drawImage(coverLayer, 0, 0, LW, LH);

    /* 점령 플래시 */
    if (game.lastClaim && game.lastClaim !== flashRef) {
      flashRef = game.lastClaim; flashAt = now;
      rebuildFlash(game.lastClaim.cells);
    }
    if (flashAt >= 0 && now - flashAt < 420) {
      var k = 1 - (now - flashAt) / 420;
      ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha = 0.55 * k * k + 0.1;
      ctx.imageSmoothingEnabled = true; ctx.drawImage(flashCv, 0, 0, LW, LH);
      ctx.restore();
    }

    /* 경계(2) 네온 라인 */
    var rgb = hexRgb(game.stage.color);
    rebuildEdge(grid, rgb);
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'high';
    ctx.globalAlpha = 0.30; ctx.drawImage(edgeCv, -3, -3, LW + 6, LH + 6);
    ctx.globalAlpha = 0.95; ctx.drawImage(edgeCv, 0, 0, LW, LH);
    ctx.restore();
  }

  /* ── 트레일 ─────────────────────────────────────────── */
  function drawTrail(game, now) {
    var tr = game.player.trail;
    if (!tr.length) return;
    var col = game.stage.color;
    ctx.save();
    ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    ctx.beginPath();
    var ts = game.player.trailStart;
    ctx.moveTo((ts.x + 0.5) * CW, (ts.y + 0.5) * CH);
    for (var i = 0; i < tr.length; i++) {
      var ix = tr[i] % W, iy = (tr[i] - ix) / W;
      ctx.lineTo((ix + 0.5) * CW, (iy + 0.5) * CH);
    }
    ctx.lineTo((game.player.x + 0.5) * CW, (game.player.y + 0.5) * CH);
    ctx.shadowColor = col; ctx.shadowBlur = 24;
    ctx.strokeStyle = col; ctx.lineWidth = 13; ctx.globalAlpha = 0.75; ctx.stroke();
    ctx.shadowBlur = 14; ctx.globalAlpha = 1;
    ctx.strokeStyle = 'rgba(255,255,255,.96)'; ctx.lineWidth = 6.5; ctx.stroke();
    ctx.shadowBlur = 0;
    ctx.strokeStyle = '#ffffff'; ctx.lineWidth = 2.6; ctx.stroke();
    ctx.restore();
  }

  /* ── 아이템 벡터 아이콘 ─────────────────────────────── */
  function itemIcon(kind, x, y, s, col) {
    ctx.save(); ctx.translate(x, y);
    ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineWidth = Math.max(2, s * 0.13); ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    if (kind === 'SPD') {
      ctx.beginPath(); ctx.moveTo(s * 0.15, -s * 0.95); ctx.lineTo(-s * 0.55, s * 0.1); ctx.lineTo(-s * 0.05, s * 0.1);
      ctx.lineTo(-s * 0.2, s * 0.95); ctx.lineTo(s * 0.55, -s * 0.15); ctx.lineTo(s * 0.05, -s * 0.15); ctx.closePath(); ctx.fill();
    } else if (kind === 'FREEZE') {
      for (var i = 0; i < 3; i++) {
        ctx.save(); ctx.rotate(i * Math.PI / 3);
        ctx.beginPath(); ctx.moveTo(0, -s * 0.9); ctx.lineTo(0, s * 0.9); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(-s * 0.28, -s * 0.62); ctx.lineTo(0, -s * 0.42); ctx.lineTo(s * 0.28, -s * 0.62); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(-s * 0.28, s * 0.62); ctx.lineTo(0, s * 0.42); ctx.lineTo(s * 0.28, s * 0.62); ctx.stroke();
        ctx.restore();
      }
    } else if (kind === 'SHIELD') {
      ctx.beginPath(); ctx.moveTo(0, -s * 0.95); ctx.lineTo(s * 0.72, -s * 0.6); ctx.lineTo(s * 0.64, s * 0.18);
      ctx.quadraticCurveTo(s * 0.4, s * 0.7, 0, s * 0.95); ctx.quadraticCurveTo(-s * 0.4, s * 0.7, -s * 0.64, s * 0.18);
      ctx.lineTo(-s * 0.72, -s * 0.6); ctx.closePath(); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(0, -s * 0.45); ctx.lineTo(0, s * 0.45); ctx.stroke();
    } else if (kind === 'TIME') {
      ctx.beginPath(); ctx.arc(0, 0, s * 0.82, 0, Math.PI * 2); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(0, -s * 0.55); ctx.moveTo(0, 0); ctx.lineTo(s * 0.42, s * 0.2); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(s * 0.95, -s * 0.5); ctx.lineTo(s * 0.95, -s * 0.05); ctx.moveTo(s * 0.72, -s * 0.28); ctx.lineTo(s * 0.95, -s * 0.05); ctx.lineTo(s * 1.18, -s * 0.28); ctx.stroke();
    } else {
      ctx.beginPath();
      for (var k = 0; k < 10; k++) { var a = -Math.PI / 2 + k * Math.PI / 5, r = k % 2 ? s * 0.42 : s * 0.95; ctx.lineTo(Math.cos(a) * r, Math.sin(a) * r); }
      ctx.closePath(); ctx.fill();
    }
    ctx.restore();
  }
  function drawItems(game, now) {
    var INFO = (root.LandEngine && root.LandEngine.ITEM_INFO) || {};
    for (var i = 0; i < game.items.length; i++) {
      var it = game.items[i], info = INFO[it.kind] || { color: '#fff' };
      var px = (it.x + 0.5) * CW, py = (it.y + 0.5) * CH + Math.sin(now / 260 + it.id) * 3.5;
      var r = 20;
      ctx.save();
      ctx.shadowColor = info.color; ctx.shadowBlur = 18;
      ctx.fillStyle = 'rgba(8,12,26,.86)';
      ctx.beginPath();
      if (ctx.roundRect) ctx.roundRect(px - r, py - r, r * 2, r * 2, 8); else ctx.rect(px - r, py - r, r * 2, r * 2);
      ctx.fill();
      ctx.strokeStyle = info.color; ctx.lineWidth = 2.5; ctx.stroke();
      ctx.shadowBlur = 0;
      itemIcon(it.kind, px, py, 12, info.color);
      ctx.restore();
    }
  }

  /* ── 보스 ───────────────────────────────────────────── */
  function drawBosses(game, now) {
    var frozen = game.freeze > 0;
    for (var i = 0; i < game.bosses.length; i++) {
      var b = game.bosses[i];
      var px = b.x * CW, py = b.y * CH, R = b.r * CW;
      var main = b.kind === 'main';
      var col = main ? game.stage.color2 : game.stage.color;
      var col2 = main ? game.stage.color : '#ffffff';
      ctx.save();
      /* 바깥 발광 */
      ctx.globalCompositeOperation = 'lighter';
      ctx.fillStyle = radGrad(ctx, px, py, R * 0.4, R * 2.0, col);
      ctx.beginPath(); ctx.arc(px, py, R * 2.0, 0, Math.PI * 2); ctx.fill();
      ctx.globalCompositeOperation = 'source-over';
      /* 몸통 (숨쉬는 듯한 맥박) */
      var pulse = 1 + Math.sin(now / 170 + b.t * 0.01) * 0.045;
      var rr = R * pulse;
      var g = ctx.createRadialGradient(px - rr * 0.3, py - rr * 0.35, rr * 0.1, px, py, rr);
      g.addColorStop(0, '#ffffff'); g.addColorStop(0.35, col); g.addColorStop(0.85, main ? '#b83a8a' : col2); g.addColorStop(1, '#200a3a');
      ctx.fillStyle = g;
      ctx.beginPath(); ctx.arc(px, py, rr, 0, Math.PI * 2); ctx.fill();
      ctx.lineWidth = 3; ctx.strokeStyle = 'rgba(255,255,255,.9)'; ctx.stroke();
      /* 뿔 (주 보스) */
      if (main) {
        ctx.fillStyle = col2;
        ctx.beginPath(); ctx.moveTo(px - rr * 0.62, py - rr * 0.62); ctx.lineTo(px - rr * 0.95, py - rr * 1.22); ctx.lineTo(px - rr * 0.22, py - rr * 0.88); ctx.closePath(); ctx.fill();
        ctx.beginPath(); ctx.moveTo(px + rr * 0.62, py - rr * 0.62); ctx.lineTo(px + rr * 0.95, py - rr * 1.22); ctx.lineTo(px + rr * 0.22, py - rr * 0.88); ctx.closePath(); ctx.fill();
      }
      /* 눈 — 속도 방향을 바라본다 */
      var ang = Math.atan2(b.vy, b.vx), lx = Math.cos(ang) * rr * 0.10, ly = Math.sin(ang) * rr * 0.10;
      var ex = rr * 0.34, ey = -rr * 0.12, er = rr * 0.24;
      ctx.fillStyle = '#ffffff';
      ctx.beginPath(); ctx.ellipse(px - ex, py + ey, er, er * 1.1, 0, 0, Math.PI * 2); ctx.fill();
      ctx.beginPath(); ctx.ellipse(px + ex, py + ey, er, er * 1.1, 0, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = '#1a0830';
      ctx.beginPath(); ctx.arc(px - ex + lx, py + ey + ly, er * 0.52, 0, Math.PI * 2); ctx.fill();
      ctx.beginPath(); ctx.arc(px + ex + lx, py + ey + ly, er * 0.52, 0, Math.PI * 2); ctx.fill();
      /* 눈썹 */
      ctx.strokeStyle = '#2a0a3a'; ctx.lineWidth = Math.max(2.5, rr * 0.09); ctx.lineCap = 'round';
      ctx.beginPath(); ctx.moveTo(px - ex - er, py + ey - er * 0.95); ctx.lineTo(px - ex + er * 0.8, py + ey - er * 0.45); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(px + ex + er, py + ey - er * 0.95); ctx.lineTo(px + ex - er * 0.8, py + ey - er * 0.45); ctx.stroke();
      /* 입 (뾰족니) */
      ctx.fillStyle = '#2a0a3a';
      ctx.beginPath();
      var mw = rr * 0.5, my = rr * 0.42;
      ctx.moveTo(px - mw, py + my);
      ctx.lineTo(px - mw * 0.55, py + my + rr * 0.2); ctx.lineTo(px - mw * 0.3, py + my);
      ctx.lineTo(px, py + my + rr * 0.22); ctx.lineTo(px + mw * 0.3, py + my);
      ctx.lineTo(px + mw * 0.55, py + my + rr * 0.2); ctx.lineTo(px + mw, py + my);
      ctx.closePath(); ctx.fill();
      /* 얼음 */
      if (frozen) {
        ctx.fillStyle = 'rgba(190,236,255,.62)';
        ctx.beginPath(); ctx.arc(px, py, rr + 4, 0, Math.PI * 2); ctx.fill();
        ctx.strokeStyle = '#ffffff'; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.arc(px, py, rr + 4, 0, Math.PI * 2); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(px - rr, py); ctx.lineTo(px + rr, py); ctx.moveTo(px, py - rr); ctx.lineTo(px, py + rr);
        ctx.moveTo(px - rr * 0.7, py - rr * 0.7); ctx.lineTo(px + rr * 0.7, py + rr * 0.7); ctx.moveTo(px + rr * 0.7, py - rr * 0.7); ctx.lineTo(px - rr * 0.7, py + rr * 0.7); ctx.stroke();
      }
      ctx.restore();
    }
  }
  function radGrad(c, x, y, r0, r1, col) {
    var g = c.createRadialGradient(x, y, r0, x, y, r1);
    g.addColorStop(0, col); g.addColorStop(1, 'rgba(0,0,0,0)');
    return g;
  }

  /* ── 총알 ───────────────────────────────────────────── */
  function drawBullets(game, now) {
    for (var i = 0; i < game.bullets.length; i++) {
      var bl = game.bullets[i], px = bl.x * CW, py = bl.y * CH, r = bl.r * CW + 3.5;
      ctx.save();
      ctx.shadowColor = game.stage.color; ctx.shadowBlur = 14;
      ctx.fillStyle = '#ffffff';
      ctx.beginPath(); ctx.arc(px, py, r, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = game.stage.color;
      ctx.beginPath(); ctx.arc(px, py, r * 0.62, 0, Math.PI * 2); ctx.fill();
      ctx.restore();
    }
  }

  /* ── 부하 몹 ────────────────────────────────────────── */
  function drawMinions(game, now) {
    var frozen = game.freeze > 0;
    for (var i = 0; i < game.minions.length; i++) {
      var m = game.minions[i];
      if (m.type === 'border') {
        var px = (m.x + 0.5) * CW, py = (m.y + 0.5) * CH, s = 13 + Math.sin(now / 140 + i) * 1.6;
        ctx.save();
        ctx.shadowColor = '#ff5a3c'; ctx.shadowBlur = 14;
        ctx.translate(px, py); ctx.rotate(now / 400 + i);
        ctx.fillStyle = frozen ? '#9fd8ff' : '#ff6a3c';
        ctx.beginPath(); ctx.moveTo(0, -s); ctx.lineTo(s, 0); ctx.lineTo(0, s); ctx.lineTo(-s, 0); ctx.closePath(); ctx.fill();
        ctx.lineWidth = 2; ctx.strokeStyle = '#fff'; ctx.stroke();
        ctx.fillStyle = '#fff'; ctx.beginPath(); ctx.arc(0, 0, s * 0.34, 0, Math.PI * 2); ctx.fill();
        ctx.restore();
      } else {
        var wx = m.x * CW, wy = m.y * CH, wr = m.r * CW + 2.5;
        ctx.save();
        ctx.shadowColor = '#b06aff'; ctx.shadowBlur = 12;
        ctx.fillStyle = frozen ? '#9fd8ff' : '#a46cff';
        ctx.beginPath(); ctx.arc(wx, wy, wr, 0, Math.PI * 2); ctx.fill();
        ctx.lineWidth = 2; ctx.strokeStyle = '#fff'; ctx.stroke();
        ctx.shadowBlur = 0;
        ctx.fillStyle = '#fff';
        ctx.beginPath(); ctx.arc(wx - wr * 0.34, wy - wr * 0.1, wr * 0.28, 0, Math.PI * 2); ctx.fill();
        ctx.beginPath(); ctx.arc(wx + wr * 0.34, wy - wr * 0.1, wr * 0.28, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#2a0a4a';
        ctx.beginPath(); ctx.arc(wx - wr * 0.34, wy - wr * 0.1, wr * 0.13, 0, Math.PI * 2); ctx.fill();
        ctx.beginPath(); ctx.arc(wx + wr * 0.34, wy - wr * 0.1, wr * 0.13, 0, Math.PI * 2); ctx.fill();
        ctx.restore();
      }
    }
  }

  /* ── 플레이어 ───────────────────────────────────────── */
  function drawPlayer(game, now) {
    var p = game.player, px = (p.x + 0.5) * CW, py = (p.y + 0.5) * CH;
    var col = game.stage.color;
    ctx.save();
    if (game.invincible > 0) ctx.globalAlpha = 0.45 + 0.55 * Math.abs(Math.sin(now / 70));
    ctx.globalCompositeOperation = 'lighter';
    ctx.fillStyle = radGrad(ctx, px, py, 2, 34, col);
    ctx.beginPath(); ctx.arc(px, py, 34, 0, Math.PI * 2); ctx.fill();
    ctx.globalCompositeOperation = 'source-over';
    /* 보호막 */
    if (game.shield) {
      ctx.strokeStyle = '#8fffa8'; ctx.lineWidth = 4; ctx.shadowColor = '#8fffa8'; ctx.shadowBlur = 16;
      ctx.beginPath(); ctx.arc(px, py, 26 + Math.sin(now / 160) * 2, 0, Math.PI * 2); ctx.stroke();
      ctx.shadowBlur = 0;
    }
    /* 다이아몬드 커서 */
    ctx.translate(px, py);
    ctx.save(); ctx.rotate(Math.PI / 4);
    var sg = ctx.createLinearGradient(-13, -13, 13, 13);
    sg.addColorStop(0, '#ffffff'); sg.addColorStop(1, col);
    ctx.fillStyle = sg;
    ctx.shadowColor = col; ctx.shadowBlur = 18;
    ctx.beginPath(); if (ctx.roundRect) ctx.roundRect(-13, -13, 26, 26, 5); else ctx.rect(-13, -13, 26, 26); ctx.fill();
    ctx.shadowBlur = 0;
    ctx.lineWidth = 3.2; ctx.strokeStyle = '#ffffff'; ctx.stroke();
    ctx.restore();
    /* 중심 점 */
    ctx.fillStyle = '#1a1030'; ctx.beginPath(); ctx.arc(0, 0, 4.2, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = '#ffffff'; ctx.beginPath(); ctx.arc(0, 0, 2.2, 0, Math.PI * 2); ctx.fill();
    /* 그리는 중 표시 링 */
    if (p.drawing) {
      ctx.strokeStyle = 'rgba(255,255,255,.85)'; ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.arc(0, 0, 21 + Math.sin(now / 90) * 2.5, 0, Math.PI * 2); ctx.stroke();
    }
    ctx.restore();
  }

  function drawFrozenOverlay(game, now) {
    if (game.freeze <= 0) return;
    ctx.save();
    ctx.fillStyle = 'rgba(140,210,255,.10)'; ctx.fillRect(0, 0, LW, LH);
    ctx.strokeStyle = 'rgba(200,240,255,.55)'; ctx.lineWidth = 6; ctx.strokeRect(3, 3, LW - 6, LH - 6);
    ctx.fillStyle = 'rgba(220,246,255,.9)';
    ctx.font = '800 22px "Pretendard","Apple SD Gothic Neo","Malgun Gothic",system-ui,sans-serif';
    ctx.textAlign = 'center'; ctx.fillText('❄ FREEZE ' + (game.freeze / 1000).toFixed(1) + 's', LW / 2, 36);
    ctx.restore();
  }

  /* ── 한 프레임 ──────────────────────────────────────── */
  function draw(game, now) {
    if (!ctx) return;
    ctx.setTransform(cv.width / LW, 0, 0, cv.height / LH, 0, 0);
    ctx.globalCompositeOperation = 'source-over'; ctx.globalAlpha = 1;
    ctx.fillStyle = '#05080f'; ctx.fillRect(0, 0, LW, LH);
    var sh = game.hitFlash > 0 ? game.hitFlash : 0;
    ctx.save();
    if (sh > 0) ctx.translate(Math.sin(now / 16) * 10 * sh, Math.cos(now / 19) * 7 * sh);
    drawCoverAndField(game, now);
    drawItems(game, now);
    drawTrail(game, now);
    drawBullets(game, now);
    drawMinions(game, now);
    drawBosses(game, now);
    drawPlayer(game, now);
    drawFrozenOverlay(game, now);
    ctx.restore();
    /* 바깥 테두리 */
    ctx.save();
    ctx.strokeStyle = game.stage.color; ctx.globalAlpha = 0.55; ctx.lineWidth = 3;
    ctx.strokeRect(1.5, 1.5, LW - 3, LH - 3);
    ctx.restore();
  }

  /* ── 홈/스테이지 선택 배경 (덮개만) ─────────────────── */
  function drawCoverOnly(si, now) {
    if (!ctx) return;
    ctx.setTransform(cv.width / LW, 0, 0, cv.height / LH, 0, 0);
    ctx.globalCompositeOperation = 'source-over'; ctx.globalAlpha = 1;
    ctx.fillStyle = '#05080f'; ctx.fillRect(0, 0, LW, LH);
    var cov = coverFor(si);
    /* 살짝 확대 + 천천히 흔들리게 */
    var z = 1.04 + Math.sin(now / 2600) * 0.012;
    var dx = Math.sin(now / 3300) * 10, dy = Math.cos(now / 2900) * 7;
    ctx.save(); ctx.translate(LW / 2 + dx, LH / 2 + dy); ctx.scale(z, z); ctx.translate(-LW / 2, -LH / 2);
    ctx.drawImage(cov, 0, 0, LW, LH);
    ctx.restore();
    /* 지나가는 빛줄기 */
    ctx.save(); ctx.globalCompositeOperation = 'lighter';
    var t = (now % 5200) / 5200;
    var bx = -400 + t * (LW + 800);
    var gg = ctx.createLinearGradient(bx, 0, bx + 260, LH);
    gg.addColorStop(0, 'rgba(255,255,255,0)'); gg.addColorStop(0.5, 'rgba(255,255,255,.09)'); gg.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = gg;
    ctx.beginPath(); ctx.moveTo(bx, 0); ctx.lineTo(bx + 260, 0); ctx.lineTo(bx + 260 + 260, LH); ctx.lineTo(bx + 260, LH); ctx.closePath(); ctx.fill();
    ctx.restore();
    ctx.save(); ctx.strokeStyle = (root.LandEngine ? root.LandEngine.STAGES[si].color : '#fff'); ctx.globalAlpha = 0.6; ctx.lineWidth = 3; ctx.strokeRect(1.5, 1.5, LW - 3, LH - 3); ctx.restore();
  }

  /* 논리 좌표(칸) ↔ 화면 CSS 좌표 */
  function cellFromClient(clientX, clientY) {
    var r = cv.getBoundingClientRect();
    var nx = (clientX - r.left) / r.width, ny = (clientY - r.top) / r.height;
    return { x: nx * W, y: ny * H, u: nx, v: ny };
  }

  root.LandRenderer = {
    LW: LW, LH: LH, W: W, H: H, CW: CW, CH: CH, CELL: CELL,
    init: init, resize: resize, size: size, setGrid: setGrid, isPortrait: isPortrait,
    setStage: setStage, setArtOverride: setArtOverride, setCustomPhoto: setCustomPhoto,
    artFor: artFor, draw: draw, drawCoverOnly: drawCoverOnly, cellFromClient: cellFromClient
  };
})(typeof window !== 'undefined' ? window : this);
