"use strict";
/* 왼쪽 칸(.da), 나란히 보는 칸(.vw. 안전진단만), AI 칸(.ai)의 너비를 경계를 끌어 바꾸기 — 정기점검 보고서와 안전진단 장 편집 창이 같이 씀
   splits(이름, 바뀐 뒤에 부를 것)      두 번 누르면 처음 너비로.  너비는 쿠키에 기억 (포트가 켤 때마다 바뀌어 localStorage 는 남지 않음)
   고칠 곳: 가장 좁은 너비 = LOW, 가운데 종이에 남길 너비 = ROOM.  처음 너비는 edit.css 의 --wl · --wv · --wa */
function splits(id, after) {
  const mn = document.getElementById("mn"), LOW = { l: 170, v: 300, a: 280 }, ROOM = 380, KEY = "strcad_w_" + id, G = {};
  const P = { l: mn.querySelector(".da"), v: mn.querySelector(".vw"), a: mn.querySelector(".ai") }, KS = Object.keys(P).filter(k => P[k]), seen = e => e.offsetWidth > 0;
  const W = Object.fromEntries((document.cookie.split("; ").find(x => x.startsWith(KEY + "="))?.split("=")[1] || "").split(".").map(x => [x[0], +x.slice(1)]).filter(([k, v]) => LOW[k] && v > 0));
  const save = () => { document.cookie = `${KEY}=${Object.entries(W).map(([k, v]) => k + v).join(".")};path=/;max-age=${Object.keys(W).length ? 31536000 : 0};SameSite=Strict`; };
  /* 21 = 바깥 여백 둘과 이 칸 옆의 틈.  이 창에서 k 칸이 가질 수 있는 가장 넓은 너비 */
  const most = k => { let n = mn.clientWidth - ROOM - 21; for (const e of mn.querySelectorAll(":scope>.pn")) if (seen(e) && e != P[k] && !e.classList.contains("re")) n -= e.offsetWidth + 7; return Math.max(LOW[k], n); };
  function show() {
    for (const k of KS) { mn.style.removeProperty("--w" + k); if (W[k] && seen(P[k])) mn.style.setProperty("--w" + k, Math.round(Math.max(LOW[k], Math.min(W[k], most(k)))) + "px"); }
    for (const k of KS) { const e = P[k], g = G[k]; g.hidden = !seen(e); if (g.hidden) continue; g.style.left = (k == "l" ? e.offsetLeft + e.offsetWidth : e.offsetLeft - 7) + "px"; g.setAttribute("aria-valuenow", e.offsetWidth); }
    after();
  }
  const set = (k, v) => { W[k] = Math.round(Math.max(LOW[k], Math.min(v, most(k)))); show(); };
  for (const k of KS) {
    const g = G[k] = document.createElement("div"); g.className = "grip"; g.tabIndex = 0; g.title = "끌어서 너비를 바꿉니다. 두 번 누르면 처음 너비로";
    for (const [n, v] of [["role", "separator"], ["aria-orientation", "vertical"], ["aria-label", { l: "왼쪽 칸 너비", v: "나란히 보는 칸 너비", a: "AI 칸 너비" }[k]], ["aria-valuemin", LOW[k]]]) g.setAttribute(n, v);
    const s = k == "l" ? 1 : -1; let x0 = 0, w0 = 0, on = false, x = 0, wait = 0;
    g.addEventListener("pointerdown", e => { if (e.button) return; e.preventDefault(); g.setPointerCapture(e.pointerId); x = x0 = e.clientX; w0 = P[k].offsetWidth; on = true; g.classList.add("on"); });
    g.addEventListener("pointermove", e => { if (!on) return; x = e.clientX; wait ||= requestAnimationFrame(() => { wait = 0; if (on && x != x0) set(k, w0 + s * (x - x0)); }); });
    const end = () => { if (!on) return; if (x != x0) set(k, w0 + s * (x - x0)); on = false; g.classList.remove("on"); save(); };
    g.addEventListener("pointerup", end); g.addEventListener("pointercancel", end);
    g.addEventListener("dblclick", () => { delete W[k]; show(); save(); });
    g.addEventListener("keydown", e => { const d = { ArrowLeft: -20, ArrowRight: 20 }[e.key]; if (d) { e.preventDefault(); e.stopPropagation(); set(k, P[k].offsetWidth + s * d); save(); } });
    mn.append(g);
  }
  addEventListener("resize", show); new MutationObserver(show).observe(mn, { attributes: true, attributeFilter: ["class"] }); show();
}
