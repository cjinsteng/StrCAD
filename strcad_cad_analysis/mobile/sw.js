/* offline cache for the app shell (works when served over https, e.g. GitHub Pages) */
const CACHE = "strcad-survey-v130";
// (v2.95) 세 모듈(부재검토 · 기준확인 · 3D View) — 현장에서 인터넷 없이 열리도록 미리 캐시
const MODS = [
  "modules/code/app.js", "modules/code/data/catalog.json", "modules/code/data/eval/example2024.json", "modules/code/data/eval/guide-comm.json",
  "modules/code/data/eval/guide.json", "modules/code/data/eval/index.json", "modules/code/data/eval/retrofit2024.json", "modules/code/data/eval/school2021.json",
  "modules/code/data/history-EXCS.json", "modules/code/data/history-KCS.json", "modules/code/data/history-KDS.json", "modules/code/data/history-KRACS.json",
  "modules/code/data/history-KRCCS.json", "modules/code/data/history-KWCS.json", "modules/code/data/history-LHCS.json", "modules/code/data/history-NHCS.json",
  "modules/code/data/history-SMCS.json", "modules/code/data/legacy.json", "modules/code/index.html", "modules/code/js/data.js",
  "modules/code/js/db.js", "modules/code/js/diff.js", "modules/code/js/find.js", "modules/code/js/kcsc.js", "modules/code/js/marks.js",
  "modules/code/js/pdf.js", "modules/code/js/tables.js", "modules/code/style.css", "modules/review/app.js",
  "modules/review/calc_beam.js", "modules/review/calc_bstr.js", "modules/review/calc_col.js", "modules/review/calc_deep.js",
  "modules/review/calc_found.js", "modules/review/calc_plate.js", "modules/review/calc_slab.js", "modules/review/calc_slist.js",
  "modules/review/calc_span.js", "modules/review/calc_steel.js", "modules/review/calc_wall.js", "modules/review/index.html",
  "modules/review/report.js", "modules/review/rv.js", "modules/review/steel_data.js", "modules/review/style.css",
  "modules/review/t_beam.js", "modules/review/t_bstr.js", "modules/review/t_col.js", "modules/review/t_deep.js",
  "modules/review/t_found.js", "modules/review/t_slab.js", "modules/review/t_slist.js", "modules/review/t_steel.js",
  "modules/review/t_wall.js", "modules/view3d/app.js", "modules/view3d/index.html", "modules/view3d/mgt.js",
  "modules/view3d/style.css", "modules/view3d/vendor/three.min.js",
  "modules/_shared/team.css", "modules/_shared/team-ui.js", "modules/plan/index.html", "modules/plan/style.css", "modules/plan/app.js",
  "modules/insp/index.html", "modules/insp/style.css", "modules/insp/app.js", "modules/insp/act.js", "modules/insp/forms.js", "modules/insp/store.js", "modules/insp/photo.js", "modules/insp/out.js", "modules/insp/report.js", "modules/insp/claim.js"];
const FILES = ["./", "index.html", "manifest.webmanifest",
  "css/theme.css", "css/app.css", "css/design.css",
  "js/icons.js", "js/check.js", "js/app.js", "js/detail.js", "js/sketch.js", "js/pointops.js", "js/tree.js", "js/schedview.js", "js/prev.js", "js/mono.js", "js/devview.js", "js/tiltsettle.js", "js/newsheet.js", "js/collab.js", "js/fieldshare.js", "js/live.js", "js/account.js", "js/team.js", "js/morning.js", "js/home.js", "js/taskshare.js", "js/taskfile.js", "js/projects.js", "js/camera.js", "js/photoq.js", "js/leave.js", "modules/_shared/host.js", "modules/_shared/base.css", "vendor/tweetnacl/nacl-fast.min.js",
  "img/icon-192.png", "img/icon-512.png", "img/logo.png", "img/tilt_guide.png", "img/tilt_guide_hd.png",
  "vendor/sql-wasm.js", "vendor/sql-wasm.wasm", "vendor/pdfjs/pdf.min.js", "vendor/pdfjs/pdf.worker.min.js", ...MODS];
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
