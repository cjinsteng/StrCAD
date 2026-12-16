// StrCAD UI 체험판 — 상태 · 화면 · 동작. 실제 어플(mobile/)의 흐름을 시안 디자인으로 똑같이 따라 함 (샘플 데이터, 저장 안 됨)
const S = {
  screen: "login", edit: true, pen: true, mode: "point", tab: "rec", dock: "right", listOpen: true, scope: "story", schedScope: "story",
  sheet: 0, sel: null, draft: null, prevSel: null, skSel: null, modal: null, drawer: false, hint: "", rowMenu: null,
  layers: { "부재검측": true, "균열검토": true, "전차검토": true, "하중조사": true, "기타": true, sketch: true, pc: true }, orig: true, prevOv: true,
  open: new Set(["SEC", "K:girder", "P:균열검토", "P:부재검측", "S:girder", "SK:girder", "SK:beam"]), crackShut: new Set(), hl: null, schedOpen: null,
  skTool: "member", skKind: "beam", skW: "300", skLine: "단선", skAuto: true, skFree: "rect", ortho: true, snap: true, grid: true, skColor: "#15803D", skDraft: null,
  place: null, area: null, areaShape: "rect", pending: null, ca: null, recent: {}, purposes: Object.assign({}, PURPOSES), insp: INSPECTORS.map((x) => ({ ...x })),
  recs: [], sks: [], prev: PREV_ITEMS.map((x) => ({ ...x })), sheets: SHEETS.map((x) => ({ ...x })), undo: [],
};
let NEXT_ID = 100;
const $ = (q) => document.querySelector(q);
const clone = (o) => JSON.parse(JSON.stringify(o));
const today = () => "2026-12-16";
function toast(t, ms = 2000) { const e = $("#toast"); e.textContent = t; e.classList.add("show"); clearTimeout(toast.t); toast.t = setTimeout(() => e.classList.remove("show"), ms); }
function hint(t) { S.hint = t || ""; }
const cur = () => (S.draft && S.sel === S.draft.id ? S.draft : S.recs.find((r) => r.id === S.sel)) || null;
const recById = (id) => S.recs.find((r) => r.id === +id);
const isPlaced = (r) => r.x != null;
const purposeColor = (p) => (S.purposes[p] || {}).color || "#64748B";
const nextNo = () => S.recs.filter((r) => r.no).reduce((a, r) => Math.max(a, r.no), 0) + 1;
const crackNext = (code) => { let n = 1; const ex = new Set(S.recs.map((r) => r.label)); while (ex.has(code + n)) n++; return n; };
const typeOf = (k) => CRACK_BY[k] || { k, code: "ET", f: [] };
function crackSize(fl) {
  const t = CRACK_BY[fl.ctype]; if (!t) return "";
  const v = (k) => (fl[k] != null && fl[k] !== "" ? fl[k] : "?");
  if (t.f.length === 2) return `${v(t.f[0][0])}x${v(t.f[1][0])}`;
  if (t.f.length === 1) return `${v(t.f[0][0])}${t.f[0][2]}`;
  return "";
}
const eaOf = (r) => Math.max(1, parseInt((r.fields || {}).ea) || 1);

