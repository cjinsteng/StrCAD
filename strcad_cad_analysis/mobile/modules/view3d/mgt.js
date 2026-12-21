// StrCAD 3D View — MIDAS Gen MGT(텍스트) 읽기
//   decodeMGT(ArrayBuffer) → 글 (UTF-8 이 아니면 EUC-KR/CP949 로)
//   parseMGT(글) → 모델 { nodes, elems, mats, secs, thks, stories, rebarBeam, rebarCol, groups, unit, project, warnings }
//   parseIdList("724 725 10to20by2") → [724, 725, 10, 12, …]
// 길이는 모두 m 로 바꿔 둠. 부재력 · 해석 결과는 읽지 않음 (형태 · 재료 · 단면 · 배근만).
"use strict";

export function decodeMGT(buf) {
  const u8 = new Uint8Array(buf);
  try { return new TextDecoder("utf-8", { fatal: true }).decode(u8).replace(/^\uFEFF/, ""); }
  catch (e) { /* 한글 Windows 에서 내보낸 MGT 는 보통 CP949 */ }
  try { return new TextDecoder("euc-kr").decode(u8); }
  catch (e) { return new TextDecoder("utf-8").decode(u8); }
}

// "1 2 3to10 20to30by5" → 번호 배열
export function parseIdList(s) {
  const out = [];
  for (const tok of String(s || "").replace(/,/g, " ").split(/\s+/)) {
    if (!tok) continue;
    const m = /^(\d+)(?:to(\d+)(?:by(\d+))?)?$/i.exec(tok);
    if (!m) continue;
    const a = +m[1], b = m[2] ? +m[2] : a, st = m[3] ? Math.max(1, +m[3]) : 1;
    if (b - a > 200000) continue;
    for (let i = a; i <= b; i += st) out.push(i);
  }
  return out;
}

const LEN = { M: 1, MM: 0.001, CM: 0.01, IN: 0.0254, FT: 0.3048 };
const FRAME = new Set(["BEAM", "TRUSS", "TENSTR", "COMPTR", "CABLE", "GAP", "HOOK"]);
const PLANAR = new Set(["PLATE", "WALL", "PLSTRS", "PLSTRN", "AXISYM"]);

function blocks(text) {
  const B = {};
  let cur = null;
  for (let ln of text.split(/\r?\n/)) {
    const s = ln.trim();
    if (!s) continue;
    if (s[0] === "*") {
      const name = s.split(/[\s;]/)[0].toUpperCase();
      cur = B[name] = B[name] || [];
      // "*UNIT, KN, M" 처럼 머리줄에 값이 붙은 경우
      const rest = s.slice(name.length).split(";")[0].replace(/^\s*,/, "").trim();
      if (rest) cur.push(rest);
      continue;
    }
    if (s[0] === ";" || !cur) continue;
    const i = s.indexOf(";");
    cur.push(i >= 0 ? s.slice(0, i) : s);
  }
  return B;
}
const toks = (l) => l.split(",").map((t) => t.trim());
const num = (v, d = 0) => { const x = parseFloat(v); return Number.isFinite(x) ? x : d; };
const isInt = (v) => /^\d+$/.test(v);

// 단면 이름에서 치수 뽑기 (DB 단면: "H 400x200x8/13", "□-200x200x9", "P 216.3x8.2" — mm)
function dimsFromName(name) {
  const n = (String(name).match(/\d+(?:\.\d+)?/g) || []).map(Number);
  return n;
}

