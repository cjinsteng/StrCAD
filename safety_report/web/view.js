"use strict";
/* 장을 보기만 하는 칸 · 창.  종이는 편집 창과 같은 것을 파이썬(app.py view())이 만들어 주고, 여기서는 그리기만.  새로 보낸 파일이 오면 보던 자리 그대로 바꿈 */
{
const $ = i => document.getElementById(i), P = new URLSearchParams(location.search), Q = `id=${encodeURIComponent(P.get("id"))}`, cv = $("cv");
let S = null, key = "", busy = false, bad = 0;
const eye = new IntersectionObserver(L => { for (const x of L) if (x.isIntersecting) fit(x.target); }, { root: cv, rootMargin: "900px 0px" });
const make = h => { const d = document.createElement("div"); d.innerHTML = h; return d.firstElementChild || document.createElement("div"); };
function draw() {
  const W = S.paper, y = cv.scrollTop, no = (h, f) => (h || "").replace(/<span class="pgno"><\/span>/g, f.no); cv.replaceChildren(); $("css").textContent = S.css;
  S.pages.forEach((L, n) => {
    const f = S.info[n], D = make(`<div class="sheet"><div class="hd2">${no(S.sides[f.h], f)}</div><div class="bd"></div><div class="ft2">${no(S.sides[f.f], f)}</div></div>`), w = `left:${W.left}px;width:${W.w - W.left - W.right}px;top:`;
    D.style.cssText = `width:${W.w}px;height:${W.h}px;z-index:${9000 - n};--top:${W.top + W.header}px;--left:${W.left}px`; D.classList.toggle("ov", S.over.includes(n));
    [W.top, W.top + W.header, W.h - W.bottom - W.footer].forEach((t, i) => { D.children[i].style.cssText = w + t + "px"; });
    for (const i of L) { const x = make(S.html[i]), [m, t] = S.down[i]; x.dataset.b = i; x.style.marginTop = m + "px"; x.style.setProperty("--y", t + "px"); D.children[1].append(x); }
    cv.append(D);
  });
  cv.querySelectorAll("[contenteditable]").forEach(x => x.removeAttribute("contenteditable"));
  $("hs").hidden = !S.heads.length; $("hs").innerHTML = `<option value="">차례</option>` + S.heads.map(h => `<option value="${h.b}"></option>`).join(""); S.heads.forEach((h, i) => { $("hs").options[i + 1].textContent = "\u00a0\u00a0".repeat(h.lv) + `${h.t}  ${h.pg}`; });
  zoom(); cv.scrollTop = y; [...cv.children].forEach(D => eye.observe(D)); where();
}
function zoom() { const v = +$("zm").value; for (const D of cv.querySelectorAll(".sheet")) D.style.zoom = v ? v / 100 : Math.min(1.35, Math.max(.35, (cv.clientWidth - 30) / S.paper.w)); }
function where() { if (!S) return; const y = cv.getBoundingClientRect().top + cv.clientHeight / 2, n = [...cv.children].findIndex(D => D.getBoundingClientRect().bottom > y); $("no").textContent = `${n < 0 ? S.pages.length : n + 1} / ${S.pages.length}쪽`; }
async function load() {
  if (busy || document.hidden && S) return; busy = true;
  try {
    const r = await fetch(`/view/state?${Q}&key=${encodeURIComponent(key)}`), j = await r.json(); bad = 0;
    if (!r.ok || j.error) { if (!S) $("ld").textContent = j.error || "열지 못했습니다."; }
    else { $("nt").textContent = j.note; $("ti").textContent = P.get("view") ? "" : j.name; document.title = `StrCAD 보기 ${j.name}`; if (j.html) { S = j; key = j.key; draw(); } }
  } catch { if (++bad == 2) document.body.innerHTML = '<p style="margin:auto;text-align:center;font-size:16px">보고서를 닫았습니다. 이 창도 닫아 주세요.</p>'; }
  busy = false;
}
cv.addEventListener("scroll", where, { passive: true }); addEventListener("resize", () => { if (S) { zoom(); where(); } }); $("zm").addEventListener("change", () => { zoom(); where(); });
$("hs").addEventListener("change", e => { const x = cv.querySelector(`[data-b="${e.target.value}"]`); e.target.value = ""; if (x) cv.scrollTop += x.getBoundingClientRect().top - cv.getBoundingClientRect().top - 20; });
load(); setInterval(load, 7000);
}
