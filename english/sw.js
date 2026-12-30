// Taeho's English Quest — Week 01 Service Worker
// 홈 화면 앱 설치 조건을 채우고, 인터넷이 없어도 마지막 화면을 열어 준다.
// 화면(app.js / styles.css / index.html)을 고치면 CACHE 이름도 함께 바꿔 예전 화면이 남지 않게 한다.
var CACHE = 'taeho-english-v1';
var CACHE_PREFIX = 'taeho-english-';
var SCOPE_PATH = new URL(self.registration.scope).pathname;
var ASSETS = [
  './', './index.html', './styles.css', './data.js', './matcher.js', './app.js', './manifest.json',
  './icon-192.png', './icon-512.png', './icon-maskable-512.png', './apple-touch-icon.png',
  './assets/favicon-64.png',
  './assets/fonts/Nunito-VF.woff2', './assets/fonts/NotoSansKR-VF.woff2'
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
self.addEventListener('fetch', function (e) {
  var req = e.request;
  if (req.method !== 'GET') return;
  var url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.indexOf(SCOPE_PATH) !== 0) return;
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
