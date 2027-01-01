/* StrCAD 현장조사 — mobile / tablet app
 * Opens a .strsv package (SQLite) exported by the PC (CAD Analysis › 현장조사 › 모바일로 내보내기),
 * lets you tap inspection locations on the plan and record 부재검측 / 균열검토 / custom 용도,
 * takes photos, and saves the same file back for the PC to import.
 * Data stays on the device (IndexedDB autosave) until you save/share the file.
 */
"use strict";

const FORMAT = "strcad-survey";
const KIND_KO = { c: "기둥", g: "거더", b: "보", w: "벽체" };
const KIND_COL = { c: "#d62828", g: "#1d4ed8", b: "#15803d", w: "#374151" };
const EXIST = ["존재", "없음", "상이(도면과 다름)"];
const DEFAULT_PURPOSES = {
  // (v2.70) 전경사진 = 위치 · 사진 · 추가사항 · 조사일만 (부재명 없음)
  // (v2.114) 구분 = 외부(위치: 정면 …) / 내부(실 용도). side 가 없는 예전 기록 = 외부. PC survey.py 와 같게
  "전경사진": { color: "#7c3aed", photoOnly: true, size: false, length: false, rebar: false, exist: false, fields: [
    ["loc", "위치", "", ["전경", "정면", "배면", "좌측면", "우측면", "주출입구", "옥상", "주변"]],
    ["side", "구분", "", ["외부", "내부"]], ["room", "실 용도", "", null]] },
  "부재검측": { color: "#d62828", size: true, length: true, rebar: true, exist: true, ndt: true, fields: [] },
  "균열검토": { color: "#dc2626", crack: true, size: false, length: false, rebar: false, exist: false, fields: [
    ["ctype", "손상종류", "", null], ["cmem", "부재", "", null], ["crack_w", "균열폭", "mm", null], ["crack_w2", "균열폭 최대", "mm", null], ["crack_l", "균열길이", "m", null],
    ["leak_w", "누수폭", "m", null], ["leak_l", "누수길이", "m", null], ["ar_b", "범위 가로", "m", null], ["ar_l", "범위 세로", "m", null],
    ["dmg_b", "범위 B", "mm", null], ["dmg_d", "범위 D", "mm", null], ["gap_w", "이격폭", "mm", null], ["gap_l", "이격길이", "m", null],
    ["rebar_l", "노출길이", "mm", null], ["rb_b", "B(노출폭)", "m", null], ["rb_d", "D(노출길이)", "m", null], ["cm_b", "B", "m", null], ["cm_d", "D", "m", null], ["cx_b", "B", "mm", null], ["cx_d", "D", "mm", null], ["ea", "개소", "EA", null],
    ["shape", "균열형태", "", ["수직", "수평", "경사", "망상", "기타"]], ["ckind", "종류", "", null],
    ["progress", "진행성", "", ["없음", "있음", "관찰필요"]], ["trace", "흔적", "", ["있음", "없음"]]] },
  // (v2.75) 장비조사 = 시험마다 번호(등록) · 입력 · 촬영 — 도면엔 'PH-10 / CO-10' 처럼 표시
  "장비조사": { color: "#2563eb", equip: true, size: false, length: false, rebar: false, exist: false, fields: [] },
  "하중조사": { color: "#0f766e", area: true, size: false, length: false, rebar: false, exist: false, fields: [
    ["use", "실 용도", "", null], ["fin", "바닥 마감", "", null], ["fin_t", "마감 두께", "mm", null],
    ["ceil", "천장", "", null], ["ceil_h", "천장고", "m", null], ["part", "칸막이", "", ["없음", "가동 경량칸막이", "조적·고정벽"]],
    ["equip", "설비·장비", "", ["없음", "있음(경량)", "있음(중량)"]]] },
  // (v2.125) 기울기 · 부동침하 — 도면에 선(rec.line)으로 그림 (js/tiltsettle.js)
  "기울기": { color: "#be185d", line: true, size: false, length: false, rebar: false, exist: false, fields: [
    ["way", "검측법", "", null], ["L", "수평거리 L", "m", null], ["hH", "높이 H", "m", null], ["hH2", "높이 H₂", "m", null], ["hD", "변위 δ", "mm", null], ["thH", "θH", "°", null], ["thL", "θL", "°", null], ["thd", "θd", "°", null], ["slope", "기울기", "", null], ["grade", "등급", "", null]] },
  "부동침하": { color: "#0e7490", line: true, size: false, length: false, rebar: false, exist: false, fields: [
    ["npt", "측정점", "개", null], ["diff", "높이차(최대−최소)", "mm", null], ["slope", "최대 기울기", "", null], ["grade", "등급", "", null]] },
  "기타": { color: "#64748b", size: false, length: false, rebar: false, exist: false, fields: [
    ["item", "구분", "", ["외관", "마감", "설비", "누수흔적", "변형", "기타"]], ["desc", "내용", "", null]] },
};
// ---- 장비조사 시험 목록 (v2.97: '장비조사 목록.pdf' 순서 · 약어 · 측정값) — PC survey.py EQUIP_TYPES 와 같게
//   c    = 저장 열쇠 (파일 안에서 쓰는 이름 — 예전 기록을 그대로 읽으려고 바꾸지 않음. 화면에는 나오지 않음)
//   code = 입력표에 보이는 약어 (없으면 c)   mark = 도면 · 사진 이름 표시 'CRD-01' (없으면 code)
//          주의: 열쇠 CT = 도막두께(DFT), 화면의 CT = 코어 압축강도(열쇠 CS)
//   rows = 여러 번 재는 칸 {nm: 줄 이름, cols: [[키, 이름, 단위, {text 글자, neg 음수}]]} — '0.2, 0.3' 처럼 쉼표로 이어 저장 (빈 칸 = -)
//   f    = 한 번 적는 칸 [키, 이름, 단위, 고르기, {own 고르기+직접, text 글자, neg 음수, when 보일 때, calc 자동 계산, auto 비우면 자동, s 목록 앞글자, old 예전 기록에만}]
//   legacy = 목록에서 뺀 시험 (예전 기록에 있을 때만 보임)
const EQUIP_TYPES = [
  { c: "DS", g: "공통", k: "부재검측", t: "부재검측", panel: true, f: [["mat", "구조", ""], ["sec", "형강", ""]] },      // 부재유무 · 부재명 · 치수 = 기록 자체
  { c: "RC", g: "RC", k: "철근탐사", t: "철근탐사 시험", panel: true, f: [["cover", "피복 두께", "mm"]] },              // 부재명 · 찾기 · 철근 = 기록 자체
  { c: "SH", g: "RC", k: "반발경도", t: "반발경도 시험", f: [["r", "평균 반발경도", "R"], ["ang", "타격 각도", "°", ["0", "+90", "-90", "+45", "-45"]], ["fc", "추정 강도", "MPa"]] },
  { c: "PH", g: "RC", k: "중성화", t: "중성화 시험", f: [["d", "중성화 깊이", "mm"], ["cover", "피복 두께", "mm"]] },
  // (v2.102) 추정 강도 = 시설물 안전점검 · 정밀안전진단 세부지침의 초음파속도법 식 (V = 평균 전달속도 km/s)
  { c: "UPV", g: "RC", k: "초음파속도", nm: "초음파\u200b속도", t: "초음파 전달속도시험", rows: { nm: "측점", cols: [["L", "전달거리", "mm"], ["T", "전달시간", "μs"]] },
    f: [["V", "측점별 전달속도", "km/s", null, { calcRow: (r) => eqRnd(eqVel(r), 2) }],
      ["fm", "추정식", "", ["일본건축학회", "일본재료학회"], { def: "일본건축학회" }],
      ["fc", "추정 강도", "MPa", null, { calc: (n, rows, v) => eqUpvFc(rows, v.fm), s: "추정 " }]],
    note: "일본건축학회 (215V − 620) × 0.098 · 일본재료학회 (102V − 117) × 0.098   (V = 평균 전달속도 km/s, 결과 MPa)" },
  { c: "CL", g: "RC", k: "염화물", t: "염화물 함유량", f: [["loc", "시료 위치", "", null, { text: 1, s: "" }]] },
  { c: "CS", code: "CT", g: "RC", k: "코어강도", t: "코어 압축강도시험", f: [["core", "코어 직경", "mm", ["75", "100", "150"], { own: 1, s: "Ø" }], ["h", "코어 높이", "mm", null, { s: "H" }],
    ["fc", "압축강도", "MPa", null, { old: 1 }]] },
  { c: "CG", code: "CW", g: "RC", k: "균열폭", t: "균열폭 측정", rows: { nm: "측점", cols: [["w", "균열폭", "mm"]] },
    f: [["wmax", "최대 균열폭", "mm", null, { calc: (n) => eqMax(n("w")), s: "최대 " }], ["prev", "지난번 최대 균열폭 (반복 측정 시)", "mm"],
      ["dw", "균열폭 변화량", "mm", null, { neg: 1, calc: (n) => eqDiff(eqMax(n("w")), n("prev")[0]), s: "변화 " }], ["gauge", "계측기", "", null, { old: 1 }]] },
  { c: "CO", code: "HCP", g: "RC", k: "철근부식도", nm: "철근\u200b부식도", t: "철근 부식도 시험", rows: { nm: "측점", cols: [["mv", "측정값", "mV", { neg: 1 }]] },
    f: [["grade", "부식 등급", "", null, { old: 1 }]], sum: ["mv"] },
  { c: "CD", mark: "CRD", g: "RC", k: "균열깊이", t: "균열깊이 조사", rows: { nm: "측점", cols: [["d", "균열깊이", "mm"], ["gap", "탐촉자 간격", "mm"], ["us", "전달시간", "μs"]], note: "탐촉자 간격 · 전달시간은 초음파법일 때만 적습니다" },
    f: [["w", "균열 폭", "mm", null, { old: 1 }]], sum: ["d"] },
  { c: "MT", g: "강구조", k: "자분탐상", t: "용접부 자분탐상", rows: { nm: "지시", cols: [["pos", "위치", "", { text: 1 }], ["len", "길이", "mm"], ["wid", "폭", "mm"]] },
    f: [["n", "지시 수", "개", null, { auto: (n, cnt) => cnt, s: "지시 " }]] },
  { c: "PT", g: "강구조", k: "침투탐상", t: "용접부 침투탐상", rows: { nm: "지시", cols: [["pos", "위치", "", { text: 1 }], ["len", "길이", "mm"], ["wid", "폭", "mm"], ["dia", "지름", "mm"]], note: "길이 · 폭 또는 지름 중 맞는 쪽만 적습니다" },
    f: [["n", "지시 수", "개", null, { auto: (n, cnt) => cnt, s: "지시 " }], ["res", "결과", "", null, { old: 1 }]] },
  { c: "UT", g: "강구조", k: "초음파탐상", nm: "초음파\u200b탐상", t: "용접부 초음파탐상", rows: { nm: "지시", cols: [["bp", "빔 진행거리", "mm"], ["pos", "지시 위치", "mm"], ["dep", "깊이", "mm"], ["len", "지시길이", "mm"],
    ["eh", "에코 높이", "%"], ["db", "기준 대비 차이", "dB", { neg: 1 }]], note: "에코 높이(화면 높이 대비 %) 또는 기준 대비 차이(dB) 중 하나만 적어도 됩니다" }, f: [], sum: ["len", "eh", "db"] },
  { c: "VT", g: "강구조", k: "용접육안", t: "용접부 육안검사", f: [["wl", "용접길이", "mm", null, { s: "용접 " }], ["bw", "비드 폭", "mm"], ["rh", "덧살 높이", "mm"], ["uc", "언더컷 깊이", "mm"],
    ["leg", "다리길이 (필릿용접 시)", "mm"], ["n", "관찰된 결함 수", "개", null, { s: "결함 " }]] },
  { c: "BT", g: "강구조", k: "볼트토크", t: "볼트 토크검사", rows: { nm: "볼트", cols: [["tq", "검사 토크", "N·m"]] },
    f: [["avg", "평균 검사 토크", "N·m", null, { calc: (n) => eqAvg(n("tq")), s: "평균 " }], ["ref", "기준 토크 (있는 경우)", "N·m"],
      ["dt", "기준과 차이", "N·m", null, { calc: (n) => eqDiff(eqAvg(n("tq")), n("ref")[0]) }], ["dp", "편차율", "%", null, { calc: (n) => eqPct(eqAvg(n("tq")), n("ref")[0]), s: "편차 " }]] },
  { c: "CT", code: "DFT", g: "강구조", k: "도막두께", t: "도막두께 측정", rows: { nm: "측점", cols: [["t1", "1회", "㎛"], ["t2", "2회", "㎛"], ["t3", "3회", "㎛"]], note: "측점마다 3개소를 재면 평균값이 자동으로 나옵니다" },
    f: [["t", "측점 평균", "㎛", null, { calcRow: (r) => eqAvg([r.t1, r.t2, r.t3].map(eqNum).filter((x) => x != null)), s: "평균 " }], ["req", "기준 두께", "㎛", null, { old: 1 }]] },
  { c: "FP", code: "FPT", g: "강구조", k: "내화피복", t: "내화피복 두께 측정", rows: { nm: "측점", cols: [["t", "피복 두께", "mm"]] },
    f: [["avg", "평균 두께", "mm", null, { calc: (n) => eqAvg(n("t")), s: "평균 " }], ["min", "최소 두께", "mm", null, { calc: (n) => eqMin(n("t")), s: "최소 " }], ["req", "기준 두께", "mm", null, { old: 1 }]] },
  { c: "SC", g: "강구조", k: "강재부식", t: "강재 부식 조사", rows: { nm: "측점", cols: [["t", "잔존 두께", "mm"]] },
    f: [["cl", "부식 범위 길이", "mm"], ["cw", "부식 범위 폭", "mm"], ["ar", "부식 면적", "m²", null, { auto: (n) => { const a = n("cl")[0], b = n("cw")[0]; return a && b ? eqRnd(a * b / 1e6, 4) : null; }, s: "부식 " }],
      ["t0", "원두께 (확인 시)", "mm"], ["dt", "두께 감소량 (최소 잔존 두께 기준)", "mm", null, { calc: (n) => eqDiff(n("t0")[0], eqMin(n("t"))) }],
      ["dr", "감소율", "%", null, { calc: (n) => { const p = eqPct(eqMin(n("t")), n("t0")[0]); return p == null ? null : eqRnd(-p, 1); }, s: "감소 " }]] },
  { c: "SDS", code: "DS", g: "강구조", legacy: true, k: "강재규격", t: "강재 규격 조사", f: [["shape", "종류", "", ["형강", "강판", "강관"], { def: "형강" }],
    ["H", "높이 H", "mm", null, { when: (v) => v.shape === "형강" }], ["B", "폭 B", "mm", null, { when: (v) => v.shape === "형강" }], ["tw", "웨브 두께 tw", "mm", null, { when: (v) => v.shape === "형강" }], ["tf", "플랜지 두께 tf", "mm", null, { when: (v) => v.shape === "형강" }],
    ["pt", "강판 두께", "mm", null, { when: (v) => v.shape === "강판" }], ["od", "강관 외경", "mm", null, { when: (v) => v.shape === "강관" }], ["pth", "강관 두께", "mm", null, { when: (v) => v.shape === "강관" }]],
    sumf: (v) => (v.shape === "강판" ? (v.pt ? `강판 ${v.pt}mm` : "") : v.shape === "강관" ? (v.od || v.pth ? `강관 ${v.od || "?"}×${v.pth || "?"}` : "") : ["H", "B", "tw", "tf"].some((k) => v[k]) ? `형강 ${["H", "B", "tw", "tf"].map((k) => v[k] || "?").join("×")}` : "") },
  { c: "ST", g: "강구조", k: "강재강도", t: "강재 강도시험", f: [["loc", "시료 위치", "", null, { text: 1, s: "" }]] },
  { c: "TM", g: "강구조", legacy: true, k: "판두께", t: "판두께 측정", f: [["t", "측정 두께", "mm"], ["nom", "공칭 두께", "mm"]] },
];
const EQUIP_BY = Object.fromEntries(EQUIP_TYPES.map((t) => [t.c, t]));
const eqCode = (t) => t.code || t.c, eqMark = (t) => t.mark || t.code || t.c;      // 표의 약어 · 도면 표시
// (v2.111) 부재검측 도면 표시 = 구조(RC · 철골 · SRC)와 상관없이 DS-01, 번호도 하나로 이어서 (v2.102 의 RC-DS · S-DS · SRC-DS 를 없앰)
// 그 시험의 번호 글자들 (부재검측은 예전 '강재규격'(SDS)도 같은 번호 묶음)
function eqNosIn(eq, code) {
  if (!eq) return []; return code === "DS" || code === "SDS" ? [(eq.DS || {}).no, (eq.SDS || {}).no] : [(eq[code] || {}).no];
}
// 초음파: 전달속도 km/s = mm ÷ μs · 추정 강도 MPa (평균 속도, 0 이하면 없음)
function eqVel(r) { const L = eqNum(r.L), T = eqNum(r.T); return L > 0 && T > 0 ? L / T : null; }
function eqUpvFc(rows, fm) { const a = rows.map(eqVel).filter((x) => x != null); if (!a.length) return null; const V = a.reduce((p, x) => p + x, 0) / a.length;
  const f = (fm === "일본재료학회" ? 102 * V - 117 : 215 * V - 620) * 0.098; return f > 0 ? eqRnd(f, 1) : null; }
// 계산 도우미 (값이 없으면 null)
function eqNum(x) { const s = String(x == null ? "" : x).trim(); if (!s || s === "-") return null; const n = Number(s); return Number.isFinite(n) ? n : null; }
function eqRnd(x, d = 3) { return x == null ? null : +x.toFixed(d); }
function eqMax(a) { return a.length ? Math.max(...a) : null; }
function eqMin(a) { return a.length ? Math.min(...a) : null; }
function eqAvg(a) { return a.length ? eqRnd(a.reduce((p, x) => p + x, 0) / a.length, 1) : null; }
function eqDiff(a, b) { return a == null || b == null ? null : eqRnd(a - b); }
function eqPct(a, b) { return a == null || !b ? null : eqRnd((a - b) / b * 100, 1); }
// 측점 줄 ↔ 저장 글자: [{w:"0.2"},{w:"0.3"}] ↔ {w:"0.2, 0.3"} (빈 칸 = "-")
function eqRowsOf(t, v) {
  const L = t.rows.cols.map(([k]) => (v[k] == null || v[k] === "" ? [] : String(v[k]).split(/\s*,\s*/).map((x) => (x === "-" ? "" : x))));
  return Array.from({ length: Math.max(0, ...L.map((a) => a.length)) }, (_, i) => Object.fromEntries(t.rows.cols.map(([k], j) => [k, L[j][i] || ""])));
}
function eqRowsTo(t, rows, v) {
  const R = rows.filter((r) => t.rows.cols.some(([k]) => r[k]));
  for (const [k] of t.rows.cols) { if (R.some((r) => r[k])) v[k] = R.map((r) => r[k] || "-").join(", "); else delete v[k]; }
  return R;
}
// 자동 계산 칸 채우기: calc · calcRow = 늘 계산값, auto = 손으로 적지 않았을 때만 (own = 손으로 적은 키)
function eqCompute(t, v, rows, typed) {
  const n = (k) => { const c = t.rows && t.rows.cols.some((x) => x[0] === k); return (c ? rows.map((r) => r[k]) : [v[k]]).map(eqNum).filter((x) => x != null); };
  const cnt = rows.length || null;
  for (const [k, , , , o] of t.f) { if (!o) continue;
    let r;
    if (o.calcRow) { const a = rows.map((x) => o.calcRow(x)); r = a.some((x) => x != null) ? a.map((x) => (x == null ? "-" : x)).join(", ") : null; }
    else if (o.calc) r = o.calc(n, rows, v);
    else if (o.auto && !typed.has(k)) r = o.auto(n, cnt);
    else continue;
    if (r == null) delete v[k]; else v[k] = String(r); }
  return v;
}
// 번호 '1' → '01', '39,40' 그대로
function eqNoTxt(no) { return String(no || "").split(/[,\s]+/).filter(Boolean).map((x) => (/^\d$/.test(x) ? "0" + x : x)).join(","); }
// 도면 표시 글자 ['PH-10', 'CO-10' …] (등록한 시험만)
function eqLabels(rec) {
  const eq = ((rec || {}).fields || {}).eq; if (!eq) return [];
  return EQUIP_TYPES.filter((t) => eq[t.c] && eq[t.c].no).map((t) => `${eqMark(t)}-${eqNoTxt(eq[t.c].no)}`);
}
// (v2.113) 번호는 도면마다 1번부터 — 지금 도면(촬영 목록에서는 그 기록의 도면)과 그 도면에 딸린 전개도의 기록들
function numSheet() { return S.photoSheet || S.sheet; }
// 전개도는 평면도 번호를 이어서 씀: Map(도면 id → 번호를 같이 쓰는 묶음 = 평면도 id)
function numGroups() {
  const L = q("SELECT id, origin FROM sheets"), dv = new Map(), out = new Map();
  for (const s of L) { try { const d = (JSON.parse(s.origin || "{}") || {}).dev; if (d) dv.set(s.id, d); } catch (e) { /* 보통 도면으로 */ } }
  for (const s of L) {
    const d = dv.get(s.id); let p = null;
    if (d) {                                           // 구간 표시(mk)를 그린 도면이 평면도 — 팀원 파일은 도면 번호(parent)가 다를 수 있음
      const m = (d.mk || [])[0], r = m && q("SELECT sheet_id FROM sketches WHERE uid=?", [m])[0]; p = r ? r.sheet_id : d.parent;
      if (dv.has(p) || !L.some((x) => x.id === p)) p = null;
    }
    out.set(s.id, p == null ? s.id : p);
  }
  return out;
}
function numIds() { const sh = numSheet(); if (!sh) return []; const G = numGroups(), g = G.get(sh.id); return [...G].filter(([, v]) => v === g).map(([id]) => id); }
function numRecs() {
  const sh = numSheet(); if (!sh) return S.recs;
  const m = new Map(), ids = numIds();
  try { for (const r of q(`SELECT uid, rec FROM surveys WHERE deleted=0 AND sheet_id IN (${ids.map(() => "?").join(",")})`, ids)) m.set(r.uid, JSON.parse(r.rec)); } catch (e) { /* ignore */ }
  if (S.sheet && ids.includes(S.sheet.id)) for (const r of S.recs) m.set(r.uid, r);
  return [...m.values()];
}
function eqNums(recs, code) {
  const out = new Set();
  for (const r of recs) for (const no of eqNosIn((r.fields || {}).eq, code)) for (const x of String(no || "").split(/[,\s]+/)) { const n = parseInt(x); if (n > 0) out.add(n); }
  return out;
}
// 그 시험의 다음 번호 (이 도면의 가장 큰 번호 + 1)
function eqNextNo(code) { return Math.max(0, ...eqNums(S.edit ? [...numRecs(), S.edit] : numRecs(), code)) + 1; }
// (v2.78) 그 시험에서 쓰지 않은 번호 (1 ~ 가장 큰 번호 사이, 지워서 빠진 번호)
function eqMissing(code) {
  const used = eqNums(numRecs(), code), mx = Math.max(0, ...used), out = [];
  for (let n = 1; n < mx; n++) if (!used.has(n)) out.push(n);
  return out;
}
function eqVals(t, v, rec) {
  if (t.c === "DS" && rec) {                          // (v2.78) 부재검측 = 구조 · 부재명 · 치수/형강 · 부재유무
    const sz = memSizeTxt(rec);
    return [v.mat, rec.name, v.mat !== "철골" ? sz : "", v.mat && v.mat !== "RC" ? v.sec : "", rec.exist && rec.exist !== "존재" ? rec.exist : ""].filter(Boolean);
  }
  if (t.c === "RC" && rec) return [v.cover ? `피복 ${v.cover}mm` : "", Object.values(rec.rebar || {}).some(Boolean) ? "철근 입력" : ""].filter(Boolean);
  if (t.sumf) { const s = t.sumf(v); return s ? [s] : []; }                 // (v2.97) 강재 규격 = '형강 400×200×8×13'
  const all = [...(t.rows ? t.rows.cols : []), ...t.f].filter(([k]) => v[k] !== undefined && v[k] !== ""), o = (x) => (Array.isArray(x[3]) ? x[4] : x[4] || x[3]) || {};
  const main = all.filter((x) => (t.sum || []).includes(x[0]) || o(x).s !== undefined);      // 목록 · 버튼에는 대표 값만 (없으면 있는 값 모두)
  return (main.length ? all.filter((x) => main.includes(x) || o(x).old) : all).map((x) => `${o(x).s || ""}${v[x[0]]}${x[2] && !/^[A-Z]$/.test(x[2]) ? x[2] : ""}`);
}
function eqSummary(rec) {
  const eq = ((rec || {}).fields || {}).eq || {};
  return EQUIP_TYPES.filter((t) => eq[t.c] && eq[t.c].no).map((t) => { const vs = eqVals(t, eq[t.c].v || {}, rec);
    return `${eqMark(t)}-${eqNoTxt(eq[t.c].no)}${vs.length ? " " + vs.join(t.panel ? " " : "/") : ""}`; }).join(" · ");
}
// (v2.78) 장비조사 › 부재검측(DS) · 철근탐사(RC) 입력 칸 — 예전 '부재검측' 입력창의 부재유무 · 부재명 · 치수 · 찾기 · 철근을 그대로
//   값은 기록 자체(exist · name · size_b/h · rebar)에 — 일람표 [찾기] · 지금부재로 · PC 부재 비교가 그대로 씀
//   DS: 구조 RC / 철골 / SRC (eq.DS.v.mat) · 철골 · SRC 는 형강(eq.DS.v.sec)  /  RC: 피복 두께(eq.RC.v.cover)
// (v2.79) 형강 고르기: 종류(H형강 · 각형강관 · 원형강관 · 강봉 · ㄱ · ㄷ · 립ㄷ) → 치수 목록 (+ 직접입력)
const STEEL_CATS = [
  { k: "H형강", p: "H-", ex: "H-400×200×8×13", l: ["H-100×100×6×8", "H-125×125×6.5×9", "H-150×75×5×7", "H-150×150×7×10", "H-175×175×7.5×11", "H-194×150×6×9",
    "H-200×100×5.5×8", "H-200×200×8×12", "H-248×124×5×8", "H-250×125×6×9", "H-244×175×7×11", "H-250×250×9×14", "H-298×149×5.5×8", "H-300×150×6.5×9",
    "H-294×200×8×12", "H-300×300×10×15", "H-346×174×6×9", "H-350×175×7×11", "H-340×250×9×14", "H-350×350×12×19", "H-396×199×7×11", "H-400×200×8×13",
    "H-390×300×10×16", "H-400×400×13×21", "H-428×407×20×35", "H-446×199×8×12", "H-450×200×9×14", "H-440×300×11×18", "H-496×199×9×14", "H-500×200×10×16",
    "H-488×300×11×18", "H-596×199×10×15", "H-600×200×11×17", "H-588×300×12×20", "H-700×300×13×24", "H-800×300×14×26", "H-900×300×16×28"] },
  { k: "각형강관", p: "□-", ex: "□-300×300×12", l: ["□-100×100×6", "□-125×125×6", "□-150×150×6", "□-150×150×9", "□-200×200×9", "□-200×200×12", "□-250×250×9",
    "□-250×250×12", "□-300×300×9", "□-300×300×12", "□-350×350×12", "□-400×400×12", "□-400×400×16", "□-450×450×16", "□-500×500×19",
    "□-150×100×6", "□-200×100×6", "□-250×150×9", "□-300×200×9"] },
  { k: "원형강관", p: "P-", ex: "P-216.3×6.0", l: ["P-101.6×4.2", "P-114.3×4.5", "P-139.8×4.5", "P-165.2×5.0", "P-190.7×5.3", "P-216.3×6.0", "P-267.4×6.6",
    "P-318.5×6.9", "P-355.6×7.9", "P-406.4×9.5", "P-457.2×9.5", "P-508.0×12.0", "P-609.6×12.0"] },
  { k: "강봉", p: "RB-Ø", ex: "RB-Ø22", l: ["RB-Ø16", "RB-Ø19", "RB-Ø22", "RB-Ø25", "RB-Ø28", "RB-Ø32", "RB-Ø36"] },
  { k: "ㄱ형강", p: "L-", ex: "L-100×100×10", l: ["L-50×50×6", "L-65×65×6", "L-75×75×6", "L-75×75×9", "L-90×90×7", "L-90×90×10", "L-100×100×7", "L-100×100×10",
    "L-120×120×8", "L-130×130×9", "L-150×150×12"] },
  { k: "ㄷ형강", p: "C-", ex: "C-150×75×6.5×10", l: ["C-75×40×5×7", "C-100×50×5×7.5", "C-125×65×6×8", "C-150×75×6.5×10", "C-200×80×7.5×11", "C-200×90×8×13.5",
    "C-250×90×9×13", "C-300×90×9×13", "C-380×100×10.5×16"] },
  { k: "립ㄷ형강", p: "C-", ex: "C-100×50×20×2.3", l: ["C-100×50×20×2.3", "C-125×50×20×2.3", "C-150×50×20×2.3", "C-150×65×20×2.3", "C-200×75×20×2.3"] },
];
function steelCatOf(sec, hint) {
  if (hint && STEEL_CATS.some((c) => c.k === hint)) return hint;
  const c = STEEL_CATS.find((x) => x.l.includes(sec)) || STEEL_CATS.find((x) => sec && sec.startsWith(x.p)); return c ? c.k : "";
}
function steelPick(cur, curCat, done) {
  overlay((b, close) => {
    let cat = null, typing = false;
    const render = () => {
      b.innerHTML = "";
      if (!cat) {                                     // 1단계 = 형강 종류
        const now = steelCatOf(cur, curCat);
        b.append(el("h3", {}, "형강 종류"), el("div", { class: "st-cats" }, STEEL_CATS.map((c) => el("button", { class: "st-cat" + (now === c.k ? " on" : ""),
          onclick: () => { cat = c; typing = false; render(); } }, el("b", {}, c.k), el("small", {}, c.ex))),
          el("button", { class: "st-cat", onclick: () => { cat = { k: "직접입력", p: "", l: [] }; typing = true; render(); } }, el("b", {}, "직접입력"), el("small", {}, "다른 형강 · 조립"))),
          el("div", { class: "btns" }, cur ? el("button", { class: "b danger", onclick: () => { close(); done("", ""); } }, "지우기") : "", el("span", { class: "sp" }),
            el("button", { class: "b gray", onclick: close }, "취소")));
        return;
      }
      const inp = el("input", { type: "text", class: "st-in", value: cur && (cat.k === "직접입력" || cur.startsWith(cat.p)) ? cur : cat.p, placeholder: cat.ex || "형강 치수" });
      const ok = () => { const v = inp.value.trim(); if (!v || v === cat.p) return; close(); done(v, cat.k); };
      inp.addEventListener("keydown", (ev) => { if (ev.key === "Enter") ok(); });
      b.append(el("h3", {}, `${cat.k} — 치수`),
        cat.l.length ? el("div", { class: "chips st-list" }, cat.l.map((x) => el("button", { class: "chip" + (x === cur ? " on" : ""), onclick: () => { close(); done(x, cat.k); } }, x)),
          el("button", { class: "chip st-own" + (typing ? " on" : ""), onclick: () => { typing = true; render(); } }, "✎ 직접입력")) : "",
        typing ? el("div", { class: "inrow st-inrow" }, inp, el("button", { class: "b edit", onclick: ok }, "확인")) : "",
        el("div", { class: "btns" }, el("button", { class: "b gray", onclick: () => { cat = null; render(); } }, "‹ 종류"), el("span", { class: "sp" }),
          el("button", { class: "b gray", onclick: close }, "취소")));
      if (typing) setTimeout(() => { inp.focus(); const n = inp.value.length; inp.setSelectionRange(n, n); }, 60);
    };
    render();
  });
}
// (v2.79) 부재 치수: 슬래브 · 바닥 · 내력벽 · 벽체 = 두께만, 조적벽 = 0.5B · 1.0B … + 두께 (두께는 size_b, 조적 = fields.mw)
const THK_KINDS = { 슬래브: [120, 150, 180, 200, 210, 250, 300], 바닥: [120, 150, 180, 200, 210, 250, 300], 내력벽: [150, 180, 200, 250, 300, 350, 400], 벽체: [150, 180, 200, 250, 300, 350, 400] };
const MW_BRICK = { "0.5B": "90", "1.0B": "190", "1.5B": "290", "2.0B": "390" };
function memSizeKind(r) { const k = nameParts3(r || {})[0]; return k === "조적벽" ? "mw" : THK_KINDS[k] ? "thk" : ""; }
function memSizeTxt(r) {
  const sk = memSizeKind(r), f = r.fields || {};
  if (sk === "mw") return [f.mw, r.size_b ? `THK${r.size_b}` : ""].filter(Boolean).join(" ");
  if (sk === "thk") return r.size_b ? `THK${r.size_b}` : "";
  return r.size_b || r.size_h ? `${r.size_b || "?"}×${r.size_h || "?"}` : "";
}
function memSizeRow(rec, vbtn) {
  const sk = memSizeKind(rec), k = nameParts3(rec)[0];
  if (sk === "thk") return el("div", { class: "row" }, el("div", { class: "lab" }, "두께"), vbtn("size_b", { title: `${k} 두께`, choices: THK_KINDS[k].map(String) }));
  if (sk === "mw") return el("div", { class: "row two" }, el("div", { class: "lab" }, "두께"),
    vbtn("mw", { field: true, title: "조적벽 (벽돌 쌓기)", unit: "", choices: Object.keys(MW_BRICK) }), el("div", { class: "x" }, "/"), vbtn("size_b", { title: "조적벽 두께", choices: Object.values(MW_BRICK) }));
  return el("div", { class: "row two" }, el("div", { class: "lab" }, "치수"), vbtn("size_b"), el("div", { class: "x" }, "X"), vbtn("size_h"));
}
function eqMemberPanel(rec, code, editing, ro, vbtn) {
  const t = EQUIP_BY[code], ev = ((((rec.fields || {}).eq || {})[code]) || {}).v || {}, can = editing && !ro;
  const setV = (k, v) => { if (!beginEdit()) return; const E = (S.edit.fields = S.edit.fields || {}).eq = S.edit.fields.eq || {}; const x = E[code] = E[code] || {};
    x.v = x.v || {}; if (v === "" || v == null) delete x.v[k]; else x.v[k] = v; if (!x.no) x.no = String(eqNextNo(code)); renderForm(); draw(); };
  // (v2.111) 구조를 바꿔도 번호는 그대로
  const setMat = (m) => setV("mat", m);
  const no = ((((rec.fields || {}).eq || {})[code]) || {}).no;
  const pan = el("div", { class: "eq-panel" }, el("div", { class: "eq-ph" }, el("b", {}, `${eqMark(t)}${no ? "-" + eqNoTxt(no) : ""}`), el("span", {}, t.t),
    el("button", { class: "eq-pclose", onclick: () => { S.eqPanel = null; renderForm(); } }, "닫기 ▲")));
  const prow = (label, ...vals) => pan.append(el("div", { class: vals.length > 1 ? "row two" : "row" }, el("div", { class: "lab" }, label), ...vals));
  const [mk, mc, mn] = nameParts3(rec), cls = "val" + (editing ? "" : " dim");
  const nameRow = el("div", { class: "row three" }, el("div", { class: "lab" }, "부재명"),
    el("button", { class: cls, onclick: () => pick("mkind", { choices: MEMBER_KINDS }) }, mk || "종류"),
    el("button", { class: cls, onclick: () => pick("mcode", { choices: ["C", "G", "B", "S", "W", "MW", "TG", "CG", "FG", "SB"] }) }, mc || "기호"),
    el("button", { class: cls, onclick: () => pick("mnum", { choices: ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"] }) }, mn || "번호"));
  const findBtn = el("button", { class: "find-btn" + (ro ? " dim" : ""), onclick: () => { if (ro) return; if (window.SVW) SVW.openFind(); } }, "찾기");
  if (code === "DS") {
    const mat = ev.mat || "RC";
    const seg = el("div", { class: "eq-mat" }, ["RC", "철골", "SRC"].map((m) => el("button", { class: (mat === m ? "on" : "") + (can ? "" : " dim"), onclick: () => { if (!ro) setMat(m); } }, m)));
    pan.append(el("div", { class: "row eq-exrow" }, el("div", { class: "lab" }, "부재\n유무"), vbtn("exist"), seg));
    const rows = [nameRow];
    if (mat !== "철골") rows.push(memSizeRow(rec, vbtn));
    pan.append(el("div", { class: "find-wrap" }, el("div", { class: "find-rows" }, ...rows), findBtn));
    if (mat !== "RC") {                               // 철골 · SRC = 형강 (v2.79: 종류 → 치수 목록 · 직접입력)
      const cat = steelCatOf(ev.sec, ev.stype);
      pan.append(el("div", { class: "row" }, el("div", { class: "lab" }, "형강"),
        el("button", { class: "val eq-secbtn" + (can ? "" : " dim") + (ev.sec ? "" : " empty"), onclick: () => { if (!can && !beginEdit()) return;
          steelPick(ev.sec || "", ev.stype || "", (v, k) => { if (!beginEdit()) return; const E = (S.edit.fields = S.edit.fields || {}).eq = S.edit.fields.eq || {};
            const x = E[code] = E[code] || {}; x.v = x.v || {}; if (v) { x.v.sec = v; x.v.stype = k; } else { delete x.v.sec; delete x.v.stype; }
            if (!x.no) x.no = String(eqNextNo(code)); renderForm(); draw(); }); } },
          ev.sec ? [cat ? el("small", { class: "eq-sct" }, cat) : "", ev.sec] : "형강 선택 ›")));
    }
  } else {                                            // RC 철근탐사: 부재명 · 찾기 · 철근 · 피복두께
    pan.append(el("div", { class: "find-wrap" }, el("div", { class: "find-rows" }, nameRow), findBtn));
    prow("철근", el("button", { class: "val" + (editing ? "" : " dim"), onclick: () => rebarGrid() }, Object.values(rec.rebar || {}).some(Boolean) ? "입력됨." : "선택"));
    if (can) pan.append(nuNumRow("피복두께", "mm", ev.cover, [20, 30, 40, 50, 60, 70], (v) => setV("cover", v)));
    else prow("피복두께", el("div", { class: "val dim" }, ev.cover ? `${ev.cover} mm` : "-"));
  }
  return pan;
}
// 장비조사 입력표: 시험 | 코드 | 번호(등록) | 입력 | 촬영 | 촬영본 보기
function equipTable(rec, editing, ro) {
  const eq = ((rec.fields || {}).eq) || {};
  const ed = () => { if (!beginEdit()) return null; S.edit.fields = S.edit.fields || {}; S.edit.fields.eq = S.edit.fields.eq || {}; return S.edit.fields.eq; };
  const box = el("div", { class: "eq-tbl" + (ro ? " ro" : "") });
  let grp = "";
  for (const t of EQUIP_TYPES) {
    if (t.legacy && !eq[t.c]) continue;                            // (v2.97) 목록에서 뺀 시험 = 예전 기록에 있을 때만
    if (t.g !== grp) { grp = t.g; box.append(el("div", { class: "eq-grp" }, { "공통": "공통 (RC · 강구조)", RC: "RC (콘크리트)" }[grp] || grp)); }
    const e = eq[t.c] || {}, nph = (e.ph || []).length, has = !!e.no, vs = eqVals(t, e.v || {}, rec);
    const cam = el("input", { type: "file", accept: "image/*", capture: "environment", multiple: "", style: "display:none" });
    cam.onchange = async (ev) => { const E = ed(); if (!E) return; const x = E[t.c] = E[t.c] || {};
      if (!x.no) x.no = String(eqNextNo(t.c));                      // 촬영하면 등록도 같이 (사진 이름에 번호: 장비조사_SH-01)
      const ids = await addPhotoFiles([...ev.target.files], S.edit, t.c); ev.target.value = "";
      S.edit.photos.push(...ids); x.ph = [...(x.ph || []), ...ids];
      renderForm(); draw(); toast(`${eqMark(t)} 사진 ${ids.length}장 — 저장을 누르세요`); };
    box.append(el("div", { class: "eq-row" + (has ? " on" : "") },
      el("div", { class: "eq-nm" }, t.nm || t.k),
      el("div", { class: "eq-code" }, eqCode(t)),
      el("button", { class: "eq-no" + (has ? " set" : ""), onclick: () => { if (ro) return; eqNoPick(t, e.no, (v) => { const E = ed(); if (!E) return;
        if (v) (E[t.c] = E[t.c] || {}).no = v; else if (E[t.c]) delete E[t.c].no; renderForm(); draw(); }); } }, has ? eqNoTxt(e.no) : "등록"),
      el("button", { class: "eq-in" + (vs.length ? " set" : "") + (t.panel && S.eqPanel === t.c ? " open" : ""), onclick: () => { if (ro) return;
        if (t.panel) {                                 // (v2.78) 부재검측 · 철근탐사 = 아래에 부재검측 입력 칸이 열림
          if (S.eqPanel === t.c) { S.eqPanel = null; renderForm(); return; }
          const E = ed(); if (!E) return; const x = E[t.c] = E[t.c] || {}; if (!x.no) x.no = String(eqNextNo(t.c));
          S.eqPanel = t.c; S.eqPanelFor = S.edit.uid; renderForm(); draw();
          setTimeout(() => { const pn = document.querySelector("#form .eq-panel"); if (pn) pn.scrollIntoView({ block: "start", behavior: "smooth" }); }, 30);
          return;
        }
        eqInput(t, e.v || {}, (vals) => { const E = ed(); if (!E) return;
        const x = E[t.c] = E[t.c] || {}; x.v = vals; if (!x.no && Object.keys(vals).length) x.no = String(eqNextNo(t.c)); renderForm(); draw(); }); } },
        vs.length ? vs.join(" / ") : (e.v && e.v.memo ? "메모 있음" : "입력")),
      el("button", { class: "eq-cam", onclick: () => { if (!ro) cam.click(); } }, "촬영"),
      el("button", { class: "eq-see" + (nph ? "" : " none"), onclick: () => eqPhotos(t, rec, !ro) }, nph ? `촬영본 ${nph}` : "촬영본 보기"),
      cam));
  }
  return box;
}
// 번호 등록: 다음 번호 · 직접 (여러 개 = 쉼표) · 해제
function eqNoPick(t, cur, done) {
  const nx = eqNextNo(t.c);
  overlay((b, close) => {
    const inp = el("input", { type: "text", inputmode: "numeric", value: cur || String(nx), placeholder: "번호 (여러 개 = 39,40)", class: "eq-noin" });
    // (v2.77) 번호 고르기 칩 = 지금 스타일 (누른 번호 강조, 직접 쳐도 맞으면 강조)
    const miss = eqMissing(t.c).filter((n) => String(n) !== String(cur || ""));
    const chips = el("div", { class: "chips" }, [...miss.slice(0, 8), nx, nx + 1].map((n) => el("button", { class: "chip" + (miss.includes(n) ? " miss" : ""), "data-v": String(n), onclick: () => { inp.value = String(n); paint(); } }, `${eqMark(t)}-${eqNoTxt(n)}`)));
    const paint = () => chips.querySelectorAll(".chip").forEach((c) => c.classList.toggle("on", c.dataset.v === inp.value.trim()));
    inp.addEventListener("input", paint); setTimeout(paint, 0);
    b.append(el("h3", {}, `${t.t} (${eqCode(t)}) 번호`), miss.length ? el("p", { class: "small miss-note" }, `빠진 번호 ${miss.length}개 — 주황 버튼을 누르면 그 번호로 채웁니다`) : "",
      chips, inp, el("p", { class: "small" }, "같은 위치에서 여러 번 시험했으면 39,40 처럼 쉼표로"),
      el("div", { class: "btns" }, cur ? el("button", { class: "b danger", onclick: () => { close(); done(""); } }, "등록 해제") : "", el("span", { class: "sp" }),
        el("button", { class: "b gray", onclick: close }, "취소"),
        el("button", { class: "b ok", onclick: () => { const v = inp.value.replace(/\s+/g, "").replace(/[^0-9,A-Za-z-]/g, ""); close(); done(v); } }, "등록")));
    setTimeout(() => { inp.focus(); inp.select(); }, 60);
  });
}
// 시험 값 입력 (시험마다 항목 · 메모) — (v2.97) 측점 줄 [＋ 추가] · 자동 계산(최대 · 평균 · 차이 …)
function eqInput(t, cur, done) {
  overlay((b, close) => {
    const vals = Object.assign({}, cur), typed = new Set(), outs = [], whens = [];
    for (const [k, , , , o] of t.f) { if (o && o.def && !vals[k]) vals[k] = o.def; }
    if (t.c === "CT" && vals.t && !vals.t1 && !vals.t2 && !vals.t3) vals.t1 = vals.t;       // 예전 도막두께(값 1개) → 1회 칸
    let rows = t.rows ? eqRowsOf(t, vals) : [];
    { const a = eqCompute(t, Object.assign({}, vals), rows, typed);                          // 자동값과 다르면 손으로 적은 값
      for (const [k, , , , o] of t.f) if (o && o.auto && vals[k] && vals[k] !== a[k]) typed.add(k); }
    const live = () => { const v = Object.assign({}, vals), R = t.rows ? eqRowsTo(t, rows, v) : []; eqCompute(t, v, R, typed); return v; };
    const paint = () => { const v = live(); for (const f of outs) f(v); for (const [r, w] of whens) r.classList.toggle("hidden", !w(v)); };
    const numIn = (get, set, u, o = {}) => {                       // 숫자 · 글자 칸 (음수 되는 칸은 ± 버튼 — 숫자 자판에 '-' 가 없는 기기)
      const inp = el("input", { type: "text", inputmode: o.text ? "text" : "decimal", value: get() || "", placeholder: o.text ? "" : u || "" });
      const put = () => { set(o.text ? inp.value.replace(/[,，]/g, " ").replace(/\s+/g, " ").trim() : inp.value.trim().replace(/[,，]/g, ".")); paint(); };
      inp.oninput = put;
      return el("div", { class: "eq-u" }, o.neg ? el("button", { type: "button", class: "eq-pm", "aria-label": "음수 · 양수 바꾸기", onclick: () => { const x = inp.value.trim(); inp.value = x.startsWith("-") ? x.slice(1) : "-" + x.replace(/^\+/, ""); put(); inp.focus(); } }, "±") : "", inp, u ? el("span", {}, u) : "");
    };
    const rowBox = el("div", { class: "eq-rows" });
    const paintRows = (focus) => {
      if (!rows.length) rows.push({});
      rowBox.replaceChildren(...rows.map((r, i) => el("div", { class: "eq-rowc" },
        el("div", { class: "eq-rh" }, el("b", {}, `${t.rows.nm} ${i + 1}`), rows.length > 1 ? el("button", { type: "button", class: "eq-rx", "aria-label": `${t.rows.nm} ${i + 1} 지우기`, onclick: () => { rows.splice(i, 1); paintRows(); paint(); } }, "✕") : ""),
        el("div", { class: "eq-rg n" + (t.rows.cols.length > 3 ? "x" : t.rows.cols.length) }, t.rows.cols.map(([k, lab, u, o]) => el("label", {}, t.rows.cols.length > 1 ? el("small", {}, lab) : "", numIn(() => r[k], (x) => { r[k] = x; }, u, o)))))));
      if (focus) { const c = rowBox.lastElementChild; const inp = c && c.querySelector("input"); if (inp) { inp.focus(); c.scrollIntoView({ block: "nearest" }); } }
    };
    if (t.rows) paintRows();
    const top = t.rows ? el("div", { class: "eq-f" }, el("b", {}, t.rows.cols.length > 1 ? `${t.rows.nm}별 측정값` : `${t.rows.nm}별 ${t.rows.cols[0][1]}`), t.rows.note ? el("p", { class: "small" }, t.rows.note) : "", rowBox,
      el("button", { type: "button", class: "b gray eq-add", onclick: () => { rows.push({}); paintRows(true); paint(); } }, `＋ ${t.rows.nm} 추가`)) : "";
    const flds = t.f.map(([k, lab, u, ch, o = {}]) => {
      if (o.old && !vals[k]) return "";                            // 예전 기록에만 있던 칸
      let row;
      if (o.calc || o.calcRow) {                                   // 자동 계산 = 보기만
        const out = el("span", { class: "eq-calc" }); row = el("div", { class: "eq-f eq-auto" }, el("b", {}, lab), out);
        outs.push((v) => { out.textContent = v[k] ? `${v[k]} ${u}` : "-"; }); return row;
      }
      if (ch) {
        const chips = el("div", { class: "chips" }, ch.map((c) => el("button", { type: "button", class: "chip", "data-v": c, onclick: () => { vals[k] = vals[k] === c && !o.def ? "" : c; if (own) own.value = vals[k]; mark(); paint(); } }, c)));
        const mark = () => [...chips.children].forEach((x) => x.classList.toggle("on", x.dataset.v === vals[k]));
        const ownBox = o.own ? numIn(() => vals[k], (x) => { vals[k] = x; mark(); }, u) : "", own = o.own ? ownBox.querySelector("input") : null;
        mark(); row = el("div", { class: "eq-f" }, el("b", {}, lab), chips, ownBox);
      } else {
        const box = numIn(() => (o.auto && !typed.has(k) ? "" : vals[k]), (x) => { vals[k] = x; if (o.auto) { if (x) typed.add(k); else typed.delete(k); } }, u, o);
        if (o.auto) { const inp = box.querySelector("input"); outs.push((v) => { inp.placeholder = !typed.has(k) && v[k] ? `자동 ${v[k]}` : u; }); }
        row = el("div", { class: "eq-f" }, el("b", {}, lab), box);
      }
      if (o.when) whens.push([row, o.when]);
      return row;
    });
    const memo = el("textarea", { rows: 2, placeholder: "메모 (위치 · 상태 · 측정 조건 …)" }, vals.memo || "");
    memo.oninput = () => { vals.memo = memo.value; };
    b.append(el("h3", {}, `${t.t} (${eqCode(t)})`), top, ...flds, t.note ? el("p", { class: "small" }, t.note) : "", el("div", { class: "eq-f" }, el("b", {}, "메모"), memo),
      el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "취소"),
        el("button", { class: "b ok", onclick: () => { close(); const v = live();
          for (const [k, , , , o] of t.f) if (o && o.when && !o.when(v)) delete v[k];
          for (const k of Object.keys(v)) if (v[k] === "" || v[k] == null) delete v[k];
          const defs = t.f.filter((x) => x[4] && x[4].def).map((x) => x[0]);                   // 종류만 있고 값이 없으면 빈 것으로
          if (Object.keys(v).every((k) => defs.includes(k))) for (const k of defs) delete v[k];
          done(v); } }, "입력")));
    paint();
  });
}
// 촬영본 보기 = 그 시험 사진만 (누르면 크게 · 편집 중이면 빼기)
// (v2.76) 장비조사 폼 아래: 시험별 촬영본 줄 (SH-01 반발경도 · 사진들)
function eqPhotoStrips(rec, can) {
  const eq = ((rec.fields || {}).eq) || {}, box = el("div", { class: "eq-strips" }), used = new Set(), getT = () => (beginEdit() ? S.edit : null);
  for (const t of EQUIP_TYPES) {
    const e = eq[t.c]; if (!e || !(e.ph || []).length) continue;
    const row = el("div", { class: "eq-strip" }, el("div", { class: "eq-sh" }, el("b", {}, `${eqMark(t)}-${eqNoTxt(e.no) || "?"}`), el("span", {}, `${t.k} · ${e.ph.length}장`)));
    const g = el("div", { class: "photos" });
    for (const id of e.ph) { used.add(id); g.append(photoCell(rec, id, can, getT, renderForm)); }
    row.append(g); row.onclick = (ev) => { if (!ev.target.closest(".ph")) eqPhotos(t, rec, can); }; box.append(row);
  }
  const rest = (rec.photos || []).filter((id) => !used.has(id));
  if (rest.length) {                                 // 예전 기록: 시험 없이 찍은 사진
    const g = el("div", { class: "photos" });
    for (const id of rest) g.append(photoCell(rec, id, can, getT, renderForm));
    box.append(el("div", { class: "eq-strip" }, el("div", { class: "eq-sh" }, el("b", {}, "기타"), el("span", {}, `시험 없는 사진 ${rest.length}장`)), g));
  }
  if (!box.children.length) box.append(el("p", { class: "small" }, "사진은 시험마다 [촬영] — 이름 도면_장비조사_SH-01, 폴더 장비조사/SH_반발경도/"));
  return box;
}
function eqPhotos(t, rec, can) {
  const e0 = (((rec.fields || {}).eq || {})[t.c]) || {}, ids = e0.ph || [];
  if (!ids.length) { toast(`${eqMark(t)} 촬영본이 없습니다 — [촬영] 을 누르세요`); return; }
  overlay((b, close) => {
    const g = el("div", { class: "eq-gal" });
    for (const id of ids) g.append(photoCell(rec, id, can, () => (beginEdit() ? S.edit : null),
      () => { close(); renderForm(); if (((((S.edit || S.sel).fields || {}).eq || {})[t.c] || {}).ph?.length) eqPhotos(t, S.edit || S.sel, can); }));
    const gal = el("input", { type: "file", accept: "image/*", multiple: "", style: "display:none" });
    gal.onchange = async (ev) => { if (!beginEdit()) return; const x = (S.edit.fields.eq = S.edit.fields.eq || {})[t.c] = S.edit.fields.eq[t.c] || {};
      if (!x.no) x.no = String(eqNextNo(t.c));
      const nids = await addPhotoFiles([...ev.target.files], S.edit, t.c); ev.target.value = "";
      S.edit.photos.push(...nids); x.ph = [...(x.ph || []), ...nids]; close(); renderForm(); draw(); eqPhotos(t, S.edit, can); };
    b.append(el("h3", {}, `${t.t} (${eqMark(t)}${e0.no ? "-" + eqNoTxt(e0.no) : ""}) 촬영본 ${ids.length}장`), g,
      el("div", { class: "btns" }, can ? el("button", { class: "b gray", onclick: () => gal.click() }, "🖼 앨범에서 추가") : "", gal,
        el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "닫기")));
  });
}
// ---- 균열검토: 종류별 번호 (CR1, LK1 …) · 입력 항목
const CRACK_TYPES = [               // 손상종류 8개 (버튼 순서)
  { k: "균열", code: "CR", f: ["crack_w", "crack_l"] }, { k: "누수", code: "LK", f: ["leak_w", "leak_l"] },
  { k: "백화", code: "EF", f: ["ar_b", "ar_l"] }, { k: "철근노출", code: "RB", f: ["rb_b", "rb_d"] },
  { k: "박리/박락", code: "SP", f: ["dmg_b", "dmg_d"] }, { k: "열화", code: "DT", f: ["ar_b", "ar_l"] },
  { k: "이질재이격", code: "SG", f: ["gap_w", "gap_l"] }];       // 8번째 칸 = '다음 ›' (직접 추가한 종류, 최대 8개)
const CRACK_LEGACY = [              // 예전 기록 표시용 (버튼에는 없음)
  { k: "기타", code: "ET", f: [] }, { k: "보 미장균열", code: "PB", f: ["crack_w", "crack_l"] }, { k: "기둥 미장균열", code: "PC", f: ["crack_w", "crack_l"] },
  { k: "벽 미장균열", code: "PW", f: ["crack_w", "crack_l"] }, { k: "파손", code: "DM", f: ["dmg_b", "dmg_d"] }];
const CRACK_BY = Object.fromEntries([...CRACK_TYPES, ...CRACK_LEGACY].map((t) => [t.k, t]));
// ---- 직접 추가한 손상 종류 (고정불량 / PX …) · 종류 칩 (미장 · 개구부 주변 · 이격 …) — 파일(meta)과 이 기기에 같이 저장
const CUSTOM_MAX = 8, CK_DEFAULT = ["미장", "개구부 주변", "이격"];
function lsJ(k, d) { try { const v = JSON.parse(localStorage.getItem(k) || "null"); return v == null ? d : v; } catch (e) { return d; } }
function metaJ(k) { try { return JSON.parse(((typeof S !== "undefined" && S.meta) || {})[k] || "null"); } catch (e) { return null; } }
function keepJ(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* 저장 공간 */ } if (typeof S !== "undefined" && S.db) saveMeta(k, JSON.stringify(v)); }
function customTypes() { const a = metaJ("crack_types") || lsJ("crack_types", []); return Array.isArray(a) ? a.filter((t) => t && t.k).slice(0, CUSTOM_MAX) : []; }
function setCustomTypes(a) { keepJ("crack_types", a.slice(0, CUSTOM_MAX)); refreshCrackBy(); }
function crackKinds() { const a = metaJ("crack_kinds") || lsJ("crack_kinds", CK_DEFAULT.slice()); return Array.isArray(a) ? a.slice() : CK_DEFAULT.slice(); }
function setCrackKinds(a) { keepJ("crack_kinds", [...new Set(a.filter(Boolean))]); }
function isCustomType(k) { return !!(CRACK_BY[k] && CRACK_BY[k].custom); }
function refreshCrackBy() {
  for (const k of Object.keys(CRACK_BY)) if (CRACK_BY[k].custom) delete CRACK_BY[k];
  for (const t of customTypes()) if (!CRACK_BY[t.k]) CRACK_BY[t.k] = { k: t.k, code: t.code, f: ["cm_b", "cm_d"], custom: true };
}
// (v2.105) 직접 추가한 종류의 B · D = m (cm_b · cm_d). 예전에 mm 로 적은 기록(cx_b · cx_d)은 값의 뜻이 바뀌지 않게 mm 그대로 보임
function isOldMm(fl) { const has = (k) => fl[k] !== "" && fl[k] != null; return !!fl && !fl.prev_key && (has("cx_b") || has("cx_d")) && !has("cm_b") && !has("cm_d"); }
// (v2.114) 철근노출 = B(노출폭) · D(노출길이) m. 예전 기록(노출길이 mm)은 입력창을 열 때 D(m) 로 옮김 — 길이는 같음
function rebarNew(fl) {
  if (!fl || fl.ctype !== "철근노출" || fl.prev_key || fl.rebar_l == null || fl.rebar_l === "") return;
  const n = parseFloat(fl.rebar_l); if (!Number.isFinite(n)) return;
  if (fl.rb_d == null || fl.rb_d === "") fl.rb_d = String(+(n / 1000).toFixed(4)); delete fl.rebar_l;
}
function crackF(fl) {
  if (fl && fl.ctype === "철근노출" && fl.rebar_l && !fl.rb_b && !fl.rb_d) return ["rebar_l"];
  const t = CRACK_BY[(fl || {}).ctype]; if (t && !t.custom) return t.f;
  if (fl && (fl.prev_key || isOldMm(fl))) return ["cx_b", "cx_d"];
  return t || (fl && (fl.cm_b || fl.cm_d)) ? ["cm_b", "cm_d"] : [];
}
function oldMmBox(fl, set) {      // 예전 mm 기록 → m 로 바꾸기: 숫자 그대로(처음부터 m 로 적은 경우) / 1000 으로 나누기(정말 mm 로 적은 경우)
  const v = (k, d) => { const n = parseFloat(fl[k]); return Number.isFinite(n) ? String(+(n / d).toFixed(4)) : ""; };
  const b = (t, d) => el("button", { class: "b gray", onclick: () => set({ cm_b: v("cx_b", d), cm_d: v("cx_d", d) }) }, `${t} → ${v("cx_b", d) || "?"} × ${v("cx_d", d) || "?"} m`);
  return el("div", { class: "load-box" }, el("b", {}, "예전에 mm 로 적은 값입니다"), el("small", {}, "m 로 바꾸려면 맞는 쪽을 누르고 저장하세요"),
    el("div", { class: "btns" }, b("숫자 그대로", 1), b("1000 으로 나누기", 1000)));
}
function listOf(v) { return String(v || "").split(",").map((x) => x.trim()).filter(Boolean); }
function toggleIn(v, x) { const a = listOf(v); const i = a.indexOf(x); if (i >= 0) a.splice(i, 1); else a.push(x); return a.join(","); }
function shapeTxt(v) { return listOf(v).join(" 및 "); }                // '수직,수평' → '수직 및 수평'
const CRACK_SHAPES = ["수직", "수평", "경사", "망상", "기타"];
function shapeChips(cur, can, set) {                                  // 형태 — 여러 개 고르기
  return el("div", { class: "sk-chips" }, CRACK_SHAPES.map((c) => el("button", { class: (listOf(cur).includes(c) ? "on" : "") + (can ? "" : " dim"),
    onclick: () => { if (can) set(toggleIn(cur, c)); } }, c)));
}
// ---- 디자인 E (v2.68) — 균열 수정창 종류 머리표시 · 크기 버튼 바로 입력 · 같은 번호 위치별 개소 · 일람표 배근 표 · 균열 추가 단계 표시
function newUI() { return true; }        // 예전 '새 UI (시험)' 켬/끔 자리 — 이제 항상 이 화면 (부르는 곳이 많아 함수는 남김)
// 숫자 칸 + 버튼 (균열폭 0.1 · 0.2 · 0.3 …) — 버튼을 누르면 바로 들어감, 없는 값만 직접 입력
function nuNumRow(lab, unit, val, chips, set) {
  const inp = el("input", { type: "number", class: "nu-num", inputmode: "decimal", step: "any", value: val ?? "" });
  inp.onchange = () => set(inp.value, false);
  return el("div", { class: "row nu-numrow" }, el("div", { class: "lab" }, lab),
    el("div", { class: "nu-numwrap" }, inp, el("span", { class: "nu-unit" }, unit || ""),
      el("div", { class: "nu-chips" }, chips.map((c) => el("button", { class: String(c) === String(val) ? "on" : "", onclick: () => set(String(c), true) }, String(c))))));
}
// (v2.122) 균열폭 = [처음] ~ [최대] — 최대는 선택. 적으면 0.1~0.3 처럼 표시하고 보수방안은 큰 값으로 정함 (PC survey.py crack_width 와 같게)
function crackW(fl) {
  const has = (v) => v !== "" && v != null, a = (fl || {}).crack_w, b = (fl || {}).crack_w2;
  if (!has(b) || (has(a) && +a === +b)) return has(a) ? String(a) : "";
  if (!has(a)) return String(b);
  return +a > +b ? `${b}~${a}` : `${a}~${b}`;
}
//   아래 버튼은 파란 테두리 칸에 들어감. 최대 칸은 처음 누르면 고르기만(키보드 안 뜸), 한 번 더 누르면 직접 입력.  set(칸, 값, 다시 그리기)
function crackWRow(rec, set, nu) {
  const fl = rec.fields || {}, isMax = () => S.cwMax === rec.uid, val = (k) => fl[k] ?? "";
  const mk = (k, max) => {
    const i = el("input", { type: "number", class: (nu ? "nu-num" : "sk-num") + " cw-in", inputmode: "decimal", step: "any", value: val(k), placeholder: max ? "최대" : "", "aria-label": max ? "균열폭 최대 (선택)" : "균열폭" });
    if (nu) i.onchange = () => set(k, i.value, false); else i.oninput = () => set(k, i.value, false);
    i.onclick = () => { if (isMax() !== max) { S.cwMax = max ? rec.uid : null; paint(); } };
    return i;
  };
  const a = mk("crack_w", false), b = mk("crack_w2", true), chips = el("div", { class: nu ? "nu-chips" : "sk-chips" });
  const paint = () => {
    const max = isMax(), k = max ? "crack_w2" : "crack_w", cur = (max ? b : a).value;
    a.classList.toggle("tgt", !max); b.classList.toggle("tgt", max); a.readOnly = max; b.readOnly = !max;
    chips.replaceChildren(...CRACK_CHIPS.crack_w.map((c) => { const on = cur !== "" && +cur === c;
      return el("button", { class: on ? "on" : "", onclick: () => set(k, max && on ? "" : String(c), true) }, String(c)); }));      // 최대는 선택이라 같은 값을 다시 누르면 비움
  };
  paint();
  const pair = el("div", { class: "cw-pair" }, a, el("b", {}, "~"), b, el("small", {}, "최대는 선택"));
  return nu ? el("div", { class: "row nu-numrow cw-row" }, el("div", { class: "lab" }, "균열폭"), el("div", { class: "cw-col" }, pair, chips))
    : el("div", { class: "sk-numrow cw-row" }, el("span", { class: "sk-lab" }, "균열폭 (mm)"), pair, chips);
}
function nuChipRow(lab, val, choices, set) {
  return el("div", { class: "row nu-numrow" }, el("div", { class: "lab" }, lab),
    el("div", { class: "nu-chips wide" }, choices.map((c) => el("button", { class: String(c) === String(val) ? "on" : "", onclick: () => set(val === c ? "" : c) }, c))));
}
function eaInput(cur, can, set) {                                     // 개소(EA) — 빈칸 = 1
  const inp = el("input", { type: "number", class: "sk-num", inputmode: "numeric", min: "1", step: "1", placeholder: "1", value: cur ?? "" });
  if (!can) inp.disabled = true;
  inp.oninput = () => set(inp.value.replace(/[^0-9]/g, ""));
  const step = (d) => { if (!can) return; const n = Math.max(1, (parseInt(inp.value) || 1) + d); inp.value = n === 1 ? "" : String(n); set(inp.value); };   // 한 곳에 같은 균열 여러 개
  return el("div", { class: "sk-numrow" }, el("span", { class: "sk-lab" }, "개소 (EA)"),
    el("button", { type: "button", class: "ea-pm", onclick: () => step(-1) }, "－"), inp, el("button", { type: "button", class: "ea-pm", onclick: () => step(1) }, "＋"),
    el("small", { class: "ea-hint" }, "빈칸 = 1"));
}
function kindRow(cur, can, set) {   // 종류 칩 — 여러 개 · ＋추가 · 좌우 스크롤 · 길게 눌러 끌면 순서 바꾸기 (그냥 떼면 메뉴)
  const sel = listOf(cur), list = crackKinds();
  for (const x of sel) if (!list.includes(x)) list.push(x);
  const wrap = el("div", { class: "ck-scroll" });
  const commit = () => { setCrackKinds([...wrap.querySelectorAll(".ck-chip")].map((b) => b.dataset.k)); };
  const menu = (k) => overlay((b, close) => {
    const i = crackKinds().indexOf(k);
    const mv = (d) => { const a = crackKinds(), j = a.indexOf(k); if (j < 0 || j + d < 0 || j + d >= a.length) return; a.splice(j, 1); a.splice(j + d, 0, k); setCrackKinds(a); close(); set(cur, true); };
    b.append(el("h3", {}, `종류 — ${k}`), el("div", { class: "btns" },
      el("button", { class: "b gray", onclick: () => mv(-1), disabled: i <= 0 ? "" : null }, "◀ 앞으로"),
      el("button", { class: "b gray", onclick: () => mv(1) }, "뒤로 ▶"),
      el("button", { class: "b danger", onclick: () => { setCrackKinds(crackKinds().filter((x) => x !== k)); close(); set(listOf(cur).filter((x) => x !== k).join(","), true); } }, "🗑 목록에서 삭제"),
      el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "닫기")),
      el("p", { class: "small" }, "칩을 길게 누른 채 좌우로 끌어도 순서가 바뀝니다. 목록에서 지워도 이미 고른 기록은 그대로입니다."));
  });
  list.forEach((k) => {
    const btn = el("button", { class: "ck-chip" + (sel.includes(k) ? " on" : "") + (can ? "" : " dim") }, k);
    btn.dataset.k = k;
    let timer = null, drag = false, moved = false, sx = 0, used = false;
    const stopTouch = (ev) => { if (drag) ev.preventDefault(); };
    btn.addEventListener("touchmove", stopTouch, { passive: false });
    const onMove = (ev) => {                       // 끄는 동안은 window 에서 (칩을 옮기면 pointer capture 가 풀림)
      if (!drag) { if (Math.abs(ev.clientX - sx) > 8) { clearTimeout(timer); timer = null; off(); } return; }
      ev.preventDefault();
      if (Math.abs(ev.clientX - sx) > 6) moved = true;
      const chips = [...wrap.querySelectorAll(".ck-chip")].filter((c) => c !== btn);
      const after = chips.find((c) => { const r = c.getBoundingClientRect(); return ev.clientX < r.left + r.width / 2; }) || wrap.querySelector(".ck-add");
      if (btn.nextSibling !== after) wrap.insertBefore(btn, after);
      const r = wrap.getBoundingClientRect();                          // 끝으로 끌면 저절로 스크롤
      if (ev.clientX > r.right - 24) wrap.scrollLeft += 12; else if (ev.clientX < r.left + 24) wrap.scrollLeft -= 12;
    };
    const end = () => {
      clearTimeout(timer); timer = null; off();
      if (!drag) return;
      drag = false; btn.classList.remove("drag");
      if (moved) { commit(); toast("종류 순서를 바꿨습니다"); } else menu(k);
    };
    const off = () => { window.removeEventListener("pointermove", onMove); window.removeEventListener("pointerup", end); window.removeEventListener("pointercancel", end); };
    btn.onpointerdown = (ev) => {
      if (!can) return; sx = ev.clientX; moved = false; used = false;
      window.addEventListener("pointermove", onMove, { passive: false }); window.addEventListener("pointerup", end); window.addEventListener("pointercancel", end);
      timer = setTimeout(() => { drag = true; used = true; btn.classList.add("drag"); if (navigator.vibrate) navigator.vibrate(20); }, 450);
    };
    btn.onclick = () => { if (used) { used = false; return; } if (can) set(toggleIn(cur, k)); };
    btn.oncontextmenu = (ev) => ev.preventDefault();
    wrap.append(btn);
  });
  wrap.append(el("button", { class: "ck-add" + (can ? "" : " dim"), onclick: () => {
    if (!can) return;
    overlay((b, close) => { const inp = el("input", { type: "text", class: "sk-input", placeholder: "종류 이름 (예: 조인트부, 단부)" });
      const ok = () => { const v = inp.value.trim().replace(/,/g, " "); if (!v) return close(); const a = crackKinds(); if (!a.includes(v)) a.push(v); setCrackKinds(a); close();
        set(listOf(cur).includes(v) ? cur : [...listOf(cur), v].join(","), true); };
      inp.onkeydown = (e) => { if (e.key === "Enter") ok(); };
      b.append(el("h3", {}, "종류 추가"), inp, el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "취소"),
        el("button", { class: "b ok", onclick: ok }, "추가"))); setTimeout(() => inp.focus(), 50); });
  } }, "＋ 추가"));
  return el("div", { class: "sk-numrow ck-row" }, el("span", { class: "sk-lab" }, "종류"), wrap);
}
function customTypePage(b, o) {     // '다음 ›' 화면 — 직접 추가한 종류 (최대 8개 · 추가/삭제는 이 목록만)
  let del = false;
  const draw = () => {
    b.innerHTML = "";
    const list = customTypes();
    b.append(el("h3", {}, `균열·손상 종류 — 직접 추가 (${list.length}/${CUSTOM_MAX})`));
    if (del) b.append(el("p", { class: "small warn" }, "지울 종류를 누르세요 (직접 추가한 종류만 지울 수 있습니다)"));
    b.append(el("div", { class: "grid crack-types" + (del ? " del" : "") }, list.map((t) => {
      const n = new Set(S.recs.filter((r) => r.label && (r.fields || {}).ctype === t.k).map((r) => r.label)).size;
      return el("button", { class: "opt" + (del ? " del" : ""), onclick: () => {
        if (!del) { o.onPick(CRACK_BY[t.k] || { k: t.k, code: t.code, f: ["cm_b", "cm_d"], custom: true }); return; }
        const go = () => { setCustomTypes(customTypes().filter((x) => x.k !== t.k)); del = customTypes().length > 0; draw(); toast(`${t.k} 종류를 지웠습니다`); };
        if (!n || confirm(`${t.k} 기록이 ${n}개 있습니다. 종류만 목록에서 지울까요? (기록은 남습니다)`)) go();
      } }, el("b", {}, (del ? "✕ " : "") + t.k), n ? el("small", {}, `기존 ${n}개`) : "");
    })));
    if (!list.length) b.append(el("p", { class: "small" }, "＋ 추가로 종류를 만드세요 (예: 고정불량). 입력 칸은 B·D(m) · 개소 · 종류입니다."));
    const add = () => overlay((ob, close) => {
      const nm = el("input", { type: "text", class: "sk-input", placeholder: "종류 이름 (예: 고정불량)" });
      const msg = el("p", { class: "small warn" }, "");
      const ok = () => {
        const k = nm.value.trim();
        const used = new Set([...CRACK_TYPES, ...CRACK_LEGACY, ...customTypes()].map((t) => t.code));
        if (!k) { msg.textContent = "이름을 적으세요"; return; }
        if (CRACK_BY[k] || customTypes().some((t) => t.k === k)) { msg.textContent = "이미 있는 이름입니다"; return; }
        let c = "", i = 0; do { c = "U" + String.fromCharCode(65 + Math.floor(i / 26)) + String.fromCharCode(65 + i % 26); i++; } while (used.has(c));      // (v2.105) 기호는 화면에 안 나옴 — 저장용으로 자동
        setCustomTypes([...customTypes(), { k, code: c }]); close(); draw();
      };
      ob.append(el("h3", {}, "종류 추가"), el("div", { class: "lab8" }, "이름"), nm, msg,
        el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "취소"), el("button", { class: "b ok", onclick: ok }, "추가")));
      nm.onkeydown = (e) => { if (e.key === "Enter") ok(); };
      setTimeout(() => nm.focus(), 50);
    });
    b.append(el("div", { class: "btns" },
      el("button", { class: "b gray", onclick: o.onBack }, "‹ 이전"), el("span", { class: "sp" }),
      el("button", { class: "b ok", disabled: list.length >= CUSTOM_MAX ? "" : null, onclick: add }, "＋ 추가"),
      el("button", { class: "b " + (del ? "danger" : "gray"), disabled: list.length ? null : "", onclick: () => { del = !del; draw(); } }, del ? "삭제 끝" : "－ 삭제"),
      el("button", { class: "b gray", onclick: o.onClose }, "취소")));
  };
  draw();
}
const CRACK_MEMBERS = ["기둥", "큰보", "작은보", "슬래브", "바닥", "내력벽", "조적벽", "직접입력"];
function memGrid(cur, can, set) {   // 부재 8 버튼 — '직접입력'은 이름을 적어서 (적은 이름이 버튼에 보임)
  const custom = cur && !CRACK_MEMBERS.includes(cur) ? cur : "";
  return el("div", { class: "btn8" }, CRACK_MEMBERS.map((t) => {
    const isC = t === "직접입력", on = isC ? !!custom : cur === t;
    return el("button", { class: (on ? "on" : "") + (can ? "" : " dim"), onclick: () => {
      if (!isC) { set(cur === t ? "" : t); return; }
      overlay((b, close) => { const inp = el("input", { type: "text", class: "sk-input", value: custom, placeholder: "부재 명칭 (예: 캔틸레버보, 옹벽)" });
        b.append(el("h3", {}, "부재 — 직접입력"), inp, el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "취소"),
          el("button", { class: "b ok", onclick: () => { close(); set(inp.value.trim()); } }, "확인"))); setTimeout(() => inp.focus(), 50); });
    } }, isC && custom ? custom : t);
  }));
}
const CRACK_CHIPS = { crack_w: [0.1, 0.2, 0.3, 0.4, 0.5, 0.7, 1.0, 2.0], crack_l: [0.2, 0.5, 1.0, 1.5, 2.0, 3.0, 5.0],
  leak_w: [0.1, 0.2, 0.3, 0.5, 1.0], leak_l: [0.3, 0.5, 1.0, 2.0, 3.0], dmg_b: [50, 100, 150, 200, 300, 500], dmg_d: [20, 30, 50, 100, 150],
  ar_b: [0.3, 0.5, 1.0, 2.0, 3.0], ar_l: [0.3, 0.5, 1.0, 2.0, 3.0], gap_w: [1, 2, 3, 5, 10], gap_l: [0.5, 1.0, 2.0, 3.0, 5.0],
  rb_b: [0.05, 0.1, 0.2, 0.3, 0.5, 1.0], rb_d: [0.1, 0.2, 0.3, 0.5, 1.0, 2.0], cm_b: [0.1, 0.2, 0.3, 0.4, 0.5, 0.7, 1, 2], cm_d: [0.1, 0.2, 0.3, 0.4, 0.5, 0.7, 1, 2],
  cx_b: [100, 200, 300, 400, 500, 1000, 1500, 2000], cx_d: [100, 200, 300, 400, 500, 1000, 1500, 2000] };
function crackSize(fl) {
  const t = CRACK_BY[(fl || {}).ctype];
  const v = (k) => (fl[k] !== "" && fl[k] != null ? fl[k] : "?");
  if (fl && fl.prev_key) return `${v("cx_b")} × ${v("cx_d")}mm`;          // 전차비교 (B·D mm)
  if (!t || t.custom) { if (!fl) return ""; if (fl.cm_b || fl.cm_d) return `${v("cm_b")} × ${v("cm_d")}m`; return fl.cx_b || fl.cx_d ? `${v("cx_b")} × ${v("cx_d")}mm` : ""; }
  if (t.f[0] === "crack_w") return `${crackW(fl) || "?"}mm × ${v("crack_l")}m`;
  if (t.f[0] === "leak_w") return `${v("leak_w")}m × ${v("leak_l")}m`;
  if (t.f[0] === "ar_b") return `${v("ar_b")}m × ${v("ar_l")}m`;
  if (t.f[0] === "gap_w") return `${v("gap_w")}mm × ${v("gap_l")}m`;
  if (t.f[0] === "dmg_b") return `${v("dmg_b")} × ${v("dmg_d")}mm`;
  if (t.f[0] === "rb_b") {
    if (!fl.rb_b && !fl.rb_d && fl.rebar_l) return `L=${v("rebar_l")}mm`;          // 예전 기록
    return !fl.rb_b && fl.rb_d ? `L=${v("rb_d")}m` : `${v("rb_b")}m × ${v("rb_d")}m`;
  }
  return "";
}
// ---- 하중조사 참고값: 활하중 = KDS 41 12 00 표 3.2-1 기본등분포활하중 (kN/m²)
const LL_KDS = {
  "주거(거실)": 2.0, "공동주택 공용실": 5.0, "병실": 2.0, "병원 수술실·실험실": 3.0, "호텔 객실": 2.0, "숙박 공용실": 5.0,
  "일반 사무실": 2.5, "특수용도 사무실": 5.0, "문서보관실": 5.0, "교실": 3.0, "학교 실험실": 3.0, "중량물 실험실": 5.0,
  "상점·백화점(1층)": 5.0, "상점·백화점(2층 이상)": 4.0, "창고형 매장": 6.0, "식당": 5.0, "주방": 7.0, "무대": 7.0,
  "집회장(고정 좌석)": 4.0, "집회장(이동 좌석)": 5.0, "연회장·무도장": 5.0, "체육관": 5.0, "도서관 열람실": 3.0, "서고": 7.5,
  "주차장(30kN 이하·옥내)": 3.0, "주차장(30kN 이하·옥외)": 5.0, "주차장(30~90kN)": 6.0, "경량품 창고": 6.0, "중량품 창고": 12.0,
  "경공업 공장": 6.0, "중공업 공장": 12.0, "기계실·전기실·공조실": 5.0, "로비·1층 복도": 5.0, "복도(1층 외)": 4.0,
  "계단": 5.0, "계단(단독주택)": 2.0, "옥외광장": 12.0, "지붕(점유 안 함)": 1.0, "지붕(산책로)": 3.0, "지붕(정원·집회)": 5.0,
};
// (v2.114) 전경사진 '내부' 의 기본 목록 — 지금은 하중조사 실 용도와 같음 (목록을 바꿀 때 여기만 고치면 됨)
const ROOM_USES = Object.keys(LL_KDS);
const viewSide = (r) => (((r || {}).fields || {}).side === "내부" ? "내부" : "외부");
function viewPlace(r) { const fl = (r || {}).fields || {}; return (viewSide(r) === "내부" ? fl.room : fl.loc) || ""; }      // 정면 / 일반 사무실
const viewText = (r) => [viewSide(r), viewPlace(r)].filter(Boolean).join(" · ");
// 마감 단위중량 (kN/m³) · 천장 (kN/m²) — 일반 설계 참고값, 현장 확인 후 조정
const FIN_GAMMA = { "시멘트 모르타르": 20.0, "타일+모르타르": 21.0, "석재(화강석)": 26.0, "무근콘크리트(누름)": 23.0,
  "경량기포콘크리트(온돌층)": 5.0, "온돌(기포+모르타르)": 13.0, "목재 마루": 8.0, "아스팔트 방수+보호콘크리트": 22.0,
  "에폭시·도장": 0, "비닐타일·장판": 0, "카펫": 0, "노출(마감 없음)": 0 };
const CEIL_KN = { "석고보드(경량철골)": 0.2, "텍스(T-bar)": 0.15, "금속 천장": 0.15, "목재 천장": 0.2, "노출(천장 없음)": 0, "기타": 0 };
function loadCalc(fl) {
  fl = fl || {};
  const g = FIN_GAMMA[fl.fin], t = parseFloat(fl.fin_t) || 0;
  const fin = g != null ? (g ? g * t / 1000 : (fl.fin ? 0.1 : 0)) : 0;
  const ceil = CEIL_KN[fl.ceil] || 0;
  let ll = LL_KDS[fl.use];
  const partAdd = fl.part === "가동 경량칸막이" && ll != null && ll < 4.0 ? 1.0 : 0;
  return { fin, ceil, dl: fin + ceil, ll: ll != null ? ll + partAdd : null, partAdd };
}
function loadText(fl) {
  const c = loadCalc(fl), parts = [];
  if (c.dl) parts.push(`마감·천장 DL ${c.dl.toFixed(2)}`);
  if (c.ll != null) parts.push(`LL ${c.ll.toFixed(1)}${c.partAdd ? "(칸막이+1.0)" : ""}`);
  return parts.length ? parts.join(" · ") + " kN/m²" : "";
}
const EXTRA_COLORS = ["#2563eb", "#7c3aed", "#0f766e", "#ca8a04", "#db2777", "#0891b2", "#4d7c0f", "#6b7280"];
const NAME_KINDS = ["보", "거더", "기둥", "벽체", "슬래브", "계단", "기초", "기타"];
const PICK_DEFAULT = {
  size_b: ["150","200","250","300","350","400","450","500","550","600","700","800","900","1000","1200"],
  size_h: ["150","200","250","300","400","450","500","550","600","650","700","750","800","900","1000","1200","1500"],
  length: ["0.5","1","1.5","2","2.5","3","4","5","6","7","8","9","10","12"],
  exist: EXIST,
  crack_w: ["0.1","0.2","0.3","0.4","0.5","0.7","1.0","2.0"],
  crack_l: ["0.2","0.5","1.0","1.5","2.0","3.0","5.0"],
};
const FIELD_LABEL = { carb_cover: "탄산화 — 피복 두께", carb_depth: "탄산화 — 중성화 깊이", mkind: "부재 종류", mcode: "부재 기호", mnum: "부재 번호", mname: "부재 이름", inspector: "검측자", no: "번호", name: "부재명", purpose: "용도", size_b: "치수 b(폭)", size_h: "치수 h(춤)", length: "길이", exist: "부재유무", date: "조사일" };
const FIELD_UNIT = { size_b: "mm", size_h: "mm", length: "m", carb_cover: "mm", carb_depth: "mm" };
// 고르기 창 첫 화면에 '어떤 조사인가요?' 큰 버튼으로 나오는 용도 (나머지는 '다음 ›')
const MAIN_PURPOSES = ["전경사진", "균열검토", "장비조사"];       // (v2.78) 부재검측은 장비조사 › 부재검측(DS) · 철근탐사(RC) 로 들어감
const HIDDEN_PURPOSES = ["부재검측"];                              // 새로 고르는 칸에서는 뺌 (예전 기록은 그대로 보임)      // (v2.73) 하중조사는 위 '검측점 · 스케치 · 하중조사' 에서
// 번호 묶음: 하중조사(영역) · 전경사진은 부재 조사와 따로 1번부터
function noGroup(p) { return p || "기타"; }        // (v2.75) 조사(용도)마다 따로 1번부터
function loadPurpose() { return Object.keys(S.purposes).find((k) => (S.purposes[k] || {}).area) || "하중조사"; }
const BAR_PREFIX = ["D", "HD", "SHD", "UHD"];
const BAR_DIA = [10, 13, 16, 19, 22, 25, 29, 32, 35];
const BAR_COUNT = [2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 14, 16, 20];
const BAR_SPACING = [100, 125, 150, 175, 200, 250, 300, 400];

const NATIVE = !!(window.Capacitor && window.Capacitor.isNativePlatform && window.Capacitor.isNativePlatform());
const $ = (s) => document.querySelector(s);
const el = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;                          // disabled: null → 속성 없음
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "style") e.style.cssText = v;
    else e.setAttribute(k, v);
  }
  for (const k of kids.flat()) if (k != null) e.append(k.nodeType ? k : document.createTextNode(String(k)));
  return e;
};
const nowIso = () => { const d = new Date(); const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`; };
const today = () => nowIso().slice(0, 10);
const uid = () => (crypto.randomUUID ? crypto.randomUUID().replace(/-/g, "") : Math.random().toString(16).slice(2) + Date.now().toString(16));
const fmtNum = (v) => (Math.abs(v - Math.round(v)) < 1e-6 ? String(Math.round(v)) : String(+v.toFixed(2)));

// ======================================================================= state
const S = {
  SQL: null, db: null, fileName: "", meta: {}, purposes: {}, picklists: {},
  sheets: [], sheetIdx: 0, sheet: null, recs: [], sel: null, edit: null,
  mode: "point", purpose: "부재검측", filter: "전체", spanStart: null,
  view: { s: 1, ox: 0, oy: 0 }, pc: false, dirtyPersist: null, photoURL: new Map(),
};

function toast(msg, ms = 2200) { const t = $("#toast"); t.textContent = msg; t.classList.add("show"); clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.remove("show"), ms); }
function hint(msg) { const h = $("#hint"); h.textContent = msg || ""; h.classList.toggle("show", !!msg); }

// ======================================================================= IndexedDB autosave
const IDB = {
  open() { return new Promise((res, rej) => { const r = indexedDB.open("strcad-survey", 1);
    r.onupgradeneeded = () => r.result.createObjectStore("files"); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); }); },
  async put(key, val) { const db = await this.open(); return new Promise((res, rej) => { const tx = db.transaction("files", "readwrite");
    tx.objectStore("files").put(val, key); tx.oncomplete = () => res(); tx.onerror = () => rej(tx.error); }); },
  async get(key) { const db = await this.open(); return new Promise((res, rej) => { const tx = db.transaction("files", "readonly");
    const r = tx.objectStore("files").get(key); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); }); },
  async del(key) { const db = await this.open(); return new Promise((res, rej) => { const tx = db.transaction("files", "readwrite");
    tx.objectStore("files").delete(key); tx.oncomplete = () => res(); tx.onerror = () => rej(tx.error); }); },
};
function persistSoon() {
  if (!S.opening) S.changed = true;                    // (v2.93) 저장(내보내기) 뒤 바뀐 것 있음 → 새 조사 열 때 '저장할까요?'
  clearTimeout(S.dirtyPersist);
  S.dirtyPersist = setTimeout(async () => {
    if (!S.db) return;
    try {
      const w = LEAVE.write();                         // (v2.93) 프로젝트 · 건물마다 따로 보관 · (v2.109) 보관된 사진만 사진 보관함에서 지움 · (v2.112) leave.js
      if (S.cur && window.PJ) PJ.summarySoon();
      await w;
    } catch (e) { console.warn(e); }
  }, 600);
}
// (v2.93) 지금 조사를 바로 보관 (다른 건물로 바꾸기 전)
async function persistNow() {
  clearTimeout(S.dirtyPersist);
  if (!S.db) return;
  try { await LEAVE.write(); } catch (e) { console.warn(e); }
}
// (v2.93) 새 조사를 열기 전에: 저장(내보내기) 안 한 내용이 있으면 [저장하고 열기] [저장 안 하고 열기] [취소] → true = 계속
function askSaveBefore(what) {
  if (!S.db || !S.changed) return Promise.resolve(true);
  return new Promise((done) => {
    let fin = false; const end = (v) => { if (!fin) { fin = true; done(v); } };
    const close = overlay((b, cl) => {
      const go = (v) => { cl(); end(v); };
      b.append(el("h3", {}, "💾 저장하시겠습니까?"),
        el("p", {}, `지금 열린 조사(${S.meta.project || S.fileName || ""})에 저장(내보내기) 안 한 내용이 있습니다.`),
        el("p", { class: "small" }, `${what || "새 조사"}를 열기 전에 파일로 저장할 수 있습니다.${S.cur ? " (프로젝트에 넣은 조사는 앱 안에도 그대로 남아 있습니다)" : ""}`),
        el("div", { class: "btns" }, el("button", { class: "b gray", onclick: () => go(false) }, "취소"), el("span", { class: "sp" }),
          el("button", { class: "b gray", onclick: () => { S.changed = false; go(true); } }, "저장 안 함"),
          el("button", { class: "b ok", onclick: async () => { cl(); await saveFile(); S.changed = false; end(true); } }, "저장")));
    });
    void close;
  });
}

// ======================================================================= package (sqlite)
function q(sql, params = []) { const st = S.db.prepare(sql); st.bind(params); const out = []; while (st.step()) out.push(st.getAsObject()); st.free(); return out; }
function run(sql, params = []) { S.db.run(sql, params); }

async function loadSQL() {
  if (!S.SQL) S.SQL = await initSqlJs({ locateFile: (f) => "vendor/" + f });
}

async function openBytes(bytes, name, bind) {
  await loadSQL();
  S.opening = true;
  const db = new S.SQL.Database(new Uint8Array(bytes));
  let meta;
  try { meta = Object.fromEntries(db.exec("SELECT key, value FROM meta")[0].values); } catch (e) { meta = {}; }
  if (meta.format !== FORMAT) { db.close(); throw new Error("StrCAD 현장조사 파일(.strsv)이 아닙니다."); }
  if (window.TLS) TLS.leave();
  if (S.db) { PHQ.leaving(); S.db.close(); }
  S.db = db; S.meta = meta; S.fileName = name || meta.project + ".strsv";
  S.preSurvey = null;
  S.purposes = Object.assign({}, DEFAULT_PURPOSES, JSON.parse(meta.purposes || "{}"));
  const OLD_COLOR = { "균열검토": "#ea580c", "장비조사": "#dc2626" };     // (v2.78) 균열검토 = 빨강 · 장비조사 = 파랑 (예전 기본색이면 바꿈)
  for (const k of Object.keys(DEFAULT_PURPOSES)) { const c0 = (S.purposes[k] || {}).color;
    S.purposes[k] = Object.assign({}, DEFAULT_PURPOSES[k], { color: c0 && c0 !== OLD_COLOR[k] ? c0 : DEFAULT_PURPOSES[k].color }); }   // 기본 용도는 최신 입력 항목
  for (const k of Object.keys(DEFAULT_PURPOSES)) S.purposes[k] = Object.assign({}, S.purposes[k], { fields: DEFAULT_PURPOSES[k].fields,
    area: !!DEFAULT_PURPOSES[k].area, crack: !!DEFAULT_PURPOSES[k].crack, photoOnly: !!DEFAULT_PURPOSES[k].photoOnly, ndt: !!DEFAULT_PURPOSES[k].ndt, equip: !!DEFAULT_PURPOSES[k].equip, line: !!DEFAULT_PURPOSES[k].line });
  // 순서: 기본 용도(전경사진 · 부재검측 · 균열검토 · 하중조사 · 기타) 먼저, 추가한 용도는 뒤
  S.purposes = Object.fromEntries([...Object.keys(DEFAULT_PURPOSES), ...Object.keys(S.purposes).filter((k) => !DEFAULT_PURPOSES[k])].map((k) => [k, S.purposes[k]]));
  S.picklists = JSON.parse(meta.picklists || "{}");
  if (!meta.crack_types && lsJ("crack_types", null)) run("INSERT OR REPLACE INTO meta (key, value) VALUES (?,?)", ["crack_types", (S.meta.crack_types = JSON.stringify(lsJ("crack_types", [])))]);
  if (!meta.crack_kinds && lsJ("crack_kinds", null)) run("INSERT OR REPLACE INTO meta (key, value) VALUES (?,?)", ["crack_kinds", (S.meta.crack_kinds = JSON.stringify(lsJ("crack_kinds", [])))]);
  refreshCrackBy();
  try { S.sched = JSON.parse(meta.schedule || "[]"); } catch (e) { S.sched = []; }      // PC 일람표 분석 · 단면 목록
  if (typeof sheetBgCache !== "undefined") sheetBgCache.clear();
  S.sheets = sheetList();
  run("CREATE TABLE IF NOT EXISTS orig (uid TEXT PRIMARY KEY, path TEXT, dir TEXT, size INTEGER, sent INTEGER DEFAULT 0)");
  run("CREATE TABLE IF NOT EXISTS sketches (uid TEXT PRIMARY KEY, sheet_id INTEGER, updated TEXT, deleted INTEGER DEFAULT 0, data TEXT)");
  run("CREATE TABLE IF NOT EXISTS sheet_ext (sheet_id INTEGER PRIMARY KEY, suid TEXT, kind TEXT, image BLOB, mime TEXT, iw INTEGER, ih INTEGER, rect TEXT)");
  run("CREATE TABLE IF NOT EXISTS sheet_pdf (sheet_id INTEGER PRIMARY KEY, page INTEGER, data BLOB, fid TEXT)");      // PDF 도면 원본 (확대할 때 선명하게)
  run("CREATE TABLE IF NOT EXISTS pdf_src (fid TEXT PRIMARY KEY, name TEXT, data BLOB)");
  run("CREATE TABLE IF NOT EXISTS sheet_marks (sheet_id INTEGER PRIMARY KEY, data TEXT)");      // (v2.130) 전차도면의 회색 손상 번호 자리 (PC 가 보냄)
  try { run("ALTER TABLE sheet_pdf ADD COLUMN fid TEXT"); } catch (e) { /* 이미 있음 */ }
  S.photoURL.forEach((u) => URL.revokeObjectURL(u)); S.photoURL.clear();
  $("#proj").textContent = meta.project || "(프로젝트)";
  $("#welcome").classList.remove("show");
  if (!S.purposes[S.purpose]) S.purpose = Object.keys(S.purposes)[0];
  buildPurposeSeg(); buildFilters();
  loadSheet(0); setMode(S.mode === "sketch" ? "sketch" : "point");
  // (v2.93) 프로젝트 · 건물에 묶기 (부른 쪽이 정한 건물 → 파일 안의 표시 → 없음)
  S.cur = null;
  const bt = bind || (S.bindTo && Date.now() - (S.bindTo.at || 0) < 15 * 60e3 ? S.bindTo : null); S.bindTo = null;   // 고른 지 15분 안의 건물만
  if (window.PJ) { try { PJ.onOpen(bt); } catch (e) { console.warn("프로젝트 묶기", e); } }
  persistSoon();
  S.opening = false; S.changed = false;
  LEAVE.mark(bytes);                                  // (v2.112) 나갈 때 '고친 것 있음' 을 견줄 처음 모습
  toast(`${meta.project || ""} — 도면 ${S.sheets.length}장`);
  if (window.CO) CO.onOpen();
  if (window.FX) FX.onOpen();                         // (v2.80) 현장 공유: 바뀐 것 기록(트리거)
  try { await PHQ.recover(); if (LEAVE.changed()) await LEAVE.commit(); } catch (e) { console.warn("사진 이어서 하기", e); }      // (v2.109) 등록하는 중에 앱이 꺼졌던 사진
}

// ---- DXF 없이 만든 도면(빈 도면·사진): 배경 이미지
function loadSheetImage(sh) {
  sh.extKind = ""; sh.img = null;
  let r = null;
  try { r = q("SELECT suid, kind, image, mime, rect FROM sheet_ext WHERE sheet_id=?", [sh.id])[0]; } catch (e) { r = null; }
  if (!r) return;
  sh.extKind = r.kind || "photo"; sh.suid = r.suid;
  if (!r.image) return;
  const rect = r.rect ? JSON.parse(r.rect) : [sh.origin.ox, sh.origin.oy, sh.origin.ox + sh.ext.w, sh.origin.oy + sh.ext.h];
  sh.imgRect = [rect[0] - sh.origin.ox, rect[1] - sh.origin.oy, rect[2] - sh.origin.ox, rect[3] - sh.origin.oy];
  sh.pdf = null; sh.pdfTile = null; if (window.MONO) { MONO.reset(sh); MONO.paint(); }
  sh.pdf = sheetPdf(sh.id);
  const url = URL.createObjectURL(new Blob([r.image], { type: r.mime || "image/jpeg" }));
  const im = new Image();
  im.onload = () => { if (S.sheet === sh) { sh.img = im; draw(); if (window.MONO) MONO.ready(sh); } };
  im.src = url;
}
function drawSheetImage(sh) {
  const mono = !!window.MONO && MONO.active(sh), im = mono ? sh.mono : sh.img; if (!im) return;      // (v2.130) 전차도면 색 표시 숨김
  const [x0, y0, x1, y1] = sh.imgRect, iw = im.naturalWidth || im.width, ih = im.naturalHeight || im.height;
  const a = w2s(x0, y1), b = w2s(x1, y0);             // 화면에서 이미지 왼쪽위 · 오른쪽아래
  const kx = iw / (b[0] - a[0]), ky = ih / (b[1] - a[1]);
  const vx0 = Math.max(0, a[0]), vy0 = Math.max(0, a[1]), vx1 = Math.min(VW, b[0]), vy1 = Math.min(VH, b[1]);
  if (vx1 <= vx0 || vy1 <= vy0) return;
  ctx.save(); ctx.globalAlpha = 0.9;
  const t = sh.pdfTile, key = [Math.round(a[0]), Math.round(a[1]), Math.round(b[0]), Math.round(b[1]), VW, VH, mono ? "m" : ""].join(",");
  if (t && t.key === key) ctx.drawImage(t.c, t.vx0, t.vy0, t.w, t.h);          // PDF 에서 바로 그린 선명한 그림
  else ctx.drawImage(im, (vx0 - a[0]) * kx, (vy0 - a[1]) * ky, (vx1 - vx0) * kx, (vy1 - vy0) * ky, vx0, vy0, vx1 - vx0, vy1 - vy0);
  ctx.restore();
  const dprT = Math.min(window.devicePixelRatio || 1, 3);
  if (sh.pdf && kx < dprT * 0.9 && !(t && t.key === key)) pdfTileSoon(sh, key, a, b, [vx0, vy0, vx1, vy1]);   // 그림 1px 이 화면 점 1개보다 크게 → PDF 원본으로 (휴대폰 고해상도 화면 고려)
}
// ---- (v2.73) PDF 도면: 확대하면 보이는 부분만 PDF 에서 화면 해상도로 다시 그림 (멈춘 뒤 잠깐)
let pdfLibP = null, pdfTileT = null;
function pdfLib() {
  if (!pdfLibP) pdfLibP = new Promise((res, rej) => {
    if (window.pdfjsLib) { res(window.pdfjsLib); return; }
    const sc = document.createElement("script"); sc.src = "vendor/pdfjs/pdf.min.js";
    sc.onload = () => { window.pdfjsLib.GlobalWorkerOptions.workerSrc = "vendor/pdfjs/pdf.worker.min.js"; res(window.pdfjsLib); };
    sc.onerror = () => { pdfLibP = null; rej(new Error("pdf.js")); };
    document.head.append(sc);
  });
  return pdfLibP;
}
// pdfo = { page(1부터), data(Uint8Array), rot(넣을 때 돌린 각도, v2.96) } — 문서는 한 번만 열어 pdfo.doc 에 둠
const pdfRotOf = (pg, pdfo) => (((pg.rotate || 0) + (+pdfo.rot || 0)) % 360 + 360) % 360;
async function pdfDocOf(pdfo) {
  if (!pdfo.doc) { const lib = await pdfLib(); pdfo.doc = await lib.getDocument({ data: pdfo.data.slice(), cMapUrl: new URL("vendor/pdfjs/cmaps/", location.href).href, cMapPacked: true,
    standardFontDataUrl: new URL("vendor/pdfjs/standard_fonts/", location.href).href }).promise; }
  return pdfo.doc;
}
// 그림 전체가 화면의 a(왼쪽 위)~b(오른쪽 아래)에 놓일 때, 화면 vis=[x0,y0,x1,y1] 부분만 PDF 에서 그림 → canvas (dpr 배)
async function pdfRegion(pdfo, a, b, vis, dpr, prep) {      // prep(그리기 도구, 보기) = 그리기 전에 할 일 (색 표시 빼기)
  const doc = await pdfDocOf(pdfo), pg = await doc.getPage(pdfo.page || 1), rotation = pdfRotOf(pg, pdfo), v1 = pg.getViewport({ scale: 1, rotation });
  const [vx0, vy0, vx1, vy1] = vis, k = (b[0] - a[0]) / v1.width * dpr;
  const W = Math.round((vx1 - vx0) * dpr), H = Math.round((vy1 - vy0) * dpr);
  if (W < 2 || H < 2 || W * H > 16e6) return null;
  const vp = pg.getViewport({ scale: k, rotation, offsetX: -(vx0 - a[0]) * dpr, offsetY: -(vy0 - a[1]) * dpr });
  const c = document.createElement("canvas"); c.width = W; c.height = H;
  const g = c.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, W, H);
  if (prep) prep(g, vp);
  await pg.render({ canvasContext: g, viewport: vp }).promise;
  return c;
}
// PDF 글자 → 그림 범위 rect(도면 좌표 [x0,y0,x1,y1], 위가 y1) 기준 [[글자, x, y, 높이, 각도]] — 한 덩어리 'G1   G2' 는 칸마다 나눔
async function pdfTexts(pdfo, rect) {
  if (pdfo.texts) return pdfo.texts;
  const doc = await pdfDocOf(pdfo), pg = await doc.getPage(pdfo.page || 1), vp = pg.getViewport({ scale: 1, rotation: pdfRotOf(pg, pdfo) }), tc = await pg.getTextContent();
  const [x0, y0, x1, y1] = rect, kx = (x1 - x0) / vp.width, ky = (y1 - y0) / vp.height, out = [];
  for (const it of tc.items) {
    const str = it.str || ""; if (!str.trim()) continue;
    const [a1, b1, c1, d1, e1, f1] = it.transform, h = Math.hypot(c1, d1) || Math.hypot(a1, b1);
    let ang = Math.round(Math.atan2(b1, a1) * 180 / Math.PI - (+pdfo.rot || 0));      // (v2.96) 돌려 넣은 도면은 글자 각도도 같이
    ang = ((ang + 180) % 360 + 360) % 360 - 180;
    const [px, py] = vp.convertToViewportPoint(e1, f1), w = it.width || str.length * h * 0.6;
    const ca = Math.cos(ang * Math.PI / 180), sa = Math.sin(ang * Math.PI / 180);
    const parts = str.split(/(\s{2,})/); let idx = 0;
    for (const part of parts) {
      const t = part.trim();
      if (t) { const c0 = (idx + part.indexOf(t) + t.length / 2) / Math.max(1, str.length) * w;         // 글자 가운데 (글자 수 비례)
        const qx = px + c0 * ca, qy = py - c0 * sa - h / 2 * ca;
        out.push([t, x0 + qx * kx, y1 - qy * ky, h * ky, ang]); }
      idx += part.length;
    }
  }
  pdfo.texts = out;
  return out;
}
function pdfTileSoon(sh, key, a, b, vis) {
  clearTimeout(pdfTileT);
  pdfTileT = setTimeout(async () => {
    if (S.sheet !== sh || !sh.pdf) return;
    try {
      const dpr = Math.min(window.devicePixelRatio || 1, 3), c = await (key.endsWith("m") ? MONO.region(sh, a, b, vis, dpr) : pdfRegion(sh.pdf, a, b, vis, dpr));
      if (!c || S.sheet !== sh) return;
      sh.pdfTile = { key, c, vx0: vis[0], vy0: vis[1], w: vis[2] - vis[0], h: vis[3] - vis[1] }; draw();
    } catch (e) { console.warn("PDF 선명하게 실패", e); sh.pdf = null; }
  }, 260);
}
// 도면의 PDF 원본 → { page(1부터), data } 또는 null — PC 에서 온 도면 = 그 한 쪽 PDF, 어플에서 넣은 도면 = PDF 파일(pdf_src) 의 그 쪽
function sheetPdf(sheetId) {
  try {
    const pr = q("SELECT * FROM sheet_pdf WHERE sheet_id=?", [sheetId])[0]; if (!pr) return null;
    let data = pr.data;
    if (!data && pr.fid) { const r = q("SELECT data FROM pdf_src WHERE fid=?", [pr.fid])[0]; data = r && r.data; }
    let rot = 0; try { rot = +(JSON.parse(q("SELECT origin FROM sheets WHERE id=?", [sheetId])[0].origin || "{}").pdfRot) || 0; } catch (e) { rot = 0; }   // (v2.96) 넣을 때 돌린 각도
    return data ? { page: (+pr.page || 0) + 1, data, rot } : null;
  } catch (e) { return null; }
}
// 다른 도면의 바탕 그림 · PDF (일람표 확인 창에서 그 일람표 도면을 띄울 때) → { img(Image), rect(도면 좌표), pdf } 또는 null
const sheetBgCache = new Map();
function sheetBg(sheetId) {
  if (sheetBgCache.has(sheetId)) return sheetBgCache.get(sheetId);
  let r = null; try { r = q("SELECT image, mime, rect FROM sheet_ext WHERE sheet_id=?", [sheetId])[0]; } catch (e) { r = null; }
  if (!r || !r.image || !r.rect) { sheetBgCache.set(sheetId, null); return null; }
  const o = { rect: JSON.parse(r.rect), img: new Image(), ok: false, pdf: null };
  o.ready = new Promise((res) => { o.img.onload = () => { o.ok = true; res(o); }; o.img.onerror = () => res(o); });
  o.img.src = URL.createObjectURL(new Blob([r.image], { type: r.mime || "image/jpeg" }));
  o.pdf = sheetPdf(sheetId);
  sheetBgCache.set(sheetId, o);
  return o;
}

function loadSheet(i) {
  if (!guardEdit()) return;
  if (window.TLS && !S.opening) TLS.leave();             // (v2.125) 찍던 부동침하는 이 도면에서 마무리
  S.sheetIdx = Math.max(0, Math.min(S.sheets.length - 1, i));
  const row = q("SELECT * FROM sheets WHERE id=?", [S.sheets[S.sheetIdx].id])[0];
  const sh = { id: row.id, name: row.name, origin: JSON.parse(row.origin), ext: JSON.parse(row.extents),
    members: JSON.parse(row.members), bg: JSON.parse(row.background), grid: JSON.parse(row.grid) };
  sh.byId = new Map(sh.members.map((m) => [m.i, m]));
  S.sheet = sh; S.sel = null; S.edit = null; S.spanStart = null;
  if (S.leadAct) { S.leadAct = null; hint(""); buildPointOpts(); }      // 이동 · 복사하던 중에 도면을 바꾸면 끝
  if (window.PO) PO.reset();
  loadSheetImage(sh);
  loadRecs();
  if (window.SK) SK.load();
  $("#pgLbl").textContent = `${S.sheetIdx + 1}/${S.sheets.length}`;
  $("#floorBtn").textContent = sheetLabel(sh.name);
  if (window.DV) DV.onSheet();                          // (v2.75) 전개도면 → 위쪽 띠 (크기 · 저장하고 돌아가기)
  if (window.PV) PV.onSheet();                          // 전차도면 → 목록 '전차비교'
  closePanel(); fit(); renderList();
}

function loadRecs() {
  S.recs = q("SELECT uid, rec, deleted FROM surveys WHERE sheet_id=?", [S.sheet.id])
    .filter((r) => !r.deleted).map((r) => JSON.parse(r.rec));
}

function saveRec(rec) {
  rec.updated = nowIso();
  run("INSERT OR REPLACE INTO surveys (uid, sheet_id, updated, deleted, rec) VALUES (?,?,?,0,?)",
    [rec.uid, S.sheet.id, rec.updated, JSON.stringify(rec)]);
  if (window.CO) CO.mark("rec", rec.uid);
  const i = S.recs.findIndex((r) => r.uid === rec.uid);
  if (i >= 0) S.recs[i] = rec; else S.recs.push(rec);
  persistSoon();
}

function deleteRec(rec, keepOrig) {
  run("UPDATE surveys SET deleted=1, updated=? WHERE uid=?", [nowIso(), rec.uid]);
  dropPhotos(rec, keepOrig);                                  // (v2.76) 찍은 사진도 같이 삭제 (표시용 · 원본 기록)
  if (window.CO) CO.mark("rec", rec.uid);
  S.recs = S.recs.filter((r) => r.uid !== rec.uid);
  persistSoon();
}

function dropPhotos(rec, keepOrig) {      // keepOrig = 되돌리기용으로 원본 파일은 아직 안 지움 (js/pointops.js 가 나중에)
  const ids = new Set([...(rec.photos || []), ...q("SELECT uid FROM photos WHERE survey_uid=?", [rec.uid]).map((r) => r.uid)]);
  for (const id of ids) {
    if (S.recs.some((r) => r.uid !== rec.uid && (r.photos || []).includes(id))) continue;     // 다른 기록이 같이 쓰는 사진은 남김
    run("DELETE FROM photos WHERE uid=?", [id]); if (!keepOrig) PHQ.cancel(id);
    try { const o = q("SELECT path, dir FROM orig WHERE uid=?", [id])[0]; run("DELETE FROM orig WHERE uid=?", [id]); if (o && NATIVE && !keepOrig) deleteOnDevice(o.path, o.dir); } catch (e) { /* 표 없음 */ }
    const u = S.photoURL.get(id); if (u) { URL.revokeObjectURL(u); S.photoURL.delete(id); }
  }
  return ids.size;
}

function saveMeta(key, value) { run("INSERT OR REPLACE INTO meta (key, value) VALUES (?,?)", [key, value]); S.meta[key] = value; persistSoon(); }

function photoURL(id) {
  if (S.photoURL.has(id)) return S.photoURL.get(id);
  const r = q("SELECT data, mime FROM photos WHERE uid=?", [id])[0];
  if (!r || !r.data) return null;
  const u = URL.createObjectURL(new Blob([r.data], { type: r.mime || "image/jpeg" }));
  S.photoURL.set(id, u); return u;
}

// ---- 사진 파일 이름: 프로젝트_도면_찍은날짜_검측번호_용도코드_순번 (예: 현장A_2F_20261030_003_sec_01.jpg)
const PURPOSE_CODE = { "부재검측": "sec", "균열검토": "cra", "하중조사": "load", "기울기": "tilt", "부동침하": "settle" };
function purposeCode(p) { const P = S.purposes[p] || {}; return P.code || PURPOSE_CODE[p] || namePart(p || "etc"); }
function namePart(t) { return String(t || "").replace(/[\\/:*?"<>|\r\n\t]/g, "_").trim().split(/\s+/).join("-") || "미지정"; }
function ymd(d) { return `${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, "0")}${String(d.getDate()).padStart(2, "0")}`; }
function photoBase(rec, f) {
  const taken = new Date(f && f.lastModified ? f.lastModified : Date.now());
  return [namePart(S.meta.project || "프로젝트"), sheetTag(numSheet()), ymd(taken),
    String(rec.no).padStart(3, "0"), purposeCode(rec.purpose)].join("_");
}
// (v2.105) 균열 사진 이름 = No.01 · 두 장 이상이면 No.01-01, No.01-02 … (번호는 같은 균열번호 전체에서 이어짐)
function crackStem(label) { const t = String(label || ""); return "No." + (/^\d+$/.test(t) ? t.padStart(2, "0") : namePart(t)); }
// (v2.113) 번호가 도면마다 1번부터라서 앞에 도면 이름: 1F_No.01 · 1F_No.01-02 · 이름이 같은 도면은 먼저 넣은 순서로 1F, 1F(2), 1F(3)
function sheetTag(sh) {
  if (!sh) return "도면";
  const nm = namePart(sh.name), k = q("SELECT id, name FROM sheets ORDER BY id").filter((s) => namePart(s.name) === nm).findIndex((s) => s.id === sh.id);
  return k > 0 ? `${nm}(${k + 1})` : nm;
}
function sheetPart() { const sh = numSheet(); return sh ? sheetTag(sh) + "_" : ""; }
const stemOf = (r) => (prevKey(r) && /^\d/.test(String(r.label || "")) ? "전차" : "") + crackStem(r.label);      // (v2.131) 전차번호 그대로인 기록 = 전차No.12 (새 균열 No.12 와 안 섞이게)
function crackPhotoName(rec, moving) {                 // moving = 지금 이름을 바꾸는 중인 사진 (세지 않음)
  const stem = sheetPart() + stemOf(rec), sufs = new Set(), skip = new Set(moving || []); let single = null, old = 0;
  const mine = new Set([rec.uid, ...(rec.label ? crackSiblings(rec.label, rec.owner, prevKey(rec)).map((r) => r.uid) : [])]);
  for (const r of q("SELECT uid, survey_uid, name FROM photos")) {
    if (skip.has(r.uid)) continue;
    const nm = String(r.name).replace(/\.[A-Za-z0-9]+$/, "");
    if (nm === stem) single = r.uid;
    else if (nm.startsWith(stem + "-") && /^\d+$/.test(nm.slice(stem.length + 1))) sufs.add(+nm.slice(stem.length + 1));
    else if (mine.has(r.survey_uid) && !nm.endsWith("_스케치")) old++;                       // 예전 이름(No.01 · NO.1_CR_날짜) — 이름은 그대로 두고 장수만 셈
  }
  if (!single && !sufs.size && !old) return stem;
  const free = (k) => { while (sufs.has(k)) k++; sufs.add(k); return `${stem}-${String(k).padStart(2, "0")}`; };
  if (single) renameCrackPhoto(single, free(old + 1), rec);                 // 두 번째 사진부터: 첫 장 No.01 → No.01-01
  return free(old + 1);
}
// 사진 이름 바꾸기: 표시용 · 원본 파일 · 그 사진의 촬영본 스케치. 기록의 내용(notes)에 적힌 이름도 같이 (rec = 지금 고치는 중인 기록)
function renameCrackPhoto(id, nm, rec) {
  const p = q("SELECT name, survey_uid FROM photos WHERE uid=?", [id])[0]; if (!p) return;
  const was = p.name.replace(/\.[^.]+$/, ""), sk0 = was + "_스케치"; if (was === nm) return;
  const put = (u, name) => { run("UPDATE photos SET name=? WHERE uid=?", [name, u]); if (window.CO) CO.mark("ph", u); };
  put(id, nm + p.name.slice(was.length)); origRename(id, nm);
  for (const x of q("SELECT uid, name FROM photos WHERE survey_uid=?", [p.survey_uid])) if (x.name.startsWith(sk0)) put(x.uid, nm + x.name.slice(was.length));
  const fix = (r) => { let ch = false;
    for (const n of Array.isArray(r.notes) ? r.notes : []) if (n.t === "photo" && n.ph === id) { ch = true; n.pn = nm + p.name.slice(was.length); if (String(n.sn || "").startsWith(sk0)) n.sn = nm + n.sn.slice(was.length); }
    return ch; };
  if (rec) fix(rec);
  for (const r of S.recs) if (r.uid === p.survey_uid) fix(r);
  if (S.sel && S.sel.uid === p.survey_uid) fix(S.sel);
  const row = q("SELECT rec FROM surveys WHERE uid=? AND deleted=0", [p.survey_uid])[0], o = row && JSON.parse(row.rec);
  if (o && fix(o)) { run("UPDATE surveys SET rec=? WHERE uid=?", [JSON.stringify(o), o.uid]); if (window.CO) CO.mark("rec", o.uid); }
}
function nextPhotoName(base) {
  const used = new Set(q("SELECT name FROM photos WHERE name LIKE ?", [base + "_%"]).map((r) => r.name.replace(/\.[^.]+$/, "")));
  let k = 1; while (used.has(`${base}_${String(k).padStart(2, "0")}`)) k++;
  return `${base}_${String(k).padStart(2, "0")}`;
}

// ---- 진행 표시 (사진·PDF 올리기, 파일 열기·저장, PC 전송 …) — 화면을 덮고 "올리는 중…" + 진행
let busyN = 0;
function busy(text, sub = "") {
  let ov = $("#busy");
  if (!ov) { ov = el("div", { id: "busy" }, el("div", { class: "bz-card" }, el("div", { class: "bz-spin" }), el("b", { class: "bz-t" }), el("small", { class: "bz-s" }),
    el("div", { class: "bz-bar" }, el("i")))); document.body.append(ov); }
  busyN++; ov.classList.add("show");
  const set = (t, sb = "", frac = null) => { ov.querySelector(".bz-t").textContent = t; ov.querySelector(".bz-s").textContent = sb;
    const bar = ov.querySelector(".bz-bar"); bar.classList.toggle("on", frac != null); if (frac != null) bar.firstChild.style.width = Math.round(Math.max(0, Math.min(1, frac)) * 100) + "%"; };
  set(text, sub);
  let closed = false;
  return { set, close() { if (closed) return; closed = true; busyN = Math.max(0, busyN - 1); if (!busyN) ov.classList.remove("show"); } };
}
const paint = () => new Promise((r) => requestAnimationFrame(() => setTimeout(r, 0)));     // 표시가 먼저 그려지게
async function withBusy(text, fn, sub = "") { const b = busy(text, sub); await paint(); try { return await fn(b); } finally { b.close(); } }
window.withBusy = withBusy; window.busy = busy; window.paint = paint;

// 사진 저장 폴더: StrCAD › 사진 › 프로젝트 › 용도(균열검토 · 하중조사 …) ›
function photoSub(rec, eqc) {                      // 용도별 폴더 · (v2.76) 장비조사는 시험별 하위 폴더 (장비조사/SH_반발경도/)
  const p = rec && rec.purpose ? safeName(rec.purpose) : ""; if (!p) return "";
  const t = eqc && EQUIP_BY[eqc]; return t ? `${p}/${safeName(eqMark(t) + "_" + t.k)}/` : p + "/";
}
// (v2.76) 장비조사 사진 이름 = 1F_장비조사_SH-01 (두 번째부터 …_SH-01_02 …) — (v2.113) 앞에 도면 이름
function eqPhotoName(rec, eqc) {
  const e = (((rec.fields || {}).eq || {})[eqc]) || {};
  const base = `${sheetPart()}${namePart(rec.purpose || "장비조사")}_${EQUIP_BY[eqc] ? eqMark(EQUIP_BY[eqc]) : eqc}-${namePart(eqNoTxt(e.no) || "00")}`;
  const used = new Set(q("SELECT name FROM photos WHERE name LIKE ?", [base + "%"]).map((r) => r.name.replace(/\.[^.]+$/, "")));
  if (!used.has(base)) return base;
  let k = 2; while (used.has(`${base}_${String(k).padStart(2, "0")}`)) k++;
  return `${base}_${String(k).padStart(2, "0")}`;
}
// (v2.109) 사진 등록 = 원본을 기기 안 보관함에 넣는 데까지만 기다림. 축소본 · 원본 파일 저장은 뒤에서 (js/photoq.js)
async function addPhotoFiles(files, rec, eqc) {
  const imgs = [...files].filter((f) => f.type.startsWith("image/"));
  if (!imgs.length) return [];
  return withBusy("사진 등록 중…", async (b) => {
  const list = [];
  for (const f of imgs) {
    const id = "ph_" + uid().slice(0, 16), created = nowIso();
    const ext = ((f.name || "").match(/\.([A-Za-z0-9]{2,5})$/) || [, f.type === "image/png" ? "png" : "jpg"])[1].toLowerCase();
    const nm = eqc ? eqPhotoName(rec, eqc) : rec.label && (S.purposes[rec.purpose] || {}).crack ? crackPhotoName(rec) : nextPhotoName(photoBase(rec, f));     // 장비조사_SH-01 / No.01 · No.01-02 / 프로젝트_도면_날짜_번호_용도_순번
    run("INSERT INTO photos (uid, survey_uid, name, mime, data, created) VALUES (?,?,?,?,NULL,?)", [id, rec.uid, `${nm}.jpg`, "image/jpeg", created]);      // 축소본(data)은 뒤에서 채움
    if (window.CO) CO.mark("ph", id);
    list.push({ id, file: f, survey_uid: rec.uid, nm, dir: `StrCAD/사진/${safeName(S.meta.project)}/${photoSub(rec, eqc)}`, ext, eqc, created });
  }
  if (!(await PHQ.add(list))) {                              // 보관함에 못 넣음(공간 부족 등) → 예전처럼 축소본까지 기다림
    b.set("사진 등록 중…", `${imgs.length}장 — 저장 공간을 확인하세요`); await PHQ.flush();
  }
  persistSoon();
  return list.map((x) => x.id);
  });
}
// (v2.105) 원본 파일 이름 바꾸기 — 아직 저장을 기다리거나 저장하는 중이면 PHQ 가 새 이름으로 저장
function origRename(id, nm) { PHQ.renamed(id, nm); if (!PHQ.hasOrig(id) && window.FX && FX.renameOrig) FX.renameOrig(id, nm + ".jpg"); }
function shrinkImage(file, maxSide, quality) {
  return new Promise((resolve) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = async () => {
      try { await img.decode(); } catch (e) { /* 그릴 때 풀림 */ }      // (v2.109) 사진 푸는 동안 화면이 멈추지 않게
      const k = Math.min(1, maxSide / Math.max(img.naturalWidth, img.naturalHeight));
      const c = document.createElement("canvas");
      c.width = Math.round(img.naturalWidth * k); c.height = Math.round(img.naturalHeight * k);
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      URL.revokeObjectURL(url);
      c.toBlob((b) => resolve(b || file), "image/jpeg", quality);
    };
    img.onerror = () => { URL.revokeObjectURL(url); resolve(file); };
    img.src = url;
  });
}

// ---------------------------------------------------------------- 휴대폰 저장소 (내 파일 › Documents › StrCAD)
const FSP = () => window.Capacitor.Plugins.Filesystem;
const safeName = (t) => String(t || "미지정").replace(/[\\/:*?"<>|]/g, "_").trim() || "미지정";
async function ensureStorage() {
  try { const p = await FSP().checkPermissions(); if (p.publicStorage !== "granted") await FSP().requestPermissions(); } catch (e) { /* Android 11+: not needed */ }
}
async function writeBytesNative(path, bytes, directory) {
  const CH = 3 * 262144;                       // multiple of 3 → base64 pieces can be appended
  for (let i = 0; i === 0 || i < bytes.length; i += CH) {
    const part = b64(bytes.subarray(i, Math.min(bytes.length, i + CH)));
    if (i === 0) await FSP().writeFile({ path, data: part, directory, recursive: true });
    else await FSP().appendFile({ path, data: part, directory });
    if (!bytes.length) break;
  }
  return (await FSP().getUri({ path, directory })).uri;
}
// 저장은 항상 내 파일 › Documents › StrCAD.
// 앱을 지우고 다시 설치하면 예전 앱이 만든 같은 이름 파일은 덮어쓸 수 없음(안드로이드 저장소 규칙) → 이름 뒤에 시각을 붙여 Documents에 저장.
// Documents 자체에 못 쓸 때만 앱 전용 폴더로.
async function saveToDevice(rel, bytes) {
  await ensureStorage();
  const DOC = "내 파일 › Documents › ", where = (r) => DOC + r.split("/").join(" › ");
  const stamp = () => { const d = new Date(); return `${String(d.getHours()).padStart(2, "0")}${String(d.getMinutes()).padStart(2, "0")}${String(d.getSeconds()).padStart(2, "0")}`; };
  const alt = rel.replace(/(\.[^./]+)?$/, (ext) => `_${stamp()}${ext || ""}`);
  let last;
  for (const r of [rel, alt]) {
    try { const uri = await writeBytesNative(r, bytes, "DOCUMENTS"); return { uri, dir: "DOCUMENTS", rel: r, where: where(r) }; }
    catch (e) { last = e; console.warn("Documents 저장 실패", r, e); }
  }
  try { const uri = await writeBytesNative(rel, bytes, "EXTERNAL"); return { uri, dir: "EXTERNAL", rel, where: "내 파일 › Android › data › kr.strcad.survey › files › " + rel.split("/").join(" › ") + "  (Documents에 저장할 수 없어 앱 폴더에 저장)" }; }
  catch (e) { throw last || e; }
}
// (v2.76) 검측 삭제 → 휴대폰에 저장한 원본 사진도 지움 (실패해도 조용히)
function deleteOnDevice(path, dir) { try { if (!path) return; FSP().deleteFile({ path, directory: dir || "DOCUMENTS" }).catch(() => {}); } catch (e) { /* 없음 */ } }
function shareUri(uri, title) {
  return window.Capacitor.Plugins.Share.share({ title, dialogTitle: title, url: uri })
    .catch((e) => { if (!/cancel/i.test(String(e && e.message))) alert("공유 실패: " + (e.message || e) + "\n파일은 저장되어 있으니 내 파일 앱에서 보내세요."); });
}
function savedSheet(r, fname, extra) {
  const close = sheet((b) => b.append(el("h3", {}, "✔ 저장 완료"),
    el("div", { class: "saved-path" }, r.where),
    extra ? el("div", { class: "small" }, extra) : "",
    el("p", { class: "small" }, "카카오톡·메일로 보내려면 [공유하기]를 누르거나, 내 파일 앱에서 위 위치의 파일을 직접 보내세요. PC에는 USB·드라이브로 옮겨도 됩니다."),
    el("div", { class: "btns" }, el("div", { class: "sp" }), el("button", { class: "b gray", onclick: () => close() }, "닫기"),
      el("button", { class: "b ok", onclick: () => shareUri(r.uri, fname) }, "공유하기"))));
}

function b64(bytes) {
  let s = ""; const CH = 0x8000;
  for (let i = 0; i < bytes.length; i += CH) s += String.fromCharCode.apply(null, bytes.subarray(i, i + CH));
  return btoa(s);
}
async function nativeShare(bytes, fname, title) {
  const { Filesystem, Share } = window.Capacitor.Plugins;
  const w = await Filesystem.writeFile({ path: fname, data: b64(bytes), directory: "CACHE" });
  await Share.share({ title, dialogTitle: title, files: [w.uri] });
}

async function saveFile(opt) {
  if (!S.db) return;
  if (!guardEdit()) return;
  if (PHQ.size) await withBusy("사진 정리 중…", () => PHQ.flushOrig());      // (v2.109)
  saveMeta("mobile_saved", nowIso());
  const bytes = opt && opt.keys ? filteredBytes(opt.keys) : S.db.export();
  const fname = `${(S.meta.project || "현장조사").replace(/[\\/:*?"<>|]/g, "_")}_현장조사${opt && opt.suffix ? "_" + opt.suffix.replace(/[\\/:*?"<>|\s]/g, "_") : ""}_${today()}.strsv`;
  if (NATIVE) {
    try {
      const r = await withBusy("저장하는 중…", () => saveToDevice(`StrCAD/${fname}`, bytes), fname);
      if (!opt || !opt.keys) { S.changed = false; LEAVE.commit(); }
      const no = q("SELECT COUNT(*) AS n FROM orig")[0].n;
      savedSheet(r, fname, no ? `원본 사진 ${no}장: ${r.where.split(" › StrCAD")[0]} › StrCAD › 사진 › ${safeName(S.meta.project)} — PC로 옮길 때 이 '사진' 폴더도 함께 옮기면 PC가 원본으로 바꿉니다. (Wi-Fi 'PC로 보내기'는 원본을 자동 전송)` : "");
    } catch (e) { alert("저장 실패: " + (e.message || e)); }
    return;
  }
  const file = new File([bytes], fname, { type: "application/octet-stream" });
  if (navigator.canShare && navigator.canShare({ files: [file] })) {
    try { await navigator.share({ files: [file], title: fname }); toast("공유했습니다"); return; }
    catch (e) { if (e.name === "AbortError") return; }
  }
  const a = el("a", { href: URL.createObjectURL(file), download: fname });
  document.body.append(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 2000);
  if (!opt || !opt.keys) { S.changed = false; LEAVE.commit(); }
  toast(`저장: ${fname}`);
}

// ======================================================================= geometry
function P(x, y) { return [x - S.sheet.origin.ox, y - S.sheet.origin.oy]; }      // absolute → sheet-relative
function A(x, y) { return [x + S.sheet.origin.ox, y + S.sheet.origin.oy]; }      // sheet-relative → absolute
function memEnds(m) { const l = m.l; return [[l[0], l[1]], [l[l.length - 2], l[l.length - 1]]]; }
const FIELD_CHOICES = { use: Object.keys(LL_KDS), fin: Object.keys(FIN_GAMMA), ceil: Object.keys(CEIL_KN) };
function isPlaced(rec) { return !(rec.x == null && !rec.area && !rec.poly && rec.member == null); }
function polyRel(rec) { if (!rec.poly || rec.poly.length < 6) return null; const o = []; for (let i = 0; i + 1 < rec.poly.length; i += 2) o.push(...P(rec.poly[i], rec.poly[i + 1])); return o; }
function polyArea(flat) { let a = 0; for (let i = 0, n = flat.length / 2; i < n; i++) { const j = (i + 1) % n; a += flat[2 * i] * flat[2 * j + 1] - flat[2 * j] * flat[2 * i + 1]; } return Math.abs(a) / 2; }
function areaRect(rec) { const pl = polyRel(rec); if (pl) { const xs = pl.filter((_, i) => i % 2 === 0), ys = pl.filter((_, i) => i % 2); return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]; }
  if (!rec.area) return null; const [x0, y0] = P(rec.area[0], rec.area[1]), [x1, y1] = P(rec.area[2], rec.area[3]);
  return [Math.min(x0, x1), Math.min(y0, y1), Math.max(x0, x1), Math.max(y0, y1)]; }
function areaOf(rec) { const pl = polyRel(rec); if (pl) return polyArea(pl) / 1e6; const r = areaRect(rec); return r ? (r[2] - r[0]) * (r[3] - r[1]) / 1e6 : 0; }
function geom(rec) {             // → {type:'point', p} | {type:'span', a, b} in sheet-relative coords
  const ar = areaRect(rec);
  if (ar) return { type: "area", r: ar, poly: polyRel(rec), p: [(ar[0] + ar[2]) / 2, (ar[1] + ar[3]) / 2] };
  const m = S.sheet.byId.get(rec.member);
  if (m && m.k !== "c" && !m.cv && rec.t0 != null) {
    const [p1, p2] = memEnds(m);
    const at = (t) => [p1[0] + (p2[0] - p1[0]) * t, p1[1] + (p2[1] - p1[1]) * t];
    if (rec.t1 != null) return { type: "span", a: at(rec.t0), b: at(rec.t1) };
    return { type: "point", p: at(rec.t0) };
  }
  if (m && m.k === "c" && rec.dx != null) return { type: "point", p: [m.c[0] + rec.dx, m.c[1] + rec.dy] };
  return { type: "point", p: P(rec.x, rec.y) };
}
function anchor(rec) { const g = geom(rec); if (g.type === "span") return [(g.a[0] + g.b[0]) / 2, (g.a[1] + g.b[1]) / 2];
  if (g.type === "area") { if (g.poly) { let bi = 0; for (let i = 0; i < g.poly.length; i += 2) if (g.poly[i + 1] - g.poly[i] > g.poly[bi + 1] - g.poly[bi]) bi = i; return [g.poly[bi], g.poly[bi + 1]]; } return [g.r[0], g.r[3]]; }
  return g.p; }
function bubble(rec) { const a = anchor(rec); return [a[0] + (rec.bx || 0), a[1] + (rec.by || 0)]; }
function distSeg(px, py, x1, y1, x2, y2) {
  const dx = x2 - x1, dy = y2 - y1, L2 = dx * dx + dy * dy;
  if (L2 < 1e-9) return [Math.hypot(px - x1, py - y1), 0];
  const t = ((px - x1) * dx + (py - y1) * dy) / L2, tc = Math.max(0, Math.min(1, t));
  return [Math.hypot(px - (x1 + tc * dx), py - (y1 + tc * dy)), t];
}
function inPoly(x, y, flat) {
  let inside = false;
  for (let i = 0, n = flat.length / 2, j = n - 1; i < n; j = i++) {
    const xi = flat[2 * i], yi = flat[2 * i + 1], xj = flat[2 * j], yj = flat[2 * j + 1];
    if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi + 1e-30) + xi) inside = !inside;
  }
  return inside;
}
function locate(x, y, only) {     // sheet-relative point → {m, t, dxy, p, sk}
  const tol = 22 / S.view.s;
  if (!only && window.SK && SK.memberAt) {         // 스케치로 그린 보·기둥·벽체도 부재로
    const h = SK.memberAt(x, y);
    if (h) return { m: null, sk: SK.memberInfo(h.sk), p: h.p };
  }
  if (only) { const [p1, p2] = memEnds(only); let [, t] = distSeg(x, y, ...p1, ...p2); t = Math.max(0, Math.min(1, t));
    return { m: only, t, p: [p1[0] + (p2[0] - p1[0]) * t, p1[1] + (p2[1] - p1[1]) * t] }; }
  let best = null;
  for (const m of S.sheet.members) {
    if (m.k === "c") {
      if (m.p.length && inPoly(x, y, m.p)) return { m, dxy: [x - m.c[0], y - m.c[1]], p: [x, y] };
      const d = Math.hypot(x - m.c[0], y - m.c[1]);
      if (d <= tol && (!best || d < best.d)) best = { d, m };
      continue;
    }
    if (m.cv) continue;
    const [p1, p2] = memEnds(m);
    const [d, t] = distSeg(x, y, ...p1, ...p2);
    if (d <= Math.max(tol, m.w / 2) && (!best || d < best.d)) best = { d, m, t: Math.max(0, Math.min(1, t)) };
  }
  if (!best) return { m: null, p: [x, y] };
  if (best.m.k === "c") return { m: best.m, dxy: [0, 0], p: best.m.c };
  const [p1, p2] = memEnds(best.m);
  return { m: best.m, t: best.t, p: [p1[0] + (p2[0] - p1[0]) * best.t, p1[1] + (p2[1] - p1[1]) * best.t] };
}
function memberName(m) { if (!m) return ""; return m.n ? `${KIND_KO[m.k]} ${m.n}` : KIND_KO[m.k]; }
function memberSize(m) { return m ? m.s : ""; }
function nextNo(purpose) {
  const all = numRecs(), own = window.CO && CO.active() ? all.filter((r) => CO.mine(r)) : all, g = noGroup(purpose || S.purpose);
  return own.filter((r) => noGroup(r.purpose) === g).reduce((a, r) => Math.max(a, +r.no || 0), 0) + 1;
}

// ======================================================================= drawing
const cv = $("#cv"); const ctx = cv.getContext("2d");
function resize() { const r = cv.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
  cv.width = Math.round(r.width * dpr); cv.height = Math.round(r.height * dpr); ctx.setTransform(dpr, 0, 0, dpr, 0, 0); draw(); }
function w2s(x, y) { const v = S.view; return [(x - v.ox) * v.s, (v.oy - y) * v.s]; }
function s2w(sx, sy) { const v = S.view; return [sx / v.s + v.ox, v.oy - sy / v.s]; }
function fit() {
  if (!S.sheet) return;
  const r = cv.getBoundingClientRect(), e = S.sheet.ext;
  const s = 0.92 * Math.min(r.width / Math.max(e.w, 1), (r.height - 50) / Math.max(e.h, 1));
  S.fitS = s; S.view = { s, ox: e.w / 2 - r.width / 2 / s, oy: e.h / 2 + (r.height + 40) / 2 / s };
  draw();
}
// Android WebView drops whole paths whose coordinates are huge (deep zoom), so every segment is
// clipped to the visible rectangle (+margin) before it reaches the canvas.
let VW = 0, VH = 0; const VM = 40;
function clipSeg(x0, y0, x1, y1) {                 // Liang–Barsky against [-VM, VW+VM] × [-VM, VH+VM]
  let t0 = 0, t1 = 1; const dx = x1 - x0, dy = y1 - y0;
  const P = [-dx, dx, -dy, dy], Q = [x0 + VM, VW + VM - x0, y0 + VM, VH + VM - y0];
  for (let k = 0; k < 4; k++) {
    if (P[k] === 0) { if (Q[k] < 0) return null; continue; }
    const t = Q[k] / P[k];
    if (P[k] < 0) { if (t > t1) return null; if (t > t0) t0 = t; } else { if (t < t0) return null; if (t < t1) t1 = t; }
  }
  return [x0 + t0 * dx, y0 + t0 * dy, x0 + t1 * dx, y0 + t1 * dy];
}
function segTo(a, b) { const c = clipSeg(a[0], a[1], b[0], b[1]); if (c) { ctx.moveTo(c[0], c[1]); ctx.lineTo(c[2], c[3]); } }
function line(flat, i) { segTo(w2s(flat[i], flat[i + 1]), w2s(flat[i + 2], flat[i + 3])); }
function onScreen(x, y, m = VM) { return x > -m && y > -m && x < VW + m && y < VH + m; }
function clampS(s) { const f = S.fitS || s; return Math.min(Math.max(s, f / 8), f * 200); }   // zoom range 1/8 … 200×
function setView(s, ox, oy) { if (isFinite(s) && isFinite(ox) && isFinite(oy) && s > 0) S.view = { s, ox, oy }; }
function purposeColor(p) { return (S.purposes[p] || {}).color || "#d62828"; }

function draw() {
  const r = cv.getBoundingClientRect(); VW = r.width; VH = r.height;
  ctx.clearRect(0, 0, r.width, r.height);
  if (!S.sheet) return;
  const sh = S.sheet;
  if (!S.noOrig) drawSheetImage(sh);                   // 원본(PDF·사진) — 위 '원본' 버튼으로 켜고 끔
  ctx.lineWidth = 1;
  ctx.strokeStyle = "#a5d8e6"; ctx.setLineDash([6, 3]); ctx.beginPath();
  for (let i = 0; i < sh.grid.length; i += 4) line(sh.grid, i);
  ctx.stroke(); ctx.setLineDash([]);
  if (!S.noOrig) { ctx.strokeStyle = "#dcdcdc"; ctx.beginPath();        // 원본 캐드 도면선
    for (let i = 0; i < sh.bg.length; i += 4) line(sh.bg, i);
    ctx.stroke();
    const bt = sh.origin && sh.origin.bgt;                                // 원본 DXF 글자 (확대하면)
    if (bt && bt.length && S.view.s * 250 >= 4) {
      ctx.save(); ctx.fillStyle = "#9ca3af"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
      for (const [t, x, y, h, rot] of bt) {
        const px = h * S.view.s; if (px < 5) continue;
        const [sx, sy] = w2s(x, y); if (sx < -200 || sy < -50 || sx > VW + 200 || sy > VH + 50) continue;
        ctx.font = `${Math.min(40, px * 0.8).toFixed(1)}px sans-serif`;
        const r = rot <= 90 || rot >= 270 ? rot : rot - 180;
        if (r) { ctx.save(); ctx.translate(sx, sy); ctx.rotate(-r * Math.PI / 180); ctx.fillText(t, 0, 0); ctx.restore(); } else ctx.fillText(t, sx, sy);
      }
      ctx.restore();
    } }
  if (window.PV) PV.drawOverlay(ctx);                  // 전차도면 겹치기 (색 있는 부분만) — '전차' 버튼으로 켬/끔
  const pcSk = window.SK && SK.hasPc && SK.hasPc();          // PC 부재가 스케치로 들어와 있으면 스케치로만 그림 (겹치지 않게)
  for (const k of pcSk ? [] : ["w", "g", "b"]) {
    ctx.strokeStyle = KIND_COL[k]; ctx.lineWidth = k === "w" ? 3 : 2; ctx.beginPath();
    for (const m of sh.members) if (m.k === k) {
      for (let i = 0; i + 3 < m.l.length; i += 2) line(m.l, i);
    }
    ctx.stroke();
  }
  ctx.fillStyle = KIND_COL.c;
  for (const m of pcSk ? [] : sh.members) if (m.k === "c") {
    const [x, y] = w2s(...m.c);
    if (!onScreen(x, y, VM + m.b * S.view.s)) continue;
    if (m.p.length && m.b * S.view.s > 6) { ctx.strokeStyle = "#f4a3a3"; ctx.lineWidth = 1; ctx.beginPath();
      for (let i = 0; i < m.p.length; i += 2) { const q = w2s(m.p[i], m.p[i + 1]); i ? ctx.lineTo(q[0], q[1]) : ctx.moveTo(q[0], q[1]); }
      ctx.closePath(); ctx.stroke(); }
    ctx.beginPath(); ctx.arc(x, y, 3.5, 0, 7); ctx.fill();
  }
  // member names when zoomed in
  if (S.view.s * 300 > 6) {
    ctx.font = "11px sans-serif"; ctx.textAlign = "center";
    for (const m of pcSk ? [] : sh.members) if (m.k !== "c" && m.n && m.L * S.view.s > 60) {
      const [p1, p2] = memEnds(m); const c = clipSeg(...w2s(...p1), ...w2s(...p2)); if (!c) continue;
      const a = [c[0], c[1]], b = [c[2], c[3]];
      ctx.fillStyle = KIND_COL[m.k]; ctx.fillText(m.n, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2 - 6);
    }
  }
  // selected member
  const cur = S.edit || S.sel;
  if (cur) { const m = sh.byId.get(cur.member); if (m && m.k !== "c") { ctx.strokeStyle = "#f59e0bcc"; ctx.lineWidth = 7; ctx.beginPath();
    for (let i = 0; i + 3 < m.l.length; i += 2) line(m.l, i); ctx.stroke(); } }
  if (S.hlMem && S.hlMem.size) { ctx.strokeStyle = "#f59e0bcc"; ctx.lineWidth = 6; ctx.beginPath();      // 목록 단면 → 같은 부재 (도면 부재)
    for (const m of sh.members) if (S.hlMem.has(m.i)) { if (m.k === "c") { const [x, y] = w2s(...m.c); ctx.moveTo(x + 9, y); ctx.arc(x, y, 9, 0, 7); }
      else for (let i = 0; i + 3 < m.l.length; i += 2) line(m.l, i); }
    ctx.stroke(); }
  if (window.SK) SK.draw();
  // survey bubbles
  for (const rec of S.recs) if (recVisible(rec) && ownerVisible(rec) && isPlaced(cur && rec.uid === cur.uid ? (S.edit || rec) : rec)) drawRec(rec, cur && rec.uid === cur.uid ? (S.edit || rec) : rec, cur && rec.uid === cur.uid);
  if (window.PO) PO.draw();
  drawLeadDraft();
  if (window.DV) DV.drawDraft(ctx);
  if (window.TLS) { if (TLS.rec && !S.recs.some((r) => r.uid === TLS.rec.uid)) drawRec(TLS.rec, TLS.rec, true); TLS.drawDraft(); }
  if (S.areaDraft) { const [x0, y0, x1, y1] = S.areaDraft, a = w2s(Math.min(x0, x1), Math.max(y0, y1)), b = w2s(Math.max(x0, x1), Math.min(y0, y1));
    ctx.save(); ctx.strokeStyle = purposeColor(S.purpose); ctx.lineWidth = 2; ctx.setLineDash([6, 4]); ctx.strokeRect(a[0], a[1], b[0] - a[0], b[1] - a[1]);
    const A = Math.abs((x1 - x0) * (y1 - y0)) / 1e6; ctx.setLineDash([]); ctx.font = "bold 12px sans-serif"; ctx.fillStyle = purposeColor(S.purpose);
    ctx.fillText(`${(Math.abs(x1 - x0) / 1000).toFixed(2)} × ${(Math.abs(y1 - y0) / 1000).toFixed(2)} m · ${A.toFixed(1)} m²`, a[0] + 4, a[1] - 6); ctx.restore(); }
  if (S.edit && !S.recs.some((r) => r.uid === S.edit.uid) && isPlaced(S.edit)) drawRec(S.edit, S.edit, true);
  if (S.polyDraft && S.polyDraft.length) { const col = purposeColor(S.purpose), pts = S.polyDraft.map((p) => w2s(...p));
    ctx.save(); ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineWidth = 2; ctx.setLineDash([6, 4]); ctx.beginPath();
    pts.forEach((v, i) => (i ? ctx.lineTo(...v) : ctx.moveTo(...v))); if (pts.length > 2) { ctx.closePath(); ctx.globalAlpha = 0.12; ctx.fill(); ctx.globalAlpha = 1; } ctx.stroke(); ctx.setLineDash([]);
    pts.forEach((v, i) => { ctx.beginPath(); ctx.arc(v[0], v[1], i ? 5 : 9, 0, 7); i ? ctx.fill() : ctx.stroke(); });
    if (S.polyDraft.length > 2) { const fl = S.polyDraft.flat(); ctx.font = "bold 12px sans-serif"; ctx.fillText(`${(polyArea(fl) / 1e6).toFixed(1)} m²`, pts[0][0] + 12, pts[0][1] - 10); }
    ctx.restore(); }
  if (S.spanStart) { const a = w2s(...S.spanStart.p); ctx.fillStyle = purposeColor(S.purpose); ctx.beginPath(); ctx.arc(a[0], a[1], 7, 0, 7); ctx.fill(); }
  if (window.PV) PV.draw(ctx);                       // 전차비교: 고른 전차 손상 · 외관사진 위치
  if (window.NS) NS.drawCalib();
}
function arrowHead(px, py, ux, uy, L = 13, W = 5.5) {
  ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(px - ux * L - uy * W, py - uy * L + ux * W); ctx.lineTo(px - ux * L + uy * W, py - uy * L - ux * W); ctx.closePath(); ctx.fill();
}
// 지시선 미리보기 (검측점 새로 놓기 · 이동 · 복사)
function drawLeadDraft() {
  const d = S.leadDraft && S.leadDraft.b ? S.leadDraft : (S.leadPick && $("#modal").classList.contains("show") ? S.leadPick : null);
  if (!d) return;
  const [ax, ay] = w2s(...d.a), [bx, by] = d.b ? w2s(...d.b) : [ax + 26, ay - 30];
  const col = S.leadAct || d.rec ? "#f28c28" : "#334155", R = 14, L = Math.hypot(ax - bx, ay - by);
  ctx.save(); ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineWidth = 2; ctx.setLineDash([6, 4]);
  const bare = d === S.leadPick && d.mark === "none";                  // 지시선없음 = 번호만
  if (L > R && !bare) { ctx.beginPath(); ctx.moveTo(bx + (ax - bx) * R / L, by + (ay - by) * R / L); ctx.lineTo(ax, ay); ctx.stroke(); }
  ctx.setLineDash([]);
  if (bare) { /* 점도 없음 */ } else if (S.leadPick && S.leadPick.mark === "arrow" && L > R) arrowHead(ax, ay, (ax - bx) / L, (ay - by) / L); else { ctx.beginPath(); ctx.arc(ax, ay, 4, 0, 7); ctx.fill(); }
  ctx.fillStyle = "#fff"; ctx.beginPath(); ctx.arc(bx, by, R, 0, 7); ctx.fill(); ctx.setLineDash([4, 3]); ctx.stroke(); ctx.setLineDash([]);
  ctx.fillStyle = col; ctx.font = "bold 13px sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
  const lr = d.rec || (S.leadAct && S.leadAct.rec);
  ctx.fillText(lr ? String(lr.label || lr.no) : "?", bx, by + 0.5); ctx.restore();
}
function drawRec(_r, rec, hl) {
  const sel = S.edit || S.sel;
  if (!hl && sel && sameCrack(rec, sel)) hl = "sib";
  const col = window.PV && PV.isPrev(rec) ? PV.recColor(rec) : purposeColor(rec.purpose), g = geom(rec);     // 전차검토: 초록(검측) · 빨강(범위확대)
  let px, py;
  if (window.TLS && TLS.isLine(rec)) TLS.drawLine(rec, col, hl);      // (v2.125) 기울기 화살표 · 부동침하 측정선
  ctx.strokeStyle = col; ctx.fillStyle = col;
  const [bx, by] = w2s(...bubble(rec)), R = hl ? 15 : 13;
  if (g.type === "area") {
    const a = w2s(g.r[0], g.r[3]), b = w2s(g.r[2], g.r[1]);
    ctx.save(); ctx.beginPath();
    if (g.poly) { for (let i = 0; i < g.poly.length; i += 2) { const v = w2s(g.poly[i], g.poly[i + 1]); i ? ctx.lineTo(...v) : ctx.moveTo(...v); } ctx.closePath(); }
    else ctx.rect(a[0], a[1], b[0] - a[0], b[1] - a[1]);
    ctx.globalAlpha = hl ? 0.22 : 0.12; ctx.fill(); ctx.globalAlpha = 1;
    ctx.lineWidth = hl ? 3 : 2; ctx.setLineDash([10, 5]); ctx.stroke(); ctx.setLineDash([]);
    const fl = rec.fields || {}, w = b[0] - a[0];
    if (w > 70) { const lines = [fl.use, [fl.fin, fl.fin_t ? fl.fin_t + "mm" : ""].filter(Boolean).join(" "), fl.ceil, loadText(fl)].filter(Boolean);
      ctx.font = "bold 12px sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
      const cx = (a[0] + b[0]) / 2, cy = (a[1] + b[1]) / 2 - (lines.length - 1) * 8;
      lines.slice(0, Math.max(1, Math.floor((b[1] - a[1]) / 16))).forEach((t, i) => { ctx.lineWidth = 3; ctx.strokeStyle = "#fff"; ctx.strokeText(t, cx, cy + i * 16, w - 8); ctx.fillStyle = col; ctx.fillText(t, cx, cy + i * 16, w - 8); }); }
    ctx.restore(); ctx.strokeStyle = col; ctx.fillStyle = col; [px, py] = w2s(...anchor(rec));
  } else if (g.type === "span") { const a = w2s(...g.a), b = w2s(...g.b); ctx.lineWidth = hl ? 11 : 7; ctx.lineCap = "round";
    ctx.beginPath(); segTo(a, b); ctx.stroke(); ctx.lineCap = "butt"; px = (a[0] + b[0]) / 2; py = (a[1] + b[1]) / 2; }
  else { [px, py] = w2s(...g.p); if (onScreen(px, py) && rec.mark !== "arrow" && rec.mark !== "none") { ctx.beginPath(); ctx.arc(px, py, 3.5, 0, 7); ctx.fill(); } }
  if (!onScreen(bx, by) && !onScreen(px, py)) return;
  const d = rec.mark === "none" || (g.type === "area" && rec.mark === "top") ? 0 : Math.hypot(px - bx, py - by);     // 지시선없음(v2.122) · 하중조사(번호는 영역 위)
  if (d > R) { ctx.lineWidth = 2; ctx.beginPath(); segTo([bx + (px - bx) * R / d, by + (py - by) * R / d], [px, py]); ctx.stroke();
    if (rec.mark === "arrow") arrowHead(px, py, (px - bx) / d, (py - by) / d); }
  const eqL = (S.purposes[rec.purpose] || {}).equip ? eqLabels(rec) : [];
  if (eqL.length) {                                  // 장비조사: 빨간 글자 상자 (PH-10 / CO-10 / RC-01)
    ctx.font = "bold 12px sans-serif";
    const [hw2, hh2] = eqBox(eqL), x0 = bx - hw2, y0 = by - hh2;
    ctx.fillStyle = "#fff"; ctx.fillRect(x0, y0, hw2 * 2, hh2 * 2); ctx.lineWidth = hl ? 3 : 2; ctx.strokeStyle = col; ctx.strokeRect(x0, y0, hw2 * 2, hh2 * 2);
    if (hl) { ctx.strokeStyle = "#f59e0b"; ctx.lineWidth = 3; ctx.strokeRect(x0 - 4, y0 - 4, hw2 * 2 + 8, hh2 * 2 + 8); }
    ctx.fillStyle = col; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    eqL.forEach((t, i) => ctx.fillText(t, bx, y0 + 4 + 7 + i * 15)); ctx.textBaseline = "alphabetic";
    return;
  }
  const txt = String(rec.label || rec.no);
  ctx.font = "bold 12px sans-serif"; const hw = Math.max(R, ctx.measureText(txt).width / 2 + 8);
  const shape = (pad) => { ctx.beginPath(); if (hw > R) { const r = R + pad, w = hw + pad; ctx.moveTo(bx - w + r, by - r); ctx.lineTo(bx + w - r, by - r); ctx.arc(bx + w - r, by, r, -Math.PI / 2, Math.PI / 2);
    ctx.lineTo(bx - w + r, by + r); ctx.arc(bx - w + r, by, r, Math.PI / 2, Math.PI * 1.5); ctx.closePath(); } else ctx.arc(bx, by, R + pad, 0, 7); };
  ctx.fillStyle = "#fff"; ctx.lineWidth = hl ? 4 : 3; shape(0); ctx.fill(); ctx.stroke();
  if (hl) { ctx.strokeStyle = hl === "sib" ? "#fbbf24" : "#f59e0b"; ctx.lineWidth = 3; if (hl === "sib") ctx.setLineDash([4, 3]); shape(5); ctx.stroke(); ctx.setLineDash([]); }
  ctx.fillStyle = col; ctx.textAlign = "center"; ctx.textBaseline = "middle";
  ctx.fillText(txt, bx, by + 0.5); ctx.textBaseline = "alphabetic";
}

// ======================================================================= touch / mouse
const ptrs = new Map(), ptrType = new Map(); let gesture = null;
// ---- 편집/뷰어 · 펜 전용 (손가락은 이동·확대만)
S.viewOnly = (() => { try { return localStorage.getItem("viewOnly") === "1"; } catch (e) { return false; } })();
S.penOnly = (() => { try { return localStorage.getItem("penOnly") !== "0"; } catch (e) { return true; } })();
function syncInputBtns() {
  const m = $("#btnEditMode"), p = $("#btnPen");
  const lab = (icon, tx) => [ic(icon, 17), el("span", { class: "tx" }, tx)];         // 선 아이콘 (js/icons.js)
  if (m) { m.replaceChildren(...lab(S.viewOnly ? "eye" : "edit", S.viewOnly ? "뷰어" : "편집")); m.classList.toggle("viewing", S.viewOnly); }
  if (p) { p.replaceChildren(...lab(S.penOnly ? "pen" : "hand", S.penOnly ? "펜" : "손")); p.classList.toggle("hand", !S.penOnly); p.title = S.penOnly ? "펜 전용 — 손가락은 이동·확대만" : "손으로도 입력"; }
  document.body.classList.toggle("viewonly", S.viewOnly);
}
function setViewOnly(v) { S.viewOnly = v; try { localStorage.setItem("viewOnly", v ? "1" : "0"); } catch (e) { /* ignore */ }
  if (v) { if (S.edit && !guardEdit()) { S.viewOnly = false; return; } S.placing = null; S.spanStart = null; S.polyDraft = null; closePanel(); if (window.SK) SK.cancel(); }
  syncInputBtns(); hint(v ? "👁 뷰어 — 눌러도 입력되지 않습니다 (보기·이동·확대만)" : "✎ 편집 — 입력할 수 있습니다"); setTimeout(() => hint(""), 2200); draw(); }
function setPenOnly(v) { S.penOnly = v; try { localStorage.setItem("penOnly", v ? "1" : "0"); } catch (e) { /* ignore */ }
  syncInputBtns(); toast(v ? "🖊 펜 전용 — 손가락은 이동·확대만 (입력 안 됨)" : "☝ 손 입력 켬 — 손가락으로도 찍고 그립니다", 2600); }
let penHintAt = 0;
function penHint() { if (Date.now() - penHintAt < 4000) return; penHintAt = Date.now();
  toast("🖊 펜 전용 — 손가락은 이동·확대만. 손으로 입력하려면 위쪽 🖊 버튼을 눌러 ☝ 손으로 바꾸세요", 3000); }
cv.addEventListener("pointerdown", (e) => {
  const touch = e.pointerType === "touch";
  if (S.penOnly && touch && [...ptrType.values()].includes("pen")) return;          // 펜으로 쓰는 중 손바닥 무시
  if (S.penOnly && e.pointerType === "pen") {                                        // 펜이 닿으면 손가락 제스처는 버림
    for (const [id, t] of [...ptrType]) if (t === "touch") { ptrs.delete(id); ptrType.delete(id); }
    if (gesture && gesture.type !== "sketch") gesture = null;
  }
  cv.setPointerCapture(e.pointerId); ptrs.set(e.pointerId, [e.offsetX, e.offsetY]); ptrType.set(e.pointerId, e.pointerType);
  const noInput = S.viewOnly || (S.penOnly && touch);
  if (ptrs.size === 1 && !noInput && S.mode === "sketch" && window.SK && !(window.NS && NS.calibrating)) { gesture = { type: "sketch", view: { ...S.view } }; SK.down(e.offsetX, e.offsetY); return; }
  if (ptrs.size === 1 && !noInput && window.PO && PO.active() && !(window.NS && NS.calibrating)) { gesture = { type: "po" }; PO.down(e.offsetX, e.offsetY); return; }      // (v2.105) 검측점 영역선택 · 지우기
  if (ptrs.size === 2 && gesture && gesture.type === "po") PO.cancel();
  if (ptrs.size === 2 && gesture && (gesture.type === "lead" || gesture.type === "bubdrag")) S.leadDraft = null;
  if (ptrs.size === 2 && gesture && gesture.type === "sketch") SK.cancel();
  if (ptrs.size === 2 && gesture && gesture.type === "area") { S.areaDraft = null; }
  if (ptrs.size === 2 && gesture && gesture.type === "dev" && window.DV) { DV.up(true); }
  if (ptrs.size === 2 && gesture && gesture.type === "ts") TLS.up(true);
  if (ptrs.size === 1 && !noInput && S.mode === "tilt" && window.TLS && !(window.NS && NS.calibrating)) {     // (v2.125) 기울기 화살표 · 부동침하 점
    gesture = { type: "ts", x0: e.offsetX, y0: e.offsetY, moved: false }; TLS.down(...s2w(e.offsetX, e.offsetY)); return;
  }
  if (ptrs.size === 1 && !noInput && S.mode === "dev" && window.DV && !(window.NS && NS.calibrating)) {     // (v2.75) 전개도: 끌어서 구간
    const [x, y] = s2w(e.offsetX, e.offsetY);
    if (DV.down(x, y)) { gesture = { type: "dev", x0: e.offsetX, y0: e.offsetY, moved: false }; return; }
  }
  if (ptrs.size === 1 && !noInput && (S.mode === "point" || S.mode === "load") && S.areaPending && areaShape() === "rect" && !S.placing && !(window.NS && NS.calibrating)) {
    const [x, y] = s2w(e.offsetX, e.offsetY);
    const hit = bubbleHit(x, y);
    if (!hit) { gesture = { type: "area", x0: e.offsetX, y0: e.offsetY, w0: [x, y], moved: false }; return; }
  }
  if (ptrs.size === 1 && !noInput && S.mode === "point" && S.placing && !(window.NS && NS.calibrating)) {     // 균열 위치 놓기: 누른 곳 = 점, 끌어서 놓은 곳 = 번호
    const [x, y] = s2w(e.offsetX, e.offsetY);
    gesture = { type: "placedrag", x0: e.offsetX, y0: e.offsetY, moved: false }; S.leadDraft = { a: [x, y], b: null }; return;
  }
  if (ptrs.size === 1 && !noInput && S.mode === "point" && !S.placing && !S.areaPending && !S.polyDraft && !(window.NS && NS.calibrating)) {
    const [x, y] = s2w(e.offsetX, e.offsetY);           // 검측점: 누른 곳 = 점, 끌어서 놓은 곳 = 번호(지시선)
    const bh = bubbleHit(x, y);
    if (bh && S.lastBubTap && S.lastBubTap.uid === bh.uid && Date.now() - S.lastBubTap.t < 500 && isMine(bh)) {   // 두 번째 터치 + 끌기 = 지시선(번호) 옮기기
      S.lastBubTap = null; gesture = { type: "bubdrag", rec: bh, x0: e.offsetX, y0: e.offsetY, moved: false }; S.leadDraft = { a: anchor(bh), b: [x, y], rec: bh }; return;
    }
    if (S.leadAct && S.leadAct.kind === "bubble") { gesture = { type: "lead", x0: e.offsetX, y0: e.offsetY, moved: true }; S.leadDraft = { a: anchor(S.leadAct.rec), b: null }; S.leadDraft.b = leadEnd(e); draw(); return; }
    if (S.leadAct || !bubbleHit(x, y)) { gesture = { type: "lead", x0: e.offsetX, y0: e.offsetY, moved: false }; S.leadDraft = { a: [x, y], b: null }; return; }
  }
  if (ptrs.size === 1) {
    const [x, y] = s2w(e.offsetX, e.offsetY);
    const hit = bubbleHit(x, y);
    const g = gesture = { type: "tap", x0: e.offsetX, y0: e.offsetY, moved: false, bubble: hit && isMine(hit) && !noInput && S.mode !== "point" && S.mode !== "load" ? hit : null, view: { ...S.view }, noTap: S.penOnly && touch && !S.viewOnly };
    if (hit && !noInput && (S.mode === "point" || S.mode === "load")) g.lp = setTimeout(() => {      // 번호 길게 누르기 → 이동·복사·수정
      if (gesture !== g || g.moved) return; g.longed = true; try { navigator.vibrate && navigator.vibrate(30); } catch (er) { /* ignore */ } recActions(hit); }, 500);
  } else if (ptrs.size === 2) {
    const [a, b] = [...ptrs.values()];
    gesture = { type: "pinch", d0: Math.hypot(a[0] - b[0], a[1] - b[1]), c0: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], view: { ...S.view } };
  }
});
// (v2.105) 지시선 끝(번호 위치) — 직교를 켜면 점에서 가로 · 세로로만
function leadEnd(e) { const p = s2w(e.offsetX, e.offsetY); return window.PO && S.leadDraft ? PO.orthoPt(S.leadDraft.a, p) : p; }
cv.addEventListener("pointermove", (e) => {
  if (!ptrs.has(e.pointerId) || !gesture) return;
  ptrs.set(e.pointerId, [e.offsetX, e.offsetY]);
  if (gesture.type === "pinch" && ptrs.size === 2) {
    const [a, b] = [...ptrs.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]), c = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    const v0 = gesture.view, k = d / Math.max(gesture.d0, 1), s = clampS(v0.s * k);
    const wx = gesture.c0[0] / v0.s + v0.ox, wy = v0.oy - gesture.c0[1] / v0.s;
    setView(s, wx - c[0] / s, wy + c[1] / s); draw(); return;
  }
  if (gesture.type === "sketch") { SK.move(e.offsetX, e.offsetY); return; }
  if (gesture.type === "po") { PO.move(e.offsetX, e.offsetY); return; }
  if (gesture.type === "dev") {
    if (!gesture.moved && Math.hypot(e.offsetX - gesture.x0, e.offsetY - gesture.y0) < 8) return;
    gesture.moved = true; DV.move(...s2w(e.offsetX, e.offsetY)); return;
  }
  if (gesture.type === "ts") {
    if (!gesture.moved && Math.hypot(e.offsetX - gesture.x0, e.offsetY - gesture.y0) < 8) return;
    gesture.moved = true; TLS.move(...s2w(e.offsetX, e.offsetY)); return;
  }
  if (gesture.type === "bubdrag") {
    if (!gesture.moved && Math.hypot(e.offsetX - gesture.x0, e.offsetY - gesture.y0) < 6) return;
    gesture.moved = true; S.leadDraft.b = leadEnd(e); draw(); return;
  }
  if (gesture.type === "lead" || gesture.type === "placedrag") {
    if (!gesture.moved && Math.hypot(e.offsetX - gesture.x0, e.offsetY - gesture.y0) < 10) return;
    gesture.moved = true; S.leadDraft.b = leadEnd(e); draw(); return;
  }
  if (gesture.type === "area") {
    if (!gesture.moved && Math.hypot(e.offsetX - gesture.x0, e.offsetY - gesture.y0) < 8) return;
    gesture.moved = true; const [x, y] = s2w(e.offsetX, e.offsetY); S.areaDraft = [...gesture.w0, x, y]; draw(); return;
  }
  const dx = e.offsetX - gesture.x0, dy = e.offsetY - gesture.y0;
  if (!gesture.moved && Math.hypot(dx, dy) < 8) return;
  gesture.moved = true; clearTimeout(gesture.lp);
  if (gesture.bubble) {                         // drag a number bubble
    const rec = editTarget(gesture.bubble); const a = anchor(rec); const [x, y] = s2w(e.offsetX, e.offsetY);
    rec.bx = x - a[0]; rec.by = y - a[1]; gesture.bubbleRec = rec; draw(); return;
  }
  const v0 = gesture.view; setView(v0.s, v0.ox - dx / v0.s, v0.oy + dy / v0.s); draw();
});
function endPtr(e) {
  if (!ptrs.has(e.pointerId)) return;
  ptrs.delete(e.pointerId); ptrType.delete(e.pointerId);
  if (!gesture) return;
  if (gesture.type === "pinch") { if (ptrs.size === 0) gesture = null; return; }
  if (gesture.type === "po") { gesture = null; PO.up(e.offsetX, e.offsetY, e.type === "pointercancel"); return; }
  if (gesture.type === "sketch") { gesture = null; SK.up(e.offsetX, e.offsetY, e.type === "pointercancel"); return; }
  if (gesture.type === "ts") { gesture = null; TLS.up(e.type === "pointercancel"); return; }
  if (gesture.type === "dev") { const g = gesture; gesture = null; DV.up(e.type === "pointercancel" && g.moved); return; }
  if (gesture.type === "bubdrag") {
    const g = gesture; gesture = null; const d = S.leadDraft; S.leadDraft = null;
    if (!g.moved && e.type !== "pointercancel") { if (window.SK) SK.clearSel(); showRec(g.rec.uid, true); return; }      // 두 번 누르기 = 선택 (도면을 가리지 않게 표시만, 수정은 길게)
    if (g.moved && d && e.type !== "pointercancel") {
      const rec = JSON.parse(JSON.stringify(S.recs.find((x) => x.uid === g.rec.uid) || g.rec));
      applyLead(rec, { bub: d.b }); rec.updated = nowIso(); hist("번호 위치", () => saveRec(rec));
      if (S.sel && S.sel.uid === rec.uid && !S.edit) { S.sel = null; closePanel(); }      // 옮긴 뒤 선택 표시 없앰
      renderList();
    }
    draw(); return;
  }
  if (gesture.type === "placedrag") {
    const g = gesture; gesture = null; const d = S.leadDraft; S.leadDraft = null;
    if (!d || e.type === "pointercancel") { draw(); return; }
    placeRec(d.a[0], d.a[1], g.moved && d.b ? { bub: d.b } : null); return;
  }
  if (gesture.type === "lead") {
    const g = gesture; gesture = null; const d = S.leadDraft; S.leadDraft = null;
    if (!d || e.type === "pointercancel") { draw(); return; }
    if (S.pvPlace && window.PV) { PV.placeAt(d.a, g.moved ? d.b : null); draw(); return; }      // 전차비교 '위치 찍기'
    if (!g.moved && !S.leadAct) { draw(); hint("검측점: 점을 누른 채 끌어서 번호(지시선) 위치에 놓으세요"); setTimeout(() => hint(""), 2200); return; }
    leadFinish(d.a, g.moved ? d.b : null); return;
  }
  if (gesture.type === "area") {
    const g = gesture; gesture = null; const d = S.areaDraft; S.areaDraft = null;
    if (!g.moved || !d || e.type === "pointercancel") { draw(); hint("하중조사: 끌어서 영역(사각형)을 그리세요"); setTimeout(() => hint(""), 1800); return; }
    if (Math.abs(d[2] - d[0]) * S.view.s < 12 || Math.abs(d[3] - d[1]) * S.view.s < 12) { draw(); return; }
    newAreaRec(d); return;
  }
  const g = gesture; gesture = null; clearTimeout(g.lp);
  if (g.longed) return;
  if (g.bubble && g.moved) {                     // 번호 옮기기: 저장만 하고 현장조사 창은 열지 않음
    const rec = g.bubbleRec; if (rec && !(S.edit && S.edit.uid === rec.uid)) saveRec(rec); draw(); return; }
  if (!g.moved) { if (g.noTap) { if (S.sheet && !S.placing) penHint(); else if (S.placing) tap(...s2w(e.offsetX, e.offsetY)); return; } tap(...s2w(e.offsetX, e.offsetY)); }
}
cv.addEventListener("pointerup", endPtr); cv.addEventListener("pointercancel", endPtr);
cv.addEventListener("wheel", (e) => { e.preventDefault(); const k = e.deltaY < 0 ? 1.2 : 1 / 1.2; const [wx, wy] = s2w(e.offsetX, e.offsetY);
  const s = clampS(S.view.s * k); setView(s, wx - e.offsetX / s, wy + e.offsetY / s); draw(); }, { passive: false });

// 장비조사 글자 상자 반폭 · 반높이 (화면 px)
function eqBox(lines) { const w = Math.max(...lines.map((t) => t.length)) * 7.4 + 10; return [w / 2, (lines.length * 15 + 8) / 2]; }
function bubbleHit(x, y) {
  for (let i = S.recs.length - 1; i >= 0; i--) {
    const r = S.edit && S.edit.uid === S.recs[i].uid ? S.edit : S.recs[i];
    if (!recVisible(r) || !ownerVisible(r) || !isPlaced(r)) continue;
    const [bx, by] = bubble(r);
    const eqL = (S.purposes[r.purpose] || {}).equip ? eqLabels(r) : [];
    if (eqL.length) { const [hw, hh] = eqBox(eqL); if (Math.abs(x - bx) * S.view.s <= hw + 4 && Math.abs(y - by) * S.view.s <= hh + 4) return S.recs[i]; continue; }
    if (Math.hypot(x - bx, y - by) * S.view.s <= 18) return S.recs[i];
  }
  return null;
}
function editTarget(rec) { return S.edit && S.edit.uid === rec.uid ? S.edit : rec; }

function tap(x, y) {
  if (!S.sheet) return;
  if (window.NS && NS.tapCalib(x, y)) return;
  if (S.placing) { placeRec(x, y); return; }
  if (S.viewOnly) {                               // 뷰어: 번호를 누르면 위치·내용만, 입력 없음
    const h = bubbleHit(x, y);
    if (h) { showRec(h.uid, true); hint(`${h.label || "#" + h.no} ${listValue(h, "summary")}`.slice(0, 60)); setTimeout(() => hint(""), 2500); }
    else if (S.sel) { S.sel = null; draw(); renderList(); }
    return;
  }
  const PP = S.purposes[S.purpose] || {};
  if ((S.mode === "point" || S.mode === "load") && S.areaPending && areaShape() === "poly") {
    const h0 = !S.polyDraft && bubbleHit(x, y); if (h0) { selectRec(h0.uid); return; }
    polyTap(x, y); return; }
  const hit = bubbleHit(x, y);
  if (hit && !S.spanStart && (S.mode === "point" || S.mode === "load")) {   // 번호: 한 번 = 반응 없음(선택돼 있으면 해제), 두 번 = 선택, 두 번째에 끌기 = 지시선 이동, 길게 = 이동·복사·수정
    const now = Date.now();
    if (S.sel && S.sel.uid === hit.uid) { if (S.edit && !guardEdit()) return; S.sel = null; closePanel(); renderList(); draw(); S.lastBubTap = null; return; }
    S.lastBubTap = { uid: hit.uid, t: now };      // 다음 터치를 끌면 지시선 이동 (pointerdown 'bubdrag')
    return;
  }
  if (hit && !S.spanStart) { selectRec(hit.uid); return; }
  if (S.mode === "view") { if (!guardEdit()) return; S.sel = null; closePanel(); draw(); renderList(); return; }
  if (S.mode === "point" || S.mode === "load") { if (S.sel) { S.sel = null; closePanel(); renderList(); draw(); } return; }   // 새 검측점은 끌어서 (leadFinish)
  if (PP.crack || PP.area || S.purpose === "기타") { const L = locate(x, y); newRec(L.m, L.t ?? null, null, L.p, L.dxy); return; }
  if (!S.spanStart) {
    const L = locate(x, y);
    if (!L.m || L.m.k === "c") { hint("구간은 보·거더·벽 위에서 시작하세요"); setTimeout(() => hint(""), 1800); return; }
    S.spanStart = { m: L.m, t: L.t, p: L.p }; hint(`${memberName(L.m)} 위에서 끝점을 누르세요`); draw(); return;
  }
  const st = S.spanStart; S.spanStart = null; hint("");
  const L = locate(x, y, st.m);
  if (Math.abs(L.t - st.t) * st.m.L < 50) { toast("구간이 너무 짧습니다"); draw(); return; }
  const [a, b] = [Math.min(st.t, L.t), Math.max(st.t, L.t)];
  newRec(st.m, a, b, [(st.p[0] + L.p[0]) / 2, (st.p[1] + L.p[1]) / 2]);
}

// ---- 검측점 새로 놓기: 끌어서 번호 위치 → 점/화살표 → 용도
function skSurvey(sk, info) {       // 목록의 '검측 안됨' 부재 길게 누르기 → 그 부재에 검측점 추가
  if (!guardEdit()) return;
  sheet((b) => {
    const close = () => $("#modal").classList.remove("show");
    b.append(el("h3", {}, `${info.label} (스케치)`), el("p", { class: "small" }, `크기 ${info.b || "?"}${info.h ? "×" + info.h : ""} · 아직 검측하지 않은 부재입니다.`),
      el("div", { class: "btns" }, el("button", { class: "b gray", onclick: () => { close(); SK.focusUid(sk.uid); } }, "위치 보기"), el("span", { class: "sp" }),
        el("button", { class: "b ok", onclick: () => { close();
          const c = SK.centerOf(sk), pu = Object.keys(S.purposes).find((k) => S.purposes[k].size) || "부재검측"; S.purpose = pu;
          newRec(null, null, null, c, null, { sk: info, bub: [c[0] + 30 / S.view.s, c[1] + 36 / S.view.s], mark: "dot" }); } }, "📍 여기 검측 추가")));
  });
}
function startBubbleMove(r) {
  if (!isMine(r)) { notMineToast(r); return; }
  S.leadAct = { kind: "bubble", rec: r }; S.sel = r; buildPointOpts(); renderList(); draw();
  hint("번호를 놓을 곳을 누르거나 끌어서 놓으세요"); try { navigator.vibrate && navigator.vibrate(20); } catch (e) { /* ignore */ }
}
function leadFinish(a, b) {
  const act = S.leadAct;
  if (act && act.kind === "mcopy") { copyRecTo(act.rec, a, b, { multi: act, force: act.force }); return; }      // (v2.105) 다중복사: [✔ 완료] 까지 이어서
  if (act) { S.leadAct = null; buildPointOpts();
    if (act.kind === "bubble") { const rec = JSON.parse(JSON.stringify(S.recs.find((x) => x.uid === act.rec.uid) || act.rec)); applyLead(rec, { bub: b || a }); rec.updated = nowIso(); hist("번호 위치", () => saveRec(rec)); hint(""); draw(); toast(`${listNo(rec)} 번호 위치 이동`); return; }
    (act.kind === "move" ? moveRecTo : copyRecTo)(act.rec, a, b); return; }
  if (!guardEdit()) { draw(); return; }
  S.leadPick = { a, b, mark: (() => { try { return localStorage.getItem("leadMark") || "dot"; } catch (e) { return "dot"; } })() };
  askLead();
}
// (v2.122) 검측점 아래 [균열검토] [장비조사] — 미리 골라 두면 '어떤 조사인가요?' 를 건너뜀 (기본 = 고르지 않음)
const PRE_SURVEYS = ["균열검토", "장비조사"];
function preSurvey() { return S.preSurvey && S.purposes[S.preSurvey] ? S.preSurvey : null; }
function setPreSurvey(p) {
  S.preSurvey = S.preSurvey === p ? null : p; buildPointOpts();
  hint(S.preSurvey ? `${p}: 도면에 검측점을 놓으면 바로 ${p} 입력창이 열립니다` : "검측점을 놓을 때마다 조사를 고릅니다"); setTimeout(() => hint(""), 2200);
}
function askLead() {
  const pk = S.leadPick; if (!pk) return;
  let step = 1;
  const close = () => { $("#modal").classList.remove("show"); S.leadPick = null; draw(); };
  sheet((b) => {
    const render = () => {
      b.innerHTML = "";
      if (step === 1) {
        b.append(el("h3", {}, "지시선 모양" + (preSurvey() ? ` — ${preSurvey()}` : "")),
          el("div", { class: "lead-marks" }, [["dot", "●", "점"], ["arrow", "➤", "화살표"], ["none", "①", "지시선없음"]].map(([k, ic, t]) => el("button", { class: "lead-mk" + (pk.mark === k ? " on" : ""),
            onclick: () => { pk.mark = k; try { localStorage.setItem("leadMark", k); } catch (e) { /* ignore */ } if (preSurvey()) { $("#modal").classList.remove("show"); leadCreate(preSurvey()); return; } step = 2; render(); draw(); } }, el("b", {}, ic), t))),
          el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "취소")));
        return;
      }
      const go = (p) => { $("#modal").classList.remove("show"); leadCreate(p); };
      // (v2.73) 조사 방법 = 6칸 (3×2, 창 크기에 맞게) · 6번째 칸 '추가 ›' = 다음 장 (균열 종류 고르기처럼 — 추가한 조사 + ＋ 추가)
      const pts = Object.keys(S.purposes).filter((p) => !(S.purposes[p] || {}).area && !(S.purposes[p] || {}).line && !HIDDEN_PURPOSES.includes(p));
      // (v2.75) 첫 장 = 전경사진 · 부재검측 · 균열검토 · 장비조사 (+ 추가한 조사) · 추가 › — '기타' 등 나머지는 다음 장
      const base = MAIN_PURPOSES.filter((p) => pts.includes(p)), user = pts.filter((p) => !DEFAULT_PURPOSES[p]);
      const shown1 = [...base, ...user].slice(0, 5), added = pts.filter((p) => !shown1.includes(p) || !DEFAULT_PURPOSES[p]);
      const cell = (p) => el("button", { class: "lp-cell", style: `--c:${purposeColor(p)}`, onclick: () => go(p) },
        el("b", {}, p), el("small", {}, { "전경사진": "위치 · 사진", "부재검측": "치수 · 철근 · 슈미트", "균열검토": "균열 · 손상", "장비조사": "부재검측 · 철근탐사 · 반발경도 …", "기타": "외관 · 마감 …" }[p] || "추가한 조사"));
      if (step === 3) {                              // 다음 장 = 추가한 조사 (색 바꾸기 · 지우기) + ＋ 추가
        let del = !!S._lpDel;
        b.append(el("h3", {}, `추가한 조사 (${added.length})`),
          del ? el("p", { class: "small warn" }, "지울 조사를 누르세요 (그 조사로 적은 기록은 남습니다)") : "",
          el("div", { class: "lead-grid" + (del ? " del" : "") }, added.map((p) => el("div", { class: "lp-wrap" },
            el("button", { class: "lp-cell", style: `--c:${purposeColor(p)}`, onclick: () => {
              if (!del) { go(p); return; }
              const n = S.recs.filter((r) => r.purpose === p).length;
              if (n && !confirm(`${p} 기록이 ${n}개 있습니다. 조사 이름만 목록에서 지울까요? (기록은 남습니다)`)) return;
              delete S.purposes[p]; saveMeta("purposes", JSON.stringify(S.purposes)); buildPurposeSeg(); buildFilters(); S._lpDel = false; render(); } },
              el("b", {}, (del ? "✕ " : "") + p), el("small", {}, `기록 ${S.recs.filter((r) => r.purpose === p).length}개`)),
            del ? "" : el("button", { class: "lp-col", title: "색 바꾸기", onclick: () => pickPurposeColor(p, render) }, "색"))),
            el("button", { class: "lp-cell lp-add", onclick: () => addPurpose((n) => go(n)) }, el("b", {}, "＋ 추가"), el("small", {}, "이름 · 입력 항목 · 색"))),
          el("div", { class: "btns" }, el("button", { class: "b gray", onclick: () => { S._lpDel = false; step = 2; render(); } }, "‹ 앞으로"),
            added.length ? el("button", { class: "b gray", onclick: () => { S._lpDel = !del; render(); } }, del ? "지우기 끝" : "지우기") : "",
            el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "취소")));
        return;
      }
      const first = shown1;
      b.append(el("h3", {}, "어떤 조사인가요?"),
        el("div", { class: "lead-grid" }, first.map(cell),
          el("button", { class: "lp-cell lp-next", onclick: () => { step = 3; render(); } }, el("b", {}, "추가 ›"),
            el("small", {}, added.length ? `추가한 조사 ${added.length}개` : "새 조사 만들기"))),
        el("p", { class: "small" }, "하중조사 · 기울기/부동침하는 위쪽 메뉴의 ▸ 를 눌러 고릅니다."),
        el("div", { class: "btns" }, el("button", { class: "b gray", onclick: () => { step = 1; render(); } }, "‹ 지시선 모양"), el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "취소")));
    };
    render();
  });
  draw();
}
function leadCreate(purpose) {
  const pk = S.leadPick; S.leadPick = null; if (!pk) return;
  const P = S.purposes[purpose] || {}, lead = { bub: pk.b || null, mark: pk.mark };
  if (!lead.bub) { lead.bub = [pk.a[0] + 26 / S.view.s, pk.a[1] + 30 / S.view.s]; }
  S.purpose = purpose;
  if (P.area) {                                    // 하중조사: 이어서 영역을 그림 (번호는 끌어 놓은 곳)
    S.areaPending = Object.assign({ purpose }, lead); buildPointOpts(); draw();
    hint(areaShape() === "poly" ? "하중 영역: 꼭짓점을 차례로 누르고 ✔ 완료" : "하중 영역: 끌어서 사각형을 그리세요"); setTimeout(() => hint(""), 2600); return;
  }
  const L = locate(pk.a[0], pk.a[1]);
  if (P.crack) { crackAdd(Object.assign({}, L, { lead })); return; }
  newRec(L.m, L.t ?? null, null, L.p, L.dxy, Object.assign(lead, { sk: L.sk }));
}
// ---- 번호 길게 누르기: 이동 · 복사 · 수정
function recActions(r) {
  const mine = isMine(r), close = () => $("#modal").classList.remove("show");
  S.sel = r; renderList(); draw();
  sheet((b) => {
    b.append(el("h3", {}, `${listNo(r)} ${r.purpose}` + (r.name ? ` · ${r.name}` : "")), el("p", { class: "small" }, summary(r) || ""));
    if (!mine) { b.append(el("p", { class: "small" }, `👁 ${window.CO ? CO.ownerName(r) : r.inspector} 님 기록 — 보기만 가능합니다`),
      el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "닫기"), el("button", { class: "b ok", onclick: () => { close(); selectRec(r.uid, true); } }, "👁 보기"))); return; }
    const big = (ic, t, sub, fn) => el("button", { class: "act-btn", onclick: () => { close(); if (S.mode === "load" && t !== "수정") setMode("point"); fn(); } }, el("b", {}, ic), el("span", {}, t), el("small", {}, sub));
    b.append(el("div", { class: "act-row four" },
      big("✥", "이동", "누른 곳으로 옮김", () => { S.leadAct = { kind: "move", rec: r }; buildPointOpts(); hint("옮길 위치를 누르세요 (끌면 번호 위치도 새로)"); }),
      big("⧉", "복사", "같은 번호·내용으로 하나 더", () => { S.leadAct = { kind: "copy", rec: r }; buildPointOpts(); hint("복사할 위치를 누르고 끌어서 번호를 놓으세요"); }),
      big("⧉⧉", "다중복사", "여러 곳에 이어서", () => { S.leadAct = { kind: "mcopy", rec: r, uids: [] }; buildPointOpts(); hint("복사할 곳을 차례로 누르세요 — 끝나면 [✔ 완료]"); }),
      big("✎", "수정", "조사 내용 고치기", () => { selectRec(r.uid, true); beginEdit(); renderForm(); })),
      el("div", { class: "btns" }, el("button", { class: "b danger", onclick: () => { close(); S.sel = r; delCurrent(); } }, "삭제"), el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "닫기")));
  });
}
function placeAtPoint(rec, a, b, keepBubble, keepContent) {     // 점 위치(+번호 위치)로 rec 옮기기 — 사본에도 씀
  const g0 = geom(rec), an0 = anchor(rec), off = [rec.bx || 0, rec.by || 0];
  if (window.TLS && TLS.isLine(rec)) { TLS.shift(rec, a[0] - an0[0], a[1] - an0[1]); if (b) applyLead(rec, { bub: b }); return; }
  if (g0.type === "area") {
    const dx = a[0] - an0[0], dy = a[1] - an0[1];
    if (rec.area) rec.area = [rec.area[0] + dx, rec.area[1] + dy, rec.area[2] + dx, rec.area[3] + dy];
    if (rec.poly) rec.poly = rec.poly.map((v, i) => Math.round(v + (i % 2 ? dy : dx)));
    rec.x = (rec.x || 0) + dx; rec.y = (rec.y || 0) + dy;
  } else {
    const L = locate(a[0], a[1]), [ax, ay] = A(...L.p), oldM = S.sheet.byId.get(rec.member);
    const autoName = !rec.name || (oldM && rec.name === memberName(oldM));
    Object.assign(rec, { member: L.m ? L.m.i : null, t0: L.t ?? null, t1: null, x: ax, y: ay });
    if (L.dxy) { rec.dx = L.dxy[0]; rec.dy = L.dxy[1]; } else { delete rec.dx; delete rec.dy; }
    if (keepContent) { delete rec.skm; }            // 다른 종류 부재로 복사(예): 내용 그대로, 위치만
    else { if (autoName && L.m) { rec.name = memberName(L.m); clearNameParts(rec); }
      if (L.sk) applySk(rec, L.sk); else delete rec.skm; }
  }
  if (b) applyLead(rec, { bub: b }); else if (keepBubble) { rec.bx = off[0]; rec.by = off[1]; }
}
function moveRecTo(r, a, b) {
  if (!isMine(r)) { notMineToast(r); return; }
  const rec = JSON.parse(JSON.stringify(S.recs.find((x) => x.uid === r.uid) || r));
  if (geom(rec).type === "span") { toast("구간 기록은 이동할 수 없습니다 — 삭제 후 다시 그리세요"); return; }
  placeAtPoint(rec, a, b, true); rec.updated = nowIso();
  hist("이동", () => saveRec(rec)); S.sel = rec; renderList(); draw(); toast(`${listNo(rec)} 이동`);
}
function copyRecTo(r, a, b, opt = {}) {
  if ((S.purposes[r.purpose] || {}).crack && r.label) {       // 균열: 같은 번호 위치 추가 (개소 집계)
    S.placing = r.uid; S.placingRec = r; S.placingAdd = true; const made = placeRec(a[0], a[1], b ? { bub: b } : null, !!(opt.multi || opt.quiet)); if (opt.multi) multiCopied(opt.multi, made); return made; }
  const src = S.recs.find((x) => x.uid === r.uid) || r;
  if (geom(src).type === "span") { toast("구간 기록은 복사할 수 없습니다"); return; }
  // 복사할 곳 부재 종류가 다르면 (예: 기둥을 보 위에) 물어봄 — 예: 내용 그대로 복사 / 아니요: 취소
  const L0 = locate(a[0], a[1]), KN = { c: "기둥", b: "보", w: "벽" };
  const tk = L0.sk ? (L0.sk.kind === "column" ? "c" : L0.sk.kind === "wall" ? "w" : "b") : L0.m ? (L0.m.k === "c" ? "c" : L0.m.k === "w" ? "w" : "b") : null;
  const sk0 = memberKind(src, S.sheet.byId.get(src.member));
  const srcKnown = !!(src.skm || src.member != null || nameParts(src)[0]);
  if (!opt.force && !opt.quiet && tk && srcKnown && sk0 !== "s" && tk !== sk0 && (S.purposes[src.purpose] || {}).size) {
    const tl = L0.sk ? L0.sk.label : memberName(L0.m);
    sheet((bx) => { const close = () => $("#modal").classList.remove("show");
      bx.append(el("h3", {}, "부재 종류가 다릅니다"), el("p", {}, `${tl || KN[tk]}(${KN[tk]})로 확인되는데 ${src.name || KN[sk0]}(${KN[sk0]}) 내용으로 복사를 진행하겠습니까?`),
        el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: () => { close(); toast("복사 취소"); } }, "아니요"),
          el("button", { class: "b ok", onclick: () => { close(); if (opt.multi) opt.multi.force = true; copyRecTo(r, a, b, Object.assign({}, opt, { force: true })); } }, "예 — 그대로 복사"))); });
    return;
  }
  const root = src.copyOf || src.uid;
  const sub = Math.max(0, ...S.recs.filter((x) => x.copyOf === root).map((x) => +x.sub || 0)) + 1;
  const rec = JSON.parse(JSON.stringify(src));
  Object.assign(rec, { id: S.recs.reduce((m, x) => Math.max(m, x.id || 0), 0) + 1, uid: uid(), updated: nowIso(), copyOf: root, sub,
    photos: [], date: today(), inspector: inspector(), mobile: true });
  delete rec.owner; delete rec.calc; if (window.CO) CO.stamp(rec);
  placeAtPoint(rec, a, b, true, !!(opt.force || opt.quiet));
  hist("복사", () => saveRec(rec));
  if (opt.quiet) return rec;
  if (opt.multi) { multiCopied(opt.multi, rec); return rec; }
  S.sel = rec; renderList(); draw(); toast(`${listNo(rec)} 복사 — 도면에는 같은 번호 ${rec.no}`);
}
// (v2.105) 다중복사 — 놓을 때마다 개수를 보여 주고, [✔ 완료] 를 누르면 끝
function multiCount(act) { return act.uids.filter((u) => S.recs.some((x) => x.uid === u)).length; }
function multiCopied(act, rec) {
  if (rec) act.uids.push(rec.uid);
  S.sel = null; renderList(); buildPointOpts(); draw(); toast(`${multiCount(act)}곳 복사 — 계속 누르거나 [✔ 완료]`, 1500);
}
function multiDone() { const act = S.leadAct; if (!act) return; const n = multiCount(act); S.leadAct = null; hint(""); buildPointOpts(); draw(); toast(n ? `다중복사 완료 — ${n}곳` : "다중복사를 끝냈습니다"); }
// (v2.105) 검측점 되돌리기 목록에 남기기 — js/pointops.js
function hist(name, fn) { return window.PO ? PO.track(name, fn) : fn(); }
// 목록 번호: 복사본은 번호-01, -02 … (원본은 번호-00), 도면에는 같은 번호
function listNo(r) {
  const pad = (n) => String(n).padStart(2, "0");
  if (r.copyOf) return `${r.no}-${pad(r.sub || 1)}`;
  if (S.recs.some((x) => x.copyOf === r.uid)) return `${r.no}-00`;
  return r.label || String(r.no);
}

// ---- 하중조사 영역 모양: 사각형(끌기) / 다각형(점 찍기)
function areaShape() { try { return localStorage.getItem("areaShape") === "poly" ? "poly" : "rect"; } catch (e) { return "rect"; } }
function setAreaShape(v) { try { localStorage.setItem("areaShape", v); } catch (e) { /* ignore */ } S.polyDraft = null; buildPointOpts(); draw();
  hint(v === "poly" ? "다각형: 꼭짓점을 차례로 누르고, 첫 점을 누르거나 ✔ 완료" : "사각형: 끌어서 영역을 그리세요"); setTimeout(() => hint(""), 2200); }
function polyTap(x, y) {
  const d = S.polyDraft || (S.polyDraft = []);
  let p = [x, y];
  if (window.SK && SK.snapPoint) { const sp = SK.snapPoint(x, y); if (sp) p = sp.p; }
  if (d.length >= 3 && Math.hypot(p[0] - d[0][0], p[1] - d[0][1]) * S.view.s < 16) { polyFinish(); return; }
  d.push(p); buildPointOpts(); draw();
  hint(d.length < 3 ? `꼭짓점 ${d.length}개 — 계속 누르세요` : `꼭짓점 ${d.length}개 — 첫 점을 누르거나 ✔ 완료`);
}
function polyFinish() {
  const d = S.polyDraft; if (!d || d.length < 3) { toast("꼭짓점을 3개 이상 찍으세요"); return; }
  S.polyDraft = null; hint(""); buildPointOpts();
  if (polyArea(d.flat()) * S.view.s * S.view.s < 150) { draw(); toast("영역이 너무 작습니다"); return; }
  newAreaRec(null, d);
}
// 위치(locate 결과)에 바로 놓기 — 도면을 눌러 연 균열 창에서 기존 번호 고를 때
function placeAt(L) { placeRec(L.p[0], L.p[1]); }
// ---- 균열 목록에서 만든 번호를 도면에 놓기
function placeRec(x, y, lead, quiet) { return hist(S.placingAdd ? "복사" : "배치", () => placeRec0(x, y, lead, quiet)); }
function placeRec0(x, y, lead, quiet) {
  const src = S.recs.find((r) => r.uid === S.placing) || S.placingRec; S.placing = null; S.placingRec = null; hint("");
  if (!src) { draw(); return; }
  let rec = src;
  if (S.placingAdd && isPlaced(src)) {            // 같은 균열번호를 다른 위치에 하나 더 (개수 집계)
    rec = JSON.parse(JSON.stringify(src));
    Object.assign(rec, { id: S.recs.reduce((a, r) => Math.max(a, r.id || 0), 0) + 1, uid: uid(), no: nextNo(src.purpose), name: "", date: today(), inspector: inspector(), photos: [] });
    delete rec.calc; if (rec.fields) delete rec.fields.ea;      // 새 위치 = 1개소부터
    if (window.CO) CO.stamp(rec);
  }
  S.placingAdd = false;
  if (rec.label && (S.purposes[rec.purpose] || {}).crack && !numRecs().some((r) => r.uid === src.uid)) {      // (v2.113) 다른 도면의 균열 → 이 도면의 새 번호
    const old = JSON.parse(JSON.stringify(rec)), m = /^([A-Z]+)\d+$/.exec(rec.label);
    if (prevKey(rec) && !m) { if (crackDups(rec.label, rec).length) setTimeout(() => toast(`이 도면에 ${rec.label}번이 이미 있습니다 — 기록 창의 균열번호에서 바꿀 수 있습니다`, 4000), 1500); }      // 전차번호는 도면이 달라도 그대로
    else { rec.label = m ? m[1] + crackNextNo(m[1]) : crackNew(); if (!m) rec.no = +rec.label; }
    renameCrackLabel(old, rec);
  }
  const L = locate(x, y), [ax, ay] = A(...L.p);
  Object.assign(rec, { member: L.m ? L.m.i : null, t0: L.t ?? null, t1: null, x: ax, y: ay, bx: 26 / S.view.s, by: 30 / S.view.s });
  if (L.dxy) { rec.dx = L.dxy[0]; rec.dy = L.dxy[1]; } else { delete rec.dx; delete rec.dy; }
  if (!rec.name && L.m) rec.name = memberName(L.m);
  applyLead(rec, lead);
  saveRec(rec); if (S.edit && S.edit.uid === rec.uid) S.edit = JSON.parse(JSON.stringify(rec));
  const added = rec !== src;
  if (quiet) return rec;
  renderList(); draw();
  if (added) { selectRec(rec.uid); toast(`${rec.label} 위치 추가 — 지금 ${crackCount(rec.label, rec.owner, prevKey(rec))}곳 · 이 위치 사진을 찍으세요`, 3000); return; }
  toast(rec.label ? `${rec.label} 배치 — 지금 ${crackCount(rec.label, rec.owner, prevKey(rec))}곳` : `#${rec.no} 배치 완료`);
}
// 같은 균열번호(같은 검토자)의 모든 위치 — (v2.113) 이 도면과 딸린 전개도 안에서만 (다른 도면의 같은 번호는 다른 균열)
const prevKey = (r) => String(((r && r.fields) || {}).prev_key || "");      // (v2.131) 전차 손상을 다시 조사한 기록이면 그 전차 손상
// 같은 번호라도 전차 손상과 새 손상, 서로 다른 전차 손상은 묶지 않음 (번호만 같고 다른 손상 — 묶으면 내용이 덮어써짐)
const sameCrack = (a, b) => !!a.label && a.label === b.label && String(a.owner || "") === String(b.owner || "") && prevKey(a) === prevKey(b);
function crackSiblings(label, owner, pk = "") {
  const out = [];
  const ids = numIds();
  for (const r of q(`SELECT sheet_id, rec FROM surveys WHERE deleted=0 AND sheet_id IN (${ids.map(() => "?").join(",")})`, ids)) {
    let o; try { o = JSON.parse(r.rec); } catch (e) { continue; }
    if (sameCrack(o, { label, owner, fields: { prev_key: pk } })) { o._sheet = r.sheet_id; out.push(o); }
  }
  return out;
}
function crackCount(label, owner, pk) { return crackSiblings(label, owner, pk).filter(isPlaced).length; }
// 크기·형태·메모를 고치면 같은 번호의 다른 위치에도 똑같이 (사진은 위치마다 따로)
function syncCrackSiblings(rec) {
  if (!rec.label || !(S.purposes[rec.purpose] || {}).crack) return;
  for (const o of crackSiblings(rec.label, rec.owner, prevKey(rec))) {
    if (o.uid === rec.uid) continue;
    const sh = o._sheet; delete o._sheet;
    const ownEa = (o.fields || {}).ea;                  // 개소(EA)는 위치마다 따로 (한 곳에 같은 균열 여러 개)
    Object.assign(o, { fields: JSON.parse(JSON.stringify(rec.fields || {})), memo: rec.memo, updated: nowIso() });
    if (ownEa) o.fields.ea = ownEa; else delete o.fields.ea;
    run("UPDATE surveys SET rec=?, updated=? WHERE uid=?", [JSON.stringify(o), o.updated, o.uid]);
    if (window.CO) CO.mark("rec", o.uid);
    const i = S.recs.findIndex((r) => r.uid === o.uid); if (i >= 0 && S.sheet && S.sheet.id === sh) S.recs[i] = o;
  }
}
function startPlacing(rec, add) {
  if (!guardEdit()) return;
  if (!isMine(rec)) { notMineToast(rec); return; }
  if (S.mode === "sketch") $("#modeSeg").querySelector('[data-mode="point"]').click();
  if (window.PO) PO.clearOp();
  S.placing = rec.uid; S.placingRec = rec; S.placingAdd = !!add; closePanel(); draw();
  if (add && rec.label) { hint(`${rec.label} 위치 추가: 점을 누른 채 끌어서 번호 위치에 놓으세요 (지금 ${crackCount(rec.label, rec.owner, prevKey(rec))}곳)`); return; }
  hint(`${rec.label || "#" + rec.no} 위치: 점을 누른 채 끌어서 번호 위치에 놓으세요 (그냥 누르면 점만)`);
}
function crackNextNo(code) {                          // 전차 손상 번호 (OCR1 …) — 이 도면에서 다음
  const re = new RegExp("^" + code + "(\\d+)$"); let mx = 0;
  for (const r of numRecs()) { const m = re.exec(r.label || ""); if (m) mx = Math.max(mx, +m[1]); }
  return mx + 1;
}
// (v2.131) 이 도면에서 그 번호를 이미 쓰는 균열 기록 (자기 자신 빼고)
function crackDups(no, rec) { return numRecs().filter((r) => r.uid !== (rec || {}).uid && (S.purposes[r.purpose] || {}).crack && String(r.label || "") === String(no)); }
// 번호가 겹칠 때 고르는 창 — onPick(번호)
function crackDupAsk(no, rec, onPick) {
  sheet((b) => { const close = () => $("#modal").classList.remove("show"); crackDupPage(b, no, rec, { onPick: (n) => { close(); onPick(n); }, onCancel: close }); });
}
function crackDupPage(b, no, rec, o) {
  const dups = crackDups(no, rec), pk = prevKey(rec), same = pk ? dups.filter((r) => prevKey(r) === pk) : [], nw = crackNew();
  const what = (r) => { const it = prevKey(r) && window.PV ? PV.itemOf(prevKey(r)) : null, f = r.fields || {};
    return prevKey(r) ? ["전차", it ? `${it.story} ${it.no}번` : "", f.cmem, (it && it.content) || f.prev_txt].filter(Boolean).join(" · ") : ["새로 조사한 손상", f.ctype, f.cmem, /\?/.test(crackSize(f) || "") ? "" : crackSize(f)].filter(Boolean).join(" · "); };
  const inp = el("input", { type: "text", class: "sk-num ck-dupin", inputmode: "decimal", placeholder: "번호" });
  const own = () => { const v = inp.value.trim(); if (!/^\d+(\.\d+)*$/.test(v)) { toast("번호를 숫자로 넣으세요"); return; }
    if (crackDups(v, rec).length) { b.innerHTML = ""; crackDupPage(b, v, rec, o); return; } o.onPick(v); };
  b.append(el("h3", { class: "ck-dup" }, `⚠ ${no}번이 이미 있습니다`),
    el("p", { class: "small" }, same.length ? "이 전차 손상은 이 도면에서 이미 조사했습니다. 어떻게 할까요?" : "이 도면에 번호가 같은 다른 손상이 있습니다. 어떤 번호로 조사할까요?"),
    el("div", { class: "ck-duplist" }, dups.slice(0, 5).map((r) => el("div", {}, el("b", {}, r.label), el("span", {}, what(r)))), dups.length > 5 ? el("small", {}, `외 ${dups.length - 5}개`) : ""),
    same.length && o.onOpen ? el("button", { class: "bigbtn navy", onclick: () => o.onOpen(same[0]) }, "조사한 기록 열기") : "",
    el("button", { class: "bigbtn" + (same.length && o.onOpen ? "" : " navy"), onclick: () => o.onPick(String(no)) }, `${no}번 그대로 쓰기`,
      el("small", {}, same.length ? " 같은 손상의 다른 위치" : " 번호만 같고 기록은 따로")),
    el("button", { class: "bigbtn", onclick: () => o.onPick(nw) }, `새 번호 ${nw}번으로`, el("small", {}, " 겹치지 않는 다음 번호")),
    el("div", { class: "sk-numrow" }, el("span", { class: "sk-lab" }, "직접 입력"), inp, el("button", { class: "val", onclick: own }, "이 번호로")),
    el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: o.onCancel }, "취소")));
}
// (v2.78) 균열검토 번호 = 숫자만 (도면마다 1, 2, 3 … 종류와 상관없이 한 줄) · 지워서 빠진 번호는 다음 조사에서 골라 채울 수 있게
function crackNoRow(rec, can) {
  const pk = prevKey(rec), miss = pk ? [] : crackMissing(), cur = String(rec.label || ""), pno = pk && window.PV ? PV.noOf(PV.itemOf(pk)) : "";      // 전차 손상은 전차번호로 되돌리기
  const set = (v) => { v = pk ? (String(v).match(/\d+(\.\d+)*/) || [""])[0] : String(v).replace(/[^0-9]/g, ""); if (!v || !beginEdit()) return;
    const e = S.edit, dups = crackDups(v, e), dup = dups.length > 0;
    if (dups.some((r) => prevKey(r) !== prevKey(e)) && e.label !== v) { crackDupAsk(v, e, (n) => put(n)); renderForm(); return; }      // (v2.131) 전차번호와 겹침 → 고르기
    put(v, dup); };
  const put = (v, dup) => { const e = S.edit; e.label = v; e.no = parseInt(v); e._splitOk = true; renderForm(); draw();
    toast(dup ? `${v}번은 이미 있습니다 — 같은 번호(같은 균열의 다른 위치)로 묶입니다` : `균열번호 ${v}번 — 저장을 누르세요`, 2600); };
  const inp = el("input", { type: pk ? "text" : "number", class: "nu-num ck-noin", inputmode: pk ? "decimal" : "numeric", value: cur, ...(can ? {} : { disabled: "" }) });
  inp.onchange = () => set(inp.value);
  return el("div", { class: "row nu-numrow ck-norow" }, el("div", { class: "lab" }, "균열번호"),
    el("div", { class: "nu-numwrap" }, inp, el("span", { class: "nu-unit" }, "번"),
      can && pno && pno !== cur ? el("div", { class: "nu-chips" }, el("button", { class: "miss", onclick: () => set(pno) }, `전차번호 ${pno}`)) : "",
      can && miss.length ? el("div", { class: "nu-chips" }, el("small", { class: "miss-lab" }, "빠진 번호"), miss.slice(0, 12).map((n) =>
        el("button", { class: "miss", onclick: () => set(n) }, `${n}`))) : ""));
}
function crackNums() {                              // (v2.113) 이 도면에서 쓴 균열번호
  const nums = new Set();
  for (const o of numRecs()) if ((S.purposes[o.purpose] || {}).crack && /^\d+$/.test(String(o.label || ""))) nums.add(+o.label);
  return nums;
}
function prevNos() { const sh = numSheet(); return sh && window.PV && PV.sheetNos ? PV.sheetNos(sh.id) : new Set(); }      // (v2.131) 이 도면에 그려진 전차번호 — 새 손상은 이 번호를 피함
function crackNextNum() { let mx = 0; for (const n of [...crackNums(), ...prevNos()]) mx = Math.max(mx, n); return mx + 1; }
function crackMissing() {                           // 빠진 번호 = 새 손상 번호 사이의 빈 곳 (전차번호는 빼고)
  const u = crackNums(), pv = prevNos(), out = []; let mx = 0;
  for (const o of numRecs()) if ((S.purposes[o.purpose] || {}).crack && !prevKey(o) && /^\d+$/.test(String(o.label || ""))) mx = Math.max(mx, +o.label);
  for (let n = 1; n < mx; n++) if (!u.has(n) && !pv.has(n)) out.push(n);
  return out;
}
function crackNew() { return String(crackNextNum()); }
// 균열·누수·파손·철근노출 추가: 종류 → 크기 → 사진(여러 장, crack_번호_00) → 저장 / 도면에 배치
function crackAdd(at, opt) {
  if (!guardEdit()) return;
  if (!inspector() && !S.askedInsp) { S.askedInsp = true; askInspector(); }
  const purpose = Object.keys(S.purposes).find((k) => S.purposes[k].crack) || "균열검토";
  const rec = { id: S.recs.reduce((a, r) => Math.max(a, r.id || 0), 0) + 1, uid: uid(), updated: nowIso(), no: nextNo(purpose),
    purpose, member: null, t0: null, t1: null, x: null, y: null, bx: 26 / S.view.s, by: 30 / S.view.s,
    name: "", size_b: "", size_h: "", length: "", rebar: {}, exist: "", fields: {}, photos: [], memo: "", date: today(), mobile: true, inspector: inspector() };
  if (window.CO) CO.stamp(rec);
  let type = null, typePick = null, page2 = false, prevPick = false, prevItem = null, noAsk = false;      // noAsk = 번호 고르기 창을 보일 차례
  if (opt && opt.prev && window.PV) { prevItem = opt.prev; type = CRACK_BY[PV.initRec(rec, prevItem)] || CRACK_BY["기타"]; noAsk = crackDups(rec.label, rec).length > 0; }
  const close = () => $("#modal").classList.remove("show");
  const drop = () => { for (const id of rec.photos) { run("DELETE FROM photos WHERE uid=?", [id]); run("DELETE FROM orig WHERE uid=?", [id]); } };
  const save = (place) => {
    if (at) { const [ax, ay] = A(...at.p); Object.assign(rec, { member: at.m ? at.m.i : null, t0: at.t ?? null, x: ax, y: ay, name: at.m ? memberName(at.m) : "" }); if (at.dxy) { rec.dx = at.dxy[0]; rec.dy = at.dxy[1]; } applyLead(rec, at.lead); if (at.sk) applySk(rec, at.sk); }
    hist("추가", () => saveRec(rec)); close(); renderList(); draw();
    toast(`${rec.label} ${type.k} ${crackSize(rec.fields)} 저장` + (rec.photos.length ? ` · 사진 ${rec.photos.length}장` : ""));
    if (place) startPlacing(rec);
  };
  sheet((b) => {
    const render = () => { render0(); if (newUI() && !prevItem && !prevPick && !page2) {
      const stg = type ? 3 : typePick ? 2 : 1, dot = (n, t) => el("span", { class: "nu-step" + (n < stg ? " done" : n === stg ? " on" : "") }, el("i", {}, n < stg ? "✓" : String(n)), t);
      b.prepend(el("div", { class: "nu-steps" }, dot(1, "종류"), el("span", { class: "nu-sl" }), dot(2, "번호"), el("span", { class: "nu-sl" }), dot(3, "크기 · 사진"))); } };
    const render0 = () => {
      b.innerHTML = "";
      if (!type && typePick) {                     // 종류를 고르면: 새로 만들기 + 그 종류의 기존 번호 목록
        const t = typePick;
        const ex = [...new Map(S.recs.filter((r) => r.label && isMine(r) && (S.purposes[r.purpose] || {}).crack && (r.fields || {}).ctype === t.k && !(r.fields || {}).prev_key).map((r) => [r.label, r])).values()]
          .sort((a, c) => a.label.localeCompare(c.label, "ko", { numeric: true }));
        b.append(el("h3", {}, `${t.k}`),
          el("button", { class: "bigbtn navy", onclick: () => { type = t; rec.fields.ctype = t.k; rec.label = crackNew(); rec.no = +rec.label; render(); } }, `＋ 새로 만들기`, el("small", {}, ` ${crackNew()}번`)));
        const miss = crackMissing();                // (v2.78) 지워서 빠진 번호로 채우기
        if (miss.length) b.append(el("div", { class: "grp" }, `빠진 번호로 만들기 (${miss.length})`), el("div", { class: "chips miss-chips" }, miss.slice(0, 30).map((n) =>
          el("button", { class: "chip miss", onclick: () => { type = t; rec.fields.ctype = t.k; rec.label = String(n); rec.no = n; render(); } }, `${n}번`))));
        if (at && ex.length) b.append(el("div", { class: "grp" }, `기존 ${t.k} — 여기에 같은 번호 하나 더`), el("div", { class: "crack-exist-list" }, ex.map((r) => el("button", { class: "opt", onclick: () => {
          close(); S.placing = r.uid; S.placingRec = r; S.placingAdd = isPlaced(r); placeRec(at.p[0], at.p[1], at.lead); } },
          el("b", {}, r.label), el("span", {}, `${[r.fields.cmem, crackSize(r.fields)].filter(Boolean).join(" ")}`), el("small", {}, `${crackCount(r.label, r.owner, prevKey(r))}곳`)))));
        else if (at) b.append(el("p", { class: "small" }, `아직 ${t.k} 기록이 없습니다.`));
        b.append(el("div", { class: "btns" }, el("button", { class: "b gray", onclick: () => { page2 = !!t.custom; typePick = null; render(); } }, "‹ 종류"), el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "취소")));
        return;
      }
      if (prevItem && window.PV) {                 // 전차보고서 손상 다시 조사 (ORB1 · (OLD)철근노출 …)
        const back = () => { noAsk = false; prevItem = null; type = null; delete rec.label; rec.fields = {}; prevPick = !(opt && opt.prev); render(); };
        if (noAsk) { crackDupPage(b, rec.label, rec, { onPick: (n) => { const was = JSON.parse(JSON.stringify(rec)); rec.label = n; rec.no = parseInt(n) || rec.no; renameCrackLabel(was, rec); noAsk = false; render(); },
          onOpen: (r) => { drop(); close(); PV.openRec(r); }, onCancel: () => { drop(); close(); } }); return; }
        PV.oldForm(b, rec, prevItem, { at: !!at, render, onNo: () => { noAsk = true; render(); }, onSave: (place) => save(place), onCancel: () => { drop(); close(); },
          onBack: back });
        return;
      }
      if (!type && prevPick && window.PV) {
        PV.pickPage(b, { onPick: (it) => { prevItem = it; type = CRACK_BY[PV.initRec(rec, it)] || CRACK_BY["기타"]; noAsk = crackDups(rec.label, rec).length > 0; render(); },
          onBack: () => { prevPick = false; render(); }, onClose: close });
        return;
      }
      if (!type && page2) { customTypePage(b, { onPick: (t) => { page2 = false; typePick = t; render(); }, onBack: () => { page2 = false; render(); }, onClose: close }); return; }
      if (!type) {
        const nc = customTypes().length;
        b.append(el("h3", {}, "균열·손상 종류"), el("div", { class: "grid crack-types" }, CRACK_TYPES.map((t) => {
          const n = new Set(S.recs.filter((r) => r.label && isMine(r) && (r.fields || {}).ctype === t.k && !(r.fields || {}).prev_key).map((r) => r.label)).size;
          return el("button", { class: "opt", onclick: () => { typePick = t; render(); } }, el("b", {}, t.k), n ? el("small", {}, `기존 ${n}개`) : "");
        }), el("button", { class: "opt next", onclick: () => { page2 = true; render(); } }, el("b", {}, "다음 ›"), el("small", {}, nc ? `직접 추가 ${nc}개` : "직접 추가"))),
          window.PV && PV.has() ? el("button", { class: "opt pv-entry", onclick: () => { prevPick = true; render(); } },
            el("b", {}, "전차보고서 내용 ›"), el("small", {}, `${PV.countFor()}개`)) : "",
          el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "취소")));
        return;
      }
      b.append(el("h3", {}, `${rec.label} · ${type.k}`), el("div", { class: "lab8" }, "부재"),
        memGrid(rec.fields.cmem, true, (v) => { rec.fields.cmem = v; render(); }));
      for (const k of type.f) {
        if (k === "crack_w") { b.append(crackWRow(rec, (f, v, re) => { if (v === "" && f === "crack_w2") delete rec.fields[f]; else rec.fields[f] = v; if (re) render(); })); continue; }
        const def = DEFAULT_PURPOSES["균열검토"].fields.find((f) => f[0] === k) || [k, k, ""];
        const inp = el("input", { type: "number", class: "sk-num", inputmode: "decimal", step: "any", value: rec.fields[k] ?? "" });
        inp.oninput = () => { rec.fields[k] = inp.value; };
        b.append(el("div", { class: "sk-numrow" }, el("span", { class: "sk-lab" }, `${def[1]} (${def[2]})`), inp,
          el("div", { class: "sk-chips" }, (CRACK_CHIPS[k] || []).map((c) => el("button", { class: String(c) === String(rec.fields[k]) ? "on" : "", onclick: () => { rec.fields[k] = String(c); render(); } }, String(c))))));
      }
      b.append(eaInput(rec.fields.ea, true, (v) => { rec.fields.ea = v; }));          // 개소 — 모든 종류 공통
      if (type.f[0] === "crack_w")                                                    // 형태 — 여러 개 (수직 및 수평 균열)
        b.append(el("div", { class: "sk-numrow" }, el("span", { class: "sk-lab" }, "형태"), shapeChips(rec.fields.shape, true, (v) => { rec.fields.shape = v; render(); })));
      const ph = el("div", { class: "photos" });
      for (const id of rec.photos) ph.append(photoCell(rec, id, true, () => rec, render));
      const cam = el("input", { type: "file", accept: "image/*", capture: "environment", multiple: "", hidden: "" });
      const gal = el("input", { type: "file", accept: "image/*", multiple: "", hidden: "" });
      const onFiles = async (ev) => { const ids = await addPhotoFiles([...ev.target.files], rec); rec.photos.push(...ids); ev.target.value = ""; render(); };
      cam.onchange = onFiles; gal.onchange = onFiles;
      if (TRACE_TYPES.includes(type.k)) b.append(traceRow(rec.fields.trace, true, (v) => { rec.fields.trace = rec.fields.trace === v ? "" : v; render(); }));
      b.append(kindRow(rec.fields.ckind, true, (v) => { rec.fields.ckind = v; const sl = b.querySelector(".ck-scroll"), x = sl ? sl.scrollLeft : 0; render();
        const s2 = b.querySelector(".ck-scroll"); if (s2) s2.scrollLeft = x; }));      // 종류 — 모든 종류 공통
      b.append(el("div", { class: "row two" }, el("div", { class: "lab" }, `사진 ${rec.photos.length}장`),
        el("button", { class: "val", onclick: () => cam.click() }, "📷 촬영"), el("div"), el("button", { class: "val", onclick: () => gal.click() }, "🖼 앨범")),
        el("p", { class: "small" }, `사진 이름: ${sheetPart()}${crackStem(rec.label)} · 두 장부터 …-01, …-02`), cam, gal, ph, notesBox(rec, true, () => rec, render));
      b.append(el("div", { class: "btns" },
        el("button", { class: "b gray", onclick: () => { page2 = !!type.custom; type = null; delete rec.label; render(); } }, "‹ 종류"),
        el("span", { class: "sp" }), el("button", { class: "b gray", onclick: () => { drop(); close(); } }, "취소"),
        at ? el("button", { class: "b ok", onclick: () => save(false) }, "💾 저장") :
          [el("button", { class: "b edit", onclick: () => save(false) }, "저장"), el("button", { class: "b ok", onclick: () => save(true) }, "저장 후 도면에 배치")]));
    };
    render();
  });
}

function newAreaRec(d, poly) {
  if (!guardEdit()) return;
  if (!inspector() && !S.askedInsp) { S.askedInsp = true; askInspector(); }
  if (poly) { const xs = poly.map((p) => p[0]), ys = poly.map((p) => p[1]); d = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]; }
  const [x0, y0] = A(Math.min(d[0], d[2]), Math.min(d[1], d[3])), [x1, y1] = A(Math.max(d[0], d[2]), Math.max(d[1], d[3]));
  const purpose = (S.areaPending && S.areaPending.purpose) || (S.mode === "load" ? loadPurpose() : S.purpose);
  const rec = { id: S.recs.reduce((a, r) => Math.max(a, r.id || 0), 0) + 1, uid: uid(), updated: nowIso(), no: nextNo(purpose),
    purpose, member: null, t0: null, t1: null, x: (x0 + x1) / 2, y: (y0 + y1) / 2, area: [x0, y0, x1, y1],
    bx: 0, by: 0, mark: "top", name: "", size_b: "", size_h: "", length: "", rebar: {}, exist: "", fields: {},     // mark top = 번호는 영역 윗변 가운데 위 (아래에서 계산)
    photos: [], memo: "", date: today(), mobile: true, inspector: inspector() };
  if (window.CO) CO.stamp(rec);
  if (poly) { rec.poly = poly.flatMap((p) => A(...p)).map((v) => Math.round(v)); const c = poly.reduce((a, p) => [a[0] + p[0] / poly.length, a[1] + p[1] / poly.length], [0, 0]); [rec.x, rec.y] = A(...c);
  }
  { const an = anchor(rec), ar = areaRect(rec);                      // 번호 위치 = 윗변 가운데 + 조금 위 (anchor = 왼쪽 위 모서리)
    if (ar) { rec.bx = (ar[0] + ar[2]) / 2 - an[0]; rec.by = ar[3] - an[1] + 18 / S.view.s; } }
  if (S.areaPending) { if (S.areaPending.bub) applyLead(rec, S.areaPending); S.areaPending = S.mode === "load" ? { purpose } : null; buildPointOpts(); }
  hist("추가", () => saveRec(rec));
  S.sel = rec; S.edit = JSON.parse(JSON.stringify(rec));
  openPanel(); renderForm(); renderList(); draw();
}

// ---- 용도별 도면 표시 (부재검측 / 균열검토 / 하중조사 … 따로 또는 같이)
function hiddenPurposes() { try { return new Set(JSON.parse(localStorage.getItem("hidePurposes") || "[]")); } catch (e) { return new Set(); } }
function purposeVisible(p) { return !hiddenPurposes().has(p); }
const PREV_LAYER = "전차검토";                      // 전차비교 기록(ORB1 …) — 균열검토와 따로 켬/끔
function recVisible(r) { if (window.PV && PV.isPrev(r) && S.noPrevOv) return false;          // 오른쪽 위 '전차' 끔
  return purposeVisible(window.PV && PV.isPrev(r) ? PREV_LAYER : r.purpose); }
// ---- 검토자별 보기 켬/끔 (👤 버튼)
function ownerKey(o) { return o.owner ? "@" + o.owner : "~" + (o.inspector || ""); }
let _hidOwn = null;
function hiddenOwners() { if (_hidOwn) return _hidOwn; try { _hidOwn = new Set(JSON.parse(localStorage.getItem("hideOwners") || "[]")); } catch (e) { _hidOwn = new Set(); } return _hidOwn; }
function ownerVisible(o) { const h = hiddenOwners(); return !h.size || !h.has(ownerKey(o)); }
function setHiddenOwners(set) { _hidOwn = set; try { localStorage.setItem("hideOwners", JSON.stringify([...set])); } catch (e) { /* ignore */ }
  if (S.sel && !ownerVisible(S.sel)) { S.sel = null; closePanel(); } draw(); renderList(); }
function showInspectors() {
  const meKey = window.CO && CO.me() ? "@" + CO.me().login : "~" + inspector();
  const people = new Map();
  const add = (o, t) => { const k = ownerKey(o); if (!people.has(k)) people.set(k, { k, name: (o.owner && window.CO ? CO.ownerName(o) : o.inspector) || o.inspector || "(이름 없음)", rec: 0, sk: 0 }); if (t) people.get(k)[t]++; };
  add(window.CO && CO.me() ? { owner: CO.me().login, inspector: CO.me().name } : { inspector: inspector() });
  for (const r of S.recs) add(r, "rec");
  if (window.SK) for (const k of SK.list) add(k, "sk");
  const pal = ["#2563eb", "#e11d48", "#16a34a", "#f28c28", "#7c3aed", "#0891b2", "#ca8a04", "#db2777"];
  sheet((b) => {
    const render = () => {
      b.innerHTML = ""; const hid = hiddenOwners();
      const list = [...people.values()].sort((a, c) => (c.k === meKey) - (a.k === meKey) || a.name.localeCompare(c.name));
      const box = el("div", { class: "lay-box" });
      list.forEach((p, i) => { const on = !hid.has(p.k);
        box.append(el("button", { class: "lay" + (on ? " on" : ""), style: `--c:${pal[i % pal.length]}`, onclick: () => { const h = new Set(hiddenOwners()); if (on) h.add(p.k); else h.delete(p.k); setHiddenOwners(h); render(); } },
          el("i"), `👤 ${p.name}${p.k === meKey ? " (나)" : ""}`, el("small", {}, `검측 ${p.rec} · 스케치 ${p.sk}`))); });
      const co = window.CO && CO.me();
      b.append(el("h3", {}, "👥 검토자 — 도면에 보기 켬/끔"),
        el("p", { class: "small" }, co ? `${CO.me().name} 님 로그인${CO.active() ? " · 협업 중" : ""} — 끄면 그 사람의 검측점·스케치가 도면과 목록에서 숨겨집니다.` : "끄면 그 사람의 검측점·스케치가 도면과 목록에서 숨겨집니다."),
        box,
        el("div", { class: "btns" },
          el("button", { class: "b gray", onclick: () => { setHiddenOwners(new Set()); render(); } }, "모두 보기"),
          el("button", { class: "b gray", onclick: () => { setHiddenOwners(new Set(list.map((p) => p.k).filter((k) => k !== meKey))); render(); } }, "나만 보기"),
          el("span", { class: "sp" }),
          co ? el("button", { class: "b edit", onclick: () => { $("#modal").classList.remove("show"); CO.hub(); } }, "👥 협업 창") :
            el("button", { class: "b edit", onclick: () => { $("#modal").classList.remove("show"); askInspector(); } }, "이름 변경"),
          el("button", { class: "b ok", onclick: () => $("#modal").classList.remove("show") }, "닫기")));
    };
    render();
  });
}
function showLayers() {
  sheet((b) => {
    const hid = hiddenPurposes();
    const render = () => {
      box.innerHTML = "";
      const isPv = (r) => window.PV && PV.isPrev(r);
      const keys = Object.keys(S.purposes);
      if (S.recs.some(isPv) || (window.PV && PV.has())) keys.splice(keys.indexOf("균열검토") + 1 || keys.length, 0, PREV_LAYER);
      for (const p of keys) {
        const on = !hid.has(p), n = p === PREV_LAYER ? S.recs.filter(isPv).length : S.recs.filter((r) => r.purpose === p && !isPv(r)).length;
        box.append(el("button", { class: "lay" + (on ? " on" : ""), style: `--c:${p === PREV_LAYER ? "#16a34a" : purposeColor(p)}`, onclick: () => {
          on ? hid.add(p) : hid.delete(p); try { localStorage.setItem("hidePurposes", JSON.stringify([...hid])); } catch (e) { /* ignore */ }
          render(); draw(); } }, el("i"), `${p}`, el("small", {}, `${n}건`)));
      }
      if (window.SK) { const don = !SK.devHidden();           // (v2.116) 평면도의 전개도 표시 (굵은 선 + 삼각형) — 스케치와 따로 켜고 끔
        box.append(el("button", { class: "lay" + (don ? " on" : ""), style: `--c:${SK.DEV_COL}`, onclick: () => { SK.setDevHidden(don); render(); } },
          el("i"), "전개도", el("small", {}, `${SK.list.filter((x) => x.kind === "dim" && SK.isDevMark(x)).length}건`))); }
      if (window.SK) { const on = !SK.hidden(), npc = SK.list.filter((x) => x.src === "pc" && !x.deleted).length;
        box.append(el("button", { class: "lay" + (on ? " on" : ""), style: "--c:#e11d48", onclick: () => { SK.setHidden(on); render(); } },
          el("i"), "✎ 스케치 전체 (휴대폰)", el("small", {}, `${SK.list.filter((x) => !SK.isDevMark(x)).length - npc}개`)));
        if (npc) { const pon = !SK.pcHidden();                  // PC 인식부재 (회색조) — 따로 켜고 끔
          box.append(el("button", { class: "lay" + (pon ? " on" : ""), style: "--c:#475569", onclick: () => { SK.setPcHidden(pon); render(); } },
            el("i"), "🖥 PC 인식부재", el("small", {}, `${npc}개`))); }
        const ls = SK.layerStats();
        if (ls.kinds.length) box.append(el("div", { class: "lay-sec" }, "스케치 — 종류별"), el("div", { class: "lay-grid" + (on ? "" : " dim") },
          ls.kinds.map((k) => el("button", { class: "lay sm" + (k.on ? " on" : ""), style: "--c:#2563eb", onclick: () => { SK.setLayer("kind", k.key, !k.on); render(); } },
            el("i"), k.name, el("small", {}, String(k.n))))));
        if (ls.colors.length) box.append(el("div", { class: "lay-sec" }, "스케치 — 색깔별"), el("div", { class: "lay-grid" + (on ? "" : " dim") },
          ls.colors.map((c) => el("button", { class: "lay sm" + (c.on ? " on" : ""), style: `--c:${c.key}`, onclick: () => { SK.setLayer("color", c.key, !c.on); render(); } },
            el("i"), ({ "#e11d48": "빨강", "#f28c28": "주황", "#eab308": "노랑", "#16a34a": "초록", "#2563eb": "파랑", "#7c3aed": "보라", "#111827": "검정", "#ec4899": "분홍" })[c.key] || "",
            el("small", {}, String(c.n))))));
      }
    };
    const box = el("div", { class: "lay-box" });
    b.append(el("h3", {}, "도면에 표시할 조사"), box,
      el("div", { class: "btns" },
        el("button", { class: "b gray", onclick: () => { hid.clear(); try { localStorage.setItem("hidePurposes", "[]"); } catch (e) { /* ignore */ } if (window.SK) { SK.setHidden(false); SK.setPcHidden(false); SK.setDevHidden(false); SK.showAllLayers(); } render(); draw(); } }, "모두 보기"),
        el("span", { class: "sp" }), el("button", { class: "b ok", onclick: () => $("#modal").classList.remove("show") }, "닫기")));
    render();
  });
}

function applySk(rec, info) {      // 스케치 부재 연결: 이름·크기 공유
  if (!info) { delete rec.skm; return; }
  rec.skm = info.uid; rec.name = info.label; clearNameParts(rec); rec.exist = rec.exist || "존재";
  if ((S.purposes[rec.purpose] || {}).size) { rec.size_b = info.b; if (info.kind === "column") rec.size_h = info.h; }
}
function applyLead(rec, o) {      // 끌어서 정한 번호 위치(sheet-relative) · 점/화살표/지시선없음
  if (!o) return;
  if (o.bub) { const an = anchor(rec); rec.bx = o.bub[0] - an[0]; rec.by = o.bub[1] - an[1]; }
  if (o.mark) rec.mark = o.mark;
}
function newRec(m, t0, t1, p, dxy, lead) {
  if (!guardEdit()) return;
  if (!inspector() && !S.askedInsp) { S.askedInsp = true; askInspector(); }
  const [ax, ay] = A(...p);
  const rec = { id: S.recs.reduce((a, r) => Math.max(a, r.id || 0), 0) + 1, uid: uid(), updated: nowIso(), no: nextNo(),
    purpose: S.purpose, member: m ? m.i : null, t0, t1, x: ax, y: ay, bx: 26 / S.view.s, by: 30 / S.view.s,
    name: memberName(m), size_b: "", size_h: "", length: "", rebar: {}, exist: m || (S.purposes[S.purpose] || {}).exist ? "존재" : "", fields: {},
    photos: [], memo: "", date: today(), mobile: true, inspector: inspector() };
  if (window.CO) CO.stamp(rec);
  if (dxy) { rec.dx = dxy[0]; rec.dy = dxy[1]; }
  applyLead(rec, lead);
  if (lead && lead.sk) applySk(rec, lead.sk);
  hist("추가", () => saveRec(rec));
  S.sel = rec; S.edit = JSON.parse(JSON.stringify(rec));
  openPanel(); renderForm(); renderList(); draw();
  if (!m && !rec.skm && (S.sheet.members.length || (window.SK && SK.list.length))) toast("부재가 없는 위치 — 좌표만 기록합니다");
}

// ======================================================================= selection / panel
// ---- 목록 줄: 누르면 위치만 표시(한 번 더 누르면 해제), 길게 누르면 수정·삭제 버튼
function rowGestures(tr, onTap, onLong) {
  let t = null, longed = false;
  tr.addEventListener("pointerdown", () => { longed = false; clearTimeout(t); t = setTimeout(() => { longed = true; try { navigator.vibrate && navigator.vibrate(25); } catch (e) { /* ignore */ } onLong(); }, 500); });
  for (const ev of ["pointerup", "pointerleave", "pointercancel"]) tr.addEventListener(ev, () => clearTimeout(t));
  tr.addEventListener("contextmenu", (e) => e.preventDefault());
  tr.addEventListener("click", (e) => { if (longed || e.target.closest("button")) return; onTap(); });
}
function showRec(u, keep) {              // 창을 열지 않고 위치만 (선택 표시)
  if (S.edit && !guardEdit()) return;
  if (!keep && S.sel && S.sel.uid === u && $("#panel").classList.contains("hidden")) { S.sel = null; S.rowMenu = null; renderList(); draw(); return; }
  S.sel = S.recs.find((r) => r.uid === u) || null; S.rowMenu = null;
  if (S.sel && isPlaced(S.sel)) { const a = anchor(S.sel), [sx, sy] = w2s(...a), r = cv.getBoundingClientRect();
    if (sx < 40 || sy < 40 || sx > r.width - 40 || sy > r.height - 40) { S.view.ox = a[0] - r.width / 2 / S.view.s; S.view.oy = a[1] + r.height / 2 / S.view.s; } }
  closePanel(); renderList(); draw();
}
function rowMenuRow(r, ncol, extra) {
  const mine = isMine(r);
  return el("tr", { class: "sk-rowmenu" }, el("td", { colspan: String(ncol) },
    mine ? el("button", { class: "b edit", onclick: () => { S.rowMenu = null; selectRec(r.uid, true); beginEdit(); renderForm(); } }, "✎ 수정") :
      el("button", { class: "b gray", onclick: () => { S.rowMenu = null; selectRec(r.uid, true); } }, "👁 보기"),
    mine ? el("button", { class: "b danger", onclick: () => { S.rowMenu = null; S.sel = r; delCurrent(); } }, "삭제") : "",
    extra || "",
    el("button", { class: "b gray", onclick: () => { S.rowMenu = null; renderList(); } }, "닫기"),
    el("small", {}, `${r.inspector || ""}${r.date ? " · " + r.date : ""}`)));
}
function selectRec(u, center) {
  if (S.edit && S.edit.uid !== u && !guardEdit()) return;
  S.sel = S.recs.find((r) => r.uid === u) || null;
  if (!S.sel) return;
  if (center && isPlaced(S.sel)) { const a = anchor(S.sel), [sx, sy] = w2s(...a), r = cv.getBoundingClientRect();
    if (sx < 40 || sy < 40 || sx > r.width - 40 || sy > r.height - 40) { S.view.ox = a[0] - r.width / 2 / S.view.s; S.view.oy = a[1] + r.height / 2 / S.view.s; } }
  openPanel(); renderForm(); renderList(); draw();
}
const narrow = () => window.matchMedia("(max-width: 820px)").matches;
function openPanel() {
  $("#panel").classList.remove("hidden");
  // 입력창이 열리면 목록은 좁은 띠로 (폰 = 아래 목록, 태블릿 = 옆 목록) → 닫으면 다시 펼침 (내가 접은 건 그대로)
  const side = listDock() !== "bottom" && window.innerWidth < 1500;
  if ((side || (narrow() && listDock() === "bottom")) && !$("#list").classList.contains("collapsed")) { $("#list").classList.add("collapsed", "auto"); toggleIcon(); }
  setTimeout(resize, 0);
}
function closePanel() {
  $("#panel").classList.add("hidden");
  if ($("#list").classList.contains("auto")) { $("#list").classList.remove("collapsed", "auto"); toggleIcon(); }
  setTimeout(resize, 0);
}
$("#panelClose").onclick = () => { if (!guardEdit()) return; S.sel = null; closePanel(); renderList(); draw(); };

function guardEdit() {
  if (!S.edit) return true;
  const orig = S.recs.find((r) => r.uid === S.edit.uid);
  if (orig && JSON.stringify(orig) === JSON.stringify(S.edit)) { S.edit = null; return true; }
  if (confirm(`#${S.edit.no} 편집 내용을 저장할까요?\n(취소 = 저장하지 않음)`)) { saveEdit(); return !S.edit; }   // 스케치 크기 확인 창이 뜨면 대기
  dropEdit();
  return true;
}
// 저장하지 않고 편집을 버림 (v2.109: 새로 찍은 사진은 다시 열 때 기록에 붙이지 않게)
function dropEdit() { const e = S.edit; S.edit = null; if (!e) return; const o = recPhotoIds(S.recs.find((r) => r.uid === e.uid)); PHQ.detach([...recPhotoIds(e)].filter((id) => !o.has(id))); }
function isMine(r) { return !window.CO || CO.mine(r); }
function notMineToast(r) { toast(`👁 ${window.CO ? CO.ownerName(r) : ""} 님 기록 — 보기만 가능합니다`); }
function beginEdit() { if (!S.sel) return false; if (window.ACC && !ACC.canWork()) { ACC.lockedPrompt(); return false; } if (!isMine(S.sel)) { notMineToast(S.sel); return false; } if (!S.edit || S.edit.uid !== S.sel.uid) S.edit = JSON.parse(JSON.stringify(S.sel)); return true; }
function inspector() { try { return localStorage.getItem("inspector") || ""; } catch (e) { return ""; } }
function showInspector() { const b = $("#btnInsp"), n = inspector(); b.replaceChildren(ic("user", 17), el("span", { class: "tx" }, n || "검토자")); b.classList.toggle("none", !n); }
function askInspector() {
  const v = prompt("검토자 성함 (검측위치에 함께 기록됩니다)", inspector());
  if (v == null) return; try { localStorage.setItem("inspector", v.trim()); } catch (e) { /* private */ }
  showInspector(); toast(v.trim() ? `검토자: ${v.trim()}` : "검토자 지움");
}
function skMismatch(e) {
  if (!e || !e.skm || !window.SK || !(S.purposes[e.purpose] || {}).size) return null;
  const sk = SK.get(e.skm), info = SK.memberInfo(sk); if (!info) return null;
  const bOk = !e.size_b || String(e.size_b) === info.b, hOk = info.kind !== "column" || !e.size_h || String(e.size_h) === info.h;
  return bOk && hOk ? null : { sk, info };
}
function saveEdit() {
  if (S.edit && window.TLS && !TLS.beforeSave(S.edit)) return;
  const mm = skMismatch(S.edit);
  if (mm) { askSkSize(mm.sk, mm.info); return; }
  if (crackSplitAsk()) return;
  saveEdit0();
}
// 같은 번호(복사·위치 추가)인 균열의 내용을 바꾸면: 같은 번호 전체 변경 / 이 위치만 새 번호
function crackSplitAsk() {
  const e = S.edit; if (!e || !(S.purposes[e.purpose] || {}).crack || !e.label || e._splitOk) { if (e) delete e._splitOk; return false; }
  const orig = S.recs.find((r) => r.uid === e.uid); if (!orig) return false;
  const sibs = numRecs().filter((r) => r.uid !== e.uid && sameCrack(r, e) && (S.purposes[r.purpose] || {}).crack);
  const pick = (f) => JSON.stringify(Object.fromEntries(Object.entries(f || {}).filter(([k, v]) => k !== "trace" && v !== "" && v != null).sort()));
  if (!sibs.length || pick(orig.fields) === pick(e.fields)) return false;
  const t = CRACK_BY[(e.fields || {}).ctype] || CRACK_BY[(orig.fields || {}).ctype], code = t ? t.code : (e.label.match(/^[A-Z]+/) || ["CR"])[0];
  const nl = crackNew();
  sheet((b) => {
    const close = () => $("#modal").classList.remove("show");
    b.append(el("h3", {}, `${e.label} 내용이 바뀌었습니다`), el("p", { class: "small" }, `${e.label}은(는) ${sibs.length + 1}곳에 같은 번호로 표시되어 있습니다. 같은 번호는 같은 내용이어야 합니다.`),
      el("button", { class: "bigbtn navy", onclick: () => { close(); e._splitOk = true; saveEdit0(); toast(`${e.label} ${sibs.length + 1}곳 모두 변경`); } }, `같은 번호 전체 내용 변경`, el("small", {}, ` (${sibs.length + 1}곳)`)),
      el("button", { class: "bigbtn", onclick: () => { close(); e.label = nl; e._splitOk = true; saveEdit0(); toast(`이 위치만 ${nl}(으)로 번호 변경`); } }, `이 위치만 — 번호 변경`, el("small", {}, ` → ${nl}`)),
      el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "취소")));
  });
  return true;
}
function askSkSize(sk, info) {      // 검측 크기 ≠ 스케치 부재 크기 → 같은 이름 전체 반영 / 이 부재만(이름 변경)
  const e = S.edit, same = SK.sameName(sk), szTxt = (b, h) => info.kind === "column" ? `${b || "?"}×${h || "?"}` : `${b || "?"}`;
  const newSz = szTxt(e.size_b, e.size_h), oldSz = szTxt(info.b, info.h);
  if (same.length <= 1) { SK.setMemberSize(sk.uid, e.size_b, e.size_h, {}); toast(`스케치 ${info.label} 크기 ${oldSz} → ${newSz}`); saveEdit0(); return; }
  let step = 1;
  sheet((b) => {
    const close = () => $("#modal").classList.remove("show");
    const render = () => {
      b.innerHTML = "";
      if (step === 1) {
        b.append(el("h3", {}, "스케치 부재와 크기가 다릅니다"),
          el("p", {}, `${info.label}: 스케치 ${oldSz} → 입력 ${newSz} mm`),
          el("button", { class: "bigbtn navy", onclick: () => { close(); SK.setMemberSize(sk.uid, e.size_b, e.size_h, { all: true }); toast(`${info.label} ${same.length}개 모두 ${newSz}`); saveEdit0(); } },
            `같은 이름 ${info.label} 전체 반영`, el("small", {}, ` (${same.length}개)`)),
          el("button", { class: "bigbtn", onclick: () => { step = 2; render(); } }, "이 부재만 바꾸기", el("small", {}, " — 이름도 바꿔야 함")),
          el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: () => { close(); e.size_b = info.b; if (info.kind === "column") e.size_h = info.h; renderForm(); toast("스케치 크기로 되돌림"); } }, "취소 (되돌리기)")));
        return;
      }
      const inp = el("input", { type: "text", class: "sk-input", value: SK.nextMemberName(info.kind) });
      b.append(el("h3", {}, "이 부재만 — 새 이름"),
        el("p", { class: "small" }, `같은 이름(${info.name})은 같은 크기여야 하므로, 크기를 ${newSz}로 바꾸는 이 부재는 이름을 바꿔야 합니다.`),
        el("div", { class: "sk-numrow" }, el("span", { class: "sk-lab" }, `${info.ko} 이름`), inp),
        el("div", { class: "btns" }, el("button", { class: "b gray", onclick: () => { step = 1; render(); } }, "‹ 뒤로"), el("span", { class: "sp" }),
          el("button", { class: "b ok", onclick: () => {
            const nm = inp.value.trim(); if (!nm || nm === info.name) { toast("다른 이름을 넣으세요"); return; }
            close(); SK.setMemberSize(sk.uid, e.size_b, e.size_h, { name: nm }); e.name = `${info.ko} ${nm}`; toast(`${info.ko} ${nm} ${newSz}`); saveEdit0();
          } }, "바꾸기")));
      setTimeout(() => inp.focus(), 50);
    };
    render();
  });
}
// 스케치 부재가 바뀌면 (이름·크기) 연결된 검측 기록도 같이
window.onSkMembers = (list) => {
  if (!S.db || !list.length) return;
  const by = new Map(list.map((sk) => [sk.uid, SK.memberInfo(sk)]));
  let n = 0;
  for (const r of S.recs) {
    const info = r.skm && by.get(r.skm); if (!info) continue;
    const rec = JSON.parse(JSON.stringify(r)); applySk(rec, info);
    if (JSON.stringify(rec) === JSON.stringify(r)) continue;
    rec.updated = nowIso(); saveRec(rec); n++;
    if (S.edit && S.edit.uid === rec.uid) { applySk(S.edit, info); renderForm(); }
  }
  if (n) { renderList(); draw(); }
};
// (v2.94) 편집 창에서 ✕ 로 뺀 사진은 저장할 때 조사 파일에서도 지움 → '지운 사진' 표시(fx_phdel)가 생겨 실시간 협업 · 공유로 팀원 기기에서도 지워짐
//   (전에는 기록의 사진 목록에서만 빠지고 사진은 남아, 합칠 때 다시 살아났음)
const recPhotoIds = (r) => { const s = new Set(r && r.photos || []); for (const c of Object.values(((r && r.fields) || {}).eq || {})) for (const x of (c && c.ph) || []) s.add(x); return s; };
function dropRemovedPhotos(oldRec, newRec) {
  if (!oldRec) return 0;
  const keep = recPhotoIds(newRec); let n = 0;
  for (const id of recPhotoIds(oldRec)) {
    if (!keep.has(id) && dropPhoto(id, newRec.uid)) n++;
  }
  return n;
}
function dropPhoto(id, recUid) {                   // 사진 한 장을 조사 파일 · 기기에서 지움
  if (q("SELECT 1 FROM surveys WHERE deleted=0 AND uid<>? AND rec LIKE ? LIMIT 1", [recUid, `%${id}%`]).length) return false;   // 다른 기록이 같이 쓰는 사진은 남김
  run("DELETE FROM photos WHERE uid=?", [id]); PHQ.cancel(id);
  try { const o = q("SELECT path, dir FROM orig WHERE uid=?", [id])[0]; run("DELETE FROM orig WHERE uid=?", [id]); if (o && NATIVE) deleteOnDevice(o.path, o.dir); } catch (e) { /* 표 없음 */ }
  const u = S.photoURL.get(id); if (u) { URL.revokeObjectURL(u); S.photoURL.delete(id); }
  return true;
}
// (v2.98) 기록에서 사진 빼기 — 사진 목록 · 장비조사 시험별 목록 · 촬영본 스케치 내용까지 같이.
//   저장된 기록에 있던 사진은 [저장] 할 때 지워지고(취소하면 그대로), 아직 저장 안 한 사진은 바로 지움
function dropIfUnsaved(t, id) {
  let old = null; try { const r0 = q("SELECT rec FROM surveys WHERE uid=? AND deleted=0", [t.uid])[0]; old = r0 ? JSON.parse(r0.rec) : null; } catch (e) { old = null; }
  if (!old || !recPhotoIds(old).has(id)) dropPhoto(id, t.uid);
}
function removePhoto(t, id) {
  const i = psNoteIdx(t, id);
  if (i >= 0) { t.notes = notesOf(t).slice(); t.notes.splice(i, 1); syncMemo(t); }
  t.photos = (t.photos || []).filter((x) => x !== id);
  for (const e of Object.values((t.fields || {}).eq || {})) if (e && e.ph) e.ph = e.ph.filter((x) => x !== id);
  dropIfUnsaved(t, id);
}
// 이 사진이 촬영본 스케치면 그 내용(notes)의 순서, 아니면 -1
function psNoteIdx(r, id) { return notesOf(r).findIndex((n) => n.t === "photo" && psRef(r, n, "sk") === id); }
// 사진 미리보기 한 칸 (모든 입력창 공통) — 누르면 크게, 촬영본 스케치는 원본/스케치 보기 · 수정, ✕ 삭제
function photoCell(rec, id, can, getT, after, onDel) {
  const u = photoURL(id), i = psNoteIdx(rec, id), T = (fn) => () => { const t = getT(); if (t) fn(t); };
  const open = () => { if (i < 0) { photoZoom(u); return; }
    viewPhotoSketch(rec, notesOf(rec)[i], can, T((t) => photoSketchEdit(t, psNoteIdx(t, id), after)), onDel || T((t) => photoSketchDel(t, psNoteIdx(t, id), after))); };
  return el("div", { class: "ph" + (i >= 0 ? " ps" : "") }, u ? el("img", { src: u, onclick: open }) : "?", i >= 0 ? el("b", { class: "ps-tag" }, "✎ 스케치") : "",
    can ? el("button", { type: "button", class: "del", "aria-label": "사진 삭제", onclick: (e) => { e.stopPropagation(); (onDel || T((t) => { removePhoto(t, id); after(); if (S.edit === t) toast("사진을 뺐습니다 — 저장을 누르세요"); }))(); } }, "✕") : "");
}
function photoZoom(u) { overlay((b, close) => b.append(el("img", { src: u, style: "width:100%;border-radius:8px", onclick: close }), el("button", { class: "bigbtn ghost", onclick: close }, "닫기"))); }
function saveEdit0() { if (!S.edit) return; delete S.edit._splitOk; if (!S.edit.inspector) S.edit.inspector = inspector();
  if (inspector() && S.edit.inspector !== inspector()) S.edit.editor = inspector();      // (v2.94) 고친 사람
  let old = null; try { const r0 = q("SELECT rec FROM surveys WHERE uid=?", [S.edit.uid])[0]; old = r0 ? JSON.parse(r0.rec) : null; } catch (e) { old = null; }
  if (window.FX && FX.renameDs) { FX.renameDs(S.edit); renameCrackLabel(old, S.edit); }           // (v2.102) 부재검측 구조 · 번호가 바뀌면 사진 이름도
  saveRec(S.edit); syncCrackSiblings(S.edit); dropRemovedPhotos(old, S.edit); S.sel = S.edit; S.edit = null; toast(`#${S.sel.no} 저장`); renderForm(); renderList(); draw(); }
function renameCrackLabel(old, r) {      // (v2.105) 균열번호를 고치면 그 위치 사진 이름도 새 번호로
  if (!old || !old.label || !r.label || old.label === r.label || !(S.purposes[r.purpose] || {}).crack) return;
  const re = new RegExp("(^|_)" + stemOf(old).replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "(-\\d+)?$");
  const ids = (r.photos || []).filter((id) => re.test(photoName(id).replace(/\.[^.]+$/, "")));
  ids.forEach((id, i) => renameCrackPhoto(id, crackPhotoName(r, ids.slice(i)), r));
}
function cancelEdit() { dropEdit(); renderForm(); draw(); }

function shortSum(r) {              // 목록 '내용': 짧게 (균열 0.3×1) — 줄을 누르면 전체 입력 내용
  const p = S.purposes[r.purpose] || {}, fl = r.fields || {};
  const n = (v) => String(v).replace(/\.0+$/, "");
  if (window.TLS && TLS.isLine(r)) return TLS.short(r);
  if (p.crack && fl.ctype) {
    const f = crackF(fl);
    const sz = f.length ? f.map((k) => fl[k]).filter((v) => v !== undefined && v !== "").map(n).join("×") : "";
    return `${fl.ctype}${sz ? " " + sz : ""}`;
  }
  if (p.size) return memSizeTxt(r);
  if (p.area) { const A = areaOf(r); return A ? `${A.toFixed(1)}m²` : ""; }
  const t = summary(r) || r.memo || ""; return t.length > 14 ? t.slice(0, 14) + "…" : t;
}
function detailRow(r, ncol) {       // 선택한 줄 아래: 입력 내용 전체
  const parts = [summary(r), r.memo].filter(Boolean), nn = notesOf(r).filter((x) => x.t === "sketch" || x.t === "photo").length;
  return el("tr", { class: "detail-row" }, el("td", { colspan: String(ncol) },
    el("div", {}, parts.join(" · ") || "(입력 내용 없음)"), el("small", {}, [r.name, r.inspector, r.date, (r.photos || []).length ? `사진 ${r.photos.length}` : "", nn ? `스케치 ${nn}` : ""].filter(Boolean).join(" · "))));
}
function summary(r) {
  const p = S.purposes[r.purpose] || {}; const parts = [];
  if (window.TLS && TLS.isLine(r)) return TLS.text(r);
  if (p.equip) { const t = eqSummary(r); return t || "시험 등록 전 ([등록] 을 눌러 번호)"; }
  if (p.crack && (r.fields || {}).ctype) {
    const fl = r.fields; parts.push(`${fl.ctype} ${crackSize(fl)}`); if (fl.shape) parts.push(shapeTxt(fl.shape)); if (fl.ckind) parts.push(listOf(fl.ckind).join("·"));
    if (fl.ea && +fl.ea > 1) parts.push(`${fl.ea}개소`); if (fl.progress) parts.push(`진행성 ${fl.progress}`);
    if (!isPlaced(r)) parts.push("📍미배치"); return parts.join(" · ");
  }
  if (p.photoOnly) return viewText(r);
  if (p.size && (r.size_b || r.size_h)) parts.push(memSizeTxt(r));
  if (p.length && r.length) parts.push(`L=${r.length}m`);
  if (p.rebar && Object.values(r.rebar || {}).some(Boolean)) parts.push("철근 입력");
  if (p.exist && r.exist && r.exist !== "존재") parts.push(r.exist);
  for (const [k, lab, unit] of p.fields || []) { const v = (r.fields || {})[k]; if (v) parts.push(p.area && k !== "fin_t" ? `${v}` : `${lab} ${v}${unit}`); }
  if (p.area) { const t = loadText(r.fields), A = areaOf(r); if (A) parts.unshift(`${A.toFixed(1)}m²`); if (t) parts.push(t); }
  const cr = (r.calc || {}).result;
  if (cr && cr.summary && !cr.error) parts.push((cr.ok ? "✔ " : "✘ ") + cr.summary);
  return parts.join(" · ");
}
function positionText(r) {
  if (window.TLS && TLS.isLine(r)) return "";
  const m = S.sheet.byId.get(r.member);
  if (r.poly) return `다각형 영역 · 꼭짓점 ${r.poly.length / 2}개 · ${areaOf(r).toFixed(1)} m²`;
  if (r.area) { const [a, b, c, d] = r.area; return `영역 ${((c - a) / 1000).toFixed(2)} × ${((d - b) / 1000).toFixed(2)} m · ${areaOf(r).toFixed(1)} m²`; }
  if (!isPlaced(r)) return "📍 아직 도면에 배치하지 않음 — 아래 '도면에 배치'를 누르세요";
  if (!m) return r.member == null ? "부재 미지정" : "(부재 없음)";
  let s = `${KIND_KO[m.k]} ${m.n || "(미표기)"} #${m.i}`;
  if (m.k !== "c" && r.t0 != null) {
    const a = r.t0 * m.L;
    s += r.t1 != null ? ` · i단 ${Math.round(Math.min(a, r.t1 * m.L)).toLocaleString()}~${Math.round(Math.max(a, r.t1 * m.L)).toLocaleString()} mm`
      : ` · i단에서 ${Math.round(a).toLocaleString()} mm`;
  }
  s += `\n도면: ${m.s}` + (m.k !== "c" ? `, L=${(m.L / 1000).toFixed(2)} m` : "");
  return s;
}

function renderForm() {
  const f = $("#form"); f.innerHTML = "";
  const rec = S.edit || S.sel; const editing = !!S.edit;
  $("#editFlag").textContent = editing ? "✎ 편집 중 — 저장을 누르세요" : "";
  if (!rec) { $("#pos").textContent = ""; f.append(el("div", { class: "empty" }, "도면에서 검측위치를 누르면 번호가 붙고 여기에서 입력합니다.")); return; }
  $("#pos").textContent = positionText(rec);
  const ro = !isMine(rec);
  if (ro) f.append(el("div", { class: "ro-box" }, `👁 ${CO.ownerName(rec)} 님 기록 — 보기만 가능 (고칠 수 없음)`));
  const P = S.purposes[rec.purpose] || DEFAULT_PURPOSES["부재검측"];
  if (P.crack) rebarNew(rec.fields);
  const valTxt = (v, unit) => (v !== "" && v != null ? `${v}${unit && v ? unit : ""}` : "선택");
  const row = (label, ...vals) => f.append(el("div", { class: vals.length > 1 ? "row two" : "row" }, el("div", { class: "lab" }, label), ...vals));
  const vbtn = (key, opts = {}) => el("button", { class: "val" + (editing ? "" : " dim"), onclick: () => pick(key, opts) },
    valTxt(opts.field ? (rec.fields || {})[key] : rec[key], opts.unit ?? FIELD_UNIT[key]));
  // 순서: 용도 · 번호 · 부재명(종류/이름) · 치수 · 길이 · 철근 · 부재유무 · (용도별 항목) · 사진 · 추가사항 · 조사일
  const isLn = !!(window.TLS && TLS.isLine(rec));             // (v2.125) 기울기 · 부동침하
  if (isLn) TLS.form(f, rec, editing, ro);
  else row("용도", vbtn("purpose", { choices: Object.keys(S.purposes).filter((p) => !S.purposes[p].line) }));
  if (P.crack && rec.label) {                        // (v2.78) 균열번호 = 숫자 (고치기 · 빠진 번호 채우기)
    f.append(crackNoRow(rec, editing && !ro));
  }
  else row("번호", vbtn("no"));
  const isPrev = P.crack && window.PV && PV.isPrev(rec);     // 전차보고서 손상 다시 조사 → 부재 · B/D · 개소 · 전차비교 · 전차/현재사진
  if (isPrev) PV.panel(f, rec, editing, ro);
  else if (P.crack) {                                   // 균열검토: 손상종류 8 · 부재 8 버튼
    const fl = rec.fields || {};
    const grid8 = (key, items) => key === "cmem" ? memGrid(fl.cmem, editing, (v) => { if (!beginEdit()) return; S.edit.fields = S.edit.fields || {}; S.edit.fields.cmem = v; renderForm(); })
      : el("div", { class: "btn8" }, items.map((t) => el("button", { class: (fl[key] === t ? "on" : "") + (editing ? "" : " dim"),
      onclick: () => { if (!beginEdit()) return; const e = S.edit; e.fields = e.fields || {}; e.fields[key] = t;
        if (key === "ctype" && !e.label) e.label = crackNew(); renderForm(); draw(); } }, t)));
    const g8 = grid8("ctype", CRACK_TYPES.map((t) => t.k)), cus = isCustomType(fl.ctype);
    g8.append(el("button", { class: (cus ? "on" : "") + (editing ? "" : " dim"), onclick: () => {          // 8번째 = 직접 추가한 종류
      if (!beginEdit()) return;
      overlay((ob, close) => customTypePage(ob, { onBack: close, onClose: close, onPick: (t) => { close(); const e = S.edit; e.fields = e.fields || {}; e.fields.ctype = t.k;
        if (!e.label) e.label = crackNew(); renderForm(); draw(); } }));
    } }, cus ? fl.ctype : "다음 ›"));
    const legacy = fl.ctype && !CRACK_TYPES.some((t) => t.k === fl.ctype) && !cus;
    if (S.nuTypeFor !== rec.uid) { S.nuTypeOpen = false; S.nuTypeFor = rec.uid; }
    if (newUI() && fl.ctype && !S.nuTypeOpen) {      // 새 UI: 종류는 추가할 때 정함 → 머리에만 (바꿀 때만 8칸)
      f.append(el("div", { class: "nu-typehead" }, el("span", { class: "nu-code" }, rec.label || "?"),
        el("div", { class: "nu-tt" }, el("b", {}, fl.ctype), el("small", {}, `${rec.purpose} · 종류는 추가할 때 정했습니다`)),
        editing && !ro ? el("button", { class: "nu-chg", onclick: () => { S.nuTypeOpen = true; renderForm(); } }, "종류 바꾸기") : ""));
    } else {
      if (S.nuTypeOpen) g8.addEventListener("click", () => { S.nuTypeOpen = false; }, true);
      f.append(el("div", { class: "lab8" }, "손상종류" + (legacy ? ` (예전: ${fl.ctype})` : "")), g8);
    }
    f.append(el("div", { class: "lab8" }, "부재"), grid8("cmem", CRACK_MEMBERS));
  } else if (P.area) row("구역명", vbtn("name", { choices: ["사무실", "회의실", "복도", "화장실", "계단실", "기계실", "창고", "주거", "옥상"] }));
  else if (P.photoOnly) {                              // 전경사진: 부재명 없음 — 구분 · 위치 · 사진 · 추가사항 · 조사일
    const side = viewSide(rec), inner = side === "내부";
    row("구분", el("div", { class: "side2" }, ["외부", "내부"].map((t) => el("button", { class: (side === t ? "on" : "") + (editing ? "" : " dim"),
      onclick: () => { if (!beginEdit()) return; S.edit.fields = S.edit.fields || {}; S.edit.fields.side = t; renderForm(); draw(); } }, t))));
    row("위치", inner ? vbtn("room", { field: true, choices: [...new Set([...ROOM_USES, ...(S.picklists["하중조사.use"] || [])])] })      // 하중조사에서 '목록에 추가' 한 것도 같이
      : vbtn("loc", { field: true, choices: DEFAULT_PURPOSES["전경사진"].fields[0][3] }));
  }
  else if (P.equip) {                                  // (v2.75) 장비조사: 시험 표 (등록 · 입력 · 촬영 · 촬영본 보기)
    f.append(el("div", { class: "lab8" }, "장비조사 — 시험마다 [등록] 으로 번호 · [입력] 값 · [촬영] 사진"), equipTable(rec, editing, ro));
    if (S.eqPanelFor !== rec.uid) { S.eqPanel = null; S.eqPanelFor = rec.uid; }
    if (S.eqPanel && EQUIP_BY[S.eqPanel] && EQUIP_BY[S.eqPanel].panel) f.append(eqMemberPanel(rec, S.eqPanel, editing, ro, vbtn));
  }
  else if (!isLn) { const [mk, mc, mn] = nameParts3(rec), cls = "val" + (editing ? "" : " dim");     // 부재명 = 종류 · 기호 · 번호
    if (P.exist) row("부재\n유무", vbtn("exist"));          // (v2.70) 부재유무는 부재명 위
    const nameRow = el("div", { class: "row three" }, el("div", { class: "lab" }, "부재명"),
      el("button", { class: cls, onclick: () => pick("mkind", { choices: MEMBER_KINDS }) }, mk || "종류"),
      el("button", { class: cls, onclick: () => pick("mcode", { choices: ["C", "G", "B", "S", "W", "MW", "TG", "CG", "FG", "SB"] }) }, mc || "기호"),
      el("button", { class: cls, onclick: () => pick("mnum", { choices: ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"] }) }, mn || "번호"));
    if (P.size) {                                  // 부재명 · 치수 오른쪽 [찾기] = 일람표 인식 부재 (schedview.js) — 길이 입력은 뺌
      const sizeRow = memSizeRow(rec, vbtn);       // (v2.79) 슬래브 · 벽 = 두께, 조적벽 = 0.5B … + 두께
      f.append(el("div", { class: "find-wrap" }, el("div", { class: "find-rows" }, nameRow, sizeRow),
        el("button", { class: "find-btn" + (ro ? " dim" : ""), onclick: () => { if (ro) return; if (window.SVW) SVW.openFind(); } }, "찾기")));
    } else f.append(nameRow); }
  if (P.size && (P.crack || P.area)) row("치수", vbtn("size_b"), el("div", { class: "x" }, "X"), vbtn("size_h"));
  if (P.rebar) row("철근", el("button", { class: "val" + (editing ? "" : " dim"), onclick: () => rebarGrid() }, Object.values(rec.rebar || {}).some(Boolean) ? "입력됨." : "선택"));
  if (P.ndt) {                                     // 비파괴 — 슈미트(타격 횟수 ＋/－) · 탄산화(피복 · 깊이)
    const fl = rec.fields || {}, setF = (k, v) => { if (!beginEdit()) return; S.edit.fields = S.edit.fields || {}; if (v === "" || v == null) delete S.edit.fields[k]; else S.edit.fields[k] = v; renderForm(); };
    const n = parseInt(fl.schmidt) || 0, can = editing || !ro;
    f.append(el("div", { class: "row" }, el("div", { class: "lab" }, "슈미트"),
      el("div", { class: "ndt-step" }, el("button", { class: "ea-pm", onclick: () => can && setF("schmidt", n > 1 ? String(n - 1) : "") }, "－"),
        el("b", { class: "ndt-n" }, n ? `${n}회` : "-"), el("button", { class: "ea-pm", onclick: () => can && setF("schmidt", String(n + 1)) }, "＋"),
        el("small", {}, "친 횟수"))));
    const cb = (k, t) => el("button", { class: "val" + (editing ? "" : " dim"), onclick: () => pick(k, { field: true, unit: "mm", choices: k === "carb_cover" ? ["20", "30", "40", "50", "60", "70"] : ["0", "5", "10", "15", "20", "25", "30", "40"] }) },
      fl[k] !== undefined && fl[k] !== "" ? `${t} ${fl[k]}mm` : t);
    f.append(el("div", { class: "row two" }, el("div", { class: "lab" }, "탄산화"), cb("carb_cover", "피복"), el("div", { class: "x" }, "·"), cb("carb_depth", "깊이")));
  }
  if (rec.design) row("설계(일람표)", el("div", { class: "val dim", style: "white-space:normal;font-size:12px" },
    `${rec.design.code || ""} ${rec.design.b ? rec.design.b + (rec.design.h ? "×" + rec.design.h : "") : ""} ${schedRebar(rec.design)}`.trim()));
  if (P.exist && (P.crack || P.area || P.photoOnly)) row("부재\n유무", vbtn("exist"));
  const ctT0 = P.crack && !isPrev ? CRACK_BY[(rec.fields || {}).ctype] : null, ctT = ctT0 && ctT0.custom ? Object.assign({}, ctT0, { f: crackF(rec.fields) }) : ctT0;
  for (const [k, lab, unit, ch] of isPrev || P.photoOnly || isLn ? [] : P.fields || []) {
    if (P.crack && (k === "ctype" || k === "cmem" || k === "trace" || k === "ea" || k === "ckind" || k === "shape")) continue;
    if (P.crack && (!ctT || (!ctT.f.includes(k) && !(ctT.f[0] === "crack_w" && (k === "shape" || k === "progress"))))) continue;
    if (P.crack && k === "crack_w") {                // (v2.122) 처음 ~ 최대
      if (ro) { row(lab, el("div", { class: "val dim" }, crackW(rec.fields) ? `${crackW(rec.fields)} mm` : "-")); continue; }
      f.append(crackWRow(rec, (fk, v, re) => { if (!beginEdit()) return; const x = S.edit.fields = S.edit.fields || {}; if (v === "" && fk === "crack_w2") delete x[fk]; else x[fk] = v; if (re) renderForm(); }, true));
      continue;
    }
    if (newUI() && P.crack && !ro && (CRACK_CHIPS[k] || (ch && ch.length <= 5))) {
      const fl0 = rec.fields || {}, setK = (v, re) => { if (!beginEdit()) return; S.edit.fields = S.edit.fields || {}; S.edit.fields[k] = v; if (re !== false) renderForm(); };
      f.append(CRACK_CHIPS[k] ? nuNumRow(lab, unit, fl0[k], CRACK_CHIPS[k], setK) : nuChipRow(lab, fl0[k], ch, setK));
      continue;
    }
    row(lab, vbtn(k, { field: true, unit, choices: ch || FIELD_CHOICES[k] || (CRACK_CHIPS[k] && CRACK_CHIPS[k].map(String)) }));
  }
  if (ctT && ctT.custom && isOldMm(rec.fields) && !ro) f.append(oldMmBox(rec.fields, (v) => { if (!beginEdit()) return; const x = S.edit.fields; Object.assign(x, v); delete x.cx_b; delete x.cx_d; renderForm(); }));
  if (P.crack && ctT) {                            // 개소 · 형태(여러 개) · 종류 — 모든 균열·손상 공통
    const fl = rec.fields || {}, can = editing && !ro;
    const setF = (k) => (v) => { if (!beginEdit()) return; S.edit.fields = S.edit.fields || {}; S.edit.fields[k] = v;
      const sl = f.querySelector(".ck-scroll"), x = sl ? sl.scrollLeft : 0; renderForm(); const s2 = f.querySelector(".ck-scroll"); if (s2) s2.scrollLeft = x; };
    if (newUI() && !ro) f.append(eaInput(fl.ea, true, (v) => { if (!beginEdit()) return; S.edit.fields = S.edit.fields || {}; if (v && v !== "1") S.edit.fields.ea = v; else delete S.edit.fields.ea; }));
    else row("개소(EA)", el("button", { class: "val" + (editing ? "" : " dim"), onclick: () => pick("ea", { field: true, unit: "", choices: ["1", "2", "3", "4", "5", "6", "8", "10"] }) },
      fl.ea ? `${fl.ea}개소` : "1개소 (기본)"));
    if (ctT.f[0] === "crack_w") f.append(el("div", { class: "sk-numrow" }, el("span", { class: "sk-lab" }, "형태"), shapeChips(fl.shape, can, setF("shape"))));
    f.append(kindRow(fl.ckind, can, setF("ckind")));
  }
  if (P.crack && rec.label && !isPrev && newUI() && isPlaced(rec)) {
    const sib = S.recs.filter((x) => sameCrack(x, rec) && isPlaced(x)).sort((a, b) => (a.id || 0) - (b.id || 0));
    const eaOf = (x) => Math.max(1, parseInt(((S.edit && S.edit.uid === x.uid ? S.edit : x).fields || {}).ea) || 1);
    const tot = sib.reduce((a, x) => a + eaOf(x), 0), nAll = crackCount(rec.label, rec.owner, prevKey(rec));
    const box = el("div", { class: "nu-same" }, el("b", {}, `${rec.label} — 같은 번호 ${nAll}곳 · 이 도면 합계 ${tot}개소`));
    sib.forEach((x, i) => {
      const me = x.uid === rec.uid, n = eaOf(x);
      const pm = (d) => (ev) => { ev.stopPropagation(); if (ro || !isMine(x)) return;
        if (me) { if (!beginEdit()) return; const v = Math.max(1, n + d); S.edit.fields = S.edit.fields || {}; if (v > 1) S.edit.fields.ea = String(v); else delete S.edit.fields.ea; renderForm(); return; }
        if (S.edit && !guardEdit()) return;
        const o = JSON.parse(JSON.stringify(x)), v = Math.max(1, n + d); o.fields = o.fields || {}; if (v > 1) o.fields.ea = String(v); else delete o.fields.ea; o.updated = nowIso(); saveRec(o); renderForm(); renderList(); };
      box.append(el("div", { class: "nu-loc" + (me ? " me" : "") }, el("b", {}, `${rec.label}-${i + 1}`), el("span", {}, me ? "이 위치" : (x.name || x.fields?.cmem || "")),
        el("span", { class: "ea-ctl" }, el("button", { class: "ea-pm sm", onclick: pm(-1) }, "－"), el("b", {}, String(n)), el("button", { class: "ea-pm sm", onclick: pm(1) }, "＋")),
        me ? "" : el("button", { class: "nu-see", onclick: () => selectRec(x.uid, true) }, "보기")));
    });
    box.append(el("small", {}, "크기 · 형태는 같은 번호 모두 공통 · 개소와 사진은 위치마다"));
    f.append(box);
  } else if (P.crack && rec.label && !isPrev) f.append(el("div", { class: "load-box" }, el("b", {}, `${rec.label} — 지금 ${crackCount(rec.label, rec.owner, prevKey(rec))}곳`),
    el("small", {}, "같은 번호를 여러 곳에 표시하면 개수가 집계됩니다 (크기·형태는 모든 위치 공통, 사진은 위치마다 따로 — 이 위치 사진만 여기에)")));
  if (P.crack && !ro && !isPrev) {
    if (isPlaced(rec)) f.append(el("div", { class: "btn-pair" }, el("button", { class: "val", onclick: () => startPlacing(rec, true) }, "📍＋ 같은 번호 위치 추가"),
      el("button", { class: "val", onclick: () => startPlacing(rec) }, "↻ 이 위치 다시 지정")));
    else f.append(el("button", { class: "val wide", onclick: () => startPlacing(rec) }, "📍 도면에 배치"));
  }
  if (P.area) {
    const t = loadText(rec.fields), A = areaOf(rec);
    f.append(el("div", { class: "load-box" }, el("b", {}, "하중 참고"), el("span", {}, (A ? `면적 ${A.toFixed(1)} m² · ` : "") + (t || "실 용도·마감·천장을 고르면 계산됩니다")),
      el("small", {}, "활하중 = KDS 41 12 00 표 3.2-1 · 마감·천장 = 일반 단위중량 참고값")));
  }
  // photos
  const ph = el("div", { class: "photos" });
  for (const id of rec.photos || []) {
    ph.append(photoCell(rec, id, !ro, () => (beginEdit() ? S.edit : null), renderForm));
  }
  const cam = el("input", { type: "file", accept: "image/*", capture: "environment", multiple: "", hidden: "" });
  const gal = el("input", { type: "file", accept: "image/*", multiple: "", hidden: "" });
  const onFiles = async (ev) => { if (!beginEdit()) return; const ids = await addPhotoFiles([...ev.target.files], S.edit);
    S.edit.photos.push(...ids); ev.target.value = ""; renderForm(); toast(`사진 ${ids.length}장 — 저장을 누르세요`); };
  cam.onchange = onFiles; gal.onchange = onFiles;
  if (P.crack && !isPrev && TRACE_TYPES.includes((rec.fields || {}).ctype)) f.append(traceRow((rec.fields || {}).trace, editing && !ro,
    (v) => { if (!beginEdit()) return; S.edit.fields = S.edit.fields || {}; S.edit.fields.trace = S.edit.fields.trace === v ? "" : v; renderForm(); }));
  if (P.equip) f.append(eqPhotoStrips(rec, !ro));       // (v2.76) 장비조사 = 시험별 촬영본만 (일반 사진 칸 없음) · (v2.98) 사진마다 ✕ 삭제
  else {
    if (!ro && !isPrev) f.append(el("div", { class: "row two" }, el("div", { class: "lab" }, "사진"),
      el("button", { class: "val", onclick: () => cam.click() }, "📷 촬영"), el("div"), el("button", { class: "val", onclick: () => gal.click() }, "🖼 앨범")), cam, gal);
    if (!isPrev) f.append(ph);
  }
  if (!isPrev && window.FX) f.append(FX.reqRow(rec, editing && !ro));      // (v2.80) 📌 추가촬영 요청 → 휴대폰 촬영 목록
  f.append(notesBox(rec, !ro, () => { if (!beginEdit()) return null; return S.edit; }, () => renderForm()));
  f.append(el("div", { class: "row", style: "margin-top:10px" }, el("div", { class: "lab" }, "조사일"), vbtn("date", { choices: [today()] })));
  // (v2.94) 검측자 = 이 위치를 조사(처음 기록)한 사람. 다른 사람이 고치면 '고친 사람'도 같이 표시
  f.append(el("div", { class: "row" }, el("div", { class: "lab" }, "검측자"), vbtn("inspector", { choices: [...new Set([inspector(), rec.inspector].filter(Boolean))] })),
    rec.editor && rec.editor !== rec.inspector ? el("div", { class: "row" }, el("div", { class: "lab" }, "고친 사람"), el("div", { class: "val dim" }, `${rec.editor}${rec.updated ? " · " + String(rec.updated).slice(0, 16).replace("T", " ") : ""}`)) : "");
  const cres = (rec.calc || {}).result;
  if (P.size) f.append(el("button", { class: "val wide input-btn" + (cres ? (cres.ok ? " ok" : " ng") : ""), onclick: () => openDetail() },
    el("b", {}, "INPUT"), el("small", {}, cres ? `${cres.ok ? "✔" : "✘"} ${cres.summary}` : "상세 입력 · 휨/전단 검토")));
  const btns = el("div", { class: "btns" }, ro ? "" : el("button", { class: "b danger", onclick: delCurrent }, "위치 삭제"), el("div", { class: "sp" }));
  if (ro) btns.append(el("button", { class: "b gray", onclick: () => { S.sel = null; closePanel(); renderList(); draw(); } }, "닫기"));
  else if (editing) btns.append(el("button", { class: "b gray", onclick: cancelEdit }, "취소"), el("button", { class: "b ok", onclick: saveEdit }, "💾 저장"));
  else btns.append(el("button", { class: "b edit", onclick: () => { beginEdit(); renderForm(); } }, "✎ 편집"));
  f.append(btns);
}
const TRACE_TYPES = ["균열", "누수"];     // 사진 위 '흔적 있음/없음'
function traceRow(v, can, set) {
  return el("div", { class: "row two trace" }, el("div", { class: "lab" }, "흔적"),
    ...["있음", "없음"].flatMap((t, i) => [i ? el("div") : null, el("button", { class: "val" + (v === t ? " on" : "") + (can ? "" : " dim"), onclick: () => set(t) }, t)]).filter(Boolean));
}
const MEMBER_KINDS = CRACK_MEMBERS;      // 부재검측 부재 종류도 균열검토와 같게 (직접입력 = 이름 적기)
const KIND_CODE = { 기둥: "C", 큰보: "G", 작은보: "B", 슬래브: "S", 바닥: "S", 내력벽: "W", 조적벽: "MW", 보: "B", 거더: "G", 벽체: "W" };   // 종류를 고르면 기호 자동
function nameParts3(r) {            // 부재명 → [종류, 기호, 번호]  (큰보 G12 → 큰보 / G / 12)
  if (r.mcode != null || r.mnum != null) return [r.mkind || "", r.mcode || "", r.mnum || ""];
  const [k, n] = nameParts(r), m = /^([A-Za-z]*)\s*(.*)$/.exec(n || "") || ["", "", n || ""];
  return [k, m[1].toUpperCase(), m[2]];
}
function setNameParts(e, k, c, n) { e.mkind = k; e.mcode = c; e.mnum = n; e.mname = `${c}${n}`; e.name = [k, `${c}${n}`].filter(Boolean).join(" "); }
function clearNameParts(r) { delete r.mkind; delete r.mname; delete r.mcode; delete r.mnum; }
function nameParts(r) {             // 부재명 → [종류, 이름]  (보 G1 → 보 / G1)
  if (r.mkind != null || r.mname != null) return [r.mkind || "", r.mname || ""];
  const n = String(r.name || "").trim(); if (!n) return ["", ""];
  const kinds = [...MEMBER_KINDS.filter((x) => x !== "직접입력"), ...Object.values(KIND_KO), "보", "벽체", "기초", "계단", "기타"].sort((a, b) => b.length - a.length);
  const k = kinds.find((x) => n === x || n.startsWith(x + " "));
  return k ? [k, n.slice(k.length).trim()] : ["", n];
}
// ---- 추가사항: 타이핑 · 스케치를 여러 개 (rec.notes) — rec.memo 에는 글만 모아 둠 (PC 호환)
function notesOf(r) { return Array.isArray(r.notes) ? r.notes : (r.memo ? [{ t: "text", text: r.memo }] : []); }
function syncMemo(r) { r.memo = (r.notes || []).filter((n) => n.t === "text" && n.text).map((n) => n.text).join("\n"); }
function notesBox(rec, canEdit, getTarget, after) {
  const box = el("div", { class: "notes" });
  const list = notesOf(rec);
  // (v2.98) 촬영본 스케치는 사진 미리보기에만 보임 (스케치 사진을 못 찾을 때만 여기에 남겨 지울 수 있게)
  const inPhotos = (n) => n.t === "photo" && !!psRef(rec, n, "sk"), cnt = list.filter((n) => !inPhotos(n)).length;
  box.append(el("div", { class: "notes-head" }, el("b", {}, `추가사항${cnt ? ` ${cnt}` : ""}`),
    canEdit ? el("button", { class: "b gray", onclick: () => { const t = getTarget(); if (!t) return; typeNote(t, null, after); } }, "＋ 타이핑") : "",
    canEdit ? el("button", { class: "b gray", onclick: () => { const t = getTarget(); if (!t) return; sketchNote(t, after); } }, "＋ 스케치") : "",
    canEdit ? el("button", { class: "b gray", onclick: () => { const t = getTarget(); if (!t) return; photoSketchNew(t, after); } }, "＋ 촬영본 스케치") : ""));
  const thumbs = el("div", { class: "note-thumbs" });
  list.forEach((n, i) => {
    if (inPhotos(n)) return;
    const delFn = () => { const t = getTarget(); if (!t) return; t.notes = notesOf(t).slice(); t.notes.splice(i, 1); syncMemo(t); after(); };
    const del = canEdit ? el("button", { class: "del", onclick: (e) => { e.stopPropagation(); delFn(); } }, "✕") : "";
    if (n.t === "photo") {                              // 촬영본 스케치: 스케치 그림이 작게 (📷 표시) — 누르면 원본/스케치 보기 · 수정
      const pdel = canEdit ? el("button", { class: "del", onclick: (e) => { e.stopPropagation(); const t = getTarget(); if (t) photoSketchDel(t, i, after); } }, "✕") : "";
      const u = photoURL(psRef(rec, n, "sk")) || photoURL(psRef(rec, n, "ph"));
      thumbs.append(el("div", { class: "note-th ps", onclick: () => viewPhotoSketch(rec, n, canEdit, () => { const t = getTarget(); if (t) photoSketchEdit(t, i, after); },
        () => { const t = getTarget(); if (t) photoSketchDel(t, i, after); }) }, u ? el("img", { src: u }) : el("span", { class: "small" }, "사진 없음"), el("b", { class: "ps-tag" }, "📷 촬영본"), pdel));
      return;
    }
    if (n.t === "sketch") thumbs.append(el("div", { class: "note-th", onclick: () => viewSketchNote(n, canEdit, () => { const t = getTarget(); if (t) sketchNote(t, after, i); }, delFn) },
      el("img", { src: n.img }), del));                 // 작게 보이고, 누르면 크게 · 수정
    else box.append(el("div", { class: "note", onclick: () => { if (!canEdit) return; const t = getTarget(); if (t) typeNote(t, i, after); } }, el("span", {}, n.text), del));
  });
  if (thumbs.children.length) box.append(thumbs);
  return box;
}
function overlay(build) {           // #modal 위에 겹치는 창 (균열 입력 창 안에서도 쓰려고)
  const o = el("div", { class: "modal show ov2" }), body = el("div", { class: "sheet" });
  o.append(body); document.body.append(o);
  const close = () => o.remove();
  o.addEventListener("click", (e) => { if (e.target === o) close(); });
  build(body, close); return close;
}
// ---- 펜글씨 → 글자 (갤럭시 키보드 손글씨가 없는 태블릿에서도) ------------------------------------
//   ① 브라우저 손글씨 인식(Handwriting Recognition API, 되는 기기만) ② Google 손글씨 인식(인터넷 필요)
async function hwRecognize(strokes, W, H) {
  if ("createHandwritingRecognizer" in navigator && window.HandwritingStroke) {
    try {
      const r = await navigator.createHandwritingRecognizer({ languages: ["ko"] }), d = r.startDrawing({ recognitionType: "text", inputType: "stylus" });
      for (const s of strokes) { const hs = new HandwritingStroke(); s.x.forEach((x, i) => hs.addPoint({ x, y: s.y[i], t: s.t[i] })); d.addStroke(hs); }
      const pr = await d.getPrediction(); d.clear(); r.finish && r.finish();
      if (pr && pr.length) return pr.map((p) => p.text);
    } catch (e) { /* 다음 방법 */ }
  }
  const body = { app_version: 0.4, api_level: "537.36", device: navigator.userAgent, input_type: 0, options: "enable_pre_space",
    requests: [{ writing_guide: { writing_area_width: Math.round(W), writing_area_height: Math.round(H) }, pre_context: "", max_num_results: 8, max_completions: 0,
      language: "ko", ink: strokes.map((s) => [s.x.map(Math.round), s.y.map(Math.round), s.t]) }] };
  const url = "https://inputtools.google.com/request?ithl=ko&itsg=0&ime=handwriting&app=strcad";
  let res;
  try { res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }); }
  catch (e) { res = await fetch(url, { method: "POST", headers: { "Content-Type": "text/plain" }, body: JSON.stringify(body) }); }    // CORS 사전요청이 막히면 단순 요청으로
  const j = await res.json();
  if (j[0] !== "SUCCESS" || !j[1] || !j[1][0]) throw new Error("인식 실패");
  return j[1][0][1] || [];
}
function penWrite(init, onDone, title) {           // 손글씨 창 — 쓰고 잠깐 멈추면 후보 → 눌러서 넣기 · [확인] = 글자로
  overlay((b, close) => {
    b.classList.add("pw-sheet");
    let text = init || "", strokes = [], cur = null, t0 = 0, timer = null, busy = false;
    const out = el("div", { class: "pw-out" }), cands = el("div", { class: "pw-cands" }), c = el("canvas", { class: "pw-cv" }), msg = el("small", { class: "pw-msg" }, "");
    const paintOut = () => { out.textContent = text || " "; out.classList.toggle("empty", !text); };
    const size = () => { const W = Math.min(b.clientWidth - 24, 900) || 320, H = Math.round(Math.min(260, Math.max(160, W * 0.38))), dpr = window.devicePixelRatio || 1;
      c.width = W * dpr; c.height = H * dpr; c.style.width = W + "px"; c.style.height = H + "px"; const g = c.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0); return [W, H]; };
    const paint = () => { const [W, H] = [c.clientWidth, c.clientHeight], g = c.getContext("2d"); g.clearRect(0, 0, W, H);
      g.strokeStyle = "#cbd5e1"; g.setLineDash([6, 6]); g.beginPath(); g.moveTo(10, H * 0.72); g.lineTo(W - 10, H * 0.72); g.stroke(); g.setLineDash([]);
      g.strokeStyle = "#0f172a"; g.lineWidth = 3; g.lineCap = "round"; g.lineJoin = "round";
      for (const s of strokes.concat(cur ? [cur] : [])) { g.beginPath(); s.x.forEach((x, i) => (i ? g.lineTo(x, s.y[i]) : g.moveTo(x, s.y[i]))); g.stroke(); } };
    const recog = async () => {
      if (!strokes.length || busy) return; busy = true; msg.textContent = "인식 중…";
      try { const L = await hwRecognize(strokes, c.clientWidth, c.clientHeight); cands.innerHTML = "";
        L.slice(0, 8).forEach((w, i) => cands.append(el("button", { class: "pw-c" + (i ? "" : " top"), onclick: () => accept(w) }, w)));
        msg.textContent = L.length ? "후보를 누르면 넣습니다 (이어서 쓰면 첫 후보가 들어감)" : "알아보지 못했습니다 — 다시 써 보세요"; }
      catch (e) { msg.textContent = "인식 실패 — 인터넷 연결을 확인하세요 (갤럭시는 키보드 손글씨도 됩니다)"; }
      busy = false;
    };
    const accept = (w) => { text += w; strokes = []; cands.innerHTML = ""; msg.textContent = ""; paintOut(); paint(); };
    c.style.touchAction = "none";
    c.addEventListener("pointerdown", (ev) => {
      clearTimeout(timer);
      const top = cands.querySelector(".pw-c.top");               // 후보가 떠 있는데 새로 쓰기 시작 = 첫 후보 넣고 이어 쓰기
      if (top && strokes.length) accept(top.textContent);
      c.setPointerCapture(ev.pointerId); if (!t0) t0 = Date.now(); cur = { x: [ev.offsetX], y: [ev.offsetY], t: [Date.now() - t0] };
    });
    c.addEventListener("pointermove", (ev) => { if (!cur) return; cur.x.push(ev.offsetX); cur.y.push(ev.offsetY); cur.t.push(Date.now() - t0); paint(); });
    const up = () => { if (!cur) return; if (cur.x.length) strokes.push(cur); cur = null; paint(); clearTimeout(timer); timer = setTimeout(recog, 650); };
    c.addEventListener("pointerup", up); c.addEventListener("pointercancel", up);
    const finish = () => { const top = cands.querySelector(".pw-c.top"); if (top && strokes.length) accept(top.textContent); close(); onDone(text); };
    b.append(el("h3", {}, title || "✍ 펜글씨 → 글자"), out, c, cands, msg,
      el("div", { class: "btns" },
        el("button", { class: "b gray", onclick: () => { strokes.pop(); paint(); clearTimeout(timer); timer = setTimeout(recog, 300); } }, "↶ 획"),
        el("button", { class: "b gray", onclick: () => { strokes = []; cands.innerHTML = ""; paint(); } }, "지우기"),
        el("button", { class: "b gray", onclick: () => { const top = cands.querySelector(".pw-c.top"); if (top && strokes.length) accept(top.textContent); text += " "; paintOut(); } }, "␣ 띄어쓰기"),
        el("button", { class: "b gray", onclick: () => { text = text.slice(0, -1); paintOut(); } }, "⌫"),
        el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "취소"), el("button", { class: "b ok", onclick: finish }, "확인")));
    paintOut(); requestAnimationFrame(() => { size(); paint(); });
  });
}
function penBtn(inp, label) {                      // 입력칸 옆 ✍ — 펜글씨로 쓴 글자를 그 칸 커서 자리에 넣음
  return el("button", { type: "button", class: "b gray pen-btn", title: "펜글씨로 쓰기", onclick: (ev) => { ev.preventDefault(); ev.stopPropagation();
    const a = inp.selectionStart != null ? inp.selectionStart : inp.value.length, z = inp.selectionEnd != null ? inp.selectionEnd : a;
    penWrite("", (t) => { if (!t) return; inp.value = inp.value.slice(0, a) + t + inp.value.slice(z); inp.dispatchEvent(new Event("input", { bubbles: true })); inp.focus(); });
  } }, label || "✍");
}
window.penBtn = penBtn; window.penWrite = penWrite;
function typeNote(t, idx, after) {
  const cur = idx != null ? notesOf(t)[idx] : null;
  overlay((b, close) => {
    const ta = el("textarea", {}); ta.value = cur ? cur.text : "";
    b.append(el("h3", {}, "추가사항 — 타이핑", penBtn(ta, "✍ 펜글씨")), ta, el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "취소"),
      el("button", { class: "b ok", onclick: () => { const v = ta.value.trim(); t.notes = notesOf(t).slice();
        if (idx != null) { if (v) t.notes[idx] = { t: "text", text: v, d: today() }; else t.notes.splice(idx, 1); } else if (v) t.notes.push({ t: "text", text: v, d: today() });
        syncMemo(t); close(); after(); } }, "확인")));
    setTimeout(() => ta.focus(), 50);
  });
}
// ---- 그리기 판 (스케치 '그림 넣기'용): 펜 색 · 지우개 · 되돌리기 — transparent=true 면 배경 투명 PNG
window.padOverlay = function padOverlay(o) {
  overlay((b, close) => {
    const W = Math.min(620, window.innerWidth - 48), H = Math.round(W * (o.init && o.init.ar ? Math.min(1.2, Math.max(0.4, o.init.ar)) : 0.62));
    const c = el("canvas", { width: W, height: H, class: "note-pad" + (o.transparent ? " clear" : "") }), g = c.getContext("2d");
    const strokes = o.init && o.init.strokes ? o.init.strokes.map((s0) => ({ c: s0.c, w: s0.w, e: s0.e, p: s0.p.map(([x, y]) => [x * W, y * H]) })) : [];
    let col = o.color || "#111827", cur = null;
    const paint = () => {
      g.clearRect(0, 0, W, H); if (!o.transparent) { g.fillStyle = "#fff"; g.fillRect(0, 0, W, H); }
      g.lineCap = "round"; g.lineJoin = "round";
      for (const s0 of strokes) {
        g.globalCompositeOperation = s0.e && o.transparent ? "destination-out" : "source-over";
        g.strokeStyle = s0.e ? "#fff" : s0.c; g.lineWidth = s0.w; g.beginPath(); s0.p.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y))); g.stroke();
      }
      g.globalCompositeOperation = "source-over";
    };
    const pos = (e) => { const r = c.getBoundingClientRect(); return [(e.clientX - r.left) * W / r.width, (e.clientY - r.top) * H / r.height]; };
    c.addEventListener("pointerdown", (e) => { c.setPointerCapture(e.pointerId);
      cur = col === "eraser" ? { c: "#fff", w: 20, e: true, p: [pos(e)] } : { c: col, w: e.pointerType === "pen" ? 3 : 3.5, p: [pos(e)] }; strokes.push(cur); paint(); });
    c.addEventListener("pointermove", (e) => { if (!cur) return; cur.p.push(pos(e)); paint(); });
    for (const ev of ["pointerup", "pointercancel"]) c.addEventListener(ev, () => { cur = null; });
    const cols = el("div", { class: "sk-chips" });
    const pal = [[o.color || "#e11d48", "현재색"], ["#111827", "검정"], ["#e11d48", "빨강"], ["#2563eb", "파랑"], ["#16a34a", "초록"]].filter((v, i, a) => a.findIndex((x) => x[0] === v[0]) === i);
    const drawCols = () => { cols.innerHTML = ""; for (const [cc, nm] of pal) cols.append(el("button", { class: col === cc ? "on" : "", onclick: () => { col = cc; drawCols(); } }, el("i", { class: "sk-dot", style: `background:${cc}` }), nm));
      cols.append(el("button", { class: col === "eraser" ? "on" : "", onclick: () => { col = "eraser"; drawCols(); } }, "🧽 지우개")); };
    drawCols(); paint();
    b.append(el("h3", {}, o.title || "스케치"), c, el("div", { class: "note-tools" }, cols,
      el("button", { class: "b gray", onclick: () => { strokes.pop(); paint(); } }, "↶"), el("button", { class: "b gray", onclick: () => { strokes.length = 0; paint(); } }, "지우기")),
      el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "취소"),
        el("button", { class: "b ok", onclick: () => {
          if (!strokes.some((s0) => !s0.e)) { toast("그린 것이 없습니다"); return; }
          // 그린 부분만 잘라서 (여백 제거)
          let x0 = W, y0 = H, x1 = 0, y1 = 0;
          for (const s0 of strokes) if (!s0.e) for (const [x, y] of s0.p) { x0 = Math.min(x0, x - s0.w); y0 = Math.min(y0, y - s0.w); x1 = Math.max(x1, x + s0.w); y1 = Math.max(y1, y + s0.w); }
          x0 = Math.max(0, Math.floor(x0)); y0 = Math.max(0, Math.floor(y0)); x1 = Math.min(W, Math.ceil(x1)); y1 = Math.min(H, Math.ceil(y1));
          const cw = Math.max(8, x1 - x0), ch = Math.max(8, y1 - y0), out = document.createElement("canvas"); out.width = cw; out.height = ch;
          out.getContext("2d").drawImage(c, x0, y0, cw, ch, 0, 0, cw, ch);
          const norm = strokes.map((s0) => ({ c: s0.c, w: s0.w, e: s0.e || undefined, p: s0.p.map(([x, y]) => [+((x - x0) / cw).toFixed(4), +((y - y0) / ch).toFixed(4)]) }));
          close(); o.done(out.toDataURL("image/png"), norm, cw, ch);
        } }, o.okText || "넣기")));
  });
};
function viewSketchNote(n, canEdit, onEdit, onDel) {
  overlay((b, close) => {
    b.append(el("h3", {}, "추가사항 — 스케치" + (n.d ? ` (${n.d})` : "")), el("img", { src: n.img, class: "note-big" }),
      el("div", { class: "btns" }, canEdit ? el("button", { class: "b danger", onclick: () => { close(); onDel(); } }, "삭제") : "", el("span", { class: "sp" }),
        el("button", { class: "b gray", onclick: close }, "닫기"), canEdit ? el("button", { class: "b ok", onclick: () => { close(); onEdit(); } }, "✎ 수정") : ""));
  });
}
function sketchNote(t, after, idx) {
  const old = idx != null ? notesOf(t)[idx] : null;
  overlay((b, close) => {
    const W = Math.min(620, window.innerWidth - 48), H = Math.round(W * 0.62);
    const c = el("canvas", { width: W, height: H, class: "note-pad" }), g = c.getContext("2d");
    // 수정: 저장해 둔 획(0~1 좌표)을 다시 불러옴 — 획이 없는 예전 그림은 배경으로
    const strokes = old && old.strokes ? old.strokes.map((s0) => ({ c: s0.c, w: s0.w, p: s0.p.map(([x, y]) => [x * W, y * H]) })) : [];
    let bg = null; if (old && !old.strokes) { bg = new Image(); bg.onload = () => paint(); bg.src = old.img; }
    let col = "#111827", cur = null;
    const paint = () => { g.fillStyle = "#fff"; g.fillRect(0, 0, W, H); if (bg && bg.complete) g.drawImage(bg, 0, 0, W, H); g.lineCap = "round"; g.lineJoin = "round";
      for (const s0 of strokes) { g.strokeStyle = s0.c; g.lineWidth = s0.w; g.beginPath(); s0.p.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y))); g.stroke(); } };
    const pos = (e) => { const r = c.getBoundingClientRect(); return [(e.clientX - r.left) * W / r.width, (e.clientY - r.top) * H / r.height]; };
    c.addEventListener("pointerdown", (e) => { c.setPointerCapture(e.pointerId);
      cur = col === "eraser" ? { c: "#ffffff", w: 20, p: [pos(e)] } : { c: col, w: e.pointerType === "pen" ? 2.5 : 3, p: [pos(e)] };   // 지우개 = 굵은 흰 선 (끈 자리만 지워짐)
      strokes.push(cur); paint(); });
    c.addEventListener("pointermove", (e) => { if (!cur) return; cur.p.push(pos(e)); paint(); });
    for (const ev of ["pointerup", "pointercancel"]) c.addEventListener(ev, () => { cur = null; });
    const cols = el("div", { class: "sk-chips" });
    const drawCols = () => { cols.innerHTML = ""; for (const [cc, nm] of [["#111827", "검정"], ["#e11d48", "빨강"], ["#2563eb", "파랑"]]) cols.append(el("button", { class: col === cc ? "on" : "", onclick: () => { col = cc; drawCols(); } }, el("i", { class: "sk-dot", style: `background:${cc}` }), nm));
      cols.append(el("button", { class: col === "eraser" ? "on" : "", onclick: () => { col = "eraser"; drawCols(); } }, "🧽 지우개")); };
    drawCols(); paint();
    b.append(el("h3", {}, old ? "추가사항 — 스케치 수정" : "추가사항 — 스케치"), c, el("div", { class: "note-tools" }, cols,
      el("button", { class: "b gray", onclick: () => { strokes.pop(); paint(); } }, "↶"), el("button", { class: "b gray", onclick: () => { strokes.length = 0; paint(); } }, "지우기")),
      el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "취소"),
        el("button", { class: "b ok", onclick: () => {
          if (!strokes.length && !bg) { close(); return; }
          const note = { t: "sketch", img: c.toDataURL("image/png"), d: today(), strokes: strokes.map((s0) => ({ c: s0.c, w: s0.w, p: s0.p.map(([x, y]) => [+(x / W).toFixed(4), +(y / H).toFixed(4)]) })) };
          t.notes = notesOf(t).slice(); if (old) t.notes[idx] = note; else t.notes.push(note); syncMemo(t); close(); after(); } }, "확인")));
  });
}
// ---- 촬영본 스케치 (시작 = 추가사항 [＋ 촬영본 스케치], 저장 = 사진 미리보기) — 찍은 사진 위에 스케치. 원본 사진과 스케치 사진은 따로 (둘 다 이 기록의 사진, 스케치 = '원본이름_스케치.jpg')
//   note = { t: "photo", ph: 원본 uid, sk: 스케치 uid, pn: 원본 이름, sn: 스케치 이름, d, strokes: [{c, w(사진 폭 비율), p: [[x,y] 0~1]}], texts: [{x, y, s, c, text}] }
//   PC 로 갔다 오면 uid 가 바뀌므로 이름(pn · sn)으로도 찾음
function psRef(r, n, key) {
  const ids = (r && r.photos) || [], u = n[key];
  if (u && ids.includes(u)) return u;
  const nm = String(n[key === "ph" ? "pn" : "sn"] || "").replace(/\.[^.]+$/, "");
  if (!nm) return u && q("SELECT 1 FROM photos WHERE uid=?", [u]).length ? u : null;
  for (const id of ids) { const row = q("SELECT name FROM photos WHERE uid=?", [id])[0]; if (row && String(row.name).replace(/\.[^.]+$/, "").endsWith(nm)) return id; }
  return null;
}
function photoName(id) { const r = q("SELECT name FROM photos WHERE uid=?", [id])[0]; return r ? r.name : ""; }
function photoSketchNew(t, after) {
  const cam = el("input", { type: "file", accept: "image/*", capture: "environment", hidden: "" });
  const gal = el("input", { type: "file", accept: "image/*", hidden: "" });
  overlay((b, close) => {
    const go = async (ev) => {
      const f = ev.target.files && ev.target.files[0]; if (!f) return; close();
      const ids = await addPhotoFiles([f], t); if (!ids.length) return;
      t.photos = (t.photos || []).concat(ids);                   // 원본 사진 = 이 기록의 사진으로 따로 저장
      after(); photoSketchPad(t, ids[0], null, after);
    };
    cam.onchange = go; gal.onchange = go;
    const have = (t.photos || []).filter((id) => !notesOf(t).some((n) => n.t === "photo" && psRef(t, n, "sk") === id));
    const pick = el("div", { class: "photos" });
    for (const id of have) { const u = photoURL(id); if (u) pick.append(el("div", { class: "ph", onclick: () => { close(); photoSketchPad(t, id, null, after); } }, el("img", { src: u }))); }
    b.append(el("h3", {}, "촬영본 스케치"), el("p", { class: "small" }, "사진을 찍거나 고르면 그 위에 스케치합니다. 원본 사진과 스케치 사진은 사진 미리보기에 따로 저장됩니다."),
      el("div", { class: "btn-pair" }, el("button", { class: "val", onclick: () => cam.click() }, "📷 촬영"), el("button", { class: "val", onclick: () => gal.click() }, "🖼 앨범")),
      have.length ? el("p", { class: "small" }, "또는 이 기록의 사진에 그리기:") : "", have.length ? pick : "", cam, gal,
      el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "취소")));
  });
}
function photoSketchEdit(t, idx, after) {
  const n = notesOf(t)[idx]; if (!n) return;
  const ph = psRef(t, n, "ph");
  if (!ph) { toast("원본 사진이 없어 수정할 수 없습니다 (사진이 지워졌습니다)", 3000); return; }
  photoSketchPad(t, ph, idx, after);
}
function photoSketchDel(t, idx, after) {
  const n = notesOf(t)[idx]; if (!n) return;
  if (!confirm("촬영본 스케치를 지울까요?\n(스케치 사진만 지우고 원본 사진은 남겨 둡니다)")) return;
  const sk = psRef(t, n, "sk");
  if (sk) removePhoto(t, sk); else { t.notes = notesOf(t).slice(); t.notes.splice(idx, 1); syncMemo(t); }
  persistSoon(); after();
}
function viewPhotoSketch(r, n, canEdit, onEdit, onDel) {
  overlay((b, close) => {
    const pu = photoURL(psRef(r, n, "ph")), su = photoURL(psRef(r, n, "sk"));
    let show = su ? "sk" : "ph";
    const img = el("img", { class: "note-big" }), tg = el("div", { class: "seg" });
    const paintV = () => { img.src = (show === "sk" ? su : pu) || ""; tg.innerHTML = "";
      tg.append(el("button", { class: show === "sk" ? "on" : "", onclick: () => { show = "sk"; paintV(); } }, "✎ 스케치"),
        el("button", { class: show === "ph" ? "on" : "", onclick: () => { show = "ph"; paintV(); } }, "📷 원본")); };
    paintV();
    b.append(el("h3", {}, "촬영본 스케치" + (n.d ? ` (${n.d})` : "")), tg, img,
      el("div", { class: "btns" }, canEdit ? el("button", { class: "b danger", onclick: () => { close(); onDel(); } }, "삭제") : "", el("span", { class: "sp" }),
        el("button", { class: "b gray", onclick: close }, "닫기"), canEdit && pu ? el("button", { class: "b ok", onclick: () => { close(); onEdit(); } }, "✎ 수정") : ""));
  });
}
// 사진 위 그리기 판: 펜(색·굵기) · 글자 · 지우개(획 단위) · 되돌리기 — [저장] = 사진 크기 그대로 합쳐서 '원본이름_스케치.jpg'
function photoSketchPad(t, phId, idx, after) {
  if (PHQ.pending(phId)) { withBusy("사진 준비 중…", () => PHQ.ready([phId])).then(() => photoSketchPad(t, phId, idx, after)); return; }      // (v2.109) 축소본이 끝난 뒤에 그림
  const url = photoURL(phId); if (!url) { toast("사진을 열 수 없습니다"); return; }
  const old = idx != null ? notesOf(t)[idx] : null;
  const img = new Image();
  img.onload = () => overlay((b, close) => {
    b.classList.add("ps-sheet");
    const IW = img.naturalWidth, IH = img.naturalHeight;
    const maxW = Math.min(900, window.innerWidth - 40), maxH = Math.max(240, window.innerHeight * 0.6), k = Math.min(maxW / IW, maxH / IH);
    const W = Math.round(IW * k), H = Math.round(IH * k), dpr = window.devicePixelRatio || 1;
    const c = el("canvas", { class: "note-pad ps-pad" }); c.width = W * dpr; c.height = H * dpr; c.style.width = W + "px"; c.style.height = H + "px";
    const g = c.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0);
    const strokes = old && old.strokes ? old.strokes.map((s0) => ({ c: s0.c, w: s0.w, p: s0.p.map((pt) => pt.slice()) })) : [];
    const texts = old && old.texts ? old.texts.map((x) => ({ ...x })) : [];
    const hist = strokes.map(() => "s").concat(texts.map(() => "t"));    // 되돌리기: ["s"|"t"|["del", kind, item, at]] (수정 = 예전 획도 되돌림)
    let col = "#ef4444", wid = 0.006, tool = "pen", cur = null;
    const drawAll = (ctx, w, h) => {
      ctx.drawImage(img, 0, 0, w, h); ctx.lineCap = "round"; ctx.lineJoin = "round";
      for (const s0 of strokes) { ctx.strokeStyle = s0.c; ctx.lineWidth = Math.max(1, s0.w * w); ctx.beginPath(); s0.p.forEach(([x, y], i) => (i ? ctx.lineTo(x * w, y * h) : ctx.moveTo(x * w, y * h))); if (s0.p.length === 1) ctx.lineTo(s0.p[0][0] * w + 0.1, s0.p[0][1] * h); ctx.stroke(); }
      for (const x of texts) { const fs = Math.max(10, x.s * w); ctx.font = `bold ${fs}px sans-serif`; ctx.textBaseline = "top";
        ctx.lineWidth = Math.max(2, fs / 6); ctx.strokeStyle = x.c === "#ffffff" ? "#000" : "#fff"; ctx.strokeText(x.text, x.x * w, x.y * h); ctx.fillStyle = x.c; ctx.fillText(x.text, x.x * w, x.y * h); }
    };
    const paintP = () => { g.clearRect(0, 0, W, H); drawAll(g, W, H); };
    const pos = (e) => { const r = c.getBoundingClientRect(); return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height]; };
    const erase = ([x, y]) => {                         // 지우개 = 닿은 획 · 글자를 통째로
      const R = 16 / W;
      for (let i = strokes.length - 1; i >= 0; i--) if (strokes[i].p.some(([a, bb]) => Math.hypot(a - x, (bb - y) * H / W) < R + strokes[i].w)) { hist.push(["del", "s", strokes[i], i]); strokes.splice(i, 1); }
      for (let i = texts.length - 1; i >= 0; i--) { const tx = texts[i], tw = tx.s * tx.text.length * 0.9, th = tx.s * IW / IH * 1.2;
        if (x > tx.x - R && x < tx.x + tw + R && y > tx.y - R && y < tx.y + th + R) { hist.push(["del", "t", tx, i]); texts.splice(i, 1); } }
      paintP();
    };
    c.style.touchAction = "none";
    c.addEventListener("pointerdown", (e) => { c.setPointerCapture(e.pointerId); const p = pos(e);
      if (tool === "eraser") { cur = "erase"; erase(p); return; }
      if (tool === "text") { addText(p); return; }
      cur = { c: col, w: e.pointerType === "pen" ? wid * 0.85 : wid, p: [p] }; strokes.push(cur); hist.push("s"); paintP(); });
    c.addEventListener("pointermove", (e) => { if (!cur) return; if (cur === "erase") { erase(pos(e)); return; } cur.p.push(pos(e).map((v) => +v.toFixed(4))); paintP(); });
    for (const ev of ["pointerup", "pointercancel"]) c.addEventListener(ev, () => { cur = null; });
    const addText = (p) => overlay((b2, close2) => {
      const inp = el("input", { type: "text", placeholder: "예: cw=0.3mm, L=1.5m" });
      const ok = () => { const v = inp.value.trim(); close2(); if (!v) return; texts.push({ x: +p[0].toFixed(4), y: +p[1].toFixed(4), s: wid * 5, c: col, text: v }); hist.push("t"); paintP(); };
      inp.addEventListener("keydown", (e) => { if (e.key === "Enter") ok(); });
      b2.append(el("h3", {}, "글자 넣기", penBtn(inp, "✍ 펜글씨")), inp, el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close2 }, "취소"), el("button", { class: "b ok", onclick: ok }, "넣기")));
      setTimeout(() => inp.focus(), 50);
    });
    const undo = () => { const h = hist.pop(); if (!h) return;
      if (h === "s") strokes.pop(); else if (h === "t") texts.pop(); else (h[1] === "s" ? strokes : texts).splice(h[3], 0, h[2]); paintP(); };
    const cols = el("div", { class: "sk-chips" }), tools = el("div", { class: "sk-chips" });
    const PAL = [["#ef4444", "빨강"], ["#facc15", "노랑"], ["#3b82f6", "파랑"], ["#22c55e", "초록"], ["#111827", "검정"], ["#ffffff", "흰색"]];
    const drawUI = () => { cols.innerHTML = ""; tools.innerHTML = "";
      for (const [cc, nm] of PAL) cols.append(el("button", { class: col === cc && tool !== "eraser" ? "on" : "", onclick: () => { col = cc; if (tool === "eraser") tool = "pen"; drawUI(); } }, el("i", { class: "sk-dot", style: `background:${cc};border:1px solid #94a3b8` }), nm));
      for (const [w, nm] of [[0.003, "가늘게"], [0.006, "보통"], [0.012, "굵게"]]) tools.append(el("button", { class: wid === w ? "on" : "", onclick: () => { wid = w; drawUI(); } }, nm));
      tools.append(el("button", { class: tool === "pen" ? "on" : "", onclick: () => { tool = "pen"; drawUI(); } }, "✎ 펜"),
        el("button", { class: tool === "text" ? "on" : "", onclick: () => { tool = "text"; drawUI(); toast("사진에서 글자 넣을 곳을 누르세요", 1500); } }, "T 글자"),
        el("button", { class: tool === "eraser" ? "on" : "", onclick: () => { tool = "eraser"; drawUI(); } }, "🧽 지우개")); };
    drawUI(); paintP();
    const save = async () => {
      if (!strokes.length && !texts.length) { toast("그린 것이 없습니다"); return; }
      const out = document.createElement("canvas"); out.width = IW; out.height = IH; drawAll(out.getContext("2d"), IW, IH);
      const blob = await new Promise((res) => out.toBlob(res, "image/jpeg", 0.88));
      const data = new Uint8Array(await blob.arrayBuffer());
      const pn = photoName(phId) || "사진.jpg", sn = pn.replace(/\.[^.]+$/, "") + "_스케치.jpg";
      const oldSk = old ? psRef(t, old, "sk") : null;
      const skId = "ph_" + uid().slice(0, 16);
      run("INSERT INTO photos (uid, survey_uid, name, mime, data, created) VALUES (?,?,?,?,?,?)", [skId, t.uid, sn, "image/jpeg", data, nowIso()]);
      if (window.CO) CO.mark("ph", skId);
      const eqm = (t.fields || {}).eq || {}, eqc = Object.keys(eqm).find((c) => ((eqm[c] || {}).ph || []).some((x) => x === phId || x === oldSk));      // (v2.98) 장비조사 = 원본 사진의 시험에 같이
      if (NATIVE) { try { await saveToDevice(`StrCAD/사진/${safeName(S.meta.project)}/${photoSub(t, eqc)}${sn}`, data); } catch (e) { console.warn("스케치 사진 저장 실패", e); } }
      const put = (L) => { const ph = (L || []).slice(), a = oldSk ? ph.indexOf(oldSk) : -1, o = ph.indexOf(phId);
        if (a >= 0) ph[a] = skId; else if (o >= 0) ph.splice(o + 1, 0, skId); else ph.push(skId); return ph; };
      t.photos = put(t.photos); if (eqc) eqm[eqc].ph = put(eqm[eqc].ph);
      if (oldSk) dropIfUnsaved(t, oldSk);                        // 저장된 스케치를 고친 것이면 [저장] 할 때 예전 것을 지움 (취소하면 그대로)
      const note = { t: "photo", ph: phId, sk: skId, pn, sn, d: today(),
        strokes: strokes.map((s0) => ({ c: s0.c, w: +s0.w.toFixed(5), p: s0.p.map(([x, y]) => [+x.toFixed(4), +y.toFixed(4)]) })), texts };
      t.notes = notesOf(t).slice(); if (old) t.notes[idx] = note; else t.notes.push(note);
      syncMemo(t); persistSoon(); close(); after(); toast("촬영본 스케치 저장 — 원본 · 스케치 사진 따로" + (S.edit === t ? " (저장을 누르세요)" : ""), 2200);
    };
    b.append(el("h3", {}, old ? "촬영본 스케치 — 수정" : "촬영본 스케치"), c, el("div", { class: "note-tools" }, cols), el("div", { class: "note-tools" }, tools,
      el("button", { class: "b gray", onclick: undo }, "↶"), el("button", { class: "b gray", onclick: () => { if (!strokes.length && !texts.length) return; strokes.length = 0; texts.length = 0; hist.length = 0; paintP(); } }, "지우기")),
      el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: () => { close(); if (!old) toast("원본 사진만 저장했습니다", 1800); } }, "취소"),
        el("button", { class: "b ok", onclick: save }, "저장")));
  });
  img.onerror = () => toast("사진을 열 수 없습니다");
  img.src = url;
}
function delCurrent() {
  const r = S.sel; if (!r) return;
  if (!isMine(r)) { notMineToast(r); return; }
  if (!confirm(`#${r.no} 검측위치를 삭제할까요?`)) return;
  S.edit = null; if (window.PO) PO.removeRecs([r]); else deleteRec(r); S.sel = null; closePanel(); renderList(); draw(); toast(`#${r.no} 삭제`);
}

// ======================================================================= pickers
function sheet(build) {
  const m = $("#modal"), b = $("#modalBody"); b.innerHTML = ""; delete m.dataset.lock; m._back = null; build(b); m.classList.add("show");
  return () => m.classList.remove("show");
}
// 바깥을 누르면 닫힘 (dataset.lock = 꼭 입력해야 하는 창 — 예: 가입 정보)
$("#modal").addEventListener("click", (e) => { if (e.target.id === "modal" && !$("#modal").dataset.lock) $("#modal").classList.remove("show"); });
function drawingValues(key, m) {
  if (!m) return [];
  if (key === "mkind") return [KIND_KO[m.k]].filter(Boolean);
  if (key === "mname") return m.n ? [m.n] : [];
  if (key === "mcode" || key === "mnum") { const mm = /^([A-Za-z]*)\s*(.*)$/.exec(m.n || ""); return mm && mm[key === "mcode" ? 1 : 2] ? [key === "mcode" ? mm[1].toUpperCase() : mm[2]] : []; }
  if (key === "name") return m.n ? [`${KIND_KO[m.k]} ${m.n}`, m.n, KIND_KO[m.k]] : [KIND_KO[m.k]];
  if (key === "size_b") return [String(m.k === "c" ? m.b : m.w)];
  if (key === "size_h") return m.k === "c" ? [String(m.h)] : (m.d ? [String(m.d)] : []);
  if (key === "length" && m.k !== "c") return [...new Set([fmtNum(m.L / 1000), fmtNum(m.ln / 1000)])];
  return [];
}
function recentValues(key, field, purpose) {
  const out = [];
  for (const r of [...S.recs].sort((a, b) => (b.updated || "").localeCompare(a.updated || ""))) {
    if (purpose && r.purpose !== purpose) continue;
    const v = field ? (r.fields || {})[key] : r[key];
    if (v !== "" && v != null && !out.includes(String(v))) out.push(String(v));
    if (out.length >= 10) break;
  }
  return out;
}
function pick(key, opts = {}) {
  if (!beginEdit()) return;
  const e = S.edit, m = S.sheet.byId.get(e.member);
  const field = !!opts.field, pkey = field ? `${e.purpose}.${key}` : key;
  let title = FIELD_LABEL[key] || key, unit = opts.unit ?? FIELD_UNIT[key] ?? "";
  if (field) for (const [k, lab, u] of (S.purposes[e.purpose] || {}).fields || []) if (k === key) { title = lab; unit = u; }
  if (opts.title) title = opts.title;
  const n3 = nameParts3(e);
  const cur = String((key === "mkind" ? n3[0] : key === "mcode" ? n3[1] : key === "mnum" ? n3[2] : key === "mname" ? nameParts(e)[1] : field ? (e.fields || {})[key] : e[key]) ?? "");
  const groups = [];
  const ski = e.skm && window.SK ? SK.memberInfo(SK.get(e.skm)) : null;
  const skn = ski ? (/^([A-Za-z]*)\s*(.*)$/.exec(ski.name || "") || ["", "", ""]) : null;
  const dv = ski ? ({ name: [ski.label, ski.name].filter(Boolean), mkind: [ski.ko], mname: [ski.name].filter(Boolean), mcode: [skn[1].toUpperCase()].filter(Boolean), mnum: [skn[2]].filter(Boolean),
    size_b: [ski.b].filter(Boolean), size_h: [ski.h].filter(Boolean) }[key] || []) : drawingValues(key, m);
  if (dv.length) groups.push([ski ? "스케치 부재" : "도면값", dv, false]);
  let mnumDone = null;
  if (key === "mnum") {                            // 일람표에 없는 번호 · 다음 번호 | 기본 목록(일람표 번호) · 검측 완료 번호
    const code = n3[1], recs = S.recs.filter((r) => r.uid !== e.uid && (S.purposes[r.purpose] || {}).size && nameParts3(r)[1] === code && nameParts3(r)[2] !== "");
    const used = new Set(recs.map((r) => +String(nameParts3(r)[2]).replace(/[^\d].*$/, "")).filter((v) => v > 0));
    const sch = window.SVW ? SVW.entries().map((x) => SVW.codeNum(x)).filter(([c]) => c && c === code).map(([, n]) => n) : [];
    const schN = [...new Set(sch)].sort((a, b) => a.localeCompare(b, "ko", { numeric: true }));
    if (schN.length) {                             // 일람표에 없는 새 부재: 일람표 끝 번호의 다음 백 단위부터 (예: 1~38 → 101)
      const mx = Math.max(0, ...schN.map((v) => parseInt(v) || 0)), base = Math.floor(mx / 100) * 100 + 101;
      let nn = base; while (used.has(nn) || schN.includes(String(nn))) nn++;
      groups.push(["일람표에 없는 번호", [String(nn)], false, "half"]);
    }
    const nx = Math.max(0, ...[...used].filter((v) => !schN.length || v < 100)) + 1;
    groups.push([`${code || ""} 다음 번호`, [String(nx)], false, "half"]);
    if (schN.length) opts.choices = schN;          // 기본 목록 = 일람표에 있는 번호
    mnumDone = [...new Set(recs.map((r) => String(nameParts3(r)[2])))].sort((a, b) => a.localeCompare(b, "ko", { numeric: true }));
  }
  if (key === "no") {
    const used = new Set(S.recs.filter((r) => r.uid !== e.uid).map((r) => +r.no)), nx = Math.max(0, ...used) + 1;
    groups.push(["다음 번호", [String(nx)], false]);
    const gaps = []; for (let i = 1; i < nx && gaps.length < 15; i++) if (!used.has(i)) gaps.push(String(i));
    if (gaps.length) groups.push(["빈 번호", gaps, false]);
  } else {
    const rv = key === "mnum" ? [] : recentValues(key, field, field ? e.purpose : null); if (rv.length) groups.push(["최근 입력", rv, false]);
    const base = opts.choices || (key === "name" ? NAME_KINDS : PICK_DEFAULT[key] || []);
    if (base.length) groups.push([key === "mnum" && window.SVW && SVW.entries().length ? "기본 목록 (일람표)" : "기본 목록", base.filter(Boolean).map(String), false, mnumDone ? "half" : ""]);
    if (mnumDone) groups.push(["검측 완료 번호", mnumDone, false, "half done"]);
    if (key !== "purpose") groups.push(["내 목록", [...(S.picklists[pkey] || [])], true]);
  }
  let manage = false;
  const close = sheet((b) => {
    const render = () => {
      b.innerHTML = "";
      const head = el("div", { style: "display:flex;align-items:center;gap:8px" }, el("h3", { style: "flex:1" }, title + (unit ? ` (${unit})` : "")));
      if (key !== "purpose" && key !== "no") head.append(el("button", { class: "b gray", onclick: () => { manage = !manage; render(); } }, manage ? "정리 끝" : "목록 정리"));
      b.append(head);
      let pair = null;
      for (const [gt, vals, mine, half] of groups) {
        if (!vals.length && !half) continue;
        const host = half ? (pair && pair.childElementCount < 2 ? pair : (pair = el("div", { class: "grp-pair" }), b.append(pair), pair)) : b;
        if (!half) pair = null;
        const box = half ? el("div", { class: "grp-half" + (/done/.test(half) ? " done" : "") }) : host;
        if (half) host.append(box);
        box.append(el("div", { class: "grp" }, gt));
        if (!vals.length) { box.append(el("div", { class: "small" }, "-")); continue; }
        const g = el("div", { class: "grid" });
        for (const v of vals) {
          if (manage && mine) g.append(el("button", { class: "opt rm", onclick: () => { vals.splice(vals.indexOf(v), 1); S.picklists[pkey] = vals.slice(); saveMeta("picklists", JSON.stringify(S.picklists)); render(); } }, "✕ " + v));
          else g.append(el("button", { class: "opt" + (v === cur ? " on" : "") + (mnumDone && mnumDone.includes(v) ? " was" : ""), onclick: () => { if (v === "직접입력") { const i = b.querySelector("input"); i.value = ""; i.placeholder = "명칭을 적고 확인"; i.focus(); return; } done(v); } }, v));
        }
        box.append(g);
      }
      const inp = el("input", { type: key === "no" ? "number" : "text", value: cur, inputmode: ["no", "size_b", "size_h", "length"].includes(key) || /mm|m|MPa/.test(unit) ? "decimal" : "text" });
      inp.addEventListener("keydown", (ev) => { if (ev.key === "Enter") done(inp.value.trim()); });
      const row = el("div", { class: "inrow" }, inp, el("button", { class: "b edit", onclick: () => done(inp.value.trim()) }, "확인"));
      if (key !== "purpose" && key !== "no") row.append(el("button", { class: "b gray", onclick: () => { const v = inp.value.trim(); if (!v) return;
        const mine = groups.find((g) => g[2]); if (!mine[1].includes(v)) mine[1].push(v); S.picklists[pkey] = mine[1].slice(); saveMeta("picklists", JSON.stringify(S.picklists)); render(); } }, "목록에 추가"));
      row.append(el("button", { class: "b gray", onclick: () => done("") }, "지우기"));
      if (inp.type === "text") row.insertBefore(penBtn(inp), row.children[1]);       // ✍ 펜글씨 → 글자
      b.append(row);
    };
    render();
  });
  function done(v) {
    if (key === "no") { if (!/^\d+$/.test(v)) return; v = +v; }
    if (key === "mkind" || key === "mcode" || key === "mnum") {
      let [k0, c0, n0] = nameParts3(e);
      if (key === "mkind") { if (!c0 || c0 === KIND_CODE[k0]) c0 = KIND_CODE[v] || c0; k0 = v; }
      if (key === "mcode") c0 = String(v).toUpperCase().replace(/[^A-Z]/g, "");
      if (key === "mnum") n0 = String(v).trim();
      setNameParts(e, k0, c0, n0);
    } else if (key === "mname") { const [k0] = nameParts(e); const m = /^([A-Za-z]*)\s*(.*)$/.exec(v) || ["", "", v]; setNameParts(e, k0, m[1].toUpperCase(), m[2]); }
    else if (field) { e.fields = e.fields || {}; e.fields[key] = v; } else e[key] = v;
    if (field && key === "mw" && MW_BRICK[v] && (!e.size_b || Object.values(MW_BRICK).includes(String(e.size_b)))) e.size_b = MW_BRICK[v];   // (v2.79) 0.5B → 두께 90
    if (field && key === "ctype" && CRACK_BY[v] && !e.label) e.label = crackNew();      // (v2.78) 번호는 숫자 — 종류를 바꿔도 그대로
    close(); renderForm(); draw();
    if (key === "size_b" && (S.purposes[e.purpose] || {}).size && !e.size_h && !memSizeKind(e)) setTimeout(() => pick("size_h"), 80);
  }
}

function rebarLayout(k) {
  if (k === "c") return [["주근", "띠철근", "주근배치"], ["단부", "중앙"]];
  if (k === "w") return [["배근"], ["수직근", "수평근"]];
  if (k === "s") return [["단변상부근", "단변하부근", "장변상부근", "장변하부근"], ["단부", "중앙"]];      // (v2.105) 슬래브
  return [["상부근", "상부근2", "하부근2", "하부근", "스터럽"], ["I단", "중앙", "J단"]];      // 하부 1단이 맨 아래 (단면 모양대로)
}
function parseBar(s) {
  const m = String(s || "").replace(/\s/g, "").toUpperCase().match(/^(?:(\d+)-)?([A-Z]*)(\d+)(?:@(\d+))?$/);
  if (!m) return { n: null, pre: "HD", d: null, sp: null };
  return { n: m[1] ? +m[1] : null, pre: m[2] || "D", d: +m[3], sp: m[4] ? +m[4] : null };
}
const fmtBar = (n, pre, d, sp) => (d ? `${n ? n + "-" : ""}${pre}${d}${sp ? "@" + sp : ""}` : "");
function rebarGrid(opts) {
  // opts 없음 = 지금 기록(S.edit)의 철근 · opts = {title, kind:'b'|'c'|'w', rebar, ok, size:{b,h}, onDone(rebar, ok, size), overlay:true}
  //   (일람표 캡쳐본 '인식 › 수정' 도 같은 철근 입력 — 상부/하부 1·2단 · I단·중앙·J단 · 기둥 주근·대근)
  let e = null, kind, title, val, ok, done, size = null;
  if (!opts) {
    if (!beginEdit()) return;
    e = S.edit; kind = memberKind(e, S.sheet.byId.get(e.member)); title = `철근 — #${e.no} ${e.name || ""}`;
    val = Object.assign({}, e.rebar || {}); ok = Object.assign({}, e.rebar_ok || {});      // ok = 확인한 칸 (초록)
    done = (rb, okk) => { e.rebar = rb; e.rebar_ok = okk; if (!Object.keys(e.rebar_ok).length) delete e.rebar_ok; renderForm(); };
  } else {
    kind = opts.kind || "b"; title = opts.title || "철근"; val = Object.assign({}, opts.rebar || {}); ok = Object.assign({}, opts.ok || {});
    size = opts.size ? Object.assign({}, opts.size) : null; done = opts.onDone || (() => {});
  }
  const [rows, cols] = rebarLayout(kind);
  const body = (b, close) => {
    const render = () => {
      b.innerHTML = ""; b.append(el("h3", {}, title));
      if (size) {                                  // 크기 (B × H) — 벽은 두께
        const ib = el("input", { type: "number", class: "sk-num", value: size.b || "", placeholder: kind === "w" ? "두께" : "B" });
        const ih = el("input", { type: "number", class: "sk-num", value: size.h || "", placeholder: "H" });
        ib.oninput = () => { size.b = +ib.value || null; }; ih.oninput = () => { size.h = +ih.value || null; };
        b.append(el("div", { class: "sk-numrow" }, el("span", { class: "sk-lab" }, kind === "w" ? "두께" : "크기"), ib, kind === "w" ? "" : el("span", {}, "×"), kind === "w" ? "" : ih, el("small", {}, "mm")));
      }
      const g = el("div", { class: "rb-grid", style: `grid-template-columns: 56px repeat(${cols.length}, 1fr)` });
      g.append(el("div"));
      const slab = kind === "s", CN = { 중앙: slab || rows.includes("주근") ? "중앙부" : "중앙" };
      for (const c of cols) g.append(el("div", { class: "h" }, CN[c] || c));
      for (const r of rows) {
        if (slab && r.endsWith("상부근")) g.append(el("div", { class: "rb-dir" }, `${r.slice(0, 2)} 방향`));
        g.append(el("div", { class: "r" }, slab ? r.slice(2) : ({ 상부근: "상부 1단", 상부근2: "상부 2단", 하부근: "하부 1단", 하부근2: "하부 2단", 주근배치: "배치" })[r] || r));
        for (const c of cols) { const kk = `${r}|${c}`;
          g.append(el("button", { class: ok[kk] ? "ok" : "", onclick: () => (r === "주근배치" ? layoutPick : barPick)(`${r === "주근배치" ? "배치" : slab ? `${r.slice(0, 2)} ${r.slice(2)}` : r} · ${CN[c] || c}`, val[kk], slab || /스터럽|띠철근|배근/.test(r) ? "spacing" : "count",
            (v) => { val[kk] = v; if (v) ok[kk] = 1; else delete ok[kk]; render(); }, () => { delete ok[kk]; render(); }) }, val[kk] || "선택")); }
      }
      b.append(g);
      const oldK = slab ? Object.keys(val).filter((k2) => val[k2] && !rows.includes(k2.split("|")[0])) : [];      // 예전에 보 배근 칸에 적은 슬래브
      if (oldK.length) b.append(el("div", { class: "load-box" }, el("b", {}, "예전에 보 배근 칸에 적은 값"), el("span", {}, oldK.map((k2) => `${k2.replace("|", " ")} ${val[k2]}`).join(" · ")),
        el("small", {}, "위 칸에 옮겨 적은 뒤 지우세요"), el("button", { class: "b gray", onclick: () => { for (const k2 of oldK) { delete val[k2]; delete ok[k2]; } render(); } }, "예전 값 지우기")));
      b.append(el("div", { class: "btns" },
        el("button", { class: "b gray", onclick: () => {
          const a0 = cols[0], z = cols[cols.length - 1]; for (const r of rows.concat(["주근배치"])) { const v = val[`${r}|${a0}`]; if (v) val[`${r}|${z}`] = v; } render(); } }, `${cols[0]} → ${CN[cols[cols.length - 1]] || cols[cols.length - 1]} 복사`),
        el("div", { class: "sp" }), el("button", { class: "b gray", onclick: () => close() }, "취소"),
        el("button", { class: "b ok", onclick: () => { const rb = Object.fromEntries(Object.entries(val).filter(([, v]) => v));
          const okk = Object.fromEntries(Object.entries(ok).filter(([k2, v]) => v && (k2 in val)));
          close(); done(rb, okk, size); } }, "확인")));
      b.append(el("p", { class: "small" }, "칸을 눌러 [확인] = 확인한 배근(초록, 바꾸지 않아도) · 다시 눌러 [취소] = 초록 해제"));
    };
    render();
  };
  if (opts && opts.overlay) overlay(body);
  else { const close = sheet((b) => body(b, () => close())); }
}
function memberKind(e, m) {        // 철근 입력 모양: 기둥 c · 벽 w · 슬래브 s · 그 밖 보
  if (/^(슬래브|바닥)/.test(nameParts(e)[0] || "")) return "s";      // (v2.105) 부재명 종류가 슬래브면 가까운 보 · 벽보다 먼저
  if (m) return m.k;
  const sk = e.skm && window.SK ? SK.get(e.skm) : null;
  if (sk) return sk.kind === "column" ? "c" : sk.kind === "wall" ? "w" : "b";
  const k = nameParts(e)[0];
  return k === "기둥" ? "c" : /벽/.test(k) ? "w" : "b";
}
function layoutPick(title, cur, _mode, cb, onCancel) {     // 기둥 주근 배치 (예: 4×4, 3×5)
  overlay((b, close) => {
    const inp = el("input", { type: "text", class: "sk-input", value: cur || "", placeholder: "예: 4×4" });
    b.append(el("h3", {}, title), inp, el("div", { class: "sk-chips" }, ["2×2", "2×3", "3×3", "3×4", "4×4", "4×5", "5×5", "6×6"].map((c) => el("button", { onclick: () => { close(); cb(c); } }, c))),
      el("div", { class: "btns" }, el("button", { class: "b gray", onclick: () => { close(); cb(""); } }, "지우기"), el("span", { class: "sp" }), el("button", { class: "b gray", onclick: () => { close(); if (onCancel) onCancel(); } }, "취소"),
        el("button", { class: "b ok", onclick: () => { close(); cb(inp.value.trim().replace(/[xX*]/g, "×")); } }, "확인")));
  });
}
function barPick(title, cur, mode, cb, onCancel) {
  const p = parseBar(cur);
  let n = p.n || (mode === "count" ? 4 : 0), pre = BAR_PREFIX.includes(p.pre) ? p.pre : "HD", d = p.d || (mode === "count" ? 22 : 10), sp = p.sp || (mode === "count" ? 0 : 200);
  const host = el("div", { class: "modal show", style: "z-index:45" }), box = el("div", { class: "sheet" }); host.append(box); document.body.append(host);
  const close = () => host.remove();
  host.addEventListener("click", (ev) => { if (ev.target === host) close(); });
  const value = () => fmtBar(mode === "count" ? n : null, pre, d, mode === "spacing" ? sp : null);
  const render = () => {
    box.innerHTML = ""; box.append(el("h3", {}, title), el("div", { class: "preview" }, value() || "-"));
    const grp = (lab, arr, cur, fmt, set) => { box.append(el("div", { class: "grp" }, lab)); const g = el("div", { class: "grid" });
      for (const v of arr) g.append(el("button", { class: "opt" + (v === cur ? " on" : ""), onclick: () => { set(v); render(); } }, fmt(v))); box.append(g); };
    if (mode === "count") grp("개수", BAR_COUNT, n, (v) => v + "개", (v) => (n = v));
    grp("규격", BAR_PREFIX, pre, String, (v) => (pre = v));
    grp("직경", BAR_DIA, d, (v) => "D" + v, (v) => (d = v));
    if (mode === "spacing") grp("간격", BAR_SPACING, sp, (v) => "@" + v, (v) => (sp = v));
    box.append(el("div", { class: "btns" }, el("button", { class: "b gray", onclick: () => { cb(""); close(); } }, "지우기"), el("div", { class: "sp" }),
      el("button", { class: "b gray", onclick: () => { close(); if (onCancel) onCancel(); } }, "취소"), el("button", { class: "b ok", onclick: () => { cb(value()); close(); } }, "확인")));
  };
  render();
}
function memoSheet() {
  if (!beginEdit()) return;
  const e = S.edit;
  const close = sheet((b) => { const t = el("textarea", {}); t.value = e.memo || "";
    b.append(el("h3", {}, `추가사항 — #${e.no}`), t, el("div", { class: "btns" }, el("div", { class: "sp" }),
      el("button", { class: "b gray", onclick: () => close() }, "취소"), el("button", { class: "b ok", onclick: () => { e.memo = t.value.trim(); close(); renderForm(); } }, "확인")));
    setTimeout(() => t.focus(), 50); });
}
function showPhoto(u) { sheet((b) => b.append(el("img", { src: u, style: "width:100%;border-radius:8px" }), el("button", { class: "bigbtn ghost", onclick: () => $("#modal").classList.remove("show") }, "닫기"))); }

// ======================================================================= list / filters / purposes
function buildPurposeSeg() {
  const seg = $("#purposeSeg"); seg.innerHTML = "";
  for (const p of Object.keys(S.purposes)) seg.append(el("button", { class: p === S.purpose ? "on" : "", style: p === S.purpose ? `background:${purposeColor(p)}` : "",
    onclick: () => { S.purpose = p; S.polyDraft = null; if (S.mode === "span" && !(S.purposes[p] || {}).size) setMode("point"); buildPurposeSeg(); draw(); } }, p));
  buildPointOpts();
}
// 용도별 보조 버튼: 부재검측 = 구간 / 균열검토 = ＋추가 / 하중조사 = 사각형·다각형(+완료)
function buildPointOpts() {
  const box = $("#pointOpts"); if (!box) return; box.innerHTML = "";
  if (S.mode === "sketch" || !S.db) { box.classList.add("hidden"); return; }
  if (S.leadAct && window.PO) PO.clearOp();
  if (S.leadAct && S.leadAct.kind === "mcopy") {
    const n = multiCount(S.leadAct);
    box.append(el("span", { class: "po-lab" }, `⧉⧉ 다중복사 ${listNo(S.leadAct.rec)} — ${n ? `${n}곳 복사함` : "놓을 곳을 차례로 누르세요"}`), el("button", { class: "go", onclick: multiDone }, "✔ 완료"));
  } else if (S.leadAct) {
    box.append(el("span", { class: "po-lab" }, `${({ move: "✥ 이동", copy: "⧉ 복사", bubble: "↗ 지시선" })[S.leadAct.kind]} ${listNo(S.leadAct.rec)} — ${S.leadAct.kind === "bubble" ? "번호 놓을 곳을" : "위치를"} 누르세요`),
      el("button", { onclick: () => { S.leadAct = null; hint(""); buildPointOpts(); draw(); } }, "✕ 취소"));
  } else if (S.areaPending) {
    const sh = areaShape();
    box.append(el("span", { class: "po-lab" }, S.mode === "load" ? "하중조사 — 영역 그리기" : `${S.areaPending.purpose} 영역`),
      el("button", { class: sh === "rect" ? "on" : "", onclick: () => setAreaShape("rect") }, "▭ 사각형"),
      el("button", { class: sh === "poly" ? "on" : "", onclick: () => setAreaShape("poly") }, "⬠ 다각형"));
    if (sh === "poly" && S.polyDraft && S.polyDraft.length) box.append(
      el("button", { class: "go", onclick: polyFinish }, "✔ 완료"),
      el("button", { onclick: () => { S.polyDraft.pop(); if (!S.polyDraft.length) S.polyDraft = null; buildPointOpts(); draw(); } }, "↶"));
    if (S.mode !== "load") box.append(el("button", { onclick: () => { S.areaPending = null; S.polyDraft = null; hint(""); buildPointOpts(); draw(); } }, "✕ 취소"));
  } else {
    if (S.mode === "tilt" && window.TLS) TLS.opts(box);
    // (v2.70) '↔ 구간' 버튼은 뺌 — 검측점/스케치 옆이 복잡해서. 구간 검측은 그대로 (S.mode === "span" 은 다른 곳에서만)
    if (S.mode === "span") box.append(el("button", { class: "on", onclick: () => setMode("point") }, "↔ 구간 끝"));
    if (S.mode === "point" && S.sheet) for (const p of PRE_SURVEYS) if (S.purposes[p]) { const on = S.preSurvey === p;
      box.append(el("button", { class: "pre" + (on ? " on" : ""), "aria-pressed": String(on), style: `--c:${purposeColor(p)}`, onclick: () => setPreSurvey(p) }, p)); }
  }
  box.classList.toggle("pres", !!box.querySelector(".pre"));
  box.classList.toggle("hidden", !box.children.length);
}
function setMode(m) {
  const was = S.mode; if (window.TLS && was === "tilt") TLS.leave();
  S.mode = m; S.spanStart = null; S.polyDraft = null; S.placing = null; hint(""); if (m !== "point" && m !== "view") S.preSurvey = null;
  if (m === "span" || (was === "load" && m !== "load")) S.areaPending = null;
  if (m === "load") {                               // (v2.73) 하중조사 = 위 버튼: 끌어서 영역 → 번호는 영역 위 (하중조사 번호는 따로)
    S.leadAct = null; S.purpose = loadPurpose(); S.areaPending = { purpose: S.purpose };
    hint(areaShape() === "poly" ? "하중조사: 꼭짓점을 차례로 누르고 ✔ 완료" : "하중조사: 끌어서 영역(사각형)을 그리세요"); setTimeout(() => hint(""), 2400);
  }
  if (m === "dev") {                                // (v2.75) 전개도 = 끌어서 구간 → A, B …
    S.leadAct = null; S.areaPending = null;
    if (window.DV && DV.isDev(S.sheet)) toast("지금은 전개도 안입니다 — 평면도로 돌아가서 구간을 그리세요", 2600);
    else { hint("전개도: 도면에서 전개할 구간을 끌어서 그리세요 (그리는 방향의 오른편에 삼각형)"); setTimeout(() => hint(""), 2600); }
  }
  if (m === "tilt" && window.TLS) TLS.enter();
  const top = m === "tilt" ? "tilt" : m === "sketch" ? "sketch" : m === "load" ? "load" : m === "dev" ? "dev" : "point";
  for (const b of $("#modeSeg").children) b.classList.toggle("on", b.dataset.mode === top);
  document.body.classList.toggle("sketching", m === "sketch");
  $("#purposeSeg").classList.add("hidden"); $("#filters").classList.toggle("hidden", m === "sketch");   // 용도는 검측점을 놓은 뒤 고름
  if (m === "sketch") { S.leadAct = null; S.areaPending = null; }
  S.listTab = m === "dev" ? "dev" : null; paintListTabs();
  if (window.SK) SK.mode(m === "sketch");
  if (window.PO) PO.mode();
  if (m === "span") { hint("구간: 보·거더·벽 위 시작점과 끝점을 누르세요"); setTimeout(() => hint(""), 2000); }
  buildPointOpts(); renderList(); draw();
}
function buildFilters() {
  const f = $("#filters"); f.innerHTML = "";
  for (const p of ["전체", ...Object.keys(S.purposes)]) f.append(el("button", { style: `background:${p === S.filter ? (p === "전체" ? "#475569" : purposeColor(p)) : "#3E5580"}`,
    onclick: () => { S.filter = p; buildFilters(); renderList(); } }, p));
}
function listColumns() {
  const P = S.purposes[S.filter];
  if (P && P.size) return [["no", "번호"], ["name", "부재명"], ["memc", "내용"], ["chk", "검측"]];   // 부재검측: 번호·부재명·내용·검측 유무
  if (!$("#list").classList.contains("dock-bottom")) return [["label", "번호"], ["name", "부재명"], ["summary", "내용"]];
  if (!P) return [["no", "번호"], ["purpose", "용도"], ["name", "부재명"], ["summary", "내용"], ["inspector", "검토자"], ["ph", "사진"]];
  if (P.crack) return [["label", "번호"], ["f:cmem", "부재"], ["summary", "내용"], ["count", "개수"], ["inspector", "검토자"], ["ph", "사진"], ["add", ""]];
  const c = [["no", "번호"], ["name", P.area ? "구역" : "부재명"]];
  if (P.area) c.push(["areaM2", "면적(m²)"]);
  if (P.size) c.push(["size", "치수"]); if (P.length) c.push(["length", "길이(m)"]); if (P.rebar) c.push(["rebar", "철근"]); if (P.exist) c.push(["exist", "부재유무"]);
  for (const [k, lab, unit] of P.fields || []) c.push(["f:" + k, lab + (unit ? `(${unit})` : "")]);
  if (P.area) c.push(["dl", "마감+천장 DL(kN/m²)"], ["ll", "활하중 LL(kN/m²)"]);
  c.push(["inspector", "검토자"], ["ph", "사진"]); return c;
}
function rebarText(r) { const rb = r.rebar || {}; const cols = ["I단", "단부", "중앙", "J단", "수직근", "수평근"].filter((c) => Object.keys(rb).some((k) => k.endsWith("|" + c)));
  return cols.map((c) => `[${c}] ` + Object.entries(rb).filter(([k, v]) => k.endsWith("|" + c) && v).map(([k, v]) => (k.startsWith("주근배치") ? "배치" : /^[단장]변/.test(k) ? k.slice(0, 1) + k.slice(2, 3) : k.split("|")[0].endsWith("2") ? k[0] + "2" : k[0]) + ":" + v).join(" ")).join(" "); }
function listValue(r, k) {
  if (k === "no") return r.label && !r.copyOf ? r.label : listNo(r);
  if (k === "count") return r.label ? `${crackCount(r.label, r.owner, prevKey(r))}곳` : "";
  if (k === "ctm") { const fl = r.fields || {}; return [fl.cmem, fl.ctype].filter(Boolean).join(" "); }
  if (k === "memc") return r.sketchOnly ? "" : `치수 ${r.size_b || r.size_h ? "유" : "무"} · 철근 ${Object.values(r.rebar || {}).some(Boolean) ? "유" : "무"}`;
  if (k === "chk") return r.sketchOnly ? "검측 안됨" : "검측";
  if (k === "label") return r.label || r.no; if (k === "csize") return crackSize(r.fields); if (k === "placed") return isPlaced(r) ? "배치" : "📍미배치";
  if (k === "summary") return shortSum(r); if (k === "ph") return (r.photos || []).length || "";
  if (k === "size") return memSizeTxt(r); if (k === "rebar") return rebarText(r);
  if (k === "areaM2") return r.area ? areaOf(r).toFixed(1) : "";
  if (k === "dl" || k === "ll") { if (!r.area) return ""; const L = loadCalc(r.fields || {}); const v = k === "dl" ? L.dl : L.ll; return v == null ? "" : (+v).toFixed(2); }
  if (k.startsWith("f:")) return (r.fields || {})[k.slice(2)] || ""; return r[k] ?? "";
}
// ---- 위 도면 버튼 이름: '구조평면도 – 1F' (도면 종류 – 층)
const SHEET_TYPES = ["구조평면도", "건축평면도", "일람표", "구조도면", "건축도면", "입면도", "단면도", "평면도"];
function sheetLabel(name) {
  const n = String(name || "").trim(); if (!n) return "도면";
  const t = SHEET_TYPES.find((x) => n.includes(x));
  if (!t) return n;
  const rest = n.replace(t, "").replace(/[\s·\-–_]+/g, " ").trim();
  return rest ? `${t} – ${rest}` : t;
}
// ---- 목록 탭: 조사목록 · 스케치목록 · 일람표 (기본 = 지금 모드에 맞춰)
function listTab() { return S.listTab || (S.mode === "sketch" ? "sk" : "rec"); }
function paintListTabs() {
  const box = $("#listTabs"); if (!box) return;
  for (const b of box.children) b.classList.toggle("on", b.dataset.t === listTab());
  const t = listTab();
  $("#listTitle").textContent = t === "sk" ? "스케치 목록" : t === "sched" ? "일람표" : t === "prev" ? "전차비교" : t === "dev" ? "전개도" : "조사 목록";
  $("#filters").classList.toggle("hidden", t !== "rec" || S.mode === "sketch");
  const pb = box.querySelector('[data-t="prev"]'); if (pb) pb.classList.toggle("hidden", !(window.PV && PV.has()));
}
function setListTab(t) { S.listTab = t; S.rowMenu = null; paintListTabs(); renderList(); }
const SCHED_KIND = { column: "기둥", girder: "거더", beam: "보", wall: "벽", masonry: "벽", slab: "슬래브", footing: "기초" };
function schedRebar(e) {
  const out = [];
  for (const p of e.pos || []) {
    const v = e.kind === "column" ? [p.main, p.hoop] : [p.top && "상 " + p.top, p.bot && "하 " + p.bot, p.stir];
    const t = v.filter(Boolean).join(" · "); if (t) out.push((p.pos ? `[${p.pos}] ` : "") + t);
  }
  return out.join("  ");
}
function renderSchedList() {
  const list = S.sched || [];
  $("#listBody").classList.remove("memtbl", "hide-chk");
  const kinds = ["전체", ...new Set(list.map((e) => SCHED_KIND[e.kind] || e.kind).filter(Boolean))];
  S.schedKind = kinds.includes(S.schedKind) ? S.schedKind : "전체";
  const rows = list.filter((e) => S.schedKind === "전체" || (SCHED_KIND[e.kind] || e.kind) === S.schedKind);
  $("#listCount").textContent = `${rows.length}개`;
  $("#lt-h").innerHTML = "";
  $("#lt-h").append(el("tr", {}, el("th", { colspan: "4" }, el("div", { class: "sched-kinds" }, kinds.map((k) =>
    el("button", { class: k === S.schedKind ? "on" : "", onclick: () => { S.schedKind = k; renderSchedList(); } }, k))))),
    el("tr", {}, ["부호", "종류", "크기", "배근"].map((t) => el("th", {}, t))));
  const tb = $("#lt-b"); tb.innerHTML = "";
  if (!list.length) { tb.append(el("tr", {}, el("td", { colspan: "4", class: "empty" },
    "PC 에서 일람표를 가져온 뒤(일람표 분석) 현장조사 파일을 다시 내보내면 여기에 나옵니다 — 도면 부재 단면도 같이 나옵니다"))); return; }
  for (const e of rows) {
    const sz = e.b ? `${e.b}${e.h ? "×" + e.h : ""}` : "";
    const tr = el("tr", { class: e.src === "section" ? "sub" : "" },
      el("td", {}, e.code || e.name || ""), el("td", {}, (SCHED_KIND[e.kind] || e.kind || "") + (e.src === "section" ? " (도면)" : "")),
      el("td", {}, sz), el("td", { class: "small" }, schedRebar(e)));
    tr.addEventListener("click", () => useSched(e));
    tb.append(tr);
  }
}
function useSched(e) {
  if (S.edit) {                                     // 검측 기록을 고치는 중 → 부재명 + 설계값(일람표) 연결
    if (guardEdit()) {
      S.edit.name = S.edit.name || e.name || e.code || ""; if (!S.edit.name) S.edit.name = e.name;
      S.edit.design = { code: e.code || e.name, kind: e.kind, b: e.b, h: e.h, pos: e.pos || [] };
      const filled = window.SVW && SVW.prefillRebar ? SVW.prefillRebar(S.edit, e) : 0;      // 일람표 배근이 있으면 철근 칸도 미리 채움
      renderForm(); toast(`설계값 연결: ${e.code || e.name} ${e.b ? e.b + (e.h ? "×" + e.h : "") : ""}${filled ? ` · 배근 ${filled}칸` : ""} — 저장하면 기록에 남음`);
    }
    return;
  }
  if (window.SK && SK.useSection) { SK.useSection(e); if (S.mode !== "sketch") toast("스케치 모드에서 부재를 그리면 이 단면으로 그려집니다"); }
}
function renderList() {
  paintListTabs();
  if (listTab() === "prev" && window.PV) { PV.render(); return; }
  if (listTab() === "dev" && window.DV) { DV.render(); return; }      // (v2.75) 전개도 목록 — devview.js      // 전차비교 (전차보고서 손상 · 외관사진) — prev.js
  if (window.TR) { TR.render(listTab()); return; }          // 부재 SECTION 목록 (조사·스케치·일람표 공통) — tree.js
  if (listTab() === "sched") { renderSchedList(); return; }
  if (listTab() === "sk" && window.SK) { SK.renderList(); return; }
  if ((S.purposes[S.filter] || {}).crack) { renderCrackList(); return; }
  $("#listBody").classList.remove("memtbl", "hide-chk");
  if ((S.purposes[S.filter] || {}).size) { renderMemList(); return; }
  const recs = S.recs.filter((r) => (S.filter === "전체" || r.purpose === S.filter) && ownerVisible(r)).sort((a, b) => (isPlaced(a) - isPlaced(b)) || a.no - b.no);
  $("#listCount").textContent = `${recs.length}건`;
  const cols = listColumns();
  $("#lt-h").innerHTML = ""; $("#lt-h").append(el("tr", {}, cols.map(([, t]) => el("th", {}, t))));
  const tb = $("#lt-b"); tb.innerHTML = "";
  const cur = S.edit || S.sel;
  const rowOf = (r, sub) => {
    const tr = el("tr", { class: (sub ? "sub" : "") + (cur && cur.uid === r.uid ? " sel" : "") + (isPlaced(r) ? "" : " unplaced") + (isMine(r) ? "" : " others") },
      cols.map(([k]) => el("td", {}, k === "chk" ? el("span", { class: "chk-ok" }, "검측") : k === "no" && sub && r.label ? r.label : String(listValue(r, k)))));
    rowGestures(tr, () => (isPlaced(r) || !isMine(r) ? showRec(r.uid) : startPlacing(r)), () => { showRec(r.uid, true); S.rowMenu = r.uid; renderList(); });
    tb.append(tr);
    if (cur && cur.uid === r.uid && !S.edit) tb.append(detailRow(r, cols.length));
    if (S.rowMenu === r.uid) tb.append(rowMenuRow(r, cols.length));
  };
  if (S.filter === "전체" && recs.length) {        // 전체: 용도별(부재검측·균열검토 …) 묶음 — 누르면 하위 목록
    S.allOpen = S.allOpen || new Set();
    if (cur && S.allOpenAuto !== cur.uid) { S.allOpen.add(cur.purpose); S.allOpenAuto = cur.uid; }
    const order = [...Object.keys(S.purposes), ...new Set(recs.map((r) => r.purpose))].filter((v, i, a) => a.indexOf(v) === i);
    for (const pu of order) {
      const its = recs.filter((r) => r.purpose === pu); if (!its.length) continue;
      const open = S.allOpen.has(pu), P = S.purposes[pu] || {};
      const nUn = its.filter((r) => !isPlaced(r)).length;
      const extra = P.crack ? `${new Set(its.map((r) => r.label || r.uid)).size}종 · ${its.filter(isPlaced).length}곳` : `${its.length}건`;
      const hr = el("tr", { class: "kgrp" + (open ? " open" : "") }, el("td", { colspan: String(cols.length) },
        `${open ? "▾" : "▸"} ${pu}`, el("small", {}, extra + (nUn ? ` · 미배치 ${nUn}` : ""))));
      hr.addEventListener("click", () => { if (open) S.allOpen.delete(pu); else S.allOpen.add(pu); S.rowMenu = null; renderList(); });
      tb.append(hr);
      if (open) its.forEach((r) => rowOf(r, true));
    }
  } else for (const r of recs) rowOf(r);
  const PF = S.purposes[S.filter] || {};
  $("#listBody").classList.toggle("memtbl", !!PF.size);
  if (PF.size && window.SK && SK.memberInfo) {      // 스케치로 그린 부재 중 아직 검측하지 않은 것 → '검측 안됨'
    const done = new Set(S.recs.filter((r) => r.skm).map((r) => r.skm));
    const ms = SK.list.filter((k) => ["column", "beam", "wall"].includes(k.kind) && !done.has(k.uid) && SK.shown(k));
    for (const sk of ms) {
      const info = SK.memberInfo(sk);
      const tr = el("tr", { class: "skonly" + (SK.selected() === sk.uid ? " sel" : "") }, cols.map(([k]) => el("td", {},
        k === "no" ? "-" : k === "name" ? info.label : k === "chk" ? el("span", { class: "chk-no" }, "검측 안됨") : k === "memc" ? `${info.b || "?"}${info.h ? "×" + info.h : ""} (스케치)` : "")));
      rowGestures(tr, () => SK.focusUid(sk.uid), () => skSurvey(sk, info));
      tb.append(tr);
    }
    $("#listCount").textContent = `${recs.length}건 · 검측 안됨 ${ms.length}`;
  }
  const P = S.purposes[S.filter] || S.purposes[S.purpose] || {};
  if (P.crack && (S.filter === "전체" ? S.purpose : S.filter) && S.db) tb.append(el("tr", { class: "add-row" },
    el("td", { colspan: String(cols.length) }, el("button", { class: "b ok", onclick: (ev) => { ev.stopPropagation(); crackAdd(null); } }, "＋ 균열·손상 추가 (종류 → 크기 → 사진)"))));
}
// ---- 부재검측 목록: 번호 · 부재명 · 내용(치수/철근) · 검측 — 같은 부재명은 한 줄로 묶음
function renderMemList() {
  S.memSort = S.memSort || { key: "no", dir: 1 }; S.memShow = S.memShow || new Set(); S.memOpen = S.memOpen || new Set();
  const lb = $("#listBody"); lb.classList.add("memtbl");
  const recs = S.recs.filter((r) => r.purpose === S.filter && ownerVisible(r));
  const done = new Set(S.recs.filter((r) => r.skm).map((r) => r.skm));
  const sks = window.SK && SK.memberInfo ? SK.list.filter((k) => ["column", "beam", "wall"].includes(k.kind) && !done.has(k.uid) && SK.shown(k)) : [];
  const items = [...recs.map((r) => ({ id: r.uid, r, name: r.name || "", no: +r.no || 0 })),
    ...sks.map((sk) => { const info = SK.memberInfo(sk); return { id: sk.uid, sk, info, name: info.label, no: null }; })];
  const rbOn = (r) => Object.values(r.rebar || {}).some(Boolean);
  const szTxt = (it) => it.r ? (memSizeTxt(it.r) || "-") : `${it.info.b || "?"}${it.info.h ? "×" + it.info.h : ""}`;
  const rbTxt = (it) => it.r && rbOn(it.r) ? Object.values(it.r.rebar).filter(Boolean).slice(0, 2).join(", ") : "-";
  const yn = (it) => it.r ? `${it.r.size_b || it.r.size_h ? "유" : "무"} / ${rbOn(it.r) ? "유" : "무"}` : "무 / 무";
  // 묶음
  const groups = new Map();
  for (const it of items) { const k = it.name ? "n:" + it.name : "u:" + it.id; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(it); }
  const gl = [...groups.entries()].map(([k, its]) => ({ k, its, name: its[0].name, no: Math.min(...its.map((x) => (x.no == null ? Infinity : x.no))) }));
  const { key, dir } = S.memSort;
  gl.sort((a, b) => key === "name" ? dir * (a.name || "\uffff").localeCompare(b.name || "\uffff", "ko", { numeric: true }) || (a.no - b.no)
    : dir * ((a.no === Infinity) - (b.no === Infinity) || a.no - b.no) || a.name.localeCompare(b.name, "ko", { numeric: true }));
  for (const g of gl) g.its.sort((a, b) => ((a.no == null) - (b.no == null)) || dir * ((a.no || 0) - (b.no || 0)));
  const anyShow = S.memShow.size > 0;
  void anyShow;
  const arrow = (k) => (key === k ? (dir > 0 ? " ▲" : " ▼") : "");
  const th = (t, cls, fn) => el("th", { class: cls, onclick: fn }, t);
  const sortBy = (k) => () => { S.memSort = { key: k, dir: S.memSort.key === k ? -S.memSort.dir : 1 }; renderList(); };
  $("#lt-h").innerHTML = "";
  $("#lt-h").append(el("tr", {}, th("번호" + arrow("no"), "c-no", sortBy("no")), th("부재명" + arrow("name"), "c-nm", sortBy("name")),
    th("치수 / 철근", "c-ct", () => { if (S.memShow.size) S.memShow.clear(); else items.forEach((it) => S.memShow.add(it.id)); renderList(); }), th("검측", "c-chk")));
  const tb = $("#lt-b"); tb.innerHTML = "";
  const cur = S.edit || S.sel;
  const ctCell = (it) => { const showing = S.memShow.has(it.id);
    const td = el("td", { class: "c-ct" + (showing ? " open" : "") }, showing ? `${szTxt(it)} / ${rbTxt(it)}` : yn(it));
    td.addEventListener("click", (e) => { e.stopPropagation(); if (showing) S.memShow.delete(it.id); else S.memShow.add(it.id); renderList(); });
    td.addEventListener("pointerdown", (e) => e.stopPropagation());
    return td; };
  const itemRow = (it, sub) => {
    const tr = el("tr", { class: (sub ? "sub " : "") + (it.sk ? "skonly" : "") + ((it.r && cur && cur.uid === it.r.uid) || (it.sk && SK.selected() === it.sk.uid) ? " sel" : "") },
      el("td", { class: "c-no" }, it.r ? listNo(it.r) : "-"), el("td", { class: "c-nm" }, it.name || "-"), ctCell(it),
      el("td", { class: "c-chk" }, it.r ? el("span", { class: "chk-ok" }, "검측") : el("span", { class: "chk-no" }, "검측 안됨")));
    if (it.r) rowGestures(tr, () => { if (window.SK) SK.clearSel(); (isPlaced(it.r) || !isMine(it.r) ? showRec(it.r.uid) : startPlacing(it.r)); },
      () => { if (window.SK) SK.clearSel(); showRec(it.r.uid, true); S.rowMenu = it.r.uid; renderList(); });
    else rowGestures(tr, () => {                   // 검측 안됨: 누르면 선택, 다시 누르면 해제 (검측 기록 선택은 풂 — 하나만)
      if (S.edit && !guardEdit()) return;
      if (S.sel) { S.sel = null; closePanel(); }
      if (SK.selected() === it.sk.uid) { SK.clearSel(); renderList(); } else SK.focusUid(it.sk.uid);
    }, () => skSurvey(it.sk, it.info));
    tb.append(tr);
    if (it.r && cur && cur.uid === it.r.uid && !S.edit) tb.append(detailRow(it.r, 4));
    if (it.r && S.rowMenu === it.r.uid) tb.append(rowMenuRow(it.r, 4));
  };
  for (const g of gl) {
    if (g.its.length < 2) { itemRow(g.its[0]); continue; }
    const open = S.memOpen.has(g.k) || g.its.some((it) => (it.r && cur && cur.uid === it.r.uid) || (it.sk && SK.selected() === it.sk.uid));
    const nr = g.its.filter((it) => it.r), nos = nr.map((it) => listNo(it.r)), bn = nr.map((it) => +it.r.no).filter((v) => v > 0);
    const noTxt = bn.length ? (Math.min(...bn) === Math.max(...bn) ? String(bn[0]) : `${Math.min(...bn)}~${Math.max(...bn)}`) : "-";   // 2,4,7,5-00,5-01 → 2~7
    const allSz = g.its.every((it) => it.r ? (it.r.size_b || it.r.size_h) : false), anySz = g.its.some((it) => it.r && (it.r.size_b || it.r.size_h));
    const allRb = g.its.every((it) => it.r && rbOn(it.r)), anyRb = g.its.some((it) => it.r && rbOn(it.r));
    const tri = (all, any) => (all ? "유" : any ? "일부" : "무");
    const gid = "g:" + g.k, showing = S.memShow.has(gid);
    const ct = el("td", { class: "c-ct" + (showing ? " open" : "") }, showing ? [...new Set(g.its.map(szTxt))].join(", ") : `${tri(allSz, anySz)} / ${tri(allRb, anyRb)}`);
    ct.addEventListener("click", (e) => { e.stopPropagation(); if (showing) S.memShow.delete(gid); else S.memShow.add(gid); renderList(); });
    ct.addEventListener("pointerdown", (e) => e.stopPropagation());
    const gr = el("tr", { class: "grp2" + (open ? " open" : "") },
      el("td", { class: "c-no" }, noTxt),
      el("td", { class: "c-nm" }, `${open ? "▾" : "▸"} ${g.name}`, el("small", { class: "gcnt" }, ` ×${g.its.length}`)), ct,
      el("td", { class: "c-chk" }, el("span", { class: nr.length === g.its.length ? "chk-ok" : "chk-no" }, `${nr.length}/${g.its.length}`)));
    gr.addEventListener("click", () => {
      if (open) {                                  // 접을 때: 안에서 고른 것 선택도 자동 해제 → 바로 합쳐짐
        if (S.edit && !guardEdit()) return;
        S.memOpen.delete(g.k);
        if (cur && g.its.some((it) => it.r && it.r.uid === cur.uid)) { S.sel = null; closePanel(); draw(); }
        if (window.SK && g.its.some((it) => it.sk && SK.selected() === it.sk.uid)) SK.clearSel();
      } else S.memOpen.add(g.k);
      renderList(); });
    tb.append(gr);
    if (open) g.its.forEach((it) => itemRow(it, true));
  }
  $("#listCount").textContent = `${recs.length}건` + (sks.length ? ` · 검측 안됨 ${sks.length}` : "");
}
// 균열 목록: 번호(PW1 …)마다 한 줄 + 개수, 맨 아래 종류별 합계
function renderCrackList() {
  const groups = new Map();
  for (const r of S.recs.filter((x) => x.purpose === S.filter && ownerVisible(x)).sort((a, b) => a.no - b.no)) {
    const key = r.label ? `${r.owner || ""}|${r.label}|${prevKey(r)}` : r.uid;
    if (!groups.has(key)) groups.set(key, []); groups.get(key).push(r);
  }
  const cols = listColumns();
  $("#listCount").textContent = `${groups.size}종 · ${S.recs.filter((x) => x.purpose === S.filter && isPlaced(x)).length}곳`;
  $("#lt-h").innerHTML = ""; $("#lt-h").append(el("tr", {}, cols.map(([, t]) => el("th", {}, t))));
  const tb = $("#lt-b"); tb.innerHTML = "";
  const cur = S.edit || S.sel;
  const sorted = [...groups.values()].sort((a, b) => String(a[0].label).localeCompare(String(b[0].label), "ko", { numeric: true }));
  S.crackOpen = S.crackOpen || new Set();
  for (const lst of sorted) {
    const r = lst.find(isPlaced) || lst[0], placed = lst.some(isPlaced), mine = isMine(r);
    const pl = lst.filter(isPlaced), key = `${r.owner || ""}|${r.label || r.uid}|${prevKey(r)}`, multi = pl.length > 1, open = multi && S.crackOpen.has(key);
    const curIn = cur && lst.find((x) => x.uid === cur.uid);
    const tr = el("tr", { class: (curIn && !open ? "sel" : "") + (placed ? "" : " unplaced") + (mine ? "" : " others") + (multi ? " grp" : "") + (open ? " open" : "") },
      cols.map(([k]) => el("td", {}, k === "add" ? (mine && placed ? el("button", { class: "mini-add", onclick: (ev) => { ev.stopPropagation(); startPlacing(r, true); } }, "📍＋") : "")
        : k === "count" ? (placed ? `${crackCount(r.label, r.owner, prevKey(r))}곳` : "📍미배치")
        : k === "ph" ? String(lst.reduce((a, x) => a + (x.photos || []).length, 0) || "")
        : (k === "label" || (k === "no" && !cols.some((c) => c[0] === "label"))) && multi ? `${open ? "▾" : "▸"} ${listValue(r, k)}` : String(listValue(r, k)))));
    rowGestures(tr, () => {
      if (!placed && mine) { startPlacing(r); return; }
      if (multi) {                                 // 같은 번호 여러 곳 — 누르면 펼치기, 다시 누르면 합치기
        if (open) S.crackOpen.delete(key); else S.crackOpen.add(key);
        S.rowMenu = null; renderList(); return;
      }
      showRec(r.uid);
    }, () => { showRec((curIn || r).uid, true); S.rowMenu = (curIn || r).uid; renderList(); });
    tb.append(tr);
    if (curIn && !open && !S.edit) tb.append(detailRow(curIn, cols.length));
    const menuFor = (x) => rowMenuRow(x, cols.length,
      mine && placed ? el("button", { class: "b ok", onclick: () => { S.rowMenu = null; startPlacing(r, true); } }, "📍＋ 위치 추가") : "");
    if (!open) {
      if (S.rowMenu && lst.some((x) => x.uid === S.rowMenu)) tb.append(menuFor(lst.find((x) => x.uid === S.rowMenu)));
      continue;
    }
    if (S.rowMenu && S.rowMenu === (curIn || r).uid && !pl.some((x) => x.uid === S.rowMenu)) tb.append(menuFor(curIn || r));
    pl.forEach((x, i) => {                         // 펼친 하위 줄 — 위치마다 (누르면 위치 보기, 길게 누르면 수정·삭제)
      const ctr = el("tr", { class: "sub" + (cur && cur.uid === x.uid ? " sel" : "") + (isMine(x) ? "" : " others") },
        cols.map(([k]) => el("td", {}, k === "label" || (k === "no" && !cols.some((c) => c[0] === "label")) ? `└ ${x.label || x.no}-${i + 1}`
          : k === "count" || k === "add" ? "" : k === "ph" ? String(listValue(x, k)) : k === "inspector" ? String(listValue(x, k))
          : k === "summary" || k === "name" ? String(listValue(x, k)) : "")));
      rowGestures(ctr, () => showRec(x.uid), () => { showRec(x.uid, true); S.rowMenu = x.uid; renderList(); });
      tb.append(ctr);
      if (cur && cur.uid === x.uid && !S.edit) tb.append(detailRow(x, cols.length));
      if (S.rowMenu === x.uid) tb.append(menuFor(x));
    });
  }
  // 종류별 합계 (추후 균열 면적·개수 집계용)
  const tot = {};
  for (const r of S.recs.filter((x) => x.purpose === S.filter && isPlaced(x))) { const t = (r.fields || {}).ctype || "기타"; tot[t] = (tot[t] || 0) + 1; }
  if (Object.keys(tot).length) tb.append(el("tr", { class: "tot-row" }, el("td", { colspan: String(cols.length) },
    "합계 — " + Object.entries(tot).map(([t, n]) => `${t} ${n}곳`).join(" · "))));
  if (S.db) tb.append(el("tr", { class: "add-row" }, el("td", { colspan: String(cols.length) },
    el("button", { class: "b ok", onclick: (ev) => { ev.stopPropagation(); crackAdd(null); } }, "＋ 균열·손상 추가 (종류 → 크기 → 사진)"))));
}
function toggleIcon() {
  const L = $("#list"), c = L.classList.contains("collapsed"), d = listDock();
  $("#listToggle").textContent = d === "left" ? (c ? "›" : "‹") : d === "right" ? (c ? "‹" : "›") : (c ? "▴" : "▾");
}
function setListOpen(open) { const L = $("#list"); L.classList.remove("auto"); L.classList.toggle("collapsed", !open); toggleIcon(); setTimeout(resize, 0); }
$("#listToggle").onclick = (e) => { e.stopPropagation(); setListOpen($("#list").classList.contains("collapsed")); };
// 접힌 옆 목록(좁은 띠) 아무 데나 눌러도 펼침
$("#list").addEventListener("click", (e) => { const L = $("#list");
  if (L.classList.contains("collapsed") && !L.classList.contains("dock-bottom") && !e.target.closest("#listDock")) setListOpen(true); });

// ---- list dock: bottom / left / right (tablet: side is handier)
const DOCKS = { bottom: "아래", left: "왼쪽", right: "오른쪽" };
// 목록 위치 — 정한 적 없으면 태블릿(가로 900 이상)은 오른쪽, 폰은 아래
function listDock() { const def = window.innerWidth >= 900 ? "right" : "bottom";
  try { const d = localStorage.getItem("listDock"); return DOCKS[d] ? d : def; } catch (e) { return def; } }
function applyDock(d) {
  const L = $("#list");
  if (d === "bottom") { $("#app").append(L); } else { $("#main").append(L); }
  L.classList.remove("dock-bottom", "dock-left", "dock-right"); L.classList.add("dock-" + d);
  if (typeof applyListSize === "function") applyListSize();
  toggleIcon(); renderList(); setTimeout(resize, 0);
}
function setDock(d) { try { localStorage.setItem("listDock", d); } catch (e) { /* ignore */ } $("#list").classList.remove("collapsed", "auto"); applyDock(d); }
$("#miDock").onclick = () => { $("#menu").classList.remove("show"); setTimeout(() => $("#listDock").click(), 0); };
$("#listDock").onclick = () => sheet((b) => {
  const cur = listDock();
  b.append(el("h3", {}, "조사 목록 위치"),
    el("div", { class: "dock-pick" }, Object.entries(DOCKS).map(([k, t]) => el("button", { class: "dock-opt" + (k === cur ? " on" : ""),
      onclick: () => { $("#modal").classList.remove("show"); setDock(k); } }, el("i", { class: "dk dk-" + k }), t))),
    el("p", { class: "small" }, "태블릿은 옆에 두면 도면과 목록을 같이 보기 편합니다."),
    el("button", { class: "bigbtn lock-btn" + (listLocked() ? "" : " off"), onclick: () => { $("#modal").classList.remove("show"); setListLock(!listLocked()); } },
      listLocked() ? "🔓 목록 크기 잠금 해제 — 끌어서 늘리기 · 줄이기" : "🔒 목록 크기 잠그기"),
    listSize() ? el("button", { class: "bigbtn ghost", onclick: () => { $("#modal").classList.remove("show"); setListSize(null); } }, "↺ 목록 크기 처음대로") : "",
    el("button", { class: "bigbtn ghost", onclick: () => $("#modal").classList.remove("show") }, "닫기"));
});
// ---- 목록 크기: 잠금 해제하면 목록 가장자리 손잡이를 끌어서 늘리기 · 줄이기 (아래 = 높이, 옆 = 너비) — 기기마다 기억
function listLocked() { try { return localStorage.getItem("listLock") !== "0"; } catch (e) { return true; } }
function listSize() { try { return +localStorage.getItem("listSize_" + (listDock() === "bottom" ? "h" : "w")) || 0; } catch (e) { return 0; } }
function setListSize(v) { try { const k = "listSize_" + (listDock() === "bottom" ? "h" : "w"); if (v) localStorage.setItem(k, String(Math.round(v))); else localStorage.removeItem(k); } catch (e) { /* ignore */ } applyListSize(); }
function applyListSize() {
  const L = $("#list"), B = $("#listBody"), d = listDock(), v = listSize();
  L.style.width = ""; B.style.height = ""; B.style.maxHeight = "";
  if (v && d === "bottom") { B.style.height = v + "px"; B.style.maxHeight = v + "px"; }
  else if (v) L.style.width = v + "px";
  let g = $("#listGrip");
  if (listLocked()) { if (g) g.remove(); }
  else {
    if (!g) {
      g = el("div", { id: "listGrip", title: "끌어서 목록 크기 조절" }, el("span", { class: "gl" }), el("button", { class: "glock", onclick: (e) => { e.stopPropagation(); setListLock(true); } }, "🔒 잠금"));
      g.addEventListener("pointerdown", (e) => {
        if (e.target.closest(".glock")) return;
        e.preventDefault(); const dk = listDock(), r0 = (dk === "bottom" ? B : L).getBoundingClientRect(), x0 = e.clientX, y0 = e.clientY;
        const mv = (ev) => {
          let v2;
          if (dk === "bottom") v2 = r0.height - (ev.clientY - y0);
          else if (dk === "left") v2 = r0.width + (ev.clientX - x0);
          else v2 = r0.width - (ev.clientX - x0);
          const max = dk === "bottom" ? window.innerHeight * 0.8 : window.innerWidth * 0.85;
          setListSize(Math.max(dk === "bottom" ? 60 : 160, Math.min(max, v2))); resize();
        };
        const up = () => { window.removeEventListener("pointermove", mv); window.removeEventListener("pointerup", up); setTimeout(resize, 0); };
        window.addEventListener("pointermove", mv); window.addEventListener("pointerup", up);
      });
    }
    L.prepend(g); g.className = "grip-" + d;
  }
}
function setListLock(lock) {
  try { localStorage.setItem("listLock", lock ? "1" : "0"); } catch (e) { /* ignore */ }
  if (!lock) $("#list").classList.remove("collapsed", "auto");
  applyListSize(); setTimeout(resize, 0);
  toast(lock ? "목록 크기 잠금" : "목록 가장자리의 손잡이를 끌어서 크기를 바꾸세요");
}
applyDock(listDock());

// 추가한 용도 색 바꾸기 (도면 번호 · 조사목록 색)
function pickPurposeColor(p, after) {
  overlay((b, close) => {
    b.append(el("h3", {}, `${p} — 색`), el("div", { class: "sk-colors-pick big" }, [...EXTRA_COLORS, "#dc2626", "#ea580c", "#16a34a", "#111827"].map((c) =>
      el("button", { class: "sw" + (purposeColor(p) === c ? " on" : ""), style: `--c:${c}`, onclick: () => {
        S.purposes[p] = Object.assign({}, S.purposes[p], { color: c }); saveMeta("purposes", JSON.stringify(S.purposes));
        close(); buildFilters(); renderList(); draw(); if (after) after(); toast(`${p} 색을 바꿨습니다`); } }))),
      el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "닫기")));
  });
}
function addPurpose(onAdded) {
  let color = null;
  const close = sheet((b) => {
    const name = el("input", { type: "text", placeholder: "용도 이름 (예: 반발경도)" });
    const fields = el("input", { type: "text", placeholder: "입력 항목, 쉼표 구분 (예: 반발도 평균, 추정강도(MPa))" });
    const flags = {}; const fl = el("div", { class: "inrow" });
    for (const [k, t] of [["size", "치수"], ["length", "길이"], ["rebar", "철근"], ["exist", "부재유무"]]) { const c = el("input", { type: "checkbox" }); flags[k] = c; fl.append(el("label", {}, c, " " + t)); }
    const extra0 = Object.keys(S.purposes).filter((k) => !DEFAULT_PURPOSES[k]).length;
    color = EXTRA_COLORS[extra0 % EXTRA_COLORS.length];
    const cols = el("div", { class: "sk-colors-pick" });
    const paintCols = () => { cols.innerHTML = ""; for (const c of EXTRA_COLORS) cols.append(el("button", { class: "sw" + (c === color ? " on" : ""), style: `--c:${c}`, onclick: () => { color = c; paintCols(); } })); };
    paintCols();
    b.append(el("h3", {}, "용도 추가"), name, el("div", { style: "height:8px" }), fields, fl, el("div", { class: "grp" }, "색 (도면 번호 · 조사목록)"), cols, el("div", { class: "btns" }, el("div", { class: "sp" }),
      el("button", { class: "b gray", onclick: () => close() }, "취소"),
      el("button", { class: "b ok", onclick: () => {
        const n = name.value.trim(); if (!n || S.purposes[n]) return;
        const fs = fields.value.split(",").map((s) => s.trim()).filter(Boolean).map((lab, i) => {
          const m = lab.match(/^(.*)\(([^)]*)\)$/); return [`f${i + 1}`, m ? m[1].trim() : lab, m ? m[2] : "", null]; });
        const extra = Object.keys(S.purposes).filter((k) => !DEFAULT_PURPOSES[k]).length;
        S.purposes[n] = { color: color || EXTRA_COLORS[extra % EXTRA_COLORS.length], size: flags.size.checked, length: flags.length.checked,
          rebar: flags.rebar.checked, exist: flags.exist.checked, fields: fs };
        saveMeta("purposes", JSON.stringify(S.purposes)); S.purpose = n; buildPurposeSeg(); buildFilters(); close(); toast(`용도 추가: ${n}`);
        if (typeof onAdded === "function") onAdded(n);
      } }, "추가")));
  });
}

function exportCsv() {
  const cols = [["sheet", "층/도면"], ["no", "번호"], ["purpose", "용도"], ["name", "부재명"], ["size", "치수"], ["length", "길이(m)"], ["rebar", "철근"],
    ["exist", "부재유무"], ["summary", "내용"], ["ph", "사진"], ["memo", "추가사항"], ["inspector", "검측자"], ["date", "조사일"]];
  const rows = [cols.map((c) => c[1])];
  for (const sh of S.sheets) for (const r of q("SELECT rec FROM surveys WHERE sheet_id=? AND deleted=0", [sh.id]).map((x) => JSON.parse(x.rec)).sort((a, b) => a.no - b.no))
    rows.push(cols.map(([k]) => (k === "sheet" ? sh.name : k === "memo" ? r.memo || "" : k === "date" ? r.date || "" : listValue(r, k))));
  const csv = "﻿" + rows.map((r) => r.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(",")).join("\r\n");
  if (NATIVE) { const fn = `${safeName(S.meta.project || "현장조사")}_조사표_${today()}.csv`;
    saveToDevice(`StrCAD/${fn}`, new TextEncoder().encode(csv)).then((r) => savedSheet(r, fn)).catch((e) => alert("저장 실패: " + (e.message || e))); return; }
  const a = el("a", { href: URL.createObjectURL(new Blob([csv], { type: "text/csv" })), download: `${S.meta.project || "현장조사"}_조사표.csv` });
  document.body.append(a); a.click(); setTimeout(() => a.remove(), 1000);
}

// ======================================================================= sheets / menu / PC link
$("#pgPrev").onclick = () => S.db && loadSheet(S.sheetIdx - 1);
$("#pgNext").onclick = () => S.db && loadSheet(S.sheetIdx + 1);
// ---- 도면 LIST — 분류(대분류) 탭, 이름 변경 · 분류 지정 · (v2.113) 분류 추가/삭제
const SHEET_CATS0 = ["평면도(건축)", "평면도(구조)", "입면도", "기타"];
const metaJson = (k) => { try { return JSON.parse((S.meta || {})[k] || "null"); } catch (e) { return null; } };
// PC Works 와 같은 분류 (PC 가 보낸 meta sheet_cats = 구조평면도 · 건축평면도 · 일람표 · 입면도 … / sheet_levels = 층·종류 순서)
function pcCats() { const a = metaJson("sheet_cats"); return Array.isArray(a) && a.length ? a : null; }
// 어플에서 추가 · 삭제한 분류 (meta sheet_cats_m = {add:[…], del:[…]}) — PC 가 보낸 목록은 그대로 두고 따로 적음
function catEdits() { const o = metaJson("sheet_cats_m") || {}, L = (a) => (Array.isArray(a) ? a.filter((x) => typeof x === "string" && x) : []); return { add: L(o.add), del: L(o.del) }; }
function sheetCats() {                            // 고를 수 있는 분류 (맨 뒤 = 미정)
  const { add, del } = catEdits();
  return [...new Set([...(pcCats() || SHEET_CATS0).filter((c) => !del.includes(c)), ...add])].filter((c) => c !== "미정").concat("미정");
}
// 도면 LIST 위쪽 탭과 '분류' 고르기가 같이 쓰는 목록: 도면이 있는 분류 먼저, 빈 분류는 뒤
function catTabs() { return [...new Set([...S.sheets.map((s) => s.cat || "미정"), ...sheetCats()])]; }
function addSheetCat(name) {                      // → 잘못된 이름이면 까닭, 됐으면 ""
  const v = String(name || "").trim(); if (!v) return "분류 이름을 넣으세요";
  if (v === "전체" || catTabs().includes(v)) return `'${v}' 분류는 이미 있습니다`;
  const e = catEdits(); e.del = e.del.filter((c) => c !== v); if (!(pcCats() || SHEET_CATS0).includes(v)) e.add.push(v);
  saveMeta("sheet_cats_m", JSON.stringify(e)); S.sheets = sheetList(); persistSoon(); return "";
}
function delSheetCat(name) {                      // 그 분류의 도면은 지우지 않고 '미정' 으로
  for (const s of S.sheets.filter((x) => x.cat === name)) setSheetMeta(s.id, { cat: "미정" });
  const e = catEdits(); e.add = e.add.filter((c) => c !== name); if (!e.del.includes(name)) e.del.push(name);
  saveMeta("sheet_cats_m", JSON.stringify(e)); S.sheets = sheetList(); persistSoon();
}
// 받은 파일의 추가한 분류를 합침 (내가 지운 분류는 되살리지 않음, 받은 쪽에서 지운 것은 내 목록에 그대로)
function mergeSheetCats(txt) {
  let o = null; try { o = JSON.parse(txt || "null"); } catch (e) { o = null; } if (!o || !Array.isArray(o.add)) return;
  const e = catEdits(), have = new Set([...(pcCats() || SHEET_CATS0), ...e.add, ...e.del, "미정"]), nw = o.add.filter((c) => typeof c === "string" && c && !have.has(c));
  if (nw.length) { e.add.push(...nw); saveMeta("sheet_cats_m", JSON.stringify(e)); }
}
function catDialog(after) {
  overlay((b, close) => {
    const inp = el("input", { type: "text", class: "sk-input", placeholder: "새 분류 이름 (예: 단면도)", maxlength: "20" }), box = el("div", { class: "cat-list" });
    const add = () => { const err = addSheetCat(inp.value); if (err) { toast(err); return; } toast(`분류 추가: ${inp.value.trim()}`); inp.value = ""; paintL(); after(); };
    inp.addEventListener("keydown", (e) => { if (e.key === "Enter") add(); });
    const paintL = () => box.replaceChildren(...catTabs().map((c) => {
      const n = S.sheets.filter((s) => (s.cat || "미정") === c).length, fixed = c === "미정" || (n && (c === "전개도" || c === "전차도면"));      // 어플이 스스로 쓰는 분류
      return el("div", { class: "cat-row" }, el("span", {}, c, el("small", {}, ` 도면 ${n}장`)),
        fixed ? el("small", {}, c === "미정" ? "기본" : "사용 중") : el("button", { class: "b danger", "aria-label": `${c} 분류 삭제`, onclick: () => {
          if (n && !confirm(`'${c}' 분류를 지울까요?\n이 분류의 도면 ${n}장은 지워지지 않고 '미정' 으로 옮깁니다.`)) return;
          delSheetCat(c); toast(`분류 삭제: ${c}`); paintL(); after(); } }, "삭제"));
    }));
    paintL();
    b.append(el("h3", {}, "도면 분류 추가 · 삭제"), el("div", { class: "sk-numrow" }, inp, el("button", { class: "b ok", onclick: add }, "＋ 추가")), box,
      el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "닫기")));
  });
}
function sheetOrigin(id) { try { return JSON.parse(q("SELECT origin FROM sheets WHERE id=?", [id])[0].origin) || {}; } catch (e) { return {}; } }
function sheetCat(id) { return sheetOrigin(id).cat || "미정"; }
function sheetList() {                            // 도면 목록 = 분류 순 → 층/종류 순 → 원래 순서 (PC 분류가 있을 때)
  const L = q("SELECT id, analysis_id, seq, name, origin FROM sheets ORDER BY seq, id");
  const cats = sheetCats().slice(0, -1), lvs = metaJson("sheet_levels") || {};
  for (const s of L) { try { const o = JSON.parse(s.origin || "{}") || {}; s.cat = o.cat || "미정"; s.lv = o.lv || ""; s.devDel = !!(o.dev && o.dev.del); } catch (e) { s.cat = "미정"; s.lv = ""; } delete s.origin; }
  for (let i = L.length - 1; i >= 0; i--) if (L[i].devDel) L.splice(i, 1);      // (v2.75) 지운 전개도
  // (v2.73) 어플에서 '↕ 순서' 로 바꾼 순서가 먼저 (분류 순서 · 도면 순서), 없으면 PC 분류 → 층/종류 → 원래 순서
  let ord = {}; try { ord = JSON.parse((S.meta || {}).sheet_order_m || "{}") || {}; } catch (e) { ord = {}; }
  const co = Array.isArray(ord.cats) ? ord.cats : [], io = Array.isArray(ord.ids) ? ord.ids : [];
  const ci = (c) => { const j = co.indexOf(c); if (j >= 0) return j; const i = cats.indexOf(c); return co.length + (i < 0 ? cats.length + (c === "미정" ? 1 : 0) : i); };
  const ii = (s) => { const j = io.indexOf(s.id); return j < 0 ? 1e6 : j; };
  const li = (s) => { const a = lvs[s.cat] || [], i = a.indexOf(s.lv); return i < 0 ? 999 : i; };
  return L.map((s, k) => [s, k]).sort((a, b) => ci(a[0].cat) - ci(b[0].cat) || ii(a[0]) - ii(b[0]) || li(a[0]) - li(b[0]) || a[1] - b[1]).map((x) => x[0]);
}
// 도면 LIST 순서 바꾸기: kind = "cat"(분류 통째) / "sheet"(같은 분류 안에서) · d = -1 위 / +1 아래
function moveSheetOrder(kind, key, d) {
  const curId = S.sheet ? S.sheet.id : null;
  const catsNow = [...new Set(S.sheets.map((s) => s.cat || "미정"))], ids = S.sheets.map((s) => s.id);
  if (kind === "cat") { const i = catsNow.indexOf(key), j = i + d; if (i < 0 || j < 0 || j >= catsNow.length) return false; [catsNow[i], catsNow[j]] = [catsNow[j], catsNow[i]]; }
  else {
    const i = ids.indexOf(key); if (i < 0) return false;
    const c = S.sheets[i].cat || "미정"; let j = i + d;
    while (j >= 0 && j < ids.length && (S.sheets[j].cat || "미정") !== c) j += d;
    if (j < 0 || j >= ids.length) return false;
    [ids[i], ids[j]] = [ids[j], ids[i]];
  }
  saveMeta("sheet_order_m", JSON.stringify({ cats: catsNow, ids }));
  S.sheets = sheetList();
  if (curId != null) { const k = S.sheets.findIndex((s) => s.id === curId); if (k >= 0) S.sheetIdx = k; }
  return true;
}
function setSheetMeta(id, { name, cat }) {
  const row = q("SELECT name, origin FROM sheets WHERE id=?", [id])[0]; if (!row) return;
  let o; try { o = JSON.parse(row.origin) || {}; } catch (e) { o = { ox: 0, oy: 0 }; }
  if (cat != null) { o.cat = cat; if (cat === "미정") o.catm = 1; else delete o.catm; }      // catm = 어플에서 일부러 미정으로 (PC 도 같게)
  run("UPDATE sheets SET name=?, origin=? WHERE id=?", [name != null ? name : row.name, JSON.stringify(o), id]);
  if (window.CO) CO.mark("sheet", id);
  S.sheets = sheetList();
  if (S.sheet && S.sheet.id === id && name != null) { S.sheet.name = name; $("#floorBtn").textContent = sheetLabel(name); }
  persistSoon();
}
function showSheets() {
  if (!S.db) return;
  let tab = localStorage.getItem("sheetTab") || "전체", menuFor = null, ordMode = false;
  let open; try { open = new Set(JSON.parse(localStorage.getItem("sheetOpen") || "null") || []); } catch (e) { open = new Set(); }
  const cur = S.sheets[S.sheetIdx]; if (cur) open.add(cur.cat || sheetCat(cur.id));          // 지금 도면의 분류는 펼쳐서
  const saveOpen = () => { try { localStorage.setItem("sheetOpen", JSON.stringify([...open])); } catch (e) { /* ignore */ } };
  const cur0 = () => { if (window.SH && SH.isOpen && SH.isOpen()) SH.render(); };
  const close = sheet((b) => {
    const render = () => {
      b.innerHTML = "";
      const works = !!pcCats();
      const cats = S.sheets.map((s) => sheetCat(s.id));
      const has = (t) => cats.includes(t), tabOrder = catTabs();
      if (tab !== "전체" && !tabOrder.includes(tab)) tab = "전체";      // 지운 분류를 보고 있었으면
      const tabs = el("div", { class: "sh-tabs" }, ["전체", ...tabOrder].map((t) => {
        const n = t === "전체" ? S.sheets.length : cats.filter((c) => c === t).length;
        return el("button", { class: (tab === t ? "on" : "") + (n ? "" : " empty"), onclick: () => { tab = t; try { localStorage.setItem("sheetTab", t); } catch (e) { /* ignore */ } menuFor = null; render(); } }, t, el("small", {}, String(n)));
      }));
      const l = el("div", { class: "sheets-list" + (ordMode ? " ordering" : "") });
      let lastCat = null;
      const skN = {};                                      // (v2.75) 스케치가 있는 도면 = ✏ 개수
      try { for (const r of q("SELECT sheet_id, COUNT(*) AS n FROM sketches WHERE deleted=0 GROUP BY sheet_id")) skN[r.sheet_id] = r.n; } catch (e) { /* ignore */ }
      const skCat = {}; S.sheets.forEach((s2, k) => { if (skN[s2.id]) skCat[cats[k]] = (skCat[cats[k]] || 0) + 1; });
      S.sheets.forEach((s, i) => {
        const c = cats[i]; if (tab !== "전체" && c !== tab) return;
        if (tab === "전체" && c !== lastCat) {                            // 분류 머리글 — 누르면 아래 도면 펼치기/접기
          lastCat = c; const on = open.has(c) || ordMode;
          l.append(el("div", { class: "sh-grp click" + (on ? " open" : "") },
            el("button", { class: "sh-grp-btn", onclick: () => { if (open.has(c)) open.delete(c); else open.add(c); saveOpen(); render(); } },
              el("i", { class: "sh-car" }, on ? "▾" : "▸"), c === "구조평면도" ? "Story · 구조평면도" : c, el("small", {}, ` ${cats.filter((x) => x === c).length}`),
              skCat[c] ? el("em", { class: "sh-sk", title: "스케치가 있는 도면" }, `✏ ${skCat[c]}`) : ""),
            ordMode ? el("span", { class: "sh-ord" }, el("button", { onclick: () => { moveSheetOrder("cat", c, -1); render(); } }, "▲"),
              el("button", { onclick: () => { moveSheetOrder("cat", c, 1); render(); } }, "▼")) : ""));
        }
        if (tab === "전체" && !(open.has(c) || ordMode)) return;
        const n = q("SELECT COUNT(*) AS n FROM surveys WHERE sheet_id=? AND deleted=0", [s.id])[0].n;
        const lv = s.lv || "";
        const row = el("div", { class: "sh-row" + (works ? " works" : "") },
          el("button", { class: "sh-main" + (i === S.sheetIdx ? " cur" : ""), onclick: () => { close(); loadSheet(i); } },
            el("span", {}, works && lv ? el("b", { class: "sh-lv" }, lv) : `${i + 1}. `, works && lv ? el("small", { class: "sh-nm" }, ` ${s.name}`) : s.name),
            el("span", {}, skN[s.id] ? el("em", { class: "sh-sk", title: "스케치가 있는 도면" }, `✏ ${skN[s.id]}`) : "",
              works && tab === "전체" && c !== "미정" ? "" : el("em", { class: "sh-cat" + (c === "미정" ? " none" : "") }, c), ` ${n}건`)),
          ordMode ? el("span", { class: "sh-ord" }, el("button", { onclick: () => { moveSheetOrder("sheet", s.id, -1); render(); } }, "▲"),
            el("button", { onclick: () => { moveSheetOrder("sheet", s.id, 1); render(); } }, "▼"))
            : el("button", { class: "sh-more", onclick: () => { menuFor = menuFor === s.id ? null : s.id; render(); } }, "⋯"));
        l.append(row);
        if (menuFor === s.id) {
          const inp = el("input", { type: "text", class: "sk-input", value: s.name });
          l.append(el("div", { class: "sh-edit" },
            el("div", { class: "sk-numrow" }, el("span", { class: "sk-lab" }, "이름"), inp,
              el("button", { class: "b ok", onclick: () => { const v = inp.value.trim(); if (!v) return; setSheetMeta(s.id, { name: v }); toast(`도면 이름: ${v}`); render(); } }, "변경")),
            el("div", { class: "sk-numrow" }, el("span", { class: "sk-lab" }, "분류"),
              el("div", { class: "sk-chips" }, tabOrder.map((t) => el("button", { class: t === c ? "on" : "", onclick: () => { setSheetMeta(s.id, { cat: t }); open.add(t); if (tab !== "전체") tab = t; toast(`${s.name} → ${t}`); render(); } }, t)),
                el("button", { class: "cat-add", onclick: () => catDialog(render) }, "＋ 분류"))),
            NS.turnRow(s.id, () => { cur0(); render(); })));
        }
      });
      if (tab === "전체") for (const t of tabOrder.filter((x) => !has(x) && x !== "미정")) l.append(el("div", { class: "sh-grp empty" }, t, el("small", {}, " 0")));   // 빈 분류는 맨 뒤
      if (!l.children.length) l.append(el("p", { class: "small" }, `'${tab}' 도면이 없습니다. 다른 도면의 ⋯ 에서 분류를 지정하세요.`));
      b.append(el("div", { class: "sh-head" }, el("h3", {}, "도면 LIST"),
        el("button", { class: "b gray sh-ordbtn", onclick: () => catDialog(render) }, "분류 ＋/－"),
        el("button", { class: "b gray sh-ordbtn" + (ordMode ? " on" : ""), onclick: () => { ordMode = !ordMode; if (ordMode) { tab = "전체"; } menuFor = null; render(); } }, ordMode ? "✓ 순서 끝" : "↕ 순서")),
        tabs, l,
        el("p", { class: "small" }, works ? "PC Works 와 같은 분류(도면 종류 · 층/종류 순)입니다. ⋯ 로 이름·분류를 바꾸고 도면을 돌릴 수 있습니다." : "⋯ 를 눌러 도면 이름·분류를 정하고 도면을 돌립니다. 분류는 [분류 ＋/－] 로 추가 · 삭제합니다. PDF로 여러 장 올리면 처음엔 '미정'."),
        el("div", { class: "btns" }, el("button", { class: "b edit", onclick: () => { close(); NS.dialog(false); } }, "＋ 도면 추가 (PDF 여러 장 가능)"),
          el("span", { class: "sp" }), el("button", { class: "b ok", onclick: () => close() }, "닫기")));
    };
    render();
  });
}
$("#btnSheets").onclick = $("#floorBtn").onclick = () => showSheets();
$("#btnFit").onclick = fit;
// (v2.79) 보기 버튼 4개(뷰어 · 원본 · 전차 · 전체보기) = 아이콘 하나 → 누르면 아래로 세로 펼침
(function viewDrop() {
  const vb = $("#viewBtns"), tg = $("#btnView"); if (!vb || !tg) return;
  const set = (on) => { vb.classList.toggle("open", on); tg.classList.toggle("on", on); tg.setAttribute("aria-expanded", on ? "true" : "false"); };
  tg.onclick = (ev) => { ev.stopPropagation(); set(!vb.classList.contains("open")); };
  for (const id of ["btnLayers", "btnFit"]) $("#" + id).addEventListener("click", () => set(false));        // 창이 뜨거나 화면이 바뀌는 버튼 = 닫음 (원본 · 전차 켜고 끄기는 열어 둠)
  document.addEventListener("pointerdown", (ev) => { if (vb.classList.contains("open") && !vb.contains(ev.target)) set(false); }, true);
})();
$("#modeSeg").addEventListener("click", (e) => { const b = e.target.closest("button"); if (!b || !b.dataset.mode) return; setMode(b.dataset.mode); });
$("#btnMenu").onclick = () => { $("#menuInfo").textContent = S.db ? `${S.fileName} · 내보낸 날짜 ${S.meta.exported || "-"}` : ""; $("#menu").classList.add("show"); };
$("#menu").addEventListener("click", (e) => { if (e.target.id === "menu" || e.target.hasAttribute("data-close")) $("#menu").classList.remove("show"); });
$("#miOrig").onclick = () => { $("#menu").classList.remove("show"); exportOriginals(); };
$("#miSave").onclick = () => { $("#menu").classList.remove("show"); if (!S.db || !guardEdit()) return; saveMenu(); };
function peopleList() {             // 이 조사 파일의 검토자 (검측·스케치 수)
  const meKey = window.CO && CO.me() ? "@" + CO.me().login : "~" + inspector();
  const people = new Map();
  const add = (o, t) => { const k = ownerKey(o); if (!people.has(k)) people.set(k, { k, name: (o.owner && window.CO ? CO.ownerName(o) : o.inspector) || o.inspector || "(이름 없음)", rec: 0, sk: 0 }); if (t) people.get(k)[t]++; };
  add(window.CO && CO.me() ? { owner: CO.me().login, inspector: CO.me().name } : { inspector: inspector() });
  for (const r of q("SELECT rec FROM surveys WHERE deleted=0")) { try { add(JSON.parse(r.rec), "rec"); } catch (e) { /* skip */ } }
  for (const r of q("SELECT data FROM sketches WHERE deleted=0")) { try { add(JSON.parse(r.data), "sk"); } catch (e) { /* skip */ } }
  const list = [...people.values()].sort((a, c) => (c.k === meKey) - (a.k === meKey) || a.name.localeCompare(c.name));
  return { list, meKey };
}
function saveMenu() {
  const { list, meKey } = peopleList(), pick = new Set([meKey]);
  let step = 1;
  sheet((b) => {
    const render = () => {
      b.innerHTML = "";
      if (step === 1) {
        b.append(el("h3", {}, "💾 저장하기"),
          el("button", { class: "bigbtn navy", onclick: () => { $("#modal").classList.remove("show"); saveFile(); } }, "💾 전체 저장", el("small", {}, " 모든 검토자 · 도면 · 사진")),
          el("button", { class: "bigbtn", onclick: () => { step = 2; render(); } }, "👤 작업자 선택 저장", el("small", {}, " 고른 사람 것만")),
          el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: () => $("#modal").classList.remove("show") }, "닫기")));
        return;
      }
      const box = el("div", { class: "lay-box" });
      list.forEach((p) => { const on = pick.has(p.k);
        box.append(el("button", { class: "lay" + (on ? " on" : ""), style: "--c:#2563eb", onclick: () => { if (on) pick.delete(p.k); else pick.add(p.k); render(); } },
          el("i"), `👤 ${p.name}${p.k === meKey ? " (나)" : ""}`, el("small", {}, `검측 ${p.rec} · 스케치 ${p.sk}`))); });
      b.append(el("h3", {}, "👤 작업자 선택 저장"), el("p", { class: "small" }, "고른 사람의 검측·스케치·사진만 담은 .strsv를 만듭니다 (도면은 모두 포함). 지금 작업 내용은 그대로입니다."), box,
        el("div", { class: "btns" }, el("button", { class: "b gray", onclick: () => { step = 1; render(); } }, "‹ 뒤로"), el("span", { class: "sp" }),
          el("button", { class: "b ok", onclick: () => {
            if (!pick.size) { toast("저장할 작업자를 고르세요"); return; }
            const names = list.filter((p) => pick.has(p.k)).map((p) => p.name);
            $("#modal").classList.remove("show"); saveFile({ keys: pick, suffix: names.length > 2 ? `${names[0]}외${names.length - 1}명` : names.join("_") });
          } }, "저장")));
    };
    render();
  });
}
function filteredBytes(keys) {      // 작업자 선택 저장: 고른 사람의 기록·스케치·사진만
  const db2 = new S.SQL.Database(S.db.export());
  const rows = (db2.exec("SELECT uid, rec FROM surveys")[0] || { values: [] }).values;
  for (const [u, rj] of rows) { let o = null; try { o = JSON.parse(rj); } catch (e) { /* drop */ } if (!o || !keys.has(ownerKey(o))) db2.run("DELETE FROM surveys WHERE uid=?", [u]); }
  const sk = (db2.exec("SELECT uid, data FROM sketches")[0] || { values: [] }).values;
  for (const [u, dj] of sk) { let o = null; try { o = JSON.parse(dj); } catch (e) { /* drop */ } if (!o || !keys.has(ownerKey(o))) db2.run("DELETE FROM sketches WHERE uid=?", [u]); }
  db2.run("DELETE FROM photos WHERE survey_uid IS NULL OR survey_uid NOT IN (SELECT uid FROM surveys)");
  try { db2.run("DELETE FROM orig WHERE uid NOT IN (SELECT uid FROM photos)"); } catch (e) { /* no table */ }
  try { db2.run("DELETE FROM collab_dirty"); } catch (e) { /* no table */ }
  const out = db2.export(); db2.close(); return out;
}
$("#miPurpose").onclick = () => { $("#menu").classList.remove("show"); if (S.db) addPurpose(); };
$("#miAxes").onclick = () => { $("#menu").classList.remove("show"); if (window.NS && NS.axesMenu) NS.axesMenu(); };
$("#miSettings").onclick = () => { $("#menu").classList.remove("show"); if (window.SK) SK.settings(); };
$("#miCsv").onclick = () => { $("#menu").classList.remove("show"); if (S.db) exportCsv(); };
$("#btnLayers").onclick = () => showLayers();
// ---- 원본 도면(DXF 선 · PDF/사진) 켜기/끄기 — 보기(👁)와 따로, 수시로 껐다 켰다
try { S.noOrig = localStorage.getItem("noOrig") === "1"; } catch (e) { S.noOrig = false; }
function paintOrig() { const tg = $("#btnView"); if (tg) tg.classList.toggle("dot", !!S.noOrig); $("#btnOrig").classList.toggle("off", !!S.noOrig); $("#btnOrig").title = S.noOrig ? "원본 도면 켜기" : "원본 도면 끄기"; }
$("#btnOrig").onclick = () => { S.noOrig = !S.noOrig; try { localStorage.setItem("noOrig", S.noOrig ? "1" : "0"); } catch (e) { /* ignore */ }
  paintOrig(); draw(); toast(S.noOrig ? "원본 도면 끔 — 부재·검측·스케치만" : "원본 도면 켬", 1300); };
paintOrig();
$("#btnPrevOv").onclick = () => { if (window.PV) PV.toggleOverlay(); };
$("#btnNoCol").onclick = () => { if (window.MONO) MONO.toggle(); };
$("#miSketch").onclick = () => { $("#menu").classList.remove("show"); if (window.SK) SK.toggleHidden(); };
for (const id of ["#fileOpen", "#fileOpen2"]) $(id).onchange = async (e) => {
  const f = e.target.files[0]; e.target.value = ""; $("#menu").classList.remove("show"); if (!f) return;
  if (/\.strtask$/i.test(f.name || "")) { S.bindTo = null; TF.open(f); return; }              // (v2.108) 과업 파일 = 과업째 받기
  if (S.db && window.FX && await FX.isDeltaFile(f)) { FX.receiveFiles([f]); return; }      // (v2.80) 현장 공유 파일(.strsx) = 지금 조사에 합치기
  if (!(await askSaveBefore("새 조사 파일"))) { S.bindTo = null; return; }          // (v2.93) 저장하시겠습니까?
  if (S.cur) await persistNow();
  try { await withBusy("파일 여는 중…", async () => openBytes(await f.arrayBuffer(), f.name), f.name); } catch (err) { S.bindTo = null; alert(err.message); }
};
$("#btnResume").onclick = async () => {
  if (S.db && S.sheet) { $("#welcome").classList.remove("show"); toast("이어서 하기"); return; }     // 열려 있던 작업 — 화면 시점 그대로
  let c = null; try { c = await IDB.get("current"); } catch (e) { /* ignore */ }
  if (!c) { toast("이어서 할 조사가 없습니다 — ＋ 새 조사로 시작하세요", 2600); return; }
  await withBusy("불러오는 중…", () => openBytes(c.bytes, c.name), c.name);
  restoreView(c.name);                                   // 앱을 다시 켠 경우: 마지막 도면·확대 위치로
  toast(`이어서 하기 (${c.saved})`); };
// 마지막 화면 시점 (도면·확대·위치) 기억 — 이어서 하기에서 복원
function saveView() { try { if (S.db && S.sheet) localStorage.setItem("lastView", JSON.stringify({ name: S.fileName, idx: S.sheetIdx, v: S.view })); } catch (e) { /* ignore */ } }
function restoreView(name) {
  let lv = null; try { lv = JSON.parse(localStorage.getItem("lastView") || "null"); } catch (e) { lv = null; }
  if (!lv || lv.name !== name || !S.sheets[lv.idx]) return;
  if (lv.idx !== S.sheetIdx) loadSheet(lv.idx);
  if (lv.v && lv.v.s > 0) { Object.assign(S.view, lv.v); draw(); }
}
setInterval(saveView, 5000); window.addEventListener("pagehide", saveView); document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") saveView(); });
$("#btnNewSurvey").onclick = () => {
  const o = $("#newOpts"), open = o.classList.toggle("hidden") === false;
  $("#btnNewSurvey").classList.toggle("open", open);
  $("#btnCollab").classList.toggle("hidden", !(window.CO && CO.me()));
};

function pcBase() { return NATIVE ? (localStorage.getItem("pcBase") || "") : ""; }
async function askPcAddress() {
  const cur = localStorage.getItem("pcBase") || "http://192.168.0.";
  const v = prompt("PC 주소 (PC 프로그램 › 현장조사 › Wi-Fi 연결 에 표시된 주소)\n예) http://192.168.0.12:8765", cur);
  if (!v) return false;
  const base = (/^https?:\/\//.test(v) ? v : "http://" + v).replace(/\/?$/, "/");
  try { const r = await fetch(base + "api/ping", { cache: "no-store" }); if (!r.ok) throw new Error(r.status); }
  catch (e) { alert("PC에 연결할 수 없습니다. 같은 Wi-Fi인지, PC에서 Wi-Fi 연결을 켰는지 확인하세요.\n" + base); return false; }
  localStorage.setItem("pcBase", base); toast("PC 연결: " + base); return true;
}
async function pcGet() {
  $("#menu").classList.remove("show");
  try {
    if (NATIVE && !pcBase() && !(await askPcAddress())) return;
    const pj = await (await fetch(pcBase() + "api/projects")).json();
    const project = pj.length === 1 ? pj[0] : prompt("PC의 프로젝트 이름:\n" + pj.join("\n"), pj[0] || "");
    if (project == null) return;
    if (!(await askSaveBefore("PC 조사"))) return;
    if (S.cur) await persistNow();
    await withBusy("PC에서 받는 중…", async (b) => {
      const r = await fetch(pcBase() + "api/package?project=" + encodeURIComponent(project));
      if (!r.ok) throw new Error(await r.text());
      b.set("PC에서 받는 중…", "도면·조사 내용 여는 중");
      await openBytes(await r.arrayBuffer(), project + ".strsv");
    }, project);
  } catch (e) { alert("PC에서 받기 실패: " + e.message); }
}
async function pcPut() {
  $("#menu").classList.remove("show");
  if (!S.db || !guardEdit()) return;
  if (NATIVE && !pcBase() && !(await askPcAddress())) return;
  try {
    saveMeta("mobile_saved", nowIso());
    const j = await withBusy("PC로 올리는 중…", async () => {
      await PHQ.flushOrig();                           // (v2.109) 뒤에서 하던 사진을 마치고
      const r = await fetch(pcBase() + "api/upload", { method: "POST", body: S.db.export(), headers: { "Content-Type": "application/octet-stream" } });
      const jj = await r.json(); if (!r.ok) throw new Error(jj.error || r.status); return jj; }, "조사 내용 · 사진 축소본");
    toast(`PC 반영: 추가 ${j.added}, 수정 ${j.updated}, 삭제 ${j.deleted}, 사진 ${j.photos}`, 4000);
    if (NATIVE) await sendOriginals();
  } catch (e) { alert("PC로 보내기 실패: " + e.message); }
}
// ---- 원본 사진 따로 내보내기 (용량이 커서 조사 파일과 따로) → PC 'BDOI › 원본 사진 불러오기'
async function exportOriginals() {
  if (!S.db) return;
  if (!NATIVE) { alert("원본 사진은 설치한 어플에서만 따로 저장됩니다 (웹에서는 축소본만 있습니다)."); return; }
  if (PHQ.size) await withBusy("원본 사진 저장 중…", () => PHQ.flushOrig());      // (v2.109)
  const all = q("SELECT uid, path, dir, sent FROM orig");
  if (!all.length) { toast("원본 사진이 없습니다"); return; }
  const unsent = all.filter((r) => !r.sent);
  const pick = await new Promise((res) => {
    const close = sheet((b) => b.append(el("h3", {}, "📷 원본 사진 내보내기"),
      el("p", { class: "small" }, `원본 사진 ${all.length}장 (아직 안 보낸 것 ${unsent.length}장). 조사 파일(.strsv)과 따로 저장합니다 — PC 'BDOI › 현장조사 시 › 원본 사진 불러오기' 로 넣으면 PC 사진이 원본으로 바뀝니다.`),
      el("button", { class: "bigbtn", onclick: () => { close(); res(unsent); }, disabled: unsent.length ? null : "" }, `아직 안 보낸 것만 (${unsent.length}장)`),
      el("button", { class: "bigbtn ghost", onclick: () => { close(); res(all); } }, `전부 (${all.length}장)`),
      el("button", { class: "bigbtn ghost", onclick: () => { close(); res(null); } }, "취소")));
  });
  if (!pick || !pick.length) return;
  const LIM = 150e6, parts = [];
  let db2 = null, size = 0, done = [], fail = 0;
  const open2 = () => {
    db2 = new S.SQL.Database(); size = 0;
    db2.run("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)");
    db2.run("CREATE TABLE orig_photos (uid TEXT PRIMARY KEY, name TEXT, data BLOB)");
    db2.run("INSERT INTO meta VALUES ('kind','originals'), ('project',?), ('created',?)", [S.meta.project || "", nowIso()]);
  };
  const close2 = () => { if (db2 && size) parts.push(db2.export()); if (db2) db2.close(); db2 = null; };
  const bz = busy("원본 사진 모으는 중…");
  try {
    open2();
    for (const [i, r] of pick.entries()) {
      bz.set("원본 사진 모으는 중…", `${i + 1} / ${pick.length}장`, i / pick.length);
      try {
        const f = await FSP().readFile({ path: r.path, directory: r.dir });
        const bin = atob(f.data), bytes = new Uint8Array(bin.length);
        for (let k = 0; k < bin.length; k++) bytes[k] = bin.charCodeAt(k);
        if (size && size + bytes.length > LIM) { close2(); open2(); }
        db2.run("INSERT OR REPLACE INTO orig_photos VALUES (?,?,?)", [r.uid, r.path.split("/").pop(), bytes]);
        size += bytes.length; done.push(r.uid);
      } catch (e) { fail++; }
    }
    close2();
  } finally { bz.close(); }
  if (!parts.length) { alert("원본 사진을 읽지 못했습니다" + (fail ? ` (${fail}장)` : "")); return; }
  const base = `${safeName(S.meta.project || "현장조사")}_원본사진_${today()}`;
  let last = null, where = [];
  for (const [k, bytes] of parts.entries()) {
    const fname = parts.length > 1 ? `${base}_${k + 1}.strsv` : `${base}.strsv`;
    last = await withBusy("저장하는 중…", () => saveToDevice(`StrCAD/${fname}`, bytes), fname);
    where.push(fname);
  }
  for (const u of done) run("UPDATE orig SET sent=1 WHERE uid=?", [u]);
  persistSoon();
  savedSheet(last, where[where.length - 1], `원본 사진 ${done.length}장 → 파일 ${parts.length}개 (${where.join(", ")})` + (fail ? ` · 못 읽은 사진 ${fail}장` : "") +
    " — PC 'BDOI › 현장조사 시 › 📷 원본 사진 불러오기' 로 여세요.");
}
async function sendOriginals() {
  const rows = q("SELECT uid, path, dir FROM orig WHERE sent=0");
  if (!rows.length) return;
  let ok = 0, fail = 0;
  const bz = busy("원본 사진 PC로 올리는 중…");
  for (const [i, r] of rows.entries()) {
    bz.set("원본 사진 PC로 올리는 중…", `${i + 1} / ${rows.length}장`, i / rows.length);
    try {
      const f = await FSP().readFile({ path: r.path, directory: r.dir });
      const bin = atob(f.data), bytes = new Uint8Array(bin.length);
      for (let k = 0; k < bin.length; k++) bytes[k] = bin.charCodeAt(k);
      const resp = await fetch(pcBase() + `api/photo?uid=${encodeURIComponent(r.uid)}&project=${encodeURIComponent(S.meta.project || "")}&name=${encodeURIComponent(r.path.split("/").pop())}`,
        { method: "POST", body: bytes, headers: { "Content-Type": "application/octet-stream" } });
      if (!resp.ok) throw new Error((await resp.json()).error || resp.status);
      run("UPDATE orig SET sent=1 WHERE uid=?", [r.uid]); ok++;
    } catch (e) { fail++; }
  }
  bz.close(); persistSoon();
  toast(`원본 사진 ${ok}장 PC 전송` + (fail ? ` · 실패 ${fail}장 (다음에 다시 보냄)` : ""), 4000);
}
$("#btnInsp").onclick = () => (S.db ? showInspectors() : (window.CO && CO.me() ? CO.hub() : askInspector()));
$("#btnEditMode").onclick = () => { if (S.viewOnly && window.ACC && !ACC.canWork()) { ACC.lockedPrompt(); return; } setViewOnly(!S.viewOnly); };   // (v2.83) 체험 종료 = 뷰어 고정
$("#btnPen").onclick = () => setPenOnly(!S.penOnly);
syncInputBtns();
$("#btnPcGet").onclick = pcGet; $("#miPcGet").onclick = pcGet; $("#miPcPut").onclick = pcPut;
$("#miPcAddr").onclick = () => { $("#menu").classList.remove("show"); askPcAddress(); };

// ======================================================================= start
window.addEventListener("resize", resize);
window.addEventListener("beforeunload", (e) => { if (S.edit) { e.preventDefault(); e.returnValue = ""; } });
(async function start() {
  resize();
  try { const c = await IDB.get("current"); if (c) $("#welcomeNote").textContent = `마지막 작업: ${c.name} (${c.saved})`; else $("#btnResume").classList.add("dim"); } catch (e) { /* private mode */ }
  if (NATIVE) {                                  // APK: PC sync over Wi-Fi with an address entered once
    for (const b of document.querySelectorAll(".pc, #btnPcGet, #miPcAddr")) b.classList.remove("hidden");
  } else {
    try { const r = await fetch("api/ping", { cache: "no-store" }); if (r.ok) { S.pc = true; for (const b of document.querySelectorAll(".pc, #btnPcGet")) b.classList.remove("hidden"); } } catch (e) { /* not served by the PC */ }
    if ("serviceWorker" in navigator && window.isSecureContext) navigator.serviceWorker.register("sw.js").catch(() => {});
  }
  loadSQL().catch((e) => toast("SQLite 엔진을 불러오지 못했습니다: " + e.message, 5000));
  showInspector();
})();

// ======================================================================= 휴대폰 뒤로가기: 열린 창을 하나씩 닫고, 마지막엔 두 번 눌러 종료
function backStep() {
  const wd = document.querySelector(".wd-ov"); if (wd) { wd.querySelector(".b.gray").click(); return true; }   // 생년월일 바퀴
  { const pp = document.querySelector(".pp-ov, .cam-ov"); if (pp && pp._back) { pp._back(); return true; } }        // (v2.94) PDF 쪽 고르기 · 연속 촬영
  const top = [...document.querySelectorAll(".modal.show, .ce-ov")].filter((x) => x.id !== "welcome" && x.id !== "modal").pop();
  if (top) { const c = top.querySelector("[data-close], .b.gray"); if (top.classList.contains("ce-ov") && c) c.click(); else top.remove(); return true; }   // 겹친 창 (철근·추가사항 등)
  if ($("#modal").classList.contains("show") && $("#modal").dataset.lock) return true;                       // 꼭 입력해야 하는 창 (가입 등)
  if ($("#modal").classList.contains("show") && $("#modal")._back) { const f = $("#modal")._back; $("#modal")._back = null; f(); return true; }   // (v2.87) 하위 창 → 전 창
  if ($("#modal").classList.contains("show")) { $("#modal").classList.remove("show"); if (S.leadPick) { S.leadPick = null; draw(); } return true; }
  if (window.SH && SH.backKey && SH.backKey()) return true;                           // (v2.93) 촬영 목록 · 현장 촬영용 화면
  if (window.HOME && HOME.back()) return true;                                       // (v2.86) 부재검토 · 기준확인 · 3D 화면 → 홈
  if ($("#menu").classList.contains("show")) { $("#menu").classList.remove("show"); return true; }
  if (window.HOME && HOME.isShown()) return HOME.backInside();                        // (v2.94) 프로젝트 화면 → 메인, 메인에서는 두 번 눌러 종료
  if (window.TLS && TLS.back()) return true;                                           // (v2.125) 부동침하 점 찍는 중
  if (S.leadAct || (S.areaPending && (S.mode !== "load" || S.polyDraft)) || S.placing || S.spanStart || S.polyDraft || S.pvPlace) { S.leadAct = null; S.areaPending = S.mode === "load" ? { purpose: loadPurpose() } : null; S.placing = null; S.spanStart = null; S.polyDraft = null; S.pvPlace = null; hint(""); buildPointOpts(); draw(); return true; }
  if (window.PO && PO.clearOp()) return true;                                        // (v2.105) 검측점 영역선택 · 지우기 끄기
  if (!$("#panel").classList.contains("hidden")) { $("#panelClose").click(); return true; }
  if (S.sel) { S.sel = null; renderList(); draw(); return true; }
  if (S.db && !$("#welcome").classList.contains("show") && $("#login").classList.contains("hidden")) { LEAVE.go(); return true; }   // (v2.112) 도면 → 고친 것이 있으면 묻고 → 프로젝트 화면 (파일로만 연 조사는 시작 화면)
  if (window.HOME && $("#login").classList.contains("hidden")) { HOME.show(); return true; }   // 현장조사 시작 화면 → 홈
  return false;
}
(() => {
  const App = window.Capacitor && window.Capacitor.Plugins && window.Capacitor.Plugins.App;
  if (!App || !App.addListener) return;
  let lastBack = 0;
  App.addListener("backButton", () => {
    try { if (backStep()) return; } catch (e) { console.error(e); }
    if (Date.now() - lastBack < 2000) { App.exitApp(); return; }
    lastBack = Date.now(); toast("한 번 더 누르면 앱을 닫습니다");
  });
})();
