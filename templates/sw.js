const CACHE_NAME = "carnet-shell-v9";
const OFFLINE_URL = "/offline/";
const PATIENT_SHELL = "/offline/patient/";
const SHELL_PATHS = [OFFLINE_URL, PATIENT_SHELL];
const PATIENT_PATH_RE = /^\/patients\/\d+\/$/;

// Cache each anonymous shell and its same-origin static dependencies as a unit.
async function cacheShell(cache, path) {
  // Same-origin credentials let the staging HTTP Basic gateway authorize assets.
  // The dedicated views return only generic HTML; reject redirects and other pages.
  const res = await fetch(path, { credentials: "same-origin", cache: "no-store" });
  if (!res.ok || res.redirected || res.headers.get("X-Carnet-Offline-Shell") !== "generic" ||
      !res.headers.get("Content-Type")?.includes("text/html")) {
    throw new Error("Offline shell unavailable");
  }
  const html = await res.clone().text();
  const urls = Array.from(html.matchAll(/(?:src|href)="(\/static\/[^"]+)"/g)).map((m) => m[1]);
  await Promise.all(urls.map(async (url) => {
    const asset = await fetch(url, { credentials: "same-origin" });
    const contentType = asset.headers.get("Content-Type") || "";
    if (!asset.ok || asset.redirected || !/^(text\/css|text\/javascript|application\/javascript)(?:;|$)/i.test(contentType)) {
      throw new Error("Offline shell asset unavailable");
    }
    await cache.put(url, asset);
  }));
  await cache.put(path, res);
}

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE_NAME);
    // A failed asset fetch must not replace a previously usable offline shell.
    await Promise.all(SHELL_PATHS.map((path) => cacheShell(cache, path)));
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
