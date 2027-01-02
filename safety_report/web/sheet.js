"use strict";
/* 종이 한 장(D)의 수식과 줄 너비를 한글과 같게 — 편집 창(edit.js)과 보기 전용 칸(view.js)이 같이 씀 */
function fit(D) {
  const Q = [...D.querySelectorAll(".eq>math")].filter(x => !x.fit), z = D.getBoundingClientRect().width / D.offsetWidth || 1; Q.map(x => x.getBoundingClientRect()).forEach((b, i) => { const x = Q[i], p = x.parentElement; x.fit = 1; x.style.transform = `scale(${Math.min(1.25, parseFloat(p.style.width) * z / (b.width || 1), parseFloat(p.style.height) * z * 1.5 / (b.height || 1))})`; });
  const L = [...D.querySelectorAll(".ln[data-w]")].filter(x => !x.fit && !x.closest(".loose")), r = document.createRange(); if (!L.length) return;
  const k = D.getBoundingClientRect().width / D.offsetWidth || 1, W = L.map(x => { r.selectNodeContents(x); return r.getBoundingClientRect().width / k; });
  L.forEach((x, i) => { x.fit = 1; const n = x.textContent.length, d = (x.dataset.w - W[i]) / Math.max(1, n); if (n && Math.abs(d) > .005 && Math.abs(d) < 6) x.style.setProperty("--ls", (parseFloat(x.style.getPropertyValue("--ls")) || 0) + d + "px"); });
}
/* 보기만 하는 종이들을 cv 에 그림.  S = 파이썬 Edit.view(0) 이 준 것 — 보기 전용 칸(view.js)과 AI 미리 보기(trial.js) */
function sheets(cv, S) {
  const W = S.paper, no = (h, f) => (h || "").replace(/<span class="pgno"><\/span>/g, f.no), make = h => { const d = document.createElement("div"); d.innerHTML = h; return d.firstElementChild || document.createElement("div"); };
  cv.replaceChildren(...S.pages.map((L, n) => {
    const f = S.info[n], D = make(`<div class="sheet"><div class="hd2">${no(S.sides[f.h], f)}</div><div class="bd"></div><div class="ft2">${no(S.sides[f.f], f)}</div></div>`), w = `left:${W.left}px;width:${W.w - W.left - W.right}px;top:`;
    D.style.cssText = `width:${W.w}px;height:${W.h}px;z-index:${9000 - n};--top:${W.top + W.header}px;--left:${W.left}px`; D.classList.toggle("ov", S.over.includes(n));
    [W.top, W.top + W.header, W.h - W.bottom - W.footer].forEach((t, i) => { D.children[i].style.cssText = w + t + "px"; });
    for (const i of L) { const x = make(S.html[i]), [m, t] = S.down[i]; x.dataset.b = i; x.style.marginTop = m + "px"; x.style.setProperty("--y", t + "px"); D.children[1].append(x); }
    return D;
  }));
  cv.querySelectorAll("[contenteditable]").forEach(x => x.removeAttribute("contenteditable"));
}
/* v = 퍼센트, 0 이면 칸의 너비에 맞춤 */
function fitZoom(cv, S, v) { for (const D of cv.querySelectorAll(".sheet")) D.style.zoom = v ? v / 100 : Math.min(1.35, Math.max(.35, (cv.clientWidth - 30) / S.paper.w)); }
