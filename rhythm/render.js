/* =============================================================================
   한판 리듬 — 3D 원근 트랙 그리기 (render.js)
   -----------------------------------------------------------------------------
   위에서 아래로 펼쳐지는 사다리꼴 12레인 트랙. 노트는 '지금으로부터 남은 시간'을
   원근 투영해 그린다(가까울수록 넓고 아래, 멀수록 좁고 위).
   노트 종류별 모양
     · tap      딥 시안→일렉트릭 블루 네온 글래스 캡슐(메탈릭 상단 하이라이트·얇은 림)
     · long     민트 오로라 리본(중심 코어 빛 + 부드러운 엣지 글로우·머리/꼬리 캡·홀드 맥동)
     · flick    딥 마젠타 캡슐 + 안쪽을 꽉 채우는 순백 화살표(짧은 기둥+큰 삼각촉, 좌/우)
     · critical 샴페인 골드 캡슐 + 골드 더블 베벨·4각 별·양 끝 다이아몬드 글린트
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
  /* 색 섞기·투명도 — 스킬 색과 판정 바 색을 섞어 쓴다 */
  function hex2rgb(h) {
    h = String(h).replace('#', '');
    if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
    var n = parseInt(h, 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  function mixHex(a, b, t) {
    var A = hex2rgb(a), B = hex2rgb(b);
    return 'rgb(' + Math.round(lerp(A[0], B[0], t)) + ',' +
      Math.round(lerp(A[1], B[1], t)) + ',' + Math.round(lerp(A[2], B[2], t)) + ')';
  }
  /* '#ff3ea5' 도 'rgb(1,2,3)' 도 같은 함수로 투명도를 준다 */
  function fade(col, a) {
    a = Math.round(Math.max(0, Math.min(1, a)) * 1000) / 1000;
    if (col.charAt(0) === '#') return rgba(col, a);
    var m = /^rgba?\(([^)]+)\)$/.exec(col);
    if (!m) return col;
    var p = m[1].split(',');
    return 'rgba(' + p[0] + ',' + p[1] + ',' + p[2] + ',' + a + ')';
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
    var D = 5;                       /* 먼 쪽 폭 = 가까운 쪽의 1/D */

    R.resize = function () {
      var w = canvas.clientWidth || (window.innerWidth || 0);
      var h = canvas.clientHeight || (window.innerHeight || 0);
      if (!w || !h) return;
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

    /* 화면 배치
       · 가로모드(W > H) — 판정선은 화면 위에서 82%(아래에서 18%). 트랙 바닥 폭 = 화면 폭의 94%.
       · 엄지 세로모드(W < H) — 판정선을 80%로 조금 올리고 아래 터치 패드를 넉넉히(H의 19% 이상).
         2026-12-23 정석호 님 요청 — 판정선(게임존) 폭을 화면 좌우 끝까지 꽉 차게(97%, 양옆 1.5% 여백).
         판정선 아래 터치 패드는 그 폭에서 화면 끝(99.5%)까지 살짝 벌어지며 이어진다.
         판정 바 두께도 엄지 세로만 슬림하게(기존 0.078H → 0.036H, 약 46%). 가로는 그대로(0.092H).
       노트·판정선 좌표는 어느 모드에서도 't == now 이면 노트 중심 = 판정선' 으로 같다. */
    var HIT_Y = 0.82;
    var BOTTOM_FILL = 0.94;
    var PORTRAIT_FILL = 0.97;        /* 엄지 세로 판정선 폭 = 화면의 97% */
    var PORTRAIT_PAD_FILL = 0.995;   /* 그 아래 터치 패드 끝 = 화면의 99.5% */
    function layout() {
      var W = R.W, H = R.H;
      var wide = W > H * 1.15;
      var portrait = !wide && H > W * 1.05;
      var topPad, padMin, yF;
      if (portrait) {
        topPad = Math.max(46, H * 0.07);
        padMin = Math.max(132, H * 0.19);
        yF = Math.max(topPad + 30, H * 0.23);
      } else {
        topPad = wide ? 38 : Math.max(64, H * 0.115);
        padMin = wide ? Math.max(44, H * 0.105) : Math.max(96, H * 0.155);
        yF = wide ? Math.max(topPad + 54, H * 0.235)
                  : Math.max(topPad + 36, H * 0.325);
      }
      var yN = Math.min(H - padMin, H * (portrait ? 0.80 : HIT_Y));   /* 판정선(판정 바 가운데) */
      var yB = H;                                       /* 레일·터치 영역 끝 */
      /* 판정 바 두께 — 가운데(yN)가 판정 기준이라 두께가 판정 시각을 바꾸지 않는다.
         엄지 세로는 슬림하게(약 46%), 가로는 '지금이 적당했다'는 2026-12-23 정정대로 그대로 둔다. */
      var barH = portrait ? clamp(H * 0.036, 16, 40) : clamp(H * 0.092, 30, 72);
      var wN, halfPad;
      if (portrait) {
        wN = W * PORTRAIT_FILL / 2;                     /* 판정선 반 폭 = 48.5% W */
        halfPad = W * PORTRAIT_PAD_FILL / 2;            /* 패드 끝 반 폭 = 49.75% W */
      } else {
        /* 바닥 폭을 화면의 94%로 잡고, 소실점 원근으로 판정선 폭을 역산 */
        var sf = 1 + (yB - yN) * (1 - 1 / D) / Math.max(1, yN - yF);
        wN = Math.min(W * BOTTOM_FILL / 2 / sf, W * 0.42);
        halfPad = wN * sf;
      }
      return { W: W, H: H, cx: W / 2, yN: yN, yB: yB, yF: yF, wN: wN, halfPad: halfPad, barH: barH,
               topPad: topPad, wide: wide, portrait: portrait };
    }

    function proj(L, q) {
      q = Math.max(0, q);
      var zz = 1 + q * (D - 1);
      var s = 1 / zz;
      var y = L.yN - (L.yN - L.yF) * ((1 - s) / (1 - 1 / D));
      return { y: y, s: s, halfW: L.wN * s };
    }

    /* y 높이에서의 사다리꼴 반 폭 — 레일은 소실점을 향하는 직선이라
       판정선 아래(터치 패드)도 같은 식으로 이어진다. */
    /* 앨범 자켓 자리 — 세로(엄지) 모드에서는 트랙 위 가운데(상단 HUD 아래).
       2026-12-25 — 가로모드에서는 레일 소실점 위(화면 가운데) 시야를 비우려고 캔버스 자켓을
       그리지 않는다(자리 없음 s:0). 표지는 상단 HUD 오른쪽 썸네일(#hudCover, DOM)이 대신한다. */
    function jacketRect(L) {
      if (L.wide) return { x: L.cx, y: L.topPad, s: 0 };
      var js = Math.max(72, Math.min(L.W * (L.portrait ? 0.30 : 0.295), (L.yF - L.topPad) * 0.94, 146));
      return { x: L.cx - js / 2, y: L.topPad + (L.yF - L.topPad - js) * 0.5, s: js };
    }

    function sAt(L, y) {
      if (y <= L.yN) return 1 - (L.yN - y) * (1 - 1 / D) / Math.max(1, L.yN - L.yF);
      /* 판정선 아래 터치 패드 — 판정선 폭(yN)에서 패드 끝 폭(yB)으로 곧게 이어진다.
         가로모드는 halfPad = wN * sf 라 예전 원근 연장과 같은 값(모양 그대로)이다. */
      var t = clamp((y - L.yN) / Math.max(1, L.yB - L.yN), 0, 1);
      return lerp(1, L.halfPad / Math.max(1e-6, L.wN), t);
    }
    function halfAt(L, y) { return L.wN * Math.max(0.02, sAt(L, y)); }
    function laneEdges(L, lane, y) {
      var h = halfAt(L, y), laneW = 2 * h / LANES;
      return { l: L.cx - h + lane * laneW, r: L.cx - h + (lane + 1) * laneW };
    }

    R.project = function (q) { return proj(layout(), q); };
    /* 시험·검증용 — q(남은 시간 비율)에서 노트 중심 y */
    R.noteBox = function (n, q) { return noteBox(layout(), n, q || 0); };
    R.noteCenterY = function (n, q) { return noteBox(layout(), n, q || 0).cy; };

    /* 화면 좌표 → 레인. 손가락이 판정선 위든 아래(터치 패드)든
       그 높이의 사다리꼴 폭으로 역투영해 정확한 레인을 찾는다. */
    R.laneAt = function (x, y) {
      var L = layout();
      var yy = clamp(y == null ? L.yN : y, L.yF, L.yB);
      var h = halfAt(L, yy);
      var t = (x - (L.cx - h)) / (2 * h / LANES);
      return clamp(Math.floor(t), 0, LANES - 1);
    };
    /* 화면 좌표 → 레인(소수). 손가락 보정(hitAt)이 좌우 거리를 재는 데 쓴다. */
    R.laneAtFloat = function (x, y) {
      var L = layout();
      var yy = clamp(y == null ? L.yN : y, L.yF, L.yB);
      var h = halfAt(L, yy);
      var t = (x - (L.cx - h)) / (2 * h / LANES);
      return clamp(t, 0, LANES - 0.001);
    };
    /* 레인 가운데 x — 시험·표시용 */
    R.laneX = function (lane, y) {
      var L = layout();
      var yy = clamp(y == null ? L.yN : y, L.yF, L.yB);
      var h = halfAt(L, yy), laneW = 2 * h / LANES;
      return L.cx - h + (clamp(lane, 0, LANES - 1) + 0.5) * laneW;
    };
    R.geom = function () {
      var L = layout();
      var jr = jacketRect(L);
      return {
        W: L.W, H: L.H, cx: L.cx, yF: L.yF, yN: L.yN, yB: L.yB, portrait: !!L.portrait,
        wN: L.wN, halfB: halfAt(L, L.yB), laneW: 2 * L.wN / LANES, hitRatio: L.yN / L.H,
        barH: L.barH, barTop: L.yN - L.barH * 0.5, barBottom: L.yN + L.barH * 0.5,
        barW: L.wN * 2, cutIn: skillBandRect(L),
        jacketTop: jr.y, jacketBottom: jr.y + jr.s, jacketSize: jr.s
      };
    };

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

      /* 중앙 앨범 자켓(무대) — 세로(엄지)만. 가로모드는 js===0 이라 자켓 없이 지평선 조명만 그린다 */
      var jr = jacketRect(L);
      var js = jr.s, jx = jr.x, jy = jr.y;
      ctx2.save();
      if (js > 0) {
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
      var padHalf = halfAt(L, L.yB);
      /* 바닥 — 판정선 아래 터치 패드까지 이어지는 사다리꼴 */
      var g = ctx2.createLinearGradient(0, L.yF, 0, L.yB);
      g.addColorStop(0, 'rgba(26,36,78,.10)');
      g.addColorStop(0.45, 'rgba(18,28,64,.32)');
      g.addColorStop(0.72, 'rgba(14,22,52,.46)');
      g.addColorStop(1, 'rgba(8,14,34,.74)');
      ctx2.fillStyle = g;
      ctx2.beginPath();
      ctx2.moveTo(cx - farHalf, L.yF);
      ctx2.lineTo(cx + farHalf, L.yF);
      ctx2.lineTo(cx + nearHalf, L.yN);       /* 판정선에서 꺾여 — 아래는 패드 폭으로 이어진다 */
      ctx2.lineTo(cx + padHalf, L.yB);
      ctx2.lineTo(cx - padHalf, L.yB);
      ctx2.lineTo(cx - nearHalf, L.yN);
      ctx2.closePath(); ctx2.fill();

      /* 중앙 세로 빛(무대 반사) */
      var cg = ctx2.createLinearGradient(0, L.yF, 0, L.yB);
      cg.addColorStop(0, 'rgba(120,170,255,.16)');
      cg.addColorStop(0.6, 'rgba(110,160,255,.06)');
      cg.addColorStop(1, 'rgba(90,140,255,0)');
      ctx2.fillStyle = cg;
      ctx2.beginPath();
      ctx2.moveTo(cx - farHalf * 0.55, L.yF);
      ctx2.lineTo(cx + farHalf * 0.55, L.yF);
      ctx2.lineTo(cx + nearHalf * 0.55, L.yN);
      ctx2.lineTo(cx + padHalf * 0.62, L.yB);
      ctx2.lineTo(cx - padHalf * 0.62, L.yB);
      ctx2.lineTo(cx - nearHalf * 0.55, L.yN);
      ctx2.closePath(); ctx2.fill();

      /* 터치 패드(판정선 아래) — 손가락이 닿는 자리 */
      var pg = ctx2.createLinearGradient(0, L.yN, 0, L.yB);
      pg.addColorStop(0, 'rgba(34,58,120,.34)');
      pg.addColorStop(0.35, 'rgba(18,30,70,.30)');
      pg.addColorStop(1, 'rgba(6,10,26,.62)');
      ctx2.fillStyle = pg;
      ctx2.beginPath();
      ctx2.moveTo(cx - nearHalf, L.yN);
      ctx2.lineTo(cx + nearHalf, L.yN);
      ctx2.lineTo(cx + padHalf, L.yB);
      ctx2.lineTo(cx - padHalf, L.yB);
      ctx2.closePath(); ctx2.fill();

      /* 패드의 레인 칸 — 어느 칸을 누르는지 보이게 */
      for (var li = 0; li < LANES; li++) {
        var a = laneEdges(L, li, L.yN + 3);
        var b = laneEdges(L, li, L.yB - 3);
        ctx2.beginPath();
        ctx2.moveTo(a.l + 1.5, L.yN + 3);
        ctx2.lineTo(a.r - 1.5, L.yN + 3);
        ctx2.lineTo(b.r - 1.5, L.yB - 3);
        ctx2.lineTo(b.l + 1.5, L.yB - 3);
        ctx2.closePath();
        ctx2.fillStyle = 'rgba(150,200,255,.05)';
        ctx2.fill();
        ctx2.strokeStyle = 'rgba(150,200,255,.13)';
        ctx2.lineWidth = 1;
        ctx2.stroke();
      }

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

      /* 레인 경계 — 지평선에서 판정선, 그리고 화면 바닥까지 */
      ctx2.save();
      for (var i = 0; i <= LANES; i++) {
        var fx = -1 + (2 * i / LANES);
        var nx = cx + fx * nearHalf, nxB = cx + fx * padHalf, fx2 = cx + fx * farHalf;
        var edge = (i === 0 || i === LANES);
        ctx2.strokeStyle = edge ? 'rgba(160,220,255,.32)' : 'rgba(150,190,255,.13)';
        ctx2.lineWidth = edge ? 1.6 : 1;
        ctx2.beginPath(); ctx2.moveTo(fx2, L.yF); ctx2.lineTo(nx, L.yN); ctx2.stroke();
        ctx2.strokeStyle = edge ? 'rgba(160,220,255,.20)' : 'rgba(150,190,255,.09)';
        ctx2.lineWidth = edge ? 1.4 : 1;
        ctx2.beginPath(); ctx2.moveTo(nx, L.yN); ctx2.lineTo(nxB, L.yB); ctx2.stroke();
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

      /* 좌우 네온 레일 — 판정선까지 밝게, 그 아래는 은은하게 이어짐 */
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
      ctx2.strokeStyle = 'rgba(140,215,255,.34)';
      ctx2.lineWidth = 2;
      ctx2.beginPath();
      ctx2.moveTo(cx - nearHalf, L.yN); ctx2.lineTo(cx - padHalf, L.yB);
      ctx2.moveTo(cx + nearHalf, L.yN); ctx2.lineTo(cx + padHalf, L.yB);
      ctx2.stroke();
      ctx2.restore();

      /* 패드 아래 끝 — 화면 바닥으로 살짝만 사라짐 */
      var fadeH = Math.max(10, L.H * 0.018);
      var fade = ctx2.createLinearGradient(0, L.yB - fadeH, 0, L.yB);
      fade.addColorStop(0, 'rgba(4,6,14,0)');
      fade.addColorStop(1, 'rgba(4,6,14,.45)');
      ctx2.fillStyle = fade;
      ctx2.fillRect(cx - padHalf - 2, L.yB - fadeH, padHalf * 2 + 4, fadeH);
    }

    /* ── 판정 바(터치선) ───────────────────────────────────────────────────
       프로세카처럼 얇은 실선 하나가 아니라, 레인 칸 경계가 또렷한 **굵은 띠**로 그린다.
       가운데(yN = 가로 82% · 세로 80%)가 판정 기준 그대로다 — q=0 이면 노트 중심이 yN.
       2026-12-16 — 분홍 네온 띠가 눈에 너무 튄다는 요청으로 **바 안쪽은 어두운 네이비/
       블랙**으로 누르고, **위·아래 테두리와 12칸 세로 경계선만 은은하게 빛나는**
       네온 테두리로 그린다. 누른 칸·막 친 칸만 순간적으로 빛난다. */
    var BAR = {
      line: '#8fe6ff',      /* 테두리 네온(시안) */
      core: '#f2fdff',      /* 테두리 하얀 심 */
      ink: '#070b18',       /* 바 안쪽 어두운 바탕 */
      ink2: '#0c1428',
      ink3: '#131d38'
    };

    function barGeom(L) {
      var h = L.barH, w = L.wN * 2;
      return { x: L.cx - L.wN, w: w, y: L.yN - h * 0.5, h: h, cy: L.yN };
    }
    R.bar = function () { var L = layout(), b = barGeom(L); return { x: b.x, y: b.y, w: b.w, h: b.h, cy: b.cy, laneW: b.w / LANES }; };

    function drawJudgeLine(L, now, pressed, sk) {
      var ctx2 = ctx, cx = L.cx;
      var b = barGeom(L);
      var h = b.h, laneW = b.w / LANES;
      var pulse = 0.5 + 0.5 * Math.sin(now * 1.9);
      var skc = sk ? sk.s.color : null;
      var line = skc ? mixHex(BAR.line, skc, 0.42) : BAR.line;
      var core = skc ? mixHex(BAR.core, skc, 0.22) : BAR.core;
      var edgeK = 0.62 + pulse * 0.16 + (sk ? 0.16 : 0) + (R.fever ? 0.08 : 0);
      var rad = Math.min(h * 0.42, 15);

      /* ① 바 주변을 살짝 어둡게 — 밝은 트랙 위에서도 띠가 도드라지고 눈부심이 없다 */
      ctx2.save();
      ctx2.shadowColor = 'rgba(0,0,0,.68)';
      ctx2.shadowBlur = Math.max(10, h * 0.55);
      ctx2.fillStyle = 'rgba(2,4,10,.72)';
      rr(ctx2, b.x, b.y, b.w, h, rad);
      ctx2.fill();
      ctx2.restore();

      /* ② 바 몸통 — 어두운 반투명 네이비(안쪽 면) */
      ctx2.save();
      var body = ctx2.createLinearGradient(0, b.y, 0, b.y + h);
      body.addColorStop(0, fade(BAR.ink3, 0.92));
      body.addColorStop(0.18, fade(BAR.ink2, 0.90));
      body.addColorStop(0.52, fade(BAR.ink, 0.94));
      body.addColorStop(0.88, fade(BAR.ink2, 0.92));
      body.addColorStop(1, fade(BAR.ink3, 0.86));
      rr(ctx2, b.x, b.y, b.w, h, rad);
      ctx2.fillStyle = body;
      ctx2.fill();
      /* 가운데(판정 순간)만 아주 옅은 한 줄 — 시간 읽기용 */
      var cg0 = ctx2.createLinearGradient(0, b.cy - h * 0.12, 0, b.cy + h * 0.12);
      cg0.addColorStop(0, fade(line, 0));
      cg0.addColorStop(0.5, fade(line, 0.10 + 0.04 * pulse));
      cg0.addColorStop(1, fade(line, 0));
      ctx2.fillStyle = cg0;
      ctx2.fillRect(b.x + 1, b.cy - h * 0.12, b.w - 2, h * 0.24);
      ctx2.restore();

      /* ③ 레인 칸 — 누른 칸·막 친 칸만 순간적으로 빛난다 */
      for (var i = 0; i < LANES; i++) {
        var onLane = pressed && pressed.indexOf(i) >= 0;
        var hitAge = now - (R.laneHit[i] == null ? -9 : R.laneHit[i]);
        var hitK = hitAge >= 0 && hitAge < 0.46 ? 1 - hitAge / 0.46 : 0;
        if (!onLane && hitK <= 0.01) continue;
        var glowK = Math.max(onLane ? 1 : 0, hitK);
        var x0 = b.x + i * laneW;
        ctx2.save();
        ctx2.globalCompositeOperation = 'lighter';
        var cg = ctx2.createLinearGradient(0, b.y, 0, b.y + h);
        cg.addColorStop(0, fade(core, 0.10 + 0.42 * glowK));
        cg.addColorStop(0.5, fade(line, 0.08 + 0.34 * glowK));
        cg.addColorStop(1, fade(line, 0.04 + 0.22 * glowK));
        ctx2.fillStyle = cg;
        rr(ctx2, x0 + 1.5, b.y + 1.5, laneW - 3, h - 3, Math.min(6, h * 0.22));
        ctx2.fill();
        ctx2.restore();
      }

      /* ④ 12칸 세로 경계선 — 은은한 네온 테두리(누른 칸은 더 밝게) */
      ctx2.save();
      ctx2.shadowColor = fade(line, 0.85);
      ctx2.shadowBlur = Math.max(4, h * 0.20);
      ctx2.lineWidth = Math.max(1, h * 0.030);
      for (var g2 = 0; g2 <= LANES; g2++) {
        var gx = b.x + g2 * laneW;
        var outer = (g2 === 0 || g2 === LANES);
        var near = 0;
        if (pressed) {
          for (var pi = 0; pi < pressed.length; pi++) {
            var pl = pressed[pi];
            if (pl === g2 - 1 || pl === g2) near = 1;
          }
        }
        if (!outer) {
          var la = Math.max(now - (R.laneHit[g2 - 1] == null ? -9 : R.laneHit[g2 - 1]), now - (R.laneHit[g2] == null ? -9 : R.laneHit[g2]));
          if (la >= 0 && la < 0.46) near = Math.max(near, 1 - la / 0.46);
        }
        ctx2.strokeStyle = fade(line, clamp(edgeK * (outer ? 1 : 0.62) + near * 0.38, 0, 1));
        ctx2.beginPath();
        ctx2.moveTo(gx, b.y + (outer ? 0 : h * 0.08));
        ctx2.lineTo(gx, b.y + h - (outer ? 0 : h * 0.08));
        ctx2.stroke();
      }
      ctx2.restore();

      /* ⑤ 위·아래 테두리 — 이 띠에서 가장 밝은 부분(하얀 심 + 네온 번짐) */
      ctx2.save();
      var tTh = Math.max(1.6, h * 0.072);
      ctx2.shadowColor = fade(line, 1);
      ctx2.shadowBlur = Math.max(8, h * 0.34) + pulse * 4;
      ctx2.fillStyle = fade(line, clamp(0.50 + pulse * 0.16 + (sk ? 0.12 : 0), 0, 1));
      rr(ctx2, b.x - 0.5, b.y - tTh * 0.5, b.w + 1, tTh, tTh * 0.5);
      ctx2.fill();
      ctx2.fillStyle = fade(line, clamp(0.42 + pulse * 0.14 + (sk ? 0.10 : 0), 0, 1));
      rr(ctx2, b.x - 0.5, b.y + h - tTh * 0.5, b.w + 1, tTh, tTh * 0.5);
      ctx2.fill();
      /* 하얀 심 — 테두리 선명도 */
      ctx2.shadowBlur = 0;
      ctx2.fillStyle = fade(core, 0.86);
      rr(ctx2, b.x, b.y, b.w, Math.max(1, tTh * 0.42), 1);
      ctx2.fill();
      ctx2.fillStyle = fade(core, 0.70);
      rr(ctx2, b.x, b.y + h - Math.max(1, tTh * 0.42), b.w, Math.max(1, tTh * 0.42), 1);
      ctx2.fill();
      ctx2.restore();

      /* ⑥ 흐르는 광택 — 아주 은은하게(눈부심 없이 살아 있는 느낌만) */
      ctx2.save();
      ctx2.beginPath();
      rr(ctx2, b.x, b.y, b.w, h, rad);
      ctx2.clip();
      ctx2.globalCompositeOperation = 'lighter';
      var sw = b.w * 0.22;
      var sx = b.x - sw + ((now * 0.30) % 1.35) * (b.w + sw);
      var sh = ctx2.createLinearGradient(sx, 0, sx + sw, 0);
      sh.addColorStop(0, fade(line, 0));
      sh.addColorStop(0.5, fade(line, 0.07));
      sh.addColorStop(1, fade(line, 0));
      ctx2.fillStyle = sh;
      ctx2.fillRect(b.x, b.y, b.w, h);
      ctx2.restore();
    }

    /* ── 노트 ── */
    var COLOR = {
      tap: ['#35b4ff', '#d2f5ff', '#0a3d84'],
      long: ['#25e59a', '#c8ffe6', '#075c3f'],
      flick: ['#ff4f9e', '#ffc2e2', '#4a0729'],
      critical: ['#ffcf3d', '#fff6d0', '#8a5a00']
    };

    function noteShape(type) { return COLOR[type] || COLOR.tap; }

    /* 노트 하나의 화면 상자 — 타격 중심(cy)이 곧 노트 몸통의 한가운데다.
       q = 0(노트 시각 == 지금)이면 proj 의 y 가 판정선(yN)과 정확히 같으므로
       't === now 일 때 노트 중심이 판정선에 닿는다'가 좌표로 보장된다. */
    function noteBox(L, n, q) {
      var pr = proj(L, Math.max(0, q));
      var laneW = 2 * pr.halfW / LANES;
      /* 엄지 세로는 레인이 좁아 세로로 조금 높게 — 폭은 언제나 2칸 그대로 */
      var h = Math.max(7, Math.min(laneW * (L.portrait ? 1.05 : 0.80), 42));
      /* 2칸 고정 너비 — 노트 상자는 언제나 두 레인 폭(2 * laneW)과 정확히 같다 */
      var w = Math.max(3, laneW * 2);
      var x = L.cx + (n.lane + 1 - LANES / 2) * laneW - w / 2;
      return { x: x, y: pr.y, cy: pr.y, w: w, h: h, laneW: laneW, halfW: pr.halfW };
    }

    function drawNote(L, n, q, opt) {
      if (!n) return;
      var ctx2 = ctx;
      var box = noteBox(L, n, q);
      var cy = box.y, laneW = box.laneW, h = box.h, w = box.w, x = box.x;
      var type = n.type || 'tap';
      var col = (opt && opt.pal) ? opt.pal : noteShape(type);
      var fadeK = opt && opt.fade != null ? opt.fade : 1;
      if (fadeK <= 0.01) return;
      var tail = !!(opt && opt.tail);
      var held = !!(opt && opt.held);
      if (tail) h = Math.max(5, h * 0.58);       /* 롱노트 꼬리 — 머리보다 낮고 둥근 끝 캡 */
      /* 2026-12-25 정석호 님 "내려오는 막대 디자인 깔삼하게 업해줘" —
         모던 아케이드/네온 글래스: 매끈한 캡슐 + 깊은 세로 그라데이션 + 유리 리플렉션 +
         상단 메탈릭 엣지 하이라이트 + 얇은 외곽 림. 판정선에 가까울수록 반짝임이 살아난다.
         타입 구분 — 일반 딥 시안→일렉트릭 블루 · 크리티컬 샴페인 골드 · 플릭 딥 마젠타 · 롱 민트.
         (2칸 고정 너비 · 플릭은 막대 안 순백 화살표 그대로) */
      var pad = Math.max(1.3, Math.min(4, w * 0.07));
      var bx = x + pad, bw = w - pad * 2;
      var rad = Math.min(h * 0.46, bw * 0.46);
      var flick = type === 'flick';
      var crit = type === 'critical';
      var dir = n.dir === 'left' ? -1 : 1;
      var cx0 = bx + bw / 2, cyT = cy - h / 2, cyB = cy + h / 2;
      var nowS = performance.now() / 1000;
      /* 판정선에 가까울수록(q→0) · 홀드 중이면 더 — 반짝임 세기 */
      var prox = clamp(1 - (q || 0) / 0.55, 0, 1);
      var pulse = held ? (0.5 + 0.5 * Math.sin(nowS * 11)) : 0;
      var glint = clamp(prox * prox * (tail ? 0.45 : 1) + (held ? 0.38 + 0.30 * pulse : 0) + (tail ? 0 : (R.fever ? 0.10 : 0)), 0, 1);
      var base = flick ? '#ff4fa0' : (crit ? '#ffcf3d' : col[0]);
      ctx2.save();
      ctx2.globalAlpha = fadeK;

      /* ⓪ 글로우 — 몸통 뒤로 은은하게 번지는 색빛 한 겹 */
      ctx2.save();
      ctx2.shadowColor = fade(base, crit ? 0.9 : (flick ? 0.60 : 0.72));
      ctx2.shadowBlur = (crit ? 18 : (flick ? 13 : 11)) + glint * 5;
      ctx2.fillStyle = base;
      rr(ctx2, bx, cyT, bw, h, rad);
      ctx2.fill();
      ctx2.restore();

      /* ① 몸통 — 유리질 세로 그라데이션(위 맑음 → 아래 깊음) */
      var g = ctx2.createLinearGradient(bx, cyT, bx, cyB);
      if (flick) {
        /* 딥 마젠타 → 네온 핑크 → 바이올렛 딥. 흰 화살표가 묻히지 않게 안쪽은 깊게. */
        g.addColorStop(0, '#e0338f');
        g.addColorStop(0.18, '#c41d78');
        g.addColorStop(0.50, '#a01460');
        g.addColorStop(0.80, '#7a0d4a');
        g.addColorStop(1, '#4c0829');
      } else if (crit) {
        /* 샴페인 골드 → 앰버 → 화이트 코어 */
        g.addColorStop(0, '#fffdf0');
        g.addColorStop(0.16, '#ffe98f');
        g.addColorStop(0.42, '#ffc63a');
        g.addColorStop(0.74, '#e8961a');
        g.addColorStop(1, '#8f5600');
      } else if (type === 'long') {
        g.addColorStop(0, col[1]);
        g.addColorStop(0.20, col[0]);
        g.addColorStop(0.62, col[0]);
        g.addColorStop(1, col[2]);
      } else {
        /* 딥 시안 → 일렉트릭 블루 */
        g.addColorStop(0, '#e0fbff');
        g.addColorStop(0.14, '#86e6ff');
        g.addColorStop(0.40, '#37b6ff');
        g.addColorStop(0.72, '#1a7ce4');
        g.addColorStop(1, '#0a3d84');
      }
      ctx2.fillStyle = g;
      rr(ctx2, bx, cyT, bw, h, rad);
      ctx2.fill();

      /* ② 클립 안쪽 — 상단 유리 리플렉션 · 대각 빛 · 아래 그늘 · 근접 화이트 블룸 */
      ctx2.save();
      rr(ctx2, bx, cyT, bw, h, rad);
      ctx2.clip();
      var rf = ctx2.createLinearGradient(0, cyT, 0, cy + h * 0.08);
      rf.addColorStop(0, flick ? 'rgba(255,255,255,.14)' : 'rgba(255,255,255,.46)');
      rf.addColorStop(0.55, flick ? 'rgba(255,255,255,.03)' : 'rgba(255,255,255,.12)');
      rf.addColorStop(1, 'rgba(255,255,255,0)');
      ctx2.fillStyle = rf;
      ctx2.fillRect(bx, cyT, bw, h * 0.62);
      var sl = ctx2.createLinearGradient(bx, cyT, bx + bw * 0.55, cyT + h * 0.7);
      sl.addColorStop(0, flick ? 'rgba(255,255,255,.06)' : 'rgba(255,255,255,.30)');
      sl.addColorStop(0.32, flick ? 'rgba(255,255,255,.015)' : 'rgba(255,255,255,.06)');
      sl.addColorStop(1, 'rgba(255,255,255,0)');
      ctx2.fillStyle = sl;
      ctx2.beginPath();
      ctx2.moveTo(bx, cyT);
      ctx2.lineTo(bx + bw * 0.44, cyT);
      ctx2.lineTo(bx + bw * 0.16, cyB);
      ctx2.lineTo(bx, cyB);
      ctx2.closePath();
      ctx2.fill();
      var dg = ctx2.createLinearGradient(0, cy + h * 0.02, 0, cyB);
      dg.addColorStop(0, 'rgba(4,0,24,0)');
      dg.addColorStop(1, flick ? 'rgba(4,0,24,.30)' : 'rgba(4,0,24,.42)');
      ctx2.fillStyle = dg;
      ctx2.fillRect(bx, cyT, bw, h);
      if (glint > 0.02 && !flick) {
        var cg = ctx2.createRadialGradient(cx0, cy, 0, cx0, cy, bw * 0.62);
        cg.addColorStop(0, 'rgba(255,255,255,' + (0.30 * glint).toFixed(3) + ')');
        cg.addColorStop(1, 'rgba(255,255,255,0)');
        ctx2.fillStyle = cg;
        ctx2.fillRect(bx, cyT, bw, h);
      }
      ctx2.restore();

      /* ③ 상단 메탈릭 엣지 하이라이트 — 캡슐 위를 따라 날렵하게 흐르는 빛 한 줄 */
      ctx2.save();
      ctx2.globalAlpha = fadeK * (flick ? 0.42 : (crit ? 0.95 : 0.82));
      var hl = ctx2.createLinearGradient(bx + bw * 0.08, 0, bx + bw * 0.92, 0);
      hl.addColorStop(0, 'rgba(255,255,255,0)');
      hl.addColorStop(0.22, 'rgba(255,255,255,.55)');
      hl.addColorStop(0.5, 'rgba(255,255,255,.97)');
      hl.addColorStop(0.78, 'rgba(255,255,255,.55)');
      hl.addColorStop(1, 'rgba(255,255,255,0)');
      ctx2.strokeStyle = hl;
      ctx2.lineCap = 'round';
      ctx2.lineWidth = Math.max(1, h * 0.07);
      ctx2.beginPath();
      ctx2.moveTo(bx + bw * 0.14, cyT + Math.max(1.3, h * 0.15));
      ctx2.lineTo(bx + bw * 0.86, cyT + Math.max(1.3, h * 0.15));
      ctx2.stroke();
      ctx2.restore();

      /* ④ 얇은 외곽 림 라이트 — 타입별 (플릭은 네온 마젠타/바이올렛 림) */
      var rimCol = flick ? 'rgba(255,150,225,.86)' : (crit ? 'rgba(255,249,220,.94)' : 'rgba(216,248,255,.66)');
      ctx2.strokeStyle = rimCol;
      ctx2.lineWidth = Math.max(0.9, h * (flick ? 0.050 : 0.045));
      rr(ctx2, bx + 0.7, cyT + 0.7, bw - 1.4, h - 1.4, Math.max(2, rad - 0.7));
      ctx2.stroke();
      if (crit) {
        /* 크리티컬 — 골드 더블 베벨(안쪽에 한 겹 더) */
        var bi = Math.max(1.6, h * 0.12);
        ctx2.strokeStyle = 'rgba(255,236,160,.62)';
        ctx2.lineWidth = Math.max(0.8, h * 0.032);
        rr(ctx2, bx + bi, cyT + bi, bw - bi * 2, h - bi * 2, Math.max(2, rad - bi));
        ctx2.stroke();
      }
      /* 판정선 근접 — 얇은 림이 한 번 더 밝게 반짝(플릭·꼬리 제외) */
      if (glint > 0.02 && !flick && !tail) {
        ctx2.save();
        ctx2.globalCompositeOperation = 'lighter';
        ctx2.strokeStyle = fade(col[1] || '#ffffff', 0.18 + 0.40 * glint);
        ctx2.lineWidth = Math.max(1, h * 0.10);
        rr(ctx2, bx, cyT, bw, h, rad);
        ctx2.stroke();
        ctx2.restore();
      }

      /* ⑤ 종류 표시 */
      if (tail) {
        /* 롱노트 꼬리 끝 — 작은 둥근 빛점 */
        ctx2.fillStyle = 'rgba(255,255,255,.55)';
        ctx2.beginPath();
        ctx2.ellipse(cx0, cy, Math.max(1.8, bw * 0.16), Math.max(1.2, h * 0.18), 0, 0, 6.2832);
        ctx2.fill();
      } else if (crit) {
        /* 크리티컬 — 화이트 골드 4각 별 + 양 끝 다이아몬드 글린트 */
        var sr = Math.max(2.6, Math.min(h * 0.25, bw * 0.15));
        ctx2.save();
        ctx2.beginPath();
        for (var si = 0; si < 8; si++) {
          var sang = -Math.PI / 2 + si * Math.PI / 4;
          var sr0 = (si % 2 === 0) ? sr : sr * 0.34;
          var spx0 = cx0 + Math.cos(sang) * sr0, spy0 = cy + Math.sin(sang) * sr0;
          if (si === 0) ctx2.moveTo(spx0, spy0); else ctx2.lineTo(spx0, spy0);
        }
        ctx2.closePath();
        ctx2.strokeStyle = 'rgba(120,70,0,.55)';
        ctx2.lineWidth = Math.max(0.9, sr * 0.20);
        ctx2.stroke();
        ctx2.fillStyle = 'rgba(255,253,238,.97)';
        ctx2.fill();
        var er = Math.max(1.6, Math.min(h * 0.15, bw * 0.06));
        var exs = bw * 0.30;
        ctx2.fillStyle = 'rgba(255,252,230,.92)';
        for (var ei = -1; ei <= 1; ei += 2) {
          var edx = cx0 + ei * exs;
          ctx2.beginPath();
          ctx2.moveTo(edx, cy - er); ctx2.lineTo(edx + er * 0.72, cy); ctx2.lineTo(edx, cy + er); ctx2.lineTo(edx - er * 0.72, cy);
          ctx2.closePath(); ctx2.fill();
        }
        ctx2.restore();
      } else if (type === 'long') {
        /* 롱 머리 — 가운데 작은 화이트 다이아몬드 표식 */
        var dr = Math.max(2.2, Math.min(h * 0.20, bw * 0.10));
        ctx2.beginPath();
        ctx2.moveTo(cx0, cy - dr); ctx2.lineTo(cx0 + dr, cy); ctx2.lineTo(cx0, cy + dr); ctx2.lineTo(cx0 - dr, cy);
        ctx2.closePath();
        ctx2.strokeStyle = 'rgba(4,80,56,.62)';
        ctx2.lineWidth = Math.max(0.9, dr * 0.34);
        ctx2.stroke();
        ctx2.fillStyle = 'rgba(255,255,255,.90)';
        ctx2.fill();
      } else if (flick) {
        /* 2026-12-23 — 딥 로즈베리 캡슐 안쪽을 가로 76%·세로 78%로 꽉 채우는 순백 화살표
           하나(짧은 기둥 + 큰 삼각촉 ← / →)를 정중앙에. 진한 어두운 테두리(outline)로
           작은 원근 노트에서도 방향이 즉시 읽힌다. */
        var aw = bw * 0.79, ah = h * 0.74;
        var hw = aw / 2, hh = ah / 2;
        var headW = aw * 0.80;                     /* 큰 삼각촉이 화살표 길이의 80% */
        var xNeck = hw - headW;
        var sHalf = ah * 0.20;                     /* 기둥 반 두께 = 높이의 40% */
        ctx2.save();
        rr(ctx2, bx, cyT, bw, h, rad);
        ctx2.clip();
        ctx2.translate(cx0, cy);
        ctx2.scale(dir, 1);                        /* dir=-1 이면 좌우 반전 = ← */
        ctx2.beginPath();
        ctx2.moveTo(-hw, -sHalf);
        ctx2.lineTo(xNeck, -sHalf);
        ctx2.lineTo(xNeck, -hh);
        ctx2.lineTo(hw, 0);
        ctx2.lineTo(xNeck, hh);
        ctx2.lineTo(xNeck, sHalf);
        ctx2.lineTo(-hw, sHalf);
        ctx2.closePath();
        ctx2.lineJoin = 'round';
        ctx2.lineCap = 'round';
        /* ⓐ 진한 어두운 테두리 — 굵게 먼저 그려 바깥쪽 절반이 윤곽으로 남는다 */
        ctx2.shadowColor = 'rgba(24,0,14,.65)';
        ctx2.shadowBlur = Math.max(1.5, h * 0.12);
        ctx2.shadowOffsetY = Math.max(0.6, h * 0.05);
        ctx2.strokeStyle = '#2b0014';
        ctx2.lineWidth = Math.max(1.5, ah * 0.28);
        ctx2.stroke();
        /* ⓑ 순백 심 — 배경·어두운 테두리와 고대비 */
        ctx2.shadowColor = 'transparent';
        ctx2.shadowBlur = 0;
        ctx2.shadowOffsetY = 0;
        ctx2.fillStyle = '#ffffff';
        ctx2.fill();
        /* ⓒ 같은 흰색 얇은 덧그리기 — 작은 원근 노트에서도 끝점까지 또렷한 순백(안티에일리어싱 여유) */
        ctx2.strokeStyle = '#ffffff';
        ctx2.lineWidth = Math.max(1.2, ah * 0.05);
        ctx2.stroke();
        ctx2.restore();
      } else {
        /* 일반 — 가운데 작은 슬림 광택 점 */
        ctx2.fillStyle = 'rgba(255,255,255,.34)';
        ctx2.beginPath();
        ctx2.ellipse(cx0, cy, Math.max(2, bw * 0.11), Math.max(1.2, h * 0.13), 0, 0, 6.2832);
        ctx2.fill();
      }
      ctx2.restore();
    }

    /* 롱노트 색 — 일반 민트 그린 · X자 쌍 롱노트는 시작 쪽으로 구분
       (왼쪽 0→10 시안 / 오른쪽 10→0 마젠타) — 중앙 교차에서 두 빛이 만나 X자가 또렷하다 */
    /* X자 쌍 롱노트인가 — pair 번호 또는 관전 중계의 X쌍 표식(xp)으로 판별,
       모양도 0~1 ↔ 9~10 대각선일 때만 X쌍 색(시안/마젠타)을 낸다. 일반 끝→끝 물결은 민트. */
    function isCrossLong(n) {
      if (!n || n.type !== 'long') return false;
      if (n.pair == null && !n.xp) return false;
      var e = (n.endLane != null) ? n.endLane : (n.lane + Math.round(n.curve || 0));
      return (n.lane <= 1 && e >= LANES - 3) || (n.lane >= LANES - 3 && e <= 1);
    }
    function longPal(n) {
      if (isCrossLong(n)) {
        if (n.lane <= 1) return { main: '#3fe6ff', light: '#e8fcff', deep: '#0a4f78', a0: 0.14, a1: 0.46, glow: 'rgba(90,235,255,' };
        return { main: '#ff5fd0', light: '#ffe6fb', deep: '#7a0a54', a0: 0.14, a1: 0.46, glow: 'rgba(255,96,208,' };
      }
      return { main: '#39f0a6', light: '#d4ffef', deep: '#075c3f', a0: 0.16, a1: 0.50, glow: 'rgba(120,255,205,' };
    }

    function drawLong(L, n, now, look, state, sync, held) {
      var t0 = n.t + sync, t1 = (n.to || n.t) + sync;
      var q0 = (t0 - now) / look, q1 = (t1 - now) / look;
      if (q1 < -0.05 || q0 > 1.02) return;
      var ctx2 = ctx, cx = L.cx;
      var qa = Math.max(q0, -0.04), qb = Math.min(q1, 1.0);
      if (qb <= qa) return;
      var endLane = clamp(n.endLane != null ? n.endLane : n.lane + Math.round(n.curve || 0), 0, LANES - 2);
      var steps = Math.max(14, Math.ceil(Math.abs(endLane - n.lane) * 2.2));
      var left = [], right = [], mid = [];
      for (var i = 0; i <= steps; i++) {
        var f = i / steps;
        var q = lerp(qa, qb, f);
        var tt = now + q * look;
        var prog = (t1 > t0) ? clamp((tt - t0) / (t1 - t0), 0, 1) : 0;
        var laneNow = clamp(lerp(n.lane, endLane, prog), 0, LANES - 2);
        var pr = proj(L, q);
        var laneW = 2 * pr.halfW / LANES;
        var xL = cx + (laneNow - LANES / 2) * laneW;
        /* 2칸 고정 폭 — 머리 노트 몸통과 같은 너비로 띠를 그린다 */
        left.push([xL + laneW * 0.07, pr.y]);
        right.push([xL + n.w * laneW - laneW * 0.07, pr.y]);
        mid.push([xL + n.w * laneW / 2, pr.y]);
      }
      var pal = longPal(n);
      var yTop = left[0][1], yBot = left[steps][1];
      var laneWNear = 2 * proj(L, qb).halfW / LANES;
      var wNear = n.w * laneWNear;
      var nowS = performance.now() / 1000;
      var pulse = held ? (0.5 + 0.5 * Math.sin(nowS * 11)) : 0;
      var boost = held ? (0.28 + 0.32 * pulse) : 0;      /* 홀드 중 — 리본이 밝게 맥동 */
      function ribbonPath() {
        ctx2.beginPath();
        ctx2.moveTo(left[0][0], left[0][1]);
        var k;
        for (k = 1; k <= steps; k++) ctx2.lineTo(left[k][0], left[k][1]);
        for (k = steps; k >= 0; k--) ctx2.lineTo(right[k][0], right[k][1]);
        ctx2.closePath();
      }
      function railPath(side) {
        var k;
        ctx2.beginPath();
        for (k = 0; k <= steps; k++) {
          var pt = side < 0 ? left[k] : right[k];
          if (k === 0) ctx2.moveTo(pt[0], pt[1]); else ctx2.lineTo(pt[0], pt[1]);
        }
      }
      function corePath() {
        var k;
        ctx2.beginPath();
        for (k = 0; k <= steps; k++) { if (k === 0) ctx2.moveTo(mid[k][0], mid[k][1]); else ctx2.lineTo(mid[k][0], mid[k][1]); }
      }
      ctx2.save();
      /* ① 오로라 외곽 글로우 — 리본 양옆으로 부드럽게 번지는 빛 한 겹(lighter) */
      ctx2.save();
      ctx2.globalCompositeOperation = 'lighter';
      ribbonPath();
      ctx2.strokeStyle = pal.glow + (0.16 + boost * 0.5).toFixed(3) + ')';
      ctx2.lineWidth = Math.max(5, laneWNear * 0.44);
      ctx2.lineJoin = 'round';
      ctx2.stroke();
      ctx2.restore();

      /* ② 리본 몸통 — 반투명 유리/에너지 리본(먼 쪽 옅게 → 판정선 가까울수록 진하게) */
      var gr = ctx2.createLinearGradient(0, yTop, 0, yBot);
      gr.addColorStop(0, pal.glow + (pal.a0 * 0.5 + boost * 0.20).toFixed(3) + ')');
      gr.addColorStop(0.55, pal.glow + (pal.a0 + 0.08 + boost * 0.30).toFixed(3) + ')');
      gr.addColorStop(1, pal.glow + Math.min(0.92, pal.a1 + boost * 0.36).toFixed(3) + ')');
      ribbonPath();
      ctx2.fillStyle = gr;
      ctx2.fill();

      /* ③ 클립 안쪽 — 가로 단면마다 중심은 밝고 양 가장자리는 부드럽게 사라지는 오로라 밴드
         (띄엄띄엄한 줄무늬가 아니라 폭 전체에 걸쳐 매끄럽게 퍼지는 중심 빛) */
      ctx2.save();
      ribbonPath();
      ctx2.clip();
      ctx2.globalCompositeOperation = 'lighter';
      for (var gi = 0; gi < steps; gi++) {
        var fg = (gi + 0.5) / steps;
        var xl0 = (left[gi][0] + left[gi + 1][0]) / 2, xr0 = (right[gi][0] + right[gi + 1][0]) / 2;
        var sg = ctx2.createLinearGradient(xl0, 0, xr0, 0);
        var sa = 0.34 + 0.66 * fg;               /* 먼 쪽은 옅게, 판정선에 가까울수록 밝게 */
        sg.addColorStop(0, pal.glow + (0.03 + 0.05 * sa + boost * 0.08).toFixed(3) + ')');
        sg.addColorStop(0.20, fade(pal.light, Math.min(0.9, 0.20 * sa + boost * 0.26)));
        sg.addColorStop(0.50, 'rgba(255,255,255,' + Math.min(0.95, 0.46 * sa + boost * 0.42).toFixed(3) + ')');
        sg.addColorStop(0.80, fade(pal.light, Math.min(0.9, 0.20 * sa + boost * 0.26)));
        sg.addColorStop(1, pal.glow + (0.03 + 0.05 * sa + boost * 0.08).toFixed(3) + ')');
        ctx2.fillStyle = sg;
        /* 다음 단면까지 살짝 겹쳐 이어 칠해 — 이음매 틈(안티에일리어싱)이 생기지 않는다 */
        var oy0 = gi + 1 < steps ? (left[gi + 1][1] - left[gi][1]) * 0.6 : 0;
        ctx2.beginPath();
        ctx2.moveTo(left[gi][0], left[gi][1]);
        ctx2.lineTo(right[gi][0], right[gi][1]);
        ctx2.lineTo(right[gi + 1][0], right[gi + 1][1] + oy0);
        ctx2.lineTo(left[gi + 1][0], left[gi + 1][1] + oy0);
        ctx2.closePath();
        ctx2.fill();
      }
      /* 밝은 코어 줄 — 중심을 달리는 흰빛 한 줄 */
      var coreG = ctx2.createLinearGradient(0, yTop, 0, yBot);
      coreG.addColorStop(0, 'rgba(255,255,255,.08)');
      coreG.addColorStop(0.6, 'rgba(255,255,255,.34)');
      coreG.addColorStop(1, 'rgba(255,255,255,' + Math.min(0.95, 0.62 + boost * 0.36).toFixed(3) + ')');
      ctx2.strokeStyle = coreG;
      ctx2.lineWidth = Math.max(1.4, wNear * 0.075);
      corePath();
      ctx2.stroke();
      ctx2.restore();

      /* ④ 테두리 — 양쪽 가장자리 글로우(부드러움) + 맑은 엣지 한 줄(선명함) */
      ctx2.save();
      ctx2.globalCompositeOperation = 'lighter';
      var edgeGlow = ctx2.createLinearGradient(0, yTop, 0, yBot);
      edgeGlow.addColorStop(0, pal.glow + '0.10)');
      edgeGlow.addColorStop(1, pal.glow + Math.min(0.95, 0.42 + boost * 0.45).toFixed(3) + ')');
      ctx2.strokeStyle = edgeGlow;
      ctx2.lineWidth = Math.max(2.2, wNear * 0.16);
      ctx2.lineJoin = 'round';
      railPath(-1); ctx2.stroke();
      railPath(1); ctx2.stroke();
      ctx2.restore();
      ctx2.save();
      var edgeG = ctx2.createLinearGradient(0, yTop, 0, yBot);
      edgeG.addColorStop(0, fade(pal.light, 0.26));
      edgeG.addColorStop(0.6, fade(pal.light, 0.60));
      edgeG.addColorStop(1, fade(pal.light, 0.94));
      ctx2.strokeStyle = edgeG;
      ctx2.lineWidth = Math.max(1.1, wNear * 0.065);
      ctx2.lineJoin = 'round';
      railPath(-1); ctx2.stroke();
      railPath(1); ctx2.stroke();
      ctx2.restore();

      /* ⑤ 꼬리 캡(위 끝) — 리본이 둥근 캡슐 끝으로 매끄럽게 끝난다 */
      if (q1 >= 0 && q1 <= 1.0) {
        drawNote(L, { type: 'long', lane: endLane, w: n.w }, clamp(q1, 0, 1),
                 { pal: [pal.main, pal.light, pal.deep], fade: 0.80, tail: true });
      }
      /* ⑥ 머리 캡 — 롱노트 색 캡슐(일반 민트, X쌍은 시작 쪽 색). 홀드 중이면 맥동 */
      if (q0 >= -0.05) {
        drawNote(L, { type: 'long', lane: n.lane, w: n.w }, Math.max(q0, 0),
                 { pal: [pal.main, pal.light, pal.deep], held: !!held });
      }
      ctx2.restore();
    }

    /* ── 효과 ── */
    R.effects = [];
    R.laneHit = {};                 /* 레인별 마지막 타격 시각 — 판정 바 칸 번짐 */
    function prand(s) {
      var v = Math.sin(s * 127.1 + 311.7) * 43758.5453;
      return v - Math.floor(v);
    }
    /* 판정 연출 — opts(type, dir, tail)는 2026-12-22 추가(없어도 그대로 동작) */
    R.addHit = function (lane, w, judge, opts) {
      var now = performance.now() / 1000;
      var ww = Math.max(1, Math.round(w || 2));
      var lane0 = Math.max(0, Math.round(lane == null ? 0 : lane));
      opts = opts || {};
      R.effects.push({
        kind: 'hit', lane: lane0, w: ww, judge: judge,
        ntype: opts.type || 'tap', dir: opts.dir === 'left' ? -1 : 1, tail: !!opts.tail,
        flickOk: opts.flickOk !== false, t0: now, seed: Math.random() * 6.2832
      });
      for (var i = 0; i < ww && lane0 + i < LANES; i++) R.laneHit[lane0 + i] = now;
      if (R.effects.length > 120) R.effects.splice(0, R.effects.length - 120);
    };
    R.addMiss = function (lane, w) {
      R.effects.push({
        kind: 'miss', lane: Math.max(0, Math.round(lane == null ? 0 : lane)),
        w: Math.max(1, Math.round(w || 1)), t0: performance.now() / 1000, seed: Math.random() * 6.2832
      });
    };
    R.clearFx = function () { R.effects.length = 0; R.laneHit = {}; };

    /* 판정 순간의 액션 연출 — 판정 바 터치 때마다 아래가 한 번에 터진다.
       ① 레인 라이트 빔(위로 솟는 네온 기둥) ② 수평 플래시 ③ 충격파 링
       ④ 중심 코어 ⑤ 방사 광선 ⑥ 크리스탈 파편 ⑦ 크리티컬/PERFECT 십자 플레어
       ⑧ 플릭 전용 방향성 네온 슬래시(검기) + 잔상 셰브론 파동
       파티클 수·수명을 고정 상한으로 묶어 60fps 를 지킨다(효과 120개 상한, 최장 0.56초). */
    function drawFx(L) {
      var ctx2 = ctx, now = performance.now() / 1000;
      var b = barGeom(L), laneW = b.w / LANES;
      var keep = [];
      var sk = activeSkill(now);
      var skillCol = sk ? sk.s.color : null;
      for (var i = 0; i < R.effects.length; i++) {
        var e = R.effects[i];
        var isMiss = e.kind === 'miss';
        /* flickOk === false — 플릭을 그냥 탭해 GOOD 으로 낮춘 판정: 방향 슬래시 없이 평범한 GOOD 연출 */
        var flick = !isMiss && e.ntype === 'flick' && !e.tail && e.flickOk !== false;
        var crit = !isMiss && e.ntype === 'critical';
        var perfect = !isMiss && e.judge === 'perfect';
        var isFl = flick && e.judge !== 'bad';
        var life = isMiss ? 0.34 : (isFl ? 0.56 : ((crit || perfect) ? 0.54 : 0.48));
        var age = now - e.t0;
        if (age > life) continue;
        keep.push(e);
        var p = age / life, inv = 1 - p;
        var eW = laneW * (e.w || 1);
        var x0 = L.cx + (e.lane - LANES / 2) * laneW;
        var xc = x0 + eW / 2;
        var base = isMiss ? '#ff5a5a' : flick ? '#ff6fbe' : crit ? '#ffd247' : perfect ? '#ffd76a' : e.judge === 'great' ? '#7ce7ff' : '#9ff0c8';
        var col = (skillCol && !isMiss) ? mixHex(base, skillCol, 0.42) : base;
        var power = (perfect ? 1.35 : 1) + (sk ? 0.45 : 0) + (R.fever ? 0.08 : 0) + (crit ? 0.42 : 0);
        ctx2.save();
        ctx2.globalCompositeOperation = 'lighter';

        /* ① 레인 라이트 빔 — 판정 바에서 위로 솟는 네온 기둥 */
        if (!isMiss) {
          var beamH = Math.min(L.H * 0.30, Math.max(48, L.yN - L.yF) * 0.62) * Math.min(1.6, power) * (0.42 + 0.68 * inv);
          var beamTop = b.y - beamH;
          /* 기둥은 클립 대신 사다리꼴 한 붓으로 그린다(빠르고 레인 밖으로 안 번진다) */
          var le0 = laneEdges(L, e.lane, b.y + b.h * 0.5), le1 = laneEdges(L, Math.min(LANES - 1, e.lane + e.w - 1), b.y + b.h * 0.5);
          var lt0 = laneEdges(L, e.lane, beamTop), lt1 = laneEdges(L, Math.min(LANES - 1, e.lane + e.w - 1), beamTop);
          var midIn = eW * 0.12 * inv;
          var bg2 = ctx2.createLinearGradient(0, L.yN + b.h * 0.5, 0, beamTop);
          bg2.addColorStop(0, fade(col, 0.62 * inv + 0.08));
          bg2.addColorStop(0.28, fade(col, 0.34 * inv));
          bg2.addColorStop(0.68, fade(col, 0.12 * inv));
          bg2.addColorStop(1, fade(col, 0));
          ctx2.fillStyle = bg2;
          ctx2.beginPath();
          ctx2.moveTo(le0.l, b.y + b.h * 0.5);
          ctx2.lineTo(le1.r, b.y + b.h * 0.5);
          ctx2.lineTo(lt1.r, beamTop);
          ctx2.lineTo(lt0.l, beamTop);
          ctx2.closePath();
          ctx2.fill();
          /* 하얀 심줄 */
          var bCore = ctx2.createLinearGradient(0, L.yN, 0, beamTop);
          bCore.addColorStop(0, 'rgba(255,255,255,' + (0.78 * Math.pow(inv, 1.2)).toFixed(3) + ')');
          bCore.addColorStop(0.5, 'rgba(255,255,255,' + (0.26 * inv).toFixed(3) + ')');
          bCore.addColorStop(1, 'rgba(255,255,255,0)');
          ctx2.fillStyle = bCore;
          var cw2 = Math.max(1.6, eW * (0.10 + 0.08 * inv));
          ctx2.beginPath();
          ctx2.moveTo(xc - cw2 / 2, L.yN + b.h * 0.5);
          ctx2.lineTo(xc + cw2 / 2, L.yN + b.h * 0.5);
          ctx2.lineTo(xc + cw2 / 2 + midIn, beamTop);
          ctx2.lineTo(xc - cw2 / 2 - midIn, beamTop);
          ctx2.closePath();
          ctx2.fill();
        }

        /* ② 판정선 수평 플래시 — 바 위를 가로지르는 빛줄기(눈 깜빡 순간) */
        if (!isMiss) {
          var fl = Math.max(0, 1 - p / 0.42);
          if (fl > 0.01) {
            var spread = eW * (1.55 + p * 2.7) + laneW * 0.45;
            var hg = ctx2.createLinearGradient(xc - spread, 0, xc + spread, 0);
            hg.addColorStop(0, fade(col, 0));
            hg.addColorStop(0.36, fade(col, 0.55 * fl));
            hg.addColorStop(0.5, 'rgba(255,255,255,' + (0.92 * fl).toFixed(3) + ')');
            hg.addColorStop(0.64, fade(col, 0.55 * fl));
            hg.addColorStop(1, fade(col, 0));
            var fh = Math.max(2.2, b.h * (0.10 + 0.06 * inv));
            ctx2.fillStyle = hg;
            ctx2.fillRect(xc - spread, L.yN - fh / 2, spread * 2, fh);
            ctx2.globalAlpha = 0.65 * fl;
            ctx2.fillRect(xc - spread * 0.72, b.y - fh * 0.3, spread * 1.44, Math.max(1.2, fh * 0.42));
            ctx2.globalAlpha = 1;
          }
        }

        /* ③ 확산 충격파 링 — 바깥 색 고리 + 안쪽 하얀 고리(2칸 폭에 맞춘 반지름) */
        var grow = p * (eW * 0.95 + 20) * (perfect ? 1.18 : 1);
        var ringN = (crit || perfect) && !isMiss ? 2 : 1;
        for (var rg = 0; rg < ringN; rg++) {
          var rp = clamp(p * (rg ? 0.86 : 1), 0, 1), ri = 1 - rp;
          ctx2.globalAlpha = Math.pow(ri, 1.5) * (rg ? 0.7 : 0.95);
          ctx2.strokeStyle = rg ? 'rgba(255,255,255,.95)' : fade(col, 0.95);
          ctx2.lineWidth = Math.max(1.2, (rg ? 2.0 : 3.4) * ri);
          var rr0 = eW * (0.50 + rg * 0.12) + rp * (eW * 0.95 + 20);
          ctx2.beginPath();
          ctx2.ellipse(xc, L.yN, rr0, b.h * 0.52 + rp * (eW * 0.95 + 20) * 0.44, 0, 0, 6.2832);
          ctx2.stroke();
        }
        ctx2.globalAlpha = 1;

        /* ④ 중심 코어 빛 */
        if (!isMiss) {
          var coreR = eW * 0.56 * Math.min(1.6, power);
          var core = ctx2.createRadialGradient(xc, L.yN, 0, xc, L.yN, coreR);
          core.addColorStop(0, 'rgba(255,255,255,' + (0.88 * Math.pow(inv, 1.3)).toFixed(3) + ')');
          core.addColorStop(0.42, fade(col, 0.58 * Math.pow(inv, 1.5)));
          core.addColorStop(1, fade(col, 0));
          ctx2.fillStyle = core;
          ctx2.fillRect(xc - coreR, L.yN - coreR, coreR * 2, coreR * 2);
        }

        /* ⑤ 방사 광선 불꽃 — 플릭은 슬래시 쪽으로, 일반은 부채꼴로 */
        if (isMiss) {
          ctx2.globalAlpha = Math.pow(inv, 1.5) * 0.5;
          ctx2.strokeStyle = fade('#ff5a5a', 0.9);
          ctx2.lineWidth = 2;
          var ms = 6 + p * 10;
          ctx2.beginPath();
          ctx2.moveTo(xc - ms, L.yN - ms * 0.5); ctx2.lineTo(xc + ms, L.yN + ms * 0.5);
          ctx2.moveTo(xc + ms, L.yN - ms * 0.5); ctx2.lineTo(xc - ms, L.yN + ms * 0.5);
          ctx2.stroke();
        } else {
          var rays = crit ? 12 : (perfect ? 9 : 7);
          ctx2.save();
          ctx2.translate(xc, L.yN);
          for (var k = 0; k < rays; k++) {
            var ang = (flick ? (e.dir > 0 ? 0 : Math.PI) : -Math.PI / 2)
              + ((k / Math.max(1, rays - 1)) - 0.5) * (flick ? 1.5 : 2.5) + Math.sin(e.seed + k) * 0.14;
            var len = (b.h * 0.9 + laneW * 0.22) * Math.min(1.6, power) * (0.25 + p * 0.7) * (flick ? 1.6 : 1);
            var c0 = Math.cos(ang), s0 = Math.sin(ang);
            var sx2 = c0 * eW * 0.34, sy2 = s0 * b.h * 0.5;
            var ex2 = sx2 + c0 * len, ey2 = sy2 + s0 * len;
            ctx2.globalAlpha = Math.pow(inv, 1.3);
            ctx2.strokeStyle = fade(col, 0.35);
            ctx2.lineWidth = Math.max(2, 6 * inv);
            ctx2.beginPath(); ctx2.moveTo(sx2, sy2); ctx2.lineTo(ex2, ey2); ctx2.stroke();
            ctx2.strokeStyle = (k % 2 === 0) ? 'rgba(255,255,255,.95)' : fade(col, 0.95);
            ctx2.lineWidth = Math.max(1, 1.8 * inv);
            ctx2.beginPath(); ctx2.moveTo(sx2, sy2); ctx2.lineTo(ex2, ey2); ctx2.stroke();
          }
          ctx2.restore();
        }

        /* ⑥ 크리스탈 파편 — 다이아몬드 조각이 튀어 오른다(위쪽 부채꼴 / 플릭은 진행 방향) */
        if (!isMiss) {
          var shN = flick ? (perfect ? 11 : 9) : (crit ? 14 : perfect ? 9 : 7);
          var fanBase = flick ? (e.dir > 0 ? 0 : Math.PI) : -Math.PI / 2;
          var fanHalf = flick ? 0.62 : 1.25;
          for (var d = 0; d < shN; d++) {
            var q1 = prand(e.seed + d * 1.713), q2 = prand(e.seed + d * 3.171 + 0.7);
            var da2 = fanBase + (q1 - 0.5) * 2 * fanHalf;
            var dr = (0.4 + q2 * 1.15) * (b.h * 1.15 + laneW * (flick ? 1.35 : 0.65)) * Math.min(1.5, power);
            var dist = dr * (p * 1.15 + p * p * 0.75);
            var px = xc + Math.cos(da2) * dist;
            var py = L.yN + Math.sin(da2) * dist * 0.82 + p * p * L.H * 0.045;
            var sz = Math.max(1.0, (2.6 + q2 * 3.2) * inv);
            var rot = da2 + p * (q1 > 0.5 ? 4.2 : -4.2);
            ctx2.save();
            ctx2.translate(px, py);
            ctx2.rotate(rot);
            ctx2.globalAlpha = Math.pow(inv, 1.7);
            ctx2.fillStyle = (d % 3 === 0) ? 'rgba(255,255,255,.96)' : fade(col, 0.95);
            ctx2.beginPath();
            ctx2.moveTo(0, -sz * 1.35); ctx2.lineTo(sz * 0.55, 0);
            ctx2.lineTo(0, sz * 1.1); ctx2.lineTo(-sz * 0.55, 0);
            ctx2.closePath(); ctx2.fill();
            ctx2.restore();
          }
        }

        /* ⑦ 크리티컬·PERFECT — 골드·화이트 십자 플레어 */
        if (!isMiss && (crit || perfect)) {
          var fk = Math.max(0, 1 - p / 0.62) * (crit ? 1 : 0.62);
          if (fk > 0.01) {
            var fhH = eW * (1.25 + p * 1.9) + laneW * 0.35;
            var fhV = (b.h * 2.1 + laneW * 0.5) * (0.75 + p * 0.7);
            ctx2.save();
            ctx2.translate(xc, L.yN);
            /* 가로 빛살 */
            var gh = ctx2.createLinearGradient(-fhH, 0, fhH, 0);
            gh.addColorStop(0, fade(col, 0));
            gh.addColorStop(0.5, 'rgba(255,255,255,' + (0.95 * fk).toFixed(3) + ')');
            gh.addColorStop(1, fade(col, 0));
            ctx2.fillStyle = gh;
            ctx2.fillRect(-fhH, -Math.max(1.2, 2.8 * inv), fhH * 2, Math.max(2.4, 5.6 * inv));
            /* 세로 빛살 */
            var gv = ctx2.createLinearGradient(0, -fhV, 0, fhV);
            gv.addColorStop(0, fade(col, 0));
            gv.addColorStop(0.5, 'rgba(255,255,255,' + (0.9 * fk).toFixed(3) + ')');
            gv.addColorStop(1, fade(col, 0));
            ctx2.fillStyle = gv;
            ctx2.fillRect(-Math.max(1.2, 2.4 * inv), -fhV, Math.max(2.4, 4.8 * inv), fhV * 2);
            /* 45° 대각 빛살과 별빛 — 크리티컬에만(보통 PERFECT 는 십자만) */
            if (crit) {
              for (var dg2 = 0; dg2 < 2; dg2++) {
                var dlen = fhH * 0.52;
                ctx2.save();
                ctx2.rotate(dg2 ? Math.PI / 4 : -Math.PI / 4);
                var gd = ctx2.createLinearGradient(-dlen, 0, dlen, 0);
                gd.addColorStop(0, fade(col, 0));
                gd.addColorStop(0.5, 'rgba(255,246,210,' + (0.7 * fk).toFixed(3) + ')');
                gd.addColorStop(1, fade(col, 0));
                ctx2.fillStyle = gd;
                ctx2.fillRect(-dlen, -Math.max(1, 1.6 * inv), dlen * 2, Math.max(2, 3.2 * inv));
                ctx2.restore();
              }
              var ss2 = 2.0 * (1 - p * 0.4);
              ctx2.globalAlpha = Math.min(1, fk * 1.4);
              ctx2.fillStyle = '#ffffff';
              ctx2.beginPath();
              ctx2.moveTo(0, -ss2 * 16); ctx2.lineTo(ss2 * 3.2, 0); ctx2.lineTo(0, ss2 * 16); ctx2.lineTo(-ss2 * 3.2, 0);
              ctx2.closePath(); ctx2.fill();
            }
            ctx2.restore();
          }
        }

        /* ⑧ 플릭 전용 — 방향성 네온 슬래시(검기) + 잔상 셰브론 파동 */
        if (isFl) {
          var dir = e.dir || 1;
          var sProg = clamp(p * 2.2, 0, 1);
          var slashLen = (laneW * 2.1 + eW * 1.2) * (0.55 + 0.55 * sProg) * (perfect ? 1.15 : 1);
          var backX = xc - dir * eW * 0.34;
          var tipX = xc + dir * slashLen;
          var hh = b.h * (0.95 + 0.55 * inv) * (perfect ? 1.12 : 1);
          var midX = xc + dir * slashLen * 0.46;
          var sg = ctx2.createLinearGradient(backX, 0, tipX, 0);
          sg.addColorStop(0, 'rgba(255,255,255,0)');
          sg.addColorStop(0.30, fade(col, 0.40 * inv));
          sg.addColorStop(0.72, fade('#ffb5de', 0.80 * inv));
          sg.addColorStop(0.92, 'rgba(255,246,252,' + (0.95 * Math.pow(inv, 0.8)).toFixed(3) + ')');
          sg.addColorStop(1, 'rgba(255,255,255,0)');
          ctx2.save();
          /* 바깥 번짐 — 큰 반투명 겹(그림자 블러 대신 가벼운 이중 겹) */
          ctx2.fillStyle = fade('#ff4f9e', 0.30 * inv);
          ctx2.beginPath();
          ctx2.moveTo(backX, L.yN - hh * 0.45);
          ctx2.quadraticCurveTo(midX, L.yN - hh * 1.55, tipX + dir * laneW * 0.25, L.yN);
          ctx2.quadraticCurveTo(midX, L.yN + hh * 1.55, backX, L.yN + hh * 0.45);
          ctx2.quadraticCurveTo(xc + dir * slashLen * 0.16, L.yN, backX, L.yN - hh * 0.45);
          ctx2.closePath();
          ctx2.fill();
          /* 본체 — 흰빛으로 치솟는 검기 */
          ctx2.fillStyle = sg;
          ctx2.beginPath();
          ctx2.moveTo(backX, L.yN - hh * 0.24);
          ctx2.quadraticCurveTo(midX, L.yN - hh, tipX, L.yN);
          ctx2.quadraticCurveTo(midX, L.yN + hh, backX, L.yN + hh * 0.24);
          ctx2.quadraticCurveTo(xc + dir * slashLen * 0.16, L.yN, backX, L.yN - hh * 0.24);
          ctx2.closePath();
          ctx2.fill();
          /* 검기 심선 — 하얗게 */
          ctx2.strokeStyle = 'rgba(255,255,255,' + (0.95 * Math.pow(inv, 0.9)).toFixed(3) + ')';
          ctx2.lineWidth = Math.max(1.3, b.h * 0.11 * inv);
          ctx2.lineCap = 'round';
          ctx2.beginPath();
          ctx2.moveTo(backX + dir * 4, L.yN);
          ctx2.lineTo(tipX, L.yN);
          ctx2.stroke();
          ctx2.restore();

          /* 잔상 셰브론 파동 — 방향을 따라 밀려 나가는 화살표 3겹 */
          ctx2.save();
          ctx2.lineCap = 'round';
          ctx2.lineJoin = 'round';
          for (var gc = 0; gc < 3; gc++) {
            var gp = (p * 1.25 + gc * 0.30) % 1;
            var gx = xc + dir * (eW * 0.30 + gp * laneW * 2.3);
            var gs = b.h * (0.66 - gp * 0.30) * (perfect ? 1.1 : 1);
            var ga = Math.pow(1 - gp, 1.6) * inv * 0.95;
            /* 넓고 옅은 마젠타 겹 → 가는 흰 겹(글로우를 그림자 없이) */
            ctx2.globalAlpha = ga * 0.55;
            ctx2.strokeStyle = fade('#ff4f9e', 0.9);
            ctx2.lineWidth = Math.max(2.4, gs * 0.92);
            ctx2.beginPath();
            ctx2.moveTo(gx - dir * gs * 0.46, L.yN - gs * 0.66);
            ctx2.lineTo(gx + dir * gs * 0.46, L.yN);
            ctx2.lineTo(gx - dir * gs * 0.46, L.yN + gs * 0.66);
            ctx2.stroke();
            ctx2.globalAlpha = ga;
            ctx2.strokeStyle = (gc % 2 === 0) ? 'rgba(255,255,255,.96)' : fade('#ff9cd8', 0.96);
            ctx2.lineWidth = Math.max(1.6, gs * 0.40);
            ctx2.beginPath();
            ctx2.moveTo(gx - dir * gs * 0.46, L.yN - gs * 0.66);
            ctx2.lineTo(gx + dir * gs * 0.46, L.yN);
            ctx2.lineTo(gx - dir * gs * 0.46, L.yN + gs * 0.66);
            ctx2.stroke();
          }
          ctx2.restore();
        }
        ctx2.restore();
      }
      R.effects = keep;
    }

    /* ── 롱 노트 홀드 — 판정선 접촉점의 에너지 오라 + 위로 튀는 작은 불꽃 ──
       state[i] === 1(잡고 있는 중)인 롱 노트만 그린다. 파티클을 쌓지 않고
       시각(now)으로 위치를 계산해 메모리·부담이 0에 가깝다. */
    function drawHoldFx(L, holds, now, sk) {
      if (!holds || !holds.length) return;
      var ctx2 = ctx, b = barGeom(L), laneW = b.w / LANES;
      var skc = sk ? sk.s.color : null;
      ctx2.save();
      ctx2.globalCompositeOperation = 'lighter';
      for (var i = 0; i < holds.length; i++) {
        var hh = holds[i], n = hh.n || hh;
        /* 접촉점은 지금 시각의 곡선 레인(laneNow)을 따라간다 — 넓게 물결치는 롱노트에서도 불꽃이 리본 위에 있다 */
        var laneNow = (hh.laneNow != null) ? hh.laneNow : n.lane;
        var palH = longPal(n);
        var col = skc ? mixHex(palH.main, skc, 0.40) : palH.main;
        var eW = laneW * (n.w || 2);
        var xc = L.cx + ((laneNow + (n.w || 2) / 2) - LANES / 2) * laneW;
        var pulse = 0.5 + 0.5 * Math.sin(now * 14 + i * 1.7);
        /* 접촉점에서 위로 피어오르는 에너지 오라 */
        var auraH = Math.min(L.H * 0.17, Math.max(40, L.yN - L.yF) * 0.26) * (0.82 + 0.22 * pulse);
        var ag = ctx2.createLinearGradient(0, L.yN, 0, L.yN - auraH);
        ag.addColorStop(0, fade(col, 0.52 + 0.16 * pulse));
        ag.addColorStop(0.42, fade(col, 0.22));
        ag.addColorStop(1, fade(col, 0));
        ctx2.fillStyle = ag;
        ctx2.fillRect(xc - eW * 0.44, L.yN - auraH, eW * 0.88, auraH);
        /* 접촉점 코어 */
        var cr = eW * 0.68;
        var rg = ctx2.createRadialGradient(xc, L.yN, 0, xc, L.yN, cr);
        rg.addColorStop(0, 'rgba(255,255,255,' + (0.52 + 0.24 * pulse).toFixed(3) + ')');
        rg.addColorStop(0.45, fade(col, 0.40));
        rg.addColorStop(1, fade(col, 0));
        ctx2.fillStyle = rg;
        ctx2.fillRect(xc - cr, L.yN - cr, cr * 2, cr * 2);
        /* 맥동하는 접촉 링 */
        ctx2.strokeStyle = fade(col, 0.32 + 0.30 * pulse);
        ctx2.lineWidth = Math.max(1.2, b.h * 0.05);
        ctx2.beginPath();
        ctx2.ellipse(xc, L.yN, eW * (0.46 + 0.04 * pulse), b.h * (0.52 + 0.04 * pulse), 0, 0, 6.2832);
        ctx2.stroke();
        /* 위로 튀는 불꽃 5점 — now 로 위치를 계산(쌓지 않는다) */
        for (var k = 0; k < 5; k++) {
          var ph = (now * (1.65 + k * 0.21) + k * 0.37 + (n.lane || 0) * 0.13) % 1;
          var sx = xc + (prand((n.lane || 0) * 7 + k * 3.3) - 0.5) * eW * 0.78;
          var sy = L.yN - ph * auraH * 1.45;
          var sa = Math.pow(1 - ph, 1.8) * 0.92;
          ctx2.globalAlpha = sa;
          ctx2.fillStyle = (k % 2) ? '#ffffff' : col;
          var ss = 1.5 + 2.1 * (1 - ph);
          ctx2.beginPath();
          ctx2.moveTo(sx, sy - ss * 1.2); ctx2.lineTo(sx + ss * 0.5, sy);
          ctx2.lineTo(sx, sy + ss); ctx2.lineTo(sx - ss * 0.5, sy);
          ctx2.closePath(); ctx2.fill();
        }
        ctx2.globalAlpha = 1;
      }
      ctx2.restore();
    }

    /* ── 스킬 연출 ─────────────────────────────────────────────────────────
       콤보 구간에 닿으면 컷인 배너·레일 오로라·판정 바 색이 바뀌고 불꽃이 커진다.
       노트가 내려오는 트랙 가운데는 건드리지 않는다 — 배너는 트랙 꼭대기(yF) 위,
       빛은 트랙 뒤·화면 가장자리·레일 안쪽에만 겹힌다(노트는 그 위에 그려진다). */
    R.skill = null;
    R.fever = false;
    R.setFever = function (on) { R.fever = !!on; };
    R.startSkill = function (o) {
      o = o || {};
      R.skill = {
        id: o.id || 'skill', label: o.label || 'SKILL', sub: o.sub || '',
        color: o.color || '#ff3ea5', icon: o.icon || '✨',
        t0: performance.now() / 1000, dur: o.dur || 2.8,
        at: o.at || 0, seed: Math.random() * 6.2832
      };
      return R.skill.id;
    };
    R.clearSkill = function () { R.skill = null; R.fever = false; };
    R.skillState = function () {
      var s = R.skill;
      if (!s) return null;
      return { id: s.id, label: s.label, color: s.color, at: s.at,
               age: performance.now() / 1000 - s.t0, dur: s.dur };
    };
    function activeSkill(now) {
      var s = R.skill;
      if (!s) return null;
      var p = (now - s.t0) / s.dur;
      if (p < 0) return null;
      if (p > 1) { R.skill = null; return null; }
      return { s: s, p: p };
    }

    /* 컷인 배너 자리 — HUD 아래·트랙 꼭대기(yF) 위의 빈 띠.
       가로모드에서는 SCORE·곡 제목·자켓을 비켜 왼쪽에만, 세로모드에서는 HUD 아래 왼쪽에 둔다. */
    function skillBandRect(L) {
      var x = Math.max(6, L.W * 0.012);
      var top = Math.max(L.topPad * 0.55, L.H * 0.10);
      var avail = Math.max(34, L.yF - top - L.H * 0.012);
      var hh, w;
      if (L.portrait) {
        w = Math.min(L.W * 0.62, 300);
        hh = Math.min(avail, clamp(L.H * 0.105, 44, 96));
      } else {
        w = Math.min(L.W * 0.30, 250);          /* 가운데 제목·자켟을 가리지 않게 */
        hh = Math.min(avail, clamp(L.H * 0.16, 34, 74));
      }
      return { x: x, y: top, w: Math.max(104, w), h: Math.max(28, hh) };
    }

    function bandPath(ctx2, x, y, w, h, skew) {
      ctx2.beginPath();
      ctx2.moveTo(x + skew, y);
      ctx2.lineTo(x + w, y);
      ctx2.lineTo(x + w - skew, y + h);
      ctx2.lineTo(x, y + h);
      ctx2.closePath();
    }

    /* 트랙 뒤·가장자리 빛 — 노트보다 먼저 그려 늘 뒤에 깔린다 */
    function drawSkillBack(L, now, sk) {
      var fever = R.fever ? 1 : 0;
      if (!sk && !fever) return;
      var ctx2 = ctx, cx = L.cx;
      var col = sk ? sk.s.color : '#ff3ea5';
      var k = sk ? (sk.p < 0.14 ? sk.p / 0.14 : (sk.p > 0.84 ? (1 - sk.p) / 0.16 : 1)) : 1;
      k = clamp(k, 0, 1);
      var pulse = 0.5 + 0.5 * Math.sin(now * (sk ? 6.4 : 3.0));
      ctx2.save();
      ctx2.globalCompositeOperation = 'lighter';

      /* 무대 뒤 조명 — 스킬 색으로 맥동 */
      var bg = ctx2.createRadialGradient(cx, L.yN, L.H * 0.10, cx, L.yN, Math.max(L.W, L.H) * 0.9);
      bg.addColorStop(0, fade(col, (0.14 + 0.05 * pulse) * k + fever * 0.04));
      bg.addColorStop(0.55, fade(col, 0.05 * k));
      bg.addColorStop(1, fade(col, 0));
      ctx2.fillStyle = bg;
      ctx2.fillRect(0, 0, L.W, L.H);

      /* 화면 양옆 가장자리 네온 띠 */
      for (var side = 0; side < 2; side++) {
        var ex = side ? L.W : 0;
        var eg = ctx2.createLinearGradient(ex, 0, ex + (side ? -1 : 1) * L.W * 0.16, 0);
        eg.addColorStop(0, fade(col, (0.30 + 0.20 * pulse) * k + fever * 0.05));
        eg.addColorStop(1, fade(col, 0));
        ctx2.fillStyle = eg;
        ctx2.fillRect(side ? L.W - L.W * 0.16 : 0, 0, L.W * 0.16, L.H);
      }

      /* 레일 안쪽 오로라 — 트랙 가장자리를 따라 흐른다 */
      for (var s2 = 0; s2 < 2; s2++) {
        var sgn = s2 ? 1 : -1;
        var xA = cx + sgn * halfAt(L, L.yF);
        var xC = cx + sgn * halfAt(L, L.yN);
        var xD = cx + sgn * halfAt(L, L.yB);
        var wA = halfAt(L, L.yF) * 0.42, wC = halfAt(L, L.yN) * 0.26, wD = halfAt(L, L.yB) * 0.16;
        ctx2.beginPath();
        ctx2.moveTo(xA, L.yF);
        ctx2.lineTo(xA - sgn * wA, L.yF);
        ctx2.lineTo(xC - sgn * wC, L.yN);
        ctx2.lineTo(xD - sgn * wD, L.yB);
        ctx2.lineTo(xD, L.yB);
        ctx2.lineTo(xC, L.yN);
        ctx2.closePath();
        var ag = ctx2.createLinearGradient(0, L.yF, 0, L.yB);
        ag.addColorStop(0, fade(col, 0));
        ag.addColorStop(0.55, fade(col, 0.10 * k));
        ag.addColorStop(0.84, fade(col, (0.34 + 0.22 * pulse) * k));
        ag.addColorStop(1, fade(col, 0.10 * k));
        ctx2.fillStyle = ag;
        ctx2.fill();
      }

      /* 스킬 순간에만 — 위에서 내려오는 빛살 */
      if (sk) {
        var beams = 5;
        for (var i = 0; i < beams; i++) {
          var a0 = sk.s.seed + now * 0.6 + i * 6.2832 / beams;
          var sp = 0.05 + 0.02 * pulse;
          ctx2.beginPath();
          ctx2.moveTo(cx, L.yF * 0.45);
          ctx2.lineTo(cx + Math.cos(a0 - sp) * L.W * 1.2, L.H);
          ctx2.lineTo(cx + Math.cos(a0 + sp) * L.W * 1.2, L.H);
          ctx2.closePath();
          ctx2.fillStyle = fade(col, 0.05 * k);
          ctx2.fill();
        }
      }
      ctx2.restore();
    }

    /* 컷인 배너 — 슬라이드 인·아웃, 레이·아이콘·글자 */
    function drawSkillCutIn(L, now, sk) {
      if (!sk) return;
      var ctx2 = ctx, s = sk.s;
      var t = sk.p * s.dur;
      var inK = clamp(t / 0.32, 0, 1);
      var outK = clamp((s.dur - t) / 0.45, 0, 1);
      var vis = Math.min(inK, outK);
      if (vis <= 0.004) return;
      var ease = 1 - Math.pow(1 - inK, 3);
      var band = skillBandRect(L);
      var h = band.h, w = band.w;
      var skew = h * 0.38;
      var off = -(1 - ease) * (w * 0.5 + 56) - (1 - outK) * (w * 0.7 + 70);
      var x = band.x + off, y = band.y;
      var col = s.color;
      var flash = Math.max(0, 1 - t / 0.24);

      ctx2.save();
      ctx2.globalAlpha = vis;

      /* 레이 — 배너 뒤로 뻗는 빛살 */
      ctx2.save();
      ctx2.globalCompositeOperation = 'lighter';
      var rayN = 10;
      for (var i = 0; i < rayN; i++) {
        var a0 = s.seed + now * 0.45 + i * 6.2832 / rayN;
        ctx2.beginPath();
        ctx2.moveTo(x + h * 0.65, y + h * 0.5);
        ctx2.lineTo(x + h * 0.65 + Math.cos(a0) * w * 1.3, y + h * 0.5 + Math.sin(a0) * h * 2.4);
        ctx2.lineWidth = 2 + (i % 3) * 1.6;
        ctx2.strokeStyle = fade(col, 0.10 + 0.14 * flash);
        ctx2.stroke();
      }
      ctx2.restore();

      /* 배너 판 */
      bandPath(ctx2, x, y, w, h, skew);
      var pg = ctx2.createLinearGradient(x, y, x + w, y + h);
      pg.addColorStop(0, fade(col, 0.94));
      pg.addColorStop(0.5, fade(col, 0.62));
      pg.addColorStop(1, fade(col, 0.08));
      ctx2.fillStyle = pg;
      ctx2.shadowColor = fade(col, 0.95);
      ctx2.shadowBlur = 18 + 14 * flash;
      ctx2.fill();
      ctx2.shadowBlur = 0;
      bandPath(ctx2, x, y, w, h, skew);
      ctx2.strokeStyle = 'rgba(255,255,255,.86)';
      ctx2.lineWidth = Math.max(1.1, h * 0.028);
      ctx2.stroke();

      /* 아이콘 — 노래 아이콘이 빛나는 원 안에 */
      var ir = h * 0.33;
      var ix = x + skew * 0.42 + h * 0.62, iy = y + h * 0.5;
      ctx2.beginPath();
      ctx2.arc(ix, iy, ir, 0, 6.2832);
      var ig = ctx2.createRadialGradient(ix, iy, 1, ix, iy, ir);
      ig.addColorStop(0, 'rgba(255,255,255,.96)');
      ig.addColorStop(0.62, fade(col, 0.95));
      ig.addColorStop(1, fade(col, 0.22));
      ctx2.fillStyle = ig;
      ctx2.shadowColor = fade(col, 1);
      ctx2.shadowBlur = 16;
      ctx2.fill();
      ctx2.shadowBlur = 0;
      ctx2.font = 'bold ' + Math.round(ir * 1.1) + 'px system-ui,sans-serif';
      ctx2.textAlign = 'center';
      ctx2.textBaseline = 'middle';
      ctx2.fillStyle = '#2a0320';
      ctx2.fillText(s.icon || '✨', ix, iy + 1);

      /* 글자 — 배너 폭에 맞춰 줄인다 */
      var tx = ix + ir + h * 0.26;
      var maxW = (x + w - skew * 0.4) - tx - h * 0.14;
      var fs = Math.max(12, h * 0.42);
      ctx2.textAlign = 'left';
      while (fs > 10) {
        ctx2.font = 'italic 900 ' + Math.round(fs) + 'px system-ui,sans-serif';
        if (ctx2.measureText(s.label).width <= maxW) break;
        fs -= 1;
      }
      ctx2.save();
      ctx2.shadowColor = 'rgba(40,0,26,.65)';
      ctx2.shadowBlur = 8;
      ctx2.fillStyle = '#ffffff';
      ctx2.fillText(s.label, tx, y + h * (s.sub ? 0.40 : 0.50) + 1);
      var textRight = tx + ctx2.measureText(s.label).width;
      if (s.sub) {
        var fs2 = Math.max(9, Math.min(h * 0.24, fs * 0.6));
        ctx2.font = '800 ' + Math.round(fs2) + 'px system-ui,sans-serif';
        ctx2.fillStyle = 'rgba(255,255,255,.9)';
        ctx2.fillText(s.sub, tx, y + h * 0.755);
        textRight = Math.max(textRight, tx + ctx2.measureText(s.sub).width);
      }
      ctx2.restore();

      /* 오른쪽 아래 SKILL 표 — 글자와 겹칠 자리가 없으면 그리지 않는다 */
      var tagRight = x + w - skew * 0.55;
      if (tagRight - textRight > Math.max(26, h * 0.45)) {
        ctx2.save();
        ctx2.font = '900 ' + Math.round(Math.max(8, h * 0.15)) + 'px system-ui,sans-serif';
        ctx2.fillStyle = 'rgba(255,255,255,.62)';
        ctx2.textAlign = 'right';
        ctx2.textBaseline = 'middle';
        ctx2.fillText('S K I L L', tagRight, y + h * 0.86);
        ctx2.restore();
      }

      /* 흐르는 광택 */
      ctx2.save();
      bandPath(ctx2, x, y, w, h, skew);
      ctx2.clip();
      ctx2.globalCompositeOperation = 'lighter';
      var sw = w * 0.18;
      var shx = x + ((t / 0.75) % 1.35 - 0.15) * w;
      var sg = ctx2.createLinearGradient(shx, y, shx + sw, y + h);
      sg.addColorStop(0, 'rgba(255,255,255,0)');
      sg.addColorStop(0.5, 'rgba(255,255,255,.28)');
      sg.addColorStop(1, 'rgba(255,255,255,0)');
      ctx2.fillStyle = sg;
      ctx2.fillRect(x, y, w, h);
      ctx2.restore();

      ctx2.restore();
    }

    /* ── 클라이맥스 동시치기 표식 ─────────────────────────────────────────
       같은 시각에 왼손·오른손 두 노트가 내려오면, 두 노트를 잇는 은은한 가로
       연결선(금빛·시안)과 양끝 마름모를 그려 '두 손으로 같이'임을 한눈에 보인다.
       노트 뒤에 깔리도록 노트보다 먼저 그린다. */
    function drawPairLinks(L, notes, state, sync, now, look) {
      var map = {}, i, n, q, key;
      for (i = 0; i < notes.length; i++) {
        n = notes[i];
        if (!n || n.pair == null || n.type === 'long') continue;   /* X자 쌍 롱노트는 연결선 대신 리본 교차로 보여 준다 */
        if (state && state[i] === 2) continue;
        q = (n.t + sync - now) / look;
        if (q < -0.16 || q > 1.0) continue;
        (map[n.pair] = map[n.pair] || []).push({ n: n, q: Math.max(q, 0), i: i });
      }
      var ctx2 = ctx;
      for (key in map) {
        var g = map[key];
        if (g.length < 2) continue;
        var b0 = noteBox(L, g[0].n, g[0].q), b1 = noteBox(L, g[1].n, g[1].q);
        var left = b0.x < b1.x ? b0 : b1, right = b0.x < b1.x ? b1 : b0;
        var x0 = left.x + left.w, x1 = right.x;
        if (!(x1 > x0)) continue;
        var y = (b0.cy + b1.cy) / 2;
        var a = clamp(1 - Math.max(0, Math.max(g[0].q, g[1].q)) * 0.35, 0.35, 1);
        ctx2.save();
        /* 넓은 띠 — 두 손 줄임을 부드럽게 알린다 */
        var band = ctx2.createLinearGradient(x0, 0, x1, 0);
        band.addColorStop(0, 'rgba(255,215,106,' + (0.26 * a).toFixed(3) + ')');
        band.addColorStop(0.5, 'rgba(140,240,255,' + (0.34 * a).toFixed(3) + ')');
        band.addColorStop(1, 'rgba(255,215,106,' + (0.26 * a).toFixed(3) + ')');
        ctx2.fillStyle = band;
        ctx2.fillRect(x0, y - left.h * 0.42, x1 - x0, left.h * 0.84);
        /* 선 — 금빛→시안 */
        var ln = ctx2.createLinearGradient(x0, 0, x1, 0);
        ln.addColorStop(0, 'rgba(255,226,140,' + (0.85 * a).toFixed(3) + ')');
        ln.addColorStop(0.5, 'rgba(190,248,255,' + (0.85 * a).toFixed(3) + ')');
        ln.addColorStop(1, 'rgba(255,226,140,' + (0.85 * a).toFixed(3) + ')');
        ctx2.strokeStyle = ln;
        ctx2.lineWidth = Math.max(1.4, left.h * 0.16);
        ctx2.shadowColor = 'rgba(150,240,255,.9)';
        ctx2.shadowBlur = 10;
        ctx2.beginPath();
        ctx2.moveTo(x0, y); ctx2.lineTo(x1, y);
        ctx2.stroke();
        /* 양끝 마름모 — 동시 표식 */
        ctx2.shadowBlur = 6;
        ctx2.fillStyle = 'rgba(255,238,170,' + (0.95 * a).toFixed(3) + ')';
        var r = Math.max(2.6, left.h * 0.30);
        ctx2.beginPath();
        ctx2.moveTo(x0, y - r); ctx2.lineTo(x0 + r, y); ctx2.lineTo(x0, y + r); ctx2.lineTo(x0 - r, y);
        ctx2.closePath(); ctx2.fill();
        ctx2.beginPath();
        ctx2.moveTo(x1, y - r); ctx2.lineTo(x1 + r, y); ctx2.lineTo(x1, y + r); ctx2.lineTo(x1 - r, y);
        ctx2.closePath(); ctx2.fill();
        ctx2.restore();
      }
    }

    /* ── 프레임 ── */
    R.draw = function (o) {
      if (!R.W || !R.H) R.resize();
      var L = layout();
      var now = o.now || 0;
      var wall = performance.now() / 1000;
      var sk = activeSkill(wall);
      drawBg(L, now);
      drawSkillBack(L, wall, sk);
      drawTrack(L, { bpm: o.bpm, phase: o.phase, lookAhead: o.lookAhead }, now);
      drawJudgeLine(L, wall, o.pressed, sk);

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
        drawLong(L, n, now, look, state, sync, !!(state && state[i] === 1));
      }
      /* X자 쌍 롱노트 — 두 리본이 중앙에서 만나는 지점에 시안·마젠타가 부딪히는 십자 별빛 */
      for (i = 0; i < notes.length; i++) {
        n = notes[i];
        if (!isCrossLong(n) || !(n.lane <= 1)) continue;   /* 왼쪽 시작 리본 기준 한 번만 */
        var xt0 = n.t + sync, xt1 = (n.to || n.t) + sync;
        if (now < xt0 - 0.02 || now > xt1 + 0.15) continue;
        var xpr = proj(L, clamp((xt0 + (xt1 - xt0) * 0.5 - now) / look, -0.04, 1.0));
        var xlaneW = 2 * xpr.halfW / LANES;
        var xcx = L.cx, xcy = xpr.y;               /* 트랙 한가운데 = 레인 5~6 경계 */
        var xpulse = 0.75 + 0.25 * Math.sin(performance.now() / 1000 * 6.5);
        var xr = Math.max(10, xlaneW * 1.6) * xpulse;
        ctx.save();
        /* 부드러운 방사 빛 — 시안·마젠타가 섞인 흰빛 */
        var xg = ctx.createRadialGradient(xcx, xcy, 0, xcx, xcy, xr * 1.35);
        xg.addColorStop(0, 'rgba(255,255,255,.62)');
        xg.addColorStop(0.35, 'rgba(170,240,255,.28)');
        xg.addColorStop(0.62, 'rgba(255,150,225,.16)');
        xg.addColorStop(1, 'rgba(170,240,255,0)');
        ctx.globalCompositeOperation = 'lighter';
        ctx.fillStyle = xg;
        ctx.beginPath(); ctx.arc(xcx, xcy, xr * 1.35, 0, 6.2832); ctx.fill();
        /* 시안 세로 광선 · 마젠타 가로 광선 — 십자 별빛 */
        var vg = ctx.createLinearGradient(xcx, xcy - xr * 1.9, xcx, xcy + xr * 1.9);
        vg.addColorStop(0, 'rgba(120,238,255,0)');
        vg.addColorStop(0.5, 'rgba(215,252,255,.85)');
        vg.addColorStop(1, 'rgba(120,238,255,0)');
        ctx.strokeStyle = vg;
        ctx.lineCap = 'round';
        ctx.lineWidth = Math.max(1.4, xlaneW * 0.20);
        ctx.beginPath(); ctx.moveTo(xcx, xcy - xr * 1.9); ctx.lineTo(xcx, xcy + xr * 1.9); ctx.stroke();
        var hg2 = ctx.createLinearGradient(xcx - xr * 1.6, xcy, xcx + xr * 1.6, xcy);
        hg2.addColorStop(0, 'rgba(255,120,215,0)');
        hg2.addColorStop(0.5, 'rgba(255,225,246,.85)');
        hg2.addColorStop(1, 'rgba(255,120,215,0)');
        ctx.strokeStyle = hg2;
        ctx.lineWidth = Math.max(1.2, xlaneW * 0.14);
        ctx.beginPath(); ctx.moveTo(xcx - xr * 1.6, xcy); ctx.lineTo(xcx + xr * 1.6, xcy); ctx.stroke();
        ctx.restore();
        /* 가운데 흰 다이아몬드 코어 */
        var xd = Math.max(3.2, xlaneW * 0.46) * xpulse;
        ctx.save();
        ctx.fillStyle = 'rgba(255,255,255,.96)';
        ctx.beginPath();
        ctx.moveTo(xcx, xcy - xd); ctx.lineTo(xcx + xd * 0.7, xcy); ctx.lineTo(xcx, xcy + xd); ctx.lineTo(xcx - xd * 0.7, xcy);
        ctx.closePath(); ctx.fill();
        ctx.restore();
      }
      /* 클라이맥스 두 손 동시치기 — 노트 뒤에 연결선 */
      drawPairLinks(L, notes, state, sync, now, look);
      /* 일반 노트 — 먼 것부터 */
      for (i = notes.length - 1; i >= 0; i--) {
        n = notes[i];
        if (n.type === 'long') continue;
        if (state && state[i] === 2) continue;
        q = (n.t + sync - now) / look;
        if (q < -0.16 || q > 1.0) continue;
        var nfade = q < 0 ? 1 + q / 0.16 : 1;
        drawNote(L, n, Math.max(q, 0), { fade: nfade });
      }
      drawFx(L);
      /* 롱 노트를 잡고 있는 동안 — 접촉점 에너지 오라·불꽃 */
      var holds = [];
      if (state) {
        for (i = 0; i < notes.length; i++) {
          n = notes[i];
          if (!n || n.type !== 'long' || state[i] !== 1) continue;
          var ht0 = n.t + sync, ht1 = (n.to != null ? n.to : n.t) + sync;
          if (now < ht0 - 0.05 || now > ht1 + 0.25) continue;
          var hEnd = (n.endLane != null ? n.endLane : n.lane + Math.round(n.curve || 0));
          var hProg = (ht1 > ht0) ? clamp((now - ht0) / (ht1 - ht0), 0, 1) : 0;
          holds.push({ n: n, laneNow: clamp(lerp(n.lane, hEnd, hProg), 0, LANES - 2) });
        }
      }
      if (holds.length) drawHoldFx(L, holds, wall, sk);
      /* 레인 눌림 표시 */
      if (o.pressed && o.pressed.length) {
        ctx2Lanes(o.pressed, sk);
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
      /* 스킬 컷인 — 트랙 꼭대기 위 빈 띠에만 그린다(노트를 가리지 않는다) */
      if (sk) drawSkillCutIn(L, wall, sk);
    };

    /* 누른 레인 — 판정 바 아래 터치 패드 칸이 환하게 빛난다 */
    function ctx2Lanes(pressed, sk) {
      var ctx2 = ctx, L = layout();
      var col = sk ? sk.s.color : '#63d8ff';
      var y0 = L.yN - Math.min(30, (L.yN - L.yF) * 0.16);
      var pulse = 0.5 + 0.5 * Math.sin(performance.now() / 1000 * 9);
      ctx2.save();
      ctx2.globalCompositeOperation = 'lighter';
      for (var i = 0; i < pressed.length; i++) {
        var lane = pressed[i];
        if (lane == null || lane < 0 || lane >= LANES) continue;
        var a = laneEdges(L, lane, y0), b = laneEdges(L, lane, L.yB);
        var g = ctx2.createLinearGradient(0, y0, 0, L.yB);
        g.addColorStop(0, fade(col, 0.30 + 0.12 * pulse));
        g.addColorStop(0.22, fade(col, 0.16));
        g.addColorStop(1, fade(col, 0.40));
        ctx2.fillStyle = g;
        ctx2.beginPath();
        ctx2.moveTo(a.l + 1, y0);
        ctx2.lineTo(a.r - 1, y0);
        ctx2.lineTo(b.r - 1, L.yB);
        ctx2.lineTo(b.l + 1, L.yB);
        ctx2.closePath(); ctx2.fill();
        /* 누른 칸의 테두리도 밝게 */
        ctx2.strokeStyle = fade('#ffffff', 0.35 + 0.2 * pulse);
        ctx2.lineWidth = 1.4;
        ctx2.stroke();
        /* 판정 바 바로 아래를 덮는 밝은 띠 */
        var hb = laneEdges(L, lane, L.yN + L.barH * 0.5);
        var hg = ctx2.createLinearGradient(0, L.yN + L.barH * 0.5, 0, L.yN + L.barH * 0.5 + L.H * 0.07);
        hg.addColorStop(0, fade('#ffffff', 0.34));
        hg.addColorStop(1, fade(col, 0));
        ctx2.fillStyle = hg;
        ctx2.fillRect(hb.l + 1, L.yN + L.barH * 0.5, (hb.r - hb.l) - 2, L.H * 0.07);
      }
      ctx2.restore();
    }

    R.resize();
    return R;
  }

  root.RHYTHM_RENDER = { create: Renderer };
})(window);
