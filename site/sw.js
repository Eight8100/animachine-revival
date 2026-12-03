/* Offline support: every file the page loads is kept in a cache, so AniMachine
 * opens without internet once it has been opened online. Cached files are
 * served at once and refreshed in the background (the next visit gets updates). */
const CACHE = 'animachine-v1';
const CORE = ['./', 'index.html', 'help.html', 'config.xml', 'favicon.svg', 'manifest.webmanifest',
  'gif.js', 'shim.js', 'cursor.js', 'updated.js', 'app.js', 'AniMachine.swf', 'AniMachine-classic.swf',
  'ruffle/ruffle.js'];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(CORE)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET' || new URL(req.url).origin !== location.origin) return;
  e.respondWith(caches.open(CACHE).then(async (c) => {
    const key = req.mode === 'navigate' ? 'index.html' : req;
    const hit = await c.match(key, { ignoreSearch: req.mode === 'navigate' });
    const fresh = fetch(req).then((res) => {
      if (res.ok && res.type === 'basic') c.put(key, res.clone());
      return res;
    }).catch(() => hit);
    return hit || fresh;
  }));
});
