/* =============================================================================
   한판 땅따먹기 · app.js — 화면 전환·입력·게임 루프·저장·포털 관리자 연동
   -----------------------------------------------------------------------------
   · PC: 방향키/WASD · Space/Shift 그리기(자동 그리기 기본 ON)
   · 모바일: 캔버스 드래그(손가락 방향) + 하단 가상 D-패드(설정: 자동/항상/숨김)
   · window.PA_APPLY_IMG(map) — 포털 관리자 게임 그림(art:1~10) 적용(성인용 셋 포함,
     portal_admin.js 의 seeAdult 게이트를 그대로 따른다. 로그아웃 시 즉시 기본 그림으로)
   · CustomBG(내 사진 배경) — 기기 안 IndexedDB/localStorage 에만 저장(외부 전송 0)
   ============================================================================= */
(function (root) {
  'use strict';
  var E = root.LandEngine, R = root.LandRenderer, A = root.LandAudio;
  function $(s, r) { return (r || document).querySelector(s); }
  function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function fmt(n) { return Math.round(n || 0).toLocaleString('ko-KR'); }
  function clamp(v, a, b) { return v < a ? a : (v > b ? b : v); }

  var SET_KEY = 'land.set.v1', BEST_KEY = 'land.best.v1';
  var SET = { sound: true, casual: false, autoDraw: true, pad: 'auto' };
  var BEST = {};
  var cv, raf = 0, rt = 0;

  var state = {
    screen: 'home', subPrev: 'home', stageSel: 0, game: null,
    lastTs: 0, keys: {}, keyOrder: [], padDir: null, drawHeld: false,
    pt: { active: false, id: -1, x: 0, y: 0 }, pointerDir: null,
    touch: false, photoUrl: '', layout: null, resultShown: false,
    prefGrid: { w: 160, h: 120 }       /* 다음 판·홈에 쓸 격자 (세로 화면은 120×동적 높이) */
  };

  /* ── 저장 ───────────────────────────────────────────── */
  function loadSettings() {
    try {
      var r = JSON.parse(localStorage.getItem(SET_KEY) || 'null');
      if (r && typeof r === 'object') {
        if (typeof r.sound === 'boolean') SET.sound = r.sound;
        if (typeof r.casual === 'boolean') SET.casual = r.casual;
        if (typeof r.autoDraw === 'boolean') SET.autoDraw = r.autoDraw;
        if (r.pad === 'auto' || r.pad === 'on' || r.pad === 'off') SET.pad = r.pad;
        if (typeof r.stageSel === 'number') state.stageSel = clamp(r.stageSel | 0, 0, E.STAGES.length - 1);
      }
    } catch (e) {}
  }
  function saveSettings() {
    try { localStorage.setItem(SET_KEY, JSON.stringify({ sound: SET.sound, casual: SET.casual, autoDraw: SET.autoDraw, pad: SET.pad, stageSel: state.stageSel })); } catch (e) {}
  }
  function loadBest() {
    try { var b = JSON.parse(localStorage.getItem(BEST_KEY) || 'null'); if (b && typeof b === 'object') BEST = b; } catch (e) { BEST = {}; }
  }
  function saveBest(stageId, pct, score, rank) {
    var b = BEST[stageId], pctR = Math.round(pct * 10) / 10, improved = false;
    if (!b || pctR > (b.pct || 0) + 1e-9 || (Math.abs(pctR - (b.pct || 0)) < 1e-9 && score > (b.score || 0))) {
      improved = true;
      BEST[stageId] = { pct: pctR, score: Math.round(score), rank: rank || E.rankFor(pct) };
      try { localStorage.setItem(BEST_KEY, JSON.stringify(BEST)); } catch (e) {}
    }
    b = BEST[stageId];
    return { improved: improved, pct: b.pct, score: b.score, rank: b.rank };
  }

  /* ── 화면 전환 ──────────────────────────────────────── */
  var SCR = { home: 'scrHome', clear: 'scrClear', over: 'scrOver', pause: 'scrPause', help: 'scrHelp', set: 'scrSet' };
  function show(name) {
    state.screen = name;
    Object.keys(SCR).forEach(function (k) { var el = $('#' + SCR[k]); if (el) el.classList.toggle('hidden', SCR[k] !== SCR[name]); });
    document.body.classList.toggle('in-game', name === 'play' || name === 'pause' || name === 'clear' || name === 'over');
    if (state.game) state.game.paused = (name !== 'play');
    var pb = $('#btnPause'); if (pb) pb.textContent = (name === 'pause') ? '▶' : '⏸';
    if (name === 'play') { var h = $('#hint'); if (h && !state.touch) { h.classList.remove('gone'); clearTimeout(show._ht); show._ht = setTimeout(function () { h.classList.add('gone'); }, 8000); } }
  }
  function openSub(name) {
    if (state.screen !== 'help' && state.screen !== 'set') state.subPrev = state.screen;
    syncSettingsUI(); updateAdultBadge();
    show(name);
  }
  function closeSub() {
    var prev = state.subPrev || 'home';
    show(prev === 'help' || prev === 'set' ? 'home' : prev);
  }
  function goHome() {
    state.game = null; state.pointerDir = null; state.padDir = null; state.pt.active = false; state.drawHeld = false;
    state.keys = {}; state.keyOrder = [];
    buildStageGrid(); updateAdultBadge();
    paintHomeHud();
    show('home');
    layout();
  }
  function stageTitle(si) {
    var st = E.STAGES[si];
    return (window.innerWidth < 560) ? ((si + 1) + '. ' + st.name) : ('STAGE ' + (si + 1) + ' · ' + st.name);
  }
  function paintHomeHud() {
    var st = E.STAGES[state.stageSel];
    $('#stName').textContent = (window.innerWidth < 560) ? ('한판 땅따먹기') : ('한판 땅따먹기 · STAGE ' + (state.stageSel + 1) + ' ' + st.name);
    $('#timeTxt').textContent = '—'; $('#lives').textContent = '❤❤❤'; $('#scoreTxt').textContent = '0';
    $('#pctTxt').textContent = '0%'; $('#pctBar').style.width = '0%'; $('#pctBar').classList.remove('s');
    $('#timeBar').style.width = '100%'; $('#timeBox').classList.remove('warn');
  }

  function buildStageGrid() {
    var grid = $('#stageGrid'); if (!grid) return;
    grid.innerHTML = '';
    E.STAGES.forEach(function (st, i) {
      var b = document.createElement('button');
      b.type = 'button'; b.className = 'stg' + (i === state.stageSel ? ' sel' : '');
      b.setAttribute('data-stage', String(i));
      var best = BEST[st.id];
      var bst = best ? ('최고 ' + best.pct + '%' + (best.rank ? ' · ' + best.rank : '')) : '최고 —';
      b.innerHTML = '<span class="no">STAGE ' + (i + 1) + '</span><span class="nm">' + esc(st.name) + '</span><span class="bst' + (best && best.pct >= 80 ? ' s' : '') + '">' + esc(bst) + '</span>';
      b.addEventListener('click', function () { A.play('click'); startStage(i); });
      grid.appendChild(b);
    });
  }

  /* ── 게임 시작 ──────────────────────────────────────── */
  function startStage(si) {
    si = clamp(si | 0, 0, E.STAGES.length - 1);
    state.stageSel = si; state.resultShown = false;
    state.pointerDir = null; state.padDir = null; state.drawHeld = false;
    state.pt.active = false; state.pt.id = -1;
    state.keys = {}; state.keyOrder = [];
    if (si >= 4 && si <= 9) { /* nothing */ }
    saveSettings();
    R.setStage(si);
    var pg = state.prefGrid || { w: 160, h: 120 };
    state.game = E.createGame(si, { casual: SET.casual, autoDraw: SET.autoDraw, w: pg.w, h: pg.h });
    $$('#pad .pbtn, #padDraw').forEach(function (b) { b.classList.remove('on'); });
    hudReset();
    var st = E.STAGES[si];
    $('#stName').textContent = stageTitle(si);
    show('play');
    A.unlock();
    toast('STAGE ' + (si + 1) + ' · ' + st.name + ' 시작!', 'gold', 1600);
    layout();
  }

  /* ── 토스트 ─────────────────────────────────────────── */
  function toast(text, kind, ms) {
    var box = $('#toasts'); if (!box) return;
    while (box.children.length >= 4) box.removeChild(box.firstChild);
    var d = document.createElement('div');
    d.className = 'toast ' + (kind || '');
    d.textContent = text;
    box.appendChild(d);
    setTimeout(function () { d.classList.add('out'); setTimeout(function () { if (d.parentNode) d.parentNode.removeChild(d); }, 320); }, ms || 1250);
  }

  /* ── HUD ────────────────────────────────────────────── */
  var hudC = {};
  function setTxt(sel, v) { if (hudC[sel] !== v) { hudC[sel] = v; $(sel).textContent = v; } }
  function hudReset() { hudC = {}; }
  function updateHud(g) {
    if (!g) return;
    var pctN = Math.floor(g.percent + 1e-9);
    var pctW = clamp(g.percent, 0, 100);
    var pw = pctW.toFixed(1) + '%';
    if (hudC.bar !== pw) { hudC.bar = pw; $('#pctBar').style.width = pw; }
    var isS = pctW >= 90;
    if (hudC.barS !== isS) { hudC.barS = isS; $('#pctBar').classList.toggle('s', isS); }
    setTxt('#pctTxt', pctN + '%');
    var secs = Math.max(0, Math.ceil(g.timeLeft / 1000));
    setTxt('#timeTxt', String(secs));
    var warn = g.timeLeft <= 10000;
    if (hudC.warn !== warn) { hudC.warn = warn; $('#timeBox').classList.toggle('warn', warn); }
    var tw = clamp(g.timeLeft / g.timeTotal * 100, 0, 100).toFixed(1) + '%';
    if (hudC.tw !== tw) { hudC.tw = tw; $('#timeBar').style.width = tw; }
    var hearts = ''; for (var i = 0; i < g.startLives; i++) hearts += (i < g.lives) ? '❤' : '♡';
    setTxt('#lives', hearts);
    setTxt('#scoreTxt', fmt(g.score));
  }

  /* ── 이벤트 → 소리·토스트 ───────────────────────────── */
  function drain(g, ts) {
    var evs = g.drainEvents(); if (!evs.length) return;
    for (var i = 0; i < evs.length; i++) {
      var e = evs[i];
      switch (e.type) {
        case 'trailStart': A.play('trailStart'); break;
        case 'trailStep': A.play('tick'); break;
        case 'close':
          if (e.newly > 0) { A.play('claim'); toast('+' + e.newly + '칸 점령! ' + g.percent.toFixed(1) + '%', 'claim'); }
          break;
        case 'bossCapture': A.play('bossCapture'); toast('👑 보스 포획!', 'gold', 1600); break;
        case 'item': {
          var info = E.ITEM_INFO[e.kind] || { name: e.kind, label: '' };
          if (e.kind === 'FREEZE') A.play('freeze');
          else if (e.kind === 'SHIELD') A.play('shield');
          else A.play('item');
          toast('🎁 ' + info.name + ' · ' + info.label, 'item', 1500);
          break;
        }
        case 'hit': A.play('hit'); toast('💔 라이프 -1 (' + e.lives + ' 남음)', 'bad', 1500); break;
        case 'shield': A.play('shield'); toast('🛡 보호막이 막아냈다!', 'item', 1400); break;
        case 'timeup': A.play('timeup'); toast('⏰ 시간 초과! 라이프 -1', 'bad', 1500); break;
        case 'split': A.play('split'); toast('👥 보스 분열!', 'gold', 1500); break;
        case 'minionClear': A.play('minionClear'); break;
        case 'shoot': A.play('shoot'); break;
        case 'clear': break;        /* onClear 에서 팡파르 */
        case 'gameover': break;     /* onOver 에서 */
      }
    }
  }

  /* ── 결과 화면 ──────────────────────────────────────── */
  function onClear(g) {
    if (state.resultShown) return;
    state.resultShown = true;
    var si = g.stageIndex, st = E.STAGES[si];
    var best = saveBest(st.id, g.percent, g.score, g.rank);
    var rk = $('#clrRank'); rk.textContent = g.rank; rk.className = 'rk ' + g.rank;
    $('#clrTitle').textContent = 'STAGE ' + st.id + ' CLEAR! · ' + st.name;
    $('#clrPct').textContent = g.percent.toFixed(1) + '%';
    $('#clrScore').textContent = fmt(g.score);
    $('#clrTime').textContent = '+' + fmt(g.stats.timeBonus) + ' (' + Math.max(0, Math.ceil(g.timeLeft / 1000)) + '초 남김)';
    $('#clrBonus').textContent = '+' + fmt(g.stats.rankBonus) + ' (' + g.rank + ' 랭크' + (g.rank === 'PERFECT' ? ' · 100% 보너스' : '') + ')';
    $('#clrBest').textContent = best.improved ? ('★ 최고 기록 갱신! ' + best.pct + '% · ' + fmt(best.score)) : ('이 스테이지 최고 기록: ' + best.pct + '% · ' + fmt(best.score));
    $('#clrNext').textContent = si < E.STAGES.length - 1 ? '다음 스테이지 ▶' : '처음부터 다시 ▶';
    show('clear');
    A.play('clear');
    buildStageGrid();
  }
  function onOver(g) {
    if (state.resultShown) return;
    state.resultShown = true;
    var si = g.stageIndex, st = E.STAGES[si];
    var best = saveBest(st.id, g.percent, g.score, g.rank || '');
    $('#ovTitle').textContent = 'STAGE ' + st.id + ' · ' + st.name + ' — 라이프를 모두 잃었어요';
    $('#ovPct').textContent = '점령률 ' + g.percent.toFixed(1) + '%';
    $('#ovScore').textContent = fmt(g.score);
    $('#ovBest').textContent = best.improved ? ('★ 최고 기록 갱신! ' + best.pct + '%') : ('이 스테이지 최고 기록: ' + best.pct + '% · ' + fmt(best.score));
    show('over');
    A.play('gameover');
  }

  /* ── 입력 ───────────────────────────────────────────── */
  var KEYDIR = { ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right', w: 'up', a: 'left', s: 'down', d: 'right', W: 'up', A: 'left', S: 'down', D: 'right' };
  function lastHeldKey() {
    for (var i = state.keyOrder.length - 1; i >= 0; i--) if (state.keys[state.keyOrder[i]]) return state.keyOrder[i];
    return null;
  }
  function currentDir() {
    if (state.pointerDir) return state.pointerDir;
    if (state.padDir) return state.padDir;
    return lastHeldKey();
  }
  function dirFromPoint(cx, cy) {
    var g = state.game; if (!g) return null;
    var r = cv.getBoundingClientRect(); if (!r.width) return null;
    var gw = g.w || E.W, gh = g.h || E.H;
    var px = r.left + (g.player.x + 0.5) / gw * r.width;
    var py = r.top + (g.player.y + 0.5) / gh * r.height;
    var dx = cx - px, dy = cy - py, adx = Math.abs(dx), ady = Math.abs(dy);
    var dz = Math.min(r.width, r.height) * 0.055;
    if (Math.max(adx, ady) < dz) return null;
    return adx >= ady ? (dx > 0 ? 'right' : 'left') : (dy > 0 ? 'down' : 'up');
  }
  function bindInput() {
    window.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        if (state.screen === 'help' || state.screen === 'set') closeSub();
        else if (state.screen === 'pause') resume();
        else if (state.screen === 'play') pause();
        return;
      }
      if (e.key === ' ' || e.code === 'Space' || e.key === 'Shift') {
        if (state.screen === 'play') { state.drawHeld = true; e.preventDefault(); }
        else if ((e.key === ' ' || e.code === 'Space') && state.screen === 'home') { e.preventDefault(); startStage(state.stageSel); }
        return;
      }
      if (e.key === 'Enter' && state.screen === 'home') { startStage(state.stageSel); return; }
      var d = KEYDIR[e.key];
      if (d) {
        if (state.screen === 'play') e.preventDefault();
        if (!state.keys[d]) { state.keys[d] = true; state.keyOrder.push(d); }
      }
    });
    window.addEventListener('keyup', function (e) {
      if (e.key === ' ' || e.code === 'Space' || e.key === 'Shift') { state.drawHeld = false; return; }
      var d = KEYDIR[e.key]; if (d) state.keys[d] = false;
    });
    window.addEventListener('blur', function () {
      state.keys = {}; state.keyOrder = []; state.padDir = null; state.drawHeld = false;
      state.pt.active = false; state.pointerDir = null;
      $$('#pad .pbtn, #padDraw').forEach(function (b) { b.classList.remove('on'); });
    });
    window.addEventListener('pointerdown', function () { A.unlock(); }, { passive: true });

    /* 캔버스 드래그 — 손가락 방향으로 이동 */
    cv.addEventListener('pointerdown', function (e) {
      if (state.screen !== 'play') return;
      state.pt.active = true; state.pt.id = e.pointerId; state.pt.x = e.clientX; state.pt.y = e.clientY;
      try { cv.setPointerCapture(e.pointerId); } catch (err) {}
      e.preventDefault();
    });
    cv.addEventListener('pointermove', function (e) {
      if (!state.pt.active || e.pointerId !== state.pt.id) return;
      state.pt.x = e.clientX; state.pt.y = e.clientY;
      state.pointerDir = dirFromPoint(e.clientX, e.clientY);
      e.preventDefault();
    });
    function endPt(e) {
      if (e && e.pointerId != null && e.pointerId !== state.pt.id) return;
      state.pt.active = false; state.pointerDir = null;
    }
    cv.addEventListener('pointerup', endPt);
    cv.addEventListener('pointercancel', endPt);
    cv.addEventListener('lostpointercapture', endPt);

    /* 가상 D-패드 */
    $$('#pad .pbtn[data-dir]').forEach(function (btn) {
      var dir = btn.getAttribute('data-dir');
      btn.addEventListener('pointerdown', function (e) {
        e.preventDefault();
        if (state.screen !== 'play') return;
        state.padDir = dir; btn.classList.add('on');
        try { btn.setPointerCapture(e.pointerId); } catch (err) {}
      });
      function up() { if (state.padDir === dir) state.padDir = null; btn.classList.remove('on'); }
      btn.addEventListener('pointerup', up); btn.addEventListener('pointercancel', up); btn.addEventListener('lostpointercapture', up);
      btn.addEventListener('contextmenu', function (e) { e.preventDefault(); });
    });
    var pd = $('#padDraw');
    pd.addEventListener('pointerdown', function (e) {
      e.preventDefault(); state.drawHeld = true; pd.classList.add('on');
      try { pd.setPointerCapture(e.pointerId); } catch (err) {}
    });
    function pdUp() { state.drawHeld = false; pd.classList.remove('on'); }
    pd.addEventListener('pointerup', pdUp); pd.addEventListener('pointercancel', pdUp); pd.addEventListener('lostpointercapture', pdUp);
    pd.addEventListener('contextmenu', function (e) { e.preventDefault(); });

    document.addEventListener('visibilitychange', function () { if (document.hidden && state.screen === 'play') pause(); });
  }

  /* ── 일시정지/재개 ──────────────────────────────────── */
  function pause() {
    if (state.screen !== 'play' || !state.game) return;
    state.pointerDir = null; state.padDir = null; state.drawHeld = false; state.keys = {}; state.keyOrder = [];
    $('#pauseInfo').textContent = 'STAGE ' + (state.game.stageIndex + 1) + ' · ' + state.game.stage.name + ' — 점령률 ' + state.game.percent.toFixed(1) + '% · 점수 ' + fmt(state.game.score);
    show('pause');
  }
  function resume() {
    if (!state.game) { goHome(); return; }
    show('play');
  }

  /* ── 게임 루프 ──────────────────────────────────────── */
  function frame(ts) {
    raf = requestAnimationFrame(frame);
    var last = state.lastTs || ts; state.lastTs = ts;
    var dt = ts - last; if (!(dt > 0)) dt = 16; if (dt > 100) dt = 100;
    var g = state.game;
    if (state.screen === 'home' || !g) { R.drawCoverOnly(state.stageSel, ts); return; }
    if (state.screen === 'play') {
      if (state.pt.active) state.pointerDir = dirFromPoint(state.pt.x, state.pt.y);
      g.update(dt, { dir: currentDir(), draw: state.drawHeld });
      drain(g, ts);
      R.draw(g, ts);
      updateHud(g);
      if (g.status === 'clear') onClear(g);
      else if (g.status === 'gameover') onOver(g);
    } else {
      R.draw(g, ts);
      updateHud(g);
    }
  }

  /* ── 배치 ───────────────────────────────────────────── */
  /* 세로 화면: 상단 HUD 아래 ~ 하단 D-패드 바로 위를 꽉 채우는 세로형 격자(120 × 높이 동적).
     가로·데스크톱: 기존 4:3(160×120) 유지. 칸은 항상 정사각형(6px)이라 그림이 찌그러지지 않는다. */
  var PORTRAIT_W = 120, PORTRAIT_H_MIN = 140, PORTRAIT_H_MAX = 250;
  function layout() {
    var area = $('#stageArea'), fw = $('#fieldWrap'); if (!area || !fw) return;
    var touch = ('ontouchstart' in window) || (navigator.maxTouchPoints > 0) || (window.matchMedia && window.matchMedia('(pointer:coarse)').matches);
    state.touch = !!touch;
    var showPad = SET.pad === 'on' || (SET.pad === 'auto' && touch);
    var portrait = window.innerHeight >= window.innerWidth - 10;
    var padBelow = showPad && portrait;
    area.classList.toggle('with-pad', showPad);
    area.classList.toggle('portrait', padBelow);
    area.classList.toggle('overlay', showPad && !portrait);
    area.classList.toggle('noauto', !SET.autoDraw);
    var W = area.clientWidth, H = area.clientHeight;
    var pb = padBelow ? Math.max(46, Math.min(58, Math.floor(W * 0.142))) : 52;
    area.style.setProperty('--pb', pb + 'px');
    var padH = padBelow ? (pb * 2 + 6) : 0;   /* 2행 역티자(┴): 줄어든 한 행 높이만큼 게임 영역이 커진다 */
    var availW = Math.max(140, W - 12);
    var availH = Math.max(100, H - (padBelow ? 28 : 12) - padH);
    var prefW = portrait ? PORTRAIT_W : E.W;
    var prefH = portrait ? clamp(Math.round(PORTRAIT_W * availH / availW), PORTRAIT_H_MIN, PORTRAIT_H_MAX) : E.H;
    state.prefGrid = { w: prefW, h: prefH };
    var gw = prefW, gh = prefH;
    if (state.game) { gw = state.game.w; gh = state.game.h; }
    R.setGrid(gw, gh);
    var aspect = gw / gh;
    var w = Math.min(availW, availH * aspect);
    var h = w / aspect;
    w = Math.max(120, Math.floor(w)); h = Math.max(120, Math.floor(h));
    fw.style.width = w + 'px'; fw.style.height = h + 'px';
    R.resize(w, h);
    var hint = $('#hint'); if (hint) hint.style.display = touch ? 'none' : '';
    /* 좁은 화면에서는 HUD 제목을 짧게 */
    if (state.screen === 'home' || !state.game) paintHomeHud(); else $('#stName').textContent = stageTitle(state.game.stageIndex);
    state.layout = { w: w, h: h, pad: showPad, portrait: portrait, pb: pb, gw: gw, gh: gh, sw: document.documentElement.scrollWidth, sh: document.documentElement.scrollHeight };
  }

  /* ── 포털 관리자 게임 그림 (PA_APPLY_IMG) ───────────── */
  var artOverrides = {};   /* index(0~9) -> { url, img } */
  var lastSeeAdult = null;
  function applyArtMap(map) {
    map = map || {};
    var n, k;
    for (k in map) {
      if (k.indexOf('art:') !== 0) continue;
      n = parseInt(k.slice(4), 10) - 1;
      if (!(n >= 0 && n < E.STAGES.length)) continue;
      var url = map[k];
      var cur = artOverrides[n];
      if (cur && cur.url === url && cur.img) continue;
      artOverrides[n] = { url: url, img: null };
      R.setArtOverride(n, null);
      (function (nn, u) {
        var img = new Image();
        img.onload = function () {
          if (artOverrides[nn] && artOverrides[nn].url === u) { artOverrides[nn].img = img; R.setArtOverride(nn, img); }
        };
        img.onerror = function () {
          if (artOverrides[nn] && artOverrides[nn].url === u) { delete artOverrides[nn]; R.setArtOverride(nn, null); }
        };
        img.src = u;
      })(n, url);
    }
    for (var key in artOverrides) {
      n = +key;
      if (!map['art:' + (n + 1)]) { delete artOverrides[key]; R.setArtOverride(n, null); }
    }
    updateAdultBadge();
  }
  root.PA_APPLY_IMG = function (map) { try { applyArtMap(map || {}); } catch (e) {} };
  function seeAdultNow() { try { return !!(root.PortalAdmin && root.PortalAdmin.seeAdult && root.PortalAdmin.seeAdult()); } catch (e) { return false; } }
  function adultActive() {
    for (var k in artOverrides) { if (artOverrides[k] && /\/adult\//.test(artOverrides[k].url)) return true; }
    return false;
  }
  function updateAdultBadge() {
    var see = seeAdultNow();
    var hb = $('#homeBadge'); if (hb) hb.hidden = !(see && adultActive());
    var row = $('#adultRow'); if (row) {
      row.classList.toggle('hidden', !see);
      var t = $('#adultTxt');
      if (t && see) t.textContent = adultActive()
        ? '지금 성인용 그림 세트가 적용 중입니다 (관리자·성인입장 권한자에게만 보이며 로그아웃하면 즉시 기본 그림으로 돌아갑니다).'
        : '지금은 기본(건전) 그림입니다. 포털 관리자 → 게임 그림 → 한판 땅따먹기 → 🎨 이미지 셋에서 🌙 성인용을 고를 수 있어요.';
    }
  }
  function initAdminArt() {
    var PA = root.PortalAdmin;
    if (PA && PA.imgMap) { try { applyArtMap(PA.imgMap('land') || {}); } catch (e) {} }
    lastSeeAdult = seeAdultNow();
    updateAdultBadge();
  }
  function pollAdmin() {
    var PA = root.PortalAdmin; if (!PA) return;
    var see = seeAdultNow();
    if (see !== lastSeeAdult) {
      lastSeeAdult = see;
      try { applyArtMap(PA.imgMap ? (PA.imgMap('land') || {}) : {}); } catch (e) {}
      updateAdultBadge();
    }
  }

  /* ── 내 사진 배경 (CustomBG · 기기 전용) ────────────── */
  function setPhoto(url) {
    state.photoUrl = url || '';
    if (!url) { R.setCustomPhoto(null); return; }
    var img = new Image();
    img.onload = function () { if (state.photoUrl === url) R.setCustomPhoto(img); };
    img.onerror = function () {};
    img.src = url;
  }
  function openPhotoSheet() {
    if (!root.CustomBG) { toast('사진 배경을 쓸 수 없어요', 'bad'); return; }
    root.CustomBG.openSheet({
      game: 'land',
      onApply: function (url) { setPhoto(url); toast('🖼️ 내 사진이 숨겨진 그림이 됐어요', 'item', 1800); },
      onRestore: function () { setPhoto(''); toast('기본 그림으로 돌아왔어요', 'claim', 1500); }
    });
  }

  /* ── 설정 UI ────────────────────────────────────────── */
  function syncSettingsUI() {
    var s1 = $('#swSound'); if (s1) { s1.classList.toggle('on', SET.sound); s1.setAttribute('aria-checked', SET.sound ? 'true' : 'false'); }
    var s2 = $('#swCasual'); if (s2) { s2.classList.toggle('on', SET.casual); s2.setAttribute('aria-checked', SET.casual ? 'true' : 'false'); }
    var s3 = $('#swAuto'); if (s3) { s3.classList.toggle('on', SET.autoDraw); s3.setAttribute('aria-checked', SET.autoDraw ? 'true' : 'false'); }
    $$('#segPad button').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-pad') === SET.pad); });
    var pr = $('#btnPhoto'); if (pr) pr.textContent = state.photoUrl ? '바꾸기' : '고르기';
  }
  function applySettingLive() {
    A.setEnabled(SET.sound);
    if (state.game) { state.game.casual = SET.casual; state.game.autoDraw = SET.autoDraw; }
    saveSettings(); syncSettingsUI(); layout();
  }
  function bindUI() {
    $('#btnHome').addEventListener('click', function () { A.play('click'); goHome(); });
    $('#btnPause').addEventListener('click', function () { A.play('click'); if (state.screen === 'play') pause(); else if (state.screen === 'pause') resume(); });
    $('#btnHelp').addEventListener('click', function () { A.play('click'); openSub('help'); });
    $('#btnSet').addEventListener('click', function () { A.play('click'); openSub('set'); });
    $('#btnStart').addEventListener('click', function () { A.play('click'); startStage(state.stageSel); });
    $('#btnHomeHelp').addEventListener('click', function () { A.play('click'); openSub('help'); });
    $('#btnHomeSet').addEventListener('click', function () { A.play('click'); openSub('set'); });
    $('#btnHomePhoto').addEventListener('click', function () { A.play('click'); openPhotoSheet(); });

    $('#helpX').addEventListener('click', function () { A.play('click'); closeSub(); });
    $('#setX').addEventListener('click', function () { A.play('click'); closeSub(); });

    $('#swSound').addEventListener('click', function () { SET.sound = !SET.sound; applySettingLive(); A.play('click'); });
    $('#swCasual').addEventListener('click', function () { SET.casual = !SET.casual; applySettingLive(); A.play('click'); });
    $('#swAuto').addEventListener('click', function () { SET.autoDraw = !SET.autoDraw; applySettingLive(); A.play('click'); });
    $$('#segPad button').forEach(function (b) {
      b.addEventListener('click', function () { SET.pad = b.getAttribute('data-pad'); applySettingLive(); A.play('click'); });
    });
    $('#btnPhoto').addEventListener('click', function () { A.play('click'); openPhotoSheet(); });

    $('#clrNext').addEventListener('click', function () {
      A.play('click');
      var si = state.game ? state.game.stageIndex : state.stageSel;
      startStage(si < E.STAGES.length - 1 ? si + 1 : 0);
    });
    $('#clrRetry').addEventListener('click', function () { A.play('click'); startStage(state.game ? state.game.stageIndex : state.stageSel); });
    $('#clrHome').addEventListener('click', function () { A.play('click'); goHome(); });
    $('#ovRetry').addEventListener('click', function () { A.play('click'); startStage(state.game ? state.game.stageIndex : state.stageSel); });
    $('#ovHome').addEventListener('click', function () { A.play('click'); goHome(); });

    $('#psResume').addEventListener('click', function () { A.play('click'); resume(); });
    $('#psRetry').addEventListener('click', function () { A.play('click'); startStage(state.game ? state.game.stageIndex : state.stageSel); });
    $('#psHome').addEventListener('click', function () { A.play('click'); goHome(); });
    $('#psHelp').addEventListener('click', function () { A.play('click'); openSub('help'); });
    $('#psSet').addEventListener('click', function () { A.play('click'); openSub('set'); });
  }

  /* ── 시작 ───────────────────────────────────────────── */
  function boot() {
    cv = $('#cv');
    R.init(cv);
    loadSettings(); loadBest();
    if (root.PFS) {
      try { root.PFS.bind($('#btnFull')); } catch (e) {}
      try { root.PFS.onChange(function () { setTimeout(layout, 30); }); } catch (e) {}
    }
    A.setEnabled(SET.sound);
    bindUI(); bindInput();
    syncSettingsUI();
    buildStageGrid();
    paintHomeHud();
    show('home');
    layout();
    initAdminArt();
    if (root.CustomBG) { try { root.CustomBG.applyActive('land', function (url) { if (url) setPhoto(url); }); } catch (e) {} }
    requestAnimationFrame(frame);
    setInterval(pollAdmin, 700);
    window.addEventListener('resize', function () { clearTimeout(rt); rt = setTimeout(layout, 60); });
    window.addEventListener('orientationchange', function () { clearTimeout(rt); rt = setTimeout(layout, 150); });
    setTimeout(layout, 200);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();

  /* ── 시험용 훅 ──────────────────────────────────────── */
  root.LAND_APP = {
    startStage: startStage, show: show, goHome: goHome, pause: pause, resume: resume, layout: layout, openSub: openSub, closeSub: closeSub,
    toast: toast,
    state: function () {
      var g = state.game;
      return {
        screen: state.screen, stageSel: state.stageSel, hasGame: !!g,
        percent: g ? g.percent : 0, claimed: g ? g.claimed : 0, score: g ? g.score : 0, lives: g ? g.lives : 0,
        status: g ? g.status : '', timeLeft: g ? g.timeLeft : 0, timeTotal: g ? g.timeTotal : 0,
        drawing: g ? g.player.drawing : false, px: g ? g.player.x : -1, py: g ? g.player.y : -1,
        gw: g ? g.w : 0, gh: g ? g.h : 0,
        trail: g ? g.player.trail.length : 0, gridVer: g ? g.gridVer : 0,
        bosses: g ? g.bosses.length : 0, bullets: g ? g.bullets.length : 0, items: g ? g.items.length : 0,
        rank: g ? g.rank : '', freeze: g ? g.freeze : 0, speedT: g ? g.speedT : 0, shield: g ? !!g.shield : false,
        invincible: g ? g.invincible : 0, paused: g ? g.paused : false, hitFlash: g ? g.hitFlash : 0
      };
    },
    game: function () { return state.game; },
    settings: function () { return { sound: SET.sound, casual: SET.casual, autoDraw: SET.autoDraw, pad: SET.pad }; },
    best: function () { return JSON.parse(JSON.stringify(BEST)); },
    art: function () { var o = {}; for (var k in artOverrides) o[k] = { url: artOverrides[k].url, loaded: !!artOverrides[k].img }; return o; },
    adultBadge: function () { var b = $('#homeBadge'); return !!(b && !b.hidden); },
    photoUrl: function () { return state.photoUrl; },
    layoutInfo: function () {
      var fw = $('#fieldWrap').getBoundingClientRect(), area = $('#stageArea').getBoundingClientRect(), pad = $('#pad').getBoundingClientRect();
      var pd = $('#padDraw'), pdr = pd.getBoundingClientRect();
      var g = state.game;
      return { fw: { l: fw.left, t: fw.top, w: fw.width, h: fw.height, r: fw.right, b: fw.bottom },
        area: { l: area.left, t: area.top, w: area.width, h: area.height, r: area.right, b: area.bottom },
        pad: { l: pad.left, t: pad.top, w: pad.width, h: pad.height, r: pad.right, b: pad.bottom },
        padShown: getComputedStyle($('#padWrap')).display !== 'none',
        padDraw: { l: pdr.left, t: pdr.top, w: pdr.width, h: pdr.height, r: pdr.right, b: pdr.bottom },
        padDrawShown: getComputedStyle(pd).display !== 'none' && getComputedStyle($('#padWrap')).display !== 'none',
        grid: g ? { w: g.w, h: g.h } : { w: state.prefGrid.w, h: state.prefGrid.h },
        prefGrid: { w: state.prefGrid.w, h: state.prefGrid.h },
        iw: innerWidth, ih: innerHeight, sw: document.documentElement.scrollWidth, sh: document.documentElement.scrollHeight,
        dpr: devicePixelRatio, cw: cv.width, ch: cv.height, touch: state.touch };
    }
  };
})(typeof window !== 'undefined' ? window : this);
