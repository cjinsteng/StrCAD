// StrCAD 부재검토 — RC 보 보강 검토 (하부 휨 보강 + 측면 전단 보강) 계산
// PC 프로그램에 없는 기능이라 앱에서 새로 만든 것 — 식 · 값 확인 필요.  FRP 는 ACI 440.2R-17 의 방법을 따르고, 콘크리트 · 철근은 KDS 14 20 값을 씀.
//   휨 보강재 (보 밑면에 붙임): "cfs" 탄소섬유시트 · "cfp" 탄소섬유판 · "plate" 강판 · "none" 없음
//     설계 강도 ffu = CE·ffu*,  εfu = ffu/Ef.   부착 파괴 변형률 εfd = 0.41·√(fck/(n·Ef·tf)) ≤ 0.9·εfu   (강판은 항복 뒤 fy 로 일정, 부착 한계 없음 — 앵커 볼트 정착 전제)
//     보강할 때 이미 있는 변형률 εbi = M0·(df − kd)/(Icr·Ec)   (M0 = 보강할 때 실려 있는 모멘트)
//     변형률 적합 + 힘의 평형으로 중립축 c 를 찾음.  콘크리트가 먼저 부서지면 KDS 응력블록, 보강재가 먼저 한계에 닿으면 포물선 응력블록(α1, β1)
//     Mn = As·fs·(d − β1c/2) + ψf·Af·ffe·(df − β1c/2),  ψf = 0.85.   φ 는 철근 변형률로 (KDS)
//     보강 한계: 보강재가 없어져도 φMn(보강 전) ≥ 1.1·MD + 0.75·ML  (넣었을 때만 검토)
//   전단 보강재 (측면): "u" U자 감기 · "side" 양면 붙임 · "wrap" 완전 감기 · "plate" 강판 양면 · "none"
//     Vf = Afv·ffe·dfv/sf,  Afv = 2·n·tf·wf.   εfe: 완전 감기 0.004 ≤ 0.75εfu,  U · 양면 κv·εfu ≤ 0.004
//     κv = k1·k2·Le/(11900·εfu) ≤ 0.75,  Le = 23300/(n·tf·Ef)^0.58,  k1 = (fck/27)^(2/3),  k2 = (dfv − Le)/dfv (U) · (dfv − 2Le)/dfv (양면)
//     φVn = φv·(Vc + Vs + ψf·Vf),  ψf = 0.95 (완전 감기) · 0.85 (그 밖),   Vs + Vf ≤ (2/3)·√fck·b·d
// 단위: mm, MPa, kN, kN·m
"use strict";
const BSTR = (function () {
  const B = typeof BEAM !== "undefined" ? BEAM : require("./calc_beam.js");
  const SP = typeof SPAN !== "undefined" ? SPAN : require("./calc_span.js");
  const BARS = B.BARS, ES = 200000;
  // 휨 강도. o = {b, d, as, fck, fy, phiF, f: null | {af, ef, df, lim(한계 변형률), ebi, psi}}
  function flex(o) {
    const { b, d, as, fck, fy } = o, [eta, b1k, ecu] = B.stressBlock(fck), f = o.f, ec0 = 1.7 * fck / SP.ecOf(fck);
    const state = (c) => {
      let epsC = ecu, epsF = 0, mode = "콘크리트 압축 파괴";
      if (f) { epsF = ecu * (f.df - c) / c - f.ebi; if (epsF > f.lim) { epsF = f.lim; epsC = (f.lim + f.ebi) * c / (f.df - c); mode = f.limName; } }
      let a1 = 0.85 * eta, bb = b1k;
      if (epsC < ecu - 1e-12) { bb = (4 * ec0 - epsC) / (6 * ec0 - 2 * epsC); a1 = (3 * ec0 * epsC - epsC * epsC) / (3 * bb * ec0 * ec0); }
      const epsS = epsC * (d - c) / c, fs = Math.min(ES * epsS, fy), ff = f ? Math.min(f.ef * epsF, f.fmax || 1e9) : 0, C = a1 * fck * bb * c * b, T = as * fs + (f ? f.af * ff : 0);
      return { c, epsC, epsF, epsS, fs, ff, a1, b1: bb, C, T, mode };
    };
    let lo = 1, hi = (f ? f.df : d) - 1;
    for (let i = 0; i < 80; i++) { const mid = (lo + hi) / 2, s = state(mid); if (s.C > s.T) hi = mid; else lo = mid; }
    const s = state((lo + hi) / 2), arm = (x) => x - s.b1 * s.c / 2, mn = (as * s.fs * arm(d) + (f ? f.psi * f.af * s.ff * arm(f.df) : 0)) / 1e6, phi = B.phiOf(s.epsS, fy, o.phiF);
    return Object.assign(s, { mn, phi, phiMn: phi * mn, yield: s.epsS >= fy / ES - 1e-9 });
  }
  // inp = {b, h, cc, fck, fy, fys, phiF, phiV, bn, bb(하부근), vb, vl, vs(스터럽),
  //   ft(휨 보강 종류), fw 폭, ftk 두께(1겹), fn 겹수, fE 탄성계수, fFu 인장강도(강판은 항복강도), fCE 환경계수,
  //   st(전단 보강 종류), sw 띠 폭, ss 띠 간격(= 폭이면 전면), stk 두께, sn 겹수, sE, sFu, sCE,  mu, vu, m0, mlim}
  function calc(inp) {
    const { b, h, cc, fck, fy } = inp, [db, ab] = BARS[inp.bb], ds = BARS[inp.vb][0], d = h - cc - ds - db / 2, as = inp.bn * ab, warn = [], checks = [];
    const add = (name, val, lim, ok, ref, soft) => checks.push({ sec: "", name, val, lim, st: ok ? "ok" : soft ? "chk" : "ng", ref });
    if (!(d > 50)) { const e = new Error("단면 춤에 비해 피복이 너무 큽니다."); e.input = true; throw e; }
    const base = flex({ b, d, as, fck, fy, phiF: inp.phiF });
    // 휨 보강
    let F = null, after = base;
    if (inp.ft !== "none" && inp.fw > 0 && inp.ftk > 0) {
      const plate = inp.ft === "plate", n = plate ? 1 : Math.max(inp.fn, 1), tf = inp.ftk, af = n * tf * Math.min(inp.fw, b), ef = plate ? 205000 : inp.fE, ffu = plate ? inp.fFu : inp.fCE * inp.fFu, efu = ffu / ef;
      const efd = plate ? efu : Math.min(0.41 * Math.sqrt(fck / (n * ef * tf)), 0.9 * efu), df = h + (plate ? tf / 2 : 0);
      const ec = SP.ecOf(fck), nr = ES / ec, kd = (-nr * as + Math.sqrt((nr * as) ** 2 + 2 * b * nr * as * d)) / b, icr = b * kd ** 3 / 3 + nr * as * (d - kd) ** 2, ebi = inp.m0 > 0 ? inp.m0 * 1e6 * (df - kd) / (icr * ec) : 0;
      F = { plate, n, tf, af, ef, ffu, efu, efd, df, ebi, kd, icr, psi: plate ? 1.0 : 0.85 };
      after = flex({ b, d, as, fck, fy, phiF: inp.phiF, f: { af, ef, df, lim: plate ? 0.015 : efd, fmax: plate ? ffu : 0, ebi, psi: F.psi, limName: plate ? "강판 변형률 한계 (0.015)" : efd < 0.9 * efu - 1e-12 ? "보강재 부착 파괴" : "보강재 파단" } });
      if (inp.fw > b) warn.push(`휨 보강재 폭 ${inp.fw} mm 가 보 폭 ${b} mm 보다 넓어 보 폭만큼만 계산했습니다.`);
      if (!plate) add("보강재 변형률 εfe", after.epsF.toFixed(5), `부착 한계 εfd ${efd.toFixed(5)} 이하`, after.epsF <= efd + 1e-9, "ACI 440.2R 10.1");
      add("철근 항복 여부 (연성)", after.epsS.toFixed(4), `εy ${(fy / ES).toFixed(4)} 이상`, after.yield, "KDS 14 20 20 4.1.2", true);
      add("보강으로 늘어난 휨강도", `${((after.phiMn / base.phiMn - 1) * 100).toFixed(0)} %`, "보통 40 ~ 60 % 이내로 계획", after.phiMn / base.phiMn <= 1.6, "", true);
      if (inp.mlim > 0) add("보강 한계 (보강재가 없어져도 버티는지)", `φMn(전) ${base.phiMn.toFixed(0)}`, `1.1MD + 0.75ML = ${inp.mlim} kN·m 이상`, base.phiMn >= inp.mlim - 1e-9, "ACI 440.2R 9.2");
      else add("보강 한계 (보강재가 없어져도 버티는지)", `φMn(전) ${base.phiMn.toFixed(0)}`, "1.1MD + 0.75ML 이상 — 값을 넣으면 검토", true, "ACI 440.2R 9.2", true);
    }
    // 전단
    const sq = Math.sqrt(fck), vc = sq * b * d / 6 / 1000, vs = inp.vl * BARS[inp.vb][1] * inp.fys * d / inp.vs / 1000;
    let V = null, vf = 0, psiV = 0.85;
    if (inp.st !== "none" && inp.sw > 0 && inp.stk > 0 && inp.ss > 0) {
      const plate = inp.st === "plate", n = plate ? 1 : Math.max(inp.sn, 1), tf = inp.stk, ef = plate ? 205000 : inp.sE, ffu = plate ? inp.sFu : inp.sCE * inp.sFu, efu = ffu / ef, dfv = d, sf = Math.max(inp.ss, inp.sw), afv = 2 * n * tf * inp.sw;
      let efe, le = 0, kv = 0;
      if (plate) efe = efu;
      else if (inp.st === "wrap") { efe = Math.min(0.004, 0.75 * efu); psiV = 0.95; }
      else { le = 23300 / Math.pow(n * tf * ef, 0.58); const k1 = Math.pow(fck / 27, 2 / 3), k2 = Math.max((dfv - (inp.st === "u" ? 1 : 2) * le) / dfv, 0); kv = Math.min(k1 * k2 * le / (11900 * efu), 0.75); efe = Math.min(kv * efu, 0.004); }
      vf = afv * efe * ef * dfv / sf / 1000;
      V = { plate, n, tf, ef, ffu, efu, efe, le, kv, dfv, sf, afv, vf };
      const smax = d / 4 + inp.sw;
      if (sf > inp.sw + 1e-9) add("전단 보강 띠 간격", `${sf}`, `d/4 + 띠 폭 = ${smax.toFixed(0)} mm 이하`, sf <= smax + 1e-9, "ACI 440.2R 11.4");
    }
    const vsf = vs + psiV * vf, vlim = 2 / 3 * sq * b * d / 1000, phiVn0 = inp.phiV * (vc + vs), phiVn = inp.phiV * (vc + Math.min(vsf, vlim));
    if (V) add("철근 + 보강재 전단 Vs + Vf", vsf.toFixed(0), `(2/3)√fck·b·d = ${vlim.toFixed(0)} kN 이하`, vsf <= vlim + 1e-9, "ACI 440.2R 11.4 · KDS 14 20 22 4.3.4");
    const rM = inp.mu > 0 ? inp.mu / after.phiMn : 0, rV = inp.vu > 0 ? inp.vu / phiVn : 0, rM0 = inp.mu > 0 ? inp.mu / base.phiMn : 0, rV0 = inp.vu > 0 ? inp.vu / phiVn0 : 0;
    if (rM > 1 + 1e-9) warn.push(`휨강도 부족: Mu ${inp.mu} > φMn ${after.phiMn.toFixed(0)} kN·m`);
    if (rV > 1 + 1e-9) warn.push(`전단강도 부족: Vu ${inp.vu} > φVn ${phiVn.toFixed(0)} kN`);
    if (F && !F.plate) warn.push("탄소섬유 보강: 끝 정착(U자 띠 등), 사용하중 응력, 내화 · 환경 조건은 따로 확인해 주세요.");
    if (F && F.plate) warn.push("강판 보강: 앵커 볼트와 에폭시 주입으로 강판이 보와 같이 움직인다고 본 값입니다. 볼트 정착 · 강판 끝 박리는 따로 확인해 주세요.");
    const ok = rM <= 1 + 1e-9 && rV <= 1 + 1e-9 && checks.every((c) => c.st !== "ng");
    return { d, as, base, after, F, V, vc, vs, vf, psiV, vlim, phiVn0, phiVn, rM, rV, rM0, rV0, checks, warn, ok, maxRatio: Math.max(rM, rV) };
  }
  return { flex, calc };
})();
if (typeof module !== "undefined") module.exports = BSTR;
