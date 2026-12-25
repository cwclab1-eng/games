/* ===== 한판 게임 공통 — 🖼️ 내 사진 배경 (본인 단말기 전용) =====
   2026-12-02 정석호 님 요청:
     "게임내 배경이미지는 사용자가 변경가능하게 해주고 공유되지는 않토록 본인 단말기에만 적용되도록 수정"

   · 폰 사진을 골라 게임 배경으로 고정한다. 여러 장을 넣어 두고 탭해서 바꾼다.
   · 사진은 Canvas 로 줄여(긴 변 1280px · JPEG 0.82) **이 기기의 IndexedDB** 에만 저장한다.
     IndexedDB 를 쓸 수 없는 환경(일부 file://)에서는 localStorage 로 넘어간다(더 작게 줄여 4장까지).
   · 어떤 서버·온라인 대전·공유 링크로도 보내지 않는다. 이 파일에는 fetch/XHR/WebSocket/전송 코드가 없다.

   쓰는 법(게임 쪽):
     CustomBG.mount(el, { game:'poker7', onApply:function(url){...}, onRestore:function(){...} })
     CustomBG.openSheet({ game:'match3', ... })          // 전체 화면 시트로 띄우기
     CustomBG.applyActive('poker7', function(url){...})   // 시작할 때 저장된 사진 복원
     CustomBG.activeUrl('poker7')                         // 지금 적용 중인 사진 주소(없으면 '')
*/
(function () {
  'use strict';
  if (window.CustomBG) return;

  var DB_NAME = 'gzp_custom_bg_v1', DB_VER = 1;
  var ST_PHOTOS = 'photos', ST_SET = 'settings';
  var MAX_PHOTOS = 8;                 // IndexedDB 기준
  var MAX_PHOTOS_LS = 4;              // localStorage 대체 저장 기준
  var MAX_SIDE = 1280, QUALITY = 0.82;
  var MAX_SIDE_LS = 1024, QUALITY_LS = 0.78;
  var LS = 'gzp.cbg.';
  var cache = {};                     // game -> { activeId, url }
  var liveUrls = {};                  // key -> objectURL (화면이 쓰는 동안 살려 둔다)
  var backend = null;                 // 'idb' | 'ls'
  var dbp = null;
  var cssDone = false;

  /* ── 작은 도구 ─────────────────────────────────────────── */
  function noop() {}
  function prom(fn) { return new Promise(function (res, rej) { try { fn(res, rej); } catch (e) { rej(e); } }); }
  function reqP(req) { return prom(function (res, rej) { req.onsuccess = function () { res(req.result); }; req.onerror = function () { rej(req.error || new Error('idb')); }; }); }
  function keyOf(game, id) { return game + '|' + id; }
  function newId() { return Date.now().toString(36) + Math.random().toString(36).slice(2, 6); }
  function byTs(a, b) { return (a.ts || 0) - (b.ts || 0); }
  function fmtKB(n) { return Math.max(1, Math.round((n || 0) / 1024)) + 'KB'; }

  /* ── 저장소 (IndexedDB, 안 되면 localStorage) ───────────── */
  function openDB() {
    if (dbp) return dbp;
    dbp = prom(function (res, rej) {
      if (!window.indexedDB) return rej(new Error('no-idb'));
      var r;
      try { r = indexedDB.open(DB_NAME, DB_VER); } catch (e) { return rej(e); }
      r.onupgradeneeded = function () {
        var db = r.result;
        if (!db.objectStoreNames.contains(ST_PHOTOS)) {
          var s = db.createObjectStore(ST_PHOTOS, { keyPath: 'key' });
          s.createIndex('game', 'game', { unique: false });
        }
        if (!db.objectStoreNames.contains(ST_SET)) db.createObjectStore(ST_SET, { keyPath: 'key' });
      };
      r.onsuccess = function () { res(r.result); };
      r.onerror = function () { rej(r.error || new Error('idb-open')); };
      r.onblocked = function () { rej(new Error('idb-blocked')); };
    });
    return dbp;
  }
  function idb(mode, store, fn) {
    return openDB().then(function (db) {
      return prom(function (res, rej) {
        var t = db.transaction(store, mode), os = t.objectStore(store), out;
        try { out = fn(os); } catch (e) { return rej(e); }
        t.oncomplete = function () { res(out && out.result !== undefined ? out.result : out); };
        t.onerror = function () { rej(t.error || new Error('idb-tx')); };
        t.onabort = function () { rej(t.error || new Error('idb-abort')); };
      });
    });
  }
  function be() { return backend || 'idb'; }
  function useLS() { backend = 'ls'; }

  function lsGet(k, d) {
    try { var v = localStorage.getItem(LS + k); return v == null ? d : JSON.parse(v); } catch (e) { return d; }
  }
  function lsSet(k, v) {
    try { localStorage.setItem(LS + k, JSON.stringify(v)); return true; } catch (e) { return false; }
  }
  function lsDel(k) { try { localStorage.removeItem(LS + k); } catch (e) {} }

  function listPhotos(game) {
    if (be() === 'ls') return Promise.resolve((lsGet(game + '.photos', []) || []).slice().sort(byTs));
    return idb('readonly', ST_PHOTOS, function (os) { return os.index('game').getAll(game); })
      .then(function (arr) { return (arr || []).slice().sort(byTs); })
      .catch(function () { useLS(); return listPhotos(game); });
  }
  function getPhoto(game, id) {
    if (!id) return Promise.resolve(null);
    if (be() === 'ls') {
      var arr = lsGet(game + '.photos', []) || [];
      for (var i = 0; i < arr.length; i++) if (arr[i].id === id) return Promise.resolve(arr[i]);
      return Promise.resolve(null);
    }
    return idb('readonly', ST_PHOTOS, function (os) { return os.get(keyOf(game, id)); })
      .catch(function () { useLS(); return getPhoto(game, id); });
  }
  function putPhoto(game, rec) {
    if (be() === 'ls') {
      if (!rec.data) return Promise.reject(new Error('storage-full'));   /* localStorage 는 dataURL 만 담는다 */
      var arr = lsGet(game + '.photos', []) || [];
      arr.push(rec);
      if (!lsSet(game + '.photos', arr)) return Promise.reject(new Error('storage-full'));
      return Promise.resolve(rec);
    }
    rec.key = keyOf(game, rec.id);
    return idb('readwrite', ST_PHOTOS, function (os) { os.put(rec); return os; })
      .then(function () { return rec; })
      .catch(function (e) {
        /* IndexedDB 자체가 막힌 경우에만 localStorage 로 넘어간다 */
        useLS();
        return putPhoto(game, rec);
      });
  }
  function delPhoto(game, id) {
    if (be() === 'ls') {
      var arr = (lsGet(game + '.photos', []) || []).filter(function (p) { return p.id !== id; });
      lsSet(game + '.photos', arr);
      return Promise.resolve(true);
    }
    return idb('readwrite', ST_PHOTOS, function (os) { os.delete(keyOf(game, id)); return os; })
      .catch(function () { useLS(); return delPhoto(game, id); });
  }
  function getActiveId(game) {
    if (be() === 'ls') return Promise.resolve(lsGet(game + '.active', '') || '');
    return idb('readonly', ST_SET, function (os) { return os.get(game); })
      .then(function (r) { return (r && r.active) || ''; })
      .catch(function () { useLS(); return getActiveId(game); });
  }
  function setActiveId(game, id) {
    if (be() === 'ls') { id ? lsSet(game + '.active', id) : lsDel(game + '.active'); return Promise.resolve(id || ''); }
    return idb('readwrite', ST_SET, function (os) { os.put({ key: game, active: id || '' }); return os; })
      .catch(function () { useLS(); return setActiveId(game, id); });
  }

  /* ── 주소 만들기 (Blob → objectURL, localStorage 는 dataURL 그대로) ── */
  function urlOf(rec) {
    if (!rec) return '';
    var k = keyOf(rec.game || '', rec.id);
    if (liveUrls[k]) return liveUrls[k];
    var u = '';
    if (rec.data) u = rec.data;
    else if (rec.blob && window.URL && URL.createObjectURL) u = URL.createObjectURL(rec.blob);
    liveUrls[k] = u;
    return u;
  }
  function dropUrl(game, id) {
    var k = keyOf(game, id), u = liveUrls[k];
    if (u && u.indexOf('blob:') === 0) { try { URL.revokeObjectURL(u); } catch (e) {} }
    delete liveUrls[k];
  }

  /* ── 사진 줄이기 (Canvas) ───────────────────────────────── */
  function decode(file) {
    if (window.createImageBitmap) {
      try {
        return createImageBitmap(file, { imageOrientation: 'from-image' })
          .catch(function () { return createImageBitmap(file); });
      } catch (e) { /* 아래 Image 로 */ }
    }
    return prom(function (res, rej) {
      var u = URL.createObjectURL(file), im = new Image();
      im.onload = function () { URL.revokeObjectURL(u); res(im); };
      im.onerror = function () { URL.revokeObjectURL(u); rej(new Error('decode')); };
      im.src = u;
    });
  }
  function compress(file, maxSide, quality, asData) {
    return decode(file).then(function (img) {
      var w = img.width, h = img.height;
      if (!w || !h) throw new Error('decode');
      var s = Math.min(1, maxSide / Math.max(w, h));
      var cw = Math.max(1, Math.round(w * s)), ch = Math.max(1, Math.round(h * s));
      var cv = document.createElement('canvas');
      cv.width = cw; cv.height = ch;
      var cx = cv.getContext('2d');
      cx.fillStyle = '#000'; cx.fillRect(0, 0, cw, ch);
      cx.drawImage(img, 0, 0, cw, ch);
      if (img.close) { try { img.close(); } catch (e) {} }
      var mime = (!asData && window.HTMLCanvasElement && HTMLCanvasElement.prototype.toBlob) ? 'image/jpeg' : '';
      if (!mime) {
        var durl = cv.toDataURL('image/jpeg', quality);
        return { blob: null, data: durl, w: cw, h: ch, bytes: Math.round(durl.length * 0.75) };
      }
      return prom(function (res, rej) {
        cv.toBlob(function (b) {
          if (!b) return rej(new Error('encode'));
          res({ blob: b, data: '', w: cw, h: ch, bytes: b.size });
        }, 'image/jpeg', quality);
      });
    });
  }

  /* ── 스타일 ────────────────────────────────────────────── */
  function css() {
    if (cssDone) return; cssDone = true;
    var s = document.createElement('style');
    s.id = 'cgb-style';
    s.textContent = [
      '.cgb{--cgb-line:rgba(255,255,255,.14);--cgb-ink:#e9eefb;--cgb-sub:#9fb0cf;color:var(--cgb-ink);font:13px/1.45 -apple-system,"Malgun Gothic","Apple SD Gothic Neo",system-ui,sans-serif}',
      '.cgb *{box-sizing:border-box}',
      '.cgb-top{display:flex;flex-wrap:wrap;align-items:baseline;gap:6px;margin:2px 0 8px}',
      '.cgb-title{font-size:13.5px;font-weight:800;letter-spacing:.2px}',
      '.cgb-lock{font-size:10.5px;font-weight:600;color:#8fe6b6;opacity:.92}',
      '.cgb-add{display:flex;align-items:center;justify-content:center;gap:7px;width:100%;min-height:44px;margin:0 0 9px;padding:0 14px;border-radius:12px;cursor:pointer;font-weight:800;font-size:13px;color:#08101f;background:linear-gradient(180deg,#ffe7a1,#f6c561 60%,#e2ac3d);box-shadow:0 6px 18px rgba(226,172,61,.28),inset 0 1px 0 rgba(255,255,255,.55);user-select:none}',
      '.cgb-add:active{transform:scale(.985)}',
      '.cgb-add input{position:absolute;width:1px;height:1px;opacity:0;pointer-events:none}',
      '.cgb-msg{font-size:11.5px;color:var(--cgb-sub);margin:0 0 8px;min-height:14px}',
      '.cgb-msg b{color:#ffe7a1}',
      '.cgb-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:7px}',
      '.cgb-empty{grid-column:1/-1;padding:16px 10px;border:1px dashed var(--cgb-line);border-radius:12px;text-align:center;font-size:11.5px;color:var(--cgb-sub);line-height:1.6}',
      '.cgb-item{position:relative;border-radius:11px;overflow:hidden;background:#101828;border:1px solid var(--cgb-line);padding:0;cursor:pointer;display:block;aspect-ratio:3/4}',
      '.cgb-item img{width:100%;height:100%;object-fit:cover;display:block}',
      '.cgb-item.on{outline:2px solid #ffd45c;outline-offset:-2px}',
      '.cgb-now{position:absolute;left:4px;top:4px;padding:2px 6px;border-radius:999px;background:rgba(0,0,0,.62);border:1px solid rgba(255,212,92,.6);color:#ffe7a1;font-size:9.5px;font-weight:800;letter-spacing:.2px}',
      '.cgb-del{position:absolute;right:3px;top:3px;width:22px;height:22px;padding:0;border-radius:50%;border:1px solid rgba(255,255,255,.3);background:rgba(0,0,0,.6);color:#ffd0d0;font-size:12px;line-height:1;display:flex;align-items:center;justify-content:center;cursor:pointer}',
      '.cgb-foot{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-top:10px}',
      '.cgb-restore{min-height:36px;padding:0 13px;border-radius:999px;border:1px solid var(--cgb-line);background:rgba(255,255,255,.07);color:var(--cgb-ink);font:inherit;font-size:12px;font-weight:700;cursor:pointer}',
      '.cgb-restore:active{transform:scale(.97)}',
      '.cgb-cap{font-size:10.5px;color:var(--cgb-sub);opacity:.9}',
      '.cgb-sheet{position:fixed;inset:0;z-index:2147483000;background:rgba(3,5,12,.78);backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px);display:flex;align-items:flex-end;justify-content:center;padding:0}',
      '.cgb-sheetbox{width:100%;max-width:520px;max-height:88vh;overflow:auto;background:linear-gradient(180deg,#141b2c,#0b111d);border:1px solid rgba(255,255,255,.12);border-radius:18px 18px 0 0;padding:14px 14px calc(16px + env(safe-area-inset-bottom));box-shadow:0 -20px 60px rgba(0,0,0,.7)}',
      '.cgb-sheettop{display:flex;align-items:center;justify-content:space-between;margin:0 0 10px}',
      '.cgb-sheettop b{font-size:14.5px;font-weight:800;color:#ffe7a1}',
      '.cgb-sheetx{width:34px;height:34px;border-radius:50%;border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.06);color:#e9eefb;font-size:14px;cursor:pointer}'
    ].join('\n');
    document.head.appendChild(s);
  }

  /* ── 패널 ──────────────────────────────────────────────── */
  function mount(el, opts) {
    if (!el) return null;
    css();
    opts = opts || {};
    var game = opts.game || 'game';
    var onApply = typeof opts.onApply === 'function' ? opts.onApply : noop;
    var onRestore = typeof opts.onRestore === 'function' ? opts.onRestore : noop;
    var root = document.createElement('div');
    root.className = 'cgb';
    root.innerHTML =
      '<div class="cgb-top"><span class="cgb-title">🖼️ 내 사진 배경</span>' +
      '<span class="cgb-lock">🔒 내 폰에만 저장되며 다른 사람과 공유되지 않습니다</span></div>' +
      '<label class="cgb-add">📷 내 사진으로 배경 바꾸기<input type="file" accept="image/*" multiple></label>' +
      '<div class="cgb-msg"></div>' +
      '<div class="cgb-grid"></div>' +
      '<div class="cgb-foot"><button type="button" class="cgb-restore">기본 배경으로 복원</button>' +
      '<span class="cgb-cap">사진은 최대 1280px로 줄여 이 기기에만 저장합니다</span></div>';
    el.innerHTML = '';
    el.appendChild(root);
    var input = root.querySelector('input[type=file]');
    var grid = root.querySelector('.cgb-grid');
    var msg = root.querySelector('.cgb-msg');
    var restore = root.querySelector('.cgb-restore');
    var busy = false;

    function say(t, good) { msg.innerHTML = t ? (good ? '<b>' + t + '</b>' : t) : ''; }

    function render() {
      return listPhotos(game).then(function (arr) {
        getActiveId(game).then(function (act) {
          if (cache[game]) cache[game].activeId = act || '';
          grid.innerHTML = '';
          if (!arr.length) {
            var d = document.createElement('div');
            d.className = 'cgb-empty';
            d.innerHTML = '아직 내 사진이 없습니다.<br>위 버튼으로 폰 사진을 고르면 바로 배경이 됩니다.';
            grid.appendChild(d);
          }
          arr.forEach(function (p) {
            var b = document.createElement('button');
            b.type = 'button';
            b.className = 'cgb-item' + (p.id === act ? ' on' : '');
            b.setAttribute('aria-label', p.name || '내 사진');
            var u = urlOf(p);
            b.innerHTML = (u ? '<img alt="" src="' + u + '">' : '') +
              (p.id === act ? '<span class="cgb-now">적용 중</span>' : '') +
              '<span class="cgb-del" role="button" aria-label="삭제">✕</span>';
            b.addEventListener('click', function (e) {
              if (e.target && e.target.classList && e.target.classList.contains('cgb-del')) return;
              apply(p.id);
            });
            b.querySelector('.cgb-del').addEventListener('click', function (e) {
              e.preventDefault(); e.stopPropagation(); remove(p.id);
            });
            grid.appendChild(b);
          });
          restore.disabled = !act;
        });
      });
    }

    function apply(id) {
      return getPhoto(game, id).then(function (p) {
        if (!p) { say('사진을 찾지 못했습니다'); return; }
        var u = urlOf(p);
        return setActiveId(game, id).then(function () {
          cache[game] = { activeId: id, url: u };
          onApply(u);
          say('이 사진을 게임 배경으로 고정했습니다', true);
          render();
        });
      });
    }

    function remove(id) {
      var nm = '';
      getPhoto(game, id).then(function (p) { nm = (p && p.name) || '이 사진'; });
      if (!window.confirm('이 사진을 내 폰에서 지울까요? 삭제하면 되돌릴 수 없습니다.')) return;
      delPhoto(game, id).then(function () {
        return getActiveId(game);
      }).then(function (act) {
        if (act === id) {
          return setActiveId(game, '').then(function () {
            delete cache[game];
            onRestore();
          });
        }
      }).then(function () {
        dropUrl(game, id);
        say('사진을 지웠습니다');
        render();
      });
    }

    function addFiles(files) {
      if (busy) return;
      files = [].slice.call(files || []);
      if (!files.length) return;
      busy = true;
      say('사진 준비 중…');
      var limit = be() === 'ls' ? MAX_PHOTOS_LS : MAX_PHOTOS;
      var added = 0, firstId = '';
      var chain = Promise.resolve();
      files.slice(0, limit).forEach(function (f) {
        chain = chain.then(function () {
          var lsMode = be() === 'ls';
          var ms = lsMode ? MAX_SIDE_LS : MAX_SIDE;
          var q = lsMode ? QUALITY_LS : QUALITY;
          return compress(f, ms, q, lsMode).then(function (out) {
            return listPhotos(game).then(function (arr) {
              if (arr.length >= limit) throw new Error('limit');
              var rec = {
                id: newId(), game: game, name: (f.name || '내 사진').slice(0, 40),
                blob: out.blob || null, data: out.data || '', w: out.w, h: out.h, bytes: out.bytes,
                ts: Date.now() + added
              };
              return putPhoto(game, rec).then(function () {
                added++;
                if (!firstId) firstId = rec.id;
                urlOf(rec);          // 썸네일 주소를 미리 만들어 둔다
              });
            });
          }).catch(function (e) {
            var m = (e && e.message) || '';
            if (m === 'limit') say('사진은 ' + limit + '장까지 넣을 수 있어요 — 하나를 지우고 다시 시도해 주세요');
            else if (m === 'storage-full') say('폰 저장 공간이 부족해 저장하지 못했어요');
            else if (m === 'decode') say('이 사진은 브라우저가 열지 못했어요 (HEIC 등) — JPG로 바꿔 주세요');
            else say('사진을 저장하지 못했어요');
          });
        });
      });
      chain.then(function () {
        busy = false;
        render();
        if (firstId) return apply(firstId);
        if (added) say(added + '장을 저장했습니다');
      });
    }

    input.addEventListener('change', function () {
      addFiles(input.files);
      input.value = '';
    });
    restore.addEventListener('click', function () {
      setActiveId(game, '').then(function () {
        delete cache[game];
        onRestore();
        say('기본 배경으로 되돌렸습니다');
        render();
      });
    });

    render();
    return { root: root, refresh: render };
  }

  function openSheet(opts) {
    css();
    var wrap = document.createElement('div');
    wrap.className = 'cgb-sheet';
    wrap.innerHTML = '<div class="cgb-sheetbox"><div class="cgb-sheettop"><b>🖼️ 내 사진 배경</b>' +
      '<button type="button" class="cgb-sheetx" aria-label="닫기">✕</button></div><div class="cgb-sheetbody"></div></div>';
    document.body.appendChild(wrap);
    var body = wrap.querySelector('.cgb-sheetbody');
    var panel = mount(body, opts);
    function close() { if (wrap.parentNode) wrap.parentNode.removeChild(wrap); }
    wrap.querySelector('.cgb-sheetx').addEventListener('click', close);
    wrap.addEventListener('click', function (e) { if (e.target === wrap) close(); });
    return { close: close, panel: panel };
  }

  /* ── 시작할 때 저장된 사진 복원 ────────────────────────── */
  function applyActive(game, cb) {
    cb = cb || noop;
    getActiveId(game).then(function (id) {
      if (!id) return cb(null);
      return getPhoto(game, id).then(function (p) {
        if (!p) return cb(null);
        var u = urlOf(p);
        cache[game] = { activeId: id, url: u };
        cb(u, p);
      });
    }).catch(function () { cb(null); });
  }
  function activeUrl(game) { return (cache[game] && cache[game].url) || ''; }
  function hasActive(game) { return !!(cache[game] && cache[game].activeId && cache[game].url); }
  function clearActive(game, cb) {
    cb = cb || noop;
    setActiveId(game, '').then(function () { delete cache[game]; cb(); }).catch(function () { cb(); });
  }

  window.CustomBG = {
    mount: mount,
    openSheet: openSheet,
    applyActive: applyActive,
    activeUrl: activeUrl,
    hasActive: hasActive,
    clearActive: clearActive,
    compress: compress,
    storage: function () { return be(); },
    maxPhotos: function () { return be() === 'ls' ? MAX_PHOTOS_LS : MAX_PHOTOS; }
  };
})();
