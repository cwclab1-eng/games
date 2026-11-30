/* 서울구로우체국 우편물 주소 판독기 — 앱 로직
 * 모든 판독은 브라우저 안(Tesseract.js + WebAssembly)에서만 실행됩니다.
 * 외부 API 호출은 코드에 존재하지 않으며, CSP(connect-src 'self')가 외부 전송을 차단합니다.
 */
(function () {
  'use strict';

  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));
  const NS = 'ps.v1';
  const K_SET = NS + '.settings', K_DATA = NS + '.data', K_MINE = NS + '.mine';

  // ── 설정 ────────────────────────────────────────────────
  const DEF_SET = {
    mode: 'team', rate: 1, voice: true, beep: true, dedup: true,
    interval: 4000, lang: 'kor', autoCam: true
  };
  let settings = Object.assign({}, DEF_SET);
  try { Object.assign(settings, JSON.parse(localStorage.getItem(K_SET) || '{}')); } catch (e) {}
  function saveSettings() { try { localStorage.setItem(K_SET, JSON.stringify(settings)); } catch (e) {} }

  // ── 진단용 로그(화면·검증 공용) ───────────────────────────
  const speechLog = window.__speechLog = [];
  const netLog = window.__netLog = { total: 0, external: 0, items: [] };
  const cspBlocked = window.__cspBlocked = [];
  document.addEventListener('securitypolicyviolation', (e) => {
    if (e.blockedURI) cspBlocked.push({ uri: e.blockedURI, directive: e.violatedDirective });
  });
  (function guardNetwork() {
    const isExternal = (u) => {
      try {
        const url = new URL(u, location.href);
        if (url.protocol === 'blob:' || url.protocol === 'data:') return false;
        return url.origin !== location.origin;
      } catch (e) { return false; }
    };
    const origFetch = window.fetch;
    if (origFetch) {
      window.fetch = function (input, init) {
        const u = (typeof input === 'string') ? input : (input && input.url) || '';
        netLog.total++;
        if (isExternal(u)) { netLog.external++; netLog.items.push('fetch ' + u); }
        return origFetch.apply(this, arguments);
      };
    }
    const oOpen = XMLHttpRequest.prototype.open;
    XMLHttpRequest.prototype.open = function (m, u) {
      netLog.total++;
      if (isExternal(u)) { netLog.external++; netLog.items.push('xhr ' + u); }
      return oOpen.apply(this, arguments);
    };
    const origSend = navigator.sendBeacon && navigator.sendBeacon.bind(navigator);
    if (origSend) navigator.sendBeacon = function (u, d) {
      netLog.total++;
      if (isExternal(u)) { netLog.external++; netLog.items.push('beacon ' + u); }
      return origSend(u, d);
    };
  })();

  // ── 주소표 데이터 ────────────────────────────────────────
  let rows = [];
  let dataInfo = { source: 'sample', savedAt: null, fileName: null };
  let idx = { roads: [], dongs: [] };

  function normalizeRows(list) {
    const out = [];
    list.forEach((r) => {
      if (!r) return;
      let road = String(r.road || '').replace(/\s+/g, '');
      const dongName = String(r.dong || '').replace(/\s+/g, '');
      if (!road) road = dongName;              // 지번만 있는 표도 동으로 매칭
      const team = String(r.team || '').trim();
      if (!road || !team) return;
      const numOr = (v, d) => {
        const n = parseInt(String(v == null ? '' : v).replace(/[^0-9]/g, ''), 10);
        return isNaN(n) ? d : n;
      };
      const a = numOr(r.no_from, null), b = numOr(r.no_to, a);
      out.push({
        road,
        no_from: a == null ? 0 : Math.min(a, b == null ? a : b),
        no_to: a == null ? 0 : Math.max(a, b == null ? a : b),
        dong: String(r.dong || '').replace(/\s+/g, ''),
        jibun_from: numOr(r.jibun_from, numOr(r.no_from, 0)),
        jibun_to: numOr(r.jibun_to, numOr(r.no_to, numOr(r.no_from, 0))),
        team, gu: String(r.gu || '').trim(), course: String(r.course || '').trim(),
        name: String(r.name || '').trim(),
        seq: numOr(r.seq, 0),
        place: String(r.place || '').trim() || (r.dong || '')
      });
    });
    idx.roads = Array.from(new Set(out.map((r) => r.road))).sort((x, y) => y.length - x.length);
    idx.dongs = Array.from(new Set(out.map((r) => r.dong).filter(Boolean))).sort((x, y) => y.length - x.length);
    return out;
  }

  function loadData() {
    let loaded = null;
    try { loaded = JSON.parse(localStorage.getItem(K_DATA) || 'null'); } catch (e) {}
    if (loaded && Array.isArray(loaded.rows) && loaded.rows.length) {
      rows = normalizeRows(loaded.rows);
      dataInfo = { source: 'user', savedAt: loaded.savedAt || null, fileName: loaded.fileName || '' };
    } else {
      rows = normalizeRows(window.__SAMPLE_DATA__ || []);
      dataInfo = { source: 'sample', savedAt: null, fileName: null };
    }
    renderDataMeta();
    buildMineSelect();
  }

  function saveUserData(list, fileName) {
    const savedAt = new Date().toISOString();
    try {
      localStorage.setItem(K_DATA, JSON.stringify({ rows: list, savedAt, fileName }));
    } catch (e) {
      setStatus('저장 공간이 부족해 이번 실행에만 적용합니다', 'err');
    }
    rows = normalizeRows(list);
    dataInfo = { source: 'user', savedAt, fileName };
    renderDataMeta(); buildMineSelect();
  }

  function renderDataMeta() {
    const el = $('#dataMeta');
    if (!el) return;
    const t = dataInfo.savedAt ? new Date(dataInfo.savedAt) : null;
    const stamp = t ? `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, '0')}-${String(t.getDate()).padStart(2, '0')} ${String(t.getHours()).padStart(2, '0')}:${String(t.getMinutes()).padStart(2, '0')}` : '';
    el.innerHTML = dataInfo.source === 'user'
      ? `📥 <b>내 주소표 ${rows.length.toLocaleString()}건</b>${dataInfo.fileName ? ' · ' + escapeHtml(dataInfo.fileName) : ''}<br>저장 ${stamp} · 이 기기에만 보관`
      : `🧪 <b>샘플 배분표 ${rows.length.toLocaleString()}건</b> · 10개 팀(가상 데이터)<br>실제 배분표는 아래에서 CSV로 불러오세요`;
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }

  // ── 매칭 엔진 ────────────────────────────────────────────
  function lev(a, b) {
    if (a === b) return 0;
    const m = a.length, n = b.length;
    if (!m) return n; if (!n) return m;
    if (Math.abs(m - n) > 2) return 99;
    let prev = new Array(n + 1), cur = new Array(n + 1);
    for (let j = 0; j <= n; j++) prev[j] = j;
    for (let i = 1; i <= m; i++) {
      cur[0] = i; let best = cur[0];
      for (let j = 1; j <= n; j++) {
        const cost = a[i - 1] === b[j - 1] ? 0 : 1;
        cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost);
        if (cur[j] < best) best = cur[j];
      }
      if (best > 2) return 99;
      const t = prev; prev = cur; cur = t;
    }
    return prev[n];
  }

  function compactText(s) {
    return String(s || '')
      .replace(/[０-９]/g, (c) => String.fromCharCode(c.charCodeAt(0) - 0xFEE0))
      .replace(/[\u00B7\u2027\u30FB]/g, '')
      .replace(/[\s\u00A0]/g, '')
      .replace(/[^\uAC00-\uD7A3\u3131-\u318E0-9A-Za-z\-]/g, '');
  }

  const DIGIT_FIX = { O: '0', o: '0', D: '0', l: '1', I: '1', '|': '1', Z: '2', S: '5', B: '8', G: '6' };
  function readNumberAt(c, pos) {
    let i = pos, skipped = 0;
    while (i < c.length && skipped < 3 && !/[0-9]/.test(c[i]) && (c[i] === '-' || c[i] === '(' || c[i] === ')')) { i++; skipped++; }
    // 한글 조사·띄어쓰기 흔적은 최대 2글자까지 건너뛴다
    while (i < c.length && skipped < 2 && !/[0-9]/.test(c[i]) && !/[\uAC00-\uD7A3]/.test(c[i])) { i++; skipped++; }
    if (i >= c.length) return null;
    const m = c.slice(i, i + 6).match(/^([0-9OoDlI|ZSBG]{1,5})(?:-([0-9]{1,5}))?/);
    if (!m) return null;
    const fix = (t) => parseInt(t.replace(/[^0-9OoDlI|ZSBG]/g, '').split('').map((ch) => DIGIT_FIX[ch] || ch).join(''), 10);
    const a = fix(m[1]);
    const b = m[2] ? parseInt(m[2], 10) : null;
    return { first: a, main: a, sub: b };
  }

  function findCandidates(text) {
    const c = compactText(text);
    if (!c) return [];
    const out = [];
    const used = new Uint8Array(c.length);
    const scanList = (list, kind) => {
      for (const name of list) {
        const L = name.length;
        if (!L) continue;
        for (let i = 0; i + L <= c.length; i++) {
          if (used[i]) continue;
          const win = c.substr(i, L);
          if (!/[\uAC00-\uD7A3]/.test(win)) continue;
          const d = lev(win, name);
          if (d > 1) continue;
          if (L <= 3 && d > 0) continue;
          for (let k = i; k < i + L; k++) used[k] = 1;
          out.push({ kind, name, dist: d, at: i, num: readNumberAt(c, i + L) });
        }
      }
    };
    scanList(idx.roads, 'road');
    if (idx.dongs.length) scanList(idx.dongs, 'dong');
    return out;
  }

  function scoreCandidate(cand) {
    if (cand.kind === 'road') {
      const same = rows.filter((r) => r.road === cand.name);
      if (!same.length) return null;
      if (cand.num) {
        const inRange = same.filter((r) => cand.num.main >= r.no_from && cand.num.main <= r.no_to);
        if (inRange.length) {
          const best = inRange[0];
          return { row: best, type: 'road', score: 100 - cand.dist * 8, label: `${cand.name} ${cand.num.main}` };
        }
        // 같은 도로의 가장 가까운 구간으로 (범위 밖)
        let best = null, gapMin = 1e9;
        same.forEach((r) => {
          const gap = Math.min(Math.abs(cand.num.main - r.no_from), Math.abs(cand.num.main - r.no_to));
          if (gap < gapMin) { gapMin = gap; best = r; }
        });
        if (best) return { row: best, type: 'road-near', score: 52 - Math.min(20, gapMin) - cand.dist * 5, label: `${cand.name} ${cand.num.main}` };
      }
      return { row: same[0], type: 'road-only', score: 40 - cand.dist * 5, label: cand.name };
    }
    // 동 + 번지
    const same = rows.filter((r) => r.dong === cand.name);
    if (!same.length) return null;
    if (cand.num) {
      const inRange = same.filter((r) => cand.num.main >= r.jibun_from && cand.num.main <= r.jibun_to);
      if (inRange.length) return { row: inRange[0], type: 'jibun', score: 72 - cand.dist * 6, label: `${cand.name} ${cand.num.main}` };
    }
    return { row: same[0], type: 'dong-only', score: 32 - cand.dist * 5, label: cand.name };
  }

  function getLines(ocr) {
    const lines = [];
    const pushLine = (text, conf, hgt, top) => {
      if (!text || !text.trim()) return;
      lines.push({ text, conf: conf || 0, h: hgt || 0, top: top || 0 });
    };
    if (ocr && Array.isArray(ocr.lines) && ocr.lines.length) {
      ocr.lines.forEach((l) => pushLine(l.text, l.confidence, l.bbox && l.bbox.y1 - l.bbox.y0, l.bbox && l.bbox.y0));
      return lines;
    }
    if (ocr && Array.isArray(ocr.blocks)) {
      ocr.blocks.forEach((b) => (b.paragraphs || []).forEach((p) => (p.lines || []).forEach((l) => {
        pushLine(l.text, l.confidence, l.bbox && l.bbox.y1 - l.bbox.y0, l.bbox && l.bbox.y0);
        (l.words || []).length;
      })));
      if (lines.length) return lines;
    }
    String((ocr && ocr.text) || '').split(/\r?\n/).forEach((t) => pushLine(t, 0, 0, 0));
    return lines;
  }

  const SENDER_RE = /(보내|보낸|발신|송신|성명\s*[:：]|인\s*[:：])/;

  function matchOcr(ocr) {
    const lines = getLines(ocr);
    let best = null;
    const consider = (cands, weight) => {
      cands.forEach((c) => {
        const s = scoreCandidate(c);
        if (!s) return;
        const total = s.score * 1000 + weight;
        if (!best || total > best.total) best = Object.assign({}, s, { total, weight });
      });
    };
    let inSenderBlock = false;
    lines.forEach((ln, i) => {
      if (SENDER_RE.test(ln.text)) { inSenderBlock = true; return; }
      if (inSenderBlock) return;               // 보내는 사람 아래 줄(발신인 주소)은 받는 주소가 아니다
      const w = ln.h * 2.5 + Math.min(25, ln.conf * 0.25) + Math.max(0, 16 - i * 1.2);
      consider(findCandidates(ln.text), w);
    });
    if (!best && lines.length) {
      // 보내는 사람 줄까지 포함해 전체에서 한 번 더 (마지막 수단)
      lines.forEach((ln, i) => consider(findCandidates(ln.text), i === 0 ? 10 : 2));
    }
    if (!best) consider(findCandidates((ocr && ocr.text) || ''), 1);
    return best;
  }

  // ── 음성 안내 ────────────────────────────────────────────
  let voices = [];
  function loadVoices() { try { voices = window.speechSynthesis ? window.speechSynthesis.getVoices() : []; } catch (e) { voices = []; } }
  if (window.speechSynthesis) {
    loadVoices();
    window.speechSynthesis.onvoiceschanged = loadVoices;
  }
  function koVoice() {
    if (!voices.length) loadVoices();
    return voices.find((v) => /ko[-_]KR/i.test(v.lang)) || voices.find((v) => /^ko/i.test(v.lang)) || null;
  }

  let audioCtx = null;
  function beep(kind) {
    if (!settings.beep) return;
    try {
      if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      if (audioCtx.state === 'suspended') audioCtx.resume();
      const o = audioCtx.createOscillator(), g = audioCtx.createGain();
      o.type = 'sine';
      o.frequency.value = kind === 'error' ? 320 : 880;
      g.gain.setValueAtTime(0.0001, audioCtx.currentTime);
      g.gain.exponentialRampToValueAtTime(0.22, audioCtx.currentTime + 0.01);
      g.gain.exponentialRampToValueAtTime(0.0001, audioCtx.currentTime + 0.14);
      o.connect(g); g.connect(audioCtx.destination);
      o.start(); o.stop(audioCtx.currentTime + 0.15);
      if (kind !== 'error') {
        const o2 = audioCtx.createOscillator(), g2 = audioCtx.createGain();
        o2.type = 'sine'; o2.frequency.value = 1320;
        g2.gain.setValueAtTime(0.0001, audioCtx.currentTime + 0.13);
        g2.gain.exponentialRampToValueAtTime(0.18, audioCtx.currentTime + 0.14);
        g2.gain.exponentialRampToValueAtTime(0.0001, audioCtx.currentTime + 0.26);
        o2.connect(g2); g2.connect(audioCtx.destination);
        o2.start(audioCtx.currentTime + 0.13); o2.stop(audioCtx.currentTime + 0.27);
      }
    } catch (e) {}
  }

  let lastSpoken = { key: '', at: 0 };
  function speak(text, opts) {
    opts = opts || {};
    const now = Date.now();
    const key = text;
    if (settings.dedup && !opts.force && key === lastSpoken.key && now - lastSpoken.at < 3000) return false;
    lastSpoken = { key, at: now };
    speechLog.push({ text, t: now, mode: settings.mode });
    if (!settings.voice) return false;
    if (!('speechSynthesis' in window)) { setStatus('이 브라우저는 음성 안내를 지원하지 않습니다', 'err'); return false; }
    try {
      const u = new SpeechSynthesisUtterance(text);
      u.lang = 'ko-KR';
      u.rate = Number(settings.rate) || 1;
      const v = koVoice();
      if (v) u.voice = v;
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(u);
    } catch (e) { return false; }
    return true;
  }

  // ── 내 담당 코스 (MODE 4) ────────────────────────────────
  let myCourse = null;
  function courseKey(r) { return [r.team, r.gu, r.course, r.name].join('|'); }
  function courseList() {
    const map = new Map();
    rows.forEach((r) => { const k = courseKey(r); if (!map.has(k)) map.set(k, { team: r.team, gu: r.gu, course: r.course, name: r.name }); });
    return Array.from(map.values());
  }
  function buildMineSelect() {
    const sel = $('#myCourse');
    if (!sel) return;
    const list = courseList();
    const groups = new Map();
    list.forEach((c) => { if (!groups.has(c.team)) groups.set(c.team, []); groups.get(c.team).push(c); });
    let html = '';
    groups.forEach((arr, team) => {
      html += `<optgroup label="${escapeHtml(team)}">`;
      arr.forEach((c) => {
        const k = [c.team, c.gu, c.course, c.name].join('|');
        html += `<option value="${escapeHtml(k)}">${escapeHtml(c.team)} · ${escapeHtml(c.gu)} ${escapeHtml(c.course)} · ${escapeHtml(c.name)}</option>`;
      });
      html += '</optgroup>';
    });
    sel.innerHTML = html || '<option value="">주소표에 코스 정보가 없습니다</option>';
    let saved = null;
    try { saved = JSON.parse(localStorage.getItem(K_MINE) || 'null'); } catch (e) {}
    const key = saved && saved.key;
    if (key && Array.from(sel.options).some((o) => o.value === key)) sel.value = key;
    else if (sel.options.length) sel.value = sel.options[0].value;
    myCourse = parseCourseValue(sel.value, list);
  }
  function parseCourseValue(v, list) {
    if (!v) return null;
    const [team, gu, course, name] = v.split('|');
    const found = (list || courseList()).find((c) => c.team === team && c.gu === gu && c.course === course && c.name === name);
    return found || { team, gu, course, name };
  }

  // ── 결과 표시 ────────────────────────────────────────────
  const el = {
    big: $('#bigCard'), main: $('#bigMain'), tag: $('#bigTag'), sub: $('#bigSub'),
    dAddr: $('#dAddr'), dTeam: $('#dTeam'), dCourse: $('#dCourse'), dSeq: $('#dSeq'),
    dName: $('#dName'), dPlace: $('#dPlace'), dScore: $('#dScore'), raw: $('#rawText'),
    detail: $('#detailBox'), log: $('#logList'), status: $('#camStatus')
  };

  function setStatus(msg, cls) {
    if (!el.status) return;
    el.status.className = 'camstatus' + (cls ? ' ' + cls : '');
    el.status.innerHTML = msg;
  }

  function clearResult(msg) {
    el.big.className = 'bigcard empty';
    el.big.dataset.mode = settings.mode;
    el.main.textContent = msg || '아직 판독한 주소가 없습니다';
    if (el.tag) el.tag.textContent = '';
    if (el.sub) el.sub.textContent = '';
  }

  function mineState(row) {
    if (!myCourse) return 'unknown';
    return (row.team === myCourse.team && row.gu === myCourse.gu && row.course === myCourse.course) ? 'same' : 'other';
  }

  function announcementFor(row) {
    const m = settings.mode;
    if (m === 'team') return row.team;
    if (m === 'course') return [row.team, `${row.gu} ${row.course}`, row.name].filter(Boolean).join(', ');
    if (m === 'seq') return `${row.gu} ${row.course}, ${row.seq}번 순로`;
    if (m === 'mine') {
      const st = mineState(row);
      if (st === 'same') return `${row.seq}번 순로, ${row.place}`;
      const diffTeam = myCourse && myCourse.team !== row.team;
      const scope = diffTeam ? `${row.team} ${row.gu} ${row.course}` : `${row.gu} ${row.course}`;
      return `타 구역, ${scope}`;
    }
    return row.team;
  }

  let lastMatch = null, lastExtra = null;
  function renderResult(match, extra) {
    extra = extra || {};
    if (el.detail) el.detail.classList.add('show');
    lastMatch = match;
    lastExtra = Object.assign({}, extra);
    const row = match.row;
    const text = announcementFor(row);
    el.big.dataset.mode = settings.mode;
    el.big.dataset.team = row.team;
    el.big.dataset.gu = row.gu;
    el.big.dataset.course = row.course;
    el.big.dataset.seq = String(row.seq);
    el.big.dataset.name = row.name;
    el.big.dataset.place = row.place;
    el.big.dataset.announce = text;

    const mine = settings.mode === 'mine' ? mineState(row) : null;
    el.big.className = 'bigcard' + (mine === 'same' ? ' mine-ok' : mine === 'other' ? ' mine-no' : '');

    let tag = '', main = '', sub = '';
    if (settings.mode === 'team') {
      tag = '팀 구분용'; main = row.team; sub = `${row.gu} ${row.course} · ${row.seq}번 순로`;
    } else if (settings.mode === 'course') {
      tag = `${row.team}`; main = `${row.gu} ${row.course}`; sub = `담당 ${row.name} · ${row.seq}번 순로`;
    } else if (settings.mode === 'seq') {
      tag = `${escapeHtmlSafe(row.gu)} ${escapeHtmlSafe(row.course)}`; main = `${row.seq}번 순로`;
      sub = `${row.team} · ${row.place}`;
    } else {
      if (mine === 'same') {
        tag = '내 구역 · ' + `${row.gu} ${row.course}`; main = `${row.seq}번 순로, ${row.place}`;
        sub = `${row.team} · 담당 ${row.name}`;
      } else {
        tag = '타 구역'; main = `타 구역 · ${row.gu} ${row.course}`;
        sub = `${row.team} · 담당 ${row.name}${row.place ? ' · ' + row.place : ''}`;
      }
    }
    el.tag.textContent = tag;
    el.main.textContent = main;
    el.sub.textContent = sub;

    el.dAddr.textContent = extra.address || match.label || '—';
    el.dTeam.textContent = row.team + (row.gu ? ` · ${row.gu}` : '');
    el.dCourse.textContent = `${row.course}${row.name ? ' (담당 ' + row.name + ')' : ''}`;
    el.dSeq.textContent = row.seq ? `${row.seq}번 순로` : '—';
    el.dName.textContent = row.name || '—';
    el.dPlace.textContent = row.place || '—';
    el.dScore.textContent = extra.scoreText || '—';
    el.raw.textContent = extra.raw || '—';

    const t = new Date();
    const hhmm = `${String(t.getHours()).padStart(2, '0')}:${String(t.getMinutes()).padStart(2, '0')}:${String(t.getSeconds()).padStart(2, '0')}`;
    const li = document.createElement('li');
    li.innerHTML = `<span class="t">${hhmm}</span><span>${escapeHtml(text)} <span style="color:#8b98a8">· ${escapeHtml(row.team)} ${escapeHtml(row.course)}</span></span>`;
    if (el.log.firstElementChild && el.log.firstElementChild.dataset.placeholder === '1') el.log.innerHTML = '';
    el.log.prepend(li);
    while (el.log.children.length > 12) el.log.lastElementChild.remove();

    if (!extra.noBeep) beep('ok');
    const spoke = speak(text, { force: !!extra.forceVoice });
    if (!spoke && !settings.voice) setStatus('음성 안내가 꺼져 있습니다');
    return text;
  }

  function escapeHtmlSafe(s) { return escapeHtml(s); }

  function renderFail(reason, raw) {
    if (el.detail) el.detail.classList.add('show');
    el.big.className = settings.mode === 'mine' ? 'bigcard mine-no' : 'bigcard empty';
    el.big.dataset.mode = settings.mode;
    el.big.dataset.team = ''; el.big.dataset.course = ''; el.big.dataset.seq = '';
    el.tag.textContent = settings.mode === 'mine' ? '내 구역 확인' : '';
    el.main.textContent = reason || '주소를 찾지 못했습니다';
    el.sub.textContent = '주소 부분을 안내선 안에 크게 맞춰 다시 시도해 주세요';
    el.dAddr.textContent = '—'; el.dScore.textContent = '—';
    el.dTeam.textContent = '—'; el.dCourse.textContent = '—'; el.dSeq.textContent = '—';
    el.dName.textContent = '—'; el.dPlace.textContent = '—';
    if (raw != null) el.raw.textContent = raw || '—';
    beep('error');
  }

  // ── 이미지 캡처·전처리 ───────────────────────────────────
  const cam = { wrap: $('#camwrap'), video: $('#video'), still: $('#still'), guide: $('#guide'), stream: null, on: false };
  let source = { type: 'none', el: null, name: '' };

  let camToken = 0;
  async function startCamera() {
    const my = ++camToken;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setStatus('이 브라우저에서는 카메라를 열 수 없어요. 아래 샘플 봉투로 체험해 보세요.', 'err');
      return false;
    }
    try {
      setStatus('카메라 여는 중…', 'busy');
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' }, width: { ideal: 1920 }, height: { ideal: 1080 } },
        audio: false
      });
      if (my !== camToken) { stream.getTracks().forEach((t) => t.stop()); return false; }
      cam.stream = stream;
      cam.video.srcObject = stream;
      cam.video.hidden = false;
      cam.still.hidden = true;
      cam.wrap.classList.add('ready');
      cam.wrap.classList.remove('showstill');
      await cam.video.play().catch(() => {});
      cam.on = true;
      source = { type: 'camera', el: cam.video, name: '카메라' };
      setStatus('주소 부분을 안내선 안에 맞추고 <b>지금 바로 판독</b>을 누르세요');
      return true;
    } catch (e) {
      cam.on = false;
      setStatus('카메라를 열 수 없습니다 (' + (e && e.name ? e.name : '오류') + ') — 사진 파일이나 샘플 봉투로 시험해 보세요.', 'err');
      return false;
    }
  }

  function stopCamera() {
    camToken++;
    if (cam.stream) { cam.stream.getTracks().forEach((t) => t.stop()); cam.stream = null; }
    cam.on = false;
    cam.video.hidden = true;
    if (source.type === 'camera') source = { type: 'none', el: null, name: '' };
  }

  function showImage(src, name) {
    stopCamera();
    setAutoScan(false);
    cam.still.src = src;
    cam.still.hidden = false;
    cam.wrap.classList.add('ready', 'showstill');
    source = { type: 'image', el: cam.still, name: name || '사진' };
    setStatus(`${escapeHtml(name || '사진')} 불러옴 — <b>지금 바로 판독</b>을 누르세요`);
  }

  function makeCanvas(img, sx, sy, sw, sh) {
    const targetW = 1200;
    let scale = targetW / Math.max(1, sw);
    scale = Math.max(1, Math.min(3, scale));
    const c = document.createElement('canvas');
    c.width = Math.max(1, Math.round(sw * scale));
    c.height = Math.max(1, Math.round(sh * scale));
    const ctx = c.getContext('2d', { willReadFrequently: true });
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    if (ctx.filter !== undefined) ctx.filter = 'contrast(1.12) brightness(1.03)';
    ctx.drawImage(img, sx, sy, sw, sh, 0, 0, c.width, c.height);
    if (ctx.filter !== undefined) ctx.filter = 'none';
    preprocess(ctx, c.width, c.height);
    return c;
  }

  // 그레이스케일 + 2%·98% 대비 스트레치 (조명 편차 보정)
  function preprocess(ctx, w, h) {
    let img;
    try { img = ctx.getImageData(0, 0, w, h); } catch (e) { return; }
    const d = img.data, n = w * h;
    const gray = new Uint8ClampedArray(n);
    const hist = new Uint32Array(256);
    for (let i = 0, p = 0; i < n; i++, p += 4) {
      const g = (d[p] * 0.299 + d[p + 1] * 0.587 + d[p + 2] * 0.114) | 0;
      gray[i] = g; hist[g]++;
    }
    const clip = Math.floor(n * 0.02);
    let lo = 0, hi = 255, acc = 0;
    for (let v = 0; v < 256; v++) { acc += hist[v]; if (acc > clip) { lo = v; break; } }
    acc = 0;
    for (let v = 255; v >= 0; v--) { acc += hist[v]; if (acc > clip) { hi = v; break; } }
    const span = Math.max(24, hi - lo);
    const lut = new Uint8ClampedArray(256);
    for (let v = 0; v < 256; v++) lut[v] = Math.max(0, Math.min(255, ((v - lo) * 255) / span));
    for (let i = 0, p = 0; i < n; i++, p += 4) {
      const v = lut[gray[i]];
      d[p] = d[p + 1] = d[p + 2] = v; d[p + 3] = 255;
    }
    ctx.putImageData(img, 0, 0);
  }

  function cameraCrop() {
    const v = cam.video;
    const vw = v.videoWidth, vh = v.videoHeight;
    if (!vw || !vh) return null;
    const rw = cam.wrap.clientWidth, rh = cam.wrap.clientHeight;
    const wr = cam.wrap.getBoundingClientRect();
    const gr = cam.guide.getBoundingClientRect();
    const gx = gr.left - wr.left, gy = gr.top - wr.top;
    const scale = Math.max(rw / vw, rh / vh);
    const dw = vw * scale, dh = vh * scale;
    const ox = (rw - dw) / 2, oy = (rh - dh) / 2;
    // 안내선보다 조금 넓게 잘라 주소가 살짝 벗어나도 읽히게 한다
    const padX = gr.width * 0.12, padY = gr.height * 0.30;
    let sx = (gx - ox - padX) / scale, sy = (gy - oy - padY) / scale;
    let sw = (gr.width + padX * 2) / scale, sh = (gr.height + padY * 2) / scale;
    sx = Math.max(0, Math.min(vw - 8, sx)); sy = Math.max(0, Math.min(vh - 8, sy));
    sw = Math.min(sw, vw - sx); sh = Math.min(sh, vh - sy);
    return { sx, sy, sw, sh };
  }

  function grab() {
    if (source.type === 'camera' && cam.video.videoWidth) {
      const c = cameraCrop();
      if (!c) return null;
      return { canvas: makeCanvas(cam.video, c.sx, c.sy, c.sw, c.sh), source: '카메라(안내선 영역)' };
    }
    if (source.type === 'image' && cam.still.naturalWidth) {
      const im = cam.still;
      return { canvas: makeCanvas(im, 0, 0, im.naturalWidth, im.naturalHeight), source: im.dataset.name || '사진' };
    }
    return null;
  }

  // ── OCR ─────────────────────────────────────────────────
  let worker = null, workerLang = null, ocrBusy = false;
  const TESS_OPTS = {
    workerPath: 'vendor/worker.min.js',
    corePath: 'vendor/core',
    langPath: 'vendor/lang',
    workerBlobURL: true
  };

  async function ensureWorker() {
    const lang = settings.lang || 'kor';
    if (worker && workerLang === lang) return worker;
    if (worker) { try { await worker.terminate(); } catch (e) {} worker = null; }
    setStatus('인식 엔진 준비 중… (처음 한 번만)', 'busy');
    const opts = Object.assign({}, TESS_OPTS, {
      logger: (m) => {
        if (!m || !m.status) return;
        if (m.status === 'recognizing text') setStatus(`판독 중… ${Math.round((m.progress || 0) * 100)}%`, 'busy');
        else if (/loading|initializ|download/i.test(m.status)) setStatus(`인식 엔진 준비 중… ${Math.round((m.progress || 0) * 100)}%`, 'busy');
      }
    });
    worker = await Tesseract.createWorker(lang, 1, opts);
    await worker.setParameters({
      tessedit_pageseg_mode: '6',
      preserve_interword_spaces: '1',
      user_defined_dpi: '300'
    });
    workerLang = lang;
    return worker;
  }

  async function recognize(canvas) {
    const w = await ensureWorker();
    const res = await w.recognize(canvas, {}, { blocks: true, text: true });
    return res.data || {};
  }

  // ── 스캔 파이프라인 ──────────────────────────────────────
  let scanToken = 0;
  async function doScan(trigger) {
    if (ocrBusy) return;
    const shot = grab();
    if (!shot) {
      setStatus('카메라를 켜거나 사진·샘플 봉투를 골라 주세요', 'err');
      if (settings.mode === 'mine') renderFail('아직 판독할 사진이 없습니다');
      return;
    }
    ocrBusy = true;
    const myToken = ++scanToken;
    const t0 = performance.now();
    $('#btnScan').classList.add('busy');
    try {
      setStatus('판독 중… 0%', 'busy');
      const data = await recognize(shot.canvas);
      const ms = Math.round(performance.now() - t0);
      window.__ps.scans = (window.__ps.scans || 0) + 1;
      if (myToken !== scanToken) return;
      const match = matchOcr(data);
      const raw = (data.text || '').trim();
      el.raw.textContent = raw || '—';
      if (!match) {
        renderFail('주소를 찾지 못했습니다', raw);
        setStatus('주소를 찾지 못했어요 — 더 가까이, 밝게 비춰 주세요', 'err');
        return;
      }
      const conf = Math.round(data.confidence || 0);
      const scoreText = `${match.type === 'road' ? '도로명+번호' : match.type === 'jibun' ? '동+번지' : match.type === 'road-near' ? '도로명(범위 밖 근사)' : '동/도로명만'} · 확신 ${Math.round(Math.min(100, match.score))}점 · OCR 신뢰 ${conf}% · ${ms}ms`;
      const text = renderResult(match, { address: match.label, scoreText, raw });
      setStatus(`판독 완료 (${ms}ms) — ${escapeHtml(text)}`);
    } catch (e) {
      console.error(e);
      const msg = (e && e.message) ? e.message : String(e);
      renderFail('판독 중 문제가 생겼습니다', msg);
      setStatus('판독 실패: ' + escapeHtml(msg.slice(0, 90)), 'err');
    } finally {
      ocrBusy = false;
      $('#btnScan').classList.remove('busy');
      window.__ps.lastDoneAt = Date.now();
    }
  }

  // ── 화면 켜짐 유지(Wake Lock) ────────────────────────────
  let wakeLock = null;
  async function keepAwake(on) {
    try {
      if (on) {
        if ('wakeLock' in navigator && !wakeLock) {
          wakeLock = await navigator.wakeLock.request('screen');
          wakeLock.addEventListener('release', () => { wakeLock = null; });
        }
      } else if (wakeLock) { await wakeLock.release(); wakeLock = null; }
    } catch (e) { /* 미지원·거부 시 무시 */ }
  }

  // ── 자동 스캔 ───────────────────────────────────────────
  let autoTimer = null;
  function setAutoScan(on) {
    if (on) {
      if (!source.type || source.type === 'none') {
        setStatus('먼저 카메라를 켜거나 샘플 봉투를 골라 주세요', 'err');
        return;
      }
      if (autoTimer) return;
      autoTimer = setInterval(() => { if (!ocrBusy) doScan('auto'); }, Number(settings.interval) || 4000);
      $('#btnAuto').textContent = '⏸ 자동 스캔 켜짐';
      $('#btnAuto').classList.add('on');
      keepAwake(true);
      doScan('auto');
    } else {
      if (autoTimer) clearInterval(autoTimer);
      autoTimer = null;
      keepAwake(false);
      $('#btnAuto').textContent = '🔁 자동 스캔 끔';
      $('#btnAuto').classList.remove('on');
    }
  }

  // ── CSV ─────────────────────────────────────────────────
  const ALIAS = {
    road: ['도로명', '도로명주소', '도로', '주소', '주소(도로명)'],
    no_from: ['시작번호', '번호시작', '시작', '건물번호', '번지'],
    no_to: ['끝번호', '번호끝', '끝'],
    dong: ['동', '법정동', '동명'],
    jibun_from: ['번지시작'], jibun_to: ['번지끝'],
    team: ['팀', '팀명', '집배팀', '담당팀'],
    gu: ['집배구', '구', '집배구역'],
    course: ['코스', '코스명', '집배코스'],
    name: ['담당자', '집배원', '성명', '이름', '담당'],
    seq: ['순로', '순로번호'],
    place: ['배달지', '배달지명', '건물', '비고']
  };

  function parseDelimited(text) {
    text = text.replace(/^\uFEFF/, '');
    const head = text.split(/\r?\n/, 1)[0] || '';
    const delim = (head.split('\t').length > head.split(',').length) ? '\t' : ',';
    const out = [];
    let row = [], field = '', inQ = false;
    for (let i = 0; i < text.length; i++) {
      const ch = text[i];
      if (inQ) {
        if (ch === '"') {
          if (text[i + 1] === '"') { field += '"'; i++; } else inQ = false;
        } else field += ch;
      } else if (ch === '"') inQ = true;
      else if (ch === delim) { row.push(field); field = ''; }
      else if (ch === '\n') { row.push(field); out.push(row); row = []; field = ''; }
      else if (ch === '\r') { /* skip */ }
      else field += ch;
    }
    if (field.length || row.length) { row.push(field); out.push(row); }
    return out.filter((r) => r.some((c) => String(c).trim() !== ''));
  }

  function splitFullAddress(s) {
    const t = String(s || '');
    const m = t.match(/([가-힣A-Za-z0-9]+(?:로|길))\s*(\d{1,5})(?:\s*-\s*(\d{1,5}))?/);
    let road = '', no = null, dong = '', jibun = null;
    if (m) { road = m[1]; no = parseInt(m[2], 10); }
    const dm = t.match(/([가-힣]+동)(?:\s|\(|,)*(\d{1,5})(?:\s*-\s*(\d{1,5}))?/);
    if (dm) { dong = dm[1]; jibun = parseInt(dm[2], 10); }
    if (!dong) { const d2 = t.match(/([가-힣]+동)/); if (d2) dong = d2[1]; }
    return { road, no, dong, jibun };
  }

  function csvToRows(matrix) {
    if (!matrix.length) throw new Error('CSV가 비어 있습니다');
    const header = matrix[0].map((h) => String(h).replace(/\s+/g, '').replace(/[()]/g, '').trim());
    const col = {};
    Object.keys(ALIAS).forEach((key) => {
      const i = header.findIndex((h) => ALIAS[key].some((a) => h === a.replace(/[()]/g, '')));
      if (i >= 0) col[key] = i;
    });
    if (col.team === undefined) throw new Error('"팀" 열을 찾지 못했습니다. 첫 줄 머리글에 팀 열이 필요합니다.');
    if (col.road === undefined) throw new Error('"도로명" 또는 "주소" 열을 찾지 못했습니다.');
    const list = [];
    let skipped = 0;
    for (let i = 1; i < matrix.length; i++) {
      const r = matrix[i];
      const get = (k) => (col[k] === undefined ? '' : String(r[col[k]] == null ? '' : r[col[k]]).trim());
      const team = get('team');
      if (!team) { skipped++; continue; }
      let road = get('road'), no = get('no_from'), noTo = get('no_to'), dong = get('dong');
      let jf = get('jibun_from'), jt = get('jibun_to');
      let jibun = null;
      const full = splitFullAddress(get('road'));
      if (full.road && (!road || /[\s]/.test(road) || /\d/.test(road))) {
        // 전체 주소 형태면 분해
        if (!full.dong) { /* noop */ }
      }
      if (/[0-9]/.test(road) && /(로|길)/.test(road)) {
        const f = splitFullAddress(road);
        if (f.road) { road = f.road; if (f.no != null && !no) no = f.no; if (f.dong && !dong) dong = f.dong; if (f.jibun != null) jibun = f.jibun; }
      }
      const num = (v) => { const n = parseInt(String(v).replace(/[^0-9]/g, ''), 10); return isNaN(n) ? null : n; };
      const a = num(no), b = num(noTo);
      list.push({
        road, dong,
        no_from: a == null ? (jibun == null ? 0 : jibun) : a,
        no_to: b == null ? (a == null ? (jibun == null ? 0 : jibun) : a) : b,
        jibun_from: num(jf) == null ? (jibun == null ? 0 : jibun) : num(jf),
        jibun_to: num(jt) == null ? (jibun == null ? (num(jf) || 0) : jibun) : num(jt),
        team, gu: get('gu'), course: get('course'), name: get('name'),
        seq: num(get('seq')),
        place: get('place') || dong
      });
    }
    if (!list.length) throw new Error('사용할 수 있는 행이 없습니다. 팀·도로명 값을 확인해 주세요.');
    return { list, skipped };
  }

  function rowsToCsv(list) {
    const head = ['도로명', '시작번호', '끝번호', '동', '번지시작', '번지끝', '팀', '집배구', '코스', '담당자', '순로', '배달지'];
    const esc = (v) => { const s = String(v == null ? '' : v); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
    const lines = [head.join(',')];
    list.forEach((r) => lines.push([r.road, r.no_from, r.no_to, r.dong, r.jibun_from, r.jibun_to, r.team, r.gu, r.course, r.name, r.seq, r.place].map(esc).join(',')));
    return '\uFEFF' + lines.join('\r\n');
  }

  function download(name, text, mime) {
    const blob = new Blob([text], { type: mime || 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = name;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 3000);
  }

  // ── UI 이벤트 ────────────────────────────────────────────
  function setMode(mode) {
    settings.mode = mode;
    saveSettings();
    $$('#modes .mode').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.mode === mode)));
    $('#mineBox').classList.toggle('on', mode === 'mine');
    el.big.dataset.mode = mode;
    if (lastMatch) renderResult(lastMatch, Object.assign({}, lastExtra, { noBeep: true, forceVoice: true }));
    if (mode === 'mine') {
      const mc = myCourse;
      setStatus(mc ? `내 코스: ${escapeHtml(mc.team)} ${escapeHtml(mc.gu)} ${escapeHtml(mc.course)} · ${escapeHtml(mc.name)}` : '내 담당 코스를 먼저 골라 주세요');
    }
  }

  function bindUI() {
    $$('#modes .mode').forEach((b) => b.addEventListener('click', () => { setMode(b.dataset.mode); }));
    $('#myCourse').addEventListener('change', (e) => {
      myCourse = parseCourseValue(e.target.value);
      try { localStorage.setItem(K_MINE, JSON.stringify({ key: e.target.value, at: Date.now() })); } catch (err) {}
      setStatus(`내 코스: ${escapeHtml(myCourse.team)} ${escapeHtml(myCourse.gu)} ${escapeHtml(myCourse.course)}`);
      if (lastMatch) renderResult(lastMatch, Object.assign({}, lastExtra, { noBeep: true, forceVoice: true }));
    });

    $('#btnScan').addEventListener('click', () => doScan('manual'));
    $('#btnCamera').addEventListener('click', async () => { if (!cam.on) await startCamera(); else { setStatus('카메라가 이미 켜져 있습니다'); } });
    $('#btnAuto').addEventListener('click', () => setAutoScan(!autoTimer));
    $('#btnFile').addEventListener('click', () => $('#fileInput').click());
    $('#fileInput').addEventListener('change', (e) => {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      const url = URL.createObjectURL(f);
      showImage(url, f.name);
      setTimeout(() => doScan('file'), 250);
      e.target.value = '';
    });
    $$('.sample').forEach((b) => b.addEventListener('click', () => {
      const n = b.dataset.sample;
      showImage(`data/sample-${n}.png`, `샘플 봉투 ${n}`);
      setTimeout(() => doScan('sample'), 200);
    }));
    $('#btnAgain').addEventListener('click', () => {
      if (!lastMatch) { setStatus('아직 안내할 판독 결과가 없습니다'); return; }
      const t = renderResult(lastMatch, Object.assign({}, lastExtra, { noBeep: true, forceVoice: true }));
      setStatus('다시 안내: ' + escapeHtml(t));
    });

    // 음성·설정
    $$('#segRate button').forEach((b) => b.addEventListener('click', () => {
      settings.rate = Number(b.dataset.rate); saveSettings();
      $$('#segRate button').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
    }));
    const sw = (id, key, after) => {
      const btn = $(id);
      btn.setAttribute('aria-checked', String(!!settings[key]));
      btn.addEventListener('click', () => {
        settings[key] = !settings[key]; saveSettings();
        btn.setAttribute('aria-checked', String(!!settings[key]));
        if (after) after(settings[key]);
      });
    };
    sw('#swVoice', 'voice');
    sw('#swBeep', 'beep');
    sw('#swDedup', 'dedup');
    sw('#swAutoCam', 'autoCam');
    $('#selInterval').value = String(settings.interval);
    $('#selInterval').addEventListener('change', (e) => {
      settings.interval = Number(e.target.value); saveSettings();
      if (autoTimer) { setAutoScan(false); setAutoScan(true); }
    });
    $('#selLang').value = settings.lang;
    $('#selLang').addEventListener('change', async (e) => {
      settings.lang = e.target.value; saveSettings();
      setStatus('인식 언어를 바꿉니다 — 다음 판독 때 엔진을 다시 준비합니다');
      if (worker) { try { await worker.terminate(); } catch (err) {} worker = null; workerLang = null; }
    });

    // 데이터
    $('#btnCsv').addEventListener('click', () => $('#csvInput').click());
    $('#csvInput').addEventListener('change', (e) => {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      const rd = new FileReader();
      rd.onload = () => {
        try {
          const { list, skipped } = csvToRows(parseDelimited(String(rd.result || '')));
          saveUserData(list, f.name);
          setStatus(`주소표 ${list.length.toLocaleString()}건을 불러왔습니다${skipped ? ` (건너뜀 ${skipped}행)` : ''}`);
          $$('#secData')[0].open = true;
        } catch (err) {
          setStatus('CSV를 읽지 못했습니다: ' + escapeHtml(err.message || err), 'err');
        }
      };
      rd.readAsText(f, 'utf-8');
      e.target.value = '';
    });
    $('#btnCsvSample').addEventListener('click', () => {
      download(`구로우체국_주소표_양식_샘플_${rows.length}건.csv`, rowsToCsv(rows));
      setStatus('샘플 CSV 양식을 내려받았습니다');
    });
    $('#btnReset').addEventListener('click', () => {
      try { localStorage.removeItem(K_DATA); } catch (e) {}
      loadData();
      setStatus('샘플 배분표로 되돌렸습니다');
    });
    $('#btnManual').addEventListener('click', runManual);
    $('#manualAddr').addEventListener('keydown', (e) => { if (e.key === 'Enter') runManual(); });
  }

  function runManual() {
    const v = $('#manualAddr').value.trim();
    if (!v) { setStatus('주소를 입력해 주세요'); return; }
    const cands = findCandidates(v);
    let best = null;
    cands.forEach((c) => { const s = scoreCandidate(c); if (s && (!best || s.score > best.score)) best = s; });
    if (!best) {
      renderFail('입력한 주소를 주소표에서 찾지 못했습니다', v);
      setStatus('주소표에 없는 주소입니다');
      return;
    }
    el.raw.textContent = v;
    renderResult(best, { address: best.label, scoreText: `수동 검색 · ${best.type}` , forceVoice: true });
    setStatus('수동 검색: ' + escapeHtml(best.label));
  }

  // ── 시작 ────────────────────────────────────────────────
  function init() {
    loadData();
    bindUI();
    $$('#segRate button').forEach((x) => x.setAttribute('aria-pressed', String(Number(x.dataset.rate) === Number(settings.rate))));
    setMode(settings.mode || 'team');
    if (settings.mode === 'mine') $('#mineBox').classList.add('on');
    clearResult();
    el.log.innerHTML = '<li data-placeholder="1"><span class="t">—</span><span>아직 기록이 없습니다</span></li>';
    setStatus('준비됨 — 카메라를 켜거나 아래 샘플 봉투를 눌러 보세요');
    if (settings.autoCam !== false) setTimeout(() => { if (source.type === 'none' && !cam.on) startCamera(); }, 600);
    if (location.protocol === 'file:') {
      setStatus('파일로 직접 열면 인식 엔진을 읽지 못합니다. 배포 주소로 열어 주세요.', 'err');
      const bar = document.createElement('div');
      bar.style.cssText = 'margin:10px 12px 0;padding:11px 13px;border-radius:11px;background:#fdeceb;border:1px solid #f0b6b2;color:#8d1f26;font-size:12.5px;font-weight:700;line-height:1.5';
      bar.innerHTML = '📌 이 파일은 앱 폴더(vendor·data)와 함께 있어야 동작합니다.<br>휴대폰에서는 <b>https://cwclab1-eng.github.io/games/post-scanner/</b> 로 접속해 주세요.';
      document.body.insertBefore(bar, document.body.children[1] || null);
    }
  }

  // 검증용 훅
  window.__ps = {
    get settings() { return settings; },
    setMode, doScan, startCamera, showImage, speak,
    matchText(text) {
      const cands = findCandidates(text);
      let best = null;
      cands.forEach((c) => { const s = scoreCandidate(c); if (s && (!best || s.score > best.score)) best = s; });
      return best;
    },
    rows: () => rows,
    dataInfo: () => dataInfo,
    scans: 0,
    announcementFor,
    matchOcr,
    recognizeCanvas: async (canvas) => recognize(canvas),
    grab,
    net: netLog,
    csp: cspBlocked,
    speeches: speechLog,
    ready: false
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