function readSection(t, L) {
  const id = +t[0], type = (t[1] || "").toUpperCase(), name = t[2] || String(id);
  const s = { id, type, name, shape: "", b: 0, h: 0, dims: [], db: false };
  // [OFFSET] 다음의 bSD, bWE (YES/NO 두 개) 바로 뒤가 SHAPE
  let i = -1;
  for (let k = 3; k < t.length - 1; k++) {
    if (/^(YES|NO)$/i.test(t[k]) && /^(YES|NO)$/i.test(t[k + 1])) { i = k + 2; break; }
  }
  if (i > 0 && i < t.length) {
    s.shape = (t[i] || "").toUpperCase();
    const mode = t[i + 1];
    if (mode === "2") s.dims = t.slice(i + 2).map((v) => num(v) * L).filter((v, j, a) => j < 10);
    else if (mode === "1") { s.db = true; s.dbName = t[i + 3] || name; s.dims = dimsFromName(s.dbName).map((v) => v / 1000); }
  }
  if (!s.dims.length || !s.dims[0]) {
    // 치수를 못 찾으면 이름에서 (예: "C_700x600", "B 400X700")
    const d = dimsFromName(name).filter((v) => v >= 50);
    if (d.length >= 2) { s.dims = [d[1] / 1000, d[0] / 1000]; if (!s.shape) s.shape = "SB"; }
    else if (d.length === 1) { s.dims = [d[0] / 1000]; if (!s.shape) s.shape = "SR"; }
  }
  const d = s.dims;
  switch (s.shape) {
    case "SR": case "P": s.h = s.b = d[0] || 0; break;      // 원형 · 강관: D
    case "SB": s.h = d[0] || 0; s.b = d[1] || d[0] || 0; break; // 직사각형: H, B
    default: s.h = d[0] || 0; s.b = d[1] || d[0] || 0;      // H · 상자 · C · L · T 등: H, B, tw, tf …
  }
  return s;
}

function shapeLabel(s) {
  const mm = (v) => Math.round(v * 1000);
  if (!s.h) return s.name;
  if (s.shape === "SR") return `Ø${mm(s.h)}`;
  if (s.shape === "P") return `Ø${mm(s.h)}×${mm(s.dims[1] || 0)}`;
  if (s.shape === "SB") return `${mm(s.b)}×${mm(s.h)}`;
  const tw = s.dims[2], tf = s.dims[3];
  return `${s.shape} ${mm(s.h)}×${mm(s.b)}` + (tw ? `×${mm(tw)}` : "") + (tf ? `×${mm(tf)}` : "");
}

function readMaterial(t) {
  const id = +t[0], type = (t[1] || "").toUpperCase(), name = t[2] || String(id);
  // 강도 이름: DB 이름(예: C240, C27, SS275)이 뒤쪽에 있으면 그것, 없으면 MNAME
  let grade = name;
  for (let k = 9; k < t.length; k++) if (/^(C|SS|SM|SN|SHN|STK|SPS|HSA|SD|SHP)\s?\d+/i.test(t[k])) { grade = t[k]; break; }
  const m = { id, type, name, grade, fck: 0, fy: 0, label: name };
  const c = /^C\s?(\d+(?:\.\d+)?)/i.exec(grade);
  if (type === "CONC" || type === "SRC") {
    if (c) { const v = +c[1]; m.fck = v >= 100 ? v / 10 : v; }      // C240(kgf/cm²) ≈ 24 MPa
    m.label = name + (m.fck ? (name.replace(/\s/g, "") === `C${m.fck}` ? "" : ` (${m.fck} MPa)`) : "");
    m.kindText = "콘크리트";
  } else if (type === "STEEL") {
    const f = /(\d{3})/.exec(grade); if (f) m.fy = +f[1];
    m.kindText = "강재";
  } else m.kindText = type || "재료";
  return m;
}

