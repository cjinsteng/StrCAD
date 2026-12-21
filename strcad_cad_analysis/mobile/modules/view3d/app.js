// StrCAD 모듈 — 3D View (view3d) : MIDAS Gen MGT 모델 보기
// 앱 기능은 STR (../_shared/host.js). 3D 는 three.js (vendor/three.min.js), MGT 읽기는 mgt.js
//
// 이 파일 차례 (찾기 쉽게):
//   1. 설정 · 공용            S(설정), saveS(), esc(), $()
//   2. 최근 파일 (IndexedDB)  DB.list/put/get/del, showRecent()
//   3. 파일 열기               openFile(), loadText(), showModel()
//   4. 3D 장면 만들기          initGL(), buildScene(), frameBasis()
//   5. 색 기준 · 범례          computeColors(), applyColors(), drawLegend(), analyzeChanges()
//   6. 보이기 · 층 띄우기      applyVisibility(), applyDraw(), zOff()
//   7. 카메라 · 터치 조작       updCam(), setView(), fit(), 포인터 이벤트
//   8. 부재 고르기             pick(), select(), drawSelection()
//   9. 이름 표시 (평면)        drawLabels()
//  10. 화면 (왼쪽 층 · 오른쪽 정보 · 찾기)  renderStories(), renderKinds(), renderInfo(), find()
"use strict";
import * as THREE from "./vendor/three.min.js";
import { decodeMGT, parseMGT, parseIdList, memberInfo, KIND_NAME, KIND_ORDER } from "./mgt.js";

/* ───────── 1. 설정 · 공용 ───────── */
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const isPhone = () => matchMedia("(max-width: 760px)").matches;
const LSK = "view3d.settings";
const S = Object.assign({ mode: "all", color: "kind", draw: isPhone() ? "line" : "solid", labels: false, vup: true, vdn: false, leftOpen: true, rightOpen: true }, (() => { try { return JSON.parse(localStorage.getItem(LSK)) || {}; } catch (e) { return {}; } })());
const saveS = () => { try { localStorage.setItem(LSK, JSON.stringify({ mode: S.mode, color: S.color, draw: S.draw, labels: S.labels, vup: S.vup, vdn: S.vdn, leftOpen: S.leftOpen, rightOpen: S.rightOpen })); } catch (e) { /* 저장 못 해도 동작 */ } };
const mm = (v) => Math.round(v * 1000);
const fmt = (v, d = 2) => (Math.round(v * 10 ** d) / 10 ** d).toFixed(d);

const KIND_COLOR = { col: "#f59e0b", beam: "#38bdf8", brace: "#c084fc", wall: "#94a3b8", slab: "#4ade80" };
const PALETTE = ["#60a5fa", "#f59e0b", "#34d399", "#f472b6", "#a78bfa", "#facc15", "#22d3ee", "#fb7185", "#a3e635", "#fb923c", "#2dd4bf", "#e879f9", "#93c5fd", "#fcd34d", "#6ee7b7", "#f9a8d4"];
const GREY = "#64748b", DIM = "#334155";
const palColor = (i) => (i < PALETTE.length ? PALETTE[i] : `hsl(${(i * 137.5) % 360}, 70%, 62%)`);
const COLOR_NAME = { kind: "부재 종류", sec: "단면", mat: "재료 · 강도", thk: "두께", rebar: "배근", change: "아래층과 비교" };

let M = null;              // 읽은 모델 (mgt.js parseMGT)
let INFO = [];             // 요소별 memberInfo
let curFile = null;        // {id, name}
const view = { storyOn: [], kindOn: { col: true, beam: true, brace: true, wall: true, slab: true }, cur: 0, sel: new Set(), keys: [], legend: [], change: null };

(function who() {
  const u = STR.user();
  $("who").textContent = u ? `${u.name} · ${STR.planText()}` : "";
  if (STR.standalone) document.body.insertAdjacentHTML("beforeend", '<div class="m-dev">개발 모드 (브라우저)</div>');
})();

/* ───────── 2. 최근 파일 (IndexedDB strcad-view3d) ───────── */
const DB = {
  _db: null,
  open() {
    if (this._db) return Promise.resolve(this._db);
    return new Promise((res, rej) => {
      const r = indexedDB.open("strcad-view3d", 1);
      r.onupgradeneeded = () => r.result.createObjectStore("files", { keyPath: "id", autoIncrement: true });
      r.onsuccess = () => res((this._db = r.result));
      r.onerror = () => rej(r.error);
    });
  },
  async tx(mode, fn) {
    const db = await this.open();
    return new Promise((res, rej) => {
      const t = db.transaction("files", mode), st = t.objectStore("files");
      const r = fn(st);
      t.oncomplete = () => res(r && "result" in r ? r.result : undefined);
      t.onerror = () => rej(t.error);
    });
  },
  async list() {
    const all = await this.tx("readonly", (st) => st.getAll());
    return (all || []).map(({ id, name, size, savedAt }) => ({ id, name, size, savedAt })).sort((a, b) => b.savedAt - a.savedAt);
  },
  get(id) { return this.tx("readonly", (st) => st.get(id)); },
  del(id) { return this.tx("readwrite", (st) => st.delete(id)); },
  async put(name, text) {
    const old = (await this.list()).filter((f) => f.name === name);
    for (const f of old) await this.del(f.id);
    const id = await this.tx("readwrite", (st) => st.add({ name, size: text.length, savedAt: Date.now(), text }));
    const rest = (await this.list()).slice(8);                  // 최근 8개만 남김
    for (const f of rest) await this.del(f.id);
    return id;
  },
};

async function showRecent() {
  let list = [];
  try { list = await DB.list(); } catch (e) { list = []; }
  $("recentCard").hidden = !list.length;
  $("recent").innerHTML = list.map((f) => `<div class="v3-rec"><button class="open" data-id="${f.id}">${esc(f.name)}<small>${new Date(f.savedAt).toLocaleString("ko-KR")} · ${(f.size / 1024).toFixed(0)} KB</small></button><button class="del" data-del="${f.id}" aria-label="지우기">✕</button></div>`).join("");
  return list;
}
$("recent").addEventListener("click", async (ev) => {
  const o = ev.target.closest("[data-id]"), d = ev.target.closest("[data-del]");
  if (d) { await DB.del(+d.dataset.del); showRecent(); return; }
  if (o) { const f = await DB.get(+o.dataset.id); if (f) loadText(f.text, f.name, f.id); }
});

/* ───────── 3. 파일 열기 ───────── */
const openPicker = () => { $("fileInput").value = ""; $("fileInput").click(); };
$("btnOpen").onclick = openPicker;
$("btnOpen2").onclick = openPicker;
$("fileInput").addEventListener("change", (ev) => { const f = ev.target.files && ev.target.files[0]; if (f) openFile(f); });
document.addEventListener("dragover", (ev) => ev.preventDefault());
document.addEventListener("drop", (ev) => { ev.preventDefault(); const f = ev.dataTransfer.files && ev.dataTransfer.files[0]; if (f) openFile(f); });

async function openFile(file) {
  if (!/\.mgt$/i.test(file.name)) STR.toast("MGT 파일이 아닌 것 같습니다 — 읽어 봅니다");
  const text = decodeMGT(await file.arrayBuffer());
  let id = null;
  if (STR.canWork()) { try { id = await DB.put(file.name, text); showRecent(); } catch (e) { /* 저장 실패해도 보기는 됨 */ } }
  else STR.toast("뷰어 상태라 기기에 저장하지 않고 보기만 합니다");
  loadText(text, file.name, id);
}

