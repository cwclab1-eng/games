/* =============================================================================
   한판 한국사 낱말퍼즐 — 순수 엔진 (화면을 모른다)
   -----------------------------------------------------------------------------
   · buildStage(stage)   : 낱말 배치 → 격자·칸·번호·낱말 목록
   · validateStage(stage): 데이터 불변식 검증 (범위·교차 일치·빈 섬·군더더기 금지 등)
   · candidateSet(...)   : 정답 1 + 한국사 오답 19 = 20개 보기 (같은 글자 수 우선)
   · starsFor(m,h)       : 별점 (오답·힌트 수에 따라 1~3)
   브라우저 창에서는 window.CROSSWORD_ENGINE 으로, 시험에서는 같은 객체로 쓴다.
   ============================================================================= */
(function (root) {
  'use strict';

  var CELL = null;

  function buildStage(stage) {
    if (!stage || !stage.rows || !stage.cols) throw new Error('잘못된 스테이지');
    var rows = stage.rows, cols = stage.cols;
    var cells = [];
    for (var r = 0; r < rows; r++) {
      var row = [];
      for (var c = 0; c < cols; c++) row.push(null);
      cells.push(row);
    }
    var words = [];
    for (var i = 0; i < stage.placements.length; i++) {
      var p = stage.placements[i];
      var w = String(p.word || '');
      var d = p.dir === 'down' ? 'down' : 'across';
      var rr0 = p.row | 0, cc0 = p.col | 0;
      var wcells = [];
      for (var k = 0; k < w.length; k++) {
        var rr = rr0 + (d === 'down' ? k : 0);
        var cc = cc0 + (d === 'across' ? k : 0);
        if (rr < 0 || rr >= rows || cc < 0 || cc >= cols) {
          throw new Error('격자 범위 초과: ' + w + ' (' + rr + ',' + cc + ')');
        }
        var cell = cells[rr][cc];
        if (!cell) {
          cell = cells[rr][cc] = { r: rr, c: cc, ch: w.charAt(k), across: null, down: null, num: 0 };
        } else if (cell.ch !== w.charAt(k)) {
          throw new Error('교차 글자 불일치: ' + w + ' (' + rr + ',' + cc + ')');
        }
        if (d === 'across') {
          if (cell.across != null && cell.across !== i) throw new Error('가로 겹침: ' + w);
          cell.across = i;
        } else {
          if (cell.down != null && cell.down !== i) throw new Error('세로 겹침: ' + w);
          cell.down = i;
        }
        wcells.push({ r: rr, c: cc });
      }
      words.push({
        id: i, word: w, dir: d, row: rr0, col: cc0, clue: String(p.clue || ''),
        len: w.length, num: 0, cells: wcells
      });
    }
    // 번호 매기기 — 자리 순서(왼쪽 위 → 오른쪽 아래)
    var n = 0;
    for (var r2 = 0; r2 < rows; r2++) {
      for (var c2 = 0; c2 < cols; c2++) {
        var cl = cells[r2][c2];
        if (!cl) continue;
        var sa = null, sd = null;
        if (cl.across != null) {
          var wa = words[cl.across];
          if (!(c2 > 0 && cells[r2][c2 - 1] && cells[r2][c2 - 1].across === cl.across)) sa = wa;
        }
        if (cl.down != null) {
          var wd = words[cl.down];
          if (!(r2 > 0 && cells[r2 - 1][c2] && cells[r2 - 1][c2].down === cl.down)) sd = wd;
        }
        if (sa || sd) {
          n++;
          cl.num = n;
          if (sa) sa.num = n;
          if (sd) sd.num = n;
        }
      }
    }
    return { rows: rows, cols: cols, cells: cells, words: words };
  }

  /* 데이터 불변식 — 빈 문자열 배열이면 정상 */
  function validateStage(stage) {
    var errs = [];
    if (!stage) return ['스테이지 없음'];
    if (!(stage.rows >= 3 && stage.rows <= 14)) errs.push('rows 범위: ' + stage.rows);
    if (!(stage.cols >= 3 && stage.cols <= 14)) errs.push('cols 범위: ' + stage.cols);
    if (!Array.isArray(stage.placements) || stage.placements.length < 6 || stage.placements.length > 10)
      errs.push('낱말 수(6~10): ' + (stage.placements ? stage.placements.length : 0));
    var map = {}, ownA = {}, ownD = {};
    var seenWords = {};
    stage.placements.forEach(function (p, i) {
      var w = String(p.word || '');
      if (!w) { errs.push('빈 낱말'); return; }
      if (seenWords[w]) errs.push('낱말 중복: ' + w);
      seenWords[w] = 1;
      if (!/^[\uac00-\ud7a3]+$/.test(w)) errs.push('한글 아님: ' + w);
      if (!p.clue || !String(p.clue).trim()) errs.push('열쇠 없음: ' + w);
      if (p.dir !== 'across' && p.dir !== 'down') errs.push('방향 오류: ' + w);
      for (var k = 0; k < w.length; k++) {
        var r = (p.row | 0) + (p.dir === 'down' ? k : 0);
        var c = (p.col | 0) + (p.dir === 'across' ? k : 0);
        if (r < 0 || r >= stage.rows || c < 0 || c >= stage.cols) { errs.push('범위 초과: ' + w + ' (' + r + ',' + c + ')'); continue; }
        var key = r + ',' + c, ch = w.charAt(k);
        if (map[key] && map[key] !== ch) errs.push('교차 불일치: ' + w + ' (' + r + ',' + c + ') ' + map[key] + '≠' + ch);
        map[key] = ch;
        var dirMap = p.dir === 'across' ? ownA : ownD;
        if (dirMap[key] && dirMap[key] !== w) errs.push('같은 방향 겹침: ' + w + ' / ' + dirMap[key]);
        dirMap[key] = w;
      }
    });
    // 군더더기(의도하지 않은 가로·세로 글줄) 없음 + 모든 낱말이 교차
    var wa = {}, wd = {};
    stage.placements.forEach(function (p) { (p.dir === 'across' ? wa : wd)[p.word] = 1; });
    for (var r = 0; r < stage.rows; r++) {
      var cur = '';
      for (var c = 0; c <= stage.cols; c++) {
        var ch = map[r + ',' + c] || '';
        if (ch) cur += ch;
        else { if (cur.length >= 2 && !wa[cur]) errs.push('가로 군더더기: ' + cur + ' (행 ' + r + ')'); cur = ''; }
      }
    }
    for (var c2 = 0; c2 < stage.cols; c2++) {
      var cur2 = '';
      for (var r2 = 0; r2 <= stage.rows; r2++) {
        var ch2 = map[r2 + ',' + c2] || '';
        if (ch2) cur2 += ch2;
        else { if (cur2.length >= 2 && !wd[cur2]) errs.push('세로 군더더기: ' + cur2 + ' (열 ' + c2 + ')'); cur2 = ''; }
      }
    }
    // 교차 칸 + 연결 성분
    var parent = {};
    stage.placements.forEach(function (p) { parent[p.word] = p.word; });
    function find(x) { while (parent[x] !== x) { parent[x] = parent[parent[x]]; x = parent[x]; } return x; }
    function union(a, b) { var ra = find(a), rb = find(b); if (ra !== rb) parent[ra] = rb; }
    var crossCells = 0, wcross = {};
    stage.placements.forEach(function (p) { wcross[p.word] = 0; });
    Object.keys(map).forEach(function (key) {
      if (ownA[key] && ownD[key]) {
        crossCells++;
        union(ownA[key], ownD[key]);
        wcross[ownA[key]]++; wcross[ownD[key]]++;
      }
    });
    var roots = {};
    stage.placements.forEach(function (p) { roots[find(p.word)] = 1; });
    if (Object.keys(roots).length !== 1) errs.push('낱말 연결 성분이 ' + Object.keys(roots).length + '개(빈 섬 있음)');
    stage.placements.forEach(function (p) { if (!wcross[p.word]) errs.push('교차 없음: ' + p.word); });
    return errs;
  }

  function shuffle(arr, rng) {
    rng = rng || Math.random;
    for (var i = arr.length - 1; i > 0; i--) {
      var j = Math.floor(rng() * (i + 1));
      var t = arr[i]; arr[i] = arr[j]; arr[j] = t;
    }
    return arr;
  }

  /* 정답 1 + 오답 19 = 정확히 20개, 중복 없음.
     우선순위: 같은 글자 수+같은 시대 → 같은 글자 수 → 같은 시대 → 나머지 한국사 용어 */
  function candidateSet(answer, stageSet, allPool, eraPool, rng) {
    rng = rng || Math.random;
    answer = String(answer);
    var picked = [answer];
    var used = {}; used[answer] = 1;
    stageSet = stageSet || {};
    var bucket = { a: [], b: [], c: [], d: [] };
    var seenPool = {};
    function addBucket(w, isEra) {
      if (!w || used[w] || stageSet[w] || seenPool[w]) return;
      seenPool[w] = 1;
      var sameLen = w.length === answer.length;
      if (sameLen && isEra) bucket.a.push(w);
      else if (sameLen) bucket.b.push(w);
      else if (isEra) bucket.c.push(w);
      else bucket.d.push(w);
    }
    (eraPool || []).forEach(function (w) { addBucket(w, true); });
    (allPool || []).forEach(function (w) { addBucket(w, false); });
    ['a', 'b', 'c', 'd'].forEach(function (k) {
      shuffle(bucket[k], rng);
      for (var i = 0; i < bucket[k].length && picked.length < 20; i++) {
        var w = bucket[k][i];
        if (!used[w]) { used[w] = 1; picked.push(w); }
      }
    });
    // 풀이 작아도 정확히 20개가 되도록(현재 풀 472개라 실제로는 일어나지 않음)
    var pad = 0;
    while (picked.length < 20) {
      var cand = '역사용어' + (++pad);
      if (!used[cand]) { used[cand] = 1; picked.push(cand); }
    }
    return shuffle(picked, rng);
  }

  function starsFor(mistakes, hints) {
    var penalty = (mistakes | 0) + (hints | 0);
    if (penalty === 0) return 3;
    if (penalty <= 3) return 2;
    return 1;
  }

  function formatTime(sec) {
    sec = Math.max(0, Math.floor(sec || 0));
    var m = Math.floor(sec / 60), s = sec % 60;
    return (m < 10 ? '0' : '') + m + ':' + (s < 10 ? '0' : '') + s;
  }

  root.CROSSWORD_ENGINE = {
    version: 1,
    buildStage: buildStage,
    validateStage: validateStage,
    candidateSet: candidateSet,
    shuffle: shuffle,
    starsFor: starsFor,
    formatTime: formatTime
  };
})(typeof window !== 'undefined' ? window : globalThis);