function readRebarBeam(lines, L) {
  const out = new Map();
  let cur = null;
  const bars = (n1, n2, a, b) => {
    n1 = Math.round(num(n1)); n2 = Math.round(num(n2));
    a = (a || "").toUpperCase(); b = (b || a).toUpperCase();
    if (!n1 && !n2) return "";
    if (!n2) return `${n1}-${a}`;
    if (!n1) return `${n2}-${b}`;
    return a === b ? `${n1}/${n2}-${a}` : `${n1}-${a}/${n2}-${b}`;
  };
  for (const l of lines) {
    const t = toks(l);
    if (isInt(t[0]) && /^(YES|NO)$/i.test(t[t.length - 1])) {
      cur = { sec: +t[0], stir: (t[2] || "D10").toUpperCase(), cover: num(t[3]) * L, zones: [] };
      out.set(cur.sec, cur);
    } else if (cur && cur.zones.length < 3) {
      const sp = num(t[10]) * L, legs = Math.round(num(t[11], 2));
      cur.zones.push({
        top: bars(t[1], t[2], t[3], t[4]), bot: bars(t[6], t[7], t[8], t[9]),
        stir: sp ? `${legs && legs !== 2 ? legs + "-" : ""}${cur.stir}@${Math.round(sp * 1000)}` : "",
      });
    }
  }
  for (const r of out.values()) {
    while (r.zones.length && r.zones.length < 3) r.zones.push(r.zones[0]);
    const [i, m, j] = r.zones;
    const same = (a, b) => a && b && a.top === b.top && a.bot === b.bot && a.stir === b.stir;
    r.kind = !i ? "" : same(i, m) && same(m, j) ? "전단면" : same(i, j) ? "양단/중앙" : "외단/중앙/내단";
    r.short = i ? (same(i, m) && same(m, j) ? `상 ${i.top || "-"} · 하 ${i.bot || "-"}` : `단 ${i.top || "-"}/${i.bot || "-"} · 중 ${m.top || "-"}/${m.bot || "-"}`) : "";
  }
  return out;
}

function readRebarCol(lines, L) {
  const out = new Map();
  for (const l of lines) {
    const t = toks(l);
    if (!isInt(t[0])) continue;
    const r = {
      sec: +t[0], hoop: (t[2] || "").toUpperCase(), bar: (t[3] || "").toUpperCase(),
      n: Math.round(num(t[6])), cover: num(t[8]) * L, tie: (t[9] || "").toUpperCase(), sp: num(t[10]) * L,
    };
    r.main = r.n ? `${r.n}-${r.bar}` : "";
    r.tieText = r.sp ? `${r.tie}@${Math.round(r.sp * 1000)}` : "";
    r.short = [r.main, r.tieText].filter(Boolean).join(" · ");
    out.set(r.sec, r);
  }
  return out;
}

const KIND_ORDER = ["col", "beam", "brace", "wall", "slab"];
export const KIND_NAME = { col: "기둥", beam: "보", brace: "가새", wall: "벽", slab: "슬래브" };
export { KIND_ORDER };

