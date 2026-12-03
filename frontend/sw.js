// Service worker: app shell + pinned runtime only, so the app opens offline once installed.
// It never caches user data: requests with a body, blob:/data: URLs and anything not listed are left alone.
// Model files are not cached here either: Transformers.js already keeps them in Cache Storage (veilguard-models-v1);
// a second copy would double ~4 GB.
// "make web" replaces BUILD with a hash of the files: the whole build is then cached at once and served from disk (pages open at
// once, files of two builds are never mixed), and a new deploy takes over at the next visit. "dev" always asks the network first.
const BUILD = "dev";
const SHELL = `veilguard-shell-${BUILD}`;
const RUNTIME_CACHE = "veilguard-runtime";  // survives a new build: the big runtime files are not downloaded again
const SHELL_FILES = ["./", "landing.css", "landing.js", "prefs.js", "prefs.css", "en.js", "settings.js", "login.html", "login.css", "login.js", "chat.html", "anonymize.html", "app.js", "dialogs.js", "style.css", "manifest.webmanifest",
  "icons/lucide.svg", "assets/favicon.ico", "assets/logo.webp", "assets/fonts/be-vietnam-pro.css", "assets/fonts/jetbrains-mono.css",
  "local/gateway.js", "local/worker.js", "local/pipeline.js", "local/ner.js", "local/pdf.js", "local/docs.js", "local/ocr.js", "local/ocr-pool.js", "local/ocr-worker.js", "local/export.js"];
const SCOPE = new URL(self.registration.scope);
const STATIC = new URL("assets/", SCOPE).href;  // fonts and images: cached as they are used
const SHELL_URLS = new Set(SHELL_FILES.map((f) => new URL(f, SCOPE).href));
// versions are pinned in the import URLs, so these never change: cache-first
const RUNTIME = [/^https:\/\/cdn\.jsdelivr\.net\/npm\/(@huggingface\/transformers|pdfjs-dist|onnxruntime-web|tesseract\.js-core)@[\w.-]+\//];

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
  // addresses without .html, as Pages does itself: old links and bookmarks would otherwise be answered here under the old address
  if (req.mode === "navigate" && url.href.startsWith(SCOPE.href) && url.pathname.endsWith(".html")) {
    url.pathname = url.pathname.replace(/(index)?\.html$/, "");
    return e.respondWith(Response.redirect(url.href, 308));
  }
  const key = req.mode === "navigate" ? pageKey(url) : url.search === "" ? url.href : null;
  if (key && (SHELL_URLS.has(key) || key.startsWith(STATIC))) e.respondWith(BUILD === "dev" ? networkFirst(req, key) : cacheFirst(req, key));
  else if (RUNTIME.some((rx) => rx.test(req.url))) e.respondWith(cacheFirst(req, req, RUNTIME_CACHE));
});

/** Pages are cached by file name: /chat is chat.html. */
function pageKey(url) {
  if (!url.href.startsWith(SCOPE.href)) return null;
  const name = url.pathname.slice(SCOPE.pathname.length);
  return new URL(name === "" || name === "index.html" ? "./" : /\.html$/.test(name) ? name : `${name}.html`, SCOPE).href;
}

/** App files: fresh from the network when online (deploys show up at once), cached copy when offline. */
async function networkFirst(req, key) {
  const cache = await caches.open(SHELL);
  try {
    const res = await fetch(req);
    if (res.ok) await cache.put(key, res.clone());
    return res;
  } catch {
    const hit = await cache.match(key);
    return hit ? plain(hit) : Response.error();
  }
}

/** Without its "redirected" flag: browsers refuse a redirected response for a page load. */
const plain = (res) => new Response(res.body, { headers: res.headers });

async function cacheFirst(req, key = req, name = SHELL) {
  const cache = await caches.open(name);
  const hit = await cache.match(key);
  if (hit) return hit.redirected ? plain(hit) : hit;
  const res = await fetch(req);
  if (res.ok) await cache.put(key, res.clone());
  return res;
}
