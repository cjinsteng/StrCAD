// 목록 (오른쪽 · 왼쪽 · 아래) — 조사목록 · 스케치목록 · 일람표 · 전차비교
function listHTML() {
  const side = S.dock !== "bottom";
  if (!S.listOpen) {
    if (!side) return `<aside style="height:52px;flex:none;display:flex;align-items:center;gap:10px;padding:0 10px;background:#fff;border-top:1px solid ${P.line}"><button${A("listToggle")} aria-label="목록 펼치기" style="width:40px;height:40px;border:0;border-radius:8px;background:${P.onBg}">${ic("chevd", 18, P.onInk, 2).replace("m6 9 6 6 6-6", "m6 15 6-6 6 6")}</button><b style="font-size:13px;color:${P.muted}">조사목록 · ${S.recs.length}</b></aside>`;
    return `<aside style="width:52px;flex:none;display:flex;flex-direction:column;align-items:center;gap:8px;padding:10px 0;background:#fff;border-${S.dock === "left" ? "right" : "left"}:1px solid ${P.line}">
<button${A("listToggle")} aria-label="목록 펼치기" style="width:40px;height:40px;border:0;border-radius:8px;background:${P.onBg};display:flex;align-items:center;justify-content:center">${ic(S.dock === "left" ? "chev" : "chevl", 18, P.onInk, 2)}</button>
<span style="writing-mode:vertical-rl;font-size:13px;font-weight:700;color:${P.muted};letter-spacing:.1em">${({ rec: "조사목록", sk: "스케치목록", sched: "일람표", prev: "전차비교" })[S.tab]} · ${S.recs.length}</span>
<button${A("modal", "dock")} aria-label="목록 위치" style="width:40px;height:40px;border:0;border-radius:8px;background:transparent;display:flex;align-items:center;justify-content:center">${ic("dock", 18, P.muted)}</button></aside>`;
  }
  const tabs = [["rec", "조사목록"], ["sk", "스케치목록"], ["sched", "일람표"]];
  if (S.prev.length) tabs.push(["prev", "전차비교"]);
  let body = "", head2 = "", foot = "", cnt = "";
  if (S.tab === "rec") { [body, cnt] = recList(); foot = addCrackBtn(); }
  else if (S.tab === "sk") [body, cnt] = skList();
  else if (S.tab === "sched") [body, cnt] = schedList();
  else [body, cnt] = prevList();
  const scopeItems = S.tab === "sched" ? [["all", "전체 일람표"], ["story", "B1 일람표"]] : [["all", "전체 목록"], ["story", "B1 목록"]];
  head2 = `<div style="display:flex;align-items:center;gap:6px">${seg(scopeItems, S.tab === "sched" ? S.schedScope : S.scope, S.tab === "sched" ? "schedScope" : "scope", 38, 12.5, 180)}<span style="font-family:${M};font-size:12.5px;color:${P.onInk};font-weight:700;white-space:nowrap">${cnt}</span><button${A("noop")} style="flex:1;min-width:0;height:38px;display:flex;align-items:center;justify-content:space-between;padding:0 10px;border:1px solid ${P.line};border-radius:10px;background:#fff;color:${P.ink};font-size:12.5px">(전체)${ic("chevd", 14, P.muted, 2)}</button></div>`;
  const w = side ? `width:min(${S.tab === "sched" || S.tab === "prev" ? 420 : 380}px,40vw);border-${S.dock === "left" ? "right" : "left"}:1px solid ${P.line}` : `height:min(320px,40vh);border-top:1px solid ${P.line}`;
  return `<aside style="${w};flex:none;display:flex;flex-direction:column;background:#fff;min-height:0">
<div style="padding:10px 10px 8px;display:flex;flex-direction:column;gap:8px;border-bottom:1px solid ${P.line}">
<div style="display:flex;align-items:center;gap:6px"><button${A("listToggle")} aria-label="목록 접기" style="width:36px;height:40px;border:0;border-radius:8px;background:transparent;display:flex;align-items:center;justify-content:center">${ic(side ? (S.dock === "left" ? "chevl" : "chev") : "chevd", 18, P.muted, 2)}</button><div style="flex:1;min-width:0;display:flex">${seg(tabs, S.tab, "tab", 40, 12.5).replace("flex:none", "flex:1")}</div><button${A("modal", "dock")} aria-label="목록 위치" style="width:36px;height:40px;border:0;border-radius:8px;background:transparent;display:flex;align-items:center;justify-content:center">${ic("dock", 18, P.muted)}</button></div>
${head2}</div>
<div style="display:flex;align-items:center;gap:8px;height:30px;padding:0 10px;background:#F1F3F7;border-bottom:1px solid ${P.line};font-size:11.5px;font-weight:700;color:${P.muted};flex:none"><span style="width:48px">번호</span><span style="width:70px">부재명</span><span style="flex:1">내용</span><span>${S.tab === "sched" ? "층" : "EA"}</span></div>
<div class="scroll" id="listBody" style="flex:1;min-height:0">${body}</div>${foot}</aside>`;
}
const addCrackBtn = () => `<div style="padding:10px 12px;border-top:1px solid ${P.line};flex:none">${btn(ic("plus", 16, "#fff", 2.2) + " 균열·손상 추가 (종류 → 크기 → 사진)", "pri", "crackAdd", undefined, 46, "width:100%")}</div>`;
const isOpen = (k) => S.open.has(k);
const grp = (key, name, cont, lv = 0) => lrow(["", name, cont, ""], { kind: "grp", lv, a: "grp", v: key, open: isOpen(key) });
function rowMenuHTML(r) {
  return `<div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;padding:8px 10px 8px 24px;background:#FFF7ED;border-bottom:1px solid ${P.line}">${btn("✎ 수정", "navy", "rowEdit", r.id, 38, "", 12.5)}${btn("삭제", "danger", "askDel", r.id, 38, "", 12.5)}${r.label && isPlaced(r) ? btn("📍＋ 위치 추가", "on", "addPin", r.label, 38, "", 12.5) : ""}${btn("닫기", "sec", "rowMenuClose", undefined, 38, "", 12.5)}<span style="flex:1"></span><span style="font-size:11.5px;color:${P.muted}">박현장 · ${r.date}</span></div>`;
}
function rebarDetail(r) {
  const cols = ["I단", "중앙", "J단"], des = r.design ? { "상부 1단": "4-HD22", "하부 1단": "2-HD22" } : {};
  const rows = [["상부 1단", "상부"], ["하부 1단", "하부"], ["스터럽", "늑근"]].map(([k, t]) => [t, ...cols.map((c) => { const v = (r.rebar || {})[`${k}|${c}`] || "", d = des[k] || ""; return [v, d, !!(v && d && v !== d)]; })]);
  const any = Object.values(r.rebar || {}).some(Boolean), diff = rows.some((x) => x.slice(1).some((c) => c[2]));
  return `<div style="display:flex;flex-direction:column;gap:8px;padding:10px 12px 12px 24px;background:${P.onBg};border-bottom:1px solid ${P.line}">
<div style="display:flex;align-items:center;gap:8px;font-size:12.5px"><b>배근</b><span style="font-family:${M};color:${P.muted}">${r.design ? "일람표 " + esc(r.design.split("·")[0]) : "일람표 없음 — 비교 안 함"}</span>${diff ? `<span style="padding:2px 8px;border-radius:999px;background:#FDECEC;color:${P.danger};font-weight:700">일람표와 다름</span>` : ""}</div>
${any ? tbl(["", ...cols], rows) : `<span style="font-size:12.5px;color:${P.muted}">철근 입력 없음 — 수정 › 철근에서 입력</span>`}
<span style="font-size:11.5px;color:${P.muted}">박현장 · ${r.date}${r.photos ? " · 사진 " + r.photos : ""}</span></div>`;
}
function recList() {
  const recs = S.recs, o = [];
  const mem = recs.filter((r) => r.purpose === "부재검측");
  o.push(grp("SEC", "부재 SECTION", "총 1898"));
  if (isOpen("SEC")) for (const [kg, en] of KG) {
    const ms = MEMBERS[kg], nrec = mem.filter((r) => kindOf(r) === kg).length;
    o.push(grp("K:" + kg, en, `총 ${ms.reduce((a, m) => a + m[2], 0)} / 조사 ${nrec}`, 1));
    if (!isOpen("K:" + kg)) continue;
    for (const [code, size, n] of ms) {
      const rs = mem.filter((r) => kindOf(r) === kg && (r.mc + r.mn) === code).sort((a, b) => a.no - b.no);
      o.push(lrow(["", code, size, String(n)], { kind: "sec", lv: 1, col: "#1E3A8A", dot: rs.length ? "#16A34A" : null, sel: S.hl === code, a: "secHl", v: code }));
      rs.forEach((r, i) => { const sel = cur() && cur().id === r.id;
        o.push(lrow([isPlaced(r) ? String(r.no) : "📍" + r.no, `${code}-${String(i + 1).padStart(2, "0")}`, `${r.b || "?"}×${r.h || "?"}`, ""], { lv: 2, sel, a: "rec", v: r.id }));
        if (sel && !S.draft) o.push(rebarDetail(r));
        if (S.rowMenu === r.id) o.push(rowMenuHTML(r)); });
    }
  }
  // 용도별: 부재검측 · 균열검토 · 하중조사 · 기타
  for (const pu of Object.keys(S.purposes)) {
    const its = recs.filter((r) => r.purpose === pu); if (!its.length && !S.purposes[pu].crack) continue;
    const P0 = S.purposes[pu];
    const title = P0.crack ? `조사 ${new Set(its.map((r) => r.label)).size}종 · ${its.filter(isPlaced).length}곳` : `조사 ${its.length}`;
    const un = its.filter((r) => !isPlaced(r)).length;
    o.push(grp("P:" + pu, pu, title + (un ? ` · 미배치 ${un}` : "")));
    if (!isOpen("P:" + pu)) continue;
    if (P0.crack) {
      const groups = new Map(); for (const r of its) { if (!groups.has(r.label)) groups.set(r.label, []); groups.get(r.label).push(r); }
      for (const [lab, lst] of [...groups.entries()].sort((a, b) => a[0].localeCompare(b[0], "ko", { numeric: true }))) {
        const r = lst[0], pl = lst.filter(isPlaced), open = pl.length >= 1 && !S.crackShut.has(lab), tot = pl.reduce((a, x) => a + eaOf(x), 0), fl = r.fields;
        const curIn = cur() && lst.some((x) => x.id === cur().id);
        o.push(lrow([(pl.length ? (open ? "▾ " : "▸ ") : "📍") + lab, fl.cmem || "-", crackSize(fl), pl.length ? `${tot !== pl.length ? `${pl.length}곳·${tot}` : pl.length}${addPin(lab)}` : "미배치"], { sel: curIn && !open, a: pl.length ? "cgrp" : "rec", v: pl.length ? lab : r.id }));
        if (open) pl.forEach((x, i) => { const s2 = cur() && cur().id === x.id;
          o.push(lrow([`${lab}-${i + 1}`, x.fields.cmem || "", crackSize(x.fields), eaCtl(eaOf(x), "eaList", x.id)], { lv: 1, sel: s2, a: "rec", v: x.id }));
          if (S.rowMenu === x.id) o.push(rowMenuHTML(x)); });
        else if (S.rowMenu && lst.some((x) => x.id === S.rowMenu)) o.push(rowMenuHTML(recById(S.rowMenu)));
      }
    } else for (const r of its.sort((a, b) => (a.no || 0) - (b.no || 0))) {
      const sel = cur() && cur().id === r.id;
      const cont = r.area ? `${areaOf(r).toFixed(1)}m² · ${loadTxt(r)}` : pu === "부재검측" ? `${r.b || "?"}×${r.h || "?"}${Object.values(r.rebar || {}).some(Boolean) ? " · 철근 입력" : ""}` : (r.fields || {}).item || "-";
      o.push(lrow([isPlaced(r) ? String(r.no) : "📍" + r.no, r.area ? (r.fields.zname || "구역") : r.name || "-", cont, ""], { sel, a: "rec", v: r.id }));
      if (S.rowMenu === r.id) o.push(rowMenuHTML(r));
    }
  }
  if (S.prev.length) o.push(lrow(["", "전차검토", "전차비교 탭에서", ""], { kind: "grp", a: "tab", v: "prev" }));
  return [o.join(""), `${recs.length}건`];
}
function kindOf(r) { return r.mc === "B" ? "beam" : r.mc === "C" ? "column" : r.mc === "W" ? "wall" : "girder"; }
function skList() {
  const o = [], byK = {};
  for (const k of S.sks) (byK[k.kind] = byK[k.kind] || []).push(k);
  const mems = ["girder", "beam", "column", "wall"], nm = { girder: "Girder", beam: "Beam", column: "Column", wall: "Wall" };
  o.push(grp("SK:SEC", "부재 SECTION", `스케치 ${mems.reduce((a, k) => a + (byK[k] || []).length, 0)}`));
  if (isOpen("SK:SEC")) for (const k of mems) {
    const its = byK[k] || []; if (!its.length) continue;
    o.push(grp("SK:" + k, nm[k], `스케치 ${its.length}`, 1));
    if (!isOpen("SK:" + k)) continue;
    const byName = {}; for (const x of its) (byName[x.name] = byName[x.name] || []).push(x);
    for (const [n, xs] of Object.entries(byName)) o.push(lrow(["", n, k === "column" ? `${xs[0].b}×${xs[0].h}` : k === "wall" ? `THK ${xs[0].b}` : `${xs[0].b}×${xs[0].h}${xs[0].line === "복선" ? " · 복선" : ""}`, String(xs.length)], { kind: "sec", lv: 1, col: KC[k], sel: xs.some((x) => x.id === S.skSel), a: "sk", v: xs[0].id }));
  }
  const ax = byK.axis || [], etc = [...(byK.line || []), ...(byK.rect || []), ...(byK.dim || []), ...(byK.text || [])];
  if (ax.length) { o.push(grp("SK:axis", "축", String(ax.length))); if (isOpen("SK:axis")) ax.forEach((x) => o.push(lrow(["", x.name, "축선", ""], { lv: 1, a: "sk", v: x.id, sel: S.skSel === x.id }))); }
  if (etc.length) { o.push(grp("SK:etc", "자유선 · 도형 · 치수 · 글자", String(etc.length))); if (isOpen("SK:etc")) etc.forEach((x) => o.push(lrow(["", ({ line: "직선", rect: "사각형", dim: "치수", text: "글자" })[x.kind], x.kind === "text" ? x.name : "", ""], { lv: 1, a: "sk", v: x.id, sel: S.skSel === x.id }))); }
  if (!S.sks.length) o.push(`<div style="padding:24px 16px;color:${P.muted};font-size:13px;line-height:1.6">스케치 모드에서 부재 · 축 · 자유선을 그리면 여기에 나옵니다.<br>(자동네임: 거더 G1~ · 보 B1~ · 기둥 C1~ · 벽 W1~)</div>`);
  return [o.join(""), `${S.sks.length}개`];
}
function schedList() {
  const o = [], list = SCHED.filter((e) => S.schedScope === "all" || e.st === "B1");
  o.push(grp("S:SEC", "부재 SECTION", `총 ${list.length}${S.schedScope === "story" ? " · B1 일람" : ""}`));
  if (isOpen("S:SEC")) for (const [kg, en] of KG) {
    const es = list.filter((e) => e.kind === kg); if (!es.length) continue;
    o.push(grp("S:" + kg, en, `총 ${es.length} / 조사 ${kg === "girder" ? 1 : 0}`, 1));
    if (!isOpen("S:" + kg)) continue;
    for (const e of es) {
      const sel = S.schedOpen === e.code;
      o.push(lrow(["", e.code, kg === "wall" ? `THK ${e.b}` : `${e.b}×${e.h}`, e.st], { kind: "sec", lv: 1, col: "#1E3A8A", dot: e.sk ? "#16A34A" : null, sel, a: "sched", v: e.code }));
      if (sel) o.push(schedTable(e));
    }
  }
  return [o.join(""), ""];
}
const AREA = { 10: 71.3, 13: 126.7, 16: 198.6, 19: 286.5, 22: 387.1, 25: 506.7, 29: 642.4 };
const asOf = (t) => { const m = String(t || "").match(/(\d+)-[A-Z]*(\d+)/); return m ? Math.round(+m[1] * (AREA[+m[2]] || 0)) : 0; };
function schedTable(e) {
  const kk = e.kind === "column" ? [["주근", "main"], ["대근", "hoop"]] : e.kind === "wall" ? [["수직근", "vert"], ["수평근", "horz"]] : [["상부", "top"], ["하부", "bot"], ["늑근", "stir"]];
  const foot = [`B×H ${e.b}×${e.h || "-"}`]; if (kk[0][1] === "top") for (const p of e.pos) foot.push(`${p.pos} As상 ${asOf(p.top)} / As하 ${asOf(p.bot)} mm²`); else if (e.kind === "column") foot.push(`주근 As ${asOf(e.pos[0].main)} mm²`);
  return `<div style="display:flex;flex-direction:column;gap:8px;padding:10px 12px 12px 24px;background:${P.onBg};border-bottom:1px solid ${P.line}">
<div style="display:flex;align-items:center;gap:8px;font-size:12.5px"><b>배근</b><span style="font-family:${M};color:${P.muted}">${e.code} ${e.b}×${e.h || ""} · 피복 40</span></div>
${tbl(["", ...e.pos.map((p) => p.pos)], kk.map(([t, k]) => [t, ...e.pos.map((p) => p[k] || "")]))}
<span style="font-family:${M};font-size:11.5px;color:${P.muted}">${foot.join(" · ")}</span>
<div style="display:flex;gap:6px;flex-wrap:wrap">${btn("🔩 배근 그림", "sec", "modal", "rebarPic:" + e.code, 38, "", 12.5)}${btn("📄 일람표 도면", "sec", "modal", "dwg:" + e.code, 38, "", 12.5)}${btn(S.draft ? "📋 이 기록에 설계값 연결" : "✎ 이 단면으로 그리기", "sec", "useSched", e.code, 38, "", 12.5)}${btn("📋 부재 복사", "sec", "modal", "copySec:" + e.code, 38, "", 12.5)}</div></div>`;
}
function prevList() {
  const ok = S.prev.filter((p) => p.st !== "미확인").length;
  const stc = { "변화없음": [P.muted, "#EEF0F4"], "신규": [P.danger, "#FCEDEC"], "미확인": [P.onInk, P.onBg], "범위확대": ["#B45309", "#FDF1E3"], "보수완료": [P.green, "#E9F6EE"] };
  let o = `<div style="padding:10px 12px;display:flex;flex-direction:column;gap:6px;border-bottom:1px solid ${P.line}"><div style="display:flex;justify-content:space-between;font-size:13px"><b>전차 손상 확인</b><span style="color:${P.muted}">확인 <b style="font-family:${M};color:${P.onInk}">${ok}</b> / ${S.prev.length}</span></div><div style="height:6px;border-radius:3px;background:#E3E7EE"><span style="display:block;width:${Math.round(ok / S.prev.length * 100)}%;height:100%;border-radius:3px;background:${P.accent}"></span></div></div>`;
  for (const p of S.prev) {
    const [c1, c2] = stc[p.st] || stc["미확인"], on = S.prevSel === p.code;
    o += `<div${A("prevSel", p.code)} style="display:flex;align-items:center;gap:8px;min-height:68px;padding:6px 10px;border-bottom:1px solid ${P.line};background:${on ? P.onBg : "#fff"};box-shadow:${on ? "inset 3px 0 0 " + P.accent : "none"}"><span style="width:48px;height:48px;flex:none;border-radius:8px;background:${P.thumb};border:1px solid ${P.line};display:flex;align-items:center;justify-content:center">${ic("img", 18, P.muted)}</span><div style="flex:1;min-width:0;display:flex;flex-direction:column;gap:3px"><span style="display:flex;gap:6px;align-items:center">${badge(p.code, PREV_COLOR)}<span style="padding:2px 8px;border-radius:999px;background:${c2};color:${c1};font-size:11.5px;font-weight:700">${p.st}</span>${p.x == null ? `<span style="font-size:11.5px;color:#B45309">📍미배치</span>` : ""}</span><span style="font-size:13px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(p.t)}</span></div><div style="display:flex;flex-direction:column;gap:4px">${btn("정보보기", "on", "prevInfo", p.code, 30, "padding:0 8px", 12)}${btn("위치지정", "sec", "prevPlace", p.code, 30, "padding:0 8px", 12)}</div></div>`;
  }
  return [o, `${S.prev.length}건`];
}
function areaOf(r) { if (!r.area) return 0; const [x1, y1, x2, y2] = r.area; return Math.abs(x2 - x1) * Math.abs(y2 - y1) * 0.0016; }
function loadCalc(fl) {
  const fin = FIN_KN[fl.fin] != null ? FIN_KN[fl.fin] * (parseFloat(fl.fin_t) || 0) / 1000 : null, ce = CEIL_KN[fl.ceil];
  const dl = fin != null || ce != null ? (fin || 0) + (ce || 0) : null, ll = LL[fl.use] != null ? LL[fl.use] + (fl.part === "가동 경량칸막이" ? 1.0 : 0) : null;
  return { dl, ll };
}
function loadTxt(r) { const L = loadCalc(r.fields || {}); return [L.dl != null ? `DL ${L.dl.toFixed(2)}` : "", L.ll != null ? `LL ${L.ll.toFixed(1)}` : ""].filter(Boolean).join(" · ") || "-"; }
