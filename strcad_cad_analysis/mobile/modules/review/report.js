// StrCAD 부재검토 — 검토서 PDF 만들기 (외부 라이브러리 없음)
// 방법: 검토서를 SVG 한 장(A4)으로 그림 → 캔버스에 옮겨 JPEG → 그 그림 한 장을 담은 PDF 파일을 직접 씀.
//   글자는 기기 글꼴로 그려지므로 한글이 깨지지 않음. (글자를 선택 · 검색할 수는 없음)
//   내용을 고치려면 beamSvg(), 종이 크기 · 선명도는 PAGE · SCALE.
"use strict";
const REPORT = (function () {
  const PAGE = { w: 794, h: 1123 }, SCALE = 2.2;        // A4 (96dpi) · 캔버스 배율
  const esc = (s) => String(s).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
  const T = (x, y, s, o) => `<text x="${x}" y="${y}" font-size="${(o && o.size) || 12}" font-weight="${(o && o.bold) ? 700 : 400}" fill="${(o && o.fill) || "#111"}" text-anchor="${(o && o.anchor) || "start"}">${esc(s)}</text>`;

  // 검토서 SVG. d = {m 부재, R 계산 결과, L 단면 이름들, frame 골조 이름, figs 단면 그림 SVG 들, date}
  function beamSvg(d) {
    const { m, R, L } = d, S = R.sections, n = S.length, x0 = 56, x1 = PAGE.w - 56, loaded = m.secs.some((s) => s.mn > 0 || s.mp > 0 || s.vu > 0);
    const colX = (i) => x1 - 20 - (n - 1 - i) * 130;
    let y = 64, o = "";
    const h2 = (t) => { y += 30; o += T(x0, y, t, { size: 16, bold: true }); y += 10; };
    const bar = () => { o += `<rect x="${x0}" y="${y}" width="${x1 - x0}" height="22" fill="#C8CCD3"></rect>` + L.map((l, i) => T(colX(i), y + 15, l, { bold: true, anchor: "end" })).join(""); y += 22; };
    const row = (name, f, col) => { y += 20; o += T(x0 + 6, y, name) + S.map((s, i) => { const v = f(s, m.secs[i]), c = col ? col(s) : null; return T(colX(i), y, v, { anchor: "end", fill: c || "#111" }); }).join(""); };
    const rc = (v, ok) => (v <= 0 ? "#111" : !ok || v > 1 + 1e-9 ? "#C2362B" : "#1D3FB8");
    const fy2 = (v) => v.toFixed(2);

    o += T(x0, y, `RC 보 검토서 — ${m.name}`, { size: 20, bold: true }) + T(x1, y, d.date, { anchor: "end", fill: "#555" });
    o += T(x1, y + 22, !loaded ? "하중 없음 (설계강도만)" : `${R.ok ? "O.K" : "N.G"} · 가장 큰 비 ${fy2(R.maxRatio)}`, { anchor: "end", bold: true, size: 14, fill: !loaded ? "#555" : R.ok ? "#15803D" : "#C2362B" });
    h2("1. 설계 정보");
    for (const [k, v] of [["설계 기준", "KDS 14 20 : 2022 (KDS 41 20 00)"], ["재료", `fck = ${m.fck},  fy = ${m.fy},  fys = ${m.fys} MPa`], ["단면", `${m.b} × ${m.h} mm,  피복 ${m.cc} mm`],
      ["골조 · 계수", `${d.frame},  φf = ${fy2(m.phiF)},  φv = ${fy2(m.phiV)},  κcr = ${m.kcr}`]]) { y += 20; o += T(x0 + 6, y, k) + T(x0 + 130, y, v); }
    // 단면 그림
    y += 16;
    const fw = (x1 - x0) / n;
    d.figs.forEach((f, i) => {
      const s = m.secs[i], cx = x0 + fw * i + fw / 2;
      o += T(cx, y + 12, `[${L[i]}]`, { anchor: "middle", bold: true }) + f.replace("<svg ", `<svg x="${cx - 75}" y="${y + 18}" `)
        + T(cx - 60, y + 204, `상부  ${s.tn1}${s.tn2 ? "+" + s.tn2 : ""}-${s.tb}`) + T(cx - 60, y + 220, `하부  ${s.bn1}${s.bn2 ? "+" + s.bn2 : ""}-${s.bb}`) + T(cx - 60, y + 236, `스터럽  ${s.vl}-${s.vb}@${s.vs}`);
    });
    y += 240;
    h2("2. 휨 강도"); bar();
    for (const [k, key, sg] of [["neg", "mn", "−"], ["pos", "mp", "+"]]) {
      row(`Mu (${sg})  [kN·m]`, (s, c) => c[key].toFixed(2));
      row("설계강도 φMn  [kN·m]", (s) => (s.flex[k] ? s.flex[k].phiMn.toFixed(2) : "–"));
      row("검토비 Mu / φMn", (s) => (s.flex[k] && s.flex[k].mu > 0 ? s.flex[k].ratio.toFixed(4) : "–"), (s) => (s.flex[k] ? rc(s.flex[k].ratio, s.flex[k].ok) : null));
      y += 8;
    }
    row("상부 철근량 As  [mm²]", (s) => s.asTop.toFixed(0)); row("하부 철근량 As  [mm²]", (s) => s.asBot.toFixed(0));
    h2("3. 전단 강도"); bar();
    row("Vu  [kN]", (s) => s.shear.vu.toFixed(2)); row("콘크리트 φVc  [kN]", (s) => s.shear.phiVc.toFixed(2)); row("철근 φVs  [kN]", (s) => (m.phiV * s.shear.vsProv).toFixed(2));
    row("전단철근량 Av/s  [mm²/m]", (s) => s.shear.avs.toFixed(0)); row("스터럽", (s, c) => `${c.vl}-${c.vb} @${c.vs}`);
    row("검토비 Vu / φVn", (s) => (s.shear.vu > 0 ? s.ratioV.toFixed(4) : "–"), (s) => rc(s.ratioV, s.shear.ok && s.shear.sOk));
    if (R.seis) {
      h2(`4. 내진 상세 (${R.seis.name})`);
      o += `<rect x="${x0}" y="${y}" width="${x1 - x0}" height="22" fill="#C8CCD3"></rect>` + T(x0 + 6, y + 15, "단면", { bold: true }) + T(x0 + 90, y + 15, "항목", { bold: true }) + T(x1 - 190, y + 15, "값", { bold: true, anchor: "end" }) + T(x1 - 20, y + 15, "기준", { bold: true, anchor: "end" }); y += 22;
      for (const r of R.seis.rows) for (const it of r.items) { y += 20; o += T(x0 + 6, y, r.label) + T(x0 + 90, y, it.name) + T(x1 - 190, y, it.val, { anchor: "end", fill: it.ok ? "#1D3FB8" : "#C2362B" }) + T(x1 - 20, y, it.lim, { anchor: "end" }); }
    }
    const warns = S.flatMap((s) => s.warn.map((w) => (n > 1 ? `[${s.label}] ` : "") + w));
    if (warns.length) { h2("확인할 것"); for (const w of warns) { y += 18; o += T(x0 + 6, y, "· " + w, { fill: "#C2362B" }); } }
    y += 40; o += T(x0, y, "StrCAD 부재검토 · 휨 KDS 14 20 20 · 전단 KDS 14 20 22 · 단위 mm, kN, kN·m, MPa", { size: 10, fill: "#555" });
    const H = Math.max(PAGE.h, y + 40), k = PAGE.h / H;          // 길면 한 장에 맞게 줄임
    return `<svg xmlns="http://www.w3.org/2000/svg" width="${PAGE.w}" height="${PAGE.h}" viewBox="0 0 ${PAGE.w} ${PAGE.h}" font-family="sans-serif"><rect width="100%" height="100%" fill="#fff"></rect><g transform="translate(${PAGE.w * (1 - k) / 2} 0) scale(${k})">${o}</g></svg>`;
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
  // JPEG 한 장을 A4 한 쪽에 꽉 채운 PDF
  function jpegPdf(j) {
    const enc = new TextEncoder(), parts = [], offs = [];
    let len = 0;
    const put = (x) => { const u = typeof x === "string" ? enc.encode(x) : x; parts.push(u); len += u.length; };
    const obj = (n, body, stream) => { offs[n] = len; put(`${n} 0 obj\n${body}\n`); if (stream) { put("stream\n"); put(stream); put("\nendstream\n"); } put("endobj\n"); };
    put("%PDF-1.4\n");
    const content = "q 595.28 0 0 841.89 0 0 cm /Im0 Do Q";
    obj(1, "<< /Type /Catalog /Pages 2 0 R >>");
    obj(2, "<< /Type /Pages /Kids [3 0 R] /Count 1 >>");
    obj(3, "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595.28 841.89] /Resources << /XObject << /Im0 5 0 R >> >> /Contents 4 0 R >>");
    obj(4, `<< /Length ${content.length} >>`, content);
    obj(5, `<< /Type /XObject /Subtype /Image /Width ${j.w} /Height ${j.h} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${j.data.length} >>`, j.data);
    const xref = len;
    put("xref\n0 6\n0000000000 65535 f \n" + [1, 2, 3, 4, 5].map((n) => String(offs[n]).padStart(10, "0") + " 00000 n \n").join(""));
    put(`trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`);
    const out = new Uint8Array(len); let p = 0;
    for (const u of parts) { out.set(u, p); p += u.length; }
    return out;
  }
  async function beamPdf(d) { return jpegPdf(await svgToJpeg(beamSvg(d))); }
  return { beamPdf, beamSvg };
})();
