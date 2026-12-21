// 기준확인 — 기준 PDF 가져오기 · 글 뽑기 · 조항 나누기 · 쪽 그리기 (pdf.js: 앱 공용 ../../vendor/pdfjs, 읽기만)
"use strict";
window.CPDF = (function () {
  const BASE = new URL("../../vendor/pdfjs/", location.href).href;
  let libP = null;
  function lib() {
    if (!libP) libP = new Promise((res, rej) => {
      if (window.pdfjsLib) return res(window.pdfjsLib);
      const s = document.createElement("script"); s.src = BASE + "pdf.min.js";
      s.onload = () => { window.pdfjsLib.GlobalWorkerOptions.workerSrc = BASE + "pdf.worker.min.js"; res(window.pdfjsLib); };
      s.onerror = () => rej(new Error("pdf.js 를 못 읽었습니다"));
      document.head.append(s);
    });
    return libP;
  }
  async function openDoc(buf) {
    const L = await lib();
    return L.getDocument({ data: new Uint8Array(buf.slice(0)), cMapUrl: BASE + "cmaps/", cMapPacked: true, standardFontDataUrl: BASE + "standard_fonts/" }).promise;
  }

  // 쪽 글: 글 조각의 y 가 바뀌면 줄 바꿈
  async function pageText(page) {
    const tc = await page.getTextContent();
    let out = "", lastY = null;
    for (const it of tc.items) {
      const y = Math.round(it.transform[5]);
      if (lastY !== null && Math.abs(y - lastY) > 3) out += "\n";
      out += it.str; lastY = y;
      if (it.hasEOL) { out += "\n"; lastY = null; }
    }
    return out.replace(/[ \t]+\n/g, "\n").replace(/\n{3,}/g, "\n\n");
  }

  // 조항: 줄 맨 앞 "4.1.2 인장 이형철근의 정착" 같은 번호 + 제목
  const CL = /^\s*(\d{1,2}(?:\.\d{1,2}){1,4})\.?\s+([가-힣A-Za-z(][^\n]{1,60})$/;
  function clauses(pages) {
    const out = [], seen = new Set();
    pages.forEach((t, i) => t.split("\n").forEach((ln) => {
      const m = ln.match(CL); if (!m) return;
      if (/[.·…]{4,}|\s\d+\s*$/.test(m[2])) return;           // 목차 줄(점선 · 쪽 번호)은 빼기
      if (seen.has(m[1])) return; seen.add(m[1]);
      out.push({ no: m[1], t: m[2].trim(), p: i + 1 });
    }));
    return out;
  }

  // 코드 번호 · 판 연도 찾기 (앞 3쪽 + 파일 이름)
  function guess(name, pages) {
    const s = name + "\n" + pages.slice(0, 3).join("\n");
    const m = s.match(/(KDS|KCS)\s*[-_]?\s*(\d{2})\s*[-_]?\s*(\d{2})\s*[-_]?\s*(\d{2})/);
    const code = m ? `${m[1]} ${m[2]} ${m[3]} ${m[4]}` : "";
    const v = (code && s.match(new RegExp(code.replace(/ /g, "\\s*") + "\\s*:\\s*((?:19|20)\\d\\d)"))) || s.match(/:\s*((?:19|20)\d\d)/);
    return { code, ver: v ? v[1] : "" };
  }

  // 파일 → {doc 정보, buf}. onStep(글) 로 진행 표시
  async function importFile(file, onStep) {
    const buf = await file.arrayBuffer();
    const pdf = await openDoc(buf);
    const pages = [];
    for (let i = 1; i <= pdf.numPages; i++) {
      pages.push(await pageText(await pdf.getPage(i)));
      if (onStep && (i % 3 === 0 || i === pdf.numPages)) onStep(`글 뽑는 중 ${i} / ${pdf.numPages}쪽`);
    }
    const g = guess(file.name, pages);
    const id = "d" + Date.now().toString(36);
    const doc = { id, name: file.name.replace(/\.pdf$/i, ""), code: g.code, ver: g.ver, size: buf.byteLength, added: new Date().toISOString().slice(0, 10), pages, clauses: clauses(pages), n: pdf.numPages };
    pdf.destroy();
    return { doc, buf };
  }

  // 쪽 그리기 (canvas 너비 = 화면 너비 × 배율)
  async function render(pdf, no, canvas, width) {
    const page = await pdf.getPage(no);
    const v1 = page.getViewport({ scale: 1 });
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const vp = page.getViewport({ scale: (width / v1.width) * dpr });
    canvas.width = vp.width; canvas.height = vp.height;
    canvas.style.width = width + "px"; canvas.style.height = (vp.height / dpr) + "px";
    await page.render({ canvasContext: canvas.getContext("2d"), viewport: vp }).promise;
  }

  return { lib, openDoc, importFile, render, clauses, guess };
})();
