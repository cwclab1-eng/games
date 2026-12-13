/* =============================================================================
   한판 리듬 — 기기 저장소 (store.js)
   -----------------------------------------------------------------------------
   IndexedDB 에 채보·내 음악·배경 사진을 둔다. 서버로 보내지 않는다(이 기기 전용).
   · charts : { key:'songId|DIFF', songId, diff, chart, savedAt }
   · audio  : { id, name, mime, blob, duration, bpm, addedAt }
   · bg     : { id:'bg', dataUrl, name }
   · kv     : 잡다한 설정(분석 캐시 등)
   IndexedDB 를 못 쓰는 브라우저(사생활 모드 등)에서는 메모리로만 동작한다.
   ============================================================================= */
(function (root) {
  'use strict';
  var DB_NAME = 'hanpan_rhythm_v1', VER = 1;
  var mem = { charts: {}, audio: {}, bg: {}, kv: {} };
  var dbP = null, broken = false;

  function open() {
    if (dbP) return dbP;
    dbP = new Promise(function (resolve) {
      try {
        if (!root.indexedDB) { broken = true; resolve(null); return; }
        var req = root.indexedDB.open(DB_NAME, VER);
        req.onupgradeneeded = function (e) {
          var db = e.target.result;
          if (!db.objectStoreNames.contains('charts')) db.createObjectStore('charts', { keyPath: 'key' });
          if (!db.objectStoreNames.contains('audio')) db.createObjectStore('audio', { keyPath: 'id' });
          if (!db.objectStoreNames.contains('bg')) db.createObjectStore('bg', { keyPath: 'id' });
          if (!db.objectStoreNames.contains('kv')) db.createObjectStore('kv', { keyPath: 'id' });
        };
        req.onsuccess = function () { resolve(req.result); };
        req.onerror = function () { broken = true; resolve(null); };
      } catch (e) { broken = true; resolve(null); }
    });
    return dbP;
  }

  function tx(store, mode, fn) {
    return open().then(function (db) {
      if (!db) return fn(null);
      return new Promise(function (resolve) {
        var t = db.transaction(store, mode);
        var os = t.objectStore(store);
        var out;
        try { out = fn(os); } catch (e) { resolve(null); return; }
        t.oncomplete = function () { resolve(out && out.result !== undefined ? out.result : out); };
        t.onerror = function () { resolve(null); };
        t.onabort = function () { resolve(null); };
      });
    });
  }

  function put(store, val) {
    return tx(store, 'readwrite', function (os) { os.put(val); }).then(function () { return true; });
  }
  function get(store, key) {
    return tx(store, 'readonly', function (os) { return os.get(key); });
  }
  function del(store, key) {
    return tx(store, 'readwrite', function (os) { os.delete(key); }).then(function () { return true; });
  }
  function all(store) {
    return tx(store, 'readonly', function (os) { return os.getAll(); }).then(function (v) { return v || []; });
  }

  function memOr(store) {
    if (!mem[store]) mem[store] = {};
    return mem[store];
  }

  var S = {
    version: 1,
    isMemory: function () { return broken; },
    /* 채보 */
    saveChart: function (songId, diff, chart) {
      var key = songId + '|' + String(diff).toUpperCase();
      var rec = { key: key, songId: songId, diff: String(diff).toUpperCase(), chart: chart, savedAt: Date.now() };
      memOr('charts')[key] = rec;
      return put('charts', rec);
    },
    getChart: function (songId, diff) {
      var key = songId + '|' + String(diff).toUpperCase();
      return get('charts', key).then(function (v) { return v || memOr('charts')[key] || null; });
    },
    allCharts: function () {
      return all('charts').then(function (v) {
        var out = v.slice(), k;
        for (k in memOr('charts')) {
          if (!out.some(function (r) { return r.key === k; })) out.push(memOr('charts')[k]);
        }
        return out;
      });
    },
    delChart: function (songId, diff) {
      var key = songId + '|' + String(diff).toUpperCase();
      delete memOr('charts')[key];
      return del('charts', key);
    },
    /* 내 음악 */
    saveAudio: function (rec) {
      memOr('audio')[rec.id] = rec;
      return put('audio', rec);
    },
    getAudio: function (id) {
      return get('audio', id).then(function (v) { return v || memOr('audio')[id] || null; });
    },
    allAudio: function () {
      return all('audio').then(function (v) {
        var out = v.slice(), k, m = memOr('audio');
        for (k in m) if (!out.some(function (r) { return r.id === k; })) out.push(m[k]);
        return out;
      });
    },
    delAudio: function (id) {
      delete memOr('audio')[id];
      return del('audio', id);
    },
    /* 배경 사진 */
    saveBg: function (rec) { memOr('bg').bg = rec; return put('bg', rec); },
    getBg: function () { return get('bg', 'bg').then(function (v) { return v || memOr('bg').bg || null; }); },
    delBg: function () { delete memOr('bg').bg; return del('bg', 'bg'); },
    /* 잡동사니 */
    kvSet: function (id, value) { memOr('kv')[id] = { id: id, value: value }; return put('kv', { id: id, value: value }); },
    kvGet: function (id) { return get('kv', id).then(function (v) { return v ? v.value : (memOr('kv')[id] ? memOr('kv')[id].value : null); }); },
    clearAll: function () {
      mem = { charts: {}, audio: {}, bg: {}, kv: {} };
      return open().then(function (db) {
        if (!db) return true;
        var names = ['charts', 'audio', 'bg', 'kv'];
        return Promise.all(names.map(function (n) {
          return tx(n, 'readwrite', function (os) { os.clear(); });
        }));
      });
    }
  };
  root.RHYTHM_STORE = S;
})(window);
