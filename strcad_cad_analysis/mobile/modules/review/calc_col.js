// StrCAD 부재검토 — RC 기둥 계산 (화면과 무관한 순수 계산)
// PC 프로그램 basic_design/rc/column_calc.py (RC Column Lite) 를 옮긴 것. 식을 고치면 PC 쪽과 같이 고치기.
//   축력 + 2축 휨: 변형률 적합 해석 (중립축 각도 · 깊이를 찾아 Pu 가 일정한 단면에서 작용 모멘트 방향의 강도)
//   φ = εt 에 따라 0.65(띠철근) · 0.70(나선) ~ 0.85,   φPn,max = 0.80(나선 0.85)·φ·Po
//   세장효과(횡구속 골조): KLu/r ≤ 34 − 12(M1/M2) (≤ 40) 이면 무시, 넘으면 모멘트 확대 δns
//   전단: Vc = (1/6)(1 + Nu/(14Ag))√fck·bw·d,  Vs = Av·fyt·d/s ≤ (2/3)√fck·bw·d
//   띠철근 간격 ≤ min(16db, 48dt, 최소 치수), 철근비 0.01 ~ 0.08, 주근 순간격 ≥ max(40, 1.5db)
//   PC 와 다른 점: 주근은 1단만. 띠철근 간격을 단부 · 중앙부로 나눠 넣음 (전단 검토는 둘 중 넓은 간격으로).
//   PC 에 없는 것(앱에서 추가): 중간 · 특수 모멘트골조 기둥 단부 띠철근 간격 — SEIS 표 (KDS 14 20 80, 값 확인 필요)
// 단위: 길이 mm, 힘 kN, 모멘트 kN·m, 강도 MPa (안쪽 계산은 N · mm)
"use strict";
const COL = (function () {
  const B = typeof BEAM !== "undefined" ? BEAM : require("./calc_beam.js");
  const BARS = B.BARS, ES = 200000;

  // ── 배근 ──
  // 사각: nx = 위 · 아래 면(가로 Cx 방향)의 철근 수, ny = 좌 · 우 면(세로 Cy 방향)의 철근 수 (둘 다 모서리 포함). e = 면에서 철근 중심까지
  function barLayout(cx, cy, nx, ny, e) {
    const xs = [], ys = [], pts = [];
    for (let i = 0; i < nx; i++) xs.push(-cx / 2 + e + i * (cx - 2 * e) / (nx - 1));
    for (let j = 0; j < ny; j++) ys.push(-cy / 2 + e + j * (cy - 2 * e) / (ny - 1));
    for (const x of xs) pts.push([x, ys[0]]);
    for (const x of xs) pts.push([x, ys[ny - 1]]);
    for (let j = 1; j < ny - 1; j++) pts.push([xs[0], ys[j]], [xs[nx - 1], ys[j]]);
    return { pts, xs, ys };
  }
  function circleLayout(n, radius) {      // 위(90°)에서 시작해 같은 간격
    const p = [];
    for (let k = 0; k < n; k++) { const a = (90 + 360 * k / n) * Math.PI / 180; p.push([radius * Math.cos(a), radius * Math.sin(a)]); }
    return p;
  }
  function circlePoly(d, m) {             // 원을 m 각형으로 (면적이 원과 같게 반지름 보정)
    m = m || 96;
    const rad = d / 2 * Math.sqrt(2 * Math.PI / (m * Math.sin(2 * Math.PI / m))), p = [];
    for (let k = 0; k < m; k++) p.push([rad * Math.cos(2 * Math.PI * k / m), rad * Math.sin(2 * Math.PI * k / m)]);
    return p;
  }
  // 한 면의 철근 좌표 → 보강띠(크로스타이)로 잡아야 할 안쪽 철근 번호. 모서리는 지지, 하나 건너, 순간격 150 mm 넘으면 지지
  function supportedInterior(co, db) {
    const n = co.length, sup = [0];
    for (let i = 1; i < n - 1; i++) {
      if (i - sup[sup.length - 1] >= 2) sup.push(i);
      else if (co[i] - co[sup[sup.length - 1]] - db > 150 || co[i + 1] - co[i] - db > 150) sup.push(i);
    }
    return sup.filter((i) => i > 0 && i < n - 1);
  }

  // ── 단면 해석 ──
  function clip(poly, nx, ny, t0) {       // 다각형을 n·p ≥ t0 쪽으로 자름
    const out = [], m = poly.length;
    for (let k = 0; k < m; k++) {
      const p = poly[k], q = poly[(k + 1) % m], fp = nx * p[0] + ny * p[1] - t0, fq = nx * q[0] + ny * q[1] - t0;
      if (fp >= 0) out.push(p);
      if ((fp >= 0) !== (fq >= 0)) { const r = fp / (fp - fq); out.push([p[0] + r * (q[0] - p[0]), p[1] + r * (q[1] - p[1])]); }
    }
    return out;
  }
  function areaCentroid(poly) {
    const m = poly.length; let a = 0, cx = 0, cy = 0;
    if (m < 3) return [0, 0, 0];
    for (let k = 0; k < m; k++) { const [x0, y0] = poly[k], [x1, y1] = poly[(k + 1) % m], cr = x0 * y1 - x1 * y0; a += cr; cx += (x0 + x1) * cr; cy += (y0 + y1) * cr; }
    a *= 0.5;
    if (Math.abs(a) < 1e-9) return [0, 0, 0];
    return [Math.abs(a), cx / (6 * a), cy / (6 * a)];
  }
  // poly: 콘크리트 외곽, bars: [[x, y, 면적]], spiral: 나선철근 여부, phiFix: 강도감소계수를 직접 정할 때 그 값 (없으면 변형률에 따라 자동)
  function Section(poly, bars, fck, fy, spiral, phiFix) {
    const [eta, beta1, ecu] = B.stressBlock(fck), lim = B.strainLimits(fy);
    const S = { poly, bars, fck, fy, eta, beta1, ecu, fc: 0.85 * eta * fck, ag: areaCentroid(poly)[0], ast: bars.reduce((s, b) => s + b[2], 0), ey: lim[0], etl: lim[1], spiral: !!spiral };
    S.phic = phiFix || (spiral ? 0.70 : 0.65); S.kmax = spiral ? 0.85 : 0.80;
    S.po = S.fc * (S.ag - S.ast) + fy * S.ast; S.pnMax = S.kmax * S.po; S.phiPmax = S.phic * S.pnMax;
    S.phi = (et) => (phiFix ? phiFix : et <= S.ey ? S.phic : et >= S.etl ? 0.85 : S.phic + (0.85 - S.phic) * (et - S.ey) / (S.etl - S.ey));
    // 압축 방향 단위벡터 (cos α, sin α), 압축연단에서 깊이 c → [Pn, Mnx(+y 압축), Mny(+x 압축), εt, φ]
    S.state = (alpha, c) => {
      const nx = Math.cos(alpha), ny = Math.sin(alpha);
      let tmax = -1e99; for (const p of poly) tmax = Math.max(tmax, nx * p[0] + ny * p[1]);
      const a = Math.min(beta1 * c, 1e9), [ac, gx, gy] = areaCentroid(clip(poly, nx, ny, tmax - a));
      let P = S.fc * ac, Mx = P * gy, My = P * gx, et = -1e9;
      for (const [x, y, ab] of bars) {
        const dist = tmax - (nx * x + ny * y), eps = ecu * (c - dist) / c;
        let fs = Math.max(-fy, Math.min(fy, ES * eps));
        if (dist <= a) fs -= S.fc;
        const F = fs * ab; P += F; Mx += F * y; My += F * x; et = Math.max(et, -eps);
      }
      return [P, Mx, My, et, S.phi(et)];
    };
    S.design = (alpha, c) => { const [P, Mx, My, et, ph] = S.state(alpha, c); return [Math.min(ph * P, S.phiPmax), ph * Mx, ph * My, et, ph, P, Mx, My]; };
    // 주어진 α 에서 φPn = Pu 인 c → [φMnx, φMny, c, φ, εt, Mnx, Mny] 또는 null
    S.atLoad = (alpha, pu) => {
      let lo = 1, hi = 1e6;
      if (S.design(alpha, hi)[0] < pu || S.design(alpha, lo)[0] > pu) return null;
      for (let i = 0; i < 60; i++) { const mid = Math.sqrt(lo * hi); if (S.design(alpha, mid)[0] < pu) lo = mid; else hi = mid; if (hi / lo < 1 + 1e-7) break; }
      const d = S.design(alpha, hi);
      return [d[1], d[2], hi, d[4], d[3], d[6], d[7]];
    };
    return S;
  }
  const ang = (a) => ((a + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI;
  // Pu 가 일정한 단면에서 작용 모멘트 방향의 설계 휨강도 → {ratio, phiMx, phiMy, alpha, c, phi, epsT, cap, contour}
  function capacity(sec, pu, mux, muy, nA) {
    nA = nA || 144;
    const pts = [], contour = [];
    for (let k = 0; k < nA; k++) { const al = 2 * Math.PI * k / nA, r = sec.atLoad(al, pu); if (!r) return null; contour.push([r[0], r[1]]); pts.push([al, r]); }
    const mu = Math.hypot(mux, muy), pack = (al, r, ratio) => ({ ratio, phiMx: r[0], phiMy: r[1], alpha: al, c: r[2], phi: r[3], epsT: r[4], cap: Math.hypot(r[0], r[1]), contour });
    if (mu < 1e-9) { let b = pts[0]; for (const t of pts) if (Math.hypot(t[1][0], t[1][1]) < Math.hypot(b[1][0], b[1][1])) b = t; return pack(b[0], b[1], 0); }
    const psi = Math.atan2(muy, mux), dOf = (r) => ang(Math.atan2(r[1], r[0]) - psi);
    let best = null;
    for (let k = 0; k < nA; k++) {
      const a0 = pts[k][0], a1 = pts[(k + 1) % nA][0] + (k === nA - 1 ? 2 * Math.PI : 0), r0 = pts[k][1], r1 = pts[(k + 1) % nA][1], d0 = dOf(r0), d1 = dOf(r1);
      if (Math.abs(d0) < 1e-12) { best = [a0, r0]; break; }
      if (d0 * d1 < 0 && Math.abs(d0 - d1) < Math.PI) {
        let lo = a0, hi = a1, dlo = d0, r = r0;
        for (let i = 0; i < 40; i++) { const mid = (lo + hi) / 2; r = sec.atLoad(mid, pu); const dm = dOf(r); if (dm * dlo <= 0) hi = mid; else { lo = mid; dlo = dm; } }
        best = [hi, r]; break;
      }
    }
    if (!best) { best = pts[0]; for (const t of pts) if (Math.abs(dOf(t[1])) < Math.abs(dOf(best[1]))) best = t; }
    const cap = Math.hypot(best[1][0], best[1][1]);
    return pack(best[0], best[1], cap > 0 ? mu / cap : 99);
  }
  // α 방향 P-M 곡선 [[Pn, Mn, φPn, φMn]]  (N, N·mm)
  function pmCurve(sec, alpha, n) {
    n = n || 90;
    const t = -sec.fy * sec.ast, out = [[t, 0, sec.phi(1) * t, 0]];
    for (let k = 0; k <= n; k++) {
      const c = Math.pow(10, 0.3 + 5.7 * k / n), [P, Mx, My, , ph] = sec.state(alpha, c);
      out.push([Math.min(P, sec.pnMax), Math.hypot(Mx, My), Math.min(ph * P, sec.phiPmax), ph * Math.hypot(Mx, My)]);
    }
    return out;
  }
  // 한 방향 세장효과 (h: 그 방향 단면 깊이, r: 회전반경, ig: 단면2차모멘트, klu mm)
  function slender(pu, m2, m1m2, h, r, ig, klu, ec, betaD) {
    const klR = klu / r, lim = Math.min(34 - 12 * m1m2, 40), ei = 0.4 * ec * ig / (1 + betaD), pc = klu > 0 ? Math.PI ** 2 * ei / klu ** 2 : Infinity;
    let cm = 0.6 + 0.4 * m1m2;
    const m2min = pu * (15 + 0.03 * h) / 1e3, sl = klR > lim, mUse = sl ? Math.max(Math.abs(m2), m2min) : Math.abs(m2);
    if (sl && Math.abs(m2) < m2min) cm = 1;
    const unstable = sl && pu >= 0.75 * pc / 1e3, sg = m2 >= 0 ? 1 : -1;
    let delta = 1, dAct = 1;
    if (sl && !unstable) { delta = Math.max(cm / (1 - pu * 1e3 / (0.75 * pc)), 1); dAct = Math.max((0.6 + 0.4 * m1m2) / (1 - pu * 1e3 / (0.75 * pc)), 1); }
    return { r, klR, lim, ig, ei, pc, cm, m2min, slender: sl, delta, mUse, unstable, over100: klR > 100, dm: delta * mUse * sg, dmAct: dAct * Math.abs(m2) * sg, dAct, useMin: sl && mUse > Math.abs(m2) + 1e-9 };
  }
  function ecOf(fck) { const df = fck <= 40 ? 4 : fck >= 60 ? 6 : 4 + (fck - 40) / 10; return 8500 * Math.cbrt(fck + df); }
  function shearDir(pu, vu, bw, d, ag, fck, fys, av, s, tieLim, pv) {
    const nu = pu * 1e3, sq = Math.sqrt(fck);
    const vc = nu >= 0 ? (1 / 6) * (1 + nu / (14 * ag)) * sq * bw * d : Math.max((1 / 6) * (1 + nu / (3.5 * ag)) * sq * bw * d, 0);
    const fyt = Math.min(fys, 500), vs = av * fyt * d / s, vsMax = 2 / 3 * sq * bw * d, vuN = Math.abs(vu) * 1e3, req = [tieLim];
    let cs = "띠철근 간격";
    if (vuN > pv * vc / 2) { req.push(d / 2, 600, av * fyt / (Math.max(0.0625 * sq, 0.35) * bw)); cs = "최소 전단철근"; }
    const vsReq = Math.max(vuN / pv - vc, 0);
    if (vsReq > 0) { req.push(av * fyt * d / vsReq); if (vsReq > sq / 3 * bw * d) req.push(d / 4, 300); cs = "전단철근 필요"; }
    const sReq = Math.min(...req), cap = pv * (vc + Math.min(vs, vsMax));
    return { vu: Math.abs(vu), bw, d, vc, vs, phiVc: pv * vc, phiVs: pv * Math.min(vs, vsMax), cap, sReq, cs, vsReq, vsMax, ok: cap >= vuN - 1e-6 && s <= sReq + 1e-6 && vsReq <= vsMax };
  }

  // 내진 상세: 기둥 단부(lo 구간) 띠철근 최대 간격.  값을 고치려면 이 표만 고치면 됨 (KDS 14 20 80 과 맞는지 확인 필요)
  //   imf: min(8db, 24dt, 최소 치수/2, 300)     smf: min(최소 치수/4, 6db, 150)
  const SEIS = {
    imf: { name: "중간모멘트골조", lim: (db, dt, mn) => Math.min(8 * db, 24 * dt, mn / 2, 300) },
    smf: { name: "특수모멘트골조", lim: (db, dt, mn) => Math.min(mn / 4, 6 * db, 150) },
  };

  // inp = {shape:"rect"|"circ", cx, cy, dia, klu[m], fck, fy, fys, cc, phiV, frame,
  //        bar, nx, ny (사각) | n (원형), tie, tsE(단부 간격), tsM(중앙부 간격), spiral, allLegs,
  //        phiP (휨 · 축력 강도감소계수를 직접 정할 때, 0 = 자동), m1m2x, m1m2y, betaD, cases:[{pu, mux, muy, vux, vuy}]}
  function calc(inp) {
    const circ = inp.shape === "circ", cx = circ ? inp.dia : inp.cx, cy = circ ? inp.dia : inp.cy, { fck, fy, fys, cc } = inp;
    const [dt, at] = BARS[inp.tie], [db, ab] = BARS[inp.bar], spiral = circ && !!inp.spiral, pv = inp.phiV || 0.75;
    const e = cc + dt + db / 2, ts = Math.max(inp.tsE, inp.tsM), klu = inp.klu * 1000, checks = [], warn = [];
    const add = (sec, name, val, lim, ok, ref, soft) => checks.push({ sec, name, val, lim, st: ok ? "ok" : soft ? "chk" : "ng", ref });
    let pts, xs = [], ys = [], clear, n;
    if (circ) { n = inp.n; const rad = cx / 2 - e; pts = circleLayout(n, rad); clear = 2 * rad * Math.sin(Math.PI / n) - db; }
    else { n = 2 * inp.nx + 2 * (inp.ny - 2); const L = barLayout(cx, cy, inp.nx, inp.ny, e); pts = L.pts; xs = L.xs; ys = L.ys; clear = Math.min(xs[1] - xs[0], ys[1] - ys[0]) - db; }
    const bars = pts.map(([x, y]) => [x, y, ab]);
    const sec = Section(circ ? circlePoly(cx) : [[-cx / 2, -cy / 2], [cx / 2, -cy / 2], [cx / 2, cy / 2], [-cx / 2, cy / 2]], bars, fck, fy, spiral, inp.phiP > 0 ? inp.phiP : 0);
    const ec = ecOf(fck), rho = sec.ast / sec.ag;
    const supX = circ ? [] : supportedInterior(xs, db), supY = circ ? [] : supportedInterior(ys, db), all = inp.allLegs !== false;
    const legsY = circ ? 2 : 2 + (all ? supX.length : 0), legsX = circ ? 2 : 2 + (all ? supY.length : 0);
    const tieLim = Math.min(16 * db, 48 * dt, Math.min(cx, cy)), clearMin = Math.max(40, 1.5 * db);

    add("", "주근 철근비 ρ", rho.toFixed(4), "0.01 ~ 0.08", rho >= 0.01 - 1e-9 && rho <= 0.08 + 1e-9, "KDS 14 20 20 4.3.2");
    add("", "주근 순간격", clear.toFixed(0), `${clearMin.toFixed(0)} mm 이상`, clear >= clearMin - 1e-6, "KDS 14 20 50 4.2.2");
    if (circ && spiral) {
      const dcore = cx - 2 * cc, ach = Math.PI * dcore ** 2 / 4, rhoS = 4 * at / (dcore * ts), rhoSmin = 0.45 * (sec.ag / ach - 1) * fck / Math.min(fys, 700);
      add("", "나선철근비 ρs", rhoS.toFixed(4), `${rhoSmin.toFixed(4)} 이상`, rhoS >= rhoSmin - 1e-9, "KDS 14 20 20 4.3.2");
      add("", "나선철근 순간격", (ts - dt).toFixed(0), "25 ~ 75 mm", ts - dt >= 25 && ts - dt <= 75, "KDS 14 20 50 4.4.2");
      if (n < 6) add("", "주근 개수 (나선철근 기둥)", `${n}`, "6개 이상", false, "KDS 14 20 20 4.3.2");
    } else {
      add("단부", "띠철근 간격", `@${inp.tsE}`, `${tieLim.toFixed(0)} mm 이하 (16db, 48dt, 최소 치수)`, inp.tsE <= tieLim + 1e-6, "KDS 14 20 50 4.4.2");
      add("중앙부", "띠철근 간격", `@${inp.tsM}`, `${tieLim.toFixed(0)} mm 이하 (16db, 48dt, 최소 치수)`, inp.tsM <= tieLim + 1e-6, "KDS 14 20 50 4.4.2");
    }
    if (db > 31.8 + 1e-6) add("", "띠철근 지름 (D35 이상 주근)", inp.tie, "D13 이상", dt >= 12.7 - 1e-6, "KDS 14 20 50 4.4.2");
    add("", "피복 두께", `${cc}`, `${fck >= 40 ? 30 : 40} mm 이상 (옥내 기둥)`, cc >= (fck >= 40 ? 30 : 40), "KDS 14 20 50 4.3", true);
    const SZ = SEIS[inp.frame];
    if (SZ && !spiral) {
      const lim = SZ.lim(db, dt, Math.min(cx, cy)), lo = Math.max(klu / 6, Math.max(cx, cy), 450);
      add("단부", `${SZ.name} 띠철근 간격 (단부 ${lo.toFixed(0)} mm 구간)`, `@${inp.tsE}`, `${Math.floor(lim)} mm 이하`, inp.tsE <= lim + 1e-6, "KDS 14 20 80");
    }

    const pmax = sec.phiPmax / 1e3, cases = [];
    inp.cases.forEach((lc, k) => {
      const { pu, mux, muy, vux, vuy } = lc, why = [];
      let sx, sy, combos;
      if (circ) {
        const mu = Math.hypot(mux, muy), sr = slender(pu, mu, inp.m1m2x, cx, 0.25 * cx, Math.PI * cx ** 4 / 64, klu, ec, inp.betaD), ux = mu > 1e-9 ? mux / mu : 1, uy = mu > 1e-9 ? muy / mu : 0;
        sx = sy = sr; combos = [[sr.dm * ux, sr.dm * uy, ""]];
      } else {
        sx = slender(pu, mux, inp.m1m2x, cy, 0.3 * cy, cx * cy ** 3 / 12, klu, ec, inp.betaD);
        sy = slender(pu, muy, inp.m1m2y, cx, 0.3 * cx, cy * cx ** 3 / 12, klu, ec, inp.betaD);
        combos = [[sx.dmAct, sy.dmAct, ""]];             // 2축: 확대한 실제 모멘트. 최소 모멘트 M2,min 은 축마다 따로 검토해 불리한 쪽
        if (sx.useMin) combos.push([sx.dm, 0, "x"]);
        if (sy.useMin) combos.push([0, sy.dm, "y"]);
      }
      const pOk = pu <= pmax + 1e-9;
      let cap = null, dmx = combos[0][0], dmy = combos[0][1], minAx = "";
      if (pOk && pu * 1e3 >= -0.85 * fy * sec.ast)
        for (const [mx, my, ax] of combos) { const cp = capacity(sec, pu * 1e3, mx * 1e6, my * 1e6, circ ? 72 : 144); if (cp && (!cap || cp.ratio > cap.ratio)) { cap = cp; dmx = mx; dmy = my; minAx = ax; } }
      if (!pOk) why.push(`Pu ${pu.toFixed(0)} > φPn,max ${pmax.toFixed(0)} kN`);
      if (!cap && pOk) why.push("축인장력이 인장강도를 넘습니다");
      const ratio = cap ? cap.ratio : 99;
      if (cap && ratio > 1 + 1e-6) why.push(`휨: δMu/φMn = ${ratio.toFixed(3)} > 1.0`);
      for (const [s, ax] of circ ? [[sx, ""]] : [[sx, "x "], [sy, "y "]]) {
        if (s.unstable) why.push(`${ax}방향 Pu ≥ 0.75Pc — 좌굴 불안정 (단면을 키워야 함)`);
        if (s.over100) why.push(`${ax}방향 KLu/r = ${s.klR.toFixed(1)} > 100 — 2차 해석 필요`);
      }
      let shy, shx, shs;
      if (circ) { shy = shx = shearDir(pu, Math.hypot(vux, vuy), cx, 0.8 * cx, sec.ag, fck, fys, 2 * at, ts, spiral ? 1e9 : tieLim, pv); shs = [[shy, "전단"]]; }
      else {
        shy = shearDir(pu, vuy, cx, cy - e, sec.ag, fck, fys, legsY * at, ts, tieLim, pv);
        shx = shearDir(pu, vux, cy, cx - e, sec.ag, fck, fys, legsX * at, ts, tieLim, pv);
        shs = [[shy, "전단 Y"], [shx, "전단 X"]];
      }
      for (const [sh, nm] of shs) if (!sh.ok) why.push(`${nm}: ` + (sh.cap < sh.vu * 1e3 ? "φVn < Vu" : `띠철근 간격 @${ts} > 필요 @${Math.floor(sh.sReq)}`));
      const used = pu !== 0 || mux !== 0 || muy !== 0 || vux !== 0 || vuy !== 0;
      const rv = Math.max(shy.vu * 1e3 / Math.max(shy.cap, 1), shx.vu * 1e3 / Math.max(shx.cap, 1));
      cases.push({ no: k + 1, used, pu, mux, muy, vux, vuy, sx, sy, minAx, dmx, dmy, cap, ratio, pRatio: pu / pmax, shy, shx, ratioV: rv, ok: !why.length, why, worst: Math.max(cap ? ratio : 0, pu / pmax, rv) });
    });
    const usedCases = cases.filter((c) => c.used);
    usedCases.forEach((c) => c.why.forEach((w) => warn.push(`LC${c.no}: ${w}`)));
    const gov = usedCases.length ? usedCases.reduce((a, b) => (b.worst > a.worst ? b : a)) : cases[0];
    const detailOk = checks.every((c) => c.st !== "ng");
    return { circ, spiral, cx, cy, e, n, db, dt, bars, xs, ys, supX, supY, legsX, legsY, sec, ec, rho, tieLim, ts, pmax, checks, warn, cases, gov,
      ok: detailOk && usedCases.every((c) => c.ok), maxRatio: usedCases.length ? Math.max(...usedCases.map((c) => c.worst)) : 0 };
  }
  return { SEIS, barLayout, circleLayout, circlePoly, supportedInterior, Section, capacity, pmCurve, slender, ecOf, shearDir, calc };
})();
if (typeof module !== "undefined") module.exports = COL;
