// StrCAD 부재검토 — 한 경간 부재(보 · 1방향 슬래브)의 끝 조건별 모멘트 · 전단 · 처짐 (화면과 무관한 순수 계산)
// PC 프로그램에는 없는 기능이라 앱에서 새로 만든 것 (처짐 식은 PC slab_calc.py 의 deflection_one_way 와 같은 방식).
//   끝 조건 end = {k: "fix" 고정 | "part" 고정률 | "pin" 핀 | "free" 자유, r: 고정률 0 ~ 1}
//   고정률 γ (0 = 핀, 1 = 완전 고정) — 반강접 보의 고정도 계수.  등분포하중 w 일 때 끝 모멘트:
//     M1 = wL²/12 · 3γ1(2 − γ2)/(4 − γ1γ2),   M2 = wL²/12 · 3γ2(2 − γ1)/(4 − γ1γ2)
//     (γ1 = γ2 = 1 → wL²/12,  γ1 = 1 · γ2 = 0 → wL²/8,  γ = 0 → 0)
//   한쪽이 자유 = 캔틸레버: 반대쪽은 완전 고정으로 봄.  M = wL²/2, V = wL
//   처짐 (KDS 14 20 30 4.2.1): Ie = (Mcr/Ma)³Ig + [1 − (Mcr/Ma)³]Icr ≤ Ig,  Ec = 8500·∛(fck + Δf),  fr = 0.63√fck
//     Δ = 5L²/(48·Ec·Ie)·[Mm − 0.1(M1 + M2)]  (Mm = 경간 가운데 모멘트),  캔틸레버 Δ = M·L²/(4·Ec·Ie)
//     연속 끝이 있으면 Ie 평균: 양쪽 0.70·중앙 + 0.15·(끝1 + 끝2),  한쪽 0.85·중앙 + 0.15·끝
//     장기: λΔ = ξ/(1 + 50ρ′),  ξ = 2.0 (5년 이상).  지속하중 = 고정 + 활하중의 50 %
// 단위: w kN/m (슬래브는 kN/m² × 폭 1 m), L m, 모멘트 kN·m, 전단 kN, 단면 mm, 처짐 mm
"use strict";
const SPAN = (function () {
  const ES = 200000;
  const KINDS = { fix: "고정", part: "고정률", pin: "핀", free: "자유" };
  const gam = (e) => (e.k === "fix" ? 1 : e.k === "part" ? Math.min(Math.max(+e.r || 0, 0), 1) : 0);
  const endText = (e) => (e.k === "part" ? `고정률 ${gam(e).toFixed(2)}` : KINDS[e.k]);
  const bad = (msg) => { const e = new Error(msg); e.input = true; throw e; };

  // 등분포하중 w 의 끝 모멘트(크기) · 전단 · 최대 정모멘트.  반환 {cant, M1, M2, Mmid, Mpos, xm, V1, V2, c1, c2}  (c = M/(wL²) 계수)
  function forces(w, L, e1, e2) {
    const f1 = e1.k === "free", f2 = e2.k === "free";
    if (f1 && f2) bad("양쪽 끝이 모두 자유이면 받칠 곳이 없습니다. 한쪽은 고정으로 해 주세요.");
    if (f1 || f2) { const M = w * L * L / 2; return { cant: true, fixedEnd: f1 ? 2 : 1, M1: f1 ? 0 : M, M2: f2 ? 0 : M, Mmid: 0, Mpos: 0, xm: 0, V1: f1 ? 0 : w * L, V2: f2 ? 0 : w * L, c1: f1 ? 0 : 0.5, c2: f2 ? 0 : 0.5, cp: 0 }; }
    const g1 = gam(e1), g2 = gam(e2), den = 4 - g1 * g2, c1 = 3 * g1 * (2 - g2) / den / 12, c2 = 3 * g2 * (2 - g1) / den / 12;
    const M1 = c1 * w * L * L, M2 = c2 * w * L * L, V1 = w * L / 2 + (M1 - M2) / L, V2 = w * L - V1, xm = w > 0 ? V1 / w : L / 2;
    const Mpos = Math.max(V1 * xm - w * xm * xm / 2 - M1, 0), Mmid = w * L * L / 8 - (M1 + M2) / 2;
    return { cant: false, M1, M2, Mmid, Mpos, xm, V1, V2, c1, c2, cp: w > 0 ? Mpos / (w * L * L) : 0 };
  }
  const xiOf = (months) => { const P = [[0, 0], [3, 1], [6, 1.2], [12, 1.4], [60, 2]], m = Math.max(0, Math.min(months, 60)); for (let i = 0; i < 4; i++) if (m <= P[i + 1][0]) return P[i][1] + (P[i + 1][1] - P[i][1]) * (m - P[i][0]) / (P[i + 1][0] - P[i][0]); return 2; };
  const ecOf = (fck) => 8500 * Math.cbrt(fck + (fck <= 40 ? 4 : fck >= 60 ? 6 : 4 + (fck - 40) / 10));
  // 균열 단면 2차모멘트. as 인장철근 (깊이 d), asc 압축철근 (깊이 dc), n = Es/Ec
  function iCracked(b, as, d, n, asc, dc) {
    if (as <= 0) return 0;
    const A = b / 2, Bq = n * as + (n - 1) * (asc || 0), C = -(n * as * d + (n - 1) * (asc || 0) * (dc || 0)), c = (-Bq + Math.sqrt(Bq * Bq - 4 * A * C)) / (2 * A);
    return b * c ** 3 / 3 + n * as * (d - c) ** 2 + (n - 1) * (asc || 0) * (c - (dc || 0)) ** 2;
  }
  const iEff = (mcr, ma, ig, icr) => (ma <= mcr || ma <= 0 ? ig : Math.min((mcr / ma) ** 3 * ig + (1 - (mcr / ma) ** 3) * icr, ig));

  // 처짐 검토.  o = {b, h, fck, L(m), e1, e2, wd, wl (사용하중 kN/m), icr:{mid, e1, e2} mm⁴, rhoC 압축철근비, months, susLive,
  //   mom: (w) → {cant, fixedEnd, M1, M2, Mmid, Mpos} 를 주면 끝 조건 대신 그 모멘트를 씀 (슬래브 계수법),  limLive · limLong: 허용 처짐 L/값 (기본 360 · 240)}
  function deflect(o) {
    const L = o.L * 1000, ec = ecOf(o.fck), n = ES / ec, ig = o.b * o.h ** 3 / 12, fr = 0.63 * Math.sqrt(o.fck), mcr = fr * ig / (o.h / 2) / 1e6;
    const sus = o.susLive === undefined ? 0.5 : o.susLive, xi = xiOf(o.months || 60), lam = xi / (1 + 50 * (o.rhoC || 0));
    const one = (w) => {
      const f = o.mom ? o.mom(w) : forces(w, o.L, o.e1, o.e2);
      if (f.cant) { const M = Math.max(f.M1, f.M2), ie = iEff(mcr, M, ig, f.fixedEnd === 1 ? o.icr.e1 : o.icr.e2); return { f, ie, d: M * 1e6 * L * L / (4 * ec * ie) }; }
      const im = iEff(mcr, Math.max(f.Mmid, f.Mpos), ig, o.icr.mid), i1 = iEff(mcr, f.M1, ig, o.icr.e1), i2 = iEff(mcr, f.M2, ig, o.icr.e2), c1 = f.M1 > 1e-9, c2 = f.M2 > 1e-9;
      const ie = c1 && c2 ? 0.7 * im + 0.15 * (i1 + i2) : c1 ? 0.85 * im + 0.15 * i1 : c2 ? 0.85 * im + 0.15 * i2 : im;
      return { f, ie, d: 5 * L * L / (48 * ec * ie) * Math.max(f.Mmid - 0.1 * (f.M1 + f.M2), 0) * 1e6 };
    };
    const D = one(o.wd), DL = one(o.wd + o.wl), S = one(o.wd + sus * o.wl), live = DL.d - D.d, long = lam * S.d + live;
    return { ec, n, ig, fr, mcr, xi, lam, sus, D, DL, S, dD: D.d, dDL: DL.d, dS: S.d, live, long, L, limLive: o.limLive || 360, limLong: o.limLong || 240, aLive: L / (o.limLive || 360), aLong: L / (o.limLong || 240), aLong2: L / 480 };
  }
  return { ES, KINDS, gam, endText, forces, xiOf, ecOf, iCracked, iEff, deflect };
})();
if (typeof module !== "undefined") module.exports = SPAN;
