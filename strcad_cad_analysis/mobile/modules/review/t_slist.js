// StrCAD 부재검토 — RC 슬래브 리스트 화면.  계산은 calc_slist.js (SLIST), 틀은 app.js, 공용 도구는 rv.js
//   ① 재료 ② 형식(두께 최대 6개 · 피복) ③ 배근(사용 철근 · 간격 최대 7개) ④ 하중(필요 Mu — 넣으면 만족하는 칸을 파랗게)
"use strict";
(function () {
  const { esc, f2, range } = RV;
  const DEF = { phiF: 0.85, phiV: 0.75, kcr: 210 };
  const stOf = (c, mu) => (c.na ? "ng" : c.flags.includes("sp") || c.flags.includes("min") ? "chk" : mu > 0 ? (c.phiMn + 1e-9 >= mu ? "ok" : "z") : "");

  RV.reg("slist", {
    name: "RC 슬래브 리스트", short: "슬래브 리스트", prefix: "SL",
    create: () => Object.assign({ fck: 24, fy: 400, cc: 20, bar: "D13", thks: [150, 180, 210, 0, 0, 0], sps: [100, 125, 150, 200, 250, 300, 0], mu: 0 }, DEF),
    norm(m) { for (const k in DEF) if (m[k] === undefined) m[k] = DEF[k]; },
    calc: (m) => SLIST.calc(m),
    hasLoad: (m) => m.mu > 0,
    size: (m) => `${m.bar} · 두께 ${m.thks.filter((v) => v > 0).join(" / ")}`,
    sums: (m) => [`fck ${m.fck} · SD${m.fy}`, `두께 ${m.thks.filter((v) => v > 0).length}개 · 피복 ${m.cc}`, `${m.bar} · 간격 ${m.sps.filter((v) => v > 0).length}개`, m.mu > 0 ? `Mu ${m.mu}` : "없어도 됨"],
    panels: [
      (m) => RV.table(["값"], [RV.matRows.fck(m), RV.matRows.fy(m, "철근 fy"), RV.matRows.phiF(m), RV.matRows.phiV(m), RV.matRows.kcr(m)]),
      (m) => RV.table(["값"], [{ label: "이름", cells: [{ k: "name", t: esc(m.name) }] }, { label: "피복", sub: "철근 바깥까지 mm", cells: [{ k: "cc", t: m.cc }] }]
        .concat(m.thks.map((v, i) => ({ label: `두께 ${i + 1}`, sub: i ? "0 = 없음" : "mm", cells: [{ k: `thk:${i}`, t: v || "없음", dim: !v }] })))),
      (m) => RV.table(["값"], [{ label: "사용 철근", sub: "가운데 줄이 됨", cells: [{ k: "bar", t: m.bar }] }]
        .concat(m.sps.map((v, i) => ({ label: `간격 ${i + 1}`, sub: i ? "0 = 없음" : "mm", cells: [{ k: `sp:${i}`, t: v ? "@" + v : "없음", dim: !v }] }))))
        + `<div class="rv-hint">표의 줄: ${SLIST.combos(m.bar).map((c) => c.join("+")).join(", ")}</div>`,
      (m) => RV.table(["값"], [{ label: "필요 Mu", sub: "kN·m/m (없어도 됨)", cells: [{ k: "mu", t: m.mu || "0", dim: !m.mu }] }])
        + `<div class="rv-hint">리스트는 하중이 없어도 됩니다. 필요한 Mu 를 넣으면 결과 표에서 φMn 이 Mu 이상인 칸을 파란색으로 보여 줍니다.</div>`,
    ],
    act: () => false,
    spec(m, key) {
      const [k, si] = key.split(":"), i = +si, ms = RV.matSpec(m, k); if (ms) return ms;
      switch (k) {
        case "cc": return RV.dimSpec(m, "cc", "피복 (mm)", [20, 25, 30, 40, 50, 60, 80], "철근 바깥까지");
        case "bar": return { title: "사용 철근", eds: [{ t: "rail", label: "지름", vals: RV.SLAB_BARS, get: () => m.bar, set: (v) => { m.bar = v; } }] };
        case "thk": return { title: `두께 ${i + 1} (mm)`, eds: [{ t: "rail", label: i ? "0 = 없음" : "10 mm 씩", vals: (i ? [0] : []).concat(range(100, 600, 10)), fmt: (v) => (v ? v : "없음"), get: () => m.thks[i], set: (v) => { m.thks[i] = v; }, direct: { unit: "mm", max: 1500 } }] };
        case "sp": return { title: `간격 ${i + 1} (mm)`, eds: [{ t: "rail", label: i ? "0 = 없음" : "", vals: (i ? [0] : []).concat([100, 125, 150, 175, 200, 250, 300, 350, 400, 450]), fmt: (v) => (v ? v : "없음"), get: () => m.sps[i], set: (v) => { m.sps[i] = v; }, direct: { unit: "mm", max: 600 } }] };
        case "mu": return RV.numSpec("필요 Mu", "kN·m/m", () => m.mu, (v) => { m.mu = v; });
      }
      return null;
    },
    report(m, R) {
      const k = R.sps.length, w = [18].concat(Array(k).fill(64 / k), [18]), head = ["배근"].concat(R.sps.map((s) => "@" + s), ["최소철근"]);
      const tb = (blk, key, nm, ds) => ({ title: `T = ${blk.t} mm · ${nm} φMn`, wrap: true, head, w,
        rows: R.labels.map((lb, i) => [{ t: lb, sub: `d ${ds[i].toFixed(0)}` }].concat(blk[key][i].map((c) => ({ t: c.txt, st: stOf(c, R.mu) })), [{ t: "@" + blk.minratio[i], st: "cap" }])) });
      const tables = R.blocks.flatMap((b) => [tb(b, "major", "주방향 (바깥층)", b.dMajor), tb(b, "minor", "부방향 (안쪽층)", b.dMinor)]);
      tables.push({ title: "전단 강도와 간격 제한", wrap: true, left: 1, head: ["두께", "d (사용 철근)", "φVc kN/m", "위험단면 간격", "균열제어 간격"], w: [16, 21, 21, 21, 21],
        rows: R.blocks.map((b) => [`T ${b.t}`, b.dV.toFixed(0), b.phiVc.toFixed(1), `${b.lim.sCrit} mm`, `${b.lim.sCrack.toFixed(0)} mm`]) });
      return { kind: "RC 슬래브 리스트", name: m.name, size: this.size(m), loaded: m.mu > 0, ok: R.ok, maxRatio: R.maxRatio,
        info: [["기준", "KDS 14 20 : 2022 (KDS 41 20 00)"], ["재료", `fck ${m.fck} · fy ${m.fy} MPa`], ["피복 · 계수", `피복 ${m.cc} mm · φf ${f2(m.phiF)} · φv ${f2(m.phiV)} · κcr ${m.kcr}`],
          ["표 읽는 법", "값 = 폭 1 m 의 φMn (kN·m/m). --- 과다 배근(쓸 수 없음), 주황 = 간격 > min(2t, 300) 또는 철근량 < 최소철근, * = 변화구간(φ 줄어듦)"],
          ["필요 Mu", m.mu > 0 ? `${m.mu} kN·m/m — 파란 값이 만족하는 배근 (${R.nOk}칸)` : "넣지 않음"]],
        figs: [], tables, warns: m.mu > 0 && !R.nOk ? ["필요 Mu 를 만족하는 배근이 없습니다. 두께나 철근을 키워 주세요."] : [],
        foot: "휨 KDS 14 20 20, 최소 철근 KDS 14 20 50 4.6.2, 전단 KDS 14 20 22 (PC Basic Design 의 Slab Table 과 같은 식)" };
    },
    quick(m, R) {
      const i = R.sel;
      return { tables: [{ title: `${m.bar} 주방향 φMn (kN·m/m)`, head: R.blocks.map((b) => "T" + b.t), rows: R.sps.map((s, j) => ["@" + s].concat(R.blocks.map((b) => ({ t: b.major[i][j].txt, st: stOf(b.major[i][j], R.mu) || "cap" })))) },
        { title: "φVc (kN/m)", head: R.blocks.map((b) => "T" + b.t), rows: [["φVc"].concat(R.blocks.map((b) => ({ t: b.phiVc.toFixed(0), st: "cap" })))] }], detail: "" };
    },
  });
})();
