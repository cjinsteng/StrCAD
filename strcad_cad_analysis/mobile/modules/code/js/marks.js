// 기준확인 — 책갈피 · 형광펜 · 메모 (KV.marks, IndexedDB kv 에 저장)
//   한 개 = {id, kind:"bm"|"hl"|"memo", doc:문서 id, title:문서 이름, at:조항 번호(1부터)·쪽, label:조항 제목 · "12쪽", quote:고른 글, note:메모, color:"y"|"g", t:날짜}
//   화면 쪽:  CMARK.attach({root, doc, title, unitOf(node)→{at,label}, repaint})  글을 고르면 아래에 [형광펜 · 메모 · 책갈피] 줄
//             CMARK.paint(el, doc, at)  저장된 형광펜 · 메모를 그 조항(쪽) 글 위에 다시 칠하기
"use strict";
window.CMARK = (function () {
  const KV = CDB.KV;
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  let ctx = null, cur = null, sheetFn = null;
  const list = () => (KV.marks = KV.marks || []);
  const save = () => CDB.save("marks");
  const of = (doc) => list().filter((m) => m.doc === doc);
  const today = () => new Date().toISOString().slice(0, 10);

  // 글 고르면 나오는 줄
  const bar = document.createElement("div");
  bar.className = "c-selbar"; bar.hidden = true;
  bar.innerHTML = `<button data-mk="hl" data-c="y"><i class="c-sw y"></i>형광펜</button><button data-mk="hl" data-c="g"><i class="c-sw g"></i>초록</button><button data-mk="memo">메모</button><button data-mk="bm">책갈피</button><button data-mk="x" aria-label="닫기">✕</button>`;
  if (document.body) document.body.append(bar);
  bar.addEventListener("mousedown", (e) => e.preventDefault());       // 누를 때 고른 글이 풀리지 않게
  bar.addEventListener("click", (e) => {
    const b = e.target.closest("[data-mk]"); if (!b || !cur) return;
    const k = b.dataset.mk;
    if (k === "x") { hide(); return; }
    if (!STR.canWork()) { STR.toast("뷰어 상태입니다"); return; }
    if (k === "memo") { const c = cur; hide(); memoSheet(null, c); return; }
    add({ kind: k, color: b.dataset.c || "y", note: "" }, cur); hide();
    STR.toast(k === "bm" ? "책갈피를 넣었습니다" : "형광펜을 칠했습니다");
  });
  function hide() { bar.hidden = true; cur = null; const s = getSelection(); if (s) s.removeAllRanges(); }
  document.addEventListener("selectionchange", () => {
    const s = getSelection();
    if (!ctx || !ctx.root.isConnected || !s || s.isCollapsed || !s.rangeCount) { if (!bar.matches(":hover")) { bar.hidden = true; cur = null; } return; }
    const r = s.getRangeAt(0);
    if (!ctx.root.contains(r.commonAncestorContainer)) { bar.hidden = true; return; }
    const unit = ctx.unitOf(r.startContainer); const quote = s.toString().replace(/\s+/g, " ").trim().slice(0, 400);
    if (!unit || !quote) { bar.hidden = true; return; }
    cur = { unit, quote }; bar.hidden = false;
  });

  function add(m, c) {
    const x = { id: "m" + Date.now().toString(36) + Math.random().toString(36).slice(2, 5), doc: ctx.doc, title: ctx.title, at: c.unit.at, label: c.unit.label, quote: c.quote || "", t: today(), ...m };
    list().unshift(x); save(); if (ctx.repaint) ctx.repaint(); return x;
  }
  // 조항 제목 옆 책갈피 버튼 (글 고르지 않고)
  function toggleBm(doc, title, at, label) {
    if (!STR.canWork()) { STR.toast("뷰어 상태입니다"); return false; }
    const i = list().findIndex((m) => m.doc === doc && m.kind === "bm" && m.at === at && !m.quote);
    if (i >= 0) { list().splice(i, 1); save(); STR.toast("책갈피를 뺐습니다"); return false; }
    list().unshift({ id: "m" + Date.now().toString(36), kind: "bm", doc, title, at, label, quote: "", note: "", t: today() }); save(); STR.toast("책갈피를 넣었습니다"); return true;
  }
  const hasBm = (doc, at) => list().some((m) => m.doc === doc && m.kind === "bm" && m.at === at && !m.quote);

  function memoSheet(m, c) {
    const q = m ? m.quote : c.quote;
    sheetFn(`<h3>${m ? (m.kind === "memo" ? "메모" : m.kind === "bm" ? "책갈피" : "형광펜") : "메모 남기기"}</h3>
      ${q ? `<blockquote class="c-quote">${esc(q)}</blockquote>` : ""}<p class="m-muted">${esc((m || ctx).title)} · ${esc(m ? m.label : c.unit.label)}</p>
      <textarea class="m-input c-memo" id="mnote" placeholder="메모">${esc(m ? m.note : "")}</textarea>
      <div class="c-btns"><button class="m-btn ok" id="msave">저장</button>${m ? '<button class="m-btn" id="mdel">지우기</button>' : ""}<button class="m-btn" data-close>닫기</button></div>`);
    document.getElementById("msave").onclick = () => {
      if (!STR.canWork()) return STR.toast("뷰어 상태입니다");
      const note = document.getElementById("mnote").value.trim();
      if (m) { m.note = note; if (note && m.kind === "hl") m.kind = "memo"; save(); if (ctx && ctx.repaint) ctx.repaint(); }
      else add({ kind: "memo", color: "y", note }, c);
      sheetFn(null); STR.toast("저장했습니다");
    };
    const d = document.getElementById("mdel");
    if (d) d.onclick = () => { remove(m.id); sheetFn(null); };
  }
  function remove(id) { KV.marks = list().filter((x) => x.id !== id); save(); if (ctx && ctx.repaint) ctx.repaint(); STR.toast("지웠습니다"); }

  // 글 위에 칠하기: 띄어쓰기를 빼고 맞춰 찾은 뒤, 걸친 글 조각마다 <mark>
  function paint(el, doc, at) {
    if (!el) return;
    for (const m of of(doc)) if (m.at === at && m.quote && m.kind !== "bm") wrap(el, m);
    for (const m of of(doc)) if (m.at === at && m.quote && m.kind === "bm") wrap(el, m);
  }
  function wrap(el, m) {
    const tw = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, { acceptNode: (n) => (n.parentNode.closest("mark.c-mk") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT) });
    const map = []; let flat = "";
    for (let n = tw.nextNode(); n; n = tw.nextNode()) for (let i = 0; i < n.data.length; i++) if (!/\s/.test(n.data[i])) { map.push([n, i]); flat += n.data[i]; }
    const q = m.quote.replace(/\s+/g, ""); const k = flat.indexOf(q);
    if (k < 0 || !q) return false;
    const segs = new Map();
    for (let i = k; i < k + q.length; i++) { const [n, o] = map[i]; const s = segs.get(n) || [o, o]; s[1] = o; segs.set(n, s); }
    for (const [n, [a, b]] of segs) {
      const r = document.createRange(); r.setStart(n, a); r.setEnd(n, b + 1);
      const mk = document.createElement("mark"); mk.className = `c-mk ${m.kind} ${m.color || "y"}`; mk.dataset.mid = m.id;
      try { r.surroundContents(mk); } catch (e) { /* 걸친 글이 이상하면 건너뜀 */ }
    }
    return true;
  }
  // 칠한 곳을 누르면 메모 창
  document.addEventListener("click", (e) => {
    const mk = e.target.closest("mark.c-mk"); if (!mk || !getSelection().isCollapsed) return;
    const m = list().find((x) => x.id === mk.dataset.mid); if (m) memoSheet(m);
  });

  return {
    setSheet(fn) { sheetFn = fn; },
    attach(c) { ctx = c; }, detach() { ctx = null; bar.hidden = true; },
    paint, toggleBm, hasBm, of, list, remove, open: (m) => memoSheet(m),
  };
})();