function loadText(text, name, id) {
  $("busy").hidden = false;
  setTimeout(() => {
    try {
      const m = parseMGT(text);
      if (!m.elems.length) { STR.toast("요소가 없는 MGT 입니다 (*NODE · *ELEMENT 확인)"); return; }
      M = m; curFile = { id, name };
      try { if (id != null) localStorage.setItem("view3d.last", String(id)); } catch (e) { /* 무시 */ }
      showModel();
      if (m.warnings.length) STR.toast(m.warnings[0], 3500);
    } catch (e) {
      console.warn(e);
      STR.toast("MGT 를 읽지 못했습니다: " + e.message, 4000);
    } finally { $("busy").hidden = true; }
  }, 30);
}

function showModel() {
  INFO = M.elems.map((e) => memberInfo(M, e));
  view.storyOn = M.stories.map(() => true);
  view.cur = Math.min(view.cur, M.stories.length - 1);
  if (!M.stories[view.cur] || !M.stories[view.cur].count) view.cur = Math.max(0, M.stories.findIndex((s) => s.count > 0));
  view.sel.clear();
  view.change = analyzeChanges();
  $("fileName").textContent = (M.project ? M.project + " · " : "") + curFile.name;
  for (const id of ["bar", "left", "stage", "right"]) $(id).classList.remove("hidden");
  $("empty").classList.add("hidden");
  if (isPhone()) { $("left").classList.add("closed"); $("right").classList.add("closed"); }
  initGL();
  resize();
  buildScene();
  renderStories(); renderKinds(); renderModelInfo(); syncBar();
  applyDraw(); applyColors(); applyVisibility();
  setView(S.mode === "plan" ? "top" : "iso", true);
  renderInfo();
}

/* ───────── 4. 3D 장면 ───────── */
let renderer, scene, persp, ortho, cam, root, selRoot, boxGeo, mats, origin = [0, 0, 0];
let groups = [];             // [{story, kind, frames:[idx], plates:[idx], root, line, solid, mesh, edge, vStart}]
const slotOf = { g: [], j: [] };

