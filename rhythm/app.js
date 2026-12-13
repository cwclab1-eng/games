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
  var E = root.RHYTHM_ENGINE, AN = root.RHYTHM_ANALYZER, ST = root.RHYTHM_STORE;
  var $ = function (id) { return document.getElementById(id); };
  var LANES = 12;
  /* 난이도 8단계 — 1 EASY → 8 OVERDRIVE */
  var DIFFS = ['EASY', 'BASIC', 'NORMAL', 'HARD', 'EXPERT', 'MASTER', 'INSANE', 'OVERDRIVE'];
  function diffLabel(d) { return (DIFFS.indexOf(String(d).toUpperCase()) + 1) + ' ' + String(d).toUpperCase(); }
  function diffNo(d) { return DIFFS.indexOf(String(d).toUpperCase()) + 1; }
  var ADMIN_HASH = '53dc2723fb7330433d99f6b934d4f2db1f1223d086975ed25885baf51eacf296';
  var LS_SET = 'rhythm.settings.v2';
  var LS_BEST = 'rhythm.best.v1';
  var LS_ADMIN = 'hanpan.rhythm.admin.v1';

  var DEF = { speed: 4.0, offset: 0, volume: 0.8, fail: true, autoSpeed: false, se: 0.7 };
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
    sel: { song: 0, diff: 'NORMAL' },
    settings: Object.assign({}, DEF),
    best: {},
    screen: 'home',
    P: null,
    renderer: null,
    admin: false,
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
  function setScreen(name) { App.screen = name; show('scr-' + name); }

  /* ── 설정 ─────────────────────────────────────────────────────────────── */
  function loadSettings() {
    var s = lsGet(LS_SET, null);
    if (s && typeof s === 'object') App.settings = Object.assign({}, DEF, s);
    App.best = lsGet(LS_BEST, {}) || {};
  }
  function saveSettings() { lsSet(LS_SET, App.settings); }
  function saveBest(key, rec) {
    var prev = App.best[key];
    var isNew = !prev || rec.score > prev.score;
    if (isNew) { App.best[key] = rec; lsSet(LS_BEST, App.best); }
    return isNew;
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
      DIFFS.forEach(function (d) {
        if (s.charts[d]) song.charts[d] = cloneChart(s.charts[d], song);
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
      notes: (c.notes || []).map(function (n) {
        var o = { t: n.t, lane: n.lane, w: n.w, type: n.type };
        if (n.to != null) o.to = n.to;
        if (n.curve) { o.curve = n.curve; o.endLane = n.endLane; }
        if (n.dir) o.dir = n.dir;
        return o;
      })
    };
    /* 불러온 채보의 겹친 노트 정리 — 롱 노트 곡선 경로까지 보고 빈 레인으로 비켜 준다.
       이미 저장된 내 음악 채보(IndexedDB)도 다시 분석하지 않고 그대로 깔끔해진다. */
    ch.notes = E.sanitizeNotes(ch.notes);
    ch.stats = E.chartStats(ch);
    return ch;
  }
  function cloneSongCharts(song) {
    var out = {};
    DIFFS.forEach(function (d) {
      if (song.charts[d]) out[d] = JSON.parse(JSON.stringify({
        notes: song.charts[d].notes, level: song.charts[d].level, bpm: song.charts[d].bpm,
        offset: song.charts[d].offset, duration: song.charts[d].duration, phase: song.charts[d].phase,
        gen: song.charts[d].gen, vocal: song.charts[d].vocal
      }));
    });
    return out;
  }

  function loadSongs() {
    App.songs = builtinSongs();
    return ST.allCharts().then(function (rows) {
      /* 저장된(수정·자동 생성) 채보를 덮어쓴다 */
      rows.forEach(function (r) { applySavedChart(r.songId, r.diff, r.chart); });
      return ST.allAudio();
    }).then(function (list) {
      list.sort(function (a, b) { return (a.addedAt || 0) - (b.addedAt || 0); });
      list.forEach(function (rec) { App.songs.push(uploadedSong(rec)); });
      /* 업로드 곡의 저장 채보 */
      return ST.allCharts();
    }).then(function (rows) {
      rows.forEach(function (r) { if (String(r.songId).indexOf('u_') === 0) applySavedChart(r.songId, r.diff, r.chart); });
      renderSongs();
      return ST.getBg();
    }).then(function (bg) {
      if (bg && bg.dataUrl) applyBg(bg.dataUrl, false);
      /* 예전 4단계로 저장된 내 음악은 보컬 중심 8단계로 다시 만든다 */
      scheduleUpgrades();
    }).catch(function (e) { console.warn(e); });
  }

  /* ── 8단계 자동 업그레이드 ───────────────────────────────────────────────
     기기에 예전 채보(4단계·gen.version < 4)로 저장된 내 음악·채보는
     · 5~8단계 채보가 없거나
     · 옛 분석기(gen.version < 4)로 만들어졌으면
     오디오에서 보컬 목소리 일치 8단계 채보를 다시 만들어 저장한다 → 바로 8단계 플레이.
     에디터로 직접 고친 채보(gen 없음)는 지키고, 자동 생성 채보만 바꾼다. */
  function needsUpgrade(song) {
    if (!song) return false;
    for (var i = 0; i < DIFFS.length; i++) if (!song.charts[DIFFS[i]]) return true;
    if (!song.builtin) {
      /* 옛 생성기(gen.version < 4)로 만든 채보가 있으면 보컬 목소리 일치 v4 로 다시 만든다.
         gen 이 아예 없는 채보는 에디터에서 직접 만든 것이라 건드리지 않는다. */
      return DIFFS.some(function (d) {
        var c = song.charts[d];
        return c && c.gen && !(c.gen.version >= 4);
      });
    }
    return false;
  }

  function upgradeSong(song) {
    if (!song || song.upgrading || song.upgraded) return Promise.resolve(false);
    song.upgrading = true;
    renderDiffRow(); renderSongs();
    toast('🎼 ' + song.title + ' — 보컬 목소리 8단계 채보를 만드는 중…', 2600);
    var jobs = [];
    return analyzeSong(song, null).then(function (A) {
      var charts = makeCharts(A, (Date.now() % 99991) + 17, 1);
      DIFFS.forEach(function (d) {
        var old = song.charts[d];
        /* 옛 생성기 채보만 새로 만든다 — 에디터에서 직접 만든 채보(gen 없음)·최신 채보는 지킨다 */
        if (old && !(old.gen && !(old.gen.version >= 4))) return;
        song.charts[d] = cloneChart(charts[d], song);
        jobs.push(ST.saveChart(song.id, d, charts[d]));
      });
      return Promise.all(jobs);
    }).then(function () {
      song.upgrading = false;
      song.upgraded = true;
      renderSongs();
      if (App.screen === 'admin') renderAdmin();
      toast('✅ ' + song.title + ' — 8단계 채보 준비 완료', 2200);
      return true;
    }).catch(function (e) {
      song.upgrading = false;
      console.warn('8단계 업그레이드 실패', e);
      renderDiffRow();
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
    var c = cloneChart(chart, song);
    c.diff = diff;
    /* gen 이 없는 채보만 에디터에서 직접 고친 것 — 자동 생성 채보는 '수정됨' 표시하지 않는다 */
    c.edited = !chart.gen;
    song.charts[diff] = c;
  }

  function uploadedSong(rec) {
    return {
      id: rec.id, title: rec.name.replace(/\.[^.]+$/, ''), artist: '내 음악',
      from: '기기에서 올림', src: null, blob: rec.blob, mime: rec.mime,
      theme: rec.theme || THEMES[3], icon: rec.icon || '🎧', cover: rec.cover || '',
      bpm: rec.bpm, phase: rec.phase || 0, duration: rec.duration,
      builtin: false, charts: {}, addedAt: rec.addedAt
    };
  }

  /* ── 곡 선택 화면 ─────────────────────────────────────────────────────── */
  function renderSongs() {
    var strip = $('songStrip');
    strip.innerHTML = App.songs.map(function (s, i) {
      var on = i === App.sel.song;
      return '<div class="scard' + (on ? ' on' : '') + '" data-i="' + i + '" style="--ca:' + s.theme.a + ';--cb:' + s.theme.b + '">' +
        '<div class="cover"' + (s.cover ? ' style="background-image:url(\'' + esc(s.cover) + '\')"' : '') + '>' +
        (s.cover ? '' : '<b>' + s.icon + '</b>') + '<span class="bpm">' + Math.round(s.bpm) + ' BPM</span></div>' +
        '<div class="meta"><div class="t">' + esc(s.title) + '</div><div class="s">' + esc(s.artist) + '</div>' +
        '<div class="b">' + DIFFS.map(function (d) {
          var b = App.best[s.id + '|' + d];
          return '<span class="rankchip ' + (b ? b.rank : '') + '" title="' + diffLabel(d) + '">' + diffNo(d) + (b ? ' ' + b.rank : '') + '</span>';
        }).join('') + '</div></div></div>';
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
    renderDiffRow();
    renderSongStat();
  }

  function currentSong() { return App.songs[App.sel.song] || null; }
  function currentChart() {
    var s = currentSong();
    return s ? (s.charts[App.sel.diff] || null) : null;
  }

  function renderDiffRow() {
    var song = currentSong();
    var row = $('diffRow');
    if (!row) return;
    /* 8단계 버튼 — 처음 한 번만 만들고 값만 갱신한다 */
    if (row.getAttribute('data-built') !== '8') {
      row.innerHTML = DIFFS.map(function (d) {
        return '<button class="dbtn" data-diff="' + d + '"><span class="n">' + diffLabel(d) + '</span>' +
          '<span class="lv">-</span><span class="best"></span></button>';
      }).join('');
      row.setAttribute('data-built', '8');
    }
    document.querySelectorAll('#diffRow .dbtn').forEach(function (b) {
      var d = b.getAttribute('data-diff');
      var c = song && song.charts[d];
      b.classList.toggle('on', d === App.sel.diff);
      b.querySelector('.lv').textContent = c ? (c.level || '-') : (song && song.upgrading ? '…' : '-');
      var best = song && App.best[song.id + '|' + d];
      b.querySelector('.best').textContent = best ? best.rank + ' ' + Math.round(best.acc * 1000) / 10 + '%' : (c ? '' : (song && song.upgrading ? '준비 중' : '없음'));
      b.style.opacity = c ? 1 : 0.45;
    });
  }
  function renderSongStat() {
    var song = currentSong(), c = currentChart();
    if (!song) { $('songStat').innerHTML = ''; return; }
    var best = App.best[song.id + '|' + App.sel.diff];
    var st = c ? E.chartStats(c) : null;
    $('songStat').innerHTML =
      '<span>🎼 <b>' + Math.round(song.bpm) + '</b> BPM</span>' +
      '<span>' + (song.builtin ? '수록곡' : '내 음악') + '</span>' +
      '<span>' + diffLabel(App.sel.diff) + '</span>' +
      (st ? '<span>노트 <b>' + st.total + '</b>개</span><span>롱 <b>' + st.long + '</b> · 플릭 <b>' + st.flick + '</b> · 크리티컬 <b>' + st.critical + '</b></span>' : '<span>이 난이도 채보 없음 — 관리자에서 생성</span>') +
      (best ? '<span>최고 <b>' + fmt(best.score) + '</b> (' + best.rank + ')</span>' : '');
    var speed = App.settings.speed;
    $('speedRange').value = speed; $('speedVal').textContent = speed.toFixed(1) + 'x';
    $('offsetRange').value = App.settings.offset; $('offsetVal').textContent = App.settings.offset + 'ms';
    var recs = $('songRecs');
    if (recs) {
      recs.innerHTML = DIFFS.map(function (d) {
        var c2 = song.charts[d];
        var b = App.best[song.id + '|' + d];
        return '<div class="rec' + (b ? '' : ' none') + '"><span class="rd">' + diffLabel(d) + '</span>' +
          '<span class="rr" style="color:' + (b && b.rank === 'F' ? '#ff9a9a' : '#ffe07a') + '">' + (b ? b.rank : '–') + '</span>' +
          '<span class="rs">' + (b ? fmt(b.score) : (c2 ? '기록 없음' : '채보 없음')) + '</span>' +
          '<span class="ra">' + (b ? (b.acc * 100).toFixed(1) + '%' : '') + '</span></div>';
      }).join('');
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

  function makeCharts(A, seed, density) {
    var all = AN.generateAll(A, { seed: seed, density: density });
    var out = {};
    DIFFS.forEach(function (d) {
      var c = all[d];
      c.duration = Math.round(A.duration * 1000) / 1000;
      c.bpm = A.bpm;
      c.phase = Math.round(A.phase * 1000) / 1000;
      c.difficulty = d;
      var n = E.normalizeChart(c);
      delete n.__normalized;
      n.bpm = A.bpm; n.phase = Math.round(A.phase * 1000) / 1000; n.duration = Math.round(A.duration * 1000) / 1000;
      n.level = E.estimateLevel(n, d);
      n.stats = E.chartStats(n);
      out[d] = n;
    });
    return out;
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
      '<p class="muted">음악을 풀어 박자를 찾고, 난이도 4종 채보를 만드는 중입니다.<br>곡 길이에 따라 5~20초 걸려요.</p>' +
      '<div class="progress"><i id="upBar"></i></div>' +
      '<p class="muted" id="upTxt" style="margin-top:8px">준비…</p>');
    var bar = card.querySelector('#upBar'), txt = card.querySelector('#upTxt');
    function prog(p, msg) {
      bar.style.width = Math.round(p * 100) + '%';
      if (msg) txt.textContent = msg;
    }
    audioContext();
    prog(0.03, '파일을 읽는 중…');
    file.arrayBuffer().then(function (buf) {
      prog(0.08, '오디오를 푸는 중…');
      return decodeToMono(buf, 22050);
    }).then(function (m) {
      prog(0.12, '스펙트럼 분석 중…');
      return AN.analyzeAsync(m.pcm, m.sr, {
        left: m.left || m.pcm, right: m.right || null,
        onProgress: function (p) { prog(0.12 + p * 0.66, '스펙트럼 분석 ' + Math.round(p * 100) + '%'); }
      }).then(function (A) { return { A: A, dur: m.duration }; });
    }).then(function (o) {
      prog(0.82, '채보를 만드는 중…');
      var id = 'u_' + Date.now().toString(36);
      var seed = (Date.now() % 99991) + 7;
      var charts = makeCharts(o.A, seed, 1);
      var rec = {
        id: id, name: name, mime: file.type || 'audio/mpeg', blob: file,
        duration: Math.round(o.dur * 1000) / 1000, bpm: o.A.bpm, phase: o.A.phase,
        theme: THEMES[3 + (App.songs.length % 2)], icon: ICONS[Math.floor(Math.random() * ICONS.length)],
        cover: '',
        addedAt: Date.now()
      };
      prog(0.94, '저장 중…');
      return ST.saveAudio(rec).then(function () {
        var ps = DIFFS.map(function (d) { return ST.saveChart(id, d, charts[d]); });
        return Promise.all(ps).then(function () {
          var song = uploadedSong(rec);
          DIFFS.forEach(function (d) { song.charts[d] = cloneChart(charts[d], song); });
          App.songs.push(song);
          App.sel.song = App.songs.length - 1;
          App.sel.diff = 'NORMAL';
          prog(1, '완료!');
          return song;
        });
      });
    }).then(function (song) {
      modalClose();
      renderSongs();
      toast('🎵 채보 준비 완료 — 바로 시작합니다', 1600);
      setTimeout(function () { startPlay(song, 'NORMAL'); }, 260);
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

  function startPlay(song, diff, opt) {
    opt = opt || {};
    song = song || currentSong();
    if (!song) { toast('곡을 먼저 골라 주세요'); return; }
    diff = String(diff || App.sel.diff).toUpperCase();
    var chart = opt.chart || song.charts[diff];
    if (!chart) { toast('이 난이도 채보가 없습니다 — 관리자 [자동 생성]을 써 보세요', 2600); return; }
    if (opt.chart) {
      chart = cloneChart(Object.assign({ duration: song.duration, bpm: song.bpm, phase: song.phase, level: chart.level || 1 }, chart), song);
      chart.difficulty = diff;
    }
    stopPlay(true);

    App.sel.song = App.songs.indexOf(song);
    App.sel.diff = diff;
    var look = speedToLookAhead(App.settings.speed);
    var P = {
      song: song, diff: diff, chart: chart,
      run: E.createRun(chart, { syncMs: App.settings.offset, fail: App.settings.fail, autoplay: !!opt.autoplay }),
      audio: null, url: null, preview: !!opt.preview, fromEditor: !!opt.fromEditor,
      paused: false, done: false, started: false, raf: 0,
      lookAhead: look, damage: 0, lastJudge: '', judgeT: 0,
      anchorT: 0, anchorP: 0, countdown: 0, pressed: {},
      pointers: {}, holdNote: null
    };
    P.chart = P.run.chart;
    P.chart.level = chart.level || 1;
    P.chart.phase = chart.phase || 0;
    P.chart.difficulty = diff;
    App.P = P;
    root.RHYTHM_APP.P = P;

    var R = App.renderer;
    R.setChart({ theme: song.theme, icon: song.icon, title: song.title, cover: song.cover || '' });
    R.clearFx();
    show('scr-play');
    App.screen = 'play';
    R.resize();
    $('hudTitle').textContent = song.title;
    $('hudDiff').textContent = diffLabel(diff) + ' · LV ' + (chart.level || 1);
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
    P.anchorT = 0; P.anchorP = performance.now() / 1000;
    P.raf = requestAnimationFrame(tick);
  }

  function clock(P) {
    var a = P.audio;
    if (!a) return 0;
    var t = a.currentTime || 0;
    var now = performance.now() / 1000;
    if (a.paused) return t;
    var est = P.anchorT + (now - P.anchorP);
    if (Math.abs(est - t) > 0.06) { P.anchorT = t; P.anchorP = now; return t; }
    return est;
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
      if (ev.judge === 'miss') {
        App.renderer.addMiss(ev.lane, w);
        P.damage = Math.min(1, P.damage + 0.55);
        sfx('miss', n ? n.type : '');
      } else {
        App.renderer.addHit(ev.lane, w, ev.judge);
        sfx(ev.judge, n ? n.type : '');
      }
      showJudge(ev.judge, !!ev.tail);
    } else if (ev.kind === 'fail') {
      P.damage = 1;
    }
  }

  function showJudge(j, tail) {    var el = $('hudJudge');
    var label = { perfect: 'PERFECT', great: 'GREAT', good: 'GOOD', bad: 'BAD', miss: 'MISS' }[j] || '';
    el.textContent = label + (tail ? ' ◆' : '');
    el.className = 'hud-judge on ' + j;
    clearTimeout(showJudge._t);
    showJudge._t = setTimeout(function () { el.classList.remove('on'); }, 220);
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

    if (type === 'critical' && j !== 'miss') {
      /* 크리티컬 — 밝은 종 차임 */
      seBeep(ctx, out, t, 1568, 0.26, 'sine', 0.20 * vol);
      seBeep(ctx, out, t, 2093, 0.20, 'sine', 0.12 * vol);
      seBeep(ctx, out, t + 0.004, 3136, 0.14, 'triangle', 0.06 * vol);
      seClick(ctx, out, t, 0.03, 0.09 * vol, 5200, 1.2);
    } else if (type === 'flick' && j !== 'miss') {
      /* 플릭 — 위로 솟는 스윕 */
      seBeep(ctx, out, t, 520, 0.14, 'sine', 0.15 * vol, 2600);
      seClick(ctx, out, t + 0.02, 0.08, 0.05 * vol, 3200, 0.7);
      if (j === 'perfect') seBeep(ctx, out, t + 0.05, 2637, 0.10, 'triangle', 0.045 * vol);
    } else if (j === 'perfect') {
      /* 맑고 경쾌한 타격음 */
      seBeep(ctx, out, t, 1318.5, 0.075, 'sine', 0.24 * vol);
      seBeep(ctx, out, t, 2637, 0.05, 'triangle', 0.07 * vol);
      seClick(ctx, out, t, 0.012, 0.10 * vol, 3000, 1.0);
    } else if (j === 'great') {
      seBeep(ctx, out, t, 1046.5, 0.07, 'sine', 0.20 * vol);
      seBeep(ctx, out, t, 2093, 0.045, 'triangle', 0.05 * vol);
    } else if (j === 'good') {
      seBeep(ctx, out, t, 784, 0.07, 'triangle', 0.15 * vol);
    } else if (j === 'bad') {
      seBeep(ctx, out, t, 220, 0.09, 'sawtooth', 0.09 * vol);
    } else if (j === 'miss') {
      seBeep(ctx, out, t, 120, 0.16, 'sawtooth', 0.08 * vol);
    } else if (j === 'tail') {
      seClick(ctx, out, t, 0.025, 0.05 * vol, 2600, 1.0);
    } else if (j === 'empty') {
      /* 빈 레인 — 가볍게 『톡』 */
      seClick(ctx, out, t, 0.03, 0.06 * vol, 1500, 1.1);
      seBeep(ctx, out, t, 320, 0.035, 'sine', 0.04 * vol);
    }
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
  /* 화면 좌표 → 게임(가로) 좌표.
     세로 뷰포트에서 #app 을 90도 돌린 경우(landscape.js)에도 정확히 역변환한다. */
  function pointOf(e) {
    var L = root.RHYTHM_LAND;
    if (L && L.state().rotated) return L.toLocal(e.clientX, e.clientY);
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
    var P = App.P;
    if (!P || !P.started || P.paused || P.done) return;
    if (P.autoplayRun) return;
    if (e.target.closest && (e.target.closest('#btnPause') || e.target.closest('.overlay'))) return;
    e.preventDefault();
    var pt = pointOf(e);
    var px = pt.x, py = pt.y;
    var laneF = laneFloatFromPoint(px, py);
    var lane = clamp(Math.floor(laneF), 0, LANES - 1);
    P.pressed[e.pointerId] = { lane: lane };
    var t = clock(P);
    /* 손가락 위치 보정 — 좌우 ±1레인 안의 가장 자연스러운 노트를 집는다 */
    var res = (E.hitAt ? E.hitAt(P.run, laneF, t, { fuzzy: 1.0 }) : E.hit(P.run, lane, t, {}));
    P.pointers[e.pointerId] = { lane: lane, laneF: laneF, t0: t, x: px, y: py, idx: res.hit ? res.idx : -1 };
    if (!res.hit) sfx('empty');
    for (var i = 0; i < P.run.events.length; i++) handleEvent(P, P.run.events[i]);
    P.run.events.length = 0;
    if (res.hit && res.type === 'long') P.holdNote = { id: e.pointerId, idx: res.idx };
  }

  /* 끌기(드래그) — 누른 채 옆으로 문지르면 눌린 레인이 따라간다(롱·플릭) */
  function onMove(e) {
    var P = App.P;
    if (!P || !P.pressed[e.pointerId]) return;
    var pt = pointOf(e);
    var lane = clamp(Math.floor(laneFloatFromPoint(pt.x, pt.y)), 0, LANES - 1);
    P.pressed[e.pointerId].lane = lane;
  }

  function onUp(e) {
    var P = App.P;
    if (!P) return;
    var p = P.pointers[e.pointerId];
    delete P.pointers[e.pointerId];
    if (P.pressed[e.pointerId]) delete P.pressed[e.pointerId];
    if (P.holdNote && P.holdNote.id === e.pointerId) {
      var idx = P.holdNote.idx;
      P.holdNote = null;
      var r = E.releaseLong(P.run, idx, clock(P));
      if (r) { showJudge(r.judge, true); sfx('tail', 'long'); }
    }
  }

  var KEYMAP = { a: 0, s: 1, d: 2, f: 3, g: 4, h: 5, j: 6, k: 7, l: 8, ';': 9, "'": 10, '\\': 11 };
  function onKeyDown(e) {
    if (App.screen !== 'play' || !App.P) return;
    if (e.key === 'Escape' || e.code === 'Space') { e.preventDefault(); togglePause(); return; }
    var lane = KEYMAP[String(e.key).toLowerCase()];
    if (lane == null || e.repeat) return;
    e.preventDefault();
    var P = App.P;
    P.pressed['k' + lane] = { lane: lane };
    var res = E.hit(P.run, lane, clock(P), {});
    if (!res.hit) sfx('empty');
    for (var i = 0; i < P.run.events.length; i++) handleEvent(P, P.run.events[i]);
    P.run.events.length = 0;
    if (res.hit && res.type === 'long') P.holdNote = { id: 'k' + lane, idx: res.idx };
  }
  function onKeyUp(e) {
    if (App.screen !== 'play' || !App.P) return;
    var lane = KEYMAP[String(e.key).toLowerCase()];
    if (lane == null) return;
    var P = App.P;
    delete P.pressed['k' + lane];
    if (P.holdNote && P.holdNote.id === 'k' + lane) {
      var idx = P.holdNote.idx;
      P.holdNote = null;
      var r = E.releaseLong(P.run, idx, clock(P));
      if (r) { showJudge(r.judge, true); sfx('tail', 'long'); }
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
    P.anchorT = P.audio.currentTime || 0;
    P.anchorP = performance.now() / 1000;
    lastFrame = 0;
    P.raf = requestAnimationFrame(tick);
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
    if (!silent) { $('pause').classList.add('hidden'); }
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
    var key = P.song.id + '|' + P.diff;
    var isNew = false;
    if (!P.preview) {
      isNew = saveBest(key, {
        score: res.score, acc: res.accuracy, rank: res.rank,
        combo: res.maxCombo, counts: res.counts, date: Date.now()
      });
    }
    showResult(P, res, isNew);
  }

  function showResult(P, res, isNew) {
    setScreen('result');
    $('resSong').textContent = P.song.title + ' · ' + P.song.artist;
    $('resDiff').textContent = diffLabel(P.diff) + ' · LV ' + (P.chart.level || 1);
    $('resRank').textContent = res.rank;
    $('resRank').classList.toggle('failed', res.failed);
    $('resNew').classList.toggle('hidden', !isNew);
    $('resScore').textContent = fmt(res.score);
    $('resAcc').textContent = (res.accuracy * 100).toFixed(2) + '%';
    $('resCombo').textContent = res.maxCombo;
    var c = res.counts;
    $('resCounts').innerHTML = [
      ['PERFECT', c.perfect, '#ffe07a'], ['GREAT', c.great, '#7ce7ff'], ['GOOD', c.good, '#9ff0c8'],
      ['BAD', c.bad, '#ffb3a0'], ['MISS', c.miss, '#ff9a9a']
    ].map(function (r) {
      return '<div><span>' + r[0] + '</span><b style="color:' + r[2] + '">' + r[1] + '</b></div>';
    }).join('');
    if (App.renderer) App.renderer.clearFx();
    App.lastResult = { song: P.song, diff: P.diff, res: res };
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
      var rows = DIFFS.map(function (d) {
        var c = s.charts[d];
        var st = c ? E.chartStats(c) : null;
        var best = App.best[s.id + '|' + d];
        return '<div class="chartrow">' +
          '<span class="nm">' + d + '</span>' +
          '<span class="ct">' + (c ? ('<b>' + st.total + '</b>개 · LV ' + (c.level || 1) + (c.edited ? ' · 수정됨' : '')) : '없음') +
          (best ? ' · 최고 ' + best.rank : '') + '</span>' +
          (c ? '<button class="mini" data-act="test" data-s="' + s.id + '" data-d="' + d + '">▶</button>' +
            '<button class="mini blue" data-act="edit" data-s="' + s.id + '" data-d="' + d + '">✏️</button>' +
            '<button class="mini" data-act="exp" data-s="' + s.id + '" data-d="' + d + '">⬇</button>' : '') +
          '<button class="mini gold" data-act="auto" data-s="' + s.id + '" data-d="' + d + '">♻</button>' +
          '</div>';
      }).join('');
      return '<div class="card2"><h3>' + (s.icon || '🎵') + ' ' + esc(s.title) +
        ' <span class="muted" style="font-weight:600">· ' + Math.round(s.bpm) + ' BPM · ' + (s.builtin ? '수록곡' : '내 음악') + '</span></h3>' +
        '<div class="muted" style="margin-bottom:6px">' + esc(s.artist) + ' — ' + esc(s.from || '') + '</div>' + rows + '</div>';
    }).join('');
    $('panelCharts').innerHTML = html || '<div class="muted">곡이 없습니다.</div>';
  }

  function renderPanelMine() {
    var list = App.songs.filter(function (s) { return !s.builtin; });
    var html = '<div class="card2"><h3>🎧 내 음악으로 플레이</h3>' +
      '<p class="muted">기기의 MP3·WAV 파일을 올리면 스펙트럼 분석 → 박자(BPM) 자동 추정 → 난이도 4종 채보 생성까지 한 번에 하고 바로 플레이합니다. 파일은 이 기기에만 저장됩니다.</p>' +
      '<div class="mrow"><button class="mini gold" id="btnMineAdd" style="padding:10px 14px">＋ 음악 올리기</button></div></div>' +
      (list.length ? list.map(function (s) {
        return '<div class="card2" style="display:flex;align-items:center;gap:10px">' +
          '<div style="flex:1;min-width:0"><b>' + esc(s.title) + '</b>' +
          '<div class="muted">' + Math.round(s.bpm) + ' BPM · ' + Math.round(s.duration) + '초 · ' +
          DIFFS.map(function (d) { return d + ' ' + (s.charts[d] ? s.charts[d].notes.length : '-'); }).join(' / ') + '</div></div>' +
          '<button class="mini" data-act="mine-del" data-s="' + s.id + '">삭제</button></div>';
      }).join('') : '<div class="muted">아직 올린 음악이 없습니다.</div>');
    $('panelMine').innerHTML = html;
    var add = $('btnMineAdd');
    if (add) add.addEventListener('click', pickAudio);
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
        DIFFS.forEach(function (d) {
          jobs.push(ST.delChart(s.id, d));
          if (App.builtin[s.id] && App.builtin[s.id][d]) {
            s.charts[d] = cloneChart(Object.assign({
              id: s.id, title: s.title, artist: s.artist, bpm: s.bpm, phase: s.phase, duration: s.duration, difficulty: d
            }, App.builtin[s.id][d]), s);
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
      DIFFS.forEach(function (d) { if (s.charts[d]) charts[d] = s.charts[d]; });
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
          DIFFS.forEach(function (d) {
            if (!s.charts || !s.charts[d]) return;
            var c = E.normalizeChart(Object.assign({}, s.charts[d], {
              id: song.id, title: song.title, artist: song.artist,
              bpm: s.charts[d].bpm || song.bpm, duration: s.charts[d].duration || song.duration,
              difficulty: d
            }));
            delete c.__normalized;
            c.level = E.estimateLevel(c, d);
            c.stats = E.chartStats(c);
            c.phase = s.charts[d].phase || song.phase || 0;
            song.charts[d] = cloneChart(c, song);
            jobs.push(ST.saveChart(song.id, d, c));
          });
        });
        Promise.all(jobs).then(function () { renderAdmin(); renderSongs(); toast('채보 ' + jobs.length + '개를 가져왔습니다'); });
      }).catch(function (e) { toast('JSON을 읽지 못했어요: ' + e.message, 2600); });
    };
    inp.click();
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
      var act = b.getAttribute('data-act'), sid = b.getAttribute('data-s'), d = b.getAttribute('data-d');
      var song = App.songs.filter(function (s) { return s.id === sid; })[0];
      if (!song) return;
      if (act === 'test') { startPlay(song, d, {}); }
      else if (act === 'edit') {
        if (!song.charts[d]) { toast('먼저 자동 생성으로 채보를 만드세요'); return; }
        root.RHYTHM_EDITOR.open(song, d, song.charts[d]);
      } else if (act === 'exp') {
        var c = song.charts[d];
        var blob = new Blob([JSON.stringify({ format: 'hanpan-rhythm-chart', version: 1, song: { id: song.id, title: song.title }, chart: c })], { type: 'application/json' });
        var a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = '한판리듬-' + song.title + '-' + d + '.json';
        a.click();
        setTimeout(function () { URL.revokeObjectURL(a.href); }, 3000);
      } else if (act === 'auto') {
        openAutoFor(song, d);
      }
    });
    $('panelMine').addEventListener('click', function (e) {
      var b = e.target.closest('button[data-act="mine-del"]');
      if (!b) return;
      var id = b.getAttribute('data-s');
      if (!confirm('이 음악과 채보를 지울까요?')) return;
      ST.delAudio(id).then(function () {
        return Promise.all(DIFFS.map(function (d) { return ST.delChart(id, d); }));
      }).then(function () {
        App.songs = App.songs.filter(function (s) { return s.id !== id; });
        if (App.sel.song >= App.songs.length) App.sel.song = 0;
        renderPanelMine(); renderSongs(); toast('삭제했습니다');
      });
    });
  }

  /* ── 자동 생성 화면 ───────────────────────────────────────────────────── */
  function renderPanelAuto() {
    var opts = App.songs.map(function (s, i) {
      return '<option value="' + i + '">' + esc(s.title) + (s.builtin ? '' : ' (내 음악)') + '</option>';
    }).join('');
    $('panelAuto').innerHTML =
      '<div class="card2"><h3>✨ 음악 맞춤 채보 자동 생성</h3>' +
      '<p class="muted">브라우저 안에서 음악을 직접 분석합니다(외부 전송 없음). 스펙트럼 플럭스로 소리 시작점을 찾고, BPM·박자를 추정해 난이도별 밀도·동시치기·롱·플릭을 배치합니다.</p>' +
      '<div class="field"><label>곡</label><select id="autoSong">' + opts + '</select></div>' +
      '<div class="field"><label>난이도</label><select id="autoDiff">' +
      '<option value="ALL">전체 4종</option>' + DIFFS.map(function (d) { return '<option value="' + d + '">' + d + '</option>'; }).join('') + '</select></div>' +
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
      runAutoGenerate(song, { diff: $('autoDiff').value, density: +dsel.value });
    });
  }

  function openAutoFor(song, diff) {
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
    if (diff) $('autoDiff').value = diff;
    runAutoGenerate(song, { diff: diff || 'ALL', density: 1 });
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
      var diff = opt.diff || 'ALL';
      var targets = diff === 'ALL' ? DIFFS : [diff];
      var seed = (Date.now() % 99991) + 11;
      var charts = {};
      targets.forEach(function (d) {
        var c = AN.generate(A, d, { seed: seed, density: opt.density || 1 });
        c.duration = Math.round(A.duration * 1000) / 1000;
        c.bpm = A.bpm; c.phase = Math.round(A.phase * 1000) / 1000; c.difficulty = d;
        var n = E.normalizeChart(c);
        delete n.__normalized;
        n.bpm = A.bpm; n.phase = Math.round(A.phase * 1000) / 1000;
        n.duration = Math.round(A.duration * 1000) / 1000;
        n.level = E.estimateLevel(n, d);
        n.stats = E.chartStats(n);
        charts[d] = n;
      });
      prog.style.width = '100%';
      msg.textContent = 'BPM ' + A.bpm + ' · ' + targets.map(function (d) { return d + ' ' + charts[d].notes.length; }).join(' · ');
      App.tmpGen = { song: song, charts: charts };
      res.innerHTML = '<div class="card2"><h3>생성 결과</h3>' +
        targets.map(function (d) {
          return '<div class="chartrow"><span class="nm">' + d + '</span><span class="ct"><b>' +
            charts[d].notes.length + '</b>개 · LV ' + charts[d].level + '</span></div>';
        }).join('') +
        '<div class="mrow"><button class="mini gold" id="btnGenSave">💾 저장</button>' +
        '<button class="mini blue" id="btnGenEdit">✏️ 에디터로 열기</button>' +
        '<button class="mini" id="btnGenTest">▶ 바로 해 보기</button></div></div>';
      $('btnGenSave').addEventListener('click', function () { saveTmpGen(true); });
      $('btnGenEdit').addEventListener('click', function () {
        var first = targets[0];
        saveTmpGen(false);
        root.RHYTHM_EDITOR.open(song, first, song.charts[first], { fromAdmin: true });
      });
      $('btnGenTest').addEventListener('click', function () {
        saveTmpGen(false);
        startPlay(song, targets[targets.length - 1] === 'EASY' ? 'EASY' : (targets[0] || 'NORMAL'));
      });
    }).catch(function (e) {
      console.error(e);
      msg.textContent = '분석 실패: ' + (e && e.message ? e.message : e);
    });
  }

  function saveTmpGen(showToast) {
    var g = App.tmpGen;
    if (!g) return Promise.resolve();
    var song = g.song, jobs = [];
    Object.keys(g.charts).forEach(function (d) {
      song.charts[d] = cloneChart(g.charts[d], song);
      jobs.push(ST.saveChart(song.id, d, g.charts[d]));
    });
    return Promise.all(jobs).then(function () {
      if (showToast) toast('채보 ' + jobs.length + '개를 저장했습니다');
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
      '<div class="card2" style="margin-top:8px"><h3>📱 폰</h3><p class="muted">두 손가락 멀티터치. 노트가 있는 가로 위치를 누르면 됩니다. 엄지가 편한 판정선 언저리나 그 아래를 눌러도 됩니다. 롱 노트는 끝까지 잡고, 플릭 노트는 눌러도 되고 옆으로 밀어도 됩니다.</p></div>' +
      '<div class="card2" style="margin-top:8px"><h3>⌨️ PC 키보드</h3><p class="muted">왼쪽부터 12레인 = <b>A S D F G H J K L ; \' \\</b><br>일시정지 = Space 또는 Esc</p></div>' +
      '<div class="card2" style="margin-top:8px"><h3>🎯 판정</h3><p class="muted">PERFECT · GREAT · GOOD · BAD · MISS. 크리티컬(금색)은 판정이 더 엄격하고 점수가 높습니다. 라이프가 0이 되면 실패합니다(설정에서 끌 수 있어요).</p></div>' +
      '<div class="card2" style="margin-top:8px"><h3>🔊 타격음</h3><p class="muted">일시정지 화면의 [🔊 타격음] 버튼이나 설정의 타격음 슬라이더로 켜고 끄고 볼륨을 바꿉니다.</p></div>' +
      '<div class="card2" style="margin-top:8px"><h3>🎧 내 음악</h3><p class="muted">MP3·WAV 를 올리면 자동으로 분석해 4난이도 채보를 만들고 바로 플레이합니다. 파일은 기기 밖으로 나가지 않습니다.</p></div>'
    );
  }

  /* ── 화면 연결 ────────────────────────────────────────────────────────── */
  function bind() {
    $('btnPlay').addEventListener('click', function () {
      audioContext();
      setScreen('songs'); renderSongs();
    });
    $('btnUpload').addEventListener('click', function () { audioContext(); pickAudio(); });
    if ($('btnSongsUpload')) $('btnSongsUpload').addEventListener('click', function () { audioContext(); pickAudio(); });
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
    document.querySelectorAll('#diffRow .dbtn').forEach(function (b) { b.remove(); });
    $('diffRow').addEventListener('click', function (e) {
      var b = e.target.closest('.dbtn');
      if (!b) return;
      App.sel.diff = b.getAttribute('data-diff');
      renderDiffRow(); renderSongStat();
    });
    $('speedRange').addEventListener('input', function () {
      App.settings.speed = +this.value; saveSettings();
      $('speedVal').textContent = App.settings.speed.toFixed(1) + 'x';
    });
    $('offsetRange').addEventListener('input', function () {
      App.settings.offset = +this.value; saveSettings();
      $('offsetVal').textContent = App.settings.offset + 'ms';
    });
    $('btnStart').addEventListener('click', function () { audioContext(); startPlay(); });
    $('btnPause').addEventListener('click', function (e) { e.preventDefault(); pausePlay(); });
    $('btnResume').addEventListener('click', resumePlay);
    $('btnRestart').addEventListener('click', function () {
      var P = App.P;
      $('pause').classList.add('hidden');
      var song = P ? P.song : currentSong(), diff = P ? P.diff : App.sel.diff;
      stopPlay(true);
      startPlay(song, diff, {});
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
      var lr = App.lastResult;
      if (!lr) { setScreen('songs'); return; }
      startPlay(lr.song, lr.diff, {});
    });
    $('btnToSongs').addEventListener('click', function () { setScreen('songs'); renderSongs(); });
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
    bindPfs();
    if (root.RHYTHM_LAND) root.RHYTHM_LAND.update();
    App.renderer = root.RHYTHM_RENDER.create($('playCv'));
    bind();
    root.RHYTHM_EDITOR.init();
    loadSongs().then(function () {
      var s0 = App.songs.filter(function (x) { return x.id === 'ep3'; })[0] || App.songs[0];
      setHomeCover(s0);
      setScreen('home');
    });
    /* 시험·외부 조작용 */
    App.ready = true;
  }

  App.refreshAdmin = function () { renderAdmin(); renderSongs(); };

  /* 시험용 공개 API */
  App.api = {
    songs: function () {
      return App.songs.map(function (s) {
        var lv = {}, nt = {};
        DIFFS.forEach(function (d) { if (s.charts[d]) { lv[d] = s.charts[d].level; nt[d] = s.charts[d].notes.length; } });
        return { id: s.id, title: s.title, bpm: s.bpm, builtin: s.builtin, charts: Object.keys(s.charts), levels: lv, notes: nt };
      });
    },
    select: function (songId, diff) {
      var i = App.songs.map(function (s) { return s.id; }).indexOf(songId);
      if (i >= 0) App.sel.song = i;
      if (diff) App.sel.diff = diff;
      renderSongs();
      return App.sel;
    },
    start: function (songId, diff, opt) {
      opt = opt || {};
      var song = opt.song || (songId ? App.songs.filter(function (s) { return s.id === songId; })[0] : currentSong());
      startPlay(song, diff, opt);
    },
    pause: pausePlay, resume: resumePlay,
    quit: function () { stopPlay(false); setScreen('songs'); renderSongs(); },
    state: function () {
      var P = App.P;
      if (!P) return { screen: App.screen, playing: false };
      return {
        screen: App.screen, playing: !!P.started, paused: !!P.paused, done: !!P.done,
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
    /* 손가락 보정 경로 그대로 — 레인 소수 좌표로 판정 */
    hitAt: function (laneFloat, fuzzy) {
      var P = App.P;
      if (!P) return null;
      var r = E.hitAt(P.run, laneFloat, clock(P), { fuzzy: fuzzy == null ? 1.0 : fuzzy });
      for (var i = 0; i < P.run.events.length; i++) handleEvent(P, P.run.events[i]);
      P.run.events.length = 0;
      return r;
    },
    diffs: function () { return DIFFS.slice(); },
    landscape: function () {
      return root.RHYTHM_LAND ? root.RHYTHM_LAND.state() : { rotated: false, W: innerWidth, H: innerHeight };
    },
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
    autoGenerate: function (songId, diff, density) {
      var song = App.songs.filter(function (s) { return s.id === songId; })[0];
      if (!song) return Promise.reject(new Error('no song'));
      return analyzeSong(song, null).then(function (A) {
        var targets = diff === 'ALL' ? DIFFS : [diff];
        var charts = {};
        targets.forEach(function (d) {
          var c = AN.generate(A, d, { seed: 1234, density: density || 1 });
          c.duration = A.duration; c.bpm = A.bpm; c.phase = A.phase; c.difficulty = d;
          var n = E.normalizeChart(c); delete n.__normalized;
          n.bpm = A.bpm; n.phase = A.phase; n.duration = A.duration;
          n.level = E.estimateLevel(n, d); n.stats = E.chartStats(n);
          charts[d] = n;
        });
        App.tmpGen = { song: song, charts: charts };
        return { bpm: A.bpm, onsets: A.onsets.length, charts: Object.keys(charts).map(function (d) { return { diff: d, notes: charts[d].notes.length, level: charts[d].level }; }) };
      });
    },
    saveTmpGen: function () { return saveTmpGen(true); },
    analyzeFile: function (file) { uploadAudio(file); },
    setBg: function (url) { applyBg(url, true); }
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})(typeof globalThis !== 'undefined' ? globalThis : this);
