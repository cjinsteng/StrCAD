// StrCAD 부재검토 — RC 벽체 화면 (재료 · 형식 · 배근 · 하중 · 검토서).  계산은 calc_wall.js (WALL), 틀은 app.js, 공용 도구는 rv.js
//   면내(벽 길이 방향) 축력 · 휨 · 전단을 검토.  배근: 수직근 · 수평근 "지름@간격" + 양 끝 단부 보강근(개수-지름, 없으면 0)
"use strict";
(function () {
  const { esc, f2, range } = RV;
  const DEF = { phiV: 0.75, kind: "ord" };
  const KINDS = { ord: "보통 구조벽", spc: "특수 구조벽" };
  const LC_ROWS = [["pu", "Pu", "축력(압축 +) kN"], ["mu", "Mu", "면내 휨 kN·m"], ["vu", "Vu", "면내 전단 kN"]];
  const used = (lc) => LC_ROWS.some(([k]) => lc[k] !== 0);
  const endText = (m) => (m.en > 0 ? `${m.en}-${m.eb}` : "없음");

  // 벽 단면 (위에서 본 모습). 길이는 실제 비율, 두께는 보기 좋게 키움. 수직근 = 점, 수평근 = 선, 단부 보강근 = 주황 점
  function secSvg(m, w, h) {
    const ml = 30, mb = 24, W = w - ml - 8, sc = W / m.lw, H = Math.max(Math.min(m.t * sc * 3, h - mb - 16), 26), x0 = ml, y0 = (h - mb - H) / 2 + 2, vs = H / m.t;
    const dv = BEAM.BARS[m.vb][0], dh = BEAM.BARS[m.hb][0], yo = m.curt === 2 ? (m.t / 2 - m.cc - dh - dv / 2) * vs : 0, yh = m.curt === 2 ? (m.t / 2 - m.cc - dh / 2) * vs : 0;
    let o = `<rect x="${x0}" y="${y0}" width="${W}" height="${H}" fill="#F6F7FA" stroke="#1C2433" stroke-width="2"></rect>`;
    for (const y of m.curt === 2 ? [y0 + H / 2 - yh, y0 + H / 2 + yh] : [y0 + H / 2]) o += `<line x1="${x0 + 3}" y1="${y}" x2="${x0 + W - 3}" y2="${y}" stroke="#5F6B80" stroke-width="1.5"></line>`;
    for (const r of WALL.vertLayout(m)) {
      const x = x0 + W / 2 + r.x * sc, rr = r.end ? 3.2 : 2.4, col = r.end ? "#B45309" : "#14213D";
      for (const y of r.n === 2 ? [y0 + H / 2 - yo, y0 + H / 2 + yo] : [y0 + H / 2]) o += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${rr}" fill="${col}"></circle>`;
    }
    o += RV.dimH(x0, x0 + W, y0 + H + 10, `길이 ${m.lw}`) + RV.dimV(x0 - 10, y0, y0 + H, m.t);
    return RV.svg(w, h, o, `벽 단면 길이 ${m.lw} 두께 ${m.t}`);
  }
  const figLines = (m) => [`수직근 ${m.vb}@${m.vs} · 수평근 ${m.hb}@${m.hs} (${m.curt}겹)`, `단부 보강근 ${endText(m)}`];

  RV.reg("wall", {
    name: "RC 벽체", short: "벽체", desc: "면내 휨 · 전단 · 철근비", prefix: "W", listNg: true,
    create: () => Object.assign({ fck: 24, fy: 400, lw: 3000, t: 200, hw: 3000, cc: 20, curt: 2, vb: "D13", vs: 300, hb: "D10", hs: 250, en: 0, eb: "D19", lcs: [0, 1, 2].map(() => ({ pu: 0, mu: 0, vu: 0 })) }, DEF),
    norm(m) { for (const k in DEF) if (m[k] === undefined) m[k] = DEF[k]; },
    calc: (m) => WALL.calc(Object.assign({}, m, { cases: m.lcs })),
    hasLoad: (m) => m.lcs.some(used),
    size: (m) => `길이 ${m.lw} · 두께 ${m.t}`,
    sums(m, R) { const n = m.lcs.filter(used).length; return [`fck ${m.fck} · SD${m.fy}`, `${m.lw} × ${m.t} · 높이 ${m.hw}`, `${m.vb}@${m.vs} · ${m.hb}@${m.hs}`, n ? `하중조합 ${n}개` : "아직 없음"]; },
    panels: [
      (m) => RV.table(["값"], [RV.matRows.fck(m), RV.matRows.fy(m, "철근 fy"), RV.matRows.phiV(m), { label: "벽 종류", sub: "내진 상세 기준", cells: [{ k: "kind", t: KINDS[m.kind] }] }])
        + `<div class="rv-hint">휨 · 축력의 강도감소계수는 변형률에 따라 0.65 ~ 0.85 로 자동으로 정합니다.${m.kind === "spc" ? " 특수 구조벽: 철근비 0.0025 이상과 경계요소가 필요한지(압축 연단 응력)를 같이 알려 줍니다. 경계요소 상세는 따로 검토해야 합니다." : ""}</div>`,
      (m) => RV.table(["값"], [{ label: "이름", cells: [{ k: "name", t: esc(m.name) }] }, { label: "길이 lw", sub: "mm", cells: [{ k: "lw", t: m.lw }] }, { label: "두께 t", sub: "mm", cells: [{ k: "t", t: m.t }] },
        { label: "높이 hw", sub: "층고 mm", cells: [{ k: "hw", t: m.hw }] }, { label: "피복", sub: "철근 바깥까지 mm", cells: [{ k: "cc", t: m.cc }] }, { label: "배근 겹 수", sub: "두께 250 이상은 2겹", cells: [{ k: "curt", t: m.curt + "겹" }] }]),
      (m) => RV.pics([{ svg: secSvg(m, 330, 120), title: "위에서 본 단면", lines: figLines(m) }], false, true)
        + RV.table(["값"], [{ label: "수직근", sub: "한 겹의 지름@간격", cells: [{ k: "vbar", t: `${m.vb}@${m.vs}` }] }, { label: "수평근", sub: "한 겹의 지름@간격", cells: [{ k: "hbar", t: `${m.hb}@${m.hs}` }] },
          { label: "단부 보강근", sub: "양 끝에 각각 더 넣는 수직근", cells: [{ k: "end", t: endText(m), dim: !m.en }] }])
        + `<div class="rv-hint">그림의 주황색 점이 단부 보강근입니다 (벽 길이 방향 100 mm 간격으로 놓인 것으로 봅니다).</div>`,
      (m) => RV.lcTable(m, LC_ROWS) + `<div class="rv-hint">계수하중으로 구한 값을 넣습니다. 모두 0 인 하중조합은 검토하지 않습니다. 면외(두께 방향) 휨은 검토하지 않습니다.</div>`,
    ],
    act: () => false,
    spec(m, key) {
      const [k, si] = key.split(":"), ms = RV.matSpec(m, k); if (ms) return ms;
      switch (k) {
        case "kind": return { title: "벽 종류", eds: [{ t: "rail", wide: true, label: "내진 상세 기준", vals: ["ord", "spc"], fmt: (v) => KINDS[v], get: () => m.kind, set: (v) => { m.kind = v; } }] };
        case "lw": return RV.dimSpec(m, "lw", "길이 lw (mm)", range(1000, 10000, 100), "100 mm 씩");
        case "t": return RV.dimSpec(m, "t", "두께 t (mm)", range(150, 600, 10), "10 mm 씩");
        case "hw": return RV.dimSpec(m, "hw", "높이 hw (mm)", range(2400, 6000, 100), "100 mm 씩");
        case "cc": return RV.dimSpec(m, "cc", "피복 (mm)", [20, 30, 40, 50, 60, 80], "철근 바깥까지");
        case "curt": return { title: "배근 겹 수", eds: [{ t: "rail", wide: true, label: "", vals: [1, 2], fmt: (v) => v + "겹", get: () => m.curt, set: (v) => { m.curt = v; } }] };
        case "vbar": return RV.barSpec("수직근 (한 겹)", m, "vb", "vs", RV.SLAB_BARS);
        case "hbar": return RV.barSpec("수평근 (한 겹)", m, "hb", "hs", RV.SLAB_BARS);
        case "end": return { title: "단부 보강근 (양 끝 각각)", eds: [{ t: "rail", label: "개수 (0 = 없음)", vals: [0, 2, 4, 6, 8, 10, 12], fmt: (v) => (v ? v : "없음"), get: () => m.en, set: (v) => { m.en = v; } },
          { t: "rail", label: "지름", vals: RV.MAIN_BARS, get: () => m.eb, set: (v) => { m.eb = v; } }] };
      }
      const row = LC_ROWS.find((r) => r[0] === k);
      if (row) { const lc = m.lcs[+si]; return RV.numSpec(`LC${+si + 1} · ${row[1]} (${row[2].replace(/ k.*/, "")})`, k === "mu" ? "kN·m" : "kN", () => lc[k], (v) => { lc[k] = v; }); }
      return null;
    },
    report(m, R, pdf) {
      const cs = R.cases.filter((c) => c.used).length ? R.cases.filter((c) => c.used) : [R.cases[0]], head = [""].concat(cs.map((c) => `LC${c.no}`)), tr = (name, f) => [name].concat(cs.map(f));
      const tables = [
        { title: "면내 축력 + 휨", head, rows: [tr("Pu <small>kN</small>", (c) => c.pu.toFixed(1)), tr("Mu <small>kN·m</small>", (c) => c.mu.toFixed(1)), tr("φPn,max <small>kN</small>", () => R.pmax.toFixed(0)),
          tr("검토비 Pu / φPn,max", (c) => RV.ratioCell(c.pRatio, c.pRatio <= 1 + 1e-9)), tr("설계 휨강도 φMn <small>kN·m</small>", (c) => c.phiMn.toFixed(0)), tr("강도감소계수 φ", (c) => c.phi.toFixed(3)), tr("검토비 Mu / φMn", (c) => RV.ratioCell(c.ratioM, c.ratioM <= 1 + 1e-6))] },
        { title: "면내 전단", head, rows: [tr("Vu <small>kN</small>", (c) => c.vu.toFixed(1)), tr("콘크리트 φVc <small>kN</small>", () => R.phiVc.toFixed(0)), tr("수평근 φVs <small>kN</small>", () => R.phiVs.toFixed(0)), tr("φVn <small>kN</small>", () => R.phiVn.toFixed(0)),
          tr("한계 φ(5/6)√fck·t·d <small>kN</small>", () => R.vnMax.toFixed(0)), tr("검토비 Vu / φVn", (c) => RV.ratioCell(c.ratioV, c.ratioV <= 1 + 1e-6))] },
        RV.checksTable(R.checks),
      ];
      return { kind: "RC 벽체", figCol: true, name: m.name, size: this.size(m), loaded: this.hasLoad(m), ok: R.ok, maxRatio: R.maxRatio,
        info: [["기준", "KDS 14 20 : 2022 (KDS 41 20 00)"], ["재료", `fck ${m.fck} · fy ${m.fy} MPa`], ["단면", `길이 ${m.lw} × 두께 ${m.t} mm · 높이 ${m.hw} mm · 피복 ${m.cc} mm`],
          ["배근", `${figLines(m)[0]} · 단부 ${endText(m)}`], ["종류 · 계수", `${KINDS[m.kind]} · φv ${f2(m.phiV)} · ρv ${R.rhoV.toFixed(4)} · ρh ${R.rhoH.toFixed(4)}`]],
        figs: [{ label: "위에서 본 단면", svg: secSvg(m, pdf ? 420 : 330, pdf ? 130 : 120), lines: figLines(m) }],
        tables, warns: R.warn, foot: "벽체 KDS 14 20 72, 축력 · 휨 KDS 14 20 20, 전단 KDS 14 20 22" + (m.kind === "spc" ? ", 내진 KDS 14 20 80" : "") + " (앱에서 새로 만든 식 — 값 확인 필요)" };
    },
    quick(m, R) {
      const cs = R.cases.filter((c) => c.used).length ? R.cases.filter((c) => c.used) : [R.cases[0]], head = cs.map((c) => `LC${c.no}`);
      return { tables: [
        { title: "검토비 (필요 / 설계강도)", head, rows: [["축력"].concat(cs.map((c) => RV.ratioCell(c.pRatio, undefined, 2))), ["면내 휨"].concat(cs.map((c) => RV.ratioCell(c.ratioM, undefined, 2))), ["면내 전단"].concat(cs.map((c) => RV.ratioCell(c.ratioV, undefined, 2)))] },
        { title: "설계강도", head, note: "kN, kN·m", rows: [["φPn,max"].concat(cs.map(() => ({ t: R.pmax.toFixed(0), st: "cap" }))), ["φMn"].concat(cs.map((c) => ({ t: c.phiMn.toFixed(0), st: "cap" }))), ["φVn"].concat(cs.map(() => ({ t: R.phiVn.toFixed(0), st: "cap" })))] },
      ], detail: cs.map((c) => `<b>LC${c.no}</b>: c ${c.c.toFixed(0)} mm · εt ${c.epsT.toFixed(4)} · φ ${c.phi.toFixed(3)} · 연단 응력 ${c.sig.toFixed(1)} MPa<br>`).join("")
        + `d = 0.8lw = ${R.d.toFixed(0)} mm · φVc ${R.phiVc.toFixed(0)} · φVs ${R.phiVs.toFixed(0)} kN · ρv ${R.rhoV.toFixed(4)} · ρh ${R.rhoH.toFixed(4)}` };
    },
  });
})();
