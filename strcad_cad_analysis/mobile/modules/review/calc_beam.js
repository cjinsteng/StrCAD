// StrCAD 부재검토 — RC 보 계산 (화면과 무관한 순수 계산)
// PC 프로그램 basic_design/rc/beam_calc.py (RC Beam Lite) 를 그대로 옮긴 것. 식을 고치면 PC 쪽과 같이 고치기.
//   휨: 변형률 적합 복근보 해석 (KDS 14 20 20) · 최소 휨강도 1.2Mcr 또는 4/3Mu · 균열 간격 (4.2.3)
//   전단: KDS 14 20 22 식 (4.2-3) · 최소 전단철근 · 최대 간격
//   아직 안 옮긴 것: 비틀림 (Tu) · 측면철근 · 겹침이음 폭
//   PC 에 없는 것(앱에서 추가): 중간 · 특수 모멘트골조 보의 내진 상세 검토 — seismicCheck() (KDS 14 20 80)
// 단위: 길이 mm, 힘 kN, 모멘트 kN·m, 강도 MPa
"use strict";
const BEAM = (function () {
  const BARS = { D10: [9.53, 71.33], D13: [12.7, 126.7], D16: [15.9, 198.6], D19: [19.1, 286.5],
                 D22: [22.2, 387.1], D25: [25.4, 506.7], D29: [28.6, 642.4], D32: [31.8, 794.2] };   // 호칭: [공칭지름, 공칭단면적]
  const ES = 200000;
  const LABELS = { 1: ["전단면"], 2: ["단부", "중앙"], 3: ["연속단", "중앙", "불연속단"] };

  // KDS 14 20 20 표 4.1-2 등가직사각형 응력블록 계수 [η, β1, εcu]
  function stressBlock(fck) {
    const p = [[40, 1.00, 0.80, 0.0033], [50, 0.97, 0.80, 0.0032], [60, 0.95, 0.76, 0.0031],
               [70, 0.91, 0.74, 0.0030], [80, 0.87, 0.72, 0.0029], [90, 0.84, 0.70, 0.0028]];
    if (fck <= 40) return p[0].slice(1);
    if (fck >= 90) return p[5].slice(1);
    for (let i = 0; i < 5; i++) {
      const a = p[i], b = p[i + 1];
      if (a[0] <= fck && fck <= b[0]) { const r = (fck - a[0]) / (b[0] - a[0]); return [1, 2, 3].map((k) => a[k] + (b[k] - a[k]) * r); }
    }
    return p[5].slice(1);
  }
  // [εy, 인장지배 한계, 휨부재 최소 허용변형률]
  function strainLimits(fy) { const ey = fy / ES; return [ey, fy <= 400 ? 0.005 : 2.5 * ey, fy <= 400 ? 0.004 : 2.0 * ey]; }
  function phiOf(epsT, fy, pf) {
    const [ey, lim] = strainLimits(fy), lo = Math.min(0.65, pf);
    if (epsT >= lim) return pf;
    if (epsT <= ey) return lo;
    return lo + (pf - lo) * (epsT - ey) / (lim - ey);
  }
  const floor10 = (x) => Math.floor(x / 10 + 1e-9) * 10;

  // 철근 층 [{tag:'top1'…, y:상단에서 깊이, a:단면적, n, db}]
  function layersOf(sec, b, h, cc) {
    const ds = BARS[sec.vb][0], out = [];
    for (const [side, n1, n2, bar] of [["top", sec.tn1, sec.tn2, sec.tb], ["bot", sec.bn1, sec.bn2, sec.bb]]) {
      const [d1, a1] = BARS[bar];
      const y1 = cc + ds + d1 / 2, y2 = y1 + d1 / 2 + Math.max(25, d1) + d1 / 2;      // 2단: 순간격 max(25, db)
      for (const [tag, n, y] of [[side + "1", n1, y1], [side + "2", n2, y2]])
        if (n > 0) out.push({ tag, y: side === "top" ? y : h - y, a: n * a1, n, db: d1 });
    }
    return out;
  }

  // 휨 단면 해석. positive = 정모멘트(상부 압축)
  function analyze(layers, b, h, fck, fy, positive, pf) {
    const [eta, beta1, ecu] = stressBlock(fck), fc = 0.85 * eta * fck;
    const lay = layers.map((l) => ({ y: positive ? l.y : h - l.y, a: l.a }));
    const tens = lay.filter((l) => l.y > h / 2);
    if (!tens.length) return null;
    const asT = tens.reduce((s, l) => s + l.a, 0);
    const d = tens.reduce((s, l) => s + l.y * l.a, 0) / asT;
    const dt = Math.max(...tens.map((l) => l.y));
    const forces = (c) => {
      const a = Math.min(beta1 * c, h), cf = fc * a * b, fl = [];
      for (const l of lay) {
        let fs = Math.max(-fy, Math.min(fy, ES * ecu * (c - l.y) / c));
        if (l.y < h / 2) fs = Math.max(fs, 0);          // 압축측 철근은 압축철근으로만
        if (fs > 0 && l.y < a) fs -= fc;                // 철근 자리의 콘크리트 공제
        fl.push({ y: l.y, f: l.a * fs });
      }
      return { cf, a, fl };
    };
    let lo = 1e-3, hi = h * 1.5;
    for (let i = 0; i < 80; i++) {
      const c = (lo + hi) / 2, r = forces(c);
      if (r.cf + r.fl.reduce((s, x) => s + x.f, 0) > 0) hi = c; else lo = c;
    }
    const c = (lo + hi) / 2, { cf, a, fl } = forces(c);
    let mn = -cf * a / 2;
    for (const x of fl) mn += -x.f * x.y;               // 인장(−f)·y − 압축철근·y
    const epsT = ecu * (dt - c) / c, phi = phiOf(epsT, fy, pf);
    const lim = strainLimits(fy);
    return { c, a, epsT, phi, mn: mn / 1e6, phiMn: phi * mn / 1e6, d, dt, asT, epsMin: lim[2], epsLim: lim[1] };
  }

  // 한 단에 n 개를 놓는 데 필요한 폭 (순간격 max(25, db))
  const layerWidth = (n, db) => (n <= 0 ? 0 : n * db + (n - 1) * Math.max(25, db));
  function maxBars(b, cc, vb, bar) {
    const avail = b - 2 * (cc + BARS[vb][0]), db = BARS[bar][0];
    let n = 1;
    while (n < 60 && layerWidth(n + 1, db) <= avail + 1e-6) n++;
    return n;
  }
  function barSpacing(n, db, b, cc, ds) { if (n < 2) return null; return (b - 2 * (cc + ds) - db) / (n - 1); }

  // 단면 하나 검토. com = {b,h,cc,fck,fy,fys,phiF,phiV,kcr, checkWidth}
  function checkSection(sec, label, com) {
    const { b, h, cc, fck, fy, fys } = com, pf = com.phiF, pv = com.phiV, kcr = com.kcr;
    const [ds, av1] = BARS[sec.vb], lay = layersOf(sec, b, h, cc), sqf = Math.sqrt(fck);
    const mcr = 0.63 * sqf * (b * h ** 3 / 12) / (h / 2) / 1e6;
    const res = { label, mcr, warn: [], ok: true, flex: {} };
    res.asTop = (sec.tn1 + sec.tn2) * BARS[sec.tb][1]; res.asBot = (sec.bn1 + sec.bn2) * BARS[sec.bb][1];
    // 한 단 폭 (1단 최대 개수를 직접 정했으면 checkWidth = false 로 건너뜀)
    if (com.checkWidth !== false && !sec.maxN) {
      const avail = b - 2 * (cc + ds);
      for (const [nm, n, bar] of [["상부 1단", sec.tn1, sec.tb], ["하부 1단", sec.bn1, sec.bb], ["상부 2단", sec.tn2, sec.tb], ["하부 2단", sec.bn2, sec.bb]]) {
        const need = layerWidth(n, BARS[bar][0]);
        if (n >= 2 && need > avail + 1e-6) { res.warn.push(`${nm} ${n}-${bar}: 필요 폭 ${need.toFixed(0)} > ${avail.toFixed(0)} mm (한 단 최대 ${maxBars(b, cc, sec.vb, bar)}개)`); res.ok = false; }
      }
    }
    // 휨: neg = Mu(−) 상부 인장, pos = Mu(+) 하부 인장
    const fsCr = 2 / 3 * fy, smax = Math.min(375 * kcr / fsCr - 2.5 * (cc + ds), 300 * kcr / fsCr);
    for (const [key, positive, mu, n1, bar, nm] of [["neg", false, sec.mn, sec.tn1, sec.tb, "상부"], ["pos", true, sec.mp, sec.bn1, sec.bb, "하부"]]) {
      const an = analyze(lay, b, h, fck, fy, positive, pf);
      if (!an) {
        res.flex[key] = null;
        if (mu > 0) { res.warn.push(`${positive ? "Mu(+)" : "Mu(−)"} 가 있는데 ${nm} 인장철근이 없습니다.`); res.ok = false; }
        continue;
      }
      const s = barSpacing(n1, BARS[bar][0], b, cc, ds);
      const f = Object.assign(an, { mu, s, smax, ratio: mu > 0 ? mu / an.phiMn : 0, rho: an.asT / (b * an.d) });
      f.okEps = an.epsT >= an.epsMin - 1e-9;
      f.okStr = an.phiMn + 1e-9 >= mu;
      f.okMin = an.phiMn >= 1.2 * mcr - 1e-9 || an.phiMn >= 4 / 3 * mu - 1e-9;
      f.okCrack = s === null || s <= smax + 1e-9;
      f.ok = mu <= 0 || (f.okEps && f.okStr && f.okMin && f.okCrack);
      if (mu > 0) {
        if (!f.okEps) res.warn.push(`${nm} 철근이 너무 많습니다 (εt ${an.epsT.toFixed(4)} < ${an.epsMin}).`);
        if (!f.okMin) res.warn.push(`${nm} 최소 휨강도 부족 (φMn 이 1.2Mcr ${(1.2 * mcr).toFixed(0)} 과 4/3Mu 보다 작음).`);
        if (!f.okCrack) res.warn.push(`${nm} 철근 간격 ${s.toFixed(0)} > 균열 제한 ${smax.toFixed(0)} mm.`);
        res.ok = res.ok && f.ok;
      }
      res.flex[key] = f;
    }
    // 전단
    const vu = sec.vu, muS = Math.max(sec.mn, sec.mp);
    const gov = sec.mn > 0 || sec.mp > 0 ? (sec.mp > sec.mn ? res.flex.pos : res.flex.neg) : null;
    const g = gov || res.flex.pos || res.flex.neg;
    const d = g ? g.d : h - cc - ds - 10, asT = g ? g.asT : 0;
    const rhoW = asT / (b * d), vdm = muS <= 0 ? 1 : Math.min(vu * d / 1000 / muS, 1);
    const vcMax = 0.29 * sqf * b * d / 1000;
    const vc = Math.min((0.16 * sqf + 17.6 * rhoW * vdm) * b * d / 1000, vcMax), pvc = pv * vc;
    const vsReq = Math.max(vu / pv - vc, 0), lim1 = sqf * b * d / 3 / 1000, lim2 = 2 * sqf * b * d / 3 / 1000;
    const sMax = vsReq <= lim1 ? Math.min(d / 2, 600) : Math.min(d / 4, 300);
    const legs = Math.max(sec.vl | 0, 0), av = legs * av1, needAv = vu > pvc / 2 + 1e-9;
    const reqAll = Math.max(vsReq * 1000 / (fys * d), needAv ? Math.max(0.0625 * sqf, 0.35) * b / fys : 0);
    const sh = { vu, d, vc, phiVc: pvc, vsReq, sMax, legs, av, needAv, ok: true, sReq: null };
    if (vsReq > lim2 + 1e-9) { sh.ok = false; res.warn.push(`Vs ${vsReq.toFixed(0)} > 한계 ${lim2.toFixed(0)} kN. 단면을 키워야 합니다.`); }
    else if (!needAv) sh.sReq = floor10(sMax);
    else if (av <= 0) { sh.ok = false; res.warn.push("전단철근이 필요한데 스터럽 다리 수가 0 입니다."); }
    else {
      const sr = floor10(Math.min(av / reqAll, sMax));
      if (sr >= 50) sh.sReq = sr; else { sh.ok = false; res.warn.push("스터럽 간격이 50 mm 보다 촘촘해야 합니다. 다리 수 · 지름 또는 단면을 키우세요."); }
    }
    sh.sUse = sec.vs > 0 && sh.ok ? sec.vs : sh.sReq;
    sh.sOk = sh.ok && (sec.vs <= 0 || sec.vs <= sh.sReq + 1e-9);
    if (sh.ok && !sh.sOk) res.warn.push(`스터럽 간격 @${sec.vs} > 필요 간격 @${sh.sReq}.`);
    sh.vsProv = sh.sUse ? av * fys * d / sh.sUse / 1000 : 0;
    sh.phiVn = sh.sUse ? pv * (vc + sh.vsProv) : pvc;
    sh.ratio = sh.phiVn > 0 ? vu / sh.phiVn : 0;
    sh.avs = sh.sUse ? av / sh.sUse * 1000 : 0;       // 전단철근량 Av/s [mm²/m]
    res.shear = sh;
    res.ok = res.ok && sh.ok && sh.sOk;
    res.ratioM = Math.max(res.flex.neg ? res.flex.neg.ratio : 0, res.flex.pos ? res.flex.pos.ratio : 0);
    res.ratioV = sh.ratio;
    return res;
  }

  // ── 내진 상세 (KDS 14 20 80) — frame: "omf" 보통 | "imf" 중간 | "smf" 특수 ──
  // 값을 고치려면 아래 SEIS 표만 고치면 됨.
  //   face  : 접합면(단부) 정휨강도 ≥ 부휨강도 × face
  //   any   : 어느 단면이든 정 · 부 휨강도 ≥ 접합면 최대 휨강도 × any
  //   hoop  : 단부(2h 구간) 후프 최대 간격 = min(d/4, db배수 × 주근 최소 지름, dbh배수 × 후프 지름, 한계 mm)
  //   mid   : 그 밖 구간 스터럽 최대 간격 = d × mid
  const SEIS = {
    imf: { name: "중간모멘트골조", face: 1 / 3, any: 1 / 5, hoop: { db: 8, dbh: 24, lim: 300 }, mid: 0.5 },
    smf: { name: "특수모멘트골조", face: 1 / 2, any: 1 / 4, hoop: { db: 6, dbh: 0, lim: 150 }, mid: 0.5, rhoMax: 0.025, bMin: (h) => Math.min(0.3 * h, 250) },
  };
  function seismicCheck(inp, out) {
    const R = SEIS[inp.frame]; if (!R) return null;
    const n = out.length, isEnd = (i) => n === 1 || (n === 2 ? i === 0 : i !== 1);
    const mnOf = (s, k) => (s.flex[k] ? s.flex[k].mn : 0);
    const faceMax = Math.max(...out.map((s, i) => (isEnd(i) ? Math.max(mnOf(s, "neg"), mnOf(s, "pos")) : 0)));
    const rows = [];
    out.forEach((s, i) => {
      const sec = inp.sections[i], end = isEnd(i), mnN = mnOf(s, "neg"), mnP = mnOf(s, "pos"), d = s.shear.d, r = { label: s.label, end, items: [] };
      const add = (name, val, lim, ok) => { r.items.push({ name, val, lim, ok }); if (!ok) { s.ok = false; s.warn.push(`${R.name}: ${name} ${val} (기준 ${lim})`); } };
      if (end) add("접합면 정/부 휨강도 비", (mnN > 0 ? mnP / mnN : 0).toFixed(2), `${R.face.toFixed(2)} 이상`, mnN <= 0 || mnP >= R.face * mnN - 1e-9);
      add("최소 휨강도 / 접합면 최대", (faceMax > 0 ? Math.min(mnN, mnP) / faceMax : 0).toFixed(2), `${R.any.toFixed(2)} 이상`, Math.min(mnN, mnP) >= R.any * faceMax - 1e-9);
      const dbMin = Math.min(BARS[sec.tb][0], BARS[sec.bb][0]), dbh = BARS[sec.vb][0], sUse = s.shear.sUse || sec.vs;
      const sLim = end ? Math.min(d / 4, R.hoop.db * dbMin, R.hoop.dbh ? R.hoop.dbh * dbh : 1e9, R.hoop.lim) : d * R.mid;
      add(end ? "후프 간격 (단부 2h 구간)" : "스터럽 간격", `@${sUse}`, `${Math.floor(sLim)} mm 이하`, sUse <= sLim + 1e-9);
      if (R.rhoMax) {
        const rho = Math.max(s.asTop, s.asBot) / (inp.b * d);
        add("주근비 ρ", rho.toFixed(4), `${R.rhoMax} 이하`, rho <= R.rhoMax + 1e-9);
      }
      if (R.bMin && i === 0) add("보 폭 b", `${inp.b}`, `${R.bMin(inp.h).toFixed(0)} mm 이상`, inp.b >= R.bMin(inp.h) - 1e-9);
      rows.push(r);
    });
    return { name: R.name, rows };
  }

  // ── 기준 검토 목록 (결과 화면 · 검토서의 "기준 검토" 표) ──
  //   [{sec 단면 이름, name 항목, val 값, lim 기준, st "ok" | "ng" | "chk"(확인 필요 — 판정에는 넣지 않음), ref 기준 번호}]
  //   span = 순경간 [m] (0 이면 처짐 · 깊은 보 · 횡지지 항목을 건너뜀)
  const SPAN_N = { 1: [16, "단순 지지"], 2: [21, "양단 연속"], 3: [18.5, "1단 연속"] };      // KDS 14 20 30 표 4.2-1 (보)
  function codeChecks(inp, out) {
    const { b, h, cc, fck, fy } = inp, list = [], n = out.length;
    const add = (sec, name, val, lim, ok, ref, soft) => list.push({ sec, name, val, lim, st: ok ? "ok" : soft ? "chk" : "ng", ref });
    out.forEach((s, i) => {
      const sec = inp.sections[i], lb = n > 1 ? s.label : "", ds = BARS[sec.vb][0];
      for (const [k, nm] of [["neg", "상부"], ["pos", "하부"]]) {
        const f = s.flex[k]; if (!f || f.mu <= 0) continue;
        add(lb, `${nm} 인장철근 변형률 εt`, f.epsT.toFixed(4), `${f.epsMin.toFixed(4)} 이상`, f.okEps, "KDS 14 20 20 4.1.2");
        add(lb, `${nm} 최소 휨강도 φMn`, f.phiMn.toFixed(0), `1.2Mcr ${(1.2 * s.mcr).toFixed(0)} 또는 4/3Mu ${(4 / 3 * f.mu).toFixed(0)} 이상`, f.okMin, "KDS 14 20 20 4.2.2");
        if (f.s !== null) add(lb, `${nm} 철근 중심 간격 (균열)`, f.s.toFixed(0), `${f.smax.toFixed(0)} mm 이하`, f.okCrack, "KDS 14 20 20 4.2.3");
      }
      if (!sec.maxN) {
        const avail = b - 2 * (cc + ds);
        for (const [nm, cnt, bar] of [["상부 1단", sec.tn1, sec.tb], ["하부 1단", sec.bn1, sec.bb]]) {
          const db = BARS[bar][0], clr = cnt >= 2 ? (avail - cnt * db) / (cnt - 1) : null;
          if (clr !== null) add(lb, `${nm} 철근 순간격`, clr.toFixed(0), `${Math.max(25, db).toFixed(0)} mm 이상`, clr >= Math.max(25, db) - 1e-6, "KDS 14 20 50 4.2.2");
        }
      }
      const sh = s.shear;
      if (sh.vu > 0) {
        const sqf = Math.sqrt(fck), lim2 = 2 * sqf * b * sh.d / 3 / 1000;
        add(lb, "전단철근이 받는 전단 Vs", sh.vsReq.toFixed(0), `${lim2.toFixed(0)} kN 이하`, sh.vsReq <= lim2 + 1e-9, "KDS 14 20 22 4.3.4");
        if (sh.sReq !== null) add(lb, sh.needAv ? "스터럽 간격 (강도 · 최소 철근 · 최대 간격)" : "스터럽 간격 (최대 간격)", `@${sec.vs}`, `@${sh.sReq} 이하`, sh.sOk, "KDS 14 20 22 4.3.2 · 4.3.3");
      }
    });
    add("", "피복 두께", `${cc}`, `${fck >= 40 ? 30 : 40} mm 이상 (옥내 보)`, cc >= (fck >= 40 ? 30 : 40), "KDS 14 20 50 4.3", true);
    const L = inp.span || 0;
    if (L > 0) {
      const [nn, nm] = SPAN_N[n], kfy = Math.abs(fy - 400) < 1e-6 ? 1 : 0.43 + fy / 700, hmin = L * 1000 / nn * kfy;
      add("", `처짐: 최소 춤 (${nm} l/${nn})`, `${h}`, `${hmin.toFixed(0)} mm 이상 — 작으면 처짐 계산`, h >= hmin - 1e-9, "KDS 14 20 30 표 4.2-1", true);
      add("", "깊은 보 여부 ln / h", (L * 1000 / h).toFixed(1), "4 초과 (이하면 깊은 보로 검토)", L * 1000 / h > 4, "KDS 14 20 20 4.2.4", true);
      add("", "횡지지 간격", `${(L * 1000).toFixed(0)}`, `50b = ${50 * b} mm 이하`, L * 1000 <= 50 * b, "KDS 14 20 20 4.2.1", true);
    }
    if (h > 900) add("", "표피철근 (춤 900 mm 초과)", `${h}`, "양 측면에 표피철근 배치", false, "KDS 14 20 20 4.2.3", true);
    return list;
  }

  // inp = {b,h,cc,fck,fy,fys,phiF,phiV,kcr,checkWidth,frame,span, sections:[{tn1,tn2,tb,bn1,bn2,bb,vb,vl,vs,mn,mp,vu}]}
  function calc(inp) {
    const labels = LABELS[inp.sections.length];
    const out = inp.sections.map((s, i) => checkSection(s, labels[i], inp));
    const seis = seismicCheck(inp, out);
    return { seis, sections: out, checks: codeChecks(inp, out), ok: out.every((s) => s.ok), maxRatio: Math.max(...out.map((s) => Math.max(s.ratioM, s.ratioV))) };
  }
  return { BARS, ES, LABELS, SEIS, stressBlock, strainLimits, phiOf, floor10, analyze, layersOf, maxBars, barSpacing, calc };
})();
if (typeof module !== "undefined") module.exports = BEAM;
