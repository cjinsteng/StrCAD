"use strict";
/* 장 편집 창.  고치기와 쪽 나누기는 파이썬(edit.py · desk.py)이 하고, 여기서는 그리고 고친 것을 보냄
   고치기: act({op: …}) → /ed/do → 바뀐 문단만 받아 take()      종이: paper()   왼쪽: left()   메뉴: TL · A      AI: 정기점검과 같은 ai.js
   글: <div class="e" data-p="문단"> 안에 줄마다 <span class="ln">, 그 안에 <span data-c="글자 모양">글</span> 과 <span data-o="몇 번째">(탭 · 그림 · 수식)</span>.  read(칸) → [[글, 모양] | {o}]
   줄: 어디서 끊기고 어디에 놓이는지는 파이썬이 정함. 치고 있는 문단만 .loose 로 두어 브라우저가 흘리고, 멈추면 새 줄로 바꿈.  fit() = 줄마다 글의 너비를 한글과 같게 (sheet.js) */
{
const $ = i => document.getElementById(i), E = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const K = new URLSearchParams(location.search).get("id"), Q = `id=${encodeURIComponent(K)}`, V = { lt: "toc", mn: "fmt", ai: false, a: "", b: "" };
let S = null, busy = 0, rev = 0, gen = 0;
const H = new Map(), DOM = [];                                    // 문단 번호 → 화면의 것 · 쪽마다 종이
const cv = $("cv"), img = f => `/ed/img?${Q}&f=${encodeURIComponent(f)}`;
let tmr; const say = (t, ms = 3200) => { $("say").textContent = t; $("say").className = "on"; clearTimeout(tmr); tmr = setTimeout(() => $("say").className = "", Math.max(ms, t.length * 90)); };
const HAD = new WeakMap(), inner = (e, h) => { if (HAD.get(e) != h) { const y = e.scrollTop; e.innerHTML = h; HAD.set(e, h); e.scrollTop = y; } };

/* ------------------------------------------------ 서버와 주고받기 (차례대로) */
let chain = Promise.resolve(), wait = null, comp = false;         // 한글을 조합하는 동안(comp)에는 그리지 않고 wait 에 둠
const post = (url, body, raw) => fetch(url, { method: "POST", headers: { "X-Strcad": "1" }, body: raw ? body : JSON.stringify(body) });
const GONE = "StrCAD 와 연결이 끊어졌습니다. 이 창을 닫고 보고서를 다시 열어 주세요.";
async function answer(r) { let j = {}; try { j = await r.json(); } catch { /* 글이 아닌 답 */ } if (r.ok && !j.error) return j; throw new Error(j.error || GONE); }
function queue(fn) {
  busy++; saved();
  const p = chain.then(fn).catch(e => { const t = e instanceof TypeError ? GONE : e.message; say(t, 6000); if ($("ld") && !S) $("ld").textContent = t; return null; }).finally(() => { busy--; if (!busy && wait && !comp) render(true); saved(); });
  chain = p; return p;
}
/* keep = 화면에서 고친 그대로 두고 그 문단은 다시 그리지 않음 */
const act = (q, keep) => { if (!keep) commit(); return queue(async () => { const s = await answer(await post(`/ed/do?${Q}`, { ...q, rev })); take(s, keep); if (s.got?.say) say(s.got.say); return s; }); };
const saved = () => { $("sv").textContent = busy ? "저장하는 중" : !S ? "" : S.err ? "저장되지 않음" : S.mine == "edit" ? `이 PC에 저장됨 ${S.saved.slice(11)}. 아직 보내지 않았습니다` : "보낸 파일과 같습니다"; if (S) $("sd").disabled = S.mine != "edit"; };

/* ------------------------------------------------ 글 읽기 · 커서 */
const NOED = c => c.dataset?.o != null;
function read(el) {
  const R = [], c0 = el.dataset.c; let c1 = "";
  const add = (t, c) => { if (!t) return; const p = R[R.length - 1]; Array.isArray(p) && p[1] == c ? p[0] += t : R.push([t, c]); };
  (function walk(n, c) {
    for (const x of n.childNodes) {
      if (x.nodeType == 3) { add(x.data.replace(/\u200b/g, ""), c || c1 || c0); if (c) c1 = c; }
      else if (x.nodeName == "BR") add("\n", c || c1 || c0);
      else if (NOED(x)) R.push({ o: +x.dataset.o });
      else walk(x, x.dataset?.c || c);
    }
  })(el, "");
  const e = R[R.length - 1]; if (Array.isArray(e) && e[0].endsWith("\n") && el.lastChild && (function f(n) { return n.nodeName == "BR" || n.lastChild && !NOED(n) && f(n.lastChild); })(el)) { e[0] = e[0].slice(0, -1); if (!e[0]) R.pop(); }   // 맨 끝의 <br> 은 자리만 잡는 것
  return R;
}
const size = R => R.reduce((n, r) => n + (Array.isArray(r) ? r[0].length : 1), 0);
const cut = (R, a, b) => { const L = []; let n = 0; for (const r of R) { const w = Array.isArray(r) ? r[0].length : 1, i = Math.max(0, a - n), j = Math.min(w, b - n); if (i < j) L.push(Array.isArray(r) ? [r[0].slice(i, j), r[1]] : r); n += w; } return L; };
const cur = () => { const a = document.activeElement; return a?.classList?.contains("e") ? a : null; };
function where(el) {
  const s = getSelection(); if (!s.rangeCount || !el.contains(s.anchorNode)) return null; const r = s.getRangeAt(0);
  const n = (c, k) => { let t = 0, end = false; (function w(x) { if (end) return; if (x == c && x.nodeType == 3) { t += x.data.slice(0, k).replace(/\u200b/g, "").length; end = true; return; } if (x.nodeType == 3) { t += x.data.replace(/\u200b/g, "").length; return; } const L = [...x.childNodes]; for (let i = 0; i <= L.length; i++) { if (x == c && i == k) { end = true; return; } if (i == L.length) return; const y = L[i]; if (y.nodeName == "BR" || y.nodeType == 1 && NOED(y)) { if (y.contains(c)) { end = true; return; } t++; } else w(y); if (end) return; } })(el); return t; };
  return [n(r.startContainer, r.startOffset), n(r.endContainer, r.endOffset)];
}
function place(el, a, b = a) {
  const spot = k => { let t = 0, f = null; (function w(n) { [...n.childNodes].forEach((c, i) => { if (f) return; if (c.nodeType == 3) { if (k <= t + c.data.length) f = [c, k - t]; t += c.data.length; } else if (c.nodeName == "BR" || c.nodeType == 1 && NOED(c)) { if (k <= t) f = [n, i]; t++; } else w(c); }); })(el); return f || [el, el.childNodes.length]; };
  el.focus({ preventScroll: true }); const r = document.createRange(); r.setStart(...spot(a)); r.setEnd(...spot(b)); const s = getSelection(); s.removeAllRanges(); s.addRange(r);
}
const byP = p => cv.querySelector(`.e[data-p="${CSS.escape(p)}"]`), make = h => { const d = document.createElement("div"); d.innerHTML = h; return d.firstElementChild || document.createElement("div"); };

/* ------------------------------------------------ 종이 그리기 */
/* 치고 있는 칸(el)은 그대로 두고 나머지를 새것과 같게 */
let mate = null;                                                  // 새것 가운데 el 의 짝
function morph(a, b, el) {
  if (a.nodeType != 1 || a.nodeName != b.nodeName) return a.replaceWith(b.cloneNode(true));
  for (const x of [...a.attributes]) if (!b.hasAttribute(x.name)) a.removeAttribute(x.name);
  for (const x of b.attributes) if (a.getAttribute(x.name) != x.value) a.setAttribute(x.name, x.value);
  if (a == el) { mate = b; return; }
  if (!a.contains(el)) { if (a.innerHTML != b.innerHTML) a.innerHTML = b.innerHTML; return; }
  const A = [...a.childNodes], B = [...b.childNodes];
  A.slice(B.length).forEach(x => x.contains(el) || x.remove()); B.forEach((x, i) => A[i] ? A[i] == el || A[i].contains(el) || A[i].nodeType == 1 ? morph(A[i], x, el) : A[i].replaceWith(x.cloneNode(true)) : a.append(x.cloneNode(true)));
}
function paper(keep) {
  const el = cur(), pos = el && where(el), id = el?.dataset.p, seen = last && !last.isConnected ? last.dataset.p : null, live = el && (dirty == el || comp);
  for (const [i, h] of Object.entries(S.html)) {
    const old = H.get(+i), nu = make(h); nu.dataset.b = i;
    if (old && keep && el && old.contains(el)) {
      mate = null; morph(old, nu, el);
      if (live) el.classList.add("loose"); else if (mate) { el.innerHTML = mate.innerHTML; place(el, ...pos); }
      continue;
    }
    if (old?.isConnected) old.replaceWith(nu); H.set(+i, nu);
  }
  const P = S.paper, all = new Set(S.pages.flat());
  S.pages.forEach((L, n) => {
    let D = DOM[n]; const f = S.info[n];
    if (!D) {
      D = DOM[n] = make(`<div class="sheet" data-n="${n}"><div class="hd2"></div><div class="bd"></div><div class="ft2"></div></div>`); cv.append(D); eye.observe(D);
      D.style.cssText = `width:${P.w}px;height:${P.h}px;z-index:${9000 - n};--top:${P.top + P.header}px;--left:${P.left}px`; const w = `left:${P.left}px;width:${P.w - P.left - P.right}px;top:`;
      D.children[0].style.cssText = w + P.top + "px"; D.children[1].style.cssText = w + (P.top + P.header) + "px"; D.children[2].style.cssText = w + (P.h - P.bottom - P.footer) + "px";
    }
    const [hd, bd, ft] = D.children, no = h => (h || "").replace(/<span class="pgno"><\/span>/g, f.no); inner(hd, no(S.sides[f.h])); inner(ft, no(S.sides[f.f])); D.classList.toggle("ov", S.over.includes(n));
    let at = null; for (const i of L) { const x = H.get(i); if (!x) continue; const nx = at ? at.nextSibling : bd.firstChild; if (nx != x) bd.insertBefore(x, nx); at = x; const [m, y] = S.down[i]; x.style.marginTop = m + "px"; x.style.setProperty("--y", y + "px"); }
    while (at ? at.nextSibling : bd.firstChild) { const x = at ? at.nextSibling : bd.firstChild; x.remove(); }
  });
  DOM.splice(S.pages.length).forEach(D => { eye.unobserve(D); NEAR.delete(D); D.remove(); });
  for (const i of [...H.keys()]) if (!all.has(i)) { H.get(i).remove(); H.delete(i); }
  if (id && document.activeElement != el) { const x = el.isConnected ? el : byP(id); if (x) { place(x, ...(pos || [0])); last = x; } }
  if (last && !last.isConnected) last = byP(seen || last.dataset.p) || last;
  mark2(); if (V.z) cv.querySelector(`svg[data-z="${CSS.escape(V.z)}"]`)?.classList.add("on");
  NEAR.forEach(fit);
}
/* 수식을 한글이 잡아 둔 네모에 맞추고, 줄마다 글의 너비를 한글이 잰 너비(data-w)에 맞춤: 글꼴이 조금 다르거나 굵은 글자여도 줄의 시작과 끝이 같게.  화면에 가까운 종이만 */
const NEAR = new Set(), eye = new IntersectionObserver(L => { for (const x of L) if (x.isIntersecting) { NEAR.add(x.target); fit(x.target); } else NEAR.delete(x.target); }, { root: cv, rootMargin: "900px 0px" });
document.fonts?.addEventListener?.("loadingdone", () => { cv.querySelectorAll(".ln").forEach(x => x.fit = 0); NEAR.forEach(fit); });
/* 치기 시작: 이 문단은 멈출 때까지 브라우저가 흘림.  표의 칸이면 넘치는 만큼 칸과 아래 줄들을 늘림 */
function loosen(el) {
  el.classList.add("loose");
  for (let td = el.closest("td"); td; td = td.closest("table").parentElement.closest("td")) {
    const d = td.scrollHeight - td.clientHeight, T = td.closest("table"), v = (x, k) => parseFloat(x.style[k]) || 0, low = v(td, "top") + v(td, "height"); if (d < 2) return;
    for (const x of T.querySelectorAll(":scope>tbody>tr>td")) if (v(x, "top") >= low - .5) x.style.top = v(x, "top") + d + "px"; else if (v(x, "top") + v(x, "height") >= low - .5) x.style.height = v(x, "height") + d + "px";
    T.style.height = v(T, "height") + d + "px"; T.classList.add("raw"); const b = T.closest(".bl,.ob,.fl"); if (b) b.style.height = v(b, "height") + d + "px";
  }
}
function take(s, keep) {
  if (s.gen != gen && gen) { gen = 0; H.clear(); DOM.splice(0).forEach(D => D.remove()); return load(); }      // 파일을 새로 읽었음
  const had = S?.paper, nf = S?.nofont; if (wait) s.html = { ...wait.html, ...s.html }; S = s; S.paper ??= had; S.nofont ??= nf; gen = s.gen; rev = s.rev;
  if (s.css != null) $("css").textContent = s.css;
  if (comp || keep && busy > 1) wait = s; else render(keep);       // 뒤에 보낼 것이 남았으면 그 답까지 받고 그림 (빨리 칠 때 아직 번호가 없는 문단이 지워지지 않게)
}
function render(keep) { wait = null; const n = DOM.length; paper(keep); S.html = {}; if (DOM.length != n) zoom(); ui(); }
const load = () => queue(async () => { rev = 0; const s = await answer(await fetch(`/ed/state?${Q}&rev=0`)); $("ld")?.remove(); take(s); news(s.news); });

/* ------------------------------------------------ 종이에서 고치기 */
const WAIT = 450;                                                 // 치다가 이만큼(ms) 멈추면 보내고 줄과 쪽을 다시 놓음
let dirty = null, tm = null, turn = 0, last = null;               // last = 마지막에 누른 글 칸 (단추를 눌러도 기억)
const renum = el => { let n = 0; for (const x of el.querySelectorAll("[data-o]")) if (!x.parentElement.closest("[data-o]")) x.dataset.o = n++; };
function commit() {
  clearTimeout(tm); const el = dirty; if (!el) return null; dirty = null;
  const R = read(el), c = turn; renum(el);
  return act({ op: "text", get p() { return el.dataset.p; }, paras: [R], c: `t${c}`, keep: 1 }, true).then(s => { if (!s) load(); return s; });
}
/* 그 자리에서 문단 나누기 (Enter · 여러 줄 붙이기) */
function divide(el, mid) {
  dirty = null; clearTimeout(tm); const R = read(el), [a, b] = where(el) || [size(R), size(R)], n = size(R), L = [cut(R, 0, a), ...mid, cut(R, b, n)];
  if (mid.length) { const f = L.shift(); L[0] = [...f, ...L[0]]; const e = L.pop(), k = size(L[L.length - 1]); L[L.length - 1] = [...L[L.length - 1], ...e]; turn++; return act({ op: "text", p: el.dataset.p, paras: L }).then(s => { const x = s?.got?.focus && byP(s.got.focus); if (x) place(x, k); }); }
  const nu = el.cloneNode(true), r = document.createRange(), s = getSelection(), g = s.getRangeAt(0); g.deleteContents();
  const old = [...el.childNodes]; r.selectNodeContents(el); r.setStart(g.startContainer, g.startOffset); const tail = r.extractContents(); nu.replaceChildren(tail); nu.dataset.p = "new"; el.after(nu); void old; loosen(el); loosen(nu);
  if (!nu.textContent && !nu.querySelector("[data-o]")) nu.textContent = ""; renum(el); renum(nu); turn++; last = nu; place(nu, 0);
  const host = el.closest("[data-b]"), top = host == el;
  return queue(async () => {
    const s = await answer(await post(`/ed/do?${Q}`, { op: "text", p: el.dataset.p, paras: L, rev })); nu.dataset.p = s.got?.focus || el.dataset.p;
    if (top && s.got) { const i = s.got.focus.split("/")[0]; nu.dataset.b = i; H.set(+i, nu); }
    take(s, true);
  }).then(() => { if (nu.dataset.p == "new") { nu.remove(); load(); } });
}
cv.addEventListener("input", e => { const el = e.target.closest(".e"); if (!el) return; loosen(el); if (dirty && dirty != el) commit(); dirty = el; clearTimeout(tm); tm = setTimeout(() => { if (!comp) commit(); }, WAIT); });
cv.addEventListener("compositionstart", () => comp = true);
cv.addEventListener("compositionend", () => { comp = false; if (wait) render(true); if (dirty) { clearTimeout(tm); tm = setTimeout(() => { if (!comp) commit(); }, WAIT); } });
cv.addEventListener("focusin", e => { const el = e.target.closest(".e"); if (!el || el == last) return; turn++; last = el; const k = el.closest("td") ? (V.mn == "fmt" || V.mn == "ins" ? V.mn : "tbl") : V.mn == "tbl" || V.mn == "pic" ? "fmt" : V.mn; if (k != V.mn) { V.mn = k; ribbon(); } });
cv.addEventListener("focusout", () => { comp = false; commit(); });
cv.addEventListener("paste", e => {
  const el = e.target.closest?.(".e"); e.preventDefault(); if (!el) return; const T = e.clipboardData.getData("text/plain").replace(/\r/g, "").replace(/\n+$/, "").split("\n");
  if (T.length == 1) return void document.execCommand("insertText", false, T[0].replace(/\t/g, " "));
  const c = el.dataset.c; divide(el, T.map(t => t ? [[t.replace(/\t/g, " "), c]] : []));
});
cv.addEventListener("drop", e => e.preventDefault());
cv.addEventListener("keydown", e => {
  const el = e.target.closest(".e"); if (!el || e.isComposing) return;
  if (e.key == "Enter") { e.preventDefault(); if (e.shiftKey) document.execCommand("insertLineBreak"); else divide(el, []); }
  if (e.key == "Tab") { e.preventDefault(); const t = el.closest("table"); if (!t) return; const L = [...t.querySelectorAll(".e")], x = L[L.indexOf(el) + (e.shiftKey ? -1 : 1)]; if (x) place(x, 0, size(read(x))); }
  const w = (e.key == "Backspace" || e.key == "Delete") && where(el);
  if (w && w[0] == w[1]) {
    if (e.key == "Backspace" && !w[0]) { e.preventDefault(); glue(el); }
    if (e.key == "Delete" && w[0] == size(read(el))) { const L = [...cv.querySelectorAll(".e")], x = L[L.indexOf(el) + 1]; e.preventDefault(); if (x && x.closest("td") == el.closest("td")) glue(x); }
  }
  if (/^Arrow(Up|Down)$/.test(e.key) && !e.shiftKey) {             // 문단 사이를 위아래로
    const s = getSelection().getRangeAt(0).getClientRects()[0] || el.getBoundingClientRect(), b = el.getBoundingClientRect(), up = e.key == "ArrowUp", h = s.height || 16;
    if (up ? s.top - b.top > h : b.bottom - s.bottom > h) return; const L = [...cv.querySelectorAll(".e")], x = L[L.indexOf(el) + (up ? -1 : 1)]; if (!x) return;
    e.preventDefault(); const r = x.getBoundingClientRect(); x.scrollIntoView({ block: "nearest" }); const q = x.getBoundingClientRect(), y = up ? q.bottom - h / 2 - 1 : q.top + h / 2 + 1, c = document.caretRangeFromPoint?.(Math.min(Math.max(s.left, r.left + 1), r.right - 1), y); x.focus({ preventScroll: true }); if (c && x.contains(c.startContainer)) { getSelection().removeAllRanges(); getSelection().addRange(c); } else place(x, up ? size(read(x)) : 0);
  }
});
/* 앞 문단에 붙이기 */
async function glue(el) { await commit(); turn++; const s = await act({ op: "join", p: el.dataset.p }), x = s?.got?.focus && byP(s.got.focus); if (x) { place(x, s.got.pos); last = x; } }
addEventListener("keydown", e => {
  if (!(e.ctrlKey || e.metaKey) || e.isComposing) return; const k = e.key.toLowerCase(), form = /^(TEXTAREA|INPUT)$/.test(document.activeElement.tagName);
  if (k == "z" && !form) { e.preventDefault(); A[e.shiftKey ? "redo" : "undo"](); }
  if (k == "y" && !form) { e.preventDefault(); A.redo(); }
  if (cur() && "biu".includes(k)) { e.preventDefault(); A.sty(k); }
  if (k == "s") { e.preventDefault(); commit(); say("고친 것은 저절로 저장됩니다. 다른 사람에게 주려면 [보내기]를 누르세요."); }
});

/* ------------------------------------------------ 표의 칸 고르기: 끌거나 Shift + 누르기.  CS = 고른 칸의 번호 */
let CS = [], from = null;
const mark2 = () => { for (const x of cv.querySelectorAll("td[data-cs]")) if (!CS.includes(x.dataset.k)) delete x.dataset.cs; for (const i of CS) { const x = cv.querySelector(`td[data-k="${CSS.escape(i)}"]`); if (x) x.dataset.cs = 1; } };
const unpick = () => { if (CS.length) { CS = []; mark2(); } };
function pickTo(td) {                                             // 두 칸을 모서리로 하는 네모 (합친 칸이 걸치면 넓힘)
  const T = td.closest("table"), P = [], L = [], ids = [from.dataset.k, td.dataset.k]; if (from.closest("table") != T) return;
  [...T.rows].forEach((r, y) => { let x = 0; for (const c of r.cells) { while (P[y]?.[x]) x++; for (let i = 0; i < c.rowSpan; i++) for (let j = 0; j < c.colSpan; j++) (P[y + i] ??= [])[x + j] = 1; L.push({ i: c.dataset.k, y, x, Y: y + c.rowSpan - 1, X: x + c.colSpan - 1 }); } });
  let G = L.filter(k => ids.includes(k.i)), n = 0;
  while (G.length != n) { n = G.length; const y = Math.min(...G.map(k => k.y)), x = Math.min(...G.map(k => k.x)), Y = Math.max(...G.map(k => k.Y)), X = Math.max(...G.map(k => k.X)); G = L.filter(k => k.y <= Y && k.Y >= y && k.x <= X && k.X >= x); }
  CS = G.map(k => k.i); mark2(); getSelection().removeAllRanges();
}
cv.addEventListener("mousedown", e => { const td = e.button == 0 ? e.target.closest("td[data-k]") : null, l = last?.isConnected && last.closest("td"); if (e.shiftKey && td && l && l != td && l.closest("table") == td.closest("table")) { e.preventDefault(); commit(); from = l; pickTo(td); from = null; return; } unpick(); from = td; });
cv.addEventListener("mousemove", e => { if (!from) return; if (!(e.buttons & 1) || !from.isConnected) { from = null; return; } const td = e.target.closest("td[data-k]"); if (td && (td != from || CS.length)) { e.preventDefault(); commit(); pickTo(td); } });
addEventListener("mouseup", () => { from = null; });
cv.addEventListener("click", e => {
  cv.querySelectorAll("svg.on").forEach(x => x.classList.remove("on")); V.z = ""; const g = e.target.closest("svg.sh[data-pic]");
  if (g) { commit(); g.classList.add("on"); V.z = g.dataset.z; V.zb = g.closest("[data-b]").dataset.b; V.pic = g.dataset.pic; V.nopic = ""; V.mn = "pic"; ribbon(); } else V.pic = "";
  aiChip(); if (!g && !e.target.closest(".e")) { const x = e.target.closest("td")?.querySelector(".e") || e.target.closest(".bd")?.querySelector(".e:last-of-type"); if (e.target.closest("td") && x && !cur()) place(x, size(read(x))); }
});

/* ------------------------------------------------ 메뉴 */
const NEED = "먼저 종이의 글을 눌러 주세요.", now = () => cur() || (last?.isConnected ? last : null);
const block = () => { const e = now(); return e ? +e.closest("[data-b]").dataset.b : V.z ? +V.zb : 0; };
const ids = () => { if (!CS.length) { const e = now(); return e ? [e.dataset.p] : []; } return CS.flatMap(k => [...cv.querySelector(`td[data-k="${CSS.escape(k)}"]`).querySelectorAll(":scope>.e,:scope>.bx>.e")].map(x => x.dataset.p)); };
const focusOn = (g) => { const x = g?.focus && byP(g.focus); if (x) { x.scrollIntoView({ block: "center" }); const n = size(read(x)), m = /^\s*\d+(\.\d+)+\s*/.exec(x.textContent); place(x, g.all && m ? m[0].length : g.all ? 0 : n, n); last = x; } };
const flash = e => { if (!e) return; e.scrollIntoView({ block: "center" }); e.animate?.([{ background: "#fde68a" }, { background: "transparent" }], 1600); };
let want = null;                                                  // 고르는 그림 파일의 쓰임
const A = {
  undo() { last = now(); act({ op: "undo" }); }, redo() { act({ op: "redo" }); }, lt(v) { V.lt = v; ui(); if (v == "chk" && (!S.found || S.old)) A.look(); }, mn(v) { V.mn = v; ribbon(); },
  go(b) { flash(H.get(+b)); const e = H.get(+b)?.closest(".e") || H.get(+b)?.querySelector(".e"); if (e) { place(e, 0); last = e; } }, look() { act({ op: "look" }); }, fix(n) { act({ op: "fix", ns: n.split(",").map(Number) }); }, toc() { act({ op: "toc" }); },
  mine() { act({ op: "mine" }); }, reload() { act({ op: "reload" }); },
  async hwp() { await commit(); queue(async () => { await answer(await post("/api/do", { op: "open", id: K })); say("한글에서 고치고 저장하면 이 창에도 나타납니다. 두 곳에서 동시에 고치지는 마세요.", 6000); }); },
  async send() {
    await commit(); queue(async () => {
      let r = await answer(await post("/api/do", { op: "send", id: K }));
      if (r.clash) { if (!await ask(`${r.clash}. 그대로 보내면 내 파일이 마지막 파일이 됩니다. 먼저 보낸 파일도 보낸 기록에 남습니다. 보낼까요?`)) return; r = await answer(await post("/api/do", { op: "send", id: K, force: true })); }
      say("보냈습니다. " + (r.toc || "") + (r.asks?.length ? ` 다른 장에도 반영할 것이 있습니다: ${r.asks.map(x => x[1]).join(", ")}` : ""), 6000);
      const L = (r.asks?.length ? r.parts : []).map(p => [p.id, p.asks.filter(x => x.src == K && ["sec", "part"].includes(x.fix?.do))]).filter(x => x[1].length);           // 목차에 적은 절 · 장을 본문에도
      if (L.length && await ask(`목차에 넣은 것이 본문에는 없습니다. 본문에도 넣을까요?\n${L.flatMap(x => x[1].map(a => "· " + a.want)).join("\n")}`)) for (const [id, a] of L) say((await answer(await post("/api/do", { op: "take", id, ids: a.map(x => x.id) }))).say + ".", 6000);
      take(await answer(await fetch(`/ed/state?${Q}&rev=${rev}`)), true);
    });
  },
  /* 서식 */
  sty(v) {
    const e = now(); if (!e) return say(NEED); const p = !CS.length && cur() && where(e), set = "biu".includes(v[0]) && v.length == 1 ? { [v]: "t" } : v[0] == "z" ? { dz: +v.slice(1) } : { c: v }, q = { op: "style", ps: ids(), set };
    if (p && p[0] < p[1]) [q.a, q.b] = p; act(q);
  },
  par(v) { const e = now(); if (!e) return say(NEED); act({ op: "para", ps: ids(), set: /^[+-]/.test(v) ? { dlh: +v } : { al: v } }); },
  /* 넣기 · 빼기 */
  async add(x) { const [v, end] = x.split("="), b = block(); if (!b) return say("먼저 종이에서 넣을 자리의 앞 글을 눌러 주세요."); await commit(); if (v == "pic") { want = { v: "add", b }; $("fi").value = ""; return $("fi").click(); } turn++; const s = await act({ op: "add", b, v, end: !!end }); if (s) focusOn(s.got); },
  async del() { const b = block(); if (!b) return say("먼저 지울 글이나 표를 눌러 주세요."); await commit(); last?.blur(); last = null; if (await act({ op: "del", b })) say("지웠습니다. [되돌리기]로 살릴 수 있습니다."); },
  async dsec() { const b = block(), h = b && [...S.pages.flat()].slice(0, S.pages.flat().indexOf(b) + 1).reverse().map(i => S.heads.find(x => x.b == i && x.lv)).find(Boolean); if (!h) return say("지울 절의 제목이나 그 안의 글을 눌러 주세요."); await commit(); if (!await ask(`'${h.t}' 절을 모두 지울까요? 제목과 그 아래 글, 표, 그림이 함께 지워지고 뒤의 번호와 차례가 바뀝니다. [되돌리기]로 살릴 수 있습니다.`)) return; last?.blur(); last = null; act({ op: "del", v: "section", b: h.b }); },
  async chap(v) { const b = block(); if (!b) return say("먼저 종이에서 장 안의 글을 눌러 주세요."); await commit(); if (v == "del" && !await ask("지금 누른 장을 모두 지울까요? 표지와 그 안의 글, 표, 그림이 함께 지워지고 뒤의 장 번호가 바뀝니다. [되돌리기]로 살릴 수 있습니다.")) return; last?.blur(); last = null; turn++; const s = await act({ op: "chap", b, v }); if (s?.got) focusOn(s.got); },
  tk(n) { act({ op: "take", ids: n.split(",") }); }, sk(n) { act({ op: "skip", ids: [n] }); },
  async mv(v) { const b = block(); if (!b) return say(NEED); await commit(); act({ op: "move", b, v: +v }); }, async brk(v) { const b = block(); if (!b) return say(NEED); await commit(); act({ op: "break", b, v: +v }); },
  /* 표 */
  async tb(v) {
    const e = now(); if (!e?.closest("td")) return say("먼저 종이의 표 안을 눌러 주세요."); await commit(); const [k, x] = v.split("="), q = { op: "table", p: CS[0] || e.dataset.p, v: k };
    if (k == "bg") { q.bg = x; q.ps = CS.length ? CS : [e.dataset.p]; } if (k == "wide") q.d = +x; if (k == "sp") { const td = e.closest("td"); if (td.colSpan < 2 && td.rowSpan < 2) Object.assign(q, x == "r" ? { rows: 2 } : { cols: 2 }); }
    if (k == "mr") { if (CS.length < 2) return say("합칠 칸을 마우스로 끌어 고른 뒤 누르세요. 한 칸을 누르고 Shift를 누른 채 다른 칸을 눌러도 됩니다.", 6000); q.to = CS[CS.length - 1]; }
    const s = await act(q); if (s && k != "bg") unpick(); if (s?.got?.focus) focusOn(s.got);
  },
  /* 그림 */
  pf() { if (!V.z) return say("먼저 바꿀 그림을 눌러 주세요."); want = { v: "file", b: V.zb, z: V.z }; $("fi").value = ""; $("fi").click(); }, ps(k) { if (!V.z) return say("먼저 그림을 눌러 주세요."); act({ op: "pic", b: +V.zb, z: V.z, v: "size", k: +k }); }, pd() { if (!V.z) return say("먼저 그림을 눌러 주세요."); const z = V.z; V.z = V.pic = ""; act({ op: "pic", b: +V.zb, z, v: "del" }); },
  rep() { V.a = $("ra").value; V.b = $("rb").value; act({ op: "replace", a: V.a, b: V.b }); }, find() { V.a = $("ra").value; if (!V.a) return; if (!window.find(V.a, false, false, true)) say("그 글이 없습니다."); },
  yes() { ans?.(true); }, no() { ans?.(false); },
};
$("fi").addEventListener("change", () => { const f = $("fi").files[0], w = want; if (!f || !w) return; queue(async () => { const s = await answer(await post(`/ed/pic?${Q}&rev=${rev}&${new URLSearchParams({ ...w, name: f.name })}`, f, true)); take(s); if (w.v == "add") flash(H.get(s.got.b)); }); });
let ans = null; const ask = t => new Promise(r => { const d = document.createElement("dialog"); d.innerHTML = `<p style="white-space:pre-line">${E(t)}</p><div style="display:flex;gap:8px;justify-content:flex-end"><button data-a="no">아니요</button><button class="p" data-a="yes">예</button></div>`; d.style.cssText = "border:1px solid var(--ln);border-radius:12px;padding:18px 20px;max-width:420px"; document.body.append(d); ans = v => { ans = null; d.close(); d.remove(); r(v); }; d.addEventListener("cancel", e => { e.preventDefault(); ans(false); }); d.showModal(); });
const B = (a, t, x = "") => `<button data-a="${a}" ${x}>${t}</button>`, bar = '<i class="v"></i>';
const TL = {
  fmt: () => B("sty:b", "<b>굵게</b>", 'title="Ctrl+B"') + B("sty:i", "<i>기울임</i>") + B("sty:u", "<u>밑줄</u>") + bar + B("sty:z-1", "글자 작게") + B("sty:z1", "글자 크게") + `<input type="color" id="co" value="#c00000" aria-label="글자색">` + B("color", "글자색") + bar + B("par:LEFT", "왼쪽") + B("par:CENTER", "가운데") + B("par:RIGHT", "오른쪽") + B("par:JUSTIFY", "양쪽") + bar + B("par:-10", "줄 간격 좁게") + B("par:+10", "넓게"),
  ins: () => B("add:body", "문단") + B("add:h1", "절 제목") + B("add:h2", "작은 제목") + B("add:table", "표") + B("add:pic", "그림") + bar + B("mv:-1", "위로") + B("mv:1", "아래로") + bar + B("brk:1", "여기서 쪽 나누기") + B("brk:0", "쪽 나누기 없애기") + bar + B("del", "지우기") + B("dsec", "절 지우기") + (S?.one ? bar + B("chap:add", "장 넣기") + B("chap:del", "장 지우기") : ""),
  tbl: () => B("tb:up", "위에 줄") + B("tb:down", "아래에 줄") + B("tb:rd", "줄 빼기") + bar + B("tb:left", "왼쪽에 칸") + B("tb:right", "오른쪽에 칸") + B("tb:cd", "칸 빼기") + bar + B("tb:mr", "칸 합치기") + B("tb:sp", "좌우로 나누기") + B("tb:sp=r", "위아래로 나누기") + bar + B("tb:wide=-2", "칸 좁게") + B("tb:wide=2", "칸 넓게") + bar + B("tb:bg=#FFF4CC", "노란 바탕") + B("tb:bg=#E8EDF3", "회색 바탕") + B("tb:bg=", "바탕 없음") + bar + B("del", "표 지우기"),
  pic: () => B("pf", "다른 그림으로 바꾸기") + B("ps:1.1", "크게") + B("ps:0.9", "작게") + B("pd", "그림 빼기") + bar + B("aiphoto", "이 그림을 AI에게 묻기") + "<small>종이에서 그림을 누른 뒤 쓰세요</small>",
};
A.color = () => A.sty($("co").value);
function ribbon() { inner($("mnu"), [["fmt", "서식"], ["ins", "넣기 · 빼기"], ["tbl", "표"], ["pic", "그림"]].map(([k, t]) => `<button data-a="mn:${k}" aria-pressed="${V.mn == k}">${t}</button>`).join("")); inner($("tl"), TL[V.mn]()); }
function zoom() { const v = +$("zm").value, w = S?.paper?.w || 794, room = cv.clientWidth - 30; for (const D of DOM) D.style.zoom = v ? v / 100 : Math.min(1.35, Math.max(.5, room / w)); }
addEventListener("resize", zoom); $("zm").addEventListener("change", zoom); splits("safe", zoom);
document.addEventListener("mousedown", e => { if (e.target.closest("#rib button")) e.preventDefault(); });      // 메뉴를 눌러도 고른 글이 풀리지 않게
document.addEventListener("click", e => { const b = e.target.closest("[data-a]"); if (!b || b.disabled) return; const i = b.dataset.a.indexOf(":"), k = i < 0 ? b.dataset.a : b.dataset.a.slice(0, i); A[k](i < 0 ? "" : b.dataset.a.slice(i + 1)); });
$("stt").addEventListener("change", e => queue(async () => { await answer(await post("/api/do", { op: "state", id: K, v: e.target.value })); }));

/* ------------------------------------------------ 왼쪽 · 위쪽 */
function left() {
  for (const b of document.querySelectorAll('[data-a^="lt:"]')) b.ariaPressed = b.dataset.a == "lt:" + V.lt;
  let h = "", f = "";
  if (V.lt == "toc") {
    h = S.heads.length ? S.heads.map(x => `<button class="oc l${x.lv}" data-a="go:${x.b}"><span>${E(x.t)}</span><small>${x.pg}</small></button>`).join("") : `<p class="note" style="padding:12px">${S.toc ? "이 파일이 목차입니다." : "번호가 붙은 제목이 없습니다."}</p>`;
    f = S.toc ? `<button class="p" data-a="toc">각 장에 맞추기</button><small>보낸 장들의 제목과 쪽 번호로 목차를 고칩니다.</small>` : S.heads.length ? `<button data-a="add:h1=end">다음 절 넣기</button><button data-a="add:h2=end">다음 작은 제목 넣기</button><small>지금 누른 절이 끝나는 곳에 넣습니다. 넣거나 빼면 뒤의 번호와 장 앞의 차례가 바뀝니다. 목차 파일은 [보내기] 할 때 맞춥니다.</small>` : "";
  } else if (V.lt == "chk") {
    const L = S.found || [], X = L.map((x, n) => x.fix ? n : -1).filter(n => n >= 0);
    h = !S.found ? '<p class="note" style="padding:12px">검사하는 중…</p>' : !L.length ? '<p class="note" style="padding:12px">찾은 것이 없습니다. 문장의 뜻이나 공학적 판단은 검사하지 않습니다.</p>' : L.map((x, n) => `<div class="fd"><div><span class="tag">${E(x.kind)}</span> <small>${E(x.at)}</small></div><div class="o">${E(x.now)}</div><div class="w">${E(x.want)}</div><small>${E(x.why)}</small>${x.fix && !S.old ? `<button data-a="fix:${n}">고치기</button>` : ""}</div>`).join("");
    const Y = S.asks || [], Z = Y.filter(x => x.fix);
    h = (Y.length ? `<h3 style="margin:10px 12px 4px">다른 장과 견줘 고칠 것</h3>` + (Z.length > 1 ? `<button style="margin:0 12px 6px" data-a="tk:${Z.map(x => x.id).join()}">${Z.length}건 모두 반영</button>` : "") + Y.map(x => `<div class="fd"><small>${E(x.who)} · ${E(x.at.slice(5))}</small><div class="o">${E(x.now)}</div><div class="w">${E(x.want)}</div><small>${E(x.why)}</small>${x.fix ? `<button data-a="tk:${x.id}">반영</button>` : ""}<button data-a="sk:${x.id}">${x.fix ? "안 함" : "확인"}</button></div>`).join("") + `<h3 style="margin:14px 12px 4px">검사</h3>` : "") + h;
    f = `<button data-a="look">다시 검사</button>${X.length > 1 && !S.old ? `<button class="p" data-a="fix:${X.join()}">바로 고칠 수 있는 ${X.length}건 모두 고치기</button>` : ""}${S.found && S.old ? "<small>검사한 뒤에 내용이 바뀌었습니다.</small>" : ""}`;
  } else { if (!$("ra")) h = `<div class="pd"><label>찾을 글<input id="ra" value="${E(V.a)}"></label><label>바꿀 글<input id="rb" value="${E(V.b)}"></label><button data-a="find">다음 찾기</button><button class="p" data-a="rep">이 장에서 모두 바꾸기</button></div>`; else h = null; }
  if (h != null) inner($("lf"), h); inner($("lb"), f); $("lb").hidden = !f;
}
function ui() {
  $("ti").textContent = S.name; $("ts").textContent = `${S.building} · ${S.task}`; document.title = `StrCAD 편집 ${S.name}`; $("un").disabled = !S.undo; $("re").disabled = !S.redo; $("stt").value = S.state; $("gs").hidden = !(S.nofont ?? []).length; $("gs").textContent = `이 PC에 없는 글꼴(${(S.nofont ?? []).join(", ")})은 비슷한 글꼴로 보입니다. 줄과 쪽은 그대로입니다`;
  { const n = (S.found?.length || 0) + (S.asks?.length || 0); $("lc").textContent = n ? `검사 ${n}` : "검사"; } $("bad").hidden = !S.err && !S.newer;
  inner($("bad"), S.err ? `<span>${E(S.err)}</span>${S.clash ? B("reload", "한글에서 고친 것 쓰기") + B("mine", "이 창에서 고친 것 쓰기") : ""}` : S.newer ? `<span>${E(S.newer)}. 지금 고치는 것은 그 전 파일에서 시작한 것입니다. 보낼 때 다시 여쭤봅니다.</span>` : "");
  left(); ribbon(); saved();
}

/* ------------------------------------------------ AI와 작업 (정기점검의 ai.js) */
const { B: AIB, aiChip } = aiPanel({
  V, say, ask, send: (u, q) => post(u.replace("/api/ai/", "/ed/ai/") + `?${Q}`, { ...q, rev }), get: () => fetch(`/ed/ai?${Q}`), answer, take: s => take(s), commit: () => commit(), zoom: () => zoom(), inner, img, trial: trialView,
  pic: () => V.pic || "", at: () => now()?.dataset.p || "", find: id => id.includes("/") ? byP(id) || cv.querySelector(`td[data-k="${CSS.escape(id)}"]`) : H.get(+id), what: "이 장의 글 전체(함께 보기로 고른 장도)",
  qs: ["이 장에서 틀린 곳이나 앞뒤가 맞지 않는 곳을 찾아 고쳐줘", "맞춤법과 띄어쓰기를 고쳐줘", "지금 누른 문단을 보고서 말투로 다듬어줘", "이 장의 내용을 짧게 요약해줘"],
  more: () => S?.parts.length ? `<details class="wt"${S.withs.length ? " open" : ""}><summary>함께 보여 줄 다른 장 고르기</summary>${S.parts.map(([k, n]) => `<label><input type="checkbox" data-w="${E(k)}"${S.withs.includes(k) ? " checked" : ""}>${E(n)}</label>`).join("")}</details>` : "" });
Object.assign(A, AIB);
const ask0 = A.aiask; A.aiask = async t => { const x = t || $("aq").value.trim(); if (!x) return; await commit(); ask0(x); };
$("al").addEventListener("change", e => { if (e.target.dataset.w) act({ op: "with", ks: [...$("al").querySelectorAll("[data-w]:checked")].map(x => x.dataset.w) }); });

/* ------------------------------------------------ 오른쪽에 다른 장을 나란히 (보기 전용. view.html · pdf.html) */
function two(k) {
  const L = S?.parts || []; if (!L.length) return say("볼 수 있는 다른 장이 없습니다.");
  const now = k || $("vk").value || V.vk, at = L.some(x => x[0] == now) ? now : L[0][0];
  inner($("vk"), L.map(([i, n]) => `<option value="${E(i)}">${E(n)}</option>`).join("")); $("vk").value = at;
  if (V.vk != at || $("vw").hidden) { V.vk = at; $("vf").src = `/view?id=${encodeURIComponent(at)}&view=1`; }
  if ($("vw").hidden) { $("vw").hidden = false; $("mn").classList.add("two"); $("mn").classList.toggle("nl", innerWidth < 1900); side2(); }
}
const side2 = () => { const on = !$("vw").hidden; $("twb").ariaPressed = on; $("lfb").ariaPressed = !$("mn").classList.contains("nl"); zoom(); };
A.two = () => { if ($("vw").hidden) return two(); $("vw").hidden = true; $("vf").src = "about:blank"; $("mn").classList.remove("two", "nl"); side2(); };
A.lft = () => { $("mn").classList.toggle("nl"); side2(); };
$("vk").addEventListener("change", e => two(e.target.value));
const news = newsBar({ hide: 12000, seen: ids => post("/api/do", { op: "seen", ids }), go: x => { if (x.k == K) return; if (S.parts.some(p => p[0] == x.k)) two(x.k); }, can: x => x.k && x.k != K && S.parts.some(p => p[0] == x.k) });

/* ------------------------------------------------ 시작 */
/* 창을 열면 먼저 고칠 것부터 */
async function first() {
  const L = S?.asks || []; if (!L.length || S.err) return;
  const d = document.createElement("dialog"); d.className = "fst";
  d.innerHTML = `<h2>먼저 고칠 것 ${L.length}건</h2><p>다른 장과 견줘 보니 아래가 다릅니다. 맞는 것만 골라 반영하세요.</p><div class="fs">${L.map(x => `<label class="fk">${x.fix ? `<input type="checkbox" checked value="${x.id}">` : "<i>직접</i>"}<span><s>${E(x.now)}</s><b>${E(x.want)}</b><small>${E(x.why)}</small></span></label>`).join("")}</div><div class="act"><button value="">나중에</button><button class="p" value="y">고른 것 반영</button></div>`;
  document.body.append(d); d.showModal();
  const v = await new Promise(r => { d.querySelectorAll(".act button").forEach(b => { b.onclick = () => d.close(b.value); }); d.onclose = () => r(d.returnValue); }), C = [...d.querySelectorAll("input:checked")].map(x => x.value); d.remove();
  if (v == "y" && C.length) return A.tk(C.join());
  V.lt = "chk"; ui();
}
load().then(first);
let lost = 0; setInterval(async () => { try { if (!(await fetch(`/ed/here?${Q}`)).ok) throw 0; lost = 0; } catch { if (++lost == 2) document.body.innerHTML = '<p style="margin:auto;text-align:center;font-size:16px">편집을 마쳤습니다. 고친 것은 이 PC에 저장되어 있습니다.<br>이 창을 닫아 주세요.</p>'; } }, 4000);
const fresh = () => { if (!busy && !dirty && !comp && S && !document.hidden) queue(async () => { const s = await answer(await fetch(`/ed/state?${Q}&rev=${rev}`)); take(s, true); news(s.news); }); };
setInterval(fresh, 8000); addEventListener("focus", fresh);
addEventListener("pagehide", () => { commit(); fetch(`/ed/gone?${Q}`, { method: "POST", headers: { "X-Strcad": "1" }, keepalive: true }); });
addEventListener("pageshow", e => { if (e.persisted) location.reload(); });
addEventListener("beforeunload", e => { if (dirty || busy) { commit(); e.preventDefault(); } });
}
