/* 한판 게임즈 포털 — 홈 화면에 앱으로 설치할 수 있게 해 주는 최소 서비스 워커.
   · 캐시하지 않는다(항상 네트워크). 그래서 게임을 고쳐 올리면 바로 반영된다.
   · 요청을 가로채지 않으므로(respondWith 없음) 동작은 예전과 똑같다. */
self.addEventListener('install', function (e) { self.skipWaiting(); });
self.addEventListener('activate', function (e) { self.clients.claim(); });
self.addEventListener('fetch', function (e) { /* 통과 — 캐시하지 않음 */ });
