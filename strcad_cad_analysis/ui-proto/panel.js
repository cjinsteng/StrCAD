// 입력창 (오른쪽) — 부재검측 · 균열검토 · 전차검토 · 하중조사 · 기타 · 스케치 부재
function panelHTML() {
  if (S.skSel != null && S.mode === "sketch") return skPanel();
  if (S.prevPanel) return prevPanel();
  const r = cur(); if (!r) return "";
  const ed = !!S.draft, P0 = S.purposes[r.purpose] || {};
  const flag = ed ? `<span style="font-size:12px;font-weight:700;color:#B45309;background:#FFF4E5;padding:3px 8px;border-radius:999px;white-space:nowrap">✎ 편집 중 — 저장을 누르세요</span>` : "";
  const bdg = P0.crack ? "" : badge(r.no ?? "-", purposeColor(r.purpose));
  let body = P0.size ? memberBody(r, ed) : P0.crack ? crackBody(r, ed) : P0.area ? areaBody(r, ed) : etcBody(r, ed);
  const pos = !isPlaced(r) ? "📍 아직 도면에 배치하지 않음 — 아래 '도면에 배치'를 누르세요" : r.area ? "B1 · 영역" : r.name ? `${r.name} 위 · ${posTxt(r)}` : `부재 미지정 · ${posTxt(r)}`;
  const foot = ed ? btn("위치 삭제", "danger", "askDel", r.id, 48) + `<span style="flex:1"></span>` + btn("취소", "sec", "cancelEdit", undefined, 48) + btn(ic("save", 17, "#fff", 2) + " 저장", "pri", "saveEdit", undefined, 48, "padding:0 22px")
    : btn("위치 삭제", "danger", "askDel", r.id, 48) + `<span style="flex:1"></span>` + btn(ic("edit", 17, "#fff", 2) + " 편집", "navy", "beginEdit", undefined, 48, "padding:0 22px");
  return panelShell(`<b style="font-size:16px">현장조사</b>${bdg}`, flag, pos, body, foot, P0.crack || P0.area ? 470 : 400);
}
function panelShell(title, flag, pos, body, foot, w) {
  return `<aside class="panel" style="width:min(${w}px,46vw);flex:none;display:flex;flex-direction:column;background:#fff;border-left:1px solid ${P.line};min-height:0">
<div style="height:54px;flex:none;display:flex;align-items:center;gap:8px;padding:0 10px 0 14px;border-bottom:1px solid ${P.line}">${title}<span style="flex:1"></span>${flag}<button${A("closePanel")} aria-label="닫기" style="width:40px;height:40px;border:0;border-radius:8px;background:transparent;display:flex;align-items:center;justify-content:center">${ic("x", 18, P.muted, 2)}</button></div>
${pos ? `<div style="padding:6px 14px 0;font-size:12px;color:${P.muted};flex:none">${pos}</div>` : ""}
<div class="scroll" id="panelBody" style="flex:1;min-height:0;padding:8px 14px 12px;display:flex;flex-direction:column;gap:7px">${body}</div>
<div style="flex:none;display:flex;gap:8px;padding:10px 14px;border-top:1px solid ${P.line}">${foot}</div></aside>`;
}
const posTxt = (r) => { const i = Math.max(0, Math.min(5, Math.floor((r.x - 60) / 110))), j = Math.max(0, Math.min(3, Math.floor((r.y - 70) / 110))); return `${i + 1}축~${i + 2}축 / ${"ABCDE"[j]}열`; };
const g8 = (items, on, a, h = 42) => `<div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:5px">` + items.map((t) => `<button${A(a, t)} style="height:${h}px;border-radius:9px;border:1px solid ${t === on ? P.onLine : P.line};background:${t === on ? P.onBg : P.chip};color:${t === on ? P.onInk : P.ink};font-size:13.5px;font-weight:${t === on ? 700 : 400}">${t}</button>`).join("") + "</div>";
const crow = (items, on, a) => `<div style="flex:1;min-width:0;display:flex;gap:5px">` + items.map((t) => { const o = Array.isArray(on) ? on.includes(t) : on === t; return `<button${A(a, t)} style="flex:1;min-width:0;height:42px;border-radius:9px;border:1px solid ${o ? P.onLine : P.line};background:${o ? P.onBg : P.chip};color:${o ? P.onInk : P.ink};font-size:13.5px;font-weight:${o ? 700 : 400};white-space:nowrap;overflow:hidden">${t}</button>`; }).join("") + "</div>";
function photoRow(r) {
  const thumbs = (r.photoUrls || []).map((u) => `<img src="${u}" alt="사진" style="width:58px;height:44px;object-fit:cover;border-radius:8px;border:1px solid ${P.line}">`).join("");
  return frow(`사진\n${(r.photos || 0)}장`, `<div style="flex:1;min-width:0;display:flex;gap:6px;align-items:center">${btn(ic("cam", 17, P.ink) + " 촬영", "sec", "photo", "cam", 44, "flex:1")}${btn(ic("img", 17, P.ink) + " 앨범", "sec", "photo", "gal", 44, "flex:1")}${thumbs}</div>`);
}
function notesRow(r) {
  const ns = r.notes || [];
  const list = ns.length ? `<div style="display:flex;gap:6px;flex-wrap:wrap;padding-left:68px">${ns.map((n, i) => n.t === "text" ? `<button${A("noteView", i)} style="max-width:100%;min-height:34px;padding:4px 10px;border-radius:8px;border:1px solid ${P.line};background:#F7F8FA;font-size:12.5px;text-align:left">📝 ${esc(n.text)}</button>` : `<button${A("noteView", i)} style="width:72px;height:54px;border-radius:8px;border:1px solid ${P.line};background:#fff;padding:0;overflow:hidden;position:relative">${n.img ? `<img src="${n.img}" alt="" style="width:100%;height:100%;object-fit:cover">` : ""}<b style="position:absolute;left:3px;bottom:3px;font-size:10px;background:#0f172acc;color:#fff;border-radius:6px;padding:1px 5px">${n.t === "photo" ? "📷 촬영본" : "✎ 스케치"}</b></button>`).join("")}</div>` : "";
  return frow("추가\n사항", `<div style="flex:1;min-width:0;display:flex;gap:6px">${btn("+ 타이핑", "sec", "noteText", undefined, 42, "flex:1;padding:0 6px", 13)}${btn("+ 스케치", "sec", "notePad", "sketch", 42, "flex:1;padding:0 6px", 13)}${btn("+ 촬영본", "sec", "notePad", "photo", 42, "flex:1;padding:0 6px", 13)}</div>`) + list;
}
function memberBody(r, ed) {
  const findBtn = `<button${A("modal", "find")} style="width:62px;flex:none;border:0;border-radius:9px;background:#E9A23B;color:#1C2433;font-size:14px;font-weight:700;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4px">${ic("search", 18, "#1C2433", 2.2)}찾기</button>`;
  const rb = Object.values(r.rebar || {}).filter(Boolean);
  return `${frow("용도", vb("부재검측", ed, "noop"))}${frow("번호", vb(r.no, ed, "pick", "no", { mono: true }))}
<div style="display:flex;gap:6px"><div style="flex:1;min-width:0;display:flex;flex-direction:column;gap:7px">${frow("부재명", vb(r.mk || "종류", ed, "pick", "mkind", { ph: !r.mk }), vb(r.mc || "기호", ed, "pick", "mcode", { ph: !r.mc, mono: true }), vb(r.mn || "번호", ed, "pick", "mnum", { ph: !r.mn, mono: true }))}
${frow("치수", vb(r.b ? r.b + "mm" : "선택", ed, "pick", "size_b", { ph: !r.b, mono: true }), `<span style="align-self:center;color:#8C97AB;font-weight:700">×</span>`, vb(r.h ? r.h + "mm" : "선택", ed, "pick", "size_h", { ph: !r.h, mono: true }))}</div>${findBtn}</div>
${frow("철근", vb(rb.length ? "입력됨 · " + rb.slice(0, 2).join(" / ") : "선택", ed, "modal", "rebar", { ph: !rb.length }))}
${r.design ? frow("설계\n(일람표)", `<div style="flex:1;min-width:0;display:flex;align-items:center;padding:0 10px;border-radius:9px;background:#F7F8FA;border:1px solid ${P.line};font-family:${M};font-size:12.5px;color:${P.muted};white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(r.design)}</div>`) : ""}
${frow("부재\n유무", vb(r.exist || "선택", ed, "pick", "exist", { ph: !r.exist }))}
${photoRow(r)}${notesRow(r)}
${frow("조사일", vb(r.date, ed, "pick", "date", { mono: true }))}
<button${A("modal", "detail")} style="min-height:56px;border-radius:10px;border:2px solid ${P.green};background:#EEF8F1;color:${P.green};display:flex;flex-direction:column;align-items:center;justify-content:center"><b style="font-size:15px;letter-spacing:.04em">INPUT</b><span style="font-size:12px">${r.check ? "✔ 휨 0.62 · 전단 0.41 — " : ""}상세 입력 · 휨/전단 검토</span></button>
${!isPlaced(r) ? btn("📍 도면에 배치", "on", "placeRec", r.id, 48, "width:100%") : ""}`;
}
function numRow(lab, unit, k, val, chips, ed) {
  return frow(lab, `<div style="flex:1;min-width:0;display:flex;align-items:center;gap:5px"><input data-in="f:${k}" type="number" inputmode="decimal" step="any" value="${esc(val ?? "")}" aria-label="${lab}" style="width:74px;flex:none;height:42px;box-sizing:border-box;border:1px solid ${P.onLine};border-radius:9px;padding:0 8px;font-family:${M};font-size:15px;font-weight:700;color:${P.onInk};background:${P.onBg}"><span style="font-size:12px;color:${P.muted};width:24px;flex:none">${unit}</span>`
    + chips.map((o) => `<button${A("fset", k + "|" + o)} style="flex:1;min-width:0;height:42px;border-radius:9px;border:1px solid ${o === val ? P.onLine : P.line};background:${o === val ? P.onBg : P.chip};color:${o === val ? P.onInk : P.ink};font-family:${M};font-size:13.5px;font-weight:${o === val ? 700 : 400}">${o}</button>`).join("") + "</div>");
}
function stepper(n, a) { return `<div style="display:flex;align-items:center;gap:8px"><div style="display:flex;align-items:center;height:42px;border:1px solid ${P.line};border-radius:10px;overflow:hidden"><button${A(a, -1)} aria-label="줄이기" style="width:46px;height:100%;border:0;background:${P.chip};font-size:19px;color:${P.ink}">−</button><b style="width:40px;text-align:center;font-family:${M};font-size:16px">${n}</b><button${A(a, 1)} aria-label="늘리기" style="width:46px;height:100%;border:0;background:${P.chip};font-size:19px;color:${P.ink}">+</button></div><span style="font-size:12px;color:${P.muted}">이 위치 개수 (빈칸 = 1)</span></div>`; }
function crackFields(fl, ed, at) {
  const t = typeOf(fl.ctype);
  let h = sec("부재") + g8(CRACK_MEMBERS, fl.cmem, "fset1:cmem");
  for (const [k, lab, u] of t.f) h += numRow(lab, u, k, fl[k], CRACK_CHIPS[k] || [], ed);
  if (t.f[0] && t.f[0][0] === "crack_w") h += frow("진행성", crow(["없음", "있음", "관찰필요"], fl.progress, "fset1:progress"));
  if (at !== "ca") h += frow("개소", stepper(eaOf({ fields: fl }), "eaDraft"));
  if (t.f[0] && t.f[0][0] === "crack_w") h += frow("형태", crow(SHAPES, fl.shape || [], "fmulti:shape"));
  h += frow("종류", `<div style="flex:1;min-width:0;display:flex;gap:5px;overflow-x:auto" class="hscroll">${CKINDS.map((c) => chipBtn(c, (fl.ckind || []).includes(c), "fmulti:ckind", c, 42, 13.5)).join("")}${btn("＋", "dash", "toast", "종류 칩 추가 — 체험판 예시", 42)}</div>`);
  return h;
}
function crackBody(r, ed) {
  const fl = r.fields || {}, t = typeOf(fl.ctype);
  let h = "";
  if (S.typeOpen) h += sec("손상종류") + g8([...CRACK_TYPES.map((x) => x.k), "다음 ›"], fl.ctype, "ctype");
  else h += `<div style="display:flex;align-items:center;gap:10px;padding:8px 10px;border-radius:12px;background:#FFF7ED;border:1px solid #FED7AA">${badge(r.label, purposeColor("균열검토"))}<div style="flex:1;display:flex;flex-direction:column;line-height:1.25"><b style="font-size:16px;color:#9A3412">${esc(fl.ctype)}</b><span style="font-size:12px;color:#9A3412">균열검토 · 종류는 추가할 때 정했습니다</span></div>${btn("종류 바꾸기", "sec", "typeOpen", undefined, 38, "", 12.5)}</div>`;
  h += crackFields(fl, ed);
  if (isPlaced(r)) {
    const sib = S.recs.filter((x) => x.label === r.label && isPlaced(x)), tot = sib.reduce((a, x) => a + eaOf(x.id === r.id ? r : x), 0);
    h += `<div style="display:flex;flex-direction:column;gap:6px;padding:10px;border-radius:12px;background:#FFF7ED;border:1px solid #FED7AA"><b style="font-size:14px;color:#9A3412">${r.label} — 같은 번호 ${sib.length}곳 · 합계 ${tot}개소</b>`
      + sib.map((x, i) => { const me = x.id === r.id; return `<div style="display:flex;align-items:center;gap:8px;min-height:44px;padding:0 8px;border-radius:9px;background:${me ? P.onBg : "#fff"};border:1px solid ${me ? P.onLine : "#FED7AA"}"><b style="font-family:${M};font-size:13px;width:52px">${r.label}-${i + 1}</b><span style="flex:1;font-size:12.5px;color:${P.muted}">${me ? "이 위치" : posTxt(x)}</span>${eaCtl(eaOf(me ? r : x), "eaSib", x.id)}${me ? "" : btn("보기", "sec", "rec", x.id, 34, "padding:0 10px", 12.5)}</div>`; }).join("")
      + `<div style="display:flex;gap:6px">${btn("📍＋ 같은 번호 위치 추가", "sec", "addPin", r.label, 44, "flex:1", 13)}${btn("↻ 이 위치 다시 지정", "sec", "rehome", r.id, 44, "flex:1", 13)}</div><span style="font-size:11.5px;color:#9A3412">크기 · 형태는 같은 번호 모두 공통 · 개소와 사진은 위치마다</span></div>`;
  } else h += btn("📍 도면에 배치", "on", "placeRec", r.id, 48, "width:100%");
  if (["균열", "누수", "백화"].includes(fl.ctype)) h += frow("흔적", crow(["있음", "없음"], fl.trace, "fset1:trace"));
  return h + photoRow(r) + notesRow(r);
}
function areaBody(r, ed) {
  const fl = r.fields || {}, L = loadCalc(fl);
  const v = (k, ph) => vb(fl[k] ? fl[k] + (PICK[k].u || "") : ph || "선택", ed, "pick", k, { ph: !fl[k], mono: !!PICK[k].u });
  return `${frow2("용도", vb("하중조사", ed, "noop"), "번호", vb(r.no, ed, "noop", undefined, { mono: true }))}${frow("구역명", v("zname"))}${frow2("실 용도", v("use"), "바닥\n마감", v("fin"))}${frow2("마감\n두께", v("fin_t"), "천장", v("ceil"))}${frow2("천장고", v("ceil_h"), "설비\n장비", v("equip"))}${frow("칸막이", v("part"))}
<div style="display:flex;flex-direction:column;gap:4px;padding:10px 12px;border-radius:10px;background:#E8F4F2;border:1px solid #B5DCD5"><b style="font-size:14px;color:#0F766E">하중 참고</b><span style="font-family:${M};font-size:13px;color:#0F5E57">면적 ${areaOf(r).toFixed(1)} m²${L.dl != null ? ` · 마감·천장 DL ${L.dl.toFixed(2)}` : ""}${L.ll != null ? ` · LL ${L.ll.toFixed(1)}` : ""} kN/m²</span><span style="font-size:11.5px;color:#3B6E68">${L.ll == null ? "실 용도 · 마감 · 천장을 고르면 계산됩니다 · " : ""}활하중 = KDS 41 12 00 표 3.2-1 · 마감·천장 = 일반 단위중량 참고값</span></div>
${photoRow(r)}${notesRow(r)}`;
}
function etcBody(r, ed) {
  const fl = r.fields || {};
  return `${frow2("용도", vb(r.purpose, ed, "noop"), "번호", vb(r.no, ed, "noop", undefined, { mono: true }))}${frow("부재명", vb(r.mk || "종류", ed, "pick", "mkind", { ph: !r.mk }), vb(r.mc || "기호", ed, "pick", "mcode", { ph: !r.mc }), vb(r.mn || "번호", ed, "pick", "mnum", { ph: !r.mn }))}
${frow("구분", vb(fl.item || "선택", ed, "pick", "item", { ph: !fl.item }))}${frow("내용", `<input data-in="f:desc" value="${esc(fl.desc || "")}" placeholder="내용 (✍ 펜글씨 가능)" style="flex:1;min-width:0;height:44px;border:1px solid ${P.onLine};border-radius:9px;padding:0 12px;font-size:14px;background:${P.onBg};color:${P.onInk}">`)}${photoRow(r)}${notesRow(r)}`;
}
function prevPanel() {
  const p = S.prev.find((x) => x.code === S.prevSel); if (!p) return "";
  const d = S.prevDraft || p;
  const body = `${frow2("용도", vb("균열검토", true, "noop"), "균열\n번호", vb(p.code, false, "noop", undefined, { mono: true }))}
<div style="display:flex;flex-direction:column;gap:3px;padding:10px 12px;border-radius:10px;background:#F0FAF3;border:1px solid #BBE5C8"><b style="font-size:15px;color:#166534">(OLD) ${esc(p.t)}</b><span style="font-size:12.5px;color:#166534">전차: ${esc(p.info)}</span></div>
${sec("부재")}${g8(CRACK_MEMBERS, d.cmem, "pvset:cmem")}
${numRow("B", "mm", "pv_b", d.b, ["100", "200", "300", "500", "1000"], true).replace(/fset/g, "pvnum").replace('data-in="f:pv_b"', 'data-in="pv:b"')}
${numRow("D", "mm", "pv_d", d.d, ["500", "1000", "1500", "2000", "3000"], true).replace(/fset/g, "pvnum").replace('data-in="f:pv_d"', 'data-in="pv:d"')}
${sec("전차비교")}<div style="display:flex;gap:5px">${["변화없음", "범위확대", "보수완료", "신규"].map((t) => chipBtn(t, d.st === t, "pvset:st", t, 44)).join("")}${btn("＋ 추가", "dash", "toast", "전차비교 선택지 추가 — 체험판 예시", 44)}</div>
${sec("사진")}<div style="display:flex;gap:8px">${[["전차사진 · 12", "img", "solid", P.line, "toast:전차보고서 사진 (체험판에는 없음)"], ["현재사진", "img", "solid", P.line, "photo:cam"], ["촬영", "cam", "dashed", P.onLine, "photo:cam"]].map(([t, i, dd, c, a]) => `<button${A(a.split(":")[0], a.split(":")[1])} style="flex:1;display:flex;flex-direction:column;gap:4px;border:0;background:transparent;padding:0"><span style="width:100%;height:72px;border-radius:10px;background:${P.thumb};border:1px ${dd} ${c};display:flex;align-items:center;justify-content:center">${ic(i, 24, c === P.line ? P.muted : P.onInk)}</span><span style="font-size:12px;color:${P.muted};text-align:center;width:100%">${t}</span></button>`).join("")}</div>`;
  const foot = `${btn("위치지정", "sec", "prevPlace", p.code, 48)}<span style="flex:1"></span>${btn("취소", "sec", "closePanel", undefined, 48)}${btn(ic("save", 17, "#fff", 2) + " 저장", "pri", "prevSave", undefined, 48, "padding:0 22px")}`;
  return panelShell(`<b style="font-size:16px">현장조사</b>${badge(p.code, PREV_COLOR)}`, "", p.x != null ? "지하층 전차도면 · " + posTxt(p) : "📍 아직 도면에 없음 — 위치지정", body, foot, 470);
}
function skPanel() {
  const k = S.sks.find((x) => x.id === S.skSel); if (!k) return "";
  const mem = ["girder", "beam", "column", "wall"].includes(k.kind), same = S.sks.filter((x) => x.name === k.name && x.kind === k.kind);
  const nm = { girder: "거더", beam: "보", column: "기둥", wall: "벽체", axis: "축", dim: "치수", text: "글자", rect: "사각형", line: "직선" }[k.kind];
  let body = mem ? `${frow("이름", vb(k.name, true, "skRename", undefined, { mono: true }), vb(S.skAuto ? "자동네임" : "직접", false, "noop"))}
${k.kind === "wall" ? numRow("두께", "mm", "sk_b", String(k.b), ["150", "200", "250", "300"], true) : numRow("폭 b", "mm", "sk_b", String(k.b), k.kind === "column" ? ["400", "500", "600", "700"] : ["300", "350", "400", "450"], true) + numRow("춤 h", "mm", "sk_h", String(k.h), k.kind === "column" ? ["400", "500", "600", "700"] : ["600", "700", "800", "900"], true)}
${k.kind !== "column" && k.kind !== "wall" ? frow("선", crow(["단선", "복선"], k.line, "skSet:line")) : ""}
${same.length > 1 ? `<div style="display:flex;flex-direction:column;gap:8px;padding:10px 12px;border-radius:10px;background:#FFF7EB;border:1px solid #F5D7A8;font-size:13px;color:#8A5A12"><span>같은 이름 ${k.name}가 ${same.length - 1}개 더 있습니다 — 크기를 바꿀 때</span><div style="display:flex;gap:6px">${chipBtn("이것만", !S.skAll, "skAll", "0", 42, 13.5)}${chipBtn(`${k.name} 모두 바꾸기`, S.skAll, "skAll", "1", 42, 13.5)}</div></div>` : ""}`
    : `<div style="font-size:14px;color:${P.muted}">${nm}${k.kind === "text" ? ` — "${esc(k.name)}"` : ""}</div>`;
  body = body.replace(/fset/g, "skNum").replace(/data-in="f:/g, 'data-in="sk:');
  body += `<div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px">${btn(ic("move", 17, P.ink) + " 이동", "sec", "skAct", "move", 48)}${btn(ic("copy", 17, P.ink) + " 복사", "sec", "skAct", "copy", 48)}${btn("↔ 늘이기 · 줄이기", "sec", "toast", "끝점을 끌어 늘이기 — 체험판 예시", 48)}${btn(ic("erase", 17, P.danger) + " 지우기", "danger", "skAct", "del", 48)}</div>`;
  if (mem) body += btn(ic("pin", 18, P.onInk, 2) + " 이 부재로 부재검측 시작", "on", "skSurvey", k.id, 52, "width:100%");
  return panelShell(`<b style="font-size:16px;color:${KC[k.kind] || P.ink}">${esc(k.name || nm)}</b><span style="font-size:13px;color:${P.muted}">${nm}</span>`, "", "스케치 · 선택됨 (길게 누르면 이동·복사·수정)", body, `${btn("선택 해제", "sec", "skDesel", undefined, 48)}<span style="flex:1"></span>${btn("적용", "pri", "skDesel", undefined, 48, "padding:0 26px")}`, 420);
}
