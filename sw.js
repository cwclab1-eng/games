/* 한판 게임즈 포털 — 홈 화면에 앱으로 설치할 수 있게 해 주는 서비스 워커.
   -----------------------------------------------------------------------------
   2026-12-11 (정석호 님 "게임포털 게임들이 하다 보면 엄청 느려지는데 로컬에 설치되어
   느려지는걸 방지") —
   · 그림·소리·글꼴 같은 '한 번 받으면 잘 안 바뀌는' 파일만 캐시한다.
     (첫 실행 뒤에는 20MB 가까운 배경 그림을 매번 다시 받지 않아 시작이 빠르다)
   · HTML·JS 는 캐시하지 않는다 — 게임을 고쳐 올리면 다음 접속에 바로 반영된다.
   · 받아 둔 파일은 '먼저 보여 주고 뒤에서 새로 받는다'(stale-while-revalidate).
     그래서 그림을 바꿔 올려도 두 번째 접속부터는 새 그림으로 바뀐다.
   · 인터넷이 끊기면 받아 둔 그림으로 화면이 그대로 뜬다. */
var CACHE = 'gz-static-2026-12-11';
var STATIC = /\.(?:jpe?g|png|webp|gif|svg|ico|bmp|woff2?|ttf|otf|eot|mp3|wav|m4a|ogg|oga|mp4|webm)(?:\?|$)/i;

self.addEventListener('install', function (e) { self.skipWaiting(); });

self.addEventListener('activate', function (e) {
  e.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.map(function (k) {
        /* 예전 판 캐시는 지운다(이 워커가 만든 것만) */
        if (k !== CACHE && k.indexOf('gz-static-') === 0) return caches.delete(k);
        return null;
      }));
    }).then(function () { return self.clients.claim(); })
  );
});

self.addEventListener('fetch', function (e) {
  var req = e.request;
  if (!req || req.method !== 'GET') return;
  var url;
  try { url = new URL(req.url); } catch (err) { return; }
  if (url.origin !== self.location.origin) return;
  if (!STATIC.test(url.pathname)) return;              /* HTML·JS·JSON 은 그대로 네트워크 */
  e.respondWith(
    caches.open(CACHE).then(function (c) {
      return c.match(req).then(function (hit) {
        var net = fetch(req).then(function (res) {
          if (res && res.ok && res.type !== 'opaque') { try { c.put(req, res.clone()); } catch (err) {} }
          return res;
        }).catch(function () { return hit; });
        return hit || net;                            /* 받아 둔 것이 있으면 바로 보여 준다 */
      });
    })
  );
});
