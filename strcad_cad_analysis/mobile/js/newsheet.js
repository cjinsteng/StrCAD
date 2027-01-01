// StrCAD 현장조사 — DXF 없이 조사 시작 (빈 도면 · 사진/이미지 배경), 도면 추가, 축척 맞추기
"use strict";

const NS = (() => {
  const SCHEMA = `
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS sheets (id INTEGER PRIMARY KEY, analysis_id INTEGER, seq INTEGER, name TEXT,
    origin TEXT, extents TEXT, members TEXT, background TEXT, grid TEXT);
CREATE TABLE IF NOT EXISTS surveys (uid TEXT PRIMARY KEY, sheet_id INTEGER, updated TEXT, deleted INTEGER DEFAULT 0, rec TEXT);
CREATE TABLE IF NOT EXISTS photos (uid TEXT PRIMARY KEY, survey_uid TEXT, name TEXT, mime TEXT, data BLOB, created TEXT);
CREATE TABLE IF NOT EXISTS sketches (uid TEXT PRIMARY KEY, sheet_id INTEGER, updated TEXT, deleted INTEGER DEFAULT 0, data TEXT);
CREATE TABLE IF NOT EXISTS sheet_pdf (sheet_id INTEGER PRIMARY KEY, page INTEGER, data BLOB, fid TEXT);
CREATE TABLE IF NOT EXISTS pdf_src (fid TEXT PRIMARY KEY, name TEXT, data BLOB);
CREATE TABLE IF NOT EXISTS sheet_ext (sheet_id INTEGER PRIMARY KEY, suid TEXT, kind TEXT, image BLOB, mime TEXT,
    iw INTEGER, ih INTEGER, rect TEXT);`;

  function gridFlat(w, h) {               // 연한 격자 1 m (넓으면 5 m) + 테두리, 도면 상대좌표 [x1,y1,x2,y2,...]
    const step = Math.max(w, h) <= 60000 ? 1000 : 5000, out = [];
    for (let x = 0; x <= w + 1; x += step) out.push(x, 0, x, h);
    for (let y = 0; y <= h + 1; y += step) out.push(0, y, w, y);
    return out.map((v) => Math.round(v));
  }
  function imageSize(blob) {
    return new Promise((res, rej) => { const u = URL.createObjectURL(blob), im = new Image();
      im.onload = () => { res([im.naturalWidth, im.naturalHeight]); URL.revokeObjectURL(u); };
      im.onerror = () => { URL.revokeObjectURL(u); rej(new Error("이미지를 읽을 수 없습니다")); }; im.src = u; });
  }

  // db: sql.js Database. opts: {name, kind:'blank'|'photo', w, h (m), file, widthM}
  async function addSheet(db, opts) {
    const qq = (sql, p = []) => { const st = db.prepare(sql); st.bind(p); const o = []; while (st.step()) o.push(st.getAsObject()); st.free(); return o; };
    const id = (qq("SELECT MAX(id) AS m FROM sheets")[0].m || 0) + 1;
    const seq = (qq("SELECT MAX(seq) AS m FROM sheets")[0].m || 0) + 1;
    const suid = "sh_" + uid().slice(0, 16);
    let w, h, img = null, iw = 0, ih = 0, bg = [];
    if (opts.kind === "blank") {
      w = Math.round(opts.w * 1000); h = Math.round(opts.h * 1000); bg = gridFlat(w, h);
    } else {
      const blob = opts.pdf ? opts.file : await shrinkImage(opts.file, 2400, 0.85);     // PDF 쪽 = 그린 그림 그대로 (긴 변 4000px)
      [iw, ih] = await imageSize(blob);
      w = Math.round((opts.widthM || 40) * 1000); h = Math.round(w * ih / iw);
      img = new Uint8Array(await blob.arrayBuffer());
    }
    db.run("INSERT INTO sheets (id, analysis_id, seq, name, origin, extents, members, background, grid) VALUES (?,?,?,?,?,?,?,?,?)",
      [id, null, seq, opts.name, JSON.stringify(Object.assign({ ox: 0, oy: 0 }, opts.cat ? { cat: opts.cat } : {}, opts.pdfAx ? { pdfAxes: opts.pdfAx } : {}, opts.pdf && opts.pdfRot ? { pdfRot: opts.pdfRot } : {})), JSON.stringify({ w, h }), "[]", JSON.stringify(bg), "[]"]);
    db.run("INSERT INTO sheet_ext (sheet_id, suid, kind, image, mime, iw, ih, rect) VALUES (?,?,?,?,?,?,?,?)",
      [id, suid, opts.kind, img, img ? "image/jpeg" : null, iw, ih, JSON.stringify([0, 0, w, h])]);
    if (opts.pdfBytes && opts.pdfFid) {               // (v2.74) PDF 원본도 같이 — 확대하면 PDF 에서 선명하게 (파일 하나는 한 번만)
      try {
        db.run("CREATE TABLE IF NOT EXISTS sheet_pdf (sheet_id INTEGER PRIMARY KEY, page INTEGER, data BLOB, fid TEXT)");
        db.run("CREATE TABLE IF NOT EXISTS pdf_src (fid TEXT PRIMARY KEY, name TEXT, data BLOB)");
        try { db.run("ALTER TABLE sheet_pdf ADD COLUMN fid TEXT"); } catch (e) { /* 이미 있음 */ }
        if (!qq("SELECT fid FROM pdf_src WHERE fid=?", [opts.pdfFid]).length) db.run("INSERT INTO pdf_src (fid, name, data) VALUES (?,?,?)", [opts.pdfFid, opts.pdfName || "", opts.pdfBytes]);
        db.run("INSERT OR REPLACE INTO sheet_pdf (sheet_id, page, data, fid) VALUES (?,?,?,?)", [id, (opts.pdfPage || 1) - 1, null, opts.pdfFid]);
      } catch (e) { console.warn("PDF 원본 보관 실패", e); }
    }
    return id;
  }

  async function createProject(project, sheetOpts) {
    await loadSQL();
    const db = new S.SQL.Database();
    db.exec(SCHEMA);
    const meta = { format: FORMAT, version: "1", project, exported: nowIso(), app: "StrCAD 현장조사(휴대폰에서 만듦)",
      purposes: "{}", picklists: "{}" };
    for (const [k, v] of Object.entries(meta)) db.run("INSERT INTO meta (key, value) VALUES (?,?)", [k, v]);
    if (typeof sheetOpts === "function") await sheetOpts(db); else await addSheet(db, sheetOpts);
    const bytes = db.export(); db.close();
    await openBytes(bytes, `${safeName(project)}_현장조사.strsv`);
  }

  // ---------------------------------------------------------------- 사진 원근 보정 (네 모서리 → 반듯한 직사각형)
  function solve8(A, b) {                    // 가우스 소거
    const n = 8;
    for (let i = 0; i < n; i++) {
      let mx = i; for (let r = i + 1; r < n; r++) if (Math.abs(A[r][i]) > Math.abs(A[mx][i])) mx = r;
      [A[i], A[mx]] = [A[mx], A[i]]; [b[i], b[mx]] = [b[mx], b[i]];
      for (let r = i + 1; r < n; r++) { const f = A[r][i] / A[i][i]; for (let c = i; c < n; c++) A[r][c] -= f * A[i][c]; b[r] -= f * b[i]; }
    }
    const x = new Array(n).fill(0);
    for (let i = n - 1; i >= 0; i--) { let v = b[i]; for (let c = i + 1; c < n; c++) v -= A[i][c] * x[c]; x[i] = v / A[i][i]; }
    return x;
  }
  function homography(src, dst) {           // dst(u,v) → src(x,y)
    const A = [], b = [];
    for (let i = 0; i < 4; i++) {
      const [u, v] = dst[i], [x, y] = src[i];
      A.push([u, v, 1, 0, 0, 0, -u * x, -v * x]); b.push(x);
      A.push([0, 0, 0, u, v, 1, -u * y, -v * y]); b.push(y);
    }
    return solve8(A, b);
  }
  function loadImg(blob) { return new Promise((res, rej) => { const im = new Image(); im.onload = () => res(im); im.onerror = rej; im.src = URL.createObjectURL(blob); }); }
  // (v2.96) 사진 도면 돌리기 (시계 방향 90 · 180 · 270) → JPEG blob. 긴 변 2400px 로 줄인 뒤 돌림 (도면 넣을 때와 같은 크기)
  async function rotateImage(file, deg) {
    const im = await loadImg(await shrinkImage(file, 2400, 0.92)), w = im.naturalWidth, h = im.naturalHeight, side = deg % 180 !== 0;
    const c = document.createElement("canvas"); c.width = side ? h : w; c.height = side ? w : h;
    const g = c.getContext("2d"); g.translate(c.width / 2, c.height / 2); g.rotate(deg * Math.PI / 180); g.drawImage(im, -w / 2, -h / 2);
    URL.revokeObjectURL(im.src);
    return new Promise((res) => c.toBlob((b) => res(b), "image/jpeg", 0.9));
  }
  async function cornerEditor(file) {
    const small = await shrinkImage(file, 2400, 0.92);
    const im = await loadImg(small), iw = im.naturalWidth, ih = im.naturalHeight;
    return new Promise((resolve) => {
      const ov = el("div", { class: "ce-ov" });
      const cv2 = el("canvas", { class: "ce-cv" });
      const done = (v) => { ov.remove(); resolve(v); };
      const bar = el("div", { class: "ce-bar" },
        el("span", {}, "주황 점 네 개를 용지(도면) 모서리로 끌어 놓으세요"),
        el("button", { class: "b gray", onclick: () => done(null) }, "취소"),
        el("button", { class: "b ok", onclick: async () => { const v = await withBusy("사진 펴는 중…", () => warp(), "잠시만 기다려 주세요"); done(v); } }, "펴기"));
      ov.append(cv2, bar); document.body.append(ov);
      const g = cv2.getContext("2d");
      let k = 1, ox = 0, oy = 0;
      const pts = [[iw * 0.05, ih * 0.05], [iw * 0.95, ih * 0.05], [iw * 0.95, ih * 0.95], [iw * 0.05, ih * 0.95]];
      function layout() {
        const r = cv2.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
        cv2.width = r.width * dpr; cv2.height = r.height * dpr; g.setTransform(dpr, 0, 0, dpr, 0, 0);
        k = Math.min((r.width - 40) / iw, (r.height - 40) / ih); ox = (r.width - iw * k) / 2; oy = (r.height - ih * k) / 2; paint();
      }
      function paint() {
        const r = cv2.getBoundingClientRect(); g.clearRect(0, 0, r.width, r.height);
        g.drawImage(im, ox, oy, iw * k, ih * k);
        g.strokeStyle = "#F28C28"; g.lineWidth = 3; g.beginPath();
        pts.forEach((p, i) => { const x = ox + p[0] * k, y = oy + p[1] * k; i ? g.lineTo(x, y) : g.moveTo(x, y); }); g.closePath(); g.stroke();
        pts.forEach((p, i) => { const x = ox + p[0] * k, y = oy + p[1] * k; g.fillStyle = "#F28C28"; g.beginPath(); g.arc(x, y, 12, 0, 7); g.fill();
          g.fillStyle = "#fff"; g.font = "bold 12px sans-serif"; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(String(i + 1), x, y); });
      }
      let drag = -1;
      cv2.addEventListener("pointerdown", (e) => { const r = cv2.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
        let best = -1, bd = 40; pts.forEach((p, i) => { const d = Math.hypot(ox + p[0] * k - x, oy + p[1] * k - y); if (d < bd) { bd = d; best = i; } });
        drag = best; if (drag >= 0) cv2.setPointerCapture(e.pointerId); });
      cv2.addEventListener("pointermove", (e) => { if (drag < 0) return; const r = cv2.getBoundingClientRect();
        pts[drag] = [Math.min(iw, Math.max(0, (e.clientX - r.left - ox) / k)), Math.min(ih, Math.max(0, (e.clientY - r.top - oy) / k))]; paint(); });
      cv2.addEventListener("pointerup", () => { drag = -1; });
      function warp() {
        const d = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
        let W = Math.max(d(pts[0], pts[1]), d(pts[3], pts[2])), H = Math.max(d(pts[0], pts[3]), d(pts[1], pts[2]));
        const s = Math.min(1, 2400 / Math.max(W, H)); W = Math.round(W * s); H = Math.round(H * s);
        const h = homography(pts, [[0, 0], [W, 0], [W, H], [0, H]]);
        const sc = document.createElement("canvas"); sc.width = iw; sc.height = ih; const sg = sc.getContext("2d"); sg.drawImage(im, 0, 0);
        const src = sg.getImageData(0, 0, iw, ih).data;
        const oc = document.createElement("canvas"); oc.width = W; oc.height = H; const og = oc.getContext("2d");
        const out = og.createImageData(W, H), od = out.data;
        for (let v = 0; v < H; v++) for (let u = 0; u < W; u++) {
          const den = h[6] * u + h[7] * v + 1, x = (h[0] * u + h[1] * v + h[2]) / den, y = (h[3] * u + h[4] * v + h[5]) / den;
          const xi = x | 0, yi = y | 0, o = (v * W + u) * 4;
          if (xi < 0 || yi < 0 || xi >= iw || yi >= ih) { od[o] = od[o + 1] = od[o + 2] = 255; od[o + 3] = 255; continue; }
          const si = (yi * iw + xi) * 4; od[o] = src[si]; od[o + 1] = src[si + 1]; od[o + 2] = src[si + 2]; od[o + 3] = 255;
        }
        og.putImageData(out, 0, 0);
        return new Promise((res) => oc.toBlob((b) => res(b), "image/jpeg", 0.9));
      }
      setTimeout(layout, 0); window.addEventListener("resize", layout, { once: true });
    }).then((v) => v);
  }

  // ---------------------------------------------------------------- PDF 도면 (pdf.js, 처음 쓸 때만 불러옴)
  let pdfjsP = null;
  function pdfjs() {
    if (!pdfjsP) pdfjsP = new Promise((res, rej) => {
      if (window.pdfjsLib) { res(window.pdfjsLib); return; }
      const sc = document.createElement("script"); sc.src = "vendor/pdfjs/pdf.min.js";
      sc.onload = () => { window.pdfjsLib.GlobalWorkerOptions.workerSrc = "vendor/pdfjs/pdf.worker.min.js"; res(window.pdfjsLib); };
      sc.onerror = () => { pdfjsP = null; rej(new Error("PDF 모듈을 불러오지 못했습니다")); };
      document.head.append(sc);
    });
    return pdfjsP;
  }
  const PT_MM = 25.4 / 72;
  async function pdfOpen(file) {
    const lib = await pdfjs(), bytes = new Uint8Array(await file.arrayBuffer());
    const doc = await lib.getDocument({ data: bytes.slice(), cMapUrl: new URL("vendor/pdfjs/cmaps/", location.href).href, cMapPacked: true,
      standardFontDataUrl: new URL("vendor/pdfjs/standard_fonts/", location.href).href }).promise;
    doc._bytes = bytes; doc._fid = "pdf_" + uid().slice(0, 12); doc._name = file.name || "";      // 원본 PDF (도면과 같이 보관)
    return doc;
  }
  function paperName(w, h) {
    const [a, b] = [Math.min(w, h), Math.max(w, h)];
    for (const [n, x, y] of [["A0", 841, 1189], ["A1", 594, 841], ["A2", 420, 594], ["A3", 297, 420], ["A4", 210, 297]])
      if (Math.abs(a - x) < 8 && Math.abs(b - y) < 8) return n;
    return `${Math.round(w)}×${Math.round(h)}mm`;
  }
  // (v2.96) rot = 도면 돌리기 (0 · 90 · 180 · 270, 시계 방향) — 세로로 놓인 도면 · 뒤집힌 도면을 바로 세움. PDF 자체 회전값에 더함
  const rotOf = (pg, rot) => (((pg.rotate || 0) + (+rot || 0)) % 360 + 360) % 360;
  async function pdfPageInfo(doc, n, rot) { const pg = await doc.getPage(n); const v = pg.getViewport({ scale: 1, rotation: rotOf(pg, rot) }); return { pg, wmm: v.width * PT_MM, hmm: v.height * PT_MM, v }; }
  async function pdfRender(doc, n, longPx = 4000, rot = 0) {      // → JPEG blob (휴대폰 메모리 고려해 긴 변 4000px)
    const { pg, v } = await pdfPageInfo(doc, n, rot);
    const k = longPx / Math.max(v.width, v.height), vp = pg.getViewport({ scale: k, rotation: rotOf(pg, rot) });
    const c = document.createElement("canvas"); c.width = Math.round(vp.width); c.height = Math.round(vp.height);
    const g = c.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height);
    await pg.render({ canvasContext: g, viewport: vp }).promise;
    return new Promise((res) => c.toBlob((b) => res(b), "image/jpeg", 0.9));
  }

  // ---------------------------------------------------------------- (v2.94) PDF 쪽 고르기: 왼쪽 작은 그림(여러 개 선택) · 오른쪽 크게 미리보기
  //   pagePicker(pdfs, picked) → [{ i: PDF 번호, n: 쪽 }] (고른 순서 = 파일 · 쪽 순) 또는 null(취소)
  async function pdfCanvas(doc, n, longPx, rot = 0) {
    const pg = await doc.getPage(n), v1 = pg.getViewport({ scale: 1 });
    const vp = pg.getViewport({ scale: longPx / Math.max(v1.width, v1.height), rotation: rotOf(pg, rot) });
    const c = document.createElement("canvas"); c.width = Math.ceil(vp.width); c.height = Math.ceil(vp.height);
    const g = c.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height);
    await pg.render({ canvasContext: g, viewport: vp }).promise;
    return c;
  }
  function pagePicker(pdfs, picked) {
    return new Promise((resolve) => {
      const all = []; pdfs.forEach((p, i) => { for (let n = 1; n <= p.n; n++) all.push({ i, n, key: `${i}:${n}` }); });
      const sel = new Set((picked && picked.length ? picked : all).map((x) => `${x.i}:${x.n}`));
      const rots = new Map((picked || []).filter((x) => x.rot).map((x) => [`${x.i}:${x.n}`, x.rot]));   // (v2.96) 쪽마다 돌리기
      const rotK = (x) => rots.get(x.key) || 0;
      let focus = all[0], prevTok = 0, closed = false;
      const ov = el("div", { class: "pp-ov" });
      const cnt = el("b", {}), okBtn = el("button", { class: "b ok" }, "");
      const grid = el("div", { class: "pp-grid" }), big = el("div", { class: "pp-big" }), bigLab = el("div", { class: "pp-biglab" });
      const bigTog = el("button", { class: "b gray" }, "");
      const nameOf = (x) => `${pdfs[x.i].f.name.replace(/\.pdf$/i, "")}${pdfs[x.i].n > 1 ? ` · ${x.n}쪽` : ""}`;
      const paintCount = () => { cnt.textContent = `${sel.size} / ${all.length}쪽 선택`; okBtn.textContent = sel.size ? `${sel.size}쪽 도면으로 불러오기` : "쪽을 고르세요"; okBtn.disabled = !sel.size;
        bigTog.textContent = sel.has(focus.key) ? "✓ 고름 (누르면 빼기)" : "+ 이 쪽 고르기"; bigTog.className = "b " + (sel.has(focus.key) ? "ok" : "gray"); };
      const cards = new Map();
      for (const x of all) {
        const th = el("div", { class: "pp-th" }, el("span", { class: "pp-load" }, "…"));
        const card = el("button", { class: "pp-card" }, th, el("i", { class: "pp-chk" }, "✓"), el("small", {}, nameOf(x)));
        card.onclick = () => { sel.has(x.key) ? sel.delete(x.key) : sel.add(x.key); if (focus !== x) setFocus(x); paintCards(); };      // (v2.122) 한 번 누르면 바로 고르기/빼기
        cards.set(x.key, card); grid.append(card);
      }
      const paintCards = () => { for (const x of all) { const c = cards.get(x.key); c.classList.toggle("on", sel.has(x.key)); c.classList.toggle("focus", focus === x); } paintCount(); };
      async function setFocus(x) {
        focus = x; paintCount(); const tok = ++prevTok;
        bigLab.textContent = nameOf(x);
        big.replaceChildren(el("span", { class: "pp-load" }, "미리보기 그리는 중…"));
        try {
          const longPx = Math.min(1800, Math.round(Math.max(big.clientWidth, big.clientHeight, 600) * (window.devicePixelRatio || 1)));
          const c = await pdfCanvas(pdfs[x.i].doc, x.n, longPx, rotK(x));
          if (tok !== prevTok || closed) return;
          const inf = await pdfPageInfo(pdfs[x.i].doc, x.n, rotK(x));
          bigLab.textContent = `${nameOf(x)} · 용지 ${paperName(inf.wmm, inf.hmm)}${rotK(x) ? ` · ${rotK(x)}° 돌림` : ""}`;
          big.replaceChildren(c);
        } catch (e) { if (tok === prevTok) big.replaceChildren(el("span", { class: "pp-load" }, "미리보기 실패")); }
      }
      bigTog.onclick = () => { sel.has(focus.key) ? sel.delete(focus.key) : sel.add(focus.key); paintCards(); };
      // (v2.96) 보고 있는 쪽 돌리기 (90° 씩) — 작은 그림도 다시 그림
      const turn = async (d, all1) => {
        const xs = all1 ? all.filter((x) => sel.has(x.key)) : [focus];
        for (const x of xs) { const r = ((rotK(x) + d) % 360 + 360) % 360; r ? rots.set(x.key, r) : rots.delete(x.key); }
        setFocus(focus);
        for (const x of xs) { try { const c = await pdfCanvas(pdfs[x.i].doc, x.n, 260, rotK(x)); if (!closed) cards.get(x.key).firstChild.replaceChildren(c); } catch (e) { /* ignore */ } }
      };
      const rotBar = el("div", { class: "pp-rot" },
        el("button", { class: "b gray", title: "왼쪽으로 90° (반시계)", onclick: () => turn(-90) }, "⟲ 90°"),
        el("button", { class: "b gray", title: "오른쪽으로 90° (시계)", onclick: () => turn(90) }, "⟳ 90°"),
        el("button", { class: "b gray", title: "거꾸로 (180°)", onclick: () => turn(180) }, "↕ 180°"),
        el("button", { class: "b gray", title: "고른 쪽 모두 오른쪽으로 90°", onclick: () => turn(90, true) }, "고른 쪽 모두 ⟳"));
      const done = (v) => { closed = true; ov.remove(); resolve(v); };
      okBtn.onclick = () => done(all.filter((x) => sel.has(x.key)).map((x) => ({ i: x.i, n: x.n, rot: rotK(x) })));
      ov.append(el("div", { class: "pp-box" },
        el("div", { class: "pp-head" }, el("b", {}, "📄 PDF 쪽 고르기"), el("small", {}, " 도면으로 넣을 쪽을 여러 개 고르세요"), el("span", { class: "sp" }), cnt),
        el("div", { class: "pp-tools" }, el("button", { class: "b gray", onclick: () => { all.forEach((x) => sel.add(x.key)); paintCards(); } }, "모두 고르기"),
          el("button", { class: "b gray", onclick: () => { sel.clear(); paintCards(); } }, "모두 빼기"),
          el("small", {}, "작은 그림을 한 번 누르면 고르기/빼기")),
        el("div", { class: "pp-main" }, grid, el("div", { class: "pp-right" }, bigLab, big, rotBar, bigTog)),
        el("div", { class: "pp-foot" }, el("button", { class: "b gray", onclick: () => done(null) }, "취소"), el("span", { class: "sp" }), okBtn)));
      document.body.append(ov);
      paintCards(); setFocus(focus);
      ov._back = () => done(null);
      // 작은 그림: 보이는 것부터 차례로 그림 (휴대폰 메모리 · 시간)
      (async () => {
        const io = new IntersectionObserver((ents) => { for (const e of ents) if (e.isIntersecting) { e.target._want = true; io.unobserve(e.target); } }, { root: grid, rootMargin: "300px" });
        for (const c of cards.values()) io.observe(c);
        const todo = [...all];
        while (todo.length && !closed) {
          let k = todo.findIndex((x) => cards.get(x.key)._want); if (k < 0) { await new Promise((r) => setTimeout(r, 150)); if (!todo.some((x) => cards.get(x.key)._want) && todo.length) k = 0; else continue; }
          const x = todo.splice(k, 1)[0];
          try { const c = await pdfCanvas(pdfs[x.i].doc, x.n, 260, rotK(x)); if (closed) break; cards.get(x.key).firstChild.replaceChildren(c); } catch (e) { cards.get(x.key).firstChild.textContent = "?"; }
        }
        io.disconnect();
      })();
    });
  }
  // ---------------------------------------------------------------- PDF 축 인식 (글자 위치로)
  // 축 이름 글자(1, 2, 3 … / A, B, C … / X1, Y1 …)가 한 줄(가로) 또는 한 열(세로)로 3개 이상 늘어선 것을 찾아
  // 가로로 늘어선 것 = 세로 축의 x 위치, 세로로 늘어선 것 = 가로 축의 y 위치.  → {v: [[이름, x비율]], h: [[이름, y비율(아래 0)]]}
  async function pdfAxes(doc, n, rot = 0) {
    const pg = await doc.getPage(n), v = pg.getViewport({ scale: 1, rotation: rotOf(pg, rot) }), tc = await pg.getTextContent();
    const it = [];
    for (const t of tc.items) {
      const str = String(t.str || "").trim(); if (!AX_RE.test(str)) continue;
      const tr = t.transform, hl = Math.hypot(tr[0], tr[1]) || 1, hgt = Math.hypot(tr[2], tr[3]) || t.height || 5, wdt = t.width || hgt * 0.6 * str.length;
      const ux = tr[0] / hl, uy = tr[1] / hl;
      const [vx, vy] = v.convertToViewportPoint(tr[4] + ux * wdt / 2 - uy * hgt * 0.35, tr[5] + uy * wdt / 2 + ux * hgt * 0.35);
      it.push({ s: str.toUpperCase(), x: vx / v.width, y: 1 - vy / v.height, hh: hgt / Math.max(v.width, v.height), num: /^[XY]?\d/i.test(str) });
    }
    return axesFromItems(it);
  }
  const AX_RE = /^([A-Z]{1,2}|[XY]\d{1,2}|[A-Z]\d{1,2}|\d{1,2})'?$/i;
  // 글자 목록 → 축 (x·y 는 0~1 비율, hh = 글자 높이 / 긴 변)
  function axesFromItems(it) {
    const pick = (key, along) => {                 // key = 같은 값으로 묶을 좌표, along = 축 위치
      const srt = [...it].sort((a, b) => a[key] - b[key]), used = new Set(), groups = [];
      for (let i = 0; i < srt.length; i++) {
        if (used.has(i)) continue; const a = srt[i], g = [a]; used.add(i);
        for (let j = i + 1; j < srt.length; j++) {
          const b = srt[j]; if (b[key] - a[key] > Math.max(a.hh, 0.002) * 0.9) break;
          if (!used.has(j) && b.num === a.num && Math.abs(b.hh - a.hh) < a.hh * 0.35) { g.push(b); used.add(j); }
        }
        const labs = new Set(g.map((x) => x.s)), span = Math.max(...g.map((x) => x[along])) - Math.min(...g.map((x) => x[along]));
        if (labs.size >= 3 && labs.size >= g.length * 0.8 && span > 0.2) groups.push({ g, labs });
      }
      if (!groups.length) return [];
      groups.sort((a, b) => b.labs.size - a.labs.size);
      const best = groups[0], pos = new Map();
      for (const gr of groups) {                     // 위·아래(좌·우) 양쪽 줄은 같은 축 → 평균
        const ov = [...gr.labs].filter((l) => best.labs.has(l)).length;
        if (gr !== best && ov < gr.labs.size * 0.7) continue;
        for (const x of gr.g) { if (!pos.has(x.s)) pos.set(x.s, []); pos.get(x.s).push(x[along]); }
      }
      return [...pos.entries()].map(([l, a]) => [l, a.reduce((p, q) => p + q, 0) / a.length]).sort((a, b) => a[1] - b[1]);
    };
    return { v: pick("y", "x"), h: pick("x", "y") };
  }
  // 지금 도면의 축 이름 글자: PC 가 보낸 축 글자(이미지로 넣은 도면) · 원본 DXF 글자 → 비율
  function sheetAxisItems(sh) {
    const o = sh.origin || {}, W = (sh.ext || {}).w || 1, H = (sh.ext || {}).h || 1, M = Math.max(W, H);
    const src = (o.axt && o.axt.length ? o.axt : o.bgt) || [];
    const it = [];
    for (const t of src) {
      const str = String(t[0] || "").trim(); if (!AX_RE.test(str)) continue;
      it.push({ s: str.toUpperCase(), x: t[1] / W, y: t[2] / H, hh: (+t[3] || 300) / M, num: /^[XY]?\d/i.test(str) });
    }
    return it;
  }
  function savePdfAxes(sh, ax) {
    try { const row = q("SELECT origin FROM sheets WHERE id=?", [sh.id])[0], o = JSON.parse(row.origin || "{}"); o.pdfAxes = ax; sh.origin.pdfAxes = ax;
      run("UPDATE sheets SET origin=? WHERE id=?", [JSON.stringify(o), sh.id]); } catch (e) { /* ignore */ }
  }
  async function axesFromPdfFile(sh) {
    const f = await new Promise((res) => { const i = el("input", { type: "file", accept: "application/pdf,.pdf", hidden: "" }); document.body.append(i);
      i.onchange = () => { res(i.files[0] || null); i.remove(); }; i.click(); });
    if (!f) return null;
    const m = /-(\d+)$/.exec(sh.name || ""), pgDef = m ? +m[1] : 1;
    const pn = parseInt(prompt("이 도면의 PDF 쪽 번호", String(pgDef)) || "0"); if (!(pn > 0)) return null;
    try { const ax = await withBusy("축 인식 중…", async () => { const doc = await pdfOpen(f); return pdfAxes(doc, Math.min(pn, doc.numPages)); }, f.name); savePdfAxes(sh, ax); return ax; }
    catch (e) { toast("PDF: " + (e.message || e), 4000); return null; }
  }
  // 메뉴 › 축 인식 = 지금 보이는 도면의 축을 바로 읽음 (전에 인식해 넣은 축은 지우고 새로 · 손으로 그린 축·PC 축은 그대로)
  function axesMenu() { recognizeAxes({ again: true, current: true }); }
  async function recognizeAxes(opt) {
    opt = opt || {};
    const sh = S.sheet; if (!sh) { toast("도면을 먼저 여세요"); return; }
    let ax = null, how = "";
    if (!opt.repick) {
      if (sh.origin && sh.origin.pdfAxes && (sh.origin.pdfAxes.v.length || sh.origin.pdfAxes.h.length)) { ax = sh.origin.pdfAxes; how = "PDF 글자"; }
      else { const it = sheetAxisItems(sh); if (it.length) { ax = axesFromItems(it); how = "도면 글자"; } }
      if (ax && !ax.v.length && !ax.h.length) ax = null;
    }
    if (!ax) {
      if (!opt.repick && !confirm("지금 도면에서 축 이름(1, 2, 3 · A, B, C …) 글자를 찾지 못했습니다.\n(이미지로만 된 도면이면 PC 에서 축 읽기 후 다시 내보내 주세요)\n\n이 도면의 PDF 파일을 골라 인식할까요?")) return;
      ax = await axesFromPdfFile(sh); how = "PDF";
      if (!ax) return;
    }
    if (!ax || (!ax.v.length && !ax.h.length)) { toast("축 이름(1, 2, 3 · A, B, C …)을 찾지 못했습니다 — 글자가 그림(외곽선)으로 된 PDF는 인식이 안 됩니다", 4200); return; }
    if (opt.again) {                                 // 인식으로 넣은 축 지우기 (손으로 그린 축 · PC 축은 그대로)
      const old = SK.list.filter((o) => o.kind === "axis" && o.pdfax && !o.deleted);
      for (const o of old) SK.remove(o, false);
    }
    const fromSheet = how === "도면 글자";
    const r = fromSheet ? [0, 0, sh.ext.w, sh.ext.h] : (sh.imgRect || [0, 0, sh.ext.w, sh.ext.h]);
    const W = r[2] - r[0], H = r[3] - r[1], mx = W * 0.03, my = H * 0.03;
    const have = new Set(SK.list.filter((o) => o.kind === "axis" && !o.deleted).map((o) => String(o.text || "").toUpperCase()));
    let n = 0;
    for (const [l, fx] of ax.v) if (!have.has(l)) { const x = r[0] + fx * W; SK.addAxis(l, [x, r[1] - my, x, r[3] + my]); n++; }
    for (const [l, fy] of ax.h) if (!have.has(l)) { const y = r[1] + fy * H; SK.addAxis(l, [r[0] - mx, y, r[2] + mx, y]); n++; }
    toast(n ? `지금 도면에서 축 ${n}개를 읽었습니다 (${how} · 세로 ${ax.v.length} · 가로 ${ax.h.length}) — 틀린 축은 스케치목록에서 지우세요` : "읽은 축이 이미 모두 있습니다 (손으로 그린 축 · PC 축)", 3800);
    if (n && typeof persistSoon === "function") persistSoon();
    if (typeof draw === "function") draw();
  }

  // ---------------------------------------------------------------- dialog
  async function dialog(newProject, presetName) {
    if (newProject && S.db) { if (!(await askSaveBefore("새 조사"))) { S.bindTo = null; return; } if (S.cur) await persistNow(); }   // (v2.93) 저장하시겠습니까?
    const lab = (t) => el("div", { class: "ns-lab" }, t);
    let kind = "blank", file = null;
    const inp = (ph, val, type = "text") => el("input", { type, class: "ns-in", placeholder: ph, value: val });
    const proj = inp("프로젝트(건물) 이름", newProject ? (presetName || "") : (S.meta.project || ""));
    const name = inp("도면(층) 이름 예: 1F", newProject ? "1F" : `${S.sheets.length + 1}F`);
    const bw = inp("가로 (m)", "30", "number"), bh = inp("세로 (m)", "20", "number");
    const pw = inp("사진 가로 실제 길이 (m) — 모르면 그대로", "40", "number");
    const prev = el("div", { class: "ns-prev" }, "사진 없음");
    const fileIn = el("input", { type: "file", accept: "image/*", hidden: "" });
    const pdfIn = el("input", { type: "file", accept: "application/pdf,.pdf", multiple: "", hidden: "" });
    let pdf = null;                    // { doc, n, wmm, hmm }
    let pdfs = [];                     // 여러 PDF / 여러 쪽: [{ f, doc, n }]
    let picked = [];                   // (v2.94) 고른 쪽 [{ i, n }] — 2쪽 이상이면 쪽마다 도면
    const pageTotal = () => pdfs.reduce((a, p) => a + p.n, 0);
    const multiMode = () => picked.length > 1;
    let rot = 0, rawFile = null;       // (v2.96) 도면 돌리기 (시계 방향 0 · 90 · 180 · 270) · 사진은 돌리기 전 원본
    const pgIn = inp("쪽", "1", "number"), scIn = el("select", { class: "ns-in" }, ["50", "100", "150", "200", "300", "500"].map((v) => el("option", { value: v }, "1/" + v)));
    scIn.value = "100";
    const pdfInfo = el("p", { class: "small" }, "");
    const pgRow = el("div", { class: "ns-row" }, lab("PDF 쪽"), pgIn);
    const allRow = el("button", { class: "b edit ns-all hidden", onclick: async () => { const r = await pagePicker(pdfs, picked); if (r && r.length) await applyPicked(r); } }, "");
    const pdfBox = el("div", { class: "ns-box hidden" }, allRow, el("div", { class: "ns-row" }, pgRow, lab("축척"), scIn), pdfInfo);
    const pdfWidth = () => { if (!pdf) return; pw.value = (pdf.wmm * (+scIn.value || 100) / 1000).toFixed(2);
      if (multiMode()) { pdfInfo.textContent = `고른 ${picked.length}쪽 → 도면 ${picked.length}장 (분류 '미정'). 가로 길이는 쪽마다 용지 × 축척 1/${scIn.value}. 이름은 '파일명-쪽' — 나중에 도면LIST에서 이름·분류를 바꾸세요.`; return; }
      pdfInfo.textContent = `${pdf.n}쪽 중 ${pgIn.value}쪽 · 용지 ${paperName(pdf.wmm, pdf.hmm)} (PDF에서 자동)${rot ? ` · ${rot}° 돌림` : ""} → 가로 ${pw.value} m`; };
    const syncMulti = () => {
      const m = multiMode();
      allRow.classList.toggle("hidden", pageTotal() <= 1);
      allRow.textContent = `📄 쪽 고르기 — ${picked.length} / ${pageTotal()}쪽 선택`;
      pgRow.classList.toggle("hidden", m); name.disabled = m; rotRow.classList.toggle("hidden", m || !file);
      pw.classList.toggle("hidden", m); if (pw.previousSibling) pw.previousSibling.classList.toggle("hidden", m);
      pdfWidth();
    };
    // 고른 쪽 적용: 1쪽 = 그 쪽을 미리보기 (이름 · 가로 길이 직접), 2쪽 이상 = 쪽마다 도면
    const applyPicked = async (r) => {
      picked = r; const f0 = r[0]; pdf = { doc: pdfs[f0.i].doc, n: pdfs[f0.i].n }; pgIn.value = f0.n; rot = f0.rot || 0;
      if (r.length === 1) { const nm0 = pdfs[f0.i].f.name.replace(/\.pdf$/i, "").slice(0, 30); name.value = pdfs[f0.i].n > 1 ? `${nm0}-${f0.n}` : nm0; }
      await pdfShow(); syncMulti();
    };
    const pdfShow = async () => {
      const n = Math.min(Math.max(parseInt(pgIn.value) || 1, 1), pdf.n); pgIn.value = n;
      await withBusy("PDF 올리는 중…", async () => {
        const inf = await pdfPageInfo(pdf.doc, n, rot); pdf.wmm = inf.wmm; pdf.hmm = inf.hmm; pdfWidth();
        file = await pdfRender(pdf.doc, n, 4000, rot); showPrev(file); warpBtn.classList.add("hidden"); rotRow.classList.toggle("hidden", multiMode());
      }, `${n}쪽 그리는 중`);
    };
    pgIn.onchange = () => { if (!pdf) return; picked = [{ i: Math.max(0, pdfs.findIndex((p) => p.doc === pdf.doc)), n: Math.min(Math.max(parseInt(pgIn.value) || 1, 1), pdf.n), rot }]; syncMulti(); pdfShow().catch((e) => toast("PDF: " + (e.message || e))); };
    scIn.onchange = pdfWidth;
    pdfIn.onchange = async (e) => {
      const fs = [...e.target.files]; e.target.value = ""; if (!fs.length) return;
      try {
        pdfs = [];
        await withBusy("PDF 올리는 중…", async (b) => {
          for (const [i, f] of fs.entries()) { b.set("PDF 올리는 중…", `${f.name} (${i + 1}/${fs.length})`, i / fs.length); await paint();
            const doc = await pdfOpen(f); pdfs.push({ f, doc, n: doc.numPages }); }
        }, fs[0].name);
        pdf = { doc: pdfs[0].doc, n: pdfs[0].n }; pgIn.value = 1; rot = 0; pdfBox.classList.remove("hidden");
        if (name.value === "1F" || !name.value.trim() || /^\d+F$/.test(name.value)) name.value = fs[0].name.replace(/\.pdf$/i, "").slice(0, 30);
        picked = [{ i: 0, n: 1 }];
        if (pageTotal() > 1) {                        // (v2.94) 여러 쪽 → 미리보기 보며 고르기
          const r = await pagePicker(pdfs, null);
          if (r && r.length) { await applyPicked(r); return; }
          picked = [];
          for (let i = 0; i < pdfs.length; i++) for (let n = 1; n <= pdfs[i].n; n++) picked.push({ i, n });   // 취소 = 예전처럼 모든 쪽 (쪽 고르기 단추로 다시)
        }
        await pdfShow(); syncMulti();
      } catch (er) { pdf = null; pdfs = []; pdfBox.classList.add("hidden"); prev.textContent = "PDF를 열 수 없습니다"; toast("PDF: " + (er.message || er), 4000); }
    };
    const camIn = el("input", { type: "file", accept: "image/*", capture: "environment", hidden: "" });
    const showPrev = (blob) => { prev.innerHTML = ""; prev.append(el("img", { src: URL.createObjectURL(blob) })); };
    const onFile = async (e) => { const f = e.target.files[0]; if (!f) return; file = f; rawFile = f; rot = 0; pdf = null; picked = []; pdfs = []; pdfBox.classList.add("hidden"); name.disabled = false; pw.classList.remove("hidden"); if (pw.previousSibling) pw.previousSibling.classList.remove("hidden");
      await withBusy("사진 올리는 중…", async () => { showPrev(f); const im = prev.querySelector("img"); if (im) await new Promise((r) => { im.onload = im.onerror = r; }); }, f.name || "");
      warpBtn.classList.remove("hidden"); rotRow.classList.remove("hidden"); };
    const warpBtn = el("button", { class: "b gray hidden", onclick: async () => {
      const out = await cornerEditor(file); if (out) { file = out; rawFile = out; rot = 0; showPrev(out); toast("반듯하게 폈습니다"); } } }, "📐 모서리 맞춰 펴기");
    // (v2.96) 도면 돌리기 — 세로로 놓인 도면 · 뒤집힌 도면. PDF = 그 각도로 다시 그림(확대해도 선명) · 사진 = 그림을 돌림
    const turn = async (d) => {
      if (!file) return;
      rot = ((rot + d) % 360 + 360) % 360;
      try {
        if (pdf) { if (picked.length === 1) picked[0].rot = rot; await pdfShow(); return; }
        await withBusy("도면 돌리는 중…", async () => { file = rot ? await rotateImage(rawFile || file, rot) : (rawFile || file); showPrev(file); });
      } catch (er) { toast("돌리지 못했습니다: " + (er.message || er), 3000); }
    };
    const rotLab = el("small", {}, "도면 돌리기");
    const rotRow = el("div", { class: "ns-row ns-rot hidden" }, rotLab,
      el("button", { class: "b gray", title: "왼쪽으로 90° (반시계)", onclick: () => turn(-90) }, "⟲ 90°"),
      el("button", { class: "b gray", title: "오른쪽으로 90° (시계)", onclick: () => turn(90) }, "⟳ 90°"),
      el("button", { class: "b gray", title: "거꾸로 (180°)", onclick: () => turn(180) }, "↕ 180°"));
    fileIn.onchange = onFile; camIn.onchange = onFile;
    const blankBox = el("div", { class: "ns-box" }, lab("크기 (가로 × 세로)"), el("div", { class: "ns-row" }, bw, el("span", {}, "×"), bh, el("span", {}, "m")),
      el("p", { class: "small" }, "격자(1 m) 위에 검측위치·스케치를 기록합니다."));
    const photoBox = el("div", { class: "ns-box hidden" },
      el("div", { class: "ns-row" }, el("button", { class: "b edit", onclick: () => camIn.click() }, "📷 촬영"),
        el("button", { class: "b gray", onclick: () => fileIn.click() }, "🖼 사진 선택"),
        el("button", { class: "b gray", onclick: () => pdfIn.click() }, "📄 PDF")), prev, rotRow, warpBtn, pdfBox, lab("도면 가로 실제 길이 (m)"), pw,
      el("p", { class: "small" }, "도면 사진·스캔·캡처·PDF를 배경으로 깝니다. PDF는 축척만 고르면 실제 치수가 맞습니다. 사진은 나중에 메뉴 › 📏 축척 맞추기로 아는 길이 두 점을 찍어 맞출 수 있습니다."),
      fileIn, camIn, pdfIn);
    const seg = el("div", { class: "dt-seg" },
      el("button", { class: "on", onclick: (e) => pick(e, "blank") }, "빈 도면 (격자)"),
      el("button", { onclick: (e) => pick(e, "photo") }, "사진·PDF 배경"));
    function pick(e, k) { kind = k; for (const b of seg.children) b.classList.toggle("on", b === e.target);
      blankBox.classList.toggle("hidden", k !== "blank"); photoBox.classList.toggle("hidden", k !== "photo"); }
    sheet((b) => b.append(el("h3", {}, newProject ? "새 조사 (DXF 없이)" : "도면 추가"),
      ...(newProject ? [lab("프로젝트(건물)"), proj] : [el("p", { class: "small" }, `프로젝트: ${S.meta.project || "-"}`)]),
      lab("도면(층) 이름"), name, lab("배경"), seg, blankBox, photoBox,
      el("div", { class: "btns" }, el("button", { class: "b gray", onclick: () => $("#modal").classList.remove("show") }, "취소"),
        el("span", { class: "sp" }),
        el("button", { class: "b ok", onclick: async () => {
          const nm = name.value.trim(); const pj = (newProject ? proj.value : S.meta.project || "").trim();
          if (kind === "photo" && multiMode()) {          // PDF 여러 장 → 도면 여러 장 (분류 '미정')
            if (newProject && !pj) { toast("프로젝트 이름을 입력하세요"); return; }
            $("#modal").classList.remove("show");
            await addPdfPages(newProject ? pj : null, pdfs, +scIn.value || 100, picked);
            return;
          }
          if (!nm) { toast("도면 이름을 입력하세요"); return; }
          if (newProject && !pj) { toast("프로젝트 이름을 입력하세요"); return; }
          const o = { name: nm, kind };
          if (kind === "blank") { o.w = +bw.value || 30; o.h = +bh.value || 20; }
          else { if (!file) { toast("사진·PDF를 고르세요"); return; } o.file = file; o.widthM = +pw.value || 40;
            if (pdf) { o.pdf = true; o.pdfRot = rot; try { o.pdfAx = await pdfAxes(pdf.doc, parseInt(pgIn.value) || 1, rot); } catch (er) { o.pdfAx = null; }
              Object.assign(o, { pdfBytes: pdf.doc._bytes, pdfFid: pdf.doc._fid, pdfName: pdf.doc._name, pdfPage: parseInt(pgIn.value) || 1 }); } }
          $("#modal").classList.remove("show");
          try {
            await withBusy(kind === "blank" ? "도면 만드는 중…" : "도면 올리는 중…", async () => {
              if (newProject) await createProject(pj, o);
              else { const nid = await addSheet(S.db, o); if (window.CO) CO.mark("sheet", nid); S.sheets = sheetList(); loadSheet(S.sheets.length - 1); persistSoon(); if (window.SH && SH.isOpen()) SH.render(); }
            }, nm);
            toast(`'${nm}' 도면을 만들었습니다 — 검측점을 찍으세요`);
          } catch (e) { toast("만들지 못했습니다: " + (e.message || e), 4000); }
        } }, "만들기"))));
  }

  // PDF 여러 개·여러 쪽 → 쪽마다 도면 한 장 (분류 '미정' — 도면LIST에서 지정)
  async function addPdfPages(newProj, pdfs, scale, picked) {
    const want = picked && picked.length ? new Set(picked.map((x) => `${x.i}:${x.n}`)) : null;   // (v2.94) 고른 쪽만
    const rotOfPage = new Map((picked || []).map((x) => [`${x.i}:${x.n}`, x.rot || 0]));           // (v2.96) 쪽마다 돌린 각도
    const total = want ? want.size : pdfs.reduce((a, p) => a + p.n, 0);
    const run1 = async (db, b) => {
      let k = 0, first = null;
      for (const [pi, p] of pdfs.entries()) {
        const base = p.f.name.replace(/\.pdf$/i, "").slice(0, 30);
        for (let n = 1; n <= p.n; n++) {
          if (want && !want.has(`${pi}:${n}`)) continue;
          k++; b.set("PDF 도면 올리는 중…", `${base} ${n}쪽 (${k}/${total})`, (k - 1) / total); await paint();
          const rt = rotOfPage.get(`${pi}:${n}`) || 0;
          const inf = await pdfPageInfo(p.doc, n, rt);
          const blob = await pdfRender(p.doc, n, 4000, rt);
          let ax = null; try { ax = await pdfAxes(p.doc, n, rt); } catch (er) { ax = null; }
          const id = await addSheet(db, { name: p.n > 1 ? `${base}-${n}` : base, kind: "photo", file: blob, widthM: inf.wmm * scale / 1000, pdf: true, pdfRot: rt, cat: "미정", pdfAx: ax,
            pdfBytes: p.doc._bytes, pdfFid: p.doc._fid, pdfName: p.doc._name, pdfPage: n });
          if (first == null) first = id;
          if (!newProj && window.CO) CO.mark("sheet", id);
        }
      }
      return first;
    };
    try {
      await withBusy("PDF 도면 올리는 중…", async (b) => {
        if (newProj) { await createProject(newProj, (db) => run1(db, b)); return; }
        const before = S.sheets.length;
        await run1(S.db, b);
        S.sheets = sheetList(); loadSheet(before); persistSoon(); if (window.SH && SH.isOpen()) SH.render();
      });
      toast(`PDF ${total}쪽 → 도면 ${total}장 추가 (분류 '미정') — 도면LIST에서 이름·분류를 정하세요`, 4000);
    } catch (e) { toast("PDF 도면을 만들지 못했습니다: " + (e.message || e), 4000); }
  }

  // ---------------------------------------------------------------- 축척 맞추기 (두 점 + 실제 길이)
  let calib = null;
  function startCalib() {
    if (!S.sheet) return;
    if (!S.sheet.extKind || S.sheet.members.length) { toast("DXF에서 만든 도면은 이미 실제 치수입니다"); return; }
    const dims = window.SK ? SK.list.filter((o) => o.kind === "dim" && !o.deleted && o.pts && o.pts.length >= 4) : [];
    const axes = axisGroups();                       // (v2.111) 축이 있으면 두 축 사이 거리로
    const two = () => { calib = []; hint(dims.length ? "📏 치수선을 누르거나, 길이를 아는 두 점을 차례로 누르세요" : "📏 길이를 아는 두 점을 차례로 누르세요"); draw(); };
    if (!dims.length && !axes.length) { two(); return; }
    // 축 · 스케치 치수가 있으면: 골라서 실제 길이만 적으면 됨 (두 점 찍기보다 정확)
    sheet((b) => {
      const close = () => $("#modal").classList.remove("show");
      b.append(el("h3", {}, "축척 맞추기"),
        ...(axes.length ? axisCalibBox(axes, close) : []),
        dims.length ? el("div", { class: "cal-h" }, "치수로 맞추기") : "",
        dims.length ? el("p", { class: "small" }, "길이를 아는 스케치 치수를 고르고 실제 길이를 적으세요. (도면에서 치수선을 직접 눌러도 됩니다)") : "",
        el("div", { class: "cal-dims" }, dims.map((d, i) => { const L = Math.round(Math.hypot(d.pts[2] - d.pts[0], d.pts[3] - d.pts[1]));
          return el("button", { class: "mi", onclick: () => { close(); SK.calibrateWith(d); } },
            el("b", {}, `치수 D${i + 1}`), el("small", {}, `지금 ${L.toLocaleString()} mm` + (d.val && Math.round(d.val) !== L ? ` · 적힌 값 ${Math.round(d.val).toLocaleString()} mm` : ""))); })),
        el("button", { class: "bigbtn", onclick: () => { close(); two(); } }, "두 점 찍어서 맞추기"),
        el("button", { class: "bigbtn ghost", onclick: close }, "취소"));
    });
  }
  // (v2.111) 축으로 축척 맞추기 — 나란한 축끼리 묶어 자리 순서대로 [[{name, off, p}] …] (2개 이상인 묶음만)
  function axisGroups() {
    const groups = [];
    for (const a of window.SK ? SK.list : []) {
      if (a.kind !== "axis" || a.deleted || !a.pts || a.pts.length < 4) continue;
      const p = a.pts, L = Math.hypot(p[2] - p[0], p[3] - p[1]); if (L < 1) continue;
      let ux = (p[2] - p[0]) / L, uy = (p[3] - p[1]) / L; if (ux < -1e-9 || (Math.abs(ux) < 1e-9 && uy < 0)) { ux = -ux; uy = -uy; }
      let g = groups.find((G) => Math.abs(G.ux * uy - G.uy * ux) < 0.02);
      if (!g) groups.push(g = { ux, uy, items: [] });
      g.items.push({ name: a.text || "이름 없음", off: (p[1] + p[3]) / 2 * g.ux - (p[0] + p[2]) / 2 * g.uy, p: [p[0], p[1]] });
    }
    for (const g of groups) { g.items.sort((a, b) => a.off - b.off); if (g.items[0] && Math.abs(g.uy) > Math.abs(g.ux)) g.items.reverse(); }     // 세로축 = 왼쪽부터 · 가로축 = 아래부터
    return groups.map((g) => g.items).filter((L) => Math.abs(L[L.length - 1].off - L[0].off) >= 10);
  }
  const wa = (n) => (/[0136-8LMNR]$/i.test(n) ? "과" : "와");      // C 와 D · X1 과 X2
  function calibrateAxes(a, b) {
    const cur = Math.abs(a.off - b.off); if (cur < 1) return;
    const v = parseFloat(String(prompt(`${a.name} ${wa(a.name)} ${b.name} 사이 실제 거리 (mm)\n(지금 도면상 ${Math.round(cur).toLocaleString()} mm)`, "") || "").replace(/,/g, ""));
    if (v > 0) rescale(v / cur, a.p[0], a.p[1]);
  }
  function axisCalibBox(groups, close) {
    const go = (a, b) => { close(); calibrateAxes(a, b); }, dist = (a, b) => Math.round(Math.abs(a.off - b.off));
    const pairs = groups.flatMap((L) => L.slice(1).map((b, i) => [L[i], b])).filter(([a, b]) => dist(a, b) >= 10);
    const out = [el("div", { class: "cal-h" }, "축으로 맞추기"), el("p", { class: "small" }, "두 축을 고르고 도면에 적힌 실제 거리를 적으세요."),
      el("div", { class: "cal-dims cal-ax" }, pairs.map(([a, b]) => el("button", { class: "mi", onclick: () => go(a, b) },
        el("b", {}, `${a.name} ${wa(a.name)} ${b.name} 사이`), el("small", {}, `지금 ${dist(a, b).toLocaleString()} mm`))))];
    if (groups.some((L) => L.length > 2)) {          // 떨어진 두 축 (예: 1 과 5)
      const all = groups.filter((L) => L.length > 2).flatMap((L) => L.map((x) => ({ x, L })));
      const s1 = el("select", { class: "ns-in" }, all.map((o, i) => el("option", { value: String(i) }, o.x.name))), s2 = el("select", { class: "ns-in" });
      const fill = () => { const o = all[+s1.value], rest = all.filter((r) => r.L === o.L && r !== o && dist(r.x, o.x) >= 10);
        s2.replaceChildren(...rest.map((r) => el("option", { value: String(all.indexOf(r)) }, r.x.name))); if (rest.length) s2.value = String(all.indexOf(rest[rest.length - 1])); };
      s1.onchange = fill; fill();
      out.push(el("div", { class: "ns-row cal-pick" }, el("small", {}, "떨어진 두 축"), s1, el("span", {}, "~"), s2,
        el("button", { class: "b ok", onclick: () => { if (all[+s1.value] && s2.value !== "") go(all[+s1.value].x, all[+s2.value].x); } }, "거리 적기")));
    }
    return out;
  }
  function tapCalib(x, y) {                 // returns true if handled
    if (!calib) return false;
    const dm = !calib.length && window.SK && SK.dimAt(x, y);       // 치수를 누르면 그 치수로
    if (dm) { calib = null; hint(""); SK.calibrateWith(dm); return true; }
    calib.push([x, y]); draw();
    if (calib.length < 2) return true;
    const [[ax, ay], [bx, by]] = calib; calib = null; hint("");
    const cur = Math.hypot(bx - ax, by - ay);
    if (cur < 1) { draw(); return true; }
    const v = parseFloat(prompt(`두 점 사이 실제 길이 (m)\n(지금 도면상 ${(cur / 1000).toFixed(3)} m)`, ""));
    if (!(v > 0)) { draw(); return true; }
    rescale(v * 1000 / cur, ax, ay);
    return true;
  }
  function drawCalib() {
    if (!calib) return;
    ctx.save(); ctx.strokeStyle = "#F28C28"; ctx.lineWidth = 3;
    for (const p of calib) { const [sx, sy] = w2s(...p); ctx.beginPath(); ctx.arc(sx, sy, 8, 0, 7); ctx.stroke(); }
    ctx.restore();
  }
  function rescale(f, ax, ay) {              // 도면 상대좌표 기준 (ax, ay) 중심으로 × f
    const sh = S.sheet, ox = sh.origin.ox, oy = sh.origin.oy;
    if (window.CO && CO.active()) {           // 협업: 다른 검토자 기록이 있는 도면은 축척을 바꾸지 않음
      const others = q("SELECT rec FROM surveys WHERE sheet_id=? AND deleted=0", [sh.id]).map((r) => JSON.parse(r.rec)).concat(
        q("SELECT data AS rec FROM sketches WHERE sheet_id=? AND deleted=0", [sh.id]).map((r) => JSON.parse(r.rec))).filter((o) => !CO.mine(o));
      if (others.length) { toast(`다른 검토자 기록 ${others.length}개가 있는 도면은 축척을 바꿀 수 없습니다 (도면을 만든 사람만, 공유 전에)`, 4500); return; }
      CO.mark("sheet", sh.id);
    }
    const R = (x, y) => [ax + (x - ax) * f, ay + (y - ay) * f];
    const RA = (x, y) => { const [rx, ry] = R(x - ox, y - oy); return [rx + ox, ry + oy]; };   // 절대좌표용
    // 도면 크기: 원점(0,0)과 (w,h) 모두 변환 → 새 원점 이동
    const [nx0, ny0] = R(0, 0), [nx1, ny1] = R(sh.ext.w, sh.ext.h);
    const ext = { w: Math.round(nx1 - nx0), h: Math.round(ny1 - ny0) };
    const shift = (flat) => { const o = []; for (let i = 0; i + 1 < flat.length; i += 2) { const [x, y] = R(flat[i], flat[i + 1]); o.push(Math.round(x - nx0), Math.round(y - ny0)); } return o; };
    const bg = shift(sh.bg);
    run("UPDATE sheets SET extents=?, background=? WHERE id=?", [JSON.stringify(ext), JSON.stringify(bg), sh.id]);
    if (sh.imgRect) {
      const [a, b] = R(sh.imgRect[0], sh.imgRect[1]), [c, d] = R(sh.imgRect[2], sh.imgRect[3]);
      run("UPDATE sheet_ext SET rect=? WHERE sheet_id=?", [JSON.stringify([a - nx0 + ox, b - ny0 + oy, c - nx0 + ox, d - ny0 + oy]), sh.id]);
    }
    for (const r of q("SELECT uid, rec, deleted FROM surveys WHERE sheet_id=?", [sh.id])) {
      const rec = JSON.parse(r.rec);
      if (rec.x != null) { const [x, y] = RA(rec.x, rec.y); rec.x = x - nx0; rec.y = y - ny0; }
      if (rec.area && rec.area.length === 4) { const [a0, a1] = RA(rec.area[0], rec.area[1]), [a2, a3] = RA(rec.area[2], rec.area[3]); rec.area = [a0 - nx0, a1 - ny0, a2 - nx0, a3 - ny0]; }
      if (rec.poly) { const o = []; for (let i = 0; i + 1 < rec.poly.length; i += 2) { const [px, py] = RA(rec.poly[i], rec.poly[i + 1]); o.push(Math.round(px - nx0), Math.round(py - ny0)); } rec.poly = o; }
      if (rec.line) { const o = []; for (let i = 0; i + 1 < rec.line.length; i += 2) { const [px, py] = RA(rec.line[i], rec.line[i + 1]); o.push(Math.round(px - nx0), Math.round(py - ny0)); } rec.line = o; }
      for (const k of ["bx", "by", "dx", "dy"]) if (typeof rec[k] === "number") rec[k] *= f;
      rec.updated = nowIso();
      run("UPDATE surveys SET rec=?, updated=? WHERE uid=?", [JSON.stringify(rec), rec.updated, r.uid]);
      if (window.CO) CO.mark("rec", r.uid);
    }
    for (const r of q("SELECT uid, data, deleted FROM sketches WHERE sheet_id=?", [sh.id])) {
      const d = JSON.parse(r.data), o = [];
      for (let i = 0; i + 1 < d.pts.length; i += 2) { const [x, y] = RA(d.pts[i], d.pts[i + 1]); o.push(Math.round(x - nx0), Math.round(y - ny0)); }
      d.pts = o; d.updated = nowIso();
      if (d.kind === "column" && d.b && d.h && o.length >= 4) {         // 기둥 크기(mm)는 그대로, 위치만
        const cx = (o[0] + o[2]) / 2, cy = (o[1] + o[3]) / 2; d.pts = [cx - d.b / 2, cy - d.h / 2, cx + d.b / 2, cy + d.h / 2].map(Math.round); }
      run("UPDATE sketches SET data=?, updated=? WHERE uid=?", [JSON.stringify(d), d.updated, r.uid]);
      if (window.CO) CO.mark("sk", r.uid);
    }
    // 전차보고서 인식 위치 · 외관사진 위치도 같은 도면이면 같이 (도면과 점이 어긋나지 않게)
    const T = (x, y) => { const [a, b] = RA(x, y); return [Math.round((a - nx0) * 10) / 10, Math.round((b - ny0) * 10) / 10]; };
    const aid = ((S.sheets || [])[S.sheetIdx] || {}).analysis_id;
    try {
      const pr = JSON.parse(S.meta.prev_report || "null"); let n = 0;
      if (pr) {
        for (const it of pr.items || []) for (const q of it.pts || []) if (aid != null && q[4] === aid) { [q[0], q[1]] = T(q[0], q[1]); if (q.length >= 4) [q[2], q[3]] = T(q[2], q[3]); n++; }
        if (n) saveMeta("prev_report", JSON.stringify(pr));
      }
      const mk = JSON.parse(S.meta.prev_marks || "{}"); let m = 0;
      for (const v of Object.values(mk)) if (v && aid != null && v.aid === aid) { [v.x, v.y] = T(v.x, v.y); if (v.bx != null) [v.bx, v.by] = T(v.bx, v.by); m++; }
      if (m) saveMeta("prev_marks", JSON.stringify(mk));
    } catch (e) { /* 전차보고서 없음 */ }
    persistSoon(); loadSheet(S.sheetIdx);
    toast(`축척을 맞췄습니다 (×${f.toFixed(3)})`);
  }

  // ---------------------------------------------------------------- (v2.111) 이미 넣은 도면 돌리기 (시계 방향 90 · 180 · 270)
  //   그림 · 격자 · 검측점 · 스케치 · 축 · 전차 위치를 모두 같이 돌림. origin.turn = 지금까지 돌린 각도 → PC 가져오기가 같은 만큼 돌림 (link/sync.py _phone_turn)
  const prevRep = () => { try { return JSON.parse(S.meta.prev_report || "null"); } catch (e) { return null; } };
  function turnWhy(id) {                       // 돌릴 수 없으면 그 이유, 되면 ""
    const s = q("SELECT analysis_id, members, origin FROM sheets WHERE id=?", [id])[0]; if (!s) return "도면이 없습니다";
    if ((JSON.parse(s.origin || "{}") || {}).dev) return "전개도는 돌릴 수 없습니다";
    if (!q("SELECT 1 FROM sheet_ext WHERE sheet_id=?", [id]).length || s.members !== "[]") return "PC 에서 부재를 인식한 도면(DXF)은 돌릴 수 없습니다";
    if (s.analysis_id != null && ((prevRep() || {}).overlays || []).some((o) => o.dst === s.analysis_id || o.src === s.analysis_id)) return "전차도면을 겹쳐 둔 도면은 돌릴 수 없습니다";
    if (window.CO && CO.active()) return "협업 서버에 연결된 조사에서는 돌릴 수 없습니다";
    return "";
  }
  async function turnImage(bytes, mime, deg) {     // 크기는 그대로 돌림 (다시 줄이지 않음)
    const im = await loadImg(new Blob([bytes], { type: mime || "image/jpeg" })), w = im.naturalWidth, h = im.naturalHeight, side = deg % 180 !== 0;
    const c = document.createElement("canvas"); c.width = side ? h : w; c.height = side ? w : h;
    const g = c.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height);
    g.translate(c.width / 2, c.height / 2); g.rotate(deg * Math.PI / 180); g.drawImage(im, -w / 2, -h / 2); URL.revokeObjectURL(im.src);
    const b = await new Promise((res) => c.toBlob(res, "image/jpeg", 0.92)); if (!b) throw new Error("그림이 너무 큽니다");
    return { data: new Uint8Array(await b.arrayBuffer()), w: c.width, h: c.height };
  }
  let turning = false;
  async function turnSheet(id, deg) {
    deg = ((deg % 360) + 360) % 360; if (!deg || turning) return false;
    const why = turnWhy(id); if (why) { toast(why, 3500); return false; }
    if (S.sheet && S.sheet.id === id && !guardEdit()) return false;
    turning = true;
    try {
      await withBusy("도면 돌리는 중…", async () => {
        const e0 = q("SELECT image, mime FROM sheet_ext WHERE sheet_id=?", [id])[0];
        const img = e0 && e0.image ? await turnImage(e0.image, e0.mime, deg) : null;
        applyTurn(id, deg, img);                   // 여기부터는 한 번에 (중간에 끊기지 않게)
      });
    } catch (e) { toast("돌리지 못했습니다: " + (e.message || e), 4000); return false; } finally { turning = false; }
    persistSoon(); sheetBgCache.delete(id);
    if (S.sheet && S.sheet.id === id) loadSheet(S.sheetIdx);
    return true;
  }
  function applyTurn(id, deg, img) {
    const s = q("SELECT * FROM sheets WHERE id=?", [id])[0], o = JSON.parse(s.origin || "{}"), { w, h } = JSON.parse(s.extents), ox = o.ox || 0, oy = o.oy || 0;
    const P0 = (x, y) => (deg === 90 ? [y, w - x] : deg === 180 ? [w - x, h - y] : [h - y, x]);          // 도면 상대좌표 (왼쪽 아래 0,0)
    const PA = (x, y) => { const [a, b] = P0(x - ox, y - oy); return [a + ox, b + oy]; };                  // 절대좌표
    const V = (x, y) => (deg === 90 ? [y, -x] : deg === 180 ? [-x, -y] : [-y, x]);                         // 방향 (번호 자리)
    const flat = (F, a) => { const out = []; for (let i = 0; i + 1 < a.length; i += 2) out.push(...F(a[i], a[i + 1]).map(Math.round)); return out; };
    const box = (F, a) => { const [x0, y0] = F(a[0], a[1]), [x1, y1] = F(a[2], a[3]); return [Math.min(x0, x1), Math.min(y0, y1), Math.max(x0, x1), Math.max(y0, y1)]; };
    const side = deg !== 180, now = nowIso();
    run("BEGIN");
    try {
      o.turn = ((o.turn || 0) + deg) % 360;
      if (q("SELECT 1 FROM sheet_pdf WHERE sheet_id=?", [id]).length) o.pdfRot = ((+o.pdfRot || 0) + deg) % 360;
      if (o.pdfAxes) {                             // 축 위치 비율: 세로축 [이름, x] · 가로축 [이름, y(아래 0)]
        const inv = (L) => L.map(([n, f]) => [n, 1 - f]).reverse(), { v = [], h: hh = [] } = o.pdfAxes;
        o.pdfAxes = deg === 90 ? { v: hh, h: inv(v) } : deg === 180 ? { v: inv(v), h: inv(hh) } : { v: inv(hh), h: v };
      }
      for (const k of ["bgt", "axt"]) if (o[k]) o[k] = o[k].map((t) => { const [x, y] = P0(t[1], t[2]), n = [t[0], x, y, ...t.slice(3)]; if (n.length > 4) n[4] = (((+n[4] || 0) - deg) % 360 + 360) % 360; return n; });
      run("UPDATE sheets SET origin=?, extents=?, background=?, grid=? WHERE id=?", [JSON.stringify(o), JSON.stringify(side ? { w: h, h: w } : { w, h }),
        JSON.stringify(flat(P0, JSON.parse(s.background || "[]"))), JSON.stringify(flat(P0, JSON.parse(s.grid || "[]"))), id]);
      const ex = q("SELECT rect, iw, ih FROM sheet_ext WHERE sheet_id=?", [id])[0];
      run("UPDATE sheet_ext SET rect=?, iw=?, ih=? WHERE sheet_id=?", [ex.rect ? JSON.stringify(box(PA, JSON.parse(ex.rect))) : ex.rect, img ? img.w : ex.iw, img ? img.h : ex.ih, id]);
      if (img) run("UPDATE sheet_ext SET image=?, mime='image/jpeg' WHERE sheet_id=?", [img.data, id]);
      for (const r of q("SELECT uid, rec, deleted FROM surveys WHERE sheet_id=?", [id])) {
        const d = JSON.parse(r.rec);
        if (d.x != null) [d.x, d.y] = PA(d.x, d.y);
        if (d.area && d.area.length === 4) d.area = box(PA, d.area);
        if (d.poly) d.poly = flat(PA, d.poly);
        if (d.line) d.line = flat(PA, d.line);
        for (const [a, b] of [["bx", "by"], ["dx", "dy"]]) if (typeof d[a] === "number" && typeof d[b] === "number") [d[a], d[b]] = V(d[a], d[b]);
        if (!r.deleted) d.updated = now;
        run("UPDATE surveys SET rec=?, updated=? WHERE uid=?", [JSON.stringify(d), d.updated || now, r.uid]);
      }
      for (const r of q("SELECT uid, data, deleted, updated FROM sketches WHERE sheet_id=?", [id])) {
        const d = JSON.parse(r.data); if (!Array.isArray(d.pts)) continue;
        d.pts = d.kind === "column" && d.pts.length === 4 ? box(PA, d.pts).map(Math.round) : flat(PA, d.pts);
        if (d.kind === "column" && side && d.b && d.h) [d.b, d.h] = [d.h, d.b];
        if (d.kind === "img") d.rot = ((((+d.rot || 0) - deg) % 360) + 360) % 360;       // rot = 반시계 방향
        if (!r.deleted) d.updated = now;
        run("UPDATE sketches SET data=?, updated=? WHERE uid=?", [JSON.stringify(d), r.deleted ? r.updated : now, r.uid]);
      }
      run("COMMIT");
    } catch (e) { run("ROLLBACK"); throw e; }
    const aid = s.analysis_id; if (aid == null) return;                    // 전차보고서 손상 · 외관사진 위치 (PC 도면)
    const T = (x, y) => PA(x, y).map((v) => Math.round(v * 10) / 10);
    try {
      const pr = prevRep(); let n = 0;
      if (pr) for (const it of pr.items || []) for (const z of it.pts || []) if (z[4] === aid) { [z[0], z[1]] = T(z[0], z[1]); [z[2], z[3]] = T(z[2], z[3]); n++; }
      if (n) saveMeta("prev_report", JSON.stringify(pr));
      const mk = JSON.parse(S.meta.prev_marks || "{}"); let m = 0;
      for (const v of Object.values(mk)) if (v && v.aid === aid) { [v.x, v.y] = T(v.x, v.y); if (v.bx != null) [v.bx, v.by] = T(v.bx, v.by); m++; }
      if (m) saveMeta("prev_marks", JSON.stringify(mk));
    } catch (e) { console.warn("전차 위치 돌리기", e); }
  }
  // 도면 LIST ⋯ 안의 '현재도면 회전' 줄
  function turnRow(id, done) {
    const why = turnWhy(id), bg = why ? null : sheetBg(id);
    const go = async (d) => { if (await turnSheet(id, d)) { const s = S.sheets.find((x) => x.id === id); toast(`${s ? s.name : "도면"} — ${d === 180 ? "180°" : d === 90 ? "오른쪽으로 90°" : "왼쪽으로 90°"} 돌렸습니다`); done(); } };
    return el("div", { class: "sk-numrow sh-turn" }, el("span", { class: "sk-lab" }, "현재도면 회전"),
      ...(why ? [el("small", {}, why)] : [el("button", { class: "b gray", title: "왼쪽으로 90° (반시계)", onclick: () => go(-90) }, "⟲ 90°"),
        el("button", { class: "b gray", title: "오른쪽으로 90° (시계)", onclick: () => go(90) }, "⟳ 90°"),
        el("button", { class: "b gray", title: "거꾸로 (180°)", onclick: () => go(180) }, "↕ 180°"),
        bg ? el("img", { class: "sh-turn-pv", src: bg.img.src, alt: "" }) : ""]));
  }

  // ---------------------------------------------------------------- (v2.111) 도면 복사: 도면 그림 + 축 (고르면 스케치도) → '도면명-01'. 검측점 · 사진 · 전개도 표시는 복사하지 않음
  function copyName(base) { const used = new Set(q("SELECT name FROM sheets").map((r) => r.name)); let k = 1, n; do n = `${base}-${String(k++).padStart(2, "0")}`; while (used.has(n)); return n; }
  function copySheet(id, withSk) {
    const s = q("SELECT * FROM sheets WHERE id=?", [id])[0]; if (!s) return null;
    const o = JSON.parse(s.origin || "{}"); if (o.dev) return null;
    const nid = q("SELECT MAX(id) AS m FROM sheets")[0].m + 1, seq = (q("SELECT MAX(seq) AS m FROM sheets")[0].m || 0) + 1, base = o.copyOf || s.name, name = copyName(base); o.copyOf = base;
    run("CREATE TABLE IF NOT EXISTS sheet_uid (sheet_id INTEGER PRIMARY KEY, suid TEXT)");
    run("BEGIN");
    try {
      run("INSERT INTO sheets (id, analysis_id, seq, name, origin, extents, members, background, grid) VALUES (?,?,?,?,?,?,?,?,?)", [nid, null, seq, name, JSON.stringify(o), s.extents, s.members, s.background, s.grid]);
      if (q("SELECT 1 FROM sheet_ext WHERE sheet_id=?", [id]).length)
        run("INSERT INTO sheet_ext (sheet_id, suid, kind, image, mime, iw, ih, rect) SELECT ?, ?, kind, image, mime, iw, ih, rect FROM sheet_ext WHERE sheet_id=?", [nid, "sh_" + uid().slice(0, 16), id]);
      else run("INSERT OR REPLACE INTO sheet_uid (sheet_id, suid) VALUES (?,?)", [nid, "sh_" + uid().slice(0, 16)]);
      run("INSERT INTO sheet_pdf (sheet_id, page, data, fid) SELECT ?, page, data, fid FROM sheet_pdf WHERE sheet_id=?", [nid, id]);
      try { run("INSERT INTO sheet_marks (sheet_id, data) SELECT ?, data FROM sheet_marks WHERE sheet_id=?", [nid, id]); } catch (e) { /* 표 없음 */ }
      for (const r of q("SELECT data FROM sketches WHERE sheet_id=? AND deleted=0", [id])) {
        const d = JSON.parse(r.data), ax = d.kind === "axis"; if (d.dev || d.gen || (!ax && (!withSk || d.src === "pc"))) continue;      // PC 부재는 도면(members)에 같이 들어 있음
        for (const k of ["src", "ax", "mid", "pck", "pc_ax", "pc_mid", "owner"]) delete d[k];
        d.uid = uid(); d.updated = nowIso(); d.inspector = inspector(); d.date = today(); if (window.CO) CO.stamp(d);
        run("INSERT INTO sketches (uid, sheet_id, updated, deleted, data) VALUES (?,?,?,0,?)", [d.uid, nid, d.updated, JSON.stringify(d)]);
        if (window.CO) CO.mark("sk", d.uid);
      }
      run("COMMIT");
    } catch (e) { run("ROLLBACK"); throw e; }
    if (window.CO) CO.mark("sheet", nid);
    try {                                          // '↕ 순서' 로 정한 순서가 있으면 원본 바로 아래로
      const ord = JSON.parse(S.meta.sheet_order_m || "null"), i = ord && Array.isArray(ord.ids) ? ord.ids.indexOf(id) : -1;
      if (i >= 0) { ord.ids.splice(i + 1, 0, nid); saveMeta("sheet_order_m", JSON.stringify(ord)); }
    } catch (e) { /* 순서 없음 */ }
    S.sheets = sheetList(); persistSoon();
    return { id: nid, name };
  }
  function copyDialog() {
    if (!S.db) { toast("조사 파일을 먼저 여세요"); return; }
    if (!guardEdit()) return;
    const L = S.sheets.filter((s) => !sheetOrigin(s.id).dev); if (!L.length) { toast("복사할 도면이 없습니다"); return; }
    let sel = S.sheet && L.some((s) => s.id === S.sheet.id) ? S.sheet.id : L[0].id, withSk = false;
    sheet((b) => {
      const close = () => $("#modal").classList.remove("show");
      const render = () => {
        const top = b.querySelector(".cp-list") ? b.querySelector(".cp-list").scrollTop : null, one = L.find((s) => s.id === sel);
        const list = el("div", { class: "sheets-list cp-list" }, L.map((s) => el("button", { class: "sh-main" + (s.id === sel ? " cur" : ""), "aria-pressed": String(s.id === sel), onclick: () => { sel = s.id; render(); } },
          el("span", {}, s.name), el("span", {}, el("em", { class: "sh-cat" }, s.cat || "미정")))));
        b.replaceChildren(el("h3", {}, "도면 복사"), el("p", { class: "small" }, "복사할 도면을 고르세요. 도면과 축을 복사하고, 검측점 · 사진 · 전개도는 복사하지 않습니다."), list,
          el("label", { class: "cp-sk" }, (() => { const c = el("input", { type: "checkbox" }); c.checked = withSk; c.onchange = () => { withSk = c.checked; }; return c; })(), " 스케치도 같이 복사"),
          el("p", { class: "cp-to" }, "새 도면 이름: ", el("b", {}, copyName(sheetOrigin(one.id).copyOf || one.name))),
          el("div", { class: "btns" }, el("button", { class: "b gray", onclick: close }, "취소"), el("span", { class: "sp" }),
            el("button", { class: "b ok", onclick: () => { close();
              try { const r = copySheet(sel, withSk); if (!r) return; loadSheet(S.sheets.findIndex((s) => s.id === r.id)); if (window.SH && SH.isOpen()) SH.render(); toast(`'${r.name}' 도면을 만들었습니다`); }
              catch (e) { toast("복사하지 못했습니다: " + (e.message || e), 4000); } } }, "복사")));
        if (top != null) list.scrollTop = top; else { const c = list.querySelector(".cur"); if (c) setTimeout(() => c.scrollIntoView({ block: "nearest" }), 0); }
      };
      render();
    });
  }

  // ---------------------------------------------------------------- buttons
  $("#miCopy").onclick = () => { $("#menu").classList.remove("show"); copyDialog(); };
  $("#btnNew").onclick = () => dialog(true);
  $("#miNew").onclick = () => { $("#menu").classList.remove("show"); dialog(!S.db); };
  $("#miCalib").onclick = () => { $("#menu").classList.remove("show"); startCalib(); };

  return { turnSheet, turnRow, copySheet, copyDialog, axisGroups, pdfAxes, axesFromItems, sheetAxisItems, recognizeAxes, axesMenu, dialog, addSheet, createProject, startCalib, tapCalib, drawCalib, rescale, get calibrating() { return !!calib; } };
})();
window.NS = NS;
