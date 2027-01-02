"use strict";
/* 종이 한 장(D)의 수식과 줄 너비를 한글과 같게 — 편집 창(edit.js)과 보기 전용 칸(view.js)이 같이 씀 */
function fit(D) {
  const Q = [...D.querySelectorAll(".eq>math")].filter(x => !x.fit), z = D.getBoundingClientRect().width / D.offsetWidth || 1; Q.map(x => x.getBoundingClientRect()).forEach((b, i) => { const x = Q[i], p = x.parentElement; x.fit = 1; x.style.transform = `scale(${Math.min(1.25, parseFloat(p.style.width) * z / (b.width || 1), parseFloat(p.style.height) * z * 1.5 / (b.height || 1))})`; });
  const L = [...D.querySelectorAll(".ln[data-w]")].filter(x => !x.fit && !x.closest(".loose")), r = document.createRange(); if (!L.length) return;
  const k = D.getBoundingClientRect().width / D.offsetWidth || 1, W = L.map(x => { r.selectNodeContents(x); return r.getBoundingClientRect().width / k; });
  L.forEach((x, i) => { x.fit = 1; const n = x.textContent.length, d = (x.dataset.w - W[i]) / Math.max(1, n); if (n && Math.abs(d) > .005 && Math.abs(d) < 6) x.style.setProperty("--ls", (parseFloat(x.style.getPropertyValue("--ls")) || 0) + d + "px"); });
}
