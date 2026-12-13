/* =============================================================================
   한판 리듬 — 3D 원근 트랙 그리기 (render.js)
   -----------------------------------------------------------------------------
   위에서 아래로 펼쳐지는 사다리꼴 12레인 트랙. 노트는 '지금으로부터 남은 시간'을
   원근 투영해 그린다(가까울수록 넓고 아래, 멀수록 좁고 위).
   노트 종류별 모양
     · tap      파란 사각 노트
     · long     초록 띠(머리→꼬리, 곡선 가능)
     · flick    분홍 노트 + 화살표
     · critical 금색 노트 + 별
   ============================================================================= */
(function (root) {
  'use strict';
  var LANES = 12;

  function clamp(v, a, b) { return v < a ? a : (v > b ? b : v); }
  function lerp(a, b, t) { return a + (b - a) * t; }
  function rgba(hex, a) {
    var h = hex.replace('#', '');
    if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
    var n = parseInt(h, 16);
    return 'rgba(' + ((n >> 16) & 255) + ',' + ((n >> 8) & 255) + ',' + (n & 255) + ',' + a + ')';
  }
  function rr(ctx, x, y, w, h, r) {
    r = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.lineTo(x + w - r, y);
    ctx.quadraticCurveTo(x + w, y, x + w, y + r);
    ctx.lineTo(x + w, y + h - r);
    ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
    ctx.lineTo(x + r, y + h);
    ctx.quadraticCurveTo(x, y + h, x, y + h - r);
    ctx.lineTo(x, y + r);
    ctx.quadraticCurveTo(x, y, x + r, y);
    ctx.closePath();
  }

  function Renderer(canvas) {
    var ctx = canvas.getContext('2d', { alpha: true });
    var R = {
      cv: canvas, ctx: ctx,
      W: 0, H: 0, dpr: 1,
      theme: { a: '#1b2a6b', b: '#8a3ffc', c: '#7ce7ff' },
      icon: '🎵', title: '',
      bgImage: null, bgT: 0,
      cover: null, coverImg: null,
      last: 0
    };
    var D = 6;                       /* 먼 쪽 폭 = 가까운 쪽의 1/D */

    R.resize = function () {
      var w = canvas.clientWidth || window.innerWidth;
      var h = canvas.clientHeight || window.innerHeight;
      var dpr = Math.min(2, window.devicePixelRatio || 1);
      R.W = w; R.H = h; R.dpr = dpr;
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    R.setChart = function (chartMeta) {
      R.theme = chartMeta.theme || R.theme;
      R.icon = chartMeta.icon || '🎵';
      R.title = chartMeta.title || '';
      if (chartMeta.cover && chartMeta.cover !== R.cover) {
        R.cover = chartMeta.cover;
        var im = new Image();
        im.onload = function () { R.coverImg = im; };
        im.src = chartMeta.cover;
      }
    };
    R.setBg = function (img) { R.bgImage = img || null; };

    /* 화면 배치 — 세로·가로 모두 */
    function layout() {
      var W = R.W, H = R.H;
      var wide = W > H * 1.15;
      var topPad = wide ? 44 : Math.max(64, H * 0.115);
      var yN = H - Math.max(20, H * 0.048);             /* 판정선 */
      var yF = wide ? Math.max(topPad + 26, H * 0.205)   /* 가로 — 트랙을 길게 */
                    : Math.max(topPad + 36, H * 0.325);
      /* 트랙 폭 — 손가락 12레인이 편한 만큼 */
      var maxW = Math.min(W * (wide ? 0.34 : 0.285), (yN - yF) * 0.62);
      return { W: W, H: H, cx: W / 2, yN: yN, yF: yF, wN: maxW, topPad: topPad };
    }

    function proj(L, q) {
      q = Math.max(0, q);
      var zz = 1 + q * (D - 1);
      var s = 1 / zz;
      var y = L.yN - (L.yN - L.yF) * ((1 - s) / (1 - 1 / D));
      return { y: y, s: s, halfW: L.wN * s };
    }

    R.project = function (q) { return proj(layout(), q); };

    /* ── 배경 ── */
    function drawBg(L, now) {
      var ctx2 = ctx, W = L.W, H = L.H, th = R.theme;
      var g = ctx2.createLinearGradient(0, 0, 0, H);
      g.addColorStop(0, '#05060f');
      g.addColorStop(0.36, th.a || '#121a3a');
      g.addColorStop(0.72, '#070a18');
      g.addColorStop(1, '#04060e');
      ctx2.fillStyle = g;
      ctx2.fillRect(0, 0, W, H);

      if (R.bgImage && R.bgImage.complete !== false) {
        ctx2.save();
        ctx2.globalAlpha = 0.42;
        var iw = R.bgImage.width || 1, ih = R.bgImage.height || 1;
        var sc = Math.max(W / iw, H / ih);
        ctx2.drawImage(R.bgImage, (W - iw * sc) / 2, (H - ih * sc) / 2, iw * sc, ih * sc);
        ctx2.restore();
        var og = ctx2.createLinearGradient(0, 0, 0, H);
        og.addColorStop(0, 'rgba(4,6,14,.55)');
        og.addColorStop(.6, 'rgba(4,6,14,.45)');
        og.addColorStop(1, 'rgba(4,6,14,.7)');
        ctx2.fillStyle = og; ctx2.fillRect(0, 0, W, H);
      }

      /* 스포트라이트 빔 */
      var cx = L.cx, yF = L.yF;
      ctx2.save();
      ctx2.globalCompositeOperation = 'lighter';
      for (var i = -1; i <= 1; i++) {
        var bx = cx + i * L.wN * 1.15;
        var gr = ctx2.createLinearGradient(cx, yF * 0.55, bx, L.H);
        gr.addColorStop(0, 'rgba(120,170,255,' + (0.13 - Math.abs(i) * 0.035) + ')');
        gr.addColorStop(1, 'rgba(0,0,0,0)');
        ctx2.fillStyle = gr;
        ctx2.beginPath();
        ctx2.moveTo(cx + i * 22, yF * 0.95);
        ctx2.lineTo(bx - 110, L.H);
        ctx2.lineTo(bx + 110, L.H);
        ctx2.closePath();
        ctx2.fill();
      }
      ctx2.restore();

      /* 중앙 앨범 자켓(무대) */
      var js = Math.max(72, Math.min(W * 0.295, (yF - L.topPad) * 0.94, 146));
      var jx = cx - js / 2, jy = L.topPad + (yF - L.topPad - js) * 0.55;
      ctx2.save();
      ctx2.globalAlpha = 0.9;
      var halo = ctx2.createRadialGradient(cx, jy + js / 2, js * 0.25, cx, jy + js / 2, js * 1.4);
      halo.addColorStop(0, rgba(R.theme.c || '#7ce7ff', 0.28));
      halo.addColorStop(1, 'rgba(0,0,0,0)');
      ctx2.fillStyle = halo;
      ctx2.fillRect(cx - js * 2, jy - js, js * 4, js * 3);

      var jg = ctx2.createLinearGradient(jx, jy, jx + js, jy + js);
      jg.addColorStop(0, R.theme.a || '#22306b');
      jg.addColorStop(1, R.theme.b || '#6a35c8');
      ctx2.fillStyle = jg;
      rr(ctx2, jx, jy, js, js, js * 0.16); ctx2.fill();
      /* 표지 그림 */
      var cov = R.coverImg;
      if (cov && cov.complete && cov.naturalWidth) {
        ctx2.save();
        rr(ctx2, jx, jy, js, js, js * 0.16); ctx2.clip();
        var iw = cov.naturalWidth, ih = cov.naturalHeight;
        var sc = Math.max(js / iw, js / ih);
        ctx2.drawImage(cov, jx + (js - iw * sc) / 2, jy + (js - ih * sc) / 2, iw * sc, ih * sc);
        var sh = ctx2.createLinearGradient(0, jy, 0, jy + js);
        sh.addColorStop(0, 'rgba(255,255,255,.10)');
        sh.addColorStop(.5, 'rgba(0,0,0,0)');
        sh.addColorStop(1, 'rgba(0,0,0,.32)');
        ctx2.fillStyle = sh; ctx2.fillRect(jx, jy, js, js);
        ctx2.restore();
      }
      ctx2.strokeStyle = rgba(R.theme.c || '#7ce7ff', 0.65);
      ctx2.lineWidth = 2.5; rr(ctx2, jx + 1, jy + 1, js - 2, js - 2, js * 0.15); ctx2.stroke();
      ctx2.globalAlpha = 0.22;
      ctx2.fillStyle = '#ffffff';
      ctx2.beginPath();
      ctx2.moveTo(jx, jy + js * 0.82);
      ctx2.lineTo(jx + js, jy + js * 0.66);
      ctx2.lineTo(jx + js, jy + js);
      ctx2.lineTo(jx, jy + js);
      ctx2.closePath(); ctx2.fill();
      if (!(cov && cov.complete && cov.naturalWidth)) {
        ctx2.globalAlpha = 1;
        ctx2.shadowColor = 'rgba(0,0,0,.5)';
        ctx2.shadowBlur = 10;
        ctx2.font = Math.round(js * 0.5) + 'px "Apple Color Emoji","Segoe UI Emoji","Noto Color Emoji",system-ui,sans-serif';
        ctx2.textAlign = 'center'; ctx2.textBaseline = 'middle';
        ctx2.fillText(R.icon, cx, jy + js * 0.52);
        ctx2.shadowBlur = 0;
      }
      /* 지평선 무대 조명 */
      var hg = ctx2.createRadialGradient(cx, yF, 0, cx, yF, L.wN * 2.6);
      hg.addColorStop(0, rgba(R.theme.c || '#7ce7ff', 0.30));
      hg.addColorStop(0.35, rgba('#5a7cff', 0.14));
      hg.addColorStop(1, 'rgba(0,0,0,0)');
      ctx2.fillStyle = hg;
      ctx2.beginPath();
      ctx2.ellipse(cx, yF, L.wN * 2.6, Math.max(26, (L.yN - yF) * 0.16), 0, 0, Math.PI * 2);
      ctx2.fill();
      ctx2.restore();
    }

    /* ── 트랙 ── */
    function drawTrack(L, beatInfo, now) {
      var ctx2 = ctx, cx = L.cx;
      var nearHalf = L.wN, farHalf = L.wN / D;
      /* 바닥 */
      var g = ctx2.createLinearGradient(0, L.yF, 0, L.yN);
      g.addColorStop(0, 'rgba(26,36,78,.10)');
      g.addColorStop(0.55, 'rgba(18,28,64,.34)');
      g.addColorStop(1, 'rgba(10,18,44,.62)');
      ctx2.fillStyle = g;
      ctx2.beginPath();
      ctx2.moveTo(cx - farHalf, L.yF);
      ctx2.lineTo(cx + farHalf, L.yF);
      ctx2.lineTo(cx + nearHalf, L.yN);
      ctx2.lineTo(cx - nearHalf, L.yN);
      ctx2.closePath(); ctx2.fill();

      /* 중앙 세로 빛(무대 반사) */
      var cg = ctx2.createLinearGradient(0, L.yF, 0, L.yN);
      cg.addColorStop(0, 'rgba(120,170,255,.16)');
      cg.addColorStop(1, 'rgba(90,140,255,0)');
      ctx2.fillStyle = cg;
      ctx2.beginPath();
      ctx2.moveTo(cx - farHalf * 0.55, L.yF);
      ctx2.lineTo(cx + farHalf * 0.55, L.yF);
      ctx2.lineTo(cx + nearHalf * 0.62, L.yN);
      ctx2.lineTo(cx - nearHalf * 0.62, L.yN);
      ctx2.closePath(); ctx2.fill();

      /* 반짝이는 바닥 격자(깊이선) */
      ctx2.save();
      ctx2.strokeStyle = 'rgba(140,190,255,.10)';
      ctx2.lineWidth = 1;
      for (var k = 1; k < 10; k++) {
        var q = k / 10;
        var pr = proj(L, q);
        ctx2.beginPath();
        ctx2.moveTo(cx - pr.halfW, pr.y);
        ctx2.lineTo(cx + pr.halfW, pr.y);
        ctx2.stroke();
      }
      ctx2.restore();

      /* 레인 경계 */
      ctx2.save();
      for (var i = 0; i <= LANES; i++) {
        var fx = -1 + (2 * i / LANES);
        var nx = cx + fx * nearHalf, fx2 = cx + fx * farHalf;
        ctx2.strokeStyle = (i === 0 || i === LANES) ? 'rgba(160,220,255,.32)' : 'rgba(150,190,255,.13)';
        ctx2.lineWidth = (i === 0 || i === LANES) ? 1.6 : 1;
        ctx2.beginPath(); ctx2.moveTo(fx2, L.yF); ctx2.lineTo(nx, L.yN); ctx2.stroke();
      }
      ctx2.restore();

      /* 박자선 — 곡 박에 맞춰 흐르는 가로선 */
      if (beatInfo && beatInfo.bpm) {
        var beat = 60 / beatInfo.bpm;
        var look = beatInfo.lookAhead || 1.8;
        var k0 = Math.floor((now - 0.2) / beat);
        var k1 = Math.ceil((now + look) / beat);
        ctx2.save();
        for (var kb = k0; kb <= k1; kb++) {
          var tb = kb * beat + (beatInfo.phase || 0);
          var qb = (tb - now) / look;
          if (qb < -0.02 || qb > 1) continue;
          var pb = proj(L, qb);
          var bar = (kb % 4 === 0);
          ctx2.strokeStyle = bar ? 'rgba(170,220,255,.16)' : 'rgba(150,190,255,.06)';
          ctx2.lineWidth = bar ? 1.4 : 1;
          ctx2.beginPath();
          ctx2.moveTo(cx - pb.halfW, pb.y);
          ctx2.lineTo(cx + pb.halfW, pb.y);
          ctx2.stroke();
        }
        ctx2.restore();
      }

      /* 좌우 네온 레일 */
      ctx2.save();
      ctx2.globalCompositeOperation = 'lighter';
      var railG = ctx2.createLinearGradient(0, L.yF, 0, L.yN);
      railG.addColorStop(0, 'rgba(120,190,255,.12)');
      railG.addColorStop(1, 'rgba(150,230,255,.85)');
      ctx2.strokeStyle = railG;
      ctx2.lineWidth = 3;
      ctx2.beginPath();
      ctx2.moveTo(cx - farHalf, L.yF); ctx2.lineTo(cx - nearHalf, L.yN);
      ctx2.moveTo(cx + farHalf, L.yF); ctx2.lineTo(cx + nearHalf, L.yN);
      ctx2.stroke();
      ctx2.restore();
    }

    /* ── 판정선 ── */
    function drawJudgeLine(L) {
      var ctx2 = ctx, cx = L.cx;
      ctx2.save();
      var g = ctx2.createLinearGradient(cx - L.wN, 0, cx + L.wN, 0);
      g.addColorStop(0, 'rgba(90,209,255,.15)');
      g.addColorStop(.5, 'rgba(190,245,255,.95)');
      g.addColorStop(1, 'rgba(90,209,255,.15)');
      ctx2.shadowColor = 'rgba(120,230,255,.9)';
      ctx2.shadowBlur = 22;
      ctx2.fillStyle = g;
      ctx2.fillRect(cx - L.wN, L.yN - 2, L.wN * 2, 4.5);
      ctx2.restore();
    }

    /* ── 노트 ── */
    var COLOR = {
      tap: ['#3fb8ff', '#8fe4ff', '#0b4a80'],
      long: ['#25e59a', '#9dffd6', '#075c3f'],
      flick: ['#ff4f9e', '#ffa8cf', '#7a0b3c'],
      critical: ['#ffcf3d', '#fff2b8', '#8a5a00']
    };

    function noteShape(type) { return COLOR[type] || COLOR.tap; }

    function drawNote(L, n, q, opt) {
      if (!n) return;
      var ctx2 = ctx, cx = L.cx;
      var pr = proj(L, q);
      var laneW = 2 * pr.halfW / LANES;
      var h = Math.max(7, Math.min(laneW * 0.66, 30));
      var w = Math.max(9, n.w * laneW);
      var x = cx + (n.lane + n.w / 2 - LANES / 2) * laneW - w / 2;
      var col = noteShape(n.type);
      var fade = opt && opt.fade != null ? opt.fade : 1;
      if (fade <= 0.01) return;
      ctx2.save();
      ctx2.globalAlpha = fade;

      /* 몸통 */
      var g = ctx2.createLinearGradient(x, pr.y - h / 2, x, pr.y + h / 2);
      g.addColorStop(0, col[0]);
      g.addColorStop(0.55, col[1]);
      g.addColorStop(1, col[0]);
      ctx2.shadowColor = rgba(col[0], 0.85);
      ctx2.shadowBlur = n.type === 'critical' ? 26 : 16;
      ctx2.fillStyle = g;
      rr(ctx2, x + 1, pr.y - h / 2, w - 2, h, h * 0.42);
      ctx2.fill();
      ctx2.shadowBlur = 0;
      /* 윗면 하이라이트 */
      ctx2.globalAlpha = fade * 0.55;
      ctx2.fillStyle = 'rgba(255,255,255,.75)';
      rr(ctx2, x + w * 0.10, pr.y - h / 2 + 1.5, w * 0.8, Math.max(1.4, h * 0.16), h * 0.1);
      ctx2.fill();
      ctx2.globalAlpha = fade;

      /* 종류 표시 */
      if (n.type === 'critical') {
        ctx2.fillStyle = '#5a3a00';
        ctx2.font = 'bold ' + Math.round(h * 0.9) + 'px system-ui,sans-serif';
        ctx2.textAlign = 'center'; ctx2.textBaseline = 'middle';
        ctx2.globalAlpha = fade * 0.85;
        ctx2.fillText('★', x + w / 2, pr.y + 0.5);
      } else if (n.type === 'flick') {
        ctx2.globalAlpha = fade * 0.9;
        ctx2.strokeStyle = '#4a0624';
        ctx2.fillStyle = '#4a0624';
        var ax = x + w / 2, ay = pr.y;
        var dir = n.dir === 'left' ? -1 : 1;
        var s2 = Math.max(4, h * 0.30);
        ctx2.beginPath();
        ctx2.moveTo(ax + dir * s2, ay);
        ctx2.lineTo(ax - dir * s2 * 0.55, ay - s2 * 0.65);
        ctx2.lineTo(ax - dir * s2 * 0.20, ay);
        ctx2.lineTo(ax - dir * s2 * 0.55, ay + s2 * 0.65);
        ctx2.closePath(); ctx2.fill();
        /* 잔상 화살표 */
        ctx2.globalAlpha = fade * 0.35;
        ctx2.beginPath();
        ctx2.moveTo(ax + dir * s2 * 1.9, ay);
        ctx2.lineTo(ax + dir * s2 * 0.9, ay - s2 * 0.5);
        ctx2.lineTo(ax + dir * s2 * 0.9, ay + s2 * 0.5);
        ctx2.closePath(); ctx2.fill();
      }
      ctx2.restore();
    }

    function drawLong(L, n, now, look, state, sync) {
      var t0 = n.t + sync, t1 = (n.to || n.t) + sync;
      var q0 = (t0 - now) / look, q1 = (t1 - now) / look;
      if (q1 < -0.05 || q0 > 1.02) return;
      var ctx2 = ctx, cx = L.cx;
      var qa = Math.max(q0, -0.04), qb = Math.min(q1, 1.0);
      if (qb <= qa) return;
      var steps = 14;
      var left = [], right = [];
      var endLane = (n.endLane != null ? n.endLane : n.lane);
      for (var i = 0; i <= steps; i++) {
        var f = i / steps;
        var q = lerp(qa, qb, f);
        var tt = now + q * look;
        var prog = (t1 > t0) ? clamp((tt - t0) / (t1 - t0), 0, 1) : 0;
        var laneNow = lerp(n.lane, endLane, prog);
        var pr = proj(L, q);
        var laneW = 2 * pr.halfW / LANES;
        var xL = cx + (laneNow - LANES / 2) * laneW;
        left.push([xL + laneW * 0.16, pr.y]);
        right.push([xL + n.w * laneW - laneW * 0.16, pr.y]);
      }
      var col = COLOR.long;
      ctx2.save();
      ctx2.beginPath();
      ctx2.moveTo(left[0][0], left[0][1]);
      for (i = 1; i < left.length; i++) ctx2.lineTo(left[i][0], left[i][1]);
      for (i = right.length - 1; i >= 0; i--) ctx2.lineTo(right[i][0], right[i][1]);
      ctx2.closePath();
      var gr = ctx2.createLinearGradient(0, L.yF, 0, L.yN);
      gr.addColorStop(0, 'rgba(37,229,154,.22)');
      gr.addColorStop(1, 'rgba(120,255,205,.62)');
      ctx2.fillStyle = gr;
      ctx2.fill();
      ctx2.strokeStyle = 'rgba(170,255,225,.85)';
      ctx2.lineWidth = 1.6;
      ctx2.stroke();
      /* 머리·꼬리 캡 */
      var headQ = Math.max(q0, 0);
      if (q0 >= -0.05) drawNote(L, { type: 'tap', lane: n.lane, w: n.w }, Math.max(q0, 0), {});
      ctx2.restore();
    }

    /* ── 효과 ── */
    R.effects = [];
    R.addHit = function (lane, w, judge, xLane) {
      R.effects.push({ kind: 'hit', lane: lane, w: w, judge: judge, t0: performance.now() / 1000 });
      if (R.effects.length > 90) R.effects.splice(0, R.effects.length - 90);
    };
    R.addMiss = function (lane, w) {
      R.effects.push({ kind: 'miss', lane: lane, w: w, t0: performance.now() / 1000 });
    };
    R.clearFx = function () { R.effects.length = 0; };

    function drawFx(L) {
      var ctx2 = ctx, now = performance.now() / 1000;
      var keep = [];
      for (var i = 0; i < R.effects.length; i++) {
        var e = R.effects[i];
        var age = now - e.t0;
        if (age > 0.5) continue;
        keep.push(e);
        var p = age / 0.5;
        var laneW = 2 * L.wN / LANES;
        var x = L.cx + (e.lane - LANES / 2) * laneW;
        var w = e.w * laneW;
        ctx2.save();
        ctx2.globalAlpha = (1 - p) * 0.85;
        var col = e.kind === 'miss' ? 'rgba(255,110,110,' : (e.judge === 'perfect' ? 'rgba(255,224,122,' : e.judge === 'great' ? 'rgba(124,231,255,' : 'rgba(159,240,200,');
        ctx2.strokeStyle = col + (1 - p) + ')';
        ctx2.lineWidth = 2.5;
        var grow = p * 16;
        rr(ctx2, x + 1 - grow, L.yN - 7 - grow * 0.5, w - 2 + grow * 2, 14 + grow, 7 + grow * 0.5);
        ctx2.stroke();
        if (e.judge === 'perfect' || e.kind === 'miss') {
          ctx2.globalAlpha = (1 - p) * 0.5;
          ctx2.fillStyle = col + '0.5)';
          rr(ctx2, x, L.yN - 3, w, 6, 3);
          ctx2.fill();
        }
        ctx2.restore();
      }
      R.effects = keep;
    }

    /* ── 프레임 ── */
    R.draw = function (o) {
      if (!R.W || !R.H) R.resize();
      var L = layout();
      var now = o.now || 0;
      drawBg(L, now);
      drawTrack(L, { bpm: o.bpm, phase: o.phase, lookAhead: o.lookAhead }, now);
      drawJudgeLine(L);

      var notes = o.notes || [];
      var look = o.lookAhead || 1.8;
      var sync = o.sync || 0;
      var state = o.state;
      var i, n, q;

      /* 롱 노트 띠 먼저 */
      for (i = notes.length - 1; i >= 0; i--) {
        n = notes[i];
        if (n.type !== 'long') continue;
        if (state && state[i] === 2 && (n.to + sync) < now) continue;
        drawLong(L, n, now, look, state, sync);
      }
      /* 일반 노트 — 먼 것부터 */
      for (i = notes.length - 1; i >= 0; i--) {
        n = notes[i];
        if (n.type === 'long') continue;
        if (state && state[i] === 2) continue;
        q = (n.t + sync - now) / look;
        if (q < -0.16 || q > 1.0) continue;
        var fade = q < 0 ? 1 + q / 0.16 : 1;
        drawNote(L, n, Math.max(q, 0), { fade: fade });
      }
      drawFx(L);

      /* 레인 눌림 표시 */
      if (o.pressed && o.pressed.length) {
        ctx2Lanes(o.pressed);
      }
      /* MISS 화면 가장자리 */
      if (o.damage && o.damage > 0) {
        var ctx2 = ctx;
        ctx2.save();
        ctx2.globalAlpha = Math.min(0.5, o.damage * 0.5);
        var vg = ctx2.createRadialGradient(L.cx, L.H / 2, L.H * 0.3, L.cx, L.H / 2, L.H * 0.75);
        vg.addColorStop(0, 'rgba(255,0,0,0)');
        vg.addColorStop(1, 'rgba(255,40,40,.85)');
        ctx2.fillStyle = vg;
        ctx2.fillRect(0, 0, L.W, L.H);
        ctx2.restore();
      }
    };

    function ctx2Lanes(pressed) {
      var ctx2 = ctx, L = layout();
      var laneW = 2 * L.wN / LANES;
      ctx2.save();
      ctx2.globalCompositeOperation = 'lighter';
      for (var i = 0; i < pressed.length; i++) {
        var lane = pressed[i];
        if (lane == null || lane < 0 || lane >= LANES) continue;
        var x = L.cx + (lane - LANES / 2) * laneW;
        var g = ctx2.createLinearGradient(0, L.yN - L.H * 0.2, 0, L.yN);
        g.addColorStop(0, 'rgba(120,220,255,0)');
        g.addColorStop(1, 'rgba(120,220,255,.30)');
        ctx2.fillStyle = g;
        ctx2.fillRect(x + 1, L.yN - L.H * 0.2, laneW - 2, L.H * 0.2);
      }
      ctx2.restore();
    }

    R.resize();
    return R;
  }

  root.RHYTHM_RENDER = { create: Renderer };
})(window);
