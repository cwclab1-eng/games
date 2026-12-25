/* =============================================================================
   한판 리듬 — 앱(app.js) : 화면·플레이·내 음악·관리자
   -----------------------------------------------------------------------------
   · 화면 전환: 홈 → 곡 선택 → 플레이 → 결과
   · 플레이: 오디오 시계 + 엔진 판정 + 3D 트랙 그리기(render.js)
   · 내 음악: 기기 MP3/WAV 를 풀어 분석 → 채보 자동 생성 → 바로 플레이
   · 관리자(석호): 포털 관리자 세션 또는 게임 안 인증. 채보 관리·자동 생성·백업
   ============================================================================= */
(function (root) {
  'use strict';
  var E = root.RHYTHM_ENGINE, AN = root.RHYTHM_ANALYZER, ST = root.RHYTHM_STORE, CO = root.RHYTHM_COVER;
  var $ = function (id) { return document.getElementById(id); };
  var LANES = 12;
  /* v5 — 난이도 1~8단계를 없애고, 곡마다 보컬에 맞춘 채보 1개만 쓴다.
     곡의 빠르기(BPM)·보컬 음절 밀도가 곡 자체 난이도(LV)를 만든다. */
  var CHART = 'SONG';
  /* ── 2026-12-23 채보 모드 3종 — 🎤 보컬(기본) · 🎹 건반 · 🥁 큰북 ─────────
     곡 고르기 화면의 세그먼트 스위치로 고르고 localStorage 에 저장한다.
     채보는 기존처럼 song.charts[key] 에 둔다(보컬은 기존 키 'SONG' 그대로 →
     기존 보컬 채보·기록과 100% 호환). 새 모드는 'PIANO'·'DRUM' 키로
     같은 IndexedDB 저장소(곡ID|PIANO)에 캐시한다.
     기록(best)도 보컬은 기존 키 그대로, 건반·큰북은 곡ID + '@piano'/'@drum' 로 따로 남긴다. */
  var MODE_ORDER = ['vocal', 'piano', 'drum'];
  var MODE_INFO = {
    vocal: { key: 'SONG', icon: '🎤', label: '보컬', badge: '🎤 보컬 채보', desc: '가수 목소리에 맞춘 채보 1개 · 클라이맥스만 두 손 동시치기' },
    piano: { key: 'PIANO', icon: '🎹', label: '건반', badge: '🎹 건반 채보', desc: '피아노 건반 채보 · 멜로디 음높이를 12레인 계단으로 · 코드 쌍' },
    drum: { key: 'DRUM', icon: '🥁', label: '큰북', badge: '🥁 큰북 채보', desc: '큰북 채보 · 킥·스네어 정박 중심 묵직한 비트' }
  };
  var MODE_KEYS = { SONG: 'vocal', PIANO: 'piano', DRUM: 'drum' };
  var LS_MODE = 'rhythm.chartmode.v1';
  /* ── 🎹 건반 피아노음 버전 — 2026-12-25 "건반체보 선택시 1회에 한해서 새로생성" ·
     "기존체보도 이번만 무시 다음부턴 있으면 바로플레이" ──
     조성(키) 보정 피아노음(MIDI m)·조성 key 가 들어간 PIANO 채보는 pianoVer 2 로 표시한다.
     기기에 캐시된 PIANO 채보에 pianoVer<2 (또는 key·m 없음)면 이번 1회만 무시하고
     새 PIANO 채보(수록곡은 새 내장 charts.js · 내 음악·공개곡은 새로 자동 분석)로
     교체·저장한다. pianoVer>=2 + 유효한 정수 m 이면 다음부터는 그대로 바로 플레이.
     보컬(SONG)·큰북(DRUM) 캐시는 절대 건드리지 않는다. */
  var PIANO_VER = 2;
  function pianoChartCurrent(c) {
    if (!c || !(c.pianoVer >= PIANO_VER)) return false;
    if (!(c.key && c.key.root != null && c.key.mode)) return false;
    var ns = c.notes || [];
    if (!ns.length) return false;
    var pcs = AN && AN.keyScale ? AN.keyScale(c.key) : null;
    for (var i = 0; i < ns.length; i++) {
      var m = ns[i] && ns[i].m;
      if (!(typeof m === 'number' && isFinite(m) && Math.floor(m) === m && m >= 0 && m <= 127)) return false;
      if (pcs && pcs.indexOf(((m % 12) + 12) % 12) < 0) return false;
    }
    return true;
  }
  /* 수록곡 — 새 내장 charts.js 의 PIANO 채보(조성·피아노음 포함)를 가져온다 */
  function freshBuiltinPiano(song) {
    try {
      var b = song && song.builtin && App.builtin[song.id];
      var c = b && b.PIANO;
      if (c && pianoChartCurrent(c)) {
        var ch = cloneChart(c, song);
        ch.difficulty = 'PIANO';
        return ch;
      }
    } catch (e) { }
    return null;
  }
  function normMode(m) { m = String(m == null ? '' : m).toLowerCase(); return MODE_INFO[m] ? m : 'vocal'; }
  function modeKey(m) { return MODE_INFO[normMode(m)].key; }
  function isModeKey(k) { return !!MODE_KEYS[String(k || '').toUpperCase()]; }
  function chartOf(song, mode) { return (song && song.charts) ? (song.charts[modeKey(mode)] || null) : null; }
  function bestKey(songId, mode) { var m = normMode(mode); return m === 'vocal' ? songId : songId + '@' + m; }
  var GEN_VERSION = 5;
  var OLD_DIFFS = ['EASY', 'BASIC', 'NORMAL', 'HARD', 'EXPERT', 'MASTER', 'INSANE', 'OVERDRIVE'];
  var ADMIN_HASH = '53dc2723fb7330433d99f6b934d4f2db1f1223d086975ed25885baf51eacf296';
  var LS_SET = 'rhythm.settings.v2';
  var LS_BEST = 'rhythm.best.v1';
  var LS_PROFILE = 'gamezone.profile.v1';      /* 포털 회원 정보(닉네임) — 포털 공용 키 */
  var LS_ADMIN = 'hanpan.rhythm.admin.v1';
  /* 공개곡 — 관리자가 올린 곡을 저장소에 두고 모두가 플레이한다 */
  var PUB_LIST = 'public-songs.json';
  var PUB_FORMAT = 'hanpan-rhythm-public-songs';
  var PUB_BUNDLE = 'hanpan-rhythm-public-song';
  var PUB_RETRACT = 'hanpan-rhythm-public-song-retract';
  var PUB_MAX = 20 * 1024 * 1024;      /* 20MB 를 넘으면 경고만 하고 그래도 만든다 */

  var DEF = { speed: 4.0, offset: 0, volume: 0.8, fail: true, autoSpeed: false, se: 0.7, pianoSfx: true };
  var THEMES = [
    { a: '#1b2a6b', b: '#8a3ffc', c: '#ff9a5c' },
    { a: '#0d1730', b: '#3a2a5e', c: '#4cd2ff' },
    { a: '#141232', b: '#4b2f7a', c: '#9fe8ff' },
    { a: '#241033', b: '#7a2f6e', c: '#ff9ad5' },
    { a: '#0d2a2a', b: '#1f6b63', c: '#7cffd8' }
  ];
  var ICONS = ['🎵', '🎧', '🌙', '✨', '🎹'];

  var App = {
    songs: [],
    sel: { song: 0, diff: 'SONG', mode: 'vocal' },
    mode: 'vocal',
    settings: Object.assign({}, DEF),
    best: {},
    screen: 'home',
    P: null,
    renderer: null,
    admin: false,
    nick: null,
    tmpGen: null,
    bgImage: null,
    audioCtx: null,
    builtin: {}
  };
  root.RHYTHM_APP = App;

  /* ── 작은 도구 ─────────────────────────────────────────────────────────── */
  function clamp(v, a, b) { return v < a ? a : (v > b ? b : v); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c];
    });
  }
  function fmt(n) { return Number(n || 0).toLocaleString('ko-KR'); }
  function toast(msg, ms) {
    var el = $('toast');
    el.textContent = msg;
    el.classList.add('on');
    clearTimeout(toast._t);
    toast._t = setTimeout(function () { el.classList.remove('on'); }, ms || 1800);
  }
  function lsGet(k, d) {
    try { var v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; }
  }
  function lsSet(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { } }

  function show(id) {
    ['scr-home', 'scr-songs', 'scr-play', 'scr-result', 'scr-admin', 'scr-editor'].forEach(function (s) {
      var el = $(s); if (!el) return;
      el.classList.toggle('hidden', s !== id);
    });
  }
  function setScreen(name) {
    if (App.screen === 'result' && name !== 'result') stopResultFx();
    App.screen = name;
    show('scr-' + name);
    try { document.body.classList.toggle('on-home', name === 'home'); } catch (e) { }
    /* 홈으로 나가면 내 방은 닫는다 — 곡 고르기 화면에 들어서면 자동으로 4자리 방을 연다 */
    if (name === 'home') {
      try { if (ROOM.on && !WATCH.on) roomClose(true); } catch (e) { }
      try { renderHomeRoom(); } catch (e) { }
    }
    if (name === 'songs') {
      try { if (!ROOM.on && !WATCH.on) roomCreate(true); } catch (e) { }
      try { renderHomeRoom(); } catch (e) { }
    }
  }

  /* ── 설정 ─────────────────────────────────────────────────────────────── */
  function loadSettings() {
    var s = lsGet(LS_SET, null);
    if (s && typeof s === 'object') App.settings = Object.assign({}, DEF, s);
    App.best = lsGet(LS_BEST, {}) || {};
    App.mode = normMode(lsGet(LS_MODE, 'vocal'));
  }
  function saveSettings() { lsSet(LS_SET, App.settings); }
  function saveBest(key, rec) {
    var prev = App.best[key];
    var isNew = !prev || rec.score > prev.score;
    /* 기록한 사람 — 그때의 포털 닉네임을 같이 남긴다(나중에 다른 사람이 열어도 누구 기록인지 보인다) */
    var r = Object.assign({}, rec, { nick: playerNick() });
    if (isNew) { App.best[key] = r; lsSet(LS_BEST, App.best); }
    return isNew;
  }

  /* ── 플레이어 닉네임(포털) ──────────────────────────────────────────────
     포털은 회원 정보를 localStorage 'gamezone.profile.v1'({uid,nick})에 두고,
     PortalPresence.me() 로도 같은 값을 준다. 로그인한 닉네임이 없으면 '게스트'. */
  function cleanNick(v) {
    return String(v == null ? '' : v).replace(/\s+/g, ' ').trim().slice(0, 12);
  }
  function readPortalNick() {
    var n = '';
    try {
      if (root.PortalPresence && root.PortalPresence.me) {
        var me = root.PortalPresence.me();
        if (me && me.nick) n = me.nick;
      }
    } catch (e) { }
    if (!n) {
      try {
        var p = JSON.parse((root.localStorage && localStorage.getItem(LS_PROFILE)) || 'null');
        if (p && p.nick) n = p.nick;
      } catch (e) { }
    }
    return cleanNick(n) || '게스트';
  }
  function playerNick() { return App.nick || readPortalNick(); }
  /* 기록에 남은 닉네임 — 옛 기록(nick 없음)은 지금 플레이어 닉네임으로 보여 준다 */
  function bestNick(best) {
    return cleanNick(best && best.nick) || playerNick();
  }

  /* ── 곡 목록 ───────────────────────────────────────────────────────────── */
  function builtinSongs() {
    var src = (root.RHYTHM_CHARTS && root.RHYTHM_CHARTS.songs) || [];
    return src.map(function (s) {
      var song = {
        id: s.id, title: s.title, artist: s.artist, from: s.from, src: s.src,
        theme: s.theme, icon: s.icon, cover: s.cover || '', bpm: s.bpm, phase: s.phase, duration: s.duration,
        builtin: true, charts: {}, blob: null
      };
      /* 차트는 모드별 3개 — 보컬(SONG)·건반(PIANO)·큰북(DRUM). 예전 8단계 charts.js 가 남아 있어도 첫 보컬을 쓴다. */
      var src0 = s.charts || {};
      var c = src0[CHART] || src0[Object.keys(src0)[0]];
      if (c) { c = Object.assign({}, c, { difficulty: CHART }); song.charts[CHART] = cloneChart(c, song); }
      MODE_ORDER.forEach(function (md) {
        var k = modeKey(md);
        if (k === CHART || !src0[k]) return;
        song.charts[k] = cloneChart(Object.assign({}, src0[k], { difficulty: k }), song);
      });
      App.builtin[s.id] = cloneSongCharts(song);
      return song;
    });
  }
  function cloneChart(c, song) {
    var ch = {
      id: song ? song.id : c.id, title: song ? song.title : c.title,
      artist: song ? song.artist : c.artist,
      bpm: c.bpm, offset: c.offset || 0, duration: c.duration,
      difficulty: c.difficulty, level: c.level, phase: c.phase || 0,
      gen: c.gen, vocal: c.vocal, edited: c.edited,
      key: c.key ? Object.assign({}, c.key) : undefined, pianoVer: c.pianoVer,
      notes: (c.notes || []).map(function (n) {
        var o = { t: n.t, lane: n.lane, w: n.w, type: n.type };
        if (n.to != null) o.to = n.to;
        if (n.curve) { o.curve = n.curve; o.endLane = n.endLane; }
        if (n.dir) o.dir = n.dir;
        if (n.pair != null) o.pair = n.pair;      /* 클라이맥스 두 손 동시치기 쌍 */
        if (n.m != null) o.m = n.m;               /* 🎹 건반 피아노음 MIDI */
        return o;
      })
    };
    if (ch.key === undefined) delete ch.key;
    if (ch.pianoVer === undefined) delete ch.pianoVer;
    /* 불러온 채보의 겹친 노트 정리 — 롱 노트 곡선 경로까지 보고 빈 레인으로 비켜 준다.
       이미 저장된 내 음악 채보(IndexedDB)도 다시 분석하지 않고 그대로 깔끔해진다. */
    ch.notes = E.sanitizeNotes(ch.notes);
    ch.stats = E.chartStats(ch);
    return ch;
  }
  function cloneSongCharts(song) {
    var out = {};
    MODE_ORDER.forEach(function (md) {
      var k = modeKey(md), c = song.charts[k];
      if (!c) return;
      out[k] = JSON.parse(JSON.stringify({
        notes: c.notes, level: c.level, bpm: c.bpm,
        offset: c.offset, duration: c.duration, phase: c.phase,
        gen: c.gen, vocal: c.vocal, key: c.key, pianoVer: c.pianoVer
      }));
    });
    return out;
  }

  function loadSongs() {
    App.songs = builtinSongs();
    return ST.allCharts().then(function (rows) {
      /* 저장된(수정·자동 생성) 채보를 덮어쓴다 — 보컬·건반·큰북 키만 남기고 옛 8단계 채보는 버린다 */
      rows.forEach(function (r) {
        if (!isModeKey(r.diff)) { ST.delChart(r.songId, r.diff); return; }
        applySavedChart(r.songId, r.diff, r.chart);
      });
      return ST.allAudio();
    }).then(function (list) {
      list.sort(function (a, b) { return (a.addedAt || 0) - (b.addedAt || 0); });
      list.forEach(function (rec) { App.songs.push(uploadedSong(rec)); });
      /* 업로드 곡의 저장 채보 */
      return ST.allCharts();
    }).then(function (rows) {
      rows.forEach(function (r) {
        if (String(r.songId).indexOf('u_') !== 0) return;
        if (!isModeKey(r.diff)) return;
        applySavedChart(r.songId, r.diff, r.chart);
      });
      renderSongs();          /* 수록곡·내 음악은 먼저 보여 준다(공개곡 목록은 이어서) */
      /* 공개곡 — 저장소 목록을 곡 목록 뒤에 붙인다(실패·오프라인은 수록곡만으로) */
      return fetchPublicList();
    }).then(function (pubList) {
      App.public = pubList || [];
      App.public.forEach(function (rec) {
        if (App.songs.some(function (s) { return s.id === rec.id; })) return;
        App.songs.push(publicSong(rec));
      });
      return ST.allCharts();
    }).then(function (rows) {
      rows.forEach(function (r) {
        if (!isPubId(r.songId)) return;
        if (!isModeKey(r.diff)) return;
        applySavedChart(r.songId, r.diff, r.chart);
      });
      renderSongs();
      return ST.getBg();
    }).then(function (bg) {
      if (bg && bg.dataUrl) applyBg(bg.dataUrl, false);
      /* 공개곡 채보를 받고(한 번 받으면 기기에 캐시), 그것도 없으면 오디오를 분석한다 */
      return loadPublicCharts();
    }).then(function () {
      /* 예전 채보(8단계·gen.version < 5)로 저장된 내 음악은 곡당 1채보(v5)로 다시 만든다 */
      scheduleUpgrades();
    }).catch(function (e) { console.warn(e); });
  }

  /* ── 곡당 1채보 자동 업그레이드 (v5) ──────────────────────────────────────
     기기에 예전 채보(4단계·8단계, gen.version < 5)로 저장된 내 음악은
       · 곡당 1개 채보(CHART)가 없거나
       · 옛 생성기(gen.version < 5)로 만들어졌으면
     오디오를 다시 분석해 보컬 목소리에 맞춘 채보 1개를 만들어 저장한다.
     에디터로 직접 고친 채보(gen 없음)는 지킨다. */
  function needsUpgrade(song) {
    if (!song) return false;
    var c = song.charts[CHART];
    /* 공개곡은 저장소의 채보를 그대로 쓴다 — 그것도 없을 때만 오디오를 분석해 만든다 */
    if (song.pub) return !c && !!song.pubChartFailed;
    if (!c) return true;
    if (!song.builtin && c.gen && !(c.gen.version >= GEN_VERSION)) return true;
    return false;
  }

  function upgradeSong(song) {
    if (!song || song.upgrading || song.upgraded) return Promise.resolve(false);
    song.upgrading = true;
    renderSongs();
    toast('🎼 ' + song.title + ' — 보컬에 맞춘 채보를 만드는 중…', 2600);
    return analyzeSong(song, null).then(function (A) {
      var c = makeChart(A, (Date.now() % 99991) + 17, 1);
      song.charts[CHART] = cloneChart(c, song);
      return ST.saveChart(song.id, CHART, c);
    }).then(function () {
      song.upgrading = false;
      song.upgraded = true;
      renderSongs();
      if (App.screen === 'admin') renderAdmin();
      toast('✅ ' + song.title + ' — 채보 준비 완료 (LV ' + (song.charts[CHART].level || 1) + ')', 2200);
      return true;
    }).catch(function (e) {
      song.upgrading = false;
      console.warn('채보 업그레이드 실패', e);
      return false;
    });
  }

  function scheduleUpgrades() {
    var queue = App.songs.filter(needsUpgrade);
    if (!queue.length) return;
    var i = 0;
    (function next() {
      if (i >= queue.length) return;
      var song = queue[i++];
      upgradeSong(song).then(function () { setTimeout(next, 80); });
    })();
  }

  function applySavedChart(songId, diff, chart) {
    var song = App.songs.filter(function (s) { return s.id === songId; })[0];
    if (!song || !chart) return;
    var up = String(diff).toUpperCase();
    /* 2026-12-25 — 🎹 건반 채보 이번 1회 새로 생성: m/key/pianoVer 없는 옛 PIANO 캐시는
       무시하고 지운다(수록곡은 새 내장 charts.js 채보로 바로 교체·저장, 내 음악·공개곡은
       건반 선택 때 새로 자동 생성해 덮어쓴다). 보컬·큰북 캐시는 건드리지 않는다. */
    if (up === 'PIANO' && !pianoChartCurrent(chart)) {
      try { ST.delChart(songId, 'PIANO'); } catch (e) { }
      var fresh = song.charts.PIANO;
      if (song.builtin && pianoChartCurrent(fresh)) {
        try { ST.saveChart(songId, 'PIANO', fresh); } catch (e2) { }
      }
      App._pianoStale = (App._pianoStale || 0) + 1;
      return;
    }
    var c = cloneChart(chart, song);
    c.diff = diff;
    c.difficulty = up;
    /* gen 이 없는 채보만 에디터에서 직접 고친 것 — 자동 생성 채보는 '수정됨' 표시하지 않는다 */
    c.edited = !chart.gen;
    song.charts[up] = c;
  }

  /* ── 공개곡 ────────────────────────────────────────────────────────────
     저장소에 있는 public-songs.json 목록을 읽어 곡 선택 목록 뒤에 붙인다.
     음원·표지·채보는 같은 저장소의 파일을 주소로 바로 받아 쓴다(파일을 기기에 통째로
     넣지 않는다). 채보는 한 번 받아 기기에 캐시하고, 없거나 깨졌으면 오디오를 분석해
     만든다(기존 자동 분석 경로). 공개곡은 읽기 전용 — 삭제·수정 목록에 섞지 않는다. */
  function pubUrl(path) {
    try { return new URL(String(path), document.baseURI).href; } catch (e) { return String(path); }
  }
  function pubIdOf(song) {
    return 'pub-' + String((song && song.id) || '').replace(/^u_/, '').replace(/[^A-Za-z0-9_-]/g, '');
  }
  function isPubId(id) { return String(id || '').indexOf('pub-') === 0; }
  function kindLabel(song) {
    if (!song) return '';
    return song.builtin ? '수록곡' : (song.pub ? '공개곡' : '내 음악');
  }
  function pubEntryOf(song) {
    var id = pubIdOf(song);
    return (App.public || []).filter(function (r) { return r.id === id; })[0] || null;
  }
  function publicSong(rec) {
    return {
      id: rec.id, title: rec.title || '공개곡', artist: rec.artist || '공개곡',
      album: '', from: '공개곡', src: rec.audio ? pubUrl(rec.audio) : null, blob: null,
      theme: THEMES[2], icon: '🌐', cover: rec.cover ? pubUrl(rec.cover) : '',
      bpm: +rec.bpm || 120, phase: 0, duration: +rec.duration || 0,
      builtin: false, pub: true, pubEntry: rec, charts: {},
      chartUrl: rec.chart ? pubUrl(rec.chart) : '', addedAt: rec.addedAt || ''
    };
  }
  function fetchPublicList() {
    if (!root.fetch) return Promise.resolve([]);
    return fetch(pubUrl(PUB_LIST), { cache: 'no-cache' }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }).then(function (data) {
      if (!data || data.format !== PUB_FORMAT || !Array.isArray(data.songs)) return [];
      var seen = {};
      return data.songs.filter(function (rec) {
        if (!rec || !rec.id || !rec.title || !rec.audio) return false;
        if (seen[rec.id]) return false;
        seen[rec.id] = 1;
        return true;
      });
    }).catch(function (e) {
      /* 파일이 없거나 깨졌거나 오프라인 — 조용히 수록곡만으로 연다 */
      try { console.warn('[공개곡] 목록을 읽지 못했습니다 —', e && e.message ? e.message : e); } catch (e2) { }
      return [];
    });
  }
  function pubChartFrom(json, song) {
    var c = (json && json.chart && Array.isArray(json.chart.notes)) ? json.chart : json;
    if (!c || !Array.isArray(c.notes) || !c.notes.length) return null;
    var lv = (song.pubEntry && +song.pubEntry.level) || c.level || 1;
    var ch = cloneChart(Object.assign({
      bpm: song.bpm, duration: song.duration, phase: 0, level: lv, difficulty: CHART
    }, c), song);
    if (!ch.notes || !ch.notes.length) return null;
    ch.level = lv;
    ch.difficulty = CHART;
    return ch;
  }
  function loadPublicChart(song) {
    if (!song || !song.pub) return Promise.resolve(false);
    if (song.charts[CHART]) return Promise.resolve(true);
    if (song.pubChartLoading) return song.pubChartLoading;
    if (!song.chartUrl) { song.pubChartFailed = true; return Promise.resolve(false); }
    song.pubChartLoading = fetch(song.chartUrl, { cache: 'no-cache' }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }).then(function (json) {
      var ch = pubChartFrom(json, song);
      if (!ch) throw new Error('채보 형식이 아닙니다');
      song.charts[CHART] = ch;
      song.pubChartLoading = null;
      return ST.saveChart(song.id, CHART, ch).then(function () { return true; });
    }).catch(function (e) {
      try { console.warn('[공개곡] 채보를 받지 못했습니다 —', song.title, e && e.message ? e.message : e); } catch (e2) { }
      song.pubChartFailed = true;          /* 오디오 분석 경로로 폴백 */
      song.pubChartLoading = null;
      return false;
    });
    return song.pubChartLoading;
  }
  function loadPublicCharts() {
    var list = App.songs.filter(function (s) { return s.pub && !s.charts[CHART]; });
    if (!list.length) return Promise.resolve(0);
    return Promise.all(list.map(loadPublicChart)).then(function (res) {
      var n = res.filter(Boolean).length;
      if (n) renderSongs();
      return n;
    });
  }

  function uploadedSong(rec) {
    var fnTitle = String(rec.name || '내 음악').replace(/\.[^.]+$/, '');
    return {
      id: rec.id, title: rec.title || fnTitle, artist: rec.artist || '내 음악',
      album: rec.album || '',
      from: '기기에서 올림', src: null, blob: rec.blob, mime: rec.mime,
      theme: rec.theme || THEMES[3], icon: rec.icon || '🎧', cover: rec.cover || '',
      coverSource: rec.coverSource || '', coverLocked: !!rec.coverLocked, coverQuery: rec.coverQuery || '',
      bpm: rec.bpm, phase: rec.phase || 0, duration: rec.duration,
      builtin: false, charts: {}, addedAt: rec.addedAt
    };
  }

  /* ── 앨범 표지 — MP3 태그(1순위) → 인터넷 앨범 재킷(2순위) ───────────────
     올린 곡의 표지가 기본 아이콘이면 실제 앨범 표지를 찾아 카드에 붙인다.
     찾은 그림은 400×400 JPEG Data URL 로 기기(IndexedDB)에 저장한다. */
  function mySongs(onlyMissing) {
    return App.songs.filter(function (s) {
      if (s.builtin) return false;
      if (s.pub) return false;                  /* 공개곡은 읽기 전용 — 내 음악 관리 대상이 아니다 */
      if (s.coverLocked) return false;          /* 내 사진으로 직접 고른 표지는 건드리지 않는다 */
      if (onlyMissing && s.cover) return false;
      return true;
    });
  }

  function patchAudio(song, patch) {
    return ST.getAudio(song.id).then(function (rec) {
      if (!rec) return null;
      var next = Object.assign({}, rec, patch);
      return ST.saveAudio(next).then(function () { return next; });
    });
  }

  function applyCoverResult(song, res) {
    if (!song || !res) return Promise.resolve(false);
    var patch = {}, hit = false;
    /* 표지와 함께 — 제목·가수도 깔끔하게. 단, 어설픈 검색 결과로 곡 이름을 망치지 않도록
       MP3 태그(score 1)이거나 검색이 충분히 확실할 때(0.7+)만 이름을 바꾼다. */
    var strong = res.source === 'id3' || (res.score || 0) >= 0.7;
    if (res.cover && res.source !== 'user') {
      /* 검색으로 새 표지를 찾았으면 '내 사진' 고정을 풀어 준다(화면 상태가 실제와 맞게) */
      song.cover = res.cover; patch.cover = res.cover; hit = true;
      if (song.coverLocked) { song.coverLocked = false; patch.coverLocked = false; }
    } else if (res.cover) {
      song.cover = res.cover; patch.cover = res.cover; hit = true;
    }
    if (res.source) { song.coverSource = res.source; patch.coverSource = res.source; }
    if (strong && res.title && res.title.length >= 2 && res.title !== song.title) {
      song.title = res.title; patch.title = res.title; hit = true;
    }
    if (strong && res.artist && res.artist !== song.artist) { song.artist = res.artist; patch.artist = res.artist; }
    if (res.album && strong) { song.album = res.album; patch.album = res.album; }
    if (res.query) { song.coverQuery = res.query; patch.coverQuery = res.query; }
    if (res.trackName) { song.trackName = res.trackName; patch.trackName = res.trackName; }
    patch.coverAt = Date.now();
    return patchAudio(song, patch).then(function () { return hit; });
  }

  /* 한 곡 — opt.query 를 주면 그 검색어로, 아니면 태그·파일명으로 */
  function findCoverOne(song, opt) {
    opt = opt || {};
    if (!song || song.builtin || !CO) return Promise.resolve(null);
    return ST.getAudio(song.id).then(function (rec) {
      if (!rec) return null;
      var src = {
        id: rec.id, name: rec.name || (song.title + '.mp3'), blob: rec.blob,
        title: rec.title || '', artist: rec.artist || ''
      };
      return CO.find(src, { query: opt.query, onlySearch: opt.onlySearch, state: opt.state, delay: opt.delay })
        .then(function (res) { return applyCoverResult(song, res).then(function () { return res; }); });
    }).catch(function (e) { console.warn('표지 찾기 실패', e); return null; });
  }

  /* 여러 곡 — 기본 표지인 내 음악을 차례로(요청 몰림 방지) */
  function coverBatch(opt) {
    opt = opt || {};
    if (App.coverRunning) return App.coverRunning;
    var list = mySongs(opt.onlyMissing !== false);
    var stat = { total: list.length, done: 0, found: 0, missed: 0 };
    if (!list.length) return Promise.resolve(stat);
    var state = {}, i = 0;
    function next() {
      if (i >= list.length || (opt.limit && stat.done >= opt.limit)) {
        App.coverRunning = null;
        return Promise.resolve(stat);
      }
      var song = list[i++];
      return findCoverOne(song, { state: state, delay: opt.delay == null ? 240 : opt.delay })
        .then(function (res) {
          if (res && res.cover) stat.found++; else stat.missed++;
        }).catch(function () { stat.missed++; })
        .then(function () {
          stat.done = i;
          try {
            renderSongs();
            if (App.screen === 'admin') renderPanelMine();
            if (opt.onProgress) opt.onProgress(stat, song);
          } catch (e) { console.warn('표지 갱신 화면 오류', e); }
          return next();
        });
    }
    App.coverRunning = next();
    return App.coverRunning;
  }

  function coverStatus(s) {
    if (s.coverLocked || s.coverSource === 'user') return '내 사진';
    if (s.coverSource === 'id3') return 'MP3 태그 그림';
    if (s.coverSource === 'itunes' || s.coverSource === 'itunes-url') return '인터넷에서 찾음';
    return s.cover ? '표지 있음' : '기본 아이콘';
  }

  function renderCoverList() {
    var box = $('cvList');
    if (!box) return;
    var mine = App.songs.filter(function (s) { return !s.builtin && !s.pub; });
    box.innerHTML = mine.length ? mine.map(function (s) {
      return '<div class="cvrow" data-s="' + s.id + '">' +
        '<div class="cvthumb"' + (s.cover ? ' style="background-image:url(\'' + esc(s.cover) + '\')"' : '') + '>' +
        (s.cover ? '' : '🎵') + '</div>' +
        '<div class="cvm"><b>' + esc(s.title) + '</b><div class="sub">' + esc(s.artist) + ' · ' + coverStatus(s) + '</div></div>' +
        '<button class="mini" data-act="cv-find" title="검색어를 고쳐 다시 찾기">🔎</button>' +
        '<button class="mini blue" data-act="cv-pic" title="내 사진으로 표지 바꾸기">📷</button>' +
        '</div>' +
        '<div class="cvqline hidden" data-q="' + s.id + '">' +
        '<input class="cvq" placeholder="가수 곡명" value="' + esc(s.coverQuery || s.title) + '">' +
        '<button class="mini gold" data-act="cv-go" data-s="' + s.id + '">찾기</button></div>';
    }).join('')
      : '<div class="muted" style="padding:6px 0 10px">아직 올린 음악이 없습니다. 상단 <b>🎧 올리기</b>로 MP3를 올리면 표지도 함께 찾아 드립니다.</div>';
  }

  function setCoverStat(msg) {
    var el = $('cvStat');
    if (el) el.innerHTML = msg;
  }

  function openCovers() {
    modalOpen(
      '<h3>🖼️ 앨범 표지 자동 찾기</h3>' +
      '<p class="muted">MP3 안에 든 앨범 아트를 먼저 쓰고, 없으면 <b>곡 제목·가수</b>로 인터넷(iTunes)에서 실제 앨범 재킷을 찾아 붙입니다. 찾은 표지는 이 기기에 저장되어 다음에 바로 보입니다. 음원 파일은 밖으로 나가지 않고 <b>글자만</b> 검색합니다.</p>' +
      '<div class="cvbtn"><button class="mini gold" id="cvAll">🖼️ 표지 찾기</button>' +
      '<span class="muted" id="cvStat" style="margin:0"></span></div>' +
      '<div id="cvList"></div>');
    renderCoverList();
    var all = $('cvAll');
    if (all) all.addEventListener('click', runCoverBatchUI);
  }

  function runCoverBatchUI() {
    if (App.coverRunning) { toast('표지를 찾는 중입니다…', 1200); return; }
    var n = mySongs(true).length;
    if (!n) { setCoverStat('모든 곡에 표지가 있습니다'); return; }
    var btn = $('cvAll');
    if (btn) { btn.disabled = true; btn.textContent = '찾는 중…'; }
    setCoverStat('표지 찾는 중 0/' + n + '…');
    coverBatch({
      onProgress: function (st) { setCoverStat('표지 찾는 중 ' + st.done + '/' + st.total + '…'); }
    }).then(function (st) {
      var b = $('cvAll');
      if (b) { b.disabled = false; b.textContent = '🖼️ 표지 찾기'; }
      setCoverStat('✅ ' + st.found + '곡 찾음' + (st.missed ? ' · ' + st.missed + '곡 못 찾음' : ''));
      renderCoverList();
      renderSongs();
      toast('🖼️ 표지 ' + st.found + '곡을 찾았습니다' + (st.missed ? ' — 못 찾은 곡은 🔎로 검색어를 바꿔 보세요' : ''), 3200);
    });
  }

  /* 내 사진을 표지로 */
  function pickCoverImage(song) {
    if (!song) return;
    var inp = document.createElement('input');
    inp.type = 'file';
    inp.accept = 'image/*';
    inp.onchange = function () {
      var f = inp.files && inp.files[0];
      if (!f) return;
      CO.toDataUrl(f, 400).then(function (d) {
        if (!d) { toast('사진을 읽지 못했어요', 2200); return; }
        song.cover = d; song.coverSource = 'user'; song.coverLocked = true;
        patchAudio(song, { cover: d, coverSource: 'user', coverLocked: true }).then(function () {
          renderSongs(); renderCoverList();
          if (App.screen === 'admin') renderPanelMine();
          toast('📷 내 사진으로 표지를 바꿨습니다', 1800);
        });
      });
    };
    inp.click();
  }

  /* 모달 안 클릭(위임) — 모달 내용은 다시 그려져도 #modalCard 는 그대로다 */
  function onCoverClick(e) {
    var b = e.target.closest('button[data-act]');
    if (!b) return;
    var act = b.getAttribute('data-act');
    if (!act || act.indexOf('cv-') !== 0) return;
    var qbox = b.closest('.cvqline');
    var sid = b.getAttribute('data-s') || (qbox && qbox.getAttribute('data-q'));
    var row = b.closest('.cvrow');
    if (!sid && row) sid = row.getAttribute('data-s');
    var song = sid ? App.songs.filter(function (s) { return s.id === sid; })[0] : null;
    if (!song) return;
    if (act === 'cv-find') {
      var q = (row && row.nextElementSibling && row.nextElementSibling.classList.contains('cvqline'))
        ? row.nextElementSibling : null;
      if (!q) q = b.closest('#cvList') ? b.closest('#cvList').querySelector('.cvqline[data-q="' + sid + '"]') : null;
      if (q) {
        q.classList.toggle('hidden');
        if (!q.classList.contains('hidden')) {
          var inp = q.querySelector('.cvq');
          if (inp) { inp.focus(); inp.select(); }
        }
      }
    } else if (act === 'cv-go') {
      var line = b.closest('.cvqline');
      var input = line && line.querySelector('.cvq');
      var query = input ? input.value.trim() : '';
      if (!query) { toast('검색어를 적어 주세요'); return; }
      b.disabled = true; b.textContent = '…';
      findCoverOne(song, { query: query }).then(function (res) {
        renderSongs(); renderCoverList();
        if (res && res.cover) toast('🖼️ ' + (song.title || '') + ' — 표지를 찾았습니다', 2200);
        else toast('표지를 못 찾았어요 — 다른 검색어로 해 보세요', 2600);
      });
    } else if (act === 'cv-pic') {
      pickCoverImage(song);
    }
  }

  /* ── 곡 선택 화면 (v5 — 곡마다 보컬 채보 1개 · 곡 자체 LV) ──────────────── */
  function renderSongs() {
    var strip = $('songStrip');
    var mode = App.mode;
    strip.innerHTML = App.songs.map(function (s, i) {
      var on = i === App.sel.song;
      var c = chartOf(s, mode);
      var b = App.best[bestKey(s.id, mode)];
      return '<div class="scard' + (on ? ' on' : '') + '" data-i="' + i + '" style="--ca:' + s.theme.a + ';--cb:' + s.theme.b + '">' +
        '<div class="cover"' + (s.cover ? ' style="background-image:url(\'' + esc(s.cover) + '\')"' : '') + '>' +
        (s.cover ? '' : '<b>' + s.icon + '</b>') +
        (s.builtin ? '' : (s.pub ? '<span class="srcc pub">🌐 공개</span>' : '<span class="srcc mine">👤 내 곡</span>')) +
        '<span class="bpm">' + Math.round(s.bpm) + ' BPM</span></div>' +
        '<div class="meta"><div class="t">' + esc(s.title) + '</div><div class="s">' + esc(s.artist) + '</div>' +
        '<div class="b"><span class="rankchip ' + (b ? b.rank : '') + '">LV ' + (c ? (c.level || 1) : (s.upgrading ? '…' : '-')) +
        (b ? ' · ' + b.rank : '') + '</span></div></div></div>';
    }).join('') || '<div class="muted" style="padding:20px">곡이 없습니다. [내 음악]으로 추가해 보세요.</div>';
    strip.querySelectorAll('.scard').forEach(function (el) {
      el.addEventListener('click', function () {
        App.sel.song = +el.getAttribute('data-i');
        renderSongs();
      });
    });
    var song = currentSong();
    if (song) {
      var idx = App.songs.indexOf(song);
      var card = strip.children[idx];
      if (card && card.scrollIntoView) {
        try { card.scrollIntoView({ block: 'nearest', inline: 'center', behavior: 'smooth' }); } catch (e) { }
      }
    }
    renderSongStat();
    fitHelp();
    updateStripNav();
  }

  /* ── 곡 선택 오른쪽 도움말 — 화면 높이가 낮으면 카드 수를 줄여 한 화면에 ──
     회전 후 게임 화면 높이(RHYTHM_LAND.H)가 380px 미만이면 덜 긴요한 카드를 숨긴다. */
  function fitHelp() {
    var hb = $('songHelp');
    if (!hb) return;
    var L = root.RHYTHM_LAND && root.RHYTHM_LAND.state ? root.RHYTHM_LAND.state() : null;
    var H = L && L.H ? L.H : (root.innerHeight || 0);
    hb.classList.toggle('tight', H < 380);
  }

  /* ── 곡 카드 가로 넘김 (13곡) — 좌우 화살표 + 스와이프 ────────────────── */
  function stripStep(dir) {
    var strip = $('songStrip');
    if (!strip) return;
    var card = strip.querySelector('.scard');
    var w = card ? card.getBoundingClientRect().width + 8 : 130;
    var perPage = Math.max(1, Math.floor(strip.clientWidth / w));
    var step = Math.max(2, perPage - 1) * w;      /* 한 칸은 겸쳐 보이게 */
    var max = strip.scrollWidth - strip.clientWidth;
    var left = strip.scrollLeft + dir * step;
    if (left < 0) left = 0;
    if (left > max) left = max;
    if (strip.scrollTo) strip.scrollTo({ left: left, behavior: 'smooth' });
    else strip.scrollLeft = left;
    clearTimeout(stripStep._t);
    stripStep._t = setTimeout(updateStripNav, 360);
  }
  function updateStripNav() {
    var strip = $('songStrip');
    if (!strip) return;
    var max = strip.scrollWidth - strip.clientWidth;
    var p = $('stripPrev'), n = $('stripNext');
    if (p) p.classList.toggle('off', strip.scrollLeft <= 3);
    if (n) n.classList.toggle('off', max <= 3 || strip.scrollLeft >= max - 3);
    var cnt = $('songCount');
    if (cnt) cnt.textContent = (App.sel.song + 1) + ' / ' + App.songs.length + '곡';
  }
  function bindStripNav() {
    var strip = $('songStrip');
    if (!strip) return;
    var p = $('stripPrev'), n = $('stripNext');
    if (p) p.addEventListener('click', function (e) { e.stopPropagation(); stripStep(-1); });
    if (n) n.addEventListener('click', function (e) { e.stopPropagation(); stripStep(1); });
    var raf = 0;
    strip.addEventListener('scroll', function () {
      if (raf) return;
      raf = requestAnimationFrame(function () { raf = 0; updateStripNav(); });
    }, { passive: true });
    root.addEventListener('resize', function () { setTimeout(updateStripNav, 80); });
  }

  function currentSong() { return App.songs[App.sel.song] || null; }
  function currentChart() {
    var s = currentSong();
    return s ? (chartOf(s, App.mode) || null) : null;
  }

  /* ── 채보 모드 스위치 — 🎤 보컬 | 🎹 건반 | 🥁 큰북 ────────────────────── */
  function renderModeSwitch() {
    var box = $('chartMode');
    if (!box) return;
    box.querySelectorAll('.cmbtn').forEach(function (b) {
      var on = b.getAttribute('data-cmode') === App.mode;
      b.classList.toggle('on', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }
  function setChartMode(mode) {
    mode = normMode(mode);
    if (App.mode === mode) { renderModeSwitch(); return App.mode; }
    App.mode = mode;
    App.sel.mode = mode;
    App.sel.diff = modeKey(mode);
    lsSet(LS_MODE, mode);
    renderModeSwitch();
    renderSongs();
    toast(MODE_INFO[mode].icon + ' ' + MODE_INFO[mode].label + ' 채보', 1000);
    return App.mode;
  }

  function renderSongStat() {
    var song = currentSong(), mode = App.mode, mi = MODE_INFO[mode];
    var c = chartOf(song, mode);
    if (!song) { $('songStat').innerHTML = ''; return; }
    var best = App.best[bestKey(song.id, mode)];
    var st = c ? E.chartStats(c) : null;
    var lvTxt = c ? (c.level || 1) : (song.upgrading ? '…' : '-');
    var sub = mi.desc + (song.pub ? ' · 공개곡' : '');
    $('songStat').innerHTML =
      '<div class="songhero">' +
      '<div class="sh-lv"><span>LV</span><b>' + lvTxt + '</b></div>' +
      '<div class="sh-info">' +
      '<div class="sh-line">' + mi.icon + ' <b>' + mi.label + '</b> · 🎼 <b>' + Math.round(song.bpm) + '</b> BPM · ' + kindLabel(song) + '</div>' +
      (st
        ? '<div class="sh-line">노트 <b>' + st.total + '</b>개 · 롱 <b>' + st.long + '</b> · 플릭 <b>' + st.flick + '</b> · 크리티컬 <b>' + st.critical + '</b></div>'
        : '<div class="sh-line">' + (mode === 'vocal' && song.upgrading ? '가수 목소리로 채보를 만드는 중…' : mi.icon + ' ' + mi.label + ' 채보 없음 — ▶ 시작하면 바로 만들어 시작합니다') + '</div>') +
      '<div class="sh-sub">' + sub + '</div>' +
      '</div>' +
      (best ? '<div class="sh-best"><span class="sb-nick" title="' + esc(bestNick(best)) + '">' + esc(bestNick(best)) +
        '</span> 최고<br>' + fmt(best.score) + ' (' + best.rank + ')</div>' : '') +
      '</div>';
    var speed = App.settings.speed;
    $('speedRange').value = speed; $('speedVal').textContent = speed.toFixed(1) + 'x';
    $('offsetRange').value = App.settings.offset; $('offsetVal').textContent = App.settings.offset + 'ms';
    var recs = $('songRecs');
    if (recs) {
      recs.innerHTML = '<div class="rec' + (best ? '' : ' none') + '">' + '<span class="rd">' + mi.icon + ' ' + mi.label + ' 기록</span>' +
        (best ? '<span class="rn" title="' + esc(bestNick(best)) + '">' + esc(bestNick(best)) + '</span>' : '') +
        '<span class="rr" style="color:' + (best && best.rank === 'F' ? '#ff9a9a' : '#ffe07a') + '">' + (best ? best.rank : '–') + '</span>' +
        '<span class="rs">' + (best ? fmt(best.score) : (c ? '기록 없음' : '채보 없음')) + '</span>' +
        '<span class="ra">' + (best ? (best.acc * 100).toFixed(1) + '%' : '') + '</span></div>';
    }
  }

  /* ── 오디오·분석 ─────────────────────────────────────────────────────── */
  function audioContext() {
    if (!App.audioCtx) {
      var C = root.AudioContext || root.webkitAudioContext;
      if (C) {
        try { App.audioCtx = new C({ latencyHint: 'interactive' }); }
        catch (e) { App.audioCtx = new C(); }
      }
    }
    if (App.audioCtx && App.audioCtx.state === 'suspended') { try { App.audioCtx.resume(); } catch (e) { } }
    return App.audioCtx;
  }

  /* ── 오디오 풀기 (v4: 스테레오 L/R 유지) ──────────────────────────────
     가수 목소리는 보통 정중앙, 반주 악기는 좌우로 퍼져 있다. 그래서 모노로
     섞지 않고 L·R 을 따로 남겨 분석기에 넘긴다(Mid/Side 중앙 보컬 분리). */
  function decodeToMono(arrayBuffer, targetRate) {
    var ctx = audioContext();
    if (!ctx) return Promise.reject(new Error('오디오를 쓸 수 없습니다'));
    return ctx.decodeAudioData(arrayBuffer.slice(0)).then(function (buf) {
      var ch = buf.numberOfChannels, n = buf.length, i, c;
      var left = new Float32Array(n), right = new Float32Array(n);
      var l = buf.getChannelData(0), r = ch > 1 ? buf.getChannelData(1) : l;
      for (i = 0; i < n; i++) { left[i] = l[i]; right[i] = r[i]; }
      var mono = new Float32Array(n);
      for (i = 0; i < n; i++) mono[i] = (left[i] + right[i]) * 0.5;
      var sr = targetRate || 22050;
      if (buf.sampleRate === sr) return { pcm: mono, left: left, right: ch > 1 ? right : null, sr: sr, duration: buf.duration, channels: ch };
      var ratio = buf.sampleRate / sr, outN = Math.floor(n / ratio);
      function resample(a) {
        var out = new Float32Array(outN);
        for (var q = 0; q < outN; q++) {
          var x = q * ratio, i0 = Math.floor(x), f = x - i0;
          var va = a[i0] || 0, vb = a[i0 + 1] || 0;
          out[q] = va + (vb - va) * f;
        }
        return out;
      }
      return { pcm: resample(mono), left: resample(left), right: ch > 1 ? resample(right) : null,
               sr: sr, duration: buf.duration, channels: ch };
    });
  }

  function songArrayBuffer(song) {
    if (song.blob) return song.blob.arrayBuffer();
    return fetch(song.src).then(function (r) { return r.arrayBuffer(); });
  }

  function analyzeSong(song, onProgress) {
    return songArrayBuffer(song).then(function (buf) {
      return decodeToMono(buf, 22050);
    }).then(function (m) {
      return AN.analyzeAsync(m.pcm, m.sr, { onProgress: onProgress, left: m.left || m.pcm, right: m.right || null });
    });
  }

  /* 곡 하나 → 모드별 채보 하나 (보컬 v5 · 🎹 건반 · 🥁 큰북) */
  function makeModeChart(A, mode, seed, density) {
    mode = normMode(mode);
    var key = modeKey(mode);
    var c = (mode === 'piano') ? AN.generatePiano(A, { seed: seed, density: density })
      : (mode === 'drum') ? AN.generateDrum(A, { seed: seed, density: density })
      : AN.generate(A, CHART, { seed: seed, density: density });
    c.duration = Math.round(A.duration * 1000) / 1000;
    c.bpm = A.bpm;
    c.phase = Math.round(A.phase * 1000) / 1000;
    c.difficulty = key;
    var n = E.normalizeChart(c);
    delete n.__normalized;
    n.bpm = A.bpm; n.phase = Math.round(A.phase * 1000) / 1000; n.duration = Math.round(A.duration * 1000) / 1000;
    n.difficulty = key;
    n.level = E.estimateLevel(n, { bpm: A.bpm, vocalNps: mode === 'vocal' ? A.vocalNps : 0 });
    n.stats = E.chartStats(n);
    return n;
  }
  function makeChart(A, seed, density) { return makeModeChart(A, 'vocal', seed, density); }

  /* 곡 ID + 모드 → 항상 같은 씨앗(자동 생성 재현용) */
  function stableSeed(str) {
    var h = 2166136261;
    str = String(str || '');
    for (var i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = (h * 16777619) >> 0; }
    return (Math.abs(h) % 90000) + 101;
  }

  /* ── 자동 생성 중 짧은 진행 표시 ("🎹 건반 채보 생성 중...") ── */
  function showChartGen(mode, on, pct) {
    var el = $('chartGen');
    if (!el) return;
    if (!on) { el.classList.add('hidden'); return; }
    var mi = MODE_INFO[normMode(mode)];
    var tx = $('chartGenTxt');
    if (tx) { tx.textContent = mi.icon + ' ' + mi.label + ' 채보 생성 중...'; tx.setAttribute('data-mode', normMode(mode)); }
    el.setAttribute('data-mode', normMode(mode));
    el.classList.remove('hidden');
    var bar = $('chartGenBar');
    if (bar && pct != null) bar.style.width = Math.max(2, Math.min(100, Math.round(pct * 100))) + '%';
  }

  /* ── 선택한 모드의 채보가 없으면 지금 바로 생성 → 저장(캐시) → 즉시 플레이 ──
     내장곡 사전 생성본이 지워졌을 때·공개곡·보컬만 저장한 기기 MP3 등
     어떤 경우라도 에러나 안내로 막지 않고 오디오를 분석해 만든 뒤 바로 시작한다. */
  function ensureChartAndPlay(song, mode, opt) {
    mode = normMode(mode);
    var key = modeKey(mode);
    song._genPend = song._genPend || {};
    if (song._genPend[key]) return song._genPend[key];
    showChartGen(mode, true, 0.02);
    var seed = (opt && opt.seed != null) ? opt.seed : stableSeed(song.id + ':' + key);
    var job = Promise.resolve(false);
    /* 공개곡 보컬은 저장소 채보를 먼저 받아 보고, 없으면 오디오를 분석해 만든다 */
    if (mode === 'vocal' && song.pub && song.chartUrl && !song.charts[key]) {
      job = loadPublicChart(song).then(function (ok) { return !!ok; }).catch(function () { return false; });
    }
    job.then(function (got) {
      if (got && song.charts[key]) return song.charts[key];
      /* 수록곡 PIANO 는 새 내장 charts.js 채보로 바로 교체·저장(분석 없이) */
      if (key === 'PIANO' && song.builtin) {
        var fb = freshBuiltinPiano(song);
        if (fb) {
          song.charts.PIANO = fb;
          return ST.saveChart(song.id, 'PIANO', fb).then(function () { return song.charts.PIANO; });
        }
      }
      showChartGen(mode, true, 0.08);
      return analyzeSong(song, function (pr) { showChartGen(mode, true, 0.10 + pr * 0.62); }).then(function (A) {
        showChartGen(mode, true, 0.86);
        var chart = makeModeChart(A, mode, seed, 1);
        chart.difficulty = key;
        song.charts[key] = cloneChart(chart, song);
        song.charts[key].difficulty = key;
        return ST.saveChart(song.id, key, chart).then(function () { return song.charts[key]; });
      });
    }).then(function () {
      delete song._genPend[key];
      showChartGen(mode, false);
      if (App.screen === 'songs') renderSongs();
      App._chartGenCount = (App._chartGenCount || 0) + 1;
      App._lastChartGen = { song: song.id, mode: mode, key: key, at: Date.now() };
      var o2 = {};
      if (opt) for (var k in opt) o2[k] = opt[k];
      o2.mode = mode;
      o2._ensured = true;
      startPlay(song, o2);
    }).catch(function (e) {
      delete song._genPend[key];
      showChartGen(mode, false);
      console.warn('채보 자동 생성 실패', e);
      toast('채보를 만들지 못했어요: ' + (e && e.message ? e.message : e), 2800);
    });
    song._genPend[key] = job;
    return job;
  }

  /* ── 내 음악 올리기 ───────────────────────────────────────────────────── */
  function pickAudio() {
    var inp = document.createElement('input');
    inp.type = 'file';
    inp.accept = 'audio/*,.mp3,.wav,.m4a,.ogg,.flac';
    inp.onchange = function () {
      var f = inp.files && inp.files[0];
      if (!f) return;
      uploadAudio(f);
    };
    inp.click();
  }

  function uploadAudio(file) {
    var name = file.name || '내 음악';
    var card = modalOpen(
      '<h3>🎧 ' + esc(name) + '</h3>' +
      '<p class="muted">음악을 풀어 박자를 찾고, 가수 목소리에 맞춘 채보를 만드는 중입니다.<br>곡 길이에 따라 5~20초 걸려요.</p>' +
      '<div class="progress"><i id="upBar"></i></div>' +
      '<p class="muted" id="upTxt" style="margin-top:8px">준비…</p>');
    var bar = card.querySelector('#upBar'), txt = card.querySelector('#upTxt');
    function prog(p, msg) {
      bar.style.width = Math.round(p * 100) + '%';
      if (msg) txt.textContent = msg;
    }
    audioContext();
    prog(0.03, '파일을 읽는 중…');
    var tags = null, coverP = Promise.resolve(null);
    file.arrayBuffer().then(function (buf) {
      /* 1순위 — MP3 안의 앨범 아트·제목·가수 */
      prog(0.06, '음악 정보(앨범 그림)를 읽는 중…');
      try { tags = CO.parseId3(new Uint8Array(buf)); } catch (e) { tags = null; }
      if (tags && tags.picture && tags.picture.bytes && tags.picture.bytes.length > 64) {
        coverP = CO.toDataUrl(new Blob([tags.picture.bytes], { type: tags.picture.mime || 'image/jpeg' }), CO.MAX);
      }
      prog(0.09, '오디오를 푸는 중…');
      return decodeToMono(buf, 22050);
    }).then(function (m) {
      prog(0.12, '스펙트럼 분석 중…');
      return AN.analyzeAsync(m.pcm, m.sr, {
        left: m.left || m.pcm, right: m.right || null,
        onProgress: function (p) { prog(0.12 + p * 0.66, '스펙트럼 분석 ' + Math.round(p * 100) + '%'); }
      }).then(function (A) {
        return coverP.then(function (cover) { return { A: A, dur: m.duration, cover: cover }; });
      });
    }).then(function (o) {
      prog(0.82, '채보를 만드는 중…');
      var id = 'u_' + Date.now().toString(36);
      var seed = (Date.now() % 99991) + 7;
      var chart = makeChart(o.A, seed, 1);
      /* 지금 골라 둔 모드가 보컬이 아니면 같은 분석 결과로 그 모드 채보도 바로 만들어 둔다 */
      var modeNow = App.mode;
      var modeChart = null, modeSeed = stableSeed(id + ':' + modeKey(modeNow));
      if (modeNow !== 'vocal') modeChart = makeModeChart(o.A, modeNow, modeSeed, 1);
      var rec = {
        id: id, name: name, mime: file.type || 'audio/mpeg', blob: file,
        duration: Math.round(o.dur * 1000) / 1000, bpm: o.A.bpm, phase: o.A.phase,
        theme: THEMES[3 + (App.songs.length % 2)], icon: ICONS[Math.floor(Math.random() * ICONS.length)],
        title: (tags && tags.title) || '',
        artist: (tags && tags.artist) || '',
        album: (tags && tags.album) || '',
        cover: o.cover || '',
        coverSource: o.cover ? 'id3' : '',
        addedAt: Date.now()
      };
      prog(0.94, '저장 중…');
      return ST.saveAudio(rec).then(function () {
        return ST.saveChart(id, CHART, chart);
      }).then(function () {
        if (modeChart) return ST.saveChart(id, modeKey(modeNow), modeChart);
      }).then(function () {
        var song = uploadedSong(rec);
        song.charts[CHART] = cloneChart(chart, song);
        if (modeChart) {
          modeChart.difficulty = modeKey(modeNow);
          song.charts[modeKey(modeNow)] = cloneChart(modeChart, song);
          song.charts[modeKey(modeNow)].difficulty = modeKey(modeNow);
        }
        App.songs.push(song);
        App.sel.song = App.songs.length - 1;
        prog(1, '완료!');
        return song;
      });
    }).then(function (song) {
      modalClose();
      /* 🎧 내 음악으로 플레이 — 곡 선택 화면을 거치지 않아도 여기서 방을 자동으로 연다 */
      try { if (!ROOM.on) roomCreate(true); } catch (e) { }
      renderSongs();
      toast('🎵 채보 준비 완료 — 바로 시작합니다', 1600);
      setTimeout(function () { startPlay(song, { mode: App.mode }); }, 260);
      /* 2순위 — 태그에 그림이 없으면 인터넷(iTunes)에서 앨범 재킷을 찾는다 */
      if (!song.cover) {
        findCoverOne(song, { delay: 200 }).then(function (res) {
          if (res && res.cover) {
            renderSongs();
            toast('🖼️ ' + (song.title || '내 음악') + ' — 앨범 표지를 찾았습니다', 2200);
          }
        });
      }
    }).catch(function (e) {
      console.error(e);
      modalClose();
      toast('음악을 읽지 못했어요: ' + (e && e.message ? e.message : e), 3000);
    });
  }

  /* ── 플레이 ───────────────────────────────────────────────────────────── */
  function speedToLookAhead(speed) {
    return 3.0 / (0.5 + 0.42 * clamp(speed, 1, 12));
  }

  function startPlay(song, opt) {
    /* v5 — 곡마다 채보 하나. 두 번째 인자는 예전 호출 호환을 위해 난이도 문자열도 받는다.
       2026-12-23 — opt.mode(또는 현재 고른 모드)의 채보가 없으면 지금 바로 만들어 저장하고 시작한다. */
    if (typeof opt === 'string') opt = {};
    opt = opt || {};
    song = song || currentSong();
    if (!song) { toast('곡을 먼저 골라 주세요'); return; }
    var mode = opt.chart ? normMode(opt.mode || 'vocal') : normMode(opt.mode || App.mode);
    var key = modeKey(mode);
    var chart = opt.chart || chartOf(song, mode);
    /* 🎹 건반 — pianoVer<2(m/key 없는 옛 캐시)면 이번 1회만 무시하고 새로 생성한다 */
    if (mode === 'piano' && !opt.chart && chart && !pianoChartCurrent(chart)) {
      var fbP = song.builtin ? freshBuiltinPiano(song) : null;
      if (fbP) {
        song.charts.PIANO = fbP;
        try { ST.saveChart(song.id, 'PIANO', fbP); } catch (e) { }
        chart = fbP;
      } else {
        delete song.charts.PIANO;
        try { ST.delChart(song.id, 'PIANO'); } catch (e) { }
        chart = null;
      }
    }
    if (!chart) {
      /* 채보가 없다고 막지 않는다 — 즉시 분석·생성 → 기기에 캐시 → 바로 플레이 */
      return ensureChartAndPlay(song, mode, opt);
    }
    if (opt.chart) {
      chart = cloneChart(Object.assign({ duration: song.duration, bpm: song.bpm, phase: song.phase, level: chart.level || 1 }, chart), song);
      chart.difficulty = key;
    }
    stopPlay(true);

    App.sel.song = App.songs.indexOf(song);
    App.sel.diff = key;
    App.sel.mode = mode;
    var look = speedToLookAhead(App.settings.speed);
    var P = {
      song: song, diff: key, mode: mode, chart: chart,
      run: E.createRun(chart, { syncMs: App.settings.offset, fail: App.settings.fail, autoplay: !!opt.autoplay }),
      audio: null, url: null, preview: !!opt.preview, fromEditor: !!opt.fromEditor,
      paused: false, done: false, started: false, raf: 0,
      lookAhead: look, damage: 0, lastJudge: '', judgeT: 0,
      anchorT: 0, anchorP: 0, countdown: 0, pressed: {},
      clockSt: { init: false }, latency: 0,
      pointers: {}, holds: {}, holdNote: null, skillFired: {}
      /* holds — 길게 잡고 있는 롱노트를 손가락(pointerId)별로 따로 기억한다.
         2026-12-22 X자 쌍 롱노트: 두 손가락이 동시에 서로 다른 롱노트를 잡고 교차해도
         각 pointerId 가 처음 잡은 note idx 를 끝까지 따라간다(가까운 레인으로 다시 매칭하지 않는다). */
    };
    P.chart = P.run.chart;
    P.chart.level = chart.level || 1;
    P.chart.phase = chart.phase || 0;
    P.chart.difficulty = key;
    App.P = P;
    root.RHYTHM_APP.P = P;

    var R = App.renderer;
    R.setChart({ theme: song.theme, icon: song.icon, title: song.title, cover: song.cover || '' });
    R.clearFx();
    if (R.clearSkill) R.clearSkill();
    skillEdge(false);
    show('scr-play');
    App.screen = 'play';
    R.resize();
    $('hudTitle').textContent = song.title;
    $('hudDiff').textContent = 'LV ' + (chart.level || 1) + ' · ' + MODE_INFO[mode].icon + ' ' + MODE_INFO[mode].label;
    $('hudDiff').setAttribute('data-mode', mode);
    try { document.body.setAttribute('data-chart-mode', mode); } catch (e) { }
    $('hudScore').textContent = '0';
    $('hudLife').style.width = '100%';
    $('hudLifeWrap').classList.remove('low');
    $('hudLifeTxt').textContent = 'LIFE 100';
    $('hudCombo').classList.remove('on');
    $('hudJudge').classList.remove('on');
    $('playHint').textContent = opt.autoplay ? '자동 연주(미리보기)' : '노트가 판정선에 닿을 때 — 판정선 아래를 눌러도 됩니다';
    $('playHint').classList.remove('gone');
    clearTimeout(App._hintT);
    App._hintT = setTimeout(function () { var h = $('playHint'); if (h) h.classList.add('gone'); }, 5200);

    /* 오디오 준비 */
    var audio = new Audio();
    audio.preload = 'auto';
    audio.volume = App.settings.volume;
    if (song.blob) {
      P.url = URL.createObjectURL(song.blob);
      audio.src = P.url;
    } else {
      audio.src = song.src;
    }
    P.audio = audio;
    P.autoplayRun = !!opt.autoplay;
    P.songEnd = songEndOf(P);
    P.lastNoteEnd = lastNoteEndOf(P.chart);
    P.wallPlay = 0;                    /* 실제로 재생된 벽시계 시간 — 종료 안전장치 */
    P.maxTime = 0;
    /* 곡 종료 — 오디오가 끝나면 반드시 결과 화면으로 간다.
       오디오의 currentTime 은 곡 끝(오디오 length)에서 멈추므로 시간만 기다리면
       영영 끝나지 않는다 → ended 이벤트를 종료의 첫 번째 신호로 삼는다. */
    audio.addEventListener('ended', function () { if (App.P === P) finishSong(P); });
    audio.addEventListener('durationchange', function () { if (App.P === P) P.songEnd = songEndOf(P); });
    audio.addEventListener('loadedmetadata', function () { if (App.P === P) P.songEnd = songEndOf(P); });
    audio.addEventListener('error', function () {
      if (App.P !== P || P.done) return;
      toast('음악을 재생하지 못했어요: ' + (audio.error && audio.error.code ? 'code ' + audio.error.code : '알 수 없음'), 2600);
      finishSong(P);
    });
    /* 사용자 클릭 안에서 한 번 재생했다 멈춰 두면, 카운트다운 뒤 재생이 막히지 않는다 */
    try {
      var unlock = audio.play();
      if (unlock && unlock.then) unlock.then(function () { try { audio.pause(); audio.currentTime = 0; } catch (e) { } }, function () { });
    } catch (e) { }

    try { streamStart(P); } catch (e) { }
    countdownThenStart(P);
  }

  function countdownThenStart(P) {
    var cd = $('countdown');
    cd.classList.remove('hidden');
    var seq = ['3', '2', '1', 'GO!'];
    var i = 0;
    function step() {
      if (App.P !== P) return;
      if (i >= seq.length) {
        cd.classList.add('hidden');
        beginPlaying(P);
        return;
      }
      cd.innerHTML = seq[i] + (i === seq.length - 1 ? '' : '<small>READY</small>');
      i++;
      setTimeout(step, i === seq.length ? 420 : 620);
    }
    step();
  }

  /* ── 곡 종료 ────────────────────────────────────────────────────────────
     곡이 실제로 끝나는 시각 = 채보 길이와 오디오 길이 중 짧은 쪽.
     (내 음악 MP3/WAV 는 둘이 거의 같다. 채보가 더 길어도 오디오가 끝나면 끝이다.) */
  function songEndOf(P) {
    var cd = (P && P.chart) ? (+P.chart.duration || 0) : 0;
    var a = P && P.audio;
    var ad = (a && isFinite(a.duration) && a.duration > 0) ? a.duration : 0;
    if (cd > 0 && ad > 0) return Math.min(cd, ad);
    return cd || ad || 0;
  }

  /* 채보에서 마지막 노트가 끝나는 시각 — 끝자락 노트의 판정 창을 남겨 두기 위해 */
  function lastNoteEndOf(chart) {
    var end = 0, notes = (chart && chart.notes) || [];
    for (var i = 0; i < notes.length; i++) end = Math.max(end, notes[i].to || notes[i].t || 0);
    return end;
  }

  /* 곡이 끝났다 — 남은 노트를 MISS 로 정리하고 결과 화면으로.
     오디오 ended·시간 초과·벽시계 안전장치 어느 쪽에서 불려도 한 번만 처리한다. */
  function finishSong(P) {
    if (!P || App.P !== P || P.done || P.endedOnce) return;
    P.done = true;
    P.songEnded = true;
    if (P.raf) cancelAnimationFrame(P.raf);
    P.raf = 0;
    if (P.started && (P.maxTime || 0) < 0.8) {
      /* 음악이 사실상 재생되지 않았다 — 점수 대신 곡 선택으로 돌려보낸다 */
      try { P.audio.pause(); } catch (e) { }
      toast('음악을 재생하지 못했어요 — 다시 시작해 주세요', 2600);
      setTimeout(function () { if (App.P === P) { stopPlay(false); setScreen('songs'); renderSongs(); } }, 80);
      return;
    }
    endPlay(P);
  }

  function beginPlaying(P) {
    if (App.P !== P) return;
    var a = P.audio;
    try { a.currentTime = 0; } catch (e) { }
    var pr = a.play();
    if (pr && pr.catch) pr.catch(function () { toast('소리를 재생할 수 없어요 — 화면을 한 번 눌러 주세요', 2600); });
    P.started = true;
    P.time = 0;
    P.clockSt = { init: false };
    P.latency = outputLatency();
    P.raf = requestAnimationFrame(tick);
  }

  /* ── 오디오 시계 (v5) ───────────────────────────────────────────────────
     Android <audio> 의 currentTime 은 프레임마다 30~60ms 씩 계단으로 끊긴다.
     그대로 쓰면 노트가 떨리거나 반 프레임 늦게 판정선에 닿는다. 그래서
     performance.now() 경과로 부드럽게 보간하고, 실제 currentTime 과 25ms 이상
     벌어질 때만 남은 차이의 20%(최대 10ms/프레임)씩 서서히 맞춘다.
       · 0.30초 이상 벌어지면(seeking·버퍼링) 즉시 다시 고정한다.
       · 출력 지연(outputLatency/baseLatency)은 50ms 까지만 반영해
         '귀에 들리는 소리 시점'과 '판정선 통과 시점'을 맞춘다. */
  var CLOCK_DRIFT = 0.025, CLOCK_RESET = 0.30, CLOCK_FIX = 0.20;
  var CLOCK_STEP = 0.010, CLOCK_CORR_MAX = 0.12, LAT_MAX = 0.05;

  function clockEstimate(st, audioT, nowSec) {
    if (!st.init) { st.init = true; st.t = audioT; st.p = nowSec; st.corr = 0; return audioT; }
    var raw = st.t + (nowSec - st.p) + st.corr;
    var d = audioT - raw;
    if (Math.abs(d) >= CLOCK_RESET) { st.t = audioT; st.p = nowSec; st.corr = 0; return audioT; }
    if (Math.abs(d) >= CLOCK_DRIFT) {
      st.corr = clamp(st.corr + clamp(d * CLOCK_FIX, -CLOCK_STEP, CLOCK_STEP), -CLOCK_CORR_MAX, CLOCK_CORR_MAX);
    }
    return st.t + (nowSec - st.p) + st.corr;
  }

  function outputLatency() {
    var ctx = App.audioCtx;
    if (!ctx) return 0;
    var l = 0;
    try {
      if (typeof ctx.outputLatency === 'number' && isFinite(ctx.outputLatency)) l = ctx.outputLatency;
      else if (typeof ctx.baseLatency === 'number' && isFinite(ctx.baseLatency)) l = ctx.baseLatency;
    } catch (e) { l = 0; }
    return clamp(l, 0, LAT_MAX);
  }

  function clock(P) {
    var a = P.audio;
    if (!a) return 0;
    var t = a.currentTime || 0;
    var lat = P.latency || 0;
    if (a.paused) return Math.max(0, t - lat);
    if (!P.clockSt) P.clockSt = { init: false };
    var est = clockEstimate(P.clockSt, t, performance.now() / 1000);
    return Math.max(0, est - lat);
  }

  var lastFrame = 0;
  function tick(ts) {
    var P = App.P;
    if (!P || P.paused || P.done) return;
    var now = clock(P);
    P.time = now;
    var dt = lastFrame ? Math.min(0.06, (ts - lastFrame) / 1000) : 0.016;
    lastFrame = ts;
    if (now > (P.maxTime || 0)) P.maxTime = now;
    /* 일시정지·화면 꺼짐 동안에는 raf 가 멈추므로 이 시간도 멈춘다 */
    P.wallPlay = (P.wallPlay || 0) + dt;
    var ev = E.update(P.run, now);
    for (var i = 0; i < ev.length; i++) handleEvent(P, ev[i]);
    if (P.damage > 0) P.damage = Math.max(0, P.damage - dt * 2.6);
    if (P.judgeT && performance.now() - P.judgeT > 260) {
      $('hudJudge').classList.remove('on'); P.judgeT = 0;
    }
    updateHud(P);
    updateSkill(P);
    var pressed = [];
    for (var k in P.pressed) if (P.pressed[k]) pressed.push(P.pressed[k].lane);
    App.renderer.draw({
      now: now, notes: P.chart.notes, state: P.run.state,
      lookAhead: P.lookAhead, sync: P.run.sync,
      bpm: P.chart.bpm, phase: P.chart.phase || 0,
      pressed: pressed, damage: P.damage
    });
    if (P.run.failed) {
      P.done = true;
      P.raf = 0;
      setTimeout(function () { if (App.P === P) endPlay(P); }, 700);
      try { P.audio.pause(); } catch (e) { }
      return;
    }
    /* 종료 — 세 겹으로 보장한다.
       ① 오디오 ended(위 이벤트) ② 곡 끝 시각 도달 ③ 재생된 벽시계 시간이 곡 길이를 넘김
       끝자락에 아직 판정 중인 노트가 있으면 그 창(±0.25초)이 닫힐 때까지는 기다린다. */
    var endAt = P.songEnd || (P.songEnd = songEndOf(P));
    var pending = Math.max(0, (P.run.unitSum || 0) - (P.run.judgedUnits || 0));
    if (P.audio && P.audio.ended) {
      finishSong(P);
      return;
    }
    if (endAt > 0 && now >= endAt - 0.02 && (pending === 0 || now >= (P.lastNoteEnd || 0) + 0.25)) {
      finishSong(P);
      return;
    }
    if (endAt > 0 && P.wallPlay >= endAt + 1.5) {
      finishSong(P);
      return;
    }
    P.raf = requestAnimationFrame(tick);
  }

  function handleEvent(P, ev) {
    if (ev.kind === 'judge') {
      var n = P.chart.notes[ev.note];
      var w = n ? n.w : 2;
      /* 플릭을 그냥 탭했거나 반대 방향으로 밀었을 때 — 화살표 방향을 바로 알려 준다 */
      var hint = '';
      if (ev.flick === 'tap' || ev.flick === 'wrong') hint = flickHintOf(ev.needDir || (n && n.dir));
      if (ev.judge === 'miss') {
        App.renderer.addMiss(ev.lane, w);
        P.damage = Math.min(1, P.damage + 0.55);
        sfx('miss', n ? n.type : '');
      } else {
        App.renderer.addHit(ev.lane, w, ev.judge, {
          type: n ? n.type : 'tap', dir: n ? n.dir : null, tail: !!ev.tail,
          flickOk: ev.flick !== 'tap' && ev.flick !== 'wrong'   /* 탭으로 낮춘 플릭은 슬래시 없이 */
        });
        /* 🎹 건반 모드 — 노트의 MIDI 음높이(m)로 피아노 합성음. m 이 없거나 설정이 끔이면 기존 판정음 */
        var pMidi = (P.mode === 'piano' && App.settings.pianoSfx !== false && n && n.m != null && isFinite(+n.m)) ? +n.m : null;
        if (pMidi != null) {
          playPianoNote(pMidi, ev.judge, n.type === 'long' && !ev.tail, n.type || '', !!ev.tail);
        } else {
          sfx(ev.judge, n ? n.type : '');
        }
      }
      showJudge(ev.judge, !!ev.tail, hint);
      try { streamPushEv(ev.lane, w, ev.judge, !!ev.tail, ev.flick || ''); } catch (e) { }
    } else if (ev.kind === 'fail') {
      P.damage = 1;
    }
  }

  function showJudge(j, tail, hint) {
    var el = $('hudJudge');
    var label = { perfect: 'PERFECT', great: 'GREAT', good: 'GOOD', bad: 'BAD', miss: 'MISS' }[j] || '';
    var txt = label + (tail ? ' ◆' : '') + (hint ? ' ' + hint : '');
    var cls = 'hud-judge on ' + j + (hint ? ' hint' : '');
    /* 같은 판정이 연달아 들어올 때는 DOM 을 다시 쓰지 않고 표시 시간만 늘린다 */
    if (el.getAttribute('data-t') !== txt) {
      el.innerHTML = label + (tail ? ' ◆' : '') + (hint ? '<small class="jhint">' + hint + '</small>' : '');
      el.setAttribute('data-t', txt);
    }
    if (el.className !== cls) el.className = cls;
    clearTimeout(showJudge._t);
    showJudge._t = setTimeout(function () { el.classList.remove('on'); }, hint ? 420 : 220);
  }

  /* ── 스킬 연출 ─────────────────────────────────────────────────────────
     콤보 구간(30·60·100·150·200)에 닿으면 화면이 화려해진다 — 컷인 배너, 레일 오로라,
     판정 바 색·불꽃 강화. 점수·판정 규칙은 건드리지 않아 기록·등급은 그대로다. */
  var SKILLS = [
    { at: 30, id: 'highlight', icon: '✨', label: '하이라이트!', sub: '터치선 네온 강화', color: '#ff3ea5' },
    { at: 60, id: 'boost', icon: '🔥', label: '퍼펙트 부스트!', sub: '판정 불꽃 강화', color: '#ffcf3d' },
    { at: 100, id: 'fever', icon: '💎', label: '콤보 피버!', sub: '레일 오로라 점등', color: '#57e6ff' },
    { at: 150, id: 'starlight', icon: '🌈', label: '스타라이트!', sub: '전 레인 섬광', color: '#b98bff' },
    { at: 200, id: 'overdrive', icon: '⚡', label: '오버드라이브!', sub: '터치선 최대 발광', color: '#ff7a3d' }
  ];
  var SKILL_GAP = 7;          /* 같은 구간이 다시 터지기까지(초) */
  var SKILL_DUR = 2.8;

  function skillEdge(on, color) {
    var el = $('skillEdge');
    if (!el) return;
    if (color) el.style.setProperty('--skill-c', color);
    el.classList.toggle('on', !!on);
  }
  /* 스킬 발동 차임 — 타격음과 같은 합성기로 짧게 올라가는 아르페지오 */
  function skillChime() {
    var ctx = App.audioCtx;
    if (!ctx || ctx.state !== 'running') return;
    var vol = seVolume();
    if (vol <= 0.001) return;
    var t = ctx.currentTime + 0.01, out = seOut(ctx);
    var steps = [0, 4, 7, 12];
    for (var i = 0; i < steps.length; i++) {
      seBeep(ctx, out, t + i * 0.05, 784 * Math.pow(2, steps[i] / 12), 0.40 - i * 0.05, 'triangle', 0.05 * vol);
    }
    seBeep(ctx, out, t, 392, 0.22, 'sine', 0.035 * vol);
  }

  function updateSkill(P) {
    var R = App.renderer;
    if (!R) return;
    var combo = P.run.combo || 0;
    var wall = performance.now() / 1000;
    if (!P.skillFired) P.skillFired = {};
    var busy = R.skillState && R.skillState();
    if (!busy) {
      for (var i = 0; i < SKILLS.length; i++) {
        var s = SKILLS[i];
        var last = P.skillFired[s.at] == null ? -99 : P.skillFired[s.at];
        if (combo < s.at || wall - last < SKILL_GAP) continue;
        P.skillFired[s.at] = wall;
        if (R.startSkill) {
          R.startSkill({ id: s.id, label: s.label, sub: s.sub, color: s.color, icon: s.icon, at: s.at, dur: SKILL_DUR });
        }
        if (STREAM.on) STREAM.skillNew = s.id;
        skillEdge(true, s.color);
        clearTimeout(App._skillEdgeT);
        App._skillEdgeT = setTimeout(function () { skillEdge(false); }, SKILL_DUR * 1000);
        skillChime();
        break;
      }
    }
    if (R.setFever) R.setFever(combo >= 100);
  }

  function updateHud(P) {
    var r = P.run;
    var score = Math.round(1e6 * r.scoreSum / Math.max(1e-6, r.maxScoreSum));
    $('hudScore').textContent = fmt(clamp(score, 0, 1000000));
    var pr = clamp((P.time || 0) / Math.max(1, P.chart.duration), 0, 1);
    var pe = $('hudProg'); if (pe) pe.style.width = (pr * 100) + '%';
    var life = clamp(r.life, 0, 100);
    $('hudLife').style.width = life + '%';
    $('hudLifeWrap').classList.toggle('low', life < 30);
    $('hudLifeTxt').textContent = 'LIFE ' + Math.round(life);
    var combo = r.combo;
    $('hudCombo').classList.toggle('on', combo >= 2);
    if (combo >= 2) $('hudCombo').querySelector('b').textContent = combo;
    P.score = score;
  }

  /* ── 소리 효과 끝 ─────────────────────────────────────────────────────── */
  /* ── 타격음(SE) ───────────────────────────────────────────────────────── */
  /* Web Audio 로 그 자리에서 합성한다 — 소리 파일을 불러오지 않아 지연이 없다.
     설정의 타격음(se) 0이면 끔, 그 밖에는 0~100% 볼륨. */
  App.seCounts = { perfect: 0, great: 0, good: 0, bad: 0, miss: 0, critical: 0, flick: 0, empty: 0, tail: 0 };

  function seVolume() {
    var v = App.settings.se == null ? 0.7 : +App.settings.se;
    return clamp(v, 0, 1);
  }
  function seOut(ctx) {
    if (!App.seMaster || App.seMaster.context !== ctx) {
      App.seMaster = ctx.createGain();
      App.seMaster.gain.value = 1;
      App.seMaster.connect(ctx.destination);
    }
    return App.seMaster;
  }
  function seNoise(ctx) {
    if (App.seNoiseBuf && App.seNoiseBuf.sampleRate === ctx.sampleRate) return App.seNoiseBuf;
    var n = Math.max(64, Math.floor(ctx.sampleRate * 0.2));
    var b = ctx.createBuffer(1, n, ctx.sampleRate);
    var d = b.getChannelData(0);
    for (var i = 0; i < n; i++) d[i] = Math.random() * 2 - 1;
    App.seNoiseBuf = b;
    return b;
  }
  function seBeep(ctx, out, t, freq, dur, type, gain, glideTo) {
    var o = ctx.createOscillator(), g = ctx.createGain();
    o.type = type || 'sine';
    o.frequency.setValueAtTime(freq, t);
    if (glideTo) o.frequency.exponentialRampToValueAtTime(glideTo, t + dur * 0.85);
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(Math.max(0.0004, gain), t + 0.003);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    o.connect(g); g.connect(out);
    o.start(t); o.stop(t + dur + 0.03);
  }
  function seClick(ctx, out, t, dur, gain, freq, q) {
    var src = ctx.createBufferSource();
    src.buffer = seNoise(ctx);
    var bp = ctx.createBiquadFilter();
    bp.type = 'bandpass';
    bp.frequency.value = freq || 2400;
    bp.Q.value = q || 0.8;
    var g = ctx.createGain();
    g.gain.setValueAtTime(Math.max(0.0004, gain), t);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    src.connect(bp); bp.connect(g); g.connect(out);
    src.start(t, 0, dur + 0.02);
    src.stop(t + dur + 0.03);
  }

  /* ── 타격음 설계 ───────────────────────────────────────────────────────
     2026-12-22 정석호 님 지시 — "판정별 사운드를 달리해줘. 퍼펙트를 가장 밝은 소리로."
     (2026-12-16 의 '모두 같은 1180Hz 단음' 설계를 판정별 차별화로 바꾼다.)
     판정마다 높이·밝기를 다르게 해 귀로 바로 구분된다. 위로 갈수록 높고 밝고 화사하다.

       PERFECT  1760Hz(A6) 트라이앵글 + 2637Hz(E7) 사인 + 3520Hz(A7) 사인 + 6.5kHz 노이즈 —
                가장 높고 밝은 차임. 크리티컬 PERFECT 는 4186Hz·7.8kHz 반짝임을 더하고,
                플릭 정방향 PERFECT 는 3520Hz·노이즈를 살짝 키워 더 경쾌하게 울린다.
       GREAT    1318Hz(E6) 트라이앵글 + 1976Hz(B6) 사인 — PERFECT 보다 한 톤 낮은 차분한 중간 밝기
       GOOD      880Hz(A5) 트라이앵글 + 659Hz(E5) 사인 — 더 낮고 부드러운(둔한) 톤
       BAD       415Hz(G#4) 사각파(살짝 내려가는 글라이드) + 208Hz 트라이앵글 — 더 낮고 탁한 짧은 톤
       MISS      120Hz 톱니파 — 가장 낮은 둔탁음(실패 신호, 예전 그대로)
       empty     660Hz 사인 — 빈 레인을 눌렀을 때의 작은 중립 틱
     모든 소리는 짧은 attack(3ms)·지수 decay 봉투라 연타·동시치기에서도 세로로 쌓이지 않고,
     설정의 타격음(se) 볼륨과 끔을 그대로 따른다. */
  var SE_PLANS = {
    perfect: [
      { f: 1760, d: 0.070, w: 'triangle', g: 0.20 },
      { f: 2637, d: 0.048, w: 'sine', g: 0.09 },
      { f: 3520, d: 0.030, w: 'sine', g: 0.045 },
      { noise: true, d: 0.010, g: 0.040, f2: 6500 }
    ],
    great: [
      { f: 1318.5, d: 0.065, w: 'triangle', g: 0.20 },
      { f: 1976, d: 0.036, w: 'sine', g: 0.050 }
    ],
    good: [
      { f: 880, d: 0.060, w: 'triangle', g: 0.17 },
      { f: 659.3, d: 0.045, w: 'sine', g: 0.050 }
    ],
    bad: [
      { f: 415.3, d: 0.065, w: 'square', g: 0.10, glideTo: 370 },
      { f: 207.7, d: 0.060, w: 'triangle', g: 0.08 }
    ],
    miss: [
      { f: 120, d: 0.16, w: 'sawtooth', g: 0.08 }
    ],
    empty: [
      { f: 660, d: 0.035, w: 'sine', g: 0.07 }
    ]
  };

  function seCopy(list) {
    var out = [];
    for (var i = 0; i < list.length; i++) out.push(Object.assign({}, list[i]));
    return out;
  }
  function sePlan(kind, noteType) {
    var j = String(kind || 'good').toLowerCase();
    if (j === 'perfect' && (noteType === 'critical' || noteType === 'flick')) {
      var p = seCopy(SE_PLANS.perfect);
      p[2].g = 0.060;
      if (noteType === 'critical') {
        p.push({ f: 4186, d: 0.026, w: 'sine', g: 0.055 });
        p[3] = { noise: true, d: 0.010, g: 0.050, f2: 7800 };
      } else {
        p[3] = { noise: true, d: 0.012, g: 0.055, f2: 7000 };
      }
      return p;
    }
    return seCopy(SE_PLANS[j] || SE_PLANS.good);
  }

  function sfx(kind, noteType) {
    var ctx = App.audioCtx;
    if (!ctx || ctx.state !== 'running') return;
    var vol = seVolume();
    if (vol <= 0.001) return;
    var t = ctx.currentTime + 0.004;
    var out = seOut(ctx);
    var j = kind || 'good';
    var type = noteType || '';
    var key = (j !== 'miss' && j !== 'bad') && (type === 'critical' || type === 'flick') ? type : j;
    App.seCounts[key] = (App.seCounts[key] || 0) + 1;
    App.seLast = { kind: j, type: type, at: Date.now() };
    var plan = sePlan(j, type);
    for (var i = 0; i < plan.length; i++) {
      var p = plan[i];
      if (p.noise) seClick(ctx, out, t, p.d, p.g * vol, p.f2, 1.2);
      else seBeep(ctx, out, t, p.f, p.d, p.w, p.g * vol, p.glideTo);
    }
  }

  /* ── 🎹 건반 피아노 합성음 ────────────────────────────────────────────
     2026-12-25 정석호 님 — "건반 채보 막대마다 해당 피아노음(도·레·미)" · 선택 "곡 조성(키) 보정 피아노음".
     PIANO 모드에서만 막대 타격 시 고정 차임 대신 노트의 MIDI 음높이(m)로 맑고 따뜻한
     전자 피아노 소리를 그 자리에서 합성한다.
       · 주파수 440 × 2^((m − 69)/12)
       · 기본음(트라이앵글) + 약한 2·3배음(사인) + 5ms 어택 + 지수 감쇠(ADSR) + 로우패스 필터
       · PERFECT 가장 밝고 풍성(크리티컬은 옥타브 하모닉 살짝 추가) > GREAT > GOOD > BAD
       · MISS 는 피아노음 없이 기존 120Hz 미스음 그대로
       · 롱노트 머리는 살짝 길게 유지(서스테인), 꼬리는 짧고 여리게. 코드 쌍은 두 음이 함께 울린다.
       · 설정의 타격음(se) 볼륨·끔을 따르고, 전용 컴프레서로 찢어짐을 막는다. */
  var PIANO_BASE_GAIN = 0.30;
  var PIANO_PLANS = {
    perfect: { gain: 1.00, bright: 1.00, decay: 0.95, sustain: 0.30, att: 0.005 },
    great:   { gain: 0.78, bright: 0.62, decay: 0.80, sustain: 0.24, att: 0.005 },
    good:    { gain: 0.56, bright: 0.36, decay: 0.65, sustain: 0.18, att: 0.005 },
    bad:     { gain: 0.36, bright: 0.14, decay: 0.42, sustain: 0.10, att: 0.007 }
  };
  App.pianoCounts = { notes: 0, long: 0, tail: 0, chords: 0, lastMidi: null, lastJudge: '' };
  function pianoFreq(midi) { return 440 * Math.pow(2, (midi - 69) / 12); }
  function pianoPlan(judge, isLong, isTail) {
    var j = String(judge || 'good').toLowerCase();
    var p = PIANO_PLANS[j] || PIANO_PLANS.good;
    var o = Object.assign({}, p);
    if (isLong) { o.decay *= 1.7; o.sustain = Math.min(0.6, o.sustain + 0.16); o.gain = Math.min(1.2, o.gain * 1.05); }
    if (isTail) { o.decay *= 0.72; o.sustain *= 0.8; o.gain *= 0.72; }
    o.base = PIANO_BASE_GAIN;
    o.abs = Math.round(PIANO_BASE_GAIN * o.gain * 1000) / 1000;
    o.dur = Math.round(o.decay * (0.85 + 0.5 * o.sustain) * 1000) / 1000;
    return o;
  }
  function pianoVoices(plan, noteType, judge) {
    var v = [{ ratio: 1, type: 'triangle', g: 0.52 + 0.10 * plan.bright }];
    v.push({ ratio: 2, type: 'sine', g: 0.05 + 0.14 * plan.bright });
    v.push({ ratio: 3, type: 'sine', g: 0.02 + 0.07 * plan.bright });
    if (String(judge || '').toLowerCase() === 'perfect' && noteType === 'critical') {
      v.push({ ratio: 2, type: 'sine', g: 0.10 });          /* 크리티컬 PERFECT — 옥타브 하모닉 살짝 */
      v.push({ ratio: 4, type: 'sine', g: 0.04 * plan.bright });
    }
    return v;
  }
  function pianoCutoff(freq, plan) { return clamp(freq * (2.0 + 5.0 * plan.bright), 900, 12000); }
  function pianoOut(ctx) {
    if (!App.pianoMaster || App.pianoMaster.context !== ctx) {
      var g = ctx.createGain();
      g.gain.value = 1;
      try {
        var comp = ctx.createDynamicsCompressor();
        comp.threshold.value = -14; comp.knee.value = 18; comp.ratio.value = 6;
        comp.attack.value = 0.003; comp.release.value = 0.18;
        g.connect(comp); comp.connect(ctx.destination);
      } catch (e) { g.connect(ctx.destination); }
      App.pianoMaster = g;
    }
    return App.pianoMaster;
  }
  function playPianoNote(midi, judge, isLong, noteType, isTail) {
    var ctx = App.audioCtx;
    if (!ctx || ctx.state !== 'running') return false;
    var vol = seVolume();
    if (vol <= 0.001) return false;
    if (!(midi != null && isFinite(+midi))) return false;
    var m = Math.round(+midi);
    var j = String(judge || 'good').toLowerCase();
    if (j === 'miss') { sfx('miss', noteType || ''); return false; }
    var type = noteType || '';
    var plan = pianoPlan(j, !!isLong, !!isTail);
    var freq = pianoFreq(m);
    var t = ctx.currentTime + 0.004;
    var out = pianoOut(ctx);
    var dur = plan.decay * (0.85 + 0.5 * plan.sustain);
    var peak = plan.abs * vol;
    var att = plan.att || 0.005;

    /* 살짝 로우패스 — 판정이 밝을수록 더 열린다(둔한 BAD 는 컷오프 낮게) */
    var lp = null;
    try {
      lp = ctx.createBiquadFilter();
      lp.type = 'lowpass';
      lp.frequency.setValueAtTime(pianoCutoff(freq, plan), t);
      lp.Q.value = 0.7;
      lp.connect(out);
    } catch (e) { lp = null; }
    var bus = lp || out;

    var voices = pianoVoices(plan, type, j);
    for (var i = 0; i < voices.length; i++) {
      var v = voices[i];
      var o = ctx.createOscillator(), g = ctx.createGain();
      o.type = v.type;
      o.frequency.setValueAtTime(freq * v.ratio, t);
      var vp = Math.max(0.0005, peak * v.g);
      g.gain.setValueAtTime(0.0001, t);
      g.gain.linearRampToValueAtTime(vp, t + att);
      g.gain.exponentialRampToValueAtTime(Math.max(0.0003, vp * plan.sustain), t + att + dur * 0.42);
      g.gain.exponentialRampToValueAtTime(0.0001, t + att + dur);
      o.connect(g); g.connect(bus);
      o.start(t); o.stop(t + att + dur + 0.04);
    }

    var key = (j !== 'miss' && j !== 'bad') && (type === 'critical' || type === 'flick') ? type : j;
    App.seCounts[key] = (App.seCounts[key] || 0) + 1;
    App.seLast = { kind: j, type: type, at: Date.now(), midi: m, piano: true, long: !!isLong, tail: !!isTail };
    App.pianoCounts.notes = (App.pianoCounts.notes || 0) + 1;
    App.pianoCounts.lastMidi = m;
    App.pianoCounts.lastJudge = j;
    if (isLong) App.pianoCounts.long = (App.pianoCounts.long || 0) + 1;
    if (isTail) App.pianoCounts.tail = (App.pianoCounts.tail || 0) + 1;
    var pnow = (typeof performance !== 'undefined' ? performance.now() : Date.now());
    if (App._pianoPrev && pnow - App._pianoPrev.at < 80 && App._pianoPrev.midi !== m && !isTail) {
      App.pianoCounts.chords = (App.pianoCounts.chords || 0) + 1;
    }
    App._pianoPrev = { midi: m, at: pnow };
    return true;
  }

  function seLabelText() {
    var v = seVolume();
    return v > 0.001 ? '🔊 타격음 ' + Math.round(v * 100) + '%' : '🔇 타격음 끔';
  }
  function refreshSeBtn() {
    var b = $('btnSe');
    if (b) b.textContent = seLabelText();
  }
  function toggleSe() {
    if (seVolume() > 0.001) {
      App.seLast = seVolume();
      App.settings.se = 0;
    } else {
      App.settings.se = App.seLast || 0.7;
    }
    saveSettings();
    refreshSeBtn();
    if (App.settings.se > 0) sfx('good', 'tap');
    toast(App.settings.se > 0 ? '타격음 켬' : '타격음 끔', 1100);
  }

  /* ── 입력 ─────────────────────────────────────────────────────────────── */
  /* 플릭 노트 — 화살표 방향으로 이만큼(게임 좌표 px) 이상 가로로 밀어야 방향 인정.
     2026-12-22 정석호 님 지시: 정방향 + PERFECT 타이밍만 PERFECT, 반대 방향은 MISS,
     그냥 탭(이동 부족)은 PERFECT 불가(GOOD 상한). */
  var FLICK_PX = 22;
  function flickHintOf(dir) { return dir === 'left' ? '← 밀기' : '→ 밀기'; }
  /* 그동안 쌓인 판정 이벤트를 화면·소리·중계로 흩는다 */
  function drainEvents(P) {
    for (var i = 0; i < P.run.events.length; i++) handleEvent(P, P.run.events[i]);
    P.run.events.length = 0;
  }
  /* 화면 좌표 → 게임 좌표.
     가로모드의 90도 회전과 세로모드의 프레임 축소를 landscape.js 가 모두 역변환한다. */
  function pointOf(e) {
    var L = root.RHYTHM_LAND;
    if (L && L.toLocal) return L.toLocal(e.clientX, e.clientY);
    var box = $('playCv').getBoundingClientRect();
    return { x: e.clientX - box.left, y: e.clientY - box.top };
  }
  /* 레인(소수) — 판정선 위(노트가 내려오는 트랙)든 아래(터치 패드)든
     그 높이의 사다리꼴 폭으로 역투영해 레인을 정한다. */
  function laneFloatFromPoint(x, y) {
    var R = App.renderer;
    if (!R) return 0;
    if (R.laneAtFloat) return R.laneAtFloat(x, y);
    return laneFromPoint(x, y) + 0.5;
  }
  function laneFromPoint(x, y) {
    var R = App.renderer;
    if (!R) return 0;
    if (R.laneAt) return R.laneAt(x, y);
    var pr = R.project(0);
    var w = pr.halfW * 2, left = R.W / 2 - pr.halfW;
    return clamp(Math.floor((x - left) / (w / LANES)), 0, LANES - 1);
  }

  function onDown(e) {
    if (WATCH.on) return;
    var P = App.P;
    if (!P || !P.started || P.paused || P.done) return;
    if (P.autoplayRun) return;
    if (e.target.closest && (e.target.closest('#btnPause') || e.target.closest('.overlay'))) return;
    e.preventDefault();
    /* 끌기(플릭) 중 손가락·마우스가 캔버스 밖으로 나가도 pointermove 를 계속 받는다 */
    try { var cvs = $('playCv'); if (cvs && cvs.setPointerCapture) cvs.setPointerCapture(e.pointerId); } catch (err) { }
    var pt = pointOf(e);
    var px = pt.x, py = pt.y;
    var laneF = laneFloatFromPoint(px, py);
    var lane = clamp(Math.floor(laneF), 0, LANES - 1);
    P.pressed[e.pointerId] = { lane: lane };
    var t = clock(P);
    /* 플릭 노트 — 누른 순간 바로 판정하지 않고 손가락이 화살표 방향으로 밀릴 때까지 기다린다 */
    var pk = E.peekHitAt ? E.peekHitAt(P.run, laneF, t, { fuzzy: 1.0 }) : null;
    if (pk && pk.hit && pk.type === 'flick') {
      P.pointers[e.pointerId] = {
        lane: lane, laneF: laneF, t0: t, x: px, y: py, idx: pk.idx,
        pendingFlick: true, dir: pk.dir
      };
      return;
    }
    /* 손가락 위치 보정 — 좌우 ±1레인 안의 가장 자연스러운 노트를 집는다 */
    var res = (E.hitAt ? E.hitAt(P.run, laneF, t, { fuzzy: 1.0 }) : E.hit(P.run, lane, t, {}));
    P.pointers[e.pointerId] = { lane: lane, laneF: laneF, t0: t, x: px, y: py, idx: res.hit ? res.idx : -1 };
    if (!res.hit) sfx('empty');
    drainEvents(P);
    if (res.hit && res.type === 'long') {
      if (!P.holds) P.holds = {};
      P.holds[e.pointerId] = { idx: res.idx, laneF: laneF };
    }
  }

  /* 끌기(드래그) — 누른 채 옆으로 문지르면 눌린 레인이 따라간다(롱·플릭).
     플릭 노트를 잡고 있으면 가로로 FLICK_PX 이상 움직인 순간 그 방향으로 판정한다. */
  function onMove(e) {
    var P = App.P;
    if (!P || !P.pointers[e.pointerId]) return;
    var pt = pointOf(e);
    var lane = clamp(Math.floor(laneFloatFromPoint(pt.x, pt.y)), 0, LANES - 1);
    if (P.pressed[e.pointerId]) P.pressed[e.pointerId].lane = lane;
    var p = P.pointers[e.pointerId];
    if (!p.pendingFlick) return;
    var dx = pt.x - p.x;
    if (Math.abs(dx) < FLICK_PX) return;
    /* 방향대로 밀었다 — 이 순간 판정한다. 정방향이면 타이밍 판정(최고 PERFECT), 반대면 MISS */
    p.pendingFlick = false;
    var dir = dx < 0 ? 'left' : 'right';
    var res = E.hitAt(P.run, p.laneF, clock(P), {
      fuzzy: 1.0, onlyIdx: p.idx, flicked: true, flickDir: dir
    });
    if (res.hit) drainEvents(P);
  }

  function onUp(e) {
    var P = App.P;
    if (!P) return;
    var p = P.pointers[e.pointerId];
    delete P.pointers[e.pointerId];
    if (P.pressed[e.pointerId]) delete P.pressed[e.pointerId];
    if (p && p.pendingFlick) {
      p.pendingFlick = false;
      /* 손을 떼기까지 밀지 않았다 — 단순 탭: 방향 없이 판정(PERFECT 불가, GOOD 상한) */
      if (P.run.state[p.idx] === 0) {
        var r0 = E.hitAt(P.run, p.laneF, clock(P), { fuzzy: 1.0, onlyIdx: p.idx });
        if (r0.hit) drainEvents(P);
      }
    }
    if (P.holds && P.holds[e.pointerId]) {
      var h = P.holds[e.pointerId];
      delete P.holds[e.pointerId];
      var r = E.releaseLong(P.run, h.idx, clock(P));
      if (r) drainEvents(P);
    }
  }

  var KEYMAP = { a: 0, s: 1, d: 2, f: 3, g: 4, h: 5, j: 6, k: 7, l: 8, ';': 9, "'": 10, '\\': 11 };
  function onKeyDown(e) {
    if (WATCH.on) return;
    if (App.screen !== 'play' || !App.P) return;
    if (e.key === 'Escape' || e.code === 'Space') { e.preventDefault(); togglePause(); return; }
    /* ← / → — 지금 창 안의 플릭 노트를 그 방향으로 민다(PC 에서도 방향 플릭 가능) */
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
      if (e.repeat) return;
      e.preventDefault();
      var Pk = App.P;
      var dir = e.key === 'ArrowLeft' ? 'left' : 'right';
      var rf = E.hitFlick ? E.hitFlick(Pk.run, clock(Pk), dir) : { hit: false };
      if (!rf.hit) sfx('empty');
      drainEvents(Pk);
      return;
    }
    var lane = KEYMAP[String(e.key).toLowerCase()];
    if (lane == null || e.repeat) return;
    e.preventDefault();
    var P = App.P;
    P.pressed['k' + lane] = { lane: lane };
    var res = E.hit(P.run, lane, clock(P), {});
    if (!res.hit) sfx('empty');
    drainEvents(P);
    if (res.hit && res.type === 'long') {
      if (!P.holds) P.holds = {};
      P.holds['k' + lane] = { idx: res.idx };
    }
  }
  function onKeyUp(e) {
    if (App.screen !== 'play' || !App.P) return;
    var lane = KEYMAP[String(e.key).toLowerCase()];
    if (lane == null) return;
    var P = App.P;
    delete P.pressed['k' + lane];
    if (P.holds && P.holds['k' + lane]) {
      var h = P.holds['k' + lane];
      delete P.holds['k' + lane];
      var r = E.releaseLong(P.run, h.idx, clock(P));
      if (r) drainEvents(P);
    }
  }

  /* ── 일시정지 ─────────────────────────────────────────────────────────── */
  function togglePause() {
    var P = App.P;
    if (!P || !P.started || P.done) return;
    if (P.paused) resumePlay(); else pausePlay();
  }
  function pausePlay() {
    var P = App.P;
    if (!P || P.paused) return;
    P.paused = true;
    try { P.audio.pause(); } catch (e) { }
    if (P.raf) cancelAnimationFrame(P.raf);
    P.raf = 0;
    $('pauseNote').textContent = (P.preview ? '채보 미리보기 — 저장하지 않은 편집 내용입니다.' : '') +
      '노트 ' + P.chart.notes.length + '개 · ' + (P.chart.level || 1) + '레벨';
    refreshSeBtn();
    $('pause').classList.remove('hidden');
    try { streamFrame(P); } catch (e) { }
  }
  function resumePlay() {
    var P = App.P;
    if (!P || !P.paused) return;
    /* 이미 곡이 끝난 채로 멈춰 있었으면 다시 틀지 않고 결과 화면으로 */
    var endAt = P.songEnd || songEndOf(P);
    if (P.audio && P.started && (P.audio.ended || (endAt > 0 && (P.audio.currentTime || 0) >= endAt - 0.05))) {
      $('pause').classList.add('hidden');
      finishSong(P);
      return;
    }
    P.paused = false;
    $('pause').classList.add('hidden');
    var pr = P.audio.play();
    if (pr && pr.catch) pr.catch(function () { });
    P.clockSt = { init: false };
    lastFrame = 0;
    P.raf = requestAnimationFrame(tick);
    try { streamFrame(P); } catch (e) { }
  }
  function stopPlay(silent) {
    var P = App.P;
    if (!P) return;
    P.done = true;
    if (P.raf) cancelAnimationFrame(P.raf);
    P.raf = 0;
    try { P.audio.pause(); } catch (e) { }
    if (P.url) { try { URL.revokeObjectURL(P.url); } catch (e) { } }
    App.P = null;
    root.RHYTHM_APP.P = null;
    if (App.renderer && App.renderer.clearSkill) App.renderer.clearSkill();
    skillEdge(false);
    if (!silent) { $('pause').classList.add('hidden'); }
    if (STREAM.on) { try { streamStop(); } catch (e) { } }
  }

  function endPlay(P) {
    if (App.P !== P || P.endedOnce) return;
    P.endedOnce = true;
    P.done = true;
    $('pause').classList.add('hidden');
    if (P.raf) cancelAnimationFrame(P.raf);
    try { P.audio.pause(); } catch (e) { }
    /* 시간이 다 된 뒤 아직 판정하지 않은 노트는 MISS 로 정리한다(합계 = 노트 수) */
    if (!P.run.failed) E.settle(P.run);
    var res = E.finish(P.run);
    var key = bestKey(P.song.id, P.mode);
    var isNew = false;
    if (!P.preview) {
      isNew = saveBest(key, {
        score: res.score, acc: res.accuracy, rank: res.rank,
        combo: res.maxCombo, counts: res.counts, date: Date.now()
      });
    }
    showResult(P, res, isNew);
    try { streamResult(P, res); } catch (e) { }
  }

  /* ── 결과 무대 — 등급별 조명·빛가루 ────────────────────────────────────────
     결과 화면 배경에 앨범 표지를 흐리게 깔고, 등급 색으로 무대 조명을 켜고,
     작은 빛가루를 캔버스에 띄운다. 모두 pointer-events:none 이라 버튼을 가리지
     않고, 결과 화면을 벗어나면 바로 멈춘다(성능). */
  var FXC = { 'S+': '#ffd257', 'S': '#ffd257', 'A': '#5ad1ff', 'B': '#3ff0a8', 'C': '#b18cff', 'D': '#9fb4d8', 'F': '#ff6b6b' };
  var FXT = {
    'S+': '완벽에 가까운 무대!', 'S': '무대를 다 잡았어요!', 'A': '아주 좋은 리듬이에요',
    'B': '감각이 살아 있어요', 'C': '한 곡 다 채웠어요', 'D': '조금만 더 붙으면!', 'F': '다시 도전해 봐요'
  };
  var FX = { raf: 0, on: false, ps: [], cv: null, ctx: null, w: 0, h: 0, t: 0, col: '#ffd257' };

  function fxResize() {
    var cv = $('resFx');
    if (!cv || !cv.getContext) return;
    FX.cv = cv;
    var w = Math.max(1, cv.offsetWidth || 1), h = Math.max(1, cv.offsetHeight || 1);
    var dpr = Math.min(2, root.devicePixelRatio || 1);
    FX.w = w; FX.h = h;
    cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
    FX.ctx = cv.getContext('2d');
    try { FX.ctx.setTransform(dpr, 0, 0, dpr, 0, 0); } catch (e) { }
  }
  function fxSeed() {
    var ps = [];
    for (var i = 0; i < 34; i++) {
      ps.push({
        x: Math.random(), y: Math.random(), r: 0.7 + Math.random() * 1.4,
        vy: 0.020 + Math.random() * 0.05, vx: (Math.random() - 0.5) * 0.03,
        ph: Math.random() * 6.28, sp: 0.6 + Math.random() * 1.7, a: 0.32 + Math.random() * 0.5
      });
    }
    FX.ps = ps;
  }
  function fxTick(now) {
    if (!FX.on) { FX.raf = 0; return; }
    var ctx = FX.ctx;
    if (!ctx) { FX.raf = 0; return; }
    var dt = Math.min(0.05, (FX.t ? (now - FX.t) / 1000 : 0.016)) || 0.016;
    FX.t = now;
    ctx.clearRect(0, 0, FX.w, FX.h);
    ctx.fillStyle = FX.col;
    for (var i = 0; i < FX.ps.length; i++) {
      var p = FX.ps[i];
      p.y -= p.vy * dt * 6;
      p.x += (p.vx + Math.sin(now / 1500 + p.ph) * 0.02) * dt * 6;
      if (p.y < -0.06) { p.y = 1.06; p.x = Math.random(); }
      if (p.x < -0.06) p.x = 1.06; else if (p.x > 1.06) p.x = -0.06;
      var x = p.x * FX.w, y = p.y * FX.h;
      var tw = 0.55 + 0.45 * Math.sin(now / 380 * p.sp + p.ph);
      ctx.globalAlpha = Math.max(0, p.a * tw);
      ctx.beginPath(); ctx.arc(x, y, p.r, 0, 6.2832); ctx.fill();
      if (p.r > 2.4) {
        ctx.globalAlpha = Math.max(0, p.a * tw * 0.26);
        ctx.beginPath(); ctx.arc(x, y, p.r * 2.8, 0, 6.2832); ctx.fill();
      }
    }
    ctx.globalAlpha = 1;
    FX.raf = requestAnimationFrame(fxTick);
  }
  function startResultFx(rank) {
    if (!$('resFx') || !$('resFx').getContext) return;
    FX.col = FXC[rank] || '#ffd257';
    if (!FX.ps.length) fxSeed();
    fxResize();
    FX.on = true; FX.t = 0;
    if (!FX.raf) FX.raf = requestAnimationFrame(fxTick);
  }
  function stopResultFx() {
    FX.on = false;
    if (FX.raf) cancelAnimationFrame(FX.raf);
    FX.raf = 0;
    if (FX.ctx) { try { FX.ctx.clearRect(0, 0, FX.w, FX.h); } catch (e) { } }
  }

  function showResult(P, res, isNew) {
    var el = $('scr-result');
    var rank = res.rank || 'D';
    setScreen('result');
    el.setAttribute('data-grade', rank);
    el.classList.toggle('failed', !!res.failed);

    /* 곡 — 표지는 배경(흐림)과 썸네일 두 곳에 쓴다 */
    var cov = P.song.cover || '';
    var bg = $('resBgImg');
    bg.style.backgroundImage = cov ? 'url("' + cov + '")' : '';
    bg.classList.toggle('on', !!cov);
    var jk = $('resJacket');
    jk.style.backgroundImage = cov ? 'url("' + cov + '")' : '';
    jk.classList.toggle('has', !!cov);
    $('resJacketIcon').textContent = P.song.icon || '🎵';
    $('resSong').textContent = P.song.title || '';
    $('resArtist').textContent = [P.song.artist, P.song.from].filter(Boolean).join(' · ');
    var rmode = normMode(P.mode || App.mode);
    $('resDiff').textContent = 'LV ' + (P.chart.level || 1);
    var rmp = $('resModePill');
    if (rmp) rmp.textContent = MODE_INFO[rmode].badge;

    /* 등급 — S+ 처럼 두 글자면 링 안에 들어가도록 작게 */
    var rk = $('resRank');
    rk.textContent = rank;
    rk.classList.toggle('r2', String(rank).length > 1);

    /* 점수·정확도 — 숫자는 바로 최종값(기록 검사와 같은 값), 막대는 차오른다 */
    $('resScore').textContent = fmt(res.score);
    var accPct = Math.max(0, Math.min(100, (res.accuracy || 0) * 100));
    $('resAcc').textContent = accPct.toFixed(2) + '%';
    var acb = $('resAccBar');
    acb.style.width = '0%';
    requestAnimationFrame(function () {
      requestAnimationFrame(function () { acb.style.width = accPct.toFixed(2) + '%'; });
    });

    /* 판정 5종 — 카드 · 비율 게이지 · 한 줄 비율 바 */
    var c = res.counts || {};
    var tot = Math.max(1, res.total || 0);
    var rows = [
      ['PERFECT', c.perfect || 0, '#ffe07a'], ['GREAT', c.great || 0, '#7ce7ff'], ['GOOD', c.good || 0, '#9ff0c8'],
      ['BAD', c.bad || 0, '#ffb3a0'], ['MISS', c.miss || 0, '#ff9a9a']
    ];
    $('resCounts').innerHTML = rows.map(function (r) {
      var pc = Math.min(100, r[1] / tot * 100);
      return '<div class="rcard" style="--c:' + r[2] + '"><span>' + r[0] + '</span><b>' + fmt(r[1]) + '</b>' +
        '<div class="cbar"><i data-w="' + pc.toFixed(1) + '"></i></div></div>';
    }).join('');
    $('resRatio').innerHTML = rows.map(function (r) {
      return r[1] > 0 ? '<i style="flex:' + r[1] + ' 1 0;background:' + r[2] + ';color:' + r[2] + '"></i>' : '';
    }).join('');
    setTimeout(function () {
      var bars = document.querySelectorAll('#resCounts .cbar i');
      for (var i = 0; i < bars.length; i++) bars[i].style.width = (bars[i].getAttribute('data-w') || 0) + '%';
    }, 80);
    $('resTotal').textContent = fmt(res.total || 0) + ' 노트';
    $('resCombo').textContent = fmt(res.maxCombo || 0);
    $('resComboCap').textContent = FXT[rank] || '';

    /* 다음 등급까지 — 등급 사다리(C 78만·B 88만·A 93만·S 97.5만·S+ 99.5만) */
    var ladder = [['C', 780000], ['B', 880000], ['A', 930000], ['S', 975000], ['S+', 995000]];
    var nlab = '다음 등급', ngap = '-', npct = 0;
    if (res.failed) { nlab = '다시 도전하면 기록이 남아요'; ngap = ''; }
    else if (rank === 'S+') { nlab = '최고 등급 S+'; ngap = '달성!'; npct = 100; }
    else {
      var prev = 0, next = null, k;
      for (k = 0; k < ladder.length; k++) {
        if (res.score < ladder[k][1]) { next = ladder[k]; break; }
        prev = ladder[k][1];
      }
      if (!next) next = ['S+', 995000];
      ngap = fmt(Math.max(0, next[1] - res.score)) + '점';
      nlab = '다음 ' + next[0] + '까지';
      npct = Math.max(0, Math.min(100, (res.score - prev) / Math.max(1, next[1] - prev) * 100));
    }
    $('resNextLabel').textContent = nlab;
    $('resNextGap').textContent = ngap;
    var nbar = $('resNextBar');
    nbar.style.width = '0%';
    setTimeout(function () { nbar.style.width = npct.toFixed(1) + '%'; }, 120);

    /* 배지 — 신기록 · 풀콤보 · 올퍼펙트 · 최고 기록 */
    var best = App.best[bestKey(P.song.id, P.mode)];
    var bd = [];
    if (isNew) bd.push('<span class="res-badge new">★ NEW RECORD</span>');
    if (res.allPerfect) bd.push('<span class="res-badge ap">ALL PERFECT</span>');
    else if (res.fullCombo) bd.push('<span class="res-badge fc">FULL COMBO</span>');
    if (best && best.score) bd.push('<span class="res-badge best">BEST ' + fmt(best.score) + '</span>');
    $('resBadges').innerHTML = bd.join('');

    startResultFx(rank);
    if (App.renderer) App.renderer.clearFx();
    App.lastResult = { song: P.song, diff: P.diff, mode: normMode(P.mode || App.mode), res: res };
    if (P.preview && P.fromEditor) {
      toast('미리보기 종료 — 에디터로 돌아갑니다', 1500);
      setTimeout(function () { if (root.RHYTHM_EDITOR) root.RHYTHM_EDITOR.reopen(); }, 900);
    }
  }

  /* ── 관리자 ───────────────────────────────────────────────────────────── */
  function portalAdminOK() {
    try { return !!(root.PortalAdmin && root.PortalAdmin.isAdmin && root.PortalAdmin.isAdmin()); } catch (e) { return false; }
  }
  function adminOK() {
    if (portalAdminOK()) return true;
    var s = lsGet(LS_ADMIN, null);
    return !!(s && s.ok && (Date.now() - s.at < 1000 * 60 * 60 * 24 * 30));
  }
  function openAdmin() {
    setScreen('admin');
    App.admin = adminOK();
    $('adminGate').classList.toggle('hidden', App.admin);
    $('adminBody').classList.toggle('hidden', !App.admin);
    $('btnAdminLogout').classList.toggle('hidden', !App.admin);
    if (App.admin) renderAdmin();
    else $('adErr').textContent = '';
  }
  function adminLogin() {
    var nick = ($('adNick').value || '').trim();
    var pw = $('adPw').value || '';
    if (nick !== '석호') { $('adErr').textContent = '닉네임이 ‘석호’여야 합니다.'; return; }
    var hashP = (root.PortalAdmin && root.PortalAdmin.sha256)
      ? root.PortalAdmin.sha256(pw)
      : Promise.resolve(sha256hex(pw));
    hashP.then(function (h) {
      if (h !== ADMIN_HASH) { $('adErr').textContent = '암호가 맞지 않습니다.'; return; }
      lsSet(LS_ADMIN, { ok: true, at: Date.now() });
      App.admin = true;
      $('adminGate').classList.add('hidden');
      $('adminBody').classList.remove('hidden');
      renderAdmin();
      toast('관리자로 열렸습니다');
    });
  }

  function renderAdmin() {
    renderPanelCharts();
    renderPanelAuto();
    renderPanelMine();
    renderPanelData();
  }

  function renderPanelCharts() {
    var html = App.songs.map(function (s) {
      var c = s.charts[CHART];
      var st = c ? E.chartStats(c) : null;
      var best = App.best[s.id];
      return '<div class="card2"' + (s.pub ? ' data-pub="1"' : '') + '><h3>' + (s.icon || '🎵') + ' ' + esc(s.title) +
        ' <span class="muted" style="font-weight:600">· ' + Math.round(s.bpm) + ' BPM · ' + kindLabel(s) + '</span></h3>' +
        '<div class="muted" style="margin-bottom:6px">' + esc(s.artist) + ' — ' + esc(s.from || '') + '</div>' +
        '<div class="chartrow">' +
        '<span class="nm">LV ' + (c ? (c.level || 1) : '-') + '</span>' +
        '<span class="ct">' + (c ? ('<b>' + st.total + '</b>개 · 롱 ' + st.long + ' · 플릭 ' + st.flick + (c.edited ? ' · 수정됨' : '')) : '없음') +
        (best ? ' · 최고 ' + best.rank : '') + '</span>' +
        (c ? '<button class="mini" data-act="test" data-s="' + s.id + '">▶</button>' : '') +
        /* 공개곡은 읽기 전용 — 에디터·자동 생성으로 고치지 않는다(원본은 저장소) */
        (c && !s.pub ? '<button class="mini blue" data-act="edit" data-s="' + s.id + '">✏️</button>' : '') +
        (c ? '<button class="mini" data-act="exp" data-s="' + s.id + '">⬇</button>' : '') +
        (s.pub ? '<span class="pubchip">🌐 공개곡</span>' : '<button class="mini gold" data-act="auto" data-s="' + s.id + '">♻</button>') +
        '</div></div>';
    }).join('');
    $('panelCharts').innerHTML = html || '<div class="muted">곡이 없습니다.</div>';
  }

  function renderPanelMine() {
    var list = App.songs.filter(function (s) { return !s.builtin && !s.pub; });
    var html = '<div class="card2"><h3>🎧 내 음악으로 플레이</h3>' +
      '<p class="muted">기기의 MP3·WAV 파일을 올리면 스펙트럼 분석 → 박자(BPM)·위상 추정 → 가수 목소리에 맞춘 채보 1개를 만들어 바로 플레이합니다. 파일은 이 기기에만 저장됩니다.</p>' +
      '<div class="mrow"><button class="mini gold" id="btnMineAdd" style="padding:10px 14px">＋ 음악 올리기</button>' +
      '<button class="mini" id="btnMineCovers" style="padding:10px 14px">🖼️ 표지 찾기</button></div></div>' +
      (list.length ? list.map(function (s) {
        var c = s.charts[CHART];
        var pe = pubEntryOf(s);
        return '<div class="card2" style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">' +
          '<div class="cvthumb"' + (s.cover ? ' style="background-image:url(\'' + esc(s.cover) + '\')"' : '') + '>' +
          (s.cover ? '' : '🎵') + '</div>' +
          '<div style="flex:1;min-width:0"><b>' + esc(s.title) + '</b>' +
          '<div class="muted">' + esc(s.artist) + ' · ' + Math.round(s.bpm) + ' BPM · ' + Math.round(s.duration) + '초 · ' +
          (c ? 'LV ' + (c.level || 1) + ' · 노트 ' + c.notes.length + '개' : '채보 없음') + ' · ' + coverStatus(s) + '</div></div>' +
          '<button class="mini blue" data-act="mine-cover" data-s="' + s.id + '" title="표지 다시 찾기">🖼️</button>' +
          (pe
            ? '<span class="pubchip">🌐 공개됨</span>' +
              '<button class="mini" data-act="mine-retract" data-s="' + s.id + '" title="공개 취소 파일 만들기">공개 취소 파일</button>'
            : '<button class="mini gold" data-act="mine-pub" data-s="' + s.id + '" title="공개 등록 파일 만들기">🌐 공개 등록</button>') +
          '<button class="mini" data-act="mine-del" data-s="' + s.id + '">삭제</button></div>';
      }).join('') : '<div class="muted">아직 올린 음악이 없습니다.</div>') +
      renderPanelPublic();
    $('panelMine').innerHTML = html;
    var add = $('btnMineAdd');
    if (add) add.addEventListener('click', pickAudio);
    var cv = $('btnMineCovers');
    if (cv) cv.addEventListener('click', openCovers);
  }

  /* 공개 등록 목록 — 저장소 public-songs.json 에 올라간 곡(읽기 전용) */
  function renderPanelPublic() {
    var rows = App.public || [];
    return '<div class="card2" id="pubList"><h3>🌐 공개곡 — 모두가 플레이</h3>' +
      '<p class="muted">저장소 <b>public-songs.json</b> 에 올라간 곡입니다. 모두의 곡 선택 화면에 <b>🌐 공개</b> 배지로 보이고, ' +
      '음원은 받아서 스트리밍하며 채보는 한 번 받아 기기에 캐시합니다. 여기서는 읽기만 합니다(수정·내리기는 저장소에서).</p>' +
      (rows.length ? rows.map(function (r) {
        return '<div class="chartrow" data-pub="' + esc(r.id) + '"><span class="nm">LV ' + (r.level || 1) + '</span>' +
          '<span class="ct"><b>' + esc(r.title) + '</b> · ' + esc(r.artist || '') + ' · ' + Math.round(+r.bpm || 0) + ' BPM</span>' +
          '<span class="pubchip">🌐</span></div>';
      }).join('')
        : '<div class="muted">아직 공개된 곡이 없습니다. 내 음악의 <b>🌐 공개 등록</b>으로 만든 파일을 아르미에게 보내면 저장소에 올라갑니다.</div>') +
      '</div>';
  }

  function renderPanelData() {
    $('panelData').innerHTML =
      '<div class="card2"><h3>💾 채보 백업</h3>' +
      '<p class="muted">수정·자동 생성한 채보를 JSON 한 파일로 내보내거나 가져옵니다. 가져온 채보는 이 기기에 저장됩니다.</p>' +
      '<div class="mrow"><button class="mini" id="btnExpAll">⬇ 전체 내보내기</button>' +
      '<button class="mini blue" id="btnImpAll">⬆ JSON 가져오기</button></div></div>' +
      '<div class="card2"><h3>♻ 기본값으로</h3>' +
      '<p class="muted">수록곡 채보를 처음 배포한 상태로 되돌립니다. 내 음악과 채보는 그대로 둡니다.</p>' +
      '<div class="mrow"><button class="mini" id="btnResetBuiltin">수록곡 채보 초기화</button>' +
      '<button class="mini" id="btnClearAll">모든 로컬 데이터 지우기</button></div></div>' +
      '<div class="card2"><h3>📊 상태</h3><p class="muted" id="dataState"></p></div>';
    $('dataState').textContent = '곡 ' + App.songs.length + '개 (수록 ' + App.songs.filter(function (s) { return s.builtin; }).length +
      ', 내 음악 ' + App.songs.filter(function (s) { return !s.builtin; }).length + ') · 저장 채보 ' +
      '확인 중…';
    ST.allCharts().then(function (rows) {
      var el = $('dataState');
      if (el) el.textContent = '곡 ' + App.songs.length + '개 · 저장된 채보 ' + rows.length + '개 · 기기 저장소 ' +
        (ST.isMemory() ? '메모리(IndexedDB 미지원)' : 'IndexedDB');
    });
    $('btnExpAll').addEventListener('click', exportAllCharts);
    $('btnImpAll').addEventListener('click', importCharts);
    $('btnResetBuiltin').addEventListener('click', function () {
      if (!confirm('수록곡 채보를 처음 상태로 되돌릴까요?')) return;
      var jobs = [];
      App.songs.filter(function (s) { return s.builtin; }).forEach(function (s) {
        MODE_ORDER.forEach(function (md) {
          var k = modeKey(md);
          jobs.push(ST.delChart(s.id, k));
          if (App.builtin[s.id] && App.builtin[s.id][k]) {
            s.charts[k] = cloneChart(Object.assign({
              id: s.id, title: s.title, artist: s.artist, bpm: s.bpm, phase: s.phase, duration: s.duration, difficulty: k
            }, App.builtin[s.id][k]), s);
            s.charts[k].difficulty = k;
          }
        });
      });
      Promise.all(jobs).then(function () { renderAdmin(); renderSongs(); toast('수록곡 채보를 초기화했습니다'); });
    });
    $('btnClearAll').addEventListener('click', function () {
      if (!confirm('이 기기에 저장된 내 음악·채보·배경 사진을 모두 지웁니다. 계속할까요?')) return;
      ST.clearAll().then(function () { location.reload(); });
    });
  }

  function exportAllCharts() {
    var data = { format: 'hanpan-rhythm-charts', version: 1, exportedAt: new Date().toISOString(), songs: [] };
    App.songs.forEach(function (s) {
      var charts = {};
      MODE_ORDER.forEach(function (md) {
        var k = modeKey(md);
        if (s.charts[k]) charts[k] = s.charts[k];
      });
      data.songs.push({ id: s.id, title: s.title, bpm: s.bpm, duration: s.duration, charts: charts });
    });
    var blob = new Blob([JSON.stringify(data)], { type: 'application/json' });
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = '한판리듬-채보-' + new Date().toISOString().slice(0, 10) + '.json';
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 3000);
  }

  function importCharts() {
    var inp = document.createElement('input');
    inp.type = 'file'; inp.accept = '.json,application/json';
    inp.onchange = function () {
      var f = inp.files && inp.files[0];
      if (!f) return;
      f.text().then(function (txt) {
        var data = JSON.parse(txt);
        var jobs = [];
        (data.songs || []).forEach(function (s) {
          var song = App.songs.filter(function (x) { return x.id === s.id; })[0];
          if (!song) return;
          var sc0 = (s.charts && (s.charts[CHART] || s.charts[OLD_DIFFS[OLD_DIFFS.length - 1]])) || null;
          if (!sc0) return;
          var c = E.normalizeChart(Object.assign({}, sc0, {
            id: song.id, title: song.title, artist: song.artist,
            bpm: sc0.bpm || song.bpm, duration: sc0.duration || song.duration,
            difficulty: CHART
          }));
          delete c.__normalized;
          c.level = E.estimateLevel(c, { bpm: c.bpm || song.bpm, vocalNps: (c.gen && c.gen.vocalNps) || 0 });
          c.stats = E.chartStats(c);
          c.phase = sc0.phase || song.phase || 0;
          song.charts[CHART] = cloneChart(c, song);
          jobs.push(ST.saveChart(song.id, CHART, c));
        });
        Promise.all(jobs).then(function () { renderAdmin(); renderSongs(); toast('채보 ' + jobs.length + '개를 가져왔습니다'); });
      }).catch(function (e) { toast('JSON을 읽지 못했어요: ' + e.message, 2600); });
    };
    inp.click();
  }

  /* ── 공개 등록 파일 만들기(관리자) ──────────────────────────────────────────
     브라우저에 GitHub 토큰을 넣지 않는다. 대신 이 곡의 음원·표지·채보를 base64 한 파일로
     묶어 내려받고, 운영자(아르미)가 저장소에 올린다. 올리기 전까지는 아무것도 바뀌지 않는다. */
  function dataUrlParts(d) {
    var s = String(d || ''), i = s.indexOf(',');
    if (i < 0) return null;
    var head = s.slice(0, i), mime = (head.match(/^data:([^;,]+)/) || [])[1] || '';
    return { mime: mime, base64: s.slice(i + 1) };
  }
  function blobBase64(blob) {
    return new Promise(function (resolve, reject) {
      var fr = new FileReader();
      fr.onload = function () { resolve(dataUrlParts(fr.result) || { mime: blob.type || '', base64: '' }); };
      fr.onerror = function () { reject(fr.error || new Error('파일을 읽지 못했습니다')); };
      fr.readAsDataURL(blob);
    });
  }
  function coverBytes(song) {
    var cv = (song && song.cover) || '';
    if (!cv) return Promise.resolve(null);
    var p = dataUrlParts(cv);
    if (p && p.mime && p.base64) return Promise.resolve(p);
    if (/^https?:/i.test(cv)) {              /* 인터넷 표지 주소만 있으면 받아서 넣어 본다 */
      return fetch(cv).then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.blob();
      }).then(blobBase64).catch(function () { return null; });
    }
    return Promise.resolve(null);
  }
  function cleanChart(c) {
    if (!c) return null;
    return {
      bpm: c.bpm, offset: c.offset || 0, phase: c.phase || 0, duration: c.duration,
      difficulty: CHART, level: c.level || 1, laneCount: 12,
      gen: c.gen, vocal: c.vocal,
      notes: (c.notes || []).map(function (n) {
        var o = { t: n.t, lane: n.lane, w: n.w, type: n.type };
        if (n.to != null) o.to = n.to;
        if (n.curve) { o.curve = n.curve; o.endLane = n.endLane; }
        if (n.dir) o.dir = n.dir;
        if (n.pair != null) o.pair = n.pair;      /* 클라이맥스 두 손 동시치기 쌍 */
        return o;
      })
    };
  }
  function safeFileName(s) {
    return String(s == null ? '' : s).replace(/[\\/:*?"<>|]/g, '_').replace(/\s+/g, ' ').trim().slice(0, 60) || '곡';
  }
  function downloadJson(name, text) {
    var blob = new Blob([text], { type: 'application/json' });
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = name;
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 4000);
  }
  function publicBundle(song) {
    if (!song) return Promise.reject(new Error('곡이 없습니다'));
    var chart = song.charts[CHART] || null;
    if (!chart) return Promise.reject(new Error('채보가 없습니다 — 먼저 채보를 만들어 주세요'));
    return ST.getAudio(song.id).then(function (rec) {
      if (!rec || !rec.blob) throw new Error('올린 음악 파일이 기기에 없습니다');
      return Promise.all([blobBase64(rec.blob), coverBytes(song)]).then(function (parts) {
        var audio = parts[0] || { mime: '', base64: '' }, cover = parts[1];
        var id = pubIdOf(song);
        var bundle = {
          format: PUB_BUNDLE, version: 1,
          song: {
            id: id, title: song.title, artist: song.artist || '',
            bpm: Math.round(song.bpm || 0), level: chart.level || 1,
            duration: Math.round((song.duration || chart.duration || 0) * 1000) / 1000
          },
          chart: cleanChart(chart),
          cover: cover ? { mime: cover.mime || 'image/jpeg', base64: cover.base64 } : null,
          audio: { mime: audio.mime || rec.mime || 'audio/mpeg', base64: audio.base64 }
        };
        var json = JSON.stringify(bundle);
        var size = new Blob([json]).size;
        return {
          json: json, size: size, tooBig: size > PUB_MAX, id: id,
          name: '공개곡_' + safeFileName(song.title) + '.json'
        };
      });
    });
  }
  function registerPublic(song) {
    toast('🌐 공개 등록 파일을 만드는 중…', 2200);
    publicBundle(song).then(function (b) {
      downloadJson(b.name, b.json);
      var card = modalOpen(
        '<h3>🌐 공개 등록 파일</h3>' +
        '<p class="muted">' + esc(song.title) + ' — ' + Math.round(b.size / 1024) + ' KB · 파일 이름 <b>' + esc(b.name) + '</b>' +
        (b.tooBig ? '<br><b style="color:#ffb86b">⚠ 20MB가 넘습니다.</b> 파일은 그대로 만들어지지만 올리기·받기가 느릴 수 있어요.' : '') + '</p>' +
        '<div class="card2"><p><b>이 파일을 아르미에게 보내면 저장소에 올라가 모든 사용자가 플레이할 수 있습니다.</b></p>' +
        '<p class="muted">올라가면 곡 선택 화면에 <b>🌐 공개</b> 배지로 보이고, 음원은 받아서 스트리밍하며 채보는 한 번 받아 기기에 캐시합니다. 이 기기 파일은 그대로 남습니다.</p></div>' +
        '<div class="mrow"><button class="btn primary" id="pubAgain">파일 다시 받기</button></div>');
      var again = card.querySelector('#pubAgain');
      if (again) again.addEventListener('click', function () {
        downloadJson(b.name, b.json);
        toast('공개 등록 파일을 다시 받았습니다', 1600);
      });
    }).catch(function (e) {
      toast('공개 등록 파일을 만들지 못했어요: ' + (e && e.message ? e.message : e), 3000);
    });
  }
  function retractPublic(song) {
    var id = pubIdOf(song);
    var name = '공개취소_' + safeFileName(song.title) + '.json';
    downloadJson(name, JSON.stringify({ format: PUB_RETRACT, version: 1, id: id }));
    modalOpen(
      '<h3>🌐 공개 취소 파일</h3>' +
      '<p class="muted">' + esc(song.title) + ' · <b>' + esc(id) + '</b></p>' +
      '<div class="card2"><p><b>이 파일을 아르미에게 보내면</b> 저장소의 공개 목록에서 이 곡을 내립니다.</p>' +
      '<p class="muted">내리면 모두의 곡 선택 화면에서 사라집니다. 이 기기의 내 음악은 그대로 남습니다.</p></div>');
  }

  function bindAdminEvents() {
    $('btnAdminLogin').addEventListener('click', adminLogin);
    $('adPw').addEventListener('keydown', function (e) { if (e.key === 'Enter') adminLogin(); });
    $('btnAdminLogout').addEventListener('click', function () {
      try { localStorage.removeItem(LS_ADMIN); } catch (e) { }
      try { if (root.PortalAdmin && root.PortalAdmin.logout) root.PortalAdmin.logout(); } catch (e) { }
      App.admin = false;
      $('adminGate').classList.remove('hidden');
      $('adminBody').classList.add('hidden');
      $('btnAdminLogout').classList.add('hidden');
      toast('관리자 로그아웃');
    });
    document.querySelectorAll('#adminTabs .tab').forEach(function (t) {
      t.addEventListener('click', function () {
        document.querySelectorAll('#adminTabs .tab').forEach(function (x) { x.classList.remove('on'); });
        t.classList.add('on');
        var name = t.getAttribute('data-tab');
        ['charts', 'auto', 'mine', 'data'].forEach(function (n) {
          var p = $('panel' + n.charAt(0).toUpperCase() + n.slice(1));
          if (p) {
            p.classList.toggle('hidden', n !== name);
            var sc = p.parentElement;
            if (sc && sc.classList.contains('scroll')) sc.classList.toggle('hidden', n !== name);
          }
        });
        if (name === 'auto') renderPanelAuto();
        if (name === 'mine') renderPanelMine();
        if (name === 'data') renderPanelData();
      });
    });
    $('panelCharts').addEventListener('click', function (e) {
      var b = e.target.closest('button[data-act]');
      if (!b) return;
      var act = b.getAttribute('data-act'), sid = b.getAttribute('data-s');
      var song = App.songs.filter(function (s) { return s.id === sid; })[0];
      if (!song) return;
      if (act === 'test') { startPlay(song, { mode: 'vocal' }); }
      else if (act === 'edit') {
        if (!song.charts[CHART]) { toast('먼저 자동 생성으로 채보를 만드세요'); return; }
        root.RHYTHM_EDITOR.open(song, CHART, song.charts[CHART]);
      } else if (act === 'exp') {
        var c = song.charts[CHART];
        var blob = new Blob([JSON.stringify({ format: 'hanpan-rhythm-chart', version: 1, song: { id: song.id, title: song.title }, chart: c })], { type: 'application/json' });
        var a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = '한판리듬-' + song.title + '.json';
        a.click();
        setTimeout(function () { URL.revokeObjectURL(a.href); }, 3000);
      } else if (act === 'auto') {
        openAutoFor(song);
      }
    });
    $('panelMine').addEventListener('click', function (e) {
      var pb = e.target.closest('button[data-act="mine-pub"]');
      if (pb) {
        var ps = App.songs.filter(function (x) { return x.id === pb.getAttribute('data-s'); })[0];
        if (ps) registerPublic(ps);
        return;
      }
      var rb = e.target.closest('button[data-act="mine-retract"]');
      if (rb) {
        var rs = App.songs.filter(function (x) { return x.id === rb.getAttribute('data-s'); })[0];
        if (rs) retractPublic(rs);
        return;
      }
      var cb = e.target.closest('button[data-act="mine-cover"]');
      if (cb) {
        var cs = App.songs.filter(function (x) { return x.id === cb.getAttribute('data-s'); })[0];
        if (!cs) return;
        cb.disabled = true; cb.textContent = '…';
        findCoverOne(cs, {}).then(function (res) {
          renderPanelMine(); renderSongs();
          if (res && res.cover) toast('🖼️ ' + cs.title + ' — 표지를 찾았습니다', 2200);
          else toast('표지를 못 찾았어요 — 곡 선택 화면의 🖼️에서 검색어를 고쳐 보세요', 2800);
        });
        return;
      }
      var b = e.target.closest('button[data-act="mine-del"]');
      if (!b) return;
      var id = b.getAttribute('data-s');
      if (!confirm('이 음악과 채보를 지울까요?')) return;
      ST.delAudio(id).then(function () {
        return ST.delChart(id, CHART);
      }).then(function () {
        App.songs = App.songs.filter(function (s) { return s.id !== id; });
        if (App.sel.song >= App.songs.length) App.sel.song = 0;
        renderPanelMine(); renderSongs(); toast('삭제했습니다');
      });
    });
  }

  /* ── 자동 생성 화면 (v5 — 곡당 채보 1개) ─────────────────────────────── */
  function renderPanelAuto() {
    var opts = App.songs.map(function (s, i) {
      return '<option value="' + i + '">' + esc(s.title) + (s.builtin ? '' : ' (내 음악)') + '</option>';
    }).join('');
    $('panelAuto').innerHTML =
      '<div class="card2"><h3>✨ 곡 맞춤 채보 자동 생성</h3>' +
      '<p class="muted">브라우저 안에서 음악을 직접 분석합니다(외부 전송 없음). 저역 킥·스네어와 전체 플럭스로 BPM·박자 위상을 찾고, 가수 목소리(중앙 성분)의 음절 시작에 노트를 놓습니다. 곡 에너지가 가장 높은 클라이맥스 구간에서만 왼손·오른손 두 손 동시치기(2노트)를 붙입니다.</p>' +
      '<div class="field"><label>곡</label><select id="autoSong">' + opts + '</select></div>' +
      '<div class="field"><label>밀도</label><input type="range" id="autoDensity" min="0.6" max="1.6" step="0.05" value="1"><b class="val" id="autoDensityVal" style="width:44px;text-align:right">1.00</b></div>' +
      '<div class="mrow"><button class="btn primary" id="btnAutoRun">분석하고 생성</button></div>' +
      '<div class="progress" id="autoProgWrap" style="display:none"><i id="autoProg"></i></div>' +
      '<p class="muted" id="autoMsg"></p></div>' +
      '<div id="autoResult"></div>';
    var dsel = $('autoDensity');
    dsel.addEventListener('input', function () { $('autoDensityVal').textContent = (+dsel.value).toFixed(2); });
    $('btnAutoRun').addEventListener('click', function () {
      var song = App.songs[+$('autoSong').value];
      if (!song) return;
      runAutoGenerate(song, { density: +dsel.value });
    });
  }

  function openAutoFor(song) {
    setScreen('admin');
    App.admin = true;
    $('adminGate').classList.add('hidden');
    $('adminBody').classList.remove('hidden');
    renderPanelAuto();
    document.querySelectorAll('#adminTabs .tab').forEach(function (x) { x.classList.toggle('on', x.getAttribute('data-tab') === 'auto'); });
    ['charts', 'auto', 'mine', 'data'].forEach(function (n) {
      var p = $('panel' + n.charAt(0).toUpperCase() + n.slice(1));
      p.classList.toggle('hidden', n !== 'auto');
      if (p.parentElement.classList.contains('scroll')) p.parentElement.classList.toggle('hidden', n !== 'auto');
    });
    var idx = App.songs.indexOf(song);
    if (idx >= 0) $('autoSong').value = String(idx);
    runAutoGenerate(song, { density: 1 });
  }

  function runAutoGenerate(song, opt) {
    var progWrap = $('autoProgWrap'), prog = $('autoProg'), msg = $('autoMsg'), res = $('autoResult');
    if (!progWrap) return;
    progWrap.style.display = '';
    prog.style.width = '2%';
    msg.textContent = '음악을 읽는 중…';
    res.innerHTML = '';
    analyzeSong(song, function (p) {
      prog.style.width = Math.round(6 + p * 70) + '%';
      msg.textContent = '스펙트럼 분석 ' + Math.round(p * 100) + '%';
    }).then(function (A) {
      prog.style.width = '84%';
      msg.textContent = 'BPM ' + A.bpm + ' · 온셋 ' + A.onsets.length + '개 · 채보 배치 중…';
      var n = makeChart(A, (Date.now() % 99991) + 11, opt.density || 1);
      prog.style.width = '100%';
      msg.textContent = 'BPM ' + A.bpm + ' · 위상 ' + Math.round(A.phase * 1000) / 1000 + '초 · 노트 ' + n.notes.length + '개';
      App.tmpGen = { song: song, chart: n };
      res.innerHTML = '<div class="card2"><h3>생성 결과 · LV ' + n.level + '</h3>' +
        '<div class="chartrow"><span class="nm">LV ' + n.level + '</span><span class="ct"><b>' +
        n.notes.length + '</b>개 · 롱 ' + n.stats.long + ' · 플릭 ' + n.stats.flick + ' · 크리티컬 ' + n.stats.critical + '</span></div>' +
        '<div class="mrow"><button class="mini gold" id="btnGenSave">💾 저장</button>' +
        '<button class="mini blue" id="btnGenEdit">✏️ 에디터로 열기</button>' +
        '<button class="mini" id="btnGenTest">▶ 바로 해 보기</button></div></div>';
      $('btnGenSave').addEventListener('click', function () { saveTmpGen(true); });
      $('btnGenEdit').addEventListener('click', function () {
        saveTmpGen(false);
        root.RHYTHM_EDITOR.open(song, CHART, song.charts[CHART], { fromAdmin: true });
      });
      $('btnGenTest').addEventListener('click', function () {
        saveTmpGen(false);
        startPlay(song, { mode: 'vocal' });
      });
    }).catch(function (e) {
      console.error(e);
      msg.textContent = '분석 실패: ' + (e && e.message ? e.message : e);
    });
  }

  function saveTmpGen(showToast) {
    var g = App.tmpGen;
    if (!g) return Promise.resolve();
    var song = g.song, chart = g.chart;
    song.charts[CHART] = cloneChart(chart, song);
    return ST.saveChart(song.id, CHART, chart).then(function () {
      if (showToast) toast('채보를 저장했습니다 (LV ' + (chart.level || 1) + ')');
      renderPanelCharts(); renderSongs();
      App.tmpGen = null;
    });
  }

  /* ── 배경 사진 ────────────────────────────────────────────────────────── */
  function applyBg(dataUrl, save) {
    var el = $('bgPhoto');
    if (!el) return;
    if (!dataUrl) {
      el.style.backgroundImage = ''; el.classList.remove('on');
      if (App.renderer) App.renderer.setBg(null);
      App.bgImage = null;
      if (save) ST.delBg();
      return;
    }
    el.style.backgroundImage = 'url("' + dataUrl + '")';
    el.classList.add('on');
    var img = new Image();
    img.onload = function () { if (App.renderer) App.renderer.setBg(img); };
    img.src = dataUrl;
    App.bgImage = dataUrl;
  }

  function pickBg() {
    var inp = document.createElement('input');
    inp.type = 'file'; inp.accept = 'image/*';
    inp.onchange = function () {
      var f = inp.files && inp.files[0];
      if (!f) return;
      var reader = new FileReader();
      reader.onload = function () {
        var img = new Image();
        img.onload = function () {
          var maxW = 1280;
          var sc = Math.min(1, maxW / img.width);
          var cv = document.createElement('canvas');
          cv.width = Math.round(img.width * sc); cv.height = Math.round(img.height * sc);
          cv.getContext('2d').drawImage(img, 0, 0, cv.width, cv.height);
          var url = cv.toDataURL('image/jpeg', 0.78);
          applyBg(url, true);
          ST.saveBg({ id: 'bg', dataUrl: url, name: f.name });
          toast('배경 사진을 바꿨습니다');
        };
        img.src = reader.result;
      };
      reader.readAsDataURL(f);
    };
    inp.click();
  }

  /* ── 모달 ─────────────────────────────────────────────────────────────── */
  function modalOpen(html) {
    var m = $('modal'), c = $('modalCard');
    c.innerHTML = html + '<div class="mrow"><button class="btn" id="modalClose">닫기</button></div>';
    m.classList.remove('hidden');
    c.querySelector('#modalClose').addEventListener('click', modalClose);
    return c;
  }
  function modalClose() { $('modal').classList.add('hidden'); $('modalCard').innerHTML = ''; }

  function openSettings() {
    var s = App.settings;
    var card = modalOpen(
      '<h3>⚙ 설정</h3>' +
      '<div class="field"><label>노트 속도</label><input type="range" id="stSpeed" min="1" max="12" step="0.1" value="' + s.speed + '"><b id="stSpeedV" style="width:48px;text-align:right">' + s.speed.toFixed(1) + 'x</b></div>' +
      '<div class="field"><label>판정 싱크</label><input type="range" id="stOff" min="-250" max="250" step="5" value="' + s.offset + '"><b id="stOffV" style="width:48px;text-align:right">' + s.offset + 'ms</b></div>' +
      '<div class="field"><label>볼륨</label><input type="range" id="stVol" min="0" max="1" step="0.05" value="' + s.volume + '"><b id="stVolV" style="width:48px;text-align:right">' + Math.round(s.volume * 100) + '%</b></div>' +
      '<div class="field"><label>타격음</label><input type="range" id="stSe" min="0" max="1" step="0.05" value="' + s.se + '"><b id="stSeV" style="width:48px;text-align:right">' + (seVolume() > 0.001 ? Math.round(seVolume() * 100) + '%' : '끔') + '</b></div>' +
      '<div class="field"><label>건반 피아노음</label><button class="mini" id="stPiano">' + (s.pianoSfx !== false ? '🔊 켬' : '🔇 끔') + '</button></div>' +
      '<div class="field"><label>실패</label><button class="mini" id="stFail">' + (s.fail ? '라이프 0이면 실패' : '실패 없음(연습)') + '</button></div>' +
      '<div class="field"><label>배경 사진</label><button class="mini" id="stBg">🖼 사진 고르기</button><button class="mini" id="stBgClear">기본</button></div>' +
      '<p class="muted">판정 싱크는 소리와 노트가 어긋날 때 조절하세요. +는 노트가 늦게, −는 빠르게 판정됩니다.</p>');
    var sp = card.querySelector('#stSpeed'), of = card.querySelector('#stOff'), vo = card.querySelector('#stVol'), se = card.querySelector('#stSe');
    sp.addEventListener('input', function () {
      s.speed = +sp.value; card.querySelector('#stSpeedV').textContent = s.speed.toFixed(1) + 'x';
      saveSettings(); renderSongStat();
    });
    of.addEventListener('input', function () {
      s.offset = +of.value; card.querySelector('#stOffV').textContent = s.offset + 'ms';
      saveSettings(); renderSongStat();
    });
    vo.addEventListener('input', function () {
      s.volume = +vo.value; card.querySelector('#stVolV').textContent = Math.round(s.volume * 100) + '%';
      saveSettings();
      if (App.P && App.P.audio) App.P.audio.volume = s.volume;
    });
    se.addEventListener('input', function () {
      s.se = +se.value;
      card.querySelector('#stSeV').textContent = seVolume() > 0.001 ? Math.round(seVolume() * 100) + '%' : '끔';
      saveSettings(); refreshSeBtn();
    });
    se.addEventListener('change', function () { if (s.se > 0) sfx('good', 'tap'); });
    card.querySelector('#stPiano').addEventListener('click', function (e) {
      s.pianoSfx = s.pianoSfx === false;
      e.target.textContent = s.pianoSfx !== false ? '🔊 켬' : '🔇 끔';
      saveSettings();
    });
    card.querySelector('#stFail').addEventListener('click', function (e) {
      s.fail = !s.fail; e.target.textContent = s.fail ? '라이프 0이면 실패' : '실패 없음(연습)'; saveSettings();
    });
    card.querySelector('#stBg').addEventListener('click', pickBg);
    card.querySelector('#stBgClear').addEventListener('click', function () { applyBg(null, true); toast('기본 배경으로'); });
  }

  function openHelp() {
    modalOpen(
      '<h3>❓ 조작법</h3>' +
      '<p class="muted">노트가 판정선(화면 아래쪽 밝은 선)에 닿는 순간 칩니다. 판정선 아래 넓은 터치 패드를 눌러도 그 높이의 레인으로 정확히 들어갑니다.</p>' +
      '<div class="card2" style="margin-top:8px"><h3>📱 폰</h3><p class="muted">두 손가락 멀티터치. 노트가 있는 가로 위치를 누르면 됩니다. 엄지가 편한 판정선 언저리나 그 아래를 눌러도 됩니다. 롱 노트는 끝까지 잡으세요. <b>플릭 노트(➤/◀)는 화살표 방향으로 22px 이상 밀어야 PERFECT</b> — 반대 방향으로 밀면 MISS, 그냥 탭만 하면 GOOD 입니다.</p></div>' +
      '<div class="card2" style="margin-top:8px"><h3>⌨️ PC 키보드</h3><p class="muted">왼쪽부터 12레인 = <b>A S D F G H J K L ; \' \\</b><br>플릭 = <b>← / →</b> 키 · 일시정지 = Space 또는 Esc</p></div>' +
      '<div class="card2" style="margin-top:8px"><h3>🎯 판정</h3><p class="muted">PERFECT · GREAT · GOOD · BAD · MISS. 크리티컬(금색)은 판정이 더 엄격하고 점수가 높습니다. 라이프가 0이 되면 실패합니다(설정에서 끌 수 있어요).</p></div>' +
      '<div class="card2" style="margin-top:8px"><h3>🔊 타격음</h3><p class="muted">일시정지 화면의 [🔊 타격음] 버튼이나 설정의 타격음 슬라이더로 켜고 끄고 볼륨을 바꿉니다. <b>🎹 건반 모드</b>에서는 막대마다 곡 조성(키)에 맞춘 <b>피아노음(도·레·미)</b>이 울리고, 설정의 [건반 피아노음]으로 켜고 끌 수 있어요(MISS 는 낮은 미스음).</p></div>' +
      '<div class="card2" style="margin-top:8px"><h3>🎧 내 음악</h3><p class="muted">MP3·WAV 를 올리면 자동으로 분석해 4난이도 채보를 만들고 바로 플레이합니다. 파일은 기기 밖으로 나가지 않습니다.</p></div>'
    );
  }

  /* ── 화면 모드 (홈에서 고른다 — 기기 회전과 무관하게 고정) ─────────── */
  function modeButtons() {
    var m = 'land';
    try { if (root.RHYTHM_LAND && root.RHYTHM_LAND.mode) m = root.RHYTHM_LAND.mode(); } catch (e) { }
    var pair = [['modeLand', 'land'], ['modeThumb', 'thumb']];
    for (var i = 0; i < pair.length; i++) {
      var b = $(pair[i][0]);
      if (!b) continue;
      var on = m === pair[i][1];
      b.classList.toggle('on', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    }
  }
  function applyMode(m) {
    var now = m;
    if (root.RHYTHM_LAND && root.RHYTHM_LAND.setMode) now = root.RHYTHM_LAND.setMode(m);
    modeButtons();
    if (App.renderer) App.renderer.resize();
    if (root.RHYTHM_EDITOR && root.RHYTHM_EDITOR.resize) { try { root.RHYTHM_EDITOR.resize(); } catch (e) { } }
    fitHelp();
    toast(now === 'thumb' ? '👍 엄지 세로모드 — 세로 화면으로 고정' : '🖥️ 가로모드 — 가로 화면으로 고정', 1500);
    return now;
  }

  /* ── 화면 연결 ────────────────────────────────────────────────────────── */
  function bind() {
    bindStripNav();
    $('btnPlay').addEventListener('click', function () {
      audioContext();
      setScreen('songs'); renderSongs();
    });
    if ($('modeLand')) $('modeLand').addEventListener('click', function () { audioContext(); applyMode('land'); });
    if ($('modeThumb')) $('modeThumb').addEventListener('click', function () { audioContext(); applyMode('thumb'); });
    $('btnUpload').addEventListener('click', function () { audioContext(); pickAudio(); });
    if ($('btnSongsUpload')) $('btnSongsUpload').addEventListener('click', function () { audioContext(); pickAudio(); });
    if ($('btnSongsCover')) $('btnSongsCover').addEventListener('click', function () { audioContext(); openCovers(); });
    if ($('modalCard')) $('modalCard').addEventListener('click', onCoverClick);
    if ($('btnRotate')) $('btnRotate').addEventListener('click', function () {
      if (root.RHYTHM_LAND) {
        root.RHYTHM_LAND.flip();
        toast('화면 방향을 바꿨습니다', 900);
      }
    });
    if ($('btnPauseFlip')) $('btnPauseFlip').addEventListener('click', function () {
      if (root.RHYTHM_LAND) {
        root.RHYTHM_LAND.flip();
        setTimeout(function () { if (App.renderer) App.renderer.resize(); }, 60);
      }
    });
    $('btnSettings').addEventListener('click', openSettings);
    $('btnAdmin').addEventListener('click', openAdmin);
    $('btnHelp').addEventListener('click', openHelp);
    $('btnSongBack').addEventListener('click', function () { setScreen('home'); });
    $('btnSongsAdmin').addEventListener('click', openAdmin);
    $('speedRange').addEventListener('input', function () {
      App.settings.speed = +this.value; saveSettings();
      $('speedVal').textContent = App.settings.speed.toFixed(1) + 'x';
    });
    $('offsetRange').addEventListener('input', function () {
      App.settings.offset = +this.value; saveSettings();
      $('offsetVal').textContent = App.settings.offset + 'ms';
    });
    $('btnStart').addEventListener('click', function () { audioContext(); startPlay(); });
    /* 채보 모드 스위치 — 🎤 보컬 | 🎹 건반 | 🥁 큰북 */
    var cmBox = $('chartMode');
    if (cmBox) {
      cmBox.querySelectorAll('.cmbtn').forEach(function (b) {
        b.addEventListener('click', function () {
          audioContext();
          setChartMode(b.getAttribute('data-cmode'));
        });
      });
    }
    $('btnPause').addEventListener('click', function (e) { e.preventDefault(); pausePlay(); });
    $('btnResume').addEventListener('click', resumePlay);
    $('btnRestart').addEventListener('click', function () {
      var P = App.P;
      $('pause').classList.add('hidden');
      var song = P ? P.song : currentSong();
      var md = P ? P.mode : App.mode;
      stopPlay(true);
      startPlay(song, { mode: md });
    });
    $('btnQuit').addEventListener('click', function () {
      var P = App.P;
      var preview = P && P.preview;
      stopPlay(false);
      if (preview && root.RHYTHM_EDITOR) root.RHYTHM_EDITOR.reopen();
      else { setScreen('songs'); renderSongs(); }
    });
    $('btnPauseSettings').addEventListener('click', openSettings);
    if ($('btnSe')) $('btnSe').addEventListener('click', toggleSe);
    $('btnPortal').addEventListener('click', function () {
      try {
        if (window.self !== window.top) { window.top.location.href = '../index.html'; return; }
      } catch (e) { }
      if (location.protocol === 'file:') { toast('포털은 게임 포털 주소에서 열립니다'); return; }
      location.href = '../index.html';
    });
    $('btnRetry').addEventListener('click', function () {
      if (WATCH.on) { leaveWatch(); setScreen('songs'); renderSongs(); return; }
      var lr = App.lastResult;
      if (!lr) { setScreen('songs'); return; }
      startPlay(lr.song, { mode: lr.mode || App.mode });
    });
    $('btnToSongs').addEventListener('click', function () {
      if (WATCH.on) { leaveWatch(); return; }
      streamStop();
      setScreen('songs'); renderSongs();
    });
    $('btnAdminBack').addEventListener('click', function () { setScreen('home'); });

    var cv = $('playCv');
    cv.addEventListener('pointerdown', onDown, { passive: false });
    cv.addEventListener('pointermove', onMove, { passive: true });
    window.addEventListener('pointerup', onUp);
    window.addEventListener('pointercancel', onUp);
    window.addEventListener('keydown', onKeyDown);
    window.addEventListener('keyup', onKeyUp);
    document.addEventListener('visibilitychange', function () {
      if (document.hidden && App.P && App.P.started && !App.P.paused && !App.P.done) pausePlay();
    });
    window.addEventListener('resize', function () {
      if (App.renderer) App.renderer.resize();
    });
    /* 무조건 가로모드 — 회전·크기 변경 때마다 캔버스를 다시 잰다 */
    window.addEventListener('rhythm:landscape', function () {
      if (App.renderer) App.renderer.resize();
      if (root.RHYTHM_EDITOR && root.RHYTHM_EDITOR.resize) { try { root.RHYTHM_EDITOR.resize(); } catch (e) { } }
      fitHelp();
      modeButtons();
    });
    /* 기기 회전 — 브라우저가 새 크기를 늦게 확정하므로 몇 번 맞춘다 */
    function relayout() { if (App.renderer) App.renderer.resize(); }
    window.addEventListener('orientationchange', function () {
      relayout();
      [80, 220, 500, 900].forEach(function (ms) { setTimeout(relayout, ms); });
    });
    if (window.visualViewport) {
      window.visualViewport.addEventListener('resize', relayout);
      window.visualViewport.addEventListener('scroll', relayout);
    }
    window.addEventListener('fullscreenchange', function () { setTimeout(relayout, 80); });
    document.addEventListener('visibilitychange', function () {
      if (!document.hidden) setTimeout(relayout, 80);
    });
    bindAdminEvents();
  }

  /* ── SHA-256 (포털 관리자 모듈이 없을 때만) ─────────────────────────── */
  function sha256hex(msg) {
    function rr(v, n) { return (v >>> n) | (v << (32 - n)); }
    var K = [], H = [1779033703, 3144134277, 1013904242, 2773480762, 1359893119, 2600822924, 528734635, 1541459225];
    (function () {
      var n = 2;
      while (K.length < 64) {
        var prime = true;
        for (var f = 2; f * f <= n; f++) if (n % f === 0) { prime = false; break; }
        if (prime) K.push((Math.pow(n, 1 / 3) * 4294967296) | 0);
        n++;
      }
    })();
    var bytes = [];
    for (var i = 0; i < msg.length; i++) {
      var c = msg.charCodeAt(i);
      if (c < 128) bytes.push(c);
      else if (c < 2048) { bytes.push(192 | (c >> 6), 128 | (c & 63)); }
      else { bytes.push(224 | (c >> 12), 128 | ((c >> 6) & 63), 128 | (c & 63)); }
    }
    var bitLen = bytes.length * 8;
    bytes.push(0x80);
    while (bytes.length % 64 !== 56) bytes.push(0);
    var hi = Math.floor(bitLen / 4294967296), lo = bitLen >>> 0;
    bytes.push((hi >>> 24) & 255, (hi >>> 16) & 255, (hi >>> 8) & 255, hi & 255);
    bytes.push((lo >>> 24) & 255, (lo >>> 16) & 255, (lo >>> 8) & 255, lo & 255);
    var w = new Array(64);
    for (var off = 0; off < bytes.length; off += 64) {
      for (i = 0; i < 16; i++) {
        w[i] = (bytes[off + i * 4] << 24) | (bytes[off + i * 4 + 1] << 16) | (bytes[off + i * 4 + 2] << 8) | bytes[off + i * 4 + 3];
      }
      for (i = 16; i < 64; i++) {
        var s0 = rr(w[i - 15], 7) ^ rr(w[i - 15], 18) ^ (w[i - 15] >>> 3);
        var s1 = rr(w[i - 2], 17) ^ rr(w[i - 2], 19) ^ (w[i - 2] >>> 10);
        w[i] = (w[i - 16] + s0 + w[i - 7] + s1) | 0;
      }
      var a = H[0], b = H[1], c2 = H[2], d = H[3], e = H[4], f = H[5], g = H[6], h = H[7];
      for (i = 0; i < 64; i++) {
        var S1 = rr(e, 6) ^ rr(e, 11) ^ rr(e, 25);
        var ch = (e & f) ^ (~e & g);
        var t1 = (h + S1 + ch + K[i] + w[i]) | 0;
        var S0 = rr(a, 2) ^ rr(a, 13) ^ rr(a, 22);
        var mj = (a & b) ^ (a & c2) ^ (b & c2);
        var t2 = (S0 + mj) | 0;
        h = g; g = f; f = e; e = (d + t1) | 0;
        d = c2; c2 = b; b = a; a = (t1 + t2) | 0;
      }
      H[0] = (H[0] + a) | 0; H[1] = (H[1] + b) | 0; H[2] = (H[2] + c2) | 0; H[3] = (H[3] + d) | 0;
      H[4] = (H[4] + e) | 0; H[5] = (H[5] + f) | 0; H[6] = (H[6] + g) | 0; H[7] = (H[7] + h) | 0;
    }
    return H.map(function (x) { return ('00000000' + (x >>> 0).toString(16)).slice(-8); }).join('');
  }

  /* ═══════════════════════════════════════════════════════════════════════════
     👀 관전 모드 — 플레이어 송출(stream) · 관전자 수신(watch)
     ---------------------------------------------------------------------------
     · 플레이어: 곡을 시작하면 4자리 방 코드를 만들어 PortalPresence.setRoom(code) 로
       알리고, 공개 MQTT(rhythm/v1/{CODE})로
         ① 곡 메타(meta) ② 실시간 판정 프레임(f, 0.25초) ③ 결과(res) 를 보낸다.
       방 안의 관전자(w)는 아무것도 보내지 않고 읽기만 한다.
     · 관전자(?watch=CODE): 수록곡·공개곡이면 같은 음원·채보로 3D 레일을 그대로
       재생·동기화하고(자동재생이 막히면 🔊 소리 켜기 버튼), 기기 전용 곡이면
       송출된 노트 타임라인(nt)과 실시간 판정으로 레일을 중계한다.
       입력은 모두 막혀 있다(읽기 전용).
     ═══════════════════════════════════════════════════════════════════════════ */
  var STREAM = {
    on: false, code: '', sid: '', nick: '', bus: null, timer: 0, resTimer: 0, stopT: 0,
    seq: 0, frameN: 0, evQ: [], skillNew: null, noteArr: null, noteCursor: 0, result: null,
    lastPkt: null, kind: '', pingNote: false, metaEvery: 8
  };
  /* 📡 방 — 홈의 ‘📡 방 만들기’로 미리 열어 두거나, 곡을 시작할 때 함께 열리는 4자리 코드 방.
     premade=true(홈에서 만든 방)이면 곡이 끝나도 방을 유지하고 ‘대기 중’으로 돌아간다. */
  var ROOM = {
    on: false, premade: false, code: '', sid: '', nick: '', bus: null, watchers: {},
    lobbyTimer: 0, openedAt: 0, invited: {}
  };
  /* 리듬 로비 — 열린 방 소식을 공개 MQTT(rhythm/v1/lobby…)로 주고받는다.
     포털을 거치지 않고 직접 들어온 사람의 방도 홈 목록에 뜨게 한다. */
  var NS_SUF = '';
  try {
    var nsm0 = /[?&]pans=([A-Za-z0-9]{1,12})/.exec(location.search || '');
    if (nsm0) { NS_SUF = '-' + nsm0[1].toLowerCase(); try { sessionStorage.setItem('gz.ns', NS_SUF); } catch (e) { } }
    else { try { NS_SUF = sessionStorage.getItem('gz.ns') || ''; } catch (e) { NS_SUF = ''; } }
  } catch (e) { NS_SUF = ''; }
  var LOBBY_TOPIC = 'rhythm/v1/lobby' + NS_SUF;
  var LOBBY = { mode: '', bus: null, rooms: {}, renderT: 0 };
  var WATCH = {
    on: false, code: '', sid: '', nick: '', bus: null, connected: false,
    meta: null, pendingMeta: null, songId: '', songObj: null, kind: '', songReady: false,
    chartNotes: null, notes: null, ntParts: null, ntTotal: 0, ntNotes: null,
    audio: null, audioBlocked: false, tm: 0, lastAt: 0, paused: false, duration: 0, level: 1,
    bpm: 120, phase: 0, look: 3.0, raf: 0, hintT: 0, watchTimer: 0, syncT: 0,
    seen: 0, hostName: '', res: null, resultShown: false, watchSeen: {},
    lastLane: null, lastW: 1, lastLaneAt: 0, frameN: 0,
    /* ── 관전 시계(프레임 스킵 개선) ─────────────────────────────────────
       targetTm/targetAt = 마지막으로 받은 네트워크 시각과 받은 때(performance.now).
       localTm = 매 rAF 마다 60fps 로 부드럽게 전진하는 관전자 자신의 시계 —
       3D 레일은 언제나 이 시계로 그린다. 네트워크 지터는 소프트 보간으로 흡수하고
       |차이| >= 0.60s 이거나 최초 수신·일시정지 전환 때만 즉시 맞춘다. */
    localTm: 0, targetTm: 0, targetAt: 0, hasTarget: false, prevRafAt: 0, progPct: 0,
    audioRate: 1, audioSeeks: 0, rateAdj: 0, clockSyncs: 0, clockAdjust: 0, lastClockDiff: 0, lastAudioDiff: 0,
    evQ: [], visSrc: null, visBuf: [], visN: 0
  };
  var WMAP = { P: 'perfect', G: 'great', O: 'good', B: 'bad', M: 'miss' };
  var EVMAP = { perfect: 'P', great: 'G', good: 'O', bad: 'B', miss: 'M' };

  /* 활성 관전자 목록 — { id, nick, ts }. 7초 이상 응답(하트비트)이 없으면 자동 제거 */
  function roomWatcherList() {
    var now = Date.now(), out = [];
    for (var k in ROOM.watchers) {
      var w = ROOM.watchers[k];
      if (!w || now - (w.ts || 0) > 7000) { delete ROOM.watchers[k]; continue; }
      out.push({ id: w.id || k, nick: w.nick || '게스트', ts: w.ts || 0 });
    }
    out.sort(function (a, b) { return (a.ts || 0) - (b.ts || 0); });
    return out;
  }
  function roomWatchCount() { return roomWatcherList().length; }
  function streamWatchCount() { return roomWatchCount(); }
  /* 표시 글이 바뀔 때만 DOM 에 쓴다 — 같은 글을 1초마다 다시 쓰지 않는다 */
  function setWatchText(el, txt) {
    if (!el) return false;
    if (el.textContent === txt) return false;
    el.textContent = txt;
    return true;
  }
  function renderWatchPill() {
    var el = $('watchPill'); if (!el) return;
    if (!STREAM.on || !STREAM.code) { if (!el.classList.contains('hidden')) el.classList.add('hidden'); return; }
    if (el.classList.contains('hidden')) el.classList.remove('hidden');
    setWatchText(el, '📡 관전 코드 ' + STREAM.code + ' · 👀 ' + streamWatchCount() + '명');
  }
  function songKind(song) {
    return song && song.builtin ? 'builtin' : (song && song.pub ? 'public' : 'local');
  }
  function buildNoteArr(chart) {
    var out = [], notes = (chart && chart.notes) || [];
    for (var i = 0; i < notes.length; i++) {
      var n = notes[i];
      var c = n.type === 'long' ? 1 : (n.type === 'flick' ? 2 : (n.type === 'critical' ? 3 : 0));
      /* 2칸 고정 너비 — w 는 항상 2(관전 중계도 같은 폭으로 본다) */
      var a = [Math.round((n.t || 0) * 100) / 100, n.lane | 0, 2, c];
      /* 롱노트는 5번째 칸에 끝 시각, 6번째 칸에 끝 레인(endLane) — 2026-12-22 넓어진
         물결·X자 쌍 롱노트를 관전 화면도 같은 곡선으로 그린다 */
      if (n.type === 'long') {
        a.push(Math.round((n.to == null ? n.t : n.to) * 100) / 100);
        var eL = (n.endLane != null) ? n.endLane : (n.lane + Math.round(n.curve || 0));
        a.push(Math.max(0, Math.min(LANES - 2, Math.round(eL))));
        a.push(n.pair != null ? 1 : 0);           /* 7번째 칸 — X자 쌍 롱노트 표식(관전 화면 색 구분) */
        if (n.m != null && isFinite(+n.m)) a.push(Math.round(+n.m));   /* 8번째 칸 — 🎹 피아노음 MIDI */
      }
      /* 플릭은 5번째 칸에 방향(0 왼쪽·1 오른쪽) — 관전 화면의 화살표·방향 안내용 */
      else {
        if (n.type === 'flick') a.push(n.dir === 'left' ? 0 : 1);
        /* 6번째 칸(q) — 🎹 피아노음 MIDI (일반 탭도 자리를 맞춘다) */
        if (n.m != null && isFinite(+n.m)) { if (a.length < 5) a.push(null); a.push(Math.round(+n.m)); }
      }
      out.push(a);
    }
    return out;
  }
  function notesFromArr(arr) {
    var out = [];
    for (var i = 0; i < arr.length; i++) {
      var a = arr[i];
      if (!a || a.length < 4) continue;
      var type = ['tap', 'long', 'flick', 'critical'][a[3] | 0] || 'tap';
      /* 예전 관전 신호에 다른 폭(w)이 실려 와도 2칸 고정 위치(중심 유지)로 바꿔 그린다 */
      var rw = E.rawWidth ? E.rawWidth(a[2]) : 2;
      var lane0 = Math.max(0, Math.min(LANES - rw, a[1] | 0));
      var lane = E.fixedLane ? E.fixedLane(lane0, rw) : lane0;
      var n = { t: +a[0] || 0, lane: lane, w: 2, type: type };
      if (type === 'long') {
        n.to = a[4] != null ? +a[4] : n.t;
        if (a[5] != null && isFinite(+a[5])) {
          n.endLane = Math.max(0, Math.min(LANES - 2, Math.round(+a[5])));
          n.curve = n.endLane - n.lane;
        }
        if (a[6] === 1) n.xp = 1;
      }
      if (type === 'flick') n.dir = (a[4] === 0) ? 'left' : 'right';
      /* 🎹 피아노음 MIDI — 롱은 8번째(a[7]), 그 밖은 6번째(a[5]) */
      var relM = (type === 'long') ? a[7] : a[5];
      if (relM != null && isFinite(+relM)) n.m = Math.round(+relM);
      out.push(n);
    }
    return out;
  }
  function streamMetaPacket(P) {
    var song = P.song, ch = P.chart || {};
    var kind = songKind(song);
    return {
      t: 'meta', v: 1, id: song.id, kind: kind, title: song.title || '', artist: song.artist || '', from: song.from || '',
      bpm: ch.bpm || song.bpm || 0, phase: ch.phase || 0, level: ch.level || 1,
      duration: ch.duration || song.duration || 0, notes: (ch.notes || []).length,
      md: normMode(P.mode || App.mode),
      n: STREAM.nick, m: (root.RHYTHM_LAND ? root.RHYTHM_LAND.mode() : 'land'), at: Date.now()
    };
  }
  /* ── 📡 방 하나 — 만들기 · 공유 · 관전 초대 · 방 버스 ──────────────────────── */
  function roomShareUrl(code) {
    var base = location.href.split('#')[0].split('?')[0];
    return base + '?watch=' + code;
  }
  function roomInviteText() {
    return '《한판 리듬》 관전에 초대합니다 — 방 코드 ' + ROOM.code + '\n' + roomShareUrl(ROOM.code);
  }
  function fallbackCopyText(text) {
    try {
      var ta = document.createElement('textarea');
      ta.value = text; ta.setAttribute('readonly', '');
      ta.style.position = 'fixed'; ta.style.left = '-9999px'; ta.style.top = '0';
      document.body.appendChild(ta); ta.focus(); ta.select();
      var ok = document.execCommand('copy');
      document.body.removeChild(ta);
      return !!ok;
    } catch (e) { return false; }
  }
  function copyRawText(text, cb) {
    var done = function (ok) { try { cb(ok); } catch (e) { } };
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () { done(true); }, function () { done(fallbackCopyText(text)); });
        return;
      }
    } catch (e) { }
    done(fallbackCopyText(text));
  }
  function copyRoomLink() {
    if (!ROOM.on || !ROOM.code) return;
    copyRawText(roomInviteText(), function (ok) {
      toast(ok ? '🔗 관전 링크를 복사했어요' : '링크를 길게 눌러 복사해 주세요', ok ? 2000 : 3000);
    });
  }
  function shareRoom() {
    if (!ROOM.on || !ROOM.code) return;
    var url = roomShareUrl(ROOM.code), text = roomInviteText();
    if (navigator.share) {
      try {
        var pr = navigator.share({ title: '한판 리듬 관전 초대', text: text, url: url });
        if (pr && pr.catch) pr.catch(function () { });
        return;
      } catch (e) { }
    }
    copyRawText(text, function (ok) {
      toast(ok ? '💬 초대 문구를 복사했어요 — 카톡·문자에 붙여넣어 보내세요' : '공유를 준비하지 못했어요', ok ? 3000 : 2200);
    });
  }
  function roomSendWait() {
    if (!ROOM.on || !ROOM.bus || STREAM.on) return;
    try { ROOM.bus.send({ t: 'wait', code: ROOM.code, n: ROOM.nick || playerNick() }); } catch (e) { }
  }
  function roomBusOnPresence(p) {
    if (!p || p.kind !== 'w') return;
    ROOM.watchers[p.sid] = { id: p.sid, nick: cleanNick(p.nick || p.name) || '게스트', ts: Date.now() };
    if (STREAM.on) {
      renderWatchPill();
      if (STREAM.frameN % 4 === 0) { renderHomeRoom(); renderOpenRooms(); }
    } else {
      roomSendWait();
      renderHomeRoom();
      renderOpenRooms();
    }
  }
  function roomBusOnData(d) {
    if (!d || d.t !== 'ping') return;
    if (STREAM.on && App.P) {
      STREAM.pingNote = true;
      if (ROOM.bus) { ROOM.bus.send(streamMetaPacket(App.P)); STREAM.noteCursor = 0; }
    } else {
      roomSendWait();
    }
  }
  function roomEnsureBus() {
    if (ROOM.bus) return ROOM.bus;
    ROOM.sid = ROOM.sid || root.RHNET.uid();
    ROOM.nick = ROOM.nick || playerNick();
    var bus = root.RHNET.Bus({
      code: ROOM.code, role: 'host', sid: ROOM.sid, name: ROOM.nick,
      forceBc: /[?&]test=bc/.test(location.search || ''),
      onPresence: function (p) { roomBusOnPresence(p); },
      onData: function (d, sid) { roomBusOnData(d); },
      onUp: function () {
        if (STREAM.on && App.P) { try { ROOM.bus.send(streamMetaPacket(App.P)); } catch (e) { } renderWatchPill(); }
        else roomSendWait();
        lobbyPublish();
      },
      onDown: function () { }
    });
    ROOM.bus = bus;
    bus.open();
    return bus;
  }
  /* silent=true — 곡 고르기 화면에 들어설 때 자동으로 여는 방(토스트·안내 없이 조용히) */
  function roomCreate(silent) {
    if (ROOM.on && ROOM.code) return ROOM.code;
    if (!root.RHNET) { toast('방 만들기를 준비하지 못했습니다', 1800); return ''; }
    var used = {}, cur = openRoomList();
    for (var i = 0; i < cur.length; i++) used[cur[i].code] = 1;
    var code = '';
    for (var k = 0; k < 16; k++) { code = root.RHNET.newCode(); if (!used[code]) break; }
    ROOM.on = true; ROOM.premade = true; ROOM.code = code; ROOM.sid = root.RHNET.uid();
    ROOM.nick = playerNick(); ROOM.watchers = {}; ROOM.invited = {}; ROOM.openedAt = Date.now();
    roomEnsureBus();
    try {
      if (root.PortalPresence) {
        root.PortalPresence.setRoom(code);
        root.PortalPresence.setStatus('online');        /* 대기 중인 방 — 방 코드는 하트비트에 실려 나간다 */
      }
    } catch (e) { }
    roomLobbyStart();
    lobbyPublish();
    renderHomeRoom(); renderOpenRooms();
    if (!silent) toast('📡 방을 열었어요 — 방 코드 ' + code, 2000);
    return code;
  }
  function roomClose(silent) {
    if (!ROOM.on) return;
    ROOM.on = false; ROOM.premade = false;
    ROOM.code = ''; ROOM.watchers = {}; ROOM.invited = {};
    roomLobbyStop();
    if (STREAM.on) streamStop();
    if (ROOM.bus) { try { ROOM.bus.close(); } catch (e) { } ROOM.bus = null; }
    ROOM.sid = ''; ROOM.nick = '';
    try {
      if (root.PortalPresence) { root.PortalPresence.setRoom(''); root.PortalPresence.setStatus('online'); }
    } catch (e) { }
    renderHomeRoom(); renderOpenRooms();
    if (!silent) toast('방을 닫았어요', 1600);
  }
  function onlinePeers() {
    var out = [], me = null;
    try { if (root.PortalPresence && root.PortalPresence.me) me = root.PortalPresence.me(); } catch (e) { me = null; }
    try {
      if (root.PortalPresence && root.PortalPresence.peers) {
        var list = root.PortalPresence.peers() || [];
        for (var i = 0; i < list.length; i++) {
          var p = list[i];
          if (!p || !p.uid) continue;
          if (me && p.uid === me.uid) continue;
          out.push(p);
        }
      }
    } catch (e) { }
    return out;
  }
  /* 곡 선택 화면 상단 — 📡 방 XXXX · 👀 N명 배지 + 누르면 펼쳐지는 방 관리 팝오버 */
  function renderHomeRoom() { renderSongsRoom(); }
  function renderSongsRoom() {
    var badge = $('roomBadgeS'), pop = $('roomPop');
    if (!badge) return;
    if (ROOM.on && ROOM.code) {
      badge.classList.remove('hidden');
      if ($('roomBadgeCode')) $('roomBadgeCode').textContent = ROOM.code;
      if ($('roomBadgeWatch')) $('roomBadgeWatch').textContent = '👀 ' + roomWatchCount() + '명';
      if (pop && !pop.classList.contains('hidden')) fillRoomPop();
    } else {
      badge.classList.add('hidden');
      if (pop) pop.classList.add('hidden');
    }
  }
  function fillRoomPop() {
    if (!ROOM.on || !ROOM.code) return;
    var list = roomWatcherList();
    if ($('roomBadgeCode')) $('roomBadgeCode').textContent = ROOM.code;
    if ($('roomBadgeWatch')) $('roomBadgeWatch').textContent = '👀 ' + list.length + '명';
    if ($('roomPopCode')) $('roomPopCode').textContent = ROOM.code;
    if ($('roomWatch')) $('roomWatch').textContent = '👀 ' + list.length + '명';
    var sms = $('btnRoomSms');
    if (sms) sms.setAttribute('href', 'sms:?body=' + encodeURIComponent(roomInviteText()));
    var box = $('roomWatchers');
    if (box) {
      box.innerHTML = list.length
        ? list.map(function (w) { return '<span class="rw-chip" data-watch-id="' + esc(w.id) + '">👀 ' + esc(w.nick) + '</span>'; }).join('')
        : '<span class="rw-empty">아직 관전자가 없어요</span>';
    }
    if ($('btnRoomInvite')) {
      var peers = onlinePeers();
      $('btnRoomInvite').textContent = '👥 관전 초대' + (peers.length ? ' (' + peers.length + ')' : '');
    }
  }
  function toggleRoomPop(force) {
    var pop = $('roomPop'); if (!pop) return;
    var show = (force === true) ? true : (force === false ? false : pop.classList.contains('hidden'));
    if (!show) { pop.classList.add('hidden'); return; }
    if (!ROOM.on || !ROOM.code) return;
    fillRoomPop();
    pop.classList.remove('hidden');
    if ($('watchPop')) $('watchPop').classList.add('hidden');
  }
  function openInviteModal() {
    if (!ROOM.on || !ROOM.code) return;
    if (!root.PortalPresence || !root.PortalPresence.inviteWatch) {
      toast('관전 초대를 준비하지 못했습니다', 1800); return;
    }
    renderInviteModal();
  }
  function renderInviteModal() {
    if (!ROOM.on || !ROOM.code) return;
    var peers = onlinePeers();
    var rows = peers.length ? peers.map(function (p) {
      var tag = p.st === 'playing' ? (p.loc === 'rhythm' ? '🎵 리듬 플레이 중' : '🎮 플레이 중') : '🟢 접속 중';
      var sent = ROOM.invited && ROOM.invited[p.uid] && (Date.now() - ROOM.invited[p.uid] < 15000);
      return '<div class="inv-row"><span class="inv-who"><b>' + esc(p.nick) + '</b><i>' + tag + '</i></span>'
        + '<button type="button" class="inv-btn' + (sent ? ' sent' : '') + '" data-inv-uid="' + esc(p.uid) + '"' + (sent ? ' disabled' : '') + '>'
        + (sent ? '✓ 보냄' : '👀 관전 초대') + '</button></div>';
    }).join('') : '<p class="muted">지금 접속 중인 다른 사람이 없어요.<br>🔗 링크 복사 · 📱 문자 · 💬 공유로 초대해 보세요.</p>';
    var card = modalOpen(
      '<h3>👥 관전 초대 — 접속 중인 사람</h3>' +
      '<p class="muted">《한판 리듬》 방 코드 <b>' + esc(ROOM.code) + '</b> 관전에 초대합니다.<br>받은 분 화면에 “관전 초대” 팝업이 뜨고 [👀 관전 참여]를 누르면 바로 관전 화면으로 들어갑니다.</p>' +
      '<div class="inv-list" id="invList">' + rows + '</div>'
    );
    card.querySelectorAll('[data-inv-uid]').forEach(function (b) {
      b.addEventListener('click', function () {
        var uid = b.getAttribute('data-inv-uid');
        var ok = false;
        try { ok = root.PortalPresence.inviteWatch(uid, 'rhythm', ROOM.code, { title: '' }); } catch (e) { ok = false; }
        if (ok) {
          ROOM.invited = ROOM.invited || {};
          ROOM.invited[uid] = Date.now();
          b.classList.add('sent'); b.disabled = true; b.textContent = '✓ 보냄';
          toast('👀 관전 초대를 보냈어요', 1600);
        } else {
          toast('초대를 보내지 못했습니다', 1800);
        }
      });
    });
  }
  /* ── 리듬 로비 — 열린 방 목록 ────────────────────────────────────────────── */
  function lobbyOnMsg(text) {
    var m = null;
    try { m = typeof text === 'string' ? JSON.parse(text) : text; } catch (e) { return; }
    if (!m || m.t !== 'room' || !m.code) return;
    var c = String(m.code).toUpperCase();
    if (!/^[A-Z0-9]{4}$/.test(c)) return;
    var at = +m.at || Date.now();
    if (Date.now() - at > 12000) return;                                  /* 오래된 소식 */
    if (ROOM.on && (c === ROOM.code || (m.sid && m.sid === ROOM.sid))) return;   /* 내 방은 뺀다 */
    LOBBY.rooms[c] = {
      code: c, nick: cleanNick(m.nick) || '이름없음',
      st: m.st === 'playing' ? 'playing' : 'waiting',
      title: String(m.title || '').slice(0, 40), w: Math.max(0, (m.w | 0)),
      wl: Array.isArray(m.wl) ? m.wl.map(function (x) { return cleanNick(x); }).filter(Boolean).slice(0, 8) : [],
      kind: String(m.kind || ''), sid: String(m.sid || ''), at: at, seen: Date.now()
    };
    scheduleRoomsRender();
  }
  function lobbyBoot() {
    try {
      if (root.PortalPresence && root.PortalPresence.bus && root.PortalPresence.bus.watch) {
        root.PortalPresence.bus.watch(LOBBY_TOPIC, lobbyOnMsg);
        LOBBY.mode = 'portal';
        return;
      }
    } catch (e) { }
    try {
      if (root.RHNET) {
        var b = root.RHNET.Bus({
          code: 'lobby' + NS_SUF, topic: LOBBY_TOPIC, role: 'guest',
          sid: root.RHNET.uid(), name: playerNick(),
          onData: function (d) { if (d) lobbyOnMsg(d); }
        });
        LOBBY.bus = b; b.open(); LOBBY.mode = 'net';
      }
    } catch (e) { }
  }
  function lobbyPublish() {
    if (!ROOM.on || !ROOM.code) return;
    var pkt = {
      t: 'room', v: 1, code: ROOM.code, nick: ROOM.nick || playerNick(),
      st: STREAM.on ? 'playing' : 'waiting',
      title: (STREAM.on && App.P && App.P.song) ? (App.P.song.title || '') : '',
      w: roomWatchCount(), kind: STREAM.on ? STREAM.kind : '',
      md: STREAM.on ? normMode(STREAM.mode || App.mode) : '',
      wl: roomWatcherList().map(function (w) { return w.nick; }).slice(0, 8),
      sid: ROOM.sid, at: Date.now()
    };
    try {
      if (root.PortalPresence && root.PortalPresence.bus && root.PortalPresence.bus.publish) {
        root.PortalPresence.bus.publish(LOBBY_TOPIC, pkt);
        return;
      }
    } catch (e) { }
    if (LOBBY.bus) { try { LOBBY.bus.send(pkt); } catch (e) { } }
  }
  function roomLobbyStart() {
    if (ROOM.lobbyTimer) return;
    ROOM.lobbyTimer = setInterval(function () { if (ROOM.on) lobbyPublish(); }, 2000);
  }
  function roomLobbyStop() {
    if (ROOM.lobbyTimer) { clearInterval(ROOM.lobbyTimer); ROOM.lobbyTimer = 0; }
  }
  function scheduleRoomsRender() {
    if (LOBBY.renderT) return;
    LOBBY.renderT = setTimeout(function () {
      LOBBY.renderT = 0;
      if (App.screen === 'home' || App.screen === 'songs') renderOpenRooms();
    }, 160);
  }
  function renderOpenRooms() { renderWatchNow(); }

  function streamStart(P) {
    try { streamStop(); } catch (e) { }
    if (!root.RHNET) return;
    if (!P || !P.song || P.preview || P.fromEditor || P.autoplayRun) return;
    var kind = songKind(P.song);
    if (!(ROOM.on && ROOM.code)) {
      /* 곡과 함께 여는 임시 방 — 새 4자리 코드. 곡이 끝나면 방도 닫힌다 */
      ROOM.on = true; ROOM.premade = false; ROOM.code = root.RHNET.newCode();
      ROOM.sid = root.RHNET.uid(); ROOM.nick = playerNick(); ROOM.watchers = {}; ROOM.invited = {}; ROOM.openedAt = Date.now();
    }
    /* 미리 만들어 둔 방(📡 방 만들기)이 있으면 그 코드·그 연결을 그대로 쓴다 */
    STREAM.on = true; STREAM.kind = kind;
    STREAM.mode = normMode(P.mode || App.mode);
    STREAM.sid = ROOM.sid;
    STREAM.code = ROOM.code;
    STREAM.nick = playerNick();
    STREAM.seq = 0; STREAM.frameN = 0; STREAM.evQ = []; STREAM.skillNew = null;
    /* 내장곡 보컬은 관전자도 자기 charts.js 로 그리므로 노트를 보내지 않는다.
       건반·큰북 모드는 관전자 기기에 그 채보가 없다면 중계 노트로 그릴 수 있게 보낸다. */
    STREAM.noteArr = (kind === 'builtin' && STREAM.mode === 'vocal') ? null : buildNoteArr(P.chart);
    STREAM.noteCursor = 0; STREAM.result = null; STREAM.lastPkt = null; STREAM.pingNote = false;
    var bus = roomEnsureBus();
    STREAM.bus = bus;
    try {
      if (root.PortalPresence) {
        root.PortalPresence.setRoom(STREAM.code);
        root.PortalPresence.setStatus('playing');
      }
    } catch (e) { }
    document.body.classList.add('streaming');
    renderWatchPill();
    clearInterval(STREAM.timer);
    STREAM.timer = setInterval(function () { streamFrame(P); }, 250);
    P.streamCode = STREAM.code;
    roomLobbyStart();
    lobbyPublish();
    renderHomeRoom(); renderOpenRooms();
    try { bus.send(streamMetaPacket(P)); } catch (e) { }
  }
  function streamFrame(P) {
    if (!STREAM.on || !STREAM.bus) return;
    if (App.P !== P) { streamStop(); return; }
    STREAM.frameN++;
    var dueMeta = (STREAM.frameN % STREAM.metaEvery === 1);
    if (dueMeta) { STREAM.bus.send(streamMetaPacket(P)); STREAM.noteCursor = 0; }
    if (STREAM.noteArr && STREAM.noteArr.length && STREAM.noteCursor < STREAM.noteArr.length) {
      STREAM.seq++;
      STREAM.bus.send({ t: 'nt', i: STREAM.noteCursor, n: STREAM.noteArr.length, chunk: STREAM.noteArr.slice(STREAM.noteCursor, STREAM.noteCursor + 120) });
      STREAM.noteCursor += 120;
    }
    if (!P.started || P.done) return;
    var r = P.run || {};
    var c = r.counts || {};
    var evs = STREAM.evQ; STREAM.evQ = [];
    var pkt = {
      t: 'f', tm: Math.round((P.time || 0) * 100) / 100, sc: P.score || 0,
      cb: r.combo || 0, mc: r.maxCombo || 0, lf: Math.round(r.life || 0),
      pc: c.perfect || 0, gc: c.great || 0, dc: c.good || 0, bc: c.bad || 0, msc: c.miss || 0,
      pz: P.paused ? 1 : 0, ev: evs, wc: streamWatchCount()
    };
    if (STREAM.skillNew) { pkt.sk = STREAM.skillNew; STREAM.skillNew = null; }
    if ((r.combo || 0) >= 100) pkt.fv = 1;
    STREAM.lastPkt = pkt;
    STREAM.bus.send(pkt);
    if (STREAM.frameN % 4 === 0) renderWatchPill();
  }
  /* 판정 이벤트 — 5번째 칸은 플릭 결과(0 없음 · 1 정방향 · 2 탭만 → GOOD · 3 반대 방향 → MISS) */
  var FKMAP = { ok: 1, tap: 2, wrong: 3 };
  function streamPushEv(lane, w, judge, tail, flick) {
    if (!STREAM.on) return;
    STREAM.evQ.push([lane | 0, w | 0, EVMAP[judge] || 'O', tail ? 1 : 0, FKMAP[flick || ''] || 0]);
    if (STREAM.evQ.length > 40) STREAM.evQ.splice(0, STREAM.evQ.length - 40);
  }
  function streamResult(P, res) {
    if (!STREAM.on || !STREAM.bus) return;
    var c = res.counts || {};
    var pkt = {
      t: 'res', id: P.song.id, title: P.song.title || '', sc: res.score || 0,
      acc: Math.round((res.accuracy || 0) * 10000) / 10000, rank: res.rank || 'D',
      mc: res.maxCombo || 0, tot: res.total || 0,
      pc: c.perfect || 0, gc: c.great || 0, dc: c.good || 0, bc: c.bad || 0, msc: c.miss || 0,
      fc: res.fullCombo ? 1 : 0, ap: res.allPerfect ? 1 : 0, fl: res.failed ? 1 : 0,
      lv: P.chart ? (P.chart.level || 1) : 1, md: normMode(P.mode || App.mode), n: STREAM.nick
    };
    STREAM.result = pkt;
    STREAM.bus.send(pkt);
    renderWatchPill();
    clearInterval(STREAM.resTimer);
    STREAM.resTimer = setInterval(function () { if (STREAM.on && STREAM.bus && STREAM.result) STREAM.bus.send(STREAM.result); }, 1500);
    clearTimeout(STREAM.stopT);
    STREAM.stopT = setTimeout(function () { if (STREAM.on) streamStop(); }, 30000);
  }
  function streamStop() {
    clearInterval(STREAM.timer); STREAM.timer = 0;
    clearInterval(STREAM.resTimer); STREAM.resTimer = 0;
    clearTimeout(STREAM.stopT); STREAM.stopT = 0;
    var was = STREAM.on;
    STREAM.on = false; STREAM.code = ''; STREAM.sid = ''; STREAM.bus = null;
    STREAM.evQ = []; STREAM.noteArr = null; STREAM.noteCursor = 0;
    STREAM.result = null; STREAM.skillNew = null; STREAM.lastPkt = null;
    document.body.classList.remove('streaming');
    var pill = $('watchPill'); if (pill) pill.classList.add('hidden');
    /* 미리 만들어 둔 방이면 곡이 끝나도 방은 그대로 — ‘대기 중’으로 돌아간다 */
    if (ROOM.on && ROOM.premade) {
      try {
        if (root.PortalPresence) { root.PortalPresence.setRoom(ROOM.code); root.PortalPresence.setStatus('online'); }
      } catch (e) { }
      lobbyPublish();
      roomSendWait();
      renderHomeRoom(); renderOpenRooms();
      return;
    }
    if (ROOM.on) {
      /* 곡과 함께 열린 임시 방이면 곡이 끝날 때 방을 닫는다(예전 송출 동작 그대로) */
      ROOM.on = false; ROOM.premade = false; ROOM.code = ''; ROOM.watchers = {}; ROOM.invited = {};
      roomLobbyStop();
      if (ROOM.bus) { try { ROOM.bus.close(); } catch (e) { } ROOM.bus = null; }
      ROOM.sid = ''; ROOM.nick = '';
      if (was) {
        try {
          if (root.PortalPresence) { root.PortalPresence.setRoom(''); root.PortalPresence.setStatus('online'); }
        } catch (e) { }
      }
      renderHomeRoom(); renderOpenRooms();
    }
  }

  /* ══════════════ 관전자 ══════════════ */
  function watchCodeFromUrl() {
    var m = /[?&](?:watch|spectate)=([A-Za-z0-9]{4})/.exec(location.search || '');
    return m ? m[1].toUpperCase() : '';
  }
  function enterWatch(code) {
    code = String(code || '').toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 4);
    if (code.length !== 4) { toast('관전할 방 코드 4자를 넣어 주세요', 1800); return false; }
    if (!root.RHNET) { toast('관전 연결을 준비하지 못했습니다', 1800); return false; }
    if (WATCH.on) leaveWatch(true);
    stopPlay(true);
    stopResultFx();
    WATCH.on = true; WATCH.code = code; WATCH.sid = root.RHNET.uid(); WATCH.nick = playerNick();
    WATCH.connected = false; WATCH.meta = null; WATCH.pendingMeta = null; WATCH.songReady = false;
    WATCH.songId = ''; WATCH.songObj = null; WATCH.kind = ''; WATCH.chartNotes = null; WATCH.notes = null;
    WATCH.mode = 'vocal';
    WATCH.ntParts = null; WATCH.ntTotal = 0; WATCH.ntNotes = null;
    WATCH.audio = null; WATCH.audioBlocked = false; WATCH.tm = 0; WATCH.lastAt = 0; WATCH.paused = false;
    WATCH.duration = 0; WATCH.level = 1; WATCH.bpm = 120; WATCH.phase = 0; WATCH.look = speedToLookAhead(App.settings.speed);
    WATCH.seen = 0; WATCH.hostName = ''; WATCH.res = null; WATCH.resultShown = false; WATCH.watchSeen = {};
    WATCH.lastLane = null; WATCH.lastW = 1; WATCH.lastLaneAt = 0; WATCH.frameN = 0; WATCH.evN = 0; WATCH.skCount = 0; WATCH.playPending = false;
    WATCH.localTm = 0; WATCH.targetTm = 0; WATCH.targetAt = 0; WATCH.hasTarget = false; WATCH.prevRafAt = 0; WATCH.progPct = 0;
    WATCH.audioRate = 1; WATCH.audioSeeks = 0; WATCH.rateAdj = 0; WATCH.clockSyncs = 0; WATCH.clockAdjust = 0;
    WATCH.lastClockDiff = 0; WATCH.lastAudioDiff = 0; WATCH.evQ = []; WATCH.visSrc = null; WATCH.visBuf = []; WATCH.visN = 0;
    document.body.classList.add('watch');
    setScreen('play');
    if (App.renderer) {
      App.renderer.clearFx(); if (App.renderer.clearSkill) App.renderer.clearSkill();
      App.renderer.setChart({ theme: THEMES[0], icon: '👀', title: '관전 연결 중…', cover: '' });
      App.renderer.resize();
    }
    $('hudTitle').textContent = '관전 연결 중…';
    $('hudDiff').textContent = '👀 관전 · 방 ' + code;
    $('hudScore').textContent = '0';
    $('hudLife').style.width = '100%';
    $('hudLifeWrap').classList.remove('low');
    $('hudLifeTxt').textContent = 'LIFE 100';
    $('hudCombo').classList.remove('on');
    $('hudJudge').classList.remove('on');
    $('hudProg').style.width = '0%';
    $('countdown').classList.add('hidden');
    $('btnPause').classList.add('hidden');
    $('playHint').classList.add('gone');
    $('watchBar').classList.remove('hidden');
    $('watchText').textContent = '👀 관전 연결 중… (방 ' + code + ')';
    $('watchSound').classList.add('hidden');
    $('watchRelay').classList.add('hidden');
    var bus = root.RHNET.Bus({
      code: code, role: 'watch', sid: WATCH.sid, name: WATCH.nick,
      forceBc: /[?&]test=bc/.test(location.search || ''),
      onData: onWatchData,
      onPresence: function (p) {
        if (!p) return;
        if (p.kind === 'w') WATCH.watchSeen[p.sid] = Date.now();
        else if (p.kind === 'h' && p.name) { WATCH.hostName = p.name; renderWatchBar(); }
      },
      onUp: function () {
        WATCH.connected = true;
        if (WATCH.bus) WATCH.bus.send({ t: 'ping', n: WATCH.nick });
      },
      onDown: function () { WATCH.connected = false; }
    });
    WATCH.bus = bus;
    bus.open();
    WATCH.raf = requestAnimationFrame(watchLoop);
    clearTimeout(WATCH.hintT);
    WATCH.hintT = setTimeout(function () {
      if (WATCH.on && !WATCH.meta) $('watchText').textContent = '👀 방을 찾지 못했습니다 — 코드 ' + code + ' 확인';
    }, 12000);
    clearInterval(WATCH.watchTimer);
    WATCH.watchTimer = setInterval(renderWatchBar, 1500);
    clearInterval(WATCH.syncT);
    WATCH.syncT = setInterval(watchAudioDrift, 900);
    try { history.replaceState(null, '', location.pathname + '?watch=' + code); } catch (e) { }
    return true;
  }
  function leaveWatch(silent) {
    if (!WATCH.on) return;
    WATCH.on = false;
    if (WATCH.raf) cancelAnimationFrame(WATCH.raf);
    WATCH.raf = 0;
    clearTimeout(WATCH.hintT); clearInterval(WATCH.watchTimer); clearInterval(WATCH.syncT);
    if (WATCH.bus) { try { WATCH.bus.close(); } catch (e) { } WATCH.bus = null; }
    if (WATCH.audio) { try { WATCH.audio.pause(); } catch (e) { } WATCH.audio = null; }
    document.body.classList.remove('watch');
    $('watchBar').classList.add('hidden');
    $('watchSound').classList.add('hidden');
    $('watchRelay').classList.add('hidden');
    $('btnPause').classList.remove('hidden');
    if (App.renderer) { App.renderer.clearFx(); if (App.renderer.clearSkill) App.renderer.clearSkill(); }
    skillEdge(false);
    WATCH.meta = null; WATCH.pendingMeta = null; WATCH.notes = null; WATCH.chartNotes = null;
    WATCH.ntNotes = null; WATCH.ntParts = null; WATCH.hostName = ''; WATCH.res = null; WATCH.resultShown = false;
    WATCH.evQ = []; WATCH.visSrc = null; WATCH.visBuf = []; WATCH.visN = 0; WATCH.hasTarget = false; WATCH.prevRafAt = 0;
    try { history.replaceState(null, '', location.pathname); } catch (e) { }
    if (!silent) { setScreen('home'); renderWatchNow(); }
  }
  function watchWatcherCount() {
    var now = Date.now(), n = 1;
    for (var k in WATCH.watchSeen) {
      if (now - WATCH.watchSeen[k] > 7000) { delete WATCH.watchSeen[k]; continue; }
      if (k !== WATCH.sid) n++;
    }
    return Math.max(n, WATCH.seen || 0);
  }
  function renderWatchBar() {
    if (!WATCH.on) return;
    var el = $('watchText'); if (!el) return;
    if (WATCH.meta) {
      setWatchText(el, '👀 ' + (WATCH.hostName || '플레이어') + ' 님 플레이 관전 중 (관전자 ' + watchWatcherCount() + '명)');
    } else if (WATCH.hintT && !WATCH.connected) {
      setWatchText(el, '👀 관전 연결 중… (방 ' + WATCH.code + ')');
    }
  }
  function onWatchData(d) {
    if (!d || typeof d !== 'object' || !WATCH.on) return;
    if (d.t === 'meta') { onWatchMeta(d); return; }
    if (d.t === 'nt') { onWatchNt(d); return; }
    if (d.t === 'f') { if (!WATCH.resultShown) onWatchFrame(d); return; }
    if (d.t === 'res') { if (!WATCH.resultShown) onWatchResult(d); return; }
    if (d.t === 'wait' && !WATCH.meta) {
      /* 대기 중인 방(📡 방 만들기 직후) — 방장이 곡을 고르고 있다 */
      if (d.n) WATCH.hostName = d.n;
      $('watchText').textContent = '👀 ' + (WATCH.hostName || '플레이어') + ' 님 방 — 곡을 고르는 중… (방 ' + WATCH.code + ')';
      $('hudTitle').textContent = '관전 대기 중…';
      $('hudDiff').textContent = '👀 방 ' + WATCH.code + ' · 대기 중';
      return;
    }
  }
  function onWatchMeta(d) {
    WATCH.meta = d;
    if (d.n) WATCH.hostName = d.n;
    var dMode = normMode(d.md || d.mode || 'vocal');
    var changed = (WATCH.songId !== d.id) || (WATCH.mode !== dMode);
    if (changed) {
      WATCH.mode = dMode;
      WATCH.songId = d.id; WATCH.songReady = false; WATCH.ntParts = null; WATCH.ntTotal = 0; WATCH.ntNotes = null;
      WATCH.notes = null; WATCH.chartNotes = null; WATCH.tm = 0; WATCH.lastAt = 0;
      WATCH.localTm = 0; WATCH.targetTm = 0; WATCH.targetAt = 0; WATCH.hasTarget = false; WATCH.prevRafAt = 0; WATCH.progPct = 0;
      WATCH.evQ = []; WATCH.visSrc = null; WATCH.visBuf = []; WATCH.visN = 0;
      WATCH.clockSyncs = 0; WATCH.clockAdjust = 0; WATCH.audioSeeks = 0; WATCH.rateAdj = 0; WATCH.audioRate = 1;
      var song = null;
      try { song = App.songs.filter(function (x) { return x.id === d.id; })[0] || null; } catch (e) { song = null; }
      if (!song && (d.kind === 'builtin' || d.kind === 'public') && !d.kind) song = null;
      if ((d.kind === 'public') && !song) { WATCH.pendingMeta = d; return; }   /* 공개곡 목록을 아직 못 받았으면 잠시 기다린다 */
      setupWatchSong(d, song);
    }
    setWatchText($('hudTitle'), d.title || '-');
    var wmi = MODE_INFO[normMode(WATCH.mode || d.md)];
    setWatchText($('hudDiff'), 'LV ' + (WATCH.level || d.level || 1) + ' · ' + wmi.icon + ' ' + wmi.label + ' · 👀 관전');
    renderWatchBar();
    if (changed && App.renderer) App.renderer.clearFx();
  }
  function setupWatchSong(d, song) {
    var kind = d.kind || 'local';
    var wKey = modeKey(WATCH.mode || d.md || 'vocal');
    var ch = song && song.charts && song.charts[wKey];
    var useLocal = kind !== 'local' && !!(song && ch);
    WATCH.kind = kind; WATCH.songObj = song || null; WATCH.songReady = true;
    WATCH.chartNotes = useLocal ? ch.notes : null;
    setWatchNotes(WATCH.chartNotes);
    WATCH.bpm = (useLocal && ch.bpm) || d.bpm || 120;
    WATCH.phase = (useLocal && ch.phase) || d.phase || 0;
    WATCH.duration = (useLocal && ch.duration) || d.duration || 0;
    WATCH.level = (useLocal && ch.level) || d.level || 1;
    WATCH.look = speedToLookAhead(App.settings.speed);
    if (App.renderer) {
      App.renderer.setChart({
        theme: (song && song.theme) || THEMES[0],
        icon: (song && song.icon) || (useLocal ? '🎵' : '📡'),
        title: d.title || '', cover: useLocal ? (song.cover || '') : ''
      });
      App.renderer.resize();
    }
    if (WATCH.audio) { try { WATCH.audio.pause(); } catch (e) { } WATCH.audio = null; }
    WATCH.audioBlocked = false;
    $('watchSound').classList.add('hidden');
    if (useLocal) {
      var src = song.src || (song.blob ? URL.createObjectURL(song.blob) : '');
      if (src) {
        var a = new Audio();
        a.preload = 'auto';
        a.volume = App.settings.volume;
        a.src = src;
        WATCH.audio = a;
        watchTryPlay();
      }
      $('watchRelay').classList.add('hidden');
    } else {
      /* 기기 전용 곡(또는 아직 음원을 못 찾음) — 송출된 노트 타임라인·실시간 판정으로 중계 */
      $('watchRelay').classList.remove('hidden');
      $('watchRelay').textContent = (kind === 'local') ? '📡 상대 기기 전용 곡 · 실시간 판정 중계 중' : '📡 실시간 판정 중계 중';
    }
  }
  function watchTryPlay() {
    var a = WATCH.audio; if (!a) return;
    if (WATCH.playPending) return;
    try {
      WATCH.playPending = true;
      var pr = a.play();
      if (pr && pr.then) {
        pr.then(function () { WATCH.playPending = false; WATCH.audioBlocked = false; $('watchSound').classList.add('hidden'); watchAudioAlign(); },
          function () { WATCH.playPending = false; WATCH.audioBlocked = true; $('watchSound').classList.remove('hidden'); });
      } else { WATCH.playPending = false; WATCH.audioBlocked = false; $('watchSound').classList.add('hidden'); watchAudioAlign(); }
    } catch (e) { WATCH.playPending = false; WATCH.audioBlocked = true; $('watchSound').classList.remove('hidden'); }
  }
  /* 지금 이 순간의 플레이어(호스트) 시각 추정 — 마지막 프레임 시각 + 받은 뒤 흐른 시간 */
  function watchNetNow(nowMs) {
    if (!WATCH.hasTarget) return 0;
    if (WATCH.paused) return WATCH.targetTm || 0;
    var since = WATCH.targetAt ? (nowMs - WATCH.targetAt) / 1000 : 0;
    if (since < 0) since = 0;
    if (since > 1.5) since = 1.5;
    return (WATCH.targetTm || 0) + since;
  }
  /* 관전자 폰의 음원이 정상 재생 중인가 — 이러면 음원 currentTime 이 시계의 우선 기준이다 */
  function watchAudioActive() {
    var a = WATCH.audio;
    return !!(a && !WATCH.audioBlocked && !WATCH.paused && !a.paused && a.readyState >= 2);
  }
  /* 재생이 막 시작됐을 때(자동재생 허용·🔊 버튼) — 목표 시각과 0.60초 넘게 어긋났으면 한 번만 맞춘다 */
  function watchAudioAlign() {
    var a = WATCH.audio; if (!a || !WATCH.hasTarget || WATCH.paused || WATCH.audioBlocked) return;
    try { a.playbackRate = 1; } catch (e) { }
    WATCH.audioRate = 1;
    var t = watchNetNow(performance.now());
    if (Math.abs((a.currentTime || 0) - t) >= 0.60) {
      try { a.currentTime = Math.max(0, t); } catch (e) { }
      WATCH.audioSeeks = (WATCH.audioSeeks || 0) + 1;
      WATCH.localTm = Math.max(0, t);
    }
  }
  /* 소프트 보간 — 로컬 시계의 기본 전진(dt)은 호출한 쪽에서 이미 했다.
     · |diff| < 0.08s : 네트워크 지터로 보고 덮어쓰지 않는다(시간 역행·점프 0)
     · 0.08 <= |diff| < 0.60 : diff * min(1, dt*gain) 만큼만 부드럽게 당긴다.
       음수 diff(target 이 뒤처짐)는 역행 점프 대신 앞서나간 dt 를 최대 95% 까지 깎아 속도만 늦춘다.
     · |diff| >= 0.60 : 최초 수신·큰 점프·타임라인 변경 → 즉시 동기화 */
  function smoothTm(dt, target, gain) {
    var diff = target - WATCH.localTm;
    WATCH.lastClockDiff = diff;
    if (Math.abs(diff) >= 0.60) {
      WATCH.localTm = target;
      WATCH.clockSyncs = (WATCH.clockSyncs || 0) + 1;
      return WATCH.localTm;
    }
    if (Math.abs(diff) < 0.08 || !(dt > 0)) return WATCH.localTm;
    var g = gain || 4.5;
    var step = diff * Math.min(1, dt * g);
    if (step < 0 && -step > dt * 0.95) step = -dt * 0.95;
    WATCH.localTm += step;
    WATCH.clockAdjust = (WATCH.clockAdjust || 0) + 1;
    return WATCH.localTm;
  }
  /* 음원 드리프트 소프트 보정 — 0.12~0.60초는 playbackRate(0.96~1.04) 로 서서히 맞추고
     |차이| < 0.08 이면 1.0 으로 돌아온다. currentTime 강제 점프는 0.60초 이상일 때만. */
  function watchAudioDrift() {
    if (!WATCH.on) return;
    var a = WATCH.audio; if (!a || WATCH.audioBlocked || WATCH.paused || !WATCH.hasTarget) return;
    if (!WATCH.duration || a.paused) return;
    var now = watchNetNow(performance.now());
    var ct = a.currentTime || 0;
    var diff = ct - now;
    WATCH.lastAudioDiff = diff;
    if (Math.abs(diff) >= 0.60) {
      var t = Math.max(0, now);
      try { a.currentTime = t; } catch (e) { }
      try { a.playbackRate = 1; } catch (e) { }
      WATCH.audioRate = 1;
      WATCH.audioSeeks = (WATCH.audioSeeks || 0) + 1;
      WATCH.localTm = t;
      return;
    }
    if (Math.abs(diff) < 0.08) {
      if (WATCH.audioRate !== 1) { try { a.playbackRate = 1; } catch (e) { } WATCH.audioRate = 1; }
      return;
    }
    if (Math.abs(diff) >= 0.12) {
      var r = 1 - clamp(diff * 0.15, -0.04, 0.04);
      r = Math.round(r * 1000) / 1000;
      if (r !== WATCH.audioRate) {
        try { a.playbackRate = r; } catch (e) { }
        WATCH.audioRate = r;
        WATCH.rateAdj = (WATCH.rateAdj || 0) + 1;
      }
      return;
    }
    if (WATCH.audioRate !== 1) { try { a.playbackRate = 1; } catch (e) { } WATCH.audioRate = 1; }
  }
  function onWatchNt(d) {
    if (!d || !d.chunk || !d.chunk.length) return;
    if (!WATCH.ntParts) WATCH.ntParts = {};
    WATCH.ntParts[d.i | 0] = d.chunk;
    if (d.n != null) WATCH.ntTotal = d.n | 0;
    var keys = Object.keys(WATCH.ntParts).map(Number).sort(function (a, b) { return a - b; });
    var all = [], ok = true, expect = 0;
    for (var i = 0; i < keys.length; i++) {
      if (keys[i] !== expect) { ok = false; break; }
      all = all.concat(WATCH.ntParts[keys[i]]);
      expect += WATCH.ntParts[keys[i]].length;
    }
    if (ok && WATCH.ntTotal && all.length >= WATCH.ntTotal) {
      WATCH.ntNotes = notesFromArr(all.slice(0, WATCH.ntTotal));
      WATCH.ntParts = null;
      WATCH.notes = WATCH.ntNotes;
      setWatchNotes(WATCH.notes);
    }
  }
  function onWatchFrame(d) {
    WATCH.frameN++;
    var nowMs = performance.now();
    if (d.sc != null) setWatchText($('hudScore'), fmt(d.sc));
    if (d.cb != null) {
      var hc = $('hudCombo');
      var on = d.cb >= 2;
      if (hc.classList.contains('on') !== on) hc.classList.toggle('on', on);
      if (on) { var hb = hc.querySelector('b'); if (hb && hb.textContent !== String(d.cb)) hb.textContent = d.cb; }
    }
    if (d.lf != null) {
      var lf = clamp(d.lf, 0, 100);
      $('hudLife').style.width = lf + '%';
      setWatchText($('hudLifeTxt'), 'LIFE ' + Math.round(lf));
      $('hudLifeWrap').classList.toggle('low', lf < 30);
    }
    var tm = +d.tm || 0;
    var wasPaused = WATCH.paused, wasHas = WATCH.hasTarget;
    WATCH.tm = tm; WATCH.lastAt = nowMs;
    WATCH.targetTm = tm; WATCH.targetAt = nowMs;
    WATCH.paused = !!d.pz;
    if (d.wc != null) WATCH.seen = Math.max(WATCH.seen || 0, d.wc | 0);
    /* 최초 수신 · 일시정지 · 재개 전환에는 즉시 동기화한다(나머지는 smoothTm 이 부드럽게 흡수) */
    if (!wasHas) { WATCH.hasTarget = true; WATCH.localTm = tm; WATCH.prevRafAt = nowMs; }
    else if (WATCH.paused) { WATCH.localTm = tm; }
    else if (wasPaused) { WATCH.localTm = tm; WATCH.prevRafAt = nowMs; }
    var R = App.renderer;
    if (d.ev && d.ev.length) {
      WATCH.evN = (WATCH.evN || 0) + d.ev.length;
      if (WATCH.evQ.length > 60) WATCH.evQ.splice(0, WATCH.evQ.length - 60);
      /* 한 프레임에 판정 연출이 몰리지 않도록 조금씩 나눠 예약한다 */
      var stepMs = d.ev.length > 1 ? Math.min(60, 200 / d.ev.length) : 0;
      for (var i = 0; i < d.ev.length; i++) {
        var e = d.ev[i];
        WATCH.evQ.push({ lane: e[0] | 0, w: e[1] | 0, j: WMAP[e[2]] || 'good', tail: e[3] === 1,
          fk: e[4] | 0, at: nowMs + i * stepMs });
      }
    }
    if (d.sk && R && R.startSkill) {
      var sk = null;
      for (var k = 0; k < SKILLS.length; k++) if (SKILLS[k].id === d.sk) { sk = SKILLS[k]; break; }
      if (sk) {
        WATCH.skCount = (WATCH.skCount || 0) + 1;
        R.startSkill({ id: sk.id, label: sk.label, sub: sk.sub, color: sk.color, icon: sk.icon, at: sk.at, dur: SKILL_DUR });
        skillEdge(true, sk.color);
        clearTimeout(App._skillEdgeT);
        App._skillEdgeT = setTimeout(function () { if (WATCH.on) skillEdge(false); }, SKILL_DUR * 1000);
      }
    }
    if (R && R.setFever) R.setFever((d.cb || 0) >= 100 || !!d.fv);
    /* 소리 — 일시정지/재개만 여기서 다루고, 재생 중 시각 보정은 watchAudioDrift 가
       playbackRate(0.96~1.04) 로 하고 |차이| >= 0.60s 일 때만 currentTime 을 옮긴다.
       (예전에는 프레임마다 0.35s 만 넘으면 currentTime 을 강제로 점프시켜 끊겨 보였다) */
    var a = WATCH.audio;
    if (a) {
      if (d.pz) {
        try { a.pause(); } catch (e) { }
        if (WATCH.audioRate !== 1) { try { a.playbackRate = 1; } catch (e) { } WATCH.audioRate = 1; }
      } else if (WATCH.audioBlocked) { /* 버튼을 누를 때까지 기다린다 */ }
      else {
        if (a.paused) watchTryPlay();
        if (wasPaused || !wasHas) watchAudioAlign();
      }
    }
    if (WATCH.frameN % 4 === 0) renderWatchBar();
  }
  /* 예약해 둔 판정 연출을 한 프레임에 하나씩 처리 — 캔버스 이펙트·DOM 판정 표시가 몰리지 않는다 */
  function watchFlushEvents(nowMs) {
    if (!WATCH.evQ || !WATCH.evQ.length) return;
    var e = WATCH.evQ[0];
    if (nowMs < e.at) return;
    WATCH.evQ.shift();
    var R = App.renderer;
    /* 관전 중계에는 노트 종류가 없어 타임라인에서 가장 가까운 노트를 찾아 연출을 맞춘다.
       플릭 결과(fk)가 실려 오면 방향 안내(← 밀기 / → 밀기)도 같이 보여 준다. */
    var wo = null, wn = null;
    var wl = WATCH.notes || WATCH.chartNotes;
    if (wl && wl.length && (e.j !== 'miss' || e.fk >= 2)) {
      var wtm = WATCH.localTm || 0, wbest = 1e9;
      for (var wk = 0; wk < wl.length; wk++) {
        var cand = wl[wk];
        if (!cand) continue;
        var cl = cand.lane || 0, cw = cand.w || 2;
        if (cl > e.lane + (e.w || 2) - 1 || cl + cw - 1 < e.lane) continue;
        var cd = Math.abs((cand.t || 0) - wtm);
        if (cd < wbest && cd < 0.4) { wbest = cd; wn = cand; }
      }
      if (wn && e.j !== 'miss') wo = { type: wn.type || 'tap', dir: wn.dir, tail: !!e.tail,
        flickOk: e.fk !== 2 && e.fk !== 3 };
    }
    var whint = (e.fk === 2 || e.fk === 3) ? flickHintOf(wn && wn.dir) : '';
    if (R) { if (e.j === 'miss') R.addMiss(e.lane, e.w); else R.addHit(e.lane, e.w, e.j, wo); }
    /* 소리 — 관전도 노트의 피아노음 MIDI(m)가 있으면 같은 피아노음, 없으면 기존 판정음으로 폴백 */
    if (e.j === 'miss') { sfx('miss', wn ? (wn.type || '') : ''); }
    else if (normMode(WATCH.mode) === 'piano' && App.settings.pianoSfx !== false && wn && wn.m != null && isFinite(+wn.m)) {
      playPianoNote(+wn.m, e.j, wn.type === 'long' && !e.tail, wn.type || '', !!e.tail);
    } else { sfx(e.j, wn ? (wn.type || '') : ''); }
    showJudge(e.j, e.tail, whint);
    WATCH.lastLane = e.lane; WATCH.lastW = Math.max(1, e.w); WATCH.lastLaneAt = nowMs;
  }
  function onWatchResult(d) {
    if (WATCH.resultShown) return;
    WATCH.resultShown = true;
    WATCH.res = d;
    WATCH.evQ = [];
    if (WATCH.raf) cancelAnimationFrame(WATCH.raf);
    WATCH.raf = 0;
    if (WATCH.audio) { try { WATCH.audio.pause(); WATCH.audio.playbackRate = 1; } catch (e) { } }
    WATCH.audioRate = 1;
    $('watchSound').classList.add('hidden');
    var counts = { perfect: d.pc || 0, great: d.gc || 0, good: d.dc || 0, bad: d.bc || 0, miss: d.msc || 0 };
    var res = {
      score: d.sc || 0, accuracy: d.acc || 0, rank: d.rank || 'D', maxCombo: d.mc || 0, total: d.tot || 0,
      counts: counts, failed: !!d.fl, fullCombo: !!d.fc, allPerfect: !!d.ap
    };
    var song = WATCH.songObj || null;
    if (!song) {
      try { song = App.songs.filter(function (x) { return x.id === d.id; })[0] || null; } catch (e) { song = null; }
    }
    if (!song) song = { id: d.id || 'watch', title: d.title || (WATCH.meta && WATCH.meta.title) || '관전 곡', artist: (WATCH.meta && WATCH.meta.artist) || '', from: '관전', icon: '👀', cover: '', theme: THEMES[0] };
    var chart = { level: d.lv || WATCH.level || 1, notes: (WATCH.notes || WATCH.chartNotes || []) };
    var P = { song: song, chart: chart, diff: modeKey(WATCH.mode), mode: normMode(WATCH.mode || 'vocal'), preview: true, watch: true };
    showResult(P, res, false);
    var bd = $('resBadges');
    if (bd) bd.insertAdjacentHTML('beforeend', '<span class="res-badge watch">👀 ' + esc(WATCH.hostName || '플레이어') + ' 님 플레이 관전</span>');
    var br = $('btnRetry'); if (br) br.textContent = '↻ 내가 플레이하기';
    var bs = $('btnToSongs'); if (bs) bs.textContent = '👀 관전 나가기';
  }
  /* 관전 창(now-0.5 ~ now+look+0.5)에 보이는 노트만 추려 renderer 에 넘긴다 —
     매 프레임 500여 개 노트를 통째로 넘기지 않아 모바일 캔버스·루프 부하를 줄인다.
     빈도 순 정렬이 안 된 타임라인(기기 곡)은 사본을 정렬해 쓴다. */
  function setWatchNotes(notes) {
    var src = { list: notes || [], longs: [] };
    var list = src.list, i;
    if (list.length) {
      var sorted = true;
      for (i = 1; i < list.length; i++) { if (list[i].t < list[i - 1].t) { sorted = false; break; } }
      if (!sorted) { list = list.slice().sort(function (a, b) { return a.t - b.t; }); src.list = list; }
      for (i = 0; i < list.length; i++) {
        var n = list[i];
        if (n.type === 'long' && n.to != null) src.longs.push(n);
      }
    }
    WATCH.visSrc = src; WATCH.visBuf = []; WATCH.visN = 0;
  }
  function watchVisibleNotes(now) {
    var src = WATCH.visSrc, out = WATCH.visBuf;
    out.length = 0;
    if (!src || !src.list.length) { WATCH.visN = 0; return out; }
    var list = src.list, look = WATCH.look || 3.0;
    var lo = now - 0.5, hi = now + look + 0.5;
    var a = 0, b = list.length;
    while (a < b) { var m = (a + b) >> 1; if (list[m].t < lo) a = m + 1; else b = m; }
    for (var i = a; i < list.length; i++) {
      var n = list[i];
      if (n.t > hi) break;
      out.push(n);
    }
    /* 창보다 먼저 시작했지만 아직 진행 중인 롱 노트 */
    var longs = src.longs;
    for (var k = 0; k < longs.length; k++) {
      var ln = longs[k];
      if (ln.t < lo && ln.to >= lo - 0.2) out.push(ln);
    }
    WATCH.visN = out.length;
    return out;
  }
  function watchLoop() {
    if (!WATCH.on) return;
    if (WATCH.pendingMeta && App.songs && App.songs.length) {
      var pm = WATCH.pendingMeta;
      var found = null;
      try { found = App.songs.filter(function (x) { return x.id === pm.id; })[0] || null; } catch (e) { found = null; }
      if (found || WATCH.pendingSince && Date.now() - WATCH.pendingSince > 2500) {
        WATCH.pendingMeta = null; WATCH.pendingSince = 0;
        WATCH.songId = pm.id;
        setupWatchSong(pm, found);
      } else if (!WATCH.pendingSince) WATCH.pendingSince = Date.now();
    }
    var nowMs = performance.now();
    var dt = WATCH.prevRafAt ? (nowMs - WATCH.prevRafAt) / 1000 : 0;
    WATCH.prevRafAt = nowMs;
    if (!(dt > 0)) dt = 0;
    if (dt > 0.10) dt = 0.10;          /* 탭 복귀 등 큰 간격은 잘라 쓰고 차이는 보간이 흡수한다 */
    var now = 0;
    if (WATCH.meta && WATCH.hasTarget) {
      if (WATCH.paused) {
        WATCH.localTm = WATCH.targetTm || 0;
      } else {
        WATCH.localTm += dt;            /* 60fps 자체 로컬 시계 */
        if (watchAudioActive()) smoothTm(dt, WATCH.audio.currentTime || 0, 6.0);   /* 음원이 기준 */
        else smoothTm(dt, watchNetNow(nowMs), 4.5);                                 /* 네트워크 시각에 소프트 보간 */
      }
      now = WATCH.localTm;
      if (WATCH.duration) {
        var pct = Math.round(clamp(now / WATCH.duration, 0, 1) * 100);
        if (pct !== WATCH.progPct) { WATCH.progPct = pct; var hpe = $('hudProg'); if (hpe) hpe.style.width = pct + '%'; }
      }
    }
    watchFlushEvents(nowMs);
    var notes = (WATCH.meta && WATCH.hasTarget) ? watchVisibleNotes(now) : [];
    if (App.renderer) {
      var pressed = [];
      var pw = Math.max(1, WATCH.lastW || 1);
      if (WATCH.lastLane != null && nowMs - WATCH.lastLaneAt < 140) {
        for (var i = 0; i < pw; i++) if (WATCH.lastLane + i < LANES) pressed.push(WATCH.lastLane + i);
      }
      App.renderer.draw({
        now: now, notes: notes, state: null, lookAhead: WATCH.look || 3.0, sync: 0,
        bpm: WATCH.bpm || 120, phase: WATCH.phase || 0, pressed: pressed, damage: 0
      });
    }
    WATCH.raf = requestAnimationFrame(watchLoop);
  }

  /* ══════════════ 홈·곡 선택 — 열린 방 목록(대기 중·플레이 중) · 방 코드 관전 ══════════════ */
  function openRoomList() {
    var now = Date.now(), map = {};
    /* ① 리듬 로비 MQTT — 포털을 거치지 않고 직접 들어온 사람의 방도 보인다 */
    for (var c in LOBBY.rooms) {
      var r = LOBBY.rooms[c];
      if (!r || now - (r.seen || 0) > 9000 || now - (r.at || 0) > 12000) { delete LOBBY.rooms[c]; continue; }
      if (ROOM.on && (r.code === ROOM.code || (r.sid && r.sid === ROOM.sid))) continue;
      map[r.code] = { code: r.code, nick: r.nick, st: r.st, title: r.title, w: r.w || 0, at: r.at, src: 'lobby', wl: r.wl || [] };
    }
    /* ② 포털 접속 표시 — rhythm 방 코드를 가진 사람(대기 중인 방 포함) */
    var peers = [];
    try { if (root.PortalPresence && root.PortalPresence.peers) peers = root.PortalPresence.peers() || []; } catch (e) { peers = []; }
    for (var i = 0; i < peers.length; i++) {
      var p = peers[i];
      if (!p || p.loc !== 'rhythm' || !p.code) continue;
      var pc = String(p.code).toUpperCase();
      if (!/^[A-Z0-9]{4}$/.test(pc)) continue;
      if (ROOM.on && pc === ROOM.code) continue;
      var cur = map[pc];
      if (!cur) {
        map[pc] = { code: pc, nick: cleanNick(p.nick) || '이름없음', st: p.st === 'playing' ? 'playing' : 'waiting', title: '', w: 0, at: now, src: 'portal', wl: [] };
      } else if (!cur.nick || cur.nick === '이름없음') {
        cur.nick = cleanNick(p.nick) || cur.nick;
      }
    }
    var out = [];
    for (var k in map) out.push(map[k]);
    out.sort(function (a, b) {
      if (a.st !== b.st) return a.st === 'playing' ? -1 : 1;
      return String(a.nick).localeCompare(String(b.nick));
    });
    return out;
  }
  function roomChipHtml(r) {
    var playing = r.st === 'playing';
    var state = playing ? ('🎵 ' + (r.title || '플레이 중')) : '⏳ 대기 중';
    var wl = (r.wl && r.wl.length)
      ? (r.wl.slice(0, 4).join(', ') + (r.wl.length > 4 ? ' 외 ' + (r.wl.length - 4) + '명' : ''))
      : '';
    return '<button type="button" class="wn-chip' + (playing ? ' playing' : ' waiting') + '" data-wn-code="' + esc(r.code)
      + '" title="' + esc(r.nick) + ' 님 방 관전">'
      + '<span class="rc-nick">👤 ' + esc(r.nick) + '</span>'
      + '<span class="rc-state">' + esc(state) + '</span>'
      + '<span class="rc-code">' + esc(r.code) + '</span>'
      + '<span class="rc-w">👀 ' + (r.w | 0) + '명' + (wl ? ' · ' + esc(wl) : '') + '</span>'
      + '<span class="rc-go">👀 관전</span></button>';
  }
  function renderWatchNow() {
    var list = openRoomList();
    var html = list.length ? list.map(roomChipHtml).join('')
      : '<div class="wn-empty">아직 열린 방이 없어요 — 플레이를 시작하면 방이 열려요</div>';
    ['wnList', 'wnListS'].forEach(function (id) {
      var el = $(id); if (!el) return;
      el.innerHTML = html;
      if (WATCH.on) el.classList.add('hidden'); else el.classList.remove('hidden');
    });
    if ($('wnOpenS')) {
      $('wnOpenS').textContent = list.length ? ('👀 관전 ' + list.length) : '👀 관전';
      $('wnOpenS').classList.toggle('has', !!list.length);
    }
    if ($('watchNow')) $('watchNow').classList.toggle('watching-now', !!list.length);
    renderHomeRoom();
  }
  function watchBoot() {
    var code = watchCodeFromUrl();
    renderWatchNow();
    setInterval(function () {
      if (App.screen === 'home' || App.screen === 'songs') renderWatchNow();
      if (ROOM.on && $('invList') && $('modal') && !$('modal').classList.contains('hidden')) renderInviteModal();
    }, 2500);
    root.addEventListener('gz-nick', function () { renderWatchNow(); });
    ['wnCode', 'wnCodeS'].forEach(function (id) {
      var el = $(id); if (!el) return;
      el.addEventListener('input', function () { this.value = String(this.value || '').toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 4); });
      el.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); audioContext(); enterWatch(this.value); } });
    });
    ['wnGo', 'wnGoS'].forEach(function (id) {
      var el = $(id); if (!el) return;
      el.addEventListener('click', function () {
        audioContext();
        var inp = $(id === 'wnGo' ? 'wnCode' : 'wnCodeS');
        enterWatch(inp ? inp.value : '');
      });
    });
    document.addEventListener('click', function (e) {
      var t = e.target && e.target.closest ? e.target.closest('.wn-chip') : null;
      if (!t) return;
      e.preventDefault(); audioContext();
      enterWatch(t.getAttribute('data-wn-code'));
    });
    if ($('wnOpenS')) $('wnOpenS').addEventListener('click', function () { if ($('watchPop')) $('watchPop').classList.toggle('hidden'); renderWatchNow(); });
    if ($('wnCloseS')) $('wnCloseS').addEventListener('click', function () { if ($('watchPop')) $('watchPop').classList.add('hidden'); });
    if ($('btnWatchExit')) $('btnWatchExit').addEventListener('click', function () { leaveWatch(); });
    if ($('watchSound')) $('watchSound').addEventListener('click', function () {
      var a = WATCH.audio;
      if (a) {
        var t = watchNetNow(performance.now());
        if (Math.abs((a.currentTime || 0) - t) >= 0.60) {
          try { a.currentTime = Math.max(0, t); } catch (e) { }
          WATCH.audioSeeks = (WATCH.audioSeeks || 0) + 1;
          WATCH.localTm = Math.max(0, t);
        }
      }
      watchTryPlay();
    });
    if (code) enterWatch(code);
  }

  /* ── 📡 방 UI 연결 (홈) ──────────────────────────────────────────────────── */
  function roomBoot() {
    if ($('btnRoomClose')) $('btnRoomClose').addEventListener('click', function () { roomClose(); });
    if ($('btnRoomCopy')) $('btnRoomCopy').addEventListener('click', function () { copyRoomLink(); });
    if ($('btnRoomShare')) $('btnRoomShare').addEventListener('click', function () { shareRoom(); });
    if ($('btnRoomInvite')) $('btnRoomInvite').addEventListener('click', function () { audioContext(); openInviteModal(); });
    if ($('roomBadgeS')) $('roomBadgeS').addEventListener('click', function () { audioContext(); toggleRoomPop(); });
    if ($('roomPopClose')) $('roomPopClose').addEventListener('click', function () { toggleRoomPop(false); });
    lobbyBoot();
    root.addEventListener('gz-nick', function () { if (ROOM.on) { ROOM.nick = playerNick(); renderHomeRoom(); } });
    setInterval(function () {
      if (ROOM.on && $('roomPop') && !$('roomPop').classList.contains('hidden')) fillRoomPop();
    }, 1200);
    renderHomeRoom();
  }

  /* ── 시작 ─────────────────────────────────────────────────────────────── */
  function bindPfs() {
    var list = document.querySelectorAll('[data-pfs-own]');
    if (!root.PFS) {
      for (var i = 0; i < list.length; i++) list[i].classList.add('hidden');
      return;
    }
    /* 회전 화면 밖(body 고정)에 뜨는 공용 알약·안내는 쓰지 않는다 — 게임 자체 버튼만 */
    try { root.PFS.feedback = false; } catch (e) { }
    for (var k = 0; k < list.length; k++) {
      (function (btn) {
        root.PFS.bind(btn, null, { noClick: true });
        btn.addEventListener('click', function (e) {
          e.preventDefault();
          root.PFS.toggle();
        });
      })(list[k]);
    }
  }

  function setHomeCover(song) {
    var hj = $('homeJacket');
    if (!hj || !song || !song.cover) return;
    hj.style.backgroundImage = 'url("' + song.cover + '")';
    hj.style.backgroundSize = 'cover';
    hj.style.backgroundPosition = 'center';
    var sp = hj.querySelector('span');
    if (sp) sp.style.display = 'none';
  }

  function boot() {
    loadSettings();
    App.nick = readPortalNick();          /* 플레이어 닉네임(포털) — 곡 기록에 같이 남긴다 */
    /* 포털에서 닉네임을 바꾸면 곡 기록 표시도 바로 바뀐다 */
    root.addEventListener('gz-nick', function (e) {
      var n = (e && e.detail && e.detail.nick) ? cleanNick(e.detail.nick) : '';
      App.nick = n || readPortalNick();
      if (App.screen === 'songs') renderSongStat();
    });
    bindPfs();
    if (root.RHYTHM_LAND) root.RHYTHM_LAND.update();
    modeButtons();
    renderModeSwitch();
    window.addEventListener('rhythm:landscape', function () { if (FX.on) setTimeout(fxResize, 90); });
    App.renderer = root.RHYTHM_RENDER.create($('playCv'));
    bind();
    try { roomBoot(); } catch (e) { console.warn('[room] boot', e); }
    try { watchBoot(); } catch (e) { console.warn('[watch] boot', e); }
    root.RHYTHM_EDITOR.init();
    loadSongs().then(function () {
      var s0 = App.songs.filter(function (x) { return x.id === 'ep3'; })[0] || App.songs[0];
      setHomeCover(s0);
      /* 목록이 늦게 차도 된다 — 이미 사용자가 다른 화면에 들어갔으면 화면을 건드리지 않는다 */
      if (App.screen === 'home') setScreen('home');
    });
    /* 시험·외부 조작용 */
    App.ready = true;
  }

  App.refreshAdmin = function () { renderAdmin(); renderSongs(); };

  /* 시험용 공개 API */
  App.api = {
    songs: function () {
      return App.songs.map(function (s) {
        var c = s.charts[CHART];
        return {
          id: s.id, title: s.title, bpm: s.bpm, builtin: s.builtin, pub: !!s.pub,
          src: s.src || '', chartUrl: s.chartUrl || '',
          charts: Object.keys(s.charts), level: c ? c.level : null,
          notes: c ? c.notes.length : 0,
          gen: c && c.gen ? c.gen.version : null
        };
      });
    },
    select: function (songId) {
      var i = App.songs.map(function (s) { return s.id; }).indexOf(songId);
      if (i >= 0) App.sel.song = i;
      renderSongs();
      return App.sel;
    },
    start: function (songId, a, b) {
      /* 예전 호출 api.start(id, 'EASY', opt) 도 받아 준다(둘째 인자가 문자열이면 난이도) */
      var opt = (typeof a === 'string') ? (b || {}) : (a || {});
      var song = opt.song || (songId ? App.songs.filter(function (s) { return s.id === songId; })[0] : currentSong());
      startPlay(song, opt);
    },
    /* 시험용 — 오디오 시계 보간 함수 그대로 */
    clockEstimate: clockEstimate,
    clockConfig: { drift: CLOCK_DRIFT, reset: CLOCK_RESET, fix: CLOCK_FIX, step: CLOCK_STEP, max: CLOCK_CORR_MAX },
    chart: function (mode) {
      var s = currentSong();
      var c = s ? (mode ? chartOf(s, mode) : s.charts[CHART]) : null;
      return c ? JSON.parse(JSON.stringify({ level: c.level, notes: c.notes, bpm: c.bpm, phase: c.phase, difficulty: c.difficulty })) : null;
    },
    pause: pausePlay, resume: resumePlay,
    quit: function () { stopPlay(false); setScreen('songs'); renderSongs(); },
    state: function () {
      var P = App.P;
      if (!P) return { screen: App.screen, playing: false };
      return {
        screen: App.screen, playing: !!P.started, paused: !!P.paused, done: !!P.done,
        mode: P.mode || App.mode, diff: P.diff || modeKey(P.mode || App.mode),
        time: P.started ? clock(P) : 0, score: P.score || 0, combo: P.run.combo,
        maxCombo: P.run.maxCombo, life: P.run.life,
        counts: Object.assign({}, P.run.counts), notes: P.chart.notes.length,
        result: P.run.result ? JSON.parse(JSON.stringify(P.run.result)) : null
      };
    },
    hitLane: function (lane) {
      var P = App.P;
      if (!P) return null;
      var r = E.hit(P.run, lane, clock(P), {});
      return r;
    },
    /* 손가락 보정 경로 그대로 — 레인 소수 좌표로 판정. opt 에 flicked·flickDir 등을 넘길 수 있다 */
    hitAt: function (laneFloat, fuzzy, opt) {
      var P = App.P;
      if (!P) return null;
      var o = {};
      if (opt) for (var k in opt) o[k] = opt[k];
      o.fuzzy = (o.fuzzy == null) ? (fuzzy == null ? 1.0 : fuzzy) : o.fuzzy;
      var r = E.hitAt(P.run, laneFloat, clock(P), o);
      drainEvents(P);
      return r;
    },
    chartDiff: function () { return CHART; },
    /* 채보 모드 — 🎤 보컬(vocal) · 🎹 건반(piano) · 🥁 큰북(drum). 확인·시험용 */
    chartMode: function () { return App.mode; },
    setChartMode: setChartMode,
    modeInfo: function () {
      return MODE_ORDER.map(function (m) { return { mode: m, key: MODE_INFO[m].key, icon: MODE_INFO[m].icon, label: MODE_INFO[m].label, badge: MODE_INFO[m].badge }; });
    },
    chartFor: function (songId, mode) {
      var s = App.songs.filter(function (x) { return x.id === songId; })[0];
      var c = s ? chartOf(s, mode) : null;
      return c ? { mode: normMode(mode), key: modeKey(mode), level: c.level, notes: c.notes.length, difficulty: c.difficulty, gen: c.gen || null,
                  musicKey: c.key || null, pianoVer: c.pianoVer || 0, pianoCurrent: pianoChartCurrent(c) } : null;
    },
    chartGen: function () {
      return {
        count: App._chartGenCount || 0, last: App._lastChartGen ? JSON.parse(JSON.stringify(App._lastChartGen)) : null,
        overlay: (function () { var el = $('chartGen'); return el ? !el.classList.contains('hidden') : false; })(),
        text: $('chartGenTxt') ? $('chartGenTxt').textContent : ''
      };
    },
    bestOf: function (songId, mode) {
      var b = App.best[bestKey(songId, mode || 'vocal')];
      return b ? JSON.parse(JSON.stringify(b)) : null;
    },
    /* 스킬·판정 바 (확인용) */
    skill: function () { return (App.renderer && App.renderer.skillState) ? App.renderer.skillState() : null; },
    fireSkill: function (o) { return (App.renderer && App.renderer.startSkill) ? App.renderer.startSkill(o || {}) : null; },
    skillList: function () { return SKILLS.slice(); },
    bar: function () { return (App.renderer && App.renderer.bar) ? App.renderer.bar() : null; },
    /* 타격음 — 판정별 설계(sePlan)와 실제 올린 횟수(확인용) */
    sePlan: function (kind, type) { return sePlan(kind, type); },
    seCounts: function () { return Object.assign({}, App.seCounts); },
    seLast: function () { return App.seLast || null; },
    /* 🎹 건반 피아노음 — 설계(pianoPlan·pianoVoices)과 실제 올린 횟수(확인용) */
    pianoCounts: function () { return Object.assign({}, App.pianoCounts); },
    pianoPlan: function (kind, isLong, isTail) { return pianoPlan(kind, isLong, isTail); },
    pianoVoices: function (judge, type) { return pianoVoices(pianoPlan(judge, false, false), type || '', judge); },
    pianoFreq: pianoFreq,
    pianoChartCurrent: function (c) { return pianoChartCurrent(c); },
    playPianoNote: function (midi, judge, isLong, type, isTail) { return playPianoNote(midi, judge, isLong, type, isTail); },
    /* 관전 중계 노트 타임라인 변환(확인용) — 롱노트 끝 레인(endLane)까지 실려 가는지 검사 */
    relayArr: function (notes) { return buildNoteArr({ notes: notes || [] }); },
    relayNotes: function (arr) { return notesFromArr(arr || []); },
    watchNoteList: function () { return WATCH.notes ? JSON.parse(JSON.stringify(WATCH.notes)) : []; },
    /* 클라이맥스 두 손 동시치기 — 지금 플레이 중인 채보의 쌍 목록 */
    pairs: function () { return (App.P && App.P.chart) ? E.pairList(App.P.chart.notes) : []; },
    climax: function () { return (App.P && App.P.chart && App.P.chart.gen) ? (App.P.chart.gen.climax || null) : null; },
    geom: function () { return (App.renderer && App.renderer.geom) ? App.renderer.geom() : null; },
    landscape: function () {
      return root.RHYTHM_LAND ? root.RHYTHM_LAND.state() : { mode: 'land', rotated: false, W: innerWidth, H: innerHeight };
    },
    /* 화면 모드 — 홈에서 고른 모드가 저장되고, 회전해도 바뀌지 않는다 */
    mode: function () { return root.RHYTHM_LAND ? root.RHYTHM_LAND.mode() : 'land'; },
    setMode: applyMode,
    toLocal: function (x, y) {
      return root.RHYTHM_LAND ? root.RHYTHM_LAND.toLocal(x, y) : { x: x, y: y };
    },
    toScreen: function (x, y) {
      return root.RHYTHM_LAND ? root.RHYTHM_LAND.toScreen(x, y) : { x: x, y: y };
    },
    upgradeSong: function (songId) {
      var s = App.songs.filter(function (x) { return x.id === songId; })[0];
      return upgradeSong(s);
    },
    settings: function () { return App.settings; },
    playerNick: playerNick,
    setSetting: function (k, v) { App.settings[k] = v; saveSettings(); refreshSeBtn(); },
    se: function () {
      return {
        se: App.settings.se, volume: App.settings.volume,
        counts: Object.assign({}, App.seCounts),
        ctx: App.audioCtx ? App.audioCtx.state : null
      };
    },
    adminOpen: openAdmin,
    isAdmin: adminOK,
    adminLogin: adminLogin,
    autoGenerate: function (songId, density) {
      var song = App.songs.filter(function (s) { return s.id === songId; })[0];
      if (!song) return Promise.reject(new Error('no song'));
      return analyzeSong(song, null).then(function (A) {
        var n = makeChart(A, 1234, density || 1);
        App.tmpGen = { song: song, chart: n };
        return { bpm: A.bpm, phase: Math.round(A.phase * 1000) / 1000, onsets: A.onsets.length,
                 notes: n.notes.length, level: n.level, gen: n.gen };
      });
    },
    saveTmpGen: function () { return saveTmpGen(true); },
    analyzeFile: function (file) { uploadAudio(file); },
    /* 앨범 표지 */
    openCovers: openCovers,
    coverFind: function (songId, query) {
      var s = App.songs.filter(function (x) { return x.id === songId; })[0];
      return findCoverOne(s, query ? { query: query } : {});
    },
    coverBatch: function (opt) { return coverBatch(opt || {}); },
    coverRows: function () {
      return App.songs.filter(function (s) { return !s.builtin && !s.pub; }).map(function (s) {
        return {
          id: s.id, title: s.title, artist: s.artist, cover: !!s.cover,
          source: s.coverSource || '', locked: !!s.coverLocked, query: s.coverQuery || '',
          dataUrl: s.cover ? s.cover.slice(0, 23) : '', len: s.cover ? s.cover.length : 0
        };
      });
    },
    setBg: function (url) { applyBg(url, true); },
    /* ── 공개곡 (시험·확인용 포함) ── */
    publicSongs: function () {
      return (App.public || []).map(function (r) { return Object.assign({}, r); });
    },
    publicState: function () {
      return App.songs.filter(function (s) { return s.pub; }).map(function (s) {
        var c = s.charts[CHART];
        return {
          id: s.id, title: s.title, src: s.src, cover: s.cover, chartUrl: s.chartUrl,
          chart: !!c, notes: c ? c.notes.length : 0, level: c ? c.level : null,
          failed: !!s.pubChartFailed
        };
      });
    },
    pubId: function (songId) {
      var s = App.songs.filter(function (x) { return x.id === songId; })[0];
      return s ? pubIdOf(s) : 'pub-' + String(songId || '');
    },
    publicBuild: function (songId) {
      var s = App.songs.filter(function (x) { return x.id === songId; })[0];
      if (!s) return Promise.reject(new Error('no song'));
      return publicBundle(s).then(function (b) {
        var o = JSON.parse(b.json);
        return {
          name: b.name, size: b.size, tooBig: b.tooBig, id: b.id,
          format: o.format, version: o.version, song: o.song,
          chartNotes: o.chart ? o.chart.notes.length : 0, chartLevel: o.chart ? o.chart.level : null,
          coverMime: o.cover ? o.cover.mime : '', coverB64: o.cover ? o.cover.base64.length : 0,
          audioMime: o.audio.mime, audioB64: o.audio.base64.length
        };
      });
    },
    publicBuildJson: function (songId) {
      var s = App.songs.filter(function (x) { return x.id === songId; })[0];
      if (!s) return Promise.reject(new Error('no song'));
      return publicBundle(s).then(function (b) { return b.json; });
    },
    publicRetract: function (songId) {
      var s = App.songs.filter(function (x) { return x.id === songId; })[0];
      return { format: PUB_RETRACT, version: 1, id: s ? pubIdOf(s) : 'pub-' + String(songId || '') };
    },
    publicRegister: function (songId) {
      var s = App.songs.filter(function (x) { return x.id === songId; })[0];
      if (s) registerPublic(s);
    },
    publicRetractFile: function (songId) {
      var s = App.songs.filter(function (x) { return x.id === songId; })[0];
      if (s) retractPublic(s);
    },
    /* 📡 방 만들기 · 열린 방 목록 · 관전 초대 (확인용) */
    room: function () {
      var wl = roomWatcherList();
      return {
        on: ROOM.on, premade: ROOM.premade, code: ROOM.code, sid: ROOM.sid, watchers: wl.length,
        watcherList: wl.map(function (w) { return { id: w.id, nick: w.nick }; }),
        lobbyMode: LOBBY.mode, lobbyCount: Object.keys(LOBBY.rooms).length
      };
    },
    openRooms: function () { return openRoomList(); },
    createRoom: roomCreate, closeRoom: roomClose,
    inviteOpen: function () { openInviteModal(); return true; },
    /* 👀 관전 모드 — 송출(스트림) 상태·관전 상태(확인용) */
    stream: function () {
      return {
        on: STREAM.on, code: STREAM.code, nick: STREAM.nick, kind: STREAM.kind,
        premade: ROOM.on && ROOM.premade,
        connected: !!(STREAM.bus && STREAM.bus.clients && STREAM.bus.clients.some(function (c) { return c && c.ready; })),
        watchers: streamWatchCount(), frames: STREAM.frameN, seq: STREAM.seq,
        notes: STREAM.noteArr ? STREAM.noteArr.length : 0, last: STREAM.lastPkt ? JSON.parse(JSON.stringify(STREAM.lastPkt)) : null,
        result: STREAM.result ? JSON.parse(JSON.stringify(STREAM.result)) : null
      };
    },
    watch: function () {
      var notes = WATCH.chartNotes || WATCH.notes || [];
      return {
        on: WATCH.on, code: WATCH.code, connected: WATCH.connected, host: WATCH.hostName,
        meta: WATCH.meta ? JSON.parse(JSON.stringify(WATCH.meta)) : null,
        kind: WATCH.kind, songId: WATCH.songId, ready: WATCH.songReady, notes: notes.length,
        local: !!WATCH.chartNotes, audio: !!WATCH.audio, audioBlocked: !!WATCH.audioBlocked,
        tm: WATCH.tm, localTm: Math.round((WATCH.localTm || 0) * 1000) / 1000, targetTm: WATCH.targetTm || 0,
        hasTarget: !!WATCH.hasTarget, paused: !!WATCH.paused,
        audioRate: WATCH.audioRate || 1, playbackRate: WATCH.audio ? (WATCH.audio.playbackRate || 1) : 1,
        audioSeeks: WATCH.audioSeeks || 0, rateAdj: WATCH.rateAdj || 0,
        clockSyncs: WATCH.clockSyncs || 0, clockAdjust: WATCH.clockAdjust || 0,
        lastClockDiff: Math.round((WATCH.lastClockDiff || 0) * 1000) / 1000,
        lastAudioDiff: Math.round((WATCH.lastAudioDiff || 0) * 1000) / 1000,
        evPending: WATCH.evQ ? WATCH.evQ.length : 0, visNotes: WATCH.visN || 0,
        seen: WATCH.seen, watchers: watchWatcherCount(),
        bar: $('watchBar') && !$('watchBar').classList.contains('hidden'), barText: $('watchText') ? $('watchText').textContent : '',
        relay: $('watchRelay') && !$('watchRelay').classList.contains('hidden'), relayText: $('watchRelay') ? $('watchRelay').textContent : '',
        sound: $('watchSound') && !$('watchSound').classList.contains('hidden'),
        result: WATCH.res ? JSON.parse(JSON.stringify(WATCH.res)) : null, resultShown: WATCH.resultShown, frames: WATCH.frameN,
        evN: WATCH.evN || 0, skillN: WATCH.skCount || 0, playPending: !!WATCH.playPending,
        audioTime: WATCH.audio ? Math.round((WATCH.audio.currentTime || 0) * 100) / 100 : 0,
        audioPaused: WATCH.audio ? !!WATCH.audio.paused : true, audioDur: WATCH.audio ? (WATCH.audio.duration || 0) : 0,
        screen: App.screen
      };
    },
    /* 시험용 — 네트워크 프레임을 직접 먹이고(지터 시뮬레이션) 음원 드리프트 보정을 즉시 돌린다 */
    watchInject: function (d) { onWatchData(d); },
    watchDrift: function () { watchAudioDrift(); },
    enterWatch: enterWatch, leaveWatch: leaveWatch,
    /* 시험·화면 확인용 — 실제 플레이 없이 결과 화면 한 장을 그린다(기록은 건드리지 않음) */
    resultDemo: function (o) {
      o = o || {};
      var song = App.songs.filter(function (s) { return s.id === (o.song || 'ep1'); })[0] || App.songs[0] ||
        { id: 'demo', title: '데모 곡', artist: 'Odyssey-74', icon: '🎵', cover: '' };
      var c = o.counts || { perfect: 428, great: 62, good: 24, bad: 9, miss: 17 };
      var total = (c.perfect || 0) + (c.great || 0) + (c.good || 0) + (c.bad || 0) + (c.miss || 0);
      var acc = o.acc != null ? o.acc :
        ((c.perfect || 0) + (c.great || 0) * 0.7 + (c.good || 0) * 0.4 + (c.bad || 0) * 0.1) / Math.max(1, total);
      var score = o.score != null ? o.score : 987650;
      var res = {
        score: score, accuracy: acc, rank: o.rank || E.rankOf(score, acc, !!o.failed),
        maxCombo: o.maxCombo != null ? o.maxCombo : 386, counts: c, total: total,
        failed: !!o.failed, fullCombo: !!o.fullCombo, allPerfect: !!o.allPerfect
      };
      showResult({ song: song, chart: { level: o.level || 24 }, diff: CHART, mode: 'vocal', preview: true }, res, !!o.isNew);
      return { rank: res.rank, score: res.score, acc: res.accuracy, total: total };
    }
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})(typeof globalThis !== 'undefined' ? globalThis : this);
