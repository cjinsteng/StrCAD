// StrCAD 부재검토 — RC 보 보강 검토 화면.  계산은 calc_bstr.js (BSTR), 틀은 app.js, 공용 도구는 rv.js
//   ① 재료 ② 단면(단면 · 지금 있는 배근) ③ 보강(밑면 휨 보강 · 측면 전단 보강) ④ 하중(보강 뒤 Mu · Vu, 보강할 때 실려 있는 M0, 보강 한계 모멘트)
"use strict";
(function () {
  const { esc, f2, range } = RV;
  const FT = { none: "없음", cfs: "탄소섬유시트", cfp: "탄소섬유판", plate: "강판" }, ST = { none: "없음", u: "U자 감기", side: "양면 붙임", wrap: "완전 감기", plate: "강판 양면" };
  // 종류를 바꿀 때 넣는 기본 값 [두께, 탄성계수, 강도]
  const FDEF = { cfs: [0.167, 235000, 3400], cfp: [1.2, 165000, 2800], plate: [6, 205000, 275] }, SDEF = { u: [0.167, 235000, 3400], side: [0.167, 235000, 3400], wrap: [0.167, 235000, 3400], plate: [4.5, 205000, 275] };
  const args = (m) => Object.assign({}, m);
  const fOn = (m) => m.ft !== "none", sOn = (m) => m.st !== "none", fFrp = (m) => fOn(m) && m.ft !== "plate", sFrp = (m) => sOn(m) && m.st !== "plate";
  const fText = (m) => (!fOn(m) ? "휨 보강 없음" : m.ft === "plate" ? `강판 ${m.fw} × ${m.ftk}t` : `${FT[m.ft]} 폭 ${m.fw} × ${m.fn}겹`);
  const sText = (m) => (!sOn(m) ? "전단 보강 없음" : m.st === "plate" ? `강판 ${m.sw} × ${m.stk}t @${m.ss}` : `${ST[m.st]} 폭 ${m.sw} @${m.ss} × ${m.sn}겹`);

  // 단면 그림: 기존 철근(검정) · 밑면 휨 보강재(빨강) · 측면 전단 보강재(파랑)
  function secSvg(m, w, h) {
    const ml = 30, mb = 26, sc = Math.min((w - ml - 14) / m.b, (h - mb - 10) / m.h), W = m.b * sc, H = m.h * sc, x0 = ml + (w - ml - 14 - W) / 2, y0 = 5, c = m.cc * sc, db = BEAM.BARS[m.bb][0], ds = BEAM.BARS[m.vb][0];
    let o = `<rect x="${x0}" y="${y0}" width="${W}" height="${H}" fill="#F6F7FA" stroke="#1C2433" stroke-width="2"></rect><rect x="${x0 + c}" y="${y0 + c}" width="${W - 2 * c}" height="${H - 2 * c}" rx="3" fill="none" stroke="#5F6B80" stroke-width="1.3"></rect>`;
    const xl = x0 + (m.cc + ds + db / 2) * sc, xr = x0 + W - (m.cc + ds + db / 2) * sc, yb = y0 + H - (m.cc + ds + db / 2) * sc, rr = Math.max(db * sc / 2, 2.3);
    for (let i = 0; i < m.bn; i++) o += `<circle cx="${(m.bn > 1 ? xl + (xr - xl) * i / (m.bn - 1) : (xl + xr) / 2).toFixed(1)}" cy="${yb.toFixed(1)}" r="${rr.toFixed(1)}" fill="#14213D"></circle>`;
    for (const x of [xl, xr]) o += `<circle cx="${x.toFixed(1)}" cy="${(y0 + (m.cc + ds + db / 2) * sc).toFixed(1)}" r="${(rr * 0.8).toFixed(1)}" fill="#8A93A6"></circle>`;
    if (sOn(m)) {
      const top = m.st === "wrap" ? y0 - 3 : y0 + H * 0.12, d = `M${x0 - 3} ${top} V${y0 + H + 3}` + (m.st === "u" || m.st === "wrap" ? ` H${x0 + W + 3}` : ` M${x0 + W + 3} ${y0 + H + 3}`) + ` V${top}` + (m.st === "wrap" ? " Z" : "");
      o += `<path d="${d}" fill="none" stroke="#2F5BEA" stroke-width="3" stroke-linejoin="round"></path>`;
    }
    if (fOn(m)) { const fw = Math.min(m.fw, m.b) * sc, t = m.ft === "plate" ? 4.5 : 3; o += `<rect x="${(x0 + (W - fw) / 2).toFixed(1)}" y="${y0 + H + (sOn(m) && m.st !== "side" && m.st !== "plate" ? 5 : 1)}" width="${fw.toFixed(1)}" height="${t}" fill="#C2362B"></rect>`; }
    o += RV.dimH(x0, x0 + W, y0 + H + 14, m.b) + RV.dimV(x0 - 11, y0, y0 + H, m.h);
    return RV.svg(w, h, o, `보 단면 ${m.b} × ${m.h}, ${fText(m)}, ${sText(m)}`);
  }
  const lines = (m) => [`하부근 ${m.bn}-${m.bb} · 스터럽 ${m.vl}-${m.vb}@${m.vs}`, `<span style="color:#C2362B">■</span> ${fText(m)}`, `<span style="color:#2F5BEA">■</span> ${sText(m)}`];
  const rw = (label, sub, k, t, dim) => ({ label, sub, cells: [{ k, t, dim }] });

  RV.reg("bstr", {
    name: "RC 보 보강", short: "보 보강", desc: "강판 · 탄소섬유 휨 · 전단 보강", prefix: "BR", steps: ["① 재료", "② 단면", "③ 보강", "④ 하중"],
    create: () => ({ fck: 21, fy: 400, fys: 400, phiF: 0.85, phiV: 0.75, b: 400, h: 600, cc: 40, bn: 4, bb: "D22", vb: "D10", vl: 2, vs: 200,
      ft: "cfs", fw: 300, ftk: 0.167, fn: 2, fE: 235000, fFu: 3400, fCE: 0.95, st: "none", sw: 100, ss: 200, stk: 0.167, sn: 1, sE: 235000, sFu: 3400, sCE: 0.95, mu: 0, vu: 0, m0: 0, mlim: 0 }),
    norm() {},
    calc: (m) => BSTR.calc(args(m)),
    hasLoad: (m) => m.mu > 0 || m.vu > 0,
    size: (m) => `${m.b} × ${m.h}`,
    sums(m, R) { return [`fck ${m.fck} · SD${m.fy}`, `${m.b} × ${m.h} · ${m.bn}-${m.bb}`, `${fOn(m) ? FT[m.ft] : "휨 없음"} · ${sOn(m) ? ST[m.st] : "전단 없음"}`, this.hasLoad(m) ? `Mu ${m.mu} · Vu ${m.vu}` : "아직 없음"]; },
    panels: [
      (m) => RV.table(["값"], [RV.matRows.fck(m), RV.matRows.fy(m, "주근 fy", "지금 있는 하부근"), rw("스터럽 fys", "지금 있는 전단철근", "fys", `SD${m.fys}`), RV.matRows.phiF(m), RV.matRows.phiV(m)])
        + `<div class="rv-hint">지금 있는 보의 재료입니다. 오래된 건물은 코어 시험 등으로 확인한 강도를 넣어 주세요. 보강재 값은 ③ 보강에서 넣습니다.</div>`,
      (m) => RV.pics([{ svg: secSvg(m, 190, 200), title: "단면", lines: lines(m) }], false)
        + RV.table(["값"], [rw("이름", "", "name", esc(m.name)), rw("폭 b", "mm", "b", m.b), rw("춤 h", "mm", "h", m.h), rw("피복", "스터럽 바깥까지 mm", "cc", m.cc),
          rw("하부근", "지금 있는 인장철근 (1단으로 봄)", "bot", `${m.bn}-${m.bb}`), rw("스터럽", "지름 · leg 수 · 간격", "stir", `${m.vl}-${m.vb}@${m.vs}`)]),
      (m, R) => RV.pics([{ svg: secSvg(m, 190, 200), title: "보강 단면", lines: lines(m) }], false)
        + RV.table(["값"], [rw("휨 보강 종류", "보 밑면에 붙임", "ft", FT[m.ft])].concat(!fOn(m) ? [] : [rw("폭", "mm (보 폭 이하)", "fw", m.fw), rw(m.ft === "plate" ? "강판 두께" : "두께 (1겹)", "mm", "ftk", m.ftk)],
          fFrp(m) ? [rw("겹수", "", "fn", m.fn + "겹"), rw("탄성계수 Ef", "MPa", "fE", m.fE), rw("인장강도 ffu*", "제품 보증 값 MPa", "fFu", m.fFu), rw("환경계수 CE", "실내 0.95 · 실외 0.85", "fCE", f2(m.fCE))] : [], m.ft === "plate" ? [rw("강판 항복강도", "MPa", "fFu", m.fFu)] : []), "휨 보강 (밑면)")
        + RV.table(["값"], [rw("전단 보강 종류", "보 측면에 붙임", "st", ST[m.st])].concat(!sOn(m) ? [] : [rw("띠 폭", "mm", "sw", m.sw), rw("띠 간격", "중심 사이 mm (폭과 같으면 전면)", "ss", m.ss), rw(m.st === "plate" ? "강판 두께" : "두께 (1겹)", "mm", "stk", m.stk)],
          sFrp(m) ? [rw("겹수", "", "sn", m.sn + "겹"), rw("탄성계수 Ef", "MPa", "sE", m.sE), rw("인장강도 ffu*", "제품 보증 값 MPa", "sFu", m.sFu), rw("환경계수 CE", "실내 0.95 · 실외 0.85", "sCE", f2(m.sCE))] : [], m.st === "plate" ? [rw("강판 항복강도", "MPa", "sFu", m.sFu)] : []), "전단 보강 (측면)")
        + (R.error ? "" : `<div class="rv-hint">휨강도 φMn: 보강 전 ${R.base.phiMn.toFixed(0)} → 보강 뒤 ${R.after.phiMn.toFixed(0)} kN·m.  전단강도 φVn: ${R.phiVn0.toFixed(0)} → ${R.phiVn.toFixed(0)} kN.</div>`),
      (m, R) => RV.table(["값"], [rw("휨모멘트 Mu", "보강 뒤 계수하중 kN·m", "mu", m.mu || "0", !m.mu), rw("전단력 Vu", "보강 뒤 계수하중 kN", "vu", m.vu || "0", !m.vu),
        rw("보강할 때 모멘트 M0", "붙일 때 이미 실려 있는 모멘트 (보통 고정하중) kN·m", "m0", m.m0 || "0", !m.m0), rw("보강 한계 모멘트", "1.1MD + 0.75ML kN·m (0 = 검토 안 함)", "mlim", m.mlim || "0", !m.mlim)])
        + `<div class="rv-hint">정모멘트(아래가 늘어나는 쪽) 한 단면을 봅니다. M0 를 넣으면 보강재가 늦게 힘을 받는 것을 반영합니다. 보강 한계는 보강재가 불 등으로 없어져도 보가 무너지지 않는지 보는 값입니다.` + (R.error ? "" : ` 지금 보강 전 φMn ${R.base.phiMn.toFixed(0)} kN·m.`) + `</div>`,
    ],
    act: () => false,
    spec(m, key) {
      const ms = RV.matSpec(m, key); if (ms) return ms;
      const rail = (k, label, vals, fmt, direct, extra) => Object.assign({ t: "rail", label, vals, fmt, get: () => m[k], set: (v) => { m[k] = v; }, direct }, extra || {});
      switch (key) {
        case "b": return RV.dimSpec(m, "b", "폭 b (mm)", range(200, 1000, 50), "50 mm 씩");
        case "h": return RV.dimSpec(m, "h", "춤 h (mm)", range(300, 1500, 50), "50 mm 씩");
        case "cc": return RV.dimSpec(m, "cc", "피복 (mm)", [20, 30, 40, 50, 60], "스터럽 바깥까지");
        case "bot": return { title: "하부근 (지금 있는 것)", eds: [rail("bn", "개수", range(2, 12, 1), (v) => v + "개"), rail("bb", "지름", ["D13", "D16", "D19", "D22", "D25", "D29", "D32"])] };
        case "stir": return { title: "스터럽 (지금 있는 것)", eds: [rail("vb", "지름", ["D10", "D13", "D16"]), rail("vl", "leg 수", [2, 3, 4]), rail("vs", "간격 (mm)", RV.SPACINGS, undefined, { unit: "mm" })] };
        case "ft": return { title: "휨 보강 종류", eds: [{ t: "rail", wide: true, label: "보 밑면에 붙이는 재료", vals: ["none", "cfs", "cfp", "plate"], fmt: (v) => FT[v], get: () => m.ft, set: (v) => { if (v !== m.ft && FDEF[v]) { [m.ftk, m.fE, m.fFu] = FDEF[v]; if (v === "cfp") m.fn = 1; } m.ft = v; }, note: () => "종류를 바꾸면 두께 · 탄성계수 · 강도가 흔한 값으로 바뀝니다. 제품 값으로 고쳐 주세요." }] };
        case "fw": return RV.dimSpec(m, "fw", "휨 보강재 폭 (mm)", range(50, 600, 50), "보 폭 이하");
        case "ftk": return { title: "휨 보강재 두께 (mm)", eds: [rail("ftk", m.ft === "plate" ? "강판 두께" : "1겹 두께", m.ft === "plate" ? [4.5, 6, 9, 12] : m.ft === "cfp" ? [1.2, 1.4, 2.0] : [0.111, 0.167, 0.222, 0.333], undefined, { unit: "mm", max: 30 })] };
        case "fn": return { title: "휨 보강재 겹수", eds: [rail("fn", "겹수", [1, 2, 3, 4, 5], (v) => v + "겹")] };
        case "fE": return { title: "탄성계수 Ef (MPa)", eds: [rail("fE", "제품 값", [165000, 200000, 235000, 245000], undefined, { unit: "MPa" })] };
        case "fFu": return { title: m.ft === "plate" ? "강판 항복강도 (MPa)" : "인장강도 ffu* (MPa)", eds: [rail("fFu", m.ft === "plate" ? "강종" : "제품 보증 값", m.ft === "plate" ? [235, 275, 355] : [2400, 2800, 3400, 3900, 4900], undefined, { unit: "MPa" })] };
        case "fCE": return { title: "환경계수 CE", eds: [rail("fCE", "탄소섬유: 실내 0.95 · 실외 0.85 · 험한 곳 0.85", [0.85, 0.95, 1.0], f2, { unit: "", max: 1 })] };
        case "st": return { title: "전단 보강 종류", eds: [{ t: "rail", xwide: true, label: "보 측면에 붙이는 방법", vals: ["none", "u", "side", "wrap", "plate"], fmt: (v) => ST[v], get: () => m.st, set: (v) => { if (v !== m.st && SDEF[v] && (v === "plate") !== (m.st === "plate") || m.st === "none" && SDEF[v]) [m.stk, m.sE, m.sFu] = SDEF[v]; m.st = v; }, note: () => "U자 감기 = 양 측면과 밑면. 완전 감기 = 네 면 모두 (슬래브가 있으면 어렵습니다)." }] };
        case "sw": return RV.dimSpec(m, "sw", "전단 보강 띠 폭 (mm)", range(50, 500, 50), "띠 하나의 폭");
        case "ss": return RV.dimSpec(m, "ss", "전단 보강 띠 간격 (mm)", range(100, 600, 50), "중심 사이. 폭과 같으면 전면 붙임");
        case "stk": return { title: "전단 보강재 두께 (mm)", eds: [rail("stk", m.st === "plate" ? "강판 두께" : "1겹 두께", m.st === "plate" ? [3.2, 4.5, 6, 9] : [0.111, 0.167, 0.222, 0.333], undefined, { unit: "mm", max: 30 })] };
        case "sn": return { title: "전단 보강재 겹수", eds: [rail("sn", "겹수", [1, 2, 3], (v) => v + "겹")] };
        case "sE": return { title: "탄성계수 Ef (MPa)", eds: [rail("sE", "제품 값", [165000, 200000, 235000, 245000], undefined, { unit: "MPa" })] };
        case "sFu": return { title: m.st === "plate" ? "강판 항복강도 (MPa)" : "인장강도 ffu* (MPa)", eds: [rail("sFu", m.st === "plate" ? "강종" : "제품 보증 값", m.st === "plate" ? [235, 275, 355] : [2400, 2800, 3400, 3900, 4900], undefined, { unit: "MPa" })] };
        case "sCE": return { title: "환경계수 CE", eds: [rail("sCE", "탄소섬유: 실내 0.95 · 실외 0.85", [0.85, 0.95, 1.0], f2, { unit: "", max: 1 })] };
        case "mu": return RV.numSpec("휨모멘트 Mu (보강 뒤)", "kN·m", () => m.mu, (v) => { m.mu = v; });
        case "vu": return RV.numSpec("전단력 Vu (보강 뒤)", "kN", () => m.vu, (v) => { m.vu = v; });
        case "m0": return RV.numSpec("보강할 때 실려 있는 모멘트 M0", "kN·m", () => m.m0, (v) => { m.m0 = v; });
        case "mlim": return RV.numSpec("보강 한계 모멘트 1.1MD + 0.75ML", "kN·m", () => m.mlim, (v) => { m.mlim = v; });
      }
      return null;
    },
    report(m, R, pdf) {
      const ld = this.hasLoad(m), F = R.F, V = R.V, b0 = R.base, a = R.after, cap = (t) => ({ t, st: "cap" });
      const tables = [
        { title: "휨 강도 (정모멘트)", left: 1, head: ["항목", "보강 전", "보강 뒤"], w: [46, 27, 27], rows: [
          ["중립축 c <small>mm</small>", b0.c.toFixed(1), a.c.toFixed(1)], ["철근 변형률 εs", b0.epsS.toFixed(4), a.epsS.toFixed(4)], ["콘크리트 변형률 εc", b0.epsC.toFixed(4), a.epsC.toFixed(4)],
          ["강도를 정하는 것", b0.mode, a.mode], ["Mn <small>kN·m</small>", b0.mn.toFixed(1), a.mn.toFixed(1)], ["φ", b0.phi.toFixed(3), a.phi.toFixed(3)], ["φMn <small>kN·m</small>", cap(b0.phiMn.toFixed(1)), cap(a.phiMn.toFixed(1))],
          ["Mu <small>kN·m</small>", ld ? m.mu : "–", ld ? m.mu : "–"], ["검토비 Mu / φMn", RV.ratioCell(R.rM0), RV.ratioCell(R.rM)]] },
        { title: "전단 강도", left: 1, head: ["항목", "보강 전", "보강 뒤"], w: [46, 27, 27], rows: [
          ["콘크리트 Vc <small>kN</small>", R.vc.toFixed(1), R.vc.toFixed(1)], ["스터럽 Vs <small>kN</small>", R.vs.toFixed(1), R.vs.toFixed(1)], [`보강재 ψf·Vf <small>kN</small>`, "–", V ? `${R.psiV} × ${R.vf.toFixed(1)}` : "–"],
          ["φVn <small>kN</small>", cap(R.phiVn0.toFixed(1)), cap(R.phiVn.toFixed(1))], ["Vu <small>kN</small>", ld ? m.vu : "–", ld ? m.vu : "–"], ["검토비 Vu / φVn", RV.ratioCell(R.rV0), RV.ratioCell(R.rV)]] }];
      if (F) tables.push({ title: "휨 보강재 값", left: 1, head: ["항목", "값"], w: [60, 40], rows: [["단면적 Af <small>mm²</small>", F.af.toFixed(1)], [F.plate ? "항복강도 <small>MPa</small>" : "설계 인장강도 ffu = CE·ffu* <small>MPa</small>", F.ffu.toFixed(0)]].concat(
        F.plate ? [] : [["파단 변형률 εfu", F.efu.toFixed(5)], ["부착 한계 변형률 εfd", F.efd.toFixed(5)]], [["보강할 때 이미 있는 변형률 εbi", F.ebi.toFixed(5)], ["보강재 변형률 εfe · 응력 ffe <small>MPa</small>", `${a.epsF.toFixed(5)} · ${a.ff.toFixed(0)}`], ["강도 저감 ψf", F.psi.toFixed(2)]]) });
      if (V) tables.push({ title: "전단 보강재 값", left: 1, head: ["항목", "값"], w: [60, 40], rows: [["단면적 Afv = 2·n·tf·wf <small>mm²</small>", V.afv.toFixed(1)], ["유효 높이 dfv · 간격 sf <small>mm</small>", `${V.dfv.toFixed(0)} · ${V.sf}`]].concat(
        V.plate || m.st === "wrap" ? [] : [["유효 부착 길이 Le <small>mm</small>", V.le.toFixed(1)], ["부착 저감 κv", V.kv.toFixed(3)]], [["유효 변형률 εfe · 응력 ffe <small>MPa</small>", `${V.efe.toFixed(5)} · ${(V.efe * V.ef).toFixed(0)}`], ["Vf <small>kN</small>", V.vf.toFixed(1)]]) });
      if (R.checks.length) tables.push(RV.checksTable(R.checks, "보강 검토"));
      return { kind: "RC 보 보강 검토", name: m.name, size: this.size(m), loaded: ld, ok: R.ok, maxRatio: ld ? R.maxRatio : 0,
        info: [["기준", "KDS 14 20 : 2022 · ACI 440.2R-17 (FRP 보강)"], ["재료", `fck ${m.fck} · fy ${m.fy} · fys ${m.fys} MPa · φf ${f2(m.phiF)} · φv ${f2(m.phiV)}`], ["단면 · 배근", `${m.b} × ${m.h} mm · 피복 ${m.cc} · 하부 ${m.bn}-${m.bb} · 스터럽 ${m.vl}-${m.vb}@${m.vs} · d ${R.d.toFixed(1)}`],
          ["휨 보강", fOn(m) ? fText(m) + (fFrp(m) ? ` · 두께 ${m.ftk} · Ef ${m.fE} · ffu* ${m.fFu} · CE ${f2(m.fCE)}` : ` · fy ${m.fFu}`) : "없음"], ["전단 보강", sOn(m) ? sText(m) + (sFrp(m) ? ` · 두께 ${m.stk} · Ef ${m.sE} · ffu* ${m.sFu} · CE ${f2(m.sCE)}` : ` · fy ${m.sFu}`) : "없음"],
          ["하중", ld ? `Mu ${m.mu} kN·m · Vu ${m.vu} kN · M0 ${m.m0} kN·m` + (m.mlim ? ` · 보강 한계 ${m.mlim} kN·m` : "") : "아직 없음"]],
        figs: [{ label: "단면", svg: secSvg(m, pdf ? 190 : 180, pdf ? 200 : 190), lines: lines(m) }], tables, warns: ld ? R.warn : [],
        foot: "PC 프로그램에 없는 검토라 앱에서 새로 만든 식입니다 (탄소섬유는 ACI 440.2R 방법). 정착 · 박리 · 사용성 · 내화는 따로 확인해야 합니다." };
    },
    quick(m, R) {
      return { tables: [{ title: "검토비 (보강 뒤)", head: ["값"], rows: [["휨 Mu / φMn", RV.ratioCell(R.rM, undefined, 2)], ["전단 Vu / φVn", RV.ratioCell(R.rV, undefined, 2)]] },
        { title: "설계강도 (전 → 뒤)", head: ["값"], rows: [["φMn kN·m", { t: `${R.base.phiMn.toFixed(0)} → ${R.after.phiMn.toFixed(0)}`, st: "cap" }], ["φVn kN", { t: `${R.phiVn0.toFixed(0)} → ${R.phiVn.toFixed(0)}`, st: "cap" }]] }],
        detail: `${fText(m)}<br>${sText(m)}<br>강도를 정하는 것: ${R.after.mode}` };
    },
  });
})();
