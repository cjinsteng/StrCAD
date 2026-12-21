// StrCAD 부재검토 — RC 슬래브 계산 (화면과 무관한 순수 계산)
// PC 프로그램 basic_design/rc/slab_calc.py · slab_coef.py 의 식을 옮긴 것. 다른 점: PC 는 "필요한 간격"을 구하고,
// 앱은 넣은 배근(지름@간격)으로 "설계강도 ≥ Mu 인지"를 검토한다. 모멘트 · 전단 · 최소 두께 · 최소 철근 식은 PC 와 같다.
//   하중조합: U = max(1.4D, 1.2D + 1.6L)
//   1방향: 근사해법 모멘트 계수 (KDS 14 20 10 4.3.1)      2방향: 4변 지지 슬래브 계수법 (아래 COEF 표)
//   휨: 단철근 직사각형 (KDS 14 20 20 4.1)   최소(수축 · 온도) 철근: KDS 14 20 50 4.6.2
//   간격: 주철근 min(2t, 300, 균열 간격),  배력근 min(5t, 450)   최소 두께: KDS 14 20 30 표 4.2-1 / 4.2.2
//   전단: φVc = φ·(1/6)·√fck·b·d (KDS 14 20 22 4.2.1)
//   아직 안 옮긴 것: 처짐 계산(최소 두께보다 얇을 때), 테두리보 강성비 계산(2방향은 보로 지지된 슬래브 αfm ≥ 2.0 로 봄), 플랫 슬래브
// 단위: 경간 m, 단면 mm, 하중 kN/m², 모멘트 kN·m/m, 전단 kN/m, 강도 MPa
"use strict";
const SLAB = (function () {
  const B = typeof BEAM !== "undefined" ? BEAM : require("./calc_beam.js");
  const BARS = B.BARS;
  const M_RATIOS = [1.00, 0.95, 0.90, 0.85, 0.80, 0.75, 0.70, 0.65, 0.60, 0.55, 0.50];
  // 계수표: 행 = m(=단변/장변) 1.00 … 0.50, 열 = Case 1 … 9   (PC slab_coef.py 와 같은 값)
  const COEF = {
    CA_NEG: [[0,0.045,0,0.05,0.075,0.071,0,0.033,0.061],[0,0.05,0,0.055,0.079,0.075,0,0.038,0.065],[0,0.055,0,0.06,0.08,0.079,0,0.043,0.068],[0,0.06,0,0.066,0.082,0.083,0,0.049,0.072],[0,0.065,0,0.071,0.083,0.086,0,0.055,0.075],[0,0.069,0,0.076,0.085,0.088,0,0.061,0.078],[0,0.074,0,0.081,0.086,0.091,0,0.068,0.081],[0,0.077,0,0.085,0.087,0.093,0,0.074,0.083],[0,0.081,0,0.089,0.088,0.095,0,0.08,0.085],[0,0.084,0,0.092,0.089,0.096,0,0.085,0.086],[0,0.086,0,0.094,0.09,0.097,0,0.089,0.088]],
    CB_NEG: [[0,0.045,0.076,0.05,0,0,0.071,0.061,0.033],[0,0.041,0.072,0.045,0,0,0.067,0.056,0.029],[0,0.037,0.07,0.04,0,0,0.062,0.052,0.025],[0,0.031,0.065,0.034,0,0,0.057,0.046,0.021],[0,0.027,0.061,0.029,0,0,0.051,0.041,0.017],[0,0.022,0.056,0.024,0,0,0.044,0.036,0.014],[0,0.017,0.05,0.019,0,0,0.038,0.029,0.011],[0,0.014,0.043,0.015,0,0,0.031,0.024,0.008],[0,0.01,0.035,0.011,0,0,0.024,0.018,0.006],[0,0.007,0.028,0.008,0,0,0.019,0.014,0.005],[0,0.006,0.022,0.006,0,0,0.014,0.01,0.003]],
    CA_DL: [[0.036,0.018,0.018,0.027,0.027,0.033,0.027,0.02,0.023],[0.04,0.02,0.021,0.03,0.028,0.036,0.031,0.022,0.024],[0.045,0.022,0.025,0.033,0.029,0.039,0.035,0.025,0.026],[0.05,0.024,0.029,0.036,0.031,0.042,0.04,0.029,0.028],[0.056,0.026,0.034,0.039,0.032,0.045,0.045,0.032,0.029],[0.061,0.028,0.04,0.043,0.033,0.048,0.051,0.036,0.031],[0.068,0.03,0.046,0.046,0.035,0.051,0.058,0.04,0.033],[0.074,0.032,0.054,0.05,0.036,0.054,0.065,0.044,0.034],[0.081,0.034,0.062,0.053,0.037,0.056,0.073,0.048,0.036],[0.088,0.035,0.071,0.056,0.038,0.058,0.081,0.052,0.037],[0.095,0.037,0.08,0.059,0.039,0.061,0.089,0.056,0.038]],
    CB_DL: [[0.036,0.018,0.027,0.027,0.018,0.027,0.033,0.023,0.02],[0.033,0.016,0.025,0.024,0.015,0.024,0.031,0.021,0.017],[0.029,0.014,0.024,0.022,0.013,0.021,0.028,0.019,0.015],[0.026,0.012,0.022,0.019,0.011,0.017,0.025,0.017,0.013],[0.023,0.011,0.02,0.016,0.009,0.015,0.022,0.015,0.01],[0.019,0.009,0.018,0.013,0.007,0.012,0.02,0.013,0.007],[0.016,0.007,0.016,0.011,0.005,0.009,0.017,0.011,0.006],[0.013,0.006,0.014,0.009,0.004,0.007,0.014,0.009,0.005],[0.01,0.004,0.011,0.007,0.003,0.006,0.012,0.007,0.004],[0.008,0.003,0.009,0.005,0.002,0.004,0.009,0.005,0.003],[0.006,0.002,0.007,0.004,0.001,0.003,0.007,0.004,0.002]],
    CA_LL: [[0.036,0.027,0.027,0.032,0.032,0.035,0.032,0.028,0.03],[0.04,0.03,0.031,0.035,0.034,0.038,0.036,0.031,0.032],[0.045,0.034,0.035,0.039,0.037,0.042,0.04,0.035,0.036],[0.05,0.037,0.04,0.043,0.041,0.046,0.045,0.04,0.039],[0.056,0.041,0.045,0.048,0.044,0.051,0.051,0.044,0.042],[0.061,0.045,0.051,0.052,0.047,0.055,0.056,0.049,0.046],[0.068,0.049,0.057,0.057,0.051,0.06,0.063,0.054,0.05],[0.074,0.053,0.064,0.062,0.055,0.064,0.07,0.059,0.054],[0.081,0.058,0.071,0.067,0.059,0.068,0.077,0.065,0.059],[0.088,0.062,0.08,0.072,0.063,0.073,0.085,0.07,0.063],[0.095,0.066,0.088,0.077,0.067,0.078,0.092,0.076,0.067]],
    CB_LL: [[0.036,0.027,0.032,0.032,0.027,0.032,0.035,0.03,0.028],[0.033,0.025,0.029,0.029,0.024,0.029,0.032,0.027,0.025],[0.029,0.022,0.027,0.026,0.021,0.025,0.029,0.024,0.022],[0.026,0.019,0.024,0.023,0.019,0.022,0.026,0.022,0.02],[0.023,0.017,0.022,0.02,0.016,0.019,0.023,0.02,0.017],[0.019,0.014,0.019,0.016,0.013,0.016,0.02,0.016,0.013],[0.016,0.012,0.016,0.014,0.011,0.013,0.017,0.014,0.011],[0.013,0.01,0.014,0.011,0.009,0.01,0.014,0.011,0.009],[0.01,0.007,0.011,0.009,0.007,0.008,0.011,0.009,0.007],[0.008,0.006,0.009,0.007,0.005,0.006,0.009,0.007,0.006],[0.006,0.004,0.007,0.005,0.004,0.004,0.007,0.005,0.004]],
    WA: [[0.5,0.5,0.17,0.5,0.83,0.71,0.29,0.33,0.67],[0.55,0.55,0.2,0.55,0.86,0.75,0.33,0.38,0.71],[0.6,0.6,0.23,0.6,0.88,0.79,0.38,0.43,0.75],[0.66,0.66,0.28,0.66,0.9,0.83,0.43,0.49,0.79],[0.71,0.71,0.33,0.71,0.92,0.86,0.49,0.55,0.83],[0.76,0.76,0.39,0.76,0.94,0.88,0.56,0.61,0.86],[0.81,0.81,0.45,0.81,0.95,0.91,0.62,0.68,0.89],[0.85,0.85,0.53,0.85,0.96,0.93,0.69,0.74,0.92],[0.89,0.89,0.61,0.89,0.97,0.95,0.76,0.8,0.94],[0.92,0.92,0.69,0.92,0.98,0.96,0.81,0.85,0.95],[0.94,0.94,0.76,0.94,0.99,0.97,0.86,0.89,0.97]],
  };
  // Case → [상변, 하변, 좌변, 우변] 연속(1) 여부.  상 · 하변 = 단변(길이 Lx), 좌 · 우변 = 장변(길이 Ly)
  const CASE_EDGES = { 1: [0,0,0,0], 2: [1,1,1,1], 3: [1,1,0,0], 4: [1,0,1,0], 5: [0,0,1,1], 6: [0,0,1,0], 7: [1,0,0,0], 8: [1,1,1,0], 9: [1,0,1,1] };
  const CASE_DESC = {"1": "4변 불연속", "2": "4변 연속", "3": "단변 2개 연속", "4": "인접 2변 연속", "5": "장변 2개 연속", "6": "장변 1개 연속", "7": "단변 1개 연속", "8": "장변 1개 불연속", "9": "단변 1개 불연속"};
  // 1방향 지지: [이름, 최소 두께 l/n 의 n, 표 4.2-1 구분]
  const SP = typeof SPAN !== "undefined" ? SPAN : require("./calc_span.js"), PL = typeof PLATE !== "undefined" ? PLATE : require("./calc_plate.js");
  const SUPPORTS = { USER: ["양 끝 직접 설정", 20, "직접 설정"],  SS: ["단순 – 단순", 20, "단순 지지"], DC: ["불연속(단순) – 연속", 24, "1단 연속"], DCI: ["불연속(보 일체) – 연속", 24, "1단 연속"], CC: ["연속 – 연속", 28, "양단 연속"], CANT: ["캔틸레버", 10, "캔틸레버"] };

  function interp(tb, m, cs) {
    m = Math.max(0.5, Math.min(1, m));
    for (let i = 0; i < M_RATIOS.length - 1; i++) {
      const hi = M_RATIOS[i], lo = M_RATIOS[i + 1];
      if (lo <= m && m <= hi) { const r = (hi - m) / (hi - lo); return tb[i][cs - 1] + (tb[i + 1][cs - 1] - tb[i][cs - 1]) * r; }
    }
    return tb[tb.length - 1][cs - 1];
  }
  function coefficients(m, cs) {
    const wa = interp(COEF.WA, m, cs);
    return { caNeg: interp(COEF.CA_NEG, m, cs), cbNeg: interp(COEF.CB_NEG, m, cs), caDl: interp(COEF.CA_DL, m, cs), cbDl: interp(COEF.CB_DL, m, cs), caLl: interp(COEF.CA_LL, m, cs), cbLl: interp(COEF.CB_LL, m, cs), wa, wb: 1 - wa };
  }
  // 단철근 직사각형 단면 (폭 b) → {a, c, epsT, phi, phiMn[kN·m]}
  function section(as, d, fck, fy, pf, b) {
    b = b || 1000;
    const [eta, beta1, ecu] = B.stressBlock(fck), a = as * fy / (0.85 * eta * fck * b), c = a / beta1;
    const epsT = c > 0 ? ecu * (d - c) / c : 1, phi = B.phiOf(epsT, fy, pf);
    return { a, c, epsT, phi, phiMn: phi * as * fy * (d - a / 2) / 1e6 };
  }
  const rhoMin = (fy) => (fy <= 400 ? 0.0020 : Math.max(0.0020 * 400 / fy, 0.0014));     // 수축 · 온도 철근비 (전체 단면적 기준)
  const phiVc = (d, fck, pv, b) => pv * Math.sqrt(fck) * (b || 1000) * d / 6 / 1000;
  // 계수하중. k = {d1, d2, l} 하중조합 계수 (없으면 1.4D, 1.2D + 1.6L)
  function factored(wd, wl, k) {
    const d1 = k ? k.d1 : 1.4, d2 = k ? k.d2 : 1.2, kl = k ? k.l : 1.6, u1 = d1 * wd, u2 = d2 * wd + kl * wl;
    return u1 > u2 ? { wu: u1, wdu: u1, wlu: 0, txt: `${d1}Wd` } : { wu: u2, wdu: d2 * wd, wlu: kl * wl, txt: `${d2}Wd + ${kl}Wl` };
  }

  // 1방향 모멘트 · 전단 (PC calc_one_way 와 같음) → {mom:[{key,loc,n,note,mu}], vu, vTxt}
  function oneWayForces(wu, L, sup, spans) {
    const w2 = wu * L * L, short = L <= 3, two = +spans === 2;
    let mom, vu = wu * L / 2, vTxt = "Wu·L/2";
    if (sup === "SS") mom = [["Pos", "중앙부", 8, ""]];
    else if (sup === "CANT") { mom = [["Cont", "고정단", 2, ""]]; vu = wu * L; vTxt = "Wu·L"; }
    else if (sup === "CC") mom = [["Cont", "연속단", short ? 12 : 11, short ? "경간 3 m 이하" : ""], ["Pos", "중앙부", 16, ""]];
    else {
      mom = [["Cont", "연속단", short ? 12 : two ? 9 : 10, short ? "경간 3 m 이하" : two ? "2경간" : "3경간 이상"]];
      if (sup === "DCI") mom.push(["DisC", "불연속단", 24, "테두리보"], ["Pos", "중앙부", 14, ""]); else mom.push(["Pos", "중앙부", 11, ""]);
      vu = 1.15 * wu * L / 2; vTxt = "1.15·Wu·L/2";
    }
    return { mom: mom.map(([key, loc, n, note]) => ({ key, loc, n, note, mu: w2 / n })), vu, vTxt };
  }

  // 배근 한 줄 검토.  bar = {b:"D13", s:200}
  function rowCheck(dir, loc, mu, formula, d, bar, t, sMax, c) {
    const as = BARS[bar.b][1] / bar.s * 1000, sec = section(as, d, c.fck, c.fy, c.phiF), lim = B.strainLimits(c.fy);
    const asMin = rhoMin(c.fy) * 1000 * t;
    const r = { dir, loc, mu, formula, d, bar, as, asMin, sMax, phiMn: sec.phiMn, phi: sec.phi, epsT: sec.epsT, epsMin: lim[2], ratio: mu > 0 ? mu / sec.phiMn : 0 };
    r.okStr = sec.phiMn + 1e-9 >= mu; r.okEps = sec.epsT >= lim[2] - 1e-9; r.okMin = as >= asMin - 1e-6; r.okSp = bar.s <= sMax + 1e-9;
    r.ok = r.okStr && r.okEps && r.okMin && r.okSp;
    return r;
  }

  // 2방향 처짐 (근사): 판의 탄성 처짐(균열 전) × Ig/Ie.  Ie 는 가로 · 세로 방향 띠의 평균 (방향마다 0.70·하부 + 0.30·상부, 상부 모멘트가 없으면 하부만)
  //   p = 판 해석 결과 (하중 qRef 일 때),  rows = [가로 상부, 가로 하부, 세로 상부, 세로 하부] 배근 검토 줄 (As, d 를 씀)
  function plateDefl(inp, p, qRef, dOf, rows) {
    const { t, fck } = inp, o = inp.defl, ec = SP.ecOf(fck), nr = SP.ES / ec, ig = 1000 * t ** 3 / 12, mcr = 0.63 * Math.sqrt(fck) * ig / (t / 2) / 1e6, Dp = ec * t ** 3 / (12 * (1 - PL.NU ** 2)) / 1e6;
    const unit = [p.xTopPure, p.xBotPure, p.yTopPure, p.yBotPure].map((v) => v / qRef), icr = rows.map((r) => SP.iCracked(1000, r.as, r.d, nr));
    const one = (w) => {
      const ie = unit.map((u, i) => SP.iEff(mcr, u * w, ig, icr[i])), dir = (a, b) => (unit[a] * w > 1e-9 ? 0.7 * ie[b] + 0.3 * ie[a] : ie[b]), avg = (dir(0, 1) + dir(2, 3)) / 2;
      return { ie: avg, d: p.wMax / qRef * w / Dp * 1000 * ig / avg };
    };
    const sus = 0.5, xi = SP.xiOf(o.months || 60), D = one(inp.wd), DL = one(inp.wd + inp.wl), S = one(inp.wd + sus * inp.wl), live = DL.d - D.d, long = xi * S.d + live;
    const Ld = (o.L > 0 ? o.L : Math.min(inp.lx, inp.ly)) * 1000;
    return { plate: true, ec, n: nr, ig, mcr, xi, lam: xi, sus, D, DL, S, dD: D.d, dDL: DL.d, dS: S.d, live, long, L: Ld, limLive: o.live || 360, limLong: o.long || 480, aLive: Ld / (o.live || 360), aLong: Ld / (o.long || 480) };
  }

  // inp = {kind:"1way"|"2way", t, cc, fck, fy, phiF, phiV, kcr, wd, wl, wuDirect(계수하중 직접 — 없으면 안 씀),
  //        1방향 sup "USER" 일 때 e1 · e2 = {k, r} (양 끝 조건),  2방향 edges = {t, b, l, r} 가 있으면 판 해석
  //        1방향: L, sup, spans, main:{e:{b,s}, m:{b,s}}, temp:{b,s}
  //        2방향: lx, ly, cs(1~9), short:{e,m}, long:{e,m} }     e = 단부(상부근), m = 중앙(하부근)
  function calc(inp) {
    const { t, cc, fck, fy } = inp, pf = inp.phiF, pv = inp.phiV, kcr = inp.kcr, c = { fck, fy, phiF: pf };
    // wuDirect > 0 이면 계수하중을 직접 넣은 것 (2방향 계수법에서는 더 불리한 활하중 계수로 계산)
    const F = inp.wuDirect > 0 ? { wu: inp.wuDirect, wdu: 0, wlu: inp.wuDirect, txt: "직접 입력" } : inp.wuDirect === 0 ? { wu: 0, wdu: 0, wlu: 0, txt: "직접 입력" } : factored(inp.wd, inp.wl, inp.combo), warn = [], checks = [], rows = [], shear = [];
    const add = (sec, name, val, lim, ok, ref, soft) => checks.push({ sec, name, val, lim, st: ok ? "ok" : soft ? "chk" : "ng", ref });
    const loaded = F.wu > 0, direct = inp.wuDirect !== undefined && inp.wuDirect !== null;
    const fs = 2 / 3 * fy, sCrack = Math.min(375 * kcr / fs - 2.5 * cc, 300 * kcr / fs), sTemp = Math.min(5 * t, 450);
    const dOf = (bar, inner) => t - cc - BARS[bar.b][0] / 2 - (inner ? BARS[inner.b][0] : 0);
    let hReq, hTxt, res;
    if (inp.kind === "1way") {
      const L = inp.L, user = inp.sup === "USER";
      let f, nUser = 20, nmUser = "단순 지지";
      if (user) {      // 양 끝을 직접 설정: 고정 / 고정률 / 핀 / 자유 (calc_span.js)
        const u = SP.forces(F.wu, L, inp.e1, inp.e2), mom = [], cf = (c) => (c > 0 ? `${c.toFixed(4)}·Wu·L²` : "0");
        if (u.cant) { mom.push({ key: "Cont", loc: "고정단", mu: Math.max(u.M1, u.M2), txt: "Wu·L²/2 (캔틸레버)" }); nUser = 10; nmUser = "캔틸레버"; if ((u.fixedEnd === 1 ? inp.e1 : inp.e2).k !== "fix") warn.push("한쪽이 자유인 캔틸레버는 반대쪽을 완전 고정으로 보고 계산했습니다."); }
        else {
          if (u.M1 > 1e-9 || u.M2 > 1e-9) mom.push({ key: "Cont", loc: "단부", mu: Math.max(u.M1, u.M2), txt: `${cf(Math.max(u.c1, u.c2))} (왼쪽 ${SP.endText(inp.e1)}, 오른쪽 ${SP.endText(inp.e2)})` });
          mom.push({ key: "Pos", loc: "중앙부", mu: u.Mpos, txt: cf(u.cp) });
          const nc = (SP.gam(inp.e1) >= 0.5 ? 1 : 0) + (SP.gam(inp.e2) >= 0.5 ? 1 : 0); nUser = [20, 24, 28][nc]; nmUser = ["단순 지지", "1단 연속", "양단 연속"][nc];
        }
        f = { mom, vu: Math.max(u.V1, u.V2), vTxt: u.cant ? "Wu·L" : "Wu·L/2 ± (M1 − M2)/L", user: u };
      } else f = oneWayForces(F.wu, L, inp.sup, inp.spans);
      const sMain = Math.max(Math.min(2 * t, 300, sCrack), 0);
      const neg = f.mom.filter((x) => x.key !== "Pos"), pos = f.mom.find((x) => x.key === "Pos");
      const big = neg.length ? neg.reduce((a, b) => (b.mu > a.mu ? b : a)) : null;
      if (big) rows.push(rowCheck("주근", "단부", big.mu, big.txt || `Wu·L²/${big.n}` + (big.note ? ` (${big.note})` : ""), dOf(inp.main.e), inp.main.e, t, sMain, c));
      if (pos) rows.push(rowCheck("주근", "중앙", pos.mu, pos.txt || `Wu·L²/${pos.n}`, dOf(inp.main.m), inp.main.m, t, sMain, c));
      const d = Math.min(...rows.map((r) => r.d)), pvc = phiVc(d, fck, pv);
      shear.push({ label: "전단", vu: f.vu, txt: f.vTxt, d, phiVc: pvc, ok: f.vu <= pvc + 1e-9 });
      const asT = BARS[inp.temp.b][1] / inp.temp.s * 1000, asMin = rhoMin(fy) * 1000 * t;
      add("배력근", "철근량 (수축 · 온도)", asT.toFixed(0), `${asMin.toFixed(0)} mm²/m 이상`, asT >= asMin - 1e-6, "KDS 14 20 50 4.6.2");
      add("배력근", "간격", `@${inp.temp.s}`, `${sTemp.toFixed(0)} mm 이하 (5t, 450)`, inp.temp.s <= sTemp + 1e-9, "KDS 14 20 50 4.6.2");
      const kfy = Math.abs(fy - 400) < 1e-6 ? 1 : 0.43 + fy / 700, n = user ? nUser : SUPPORTS[inp.sup][1];
      hReq = L * 1000 / n * kfy; hTxt = `${user ? nmUser : SUPPORTS[inp.sup][2]} l/${n}`;
      if (!user && !direct && inp.sup !== "SS" && inp.sup !== "CANT" && inp.wl > 3 * inp.wd) warn.push("활하중이 고정하중의 3배를 넘어 근사해법(모멘트 계수)을 쓸 수 없습니다.");
      res = { forces: f, sMain };
      if (inp.defl && !direct && inp.wd + inp.wl > 0) {      // 처짐 계산 (사용하중, 폭 1 m). 계수법은 같은 모멘트 계수에 사용하중을 넣음 (PC 와 같은 방식)
        const nr = SP.ES / SP.ecOf(fck), asE = BARS[inp.main.e.b][1] / inp.main.e.s * 1000, asM = BARS[inp.main.m.b][1] / inp.main.m.s * 1000, Ld = inp.defl.L > 0 ? inp.defl.L : L;
        const icE = SP.iCracked(1000, asE, dOf(inp.main.e), nr), icM = SP.iCracked(1000, asM, dOf(inp.main.m), nr);
        const mom = user ? null : (w) => {
          const g = oneWayForces(w, Ld, inp.sup, inp.spans), v = (k) => { const x = g.mom.find((q) => q.key === k); return x ? x.mu : 0; };
          if (inp.sup === "CANT") return { cant: true, fixedEnd: 1, M1: v("Cont"), M2: 0, Mmid: 0, Mpos: 0 };
          return { cant: false, M1: inp.sup === "CC" ? v("Cont") : v("DisC"), M2: inp.sup === "SS" ? 0 : v("Cont"), Mmid: v("Pos"), Mpos: v("Pos") };
        };
        res.defl = SP.deflect({ b: 1000, h: t, fck, L: Ld, e1: inp.e1, e2: inp.e2, wd: inp.wd, wl: inp.wl, icr: { mid: icM, e1: icE, e2: icE }, rhoC: 0, months: inp.defl.months, mom, limLive: inp.defl.live, limLong: inp.defl.long });
      }
    } else if (inp.edges) {      // 2방향: 네 변을 직접 설정 → 판 해석 (calc_plate.js). 단변 = 가로(X, Lx) 방향 철근, 장변 = 세로(Y, Ly) 방향 철근
      const { lx, ly } = inp, sFlex = Math.min(2 * t, 300), p = PL.solve({ lx, ly, q: F.wu, edges: inp.edges }), E = inp.edges, tx = (a, b) => `${SP.endText(a)} · ${SP.endText(b)}`;
      const c = (v, span) => (F.wu > 0 ? (v / (F.wu * span * span)).toFixed(4) : "0");
      const cc_ = { fck, fy, phiF: pf };
      rows.push(rowCheck("가로(X)", "상부", p.xTop, `판 해석 ${c(p.xTop, lx)}·Wu·Lx² (좌우 변: ${tx(E.l, E.r)})`, dOf(inp.short.e), inp.short.e, t, sFlex, cc_));
      rows.push(rowCheck("가로(X)", "하부", p.xBot, `판 해석 ${c(p.xBot, lx)}·Wu·Lx²`, dOf(inp.short.m), inp.short.m, t, sFlex, cc_));
      rows.push(rowCheck("세로(Y)", "상부", p.yTop, `판 해석 ${c(p.yTop, ly)}·Wu·Ly² (위아래 변: ${tx(E.t, E.b)})`, dOf(inp.long.e, inp.short.e), inp.long.e, t, sFlex, cc_));
      rows.push(rowCheck("세로(Y)", "하부", p.yBot, `판 해석 ${c(p.yBot, ly)}·Wu·Ly²`, dOf(inp.long.m, inp.short.m), inp.long.m, t, sFlex, cc_));
      const ds = Math.min(rows[0].d, rows[1].d), dl = Math.min(rows[2].d, rows[3].d);
      for (const [label, vu, d] of [["좌우 변 전단", p.vx, ds], ["위아래 변 전단", p.vy, dl]]) { const pvc = phiVc(d, fck, pv); shear.push({ label, vu, txt: "받침 변 반력 (판 해석)", d, phiVc: pvc, ok: vu <= pvc + 1e-9 }); }
      const ec = SP.ecOf(fck), Dp = ec * t ** 3 / (12 * (1 - PL.NU ** 2)) / 1e6, wSvc = inp.wuDirect !== undefined && inp.wuDirect !== null ? 0 : inp.wd + inp.wl;      // D [kN·m]
      const defl = F.wu > 0 && wSvc > 0 ? p.wMax / F.wu * wSvc / Dp * 1000 : 0, beta = Math.max(lx, ly) / Math.min(lx, ly), freeN = ["t", "b", "l", "r"].filter((k) => E[k].k === "free").length;
      hReq = Math.max(Math.max(lx, ly) * 1000 * (800 + fy / 1.4) / (36000 + 9000 * beta), 90); hTxt = "ln(800 + fy/1.4)/(36000 + 9000β), 네 변이 보로 지지될 때";
      if (defl > 0) add("", "탄성 처짐 (균열 전 단면, 사용하중 Wd + Wl)", `${defl.toFixed(1)} mm`, "참고 값 — 균열 · 장기 처짐은 이보다 큼", true, "", true);
      if (freeN) warn.push("자유인 변이 있습니다. 자유 변 둘레의 보강 철근과 처짐은 따로 확인해 주세요.");
      res = { plate: p, edges: E, sFlex, elastic: defl };
      if (inp.defl && !direct && wSvc > 0) res.defl = plateDefl(inp, p, F.wu, dOf, rows);
    } else {
      const { lx, ly } = inp, m = lx / ly, cs = inp.cs, e = CASE_EDGES[cs], k = coefficients(m, cs), sFlex = Math.min(2 * t, 300);
      if (lx > ly + 1e-9) warn.push("Lx 는 짧은 변, Ly 는 긴 변입니다. Lx ≤ Ly 로 넣어 주세요.");
      if (m < 0.5 - 1e-9) warn.push(`변장비 Ly/Lx = ${(ly / lx).toFixed(2)} > 2.0 — 1방향 슬래브로 검토하세요.`);
      const dir = (name, bars, nCont, cNeg, cDl, cLl, span, sym, innerOf) => {
        const pos = (cDl * F.wdu + cLl * F.wlu) * span * span, neg = nCont > 0 ? cNeg * F.wu * span * span : 0, dis = nCont < 2 ? pos / 3 : 0;
        const top = Math.max(neg, dis);
        rows.push(rowCheck(name, "단부", top, neg >= dis ? `${cNeg.toFixed(4)}·Wu·${sym}²` : "M(중앙)/3 (불연속단)", dOf(bars.e, innerOf && innerOf.e), bars.e, t, sFlex, c));
        rows.push(rowCheck(name, "중앙", pos, `(${cDl.toFixed(4)}·Wdu + ${cLl.toFixed(4)}·Wlu)·${sym}²`, dOf(bars.m, innerOf && innerOf.m), bars.m, t, sFlex, c));
      };
      dir("단변", inp.short, e[2] + e[3], k.caNeg, k.caDl, k.caLl, lx, "Lx", null);            // 단변 방향 철근이 바깥쪽
      dir("장변", inp.long, e[0] + e[1], k.cbNeg, k.cbDl, k.cbLl, ly, "Ly", inp.short);        // 장변 방향 철근은 안쪽
      const ds = Math.min(rows[0].d, rows[1].d), dl = Math.min(rows[2].d, rows[3].d);
      for (const [label, vu, txt, d] of [["단변 방향 전단", k.wa * F.wu * lx / 2, `${k.wa.toFixed(3)}·Wu·Lx/2`, ds], ["장변 방향 전단", k.wb * F.wu * ly / 2, `${k.wb.toFixed(3)}·Wu·Ly/2`, dl]]) {
        const pvc = phiVc(d, fck, pv); shear.push({ label, vu, txt, d, phiVc: pvc, ok: vu <= pvc + 1e-9 });
      }
      const beta = Math.max(lx, ly) / Math.min(lx, ly);
      hReq = Math.max(Math.max(lx, ly) * 1000 * (800 + fy / 1.4) / (36000 + 9000 * beta), 90); hTxt = "ln(800 + fy/1.4)/(36000 + 9000β), 보로 지지 (αfm ≥ 2.0)";
      res = { coef: k, m, edges: e, sFlex };
      if (inp.defl && !direct && inp.wd + inp.wl > 0) {      // 처짐: 연속 변 = 고정, 불연속 변 = 핀으로 판을 해석
        const ek = (on) => ({ k: on ? "fix" : "pin" });
        res.defl = plateDefl(inp, PL.solve({ lx, ly, q: 1, edges: { t: ek(e[0]), b: ek(e[1]), l: ek(e[2]), r: ek(e[3]) } }), 1, dOf, rows);
      }
    }
    for (const r of rows) {
      const sec = `${r.dir} ${r.loc}`;
      if (r.mu > 0) add(sec, "인장철근 변형률 εt", r.epsT.toFixed(4), `${r.epsMin.toFixed(4)} 이상`, r.okEps, "KDS 14 20 20 4.1.2");
      add(sec, "철근량 (최소 철근)", r.as.toFixed(0), `${r.asMin.toFixed(0)} mm²/m 이상`, r.okMin, "KDS 14 20 50 4.6.2");
      add(sec, "간격", `@${r.bar.s}`, `${r.sMax.toFixed(0)} mm 이하`, r.okSp, inp.kind === "1way" ? "KDS 14 20 20 4.2.3 · 14 20 50" : "KDS 14 20 70 (2t, 300)");
      if (!r.okStr && loaded) warn.push(`${sec}: 휨강도 부족 (Mu ${r.mu.toFixed(1)} > φMn ${r.phiMn.toFixed(1)} kN·m/m)`);
    }
    if (res.defl) {
      const D = res.defl, mm = (v) => v.toFixed(1) + " mm"; D.okLive = D.live <= D.aLive + 1e-9; D.okLong = D.long <= D.aLong + 1e-9;
      add("", "처짐: 활하중 순간처짐", mm(D.live), `L/${D.limLive} = ${mm(D.aLive)} 이하`, D.okLive, "KDS 14 20 30 표 4.2-2");
      add("", `처짐: 장기처짐 + 활하중 순간처짐 (ξ ${D.xi.toFixed(1)})`, mm(D.long), `L/${D.limLong} = ${mm(D.aLong)} 이하`, D.okLong, "KDS 14 20 30 표 4.2-2");
      if (!D.okLive) warn.push(`처짐: 활하중 순간처짐 ${mm(D.live)} > L/${D.limLive} = ${mm(D.aLive)}`);
      if (!D.okLong) warn.push(`처짐: 장기처짐 ${mm(D.long)} > L/${D.limLong} = ${mm(D.aLong)}`);
    }
    const hOk = t + 1e-9 >= hReq;
    add("", `처짐: 최소 두께 (${hTxt})`, `${t}`, `${hReq.toFixed(0)} mm 이상 — 얇으면 처짐 계산`, hOk, inp.kind === "1way" ? "KDS 14 20 30 표 4.2-1" : "KDS 14 20 30 4.2.2", true);
    add("", "피복 두께", `${cc}`, "20 mm 이상 (옥내 슬래브, D35 이하)", cc >= 20, "KDS 14 20 50 4.3", true);
    shear.forEach((s) => { if (!s.ok && loaded) warn.push(`${s.label}: Vu ${s.vu.toFixed(1)} > φVc ${s.phiVc.toFixed(1)} kN/m`); });
    const ok = rows.every((r) => r.ok) && shear.every((s) => s.ok) && checks.every((x) => x.st !== "ng") && !warn.some((w) => /Lx 는|변장비|근사해법/.test(w));
    rows.forEach((r) => { if (r.mu <= 1e-9) r.ratio = 0; });
    const maxRatio = Math.max(0, ...rows.map((r) => r.ratio), ...shear.map((s) => s.vu / s.phiVc));
    return Object.assign(res, { kind: inp.kind, F, rows, shear, checks, warn, hReq, hOk, hTxt, sTemp, sCrack, ok, maxRatio });
  }
  return { COEF, CASE_EDGES, CASE_DESC, SUPPORTS, coefficients, section, rhoMin, phiVc, factored, oneWayForces, calc };
})();
if (typeof module !== "undefined") module.exports = SLAB;
