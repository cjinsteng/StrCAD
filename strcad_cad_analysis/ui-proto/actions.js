// 누르기 처리 · 도면 입력 (펜/손 · 길게 누르기) · 시작
function editTarget() {                      // 지금 고치는 대상: 균열 추가 팝업 > 입력창(편집 중)
  if (S.modal && S.modal.t === "ca") return S.ca;
  if (!S.edit) { toast("뷰어 — 위 '뷰어'를 눌러 편집으로 바꾸세요"); return null; }
  if (!S.draft && S.sel != null) S.draft = clone(recById(S.sel));
  return S.draft;
}
const fieldsOf = (t) => (t.fields = t.fields || {});
function openRec(id, edit) {
  const r = recById(id); if (!r) return;
  if (S.draft && S.draft.id !== r.id) { toast("고치던 내용은 저장하거나 취소하세요"); return; }
  S.sel = r.id; S.prevPanel = false; S.skSel = null; S.typeOpen = false; S.rowMenu = null;
  if (edit && S.edit) S.draft = clone(r);
  autoCollapse(true);
}
let autoClosed = false;
function autoCollapse(open) {                // 입력창을 열면 (태블릿 1280) 목록을 접어 도면 넓게 — 닫으면 다시 펼침
  if (S.dock === "bottom") return;
  if (open && S.listOpen && window.innerWidth < 1500) { S.listOpen = false; autoClosed = true; }
  if (!open && autoClosed) { S.listOpen = true; autoClosed = false; }
}
function closePanel() { S.sel = null; S.draft = null; S.prevPanel = false; S.prevSel = null; S.prevDraft = null; S.skSel = null; S.typeOpen = false; autoCollapse(false); }
function addRec(o) { const r = Object.assign({ id: NEXT_ID++, photos: 0, date: today(), notes: [] }, o); S.recs.push(r); return r; }

