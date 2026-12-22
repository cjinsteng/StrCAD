// StrCAD 기준확인 — 원문 안에서 찾기 (CFIND)
// 글자 사이 띄어쓰기 · 줄바꿈은 무시하고 찾음 (PDF 글은 줄이 끊겨 있어서)
// paint(els, q)  : els 안 글에서 찾은 곳을 <mark class="c-hit"> 로 감싸고 그 목록을 돌려줌
// clear(root)    : 칠한 것 지우기     count(text, q): 글 안에 몇 번 있는지
"use strict";
const CFIND = (function () {
  const rx = (q) => {
    const cs = [...String(q).replace(/\s+/g, "")].map((c) => c.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
    return cs.length ? new RegExp(cs.join("\\s*"), "gi") : null;
  };
  function count(text, q) { const re = rx(q); if (!re || !text) return 0; return (String(text).match(re) || []).length; }
  function paint(els, q) {
    const re = rx(q), out = []; if (!re) return out;
    for (const el of els) {
      if (!el) continue;
      const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT); const ns = [];
      while (w.nextNode()) ns.push(w.currentNode);
      for (const n of ns) {
        const s = n.nodeValue; re.lastIndex = 0; let m, last = 0, frag = null;
        while ((m = re.exec(s))) {
          if (!m[0].length) { re.lastIndex++; continue; }
          frag = frag || document.createDocumentFragment();
          frag.append(s.slice(last, m.index));
          const mk = document.createElement("mark"); mk.className = "c-hit"; mk.textContent = m[0]; frag.append(mk); out.push(mk);
          last = m.index + m[0].length;
        }
        if (frag) { frag.append(s.slice(last)); n.replaceWith(frag); }
      }
    }
    return out;
  }
  function clear(root) {
    if (!root) return;
    root.querySelectorAll("mark.c-hit").forEach((m) => { const p = m.parentNode; m.replaceWith(...m.childNodes); if (p) p.normalize(); });
  }
  return { rx, count, paint, clear };
})();
