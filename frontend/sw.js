// Service worker: app shell + pinned runtime only, so the app opens offline once installed.
// It never caches user data: requests with a body, blob:/data: URLs and anything not listed are left alone.
// Model files are not cached here either: Transformers.js already keeps them in Cache Storage (veilguard-models-v1);
// a second copy would double ~4 GB.
const SHELL = "veilguard-shell-v1";
const SHELL_FILES = ["./", "index.html", "app.js", "style.css", "manifest.webmanifest", "icons/icon-192.png",
  "icons/icon-512.png", "assets/favicon.ico", "assets/logo.webp", "assets/hero.webp", "assets/step-1.webp",
  "assets/step-2.webp", "assets/step-3.webp", "local/gateway.js", "local/worker.js", "local/pipeline.js", "local/ner.js", "local/pdf.js"];
const SCOPE = new URL(self.registration.scope);
const SHELL_URLS = new Set(SHELL_FILES.map((f) => new URL(f, SCOPE).href));
// versions are pinned in the import URLs, so these never change: cache-first
const RUNTIME = [/^https:\/\/cdn\.jsdelivr\.net\/npm\/(@huggingface\/transformers|pdfjs-dist|onnxruntime-web)@[\w.-]+\//];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(SHELL).then((c) => c.addAll([...SHELL_URLS])).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k.startsWith("veilguard-shell-") && k !== SHELL).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;  // uploads/chat (server mode) and anything with a body: never touched
  const url = new URL(req.url);
  const key = url.origin === SCOPE.origin && url.search === "" ? url.href : null;
  if (key && SHELL_URLS.has(key)) e.respondWith(networkFirst(req));
  else if (url.origin === SCOPE.origin && req.mode === "navigate") e.respondWith(networkFirst(req, new URL("./", SCOPE).href));
  else if (RUNTIME.some((rx) => rx.test(req.url))) e.respondWith(cacheFirst(req));
});

/** App files: fresh from the network when online (deploys show up at once), cached copy when offline. */
async function networkFirst(req, fallback = null) {
  const cache = await caches.open(SHELL);
  try {
    const res = await fetch(req);
    if (res.ok && !fallback) await cache.put(req, res.clone());
    return res;
  } catch {
    return (await cache.match(fallback || req)) || Response.error();
  }
}

async function cacheFirst(req) {
  const cache = await caches.open(SHELL);
  const hit = await cache.match(req);
  if (hit) return hit;
  const res = await fetch(req);
  if (res.ok) await cache.put(req, res.clone());
  return res;
}
