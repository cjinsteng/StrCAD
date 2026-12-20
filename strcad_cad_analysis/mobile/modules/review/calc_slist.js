// StrCAD 부재검토 — RC 슬래브 리스트 (두께 · 철근 · 간격별 설계휨강도 φMn 일람표) 계산
// PC 프로그램 basic_design/rc/slab_table.py (RC Slab — Table) 를 옮긴 것. 다른 점: 철근 강도 fy 를 하나만 씀 (PC 는 D13 이하 · D16 이상 따로).
//   배근 5줄: 사용 철근을 가운데 두고 한 단계 아래 · 위 철근과 섞어 씀  (D13 → D10, D10+D13, D13, D13+D16, D16)
//   유효깊이: 주방향(바깥층) d = T − Cc − db/2,  부방향(안쪽층) d = T − Cc − db,max − db/2   (섞어 쓴 줄은 단면적 가중 도심)
//   φMn: 슬래브 계산과 같은 단면 해석 (SLAB.section).  εt 가 최소 허용변형률보다 작으면 "---" (쓸 수 없는 배근)
//   최소철근 간격: 수축 · 온도 철근비를 만족하는 가장 넓은 간격 (≤ 5t, 450)       φVc = φv·(1/6)·√fck·b·d (사용 철근, 주방향 d)
//   표시(flags): "sp" 간격 > min(2t, 300),  "min" 철근량 < 수축 · 온도 철근,  "phi" 변화구간 단면(φ < φf),  "crack" 간격 > 균열제어 간격(주방향)
// 단위: mm, MPa, kN·m/m, kN/m
"use strict";
const SLIST = (function () {
  const B = typeof BEAM !== "undefined" ? BEAM : require("./calc_beam.js");
  const S = typeof SLAB !== "undefined" ? SLAB : require("./calc_slab.js");
  const BARS = B.BARS, ORDER = ["D10", "D13", "D16", "D19", "D22"];
  function combos(bar) { const i = Math.max(ORDER.indexOf(bar), 0), k = Math.max(0, Math.min(i - 1, ORDER.length - 3)), [a, b, c] = ORDER.slice(k, k + 3); return [[a], [a, b], [b], [b, c], [c]]; }
  const area = (cb) => cb.reduce((s, b) => s + BARS[b][1], 0) / cb.length;
  const dbMax = (cb) => Math.max(...cb.map((b) => BARS[b][0]));
  const half = (cb) => cb.reduce((s, b) => s + BARS[b][1] * BARS[b][0] / 2, 0) / cb.reduce((s, b) => s + BARS[b][1], 0);
  const effDepth = (t, cc, cb, minor) => t - cc - half(cb) - (minor ? dbMax(cb) : 0);

  function cell(t, cc, cb, s, minor, inp, lim) {
    const d = effDepth(t, cc, cb, minor), as = area(cb) / s * 1000, el = B.strainLimits(inp.fy);
    if (d <= 0) return { txt: "---", na: true, flags: [], as, d };
    const sec = S.section(as, d, inp.fck, inp.fy, inp.phiF);
    if (sec.epsT < el[2]) return { txt: "---", na: true, flags: [], as, d, epsT: sec.epsT };
    const flags = [];
    if (sec.phi < inp.phiF - 1e-6) flags.push("phi");
    if (s > lim.sCrit + 1e-9) flags.push("sp");
    if (as < S.rhoMin(inp.fy) * 1000 * t - 1e-9) flags.push("min");
    if (!minor && s > lim.sCrack + 1e-9) flags.push("crack");
    return { txt: sec.phiMn.toFixed(1) + (flags.includes("phi") ? "*" : ""), na: false, flags, as, d, phiMn: sec.phiMn, phi: sec.phi, epsT: sec.epsT };
  }
  // inp = {fck, fy, cc, bar, thks:[…], sps:[…], phiF, phiV, kcr}
  function calc(inp) {
    const thks = inp.thks.filter((v) => v > 0), sps = inp.sps.filter((v) => v > 0), rows = combos(inp.bar), sel = rows.findIndex((r) => r.length === 1 && r[0] === inp.bar);
    const bad = (msg) => { const e = new Error(msg); e.input = true; throw e; };
    if (!thks.length) bad("슬래브 두께를 1개 이상 넣어 주세요.");
    if (!sps.length) bad("철근 간격을 1개 이상 넣어 주세요.");
    const fs = 2 / 3 * inp.fy, blocks = thks.map((t) => {
      if (t - inp.cc - 2 * Math.max(...rows.map(dbMax)) <= 10) bad(`두께 ${t} mm 에 비해 피복이 너무 큽니다 (유효깊이 부족).`);
      const lim = { sCrit: Math.min(2 * t, 300), sCrack: Math.min(375 * inp.kcr / fs - 2.5 * inp.cc, 300 * inp.kcr / fs) }, asMin = S.rhoMin(inp.fy) * 1000 * t;
      const blk = { t, lim, asMin, dMajor: rows.map((c) => effDepth(t, inp.cc, c, false)), dMinor: rows.map((c) => effDepth(t, inp.cc, c, true)),
        minratio: rows.map((c) => B.floor10(Math.min(area(c) / asMin * 1000, Math.min(5 * t, 450)))),
        major: rows.map((c) => sps.map((s) => cell(t, inp.cc, c, s, false, inp, lim))), minor: rows.map((c) => sps.map((s) => cell(t, inp.cc, c, s, true, inp, lim))) };
      blk.dV = blk.dMajor[sel]; blk.phiVc = S.phiVc(blk.dV, inp.fck, inp.phiV);
      return blk;
    });
    // 필요 Mu 가 있으면: 만족하는 칸 수, 가장 큰 φMn
    const mu = inp.mu || 0, all = blocks.flatMap((b) => b.major.concat(b.minor).flat()).filter((c) => !c.na), best = Math.max(0, ...all.map((c) => c.phiMn));
    const nOk = mu > 0 ? all.filter((c) => c.phiMn + 1e-9 >= mu).length : 0;
    return { rows, labels: rows.map((r) => r.join("+")), sel, thks, sps, blocks, mu, nOk, best, ok: mu <= 0 || nOk > 0, maxRatio: mu > 0 && best > 0 ? mu / best : 0, checks: [], warn: [] };
  }
  return { combos, effDepth, calc };
})();
if (typeof module !== "undefined") module.exports = SLIST;
