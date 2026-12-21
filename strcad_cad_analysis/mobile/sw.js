/* offline cache for the app shell (works when served over https, e.g. GitHub Pages) */
const CACHE = "strcad-survey-v94";
const FILES = ["./", "index.html", "manifest.webmanifest",
  "css/theme.css", "css/app.css", "css/design.css",
  "js/icons.js", "js/check.js", "js/app.js", "js/detail.js", "js/sketch.js", "js/tree.js", "js/schedview.js", "js/prev.js", "js/devview.js", "js/newsheet.js", "js/collab.js", "js/fieldshare.js", "js/live.js", "js/account.js", "js/home.js", "js/projects.js", "js/camera.js", "modules/_shared/host.js", "modules/_shared/base.css", "vendor/tweetnacl/nacl-fast.min.js",
  "img/icon-192.png", "img/icon-512.png", "img/logo.png",
  "vendor/sql-wasm.js", "vendor/sql-wasm.wasm", "vendor/pdfjs/pdf.min.js", "vendor/pdfjs/pdf.worker.min.js"];
self.addEventListener("install", (e) => e.waitUntil(caches.open(CACHE).then((c) => c.addAll(FILES)).then(() => self.skipWaiting())));
self.addEventListener("activate", (e) => e.waitUntil(caches.keys().then((ks) =>
  Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url);
  if (u.pathname.includes("/api/") || e.request.method !== "GET") return;      // PC sync calls go to the network
  e.respondWith(caches.match(e.request).then((r) => r || fetch(e.request).then((resp) => {
    if (resp.ok && u.origin === location.origin) { const cp = resp.clone(); caches.open(CACHE).then((c) => c.put(e.request, cp)); }
    return resp;
  })));
});
