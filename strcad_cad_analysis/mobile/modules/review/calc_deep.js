// StrCAD 부재검토 — RC 깊은보 (스트럿-타이 모델) 계산
// PC 프로그램 basic_design/rc/beam_stm.py (calc_deep) 를 옮긴 것.
//   기준: KDS 14 20 22 4.7 (깊은보: ln ≤ 4h 또는 집중하중이 받침에서 2h 이내),  KDS 14 20 24 (스트럿-타이 모델)
//   모델: 단순지지, 위쪽 = 압축 스트럿, 아래쪽 = 인장 타이(주근), 하중점과 받침을 잇는 경사 스트럿
//         집중하중 자리마다 절점. 등분포하중(+자중)은 옆 절점으로 나눔. 집중하중이 없으면 L/4 · 3L/4 두 절점
//   강도: 스트럿 · 절점 φ 0.75,  타이 φ 0.85.   스트럿 fce = 0.85·βs·fck,  절점 fce = 0.85·βn·fck (CCC 1.0 / CCT 0.8 / CTT 0.6)
//   복부 철근: 수직 ρv ≥ 0.0025, 수평 ρh ≥ 0.0015, 간격 ≤ min(d/5, 300).  식 (4.2-3) Σ ≥ 0.003 이면 βs 0.75, 아니면 0.60
//   전단 상한: Vu ≤ φ·(5/6)·√fck·b·d
// 단위: mm, MPa. 하중 입력 kN · kN/m, 내부 힘 N
"use strict";
const DEEP = (function () {
  const B = typeof BEAM !== "undefined" ? BEAM : require("./calc_beam.js");
  const BARS = B.BARS, PHI_S = 0.75, PHI_T = 0.85, PHI_V = 0.75, GAMMA_C = 24e-6, THETA_MIN = 25, MAX_LAYERS = 5;
  const bad = (msg) => { const e = new Error(msg); e.input = true; throw e; };
  const floor10 = (v) => Math.floor(v / 10 + 1e-9) * 10, rad = (a) => a * Math.PI / 180;

  // 하중 → 위쪽 절점 [[x, P(N), 재하판 폭, 가상절점?]], 받침으로 바로 가는 하중
  function nodalLoads(L, loads, w, lb1, lb2) {
    const pts = new Map();
    for (const [P, x, lp] of loads) {
      if (P <= 0) continue;
      if (!(lb1 / 2 < x && x < L - lb2 / 2)) bad(`집중하중 위치 x = ${x} mm 는 받침 사이에 있어야 합니다 (${lb1 / 2} 보다 크고 ${L - lb2 / 2} 보다 작게).`);
      const key = Math.round(x * 1000) / 1000;
      if (pts.has(key)) { const p = pts.get(key); p[1] += P; p[2] = Math.max(p[2], lp); } else pts.set(key, [x, P, lp, false]);
    }
    const nodes = [...pts.keys()].sort((a, b) => a - b).map((k) => pts.get(k));
    if (!nodes.length) {
      if (w <= 0) bad("하중이 없습니다. 집중하중이나 등분포하중을 넣어 주세요.");
      return { top: [[L / 4, w * L / 2, L / 4, true], [3 * L / 4, w * L / 2, L / 4, true]], pd1: 0, pd2: 0 };
    }
    let pd1 = 0, pd2 = 0;
    if (w > 0) {
      const xs = [0].concat(nodes.map((n) => n[0]), [L]), share = xs.map(() => 0);
      for (let i = 0; i < xs.length - 1; i++) { const half = w * (xs[i + 1] - xs[i]) / 2; share[i] += half; share[i + 1] += half; }
      pd1 = share[0]; pd2 = share[share.length - 1];
      nodes.forEach((n, i) => { n[1] += share[i + 1]; });
    }
    return { top: nodes, pd1, pd2 };
  }
  // 최소제곱 풀이 (정규방정식 + 부분 피벗 소거)
  function lstsq(A, rhs) {
    const n = A[0].length, M = [];
    for (let i = 0; i < n; i++) { M.push(new Array(n + 1).fill(0)); for (let j = 0; j < n; j++) { let s = 0; for (const r of A) s += r[i] * r[j]; M[i][j] = s; } let t = 0; A.forEach((r, k) => { t += r[i] * rhs[k]; }); M[i][n] = t; }
    for (let c = 0; c < n; c++) {
      let p = c; for (let r = c + 1; r < n; r++) if (Math.abs(M[r][c]) > Math.abs(M[p][c])) p = r;
      if (Math.abs(M[p][c]) < 1e-12) return null;
      [M[c], M[p]] = [M[p], M[c]];
      for (let r = 0; r < n; r++) if (r !== c) { const f = M[r][c] / M[c][c]; if (f) for (let k = c; k <= n; k++) M[r][k] -= f * M[c][k]; }
    }
    return M.map((r, i) => r[n] / r[i]);
  }
  // 정정 트러스 (인장 +)
  function solveTruss(L, X, P, jd) {
    const n = X.length, nodes = { B0: [0, 0] }, pmax = Math.max(...P);
    X.forEach((x, i) => { nodes["T" + (i + 1)] = [x, jd]; nodes["B" + (i + 1)] = [x, 0]; });
    nodes["B" + (n + 1)] = [L, 0];
    const RL0 = P.reduce((s, p, i) => s + p * (L - X[i]), 0) / L, mem = [];
    for (let k = 1; k < n; k++) mem.push({ kind: "top", i: "T" + k, j: "T" + (k + 1) });
    for (let k = 0; k <= n; k++) mem.push({ kind: "bot", i: "B" + k, j: "B" + (k + 1) });
    for (let k = 1; k <= n; k++) mem.push({ kind: "vert", i: "T" + k, j: "B" + k });
    mem.push({ kind: "diag", i: "T1", j: "B0" });
    let V = RL0;
    for (let k = 1; k < n; k++) {
      V -= P[k - 1];
      if (V > 1e-6 * pmax) mem.push({ kind: "diag", i: "T" + (k + 1), j: "B" + k });
      else if (V < -1e-6 * pmax) mem.push({ kind: "diag", i: "T" + k, j: "B" + (k + 1) });
    }
    mem.push({ kind: "diag", i: "T" + n, j: "B" + (n + 1) });
    const names = Object.keys(nodes), idx = {}; names.forEach((nm, i) => { idx[nm] = i; });
    const nu = mem.length + 3, A = names.flatMap(() => [new Array(nu).fill(0), new Array(nu).fill(0)]), rhs = new Array(2 * names.length).fill(0);
    mem.forEach((m, c) => {
      const [xi, yi] = nodes[m.i], [xj, yj] = nodes[m.j], ln = Math.hypot(xj - xi, yj - yi), cx = (xj - xi) / ln, cy = (yj - yi) / ln, a = idx[m.i], b = idx[m.j];
      m.len = ln; A[2 * a][c] += cx; A[2 * a + 1][c] += cy; A[2 * b][c] -= cx; A[2 * b + 1][c] -= cy;
      m.theta = m.kind === "diag" ? Math.atan2(Math.abs(yj - yi), Math.abs(xj - xi)) * 180 / Math.PI : null;
    });
    A[2 * idx.B0 + 1][mem.length] = 1; A[2 * idx["B" + (n + 1)] + 1][mem.length + 1] = 1; A[2 * idx.B0][mem.length + 2] = 1;
    P.forEach((p, k) => { rhs[2 * idx["T" + (k + 1)] + 1] = p; });
    const sol = lstsq(A, rhs);
    let err = Infinity;
    if (sol) err = Math.max(...A.map((r, k) => Math.abs(r.reduce((s, v, c) => s + v * sol[c], 0) - rhs[k])));
    if (!(err <= 1e-6 * Math.max(pmax, 1))) bad("스트럿-타이 모델이 평형을 이루지 못합니다. 하중 위치를 확인해 주세요.");
    const tol = 1e-7 * P.reduce((s, p) => s + p, 0);
    mem.forEach((m, c) => { m.F = Math.abs(sol[c]) < tol ? 0 : sol[c]; });
    return { nodes, mem, RL: sol[mem.length], RR: sol[mem.length + 1] };
  }
  // 타이 배근: [[단, 개수, 아래에서 중심 높이]], 도심 높이 u
  function tieLayout(n, bar, cc, ds, per) {
    const db = BARS[bar][0], rows = []; let left = n, j = 0;
    while (left > 0) { const k = Math.min(per, left); rows.push([j + 1, k, cc + ds + db / 2 + j * (db + Math.max(25, db))]); left -= k; j++; }
    return { rows, u: n ? rows.reduce((s, r) => s + r[1] * r[2], 0) / n : cc + ds + db / 2 };
  }

  // inp = {L,b,h,cc,fck,fy,fyv,lb1,lb2,wu,selfw,tieBar,tieN(0 자동),vBar,vLegs,vS(0 자동),hBar,hS(0 자동),loads:[[P kN, x, lp]]}
  function calc(inp) {
    const { L, b, h, cc, fck, fy, fyv, lb1, lb2 } = inp, lam = 1;
    for (const [nm, v] of [["경간 L", L], ["폭 b", b], ["높이 h", h], ["fck", fck], ["fy", fy], ["fyv", fyv], ["왼쪽 받침폭", lb1], ["오른쪽 받침폭", lb2]]) if (!(v > 0)) bad(`${nm} 은(는) 0 보다 커야 합니다.`);
    if (cc < 20) bad("피복은 20 mm 이상이어야 합니다.");
    if (lb1 + lb2 >= L) bad("받침폭을 더한 값이 경간보다 큽니다.");
    const fyvC = Math.min(fyv, 500), tieBar = inp.tieBar, vBar = inp.vBar, hBar = inp.hBar, ds = BARS[vBar][0], db = BARS[tieBar][0], aT = BARS[tieBar][1];
    const wSw = inp.selfw ? 1.2 * GAMMA_C * b * h : 0, w = (inp.wu || 0) + wSw;
    const loads = inp.loads.map(([P, x, lp]) => [P * 1e3, x, lp]);
    for (const [P, x, lp] of loads) if (P > 0 && !(lp > 0)) bad(`x = ${x} mm 집중하중의 재하판 폭을 넣어 주세요.`);
    const { top, pd1, pd2 } = nodalLoads(L, loads, w, lb1, lb2), X = top.map((t) => t[0]), P = top.map((t) => t[1]), n = X.length;
    const ln = L - (lb1 + lb2) / 2, concX = loads.filter((l) => l[0] > 0).map((l) => l[1]);
    const near = concX.length > 0 && concX.every((x) => Math.min(x - lb1 / 2, L - lb2 / 2 - x) <= 2 * h), isDeep = ln <= 4 * h || near;

    const perMax = B.maxBars(b, cc, vBar, tieBar), nUser = Math.trunc(inp.tieN || 0);
    let ws = 0.15 * h, u = cc + ds + db / 2, jd, T, nBar = 2, rows = [], betaTop = 1, per = perMax;
    for (let it = 0; it < 60; it++) {
      jd = h - ws / 2 - u;
      if (jd <= 0.2 * h) bad("팔길이가 너무 작습니다 (단면 높이가 모자라거나 하중이 너무 큼). 높이 h 를 키워 주세요.");
      T = solveTruss(L, X, P, jd);
      const Tmax = Math.max(0, ...T.mem.filter((m) => m.kind === "bot").map((m) => m.F));
      betaTop = T.mem.some((m) => m.kind === "vert" && m.F > 0) ? 0.8 : 1;
      const wsNew = Tmax / (PHI_S * 0.85 * betaTop * fck * b), dEst = h - u;
      const asReq = Math.max(Tmax / (PHI_T * fy), Math.max(0.25 * Math.sqrt(fck) / fy, 1.4 / fy) * b * dEst);
      nBar = nUser > 0 ? nUser : Math.max(2, Math.ceil(asReq / aT - 1e-9));
      const wtNeed = Tmax / (PHI_S * 0.85 * 0.8 * fck * b);
      if (nUser <= 0) while (nBar * aT * fy / (0.85 * 0.8 * fck * b) < wtNeed - 1e-9 && nBar < 80) nBar++;
      per = Math.min(perMax, nBar);
      let lay = tieLayout(nBar, tieBar, cc, ds, per);
      while (2 * lay.u < wtNeed && per > 2 && lay.rows.length < MAX_LAYERS) { per--; lay = tieLayout(nBar, tieBar, cc, ds, per); }
      rows = lay.rows;
      const done = Math.abs(wsNew - ws) < 0.05 && Math.abs(lay.u - u) < 0.05;
      ws = wsNew; u = lay.u;
      if (done) break;
    }
    jd = h - ws / 2 - u;
    T = solveTruss(L, X, P, jd);
    const mem = T.mem, d = h - u, Tmax = Math.max(0, ...mem.filter((m) => m.kind === "bot").map((m) => m.F));
    const asMin = Math.max(0.25 * Math.sqrt(fck) / fy, 1.4 / fy) * b * d, asReq = Math.max(Tmax / (PHI_T * fy), asMin), asProv = nBar * aT;
    const wtGeo = 2 * u, wtMax = asProv * fy / (0.85 * 0.8 * fck * b), wt = Math.min(wtGeo, wtMax);
    const R1 = T.RL + pd1, R2 = T.RR + pd2, betaTopOf = {};
    for (let k = 1; k <= n; k++) { const vt = mem.find((m) => m.kind === "vert" && m.i === "T" + k); betaTopOf["T" + k] = vt && vt.F > 0 ? 0.8 : 1; }

    // 복부 철근
    const legs = Math.max(Math.trunc(inp.vLegs || 2), 2), Av = legs * BARS[vBar][1], Ah = 2 * BARS[hBar][1], sLim = Math.min(d / 5, 300);
    const diag = mem.filter((m) => m.kind === "diag"), vertT = mem.filter((m) => m.kind === "vert" && m.F > 0), xsAll = [0].concat(X, [L]);
    let sVt = null;
    for (const m of vertT) {
      const k = +m.i.slice(1); m.band = Math.min(xsAll[k] - xsAll[k - 1], xsAll[k + 1] - xsAll[k]); m.asReq = m.F / (PHI_T * fyvC);
      const sNeed = Av * m.band / m.asReq; sVt = sVt === null ? sNeed : Math.min(sVt, sNeed);
    }
    const svUser = +inp.vS || 0, shUser = +inp.hS || 0;
    let sv = svUser > 0 ? svUser : floor10(Math.min(Av / (0.0025 * b), sLim, sVt || 1e9)), sh = shUser > 0 ? shUser : floor10(Math.min(Ah / (0.0015 * b), sLim));
    if (!(sv > 0) || !(sh > 0)) bad("복부 철근 간격을 정할 수 없습니다. 철근 지름을 키우거나 간격을 직접 넣어 주세요.");
    const conf = (th, a, c) => Av / (b * a) * Math.cos(rad(th)) + Ah / (b * c) * Math.sin(rad(th)), confFck = fck <= 40;
    if (confFck) while ((svUser <= 0 || shUser <= 0) && Math.min(...diag.map((m) => conf(m.theta, sv, sh))) < 0.003) {
      const gv = svUser <= 0 && sv > 80 ? conf(45, sv - 10, sh) : -1, gh = shUser <= 0 && sh > 80 ? conf(45, sv, sh - 10) : -1;
      if (gv < 0 && gh < 0) break;
      if (gv >= gh) sv -= 10; else sh -= 10;
    }
    const rhoV = Av / (b * sv), rhoH = Ah / (b * sh);
    for (const m of diag) { m.conf = conf(m.theta, sv, sh); m.betaS = confFck && m.conf >= 0.003 ? 0.75 * lam : 0.6 * lam; }

    // 스트럿 · 타이 · 절점 검토
    const checks = [], ncheck = [], why = []; let ok = true;
    const kN = (v) => (v / 1e3).toLocaleString("en-US", { maximumFractionDigits: 0 });
    const addM = (name, kind, fu, width, beta, cap, note) => { const r = cap > 0 ? fu / cap : 9.99, good = r <= 1 + 5e-4; checks.push({ name, kind, Fu: fu, w: width, beta, cap, ratio: r, ok: good, note: note || "" }); if (!good) { ok = false; why.push(`${name} ${kind}: Fu ${kN(fu)} kN > φFn ${kN(cap)} kN`); } };
    const addN = (node, type, face, fu, width, bn) => { const cap = PHI_S * 0.85 * bn * fck * width * b, r = cap > 0 ? fu / cap : 9.99, good = r <= 1 + 5e-4; ncheck.push({ node, type, face, Fu: fu, w: width, bn, cap, ratio: r, ok: good }); if (!good) { ok = false; why.push(`절점 ${node} ${face}: Fu ${kN(fu)} kN > φFnn ${kN(cap)} kN`); } };
    const lpOf = {}; top.forEach((t, k) => { lpOf["T" + (k + 1)] = t[2]; });
    let sc = 0, ss = 0, tc = 0, vc = 0;
    for (const m of mem) if (m.kind === "top" && m.F < 0) { m.label = "C" + (++sc); addM(m.label, "상현 스트럿", -m.F, ws, 1, PHI_S * 0.85 * fck * ws * b, "프리즘"); }
    for (const m of diag) {
      m.label = "S" + (++ss);
      const t = rad(m.theta), vsum = diag.filter((o) => o.i === m.i).reduce((s, o) => s + Math.abs(o.F) * Math.sin(rad(o.theta)), 0) || 1;
      m.lpShare = lpOf[m.i] * Math.abs(m.F) * Math.sin(t) / vsum; m.wTop = m.lpShare * Math.sin(t) + ws * Math.cos(t);
      const kb = +m.j.slice(1);
      m.wBot = (kb === 0 ? lb1 : kb === n + 1 ? lb2 : lpOf["T" + kb]) * Math.sin(t) + wt * Math.cos(t);
      const wmin = Math.min(m.wTop, m.wBot);
      addM(m.label, "경사 스트럿", Math.abs(m.F), wmin, m.betaS, PHI_S * 0.85 * m.betaS * fck * wmin * b, "병모양");
      if (m.F > 0) { ok = false; why.push(`${m.label}: 경사 부재에 인장이 생김 (모델 확인)`); }
      if (m.theta < THETA_MIN - 1e-6) { ok = false; why.push(`${m.label}: 스트럿 각도 ${m.theta.toFixed(1)}° < ${THETA_MIN}°`); }
    }
    const tCap = PHI_T * asProv * fy;
    for (const m of mem) if (m.kind === "bot" && m.F > 0) { m.label = "T" + (++tc); addM(m.label, "하현 타이", m.F, wt, null, tCap, `${nBar}-${tieBar}`); }
    for (const m of vertT) { m.label = "V" + (++vc); m.asProv = Av * m.band / sv; addM(m.label, "수직 타이", m.F, m.band, null, PHI_T * fyvC * m.asProv, `${vBar}@${sv}`); }
    for (const m of mem) if (m.kind === "vert" && m.F < 0) { m.label = "V" + (++vc); const lp = top[+m.i.slice(1) - 1][2]; addM(m.label, "수직 스트럿", -m.F, lp, 1, PHI_S * 0.85 * fck * lp * b, ""); }
    for (const [kb, R, lb, nm] of [[0, R1, lb1, "A"], [n + 1, R2, lb2, "B"]]) {
      const dm = diag.find((m) => m.j === "B" + kb), tie = mem.find((m) => m.kind === "bot" && (m.i === "B" + kb || m.j === "B" + kb));
      addN(nm + "(받침)", "CCT", "지압면", R, lb, 0.8); addN(nm + "(받침)", "CCT", "스트럿면", Math.abs(dm.F), dm.wBot, 0.8); addN(nm + "(받침)", "CCT", "타이 배면", tie.F, wt, 0.8);
    }
    for (let k = 1; k <= n; k++) {
      const tn = "T" + k, bn = betaTopOf[tn], typ = bn === 1 ? "CCC" : "CCT", lab = "P" + k + (top[k - 1][3] ? "(분포)" : "");
      addN(lab, typ, "지압면", P[k - 1], lpOf[tn], bn);
      const chord = mem.filter((m) => m.kind === "top" && (m.i === tn || m.j === tn)).map((m) => Math.abs(m.F)), dms = diag.filter((m) => m.i === tn);
      const hc = Math.max(...chord, dms.reduce((s, m) => s + Math.abs(m.F) * Math.cos(rad(m.theta)), 0) / (dms.length > 1 && !chord.length ? 2 : 1));
      addN(lab, typ, "상현면", hc, ws, bn);
      for (const m of dms) addN(lab, typ, m.label + " 면", Math.abs(m.F), m.wTop, bn);
    }
    for (const m of diag) { const kb = +m.j.slice(1); if (kb > 0 && kb < n + 1) addN(`N${kb}(하부)`, "CTT", m.label + " 면", Math.abs(m.F), m.wBot, 0.6); }

    const vu = Math.max(R1, R2), phiVnMax = PHI_V * 5 / 6 * lam * Math.sqrt(fck) * b * d;
    if (vu > phiVnMax) { ok = false; why.push(`전단 상한: Vu ${kN(vu)} kN > φ(5/6)√fck·b·d = ${kN(phiVnMax)} kN`); }
    if (asProv < asReq - 1e-6) { ok = false; why.push(`하현 타이 철근 부족: As ${asProv.toFixed(0)} < 필요 ${asReq.toFixed(0)} mm²`); }
    if (rows.length > 1 && rows[rows.length - 1][2] > h / 3) { ok = false; why.push("타이 철근 단이 너무 높이 올라갑니다. 철근 지름을 키워 주세요."); }
    const web = { Av, Ah, sv, sh, sLim, rhoV, rhoH, svMin: Av / (0.0025 * b), shMin: Ah / (0.0015 * b), sVt, legs,
      vOk: rhoV >= 0.0025 - 1e-9 && sv <= sLim + 1e-6, hOk: rhoH >= 0.0015 - 1e-9 && sh <= sLim + 1e-6, confMin: Math.min(...diag.map((m) => m.conf)), confFck };
    if (!web.vOk) { ok = false; why.push(`수직 전단철근: ρv ${rhoV.toFixed(4)} < 0.0025 또는 간격 > ${sLim.toFixed(0)} mm`); }
    if (!web.hOk) { ok = false; why.push(`수평 전단철근: ρh ${rhoH.toFixed(4)} < 0.0015 또는 간격 > ${sLim.toFixed(0)} mm`); }
    const thEnd = Math.min(...diag.filter((m) => m.j === "B0" || m.j === "B" + (n + 1)).map((m) => m.theta));
    const la = Math.min(lb1, lb2) + wt / (2 * Math.tan(rad(thEnd))) - cc, ld = Math.max(0.6 * db * fy / (lam * Math.sqrt(fck)) * (db <= 19.1 ? 0.8 : 1), 300), ldh = Math.max(0.24 * db * fy / (lam * Math.sqrt(fck)), 8 * db, 150);
    const anchor = la >= ld ? "직선 정착 가능" : la >= ldh ? "표준갈고리 정착" : "기계적 정착(헤드 철근) 필요";
    const maxRatio = Math.max(vu / phiVnMax, asReq / asProv, ...checks.map((c) => c.ratio), ...ncheck.map((c) => c.ratio));
    return { ln, isDeep, near, w, wSw, top, pd1, pd2, nodes: T.nodes, mem, R1, R2, jd, ws, u, d, wt, wtGeo, wtMax, betaTop, Tmax, asReq, asMin, asProv, nBar, rows, perMax,
      web, checks, ncheck, vu, phiVnMax, la, ld, ldh, anchor, ok, why, maxRatio, warn: why.slice(), autoTie: nUser <= 0, autoSv: svUser <= 0, autoSh: shUser <= 0 };
  }
  return { nodalLoads, solveTruss, tieLayout, calc };
})();
if (typeof module !== "undefined") module.exports = DEEP;
