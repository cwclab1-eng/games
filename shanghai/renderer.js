/* =============================================================================
   한판 상하이 — 마작패 렌더러 (renderer.js)  · Canvas 2D
   -----------------------------------------------------------------------------
   · 고해상도 입체 마작패: 아이보리 상아 윗면 + 옥빛 옆면(베벨) + 층별 드롭섀도우
     + 전통 문양(만수 한자·아라비아 숫자 / 통수 동그라미 / 삭수 대나무(1삭=참새) /
       풍패·삼원패 한자 / 화패 색꽃과 글자)
   · 스프라이트 캐시(kind × 자유패흐림 × 크기) → 모바일에서도 부드럽게.
   · 선택 황금빛 림, 힌트 펄스, 매칭 버스트 파티클, 불일치 쉐이크, 제거 잔상.
   ============================================================================= */
(function (root) {
  'use strict';
  var TAU = Math.PI * 2;
  var SERIF = '"Noto Serif KR","Noto Serif CJK KR","Nanum Myeongjo","Batang","Songti SC","SimSun",serif';
  var SANS = '"Pretendard","Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",system-ui,sans-serif';

  function rr(c, x, y, w, h, r) {
    r = Math.min(r, w / 2, h / 2);
    c.beginPath();
    c.moveTo(x + r, y); c.lineTo(x + w - r, y); c.quadraticCurveTo(x + w, y, x + w, y + r);
    c.lineTo(x + w, y + h - r); c.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
    c.lineTo(x + r, y + h); c.quadraticCurveTo(x, y + h, x, y + h - r);
    c.lineTo(x, y + r); c.quadraticCurveTo(x, y, x + r, y);
    c.closePath();
  }

  /* ── 패 문양 ─────────────────────────────────────────────────────────── */
  var CN = ['一', '二', '三', '四', '五', '六', '七', '八', '九'];
  var DOT_LAYOUT = {
    1: [[0.5, 0.5, 1.9]],
    2: [[0.5, 0.26, 1.0], [0.5, 0.74, 1.0]],
    3: [[0.27, 0.2, 0.95], [0.5, 0.5, 0.95], [0.73, 0.8, 0.95]],
    4: [[0.3, 0.29, 1], [0.7, 0.29, 1], [0.3, 0.71, 1], [0.7, 0.71, 1]],
    5: [[0.27, 0.24, 0.92], [0.73, 0.24, 0.92], [0.5, 0.5, 1.05], [0.27, 0.76, 0.92], [0.73, 0.76, 0.92]],
    6: [[0.32, 0.18, 0.9], [0.68, 0.18, 0.9], [0.32, 0.5, 0.9], [0.68, 0.5, 0.9], [0.32, 0.82, 0.9], [0.68, 0.82, 0.9]],
    7: [[0.26, 0.16, 0.8], [0.5, 0.24, 0.8], [0.74, 0.32, 0.8], [0.32, 0.6, 0.85], [0.68, 0.6, 0.85], [0.32, 0.86, 0.85], [0.68, 0.86, 0.85]],
    8: [[0.32, 0.12, 0.78], [0.68, 0.12, 0.78], [0.32, 0.37, 0.78], [0.68, 0.37, 0.78], [0.32, 0.63, 0.78], [0.68, 0.63, 0.78], [0.32, 0.89, 0.78], [0.68, 0.89, 0.78]],
    9: [[0.24, 0.2, 0.8], [0.5, 0.2, 0.8], [0.76, 0.2, 0.8], [0.24, 0.5, 0.8], [0.5, 0.5, 0.8], [0.76, 0.5, 0.8], [0.24, 0.8, 0.8], [0.5, 0.8, 0.8], [0.76, 0.8, 0.8]]
  };
  var STICK_LAYOUT = {
    2: [[0.35, 0.5, 0.62], [0.65, 0.5, 0.62]],
    3: [[0.5, 0.26, 0.38], [0.34, 0.72, 0.4], [0.66, 0.72, 0.4]],
    4: [[0.32, 0.29, 0.42], [0.68, 0.29, 0.42], [0.32, 0.72, 0.42], [0.68, 0.72, 0.42]],
    5: [[0.26, 0.24, 0.36], [0.74, 0.24, 0.36], [0.5, 0.5, 0.38], [0.26, 0.76, 0.36], [0.74, 0.76, 0.36]],
    6: [[0.28, 0.27, 0.4], [0.5, 0.27, 0.4], [0.72, 0.27, 0.4], [0.28, 0.74, 0.4], [0.5, 0.74, 0.4], [0.72, 0.74, 0.4]],
    7: [[0.5, 0.17, 0.28], [0.26, 0.5, 0.36], [0.5, 0.5, 0.36], [0.74, 0.5, 0.36], [0.26, 0.83, 0.3], [0.5, 0.83, 0.3], [0.74, 0.83, 0.3]],
    8: [[0.2, 0.3, 0.46], [0.4, 0.3, 0.46], [0.6, 0.3, 0.46], [0.8, 0.3, 0.46], [0.2, 0.74, 0.46], [0.4, 0.74, 0.46], [0.6, 0.74, 0.46], [0.8, 0.74, 0.46]],
    9: [[0.24, 0.2, 0.28], [0.5, 0.2, 0.28], [0.76, 0.2, 0.28], [0.24, 0.5, 0.28], [0.5, 0.5, 0.28], [0.76, 0.5, 0.28], [0.24, 0.8, 0.28], [0.5, 0.8, 0.28], [0.76, 0.8, 0.28]]
  };
  var DOT_COLS = ['#1d5aa8', '#1c8a4c', '#c22b2b'];
  var WINDS = { wE: '東', wS: '南', wW: '西', wN: '北' };
  var DRAGONS = { dR: '中', dG: '發' };
  var BONUS = {
    fsp: ['春', '#e2558f'], fsu: ['夏', '#1c9b88'], fau: ['秋', '#d8671f'], fwi: ['冬', '#3f79c2'],
    hpl: ['梅', '#c03c68'], hor: ['蘭', '#7a55c0'], hch: ['菊', '#c98d1c'], hba: ['竹', '#26904e']
  };

  function drawDot(a, x, y, r, col) {
    a.beginPath(); a.arc(x, y, r, 0, TAU); a.fillStyle = '#ffffff'; a.fill();
    a.lineWidth = Math.max(1.1, r * 0.42); a.strokeStyle = col; a.stroke();
    a.beginPath(); a.arc(x, y, r * 0.36, 0, TAU); a.fillStyle = col; a.fill();
    a.beginPath(); a.arc(x, y, r * 0.11, 0, TAU); a.fillStyle = '#ffffff'; a.fill();
  }
  function drawStick(a, x, y, len, sw, col) {
    var g = a.createLinearGradient(x - sw, 0, x + sw, 0);
    g.addColorStop(0, col); g.addColorStop(0.45, 'rgba(255,255,255,0.35)'); g.addColorStop(0.55, col); g.addColorStop(1, col);
    a.fillStyle = col;
    rr(a, x - sw / 2, y - len / 2, sw, len, sw / 2); a.fill();
    a.fillStyle = 'rgba(255,255,255,0.35)';
    rr(a, x - sw * 0.3, y - len / 2 + sw * 0.3, sw * 0.24, len * 0.72, sw * 0.12); a.fill();
    /* 마디 */
    a.strokeStyle = 'rgba(0,40,20,0.55)'; a.lineWidth = Math.max(1, sw * 0.18);
    var n1 = y - len * 0.17, n2 = y + len * 0.17;
    a.beginPath(); a.moveTo(x - sw * 0.5, n1); a.lineTo(x + sw * 0.5, n1); a.moveTo(x - sw * 0.5, n2); a.lineTo(x + sw * 0.5, n2); a.stroke();
    a.strokeStyle = 'rgba(0,50,25,0.4)'; a.lineWidth = Math.max(0.8, sw * 0.1);
    rr(a, x - sw / 2, y - len / 2, sw, len, sw / 2); a.stroke();
  }
  function drawMan(a, n, w, h) {
    /* 아라비아 숫자 (작게, 모서리) */
    a.fillStyle = 'rgba(46,68,104,0.9)';
    a.font = '800 ' + (h * 0.17).toFixed(1) + 'px ' + SANS;
    a.textAlign = 'right'; a.textBaseline = 'top';
    a.fillText(String(n), w * 0.9, h * 0.05);
    /* 한자 숫자 + 萬 */
    a.textAlign = 'center'; a.textBaseline = 'middle';
    a.fillStyle = '#14345e';
    a.font = '900 ' + (h * 0.38).toFixed(1) + 'px ' + SERIF;
    a.fillText(CN[n - 1], w * 0.5, h * 0.335);
    a.fillStyle = '#b3222b';
    a.font = '900 ' + (h * 0.36).toFixed(1) + 'px ' + SERIF;
    a.fillText('萬', w * 0.5, h * 0.71);
  }
  function drawPin(a, n, w, h) {
    var lay = DOT_LAYOUT[n], i;
    if (n === 1) {
      var cx = w * 0.5, cy = h * 0.5, R = w * 0.33;
      a.beginPath(); a.arc(cx, cy, R, 0, TAU); a.fillStyle = '#fff'; a.fill();
      a.lineWidth = R * 0.24; a.strokeStyle = '#1d5aa8'; a.stroke();
      a.beginPath(); a.arc(cx, cy, R * 0.6, 0, TAU); a.lineWidth = R * 0.2; a.strokeStyle = '#c22b2b'; a.stroke();
      a.beginPath(); a.arc(cx, cy, R * 0.24, 0, TAU); a.fillStyle = '#1c8a4c'; a.fill();
      a.beginPath(); a.arc(cx, cy, R * 0.09, 0, TAU); a.fillStyle = '#fff'; a.fill();
      return;
    }
    var base = Math.min(w, h) * 0.105;
    for (i = 0; i < lay.length; i++) {
      var p = lay[i];
      var col = DOT_COLS[(i + n) % 3];
      if (n === 5 && i === 2) col = '#c22b2b';
      drawDot(a, w * p[0], h * p[1], base * p[2], col);
    }
  }
  function drawSou(a, n, w, h) {
    if (n === 1) {
      /* 1삭 — 전통대로 참새 한 마리 */
      var cx = w * 0.5, cy = h * 0.56;
      var bw = w * 0.26, bh = h * 0.2;
      a.fillStyle = '#1c8a4c';
      a.beginPath(); a.ellipse(cx - w * 0.03, cy, bw, bh, -0.28, 0, TAU); a.fill();
      /* 배 */
      a.fillStyle = 'rgba(255,255,255,0.55)';
      a.beginPath(); a.ellipse(cx - w * 0.02, cy + bh * 0.32, bw * 0.66, bh * 0.5, -0.28, 0, TAU); a.fill();
      /* 날개 */
      a.fillStyle = '#0f5f36';
      a.beginPath(); a.ellipse(cx - w * 0.14, cy - h * 0.01, bw * 0.62, bh * 0.42, -0.6, 0, TAU); a.fill();
      /* 머리 */
      a.fillStyle = '#c22b2b';
      a.beginPath(); a.arc(cx + w * 0.2, cy - h * 0.17, w * 0.115, 0, TAU); a.fill();
      /* 부리 */
      a.fillStyle = '#d99a1f';
      a.beginPath(); a.moveTo(cx + w * 0.3, cy - h * 0.19); a.lineTo(cx + w * 0.43, cy - h * 0.145); a.lineTo(cx + w * 0.3, cy - h * 0.11); a.closePath(); a.fill();
      /* 꼬리 */
      a.strokeStyle = '#0f5f36'; a.lineWidth = Math.max(1.2, w * 0.045); a.lineCap = 'round';
      a.beginPath(); a.moveTo(cx - w * 0.22, cy + h * 0.05); a.lineTo(cx - w * 0.4, cy + h * 0.2); a.stroke();
      a.beginPath(); a.moveTo(cx - w * 0.2, cy + h * 0.08); a.lineTo(cx - w * 0.36, cy + h * 0.26); a.stroke();
      /* 눈 */
      a.fillStyle = '#1b1b1b'; a.beginPath(); a.arc(cx + w * 0.23, cy - h * 0.19, w * 0.028, 0, TAU); a.fill();
      /* 다리 */
      a.strokeStyle = '#705020'; a.lineWidth = Math.max(1, w * 0.028);
      a.beginPath(); a.moveTo(cx - w * 0.02, cy + bh * 0.9); a.lineTo(cx - w * 0.05, cy + h * 0.32); a.stroke();
      a.beginPath(); a.moveTo(cx + w * 0.06, cy + bh * 0.9); a.lineTo(cx + w * 0.1, cy + h * 0.32); a.stroke();
      /* 가지 */
      a.strokeStyle = '#6b4a22'; a.lineWidth = Math.max(1.4, w * 0.04);
      a.beginPath(); a.moveTo(w * 0.06, cy + h * 0.33); a.quadraticCurveTo(w * 0.5, cy + h * 0.4, w * 0.94, cy + h * 0.3); a.stroke();
      return;
    }
    var lay = STICK_LAYOUT[n], i;
    var sw = Math.min(w, h) * 0.115;
    for (i = 0; i < lay.length; i++) {
      var p = lay[i];
      var col = (n === 5 && i === 2) ? '#c22b2b' : (n === 9 && i === 4 ? '#c22b2b' : (i % 2 ? '#1b8a4c' : '#177a43'));
      drawStick(a, w * p[0], h * p[1], h * p[2], sw, col);
    }
  }
  function drawWind(a, kind, w, h) {
    a.textAlign = 'center'; a.textBaseline = 'middle';
    a.fillStyle = '#17356a';
    a.font = '900 ' + (h * 0.52).toFixed(1) + 'px ' + SERIF;
    a.fillText(WINDS[kind], w * 0.5, h * 0.52);
    a.strokeStyle = 'rgba(23,53,106,0.25)'; a.lineWidth = 1;
    rr(a, w * 0.14, h * 0.1, w * 0.72, h * 0.8, w * 0.1); a.stroke();
  }
  function drawDragon(a, kind, w, h) {
    if (kind === 'dB') {
      a.strokeStyle = '#1d5aa8'; a.lineWidth = Math.max(2, w * 0.08);
      rr(a, w * 0.14, h * 0.1, w * 0.72, h * 0.8, w * 0.1); a.stroke();
      a.lineWidth = Math.max(1, w * 0.035);
      rr(a, w * 0.24, h * 0.19, w * 0.52, h * 0.62, w * 0.06); a.stroke();
      return;
    }
    a.textAlign = 'center'; a.textBaseline = 'middle';
    a.fillStyle = kind === 'dR' ? '#c02222' : '#1a8045';
    a.font = '900 ' + (h * 0.52).toFixed(1) + 'px ' + SERIF;
    a.fillText(DRAGONS[kind], w * 0.5, h * 0.52);
  }
  function drawBonus(a, kind, w, h) {
    var info = BONUS[kind];
    var col = info[1];
    var cx = w * 0.5, cy = h * 0.47;
    /* 꽃잎 6장 */
    for (var i = 0; i < 6; i++) {
      var an = i / 6 * TAU - Math.PI / 2;
      a.save(); a.translate(cx + Math.cos(an) * w * 0.27, cy + Math.sin(an) * w * 0.27); a.rotate(an + Math.PI / 2);
      a.fillStyle = col; a.globalAlpha = 0.92;
      a.beginPath(); a.ellipse(0, 0, w * 0.115, w * 0.19, 0, 0, TAU); a.fill();
      a.restore();
    }
    a.globalAlpha = 1;
    /* 가운데 흰 원 + 글자 */
    a.beginPath(); a.arc(cx, cy, w * 0.29, 0, TAU); a.fillStyle = '#fffdf3'; a.fill();
    a.lineWidth = Math.max(1.2, w * 0.04); a.strokeStyle = col; a.stroke();
    a.fillStyle = col; a.textAlign = 'center'; a.textBaseline = 'middle';
    a.font = '900 ' + (h * 0.29).toFixed(1) + 'px ' + SERIF;
    a.fillText(info[0], cx, cy + h * 0.012);
    /* 아래 작은 표식 */
    a.fillStyle = 'rgba(120,90,50,0.65)';
    a.font = '800 ' + (h * 0.085).toFixed(1) + 'px ' + SANS;
    a.fillText(kind.charAt(0) === 'f' ? '계절' : '화초', w * 0.5, h * 0.9);
  }

  function paintFace(a, kind, w, h) {
    var k0 = kind.charAt(0), n = parseInt(kind.slice(1), 10);
    if (k0 === 'm') return drawMan(a, n, w, h);
    if (k0 === 'p') return drawPin(a, n, w, h);
    if (k0 === 's') return drawSou(a, n, w, h);
    if (k0 === 'w') return drawWind(a, kind, w, h);
    if (k0 === 'd') return drawDragon(a, kind, w, h);
    if (k0 === 'f' || k0 === 'h') return drawBonus(a, kind, w, h);
  }

  /* ── 패 스프라이트 (윗면 + 옥빛 옆면 베벨) ───────────────────────────── */
  function makeSprite(kind, tw, th, ex, dpr, dim) {
    var cw = Math.ceil((tw + ex) * dpr), ch = Math.ceil((th + ex) * dpr);
    var cv = document.createElement('canvas');
    cv.width = cw; cv.height = ch;
    var a = cv.getContext('2d');
    a.setTransform(dpr, 0, 0, dpr, 0, 0);
    var r = tw * 0.13;
    /* 옥빛 옆면(두께) — 오른쪽·아래로 비져 나온 3D 블록 */
    var gSide = a.createLinearGradient(0, 0, 0, th + ex);
    gSide.addColorStop(0, '#2c9d77'); gSide.addColorStop(0.5, '#1c7a5b'); gSide.addColorStop(1, '#0e4c3a');
    a.fillStyle = gSide;
    rr(a, 0, 0, tw + ex, th + ex, r); a.fill();
    /* 옆면 줄무늬 음영 */
    a.fillStyle = 'rgba(0,0,0,0.16)';
    rr(a, tw * 0.5, th * 0.6, tw * 0.5 + ex, th * 0.4 + ex, r * 0.8); a.fill();
    /* 아이보리 윗면 */
    var gFace = a.createLinearGradient(0, 0, 0, th);
    gFace.addColorStop(0, '#fffef9'); gFace.addColorStop(0.55, '#f8f1e0'); gFace.addColorStop(1, '#eadfc4');
    a.fillStyle = gFace;
    rr(a, 0, 0, tw, th, r); a.fill();
    /* 테두리 */
    a.strokeStyle = 'rgba(130,100,54,0.42)'; a.lineWidth = Math.max(1, tw * 0.028);
    rr(a, a.lineWidth / 2, a.lineWidth / 2, tw - a.lineWidth, th - a.lineWidth, r); a.stroke();
    /* 왼쪽·위 하이라이트 */
    a.strokeStyle = 'rgba(255,255,255,0.85)'; a.lineWidth = Math.max(1, tw * 0.022);
    a.beginPath(); a.moveTo(r * 0.5, th * 0.06); a.lineTo(tw - r * 0.6, th * 0.06); a.stroke();
    a.beginPath(); a.moveTo(tw * 0.05, r * 0.5); a.lineTo(tw * 0.05, th - r * 0.6); a.stroke();
    /* 안쪽 얇은 금선 */
    a.strokeStyle = 'rgba(176,140,72,0.24)'; a.lineWidth = Math.max(0.8, tw * 0.018);
    rr(a, tw * 0.075, th * 0.045, tw * 0.85, th * 0.91, r * 0.62); a.stroke();
    /* 문양 */
    a.save();
    paintFace(a, kind, tw, th);
    a.restore();
    /* 자유패 아님 흐림 */
    if (dim) {
      a.fillStyle = 'rgba(8,16,26,0.50)';
      rr(a, 0, 0, tw + ex, th + ex, r); a.fill();
    }
    return cv;
  }

  /* ── 렌더러 ───────────────────────────────────────────────────────────── */
  function create(canvas) {
    var ctx = canvas.getContext('2d');
    var cssW = 0, cssH = 0, dpr = 1;
    var board = null, order = [], M = null;
    var sprites = new Map();
    var view = { hilite: true, selected: -1, hint: null, matchable: null, freeArr: null };
    var ghosts = [], parts = [], rings = [], pops = [], shakes = {};
    var viewPulse = 0;

    function resize() {
      var r = canvas.getBoundingClientRect();
      cssW = Math.max(50, r.width); cssH = Math.max(50, r.height);
      dpr = Math.min(root.devicePixelRatio || 1, 2.5);
      canvas.width = Math.round(cssW * dpr); canvas.height = Math.round(cssH * dpr);
      sprites.clear();
      if (board) layout();
    }
    function layout() {
      if (!board) { M = null; return; }
      var d = board.dims;
      var maxZ = d.maxZ || 0;
      var zs = 0.105, exF = 0.115, aspect = 1.36;
      var margin = Math.max(6, Math.min(cssW, cssH) * 0.018);
      var WC = d.w + 2 * zs * maxZ + 2 * exF;
      var HC = aspect * (d.h + 2 * zs * maxZ) + 2 * exF;
      var ux = Math.min((cssW - 2 * margin) / WC, (cssH - 2 * margin) / HC);
      ux = Math.max(4, ux);
      var uy = ux * aspect;
      var tw = 2 * ux, th = 2 * uy, ex = 2 * exF * ux;
      var widthPx = ux * WC, heightPx = ux * HC;
      var sx = 2 * zs * ux, sy = 2 * zs * uy;
      M = {
        ux: ux, uy: uy, tw: tw, th: th, ex: ex, sx: sx, sy: sy, maxZ: maxZ,
        ox: margin + (cssW - widthPx) / 2 + maxZ * sx,
        oy: margin + (cssH - heightPx) / 2 + maxZ * sy
      };
      sprites.clear();
    }
    function tilePos(t) {
      return { x: M.ox + t.x * M.ux - t.z * M.sx, y: M.oy + t.y * M.uy - t.z * M.sy };
    }
    function setBoard(b) {
      board = b;
      ghosts = []; parts = []; rings = []; pops = []; shakes = {};
      view.selected = -1; view.hint = null; view.matchable = null;
      order = [];
      for (var i = 0; i < b.tiles.length; i++) order.push(i);
      order.sort(function (a, c) {
        var A = b.tiles[a], C = b.tiles[c];
        return (A.z - C.z) || (A.y - C.y) || (A.x - C.x);
      });
      layout();
    }
    function spriteFor(kind, dim) {
      var key = kind + (dim ? '|d' : '') + '|' + Math.round(M.tw) + 'x' + Math.round(M.th) + '|' + dpr;
      var sp = sprites.get(key);
      if (!sp) { sp = makeSprite(kind, M.tw, M.th, M.ex, dpr, dim); sprites.set(key, sp); }
      return sp;
    }
    function hit(px, py) {
      if (!M || !board) return -1;
      var t = board.tiles;
      for (var k = order.length - 1; k >= 0; k--) {
        var i = order[k];
        if (!t[i].alive) continue;
        var p = tilePos(t[i]);
        if (px >= p.x && px <= p.x + M.tw + M.ex * 0.6 && py >= p.y && py <= p.y + M.th + M.ex * 0.6) return i;
      }
      return -1;
    }
    function tileCenter(i) {
      var t = board.tiles[i], p = tilePos(t);
      return { x: p.x + M.tw / 2, y: p.y + M.th / 2 };
    }
    function addBurst(x, y, n, col) {
      for (var i = 0; i < n; i++) {
        var a = Math.random() * TAU, sp = 40 + Math.random() * 190;
        parts.push({ x: x, y: y, vx: Math.cos(a) * sp, vy: Math.sin(a) * sp - 40, life: 0.55 + Math.random() * 0.35, max: 0.9, size: 2 + Math.random() * 3.4, col: col || (Math.random() < 0.5 ? '#ffe07a' : '#fff6cf') });
      }
      rings.push({ x: x, y: y, r: 6, max: Math.min(M.tw, M.th) * 1.5, life: 0.4, dur: 0.4, col: col || 'rgba(255,224,120,' });
    }
    function addGhost(i) {
      var t = board.tiles[i], p = tilePos(t);
      ghosts.push({ kind: t.kind, x: p.x, y: p.y, t: 0, dur: 0.32, dim: false });
    }
    function addPop(x, y, text, col) { pops.push({ x: x, y: y, text: text, t: 0, dur: 0.85, col: col || '#ffe27a' }); }
    function shake(i) { shakes[i] = 0.36; }

    function draw(now, dt) {
      if (!M || !board) return;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, cssW, cssH);
      var t = board.tiles;
      viewPulse += dt;
      /* 보드 그림자 판 */
      var d = board.dims;
      var bx = M.ox - M.tw * 0.3, by = M.oy - M.th * 0.25;
      var bw = d.w * M.ux + M.tw * 1.1, bh = d.h * M.uy + M.th * 0.9;
      ctx.save();
      ctx.fillStyle = 'rgba(0,0,0,0.26)';
      rr(ctx, bx + 4, by + 6 + M.tw * 0.18, bw, bh, M.tw * 0.4); ctx.fill();
      ctx.restore();

      var sel = view.selected;
      var hint = view.hint;
      var pulse = 0.5 + 0.5 * Math.sin(viewPulse * 6.5);
      for (var k = 0; k < order.length; k++) {
        var i = order[k];
        var tile = t[i];
        if (!tile.alive) continue;
        var p = tilePos(tile);
        if (shakes[i] > 0) {
          shakes[i] -= dt;
          p.x += Math.sin(shakes[i] * 62) * M.tw * 0.09 * Math.min(1, shakes[i] * 4);
        }
        var free = view.freeArr ? view.freeArr[i] : 1;
        var dim = view.hilite && !free;
        /* 층별 드롭섀도우 */
        var sh = 1.6 + tile.z * 1.25;
        ctx.fillStyle = 'rgba(0,0,0,' + (0.26 - tile.z * 0.02) + ')';
        rr(ctx, p.x + sh, p.y + sh * 1.5, M.tw + M.ex, M.th + M.ex, M.tw * 0.13); ctx.fill();
        /* 패 */
        ctx.drawImage(spriteFor(tile.kind, dim), p.x, p.y, M.tw + M.ex, M.th + M.ex);
        /* 선택 — 황금빛 림 글로우 */
        if (i === sel) {
          ctx.save();
          ctx.shadowColor = 'rgba(255,210,90,0.95)'; ctx.shadowBlur = Math.max(8, M.tw * 0.32);
          ctx.strokeStyle = '#ffd85e'; ctx.lineWidth = Math.max(2, M.tw * 0.07);
          rr(ctx, p.x, p.y, M.tw, M.th, M.tw * 0.13); ctx.stroke();
          ctx.restore();
          ctx.strokeStyle = 'rgba(255,248,210,0.9)'; ctx.lineWidth = Math.max(1, M.tw * 0.03);
          rr(ctx, p.x + 2, p.y + 2, M.tw - 4, M.th - 4, M.tw * 0.1); ctx.stroke();
        }
        /* 선택한 패와 짝이 맞는 자유패 — 은은한 초록 링 */
        if (sel >= 0 && i !== sel && view.matchable && view.matchable[i]) {
          ctx.save();
          ctx.strokeStyle = 'rgba(140,255,190,' + (0.45 + 0.35 * pulse).toFixed(2) + ')';
          ctx.lineWidth = Math.max(1.4, M.tw * 0.045);
          ctx.shadowColor = 'rgba(120,255,180,0.8)'; ctx.shadowBlur = Math.max(4, M.tw * 0.18);
          rr(ctx, p.x + 1, p.y + 1, M.tw - 2, M.th - 2, M.tw * 0.12); ctx.stroke();
          ctx.restore();
        }
        /* 힌트 — 두 패에 번쩍이는 링 + 위쪽 화살표 */
        if (hint && (i === hint[0] || i === hint[1])) {
          ctx.save();
          ctx.strokeStyle = 'rgba(120,225,255,' + (0.55 + 0.45 * pulse).toFixed(2) + ')';
          ctx.lineWidth = Math.max(2, M.tw * 0.065);
          ctx.shadowColor = 'rgba(110,220,255,0.95)'; ctx.shadowBlur = Math.max(8, M.tw * 0.3);
          rr(ctx, p.x - 2, p.y - 2, M.tw + 4, M.th + 4, M.tw * 0.15); ctx.stroke();
          ctx.restore();
          var ay = p.y - M.tw * 0.18 + Math.sin(viewPulse * 7 + (i === hint[0] ? 0 : 1)) * M.tw * 0.1;
          ctx.fillStyle = 'rgba(140,235,255,0.95)';
          ctx.beginPath();
          ctx.moveTo(p.x + M.tw * 0.5, ay + M.tw * 0.26); ctx.lineTo(p.x + M.tw * 0.3, ay); ctx.lineTo(p.x + M.tw * 0.7, ay);
          ctx.closePath(); ctx.fill();
        }
      }
      /* 제거 잔상 — 위로 떠오르며 사라짐 */
      for (var g = ghosts.length - 1; g >= 0; g--) {
        var gh = ghosts[g];
        gh.t += dt;
        var u = gh.t / gh.dur;
        if (u >= 1) { ghosts.splice(g, 1); continue; }
        var sc = 1 + u * 0.16;
        var w2 = M.tw * sc, h2 = M.th * sc;
        ctx.globalAlpha = 1 - u * u;
        ctx.drawImage(spriteFor(gh.kind, false), gh.x - (w2 - M.tw) / 2, gh.y - (h2 - M.th) / 2 - u * M.th * 0.35, w2 + M.ex, h2 + M.ex);
        ctx.globalAlpha = 1;
      }
      /* 파티클 */
      for (var q = parts.length - 1; q >= 0; q--) {
        var pt = parts[q];
        pt.life -= dt; pt.x += pt.vx * dt; pt.y += pt.vy * dt; pt.vy += 420 * dt;
        if (pt.life <= 0) { parts.splice(q, 1); continue; }
        ctx.globalAlpha = Math.max(0, Math.min(1, pt.life / pt.max * 1.4));
        ctx.fillStyle = pt.col;
        ctx.beginPath(); ctx.arc(pt.x, pt.y, pt.size * (0.5 + pt.life), 0, TAU); ctx.fill();
      }
      ctx.globalAlpha = 1;
      for (var r = rings.length - 1; r >= 0; r--) {
        var rg = rings[r];
        rg.life -= dt;
        if (rg.life <= 0) { rings.splice(r, 1); continue; }
        var uu = 1 - rg.life / rg.dur;
        ctx.strokeStyle = rg.col + (1 - uu).toFixed(2) + ')';
        ctx.lineWidth = Math.max(1.5, M.tw * 0.06 * (1 - uu));
        ctx.beginPath(); ctx.arc(rg.x, rg.y, rg.r + (rg.max - rg.r) * (1 - Math.pow(1 - uu, 2)), 0, TAU); ctx.stroke();
      }
      /* 점수 팝업 */
      for (var pp = pops.length - 1; pp >= 0; pp--) {
        var po = pops[pp];
        po.t += dt;
        if (po.t >= po.dur) { pops.splice(pp, 1); continue; }
        var pu = po.t / po.dur;
        ctx.globalAlpha = 1 - pu * pu;
        ctx.font = '900 ' + Math.max(12, M.tw * 0.52).toFixed(1) + 'px ' + SANS;
        ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
        ctx.lineWidth = Math.max(2, M.tw * 0.09); ctx.strokeStyle = 'rgba(20,16,8,0.75)';
        ctx.strokeText(po.text, po.x, po.y - pu * M.th * 0.8);
        ctx.fillStyle = po.col; ctx.fillText(po.text, po.x, po.y - pu * M.th * 0.8);
      }
      ctx.globalAlpha = 1;
    }

    return {
      resize: resize,
      setBoard: setBoard,
      setView: function (v) { for (var k in v) view[k] = v[k]; },
      getView: function () { return view; },
      draw: draw,
      hit: hit,
      tileCenter: tileCenter,
      rectOf: function (i) { var t = board.tiles[i], p = tilePos(t); return { x: p.x, y: p.y, w: M.tw + M.ex, h: M.th + M.ex }; },
      tilePosOf: function (i) { return tilePos(board.tiles[i]); },
      addBurst: addBurst, addGhost: addGhost, addPop: addPop, shake: shake,
      clearFx: function () { ghosts = []; parts = []; rings = []; pops = []; shakes = {}; },
      metrics: function () { return M; },
      size: function () { return { w: cssW, h: cssH }; },
      pulseNow: function () { return viewPulse; }
    };
  }

  root.SH_RENDER = { create: create, SERIF: SERIF };
})(window);