// ============================================================ 도면 (SVG)
const XS = [60, 170, 280, 390, 500, 610, 720], YS = [70, 180, 290, 400, 500];
const gName = (i, j) => "G" + (1 + (i + j) % 3);
function planSVG() {
  const sh = S.sheets[S.sheet], blank = sh.type === "blank", prevSheet = sh.type === "prev";
  const o = [`<svg class="plan" id="plan" viewBox="0 0 780 540" width="100%" height="100%" role="img" aria-label="${esc(sh.name)}" style="display:block">`];
  o.push(`<rect width="780" height="540" fill="${S.mode === "sketch" && S.grid ? "url(#gg)" : "transparent"}"/><defs><pattern id="gg" width="20" height="20" patternUnits="userSpaceOnUse"><path d="M20 0H0V20" fill="none" stroke="#E8EBF1"/></pattern><pattern id="hh" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="8" stroke="#D97706" stroke-width="2"/></pattern></defs>`);
  if (blank) { o.push(`<rect x="20" y="20" width="740" height="500" fill="url(#gg)" stroke="#C9D0DC"/>`); }
  else if (S.orig) {
    const op = prevSheet ? ' opacity=".45"' : "";
    XS.forEach((x, i) => o.push(`<g${op}><line x1="${x}" y1="40" x2="${x}" y2="525" stroke="#A9B3C4" stroke-width=".8" stroke-dasharray="7 5"/><circle cx="${x}" cy="22" r="12" fill="#fff" stroke="#8C97AB"/><text x="${x}" y="26" text-anchor="middle" font-size="11" fill="#5F6B80">${i + 1}</text></g>`));
    YS.forEach((y, i) => o.push(`<g${op}><line x1="36" y1="${y}" x2="750" y2="${y}" stroke="#A9B3C4" stroke-width=".8" stroke-dasharray="7 5"/><circle cx="20" cy="${y}" r="12" fill="#fff" stroke="#8C97AB"/><text x="20" y="${y + 4}" text-anchor="middle" font-size="11" fill="#5F6B80">${"ABCDE"[i]}</text></g>`));
    if (S.layers.pc) {
      o.push(`<g${op}>`);
      for (const y of YS) for (let i = 0; i < XS.length - 1; i++) o.push(`<path d="M${XS[i]} ${y - 4}H${XS[i + 1]}M${XS[i]} ${y + 4}H${XS[i + 1]}" stroke="#5B6B88" stroke-width="1.3"/>`);
      for (const x of XS) o.push(`<path d="M${x - 4} ${YS[0]}V${YS[4]}M${x + 4} ${YS[0]}V${YS[4]}" stroke="#5B6B88" stroke-width="1.3"/>`);
      for (const y of [125, 235, 345, 450]) for (let i = 0; i < XS.length - 1; i++) o.push(`<path d="M${XS[i]} ${y}H${XS[i + 1]}" stroke="#8592AA" stroke-width="1.1"/>`);
      for (const x of XS) for (const y of YS) o.push(`<rect x="${x - 8}" y="${y - 8}" width="16" height="16" fill="#4A5874"/>`);
      for (let i = 0; i < XS.length - 1; i++) {
        YS.forEach((y, j) => o.push(`<text x="${(XS[i] + XS[i + 1]) / 2}" y="${y - 8}" text-anchor="middle" font-size="9.5" fill="#3A4558">${gName(i, j)}</text>`));
        for (const y of [125, 235, 345, 450]) o.push(`<text x="${(XS[i] + XS[i + 1]) / 2}" y="${y - 4}" text-anchor="middle" font-size="9" fill="#6B778C">B1</text>`);
      }
      o.push("</g>");
    }
    if (S.hl) {                                   // 목록 · 일람표에서 고른 부재 = 도면에 모두 파랑
      const code = S.hl.replace(/^-1/, "");
      if (/^G\d/.test(code)) for (let i = 0; i < XS.length - 1; i++) YS.forEach((y, j) => { if (gName(i, j) === code) o.push(`<rect x="${XS[i] + 8}" y="${y - 10}" width="${XS[i + 1] - XS[i] - 16}" height="20" rx="5" fill="#2F5BEA" fill-opacity=".16" stroke="#2F5BEA" stroke-width="1.4"/>`); });
      if (/^B\d/.test(code)) for (let i = 0; i < XS.length - 1; i++) for (const y of [125, 235, 345, 450]) o.push(`<rect x="${XS[i] + 8}" y="${y - 7}" width="${XS[i + 1] - XS[i] - 16}" height="14" rx="4" fill="#2F5BEA" fill-opacity=".16" stroke="#2F5BEA"/>`);
      if (/^C\d/.test(code)) for (const x of XS) for (const y of YS) o.push(`<rect x="${x - 12}" y="${y - 12}" width="24" height="24" rx="4" fill="#2F5BEA" fill-opacity=".2" stroke="#2F5BEA"/>`);
    }
  }
  if (!prevSheet && S.prevOv && S.layers["전차검토"] && !blank) for (const [x, y, w, h] of [[300, 150, 60, 40], [520, 320, 50, 60], [120, 380, 70, 30]]) o.push(`<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="#16A34A" fill-opacity=".18" stroke="#16A34A" stroke-width="1.4"/>`);
  // 스케치
  if (S.layers.sketch && !prevSheet) for (const k of S.sks) o.push(skSVG(k, S.skSel === k.id));
  if (S.skDraft) o.push(`<circle cx="${S.skDraft.x}" cy="${S.skDraft.y}" r="6" fill="#2F5BEA"/><circle cx="${S.skDraft.x}" cy="${S.skDraft.y}" r="13" fill="none" stroke="#2F5BEA" stroke-dasharray="4 3"/>`);
  // 하중조사 영역
  if (!prevSheet) for (const r of S.recs) if (r.area && S.layers["하중조사"]) {
    const [x1, y1, x2, y2] = r.area, sel = cur() && cur().id === r.id;
    o.push(`<rect${A("rec", r.id)} x="${Math.min(x1, x2)}" y="${Math.min(y1, y2)}" width="${Math.abs(x2 - x1)}" height="${Math.abs(y2 - y1)}" fill="#0F766E" fill-opacity="${sel ? .22 : .12}" stroke="#0F766E" stroke-width="${sel ? 3 : 2}"/>`);
  }
  if (S.area && S.area.p1) o.push(`<circle cx="${S.area.p1.x}" cy="${S.area.p1.y}" r="7" fill="#fff" stroke="#0F766E" stroke-width="2.5"/>`);
  // 검측 번호
  const marks = prevSheet ? S.prev.filter((p) => p.x != null).map((p) => ({ id: "p:" + p.code, lab: p.code, x: p.x, y: p.y, bx: p.bx, by: p.by, col: PREV_COLOR, sel: S.prevSel === p.code, a: "prevMark" }))
    : S.recs.filter((r) => isPlaced(r) && S.layers[r.purpose] !== false).map((r) => ({ id: r.id, lab: r.label || String(r.no), x: r.x, y: r.y, bx: r.bx, by: r.by, col: purposeColor(r.purpose), sel: cur() && (cur().id === r.id || (cur().label && cur().label === r.label)), a: "rec", area: !!r.area }));
  for (const m of marks) {
    const lab = esc(m.lab), w = m.lab.length <= 2 ? 13 : 7 + m.lab.length * 4.6;
    o.push(`<g${A(m.a, m.a === "rec" ? m.id : m.lab)} data-long="${m.a === "rec" ? m.id : ""}">`);
    if (m.sel) o.push(`<circle cx="${m.bx}" cy="${m.by}" r="24" fill="#2F5BEA" fill-opacity=".18"/>`);
    if (!m.area) o.push(`<line x1="${m.x}" y1="${m.y}" x2="${m.bx}" y2="${m.by}" stroke="${m.col}" stroke-width="1.6"/><circle cx="${m.x}" cy="${m.y}" r="4" fill="${m.col}"/>`);
    o.push(m.lab.length <= 2 ? `<circle cx="${m.bx}" cy="${m.by}" r="14" fill="#fff" stroke="${m.col}" stroke-width="2.2"/>` : `<rect x="${m.bx - w}" y="${m.by - 12}" width="${2 * w}" height="24" rx="12" fill="#fff" stroke="${m.col}" stroke-width="2.2"/>`);
    o.push(`<text x="${m.bx}" y="${m.by + 4.5}" text-anchor="middle" font-size="12" font-weight="700" fill="${m.col}">${lab}</text></g>`);
  }
  if (S.pending) o.push(`<line x1="${S.pending.x}" y1="${S.pending.y}" x2="${S.pending.bx}" y2="${S.pending.by}" stroke="#D62828" stroke-width="1.6" stroke-dasharray="5 4"/><circle cx="${S.pending.x}" cy="${S.pending.y}" r="5" fill="#D62828"/><circle cx="${S.pending.bx}" cy="${S.pending.by}" r="14" fill="#fff" stroke="#D62828" stroke-width="2.2" stroke-dasharray="4 3"/>`);
  if (S.place && S.place.kind === "calib" && S.place.pts.length) {
    const [a, b] = S.place.pts;
    o.push(`<circle cx="${a.x}" cy="${a.y}" r="8" fill="#fff" stroke="#2F5BEA" stroke-width="3"/>`);
    if (b) o.push(`<path d="M${a.x} ${a.y}L${b.x} ${b.y}" stroke="#2F5BEA" stroke-width="3"/><circle cx="${b.x}" cy="${b.y}" r="8" fill="#fff" stroke="#2F5BEA" stroke-width="3"/>`);
  }
  o.push("</svg>");
  return o.join("");
}
const KC = { column: "#C2362B", girder: "#1E3A8A", beam: "#15803D", wall: "#475569" };
function skSVG(k, sel) {
  const h = sel ? `<path d="M${k.x1} ${k.y1}L${k.x2} ${k.y2}" stroke="#2F5BEA" stroke-opacity=".25" stroke-width="18" stroke-linecap="round"/>` : "";
  const g = (inner) => `<g${A("sk", k.id)}>${h}${inner}</g>`;
  if (k.kind === "column") return g(`<rect x="${k.x1 - 10}" y="${k.y1 - 10}" width="20" height="20" fill="${KC.column}"/><text x="${k.x1 + 14}" y="${k.y1 - 12}" font-size="11" font-weight="700" fill="${KC.column}">${k.name}</text>`);
  if (k.kind === "axis") return g(`<path d="M${k.x1} ${k.y1}L${k.x2} ${k.y2}" stroke="#64748B" stroke-width="1" stroke-dasharray="10 4 2 4"/><circle cx="${k.x1}" cy="${k.y1}" r="11" fill="#fff" stroke="#64748B"/><text x="${k.x1}" y="${k.y1 + 4}" text-anchor="middle" font-size="10" fill="#475569">${k.name}</text>`);
  if (k.kind === "dim") { const L = Math.round(Math.hypot(k.x2 - k.x1, k.y2 - k.y1) * 40 / 10) * 10; return g(`<path d="M${k.x1} ${k.y1}L${k.x2} ${k.y2}" stroke="#5F6B80" stroke-width="1.3"/><circle cx="${k.x1}" cy="${k.y1}" r="3" fill="#5F6B80"/><circle cx="${k.x2}" cy="${k.y2}" r="3" fill="#5F6B80"/><text x="${(k.x1 + k.x2) / 2}" y="${(k.y1 + k.y2) / 2 - 6}" text-anchor="middle" font-size="12" fill="#1C2433" font-family="Roboto Mono,monospace">${L.toLocaleString()}</text>`); }
  if (k.kind === "text") return g(`<text x="${k.x1}" y="${k.y1}" font-size="14" font-weight="700" fill="${k.color}" stroke="#fff" stroke-width="3" paint-order="stroke">${esc(k.name)}</text>`);
  if (k.kind === "rect") return g(`<rect x="${Math.min(k.x1, k.x2)}" y="${Math.min(k.y1, k.y2)}" width="${Math.abs(k.x2 - k.x1)}" height="${Math.abs(k.y2 - k.y1)}" fill="url(#hh)" fill-opacity=".5" stroke="${k.color}" stroke-width="1.8"/>`);
  if (k.kind === "line") return g(`<path d="M${k.x1} ${k.y1}L${k.x2} ${k.y2}" stroke="${k.color}" stroke-width="2.2"/>`);
  const c = KC[k.kind] || k.color, dbl = k.line === "복선", mx = (k.x1 + k.x2) / 2, my = (k.y1 + k.y2) / 2;
  const nx = -(k.y2 - k.y1), ny = k.x2 - k.x1, L = Math.hypot(nx, ny) || 1, ox = nx / L * 3.5, oy = ny / L * 3.5;
  const body = k.kind === "wall" ? `<path d="M${k.x1} ${k.y1}L${k.x2} ${k.y2}" stroke="${c}" stroke-width="8" opacity=".85"/>`
    : dbl || k.kind === "girder" ? `<path d="M${k.x1 + ox} ${k.y1 + oy}L${k.x2 + ox} ${k.y2 + oy}M${k.x1 - ox} ${k.y1 - oy}L${k.x2 - ox} ${k.y2 - oy}" stroke="${c}" stroke-width="1.8"/>` : `<path d="M${k.x1} ${k.y1}L${k.x2} ${k.y2}" stroke="${c}" stroke-width="2.6"/>`;
  return g(body + `<text x="${mx}" y="${my - 8}" text-anchor="middle" font-size="11.5" font-weight="700" fill="${c}">${k.name}</text>`);
}

