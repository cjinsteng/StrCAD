// (v2.75) 전개도 — 도면에서 구간을 끌어 정하면 A, B … (도면마다 A 부터) → X·Y 크기를 넣으면 축 · 사각형이 그려진 전개도 도면이 생김
//   · 전개도 = 빈 도면 한 장 (분류 '전개도', origin.dev = {parent, pname, label, X, Y, names, line, base, mk})
//   · 축 X1/X2/Y1/Y2 · 빨간 사각형 = 스케치(gen:1)로 넣음 → 어플 스케치 도구로 그대로 그리고, PC · DXF 에서도 캐드 선
//   · 평면의 구간 표시 = 치수 스케치(dev) + 'A' 글자 스케치 → PC DXF 내보내기 때 도면 옆에 전개도가 같이 나옴 (survey_dxf.py)
const DV = (() => {
  const RED = "#dc2626", AXC = "#111827", M = 3000;
  const st = { draft: null, open: new Set() };
  const parse = (s, d) => { try { return JSON.parse(s) || d; } catch (e) { return d; } };
  const fmt = (v) => Math.round(+v || 0).toLocaleString();

  function rows() {                                 // 모든 전개도 (지운 것 빼고)
    if (!S.db) return [];
    return q("SELECT id, name, origin, extents FROM sheets ORDER BY id").map((r) => {
      const o = parse(r.origin, {});
      return o.dev && !o.dev.del ? { id: r.id, name: r.name, dev: o.dev, origin: o } : null;
    }).filter(Boolean);
  }
  const isDev = (sh) => !!(sh && sh.origin && sh.origin.dev && !sh.origin.dev.del);
  function nextLabel(parent) {
    const used = new Set(rows().filter((d) => d.dev.parent === parent).map((d) => d.dev.label));
    for (let i = 0; i < 26; i++) { const c = String.fromCharCode(65 + i); if (!used.has(c)) return c; }
    let k = 1; while (used.has("A" + k)) k++; return "A" + k;
  }
  // 스케치 한 개를 DB 에 바로 (도면 상대좌표 → 절대좌표)
  function putSk(sheetId, origin, sk, deleted) {
    sk.uid = sk.uid || uid(); sk.updated = nowIso(); sk.inspector = sk.inspector || inspector(); sk.date = sk.date || today();
    if (window.CO && CO.stamp && !deleted) CO.stamp(sk);
    const ox = (origin && origin.ox) || 0, oy = (origin && origin.oy) || 0;
    const out = Object.assign({}, sk, { pts: sk.pts.map((v, i) => Math.round(v + (i % 2 ? oy : ox))) });
    run("INSERT OR REPLACE INTO sketches (uid, sheet_id, updated, deleted, data) VALUES (?,?,?,?,?)", [sk.uid, sheetId, sk.updated, deleted ? 1 : 0, JSON.stringify(out)]);
    if (window.CO) CO.mark("sk", sk.uid);
    return sk.uid;
  }
  function delSk(uidv) {
    const r = q("SELECT sheet_id, data FROM sketches WHERE uid=?", [uidv])[0]; if (!r) return;
    run("UPDATE sketches SET deleted=1, updated=? WHERE uid=?", [nowIso(), uidv]); if (window.CO) CO.mark("sk", uidv);
  }
  function genItems(d) {                            // 전개도 바탕: 축 4개 + 빨간 사각형 (도면 상대좌표, 원점 = base)
    const [bx, by] = d.base, X = d.X, Y = d.Y, n = d.names, e = 1800;
    return [
      { kind: "axis", color: AXC, text: n[0], pts: [bx, by - e, bx, by + Y + e] },
      { kind: "axis", color: AXC, text: n[1], pts: [bx + X, by - e, bx + X, by + Y + e] },
      { kind: "axis", color: AXC, text: n[2], pts: [bx - e, by, bx + X + e, by] },
      { kind: "axis", color: AXC, text: n[3], pts: [bx - e, by + Y, bx + X + e, by + Y] },
      { kind: "free", color: RED, pts: [bx, by, bx + X, by, bx + X, by + Y, bx, by + Y, bx, by] },
    ].map((s) => Object.assign(s, { gen: 1, dev: d.label }));
  }
  // (v2.111) 전개도 X축 이름 = 평면도의 축 이름. 구간의 시작 · 끝을 감싸는 두 축 (구간이 4와 5 사이면 4 ~ 5)
  //   · 세로 · 가로 축만 봄 (가로 구간 → 세로축, 세로 구간 → 가로축)  · 바깥쪽에 축이 없으면 다음 번호 (5 다음 = 6)  · 축이 없으면 X1 · X2
  function axisStep(t, d) {                          // 이름 다음(d=1) · 앞(d=-1): 5 → 6 · X2 → X3 · C → D
    const m = /^(.*?)(\d+|[A-Za-z])('*)$/.exec(String(t || "")); if (!m) return `${t}'`;
    if (/\d/.test(m[2])) { const n = +m[2] + d; return n < 0 ? `${t}'` : m[1] + n; }
    const up = m[2].toUpperCase(); if (up === "Z" && d > 0) return m[1] + "AA"; if (up === "A" && d < 0) return `${t}'`;
    return m[1] + String.fromCharCode(m[2].charCodeAt(0) + d);
  }
  function axisRank(t) { const m = /(\d+|[A-Za-z])'*$/.exec(String(t || "")); return m ? (/\d/.test(m[1]) ? +m[1] : m[1].toUpperCase().charCodeAt(0)) : NaN; }
  function axisNames(sid, line) {                    // line = 도면 절대좌표 [x0,y0,x1,y1] → [시작 축, 끝 축] 또는 null
    const flat = Math.abs(line[2] - line[0]) >= Math.abs(line[3] - line[1]), i = flat ? 0 : 1, a0 = line[i], a1 = line[i + 2], sg = a1 >= a0 ? 1 : -1, len = Math.abs(a1 - a0);
    const ax = [];
    for (const sk of sketchesOf(sid)) {
      const p = sk.pts || []; if (sk.kind !== "axis" || !sk.text || sk.dev || p.length < 4) continue;
      const along = Math.abs(p[2 + i] - p[i]), across = Math.abs(p[3 - i] - p[1 - i]); if (across < 1 || along > across * 0.035) continue;     // 세로 · 가로(2° 안)만
      ax.push({ t: String(sk.text), s: ((p[i] + p[i + 2]) / 2 - a0) * sg });           // s = 구간 시작에서 구간 방향으로 잰 거리
    }
    if (!ax.length) return null;
    ax.sort((a, b) => a.s - b.s);
    const tol = Math.min(Math.max(400, 24 / S.view.s), len * 0.25), first = ax[0], last = ax[ax.length - 1];      // 축에서 조금 벗어난 끝점 = 그 축
    const dir = ax.length > 1 && axisRank(first.t) > axisRank(last.t) ? -1 : ax.length > 1 ? 1 : sg;             // 구간 방향으로 번호가 커지나 작아지나
    const k = ax.filter((x) => x.s <= tol).length - 1, e = ax.findIndex((x, n) => x.s >= len - tol && n !== k);
    return [k >= 0 ? ax[k].t : axisStep(first.t, -dir), e >= 0 ? ax[e].t : axisStep(last.t, dir)];
  }
  function planLine(dev) {                           // 평면도에 그려 둔 구간 치수의 지금 자리 (축척 · 회전을 따라감)
    for (const u of dev.mk || []) { const r = q("SELECT data FROM sketches WHERE uid=? AND deleted=0", [u])[0], sk = r && parse(r.data, null); if (sk && sk.kind === "dim" && sk.pts.length >= 4) return sk.pts; }
    return null;
  }

  // ---- 도면에서 구간 끌기 (app.js 포인터 → DV.down/move/up)
  function snap(x, y) { if (window.SK && SK.snapPoint) { const s = SK.snapPoint(x, y); if (s && s.p && s.type !== "grid") return s.p; } return [x, y]; }
  function down(x, y) { if (isDev(S.sheet)) { toast("전개도 안에서는 구간을 그리지 않습니다 — 평면도로 돌아가서 그리세요", 2600); return false; }
    st.draft = { a: snap(x, y), b: null }; return true; }
  function move(x, y) {
    if (!st.draft) return; let b = snap(x, y); const a = st.draft.a;
    const ang = Math.abs(Math.atan2(b[1] - a[1], b[0] - a[0]) * 180 / Math.PI) % 180;
    if (ang < 8 || ang > 172) b = [b[0], a[1]]; else if (Math.abs(ang - 90) < 8) b = [a[0], b[1]];     // 거의 수평 · 수직이면 맞춤
    st.draft.b = b; draw();
  }
  function up(cancel) {
    const d = st.draft; st.draft = null; draw();
    if (cancel || !d || !d.b) { if (!cancel) { hint("전개도: 도면에서 전개할 구간을 끌어서 그리세요 (치수가 같이 나옵니다)"); setTimeout(() => hint(""), 2200); } return; }
    const line = [...d.a, ...d.b];
    if (Math.hypot(line[2] - line[0], line[3] - line[1]) * S.view.s < 20) return;
    dialog(null, line);
  }
  function drawDraft(ctx) {
    const d = st.draft; if (!d || !d.b) return;
    const a = w2s(...d.a), b = w2s(...d.b), L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, ux = (b[0] - a[0]) / L, uy = (b[1] - a[1]) / L;
    ctx.save(); ctx.strokeStyle = RED; ctx.fillStyle = RED; ctx.lineWidth = 2.2; ctx.setLineDash([8, 5]);
    ctx.beginPath(); ctx.moveTo(...a); ctx.lineTo(...b); ctx.stroke(); ctx.setLineDash([]);
    for (const v of [a, b]) { ctx.beginPath(); ctx.moveTo(v[0] + uy * 10, v[1] - ux * 10); ctx.lineTo(v[0] - uy * 10, v[1] + ux * 10); ctx.stroke(); }
    const mm = Math.hypot(d.b[0] - d.a[0], d.b[1] - d.a[1]), ang = Math.atan2(b[1] - a[1], b[0] - a[0]), upA = ang > Math.PI / 2 || ang < -Math.PI / 2 ? ang + Math.PI : ang;
    ctx.translate((a[0] + b[0]) / 2, (a[1] + b[1]) / 2); ctx.rotate(upA); ctx.font = "bold 13px sans-serif"; ctx.textAlign = "center";
    const t = `${fmt(mm)} mm`, w = ctx.measureText(t).width + 10; ctx.fillStyle = "rgba(255,255,255,.92)"; ctx.fillRect(-w / 2, -26, w, 18);
    ctx.fillStyle = RED; ctx.fillText(t, 0, -12); ctx.restore();
  }
  function draw() { if (typeof window.draw === "function") window.draw(); }

  // ---- 만들기 / 크기 고치기 창
  function dialog(row, line) {
    const parent = row ? row.dev.parent : S.sheet.id;
    const d0 = row ? row.dev : null;
    const len = line ? Math.round(Math.hypot(line[2] - line[0], line[3] - line[1]) / 10) * 10 : d0.X;
    const v = { label: d0 ? d0.label : nextLabel(parent), X: d0 ? d0.X : len, Y: d0 ? d0.Y : 3000,
      names: d0 ? [...d0.names] : [...(axisNames(parent, line.map((c, k) => c + ((k % 2 ? S.sheet.origin.oy : S.sheet.origin.ox) || 0))) || ["X1", "X2"]), "Y1", "Y2"] };
    const pl = row && planLine(d0), fromPlan = pl && axisNames(parent, pl);        // 이미 만든 전개도: 평면도 축이름으로 바꾸기
    overlay((b, close) => {
      const num = (k, step) => { const i = el("input", { type: "number", inputmode: "numeric", step: String(step), value: String(v[k]), class: "dv-in" });
        i.oninput = () => { v[k] = Math.max(0, Math.round(+i.value || 0)); }; return i; };
      const nm = (k) => { const i = el("input", { value: v.names[k], class: "dv-in dv-nm", maxlength: "6" }); i.oninput = () => { v.names[k] = i.value.trim(); }; return i; };
      const lab = el("input", { value: v.label, class: "dv-in dv-lab", maxlength: "4" }); lab.oninput = () => { v.label = lab.value.trim().toUpperCase(); };
      b.append(el("h3", {}, row ? `전개도 ${d0.label} — 크기 · 축 고치기` : "전개도 만들기"),
        line ? el("p", { class: "small" }, `그린 구간 ${fmt(Math.hypot(line[2] - line[0], line[3] - line[1]))} mm — X 길이 기본값으로 넣었습니다`) : "",
        el("div", { class: "dv-form" },
          el("label", {}, "전개도 이름"), lab,
          el("label", {}, "X 길이 (mm)"), num("X", 100),
          el("label", {}, "Y 높이 (mm)"), num("Y", 100),
          el("label", {}, "X 축 이름"), el("div", { class: "dv-pair" }, nm(0), el("span", {}, "~"), nm(1)),
          el("label", {}, "Y 축 이름"), el("div", { class: "dv-pair" }, nm(2), el("span", {}, "~"), nm(3)),
          fromPlan && (fromPlan[0] !== d0.names[0] || fromPlan[1] !== d0.names[1]) ? el("button", { class: "b edit dv-axbtn", onclick: () => { [v.names[0], v.names[1]] = fromPlan; b.querySelectorAll(".dv-nm").forEach((x, k) => { x.value = v.names[k]; }); } }, `X 축 이름을 평면도 축으로: ${fromPlan[0]} ~ ${fromPlan[1]}`) : ""),
        el("div", { class: "dv-quick" }, ...[2700, 3000, 3300, 3600, 4000].map((h) => el("button", { class: "b gray", onclick: () => { v.Y = h; b.querySelectorAll(".dv-in")[2].value = h; } }, `Y ${fmt(h)}`))),
        el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "취소"),
          el("button", { class: "b ok", onclick: async () => {
            if (!(v.X >= 100 && v.Y >= 100)) { toast("X · Y 는 100 mm 이상으로 넣으세요"); return; }
            if (!v.label) { toast("전개도 이름을 넣으세요"); return; }
            if (rows().some((r) => r.dev.parent === parent && r.dev.label === v.label && (!row || r.id !== row.id))) { toast(`이 도면에 '${v.label}' 전개도가 이미 있습니다`); return; }
            close();
            if (row) update(row, v); else await create(line, v);
          } }, row ? "저장" : "만들기")));
    });
  }
  async function create(line, v) {
    const par = S.sheet, base = [M, M];
    const mk = [                                       // (v2.76) 구간 치수 하나 — 이름 'A' 는 치수 글자 위 네모로 (sketch.js · survey_dxf.py)
      putSk(par.id, par.origin, { kind: "dim", color: RED, pts: line.map(Math.round), val: v.X, dev: v.label }),
    ];
    const ox = par.origin.ox || 0, oy = par.origin.oy || 0;
    const dev = { parent: par.id, pname: par.name, label: v.label, X: v.X, Y: v.Y, names: v.names, base, mk,
      line: [line[0] + ox, line[1] + oy, line[2] + ox, line[3] + oy] };
    const nid = await NS.addSheet(S.db, { kind: "blank", w: (v.X + 2 * M) / 1000, h: (v.Y + 2 * M) / 1000, name: `${par.name} 전개도 ${v.label}`, cat: "전개도" });
    const r = q("SELECT origin FROM sheets WHERE id=?", [nid])[0], o = parse(r.origin, { ox: 0, oy: 0 }); o.dev = dev;
    run("UPDATE sheets SET origin=? WHERE id=?", [JSON.stringify(o), nid]);
    for (const s of genItems(dev)) putSk(nid, o, s);
    if (window.CO) CO.mark("sheet", nid);
    S.sheets = sheetList(); persistSoon();
    toast(`전개도 ${v.label} (${fmt(v.X)} × ${fmt(v.Y)}) — 스케치 도구로 그리고 [저장하고 돌아가기]`, 3200);
    open(nid);
  }
  function update(row, v) {
    const o = row.origin, d = o.dev, old = genSketches(row.id);
    for (const s of old) delSk(s.uid);
    Object.assign(d, { label: v.label, X: v.X, Y: v.Y, names: v.names });
    const w = v.X + 2 * M, h = v.Y + 2 * M;
    run("UPDATE sheets SET origin=?, extents=?, background=?, name=? WHERE id=?",
      [JSON.stringify(o), JSON.stringify({ w, h }), JSON.stringify(gridFlat(w, h)), `${d.pname || ""} 전개도 ${v.label}`.trim(), row.id]);
    try { run("UPDATE sheet_ext SET rect=? WHERE sheet_id=?", [JSON.stringify([0, 0, w, h]), row.id]); } catch (e) { /* 없음 */ }
    for (const s of genItems(d)) putSk(row.id, o, s);
    for (const u of d.mk || []) {                      // 평면의 구간 치수 · 이름도 같이
      const r = q("SELECT sheet_id, data FROM sketches WHERE uid=? AND deleted=0", [u])[0]; if (!r) continue;
      const sk = parse(r.data, null); if (!sk) continue;
      if (sk.kind === "dim") sk.val = v.X; if (sk.kind === "text") { sk.text = v.label; sk.deleted = 1; } sk.dev = v.label;     // 예전 'A' 글자는 지움 (치수가 그림)
      if (sk.deleted) { delSk(u); continue; }
      sk.updated = nowIso(); run("UPDATE sketches SET updated=?, data=? WHERE uid=?", [sk.updated, JSON.stringify(sk), u]); if (window.CO) CO.mark("sk", u);
    }
    if (window.CO) CO.mark("sheet", row.id);
    S.sheets = sheetList(); persistSoon();
    if (S.sheet && (S.sheet.id === row.id || S.sheet.id === d.parent)) { const k = S.sheets.findIndex((s) => s.id === S.sheet.id); if (k >= 0) loadSheet(k); }
    toast(`전개도 ${v.label} — ${fmt(v.X)} × ${fmt(v.Y)} 로 고쳤습니다`); renderList();
  }
  function gridFlat(w, h) { const step = Math.max(w, h) <= 60000 ? 1000 : 5000, out = [];
    for (let x = 0; x <= w + 1; x += step) out.push(x, 0, x, h); for (let y = 0; y <= h + 1; y += step) out.push(0, y, w, y); return out.map(Math.round); }
  const sketchesOf = (sid) => q("SELECT data FROM sketches WHERE sheet_id=? AND deleted=0", [sid]).map((r) => parse(r.data, null)).filter(Boolean);
  const genSketches = (sid) => sketchesOf(sid).filter((s) => s.gen);
  function remove(row) {
    if (!confirm(`전개도 ${row.dev.label} 를 지울까요?\n(전개도에 그린 스케치 · 평면의 구간 표시도 같이 지웁니다)`)) return;
    const o = row.origin; o.dev.del = 1;
    run("UPDATE sheets SET origin=? WHERE id=?", [JSON.stringify(o), row.id]);
    for (const s of sketchesOf(row.id)) delSk(s.uid);
    for (const u of o.dev.mk || []) delSk(u);
    if (window.CO) CO.mark("sheet", row.id);
    const cur = S.sheet && S.sheet.id; S.sheets = sheetList(); persistSoon();
    if (cur === row.id) back(true);
    else { if (window.SK) SK.load(); draw(); }
    toast(`전개도 ${row.dev.label} 를 지웠습니다`); renderList();
  }

  // ---- 열기 / 돌아가기
  function open(id) {
    const k = S.sheets.findIndex((s) => s.id === id); if (k < 0) { toast("전개도 도면을 찾지 못했습니다"); return; }
    loadSheet(k); if (S.mode !== "sketch") setMode("sketch");
  }
  function back(silent) {
    const d = S.sheet && S.sheet.origin && S.sheet.origin.dev; persistSoon();
    const k = d ? S.sheets.findIndex((s) => s.id === d.parent) : -1;
    if (k >= 0) loadSheet(k);
    setMode("point"); S.listTab = "dev"; paintListTabs(); renderList();
    if (!silent && d) toast(`전개도 ${d.label} 저장 — 목록 '전개도' 에서 다시 고칠 수 있습니다`);
  }
  function onSheet() {                               // 도면이 바뀔 때: 전개도면 위쪽 띠 (이름 · 크기 · 저장하고 돌아가기)
    let bar = document.getElementById("devBar");
    if (!isDev(S.sheet)) { if (bar) bar.remove(); return; }
    const d = S.sheet.origin.dev;
    if (!bar) { bar = el("div", { id: "devBar", class: "dev-bar" }); const stg = document.getElementById("stage"); (stg || document.body).append(bar); }
    bar.innerHTML = "";
    bar.append(el("b", { class: "dv-badge" }, d.label), el("span", { class: "dv-t" }, `전개도 ${d.label} · ${fmt(d.X)} × ${fmt(d.Y)} · ${d.pname || ""}`),
      el("button", { class: "b gray", onclick: () => { const r = rows().find((x) => x.id === S.sheet.id); if (r) dialog(r, null); } }, "크기"),
      el("button", { class: "b ok", onclick: () => back(false) }, "저장하고 돌아가기"));
  }

  // ---- 목록 '전개도' (도면별 묶음 · 미리보기 · 입력/수정)
  function preview(sid, W = 220, H = 120) {
    const c = el("canvas", { width: String(W * 2), height: String(H * 2), class: "dv-pv", style: `width:${W}px;height:${H}px` });
    const g = c.getContext("2d"); g.scale(2, 2); g.fillStyle = "#fff"; g.fillRect(0, 0, W, H);
    const sks = sketchesOf(sid); const pts = sks.flatMap((s) => s.pts || []);
    if (pts.length < 4) return c;
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (let i = 0; i + 1 < pts.length; i += 2) { x0 = Math.min(x0, pts[i]); x1 = Math.max(x1, pts[i]); y0 = Math.min(y0, pts[i + 1]); y1 = Math.max(y1, pts[i + 1]); }
    const pad = 12, s = Math.min((W - 2 * pad) / Math.max(1, x1 - x0), (H - 2 * pad) / Math.max(1, y1 - y0));
    const tx = (x) => pad + (x - x0) * s + ((W - 2 * pad) - (x1 - x0) * s) / 2, ty = (y) => H - pad - (y - y0) * s - ((H - 2 * pad) - (y1 - y0) * s) / 2;
    g.lineCap = "round"; g.lineJoin = "round";
    for (const sk of sks) {
      const p = sk.pts || []; g.strokeStyle = sk.color || "#111"; g.fillStyle = sk.color || "#111"; g.lineWidth = sk.kind === "axis" ? 0.8 : 1.4;
      g.setLineDash(sk.kind === "axis" ? [5, 2, 1, 2] : []);
      if (sk.kind === "text") { g.font = "bold 9px sans-serif"; g.textAlign = "center"; g.fillText(sk.text || "", tx(p[0]), ty(p[1]) + 3); continue; }
      if (sk.kind === "column" && p.length >= 4) { g.strokeRect(tx(Math.min(p[0], p[2])), ty(Math.max(p[1], p[3])), Math.abs(p[2] - p[0]) * s, Math.abs(p[3] - p[1]) * s); continue; }
      if (sk.kind === "img") continue;
      g.beginPath(); for (let i = 0; i + 1 < p.length; i += 2) (i ? g.lineTo(tx(p[i]), ty(p[i + 1])) : g.moveTo(tx(p[i]), ty(p[i + 1])));
      if (sk.fill) { g.globalAlpha = 0.25; g.fill(); g.globalAlpha = 1; } g.stroke(); g.setLineDash([]);
      if (sk.kind === "axis" && sk.text) for (const k of [0, 2]) { const cx = tx(p[k]), cy = ty(p[k + 1]); g.fillStyle = "#fff"; g.beginPath(); g.arc(cx, cy, 6, 0, 7); g.fill(); g.stroke();
        g.fillStyle = sk.color || "#111"; g.font = "bold 6px sans-serif"; g.textAlign = "center"; g.fillText(sk.text, cx, cy + 2); }
    }
    return c;
  }
  function focusMarker(row) {
    const k = S.sheets.findIndex((s) => s.id === row.dev.parent); if (k < 0) { toast("상위 도면을 찾지 못했습니다"); return; }
    if (!S.sheet || S.sheet.id !== row.dev.parent) loadSheet(k);
    const u = (row.dev.mk || [])[0]; if (u && window.SK && SK.focusUid) SK.focusUid(u);
    renderList();
  }
  function render() {
    const tb = $("#lt-b"); if (!tb) return;
    $("#listBody").classList.remove("memtbl", "hide-chk"); $("#listBody").classList.add("trtbl");
    const sel = $("#ltFilter"); if (sel) sel.classList.add("hidden");
    $("#lt-h").innerHTML = "";
    $("#lt-h").append(el("tr", {}, el("th", { colspan: "3" }, "전개도 — 위 '전개도' 버튼 → 평면에서 구간을 끌면 A, B … 로 추가")));
    tb.innerHTML = "";
    const all = rows(); $("#listCount").textContent = `${all.length}개`;
    if (!all.length) { tb.append(el("tr", {}, el("td", { colspan: "3", class: "empty" }, "전개도가 없습니다 — 위쪽 '전개도' 버튼을 누르고 평면도에서 전개할 구간을 끌어서 그리세요"))); return; }
    const cur = S.sheet && (isDev(S.sheet) ? S.sheet.origin.dev.parent : S.sheet.id);
    const parents = [...new Set(all.map((r) => r.dev.parent))].sort((a, b) => (b === cur) - (a === cur) || a - b);
    for (const pid of parents) {
      const its = all.filter((r) => r.dev.parent === pid).sort((a, b) => String(a.dev.label).localeCompare(String(b.dev.label), "ko", { numeric: true }));
      const ps = S.sheets.find((s) => s.id === pid), shut = st.open.has("x" + pid);
      const gh = el("tr", { class: "pv-grp" + (shut ? "" : " open") }, el("td", { colspan: "3" }, el("b", {}, `${shut ? "▸" : "▾"} ${ps ? ps.name : its[0].dev.pname || "도면"} (${its.length})`)));
      gh.addEventListener("click", () => { if (shut) st.open.delete("x" + pid); else st.open.add("x" + pid); render(); });
      tb.append(gh); if (shut) continue;
      for (const r of its) {
        const d = r.dev, on = S.sheet && S.sheet.id === r.id;
        const tr = el("tr", { class: "dv-row" + (on ? " sel" : "") },
          el("td", { class: "dv-l" }, el("b", { class: "dv-badge" }, d.label), el("div", { class: "dv-sz" }, `${fmt(d.X)}×${fmt(d.Y)}`), el("div", { class: "dv-ax" }, `${d.names[0]}~${d.names[1]}`)),
          el("td", { class: "dv-p" }, preview(r.id)),
          el("td", { class: "dv-b" },
            el("button", { class: "b edit", onclick: (e) => { e.stopPropagation(); open(r.id); } }, "전개도 입력/수정"),
            el("button", { class: "b gray", onclick: (e) => { e.stopPropagation(); dialog(r, null); } }, "크기·축"),
            el("button", { class: "b danger", onclick: (e) => { e.stopPropagation(); remove(r); } }, "삭제")));
        tr.addEventListener("click", () => focusMarker(r));
        tb.append(tr);
      }
    }
  }
  return { rows, isDev, down, move, up, drawDraft, dialog, open, back, onSheet, render, preview, nextLabel, axisNames, get drafting() { return !!st.draft; } };
})();
window.DV = DV;
