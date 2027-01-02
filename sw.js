// 태호의 생각노트 — Service Worker
// 홈 화면 앱 설치 조건을 채우고, 인터넷이 없어도 마지막 화면을 열어 준다.
// 화면(app.js / styles.css / index.html)을 고치면 CACHE 이름도 함께 바꿔 예전 화면이 남지 않게 한다.
var CACHE = 'taeho-note-v7.1';
var CACHE_PREFIX = 'taeho-note-';
// 영어 퀘스트(./english/)는 자체 서비스워커(scope: ./english/, taeho-english-v3)가 맡는다.
// 이 워커는 그 경로를 건드리지 않고, 캐시도 자기 것만 지운다.
var SCOPE_PATH = new URL(self.registration.scope).pathname;
var ENGLISH_PATH = SCOPE_PATH + 'english';
var ASSETS = [
  './', './index.html', './styles.css', './app.js', './manifest.json',
  './icon-192.png', './icon-512.png', './icon-maskable-512.png', './apple-touch-icon.png',
  './assets/favicon-64.png', './assets/taeho-avatar.svg',
  './assets/fonts/Pretendard-Regular.woff2', './assets/fonts/Pretendard-Medium.woff2',
  './assets/fonts/Pretendard-SemiBold.woff2', './assets/fonts/Pretendard-Bold.woff2',
  './assets/fonts/Pretendard-ExtraBold.woff2'
];

self.addEventListener('install', function (e) {
  self.skipWaiting();
  e.waitUntil(caches.open(CACHE).then(function (c) { return c.addAll(ASSETS); }).catch(function () {}));
});

self.addEventListener('activate', function (e) {
  e.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.map(function (k) { return (k === CACHE || k.indexOf(CACHE_PREFIX) !== 0) ? null : caches.delete(k); }));
    }).then(function () { return self.clients.claim(); })
  );
});

// 네트워크 우선 — 새로 배포한 화면이 바로 보이게. 끊기면 캐시로 대신한다.
// 다른 주소(Apps Script 웹앱) 요청은 건드리지 않는다.
self.addEventListener('fetch', function (e) {
  var req = e.request;
  if (req.method !== 'GET') return;
  var url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname === ENGLISH_PATH || url.pathname.indexOf(ENGLISH_PATH + '/') === 0) return;
  e.respondWith(
    fetch(req).then(function (res) {
      if (res && res.status === 200 && res.type === 'basic') {
        var copy = res.clone();
        caches.open(CACHE).then(function (c) { c.put(req, copy); }).catch(function () {});
      }
      return res;
    }).catch(function () {
      return caches.match(req).then(function (hit) {
        if (hit) return hit;
        if (req.mode === 'navigate') return caches.match('./index.html');
        return Response.error();
      });
    })
  );
});
