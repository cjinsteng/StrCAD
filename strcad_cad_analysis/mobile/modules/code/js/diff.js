// 기준확인 — 두 판 글 비교 (문장 단위). 빠진 문장 = 빨강 줄긋기, 새 문장 = 초록
"use strict";
window.CDIFF = (function () {
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const key = (s) => s.replace(/\s+/g, "");
  // 문장 나누기: 줄 바꿈 · "다." · "(1)" 같은 항 번호 앞
  function split(t) {
    return (t || "").replace(/\r/g, "").split(/\n+|(?<=다\.)\s+|(?<=\.)\s+(?=\(\d+\))|\s+(?=\(\d+\)\s)/).map((s) => s.trim()).filter(Boolean);
  }
  function lcs(a, b) {
    const n = a.length, m = b.length, L = Array.from({ length: n + 1 }, () => new Int16Array(m + 1));
    for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) L[i][j] = key(a[i]) === key(b[j]) ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
    const out = []; let i = 0, j = 0;
    while (i < n && j < m) { if (key(a[i]) === key(b[j])) { out.push(["=", b[j]]); i++; j++; } else if (L[i + 1][j] >= L[i][j + 1]) out.push(["-", a[i++]]); else out.push(["+", b[j++]]); }
    while (i < n) out.push(["-", a[i++]]); while (j < m) out.push(["+", b[j++]]);
    return out;
  }
  // 옛 글 → 새 글: {html, add, del, same}
  function diff(oldT, newT) {
    const ops = lcs(split(oldT).slice(0, 600), split(newT).slice(0, 600));
    let add = 0, del = 0;
    const html = ops.map(([o, s]) => { if (o === "+") add++; if (o === "-") del++; return o === "=" ? `<p>${esc(s)}</p>` : o === "+" ? `<p class="c-ins">${esc(s)}</p>` : `<p class="c-del">${esc(s)}</p>`; }).join("");
    return { html, add, del, same: !add && !del };
  }
  const same = (a, b) => key(a) === key(b);
  return { diff, split, same };
})();
