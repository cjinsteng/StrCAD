"use strict";
/* PDF 보기 창.  쪽마다 종이(.sheet) 하나, 그림은 가까이 왔을 때 파이썬(pdf.py)이 그려 줌 */
{
const $ = i => document.getElementById(i), K = new URLSearchParams(location.search).get("id"), RO = new URLSearchParams(location.search).get("view"), Q = `id=${encodeURIComponent(K)}` + (RO ? "&view=1" : ""), cv = $("cv");
const post = q => fetch("/api/do", { method: "POST", headers: { "X-Strcad": "1" }, body: JSON.stringify({ ...q, id: K }) }).then(async r => { const j = await r.json().catch(() => ({})); if (!r.ok || j.error) throw Error(j.error || "StrCAD 와 연결이 끊어졌습니다."); });
let tmr; const say = t => { $("say").textContent = t; $("say").className = "on"; clearTimeout(tmr); tmr = setTimeout(() => $("say").className = "", 4000); };
let P = [], Z = 1;
const draw = D => { const z = Math.min(4, Math.ceil(Z * devicePixelRatio * 2) / 2), i = D.firstElementChild; if (+i.dataset.z >= z) return; i.dataset.z = z; i.src = `/pdf/page?${Q}&n=${D.dataset.n}&z=${z}`; };
const eye = new IntersectionObserver(L => { for (const x of L) { x.target.near = x.isIntersecting; if (x.isIntersecting) draw(x.target); } }, { root: cv, rootMargin: "1200px 0px" });
function zoom() { const v = +$("zm").value, w = Math.max(...P.map(p => p[0])); Z = v ? v / 100 : Math.min(2, (cv.clientWidth - 30) / w); [...cv.children].forEach((D, i) => { D.style.width = P[i][0] * Z + "px"; D.style.height = P[i][1] * Z + "px"; if (D.near) draw(D); }); }
const where = () => { const y = cv.getBoundingClientRect().top + cv.clientHeight / 2, n = [...cv.children].findIndex(D => D.getBoundingClientRect().bottom > y); $("no").textContent = `${n < 0 ? P.length : n + 1} / ${P.length}쪽`; };
(async () => {
  const r = await fetch(`/pdf/info?${Q}`), j = await r.json(); if (j.error) return void (cv.innerHTML = "", say(j.error));
  P = j.pages; if (!RO) { $("ti").textContent = j.name; $("ts").textContent = `${j.building} · ${j.task}`; $("stt").value = j.state; } document.title = `StrCAD ${j.name}`;
  P.forEach((p, n) => { const D = document.createElement("div"); D.className = "sheet pdf"; D.dataset.n = n; D.innerHTML = `<img alt="${n + 1}쪽">`; cv.append(D); });
  zoom(); [...cv.children].forEach(D => eye.observe(D)); where();
})();
cv.addEventListener("scroll", where, { passive: true }); addEventListener("resize", () => { zoom(); where(); }); $("zm").addEventListener("change", () => { zoom(); where(); });
$("op")?.addEventListener("click", () => post({ op: "open" }).then(() => say("PDF 프로그램에서 엽니다."), e => say(e.message)));
setInterval(() => fetch(RO ? "/api/ping" : `/ed/here?${Q}`).catch(() => { document.body.innerHTML = '<p style="margin:auto;text-align:center;font-size:16px">보고서를 닫았습니다. 이 창도 닫아 주세요.</p>'; }), 4000);
if (RO) { document.querySelector("header").remove(); $("stt").remove(); document.querySelector(".st small").textContent = ""; } else addEventListener("pagehide", () => fetch(`/ed/gone?${Q}`, { method: "POST", headers: { "X-Strcad": "1" }, keepalive: true }));
$("stt")?.addEventListener("change", e => post({ op: "state", v: e.target.value }).catch(x => say(x.message)));
}
