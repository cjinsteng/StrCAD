// StrCAD 부재검토 — 검토서 PDF 만들기 (외부 라이브러리 없음, 모든 부재 종류 공용)
// 방법: 검토서 내용 D (rv.js 머리말 참고) 를 A4 쪽 SVG 로 그림 → 캔버스에 옮겨 JPEG → 쪽마다 그림 한 장씩 담은 PDF 파일을 직접 씀.
//   글자는 기기 글꼴로 그려지므로 한글이 깨지지 않음. (글자를 선택 · 검색할 수는 없음)
//   내용 배치를 고치려면 pagesSvg(), 종이 크기 · 선명도는 PAGE · SCALE.
"use strict";
const REPORT = (function () {
  const PAGE = { w: 794, h: 1123 }, SCALE = 2.2, X0 = 56, X1 = PAGE.w - 56, TOP = 56, BOT = PAGE.h - 56;        // A4 (96dpi) · 캔버스 배율 · 여백
  const esc = (s) => String(s).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
  const plain = (s) => String(s).replace(/<small>(.*?)<\/small>/g, "  [$1]").replace(/<[^>]+>/g, "");
  const widthOf = (s, size) => { let w = 0; for (const ch of String(s)) w += ch.charCodeAt(0) > 0x2E7F ? 1 : 0.56; return w * size; };
  // 글자. o = {size, bold, fill, anchor, max(넘으면 좁혀 넣을 폭)}
  function T(x, y, s, o) {
    o = o || {}; s = plain(s);
    const size = o.size || 12, fit = o.max && widthOf(s, size) > o.max ? ` textLength="${o.max}" lengthAdjust="spacingAndGlyphs"` : "";
    return `<text x="${x}" y="${y}" font-size="${size}" font-weight="${o.bold ? 700 : 400}" fill="${o.fill || "#111"}" text-anchor="${o.anchor || "start"}"${fit}>${esc(s)}</text>`;
  }
  const COL = { ok: "#1D3FB8", ng: "#C2362B", chk: "#B45309", z: "#555", w: "#B45309" };
  const place = (svg, x, y) => svg.replace("<svg ", `<svg x="${x}" y="${y}" `);

  // 검토서 → 쪽마다 SVG 글 [..]
  function pagesSvg(D) {
    const items = [];          // {h 높이, keep 다음 것과 붙여 둘 높이, draw(y) → SVG 조각, head: 표 머리 다시 그리기}
    const W = X1 - X0;
    items.push({ h: 44, draw: (y) => T(X0, y + 20, `${D.kind} 검토서 — ${D.name}`, { size: 20, bold: true }) + T(X1, y + 12, D.date || "", { anchor: "end", fill: "#555" })
      + T(X1, y + 36, !D.loaded ? "하중 없음 (설계강도만)" : `${D.ok ? "O.K" : "N.G"} · 가장 큰 비 ${D.maxRatio.toFixed(2)}`, { anchor: "end", bold: true, size: 14, fill: !D.loaded ? "#555" : D.ok ? "#15803D" : "#C2362B" }) });
    const h2 = (t) => items.push({ h: 38, keep: 60, draw: (y) => T(X0, y + 28, t, { size: 16, bold: true }) });
    let n = 1;
    h2("1. 설계 정보");
    for (const [k, v] of D.info) items.push({ h: 20, draw: (y) => T(X0 + 6, y + 15, k) + T(X0 + 130, y + 15, v, { max: W - 140 }) });
    if (D.figs && D.figs.length) {
      const fw = W / D.figs.length, lines = Math.max(...D.figs.map((f) => (f.lines || []).length));
      items.push({ h: 30 + 172 + lines * 16 + 8, draw: (y) => D.figs.map((f, i) => {
        const cx = X0 + fw * i + fw / 2, w = +(/width="([\d.]+)"/.exec(f.svg) || [0, 150])[1];
        return T(cx, y + 24, `[${f.label}]`, { anchor: "middle", bold: true }) + place(f.svg, cx - w / 2, y + 30) + (f.lines || []).map((l, j) => T(cx, y + 30 + 172 + 14 + j * 16, l, { anchor: "middle" })).join("");
      }).join("") });
    }
    if (D.wide) items.push({ h: D.wide.h + 12, draw: (y) => place(D.wide.svg, X0 + (W - D.wide.w) / 2, y + 6) });
    for (const tb of D.tables) {
      const k = tb.head.length, left = tb.left === undefined ? 1 : tb.left, w = tb.w || [100 - 20 * (k - 1)].concat(Array(k - 1).fill(20)), size = tb.wrap ? 11 : 12;
      const xs = []; let acc = 0; w.forEach((p) => { xs.push([X0 + W * acc / 100, X0 + W * (acc + p) / 100]); acc += p; });
      const cell = (c, i, y, bold) => { const o = typeof c === "object" && c ? c : { t: c }, [a, b] = xs[i], lf = i < left;
        return T(lf ? a + 6 : b - 8, y, o.t, { size, bold, anchor: lf ? "start" : "end", fill: COL[o.st] || "#111", max: b - a - 12 }) + (o.sub ? T(a + 6, y + 12, o.sub, { size: 9, fill: "#777" }) : ""); };
      const head = { h: 22, draw: (y) => `<rect x="${X0}" y="${y}" width="${W}" height="22" fill="#C8CCD3"></rect>` + tb.head.map((hd, i) => cell(hd, i, y + 15, true)).join("") };
      h2(`${++n}. ${tb.title}`);
      items.push(Object.assign({ keep: 40 }, head));
      for (const r of tb.rows) {
        if (!r) { items.push({ h: 8, draw: () => "" }); continue; }
        const sub = r.some((c) => c && c.sub);
        items.push({ h: sub ? 32 : 20, head, draw: (y) => r.map((c, i) => cell(c, i, y + 15)).join("") });
      }
    }
    const warns = (D.warns || []).map((w) => [w, "#C2362B"]).concat((D.notes || []).map((w) => [w, "#B45309"]));
    if (warns.length) { h2("확인할 것"); for (const [w, c] of warns) items.push({ h: 18, draw: (y) => T(X0 + 6, y + 13, "· " + w, { fill: c, size: 11, max: W - 12 }) }); }
    items.push({ h: 40, draw: (y) => T(X0, y + 30, `StrCAD 부재검토 · ${D.foot || ""} · 단위 mm, kN, kN·m, MPa`, { size: 10, fill: "#555", max: W }) });
    // 쪽 나누기
    const pages = []; let y = TOP, o = "";
    for (const it of items) {
      if (y + it.h + (it.keep || 0) > BOT && y > TOP) { pages.push(o); o = ""; y = TOP; if (it.head) { o += it.head.draw(y); y += it.head.h; } }
      o += it.draw(y); y += it.h;
    }
    pages.push(o);
    return pages.map((body, i) => `<svg xmlns="http://www.w3.org/2000/svg" width="${PAGE.w}" height="${PAGE.h}" viewBox="0 0 ${PAGE.w} ${PAGE.h}" font-family="sans-serif"><rect width="100%" height="100%" fill="#fff"></rect>${body}`
      + T(PAGE.w / 2, PAGE.h - 28, `${i + 1} / ${pages.length}`, { size: 10, fill: "#777", anchor: "middle" }) + `</svg>`);
  }

  // SVG → JPEG 바이트
  function svgToJpeg(svg) {
    return new Promise((res, rej) => {
      const img = new Image();
      img.onload = () => {
        const c = document.createElement("canvas"); c.width = Math.round(PAGE.w * SCALE); c.height = Math.round(PAGE.h * SCALE);
        const g = c.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height); g.drawImage(img, 0, 0, c.width, c.height);
        const b = atob(c.toDataURL("image/jpeg", 0.92).split(",")[1]), u = new Uint8Array(b.length);
        for (let i = 0; i < b.length; i++) u[i] = b.charCodeAt(i);
        res({ data: u, w: c.width, h: c.height });
      };
      img.onerror = () => rej(new Error("검토서 그림을 만들지 못했습니다"));
      img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
    });
  }
  // JPEG 여러 장 → 쪽마다 한 장씩 A4 에 꽉 채운 PDF
  function jpegPdf(imgs) {
    const enc = new TextEncoder(), parts = [], offs = [];
    let len = 0;
    const put = (x) => { const u = typeof x === "string" ? enc.encode(x) : x; parts.push(u); len += u.length; };
    const obj = (n, body, stream) => { offs[n] = len; put(`${n} 0 obj\n${body}\n`); if (stream) { put("stream\n"); put(stream); put("\nendstream\n"); } put("endobj\n"); };
    put("%PDF-1.4\n");
    const content = "q 595.28 0 0 841.89 0 0 cm /Im0 Do Q", N = imgs.length;      // 쪽 i: 쪽 3+3i, 내용 4+3i, 그림 5+3i
    obj(1, "<< /Type /Catalog /Pages 2 0 R >>");
    obj(2, `<< /Type /Pages /Kids [${imgs.map((_, i) => `${3 + 3 * i} 0 R`).join(" ")}] /Count ${N} >>`);
    imgs.forEach((j, i) => {
      obj(3 + 3 * i, `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595.28 841.89] /Resources << /XObject << /Im0 ${5 + 3 * i} 0 R >> >> /Contents ${4 + 3 * i} 0 R >>`);
      obj(4 + 3 * i, `<< /Length ${content.length} >>`, content);
      obj(5 + 3 * i, `<< /Type /XObject /Subtype /Image /Width ${j.w} /Height ${j.h} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${j.data.length} >>`, j.data);
    });
    const xref = len, cnt = 3 + 3 * N;
    let tbl = `xref\n0 ${cnt}\n0000000000 65535 f \n`;
    for (let n = 1; n < cnt; n++) tbl += String(offs[n]).padStart(10, "0") + " 00000 n \n";
    put(tbl + `trailer\n<< /Size ${cnt} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`);
    const out = new Uint8Array(len); let p = 0;
    for (const u of parts) { out.set(u, p); p += u.length; }
    return out;
  }
  async function pdf(D) { const imgs = []; for (const s of pagesSvg(D)) imgs.push(await svgToJpeg(s)); return jpegPdf(imgs); }
  return { pdf, pagesSvg };
})();
