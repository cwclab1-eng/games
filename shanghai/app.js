/* =============================================================================
   한판 상하이 — 화면·진행·입력·저장·포털 연동 (app.js)
   -----------------------------------------------------------------------------
   · 스테이지 선택(12) → 플레이(캔버스 장면 + 마작패 판) → 클리어/기록
   · HUD: 스테이지 · 점수 · 남은 패 · 짝 가능 · 오락실 타이머 바 · 도움말/설정/전체화면
   · 도구 막대: 힌트(💡) 되돌리기(↩️) 섞기(🔀) 새 판(🔄) 배경(🖼️) 자유패 강조(✨)
   · 저장(localStorage — 이 기기 안에만): 최고 기록 · 설정 · 배경 선택 · 내 사진
   · 포털 연동: portal_fullscreen(PFS) · portal_presence · portal_admin(PA_APPLY_IMG)
     — 관리자 [🎴 게임 그림] bg:1~12 로 스테이지 배경 교체 · 성인용 세트는
       portal_admin 의 seeAdult() 게이트를 그대로 따른다(로그아웃 시 즉시 해제).
   ============================================================================= */
(function (root) {
  'use strict';
  var E = root.SH_ENGINE, LAY = root.SHANGHAI_LAYOUTS, SC = root.SH_SCENES, RD = root.SH_RENDER, AU = root.SH_AUDIO;
  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function fmtTime(sec) {
    sec = Math.max(0, Math.floor(sec || 0));
    var m = Math.floor(sec / 60), s = sec % 60;
    return (m < 10 ? '0' : '') + m + ':' + (s < 10 ? '0' : '') + s;
  }
  function fmtNum(n) { return Math.round(n || 0).toLocaleString('en-US'); }

  var SAVE_KEY = 'hanshanghai.save.v1', PHOTO_KEY = 'hanshanghai.photo.v1', BG_KEY = 'hanshanghai.bg.v1';

  /* ── 저장 ─────────────────────────────────────────────────────────────── */
  var save = { best: {}, settings: { sound: true, hilite: true }, mode: 'full' };
  var bgChoice = {};       /* stageId -> 'theme:<id>' | 'photo' */
  var photoUrl = '';
  function loadStore() {
    try { var s = JSON.parse(localStorage.getItem(SAVE_KEY) || 'null'); if (s) { save.best = s.best || {}; save.settings = Object.assign({ sound: true, hilite: true }, s.settings || {}); save.mode = s.mode === 'light' ? 'light' : 'full'; } } catch (e) {}
    try { bgChoice = JSON.parse(localStorage.getItem(BG_KEY) || '{}') || {}; } catch (e) { bgChoice = {}; }
    try { photoUrl = localStorage.getItem(PHOTO_KEY) || ''; } catch (e) { photoUrl = ''; }
  }
  function persist() { try { localStorage.setItem(SAVE_KEY, JSON.stringify(save)); } catch (e) {} }
  function persistBg() { try { localStorage.setItem(BG_KEY, JSON.stringify(bgChoice)); } catch (e) {} }

  /* ── 상태 ─────────────────────────────────────────────────────────────── */
  var state = {
    screen: 'select', stageIdx: 0, mode: 'full', board: null,
    selected: -1, hint: null, hintUntil: 0,
    score: 0, combo: 0, lastMatchAt: 0, elapsed: 0, par: 480,
    hintsUsed: 0, undos: 0, shuffles: 0, matched: 0,
    undoStack: [], cleared: false, paused: false,
    freeArr: null, pairs: 0
  };
  var adminBg = {};        /* stageId -> 그림 주소 (포털 관리자 bg:1~12) */
  var imgCache = {};
  var modalKind = null;
  var R = null, sceneCtx = null;
  var sceneT = 0, lastTs = 0, lastScene = 0, lastHud = 0, lastAdminSync = 0, lastAdultState = null;
  var sceneSize = { w: 0, h: 0, dpr: 1 };

  function getImg(url) {
    var im = imgCache[url];
    if (!im) {
      im = new Image(); im.decoding = 'async';
      im.onload = function () { if (state.screen === 'select') drawSelectThumbs(); };
      im.src = url; imgCache[url] = im;
    }
    return im;
  }
  function drawCover(c, img, W, H) {
    var iw = img.naturalWidth || img.width, ih = img.naturalHeight || img.height;
    if (!iw || !ih) return;
    var sc = Math.max(W / iw, H / ih), dw = iw * sc, dh = ih * sc;
    c.drawImage(img, (W - dw) / 2, (H - dh) / 2, dw, dh);
  }

  /* ── 배경 결정 ────────────────────────────────────────────────────────── */
  function currentBg() {
    var st = LAY[state.stageIdx];
    var url = adminBg[st.id];
    if (url) return { type: 'image', url: url, theme: st.theme, src: 'admin' };
    var ch = bgChoice[st.id] || '';
    if (ch === 'photo' && photoUrl) return { type: 'image', url: photoUrl, theme: st.theme, src: 'photo' };
    if (ch.indexOf('theme:') === 0 && SC.has(ch.slice(6))) return { type: 'scene', theme: ch.slice(6), src: 'choice' };
    return { type: 'scene', theme: st.theme, src: 'stage' };
  }
  function bgForStage(st) {
    var url = adminBg[st.id];
    if (url) return { type: 'image', url: url, theme: st.theme };
    var ch = bgChoice[st.id] || '';
    if (ch === 'photo' && photoUrl) return { type: 'image', url: photoUrl, theme: st.theme };
    if (ch.indexOf('theme:') === 0 && SC.has(ch.slice(6))) return { type: 'scene', theme: ch.slice(6) };
    return { type: 'scene', theme: st.theme };
  }

  /* ── 포털 관리자 그림(PA_APPLY_IMG) · 성인용 게이트 ──────────────────── */
  function adultSeen() {
    try { return !!(root.PortalAdmin && root.PortalAdmin.seeAdult && root.PortalAdmin.seeAdult()); } catch (e) { return false; }
  }
  root.PA_APPLY_IMG = function (map) {
    /* 포털 관리자 [🎴 게임 그림] — bg:1~12 → 스테이지 배경.
       성인용 게이트: 관리자가 아니고(성인입장 권한도 없고) adult 셋이 걸려 있으면 받지 않는다. */
    var allow = true;
    try {
      var PA = root.PortalAdmin;
      if (PA && PA.seeAdult && !PA.seeAdult() && PA.setForViewer && PA.setForViewer('shanghai') === 'adult') allow = false;
    } catch (e) {}
    adminBg = {};
    if (allow && map) {
      for (var k in map) {
        var m = /^bg:(\d+)$/.exec(k);
        if (m && map[k]) adminBg[+m[1]] = map[k];
      }
    }
    if (state.screen === 'select') drawSelectThumbs();
    if (modalKind === 'bg') renderBgSheet();
  };
  function syncAdminImg(force) {
    var PA = root.PortalAdmin;
    if (!PA || !PA.imgMap) return;
    var see = adultSeen();
    if (!force && see === lastAdultState) return;
    lastAdultState = see;
    var map = {};
    try { map = PA.imgMap('shanghai') || {}; } catch (e) { map = {}; }
    if (typeof root.PA_APPLY_IMG === 'function') root.PA_APPLY_IMG(map);
  }
  function applyAdultSet() {
    var PA = root.PortalAdmin;
    if (!PA || !PA.seeAdult || !PA.seeAdult()) { showToast('관리자만 쓸 수 있어요'); return; }
    try { PA.applyImageSet('adult', ['shanghai'], 'device'); } catch (e) {}
    syncAdminImg(true);
    showToast('🌙 성인용 배경 세트를 적용했어요 (관리자 전용)');
  }
  function revertAdultSet() {
    var PA = root.PortalAdmin;
    if (!PA) return;
    try { PA.applyImageSet('general', ['shanghai'], 'device'); } catch (e) {}
    syncAdminImg(true);
    showToast('🌿 기본 동양화 배경으로 되돌렸어요');
  }

  /* ── 토스트 · 배너 ────────────────────────────────────────────────────── */
  var toastT = 0;
  function showToast(text, ms) {
    var el = $('toast'); if (!el) return;
    el.textContent = text; el.classList.add('show');
    clearTimeout(toastT); toastT = setTimeout(function () { el.classList.remove('show'); }, ms || 1900);
  }
  function showBanner(text) { var el = $('banner'); el.textContent = text; el.classList.remove('hidden'); }
  function hideBanner() { $('banner').classList.add('hidden'); }
  function showStuck() {
    showBanner('짝이 없어요! 🔀 섞기를 눌러 주세요');
    $('btnShuffle').classList.add('pulse');
  }
  function hideStuck() { $('btnShuffle').classList.remove('pulse'); hideBanner(); }

  /* ── 스테이지 선택 화면 ───────────────────────────────────────────────── */
  function bestText(stageId) {
    var r = save.best[stageId + ':' + state.mode];
    if (!r) return '';
    return '최고 ' + fmtTime(r.time) + ' · ' + fmtNum(r.score) + '점';
  }
  function isCleared(stageId) { return !!save.best[stageId + ':' + state.mode]; }
  function drawThumb(cv, st) {
    var c = cv.getContext('2d'), W = cv.width, H = cv.height;
    var bg = bgForStage(st);
    c.clearRect(0, 0, W, H);
    if (bg.type === 'image') {
      var im = getImg(bg.url);
      c.fillStyle = '#0a1a16'; c.fillRect(0, 0, W, H);
      if (im.complete && im.naturalWidth) drawCover(c, im, W, H); else SC.draw(c, W, H, st.theme, 0);
    } else {
      SC.draw(c, W, H, bg.theme, 0);
    }
  }
  function drawSelectThumbs() {
    var cvs = document.querySelectorAll('#stageGrid canvas');
    for (var i = 0; i < cvs.length; i++) {
      var st = LAY[+cvs[i].getAttribute('data-th')];
      if (st) drawThumb(cvs[i], st);
    }
  }
  function renderSelect() {
    $('scrSelect').classList.remove('hidden');
    $('scrPlay').classList.add('hidden');
    var grid = $('stageGrid'); grid.innerHTML = '';
    var cleared = 0;
    LAY.forEach(function (st, idx) {
      var done = isCleared(st.id); if (done) cleared++;
      var card = document.createElement('div');
      card.className = 'stage-card' + (done ? ' cleared' : '');
      card.setAttribute('data-stage', st.id);
      card.setAttribute('role', 'button');
      card.setAttribute('tabindex', '0');
      card.setAttribute('aria-label', '스테이지 ' + st.id + ' ' + st.name + ' 시작');
      card.innerHTML = '<canvas width="320" height="200" data-th="' + idx + '"></canvas>' +
        '<span class="no">STAGE ' + (st.id < 10 ? '0' : '') + st.id + '</span>' +
        (done ? '<span class="done">✔ 클리어</span>' : '') +
        '<div class="info"><span class="name">' + esc(st.name) + '</span><span class="sub">' + esc(st.sub) + '</span><span class="best">' + esc(bestText(st.id)) + '</span></div>';
      card.addEventListener('click', function () { startStage(idx); });
      card.addEventListener('keydown', function (ev) { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); startStage(idx); } });
      grid.appendChild(card);
    });
    $('selSummary').innerHTML = '스테이지 12 · <b>클리어 ' + cleared + '/12</b> (' + (state.mode === 'light' ? '가볍게 72패' : '정통 144패') + ')';
    var segs = document.querySelectorAll('#modeSeg button');
    for (var i = 0; i < segs.length; i++) segs[i].classList.toggle('on', segs[i].getAttribute('data-mode') === state.mode);
    drawSelectThumbs();
  }

  /* ── 게임 시작 ────────────────────────────────────────────────────────── */
  function startStage(idx, opts) {
    opts = opts || {};
    var layout = LAY[idx];
    if (!layout) return;
    var mode = opts.mode || state.mode || 'full';
    var tiles = mode === 'light' ? 72 : 144;
    var board = null;
    for (var t = 0; t < 6 && !board; t++) {
      var sd = (opts.seed == null) ? undefined : (opts.seed + t * 7919);
      board = E.generateBoard(layout, { tiles: tiles, seed: sd });
    }
    if (!board) { showToast('보드를 만들지 못했어요 — 다시 시도해 주세요'); return false; }
    state.stageIdx = idx; state.mode = mode; state.board = board;
    state.selected = -1; state.hint = null; state.hintUntil = 0;
    state.score = 0; state.combo = 0; state.lastMatchAt = 0; state.elapsed = 0;
    state.hintsUsed = 0; state.undos = 0; state.shuffles = 0; state.matched = 0;
    state.undoStack = []; state.cleared = false; state.paused = false;
    state.par = mode === 'light' ? 240 : 480;
    state.screen = 'play';
    hideBanner(); $('btnShuffle').classList.remove('pulse');
    $('scrSelect').classList.add('hidden'); $('scrPlay').classList.remove('hidden');
    $('hudStage').textContent = layout.id + '. ' + layout.name;
    $('hudPar').textContent = '/ ' + fmtTime(state.par);
    if (opts.seed == null) { save.mode = mode; persist(); }
    sceneT = 0;
    resizeAll();
    R.setBoard(board);
    refreshView();
    drawScene();
    AU.start();
    pfsSync();
    return true;
  }
  function backToSelect() {
    closeModal();
    state.screen = 'select'; state.board = null; state.cleared = false;
    state.selected = -1; state.hint = null;
    hideBanner(); $('btnShuffle').classList.remove('pulse');
    renderSelect();
    resizeAll();
    pfsSync();
  }

  /* ── 판 보기 갱신 ─────────────────────────────────────────────────────── */
  function refreshView() {
    var b = state.board; if (!b) return;
    state.freeArr = E.freeFlags(b);
    state.pairs = E.countPairs(b, state.freeArr);
    var matchable = null;
    if (state.selected >= 0) {
      var sel = b.tiles[state.selected];
      matchable = {};
      for (var i = 0; i < b.tiles.length; i++) {
        if (i !== state.selected && b.tiles[i].alive && state.freeArr[i] && E.canMatch(sel.kind, b.tiles[i].kind)) matchable[i] = 1;
      }
    }
    R.setView({ freeArr: state.freeArr, hilite: !!save.settings.hilite, selected: state.selected, hint: state.hint, matchable: matchable });
    updateHud();
  }
  function updateHud() {
    var b = state.board; if (!b) return;
    var left = E.aliveCount(b);
    $('hudScore').textContent = fmtNum(state.score);
    $('hudLeft').textContent = String(left);
    $('hudPairs').textContent = String(state.pairs);
    $('hudTime').textContent = fmtTime(state.elapsed);
    var st = LAY[state.stageIdx];
    $('hudMode').textContent = (state.mode === 'light' ? '가볍게 72패' : '정통 144패') + ' · ' + st.sub;
    var frac = Math.max(0, Math.min(1, 1 - state.elapsed / state.par));
    var fill = $('timerFill');
    fill.style.width = (frac * 100).toFixed(1) + '%';
    fill.className = frac < 0.2 ? 'low' : (frac < 0.45 ? 'warn' : '');
    $('btnHint').disabled = state.cleared;
    $('btnUndo').disabled = state.cleared || !state.undoStack.length;
    $('btnShuffle').disabled = state.cleared;
  }

  /* ── 입력: 패 누르기 ──────────────────────────────────────────────────── */
  function onTileTap(i) {
    var b = state.board;
    if (!b || state.cleared || state.screen !== 'play') return;
    var t = b.tiles[i]; if (!t || !t.alive) return;
    if (state.hint) { state.hint = null; R.setView({ hint: null }); }
    if (!state.freeArr || !state.freeArr[i]) { R.shake(i); AU.blocked(); return; }
    if (state.selected === i) { state.selected = -1; refreshView(); return; }
    if (state.selected < 0) { state.selected = i; AU.select(); refreshView(); return; }
    var a = b.tiles[state.selected];
    if (E.canMatch(a.kind, t.kind)) doMatch(state.selected, i);
    else { state.selected = i; AU.nope(); refreshView(); }
  }
  function pushUndo() {
    var b = state.board;
    state.undoStack.push({
      alive: b.tiles.map(function (t) { return t.alive; }),
      kinds: b.tiles.map(function (t) { return t.kind; }),
      solution: b.solution.map(function (p) { return [p[0], p[1]]; }),
      score: state.score, combo: state.combo, matched: state.matched, hintsUsed: state.hintsUsed
    });
    if (state.undoStack.length > 40) state.undoStack.shift();
  }
  function doMatch(ia, ib) {
    var b = state.board, ta = b.tiles[ia], tb = b.tiles[ib];
    pushUndo();
    var now = (root.performance ? performance.now() : Date.now());
    if (now - state.lastMatchAt < 6500) state.combo++; else state.combo = 1;
    state.lastMatchAt = now;
    var gain = 100 + Math.min(200, (state.combo - 1) * 25);
    state.score += gain;
    ta.alive = false; tb.alive = false;
    state.matched++;
    state.selected = -1;
    var ca = R.tileCenter(ia), cb = R.tileCenter(ib);
    R.addGhost(ia); R.addGhost(ib);
    R.addBurst(ca.x, ca.y, 14); R.addBurst(cb.x, cb.y, 14);
    R.addPop((ca.x + cb.x) / 2, (ca.y + cb.y) / 2 - 6, '+' + gain + (state.combo > 1 ? ' ×' + state.combo : ''), state.combo > 1 ? '#ffe27a' : '#fff4cf');
    AU.match(state.combo);
    refreshView();
    if (E.aliveCount(b) === 0) { onClear(); return; }
    if (state.pairs === 0) showStuck(); else hideBanner();
  }
  function doHint() {
    var b = state.board;
    if (!b || state.cleared) return;
    var h = E.findHint(b);
    if (!h) { showToast('지금은 맞출 짝이 없어요 — 🔀 섞기!'); showStuck(); return; }
    state.hint = h; state.hintUntil = performance.now() + 4800;
    state.hintsUsed++; state.score = Math.max(0, state.score - 50); state.combo = 0;
    AU.hint(); refreshView();
    showToast('힌트를 표시했어요 (-50점)');
  }
  function doUndo() {
    var b = state.board;
    if (!b || state.cleared) return;
    if (!state.undoStack.length) { showToast('되돌릴 동작이 없어요'); return; }
    var s = state.undoStack.pop();
    for (var i = 0; i < b.tiles.length; i++) { b.tiles[i].alive = s.alive[i]; b.tiles[i].kind = s.kinds[i]; }
    b.solution = s.solution;
    state.score = Math.max(0, s.score - 30);
    state.combo = s.combo; state.matched = s.matched; state.hintsUsed = s.hintsUsed;
    state.selected = -1; state.hint = null; state.undos++;
    R.clearFx(); AU.undo(); hideBanner(); $('btnShuffle').classList.remove('pulse');
    refreshView();
    showToast('되돌렸어요 (-30점)');
  }
  function doShuffle() {
    var b = state.board;
    if (!b || state.cleared) return;
    if (E.aliveCount(b) < 4) { showToast('남은 패가 너무 적어요'); return; }
    pushUndo();
    var ok = E.shuffleBoard(b);
    if (!ok) { state.undoStack.pop(); showToast('남은 패로는 섞을 수 없어요 — 되돌리기를 써 보세요'); return; }
    state.shuffles++;
    state.score = Math.max(0, state.score - 100);
    state.selected = -1; state.hint = null;
    R.clearFx(); AU.shuffle(); hideBanner(); $('btnShuffle').classList.remove('pulse');
    refreshView();
    showToast('패를 다시 섞었어요 (-100점)');
  }
  function doRestart() {
    if (!startStage(state.stageIdx)) return;
    showToast('새 판을 폈어요');
  }

  /* ── 클리어 ───────────────────────────────────────────────────────────── */
  function onClear() {
    state.cleared = true; state.selected = -1; state.hint = null;
    var st = LAY[state.stageIdx];
    var timeBonus = Math.round(Math.max(0, 1 - state.elapsed / state.par) * 2000);
    var cleanBonus = state.hintsUsed === 0 ? 300 : 0;
    var base = 500, bonus = base + timeBonus + cleanBonus;
    state.score += bonus;
    var key = st.id + ':' + state.mode;
    var rec = save.best[key] || null;
    var newTime = !rec || state.elapsed < rec.time;
    var newScore = !rec || state.score > rec.score;
    save.best[key] = {
      time: rec ? Math.min(rec.time, state.elapsed) : state.elapsed,
      score: Math.max(rec ? rec.score : 0, state.score)
    };
    persist(); AU.clear(); refreshView();
    var html = '<div class="clear-hero"><div class="big">🀄✨</div><h2>스테이지 클리어!</h2>' +
      '<p style="margin:2px 0 0;color:#cfe0d8">STAGE ' + (st.id < 10 ? '0' : '') + st.id + ' · ' + esc(st.name) + ' · ' + (state.mode === 'light' ? '가볍게 72패' : '정통 144패') + '</p>' +
      (newTime || newScore ? '<span class="newbest">' + (newTime && newScore ? '🏆 최고 기록 갱신!' : (newTime ? '⏱ 최단 시간 갱신!' : '🏆 최고 점수 갱신!')) + '</span>' : '') + '</div>' +
      '<div class="clear-stats">' +
      '<div><span class="lb">클리어 시간</span><b>' + fmtTime(state.elapsed) + '</b></div>' +
      '<div><span class="lb">총점</span><b>' + fmtNum(state.score) + '</b></div>' +
      '<div><span class="lb">보너스</span><b>+' + fmtNum(bonus) + '</b></div></div>' +
      '<p class="commas" style="text-align:center">기본 ' + base + ' · 시간 보너스 ' + fmtNum(timeBonus) + ' · 무힌트 ' + cleanBonus + ' &nbsp;|&nbsp; 힌트 ' + state.hintsUsed + '회 · 되돌리기 ' + state.undos + '회 · 섞기 ' + state.shuffles + '회</p>' +
      (rec ? '<p class="commas" style="text-align:center">이전 최고: ' + fmtTime(rec.time) + ' · ' + fmtNum(rec.score) + '점</p>' : '') +
      '<div class="btnrow">' +
      (state.stageIdx + 1 < LAY.length ? '<button class="btn primary" id="clNext">다음 스테이지 ▶</button>' : '<button class="btn primary" id="clNext">스테이지 선택으로 🏁</button>') +
      '<button class="btn" id="clRetry">다시 하기</button>' +
      '<button class="btn" id="clSelect">스테이지 선택</button></div>';
    openModal('clear', html);
    var nx = $('clNext'); if (nx) nx.addEventListener('click', function () {
      if (state.stageIdx + 1 < LAY.length) { closeModal(); startStage(state.stageIdx + 1); } else { closeModal(); backToSelect(); }
    });
    var rt = $('clRetry'); if (rt) rt.addEventListener('click', function () { closeModal(); startStage(state.stageIdx); });
    var sl = $('clSelect'); if (sl) sl.addEventListener('click', function () { closeModal(); backToSelect(); });
  }

  /* ── 모달 ─────────────────────────────────────────────────────────────── */
  function openModal(kind, html) {
    modalKind = kind;
    $('sheet').innerHTML = html;
    $('modal').classList.remove('hidden');
    if (state.screen === 'play') state.paused = true;
  }
  function closeModal() {
    modalKind = null;
    $('modal').classList.add('hidden');
    $('sheet').innerHTML = '';
    if (state.screen === 'play' && !state.cleared) state.paused = false;
  }

  function helpHtml() {
    return '<button class="x" id="shClose" aria-label="닫기">✕</button><h2>🀄 한판 상하이 · 도움말</h2>' +
      '<p>1988년 오락실 명작 <b>《상하이》</b>처럼, 같은 짝 패 두 개를 잇달아 눌러 판을 다 비우는 마작 솔리테어입니다. 스테이지마다 다른 144패 배열과 살아 움직이는 동양화 배경이 준비되어 있어요.</p>' +
      '<h3>✅ 자유패(누를 수 있는 패) 조건</h3>' +
      '<ul><li><b>위층에 덮이지 않았고</b> (위층에서 가로·세로로 겹치는 패가 없음)</li>' +
      '<li>같은 층에서 <b>왼쪽 또는 오른쪽 중 한쪽이 완전히 비어</b> 있어야 자유패입니다.</li>' +
      '<li>왼쪽·오른쪽이 <b>둘 다 막혀 있으면</b> 못 누릅니다.</li>' +
      '<li><b>✨ 자유패 강조</b>가 켜져 있으면 못 누르는 패가 살짝 어두워집니다. 끄면 1988 오락실처럼 직접 가려내는 하드코어 모드!</li></ul>' +
      '<h3>🌸 화패 규칙</h3>' +
      '<ul><li><b>春·夏·秋·冬</b> 은 서로 아무거나 짝이 됩니다.</li>' +
      '<li><b>梅·蘭·菊·竹</b> 도 서로 아무거나 짝이 됩니다.</li></ul>' +
      '<h3>🖱️ 조작법</h3>' +
      '<ul><li>자유패 하나를 누르면 황금빛 테두리가 생기고(짝이 되는 자유패에 초록 링), 둘째 패를 누르면 <b>딱! 차르르</b> 하고 사라집니다.</li>' +
      '<li>못 누르는 패를 누르면 살짝 흔들립니다. 빈 곳을 누르면 선택이 풀립니다.</li>' +
      '<li><b>💡 힌트</b> −50점 · <b>↩️ 되돌리기</b> −30점 · <b>🔀 섞기</b> −100점 · <b>🔄 새 판</b>은 같은 스테이지를 새로 폅니다(점수 처음부터).</li>' +
      '<li><b>🖼️ 배경</b>에서 12가지 동양화 배경 중 골라 쓸 수 있고, 기기 안의 내 사진을 배경으로 넣을 수도 있습니다(사진은 이 기기에만 저장, 어디로도 보내지 않음).</li></ul>' +
      '<h3>🏆 점수</h3>' +
      '<ul><li>짝 성공: <b>100점</b> + 콤보 보너스(6.5초 안에 이으면 +25씩, 최대 +200)</li>' +
      '<li>클리어 보너스: <b>500점</b> + 남은 시간 비례(최대 2,000점) + 힌트 0회 <b>300점</b></li>' +
      '<li>최고 기록(스테이지별 클리어 시간·점수)은 이 기기에 저장됩니다.</li></ul>' +
      '<h3>🧩 보장</h3><p>모든 보드는 거꾸로(자유패 두 개를 지워 가며) 만든 72쌍 순서에 맞춰 패를 배정하기 때문에 <b>100% 풀이가 보장</b>됩니다. ⤡ 버튼은 화면을 꽉 채우는 전체화면입니다(브라우저 전체화면 안내 없음).</p>' +
      '<div class="btnrow"><button class="btn primary" id="shClose2">확인</button></div>';
  }
  function settingsHtml() {
    var s = save.settings;
    return '<button class="x" id="shClose" aria-label="닫기">✕</button><h2>⚙ 설정</h2>' +
      '<div class="row"><span>🔊 효과음</span><button class="switch' + (s.sound ? ' on' : '') + '" id="swSound" role="switch" aria-checked="' + (s.sound ? 'true' : 'false') + '" aria-label="효과음"></button></div>' +
      '<div class="row"><span>✨ 자유패 강조 <small style="color:#9fb8ae;font-weight:700">(못 누르는 패 어둡게)</small></span><button class="switch' + (s.hilite ? ' on' : '') + '" id="swHilite" role="switch" aria-checked="' + (s.hilite ? 'true' : 'false') + '" aria-label="자유패 강조"></button></div>' +
      '<h3>🗂️ 기록</h3>' +
      '<p class="commas">이 기기에 저장된 최고 기록(스테이지별 클리어 시간·점수)과 내 사진 배경을 지웁니다.</p>' +
      '<div class="btnrow"><button class="btn small" id="btnResetBest">최고 기록 지우기</button><button class="btn small" id="btnResetPhoto">내 사진 배경 지우기</button></div>' +
      '<div class="btnrow"><button class="btn primary" id="shClose2">확인</button></div>';
  }
  function openHelp() {
    openModal('help', helpHtml());
    wireClose();
  }
  function openSettings() {
    openModal('settings', settingsHtml());
    wireClose();
    var swS = $('swSound'), swH = $('swHilite');
    if (swS) swS.addEventListener('click', function () {
      save.settings.sound = !save.settings.sound; persist();
      swS.classList.toggle('on', save.settings.sound); swS.setAttribute('aria-checked', save.settings.sound ? 'true' : 'false');
      AU.setEnabled(save.settings.sound);
      if (save.settings.sound) AU.select();
    });
    if (swH) swH.addEventListener('click', function () {
      save.settings.hilite = !save.settings.hilite; persist();
      swH.classList.toggle('on', save.settings.hilite); swH.setAttribute('aria-checked', save.settings.hilite ? 'true' : 'false');
      $('btnHilite').classList.toggle('on', save.settings.hilite);
      $('btnHilite').setAttribute('aria-pressed', save.settings.hilite ? 'true' : 'false');
      refreshView();
    });
    var rb = $('btnResetBest'); if (rb) rb.addEventListener('click', function () {
      save.best = {}; persist(); showToast('최고 기록을 지웠어요');
    });
    var rp = $('btnResetPhoto'); if (rp) rp.addEventListener('click', function () {
      photoUrl = ''; try { localStorage.removeItem(PHOTO_KEY); } catch (e) {}
      for (var k in bgChoice) if (bgChoice[k] === 'photo') delete bgChoice[k];
      persistBg(); showToast('내 사진 배경을 지웠어요');
    });
  }
  function wireClose() {
    var a = $('shClose'), b = $('shClose2');
    if (a) a.addEventListener('click', closeModal);
    if (b) b.addEventListener('click', closeModal);
  }

  /* ── 배경 고르기 모달 ─────────────────────────────────────────────────── */
  function renderBgSheet() {
    if (modalKind !== 'bg' || !state.board) return;
    var st = LAY[state.stageIdx];
    var ch = bgChoice[st.id] || '';
    var cur = currentBg();
    var html = '<button class="x" id="shClose" aria-label="닫기">✕</button><h2>🖼️ 배경 바꾸기</h2>' +
      '<p class="commas">이 스테이지에 깔 배경을 고릅니다. 지금: <b style="color:#ffe9a8">' + esc(bgLabel(cur, st)) + '</b></p>' +
      '<div class="bg-grid">';
    html += '<button class="bg-item' + (!ch ? ' on' : '') + '" data-bg-theme="__default"><canvas width="200" height="125" data-th2="' + state.stageIdx + '"></canvas><b>기본 · ' + esc(st.name) + '</b>' + (!ch ? '<span class="tick">✓</span>' : '') + '</button>';
    SC.THEMES.forEach(function (th) {
      var on = ch === 'theme:' + th.id;
      html += '<button class="bg-item' + (on ? ' on' : '') + '" data-bg-theme="' + th.id + '"><canvas width="200" height="125" data-th="' + th.id + '"></canvas><b>' + th.icon + ' ' + esc(th.name) + '</b>' + (on ? '<span class="tick">✓</span>' : '') + '</button>';
    });
    html += '</div>';
    /* 내 사진 (이 기기에만 저장) */
    html += '<h3>📷 내 사진 배경</h3>' +
      '<p class="commas">기기에서 고른 사진은 <b>이 기기(브라우저) 안에만</b> 저장되며 외부로 보내지 않습니다.</p>' +
      '<div class="btnrow">' +
      '<button class="btn small' + (ch === 'photo' && photoUrl ? ' primary' : '') + '" id="bgPhotoPick">' + (photoUrl ? '📷 내 사진 사용' : '📷 사진 고르기') + '</button>' +
      '<button class="btn small" id="bgPhotoFile">' + (photoUrl ? '다른 사진으로 바꾸기' : '파일에서 고르기') + '</button>' +
      (photoUrl ? '<button class="btn small" id="bgPhotoDel">사진 지우기</button>' : '') +
      '</div>';
    html += adultPanelHtml();
    html += '<div class="btnrow"><button class="btn primary" id="shClose2">확인</button></div>';
    $('sheet').innerHTML = html;
    wireClose();
    /* 썸네일 그리기 */
    var cvs = $('sheet').querySelectorAll('canvas');
    for (var i = 0; i < cvs.length; i++) {
      var cv = cvs[i], c = cv.getContext('2d');
      var th2 = cv.getAttribute('data-th2'), th = cv.getAttribute('data-th');
      if (th2 != null) drawThumb(cv, LAY[+th2]); else SC.draw(c, cv.width, cv.height, th, 0);
    }
    var items = $('sheet').querySelectorAll('[data-bg-theme]');
    for (var j = 0; j < items.length; j++) items[j].addEventListener('click', function () {
      var v = this.getAttribute('data-bg-theme');
      if (v === '__default') delete bgChoice[st.id]; else bgChoice[st.id] = 'theme:' + v;
      persistBg(); renderBgSheet(); drawScene();
    });
    var pp = $('bgPhotoPick');
    if (pp) pp.addEventListener('click', function () {
      if (!photoUrl) { $('photoInput').click(); return; }
      bgChoice[st.id] = 'photo'; persistBg(); renderBgSheet(); drawScene();
    });
    var pf = $('bgPhotoFile'); if (pf) pf.addEventListener('click', function () { $('photoInput').click(); });
    var pd = $('bgPhotoDel'); if (pd) pd.addEventListener('click', function () {
      photoUrl = ''; try { localStorage.removeItem(PHOTO_KEY); } catch (e) {}
      for (var k in bgChoice) if (bgChoice[k] === 'photo') delete bgChoice[k];
      persistBg(); renderBgSheet(); drawScene();
    });
    wireAdultBox();
  }
  function bgLabel(bg, st) {
    if (bg.src === 'admin') return '관리자 지정 그림';
    if (bg.src === 'photo') return '내 사진';
    if (bg.src === 'choice') return '고른 배경 · ' + SC.themeName(bg.theme);
    return '기본 · ' + st.name + ' (' + SC.themeName(bg.theme) + ')';
  }
  function adultPanelHtml() {
    var PA = root.PortalAdmin;
    if (!PA || !PA.seeAdult || !PA.seeAdult()) return '';
    var active = false;
    try { active = PA.setForViewer('shanghai') === 'adult'; } catch (e) {}
    var thumbs = [];
    try { thumbs = PA.setSampleUrls('shanghai', 'adult', 3) || []; } catch (e) {}
    return '<div class="adult-box"><h3>🌙 성인용 배경 세트 <small style="font-size:10.5px">(관리자 전용)</small></h3>' +
      '<p>지금: ' + (active ? '<b style="color:#ffd166">성인용 세트 적용 중</b>' : '기본(절차적 동양화 배경)') + ' — 관리자·성인입장 권한자에게만 보이며, 로그아웃하면 즉시 보이지 않습니다.</p>' +
      (thumbs.length ? '<div class="adult-thumbs">' + thumbs.map(function (u) { return '<img alt="" src="' + esc(u) + '">'; }).join('') + '</div>' : '') +
      '<div class="btnrow">' +
      '<button class="btn small primary" id="bgAdultOn">🌙 성인용 세트 적용</button>' +
      '<button class="btn small" id="bgAdultOff">🌿 기본 배경으로</button>' +
      '</div></div>';
  }
  function wireAdultBox() {
    var on = $('bgAdultOn'), off = $('bgAdultOff');
    if (on) on.addEventListener('click', function () { applyAdultSet(); renderBgSheet(); drawScene(); });
    if (off) off.addEventListener('click', function () { revertAdultSet(); renderBgSheet(); drawScene(); });
  }
  function openBgModal() {
    if (!state.board) return;
    openModal('bg', '<div style="padding:20px;text-align:center">불러오는 중…</div>');
    renderBgSheet();
  }

  /* ── 캔버스 크기 ──────────────────────────────────────────────────────── */
  function pfsSync() { try { if (root.PFS && root.PFS.syncAuto) setTimeout(function () { root.PFS.syncAuto(); }, 60); } catch (e) {} }
  function syncAppH() {
    var h = (root.visualViewport ? root.visualViewport.height : root.innerHeight) || 0;
    if (h > 0) document.documentElement.style.setProperty('--app-h', h + 'px');
  }
  function resizeAll() {
    syncAppH();
    var wrap = $('stageWrap');
    if (!wrap) return;
    var r = wrap.getBoundingClientRect();
    if (r.width < 10 || r.height < 10) return;
    var scn = $('scene');
    var dpr = Math.min(root.devicePixelRatio || 1, 2);
    sceneSize.w = r.width; sceneSize.h = r.height; sceneSize.dpr = dpr;
    scn.width = Math.round(r.width * dpr); scn.height = Math.round(r.height * dpr);
    if (R) R.resize();
    drawScene();
  }

  /* ── 장면(배경) 그리기 ────────────────────────────────────────────────── */
  function drawScene() {
    if (!sceneCtx) return;
    if (state.screen !== 'play' || !state.board) return;
    var W = sceneSize.w, H = sceneSize.h, dpr = sceneSize.dpr;
    if (W < 10 || H < 10) return;
    var c = sceneCtx;
    c.setTransform(dpr, 0, 0, dpr, 0, 0);
    var bg = currentBg();
    if (bg.type === 'image') {
      var im = getImg(bg.url);
      if (im.complete && im.naturalWidth) {
        c.fillStyle = '#06110f'; c.fillRect(0, 0, W, H);
        drawCover(c, im, W, H);
        c.fillStyle = 'rgba(4,8,8,0.30)'; c.fillRect(0, 0, W, H);
        return;
      }
    }
    SC.draw(c, W, H, bg.theme, sceneT);
  }

  /* ── 메인 루프 ────────────────────────────────────────────────────────── */
  function frame(now) {
    root.requestAnimationFrame(frame);
    var dt = lastTs ? Math.min(0.08, (now - lastTs) / 1000) : 0;
    lastTs = now;
    if (state.screen !== 'play' || !state.board) return;
    if (!state.paused && !state.cleared) state.elapsed += dt;
    sceneT += dt;
    if (now - lastScene > 33) { lastScene = now; drawScene(); }
    if (R) R.draw(now, dt);
    if (state.hint && now > state.hintUntil) { state.hint = null; R.setView({ hint: null }); }
    if (now - lastHud > 90) { lastHud = now; updateHud(); }
    if (now - lastAdminSync > 900) { lastAdminSync = now; syncAdminImg(false); }
  }

  /* ── 내 사진 (기기 안에만 저장) ───────────────────────────────────────── */
  function wirePhoto() {
    var inp = $('photoInput');
    if (!inp) return;
    inp.addEventListener('change', function (ev) {
      var f = ev.target.files && ev.target.files[0];
      if (!f) return;
      var fr = new FileReader();
      fr.onload = function () {
        var img = new Image();
        img.onload = function () {
          var maxW = 1280;
          var sc = Math.min(1, maxW / img.width);
          var cv = document.createElement('canvas');
          cv.width = Math.max(1, Math.round(img.width * sc)); cv.height = Math.max(1, Math.round(img.height * sc));
          cv.getContext('2d').drawImage(img, 0, 0, cv.width, cv.height);
          var url = '';
          try { url = cv.toDataURL('image/jpeg', 0.82); } catch (e) { url = ''; }
          if (!url) { showToast('사진을 읽지 못했어요'); return; }
          try { localStorage.setItem(PHOTO_KEY, url); photoUrl = url; }
          catch (e) { showToast('사진이 너무 커서 저장하지 못했어요'); return; }
          bgChoice[LAY[state.stageIdx].id] = 'photo'; persistBg();
          if (modalKind === 'bg') renderBgSheet();
          drawScene();
          showToast('내 사진을 배경으로 넣었어요 (이 기기에만 저장)');
        };
        img.src = fr.result;
      };
      fr.readAsDataURL(f);
      ev.target.value = '';
    });
  }

  /* ── 이벤트 배선 ──────────────────────────────────────────────────────── */
  function wireEvents() {
    $('btnBack').addEventListener('click', backToSelect);
    $('btnHelp').addEventListener('click', openHelp);
    $('btnHelpSel').addEventListener('click', openHelp);
    $('btnSettings').addEventListener('click', openSettings);
    $('btnHint').addEventListener('click', doHint);
    $('btnUndo').addEventListener('click', doUndo);
    $('btnShuffle').addEventListener('click', doShuffle);
    $('btnRestart').addEventListener('click', doRestart);
    $('btnBg').addEventListener('click', openBgModal);
    $('btnHilite').addEventListener('click', function () {
      save.settings.hilite = !save.settings.hilite; persist();
      this.classList.toggle('on', save.settings.hilite);
      this.setAttribute('aria-pressed', save.settings.hilite ? 'true' : 'false');
      showToast(save.settings.hilite ? '자유패 강조 ON' : '자유패 강조 OFF — 오락실 하드코어 모드!');
      refreshView();
    });
    var segs = document.querySelectorAll('#modeSeg button');
    for (var i = 0; i < segs.length; i++) segs[i].addEventListener('click', function () {
      state.mode = this.getAttribute('data-mode') === 'light' ? 'light' : 'full';
      save.mode = state.mode; persist();
      renderSelect();
    });
    $('modal').addEventListener('click', function (ev) { if (ev.target === $('modal')) closeModal(); });
    document.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape') { if (modalKind) closeModal(); }
      else if (state.screen === 'play' && !modalKind) {
        if (ev.key === 'h' || ev.key === 'H') doHint();
        else if (ev.key === 'u' || ev.key === 'U') doUndo();
        else if (ev.key === 's' || ev.key === 'S') doShuffle();
      }
    });
    var board = $('board');
    board.addEventListener('pointerdown', function (ev) {
      if (state.screen !== 'play' || modalKind || state.cleared) return;
      ev.preventDefault();
      var r = board.getBoundingClientRect();
      var idx = R.hit(ev.clientX - r.left, ev.clientY - r.top);
      if (idx >= 0) onTileTap(idx);
      else { state.selected = -1; refreshView(); }
    });
    root.addEventListener('resize', function () { requestAnimationFrame(resizeAll); });
    root.addEventListener('orientationchange', function () { setTimeout(resizeAll, 220); });
    try { if (root.visualViewport) root.visualViewport.addEventListener('resize', function () { requestAnimationFrame(resizeAll); }); } catch (e) {}
    document.addEventListener('visibilitychange', function () { lastTs = 0; });
    wirePhoto();
  }

  /* ── 시작 ─────────────────────────────────────────────────────────────── */
  function boot() {
    if (!E || !LAY || !SC || !RD || !AU) { document.body.innerHTML = '<div style="padding:24px;color:#fff">한판 상하이를 불러오지 못했습니다.</div>'; return; }
    loadStore();
    state.mode = save.mode === 'light' ? 'light' : 'full';
    sceneCtx = $('scene').getContext('2d');
    R = RD.create($('board'));
    AU.setEnabled(save.settings.sound);
    $('btnHilite').classList.toggle('on', save.settings.hilite);
    $('btnHilite').setAttribute('aria-pressed', save.settings.hilite ? 'true' : 'false');
    wireEvents();
    renderSelect();
    resizeAll();
    try {
      if (root.PFS && root.PFS.attach) {
        root.PFS.attach('[data-pfs-own]', function (el, on) {
          el.textContent = on ? '⤡' : '⛶';
          el.setAttribute('aria-label', on ? '전체화면 해제' : '전체화면');
          el.title = on ? '전체화면 해제 · 일반 화면으로 보기' : '전체화면으로 보기';
          el.classList.toggle('on', on);
        });
      }
      if (root.PFS && root.PFS.onChange) root.PFS.onChange(function () { requestAnimationFrame(resizeAll); });
    } catch (e) {}
    syncAdminImg(true);
    root.requestAnimationFrame(frame);
    setTimeout(function () { resizeAll(); syncAdminImg(false); }, 350);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();

  /* ── 시험용 훅 ────────────────────────────────────────────────────────── */
  root.SH_APP = {
    layouts: LAY,
    stageCount: LAY.length,
    state: function () {
      var st = LAY[state.stageIdx], bg = currentBg();
      return {
        screen: state.screen, stageId: st.id, stageName: st.name, stageSub: st.sub, stageIdx: state.stageIdx,
        mode: state.mode, total: state.board ? state.board.tiles.length : 0,
        alive: state.board ? E.aliveCount(state.board) : 0,
        pairs: state.pairs, score: state.score, combo: state.combo, selected: state.selected,
        hint: state.hint, elapsed: state.elapsed, hintsUsed: state.hintsUsed, undos: state.undos,
        shuffles: state.shuffles, cleared: state.cleared, paused: state.paused, modal: modalKind,
        bg: bg, bgChoice: bgChoice[st.id] || '', adminBg: Object.keys(adminBg), photo: !!photoUrl,
        adultVisible: adultSeen(), settings: save.settings, best: save.best,
        undoDepth: state.undoStack.length
      };
    },
    startStage: startStage, toSelect: backToSelect, restart: doRestart, back: backToSelect,
    clickTile: onTileTap, hint: doHint, undo: doUndo, shuffle: doShuffle,
    setMode: function (m) { state.mode = m === 'light' ? 'light' : 'full'; save.mode = state.mode; persist(); renderSelect(); },
    freeList: function () { var f = state.freeArr || []; var out = []; for (var i = 0; i < f.length; i++) if (f[i] && state.board.tiles[i].alive) out.push(i); return out; },
    findPair: function () { return state.board ? E.findHint(state.board) : null; },
    tileRect: function (i) {
      var r = R.rectOf(i), cr = $('board').getBoundingClientRect();
      return { x: cr.left + r.x, y: cr.top + r.y, w: r.w, h: r.h };
    },
    modal: function () { return modalKind; },
    openBg: openBgModal, closeModal: closeModal, openHelp: openHelp, openSettings: openSettings,
    applyTheme: function (themeId) {
      var st = LAY[state.stageIdx];
      if (!themeId || themeId === '__default') delete bgChoice[st.id]; else bgChoice[st.id] = 'theme:' + themeId;
      persistBg(); drawScene(); if (modalKind === 'bg') renderBgSheet(); return bgChoice[st.id] || '';
    },
    setPhoto: function (url) { photoUrl = url || ''; try { if (url) localStorage.setItem(PHOTO_KEY, url); else localStorage.removeItem(PHOTO_KEY); } catch (e) {} var st = LAY[state.stageIdx]; if (url) bgChoice[st.id] = 'photo'; persistBg(); drawScene(); },
    admin: {
      seeAdult: adultSeen,
      sync: function () { syncAdminImg(true); },
      applyAdult: applyAdultSet, revertAdult: revertAdultSet,
      imgMap: function () { try { return root.PortalAdmin ? root.PortalAdmin.imgMap('shanghai') : {}; } catch (e) { return {}; } },
      setForViewer: function () { try { return root.PortalAdmin ? root.PortalAdmin.setForViewer('shanghai') : ''; } catch (e) { return ''; } }
    },
    engine: E,
    validate: function () {
      var b = state.board; if (!b) return null;
      var t = b.tiles, counts = {}, seen = {}, dup = 0, i, j;
      for (i = 0; i < t.length; i++) {
        counts[t[i].kind] = (counts[t[i].kind] || 0) + 1;
        var k = t[i].x + ',' + t[i].y + ',' + t[i].z;
        if (seen[k]) dup++; seen[k] = 1;
      }
      var overlap = 0, float = 0;
      for (i = 0; i < t.length; i++) for (j = i + 1; j < t.length; j++) {
        if (t[i].z === t[j].z && Math.abs(t[i].x - t[j].x) < 2 && Math.abs(t[i].y - t[j].y) < 2) overlap++;
      }
      for (i = 0; i < t.length; i++) if (t[i].z > 0) {
        var sup = false;
        for (j = 0; j < t.length; j++) if (t[j].z === t[i].z - 1 && Math.abs(t[j].x - t[i].x) < 2 && Math.abs(t[j].y - t[i].y) < 2) { sup = true; break; }
        if (!sup) float++;
      }
      var constructive = E.verifyConstructive(b);
      var sv = E.solveBoard(b);
      return { total: t.length, alive: E.aliveCount(b), dup: dup, overlap: overlap, float: float, counts: counts, constructive: constructive, solve: sv, pairs: state.pairs, freeCount: (function () { var f = E.freeFlags(b), n = 0; for (var q = 0; q < f.length; q++) n += f[q]; return n; })() };
    },
    /* 시험용 — 끝까지 따라가며 풀기 */
    solveBySequence: function () {
      var b = state.board; if (!b) return 0;
      var n = 0;
      for (var k = 0; k < b.solution.length; k++) {
        var a = b.solution[k][0], c = b.solution[k][1];
        if (!b.tiles[a].alive || !b.tiles[c].alive) continue;
        state.freeArr = E.freeFlags(b);
        if (!state.freeArr[a] || !state.freeArr[c] || !E.canMatch(b.tiles[a].kind, b.tiles[c].kind)) return -1;
        doMatch(a, c); n++;
        if (state.cleared) break;
      }
      return n;
    }
  };
})(window);
