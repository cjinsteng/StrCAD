// StrCAD 부재검토 — RC 기초 화면 (형식: 지내력기초 / 파일기초 — ② 형식에서 고름, m.ftype) (재료 · 형식 · 배근 · 하중 · 검토서).  계산은 calc_found.js (FOUND), 틀은 app.js, 공용 도구는 rv.js
//   B = 가로(X) 길이, L = 세로(Y) 길이. 모멘트는 가로(X) 방향으로 작용.  사용하중(지내력) 과 계수하중(전단 · 휨) 을 따로 넣음
"use strict";
(function () {
  const { esc, f2, range } = RV;
  const DEF = { phiF: 0.85, phiV: 0.75, ftype: "soil", dp: 400, npx: 2, npy: 2, spx: 1200, spy: 1200, ra: 600 };
  const FT = { soil: "지내력기초", pile: "파일기초" }, isPile = (m) => m.ftype === "pile";

  // 기초 평면: 기초판 · 기둥 · 뚫림 전단 위험단면(점선) · 철근(가는 선) · 치수
  function planSvg(m, R, w, h) {
    const ml = 32, mb = 26, sc = Math.min((w - ml - 8) / m.B, (h - mb - 8) / m.L), W = m.B * sc, H = m.L * sc, x0 = ml + (w - ml - 8 - W) / 2, y0 = 4 + (h - mb - 8 - H) / 2, cx = x0 + W / 2, cy = y0 + H / 2;
    let o = `<rect x="${x0}" y="${y0}" width="${W}" height="${H}" fill="#F6F7FA" stroke="#1C2433" stroke-width="2"></rect>`;
    const nx = Math.min(Math.floor(m.L / m.xs), 40), ny = Math.min(Math.floor(m.B / m.ys), 40);
    for (let i = 0; i <= nx; i++) { const y = y0 + (m.L - nx * m.xs) / 2 * sc + i * m.xs * sc; o += `<line x1="${x0 + 4}" y1="${y.toFixed(1)}" x2="${x0 + W - 4}" y2="${y.toFixed(1)}" stroke="#2F5BEA" stroke-width="0.8" opacity="0.55"></line>`; }
    for (let i = 0; i <= ny; i++) { const x = x0 + (m.B - ny * m.ys) / 2 * sc + i * m.ys * sc; o += `<line x1="${x.toFixed(1)}" y1="${y0 + 4}" x2="${x.toFixed(1)}" y2="${y0 + H - 4}" stroke="#14213D" stroke-width="0.8" opacity="0.4"></line>`; }
    if (isPile(m)) for (let j = 0; j < m.npy; j++) for (let i = 0; i < m.npx; i++) o += `<circle cx="${(cx + (i - (m.npx - 1) / 2) * m.spx * sc).toFixed(1)}" cy="${(cy + (j - (m.npy - 1) / 2) * m.spy * sc).toFixed(1)}" r="${(m.dp * sc / 2).toFixed(1)}" fill="#FFF7E6" stroke="#B45309" stroke-width="1.5"></circle>`;
    const d = R && !R.error ? R.d : m.h - m.cc - 20, pw = (m.cx + d) * sc, ph = (m.cy + d) * sc;
    o += `<rect x="${cx - pw / 2}" y="${cy - ph / 2}" width="${pw}" height="${ph}" fill="none" stroke="#C2362B" stroke-width="1.2" stroke-dasharray="4 3"></rect>`
      + `<rect x="${cx - m.cx * sc / 2}" y="${cy - m.cy * sc / 2}" width="${m.cx * sc}" height="${m.cy * sc}" fill="#5F6B80" stroke="#1C2433" stroke-width="1.5"></rect>`
      + RV.dimH(x0, x0 + W, y0 + H + 10, `B ${m.B}`) + RV.dimV(x0 - 10, y0, y0 + H, `L ${m.L}`);
    return RV.svg(w, h, o, `기초 평면 ${m.B} × ${m.L}`);
  }
  const figLines = (m) => [`X 방향 ${m.xb}@${m.xs} · Y 방향 ${m.yb}@${m.ys}`, `두께 ${m.h} · 기둥 ${m.cx} × ${m.cy}`].concat(isPile(m) ? [`말뚝 Ø${m.dp} · ${m.npx} × ${m.npy} = ${m.npx * m.npy}개`] : []);
  const pileRows = (m) => [{ label: "말뚝 지름", sub: "mm", cells: [{ k: "dp", t: m.dp }] }, { label: "가로 줄 수", sub: "X 방향 개수", cells: [{ k: "npx", t: m.npx }] }, { label: "세로 줄 수", sub: "Y 방향 개수", cells: [{ k: "npy", t: m.npy }] },
    { label: "가로 간격", sub: "X 방향 mm", cells: [{ k: "spx", t: m.spx, dim: m.npx < 2 }] }, { label: "세로 간격", sub: "Y 방향 mm", cells: [{ k: "spy", t: m.spy, dim: m.npy < 2 }] }];

  RV.reg("found", {
    name: "RC 기초", short: "기초", desc: "지내력기초 · 파일기초", prefix: "F", listNg: true,
    create: () => Object.assign({ fck: 24, fy: 400, B: 2500, L: 2500, h: 600, cc: 80, cx: 500, cy: 500, xb: "D19", xs: 200, yb: "D19", ys: 200, qa: 200, self: true, ps: 0, ms: 0, pu: 0, mu: 0 }, DEF),
    norm(m) { for (const k in DEF) if (m[k] === undefined) m[k] = DEF[k]; },
    calc: (m) => FOUND.calc(m),
    hasLoad: (m) => m.ps > 0 || m.pu > 0,
    size: (m) => `${m.B} × ${m.L} × ${m.h}` + (isPile(m) ? ` · 말뚝 ${m.npx * m.npy}개` : ""),
    sums(m, R) { return [`fck ${m.fck} · SD${m.fy}`, `${m.B} × ${m.L} · t ${m.h}`, `${m.xb}@${m.xs} · ${m.yb}@${m.ys}`, this.hasLoad(m) ? `P ${m.ps} · Pu ${m.pu}` : "아직 없음"]; },
    panels: [
      (m) => RV.table(["값"], [RV.matRows.fck(m), RV.matRows.fy(m, "철근 fy"), RV.matRows.phiF(m), RV.matRows.phiV(m)]),
      (m, R) => `<div class="rv-pics">${["soil", "pile"].map((k) => `<button class="rv-pic${m.ftype === k ? " on" : ""}" data-set="ftype" data-v="${k}" style="min-height:56px"><span class="t"><b>${FT[k]}</b><span>${k === "soil" ? "땅이 직접 받침" : "말뚝이 받침"}</span></span></button>`).join("")}</div>`
        + RV.pics([{ svg: planSvg(m, R, 180, 170), title: "평면", lines: ["빨간 점선 = 뚫림 전단 위험단면", "모멘트는 가로(X) 방향"].concat(isPile(m) ? ["주황 원 = 말뚝"] : []) }], false)
        + RV.table(["값"], [{ label: "이름", cells: [{ k: "name", t: esc(m.name) }] }, { label: "가로 B", sub: "X 방향 mm", cells: [{ k: "B", t: m.B }] }, { label: "세로 L", sub: "Y 방향 mm", cells: [{ k: "L", t: m.L }] },
          { label: "두께 h", sub: "mm", cells: [{ k: "h", t: m.h }] }, { label: "피복", sub: isPile(m) ? "말뚝 머리 묻힘 포함 mm" : "아래 철근 바깥까지 mm", cells: [{ k: "cc", t: m.cc }] },
          { label: "기둥 가로 cx", sub: "mm", cells: [{ k: "cx", t: m.cx }] }, { label: "기둥 세로 cy", sub: "mm", cells: [{ k: "cy", t: m.cy }] }].concat(isPile(m) ? pileRows(m) : [])),
      (m, R) => RV.pics([{ svg: planSvg(m, R, 180, 170), title: "하부근", lines: figLines(m) }], false)
        + RV.table(["값"], [{ label: "X 방향 하부근", sub: "가로로 놓는 철근 (아래층)", cells: [{ k: "xbar", t: `${m.xb}@${m.xs}` }] }, { label: "Y 방향 하부근", sub: "세로로 놓는 철근 (위층)", cells: [{ k: "ybar", t: `${m.yb}@${m.ys}` }] }]),
      (m, R) => RV.table(["값"], [isPile(m) ? { label: "말뚝 허용지지력", sub: "1개당 kN", cells: [{ k: "ra", t: m.ra }] } : { label: "허용지내력", sub: "kN/m²", cells: [{ k: "qa", t: m.qa }] },
        { label: "기초 자중", sub: isPile(m) ? "말뚝 반력 검토에 더하기" : "지내력 검토에 더하기", cells: [{ k: "self", t: m.self ? `포함 (${R.error ? "–" : R.bearing.W.toFixed(0)} kN)` : "넣지 않음" }] },
        { label: "사용하중 P", sub: isPile(m) ? "말뚝 반력 검토 kN" : "지내력 검토 kN", cells: [{ k: "ps", t: m.ps || "0", dim: !m.ps }] }, { label: "사용하중 M", sub: "가로(X) 방향 kN·m", cells: [{ k: "ms", t: m.ms || "0", dim: !m.ms }] },
        { label: "계수하중 Pu", sub: "전단 · 휨 검토 kN", cells: [{ k: "pu", t: m.pu || "0", dim: !m.pu }] }, { label: "계수하중 Mu", sub: "가로(X) 방향 kN·m", cells: [{ k: "mu", t: m.mu || "0", dim: !m.mu }] }])
        + `<div class="rv-hint">${isPile(m) ? "말뚝 반력" : "지내력"}은 사용하중으로, 전단 · 휨은 계수하중으로 검토합니다. 계수하중에는 기초 자중을 넣지 않습니다.${m.pu > 0 && !R.error ? `<br>계수하중 ${isPile(m) ? "말뚝 반력" : "접지압"}: ${R.quMax.toFixed(0)} ~ ${R.quMin.toFixed(0)} ${isPile(m) ? "kN" : "kN/m²"}` : ""}</div>`,
    ],
    act(m, d) { if (d.set === "ftype" && FT[d.v]) { if (m.ftype !== d.v && d.v === "pile" && m.cc < 150) m.cc = 150; if (m.ftype !== d.v && d.v === "soil" && m.cc > 100) m.cc = 80; m.ftype = d.v; return true; } return false; },
    spec(m, key) {
      const ms = RV.matSpec(m, key); if (ms) return ms;
      switch (key) {
        case "dp": return RV.dimSpec(m, "dp", "말뚝 지름 (mm)", [300, 350, 400, 450, 500, 600, 800, 1000], "");
        case "npx": return { title: "가로(X) 줄 수", eds: [{ t: "rail", label: "X 방향 말뚝 개수", vals: range(1, 8, 1), get: () => m.npx, set: (v) => { m.npx = v; } }] };
        case "npy": return { title: "세로(Y) 줄 수", eds: [{ t: "rail", label: "Y 방향 말뚝 개수", vals: range(1, 8, 1), get: () => m.npy, set: (v) => { m.npy = v; } }] };
        case "spx": return RV.dimSpec(m, "spx", "가로(X) 말뚝 간격 (mm)", range(600, 3000, 100), "보통 지름의 2.5 배 이상");
        case "spy": return RV.dimSpec(m, "spy", "세로(Y) 말뚝 간격 (mm)", range(600, 3000, 100), "보통 지름의 2.5 배 이상");
        case "ra": return RV.numSpec("말뚝 허용지지력 (1개당)", "kN", () => m.ra, (v) => { m.ra = v; });
        case "B": return RV.dimSpec(m, "B", "가로 B (mm)", range(1000, 6000, 100), "100 mm 씩");
        case "L": return RV.dimSpec(m, "L", "세로 L (mm)", range(1000, 6000, 100), "100 mm 씩");
        case "h": return RV.dimSpec(m, "h", "두께 h (mm)", range(300, 1500, 50), "50 mm 씩");
        case "cc": return RV.dimSpec(m, "cc", "피복 (mm)", [50, 60, 75, 80, 100, 120, 150, 180, 200, 250], isPile(m) ? "기초 밑면에서 아래 철근 바깥까지 (말뚝 머리 묻힘 포함)" : "아래 철근 바깥까지");
        case "cx": return RV.dimSpec(m, "cx", "기둥 가로 cx (mm)", range(200, 1500, 50), "50 mm 씩");
        case "cy": return RV.dimSpec(m, "cy", "기둥 세로 cy (mm)", range(200, 1500, 50), "50 mm 씩");
        case "xbar": return RV.barSpec("X 방향 하부근", m, "xb", "xs", ["D13", "D16", "D19", "D22", "D25", "D29"], [{ t: "Y 방향에도 같게", fn: () => { m.yb = m.xb; m.ys = m.xs; STR.toast("같게 넣었습니다"); } }]);
        case "ybar": return RV.barSpec("Y 방향 하부근", m, "yb", "ys", ["D13", "D16", "D19", "D22", "D25", "D29"], [{ t: "X 방향에도 같게", fn: () => { m.xb = m.yb; m.xs = m.ys; STR.toast("같게 넣었습니다"); } }]);
        case "qa": return RV.dimSpec(m, "qa", "허용지내력 (kN/m²)", [100, 150, 200, 250, 300, 400, 500, 600], "", "kN/m²");
        case "self": return { title: "기초 자중", eds: [{ t: "rail", wide: true, label: "지내력 검토에 더할지 (콘크리트 24 kN/m³)", vals: [true, false], fmt: (v) => (v ? "포함" : "넣지 않음"), get: () => m.self, set: (v) => { m.self = v; } }] };
        case "ps": return RV.numSpec("사용하중 P (기둥 축력)", "kN", () => m.ps, (v) => { m.ps = v; });
        case "ms": return RV.numSpec("사용하중 M (가로 X 방향)", "kN·m", () => m.ms, (v) => { m.ms = v; });
        case "pu": return RV.numSpec("계수하중 Pu", "kN", () => m.pu, (v) => { m.pu = v; });
        case "mu": return RV.numSpec("계수하중 Mu (가로 X 방향)", "kN·m", () => m.mu, (v) => { m.mu = v; });
      }
      return null;
    },
    report(m, R, pdf) {
      const b = R.bearing, pile = !!R.pile, sh = R.shear.concat([R.punch]);
      const tables = [
        pile ? { title: "말뚝 반력 (사용하중)", left: 1, head: ["항목", "값"], w: [60, 40], rows: [["축력 P" + (m.self ? ` (자중 ${b.W.toFixed(0)} kN 포함)` : "") + " <small>kN</small>", b.P.toFixed(1)], ["말뚝 수", `${R.n}개 (${m.npx} × ${m.npy})`],
          ["가장 큰 반력 <small>kN</small>", b.qmax.toFixed(1)], ["가장 작은 반력 <small>kN</small>", b.qmin.toFixed(1)], ["허용지지력 <small>kN</small>", `${m.ra}`], ["검토비 반력 / 허용지지력", RV.ratioCell(m.ps > 0 ? b.ratio : 0, b.ok)],
          ["계수하중 반력 (가장 큼 ~ 작음) <small>kN</small>", `${R.ruMax.toFixed(1)} ~ ${R.ruMin.toFixed(1)}`]] } :
        { title: "지내력 (사용하중)", left: 1, head: ["항목", "값"], w: [60, 40], rows: [["축력 P" + (m.self ? ` (자중 ${b.W.toFixed(0)} kN 포함)` : "") + " <small>kN</small>", b.P.toFixed(1)], ["편심 e = M / P <small>mm</small>", (b.e * 1000).toFixed(0)],
          ["최대 접지압 <small>kN/m²</small>", isFinite(b.qmax) ? b.qmax.toFixed(1) : "넘어짐"], ["최소 접지압 <small>kN/m²</small>", b.qmin.toFixed(1)], ["허용지내력 <small>kN/m²</small>", `${m.qa}`], ["검토비 접지압 / 허용지내력", RV.ratioCell(m.ps > 0 ? b.ratio : 0, b.ok)]] },
        { title: "휨 강도 (기둥 면)", head: ["", "X 방향", "Y 방향"], rows: [["Mu <small>kN·m</small>"].concat(R.flex.map((f) => f.mu.toFixed(1))), ["배근"].concat(R.flex.map((f) => `${f.bar}@${f.sp}`)), ["철근량 As <small>mm²</small>"].concat(R.flex.map((f) => f.as.toFixed(0))),
          ["유효깊이 d <small>mm</small>"].concat(R.flex.map((f) => f.d.toFixed(0))), ["설계강도 φMn <small>kN·m</small>"].concat(R.flex.map((f) => f.phiMn.toFixed(1))), ["검토비 Mu / φMn"].concat(R.flex.map((f) => RV.ratioCell(f.ratio, f.ratio <= 1 + 1e-9)))] },
        { title: "전단 강도", head: ["", "1방향 X", "1방향 Y", "뚫림(2방향)"], w: [34, 22, 22, 22], rows: [["Vu <small>kN</small>"].concat(sh.map((s) => s.vu.toFixed(1))), ["유효깊이 d <small>mm</small>"].concat(sh.map((s) => s.d.toFixed(0))), ["φVc <small>kN</small>"].concat(sh.map((s) => s.phiVc.toFixed(1))),
          ["검토비 Vu / φVc"].concat(sh.map((s) => RV.ratioCell(s.ratio, s.ok))), null, ["뚫림: 위험단면 둘레 b0 <small>mm</small>", "", "", R.punch.b0.toFixed(0)], ["뚫림: vc <small>MPa</small> (ks · kbo · cu/d)", "", "", `${R.punch.vc.toFixed(3)} (${R.punch.ks.toFixed(2)} · ${R.punch.kbo.toFixed(2)} · ${R.punch.cuD.toFixed(3)})`],
          ["참고: 예전 식 φ(1/3)√fck·b0·d <small>kN</small>", "", "", R.punch.old.toFixed(0)]] },
      ];
      if (pile) { const q = R.pilePunch; tables.push({ title: "말뚝 하나의 뚫림 전단", left: 1, head: ["항목", "값"], w: [60, 40], rows: [["Vu = 가장 큰 말뚝 반력 <small>kN</small>", q.vu.toFixed(1)], [`위험단면 둘레 b0 <small>mm</small> (${q.corner ? "모서리: 가장자리까지" : "원 둘레"})`, q.b0.toFixed(0)],
        ["vc <small>MPa</small>", q.vc.toFixed(3)], ["φVc <small>kN</small>", q.phiVc.toFixed(1)], ["검토비 Vu / φVc", RV.ratioCell(q.ratio, q.ok)]] }); }
      tables.push(RV.checksTable(R.checks));
      return { kind: pile ? "RC 파일기초" : "RC 지내력기초 (독립기초)", name: m.name, size: this.size(m), loaded: this.hasLoad(m), ok: R.ok, maxRatio: R.maxRatio,
        info: [["기준", "KDS 14 20 : 2022 (KDS 41 20 00)"], ["재료", `fck ${m.fck} · fy ${m.fy} MPa`], ["기초판", `${m.B} × ${m.L} × 두께 ${m.h} mm · 피복 ${m.cc} mm · 기둥 ${m.cx} × ${m.cy}`],
          ["하중", `사용 P ${m.ps} kN · M ${m.ms} kN·m / 계수 Pu ${m.pu} kN · Mu ${m.mu} kN·m`], ["계수", `φf ${f2(m.phiF)} · φv ${f2(m.phiV)} · ` + (pile ? `말뚝 Ø${m.dp} ${m.npx} × ${m.npy} (간격 ${m.spx} · ${m.spy}) · 허용지지력 ${m.ra} kN` : `허용지내력 ${m.qa} kN/m²`)]],
        figs: [{ label: "평면", svg: planSvg(m, R, pdf ? 170 : 160, pdf ? 170 : 160), lines: figLines(m) }],
        tables, warns: R.warn, foot: "기초판 KDS 14 20 70, 휨 KDS 14 20 20, 전단 · 뚫림 전단 KDS 14 20 22 (앱에서 새로 만든 식 — 값 확인 필요)" + (pile ? ". 말뚝 자체(재료 · 지반)와 말뚝 머리 보강, 깊은 기초판의 스트럿-타이 검토는 따로 해야 합니다." : "") };
    },
    quick(m, R) {
      const sh = R.shear.concat([R.punch]);
      return { tables: [
        { title: "검토비 (필요 / 강도)", head: ["값"], rows: [[R.pile ? "말뚝 반력" : "지내력", RV.ratioCell(m.ps > 0 ? R.bearing.ratio : 0, R.bearing.ok, 2)], ["휨 X", RV.ratioCell(R.flex[0].ratio, undefined, 2)], ["휨 Y", RV.ratioCell(R.flex[1].ratio, undefined, 2)],
          ["1방향 전단 X", RV.ratioCell(sh[0].ratio, sh[0].ok, 2)], ["1방향 전단 Y", RV.ratioCell(sh[1].ratio, sh[1].ok, 2)], ["뚫림 전단", RV.ratioCell(sh[2].ratio, sh[2].ok, 2)]].concat(R.pile ? [["말뚝 뚫림", RV.ratioCell(R.pilePunch.ratio, R.pilePunch.ok, 2)]] : []) },
        { title: "설계강도", head: ["값"], note: "kN·m, kN, kN/m²", rows: [["φMn X · Y", { t: `${R.flex[0].phiMn.toFixed(0)} · ${R.flex[1].phiMn.toFixed(0)}`, st: "cap" }], ["φVc X · Y", { t: `${sh[0].phiVc.toFixed(0)} · ${sh[1].phiVc.toFixed(0)}`, st: "cap" }], ["뚫림 φVc", { t: sh[2].phiVc.toFixed(0), st: "cap" }],
          [R.pile ? "말뚝 반력" : "접지압", { t: isFinite(R.bearing.qmax) ? R.bearing.qmax.toFixed(0) : "–", st: "cap" }]] },
      ], detail: `d: X ${R.dx.toFixed(0)} · Y ${R.dy.toFixed(0)} · 평균 ${R.d.toFixed(0)} mm<br>뚫림: b0 ${R.punch.b0.toFixed(0)} mm · ρ ${R.punch.rho.toFixed(4)} · ks ${R.punch.ks.toFixed(2)} · kbo ${R.punch.kbo.toFixed(2)} · cotψ ${R.punch.cot.toFixed(2)} · cu/d ${R.punch.cuD.toFixed(3)} · vc ${R.punch.vc.toFixed(3)} MPa<br>계수 ${R.pile ? "말뚝 반력" : "접지압"} ${R.quMax.toFixed(0)} ~ ${R.quMin.toFixed(0)} ${R.pile ? "kN" : "kN/m²"}` };
    },
  });
})();
