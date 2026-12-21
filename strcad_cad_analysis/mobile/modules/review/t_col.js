// StrCAD 부재검토 — RC 기둥 화면 (재료 · 형식 · 배근 · 하중 · 검토서).  계산은 calc_col.js (COL), 틀은 app.js, 공용 도구는 rv.js
//   사각: Cx(가로) × Cy(세로), 주근은 가로 면 개수 nx · 세로 면 개수 ny (모서리 포함).  원형: 지름 D, 주근 n 개
//   띠철근 간격은 단부 · 중앙부로 나눠 넣음.  하중은 LC1 ~ LC3 (Pu, Mux, Muy, Vux, Vuy)
"use strict";
(function () {
  const { esc, f2, range } = RV;
  const DEF = { phiV: 0.75, frame: "omf", phiP: 0 };          // phiP: 휨 · 축력 강도감소계수 (0 = 자동)
  const circ = (m) => m.shape === "circ";
  const nBars = (m) => (circ(m) ? m.n : m.nr);
  // 사각 기둥 주근: 전체 개수 nr 을 넣고, 가로 면 개수 nx (또는 세로 면 ny) 를 고르면 나머지 면이 정해짐.  nr = 2·nx + 2·(ny − 2)
  function setBars(m, nr, nx) { m.nr = nr; m.nx = Math.max(2, Math.min(nx, nr / 2)); m.ny = (nr - 2 * m.nx) / 2 + 2; }
  const LC_ROWS = [["pu", "Pu", "축력(압축 +) kN"], ["mux", "Mux", "x축 휨 kN·m"], ["muy", "Muy", "y축 휨 kN·m"], ["vux", "Vux", "x 방향 전단 kN"], ["vuy", "Vuy", "y 방향 전단 kN"]];
  const used = (lc) => LC_ROWS.some(([k]) => lc[k] !== 0);

  // 기둥 단면 (실제 비율): 주근 · 띠철근 · 보강띠(크로스타이) · 치수
  function secSvg(m, w, h) {
    const cx = circ(m) ? m.dia : m.cx, cy = circ(m) ? m.dia : m.cy, ml = 30, mb = 24, sc = Math.min((w - ml - 6) / cx, (h - mb - 6) / cy), W = cx * sc, H = cy * sc, x0 = ml + (w - ml - 6 - W) / 2, y0 = 4 + (h - mb - 6 - H) / 2;
    const dt = BEAM.BARS[m.tie][0], db = BEAM.BARS[m.bar][0], c = m.cc * sc, e = m.cc + dt + db / 2, r = Math.max(db / 2 * sc, 2.6), sw = Math.max(dt * sc, 1.5), X = (x) => x0 + W / 2 + x * sc, Y = (y) => y0 + H / 2 - y * sc;
    let o = "", pts;
    if (circ(m)) {
      o += `<circle cx="${X(0)}" cy="${Y(0)}" r="${W / 2}" fill="#F6F7FA" stroke="#1C2433" stroke-width="2"></circle><circle cx="${X(0)}" cy="${Y(0)}" r="${Math.max(W / 2 - c, 2)}" fill="none" stroke="#5F6B80" stroke-width="${sw}"${m.spiral ? ' stroke-dasharray="6 3"' : ""}></circle>`;
      pts = COL.circleLayout(m.n, cx / 2 - e);
    } else {
      o += `<rect x="${x0}" y="${y0}" width="${W}" height="${H}" fill="#F6F7FA" stroke="#1C2433" stroke-width="2"></rect><rect x="${x0 + c}" y="${y0 + c}" width="${Math.max(W - 2 * c, 2)}" height="${Math.max(H - 2 * c, 2)}" rx="${3 + dt * sc}" fill="none" stroke="#5F6B80" stroke-width="${sw}"></rect>`;
      const L = COL.barLayout(cx, cy, m.nx, m.ny, e); pts = L.pts;
      if (m.allLegs !== false) {
        for (const i of COL.supportedInterior(L.xs, db)) o += `<line x1="${X(L.xs[i])}" y1="${y0 + c}" x2="${X(L.xs[i])}" y2="${y0 + H - c}" stroke="#5F6B80" stroke-width="${sw}"></line>`;
        for (const j of COL.supportedInterior(L.ys, db)) o += `<line x1="${x0 + c}" y1="${Y(L.ys[j])}" x2="${x0 + W - c}" y2="${Y(L.ys[j])}" stroke="#5F6B80" stroke-width="${sw}"></line>`;
      }
    }
    for (const [x, y] of pts) o += `<circle cx="${X(x).toFixed(1)}" cy="${Y(y).toFixed(1)}" r="${r.toFixed(1)}" fill="#14213D"></circle>`;
    o += RV.dimH(x0, x0 + W, y0 + H + 10, circ(m) ? `D ${cx}` : cx) + (circ(m) ? "" : RV.dimV(x0 - 10, y0, y0 + H, cy));
    return RV.svg(w, h, o, `기둥 단면 ${circ(m) ? "D" + cx : cx + " × " + cy}`);
  }
  // P-M 상관도 (가장 불리한 하중의 휨 방향). 실선 = 설계강도 φPn-φMn, 점선 = 공칭강도, 점 = 하중
  function pmSvg(R, w, h) {
    const g = R.gov, al = g && g.cap ? g.cap.alpha : 0, cv = COL.pmCurve(R.sec, al), ml = 54, mb = 34, mt = 10, mr = 14, pw = w - ml - mr, ph = h - mt - mb;
    const ptsL = R.cases.filter((c) => c.used).map((c) => [c.pu, Math.hypot(c.dmx, c.dmy), c.no]);
    const pmax = Math.max(...cv.map((p) => p[0])) / 1e3, pmin = Math.min(...cv.map((p) => p[0]), 0) / 1e3, mmax = Math.max(...cv.map((p) => p[1]), ...ptsL.map((p) => p[1] * 1e6)) / 1e6 * 1.05;
    const X = (mm) => ml + pw * mm / mmax, Y = (p) => mt + ph * (pmax - p) / (pmax - pmin);
    const path = (ip, im) => cv.map((p, i) => `${i ? "L" : "M"}${X(p[im] / 1e6).toFixed(1)} ${Y(p[ip] / 1e3).toFixed(1)}`).join(" ");
    const tx = `font-size="10" fill="#5F6B80" font-family="sans-serif"`;
    let o = `<rect x="${ml}" y="${mt}" width="${pw}" height="${ph}" fill="#fff" stroke="#DCE1EA"></rect><line x1="${ml}" y1="${Y(0)}" x2="${ml + pw}" y2="${Y(0)}" stroke="#9AA4B5" stroke-width="1"></line>`
      + `<path d="${path(0, 1)}" fill="none" stroke="#9AA4B5" stroke-width="1.2" stroke-dasharray="5 4"></path><path d="${path(2, 3)}" fill="none" stroke="#2F5BEA" stroke-width="2"></path>`;
    for (const [p, mm, no] of ptsL) o += `<circle cx="${X(mm).toFixed(1)}" cy="${Y(p).toFixed(1)}" r="4" fill="${g && g.no === no ? "#C2362B" : "#B45309"}"></circle><text x="${(X(mm) + 6).toFixed(1)}" y="${(Y(p) - 5).toFixed(1)}" font-size="10" fill="#1C2433" font-family="sans-serif">LC${no}</text>`;
    o += `<text x="${ml - 4}" y="${mt + 9}" text-anchor="end" ${tx}>${pmax.toFixed(0)}</text><text x="${ml - 4}" y="${Y(0) + 3}" text-anchor="end" ${tx}>0</text><text x="${ml + pw}" y="${h - mb + 12}" text-anchor="end" ${tx}>${mmax.toFixed(0)}</text><text x="${ml}" y="${h - mb + 12}" ${tx}>0</text>`
      + `<text x="${ml + pw / 2}" y="${h - 6}" text-anchor="middle" font-size="11" fill="#1C2433" font-family="sans-serif">M (kN·m) — 파란 선 = 설계강도, 점선 = 공칭강도</text><text x="12" y="${mt + ph / 2}" text-anchor="middle" font-size="11" fill="#1C2433" font-family="sans-serif" transform="rotate(-90 12 ${mt + ph / 2})">P (kN)</text>`;
    return RV.svg(w, h, o, "P-M 상관도");
  }
  const mainText = (m) => `${nBars(m)}-${m.bar}`;
  const tieLines = (m) => [`단부 ${m.tie}@${m.tsE}`, `중앙부 ${m.tie}@${m.tsM}`];
  const figLines = (m) => [`주근 ${mainText(m)}`].concat(tieLines(m));

  RV.reg("col", {
    name: "RC 기둥", short: "기둥", desc: "P-M · 전단 · 띠철근", prefix: "C", listNg: true,
    create: () => Object.assign({ shape: "rect", fck: 24, fy: 400, fys: 400, cx: 500, cy: 500, dia: 500, cc: 40, klu: 3.5, bar: "D22", nr: 8, nx: 3, ny: 3, n: 8, tie: "D10", tsE: 150, tsM: 300, spiral: false, allLegs: true,
      m1m2x: 1, m1m2y: 1, betaD: 0.75, lcs: [0, 1, 2].map(() => ({ pu: 0, mux: 0, muy: 0, vux: 0, vuy: 0 })) }, DEF),
    norm(m) { for (const k in DEF) if (m[k] === undefined) m[k] = DEF[k]; if (m.nr === undefined) m.nr = 2 * m.nx + 2 * (m.ny - 2); },
    calc: (m) => COL.calc(Object.assign({}, m, { cases: m.lcs })),
    hasLoad: (m) => m.lcs.some(used),
    size: (m) => (circ(m) ? `D${m.dia}` : `${m.cx} × ${m.cy}`),
    sums(m, R) { const n = m.lcs.filter(used).length; return [`fck ${m.fck} · SD${m.fy}`, `${this.size(m)} · KLu ${m.klu} m`, `${mainText(m)} · ρ ${(R.rho * 100).toFixed(2)}%`, n ? `하중조합 ${n}개` : "아직 없음"]; },
    panels: [
      (m) => RV.table(["값"], [RV.matRows.fck(m), RV.matRows.fy(m, "주근 fy"), { label: "띠철근 fys", sub: "전단철근", cells: [{ k: "fys", t: `SD${m.fys}` }] }, RV.matRows.frame(m),
        { label: "휨 · 축력 강도감소계수", sub: "φ (자동 또는 직접)", cells: [{ k: "phiP", t: m.phiP > 0 ? f2(m.phiP) + " (직접)" : "자동", dim: !(m.phiP > 0) }] }, RV.matRows.phiV(m)])
        + `<div class="rv-hint">자동: 변형률에 따라 0.65 (나선 0.70) ~ 0.85 로 정합니다. 직접: 넣은 값을 모든 경우에 그대로 씁니다.${m.frame === "omf" ? "" : ` ${RV.FRAMES[m.frame]}: 단부 띠철근 간격을 내진 기준으로 더 검토합니다.`}</div>`,
      (m) => {
        const rows = [{ label: "이름", cells: [{ k: "name", t: esc(m.name) }] }];
        if (circ(m)) rows.push({ label: "지름 D", sub: "mm", cells: [{ k: "dia", t: m.dia }] });
        else rows.push({ label: "가로 Cx", sub: "mm", cells: [{ k: "cx", t: m.cx }] }, { label: "세로 Cy", sub: "mm", cells: [{ k: "cy", t: m.cy }] });
        rows.push({ label: "피복", sub: "띠철근 바깥까지 mm", cells: [{ k: "cc", t: m.cc }] }, { label: "유효길이 KLu", sub: "세장효과 검토 m", cells: [{ k: "klu", t: m.klu + " m" }] },
          { label: circ(m) ? "M1 / M2" : "M1 / M2 (x)", sub: "양 끝 모멘트 비 (단곡률 +)", cells: [{ k: "m1m2x", t: f2(m.m1m2x) }] });
        if (!circ(m)) rows.push({ label: "M1 / M2 (y)", sub: "양 끝 모멘트 비", cells: [{ k: "m1m2y", t: f2(m.m1m2y) }] });
        rows.push({ label: "βdns", sub: "지속 축력 비", cells: [{ k: "betaD", t: f2(m.betaD) }] });
        return `<div class="rv-pics">${[["rect", "사각"], ["circ", "원형"]].map(([k, n]) => `<button class="rv-pic${m.shape === k ? " on" : ""}" data-set="shape" data-v="${k}" style="min-height:56px"><span class="t"><b>${n}</b></span></button>`).join("")}</div>` + RV.table(["값"], rows);
      },
      (m) => {
        const rows = [{ label: "주근 지름", cells: [{ k: "bar", t: m.bar }] }];
        if (circ(m)) rows.push({ label: "주근 개수", cells: [{ k: "n", t: m.n }] }, { label: "띠철근 종류", cells: [{ k: "spiral", t: m.spiral ? "나선철근" : "띠철근" }] });
        else rows.push({ label: "전체 주근 개수", cells: [{ k: "nr", t: m.nr }] }, { label: "가로 면 개수", cells: [{ k: "nx", t: m.nx }] }, { label: "세로 면 개수", cells: [{ k: "ny", t: m.ny }] },
          { label: "내부 띠철근 포함", cells: [{ k: "allLegs", t: m.allLegs !== false ? "포함" : "미포함" }] });
        return RV.pics([{ svg: secSvg(m, 170, 170), title: `주근 ${mainText(m)}`, lines: tieLines(m) }], false)
          + RV.table(["값"], rows) + RV.table(["단부", "중앙부"], [{ label: "띠철근", cells: [{ k: "tieE", t: `${m.tie}@${m.tsE}` }, { k: "tieM", t: `${m.tie}@${m.tsM}` }] }], " ");
      },
      (m) => RV.lcTable(m, LC_ROWS) + `<div class="rv-hint">계수하중으로 구한 값을 넣습니다. 모두 0 인 하중조합은 검토하지 않습니다. Mux 는 x축을 도는 휨(세로 Cy 방향으로 휘는 휨), Vuy 는 세로(Cy) 방향 전단입니다.</div>`,
    ],
    act(m, d) { if (d.set === "shape") { m.shape = d.v; return true; } return false; },
    spec(m, key) {
      const [k, si] = key.split(":"), ms = RV.matSpec(m, k); if (ms) return ms;
      const rail = (kk, title, label, vals, fmt, extra) => ({ title, eds: [Object.assign({ t: "rail", label, vals, fmt, get: () => m[kk], set: (v) => { m[kk] = v; } }, extra || {})] });
      switch (k) {
        case "cx": return RV.dimSpec(m, "cx", "가로 Cx (mm)", range(200, 1500, 50), "50 mm 씩");
        case "cy": return RV.dimSpec(m, "cy", "세로 Cy (mm)", range(200, 1500, 50), "50 mm 씩");
        case "dia": return RV.dimSpec(m, "dia", "지름 D (mm)", range(300, 1500, 50), "50 mm 씩");
        case "cc": return RV.dimSpec(m, "cc", "피복 (mm)", [20, 30, 40, 50, 60, 80, 100], "띠철근 바깥까지");
        case "klu": return RV.dimSpec(m, "klu", "유효길이 KLu (m)", range(2, 12, 0.5), "0.5 m 씩", "m");
        case "m1m2x": case "m1m2y": return rail(k, "M1 / M2 (양 끝 모멘트 비)", "단곡률 + · 복곡률 − (기본 1.0)", range(-1, 1, 0.25), f2);
        case "betaD": return rail("betaD", "βdns (지속 축력 비)", "기본 0.75", range(0, 1, 0.05), f2);
        case "bar": return rail("bar", "주근 지름", "지름", RV.MAIN_BARS);
        case "phiP": return { title: "휨 · 축력 강도감소계수 φ", eds: [{ t: "rail", label: "자동 = 변형률에 따라 0.65 ~ 0.85", vals: [0, 0.65, 0.7, 0.75, 0.8, 0.85], fmt: (v) => (v ? f2(v) : "자동"), get: () => m.phiP, set: (v) => { m.phiP = v; }, direct: { unit: "", max: 1 } }] };
        case "nr": return { title: "전체 주근 개수", eds: [{ t: "rail", label: "짝수", vals: range(4, 40, 2), get: () => m.nr, set: (v) => setBars(m, v, Math.round(v / 4) + 1), note: () => `가로 면 ${m.nx} · 세로 면 ${m.ny}` }] };
        case "nx": return { title: "가로 면 개수 (위 · 아래 면, 모서리 포함)", eds: [{ t: "rail", label: `전체 ${m.nr}개 안에서`, vals: range(2, 20), get: () => m.nx, set: (v) => setBars(m, m.nr, v), lock: (v) => v > m.nr / 2, note: () => `세로 면 ${m.ny}` }] };
        case "ny": return { title: "세로 면 개수 (좌 · 우 면, 모서리 포함)", eds: [{ t: "rail", label: `전체 ${m.nr}개 안에서`, vals: range(2, 20), get: () => m.ny, set: (v) => setBars(m, m.nr, (m.nr - 2 * (Math.min(v, m.nr / 2) - 2)) / 2), lock: (v) => v > m.nr / 2, note: () => `가로 면 ${m.nx}` }] };
        case "n": return rail("n", "주근 개수", "같은 간격", range(4, 24), null, { lock: (v) => m.spiral && v < 6 });
        case "spiral": return rail("spiral", "띠철근 종류", "", [false, true], (v) => (v ? "나선철근" : "띠철근"), { wide: true });
        case "allLegs": return rail("allLegs", "내부 띠철근 포함", "안쪽 띠철근(보강띠)을 전단철근으로 볼지", [true, false], (v) => (v ? "포함" : "미포함"), { wide: true });
        case "tieE": case "tieM": return RV.barSpec(k === "tieE" ? "단부 띠철근" : "중앙부 띠철근", m, "tie", k === "tieE" ? "tsE" : "tsM", RV.STIR_BARS);
      }
      const row = LC_ROWS.find((r) => r[0] === k);
      if (row) { const lc = m.lcs[+si]; return RV.numSpec(`LC${+si + 1} · ${row[1]} (${row[2].replace(/ k.*/, "")})`, /^v|^pu/.test(k) ? "kN" : "kN·m", () => lc[k], (v) => { lc[k] = v; }); }
      return null;
    },
    report(m, R, pdf) {
      const cs = R.cases.filter((c) => c.used).length ? R.cases.filter((c) => c.used) : [R.cases[0]], head = [""].concat(cs.map((c) => `LC${c.no}`)), tr = (name, f) => [name].concat(cs.map(f)), c2 = circ(m);
      const sl = (s) => (s.slender ? s.delta.toFixed(3) : "1 (단주)");
      const pm = [tr("Pu <small>kN</small>", (c) => c.pu.toFixed(1)), tr("Mux <small>kN·m</small>", (c) => c.mux.toFixed(1)), tr("Muy <small>kN·m</small>", (c) => c.muy.toFixed(1)),
        tr(c2 ? "세장비 KLu/r" : "세장비 KLu/r (x)", (c) => c.sx.klR.toFixed(1))].concat(c2 ? [] : [tr("세장비 KLu/r (y)", (c) => c.sy.klR.toFixed(1))],
        [tr(c2 ? "모멘트 확대 δ" : "모멘트 확대 δ (x)", (c) => sl(c.sx))], c2 ? [] : [tr("모멘트 확대 δ (y)", (c) => sl(c.sy))],
        [tr("확대 모멘트 δMu <small>kN·m</small>", (c) => Math.hypot(c.dmx, c.dmy).toFixed(1) + (c.minAx ? " (최소)" : "")), null,
        tr("φPn,max <small>kN</small>", () => R.pmax.toFixed(0)), tr("검토비 Pu / φPn,max", (c) => RV.ratioCell(c.pRatio, c.pRatio <= 1 + 1e-9)),
        tr("설계 휨강도 φMn <small>kN·m</small>", (c) => (c.cap ? (c.cap.cap / 1e6).toFixed(1) : "–")), tr("강도감소계수 φ", (c) => (c.cap ? c.cap.phi.toFixed(3) : "–")),
        tr("검토비 δMu / φMn", (c) => (c.cap ? RV.ratioCell(c.ratio, c.ratio <= 1 + 1e-6) : { t: "N.G", st: "ng" }))]);
      const sh = (c, key) => c[key], shRow = (nm, key, vk) => [tr(`${nm} Vu <small>kN</small>`, (c) => Math.abs(c2 ? Math.hypot(c.vux, c.vuy) : c[vk]).toFixed(1)), tr("φVc + φVs <small>kN</small>", (c) => `${(sh(c, key).phiVc / 1e3).toFixed(0)} + ${(sh(c, key).phiVs / 1e3).toFixed(0)}`),
        tr("띠철근 필요 간격 <small>mm</small>", (c) => `@${Math.floor(sh(c, key).sReq)} (${sh(c, key).cs})`), tr(`검토비 Vu / φVn`, (c) => RV.ratioCell(sh(c, key).vu * 1e3 / Math.max(sh(c, key).cap, 1), sh(c, key).ok))];
      const tables = [{ title: "축력 + 휨", head, rows: pm }, { title: `전단 (띠철근 ${m.tie}@${R.ts}, 넓은 쪽 간격)`, head, rows: c2 ? shRow("전단", "shy") : shRow("세로(Y)", "shy", "vuy").concat([null], shRow("가로(X)", "shx", "vux")) }, RV.checksTable(R.checks)];
      return { kind: "RC 기둥", name: m.name, size: this.size(m), loaded: this.hasLoad(m), ok: R.ok, maxRatio: R.maxRatio,
        info: [["기준", "KDS 14 20 : 2022 (KDS 41 20 00)"], ["재료", `fck ${m.fck} · fy ${m.fy} · fys ${m.fys} MPa`], ["단면", `${c2 ? "원형 D" + m.dia : "사각 " + m.cx + " × " + m.cy} mm · 피복 ${m.cc} mm · KLu ${m.klu} m`],
          ["배근", `주근 ${mainText(m)} (ρ ${(R.rho * 100).toFixed(2)}%) · 띠철근 ${tieLines(m).join(" · ")}`], ["골조 · 계수", `${RV.FRAMES[m.frame]} · φ ${m.phiP > 0 ? f2(m.phiP) + " (직접)" : "자동"} · φv ${f2(m.phiV)} · M1/M2 ${f2(m.m1m2x)}${c2 ? "" : " · " + f2(m.m1m2y)} · βdns ${f2(m.betaD)}`]],
        figs: [{ label: "단면", svg: secSvg(m, pdf ? 160 : 150, pdf ? 170 : 160), lines: figLines(m) }], wide: { svg: pmSvg(R, 380, 250), w: 380, h: 250 },
        tables, warns: R.warn, foot: "축력 · 휨 KDS 14 20 20, 전단 KDS 14 20 22, 띠철근 · 간격 KDS 14 20 50" + (m.frame === "omf" ? "" : ", 내진 KDS 14 20 80") };
    },
    quick(m, R) {
      const cs = R.cases.filter((c) => c.used).length ? R.cases.filter((c) => c.used) : [R.cases[0]], head = cs.map((c) => `LC${c.no}`);
      return { tables: [
        { title: "검토비 (필요 / 설계강도)", head, rows: [["축력"].concat(cs.map((c) => RV.ratioCell(c.pRatio, undefined, 2))), ["휨"].concat(cs.map((c) => (c.cap ? RV.ratioCell(c.ratio, undefined, 2) : { t: "N.G", st: "ng" }))), ["전단"].concat(cs.map((c) => RV.ratioCell(c.ratioV, c.shy.ok && c.shx.ok, 2)))] },
        { title: "설계강도", head, note: "kN, kN·m", rows: [["φPn,max"].concat(cs.map(() => ({ t: R.pmax.toFixed(0), st: "cap" }))), ["φMn"].concat(cs.map((c) => ({ t: c.cap ? (c.cap.cap / 1e6).toFixed(0) : "–", st: "cap" }))),
          ["φVn"].concat(cs.map((c) => ({ t: (Math.min(c.shy.cap, c.shx.cap) / 1e3).toFixed(0), st: "cap" })))] },
      ], detail: cs.map((c) => `<b>LC${c.no}</b>: ${c.cap ? `c ${c.cap.c.toFixed(0)} mm · εt ${c.cap.epsT.toFixed(4)} · φ ${c.cap.phi.toFixed(3)} · 중립축 각 ${(c.cap.alpha * 180 / Math.PI).toFixed(0)}°` : "휨강도 계산 불가"}<br>세장: KLu/r ${c.sx.klR.toFixed(1)} (한계 ${c.sx.lim.toFixed(1)}) · δ ${c.sx.delta.toFixed(3)}${circ(m) ? "" : ` / ${c.sy.klR.toFixed(1)} (한계 ${c.sy.lim.toFixed(1)}) · δ ${c.sy.delta.toFixed(3)}`}<br>`).join("")
        + `Ec ${R.ec.toFixed(0)} MPa · 띠철근 간격 한계 ${R.tieLim.toFixed(0)} mm · 전단 다리 X ${R.legsX} / Y ${R.legsY}` };
    },
  });
})();
