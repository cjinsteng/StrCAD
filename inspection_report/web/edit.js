"use strict";
/* 정기점검 보고서 편집 화면.  자료와 쪽 나누기는 파이썬(edit.py · report.py)이 하고, 여기서는 그리고 고친 것을 보냄
   고치기: act({op: …}) → /api/do → 새 상태 S 를 받아 render()          종이: page() · block() · text()   왼쪽: srcs()   가운데: list() · form()
   창: form 이 아니라 dlg() — 문단 모양 A.para · 쪽 여백과 머리말 A.paper · 칸 나누기 A.split          칸 고르기: CS (끌거나 Shift + 누르기)
   글자 모양: runs [[글, {b, i, u, c, z, f}], …]  read(칸) 화면 → runs,  html(runs) runs → 화면                      AI: aiShow() · aiCall() */
{
const $ = i => document.getElementById(i), E = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const V = { m: "fill", src: "ph", gr: "item", fl: "all", go: "", sel: "", mn: "fmt", pic: "", pdf: 0, pg: 0, ai: false }, RT = ["양호", "보완", "해당 없음"];
let S = null, busy = 0;
const img = (f, big) => `/img?f=${encodeURIComponent(f)}${big ? "&big=1" : ""}`;
let tmr; const say = (t, ms = 3200) => { $("say").textContent = t; $("say").className = "on"; clearTimeout(tmr); tmr = setTimeout(() => $("say").className = "", ms); };

/* ------------------------------------------------ 서버와 주고받기 (차례대로) */
let chain = Promise.resolve();
const send = (url, body, opt = {}) => fetch(url, { method: "POST", headers: { "X-Strcad": "1", ...(opt.raw ? {} : { "Content-Type": "application/json" }) }, body: opt.raw ? body : JSON.stringify(body) });
async function answer(r) {
  if (r.ok) return r.json();
  let j = {}; try { j = await r.json(); } catch { /* 글이 아닌 답 */ }
  throw new Error(j.error || "StrCAD 와 연결이 끊어졌습니다. 이 창을 닫고 보고서를 다시 열어 주세요.");
}
function queue(fn) {
  busy++; saved();
  const p = chain.then(fn).catch(e => { say(e instanceof TypeError ? "StrCAD 와 연결이 끊어졌습니다. 이 창을 닫고 보고서를 다시 열어 주세요." : e.message, 6000); return null; }).finally(() => { busy--; saved(); });
  chain = p; return p;
}
const act = q => { commit(); return queue(async () => { const s = await answer(await send("/api/do", q)); take(s); return s; }); };
const saved = () => { $("sv").textContent = busy ? "저장하는 중" : S ? `저장됨 ${S.saved.slice(11, 16)}` : ""; };

/* ------------------------------------------------ 글자 모양 */
const css = o => [o.b != null && `font-weight:${o.b ? 700 : 400}`, o.i && "font-style:italic", o.u && "text-decoration:underline", o.c && `color:${o.c}`, o.z && `font-size:${o.z}pt`, o.f && `font-family:'${o.f}','${o.f == "바탕" ? "Batang" : "Dotum"}',serif`].filter(Boolean).join(";");
/* 줄마다 문단이므로 둘째 줄부터의 첫 줄 들여쓰기는 <i class="in"> 이 자리를 잡음 */
const html = (R, ind) => R.map(([t, o]) => { const h = E(t).replace(/\n/g, "<br>" + (ind ? `<i class="in" contenteditable="false" style="margin-left:${ind}mm"></i>` : "")); return Object.keys(o).length ? `<span data-s="${E(JSON.stringify(o))}" style="${css(o)}">${h}</span>` : h; }).join("") + (/\n$/.test(R.map(r => r[0]).join("")) ? "<br>" : "");
const same = (a, b) => JSON.stringify(a) == JSON.stringify(b);
const tidy = R => R.reduce((L, [t, o]) => { if (t) { const p = L[L.length - 1]; p && same(p[1], o) ? p[0] += t : L.push([t, o]); } return L; }, []);
function read(el) {
  const R = [];
  (function walk(n, o) {
    for (const c of n.childNodes) {
      if (c.nodeType == 3) R.push([c.data.replace(/\u200b/g, "").replace(/\u00a0/g, " "), o]);
      else if (c.nodeName == "BR") R.push(["\n", o]);
      else { if (/^(DIV|P)$/.test(c.nodeName) && R.length) R.push(["\n", o]); walk(c, c.dataset?.s ? JSON.parse(c.dataset.s) : o); }
    }
  })(el, {});
  let L = tidy(R); const x = L.map(r => r[0]).join("");
  if (/\n$/.test(x)) { const e = L[L.length - 1]; L = [...L.slice(0, -1), [e[0].slice(0, -1), e[1]]].filter(r => r[0]); }   // 맨 끝의 <br> 은 자리만 잡는 것
  return L;
}
const plain = R => R.map(r => r[0]).join("");
/* 커서 자리 = 글자 수로 */
function where(el) {
  const s = getSelection(); if (!s.rangeCount || !el.contains(s.anchorNode)) return null;
  const n = (c, k) => { const r = document.createRange(); r.selectNodeContents(el); r.setEnd(c, k); const d = document.createElement("div"); d.append(r.cloneContents()); let t = 0; (function w(x) { for (const y of x.childNodes) y.nodeType == 3 ? t += y.data.replace(/\u200b/g, "").length : y.nodeName == "BR" ? t++ : w(y); })(d); return t; };
  const r = s.getRangeAt(0); return [n(r.startContainer, r.startOffset), n(r.endContainer, r.endOffset)];
}
function place(el, a, b = a) {
  const spot = k => { let t = 0, f = null; (function w(n) { for (const c of n.childNodes) { if (f) return; if (c.nodeType == 3) { if (k <= t + c.data.length) return f = [c, k - t]; t += c.data.length; } else if (c.nodeName == "BR") { if (k <= t) return f = [n, [...n.childNodes].indexOf(c)]; t++; } else w(c); } })(el); return f || [el, el.childNodes.length]; };
  el.focus({ preventScroll: true }); const r = document.createRange(); r.setStart(...spot(a)); r.setEnd(...spot(b)); const s = getSelection(); s.removeAllRanges(); s.addRange(r);
}

/* ------------------------------------------------ 종이 그리기 */
function text(c) {
  const st = S.st[c.s || "td"], R = c.rt || (c.x ? [[c.x, {}]] : []), al = (c.al || st[3]).toLowerCase(), a = c.ind || 0, li = (c.li || 0) + Math.max(0, -a);
  return `<div class="e${c.me ? " me" : ""}"${a ? ` data-ind="${a}"` : ""} contenteditable="true" spellcheck="false" data-id="${E(c.id)}"${c.b ? ` data-src="${E(c.b)}"` : ""} style="font-size:${st[0]}pt;font-weight:${st[1] ? 700 : 400};${st[2] ? `color:${st[2]};` : ""}text-align:${al};line-height:${c.lh || 1.6}${li ? `;margin-left:${li}mm` : ""}${c.ri ? `;margin-right:${c.ri}mm` : ""}${a ? `;text-indent:${a}mm` : ""}">${html(R, a)}</div>`;
}
function cell(c, b) {
  if (c.up) return "";                                            // 위와 합친 칸
  const a = `${c.span ? ` colspan="${c.span}"` : ""}${c.rs ? ` rowspan="${c.rs}"` : ""} data-c="${E(c.id || "")}" data-go="${E(c.go || "")}"`, bg = c.bg ? `background:${String(c.bg)[0] == "#" ? c.bg : c.s == "ph" ? "#f3f5f8" : "#eaf0f7"};` : "", at = c.at ? ` data-at="${E(JSON.stringify(c.at))}"` : "";
  if (c.img) return `<td class="pic${V.pic == (c.at ? JSON.stringify(c.at) : b.id) ? " on" : ""}"${a}${at}${b.pic ? ` data-own="${E(b.id)}"` : ""} style="height:${c.h + 2.6}mm"><img src="${img(c.img)}" alt="" style="height:${c.h - 1}mm" draggable="false"></td>`;
  if (c.s == "ph") return `<td class="ph0"${a}${at} style="${bg}height:${c.h + 2.6}mm;font-size:10pt">${E(c.x)}</td>`;
  if (c.v) return `<td${a} style="${bg}font-size:10pt;text-align:center;${S.st[c.s][1] ? "font-weight:700;" : ""}color:${S.st[c.s][2] || "inherit"}"><button class="rb" data-a="cyc:${E(c.v)}" title="누를 때마다 평가가 바뀝니다">${E(c.x || "미입력")}</button></td>`;
  return `<td${a} style="${bg}${c.h ? `height:${c.h + 2.6}mm` : ""}">${text(c)}</td>`;
}
function block(b) {
  if (b.k == "g") return `<div class="b" style="height:${b.h}mm"></div>`;
  if (b.k == "p") { const g = [b.sb ?? S.gaps[b.s][0], b.sa ?? S.gaps[b.s][1]]; return `<div class="b" data-b="${E(b.id)}" data-go="${E(b.go || "")}" style="padding:${g[0]}mm 0 ${g[1]}mm">${text(b)}</div>`; }
  const w = b.W.reduce((x, y) => x + y, 0), cols = `<colgroup>${b.W.map(x => `<col style="width:${x}mm">`).join("")}</colgroup>`;
  if (b.toc) { const fin = V.m == "fin"; return `<div class="b" data-b="${E(b.id)}"><table class="toc" style="width:${w}mm">${cols}${b.rows.map(r => `<tr${fin ? "" : ` class="tocr" data-a="page:${r.page || 1}"`}>${r.c.map(c => `<td style="height:${(c.h || 5) + 2.6}mm">${fin ? text(c) : text(c).replace('contenteditable="true"', "")}</td>`).join("")}</tr>`).join("")}</table></div>`; }
  return `<div class="b" data-b="${E(b.id)}"${b.my ? " data-my" : ""}><table class="${b.line ? "l" : ""}" style="width:${w}mm">${cols}${b.rows.map(r => `<tr>${r.c.map(c => cell(c, b)).join("")}</tr>`).join("")}</table></div>`;
}
/* 쪽 여백 · 머리말 · 꼬리말 · 쪽 번호 (두 번 누르면 고치는 창) */
function edges(el, tt, no, n) {
  const g = S.pg, side = `left:${g.left}mm;right:${g.right}mm;`, al = a => `text-align:${a.toLowerCase()}`, num = S.pg.nos[n], css2 = `padding:${g.top}mm ${g.right}mm ${Math.max(0, g.bottom - 9)}mm ${g.left}mm`;
  if (el.style.padding != css2.slice(8)) el.style.padding = css2.slice(8);
  tt.style.cssText = `${side}top:${g.head - 1}mm;${al(g.hda)}`; tt.textContent = n ? g.hd ?? S.name : "";
  const both = g.ft && num && g.fta == g.noa; no.style.cssText = `${side}bottom:${g.foot - 3}mm`;
  inner(no, n ? (both ? `<div style="${al(g.noa)}">${E(g.ft)}   ${E(num)}</div>` : `${g.ft ? `<div style="${al(g.fta)};color:#5b6675">${E(g.ft)}</div>` : ""}<div style="${al(g.noa)}">${E(num) || "&nbsp;"}</div>`) : "");
}
const DOM = [];                                                   // 쪽마다 {node, L: [{h, n}]} — 바뀐 덩어리만 다시 그림
const make = h => { const d = document.createElement("div"); d.innerHTML = h; return d.firstElementChild; };
const cur = () => { const a = document.activeElement; return a?.classList?.contains("e") ? a : null; };
/* 글을 치는 칸이 든 덩어리: 모양이 같으면 그 칸은 두고 나머지만 바꿈 */
function patch(old, nu, el) {
  const A = [...old.querySelectorAll("td,.e")], B = [...nu.querySelectorAll("td,.e")];
  if (A.length != B.length || A.some((a, i) => a.className.split(" ")[0] != B[i].className.split(" ")[0] || a.dataset.id != B[i].dataset.id || a.colSpan != B[i].colSpan || a.rowSpan != B[i].rowSpan)) return false;
  A.forEach((a, i) => { const b = B[i]; if (a.contains(el) && a != el) { a.style.cssText = b.style.cssText; return; } if (a == el) { a.className = b.className; a.style.cssText = b.style.cssText; return; } if (a.outerHTML != b.outerHTML) { a.innerHTML = b.innerHTML; for (const x of b.attributes) a.setAttribute(x.name, x.value); } });
  const c = old.querySelector("colgroup"), d = nu.querySelector("colgroup"); if (c && c.innerHTML != d.innerHTML) c.innerHTML = d.innerHTML;
  return true;
}
function paper() {
  const el = cur(), pos = el && where(el), mine = el && el == dirty ? read(el) : null, id = el?.dataset.id;
  S.pages.forEach((P, n) => {
    let D = DOM[n]; if (!D) { D = DOM[n] = { L: [], node: make(`<div class="sheet" data-n="${n}"><div class="tt"></div><div class="no"></div></div>`) }; $("cv").append(D.node); }
    const [tt, no] = D.node.querySelectorAll(":scope>.tt,:scope>.no"); edges(D.node, tt, no, n);
    const N = P.map(block), L = [], old = [...D.L];
    N.forEach((h, i) => {
      let k = old.findIndex(o => o && o.h == h);
      if (k < 0 && el) { k = old.findIndex(o => o && o.n.contains(el)); if (k >= 0 && !(old[k].n.dataset.b == P[i].id && patch(old[k].n, make(h), el))) k = -1; }
      if (k >= 0) { L.push({ h, n: old[k].n }); old[k] = null; } else L.push({ h, n: make(h) });
    });
    old.forEach(o => o && o.n.remove());
    let at = tt; for (const x of L) { if (at.nextSibling != x.n) at.after(x.n); at = x.n; }       // 자리가 맞으면 건드리지 않음 (글을 치는 중에 커서가 튀지 않게)
    D.L = L;
  });
  mark2(); DOM.splice(S.pages.length).forEach(D => D.node.remove());
  if (el && document.activeElement != el && pos) { const x = document.querySelector(`.e[data-id="${CSS.escape(id)}"]`); if (x) { if (mine) { x.innerHTML = html(mine); dirty = x; } place(x, ...pos); } }
  if (last && !last.isConnected) last = document.querySelector(`.e[data-id="${CSS.escape(last.dataset.id)}"]`) || last;      // 다시 그려도 누른 글을 기억
  for (const x of document.querySelectorAll(".sheet .cur")) x.classList.remove("cur");
  if (V.m == "fill" && V.go) for (const x of document.querySelectorAll(`.sheet td[data-go="${CSS.escape(V.go)}"]:not(.pic)`)) if (!x.style.background) x.classList.add("cur");
}
/* 결론은 한 줄이 한 문단: 줄을 나눈 글은 다음 문단으로 옮기고 커서도 따라감 */
const LN = /^c:(all|care):(\d+)$/, near = (el, i) => { const L = [...document.querySelectorAll(`.e[data-src="${CSS.escape(el.dataset.src.replace(/\d+$/, i))}"]`)]; return L[L.length - 1]; };
let fold = null;                                                  // 줄을 나눠 보낸 칸 (저장된 뒤에 풂)
function unfold(el) {
  const T = plain(read(el)).split("\n"), p = el == cur() && where(el); if (T.length < 2 || !p) return;
  const k = plain(read(el)).slice(0, p[1]).split("\n"), i = +LN.exec(el.dataset.src)[2], n = k.length - 1, more = dirty == el, c = S.pages.flat().find(b => b.id == el.dataset.id);
  const x = near(el, i + n); if (!x || !c) return;
  const pre = i + n && /^c:care/.test(x.dataset.src) && n ? "· " : ""; el.innerHTML = html(c.rt || (c.x ? [[c.x, {}]] : []));
  if (more) { dirty = x; x.innerHTML = html([[pre + T[n], {}]]); clearTimeout(tm); tm = setTimeout(() => { if (!comp) commit(); }, 700); }      // 저장되는 동안 더 친 글
  const d = dirty; dirty = null; place(x, pre.length + k[n].length); dirty = d;
}
let wait = null, comp = false;                                    // 한글을 조합하는 동안에는 그리지 않음
function take(s) { S = s; if (comp) wait = s; else render(); }
function render() { wait = null; paper(); ui(); if (fold) { const f = fold; fold = null; unfold(f); } }

/* ------------------------------------------------ 종이에서 고치기 */
let dirty = null, tm = null, turn = 0, last = null;              // last = 마지막에 누른 글 칸 (단추를 눌러도 기억)
const isDay = el => /^(r:act|i:date|a:.*:day)$/.test(el.dataset.src || "");
function commit() {
  clearTimeout(tm); const el = dirty; if (!el) return null; dirty = null;
  const R = read(el), id = el.dataset.id, q = { op: "text", id, x: plain(R), rt: R.some(r => Object.keys(r[1]).length) ? R : null, c: id + turn };
  return queue(async () => { try { const s = await answer(await send("/api/do", q)); if (LN.test(el.dataset.src) && q.x.includes("\n")) fold = el; take(s); } catch (e) { for (const D of DOM) for (const b of D.L) if (b.n.querySelector(`[data-id="${CSS.escape(id)}"]`)) b.h = ""; if (cur()?.dataset.id == id) cur().blur(); render(); throw e; } });
}
const cv = $("cv");
cv.addEventListener("input", e => { const el = e.target.closest(".e"); if (!el) return; if (dirty && dirty != el) commit(); dirty = el; clearTimeout(tm); if (!isDay(el)) tm = setTimeout(() => { if (!comp) commit(); }, 700); });
cv.addEventListener("compositionstart", () => comp = true);
cv.addEventListener("compositionend", () => { comp = false; if (wait) render(); if (dirty && !isDay(dirty)) { clearTimeout(tm); tm = setTimeout(() => { if (!comp) commit(); }, 700); } });
cv.addEventListener("focusin", e => { const el = e.target.closest(".e"); if (!el) return; turn++; last = el; if (/^○+$/.test(el.textContent.trim())) setTimeout(() => { if (cur() == el) { const r = document.createRange(); r.selectNodeContents(el); getSelection().removeAllRanges(); getSelection().addRange(r); } }); const td = el.closest("td"); if (V.m == "fin") { const k = el.closest(".toc") ? "toc" : td && !el.closest(".b").querySelector(".pic") ? (V.mn == "fmt" || V.mn == "ins" ? V.mn : "tbl") : V.mn == "tbl" || V.mn == "pic" || V.mn == "toc" ? "fmt" : V.mn; if (k != V.mn) { V.mn = k; ribbon(); } } });
cv.addEventListener("focusout", e => { comp = false; commit(); const el = e.target.closest?.(".e"); if (el?.dataset.ind && /\n/.test(plain(read(el)))) el.innerHTML = html(read(el), +el.dataset.ind); });
cv.addEventListener("dblclick", e => { if (e.target.closest(".tt")) A.paper("hf"); else if (e.target.closest(".no")) A.paper("no"); });
cv.addEventListener("paste", e => { e.preventDefault(); e.clipboardData.getData("text/plain").replace(/\r/g, "").split("\n").forEach((t, i) => { if (i) document.execCommand("insertLineBreak"); if (t) document.execCommand("insertText", false, t); }); });
cv.addEventListener("dragover", e => { if (drag || e.dataTransfer.types.includes("Files")) { e.preventDefault(); mark(target(e)); } });
cv.addEventListener("keydown", e => {
  const el = e.target.closest(".e"); if (!el || e.isComposing) return;
  if (e.key == "Enter") { e.preventDefault(); document.execCommand("insertLineBreak"); if (LN.test(el.dataset.src)) { dirty = el; commit(); } }
  if (e.key == "Tab") { const L = [...el.closest(".b").querySelectorAll(".e")], x = L[L.indexOf(el) + (e.shiftKey ? -1 : 1)]; if (x) { e.preventDefault(); place(x, 0, plain(read(x)).length); } }
  const ln = LN.exec(el.dataset.src || "");
  if (e.key == "Backspace" && ln && +ln[2] && !plain(read(el)).replace(/^·\s*/, "")) { e.preventDefault(); dirty = null; const L = S.cons.find(c => c.id == ln[1]).x.split("\n"), b = `c:${ln[1]}`, i = +ln[2] - 1; L.splice(i + 1, 1); el.blur(); act({ op: "put", b, x: L.join("\n") }).then(() => { const x = near(el, i); if (x) place(x, plain(read(x)).length); }); return; }
  if (e.key == "Backspace" && !plain(read(el))) { const b = el.closest(".b"); if (S.pages.flat().find(x => x.id == b.dataset.b)?.own && !el.closest("table")) { e.preventDefault(); dirty = null; act({ op: "del", id: b.dataset.b }); } }
});
addEventListener("keydown", e => {
  if (!(e.ctrlKey || e.metaKey) || e.isComposing) return; const k = e.key.toLowerCase(), form = /^(TEXTAREA|INPUT)$/.test(document.activeElement.tagName);
  if (k == "z" && !form) { e.preventDefault(); act({ op: e.shiftKey ? "redo" : "undo" }); }
  if (k == "y" && !form) { e.preventDefault(); act({ op: "redo" }); }
  if (cur() && "biu".includes(k)) { e.preventDefault(); shape(k); }
  if (k == "s") { e.preventDefault(); commit(); say("고친 것은 바로 저장됩니다."); }
});
const base = el => { const c = S.pages.flat().flatMap(b => b.k == "p" ? [b] : b.k == "t" ? b.rows.flatMap(r => r.c) : []).find(c => c.id == el.dataset.id); return S.st[c?.s || "td"]; };
function shape(k, v) {                                            // 고른 글의 모양
  const el = cur() || last, p = el?.isConnected && where(el); if (!p || p[0] == p[1]) return say("먼저 종이에서 바꿀 글을 끌어 고르세요.");
  let n = 0; const L = [], d = base(el), on = o => k == "b" ? o.b ?? d[1] : o[k];
  for (const [t, o] of read(el)) { const a = Math.max(0, Math.min(t.length, p[0] - n)), b = Math.max(0, Math.min(t.length, p[1] - n)); L.push([t.slice(0, a), o, 0], [t.slice(a, b), o, 1], [t.slice(b), o, 0]); n += t.length; }
  if ("biu".includes(k)) v = L.filter(x => x[2] && x[0]).every(x => on(x[1])) ? 0 : 1;
  const R = tidy(L.map(([t, o, y]) => { if (!y) return [t, o]; const q = { ...o, [k]: v }; if (!v && !(k == "b" && d[1])) delete q[k]; if (k == "b" && v == d[1]) delete q.b; return [t, q]; }));
  el.innerHTML = html(R); place(el, ...p); dirty = el; commit();
}

/* ------------------------------------------------ 표의 칸 고르기: 끌거나 Shift + 누르기.  CS = 고른 칸의 id 들 */
let CS = [], from = null;
const mark2 = () => { for (const x of cv.querySelectorAll("td[data-cs]")) if (!CS.includes(x.dataset.c)) delete x.dataset.cs; for (const i of CS) { const x = cv.querySelector(`td[data-c="${CSS.escape(i)}"]`); if (x) x.dataset.cs = 1; } };
const unpick = () => { if (CS.length) { CS = []; mark2(); } };
const pickable = td => td?.dataset.c && td.closest("table.l") && !td.closest(".b").querySelector(".pic,.ph0") ? td : null;
function pickTo(td) {                                             // 두 칸을 모서리로 하는 네모 (합친 칸이 걸치면 넓힘)
  const T = td.closest("table"), P = [], L = [], ids = [from.dataset.c, td.dataset.c]; if (from.closest("table") != T) return;
  [...T.rows].forEach((r, y) => { let x = 0; for (const c of r.cells) { while (P[y]?.[x]) x++; for (let i = 0; i < c.rowSpan; i++) for (let j = 0; j < c.colSpan; j++) (P[y + i] ??= [])[x + j] = 1; L.push({ i: c.dataset.c, y, x, Y: y + c.rowSpan - 1, X: x + c.colSpan - 1 }); } });
  let H = L.filter(k => ids.includes(k.i)), n = 0;
  while (H.length != n) { n = H.length; const y = Math.min(...H.map(k => k.y)), x = Math.min(...H.map(k => k.x)), Y = Math.max(...H.map(k => k.Y)), X = Math.max(...H.map(k => k.X)); H = L.filter(k => k.y <= Y && k.Y >= y && k.x <= X && k.X >= x); }
  CS = H.map(k => k.i); mark2(); getSelection().removeAllRanges();
}
cv.addEventListener("mousedown", e => { const td = V.m == "fin" && e.button == 0 ? pickable(e.target.closest("td")) : null; if (e.shiftKey && td && last?.isConnected && pickable(last.closest("td")) && last.closest("table") == td.closest("table")) { e.preventDefault(); commit(); from = last.closest("td"); pickTo(td); from = null; return; } unpick(); from = td; });
cv.addEventListener("mousemove", e => { if (!from) return; if (!(e.buttons & 1) || !from.isConnected) { from = null; return; } const td = pickable(e.target.closest("td")); if (td && (td != from || CS.length)) { e.preventDefault(); commit(); pickTo(td); } });
addEventListener("mouseup", () => { from = null; });

/* ------------------------------------------------ 누르기 */
const at = td => td?.dataset.at ? JSON.parse(td.dataset.at) : null;
cv.addEventListener("click", e => {
  const td = e.target.closest("td.pic,td.ph0"), go = (e.target.closest("td") || e.target.closest(".b"))?.dataset.go;
  document.querySelectorAll("td.pic.on").forEach(x => x.classList.remove("on")); V.pic = "";
  if (td) { commit(); if (V.sel && td.dataset.at) { const f = V.sel; V.sel = ""; act({ op: "photo", f, at: at(td) }).then(note); } else if (td.classList.contains("pic")) { td.classList.add("on"); V.nopic = ""; setTimeout(aiChip); V.pic = td.dataset.at || td.dataset.own; if (V.m == "fin") { V.mn = "pic"; ribbon(); } } }
  if (go && go != V.go) { pick(go); paper(); ui(); }
});
const pick = go => { V.go = go; V.gr = S.items.some(x => x.id == go) ? "item" : /^c:/.test(go) ? "con" : "etc"; };
const note = s => { if (s?.got && typeof s.got == "string" && / /.test(s.got)) say(s.got); };
const goPage = n => DOM[n - 1]?.node.scrollIntoView({ block: "start" });
function show(go) { pick(go); render(); document.querySelector(`.sheet [data-go="${CSS.escape(go)}"]`)?.scrollIntoView({ block: "center" }); $("its").querySelector("[aria-current]")?.scrollIntoView({ block: "nearest" }); }
let up = null;                                                    // 고르고 있는 파일의 쓰임
const files = (kind, accept, o = {}) => { up = { kind, ...o }; $("fi").accept = accept; $("fi").multiple = !o.one; $("fi").value = ""; $("fi").click(); };
$("fi").addEventListener("change", () => { const u = up; upload([...$("fi").files], u); });
async function upload(L, u) {
  commit();
  for (const f of L) {
    const kind = u.kind == "photo" && /\.pdf$/i.test(f.name) ? "src" : u.kind;
    const s = await queue(async () => { say(`${f.name} 넣는 중`, 60000); const s = await answer(await send(`/api/upload?kind=${kind}&i=${u.i ?? 0}&name=${encodeURIComponent(f.name)}`, f, { raw: 1 })); take(s); $("say").className = ""; return s; });
    if (!s) return;
    if (kind == "photo") { if (u.at) { await act({ op: "photo", f: s.got, at: u.at }).then(note); if (typeof u.at[1] == "number") u.at = [u.at[0], u.at[1] + 1]; } else if (u.after) await act({ op: "add", after: u.after, v: "pic", f: s.got }); }
    if (kind == "src") { V.src = "pdf"; V.pdf = S.srcs.length - 1; V.pg = 0; ui(); }
  }
}
const IMG = "image/jpeg,image/png,image/bmp,image/webp,image/tiff";
const item = i => S.items.find(x => x.id == i);
const here = () => last?.isConnected ? last.closest(".b")?.dataset.b : null;                     // 커서가 있는 덩어리
const nowPage = () => { const e = last?.isConnected && last.closest(".sheet"); if (e) return +e.dataset.n; const m = cv.getBoundingClientRect(); return Math.max(0, DOM.findIndex(D => D.node.getBoundingClientRect().bottom > m.top + m.height / 2)); };
const after = () => here() || [...S.pages[nowPage()]].reverse().find(b => b.id)?.id;
const focusOn = id => { const e = document.querySelector(`.e[data-id="${CSS.escape(id)}"]`); if (e) { e.scrollIntoView({ block: "center" }); place(e, 0, plain(read(e)).length); } };
const A = {
  mode(m) { V.m = m; V.pic = ""; render(); zoom(); }, undo() { act({ op: "undo" }); }, redo() { act({ op: "redo" }); }, left() { $("left").hidden = !$("left").hidden; }, exm() { $("exm").hidden = !$("exm").hidden; },
  src(v) { V.src = v; ui(); }, gr(v) { V.gr = v; const L = list(); if (!L.some(x => x[0] == V.go)) V.go = L[0]?.[0] || ""; render(); }, fl(v) { V.fl = v; ui(); }, mn(v) { V.mn = v; ribbon(); }, sel(f) { V.sel = V.sel == f ? "" : f; V.nopic = ""; ui(); },
  go(g) { $("left").hidden = true; if (V.m == "fin") V.m = "fill"; show(g); }, page(n) { goPage(+n); }, done() { act({ op: "done", v: S.state != "완료" }); },
  cyc(i) { const r = item(i).rate; act({ op: "rate", i, v: RT[(RT.indexOf(r) + 1) % 3] }); }, rate(v) { act({ op: "rate", i: V.go, v }); }, fixed(v) { act({ op: "fixed", i: V.go, v }); },
  auto(b) { act({ op: "auto", b }); }, link() { const f = V.sel; V.sel = ""; act({ op: "photo", f, at: spot() }).then(note); },
  off(a) { act({ op: "unphoto", at: JSON.parse(a) }); }, first(a) { const [g, n] = JSON.parse(a), L = item(g)?.ph || S.old.find(o => o.id == g).ph; act({ op: "photo", f: L[n], at: [g, -1] }); },
  file(a) { files("photo", IMG, a ? { at: JSON.parse(a), one: /before|after|x-/.test(a) } : {}); }, pdf() { files("src", "application/pdf", { one: 1 }); }, pg(d) { V.pg = Math.max(0, Math.min(S.srcs[V.pdf].n - 1, V.pg + +d)); srcs(); },
  man(v) { const [k, i] = v.split("|"); act(k == "new" ? { op: "man", v: "add", n: i } : { op: "man", v: k, i: +i }); }, ref(v) { const [k, i, j] = v.split("|"); k == "file" ? files("ref", "application/pdf," + IMG, { i: +i }) : act({ op: "ref", v: k, i: +i, j: +j }); }, sheet(n) { act({ op: "sheet", n }); },
  async exp(ext) {
    $("exm").hidden = true; await commit(); if (S.miss.length && !await ask(`빠진 것이 ${S.miss.length}개 있습니다. 그대로 만들까요?`)) return;
    const name = `${S.out}.${ext}`, type = { hwpx: ["한글 파일", "application/hwp+zip"], docx: ["워드 파일", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"], pdf: ["PDF", "application/pdf"] }[ext]; let h = null;
    if (window.showSaveFilePicker) try { h = await showSaveFilePicker({ suggestedName: name, types: [{ description: type[0], accept: { [type[1]]: ["." + ext] } }] }); } catch (e) { if (e.name == "AbortError") return; }
    queue(async () => {
      say("파일을 만드는 중", 60000); const r = await send("/api/export", { ext }); if (!r.ok) await answer(r); const b = await r.blob();
      if (h) { try { const w = await h.createWritable(); await w.write(b); await w.close(); } catch { throw new Error("저장하지 못했습니다. 같은 이름의 파일이 열려 있으면 닫고 다시 해 주세요."); } say(`저장했습니다: ${h.name}`); }
      else { const a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000); say("내려받기 폴더에 저장했습니다."); }
    });
  },
  /* 창: 칸 나누기 · 문단 모양 · 쪽 여백과 머리말 */
  async split() {
    const e = last; if (!e?.isConnected || !e.closest("td")) return say("먼저 종이의 표 안을 눌러 주세요."); const td = e.closest("td"), id = e.dataset.id; if (td.colSpan > 1 || td.rowSpan > 1) return A.tb("sp"); await commit();
    dlg("칸 나누기", num("rows", "줄 수 (위아래)", 1, "", 'min="1" max="10" step="1"') + num("cols", "칸 수 (좌우)", 2, "", 'min="1" max="6" step="1"'), f => act({ op: "table", id, v: "sp", rows: +f.rows, cols: +f.cols }));
  },
  async para() {
    const e = last; if (!e?.isConnected) return say("먼저 종이의 글을 눌러 주세요."); if (e.closest(".toc")) return say("목차의 줄은 [목차] 메뉴에서 고칩니다."); await commit();
    const id = e.dataset.id, F = S.pages.flat(), p = F.find(b => b.k == "p" && b.id == id), t = !p && F.find(b => b.k == "t" && b.rows.some(r => r.c.some(c => c.id == id))), c = p || t.rows.flatMap(r => r.c).find(c => c.id == id), g = p && S.gaps[p.s], a = c.ind || 0;
    const all = p ? STY[p.s] && `${STY[p.s]} 모두` : "이 표의 칸 모두", many = CS.length > 1 ? CS : null;
    dlg("문단 모양", `<div class="f2"><label>첫 줄<select name="how"><option value="0">보통</option><option value="1" ${a > 0 ? "selected" : ""}>들여쓰기</option><option value="-1" ${a < 0 ? "selected" : ""}>내어쓰기</option></select></label>${num("ind", "첫 줄 너비", Math.abs(a) || 4)}${num("li", "왼쪽 여백", c.li || 0)}${num("ri", "오른쪽 여백", c.ri || 0)}${p ? num("sb", "문단 위 간격", c.sb ?? g[0]) + num("sa", "문단 아래 간격", c.sa ?? g[1]) : ""}${num("lh", "줄 간격", Math.round((c.lh || 1.6) * 100), "%", 'min="100" max="300" step="5"')}<label>맞춤<select name="al">${Object.entries(ALN).map(([k, n]) => `<option value="${k}" ${k == (c.al || S.st[c.s][3]) ? "selected" : ""}>${n}</option>`).join("")}</select></label></div><p class="note">내어쓰기는 둘째 줄부터 안으로 들어갑니다. "· "로 시작하는 목록에 씁니다.</p>${all ? `<fieldset><label><input type="radio" name="to" value="" checked>${many ? `고른 칸 ${many.length}개` : p ? "이 문단만" : "이 칸만"}</label><label><input type="radio" name="to" value="all">${all}</label></fieldset>` : ""}`, f => {
      const q = { op: "shape", al: f.al, lh: f.lh / 100, ind: f.how * f.ind, li: +f.li, ri: +f.ri, ...(p ? { sb: +f.sb, sa: +f.sa } : {}) };
      if (f.to && p) q.style = p.s; else q.ids = f.to ? t.rows.flatMap(r => r.c).filter(c => c.id && !c.img && !c.up).map(c => c.id) : many || [id];
      return act(f.clear ? { ...q, al: null, lh: null, ind: null, li: null, ri: null, sb: null, sa: null } : q);
    }, "처음 모양으로");
  },
  async paper(w) {
    await commit(); const g = S.pg, sel = (n, v) => `<label>자리<select name="${n}">${["LEFT", "CENTER", "RIGHT"].map(k => `<option value="${k}" ${k == v ? "selected" : ""}>${ALN[k]}</option>`).join("")}</select></label>`, keys = { mar: ["top", "bottom", "left", "right", "head", "foot"], hf: ["hd", "hda", "ft", "fta"], no: ["no", "noa", "n1"] }[w];
    const body = { mar: () => `<div class="f2">${num("top", "위", g.top)}${num("bottom", "아래", g.bottom)}${num("left", "왼쪽", g.left)}${num("right", "오른쪽", g.right)}${num("head", "종이 위 끝에서 머리말까지", g.head)}${num("foot", "종이 아래 끝에서 쪽 번호까지", g.foot)}</div><p class="note">모든 쪽에 똑같이 적용됩니다. 표의 너비도 함께 맞춥니다.</p>`,
      hf: () => `<label>머리말 (쪽 위)<input name="hd" value="${E(g.hd ?? S.name)}" maxlength="120"></label>${sel("hda", g.hda)}<label>꼬리말 (쪽 아래)<input name="ft" value="${E(g.ft)}" maxlength="120"></label>${sel("fta", g.fta)}<p class="note">표지에는 나오지 않습니다. 비우면 없어집니다.</p>`,
      no: () => `<label>모양<select name="no">${[["1", "3"], ["- 1 -", "- 3 -"], ["1 / 9", `3 / ${S.pages.length}`], ["", "번호 없음"]].map(([k, t]) => `<option value="${k}" ${k == g.no ? "selected" : ""}>${t}</option>`).join("")}</select></label>${sel("noa", g.noa)}${num("n1", "표지 다음 쪽의 번호", g.n1, "", 'min="1" max="999" step="1"')}<p class="note">목차의 번호도 함께 바뀝니다. 표지에는 번호가 나오지 않습니다.</p>` }[w]();
    dlg({ mar: "쪽 여백", hf: "머리말 · 꼬리말", no: "쪽 번호" }[w], body, f => { const P = {}; for (const k of keys) P[k] = f.clear ? null : ["hd", "hda", "ft", "fta", "no", "noa"].includes(k) ? f[k] : +f[k]; if (P.hd == S.name) P.hd = null; return act({ op: "paper", p: P }); }, "처음대로");
  },
  ind(d) { const e = last; if (!e?.isConnected || e.closest(".toc")) return say("먼저 종이의 글을 눌러 주세요."); const a = +(e.dataset.ind || 0) + d * 4; act({ op: "shape", ids: CS.length ? CS : [e.dataset.id], ind: Math.max(-40, Math.min(40, a)) }); },
  async toc(v) {
    if (v == "auto") { if (await ask("목차를 처음대로 되돌릴까요? 목차에서 직접 고친 글과 번호가 없어집니다.")) { last?.blur(); act({ op: "toc", v }); } return; }
    if (v == "here") { goPage(S.pages.findIndex(P => P.some(b => b.toc)) + 1); return; }
    const e = last, inside = e?.isConnected && e.closest(".toc"), k = v == "put" ? "add" : v; if (!e?.isConnected || (v == "put" ? inside : !inside)) return say(v == "put" ? "먼저 본문에서 목차에 넣을 제목이나 글을 눌러 주세요." : "먼저 목차의 줄을 눌러 주세요.");
    await commit(); const id = v == "put" ? here() : e.dataset.id; if (v == "del") { e.blur(); last = null; } const s = await act({ op: "toc", v: k, id }); if (!s) return; if (v == "add") focusOn(s.got); if (v == "put") say("목차에 넣었습니다. 목차의 글은 목차에서 고칠 수 있습니다.");
  },
  /* 메뉴 */
  s(v) { const [k, x] = v.split("="); shape(k, k == "z" ? +x : x); }, al(al) { const e = last; if (!e?.isConnected) return say("먼저 종이의 글을 눌러 주세요."); act({ op: "shape", ids: CS.length ? CS : [e.dataset.id], al }); },
  lh(d) { const e = last; if (!e?.isConnected) return say("먼저 종이의 글을 눌러 주세요."); act({ op: "shape", ids: CS.length ? CS : [e.dataset.id], lh: Math.round((parseFloat(e.style.lineHeight) + +d) * 10) / 10 }); },
  reset() { const e = last; if (!e?.isConnected) return say("먼저 종이의 글을 눌러 주세요."); e.blur(); act({ op: "auto", id: e.dataset.id }); },
  async add(v) { await commit(); if (v == "pic" && !V.sel) return say("왼쪽에서 사진을 먼저 고르세요."); const q = { op: "add", after: after(), v, x: { h2: "새 제목", h3: "새 작은 제목", body: "새 문단" }[v] }; if (v == "pic") { q.f = V.sel; V.sel = ""; } const s = await act(q); if (s && v != "pic") focusOn(s.got); else if (s) document.querySelector(`[data-b="${CSS.escape(s.got)}"]`)?.scrollIntoView({ block: "center" }); },
  ch(c) { if (!cur() && last?.isConnected) last.focus(); if (!cur()) return say("먼저 종이의 글을 눌러 주세요."); document.execCommand("insertText", false, c); },
  async tb(v) { const e = last; if (!e?.isConnected || !e.closest("td")) return say("먼저 종이의 표 안을 눌러 주세요."); await commit(); const [k, bg] = v.split("="), q = { op: "table", id: e.dataset.id, v: k, bg };
    if (k == "mr") { if (CS.length < 2) return say("합칠 칸을 마우스로 끌어 고른 뒤 누르세요. 한 칸을 누르고 Shift를 누른 채 다른 칸을 눌러도 됩니다.", 6000); q.id = CS[0]; q.to = CS[CS.length - 1]; } if (k == "bg" && CS.length) q.ids = CS;
    const s = await act(q); if (s && k != "bg") unpick(); if (s?.got) focusOn(s.got); },
  async del() { const b = here(); if (!b) return say("먼저 지울 글이나 표를 눌러 주세요."); await commit(); last.blur(); last = null; if (await act({ op: "del", id: b })) say("지웠습니다. [되돌리기]로 살릴 수 있습니다."); },
  size(d) { const o = document.querySelector("td.pic.on")?.dataset.own; if (!o) return say("따로 넣은 사진만 크기를 바꿉니다. 사진을 먼저 눌러 주세요."); const w = S.pages.flat().find(b => b.id == o).W[0] / S.pg.tw * 100; act({ op: "size", id: o, size: w + +d }); },
  async brk(v) { const b = here(); if (!b) return say("먼저 옮길 글이나 표를 눌러 주세요."); await commit(); if (await act({ op: "break", id: b, v: +v }) && +v) say("다음 쪽 맨 위에서 시작합니다. 바로 위 제목도 함께 넘어갑니다."); },
  async mv(v) { const b = here(); if (!b) return say("먼저 옮길 글이나 표를 눌러 주세요."); await commit(); act({ op: "step", id: b, v: +v }); },
  async nopic() { const t = document.querySelector("td.pic.on"); if (!t) return say("뺄 사진을 먼저 눌러 주세요."); const o = t.dataset.own, a = at(t); V.pic = ""; if (o) act({ op: "del", id: o }); else if (a) act({ op: "unphoto", at: a }); else say("붙임 서류는 [채우기] › [그 밖] › [붙임 서류]에서 뺍니다."); },
  async pgadd() { await commit(); const s = await act({ op: "page", n: nowPage() }); if (s) focusOn(s.got); }, async pgdel() { await commit(); const n = nowPage(); if (await ask(`${n + 1}쪽의 내용을 지울까요? [되돌리기]로 살릴 수 있습니다.`)) { last = null; act({ op: "unpage", n }); } }, revive() { act({ op: "revive" }); },
  ai() { V.ai = !V.ai; $("ai").hidden = !V.ai; $("mn").classList.toggle("wa", V.ai); $("aib").ariaPressed = V.ai; zoom(); if (V.ai) aiLoad(); }, aiclear() { aiCall("clear"); }, aiset() { V.aiset = !V.aiset; aiShow(G); }, aiuse(e) { V.aiset = V.aiveil = V.ailoc = false; aiCall("use", { e }); }, aicheck() { aiCall("check"); }, ailoc() { V.ailoc = !V.ailoc; aiShow(G); }, aipull(m) { V.ailoc = false; aiCall("pull", { m }); }, aipick(m) { V.ailoc = false; aiCall("pick", { m }); }, async aidrop(m) { if (await ask("이 모델을 이 PC에서 지울까요? 다시 쓰려면 새로 받아야 합니다.")) aiCall("drop", { m }); },
  aiveil() { V.aiveil = !V.aiveil; if (V.aiveil) aiCall("peek"); else aiShow(G); }, aiveilon() { aiCall("veil", { on: $("vo").checked }); }, async aiwords() { const w = $("vw").value; document.activeElement.blur(); await aiCall("veil", { words: w }); say("저장했습니다. 다음 요청부터 가려서 보냅니다."); },
  async aipeek() { const w = $("vw").value; document.activeElement.blur(); await aiCall("veil", { words: w }); try { const r = await answer(await send("/api/ai/peek", {})); $("al").insertAdjacentHTML("beforeend", `<div class="pv"><b>AI에 보낼 보고서 글</b><pre>${E(r.peek)}</pre></div>`); $("al").lastElementChild.scrollIntoView({ block: "start" }); } catch (e) { say(e.message, 6000); } }, aipk(p) { const x = G.ask.list.find(y => y.p == p); pk[p] = !pkOn(x); aiShow(G); }, aiinstall() { aiCall("install"); }, ailogin() { aiCall("login"); }, aiquit() { aiCall("quit"); }, aicopy() { navigator.clipboard.writeText(G.link.cmd).then(() => say("복사했습니다"), () => say("복사하지 못했습니다. 글을 직접 골라 복사해 주세요.")); }, aikey() { aiCall("key", { key: $("ak").value }); }, aiagree() { aiCall("agree"); },
  aiask(t) { const x = t || $("aq").value.trim(); if (x) { commit(); aiCall("ask", { text: x, id: last?.isConnected ? last.dataset.id : "", pic: aiPic() }); V.nopic = ""; } }, ainopic() { V.nopic = aiPic(); aiChip(); }, async aiphoto() { if (!V.ai) A.ai(); V.nopic = ""; aiChip(); setTimeout(() => $("aq")?.focus(), 300); }, aiok(v) { const ps = G.ask.list.filter(pkOn).map(x => x.p); aiCall("allow", { ok: v == "1" && ps.length > 0, ps }); }, aistop() { aiCall("stop"); }, aiapply(n) { aiCall("apply", { n }); }, aiforce(n) { aiCall("apply", { n, force: 1 }); }, aiskip(n) { aiCall("skip", { n }); }, aisee(id) { const e = id && document.querySelector(`.e[data-id="${CSS.escape(id)}"],.b[data-b="${CSS.escape(id)}"]`); if (e) { e.scrollIntoView({ block: "center" }); e.animate?.([{ background: "#fde68a" }, { background: "transparent" }], 1600); } },
  yes() { answerAsk?.(true); }, no() { answerAsk?.(false); },
};
const STY = { body: "본문 문단", list: "목록", h1: "장 제목", h2: "절 제목", h3: "작은 제목" }, ALN = { LEFT: "왼쪽", CENTER: "가운데", RIGHT: "오른쪽", JUSTIFY: "양쪽" };
const num = (n, t, v, u = "mm", x = 'min="0" max="60" step="0.5"') => `<label>${t}<span class="nu"><input type="number" name="${n}" value="${v}" ${x} required>${u}</span></label>`;
function dlg(title, body, fn, clear) {                            // 고치는 창: fn(칸 값) 이 되면 닫음
  const d = document.createElement("dialog"); d.className = "dl"; d.innerHTML = `<form><h2>${title}</h2>${body}<div class="bt">${clear ? `<button type="submit" name="clear" value="1" formnovalidate>${clear}</button>` : ""}<i class="g"></i><button type="button" class="x">닫기</button><button type="submit" class="p">적용</button></div></form>`;
  const end = () => { d.close(); d.remove(); if (last?.isConnected) last.scrollIntoView({ block: "nearest" }); }, f = d.firstChild; d.querySelector(".x").onclick = end; d.addEventListener("cancel", e => { e.preventDefault(); end(); });
  f.addEventListener("submit", async e => { e.preventDefault(); if (await fn({ ...Object.fromEntries(new FormData(f)), clear: e.submitter?.name == "clear" })) end(); });
  document.body.append(d); d.showModal(); f.querySelector("input,select")?.focus();
}
let answerAsk = null;                                             // 화면 안 물음창
const ask = t => new Promise(r => { const d = document.createElement("dialog"); d.innerHTML = `<p>${E(t)}</p><div style="display:flex;gap:8px;justify-content:flex-end"><button data-a="no">아니요</button><button class="p" data-a="yes">예</button></div>`; d.style.cssText = "border:1px solid var(--ln);border-radius:12px;padding:18px 20px;max-width:420px"; document.body.append(d); answerAsk = v => { answerAsk = null; d.close(); d.remove(); r(v); }; d.addEventListener("cancel", e => { e.preventDefault(); answerAsk(false); }); d.showModal(); });
document.addEventListener("mousedown", e => { if (e.target.closest("#rib button")) e.preventDefault(); });      // 메뉴를 눌러도 고른 글이 풀리지 않게
document.addEventListener("click", e => {
  const b = e.target.closest("[data-a]"); if (!e.target.closest("#left,#lb")) $("left").hidden = true; if (!e.target.closest(".pop")) $("exm").hidden = true;
  if (!b || b.disabled) return; const i = b.dataset.a.indexOf(":"), k = i < 0 ? b.dataset.a : b.dataset.a.slice(0, i); A[k](i < 0 ? "" : b.dataset.a.slice(i + 1));
});

/* ------------------------------------------------ 끌어 놓기 */
let drag = "", over = null;
const mark = x => { if (over != x) { over?.classList.remove("drop"); over = x; x?.classList.add("drop"); } };
const target = e => e.target.closest?.("td[data-at],.row[data-go],.dz") || (V.m == "fin" || e.target.closest?.("td[data-own]") ? e.target.closest?.(".sheet .b[data-b]") : null) || (e.target.closest?.(".sheet") && (() => { const g = e.target.closest("td")?.dataset.go; return item(g) ? e.target.closest("td") : e.target.closest(".b[data-b]"); })()) || null;
document.addEventListener("dragstart", e => { const p = e.target.closest?.(".pt"); if (p) { drag = p.dataset.f; e.dataTransfer.setData("text/plain", ""); e.dataTransfer.effectAllowed = "copy"; } });
document.addEventListener("dragend", () => { drag = ""; mark(null); });
document.addEventListener("dragover", e => { e.preventDefault(); mark(target(e)); });
document.addEventListener("drop", e => {
  e.preventDefault(); const t = target(e), F = [...e.dataTransfer.files]; mark(null); const f = drag; drag = ""; if (!f && !F.length) return;
  const g = t?.dataset.go, a = at(t) || (t?.classList.contains("dz") ? spot() : t?.matches(".row,td") && item(g) ? [g, item(g).ph.length] : t?.matches(".row") && /^(x-|old-)/.test(g) ? [g, 99] : null), b = !a && t?.dataset.b;
  if (F.length) return upload(F, { kind: "photo", at: a, after: b });
  if (a) act({ op: "photo", f, at: a }).then(note); else if (b) act({ op: "add", after: b, v: "pic", f }); else say("점검 항목이나 종이의 사진 자리에 놓아 주세요.");
});

/* ------------------------------------------------ 왼쪽: 사진 · PDF */
const spot = () => { const i = item(V.go), o = S.old.find(x => x.id == V.go); return i ? [V.go, i.ph.length] : o ? [V.go, o.ph.length] : /^x-/.test(V.go) ? [V.go, 0] : /^a:/.test(V.go) ? [V.go, "after"] : null; };
const HAD = new WeakMap(), inner = (e, h) => { if (HAD.get(e) != h) { const y = e.scrollTop; e.innerHTML = h; HAD.set(e, h); e.scrollTop = y; } };
function srcs() {
  if (V.src == "ph") {
    inner($("src"), `<div class="ph">${S.photos.map(p => `<button class="pt" draggable="true" data-a="sel:${E(p.f)}" data-f="${E(p.f)}" aria-pressed="${V.sel == p.f}"><img src="${img(p.f)}" alt="" loading="lazy" draggable="false"><span>${p.used.length ? `항목 ${p.used.join(", ")}` : p.free ? '<b class="ng">아직 안 씀</b>' : "보고서에 씀"}</span></button>`).join("")}</div>`);
    inner($("sf"), (V.m == "fill" && spot() ? `<button class="p" data-a="link" ${V.sel ? "" : "disabled"}>${V.sel ? "고른 사진을 여기에 넣기" : "사진을 고르거나 끌어 놓으세요"}</button>` : '<p class="note">사진을 끌어서 종이의 원하는 자리에 놓으세요.</p>') + `<button data-a="file">사진 가져오기</button>${V.sel ? '<button data-a="aiphoto">AI에게 묻기</button>' : ""}`); return;
  }
  const s = S.srcs[V.pdf];
  inner($("src"), s ? `<div class="pdfs"><select id="ps" aria-label="PDF 고르기">${S.srcs.map((x, i) => `<option value="${i}" ${i == V.pdf ? "selected" : ""}>${E(x.name)}</option>`).join("")}</select><div class="pgs"><button data-a="pg:-1" ${V.pg ? "" : "disabled"}>앞</button><span>${V.pg + 1} / ${s.n}쪽</span><button data-a="pg:1" ${V.pg < s.n - 1 ? "" : "disabled"}>다음</button></div><p class="note">쓸 부분을 마우스로 그리면 사진이 됩니다.</p><div class="pdf" id="pdf"><img src="/src?i=${V.pdf}&p=${V.pg}" alt="${E(s.name)} ${V.pg + 1}쪽" draggable="false"><i hidden></i></div></div>` : '<p class="note" style="padding:12px">작업계획서 같은 PDF를 가져와 필요한 부분을 사진으로 잘라 씁니다.</p>');
  inner($("sf"), '<button data-a="pdf">PDF 가져오기</button>');
}
$("src").addEventListener("change", e => { if (e.target.id == "ps") { V.pdf = +e.target.value; V.pg = 0; srcs(); } });
$("src").addEventListener("pointerdown", e => {
  const d = e.target.closest("#pdf"); if (!d) return; e.preventDefault(); d.setPointerCapture(e.pointerId); const b = d.getBoundingClientRect(), m = d.querySelector("i"), p = v => [Math.min(1, Math.max(0, (v.clientX - b.left) / b.width)), Math.min(1, Math.max(0, (v.clientY - b.top) / b.height))], a = p(e); let box = null;
  const mv = v => { const c = p(v); box = [Math.min(a[0], c[0]), Math.min(a[1], c[1]), Math.max(a[0], c[0]), Math.max(a[1], c[1])]; m.hidden = false; m.style.cssText = `left:${box[0] * 100}%;top:${box[1] * 100}%;width:${(box[2] - box[0]) * 100}%;height:${(box[3] - box[1]) * 100}%`; };
  d.onpointermove = mv; d.onpointerup = async () => { d.onpointermove = d.onpointerup = null; m.hidden = true; if (!box) return; const s = await act({ op: "crop", i: V.pdf, page: V.pg, box }); if (s) { V.src = "ph"; V.sel = s.got; ui(); $("src").scrollTop = 1e6; say("잘라 낸 그림을 사진에 넣었습니다. 끌어서 놓거나 [여기에 넣기]를 누르세요."); } };
});

/* ------------------------------------------------ 가운데: 목록 · 입력칸 */
function list() {                                                 // [갈 곳, 글, 오른쪽 글, 색]
  const need = g => S.miss.filter(m => m[0] == g).length, mk = n => n ? [`${n}개 빠짐`, "ng"] : ["", ""];
  if (V.gr == "item") return S.items.filter(x => V.fl == "all" || (V.fl == "un" ? !x.rate : x.rate == "보완")).map(x => [x.id, `${x.no}. ${x.n}`, x.rate || "미입력", x.rate == "보완" ? "ng" : x.rate ? "ok" : "", x.ph.length]);
  if (V.gr == "con") return S.cons.map(c => ["c:" + c.id, c.n, c.me ? "직접 씀" : "자동", ""]);
  return [["i:info", "보고서 정보", ...mk(need("i:info"))], ["i:org", "점검기관", ...mk(need("i:org"))], ["i:men", "참여기술진", ...mk(need("i:men"))], ["x-map", "위치도", ...mk(need("x-map"))], ["x-view", "전경사진", ...mk(need("x-view"))],
    ...S.old.map(o => [o.id, `지난 보완: ${o.n}`, o.fix || "확인 필요", o.fix ? "ok" : "ng"]), ...S.acts.map(a => [a.id, `조치 확인서: ${a.n}`, "", ""]), ...(S.sheets.length ? [["i:sheet", "측정값 표", ...mk(need("i:sheet"))]] : []), ["i:refs", "붙임 서류", `${S.refs.reduce((n, r) => n + r.files.length, 0)}개`, ""]];
}
const pics = (L, g, off = 1) => L.map((f, n) => `<div class="lk"><img src="${img(f)}" alt=""><span class="g">${off && L.length > 1 && !n ? "대표사진" : ""}</span>${off && n ? `<button data-a='first:${E(JSON.stringify([g, n]))}'>대표로</button>` : ""}<button data-a='off:${E(JSON.stringify([g, n]))}'>빼기</button></div>`).join("");
const dz = (a, t = "사진을 여기에 끌어 놓거나") => `<div class="dz">${t}<br><button data-a='file:${E(JSON.stringify(a))}' style="margin-top:6px">PC에서 고르기</button></div>`;
const area = (id, q, t, x, rows, tag = "") => `<label for="${id}">${t} ${tag}</label><textarea id="${id}" data-q='${E(JSON.stringify(q))}' rows="${rows}">${E(x)}</textarea>`;
const line = (id, b, t, x) => `<label for="${id}">${t}</label><input id="${id}" data-q='${E(JSON.stringify({ op: "put", b }))}' value="${E(x)}">`;
const mine = (me, b, on = 1) => me ? `<span class="tag me">직접 씀</span> <button data-a="auto:${E(b)}">자동 글로</button>` : on ? '<span class="tag">자동 글</span>' : "";
function form() {
  const g = V.go, x = item(g), c = S.cons.find(c => "c:" + c.id == g), o = S.old.find(o => o.id == g), a = S.acts.find(a => a.id == g), F = S.fields.find(f => f[0] == g);
  if (x) return `<h2>${x.no}. ${E(x.n)}</h2><small>${E(x.q)}</small><div class="rt">${RT.map(r => `<button data-a="rate:${r}" aria-pressed="${x.rate == r}">${r}</button>`).join("")}</div>${x.rate == "보완" ? area("f1", { op: "note", i: g }, "보완할 내용", x.note, 2) + area("f2", { op: "put", b: "f:" + g }, "조치 방법", x.fix, 1) : ""}${area("f3", { op: "put", b: "t:" + g }, "조사 결과", x.text, 3, mine(x.me, "t:" + g, x.rate))}<label>사진 ${x.ph.length}장</label>${pics(x.ph, g)}${dz(spot())}`;
  if (c) return `<h2>${E(c.n)}</h2>${area("f1", { op: "put", b: g }, g == "c:care" ? "한 줄이 한 항목입니다" : "보고서에 들어가는 글", c.x, 11, mine(c.me, g))}`;
  if (o) return `<h2>${E(o.n)}</h2><small>지난 지적: ${E(o.was)}</small><div class="rt" style="grid-template-columns:1fr 1fr">${[["조치됨", "조치됨"], ["아직", "조치 안 됨"]].map(([v, t]) => `<button data-a="fixed:${v}" aria-pressed="${o.fix == v}">${t}</button>`).join("")}</div><label>지난 사진</label>${o.before ? pics([o.before], g).replace(/\[(.*?),0\]/g, '[$1,&quot;before&quot;]') : ""}<button data-a='file:${E(JSON.stringify([g, "before"]))}'>${o.before ? "바꾸기" : "PC에서 고르기"}</button><label>이번(조치 뒤) 사진</label>${pics(o.ph, g)}${dz(spot())}<small>비워 두면 이번 점검 항목의 대표사진이 들어갑니다.</small>`;
  if (a) return `<h2>조치 확인서</h2><small>${E(a.n)}<br>비워 두면 시공자가 적고 사진을 붙이는 빈칸으로 나옵니다.</small>${line("f1", g + ":day", "조치한 날", a.day)}${line("f2", g + ":who", "확인한 사람", a.who)}${[["before", "조치 전 사진"], ["after", "조치 후 사진"]].map(([k, t]) => `<label>${t}</label>${a[k] ? `<div class="lk"><img src="${img(a[k])}" alt=""><span class="g"></span><button data-a='off:${E(JSON.stringify([g, k]))}'>빼기</button></div>` : ""}<button data-a='file:${E(JSON.stringify([g, k]))}'>PC에서 고르기</button>`).join("")}`;
  if (/^x-/.test(g)) return `<h2>${g == "x-map" ? "위치도" : "전경사진"}</h2>${S.front[g] ? pics([S.front[g]], g, 0) : ""}${dz([g, 0])}`;
  if (g == "i:refs") return `<h2>붙임 서류</h2><small>PDF나 그림을 붙이면 보고서 맨 뒤에 한 쪽씩 들어가고 목차에도 나옵니다.</small>${S.refs.map((r, i) => `${line("r" + i, "ref:" + i, `자료 ${i + 1}`, r.n)}${r.files.map((f, j) => `<div class="lk"><span class="g">${E(f.name)} (${f.n}쪽)</span><button data-a="ref:off|${i}|${j}">빼기</button></div>`).join("")}<div class="lk"><button data-a="ref:file|${i}">파일 붙이기</button><button data-a="ref:del|${i}">자료 빼기</button></div>`).join("")}<p><button data-a="ref:add">+ 자료</button></p>`;
  if (g == "i:sheet") return `<h2>측정값 표</h2><small>값은 오른쪽 보고서의 표에 바로 적습니다. 비워 둔 줄은 빈칸으로 나옵니다.</small>${S.sheets.map(n => `<div class="lk"><span class="g">${E(n)}</span><button data-a="sheet:${E(n)}">+ 줄</button></div>`).join("")}`;
  if (F) return `<h2>${{ "i:info": "보고서 정보", "i:org": "점검기관", "i:men": "참여기술진" }[g]}</h2><small>비워 두면 보고서에 ○○○○로 나옵니다.</small>${F[1].map(([b, t, v], i) => line("f" + i, b, t, v)).join("")}${g == "i:men" ? S.men.map((m, i) => `<label>참여기술자 ${i + 1}</label><div class="lk"><b class="g">${E(m.n || "이름 없음")}</b>${i ? `<button data-a="man:up|${i}">위로</button>` : ""}<button data-a="man:del|${i}">빼기</button></div>${line(`n${i}`, `m:${i}:n`, "이름", m.n)}${line(`l${i}`, `m:${i}:lic`, "자격", m.lic || "")}${line(`w${i}`, `m:${i}:work`, "담당", m.work || "")}`).join("") + `<p style="display:flex;gap:6px;flex-wrap:wrap"><button data-a="man:new|">+ 참여기술자</button>${S.people.map(n => `<button data-a="man:new|${E(n)}">+ ${E(n)}</button>`).join("")}</p>` : ""}`;
  return "";
}
/* 입력칸에서 친 글: 종이로 바로 */
let ft = null, fq = null, fn = 0, fc = false;
const fsend = () => { clearTimeout(ft); if (!fq) return; const q = fq; fq = null; act(q); };
$("fm").addEventListener("focusin", () => fn++);
$("fm").addEventListener("compositionstart", () => fc = true); $("fm").addEventListener("compositionend", () => fc = false);
$("fm").addEventListener("input", e => { const q = e.target.dataset.q; if (!q) return; fq = { ...JSON.parse(q), x: e.target.value, c: "f" + fn }; clearTimeout(ft); if (!/^(r:act|i:date)$|:day$/.test(fq.b || "")) ft = setTimeout(fsend, 500); });
$("fm").addEventListener("focusout", () => { fsend(); setTimeout(ui); });

/* ------------------------------------------------ 메뉴 · 위쪽 */
const B = (a, t, x = "") => `<button data-a="${a}" ${x}>${t}</button>`, bar = '<i class="v"></i>';
const TL = {
  fmt: () => `<select id="ff" aria-label="글꼴"><option value="">맑은 고딕</option><option>바탕</option><option>돋움</option></select><select id="fz" aria-label="글자 크기"><option value="">크기</option>${[8, 9, 10, 11, 12, 13, 14, 16, 18, 22, 28].map(x => `<option>${x}</option>`).join("")}</select>${B("s:b", "<b>가</b>", 'title="굵게 Ctrl+B"')}${B("s:i", "<i>가</i>", 'title="기울임 Ctrl+I"')}${B("s:u", "<u>가</u>", 'title="밑줄 Ctrl+U"')}${B("s:c=#b42318", "빨강", 'style="color:#b42318"')}${B("s:c=#1f3a5f", "남색", 'style="color:#1f3a5f"')}${B("s:c=#111111", "검정")}${bar}${B("al:LEFT", "왼쪽")}${B("al:CENTER", "가운데")}${B("al:RIGHT", "오른쪽")}${B("al:JUSTIFY", "양쪽")}${bar}${B("lh:-0.2", "줄 좁게")}${B("lh:0.2", "줄 넓게")}${bar}${B("ind:1", "들여쓰기")}${B("ind:-1", "내어쓰기")}${B("para", "문단 모양")}${bar}${B("reset", "처음 글로")}`,
  ins: () => `${B("add:h2", "제목")}${B("add:h3", "작은 제목")}${B("add:body", "문단")}${B("add:table", "표")}${B("add:pic", "고른 사진")}${bar}${["※", "·", "○", "℃", "±", "φ", "㎡", "→"].map(c => B("ch:" + c, c)).join("")}${bar}${B("brk:1", "다음 쪽으로")}${B("brk:0", "앞쪽에 잇기")}${B("mv:-1", "위로")}${B("mv:1", "아래로")}${bar}${B("del", "지우기")}`,
  tbl: () => `${B("tb:r+", "아래에 줄 추가")}${B("tb:r-", "줄 지우기")}${bar}${B("tb:c+", "오른쪽에 칸 추가")}${B("tb:c-", "칸 지우기")}${bar}${B("tb:w+", "칸 넓게")}${B("tb:w-", "칸 좁게")}${bar}${B("tb:mr", "고른 칸 합치기", 'title="합칠 칸을 끌어서 고른 뒤 누릅니다"')}${B("tb:mg", "오른쪽과 합치기")}${B("tb:md", "아래와 합치기")}${B("split", "칸 나누기", 'title="합친 칸은 처음 칸으로, 보통 칸은 줄 수와 칸 수를 정해 나눕니다"')}${bar}${B("tb:bg=#fff4cc", "노란 바탕")}${B("tb:bg=#eaf0f7", "하늘 바탕")}${B("tb:bg", "바탕 없음")}${bar}${B("tb:auto", "처음 표로")}${B("del", "표 지우기")}${bar}${B("brk:1", "다음 쪽으로")}${B("brk:0", "앞쪽에 잇기")}${B("mv:-1", "위로")}${B("mv:1", "아래로")}`,
  pic: () => `${B("size:12", "크게")}${B("size:-12", "작게")}${B("nopic", "보고서에서 빼기")}<small>종이의 사진을 누른 뒤 씁니다. 왼쪽 사진을 그 위에 끌어 놓으면 바뀝니다.</small>`,
  toc: () => `${B("toc:here", "목차로 가기")}${bar}${B("toc:add", "아래에 줄 추가")}${B("toc:del", "이 줄 빼기")}${B("toc:lv", "큰 줄 · 작은 줄")}${B("reset", "처음 글로")}${bar}${B("toc:put", "누른 글을 목차에 넣기")}${S.tocn ? bar + B("toc:auto", "목차 처음대로") : ""}<small>목차의 글과 번호는 눌러서 바로 고칩니다. 안 고친 줄은 제목을 따라 저절로 바뀝니다.</small>`,
  pag: () => `${B("pgadd", "뒤에 쪽 추가")}${B("pgdel", "이 쪽 지우기")}${S.gone ? B("revive", `지운 것 ${S.gone}개 되살리기`) : ""}${bar}${B("paper:mar", "쪽 여백")}${B("paper:hf", "머리말 · 꼬리말")}${B("paper:no", "쪽 번호")}`,
};
function ribbon() { inner($("mnu"), [["fmt", "서식"], ["ins", "입력"], ["tbl", "표"], ["pic", "그림"], ["pag", "쪽"], ["toc", "목차"]].map(([k, t]) => `<button data-a="mn:${k}" aria-pressed="${V.mn == k}">${t}</button>`).join("")); inner($("tl"), TL[V.mn]()); }
$("tl").addEventListener("change", e => { const k = e.target.id == "ff" ? "f" : "z", v = e.target.value; const p = last?.isConnected && sel; if (p) place(last, ...p); shape(k, k == "z" ? +v : v); if (k == "z") e.target.value = ""; });
let sel = null; document.addEventListener("selectionchange", () => { const e = cur(); if (e) sel = where(e); });
function zoom() { const v = +$("zm").value, w = 794, room = cv.clientWidth - 30; cv.style.setProperty("--z", 1); for (const D of DOM) D.node.style.zoom = v ? v / 100 : Math.min(1.35, Math.max(0.5, room / w)); }
addEventListener("resize", zoom); $("zm").addEventListener("change", zoom); $("toc").addEventListener("change", e => { goPage(+e.target.value); });
function ui() {
  if (!S) return; aiChip(); const n = S.items.filter(x => x.rate).length, c = k => S.items.filter(x => x.rate == k).length, fin = V.m == "fin";
  $("mn").classList.toggle("fin", fin); $("m1").ariaPressed = !fin; $("m2").ariaPressed = fin;
  document.title = S.title + " - 정기점검 보고서"; $("ti").textContent = S.title; $("ts").textContent = `점검일 ${S.act.replace(/-/g, ".")}${S.demo ? "  (연습)" : ""}`;
  $("dn").textContent = `완료 ${n}/${S.items.length}`; $("br").style.width = n / S.items.length * 100 + "%"; $("c1").textContent = "양호 " + c("양호"); $("c2").textContent = "보완 " + c("보완");
  $("lb").textContent = S.miss.length ? `남은 일 ${S.miss.length}` : "남은 일 없음"; inner($("left"), S.miss.map(([g, t]) => `<button data-a="go:${E(g)}">${E(t)}</button>`).join("") || '<p class="note" style="padding:8px">모두 채웠습니다.</p>');
  $("un").disabled = !S.undo; $("re").disabled = !S.redo; $("db").textContent = S.state == "완료" ? "완료됨 (다시 고치기)" : "완료로 표시"; saved();
  for (const b of document.querySelectorAll('[data-a^="src:"],[data-a^="fl:"],[data-a^="gr:"]')) { const [k, v] = b.dataset.a.split(":"); b.ariaPressed = V[k] == v; }
  $("flb").hidden = V.gr != "item"; const page = +$("toc").value; inner($("toc"), `<option value="1">목차로 가기</option>${S.toc.map(([t, lv, p]) => `<option value="${p}">${lv > 1 ? "\u00a0\u00a0" : ""}${E(t)}  (${p}쪽)</option>`).join("")}`); if (page) $("toc").selectedIndex = 0;
  srcs(); const L = list();
  inner($("its"), L.map(([g, t, r, k, p]) => `<button class="row" data-a="go:${E(g)}" data-go="${E(g)}" ${V.go == g ? 'aria-current="true"' : ""}><span>${E(t)}</span>${p == null ? "" : `<small>사진 ${p}</small>`}<b class="${k}">${E(r)}</b></button>`).join("") || '<p class="note" style="padding:12px">해당하는 항목이 없습니다.</p>');
  const f = $("fm"), a = document.activeElement; if (!(f.contains(a) && a.dataset.q && f.dataset.go == V.go)) { inner(f, form()); if (f.dataset.go != V.go) { f.dataset.go = V.go; f.scrollTop = 0; } for (const x of f.querySelectorAll("textarea,input")) if (x.value != x.defaultValue && x != a) x.value = x.defaultValue; }
  ribbon(); for (const D of DOM) if (!D.node.style.zoom) { zoom(); break; }
}

/* ------------------------------------------------ AI와 작업 */
let G = null, poll = null, draft = "";
async function aiCall(k, q = {}) { try { const r = await answer(await send("/api/ai/" + k, q)); if (r.state) take(r.state); aiShow(r.ai || r); if (r.say) say(r.say, 6000); } catch (e) { say(e.message, 6000); } }
async function aiLoad() { try { aiShow(await answer(await fetch("/api/ai"))); } catch (e) { say(e.message, 6000); } }
/* 연결 고르기 · 구독 연결이 아직 안 된 때의 안내 */
const AIS = [["claude", "내 Claude 구독", "Pro · Max. 이 PC의 Claude Code로 묻고 구독 한도에서 씁니다. 학습은 계정 설정에서 끕니다"], ["codex", "내 ChatGPT 구독", "Plus · Pro. 이 PC의 Codex로 묻고 구독 한도에서 씁니다. 학습은 계정 설정에서 끕니다"], ["key", "Claude API 키", "구독과 별도로 쓴 만큼 요금이 나옵니다. 보낸 내용은 학습에 쓰이지 않습니다"], ["local", "로컬 AI", "이 PC 안에서만 돌아 보고서가 밖으로 나가지 않습니다. 무료지만 위의 것보다 서툴고, 그래픽카드가 없으면 느립니다"]];
const aiPick = g => `<b>어떤 연결로 쓸까요?</b>${AIS.map(([k, n, t]) => `<button class="pk" data-a="aiuse:${k}" aria-pressed="${g.eng == k}"><b>${n}</b><small>${t}</small></button>`).join("")}${g.eng ? `<p class="note">다른 연결로 바꾸면 대화는 새로 시작합니다. 보고서는 그대로입니다.</p><button data-a="aiset">그대로 두기</button>` : ""}`;
/* 로컬 AI: 모델 목록 · 받기 */
const gb = n => (n / 1e9).toFixed(1) + "GB", FIT = { good: ["이 PC에 무난함", "ok"], slow: ["되지만 느림", ""], no: ["메모리가 모자람", "ng"] };
const aiLocal = g => {
  const L = g.local, J = L.job, sp = L.spec;
  if (J.on) return `<b>${E(J.step)}</b><progress ${J.all && J.got ? `value="${J.got}" max="${J.all}"` : ""}></progress><p class="note" role="status">${J.all && J.got ? `${gb(J.got)} / ${gb(J.all)} (${Math.floor(J.got / J.all * 100)}%)` : "잠시 기다려 주세요"}. 이 칸을 닫고 다른 일을 해도 됩니다. StrCAD를 끄면 멈추고, 다음에 이어서 받습니다.</p><button data-a="aiquit">그만두기</button>`;
  return `<b>로컬 AI 모델을 골라 주세요</b><p class="note">누르면 실행기(Ollama, 무료, 처음 한 번 약 2GB)와 모델을 받아 설치까지 합니다. 이 PC: 메모리 ${sp.ram}GB, ${sp.vram > 1 ? `그래픽 메모리 ${sp.vram}GB` : "따로 단 그래픽카드 없음"}, 빈자리 ${sp.disk}GB</p>${J.err || g.link.why ? `<p class="note ng" role="alert">${E(J.err || g.link.why)}</p>` : ""}<div class="ml">${L.models.map(m => `<div class="md2"><div><b>${m.n}</b> ${m.best ? '<span class="tag">권함</span>' : ""} <small class="${FIT[m.fit][1]}">${FIT[m.fit][0]}</small></div><small>${m.t}</small><small>${m.gb}GB · ${m.by} · 그래픽 메모리 ${m.vram}GB 이상, 없으면 메모리 ${m.ram}GB 이상</small><div class="bt">${m.have ? (L.now == m.id && g.link.ok ? '<span class="tag">쓰는 중</span>' : `<button class="p" data-a="aipick:${m.id}">이것으로 쓰기</button>`) + `<button data-a="aidrop:${m.id}">지우기</button>` : `<button ${m.best ? 'class="p"' : ""} data-a="aipull:${m.id}">받아서 설치</button>`}</div></div>`).join("")}</div><div class="bt">${g.ready ? '<button data-a="ailoc">닫기</button>' : ""}<button data-a="aiset">다른 연결</button></div>`;
};
/* 이름 가리기: 가린 말 목록 · 더 가릴 말 · 보낼 글 미리 보기 */
const aiVeil = g => `<b>이름 가리고 보내기</b><label class="ck"><input type="checkbox" id="vo" data-a="aiveilon" ${g.veil.on ? "checked" : ""}> 이름, 현장, 회사, 건물, 주소, 연락처를 가림</label><p class="note">가린 말은 이 PC에만 있고, AI의 답이 오면 원래대로 되돌립니다. 보고서 정보에 적지 않은 이름은 놓칠 수 있으니 아래에 적어 주세요. 사진 속 글씨는 가려지지 않습니다.</p>${g.veil.on ? `<div class="tw"><table>${g.veil.list.map(([k, w]) => `<tr><td>${E(k)}</td><td>${E(w)}</td></tr>`).join("") || "<tr><td>아직 없음</td></tr>"}</table></div>` : ""}<label class="note" for="vw">더 가릴 말 (한 줄에 하나, 다음 보고서에도 씀)</label><textarea id="vw" rows="3">${E(g.veil.words.join("\n"))}</textarea><div class="bt"><button class="p" data-a="aiwords">저장</button><button data-a="aipeek">보낼 글 미리 보기</button><button data-a="aiveil">닫기</button></div>`;
const aiLink = g => {
  if (g.eng == "local") return !g.local || g.link.wait && !g.local.job.on ? '<p class="note" role="status">로컬 AI를 확인하는 중…</p>' : aiLocal(g);
  const L = g.link, cl = g.eng == "claude", n = cl ? "Claude Code" : "Codex", who = cl ? "Claude" : "ChatGPT", co = cl ? "Anthropic" : "OpenAI", quit = '<button data-a="aiquit">그만두기</button>';
  if (L.doing == "install") return `<p class="note" role="status">${n}를 설치하는 중… 몇 분 걸릴 수 있습니다.</p>${quit}`;
  if (L.doing == "login") return `<b>브라우저에서 로그인해 주세요</b><p class="note" role="status">${co}의 로그인 화면이 열립니다. 끝나면 여기로 돌아오세요. 저절로 이어집니다.</p><p class="note">함께 열린 검은 창은 로그인이 끝나면 닫힙니다. 브라우저가 열리지 않거나 코드가 나오면 그 창의 안내를 따라 주세요.</p>${quit}`;
  if (L.wait || !L.need) return `<p class="note" role="status">${n} 연결을 확인하는 중…</p>`;
  const [h, t, k, b] = { install: [`${who} 구독을 쓰려면 ${n}가 필요합니다`, `${co}가 만든 무료 프로그램입니다. 아래 단추를 누르면 공식 설치 파일을 받아 이 PC에 설치합니다.`, "aiinstall", "설치하기"], login: [`${who}에 로그인해 주세요`, "", "ailogin", "로그인하기"], update: [`${n}를 새 버전으로 바꿔 주세요`, "연결 상태를 읽지 못했습니다. 아래 단추를 누르면 새 버전을 설치합니다.", "aiinstall", "새로 설치하기"] }[L.need];
  const warn = L.need != "login" ? "" : `<ul class="wn"><li>${cl ? "Pro나 Max 구독이 있는 계정으로 로그인하세요. 무료 계정으로는 쓸 수 없습니다." : "ChatGPT Plus나 Pro 구독이 있는 계정으로 로그인하세요."}</li><li>비밀번호는 ${co}의 화면에만 넣습니다. StrCAD는 로그인 정보를 보거나 저장하지 않습니다.</li><li>로그인하면 계정 설정에서 학습을 꺼 주세요. 다음 화면에서 바로 열 수 있습니다.</li><li>여럿이 쓰는 PC라면 로그인이 남아 다른 사람도 이 구독을 쓸 수 있습니다.</li></ul>`;
  return `<b>${h}</b>${L.why ? `<p class="note ng">${E(L.why)}</p>` : ""}${t ? `<p class="note">${t}</p>` : ""}${warn}<div class="bt"><button class="p" data-a="${k}">${b}</button><button data-a="aicheck">다시 확인</button><button data-a="aiset">다른 연결</button></div>${L.cmd ? `<details><summary>단추가 안 되면 직접 하기</summary><p class="note">시작 메뉴에서 PowerShell을 열고 아래 글을 붙여 넣은 뒤 [다시 확인]을 눌러 주세요.</p><code>${E(L.cmd)}</code><button data-a="aicopy">복사</button></details>` : ""}`;
};
const aiAsk = g => `<b>사진 ${g.ask.n}장을 보낼까요?</b><p class="note">${g.veil.on ? "사진 속 간판, 현판, 얼굴, 차 번호는 가려지지 않습니다. 보내면 안 되는 사진은 눌러서 빼 주세요." + (g.ask.list.some(x => !x.on) ? " 위치도와 전경사진은 처음부터 빼 두었습니다." : "") : "보내지 않을 사진은 눌러서 빼 주세요."}</p><div class="pks">${g.ask.list.map(x => `<button data-a="aipk:${x.p}" aria-pressed="${pkOn(x)}" title="${E(x.t)}"><img src="${img(x.f)}" alt="${E(x.t)}"><small>${E(x.t)}</small></button>`).join("")}</div><div class="bt"><button class="p" data-a="aiok:1">고른 ${g.ask.list.filter(pkOn).length}장 보내기</button><button data-a="aiok:0">안 보냄</button></div>`;
let pk = {}; const pkOn = x => pk[x.p] ?? x.on;
/* 고른 사진을 물음과 함께 보내기 */
const aiPic = () => { const f = V.sel || new URLSearchParams(document.querySelector("td.pic.on img")?.getAttribute("src")?.split("?")[1]).get("f") || ""; return f && f != V.nopic && S?.photos.some(p => p.f == f) ? f : ""; };
const aiChip = () => { const e = $("ap"), f = aiPic(); if (e) inner(e, f ? `<img src="${img(f)}" alt=""><span>고른 사진도 함께 보냅니다${G?.veil.on ? " (사진 속 글씨는 안 가려짐)" : ""}</span><button data-a="ainopic">빼기</button>` : '<small>사진을 누르고 물으면 그 사진도 함께 보냅니다</small>'); };
/* 카드 하나 */
const aiCard = e => `<div class="ed${e.state ? " f" : ""}"><b><span class="tag">${E(e.what)}</span> ${E(e.where)}</b>${e.old ? `<div class="o${e.gone ? " x" : ""}">${E(e.old)}</div>` : ""}${e.pic ? `<img src="${img(e.pic)}" alt="">` : ""}${e.rows.length ? `<div class="tw"><table>${e.rows.map(r => `<tr>${r.map(c => `<td>${E(c)}</td>`).join("")}</tr>`).join("")}</table></div>` : ""}${e.new ? `<div class="n">${E(e.new)}</div>` : ""}${e.why ? `<small>${E(e.why)}</small>` : ""}${e.note ? `<small>${E(e.note)}</small>` : ""}${e.late ? `<div class="lt" role="alert"><b>${E(e.late)}</b>${e.now ? `<small>지금 내용</small><div class="o">${E(e.now)}</div>` : ""}${e.can && e.now ? "<span>그래도 이 제안대로 할까요?</span>" : ""}</div>` : ""}<div class="bt">${e.state ? `<span class="tag">${e.state == "done" ? "적용함" : "안 씀"}</span>` : `${e.late && !e.can ? "" : e.late ? `<button class="p" data-a="aiforce:${e.n}">그래도 하기</button>` : `<button class="p" data-a="aiapply:${e.n}">적용</button>`}<button data-a="aiskip:${e.n}">안 씀</button>`}${e.id ? `<button data-a="aisee:${E(e.id)}">자리 보기</button>` : ""}</div></div>`;
/* 구독 계정의 학습 설정 (이 프로그램이 대신 끄거나 확인할 수 없음) */
const AIOFF = { claude: ["https://claude.ai/settings/data-privacy-controls", "Claude 설정의 개인정보 보호에서 'Help improve our AI models'"], codex: ["https://chatgpt.com/#settings/DataControls", "ChatGPT 설정의 데이터 제어에서 '모두를 위한 모델 개선(Improve the model for everyone)'"] };
const aiGate = g => { const o = !g.link.api && AIOFF[g.eng]; return `<b>보고서 내용이 PC 밖으로 나갑니다</b><p class="note">요청할 때마다 이 보고서의 글 전체를 ${E(g.to)}에 보냅니다. ${g.veil.on ? "이름, 현장, 회사, 건물, 주소, 연락처는 [현장명1] 같은 표시로 바꿔서 보냅니다. 사진 속 글씨와 보고서 정보에 없는 이름은 가리지 못할 수 있습니다." : "이름 가리기를 꺼 두어 현장 이름과 사람 이름도 들어 있습니다."} 사진은 직접 골라 보내거나, 필요할 때 어느 사진인지 물어보고 보냅니다.</p><button data-a="aiveil">무엇을 가리는지 보기</button>${o ? `<p class="note"><b>학습에 쓰이지 않게 하려면</b> ${o[1]} 항목을 꺼 주세요. 계정에 거는 설정이라 StrCAD가 대신 끄거나 확인할 수 없습니다.</p><a class="btn" href="${o[0]}" target="_blank" rel="noopener">학습 설정 열기</a>` : g.eng == "key" ? '<p class="note">API 키로 보낸 내용은 따로 동의하지 않는 한 AI 학습에 쓰이지 않습니다.</p>' : '<p class="note">구독이 아닌 연결입니다. 학습에 쓰이는지는 그 계정의 약관을 확인해 주세요.</p>'}<div class="bt"><button class="p" data-a="aiagree">${o ? "껐습니다, 계속" : "알겠습니다"}</button><button data-a="aiset">다른 연결</button></div>`; };
function aiShow(g) {
  const sent = G && !G.busy && g.busy, end = $("al").scrollHeight - $("al").scrollTop - $("al").clientHeight < 60; if ($("aq") && !sent) draft = $("aq").value; if (sent) draft = ""; G = g; clearTimeout(poll); if (!g.ask) pk = {}; if (g.busy && !g.ask || g.link.wait || g.local?.job.on) poll = setTimeout(aiLoad, 600);
  const Q = ["2장 외관조사 결론을 깔끔하게 다듬어줘", "외관조사 사진을 모두 보고 조사 결과를 의견으로 써줘", "종합결론 뒤에 보완 항목을 정리한 표를 넣어줘", "종합결론에 빠진 내용이 있는지 봐줘"];
  inner($("al"), (g.msgs.length ? "" : `<p class="note">이 보고서를 보고 답하거나 글, 표, 사진, 장, 쪽을 넣고 고치고 뺍니다. 바꿀 내용은 먼저 보여 드리고, [적용]을 눌러야 보고서에 들어갑니다.</p>${g.ready && g.agreed ? `<div class="qs">${Q.map(q => `<button data-a="aiask:${q}">${q}</button>`).join("")}</div>` : ""}`)
    + g.msgs.map(m => (m.t ? `<div class="mg ${m.r}">${m.pic ? `<img src="${img(m.pic)}" alt="고른 사진">` : ""}${E(m.t)}</div>` : "") + (m.edits || []).map(aiCard).join("") + ((n, l) => (n > 1 ? `<button class="p" data-a="aiapply:all:${m.n}">${n}개 모두 적용</button>` : "") + (l > 1 ? `<button data-a="aiforce:all:${m.n}">바뀐 ${l}개도 모두 제안대로 하기</button>` : ""))((m.edits || []).filter(e => !e.state && !e.late).length, (m.edits || []).filter(e => !e.state && e.late && e.can).length) + (m.cost ? `<small>이번 요청의 요금 약 $${m.cost.toFixed(2)}</small>` : "")).join("") + (g.busy && !g.ask ? `<p class="note" role="status">${E(g.note || "생각하는 중")}…</p>` : ""));
  if (end) $("al").scrollTop = 1e6;
  if (V.aiveil && !g.busy && g.eng && !g.inside && !V.aiset) { if ($("ab").querySelector("#vw") && document.activeElement?.id == "vw") return; inner($("ab"), aiVeil(g)); return; }
  inner($("ab"), !g.eng || V.aiset ? aiPick(g) : g.eng == "local" && V.ailoc && !g.link.wait ? aiLocal(g) : g.eng != "key" && !g.ready ? aiLink(g) : !g.ready ? `<b>Claude API 키를 넣어 주세요</b><p class="note">console.anthropic.com 에서 만듭니다. 이 PC에만 저장하고, 쓴 만큼 그 계정에 요금이 나옵니다.</p><input id="ak" type="password" placeholder="sk-ant-…" autocomplete="off"><div class="bt"><button class="p" data-a="aikey">저장</button><button data-a="aiset">다른 연결</button></div>`
    : !g.agreed ? aiGate(g)
      : g.ask ? aiAsk(g)
        : `<div id="ap"></div><textarea id="aq" rows="3" placeholder="예: 2.4 결론 문구를 깔끔하게 수정해줘" aria-label="AI에게 할 말"></textarea>${g.busy ? '<button data-a="aistop">멈추기</button>' : '<button class="p" data-a="aiask">보내기</button>'}<div class="lk2"><small>${E(g.eng == "key" ? "Claude API 키 · 쓴 만큼 요금" : g.link.plan + (g.link.api ? " · 쓴 만큼 요금" : ""))}</small>${g.busy ? "" : (g.eng == "local" ? '<button data-a="ailoc">모델 바꾸기</button>' : `<button data-a="aiveil">이름 가림 ${g.veil.on ? "켬" : "끔"}</button>`) + '<button data-a="aiset">연결 바꾸기</button>'}</div>`);
  if ($("aq") && $("aq").value != draft && document.activeElement != $("aq")) $("aq").value = draft; if (sent && $("aq")) $("aq").value = ""; aiChip();
}
$("ab").addEventListener("keydown", e => { if (e.key == "Enter" && !e.shiftKey && !e.isComposing) { if (e.target.id == "aq" && !G.busy) { e.preventDefault(); A.aiask(""); } if (e.target.id == "ak") A.aikey(); } });

/* ------------------------------------------------ 시작 */
queue(async () => { const s = await answer(await fetch("/api/state")); S = s; V.go = (S.items.find(x => !x.rate) || S.items[0]).id; render(); zoom(); });
let lost = 0; const ping = async () => { try { if (!(await fetch("/api/ping")).ok) throw 0; lost = 0; } catch { if (++lost == 2) document.body.innerHTML = '<p style="margin:auto;text-align:center;font-size:16px">편집을 마쳤습니다. 고친 것은 저장되어 있습니다.<br>이 창을 닫아 주세요.</p>'; } };
setInterval(ping, 4000);
addEventListener("pagehide", () => { navigator.sendBeacon("/api/bye", ""); });
addEventListener("pageshow", e => { if (e.persisted) location.reload(); });
addEventListener("beforeunload", e => { if (dirty || fq || busy) { commit(); fsend(); e.preventDefault(); } });
}
