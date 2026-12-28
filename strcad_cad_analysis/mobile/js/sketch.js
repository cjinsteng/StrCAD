// StrCAD 현장조사 — 현장 스케치
//  도구: 부재(보·기둥·벽체, 자동네임) · 축 · 자유선 · 치수 · 글자
//  아래 줄: 색깔 · 이동 · 지우기 · 되돌리기 · 직교 · 스냅
//  (v2.122) 연속직선 · 다각형: 끌어서 첫 직선 → 끌다가 떼는 곳에 다음 점 → 완료
//  (v2.105) 스케치를 누르면 자유선 › 자유선으로 시작 (mode)
//  (v2.94) 왼쪽 도구창 ◀ 숨기기 / ▶ 보이기 (opsHidden), ↷ 앞으로가기(redo), ⬚ 영역선택(끌어서 여러 개 고르기 → 끌어서 이동 · 꾹 눌러 복사/지우기)
//  한 손가락: 그리기 · 두 손가락: 이동/확대 · 그린 것을 꾹 누른 채 끌면 복사, 꾹 눌렀다 떼면 수정
//  저장은 도면 절대좌표(검측위치 rec.x/y와 같음) → PC 가져오기 시 같은 위치에 표시.
//  기둥 b·h, 벽 두께 t, 보 폭 w, 치수값 val 은 mm 로 따로 저장 → 축척을 바꿔도 그전에 그린 값은 그대로.
"use strict";

