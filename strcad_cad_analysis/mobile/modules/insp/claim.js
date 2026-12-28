// StrCAD 정기점검 › 기성청구서 — 청구공문 · 기성청구내역서 · 첨부(사업자등록증 · 통장사본) → 한글 · 워드 · PDF · 엑셀(내역서)
//   CLAIM.open(용역, {L 회차들} 또는 {c 청구 기록}, 기록하기 함수)     화면 열기
//   lines() · sums()                                    내역서 숫자: 계약 · 전회 · 금회 · 누계
//   letter() · sheetPages() · attach() · build()        공문 · 내역서 · 첨부의 글과 칸.  문구를 고치려면 letter()
//   corpSheet()                                         우리 회사 정보와 첨부 파일 등록 (여러 회사도 됨)
//   draw() · pdf() · xlsx()                             미리보기 · PDF · 엑셀.  한글 · 워드는 out.js
//   회사 정보와 첨부는 store.js 가 이 기기에만 저장 (서버로 보내지 않음). 공문 정보(문서번호 · 수신 …)는 청구 기록 data.doc 에 함께 저장
"use strict";

const CLAIM = (() => {
  const { T, S, h, wide, won, chips, can, toast, sheet, field, tag } = TU;
  const { ST, PAGE, TW, LINE } = REPORT, PT = 0.3528, FULL = PAGE.h - PAGE.top - PAGE.bottom - 8, BLANK = "○○○○";
  // 이 서류만 쓰는 글자 모양 [크기 pt, 굵게, 색, 맞춤, 위 간격 mm, 아래 간격 mm]
  Object.assign(ST, { corp: [24, 1, "", "CENTER", 0, 2], corpS: [10, 0, "", "CENTER", 0, 0], ltr: [12, 0, "", "LEFT", 0, 3], ltd: [12, 0, "", "LEFT", 0, 0], ltb: [12, 1, "", "LEFT", 0, 0], sign: [18, 1, "", "CENTER", 0, 0], doc1: [18, 1, "", "CENTER", 0, 6], n8: [7.5, 0, "", "RIGHT", 0, 0], b8: [7.5, 1, "", "RIGHT", 0, 0], t8: [8, 0, "", "LEFT", 0, 0], c8: [8, 0, "", "CENTER", 0, 0], h8: [8, 1, "", "CENTER", 0, 0] });
  const ATT = [["biz", "사업자등록증"], ["bank", "통장사본"]];
  const CORP = [["name", "회사 이름"], ["ceo", "대표자"], ["no", "사업자등록번호"], ["addr", "주소"], ["tel", "전화"], ["fax", "팩스"], ["bank", "입금 은행"], ["acc", "계좌번호"], ["holder", "예금주"]];
  const DOC = [["num", "문서번호"], ["date", "시행일자", "date"], ["to", "수신"], ["cc", "참조"], ["title", "제목"], ["cname", "계약 이름"], ["cno", "계약번호 (없으면 비워 두세요)"]];
  let R = null, box = null;                               // R = 열려 있는 청구서 {j, c, L, no, d 공문 정보, corp 회사 번호, tab, side, record}
  let CO = { own: "", list: [], pics: [] };               // 회사 정보 · 첨부 그림

  // ------------------------------------------------------------------ 회사 정보 · 첨부 (이 기기에만)
  const owner = () => (S.mode === "demo" ? "demo" : S.uid) + "|corps";
  async function load() {
    const own = owner(); if (CO.own === own) return;
    const [d, pics] = await Promise.all([PST.draft(own), PST.photos(own)]); let list = d.list || [];
    if (!list.length) { let o = {}; try { o = JSON.parse(localStorage.getItem("insp.org." + (S.mode === "demo" ? "demo" : S.uid)) || "{}") || {}; } catch (e) { /* 처음 */ }
      list = [S.mode === "demo" ? { id: "c1", name: "가상안전진단(주)", ceo: "나대표", no: "000-00-00000", addr: "가상시 예시구 보기로 1", tel: "02-000-0000", fax: "02-000-0001", bank: "예시은행", acc: "000-000000-00-000", holder: "가상안전진단(주)" } : { id: "c1", name: o.org || S.org || "", ceo: o.ceo || "", addr: o.orgAddr || "" }]; }
    CO = { own, list, pics };
  }
  const keep = () => PST.save({ own: CO.own, list: CO.list });
  const corp = () => CO.list.find((x) => x.id === (R && R.corp)) || CO.list[0], atts = (k) => CO.pics.filter((p) => p.corp === corp().id && p.kind === k);
  // 사진 또는 PDF(쪽마다 그림으로 바꿈)
  let pj = null; const pdfjs = () => pj || (pj = new Promise((ok, no) => { const B = new URL("../../vendor/pdfjs/", location.href).href, s = document.createElement("script"); s.src = B + "pdf.min.js"; s.onload = () => { window.pdfjsLib.GlobalWorkerOptions.workerSrc = B + "pdf.worker.min.js"; ok(B); }; s.onerror = () => { pj = null; no(new Error("PDF를 읽는 도구를 열지 못했습니다")); }; document.head.append(s); }));
  async function images(f) {
    if (!(f.type === "application/pdf" || /\.pdf$/i.test(f.name))) return [f];
    const B = await pdfjs(), doc = await window.pdfjsLib.getDocument({ data: new Uint8Array(await f.arrayBuffer()), isEvalSupported: false, cMapUrl: B + "cmaps/", cMapPacked: true, standardFontDataUrl: B + "standard_fonts/" }).promise, out = [];
    try { for (let i = 1; i <= Math.min(5, doc.numPages); i++) { const pg = await doc.getPage(i), v0 = pg.getViewport({ scale: 1 }), v = pg.getViewport({ scale: 2000 / Math.max(v0.width, v0.height) }), c = h("canvas", { width: Math.round(v.width), height: Math.round(v.height) }), g = c.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height); await pg.render({ canvasContext: g, viewport: v }).promise; out.push(await new Promise((r) => c.toBlob(r, "image/jpeg", 0.92))); c.width = c.height = 0; } } finally { doc.destroy(); }
    return out;
  }
  async function putAtt(corpId, kind, f) {
    const L = [], at = Date.now(); for (const [i, b] of (await images(f)).entries()) L.push(await PST.fit({ id: `${at.toString(36)}_${kind}${i}`, own: CO.own, at: at + i, corp: corpId, kind, blob: b }));
    if (!L.length) throw new Error("빈 파일입니다");
    for (const p of L) await PST.put(p); await dropAtt(corpId, kind, L.map((p) => p.id)); CO.pics.push(...L);          // 새것을 넣은 뒤에 옛것을 지움
  }
  async function dropAtt(corpId, kind, but = []) { for (const p of CO.pics.filter((x) => x.corp === corpId && x.kind === kind && !but.includes(x.id))) { await PST.del(CO.own, p.id); CO.pics = CO.pics.filter((x) => x !== p); url.delete(p.id); } }
  const url = new Map(), src = (p) => { if (!url.has(p.id)) url.set(p.id, URL.createObjectURL(p.th || p.blob)); return url.get(p.id); };
  async function corpSheet(after) {
    if (!can()) return; try { await load(); } catch (e) { return toast("회사 정보를 읽지 못했습니다: " + e.message); }
    let id = corp().id, busy = "";
    sheet("우리 회사 정보 · 첨부 서류", ({ close, paint, fail }) => {
      const C = CO.list.find((x) => x.id === id) || CO.list[0], store = () => keep().catch((e) => fail("저장하지 못했습니다: " + e.message)), done = () => { close(); if (after) after(); };
      const pick = (kind, cam) => () => { const inp = h("input", { type: "file", accept: cam ? "image/*" : "image/*,application/pdf", capture: cam ? "environment" : null, style: "display:none", "data-att": kind }); document.body.append(inp); inp.addEventListener("cancel", () => inp.remove());
        inp.addEventListener("change", async () => { const f = inp.files[0]; inp.remove(); if (!f) return; busy = kind; paint(); let er = ""; try { await putAtt(C.id, kind, f); await keep(); } catch (e) { er = "파일을 넣지 못했습니다: " + (e.message || e); } busy = ""; paint(); if (er) fail(er); else if (R) paint0(); }); inp.click(); };
      return { submit: done, foot: h("button", { class: "bt p", type: "submit" }, "확인"), body: [
        h("div", { class: "nt" }, "이 기기에만 저장됩니다. 다른 기기에서도 쓰려면 그 기기에서 한 번 더 넣어 주세요."),
        h("div", { class: "row wrap" }, CO.list.length > 1 ? chips(CO.list.map((x) => [x.id, x.name || "이름 없음"]), C.id, (k) => { id = k; paint(); }) : "", h("button", { class: "bt", onclick: () => { id = T.nid("c"); CO.list.push({ id, name: "" }); store(); paint(); } }, "+ 다른 회사"),
          CO.list.length > 1 ? h("button", { class: "bt x", onclick: async () => { if (!confirm(`'${C.name || "이름 없음"}' 회사 정보와 첨부를 지울까요?`)) return; try { for (const [k] of ATT) await dropAtt(C.id, k); CO.list = CO.list.filter((x) => x !== C); id = CO.list[0].id; await keep(); paint(); } catch (e) { fail("지우지 못했습니다: " + e.message); } } }, "이 회사 지우기") : ""),
        h("div", { class: "g2 one" }, CORP.map(([k, l]) => field(l, h("input", { class: "in", maxlength: 100, value: C[k] || "", oninput: (e) => { C[k] = e.target.value; store(); } })))),
        h("div", { class: "g2 one" }, ATT.map(([k, l]) => { const P = CO.pics.filter((p) => p.corp === C.id && p.kind === k); return h("section", { class: "cd at", "data-kind": k }, h("h3", {}, l, h("span", { class: "sp" }), busy === k ? tag("넣는 중", "y") : P.length ? tag(P.length > 1 ? `${P.length}쪽 등록됨` : "등록됨", "g") : tag("없음", "w")),
          P.length ? h("img", { src: src(P[0]), alt: l }) : h("div", { class: "emp" }, "사진이나 PDF를 넣어 주세요."), h("div", { class: "row wrap" }, h("button", { class: "bt", disabled: !!busy, onclick: pick(k) }, P.length ? "바꾸기" : "파일 고르기"), STR.pc ? "" : h("button", { class: "bt", disabled: !!busy, onclick: pick(k, 1) }, "찍기"), P.length ? h("button", { class: "bt x", disabled: !!busy, onclick: async () => { if (!confirm(`${l}을 이 기기에서 지울까요?`)) return; try { await dropAtt(C.id, k); paint(); if (R) paint0(); } catch (e) { fail("지우지 못했습니다: " + e.message); } } }, "지우기") : "")); }))] };
    });
  }

  // ------------------------------------------------------------------ 숫자.  공종 · 대상 · 단가가 같은 회차를 한 줄로
  function lines() {
    const M = new Map(), now = new Set(R.L.map((x) => x.id)), CN = new Map(T.claims(R.j.id).map((c) => [c.id, c.data.no]));
    for (const x of T.rounds(R.j.id)) { const d = x.data, k = [d.l, d.t || "", +d.pr || 0].join("|"), o = M.get(k) || { n: [d.l, d.t].filter(Boolean).join(" "), pr: +d.pr || 0, q: 0, a: 0, b: 0 }; o.q++; if (now.has(x.id)) o.b++; else if (d.cl && CN.has(d.cl) && CN.get(d.cl) < R.no) o.a++; M.set(k, o); }
    return [...M.values()];
  }
  function sums(L) {
    const s = (f) => T.sum(L, (x) => f(x) * x.pr), q = (f) => T.sum(L, f), F = [(x) => x.q, (x) => x.a, (x) => x.b, (x) => x.a + x.b], sup = F.map(s), tot = sup.map((n) => T.vat(n));
    return { q: F.map(q), sup, tot, vat: tot.map((n, i) => n - sup[i]) };
  }
  const amount = (Z) => { const a = R.c ? +R.c.data.a || 0 : Z.tot[2], s = a === Z.tot[2] ? Z.sup[2] : Math.round(a / 1.1); return { a, s, v: a - s }; };       // 기록한 금액이 있으면 그 금액으로 청구
  const pct = (a, b) => (b ? Math.round((a / b) * 100) : 0) + "%";

  // ------------------------------------------------------------------ 서류 내용 (덩어리 모양은 report.js 와 같음.  칸의 cs 가로로 합침 · rs 세로로 합침 · sk 합쳐진 자리 · ln 아래 줄만)
  const p = (x, s) => ({ k: "p", s, x }), g = (mm) => ({ k: "g", h: mm }), tb = (W, rows, o) => Object.assign({ k: "t", W: W.map((w) => (w * TW) / W.reduce((a, c) => a + c, 0)), line: 1, rows: rows.map((r) => ({ c: r.map((c) => (typeof c === "object" ? c : { x: String(c), s: "td" })) })) }, o), hr = () => tb([1], [[{ x: "", s: "gap", ln: 1 }]], { line: 0 });
  const ymd = (d) => (d ? `${+d.slice(0, 4)}. ${+d.slice(5, 7)}. ${+d.slice(8)}.` : BLANK);
  function defaults(j, no, date) {
    const last = T.claims(j.id).filter((c) => c.data.no < no && c.data.doc).pop(), o = last ? last.data.doc : {}, cname = o.cname || `${j.data.s} 정기안전점검 용역`;
    return { num: `${date.replace(/-/g, "")}-${no}`, date, to: o.to || j.data.con || "", cc: o.cc || `${j.data.s} 현장소장`, title: `(제${no}회) 기성청구내역서 제출`, cname, cno: o.cno || "", more: "" };
  }
  function letter(Z) {
    const d = R.d, C = corp(), A = amount(Z), row = (a, b, s) => [{ x: a, s: "ltb" }, { x: b || BLANK, s: s || "ltd" }];
    const has = ATT.filter(([k]) => R.on[k] !== false).map((x) => x[1]), enc = ["기성청구내역서", ...(has.length ? [has.join(" 및 ") + (has.length > 1 ? " 각" : "")] : [])];
    return [[p(C.name || BLANK, "corp"), p([C.addr, C.tel && "전화 " + C.tel, C.fax && "팩스 " + C.fax].filter(Boolean).join("   ") || " ", "corpS"), hr(), g(3),
      tb([26, 144], [row("문서번호", d.num), row("시행일자", ymd(d.date)), row("수    신", d.to), row("참    조", d.cc), row("제    목", d.title, "ltb")], { line: 0 }), hr(), g(6),
      p("1. 귀 사의 일익 번영하심을 기원합니다.", "ltr"), p(`2. 「${d.cname || BLANK}」${d.cno ? `(계약번호 ${d.cno})` : ""}의 제${R.no}회 기성을 다음과 같이 청구합니다.`, "ltr"), ...(d.more.trim() ? [p("3. " + d.more.trim(), "ltr")] : []), g(3),
      tb([8, 26, 136], [["", { x: "청구금액 :", s: "ltd" }, { x: `${won(A.a)}원 (부가가치세 포함)`, s: "ltb" }], ["", { x: "입금계좌 :", s: "ltd" }, { x: [C.bank, C.acc, C.holder && `(예금주 ${C.holder})`].filter(Boolean).join(" ") || BLANK, s: "ltd" }]], { line: 0 }), g(16),
      tb([26, 144], enc.map((x, i) => [{ x: i ? "" : "붙    임 :", s: "ltd" }, { x: `${i + 1}. ${x} 1부.${i === enc.length - 1 ? "  끝." : ""}`, s: "ltd" }]), { line: 0 }), g(40),
      p(C.name || BLANK, "sign"), g(3), p(`대표이사  ${C.ceo || BLANK}  (직인)`, "sign")]];
  }
  const W8 = [30, 8, 9, 15, 19.5, 8.5, 18, 8.5, 18, 8.5, 18, 11];
  function sheetPages(L, Z) {
    const H = (x, o) => Object.assign({ x, s: "h8", bg: 1 }, o), K = { sk: 1, x: "", s: "h8", bg: 1 }, n = (v) => ({ x: won(v), s: "n8" }), b = (v) => ({ x: won(v), s: "b8" });
    const head = [[H("항목", { rs: 2 }), H("단위", { rs: 2 }), H("계약금액", { cs: 3 }), K, K, H("전회기성", { cs: 2 }), K, H("금회기성", { cs: 2 }), K, H("누계기성", { cs: 2 }), K, H("기성률", { rs: 2 })], [Object.assign({ up: 1 }, K), Object.assign({ up: 1 }, K), ...["수량", "단가", "금액", "수량", "금액", "수량", "금액", "수량", "금액"].map((x) => H(x)), Object.assign({ up: 1 }, K)]];
    const body = L.map((r) => [{ x: r.n, s: "t8" }, { x: "회", s: "c8" }, n(r.q), n(r.pr), n(r.q * r.pr), n(r.a), n(r.a * r.pr), n(r.b), n(r.b * r.pr), n(r.a + r.b), n((r.a + r.b) * r.pr), { x: pct(r.a + r.b, r.q), s: "c8" }]);
    const line = (t, A, q) => [H(t, { cs: 2 }), K, q ? b(q[0]) : "", "", b(A[0]), ...[1, 2, 3].flatMap((i) => [q ? b(q[i]) : "", b(A[i])]), q ? { x: pct(A[3], A[0]), s: "h8" } : ""];
    const foot = [line("소계", Z.sup, Z.q), line("부가가치세 (10%)", Z.vat), line("총계", Z.tot)].map((r) => r.map((c) => (c === "" ? { x: "", s: "n8" } : c)));
    const top = [p(`기성청구내역서 (제${R.no}회)`, "doc1"), p(`1. 현장명 : ${R.j.data.s}`, "body"), p("2. 공  종 : 정기안전점검", "body"), p(`3. 청구일 : ${ymd(R.d.date)}      (단위: 원)`, "body")];
    const mk = (rows) => tb(W8, rows.map((r) => r.map((c) => Object.assign(c, { thin: 1, one: c.s !== "t8" }))), { thin: 1 }), hi = (r) => REPORT.high(mk([r])) - 1, hh = T.sum(head, hi), fh = T.sum(foot, hi), pages = []; let cur = [], y = T.sum(top, REPORT.high) + hh;
    for (const r of body) { const z = hi(r); if (y + z + (r === body[body.length - 1] ? fh : 0) > FULL && cur.length) { pages.push(cur); cur = []; y = hh; } cur.push(r); y += z; }
    pages.push(cur); return pages.map((B, i) => [...(i ? [] : top), mk([...head, ...B, ...(i === pages.length - 1 ? foot : [])])]);
  }
  const attach = () => ATT.filter(([k]) => R.on[k] !== false).flatMap(([k, l]) => atts(k).map((img) => [p(l, "doc1"), tb([1], [[{ img, s: "tc", x: "", h: FULL - 24 }]], { line: 0 })]));
  function build() { const L = lines(), Z = sums(L), a = letter(Z), b = sheetPages(L, Z), c = attach(), pages = [...a, ...b, ...c]; return { title: `${R.j.data.s} 제${R.no}회 기성청구서`, L, Z, pages, part: { letter: a, list: b, att: c }, imgs: [...new Set(c.map((P) => P[1].rows[0].c[0].img))] }; }

  // ------------------------------------------------------------------ 그리기 (미리보기 · PDF).  s = 1 mm 의 픽셀
  const FONT = '"Pretendard", "Noto Sans KR", "맑은 고딕", system-ui, sans-serif';
  async function draw(P, s) {
    const c = h("canvas", { width: Math.round(PAGE.w * s), height: Math.round(PAGE.h * s) }), G = c.getContext("2d"); G.fillStyle = "#fff"; G.fillRect(0, 0, c.width, c.height); G.textBaseline = "middle"; let y = PAGE.top;
    const put = (t, k, x, w, y0, mid) => {                                          // 글을 칸 너비에 맞춰 줄을 나눠 씀 → 높이 mm
      const [z, b, col, al] = ST[k], lh = z * PT * LINE, out = []; G.font = `${b ? 700 : 400} ${z * PT * s}px ${FONT}`; G.fillStyle = col || "#111"; G.textAlign = al.toLowerCase();
      for (const l of String(t).split("\n")) { let cur = ""; for (const wd of l.split(/(?<= )/)) { if (cur && G.measureText((cur + wd).trimEnd()).width > w * s) { out.push(cur); cur = ""; } for (const ch of wd) { if (cur && G.measureText(cur + ch).width > w * s && ch !== " ") { out.push(cur); cur = ""; } cur += ch; } } out.push(cur); }
      const H = out.length * lh, top = mid ? y0 + Math.max(0, (mid - H) / 2) : y0, X = al === "CENTER" ? x + w / 2 : al === "RIGHT" ? x + w : x; out.forEach((l, i) => G.fillText(al === "LEFT" ? l : l.trim(), X * s, (top + lh * (i + 0.5)) * s)); return H;
    };
    for (const b of P) {
      if (b.k === "g") { y += b.h; continue; } if (b.k === "p") { y += ST[b.s][4]; y += put(b.x, b.s, PAGE.side, TW, y) + ST[b.s][5]; continue; }
      const RH = b.rows.map((r) => REPORT.rowH(r, b.W)), X = b.W.reduce((a, w) => [...a, a[a.length - 1] + w], [PAGE.side]), pad = b.thin ? 0.8 : 2;
      for (let i = 0; i < b.rows.length; i++) { const r = b.rows[i]; for (let k = 0; k < r.c.length; k++) { const q = r.c[k]; if (q.sk) continue; const x = X[k], w = X[k + (q.cs || 1)] - x, H = RH[i] + (q.rs ? RH[i + 1] : 0);
        if (q.bg) { G.fillStyle = REPORT.HEAD; G.fillRect(x * s, y * s, w * s, H * s); } G.strokeStyle = q.ln ? "#111" : "#7A8699"; G.lineWidth = Math.max(1, (q.ln ? 0.4 : 0.15) * s);
        if (b.line) G.strokeRect(x * s, y * s, w * s, H * s); if (q.ln) { G.beginPath(); G.moveTo(x * s, (y + H) * s); G.lineTo((x + w) * s, (y + H) * s); G.stroke(); }
        if (q.img) { const im = await createImageBitmap(q.img.blob), f = Math.min((w - 4) / im.width, q.h / im.height); G.drawImage(im, (x + (w - im.width * f) / 2) * s, y * s, im.width * f * s, im.height * f * s); im.close(); } else put(q.x, q.s, x + pad, w - pad * 2, y, H); } y += RH[i]; }
      y += 1;
    }
    return c;
  }
  // 쪽마다 그림 한 장인 PDF (200 dpi)
  async function pdf(M, say) {
    const enc = new TextEncoder(), parts = [], off = []; let n = 0; const add = (x) => { const b = typeof x === "string" ? enc.encode(x) : x; parts.push(b); n += b.length; }, obj = (i, f) => { off[i] = n; add(`${i} 0 obj\n`); f(); add("\nendobj\n"); }, N = M.pages.length, W = 595.28, H = 841.89;
    add("%PDF-1.4\n"); add(new Uint8Array([37, 226, 227, 207, 211, 10])); obj(1, () => add("<</Type/Catalog/Pages 2 0 R>>")); obj(2, () => add(`<</Type/Pages/Count ${N}/Kids[${M.pages.map((_, i) => `${3 + i * 3} 0 R`).join(" ")}]>>`));
    for (let i = 0; i < N; i++) { say(`쪽 ${i + 1} / ${N}`); const c = await draw(M.pages[i], 200 / 25.4), b = new Uint8Array(await (await new Promise((r) => c.toBlob(r, "image/jpeg", 0.92))).arrayBuffer()), w = c.width, hh = c.height, a = 3 + i * 3, t = `q ${W} 0 0 ${H} 0 0 cm /I Do Q`; c.width = c.height = 0;
      obj(a, () => add(`<</Type/Page/Parent 2 0 R/MediaBox[0 0 ${W} ${H}]/Resources<</XObject<</I ${a + 2} 0 R>>>>/Contents ${a + 1} 0 R>>`)); obj(a + 1, () => add(`<</Length ${t.length}>>stream\n${t}\nendstream`)); obj(a + 2, () => { add(`<</Type/XObject/Subtype/Image/Width ${w}/Height ${hh}/ColorSpace/DeviceRGB/BitsPerComponent 8/Filter/DCTDecode/Length ${b.length}>>stream\n`); add(b); add("\nendstream"); }); }
    const x0 = n, K = 3 + N * 3; add(`xref\n0 ${K}\n0000000000 65535 f \n${Array.from({ length: K - 1 }, (_, i) => String(off[i + 1]).padStart(10, "0") + " 00000 n \n").join("")}trailer\n<</Size ${K}/Root 1 0 R>>\nstartxref\n${x0}\n%%EOF`);
    const o = new Uint8Array(n); let q = 0; for (const b of parts) { o.set(b, q); q += b.length; } return o;
  }
  // 내역서 엑셀: 금액은 수량 × 단가 식으로 들어가 엑셀에서 고치면 다시 계산됨
  function xlsx(M) {
    const e = (s) => String(s).replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])), A = "ABCDEFGHIJKL", X = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n', NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main", RL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships", PK = "http://schemas.openxmlformats.org/package/2006/";
    const rows = [], row = (L, ht = 20) => { const i = rows.length + 1; rows.push(`<row r="${i}"${ht ? ` ht="${ht}" customHeight="1"` : ""}>${L.map((c, k) => (!c ? "" : `<c r="${A[k]}${i}" s="${c[1]}"${c[2] || typeof c[0] === "number" ? `>${c[2] ? `<f>${c[2]}</f>` : ""}<v>${c[0]}</v>` : c[0] === "" ? ">" : ` t="inlineStr"><is><t xml:space="preserve">${e(c[0])}</t></is>`}</c>`)).join("")}</row>`); return i; };
    const Z = M.Z, h0 = (x) => [x, 2]; row([[`기성청구내역서 (제${R.no}회)`, 1]], 30); row([]); row([[`1. 현장명 : ${R.j.data.s}`, 0]]); row([["2. 공  종 : 정기안전점검", 0]]); row([[`3. 청구일 : ${ymd(R.d.date)}`, 0]]);
    row(["항목", "단위", "계약금액", "", "", "전회기성", "", "금회기성", "", "누계기성", "", "기성률"].map(h0)); row(["", "", "수량", "단가", "금액", "수량", "금액", "수량", "금액", "수량", "금액", ""].map(h0));
    const f = rows.length + 1; M.L.forEach((r) => { const i = rows.length + 1; row([[r.n, 3], ["회", 4], [r.q, 5], [r.pr, 5], [r.q * r.pr, 5, `C${i}*D${i}`], [r.a, 5], [r.a * r.pr, 5, `F${i}*D${i}`], [r.b, 5], [r.b * r.pr, 5, `H${i}*D${i}`], [r.a + r.b, 5, `F${i}+H${i}`], [(r.a + r.b) * r.pr, 5, `J${i}*D${i}`], [r.q ? (r.a + r.b) / r.q : 0, 6, `IF(C${i}=0,0,J${i}/C${i})`]]); });
    const l = rows.length, s = l + 1, su = (k, v) => [v, 7, `SUM(${k}${f}:${k}${l})`]; row([["소계", 2], ["", 2], su("C", Z.q[0]), ["", 7], su("E", Z.sup[0]), su("F", Z.q[1]), su("G", Z.sup[1]), su("H", Z.q[2]), su("I", Z.sup[2]), su("J", Z.q[3]), su("K", Z.sup[3]), [Z.sup[0] ? Z.sup[3] / Z.sup[0] : 0, 6, `IF(E${s}=0,0,K${s}/E${s})`]]);
    const tail = (t, V, fn) => row([[t, 2], ["", 2], ["", 7], ["", 7], [V[0], 7, fn("E")], ["", 7], [V[1], 7, fn("G")], ["", 7], [V[2], 7, fn("I")], ["", 7], [V[3], 7, fn("K")], ["", 7]]); tail("부가가치세 (10%)", Z.vat, (k) => `ROUND(${k}${s}*0.1,0)`); tail("총계", Z.tot, (k) => `${k}${s}+${k}${s + 1}`);
    const mg = ["A1:L1", "A6:A7", "B6:B7", "C6:E6", "F6:G6", "H6:I6", "J6:K6", "L6:L7", ...[0, 1, 2].map((i) => `A${s + i}:B${s + i}`)], wd = [26, 6, 7, 13, 15, 7, 15, 7, 15, 7, 15, 9], ft = (b, z) => `<font>${b ? "<b/>" : ""}<sz val="${z}"/><name val="맑은 고딕"/></font>`, xf = (nf, fo, fi, bo, al) => `<xf numFmtId="${nf}" fontId="${fo}" fillId="${fi}" borderId="${bo}" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="${al}" vertical="center"${al === "left" && bo ? ' wrapText="1"' : ""}/></xf>`;
    return IOUT.zip([["[Content_Types].xml", X + `<Types xmlns="${PK}content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>`],
      ["_rels/.rels", X + `<Relationships xmlns="${PK}relationships"><Relationship Id="r1" Type="${RL}/officeDocument" Target="xl/workbook.xml"/></Relationships>`], ["xl/workbook.xml", X + `<workbook xmlns="${NS}" xmlns:r="${RL}"><sheets><sheet name="기성청구내역서" sheetId="1" r:id="r1"/></sheets><calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>`],
      ["xl/_rels/workbook.xml.rels", X + `<Relationships xmlns="${PK}relationships"><Relationship Id="r1" Type="${RL}/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="r2" Type="${RL}/styles" Target="styles.xml"/></Relationships>`],
      ["xl/styles.xml", X + `<styleSheet xmlns="${NS}"><fonts count="3">${ft(0, 10)}${ft(1, 16)}${ft(1, 10)}</fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FFEAF0F7"/><bgColor indexed="64"/></patternFill></fill></fills><borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border><border>${["left", "right", "top", "bottom"].map((k) => `<${k} style="thin"><color rgb="FF7A8699"/></${k}>`).join("")}<diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="8">${xf(0, 0, 0, 0, "left")}${xf(0, 1, 0, 0, "center")}${xf(0, 2, 2, 1, "center")}${xf(0, 0, 0, 1, "left")}${xf(0, 0, 0, 1, "center")}${xf(3, 0, 0, 1, "right")}${xf(9, 0, 0, 1, "center")}${xf(3, 2, 0, 1, "right")}</cellXfs></styleSheet>`],
      ["xl/worksheets/sheet1.xml", X + `<worksheet xmlns="${NS}"><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr><sheetViews><sheetView showGridLines="0" workbookViewId="0"/></sheetViews><cols>${wd.map((w, i) => `<col min="${i + 1}" max="${i + 1}" width="${w}" customWidth="1"/>`).join("")}</cols><sheetData>${rows.join("")}</sheetData><mergeCells count="${mg.length}">${mg.map((x) => `<mergeCell ref="${x}"/>`).join("")}</mergeCells><pageMargins left="0.5" right="0.5" top="0.6" bottom="0.6" header="0.3" footer="0.3"/><pageSetup paperSize="9" orientation="landscape" fitToWidth="1" fitToHeight="0"/></worksheet>`]]);
  }

  // ------------------------------------------------------------------ 화면
  async function open(j, o, record) {
    try { await load(); } catch (e) { toast("회사 정보를 읽지 못했습니다: " + (e.message || e)); return; }
    const c = o.c || null, C = T.claims(j.id), no = c ? c.data.no : C.length ? C[C.length - 1].data.no + 1 : 1, date = c ? c.data.date : T.today(), last = C.filter((x) => x.data.doc).pop(), d0 = c && c.data.doc;
    R = { j, c, L: c ? T.rounds(j.id).filter((x) => x.data.cl === c.id) : o.L, no, d: Object.assign(defaults(j, no, date), d0), tab: "letter", side: 0, record, on: Object.assign({}, d0 && d0.on) };
    const w = (d0 || (last && last.data.doc) || {}).corp; R.corp = (CO.list.find((x) => x.name && x.name === w) || CO.list[0]).id;
    box = h("div", { class: "pr", role: "dialog", "aria-modal": "true", "aria-label": "기성청구서" }); document.body.append(box); paint0();
  }
  function close() { if (!R) return; keepDoc(); box.remove(); box = null; R = null; TU.draw(); }
  const pack = () => { const { num, date, to, cc, title, cname, cno, more } = R.d; return { num, date, to, cc, title, cname, cno, more, corp: corp().name || "", on: R.on }; };
  function keepDoc() { if (!R || !R.c || !R.dirty) return; const c = S.items.get(R.c.id); if (c && (S.mode === "demo" || STR.canWork())) T.edit(c.id, { data: { doc: pack() } }); R.dirty = 0; }          // 이미 기록한 청구: 고친 공문 정보를 기록에 저장
  let lt = null, turn = 0; const live = () => { R.dirty = 1; clearTimeout(lt); lt = setTimeout(() => { if (R) show(); }, 350); };
  async function show() {                                                             // 미리보기만 다시 그림
    const n = ++turn, at = box.querySelector(".bp"), M = build(), P = M.part[R.tab], L = [], w = box.querySelector(".warn"); if (w) w.replaceWith(warn(M)); if (!at) return; for (const x of P) { L.push(await draw(x, 1200 / PAGE.w)); if (n !== turn || !R) return; }
    L.forEach((c, i) => { c.setAttribute("role", "img"); c.setAttribute("aria-label", `${TAB.find((t) => t[0] === R.tab)[1]} ${i + 1}쪽`); });
    if (!wide()) L.forEach((c) => c.addEventListener("click", () => at.classList.toggle("big")));                        // 휴대폰: 누르면 크게 ↔ 작게
    at.replaceChildren(...(L.length ? L : [h("section", { class: "cd emp" }, "넣을 첨부가 없습니다. ", h("button", { class: "bt", onclick: () => corpSheet(paint0) }, "첨부 서류 등록"))]));
  }
  const TAB = [["letter", "청구공문"], ["list", "내역서"], ["att", "첨부"]];
  function warn(M) {
    const C = corp(), w = [], k = +R.j.data.k || 0, A = amount(M.Z), miss = CORP.filter(([x]) => x !== "fax" && x !== "no" && !(C[x] || "").trim()).map((x) => x[1]);
    if (miss.length) w.push(`회사 정보에 빈칸이 있습니다: ${miss.join(", ")}`); for (const [x, l] of ATT) if (R.on[x] !== false && !atts(x).length) w.push(`${l}이 아직 없습니다. 등록하거나 붙임에서 빼 주세요.`);
    if (!(R.d.to || "").trim()) w.push("수신이 비어 있습니다."); if (k && k !== M.Z.tot[0]) w.push(`계약금액 ${won(k)}원과 회차 금액의 합계 ${won(M.Z.tot[0])}원이 다릅니다. 내역서에는 회차 금액이 들어갑니다.`);
    if (A.a !== M.Z.tot[2]) w.push(`기록한 청구 금액 ${won(A.a)}원과 내역서 금회 합계 ${won(M.Z.tot[2])}원이 다릅니다.`); if (!R.L.length) w.push("이 청구에 들어 있는 회차가 없습니다.");
    return h("div", { class: "warn" }, w.map((x) => h("div", { class: "nt y" }, x)));
  }
  function side() {
    const M = build(), A = amount(M.Z), ln = (a, b, big) => h("div", { class: "row" }, h("span", { class: big ? "" : "mu" }, big ? h("b", {}, a) : a), h("span", { class: "sp" }), h("b", { class: "num", style: big ? "font-size:20px" : "" }, won(b) + (big ? "원" : "")));
    const fi = ([k, l, ty]) => field(l, h("input", { class: "in", type: ty || "text", maxlength: 120, value: R.d[k] || "", oninput: (e) => { if (k === "date" && !e.target.value) return; R.d[k] = e.target.value; live(); } }));
    return [h("section", { class: "cd sm" }, ln("공급가액", A.s), ln("부가가치세", A.v), ln("청구금액", A.a, 1), h("small", { class: "mu" }, `회차 ${R.L.length}개`)), warn(M),
      h("section", { class: "cd sm" }, h("div", { class: "row" }, h("b", { class: "g1" }, corp().name || "우리 회사"), h("button", { class: "bt", onclick: () => corpSheet(paint0) }, "회사 정보 · 서류")), CO.list.length > 1 ? chips(CO.list.map((x) => [x.id, x.name || "이름 없음"]), corp().id, (k) => { R.corp = k; R.dirty = 1; paint0(); }) : "",
        ATT.map(([k, l]) => { const on = R.on[k] !== false, n = atts(k).length; return TU.opt(on, () => { R.on[k] = !on; R.dirty = 1; paint0(); }, TU.ck(on), h("b", { class: "g1" }, l + " 붙이기"), n ? tag("등록됨", "g") : tag("없음", "y")); })),
      h("section", { class: "cd sm" }, h("b", {}, "공문 내용"), DOC.map(fi), field("덧붙일 말 (없으면 비워 두세요)", h("textarea", { class: "in", rows: 3, maxlength: 400, value: R.d.more || "", oninput: (e) => { R.d.more = e.target.value; live(); } })))];
  }
  function paint0() {
    if (!R) return; const pos = {}; box.querySelectorAll("[data-k]").forEach((e) => { pos[e.dataset.k] = e.scrollTop; }); const W = wide(), rec = !R.c && R.record ? h("button", { class: "bt big2", onclick: () => R.record(pack(), (id) => { const c = S.items.get(id); if (!R || !c) return; R.c = c; R.L = T.rounds(R.j.id).filter((x) => x.data.cl === id); R.d = Object.assign(R.d, c.data.doc); paint0(); }) }, "보낸 뒤 청구 기록하기") : "";
    const view = h("div", { class: "pr-sc", "data-k": "bp" + R.tab }, W || R.tab === "att" ? "" : h("div", { class: "mu", style: "text-align:center" }, "누르면 크게 보입니다"), h("div", { class: "bp" })), form = () => h("div", { class: "pr-sc", "data-k": "bs" }, side());
    box.replaceChildren(h("header", { class: "pr-top" }, h("button", { class: "bk", onclick: close }, "← 닫기"), h("div", { class: "g1" }, h("b", { class: "el" }, R.j.data.s), h("small", { class: "el" }, `제${R.no}회 기성청구서 · ${R.c ? "청구 " + TU.md(R.c.data.date) : "아직 기록 전"}`)), h("button", { class: "bt p mk", "aria-label": "청구서 파일 만들기", onclick: outSheet }, "파일 만들기"),
        h("div", { class: "seg" }, [...TAB, ...(W ? [] : [["side", "고치기"]])].map(([k, t]) => { const on = !W && R.side ? k === "side" : k === R.tab; return h("button", { class: on ? "on" : "", "aria-pressed": String(on), onclick: () => { if (k === "side") R.side = 1; else { R.side = 0; R.tab = k; } paint0(); } }, t); }))),
      W ? h("div", { class: "pr-b" }, h("div", { class: "pr-l" }, view), h("div", { class: "pr-s" }, form(), rec)) : h("div", { class: "pr-b col" }, R.side ? form() : view, rec ? h("footer", { class: "pr-ft" }, rec) : ""));
    box.querySelectorAll("[data-k]").forEach((e) => { if (pos[e.dataset.k]) e.scrollTop = pos[e.dataset.k]; }); if (W || !R.side) show().catch((e) => toast("미리보기를 그리지 못했습니다: " + e.message));
  }
  function outSheet() {
    let msg = "", busy = false;
    sheet("어떤 파일로 만들까요", ({ close: c, paint: again, fail }) => {
      const M0 = build(), say = (t) => { msg = t; const e = document.getElementById("omsg"); if (e) e.textContent = t; };
      const make = (ext, mime, fn, nm) => async () => { if (busy) return; busy = true; msg = "만드는 중"; again(); try { const M = build(), m = new Map(); if (ext !== "xlsx" && ext !== "pdf") for (const q of M.imgs) m.set(q, { bytes: new Uint8Array(await q.blob.arrayBuffer()), w: q.w, h: q.h, key: q }); const b = await fn(Object.assign(M, { pics: m }), say), name = `${R.j.data.s}_제${R.no}회_${nm || "기성청구서"}.${ext}`.replace(/[\\/:*?"<>|]/g, "·");
        if (STR.saveFile) await STR.saveFile(name, b, mime); else { const a = h("a", { href: URL.createObjectURL(new Blob([b], { type: mime })), download: name }); document.body.append(a); a.click(); a.remove(); } busy = false; c(); } catch (e) { busy = false; msg = ""; again(); if (!/cancel/i.test((e && e.message) || "")) fail("파일을 만들지 못했습니다: " + ((e && e.message) || e)); } };
      const o = (t, s, fn) => h("button", { class: "op o3", disabled: busy, onclick: fn }, h("span", {}, h("b", {}, t), h("small", { class: "mu" }, s)));
      return { foot: h("button", { class: "bt", disabled: busy, onclick: c }, "닫기"), body: [warn(M0).childElementCount ? h("div", { class: "nt y" }, "확인할 것이 있습니다. 그대로 만들어도 됩니다.") : "",
        o("PDF", "공문 · 내역서 · 첨부를 한 파일로, 바로 보내기", make("pdf", "application/pdf", pdf)), o("한글 파일", ".hwpx · 한글에서 이어서 고치기", make("hwpx", "application/hwp+zip", (M) => IOUT.hwpx(M))), o("워드 파일", ".docx · 워드에서 이어서 고치기", make("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", (M) => IOUT.docx(M))),
        o("내역서 엑셀", ".xlsx · 내역서만", make("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", (M) => xlsx(M), "기성청구내역서")), h("div", { id: "omsg", role: "status", class: "mu" }, msg)] };
    });
  }
  const back = () => { if (!R) return false; close(); return true; };
  let w0 = wide(); window.addEventListener("resize", () => { if (R && wide() !== w0) paint0(); w0 = wide(); });
  window.addEventListener("pagehide", keepDoc);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && R && !document.querySelector(".sh")) back(); });
  return { open, back, corpSheet, build, get state() { return R; }, get store() { return CO; } };
})();
