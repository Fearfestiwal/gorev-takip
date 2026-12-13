// Can Çerez 1978 - Service Worker
const CACHE_NAME = 'can-cerez-v39';
const ASSETS_TO_CACHE = [
  './index.html',
  './index.js',
  './yonetici.html',
  './yonetici.js',
  './personel.html',
  './personel.js',
  './manifest.json',
  './favicon.svg',
  './logo.svg',
  './icon-192.svg',
  './icon-512.svg',
  './icon-192.png',
  './icon-512.png'
];

self.addEventListener('install', (e) => {
  e.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      return cache.addAll(ASSETS_TO_CACHE);
    }).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys().then((keys) => {
      return Promise.all(
        keys.map((k) => {
          if (k !== CACHE_NAME) {
            console.log('[SW] Eski önbellek siliniyor:', k);
            return caches.delete(k);
          }
        })
      );
    }).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (e) => {
  const url = e.request.url;

  // Sadece http(s) isteklerini ele al
  if (!url.startsWith('http://') && !url.startsWith('https://')) {
    return;
  }

  let parsedUrl;
  try {
    parsedUrl = new URL(url);
  } catch (_) {
    return;
  }

  // 1. API veya harici bulut veritabanı istekleri daima doğrudan ağ üzerinden yapılsın
  if (parsedUrl.pathname.startsWith('/api/') ||
      url.includes('extendsclass.com') ||
      url.includes('supabase.co') ||
      url.includes('firebaseio.com') ||
      url.includes('firebasedatabase.app')) {
    e.respondWith(
      fetch(e.request).catch(() =>
        new Response(JSON.stringify({ error: 'offline' }), {
          status: 503,
          headers: { 'Content-Type': 'application/json; charset=utf-8' }
        })
      )
    );
    return;
  }

  // GET dışındaki veya farklı origin (harici CDN) isteklerini önbellekleme
  if (e.request.method !== 'GET' || parsedUrl.origin !== self.location.origin) {
    return;
  }

  // 2. HTML ve JS istekleri: DAİMA NETWORK-FIRST (kod/DOM uyumsuzluğunu önler)
  const accept = e.request.headers.get('accept') || '';
  const isHtml = e.request.mode === 'navigate' ||
                 parsedUrl.pathname === '/' ||
                 parsedUrl.pathname.endsWith('.html') ||
                 accept.includes('text/html');
  const isJs = parsedUrl.pathname.endsWith('.js');

  if (isHtml || isJs) {
    e.respondWith(
      fetch(e.request)
        .then((networkResponse) => {
          if (networkResponse && networkResponse.status === 200 && !networkResponse.redirected) {
            const copy = networkResponse.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(e.request, copy));
          }
          return networkResponse;
        })
        .catch(async () => {
          const cached = await caches.match(e.request, { ignoreSearch: true });
          if (cached) return cached;
          if (isHtml) {
            const indexFallback = await caches.match('./index.html');
            if (indexFallback) return indexFallback;
          }
          return new Response('Çevrimdışı: İstenen kaynak önbellekte bulunamadı.', {
            status: 503,
            headers: { 'Content-Type': 'text/plain; charset=utf-8' }
          });
        })
    );
    return;
  }

  // 3. Diğer aynı-origin statik dosyalar (logo, ikonlar, manifest vb.): Cache-first + arka plan güncelleme
  e.respondWith(
    caches.match(e.request, { ignoreSearch: true }).then((cachedResponse) => {
      if (cachedResponse) {
        fetch(e.request).then((networkResponse) => {
          if (networkResponse && networkResponse.status === 200 && !networkResponse.redirected) {
            caches.open(CACHE_NAME).then((cache) => cache.put(e.request, networkResponse));
          }
        }).catch(() => {});
        return cachedResponse;
      }
      return fetch(e.request)
        .then((networkResponse) => {
          if (networkResponse && networkResponse.status === 200 && !networkResponse.redirected) {
            const copy = networkResponse.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(e.request, copy));
          }
          return networkResponse;
        })
        .catch(() => new Response('Çevrimdışı', {
          status: 503,
          headers: { 'Content-Type': 'text/plain; charset=utf-8' }
        }));
    })
  );
});

// 4. Sistem Bildirim Tıklama Olayı (Web Push & Local Notification)
self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  event.waitUntil(
    clients.matchAll({ type: 'window', includeUncontrolled: true }).then((clientList) => {
      for (const client of clientList) {
        if ('focus' in client) {
          return client.focus();
        }
      }
      if (clients.openWindow) {
        return clients.openWindow('./index.html');
      }
    })
  );
});