function initGL() {
  if (renderer) return;
  const cv = $("cv");
  renderer = new THREE.WebGLRenderer({ canvas: cv, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  scene = new THREE.Scene();
  scene.background = new THREE.Color("#0b1220");
  persp = new THREE.PerspectiveCamera(45, 1, 0.1, 10000);
  ortho = new THREE.OrthographicCamera(-1, 1, 1, -1, -10000, 10000);
  cam = persp;
  scene.add(new THREE.AmbientLight(0xffffff, 1.6));
  const d1 = new THREE.DirectionalLight(0xffffff, 1.6); d1.position.set(1, -1.5, 2); scene.add(d1);
  const d2 = new THREE.DirectionalLight(0xffffff, 0.6); d2.position.set(-1, 1, 0.5); scene.add(d2);
  boxGeo = new THREE.BoxGeometry(1, 1, 1);
  mats = {
    line: new THREE.LineBasicMaterial({ vertexColors: true }),
    solid: new THREE.MeshLambertMaterial({ color: 0xffffff }),
    wall: new THREE.MeshLambertMaterial({ vertexColors: true, transparent: true, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 }),
    slab: new THREE.MeshLambertMaterial({ vertexColors: true, transparent: true, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 }),
    edge: new THREE.LineBasicMaterial({ color: 0x94a3b8, transparent: true, opacity: 0.45 }),
    sel: new THREE.LineBasicMaterial({ color: 0xfde047, depthTest: false, transparent: true }),
  };
  new ResizeObserver(() => resize()).observe($("stage"));
  bindPointer();
}

function resize() {
  if (!renderer) return;
  const st = $("stage"), w = st.clientWidth || 1, h = st.clientHeight || 1;
  renderer.setSize(w, h, false);
  const lc = $("lbl"), dpr = Math.min(window.devicePixelRatio || 1, 2);
  lc.width = w * dpr; lc.height = h * dpr;
  updCam();
}

function disposeTree(o) {
  o.traverse((c) => { if (c.geometry && c.geometry !== boxGeo) c.geometry.dispose(); if (c.isInstancedMesh) c.dispose(); });
}

const P = (nid) => { const p = M.nodes.get(nid); return [p[0] - origin[0], p[1] - origin[1], p[2] - origin[2]]; };

// 부재 축 (MIDAS 규칙): x = i→j, 수직 부재는 z 를 전체 X 에서 β 만큼, 아니면 z 가 연직면 안 (위쪽)
function frameBasis(a, b, beta) {
  const x = new THREE.Vector3(b[0] - a[0], b[1] - a[1], b[2] - a[2]);
  const L = x.length() || 1e-6; x.divideScalar(L);
  let y, z;
  if (Math.hypot(x.x, x.y) < 1e-3) { z = new THREE.Vector3(1, 0, 0); y = new THREE.Vector3().crossVectors(z, x).normalize(); }
  else { y = new THREE.Vector3().crossVectors(new THREE.Vector3(0, 0, 1), x).normalize(); z = new THREE.Vector3().crossVectors(x, y).normalize(); }
  if (beta) {
    const r = (beta * Math.PI) / 180, c = Math.cos(r), s = Math.sin(r);
    const y2 = y.clone().multiplyScalar(c).addScaledVector(z, s), z2 = z.clone().multiplyScalar(c).addScaledVector(y, -s);
    y = y2; z = z2;
  }
  return { x, y, z, L };
}

function buildScene() {
  if (root) { scene.remove(root); disposeTree(root); }
  if (selRoot) { scene.remove(selRoot); disposeTree(selRoot); selRoot = null; }
  root = new THREE.Group(); scene.add(root);
  // 좌표가 크면 정밀도가 떨어지므로 모델 가운데를 원점으로
  let mn = [Infinity, Infinity, Infinity], mx = [-Infinity, -Infinity, -Infinity];
  for (const e of M.elems) for (const n of e.n) { const p = M.nodes.get(n); for (let k = 0; k < 3; k++) { if (p[k] < mn[k]) mn[k] = p[k]; if (p[k] > mx[k]) mx[k] = p[k]; } }
  origin = [(mn[0] + mx[0]) / 2, (mn[1] + mx[1]) / 2, mn[2]];

  const map = new Map();
  groups = [];
  slotOf.g = new Int32Array(M.elems.length); slotOf.j = new Int32Array(M.elems.length);
  M.elems.forEach((e, i) => {
    const key = e.story + "|" + e.kind;
    let g = map.get(key);
    if (!g) { g = { story: e.story, kind: e.kind, frames: [], plates: [] }; map.set(key, g); g.gi = groups.length; groups.push(g); }
    const arr = e.n.length === 2 ? g.frames : g.plates;
    slotOf.g[i] = g.gi; slotOf.j[i] = arr.length; arr.push(i);
  });

  const m4 = new THREE.Matrix4();
  for (const g of groups) {
    g.root = new THREE.Group(); root.add(g.root);
    if (g.frames.length) {
      const n = g.frames.length, pos = new Float32Array(n * 6);
      g.solid = new THREE.InstancedMesh(boxGeo, mats.solid, n);
      g.frames.forEach((idx, j) => {
        const e = M.elems[idx], a = P(e.n[0]), b = P(e.n[1]), inf = INFO[idx];
        pos.set(a, j * 6); pos.set(b, j * 6 + 3);
        const { x, y, z, L } = frameBasis(a, b, e.angle);
        const B = Math.max(inf.b || 0.1, 0.03), H = Math.max(inf.h || 0.1, 0.03);
        m4.makeBasis(x.multiplyScalar(L), y.multiplyScalar(B), z.multiplyScalar(H));
        m4.setPosition((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2);
        g.solid.setMatrixAt(j, m4);
        g.solid.setColorAt(j, new THREE.Color(1, 1, 1));
      });
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
      geo.setAttribute("color", new THREE.BufferAttribute(new Float32Array(n * 6), 3));
      g.line = new THREE.LineSegments(geo, mats.line);
      g.solid.computeBoundingSphere();
      g.root.add(g.line, g.solid);
    }
    if (g.plates.length) {
      let nv = 0, ne = 0;
      g.vStart = [];
      for (const idx of g.plates) { const k = M.elems[idx].n.length; g.vStart.push([nv, k === 4 ? 6 : 3]); nv += k === 4 ? 6 : 3; ne += k * 2; }
      const pos = new Float32Array(nv * 3), epos = new Float32Array(ne * 3);
      let vi = 0, ei = 0;
      for (const idx of g.plates) {
        const q = M.elems[idx].n.map(P);
        const tris = q.length === 4 ? [q[0], q[1], q[2], q[0], q[2], q[3]] : [q[0], q[1], q[2]];
        for (const p of tris) { pos.set(p, vi); vi += 3; }
        for (let k = 0; k < q.length; k++) { epos.set(q[k], ei); epos.set(q[(k + 1) % q.length], ei + 3); ei += 6; }
      }
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
      geo.setAttribute("color", new THREE.BufferAttribute(new Float32Array(nv * 3), 3));
      geo.computeVertexNormals();
      g.mesh = new THREE.Mesh(geo, g.kind === "slab" ? mats.slab : mats.wall);
      const eg = new THREE.BufferGeometry(); eg.setAttribute("position", new THREE.BufferAttribute(epos, 3));
      g.edge = new THREE.LineSegments(eg, mats.edge);
      g.root.add(g.mesh, g.edge);
    }
    // 기둥 · 벽 · 가새: 층 띄우기에서 '위층 바닥 쪽'에도 그릴 둘째 묶음 (도형 · 색은 같이 씀)
    if (VERT.has(g.kind)) {
      g.root2 = new THREE.Group(); g.root2.visible = false; root.add(g.root2);
      if (g.line) {
        g.line2 = new THREE.LineSegments(g.line.geometry, mats.line);
        g.solid2 = new THREE.InstancedMesh(boxGeo, mats.solid, g.frames.length);
        g.solid2.instanceMatrix = g.solid.instanceMatrix; g.solid2.instanceColor = g.solid.instanceColor;
        g.solid2.boundingSphere = g.solid.boundingSphere;
        g.root2.add(g.line2, g.solid2);
      }
      if (g.mesh) g.root2.add(new THREE.Mesh(g.mesh.geometry, g.mesh.material), new THREE.LineSegments(g.edge.geometry, mats.edge));
    }
  }
}

/* ───────── 5. 색 기준 · 범례 ───────── */
// 아래층의 같은 자리 부재와 비교 → 요소별 {cls, prev}
function analyzeChanges() {
  const N = M.elems.length, cls = new Array(N).fill("base"), prev = new Int32Array(N).fill(-1);
  const r = (v) => Math.round(v / 0.05);
  const posKey = (e) => {
    const p = e.n.map((n) => M.nodes.get(n));
    if (e.kind === "col") { const lo = p[0][2] <= p[1][2] ? p[0] : p[1]; return `c${r(lo[0])},${r(lo[1])}`; }
    const cx = p.reduce((s, q) => s + q[0], 0) / p.length, cy = p.reduce((s, q) => s + q[1], 0) / p.length;
    return `${e.kind}${r(cx)},${r(cy)}`;
  };
  const by = M.stories.map(() => new Map());
  M.elems.forEach((e, i) => { const k = posKey(e); if (!by[e.story].has(k)) by[e.story].set(k, i); e._pk = k; });
  const trans = M.stories.map(() => new Map());   // 층별 "보 -1G3 → RG1" 개수
  M.elems.forEach((e, i) => {
    if (e.story === 0) return;
    const j = by[e.story - 1].get(e._pk);
    if (j == null) { cls[i] = "new"; return; }
    prev[i] = j;
    const a = INFO[j], b = INFO[i];
    const ds = a.secName !== b.secName && (a.secLabel !== b.secLabel || !b.secLabel), dm = a.matName !== b.matName;
    cls[i] = ds && dm ? "both" : ds ? "sec" : dm ? "mat" : "same";
    if (ds || dm) {
      const t = `${KIND_NAME[e.kind]}|${ds ? `${a.secName} → ${b.secName}` : ""}${ds && dm ? " · " : ""}${dm ? `${a.matName} → ${b.matName}` : ""}`;
      trans[e.story].set(t, (trans[e.story].get(t) || 0) + 1);
    }
  });
  return { cls, prev, trans };
}
const CHG = {
  both: ["단면 · 강도 바뀜", "#ef4444"], sec: ["단면 바뀜", "#f97316"], mat: ["강도 바뀜", "#eab308"],
  same: ["아래층과 같음", "#475569"], new: ["아래층에 없는 자리", "#3b4a63"], base: ["맨 아래층", "#334155"],
};

function keyOf(i) {
  const e = M.elems[i], f = INFO[i], planar = e.n.length > 2;
  switch (S.color) {
    case "kind": return [e.kind, KIND_NAME[e.kind], KIND_COLOR[e.kind]];
    case "sec": return [(planar ? "t:" : "s:") + f.secName, f.secName + (f.secLabel && f.secLabel !== f.secName ? ` (${f.secLabel})` : ""), null];
    case "mat": return ["m:" + f.matName, f.matLabel, null];
    case "thk": return planar ? ["t:" + f.secName, `${KIND_NAME[e.kind]} ${f.secName}`, null] : ["-", "보 · 기둥 (두께 없음)", DIM];
    case "rebar":
      if (planar) return ["-", "벽 · 슬래브", DIM];
      if (!f.rebar) return ["none", "배근 자료 없음", GREY];
      return [`r:${e.kind === "col" ? "c" : "b"}:${f.rebar.short}`, `${e.kind === "col" ? "기둥" : "보"} ${f.rebar.short}`, null];
    case "change": { const c = view.change.cls[i]; return ["c:" + c, CHG[c][0], CHG[c][1]]; }
  }
  return ["-", "-", GREY];
}

function computeColors() {
  const N = M.elems.length, stat = new Map();
  view.keys = new Array(N);
  for (let i = 0; i < N; i++) {
    const [k, label, fixed] = keyOf(i);
    view.keys[i] = k;
    let s = stat.get(k);
    if (!s) { s = { key: k, label, fixed, n: 0, stories: new Set() }; stat.set(k, s); }
    s.n++; s.stories.add(M.elems[i].story);
  }
  let list = [...stat.values()];
  if (S.color === "kind") list.sort((a, b) => KIND_ORDER.indexOf(a.key) - KIND_ORDER.indexOf(b.key));
  else if (S.color === "change") { const o = Object.keys(CHG); list.sort((a, b) => o.indexOf(a.key.slice(2)) - o.indexOf(b.key.slice(2))); }
  else list.sort((a, b) => (!!a.fixed - !!b.fixed) || b.n - a.n || a.label.localeCompare(b.label, "ko", { numeric: true }));
  let pi = 0;
  for (const s of list) { s.color = s.fixed || palColor(pi++); s.c = new THREE.Color(s.color); }
  view.legend = list;
  const byKey = new Map(list.map((s) => [s.key, s]));
  return view.keys.map((k) => byKey.get(k).c);
}

function applyColors() {
  const cols = computeColors();
  for (const g of groups) {
    if (g.line) {
      const ca = g.line.geometry.attributes.color;
      g.frames.forEach((idx, j) => { const c = cols[idx]; ca.setXYZ(j * 2, c.r, c.g, c.b); ca.setXYZ(j * 2 + 1, c.r, c.g, c.b); g.solid.setColorAt(j, c); });
      ca.needsUpdate = true; g.solid.instanceColor.needsUpdate = true;
    }
    if (g.mesh) {
      const ca = g.mesh.geometry.attributes.color;
      g.plates.forEach((idx, j) => { const c = cols[idx], [s, n] = g.vStart[j]; for (let v = s; v < s + n; v++) ca.setXYZ(v, c.r, c.g, c.b); });
      ca.needsUpdate = true;
    }
  }
  drawLegend();
  req();
}

function storyRange(set) {
  const idx = [...set].sort((a, b) => a - b), runs = [];
  for (const i of idx) { const r = runs[runs.length - 1]; if (r && r[1] === i - 1) r[1] = i; else runs.push([i, i]); }
  const nm = (i) => M.stories[i].name;
  return runs.map(([a, b]) => (a === b ? nm(a) : `${nm(a)}~${nm(b)}`)).join(", ");
}

let legendOpen = true, legendAll = false;
function drawLegend() {
  const L = view.legend, max = legendAll ? L.length : 12;
  const rows = L.slice(0, legendOpen ? max : 0).map((s, k) => `<button class="lg" data-k="${k}"><i style="background:${s.color}"></i><span>${esc(s.label)}</span><span class="r">${esc(M.stories.length > 1 ? storyRange(s.stories) : "")}</span><span class="n">${s.n}</span></button>`).join("");
  $("legend").innerHTML = `<div class="lg-t">${esc(COLOR_NAME[S.color])} · ${L.length}가지<span class="sp"></span><button class="lg-fold" data-fold>${legendOpen ? "접기" : "펴기"}</button></div>${rows}` +
    (legendOpen && L.length > 12 ? `<button class="lg-fold" data-all>${legendAll ? "줄이기" : `더 보기 (${L.length - 12})`}</button>` : "");
}
$("legend").addEventListener("click", (ev) => {
  if (ev.target.closest("[data-fold]")) { legendOpen = !legendOpen; drawLegend(); return; }
  if (ev.target.closest("[data-all]")) { legendAll = !legendAll; drawLegend(); return; }
  const b = ev.target.closest("[data-k]");
  if (!b) return;
  const s = view.legend[+b.dataset.k], ids = [];
  view.keys.forEach((k, i) => { if (k === s.key && isVisible(i)) ids.push(i); });
  select(ids.length ? ids : view.keys.map((k, i) => (k === s.key ? i : -1)).filter((i) => i >= 0), true);
});

/* ───────── 6. 보이기 · 그리기 방식 · 층 띄우기 ───────── */
const VERT = new Set(["col", "wall", "brace"]);
function storyShown(s) { return S.mode === "one" || S.mode === "plan" ? s === view.cur : !!view.storyOn[s]; }
// 층 띄우기에서 수직재(기둥 · 벽 · 가새, 층 s 에서 s+1 까지)를 어느 바닥과 같이 띄울지
//   vup = 바닥 s 의 '위 수직재'로 (아래 바닥과 같이), vdn = 바닥 s+1 의 '아래 수직재'로 (위 바닥과 같이) — 둘 다면 두 번 그림
function copies(i) {
  const e = M.elems[i];
  if (!view.kindOn[e.kind]) return [];
  if (S.mode !== "explode" || !VERT.has(e.kind)) return storyShown(e.story) ? [zOff(e.story)] : [];
  const out = [], up = e.story + 1, top = up >= M.stories.length;
  if (S.vup && storyShown(e.story)) out.push(zOff(e.story));
  if (S.vdn && (top ? storyShown(e.story) : storyShown(up))) out.push(zOff(up));
  return out;
}
function isVisible(i) { return copies(i).length > 0; }
function zOff(s) {
  if (S.mode !== "explode" || M.stories.length < 2) return 0;
  const st = M.stories, hs = (st[st.length - 1].level - st[0].level) / (st.length - 1) || 3;
  return s * Math.max(hs * 2, 4);   // 층 사이를 층고만큼 더 벌림
}
function applyVisibility() {
  const ex = S.mode === "explode";
  for (const g of groups) {
    const on = view.kindOn[g.kind], up = g.story + 1, top = up >= M.stories.length;
    g.root.visible = on && storyShown(g.story) && (!ex || !g.root2 || S.vup);
    g.root.position.z = zOff(g.story);
    if (g.root2) { g.root2.visible = ex && on && S.vdn && (top ? storyShown(g.story) : storyShown(up)); g.root2.position.z = zOff(up); }
  }
  drawSelection();
  req();
}
function applyDraw() {
  const solid = S.draw === "solid";
  for (const g of groups) { if (g.line) { g.line.visible = !solid; g.solid.visible = solid; } if (g.line2) { g.line2.visible = !solid; g.solid2.visible = solid; } }
  mats.wall.opacity = solid ? 0.82 : 0.3; mats.wall.depthWrite = solid;
  mats.slab.opacity = solid ? 0.6 : 0.22; mats.slab.depthWrite = false;
  mats.edge.opacity = solid ? 0.3 : 0.5;
  mats.wall.needsUpdate = mats.slab.needsUpdate = true;
  drawSelection();
  req();
}

/* ───────── 7. 카메라 · 터치 조작 ───────── */
const ctl = { target: new THREE.Vector3(), dist: 50, theta: -Math.PI / 3, phi: Math.PI / 3, r: 20 };
const FOV = 45;
function updCam() {
  if (!renderer) return;
  const st = $("stage"), w = st.clientWidth || 1, h = st.clientHeight || 1, asp = w / h;
  const sp = Math.sin(ctl.phi), cp = Math.cos(ctl.phi), ct = Math.cos(ctl.theta), stt = Math.sin(ctl.theta);
  const pos = new THREE.Vector3(sp * ct, sp * stt, cp).multiplyScalar(ctl.dist).add(ctl.target);
  const up = new THREE.Vector3(-cp * ct, -cp * stt, sp);
  cam = S.mode === "plan" ? ortho : persp;
  for (const c of [persp, ortho]) { c.position.copy(pos); c.up.copy(up); c.lookAt(ctl.target); }
  persp.aspect = asp; persp.near = Math.max(ctl.dist / 500, 0.01); persp.far = ctl.dist * 20 + ctl.r * 20; persp.updateProjectionMatrix();
  const hh = ctl.dist * Math.tan((FOV * Math.PI) / 360);
  Object.assign(ortho, { left: -hh * asp, right: hh * asp, top: hh, bottom: -hh, near: -ctl.dist * 50 - ctl.r * 10, far: ctl.dist * 50 + ctl.r * 10 });
  ortho.updateProjectionMatrix();
  req();
}

let rq = false;
function req() { if (rq || !renderer) return; rq = true; requestAnimationFrame(() => { rq = false; renderer.render(scene, cam); drawLabels(); }); }

function setView(v, refit) {
  if (S.mode === "plan" && v !== "top") v = "top";
  const T = { iso: [-Math.PI / 3, Math.PI / 3.2], top: [-Math.PI / 2, 1e-4], front: [-Math.PI / 2, Math.PI / 2], side: [0, Math.PI / 2] }[v];
  ctl.theta = T[0]; ctl.phi = T[1];
  if (refit) fit(); else updCam();
}

function visiblePoints(ids) {
  const pts = [];
  const list = ids || M.elems.map((e, i) => i).filter(isVisible);
  for (const i of list) { const e = M.elems[i], zs = copies(i); for (const dz of zs.length ? zs : [zOff(e.story)]) for (const n of e.n) { const p = P(n); p[2] += dz; pts.push(p); } }
  return pts;
}
function fit(ids) {
  const pts = visiblePoints(ids);
  if (!pts.length) { updCam(); return; }
  const box = new THREE.Box3();
  for (const p of pts) box.expandByPoint(new THREE.Vector3(p[0], p[1], p[2]));
  const c = box.getCenter(new THREE.Vector3()), r = Math.max(box.getSize(new THREE.Vector3()).length() / 2, ids && ids.length < 4 ? 6 : 1);   // 부재 하나는 주변도 조금 보이게
  ctl.target.copy(c); ctl.r = r;
  const st = $("stage"), asp = (st.clientWidth || 1) / (st.clientHeight || 1), t = Math.tan((FOV * Math.PI) / 360);
  const tt = t * Math.min(1, asp);
  ctl.dist = S.mode === "plan" ? (r / tt) * 0.95 : (r / Math.sin(Math.atan(tt))) * 1.12;   // 원근: 공 전체가 화면 안에
  updCam();
}

function bindPointer() {
  const el = $("stage"), pts = new Map();
  let down = null, moved = false, lastTap = 0, lastTapXY = [0, 0], pinch = null;
  const hideHint = () => { $("hint").style.opacity = "0"; };
  el.addEventListener("contextmenu", (e) => e.preventDefault());
  el.addEventListener("pointerdown", (e) => {
    if (e.target.closest(".v3-legend, .v3-storybar, .v3-tgl")) return;
    el.setPointerCapture(e.pointerId);
    pts.set(e.pointerId, [e.clientX, e.clientY]);
    if (pts.size === 1) { down = { x: e.clientX, y: e.clientY, t: performance.now(), btn: e.button, shift: e.shiftKey }; moved = false; }
    if (pts.size === 2) { pinch = pinchState(); moved = true; }
  });
  el.addEventListener("pointermove", (e) => {
    if (!pts.has(e.pointerId)) return;
    const old = pts.get(e.pointerId);
    pts.set(e.pointerId, [e.clientX, e.clientY]);
    if (pts.size === 1 && down) {
      const dx = e.clientX - old[0], dy = e.clientY - old[1];
      if (!moved && Math.hypot(e.clientX - down.x, e.clientY - down.y) < 6) return;
      moved = true; hideHint();
      if (S.mode === "plan" || down.btn === 2 || down.btn === 1 || down.shift) pan(dx, dy);
      else { ctl.theta -= dx * 0.008; ctl.phi = Math.min(Math.PI - 0.01, Math.max(0.01, ctl.phi - dy * 0.008)); updCam(); }
    } else if (pts.size === 2 && pinch) {
      const p2 = pinchState();
      if (p2.d > 0 && pinch.d > 0) ctl.dist *= pinch.d / p2.d;
      pan(p2.mx - pinch.mx, p2.my - pinch.my);
      pinch = p2; hideHint();
    }
  });
  const end = (e) => {
    if (!pts.has(e.pointerId)) return;
    pts.delete(e.pointerId);
    if (pts.size < 2) pinch = null;
    if (pts.size === 0 && down && !moved && performance.now() - down.t < 600) {
      const now = performance.now();
      if (now - lastTap < 320 && Math.hypot(e.clientX - lastTapXY[0], e.clientY - lastTapXY[1]) < 30) { lastTap = 0; fit(view.sel.size ? [...view.sel] : null); }
      else { lastTap = now; lastTapXY = [e.clientX, e.clientY]; const i = pick(e.clientX, e.clientY); select(i >= 0 ? [i] : [], false); }
    }
    if (pts.size === 0) down = null;
  };
  el.addEventListener("pointerup", end);
  el.addEventListener("pointercancel", end);
  el.addEventListener("wheel", (e) => { e.preventDefault(); ctl.dist *= Math.exp(e.deltaY * 0.0012); hideHint(); updCam(); }, { passive: false });
  function pinchState() { const [a, b] = [...pts.values()]; return { d: Math.hypot(a[0] - b[0], a[1] - b[1]), mx: (a[0] + b[0]) / 2, my: (a[1] + b[1]) / 2 }; }
}
function pan(dx, dy) {
  const h = $("stage").clientHeight || 1, k = (2 * ctl.dist * Math.tan((FOV * Math.PI) / 360)) / h;
  const right = new THREE.Vector3().setFromMatrixColumn(cam.matrixWorld, 0), up = new THREE.Vector3().setFromMatrixColumn(cam.matrixWorld, 1);
  ctl.target.addScaledVector(right, -dx * k).addScaledVector(up, dy * k);
  updCam();
}

/* ───────── 8. 부재 고르기 ───────── */
function pick(cx, cy) {
  const rect = $("cv").getBoundingClientRect(), x = cx - rect.left, y = cy - rect.top, W = rect.width, H = rect.height;
  cam.updateMatrixWorld();
  const v = new THREE.Vector3();
  const scr = (p, dz) => { v.set(p[0], p[1], p[2] + dz).project(cam); return [(v.x + 1) / 2 * W, (1 - v.y) / 2 * H, v.z]; };
  const thr = isPhone() ? 22 : 14;
  let best = -1, bd = Infinity, bz = Infinity, plate = -1, pz = Infinity;
  for (let i = 0; i < M.elems.length; i++) {
    const e = M.elems[i];
    for (const dz of copies(i)) {
    if (e.n.length === 2) {
      const a = scr(P(e.n[0]), dz), b = scr(P(e.n[1]), dz);
      if (a[2] > 1 || b[2] > 1 || a[2] < -1 || b[2] < -1) continue;
      const ux = b[0] - a[0], uy = b[1] - a[1], ll = ux * ux + uy * uy;
      const t = ll ? Math.max(0, Math.min(1, ((x - a[0]) * ux + (y - a[1]) * uy) / ll)) : 0;
      const d = Math.hypot(a[0] + ux * t - x, a[1] + uy * t - y), z = a[2] + (b[2] - a[2]) * t;
      if (d < thr && (d < bd - 3 || (Math.abs(d - bd) <= 3 && z < bz))) { best = i; bd = d; bz = z; }
    } else {
      const q = e.n.map((n) => scr(P(n), dz));
      if (q.some((p) => p[2] > 1 || p[2] < -1)) continue;
      let inside = false;
      for (let a = 0, b = q.length - 1; a < q.length; b = a++) {
        if ((q[a][1] > y) !== (q[b][1] > y) && x < ((q[b][0] - q[a][0]) * (y - q[a][1])) / (q[b][1] - q[a][1]) + q[a][0]) inside = !inside;
      }
      if (inside) { const z = q.reduce((s, p) => s + p[2], 0) / q.length; if (z < pz) { pz = z; plate = i; } }
    }
    }
  }
  if (best >= 0 && (plate < 0 || bz <= pz + 0.002 || bd < thr * 0.6)) return best;
  return plate >= 0 ? plate : best;
}

function select(ids, doFit) {
  view.sel = new Set(ids);
  drawSelection();
  renderInfo();
  if (isPhone()) $("right").classList.toggle("closed", !view.sel.size);
  if (doFit && ids.length) fit(ids);
  req();
}

// 고른 부재를 노란 선(상자 · 테두리)으로, 늘 위에 보이게
function drawSelection() {
  if (!scene) return;
  if (selRoot) { scene.remove(selRoot); disposeTree(selRoot); selRoot = null; }
  if (!view.sel.size) return;
  const ids = [...view.sel].filter(isVisible).slice(0, 3000), out = [];
  const push = (p, q) => out.push(p[0], p[1], p[2], q[0], q[1], q[2]);
  for (const i of ids) for (const dz of copies(i)) {
    const e = M.elems[i], f = INFO[i];
    if (e.n.length === 2) {
      const a = P(e.n[0]), b = P(e.n[1]); a[2] += dz; b[2] += dz;
      const { x, y, z, L } = frameBasis(a, b, e.angle);
      const B = Math.max(f.b || 0.1, 0.1) / 2 + 0.03, H = Math.max(f.h || 0.1, 0.1) / 2 + 0.03;
      const c = [], o = new THREE.Vector3((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2);
      for (const sx of [-1, 1]) for (const sy of [-1, 1]) for (const sz of [-1, 1]) c.push(o.clone().addScaledVector(x, (sx * L) / 2).addScaledVector(y, sy * B).addScaledVector(z, sz * H).toArray());
      const E = [[0, 1], [2, 3], [4, 5], [6, 7], [0, 2], [1, 3], [4, 6], [5, 7], [0, 4], [1, 5], [2, 6], [3, 7]];
      for (const [p, q] of E) push(c[p], c[q]);
      if (S.draw === "line") push(a, b);
    } else {
      const q = e.n.map((n) => { const p = P(n); p[2] += dz; return p; });
      const cx = q.reduce((s, p) => s + p[0], 0) / q.length, cy = q.reduce((s, p) => s + p[1], 0) / q.length, cz = q.reduce((s, p) => s + p[2], 0) / q.length;
      for (let k = 0; k < q.length; k++) push(q[k], q[(k + 1) % q.length]);
      push(q[0], q[2]); if (q.length === 4) push(q[1], q[3]);
      void cx; void cy; void cz;
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(out), 3));
  selRoot = new THREE.LineSegments(geo, mats.sel);
  selRoot.renderOrder = 10;
  scene.add(selRoot);
}

/* ───────── 9. 이름 표시 (층 평면에서는 늘) ───────── */
function drawLabels() {
  const lc = $("lbl"), ctx = lc.getContext("2d"), dpr = lc.width / ($("stage").clientWidth || 1);
  ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, lc.width, lc.height);
  if (!M || !(S.labels || S.mode === "plan")) return;
  const W = lc.width / dpr, H = lc.height / dpr;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.font = "600 12px Pretendard, 'Noto Sans KR', sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
  const v = new THREE.Vector3(), boxes = [];
  const sel = view.sel;
  const order = M.elems.map((e, i) => i).filter(isVisible).sort((a, b) => (sel.has(b) - sel.has(a)));
  let drawn = 0;
  for (const i of order) {
    if (drawn > 900) break;
    const e = M.elems[i], dz = copies(i)[0], q = e.n.map(P);
    let px = 0, py = 0, pz = 0;
    if (e.kind === "col") { const top = q[0][2] > q[1][2] ? q[0] : q[1]; [px, py, pz] = top; }
    else { for (const p of q) { px += p[0]; py += p[1]; pz += p[2]; } px /= q.length; py /= q.length; pz /= q.length; }
    v.set(px, py, pz + dz).project(cam);
    if (v.z > 1 || v.z < -1) continue;
    const x = (v.x + 1) / 2 * W, y = (1 - v.y) / 2 * H;
    if (x < 0 || y < 0 || x > W || y > H) continue;
    const t = INFO[i].secName, w = ctx.measureText(t).width + 8, h = 16;
    const bx = [x - w / 2, y - h / 2, x + w / 2, y + h / 2];
    if (boxes.some((b) => bx[0] < b[2] && bx[2] > b[0] && bx[1] < b[3] && bx[3] > b[1])) continue;
    boxes.push(bx); drawn++;
    ctx.fillStyle = sel.has(i) ? "rgba(253,224,71,.95)" : "rgba(15,23,42,.78)";
    ctx.fillRect(bx[0], bx[1], w, h);
    ctx.fillStyle = sel.has(i) ? "#0f172a" : e.kind === "col" ? "#fcd34d" : e.n.length > 2 ? "#cbd5e1" : "#bae6fd";
    ctx.fillText(t, x, y + 0.5);
  }
}

/* ───────── 10. 화면: 도구 줄 · 왼쪽 층 · 오른쪽 정보 · 찾기 ───────── */
function syncBar() {
  for (const b of $("segMode").children) b.classList.toggle("on", b.dataset.mode === S.mode);
  for (const b of $("segDraw").children) b.classList.toggle("on", b.dataset.draw === S.draw);
  $("selColor").value = S.color;
  $("btnLabel").classList.toggle("on", S.labels || S.mode === "plan");
  $("vOpt").classList.toggle("hidden", S.mode !== "explode");
  $("btnVdn").classList.toggle("on", S.vdn); $("btnVup").classList.toggle("on", S.vup);
}
$("segMode").addEventListener("click", (ev) => {
  const b = ev.target.closest("[data-mode]"); if (!b) return;
  const was = S.mode; S.mode = b.dataset.mode; saveS(); syncBar();
  applyVisibility(); renderStories();
  if (S.mode === "plan") setView("top", true);
  else if (was === "plan") setView("iso", true);
  else fit();
});
$("vOpt").addEventListener("click", () => fit());
$("segDraw").addEventListener("click", (ev) => { const b = ev.target.closest("[data-draw]"); if (!b) return; S.draw = b.dataset.draw; saveS(); syncBar(); applyDraw(); });
$("selColor").addEventListener("change", () => { S.color = $("selColor").value; saveS(); legendAll = false; legendOpen = true; applyColors(); });
$("btnLabel").onclick = () => { if (S.mode === "plan") return STR.toast("층 평면에서는 이름을 늘 보여 줍니다"); S.labels = !S.labels; saveS(); syncBar(); req(); };
$("segView").addEventListener("click", (ev) => { const b = ev.target.closest("[data-view]"); if (b) setView(b.dataset.view, true); });
$("btnPanel").onclick = () => $("left").classList.toggle("closed");
$("btnVdn").onclick = () => { S.vdn = !S.vdn; if (!S.vdn && !S.vup) S.vup = true; saveS(); syncBar(); applyVisibility(); };
$("btnVup").onclick = () => { S.vup = !S.vup; if (!S.vdn && !S.vup) S.vdn = true; saveS(); syncBar(); applyVisibility(); };
// 양쪽 목록 접기 (탭 · PC). 휴대폰은 서랍 · 아래 카드라 그대로
function applyPanels() {
  const ph = isPhone();
  $("left").classList.toggle("fold", !ph && !S.leftOpen);
  $("right").classList.toggle("fold", !ph && !S.rightOpen);
  $("tglLeft").textContent = S.leftOpen ? "◀" : "▶ 층";
  $("tglRight").textContent = S.rightOpen ? "▶" : "정보 ◀";
  $("tglLeft").title = S.leftOpen ? "층 목록 접기" : "층 목록 펴기";
  $("tglRight").title = S.rightOpen ? "정보 접기" : "정보 펴기";
}
$("tglLeft").onclick = () => { S.leftOpen = !S.leftOpen; saveS(); applyPanels(); };
$("tglRight").onclick = () => { S.rightOpen = !S.rightOpen; saveS(); applyPanels(); };
applyPanels();

function setCur(i, refit) {
  view.cur = i;
  renderStories();
  if (S.mode === "one" || S.mode === "plan") { applyVisibility(); if (refit) fit(); }
  if (!view.sel.size) renderInfo();
}

function renderStories() {
  const st = M.stories, single = S.mode === "one" || S.mode === "plan";
  const rows = [];
  for (let i = st.length - 1; i >= 0; i--) {
    const s = st[i];
    rows.push(`<div class="v3-st${i === view.cur ? " cur" : ""}"><input type="checkbox" data-on="${i}" ${view.storyOn[i] ? "checked" : ""} ${single ? "disabled" : ""} aria-label="${esc(s.name)} 보이기"><button data-cur="${i}">${esc(s.name)} <small>${fmt(s.level)} m · ${s.count}개</small></button></div>`);
  }
  $("stories").innerHTML = rows.join("") + (M.storyAuto ? '<div class="m-muted" style="padding:4px">층 자료가 없어 높이로 추정</div>' : "");
  $("storyBar").innerHTML = rows.length ? st.map((s, i) => i).reverse().map((i) => `<button data-sb="${i}" class="${i === view.cur ? "cur" : ""}">${esc(st[i].name)}</button>`).join("") : "";
}
$("stories").addEventListener("change", (ev) => { const c = ev.target.closest("[data-on]"); if (!c) return; view.storyOn[+c.dataset.on] = c.checked; applyVisibility(); });
$("stories").addEventListener("click", (ev) => { const b = ev.target.closest("[data-cur]"); if (b) setCur(+b.dataset.cur, true); });
$("stAll").onclick = () => { view.storyOn = view.storyOn.map(() => true); renderStories(); applyVisibility(); };
$("stNone").onclick = () => { view.storyOn = view.storyOn.map(() => false); renderStories(); applyVisibility(); };

// 휴대폰 세로 층 막대: 누르거나 손가락으로 밀어서 층 바꾸기
(function storyBar() {
  const bar = $("storyBar");
  let drag = false;
  const at = (e) => { const b = document.elementFromPoint(e.clientX, e.clientY); const s = b && b.closest && b.closest("[data-sb]"); if (s && +s.dataset.sb !== view.cur) { if (S.mode === "all") { S.mode = "one"; saveS(); syncBar(); } setCur(+s.dataset.sb, true); } };
  bar.addEventListener("pointerdown", (e) => { drag = true; bar.setPointerCapture(e.pointerId); at(e); e.stopPropagation(); });
  bar.addEventListener("pointermove", (e) => { if (drag) at(e); });
  bar.addEventListener("pointerup", () => { drag = false; });
  bar.addEventListener("pointercancel", () => { drag = false; });
})();

function renderKinds() {
  const cnt = {};
  for (const e of M.elems) cnt[e.kind] = (cnt[e.kind] || 0) + 1;
  $("kinds").innerHTML = KIND_ORDER.filter((k) => cnt[k]).map((k) => `<button class="v3-chip${view.kindOn[k] ? " on" : ""}" data-kind="${k}"><i style="background:${KIND_COLOR[k]}"></i>${KIND_NAME[k]} ${cnt[k]}</button>`).join("");
}
$("kinds").addEventListener("click", (ev) => { const b = ev.target.closest("[data-kind]"); if (!b) return; view.kindOn[b.dataset.kind] = !view.kindOn[b.dataset.kind]; renderKinds(); applyVisibility(); });

function renderModelInfo() {
  const lines = [
    M.project && `프로젝트 ${esc(M.project)}`,
    `절점 ${M.nodes.size.toLocaleString()} · 요소 ${M.elems.length.toLocaleString()}`,
    `재료 ${M.mats.size} · 단면 ${M.secs.size} · 두께 ${M.thks.size}`,
    `층 ${M.stories.length} · 단위 ${esc(M.unitText)}`,
    M.dgn && `설계기준 ${esc(M.dgn)}`,
    ...M.warnings.map((w) => `<span style="color:#fbbf24">${esc(w)}</span>`),
  ].filter(Boolean);
  $("modelInfo").innerHTML = lines.join("<br>");
}

const tag = (k) => `<span class="v3-tag" style="background:${KIND_COLOR[k]}">${KIND_NAME[k]}</span>`;

function renderInfo() {
  if (!M) return;
  const ids = [...view.sel];
  const closeBtn = '<button class="v3-close" data-act="clear" aria-label="닫기">✕</button>';
  if (ids.length === 1) { $("info").innerHTML = memberHTML(ids[0], closeBtn); return; }
  if (ids.length > 1) {
    const by = new Map();
    for (const i of ids) { const k = `${M.elems[i].kind}|${INFO[i].secName}`; const r = by.get(k) || { kind: M.elems[i].kind, name: INFO[i].secName, size: INFO[i].secLabel, n: 0, st: new Set() }; r.n++; r.st.add(M.elems[i].story); by.set(k, r); }
    const rows = [...by.values()].sort((a, b) => b.n - a.n).slice(0, 40);
    $("info").innerHTML = `<h3>${ids.length}개 선택${closeBtn}</h3>
      <div class="v3-btns"><button class="m-btn" data-act="fitsel">선택 부재로 맞춤</button></div>
      <table class="v3-tbl"><tr><th>종류</th><th>단면</th><th>층</th><th class="n">개수</th></tr>
      ${rows.map((r) => `<tr><td>${KIND_NAME[r.kind]}</td><td><b>${esc(r.name)}</b><br><span class="m-muted">${esc(r.size)}</span></td><td>${esc(storyRange(r.st))}</td><td class="n">${r.n}</td></tr>`).join("")}</table>`;
    return;
  }
  $("info").innerHTML = storyHTML(view.cur, isPhone() ? closeBtn : "");
}

function memberHTML(i, closeBtn) {
  const e = M.elems[i], f = INFO[i], st = M.stories[e.story];
  const rows = [];
  const kv = (k, v) => rows.push(`<tr><th>${k}</th><td>${v}</td></tr>`);
  kv("층", `${esc(st.name)} <span class="m-muted">(${fmt(st.level)} m)</span>`);
  if (e.n.length === 2) {
    kv("단면", `<b>${esc(f.secName)}</b>${f.secLabel && f.secLabel !== f.secName ? ` · ${esc(f.secLabel)}` : ""}`);
    if (f.b && f.h) kv("크기", `b ${mm(f.b)} × h ${mm(f.h)} mm`);
    kv("길이", `${fmt(f.len, 3)} m`);
    if (e.angle) kv("회전(β)", `${e.angle}°`);
  } else {
    kv("두께", `<b>${esc(f.secName)}</b>`);
    kv("면적", `${fmt(f.area)} m²`);
  }
  kv("재료 · 강도", esc(f.matLabel));
  kv("절점", e.n.join(", "));
  const p0 = M.nodes.get(e.n[0]);
  kv("위치 (i)", `${fmt(p0[0])}, ${fmt(p0[1])}, ${fmt(p0[2])}`);
  let reb = "";
  const r = f.rebar;
  if (r && r.zones) {
    const nm = r.kind === "전단면" ? ["전단면"] : ["i 단", "중앙", "j 단"];
    const zs = r.kind === "전단면" ? [r.zones[0]] : r.zones;
    reb = `<div class="v3-sub">배근 (${esc(r.kind)})</div><table class="v3-tbl"><tr><th></th><th>상부</th><th>하부</th><th>스터럽</th></tr>${zs.map((z, k) => `<tr><td>${nm[k]}</td><td>${esc(z.top || "-")}</td><td>${esc(z.bot || "-")}</td><td>${esc(z.stir || "-")}</td></tr>`).join("")}</table>`;
  } else if (r) {
    reb = `<div class="v3-sub">배근</div><table class="v3-kv"><tr><th>주근</th><td>${esc(r.main || "-")}</td></tr><tr><th>띠철근</th><td>${esc(r.tieText || "-")} ${r.hoop === "SPIRAL" ? "(나선)" : ""}</td></tr>${r.cover ? `<tr><th>피복(중심)</th><td>${mm(r.cover)} mm</td></tr>` : ""}</table>`;
  } else if (e.n.length === 2) reb = '<div class="m-muted">MGT 에 이 단면의 배근 자료가 없습니다.</div>';
  let chg = "";
  if (view.change && view.change.prev[i] >= 0) {
    const j = view.change.prev[i], c = view.change.cls[i];
    if (c !== "same") chg = `<div class="v3-sub">아래층(${esc(M.stories[e.story - 1].name)})과 다름</div><div>${esc(INFO[j].secName)} · ${esc(INFO[j].matName)} → <b>${esc(f.secName)} · ${esc(f.matName)}</b></div>`;
  }
  return `<h3>${tag(e.kind)} #${e.id}${closeBtn}</h3>
    <table class="v3-kv">${rows.join("")}</table>${reb}${chg}
    <div class="v3-btns">
      <button class="m-btn" data-act="same">같은 단면 모두 보기</button>
      <button class="m-btn ok" data-act="review">부재검토로 보내기</button>
    </div>`;
}

function storyHTML(s, closeBtn) {
  const st = M.stories[s];
  if (!st) return "";
  const ids = M.elems.map((e, i) => i).filter((i) => M.elems[i].story === s);
  const kc = {}, secs = new Map(), matc = new Map();
  for (const i of ids) {
    const e = M.elems[i], f = INFO[i];
    kc[e.kind] = (kc[e.kind] || 0) + 1;
    const k = `${e.kind}|${f.secName}`;
    const r = secs.get(k) || { kind: e.kind, name: f.secName, size: f.secLabel, n: 0 }; r.n++; secs.set(k, r);
    matc.set(f.matLabel, (matc.get(f.matLabel) || 0) + 1);
  }
  const sr = [...secs.values()].sort((a, b) => KIND_ORDER.indexOf(a.kind) - KIND_ORDER.indexOf(b.kind) || b.n - a.n);
  const h = st.top != null ? `${fmt(st.top - st.level)} m` : "-";
  const tr = view.change ? [...view.change.trans[s].entries()].sort((a, b) => b[1] - a[1]) : [];
  return `<h3>${esc(st.name)} 층 요약 <small>레벨 ${fmt(st.level)} m · 층고 ${h}</small>${closeBtn}</h3>
    <div class="v3-btns">${KIND_ORDER.filter((k) => kc[k]).map((k) => `${tag(k)} ${kc[k]}`).join(" &nbsp;")}</div>
    <div class="m-muted">재료: ${[...matc.entries()].map(([k, n]) => `${esc(k)} ${n}`).join(", ") || "-"}</div>
    ${s > 0 ? `<div class="v3-sub">아래층(${esc(M.stories[s - 1].name)})과 바뀐 곳</div>${tr.length ? `<table class="v3-tbl">${tr.slice(0, 12).map(([t, n]) => { const [k, d] = t.split("|"); return `<tr><td>${esc(k)}</td><td>${esc(d)}</td><td class="n">${n}</td></tr>`; }).join("")}</table>` : '<div class="m-muted">같은 자리 부재의 단면 · 강도가 모두 같습니다.</div>'}` : ""}
    <div class="v3-sub">주요 단면 (눌러서 보기)</div>
    <table class="v3-tbl"><tr><th>종류</th><th>단면</th><th>크기</th><th class="n">개수</th></tr>
    ${sr.slice(0, 40).map((r) => `<tr class="click" data-sec="${esc(r.kind + "|" + r.name)}"><td>${KIND_NAME[r.kind]}</td><td><b>${esc(r.name)}</b></td><td>${esc(r.size === r.name ? "" : r.size)}</td><td class="n">${r.n}</td></tr>`).join("")}</table>
    ${sr.length > 40 ? `<div class="m-muted">… 외 ${sr.length - 40}개</div>` : ""}`;
}

$("info").addEventListener("click", (ev) => {
  const a = ev.target.closest("[data-act]"), r = ev.target.closest("[data-sec]");
  if (r) {
    const [k, name] = r.dataset.sec.split("|");
    const ids = M.elems.map((e, i) => i).filter((i) => M.elems[i].story === view.cur && M.elems[i].kind === k && INFO[i].secName === name);
    return select(ids, true);
  }
  if (!a) return;
  const one = view.sel.size === 1 ? [...view.sel][0] : -1;
  switch (a.dataset.act) {
    case "clear": select([], false); if (isPhone()) $("right").classList.add("closed"); break;
    case "fitsel": fit([...view.sel]); break;
    case "same": {
      if (one < 0) break;
      const f = INFO[one], k = M.elems[one].kind;
      const ids = M.elems.map((e, i) => i).filter((i) => INFO[i].secName === f.secName && M.elems[i].kind === k);
      if (ids.some((i) => !isVisible(i)) && (S.mode === "one" || S.mode === "plan")) { S.mode = "all"; saveS(); syncBar(); applyVisibility(); renderStories(); if (cam === ortho) setView("iso"); }
      select(ids, true);
      STR.toast(`${f.secName} — ${ids.length}개 (${storyRange(new Set(ids.map((i) => M.elems[i].story)))})`);
      break;
    }
    case "review": if (one >= 0) sendReview(one); break;
  }
});

// 부재검토로 보내기 — 앱에 STR.openModule 이 생기면 바로 열고, 아직 없으면 안내 (REQUESTS.md)
function sendReview(i) {
  const e = M.elems[i], f = INFO[i];
  const data = {
    from: "view3d", file: curFile && curFile.name, id: e.id, kind: e.kind, story: f.story,
    name: f.secName, b: mm(f.b), h: mm(f.h), t: mm(f.t), length: Math.round(f.len * 1000) / 1000,
    material: f.matName, fck: f.fck, fy: f.fy, rebar: f.rebar,
  };
  try { localStorage.setItem("view3d.lastMember", JSON.stringify(data)); } catch (err) { /* 무시 */ }
  if (typeof STR.openModule === "function") STR.openModule("review", data);
  else STR.toast("부재검토로 보내기는 앱 업데이트 후 됩니다 (메인에 요청해 둠)", 3000);
}

// 번호 찾기 (724 725 10to20) · 단면 이름 찾기 (RG1, -1G3)
$("findForm").addEventListener("submit", (ev) => {
  ev.preventDefault();
  if (!M) return;
  const q = $("findInput").value.trim();
  if (!q) return;
  let ids = [];
  const nums = /^[\d\s,toby]+$/i.test(q) ? new Set(parseIdList(q)) : null;
  if (nums && nums.size) ids = M.elems.map((e, i) => (nums.has(e.id) ? i : -1)).filter((i) => i >= 0);
  else {
    const ql = q.toLowerCase();
    ids = M.elems.map((e, i) => i).filter((i) => INFO[i].secName.toLowerCase() === ql);
    if (!ids.length) ids = M.elems.map((e, i) => i).filter((i) => INFO[i].secName.toLowerCase().includes(ql) || INFO[i].matName.toLowerCase() === ql);
  }
  if (!ids.length) return STR.toast("찾는 부재가 없습니다");
  if (ids.some((i) => !isVisible(i))) {
    for (const i of ids) { view.storyOn[M.elems[i].story] = true; view.kindOn[M.elems[i].kind] = true; }
    if (S.mode === "one" || S.mode === "plan") { S.mode = "all"; saveS(); syncBar(); if (cam === ortho) setView("iso"); }
    renderStories(); renderKinds(); applyVisibility();
  }
  select(ids, true);
  STR.toast(`${ids.length}개 찾음`);
  $("findInput").blur();
});

// 안드로이드 뒤로: 열린 창 닫기 → 선택 해제 → 홈
STR.onBack(() => {
  if (isPhone() && !$("left").classList.contains("closed") && !$("left").classList.contains("hidden")) { $("left").classList.add("closed"); return true; }
  if (view.sel.size) { select([], false); return true; }
  if (isPhone() && !$("right").classList.contains("closed") && !$("right").classList.contains("hidden")) { $("right").classList.add("closed"); return true; }
  return false;
});

// 휴대폰: 층 요약 열기 (선택이 없을 때 아래 카드에 층 요약)
$("btnPanel").insertAdjacentHTML("afterend", '<button id="btnSum" class="v3-chip v3-phone">층 요약</button>');
$("btnSum").onclick = () => { if (!M) return; select([], false); $("right").classList.toggle("closed"); renderInfo(); };

// 시작: 마지막에 본 파일 열기
(async function start() {
  const list = await showRecent();
  let last = null;
  try { last = +localStorage.getItem("view3d.last"); } catch (e) { last = null; }
  const f = list.find((x) => x.id === last);
  if (f) { const rec = await DB.get(f.id); if (rec) loadText(rec.text, rec.name, rec.id); }
})();

// 시험용 (콘솔): V3D.model() 등
window.V3D = { model: () => M, view, settings: S, select, fit, pick, loadText };
