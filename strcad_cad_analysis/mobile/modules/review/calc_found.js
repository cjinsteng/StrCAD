// StrCAD 부재검토 — RC 독립기초 계산 (화면과 무관한 순수 계산).  형식 ftype: "soil" 지내력기초 (calc) / "pile" 파일기초 (calcPile)
// PC 프로그램에는 기초 계산이 없어 앱에서 새로 만든 것. 기준 식 · 값은 KDS 14 20 70 (기초판) · 14 20 22 (전단) 를 보고 넣었으니 고칠 때 같이 확인.
//   지내력: 사용하중 P (+ 기초 자중) 과 모멘트 M 으로 접지압 q = P/A ± 6M/(L·B²) ≤ 허용지내력.  편심 e > B/6 이면 일부만 닿는 삼각형 분포
//   계수하중 접지압(자중 빼고) 으로: 1방향 전단(기둥 면에서 d 떨어진 곳), 2방향(뚫림) 전단(기둥 면에서 d/2), 휨(기둥 면)
//   1방향 전단: φVc = φ·(1/6)·√fck·b·d
//   뚫림 전단 (KDS 14 20 22 4.11): Vc = vc·b0·d,  vc = ks·kbo·fte·cotψ·(cu/d)
//     ks = (300/d)^0.25 ≤ 1.1,  kbo = 4/√(αs·b0/d) ≤ 1.25 (αs = 1.0 내부 기둥),  fte = 0.2√fck,  fcc = (2/3)fck
//     cotψ = √(fte(fte + fcc))/fte,  cu = d[25√(ρ/fck) − 300(ρ/fck)],  ρ ≤ 0.03    ← 식 · 값은 기준과 맞는지 확인 필요 (PUNCH 함수)
//   휨: 단철근 직사각형 (슬래브 계산 SLAB.section),  최소 철근 = 수축 · 온도 철근비,  간격 ≤ min(3h, 450)
//   안 하는 것: 기둥 밑면 지압, 철근 정착 길이, 뚫림 전단의 불균형 모멘트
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
  // ── 파일(말뚝) 기초 ──  PC 프로그램에 없어 앱에서 새로 만든 것 (값 확인 필요)
  //   말뚝 배치는 개수 np 로 정함 (pileLayout): 1 · 2(가로) · 3(삼각) · 4 · 5(네 귀 + 가운데) · 6(3×2) · 7(육각 + 가운데) · 8(3-2-3) · 9(3×3), 그보다 많으면 격자.  간격 spx · spy, 기초 가운데에 맞춤. 기초판은 강체로 봄
  //   파일 종류별 기본값 PILE_TYPES: 지름, 간격(× 지름), 말뚝 중심 ~ 기초 가장자리(× 지름).  기성 말뚝 2.5D · 1.25D, 현장타설 2.5D · 1.0D — 설계기준 · 현장 조건에 맞게 확인
  //   말뚝 반력 R = P/n ± M·x/Σx²  (사용하중 + 자중 → 허용지지력 ra 와 비교,  계수하중 → 전단 · 휨)
  //   위험단면에 걸친 말뚝 (KDS 14 20 70): 중심이 단면 밖으로 dp/2 이상 = 전부, 안으로 dp/2 이상 = 0, 그 사이는 직선 보간
  //   1방향 전단: 기둥 면에서 d,  뚫림 전단: 기둥 면에서 d/2 (PUNCH),  말뚝 하나의 뚫림: 말뚝 면에서 d/2 (원 둘레, 모서리면 가장자리까지)
  //   휨: 기둥 면 밖 말뚝 반력 × 거리.   유효깊이 d = h − 피복 − 철근 (피복에 말뚝 머리 묻힘을 넣어서 입력)
  const PILE_TYPES = { phc: { name: "PHC 파일", dp: 500, sf: 2.5, ef: 1.25 }, steel: { name: "강관 파일", dp: 508, sf: 2.5, ef: 1.25 }, cip: { name: "현장타설 말뚝", dp: 1000, sf: 2.5, ef: 1.0 },
    micro: { name: "마이크로 파일", dp: 200, sf: 3.0, ef: 1.5 }, etc: { name: "기타", dp: 400, sf: 2.5, ef: 1.25 } };
  // 말뚝 좌표 [{x, y}] (기초 가운데가 0, mm)
  function pileLayout(n, sx, sy) {
    const q = Math.sqrt(3) / 2, P = (a) => a.map(([x, y]) => ({ x: x * sx, y: y * sy }));
    switch (n) {
      case 1: return P([[0, 0]]);
      case 2: return P([[-0.5, 0], [0.5, 0]]);
      case 3: return P([[-0.5, -q / 3], [0.5, -q / 3], [0, 2 * q / 3]]);
      case 5: return P([[-Math.SQRT1_2, -Math.SQRT1_2], [Math.SQRT1_2, -Math.SQRT1_2], [0, 0], [-Math.SQRT1_2, Math.SQRT1_2], [Math.SQRT1_2, Math.SQRT1_2]]);
      case 7: return P([[-0.5, -q], [0.5, -q], [-1, 0], [0, 0], [1, 0], [-0.5, q], [0.5, q]]);
      case 8: return P([[-1, -q], [0, -q], [1, -q], [-0.5, 0], [0.5, 0], [-1, q], [0, q], [1, q]]);
    }
    const cols = Math.ceil(Math.sqrt(n)), rows = Math.ceil(n / cols), out = [];
    for (let j = 0; j < rows; j++) { const k = j === rows - 1 ? n - cols * (rows - 1) : cols; for (let i = 0; i < k; i++) out.push({ x: (i - (k - 1) / 2) * sx, y: (j - (rows - 1) / 2) * sy }); }
    return out;
  }
  // 말뚝에 맞춘 기초 크기 (50 mm 올림): 말뚝 바깥 중심 + 가장자리 거리 ef × 지름
  function fitSize(n, sx, sy, dp, ef) {
    const pl = pileLayout(n, sx, sy), up = (v) => Math.ceil(v / 50 - 1e-9) * 50;
    return { B: up(2 * Math.max(...pl.map((p) => Math.abs(p.x))) + 2 * ef * dp), L: up(2 * Math.max(...pl.map((p) => Math.abs(p.y))) + 2 * ef * dp) };
  }
  function calcPile(inp) {
    const { B, L, h, cc, cx, cy, fck, fy, dp, spx, spy } = inp, np = Math.max(1, Math.min(Math.round(inp.np || 4), 36)), sfac = inp.psf || 2.5, efac = inp.pef || 1.25, pf = inp.phiF, pv = inp.phiV, sq = Math.sqrt(fck), checks = [], warn = [];
    const add = (sec, name, val, lim, ok, ref, soft) => checks.push({ sec, name, val, lim, st: ok ? "ok" : soft ? "chk" : "ng", ref });
    const A = B * L / 1e6, [dbx, abx] = BARS[inp.xb], [dby, aby] = BARS[inp.yb], dx = h - cc - dbx / 2, dy = h - cc - dbx - dby / 2, d = (dx + dy) / 2;
    if (dy <= 50) { const e = new Error("두께에 비해 피복이 너무 큽니다 (유효깊이 부족)."); e.input = true; throw e; }
    const piles = pileLayout(np, spx, spy);
    const n = piles.length, sx2 = piles.reduce((s, p) => s + p.x * p.x, 0);
    const W = inp.self ? GAMMA_C * A * h / 1000 : 0, P = inp.ps + W, ms = Math.abs(inp.ms), mu = Math.abs(inp.mu);
    for (const p of piles) { p.rs = P / n + (sx2 > 0 ? ms * 1000 * p.x / sx2 : 0); p.ru = inp.pu / n + (sx2 > 0 ? mu * 1000 * p.x / sx2 : 0); }
    if (sx2 <= 0 && (ms > 0 || mu > 0)) warn.push("말뚝이 가로로 1줄이라 모멘트를 받을 수 없습니다. 말뚝 수를 늘려 주세요.");
    const rmax = Math.max(...piles.map((p) => p.rs)), rmin = Math.min(...piles.map((p) => p.rs)), ruMax = Math.max(...piles.map((p) => p.ru)), ruMin = Math.min(...piles.map((p) => p.ru));
    const bearing = { W, P, e: P > 0 ? ms / P : 0, full: rmin >= -1e-9, qmax: rmax, qmin: rmin, qa: inp.ra, ratio: inp.ra > 0 ? rmax / inp.ra : 0, ok: rmax <= inp.ra + 1e-9 };
    const frac = (dist) => Math.min(Math.max(dist / dp + 0.5, 0), 1), xf = cx / 2, yf = cy / 2, flex = [], shear = [];
    const fx = (name, m, as, dd, b, bar, sp) => {
      const s = S.section(as, dd, fck, fy, pf, b), lim = Bm.strainLimits(fy), asMin = S.rhoMin(fy) * b * h, sMax = Math.min(3 * h, 450);
      const r = { name, mu: m, as, d: dd, b, bar, sp, phiMn: s.phiMn, phi: s.phi, epsT: s.epsT, ratio: m > 0 ? m / s.phiMn : 0, asMin, sMax };
      r.ok = s.phiMn + 1e-9 >= m && s.epsT >= lim[2] - 1e-9 && as >= asMin - 1e-6 && sp <= sMax + 1e-9;
      add(name, "철근량 (최소 철근)", as.toFixed(0), `${asMin.toFixed(0)} mm² 이상`, as >= asMin - 1e-6, "KDS 14 20 50 4.6.2");
      add(name, "간격", `@${sp}`, `${sMax} mm 이하 (3h, 450)`, sp <= sMax + 1e-9, "KDS 14 20 70");
      if (m > 0) add(name, "인장철근 변형률 εt", s.epsT.toFixed(4), `${lim[2].toFixed(4)} 이상`, s.epsT >= lim[2] - 1e-9, "KDS 14 20 20 4.1.2");
      flex.push(r);
    };
    const pos = (v) => Math.max(v, 0), sum = (f) => piles.reduce((s, p) => s + f(p), 0);
    // 모멘트가 큰 쪽(+x) 과 y 양쪽 중 큰 값
    fx("X 방향", sum((p) => pos(p.ru) * pos(p.x - xf)) / 1000, abx * L / inp.xs, dx, L, inp.xb, inp.xs);
    fx("Y 방향", Math.max(sum((p) => pos(p.ru) * pos(p.y - yf)), sum((p) => pos(p.ru) * pos(-p.y - yf))) / 1000, aby * B / inp.ys, dy, B, inp.yb, inp.ys);
    const one = (name, vu, b, dd) => { const pvc = pv * sq * b * dd / 6 / 1000; shear.push({ name, vu, d: dd, phiVc: pvc, ratio: pvc > 0 ? vu / pvc : 0, ok: vu <= pvc + 1e-9 }); };
    one("1방향 전단 X", sum((p) => pos(p.ru) * frac(p.x - (xf + dx))), L, dx);
    one("1방향 전단 Y", Math.max(sum((p) => pos(p.ru) * frac(p.y - (yf + dy))), sum((p) => pos(p.ru) * frac(-p.y - (yf + dy)))), B, dy);
    const b1 = cx + d, b2 = cy + d, inside = b1 < B && b2 < L, b0 = 2 * (b1 + b2), rho = (abx * L / inp.xs / (L * dx) + aby * B / inp.ys / (B * dy)) / 2, pn = PUNCH(fck, d, b0, rho, 1.0);
    const vuP = inside ? sum((p) => pos(p.ru) * frac(Math.max(Math.abs(p.x) - b1 / 2, Math.abs(p.y) - b2 / 2))) : 0, phiVcP = pv * pn.vc * b0 * d / 1000;
    const punch = Object.assign(pn, { name: "뚫림 전단 (기둥)", vu: vuP, d, b0, rho, phiVc: phiVcP, old: pv * sq * b0 * d / 3 / 1000, ratio: phiVcP > 0 ? vuP / phiVcP : 0, ok: vuP <= phiVcP + 1e-9, inside });
    // 말뚝 하나의 뚫림 (가장 큰 반력을 받는 모서리 말뚝)
    const ex = B / 2 - Math.max(...piles.map((p) => Math.abs(p.x))), ey = L / 2 - Math.max(...piles.map((p) => Math.abs(p.y)));
    let smin = Infinity; for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) smin = Math.min(smin, Math.hypot(piles[i].x - piles[j].x, piles[i].y - piles[j].y));
    const bFull = Math.PI * (dp + d), bCor = Math.PI * (dp + d) / 4 + ex + ey, corner = bCor < bFull, b0p = Math.min(bFull, bCor);
    const pp = PUNCH(fck, d, b0p, rho, corner ? 2.0 : 1.0), phiVcPile = pv * pp.vc * b0p * d / 1000;
    const pilePunch = Object.assign(pp, { name: "뚫림 전단 (말뚝)", vu: pos(ruMax), d, b0: b0p, corner, phiVc: phiVcPile, ratio: phiVcPile > 0 ? pos(ruMax) / phiVcPile : 0, ok: pos(ruMax) <= phiVcPile + 1e-9 });
    if (n > 1) add("", "말뚝 중심 간격 (가장 좁은 곳)", smin.toFixed(0), `${sfac} × 지름 = ${(sfac * dp).toFixed(0)} mm 이상`, smin >= sfac * dp - 1e-6, "KDS 11 50 15", true);
    add("", "말뚝 중심에서 기초 가장자리", `${Math.min(ex, ey).toFixed(0)}`, `${efac} × 지름 = ${(efac * dp).toFixed(0)} mm 이상`, Math.min(ex, ey) >= efac * dp - 1e-6, "", Math.min(ex, ey) >= dp / 2);
    add("", "말뚝 위 기초판 깊이", `${(h - cc - dbx - dby).toFixed(0)}`, "300 mm 이상", h - cc - dbx - dby >= 300, "KDS 14 20 70 4.2.3", true);
    if (inp.ps > 0) add("", "가장 작은 말뚝 반력", rmin.toFixed(0), "0 kN 이상 (뽑히는 말뚝 없음)", rmin >= -1e-9, "", true);
    const svc = inp.ps > 0, ult = inp.pu > 0;
    if (svc && !bearing.ok) warn.push(`말뚝 지지력 부족: 반력 ${rmax.toFixed(0)} > 허용 ${inp.ra} kN`);
    if (ult) {
      flex.forEach((f) => { if (f.mu > f.phiMn + 1e-9) warn.push(`${f.name} 휨강도 부족 (Mu ${f.mu.toFixed(0)} > φMn ${f.phiMn.toFixed(0)} kN·m)`); });
      shear.concat([punch, pilePunch]).forEach((s) => { if (!s.ok) warn.push(`${s.name}: Vu ${s.vu.toFixed(0)} > φVc ${s.phiVc.toFixed(0)} kN — 두께를 키워야 합니다`); });
    }
    const ok = (!svc || bearing.ok) && flex.every((f) => f.ok) && shear.every((s) => s.ok) && punch.ok && pilePunch.ok && checks.every((c) => c.st !== "ng");
    const maxRatio = Math.max(svc ? bearing.ratio : 0, ...flex.map((f) => f.ratio), ...shear.map((s) => s.ratio), punch.ratio, pilePunch.ratio);
    return { pile: true, A, dx, dy, d, bearing, piles, n, ruMax, ruMin, quMax: ruMax, quMin: ruMin, flex, shear, punch, pilePunch, checks, warn, ok, maxRatio, smin, ex, ey };
  }
  return { PUNCH, calc: (inp) => (inp.ftype === "pile" ? calcPile(inp) : calc(inp)), calcPile, pileLayout, fitSize, PILE_TYPES };
})();
if (typeof module !== "undefined") module.exports = FOUND;
