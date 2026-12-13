/* =============================================================================
   한판 리듬 — 앨범 표지 찾기(cover.js)
   -----------------------------------------------------------------------------
   · 1순위  MP3(ID3v2) 안의 앨범 아트(APIC/PIC) → 제목(TIT2)·가수(TPE1)·앨범(TALB)
   · 2순위  iTunes Search API 로 곡 제목·가수만 검색해 실제 앨범 재킷 받기
   · 찾은 그림은 400×400 이하 JPEG Data URL 로 만들어 기기(IndexedDB)에 저장한다.
     음원 파일은 절대 밖으로 보내지 않는다 — 검색어(글자)만 나간다.
   외부 라이브러리 없이 이 파일 하나로 동작한다(단독 실행본에도 그대로 들어간다).
   ============================================================================= */
(function (root) {
  'use strict';

  var MAX = 400;                 /* 저장하는 표지 최대 변(px) */
  var ACCEPT = 0.55;             /* 이 점수 이상이면 그 앨범 표지를 쓴다 */
  var TD = {};

  var CO = { MAX: MAX, ACCEPT: ACCEPT };

  /* ── 글자 디코딩 ────────────────────────────────────────────────────────── */
  function dec(name, bytes) {
    try {
      if (!TD[name]) TD[name] = new TextDecoder(name, { fatal: false });
      return TD[name].decode(bytes);
    } catch (e) { return ''; }
  }
  function latin1(bytes) {
    var o = '';
    for (var i = 0; i < bytes.length; i++) o += String.fromCharCode(bytes[i]);
    return o;
  }
  function decodeLegacy(bytes) {
    for (var i = 0; i < bytes.length; i++) {
      if (bytes[i] > 0x7f) {
        var e = dec('euc-kr', bytes);
        if (e && e.indexOf('\ufffd') < 0) return e;
        var u = dec('utf-8', bytes);
        if (u && u.indexOf('\ufffd') < 0) return u;
        return latin1(bytes);
      }
    }
    return latin1(bytes);
  }
  function tidy(s) {
    return String(s == null ? '' : s).replace(/\u0000/g, '').replace(/^\s+|\s+$/g, '');
  }
  function decodeText(data, enc, start, end) {
    var s = start || 0, e = (end == null ? data.length : end);
    if (e <= s) return '';
    var b = data.subarray(s, e), txt = '';
    if (enc === 1) {
      if (b.length >= 2 && b[0] === 0xFF && b[1] === 0xFE) txt = dec('utf-16le', b.subarray(2));
      else if (b.length >= 2 && b[0] === 0xFE && b[1] === 0xFF) txt = dec('utf-16be', b.subarray(2));
      else txt = dec('utf-16le', b);
    } else if (enc === 2) {
      txt = dec('utf-16be', b);
    } else if (enc === 3) {
      txt = dec('utf-8', b);
    } else {
      txt = decodeLegacy(b);
    }
    return tidy(txt);
  }

  /* ── ID3v2 파싱 ─────────────────────────────────────────────────────────── */
  function synchsafe(b, i) {
    return ((b[i] & 0x7f) << 21) | ((b[i + 1] & 0x7f) << 14) | ((b[i + 2] & 0x7f) << 7) | (b[i + 3] & 0x7f);
  }
  function uint32(b, i) {
    return ((b[i] << 24) | (b[i + 1] << 16) | (b[i + 2] << 8) | b[i + 3]) >>> 0;
  }
  function deUnsync(b) {
    var out = new Uint8Array(b.length), n = 0;
    for (var i = 0; i < b.length; i++) {
      out[n++] = b[i];
      if (b[i] === 0xFF && b[i + 1] === 0x00) i++;
    }
    return out.subarray(0, n);
  }
  function tagSizeOf(u8) {
    if (u8.length < 10 || u8[0] !== 0x49 || u8[1] !== 0x44 || u8[2] !== 0x33) return 0;
    return 10 + synchsafe(u8, 6);
  }
  CO.tagSize = function (u8) { return tagSizeOf(u8 instanceof Uint8Array ? u8 : new Uint8Array(u8)); };

  /* bytes: Uint8Array | ArrayBuffer — MP3 앞부분(ID3 태그가 다 들어 있는 만큼) */
  CO.parseId3 = function (input) {
    var out = { ok: false, version: '', size: 0, title: '', artist: '', album: '', picture: null };
    var u8 = (input instanceof Uint8Array) ? input : new Uint8Array(input || 0);
    if (u8.length < 10 || u8[0] !== 0x49 || u8[1] !== 0x44 || u8[2] !== 0x33) return out;
    try {
      var ver = u8[3], flags = u8[5];
      var size = synchsafe(u8, 6);
      out.version = '2.' + ver;
      out.size = 10 + size;
      var end = Math.min(u8.length, 10 + size);
      var body = u8.subarray(10, end);
      if (flags & 0x80) body = deUnsync(body);
      var p = 0;
      if (flags & 0x40) {                       /* 확장 헤더 건너뛰기 */
        if (ver === 3) p = 4 + uint32(body, 0);
        else if (ver === 4) p = synchsafe(body, 0);
        if (!(p > 0) || p >= body.length) p = 0;
      }
      var v22 = (ver === 2);
      var guard = 0;
      while (p + (v22 ? 6 : 10) <= body.length && guard++ < 400) {
        var id, sz;
        if (v22) {
          id = latin1(body.subarray(p, p + 3));
          sz = (body[p + 3] << 16) | (body[p + 4] << 8) | body[p + 5];
          p += 6;
        } else {
          id = latin1(body.subarray(p, p + 4));
          sz = (ver === 4) ? synchsafe(body, p + 4) : uint32(body, p + 4);
          p += 10;
        }
        if (!/^[A-Z0-9]{3,4}$/.test(id) || sz <= 0) break;
        var data = body.subarray(p, Math.min(body.length, p + sz));
        p += sz;
        if (id === 'TIT2' || id === 'TT2') out.title = decodeText(data, data[0], 1);
        else if (id === 'TPE1' || id === 'TP1') out.artist = decodeText(data, data[0], 1);
        else if (id === 'TALB' || id === 'TAL') out.album = decodeText(data, data[0], 1);
        else if (id === 'APIC') out.picture = parseApic(data) || out.picture;
        else if (id === 'PIC') out.picture = parsePic(data) || out.picture;
      }
      out.ok = !!(out.title || out.artist || out.album || out.picture);
    } catch (e) { /* 깨진 태그는 무시하고 파일명으로 간다 */ }
    return out;
  };

  function skipDesc(data, i, wide) {
    if (wide) {
      while (i + 1 < data.length && !(data[i] === 0 && data[i + 1] === 0)) i += 2;
      return Math.min(data.length, i + 2);
    }
    while (i < data.length && data[i] !== 0) i++;
    return Math.min(data.length, i + 1);
  }
  function parseApic(data) {
    if (!data || data.length < 6) return null;
    var enc = data[0], i = 1;
    while (i < data.length && data[i] !== 0) i++;
    var mime = latin1(data.subarray(1, i)).toLowerCase();
    i++;                                   /* null */
    if (i >= data.length) return null;
    var ptype = data[i]; i++;
    i = skipDesc(data, i, enc === 1 || enc === 2);
    var img = data.subarray(i);
    if (!img.length) return null;
    if (!mime || mime.indexOf('/') < 0) mime = sniffMime(img);
    return { mime: mime, type: ptype, bytes: img };
  }
  function parsePic(data) {
    if (!data || data.length < 6) return null;
    var enc = data[0];
    var fmt = latin1(data.subarray(1, 4)).toUpperCase();
    var i = 4;
    if (i >= data.length) return null;
    var ptype = data[i]; i++;
    i = skipDesc(data, i, enc === 1 || enc === 2);
    var img = data.subarray(i);
    if (!img.length) return null;
    var mime = fmt.indexOf('PNG') === 0 ? 'image/png' : 'image/jpeg';
    return { mime: mime, type: ptype, bytes: img };
  }
  function sniffMime(b) {
    if (b.length > 3 && b[0] === 0x89 && b[1] === 0x50) return 'image/png';
    if (b.length > 2 && b[0] === 0xFF && b[1] === 0xD8) return 'image/jpeg';
    if (b.length > 3 && b[0] === 0x47 && b[1] === 0x49) return 'image/gif';
    return 'image/jpeg';
  }

  /* ── 파일(Blob)에서 태그만 읽기 — ID3 태그가 들어 있는 만큼만 자른다 ────── */
  CO.readTags = function (blob) {
    if (!blob || !blob.slice) return Promise.resolve(CO.parseId3(new Uint8Array(0)));
    return blob.slice(0, 512 * 1024).arrayBuffer().then(function (buf) {
      var u = new Uint8Array(buf);
      var need = tagSizeOf(u);
      if (need > u.length && blob.size > u.length) {
        return blob.slice(0, Math.min(need + 16, blob.size)).arrayBuffer().then(function (b2) {
          return CO.parseId3(new Uint8Array(b2));
        });
      }
      return CO.parseId3(u);
    }).catch(function () { return CO.parseId3(new Uint8Array(0)); });
  };

  /* ── 파일명 정리 ────────────────────────────────────────────────────────── */
  /* 앞의 트랙 번호(02·091)만 걷어낸다. "2NE1"·"4 Walls" 처럼 곡 이름이 숫자로
     시작하는 경우를 망치지 않도록, 0으로 채운 두 자리(02)나 세 자리(091)만 지운다. */
  function trackOK(num) {
    return num.length === 3 || (num.length === 2 && num.charAt(0) === '0');
  }
  function stripTrackNo(s) {
    var m = /^\s*[\[(]?(\d{1,3})[)\]]?\s*[.\-_:)]\s*/.exec(s);      /* "02. " · "091 - " */
    if (m) return s.slice(m[0].length);
    m = /^\s*[\[(]?(\d{1,3})[)\]]?\s+/.exec(s);                     /* "02 너무" · "091 이승기" */
    if (m && trackOK(m[1])) return s.slice(m[0].length);
    m = /^\s*(\d{1,3})(?=[가-힣A-Za-z])/.exec(s);                    /* "02너무늦었잖아" */
    if (m && trackOK(m[1])) return s.slice(m[0].length);
    return s;
  }

  function stripNoise(s) {
    return s.replace(/\b(kbps|mp3|flac|wav|aac|128|192|320)\b/gi, ' ')
      .replace(/\s{2,}/g, ' ').trim();
  }
  CO.cleanName = function (name) {
    var raw = String(name == null ? '' : name);
    var s = raw.replace(/\.[a-z0-9]{2,5}$/i, '');
    s = s.replace(/_+/g, ' ').replace(/\s*[-–—]\s*/g, ' - ');
    s = stripTrackNo(s);
    s = s.replace(/\[[^\]]*\]|\([^)]*\)|\{[^}]*\}/g, ' ');
    s = s.replace(/\s{2,}/g, ' ').replace(/^[\s.\-]+|[\s.\-]+$/g, '');
    var text = stripNoise(s);
    var out = { raw: raw, text: text, title: text, artist: '', left: '', right: '' };
    var parts = text.split(' - ');
    if (parts.length >= 2) {
      out.left = parts[0].trim();
      out.right = parts.slice(1).join(' - ').trim();
      var korL = /[가-힣]/.test(out.left), korR = /[가-힣]/.test(out.right);
      /* 한글·영문이 엇갈리면 한글 쪽을 가수로 본다 ("All For You - 서인국"). */
      if (korR && !korL) { out.title = out.left; out.artist = out.right; }
      else { out.artist = out.left; out.title = out.right; }
    }
    return out;
  };

  /* ── 검색어 후보 ────────────────────────────────────────────────────────── */
  /*  [{ term:'이승기 연애시대', alts:[{title:'연애시대',artist:'이승기'}, ...] }] */
  CO.candidates = function (info) {
    info = info || {};
    var out = [], seen = {};
    function add(term, alts) {
      term = String(term || '').replace(/\s+/g, ' ').trim();
      if (term.length < 2) return;
      var list = (alts || []).filter(function (a) { return a && (a.title || a.artist); });
      if (!list.length) return;
      var k = term.toLowerCase();
      if (seen[k]) return;
      seen[k] = 1;
      out.push({ term: term, alts: list });
    }
    var tagTitle = tidy(info.title), tagArtist = tidy(info.artist);
    var fn = CO.cleanName(info.name || info.raw || '');
    if (tagTitle && tagArtist) add(tagArtist + ' ' + tagTitle, [{ title: tagTitle, artist: tagArtist }]);
    if (tagTitle) add(tagTitle, [{ title: tagTitle, artist: tagArtist }]);
    if (fn.left && fn.right) {
      add(fn.left + ' ' + fn.right, [
        { title: fn.right, artist: fn.left },     /* 가수 - 곡명 */
        { title: fn.left, artist: fn.right }      /* 곡명 - 가수 */
      ]);
    }
    if (fn.text && fn.text !== tagTitle) add(fn.text, [{ title: fn.title, artist: fn.artist }]);
    /* 마지막 — 괄호·수식어를 걷어내기 전 원래 글자 그대로 */
    var rawText = stripNoise(String(info.name || info.raw || '').replace(/\.[a-z0-9]{2,5}$/i, '')
      .replace(/_+/g, ' ').replace(/\s+/g, ' ').trim());
    if (rawText && rawText !== fn.text) add(rawText, [{ title: rawText, artist: tagArtist }]);
    return out;
  };

  /* ── 점수 ───────────────────────────────────────────────────────────────── */
  function norm(s) {
    return String(s == null ? '' : s).toLowerCase()
      .replace(/\[[^\]]*\]|\([^)]*\)|\{[^}]*\}/g, ' ')
      .replace(/\b(feat|ft|featuring)\b\.?/g, ' ')
      .replace(/[^0-9a-z가-힣\s]/g, ' ')
      .replace(/\s+/g, ' ').trim();
  }
  CO.norm = norm;
  CO.sim = function (a, b) {
    a = norm(a); b = norm(b);
    if (!a || !b) return 0;
    if (a === b) return 1;
    var A = a.replace(/ /g, ''), B = b.replace(/ /g, '');
    if (A === B) return 0.97;
    if (A.indexOf(B) === 0 || B.indexOf(A) === 0) return 0.9;
    if (A.indexOf(B) >= 0 || B.indexOf(A) >= 0) return 0.8;
    var ta = a.split(' '), tb = b.split(' '), used = {}, inter = 0;
    ta.forEach(function (x) {
      for (var i = 0; i < tb.length; i++) if (!used[i] && tb[i] === x) { used[i] = 1; inter++; break; }
    });
    var uni = ta.length + tb.length - inter;
    return uni > 0 ? 0.7 * inter / uni : 0;
  };
  var BAD_VER = /(instrumental|inst\b|karaoke|off ?vocal|mr\b|반주|노래방|tribute|cover ver)/i;
  CO.score = function (item, alt) {
    if (!item || !alt) return 0;
    var t = CO.sim(item.trackName, alt.title);
    var a = CO.sim(item.artistName, alt.artist);
    var al = CO.sim(item.collectionName, alt.title) * 0.5;
    var s = 0.62 * t + 0.28 * a + 0.10 * Math.max(al, t * 0.5);
    if (t < 0.4) s *= 0.3;              /* 제목이 전혀 다르면 다른 곡으로 본다 */
    if (BAD_VER.test(String(item.trackName || ''))) s *= 0.72;   /* 반주·노래방 판은 뒤로 */
    return Math.round(s * 1000) / 1000;
  };
  CO.scoreCand = function (item, cand) {
    var best = 0;
    ((cand && cand.alts) || []).forEach(function (alt) {
      var s = CO.score(item, alt);
      if (s > best) best = s;
    });
    return best;
  };

  /* ── iTunes 검색 ────────────────────────────────────────────────────────── */
  CO.SEARCH_URL = 'https://itunes.apple.com/search';
  function fetchJson(url, ms, tries) {
    tries = tries == null ? 1 : tries;
    function attempt(n) {
      var ctl = null, timer = 0;
      try { ctl = new AbortController(); } catch (e) { }
      var opt = { cache: 'no-store', mode: 'cors' };
      if (ctl) opt.signal = ctl.signal;
      var p = root.fetch(url, opt);
      if (ctl) timer = setTimeout(function () { try { ctl.abort(); } catch (e) { } }, ms || 7000);
      return p.then(function (r) {
        if (timer) clearTimeout(timer);
        if (!r.ok) throw new Error('http ' + r.status);
        return r.json();
      }).then(function (d) { return (d && d.results) || []; })
        .catch(function (e) {
          if (timer) clearTimeout(timer);
          CO.lastError = String(e && e.message || e);
          if (n < tries) return sleep(1200).then(function () { return attempt(n + 1); });
          return [];
        });
    }
    return attempt(0);
  }
  CO.search = function (term, country, limit) {
    var u = CO.SEARCH_URL + '?term=' + encodeURIComponent(term) +
      '&entity=song&media=music&country=' + (country || 'KR') + '&limit=' + (limit || 10);
    return fetchJson(u, 7000, 1);       /* 429·일시 오류는 1.2초 뒤 한 번 더 */
  };
  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }

  /* 후보 검색어를 차례로 — 한국(iTunes KR) 먼저, 결과가 없으면 미국(US) */
  CO.findResult = function (cands, opt) {
    opt = opt || {};
    var countries = opt.countries || ['KR', 'US'];
    var good = opt.good == null ? 0.78 : opt.good;
    var delay = opt.delay == null ? 220 : opt.delay;
    var maxCalls = opt.maxCalls || 6;
    var st = opt.state || {};                 /* 묶음 검색에서 나라별 결과를 기억 */
    var best = null, calls = 0, i = 0;
    function done() { return Promise.resolve(best); }
    function stepCand() {
      if (i >= cands.length || calls >= maxCalls) return done();
      if (best && best.score >= good) return done();
      var cand = cands[i++], ci = 0;
      function stepCountry() {
        if (ci >= countries.length || calls >= maxCalls) return stepCand();
        var country = countries[ci++];
        /* 한국 스토어가 앞서 여러 번 0건이면 이번 묶음에서는 건너뛴다(요청 수 절약) */
        if (country === 'KR' && st.krEmpty >= 2) return stepCountry();
        calls++;
        return CO.search(cand.term, country).then(function (rows) {
          if (country === 'KR') st.krEmpty = rows.length ? 0 : (st.krEmpty || 0) + 1;
          rows.forEach(function (item, idx) {
            var sc = CO.scoreCand(item, cand) - Math.min(0.06, idx * 0.006);   /* 앞 순서를 살짝 선호 */
            if (!best || sc > best.score) best = { score: sc, item: item, cand: cand, country: country };
          });
          if (best && best.score >= good) return done();
          return sleep(delay).then(stepCountry);
        });
      }
      return stepCountry();
    }
    return stepCand();
  };

  /* ── 그림 → Data URL ────────────────────────────────────────────────────── */
  function imgFromBlob(blob) {
    return new Promise(function (res, rej) {
      var url = URL.createObjectURL(blob);
      var im = new Image();
      im.onload = function () { URL.revokeObjectURL(url); res(im); };
      im.onerror = function () { URL.revokeObjectURL(url); rej(new Error('image')); };
      im.src = url;
    });
  }
  CO.toDataUrl = function (src, max) {
    max = max || MAX;
    var p;
    if (typeof src === 'string') {
      p = root.fetch(src, { mode: 'cors', cache: 'force-cache' }).then(function (r) {
        if (!r.ok) throw new Error('http ' + r.status);
        return r.blob();
      });
    } else {
      p = Promise.resolve(src);
    }
    return p.then(function (blob) {
      if (!blob || !blob.size) return null;
      return imgFromBlob(blob).then(function (im) {
        var w = im.naturalWidth || im.width, h = im.naturalHeight || im.height;
        if (!w || !h) return null;
        var k = Math.min(1, max / Math.max(w, h));
        var cv = document.createElement('canvas');
        cv.width = Math.max(1, Math.round(w * k));
        cv.height = Math.max(1, Math.round(h * k));
        var g = cv.getContext('2d');
        g.fillStyle = '#0a0d18';
        g.fillRect(0, 0, cv.width, cv.height);
        g.drawImage(im, 0, 0, cv.width, cv.height);
        try { return cv.toDataURL('image/jpeg', 0.82); } catch (e) { return null; }
      });
    }).catch(function () { return null; });
  };
  CO.bigArt = function (url) {
    if (!url) return '';
    return String(url).replace(/\/\d+x\d+bb\.(jpg|png)$/i, '/600x600bb.jpg').replace(/100x100bb/, '600x600bb');
  };

  /* ── 한 곡의 표지 찾기 ──────────────────────────────────────────────────── */
  /* rec: { id, name, title, artist, blob, cover }   opt: { query, onlySearch, skipId3 } */
  CO.find = function (rec, opt) {
    opt = opt || {};
    rec = rec || {};
    var out = { cover: null, source: '', title: '', artist: '', album: '', score: 0, query: '' };
    var tagsP = (rec.blob && !opt.skipId3) ? CO.readTags(rec.blob)
      : Promise.resolve({ title: '', artist: '', album: '', picture: null });
    return tagsP.then(function (tags) {
      if (tags) {
        if (tags.title) out.title = tags.title;
        if (tags.artist) out.artist = tags.artist;
        if (tags.album) out.album = tags.album;
      }
      var pic = tags && tags.picture;
      if (pic && pic.bytes && pic.bytes.length > 64 && !opt.onlySearch) {
        var blob = new Blob([pic.bytes], { type: pic.mime || 'image/jpeg' });
        return CO.toDataUrl(blob, MAX).then(function (d) {
          if (d) { out.cover = d; out.source = 'id3'; out.score = 1; return out; }
          return searchStep();
        });
      }
      return searchStep();

      function searchStep() {
        var cands;
        if (opt.query) {
          cands = [{ term: opt.query, alts: [{ title: opt.query, artist: '' }] }];
        } else {
          cands = CO.candidates({
            name: rec.name, raw: rec.raw,
            title: (tags && tags.title) || rec.title || '',
            artist: (tags && tags.artist) || rec.artist || ''
          });
        }
        if (!cands.length) return out;
        return CO.findResult(cands, {
          countries: opt.countries || (opt.query ? ['US', 'KR'] : ['KR', 'US']),
          delay: opt.delay, maxCalls: opt.maxCalls || (opt.query ? 3 : 4),
          good: opt.good, state: opt.state
        }).then(function (r) {
          var accept = opt.accept == null ? (opt.query ? 0.3 : ACCEPT) : opt.accept;
          if (!r || !r.item || r.score < accept) return out;
          var url = CO.bigArt(r.item.artworkUrl600 || r.item.artworkUrl100);
          out.query = r.cand.term;
          out.score = r.score;
          out.title = out.title || r.item.trackName || '';
          out.artist = out.artist || r.item.artistName || '';
          out.album = r.item.collectionName || out.album || '';
          return CO.toDataUrl(url, MAX).then(function (d) {
            if (d) { out.cover = d; out.source = 'itunes'; }
            else if (url) { out.cover = url; out.source = 'itunes-url'; }
            return out;
          });
        });
      }
    }).catch(function (e) {
      out.error = String(e && e.message || e);
      return out;
    });
  };

  root.RHYTHM_COVER = CO;
})(typeof window !== 'undefined' ? window : this);
