// Cache only the shell. API responses, camera frames, files and credentials are never cached.
const CACHE = 'ad5x-shell-v1';
self.addEventListener('install', event => event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(['/icon.svg', '/manifest.webmanifest']))));
self.addEventListener('activate', event => event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))));
self.addEventListener('fetch', event => {
  if (event.request.method === 'GET' && ['/icon.svg', '/manifest.webmanifest'].includes(new URL(event.request.url).pathname)) {
    event.respondWith(caches.match(event.request).then(hit => hit || fetch(event.request)));
  }
});
