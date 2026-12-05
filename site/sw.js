/* Offline support: every file the page loads is kept in a cache, so AniMachine
 * opens without internet once it has been opened online. Online, the network
 * comes first (so updates show up at once); the cache is the fallback. */
const CACHE = 'animachine-v8';
const CORE = ['./', 'index.html', 'help.html', 'config.xml', 'favicon.svg', 'manifest.webmanifest',
  'gif.js', 'shim.js', 'cursor.js', 'updated.js', 'app.js', 'autosave.js', 'AniMachine.swf', 'AniMachine-classic.swf', 'AniMachine-retro.swf', 'AniMachine-beta.swf',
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
    try {
      const res = await fetch(req, { cache: 'no-cache' });
      if (res.ok && res.type === 'basic') c.put(key, res.clone());
      return res;
    } catch (err) {
      const hit = await c.match(key, { ignoreSearch: req.mode === 'navigate' });
      if (hit) return hit;
      throw err;
    }
  }));
});