export function parseMGT(text) {
  const B = blocks(text);
  const warnings = [];
  let L = 1, unitText = "KN, M";
  const u = (B["*UNIT"] || [])[0];
  if (u) { const t = toks(u); L = LEN[(t[1] || "M").toUpperCase()] || 1; unitText = `${t[0]}, ${t[1]}`; }
  else warnings.push("*UNIT 없음 — 길이를 m 로 봅니다.");

  let project = "";
  for (const l of B["*PROJINFO"] || []) { const m = /PROJECT\s*=\s*(.*)/i.exec(l); if (m) project = m[1].trim(); }

  const nodes = new Map();
  for (const l of B["*NODE"] || []) {
    const t = toks(l);
    if (!isInt(t[0])) continue;
    nodes.set(+t[0], [num(t[1]) * L, num(t[2]) * L, num(t[3]) * L]);
  }

  const mats = new Map();
  for (const l of B["*MATERIAL"] || []) { const t = toks(l); if (isInt(t[0])) mats.set(+t[0], readMaterial(t)); }

  const secs = new Map();
  for (const l of B["*SECTION"] || []) {
    const t = toks(l);
    if (!isInt(t[0])) continue;                    // 여러 줄 단면(PSC · 변단면)의 이어지는 줄은 건너뜀
    const s = readSection(t, L); s.label = shapeLabel(s); secs.set(s.id, s);
  }

  const thks = new Map();
  for (const l of B["*THICKNESS"] || []) {
    const t = toks(l);
    if (!isInt(t[0])) continue;
    let v = 0;
    if (/^(YES|NO)$/i.test(t[3])) v = num(t[4]); else v = num(t[2]) || num(t[4]);
    v *= L;
    thks.set(+t[0], { id: +t[0], t: v, label: v ? `${Math.round(v * 1000)}T` : `두께 ${t[0]}` });
  }

  const elems = [];
  let skipped = 0, badNode = 0;
  for (const l of B["*ELEMENT"] || []) {
    const t = toks(l);
    if (!isInt(t[0])) continue;
    const type = (t[1] || "").toUpperCase();
    const e = { id: +t[0], type, mat: +t[2], pro: +t[3], n: null, angle: 0, kind: "", story: 0 };
    if (FRAME.has(type)) { e.n = [+t[4], +t[5]]; e.angle = num(t[6]); }
    else if (PLANAR.has(type)) { e.n = [+t[4], +t[5], +t[6], +t[7]].filter((v) => v > 0); }
    else { skipped++; continue; }
    if (e.n.some((k) => !nodes.has(k))) { badNode++; continue; }
    elems.push(e);
  }
  if (skipped) warnings.push(`보지 않는 요소(SOLID 등) ${skipped}개는 건너뜀`);
  if (badNode) warnings.push(`절점이 없는 요소 ${badNode}개는 건너뜀`);

  // 종류 나누기 + 길이
  for (const e of elems) {
    const P = e.n.map((k) => nodes.get(k));
    if (e.n.length === 2) {
      const [a, b] = P, dx = b[0] - a[0], dy = b[1] - a[1], dz = b[2] - a[2];
      const len = Math.hypot(dx, dy, dz), lh = Math.hypot(dx, dy);
      e.len = len;
      e.kind = lh < 0.1 * len ? "col" : Math.abs(dz) < 0.1 * len ? "beam" : "brace";
      if (len < 1e-9) e.kind = "beam";
    } else {
      // 법선으로 수평판(슬래브) · 수직판(벽)
      const [a, b, c] = P;
      const u1 = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], v1 = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
      const nx = u1[1] * v1[2] - u1[2] * v1[1], ny = u1[2] * v1[0] - u1[0] * v1[2], nz = u1[0] * v1[1] - u1[1] * v1[0];
      const nn = Math.hypot(nx, ny, nz) || 1;
      e.kind = e.type === "WALL" ? "wall" : Math.abs(nz / nn) > 0.7 ? "slab" : "wall";
      let area = nn / 2;
      if (P.length === 4) { const d = P[3]; const w1 = [c[0] - a[0], c[1] - a[1], c[2] - a[2]], w2 = [d[0] - a[0], d[1] - a[1], d[2] - a[2]];
        area += Math.hypot(w1[1] * w2[2] - w1[2] * w2[1], w1[2] * w2[0] - w1[0] * w2[2], w1[0] * w2[1] - w1[1] * w2[0]) / 2; }
      e.area = area;
    }
    e.zmin = Math.min(...P.map((p) => p[2])); e.zmax = Math.max(...P.map((p) => p[2]));
  }

  // 층
  let stories = [];
  for (const l of B["*STORY"] || []) {
    const t = toks(l);
    const m = /NAME\s*=\s*(.*)/i.exec(t[0]);
    if (!m) continue;
    stories.push({ name: m[1].trim(), level: num(t[1]) * L });
  }
  stories.sort((a, b) => a.level - b.level);
  let storyAuto = false;
  if (!stories.length && elems.length) {
    storyAuto = true;
    stories = guessStories(elems);
    warnings.push("*STORY 가 없어 절점 높이(Z)로 층을 추정했습니다.");
  }
  if (!stories.length) stories = [{ name: "전체", level: 0 }];
  for (const e of elems) e.story = storyOf(stories, e);
  stories.forEach((s, i) => { s.i = i; s.count = 0; s.top = i + 1 < stories.length ? stories[i + 1].level : null; });
  for (const e of elems) stories[e.story].count++;

  const groups = new Map();
  for (const l of B["*GROUP"] || []) {
    const t = toks(l);
    if (t.length < 3 || !t[0]) continue;
    groups.set(t[0], new Set(parseIdList(t[2])));
  }

  const rebarBeam = readRebarBeam(B["*REBAR-BEAM"] || [], L);
  const rebarCol = readRebarCol(B["*REBAR-COLUMN"] || [], L);

  let dgn = "";
  for (const l of B["*DGN-CONC"] || []) { const m = /CODE\s*=\s*([^,]*)/i.exec(l); if (m) dgn = m[1].trim(); }

  if (!elems.length) warnings.push("요소(*ELEMENT)가 없습니다.");
  return { project, unitText, nodes, elems, mats, secs, thks, stories, storyAuto, groups, rebarBeam, rebarCol, dgn, warnings };
}

