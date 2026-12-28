// (v2.125) 기울기 / 부동침하 조사 — 위 메뉴 ▸ 를 펼쳐 [기울기/부동침하] → 아래에서 [기울기] [부동침하] 고르기
//   기록 = 검측점과 같은 surveys 한 줄. rec.line = 도면 절대좌표 [x0,y0,x1,y1 …] (mm)
//   · 기울기  : line = 화살표 (끈 처음 → 끝).  fields = {way 검측법 ("높이변위법", 없으면 도분초법), L(m), slope "1/1023", grade "A"} +
//       도분초법 {thH, thL, thd (도-분-초, 예전 기록은 소수 ° 도 있음)} · 높이변위법 {hH(m), hH2(m), hD(mm)}
//   · 부동침하: line = 측정점들.  fields = {pts: [{h: 높이 mm, d: 앞 점과의 거리 mm ("" = 도면에서 잰 거리)}], npt, diff, slope · grade = 점 사이 기울기(높이차/거리) 가운데 가장 큰 것}
//   계산식 = calcTilt(도분초법) · calcHeight(높이변위법) · 등급 = GRADES (둘 다 여기만 고치면 됨. PC 는 저장된 slope · grade 를 그대로 보여 줌)
"use strict";

const TLS = (() => {
  const TILT = "기울기", SET = "부동침하", $id = (i) => document.getElementById(i);
  // 평가기준: 1/n 의 n 이 min 이상이면 그 등급
  const GRADES = [
    { g: "A", min: 750, t: "1/750 이내", d: "예민한 기계기초의 위험 침하 한계", act: "정상적인 유지관리", c: "#15803d" },
    { g: "B", min: 500, t: "1/500 이내", d: "구조물의 균열발생 한계", act: "주의관찰, 원인제거", c: "#1d4ed8" },
    { g: "C", min: 250, t: "1/250 이내", d: "구조물의 경사도 감지", act: "정기적 계측관리필요, 원인제거", c: "#a16207" },
    { g: "D", min: 150, t: "1/150 이내", d: "구조물의 구조적 손상이 예상되는 한계", act: "보수·보강 필요, 사용제한 필요", c: "#c2410c" },
    { g: "E", min: 0, t: "1/150 초과", d: "구조물이 위험할 정도", act: "긴급한 보강 및 사용금지 혹은 철거 필요", c: "#b91c1c" },
  ];
  const ls = (k, d) => { try { return localStorage.getItem(k) || d; } catch (e) { return d; } };
  const keep = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* ignore */ } };
  const st = { kind: ls("tsKind", TILT) === SET ? SET : TILT, rec: null, cur: null, drag: null };
  const fmt = (v) => Math.round(v).toLocaleString();
  const num = (v) => { const s = String(v ?? "").replace(/,/g, "").trim(); if (!s) return null; const n = Number(s); return Number.isFinite(n) ? n : null; };
  const isLine = (r) => !!(r && Array.isArray(r.line) && r.line.length >= 2);
  const isTilt = (r) => r.purpose === TILT;

  // ------------------------------------------------------------------ 기울기 계산 (건물 기울기 검측 개념도 ③)
  function ang(v) {                                // "85.21" 또는 "85-12-36"(도-분-초) → 도
    const s = String(v ?? "").trim(); if (!s) return null;
    const p = s.replace(/^-/, "").split("-").map((x) => (x.trim() === "" ? 0 : Number(x)));
    if (p.length > 3 || p.some((x) => !Number.isFinite(x) || x < 0) || (p.length > 1 && (p[1] >= 60 || (p[2] || 0) >= 60))) return null;
    return (s[0] === "-" ? -1 : 1) * (p[0] + (p[1] || 0) / 60 + (p[2] || 0) / 3600);
  }
  const gradeOf = (n) => GRADES.find((g) => n >= g.min);
  function ratio(H, dl) {                          // 높이차(수평변위) dl / 길이 H → {txt "1/500", g "B", N}
    const N = dl > 0 ? H / dl : Infinity, g = gradeOf(N);
    let n = Math.round(N); if (gradeOf(n) !== g) n = Math.floor(N);                    // 반올림 때문에 글자와 등급이 어긋나지 않게
    return { N, n, txt: N === Infinity ? "0" : `1/${n}`, g: g.g };
  }
  function calcTilt(fl) {                          // → {err} 또는 {a, b, C, E, H, H2, H1, dl(m), n, txt, g}
    const L = num(fl.L), tH = ang(fl.thH), tL = ang(fl.thL); let td = ang(fl.thd);
    if (L == null || tH == null || tL == null || td == null) return { err: "L · θH · θL · θd 를 모두 바르게 넣으세요" };
    if (!(L > 0)) return { err: "L 은 0 보다 커야 합니다" };
    if (!(tH > 0 && tL < 180 && tL > tH)) return { err: "θL 은 θH 보다 커야 합니다 (천정 0° 기준, 180° 보다 작게)" };
    td = Math.abs(td); if (td > 180) td = 360 - td;                                     // 359-59-20 = 반대쪽으로 0-00-40
    if (!(td < 45)) return { err: "θd 값을 확인하세요 (상부와 하부 검측점의 수평각 차이)" };
    const R = Math.PI / 180, a = 90 - tH, b = tL - 90;
    const H = L * Math.tan(a * R), H2 = L * Math.tan(b * R) / Math.cos(td * R), H1 = H + H2, dl = L * Math.tan(td * R);
    if (!(H1 > 0)) return { err: "높이 H₁ 이 0 보다 작습니다. 각도를 확인하세요" };
    const { n, txt, g } = ratio(H1, dl);
    return { a, b, C: tL - tH, E: L / Math.sin(tH * R), H, H2, H1, dl, n, txt, g };
  }
  // 높이변위법: H = 상부 검측점 ~ 변위 검측부분, H2 = 변위 검측부분 ~ 건축물 하부, H1 = H + H2, dl = 변위 (L 은 기록만 하고 계산에는 안 씀)
  function calcHeight(fl) {                        // → {err} 또는 {H, H2, H1, dl(m), n, txt, g}
    const H = num(fl.hH), H2 = num(fl.hH2), d = num(fl.hD);
    if (H == null || H2 == null || d == null) return { err: "H · H₂ · δ 를 모두 바르게 넣으세요" };
    if (!(H > 0)) return { err: "H 는 0 보다 커야 합니다" };
    if (H2 < 0 || d < 0) return { err: "H₂ 와 δ 는 0 이상으로 넣으세요" };
    if (!(H > H2)) return { err: "H 가 H₂ 보다 커야 계산할 수 있습니다 (기울기 = (H − H₂) / δ)" };
    const H1 = H + H2, dl = d / 1000, { n, txt, g } = ratio(+(H - H2).toFixed(6), dl);      // 1/x 의 x = (H − H2) / δ  (진 결정 2026-12-29)
    return { H, H2, H1, dl, n, txt, g };
  }
  const HD = "높이변위법", DMS = "도분초법", isHD = (f) => f.way === HD;
  const needs = (f) => (isHD(f) ? ["hH", "hH2", "hD"] : ["L", "thH", "thL", "thd"]);      // 계산에 꼭 있어야 하는 값
  const calc = (f) => (isHD(f) ? calcHeight(f) : calcTilt(f));
  const deg = (v) => { const s = Math.round(Math.abs(v) * 3600), p = (x) => String(x).padStart(2, "0"); return `${v < 0 && s ? "−" : ""}${Math.floor(s / 3600)}°${p(Math.floor(s / 60) % 60)}′${p(s % 60)}″`; };

  // ------------------------------------------------------------------ 부동침하 값
  const ptN = (r) => r.line.length / 2;
  const ptAt = (r, i) => P(r.line[2 * i], r.line[2 * i + 1]);
  const ptsOf = (r) => ((r.fields || {}).pts) || [];
  const rawDist = (r, i) => Math.hypot(r.line[2 * i] - r.line[2 * i - 2], r.line[2 * i + 1] - r.line[2 * i - 1]);      // i-1 → i
  const distOf = (r, i) => num((ptsOf(r)[i] || {}).d) ?? rawDist(r, i);
  const hOf = (r, i) => num((ptsOf(r)[i] || {}).h);
  const diffOf = (r, i) => { const a = hOf(r, i - 1), b = hOf(r, i); return a == null || b == null ? null : +Math.abs(b - a).toFixed(2); };
  const slopeOf = (r, i) => { const d = diffOf(r, i), L = distOf(r, i); return d == null || !(L > 0) ? null : ratio(L, d); };      // 앞 점과의 기울기 = 높이차 / 거리
  function worst(r) { let w = null; for (let i = 1; i < ptN(r); i++) { const c = slopeOf(r, i); if (c && (!w || c.N < w.N)) w = c; } return w; }      // 가장 많이 기운 구간
  function sync(r) {                               // 목록 · PC 에 보일 값
    const hs = ptsOf(r).map((_, i) => hOf(r, i)).filter((v) => v != null);
    r.fields.npt = String(ptN(r)); r.fields.diff = hs.length > 1 ? String(+(Math.max(...hs) - Math.min(...hs)).toFixed(2)) : "";
    const w = worst(r); r.fields.slope = w ? w.txt : ""; r.fields.grade = w ? w.g : "";
  }
  function short(r) { const f = r.fields || {}, w = isTilt(r) ? null : worst(r); return isTilt(r) ? (f.slope ? `${f.slope} (${f.grade})` : "값 입력 전") : `${ptN(r)}점${w ? ` · ${w.txt} (${w.g})` : ""}`; }
  function text(r) {
    const f = r.fields || {}, w = isTilt(r) ? null : worst(r);
    return isTilt(r) ? (f.slope ? `기울기 ${f.slope} · ${f.grade}등급` : "측정값 입력 전") : `측정점 ${ptN(r)}개${w ? ` · 최대 기울기 ${w.txt} · ${w.g}등급` : ""}`;
  }

  // ------------------------------------------------------------------ 도면에 그리기 (번호 동그라미는 app.js drawRec)
  function halo(t, x, y, col) { ctx.lineWidth = 4; ctx.lineJoin = "round"; ctx.strokeStyle = "#fff"; ctx.strokeText(t, x, y); ctx.fillStyle = col; ctx.fillText(t, x, y); }
  function arrow(a, b, col, hl) {                  // 굵은 화살표 (화면 좌표)
    const d = Math.hypot(b[0] - a[0], b[1] - a[1]); if (d < 2) return;
    const ux = (b[0] - a[0]) / d, uy = (b[1] - a[1]) / d, h = Math.min(24, d * 0.6);
    ctx.strokeStyle = ctx.fillStyle = col; ctx.lineWidth = hl ? 10 : 8; ctx.lineCap = "butt";
    ctx.beginPath(); segTo(a, [b[0] - ux * h * 0.9, b[1] - uy * h * 0.9]); ctx.stroke(); arrowHead(b[0], b[1], ux, uy, h, h * 0.55);
  }
  function drawLine(r, col, hl) {
    ctx.save(); ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.setLineDash([]);
    if (isTilt(r)) {
      if (ptN(r) > 1) { const a = w2s(...ptAt(r, 0)), b = w2s(...ptAt(r, 1)); arrow(a, b, col, hl);
        if ((r.fields || {}).slope) { ctx.font = "bold 14px sans-serif"; const up = b[1] <= a[1]; halo(short(r), b[0], b[1] + (up ? -16 : 18), col); } }
      ctx.restore(); return;
    }
    const n = ptN(r), v = []; for (let i = 0; i < n; i++) v.push(w2s(...ptAt(r, i)));
    ctx.strokeStyle = col; ctx.lineWidth = hl ? 4 : 2.5; ctx.beginPath(); for (let i = 1; i < n; i++) segTo(v[i - 1], v[i]); ctx.stroke();
    for (let i = 1; i < n; i++) segText(v[i - 1], v[i], distOf(r, i), slopeOf(r, i), col);
    v.forEach((p, i) => { if (!onScreen(...p)) return;
      ctx.beginPath(); ctx.arc(p[0], p[1], 9, 0, 7); ctx.fillStyle = st.rec && r.uid === st.rec.uid && st.cur === i ? "#f59e0b" : col; ctx.fill(); ctx.lineWidth = 2; ctx.strokeStyle = "#fff"; ctx.stroke();
      ctx.fillStyle = "#fff"; ctx.font = "bold 11px sans-serif"; ctx.fillText(String(i + 1), p[0], p[1] + 0.5);
      const h = hOf(r, i); if (h != null) { ctx.font = "bold 14px sans-serif"; halo(String(h), p[0], p[1] - 19, "#111827"); } });
    ctx.restore();
  }
  function segText(a, b, d, sl, col) {             // 점과 점 사이: 선 위 = 거리, 선 아래 = 기울기 1/n (높이차 / 거리)
    const len = Math.hypot(b[0] - a[0], b[1] - a[1]); if (len < 62) return;
    let t = Math.atan2(b[1] - a[1], b[0] - a[0]); if (t > Math.PI / 2 - 1e-6 || t < -Math.PI / 2 - 1e-6) t += Math.PI;
    ctx.save(); ctx.translate((a[0] + b[0]) / 2, (a[1] + b[1]) / 2); ctx.rotate(t); ctx.font = "bold 12px sans-serif";
    halo(fmt(d), 0, -10, col); if (sl) halo(sl.txt, 0, 11, "#b91c1c"); ctx.restore();
  }
  function drawDraft() {
    const g = st.drag; if (!g || !g.b) return;
    const col = purposeColor(st.kind), b = w2s(...g.b);
    ctx.save(); ctx.textAlign = "center"; ctx.textBaseline = "middle";
    if (st.kind === TILT) { arrow(w2s(...g.a), b, col, true); ctx.restore(); return; }
    const pv = g.prev && w2s(...g.prev);
    ctx.strokeStyle = col; if (pv) { ctx.lineWidth = 2.5; ctx.setLineDash([7, 5]); ctx.beginPath(); segTo(pv, b); ctx.stroke(); ctx.setLineDash([]); }
    ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(b[0] - 60, b[1]); ctx.lineTo(b[0] + 60, b[1]); ctx.moveTo(b[0], b[1] - 60); ctx.lineTo(b[0], b[1] + 60); ctx.stroke();      // 손가락에 가려도 보이게 긴 십자
    ctx.fillStyle = col; ctx.beginPath(); ctx.arc(b[0], b[1], 5, 0, 7); ctx.fill();
    if (pv) {                                      // 거리 팝업 (손가락 위, 화면 밖으로 나가지 않게)
      const t = `${fmt(Math.hypot(g.b[0] - g.prev[0], g.b[1] - g.prev[1]))} mm`; ctx.font = "bold 18px sans-serif"; const w = ctx.measureText(t).width + 24;
      const x = Math.max(w / 2 + 6, Math.min(VW - w / 2 - 6, b[0])), y = b[1] > 190 ? b[1] - 84 : b[1] + 84;
      ctx.fillStyle = "#14213d"; ctx.fillRect(x - w / 2, y - 18, w, 36); ctx.fillStyle = "#fff"; ctx.fillText(t, x, y + 1);
    }
    ctx.restore();
  }

  // ------------------------------------------------------------------ 도면 누르기 · 끌기 (app.js 포인터 → down / move / up)
  function snap(x, y) { if (window.SK && SK.snapPoint) { const s = SK.snapPoint(x, y); if (s && s.p && s.type !== "grid") return s.p; } return [x, y]; }
  function down(x, y) {
    if (!S.sheet) return;
    const hit = !st.rec && bubbleHit(x, y);
    if (st.kind === TILT) { st.drag = { a: [x, y], b: null, hit }; return; }
    // 높이를 적은 뒤 도면을 누르면 다음 점, 아직 안 적었으면 지금 점 다시 찍기
    if (st.cur != null && hOf(st.rec, st.cur) != null) st.cur = null;
    const i = st.rec ? (st.cur ?? ptN(st.rec)) : 0, prev = i > 0 ? ptAt(st.rec, i - 1) : null;
    st.drag = { i, prev, b: hit ? null : ortho(prev, snap(x, y)), hit }; if (!hit) { card(false); draw(); }
  }
  function move(x, y) { const g = st.drag; if (!g) return; g.hit = null; g.b = st.kind === TILT ? ortho(g.a, [x, y]) : ortho(g.prev, snap(x, y)); draw(); }
  const ortho = (a, p) => (window.PO ? PO.orthoPt(a, p) : p);      // 왼쪽 도구 [직교] : 화살표 = 시작점, 부동침하 = 앞 점에서 가로 · 세로로만
  function up(cancel) {
    const g = st.drag; st.drag = null; if (!g) return;
    if (cancel) { if (st.cur != null) card(true); draw(); return; }
    if (g.hit) { selectRec(g.hit.uid); if (isMine(g.hit) && !S.viewOnly) { beginEdit(); renderForm(); } return; }
    if (st.kind === TILT) {
      if (!g.b || Math.hypot(g.b[0] - g.a[0], g.b[1] - g.a[1]) * S.view.s < 24) { draw(); flash(HINT[TILT]); return; }
      const r = fresh(TILT, [...A(...g.a), ...A(...g.b)]), L = Math.hypot(g.b[0] - g.a[0], g.b[1] - g.a[1]);
      r.bx = -(g.b[0] - g.a[0]) / L * 20 / S.view.s; r.by = -(g.b[1] - g.a[1]) / L * 20 / S.view.s; st.rec = r; draw(); tiltSheet(r); return;
    }
    putPoint(g.i, g.b);
  }
  const HINT = { [TILT]: "기울기: 조사할 위치를 도면에서 끌어서 화살표로 그리세요", [SET]: "부동침하: 누른 채 끌어서 첫 점을 놓으세요" };
  let ft = 0; function flash(t) { hint(t); clearTimeout(ft); ft = setTimeout(() => hint(""), 2600); }

  function fresh(purpose, line) {
    if (!inspector() && !S.askedInsp) { S.askedInsp = true; askInspector(); }
    const r = { id: S.recs.reduce((a, x) => Math.max(a, x.id || 0), 0) + 1, uid: uid(), updated: nowIso(), no: nextNo(purpose), purpose, member: null, t0: null, t1: null,
      x: line[0], y: line[1], line: line.map(Math.round), bx: -22 / S.view.s, by: -22 / S.view.s, mark: "none", name: "", size_b: "", size_h: "", length: "", rebar: {}, exist: "",
      fields: {}, photos: [], memo: "", date: today(), mobile: true, inspector: inspector() };
    [r.x, r.y] = r.line; if (window.CO) CO.stamp(r); return r;
  }

  // ---- 부동침하: 점 하나씩 (찍을 때마다 저장 — 앱이 꺼져도 남음)
  function putPoint(i, p) {
    st.gone = [];
    if (!st.rec) { st.rec = fresh(SET, A(...p)); st.rec.fields.pts = [{ h: "", d: "" }]; st.isNew = true; }
    else { const r = st.rec, a = A(...p).map(Math.round); r.line.splice(2 * i, 2, ...a); r.fields.pts[i] = { h: (r.fields.pts[i] || {}).h || "", d: "" }; [r.x, r.y] = r.line; }
    const r = st.rec;
    if (st.isNew && ptN(r) === 2) { const a = ptAt(r, 0), b = ptAt(r, 1), L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1; r.bx = -(b[0] - a[0]) / L * 27 / S.view.s; r.by = -(b[1] - a[1]) / L * 27 / S.view.s; }
    st.cur = i; store(); card(true); buildPointOpts(); renderList(); draw();
  }
  // 점을 찍는 중의 ↶ ↷ (왼쪽 도구) : 마지막 점을 빼고 / 다시 넣기
  function undoPt() {
    const r = st.rec, n = ptN(r), min = st.before ? ptN(st.before) : 0; if (isTilt(r)) return;
    if (n <= min) { toast("이번에 찍은 점이 없습니다"); return; }
    if (n < 2) { discard(); toast("첫 점을 지웠습니다", 1500); return; }
    (st.gone = st.gone || []).push({ xy: r.line.splice(-2), p: r.fields.pts.pop() }); after(`점 ${n} 되돌림`);
  }
  function redoPt() {
    const r = st.rec, g = (st.gone || []).pop(); if (isTilt(r)) return; if (!g) { toast("앞으로 갈 것이 없습니다"); return; }
    r.line.push(...g.xy); r.fields.pts.push(g.p); after(`점 ${ptN(r)} 다시 넣음`);
  }
  function after(t) { st.cur = null; card(false); unpan(); store(); buildPointOpts(); renderList(); draw(); toast(t, 1500); }
  function store() { sync(st.rec); saveRec(st.rec); }
  function finish() {
    const r = st.rec; if (!r) return true;
    if (ptN(r) < 2) { toast("점을 두 개 이상 찍어야 완료할 수 있습니다"); return false; }
    const blank = ptsOf(r).filter((_, i) => hOf(r, i) == null).length, before = st.before; end();
    if (before) { S.recs = S.recs.map((x) => (x.uid === r.uid ? before : x)); hist("점 추가", () => saveRec(r)); }
    else { S.recs = S.recs.filter((x) => x.uid !== r.uid); hist("추가", () => saveRec(r)); }      // 되돌리기 한 번 = 이 조사 전체
    renderList(); draw(); toast(`부동침하 ${r.no} 완료 — 점 ${ptN(r)}개${blank ? ` · 높이를 안 적은 점 ${blank}개` : ""}`, 2600); return true;
  }
  function unpan() { if (st.pan) S.view.oy += st.pan; st.pan = 0; }      // 입력창 때문에 밀었던 도면을 제자리로
  function end() { unpan(); st.rec = st.cur = st.drag = st.before = null; st.isNew = false; st.gone = []; card(false); buildPointOpts(); }
  function discard() { const r = st.rec, b = st.before; end(); if (r && !isTilt(r)) { if (b) saveRec(b); else if (S.recs.some((x) => x.uid === r.uid)) deleteRec(r); } renderList(); draw(); }
  function askDiscard() { if (!st.rec || ptN(st.rec) < 2 || confirm(st.before ? "이번에 추가한 점을 취소할까요?" : `찍은 점 ${ptN(st.rec)}개를 모두 지울까요?`)) discard(); }
  function dropPoint() {
    const r = st.rec, i = st.cur; if (!r || i == null) return;
    if (ptN(r) < 2) { discard(); return; }
    cut(r, i); st.cur = null; card(false); unpan(); store(); buildPointOpts(); renderList(); draw();
  }
  function cut(r, i) { r.line.splice(2 * i, 2); r.fields.pts.splice(i, 1); if (r.fields.pts[i]) r.fields.pts[i].d = ""; if (r.fields.pts[0]) r.fields.pts[0].d = ""; [r.x, r.y] = r.line; }
  function resume(r) {                             // 이어서 점 찍기 (입력창에서)
    const u = r.uid; if (!guardEdit()) return; const cur = S.recs.find((x) => x.uid === u); if (!cur) return;
    if (window.PO) PO.clearOp(); st.kind = SET; S.sel = null; closePanel(); setMode("tilt");
    st.before = JSON.parse(JSON.stringify(cur)); st.rec = JSON.parse(JSON.stringify(cur)); st.cur = null; buildPointOpts(); draw(); flash("다음 점을 누른 채 끌어서 놓으세요");
  }
  // 거리: − 50 · − 10 [값] ＋ 10 · ＋ 50 | 반올림 10 · 100 · 1000
  function distBox(r, i, changed) {
    const inp = el("input", { type: "text", inputmode: "decimal", class: "ts-num", "aria-label": "거리 (mm)", value: String(Math.round(distOf(r, i))) });
    const raw = el("button", { class: "ts-raw", onclick: () => set("") });
    const paint = () => { raw.textContent = `도면에서 잰 거리 ${fmt(rawDist(r, i))}${num(r.fields.pts[i].d) == null ? "" : " ↺"}`; };
    const set = (v, typing) => { r.fields.pts[i].d = v === "" ? "" : String(v); if (!typing) inp.value = String(Math.round(distOf(r, i) * 100) / 100); paint(); changed(); };
    inp.oninput = () => { const v = num(inp.value); set(v != null && v > 0 ? v : "", true); };
    const now = () => Math.round(distOf(r, i));
    const pm = (d) => el("button", { onclick: () => set(Math.max(1, now() + d)) }, `${d > 0 ? "＋" : "－"}${Math.abs(d)}`);
    const rd = (u) => el("button", { onclick: () => { const v = Math.round(now() / u) * u; if (v > 0) set(v); else toast(`${u} 자리로 반올림하면 0 이 됩니다`); } }, String(u));
    paint();
    return el("div", { class: "ts-dist" }, el("div", { class: "ts-pm" }, pm(-50), pm(-10), inp, pm(10), pm(50)), el("div", { class: "ts-rd" }, el("span", {}, "반올림"), rd(10), rd(100), rd(1000)), raw);
  }
  function hInput(r, i, changed) {
    const inp = el("input", { type: "text", inputmode: "decimal", class: "ts-num", "aria-label": `점 ${i + 1} 높이 (mm)`, placeholder: "높이", value: r.fields.pts[i].h ?? "" });
    inp.oninput = () => { r.fields.pts[i].h = inp.value.trim(); changed(); }; return inp;
  }
  const sign = (h) => el("button", { class: "ts-sign", "aria-label": "＋ － 바꾸기", onclick: () => { const v = h.value.trim(); h.value = v[0] === "-" ? v.slice(1) : "-" + v; h.dispatchEvent(new Event("input")); } }, "±");      // 숫자 자판에 － 가 없는 기기
  // 기울기 · 등급 · [산정기준] 한 줄.  get() → ratio() 결과 또는 null (값이 덜 들어감)
  function resRow(label, get) {
    const t = el("small", {}), n = el("strong", {}), g = el("strong", {}), box = el("div", { class: "ts-final ts-mini" }, el("div", {}, t, n), el("div", {}, el("small", {}, "등급"), g), el("button", { onclick: () => criteria((get() || {}).g) }, "산정기준"));
    box.paint = () => { const c = get(); t.textContent = typeof label === "function" ? label() : label; n.textContent = c ? c.txt : "-"; g.textContent = c ? c.g : "-"; g.style.color = c ? GRADES.find((x) => x.g === c.g).c : ""; }; box.paint(); return box;
  }
  function card(on) {                              // 점을 찍으면 도면 아래에 뜨는 입력창
    let c = $id("tsCard"); if (c) c.remove(); if (!on || !st.rec || st.cur == null) return;
    const r = st.rec, i = st.cur, msg = el("p", { class: "ts-msg" + (i ? " more" : "") }), res = i ? resRow(() => { const d = diffOf(r, i); return d == null ? "기울기 (높이차/거리)" : `기울기 (${d} / ${fmt(distOf(r, i))})`; }, () => slopeOf(r, i)) : "";
    const say = () => { msg.textContent = (hOf(r, i) == null ? "위치가 틀렸으면 도면을 다시 누르세요." : "도면을 누르면 다음 점을 찍습니다."); };
    const ch = () => { store(); say(); if (res) res.paint(); draw(); };
    const h = hInput(r, i, ch); h.addEventListener("keydown", (e) => { if (e.key === "Enter") { h.blur(); next(); } });
    const next = () => { st.cur = null; card(false); unpan(); draw(); flash("다음 점을 누른 채 끌어서 놓으세요"); };
    c = el("div", { id: "tsCard" }, el("div", { class: "ts-head" }, el("b", {}, `부동침하 ${r.no} · 점 ${i + 1}`), el("button", { class: "ts-del", onclick: dropPoint }, "이 점 지우기")),
      i ? el("div", { class: "ts-row" }, el("label", {}, "거리 (mm)"), distBox(r, i, ch)) : "",
      el("div", { class: "ts-row" }, el("label", {}, "높이 (mm)"), el("div", { class: "ts-hbox" }, h, sign(h))), res, msg,
      el("div", { class: "ts-go" }, el("button", { class: "b gray", onclick: next }, "다음 점 찍기"), i ? el("button", { class: "b ok", onclick: finish }, "완료") : ""));
    say(); $id("stage").append(c);
    const y = w2s(...ptAt(r, i))[1], top = c.offsetTop;      // 찍은 점이 입력창에 가리면 도면을 위로 밀어 보이게
    if (y > top - 34) { const d = (y - Math.max(142, top - 60)) / S.view.s; S.view.oy -= d; st.pan = (st.pan || 0) + d; draw(); }
  }
  // 입력창(오른쪽) 안의 표
  function settleBody(r, can, changed) {
    const box = el("div", { class: "ts-pts" }), all = resRow("최대 기울기", () => worst(r)); let open = null;
    const lab = (i) => { const c = slopeOf(r, i); return c ? `${c.txt} (${c.g})` : "기울기 -"; }, title = (i) => { const d = diffOf(r, i); return `↕ ${fmt(distOf(r, i))} mm${d == null ? "" : ` · 높이차 ${d}`}`; };
    const paint = () => { box.querySelectorAll(".ts-seg").forEach((x, k) => { x.children[0].textContent = title(k + 1); x.children[1].textContent = lab(k + 1); }); all.paint(); changed(); };
    const render = () => {
      box.innerHTML = "";
      ptsOf(r).forEach((p, i) => {
        if (i) { const db = el("button", { class: "ts-seg", disabled: can ? null : "", onclick: () => { open = open === i ? null : i; render(); } }, el("span", {}, title(i)), el("b", {}, lab(i)), can ? el("small", {}, open === i ? "닫기" : "거리 고치기") : ""); box.append(db);
          if (open === i) box.append(distBox(r, i, paint)); }
        const h = hInput(r, i, paint); if (!can) h.disabled = true;
        box.append(el("div", { class: "ts-pt" }, el("i", {}, String(i + 1)), h, can ? sign(h) : "", el("span", {}, "mm"),
          can && ptN(r) > 2 ? el("button", { class: "ts-del", onclick: () => { cut(r, i); open = null; changed(); render(); } }, "지우기") : ""));
      });
      all.paint(); box.append(all);
    };
    render(); return box;
  }

  // ------------------------------------------------------------------ 기울기 입력 (새로 만들 때 = 창, 고칠 때 = 오른쪽 입력창)
  function criteria() {
    const cur = arguments[0];
    overlay((b, close) => b.append(el("h3", {}, "기울기 평가기준"), el("div", { class: "ts-tw" }, el("table", { class: "ts-crit" },
      el("tr", {}, ...["평가등급", "기울기(각변위)", "내용", "안전조치"].map((t) => el("th", {}, t))),
      ...GRADES.map((g) => el("tr", { class: g.g === cur ? "on" : "" }, el("th", { style: `color:${g.c}` }, g.g), el("td", {}, g.t), el("td", {}, g.d), el("td", {}, g.act))))),
      el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b ok", onclick: close }, "닫기"))));
  }
  const TH = [["thH", "θ", "H", "상부 검측점의 연직각"], ["thL", "θ", "L", "하부 검측점의 연직각"], ["thd", "θ", "d", "상부와 하부의 수평각"]];
  const HF = [["hH", "H", "", "상부 검측점 ~ 변위 검측부분", "m"], ["hH2", "H", "2", "변위 검측부분 ~ 건축물 하부", "m"], ["hD", "δ", "", "변위 검측부분의 변위값", "mm"]];
  function toDms(v) {                              // 예전에 도(소수)로 적은 값 → 도-분-초 (0.1초까지)
    if (/\d-/.test(String(v ?? ""))) return v; const a = ang(v); if (a == null) return "";
    const t = Math.round(Math.abs(a) * 36000), s = t / 10; return `${Math.floor(s / 3600)}-${Math.floor(s / 60) % 60}-${+((t % 600) / 10).toFixed(1)}`;
  }
  function tiltBody(r, can, changed) {
    const f = r.fields = r.fields || {}, box = el("div", { class: "ts-tilt" });
    const clear = () => { if (f.slope) { delete f.slope; delete f.grade; box.querySelector(".ts-res").replaceChildren(); } changed(); };
    const render = () => {
      box.innerHTML = "";
      const img = el("img", { src: isHD(f) ? "img/tilt_guide_hd.png" : "img/tilt_guide.png", alt: `건물 기울기 검측 개념도 (${f.way || DMS})`, onclick: () => photoZoom(img.getAttribute("src")) });
      const one = (k, o = {}) => { const i = el("input", Object.assign({ type: "text", inputmode: "decimal", class: "ts-num", disabled: can ? null : "" }, o)); i.value = f[k] ?? ""; i.oninput = () => { f[k] = i.value.trim(); clear(); }; return i; };
      const three = (k, lab) => { const p = String(toDms(f[k])).split("-"), ins = ["°", "′", "″"].map((u, j) => { const i = el("input", { type: "text", inputmode: "decimal", class: "ts-num", "aria-label": `${lab} ${["도", "분", "초"][j]}`, disabled: can ? null : "" }); i.value = p[j] ?? "";
        i.oninput = () => { const v = ins.map((x) => x.value.trim()); f[k] = v.some(Boolean) ? v.map((x) => x || "0").join("-") : ""; clear(); }; return i; });
        return el("div", { class: "ts-dms" }, ...ins.flatMap((i, j) => [i, el("span", {}, "°′″"[j])])); };
      // 검측법을 바꿔도 다른 쪽에 적은 값은 그대로 두고, 결과만 고른 검측법으로 다시 계산
      const way = (t) => { const on = (f.way || DMS) === t; return el("button", { class: on ? "on" : "", "aria-pressed": String(on), disabled: can ? null : "", onclick: () => { if (on) return; setWay(f, t); keep("tsWay", t); delete f.slope; delete f.grade;
        const c = calc(f); if (!c.err) { f.slope = c.txt; f.grade = c.g; } changed(); render(); } }, t); };
      const row = (k, a, s, d, u, lab) => el("div", { class: "ts-in" }, el("label", {}, el("b", {}, a, s ? el("sub", {}, s) : ""), el("small", {}, d)), el("div", { class: "ts-dms ts-one" }, one(k, { "aria-label": lab }), el("span", {}, u)));
      box.append(el("div", { class: "ts-unit" }, el("span", {}, "검측법"), way(DMS), way(HD)), el("div", { class: "ts-guide" }, img), el("p", { class: "small" }, "그림을 누르면 전체가 크게 보입니다."),
        row("L", "L", "", "수평거리", "m", "L 수평거리 (m)"),
        ...(isHD(f) ? HF.map(([k, a, s, d, u]) => row(k, a, s, d, u, `${a}${s} ${d} (${u})`)) : TH.map(([k, a, s, d]) => el("div", { class: "ts-in" }, el("label", {}, el("b", {}, a, el("sub", {}, s)), el("small", {}, d)), three(k, a + s)))),
        can ? el("button", { class: "ts-calc", onclick: () => { if (compute(r)) { changed(); result(); box.querySelector(".ts-res").scrollIntoView({ block: "nearest" }); } } }, "계산") : "", el("div", { class: "ts-res" }));
      result();
    };
    const result = () => {
      const o = box.querySelector(".ts-res"); o.replaceChildren(); if (!f.slope) return; const c = calc(f); if (c.err) return;
      const g = GRADES.find((x) => x.g === c.g), m = (v) => `${v.toFixed(3)} m`, row = (n, s, v) => el("div", {}, el("span", {}, n, s ? el("sub", {}, s) : ""), el("b", {}, v));
      o.append(isHD(f) ? el("div", { class: "ts-vals" }, row("H", "1", m(c.H1)), row("H − H", "2", m(c.H - c.H2)), row("δ 변위", "", `${+(c.dl * 1000).toFixed(2)} mm`), row("(H − H₂) / δ", "", c.txt === "0" ? "-" : String(c.n)))
        : el("div", { class: "ts-vals" }, row("a", "", deg(c.a)), row("b", "", deg(c.b)), row("C", "", deg(c.C)), row("E 경사거리", "", m(c.E)), row("H", "", m(c.H)), row("H", "2", m(c.H2)), row("H", "1", m(c.H1)), row("δ 수평변위", "", `${(c.dl * 1000).toFixed(1)} mm`)),
        el("div", { class: "ts-final" }, el("div", {}, el("small", {}, "기울기"), el("strong", {}, c.txt)), el("div", { style: `color:${g.c}` }, el("small", {}, "등급"), el("strong", {}, c.g)), el("button", { onclick: () => criteria(c.g) }, "산정기준")));
    };
    render(); return box;
  }
  function compute(r) { const c = calc(r.fields); if (c.err) { toast(c.err, 3000); return false; } r.fields.slope = c.txt; r.fields.grade = c.g; return true; }
  const setWay = (f, t) => { if (t === HD) f.way = HD; else delete f.way; };
  const any = (r) => ["L", ...TH.map((t) => t[0]), ...HF.map((t) => t[0])].some((k) => r.fields[k]);
  // [계산] 을 안 누르고 저장해도 값이 다 있으면 계산해서 저장. false = 값이 이상해서 멈춤
  function beforeSave(r) {
    if (!isLine(r)) return true; if (!isTilt(r)) { sync(r); return true; }
    if (r.fields.slope || !needs(r.fields).every((k) => r.fields[k])) return true; return compute(r);
  }
  function tiltSheet(r) {
    r.fields = r.fields || {}; setWay(r.fields, ls("tsWay", DMS));      // 새 기록 = 지난번에 고른 검측법
    const m = $("#modal"), shut = () => { m.classList.remove("show"); m._back = null; delete m.dataset.lock; st.rec = null; draw(); };
    const cancel = () => { if (any(r) && !confirm("적은 값을 버리고 이 기울기 조사를 취소할까요?")) { m._back = cancel; return; } shut(); };
    sheet((b) => b.append(el("h3", {}, `기울기 ${r.no}`), tiltBody(r, true, draw), el("div", { class: "btns ts-foot" }, el("button", { class: "b gray", onclick: cancel }, "취소"), el("span", { class: "sp" }),
      el("button", { class: "b ok", onclick: () => { if (!beforeSave(r)) return; shut(); hist("추가", () => saveRec(r)); renderList(); draw(); toast(`기울기 ${r.no} 저장${r.fields.slope ? ` — ${short(r)}` : " — 측정값은 나중에 넣을 수 있습니다"}`, 2600); } }, "저장"))));
    m.dataset.lock = "1"; m._back = cancel;        // 바깥을 잘못 눌러 적던 값이 없어지지 않게
  }

  // ------------------------------------------------------------------ 오른쪽 입력창 (app.js renderForm)
  function form(f, rec, editing, ro) {
    const can = editing && !ro; f.append(el("div", { class: "ts-title" }, el("b", {}, `${rec.purpose} ${listNo(rec)}`), el("span", {}, text(rec))));
    if (isTilt(rec)) f.append(tiltBody(rec, can, draw));
    else { rec.fields.pts = ptsOf(rec); f.append(settleBody(rec, can, () => { sync(rec); f.querySelector(".ts-title span").textContent = text(rec); draw(); }),
      ro ? "" : el("button", { class: "val wide", onclick: () => resume(rec) }, "이어서 점 찍기")); }
  }

  // ------------------------------------------------------------------ 메뉴
  function opts(box) {                             // [기울기/부동침하] 아래 줄
    if (st.rec && st.kind === SET) {
      box.append(el("span", { class: "po-lab" }, `부동침하 ${st.rec.no} · 점 ${ptN(st.rec)}개`), el("button", { class: "go", onclick: finish }, "✔ 완료"), el("button", { onclick: askDiscard }, "✕ 취소")); return; }
    for (const k of [TILT, SET]) box.append(el("button", { class: "pre" + (st.kind === k ? " on" : ""), "aria-pressed": String(st.kind === k), style: `--c:${purposeColor(k)}`, onclick: () => { if (window.PO) PO.clearOp(); st.kind = k; keep("tsKind", k); buildPointOpts(); flash(HINT[k]); } }, k));
  }
  const enter = () => { S.leadAct = null; S.areaPending = null; flash(HINT[st.kind]); };
  function leave() {                               // 다른 메뉴 · 다른 도면으로 갈 때: 점이 2개 이상이면 그대로 완료
    const r = st.rec; if (!r || isTilt(r)) return; if (ptN(r) >= 2) finish(); else discard();
  }
  function back() {
    if (!st.rec || isTilt(st.rec)) return false;
    if (st.cur != null) { st.cur = null; card(false); unpan(); draw(); flash("다음 점을 찍거나 [✔ 완료] 를 누르세요"); return true; }
    if (ptN(st.rec) >= 2) finish(); else discard(); return true;
  }
  const pts = (r) => Array.from({ length: ptN(r) }, (_, i) => ptAt(r, i));
  function near(r, x, y, tol) {                    // 선에서 tol(mm) 안인가
    const v = pts(r); return v.some((b, i) => { const a = v[Math.max(0, i - 1)], dx = b[0] - a[0], dy = b[1] - a[1], L = dx * dx + dy * dy, t = L ? Math.max(0, Math.min(1, ((x - a[0]) * dx + (y - a[1]) * dy) / L)) : 0;
      return Math.hypot(x - a[0] - dx * t, y - a[1] - dy * t) <= tol; });
  }
  function shift(r, dx, dy) { r.line = r.line.map((v, i) => Math.round(v + (i % 2 ? dy : dx))); [r.x, r.y] = r.line; }
  return { isLine, isTilt, calcTilt, calcHeight, ang, GRADES, short, text, drawLine, drawDraft, down, move, up, form, beforeSave, opts, enter, leave, back, shift, pts, near, undoPt, redoPt, hint: () => HINT[st.kind], get rec() { return st.rec; } };
})();
window.TLS = TLS;

// ---- 위 메뉴 ▸ : 하중조사 · 기울기/부동침하 · 전개도 접기 / 펼치기 (고른 것은 접어도 보임)
(() => {
  const seg = document.getElementById("modeSeg"), b = document.getElementById("modeMore");
  const set = (open) => { seg.classList.toggle("folded", !open); b.setAttribute("aria-expanded", String(open)); b.title = open ? "조사 접기" : "조사 더 보기"; b.setAttribute("aria-label", b.title); if (open) seg.scrollLeft = 9999; };
  b.addEventListener("click", (e) => { e.stopPropagation(); set(seg.classList.contains("folded")); });
  set(false);
})();
