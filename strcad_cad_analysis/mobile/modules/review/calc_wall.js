// StrCAD 부재검토 — RC 벽체 계산 (화면과 무관한 순수 계산)
// PC 프로그램에는 벽체 계산이 없어 앱에서 새로 만든 것. 기준 식 · 값은 KDS 14 20 72 (벽체) · 14 20 22 (전단) 를 보고 넣었으니 고칠 때 같이 확인.
//   면내 축력 + 휨: 벽 길이 방향으로 놓인 수직근을 모두 넣은 변형률 적합 해석 (기둥 계산 COL.Section 을 그대로 씀)
//   면내 전단: Vc = (1/6)√fck·t·d,  Vs = Avh·fy·d/s,  d = 0.8·lw,  Vn ≤ (5/6)√fck·t·d
//   최소 철근비 · 간격: 수직 0.0012(D16 이하 · fy 400 이상) / 0.0015,  수평 0.0020 / 0.0025,  간격 ≤ min(3t, 450)
//     Vu > φVc/2 이면: 수평 ≥ 0.0025 (간격 ≤ lw/5, 3t, 450),  수직 ≥ 0.0025 + 0.5(2.5 − hw/lw)(ρh − 0.0025) (간격 ≤ lw/3, 3t, 450)
//   두께 ≥ max(hw/25, 100),  두께 250 이상이면 2겹 배근
//   특수구조벽: 철근비 0.0025 이상, 경계요소 필요 여부(압축 연단 응력 > 0.2fck) 를 "확인" 으로 알려 줌 — 상세 검토는 하지 않음
//   안 하는 것: 면외 휨 · 세장(좌굴) 검토, 개구부, 경계요소 상세
// 단위: 길이 mm, 힘 kN, 모멘트 kN·m, 강도 MPa
"use strict";
const WALL = (function () {
  const B = typeof BEAM !== "undefined" ? BEAM : require("./calc_beam.js");
  const C = typeof COL !== "undefined" ? COL : require("./calc_col.js");
  const BARS = B.BARS, END_PITCH = 100;      // 단부 보강근 줄 간격 (벽 길이 방향)

  // 수직근 자리 [[x, 개수]] (벽 가운데가 0).  양 끝 단부 보강근(en 개씩)은 curt 개씩 END_PITCH 간격으로, 그 사이를 일반 수직근이 vs 간격으로
  function vertLayout(inp) {
    const { lw, cc, curt } = inp, dv = BARS[inp.vb][0], dh = BARS[inp.hb][0], out = [];
    const de = inp.en > 0 ? BARS[inp.eb][0] : dv, e = cc + dh + Math.max(dv, de) / 2;
    const rows = inp.en > 0 ? Math.ceil(inp.en / curt) : 0;
    for (let j = 0; j < rows; j++) {
      const k = Math.min(curt, inp.en - j * curt), x = lw / 2 - e - j * END_PITCH;
      out.push({ x: -x, n: k, end: true }, { x, n: k, end: true });
    }
    const x0 = lw / 2 - e - (rows ? rows * END_PITCH : 0), nSp = Math.max(Math.floor(2 * x0 / inp.vs + 1e-9), 0);
    if (x0 > 0) for (let i = 0; i <= nSp; i++) out.push({ x: nSp ? -x0 + 2 * x0 * i / nSp : 0, n: curt, end: false });
    return out;
  }

  // inp = {lw, t, hw, cc, fck, fy, phiV, kind:"ord"|"spc", curt(1|2), vb, vs, hb, hs, en, eb, cases:[{pu, mu, vu}]}
  function calc(inp) {
    const { lw, t, hw, cc, fck, fy, curt } = inp, pv = inp.phiV || 0.75, sq = Math.sqrt(fck);
    const [dv, av] = BARS[inp.vb], [dh, ah] = BARS[inp.hb], lay = vertLayout(inp), checks = [], warn = [];
    const add = (sec, name, val, lim, ok, ref, soft) => checks.push({ sec, name, val, lim, st: ok ? "ok" : soft ? "chk" : "ng", ref });
    const yb = curt === 2 ? t / 2 - cc - dh - dv / 2 : 0, bars = [];
    for (const r of lay) { const ab = r.end ? BARS[inp.eb][1] : av; if (r.n === 2) bars.push([r.x, yb, ab], [r.x, -yb, ab]); else bars.push([r.x, 0, ab * r.n]); }
    const sec = C.Section([[-lw / 2, -t / 2], [lw / 2, -t / 2], [lw / 2, t / 2], [-lw / 2, t / 2]], bars, fck, fy, false);
    const d = 0.8 * lw, vc = sq * t * d / 6, avh = curt * ah, vs = avh * fy * d / inp.hs, vnMax = 5 / 6 * sq * t * d;
    const phiVn = pv * Math.min(vc + vs, vnMax) / 1e3, phiVc = pv * vc / 1e3, pmax = sec.phiPmax / 1e3;
    const rhoV = curt * av / (t * inp.vs), rhoH = avh / (t * inp.hs);
    const cases = inp.cases.map((lc, k) => {
      const { pu, mu, vu } = lc, why = [], used = pu !== 0 || mu !== 0 || vu !== 0, pOk = pu <= pmax + 1e-9;
      const r = pOk ? sec.atLoad(0, pu * 1e3) : null, phiMn = r ? Math.abs(r[1]) / 1e6 : 0;
      if (!pOk) why.push(`Pu ${pu.toFixed(0)} > φPn,max ${pmax.toFixed(0)} kN`); else if (!r) why.push("축인장력이 인장강도를 넘습니다");
      const ratioM = r ? (phiMn > 0 ? Math.abs(mu) / phiMn : 99) : 99, ratioV = Math.abs(vu) / phiVn;
      if (r && ratioM > 1 + 1e-6) why.push(`면내 휨: Mu/φMn = ${ratioM.toFixed(3)} > 1.0`);
      if (ratioV > 1 + 1e-6) why.push(`면내 전단: Vu/φVn = ${ratioV.toFixed(3)} > 1.0`);
      const sig = pu * 1e3 / sec.ag + Math.abs(mu) * 1e6 / (t * lw * lw / 6);
      return { no: k + 1, used, pu, mu, vu, phiMn, c: r ? r[2] : 0, phi: r ? r[3] : 0, epsT: r ? r[4] : 0, ratioM: r ? ratioM : 0, pRatio: pu / pmax, ratioV, sig, ok: !why.length, why, worst: Math.max(r ? ratioM : 0, pu / pmax, ratioV) };
    });
    const usedCases = cases.filter((c) => c.used), vuMax = Math.max(0, ...usedCases.map((c) => Math.abs(c.vu)));
    const need = vuMax > phiVc / 2 + 1e-9, small = dv <= 15.9 + 1e-6 && fy >= 400, smallH = dh <= 15.9 + 1e-6 && fy >= 400, spc = inp.kind === "spc";
    const rvMin = need || spc ? Math.max(0.0025, Math.min(0.0025 + 0.5 * (2.5 - hw / lw) * (rhoH - 0.0025), rhoH)) : small ? 0.0012 : 0.0015;
    const rhMin = need || spc ? 0.0025 : smallH ? 0.0020 : 0.0025, sv = need ? Math.min(lw / 3, 3 * t, 450) : Math.min(3 * t, 450), sh = need ? Math.min(lw / 5, 3 * t, 450) : Math.min(3 * t, 450);
    const why2 = need ? " (Vu > φVc/2)" : spc ? " (특수구조벽)" : "";
    add("수직근", "철근비 ρv" + why2, rhoV.toFixed(4), `${rvMin.toFixed(4)} 이상`, rhoV >= rvMin - 1e-9, need ? "KDS 14 20 22 4.9.3" : "KDS 14 20 72 4.2.1");
    add("수직근", "간격", `@${inp.vs}`, `${Math.floor(sv)} mm 이하`, inp.vs <= sv + 1e-9, need ? "KDS 14 20 22 4.9.3" : "KDS 14 20 72 4.2.1");
    add("수평근", "철근비 ρh" + why2, rhoH.toFixed(4), `${rhMin.toFixed(4)} 이상`, rhoH >= rhMin - 1e-9, need ? "KDS 14 20 22 4.9.3" : "KDS 14 20 72 4.2.1");
    add("수평근", "간격", `@${inp.hs}`, `${Math.floor(sh)} mm 이하`, inp.hs <= sh + 1e-9, need ? "KDS 14 20 22 4.9.3" : "KDS 14 20 72 4.2.1");
    if (t >= 250) add("", "배근 겹 수 (두께 250 mm 이상)", `${curt}겹`, "2겹", curt >= 2, "KDS 14 20 72 4.2.1");
    const tMin = Math.max(hw / 25, 100);
    add("", "벽 두께", `${t}`, `${tMin.toFixed(0)} mm 이상 (높이/25, 100)`, t >= tMin - 1e-9, "KDS 14 20 72 4.3", true);
    add("", "전체 수직근비", (sec.ast / sec.ag).toFixed(4), "0.01 넘으면 띠철근으로 둘러싸기", sec.ast / sec.ag <= 0.01 + 1e-9, "KDS 14 20 72 4.2.1", true);
    add("", "피복 두께", `${cc}`, "20 mm 이상 (옥내 벽체, D35 이하)", cc >= 20, "KDS 14 20 50 4.3", true);
    if (spc) {
      const sig = Math.max(0, ...usedCases.map((c) => c.sig));
      add("", "경계요소 (압축 연단 응력)", sig.toFixed(1), `0.2fck = ${(0.2 * fck).toFixed(1)} MPa 이하 — 넘으면 특수경계요소`, sig <= 0.2 * fck + 1e-9, "KDS 14 20 80", true);
      if (curt < 2) add("", "배근 겹 수 (특수구조벽)", `${curt}겹`, "2겹 권장", false, "KDS 14 20 80", true);
    }
    usedCases.forEach((c) => c.why.forEach((w) => warn.push(`LC${c.no}: ${w}`)));
    return { sec, lay, bars, d, vc: vc / 1e3, phiVc, phiVs: pv * Math.min(vs, Math.max(vnMax - vc, 0)) / 1e3, phiVn, vnMax: pv * vnMax / 1e3, pmax, rhoV, rhoH, need, checks, warn, cases,
      gov: usedCases.length ? usedCases.reduce((a, b) => (b.worst > a.worst ? b : a)) : cases[0],
      ok: checks.every((c) => c.st !== "ng") && usedCases.every((c) => c.ok), maxRatio: usedCases.length ? Math.max(...usedCases.map((c) => c.worst)) : 0 };
  }
  return { vertLayout, calc };
})();
if (typeof module !== "undefined") module.exports = WALL;