const ACT = {
  noop() {}, toast(v) { toast(v); },
  login() { S.screen = "welcome"; }, newOpts() { S.newOpts = !S.newOpts; },
  start() { S.screen = "main"; if (innerWidth < 760) S.dock = "bottom"; toast("체험판 — 샘플 '맞춤현장'을 열었습니다 · 저장되지 않음", 2600); },
  logout() { S.drawer = false; S.modal = null; S.screen = "login"; },
  reset() { location.reload(); },
  menu() { S.drawer = true; }, drawerClose() { S.drawer = false; },
  modal(v) {
    S.drawer = false;
    if (v === "rebar") { const r = editTarget(); if (!r) return; S.rbTemp = clone(r.rebar || {}); S.rbSel = null; S.rbQ = {}; S.modal = { t: "rebar" }; return; }
    if (v === "find" || v === "detail") { if (v === "find" && !editTarget()) return; S.findQ = ""; S.modal = { t: v }; return; }
    const [t, code] = String(v).split(":"); S.modal = { t, code };
  },
  closeModal() { const m = S.modal; if (m && (m.t === "lead1" || m.t === "lead2")) S.pending = null; S.modal = m && m.back ? m.back : null; },
  pg(v) { S.sheet = (S.sheet + +v + S.sheets.length) % S.sheets.length; closePanel(); S.hl = null; },
  sheetGo(v) { S.sheet = +v; S.modal = null; closePanel(); },
  toggleEdit() { if (S.draft) { toast("고치던 내용을 먼저 저장 · 취소하세요"); return; } S.edit = !S.edit; toast(S.edit ? "편집 — 도면을 눌러 입력합니다" : "뷰어 — 눌러도 입력되지 않습니다"); },
  togglePen() { S.pen = !S.pen; toast(S.pen ? "펜 — 펜으로만 입력 · 손가락은 이동 · 확대" : "손 — 손가락으로도 입력", 2400); },
  mode(v) { S.mode = v; S.skDraft = null; S.place = null; S.area = null; S.pending = null; if (v === "sketch") { S.sel = null; S.draft = null; S.prevPanel = false; } else S.skSel = null; hint(""); },
  span() { S.span = !S.span; toast(S.span ? "구간 — 시작점과 끝점을 누르면 그 사이 부재검측" : "구간 끔"); },
  toggleOrig() { S.orig = !S.orig; }, togglePrevOv() { S.prevOv = !S.prevOv; }, fit() { toast("전체보기"); },
  layer(v) { S.layers[v] = S.layers[v] === false ? true : !S.layers[v]; }, layerAll() { for (const k in S.layers) S.layers[k] = true; },
  inspT(v) { S.insp[+v].on = !S.insp[+v].on; }, inspAll() { S.insp.forEach((x) => (x.on = true)); }, inspMe() { S.insp.forEach((x) => (x.on = !!x.me)); },
  dock(v) { S.dock = v; S.listOpen = true; autoClosed = false; S.modal = null; },
  listToggle() { S.listOpen = !S.listOpen; autoClosed = false; },
  tab(v) { S.tab = v; S.listOpen = true; S.rowMenu = null; if (v !== "prev") { S.prevPanel = false; } },
  scope(v) { S.scope = v; }, schedScope(v) { S.schedScope = v; },
  grp(v) { S.open.has(v) ? S.open.delete(v) : S.open.add(v); },
  secHl(v) { S.hl = S.hl === v ? null : v; if (S.hl) toast(`${v} — 도면에 같은 부재 모두 (파랑) · 다시 누르면 해제`); },
  sched(v) { S.schedOpen = S.schedOpen === v ? null : v; S.hl = S.schedOpen; },
  useSched(v) { const e = SCHED.find((x) => x.code === v);
    if (S.draft && S.purposes[S.draft.purpose].size) { S.draft.design = `${e.code.replace("-1", "")} ${e.b}×${e.h} · 상 ${e.pos[0].top} · 하 ${e.pos[0].bot}`; toast("설계값 연결 — 저장하면 기록에 남음"); return; }
    S.mode = "sketch"; S.skTool = "member"; S.skKind = e.kind; S.skW = String(e.b); S.tab = "sk"; toast(`스케치 — ${e.code} 단면으로 그립니다`); },
  rec(v) {
    if (S.place && S.place.kind) return;
    const r = recById(v); if (!r) return;
    if (!isPlaced(r) && S.edit) { openRec(r.id); S.place = { kind: "place", id: r.id }; toast("📍 도면을 눌러 배치하세요"); return; }
    if (cur() && cur().id === r.id && !S.draft) { closePanel(); return; }
    openRec(r.id);
  },
  cgrp(v) { S.crackShut.has(v) ? S.crackShut.delete(v) : S.crackShut.add(v); },
  rowEdit(v) { S.modal = null; S.rowMenu = null; openRec(+v, true); },
  rowMenuClose() { S.rowMenu = null; },
  askDel(v) { S.modal = { t: "del", id: +v }; },
  doDel(v) { S.recs = S.recs.filter((r) => r.id !== +v); S.modal = null; S.rowMenu = null; if (S.sel === +v) closePanel(); toast("삭제했습니다"); },
  addPin(v) { if (!S.edit) { toast("뷰어 — 편집을 켜세요"); return; } S.place = { kind: "same", label: v }; S.mode = "point"; S.rowMenu = null; toast(`도면을 누르면 ${v} 가 하나 더 (개수 집계)`); },
  eaList(v) { const [id, d] = v.split("|"); const r = recById(id); if (!S.edit) { toast("뷰어 — 편집을 켜세요"); return; } const n = Math.max(1, eaOf(r) + +d); if (n > 1) r.fields.ea = String(n); else delete r.fields.ea; },
  eaSib(v) { const [id, d] = v.split("|"); if (+id === S.sel) { ACT.eaDraft(d); return; } ACT.eaList(v); },
  eaDraft(d) { const t = editTarget(); if (!t) return; const f = fieldsOf(t), n = Math.max(1, (parseInt(f.ea) || 1) + +d); if (n > 1) f.ea = String(n); else delete f.ea; },
  beginEdit() { if (!S.edit) { toast("뷰어 — 위 '뷰어'를 눌러 편집으로 바꾸세요"); return; } S.draft = clone(cur()); },
  cancelEdit() { const nw = S.draft && S.draft._new; S.draft = null; S.typeOpen = false; if (nw) { S.recs = S.recs.filter((r) => r.id !== S.sel); closePanel(); } },
  saveEdit() { const d = S.draft; delete d._new; const i = S.recs.findIndex((r) => r.id === d.id); S.recs[i] = d; S.draft = null; S.typeOpen = false; toast(`${d.label || d.no} 저장`); },
  closePanel() { if (S.draft) { toast("고치던 내용은 저장하거나 취소하세요"); return; } closePanel(); },
  pick(v) { const t = editTarget(); if (!t) return; const cv = { size_b: t.b, size_h: t.h, mkind: t.mk, mcode: t.mc, mnum: t.mn, exist: t.exist, date: t.date, no: t.no }[v] ?? fieldsOf(t)[v]; if (v === "no") { toast("번호는 자동 (협업 › 번호 정리)"); return; } S.modal = { t: "pick", key: v, cur: cv }; },
  pickV(v) { const k = S.modal.key, t = editTarget(); setPick(t, k, v); if (v) (S.recent[k] = [v, ...(S.recent[k] || []).filter((x) => x !== v)]); S.modal = null; },
  pickOk() { ACT.pickV($("#pickIn").value.trim()); },
  photo(v) { const t = (S.modal && S.modal.t === "ca") ? S.ca : editTarget(); if (!t) return; S.photoFor = t; const inp = $(v === "cam" ? "#camIn" : "#galIn"); inp.value = ""; inp.click(); },
  noteText() { if (!(S.modal && S.modal.t === "ca") && !editTarget()) return; S.noteFor = S.modal && S.modal.t === "ca" ? "ca" : "draft"; S.modal = { t: "noteText", back: S.modal }; },
  noteTextOk() { const v = $("#noteTa").value.trim(); const back = S.modal.back; S.modal = back; if (!v) return; const t = S.noteFor === "ca" ? S.ca : S.draft; (t.notes = t.notes || []).push({ t: "text", text: v }); },
  notePad(v) { const inCa = S.modal && S.modal.t === "ca"; if (!inCa && !editTarget()) return; S.noteFor = inCa ? "ca" : "draft"; const t = inCa ? S.ca : S.draft;
    S.padColor = "#EF4444"; S.padW = 6; S.modal = { t: "pad", kind: v, back: S.modal, bg: v === "photo" ? (t.photoUrls || []).slice(-1)[0] : null }; if (v === "photo" && !S.modal.bg) { S.photoFor = t; S.padAfterPhoto = true; $("#camIn").value = ""; $("#camIn").click(); } },
  padColor(v) { S.padColor = v; keepPad(); }, padW(v) { S.padW = +v; keepPad(); }, padClear() { const c = $("#pad"); c.getContext("2d").clearRect(0, 0, c.width, c.height); },
  padOk() { const c = $("#pad"), m = S.modal; let img;
    if (m.kind === "photo") { const o = document.createElement("canvas"); o.width = 640; o.height = 400; const g = o.getContext("2d");
      if (m.bg && S._bgImg) g.drawImage(S._bgImg, 0, 0, 640, 400); else { g.fillStyle = "#B9B4AA"; g.fillRect(0, 0, 640, 400); g.fillStyle = "#9C978C"; g.fillRect(0, 250, 640, 150); }
      g.drawImage(c, 0, 0, 640, 400); img = o.toDataURL("image/jpeg", .8); } else img = c.toDataURL("image/png");
    const t = S.noteFor === "ca" ? S.ca : S.draft; S.modal = m.back; (t.notes = t.notes || []).push({ t: m.kind === "photo" ? "photo" : "sketch", img }); if (m.kind === "photo") { t.photos = (t.photos || 0) + 1; } toast(m.kind === "photo" ? "촬영본 스케치 저장 — 원본 · 스케치 사진 따로" : "스케치 저장"); },
  noteView(v) { S.modal = { t: "noteView", i: +v, back: S.modal }; },
  noteDel(v) { const t = editTarget(); if (!t) return; t.notes.splice(+v, 1); S.modal = null; },
  typeOpen() { if (!editTarget()) return; S.typeOpen = true; },
  ctype(v) { if (v === "다음 ›") { toast("직접 추가한 종류: 고정불량 · 미장들뜸 (체험판)"); return; } const t = editTarget(); fieldsOf(t).ctype = v; S.typeOpen = false; },
  fset(v) { const [k, val] = v.split("|"); const t = editTarget(); if (!t) return; fieldsOf(t)[k] = val; },
  fset1(v, sub) { const t = editTarget(); if (!t) return; const f = fieldsOf(t); f[sub] = f[sub] === v && sub !== "cmem" ? "" : v; if (sub === "cmem" && v === "직접입력") toast("부재 직접 입력 — 체험판 예시"); },
  fmulti(v, sub) { const t = editTarget(); if (!t) return; const f = fieldsOf(t), a = [].concat(f[sub] || []); f[sub] = a.includes(v) ? a.filter((x) => x !== v) : [...a, v]; },
  // 철근
  rbCell(k) { if (S.rbSel === k && S.rbTemp[k]) { delete S.rbTemp[k]; S.rbSel = null; return; } S.rbSel = k; const v = S.rbTemp[k] || ""; const m = v.match(/(\d+)-(\w+)/), s = v.match(/(\w+)@(\d+)/); S.rbQ = m ? { n: m[1], d: m[2] } : s ? { d: s[1], s: s[2] } : {}; },
  rbQ(v) { const [k, x] = v.split(":"); S.rbQ[k] = x; const q = S.rbQ, st = S.rbSel.startsWith("스터럽");
    if (st && q.d && q.s) S.rbTemp[S.rbSel] = `${q.d}@${q.s}`; else if (!st && q.n && q.d) S.rbTemp[S.rbSel] = `${q.n}-${q.d}`; },
  rbCopy() { for (const r of RB_ROWS) { const v = S.rbTemp[r + "|I단"]; if (v) S.rbTemp[r + "|J단"] = v; } toast("I단 → J단 복사"); },
  rbOk() { S.draft.rebar = S.rbTemp; S.modal = null; },
  findSel(v) { const e = SCHED.find((x) => x.code === v), d = S.draft, code = v.replace("-1", ""); d.mk = e.kind === "beam" ? "작은보" : "큰보"; d.mc = code.replace(/\d+$/, ""); d.mn = code.match(/\d+$/)[0]; d.name = `${d.mk} ${code}`; d.b = String(e.b); d.h = String(e.h);
    d.design = `${code} ${e.b}×${e.h} · 상 ${e.pos[0].top} · 하 ${e.pos[0].bot}`; d.rebar = Object.assign({ "상부 1단|I단": e.pos[0].top, "상부 1단|J단": e.pos[0].top, "상부 1단|중앙": (e.pos[1] || e.pos[0]).top, "하부 1단|I단": e.pos[0].bot, "하부 1단|J단": e.pos[0].bot, "하부 1단|중앙": (e.pos[1] || e.pos[0]).bot, "스터럽|I단": e.pos[0].stir, "스터럽|J단": e.pos[0].stir, "스터럽|중앙": (e.pos[1] || e.pos[0]).stir }, d.rebar && Object.values(d.rebar).some(Boolean) ? d.rebar : {});
    S.modal = null; toast(`설계값 연결: ${code} ${e.b}×${e.h} · 배근 9칸`); },
  detailOk() { const t = editTarget(); if (t) t.check = true; S.modal = null; toast("✔ 휨 0.62 · 전단 0.41 — O.K (체험판 예시값)", 2600); },
  // 도면에서 길게 누르기 → 이동 · 복사 · 수정
  actMove(v) { S.modal = null; S.place = { kind: "move", id: +v }; }, actCopy(v) { S.modal = null; S.place = { kind: "copy", id: +v }; },
  placeRec(v) { S.place = { kind: "place", id: +v }; }, rehome(v) { S.place = { kind: "rehome", id: +v }; },
  placeCancel() { S.place = null; S.modal = null; }, areaCancel() { S.area = null; }, areaShape(v) { S.areaShape = v; if (v === "poly") toast("체험판: 다각형은 사각형처럼 두 점으로"); },
  // 지시선 → 어떤 조사
  lead1(v) { S.leadMark = v; S.modal = { t: "lead2" }; },
  leadCancel() { S.pending = null; S.modal = null; },
  lead2(p) { const pk = S.pending; S.modal = null; S.pending = null; const P0 = S.purposes[p];
    if (P0.crack) { S.ca = { step: 1, at: pk, fields: {}, photos: 0, notes: [] }; S.modal = { t: "ca" }; return; }
    if (P0.area) { S.area = { p1: null, lead: pk }; toast("하중 영역: 두 모서리를 누르세요", 2400); return; }
    const r = addRec({ purpose: p, no: nextNo(), name: "", rebar: {}, fields: {}, x: pk.x, y: pk.y, bx: pk.bx, by: pk.by });
    S.sel = r.id; S.draft = clone(r); S.draft._new = true; S.prevPanel = false; autoCollapse(true); },
  // 균열·손상 추가
  crackAdd() { if (!S.edit) { toast("뷰어 — 편집을 켜세요"); return; } S.ca = { step: 1, at: null, fields: {}, photos: 0, notes: [] }; S.modal = { t: "ca" }; },
  caType(v) { const c = S.ca; c.custom = false; if (c.at) c.typePick = v; else ACT.caNew(v); },
  caCustom() { S.ca.custom = true; }, caPrev() { S.modal = null; S.tab = "prev"; S.listOpen = true; S.sheet = 1; toast("전차비교 — 정보보기로 다시 조사"); },
  caBack() { const c = S.ca; c.type = null; c.typePick = null; c.custom = false; },
  caNew(v) { const c = S.ca, t = typeOf(v || c.typePick); c.type = t.k; c.label = t.code + crackNext(t.code); c.fields = { ctype: t.k }; },
  caExist(lab) { const c = S.ca, src = S.recs.find((r) => r.label === lab); const f = clone(src.fields); delete f.ea;
    addRec({ purpose: "균열검토", label: lab, fields: f, x: c.at.x, y: c.at.y, bx: c.at.bx, by: c.at.by }); S.modal = null; toast(`${lab} 같은 번호 하나 더 — ${S.recs.filter((r) => r.label === lab && isPlaced(r)).length}곳`); },
  caSave(v) { const c = S.ca; const at = c.at;
    const r = addRec({ purpose: "균열검토", label: c.label, fields: c.fields, photos: c.photos, photoUrls: c.photoUrls, notes: c.notes, ...(at ? { x: at.x, y: at.y, bx: at.bx, by: at.by } : {}) });
    S.modal = null; toast(`${c.label} ${c.type} ${crackSize(c.fields)} 저장${c.photos ? ` · 사진 ${c.photos}장` : ""}`); if (v === "1") { S.place = { kind: "place", id: r.id }; S.mode = "point"; } },
  // 전차비교
  prevSel(v) { S.prevSel = S.prevSel === v ? null : v; const p = S.prev.find((x) => x.code === v); if (p && p.x != null && S.sheets[S.sheet].type !== "prev") S.sheet = 1; },
  prevMark(v) { ACT.prevInfo(v); },
  prevInfo(v) { S.prevSel = v; S.prevPanel = true; autoCollapse(true); S.sel = null; S.draft = null; S.prevDraft = clone(S.prev.find((x) => x.code === v)); const p = S.prevDraft; if (p.x != null) S.sheet = Math.max(1, S.sheets[S.sheet].type === "prev" ? S.sheet : 1); },
  prevPlace(v) { if (S.sheets[S.sheet].type !== "prev") S.sheet = 1; S.place = { kind: "prev", code: v }; S.mode = "point"; },
  pvset(v, sub) { S.prevDraft[sub] = v; }, pvnum(v) { const [k, x] = v.split("|"); S.prevDraft[k === "pv_b" ? "b" : "d"] = x; },
  prevSave() { const d = S.prevDraft, i = S.prev.findIndex((x) => x.code === d.code); S.prev[i] = d; toast(`${d.code} 저장 — ${d.st}`); closePanel(); },
  // 스케치
  skTool(v) { S.skTool = v; S.skDraft = null; }, skKind(v) { S.skKind = v; S.skW = v === "column" ? "500" : v === "wall" ? "200" : v === "girder" ? "400" : "300"; },
  skLine(v) { S.skLine = v; }, skAuto() { S.skAuto = !S.skAuto; }, skFree(v) { S.skFree = v; S.skDraft = null; },
  pickSkW() { S.modal = { t: "pick", key: "skW", cur: S.skW }; },
  pal(k) { if (k === "color") { const cs = ["#15803D", "#E11D48", "#2563EB", "#D97706", "#111827"]; S.skColor = cs[(cs.indexOf(S.skColor) + 1) % cs.length]; return; }
    if (k === "undo") { const x = S.sks.pop(); toast(x ? "되돌림" : "되돌릴 것 없음"); return; }
    if (k === "erase") { if (S.skSel != null) ACT.skAct("del"); else toast("지울 스케치를 먼저 누르세요"); return; }
    if (k === "move") { if (S.skSel == null) { toast("옮길 스케치를 먼저 누르세요"); return; } S.skMove = !S.skMove; toast(S.skMove ? "✥ 옮길 곳을 누르세요" : "이동 끔"); return; }
    S[k] = !S[k]; },
  sk(v) { S.skSel = S.skSel === +v ? null : +v; autoCollapse(S.skSel != null); if (S.mode !== "sketch") { S.mode = "sketch"; S.sel = null; S.draft = null; } },
  skDesel() { S.skSel = null; S.skMove = false; autoCollapse(false); },
  skSet(v, sub) { const k = S.sks.find((x) => x.id === S.skSel); k[sub] = v; },
  skAll(v) { S.skAll = v === "1"; },
  skNum(v) { const [kk, x] = v.split("|"), k = S.sks.find((y) => y.id === S.skSel), key = kk === "sk_b" ? "b" : "h"; const tg = S.skAll ? S.sks.filter((y) => y.name === k.name && y.kind === k.kind) : [k]; tg.forEach((y) => (y[key] = x)); },
  skAct(v) { const k = S.sks.find((x) => x.id === S.skSel); if (!k) return;
    if (v === "del") { S.sks = S.sks.filter((x) => x.id !== k.id); S.skSel = null; autoCollapse(false); toast("삭제 — ↶ 되돌리기 가능"); }
    if (v === "move") { S.skMove = true; toast("✥ 옮길 곳을 누르세요"); }
    if (v === "copy") { const c = clone(k); c.id = NEXT_ID++; c.x1 += 30; c.x2 += 30; S.sks.push(c); S.skSel = c.id; toast("복사 — 옆에 놓았습니다"); } },
  skSurvey(v) { const k = S.sks.find((x) => x.id === +v); S.mode = "point"; S.skSel = null;
    const mx = (k.x1 + k.x2) / 2, my = (k.y1 + k.y2) / 2, code = k.name.replace(/\d+$/, ""), num = (k.name.match(/\d+$/) || [""])[0];
    const r = addRec({ purpose: "부재검측", no: nextNo(), name: `${({ girder: "큰보", beam: "작은보", column: "기둥", wall: "벽체" })[k.kind]} ${k.name}`, mk: ({ girder: "큰보", beam: "작은보", column: "기둥", wall: "벽체" })[k.kind], mc: code, mn: num, b: String(k.b), h: String(k.h || ""), rebar: {}, x: mx, y: my, bx: mx + 26, by: my - 30 });
    S.sel = r.id; S.draft = clone(r); S.draft._new = true; autoCollapse(true); toast(`${k.name} 부재검측 — 치수 미리 채움`); },
  skRename() { toast("이름 바꾸기 — 체험판 예시"); },
  skTextOk() { const v = $("#skTextIn").value.trim(); if (v && S.skTextAt) S.sks.push({ id: NEXT_ID++, kind: "text", name: v, x1: S.skTextAt.x, y1: S.skTextAt.y, color: S.skColor }); S.modal = null; },
  // 메뉴
  calib() { S.drawer = false; S.place = { kind: "calib", pts: [] }; S.mode = "point"; },
  calChip(v) { $("#calV").value = v; }, calAgain() { S.modal = null; S.place = { kind: "calib", pts: [] }; },
  calOk() { S.modal = null; S.place = null; toast(`축척 맞춤 — 두 점 = ${$("#calV") ? $("#calV").value : "7.2"} m (체험판)`); },
  newSheet() { const n = ($("#nsName") || {}).value || "2F"; S.sheets.push({ name: n, kind: "빈 도면 (격자) 30×20 m", type: "blank" }); S.sheet = S.sheets.length - 1; S.modal = null; closePanel(); toast(`${n} 빈 도면을 만들었습니다`); },
  purposeAdd() { const n = (($("#puName") || {}).value || "").trim() || "반발경도"; const cs = ["#7C3AED", "#0891B2", "#DB2777", "#CA8A04"]; S.purposes[n] = { color: cs[Object.keys(S.purposes).length % 4] }; S.layers[n] = true; S.modal = null; toast(`용도 '${n}' 추가 — 검측점을 찍으면 고를 수 있습니다`); },
  setTog(v, k) { S[k] = v === "1"; },
  saveMode(v) { S.saveMode = v; }, saveWho(v) { const x = S.insp[+v]; x.save = !(x.save !== false && (x.save || x.me || x.n === "김조사")); },
};
function setPick(t, k, v) {
  if (k === "skW") { S.skW = v || S.skW; return; }
  if (!t) return;
  const map = { size_b: "b", size_h: "h", mkind: "mk", mcode: "mc", mnum: "mn", exist: "exist", date: "date" };
  if (map[k]) { t[map[k]] = v; if (k.startsWith("m")) t.name = [t.mk, (t.mc || "") + (t.mn || "")].filter(Boolean).join(" "); }
  else fieldsOf(t)[k] = v;
}
// ---- 누르기 (data-a) — 짧게 = 동작, 길게(0.55초) = data-long 있는 것만 (목록 줄 · 도면 번호)
let pressT = null, pressEl = null, longDone = false, downXY = null;
document.addEventListener("pointerdown", (e) => {
  const el = e.target.closest("[data-long]"); longDone = false; downXY = [e.clientX, e.clientY];
  if (el && el.dataset.long) { pressEl = el; pressT = setTimeout(() => { longDone = true; onLong(el.dataset.long, !!el.closest("svg")); }, 550); }
});
document.addEventListener("pointerup", () => { clearTimeout(pressT); });
document.addEventListener("pointermove", (e) => { if (downXY && Math.hypot(e.clientX - downXY[0], e.clientY - downXY[1]) > 10) clearTimeout(pressT); });
function onLong(id, onPlan) {
  if (!S.edit) { toast("뷰어 — 편집을 켜세요"); return; }
  if (onPlan) S.modal = { t: "rowact", id: +id }; else { S.rowMenu = +id; openRec(+id); }
  render();
}
document.addEventListener("click", (e) => {
  if (longDone) { longDone = false; e.preventDefault(); return; }
  const el = e.target.closest("[data-a]"); if (!el) return;
  if (el.closest("svg.plan") && !planTapAllowed(e)) { return; }
  let [a, sub] = el.dataset.a.split(":"); let v = el.dataset.v;
  if (v === undefined && sub !== undefined) { v = sub; sub = undefined; }
  if (!ACT[a]) { console.warn("no action", a); return; }
  e.stopPropagation();
  ACT[a](v, sub); render();
});
document.addEventListener("input", (e) => {
  const k = e.target.dataset.in; if (!k) { if (e.target.id === "findIn") { S.findQ = e.target.value; const box = $("#findRows"); const tmp = document.createElement("div"); tmp.innerHTML = findHTML(); const nr = tmp.querySelector("#findRows"); if (box && nr) box.innerHTML = nr.innerHTML; } return; }
  const [kind, key] = k.split(":");
  if (kind === "f") { const t = editTarget(); if (t) fieldsOf(t)[key] = e.target.value; }
  if (kind === "pv") S.prevDraft[key] = e.target.value;
  if (kind === "sk") { const s = S.sks.find((x) => x.id === S.skSel); if (s) s[key === "sk_b" ? "b" : "h"] = e.target.value; }
});
document.addEventListener("change", (e) => { if (e.target.dataset.in) render(); });
// ---- 도면 입력: 펜 모드면 손가락(touch)은 입력하지 않음
let lastPointerType = "mouse";
document.addEventListener("pointerdown", (e) => { lastPointerType = e.pointerType; }, true);
function planTapAllowed() { if (S.pen && lastPointerType === "touch" && S.edit) { toast("펜 모드 — 펜으로 누르세요 (위 '펜'을 눌러 '손'으로 바꾸면 손가락으로 입력)", 2600); return false; } return true; }
function planPoint(e) { const svg = $("#plan"); const pt = svg.createSVGPoint(); pt.x = e.clientX; pt.y = e.clientY; const p = pt.matrixTransform(svg.getScreenCTM().inverse()); return { x: Math.round(p.x), y: Math.round(p.y) }; }
function snapPt(p, from) {
  if (S.snap) { let best = null, bd = 14; for (const x of XS) for (const y of YS) { const d = Math.hypot(p.x - x, p.y - y); if (d < bd) { bd = d; best = { x, y }; } }
    for (const k of S.sks) for (const q of [[k.x1, k.y1], [k.x2, k.y2]]) { if (q[0] == null) continue; const d = Math.hypot(p.x - q[0], p.y - q[1]); if (d < bd) { bd = d; best = { x: q[0], y: q[1] }; } }
    if (best) p = best; else if (S.grid) p = { x: Math.round(p.x / 10) * 10, y: Math.round(p.y / 10) * 10 }; }
  if (from && S.ortho) { if (Math.abs(p.x - from.x) > Math.abs(p.y - from.y)) p.y = from.y; else p.x = from.x; }
  return p;
}
const autoName = (kind) => { const pre = { girder: "G", beam: "B", column: "C", wall: "W", axis: "X" }[kind]; let n = 1; const ex = new Set(S.sks.filter((k) => k.kind === kind).map((k) => k.name)); while (ex.has(pre + n)) n++; return pre + n; };
document.addEventListener("click", (e) => {
  const svg = e.target.closest("svg.plan"); if (!svg || e.target.closest("[data-a]") || S.screen !== "main") return;
  if (!planTapAllowed()) return;
  const p0 = planPoint(e);
  if (!S.edit) { hint("뷰어 — 눌러도 입력되지 않습니다"); render(); setTimeout(() => { hint(""); render(); }, 1500); return; }
  const P = S.place;
  if (P) {
    const lead = { x: p0.x, y: p0.y, bx: p0.x + 26, by: p0.y - 30 };
    if (P.kind === "calib") { P.pts.push(p0); if (P.pts.length === 2) S.modal = { t: "calib" }; render(); return; }
    if (P.kind === "same") { const src = S.recs.find((r) => r.label === P.label); const f = clone(src.fields); delete f.ea; addRec({ purpose: "균열검토", label: P.label, fields: f, ...lead }); toast(`${P.label} — ${S.recs.filter((r) => r.label === P.label && isPlaced(r)).length}곳`); }
    if (P.kind === "move" || P.kind === "place" || P.kind === "rehome") { const r = recById(P.id); Object.assign(r, lead); if (S.draft && S.draft.id === r.id) Object.assign(S.draft, lead); openRec(r.id); toast(P.kind === "move" ? "옮겼습니다" : "배치했습니다"); }
    if (P.kind === "copy") { const r = recById(P.id), c = clone(r); delete c.id; Object.assign(c, lead); addRec(c); toast(`${r.label || r.no} 복사 — 도면에는 같은 번호`); }
    if (P.kind === "prev") { const p = S.prev.find((x) => x.code === P.code); Object.assign(p, lead); if (S.prevDraft && S.prevDraft.code === p.code) Object.assign(S.prevDraft, lead); toast(`${p.code} 위치 지정`); }
    S.place = null; render(); return;
  }
  if (S.mode === "sketch") { skTap(p0); render(); return; }
  if (S.area) { if (!S.area.p1) S.area.p1 = p0; else { const a = S.area, r = addRec({ purpose: "하중조사", no: nextNo(), fields: {}, area: [a.p1.x, a.p1.y, p0.x, p0.y], x: a.lead.x, y: a.lead.y, bx: (a.p1.x + p0.x) / 2, by: (a.p1.y + p0.y) / 2 }); S.area = null; S.sel = r.id; S.draft = clone(r); S.draft._new = true; autoCollapse(true); } render(); return; }
  if (S.sheets[S.sheet].type === "prev") { toast("전차도면 — 목록 › 전차비교에서 정보보기 · 위치지정"); return; }
  if (S.draft) { toast("고치던 내용을 먼저 저장 · 취소하세요"); return; }
  S.pending = { x: p0.x, y: p0.y, bx: p0.x + 26, by: p0.y - 30 }; S.modal = { t: "lead1" }; render();
});
function skTap(p0) {
  if (S.skMove && S.skSel != null) { const k = S.sks.find((x) => x.id === S.skSel), dx = p0.x - (k.x2 != null ? (k.x1 + k.x2) / 2 : k.x1), dy = p0.y - (k.y2 != null ? (k.y1 + k.y2) / 2 : k.y1); k.x1 += dx; k.y1 += dy; if (k.x2 != null) { k.x2 += dx; k.y2 += dy; } S.skMove = false; toast("옮겼습니다"); return; }
  if (S.skSel != null) { S.skSel = null; autoCollapse(false); return; }
  const t = S.skTool;
  if (t === "text") { S.skTextAt = p0; S.modal = { t: "skText" }; return; }
  if (t === "member" && S.skKind === "column") { const p = snapPt(p0); S.sks.push({ id: NEXT_ID++, kind: "column", name: S.skAuto ? autoName("column") : "C", x1: p.x, y1: p.y, b: S.skW, h: S.skW }); return; }
  const p = snapPt(p0, S.skDraft);
  if (!S.skDraft) { S.skDraft = p; return; }
  const a = S.skDraft; S.skDraft = null; if (Math.hypot(p.x - a.x, p.y - a.y) < 4) return;
  if (t === "member") S.sks.push({ id: NEXT_ID++, kind: S.skKind, name: S.skAuto ? autoName(S.skKind) : "?", x1: a.x, y1: a.y, x2: p.x, y2: p.y, b: S.skW, h: S.skKind === "wall" ? "" : S.skKind === "girder" ? "700" : "600", line: S.skLine });
  else if (t === "axis") S.sks.push({ id: NEXT_ID++, kind: "axis", name: autoName("axis"), x1: a.x, y1: a.y, x2: p.x, y2: p.y });
  else if (t === "dim") S.sks.push({ id: NEXT_ID++, kind: "dim", x1: a.x, y1: a.y, x2: p.x, y2: p.y });
  else S.sks.push({ id: NEXT_ID++, kind: S.skFree === "rect" ? "rect" : "line", x1: a.x, y1: a.y, x2: p.x, y2: p.y, color: S.skColor });
}
// ---- 사진 (실제 카메라 · 앨범)
function photoInputs() {
  if ($("#camIn")) return;
  const mk = (id, cap) => { const i = document.createElement("input"); i.type = "file"; i.accept = "image/*"; i.id = id; if (cap) i.setAttribute("capture", "environment"); i.hidden = true; document.body.append(i);
    i.onchange = () => { const f = i.files && i.files[0]; if (!f || !S.photoFor) return; const u = URL.createObjectURL(f), t = S.photoFor; t.photos = (t.photos || 0) + 1; (t.photoUrls = t.photoUrls || []).push(u);
      if (S.padAfterPhoto && S.modal && S.modal.t === "pad") { S.modal.bg = u; S.padAfterPhoto = false; } toast(`사진 ${t.photos}장`); render(); }; };
  mk("camIn", true); mk("galIn", false);
}
// ---- 스케치 패드
let padState = null;
function keepPad() { const c = $("#pad"); padState = c ? c.toDataURL() : null; }
function afterRender() {
  const c = $("#pad");
  if (c) {
    const g = c.getContext("2d"); g.lineCap = "round"; g.lineJoin = "round";
    if (padState) { const im = new Image(); im.onload = () => g.drawImage(im, 0, 0); im.src = padState; padState = null; }
    if (S.modal && S.modal.bg) { const im = new Image(); im.src = S.modal.bg; S._bgImg = im; }
    let drawing = false;
    const pos = (e) => { const r = c.getBoundingClientRect(); return [(e.clientX - r.left) * c.width / r.width, (e.clientY - r.top) * c.height / r.height]; };
    c.onpointerdown = (e) => { drawing = true; c.setPointerCapture(e.pointerId); const [x, y] = pos(e); g.strokeStyle = S.padColor; g.lineWidth = S.padW * 2; g.beginPath(); g.moveTo(x, y); g.lineTo(x + .1, y); g.stroke(); };
    c.onpointermove = (e) => { if (!drawing) return; const [x, y] = pos(e); g.lineTo(x, y); g.stroke(); };
    c.onpointerup = c.onpointercancel = () => { drawing = false; };
  }
  const ta = $("#noteTa"); if (ta) setTimeout(() => ta.focus(), 30);
}
photoInputs();
addEventListener("resize", () => { clearTimeout(window._rz); window._rz = setTimeout(render, 150); });
S.recs = sampleRecs();
S.sks = [];
S.saveMode = "pick";
render();
