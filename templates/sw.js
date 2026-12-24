const CACHE_NAME = "carnet-shell-v6";
const OFFLINE_URL = "/offline/";
const PATIENT_SHELL = "/offline/patient/";
const SHELL_PATHS = [OFFLINE_URL, PATIENT_SHELL];
const PATIENT_PATH_RE = /^\/patients\/\d+\/$/;

async function cacheOfflinePatientShell(cache) {
  try {
    const res = await fetch(PATIENT_SHELL, { credentials: "omit" });
    if (!res.ok) return;
    await cache.put(PATIENT_SHELL, res.clone());
    const text = await res.text();
    const urls = Array.from(text.matchAll(/(?:src|href)="(\/static\/[^"]+)"/g)).map((m) => m[1]);
    await Promise.all(urls.map((u) => cache.add(u).catch(() => {})));
  } catch (e) {}
}

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE_NAME);
    await cache.add(new Request(OFFLINE_URL, { credentials: "omit" }));
    await cacheOfflinePatientShell(cache);
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(
      keys.filter((k) => k.startsWith("carnet-shell-") && k !== CACHE_NAME).map((k) => caches.delete(k))
    )).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/admin/") || url.pathname.startsWith("/healthz/")) {
    return;
  }

  if (req.mode === "navigate") {
    event.respondWith(
      fetch(req).then((res) => {
        // Only installation-time anonymous shells are stored; never cache session HTML.
        return res;
      }).catch(() => caches.match(req).then((cached) => {
        if (cached && SHELL_PATHS.includes(url.pathname)) return cached;
        if (PATIENT_PATH_RE.test(url.pathname)) {
          return caches.match(PATIENT_SHELL).then((shell) => shell || caches.match(OFFLINE_URL));
        }
        return caches.match(OFFLINE_URL);
      }))
    );
    return;
  }

  event.respondWith(
    caches.match(req).then((cached) => {
      if (cached) return cached;
      return fetch(req).then((res) => {
        if (res && res.status === 200 && url.pathname.startsWith("/static/")) {
          const copy = res.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(req, copy));
        }
        return res;
      }).catch(() => cached);
    })
  );
});
