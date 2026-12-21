// StrCAD 부재검토 — 철골 보 · 기둥 부재 검토 (화면과 무관한 순수 계산)
// PC 프로그램 basic_design/steel/member_calc.py (calc_member) 를 옮긴 것.  단면표는 steel_data.js (STEEL_DATA)
//   하중저항계수설계법 KDS 41 30 10 : 2022 (KDS 14 31 10, AISC 360 과 같은 체계).  φc = φb = φt = 0.90
//   H형강: 압축 E3 · E4(비틀림) · E7(세장판),  휨 F2 · F3 (강축),  F6 (약축),  전단 G2 (h/tw ≤ 2.24√(E/Fy) 이면 φv = 1.0) · G7
//   각형강관: 압축 E3 · E7,  휨 F7,  전단 G5        원형강관: 압축 E3 · E7,  휨 F8,  전단 G6
//   ㄷ형강: 압축 E3 · E4(휨비틀림) · E7,  휨 F2 · F6,  전단 G2 · G7        ㄱ형강: 압축 E3 (최소축 rv) · E7,  휨 F10,  전단 G4
//   조합력 H1-1: Pr/Pc ≥ 0.2 → Pr/Pc + 8/9(Mrx/Mcx + Mry/Mcy),  < 0.2 → Pr/(2Pc) + (Mrx/Mcx + Mry/Mcy)
//   인장: 항복 φPn = 0.9·Fy·Ag (파단은 접합부 검토에서)
// 단위: 입력 kN · kN·m · m, 내부 N · mm
"use strict";
const STEEL = (function () {
  const DATA = typeof STEEL_DATA !== "undefined" ? STEEL_DATA : require("./steel_data.js");
  const TYPES = { H: "H형강", BOX: "각형강관", PIPE: "원형강관", C: "ㄷ형강", L: "ㄱ형강" };
  // 강종: 판 두께별 Fy (≤16, ≤40, ≤75, ≤100), Fu
  const MATERIALS = { SS275: [[275, 265, 245, 245], 410], SM275: [[275, 265, 255, 245], 410], SM355: [[355, 345, 335, 325], 490], SM420: [[420, 410, 400, 390], 520], SM460: [[460, 450, 430, 420], 570],
    SN275: [[275, 275, 255, 255], 410], SN355: [[355, 355, 335, 335], 490], SHN275: [[275, 275, 275, 275], 410], SHN355: [[355, 355, 355, 355], 490], "SS400 (구, 235)": [[235, 225, 215, 205], 400] };
  const PHI = 0.9, bad = (msg) => { const e = new Error(msg); e.input = true; throw e; };
  const find = (fam, name) => (DATA[fam] || []).find((e) => e.name === name) || null;
  const tmaxOf = (e) => Math.max(e.dims.t1 || 0, e.dims.t2 || 0, e.dims.t || 0);
  function fyOf(mat, tmax) { const [fys, fu] = MATERIALS[mat], k = tmax <= 16 ? 0 : tmax <= 40 ? 1 : tmax <= 75 ? 2 : 3; return { fy: fys[k], fu }; }
  const fcrFlex = (fe, fy, q) => (fe <= 0 ? 0 : q * fy / fe <= 2.25 ? q * Math.pow(0.658, q * fy / fe) * fy : 0.877 * fe);
  function effWidth(b, t, E, f, c1) { if (b / t <= 1.49 * Math.sqrt(E / f)) return b; return Math.max(Math.min(1.92 * t * Math.sqrt(E / f) * (1 - c1 / (b / t) * Math.sqrt(E / f)), b), 0); }
  function qsUnstiff(bt, E, fy, angle) {
    const s = Math.sqrt(E / fy);
    if (angle) return bt <= 0.45 * s ? 1 : bt <= 0.91 * s ? 1.34 - 0.76 * bt / s : 0.53 * E / (fy * bt * bt);
    return bt <= 0.56 * s ? 1 : bt <= 1.03 * s ? 1.415 - 0.74 * bt / s : 0.69 * E / (fy * bt * bt);
  }
  function ltb(E, fy, sx, zx, ry, iy, cw, J, ho, lb, cb, c) {      // F2 횡좌굴
    const mp = fy * zx, lp = 1.76 * ry * Math.sqrt(E / fy), rts = cw > 0 ? Math.sqrt(Math.sqrt(iy * cw) / sx) : ry, jc = J * c / (sx * ho);
    const lr = 1.95 * rts * E / (0.7 * fy) * Math.sqrt(jc + Math.sqrt(jc * jc + 6.76 * (0.7 * fy / E) ** 2));
    let mn, zone, fcr = null;
    if (lb <= lp) { mn = mp; zone = "Lb ≤ Lp : 소성"; }
    else if (lb <= lr) { mn = Math.min(cb * (mp - (mp - 0.7 * fy * sx) * (lb - lp) / (lr - lp)), mp); zone = "Lp < Lb ≤ Lr : 비탄성 횡좌굴"; }
    else { fcr = cb * Math.PI ** 2 * E / (lb / rts) ** 2 * Math.sqrt(1 + 0.078 * jc * (lb / rts) ** 2); mn = Math.min(fcr * sx, mp); zone = "Lb > Lr : 탄성 횡좌굴"; }
    return { mp, lp, lr, rts, mn, zone, fcr, jc };
  }
  const flbNon = (mp, my, lam, lp, lr) => mp - (mp - my) * (lam - lp) / (lr - lp);
  function cvOf(htw, E, fy, kv) { const a = 1.10 * Math.sqrt(kv * E / fy); return htw <= a ? 1 : htw <= 1.37 * Math.sqrt(kv * E / fy) ? a / htw : 1.51 * kv * E / (htw * htw * fy); }
  function boxSe(e, E, fy, axis) {      // 각형강관 세장 플랜지 유효단면계수
    const { H, B, t } = e.dims, [h, b] = axis === "x" ? [H, B] : [B, H], bf = b - 3 * t, be = effWidth(bf, t, E, fy, 0.38);
    const I = (axis === "x" ? e.Ix : e.Iy) * 1e4, A = e.A * 100, dA = (bf - be) * t, yf = (h - t) / 2, ybar = -dA * yf / (A - dA), Ie = I - dA * yf * yf - (A - dA) * ybar * ybar;
    return Ie / (h / 2 + Math.abs(ybar));
  }

  // inp = {fam, sec(단면표의 한 줄), mat, E, Lx, Ly, Lb (m), Kx, Ky, Cb, cases:[[Pu(압축 +), Mux, Muy, Vux, Vuy]]}
  function calc(inp) {
    const fam = inp.fam, e = inp.sec; if (!e) bad("단면을 골라 주세요.");
    const E = inp.E || 210000, G = 81000, { fy, fu } = fyOf(inp.mat, tmaxOf(e)), Lx = inp.Lx * 1e3, Ly = inp.Ly * 1e3, Lb = inp.Lb * 1e3, { Kx, Ky, Cb } = inp;
    for (const [nm, v] of [["Lx", Lx], ["Ly", Ly], ["Lb", Lb], ["Kx", Kx], ["Ky", Ky], ["Cb", Cb]]) if (!(v > 0)) bad(`${nm} 은(는) 0 보다 커야 합니다.`);
    const d = e.dims, A = e.A * 100, Ix = e.Ix * 1e4, Iy = e.Iy * 1e4, Sx = e.Zx * 1e3, Sy = e.Zy * 1e3, Zx = e.Zpx * 1e3, Zy = e.Zpy * 1e3, rx = e.rx * 10, ry = e.ry * 10, sq = Math.sqrt(E / fy), notes = [];
    let J = (e.J || 0) * 1e4, Cw = (e.Cw || 0) * 1e6, ho = 0, x0 = 0;
    // 폭두께비: [요소, λ, 휨 λp, 휨 λr, 압축 λr, 비고]
    const wt = [];
    if (fam === "H" || fam === "C") {
      const tw = d.t1, tf = d.t2;
      wt.push(["플랜지 b/t", fam === "H" ? d.B / 2 / tf : d.B / tf, 0.38 * sq, 1.0 * sq, 0.56 * sq, fam === "H" ? "bf/2tf" : "bf/tf"], ["웨브 h/tw", (d.H - 2 * tf - 2 * d.r) / tw, 3.76 * sq, 5.70 * sq, 1.49 * sq, "h = H − 2tf − 2r"]);
      ho = d.H - tf;
      if (fam === "C") { const bp = d.B - tw / 2, hp = d.H - tf; J = (2 * bp * tf ** 3 + hp * tw ** 3) / 3; Cw = tf * bp ** 3 * hp ** 2 / 12 * (3 * bp * tf + 2 * hp * tw) / (6 * bp * tf + hp * tw); x0 = 3 * bp * bp * tf / (6 * bp * tf + hp * tw) + (e.Cy * 10 - tw / 2); }
    } else if (fam === "BOX") wt.push(["플랜지 b/t", (d.B - 3 * d.t) / d.t, 1.12 * sq, 1.40 * sq, 1.40 * sq, "b = B − 3t"], ["웨브 h/t", (d.H - 3 * d.t) / d.t, 2.42 * sq, 5.70 * sq, 1.40 * sq, "h = H − 3t"]);
    else if (fam === "PIPE") wt.push(["D/t", d.D / d.t, 0.07 * E / fy, 0.31 * E / fy, 0.11 * E / fy, ""]);
    else if (fam === "L") wt.push(["다리 b/t", Math.max(d.A, d.B) / d.t, 0.54 * sq, 0.91 * sq, 0.45 * sq, "긴 다리"]);
    else bad("이 단면 종류는 검토할 수 없습니다.");

    // 압축
    const comp = {}; let q = 1;
    if (fam === "H" || fam === "C") { const hw = d.H - 2 * d.t2 - 2 * d.r, be = effWidth(hw, d.t1, E, fy, 0.34); q = qsUnstiff(wt[0][1], E, fy) * (A - (hw - be) * d.t1) / A; }
    else if (fam === "BOX") { let lost = 0; for (const w of [d.B - 3 * d.t, d.H - 3 * d.t]) lost += 2 * (w - effWidth(w, d.t, E, fy, 0.38)) * d.t; q = (A - lost) / A; }
    else if (fam === "PIPE") { const dt = d.D / d.t; q = dt <= 0.11 * E / fy ? 1 : Math.min(0.038 * E / (fy * dt) + 2 / 3, 1); }
    else q = qsUnstiff(wt[0][1], E, fy, true);
    const klx = Kx * Lx / rx, kly = Ky * Ly / ry, fex = Math.PI ** 2 * E / klx ** 2, fey = Math.PI ** 2 * E / kly ** 2;
    let modes = [["x축 휨좌굴", klx, fex], ["y축 휨좌굴", kly, fey]];
    if (fam === "H" && Cw > 0) modes.push(["비틀림좌굴", null, (Math.PI ** 2 * E * Cw / Lb ** 2 + G * J) / (Ix + Iy)]);
    if (fam === "C") {
      const ro2 = x0 * x0 + (Ix + Iy) / A, Hh = 1 - x0 * x0 / ro2, fez = (Math.PI ** 2 * E * Cw / Lb ** 2 + G * J) / (A * ro2);
      modes = [["x축 휨비틀림좌굴", klx, (fex + fez) / (2 * Hh) * (1 - Math.sqrt(1 - 4 * fex * fez * Hh / (fex + fez) ** 2))], ["y축 휨좌굴", kly, fey]];
    }
    if (fam === "L") { const rv = e.rv * 10, kl = Math.max(Kx * Lx, Ky * Ly) / rv; modes = [["최소축(v) 휨좌굴", kl, Math.PI ** 2 * E / kl ** 2]]; }
    const gov = modes.reduce((a, b) => (b[2] < a[2] ? b : a)), fcr = fcrFlex(gov[2], fy, q), pn = fcr * A;
    Object.assign(comp, { q, modes, gov, fcr, pn, phiPn: PHI * pn, klMax: Math.max(...modes.map((m) => m[1] || 0)) });
    const tens = { pn: fy * A, phiPn: PHI * fy * A };

    // 휨
    const mx = {}, my = {}, minOf = (c) => Math.min(...c.map((x) => x[1]));
    if (fam === "H" || fam === "C") {
      const bt = wt[0][1], lpf = wt[0][2], lrf = wt[0][3], c = fam === "H" ? 1 : ho / 2 * Math.sqrt(Iy / Cw), lt = ltb(E, fy, Sx, Zx, ry, Iy, Cw, J, ho, Lb, Cb, c);
      Object.assign(mx, lt, { c }); const cands = [["소성 · 횡좌굴", lt.mn]];
      if (bt > lpf) cands.push(["플랜지 국부좌굴", bt <= lrf ? flbNon(lt.mp, 0.7 * fy * Sx, bt, lpf, lrf) : 0.9 * E * Math.min(Math.max(4 / Math.sqrt(wt[1][1]), 0.35), 0.76) * Sx / bt ** 2]);
      if (wt[1][1] > wt[1][2]) { cands.push(["웨브 비조밀 (FySx 로 제한)", fy * Sx]); notes.push("웨브가 비조밀이라 강축 휨강도를 Fy·Sx 로 제한했습니다 (안전 쪽)."); }
      mx.cands = cands; mx.mn = minOf(cands);
      const mpy = Math.min(fy * Zy, 1.6 * fy * Sy), cy = [["소성", mpy]];
      if (bt > lpf) cy.push(["플랜지 국부좌굴", bt <= lrf ? flbNon(mpy, 0.7 * fy * Sy, bt, lpf, lrf) : 0.69 * E / bt ** 2 * Sy]);
      Object.assign(my, { mp: mpy, cands: cy, mn: minOf(cy) });
    } else if (fam === "BOX") {
      const t = d.t;
      for (const [ax, M, Zp, Se] of [["x", mx, Zx, Sx], ["y", my, Zy, Sy]]) {
        const [hh, bb] = ax === "x" ? [d.H, d.B] : [d.B, d.H], lf = (bb - 3 * t) / t, lw = (hh - 3 * t) / t, mp = fy * Zp, cands = [["소성", mp]];
        if (lf > 1.12 * sq) cands.push(["플랜지 국부좌굴", lf <= 1.40 * sq ? Math.min(mp - (mp - fy * Se) * (3.57 * lf / sq - 4.0), mp) : fy * boxSe(e, E, fy, ax)]);
        if (lw > 2.42 * sq) cands.push(["웨브 국부좌굴", Math.min(mp - (mp - fy * Se) * (0.305 * lw / sq - 0.738), mp)]);
        Object.assign(M, { mp, cands, mn: minOf(cands) });
      }
      notes.push("각형강관은 닫힌 단면이라 횡좌굴 검토를 하지 않습니다.");
    } else if (fam === "PIPE") {
      const dt = d.D / d.t, mp = fy * Zx, cands = dt <= 0.07 * E / fy ? [["소성 (조밀)", mp]] : dt <= 0.31 * E / fy ? [["국부좌굴 (비조밀)", (0.021 * E / dt + fy) * Sx]] : [["국부좌굴 (세장)", 0.33 * E / dt * Sx]];
      const mn = Math.min(minOf(cands), mp); Object.assign(mx, { mp, cands, mn }); Object.assign(my, { mp, cands, mn });
    } else {
      const bt = wt[0][1], b = Math.max(d.A, d.B), t = d.t;
      for (const [M, S_] of [[mx, Sx], [my, Sy]]) {
        const myld = fy * S_, cands = [["항복 1.5My", 1.5 * myld]], me = 0.66 * E * b ** 4 * t * Cb / Lb ** 2 * (Math.sqrt(1 + 0.78 * (Lb * t / b ** 2) ** 2) - 1), my8 = 0.8 * myld;
        cands.push(["횡좌굴", me <= my8 ? (0.92 - 0.17 * me / my8) * me : Math.min((1.92 - 1.17 * Math.sqrt(my8 / me)) * my8, 1.5 * my8)]);
        if (bt > 0.54 * sq) cands.push(["다리 국부좌굴", bt <= 0.91 * sq ? fy * S_ * (2.43 - 1.72 * bt / sq) : 0.71 * E / bt ** 2 * S_]);
        Object.assign(M, { mp: 1.5 * myld, me, cands, mn: minOf(cands) });
      }
      notes.push("ㄱ형강 휨은 기하축 · 등변 ㄱ형강 식입니다 (부등변은 근사).");
    }
    for (const M of [mx, my]) M.gov = M.cands.reduce((a, b) => (b[1] < a[1] ? b : a))[0];

    // 전단
    const sh = {}, mk = (aw, cv, phi, lam, lab) => ({ aw, cv, phi, vn: 0.6 * fy * aw * cv, lam, lab });
    if (fam === "H" || fam === "C") {
      const tw = d.t1, tf = d.t2, htw = wt[1][1], rolled = fam === "H" && htw <= 2.24 * sq, bf = fam === "H" ? d.B / 2 : d.B;
      sh.y = mk(d.H * tw, rolled ? 1 : cvOf(htw, E, fy, 5), rolled ? 1 : 0.9, htw, "Aw = H·tw"); sh.x = mk(2 * d.B * tf, cvOf(bf / tf, E, fy, 1.2), 0.9, bf / tf, "Aw = 2·bf·tf");
    } else if (fam === "BOX") { for (const [ax, hh] of [["y", d.H], ["x", d.B]]) { const h_ = hh - 3 * d.t; sh[ax] = mk(2 * h_ * d.t, cvOf(h_ / d.t, E, fy, 5), 0.9, h_ / d.t, "Aw = 2·h·t"); } }
    else if (fam === "PIPE") {
      const lv = Math.max(Lx / 2, 1), fcrV = Math.min(Math.max(1.60 * E / (Math.sqrt(lv / d.D) * (d.D / d.t) ** 1.25), 0.78 * E / (d.D / d.t) ** 1.5), 0.6 * fy);
      sh.y = sh.x = { aw: A / 2, cv: null, phi: 0.9, vn: fcrV * A / 2, fcr: fcrV, lam: d.D / d.t, lab: "Vn = Fcr·Ag/2 (Lv = Lx/2)" };
    } else for (const [ax, b_] of [["y", d.A], ["x", d.B]]) sh[ax] = mk(b_ * d.t, cvOf(b_ / d.t, E, fy, 1.2), 0.9, b_ / d.t, "Aw = b·t");
    sh.y.phiVn = sh.y.phi * sh.y.vn; sh.x.phiVn = sh.x.phi * sh.x.vn;
    const phiMnx = PHI * mx.mn, phiMny = PHI * my.mn;

    // 하중조합
    const cases = inp.cases.map(([pu, mux, muy, vux, vuy], k) => {
      const why = [], tension = pu < 0, pc = tension ? tens.phiPn : comp.phiPn, pr = Math.abs(pu) * 1e3, rxx = phiMnx > 0 ? Math.abs(mux) * 1e6 / phiMnx : 99, ryy = phiMny > 0 ? Math.abs(muy) * 1e6 / phiMny : 99, pR = pc > 0 ? pr / pc : 99;
      const ratio = pR >= 0.2 ? pR + 8 / 9 * (rxx + ryy) : pR / 2 + (rxx + ryy), eq = pR >= 0.2 ? "H1-1a" : "H1-1b", vyR = sh.y.phiVn > 0 ? Math.abs(vuy) * 1e3 / sh.y.phiVn : 99, vxR = sh.x.phiVn > 0 ? Math.abs(vux) * 1e3 / sh.x.phiVn : 99;
      if (ratio > 1 + 1e-6) why.push(`조합력 비 ${ratio.toFixed(3)} > 1.0`);
      if (vyR > 1 + 1e-6) why.push(`전단 Vuy 비 ${vyR.toFixed(3)} > 1.0`);
      if (vxR > 1 + 1e-6) why.push(`전단 Vux 비 ${vxR.toFixed(3)} > 1.0`);
      if (!tension && pu > 0 && comp.klMax > 200) why.push(`세장비 KL/r = ${comp.klMax.toFixed(0)} > 200`);
      return { no: k + 1, pu, mux, muy, vux, vuy, tension, pc, pR, rx: rxx, ry: ryy, ratio, eq, vyR, vxR, ok: !why.length, why };
    });
    const ok = cases.every((c) => c.ok), maxRatio = Math.max(0, ...cases.map((c) => Math.max(c.ratio, c.vyR, c.vxR)));
    return { fam, sec: e, fy, fu, E, A, wt, comp, tens, mx, my, sh, phiMnx, phiMny, cases, notes, ok, maxRatio, checks: [], warn: cases.flatMap((c) => c.why.map((w) => `LC${c.no}: ${w}`)) };
  }
  return { DATA, TYPES, MATERIALS, find, fyOf, tmaxOf, calc };
})();
if (typeof module !== "undefined") module.exports = STEEL;