// ============================================================ 화면
function render() {
  const root = $("#root");
  document.body.classList.toggle("narrow", innerWidth < 760);
  if (S.screen === "login") root.innerHTML = loginHTML();
  else if (S.screen === "welcome") root.innerHTML = headerHTML(true) + `<div style="flex:1;background:#FBFBFC"></div>` + welcomeHTML();
  else root.innerHTML = headerHTML() + mainHTML() + (S.drawer ? drawerHTML() : "") + (S.modal ? modalHTML() : "");
  afterRender();
}
function loginHTML() {
  const inp = (ph, v = "", st = "width:100%") => `<input placeholder="${ph}" aria-label="${ph}" value="${v}" style="${st};box-sizing:border-box;height:48px;border:1px solid ${P.line};border-radius:10px;padding:0 14px;font-size:15px;color:${P.ink}">`;
  return `<div style="flex:1;display:flex;align-items:center;justify-content:center;background:${P.top}"><div style="width:min(460px,92vw);background:#fff;border-radius:20px;padding:26px 28px;display:flex;flex-direction:column;gap:12px;box-shadow:0 20px 60px rgba(0,0,0,.35)">
<div style="display:flex;align-items:center;gap:12px">${logo(44)}<div style="display:flex;flex-direction:column"><b style="font-size:19px">StrCAD 현장조사 <span style="font-size:12px;color:#B45309;background:#FFF4E5;padding:2px 8px;border-radius:999px">UI 체험판</span></b><span style="font-size:13px;color:${P.muted}">검토자 로그인</span></div></div>
${seg(["로그인", "가입"], "로그인", "noop", 42, 14, 200)}
${inp("서버 주소 (예: http://192.168.0.10:8780)")}${inp("아이디")}${inp("비밀번호")}
<span style="font-size:12.5px;color:${P.muted}">체험판 — 아무것이나 넣고 눌러도 들어갑니다. 실제 서버 · 파일과 연결되지 않습니다.</span>
${btn("로그인", "navy", "login", undefined, 50, "width:100%", 15.5)}
<div style="display:flex;align-items:center;gap:10px;color:${P.muted};font-size:12.5px"><span style="flex:1;height:1px;background:${P.line}"></span>또는<span style="flex:1;height:1px;background:${P.line}"></span></div>
<div style="display:flex;gap:8px">${inp("검토자 이름", "박현장", "flex:1;min-width:0")}${btn("오프라인으로 시작", "sec", "login", undefined, 48)}</div></div></div>`;
}
const logo = (s) => `<span style="width:${s}px;height:${s}px;border-radius:${s / 4}px;background:${P.accent};display:flex;align-items:center;justify-content:center;flex:none">${ic("layers", s / 2, "#fff", 2)}</span>`;
function welcomeHTML() {
  const big = (icn, t, sub, a, navy) => `<button${A(a)} style="display:flex;align-items:center;gap:12px;width:100%;min-height:58px;padding:0 16px;border-radius:12px;${navy ? `border:0;background:${P.top};color:#fff` : `border:1px solid ${P.line};background:#fff;color:${P.ink}`};text-align:left">${ic(icn, 20, navy ? "#fff" : P.onInk)}<span style="display:flex;flex-direction:column"><b style="font-size:15px">${t}</b><span style="font-size:12.5px;opacity:.75">${sub}</span></span></button>`;
  return dimBg().replace(A("closeModal"), "") + `<div style="position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);width:min(480px,92vw);background:#fff;border-radius:20px;padding:26px;display:flex;flex-direction:column;align-items:center;gap:12px;box-shadow:0 18px 50px rgba(20,33,61,.3);z-index:41">
${logo(64)}<b style="font-size:22px">StrCAD <span style="color:${P.accent}">현장조사</span></b><span style="font-size:13.5px;color:${P.muted};margin-top:-6px">구조 부재 검측 · 배근 입력 · 간이 N.G 확인 — <b style="color:#B45309">UI 체험판</b></span>
${big("plus", "새 조사", "파일 열기 · PDF/빈 도면 · PC · 협업", "newOpts", true)}
${S.newOpts ? `<div style="width:100%;display:flex;flex-direction:column;gap:6px;padding-left:18px;box-sizing:border-box">${big("folder", "조사 파일 열기 (.strsv)", "체험판: 샘플 파일이 열립니다", "start")}${big("pdf", "PDF · 빈 도면으로 시작", "체험판: 샘플로 시작", "start")}${big("wifi", "PC에서 받기", "체험판: 샘플로 시작", "start")}${big("users", "협업 프로젝트 받기", "체험판: 샘플로 시작", "start")}</div>` : ""}
${big("undo", "이어서 하기", "맞춤현장 (샘플) · 12/15 14:20", "start")}
<span style="font-size:12px;color:${P.muted}">체험판은 아무것도 저장하지 않습니다 · 다시 열면 처음 샘플로</span></div>`;
}
function headerHTML(empty) {
  const sh = S.sheets[S.sheet];
  const ed = S.edit ? `<button${A("toggleEdit")} style="height:40px;display:flex;align-items:center;gap:6px;padding:0 14px;border:0;border-radius:10px;background:#16A34A;color:#fff;font-size:14px;font-weight:700">${ic("edit", 16, "#fff", 2)}<span class="lbl">편집</span></button>`
    : `<button${A("toggleEdit")} style="height:40px;display:flex;align-items:center;gap:6px;padding:0 14px;border:1px solid #3A4A6E;border-radius:10px;background:#24345A;color:#C4CCDD;font-size:14px;font-weight:600">${ic("eye", 16, "#C4CCDD", 2)}<span class="lbl">뷰어</span></button>`;
  const pn = S.pen ? `<button${A("togglePen")} style="height:40px;display:flex;align-items:center;gap:6px;padding:0 14px;border:1px solid #3A4A6E;border-radius:10px;background:#24345A;color:#fff;font-size:14px;font-weight:600">${ic("pen", 16, "#9DB6FF", 2)}<span class="lbl">펜</span></button>`
    : `<button${A("togglePen")} style="height:40px;display:flex;align-items:center;gap:6px;padding:0 14px;border:0;border-radius:10px;background:#E9A23B;color:#1C2433;font-size:14px;font-weight:700">${ic("hand", 16, "#1C2433", 2)}<span class="lbl">손</span></button>`;
  const me = S.insp.find((x) => x.me);
  return `<header style="height:56px;flex:none;display:flex;align-items:center;gap:10px;padding:0 12px;background:${P.top};color:#fff">
<button${A("menu")} aria-label="메뉴" style="width:44px;height:44px;border:0;border-radius:10px;background:transparent;display:flex;align-items:center;justify-content:center">${ic("menu", 22, "#fff")}</button>
<span class="nw-hide">${logo(28)}</span><span class="nw-hide" style="font-size:16px;font-weight:700;white-space:nowrap">${empty ? "파일을 여세요" : "맞춤현장"}</span><span class="wide-only" style="font-size:11.5px;color:#E9A23B;border:1px solid #6B5A2E;padding:2px 8px;border-radius:999px;white-space:nowrap">UI 체험판</span>
<span style="flex:1"></span>
<div class="nw-hide" style="display:flex;align-items:center;height:40px;border-radius:10px;background:${P.bar2}"><button${A("pg", -1)} aria-label="이전 도면" style="width:40px;height:40px;border:0;background:transparent;display:flex;align-items:center;justify-content:center">${ic("chevl", 18, "#C4CCDD", 2)}</button><span style="font-family:${M};font-size:13px;color:#C4CCDD;min-width:44px;text-align:center">${empty ? "- / -" : `${S.sheet + 1} / ${S.sheets.length}`}</span><button${A("pg", 1)} aria-label="다음 도면" style="width:40px;height:40px;border:0;background:transparent;display:flex;align-items:center;justify-content:center">${ic("chev", 18, "#C4CCDD", 2)}</button></div>
<button${A("modal", "sheets")} style="height:40px;max-width:230px;display:flex;align-items:center;gap:6px;padding:0 14px;border:0;border-radius:10px;background:${P.bar2};color:#fff;font-size:14px;font-weight:700;white-space:nowrap;overflow:hidden">${empty ? "-" : esc(sh.name)}${ic("chevd", 14, "#9DB6FF", 2)}</button>
${ed}${pn}
<button${A("modal", "insp")} style="height:40px;display:flex;align-items:center;gap:6px;padding:0 14px;border:1px solid #E9A23B;border-radius:10px;background:transparent;color:#fff;font-size:14px;font-weight:600;white-space:nowrap">${ic("user", 16, "#E9A23B", 2)}<span class="lbl">${me.n}</span></button>
</header>`;
}
function rbtn(a, label, on, inner) {
  return `<button${A(a)} aria-label="${label}" style="min-width:44px;height:44px;padding:0 ${inner && !inner.startsWith("<svg") ? 10 : 0}px;border-radius:22px;border:1px solid ${on ? P.onLine : P.line};background:${on ? P.onBg : "#fff"};color:${on ? P.onInk : P.muted};font-size:13.5px;font-weight:700;display:flex;align-items:center;justify-content:center;box-shadow:0 1px 3px rgba(20,33,61,.08);${on === false && !inner.startsWith("<svg") ? "text-decoration:line-through;" : ""}">${inner}</button>`;
}
function stageHTML() {
  const sh = S.sheets[S.sheet], prevSheet = sh.type === "prev";
  let left = `<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">${seg([["point", "📍 검측점"], ["sketch", "✎ 스케치"]], S.mode === "sketch" ? "sketch" : "point", "mode", 46, 14, 210)}`;
  if (S.mode !== "sketch") {
    if (S.area) left += `<div style="display:flex;align-items:center;gap:6px;padding:3px 4px 3px 12px;border-radius:12px;background:#fff;border:1px solid ${P.line}"><b style="font-size:13.5px;color:#0F766E">하중조사 영역</b>${chipBtn("▭ 사각형", S.areaShape === "rect", "areaShape", "rect", 38, 13.5)}${chipBtn("⬠ 다각형", S.areaShape === "poly", "areaShape", "poly", 38, 13.5)}${btn("✕ 취소", "sec", "areaCancel", undefined, 38, "", 13.5)}</div>`;
    else if (S.place) left += `<div style="display:flex;align-items:center;gap:6px;padding:3px 4px 3px 12px;border-radius:12px;background:#fff;border:1px solid ${P.line}"><b style="font-size:13.5px;color:${P.onInk}">${placeLabel()}</b>${btn("✕ 취소", "sec", "placeCancel", undefined, 38, "", 13.5)}</div>`;
    else if (!prevSheet) left += btn(`${ic("span", 17, S.span ? P.onInk : P.ink)} 구간 (부재검측)`, S.span ? "on" : "sec", "span", undefined, 44, "box-shadow:0 1px 3px rgba(20,33,61,.08)");
  } else left += seg([["member", "부재"], ["axis", "축"], ["free", "자유선"], ["dim", "치수"], ["text", "글자"]], S.skTool, "skTool", 46, 14, 330);
  left += "</div>";
  const sub = S.mode === "sketch" ? `<div class="hscroll" style="position:absolute;left:12px;right:12px;top:66px;display:flex"><div style="display:flex;align-items:center;gap:6px;padding:4px 6px;border-radius:12px;background:#fff;border:1px solid ${P.line};box-shadow:0 1px 3px rgba(20,33,61,.08)">${skSubHTML()}</div></div>` : "";
  const right = `<div class="stage-right" style="position:absolute;right:12px;top:10px;display:flex;gap:6px">${rbtn("modal:layers", "표시할 조사", undefined, ic("eye", 20, P.ink))}${rbtn("toggleOrig", "원본", S.orig, "원본")}${rbtn("togglePrevOv", "전차", S.prevOv, "전차")}${rbtn("fit", "전체보기", undefined, ic("fit", 20, P.ink))}</div>`;
  const pal = S.mode === "sketch" ? palHTML() : "";
  const h = S.hint || defaultHint();
  return `<section style="flex:1;min-width:0;min-height:0;position:relative;background:#FBFBFC"><div style="position:absolute;inset:0;padding:${S.mode === "sketch" ? "120px 18px 18px 90px" : "62px 18px 18px"}">${planSVG()}</div>
<div class="stage-left" style="position:absolute;left:12px;top:10px;right:230px">${left}</div>${sub}${right}${pal}
${h ? `<div style="position:absolute;left:50%;bottom:14px;transform:translateX(-50%);max-width:90%;padding:9px 16px;border-radius:999px;background:rgba(20,33,61,.9);color:#fff;font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;pointer-events:none">${esc(h)}</div>` : ""}</section>`;
}
function defaultHint() {
  if (!S.edit) return "뷰어 — 눌러도 입력되지 않습니다 (보기 · 이동 · 확대만)";
  if (S.mode === "sketch") return ({ member: S.skKind === "column" ? "기둥: 누른 곳에 놓입니다" : "끌어서(또는 두 번 눌러) 그리기 · 누르면 선택 · 길게 누르면 이동·복사·수정", axis: "축: 시작점 → 끝점", free: S.skFree === "rect" ? "사각형: 두 모서리를 누르세요" : "직선: 시작점 → 끝점", dim: "치수: 두 점을 누르면 거리", text: "글자: 넣을 곳을 누르세요" })[S.skTool];
  return "";
}
function placeLabel() {
  const p = S.place;
  return ({ same: `📍＋ ${p.label} 같은 번호 위치 — 도면을 누르세요`, move: "✥ 이동 — 옮길 곳을 누르세요", copy: "⧉ 복사 — 놓을 곳을 누르세요", place: "📍 도면에 배치 — 누르세요", rehome: "↻ 이 위치 다시 지정 — 누르세요", prev: `📍 ${p.code} 위치지정 — 누르세요`, calib: `📏 길이를 아는 두 점 (${p.pts.length} / 2)`, sk: "이 부재로 부재검측 — 부재 위를 누르세요" })[p.kind] || "";
}
function skSubHTML() {
  const sc = (t, on, a, v) => chipBtn(t, on, a, v, 40, 13.5);
  const sep = `<span style="width:1px;height:26px;background:${P.line};flex:none"></span>`;
  if (S.skTool === "member") return sc("━ 거더", S.skKind === "girder", "skKind", "girder") + sc("─ 보", S.skKind === "beam", "skKind", "beam") + sc("■ 기둥", S.skKind === "column", "skKind", "column") + sc("▬ 벽체", S.skKind === "wall", "skKind", "wall") + sep
    + btn(`폭 ${S.skW} ${ic("chevd", 14, P.muted, 2)}`, "sec", "pickSkW", undefined, 40, "", 13.5) + sc("단선", S.skLine === "단선", "skLine", "단선") + sc("복선", S.skLine === "복선", "skLine", "복선") + sep + sc("자동네임 유", S.skAuto, "skAuto") + sc("분리안함", false, "noop");
  if (S.skTool === "axis") return sc("가로", false, "noop") + sc("세로", false, "noop") + sc("자유", true, "noop") + `<span style="font-size:13px;color:${P.muted};padding:0 6px">X1 · Y1 … 자동 이름</span>`;
  if (S.skTool === "free") return sc("〰 자유선", false, "skFree", "line") + sc("╱ 직선", S.skFree === "line", "skFree", "line") + sc("▭ 사각형", S.skFree === "rect", "skFree", "rect") + sc("⬠ 다각형", false, "skFree", "rect") + sc("◌ 자유형", false, "skFree", "rect") + sep + btn(`▦ 빗금 ${ic("chevd", 14, P.muted, 2)}`, "sec", "noop", undefined, 40, "", 13.5);
  if (S.skTool === "dim") return `<span style="font-size:13px;color:${P.muted};padding:0 6px">두 점 사이 거리 (도면 축척)</span>`;
  return `<span style="font-size:13px;color:${P.muted};padding:0 6px">누른 곳에 글자 · 크기</span>` + sc("작게", false, "noop") + sc("보통", true, "noop") + sc("크게", false, "noop");
}
function palHTML() {
  const items = [["color", "색"], ["move", "이동"], ["erase", "지우기"], ["undo", "되돌리기"], ["ortho", "직교"], ["snap", "스냅"], ["grid", "격자"]];
  return `<div style="position:absolute;left:12px;top:124px;display:flex;flex-direction:column;gap:2px;padding:6px;border-radius:14px;background:#fff;border:1px solid ${P.line};box-shadow:0 2px 8px rgba(20,33,61,.08)">` + items.map(([k, l]) => {
    const on = (k === "ortho" && S.ortho) || (k === "snap" && S.snap) || (k === "grid" && S.grid) || (k === "move" && S.skMove);
    const inner = k === "color" ? `<span style="width:20px;height:20px;border-radius:50%;background:${S.skColor};border:2px solid #fff;box-shadow:0 0 0 1px ${P.line}"></span>` : ic(k, 20, on ? P.onInk : P.ink, 1.7);
    return `<button${A("pal", k)} aria-label="${l}" style="width:56px;height:50px;border:0;border-radius:10px;background:${on ? P.onBg : "transparent"};display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;font-size:10.5px;color:${on ? P.onInk : P.muted}">${inner}${l}</button>` + (k === "color" || k === "undo" ? `<span style="height:1px;width:40px;background:${P.line};margin:2px auto"></span>` : "");
  }).join("") + "</div>";
}
function mainHTML() {
  const st = stageHTML(), pn = panelHTML(), ls = listHTML();
  if (S.dock === "bottom") return `<div style="flex:1;min-height:0;display:flex;flex-direction:column"><div style="flex:1;min-height:0;display:flex">${st}${pn}</div>${ls}</div>`;
  return `<div style="flex:1;min-height:0;display:flex">${S.dock === "left" ? ls + st + pn : st + pn + ls}</div>`;
}
