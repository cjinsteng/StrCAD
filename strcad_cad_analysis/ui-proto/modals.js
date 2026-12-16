// 대화상자 · 메뉴
function modalHTML() {
  const m = S.modal, close = btn("닫기", "pri", "closeModal", undefined, 46, "padding:0 26px");
  const sp = `<span style="flex:1"></span>`;
  switch (m.t) {
    case "layers": {
      const n = (p) => S.recs.filter((r) => r.purpose === p).length;
      const body = `<div style="display:flex;flex-direction:column;gap:6px">${Object.keys(S.purposes).map((p) => onoff(p, S.layers[p] !== false, purposeColor(p), n(p) + "건", "layer", p)).join("")}${onoff("전차검토", S.layers["전차검토"], PREV_COLOR, S.prev.length + "건", "layer", "전차검토")}${onoff("✎ 스케치 전체 (태블릿)", S.layers.sketch, "#E11D48", S.sks.length + "개", "layer", "sketch")}${onoff("🖥 PC 인식부재", S.layers.pc, "#475569", "1939개", "layer", "pc")}</div>
${sec("스케치 — 종류별")}<div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px">${["보", "기둥", "벽", "축", "자유선"].map((t) => onoff(t, true, "#2563EB", "", "toast", "종류별 켜고 끄기 — 체험판 예시")).join("")}</div>`;
      return modal("도면에 표시할 조사", body, btn("모두 보기", "sec", "layerAll", undefined, 46) + sp + close, 560, { icon: "eye" });
    }
    case "sheets": {
      const rows = S.sheets.map((s, i) => `<div${A("sheetGo", i)} style="display:flex;align-items:center;gap:10px;min-height:56px;padding:0 8px 0 14px;border-radius:12px;border:1px solid ${i === S.sheet ? P.onLine : P.line};background:${i === S.sheet ? P.onBg : "#fff"}"><span style="font-family:${M};font-weight:700;color:${i === S.sheet ? P.onInk : P.muted};width:22px">${i + 1}</span><div style="flex:1;display:flex;flex-direction:column"><b style="font-size:14.5px">${esc(s.name)}</b><span style="font-size:12px;color:${P.muted}">${s.kind}</span></div>${s.tag ? `<span style="padding:2px 8px;border-radius:999px;background:#FFF4E5;color:#B45309;font-size:11.5px;font-weight:700">${s.tag}</span>` : ""}<button${A("toast", "이름 · 분류(평면도(건축)/평면도(구조)/입면도 …) 바꾸기 — 체험판 예시")} aria-label="도면 메뉴" style="width:40px;height:40px;border:0;border-radius:8px;background:transparent;font-size:18px;color:${P.muted}">⋯</button></div>`).join("");
      const f = ["전체 " + S.sheets.length, "미정 1", "평면도(건축) 0", "평면도(구조) 1", "전차도면 4", "입면도 0", "기타 0"];
      return modal("도면 LIST", `<div style="display:flex;flex-wrap:wrap;gap:6px">${f.map((t, i) => chipBtn(t, i === 0, "noop", t, 38, 13)).join("")}</div><div style="display:flex;flex-direction:column;gap:6px">${rows}</div><span style="font-size:12.5px;color:${P.muted}">줄을 누르면 그 도면으로 · ⋯ 로 이름 · 분류 바꾸기. PDF로 여러 장 올리면 처음엔 '미정'.</span>`,
        btn(ic("plus", 16, P.onInk, 2.2) + " 도면 추가 (PDF 여러 장 가능)", "on", "modal", "newsheet", 46) + sp + close, 640, { icon: "layers" });
    }
    case "insp":
      return modal("검토자 — 도면에 보기 켬/끔", `<span style="font-size:13px;color:${P.muted}">끄면 그 사람의 검측점 · 스케치가 도면과 목록에서 숨겨집니다.</span>` + S.insp.map((x, i) => onoff(`${x.n}${x.me ? " (나)" : ""}`, x.on, x.c, `검측 ${x.rec} · 스케치 ${x.sk}`, "inspT", i)).join(""),
        btn("모두 보기", "sec", "inspAll", undefined, 46) + btn("나만 보기", "sec", "inspMe", undefined, 46) + sp + btn("이름 변경", "navy", "toast", "검토자 이름 변경 — 체험판 예시", 46) + close, 580, { icon: "users" });
    case "dock": {
      const o = (k, t, svg) => `<button${A("dock", k)} style="flex:1;display:flex;flex-direction:column;align-items:center;gap:8px;padding:16px 0;border-radius:14px;border:${S.dock === k ? "2px solid " + P.accent : "1px solid " + P.line};background:${S.dock === k ? P.onBg : "#fff"};font-size:14.5px;font-weight:700;color:${S.dock === k ? P.onInk : P.ink}"><svg width="64" height="44" viewBox="0 0 64 44" aria-hidden="true"><rect x="1" y="1" width="62" height="42" rx="5" fill="#fff" stroke="#8C97AB" stroke-width="1.5"/>${svg}</svg>${t}</button>`;
      return modal("조사 목록 위치", `<div style="display:flex;gap:10px">${o("bottom", "아래", '<rect x="2" y="28" width="60" height="14" fill="#B7C8FA"/>')}${o("left", "왼쪽", '<rect x="2" y="2" width="18" height="40" fill="#B7C8FA"/>')}${o("right", "오른쪽", '<rect x="44" y="2" width="18" height="40" fill="#2F5BEA" fill-opacity=".55"/>')}</div><span style="font-size:13px;color:${P.muted}">태블릿은 옆에 두면 도면과 목록을 같이 보기 편합니다. 목록 머리의 ‹ › 로 접고 펼칩니다.</span>${btn(ic("lock", 17, "#fff", 2) + " 목록 크기 잠금 해제 — 끌어서 늘리기 · 줄이기", "navy", "toast", "목록 가장자리를 끌어 크기 조절 — 체험판 예시", 50, "width:100%")}`, close, 560, { icon: "dock" });
    }
    case "rowact": {
      const r = recById(m.id); if (!r) return "";
      const tile = (icn, t, sub, a) => `<button${A(a, r.id)} style="flex:1;display:flex;flex-direction:column;align-items:center;gap:6px;padding:16px 6px;border-radius:14px;border:1px solid ${P.line};background:#fff;color:${P.ink}">${ic(icn, 26, P.onInk)}<b style="font-size:15px">${t}</b><span style="font-size:12px;color:${P.muted};text-align:center">${sub}</span></button>`;
      return modal(`${r.label || r.no} ${r.purpose}${r.name ? " · " + esc(r.name) : ""}`, `<span style="font-size:13px;color:${P.muted};margin-top:-6px">${summary(r)}</span><div style="display:flex;gap:8px">${tile("move", "이동", "누른 곳으로 옮김 (끌면 번호 위치도)", "actMove")}${tile("copy", "복사", "같은 번호 · 내용으로 하나 더", "actCopy")}${tile("edit", "수정", "조사 내용 고치기", "rowEdit")}</div>`,
        btn(ic("trash", 16, P.danger, 2) + " 삭제", "danger", "askDel", r.id, 46) + sp + close, 600);
    }
    case "del": {
      const r = recById(m.id);
      return modal("삭제할까요?", `<span style="font-size:14px">${r ? `${r.label || r.no} ${r.purpose} 기록을 지웁니다.` : ""} (체험판 — 언제든 처음으로 되돌릴 수 있음)</span>`, sp + btn("취소", "sec", "closeModal", undefined, 46) + btn("삭제", "danger", "doDel", m.id, 46, "padding:0 24px"), 420);
    }
    case "lead1":
      return modal("지시선 끝 모양", `<div style="display:flex;gap:10px">${[["dot", "●", "점"], ["arrow", "➤", "화살표"]].map(([k, i, t]) => `<button${A("lead1", k)} style="flex:1;height:96px;border-radius:14px;border:${(S.leadMark || "dot") === k ? "2px solid " + P.accent : "1px solid " + P.line};background:${(S.leadMark || "dot") === k ? P.onBg : "#fff"};display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4px"><b style="font-size:26px">${i}</b><span style="font-size:14px">${t}</span></button>`).join("")}</div>`, sp + btn("취소", "sec", "leadCancel", undefined, 46), 480);
    case "lead2":
      return modal("어떤 조사인가요?", `<div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px">${Object.keys(S.purposes).map((p) => `<button${A("lead2", p)} style="height:64px;border-radius:14px;border:2px solid ${purposeColor(p)};background:#fff;color:${purposeColor(p)};font-size:16px;font-weight:700">${p}</button>`).join("")}</div>`, btn("‹ 끝 모양", "sec", "modal", "lead1", 46) + sp + btn("취소", "sec", "leadCancel", undefined, 46), 520);
    case "ca": return crackAddHTML();
    case "pick": return pickHTML(m);
    case "rebar": return rebarHTML();
    case "find": return findHTML();
    case "detail": return detailHTML();
    case "noteText":
      return modal("추가사항 — 타이핑", `<textarea id="noteTa" placeholder="내용 (✍ 펜글씨로 써도 됩니다)" style="width:100%;min-height:160px;box-sizing:border-box;border:1px solid ${P.onLine};border-radius:10px;padding:12px;font-size:15px;font-family:inherit"></textarea>`, sp + btn("취소", "sec", "closeModal", undefined, 46) + btn("확인", "pri", "noteTextOk", undefined, 46, "padding:0 24px"), 560);
    case "pad": return padHTML(m);
    case "noteView": {
      const r = cur(), n = r && (r.notes || [])[m.i]; if (!n) return "";
      const body = n.t === "text" ? `<div style="font-size:15px;white-space:pre-wrap">${esc(n.text)}</div>` : `<img src="${n.img}" alt="" style="width:100%;border-radius:12px;border:1px solid ${P.line}">${n.t === "photo" ? `<span style="font-size:12.5px;color:${P.muted}">원본 사진은 이 기록의 사진으로 그대로, 스케치는 '원본이름_스케치.jpg'로 따로 저장됩니다.</span>` : ""}`;
      return modal(n.t === "text" ? "추가사항 — 글" : n.t === "photo" ? "촬영본 스케치" : "추가사항 — 스케치", body, btn("삭제", "danger", "noteDel", m.i, 46) + sp + close, 640);
    }
    case "rebarPic": {
      const e = SCHED.find((x) => x.code === m.code);
      const cell = (p) => { const n1 = parseInt(p.top) || 0, n2 = parseInt(p.bot) || 0, dots = (n, y) => Array.from({ length: n }, (_, i) => `<circle cx="${30 + i * (80 / Math.max(1, n - 1))}" cy="${y}" r="5" fill="#1C2433"/>`).join("");
        return `<div style="flex:1;display:flex;flex-direction:column;align-items:center;gap:6px;padding:10px;border:1px solid ${P.line};border-radius:12px"><b>${p.pos}</b><svg width="140" height="170" viewBox="0 0 140 170" aria-hidden="true"><rect x="10" y="10" width="120" height="150" fill="#fff" stroke="#1C2433" stroke-width="2"/><rect x="18" y="18" width="104" height="134" fill="none" stroke="#8C97AB" stroke-dasharray="4 3"/>${e.kind === "column" ? dots(4, 30) + dots(4, 140) : dots(n1, 30) + dots(n2, 140)}</svg><span class="mono" style="font-size:12.5px">${["top", "bot", "stir", "main", "hoop", "vert", "horz"].filter((k) => p[k]).map((k) => p[k]).join(" · ")}</span></div>`; };
      return modal(`${e.code} · 배근 그림`, `<div style="display:flex;gap:10px">${e.pos.map(cell).join("")}</div>`, sp + close, 640);
    }
    case "dwg":
      return modal(`${m.code} · 일람표 도면 (캡쳐본)`, `<svg viewBox="0 0 600 260" width="100%" role="img" aria-label="일람표 캡쳐본"><rect width="600" height="260" fill="#fff" stroke="#C9D0DC"/>${[0, 1, 2, 3].map((i) => `<line x1="0" y1="${40 + i * 55}" x2="600" y2="${40 + i * 55}" stroke="#8C97AB"/>`).join("")}${[120, 360].map((x) => `<line x1="${x}" y1="0" x2="${x}" y2="260" stroke="#8C97AB"/>`).join("")}<text x="20" y="26" font-size="14" font-weight="700">${m.code}</text><text x="200" y="26" font-size="13">양단부</text><text x="440" y="26" font-size="13">중앙</text><rect x="190" y="55" width="80" height="100" fill="none" stroke="#1C2433" stroke-width="2"/><rect x="430" y="55" width="80" height="100" fill="none" stroke="#1C2433" stroke-width="2"/><text x="20" y="190" font-size="12">상부 · 하부 · 늑근</text></svg><span style="font-size:12.5px;color:${P.muted}">PC에서 일람표 DXF/PDF에서 잘라 넣은 칸이 이렇게 보입니다 (체험판 예시).</span>`, sp + close, 680);
    case "copySec":
      return modal(`${m.code} · 부재 복사`, `${sec("새 이름 (층 · 이름 바꿔 등록)")}<input value="${m.code.replace("-1", "1")}" style="height:46px;border:1px solid ${P.line};border-radius:10px;padding:0 14px;font-family:${M};font-size:15px">`, sp + btn("취소", "sec", "closeModal", undefined, 46) + btn("복사", "pri", "toast", "부재 복사 — 체험판 예시", 46), 480);
    case "save": return saveHTML();
    case "settings": return settingsHTML();
    case "purpose":
      return modal("용도 추가", `${sec("용도 이름")}<input id="puName" placeholder="예: 반발경도" style="height:46px;border:1px solid ${P.line};border-radius:10px;padding:0 14px;font-size:14.5px">${sec("입력 항목 (쉼표로 구분)")}<input placeholder="예: 측점, 반발도" style="height:46px;border:1px solid ${P.line};border-radius:10px;padding:0 14px;font-size:14.5px">${sec("같이 쓸 기본 칸")}<div style="display:flex;gap:6px;flex-wrap:wrap">${["치수", "길이", "철근", "부재유무"].map((t, i) => onoff(t, i === 0, P.accent, null, "noop")).join("")}</div>`,
        sp + btn("취소", "sec", "closeModal", undefined, 46) + btn("추가", "pri", "purposeAdd", undefined, 46, "padding:0 26px"), 560, { icon: "plus" });
    case "newsheet":
      return modal("도면 추가", `<span style="font-size:13px;color:${P.muted}">프로젝트: 맞춤현장</span>${sec("도면(층) 이름")}<input id="nsName" value="2F" style="height:46px;border:1px solid ${P.line};border-radius:10px;padding:0 14px;font-size:14.5px">${sec("배경")}<div style="display:flex;gap:8px">${["빈 도면 (격자)", "사진 · PDF 배경"].map((t, i) => `<button${A("toast", i ? "사진 · PDF 고르기 — 체험판에선 빈 도면으로" : "빈 도면")} style="flex:1;display:flex;align-items:center;gap:12px;padding:14px;border-radius:14px;border:${!i ? "2px solid " + P.accent : "1px solid " + P.line};background:${!i ? P.onBg : "#fff"};text-align:left">${ic(i ? "pdf" : "grid", 22, P.onInk)}<b style="font-size:15px">${t}</b></button>`).join("")}</div>${sec("크기 (가로 × 세로)")}<div style="display:flex;align-items:center;gap:8px"><input value="30" style="width:120px;height:46px;border:1px solid ${P.line};border-radius:10px;padding:0 12px;font-family:${M}">×<input value="20" style="width:120px;height:46px;border:1px solid ${P.line};border-radius:10px;padding:0 12px;font-family:${M}"><span style="color:${P.muted}">m</span></div>`,
        sp + btn("취소", "sec", "closeModal", undefined, 46) + btn("만들기", "pri", "newSheet", undefined, 46, "padding:0 26px"), 580, { icon: "plus" });
    case "calib":
      return modal("두 점 사이 실제 길이", `<span style="font-size:13px;color:${P.muted}">지금 도면상 <b class="mono">6.850 m</b></span><div style="display:flex;align-items:center;gap:8px"><input id="calV" value="7.2" inputmode="decimal" style="flex:1;height:50px;border:1px solid ${P.onLine};border-radius:10px;padding:0 14px;font-family:${M};font-size:17px"><span style="color:${P.muted}">m</span>${btn("✍ 펜글씨", "sec", "toast", "펜글씨 입력 — 체험판 예시", 50)}</div><div style="display:flex;gap:6px">${["3.0", "6.0", "7.2", "8.0", "9.0"].map((v) => chipBtn(v, v === "7.2", "calChip", v, 44, 15, 64, true)).join("")}</div>`,
        btn("다시 찍기", "sec", "calAgain", undefined, 46) + sp + btn("취소", "sec", "placeCancel", undefined, 46) + btn("맞추기", "pri", "calOk", undefined, 46, "padding:0 26px"), 460, { icon: "ruler" });
    case "collab":
      return modal("검토자 협업", `<div style="display:flex;align-items:center;gap:12px;padding:12px 14px;border-radius:12px;background:#F6F7FA">${ic("users", 22, P.onInk)}<div style="flex:1;display:flex;flex-direction:column"><b style="font-size:15px">맞춤현장 <span style="font-weight:400;font-size:12.5px;color:${P.muted}">· 관리자</span></b><span style="font-size:12.5px;color:${P.muted}">대기 3건 · 마지막 공유 12/15 14:20</span></div>${btn(ic("share", 17, "#fff", 2) + " 지금 공유", "pri", "toast", "공유 — 체험판 예시 (서버 연결 없음)", 44)}</div>${btn("🔢 번호 정리 (검토자별 000 · 100 · 200번대)", "sec", "toast", "번호 정리 — 체험판 예시", 48, "width:100%;justify-content:flex-start")}${sec("서버의 협업 프로젝트")}<div style="display:flex;flex-direction:column;gap:6px">${onoff("맞춤현장 42건", true, "#2563EB", null, "noop")}${onoff("○○초등학교 내진 118건", false, "#2563EB", null, "noop")}</div><div style="display:flex;gap:6px;flex-wrap:wrap">${btn(ic("users", 16, P.ink) + " 인원 관리", "sec", "noop", undefined, 44)}${btn("비밀번호 변경", "sec", "noop", undefined, 44)}${btn(ic("logout", 16, P.ink) + " 로그아웃", "sec", "logout", undefined, 44)}</div>`,
        btn("연결 끊기", "danger", "closeModal", undefined, 46) + sp + close, 600, { icon: "users" });
    case "orig":
      return modal("원본 사진 따로 내보내기 (PC로)", `<span style="font-size:14px">안 보낸 원본 사진 86장 · 약 410 MB → 150 MB씩 3개 파일로 '내 파일 › StrCAD'에 저장합니다.</span>${seg([["unsent", "안 보낸 것만"], ["all", "전부"]], "unsent", "noop", 44, 14, 280)}`, sp + btn("취소", "sec", "closeModal", undefined, 46) + btn("내보내기", "pri", "toast", "원본 사진 내보내기 — 체험판 예시", 46), 520, { icon: "img" });
    case "skText":
      return modal("글자 넣기", `<input id="skTextIn" placeholder="예: cw=0.3mm" style="height:48px;border:1px solid ${P.onLine};border-radius:10px;padding:0 14px;font-size:16px">`, sp + btn("취소", "sec", "closeModal", undefined, 46) + btn("넣기", "pri", "skTextOk", undefined, 46, "padding:0 24px"), 480);
  }
  return "";
}
function summary(r) {
  if (r.fields && r.fields.ctype) return `${r.fields.ctype} ${crackSize(r.fields)}${r.fields.shape ? " · " + [].concat(r.fields.shape).join("·") : ""}${eaOf(r) > 1 ? ` · ${eaOf(r)}개소` : ""}`;
  return [r.b || r.h ? `${r.b || "?"}×${r.h || "?"}` : "", Object.values(r.rebar || {}).some(Boolean) ? "철근 입력" : ""].filter(Boolean).join(" · ");
}
// ---- 값 고르기
function pickHTML(m) {
  const d = PICK[m.key] || { t: m.key, v: [] }, curV = m.cur || "";
  const rec = (S.recent[m.key] || []).slice(0, 5);
  const gridv = `<div style="display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:6px">${d.v.map((v) => `<button${A("pickV", v)} style="min-height:48px;border-radius:10px;border:1px solid ${v === curV ? P.onLine : P.line};background:${v === curV ? P.onBg : P.chip};color:${v === curV ? P.onInk : P.ink};font-family:${d.u ? M : "inherit"};font-size:15px;font-weight:${v === curV ? 700 : 500};padding:0 4px">${v}</button>`).join("")}</div>`;
  const body = `${rec.length ? sec("최근 입력") + `<div style="display:flex;gap:6px;flex-wrap:wrap">${rec.map((v) => chipBtn(v, v === curV, "pickV", v, 44, 15, 64, !!d.u)).join("")}</div>` : ""}${sec("기본 목록")}${gridv}
<div style="display:flex;gap:6px;align-items:center"><input id="pickIn" value="${esc(curV)}" ${d.u ? 'inputmode="decimal"' : ""} style="flex:1;min-width:0;height:48px;box-sizing:border-box;border:1px solid ${P.onLine};border-radius:10px;padding:0 14px;font-family:${d.u ? M : "inherit"};font-size:16px">${d.u ? `<span style="font-size:13px;color:${P.muted}">${d.u}</span>` : ""}${btn("✍ 펜글씨", "sec", "toast", "펜글씨 입력 — 체험판 예시", 48)}${btn("확인", "pri", "pickOk", undefined, 48, "padding:0 22px")}</div>`;
  return modal(d.t + (d.u ? ` (${d.u})` : ""), body, btn("목록에 추가", "sec", "toast", "목록에 추가 — 체험판 예시", 44) + btn("목록 정리", "sec", "toast", "목록 정리 — 체험판 예시", 44) + `<span style="flex:1"></span>` + btn("지우기", "ghost", "pickV", "", 44) + btn("닫기", "sec", "closeModal", undefined, 44), 620);
}
// ---- 철근
const RB_ROWS = ["상부 1단", "상부 2단", "하부 2단", "하부 1단", "스터럽"], RB_COLS = ["I단", "중앙", "J단"];
function rebarHTML() {
  const rb = S.rbTemp, selK = S.rbSel;
  let g = `<div style="display:grid;grid-template-columns:86px repeat(3,minmax(0,1fr));gap:6px;align-items:center"><span></span>` + RB_COLS.map((h) => `<div style="height:34px;border-radius:8px;background:${P.top};color:#fff;font-size:13px;font-weight:700;display:flex;align-items:center;justify-content:center">${h}</div>`).join("");
  for (const r of RB_ROWS) {
    g += `<div style="height:48px;border-radius:8px;background:#EEF1F6;font-size:13px;font-weight:700;color:${P.muted};display:flex;align-items:center;justify-content:center">${r}</div>`;
    for (const c of RB_COLS) { const k = r + "|" + c, v = rb[k], on = k === selK;
      g += `<button${A("rbCell", k)} style="height:48px;border-radius:9px;border:1px ${v ? "solid" : "dashed"} ${on ? P.accent : v ? P.onLine : "#AEB7C6"};background:${v ? P.onBg : "#fff"};color:${v ? P.onInk : P.muted};font-family:${M};font-size:14px;font-weight:${v ? 700 : 400};${on ? "box-shadow:0 0 0 2px " + P.accent : ""}">${v || "선택"}</button>`; }
  }
  g += "</div>";
  let qp = "";
  if (selK) {
    const st = selK.startsWith("스터럽"), q = S.rbQ;
    qp = `<div style="display:flex;flex-direction:column;gap:8px;padding:12px;border-radius:12px;background:#F6F8FC;border:1px solid ${P.line}"><b style="font-size:13.5px">${selK.replace("|", " · ")}</b>
${st ? `<div style="display:flex;align-items:center;gap:8px"><span style="width:40px;font-size:12.5px;color:${P.muted}">지름</span><div style="display:flex;gap:6px">${["D10", "D13", "HD10", "HD13"].map((v) => chipBtn(v, q.d === v, "rbQ", "d:" + v, 42, 13.5, 58, true)).join("")}</div></div><div style="display:flex;align-items:center;gap:8px"><span style="width:40px;font-size:12.5px;color:${P.muted}">간격</span><div style="display:flex;gap:6px">${["100", "150", "200", "250", "300"].map((v) => chipBtn(v, q.s === v, "rbQ", "s:" + v, 42, 13.5, 52, true)).join("")}</div></div>`
      : `<div style="display:flex;align-items:center;gap:8px"><span style="width:40px;font-size:12.5px;color:${P.muted}">개수</span><div style="display:flex;gap:6px">${["2", "3", "4", "5", "6", "8"].map((v) => chipBtn(v, q.n === v, "rbQ", "n:" + v, 42, 14, 46, true)).join("")}</div></div><div style="display:flex;align-items:center;gap:8px"><span style="width:40px;font-size:12.5px;color:${P.muted}">지름</span><div style="display:flex;gap:6px;flex-wrap:wrap">${["HD13", "HD16", "HD19", "HD22", "HD25", "HD29"].map((v) => chipBtn(v, q.d === v, "rbQ", "d:" + v, 42, 13.5, 58, true)).join("")}</div></div>`}</div>`;
  }
  return modal("철근 — " + (cur().no || "") + " " + (cur().name || ""), g + qp + `<span style="font-size:12.5px;color:${P.muted}">칸을 누르면 개수 · 지름을 고릅니다 (스터럽은 지름 · 간격). 같은 칸을 다시 누르면 지웁니다.</span>`,
    btn("I단 → J단 복사", "sec", "rbCopy", undefined, 46) + `<span style="flex:1"></span>` + btn("취소", "sec", "closeModal", undefined, 46) + btn("확인", "pri", "rbOk", undefined, 46, "padding:0 26px"), 720);
}
// ---- 일람표 찾기
function findHTML() {
  const q = (S.findQ || "").toUpperCase();
  const rows = SCHED.filter((e) => e.kind === "girder" || e.kind === "beam").filter((e) => !q || e.code.includes(q)).map((e) => `<div${A("findSel", e.code)} style="display:flex;align-items:center;gap:10px;min-height:48px;padding:0 10px 0 34px;border-bottom:1px solid ${P.line};background:#fff"><span style="width:72px;font-family:${M};font-weight:700">${e.code}${e.sk ? `<span style="display:inline-block;width:7px;height:7px;border-radius:50%;background:#16A34A;margin-left:5px"></span>` : ""}</span><span style="flex:1;font-family:${M};font-size:13px;color:${P.muted}">${e.b}×${e.h}</span>${btn("보기", "on", "modal", "dwg:" + e.code, 36, "", 13)}</div>`).join("");
  return modal("일람표 인식 부재", `<div style="display:flex;gap:8px"><label style="flex:1;display:flex;align-items:center;gap:8px;height:46px;padding:0 12px;border:1px solid ${P.onLine};border-radius:10px">${ic("search", 18, P.muted)}<input id="findIn" value="${esc(S.findQ || "")}" placeholder="부재명 찾기 (예: G1, 2B3)" style="border:0;outline:0;flex:1;font-size:14.5px;background:transparent"></label>${seg(["B1 일람표", "전체 일람표"], "B1 일람표", "noop", 46, 13.5, 230)}</div>
<div id="findRows" style="border:1px solid ${P.line};border-radius:12px;overflow:hidden">${grp("F", "부재 SECTION", "총 " + SCHED.length)}${rows}</div><span style="font-size:12.5px;color:${P.muted}">줄을 누르면 이 기록에 부재명 · 치수 · 설계값(철근 포함)이 연결됩니다. [보기] = 일람표 캡쳐본 · ● = 현장 스케치 있음</span>`, btn("닫기", "pri", "closeModal", undefined, 46, "padding:0 26px;margin-left:auto"), 680, { icon: "search" });
}
// ---- INPUT 상세
function detailHTML() {
  const r = cur(), rb = r.rebar || {};
  const ni = (l, v, u) => `<label style="display:flex;align-items:center;gap:6px"><span style="font-size:13px;font-weight:700;color:${P.muted}">${l}</span><input value="${v}" inputmode="decimal" style="width:68px;height:42px;box-sizing:border-box;border:1px solid ${P.line};border-radius:9px;padding:0 8px;font-family:${M};font-size:14px;background:#FFFBEB"><span style="font-size:12px;color:${P.muted}">${u}</span></label>`;
  const card = (c) => { const top = parseInt(rb["상부 1단|" + c]) || 2, bot = parseInt(rb["하부 1단|" + c]) || 2, dots = (n, y) => Array.from({ length: n }, (_, i) => `<circle cx="${18 + i * (64 / Math.max(1, n - 1))}" cy="${y}" r="5" fill="#1C2433"/>`).join("");
    return `<div style="flex:1;display:flex;flex-direction:column;align-items:center;gap:6px;padding:10px;border:1px solid ${P.line};border-radius:12px"><b style="font-size:13.5px">${c}</b><svg width="80" height="104" viewBox="0 0 100 130" aria-hidden="true"><rect x="8" y="10" width="84" height="110" fill="#fff" stroke="#1C2433" stroke-width="2"/><rect x="13" y="15" width="74" height="100" fill="none" stroke="#8C97AB" stroke-dasharray="4 3"/>${dots(top, 22)}${dots(bot, 108)}</svg><div style="width:100%;display:flex;flex-direction:column;gap:5px">${[["상 1단", "상부 1단"], ["상 2단", "상부 2단"], ["하 1단", "하부 1단"], ["스터럽", "스터럽"]].map(([a, k]) => `<div style="display:flex;align-items:center;gap:6px"><span style="width:38px;font-size:12px;color:${P.muted}">${a}</span>${vb(rb[k + "|" + c] || "", true, "modal", "rebar", { ph: !rb[k + "|" + c], mono: true })}</div>`).join("")}</div></div>`; };
  const beam = `<svg viewBox="0 0 620 120" width="620" height="120" style="align-self:center;flex:none;max-width:100%" aria-hidden="true"><rect x="200" y="6" width="220" height="20" rx="3" fill="#FEF3C7" stroke="#D97706"/><text x="310" y="20" text-anchor="middle" font-size="12" fill="#92400E">하중 D=20 L=10 kN/m</text>${Array.from({ length: 14 }, (_, i) => `<path d="M${100 + i * 32} 34v26M${96 + i * 32} 54l4 6 4-6" stroke="#C2362B" stroke-width="1.4" fill="none"/>`).join("")}<rect x="70" y="62" width="480" height="12" fill="#3A4558"/><rect${A("toast", "지점을 누르면 Pin → SemiFix → Fix")} x="48" y="50" width="22" height="40" fill="#FBBF24" stroke="#92400E"/><rect${A("toast", "지점을 누르면 Pin → SemiFix → Fix")} x="550" y="50" width="22" height="40" fill="#FBBF24" stroke="#92400E"/><text x="59" y="108" text-anchor="middle" font-size="11" fill="#5F6B80">Fix (고정)</text><text x="561" y="108" text-anchor="middle" font-size="11" fill="#5F6B80">Fix (고정)</text><text x="310" y="100" text-anchor="middle" font-size="12" fill="#5F6B80" font-family="Roboto Mono,monospace">L = 7 m · 양끝 지점을 누르면 Pin → SemiFix → Fix</text></svg>`;
  const body = `<div style="display:flex;gap:8px;flex-wrap:wrap">${seg(["철근콘크리트", "철골", "합성부재"], "철근콘크리트", "noop", 44, 14, 400)}${seg(["수직 (기둥)", "수평 (보)"], "수평 (보)", "noop", 44, 14, 280)}<span style="flex:1"></span>${r.check ? `<div style="display:flex;align-items:center;gap:8px;padding:0 14px;border-radius:10px;background:#EEF8F1;color:${P.green};font-weight:700;font-size:14px">✔ 휨 0.62 · 전단 0.41 — O.K</div>` : ""}</div>${beam}
<div style="display:flex;flex-wrap:wrap;gap:10px 14px">${ni("B", r.b || 400, "mm 폭")}${ni("H", r.h || 650, "mm 춤")}${ni("L", 7, "m")}${ni("고정D", 20, "kN/m²")}${ni("활L", 10, "kN/m²")}${ni("fck", 24, "MPa")}${ni("피복", 40, "mm")}</div>
<div style="display:flex;gap:10px">${RB_COLS.map(card).join("")}</div>`;
  return modal(`INPUT — ${r.no || ""} ${esc(r.name || "")}`, body, btn("철근 표로", "sec", "modal", "rebar", 46) + `<span style="flex:1"></span>` + btn("닫기", "sec", "closeModal", undefined, 46) + btn("검토 · 저장", "pri", "detailOk", undefined, 46, "padding:0 22px"), 1100, { top: 12 });
}
// ---- 균열·손상 추가: ① 종류 ② 번호 ③ 크기·사진 (한 팝업)
function crackAddHTML() {
  const c = S.ca, step = c.custom ? 1 : c.type ? 3 : c.typePick ? 2 : 1;
  const dot = (n, t) => { const st = n < step ? "done" : n === step ? "on" : ""; return `<div style="display:flex;align-items:center;gap:8px"><span style="width:26px;height:26px;border-radius:50%;background:${st === "on" ? P.accent : st === "done" ? "#16A34A" : "#E3E7EE"};color:${st ? "#fff" : P.muted};font-size:13px;font-weight:700;display:flex;align-items:center;justify-content:center">${st === "done" ? "✓" : n}</span><b style="font-size:14px;color:${st ? P.ink : P.muted}">${t}</b></div>`; };
  const ln = `<span style="width:30px;height:2px;background:${P.line}"></span>`;
  const steps = `<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">${dot(1, "종류")}${ln}${dot(2, "번호")}${ln}${dot(3, "크기 · 사진")}</div>`;
  const sp = `<span style="flex:1"></span>`;
  if (c.custom) {
    return modal("직접 추가한 종류", steps + `<div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px">${CUSTOM_TYPES.map((t) => `<button${A("caType", t.k)} style="height:82px;border-radius:14px;border:1px solid ${P.line};background:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px"><b style="font-size:17px">${t.k}</b><span style="font-family:${M};font-size:12.5px;color:${P.muted}">${t.code}</span></button>`).join("")}<button${A("toast", "새 종류 추가 (최대 8개) — 체험판 예시")} style="height:82px;border-radius:14px;border:1px dashed #AEB7C6;background:#fff;font-size:15px;color:${P.muted}">＋ 새 종류</button></div>`, btn("‹ 종류", "sec", "caBack", undefined, 46) + sp + btn("취소", "sec", "closeModal", undefined, 46, "padding:0 24px"), 720);
  }
  if (step === 1) {
    const n = (k) => new Set(S.recs.filter((r) => r.fields && r.fields.ctype === k).map((r) => r.label)).size;
    const tile = (t) => `<button${A("caType", t.k)} style="height:82px;border-radius:14px;border:1px solid ${P.line};background:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px"><b style="font-size:17px">${t.k}</b><span style="font-family:${M};font-size:12.5px;color:${P.muted}">${n(t.k) ? `기존 ${n(t.k)}개` : t.code}</span></button>`;
    return modal("균열 · 손상 추가", steps + `<div style="display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px">${CRACK_TYPES.map(tile).join("")}<button${A("caCustom")} style="height:82px;border-radius:14px;border:1px solid #A5B4FC;background:#EEF2FF;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px"><b style="font-size:17px;color:#1E3A8A">다음 ›</b><span style="font-size:12px;color:#4F46E5">직접 추가 ${CUSTOM_TYPES.length}개</span></button></div>
<button${A("caPrev")} style="display:flex;align-items:center;gap:10px;height:52px;padding:0 16px;border-radius:12px;border:1px solid #BBE5C8;background:#F0FAF3;color:#166534"><b style="font-size:15px">전차보고서 내용 ›</b><span style="font-size:12.5px">${S.prev.length}개 — 전차 손상을 골라 다시 조사</span></button>`, sp + btn("취소", "sec", "closeModal", undefined, 46, "padding:0 24px"), 720);
  }
  if (step === 2) {
    const t = typeOf(c.typePick), ex = [...new Map(S.recs.filter((r) => r.fields && r.fields.ctype === t.k).map((r) => [r.label, r])).values()];
    const exr = ex.map((r) => `<button${A("caExist", r.label)} style="display:flex;align-items:center;gap:12px;min-height:54px;padding:0 14px;border-radius:12px;border:1px solid ${P.line};background:#fff;text-align:left">${badge(r.label, purposeColor("균열검토"))}<span style="flex:1;font-size:14px">${r.fields.cmem || ""} <span class="mono" style="color:${P.muted}">${crackSize(r.fields)}</span></span><span style="font-size:12.5px;color:${P.muted}">${S.recs.filter((x) => x.label === r.label && isPlaced(x)).length}곳</span><span style="font-size:13px;font-weight:700;color:${P.onInk}">여기에 하나 더 ›</span></button>`).join("");
    return modal(t.k, steps + `<button${A("caNew")} style="display:flex;align-items:center;justify-content:center;gap:10px;height:64px;border-radius:14px;border:0;background:${P.top};color:#fff"><b style="font-size:17px">＋ 새로 만들기</b><span style="font-family:${M};font-size:15px;color:#9DB6FF">${t.code}${crackNext(t.code)}</span></button>
${ex.length ? sec(`기존 ${t.k} — 누른 자리에 같은 번호 하나 더 (개수 집계)`) + `<div style="display:flex;flex-direction:column;gap:6px">${exr}</div>` : `<span style="font-size:13px;color:${P.muted}">아직 ${t.k} 기록이 없습니다.</span>`}`, btn("‹ 종류", "sec", "caBack", undefined, 46) + sp + btn("취소", "sec", "closeModal", undefined, 46, "padding:0 24px"), 640);
  }
  const t = typeOf(c.type), fl = c.fields;
  const body = steps + crackFields(fl, true, "ca") + frow("개소", stepper(eaOf({ fields: fl }), "eaDraft"))
    + (["균열", "누수", "백화"].includes(t.k) ? frow("흔적", crow(["있음", "없음"], fl.trace, "fset1:trace")) : "")
    + photoRow(c) + `<span style="font-size:12px;color:${P.muted};padding-left:68px">사진 이름: crack_${c.label}_01, _02 …</span>` + notesRow(c);
  const foot = btn("‹ 종류", "sec", "caBack", undefined, 46) + sp + btn("취소", "sec", "closeModal", undefined, 46) + (c.at ? btn(ic("save", 17, "#fff", 2) + " 저장", "pri", "caSave", "0", 46, "padding:0 22px") : btn("저장", "navy", "caSave", "0", 46) + btn("저장 후 도면에 배치", "pri", "caSave", "1", 46));
  return modal(`${c.label} · ${t.k}`, body, foot, 760, { top: 10 });
}
// ---- 저장 · 설정
function saveHTML() {
  const o = (k, icn, t, sub) => `<button${A("saveMode", k)} style="flex:1;display:flex;align-items:center;gap:12px;padding:14px;border-radius:14px;border:${S.saveMode === k ? "2px solid " + P.accent : "1px solid " + P.line};background:${S.saveMode === k ? P.onBg : "#fff"};text-align:left">${ic(icn, 24, S.saveMode === k ? P.onInk : P.ink)}<span style="display:flex;flex-direction:column"><b style="font-size:15.5px;color:${S.saveMode === k ? P.onInk : P.ink}">${t}</b><span style="font-size:12.5px;color:${P.muted}">${sub}</span></span></button>`;
  const who = S.saveMode === "pick" ? sec("저장할 작업자") + `<div style="display:flex;flex-direction:column;gap:6px">${S.insp.map((x, i) => onoff(`👤 ${x.n}${x.me ? " (나)" : ""}`, x.save !== false && (x.save || x.me || x.n === "김조사"), "#2563EB", `검측 ${x.rec} · 스케치 ${x.sk}`, "saveWho", i)).join("")}</div>` : "";
  const body = `<div style="display:flex;gap:8px">${o("all", "save", "전체 저장", "모든 검토자 · 도면 · 사진")}${o("pick", "user", "작업자 선택 저장", "고른 사람 것만")}</div>${who}
<div style="display:flex;align-items:center;gap:12px;padding:12px 14px;border-radius:12px;background:#F6F7FA">${ic("folder", 20, P.onInk)}<div style="flex:1;display:flex;flex-direction:column"><span class="mono" style="font-size:13px;font-weight:600">맞춤현장_${S.saveMode === "pick" ? "박현장_김조사_" : ""}20261216.strsv</span><span style="font-size:12px;color:${P.muted}">내 파일 › StrCAD · 도면은 모두 포함 · 사진은 축소본</span></div></div>
<div style="display:flex;align-items:center;gap:12px;padding:12px 14px;border-radius:12px;border:1px dashed #F5D7A8;background:#FFF9F0">${ic("img", 20, "#B45309")}<div style="flex:1;display:flex;flex-direction:column"><b style="font-size:13.5px">원본 사진은 따로</b><span style="font-size:12px;color:${P.muted}">안 보낸 원본 86장 · 150 MB씩 나눠 저장</span></div>${btn("원본 내보내기", "sec", "modal", "orig", 40, "color:#8A5A12;border-color:#F5D7A8", 13)}</div>`;
  return modal("저장하기", body, btn("닫기", "sec", "closeModal", undefined, 46) + `<span style="flex:1"></span>` + btn("저장", "pri", "toast", "저장 — 체험판이라 실제 파일은 만들지 않습니다", 46, "padding:0 32px"), 640, { icon: "save" });
}
function settingsHTML() {
  const tog = (k) => seg([["1", "켬"], ["0", "끔"]], S[k] ? "1" : "0", "setTog:" + k, 40, 13.5, 130);
  const row = (l, b) => `<div style="display:flex;align-items:center;gap:10px"><span style="width:90px;font-size:13.5px;font-weight:600">${l}</span><div style="flex:1;display:flex;flex-wrap:wrap;gap:6px;align-items:center">${b}</div></div>`;
  return modal("설정", `${sec("스케치 격자")}${row("격자", tog("grid"))}${row("간격 (mm)", ["100", "250", "500", "1,000", "2,000", "5,000"].map((v) => chipBtn(v, v === "1,000", "noop", v, 40, 13.5, null, true)).join(""))}${row("격자 스냅", tog("snap"))}
<span style="font-size:12px;color:${P.muted};line-height:1.5">격자를 켜면 스케치 화면에 격자가 보이고, 격자 스냅이 켜져 있으면 점이 격자 교점에 붙습니다 (기둥 · 축 교점 같은 그린 점이 우선).</span>
${sec("스케치 그리기")}${row("직교", tog("ortho"))}
${sec("기타")}<div style="display:flex;gap:6px;flex-wrap:wrap">${btn(ic("plus", 16, P.ink) + " 용도 추가", "sec", "modal", "purpose", 44)}${btn(ic("csv", 16, P.ink) + " 조사표 CSV", "sec", "toast", "조사표 CSV — 체험판 예시", 44)}${btn(ic("eye", 16, P.ink) + " 스케치 보이기 / 숨기기", "sec", "layer", "sketch", 44)}</div>`, btn("닫기", "pri", "closeModal", undefined, 46, "padding:0 26px;margin-left:auto"), 620, { icon: "gear" });
}
// ---- 추가사항 스케치 · 촬영본 스케치 (손가락 · 펜으로 그리기)
function padHTML(m) {
  const pal = ["#EF4444", "#FACC15", "#3B82F6", "#22C55E", "#111827"];
  const body = `<div style="position:relative;align-self:center;max-width:100%">${m.kind === "photo" ? (m.bg ? `<img src="${m.bg}" alt="" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover;border-radius:12px">` : `<svg viewBox="0 0 640 400" style="position:absolute;inset:0;width:100%;height:100%;border-radius:12px" aria-hidden="true"><rect width="640" height="400" fill="#B9B4AA"/><rect y="250" width="640" height="150" fill="#9C978C"/><rect width="640" height="70" fill="#CFCAC0"/><rect x="120" y="70" width="400" height="60" fill="#A8A398"/><path d="M220 140l14 30-6 26 18 34-4 30" fill="none" stroke="#5A554C" stroke-width="2"/></svg>`) : ""}<canvas id="pad" class="pad" width="1280" height="800" style="position:relative;width:min(640px,80vw);height:min(400px,50vw);${m.kind === "photo" ? "background:transparent;" : "border:1px solid " + P.line}"></canvas></div>
<div style="display:flex;gap:6px;flex-wrap:wrap">${pal.map((c) => `<button${A("padColor", c)} aria-label="색" style="width:44px;height:42px;border-radius:10px;border:${S.padColor === c ? "2px solid " + P.accent : "1px solid " + P.line};background:#fff;display:flex;align-items:center;justify-content:center"><span style="width:18px;height:18px;border-radius:50%;background:${c}"></span></button>`).join("")}${chipBtn("가늘게", S.padW === 3, "padW", "3", 42, 13.5)}${chipBtn("보통", S.padW === 6, "padW", "6", 42, 13.5)}${chipBtn("굵게", S.padW === 12, "padW", "12", 42, 13.5)}${btn("지우기", "sec", "padClear", undefined, 42, "", 13.5)}</div>
${m.kind === "photo" ? `<span style="font-size:12.5px;color:${P.muted}">${m.bg ? "찍은 사진 위에 그립니다." : "체험판: 사진을 찍지 않으면 예시 사진 위에 그립니다."} 원본 사진과 스케치 사진은 따로 저장됩니다.</span>` : ""}`;
  return modal(m.kind === "photo" ? "촬영본 스케치" : "추가사항 — 스케치", body, `<span style="flex:1"></span>` + btn("취소", "sec", "closeModal", undefined, 46) + btn("저장", "pri", "padOk", undefined, 46, "padding:0 28px"), 700, { top: 14, icon: m.kind === "photo" ? "cam" : "pen" });
}
// ---- 메뉴 (왼쪽에서 열림)
function drawerHTML() {
  const tile = (icn, t, sub, a, v) => `<button${A(a, v)} style="display:flex;align-items:center;gap:12px;min-height:64px;padding:8px 12px;border:1px solid ${P.line};border-radius:12px;background:#fff;text-align:left;color:${P.ink}"><span style="width:40px;height:40px;flex:none;border-radius:10px;background:${P.onBg};display:flex;align-items:center;justify-content:center">${ic(icn, 20, P.onInk)}</span><span style="display:flex;flex-direction:column;min-width:0"><span style="font-size:14.5px;font-weight:600">${t}</span><span style="font-size:12px;color:${P.muted};white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${sub}</span></span></button>`;
  const grp = (t, items) => `<div style="display:flex;flex-direction:column;gap:8px"><span style="font-size:12.5px;font-weight:700;color:${P.muted}">${t}</span><div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px">${items.map((i) => tile(...i)).join("")}</div></div>`;
  return `<div${A("drawerClose")} style="position:fixed;inset:0;background:rgba(20,33,61,.40);z-index:30"></div><aside aria-label="메뉴" style="position:fixed;left:0;top:0;bottom:0;width:min(480px,92vw);display:flex;flex-direction:column;background:#F6F7FA;box-shadow:8px 0 24px rgba(20,33,61,.18);z-index:31">
<div style="padding:14px 16px;background:${P.top};color:#fff;display:flex;align-items:center;gap:12px"><span style="width:44px;height:44px;border-radius:50%;background:#2C3B5E;display:flex;align-items:center;justify-content:center">${ic("user", 22, "#9DB6FF")}</span><div style="flex:1;display:flex;flex-direction:column"><b style="font-size:16px">박현장</b><span style="font-size:12.5px;color:#A9B4CC">맞춤현장 · 도면 ${S.sheets.length}장 · 검측 ${S.recs.length}</span></div>${btn(ic("logout", 16, "#fff") + " 로그아웃", "ghost", "logout", undefined, 40, "color:#fff;border:1px solid #2C3B5E", 13)}<button${A("drawerClose")} aria-label="메뉴 닫기" style="width:40px;height:40px;border:0;border-radius:10px;background:transparent;display:flex;align-items:center;justify-content:center">${ic("x", 18, "#fff", 2)}</button></div>
<div class="scroll" style="flex:1;min-height:0;padding:14px 16px;display:flex;flex-direction:column;gap:14px">
${grp("파일", [["folder", "새 조사파일 열기", ".strsv 열기", "toast", "파일 열기 — 체험판은 샘플만"], ["save", "저장하기", "전체 / 작업자 선택", "modal", "save"], ["img", "원본 사진 따로 내보내기", "PC로 · 안 보낸 86장", "modal", "orig"]])}
${grp("도면", [["plus", "도면 추가", "빈 도면 · 사진 · PDF", "modal", "newsheet"], ["ruler", "축척 맞추기", "길이 아는 두 점", "calib"], ["axis", "축 인식", "지금 도면의 축 이름", "toast", "축 인식 — 체험판 예시 (X1~X7 · A~E)"]])}
${grp("함께 · 설정", [["users", "협업", "공유 · 번호 정리 · 인원", "modal", "collab"], ["gear", "설정", "스케치 격자 · 용도 · CSV", "modal", "settings"], ["dock", "목록 위치", "아래 · 왼쪽 · 오른쪽", "modal", "dock"]])}
<button${A("reset")} style="min-height:48px;border-radius:12px;border:1px dashed #AEB7C6;background:#fff;color:${P.muted};font-size:13.5px">↺ 체험판 처음 샘플로 되돌리기</button>
</div><div style="padding:10px 16px;font-size:12px;color:${P.muted};border-top:1px solid ${P.line}">UI 체험판 · 샘플 데이터 · 저장되지 않음 · 본 어플과 따로 설치</div></aside>`;
}
