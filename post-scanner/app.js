/* 서울구로우체국 우편물 주소 판독기 — 앱 로직
 * 모든 판독은 브라우저 안(Tesseract.js + WebAssembly)에서만 실행됩니다.
 * 외부 API 호출은 코드에 존재하지 않으며, CSP(connect-src 'self')가 외부 전송을 차단합니다.
 */
(function () {
  'use strict';

  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));
  const NS = 'ps.v1';
  const K_SET = NS + '.settings', K_DATA = NS + '.data', K_TEAM = NS + '.team';
  const K_MYGU = NS + '.mygu';
  const K_DRAFT = NS + '.draft', K_SHARED = NS + '.shared', K_ADMIN = NS + '.admin';

  // ── 관리자 잠금 · 공용 배분표 ─────────────────────────────
  //  · 관리 페이지는 관리자 비밀번호로만 열린다(판독기·매뉴얼은 그대로).
  //  · 배분표 수정분(overrides)만 중계 서버를 거쳐 모든 사용자에게 공유된다.
  //    사진·주소·인식 글자는 여전히 기기 밖으로 나가지 않는다.
  const ADMIN_PW = 'koreapost160';
  const RELAY_URL = 'https://script.google.com/macros/s/AKfycbw3cFK4abrqc7RmaQxE53byUYXESMwtqAAw0CtKDBBHM0YCQ5sZmu5FXnX46-ZlghfE/exec';
  const OV_DIR = 'post-scanner/data';
  const OV_LOCAL = 'data/overrides.json';
  // v1.0.6 — 담당은 정석호 님 지시대로 **정석호** 이름을 그대로 쓰고, 배분표(name)에도 실어
  //   관리자가 담당을 고쳐 공유할 수 있게 한다. (v1.0.5 의 "뒤 3자리" 규칙은 폐지)
  // v1.0.9 — 특이사항(note)까지 공용 배분표에 실어 보낸다(안드로이드 앱 v1.0.9 와 같은 형식).
  // v1.0.11 — 개별 배달점(본번-부번) 단위로 바뀌면서 부번(sub)까지 배분표에 싣는다.
  const OV_FIELDS = ['road', 'dong', 'zip', 'odd', 'no_from', 'no_to', 'sub', 'place', 'team', 'gu', 'course', 'name', 'seq', 'note'];
  const OV_NUM_FIELDS = { odd: 1, no_from: 1, no_to: 1, sub: 1, seq: 1 };

  let shared = { format: 'guro-post-scanner-overrides', version: 1, updated: '', keys: {}, added: [], deleted: [] };
  let draft = { keys: {}, added: [], deleted: [] };
  let sharedMeta = { state: 'none', updated: '', error: '', at: '' };

  // ── 설정 ────────────────────────────────────────────────
  const DEF_SET = {
    mode: 'team', rate: 1, voice: true, beep: true, dedup: true,
    interval: 4000, lang: 'kor', autoCam: true, autoScan: true
  };
  let settings = Object.assign({}, DEF_SET);
  try { Object.assign(settings, JSON.parse(localStorage.getItem(K_SET) || '{}')); } catch (e) {}
  if (settings.mode === 'mine') settings.mode = 'person';   // 예전 ' 내 코스' 모드 → 집배원별 구분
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
  let idx = { roads: [], dongs: [], zips: new Set() };
  const BUILTIN = window.__SAMPLE_DATA__ || {};

  function zip5(v) {
    const s = String(v == null ? '' : v).replace(/\D/g, '');
    return s ? s.padStart(5, '0').slice(-5) : '';
  }

  // ── 집배구 5자리 코드 ─────────────────────────────────────
  //  현업에서 쓰는 집배구 표기(예: 11001)에 맞춘다 → 팀 코드 2자리 + 집배구 번호 3자리.
  //   11 개봉동팀 · 12 고척동팀 · 13 오류동팀 · 14 신도림팀 · 15 구로1동팀
  //   16 구로A팀  · 17 구로B팀  · 18 가산동팀 · 19 독산동팀 · 20 시흥동팀
  //  관리·CSV·공용 배분표에 예전 표기(1구 · 1 · 01)가 들어와도 팀과 짝지어 5자리로 맞춘다.
  const TEAM_CODE = {
    '개봉동팀': '11', '고척동팀': '12', '오류동팀': '13', '신도림팀': '14', '구로1동팀': '15',
    '구로A팀': '16', '구로B팀': '17', '가산동팀': '18', '독산동팀': '19', '시흥동팀': '20'
  };
  const CODE_TEAM = {};
  Object.keys(TEAM_CODE).forEach((k) => { CODE_TEAM[TEAM_CODE[k]] = k; });

  function guCode(team, gu) {
    const s = String(gu == null ? '' : gu).replace(/\s+/g, '');
    if (!s) return '';
    if (/^\d{5}$/.test(s)) return s;                       // 이미 5자리 집배구 코드
    const m = s.match(/^(\d{1,2})\s*구?$/);                // 예전 표기: 1구 · 1 · 01
    const pre = TEAM_CODE[team];
    if (m && pre) return pre + String(parseInt(m[1], 10) || 0).padStart(3, '0');
    return s;                                              // 규칙 밖 값은 그대로 둔다
  }
  function isGuCode(v) { return /^\d{5}$/.test(String(v || '')); }
  function guTeam(code) { return CODE_TEAM[String(code || '').slice(0, 2)] || ''; }
  function guNum(code) { return isGuCode(code) ? (parseInt(String(code).slice(2), 10) || 0) : 0; }
  function guLabel(code) {                                 // 11001 → "11001 (개봉동팀 1구)"
    const s = String(code || '');
    if (!isGuCode(s)) return s;
    const t = guTeam(s), n = guNum(s);
    return `${s} (${t ? t + ' ' : ''}${n}구)`;
  }
  // 드롭다운에 쓰는 짧은 이름표 — 좁은 화면에서 잘리지 않게 괄호 없이
  function guShortLabel(code) {
    const s = String(code || '');
    if (!isGuCode(s)) return s;
    const t = guTeam(s), n = guNum(s);
    return [`${s}`, t, n ? `${n}구` : ''].filter(Boolean).join(' ');
  }
  // 음성 안내용 — 집배구는 뒤 3자리만 읽는다(11001 → "공 공 일").
  //   5자리 전체를 읽으면 현장에서 필요 없는 팀 코드까지 들리고,
  //   "001"을 그냥 넘기면 TTS가 "백일"로 읽는 경우가 있어 숫자를 하나씩 우리말로 읽는다.
  const KOR_DIGIT = ['공', '일', '이', '삼', '사', '오', '육', '칠', '팔', '구'];
  function digitsSpoken(s) {
    return String(s == null ? '' : s).replace(/\D/g, '')
      .split('').map((d) => KOR_DIGIT[Number(d)]).join(' ');
  }
  function guTail(code) {                                 // 11001 → "001" (뒤 3자리)
    const s = String(code == null ? '' : code);
    return isGuCode(s) ? s.slice(2) : s;
  }
  function guSpoken(code) {
    const t = guTail(code);
    return /^\d{3}$/.test(t) ? digitsSpoken(t) : t;
  }
  // 담당 = 그 행의 담당자 이름(v1.0.6 부터는 정석호). 이름이 비어 있을 때만 집배구 뒤 3자리로 채운다.
  function nameForGu(gu, name) {
    const s = String(name == null ? '' : name).trim();
    if (s) return s.slice(0, 20);
    return isGuCode(gu) ? String(gu).slice(2) : '';
  }
  function nameSpoken(name) {
    return String(name == null ? '' : name).trim();
  }

  // 앱에 내장된 기본 주소표(우정사업본부 우편번호 DB 요약)를 행 객체로 편다
  function builtinRows() {
    if (Array.isArray(BUILTIN)) return BUILTIN;                  // 예전 형식(객체 배열)
    if (BUILTIN && Array.isArray(BUILTIN.rows)) return expandCompact(BUILTIN);
    return [];
  }
  function expandCompact(d) {
    const roads = d.roads || [], dongs = d.dongs || [], places = d.places || [], teams = d.teams || [];
    const gus = d.gus || [], courses = d.courses || [], names = d.names || [], raw = d.rows || [];
    return raw.map((a) => ({
      road: roads[a[0]] || '', dong: dongs[a[1]] || '', zip: zip5(a[2]), odd: a[3] || 0,
      no_from: a[4], no_to: a[5], place: places[a[6]] || '',
      team: teams[a[7]] || '', gu: gus[a[8]] || '', course: courses[a[9]] || '',
      name: names[a[10]] || '', seq: a[11] || 0, sub: a[12] || 0   // v1.0.11 — 부번
    }));
  }

  // 행 배열을 다시 콤팩트 형식으로(기기 저장·내보내기용)
  function packRows(list) {
    const dict = { roads: [], dongs: [], places: [], teams: [], gus: [], courses: [], names: [] };
    const maps = {};
    const ix = (key, v) => {
      if (!maps[key]) maps[key] = new Map();
      const m = maps[key];
      if (!m.has(v)) { m.set(v, dict[key].length); dict[key].push(v); }
      return m.get(v);
    };
    const out = list.map((r) => [
      ix('roads', r.road || ''), ix('dongs', r.dong || ''), parseInt(r.zip || 0, 10) || 0,
      r.odd || 0, r.no_from || 0, r.no_to || 0, ix('places', r.place || ''),
      ix('teams', r.team || ''), ix('gus', r.gu || ''), ix('courses', r.course || ''),
      ix('names', r.name || ''), r.seq || 0, r.sub || 0
    ]);
    return Object.assign({ meta: BUILTIN.meta || {} }, dict, { rows: out });
  }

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
      const oddRaw = numOr(r.odd, 0);
      out.push({
        road,
        no_from: a == null ? 0 : Math.min(a, b == null ? a : b),
        no_to: a == null ? 0 : Math.max(a, b == null ? a : b),
        sub: Math.max(0, numOr(r.sub, 0)),          // v1.0.11 — 부번(0 = 부번 없음·구간 행)
        dong: String(r.dong || '').replace(/\s+/g, ''),
        jibun_from: numOr(r.jibun_from, 0),
        jibun_to: numOr(r.jibun_to, 0),
        zip: zip5(r.zip),
        odd: (oddRaw === 1 || oddRaw === 2) ? oddRaw : 0,
        team, gu: guCode(team, r.gu), course: String(r.course || '').trim(),
        name: nameForGu(guCode(team, r.gu), r.name),
        seq: numOr(r.seq, 0),
        place: String(r.place || '').trim() || (r.dong || ''),
        note: String(r.note || '').trim()      // v1.0.9 — 특이사항(없으면 빈 값)
      });
    });
    return out;
  }

  function rebuildIndex(list) {
    idx.roads = Array.from(new Set(list.map((r) => r.road))).sort((x, y) => y.length - x.length);
    idx.dongs = Array.from(new Set(list.map((r) => r.dong).filter(Boolean))).sort((x, y) => y.length - x.length);
    idx.zips = new Set(list.map((r) => r.zip).filter(Boolean));
    // 우편번호 5자리 → 행 목록 (고속 경로: 우편번호만으로 팀이 정해지면 바로 완료)
    idx.zipRows = new Map();
    // v1.0.11 — 33,445배달점/873도로에서도 빠르게 찾도록 도로·본번 색인을 만든다.
    //   byRoad: 도로명 → 행들, byRoadMain: '도로명|본번' → 행들(부번 형제들)
    idx.byRoad = new Map();
    idx.byRoadMain = new Map();
    idx.byDong = new Map();
    list.forEach((r) => {
      if (r.zip) {
        const a = idx.zipRows.get(r.zip);
        if (a) a.push(r); else idx.zipRows.set(r.zip, [r]);
      }
      if (r.road) {
        const b = idx.byRoad.get(r.road);
        if (b) b.push(r); else idx.byRoad.set(r.road, [r]);        const k = r.road + '|' + r.no_from;
        const c = idx.byRoadMain.get(k);
        if (c) c.push(r); else idx.byRoadMain.set(k, [r]);
      }
      if (r.dong) {
        const d = idx.byDong.get(r.dong);
        if (d) d.push(r); else idx.byDong.set(r.dong, [r]);
      }
    });
    // 도로·동 이름 색인 — 첫 글자/둘째 글자 + 길이로 좁혀 놓으면 873개 도로에서도
    // 글자 한두 개 오독은 그대로 잡으면서 후보 찾기가 몇 배 빨라진다.
    idx.nameIdx = { first: new Map(), second: new Map(), lens: [] };
    const lens = new Set();
    const addIdx = (name, kind) => {
      if (!name) return;
      const L = name.length;
      lens.add(L);
      const push = (map, key) => {
        const a = map.get(key);
        if (a) a.push({ name, kind, len: L, dist: 0 }); else map.set(key, [{ name, kind, len: L, dist: 0 }]);
      };
      push(idx.nameIdx.first, name[0] + '|' + L);
      if (L > 1) push(idx.nameIdx.second, name[1] + '|' + L);
    };
    idx.roads.forEach((n) => addIdx(n, 'road'));
    idx.dongs.forEach((n) => addIdx(n, 'dong'));
    idx.nameIdx.lens = Array.from(lens).sort((a, b) => a - b);
  }

  // ── 배분표 3단 구조 ─────────────────────────────────────
  //   ① 내장 우편번호 DB  →  ② 공용 수정분(overrides, 모든 사용자)  →  ③ 내 미반영 수정분(draft)
  //   행을 구분하는 열쇠: 도로명 + 시작·끝번호 + 홀짝
  let BASE = [];
  function baseRows() {
    if (!BASE.length) BASE = normalizeRows(builtinRows());
    return BASE;
  }
  function rowKey(r) {
    return `${r.road}|${r.no_from}|${r.no_to}|${r.odd || 0}|${r.sub || 0}`;
  }
  // 본번-부번 표기 — 부번이 0이면 본번만("15"), 있으면 "15-13"
  function bunji(r) {
    const a = Number(r && r.no_from) || 0;
    const s = Number(r && r.sub) || 0;
    return s ? `${a}-${s}` : String(a);
  }
  function bunjiRange(r) {
    if (r && r.no_to && r.no_to !== r.no_from) {
      const s = Number(r.sub) || 0;
      return bunji(r) + (s ? '' : `~${r.no_to}`);
    }
    return bunji(r);
  }
  function emptyPatch() { return { keys: {}, added: [], deleted: [] }; }

  function normPatch(p) {
    const out = emptyPatch();
    if (!p || typeof p !== 'object') return out;
    if (p.keys && typeof p.keys === 'object') {
      Object.keys(p.keys).forEach((k) => {
        const v = p.keys[k];
        if (!v || typeof v !== 'object') return;
        const clean = {};
        OV_FIELDS.forEach((f) => {
          if (v[f] === undefined || v[f] === null) return;
          const s = String(v[f]);
          // 특이사항은 메모처럼 길게(여러 줄) 쓸 수 있다 — 나머지 칸은 지금까지처럼 60자
          if (s.length > (f === 'note' ? 400 : 60)) return;
          clean[f] = OV_NUM_FIELDS[f] ? (parseInt(s, 10) || 0) : s.trim();
        });
        const key = String(k).slice(0, 90);
        if (Object.keys(clean).length && key) out.keys[key] = clean;
      });
    }
    if (Array.isArray(p.added)) {
      p.added.slice(0, 3000).forEach((r) => {
        if (!r || typeof r !== 'object') return;
        const one = normalizeRows([r])[0];
        if (one) out.added.push(one);
      });
    }
    if (Array.isArray(p.deleted)) {
      const seen = new Set();
      p.deleted.slice(0, 8000).forEach((k) => {
        const s = String(k || '').slice(0, 90);
        if (s && !seen.has(s)) { seen.add(s); out.deleted.push(s); }
      });
    }
    return out;
  }

  // v1.0.11 — 예전(구간) 배분표 키를 개별 배달점으로 옮긴다.
  //   v1.0.10 까지의 키는 "도로명|시작|끝|홀짝" 이었다(배달점 키는 "도로명|본번|끝|홀짝|부번").
  //   현장에서 만들어 둔 공용·내 수정분이 새 자료에서도 그대로 먹도록, 구간 키는
  //   그 구간에 들어가는 개별 배달점 전부에 적용한다.
  function isLegacyKey(k) {
    return typeof k === 'string' && k.split('|').length === 4;
  }
  function legacyHits(k, r) {
    const f = String(k).split('|');
    if (f.length !== 4) return false;
    if (f[0] !== r.road) return false;
    const a = parseInt(f[1], 10), b = parseInt(f[2], 10), odd = parseInt(f[3], 10) || 0;
    if (isNaN(a) || isNaN(b)) return false;
    const n = Number(r.no_from) || 0;
    if (n < Math.min(a, b) || n > Math.max(a, b)) return false;
    if (odd === 1) return n % 2 === 1;
    if (odd === 2) return n % 2 === 0;
    return true;
  }

  function applyPatch(baseList, patch) {
    const p = normPatch(patch);
    const dead = new Set(p.deleted);
    const legacyKeys = Object.keys(p.keys).filter(isLegacyKey);
    const legacyDel = p.deleted.filter(isLegacyKey);
    const out = [];
    baseList.forEach((r) => {
      const k = rowKey(r);
      if (dead.has(k)) return;
      if (legacyDel.some((lk) => legacyHits(lk, r))) return;
      const c = Object.assign({}, r);
      if (p.keys[k]) Object.assign(c, p.keys[k]);
      legacyKeys.forEach((lk) => { if (legacyHits(lk, r)) Object.assign(c, p.keys[lk]); });
      c.gu = guCode(c.team, c.gu);            // 예전 "1구" 표기가 들어와도 5자리 코드로 맞춘다
      c.name = nameForGu(c.gu, c.name);       // 담당은 이름 그대로(정석호), 비었을 때만 집배구 뒤 3자리
      out.push(c);
    });
    p.added.forEach((r) => out.push(Object.assign({}, r)));
    return out;
  }

  function computePatch(baseList, curList) {
    const baseMap = new Map();
    baseList.forEach((r) => baseMap.set(rowKey(r), r));
    const curMap = new Map();
    curList.forEach((r) => curMap.set(rowKey(r), r));
    const p = emptyPatch();
    baseMap.forEach((r, k) => { if (!curMap.has(k)) p.deleted.push(k); });
    curMap.forEach((r, k) => {
      const b = baseMap.get(k);
      if (!b) { p.added.push(Object.assign({}, r)); return; }
      const d = {};
      OV_FIELDS.forEach((f) => {
        if (String(r[f] == null ? '' : r[f]) !== String(b[f] == null ? '' : b[f])) d[f] = r[f];
      });
      if (Object.keys(d).length) p.keys[k] = d;
    });
    return p;
  }

  function mergePatches(a, b) {
    const A = normPatch(a), B = normPatch(b);
    const out = emptyPatch();
    Object.assign(out.keys, A.keys);
    Object.keys(B.keys).forEach((k) => { out.keys[k] = Object.assign({}, out.keys[k] || {}, B.keys[k]); });
    const dead = new Set(A.deleted.concat(B.deleted));
    Object.keys(B.keys).forEach((k) => dead.delete(k));
    const added = [];
    const seen = new Set();
    A.added.concat(B.added).forEach((r) => {
      const k = rowKey(r);
      if (dead.has(k) || seen.has(k)) return;
      seen.add(k); added.push(r); dead.delete(k);
    });
    out.added = added;
    out.deleted = Array.from(dead);
    return out;
  }

  function patchSize(p) {
    const x = normPatch(p);
    return Object.keys(x.keys).length + x.added.length + x.deleted.length;
  }

  function mergedBase() { return applyPatch(baseRows(), shared); }
  function hasDraft() { return patchSize(draft) > 0; }

  function readStoredShared() {
    try {
      const j = JSON.parse(localStorage.getItem(K_SHARED) || 'null');
      if (j && j.overrides) {
        sharedMeta = { state: 'cached', updated: j.updated || '', error: '', at: j.at || '' };
        return normPatch(j.overrides);
      }
    } catch (e) {}
    return emptyPatch();
  }
  function readStoredDraft() {
    try {
      const j = JSON.parse(localStorage.getItem(K_DRAFT) || 'null');
      if (j) return normPatch(j.patch || j);
    } catch (e) {}
    return emptyPatch();
  }
  function persistShared() {
    try {
      localStorage.setItem(K_SHARED, JSON.stringify({ overrides: shared, updated: sharedMeta.updated || '', at: sharedMeta.at || '' }));
    } catch (e) {}
  }
  function persistDraft() {
    try {
      if (patchSize(draft)) localStorage.setItem(K_DRAFT, JSON.stringify({ patch: draft }));
      else localStorage.removeItem(K_DRAFT);
    } catch (e) { setStatus('저장 공간이 부족해 이번 실행에만 적용합니다', 'err'); }
  }

  function loadData() {
    baseRows();
    shared = readStoredShared();
    draft = readStoredDraft();
    // 예전 버전(기기 전체 주소표 저장)이 남아 있으면 내 수정분(draft)만 뽑아 옮긴다
    try {
      const old = JSON.parse(localStorage.getItem(K_DATA) || 'null');
      if (!patchSize(draft) && old) {
        let list = null;
        if (old && old.data && Array.isArray(old.data.rows)) list = expandCompact(old.data);
        else if (old && Array.isArray(old.rows)) list = old.rows;
        if (list && list.length) { draft = computePatch(mergedBase(), normalizeRows(list)); persistDraft(); }
        localStorage.removeItem(K_DATA);
      }
    } catch (e) {}
    rebuildRows();
    dataInfo = { source: 'base', savedAt: null, fileName: '' };
    renderDataMeta();
    buildTeamSelect();
  }

  function rebuildRows() {
    rows = applyPatch(mergedBase(), draft);
    rebuildIndex(rows);
  }

  // 행 전체를 새로 받았을 때(CSV·JSON 불러오기) — 내 수정분(draft)만 다시 계산해 둔다
  function saveUserData(list, fileName) {
    const clean = normalizeRows(list);
    rows = clean;
    rebuildIndex(rows);
    draft = computePatch(mergedBase(), rows);
    persistDraft();
    dataInfo = { source: 'user', savedAt: new Date().toISOString(), fileName: fileName || dataInfo.fileName || '' };
    renderDataMeta(); buildTeamSelect(); renderAdminStatus();
  }

  function fmtStamp(iso) {
    const t = iso ? new Date(iso) : null;
    if (!t || isNaN(t.getTime())) return '';
    const p = (n) => String(n).padStart(2, '0');
    return `${t.getFullYear()}-${p(t.getMonth() + 1)}-${p(t.getDate())} ${p(t.getHours())}:${p(t.getMinutes())}`;
  }

  function renderDataMeta() {
    const el2 = $('#dataMeta');
    if (!el2) return;
    const ver = (BUILTIN.meta && BUILTIN.meta.version) ? BUILTIN.meta.version : '';
    const ds = patchSize(draft), ss = patchSize(shared);
    const lines = [`🏣 <b>우편번호 ${rows.length.toLocaleString()}건</b> · 구로구·금천구 ${idx.roads.length.toLocaleString()}개 도로명 · 우정사업본부 DB ${ver} 고시`];
    if (ss) lines.unshift(`☁️ <b>공용 배분표 ${ss.toLocaleString()}건 반영</b>${sharedMeta.updated ? ' · ' + fmtStamp(sharedMeta.updated) + ' 업데이트' : ''}`);
    if (ds) lines.unshift(`✏️ <b>내 수정 ${ds.toLocaleString()}건</b> — 이 기기에만 적용 중 · [⚙️ 주소·코스 관리] → [☁️ 전체 사용자에게 반영]을 누르면 모두에게 적용됩니다`);
    if (!ss && !ds) lines.push('팀·집배구·코스·순로는 <b>시연 초기값</b>입니다. 관리자 수정은 모든 사용자에게 함께 적용됩니다');
    el2.innerHTML = lines.join('<br>');
  }

  function renderAdminStatus() {
    const box = $('#admStatus'), txt = $('#admStatusText');
    if (!box || !txt) return;
    const ds = patchSize(draft), ss = patchSize(shared);
    const parts = [];
    if (sharedMeta.state === 'live') parts.push(`☁️ 공용 배분표 최신 (${fmtStamp(sharedMeta.updated) || '업데이트 시각 없음'}) · 반영 ${ss.toLocaleString()}건`);
    else if (sharedMeta.state === 'cached') parts.push(`☁️공용 배분표 ${ss.toLocaleString()}건 (기기에 저장된 사본${sharedMeta.at ? ' · ' + fmtStamp(sharedMeta.at) : ''})`);
    else if (sharedMeta.state === 'error') parts.push(`⚠ 공용 배분표를 불러오지 못했습니다 — 지금은 기기 사본으로 안내합니다`);
    else if (sharedMeta.state === 'saved') parts.push(`✅ 저장됨 — ${fmtStamp(sharedMeta.updated)} · 모든 사용자에게 반영 ${ss.toLocaleString()}건`);
    else parts.push('공용 배분표 없음 — 지금은 내장 기본값입니다');
    if (ds) parts.push(`✏️ 내 수정 ${ds.toLocaleString()}건 (아직 전체 반영 전)`);
    txt.textContent = parts.join(' · ');
    box.className = 'adm-status' + (sharedMeta.state === 'error' ? ' err' : ds ? ' warn' : ' on');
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

  /**
   * 같은 길이 두 이름이 "한 글자만 다른가" — 다르면 1, 같으면 0, 아니면 99.
   * v1.0.11 — 한글 자리를 기호·숫자로(또는 그 반대로) '고쳐 읽지' 않는다.
   *   "구로중앙로 25-3" 의 '-' 를 "구로중앙로25길" 의 '길' 로 보정해 버리면
   *   엉뚱한 도로로 안내하게 된다(실제로 그런 오답이 났다).
   */
  function oneCharOff(a, b) {
    if (a.length !== b.length) return 99;
    let d = 0;
    for (let i = 0; i < a.length; i++) {
      if (a[i] === b[i]) continue;
      const ha = /[\uAC00-\uD7A3]/.test(a[i]), hb = /[\uAC00-\uD7A3]/.test(b[i]);
      if (ha !== hb) return 99;
      if (++d > 1) return 99;
    }
    return d;
  }

  // 한글 글자 사이의 닮은 정도 — OCR 오타 후보가 여러 개일 때 더 비슷한 글자를 고른다(v1.0.8)
  //  예) '고척로27머길' 은 '고척로27마길'·'고척로27가길' 과 모두 1글자 차이 — 초성·중성·종성이 같은 '마길'을 고른다.
  function jamoOf(ch) {
    const code = ch.charCodeAt(0);
    if (code < 0xAC00 || code > 0xD7A3) return null;
    const i = code - 0xAC00;
    return { cho: Math.floor(i / 588), jung: Math.floor((i % 588) / 28), jong: i % 28 };
  }
  function nameSim(a, b) {
    if (a.length !== b.length) return 0;
    let s = 0;
    for (let i = 0; i < a.length; i++) {
      if (a[i] === b[i]) continue;
      const A = jamoOf(a[i]), B = jamoOf(b[i]);
      if (!A || !B) continue;
      s += (A.cho === B.cho ? 2 : 0) + (A.jung === B.jung ? 2 : 0) + (A.jong === B.jong ? 1 : 0);
    }
    return s;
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

  // v1.0.8 — 도로명 후보 고르기
  //  예전에는 도로명 목록 순서대로 훑으면서 자리를 먼저 차지한 이름이 이겨서,
  //  '고척로27마길'(정확) 이 있는데도 목록에서 앞선 '고척로27가길'(1글자 차이)이 먼저 잡혔다.
  //  이제는 후보를 모두 모아 **정확 일치를 무조건 먼저**, 그 다음 긴 이름 → 앞쪽 위치 순으로 고르고,
  //  정확 일치가 없을 때만(실제 OCR 오타) 1글자 보정을 쓴다.
  function findCandidates(text) {
    const c = compactText(text);
    if (!c) return [];
    const raw = [];
    const ni = idx.nameIdx;
    if (!ni || !ni.lens.length) return raw;
    // v1.0.11 — 길이·첫글자/둘째글자 색인으로 후보를 좁힌다.
    //   같은 길이의 창끼리 비교하므로 1글자 차이는 곧 '한 글자 치환'이다 —
    //   한 글자만 달라도 앞 두 글자 중 하나는 반드시 같아서 이 색인으로 빠짐없이 잡힌다.
    for (const L of ni.lens) {
      if (L > c.length) continue;
      const limit = L <= 3 ? 0 : 1;
      for (let i = 0; i + L <= c.length; i++) {
        const win = c.substr(i, L);
        if (!/[\uAC00-\uD7A3]/.test(win)) continue;
        const seen = new Set();
        const tryName = (o) => {
          if (seen.has(o.name)) return;
          seen.add(o.name);
          let d = 0;
          if (win !== o.name) {
            if (limit === 0) return;           // 짧은 이름은 오타 보정하지 않는다
            d = oneCharOff(win, o.name);
            if (d > 1) return;
          }
          raw.push({ kind: o.kind, name: o.name, dist: d, at: i, len: L });
        };
        const a = ni.first.get(win[0] + '|' + L);
        if (a) a.forEach(tryName);
        if (L > 1) {
          const b = ni.second.get(win[1] + '|' + L);
          if (b) b.forEach(tryName);
        }
      }
    }
    // 긴 이름 먼저(도로명 안의 번지가 다른 도로명에 먹히지 않게) → 같은 길이면 정확 일치 먼저
    // → 오타 보정 후보가 여럿이면 더 닮은 글자(한글 초·중·종성) → 앞쪽 위치
    raw.forEach((r) => { if (r.dist > 0) r.sim = nameSim(c.substr(r.at, r.len), r.name); });
    raw.sort((a, b) => (b.len - a.len) || (a.dist - b.dist) || ((b.sim || 0) - (a.sim || 0)) || (a.at - b.at));
    const used = new Uint8Array(c.length);
    const out = [];
    for (const cand of raw) {
      const end = cand.at + cand.len;
      let free = true;
      for (let k = cand.at; k < end; k++) { if (used[k]) { free = false; break; } }
      if (!free) continue;
      const num = readNumberAt(c, end);
      // v1.0.12 — 1글자 보정으로 찾은 이름 뒤에 건물번호가 없으면 자리를 비켜 준다.
      //  '개봉로 20 (개봉동) 301호' 의 '개봉로20개' 를 '개봉로20길'(1글자 차이)로 보정해 그 자리를
      //  차지하면, 진짜 '개봉로 20' 을 찾지 못하고 엉뚱한 도로(개봉로20길)의 순로를 안내하게 된다.
      if (cand.dist > 0 && !num) continue;
      for (let k = cand.at; k < end; k++) used[k] = 1;
      out.push({ kind: cand.kind, name: cand.name, dist: cand.dist, at: cand.at, num });
    }
    out.sort((a, b) => a.at - b.at);
    return out;
  }

  function parityOk(r, n) {
    if (!r.odd) return true;                     // 0 = 홀짝 구분 없음
    return r.odd === 1 ? (n % 2 === 1) : (n % 2 === 0);
  }

  function scoreCandidate(cand, zips) {
    const zipHit = (r) => !!(zips && r.zip && zips.has(r.zip));
    if (cand.kind === 'road') {
      const same = (idx.byRoad && idx.byRoad.get(cand.name)) || [];
      if (!same.length) return null;
      if (cand.num) {
        const main = cand.num.main;
        const sub = (cand.num.sub == null || cand.num.sub < 0) ? -1 : cand.num.sub;
        // ① 본번-부번 **정확 일치**가 가장 먼저다 (v1.0.11 — 개별 배달점 단위)
        const fam = idx.byRoadMain.get(cand.name + '|' + main);
        if (fam && fam.length) {
          let hit = null;
          if (sub >= 0) hit = fam.find((r) => (Number(r.sub) || 0) === sub) || null;
          if (!hit) hit = fam.find((r) => !(Number(r.sub) || 0)) || null;   // 부번 없는 대표 배달점
          if (!hit) hit = pickGuRow(fam);
          const exactSub = sub >= 0 && (Number(hit.sub) || 0) === sub;
          return {
            row: hit, type: 'road',
            // 부번까지 맞으면 가장 높은 점수, 본번만 맞으면 조금 낮게
            score: (exactSub ? 120 : (fam.length === 1 ? 118 : 108)) - cand.dist * 8 + (zipHit(hit) ? 15 : 0),
            // 표시는 '읽힌 그대로' — 부번을 안 적었으면 본번만 보여 준다
            label: `${cand.name} ${sub >= 0 ? main + '-' + sub : main}`
          };
        }
        // ② 아직 구간(시작~끝)으로 된 표면 그 구간 안에서 찾는다
        const inRange = same.filter((r) => main >= r.no_from && main <= r.no_to && parityOk(r, main));
        if (inRange.length) {
          // 같은 번지가 여러 구간에 걸리면 홀짝을 맞춘 행을, 그래도 같으면 내 집배구 행을 고른다
          const best = pickGuRow(inRange);
          return {
            row: best, type: 'road',
            score: 100 - cand.dist * 8 + (zipHit(best) ? 15 : 0),
            label: `${cand.name} ${main}`
          };
        }
        // 같은 도로의 가장 가까운 구간으로 (범위 밖)
        let best = null, gapMin = 1e9;
        same.forEach((r) => {
          if (!parityOk(r, main)) return;
          const gap = Math.min(Math.abs(main - r.no_from), Math.abs(main - r.no_to));
          if (gap < gapMin) { gapMin = gap; best = r; }
        });
        if (best) {
          return {
            row: best, type: 'road-near',
            score: 52 - Math.min(20, gapMin) - cand.dist * 5 + (zipHit(best) ? 12 : 0),
            label: `${cand.name} ${main}`
          };
        }
      }
      const pick = same.find(zipHit) || pickMineRow(same) || same[0];
      return { row: pick, type: 'road-only', score: 40 - cand.dist * 5 + (zipHit(pick) ? 15 : 0), label: cand.name };
    }
    // 동 + 번지
    const same = rows.filter((r) => r.dong === cand.name);
    if (!same.length) return null;
    if (cand.num) {
      const inRange = same.filter((r) => cand.num.main >= r.jibun_from && cand.num.main <= r.jibun_to && r.jibun_to > 0);
      if (inRange.length) {
        const best = inRange.find(zipHit) || inRange[0];
        return { row: best, type: 'jibun', score: 72 - cand.dist * 6 + (zipHit(best) ? 12 : 0), label: `${cand.name} ${cand.num.main}` };
      }
    }
    return { row: same.find(zipHit) || pickMineRow(same) || same[0], type: 'dong-only', score: 32 - cand.dist * 5, label: cand.name };
  }

  // 홀짝이 맞는 행을 우선하고, 같으면 내 집배구 행을 고른다(내 집배구를 정한 경우에만)
  function pickGuRow(list) {
    const od = list.filter((r) => r.odd);
    const pool = od.length ? od : list;
    const mine = myGuOn() ? pool.filter((r) => guState(r) === 'mine') : [];
    return (mine.length ? mine : pool)[0];
  }
  function pickMineRow(list) {
    return myGuOn() ? (list.find((r) => guState(r) === 'mine') || null) : null;
  }

  // 우편번호 5자리 — 주소표에 있는 번호만 판독 보조로 쓴다
  function findZips(text) {
    const out = new Set();
    const hits = String(text || '').match(/\b\d{5}\b/g) || [];
    hits.forEach((z) => { if (idx.zips.has(z)) out.add(z); });
    return out;
  }

  function getLines(ocr) {
    const lines = [];
    const pushLine = (text, conf, box, words) => {
      if (!text || !text.trim()) return;
      const b = box && box.x1 != null ? { x0: box.x0, y0: box.y0, x1: box.x1, y1: box.y1 } : null;
      // 한 줄에 떨어진 두 주소가 같이 읽히는 경우가 많아, 단어 사이 간격으로 잘게 나눈 덩어리도 만든다
      const chunks = [];
      if (Array.isArray(words) && words.length) {
        let cur = null;
        words.forEach((w) => {
          if (!w || !w.bbox) return;
          const wb = { x0: w.bbox.x0, y0: w.bbox.y0, x1: w.bbox.x1, y1: w.bbox.y1 };
          const h = Math.max(6, wb.y1 - wb.y0);
          if (cur && wb.x0 - cur.box.x1 < h * 1.4) {
            cur.text += (cur.text ? ' ' : '') + (w.text || '');
            cur.box = {
              x0: Math.min(cur.box.x0, wb.x0), y0: Math.min(cur.box.y0, wb.y0),
              x1: Math.max(cur.box.x1, wb.x1), y1: Math.max(cur.box.y1, wb.y1)
            };
          } else {
            cur = { text: (w.text || ''), box: wb };
            chunks.push(cur);
          }
        });
      }
      lines.push({ text, conf: conf || 0, h: b ? Math.max(1, b.y1 - b.y0) : 0, top: b ? b.y0 : 0, box: b, chunks });
    };
    if (ocr && Array.isArray(ocr.lines) && ocr.lines.length) {
      ocr.lines.forEach((l) => pushLine(l.text, l.confidence, l.bbox, l.words));
      return lines;
    }
    if (ocr && Array.isArray(ocr.blocks)) {
      ocr.blocks.forEach((b) => (b.paragraphs || []).forEach((p) => (p.lines || []).forEach((l) => {
        pushLine(l.text, l.confidence, l.bbox, l.words);
      })));
      if (lines.length) return lines;
    }
    String((ocr && ocr.text) || '').split(/\r?\n/).forEach((t) => pushLine(t, 0, null, null));
    return lines;
  }

  // ── 수취인(받는 사람) 주소 영역 자동 판별 ──────────────────
  //  봉투 전체가 화면에 들어와도 받는 사람 주소만 골라 낸다.
  const RECIPIENT_RE = /(받는\s*사람|받는분|받으실\s*분|수취인|수신인|수신\s*[:：]|귀하|받는이)/;
  const SENDER_MARK_RE = /(보내\s*는\s*사람|보낸\s*사람|보내는분|발신인?|송신인?|반송처|반송\s*주소|우편요금|요금별납|별납|성명\s*[:：]|인\s*[:：])/;
  const NOISE_RE = /(우편번호\s*\d{5}|\d{4}\s*[.년]\s*\d{1,2}\s*[.월]|소인|우표)/;

  function boxUnion(a, b) {
    if (!a) return b; if (!b) return a;
    return { x0: Math.min(a.x0, b.x0), y0: Math.min(a.y0, b.y0), x1: Math.max(a.x1, b.x1), y1: Math.max(a.y1, b.y1) };
  }

  function detectRecipientRegion(ocr, W, H) {
    const lines = getLines(ocr).filter((l) => l.box);
    if (lines.length < 1) return null;

    let senderLabel = null, recipientLabel = null;
    lines.forEach((ln) => {
      if (!recipientLabel && RECIPIENT_RE.test(ln.text)) recipientLabel = ln;
      if (!senderLabel && SENDER_MARK_RE.test(ln.text)) senderLabel = ln;
    });

    // 발신(보내는 사람) 쪽으로 보이는 줄은 크게 깎는다 — 완전히 버리지 않고 감점만 해서
    // 받는 사람 글씨가 더 크면 이길 수 있게 둔다.
    const senderPenalty = (ln) => {
      if (SENDER_MARK_RE.test(ln.text)) return -260;
      if (!senderLabel || ln === senderLabel) return 0;
      const b = ln.box, s = senderLabel.box;
      const nearLeft = Math.abs(b.x0 - s.x0) < W * 0.06;
      const below = b.y0 > s.y0 - ln.h * 0.5 && b.y0 < s.y1 + senderLabel.h * 3.2;
      const smaller = ln.h <= senderLabel.h * 1.6;      // 발신 주소는 보통 더 작은 글씨
      return (nearLeft && below && smaller) ? -180 : 0;
    };

    // 후보 단위: 줄 안에서 간격으로 나뉜 덩어리(두 주소가 한 줄에 있을 때 유리)
    const units = [];
    lines.forEach((ln) => {
      if (ln.chunks && ln.chunks.length > 1) {
        ln.chunks.forEach((c) => units.push({
          text: c.text, box: c.box, h: Math.max(6, c.box.y1 - c.box.y0), conf: ln.conf, line: ln
        }));
      } else if (ln.box) {
        units.push({ text: ln.text, box: ln.box, h: ln.h, conf: ln.conf, line: ln });
      }
    });

    const cands = [];
    units.forEach((u) => {
      const cs = findCandidates(u.text);
      if (!cs.length) return;
      const zips = findZips(u.text);
      let sc = 0;
      cs.forEach((c) => { const v = scoreCandidate(c, zips); if (v && v.score > sc) sc = v.score; });
      if (!sc) return;
      // 글자가 클수록, 확신이 높을수록, 받는 사람 표지 가까울수록 우선
      let bonus = Math.min(60, u.h * 0.9) + Math.min(20, u.conf * 0.2);
      if (recipientLabel) {
        const dy = u.box.y0 - recipientLabel.box.y1;
        if (dy > -recipientLabel.h && dy < recipientLabel.h * 6) bonus += 45;
      }
      if (zips.size) bonus += 8;
      if (NOISE_RE.test(u.text)) bonus -= 30;
      const total = sc + bonus + senderPenalty({ text: u.text, box: u.box, h: u.h, conf: u.conf });
      if (total > 30) cands.push({ ln: u, score: total });
    });
    if (!cands.length) return null;

    cands.sort((a, b) => a.ln.box.y0 - b.ln.box.y0);
    const groups = [];
    cands.forEach((c) => {
      const g = groups.find((g2) => {
        const last = g2.items[g2.items.length - 1].ln.box;
        const lastH = Math.max(6, last.y1 - last.y0);
        const gapY = c.ln.box.y0 - last.y1;
        const gapX = Math.max(0, Math.max(c.ln.box.x0 - last.x1, last.x0 - c.ln.box.x1));
        const nearX = gapX < Math.max(26, c.ln.h * 2.2);
        return gapY < Math.max(lastH, c.ln.h) * 1.8 && gapY > -Math.max(lastH, c.ln.h) * 0.6 && nearX;
      });
      if (g) { g.items.push(c); g.box = boxUnion(g.box, c.ln.box); }
      else groups.push({ items: [c], box: Object.assign({}, c.ln.box) });
    });

    let best = null;
    groups.forEach((g) => {
      const top = g.items.reduce((a, c) => Math.max(a, c.score), 0);
      const tall = Math.max.apply(null, g.items.map((c) => c.ln.h));
      const total = top + tall * 1.2 + g.items.length * 6;
      if (!best || total > best.total) best = { box: g.box, total, items: g.items.length, score: top };
    });
    if (!best) return null;

    const padX = Math.max(12, (best.box.x1 - best.box.x0) * 0.06);
    const padY = Math.max(10, (best.box.y1 - best.box.y0) * 0.35);
    const box = {
      x0: Math.max(0, best.box.x0 - padX), y0: Math.max(0, best.box.y0 - padY),
      x1: Math.min(W, best.box.x1 + padX), y1: Math.min(H, best.box.y1 + padY)
    };
    return { box, score: best.score, lines: best.items, sender: senderLabel ? senderLabel.text : '' };
  }

  // ── 초고속 텍스트 블록 탐지 (Canvas 전용 · 10~30ms) ────────
  //  봉투 전체를 작은 화면(기본 384px)으로 줄여 그레이스케일 → 가로 차분 에지 →
  //  세로획 필터 → 행 단위 연결요소 → 글자/줄/블록 묶기 순서로 돌려
  //  "글자가 가장 크고 여러 줄이 모인 덩어리" = 받는 사람 주소 후보를 찾는다.
  //  OCR 을 돌리기 전에 영역만 먼저 잡아 두어 판독을 1회로 줄이는 것이 목적.
  const FAST_DETECT = {
    W: 384,            // 작업 해상도(가로)
    minGlyphArea: 5,   // 글자 후보 최소 픽셀 수
    minLineFill: 0.13, // 줄 안 글자 채움 비율(원·테두리 같은 가는 선 제거)
    maxGlyphW: 0.45,   // 화면 폭 대비 이보다 넓은 연결요소는 배경선
    maxGlyphH: 0.35
  };

  function fastTextBlocks(el, opt) {
    opt = opt || {};
    const t0 = (performance.now ? performance.now() : Date.now());
    const sw = el.naturalWidth || el.videoWidth || el.width;
    const sh = el.naturalHeight || el.videoHeight || el.height;
    if (!sw || !sh) return { blocks: [], ms: 0, w: 0, h: 0 };
    const w = opt.W || FAST_DETECT.W;
    const h = Math.max(16, Math.round(sh * (w / sw)));
    const cv = document.createElement('canvas');
    cv.width = w; cv.height = h;
    const cx = cv.getContext('2d', { willReadFrequently: true });
    cx.drawImage(el, 0, 0, w, h);
    let img;
    try { img = cx.getImageData(0, 0, w, h); } catch (e) { return { blocks: [], ms: 0, w: w, h: h }; }
    const d = img.data, n = w * h;
    const g = new Uint8Array(n);
    for (let i = 0, p = 0; i < n; i++, p += 4) g[i] = (d[p] * 77 + d[p + 1] * 150 + d[p + 2] * 29) >> 8;
    // 가로 차분(세로획) 에지
    const dx = new Uint8Array(n);
    for (let y = 0; y < h; y++) {
      const r = y * w;
      for (let x = 1; x < w - 1; x++) {
        const v = g[r + x + 1] - g[r + x - 1];
        dx[r + x] = v < 0 ? -v : v;
      }
    }
    // 오쓰 임계값
    const hist = new Uint32Array(256);
    for (let i = 0; i < n; i++) hist[dx[i]]++;
    let total = n, sum = 0;
    for (let v = 0; v < 256; v++) sum += v * hist[v];
    let sumB = 0, wB = 0, best = -1, T = 24;
    for (let v = 0; v < 256; v++) {
      wB += hist[v]; if (!wB) continue;
      const wF = total - wB; if (!wF) break;
      sumB += v * hist[v];
      const mB = sumB / wB, mF = (sum - sumB) / wF;
      const btw = wB * wF * (mB - mF) * (mB - mF);
      if (btw > best) { best = btw; T = v; }
    }
    T = Math.max(14, Math.min(70, T));
    // 세로획 필터: 2px 이상 이어진 에지런만 남긴다(가는 사선·봉투 테두리 제거)
    const ink = new Uint8Array(n);
    for (let x = 1; x < w - 1; x++) {
      let y = 0;
      while (y < h) {
        if (dx[y * w + x] > T) {
          let y2 = y;
          while (y2 < h && dx[y2 * w + x] > T) y2++;
          if (y2 - y >= 2) for (let yy = y; yy < y2; yy++) ink[yy * w + x] = 1;
          y = y2;
        } else y++;
      }
    }
    // 행 단위 런(run) 연결요소 — 글자 하나하나의 상자
    const parent = [];
    const find = (a) => { while (parent[a] !== a) { parent[a] = parent[parent[a]]; a = parent[a]; } return a; };
    const uni = (a, b) => { a = find(a); b = find(b); if (a !== b) parent[b] = a; };
    const runs = [];
    let prev = [], prevY = -9;
    for (let y = 0; y < h; y++) {
      const r = y * w;
      const cur = [];
      let x = 0;
      while (x < w) {
        if (ink[r + x]) {
          let x2 = x;
          while (x2 < w && ink[r + x2]) x2++;
          const id = runs.length;
          runs.push({ y: y, x0: x, x1: x2 - 1, id: id });
          parent.push(id);
          cur.push({ x0: x, x1: x2 - 1, id: id });
          x = x2;
        } else x++;
      }
      if (prevY === y - 1) {
        for (let i = 0; i < cur.length; i++) {
          const a = cur[i];
          for (let j = 0; j < prev.length; j++) {
            const b = prev[j];
            if (b.x1 < a.x0) continue;
            if (b.x0 > a.x1) break;
            uni(b.id, a.id);
          }
        }
      }
      prev = cur; prevY = y;
    }
    const stat = new Map();
    for (let i = 0; i < runs.length; i++) {
      const r = runs[i], root = find(r.id);
      let s = stat.get(root);
      if (!s) { s = { x0: r.x0, y0: r.y, x1: r.x1, y1: r.y, area: 0 }; stat.set(root, s); }
      if (r.x0 < s.x0) s.x0 = r.x0;
      if (r.x1 > s.x1) s.x1 = r.x1;
      if (r.y < s.y0) s.y0 = r.y;
      if (r.y > s.y1) s.y1 = r.y;
      s.area += (r.x1 - r.x0 + 1);
    }
    const glyphs = [];
    stat.forEach((s) => {
      const cw = s.x1 - s.x0 + 1, ch = s.y1 - s.y0 + 1;
      if (s.area < FAST_DETECT.minGlyphArea || ch < 2 || cw < 2) return;
      if (cw > w * FAST_DETECT.maxGlyphW || ch > h * FAST_DETECT.maxGlyphH) return;
      if (cw > ch * 3.5 || ch > cw * 3.5) return;             // 가느다란 호·선
      if (s.area / (cw * ch) < 0.12) return;
      glyphs.push({ x0: s.x0, y0: s.y0, x1: s.x1, y1: s.y1, w: cw, h: ch, area: s.area });
    });
    // 글자 → 줄
    glyphs.sort((a, b) => (a.y0 - b.y0) || (a.x0 - b.x0));
    const lines = [];
    glyphs.forEach((gl) => {
      let target = null, bestOv = 0;
      for (let i = lines.length - 1; i >= 0 && i >= lines.length - 40; i--) {
        const ln = lines[i];
        const ov = Math.min(ln.y1, gl.y1) - Math.max(ln.y0, gl.y0) + 1;
        if (ov < Math.min(ln.h, gl.h) * 0.55) continue;
        const gapX = Math.max(0, Math.max(gl.x0 - ln.x1, ln.x0 - gl.x1));
        if (gapX > Math.max(ln.h, gl.h) * 2.6) continue;
        if (ov > bestOv) { bestOv = ov; target = ln; }
      }
      if (target) {
        target.x0 = Math.min(target.x0, gl.x0); target.x1 = Math.max(target.x1, gl.x1);
        target.y0 = Math.min(target.y0, gl.y0); target.y1 = Math.max(target.y1, gl.y1);
        target.w = target.x1 - target.x0 + 1; target.h = target.y1 - target.y0 + 1;
        target.g += 1; target.area += gl.area;
      } else {
        lines.push({ x0: gl.x0, y0: gl.y0, x1: gl.x1, y1: gl.y1, w: gl.w, h: gl.h, g: 1, area: gl.area });
      }
    });
    // 같은 줄로 보이는데 두 동강 난 것(단어 사이 공백)은 다시 잇는다
    const merged = [];
    lines.forEach((ln) => {
      let hit = null;
      for (let i = merged.length - 1; i >= 0 && i >= merged.length - 30; i--) {
        const m = merged[i];
        const ov = Math.min(m.y1, ln.y1) - Math.max(m.y0, ln.y0) + 1;
        if (ov < Math.min(m.h, ln.h) * 0.6) continue;
        const gapX = Math.max(0, Math.max(ln.x0 - m.x1, m.x0 - ln.x1));
        if (gapX > Math.max(m.h, ln.h) * 2.0) continue;
        hit = m; break;
      }
      if (hit) {
        hit.x0 = Math.min(hit.x0, ln.x0); hit.x1 = Math.max(hit.x1, ln.x1);
        hit.y0 = Math.min(hit.y0, ln.y0); hit.y1 = Math.max(hit.y1, ln.y1);
        hit.w = hit.x1 - hit.x0 + 1; hit.h = hit.y1 - hit.y0 + 1;
        hit.g += ln.g; hit.area += ln.area;
      } else merged.push(ln);
    });
    // 글자 비율이 너무 낮은 줄(원·테두리)은 버린다
    const textLines = merged.filter((ln) => {
      ln.fill = ln.area / Math.max(1, ln.w * ln.h);
      return ln.fill >= FAST_DETECT.minLineFill && ln.w >= w * 0.05;
    });
    // 줄 → 블록(같은 x 대역에서 위아래로 붙은 줄)
    textLines.sort((a, b) => (a.y0 - b.y0) || (a.x0 - b.x0));
    const blocks = [];
    textLines.forEach((ln) => {
      let target = null;
      for (let i = blocks.length - 1; i >= 0 && i >= blocks.length - 40; i--) {
        const b = blocks[i];
        const gap = ln.y0 - b.y1;
        const hmax = Math.max(b.lh, ln.h);
        const ov = Math.min(ln.x1, b.x1) - Math.max(ln.x0, b.x0);
        const ovr = ov / Math.max(1, Math.min(ln.w, b.w));
        if (gap <= hmax * 0.85 && gap > -hmax * 1.8 && ovr > 0.25) { target = b; break; }
      }
      if (target) {
        target.x0 = Math.min(target.x0, ln.x0); target.x1 = Math.max(target.x1, ln.x1);
        target.y0 = Math.min(target.y0, ln.y0); target.y1 = Math.max(target.y1, ln.y1);
        target.lines += 1; target.g += ln.g; target.lh = Math.max(target.lh, ln.h);
        target.w = target.x1 - target.x0 + 1; target.h = target.y1 - target.y0 + 1;
        target.fillSum += ln.fill;
      } else {
        blocks.push({ x0: ln.x0, y0: ln.y0, x1: ln.x1, y1: ln.y1, w: ln.w, h: ln.h, lh: ln.h, lines: 1, g: ln.g, fillSum: ln.fill });
      }
    });
    blocks.forEach((b) => {
      const cy = (b.y0 + b.y1) / 2 / h;
      const cx2 = (b.x0 + b.x1) / 2 / w;
      let s = Math.pow(b.lh, 1.5) * (1 + 0.22 * (b.lines - 1)) * Math.min(1, b.g / 6);
      if (cy < 0.15) s *= 0.2;                       // 우편번호 칸·우표 줄
      else if (cy < 0.22) s *= 0.55;
      if (cx2 > 0.62 && cy < 0.34) s *= 0.45;         // 오른쪽 위 = 소인·우표 자리
      if (b.lines === 1 && b.w < w * 0.35) s *= 0.5;   // 짧은 한 줄
      if (b.w < w * 0.12 || b.h < 4) s *= 0.35;
      if (b.g < 3) s *= 0.4;
      if (b.fillSum / b.lines < 0.18) s *= 0.6;
      b.score = s;
    });
    blocks.sort((a, b) => b.score - a.score);
    return {
      blocks: blocks.slice(0, 4).map((b) => ({
        score: b.score, lines: b.lines, glyphs: b.g, lh: b.lh,
        x0: b.x0, y0: b.y0, x1: b.x1, y1: b.y1
      })),
      w: w, h: h, T: T,
      ms: +((performance.now ? performance.now() : Date.now()) - t0).toFixed(1)
    };
  }

  // 탐지 결과(작업 좌표) → 실제 캔버스 좌표 + 여유 패딩
  function fastRecipient(shot) {
    const det = fastTextBlocks(shot.canvas);
    if (!det.blocks.length) return { box: null, det: det, ms: det.ms };
    const top = det.blocks[0];
    const kx = shot.canvas.width / det.w, ky = shot.canvas.height / det.h;
    const bw = (top.x1 - top.x0 + 1) * kx, bh = (top.y1 - top.y0 + 1) * ky;
    const padX = Math.max(8, bw * 0.07), padY = Math.max(6, bh * 0.22);
    const box = {
      x0: Math.max(0, top.x0 * kx - padX), y0: Math.max(0, top.y0 * ky - padY),
      x1: Math.min(shot.canvas.width, (top.x1 + 1) * kx + padX),
      y1: Math.min(shot.canvas.height, (top.y1 + 1) * ky + padY)
    };
    return { box: box, score: top.score, top: top, det: det, ms: det.ms };
  }

  // 잘라 낸 영역을 키워서 2차 판독
  function cropCanvas(src, box, upTo) {
    const w = box.x1 - box.x0, h = box.y1 - box.y0;
    const targetW = Math.min(1600, Math.max(900, w));
    const scale = Math.max(1, Math.min(upTo || 3, targetW / Math.max(1, w)));
    const c = document.createElement('canvas');
    c.width = Math.max(1, Math.round(w * scale));
    c.height = Math.max(1, Math.round(h * scale));
    const ctx = c.getContext('2d', { willReadFrequently: true });
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    if (ctx.filter !== undefined) ctx.filter = 'contrast(1.12) brightness(1.03)';
    ctx.drawImage(src, box.x0, box.y0, w, h, 0, 0, c.width, c.height);
    if (ctx.filter !== undefined) ctx.filter = 'none';
    preprocess(ctx, c.width, c.height);
    return c;
  }

  const SENDER_RE = /(보내|보낸|발신|송신|성명\s*[:：]|인\s*[:：])/;

  // ── 줄바꿈된 주소 이어 붙이기 (v1.0.12) ──────────────────
  //  실제 송장은 "서울특별시 구로구 개봉로" / "20 (개봉동) 301호" 처럼 도로명과 건물번호가
  //  줄로 갈려 인쇄된다(정석호 님 2026-12-04 사진). 줄마다 따로 찾으면 '개봉로'만 읽힌 것으로
  //  끝나(도로명만) 순로를 잘못 안내하므로, 도로명(로/길)·동명으로 끝난 줄 바로 아래 줄이
  //  건물번호 하나로 시작하면 두 줄을 한 줄로 이어 붙인다.
  //  붙이면 안 되는 것: 우편번호 5자리(08334)·전화번호(0504-725-9620)·날짜(2026/12/03)·
  //  호수/층(301호, 3층)·동(20동)·번지(20번지).
  const BRIDGE_TAIL_RE = /(?:[가-힣]{1,10}\d{0,3}[가-힣]{0,2}(?:로|길)|[가-힣]{1,6}동)\s*$/;
  const BRIDGE_AFTER_BAD = '호층동번통가길';       // 번지 뒤에 오면 건물번호가 아니다
  // 줄 끝에 붙은 잡음 — 우편번호 5자리(08334)·전화번호(0504-725-9620)·기호
  const BRIDGE_JUNK_RE = /(?:\s*(?:[Tt]\s*[:：]?\s*)?\d{2,4}[-–.]\d{3,4}(?:[-–.]\d{4})?|\s*\d{5}|[\s·.,:;|~^*_=+\-–]+)$/;

  /**
   * 줄바꿈으로 갈린 주소를 한 줄로 만든다 — 안 되면 null.
   *   앞줄: 끝에 붙은 우편번호·전화번호 같은 잡음을 떼고 보면 도로명(로/길)·동명으로 끝난다
   *   뒷줄: 앞잡음 2글자까지 봐주고, 그 뒤가 건물번호(본번 또는 본번-부번)다
   * 반환값은 잡음을 뗀 앞줄 + 건물번호부터의 뒷줄.
   */
  function bridgeSplit(head, next) {
    const a0 = String(head || '');
    const b = String(next || '');
    if (!a0.trim() || !b.trim()) return null;
    if (SENDER_RE.test(a0) || SENDER_RE.test(b)) return null;   // 보내는 사람 주소는 잇지 않는다
    let core = a0.replace(/\s+$/, '');
    for (let i = 0; i < 4; i++) {                              // 줄 끝 잡음 떼기
      const j = core.match(BRIDGE_JUNK_RE);
      if (!j || !j[0]) break;
      core = core.slice(0, j.index).replace(/\s+$/, '');
    }
    if (!BRIDGE_TAIL_RE.test(core)) return null;
    const m = /^\D{0,2}?(\d{1,5})(?:\s*[-–]\s*(\d{1,5}))?/.exec(b);
    if (!m) return null;
    if (m[1].length >= 5) return null;             // 5자리는 건물번호가 아니라 우편번호(08334)
    const after = b.slice(m[0].length, m[0].length + 1);
    if (after && (/\d/.test(after) || BRIDGE_AFTER_BAD.indexOf(after) >= 0)) return null;
    if (after === '/' || after === '-' || after === '.' || after === ',' || after === ':') return null;
    return core + ' ' + b.slice(m.index + m[0].search(/\d/));
  }

  /** 두 줄을 이어 붙여야 하는가. */
  function bridgeLines(head, next) {
    return bridgeSplit(head, next) != null;
  }

  /** 두 줄이 바로 위·아래로 붙어 있는가(글자 상자가 있을 때만 확인). */
  function nearLineBox(a, b) {
    if (!a || !b) return true;                     // 글자만 있는 결과 — 막지 않는다
    const h = Math.max(6, a.y1 - a.y0, b.y1 - b.y0);
    const gapY = b.y0 - a.y1;
    const overlapX = Math.min(a.x1, b.x1) - Math.max(a.x0, b.x0);
    return gapY > -h && gapY < h * 1.9 && overlapX > -Math.max(30, h * 3);
  }

  /** 줄바꿈으로 갈린 주소를 이어 붙인 '합친 줄' — 원래 줄은 그대로 둔다. */
  function bridgedLines(lines, stopAt) {
    const out = [];
    const end = (stopAt == null || stopAt < 0) ? lines.length : stopAt;
    for (let i = 0; i + 1 < end; i++) {
      const a = lines[i], b = lines[i + 1];
      const text = bridgeSplit(a.text, b.text);
      if (!text) continue;
      if (!nearLineBox(a.box, b.box)) continue;
      out.push({ text: text, a: a, b: b });
    }
    return out;
  }

  function matchOcr(ocr) {
    const lines = getLines(ocr);
    let best = null;
    const zips = findZips((ocr && ocr.text) || lines.map((l) => l.text).join('\n'));
    const consider = (cands, weight) => {
      cands.forEach((c) => {
        const s = scoreCandidate(c, zips);
        if (!s) return;
        const total = s.score * 1000 + weight;
        if (!best || total > best.total) best = Object.assign({}, s, { total, weight });
      });
    };
    // 보내는 사람 표지가 나온 줄부터는 받는 주소가 아니다
    const senderFrom = lines.findIndex((ln) => SENDER_RE.test(ln.text));
    lines.forEach((ln, i) => {
      if (senderFrom >= 0 && i >= senderFrom) return;
      const w = ln.h * 2.5 + Math.min(25, ln.conf * 0.25) + Math.max(0, 16 - i * 1.2);
      consider(findCandidates(ln.text), w);
    });
    // v1.0.12 — "개봉로" + "20 (개봉동) 301호" 처럼 줄로 갈린 주소는 이어 붙여 한 번 더 본다
    bridgedLines(lines, senderFrom).forEach((br) => {
      const w = Math.max(br.a.h, br.b.h) * 2.5 + 6;
      consider(findCandidates(br.text), w);
    });
    if (!best && lines.length) {
      // 보내는 사람 줄까지 포함해 전체에서 한 번 더 (마지막 수단)
      lines.forEach((ln, i) => consider(findCandidates(ln.text), i === 0 ? 10 : 2));
    }
    if (!best) consider(findCandidates((ocr && ocr.text) || ''), 1);
    if (best && zips.size) best.zips = Array.from(zips);
    return best;
  }

  // 글자만 있는 결과(1-pass 크롭)도 같은 방식으로 본다
  function matchOcrText(text) {
    return matchOcr({ text: text || '' });
  }

  // ── 우편번호 5자리 고속 경로 ───────────────────────────────
  //  읽힌 우편번호(08xxx)가 지금 모드에서 한 가지로 유일하게 정해지면
  //  도로명·건물번호가 흐릿해도 바로 팀·집배구·코스·담당자를 안내한다.
  function zipModeRow(list) {
    const uniqOf = (arr, f) => {
      let key = null;
      for (let i = 0; i < arr.length; i++) {
        const k = f(arr[i]);
        if (key === null) key = k;
        else if (key !== k) return false;
      }
      return true;
    };
    // 내 집배구를 지정한 코스·순로 모드에서는 내 집배구 행으로만 먼저 판단한다.
    //  (우편번호만으로 다른 집배구라고 잘못 안내하지 않도록 — 그때는 전체 판독이 결정한다)
    const scoped = myGuOn() && (settings.mode === 'course' || settings.mode === 'seq');
    if (!scoped) {
      if (settings.mode === 'team') return uniqOf(list, (r) => r.team) ? list[0] : null;
      if (settings.mode === 'person') return uniqOf(list, (r) => r.team + '|' + r.gu) ? list[0] : null;
      if (settings.mode === 'course') return uniqOf(list, (r) => r.team + '|' + r.gu + '|' + r.course) ? list[0] : null;
      return uniqOf(list, (r) => r.gu + '|' + r.course + '|' + String(r.seq)) ? list[0] : null;
    }
    const pool = list.filter((r) => guState(r) === 'mine');
    if (!pool.length) return null;
    if (settings.mode === 'course') return uniqOf(pool, (r) => r.course) ? pool[0] : null;
    return uniqOf(pool, (r) => r.course + '|' + String(r.seq)) ? pool[0] : null;
  }

  function zipFastMatch(text) {
    if (!idx.zipRows) return null;
    const zips = findZips(text);
    if (!zips.size) return null;
    let found = null;
    zips.forEach((z) => {
      if (found) return;
      const list = idx.zipRows.get(z);
      if (!list || !list.length) return;
      const row = zipModeRow(list);
      if (row) found = { row: row, type: 'zip', score: 88, label: `우 ${z}`, zip: z, fast: true };
    });
    return found;
  }

  // 1-pass 판독 결과에서 가장 믿을 만한 매칭을 고른다
  function pickMatch(text) {
    const m = matchOcrText(text);
    if (m && isConfidentMatch(m)) return m;
    const z = zipFastMatch(text);
    if (z && (!m || z.score >= m.score)) return z;
    return m || z;
  }

  // 바로 안내해도 되는 확신인가 — 아니면 전체 프레임으로 한 번 더 확인한다
  function isConfidentMatch(m) {
    if (!m || !m.row) return false;
    if (m.type === 'zip') return true;
    if (m.type === 'road' || m.type === 'jibun') return m.score >= 55;
    return false;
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

  // ── 오디오·음성 잠금 해제 ─────────────────────────────────
  //  안드로이드 크롬은 '사용자가 직접 누른 순간' 안에서만 오디오/TTS 를 틀어 준다.
  //  카메라·판독 버튼을 누를 때 짧은 무음 발화와 AudioContext 로 미리 열어 두면
  //  이후 자동 연속 판독(타이머)에서도 버튼 없이 음성이 나간다.
  let audioUnlocked = false, unlockCount = 0;
  function unlockAudio() {
    unlockCount++;
    try {
      if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
      if (audioCtx.state === 'suspended') audioCtx.resume();
      const o = audioCtx.createOscillator(), g = audioCtx.createGain();
      g.gain.value = 0.0001;
      o.connect(g); g.connect(audioCtx.destination);
      o.start(); o.stop(audioCtx.currentTime + 0.03);
    } catch (e) { /* 미지원 시 무시 */ }
    if (audioUnlocked) return;               // 이미 열렸으면 무음 발화를 더 하지 않는다(안내 음성과 섞이지 않게)
    try {
      const S = window.speechSynthesis;
      if (S) {
        if (S.paused) S.resume();
        const u = new SpeechSynthesisUtterance(' ');
        u.lang = 'ko-KR'; u.volume = 0; u.rate = 2;
        S.speak(u);                       // 무음 한 마디 — 권한 해금용
      }
    } catch (e) { /* 미지원 시 무시 */ }
    audioUnlocked = true;
    if (window.__ps) window.__ps.audioUnlockState = { count: unlockCount, at: Date.now(), inGesture: !!window.__gestureActive };
  }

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
      if (window.speechSynthesis.paused) window.speechSynthesis.resume();
      window.speechSynthesis.speak(u);
    } catch (e) { return false; }
    return true;
  }

  // ── 집배구별분류 (MODE 2) ────────────────────────────────
  // 팀 구분이 끝난 우편물을 담당 집배원 개인별로 나누는 단계.
  // 팀을 고르면 그 팀 우편물의 집배구(뒤 3자리)만, 안 고르면 팀+집배구를 함께 안내한다.
  let sortTeam = '';                 // '' = 전체 팀
  function teamList() {
    const seen = [];
    rows.forEach((r) => { if (!seen.includes(r.team)) seen.push(r.team); });
    return seen;
  }
  function buildTeamSelect() {
    const sel = $('#sortTeam');
    if (!sel) return;
    const teams = teamList();
    sel.innerHTML = '<option value="">전체 팀 (섞여 있어도 구분)</option>' +
      teams.map((t) => `<option value="${escapeHtml(t)}">${escapeHtml(t)}</option>`).join('');
    let saved = '';
    try { saved = localStorage.getItem(K_TEAM) || ''; } catch (e) {}
    sel.value = (saved && teams.includes(saved)) ? saved : '';
    sortTeam = sel.value;
    renderTeamNow();
    buildGuSelect();
  }
  function renderTeamNow() {
    const box = $('#teamNow');
    if (!box) return;
    if (!sortTeam) {
      box.innerHTML = '<b>전체 팀</b> — 팀 이름까지 같이 안내합니다 (예: "개봉동팀, 001")';
    } else {
      box.innerHTML = `<b>${escapeHtml(sortTeam)}</b> 우편물은 집배구(뒤 3자리)만 안내합니다 (예: "001"). 다른 팀이 섞이면 <b>타 팀</b>으로 알려 줍니다`;
    }
  }
  function personState(row) {
    if (!sortTeam) return 'all';
    return row.team === sortTeam ? 'same' : 'other';
  }

  // ── 내 집배구 지정 (MODE 3 코스분류 · MODE 4 순로분류) ─────────
  //  작업자가 자기 집배구를 5자리 번호(예: 11001)로 정해 두면
  //   · 내 집배구 우편물 → 코스 숫자만 / 순로 숫자만 간결하게 안내
  //   · 다른 집배구 우편물 → "타 집배구"로 안내
  //  미지정이면 팀·집배구를 함께 안내한다.
  let myGu = { code: '' };
  try {
    const j = JSON.parse(localStorage.getItem(K_MYGU) || 'null');
    if (j && typeof j === 'object') myGu.code = String(j.code || '').replace(/\D/g, '').slice(0, 5);
  } catch (e) {}
  function saveMyGu() { try { localStorage.setItem(K_MYGU, JSON.stringify({ code: myGu.code })); } catch (e) {} }
  function myGuOn() { return !!myGu.code; }
  function myGuLabel() { return myGu.code ? guLabel(myGu.code) : '전체 (미지정)'; }
  function guState(row) {                 // none = 미지정 / mine = 내 집배구 / other = 타 집배구
    if (!row || !myGuOn()) return 'none';
    return String(row.gu || '') === myGu.code ? 'mine' : 'other';
  }
  // 주소표에 실제로 있는 (팀 · 집배구) 짝 — 드롭다운에 5자리 번호로 보여 준다
  function guPairs() {
    const out = [];
    rows.forEach((r) => {
      if (!r.gu) return;
      if (out.some((x) => x.gu === r.gu && x.team === r.team)) return;
      out.push({ gu: r.gu, team: r.team });
    });
    out.sort((a, b) => String(a.gu).localeCompare(String(b.gu)));
    return out;
  }
  function buildGuSelect() {
    const sel = $('#myGuSel'), inp = $('#myGuInput');
    if (!sel) return;
    const pairs = guPairs();
    sel.innerHTML = '<option value="">전체 (미지정)</option>' +
      pairs.map((p) => `<option value="${escapeHtml(p.gu)}">${escapeHtml(guShortLabel(p.gu))}</option>`).join('');
    if (myGu.code && !pairs.some((p) => p.gu === myGu.code)) {
      sel.insertAdjacentHTML('beforeend',
        `<option value="${escapeHtml(myGu.code)}">${escapeHtml(guShortLabel(myGu.code))} · 주소표에 없음</option>`);
    }
    sel.value = myGu.code || '';
    if (inp) inp.value = myGu.code || '';
    renderGuNow();
  }
  function renderGuNow() {
    const box = $('#guNow');
    if (!box) return;
    if (!myGuOn()) {
      box.innerHTML = '<b>미지정</b> — 팀 · 집배구(뒤 3자리)를 함께 안내합니다';
      return;
    }
    const known = guPairs().some((p) => p.gu === myGu.code);
    box.innerHTML = (known ? '' : '<b style="color:#c8303c">주소표에 없는 번호입니다.</b> ') +
      `내 집배구 <b>${escapeHtml(guLabel(myGu.code))}</b> — 이 집배구 우편물은 <b>코스</b>(순로 모드는 <b>코스·순로</b>)만, 다른 집배구 우편물은 <b>타 집배구</b>로 안내합니다`;
  }
  // 5자리 번호로 내 집배구를 정한다(드롭다운·직접 입력 공통)
  function setMyGuCode(code, opts) {
    opts = opts || {};
    const s = String(code == null ? '' : code).replace(/\D/g, '').slice(0, 5);
    if (s && !isGuCode(s)) {
      if (!opts.quiet) setStatus('집배구는 5자리 번호입니다. 예: 11001', 'err');
      return myGu.code;
    }
    myGu.code = s;
    saveMyGu();
    const sel = $('#myGuSel'), inp = $('#myGuInput');
    if (inp) inp.value = myGu.code;
    if (sel) {
      if (myGu.code && !Array.from(sel.options).some((o) => o.value === myGu.code)) {
        sel.insertAdjacentHTML('beforeend',
          `<option value="${escapeHtml(myGu.code)}">${escapeHtml(guShortLabel(myGu.code))} · 주소표에 없음</option>`);
      }
      sel.value = myGu.code || '';
    }
    renderGuNow();
    if (lastMatch) renderResult(lastMatch, Object.assign({}, lastExtra, { noBeep: true, forceVoice: true }));
    return myGu.code;
  }

  // ── 결과 표시 ────────────────────────────────────────────
  const el = {
    big: $('#bigCard'), main: $('#bigMain'), tag: $('#bigTag'), sub: $('#bigSub'),
    dAddr: $('#dAddr'), dTeam: $('#dTeam'), dCourse: $('#dCourse'), dSeq: $('#dSeq'),
    dName: $('#dName'), dPlace: $('#dPlace'), dZip: $('#dZip'), dScore: $('#dScore'), raw: $('#rawText'),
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
    el.big.dataset.guState = 'none';
    el.main.textContent = msg || '아직 판독한 주소가 없습니다';
    if (el.tag) el.tag.textContent = '';
    if (el.sub) el.sub.textContent = '';
  }

  const MODE_LABEL = { team: '팀별분류', person: '집배구별분류', course: '코스분류', seq: '순로분류' };
  function modeLabel(m) { return MODE_LABEL[m || settings.mode] || ''; }

  // ── 안내 문구 (v1.0.6 — 4가지 분류 모드) ──────────────────────
  //  팀별분류     : 팀명만                                  "개봉동팀"
  //  집배구별분류 : 팀 미선택 → 팀+집배구(뒤 3자리)          "개봉동팀, 001" / 팀 선택 → "001" / 타 팀 → "타 팀"
  //  코스분류     : 집배구를 뺀 코스 숫자만                  "1"          / 타 집배구 → "타 집배구"
  //  순로분류     : 집배구·코스를 뺀 순로 숫자만              "4"          / 타 집배구 → "타 집배구"
  //   opt.spoken = true → TTS로 읽을 문장(집배구는 "공 공 일"처럼 뒤 3자리만)
  function courseNum(course) {
    const m = String(course == null ? '' : course).match(/(\d+)/);
    return m ? String(parseInt(m[1], 10)) : '';
  }

  function announcementFor(row, opt) {
    const spoken = !!(opt && opt.spoken);
    const guTxt = spoken ? guSpoken(row.gu) : guTail(row.gu);
    const m = settings.mode;
    if (m === 'team') return row.team;
    if (m === 'person') {
      const st = personState(row);
      if (st === 'other') return '타 팀';
      if (st === 'all') return [row.team, guTxt].filter(Boolean).join(', ');   // 팀 + 집배구
      return guTxt || '집배구 미지정';                                       // 집배구만
    }
    const gs = (m === 'course' || m === 'seq') ? guState(row) : 'none';
    const cNo = courseNum(row.course);
    if (m === 'course') {
      if (gs === 'other') return '타 집배구';
      if (gs === 'mine') return cNo || '코스 미지정';                         // "코스 1" 아닌 "1"
      return [row.team, guTxt, cNo].filter(Boolean).join(', ');
    }
    if (m === 'seq') {
      const sNo = row.seq ? String(row.seq) : '';
      if (gs === 'other') return '타 집배구';
      if (gs === 'mine') return sNo || '순로 미지정';                         // "순로 1" 아닌 "1"
      return [row.team, guTxt, sNo].filter(Boolean).join(', ');
    }
    return row.team;
  }

  let lastMatch = null, lastExtra = null;
  function renderResult(match, extra) {
    extra = extra || {};
    const row = match.row;
    const text = announcementFor(row);                 // 화면·기록 (집배구는 뒤 3자리)
    const say = announcementFor(row, { spoken: true });  // 음성 (집배구는 "공 공 일")

    // ── 같은 결과를 다시 낭독하지 않는다 (v1.0.4 — “같은주소 다시안내”) ─────────────
    //  · 같은 편지를 그대로 비추는 동안(장면 교체 없음)의 주기 재판독 → 음성·카드·기록 모두 그대로
    //  · 새 편지로 바뀌었으면(sceneReplaced) · 손으로 시킨 판독이면(forceVoice)
    //    주소·코스·순로가 완전히 같아도 반드시 다시 안내한다. 시간 쿨다운은 쓰지 않는다.
    const announceKey = [settings.mode, sortTeam, myGu.code || '', rowKey(row), normText(say)].join('|');
    const sameResult = (announceKey === lastAnnouncedKey);
    if (sameResult && !extra.forceVoice && !extra.sceneReplaced) {
      lastMatch = match;                       // 다음 mode/team 변경 때 다시 그릴 수 있게만 기억
      lastExtra = Object.assign({}, extra);
      skippedAnnounces++;
      return text;
    }
    lastAnnouncedKey = announceKey;
    announceCount++;

    if (el.detail) el.detail.classList.add('show');
    lastMatch = match;
    lastExtra = Object.assign({}, extra);
    el.big.dataset.mode = settings.mode;
    el.big.dataset.team = row.team;
    el.big.dataset.gu = row.gu;
    el.big.dataset.course = row.course;
    el.big.dataset.seq = String(row.seq);
    el.big.dataset.name = row.name;
    el.big.dataset.place = row.place;
    el.big.dataset.announce = text;

    const pst = settings.mode === 'person' ? personState(row) : null;
    const gst = (settings.mode === 'course' || settings.mode === 'seq') ? guState(row) : 'none';
    el.big.dataset.guState = gst;
    let cls = '';
    if (pst === 'same' || pst === 'all' || gst === 'mine') cls = ' person-ok';
    else if (pst === 'other' || gst === 'other') cls = ' person-no';
    el.big.className = 'bigcard' + cls;

    let tag = '', main = '', sub = '';
    if (settings.mode === 'team') {
      tag = '팀별분류'; main = row.team; sub = `${row.gu} ${row.course} · ${row.seq}번 순로`;
    } else if (settings.mode === 'person') {
      if (pst === 'other') {
        tag = '다른 팀 우편물';
        main = '타 팀';
        sub = `실제 ${row.team} · ${row.gu} ${row.course}`;
      } else {
        tag = pst === 'all' ? `${row.team} · 집배구별분류` : `집배구별분류 · ${row.team}`;
        main = guTail(row.gu) || '집배구 미지정';
        sub = `${row.team} · ${row.gu} ${row.course} · 담당 ${row.name || '—'}`;
      }
    } else if (settings.mode === 'course') {
      if (gst === 'other') {
        tag = '내 집배구 아님'; main = '타 집배구'; sub = `실제 ${row.team} ${row.gu} · ${row.course}`;
      } else if (gst === 'mine') {
        tag = `내 집배구 ${myGu.code} · 코스분류`; main = courseNum(row.course) || '코스 미지정';
        sub = `${row.course} · ${row.place || ''}`;
      } else {
        tag = `${row.team}`; main = `${row.gu} ${courseNum(row.course)}`;
        sub = `담당 ${row.name || '—'} · ${row.seq}번 순로`;
      }
    } else {
      if (gst === 'other') {
        tag = '내 집배구 아님'; main = '타 집배구'; sub = `실제 ${row.team} ${row.gu} · ${row.course}`;
      } else if (gst === 'mine') {
        tag = `내 집배구 ${myGu.code} · 순로분류`;
        main = row.seq ? String(row.seq) : '순로 미지정';
        sub = `${row.course} · ${row.place || ''}`;
      } else {
        tag = `${escapeHtmlSafe(row.gu)} ${escapeHtmlSafe(row.course)}`; main = row.seq ? String(row.seq) : '순로 미지정';
        sub = `${row.team} · ${row.place}`;
      }
    }
    el.tag.textContent = tag;
    el.main.textContent = main;
    el.sub.textContent = sub;
    updateCardActions(row);

    el.dAddr.textContent = extra.address || match.label || '—';
    el.dTeam.textContent = row.team + (row.gu ? ` · ${row.gu}` : '');
    el.dCourse.textContent = `${row.course}${row.name ? ' (담당 ' + row.name + ')' : ''}`;
    el.dSeq.textContent = row.seq ? `${row.seq}번 순로` : '—';
    if (el.dZip) el.dZip.textContent = row.zip ? row.zip + (row.odd === 1 ? ' · 홀수번지' : row.odd === 2 ? ' · 짝수번지' : '') : '—';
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
    lastAnnouncedAt = Date.now();
    // v1.0.11 — 주소를 안내한 직후 0.5초는 다음 프레임을 읽지 않는다.
    //   현장: "주소판독후 편지를 빼내는 과정에서는 판독을 잠시 멈추도록 판독후 0.5초 중지후 다시 판독"
    watch.coolUntil = Date.now() + COOL_MS;
    // 위에서 이미 '같은 편지 주기 재판독'은 걸러냈다 — 여기 오면 실제로 안내하는 경우다.
    const spoke = speak(say, { force: true });
    if (!spoke && !settings.voice) setStatus('음성 안내가 꺼져 있습니다');
    return text;
  }

  let lastAnnouncedKey = '', lastAnnouncedAt = 0;
  let announceCount = 0, skippedAnnounces = 0;      // 진단·검증용

  /** 비교용 정규화 — 공백을 모두 없앤다(OCR 이 공백만 다르게 읽은 같은 봉투를 같은 결과로 본다). */
  function normText(s) { return String(s == null ? '' : s).replace(/\s+/g, ''); }

  function escapeHtmlSafe(s) { return escapeHtml(s); }

  function renderFail(reason, raw) {
    if (el.detail) el.detail.classList.add('show');
    el.big.className = 'bigcard empty';
    el.big.dataset.mode = settings.mode;
    el.big.dataset.guState = 'none';
    el.big.dataset.team = ''; el.big.dataset.course = ''; el.big.dataset.seq = '';
    el.tag.textContent = modeLabel();
    el.main.textContent = reason || '주소를 찾지 못했습니다';
    el.sub.textContent = '주소 부분을 안내선 안에 크게 맞춰 다시 시도해 주세요';
    el.dAddr.textContent = '—'; el.dScore.textContent = '—';
    el.dTeam.textContent = '—'; el.dCourse.textContent = '—'; el.dSeq.textContent = '—';
    el.dName.textContent = '—'; el.dPlace.textContent = '—';
    if (el.dZip) el.dZip.textContent = '—';
    if (raw != null) el.raw.textContent = raw || '—';
    beep('error');
  }

  // ── 🗺️ 길안내(카카오내비) · 배달 목록 ─────────────────────────
  //  · 지도 아이콘을 누르면 카카오내비 목적지로 바로 연결한다(좌표는 앱에 미리 넣어 둔 개봉동 주소 위경도).
  //  · 2개 이상 골라 [🧭 순서대로 길안내]를 누르면 **코스 번호 → 순로 번호** 순서로 차례로 안내한다.
  const K_DELIVERY = NS + '.delivery';
  let delivery = [];                 // [{k, on, row}]  — 판독·검색한 주소를 담아 두는 배달 목록
  let route = { active: false, items: [], i: 0 };
  const navLog = window.__navLog = [];

  function snapRow(r) {
    return {
      road: r.road, no_from: r.no_from, no_to: r.no_to, sub: r.sub, odd: r.odd, dong: r.dong, zip: r.zip,
      team: r.team, gu: r.gu, course: r.course, name: r.name, seq: r.seq, place: r.place
    };
  }
  function loadDelivery() {
    delivery = [];
    try {
      const saved = JSON.parse(localStorage.getItem(K_DELIVERY) || '[]');
      if (Array.isArray(saved)) {
        saved.forEach((d) => {
          if (d && d.row && d.k) delivery.push({ k: String(d.k), on: !!d.on, row: Object.assign(snapRow(d.row), d.row) });
        });
      }
    } catch (e) { delivery = []; }
  }
  function saveDelivery() {
    try { localStorage.setItem(K_DELIVERY, JSON.stringify(delivery.map((d) => ({ k: d.k, on: !!d.on, row: snapRow(d.row) })))); } catch (e) {}
  }
  function deliveryIndexOf(k) { return delivery.findIndex((d) => d.k === k); }
  function deliveryHas(row) { return deliveryIndexOf(rowKey(row)) >= 0; }
  function addDelivery(row) {
    const k = rowKey(row);
    if (deliveryIndexOf(k) >= 0) return false;
    delivery.push({ k, on: true, row: snapRow(row) });
    saveDelivery(); renderDelivery();
    return true;
  }
  function removeDelivery(k) {
    const i = deliveryIndexOf(k);
    if (i < 0) return;
    delivery.splice(i, 1);
    saveDelivery(); renderDelivery();
  }
  function setDeliveryOn(k, on) {
    const i = deliveryIndexOf(k);
    if (i < 0) return;
    delivery[i].on = !!on;
    saveDelivery(); renderDelivery();
  }
  function clearDelivery() {
    delivery = []; route = { active: false, items: [], i: 0 };
    saveDelivery(); renderDelivery();
  }

  /** 정렬 기준: 코스 번호 오름차순 → 순로 번호 오름차순 (같으면 도로명·번지) */
  function courseNoOf(r) { const n = parseInt(courseNum(r.course) || '0', 10); return isNaN(n) ? 0 : n; }
  function byCourseSeq(a, b) {
    const ca = courseNoOf(a), cb = courseNoOf(b);
    if (ca !== cb) return ca - cb;
    const sa = Number(a.seq) || 0, sb = Number(b.seq) || 0;
    if (sa !== sb) return sa - sb;
    const ra = String(a.road || ''); const rb = String(b.road || '');
    if (ra !== rb) return ra.localeCompare(rb, 'ko');
    const na = (Number(a.no_from) || 0) - (Number(b.no_from) || 0);
    if (na !== 0) return na;
    return (Number(a.sub) || 0) - (Number(b.sub) || 0);
  }
  function checkedDelivery() { return delivery.filter((d) => d.on); }
  function sortedCheckedRows() { return checkedDelivery().map((d) => d.row).sort(byCourseSeq); }

  // 법정동 → 자치구 (길안내 주소에 "서울 금천구 …"처럼 넣는다)
  const DONG_DISTRICT = {
    개봉동: '구로구', 고척동: '구로구', 구로동: '구로구', 궁동: '구로구', 대림동: '구로구',
    신도림동: '구로구', 오류동: '구로구', 온수동: '구로구', 천왕동: '구로구', 항동: '구로구', 가리봉동: '구로구',
    가산동: '금천구', 독산동: '금천구', 시흥동: '금천구'
  };
  function districtOf(r) {
    return DONG_DISTRICT[r && r.dong] || (r && r.district) || '구로구';
  }
  function fullAddress(r) {
    return `서울 ${districtOf(r)} ${r.road} ${bunji(r)}`;
  }
  function coordFor(r) {
    const C = window.__COORDS__ || {};
    const c = C[String(r.road) + '|' + r.no_from];
    if (Array.isArray(c) && c.length === 2) return c;
    const road = C[String(r.road) + '|0'];      // v1.0.11 — 도로 대표 좌표(없는 번지는 이것으로)
    return Array.isArray(road) && road.length === 2 ? road : null;
  }
  /** 길안내 링크 — 좌표가 있으면 카카오내비 목적지 바로 설정, 없으면 카카오맵 주소 검색으로 넘긴다. */
  function navTargets(r) {
    const addr = fullAddress(r);
    const enc = encodeURIComponent(addr);
    const nameEnc = encodeURIComponent(`${addr}${r.place ? ' ' + r.place : ''}`.slice(0, 60));
    const c = coordFor(r);
    if (c) {
      const lat = c[0], lng = c[1];
      return {
        lat, lng, addr,
        native: `kakaonavi://navigate?name=${nameEnc}&x=${lng}&y=${lat}&coord_type=wgs84`,
        map: `kakaomap://route?ep=${lat},${lng}&by=CAR`,
        search: `kakaomap://search?q=${enc}`,
        web: `https://map.kakao.com/link/to/${nameEnc},${lat},${lng}`,
        webSearch: `https://map.kakao.com/link/search/${enc}`
      };
    }
    return {
      lat: null, lng: null, addr, native: '',
      map: `kakaomap://search?q=${enc}`, search: `kakaomap://search?q=${enc}`,
      web: `https://map.kakao.com/link/search/${enc}`, webSearch: `https://map.kakao.com/link/search/${enc}`
    };
  }
  /** 지도 아이콘 → 카카오내비(없으면 카카오맵) 실행. 검증에서는 window.__PS_NO_NAV__ 로 링크만 기록한다. */
  function openNav(r) {
    const t = navTargets(r);
    navLog.push(Object.assign({ key: rowKey(r), at: Date.now() }, t));
    if (window.__PS_NO_NAV__) return t;
    const mobile = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent);
    if (!mobile) { window.open(t.web, '_blank'); return t; }
    const go = (u) => { try { window.location.href = u; } catch (e) {} };
    // ① 카카오내비 → ② 카카오맵 길찾기 → ③ 카카오맵 웹 (앞 단계가 안 열렸을 때만 다음으로)
    go(t.native || t.map);
    setTimeout(() => { if (!document.hidden) go(t.map); }, 1000);
    setTimeout(() => { if (!document.hidden) go(t.web); }, 2200);
    return t;
  }

  function routeBannerHtml() {
    if (!route.active || !route.items.length) return '';
    const n = route.items.length, i = route.i;
    const r = route.items[i];
    const last = i + 1 >= n;
    return `<div class="routebar"><b>🧭 ${i + 1}/${n}</b> ${escapeHtml(fullAddress(r))}` +
      `<button class="btn small primary" id="btnRouteNext">${last ? '✅ 길안내 마치기' : `다음 목적지 (${i + 2}/${n})`}</button>` +
      `<button class="btn small" id="btnRouteStop">중단</button></div>`;
  }

  function deliveryRowHtml(d, order) {
    const r = d.row;
    return `<li class="drow${d.on ? ' on' : ''}" data-k="${escapeHtml(d.k)}">` +
      `<label class="dchk"><input type="checkbox" data-on="${escapeHtml(d.k)}"${d.on ? ' checked' : ''} aria-label="길안내에 넣기"></label>` +
      `<span class="ord"${order ? '' : ' data-off="1"'}>${order || '–'}</span>` +
      `<span class="dtxt"><b>${escapeHtml(r.road)} ${escapeHtml(bunjiRange(r))}</b>` +
      `<small>${escapeHtml(r.gu || '')} ${escapeHtml(r.course || '')} · ${escapeHtml(String(r.seq || ''))}번 순로 · ${escapeHtml(r.place || '')}` +
      `${r.team ? ' · ' + escapeHtml(r.team) : ''}</small></span>` +
      `<button class="mapbtn" data-nav="${escapeHtml(d.k)}" title="카카오내비 길안내" aria-label="${escapeHtml(r.road)} ${escapeHtml(bunjiRange(r))} 길안내">🗺️</button>` +
      `<button class="delbtn" data-del="${escapeHtml(d.k)}" title="목록에서 빼기" aria-label="목록에서 빼기">✕</button></li>`;
  }

  function renderDelivery(tries) {
    const box = $('#deliveryList');
    const sum = $('#routeCount');
    if (!box) return;
    const checked = checkedDelivery();
    const sorted = checked.slice().sort((a, b) => byCourseSeq(a.row, b.row));
    const order = new Map(sorted.map((d, i) => [d.k, i + 1]));
    const unchecked = delivery.filter((d) => !d.on);
    box.innerHTML = sorted.concat(unchecked).map((d) => deliveryRowHtml(d, order.get(d.k))).join('');
    const empty = $('#routeEmpty');
    if (empty) empty.hidden = delivery.length > 0;
    if (sum) sum.textContent = delivery.length ? `${delivery.length}건 · 선택 ${checked.length}건` : '';
    const banner = $('#routeBanner');
    if (banner) banner.innerHTML = routeBannerHtml();
    const startBtn = $('#btnRouteStart');
    if (startBtn) {
      startBtn.disabled = checked.length < 1;
      startBtn.textContent = checked.length > 1 ? `🧭 순서대로 안내 (${checked.length})` : '🧭 길안내';
    }
    const nextBtn = $('#btnRouteNext');
    if (nextBtn) nextBtn.addEventListener('click', routeNext);
    const stopBtn = $('#btnRouteStop');
    if (stopBtn) stopBtn.addEventListener('click', routeStop);
    const cardChk = $('#chkCardAdd');
    if (cardChk && lastMatch) cardChk.checked = deliveryHas(lastMatch.row);
  }

  function updateCardActions(row) {
    const nav = $('#btnNavCard');
    if (nav) nav.disabled = !row;
    const chk = $('#chkCardAdd');
    if (chk) { chk.disabled = !row; chk.checked = row ? deliveryHas(row) : false; }
  }

  function routeAnnounceAndOpen() {
    const r = route.items[route.i];
    if (!r) return;
    const n = route.items.length;
    speak(`${route.i + 1}번, ${fullAddress(r)}`, { force: true });
    setStatus(`🧭 ${route.i + 1}/${n} — ${escapeHtml(fullAddress(r))} 로 길안내를 엽니다`);
    openNav(r);
  }
  function startRoute() {
    const list = sortedCheckedRows();
    if (!list.length) { setStatus('길안내할 주소를 먼저 선택해 주세요', 'err'); return []; }
    route = { active: true, items: list, i: 0 };
    renderDelivery();
    routeAnnounceAndOpen();
    return list;
  }
  function routeNext() {
    if (!route.active) return;
    if (route.i + 1 >= route.items.length) {
      route = { active: false, items: [], i: 0 };
      renderDelivery();
      setStatus('길안내를 마쳤습니다 — 수고하셨습니다');
      return;
    }
    route.i += 1;
    renderDelivery();
    routeAnnounceAndOpen();
  }
  function routeStop() {
    route = { active: false, items: [], i: 0 };
    renderDelivery();
    setStatus('길안내를 중단했습니다');
  }

  function bindDelivery() {
    const nav = $('#btnNavCard');
    if (nav) nav.addEventListener('click', () => {
      if (!lastMatch) { setStatus('아직 판독한 주소가 없습니다'); return; }
      openNav(lastMatch.row);
      setStatus(`🗺️ ${escapeHtml(fullAddress(lastMatch.row))} — 카카오내비로 길안내합니다`);
    });
    const chk = $('#chkCardAdd');
    if (chk) chk.addEventListener('change', () => {
      if (!lastMatch) { chk.checked = false; return; }
      if (chk.checked) {
        addDelivery(lastMatch.row);
        setStatus('🗺️ 배달 목록에 담았습니다 — 2개 이상이면 코스·순로 순서로 안내합니다');
      } else {
        removeDelivery(rowKey(lastMatch.row));
      }
    });
    const list = $('#deliveryList');
    if (list) list.addEventListener('change', (e) => {
      const k = e.target && e.target.dataset && e.target.dataset.on;
      if (k) setDeliveryOn(k, e.target.checked);
    });
    if (list) list.addEventListener('click', (e) => {
      const nb = e.target.closest ? e.target.closest('[data-nav]') : null;
      if (nb) {
        const i = deliveryIndexOf(nb.dataset.nav);
        if (i >= 0) { openNav(delivery[i].row); setStatus(`🗺️ ${escapeHtml(fullAddress(delivery[i].row))} — 카카오내비로 길안내합니다`); }
        return;
      }
      const db = e.target.closest ? e.target.closest('[data-del]') : null;
      if (db) { removeDelivery(db.dataset.del); return; }
      const rowEl = e.target.closest ? e.target.closest('.drow') : null;
      if (rowEl && !e.target.matches('input,button')) {
        const i = deliveryIndexOf(rowEl.dataset.k);
        if (i >= 0) { const r = delivery[i].row; renderResult({ row: r, label: `${r.road} ${bunji(r)}` }, { noBeep: false, forceVoice: true, address: `${r.road} ${bunji(r)}` }); }
      }
    });
    const start = $('#btnRouteStart');
    if (start) start.addEventListener('click', startRoute);
    const clr = $('#btnRouteClear');
    if (clr) clr.addEventListener('click', () => { clearDelivery(); setStatus('배달 목록을 비웠습니다'); });
    const all = $('#btnRouteAll');
    if (all) all.addEventListener('click', () => {
      const turnOn = checkedDelivery().length !== delivery.length;
      delivery.forEach((d) => { d.on = turnOn; });
      saveDelivery(); renderDelivery();
    });
    // 주소 검색 결과 목록 — 체크박스는 배달 목록 담기, 지도 아이콘은 길안내, 행을 누르면 그 주소로 안내
    const sl = $('#searchList');
    if (sl) sl.addEventListener('change', (e) => {
      const k = e.target && e.target.dataset && e.target.dataset.son;
      if (!k) return;
      const r = searchRows.find((x) => rowKey(x) === k);
      if (!r) return;
      if (e.target.checked) addDelivery(r); else removeDelivery(k);
    });
    if (sl) sl.addEventListener('click', (e) => {
      const nb = e.target.closest ? e.target.closest('[data-snav]') : null;
      if (nb) {
        const r = searchRows.find((x) => rowKey(x) === nb.dataset.snav);
        if (r) { openNav(r); setStatus(`🗺️ ${escapeHtml(fullAddress(r))} — 카카오내비로 길안내합니다`); }
        return;
      }
      const rowEl = e.target.closest ? e.target.closest('.srow') : null;
      if (rowEl && !e.target.matches('input,button')) {
        const r = searchRows.find((x) => rowKey(x) === rowEl.dataset.k);
        if (r) renderResult({ row: r, label: `${r.road} ${bunji(r)}` },
          { address: `${r.road} ${bunji(r)}`, forceVoice: true, scoreText: '목록에서 선택' });
      }
    });
    loadDelivery();
    renderDelivery();
  }

  // ── 이미지 캡처·전처리 ───────────────────────────────────
  const cam = { wrap: $('#camwrap'), video: $('#video'), still: $('#still'), guide: $('#guide'), stream: null, on: false };
  let source = { type: 'none', el: null, name: '' };
  let testFrame = null;                 // 검증용 가짜 카메라 프레임(테스트에서만 씀)

  // 미리보기 위 상태 배지 — 작업자가 한 눈에 현재 상태를 본다
  const CAM_STATE = {
    off: ['카메라 꺼짐 — [📷 카메라 켜기]를 누르세요', 'off'],
    ready: ['🟢 자동 판독 켜짐 — 새 편지를 비춰 주세요', 'ready'],
    move: ['👀 새 편지 감지 — 잠시 그대로…', 'move'],
    scan: ['🔍 판독 중…', 'scan'],
    done: ['✅ 안내 완료 — 다음 편지를 비춰 주세요', 'done'],
    miss: ['❓ 주소를 찾지 못했어요 — 다시 비춰 주세요', 'miss'],
    focus: ['📸 초점 맞추는 중… 잠시 그대로', 'focus'],
    paused: ['⏸ 자동 판독 멈춤 — [🔁 자동 판독]으로 다시 시작', 'off']
  };
  function camState(kind) {
    const v = CAM_STATE[kind] || CAM_STATE.off;
    const box = $('#camState'), t = $('#camStateText');
    if (!box) return;
    box.dataset.k = v[1];
    if (t) t.textContent = v[0];
  }

  let camToken = 0;

  // ── 자동 초점 ────────────────────────────────────────
  //  폰 카메라는 봉투를 비추면 초점이 먼 거리에 맞아 글자가 흐려지는 경우가 있다.
  //  스트림을 열 때 continuous 초점을 걸고, 탭·판독 실패 때는 single-shot 으로 한 번 다시 잡는다.
  let focusModeNow = '', refocusAt = 0, refocusCount = 0;
  function videoTrack() {
    try { return (cam.stream && cam.stream.getVideoTracks) ? cam.stream.getVideoTracks()[0] : null; } catch (e) { return null; }
  }
  function focusCaps() {
    try {
      const tk = videoTrack();
      const c = (tk && tk.getCapabilities) ? tk.getCapabilities() : {};
      return (c && c.focusMode) || [];
    } catch (e) { return []; }
  }
  async function applyFocus(mode) {
    try {
      const tk = videoTrack();
      if (!tk || !tk.applyConstraints) return false;
      await tk.applyConstraints({ advanced: [{ focusMode: mode }] });
      focusModeNow = mode;
      return true;
    } catch (e) { return false; }
  }
  // 초점 다시 잡기 — 지원 기기면 single-shot 으로 한 번 잡고 0.9초 뒤 continuous 로 돌려 둔다
  async function refocusCamera(why, opts) {
    if (!cam.on) return false;
    const now = Date.now();
    const force = !!(opts && opts.force);
    if (!force && now - refocusAt < 700) return false;   // 자동 재초점은 너무 자주 돌리지 않는다
    refocusAt = now; refocusCount++;
    const caps = focusCaps();
    let ok = false;
    if (caps.indexOf('single-shot') >= 0) ok = await applyFocus('single-shot');
    else if (caps.indexOf('continuous') >= 0) ok = await applyFocus('continuous');   // 다시 요청해 AF 재시동
    else if (caps.length) ok = await applyFocus(caps[0]);
    if (ok) {
      camState('focus');
      setStatus('초점을 다시 맞추는 중…');
      if (caps.indexOf('continuous') >= 0) {
        setTimeout(() => { if (cam.on) applyFocus('continuous'); }, 900);
      }
    }
    if (window.__ps) window.__ps.lastFocus = { why: why || '', mode: focusModeNow, ok: ok, at: now, count: refocusCount, caps: caps };
    return ok;
  }

  // 흐린 화면 판별 — 라플라시안(에지) 분산. 흐려지면 값이 확 떨어진다(실측: 선명 1100~1400, 흐림 170, 심한 흐림 35)
  const BLUR_MIN = 90;
  function sharpnessOf(canvas) {
    try {
      if (!canvas || !canvas.width) return null;
      const w = 240, h = Math.max(24, Math.round(canvas.height * (w / canvas.width)));
      const c = document.createElement('canvas');
      c.width = w; c.height = h;
      const x = c.getContext('2d', { willReadFrequently: true });
      x.drawImage(canvas, 0, 0, w, h);
      const d = x.getImageData(0, 0, w, h).data;
      const g = new Float32Array(w * h);
      for (let i = 0, p = 0; i < w * h; i++, p += 4) g[i] = (d[p] * 77 + d[p + 1] * 150 + d[p + 2] * 29) >> 8;
      let s = 0, s2 = 0, n = 0;
      for (let y = 1; y < h - 1; y++) {
        const r = y * w;
        for (let xx = 1; xx < w - 1; xx++) {
          const i = r + xx;
          const lap = 4 * g[i] - g[i - 1] - g[i + 1] - g[i - w] - g[i + w];
          s += lap; s2 += lap * lap; n++;
        }
      }
      if (!n) return null;
      const mean = s / n;
      return Math.max(0, Math.round((s2 / n) - mean * mean));
    } catch (e) { return null; }
  }

  // 미리보기 상자를 카메라 영상 비율에 맞춘다 — 봉투가 잘리지 않고 화면 폭을 꽉 채우게
  function fitPreview() {
    const wrap = cam.wrap;
    if (!wrap || !cam.video) return;
    const vw = cam.video.videoWidth, vh = cam.video.videoHeight;
    if (!vw || !vh) return;
    wrap.style.setProperty('--camAR', vw + ' / ' + vh);
  }

  async function startCamera() {
    const my = ++camToken;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setStatus('이 브라우저에서는 카메라를 열 수 없어요. 아래 샘플 봉투로 체험해 보세요.', 'err');
      return false;
    }
    try {
      setStatus('카메라 여는 중…', 'busy');
      // 해상도를 최대한 높게(1080p 이상) 요청한다 — 판독 정확도가 화질에 크게 좌우된다
      const want = {
        video: {
          facingMode: { ideal: 'environment' },
          width: { ideal: 1920, min: 1280 },
          height: { ideal: 1080, min: 720 },
          frameRate: { ideal: 30 },
          resizeMode: 'none'
        },
        audio: false
      };
      let stream = await navigator.mediaDevices.getUserMedia(want);
      if (my !== camToken) { stream.getTracks().forEach((t) => t.stop()); return false; }
      // 실제 들어온 해상도가 낮으면 한 번 더 높여 요청한다(기기 기본값이 640×480 인 경우가 있다)
      try {
        const tk = stream.getVideoTracks()[0];
        const st = tk && tk.getSettings ? tk.getSettings() : {};
        if ((st.width || 0) < 1280) {
          const hi = await navigator.mediaDevices.getUserMedia({
            video: { facingMode: { ideal: 'environment' },
              width: { exact: 1920 }, height: { exact: 1080 }, resizeMode: 'none' }, audio: false });
          stream.getTracks().forEach((t) => t.stop());
          stream = hi;
        }
      } catch (e) { /* 기기가 1080p 를 강제로 줄 수 없으면 그대로 쓴다 */ }
      if (my !== camToken) { stream.getTracks().forEach((t) => t.stop()); return false; }
      // 초점·노출·색을 계속 자동으로 맞춰 두어 손으로 든 봉투도 선명하게
      try {
        const tk = stream.getVideoTracks()[0];
        const caps = (tk && tk.getCapabilities) ? tk.getCapabilities() : {};
        const adv = [];
        let focusWanted = '';
        if (Array.isArray(caps.focusMode) && caps.focusMode.includes('continuous')) focusWanted = 'continuous';
        else if (Array.isArray(caps.focusMode) && caps.focusMode.includes('single-shot')) focusWanted = 'single-shot';
        if (focusWanted) adv.push({ focusMode: focusWanted });
        if (Array.isArray(caps.exposureMode) && caps.exposureMode.includes('continuous')) adv.push({ exposureMode: 'continuous' });
        if (Array.isArray(caps.whiteBalanceMode) && caps.whiteBalanceMode.includes('continuous')) adv.push({ whiteBalanceMode: 'continuous' });
        if (adv.length) {
          await tk.applyConstraints({ advanced: adv });
          focusModeNow = focusWanted;            // 지금 적용된 초점 방식(상태 표시·검증용)
        }
      } catch (e) { /* 미지원 기기는 그대로 */ }
      cam.stream = stream;
      cam.video.srcObject = stream;
      cam.video.hidden = false;
      cam.still.hidden = true;
      cam.wrap.classList.add('ready');
      cam.wrap.classList.remove('showstill');
      hideRecBox();
      try { await cam.video.play(); } catch (e) {}
      cam.on = true;
      source = { type: 'camera', el: cam.video, name: '카메라' };
      fitPreview();
      cam.video.addEventListener('loadedmetadata', fitPreview);
      cam.video.addEventListener('resize', fitPreview);
      setTimeout(fitPreview, 300);
      camState('ready');
      warmUp();                     // 카메라가 켜지면 엔진도 같이 데운다
      const tk = stream.getVideoTracks()[0];
      const st = (tk && tk.getSettings) ? tk.getSettings() : {};
      setStatus(`카메라를 켰습니다 (${st.width || cam.video.videoWidth}×${st.height || cam.video.videoHeight}) — 편지를 비추면 바로 안내합니다`);
      // 카메라를 열면 자동 연속 판독을 기본으로 켠다(사용자가 끈 경우만 제외)
      if (settings.autoScan !== false) setAutoScan(true);
      return true;
    } catch (e) {
      cam.on = false;
      camState('off');
      setStatus('카메라를 열 수 없습니다 (' + (e && e.name ? e.name : '오류') + ') — 사진 파일이나 샘플 봉투로 시험해 보세요.', 'err');
      return false;
    }
  }

  function stopCamera() {
    camToken++;
    setAutoScan(false, { keepPref: true });
    hideRecBox();
    if (cam.stream) { cam.stream.getTracks().forEach((t) => t.stop()); cam.stream = null; }
    cam.on = false;
    cam.video.hidden = true;
    camState('off');
    if (source.type === 'camera') source = { type: 'none', el: null, name: '' };
  }

  function showImage(src, name) {
    stopCamera();
    hideRecBox();
    setAutoScan(false, { keepPref: true });
    cam.still.src = src;
    cam.still.hidden = false;
    cam.wrap.classList.add('ready', 'showstill');
    source = { type: 'image', el: cam.still, name: name || '사진' };
    warmUp();
    setStatus(`${escapeHtml(name || '사진')} 불러옴 — <b>지금 바로 판독</b>을 누르세요`);
  }

  function makeCanvas(img, sx, sy, sw, sh, targetW, pre, maxUp) {
    targetW = targetW || 1400;
    let scale = targetW / Math.max(1, sw);
    scale = Math.max(0.35, Math.min(maxUp || 3, scale));
    const c = document.createElement('canvas');
    c.width = Math.max(1, Math.round(sw * scale));
    c.height = Math.max(1, Math.round(sh * scale));
    const ctx = c.getContext('2d', { willReadFrequently: true });
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    if (ctx.filter !== undefined) ctx.filter = 'contrast(1.12) brightness(1.03)';
    ctx.drawImage(img, sx, sy, sw, sh, 0, 0, c.width, c.height);
    if (ctx.filter !== undefined) ctx.filter = 'none';
    if (pre !== false) preprocess(ctx, c.width, c.height);
    return c;
  }

  // 그레이스케일 + 2%·98% 대비 스트레치 (조명 편차 보정)
  //  sharpen=true 이면 한 번 더 날카롭게 해 작은 글씨도 또렷하게 만든다.
  function preprocess(ctx, w, h, sharpen) {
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
    if (sharpen && w > 3 && h > 3) {
      // 언샤프 마스크(3×3 상자 흐림 대비) — 대비 보정한 값을 이웃과 비교해 세운다
      const tmp = new Uint8ClampedArray(n);
      for (let i = 0; i < n; i++) tmp[i] = lut[gray[i]];
      for (let y = 0; y < h; y++) {
        const r = y * w;
        for (let x = 0; x < w; x++) {
          const i = r + x;
          if (x === 0 || y === 0 || x === w - 1 || y === h - 1) { gray[i] = tmp[i]; continue; }
          const blur = (tmp[i] * 4 + tmp[i - 1] + tmp[i + 1] + tmp[i - w] + tmp[i + w]) / 8;
          gray[i] = Math.max(0, Math.min(255, tmp[i] * 1.55 - blur * 0.55));
        }
      }
    } else {
      for (let i = 0; i < n; i++) gray[i] = lut[gray[i]];
    }
    for (let i = 0, p = 0; i < n; i++, p += 4) {
      const v = gray[i];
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

  // 카메라·사진의 '전체 화면'을 그대로 넘긴다 — 받는 사람 주소 영역은 먼저 초고속 블록 탐지로 찾는다
  //  (탐지·표시용이므로 전처리 없이 가볍게 1000px 로만 줄여 둔다. OCR 은 필요한 부분만 따로 만든다)
  function grab() {
    if (testFrame && testFrame.naturalWidth) {
      const im = testFrame, sw = im.naturalWidth, sh = im.naturalHeight;
      return {
        canvas: makeCanvas(im, 0, 0, sw, sh, 1000, false), source: '카메라(테스트 프레임)',
        kind: 'image', el: im, sx: 0, sy: 0, sw, sh, fullCanvas: null
      };
    }
    if (source.type === 'camera' && cam.video.videoWidth) {
      const v = cam.video, sw = v.videoWidth, sh = v.videoHeight;
      return {
        canvas: makeCanvas(v, 0, 0, sw, sh, 1000, false), source: '카메라(전체 화면)',
        kind: 'camera', el: v, sx: 0, sy: 0, sw, sh, fullCanvas: null
      };
    }
    if (source.type === 'image' && cam.still.naturalWidth) {
      const im = cam.still, sw = im.naturalWidth, sh = im.naturalHeight;
      return {
        canvas: makeCanvas(im, 0, 0, sw, sh, 1000, false), source: im.dataset.name || '사진',
        kind: 'image', el: im, sx: 0, sy: 0, sw, sh, fullCanvas: null
      };
    }
    return null;
  }

  // 캔버스 좌표 박스 → 원본 좌표 → OCR 이 잘 읽는 폭(기본 1000px)으로 자른다
  //  고해상도(1080p) 영상 원본에서 잘라 내므로 폰 화면 배율에서도 글자가 뭉개지지 않는다
  function cropForOcr(shot, box, targetW, opts) {
    opts = opts || {};
    const k = shot.canvas.width ? shot.sw / shot.canvas.width : 1;
    const sx = Math.max(0, Math.min(shot.sw - 8, box.x0 * k));
    const sy = Math.max(0, Math.min(shot.sh - 8, box.y0 * k));
    const cw = Math.max(16, Math.min(shot.sw - sx, (box.x1 - box.x0) * k));
    const ch = Math.max(12, Math.min(shot.sh - sy, (box.y1 - box.y0) * k));
    const tw = targetW || OCR_CROP_W;
    return makeCanvas(shot.el, sx, sy, cw, ch, tw, true, 6);
  }

  // 전체 프레임 폴백용(1-pass 로 확신이 없을 때만 만든다) — 작게 줄여 잡음 많은 사진에서도 느려지지 않게
  function makeFullCanvas(shot) {
    return makeCanvas(shot.el, 0, 0, shot.sw, shot.sh, FULL_FRAME_W, true);
  }

  // 자동 판별한 수취인 영역을 화면 위에 표시
  function showRecBox(box, cw, ch) {
    const el2 = $('#recBox');
    if (!el2) return;
    if (!box || !cw || !ch) { el2.hidden = true; return; }
    lastBoxDraw = { box: box, cw: cw, ch: ch };
    const wrap = cam.wrap, rw = wrap.clientWidth, rh = wrap.clientHeight;
    let vw, vh, fit;
    if (source.type === 'camera' && cam.video.videoWidth) { vw = cam.video.videoWidth; vh = cam.video.videoHeight; fit = 'contain'; }
    else if (source.type === 'image' && cam.still.naturalWidth) { vw = cam.still.naturalWidth; vh = cam.still.naturalHeight; fit = 'contain'; }
    else { el2.hidden = true; return; }
    // 영상이 미리보기 상자를 꽉 채우는 경우(cover)와 여백이 생기는 경우(contain)를 화면에서 직접 판단
    const rAspect = rh ? rw / rh : 0, vAspect = vh ? vw / vh : 0;
    const mode = (rAspect && vAspect && Math.abs(rAspect - vAspect) < 0.03) ? 'cover' : fit;
    const scale = mode === 'cover' ? Math.max(rw / vw, rh / vh) : Math.min(rw / vw, rh / vh);
    const ox = (rw - vw * scale) / 2, oy = (rh - vh * scale) / 2;
    const k = vw / cw;
    el2.style.left = Math.round(ox + box.x0 * k * scale) + 'px';
    el2.style.top = Math.round(oy + box.y0 * k * scale) + 'px';
    el2.style.width = Math.round((box.x1 - box.x0) * k * scale) + 'px';
    el2.style.height = Math.round((box.y1 - box.y0) * k * scale) + 'px';
    el2.hidden = false;
  }
  function hideRecBox() { const el2 = $('#recBox'); if (el2) el2.hidden = true; }
  // 미리보기 크기가 바뀌면(⛶ 크게 보기·화면 회전) 표시한 수취인 영역 상자를 다시 그린다
  let lastBoxDraw = null;
  function relayoutRecBox() {
    if (!lastBoxDraw) return;
    setTimeout(() => { if (lastBoxDraw) showRecBox(lastBoxDraw.box, lastBoxDraw.cw, lastBoxDraw.ch); }, 30);
  }

  // ── OCR ─────────────────────────────────────────────────
  let worker = null, workerLang = null, ocrBusy = false, workerWarm = false, warmTask = null;
  // 고해상도 카메라(1080p)에서 잘라 내는 OCR 크기 — 폰 화면에서도 글자가 살아 있는 폭
  const OCR_CROP_W = 1000;      // 수취인 주소 크롭(900~1100 권장)
  const FULL_FRAME_W = 1100;    // 확신이 낮을 때 전체 프레임 폴백
  const TESS_OPTS = {
    workerPath: 'vendor/worker.min.js',
    corePath: 'vendor/core',
    langPath: 'vendor/lang',
    workerBlobURL: true
  };

  async function ensureWorker() {
    const lang = settings.lang || 'kor';
    if (worker && workerLang === lang && workerWarm) return worker;
    if (worker) { try { await worker.terminate(); } catch (e) {} worker = null; }
    workerWarm = false;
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
    workerWarm = true;
    return worker;
  }

  // 엔진을 미리 데워 둔다 — 앱을 열 때·카메라를 켤 때 바로 불러 첫 판독 대기(0.6초+)를 없앤다
  function warmUp() {
    const lang = settings.lang || 'kor';
    if (worker && workerWarm && workerLang === lang) return Promise.resolve(true);
    if (warmTask) return warmTask;
    warmTask = (async () => {
      try {
        const w = await ensureWorker();
        // 빈 종이 한 장을 한 번 읽어 내부 버퍼까지 데워 둔다(첫 실제 판독이 느리지 않게)
        const t = document.createElement('canvas');
        t.width = 96; t.height = 32;
        const tc = t.getContext('2d');
        tc.fillStyle = '#fff'; tc.fillRect(0, 0, 96, 32);
        tc.fillStyle = '#111'; tc.font = 'bold 18px sans-serif';
        tc.fillText('우 00000', 4, 23);
        await w.recognize(t, {}, { text: true, blocks: false });
        return true;
      } catch (e) {
        if (window.__ps) window.__ps.warmError = String((e && e.message) || e);
        return false;
      } finally { warmTask = null; }
    })();
    return warmTask;
  }

  async function recognize(canvas, out) {
    const w = await ensureWorker();
    const res = await w.recognize(canvas, {}, out || { blocks: true, text: true });
    return res.data || {};
  }

  // 글자만 필요할 때(1-pass 크롭) — 블록·줄 구조를 만들지 않아 더 빠르다
  function recognizeText(canvas) {
    return recognize(canvas, { text: true, blocks: false });
  }

  // ── 스캔 파이프라인 ──────────────────────────────────────
  //  ① 초고속 블록 탐지(Canvas, 10~30ms)로 봉투에서 받는 사람 주소 영역만 잡는다
  //  ② 그 영역만 1000px 로 줄여(대비+샤픈) OCR 을 단 1회 — 원본은 1080p 영상 프레임 그대로
  //  ③ 읽힌 우편번호가 팀을 유일하게 정하면 다로 안내(고속)
  //  ④ 확신이 낮을 때만 전체 프레임을 한 번 더 읽는다(기존 폴백)
  let scanToken = 0;
  const textDetector = (function () {
    try { return (typeof window.TextDetector === 'function') ? new window.TextDetector() : null; } catch (e) { return null; }
  })();

  function speedLabel(ms, extra) {
    const s = ms < 1000 ? (ms / 1000).toFixed(2) + '초' : (ms / 1000).toFixed(1) + '초';
    return '⚡ ' + s + (extra ? ' · ' + extra : '');
  }
  function showSpeed(ms, extra, detail) {
    const box = $('#scanSpeed'), t = $('#scanSpeedText');
    if (!box || !t) return;
    t.textContent = (ms < 1000 ? (ms / 1000).toFixed(2) + '초' : (ms / 1000).toFixed(1) + '초');
    box.hidden = false;
    box.dataset.fast = extra === '우편번호' ? 'zip' : 'ocr';
    box.title = detail || ('판독 ' + Math.round(ms) + 'ms');
  }

  // 봉투 안 받는 사람 주소 영역 찾기 — TextDetector(있으면) → Canvas 블록 탐지
  async function detectRecipientFast(shot) {
    const t0 = performance.now();
    if (textDetector && shot.el) {
      try {
        const items = await textDetector.detect(shot.el);
        const list = (items || []).filter((it) => it && it.boundingBox);
        const text = list.map((it) => String(it.rawValue || '').trim()).filter(Boolean).join('\n');
        if (text && /(로|길|동|\d{4,5})/.test(text)) {
          return { text: text, ms: Math.round(performance.now() - t0), source: 'TextDetector' };
        }
        if (list.length) {
          // 글자는 못 읽었어도 글자 상자는 받았다 — 가장 큰 상자를 잘라 Tesseract 로 읽는다
          let bestBox = null, bestArea = 0;
          list.forEach((it) => {
            const b = it.boundingBox;
            const area = (b.width || 0) * (b.height || 0);
            if (area > bestArea) { bestArea = area; bestBox = b; }
          });
          if (bestBox && bestBox.width > 20 && bestBox.height > 12) {
            const kx = shot.canvas.width / shot.sw, ky = shot.canvas.height / shot.sh;
            return {
              box: { x0: bestBox.x * kx, y0: bestBox.y * ky, x1: (bestBox.x + bestBox.width) * kx, y1: (bestBox.y + bestBox.height) * ky },
              ms: Math.round(performance.now() - t0), source: 'TextDetector(영역)'
            };
          }
        }
      } catch (e) { /* 미지원·오류 → Canvas 탐지 */ }
    }
    const r = fastRecipient(shot);
    return { box: r.box, score: r.score, det: r.det, ms: Math.round(performance.now() - t0), source: 'Canvas' };
  }

  /** 손으로 시킨 판독인가 — 주소가 같아도 반드시 다시 안내한다. */
  function isManualTrigger(trigger) {
    return /^(manual|file|sample|auto|bench|tap)/.test(String(trigger || ''));
  }

  /**
   * 이번 판독이 ‘새 편지’인가 — 봉투가 치워졌다가 새로 들어왔거나, 직전에 읽은 화면과 확실히 다르면 true.
   * false 면 같은 편지를 그대로 비추고 있다는 뜻이므로 같은 주소를 다시 안내하지 않는다.
   */
  function sceneReplacedNow(trigger, nowGrid) {
    if (isManualTrigger(trigger)) return true;
    if (watch.strongPeak) return true;                 // 봉투를 치웠다 새로 놓는 큰 움직임
    const prev = watch.base;
    if (!prev || !nowGrid) return false;
    const diff = sceneDiff(prev, nowGrid);             // 흔들림을 감안한 비교
    return !!diff && diff.cells >= REPLACE_CELLS && diff.mad >= REPLACE_MAD;
  }

  /** 3×3 평균 — 센서·압축 노이즈를 가라앉히고 글씨처럼 큰 무늬는 남긴다. */
  function blurGrid(g, w, h) {
    const out = new Uint8ClampedArray(g.length);
    for (let y = 0; y < h; y++) {
      const y0 = Math.max(0, y - 1), y1 = Math.min(h, y + 2);
      for (let x = 0; x < w; x++) {
        const x0 = Math.max(0, x - 1), x1 = Math.min(w, x + 2);
        let sum = 0, n = 0;
        for (let yy = y0; yy < y1; yy++) for (let xx = x0; xx < x1; xx++) { sum += g[yy * w + xx]; n++; }
        out[y * w + x] = n ? Math.round(sum / n) : g[y * w + x];
      }
    }
    return out;
  }

  /** 두 화면을 ±SAME_SCENE_SHIFT 칸 밀어 보며 가장 비슷한 차이를 잰다(손떨림에 강함). */
  function sceneDiff(a, b) {
    if (!a || !b || a.length !== b.length) return null;
    const w = GW, h = GH;
    const A = blurGrid(a, w, h), B = blurGrid(b, w, h);
    let bestCells = Infinity, bestMad = Infinity;
    for (let dy = -SAME_SCENE_SHIFT; dy <= SAME_SCENE_SHIFT; dy++) {
      const y0 = Math.max(0, dy), y1 = Math.min(h, h + dy);
      if (y1 <= y0) continue;
      for (let dx = -SAME_SCENE_SHIFT; dx <= SAME_SCENE_SHIFT; dx++) {
        const x0 = Math.max(0, dx), x1 = Math.min(w, w + dx);
        if (x1 <= x0) continue;
        const n = (x1 - x0) * (y1 - y0);
        let sa = 0, sb = 0;
        for (let y = y0; y < y1; y++) {
          const ra = y * w, rb = (y - dy) * w - dx;
          for (let x = x0; x < x1; x++) { sa += A[ra + x]; sb += B[rb + x]; }
        }
        const ma = sa / n, mb = sb / n;
        let cells = 0, sad = 0;
        for (let y = y0; y < y1; y++) {
          const ra = y * w, rb = (y - dy) * w - dx;
          for (let x = x0; x < x1; x++) {
            const d2 = Math.abs((A[ra + x] - ma) - (B[rb + x] - mb));
            sad += d2;
            if (d2 >= 12) cells++;
          }
        }
        const mad = sad / n;
        if (cells < bestCells || (cells === bestCells && mad < bestMad)) { bestCells = cells; bestMad = mad; }
      }
    }
    if (!isFinite(bestCells)) return null;
    return { cells: bestCells, mad: bestMad };
  }

  async function doScan(trigger) {
    if (ocrBusy) return;
    const shot = grab();
    if (!shot) {
      setStatus('카메라를 켜거나 사진·샘플 봉투를 골라 주세요', 'err');
      if (settings.mode === 'person') renderFail('아직 판독할 사진이 없습니다');
      return;
    }
    ocrBusy = true;
    const myToken = ++scanToken;
    const t0 = performance.now();
    watch.lastScanAt = Date.now();
    watch.scans++;
    // 이번 판독이 ‘새 편지’인지 먼저 판정한다(직전에 읽은 화면과 비교).
    const nowGrid = grayNow();
    const sceneReplaced = sceneReplacedNow(trigger, nowGrid);
    watch.lastReplaced = sceneReplaced;
    if (sceneReplaced) watch.replaces++;
    watch.strongPeak = false;         // 이 장면에 대한 판정은 끝났다
    watch.base = nowGrid;             // 이 순간의 화면을 '읽은 화면'으로 기억 — 다음 비교 기준
    window.__ps && (window.__ps.lastSceneReplaced = sceneReplaced);
    if (window.__ps) window.__ps.lastScanStartAt = watch.lastScanAt;
    $('#btnScan').classList.add('busy');
    if (cam.on || testFrame) camState('scan');
    const timings = { detect: 0, ocr1: 0, ocr2: 0, total: 0 };
    let path = '1-pass';
    let cropCanvasForSharp = null;              // 이번 판독에서 OCR 에 넘긴 글자 영역
    try {
      setStatus('판독 중…', 'busy');
      let region = null, usedData = null, match = null, fastZip = false, detSource = '';

      // ① 수취인 주소 영역을 먼저 찾는다(OCR 전에, 10~30ms)
      const td = await detectRecipientFast(shot);
      timings.detect = td.ms || 0;
      detSource = td.source || '';
      if (myToken !== scanToken) return;

      if (td.text) {
        // ②-a TextDetector 가 글자까지 줘다 — OCR 없이 바로 매칭
        path = 'TextDetector';
        usedData = { text: td.text, confidence: 0 };
        const m = pickMatch(td.text);
        if (m) { match = m; fastZip = m.type === 'zip'; }
      } else if (td.box) {
        region = { box: td.box, score: td.score || 0, source: td.source };
        // ②-b 그 영역만 잘라 OCR 1회
        try {
          const crop = cropForOcr(shot, td.box, OCR_CROP_W, { sharpen: true });
          cropCanvasForSharp = crop;
          // 화질 확인용: OCR 에 넘긴 크롭 크기와 원본(영상 프레임) 크기를 남긴다
          window.__ps.lastCrop = { w: crop.width, h: crop.height, srcW: shot.sw, srcH: shot.sh,
            srcBox: { w: Math.round(td.box.x1 - td.box.x0), h: Math.round(td.box.y1 - td.box.y0) } };
          const t1 = performance.now();
          const data = await recognizeText(crop);
          timings.ocr1 = Math.round(performance.now() - t1);
          if (myToken !== scanToken) return;
          const txt = String(data.text || '').trim();
          if (txt) {
            usedData = data;
            const m = pickMatch(txt);
            if (m) { match = m; fastZip = m.type === 'zip'; }
          }
        } catch (e) { /* 1-pass 실패 → 전체 프레임 폴백 */ }
      }

      // ③ 확신이 낮으면 전체 프레임을 한 번 더 읽어 확인한다(기존 방식 폴백)
      if (!isConfidentMatch(match)) {
        path = match ? 'full-frame(보강)' : 'full-frame(폴백)';
        const full = shot.fullCanvas || (shot.fullCanvas = makeFullCanvas(shot));
        const t2 = performance.now();
        const data = await recognize(full);
        timings.ocr2 = Math.round(performance.now() - t2);
        if (myToken !== scanToken) return;
        const reg2 = detectRecipientRegion(data, full.width, full.height);
        if (reg2 && reg2.box) {
          const kx = shot.canvas.width / full.width, ky = shot.canvas.height / full.height;
          region = {
            box: { x0: reg2.box.x0 * kx, y0: reg2.box.y0 * ky, x1: reg2.box.x1 * kx, y1: reg2.box.y1 * ky },
            score: reg2.score || 0, source: '전체 프레임'
          };
        }
        const m2 = pickMatch(String(data.text || ''));
        if (m2 && (!match || m2.score >= match.score - 6)) {
          match = m2; usedData = data; fastZip = m2.type === 'zip';
        } else if (!usedData) usedData = data;
      }

      showRecBox(region && region.box, shot.canvas.width, shot.canvas.height);
      const ms = Math.round(performance.now() - t0);
      timings.total = ms;
      window.__ps.scans = (window.__ps.scans || 0) + 1;
      window.__ps.lastRegion = region ? region.box : null;
      window.__ps.lastTimings = timings;
      window.__ps.lastPath = path;
      window.__ps.lastDetect = detSource;
      window.__ps.lastCanvas = { w: shot.canvas.width, h: shot.canvas.height };
      const raw = ((usedData && usedData.text) || '').trim();
      el.raw.textContent = raw || '—';
      // 선명도는 '글자 영역'에서 잰다 — 봉투 테두리는 흐려도 날카로워서 전체 화면으로는 흐림을 못 잡는다
      const sharp = sharpnessOf(cropCanvasForSharp || shot.canvas);
      cropCanvasForSharp = null;
      const blurry = (sharp != null && sharp < BLUR_MIN);
      window.__ps.lastSharp = sharp;
      // 흐릿하게 비취면 결과와 상관없이 초점을 다시 잡아 둔다(다음 장부터 선명하게)
      if (blurry && cam.on) refocusCamera('흐림');
      if (!match) {
        showSpeed(ms, '', '판독 ' + Math.round(ms) + 'ms · ' + path + (sharp != null ? ' · 선명도 ' + sharp : ''));
        watch.lastMissAt = Date.now();
        renderFail('주소를 찾지 못했습니다', raw);
        if (cam.on || testFrame) camState('miss');
        setStatus('주소를 찾지 못했어요 — 봉투 전체가 보이게, 밝게 비춰 주세요', 'err');
        // 새 편지가 흐려서 못 읽었으면 바로 초점을 다시 잡고 한 번 더 읽는다
        const isRetry = /refocus/.test(String(trigger));
        if (cam.on && !blurry) refocusCamera('판독 실패');
        if (cam.on) {
          if (blurry && !isRetry) {
            setStatus('화면이 흐려요 — 초점을 다시 맞추고 한 번 더 읽습니다', 'busy');
            setTimeout(() => { if (!ocrBusy && autoTimer) doScan('refocus'); }, 420);
          }
        }
        return;
      }
      const conf = Math.round((usedData && usedData.confidence) || 0);
      const typeTxt = match.type === 'road' ? '도로명+번호' : match.type === 'jibun' ? '동+번지'
        : match.type === 'road-near' ? '도로명(범위 밖 근사)' : match.type === 'zip' ? '우편번호 고속' : '동/도로명만';
      const scoreText = `${typeTxt} · 확신 ${Math.round(Math.min(100, match.score))}점 · OCR 신뢰 ${conf}% · ${ms}ms · ${path}`;
      showSpeed(ms, fastZip ? '우편번호' : '',
        `판독 ${ms}ms (영역 찾기 ${timings.detect}ms · OCR1 ${timings.ocr1}ms · OCR2 ${timings.ocr2}ms · ${path})`);
      const text = renderResult(match, { address: match.label, scoreText, raw, sceneReplaced });
      if (cam.on || testFrame) camState('done');
      watch.lastMissAt = 0;           // 읽었으니 '못 읽음' 대기 해제
      setStatus(`판독 완료 (${speedLabel(ms)}${fastZip ? ' · 우편번호 고속' : ''}) — ${escapeHtml(text)}`);
    } catch (e) {
      console.error(e);
      const msg = (e && e.message) ? e.message : String(e);
      hideRecBox();
      if (cam.on || testFrame) camState('miss');
      renderFail('판독 중 문제가 생겼습니다', msg);
      setStatus('판독 실패: ' + escapeHtml(msg.slice(0, 90)), 'err');
    } finally {
      ocrBusy = false;
      watch.lastScanMs = Date.now() - t0;
      $('#btnScan').classList.remove('busy');
      window.__ps.lastDoneAt = Date.now();
    }
  }

  // 예전 2-pass 방식(전체 1400px → 크롭 1100px+) — 속도 비교·장애 시 대비용으로 그대로 남겨 둔다
  async function doScanLegacy() {
    const shot = grab();
    if (!shot) return null;
    const t0 = performance.now();
    const full = makeCanvas(shot.el, 0, 0, shot.sw, shot.sh, 1400, true);
    const data = await recognize(full);
    const region = detectRecipientRegion(data, full.width, full.height);
    let match = matchOcr(data), usedData = data;
    if (region && region.box) {
      const bw = region.box.x1 - region.box.x0, bh = region.box.y1 - region.box.y0;
      const areaRatio = (bw * bh) / (full.width * full.height);
      if (areaRatio < 0.8 && bw > 30 && bh > 20) {
        const kx = shot.sw / full.width, ky = shot.sh / full.height;
        const sx = Math.max(0, region.box.x0 * kx), sy = Math.max(0, region.box.y0 * ky);
        const cw = Math.min(shot.sw - sx, bw * kx), chh = Math.min(shot.sh - sy, bh * ky);
        const crop = makeCanvas(shot.el, sx, sy, cw, chh, Math.min(1600, Math.max(1100, Math.round(cw))));
        const data2 = await recognize(crop);
        const m2 = matchOcr(data2);
        if (m2 && (!match || m2.score >= match.score - 6)) { match = m2; usedData = data2; }
      }
    }
    return { ms: Math.round(performance.now() - t0), match: match, text: (usedData && usedData.text) || '' };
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

  // ── 자동 연속 판독 (화면 변화·안정화 감지) ────────────────
  //  카메라는 계속 켜 두고 0.2초마다 화면을 아주 작게(96×72) 떠서 앞 화면과 비교한다.
  //  · 새 편지가 들어와 움직임이 멈추면(0.2~0.35초) 곧바로 판독 → 버튼 없이 음성 안내
  //  · 흰 봉투끼리 바뀌어 전체 밝기가 비슷해도, 확실히 바뀐 칸의 비율("강한 차이")로 잡는다
  //    — 밝기 평균만 보면 흰 봉투 교체를 100% 놓친다(실측: 평균 0.4 vs 흔들림 2.2)
  //  · 새 편지가 들어오면 '못 읽음' 대기(쿨다운)를 즉시 지우고 바로 다시 판독한다
  //  · 그래도 놓칠 때를 위해 0.9초마다 한 번씩은 계속 본다(자동 판독의 안전망)
  const watch = {
    timer: null, cv: null, ctx: null,
    prev: null,        // 바로 전 틱의 회색 화면(움직임 판정)
    base: null,        // 마지막 판독을 시작한 순간의 화면(조용한 교체 판정)
    moving: false, stable: 0, moveSince: 0,
    lastScanAt: 0, lastMissAt: 0, ticks: 0, moves: 0, interval: 200,
    noFrame: 0, scans: 0, lastScanMs: 0,
    coolUntil: 0,                             // v1.0.11 — 안내 직후 0.5초 휴지가 끝나는 시각
    strongPeak: false, strongPeaks: 0,        // 봉투를 치우거나 새로 놓은 큰 움직임이 있었는가
    lastReplaced: false, replaces: 0          // 이번 판독이 ‘새 편지’였는가(진단용)
  };
  const GW = 96, GH = 72;      // 비교용 화면 크기 — 48×36 은 글자가 뭉개져 흰 봉투 교체를 놓친다
  const MOV_DIFF = 2.6;        // 평균 밝기 차 — 편지·손이 움직이면 쉽게 넘는다
  const MOV_STRONG = 0.006;    // 확실히 바뀐 칸 비율(96×72의 0.6%) — 비슷한 밝기의 다른 봉투도 잡는다
  const STILL_DIFF = 1.9;      // 이 아래로 조용해지면 '자리 잡았다'
  const STILL_STRONG = 0.004;
  const CONTENT_DIFF = 2.2;    // 마지막으로 읽은 화면과 이만큼 다르면 '다른 편지'(조용한 교체)
  const CONTENT_STRONG = 0.010;
  const IDLE_GAP = 2000;       // 변화를 못 잡아도 이 간격으로 계속 본다(새 편지 자동 판독의 안전망)
  const MISS_GAP = 2200;       // 못 읽었을 때 다시 보는 간격(예전 6초 → 2.2초)
  // v1.0.11 — 주소를 안내한 직후 이 시간(0.5초) 동안은 다음 프레임을 읽지 않는다.
  //   안내가 끝나면 집배원이 편지를 빼내는 손이 화면에 들어오는데, 그 순간을 다시 읽으면
  //   간판·손 글씨를 주소로 오인하거나 같은 주소를 또 읽어 준다. 0.5초 뒤 자연스럽게 재개한다.
  const COOL_MS = 500;

  // ── ‘새 편지인가’ 판정 (v1.0.4) ───────────────────────────────────────────
  //  같은 편지를 그대로 비추는 동안의 재판독은 다시 안내하지 않고,
  //  봉투가 실제로 바뀌었으면 같은 주소라도 다시 안내한다.
  const STRONG_WHOLE_RATIO = 0.60;   // 화면 전체가 딴 것으로 바뀜(바뀐 칸 비율)
  const STRONG_WHOLE_MAD = 40;       // 그때의 평균 밝기 차
  const STRONG_AC_RATIO = 0.28;      // 무늬(평균을 뺀 차이)가 크게 바뀜
  const STRONG_AC_MAD = 7.0;
  const SAME_SCENE_SHIFT = 3;        // ±3칸(96×72)까지는 손떨림으로 보고 같은 장면으로 본다
  const REPLACE_CELLS = 90;          // 직전에 읽은 장면과 이만큼(칸) 이상 다르면 다른 편지
  const REPLACE_MAD = 2.6;

  function watchEl() {
    if (testFrame && testFrame.naturalWidth) return testFrame;
    if (source.type === 'camera' && cam.on && cam.video.videoWidth) return cam.video;
    if (source.type === 'image' && cam.still.naturalWidth) return cam.still;
    return null;
  }

  // 지금 화면을 96×72 회색으로 뜬다(약 1ms). 못 뜨면 null
  function grayNow() {
    const el2 = watchEl();
    if (!el2) return null;
    if (!watch.cv) {
      watch.cv = document.createElement('canvas');
      watch.cv.width = GW; watch.cv.height = GH;
      watch.ctx = watch.cv.getContext('2d', { willReadFrequently: true });
    }
    try { watch.ctx.drawImage(el2, 0, 0, GW, GH); } catch (e) { return null; }
    let d;
    try { d = watch.ctx.getImageData(0, 0, GW, GH).data; } catch (e) { return null; }
    const n = GW * GH;
    const g = new Uint8ClampedArray(n);
    for (let i = 0, p = 0; i < n; i++, p += 4) g[i] = (d[p] * 3 + d[p + 1] * 4 + d[p + 2]) >> 3;
    return g;
  }

  // 두 화면의 차이 — 평균 밝기 차 + '확실히 바뀐 칸' 비율(글자·테두리가 바뀐 곳)
  function grayDiff(a, b) {
    if (!a || !b || a.length !== b.length) return null;
    const n = a.length;
    let s = 0, st = 0;
    for (let i = 0; i < n; i++) {
      const dd = a[i] > b[i] ? a[i] - b[i] : b[i] - a[i];
      s += dd;
      if (dd > 12) st++;
    }
    return { mean: s / n, strong: st / n };
  }
  // 밝기가 전체적으로 조금 달라진 것은 '새 편지'가 아니다 — 평균 차를 빼고(AC) 다시 본다
  function grayDiffAC(a, b) {
    if (!a || !b || a.length !== b.length) return null;
    const n = a.length;
    let ma = 0, mb = 0;
    for (let i = 0; i < n; i++) { ma += a[i]; mb += b[i]; }
    ma /= n; mb /= n;
    let s = 0, st = 0;
    for (let i = 0; i < n; i++) {
      const dd = (a[i] - ma) - (b[i] - mb);
      const ad = dd < 0 ? -dd : dd;
      s += ad;
      if (ad > 12) st++;
    }
    return { mean: s / n, strong: st / n };
  }

  function watchTick() {
    if (!autoTimer) return;
    // 판독 직후 0.5초 휴지 — 화면도 세지 않고 그대로 쉰다(편지를 빼내는 동안의 헛판독 방지).
    if (watch.coolUntil && Date.now() < watch.coolUntil) { watch.coolHits = (watch.coolHits || 0) + 1; return; }
    watch.ticks++;
    const g = grayNow();
    if (!g) {
      // 카메라가 아직 준비 중이거나 한 장을 못 떠도, 오래 막혀 있으면 한 번은 시도한다
      watch.noFrame++;
      if (!ocrBusy && watch.noFrame > 8 && Date.now() - (watch.lastScanAt || 0) > 2500) {
        watch.noFrame = 0; kickScan('화면 없음');
      }
      return;
    }
    watch.noFrame = 0;
    if (watch.ticks % 25 === 0) focusNudge();
    const d = watch.prev ? grayDiff(g, watch.prev) : null;
    const dAC = watch.prev ? grayDiffAC(g, watch.prev) : null;
    watch.prev = g;                              // 판독 중에도 계속 갱신 — 끝난 뒤 헛 움직임을 만들지 않는다

    const isMove = !!d && (d.mean >= MOV_DIFF || d.strong >= MOV_STRONG ||
      (!!dAC && dAC.strong >= MOV_STRONG * 1.6));
    // ‘봉투를 치우거나 새로 놓는’ 큰 변화인가 — 다음 판독을 ‘새 편지’로 본다.
    // (화면 전체가 딴 것으로 바뀜: 바뀐 칸 60%↑ + 평균 차 40↑ / 무늬가 크게 바뀜)
    if (d && ((d.strong >= STRONG_WHOLE_RATIO && d.mean >= STRONG_WHOLE_MAD) ||
        (!!dAC && (dAC.strong >= STRONG_AC_RATIO || dAC.mean >= STRONG_AC_MAD)))) {
      watch.strongPeak = true;
      watch.strongPeaks = (watch.strongPeaks || 0) + 1;
    }
    if (isMove) {
      if (!watch.moving) {
        watch.moves++;
        watch.lastMissAt = 0;                    // 새 편지 → '못 읽음' 대기를 즉시 해제
        // 주의: 여기서 직전 안내(lastAnnouncedKey)를 지우면 안 된다!
        // 자동초점 흔들림·손떨림에도 이 신호가 나와서, 같은 편지를 비추는 동안
        // 같은 주소를 계속 다시 낭독하게 된다(v1.0.3 의 문제).
        // 장면 교체 여부는 판독 직전에 sceneReplacedNow() 로 따로 판정한다.
        if (!watch.moveSince) watch.moveSince = Date.now();
        camState('move');
        setStatus('새 편지를 감지했습니다 — 손을 멈추면 바로 읽습니다', 'busy');
      }
      watch.moving = true;
      watch.stable = 0;
      return;
    }

    if (watch.moving) {
      watch.stable++;
      const still = !d || (d.mean <= STILL_DIFF && d.strong <= STILL_STRONG);
      const held = Date.now() - (watch.moveSince || Date.now());
      // 자리 잡았다(0.2~0.3초) → 곧바로 판독. 계속 흔들려도 1.6초가 지나면 지금 화면으로 읽어 본다
      if ((still && (watch.stable >= 1 || held >= 200)) || held >= 1600) {
        watch.moving = false; watch.stable = 0; watch.moveSince = 0;
        if (!ocrBusy) kickScan('움직임 멈춤');
      }
      return;
    }

    if (ocrBusy) return;                         // 판독 중 — 화면만 지켜본다

    // ① 마지막으로 읽은 화면과 내용이 달라졌나 — 흰 봉투끼리 조용히 교체된 경우
    if (watch.base && Date.now() - (watch.lastScanAt || 0) > 500) {
      const c = grayDiffAC(g, watch.base);
      if (c && c.mean >= CONTENT_DIFF && c.strong >= CONTENT_STRONG) { kickScan('내용 변화'); return; }
    }
    // ② 변화를 못 잡아도 계속 본다(편지가 처음부터 놓여 있는 경우·놓친 경우의 안전망)
    //   폰에서 판독이 느리면(1초 이상) 쉬는 간격도 늘려 기기가 계속 바쁘지 않게 한다
    const gap = Date.now() - (watch.lastScanAt || 0);
    const slow = Math.max(IDLE_GAP, Math.min(3000, (watch.lastScanMs || 0) * 2));
    const need = (watch.lastMissAt && Date.now() - watch.lastMissAt < MISS_GAP) ? MISS_GAP : slow;
    if (gap >= Math.max(need, 700)) kickScan('정기');
  }

  function kickScan(why) {
    if (ocrBusy || !autoTimer) return false;
    doScan('watch' + (why ? ':' + why : ''));
    return true;
  }

  // 20초쯤 지나면 한 번씩 초점을 부드럽게 다시 요청한다(폰이 초점을 놓는 경우 대비 — 소리·화면 변화 없음)
  let focusNudgeAt = 0;
  function focusNudge() {
    if (!cam.on || ocrBusy) return;
    const now = Date.now();
    if (now - focusNudgeAt < 20000) return;
    focusNudgeAt = now;
    if (now - refocusAt < 3000) return;
    if (focusCaps().indexOf('continuous') >= 0) applyFocus('continuous');
  }

  let autoTimer = null;
  function autoOn() { return !!autoTimer; }
  function setAutoScan(on, opts) {
    opts = opts || {};
    const persist = !opts.keepPref;
    if (on) {
      if (!source.type || source.type === 'none') {
        setStatus('먼저 카메라를 켜거나 샘플 봉투를 골라 주세요', 'err');
        return;
      }
      if (persist) { settings.autoScan = true; saveSettings(); }
      if (autoTimer) return;
      watch.prev = null; watch.base = null; watch.moving = false; watch.stable = 0;
      watch.moveSince = 0; watch.lastMissAt = 0; watch.coolUntil = 0;
      autoTimer = setInterval(watchTick, watch.interval);
      $('#btnAuto').textContent = '⏸ 자동 판독 켜짐';
      $('#btnAuto').classList.add('on');
      const bs = $('#btnScan');
      if (bs) { bs.classList.add('assist'); bs.innerHTML = '🔍 지금 바로 판독 <span class="k">보조</span>'; }
      keepAwake(true);
      if (cam.on) camState('ready');
      if (window.__ps && window.__ps.paintAutoSw) window.__ps.paintAutoSw();
      doScan('auto');
    } else {
      if (persist) { settings.autoScan = false; saveSettings(); }
      if (autoTimer) clearInterval(autoTimer);
      autoTimer = null;
      keepAwake(false);
      $('#btnAuto').textContent = '🔁 자동 판독 끔';
      $('#btnAuto').classList.remove('on');
      const bs = $('#btnScan');
      if (bs) { bs.classList.remove('assist'); bs.innerHTML = '🔍 지금 바로 판독 <span class="k">1장</span>'; }
      if (cam.on) camState(opts.keepPref ? 'off' : 'paused');
      if (window.__ps && window.__ps.paintAutoSw) window.__ps.paintAutoSw();
    }
  }

  // ── CSV ─────────────────────────────────────────────────
  const ALIAS = {
    road: ['도로명', '도로명주소', '도로', '주소', '주소(도로명)'],
    no_from: ['시작번호', '번호시작', '시작', '건물번호', '번지', '본번'],
    no_to: ['끝번호', '번호끝', '끝'],
    sub: ['부번', '건물번호부번', '부번번호'],
    dong: ['동', '법정동', '동명'],
    jibun_from: ['번지시작'], jibun_to: ['번지끝'],
    zip: ['우편번호', '새우편번호', '우편번호5', '우편번호(5자리)'],
    odd: ['홀짝', '홀짝구분', '번지구분'],
    team: ['팀', '팀명', '집배팀', '담당팀'],
    gu: ['집배구', '구', '집배구역'],
    course: ['코스', '코스명', '집배코스'],
    name: ['담당자', '집배원', '성명', '이름', '담당', '담당(뒤3자리)', '담당(집배구 뒤 3자리)', '뒤3자리', '담당자명'],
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
      const oddTxt = get('odd');
      const odd = oddTxt === '홀' || oddTxt === '1' ? 1 : oddTxt === '짝' || oddTxt === '2' ? 2 : 0;
      list.push({
        road, dong,
        zip: zip5(get('zip')),
        odd,
        no_from: a == null ? (jibun == null ? 0 : jibun) : a,
        no_to: b == null ? (a == null ? (jibun == null ? 0 : jibun) : a) : b,
        sub: num(get('sub')) || 0,                       // v1.0.11 — 부번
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
    const head = ['도로명', '본번', '부번', '끝번호', '홀짝', '동', '우편번호', '팀', '집배구', '코스', '담당', '순로', '배달지'];
    const esc = (v) => { const s = String(v == null ? '' : v); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
    const lines = [head.join(',')];
    list.forEach((r) => lines.push([r.road, r.no_from, r.sub || '', r.no_to, r.odd === 1 ? '홀' : r.odd === 2 ? '짝' : '',
      r.dong, r.zip, r.team, r.gu, r.course, r.name, r.seq, r.place].map(esc).join(',')));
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
    $('#teamBox').classList.toggle('on', mode === 'person');
    const guBox = $('#guBox');
    if (guBox) guBox.classList.toggle('on', mode === 'course' || mode === 'seq');
    el.big.dataset.mode = mode;
    if (lastMatch) renderResult(lastMatch, Object.assign({}, lastExtra, { noBeep: true, forceVoice: true }));
    if (mode === 'person') {
      setStatus(sortTeam
        ? `집배구별분류 · ${escapeHtml(sortTeam)} 우편물을 집배구(뒤 3자리)만 안내합니다`
        : '집배구별분류 · 팀 + 집배구(뒤 3자리)를 함께 안내합니다 — 팀을 고르면 집배구만 안내합니다');
    } else if (mode === 'course' || mode === 'seq') {
      setStatus(myGuOn()
        ? `내 집배구 ${escapeHtml(guLabel(myGu.code))} — 이 집배구는 ${mode === 'course' ? '코스 숫자만' : '순로 숫자만'}, 다른 집배구는 "타 집배구"로 안내합니다`
        : (mode === 'course' ? '코스분류 — 집배구를 지정하면 코스 숫자만 안내합니다 (예: "1")' : '순로분류 — 집배구를 지정하면 순로 숫자만 안내합니다 (예: "1")'));
    } else if (mode === 'team') {
      setStatus('팀별분류 — 팀명만 안내합니다 (예: "개봉동팀")');
    }
  }

  function bindUI() {
    bindAdmin();
    bindDelivery();
    $$('#modes .mode').forEach((b) => b.addEventListener('click', () => { setMode(b.dataset.mode); }));
    $('#sortTeam').addEventListener('change', (e) => {
      sortTeam = e.target.value;
      try { localStorage.setItem(K_TEAM, sortTeam); } catch (err) {}
      renderTeamNow();
      setStatus(sortTeam
        ? `구분할 팀: ${escapeHtml(sortTeam)} — 이 팀 우편물은 집배구(뒤 3자리)만 안내합니다`
        : '구분할 팀: 전체 팀 — 팀 + 집배구를 같이 안내합니다');
      if (lastMatch) renderResult(lastMatch, Object.assign({}, lastExtra, { noBeep: true, forceVoice: true }));
    });

    // 내 집배구 지정(5자리 번호) — 드롭다운 또는 직접 입력
    const myGuSel = $('#myGuSel'), myGuInp = $('#myGuInput');
    if (myGuSel) {
      myGuSel.addEventListener('change', (e) => {
        setMyGuCode(e.target.value);
        setStatus(myGuOn()
          ? `내 집배구: ${escapeHtml(guLabel(myGu.code))} — 이 집배구 우편물은 코스만 안내합니다`
          : '내 집배구: 미지정 — 예전처럼 모두 안내합니다');
      });
    }
    if (myGuInp) {
      const applyInput = () => {
        const v = myGuInp.value.replace(/\D/g, '');
        if (!v) { setMyGuCode(''); setStatus('내 집배구: 미지정 — 예전처럼 모두 안내합니다'); return; }
        if (v.length !== 5) { setStatus('집배구는 5자리 번호입니다. 예: 11001', 'err'); return; }
        setMyGuCode(v);
        setStatus(`내 집배구: ${escapeHtml(guLabel(myGu.code))} — 이 집배구 우편물은 코스만 안내합니다`);
      };
      myGuInp.addEventListener('change', applyInput);
      myGuInp.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); applyInput(); } });
    }

    $('#btnScan').addEventListener('click', () => { unlockAudio(); doScan('manual'); });
    $('#btnCamera').addEventListener('click', async () => {
      unlockAudio();                      // ← 미리 열어 두어야 자동 판독 음성이 나간다
      if (!cam.on) await startCamera(); else { setStatus('카메라가 이미 켜져 있습니다'); }
    });
    $('#btnAuto').addEventListener('click', () => { unlockAudio(); setAutoScan(!autoTimer); });
    $('#btnZoom').addEventListener('click', () => {
      const on = cam.wrap.classList.toggle('full');
      $('#btnZoom').setAttribute('aria-pressed', String(on));
      $('#btnZoom').textContent = on ? '꽉 채우기' : '전체 보기';
      relayoutRecBox();
    });
    $('#btnFile').addEventListener('click', () => $('#fileInput').click());
    // 미리보기를 탭하면 그 자리에 초점을 다시 맞춘다(카메라가 꺼져 있으면 켜기)
    cam.wrap.addEventListener('click', (e) => {
      if (e.target && e.target.closest && e.target.closest('button')) return;
      unlockAudio();
      if (!cam.on) {
        // 사진을 보고 있을 때 잘못 누르면 사진이 사라지므로, 카메라가 꺼져 있고 볼 것이 없을 때만 켜기
        if (source.type === 'none') startCamera();
        else setStatus('지금은 사진을 보고 있습니다 — [📷 카메라 켜기]를 누르면 카메라로 전환합니다');
        return;
      }
      refocusCamera('탭', { force: true });          // 손으로 탭한 것은 항상 바로 다시 잡는다
      if (!ocrBusy && autoTimer) setTimeout(() => kickScan('탭 재판독'), 350);
    });
    $('#fileInput').addEventListener('change', (e) => {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      const url = URL.createObjectURL(f);
      showImage(url, f.name);
      setTimeout(() => doScan('file'), 250);
      e.target.value = '';
    });
    $$('.sample').forEach((b) => b.addEventListener('click', () => {
      unlockAudio();
      const n = b.dataset.sample;
      showImage(`data/sample-${n}.png`, `샘플 봉투 ${n}`);
      setTimeout(() => doScan('sample'), 200);
    }));
    $('#btnAgain').addEventListener('click', () => {
      if (!lastMatch) { setStatus('아직 안내할 판독 결과가 없습니다'); return; }
      const t = renderResult(lastMatch, Object.assign({}, lastExtra, { noBeep: true, forceVoice: true }));
      setStatus('다시 안내: ' + escapeHtml(t));
    });

    // 입력 방식 · 음성 · 텍스트
    $$('#inputTabs .itab').forEach((b) => b.addEventListener('click', () => setInputMode(b.dataset.in)));
    $('#btnMic').addEventListener('click', () => { if (listening) stopVoice(); else startVoice(); });
    $('#voiceRun').addEventListener('click', () => runTextInput($('#voiceFallback').value, '음성대체 입력'));
    $('#voiceFallback').addEventListener('keydown', (e) => { if (e.key === 'Enter') runTextInput(e.target.value, '음성대체 입력'); });
    $('#textRun').addEventListener('click', () => runTextInput($('#textAddr').value, '텍스트'));
    $('#textAddr').addEventListener('keydown', (e) => { if (e.key === 'Enter') runTextInput($('#textAddr').value, '텍스트'); });
    $$('.texbtn').forEach((b) => b.addEventListener('click', () => {
      $('#textAddr').value = b.dataset.addr;
      runTextInput(b.dataset.addr, '텍스트');
    }));
    $('#btnAgain2').addEventListener('click', () => {
      if (!lastMatch) { setStatus('아직 안내할 판독 결과가 없습니다'); return; }
      const t = renderResult(lastMatch, Object.assign({}, lastExtra, { noBeep: true, forceVoice: true }));
      setStatus('다시 안내: ' + escapeHtml(t));
    });

    // 📖 집배원 매뉴얼
    $('#btnMan').addEventListener('click', openManual);
    $('#manBack').addEventListener('click', closeManual);
    $('#manTabs').addEventListener('click', (e) => {
      const b = e.target.closest('.mtab');
      if (b) selectManTab(b.dataset.mtab);
    });
    let manTmr = null;
    $('#manQ').addEventListener('input', (e) => {
      const v = e.target.value;
      clearTimeout(manTmr);
      manTmr = setTimeout(() => applyManSearch(v), 120);
    });
    $('#manClear').addEventListener('click', () => {
      $('#manQ').value = '';
      applyManSearch('');
      selectManTab(manTab);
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
    // 자동 연속 판독 스위치 — 카메라 자동 판독과 같은 상태를 본다
    const swAuto = $('#swAutoScan');
    function paintAutoSw() {
      if (!swAuto) return;
      const on = !!autoTimer;
      swAuto.classList.toggle('on', on);
      swAuto.setAttribute('aria-checked', String(on));
    }
    if (swAuto) {
      paintAutoSw();
      swAuto.addEventListener('click', () => { unlockAudio(); setAutoScan(!autoTimer); paintAutoSw(); });
    }
    window.__ps.paintAutoSw = paintAutoSw;
    sw('#swBeep', 'beep');
    sw('#swDedup', 'dedup');
    sw('#swAutoCam', 'autoCam');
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
      draft = emptyPatch();
      persistDraft();
      rebuildRows();
      buildTeamSelect();
      renderDataMeta();
      renderAdminStatus();
      setStatus('내 수정분을 지우고 공용 배분표(없으면 기본 우편번호 DB)로 돌렸습니다');
    });
    $('#btnManual').addEventListener('click', runManual);
    $('#manualAddr').addEventListener('keydown', (e) => { if (e.key === 'Enter') runManual(); });
  }

  // 주소 검색 결과 여러 건 — 각 행에 체크박스(배달 목록)와 지도 아이콘(길안내)이 붙는다.
  let searchRows = [];
  // 건물명·도로명 글자 검색용 — 33,445행을 매번 훑지 않도록 줄여 둔 글자열을 한 번만 만든다.
  let placeHay = null;
  function haystack() {
    if (placeHay && placeHay.arr.length === rows.length) return placeHay.arr;
    placeHay = { arr: rows.map((r) => compactText(r.road) + '\u0000' + compactText(r.place)) };
    return placeHay.arr;
  }
  function listMatches(q, limit) {
    limit = limit || 20;
    const c = compactText(q);
    if (!c) return [];
    const cands = findCandidates(c);
    const out = [];
    const push = (r) => { if (r && out.indexOf(r) < 0) out.push(r); };
    cands.forEach((cand) => {
      const num = cand.num ? cand.num.main : null;
      const sub = (cand.num && cand.num.sub != null && cand.num.sub >= 0) ? cand.num.sub : -1;
      const same = cand.kind === 'road'
        ? ((idx.byRoad && idx.byRoad.get(cand.name)) || [])
        : ((idx.byDong && idx.byDong.get(cand.name)) || []);
      if (!same.length) return;
      if (num) {
        const fam = cand.kind === 'road' ? (idx.byRoadMain.get(cand.name + '|' + num) || []) : [];
        if (fam.length) {          // 본번-부번 배달점 — 같은 본번의 형제를 먼저 보여 준다
          if (sub >= 0) {
            const hit = fam.find((r) => (Number(r.sub) || 0) === sub);
            if (hit) { push(hit); return; }
          }
          fam.forEach(push);
          return;
        }
        const inRange = same.filter((r) => num >= r.no_from && num <= r.no_to && parityOk(r, num));
        if (inRange.length) { inRange.forEach(push); return; }
        const gap = (r) => Math.min(Math.abs(num - r.no_from), Math.abs(num - r.no_to));
        same.slice().sort((a, b) => gap(a) - gap(b)).slice(0, 5).forEach(push);
      } else {
        same.forEach(push);
      }
    });
    if (!out.length) {
      const hay = haystack();
      for (let i = 0; i < hay.length && out.length < limit; i++) {
        if (hay[i].indexOf(c) >= 0) push(rows[i]);
      }
    }
    return out.sort(byCourseSeq).slice(0, limit);
  }

  function renderSearchList(list, q) {
    const box = $('#searchList');
    if (!box) return;
    if (!list.length) {
      box.innerHTML = `<li class="sempty">“${escapeHtml(q || '')}” 에 맞는 주소가 없습니다</li>`;
      return;
    }
    box.innerHTML = list.map((r) => {
      const k = rowKey(r);
      const on = deliveryHas(r);
      return `<li class="srow" data-k="${escapeHtml(k)}">` +
        `<label class="dchk"><input type="checkbox" data-son="${escapeHtml(k)}"${on ? ' checked' : ''} aria-label="배달 목록에 담기"></label>` +
        `<span class="dtxt"><b>${escapeHtml(r.road)} ${escapeHtml(bunjiRange(r))}</b>` +
        `<small>${escapeHtml(r.team)} · ${escapeHtml(r.gu)} ${escapeHtml(r.course)} · ${escapeHtml(String(r.seq))}번 · ${escapeHtml(r.place || '')}</small></span>` +
        `<button class="mapbtn" data-snav="${escapeHtml(k)}" title="카카오내비 길안내" aria-label="${escapeHtml(r.road)} ${escapeHtml(bunjiRange(r))} 길안내">🗺️</button></li>`;
    }).join('');
  }

  function runManual() {
    const v = $('#manualAddr').value.trim();
    if (!v) { setStatus('주소를 입력해 주세요'); return; }
    searchRows = listMatches(v, 20);
    renderSearchList(searchRows, v);
    const cands = findCandidates(v);
    const zips = findZips(v);
    let best = null;
    cands.forEach((c) => { const s = scoreCandidate(c, zips); if (s && (!best || s.score > best.score)) best = s; });
    if (!best) {
      renderFail('입력한 주소를 주소표에서 찾지 못했습니다', v);
      setStatus(searchRows.length ? `${searchRows.length}건을 찾았습니다 — 목록에서 골라 주세요` : '주소표에 없는 주소입니다');
      return;
    }
    el.raw.textContent = v;
    renderResult(best, { address: best.label, scoreText: `수동 검색 · ${best.type}` , forceVoice: true });
    setStatus(`수동 검색: ${escapeHtml(best.label)}` + (searchRows.length > 1 ? ` · 비슷한 주소 ${searchRows.length}건` : ''));
  }

  // ── 주소·코스 관리 페이지 ────────────────────────────────
  const adm = {
    open: false, view: [], rowH: 46, editIndex: -1, editRow: null,
    filter: { q: '', dong: '', team: '', gu: '', course: '', name: '', zip: '' }
  };

  // ── 관리자 잠금 (비밀번호) ────────────────────
  function isAdminAuthed() {
    try { return sessionStorage.getItem(K_ADMIN) === 'ok'; } catch (e) { return false; }
  }
  function setAdminAuthed(v) {
    try { v ? sessionStorage.setItem(K_ADMIN, 'ok') : sessionStorage.removeItem(K_ADMIN); } catch (e) {}
  }
  function openPwModal() {
    const m = $('#pwModal');
    if (!m) return;
    $('#pwInput').value = '';
    $('#pwNote').innerHTML = '주소·코스 관리 페이지는 관리자만 열 수 있습니다.<br>판독기(4모드)와 📖 집배원 매뉴얼은 비밀번호 없이 그대로 쓰실 수 있습니다.';
    $('#pwNote').className = 'mnote';
    m.hidden = false;
    setTimeout(() => { const i = $('#pwInput'); if (i) i.focus(); }, 60);
  }
  function closePwModal() { const m = $('#pwModal'); if (m) m.hidden = true; }
  function tryAdminPw() {
    const v = ($('#pwInput') || {}).value || '';
    if (v === ADMIN_PW) {
      setAdminAuthed(true);
      closePwModal();
      openAdmin();
      return true;
    }
    const n = $('#pwNote');
    if (n) {
      n.innerHTML = v ? '❌ 비밀번호가 맞지 않습니다. 다시 입력해 주세요.' : '비밀번호를 입력해 주세요.';
      n.className = 'mnote';
      n.style.background = '#fdeceb';
      n.style.borderColor = '#f0b6b2';
    }
    const i = $('#pwInput');
    if (i) { i.value = ''; i.focus(); }
    return false;
  }
  function requestAdmin() {
    if (isAdminAuthed()) openAdmin();
    else openPwModal();
  }
  function lockAdmin() {
    setAdminAuthed(false);
    if (adm.open) closeAdmin();
    setStatus('🔒 관리 페이지를 잠정습니다 — 다시 열려면 비밀번호가 필요합니다');
  }

  function admOpts(sel, values, allLabel) {
    if (!sel) return;
    const cur = sel.value;
    sel.innerHTML = `<option value="">${allLabel}</option>` +
      values.map((v) => `<option value="${escapeHtml(v)}">${escapeHtml(v)}</option>`).join('');
    sel.value = values.includes(cur) ? cur : '';
  }

  function buildAdminSelects() {
    const uniq = (fn) => Array.from(new Set(rows.map(fn).filter(Boolean)));
    const teams = uniq((r) => r.team);
    admOpts($('#admDong'), uniq((r) => r.dong).sort((a, b) => a.localeCompare(b, 'ko')), '① 동 전체');
    admOpts($('#admTeam'), teams, '② 팀 전체');
    admOpts($('#admName'), uniq((r) => r.name).sort((a, b) => a.localeCompare(b, 'ko')), '③ 담당 전체');
    admOpts($('#admGu'), uniq((r) => r.gu).sort(), '집배구 전체');
    admOpts($('#admCourse'), uniq((r) => r.course).sort((a, b) => (parseInt(a, 10) || 0) - (parseInt(b, 10) || 0)), '코스 전체');
    const dl = $('#teamList');
    if (dl) dl.innerHTML = teams.map((t) => `<option value="${escapeHtml(t)}"></option>`).join('');
  }

  function applyFilter() {
    const f = adm.filter;
    const q = f.q.replace(/\s+/g, '');
    const out = [];
    rows.forEach((r, i) => {
      if (f.dong && r.dong !== f.dong) return;
      if (f.team && r.team !== f.team) return;
      if (f.gu && r.gu !== f.gu) return;
      if (f.course && r.course !== f.course) return;
      if (f.name && r.name !== f.name) return;
      if (f.zip && !(r.zip || '').startsWith(f.zip)) return;
      if (q) {
        const hay = (r.road + ' ' + bunji(r) + ' ' + r.no_to + ' ' + r.dong + ' ' + (r.place || '') + ' ' +
          r.name + ' ' + r.zip + ' ' + r.course + ' ' + r.gu + ' ' + r.team).replace(/\s+/g, '');
        if (hay.indexOf(q) < 0) return;
      }
      out.push({ r, i });
    });
    adm.view = out;
    const wrap = $('#admWrap');
    if (wrap) wrap.scrollTop = 0;
    renderAdmin();
  }

  let admTick = null;
  function renderAdmin() {
    const wrap = $('#admWrap'), spacer = $('#admSpacer'), box = $('#admRows'), cnt = $('#admCount');
    if (!wrap || !spacer || !box) return;
    const n = adm.view.length;
    spacer.style.height = (n * adm.rowH) + 'px';
    const top = wrap.scrollTop, h = wrap.clientHeight || 420;
    const start = Math.max(0, Math.floor(top / adm.rowH) - 4);
    const end = Math.min(n, Math.ceil((top + h) / adm.rowH) + 4);
    let html = '';
    for (let k = start; k < end; k++) {
      const r = adm.view[k].r;
      const num = bunjiRange(r);
      html += `<div class="adm-row" data-k="${k}">` +
        `<div class="rd">${escapeHtml(r.road)} ${num}<small>${escapeHtml(r.dong)} · <span class="z">${escapeHtml(r.zip || '—')}</span>${r.odd === 1 ? ' · 홀' : r.odd === 2 ? ' · 짝' : ''}</small></div>` +
        `<div class="tm">${escapeHtml(r.team)}</div>` +
        `<div class="cs">${escapeHtml(r.gu)} ${escapeHtml(r.course)} · <b>${escapeHtml(r.name || '미지정')}</b></div>` +
        `<div class="sq">${r.seq || ''}</div></div>`;
    }
    box.style.transform = `translateY(${start * adm.rowH}px)`;
    box.innerHTML = html || '<div class="adm-empty">조건에 맞는 행이 없습니다</div>';
    if (cnt) cnt.textContent = `${n.toLocaleString()} / ${rows.length.toLocaleString()}행`;
  }

  function openAdmin() {
    adm.open = true;
    $('#adminView').hidden = false;
    document.body.classList.add('admin-open');
    buildAdminSelects();
    applyFilter();
    renderAdminStatus();
    window.scrollTo(0, 0);
    syncShared(false);
  }
  function closeAdmin() {
    adm.open = false;
    $('#adminView').hidden = true;
    document.body.classList.remove('admin-open');
    window.scrollTo(0, 0);
    setStatus('판독기로 돌아왔습니다' + (hasDraft() ? ' — 내 수정분으로 안내합니다' : ' — 공용 배분표로 안내합니다'));
  }

  // ── 공용 배분표 동기화 (overrides.json) ────────────────────
  //   읽기: 중계 서버(GitHub Contents API) → 없으면 같은 사이트의 data/overrides.json
  //   쓰기: 관리자 비밀번호를 보내면 중계 서버가 저장소에 커밋 → Pages가 곧 같은 파일을 내려준다
  function ovEqual(a, b) { return JSON.stringify(normPatch(a)) === JSON.stringify(normPatch(b)); }

  function normOverrides(j) {
    if (!j || typeof j !== 'object') return null;
    const src = (j.overrides && typeof j.overrides === 'object') ? j.overrides : j;
    if (!src.keys && !src.added && !src.deleted) return null;
    return {
      patch: normPatch(src),
      updated: String(src.updated || j.updated || '')
    };
  }

  async function fetchShared() {
    if (window.__PS_NO_SYNC__) return { ok: false, skipped: true };
    const urls = [
      RELAY_URL + '?dir=' + encodeURIComponent(OV_DIR) + '&t=' + Date.now(),
      OV_LOCAL + '?t=' + Date.now()
    ];
    let err = null;
    for (const u of urls) {
      try {
        const r = await fetch(u, { cache: 'no-store', credentials: 'omit' });
        if (!r.ok) { err = 'HTTP ' + r.status; continue; }
        const j = await r.json();
        if (j && j.ok === false) { err = String(j.error || '서버 응답 오류'); continue; }
        if (j && j.ok === true && j.overrides === null) return { ok: true, patch: emptyPatch(), updated: '', empty: true, from: u };
        const n = normOverrides(j);
        if (n) return { ok: true, patch: n.patch, updated: n.updated, from: u };
        err = '배분표 형식이 아닙니다';
      } catch (e) { err = String((e && e.message) || e); }
    }
    return { ok: false, error: err || '연결하지 못했습니다' };
  }

  async function syncShared(manual) {
    if (manual) admNote('최신 배분표를 불러오는 중…');
    const r = await fetchShared();
    if (!r.ok) {
      if (r.skipped) return false;
      sharedMeta = Object.assign({}, sharedMeta, { state: sharedMeta.state === 'cached' ? 'cached' : 'error', error: r.error });
      renderAdminStatus();
      if (manual) admNote('공용 배분표를 불러오지 못했습니다: ' + escapeHtml(r.error || ''));
      return false;
    }
    const changed = !ovEqual(shared, r.patch);
    shared = r.patch;
    sharedMeta = { state: 'live', updated: r.updated || '', error: '', at: new Date().toISOString() };
    persistShared();
    rebuildRows();
    buildTeamSelect();
    buildAdminSelects();
    applyFilter();
    renderDataMeta();
    renderAdminStatus();
    refreshReaderAfterEdit();
    if (manual) admNote(changed
      ? `🔄 최신 공용 배분표 ${patchSize(shared).toLocaleString()}건을 받았습니다`
      : '🔄 이미 최신입니다 — 바뀐 내용이 없습니다');
    return changed;
  }

  async function pushShared() {
    const merged = mergePatches(shared, draft);
    if (!patchSize(merged) && !patchSize(shared)) {
      admNote('반영할 수정 내용이 없습니다 — 먼저 행을 고쳐 주세요');
      return false;
    }
    if (window.__PS_NO_SYNC__) { admNote('검증 모드라 서버에 보내지 않았습니다'); return false; }
    admNote('☁️ 전체 사용자에게 반영하는 중…');
    try {
      const body = JSON.stringify({
        dir: OV_DIR, action: 'overrides', token: ADMIN_PW,
        overrides: Object.assign({}, merged, {
          format: 'guro-post-scanner-overrides', version: 1,
          updated: new Date().toISOString().replace(/\.\d+Z$/, 'Z')
        })
      });
      const r = await fetch(RELAY_URL, {
        method: 'POST', cache: 'no-store', credentials: 'omit',
        headers: { 'Content-Type': 'text/plain;charset=utf-8' }, body
      });
      const j = await r.json();
      if (!j || j.ok !== true) {
        admNote('반영하지 못했습니다: ' + escapeHtml(String((j && j.error) || '서버 응답 오류')));
        return false;
      }
      shared = normPatch(merged);
      draft = emptyPatch();
      persistDraft();
      sharedMeta = { state: 'saved', updated: String(j.updated || merged.updated || ''), error: '', at: new Date().toISOString() };
      persistShared();
      rebuildRows();
      buildTeamSelect();
      buildAdminSelects();
      applyFilter();
      renderDataMeta();
      renderAdminStatus();
      refreshReaderAfterEdit();
      admNote(`✅ 전체 사용자에게 반영했습니다 — ${patchSize(shared).toLocaleString()}건 저장`);
      return true;
    } catch (e) {
      admNote('반영하지 못했습니다: ' + escapeHtml(String((e && e.message) || e)));
      return false;
    }
  }

  function discardDraft() {
    if (!hasDraft()) { admNote('되돌릴 내 수정이 없습니다'); return; }
    const n = patchSize(draft);
    draft = emptyPatch();
    persistDraft();
    rebuildRows();
    buildTeamSelect();
    buildAdminSelects();
    applyFilter();
    renderDataMeta();
    renderAdminStatus();
    refreshReaderAfterEdit();
    admNote(`↺ 내 수정 ${n.toLocaleString()}건을 되돌렸습니다 (공용 배분표대로)`);
  }

  function fillEditor(r) {
    $('#fRoad').value = r.road || '';
    $('#fFrom').value = r.no_from || '';
    if ($('#fSub')) $('#fSub').value = r.sub ? String(r.sub) : '';
    $('#fTo').value = r.no_to || '';
    $('#fOdd').value = String(r.odd || 0);
    $('#fZip').value = r.zip || '';
    $('#fDong').value = r.dong || '';
    $('#fPlace').value = r.place || '';
    $('#fTeam').value = r.team || '';
    $('#fGu').value = r.gu || '';
    $('#fCourse').value = r.course || '';
    $('#fName').value = r.name || '';
    $('#fSeq').value = r.seq || '';
  }

  function openEditor(row, idx) {
    adm.editIndex = (typeof idx === 'number') ? idx : -1;
    adm.editRow = row ? Object.assign({}, row) : {
      road: '', dong: '', zip: '', odd: 0, no_from: 0, no_to: 0, sub: 0,
      team: '', gu: '', course: '', name: '', seq: 0, place: ''
    };
    $('#admModalTitle').textContent = row ? '행 수정' : '새 행 추가';
    $('#admDelete').style.display = row ? '' : 'none';
    $('#admModalNote').textContent = row
      ? `${row.road} ${bunjiRange(row)} — 고치면 판독기에 바로 반영됩니다.`
      : '도로명과 팀은 꼭 넣어 주세요. 나머지는 비워도 됩니다.';
    fillEditor(adm.editRow);
    $('#admModal').hidden = false;
  }
  function closeEditor() { $('#admModal').hidden = true; }

  function editorValues() {
    const num = (v) => { const n = parseInt(String(v).replace(/[^0-9]/g, ''), 10); return isNaN(n) ? 0 : n; };
    return {
      road: $('#fRoad').value.replace(/\s+/g, ''), dong: $('#fDong').value.replace(/\s+/g, ''),
      zip: zip5($('#fZip').value), odd: Number($('#fOdd').value) || 0,
      no_from: num($('#fFrom').value), no_to: num($('#fTo').value) || num($('#fFrom').value),
      sub: num($('#fSub') ? $('#fSub').value : (adm.editRow && adm.editRow.sub)),   // v1.0.11 부번
      place: $('#fPlace').value.trim(), team: $('#fTeam').value.trim(),
      gu: $('#fGu').value.trim(), course: $('#fCourse').value.trim(),
      name: $('#fName').value.trim(), seq: num($('#fSeq').value)
    };
  }

  function saveEditor() {
    const v = editorValues();
    if (!v.road) { $('#admModalNote').textContent = '도로명을 넣어 주세요.'; return; }
    if (!v.team) { $('#admModalNote').textContent = '팀을 넣어 주세요. (예: 개봉동팀)'; return; }
    const guNow = guCode(v.team, v.gu);
    if (v.gu && !isGuCode(guNow)) {
      $('#admModalNote').textContent = '집배구는 5자리 숫자로 넣어 주세요. (예: 11001 · ' + v.team + ' 1구)';
      return;
    }
    v.gu = guNow;
    v.name = nameForGu(guNow, v.name);      // 담당은 이름 그대로 — 비었을 때만 집배구 뒤 3자리
    if (v.no_to < v.no_from) { const t = v.no_from; v.no_from = v.no_to; v.no_to = t; }
    const list = rows.map((r) => Object.assign({}, r));
    if (adm.editIndex >= 0 && adm.editIndex < list.length) list[adm.editIndex] = v;
    else list.push(v);
    closeEditor();
    commitRows(list, adm.editIndex >= 0 ? '수정했습니다' : '행을 추가했습니다');
  }

  function deleteRow() {
    if (adm.editIndex < 0) { closeEditor(); return; }
    const list = rows.map((r) => Object.assign({}, r));
    const gone = list.splice(adm.editIndex, 1)[0];
    closeEditor();
    commitRows(list, `삭제했습니다 (${gone ? gone.road + ' ' + bunjiRange(gone) : ''})`);
  }

  function openBulk() {
    $('#bulkNote').textContent = `지금 조건에 맞는 ${adm.view.length.toLocaleString()}행에 적용합니다. 비운 칸은 그대로 둡니다.`;
    ['#bTeam', '#bGu', '#bCourse', '#bName'].forEach((s) => { $(s).value = ''; });
    $('#bulkModal').hidden = false;
  }
  function applyBulk() {
    const team = $('#bTeam').value.trim(), gu = $('#bGu').value.trim();
    const course = $('#bCourse').value.trim(), name = $('#bName').value.trim();
    if (!team && !gu && !course && !name) { closeBulk(); return; }
    const pick = new Set(adm.view.map((v) => v.i));
    const list = rows.map((r, i) => {
      const c = Object.assign({}, r);
      if (pick.has(i)) {
        if (team) c.team = team;
        if (gu) c.gu = guCode(team || c.team, gu);
        if (course) c.course = course;
        if (name) c.name = nameForGu(gu ? guCode(team || c.team, gu) : c.gu, name);
      }
      return c;
    });
    closeBulk();
    commitRows(list, `${pick.size.toLocaleString()}행을 일괄 변경했습니다`);
  }
  function closeBulk() { $('#bulkModal').hidden = true; }

  function commitRows(list, note) {
    saveUserData(list, dataInfo.fileName || '');
    buildAdminSelects();
    applyFilter();
    renderAdminStatus();
    admNote((note || '저장했습니다') + ' · [☁️ 전체 사용자에게 반영(저장)]을 누르면 모든 사용자에게 적용됩니다');
    refreshReaderAfterEdit();
  }

  function admNote(msg) {
    setStatus(msg);
    const st = $('#admStatusText');
    if (st) {
      st.textContent = msg;
      const box = $('#admStatus');
      if (box) box.className = 'adm-status warn';
      clearTimeout(admNote._t);
      admNote._t = setTimeout(() => { if (adm.open) renderAdminStatus(); }, 6000);
    }
  }

  // 고친 주소표를 판독기에 바로 반영 — 마지막 판독 주소를 다시 대조해 안내를 갱신한다
  function refreshReaderAfterEdit() {
    if (!lastMatch || !lastExtra) return;
    const raw = lastExtra.raw;
    if (!raw) return;
    const cands = findCandidates(raw);
    const zips = findZips(raw);
    let best = null;
    cands.forEach((c) => { const s = scoreCandidate(c, zips); if (s && (!best || s.score > best.score)) best = s; });
    if (best) renderResult(best, Object.assign({}, lastExtra, { noBeep: true, forceVoice: false }));
  }

  function bindAdmin() {
    $('#btnAdmin').addEventListener('click', requestAdmin);
    $('#admBack').addEventListener('click', closeAdmin);
    $('#admLock').addEventListener('click', lockAdmin);
    $('#pwOk').addEventListener('click', tryAdminPw);
    $('#pwCancel').addEventListener('click', closePwModal);
    $('#pwClose').addEventListener('click', closePwModal);
    $('#pwInput').addEventListener('keydown', (e) => { if (e.key === 'Enter') tryAdminPw(); });
    $('#pwModal').addEventListener('click', (e) => { if (e.target.id === 'pwModal') closePwModal(); });
    $('#admSync').addEventListener('click', () => syncShared(true));
    $('#admPush').addEventListener('click', () => pushShared());
    $('#admDiscard').addEventListener('click', discardDraft);
    $('#admWrap').addEventListener('scroll', () => {
      if (admTick) return;
      admTick = requestAnimationFrame(() => { admTick = null; renderAdmin(); });
    }, { passive: true });
    $('#admRows').addEventListener('click', (e) => {
      const row = e.target.closest('.adm-row');
      if (!row) return;
      const k = Number(row.dataset.k);
      const v = adm.view[k];
      if (v) openEditor(v.r, v.i);
    });

    let tmr = null;
    const onQ = () => { clearTimeout(tmr); tmr = setTimeout(() => { adm.filter.q = $('#admQ').value; applyFilter(); }, 140); };
    $('#admQ').addEventListener('input', onQ);
    $('#admZip').addEventListener('input', (e) => {
      const v = String(e.target.value).replace(/\D/g, '').slice(0, 5);
      e.target.value = v;
      adm.filter.zip = v; applyFilter();
    });
    [['#admDong', 'dong'], ['#admTeam', 'team'], ['#admGu', 'gu'], ['#admCourse', 'course'], ['#admName', 'name']].forEach((p) => {
      $(p[0]).addEventListener('change', (e) => { adm.filter[p[1]] = e.target.value; applyFilter(); });
    });
    $('#admResetFilter').addEventListener('click', () => {
      adm.filter = { q: '', dong: '', team: '', gu: '', course: '', name: '', zip: '' };
      $('#admQ').value = ''; $('#admZip').value = '';
      ['#admDong', '#admTeam', '#admGu', '#admCourse', '#admName'].forEach((s) => { $(s).value = ''; });
      applyFilter();
    });

    $('#admAdd').addEventListener('click', () => openEditor(null, -1));
    $('#admModalClose').addEventListener('click', closeEditor);
    $('#admCancel').addEventListener('click', closeEditor);
    $('#admSave').addEventListener('click', saveEditor);
    // 집배구를 고쳐도 담당 이름은 건드리지 않는다 (v1.0.6 — 담당은 이름 그대로)
    const syncNameFromGu = () => {
      const guNow = guCode($('#fTeam').value.trim(), $('#fGu').value.trim());
      if (isGuCode(guNow) && !$('#fName').value.trim()) $('#fName').value = guNow.slice(2);
    };
    $('#fGu').addEventListener('input', syncNameFromGu);
    $('#fGu').addEventListener('change', syncNameFromGu);
    $('#admDelete').addEventListener('click', deleteRow);
    $('#admModal').addEventListener('click', (e) => { if (e.target.id === 'admModal') closeEditor(); });

    $('#admBulk').addEventListener('click', openBulk);
    $('#bulkClose').addEventListener('click', closeBulk);
    $('#bulkCancel').addEventListener('click', closeBulk);
    $('#bulkApply').addEventListener('click', applyBulk);
    $('#bulkModal').addEventListener('click', (e) => { if (e.target.id === 'bulkModal') closeBulk(); });

    $('#admExportCsv').addEventListener('click', () => {
      download(`구로우체국_주소표_${rows.length}건.csv`, rowsToCsv(rows));
      admNote('CSV로 내려받았습니다');
    });
    $('#admExportJson').addEventListener('click', () => {
      const json = JSON.stringify({ meta: BUILTIN.meta || {}, rows: rows.map((r) => Object.assign({}, r)) }, null, 0);
      download(`구로우체국_주소표_${rows.length}건.json`, json, 'application/json');
      admNote('JSON으로 내려받았습니다');
    });
    $('#admImport').addEventListener('click', () => $('#admFile').click());
    $('#admFile').addEventListener('change', (e) => {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      const rd = new FileReader();
      rd.onload = () => {
        try {
          const text = String(rd.result || '');
          let list = null;
          if (/\.json$/i.test(f.name)) {
            const obj = JSON.parse(text);
            list = Array.isArray(obj) ? obj : (obj.rows || (obj.data ? expandCompact(obj.data) : null));
            if (!Array.isArray(list)) throw new Error('JSON에 rows 배열이 없습니다');
          } else {
            list = csvToRows(parseDelimited(text)).list;
          }
          commitRows(list, `${f.name} — ${list.length.toLocaleString()}건을 불러왔습니다`);
        } catch (err) {
          admNote('불러오지 못했습니다: ' + (err.message || err));
        }
      };
      rd.readAsText(f, 'utf-8');
      e.target.value = '';
    });
    $('#admRestore').addEventListener('click', () => {
      // 내가 기기에서 고친 수정분(draft)만 지운다. 이미 모두에게 반영된 공용 배분표는 그대로 둔다.
      draft = emptyPatch();
      persistDraft();
      rebuildRows();
      buildAdminSelects();
      adm.filter = { q: '', dong: '', team: '', gu: '', course: '', name: '', zip: '' };
      ['#admQ', '#admZip'].forEach((s) => { $(s).value = ''; });
      ['#admDong', '#admTeam', '#admGu', '#admCourse', '#admName'].forEach((s) => { $(s).value = ''; });
      applyFilter();
      renderDataMeta();
      renderAdminStatus();
      refreshReaderAfterEdit();
      admNote('내 수정분을 지우고 공용 배분표(없으면 기본 우편번호 DB)로 되돌렸습니다');
    });
  }

  // ── 입력 방식 (이미지 · 음성 · 텍스트) ───────────────────
  let inputMode = 'image';

  function setInputMode(m, opts) {
    inputMode = m || 'image';
    $$('#inputTabs .itab').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.in === inputMode)));
    const map = { image: '#inImage', voice: '#inVoice', text: '#inText' };
    Object.keys(map).forEach((k) => { const el2 = $(map[k]); if (el2) el2.hidden = (k !== inputMode); });
    if (inputMode !== 'image') {
      stopVoice();
      setAutoScan(false, { keepPref: true });
      stopCamera();
    }
    if (inputMode === 'image') {
      setStatus('이미지로 판독합니다 — 카메라나 사진·샘플 봉투를 써 주세요');
      if (settings.autoCam !== false && !cam.on && source.type === 'none' && !(opts && opts.noCam)) startCamera();
    } else if (inputMode === 'voice') {
      setVoiceStat('주소를 말하면 바로 판독합니다. 예) “개봉로 사십오”');
      setStatus('음성 입력 — 🎤 말하기를 누르고 주소를 말해 주세요');
    } else {
      setStatus('텍스트 입력 — 주소나 우편번호를 넣고 판독을 누르세요');
      setTimeout(() => { const t = $('#textAddr'); if (t && inputMode === 'text') t.focus(); }, 60);
    }
  }

  // ── 한글 수사 → 숫자 ("사십오" → 45, "공팔삼사팔" → 08348) ──
  const KNU = { '영': 0, '공': 0, '일': 1, '이': 2, '삼': 3, '사': 4, '오': 5, '육': 6, '칠': 7, '팔': 8, '구': 9 };
  const KUNIT = { '십': 10, '백': 100, '천': 1000 };
  const KRE = /[영공일이삼사오육칠팔구십백천]+/g;

  function parseKoNum(run) {
    if (/[십백천]/.test(run)) {
      let total = 0, cur = 0;
      for (const ch of run) {
        if (KUNIT[ch]) { total += (cur || 1) * KUNIT[ch]; cur = 0; }
        else cur = cur * 10 + (KNU[ch] || 0);
      }
      return String(total + cur);
    }
    return run.split('').map((c) => String(KNU[c] == null ? '' : KNU[c])).join('');
  }

  function normalizeSpoken(s, mode) {
    const txt = String(s || '');
    if (mode === 2) {
      return txt.replace(/(^|[\s,.()])([영공일이삼사오육칠팔구십백천]+)(?=$|[\s,.()])/g,
        (m, p, run) => p + parseKoNum(run));
    }
    return txt.replace(KRE, (run) => (run.length >= 2 ? parseKoNum(run) : run));
  }

  // 음성·텍스트 입력으로 바로 판독
  let lastInput = { text: '', src: '' };
  function runTextInput(text, src) {
    const raw = String(text || '').trim();
    if (!raw) {
      setStatus('주소를 입력하거나 말해 주세요');
      if (inputMode === 'voice') setVoiceStat('주소를 알아듣지 못했습니다. 다시 말해 주세요.', 'err');
      return null;
    }
    lastInput = { text: raw, src: src || '텍스트' };
    const tries = [normalizeSpoken(raw, 1), normalizeSpoken(raw, 2), raw].filter((v, i, a) => v && a.indexOf(v) === i);
    let best = null, used = raw;
    for (const v of tries) {
      const zips = findZips(v);
      let b = null;
      findCandidates(v).forEach((c) => {
        const s = scoreCandidate(c, zips);
        if (s && (!b || s.score > b.score)) b = s;
      });
      if (b) { best = b; used = v; break; }
    }
    const heard = $('#voiceHeard');
    if (!best) {
      renderFail('입력한 주소를 주소표에서 찾지 못했습니다', raw);
      setStatus(`${src} 입력 — 주소표에 없는 주소입니다`);
      if (inputMode === 'voice') setVoiceStat('주소표에서 찾지 못했습니다. 도로명과 번지를 다시 말해 주세요.', 'err');
      if (heard) { heard.textContent = '“' + raw + '”'; heard.className = 'vheard err'; }
      return null;
    }
    const label = best.label || (best.row.road + ' ' + bunji(best.row));
    renderResult(best, {
      address: label,
      scoreText: `${src} 입력 · ${best.type === 'road' ? '도로명+번호' : best.type === 'jibun' ? '동+번지' : best.type === 'road-near' ? '도로명(범위 밖 근사)' : '도로명만'} · 확신 ${Math.round(Math.min(100, best.score))}점`,
      raw: used === raw ? raw : `${raw}\n→ ${used}`,
      forceVoice: true
    });
    setStatus(`${src} 판독 — ${escapeHtml(label)}`);
    if (inputMode === 'voice') {
      setVoiceStat('판독했습니다 — 다른 주소를 말하면 계속 안내합니다');
      if (heard) { heard.textContent = '“' + raw + '”'; heard.className = 'vheard'; }
    }
    return best;
  }

  // ── 음성 인식 (ko-KR) ─────────────────────────────────
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition || null;
  let recog = null, listening = false;

  function setVoiceStat(msg, cls) {
    const el2 = $('#voiceStat');
    if (!el2) return;
    el2.textContent = msg;
    el2.className = 'vstat' + (cls ? ' ' + cls : '');
  }

  function micUI(on) {
    const b = $('#btnMic');
    if (!b) return;
    b.textContent = on ? '⏹ 듣는 중… (탭해서 멈춤)' : '🎤 말하기 (탭해서 시작)';
    b.classList.toggle('on', !!on);
  }

  function stopVoice() {
    listening = false;
    micUI(false);
    if (recog) { try { recog.stop(); } catch (e) {} }
  }

  function startVoice() {
    if (!SR) {
      setVoiceStat('이 브라우저는 음성 인식을 지원하지 않습니다 — 아래 칸에 주소를 직접 넣어 시험해 보세요.', 'err');
      const f = $('#voiceFallback'); if (f) f.focus();
      return false;
    }
    if (listening) { stopVoice(); return false; }
    try {
      recog = new SR();
      recog.lang = 'ko-KR';
      recog.interimResults = true;
      recog.continuous = false;
      recog.maxAlternatives = 3;
      recog.onstart = () => { listening = true; micUI(true); setVoiceStat('듣고 있습니다 — 주소를 말해 주세요'); };
      recog.onresult = (e) => {
        let text = '', isFinal = false;
        for (let i = e.resultIndex; i < e.results.length; i++) {
          text += e.results[i][0].transcript;
          if (e.results[i].isFinal) isFinal = true;
        }
        const heard = $('#voiceHeard');
        if (heard) { heard.textContent = '“' + text + '”'; heard.className = 'vheard'; }
        if (isFinal && text.trim()) {
          const ok2 = runTextInput(text, '음성');
          if (ok2) { try { recog.stop(); } catch (err) {} }
        } else {
          setVoiceStat('듣는 중… “' + text + '”');
        }
      };
      recog.onerror = (e) => {
        const code = (e && e.error) || 'error';
        const msg = code === 'not-allowed' || code === 'service-not-allowed'
          ? '마이크 권한이 막혀 있습니다 — 주소를 직접 입력해 시험해 보세요.'
          : code === 'no-speech' ? '소리를 못 들었습니다. 다시 말해 주세요.'
          : '음성 인식 오류(' + code + ') — 아래 칸에 직접 입력해도 됩니다.';
        setVoiceStat(msg, 'err');
        if (code === 'not-allowed' || code === 'service-not-allowed') { const f = $('#voiceFallback'); if (f) f.focus(); }
      };
      recog.onend = () => { listening = false; micUI(false); };
      recog.start();
      return true;
    } catch (e) {
      setVoiceStat('음성 인식을 시작하지 못했습니다 — 아래 칸에 직접 입력해 주세요.', 'err');
      return false;
    }
  }

  // ── 📖 집배원 매뉴얼 ──────────────────────────────────
  const MAN = window.__MANUAL__ || { tabs: [] };
  let manTab = (MAN.tabs[0] && MAN.tabs[0].key) || 'contract';
  let manBuilt = false;

  function buildManual() {
    if (manBuilt) return;
    const tabs = $('#manTabs'), body = $('#manBody');
    if (!tabs || !body || !MAN.tabs.length) return;
    tabs.innerHTML = MAN.tabs.map((t) =>
      `<button class="mtab" data-mtab="${t.key}" aria-pressed="${t.key === manTab}">${escapeHtml(t.label)}<span class="mb" hidden></span></button>`).join('');
    body.innerHTML = MAN.tabs.map((t) =>
      `<section class="panel${t.key === manTab ? ' active' : ''}" id="man-p-${t.key}">${t.html}</section>`).join('');
    manBuilt = true;
  }

  function selectManTab(key) {
    manTab = key;
    $$('#manTabs .mtab').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.mtab === key)));
    $$('#manBody .panel').forEach((p) => p.classList.toggle('active', p.id === 'man-p-' + key));
    const p = $('#man-p-' + key);
    if (p) { const q = ($('#manQ') || {}).value || ''; if (q.trim()) filterManPanel(p, q); }
    const b = document.querySelector(`.mtab[data-mtab="${key}"]`);
    if (b && b.scrollIntoView) b.scrollIntoView({ block: 'nearest', inline: 'center' });
  }

  function normTxt(s) { return String(s || '').replace(/\s+/g, '').toLowerCase(); }

  function filterManPanel(panel, q) {
    const nq = normTxt(q);
    let count = 0;
    panel.querySelectorAll('.card').forEach((card) => {
      const items = card.querySelectorAll('.s-item');
      let shown = 0;
      if (!items.length) {
        const hit = !nq || normTxt(card.textContent).indexOf(nq) >= 0;
        card.hidden = !hit;
        if (hit) count++;
        return;
      }
      items.forEach((it) => {
        const hit = !nq || normTxt(it.textContent).indexOf(nq) >= 0;
        it.hidden = !hit;
        if (hit) shown++;
      });
      if (nq && !shown) {
        const head = card.querySelector('.card-h');
        if (head && normTxt(head.textContent).indexOf(nq) >= 0) {
          items.forEach((it) => { it.hidden = false; });
          shown = items.length;
        }
      }
      card.hidden = nq ? !shown : false;
      count += shown;
    });
    panel.querySelectorAll(':scope > .kpi, :scope > .note, :scope > .lead, :scope > .tblwrap, :scope > .flow, :scope > .steps, :scope > .chk').forEach((el2) => {
      const hit = !nq || normTxt(el2.textContent).indexOf(nq) >= 0;
      el2.hidden = nq ? !hit : false;
      if (hit) count++;
    });
    return count;
  }

  function applyManSearch(q) {
    buildManual();
    const counts = {};
    MAN.tabs.forEach((t) => {
      const p = $('#man-p-' + t.key);
      if (!p) { counts[t.key] = 0; return; }
      counts[t.key] = filterManPanel(p, q);
    });
    const searching = !!String(q || '').trim();
    $$('#manTabs .mtab').forEach((b) => {
      const badge = b.querySelector('.mb');
      if (!badge) return;
      badge.hidden = !searching;
      badge.textContent = counts[b.dataset.mtab] || 0;
    });
    const total = Object.keys(counts).reduce((a, k) => a + counts[k], 0);
    const cnt = $('#manCount');
    if (cnt) cnt.textContent = searching ? `${total.toLocaleString()}건` : `6탭 · ${MAN.v || ''}`;
    if (searching && !counts[manTab]) {
      const first = MAN.tabs.find((t) => counts[t.key] > 0);
      if (first) selectManTab(first.key);
    }
    if (searching && !total) {
      const p = $('#man-p-' + manTab);
      if (p) {
        let hint = document.getElementById('manEmpty');
        if (!hint) {
          hint = document.createElement('div');
          hint.id = 'manEmpty'; hint.className = 'man-empty';
          p.prepend(hint);
        }
        hint.textContent = '“' + q + '” 에 맞는 내용이 없습니다. 다른 낱말로 찾아보세요.';
      }
    } else {
      const hint = document.getElementById('manEmpty');
      if (hint) hint.remove();
    }
    return counts;
  }

  function openManual() {
    $('#manualView').hidden = false;
    document.body.classList.add('manual-open');
    const b = $('#adminView'); if (b) b.hidden = true;
    document.body.classList.remove('admin-open');
    window.scrollTo(0, 0);
    buildManual();
    selectManTab(manTab);
    setStatus('집배원 매뉴얼 — 6개 탭, 검색어로 바로 찾을 수 있습니다');
  }
  function closeManual() {
    $('#manualView').hidden = true;
    document.body.classList.remove('manual-open');
    window.scrollTo(0, 0);
    setStatus('판독기로 돌아왔습니다');
  }

  // ── 시작 ────────────────────────────────────────────────
  function init() {
    loadData();
    bindUI();
    $$('#segRate button').forEach((x) => x.setAttribute('aria-pressed', String(Number(x.dataset.rate) === Number(settings.rate))));
    setMode(settings.mode || 'team');
    if (settings.mode === 'person') $('#teamBox').classList.add('on');
    $$('#inputTabs .itab').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.in === 'image')));
    buildManual();
    clearResult();
    el.log.innerHTML = '<li data-placeholder="1"><span class="t">—</span><span>아직 기록이 없습니다</span></li>';
    setStatus('준비됨 — 카메라를 켜거나 아래 샘플 봉투를 눌러 보세요');
    // 인식 엔진을 뒤에서 미리 데워 둔다 — 첫 판독의 엔진 로딩 대기(0.6초+)를 없댄다
    setTimeout(() => { warmUp(); }, 300);
    // 앱을 열 때 공용 배분표(관리자가 고친 배분)를 받아 온다
    setTimeout(() => { syncShared(false); }, 80);
    // 사용자가 누른 순간인지 표시 — 오디오/TTS 해금이 '직접 누른 순간' 안에서 일어났는지 확인용
    document.addEventListener('pointerdown', () => {
      window.__gestureActive = true;
      setTimeout(() => { window.__gestureActive = false; }, 0);
    }, true);
    // 탭을 벗어났다 돌아오면 화면 비교 기준을 새로 잡고 바로 한 번 읽는다(배경에서는 타이머가 늦어진다)
    document.addEventListener('visibilitychange', () => {
      if (document.hidden || !autoTimer) return;
      watch.prev = null; watch.base = null; watch.moving = false;
      if (!ocrBusy) setTimeout(() => kickScan('화면 복귀'), 250);
    });
    window.addEventListener('resize', () => { fitPreview(); relayoutRecBox(); });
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
      const zips = findZips(text);
      let best = null;
      cands.forEach((c) => { const s = scoreCandidate(c, zips); if (s && (!best || s.score > best.score)) best = s; });
      return best;
    },
    openAdmin, closeAdmin, applyFilter,
    requestAdmin, openPwModal, tryAdminPw, lockAdmin, isAdminAuthed: () => isAdminAuthed(),
    setAdminPw: (v) => { const i = $('#pwInput'); if (i) i.value = v; return tryAdminPw(); },
    syncShared, pushShared, discardDraft,
    shared: () => normPatch(shared),
    draft: () => normPatch(draft),
    sharedMeta: () => Object.assign({}, sharedMeta),
    patchSize,
    async waitSync() { await syncShared(false); return patchSize(shared); },
    // 카메라 연속 판독 검증용
    camInfo: () => ({
      on: cam.on, hidden: cam.video.hidden,
      live: !!(cam.stream && cam.stream.getVideoTracks().some((t) => t.readyState === 'live')),
      auto: !!autoTimer, state: ($('#camState') || {}).dataset ? $('#camState').dataset.k : '',
      stateText: $('#camStateText') ? $('#camStateText').textContent : ''
    }),
    watchInfo: () => ({ ticks: watch.ticks, moves: watch.moves, moving: watch.moving, interval: watch.interval,
      scans: watch.scans, base: !!watch.base, lastScanAt: watch.lastScanAt, lastMissAt: watch.lastMissAt,
      replaces: watch.replaces, lastReplaced: watch.lastReplaced, strongPeaks: watch.strongPeaks || 0,
      coolUntil: watch.coolUntil || 0, coolHits: watch.coolHits || 0, coolMs: COOL_MS,
      announces: announceCount, skipped: skippedAnnounces, lastKey: lastAnnouncedKey }),
    sceneDiff,
    announceState: () => ({ announces: announceCount, skipped: skippedAnnounces, lastKey: lastAnnouncedKey }),
    previewInfo: () => ({
      vw: cam.video.videoWidth, vh: cam.video.videoHeight,
      full: cam.wrap.classList.contains('full'),
      box: { w: cam.wrap.clientWidth, h: cam.wrap.clientHeight },
      track: (function () {
        const tk = cam.stream && cam.stream.getVideoTracks ? cam.stream.getVideoTracks()[0] : null;
        const s = (tk && tk.getSettings) ? tk.getSettings() : {};
        return { w: s.width, h: s.height, focusMode: s.focusMode, frameRate: s.frameRate };
      })()
    }),
    toggleFull: () => { const b = $('#btnZoom'); if (b) b.click(); return cam.wrap.classList.contains('full'); },
    audioUnlocked: () => ({ unlocked: !!audioUnlocked, count: unlockCount, state: window.__ps.audioUnlockState || null }),
    unlockAudio,
    refocusCamera,
    focus: () => ({ mode: focusModeNow, caps: focusCaps(), count: refocusCount, last: window.__ps.lastFocus || null }),
    sharpnessOf,
    setTestFrame(src) {
      return new Promise((res) => {
        const im = new Image();
        im.onload = () => { testFrame = im; res({ ok: true, w: im.naturalWidth, h: im.naturalHeight }); };
        im.onerror = () => res({ ok: false });
        im.src = src;
      });
    },
    clearTestFrame() { testFrame = null; watch.prev = null; },
    camState,
    setInputMode, inputMode: () => inputMode,
    runTextInput, normalizeSpoken,
    openManual, closeManual, selectManTab, applyManSearch, manTab: () => manTab,
    adminView: () => adm.view,
    adminFilter: (f) => { Object.assign(adm.filter, f || {}); applyFilter(); },
    rows: () => rows,
    dataInfo: () => dataInfo,
    get sortTeam() { return sortTeam; },
    teams: teamList,
    personState,
    // 내 집배구(5자리) 관련 검증 훅
    get myGu() { return Object.assign({}, myGu); },
    myGuLabel, guState, guCode, guLabel, guSpoken, guPairs, isGuCode,
    guTail, digitsSpoken, nameForGu, nameSpoken,
    announcementFor, announcementSpeech: (row) => announcementFor(row, { spoken: true }),
    // 모드별 안내 문구를 화면용/음성용으로 그대로 뽑아 보는 검증 훅(화면 상태는 건드리지 않는다)
    announcementWith: (mode, row, spoken) => {
      const keep = settings.mode;
      settings.mode = mode;
      const t = announcementFor(row, { spoken: !!spoken });
      settings.mode = keep;
      return t;
    },
    setMyGu(code) { return setMyGuCode(code, { quiet: true }); },
    setSortTeam(v) {
      sortTeam = v || '';
      const sel = $('#sortTeam');
      if (sel) sel.value = sortTeam;
      try { localStorage.setItem(K_TEAM, sortTeam); } catch (e) {}
      renderTeamNow();
      if (lastMatch) renderResult(lastMatch, Object.assign({}, lastExtra, { noBeep: true, forceVoice: true }));
      return sortTeam;
    },
    // ── 길안내·배달 목록 검증 훅 ─────────────────────────────
    courseNum, fullAddress, coordFor, navTargets, openNav,
    navs: () => navLog.slice(),
    delivery: () => delivery.map((d) => ({ k: d.k, on: !!d.on, row: Object.assign({}, d.row) })),
    addDelivery: (row) => addDelivery(row),
    removeDelivery, setDeliveryOn, clearDelivery: () => { clearDelivery(); return []; },
    sortedChecked: () => sortedCheckedRows().map((r) => ({ road: r.road, no: r.no_from, sub: r.sub || 0, course: r.course, seq: r.seq })),
    startRoute: () => startRoute().map((r) => `${r.road} ${bunji(r)}`),
    routeNext, routeStop,
    route: () => ({ active: route.active, i: route.i, n: route.items.length, now: route.active ? fullAddress(route.items[route.i]) : '' }),
    listMatches: (q, n) => listMatches(q, n).map((r) => ({ road: r.road, no: r.no_from, sub: r.sub || 0, gu: r.gu, course: r.course, seq: r.seq })),
    searchList: () => ($('#searchList') ? $('#searchList').children.length : 0),
    scans: 0,
    lastTimings: null,
    lastPath: '',
    lastDetect: '',
    announcementFor,
    matchOcr, matchOcrText, pickMatch, zipFastMatch, isConfidentMatch,
    bridgeLines, bridgedLines,
    detectRecipientRegion, getLines,
    fastTextBlocks, fastRecipient,
    warmUp,
    ocrInfo: () => ({
      warm: !!(worker && workerWarm), warmBusy: !!warmTask, lang: workerLang,
      textDetector: !!textDetector, lastTimings: window.__ps.lastTimings, lastPath: window.__ps.lastPath
    }),
    async scanLegacy() { return await doScanLegacy(); },
    scanLegacyOn: async (src) => {
      if (src) await window.__ps.setTestFrame(src);
      return await doScanLegacy();
    },
    // 판독 속도 비교용: 지금 화면의 프레임으로 1-pass 새 방식과 예전 2-pass 방식을 번갈아 잰다
    async benchSpeed(src, rounds) {
      if (src) { await window.__ps.setTestFrame(src); await new Promise((r) => setTimeout(r, 30)); }
      const n = Math.max(1, rounds || 2);
      const out = { legacy: [], fast: [] };
      for (let i = 0; i < n; i++) {
        const a = await doScanLegacy();
        out.legacy.push(a ? a.ms : null);
        const t0 = performance.now();
        await doScan('bench');
        out.fast.push(Math.round(performance.now() - t0));
      }
      const med = (arr) => { const v = arr.filter((x) => x != null) .slice().sort((a, b) => a - b); return v.length ? v[Math.floor(v.length / 2)] : null; };
      out.legacyMs = med(out.legacy); out.fastMs = med(out.fast);
      out.ratio = (out.legacyMs && out.fastMs) ? +(out.legacyMs / out.fastMs).toFixed(2) : null;
      out.timings = window.__ps.lastTimings; out.path = window.__ps.lastPath;
      return out;
    },
    recognizeCanvas: async (canvas) => recognize(canvas),
    recognizeTextCanvas: async (canvas) => recognizeText(canvas),
    cropForOcr, makeFullCanvas,
    grab,
    net: netLog,
    csp: cspBlocked,
    speeches: speechLog,
    ready: false
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