function storyOf(stories, e) {
  const n = stories.length;
  if (e.kind === "beam" || e.kind === "slab") {
    // 수평 부재: 가장 가까운 층 높이 (1 m 안), 아니면 아래층
    const z = (e.zmin + e.zmax) / 2;
    let best = -1, bd = 1.0;
    for (let i = 0; i < n; i++) { const d = Math.abs(stories[i].level - z); if (d < bd) { bd = d; best = i; } }
    if (best >= 0) return best;
  }
  // 기둥 · 벽 · 가새: 아래 끝이 속한 층 (층 높이 ≤ 아래 끝)
  let s = 0;
  for (let i = 0; i < n; i++) if (stories[i].level <= e.zmin + 0.1) s = i;
  return s;
}

function guessStories(elems) {
  const zs = new Map();
  for (const e of elems) if (e.kind === "beam" || e.kind === "slab") { const z = Math.round(((e.zmin + e.zmax) / 2) * 100) / 100; zs.set(z, (zs.get(z) || 0) + 1); }
  let lv = [...zs.entries()].filter(([, c]) => c >= 3).map(([z]) => z).sort((a, b) => a - b);
  const merged = [];
  for (const z of lv) if (!merged.length || z - merged[merged.length - 1] > 0.3) merged.push(z);
  const zmin = Math.min(...elems.map((e) => e.zmin));
  if (!merged.length || merged[0] - zmin > 0.3) merged.unshift(Math.round(zmin * 100) / 100);
  return merged.map((z, i) => ({ name: `L${i + 1}`, level: z }));
}

// 부재 하나의 정보 (화면 · 범례 · 부재검토 보내기에 같이 씀)
export function memberInfo(M, e) {
  const mat = M.mats.get(e.mat);
  const planar = e.n.length > 2;
  const sec = planar ? null : M.secs.get(e.pro);
  const thk = planar ? M.thks.get(e.pro) : null;
  let rebar = null;
  if (sec) rebar = e.kind === "col" ? M.rebarCol.get(sec.id) : M.rebarBeam.get(sec.id) || M.rebarCol.get(sec.id);
  return {
    id: e.id, kind: e.kind, story: M.stories[e.story] ? M.stories[e.story].name : "",
    secName: sec ? sec.name : thk ? thk.label : `#${e.pro}`, secLabel: sec ? sec.label : thk ? thk.label : "",
    b: sec ? sec.b : 0, h: sec ? sec.h : 0, t: thk ? thk.t : 0,
    matName: mat ? mat.name : `#${e.mat}`, matLabel: mat ? mat.label : `#${e.mat}`, fck: mat ? mat.fck : 0, fy: mat ? mat.fy : 0,
    rebar, len: e.len || 0, area: e.area || 0, nodes: e.n,
  };
}
