const V = 'denba-v57';

self.addEventListener('install', e => {
  e.waitUntil((async () => {
    const c = await caches.open(V);
    const shell = await fetch(new Request('/', { cache: 'reload' }));
    if (!shell.ok) throw new Error('/ ' + shell.status);   // keep the old worker rather than cache an error page
    const html = await shell.clone().text();
    await c.put('/', shell);
    const versioned = [...new Set(html.match(/\/static\/[^"'()\s]+\?v=[^"'()\s]+/g) || [])];
    const urls = [...versioned, '/static/manifest.json'];
    await Promise.all(urls.map(u => fetch(new Request(u, { cache: 'reload' })).then(r => {
      if (!r.ok) throw new Error(u + ' ' + r.status);
      return c.put(u, r);
    })));
  })().then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys().then(keys => Promise.all(keys.filter(k => k !== V).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

async function cacheVersionedAsset(req, url) {
  const c = await caches.open(V);
  const hit = await c.match(req);
  if (hit) return hit;
  const r = await fetch(req);
  if (r.ok && !r.redirected) {
    await c.put(req, r.clone());
    // prune older ?v= entries for the same static path
    const keys = await c.keys();
    await Promise.all(keys.map(k => {
      const ku = new URL(k.url);
      if (ku.pathname === url.pathname && ku.search !== url.search) return c.delete(k);
    }));
  }
  return r;
}

function staleWhileRevalidateShell(e) {
  e.respondWith((async () => {
    const c = await caches.open(V);
    const cached = await c.match('/');
    const network = fetch(e.request).then(r => {
      // an error page or a redirect must not become the offline copy
      if (r.ok && !r.redirected) return c.put('/', r.clone()).then(() => r);
      return r;
    });
    if (cached) {
      e.waitUntil(network.catch(() => {}));
      return cached;
    }
    return network.catch(() => caches.match('/'));
  })());
}

self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== self.location.origin || url.pathname.startsWith('/api')) return;
  if (url.pathname.startsWith('/static/') && url.searchParams.has('v')) {
    e.respondWith(cacheVersionedAsset(e.request, url));
    return;
  }
  if (url.pathname === '/') {
    staleWhileRevalidateShell(e);
    return;
  }
  e.respondWith(
    fetch(e.request).then(r => {
      if (r.ok && !r.redirected) {
        const copy = r.clone();
        caches.open(V).then(c => c.put(e.request, copy));
      }
      return r;
    }).catch(() => caches.match(e.request, { ignoreSearch: true }))
  );
});
