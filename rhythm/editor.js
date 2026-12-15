/* =============================================================================
   한판 리듬 — 채보 에디터 (editor.js)
   -----------------------------------------------------------------------------
   타임라인(박자·마디 격자 + 오디오 파형) 위에서 노트를 직접 고친다.
     · 빈 곳 누르기 = 노트 추가, 노트 누르기 = 선택
     · 끌기 = 시각·레인 이동 / 롱 노트 오른쪽 끝 끌기 = 길이 조절
     · 종류(일반·롱·플릭·크리티컬)·폭(2~4칸) 바꾸기, 삭제, 되돌리기
     · BPM·오프셋 수정, 격자(1/1~1/16), 확대·축소
     · 재생(파형과 함께) / 테스트 플레이(게임 화면에서 바로) / 저장 / JSON
   ============================================================================= */
(function (root) {
  'use strict';
  var E = root.RHYTHM_ENGINE, ST = root.RHYTHM_STORE;
  var $ = function (id) { return document.getElementById(id); };
  var LANES = 12, CHART = 'SONG';
  var COL = {
    tap: ['#2fa6f0', '#8fe4ff'],
    long: ['#16c987', '#8dffd3'],
    flick: ['#e83c8c', '#ffa8cf'],
    critical: ['#e8b52a', '#fff2b8']
  };

  var Ed = {
    song: null, diff: 'NORMAL', chart: null, notes: [], sel: -1,
    tool: 'tap', width: 2, snap: 2,
    viewT: 0, pxPerSec: 110, rowH: 22,
    dur: 0, bpm: 120, phase: 0, offset: 0,
    audio: null, playing: false, playhead: 0, raf: 0,
    drag: null, undoStack: [], dirty: false,
    wave: null, waveLoading: false,
    cv: null, ctx: null, W: 0, H: 0, dpr: 1,
    fromAdmin: false, lastPlayhead: 0
  };
  root.RHYTHM_EDITOR = Ed;

  function clamp(v, a, b) { return v < a ? a : (v > b ? b : v); }
  function toast(m, ms) {
    var el = $('toast'); el.textContent = m; el.classList.add('on');
    clearTimeout(toast._t); toast._t = setTimeout(function () { el.classList.remove('on'); }, ms || 1700);
  }
  function beatLen() { return 60 / Math.max(30, Ed.bpm); }
  function snapStep() {
    if (!Ed.snap) return 0;
    return beatLen() / Ed.snap;
  }
  function snapTime(t) {
    var st = snapStep();
    if (!st) return Math.max(0, t);
    var base = Ed.phase || 0;
    return Math.max(0, base + Math.round((t - base) / st) * st);
  }
  function xOf(t) { return 8 + (t - Ed.viewT) * Ed.pxPerSec; }
  function tOf(x) { return Ed.viewT + (x - 8) / Ed.pxPerSec; }
  function lanesTop() { return 26 + 42; }
  function rowH() { return Math.max(12, (Ed.H - lanesTop() - 6) / LANES); }
  function laneOfY(y) { return clamp(Math.floor((y - lanesTop()) / rowH()), 0, LANES - 1); }
  function timeMax() { return Ed.dur || (Ed.chart && Ed.chart.duration) || 180; }

  /* ── 그리기 ─────────────────────────────────────────────────────────── */
  function resize() {
    var cv = Ed.cv; if (!cv) return;
    var wrap = cv.parentElement;
    var w = wrap.clientWidth, h = wrap.clientHeight;
    var dpr = Math.min(2, window.devicePixelRatio || 1);
    Ed.W = w; Ed.H = h; Ed.dpr = dpr;
    cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
    Ed.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    draw();
  }

  function draw() {
    var ctx = Ed.ctx; if (!ctx) return;
    var W = Ed.W, H = Ed.H;
    ctx.fillStyle = '#05070f';
    ctx.fillRect(0, 0, W, H);
    var top = lanesTop(), rh = rowH();

    /* 레인 줄무늬 */
    for (var i = 0; i < LANES; i++) {
      ctx.fillStyle = i % 2 ? 'rgba(255,255,255,.025)' : 'rgba(255,255,255,.06)';
      ctx.fillRect(0, top + i * rh, W, rh);
    }
    /* 격자 — 스냅 단위 */
    var beat = beatLen();
    var step = snapStep() || beat;
    var t0 = Ed.viewT, t1 = Ed.viewT + (W - 16) / Ed.pxPerSec;
    var base = Ed.phase || 0;
    var k0 = Math.floor((t0 - base) / step), k1 = Math.ceil((t1 - base) / step);
    ctx.lineWidth = 1;
    for (var k = k0; k <= k1; k++) {
      var t = base + k * step;
      if (t < 0) continue;
      var x = xOf(t);
      var beatPos = (t - base) / beat;
      var isBar = Math.abs(beatPos - Math.round(beatPos / 4) * 4) < 1e-6;
      var isBeat = Math.abs(beatPos - Math.round(beatPos)) < 1e-6;
      ctx.strokeStyle = isBar ? 'rgba(150,200,255,.35)' : isBeat ? 'rgba(150,200,255,.16)' : 'rgba(150,200,255,.07)';
      ctx.beginPath(); ctx.moveTo(Math.round(x) + .5, isBar ? 0 : top - (isBeat ? 8 : 4)); ctx.lineTo(Math.round(x) + .5, H); ctx.stroke();
      if (isBar) {
        var barNo = Math.round(beatPos / 4) + 1;
        ctx.fillStyle = 'rgba(190,220,255,.6)';
        ctx.font = '9px system-ui,sans-serif';
        ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
        ctx.fillText(String(barNo), x + 3, 12);
      }
    }
    /* 마디 위 경계 */
    ctx.strokeStyle = 'rgba(255,255,255,.08)';
    ctx.beginPath(); ctx.moveTo(0, top - .5); ctx.lineTo(W, top - .5); ctx.stroke();

    /* 파형 */
    drawWave(ctx, W, top);

    /* 노트 */
    for (var n = 0; n < Ed.notes.length; n++) drawNote(ctx, Ed.notes[n], n === Ed.sel);

    /* 재생 머리 */
    var px = xOf(Ed.playhead);
    if (px >= 0 && px <= W) {
      ctx.strokeStyle = 'rgba(255,210,87,.9)';
      ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.moveTo(px, 0); ctx.lineTo(px, H); ctx.stroke();
      ctx.fillStyle = 'rgba(255,210,87,.95)';
      ctx.beginPath(); ctx.moveTo(px - 5, 0); ctx.lineTo(px + 5, 0); ctx.lineTo(px, 8); ctx.closePath(); ctx.fill();
    }
    /* 현재 시각 — 타임라인 위 */
    ctx.fillStyle = 'rgba(190,215,245,.85)';
    ctx.font = 'bold 10px system-ui,sans-serif';
    ctx.textAlign = 'right'; ctx.textBaseline = 'middle';
    ctx.fillText(fmtTime(Ed.playhead) + ' / ' + fmtTime(timeMax()) +
      '   마디 ' + (Math.floor((Ed.playhead - (Ed.phase || 0)) / (beatLen() * 4)) + 1), W - 8, 12);

    /* 레인 번호 */
    ctx.fillStyle = 'rgba(160,180,210,.55)';
    ctx.font = '9px system-ui,sans-serif';
    ctx.textAlign = 'left'; ctx.textBaseline = 'top';
    for (i = 0; i < LANES; i++) {
      ctx.fillText(String(i + 1), 2, top + i * rh + 2);
    }
    /* 안내 */
    if (!Ed.notes.length) {
      ctx.fillStyle = 'rgba(200,215,240,.5)';
      ctx.font = '12px system-ui,sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText('빈 곳을 누르면 노트가 생깁니다 · 롱은 끌어서 길이를 늘리세요', W / 2, top + rh * 6);
    }
  }

  function drawWave(ctx, W, top) {
    var y0 = 26, h = 42;
    ctx.fillStyle = 'rgba(90,209,255,.05)';
    ctx.fillRect(0, y0, W, h);
    if (Ed.waveLoading) {
      ctx.fillStyle = 'rgba(160,190,225,.5)';
      ctx.font = '10px system-ui,sans-serif'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText('파형 불러오는 중…', W / 2, y0 + h / 2);
      return;
    }
    if (!Ed.wave || !Ed.wave.length) return;
    var buckets = Ed.wave, total = timeMax();
    ctx.strokeStyle = 'rgba(120,220,255,.78)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (var x = 0; x < W; x += 1) {
      var t = Ed.viewT + (x - 8) / Ed.pxPerSec;
      if (t < 0 || t > total) continue;
      var idx = Math.floor(t / total * buckets.length);
      var v = buckets[idx] || 0;
      var hh = Math.max(1, v * h * 0.92);
      ctx.moveTo(x + .5, y0 + (h - hh) / 2);
      ctx.lineTo(x + .5, y0 + (h + hh) / 2);
    }
    ctx.stroke();
    /* 중앙선 */
    ctx.strokeStyle = 'rgba(120,220,255,.22)';
    ctx.beginPath(); ctx.moveTo(0, y0 + h / 2); ctx.lineTo(W, y0 + h / 2); ctx.stroke();
    /* 재생 위치 */
    var px = xOf(Ed.playhead);
    if (px >= 0 && px <= W) {
      ctx.strokeStyle = 'rgba(255,210,87,.8)';
      ctx.beginPath(); ctx.moveTo(px, y0); ctx.lineTo(px, y0 + h); ctx.stroke();
    }
  }

  function noteRect(n) {
    var rh = rowH(), top = lanesTop();
    var h = Math.min(n.w * rh - 4, 46);
    var y = top + n.lane * rh + (n.w * rh - h) / 2;
    var wpx = n.type === 'long' ? Math.max(16, (n.to - n.t) * Ed.pxPerSec) : Math.max(16, Math.min(24, Ed.pxPerSec * 0.09));
    return { x: xOf(n.t), y: y, w: wpx, h: h, rh: rh, top: top };
  }

  function drawNote(ctx, n, sel) {
    var r0 = noteRect(n);
    var x = r0.x, y = r0.y, h = r0.h, wpx = r0.w;
    if (x + wpx < -20 || x > Ed.W + 20) return;
    var col = COL[n.type] || COL.tap;
    ctx.save();
    var g = ctx.createLinearGradient(x, y, x, y + h);
    g.addColorStop(0, col[1]); g.addColorStop(.35, col[0]); g.addColorStop(1, col[0]);
    ctx.fillStyle = g;
    var r = Math.min(7, h / 2);
    roundRect(ctx, x, y, Math.max(6, wpx), h, r);
    ctx.fill();
    if (sel) {
      ctx.strokeStyle = '#fff'; ctx.lineWidth = 2;
      roundRect(ctx, x - 1, y - 1, Math.max(6, wpx) + 2, h + 2, r + 1);
      ctx.stroke();
      ctx.fillStyle = '#fff';
      ctx.fillRect(x + Math.max(6, wpx) - 3, y + h / 2 - 6, 3, 12);
    } else {
      ctx.strokeStyle = 'rgba(0,0,0,.35)'; ctx.lineWidth = 1;
      roundRect(ctx, x, y, Math.max(6, wpx), h, r);
      ctx.stroke();
    }
    /* 종류 표식 */
    ctx.fillStyle = 'rgba(0,20,30,.75)';
    ctx.font = 'bold ' + Math.min(11, h * 0.7) + 'px system-ui,sans-serif';
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    if (n.type === 'flick') ctx.fillText(n.dir === 'left' ? '◀' : '▶', x + Math.max(6, wpx) / 2, y + h / 2);
    else if (n.type === 'critical') ctx.fillText('★', x + Math.max(6, wpx) / 2, y + h / 2);
    else if (n.type === 'long') {
      ctx.fillStyle = 'rgba(0,60,40,.7)';
      ctx.fillText('▬', x + Math.max(6, wpx) / 2, y + h / 2);
    }
    ctx.restore();
  }

  function fmtTime(t) {
    t = Math.max(0, t || 0);
    var m = Math.floor(t / 60), s2 = Math.floor(t % 60), cs = Math.floor((t % 1) * 100);
    return m + ':' + (s2 < 10 ? '0' : '') + s2 + '.' + (cs < 10 ? '0' : '') + cs;
  }

  function roundRect(ctx, x, y, w, h, r) {
    r = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  /* ── 열기/닫기 ──────────────────────────────────────────────────────── */
  Ed.open = function (song, diff, chart, opt) {
    opt = opt || {};
    if (Ed.audio) { try { Ed.audio.pause(); } catch (e) { } Ed.audio = null; }
    Ed.song = song; Ed.diff = CHART;
    Ed.fromAdmin = !!opt.fromAdmin;
    var c = JSON.parse(JSON.stringify(chart || {}));
    c.notes = (c.notes || []).map(function (n) {
      var o = { t: n.t, lane: n.lane, w: n.w, type: n.type };
      if (n.to != null) o.to = n.to;
      if (n.curve) { o.curve = n.curve; o.endLane = n.endLane; }
      if (n.dir) o.dir = n.dir;
      if (n.pair != null) o.pair = n.pair;
      return o;
    });
    Ed.chart = c;
    Ed.notes = c.notes;
    Ed.sel = -1; Ed.undoStack = []; Ed.dirty = false;
    Ed.dur = c.duration || song.duration || 180;
    Ed.bpm = c.bpm || song.bpm || 120;
    Ed.phase = c.phase || song.phase || 0;
    Ed.offset = c.offset || 0;
    Ed.viewT = 0; Ed.playhead = 0;
    Ed.pxPerSec = Ed.W ? Math.max(55, Math.min(180, (Ed.W - 20) / 6.4)) : 70;
    $('edTitle').textContent = song.title + ' · 보컬 채보';
    $('edSub').textContent = '노트 ' + Ed.notes.length + '개 · BPM ' + Ed.bpm + ' · LV ' + (c.level || 1);
    $('edBpm').value = Math.round(Ed.bpm * 10) / 10;
    $('edOffset').value = Math.round(Ed.offset);
    document.querySelectorAll('.ed-line .tbtn[data-type]').forEach(function (b) {
      b.classList.toggle('on', b.getAttribute('data-type') === Ed.tool);
    });
    document.querySelectorAll('.ed-line .tbtn[data-w]').forEach(function (b) {
      b.classList.toggle('on', +b.getAttribute('data-w') === Ed.width);
    });
    ['scr-home', 'scr-songs', 'scr-play', 'scr-result', 'scr-admin', 'scr-editor'].forEach(function (s) {
      $(s).classList.toggle('hidden', s !== 'scr-editor');
    });
    root.RHYTHM_APP.screen = 'editor';
    resize();
    loadWave();
  };

  Ed.reopen = function () {
    if (!Ed.song) return;
    ['scr-home', 'scr-songs', 'scr-play', 'scr-result', 'scr-admin', 'scr-editor'].forEach(function (s) {
      $(s).classList.toggle('hidden', s !== 'scr-editor');
    });
    root.RHYTHM_APP.screen = 'editor';
    resize(); draw();
  };

  Ed.close = function () {
    Ed.stop();
    ['scr-home', 'scr-songs', 'scr-play', 'scr-result', 'scr-admin', 'scr-editor'].forEach(function (s) {
      $(s).classList.toggle('hidden', s !== 'scr-admin');
    });
    root.RHYTHM_APP.screen = 'admin';
    if (root.RHYTHM_APP.refreshAdmin) root.RHYTHM_APP.refreshAdmin();
  };

  function loadWave() {
    Ed.wave = null; Ed.waveLoading = true;
    var song = Ed.song;
    var bufP = song.blob ? song.blob.arrayBuffer() : fetch(song.src).then(function (r) { return r.arrayBuffer(); });
    bufP.then(function (buf) {
      var C = root.AudioContext || root.webkitAudioContext;
      if (!C) throw new Error('no audio');
      var ctx = root.RHYTHM_APP.audioCtx || (root.RHYTHM_APP.audioCtx = new C());
      return ctx.decodeAudioData(buf.slice(0));
    }).then(function (ab) {
      var n = ab.length, ch = ab.numberOfChannels;
      var buckets = 1600, out = new Float32Array(buckets);
      var per = Math.floor(n / buckets) || 1;
      var d0 = ab.getChannelData(0);
      var d1 = ch > 1 ? ab.getChannelData(1) : null;
      for (var b = 0; b < buckets; b++) {
        var s = b * per, max = 0;
        for (var i = s; i < s + per && i < n; i += 3) {
          var v = Math.abs(d1 ? (d0[i] + d1[i]) / 2 : d0[i]);
          if (v > max) max = v;
        }
        out[b] = Math.min(1, max * 1.6);
      }
      Ed.wave = out; Ed.waveLoading = false;
      if (!Ed.dur || Ed.dur < 1) Ed.dur = ab.duration;
      draw();
    }).catch(function () { Ed.waveLoading = false; draw(); });
  }

  /* ── 재생 ───────────────────────────────────────────────────────────── */
  Ed.play = function (from) {
    if (!Ed.song) return;
    Ed.stop();
    var a = new Audio();
    a.volume = (root.RHYTHM_APP.settings && root.RHYTHM_APP.settings.volume) || 0.8;
    if (Ed.song.blob) a.src = URL.createObjectURL(Ed.song.blob);
    else a.src = Ed.song.src;
    a.currentTime = clamp(from == null ? Ed.playhead : from, 0, timeMax());
    Ed.audio = a;
    Ed.playing = true;
    $('edPlay').textContent = '⏸ 정지';
    var pr = a.play();
    if (pr && pr.catch) pr.catch(function () { toast('재생할 수 없습니다'); Ed.stop(); });
    var anchor = performance.now() / 1000, base = a.currentTime;
    function tick() {
      if (!Ed.playing || !Ed.audio) return;
      var t = Ed.audio.currentTime != null ? Ed.audio.currentTime : base + (performance.now() / 1000 - anchor);
      Ed.playhead = t;
      if (Ed.audio.paused && Ed.playing && t >= timeMax() - 0.05) { Ed.stop(); return; }
      var right = Ed.viewT + (Ed.W - 30) / Ed.pxPerSec;
      if (t > right) Ed.viewT = Math.max(0, t - (Ed.W - 30) / Ed.pxPerSec * 0.25);
      draw();
      Ed.raf = requestAnimationFrame(tick);
    }
    Ed.raf = requestAnimationFrame(tick);
  };

  Ed.stop = function () {
    Ed.playing = false;
    if (Ed.raf) cancelAnimationFrame(Ed.raf);
    Ed.raf = 0;
    if (Ed.audio) {
      try { Ed.audio.pause(); } catch (e) { }
      if (Ed.audio.src.indexOf('blob:') === 0) { try { URL.revokeObjectURL(Ed.audio.src); } catch (e) { } }
      Ed.audio = null;
    }
    var b = $('edPlay');
    if (b) b.textContent = '▶ 재생';
  };

  /* ── 편집 동작 ──────────────────────────────────────────────────────── */
  function snapshot() {
    Ed.undoStack.push(JSON.stringify(Ed.notes));
    if (Ed.undoStack.length > 40) Ed.undoStack.shift();
  }
  function undo() {
    if (!Ed.undoStack.length) { toast('되돌릴 것이 없습니다'); return; }
    Ed.notes = JSON.parse(Ed.undoStack.pop());
    Ed.chart.notes = Ed.notes;
    Ed.sel = -1;
    changed();
  }
  function changed() {
    Ed.dirty = true;
    Ed.chart.notes = Ed.notes;
    $('edSub').textContent = '노트 ' + Ed.notes.length + '개 · BPM ' + Ed.bpm + ' · 저장 전';
    draw();
  }

  function addNote(t, lane) {
    var w = Ed.width;
    var n = { t: Math.round(t * 1000) / 1000, lane: clamp(lane, 0, LANES - w), w: w, type: Ed.tool };
    if (n.type === 'long') {
      var beat = beatLen();
      n.to = n.t + Math.max(beat / 2, 0.4);
      n.curve = 0; n.endLane = n.lane;
    }
    if (n.type === 'flick') n.dir = 'right';
    snapshot();
    Ed.notes.push(n);
    sortNotes();
    Ed.sel = Ed.notes.indexOf(n);
    changed();
    return n;
  }

  function sortNotes() {
    Ed.notes.sort(function (a, b) { return a.t - b.t || a.lane - b.lane; });
    Ed.notes.forEach(function (n, i) { n._i = i; });
  }

  function noteAt(t, lane) {
    var best = -1, bestD = 1e9;
    for (var i = 0; i < Ed.notes.length; i++) {
      var n = Ed.notes[i];
      var dt = Math.abs(n.t - t);
      if (dt * Ed.pxPerSec > 10) continue;
      if (lane < n.lane || lane >= n.lane + n.w) continue;
      if (dt < bestD) { bestD = dt; best = i; }
    }
    return best;
  }

  function deleteSel() {
    if (Ed.sel < 0) { toast('노트를 먼저 고르세요'); return; }
    snapshot();
    Ed.notes.splice(Ed.sel, 1);
    Ed.sel = -1;
    changed();
  }

  function setType(type) {
    Ed.tool = type;
    document.querySelectorAll('.ed-line .tbtn[data-type]').forEach(function (b) {
      b.classList.toggle('on', b.getAttribute('data-type') === type);
    });
    if (Ed.sel >= 0) {
      snapshot();
      var n = Ed.notes[Ed.sel];
      n.type = type;
      if (type === 'long' && !(n.to > n.t)) {
        n.to = n.t + Math.max(beatLen() / 2, 0.4);
        n.curve = 0; n.endLane = n.lane;
      }
      if (type === 'flick') n.dir = n.dir || 'right';
      if (type !== 'long') { delete n.to; delete n.curve; delete n.endLane; }
      changed();
    }
  }

  function setWidth(w) {
    Ed.width = w;
    document.querySelectorAll('.ed-line .tbtn[data-w]').forEach(function (b) {
      b.classList.toggle('on', +b.getAttribute('data-w') === w);
    });
    if (Ed.sel >= 0) {
      snapshot();
      var n = Ed.notes[Ed.sel];
      n.w = w;
      n.lane = clamp(n.lane, 0, LANES - w);
      n.endLane = clamp(n.lane + Math.round(n.curve || 0), 0, LANES - w);
      n.curve = n.endLane - n.lane;
      changed();
    }
  }

  /* ── 입력 ───────────────────────────────────────────────────────────── */
  function pointerPos(e) {
    var L = root.RHYTHM_LAND;
    if (L && L.toLocal) return L.toLocal(e.clientX, e.clientY);
    var r = Ed.cv.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  }

  function onDown(e) {
    if (!Ed.cv) return;
    e.preventDefault();
    Ed.cv.setPointerCapture && Ed.cv.setPointerCapture(e.pointerId);
    var p = pointerPos(e);
    if (p.y < 26) {                        /* 눈금 — 이동 */
      Ed.viewT = clamp(tOf(p.x), 0, Math.max(0, timeMax() - 1));
      Ed.playhead = Math.max(0, tOf(p.x));
      draw();
      return;
    }
    if (p.y < lanesTop()) {                 /* 파형 — 재생 위치 */
      Ed.playhead = clamp(tOf(p.x), 0, timeMax());
      if (Ed.audio) { try { Ed.audio.currentTime = Ed.playhead; } catch (err) { } }
      draw();
      return;
    }
    var lane = laneOfY(p.y);
    var t = snapTime(Math.max(0, tOf(p.x)));
    var hit = noteAt(tOf(p.x), lane);
    if (hit >= 0) {
      Ed.sel = hit;
      var n = Ed.notes[hit];
      var r0 = noteRect(n);
      var nearEnd = n.type === 'long' && xOf(n.to) - p.x < 14;
      var nearBottom = p.y > r0.y + r0.h - 9;
      Ed.drag = {
        mode: nearEnd ? 'end' : (nearBottom ? 'width' : 'move'), i: hit,
        x0: p.x, y0: p.y, t0: n.t, lane0: n.lane, to0: n.to || 0, w0: n.w,
        snap: Ed.undoStack.length
      };
      snapshot();
      draw();
    } else {
      var nn = addNote(t, lane);
      Ed.drag = { mode: 'move', i: Ed.notes.indexOf(nn), x0: p.x, y0: p.y, t0: nn.t, lane0: nn.lane, to0: nn.to || 0, snap: Ed.undoStack.length };
      draw();
    }
  }

  function onMove(e) {
    if (!Ed.drag || !Ed.cv) return;
    e.preventDefault();
    var p = pointerPos(e);
    var n = Ed.notes[Ed.drag.i];
    if (!n) return;
    if (Ed.drag.mode === 'move') {
      var dt = (p.x - Ed.drag.x0) / Ed.pxPerSec;
      var t = snapTime(Math.max(0, Ed.drag.t0 + dt));
      n.t = Math.round(t * 1000) / 1000;
      var dl = Math.round((p.y - Ed.drag.y0) / rowH());
      n.lane = clamp(Ed.drag.lane0 + dl, 0, LANES - n.w);
      if (n.type === 'long') {
        var len = Ed.drag.to0 - Ed.drag.t0;
        n.to = Math.round((n.t + Math.max(0.1, len)) * 1000) / 1000;
        n.endLane = clamp(n.lane + Math.round(n.curve || 0), 0, LANES - n.w);
        n.curve = n.endLane - n.lane;
      }
    } else if (Ed.drag.mode === 'end') {
      var te = snapTime(Math.max(n.t + 0.1, tOf(p.x)));
      n.to = Math.round(te * 1000) / 1000;
    } else if (Ed.drag.mode === 'width') {
      var dw = Math.round((p.y - Ed.drag.y0) / rowH());
      n.w = clamp((Ed.drag.w0 || 2) + dw, 2, 4);
      n.lane = clamp(n.lane, 0, LANES - n.w);
      if (n.type === 'long') {
        n.endLane = clamp(n.lane + Math.round(n.curve || 0), 0, LANES - n.w);
        n.curve = n.endLane - n.lane;
      }
    }
    Ed.dirty = true;
    draw();
  }

  function onUp(e) {
    if (!Ed.drag) return;
    Ed.drag = null;
    sortNotes();
    Ed.chart.notes = Ed.notes;
    $('edSub').textContent = '노트 ' + Ed.notes.length + '개 · BPM ' + Ed.bpm + ' · 저장 전';
    draw();
  }

  function onWheel(e) {
    if (!Ed.cv) return;
    e.preventDefault();
    if (e.ctrlKey || e.metaKey) {
      Ed.pxPerSec = clamp(Ed.pxPerSec * (e.deltaY > 0 ? 0.9 : 1.1), 30, 600);
    } else {
      Ed.viewT = clamp(Ed.viewT + (e.deltaY || e.deltaX) / Ed.pxPerSec * 0.8, 0, Math.max(0, timeMax() - 1));
    }
    draw();
  }

  /* ── 저장·내보내기 ──────────────────────────────────────────────────── */
  function buildChart() {
    var c = {
      id: Ed.song.id, title: Ed.song.title, artist: Ed.song.artist,
      bpm: Ed.bpm, offset: Ed.offset, duration: Ed.dur, phase: Ed.phase,
      difficulty: CHART, level: Ed.chart.level || 1,
      notes: Ed.notes.map(function (n) {
        var o = { t: n.t, lane: n.lane, w: n.w, type: n.type };
        if (n.to != null) o.to = n.to;
        if (n.curve) { o.curve = n.curve; o.endLane = n.endLane; }
        if (n.dir) o.dir = n.dir;
        if (n.pair != null) o.pair = n.pair;      /* 클라이맥스 두 손 동시치기 쌍 */
        return o;
      })
    };
    var norm = E.normalizeChart(c);
    delete norm.__normalized;
    norm.bpm = Ed.bpm; norm.phase = Ed.phase; norm.duration = Ed.dur; norm.offset = Ed.offset;
    norm.difficulty = CHART;
    norm.level = E.estimateLevel(norm, { bpm: Ed.bpm, vocalNps: (norm.gen && norm.gen.vocalNps) || 0 });
    norm.stats = E.chartStats(norm);
    return norm;
  }

  function save() {
    if (!Ed.song) return;
    var norm = buildChart();
    Ed.chart = norm;
    Ed.notes = norm.notes;
    Ed.song.charts[CHART] = norm;
    ST.saveChart(Ed.song.id, CHART, norm).then(function () {
      Ed.dirty = false;
      $('edSub').textContent = '노트 ' + Ed.notes.length + '개 · BPM ' + Ed.bpm + ' · LV ' + norm.level + ' · 저장됨';
      toast('채보 저장 — ' + Ed.notes.length + '노트 · LV ' + norm.level);
    });
  }

  function exportJson() {
    var norm = buildChart();
    var blob = new Blob([JSON.stringify({ format: 'hanpan-rhythm-chart', version: 1, chart: norm }, null, 1)], { type: 'application/json' });
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = '한판리듬-' + Ed.song.title + '.json';
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 3000);
  }

  function importJson() {
    var inp = document.createElement('input');
    inp.type = 'file'; inp.accept = '.json,application/json';
    inp.onchange = function () {
      var f = inp.files && inp.files[0];
      if (!f) return;
      f.text().then(function (txt) {
        var data = JSON.parse(txt);
        var c = data.chart || data;
        if (!c || !Array.isArray(c.notes)) throw new Error('채보 형식이 아닙니다');
        snapshot();
        Ed.notes = c.notes.map(function (n) {
          var o = { t: n.t, lane: n.lane, w: n.w, type: n.type || 'tap' };
          if (n.to != null) o.to = n.to;
          if (n.curve) { o.curve = n.curve; o.endLane = n.endLane; }
          if (n.dir) o.dir = n.dir;
          if (n.pair != null) o.pair = n.pair;
          return o;
        });
        if (c.bpm) { Ed.bpm = c.bpm; $('edBpm').value = c.bpm; }
        if (c.duration) Ed.dur = c.duration;
        if (c.phase != null) Ed.phase = c.phase;
        Ed.chart.notes = Ed.notes;
        changed();
        toast('채보를 가져왔습니다 — 노트 ' + Ed.notes.length + '개');
      }).catch(function (e) { toast('가져오기 실패: ' + e.message, 2600); });
    };
    inp.click();
  }

  function moreMenu() {
    var m = $('modal'), card = $('modalCard');
    card.innerHTML = '<h3>⋯ 채보 도구</h3>' +
      '<div class="mrow"><button class="mini" id="mmExp">⬇ JSON 내보내기</button><button class="mini" id="mmImp">⬆ JSON 가져오기</button></div>' +
      '<div class="mrow"><button class="mini" id="mmUndo">↶ 되돌리기</button><button class="mini" id="mmLoad">💾 저장본 불러오기</button></div>' +
      '<div class="mrow"><button class="mini" id="mmClear">노트 전체 지우기</button><button class="mini" id="mmResetView">처음으로</button></div>' +
      '<div class="mrow"><button class="mini" id="mmShiftL">◀ 0.1초 앞으로</button><button class="mini" id="mmShiftR">0.1초 뒤로 ▶</button></div>' +
      '<p class="muted" style="margin-top:10px">Space 재생/정지 · Delete 삭제 · 1~4 종류 · 방향키 미세 이동</p>' +
      '<div class="mrow"><button class="btn" id="mmClose">닫기</button></div>';
    m.classList.remove('hidden');
    card.querySelector('#mmClose').addEventListener('click', modalCloseEd);
    card.querySelector('#mmExp').addEventListener('click', function () { exportJson(); modalCloseEd(); });
    card.querySelector('#mmImp').addEventListener('click', function () { importJson(); modalCloseEd(); });
    card.querySelector('#mmUndo').addEventListener('click', function () { undo(); modalCloseEd(); });
    card.querySelector('#mmLoad').addEventListener('click', function () {
      ST.getChart(Ed.song.id, CHART).then(function (rec) {
        if (!rec || !rec.chart) { toast('저장된 채보가 없습니다'); return; }
        if (!confirm('저장해 둔 채보를 불러올까요? 지금 편집은 사라집니다.')) return;
        Ed.open(Ed.song, CHART, rec.chart, { fromAdmin: true });
        toast('저장본을 불러왔습니다');
      });
      modalCloseEd();
    });
    card.querySelector('#mmResetView').addEventListener('click', function () {
      Ed.viewT = 0; Ed.playhead = 0; Ed.pxPerSec = 70; draw(); modalCloseEd();
    });
    card.querySelector('#mmClear').addEventListener('click', function () {
      if (!confirm('이 채보의 노트를 모두 지울까요?')) return;
      snapshot(); Ed.notes = []; Ed.sel = -1; changed(); modalCloseEd();
    });
    card.querySelector('#mmShiftL').addEventListener('click', function () { shiftAll(-0.1); });
    card.querySelector('#mmShiftR').addEventListener('click', function () { shiftAll(0.1); });
  }
  function modalCloseEd() { $('modal').classList.add('hidden'); $('modalCard').innerHTML = ''; }
  function shiftAll(dt) {
    snapshot();
    Ed.notes.forEach(function (n) {
      n.t = Math.max(0, Math.round((n.t + dt) * 1000) / 1000);
      if (n.to != null) n.to = Math.max(n.t + 0.1, Math.round((n.to + dt) * 1000) / 1000);
    });
    changed();
  }

  /* ── 시작 ───────────────────────────────────────────────────────────── */
  Ed.init = function () {
    Ed.cv = $('edCv');
    if (!Ed.cv) return;
    Ed.ctx = Ed.cv.getContext('2d');
    Ed.cv.addEventListener('pointerdown', onDown, { passive: false });
    Ed.cv.addEventListener('pointermove', onMove, { passive: false });
    Ed.cv.addEventListener('pointerup', onUp);
    Ed.cv.addEventListener('pointercancel', onUp);
    Ed.cv.addEventListener('wheel', onWheel, { passive: false });

    document.querySelectorAll('.ed-line .tbtn[data-type]').forEach(function (b) {
      b.addEventListener('click', function () { setType(b.getAttribute('data-type')); });
    });
    document.querySelectorAll('.ed-line .tbtn[data-w]').forEach(function (b) {
      b.addEventListener('click', function () { setWidth(+b.getAttribute('data-w')); });
    });
    $('edSnap').addEventListener('change', function () { Ed.snap = +this.value; draw(); });
    $('edBpm').addEventListener('change', function () {
      Ed.bpm = clamp(parseFloat(this.value) || 120, 30, 300);
      this.value = Math.round(Ed.bpm * 10) / 10;
      Ed.dirty = true; draw();
      $('edSub').textContent = '노트 ' + Ed.notes.length + '개 · BPM ' + Ed.bpm + ' · 저장 전';
    });
    $('edOffset').addEventListener('change', function () {
      Ed.offset = clamp(parseInt(this.value, 10) || 0, -500, 500);
      Ed.dirty = true; draw();
    });
    $('edZoomIn').addEventListener('click', function () { Ed.pxPerSec = clamp(Ed.pxPerSec * 1.25, 30, 600); draw(); });
    $('edZoomOut').addEventListener('click', function () { Ed.pxPerSec = clamp(Ed.pxPerSec / 1.25, 30, 600); draw(); });
    $('edDel').addEventListener('click', deleteSel);
    $('edUndo').addEventListener('click', undo);
    $('edSave').addEventListener('click', save);
    $('edMore').addEventListener('click', moreMenu);
    $('edBack').addEventListener('click', function () {
      if (Ed.dirty && !confirm('저장하지 않은 편집이 있습니다. 그냥 나갈까요?')) return;
      Ed.close();
    });
    $('edPlay').addEventListener('click', function () {
      if (Ed.playing) { Ed.stop(); draw(); }
      else Ed.play(Ed.viewT + 0.001);
    });
    $('edTest').addEventListener('click', function () {
      Ed.stop();
      var norm = buildChart();
      root.RHYTHM_APP.api.start(null, {
        chart: norm, preview: true, fromEditor: true, autoplay: false,
        song: Ed.song
      });
    });
    window.addEventListener('resize', function () { if (root.RHYTHM_APP.screen === 'editor') resize(); });
    window.addEventListener('rhythm:landscape', function () { if (root.RHYTHM_APP.screen === 'editor') resize(); });
    Ed.resize = function () { if (root.RHYTHM_APP.screen === 'editor') resize(); };
    window.addEventListener('keydown', function (e) {
      if (root.RHYTHM_APP.screen !== 'editor') return;
      if (e.key === ' ') { e.preventDefault(); Ed.playing ? (Ed.stop(), draw()) : Ed.play(Ed.viewT + 0.001); return; }
      if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); deleteSel(); return; }
      if (e.key === '+' || e.key === '=') { Ed.pxPerSec = clamp(Ed.pxPerSec * 1.2, 30, 600); draw(); return; }
      if (e.key === '-') { Ed.pxPerSec = clamp(Ed.pxPerSec / 1.2, 30, 600); draw(); return; }
      if (['1', '2', '3', '4'].indexOf(e.key) >= 0) {
        setType(['tap', 'long', 'flick', 'critical'][+e.key - 1]); return;
      }
      if (Ed.sel >= 0 && e.key.indexOf('Arrow') === 0) {
        e.preventDefault();
        var n = Ed.notes[Ed.sel];
        snapshot();
        if (e.key === 'ArrowLeft') n.t = Math.max(0, Math.round((n.t - 0.01) * 1000) / 1000);
        if (e.key === 'ArrowRight') n.t = Math.round((n.t + 0.01) * 1000) / 1000;
        if (e.key === 'ArrowUp') n.lane = clamp(n.lane - 1, 0, LANES - n.w);
        if (e.key === 'ArrowDown') n.lane = clamp(n.lane + 1, 0, LANES - n.w);
        changed();
      }
    });
  };

  Ed.buildChart = buildChart;
  Ed.save = save;
  Ed.state = function () {
    return {
      song: Ed.song ? Ed.song.id : null, diff: CHART, notes: Ed.notes.length,
      selected: Ed.sel, bpm: Ed.bpm, playing: Ed.playing, dirty: Ed.dirty,
      viewT: Ed.viewT, pxPerSec: Ed.pxPerSec
    };
  };
  Ed.addNoteAt = function (t, lane, type, w) {
    if (type) Ed.tool = type;
    if (w) Ed.width = w;
    return addNote(t, lane);
  };
  Ed.deleteSel = deleteSel;
  Ed.undo = undo;
  Ed.setView = function (t) { Ed.viewT = Math.max(0, t); draw(); };
  Ed.noteRect = function (i) { var n = Ed.notes[i]; return n ? noteRect(n) : null; };
  Ed.draw = draw;
})(typeof globalThis !== 'undefined' ? globalThis : this);