const SK = (() => {
  const COLORS = ["#e11d48", "#F28C28", "#eab308", "#16a34a", "#2563eb", "#7c3aed", "#111827", "#ec4899"];
  const MEMBER_KINDS = ["beam", "column", "wall"];
  const TEXT_PRESETS = ["G1", "B1", "C1", "W1", "추가", "철거", "개구부", "도면과 다름"];
  const PREFIX = { beam: "G", column: "C", wall: "W" };
  const KIND_NM = { beam: "보", column: "기둥", wall: "벽체", axis: "축", dim: "치수", text: "글자", free: "자유선", img: "그림" };
  const DEF = { tool: "member", mem: "beam", dbl: false, beamW: 400, colB: 500, colH: 500, colStep: 10, wallT: 200,
    autoName: true, ortho: true, snap: true, color: COLORS[0], memColor: "#2563eb", beamKind: "G", memOpen: false,
    freeMode: "free", grid: false, gridStep: 1000, gridSnap: true, axisMode: "h", split: false, hatch: "", textMode: "type", opsHidden: false };
  // 채움 무늬 — 사각형·다각형·자유형 (기본 = 반투명 솔리드)
  const HATCHES = [["none", "□ 채움없음"], ["", "■ 솔리드"], ["diag", "／ 사선"], ["rdiag", "＼ 역사선"], ["cross", "✕ 크로스"], ["horiz", "═ 가로"], ["vert", "‖ 세로"], ["dots", "⋯ 점"]];
  const patCache = new Map();
  function hatchPattern(ctx, kind, color) {        // 화면 기준 무늬 (확대해도 같은 간격)
    const k = kind + color; if (patCache.has(k)) return patCache.get(k);
    const c = document.createElement("canvas"), n = 12; c.width = c.height = n; const g = c.getContext("2d");
    g.strokeStyle = color; g.fillStyle = color; g.lineWidth = 1.3; g.beginPath();
    const ln = (a, b, c2, d) => { g.moveTo(a, b); g.lineTo(c2, d); };
    if (kind === "diag" || kind === "cross") { ln(0, n, n, 0); ln(-n / 2, n / 2, n / 2, -n / 2); ln(n / 2, n * 1.5, n * 1.5, n / 2); }
    if (kind === "rdiag" || kind === "cross") { ln(0, 0, n, n); ln(-n / 2, n / 2, n / 2, n * 1.5); ln(n / 2, -n / 2, n * 1.5, n / 2); }
    if (kind === "horiz") ln(0, n / 2, n, n / 2);
    if (kind === "vert") ln(n / 2, 0, n / 2, n);
    g.stroke();
    if (kind === "dots") { g.beginPath(); g.arc(n / 2, n / 2, 1.4, 0, 7); g.fill(); }
    const pt = ctx.createPattern(c, "repeat"); patCache.set(k, pt); return pt;
  }
  const fillShape = () => ["rect", "poly", "ffill"].includes(st.freeMode);
  const st = Object.assign({ open: new Set(), openSub: new Set(), selSet: null, act: null, openAuto: null, list: [], op: null, cur: null, pend: null, undo: [], redo: [], sel: null, snapMark: null, ghost: null,
    areaRect: null, ghosts: null, areaAct: null }, DEF);
  // (v2.94) 되돌리기 목록: 새로 그리거나 고치면(push) 앞으로가기 목록은 비움
  const U = (arr = []) => { arr.push = function (...a) { st.redo.length = 0; return Array.prototype.push.apply(this, a); }; return arr; };
  st.undo = U();
  try { Object.assign(st, JSON.parse(localStorage.getItem("skOpts") || "{}")); } catch (e) { /* ignore */ }
  st.op = null;
  st.ink = { strokes: [], cur: null, t0: 0 };        // (v2.76) 손글씨 인식: 도면 위에 쓴 획 (도면 좌표)
  const inkOn = () => st.tool === "text" && st.textMode === "ink";
  const saveOpts = () => { try { localStorage.setItem("skOpts", JSON.stringify(Object.fromEntries(Object.keys(DEF).map((k) => [k, st[k]])))); } catch (e) { /* ignore */ } };
  const clone = (o) => JSON.parse(JSON.stringify(o));
  // PC 에서 인식한 부재(src pc)는 회색조 — 거더·보·기둥·벽체 농도를 달리 (휴대폰에서 그린 것과 구분)
  const PC_COL = { girder: "#475569", beam: "#94a3b8", column: "#1e293b", wall: "#64748b", masonry: "#a8a29e" };
  // (v2.116) 평면도의 전개도 표시 (굵은 선 + 삼각형) — 초록. 예전에 빨강으로 저장된 것도 초록으로 보임
  const DEV_COL = "#16a34a", DEV_OLD = "#dc2626";
  const isDevMark = (sk) => !!(sk.dev && !sk.gen && (sk.kind === "dim" || sk.kind === "text"));
  const colorOf = (sk) => (isDevMark(sk) && (!sk.color || sk.color.toLowerCase() === DEV_OLD) ? DEV_COL : sk.src === "pc" && sk.kind !== "axis" ? PC_COL[sk.pck] || PC_COL[sk.kind] || "#6b7280" : sk.color || COLORS[0]);
  const colorFor = (kind) => (MEMBER_KINDS.includes(kind) ? st.memColor || "#2563eb" : st.color);      // 보·기둥·벽 기본 파랑
  const curColorKey = () => (st.tool === "member" ? "memColor" : "color");

  // ------------------------------------------------------------------ storage
  const conv = (pts, f) => { const o = []; for (let i = 0; i + 1 < pts.length; i += 2) o.push(...f(pts[i], pts[i + 1])); return o; };
  function load() {
    st.list = []; st.undo = U(); st.redo = []; st.cur = null; st.sel = null; st.pend = null; st.selSet = null; st.areaRect = null; st.ghosts = null; st.areaAct = null;
    if (!S.db || !S.sheet) return;
    try {
      st.list = q("SELECT data FROM sketches WHERE sheet_id=? AND deleted=0", [S.sheet.id]).map((r) => {
        const sk = JSON.parse(r.data); sk.pts = conv(sk.pts || [], P); return sk; });
    } catch (e) { st.list = []; }
  }
  function write(sk, deleted) {
    sk.updated = nowIso();
    const out = Object.assign({}, sk, { pts: conv(sk.pts, A).map((v) => Math.round(v)) });
    run("INSERT OR REPLACE INTO sketches (uid, sheet_id, updated, deleted, data) VALUES (?,?,?,?,?)",
      [sk.uid, S.sheet.id, sk.updated, deleted ? 1 : 0, JSON.stringify(out)]);
    if (window.CO) CO.mark("sk", sk.uid);
    persistSoon();
  }
  function add(sk, record = true) {
    sk.uid = sk.uid || uid(); sk.inspector = inspector(); sk.date = today(); delete sk.owner; if (window.CO) CO.stamp(sk);
    sk.pts = sk.pts.map((v) => Math.round(v));
    write(sk, false); st.list.push(sk); if (record) st.undo.push({ t: "add", sk }); draw(); renderList();
    return sk;
  }
  const mineSk = (sk) => !window.CO || CO.mine(sk);
  const roToast = (sk) => toast(`👁 ${CO.ownerName(sk)} 님 스케치 — 보기만 가능 (꾹 눌러 끌면 내 것으로 복사)`);
  function remove(sk, record = true) {
    if (!mineSk(sk)) { roToast(sk); return; }
    write(sk, true); st.list = st.list.filter((x) => x.uid !== sk.uid);
    if (st.sel === sk.uid) st.sel = null;
    if (record) st.undo.push({ t: "del", sk }); draw(); renderList();
  }
  function modify(sk, prev) {                    // prev: 고치기 전 복사본 (되돌리기용)
    sk.pts = sk.pts.map((v) => Math.round(v));
    write(sk, false); st.undo.push({ t: "mod", sk, prev }); draw(); renderList();
    if (MEMK[sk.kind] && prev && (prev.name !== sk.name || sizeKey(prev) !== sizeKey(sk))) memberChanged([sk]);   // 검측 기록과 공유
  }
  const idxOf = (u) => st.list.findIndex((x) => x.uid === u);
  function revive(sk) { write(sk, false); if (idxOf(sk.uid) < 0) st.list.push(sk); }
  function setTo(o) { const c = clone(o), i = idxOf(c.uid); if (i >= 0) st.list[i] = c; else st.list.push(c); write(c, false); }
  // 되돌리기: add(그림) · del(지움) · mod(고침) · multi(여러 개 그림) · mmod(여러 개 옮김) · mdel(여러 개 지움)
  function undo() {
    if (st.draft) { draftPop(); return; }          // 연속직선·다각형 그리는 중: 마지막 점부터
    const a = st.undo.pop();
    if (!a) { toast("되돌릴 스케치가 없습니다"); return; }
    if (a.t === "add") remove(a.sk, false);
    else if (a.t === "del") revive(a.sk);
    else if (a.t === "mod") { const i = idxOf(a.sk.uid); a.next = clone(i >= 0 ? st.list[i] : a.sk); setTo(a.prev); }
    else if (a.t === "multi") { for (const sk of a.list) remove(sk, false); }
    else if (a.t === "mmod") { a.next = a.items.map((it) => { const i = idxOf(it.prev.uid); return clone(i >= 0 ? st.list[i] : it.prev); }); for (const it of a.items) setTo(it.prev); }
    else if (a.t === "mdel") { for (const sk of a.list) revive(sk); }
    st.redo.push(a); st.selSet = null; draw(); renderList();
  }
  // (v2.94) 앞으로가기: 되돌린 것을 다시
  function redo() {
    const a = st.redo.pop();
    if (!a) { toast("앞으로 갈 것이 없습니다"); return; }
    if (a.t === "add") revive(a.sk);
    else if (a.t === "del") remove(a.sk, false);
    else if (a.t === "mod") { if (a.next) setTo(a.next); }
    else if (a.t === "multi") { for (const sk of a.list) revive(sk); }
    else if (a.t === "mmod") { for (const n of a.next || []) setTo(n); }
    else if (a.t === "mdel") { for (const sk of a.list) remove(sk, false); }
    Array.prototype.push.call(st.undo, a); draw(); renderList();
  }

  // ------------------------------------------------------------------ geometry
  const scr = (x, y) => w2s(x, y);
  const tolW = (px = 16) => px / S.view.s;
  function distSeg2(px, py, x1, y1, x2, y2) {
    const vx = x2 - x1, vy = y2 - y1, L = vx * vx + vy * vy;
    const t = L ? Math.max(0, Math.min(1, ((px - x1) * vx + (py - y1) * vy) / L)) : 0;
    return Math.hypot(px - (x1 + t * vx), py - (y1 + t * vy));
  }
  function footLine(px, py, x1, y1, x2, y2) {     // 무한 직선 위 수선의 발
    const vx = x2 - x1, vy = y2 - y1, L = vx * vx + vy * vy || 1, t = ((px - x1) * vx + (py - y1) * vy) / L;
    return [x1 + t * vx, y1 + t * vy, t];
  }
  function interLines(a, b) {                     // 두 직선 교점 (평행이면 null)
    const [x1, y1, x2, y2] = a, [x3, y3, x4, y4] = b;
    const d = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4);
    if (Math.abs(d) < 1e-9) return null;
    const t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / d;
    return [x1 + t * (x2 - x1), y1 + t * (y2 - y1)];
  }
  const colCenter = (sk) => [(sk.pts[0] + sk.pts[2]) / 2, (sk.pts[1] + sk.pts[3]) / 2];
  function colPts(cx, cy, b, h) { return [cx - b / 2, cy - h / 2, cx + b / 2, cy + h / 2]; }
  const isLine = (sk) => sk.kind === "beam" || sk.kind === "wall" || sk.kind === "axis" || sk.kind === "dim";

  // ---- 스냅: 끝점 · 기둥 중심/모서리 · 축 교점 > (직교 꺼짐일 때) 축·보 선 위
  // 격자 — 도면 상대좌표 (0,0) 기준, 스케치 모드에서만
  const gridOn = () => !!(st.grid && S.mode === "sketch" && st.gridStep > 0);
  const gridSnapOn = () => gridOn() && st.gridSnap;
  const gRound = (v) => Math.round(v / st.gridStep) * st.gridStep;
  const gridPt = (x, y) => (gridSnapOn() ? { p: [gRound(x), gRound(y)], type: "grid" } : null);
  function snapPoint(x, y, exclude) {
    if (!st.snap) return gridPt(x, y);
    const lim = tolW(16); let best = null, bd = lim;
    const tryP = (px, py, type) => { const d = Math.hypot(px - x, py - y); if (d < bd) { bd = d; best = { p: [px, py], type }; } };
    const axes = [];
    for (const sk of st.list) {
      if (sk.uid === exclude || !shown(sk)) continue;
      const p = sk.pts;
      if (sk.kind === "axis") axes.push(p);
      if (isLine(sk)) { tryP(p[0], p[1], "end"); tryP(p[2], p[3], "end"); }
      else if (sk.kind === "column") { const c = colCenter(sk); tryP(c[0], c[1], "mid");
        tryP(p[0], p[1], "end"); tryP(p[2], p[3], "end"); tryP(p[0], p[3], "end"); tryP(p[2], p[1], "end"); }
      else if (sk.kind === "free" && p.length === 4) { tryP(p[0], p[1], "end"); tryP(p[2], p[3], "end"); }   // 직선
    }
    for (let i = 0; i < axes.length; i++) for (let j = i + 1; j < axes.length; j++) { const c = interLines(axes[i], axes[j]); if (c) tryP(c[0], c[1], "int"); }
    for (const m of S.sheet.members) if (m.k === "c") tryP(m.c[0], m.c[1], "mid");
    else { const [p1, p2] = memEnds(m); tryP(...p1, "end"); tryP(...p2, "end"); }
    if (best) return best;
    // 선 위 (수선의 발)
    bd = tolW(12);
    for (const sk of st.list) {
      if (sk.uid === exclude || !shown(sk) || !(sk.kind === "axis" || sk.kind === "beam" || sk.kind === "wall")) continue;
      const p = sk.pts, [fx, fy, t] = footLine(x, y, ...p);
      if (sk.kind !== "axis" && (t < 0 || t > 1)) continue;
      const d = Math.hypot(fx - x, fy - y); if (d < bd) { bd = d; best = { p: [fx, fy], type: "on" }; }
    }
    return best || gridPt(x, y);
  }
  function orthoPt(x0, y0, x, y) {                // 직교: 수평 또는 수직으로
    return Math.abs(x - x0) >= Math.abs(y - y0) ? [x, y0] : [x0, y];
  }
  // 시작점 기준 끝점: 스냅(점) > 직교 > 스냅(선)
  function endPoint(x0, y0, x, y, exclude) {
    const s = snapPoint(x, y, exclude);
    if (s && s.type !== "on" && s.type !== "grid") { st.snapMark = s; return s.p; }
    if (st.ortho) {
      let q = orthoPt(x0, y0, x, y);
      if (gridSnapOn()) {                         // 직교 + 격자: 움직이는 방향만 격자에 맞춤
        if (q[1] === y0) q = [gRound(q[0]), y0]; else q = [x0, gRound(q[1])];
      }
      if (st.snap) {                              // 직교 방향 그대로 축·보 선과 만나는 점에 붙임
        const ray = q[0] === x0 && q[1] !== y0 ? [x0, y0, x0, y0 + 1] : [x0, y0, x0 + 1, y0];
        let bd = tolW(12), hitp = null;
        for (const sk of st.list) if (sk.uid !== exclude && (sk.kind === "axis" || sk.kind === "beam" || sk.kind === "wall")) {
          const c = interLines(ray, sk.pts); if (c && Math.hypot(c[0] - q[0], c[1] - q[1]) < bd) { bd = Math.hypot(c[0] - q[0], c[1] - q[1]); hitp = c; }
        }
        if (hitp) { st.snapMark = { p: hitp, type: "on" }; return hitp; }
      }
      st.snapMark = null; return q;
    }
    st.snapMark = s; return s ? s.p : [x, y];
  }
  function startPoint(x, y) { const s = snapPoint(x, y); st.snapMark = s; return s ? s.p : [x, y]; }

  // ---- 누른 곳의 스케치 (화면 16px)
  function hitItem(x, y, kinds) {
    const lim = tolW(16);
    for (let i = st.list.length - 1; i >= 0; i--) {
      const sk = st.list[i], p = sk.pts;
      if ((kinds && !kinds.includes(sk.kind)) || !shown(sk)) continue;
      if (sk.kind === "axis" && !kinds && st.tool !== "axis") continue;     // 축은 '축' 도구일 때만 잡힘
      if (sk.kind === "img") {                     // 그림: 회전된 사각형 안
        const a = -(sk.rot || 0) * Math.PI / 180, dx = x - p[0], dy = y - p[1];
        const lx = dx * Math.cos(a) - dy * Math.sin(a), ly = dx * Math.sin(a) + dy * Math.cos(a), hw = sk.w / 2, hh = sk.w * (sk.ar || 0.6) / 2;
        if (Math.abs(lx) <= hw + lim && Math.abs(ly) <= hh + lim) return sk;
        continue;
      }
      if (sk.kind === "column") {
        const [x0, x1] = [Math.min(p[0], p[2]), Math.max(p[0], p[2])], [y0, y1] = [Math.min(p[1], p[3]), Math.max(p[1], p[3])];
        if (x >= x0 - lim && x <= x1 + lim && y >= y0 - lim && y <= y1 + lim) return sk;
      } else if (sk.kind === "text") {
        const fs = textPx(sk);
        if (Math.abs(x - p[0]) < (sk.text.length * fs * 0.55 + 10) / S.view.s && Math.abs(y - p[1]) < Math.max(lim, fs * 0.7 / S.view.s)) return sk;
      } else if (sk.kind === "wall") {
        if (distSeg2(x, y, ...p) < Math.max(lim, (sk.t || 200) / 2)) return sk;
      } else if (sk.kind === "axis") {
        if (distSeg2(x, y, ...p) < lim) return sk;
        const L = Math.hypot(p[2] - p[0], p[3] - p[1]) || 1, ux = (p[2] - p[0]) / L, uy = (p[3] - p[1]) / L, R = 13 / S.view.s;   // 버블
        if (Math.hypot(x - (p[0] - ux * R), y - (p[1] - uy * R)) < R * 1.3 || Math.hypot(x - (p[2] + ux * R), y - (p[3] + uy * R)) < R * 1.3) return sk;
      } else {
        for (let k = 0; k + 3 < p.length; k += 2) if (distSeg2(x, y, p[k], p[k + 1], p[k + 2], p[k + 3]) < lim) return sk;
        if (sk.fill && p.length >= 6) {               // 다각형 안쪽
          if (distSeg2(x, y, p[p.length - 2], p[p.length - 1], p[0], p[1]) < lim) return sk;
          let inside = false;
          for (let i = 0, j = p.length - 2; i < p.length; j = i, i += 2) if ((p[i + 1] > y) !== (p[j + 1] > y) && x < (p[j] - p[i]) * (y - p[i + 1]) / (p[j + 1] - p[i + 1]) + p[i]) inside = !inside;
          if (inside) return sk;
        }
      }
    }
    return null;
  }

  // ------------------------------------------------------------------ 자동네임 (보 G1~ · 기둥 C1~ · 벽 W1~)
  function sizeKey(sk) {
    if (sk.kind === "column") return `${Math.round(sk.b)}x${Math.round(sk.h)}`;
    if (sk.kind === "wall") return `${Math.round(sk.t)}`;
    if (sk.kind === "beam") return `${Math.round(sk.w)}`;
    return "";
  }
  function sizeText(sk) {
    if (sk.kind === "img") return `${Math.round(sk.w).toLocaleString()}mm${sk.rot ? ` · ${Math.round(sk.rot)}°` : ""}`;
    if (sk.kind === "column") return `${Math.round(sk.b)}×${Math.round(sk.h)}`;
    if (sk.kind === "wall") return `THK ${Math.round(sk.t)}`;
    if (sk.kind === "beam") return `${sk.dbl ? "복선" : "단선"} B${Math.round(sk.w)}`;
    if (sk.kind === "dim") return `${Math.round(sk.val)} mm`;
    if (sk.kind === "axis") return "";
    if (sk.kind === "free") return sk.fill ? `${freeName(sk)}${sk.hatch ? " " + (HATCHES.find((h) => h[0] === sk.hatch) || ["", ""])[1].split(" ")[1] : ""} ${sk.pts.length / 2}점`
      : sk.pts.length === 4 ? "직선" : `곡선 ${sk.pts.length / 2}점`;
    return "";
  }
  const preOf = (sk) => (sk.kind === "beam" && sk.bk === "B" ? "B" : PREFIX[sk.kind]);     // 보는 B1~, 거더는 G1~
  function autoNameFor(sk) {
    const pre = preOf(sk); if (!pre) return "";
    // 자동네임 = 아직 없는 새 이름: 스케치 · 도면 부재(PC) · 일람표에 쓰인 번호 다음으로
    const re = new RegExp("^" + pre + "(\\d+)$");
    const names = st.list.filter((o) => o.uid !== sk.uid).map((o) => o.name || "");
    if (S.sheet && S.sheet.members) for (const m of S.sheet.members) names.push(m.n || "");
    for (const e of S.sched || []) names.push(e.name || "", String(e.code || "").replace(/^(-?\d{1,2}F?|B\d{1,2}F?|PH\d?|R)(?=[A-Z])/, ""));
    const used = names.map((n) => (re.exec(String(n).replace(/_Listcheck/i, "").trim().toUpperCase()) || [])[1]).filter(Boolean).map(Number);
    return pre + (Math.max(0, ...used) + 1);
  }
  function applyAuto(sk) {
    if (st.preset && st.preset.kind === sk.kind && st.preset.name) { sk.name = st.preset.name; sk.auto = false; return; }   // 일람표에서 고른 단면
    if (st.autoName && PREFIX[sk.kind]) { sk.auto = true; sk.name = autoNameFor(sk); } }
  // ---- 일람표(PC 일람표 분석·단면) 쓰기: 고른 스케치 부재가 있으면 그 단면으로, 없으면 다음에 그릴 부재의 단면으로
  const SEC_KIND = { column: "column", girder: "beam", beam: "beam", wall: "wall", masonry: "wall" };
  function useSection(e) {
    const kind = SEC_KIND[e.kind]; if (!kind) { toast("기둥·보·벽 단면만 쓸 수 있습니다"); return; }
    const b = +e.b || 0, h = +e.h || 0;
    const sel = st.list.find((o) => o.uid === st.sel);
    if (sel && MEMBER_KINDS.includes(sel.kind)) {
      if (sel.kind !== kind) { toast(`고른 스케치는 ${KIND_NM[sel.kind]} — ${KIND_NM[kind]} 단면은 못 씀`); return; }
      if (!mineSk(sel)) { roToast(sel); return; }
      const prev = clone(sel);
      sel.name = e.name || sel.name; sel.auto = false;
      if (kind === "column" && b) { const c = colCenter(sel); sel.b = b; sel.h = h || b; sel.pts = colPts(c[0], c[1], sel.b, sel.h); }
      if (kind === "beam" && b) sel.w = b;
      if (kind === "wall" && b) sel.t = b;
      modify(sel, prev); toast(`${KIND_NM[kind]} ${sel.name} ← 일람표 ${e.code || e.name} ${b ? b + (h ? "×" + h : "") : ""}`); return;
    }
    st.tool = "member"; st.mem = kind; st.preset = { kind, name: e.name || "" };
    if (kind === "beam") st.beamKind = e.kind === "beam" || /^[^G]*B\d/i.test(e.name || "") ? "B" : "G";
    if (kind === "column" && b) { st.colB = b; st.colH = h || b; }
    if (kind === "beam" && b) st.beamW = b;
    if (kind === "wall" && b) st.wallT = b;
    saveOpts(); if (typeof buildSub === "function") try { buildSub(); } catch (er) { /* ignore */ }
    toast(`다음에 그릴 ${KIND_NM[kind]} = ${e.name || ""} ${b ? b + (h ? "×" + h : "") : ""} (일람표)${S.mode === "sketch" ? "" : " — 스케치 모드에서 그리세요"}`);
  }
  const hasPc = () => st.list.some((o) => o.src === "pc");     // PC 부재·축이 스케치로 들어와 있음 → 도면 부재는 따로 안 그림

  // ------------------------------------------------------------------ pointer (app.js 에서 호출)
  function down(sx, sy) {
    const [x, y] = s2w(sx, sy);
    if (inkOn() && !st.tf && st.op !== "erase" && st.op !== "move" && !st.act) {        // (v2.76) 손글씨: 쓰는 대로 획
      if (!st.ink.t0) st.ink.t0 = Date.now();
      st.pend = { sx, sy, x, y, ink: true, moved: false }; st.ink.cur = { x: [x], y: [y], t: [Date.now() - st.ink.t0] }; draw(); return;
    }
    const p = st.pend = { sx, sy, x, y, hit: st.op === "erase" ? hitItem(x, y) : hitItem(x, y), moved: false, mode: null };
    clearTimeout(st.lpT);
    if (st.draft && tapDraft() && !st.op && !st.act) { segStart(p); segMove(x, y); draw(); return; }      // (v2.122) 이어 그리는 중: 누르는 순간부터 다음 선 미리보기
    if (st.op === "erase") return;
    if (st.op === "area") { areaDown(p, x, y); return; }
    if (st.tf) {                                    // 그림 수정 중: 손잡이(크기·회전) / 안쪽(이동)만
      const sk = st.list.find((o) => o.uid === st.tf.uid); if (!sk) { tfEnd(false); return; }
      const h = tfHandle(sk, sx, sy);
      p.mode = h ? "tf" : (tfInside(sk, x, y) ? "tfmove" : "tfnone"); p.h = h; p.orig = clone(sk); p.hit = null; return;
    }
    if (st.act) {                                   // 길게 눌러 고른 이동·복사: 이번 끌기로 옮김
      const a = st.act, sk = st.list.find((o) => o.uid === a.uid); st.act = null; buildOps();
      if (sk) { p.mode = a.kind; p.orig = clone(sk); p.ref = refPoint(sk, x, y); p.hit = sk; st.sel = sk.uid; draw(); return; }
    }
    if (st.sel && st.op !== "move") {                // 고른 스케치의 점(끝점·꺾인 점)을 잡으면 그 점만 끌어서 모양 바꾸기
      const sk = st.list.find((o) => o.uid === st.sel), gi = sk && mineSk(sk) ? gripAt(sk, sx, sy) : -1;
      if (gi >= 0) { p.mode = "grip"; p.gi = gi; p.orig = clone(sk); p.hit = null; return; }
    }
    if (st.op === "move") { if (p.hit && !mineSk(p.hit)) { roToast(p.hit); p.hit = null; return; } if (p.hit) { p.mode = "move"; p.orig = clone(p.hit); p.ref = refPoint(p.hit, x, y); st.sel = p.hit.uid; draw(); } return; }
    if (p.hit && p.hit.kind === "axis") st.lpT = setTimeout(() => {   // 축: 꾹 누르면 바로 축 창 (간격 맞추기·평행 복사) — 눌러서는 반응 없음
      if (st.pend !== p || p.moved) return;
      st.pend = null; try { navigator.vibrate && navigator.vibrate(30); } catch (e) { /* ignore */ }
      editItem(p.hit);
    }, 450);
    else if (p.hit) st.lpT = setTimeout(() => {     // 길게 누르기 → 이동 · 복사 · 수정
      if (st.pend !== p || p.moved) return;
      st.pend = null; try { navigator.vibrate && navigator.vibrate(30); } catch (e) { /* ignore */ }
      st.sel = p.hit.uid; draw(); renderList(); itemActions(p.hit);
    }, 450);
  }
  function move(sx, sy) {
    const p = st.pend; if (!p) return;
    if (p.ink) { const c = st.ink.cur; if (!c) return; const [x, y] = s2w(sx, sy);
      if (Math.hypot(x - c.x[c.x.length - 1], y - c.y[c.y.length - 1]) * S.view.s >= 1.5) { c.x.push(x); c.y.push(y); c.t.push(Date.now() - st.ink.t0); p.moved = true; draw(); } return; }
    if (!p.moved && Math.hypot(sx - p.sx, sy - p.sy) < 8) return;
    if (!p.moved) { p.moved = true; clearTimeout(st.lpT);
      if (!p.mode && st.op !== "erase") {
        if (!st.tool) { p.mode = "pan"; p.v0 = { ox: S.view.ox, oy: S.view.oy }; }      // 도구 없음: 끌면 화면 이동
        else if (tapDraft()) segStart(p);
        else { p.mode = "draw"; beginDraw(p); }
      } }
    if (p.mode === "pan") { S.view.ox = p.v0.ox - (sx - p.sx) / S.view.s; S.view.oy = p.v0.oy + (sy - p.sy) / S.view.s; draw(); return; }
    const [x, y] = s2w(sx, sy);
    if (p.mode === "arect" || p.mode === "amove" || p.mode === "acopy") { areaMove(p, x, y); draw(); return; }
    if (p.mode === "tf" || p.mode === "tfmove") { tfDrag(p, x, y); draw(); return; }
    if (p.mode === "tfnone") return;
    if (p.mode === "grip") { updGrip(p, x, y); draw(); return; }
    if (p.mode === "seg") { segMove(x, y); draw(); return; }
    if (p.mode === "draw") updDraw(x, y);
    else if (p.mode === "move" || p.mode === "copy") updDrag(p, x, y);
    draw();
  }
  function up(sx, sy, cancelled) {
    const p = st.pend; st.pend = null; clearTimeout(st.lpT);
    if (p && p.ink) { const c = st.ink.cur; st.ink.cur = null;
      if (c && !cancelled) { if (c.x.length === 1) { c.x.push(c.x[0] + 0.6 / S.view.s); c.y.push(c.y[0]); c.t.push(c.t[0] + 10); } st.ink.strokes.push(c); }
      buildSub(); draw(); return; }
    const fin = () => { st.cur = null; st.ghost = null; st.snapMark = null; hint(""); draw(); };
    if (p && (p.mode === "arect" || p.mode === "amove" || p.mode === "acopy")) { areaUp(p, cancelled); return; }
    if (p && (p.mode === "tf" || p.mode === "tfmove" || p.mode === "tfnone")) { if (cancelled && p.mode !== "tfnone") restore(p); hint(""); draw(); return; }
    if (p && p.mode === "seg") { segEnd(cancelled); fin(); return; }
    if (!p || cancelled) { if (p && (p.mode === "move" || p.mode === "grip")) restore(p); fin(); return; }
    if (p.mode === "grip") { if (p.moved) finishGrip(p); fin(); return; }
    if (!p.moved) { fin(); if (p.mode === "move" || p.mode === "copy") { hint(`${p.mode === "move" ? "이동" : "복사"}: 끌어서 놓으세요`); st.act = { kind: p.mode, uid: p.orig.uid }; buildOps(); return; } tapAt(p); return; }
    if (p.mode === "pan") { fin(); return; }
    if (p.mode === "draw") finishDraw();
    else if (p.mode === "move") finishMove(p);
    else if (p.mode === "copy") finishCopy(p);
    fin();
  }
  function cancel() { const p = st.pend; st.pend = null; if (p && p.ink) { st.ink.cur = null; draw(); return; }
    if (p && p.mode === "seg") segEnd(true);                           // 두 손가락 = 화면 이동 · 확대: 끌던 점만 취소하고 찍은 점은 그대로
    if (p && (p.mode === "arect" || p.mode === "amove" || p.mode === "acopy")) { areaUp(p, true); return; } clearTimeout(st.lpT); if (p && (p.mode === "move" || p.mode === "grip")) restore(p); st.cur = null; st.ghost = null; st.snapMark = null; draw(); }
  function restore(p) { const i = st.list.findIndex((o) => o.uid === p.orig.uid); if (i >= 0) st.list[i] = clone(p.orig); }

  // ------------------------------------------------------------------ (v2.94) 영역선택: 끌어서 네모 → 그 안의 스케치 여러 개
  //   고른 뒤: 고른 것 위를 끌면 이동 · 꾹 누르면 [복사 · 지우기] · 빈 곳을 누르면 선택 해제
  const selItems = () => (st.selSet ? st.list.filter((o) => st.selSet.has(o.uid)) : []);
  function boxOf(list) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const o of list) for (let i = 0; i + 1 < o.pts.length; i += 2) { x0 = Math.min(x0, o.pts[i]); x1 = Math.max(x1, o.pts[i]); y0 = Math.min(y0, o.pts[i + 1]); y1 = Math.max(y1, o.pts[i + 1]); }
    return x0 <= x1 ? [x0, y0, x1, y1] : null;
  }
  function inSelBox(x, y) { const b = boxOf(selItems()); if (!b) return false; const t = tolW(22); return x >= b[0] - t && x <= b[2] + t && y >= b[1] - t && y <= b[3] + t; }
  function inRect(o, r) {                       // 점이 모두 네모 안 = 고름, 축이 아닌 것은 점 하나라도 안이면 고름
    const [x0, x1] = [Math.min(r[0], r[2]), Math.max(r[0], r[2])], [y0, y1] = [Math.min(r[1], r[3]), Math.max(r[1], r[3])];
    let all = true, any = false;
    for (let i = 0; i + 1 < o.pts.length; i += 2) { const ok = o.pts[i] >= x0 && o.pts[i] <= x1 && o.pts[i + 1] >= y0 && o.pts[i + 1] <= y1; all = all && ok; any = any || ok; }
    return o.kind === "axis" ? all : any;
  }
  function areaDown(p, x, y) {
    p.hit = null;
    if (st.areaAct === "copy" && st.selSet) { p.mode = "acopy"; p.items = selItems().map(clone); p.ref = [x, y]; return; }
    if (st.selSet && inSelBox(x, y)) {
      p.mode = "amove"; p.items = selItems().filter(mineSk).map(clone); p.ref = [x, y];
      st.lpT = setTimeout(() => {                 // 꾹 = 복사 · 지우기
        if (st.pend !== p || p.moved) return;
        st.pend = null; try { navigator.vibrate && navigator.vibrate(30); } catch (e) { /* ignore */ }
        areaMenu();
      }, 450);
      return;
    }
    p.mode = "arect";
  }
  function areaDelta(p, x, y) {
    let dx = x - p.ref[0], dy = y - p.ref[1];
    if (st.ortho) { if (Math.abs(dx) > Math.abs(dy) * 2.5) dy = 0; else if (Math.abs(dy) > Math.abs(dx) * 2.5) dx = 0; }
    return [Math.round(dx), Math.round(dy)];
  }
  function areaMove(p, x, y) {
    if (p.mode === "arect") { st.areaRect = [p.x, p.y, x, y]; return; }
    const [dx, dy] = areaDelta(p, x, y); p.dx = dx; p.dy = dy;
    if (p.mode === "amove") for (const o of p.items) { const i = idxOf(o.uid); if (i >= 0) st.list[i] = Object.assign(shifted(o, dx, dy), { uid: o.uid }); }
    else st.ghosts = p.items.map((o) => shifted(o, dx, dy));
    hint(`${p.mode === "amove" ? "이동" : "복사"} ${p.items.length}개 · ${Math.round(Math.hypot(dx, dy)).toLocaleString()} mm`);
  }
  function areaUp(p, cancelled) {
    clearTimeout(st.lpT); hint("");
    if (p.mode === "arect") {
      const r = st.areaRect; st.areaRect = null;
      if (cancelled) { draw(); return; }
      if (!p.moved || !r) { if (st.selSet) { st.selSet = null; st.areaAct = null; buildOps(); renderList(); } else hint("끌어서 네모를 그리면 그 안의 스케치를 고릅니다"); draw(); return; }
      const got = st.list.filter((o) => shown(o) && o.pts && o.pts.length && o.kind !== "axis" && o.src !== "pc" && inRect(o, r));   // 축 · PC 인식 부재는 빼고 (내가 그린 스케치만)
      st.selSet = got.length ? new Set(got.map((o) => o.uid)) : null; st.sel = null; st.areaAct = null;
      toast(got.length ? `${got.length}개 선택 — 끌어서 이동 · 꾹 눌러 복사/지우기` : "고른 스케치가 없습니다", 2200);
      buildOps(); renderList(); draw(); return;
    }
    if (p.mode === "amove") {
      if (cancelled || !p.moved || !(p.dx || p.dy)) { for (const o of p.items) { const i = idxOf(o.uid); if (i >= 0) st.list[i] = clone(o); } draw(); return; }
      const items = [];
      for (const o of p.items) { const i = idxOf(o.uid); if (i < 0) continue; const sk = st.list[i]; sk.pts = sk.pts.map((v) => Math.round(v)); write(sk, false); items.push({ sk, prev: o }); }
      st.undo.push({ t: "mmod", items }); toast(`${items.length}개 이동 — ↶ 되돌리기 가능`, 1600); draw(); renderList(); return;
    }
    if (p.mode === "acopy") {
      const gs = st.ghosts; st.ghosts = null; st.areaAct = null; buildOps();
      if (cancelled || !gs || !(p.dx || p.dy)) { draw(); return; }
      const made = [];
      for (let k = 0; k < gs.length; k++) {
        const g = gs[k], o = p.items[k]; delete g.uid; delete g.updated; delete g.owner; delete g.inspector;
        if (g.kind === "axis") g.text = nextAxisName(o.text); else if (g.auto) g.name = o.name;
        made.push(add(g, false));
      }
      st.undo.push({ t: "multi", list: made }); st.selSet = new Set(made.map((o) => o.uid));
      toast(`${made.length}개 복사 — ↶ 되돌리기 가능`, 1600); draw(); renderList();
    }
  }
  function areaMenu() {
    const L = selItems(); if (!L.length) return;
    sheet((b) => {
      const close = () => $("#modal").classList.remove("show");
      b.append(el("h3", {}, `고른 스케치 ${L.length}개`),
        el("div", { class: "sk-presets col" },
          el("button", { onclick: () => { close(); st.areaAct = "copy"; buildOps(); hint("복사: 끌어서 놓을 곳까지 옮기세요"); } }, "⧉ 복사 — 끌어서 놓기"),
          el("button", { class: "danger", onclick: () => { close();
            const mine = L.filter(mineSk); for (const sk of mine) remove(sk, false);
            if (mine.length) st.undo.push({ t: "mdel", list: mine }); st.selSet = null; buildOps(); draw(); renderList();
            toast(`${mine.length}개 지움 — ↶ 되돌리기 가능`); } }, `🗑 지우기 (${L.length}개)`),
          el("button", { onclick: () => { close(); st.selSet = null; st.areaAct = null; buildOps(); draw(); renderList(); } }, "선택 해제")),
        el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "닫기")));
    });
  }
  function drawArea() {
    if (st.areaRect) { const r = st.areaRect, a = w2s(Math.min(r[0], r[2]), Math.max(r[1], r[3])), z = w2s(Math.max(r[0], r[2]), Math.min(r[1], r[3]));
      ctx.save(); ctx.setLineDash([6, 4]); ctx.lineWidth = 1.5; ctx.strokeStyle = "#2563eb"; ctx.fillStyle = "rgba(37,99,235,.08)";
      ctx.fillRect(a[0], a[1], z[0] - a[0], z[1] - a[1]); ctx.strokeRect(a[0], a[1], z[0] - a[0], z[1] - a[1]); ctx.restore(); }
    if (st.ghosts) { ctx.save(); ctx.globalAlpha = 0.55; for (const g of st.ghosts) drawOne(g, true); ctx.restore(); }
    if (st.op === "area" && st.selSet) { const b = boxOf(selItems()); if (b) { const t = 10, a = w2s(b[0], b[3]), z = w2s(b[2], b[1]);
      ctx.save(); ctx.setLineDash([4, 4]); ctx.lineWidth = 1.2; ctx.strokeStyle = st.areaAct === "copy" ? "#16a34a" : "#f97316";
      ctx.strokeRect(a[0] - t, a[1] - t, z[0] - a[0] + 2 * t, z[1] - a[1] + 2 * t); ctx.restore(); } }
  }
  function toggleSel(hit) { st.selSet = null; st.sel = st.sel === hit.uid ? null : hit.uid; draw(); renderList(); }
  function tapAt(p) {
    let { x, y, hit } = p;
    if (hit && hit.kind === "axis" && st.op !== "erase") hit = null;   // 축은 눌러도 반응 없음 (목록에서 선택 · 꾹 = 축 창)
    if (st.op === "erase") { if (hit) { remove(hit); toast(`${KIND_NM[hit.kind]} 삭제 — ↶ 되돌리기 가능`); } else hint("지울 스케치를 누르세요"); return; }
    if (hit) { toggleSel(hit); return; }                                // 한 번 = 선택, 또 한 번 = 해제 (길게 = 이동·복사·수정)
    if (st.op === "move") { hint("옮길 스케치를 끌거나, 길게 눌러 이동·복사·수정"); return; }
    if (st.sel || st.selSet) { st.sel = null; st.selSet = null; draw(); renderList(); }
    if (!st.tool) { hint("위 도구(부재·축·자유선…)를 고르면 그립니다"); setTimeout(() => hint(""), 1400); return; }
    if (st.tool === "text") { askText([x, y]); return; }
    if (st.tool === "member" && st.mem === "column") {
      const [cx, cy] = startPoint(x, y); st.snapMark = null;
      const sk = { kind: "column", color: colorFor("column"), b: st.colB, h: st.colH, pts: colPts(cx, cy, st.colB, st.colH) };
      applyAuto(sk); add(sk); toast(`기둥 ${sk.name ? sk.name + " " : ""}${st.colB}×${st.colH}`); return;
    }
    if (st.tool === "axis" && st.axisMode !== "free") { const [ax, ay] = startPoint(x, y); st.snapMark = null; askAxis({ kind: "axis", color: colorFor("axis"), pts: axisSpan(ax, ay) }); return; }
    hint({ dim: "길이를 잴 두 점을 끌어서 이으세요", axis: "끌어서 축선을 그리세요", free: "끌어서 그리세요" }[st.tool] || "끌어서 그리세요");
    setTimeout(() => hint(""), 1400);
  }
  function freeName(sk) {                          // 채운 자유선 이름: 사각형 · 자유형 · 다각형
    if (!sk.fill) return sk.pts.length === 4 ? "직선" : sk.shape === "pline" ? "연속직선" : "자유선";
    if (sk.shape === "rect" || (sk.pts.length === 10 && sk.pts[0] === sk.pts[8] && sk.pts[1] === sk.pts[9] && (sk.pts[1] === sk.pts[3] || sk.pts[0] === sk.pts[2]))) return "사각형";
    return sk.shape === "ffill" ? "자유형" : "다각형";
  }
  function tapDraft() { return st.tool === "free" && (st.freeMode === "pline" || st.freeMode === "poly"); }
  // ---- 연속직선 · 다각형 (v2.122): 끌어서 첫 직선 → 다음부터는 누른 채 끌다가 손을 떼는 곳에 점 → [✔ 완료]
  //   st.draft = 찍은 점들, draft.to = 지금 끌고 있는 끝 (저장 안 함). 화면 이동 · 확대는 두 손가락
  function segStart(p) {
    p.mode = "seg"; st.sel = null; st.selSet = null;
    if (st.draft) return;
    const poly = st.freeMode === "poly", q = startPoint(p.x, p.y);
    st.draft = Object.assign({ kind: "free", color: colorFor("free"), pts: [q[0], q[1]], shape: poly ? "poly" : "pline" }, poly ? { fill: true } : {}, poly && st.hatch ? { hatch: st.hatch } : {});
  }
  const nearFirst = (d, x, y) => d.pts.length >= 6 && Math.hypot(x - d.pts[0], y - d.pts[1]) * S.view.s < 16;
  function segMove(x, y) {
    const d = st.draft; if (!d) return;
    const n = d.pts.length, x0 = d.pts[n - 2], y0 = d.pts[n - 1];
    if (nearFirst(d, x, y)) { d.to = [d.pts[0], d.pts[1]]; st.snapMark = { p: d.to, type: "end" }; }      // 첫 점에 붙음
    else d.to = endPoint(x0, y0, x, y);
    hint(d.fill && d.to[0] === d.pts[0] && d.to[1] === d.pts[1] ? "손을 떼면 첫 점과 이어져 다각형 완성" : `${Math.round(Math.hypot(d.to[0] - x0, d.to[1] - y0)).toLocaleString()} mm`);
  }
  function segEnd(cancelled) {
    const d = st.draft; if (!d) return;
    const q = d.to, n = d.pts.length; delete d.to;
    if (!cancelled && q && Math.hypot(q[0] - d.pts[n - 2], q[1] - d.pts[n - 1]) * S.view.s >= 6) {
      if (d.fill && n >= 6 && q[0] === d.pts[0] && q[1] === d.pts[1]) { draftFinish(); return; }           // 다각형: 첫 점에서 떼면 닫고 끝
      d.pts.push(q[0], q[1]);
    }
    if (d.pts.length < 4) st.draft = null;                              // 첫 직선이 안 만들어짐
    buildSub();
  }
  function draftPop() { const d = st.draft; if (d) { d.pts.splice(-2); if (d.pts.length < 4) st.draft = null; } buildSub(); draw(); }
  function draftFinish() {
    const d = st.draft;
    if (!d || d.pts.length < (d.fill ? 6 : 4)) { toast(d && d.fill ? "다각형은 점 3개 이상 — 한 번 더 끌어서 점을 놓으세요" : "끌어서 첫 직선을 그리세요"); return; }
    st.draft = null; delete d.to; if (d.fill) delete d.shape;
    add(d); buildSub(); draw(); toast(d.fill ? `다각형 ${d.pts.length / 2}점` : `연속직선 ${d.pts.length / 2}점`);
  }
  // 가로/세로 축: 도면 전체 폭·높이로
  function axisSpan(x, y) {
    const e = (S.sheet && S.sheet.ext) || { w: 50000, h: 50000 }, mx = e.w * 0.03, my = e.h * 0.03;
    return st.axisMode === "v" ? [x, -my, x, e.h + my] : [-mx, y, e.w + mx, y];
  }
  // ---- 길게 누르기: 이동 · 복사 · 수정 (+삭제)
  function itemActions(sk) {
    if (sk.kind === "axis") { editItem(sk); return; }
    if (!mineSk(sk)) { roToast(sk); return; }
    sheet((b) => {
      const close = () => $("#modal").classList.remove("show");
      const big = (ic, t, sub, fn) => el("button", { class: "act-btn", onclick: () => { close(); fn(); } }, el("b", {}, ic), el("span", {}, t), el("small", {}, sub));
      b.append(el("h3", {}, `${KIND_NM[sk.kind]} ${sk.name || sk.text || ""} ${sizeText(sk)}`.trim()),
        el("div", { class: "act-row" },
          big("✥", "이동", "끌어서 옮기기", () => { st.act = { kind: "move", uid: sk.uid }; buildOps(); hint("이동: 아무 곳이나 눌러 끌어서 놓으세요 (스냅 적용)"); }),
          big("⧉", "복사", "끌어서 하나 더", () => { st.act = { kind: "copy", uid: sk.uid }; buildOps(); hint("복사: 아무 곳이나 눌러 끌어서 놓으세요 (스냅 적용)"); }),
          big("✎", "수정", sk.kind === "img" ? "크기·회전 (손잡이)" : "이름·크기·색", () => (sk.kind === "img" ? tfStart(sk) : editItem(sk)))),
        el("div", { class: "btns" }, el("button", { class: "b danger", onclick: () => { close(); remove(sk); toast(`${KIND_NM[sk.kind]} 삭제 — ↶ 되돌리기 가능`); } }, "삭제"),
          el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "닫기")));
    });
  }

  // ---- 새로 그리기
  function beginDraw(p) {
    const kind = st.tool === "member" ? st.mem : st.tool;
    const straight = kind === "free" && st.freeMode === "line";
    const s = kind === "free" && !straight ? [p.x, p.y] : startPoint(p.x, p.y);
    st.cur = { kind, color: colorFor(kind), pts: [s[0], s[1], s[0], s[1]] };
    if (kind === "beam") st.cur.bk = st.beamKind === "B" ? "B" : "G";          // 거더(G) · 보(B) — 자동네임 기호
    if (straight) st.cur.straight = true;
    if (kind === "free" && st.freeMode === "rect") { const q = startPoint(p.x, p.y); st.cur.rect = true; st.cur.pts = [q[0], q[1], q[0], q[1], q[0], q[1], q[0], q[1], q[0], q[1]]; }
    if (kind === "free" && fillShape()) { st.cur.fill = true; st.cur.shape = st.freeMode === "rect" ? "rect" : "ffill"; if (st.hatch) st.cur.hatch = st.hatch; }
    if (kind === "axis" && st.axisMode !== "free") { st.cur.pts = axisSpan(s[0], s[1]); st.cur.span = true; }
  }
  function updDraw(x, y) {
    const c = st.cur; if (!c) return;
    if (c.span) { const q = startPoint(x, y); c.pts = axisSpan(q[0], q[1]); return; }
    if (c.kind === "free" && c.straight) { const q = endPoint(c.pts[0], c.pts[1], x, y); c.pts = [c.pts[0], c.pts[1], q[0], q[1]]; return; }
    if (c.kind === "free" && c.rect) { const x0 = c.pts[0], y0 = c.pts[1], s2 = snapPoint(x, y); const [qx, qy] = s2 && s2.type !== "on" ? (st.snapMark = s2, s2.p) : [x, y];
      c.pts = [x0, y0, qx, y0, qx, qy, x0, qy, x0, y0]; hint(`사각형 ${Math.round(Math.abs(qx - x0)).toLocaleString()} × ${Math.round(Math.abs(qy - y0)).toLocaleString()}`); return; }
    if (c.kind === "free") { const n = c.pts.length; if (Math.hypot(x - c.pts[n - 2], y - c.pts[n - 1]) * S.view.s >= 3) c.pts.push(x, y); return; }
    if (c.kind === "column") {                     // 시작 모서리에서 끌기 — 크기는 5/10/50 단위
      const stp = st.colStep || 10, x0 = c.pts[0], y0 = c.pts[1];
      const b = Math.max(stp, Math.round(Math.abs(x - x0) / stp) * stp), h = Math.max(stp, Math.round(Math.abs(y - y0) / stp) * stp);
      c.pts[2] = x0 + Math.sign(x - x0 || 1) * b; c.pts[3] = y0 + Math.sign(y - y0 || 1) * h; c.b = b; c.h = h; return;
    }
    const q = endPoint(c.pts[0], c.pts[1], x, y);
    c.pts[2] = q[0]; c.pts[3] = q[1];
  }
  function finishDraw() {
    const c = st.cur; st.cur = null; if (!c) return;
    if (c.span) { delete c.span; askAxis(c); return; }
    const L = Math.hypot(c.pts[2] - c.pts[0], c.pts[3] - c.pts[1]);
    if (c.kind === "free" && c.rect) {            // 사각형 — 닫힌 자유선 5점 (PC·DXF 그대로 호환)
      delete c.rect;
      if (Math.abs(c.pts[4] - c.pts[0]) * S.view.s < 6 || Math.abs(c.pts[5] - c.pts[1]) * S.view.s < 6) { hint("끌어서 사각형을 그리세요 (모서리 → 맞은편 모서리)"); setTimeout(() => hint(""), 1400); return; }
      add(c); return;
    }
    if (c.kind === "free" && c.straight) {        // 직선 — 자유선 2점으로 저장 (PC·DXF 그대로 호환)
      delete c.straight;
      if (L * S.view.s < 6) { hint("끌어서 직선을 그리세요"); setTimeout(() => hint(""), 1200); return; }
      add(c); return;
    }
    if (c.kind === "free" && c.shape === "ffill") {   // 자유형 = 자유선처럼 그리고 안을 채움 (닫힘)
      c.pts = c.pts.slice(2);
      if (c.pts.length < 6) { hint("끌어서 영역을 그리세요 (자유형 = 안이 채워짐)"); setTimeout(() => hint(""), 1400); return; }
      add(c); return;
    }
    if (c.kind === "free") { if (c.pts.length < 6) c.pts.push(c.pts[0] + 1 / S.view.s, c.pts[1]); c.pts = c.pts.slice(2); add(c); return; }
    if (c.kind === "column") {
      const [cx, cy] = colCenter(c); Object.assign(c, { pts: colPts(cx, cy, c.b, c.h) });
      st.colB = c.b; st.colH = c.h; saveOpts(); buildSub(); applyAuto(c); add(c); toast(`기둥 ${c.name ? c.name + " " : ""}${c.b}×${c.h}`); return;
    }
    if (L * S.view.s < 10) { hint("끌어서 그리세요"); setTimeout(() => hint(""), 1200); return; }
    if (c.kind === "beam") { c.w = st.beamW; c.dbl = !!st.dbl; applyAuto(c); add(c); if (st.split) splitWith(c); return; }
    if (c.kind === "wall") { c.t = st.wallT; applyAuto(c); add(c); if (st.split) splitWith(c); return; }
    if (c.kind === "dim") { c.val = Math.round(L); add(c); toast(`치수 ${c.val.toLocaleString()} mm`); return; }
    if (c.kind === "axis") { askAxis(c); return; }
  }

  // ---- 옮기기 · 복사 (꾹 눌러 끌기)
  function refPoint(sk, x, y) {                   // 끌 때 기준점: 누른 곳에서 가까운 끝점/중심
    const p = sk.pts; let best = [x, y], bd = tolW(24);
    const tryP = (px, py) => { const d = Math.hypot(px - x, py - y); if (d < bd) { bd = d; best = [px, py]; } };
    if (sk.kind === "column") tryP(...colCenter(sk)); else if (isLine(sk)) { tryP(p[0], p[1]); tryP(p[2], p[3]); }
    if (sk.kind === "column" && best[0] === x) best = colCenter(sk);
    return best;
  }
  function dragDelta(p, x, y) {
    let [tx, ty] = [x, y];
    const s = snapPoint(x, y, p.mode === "move" ? p.orig.uid : null);
    if (s && s.type !== "on" && p.orig.kind !== "axis") { tx = s.p[0]; ty = s.p[1]; st.snapMark = s; } else st.snapMark = null;
    let dx = tx - p.ref[0], dy = ty - p.ref[1];
    if (p.orig.kind === "axis") {                  // 축: 직각 방향으로만 (평행 이동) · 10mm 단위
      const q = p.orig.pts, L = Math.hypot(q[2] - q[0], q[3] - q[1]) || 1, nx = -(q[3] - q[1]) / L, ny = (q[2] - q[0]) / L;
      let d = dx * nx + dy * ny;
      // 다른 축 위치에 붙임
      let snapped = false;
      if (st.snap) for (const o of st.list) if (o.kind === "axis" && o.uid !== p.orig.uid) {
        const [fx, fy] = footLine(q[0] + nx * d, q[1] + ny * d, ...o.pts); const od = (fx - q[0]) * nx + (fy - q[1]) * ny;
        const par = Math.abs((o.pts[2] - o.pts[0]) * ny - (o.pts[3] - o.pts[1]) * nx) / (Math.hypot(o.pts[2] - o.pts[0], o.pts[3] - o.pts[1]) || 1) < 0.02;
        if (par && Math.abs(od - d) * S.view.s < 10) { d = od; snapped = true; break; }
      }
      if (!snapped) d = Math.round(d / 10) * 10;
      return [nx * d, ny * d, d];
    }
    if (st.ortho && !st.snapMark) { if (Math.abs(dx) >= Math.abs(dy)) dy = 0; else dx = 0; }
    return [dx, dy, Math.hypot(dx, dy)];
  }
  function shifted(o, dx, dy) { const n = clone(o); n.pts = n.pts.map((v, i) => v + (i % 2 ? dy : dx)); return n; }
  function updDrag(p, x, y) {
    const [dx, dy, d] = dragDelta(p, x, y);
    if (p.mode === "move") { const i = st.list.findIndex((o) => o.uid === p.orig.uid); if (i >= 0) st.list[i] = Object.assign(shifted(p.orig, dx, dy), { uid: p.orig.uid }); }
    else st.ghost = shifted(p.orig, dx, dy);
    p.d = d;
    hint(`${p.mode === "move" ? "이동" : "복사"} ${Math.round(Math.abs(d)).toLocaleString()} mm`);
  }
  function finishMove(p) {
    const sk = st.list.find((o) => o.uid === p.orig.uid); if (!sk) return;
    if (!p.d) { restore(p); return; }
    modify(sk, p.orig);
  }
  function finishCopy(p) {
    const g = st.ghost; st.ghost = null; if (!g || !p.d) return;
    delete g.uid; delete g.updated;
    if (g.kind === "axis") g.text = nextAxisName(p.orig.text);
    else if (g.auto) g.name = p.orig.name;           // 같은 크기 → 같은 이름
    delete g.owner; delete g.inspector;
    add(g); toast(`${KIND_NM[g.kind]} 복사${g.kind === "axis" ? ` — 간격 ${Math.round(Math.abs(p.d)).toLocaleString()} mm` : ""}`);
  }

  // ---- 축 간격: 평행한 축까지의 거리 (법선 +x/+y 쪽이 +)
  function axisN(sk) {
    const q = sk.pts, L = Math.hypot(q[2] - q[0], q[3] - q[1]) || 1;
    let nx = -(q[3] - q[1]) / L, ny = (q[2] - q[0]) / L; if (nx < -1e-9 || (Math.abs(nx) < 1e-9 && ny < 0)) { nx = -nx; ny = -ny; }
    return [nx, ny];
  }
  function axisNeighbors(sk) {                    // { prev: {o, d<0}, next: {o, d>0} } 가장 가까운 평행 축
    const [nx, ny] = axisN(sk), q = sk.pts; let prev = null, next = null;
    for (const o of st.list) {
      if (o.kind !== "axis" || o.uid === sk.uid || !shown(o)) continue;
      const op = o.pts, ol = Math.hypot(op[2] - op[0], op[3] - op[1]) || 1;
      if (Math.abs((op[2] - op[0]) * nx + (op[3] - op[1]) * ny) / ol > 0.02) continue;   // 평행만
      const d = (op[0] - q[0]) * nx + (op[1] - q[1]) * ny;
      if (d < -1 && (!prev || d > prev.d)) prev = { o, d };
      if (d > 1 && (!next || d < next.d)) next = { o, d };
    }
    return { prev, next, n: [nx, ny] };
  }
  // 기준 축(ref)에서 sk까지 간격을 gap으로 (sk를 법선 방향으로 평행 이동)
  function setAxisGap(sk, ref, gap) {
    const [nx, ny] = axisN(sk), q = sk.pts;
    const d = (q[0] - ref.pts[0]) * nx + (q[1] - ref.pts[1]) * ny, sign = d < 0 ? -1 : 1, mv = sign * gap - d;
    return shifted(sk, nx * mv, ny * mv);
  }

  // ------------------------------------------------------------------ 축 이름
  function nextAxisName(t) {
    const used = new Set(st.list.filter((a) => a.kind === "axis").map((a) => a.text));
    let n = String(t || "");
    for (let k = 0; k < 200; k++) {
      let m;
      if ((m = /^(.*?)(\d+)$/.exec(n))) n = m[1] + (+m[2] + 1);
      else if ((m = /^(.*?)([A-Z])$/.exec(n))) n = m[1] + (m[2] === "Z" ? "AA" : String.fromCharCode(m[2].charCodeAt(0) + 1));
      else n = n + "'";
      if (!used.has(n)) return n;
    }
    return n;
  }
  function nextAxisNames(sk) {
    const p = sk.pts, horiz = Math.abs(p[2] - p[0]) >= Math.abs(p[3] - p[1]);
    const used = st.list.filter((a) => a.kind === "axis").map((a) => a.text);
    const nums = used.map((t) => /^\d+$/.test(t) ? +t : 0), lets = used.filter((t) => /^[A-Z]$/.test(t));
    const xn = (pre) => { let n = 1; while (used.includes(pre + n)) n++; return pre + n; };
    const num = String(Math.max(0, ...nums) + 1);
    const let_ = lets.length ? String.fromCharCode(Math.max(...lets.map((t) => t.charCodeAt(0))) + 1) : "A";
    return horiz ? [xn("Y"), let_, xn("X"), num] : [xn("X"), num, xn("Y"), let_];
  }
  function askAxis(sk) {
    let inp;
    const sug = nextAxisNames(sk);
    const nb = axisNeighbors(sk), near = [nb.prev, nb.next].filter(Boolean).sort((a, b) => Math.abs(a.d) - Math.abs(b.d))[0];
    let gap = near ? Math.round(Math.abs(near.d) / 10) * 10 : 0, gapInp = null;
    sheet((b) => {
      inp = el("input", { type: "text", class: "sk-input", value: sug[0], placeholder: "예: X1, Y2, 1, A" });
      const done = () => { const t = inp.value.trim(); $("#modal").classList.remove("show");
        if (near && gapInp && +gapInp.value > 0) { const g = Math.round(+gapInp.value); sk.pts = setAxisGap(sk, near.o, g).pts; }
        add(Object.assign(sk, { text: t || sug[0] })); hint("축을 꾹 누르면 간격 입력·평행 복사 창"); setTimeout(() => hint(""), 2600); };
      inp.addEventListener("keydown", (e) => { if (e.key === "Enter") done(); });
      b.append(el("h3", {}, "축(그리드) 이름"), inp,
        el("div", { class: "sk-presets" }, sug.map((t) => el("button", { onclick: () => { inp.value = t; } }, t))));
      if (near) {
        const row = numRow(`${near.o.text || "옆 축"}과 간격`, gap, 10, [3000, 4000, 5000, 6000, 7000, 8000, 9000], (v) => { gap = v; });
        gapInp = row.querySelector("input"); b.append(row);
      }
      b.append(el("p", { class: "small" }, near ? "간격(mm)을 넣으면 그 거리에 정확히 놓입니다. 나중에 축을 꾹 누르면 간격 수정·평행 복사." : "축을 꾹 누르면 이름·간격·평행 복사 창이 열립니다. 축 교점·축선에 스냅됩니다."),
        el("div", { class: "btns" }, el("button", { class: "b gray", onclick: () => { $("#modal").classList.remove("show"); draw(); } }, "취소"),
          el("span", { class: "sp" }), el("button", { class: "b ok", onclick: done }, "넣기")));
    });
    setTimeout(() => { if (inp) { inp.focus(); inp.select(); } }, 50);
  }
  function askText(at, sk0) {
    let inp;
    sheet((b) => {
      inp = el("input", { type: "text", class: "sk-input", placeholder: "예: G1 400×700, 기둥 추가, 철거됨", value: sk0 ? sk0.text : "" });
      const done = () => { const t = inp.value.trim(); $("#modal").classList.remove("show"); if (!t) return;
        if (sk0) { const prev = clone(sk0); sk0.text = t; modify(sk0, prev); }
        else add({ kind: "text", color: st.color, pts: [Math.round(at[0]), Math.round(at[1])], text: t }); };
      inp.addEventListener("keydown", (e) => { if (e.key === "Enter") done(); });
      b.append(el("h3", {}, sk0 ? "글자 고치기" : "글자 넣기"), el("div", { class: "inrow" }, inp, window.penBtn ? window.penBtn(inp, "✍ 펜글씨") : ""),
        el("div", { class: "sk-presets" }, TEXT_PRESETS.map((t) => el("button", { onclick: () => { inp.value = inp.value ? inp.value + " " + t : t; inp.focus(); } }, t))),
        sk0 ? "" : el("button", { class: "bigbtn", onclick: () => { $("#modal").classList.remove("show"); drawImgAt(at); } }, "✍ 스케치해서 넣기", el("small", {}, " — 그림으로 (크기·회전 가능)")),
        el("div", { class: "btns" }, sk0 ? el("button", { class: "b danger", onclick: () => { $("#modal").classList.remove("show"); remove(sk0); } }, "삭제") : "",
          el("button", { class: "b gray", onclick: () => $("#modal").classList.remove("show") }, "취소"),
          el("span", { class: "sp" }), el("button", { class: "b ok", onclick: done }, sk0 ? "저장" : "넣기")));
    });
    setTimeout(() => inp && inp.focus(), 50);
  }
  // ---- 그림 스케치: 그린 것을 그림 하나로 도면에 (투명 배경) — 크기·회전은 수정 창에서
  function drawImgAt(at, sk0) {
    window.padOverlay({ title: sk0 ? "그림 다시 그리기" : "스케치해서 넣기", color: st.color, transparent: true, init: sk0 ? { strokes: sk0.strokes, ar: sk0.ar } : null,
      done: (png, strokes, W, H) => {
        if (sk0) { const prev = clone(sk0); Object.assign(sk0, { img: png, strokes, ar: H / W }); modify(sk0, prev); return; }
        const sk = { kind: "img", color: st.color, pts: [Math.round(at[0]), Math.round(at[1])], w: Math.round(W * 0.45 / S.view.s), ar: H / W, rot: 0, img: png, strokes };
        add(sk); st.sel = sk.uid; st.act = { kind: "move", uid: sk.uid }; buildOps(); draw(); renderList();
        hint("끌어서 위치를 잡으세요 (한 번) · 나중에 길게 눌러 수정 = 크기·회전"); toast("그림 넣음 — 끌어서 위치 잡기");
      } });
  }
  // ---- 그림 수정 (도면 위 손잡이): 모서리·변 = 크기, 위 동그라미 = 회전, 안쪽 = 이동 — 완료/취소는 'A 글자' 옆
  function tfGeom(sk) {
    const r = (sk.rot || 0) * Math.PI / 180, ux = [Math.cos(r), Math.sin(r)], uy = [-Math.sin(r), Math.cos(r)];
    const hw = sk.w / 2, hh = sk.w * (sk.ar || 0.6) / 2, c = sk.pts;
    const W = (lx, ly) => [c[0] + ux[0] * lx + uy[0] * ly, c[1] + ux[1] * lx + uy[1] * ly];
    return { r, ux, uy, hw, hh, c, W };
  }
  function tfHandles(sk) {
    const g = tfGeom(sk), out = [];
    for (const sx of [-1, 0, 1]) for (const sy of [-1, 0, 1]) if (sx || sy) out.push({ id: `${sx},${sy}`, sx, sy, w: g.W(sx * g.hw, sy * g.hh) });
    out.push({ id: "rot", w: g.W(0, g.hh + 34 / S.view.s) });
    return out;
  }
  function tfHandle(sk, sx, sy) {
    let best = null, bd = 22;
    for (const h of tfHandles(sk)) { const v = scr(...h.w), d = Math.hypot(v[0] - sx, v[1] - sy); if (d < bd) { bd = d; best = h; } }
    return best;
  }
  function tfInside(sk, x, y) { const g = tfGeom(sk), dx = x - g.c[0], dy = y - g.c[1];
    return Math.abs(dx * g.ux[0] + dy * g.ux[1]) <= g.hw && Math.abs(dx * g.uy[0] + dy * g.uy[1]) <= g.hh; }
  function tfDrag(p, x, y) {
    const sk = st.list.find((o) => o.uid === p.orig.uid); if (!sk) return;
    const o = p.orig, g = tfGeom(o);
    if (p.mode === "tfmove") { sk.pts = [o.pts[0] + x - p.x, o.pts[1] + y - p.y]; return; }
    if (p.h.id === "rot") {                         // 회전: 15° 근처면 딱 맞춤
      let a = Math.atan2(y - g.c[1], x - g.c[0]) * 180 / Math.PI - 90; a = ((a % 360) + 360) % 360;
      const sn = Math.round(a / 15) * 15; if (Math.abs(sn - a) < 4) a = sn % 360;
      sk.rot = Math.round(a); hint(`회전 ${sk.rot}°`); return;
    }
    const dx = x - g.c[0], dy = y - g.c[1], lx = dx * g.ux[0] + dy * g.ux[1], ly = dx * g.uy[0] + dy * g.uy[1];
    let x0 = -g.hw, x1 = g.hw, y0 = -g.hh, y1 = g.hh; const MIN = 30 / S.view.s;
    if (p.h.sx > 0) x1 = Math.max(x0 + MIN, lx); if (p.h.sx < 0) x0 = Math.min(x1 - MIN, lx);
    if (p.h.sy > 0) y1 = Math.max(y0 + MIN, ly); if (p.h.sy < 0) y0 = Math.min(y1 - MIN, ly);
    const nw = x1 - x0, nh = y1 - y0, nc = g.W((x0 + x1) / 2, (y0 + y1) / 2);
    sk.w = Math.round(nw); sk.ar = nh / nw; sk.pts = [Math.round(nc[0]), Math.round(nc[1])];
    hint(`크기 ${Math.round(nw).toLocaleString()} × ${Math.round(nh).toLocaleString()} mm`);
  }
  function tfDraw() {
    const sk = st.list.find((o) => o.uid === st.tf.uid); if (!sk) return;
    const hs = tfHandles(sk), v = (h) => scr(...h.w), corners = ["-1,-1", "1,-1", "1,1", "-1,1"].map((id) => v(hs.find((h) => h.id === id)));
    ctx.save(); ctx.strokeStyle = "#475569"; ctx.lineWidth = 1.2; ctx.setLineDash([]);
    ctx.beginPath(); corners.forEach((q, i) => (i ? ctx.lineTo(q[0], q[1]) : ctx.moveTo(q[0], q[1]))); ctx.closePath(); ctx.stroke();
    const top = v(hs.find((h) => h.id === "0,1")), rh = v(hs.find((h) => h.id === "rot"));
    ctx.beginPath(); ctx.moveTo(top[0], top[1]); ctx.lineTo(rh[0], rh[1]); ctx.stroke();
    for (const h of hs) { const q = v(h); ctx.beginPath(); ctx.arc(q[0], q[1], h.id === "rot" ? 9 : 6.5, 0, 7); ctx.fillStyle = "#fff"; ctx.fill(); ctx.stroke(); }
    ctx.fillStyle = "#475569"; ctx.font = "bold 12px sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillText("⟳", rh[0], rh[1] + 0.5);
    ctx.restore();
  }
  function tfStart(sk) {
    if (!mineSk(sk)) { roToast(sk); return; }
    st.tf = { uid: sk.uid, prev: clone(sk) }; st.act = null; st.sel = sk.uid; st.tool = "text"; st.op = null;
    for (const x of $("#skTools").children) if (x.dataset.tool) x.classList.toggle("on", x.dataset.tool === "text");
    buildSub(); buildOps();
    tfButtons(); draw(); hint("모서리·변 = 크기 · 위 ⟳ = 회전 · 안쪽 = 이동 → 완료");
  }
  function tfEnd(ok) {
    const tf = st.tf; if (!tf) return; st.tf = null;
    const sk = st.list.find((o) => o.uid === tf.uid);
    if (sk) { if (ok) modify(sk, tf.prev); else { Object.assign(sk, clone(tf.prev)); } }
    tfButtons(); hint(""); draw(); renderList(); toast(ok ? "그림 수정 완료" : "그림 수정 취소");
  }
  function tfButtons() {                           // 'A 글자' 옆 완료 / 취소 (그리고 다시 그리기)
    const bar = $("#skTools"); if (!bar) return;
    bar.querySelectorAll(".tf-btn").forEach((b) => b.remove());
    if (!st.tf) return;
    const sk = st.list.find((o) => o.uid === st.tf.uid);
    bar.append(el("button", { class: "tf-btn ok", onclick: () => tfEnd(true) }, "✔ 완료"), el("button", { class: "tf-btn", onclick: () => tfEnd(false) }, "✕ 취소"),
      el("button", { class: "tf-btn", onclick: () => { const prev = st.tf.prev; tfEnd(false); if (sk) drawImgAt(null, st.list.find((o) => o.uid === prev.uid)); } }, "✎"));
  }
  // ---- 보·벽체 '분리': 새로 그린 보(벽)가 같은 종류와 겹치거나 만나는 곳에서 둘 다 나눔
  function segX(a, b) {                            // 두 선분 교차 → [ta, tb] (끝점 포함, 평행이면 null)
    const [x1, y1, x2, y2] = a, [x3, y3, x4, y4] = b, d = (x2 - x1) * (y4 - y3) - (y2 - y1) * (x4 - x3);
    if (Math.abs(d) < 1e-9) return null;
    const ta = ((x3 - x1) * (y4 - y3) - (y3 - y1) * (x4 - x3)) / d, tb = ((x3 - x1) * (y2 - y1) - (y3 - y1) * (x2 - x1)) / d;
    const e = 1e-6; return ta >= -e && ta <= 1 + e && tb >= -e && tb <= 1 + e ? [ta, tb] : null;
  }
  function collinearCuts(a, b) {                   // 같은 선 위에서 겹칠 때: b 의 끝점이 a 안에 있는 t 들
    const L = Math.hypot(a[2] - a[0], a[3] - a[1]) || 1, ux = (a[2] - a[0]) / L, uy = (a[3] - a[1]) / L, tol = 5;
    const off = (x, y) => Math.abs((x - a[0]) * uy - (y - a[1]) * ux);
    if (off(b[0], b[1]) > tol || off(b[2], b[3]) > tol) return [];
    return [[b[0], b[1]], [b[2], b[3]]].map(([x, y]) => ((x - a[0]) * ux + (y - a[1]) * uy) / L);
  }
  function piecesAt(sk, ts) {                      // t 들(0~1 안쪽)에서 나눈 조각 좌표들
    const p = sk.pts, L = Math.hypot(p[2] - p[0], p[3] - p[1]), minT = 50 / (L || 1);
    const cut = [...new Set(ts.filter((t) => t > minT && t < 1 - minT).map((t) => +t.toFixed(5)))].sort((a, b) => a - b);
    if (!cut.length) return null;
    const at = (t) => [p[0] + (p[2] - p[0]) * t, p[1] + (p[3] - p[1]) * t], all = [0, ...cut, 1], out = [];
    for (let i = 0; i + 1 < all.length; i++) { const a = at(all[i]), b = at(all[i + 1]); out.push([Math.round(a[0]), Math.round(a[1]), Math.round(b[0]), Math.round(b[1])]); }
    return out;
  }
  function splitWith(nw) {
    const tsNew = []; let n = 0;
    for (const e of st.list.filter((o) => o.kind === nw.kind && o.uid !== nw.uid && shown(o) && mineSk(o))) {
      const x = segX(e.pts, nw.pts), tsE = [];
      if (x) { tsE.push(x[0]); tsNew.push(x[1]); }
      else { tsE.push(...collinearCuts(e.pts, nw.pts)); tsNew.push(...collinearCuts(nw.pts, e.pts)); }
      const pcs = piecesAt(e, tsE); if (!pcs) continue;
      const prev = clone(e); e.pts = pcs[0]; modify(e, prev); n++;
      for (const q of pcs.slice(1)) { const c = clone(prev); delete c.uid; c.pts = q; add(c); }
    }
    const pcs = piecesAt(nw, tsNew);
    if (pcs) {
      const base = clone(nw); remove(nw, false); st.undo = U(st.undo.filter((u) => !(u.t === "add" && u.sk.uid === nw.uid)));
      for (const q of pcs) {                         // 이미 있는 조각과 똑같이 겹치는 조각은 빼기
        const dup = st.list.some((o) => o.kind === base.kind && ((o.pts[0] === q[0] && o.pts[1] === q[1] && o.pts[2] === q[2] && o.pts[3] === q[3]) || (o.pts[0] === q[2] && o.pts[1] === q[3] && o.pts[2] === q[0] && o.pts[3] === q[1])));
        if (dup) continue; const c = clone(base); delete c.uid; c.pts = q; add(c);
      }
      n++;
    }
    if (n) toast(`${KIND_NM[nw.kind]} 겹치는 곳에서 분리`);
  }
  function editImg(sk) {
    let w = sk.w, rot = sk.rot || 0;
    const prev = clone(sk);
    const live = () => { sk.w = w; sk.rot = rot; draw(); };
    sheet((b) => {
      const render = () => {
        b.innerHTML = "";
        const rotBtns = el("div", { class: "sk-chips" }, [["⟲ 15°", 15], ["⟳ 15°", -15], ["⟲ 90°", 90], ["0°", null]].map(([t, d]) =>
          el("button", { onclick: () => { rot = d == null ? 0 : ((rot + d) % 360 + 360) % 360; live(); render(); } }, t)));
        b.append(el("h3", {}, "그림 — 크기·회전"),
          numRow("가로 크기 (mm)", w, 100, [500, 1000, 2000, 3000, 5000], (v) => { w = v; live(); }),
          el("div", { class: "sk-chips" }, [["½ 작게", 0.5], ["× 0.8", 0.8], ["× 1.25", 1.25], ["2× 크게", 2]].map(([t, f]) => el("button", { onclick: () => { w = Math.max(100, Math.round(w * f)); live(); render(); } }, t))),
          numRow("회전 (°)", rot, 5, [0, 45, 90, 180, 270], (v) => { rot = v % 360; live(); }), rotBtns,
          el("div", { class: "btns" }, el("button", { class: "b danger", onclick: () => { $("#modal").classList.remove("show"); Object.assign(sk, prev); remove(sk); } }, "삭제"),
            el("button", { class: "b gray", onclick: () => { $("#modal").classList.remove("show"); Object.assign(sk, prev); drawImgAt(null, sk); } }, "✎ 다시 그리기"),
            el("span", { class: "sp" }),
            el("button", { class: "b gray", onclick: () => { Object.assign(sk, prev); draw(); $("#modal").classList.remove("show"); } }, "취소"),
            el("button", { class: "b ok", onclick: () => { $("#modal").classList.remove("show"); sk.w = w; sk.rot = rot; const p0 = clone(prev); modify(sk, p0); } }, "저장")));
      };
      render();
    });
  }

  // ------------------------------------------------------------------ 수정 창
  function numRow(label, val, step, chips, onChange) {
    const inp = el("input", { type: "number", class: "sk-num", value: Math.round(val), inputmode: "numeric", step: String(step) });
    const set = (v) => { inp.value = Math.max(step, Math.round(v / step) * step); onChange(+inp.value); };
    inp.oninput = () => { if (+inp.value > 0) onChange(+inp.value); };
    return el("div", { class: "sk-numrow" }, el("span", { class: "sk-lab" }, label),
      el("button", { class: "b gray", onclick: () => set((+inp.value || 0) - step) }, `−${step}`), inp,
      el("button", { class: "b gray", onclick: () => set((+inp.value || 0) + step) }, `+${step}`),
      el("div", { class: "sk-chips" }, chips.map((c) => el("button", { onclick: () => { inp.value = c; onChange(c); } }, String(c)))));
  }
  function editItem(sk) {
    if (!sk) return;
    if (!mineSk(sk)) { st.sel = sk.uid; draw(); roToast(sk); return; }
    st.sel = sk.uid; draw(); renderList();
    if (sk.kind === "text") { askText(null, sk); return; }
    if (sk.kind === "img") { editImg(sk); return; }
    const prev = clone(sk), w = clone(sk);
    const close = () => { $("#modal").classList.remove("show"); };
    sheet((b) => {
      b.append(el("h3", {}, `${KIND_NM[sk.kind]} 수정` + (sk.name ? ` — ${sk.name}` : sk.text ? ` — ${sk.text}` : "")));
      if (sk.inspector) b.append(el("p", { class: "small" }, `✍ 작성: ${sk.inspector}${sk.date ? " · " + sk.date : ""}`));
      let nameInp = null;
      if (PREFIX[sk.kind]) {
        nameInp = el("input", { type: "text", class: "sk-input", value: w.name || "", placeholder: `예: ${PREFIX[sk.kind]}1` });
        b.append(el("div", { class: "sk-numrow" }, el("span", { class: "sk-lab" }, "이름"), nameInp,
          el("button", { class: "b gray", onclick: () => { w.auto = true; nameInp.value = autoNameFor(w); } }, "자동")));
      }
      if (sk.kind === "beam") {
        const seg = el("div", { class: "seg sk-seg" });
        const rs = () => { seg.innerHTML = ""; for (const [v, t] of [[false, "━ 단선"], [true, "═ 복선"]]) seg.append(el("button", { class: !!w.dbl === v ? "on" : "", onclick: () => { w.dbl = v; rs(); } }, t)); };
        rs(); b.append(el("div", { class: "sk-numrow" }, el("span", { class: "sk-lab" }, "형태"), seg));
        b.append(numRow("폭 b", w.w || 400, 10, [200, 250, 300, 350, 400, 450, 500, 600], (v) => { w.w = v; }));
        b.append(el("p", { class: "small" }, `길이 ${(Math.hypot(sk.pts[2] - sk.pts[0], sk.pts[3] - sk.pts[1]) / 1000).toFixed(2)} m`));
      } else if (sk.kind === "column") {
        const stp = st.colStep || 10;
        b.append(numRow("b (가로)", w.b || Math.abs(sk.pts[2] - sk.pts[0]), stp, [300, 400, 500, 600, 700, 800], (v) => { w.b = v; }));
        b.append(numRow("h (세로)", w.h || Math.abs(sk.pts[3] - sk.pts[1]), stp, [300, 400, 500, 600, 700, 800], (v) => { w.h = v; }));
      } else if (sk.kind === "wall") {
        b.append(numRow("두께 t", w.t || 200, 10, [150, 180, 200, 250, 300, 350, 400], (v) => { w.t = v; }));
        b.append(el("p", { class: "small" }, `길이 ${(Math.hypot(sk.pts[2] - sk.pts[0], sk.pts[3] - sk.pts[1]) / 1000).toFixed(2)} m`));
      } else if (sk.kind === "axis") {
        const ti = el("input", { type: "text", class: "sk-input", value: w.text || "" });
        ti.oninput = () => { w.text = ti.value.trim(); };
        b.append(el("div", { class: "sk-numrow" }, el("span", { class: "sk-lab" }, "축 이름"), ti));
        const nb = axisNeighbors(sk);
        if (nb.prev || nb.next) {                    // 옆 축과 간격 — 숫자로 정확히 (이 축을 평행 이동)
          b.append(el("div", { class: "grp" }, "옆 축과 간격 (이 축을 옮김)"));
          for (const side of [nb.prev, nb.next]) {
            if (!side) continue;
            let g = Math.round(Math.abs(side.d));
            const row = numRow(`${side.o.text || "축"} ↔ ${w.text || "이 축"}`, g, 10, [], (v) => { g = v; });
            row.append(el("button", { class: "b edit", onclick: () => {
              if (!(g > 0)) return; const prevA = clone(sk); sk.pts = setAxisGap(sk, side.o, g).pts; if (w.text) sk.text = w.text;
              modify(sk, prevA); close(); toast(`${side.o.text || "축"} ↔ ${sk.text}: ${g.toLocaleString()} mm`);
            } }, "적용"));
            b.append(row);
          }
        }
        let gap = nb.next ? Math.round(nb.next.d / 10) * 10 : nb.prev ? Math.round(-nb.prev.d / 10) * 10 : 6000, cnt = 1, dir = 1;
        b.append(el("div", { class: "grp" }, "평행 복사 (간격을 알 때)"),
          numRow("간격", gap, 100, [3000, 4000, 5000, 6000, 7000, 8000, 9000], (v) => { gap = v; }),
          numRow("개수", cnt, 1, [1, 2, 3, 4, 5, 6], (v) => { cnt = v; }),
          el("div", { class: "btns" }, el("button", { class: "b gray", onclick: () => { dir = -1; doCopy(); } }, "◀/▼ 쪽으로 복사"),
            el("span", { class: "sp" }), el("button", { class: "b edit", onclick: () => { dir = 1; doCopy(); } }, "▶/▲ 쪽으로 복사")));
        function doCopy() {
          const q = sk.pts, L = Math.hypot(q[2] - q[0], q[3] - q[1]) || 1;
          let nx = -(q[3] - q[1]) / L, ny = (q[2] - q[0]) / L; if (nx < -1e-9 || (Math.abs(nx) < 1e-9 && ny < 0)) { nx = -nx; ny = -ny; }   // +x / +y 쪽
          const made = []; let src = sk;
          for (let k = 1; k <= cnt; k++) { const g = shifted(sk, nx * gap * k * dir, ny * gap * k * dir); delete g.uid; delete g.updated; g.text = nextAxisName(src.text);
            src = add(g, false); made.push(src); }
          st.undo.push({ t: "multi", list: made }); close(); toast(`축 ${cnt}개 복사 (간격 ${gap.toLocaleString()} mm)`);
        }
      } else if (sk.kind === "dim") {
        const geomL = Math.round(Math.hypot(sk.pts[2] - sk.pts[0], sk.pts[3] - sk.pts[1]));
        b.append(numRow("치수값 (mm)", w.val || geomL, 10, [], (v) => { w.val = v; }));
        b.append(el("p", { class: "small" }, `지금 축척으로 잰 길이 ${geomL.toLocaleString()} mm`));
        if (S.sheet.extKind && !S.sheet.members.length) b.append(el("button", { class: "val wide", onclick: () => { close(); calibrateWith(sk); } },
          el("b", {}, "📏 이 치수로 축척 맞추기"), el("small", {}, "실제 길이를 넣으면 도면 축척을 바꿉니다 (그전에 그린 부재 크기·치수값은 그대로)")));
      }
      b.append(el("div", { class: "grp" }, "색깔"));
      const cs = el("div", { class: "sk-colors-pick" });
      const rc = () => { cs.innerHTML = ""; for (const c of COLORS) cs.append(el("button", { class: "sw" + (c === w.color ? " on" : ""), style: `--c:${c}`, onclick: () => { w.color = c; rc(); } })); };
      rc(); b.append(cs);
      b.append(el("div", { class: "btns" },
        el("button", { class: "b danger", onclick: () => { close(); remove(sk); toast(`${KIND_NM[sk.kind]} 삭제 — ↶ 되돌리기 가능`); } }, "삭제"),
        el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "취소"),
        el("button", { class: "b ok", onclick: () => {
          if (nameInp) { const nv = nameInp.value.trim(); if (nv !== (prev.name || "") && !(w.auto && nv === autoNameFor(w))) w.auto = false; w.name = nv; }
          if (sk.kind === "column") { const [cx, cy] = colCenter(sk); w.pts = colPts(cx, cy, w.b, w.h); }
          if (w.auto && PREFIX[sk.kind] && sizeKey(w) !== sizeKey(prev) && (!nameInp || nameInp.value.trim() === (prev.name || ""))) w.name = autoNameFor(w);
          Object.assign(sk, w); modify(sk, prev); close();
        } }, "저장")));
    });
  }

  // ---- 치수로 축척 맞추기: 그 치수만 새 값, 나머지 부재 크기·치수값은 그대로
  function calibrateWith(sk) {
    const geomL = Math.hypot(sk.pts[2] - sk.pts[0], sk.pts[3] - sk.pts[1]);
    if (geomL < 1) return;
    const v = parseFloat(prompt(`이 치수의 실제 길이 (mm)\n(지금 도면상 ${Math.round(geomL).toLocaleString()} mm — 도면 치수표기 값을 적으세요)`, ""));
    if (!(v > 0)) return;
    const prev = clone(sk); sk.val = Math.round(v); write(sk, false); st.undo.push({ t: "mod", sk, prev });
    if (window.NS && NS.rescale) NS.rescale(v / geomL, sk.pts[0], sk.pts[1]);
  }
  function dimAt(x, y) { return hitItem(x, y, ["dim"]); }

  // ------------------------------------------------------------------ drawing
  const textPx = (sk) => sk.h ? Math.max(9, Math.min(600, sk.h * S.view.s)) : 15;     // (v2.76) 손글씨 글자 = 높이(mm) 대로
  function label(t, x, y, col, size = 12, align = "center") {
    ctx.font = `bold ${size}px sans-serif`; ctx.textAlign = align; ctx.textBaseline = "middle";
    ctx.lineWidth = 3.5; ctx.strokeStyle = "#fff"; ctx.strokeText(t, x, y); ctx.fillStyle = col; ctx.fillText(t, x, y);
  }
  function band(p, half) {                        // 두께 있는 선 (벽·복선 보) → 화면 다각형 네 점
    const L = Math.hypot(p[2] - p[0], p[3] - p[1]) || 1, nx = -(p[3] - p[1]) / L * half, ny = (p[2] - p[0]) / L * half;
    return [scr(p[0] + nx, p[1] + ny), scr(p[2] + nx, p[3] + ny), scr(p[2] - nx, p[3] - ny), scr(p[0] - nx, p[1] - ny)];
  }
  function signature(sk) {                      // 누가 그렸는지 (작성자 서명) — 확대했을 때 작게
    if (!sk.inspector || !showSign()) return;
    const p = sk.pts; let at = null;
    if (sk.kind === "column") { const a = scr(p[0], p[1]), b = scr(p[2], p[3]); if (Math.abs(b[0] - a[0]) > 18) at = [(a[0] + b[0]) / 2, Math.max(a[1], b[1]) + 9]; }
    else if (sk.kind === "text") { const v = scr(p[0], p[1]); at = [v[0], v[1] + 15]; }
    else if (p.length >= 4) { const n = p.length, a = scr(p[n - 4], p[n - 3]), b = scr(p[n - 2], p[n - 1]);
      if (Math.hypot(b[0] - scr(p[0], p[1])[0], b[1] - scr(p[0], p[1])[1]) > 40) at = [b[0] + (b[0] - a[0] >= 0 ? 6 : -6), b[1] + 12]; }
    if (!at || at[0] < -40 || at[1] < -40 || at[0] > VW + 40 || at[1] > VH + 40) return;
    ctx.save(); ctx.font = "italic 10px sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.globalAlpha = 0.85;
    const t = "✍ " + sk.inspector; ctx.lineWidth = 3; ctx.strokeStyle = "#fff"; ctx.strokeText(t, at[0], at[1]); ctx.fillStyle = "#475569"; ctx.fillText(t, at[0], at[1]);
    ctx.restore();
  }
  // (v2.116) 평면도의 전개도 표시: 굵은 선 + 선을 바라보는 삼각형(안에 이름). 삼각형은 첫 점 → 둘째 점 방향의 오른편. a · b = 화면 좌표
  //   PC 화면(survey_app.py _draw_dev_mark) · DXF(survey_dxf.py) 와 같은 모양
  const DEV_W = 7, DEV_GAP = 5.5, DEV_H = 21, DEV_HALF = 12.5;      // 선 굵기 · 선과 꼭짓점 사이 · 삼각형 높이 · 밑변 절반 (화면 px) — 삼각형은 처음(42 · 25)의 0.5배
  function devMark(a, b, name, col) {
    const L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, ux = (b[0] - a[0]) / L, uy = (b[1] - a[1]) / L, nx = -uy, ny = ux;     // n = 오른편 (화면은 아래가 +y)
    const mx = (a[0] + b[0]) / 2, my = (a[1] + b[1]) / 2, at = (n, u) => [mx + nx * n + ux * u, my + ny * n + uy * u], far = DEV_GAP + DEV_H;
    ctx.save(); ctx.setLineDash([]); ctx.strokeStyle = col; ctx.lineCap = "butt"; ctx.lineJoin = "miter";
    ctx.lineWidth = DEV_W; ctx.beginPath(); ctx.moveTo(...a); ctx.lineTo(...b); ctx.stroke();
    const t = String(name || ""); if (t) label(t, ...at(DEV_GAP + DEV_H * 0.67, 0), col, t.length > 2 ? 7 : t.length > 1 ? 8.5 : 11);      // 글자 먼저 — 흰 테두리가 삼각형 변을 지우지 않게
    ctx.strokeStyle = col; ctx.lineWidth = 1.75; ctx.beginPath(); ctx.moveTo(...at(DEV_GAP, 0)); ctx.lineTo(...at(far, DEV_HALF)); ctx.lineTo(...at(far, -DEV_HALF)); ctx.closePath(); ctx.stroke();
    ctx.restore();
  }
  function showSign() { try { return localStorage.getItem("skSign") !== "0"; } catch (e) { return true; } }
  function drawOne(sk, live, sel) {
    const p = sk.pts, col = colorOf(sk);
    ctx.save(); ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineCap = "round"; ctx.lineJoin = "round";
    if (live) ctx.setLineDash([8, 5]);
    const halo = (fn) => { if (!sel) return; ctx.save(); ctx.setLineDash([]); ctx.strokeStyle = "#f59e0bcc"; ctx.lineWidth = 9; ctx.lineCap = "round"; fn(); ctx.restore(); };
    if (sk.kind === "beam" || sk.kind === "wall") {
      const a = scr(p[0], p[1]), b = scr(p[2], p[3]);
      const thick = sk.kind === "wall" ? (sk.t || st.wallT) : (sk.w || st.beamW);
      const wpx = thick * S.view.s;
      halo(() => { ctx.lineWidth = Math.max(12, wpx + 8); ctx.beginPath(); segTo(a, b); ctx.stroke(); });
      if (sk.kind === "wall") {
        if (wpx >= 5) { const q = band(p, thick / 2); ctx.globalAlpha = 0.45; ctx.beginPath(); q.forEach((v, i) => i ? ctx.lineTo(...v) : ctx.moveTo(...v)); ctx.closePath(); ctx.fill();
          ctx.globalAlpha = 1; ctx.lineWidth = 1.5; ctx.stroke(); }
        else { ctx.lineWidth = 6; ctx.globalAlpha = 0.75; ctx.beginPath(); segTo(a, b); ctx.stroke(); ctx.globalAlpha = 1; }
      } else if ((sk.dbl ?? (live && st.dbl)) && wpx >= 3) {
        const q = band(p, thick / 2); ctx.lineWidth = 2;
        ctx.beginPath(); segTo(q[0], q[1]); segTo(q[3], q[2]); ctx.stroke();
        ctx.lineWidth = 1; ctx.setLineDash([6, 3]); ctx.globalAlpha = 0.6; ctx.beginPath(); segTo(a, b); ctx.stroke(); ctx.globalAlpha = 1; if (!live) ctx.setLineDash([]);
      } else {
        ctx.lineWidth = 4.5; ctx.beginPath(); segTo(a, b); ctx.stroke();
        ctx.setLineDash([]); for (const v of [a, b]) { ctx.beginPath(); ctx.arc(v[0], v[1], 3.5, 0, 7); ctx.fill(); }
      }
      const L = Math.hypot(p[2] - p[0], p[3] - p[1]), mx = (a[0] + b[0]) / 2, my = (a[1] + b[1]) / 2;
      ctx.setLineDash([]);
      if (live) label(`${(L / 1000).toFixed(2)} m`, mx, my - 12, col);
      else if (sk.name && Math.hypot(b[0] - a[0], b[1] - a[1]) > 30) label(sk.name, mx, my - Math.max(10, wpx / 2 + 8), col, 12);
    } else if (sk.kind === "column") {
      const a = scr(p[0], p[1]), b = scr(p[2], p[3]);
      const x = Math.min(a[0], b[0]), y = Math.min(a[1], b[1]), w = Math.max(Math.abs(b[0] - a[0]), 4), h = Math.max(Math.abs(b[1] - a[1]), 4);
      halo(() => { ctx.lineWidth = 6; ctx.strokeRect(x - 3, y - 3, w + 6, h + 6); });
      ctx.globalAlpha = 0.35; ctx.fillRect(x, y, w, h); ctx.globalAlpha = 1; ctx.lineWidth = 2.5; ctx.strokeRect(x, y, w, h);
      ctx.beginPath(); ctx.moveTo(x, y); ctx.lineTo(x + w, y + h); ctx.moveTo(x + w, y); ctx.lineTo(x, y + h); ctx.lineWidth = 1; ctx.stroke();
      ctx.setLineDash([]);
      const bw = sk.b || Math.abs(p[2] - p[0]), bh = sk.h || Math.abs(p[3] - p[1]);
      if (live || w > 26) label((sk.name ? sk.name + " " : "") + `${Math.round(bw)}×${Math.round(bh)}`, x + w / 2, y - 9, col, 11);
    } else if (sk.kind === "free") {
      const path = () => { ctx.beginPath(); for (let i = 0; i < p.length; i += 2) { const v = scr(p[i], p[i + 1]); i ? ctx.lineTo(v[0], v[1]) : ctx.moveTo(v[0], v[1]); } if (sk.fill) ctx.closePath(); };
      halo(() => { path(); ctx.stroke(); });
      if (sk.fill) {                                // 사각형·다각형·자유형: 반투명 솔리드 (도면이 비쳐 보이게) / 해치 무늬
        path();
        if (sk.hatch === "none") { /* (v2.76) 채움 없음 = 테두리만 */ }
        else if (sk.hatch) { const fs0 = ctx.fillStyle; ctx.fillStyle = hatchPattern(ctx, sk.hatch, col); ctx.globalAlpha = 0.85; ctx.fill(); ctx.fillStyle = fs0; }
        else { ctx.globalAlpha = 0.28; ctx.fill(); }
        ctx.globalAlpha = 1;
      }
      ctx.lineWidth = sk.fill ? 2 : 3; path(); ctx.stroke();
    } else if (sk.kind === "axis") {
      const a = scr(p[0], p[1]), b = scr(p[2], p[3]), L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
      const ux = (b[0] - a[0]) / L, uy = (b[1] - a[1]) / L, R = 13;
      halo(() => { ctx.lineWidth = 7; ctx.beginPath(); segTo(a, b); ctx.stroke(); });
      ctx.save(); if (!sel && !live) ctx.globalAlpha = 0.35;          // 축선은 배경처럼 옅게
      ctx.lineWidth = 1.5; ctx.setLineDash([14, 4, 3, 4]);
      ctx.beginPath(); segTo(a, b); ctx.stroke(); ctx.setLineDash([]); ctx.restore();
      // 버블: 축 끝이 화면 밖이면 화면 가장자리에 (확대·축소해도 항상 보이게)
      const M = R + 4, inR = (v) => v[0] >= M && v[1] >= M && v[0] <= VW - M && v[1] <= VH - M;
      let t0 = -Infinity, t1 = Infinity;            // a + (b-a)·t 가 화면 안쪽 사각형에 드는 범위
      for (const [o, d, lo, hi] of [[a[0], b[0] - a[0], M, VW - M], [a[1], b[1] - a[1], M, VH - M]]) {
        if (Math.abs(d) < 1e-9) { if (o < lo || o > hi) { t0 = 1; t1 = 0; } continue; }
        let ta = (lo - o) / d, tb = (hi - o) / d; if (ta > tb) [ta, tb] = [tb, ta]; t0 = Math.max(t0, ta); t1 = Math.min(t1, tb);
      }
      const ends = [];
      if (t0 <= t1) {
        const P = (t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
        ends.push(inR(a) ? [a[0] - ux * R, a[1] - uy * R] : (t0 > 0 && t0 < 1 ? P(t0) : null));
        ends.push(inR(b) ? [b[0] + ux * R, b[1] + uy * R] : (t1 > 0 && t1 < 1 ? P(t1) : null));
      }
      if (sk.text || live) for (const e of ends) {
        if (!e) continue;
        const [cx, cy] = e;
        ctx.fillStyle = "#fff"; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(cx, cy, R, 0, 7); ctx.fill(); ctx.stroke();
        ctx.fillStyle = col; ctx.font = `bold ${(sk.text || "").length > 2 ? 10 : 12}px sans-serif`; ctx.textAlign = "center"; ctx.textBaseline = "middle";
        ctx.fillText(sk.text || "?", cx, cy + 0.5);
      }
    } else if (sk.kind === "dim" && sk.dev) {            // (v2.116) 전개도 구간 = 굵은 선 + 삼각형 (치수 글자 없음)
      const a = scr(p[0], p[1]), b = scr(p[2], p[3]);
      halo(() => { ctx.lineWidth = DEV_W + 8; ctx.beginPath(); segTo(a, b); ctx.stroke(); });
      devMark(a, b, sk.dev, col);
    } else if (sk.kind === "dim") {
      const a = scr(p[0], p[1]), b = scr(p[2], p[3]), L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
      const ux = (b[0] - a[0]) / L, uy = (b[1] - a[1]) / L;
      halo(() => { ctx.lineWidth = 8; ctx.beginPath(); segTo(a, b); ctx.stroke(); });
      ctx.lineWidth = 1.6; ctx.beginPath(); segTo(a, b); ctx.stroke(); ctx.setLineDash([]);
      ctx.lineWidth = 2;
      for (const v of [a, b]) { ctx.beginPath(); ctx.moveTo(v[0] - (ux + uy) * 6, v[1] - (uy - ux) * 6); ctx.lineTo(v[0] + (ux + uy) * 6, v[1] + (uy - ux) * 6); ctx.stroke();      // 사선 틱
        ctx.beginPath(); ctx.moveTo(v[0] + uy * 9, v[1] - ux * 9); ctx.lineTo(v[0] - uy * 9, v[1] + ux * 9); ctx.lineWidth = 1; ctx.stroke(); ctx.lineWidth = 2; }
      const val = live ? Math.hypot(p[2] - p[0], p[3] - p[1]) : sk.val;
      const ang = Math.atan2(b[1] - a[1], b[0] - a[0]), up = ang > Math.PI / 2 || ang < -Math.PI / 2 ? ang + Math.PI : ang;
      ctx.save(); ctx.translate((a[0] + b[0]) / 2, (a[1] + b[1]) / 2); ctx.rotate(up);
      label(Math.round(val).toLocaleString(), 0, -10, col, 12); ctx.restore();
    } else if (sk.kind === "text" && sk.dev && st.list.some((d) => d.kind === "dim" && d.dev === sk.dev && !d.deleted)) {
      /* 예전(v2.75) 'A' 글자 — 구간 표시(devMark)가 대신 그림 */
    } else if (sk.kind === "text") {
      const v = scr(p[0], p[1]), fs = textPx(sk);
      ctx.font = `bold ${fs}px sans-serif`; const tw = ctx.measureText(sk.text).width;
      halo(() => { ctx.lineWidth = 3; ctx.strokeRect(v[0] - tw / 2 - 4, v[1] - fs * 0.8, tw + 8, fs * 1.6); });
      ctx.setLineDash([]); label(sk.text, v[0], v[1], col, fs);
      if (sk.dev) { const w = Math.max(26, sk.text.length * 13 + 12); ctx.strokeStyle = col; ctx.lineWidth = 2; ctx.strokeRect(v[0] - w / 2, v[1] - 14, w, 28); }     // (v2.75) 전개도 이름 = 네모
    } else if (sk.kind === "img") {                 // 손으로 그린 그림 (크기·회전)
      const v = scr(p[0], p[1]), w = sk.w * S.view.s, h = w * (sk.ar || 0.6), im = imgOf(sk);
      ctx.save(); ctx.translate(v[0], v[1]); ctx.rotate(-(sk.rot || 0) * Math.PI / 180);
      if (im && im.complete && im.naturalWidth) ctx.drawImage(im, -w / 2, -h / 2, w, h);
      if (sel || live) { ctx.setLineDash([6, 4]); ctx.lineWidth = 1.5; ctx.strokeStyle = "#f28c28"; ctx.strokeRect(-w / 2, -h / 2, w, h); ctx.setLineDash([]); }
      ctx.restore();
    }
    ctx.restore();
  }
  const IMG_CACHE = new Map();
  function imgOf(sk) {
    const key = sk.uid + ":" + (sk.img || "").length;
    let im = IMG_CACHE.get(key);
    if (!im) { im = new Image(); im.onload = () => draw(); im.src = sk.img; IMG_CACHE.set(key, im); }
    return im;
  }
  // 평행한 축 사이 간격 자동 표시
  // 평행한 축 사이 간격 [{p1, p2, d}] — offW: 축 끝(버블)에서 바깥으로 띄울 거리 (도면 단위)
  function axisGaps(offW, minD = 0) {
    const ax = st.list.filter((a) => a.kind === "axis"), out = [];
    if (ax.length < 2) return out;
    const groups = [];
    for (const a of ax) {
      const p = a.pts, L = Math.hypot(p[2] - p[0], p[3] - p[1]); if (L < 1) continue;
      let ux = (p[2] - p[0]) / L, uy = (p[3] - p[1]) / L; if (ux < -1e-9 || (Math.abs(ux) < 1e-9 && uy < 0)) { ux = -ux; uy = -uy; }
      let g = groups.find((G) => Math.abs(G.ux * uy - G.uy * ux) < 0.02);
      if (!g) groups.push(g = { ux, uy, items: [] });
      g.items.push(a);
    }
    for (const g of groups) {
      if (g.items.length < 2) continue;
      const nx = -g.uy, ny = g.ux;
      const rows = g.items.map((a) => { const p = a.pts, s0 = p[0] * g.ux + p[1] * g.uy, s1 = p[2] * g.ux + p[3] * g.uy;
        return { a, off: p[0] * nx + p[1] * ny, smax: Math.max(s0, s1) }; }).sort((A1, B1) => A1.off - B1.off);
      const top = Math.max(...rows.map((r) => r.smax)) + offW;
      for (let i = 0; i + 1 < rows.length; i++) {
        const d = rows[i + 1].off - rows[i].off; if (d < minD) continue;
        out.push({ p1: [g.ux * top + nx * rows[i].off, g.uy * top + ny * rows[i].off], p2: [g.ux * top + nx * rows[i + 1].off, g.uy * top + ny * rows[i + 1].off], d });
      }
    }
    return out;
  }
  // 축간 간격: 버블 쪽(화면 가장자리 안쪽)에 치수선 — 화면 좌표로 계산
  function drawAxisGaps() {
    const ax = st.list.filter((a) => a.kind === "axis" && shown(a)); if (ax.length < 2) return;
    const VW = $("#cv").getBoundingClientRect().width, VH = $("#cv").getBoundingClientRect().height, R = 13, M = R + 4;
    const groups = [];
    for (const a of ax) {
      const p = a.pts, L = Math.hypot(p[2] - p[0], p[3] - p[1]); if (L < 1) continue;
      let ux = (p[2] - p[0]) / L, uy = (p[3] - p[1]) / L; if (ux < -1e-9 || (Math.abs(ux) < 1e-9 && uy < 0)) { ux = -ux; uy = -uy; }
      let g = groups.find((G) => Math.abs(G.ux * uy - G.uy * ux) < 0.02);
      if (!g) groups.push(g = { ux, uy, items: [] });
      g.items.push(a);
    }
    ctx.save();
    for (const g of groups) {
      if (g.items.length < 2) continue;
      const nx = -g.uy, ny = g.ux;
      const rows = g.items.map((a) => {
        const p = a.pts, s0 = p[0] * g.ux + p[1] * g.uy, s1 = p[2] * g.ux + p[3] * g.uy;
        const [A0, B0] = s0 <= s1 ? [[p[0], p[1]], [p[2], p[3]]] : [[p[2], p[3]], [p[0], p[1]]];
        return { a, off: p[0] * nx + p[1] * ny, A: scr(...A0), B: scr(...B0) };
      }).sort((r1, r2) => r1.off - r2.off);
      let su = (() => { const r0 = rows[0], L = Math.hypot(r0.B[0] - r0.A[0], r0.B[1] - r0.A[1]) || 1; return [(r0.B[0] - r0.A[0]) / L, (r0.B[1] - r0.A[1]) / L]; })();
      if (Math.abs(su[1]) > Math.abs(su[0]) && su[1] < 0) {        // 세로 축: 치수는 아래쪽 버블 옆 (위는 버튼에 가려짐)
        for (const r of rows) [r.A, r.B] = [r.B, r.A]; su = [-su[0], -su[1]];
      }
      // 각 축의 화면 안쪽 끝(버블 자리)까지의 su 방향 거리 → 가장 안쪽 끝에서 버블 하나만큼 안으로
      let edge = Infinity;
      for (const r of rows) {
        let t1 = Infinity, t0 = -Infinity; const d = [r.B[0] - r.A[0], r.B[1] - r.A[1]];
        for (const [o, dd, lo, hi] of [[r.A[0], d[0], M, VW - M], [r.A[1], d[1], M, VH - M]]) {
          if (Math.abs(dd) < 1e-9) { if (o < lo || o > hi) { t0 = 1; t1 = 0; } continue; }
          let ta = (lo - o) / dd, tb = (hi - o) / dd; if (ta > tb) [ta, tb] = [tb, ta]; t0 = Math.max(t0, ta); t1 = Math.min(t1, tb);
        }
        if (t0 > t1) continue;
        const tt = Math.min(1, t1), E = [r.A[0] + d[0] * tt, r.A[1] + d[1] * tt];
        edge = Math.min(edge, E[0] * su[0] + E[1] * su[1]);
      }
      if (!isFinite(edge)) continue;
      const pos = edge - (2 * R + 12);
      const at = (r) => { const t = pos - (r.A[0] * su[0] + r.A[1] * su[1]); return [r.A[0] + su[0] * t, r.A[1] + su[1] * t]; };
      for (let i = 0; i + 1 < rows.length; i++) {
        const d = rows[i + 1].off - rows[i].off; if (d < 1) continue;
        const a = at(rows[i]), b = at(rows[i + 1]), sl = Math.hypot(b[0] - a[0], b[1] - a[1]);
        if (sl < 18) continue;
        if (Math.max(a[0], b[0]) < 0 || Math.min(a[0], b[0]) > VW || Math.max(a[1], b[1]) < 0 || Math.min(a[1], b[1]) > VH) continue;
        ctx.globalAlpha = 1; ctx.strokeStyle = "#be123c"; ctx.lineWidth = 1.2; ctx.beginPath(); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); ctx.stroke();
        for (const v of [a, b]) { ctx.beginPath(); ctx.moveTo(v[0] - su[0] * 5, v[1] - su[1] * 5); ctx.lineTo(v[0] + su[0] * 5, v[1] + su[1] * 5); ctx.stroke(); }
        if (sl > 34) {
          const ang = Math.atan2(b[1] - a[1], b[0] - a[0]), upA = ang > Math.PI / 2 || ang < -Math.PI / 2 ? ang + Math.PI : ang;
          ctx.save(); ctx.translate((a[0] + b[0]) / 2, (a[1] + b[1]) / 2); ctx.rotate(upA); label(Math.round(d).toLocaleString(), 0, -8, "#be123c", 12); ctx.restore();
        }
      }
    }
    ctx.restore();
  }
  function drawSnap() {
    const m = st.snapMark; if (!m || !(st.cur || st.pend)) return;
    const [x, y] = scr(...m.p); ctx.save(); ctx.strokeStyle = "#16a34a"; ctx.lineWidth = 2;
    if (m.type === "int") { ctx.beginPath(); ctx.moveTo(x - 7, y - 7); ctx.lineTo(x + 7, y + 7); ctx.moveTo(x + 7, y - 7); ctx.lineTo(x - 7, y + 7); ctx.stroke(); }
    else if (m.type === "on") { ctx.beginPath(); ctx.moveTo(x, y - 8); ctx.lineTo(x + 7, y + 5); ctx.lineTo(x - 7, y + 5); ctx.closePath(); ctx.stroke(); }
    else if (m.type === "mid") { ctx.beginPath(); ctx.arc(x, y, 7, 0, 7); ctx.stroke(); }
    else ctx.strokeRect(x - 6, y - 6, 12, 12);
    ctx.restore();
  }
  function drawGrid() {
    if (!gridOn()) return;
    const r = $("#cv").getBoundingClientRect(), v = S.view;
    let g = st.gridStep, k = 1;
    while (g * k * v.s < 8 && k < 1e6) k *= (String(k)[0] === "1" ? 5 : 2);   // 너무 촘촘하면 ×5, ×10, ×50 …
    const step = g * k;
    const x0 = v.ox, x1 = v.ox + r.width / v.s, y1 = v.oy, y0 = v.oy - r.height / v.s;
    ctx.save(); ctx.lineWidth = 1;
    for (const pass of [0, 1]) {
      ctx.strokeStyle = pass ? "rgba(71,85,105,.30)" : "rgba(100,116,139,.14)"; ctx.beginPath();
      for (let x = Math.ceil(x0 / step) * step; x <= x1; x += step) {
        if (!!pass !== (Math.abs(Math.round(x / step) % 5) === 0)) continue;
        const sx = Math.round((x - v.ox) * v.s) + 0.5; ctx.moveTo(sx, 0); ctx.lineTo(sx, r.height);
      }
      for (let y = Math.ceil(y0 / step) * step; y <= y1; y += step) {
        if (!!pass !== (Math.abs(Math.round(y / step) % 5) === 0)) continue;
        const sy = Math.round((v.oy - y) * v.s) + 0.5; ctx.moveTo(0, sy); ctx.lineTo(r.width, sy);
      }
      ctx.stroke();
    }
    ctx.fillStyle = "rgba(51,65,85,.75)"; ctx.font = "11px sans-serif"; ctx.textAlign = "left"; ctx.textBaseline = "alphabetic";
    ctx.fillText(`격자 ${step.toLocaleString()}${k > 1 ? ` (설정 ${g.toLocaleString()})` : ""}${st.gridSnap ? " · 스냅" : ""}`, 8, r.height - 8);
    ctx.restore();
  }
  function drawAll() {
    if (!S.sheet) return;
    drawGrid();
    const skOff = hidden() && S.mode !== "sketch";       // 스케치 전체 끔 (PC 인식부재는 따로)
    drawAxisGaps();
    for (const sk of st.list) { if (!shown(sk) || (skOff && sk.src !== "pc" && !isDevMark(sk))) continue; drawOne(sk, false, sk.uid === st.sel || !!(st.selSet && st.selSet.has(sk.uid))); if (sk.kind !== "axis" && sk.kind !== "dim" && !sk.dev) signature(sk); }
    if (st.ghost) { ctx.save(); ctx.globalAlpha = 0.6; drawOne(st.ghost, true); ctx.restore(); }
    if (st.cur) drawOne(st.cur, true);
    if (st.draft && st.draft.pts.length) {          // 연속직선·다각형 그리는 중: 찍은 점
      const d = st.draft, pts = d.to ? [...d.pts, ...d.to] : d.pts; if (pts.length >= 4) drawOne(Object.assign({}, d, { pts, fill: d.fill && pts.length >= 6 }), true);
      ctx.save(); ctx.fillStyle = d.color; for (let i = 0; i < d.pts.length; i += 2) { const v = w2s(d.pts[i], d.pts[i + 1]); ctx.beginPath(); ctx.arc(v[0], v[1], i ? 4 : 6, 0, 7); ctx.fill(); } ctx.restore();
    }
    if (st.tf) tfDraw();
    drawArea();
    drawInk();
    drawGrips();
    drawSnap();
  }
  // ---- (v2.76) 손글씨 → 글자: 도면 위에 쓴 획 그리기 · 변환
  function drawInk() {
    const L = st.ink.strokes.concat(st.ink.cur ? [st.ink.cur] : []); if (!L.length) return;
    ctx.save(); ctx.strokeStyle = st.color; ctx.lineWidth = 3; ctx.lineCap = "round"; ctx.lineJoin = "round"; ctx.globalAlpha = 0.85;
    for (const s0 of L) { ctx.beginPath(); s0.x.forEach((x, i) => { const v = w2s(x, s0.y[i]); i ? ctx.lineTo(v[0], v[1]) : ctx.moveTo(v[0], v[1]); }); ctx.stroke(); }
    const b = inkBox(); if (b && !st.ink.cur) { const a = w2s(b[0], b[3]), z = w2s(b[2], b[1]); ctx.globalAlpha = 0.7; ctx.setLineDash([5, 4]); ctx.lineWidth = 1.2; ctx.strokeStyle = "#64748b";
      ctx.strokeRect(a[0] - 6, a[1] - 6, z[0] - a[0] + 12, z[1] - a[1] + 12); }
    ctx.restore();
  }
  function inkBox() {
    const L = st.ink.strokes; if (!L.length) return null;
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const s0 of L) for (let i = 0; i < s0.x.length; i++) { x0 = Math.min(x0, s0.x[i]); x1 = Math.max(x1, s0.x[i]); y0 = Math.min(y0, s0.y[i]); y1 = Math.max(y1, s0.y[i]); }
    return [x0, y0, x1, y1];
  }
  function inkClear() { st.ink = { strokes: [], cur: null, t0: 0 }; buildSub(); draw(); }
  async function inkConvert() {
    const L = st.ink.strokes, b = inkBox(); if (!L.length || !b) { toast("먼저 도면 위에 펜으로 글자를 쓰세요"); return; }
    const k = Math.min(1, 240 / Math.max(1, (b[3] - b[1]) * S.view.s));          // 인식용 화면 좌표 (글자 높이 ~240px 이하)
    const sx = (x) => (x - b[0]) * S.view.s * k + 12, sy = (y) => (b[3] - y) * S.view.s * k + 12;
    const strokes = L.map((s0) => ({ x: s0.x.map(sx), y: s0.y.map(sy), t: s0.t.slice() }));
    const W = (b[2] - b[0]) * S.view.s * k + 24, H = (b[3] - b[1]) * S.view.s * k + 24;
    let cands = [];
    hint("손글씨 인식 중…");
    try { cands = window.hwRecognize ? await window.hwRecognize(strokes, W, H) : []; } catch (e) { cands = null; }
    hint("");
    const hmm = Math.max(50, Math.round((b[3] - b[1]) * 0.8 / 10) * 10);         // 쓴 크기 → 글자 높이 (mm)
    const at = [Math.round((b[0] + b[2]) / 2), Math.round((b[1] + b[3]) / 2)];
    let inp, useSize = true;
    sheet((bx) => {
      inp = el("input", { type: "text", class: "sk-input", value: (cands && cands[0]) || "", placeholder: cands === null ? "인식 실패 (인터넷 확인) — 직접 입력" : "인식한 글자" });
      const done = () => { const t = inp.value.trim(); if (!t) { toast("글자가 비어 있습니다"); return; } $("#modal").classList.remove("show");
        const sk = { kind: "text", color: st.color, pts: at, text: t, ink: 1 }; if (useSize) sk.h = hmm;
        add(sk); st.ink = { strokes: [], cur: null, t0: 0 }; buildSub(); draw(); toast(`글자 '${t}'${useSize ? ` · 높이 ${hmm.toLocaleString()}mm` : ""}`); };
      inp.addEventListener("keydown", (e) => { if (e.key === "Enter") done(); });
      const szBtn = el("button", { class: "on", onclick: () => { useSize = !useSize; szBtn.classList.toggle("on", useSize); szBtn.textContent = useSize ? `쓴 크기대로 (높이 ${hmm.toLocaleString()}mm)` : "기본 크기 (화면 글자)"; } },
        `쓴 크기대로 (높이 ${hmm.toLocaleString()}mm)`);
      bx.append(el("h3", {}, "✍ 손글씨 → 글자"),
        cands && cands.length ? el("div", { class: "sk-presets" }, cands.slice(0, 8).map((c, i) => el("button", { class: i ? "" : "on", onclick: () => { inp.value = c; bx.querySelectorAll(".sk-presets button").forEach((x) => x.classList.toggle("on", x.textContent === c)); } }, c))) :
          el("p", { class: "small" }, cands === null ? "인식하지 못했습니다 — 인터넷 연결을 확인하거나 아래에 직접 입력하세요" : "알아보지 못했습니다 — 직접 입력하거나 취소 후 다시 써 보세요"),
        el("div", { class: "inrow" }, inp, window.penBtn ? window.penBtn(inp, "✍") : ""),
        el("div", { class: "sk-presets" }, szBtn),
        el("div", { class: "btns" }, el("button", { class: "b gray", onclick: () => { $("#modal").classList.remove("show"); } }, "다시 쓰기"),
          el("button", { class: "b gray", onclick: () => { $("#modal").classList.remove("show"); inkClear(); } }, "획 지우기"),
          el("span", { class: "sp" }), el("button", { class: "b ok", onclick: done }, "글자로 넣기")));
    });
  }
  // ---- 점 잡고 끌어서 모양 바꾸기 (보·벽·치수·축 = 양끝점, 자유선·사각형·다각형 = 꺾인 점마다)
  function gripIdx(sk) {
    if (!sk || !sk.pts) return [];
    if (["beam", "wall", "dim", "axis"].includes(sk.kind)) return [0, 1];
    if (sk.kind !== "free") return [];
    const p = sk.pts, n = p.length / 2, closed = n > 2 && p[0] === p[p.length - 2] && p[1] === p[p.length - 1];
    const m = closed ? n - 1 : n;
    if (m > 60) return [0, m - 1];                 // 손으로 그린 곡선(점이 많음)은 양끝만
    return Array.from({ length: m }, (_, i) => i);
  }
  function gripAt(sk, sx, sy) {
    let best = -1, bd = 18;
    for (const i of gripIdx(sk)) { const v = w2s(sk.pts[2 * i], sk.pts[2 * i + 1]), d = Math.hypot(v[0] - sx, v[1] - sy); if (d < bd) { bd = d; best = i; } }
    return best;
  }
  function drawGrips() {
    if (!st.sel || st.pend && st.pend.mode === "move") return;
    const sk = st.list.find((o) => o.uid === st.sel); if (!sk || !mineSk(sk)) return;
    const ix = gripIdx(sk); if (!ix.length) return;
    ctx.save(); ctx.lineWidth = 1.5; ctx.strokeStyle = "#1d4ed8"; ctx.fillStyle = "#fff";
    for (const i of ix) {
      const v = w2s(sk.pts[2 * i], sk.pts[2 * i + 1]), on = st.pend && st.pend.mode === "grip" && st.pend.gi === i;
      ctx.fillStyle = on ? "#1d4ed8" : "#fff"; ctx.beginPath(); ctx.rect(v[0] - 6, v[1] - 6, 12, 12); ctx.fill(); ctx.stroke();
    }
    ctx.restore();
  }
  function updGrip(p, x, y) {
    const sk = st.list.find((o) => o.uid === p.orig.uid); if (!sk) return;
    const o = p.orig.pts, i = p.gi, n = o.length / 2;
    let q;
    if (["beam", "wall", "dim", "axis"].includes(sk.kind)) { const j = 1 - i; q = endPoint(o[2 * j], o[2 * j + 1], x, y, sk.uid); }      // 맞은편 끝점 기준 직교·스냅
    else {
      const j = i > 0 ? i - 1 : (n > 1 ? 1 : 0);
      q = endPoint(o[2 * j], o[2 * j + 1], x, y, sk.uid);                          // 앞 점 기준 직교·스냅
    }
    const pts = o.slice(); pts[2 * i] = q[0]; pts[2 * i + 1] = q[1];
    const closed = sk.kind === "free" && n > 2 && o[0] === o[o.length - 2] && o[1] === o[o.length - 1];
    if (closed && i === 0) { pts[pts.length - 2] = q[0]; pts[pts.length - 1] = q[1]; }
    sk.pts = pts;
    if (sk.kind === "dim") sk.val = Math.round(Math.hypot(pts[2] - pts[0], pts[3] - pts[1]));
    const L = Math.hypot(q[0] - o[2 * i], q[1] - o[2 * i + 1]);
    hint(sk.kind === "dim" ? `치수 ${sk.val.toLocaleString()} mm` : `점 이동 ${Math.round(L).toLocaleString()} mm`);
  }
  function finishGrip(p) {
    const sk = st.list.find((o) => o.uid === p.orig.uid); if (!sk) return;
    if (JSON.stringify(sk.pts) === JSON.stringify(p.orig.pts)) return;
    modify(sk, p.orig);
  }

  // ------------------------------------------------------------------ 부재 목록 (조사 목록 자리에 표시)
  function members() {
    const ord = { beam: 0, column: 1, wall: 2, axis: 3, dim: 4, text: 5, free: 6, img: 7 };
    return st.list.filter((s) => ord[s.kind] != null).sort((a, b) => ord[a.kind] - ord[b.kind] ||
      String(a.name || a.text || "").localeCompare(String(b.name || b.text || ""), "ko", { numeric: true }));
  }
  function renderList() {
    if (window.TR && typeof window.renderList === "function") { window.renderList(); return; }      // 새 목록(tree.js)이 그림
    if ((S.mode !== "sketch" && S.listTab !== "sk") || typeof $ !== "function" || !$("#lt-b")) return;
    const ms = members();
    $("#listCount").textContent = `스케치 ${ms.length}개`;
    $("#lt-h").innerHTML = ""; $("#lt-h").append(el("tr", {}, ["이름", "종류", "크기", "길이(m)", "작성자"].map((t) => el("th", {}, t))));
    const tb = $("#lt-b"); tb.innerHTML = "";
    if (!ms.length) { tb.append(el("tr", {}, el("td", { colspan: "5", class: "empty" }, "부재·축·치수·자유선을 그리면 여기에 종류별 목록이 나옵니다 (자동네임: 보 G1~ · 기둥 C1~ · 벽 W1~)"))); return; }
    const lenOf = (sk) => { let L = 0; const p = sk.pts; if (sk.kind === "free") { for (let i = 2; i + 1 < p.length; i += 2) L += Math.hypot(p[i] - p[i - 2], p[i + 1] - p[i - 1]); return L; }
      return isLine(sk) ? Math.hypot(p[2] - p[0], p[3] - p[1]) : 0; };
    const selSk = st.list.find((x) => x.uid === st.sel);
    if (selSk && st.openAuto !== st.sel) { st.open.add(selSk.kind); st.openAuto = st.sel; }   // 도면에서 고른 것은 그 종류를 펼침
    const kinds = [...new Set(ms.map((x) => x.kind))];
    for (const kind of kinds) {
      const its = ms.filter((x) => x.kind === kind), open = st.open.has(kind);
      const tot = its.reduce((a, x) => a + lenOf(x), 0);
      const hr = el("tr", { class: "kgrp" + (open ? " open" : "") }, el("td", { colspan: "5" },
        `${open ? "▾" : "▸"} ${KIND_NM[kind]} ${its.length}개`, tot > 0 && kind !== "dim" ? el("small", {}, `합계 길이 ${(tot / 1000).toFixed(2)} m`) : ""));
      hr.addEventListener("click", () => { if (open) st.open.delete(kind); else st.open.add(kind); st.rowMenu = null; renderList(); });
      tb.append(hr);
      if (!open) continue;
      const MEM = { beam: 1, column: 1, wall: 1 };
      const itemRow = (sk, i, sub2) => {
        const L = lenOf(sk) ? (lenOf(sk) / 1000).toFixed(2) : "";
        const nm = sk.name || sk.text || (kind === "free" ? `${sk.pts.length === 4 ? "╱" : "〰"} ${i + 1}` : kind === "dim" ? `D${i + 1}` : kind === "img" ? `🖼 ${i + 1}` : "-");
        const tr = el("tr", { class: "sub" + (sub2 ? " sub2" : "") + (sk.uid === st.sel ? " sel" : "") + (shown(sk) ? "" : " hid") },
          el("td", {}, MEM[sk.kind] ? dragHandle(sk) : "", el("b", { style: `color:${sk.color || COLORS[0]}` }, nm)), el("td", {}, KIND_NM[sk.kind]), el("td", {}, sizeText(sk)), el("td", {}, L),
          el("td", { class: "sk-who" }, sk.inspector || ""));
        let lp = null, longed = false;
        tr.addEventListener("pointerdown", () => { longed = false; clearTimeout(lp); lp = setTimeout(() => { longed = true; rowMenu(tr, sk); }, 500); });
        for (const ev of ["pointerup", "pointerleave", "pointercancel"]) tr.addEventListener(ev, () => clearTimeout(lp));
        tr.addEventListener("contextmenu", (e) => e.preventDefault());
        tr.addEventListener("click", () => { if (longed) return; st.selSet = null;
          if (st.sel === sk.uid) { st.sel = null; draw(); renderList(); } else { focus(sk); st.openAuto = sk.uid; renderList(); } });      // 한 번 더 누르면 선택 해제
        tb.append(tr);
        if (st.rowMenu === sk.uid) tb.append(el("tr", { class: "sk-rowmenu" }, el("td", { colspan: "5" },
          el("button", { class: "b edit", onclick: () => { st.rowMenu = null; renderList(); editItem(sk); } }, "✎ 수정"),
          mineSk(sk) ? el("button", { class: "b danger", onclick: () => { st.rowMenu = null; remove(sk); toast(`${KIND_NM[sk.kind]} 삭제 — ↶ 되돌리기 가능`); } }, "삭제") : "",
          el("button", { class: "b gray", onclick: () => { st.rowMenu = null; renderList(); } }, "닫기"),
          el("small", {}, sk.inspector ? `✍ ${sk.inspector}${sk.date ? " · " + sk.date : ""}` : ""))));
      };
      // 같은 이름 + 같은 색깔은 한 줄로 묶음 → 누르면 같은 부재 목록
      const groups = new Map();
      its.forEach((sk) => { const k = sk.name ? `${kind}|${sk.name}|${colKey(sk)}` : `#${sk.uid}`; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(sk); });
      let idx = 0;
      for (const [gk, g] of groups) {
        if (g.length < 2) { itemRow(g[0], idx++); continue; }
        const gopen = st.openSub.has(gk) || g.some((x) => x.uid === st.sel), f = g[0];
        const tot2 = g.reduce((a, x) => a + lenOf(x), 0), selAll = st.selSet && g.every((x) => st.selSet.has(x.uid));
        const gr = el("tr", { class: "sub grp2" + (gopen ? " open" : "") + (selAll ? " sel" : "") },
          el("td", {}, MEM[kind] ? dragHandle(f) : "", el("b", { style: `color:${f.color || COLORS[0]}` }, `${gopen ? "▾" : "▸"} ${f.name}`), el("small", { class: "gcnt" }, ` ×${g.length}`)),
          el("td", {}, KIND_NM[kind]), el("td", {}, [...new Set(g.map(sizeText))].join(", ")), el("td", {}, tot2 ? (tot2 / 1000).toFixed(2) : ""),
          el("td", { class: "sk-who" }, [...new Set(g.map((x) => x.inspector || ""))].join(", ")));
        gr.addEventListener("click", () => {                 // 펼치기/접기 + 도면에 같은 부재 모두 표시
          if (st.openSub.has(gk) && selAll) { st.openSub.delete(gk); st.selSet = null; st.sel = null; }
          else { st.openSub.add(gk); st.sel = null; st.selSet = new Set(g.map((x) => x.uid)); }
          draw(); renderList();
        });
        tb.append(gr);
        if (gopen) g.forEach((sk) => itemRow(sk, idx++, true)); else idx += g.length;
      }
    }
  }
  // ---- 목록 → 도면 끌어 놓기: 놓은 곳(또는 선택한) 부재에 이름·색깔·크기 적용
  function dragHandle(src) {
    const h = el("span", { class: "sk-drag", title: "도면의 부재로 끌어 놓으면 이름·색깔·크기가 같아집니다" }, "⠿");
    h.addEventListener("click", (e) => e.stopPropagation());
    h.addEventListener("pointerdown", (e) => {
      e.preventDefault(); e.stopPropagation();
      try { h.setPointerCapture(e.pointerId); } catch (er) { /* ignore */ }
      const ghost = el("div", { class: "sk-ghost", style: `border-color:${src.color || COLORS[0]}` }, `${src.name || KIND_NM[src.kind]} · ${sizeText(src)}`);
      document.body.append(ghost);
      const pos = (ev) => { ghost.style.left = ev.clientX + "px"; ghost.style.top = ev.clientY + "px"; };
      pos(e);
      const end = (ev, ok) => {
        h.removeEventListener("pointermove", pos); ghost.remove();
        if (!ok) return;
        const r = $("#cv").getBoundingClientRect();
        if (ev.clientX < r.left || ev.clientX > r.right || ev.clientY < r.top || ev.clientY > r.bottom) { hint("도면 위 부재에 놓으세요"); setTimeout(() => hint(""), 1500); return; }
        const [x, y] = s2w(ev.clientX - r.left, ev.clientY - r.top);
        const tgt = hitItem(x, y, [src.kind]) || st.list.find((o) => o.uid === st.sel && o.kind === src.kind);
        if (!tgt) { toast(`${KIND_NM[src.kind]} 위에 놓거나, 먼저 도면에서 ${KIND_NM[src.kind]}를 누른 뒤 끌어 오세요`, 2600); return; }
        applyProps(src, tgt);
      };
      h.addEventListener("pointermove", pos);
      h.addEventListener("pointerup", (ev) => end(ev, true), { once: true });
      h.addEventListener("pointercancel", (ev) => end(ev, false), { once: true });
    });
    return h;
  }
  function applyProps(src, tgt) {
    if (tgt.uid === src.uid) return;
    if (!mineSk(tgt)) { roToast(tgt); return; }
    const prev = clone(tgt);
    Object.assign(tgt, { name: src.name, color: src.color, auto: !!src.auto });
    if (tgt.kind === "beam") { tgt.w = src.w; tgt.dbl = !!src.dbl; }
    if (tgt.kind === "wall") tgt.t = src.t;
    if (tgt.kind === "column") { const c = colCenter(tgt); tgt.b = src.b; tgt.h = src.h; tgt.pts = colPts(c[0], c[1], src.b, src.h); }
    modify(tgt, prev); st.sel = tgt.uid;
    toast(`${KIND_NM[tgt.kind]} → ${tgt.name || ""} ${sizeText(tgt)}`);
  }
  // ---- 검측점 ↔ 스케치 부재 공유 (app.js: onSkMembers 로 검측 기록의 이름·크기 갱신)
  const MEMK = { beam: "보", column: "기둥", wall: "벽체" };
  function memberChanged(list) { if (window.onSkMembers) try { onSkMembers(list.filter((x) => MEMK[x.kind])); } catch (e) { console.error(e); } }
  function memberInfo(sk) {
    if (!sk || !MEMK[sk.kind]) return null;
    const size = sk.kind === "column" ? [sk.b, sk.h] : sk.kind === "wall" ? [sk.t, ""] : [sk.w, ""];
    const ko = sk.kind === "beam" ? (/^B/i.test(sk.name || "") ? "작은보" : "큰보") : sk.kind === "wall" ? "내력벽" : "기둥";     // 부재 종류 목록과 같게
    return { uid: sk.uid, kind: sk.kind, ko, name: sk.name || "", label: `${ko}${sk.name ? " " + sk.name : ""}`, b: size[0] ? String(Math.round(size[0])) : "", h: size[1] ? String(Math.round(size[1])) : "" };
  }
  function memberAt(x, y) {                       // 검측점 위치의 스케치 부재 (보·기둥·벽체) — 가장 가까운 것 (안쪽이면 0)
    const lim = tolW(18);
    let best = null;
    for (let i = st.list.length - 1; i >= 0; i--) {
      const sk = st.list[i]; if (!MEMK[sk.kind] || !shown(sk)) continue;
      const p = sk.pts;
      if (sk.kind === "column") {
        const [x0, x1] = [Math.min(p[0], p[2]), Math.max(p[0], p[2])], [y0, y1] = [Math.min(p[1], p[3]), Math.max(p[1], p[3])];
        const d = Math.hypot(Math.max(x0 - x, 0, x - x1), Math.max(y0 - y, 0, y - y1));
        if (d <= lim && (!best || d < best.d || (d === 0 && best.d === 0 && best.sk.kind !== "column"))) best = { sk, p: [x, y], d };
        continue;
      }
      const half = ((sk.kind === "wall" ? sk.t : sk.w) || 200) / 2, d = Math.max(0, distSeg2(x, y, ...p) - half);
      if (d <= lim && (!best || d < best.d)) {
        const L2 = (p[2] - p[0]) ** 2 + (p[3] - p[1]) ** 2 || 1, t = Math.max(0, Math.min(1, ((x - p[0]) * (p[2] - p[0]) + (y - p[1]) * (p[3] - p[1])) / L2));
        best = { sk, p: [p[0] + (p[2] - p[0]) * t, p[1] + (p[3] - p[1]) * t], d };
      }
    }
    return best;
  }
  const sameName = (sk) => st.list.filter((o) => o.kind === sk.kind && o.name && o.name === sk.name);
  // 검측 기록에서 크기를 바꿨을 때: all=true → 같은 이름 전체, 아니면 이 부재만 새 이름으로
  function setMemberSize(uid, b, h, opt = {}) {
    const sk = st.list.find((o) => o.uid === uid); if (!sk) return [];
    const targets = opt.all ? sameName(sk) : [sk], changed = [];
    for (const t of targets) {
      if (!mineSk(t)) continue;
      const prev = clone(t);
      if (t.kind === "beam") t.w = +b || t.w;
      if (t.kind === "wall") t.t = +b || t.t;
      if (t.kind === "column") { const c = colCenter(t); t.b = +b || t.b; t.h = +h || t.h; t.pts = colPts(c[0], c[1], t.b, t.h); }
      if (!opt.all && opt.name) { t.name = opt.name; t.auto = false; }
      modify(t, prev); changed.push(t);
    }
    return changed;
  }
  function nextMemberName(kind) {
    const pre = PREFIX[kind] || ""; const re = new RegExp("^" + pre + "(\\d+)$");
    const used = st.list.filter((o) => o.kind === kind).map((o) => (re.exec(o.name || "") || [])[1]).filter(Boolean).map(Number);
    return pre + (Math.max(0, ...used) + 1);
  }
  function rowMenu(tr, sk) {                     // 목록을 길게 누르면 수정·삭제 버튼
    try { navigator.vibrate && navigator.vibrate(25); } catch (e) { /* ignore */ }
    st.rowMenu = sk.uid; st.openAuto = sk.uid; focus(sk); renderList();
  }
  function focus(sk) {
    st.sel = sk.uid;
    const p = sk.pts, c = sk.kind === "column" ? colCenter(sk) : p.length < 4 ? [p[0], p[1]]
      : sk.kind === "free" ? [p[p.length >> 2 << 1], p[(p.length >> 2 << 1) + 1]] : [(p[0] + p[2]) / 2, (p[1] + p[3]) / 2];
    const [sx, sy] = w2s(...c), r = $("#cv").getBoundingClientRect();
    if (sx < 40 || sy < 40 || sx > r.width - 40 || sy > r.height - 40) { S.view.ox = c[0] - r.width / 2 / S.view.s; S.view.oy = c[1] + r.height / 2 / S.view.s; }
    draw();
  }

  // ------------------------------------------------------------------ toolbar
  function hintFor() {
    if (st.op === "move") return "끌어서 옮기기 · 길게 누르면 이동·복사·수정";
    if (st.op === "erase") return "지울 스케치를 누르세요";
    if (st.op === "area") return "끌어서 네모 → 그 안의 스케치를 고름 · 고른 것을 끌면 이동 · 꾹 누르면 복사/지우기";
    return { member: { beam: `끌어서 ${st.beamKind === "B" ? "보" : "거더"} 그리기 (${st.dbl ? "복선" : "단선"} B${st.beamW})`, column: `누르면 ${st.colB}×${st.colH} 기둥 · 끌면 ${st.colStep}단위 크기`,
      wall: `끌어서 벽 그리기 (두께 ${st.wallT})` }[st.mem],
      axis: st.axisMode === "free" ? "끌어서 축선 → 이름 · 꾹 누르면 간격·평행 복사" : `누르면 도면 전체 ${st.axisMode === "v" ? "세로" : "가로"} 축 → 이름 · 꾹 누르면 간격·평행 복사`, free: st.freeMode === "line" ? "끌어서 직선 그리기 (직교·스냅 적용)" : st.freeMode === "rect" ? "끌어서 사각형 (안 채움 · ▦ 무늬)" : st.freeMode === "pline" ? "끌어서 첫 직선 → 이어서 끌다 떼면 다음 점 → 완료" : st.freeMode === "poly" ? "끌어서 첫 변 → 이어서 끌다 떼면 다음 점 → 완료" : st.freeMode === "ffill" ? "자유선처럼 그리면 안이 채워짐 (▦ 무늬)" : "자유롭게 그리기", dim: "끌어서 거리 재기 · 치수를 누르면 수정/축척 맞추기",
      text: st.textMode === "ink" ? "도면 위에 펜으로 글자를 쓰고 [✔ 변환] — 쓴 자리 · 크기대로 글자가 들어갑니다" : "글자 넣을 곳을 누르세요" }[st.tool];
  }
  function chip(text, on, fn, cls = "") { return el("button", { class: (on ? "on " : "") + cls, onclick: fn }, text); }
  function pickNum(title, cur, chips, cb) {
    sheet((b) => {
      const inp = el("input", { type: "number", class: "sk-input", value: cur, inputmode: "numeric" });
      const done = (v) => { if (v > 0) { cb(Math.round(v)); $("#modal").classList.remove("show"); } };
      inp.addEventListener("keydown", (e) => { if (e.key === "Enter") done(+inp.value); });
      b.append(el("h3", {}, title), el("div", { class: "sk-presets" }, chips.map((c) => el("button", { class: c === cur ? "on" : "", onclick: () => done(c) }, String(c)))),
        inp, el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: () => $("#modal").classList.remove("show") }, "취소"),
          el("button", { class: "b ok", onclick: () => done(+inp.value) }, "확인")));
    });
  }
  const MEM_CHIPS = [["G", "━ 거더", "beam"], ["B", "─ 보", "beam"], ["C", "■ 기둥", "column"], ["W", "▬ 벽체", "wall"]];
  function buildSub() {
    const wrap = $("#skSub"); if (!wrap) return;
    // (v2.122) 모든 도구의 아래 줄을 좌우로 밀어서 봄 (작은 화면) — 다시 그려도 밀어 둔 자리 그대로
    const was = wrap.querySelector(".sub-scroll"), left = was && wrap.dataset.tool === st.tool ? was.scrollLeft : 0, box = el("div", { class: "sub-scroll" });
    fillSub(wrap, box);
    wrap.replaceChildren(...wrap.querySelectorAll(":scope > .sub-fix"), box); wrap.dataset.tool = st.tool || ""; box.scrollLeft = left;
  }
  function fillSub(wrap, box) {
    wrap.innerHTML = "";
    wrap.classList.toggle("hidden", st.tool !== "member" && st.tool !== "free" && st.tool !== "axis" && st.tool !== "text");
    paintTools();
    const set = (k, v) => { st[k] = v; if (["mem", "beamW", "colB", "wallT", "autoName"].includes(k)) st.preset = null;     // 직접 바꾸면 일람표 단면 해제
      saveOpts(); buildSub(); hint(hintFor()); setTimeout(() => hint(""), 1600); };
    if (st.tool === "axis") {
      box.append(chip("━ 가로", st.axisMode === "h", () => set("axisMode", "h")), chip("┃ 세로", st.axisMode === "v", () => set("axisMode", "v")),
        chip("╱ 자유", st.axisMode === "free", () => set("axisMode", "free")));
      return;
    }
    if (st.tool === "text") {                      // (v2.76) 글자 = ⌨ 직접 입력 (누른 곳) / ✍ 손글씨 인식 (도면에 쓰고 변환)
      const tm = (m) => () => { set("textMode", m); if (m !== "ink") inkClear(); hint(m === "ink" ? "도면 위에 펜으로 글자를 쓰고 [변환]" : "글자 넣을 곳을 누르세요"); setTimeout(() => hint(""), 1800); };
      box.append(chip("⌨ 직접 입력", st.textMode !== "ink", tm("type")), chip("✍ 손글씨 인식", st.textMode === "ink", tm("ink")));
      if (st.textMode === "ink") {
        const n = st.ink.strokes.length;
        box.append(el("button", { class: n ? "on" : "", onclick: inkConvert }, `✔ 변환${n ? ` (${n}획)` : ""}`),
          el("button", { onclick: () => { st.ink.strokes.pop(); buildSub(); draw(); } }, "↶ 획"),
          el("button", { onclick: inkClear }, "✕"));
      }
      return;
    }
    if (st.tool === "free") {
      const fm = (m) => () => { st.draft = null; set("freeMode", m); draw(); };
      box.append(chip("〰 자유선", !["line", "pline", "rect", "poly", "ffill"].includes(st.freeMode), fm("free")), chip("╱ 직선", st.freeMode === "line", fm("line")), chip("⌇ 연속직선", st.freeMode === "pline", fm("pline")),
        chip("▭ 사각형", st.freeMode === "rect", fm("rect")), chip("⬠ 다각형", st.freeMode === "poly", fm("poly")), chip("◌ 자유형", st.freeMode === "ffill", fm("ffill")));
      if (fillShape()) {                            // 채움 무늬 고르기 (기본 반투명 솔리드)
        const h = HATCHES.find((x) => x[0] === (st.hatch || "")) || HATCHES[0];
        box.append(chip(`▦ ${h[1]}`, !!st.hatch, () => sheet((b) => {
          b.append(el("h3", {}, "채움 무늬 — 사각형·다각형·자유형"), el("div", { class: "grid hatch-grid" }, HATCHES.map(([k, t]) => {
            const cv = el("canvas", { width: "56", height: "36" }), g = cv.getContext("2d");
            g.strokeStyle = st.color; g.lineWidth = k === "none" ? 2 : 1; g.strokeRect(1, 1, 54, 34);
            if (k !== "none") { g.fillStyle = k ? hatchPattern(g, k, st.color) : st.color; g.globalAlpha = k ? 1 : 0.28; g.fillRect(1, 1, 54, 34); }
            return el("button", { class: "opt" + ((st.hatch || "") === k ? " on" : ""), onclick: () => { $("#modal").classList.remove("show"); set("hatch", k); } }, cv, el("small", {}, t));
          })), el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: () => $("#modal").classList.remove("show") }, "닫기")));
        }), "val"));
      }
      if (tapDraft() && st.draft) {
        const n = st.draft.pts.length / 2;
        wrap.append(el("div", { class: "sub-fix" }, el("button", { class: "on", onclick: draftFinish }, `✔ 완료${n ? ` (${n}점)` : ""}`),
          el("button", { onclick: draftPop }, "↶ 점"),
          el("button", { title: "그리던 것 지우기", onclick: () => { st.draft = null; buildSub(); draw(); } }, "✕")));
      }
      return;
    }
    if (st.tool !== "member") return;
    // (v2.70) 체험판처럼: 위 줄 = 도구(부재·축·자유선·치수·글자) 그대로, 이 줄 맨 앞 = 거더·보·기둥·벽체 + 크기 등
    const sc = box;
    for (const [k, t, mem] of MEM_CHIPS) {
      const on = st.mem === mem && (mem !== "beam" || (st.beamKind === "B" ? "B" : "G") === k);
      sc.append(chip(t, on, () => { st.mem = mem; if (mem === "beam") st.beamKind = k; st.preset = null; saveOpts(); buildSub(); hint(hintFor()); setTimeout(() => hint(""), 1400); }));
    }
    sc.append(el("span", { class: "sk-sep" }));
    if (st.preset && st.preset.kind === st.mem) sc.append(chip(`📋 ${st.preset.name} ✕`, true, () => { st.preset = null; buildSub(); toast("일람표 단면 해제 — 자동네임으로"); }, "val"));
    if (st.mem === "beam") sc.append(chip(`폭 ${st.beamW}`, false, () => pickNum("보 폭 (mm)", st.beamW, [200, 250, 300, 350, 400, 450, 500, 600, 700], (v) => set("beamW", v)), "val"),
      chip("단선", !st.dbl, () => set("dbl", false)), chip("복선", !!st.dbl, () => set("dbl", true)));
    if (st.mem === "column") sc.append(chip(`${st.colB}×${st.colH}`, false, () => pickNum("기본 기둥 크기 (정사각, mm)", st.colB, [300, 400, 450, 500, 600, 700, 800], (v) => { st.colH = v; set("colB", v); }), "val"),
      ...[5, 10, 50].map((n) => chip(`${n}단위`, st.colStep === n, () => set("colStep", n))));
    if (st.mem === "wall") sc.append(chip(`두께 ${st.wallT}`, false, () => pickNum("벽 두께 (mm)", st.wallT, [150, 180, 200, 250, 300, 350, 400, 500], (v) => set("wallT", v)), "val"));
    sc.append(chip(`자동네임 ${st.autoName ? "유" : "무"}`, st.autoName, () => set("autoName", !st.autoName)));
    if (st.mem !== "column") sc.append(chip(st.split ? "분리" : "분리안함", !!st.split, () => set("split", !st.split)));      // 겹치는 곳에서 나누기
  }
  // ---- 위 도구줄: '🏗 부재'를 누르면 축·자유선·치수·글자 대신 거더·보·기둥·벽체, 다시 누르면 원래대로
  function paintTools() {
    const bar = $("#skTools"); if (!bar) return;
    const open = false;                                // (v2.70) 거더·보·기둥·벽체는 아래 세부 줄에 — 위 도구줄은 늘 그대로
    bar.classList.toggle("mem-open", open);
    bar.querySelectorAll(".memk").forEach((b) => b.remove());
    for (const x of bar.children) if (x.dataset.tool) {
      x.classList.toggle("on", x.dataset.tool === st.tool);
      x.classList.toggle("hidden", open && x.dataset.tool !== "member");
    }
    if (!open) return;
    const mb = bar.querySelector("[data-tool=member]");
    let after = mb;
    for (const [k, t, mem] of MEM_CHIPS) {
      const on = st.mem === mem && (mem !== "beam" || (st.beamKind === "B" ? "B" : "G") === k);
      const b = el("button", { class: "memk" + (on ? " on" : ""), onclick: (e) => { e.stopPropagation();
        st.mem = mem; if (mem === "beam") st.beamKind = k; st.preset = null; saveOpts(); buildSub(); hint(hintFor()); setTimeout(() => hint(""), 1400); } }, t);
      after.after(b); after = b;
    }
  }
  function buildOps() {
    if (S.mode !== "sketch") return;                 // (v2.105) 검측점에서는 같은 자리를 js/pointops.js 가 씀
    const box = $("#skOps"); if (!box) return; box.innerHTML = "";
    if (st.act) box.append(el("button", { class: "on", onclick: () => { st.act = null; hint(""); buildOps(); } }, `✕ ${st.act.kind === "move" ? "이동" : "복사"} 취소`));
    // 아이콘만 (크게) — 무엇인지는 길게 누르거나 누를 때 안내
    const ic = (icon, title, on, fn) => el("button", { class: "ic" + (on ? " on" : ""), title, "aria-label": title, onclick: fn }, icon);
    const tog = (k, nm) => () => { st[k] = !st[k]; saveOpts(); buildOps(); draw(); toast(`${nm} ${st[k] ? "켬" : "끔"}` + (k === "grid" && st.grid ? ` · ${st.gridStep.toLocaleString()}mm (간격은 메뉴 › 설정)` : ""), 1500); };
    // (v2.94) 도구창 숨기기 / 보이기
    box.classList.toggle("folded", !!st.opsHidden);
    if (st.opsHidden) { box.append(ic("▶", "도구", false, () => { st.opsHidden = false; saveOpts(); buildOps(); })); return; }
    const setOp = (k) => () => { const was = st.op; st.op = st.op === k ? null : k;
      if (was === "area" && st.op !== "area") { st.areaAct = null; st.areaRect = null; st.selSet = null; renderList(); }
      buildOps(); draw(); hint(hintFor()); setTimeout(() => hint(""), 2200); };
    box.append(ic("◀", "숨기기", false, () => { st.opsHidden = true; saveOpts(); buildOps(); }),
      el("button", { class: "ic", title: "색깔", "aria-label": "색깔", onclick: pickColor }, el("i", { class: "sk-dot big", style: `background:${st[curColorKey()]}` })),
      ic("✥", "이동", st.op === "move", setOp("move")),
      ic("⬚", "영역선택", st.op === "area", setOp("area")),
      ic("⌫", "지우기", st.op === "erase", setOp("erase")),
      ic("↶", "되돌리기", false, undo),
      ic("↷", "앞으로", false, redo),
      ic("⊾", "직교", st.ortho, tog("ortho", "직교")),
      ic("🧲", "스냅", st.snap, tog("snap", "스냅")),
      ic("▦", "격자", st.grid, tog("grid", "격자")));
  }
  // ---- 설정 (메뉴 › ⚙ 설정): 격자 켬/끔 · 간격 · 격자 스냅
  const GRID_STEPS = [100, 250, 500, 1000, 2000, 5000];
  function settings() {
    sheet((b) => {
      const render = () => {
        b.innerHTML = "";
        const row = (label, ...kids) => el("div", { class: "set-row" }, el("span", { class: "set-lbl" }, label), el("div", { class: "sk-presets" }, ...kids));
        const tog = (k, on, off) => [el("button", { class: st[k] ? "on" : "", onclick: () => { st[k] = true; saveOpts(); render(); buildOps(); draw(); } }, on),
          el("button", { class: st[k] ? "" : "on", onclick: () => { st[k] = false; saveOpts(); render(); buildOps(); draw(); } }, off)];
        const inp = el("input", { type: "number", class: "sk-input", value: st.gridStep, inputmode: "numeric", placeholder: "직접 입력 (mm)" });
        const setStep = (v) => { v = Math.round(+v); if (!(v > 0)) { toast("간격을 mm로 입력하세요"); return; } st.gridStep = v; saveOpts(); render(); draw(); };
        inp.addEventListener("change", () => setStep(inp.value));
        b.append(el("h3", {}, "⚙ 설정"),
          el("div", { class: "set-sec" }, "스케치 격자"),
          row("격자", ...tog("grid", "▦ 켬", "끔")),
          row("간격 (mm)", ...GRID_STEPS.map((n) => el("button", { class: st.gridStep === n ? "on" : "", onclick: () => setStep(n) }, n.toLocaleString()))),
          row("직접 입력", inp),
          row("격자 스냅", ...tog("gridSnap", "🧲 켬", "끔")),
          el("p", { class: "set-note" }, "격자를 켜면 스케치 화면에 격자가 보이고, 격자 스냅이 켜져 있으면 점이 격자 교점에 붙습니다 (기둥·축 교점 같은 그린 점이 우선). 기준점은 도면 원점, 화면에서 너무 촘촘하면 5·10배 간격으로 굵게 보입니다."),
          el("div", { class: "set-sec" }, "스케치 그리기"),
          row("직교", ...tog("ortho", "⊾ 켬", "끔")),
          row("스냅", ...tog("snap", "🧲 켬", "끔")),
          el("div", { class: "set-sec" }, "기타"),
          el("div", { class: "set-more" }, [["＋ 용도 추가", "#miPurpose"], ["📊 조사표 CSV", "#miCsv"], ["✎ 스케치 보이기 / 숨기기", "#miSketch"],
            ["🖥 PC에서 받기", "#miPcGet"], ["🖥 PC로 보내기", "#miPcPut"], ["⚙ PC 주소 (Wi-Fi)", "#miPcAddr"]]
            .filter(([, id]) => $(id) && !$(id).classList.contains("hidden"))
            .map(([t, id]) => el("button", { class: "b gray", onclick: () => { $("#modal").classList.remove("show"); setTimeout(() => $(id).click(), 0); } }, t))),
          el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b ok", onclick: () => $("#modal").classList.remove("show") }, "닫기")));
      };
      render();
    });
  }
  function pickColor() {
    sheet((b) => {
      const cs = el("div", { class: "sk-colors-pick big" });
      const key = curColorKey();
      for (const c of COLORS) cs.append(el("button", { class: "sw" + (c === st[key] ? " on" : ""), style: `--c:${c}`,
        onclick: () => { st[key] = c; saveOpts(); buildOps(); $("#modal").classList.remove("show"); } }));
      b.append(el("h3", {}, st.tool === "member" ? "부재(보·기둥·벽체) 색깔 — 기본 파랑" : "스케치 색깔"), cs, el("p", { class: "small" }, "도면과 다른 부분을 색으로 나눠 그리세요 (예: 빨강 = 추가, 파랑 = 철거)."));
    });
  }
  $("#skTools").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b || !b.dataset.tool) return;     // 완료/취소(tf-btn)는 각자 처리
    if (st.tf) tfEnd(true);
    st.draft = null;
    if (st.tool === b.dataset.tool) { st.tool = null; st.memOpen = false; }      // 켜진 도구를 한 번 더 = 끄기 (아래 입력창도 닫힘)
    else { st.tool = b.dataset.tool; st.memOpen = st.tool === "member"; }
    st.op = null; saveOpts();
    buildSub(); buildOps(); hint(hintFor()); setTimeout(() => hint(""), 1800);
  });
  if (!st.memColor) st.memColor = "#2563eb";
  buildSub(); buildOps();

  // 종류별·색깔별 숨기기 (보기 › 도면에 표시할 조사)
  const lsSet = (k) => { try { return new Set(JSON.parse(localStorage.getItem(k) || "[]")); } catch (e) { return new Set(); } };
  const hideK = lsSet("skHideKinds"), hideC = lsSet("skHideColors");
  const colKey = (sk) => String(sk.color || COLORS[0]).toLowerCase();
  function shown(sk) {
    if (sk.src === "pc") return !pcHidden() && !hideK.has(sk.kind);          // PC 인식부재: '도면에 표시할 조사'에서 따로 켜고 끔
    if (isDevMark(sk)) return !devHidden() && (!window.ownerVisible || ownerVisible(sk));      // (v2.116) 전개도 표시: 스케치와 따로 켜고 끔
    return !hideK.has(sk.kind) && !hideC.has(colKey(sk)) && (!window.ownerVisible || ownerVisible(sk));
  }
  function pcHidden() { try { return localStorage.getItem("skHidePc") === "1"; } catch (e) { return false; } }
  function setPcHidden(h) { try { localStorage.setItem("skHidePc", h ? "1" : "0"); } catch (e) { /* ignore */ } draw(); }
  function devHidden() { try { return localStorage.getItem("skHideDev") === "1"; } catch (e) { return false; } }
  function setDevHidden(h) {
    try { localStorage.setItem("skHideDev", h ? "1" : "0"); } catch (e) { /* ignore */ }
    if (h && st.sel && isDevMark(st.list.find((x) => x.uid === st.sel) || {})) st.sel = null;
    draw();
  }
  function setLayer(type, key, show) {
    const set = type === "kind" ? hideK : hideC, k = type === "kind" ? key : String(key).toLowerCase();
    if (show) set.delete(k); else set.add(k);
    try { localStorage.setItem(type === "kind" ? "skHideKinds" : "skHideColors", JSON.stringify([...set])); } catch (e) { /* ignore */ }
    if (st.sel && !shown(st.list.find((x) => x.uid === st.sel) || {})) st.sel = null;
    draw(); renderList();
  }
  function layerStats() {
    const kinds = [], colors = new Map();
    for (const k of Object.keys(KIND_NM)) { const n = st.list.filter((x) => x.kind === k && !isDevMark(x)).length; if (n) kinds.push({ key: k, name: KIND_NM[k], n, on: !hideK.has(k) }); }
    for (const sk of st.list) { if (sk.src === "pc" || isDevMark(sk)) continue; const c = colKey(sk); colors.set(c, (colors.get(c) || 0) + 1); }
    for (const c of hideC) if (!colors.has(c)) colors.set(c, 0);
    return { kinds, colors: [...colors].map(([c, n]) => ({ key: c, n, on: !hideC.has(c) })) };
  }
  function showAllLayers() { hideK.clear(); hideC.clear(); try { localStorage.setItem("skHideKinds", "[]"); localStorage.setItem("skHideColors", "[]"); } catch (e) { /* ignore */ } draw(); renderList(); }
  function hidden() { try { return localStorage.getItem("skHide") === "1"; } catch (e) { return false; } }
  function setHidden(h) { try { localStorage.setItem("skHide", h ? "1" : "0"); } catch (e) { /* ignore */ } draw(); }
  function toggleHidden() { const h = !hidden(); setHidden(h); toast(h ? "스케치 숨김" : "스케치 표시"); return h; }
  function mode(on) {
    $("#sketchBar").classList.toggle("hidden", !on); $("#skOps").classList.toggle("hidden", !on);
    // (v2.105) 스케치를 누르면 늘 자유선 › 자유선으로 시작
    if (on) { if (st.tf) tfEnd(true); st.tool = "free"; st.freeMode = "free"; st.draft = null; st.op = null; st.act = null; st.memOpen = false; saveOpts(); buildSub(); buildOps(); }
    if (on) { hint("끌어서 그리기 · 누르면 선택 · 길게 누르면 이동·복사·수정"); setTimeout(() => hint(""), 2400); }
    st.cur = null; st.pend = null; if (!on) { st.sel = null; if (st.tf) tfEnd(true); }
  }

  function centerOf(sk) { const p = sk.pts; return sk.kind === "column" ? colCenter(sk) : [(p[0] + p[2]) / 2, (p[1] + p[3]) / 2]; }
  function focusUid(u) { const sk = st.list.find((o) => o.uid === u); if (sk) { focus(sk); window.renderList(); } }
  function clearSel() { if (st.sel || st.selSet) { st.sel = null; st.selSet = null; draw(); } }
  function addAxis(text, pts) { return add({ kind: "axis", color: colorFor("axis"), text, pts, pdfax: 1 }); }      // PDF 축 인식 (다시 인식할 때 지울 표시)
  function selectSet(uids) { st.sel = null; st.selSet = uids && uids.length ? new Set(uids) : null; draw(); }     // 목록 단면 → 도면에 같은 부재 모두 표시
  return { freeName, addAxis, colorOf, pcHidden, setPcHidden, selectSet, get selSet() { return st.selSet; }, editItem, remove, mineSk, sizeText, KIND_NM, colKey, preOf, useSection, hasPc, clearSel, centerOf, focusUid, selected: () => st.sel, memberAt, memberInfo, sameName, setMemberSize, nextMemberName, get: (u) => st.list.find((o) => o.uid === u), settings, shown, setLayer, layerStats, showAllLayers, load, draw: drawAll, axisGaps, toggleHidden, setHidden, hidden, down, move, up, cancel, mode, undo, redo, renderList, dimAt, calibrateWith, snapPoint, devMark, DEV_COL, isDevMark, devHidden, setDevHidden,
    get list() { return st.list; }, get busy() { return !!(st.pend || st.cur); }, COLORS };
})();
window.SK = SK;
if (S.db && S.sheet) { SK.load(); draw(); }
// (v2.122) 작은 화면: 왼쪽 도구창이 도면 높이를 넘으면 위아래로 밀어서 (css/design.css #skOps max-height)
if (window.ResizeObserver) new ResizeObserver(([e]) => e.target.style.setProperty("--stage-h", `${Math.round(e.contentRect.height)}px`)).observe($("#stage"));
