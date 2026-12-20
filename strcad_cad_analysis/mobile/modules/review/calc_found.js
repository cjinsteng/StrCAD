// StrCAD 부재검토 — RC 독립기초 계산 (화면과 무관한 순수 계산)
// PC 프로그램에는 기초 계산이 없어 앱에서 새로 만든 것. 기준 식 · 값은 KDS 14 20 70 (기초판) · 14 20 22 (전단) 를 보고 넣었으니 고칠 때 같이 확인.
//   지내력: 사용하중 P (+ 기초 자중) 과 모멘트 M 으로 접지압 q = P/A ± 6M/(L·B²) ≤ 허용지내력.  편심 e > B/6 이면 일부만 닿는 삼각형 분포
//   계수하중 접지압(자중 빼고) 으로: 1방향 전단(기둥 면에서 d 떨어진 곳), 2방향(뚫림) 전단(기둥 면에서 d/2), 휨(기둥 면)
//   1방향 전단: φVc = φ·(1/6)·√fck·b·d
//   뚫림 전단 (KDS 14 20 22 4.11): Vc = vc·b0·d,  vc = ks·kbo·fte·cotψ·(cu/d)
//     ks = (300/d)^0.25 ≤ 1.1,  kbo = 4/√(αs·b0/d) ≤ 1.25 (αs = 1.0 내부 기둥),  fte = 0.2√fck,  fcc = (2/3)fck
//     cotψ = √(fte(fte + fcc))/fte,  cu = d[25√(ρ/fck) − 300(ρ/fck)],  ρ ≤ 0.03    ← 식 · 값은 기준과 맞는지 확인 필요 (PUNCH 함수)
//   휨: 단철근 직사각형 (슬래브 계산 SLAB.section),  최소 철근 = 수축 · 온도 철근비,  간격 ≤ min(3h, 450)
//   안 하는 것: 기둥 밑면 지압, 철근 정착 길이, 뚫림 전단의 불균형 모멘트, 말뚝 기초
// 방향: B = X 방향 길이, L = Y 방향 길이. 모멘트는 X 방향으로 작용(접지압이 X 방향으로 변함). X 방향 철근이 아래층.
// 단위: 길이 mm, 힘 kN, 모멘트 kN·m, 접지압 kN/m², 강도 MPa
"use strict";
const FOUND = (function () {
  const Bm = typeof BEAM !== "undefined" ? BEAM : require("./calc_beam.js");
  const S = typeof SLAB !== "undefined" ? SLAB : require("./calc_slab.js");
  const BARS = Bm.BARS, GAMMA_C = 24;         // 콘크리트 단위중량 kN/m³

  // 뚫림 전단 응력 강도 vc [MPa]. d mm, b0 mm, rho 평균 휨철근비, alphaS 기둥 위치 계수
  function PUNCH(fck, d, b0, rho, alphaS) {
    const ks = Math.min(Math.pow(300 / d, 0.25), 1.1), kbo = Math.min(4 / Math.sqrt(alphaS * b0 / d), 1.25), fte = 0.2 * Math.sqrt(fck), fcc = 2 / 3 * fck;
    const cot = Math.sqrt(fte * (fte + fcc)) / fte, r = Math.min(rho, 0.03) / fck, cuD = 25 * Math.sqrt(r) - 300 * r;
    return { ks, kbo, fte, cot, cuD, vc: ks * kbo * fte * cot * cuD };
  }

  // inp = {B, L, h, cc, cx, cy, fck, fy, phiF, phiV, xb, xs, yb, ys, qa, self(자중 포함), ps, ms, pu, mu}
  function calc(inp) {
    const { B, L, h, cc, cx, cy, fck, fy } = inp, pf = inp.phiF, pv = inp.phiV, sq = Math.sqrt(fck), checks = [], warn = [];
    const add = (sec, name, val, lim, ok, ref, soft) => checks.push({ sec, name, val, lim, st: ok ? "ok" : soft ? "chk" : "ng", ref });
    const Bm_ = B / 1000, Lm = L / 1000, A = Bm_ * Lm, [dbx, abx] = BARS[inp.xb], [dby, aby] = BARS[inp.yb];
    const dx = h - cc - dbx / 2, dy = h - cc - dbx - dby / 2, d = (dx + dy) / 2;
    // 지내력 (사용하중)
    const W = inp.self ? GAMMA_C * A * h / 1000 : 0, P = inp.ps + W, e = P > 0 ? Math.abs(inp.ms) / P : 0, full = e <= Bm_ / 6 + 1e-12;
    const qmax = P <= 0 ? 0 : full ? P / A * (1 + 6 * e / Bm_) : e < Bm_ / 2 ? 2 * P / (3 * Lm * (Bm_ / 2 - e)) : Infinity;
    const qmin = P <= 0 ? 0 : full ? P / A * (1 - 6 * e / Bm_) : 0;
    const bearing = { W, P, e, full, qmax, qmin, qa: inp.qa, ratio: inp.qa > 0 ? qmax / inp.qa : 0, ok: qmax <= inp.qa + 1e-9 };
    // 계수하중 접지압 q(x) = q0 + k·x  (x: 기초 가운데에서 X 방향 [m], 큰 쪽이 +)
    const q0 = inp.pu / A, k = 12 * Math.abs(inp.mu) / (Lm * Bm_ ** 3), qu = (x) => q0 + k * x;
    const integ = (a, b) => q0 * (b - a) + k * (b * b - a * a) / 2;                      // ∫ q dx
    const mom = (a, b) => q0 * (b - a) ** 2 / 2 + k * ((b ** 3 - a ** 3) / 3 - a * (b * b - a * a) / 2);   // ∫ q·(x − a) dx
    if (qu(-Bm_ / 2) < -1e-9) warn.push("계수하중에서 기초 한쪽이 들립니다 (접지압 < 0). 편심이 큽니다.");
    const xf = cx / 2000, yf = cy / 2000, flex = [], shear = [];
    // 휨 (기둥 면)
    const fx = (name, mu, as, dd, b, bar, sp) => {
      const s = S.section(as, dd, fck, fy, pf, b), lim = Bm.strainLimits(fy), asMin = S.rhoMin(fy) * b * h, sMax = Math.min(3 * h, 450);
      const r = { name, mu, as, d: dd, b, bar, sp, phiMn: s.phiMn, phi: s.phi, epsT: s.epsT, ratio: mu > 0 ? mu / s.phiMn : 0, asMin, sMax };
      r.ok = s.phiMn + 1e-9 >= mu && s.epsT >= lim[2] - 1e-9 && as >= asMin - 1e-6 && sp <= sMax + 1e-9;
      add(name, "철근량 (최소 철근)", as.toFixed(0), `${asMin.toFixed(0)} mm² 이상`, as >= asMin - 1e-6, "KDS 14 20 50 4.6.2");
      add(name, "간격", `@${sp}`, `${sMax} mm 이하 (3h, 450)`, sp <= sMax + 1e-9, "KDS 14 20 70");
      if (mu > 0) add(name, "인장철근 변형률 εt", s.epsT.toFixed(4), `${lim[2].toFixed(4)} 이상`, s.epsT >= lim[2] - 1e-9, "KDS 14 20 20 4.1.2");
      flex.push(r);
    };
    fx("X 방향", Lm * mom(xf, Bm_ / 2), abx * L / inp.xs, dx, L, inp.xb, inp.xs);
    fx("Y 방향", q0 * Bm_ * Math.max(Lm / 2 - yf, 0) ** 2 / 2, aby * B / inp.ys, dy, B, inp.yb, inp.ys);
    // 1방향 전단 (기둥 면에서 d)
    const one = (name, vu, b, dd) => { const pvc = pv * sq * b * dd / 6 / 1000; shear.push({ name, vu, d: dd, phiVc: pvc, ratio: pvc > 0 ? vu / pvc : 0, ok: vu <= pvc + 1e-9 }); };
    const xc = xf + dx / 1000, yc = yf + dy / 1000;
    one("1방향 전단 X", xc < Bm_ / 2 ? Lm * integ(xc, Bm_ / 2) : 0, L, dx);
    one("1방향 전단 Y", yc < Lm / 2 ? q0 * Bm_ * (Lm / 2 - yc) : 0, B, dy);
    // 뚫림 전단 (기둥 면에서 d/2)
    const b1 = cx + d, b2 = cy + d, inside = b1 < B && b2 < L, b0 = 2 * (b1 + b2);
    const rho = (abx * L / inp.xs / (L * dx) + aby * B / inp.ys / (B * dy)) / 2, pn = PUNCH(fck, d, b0, rho, 1.0);
    const vuP = inside ? Math.max(inp.pu - q0 * b1 * b2 / 1e6, 0) : 0, phiVcP = pv * pn.vc * b0 * d / 1000, old = pv * sq * b0 * d / 3 / 1000;
    const punch = Object.assign(pn, { name: "뚫림 전단", vu: vuP, d, b0, rho, phiVc: phiVcP, old, ratio: phiVcP > 0 ? vuP / phiVcP : 0, ok: vuP <= phiVcP + 1e-9, inside });
    add("", "피복 두께", `${cc}`, "80 mm 이상 (흙에 접해 치는 콘크리트)", cc >= 80, "KDS 14 20 50 4.3", true);
    add("", "철근 위 기초판 깊이", `${(h - cc - dbx - dby).toFixed(0)}`, "150 mm 이상", h - cc - dbx - dby >= 150, "KDS 14 20 70 4.2.3", true);
    if (inp.ps > 0 || inp.ms > 0) add("", "편심 e = M / P", `${(e * 1000).toFixed(0)}`, `B/6 = ${(B / 6).toFixed(0)} mm 이하 (넘으면 일부만 닿음)`, full, "KDS 14 20 70", true);
    const svc = inp.ps > 0, ult = inp.pu > 0;
    if (svc && !bearing.ok) warn.push(`지내력 부족: 접지압 ${qmax.toFixed(0)} > 허용 ${inp.qa} kN/m²`);
    if (ult) {
      flex.forEach((f) => { if (f.mu > f.phiMn + 1e-9) warn.push(`${f.name} 휨강도 부족 (Mu ${f.mu.toFixed(0)} > φMn ${f.phiMn.toFixed(0)} kN·m)`); });
      shear.concat([punch]).forEach((s) => { if (!s.ok) warn.push(`${s.name}: Vu ${s.vu.toFixed(0)} > φVc ${s.phiVc.toFixed(0)} kN — 두께를 키워야 합니다`); });
    }
    const ok = (!svc || bearing.ok) && flex.every((f) => f.ok) && shear.every((s) => s.ok) && punch.ok && checks.every((c) => c.st !== "ng");
    const maxRatio = Math.max(svc ? bearing.ratio : 0, ...flex.map((f) => f.ratio), ...shear.map((s) => s.ratio), punch.ratio);
    return { A, dx, dy, d, bearing, q0, quMax: qu(Bm_ / 2), quMin: qu(-Bm_ / 2), flex, shear, punch, checks, warn, ok, maxRatio };
  }
  return { PUNCH, calc };
})();
if (typeof module !== "undefined") module.exports = FOUND;
