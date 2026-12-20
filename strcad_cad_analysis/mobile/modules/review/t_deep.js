// StrCAD 부재검토 — RC 깊은보 (스트럿-타이 모델) 화면.  계산은 calc_deep.js (DEEP), 틀은 app.js, 공용 도구는 rv.js
//   ① 재료 ② 형식(경간 · 단면 · 받침폭) ③ 배근(하현 타이 · 수직 · 수평 복부 철근, 개수 · 간격 0 = 자동) ④ 하중(계수하중: 집중하중 3개까지 · 등분포 · 자중)
"use strict";
(function () {
  const { esc, f2, range } = RV;
  const kN = (v) => (v / 1e3).toFixed(1), auto = (v, f) => (v > 0 ? f(v) : "자동");
  const args = (m) => ({ L: m.L, b: m.b, h: m.h, cc: m.cc, fck: m.fck, fy: m.fy, fyv: m.fys, lb1: m.lb1, lb2: m.lb2, wu: m.wu, selfw: m.selfw, tieBar: m.tieBar, tieN: m.tieN, vBar: m.vBar, vLegs: m.vLegs, vS: m.vS, hBar: m.hBar, hS: m.hS, loads: m.loads.map((l) => [l.p, l.x, l.lp]) });
  const tieText = (m, R) => `${R.nBar}-${m.tieBar}` + (R.rows.length > 1 ? ` (${R.rows.length}단: ${R.rows.map((r) => r[1]).join(" + ")})` : "");

  // 입면 그림. R 이 있으면 스트럿(파랑) · 타이(빨강) · 절점, 없으면 보와 하중만
  function elevSvg(m, R, w, h) {
    const ml = 30, mt = 30, mb = 40, W = w - ml - 14, sc = Math.min(W / m.L, (h - mt - mb) / m.h), bw = m.L * sc, bh = m.h * sc, x0 = ml + (W - bw) / 2, y0 = mt, yb = y0 + bh, X = (x) => x0 + x * sc;
    const ex1 = m.lb1 / 2 * sc, ex2 = m.lb2 / 2 * sc;
    let o = `<rect x="${x0 - ex1}" y="${y0}" width="${bw + ex1 + ex2}" height="${bh}" fill="#F6F7FA" stroke="#1C2433" stroke-width="1.6"></rect>`;
    for (const [x, lb] of [[0, m.lb1], [m.L, m.lb2]]) o += `<rect x="${X(x) - lb * sc / 2}" y="${yb}" width="${lb * sc}" height="7" fill="#5F6B80"></rect><path d="M${X(x)} ${yb + 7} l-7 10 h14 z" fill="none" stroke="#5F6B80" stroke-width="1.2"></path>`;
    if (R && !R.error) {
      const Y = (y) => yb - (R.u + y) * sc, P = (nm) => [X(R.nodes[nm][0]), Y(R.nodes[nm][1])];
      for (const mm of R.mem) {
        if (!mm.F) continue;
        const [xa, ya] = P(mm.i), [xb, yb2] = P(mm.j), tens = mm.F > 0;
        o += `<line x1="${xa.toFixed(1)}" y1="${ya.toFixed(1)}" x2="${xb.toFixed(1)}" y2="${yb2.toFixed(1)}" stroke="${tens ? "#C2362B" : "#2F5BEA"}" stroke-width="${tens ? 2.2 : 5}" ${tens ? "" : 'opacity="0.55" '}stroke-linecap="round"></line>`;
        if (mm.label) { const dy = mm.kind === "bot" ? 11 : mm.kind === "top" ? -5 : 0, dx = mm.kind === "diag" || mm.kind === "vert" ? 9 : 0; o += `<text x="${((xa + xb) / 2 + dx).toFixed(1)}" y="${((ya + yb2) / 2 + dy).toFixed(1)}" font-size="9.5" font-weight="700" fill="${tens ? "#C2362B" : "#1E3FAE"}" font-family="sans-serif" text-anchor="middle">${mm.label}</text>`; }
      }
      for (const nm in R.nodes) { const [x, y] = P(nm); o += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="2.6" fill="#B45309"></circle>`; }
      R.top.forEach((t, k) => { const x = X(t[0]); o += `<line x1="${x}" y1="${y0 - 20}" x2="${x}" y2="${y0 - 2}" stroke="#1C2433" stroke-width="1.4"></line><path d="M${x} ${y0 - 1} l-3.5 -7 h7 z" fill="#1C2433"></path><text x="${x}" y="${y0 - 22}" font-size="9.5" fill="#1C2433" font-family="sans-serif" text-anchor="middle">P${k + 1} ${(t[1] / 1e3).toFixed(0)}</text>`; });
    } else for (const l of m.loads) if (l.p > 0) { const x = X(l.x); o += `<line x1="${x}" y1="${y0 - 20}" x2="${x}" y2="${y0 - 2}" stroke="#1C2433" stroke-width="1.4"></line><path d="M${x} ${y0 - 1} l-3.5 -7 h7 z" fill="#1C2433"></path><text x="${x}" y="${y0 - 22}" font-size="9.5" fill="#1C2433" font-family="sans-serif" text-anchor="middle">${l.p}</text>`; }
    o += RV.dimH(X(0), X(m.L), yb + 22, `L ${m.L}`) + RV.dimV(x0 - ex1 - 10, y0, yb, `h ${m.h}`);
    return RV.svg(w, h, o, `깊은보 입면 경간 ${m.L} 높이 ${m.h}`);
  }
  // 단면 그림: 타이 철근(단별) · 수직 철근(스터럽) · 수평 철근(양면 점)
  function secSvg(m, R, w, h) {
    const ml = 28, mb = 24, sc = Math.min((w - ml - 8) / m.b, (h - mb - 8) / m.h), W = m.b * sc, H = m.h * sc, x0 = ml + (w - ml - 8 - W) / 2, y0 = 4, ds = BEAM.BARS[m.vBar][0], db = BEAM.BARS[m.tieBar][0], c = m.cc * sc;
    let o = `<rect x="${x0}" y="${y0}" width="${W}" height="${H}" fill="#F6F7FA" stroke="#1C2433" stroke-width="2"></rect><rect x="${x0 + c}" y="${y0 + c}" width="${W - 2 * c}" height="${H - 2 * c}" rx="3" fill="none" stroke="#5F6B80" stroke-width="1.4"></rect>`;
    const xl = x0 + (m.cc + ds + db / 2) * sc, xr = x0 + W - (m.cc + ds + db / 2) * sc, rr = Math.max(db * sc / 2, 2.2);
    if (R && !R.error) {
      for (const [, k, y] of R.rows) for (let i = 0; i < k; i++) o += `<circle cx="${(k > 1 ? xl + (xr - xl) * i / (k - 1) : (xl + xr) / 2).toFixed(1)}" cy="${(y0 + H - y * sc).toFixed(1)}" r="${rr.toFixed(1)}" fill="#C2362B"></circle>`;
      const top = R.rows[R.rows.length - 1][2] + 60, nh = Math.max(Math.floor((m.h - top - m.cc - 40) / R.web.sh), 1);
      for (let i = 0; i <= nh; i++) { const y = y0 + (m.cc + ds + 20) * sc + (m.h - top - m.cc - ds - 20) * sc * i / nh; for (const x of [x0 + c + 5, x0 + W - c - 5]) o += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="1.9" fill="#14213D"></circle>`; }
      for (let i = 1; i < R.web.legs - 1; i++) { const x = x0 + c + (W - 2 * c) * i / (R.web.legs - 1); o += `<line x1="${x.toFixed(1)}" y1="${y0 + c}" x2="${x.toFixed(1)}" y2="${y0 + H - c}" stroke="#5F6B80" stroke-width="1.2"></line>`; }
    }
    o += RV.dimH(x0, x0 + W, y0 + H + 9, m.b) + RV.dimV(x0 - 9, y0, y0 + H, m.h);
    return RV.svg(w, h, o, `깊은보 단면 ${m.b} × ${m.h}`);
  }
  const barLines = (m, R) => (R.error ? [] : [`하현 타이 ${tieText(m, R)}`, `수직 ${m.vBar}@${R.web.sv} (${R.web.legs}-leg)`, `수평 ${m.hBar}@${R.web.sh} (양면)`]);
  const usedLoads = (m) => m.loads.filter((l) => l.p > 0);

  RV.reg("deep", {
    name: "RC 깊은보", short: "깊은보", desc: "스트럿-타이 모델", prefix: "DB",
    create: () => ({ fck: 30, fy: 400, fys: 400, L: 4000, b: 400, h: 1500, cc: 40, lb1: 400, lb2: 400, tieBar: "D25", tieN: 0, vBar: "D13", vLegs: 2, vS: 0, hBar: "D13", hS: 0, wu: 0, selfw: true,
      loads: [{ p: 0, x: 2000, lp: 400 }, { p: 0, x: 0, lp: 400 }, { p: 0, x: 0, lp: 400 }] }),
    norm() {},
    calc(m) { if (!this.hasLoad(m)) { const mm = Object.assign({}, m, { loads: [{ p: 1, x: m.L / 2, lp: 400 }], wu: 0, selfw: false }); const R = DEEP.calc(args(mm)); R.noLoad = true; return R; } return DEEP.calc(args(m)); },
    hasLoad: (m) => usedLoads(m).length > 0 || m.wu > 0,
    size: (m) => `${m.b} × ${m.h} · L ${m.L}`,
    sums(m, R) { const n = usedLoads(m).length; return [`fck ${m.fck} · SD${m.fy}`, `${m.b} × ${m.h} · L ${m.L}`, R.noLoad ? `${m.tieBar} · ${m.vBar} · ${m.hBar}` : `${R.nBar}-${m.tieBar} · ${m.vBar}@${R.web.sv}`, this.hasLoad(m) ? `집중 ${n}개${m.wu > 0 ? " · 등분포" : ""}` : "아직 없음"]; },
    panels: [
      (m) => RV.table(["값"], [RV.matRows.fck(m), RV.matRows.fy(m, "주근(타이) fy"), { label: "복부 철근 fy", sub: "수직 · 수평 철근", cells: [{ k: "fys", t: `SD${m.fys}` }] }])
        + `<div class="rv-hint">강도감소계수는 기준 값으로 고정입니다: 스트럿 · 절점 0.75, 타이 0.85, 전단 상한 0.75. 복부 철근 강도는 500 MPa 까지만 계산에 씁니다.</div>`,
      (m, R) => RV.pics([{ svg: elevSvg(m, null, 330, 170), title: "입면", lines: R.error ? [] : [`순경간 ln ${R.ln.toFixed(0)} · 4h ${4 * m.h}`, R.noLoad ? "깊은보 판정은 하중을 넣은 뒤 나옵니다" : R.isDeep ? "깊은보입니다" : "깊은보가 아닙니다 (보 검토를 권합니다)"] }], false, true)
        + RV.table(["값"], [{ label: "이름", cells: [{ k: "name", t: esc(m.name) }] }, { label: "경간 L", sub: "받침 중심 사이 mm", cells: [{ k: "L", t: m.L }] }, { label: "폭 b", sub: "mm", cells: [{ k: "b", t: m.b }] }, { label: "높이 h", sub: "mm", cells: [{ k: "h", t: m.h }] },
          { label: "피복", sub: "수직 철근 바깥까지 mm", cells: [{ k: "cc", t: m.cc }] }, { label: "왼쪽 받침폭", sub: "mm", cells: [{ k: "lb1", t: m.lb1 }] }, { label: "오른쪽 받침폭", sub: "mm", cells: [{ k: "lb2", t: m.lb2 }] }]),
      (m, R) => RV.pics([{ svg: secSvg(m, R.noLoad ? null : R, 150, 190), title: "단면", lines: R.noLoad ? ["하중을 넣으면 배근이 나옵니다"] : barLines(m, R) }], false)
        + RV.table(["값"], [{ label: "하현 타이 지름", sub: "아래 주근", cells: [{ k: "tieBar", t: m.tieBar }] }, { label: "하현 타이 개수", sub: "자동 = 필요한 만큼", cells: [{ k: "tieN", t: auto(m.tieN, (v) => v + "개"), dim: !m.tieN }] },
          { label: "수직 철근", sub: "지름 · leg 수", cells: [{ k: "vBar", t: `${m.vLegs}-${m.vBar}` }] }, { label: "수직 철근 간격", sub: "자동 = 기준 최소", cells: [{ k: "vS", t: auto(m.vS, (v) => "@" + v), dim: !m.vS }] },
          { label: "수평 철근", sub: "양면에 1개씩", cells: [{ k: "hBar", t: m.hBar }] }, { label: "수평 철근 간격", sub: "자동 = 기준 최소", cells: [{ k: "hS", t: auto(m.hS, (v) => "@" + v), dim: !m.hS }] }])
        + (R.error || R.noLoad ? "" : `<div class="rv-hint">한 단에 최대 ${R.perMax}개. 필요 As ${R.asReq.toFixed(0)} mm², 넣은 As ${R.asProv.toFixed(0)} mm².</div>`),
      (m) => RV.table(["P1", "P2", "P3"], [{ label: "집중하중 Pu", sub: "계수하중 kN", cells: m.loads.map((l, i) => ({ k: `p:${i}`, t: l.p || "0", dim: !l.p })) },
        { label: "위치 x", sub: "왼쪽 받침 중심에서 mm", cells: m.loads.map((l, i) => ({ k: `x:${i}`, t: l.x, dim: !l.p })) }, { label: "재하판 폭", sub: "하중이 실리는 폭 mm", cells: m.loads.map((l, i) => ({ k: `lp:${i}`, t: l.lp, dim: !l.p })) }])
        + RV.table(["값"], [{ label: "등분포하중 wu", sub: "계수하중 kN/m", cells: [{ k: "wu", t: m.wu || "0", dim: !m.wu }] }, { label: "보 자중", sub: "1.2 × 24 kN/m³", cells: [{ k: "selfw", t: m.selfw ? `포함 (${(1.2 * 24e-6 * m.b * m.h).toFixed(1)} kN/m)` : "미포함" }] }], "분포하중")
        + `<div class="rv-hint">모두 계수하중으로 넣습니다. Pu 가 0 인 칸은 쓰지 않습니다. 집중하중이 없으면 등분포하중을 L/4, 3L/4 두 점에 모아서 봅니다.</div>`,
    ],
    act: () => false,
    spec(m, key) {
      const [k, si] = key.split(":"), i = +si, ms = RV.matSpec(m, k); if (ms) return ms;
      const zero = (vals) => [0].concat(vals), aut = (u) => (v) => (v ? v + u : "자동");
      switch (k) {
        case "L": return RV.dimSpec(m, "L", "경간 L (mm)", range(2000, 12000, 500), "받침 중심 사이");
        case "b": return RV.dimSpec(m, "b", "폭 b (mm)", range(200, 1000, 50), "50 mm 씩");
        case "h": return RV.dimSpec(m, "h", "높이 h (mm)", range(800, 4000, 100), "100 mm 씩");
        case "cc": return RV.dimSpec(m, "cc", "피복 (mm)", [20, 30, 40, 50, 60, 80], "수직 철근 바깥까지");
        case "lb1": return RV.dimSpec(m, "lb1", "왼쪽 받침폭 (mm)", range(200, 1000, 50), "50 mm 씩");
        case "lb2": return RV.dimSpec(m, "lb2", "오른쪽 받침폭 (mm)", range(200, 1000, 50), "50 mm 씩");
        case "tieBar": return { title: "하현 타이 지름", eds: [{ t: "rail", label: "지름", vals: ["D19", "D22", "D25", "D29", "D32", "D35"], get: () => m.tieBar, set: (v) => { m.tieBar = v; } }] };
        case "tieN": return { title: "하현 타이 개수", eds: [{ t: "rail", label: "자동 = 필요한 만큼 계산", vals: zero(range(2, 30, 1)), fmt: aut("개"), get: () => m.tieN, set: (v) => { m.tieN = v; } }] };
        case "vBar": return { title: "수직 철근", eds: [{ t: "rail", label: "지름", vals: ["D10", "D13", "D16"], get: () => m.vBar, set: (v) => { m.vBar = v; } }, { t: "rail", label: "leg 수", vals: [2, 3, 4, 5, 6], get: () => m.vLegs, set: (v) => { m.vLegs = v; } }] };
        case "vS": return { title: "수직 철근 간격 (mm)", eds: [{ t: "rail", label: "자동 = 기준에 맞는 가장 넓은 간격", vals: zero(range(50, 300, 10)), fmt: aut(""), get: () => m.vS, set: (v) => { m.vS = v; }, direct: { unit: "mm", max: 500 } }] };
        case "hBar": return { title: "수평 철근 (양면)", eds: [{ t: "rail", label: "지름", vals: ["D10", "D13", "D16"], get: () => m.hBar, set: (v) => { m.hBar = v; } }] };
        case "hS": return { title: "수평 철근 간격 (mm)", eds: [{ t: "rail", label: "자동 = 기준에 맞는 가장 넓은 간격", vals: zero(range(50, 300, 10)), fmt: aut(""), get: () => m.hS, set: (v) => { m.hS = v; }, direct: { unit: "mm", max: 500 } }] };
        case "p": return RV.numSpec(`P${i + 1} 집중하중 Pu`, "kN", () => m.loads[i].p, (v) => { m.loads[i].p = v; if (v > 0 && !m.loads[i].x) m.loads[i].x = Math.round(m.L / 2); });
        case "x": return RV.numSpec(`P${i + 1} 위치 x (왼쪽 받침 중심에서)`, "mm", () => m.loads[i].x, (v) => { m.loads[i].x = v; });
        case "lp": return { title: `P${i + 1} 재하판 폭 (mm)`, eds: [{ t: "rail", label: "하중이 실리는 폭", vals: range(200, 1000, 50), get: () => m.loads[i].lp, set: (v) => { m.loads[i].lp = v; }, direct: { unit: "mm" } }] };
        case "wu": return RV.numSpec("등분포하중 wu", "kN/m", () => m.wu, (v) => { m.wu = v; });
        case "selfw": return { title: "보 자중", eds: [{ t: "rail", wide: true, label: "1.2 × 24 kN/m³ 를 등분포하중에 더할지", vals: [true, false], fmt: (v) => (v ? "포함" : "미포함"), get: () => m.selfw, set: (v) => { m.selfw = v; } }] };
      }
      return null;
    },
    report(m, R, pdf) {
      const wv = R.web, ld = this.hasLoad(m), st = (g) => ({ t: g ? "O.K" : "N.G", st: g ? "ok" : "ng" }), confOk = wv.confFck && wv.confMin >= 0.003;
      const tables = !ld ? [] : [
        { title: "배근 결과", wrap: true, left: 1, head: ["구분", "필요", "배근", "넣은 값", "판정"], w: [26, 19, 24, 19, 12], rows: [
          ["하현 타이 (주근)", `${R.asReq.toFixed(0)} mm²`, tieText(m, R), `${R.asProv.toFixed(0)} mm²`, st(R.asProv >= R.asReq - 1e-6)],
          ["수직 철근", `간격 ≤ ${Math.min(wv.svMin, wv.sLim, wv.sVt || 1e9).toFixed(0)}`, `${m.vBar}@${wv.sv} (${wv.legs}-leg)`, `ρv ${wv.rhoV.toFixed(4)}`, st(wv.vOk)],
          ["수평 철근", `간격 ≤ ${Math.min(wv.shMin, wv.sLim).toFixed(0)}`, `${m.hBar}@${wv.sh} (양면)`, `ρh ${wv.rhoH.toFixed(4)}`, st(wv.hOk)],
          [{ t: "스트럿 구속철근", sub: "KDS 14 20 24 식 (4.2-3)" }, "Σ ≥ 0.003", `Σ ${wv.confMin.toFixed(4)}`, `βs ${confOk ? "0.75" : "0.60"}`, { t: confOk ? "O.K" : "확인", st: confOk ? "ok" : "chk" }],
          [{ t: "전단 상한", sub: "φ(5/6)√fck·b·d" }, `Vu ${kN(R.vu)} kN`, `${kN(R.phiVnMax)} kN`, RV.ratioCell(R.vu / R.phiVnMax), st(R.vu <= R.phiVnMax)],
          [{ t: "타이 정착 (참고)", sub: `ld ${R.ld.toFixed(0)} · ldh ${R.ldh.toFixed(0)}` }, "", `쓸 수 있는 길이 ${R.la.toFixed(0)}`, { t: R.anchor, st: "cap" }, { t: "확인", st: "chk" }]] },
        { title: "스트럿 · 타이 검토", wrap: true, left: 2, head: ["부재", "종류", "Fu kN", "폭 mm", "βs", "φFn kN", "검토비"], w: [9, 22, 15, 12, 10, 16, 16],
          rows: R.checks.map((c) => [c.name, { t: c.kind, sub: c.note }, kN(c.Fu), c.w.toFixed(0), c.beta === null ? "–" : c.beta.toFixed(2), kN(c.cap), RV.ratioCell(c.ratio, c.ok)]) },
        { title: "절점영역 검토", wrap: true, left: 2, head: ["절점", "검토면", "Fu kN", "폭 mm", "βn", "φFnn kN", "검토비"], w: [17, 17, 14, 11, 9, 16, 16],
          rows: R.ncheck.map((c) => [{ t: c.node, sub: c.type }, c.face, kN(c.Fu), c.w.toFixed(0), c.bn.toFixed(2), kN(c.cap), RV.ratioCell(c.ratio, c.ok)]) },
        { title: "모델 값", left: 1, head: ["항목", "값"], w: [60, 40], rows: [["반력 RA · RB <small>kN</small>", `${kN(R.R1)} · ${kN(R.R2)}`], ["타이 도심 높이 u · 유효깊이 d <small>mm</small>", `${R.u.toFixed(1)} · ${R.d.toFixed(1)}`],
          ["상현 스트럿 폭 ws <small>mm</small>", R.ws.toFixed(1)], ["팔길이 jd = h − ws/2 − u <small>mm</small>", R.jd.toFixed(1)], ["타이 유효폭 wt = min(2u, wt,max) <small>mm</small>", `${R.wt.toFixed(1)} (${R.wtGeo.toFixed(1)}, ${R.wtMax.toFixed(1)})`],
          ["경사 스트럿 각도 <small>°</small>", R.mem.filter((x) => x.kind === "diag").map((x) => `${x.label} ${x.theta.toFixed(1)}`).join(" · ")]] },
      ];
      const warns = ld ? R.why.slice() : [];
      if (ld && !R.isDeep) warns.push("깊은보 조건(ln ≤ 4h, 또는 집중하중이 받침에서 2h 이내)에 들지 않습니다. 보 검토를 권합니다.");
      return { kind: "RC 깊은보 (스트럿-타이 모델)", name: m.name, size: this.size(m), loaded: ld, ok: R.ok, maxRatio: ld ? R.maxRatio : 0,
        info: [["기준", "KDS 14 20 22 4.7 · KDS 14 20 24 : 2021"], ["재료", `fck ${m.fck} · fy ${m.fy} · 복부 fy ${m.fys} MPa`], ["단면", `${m.b} × ${m.h} mm · 경간 ${m.L} · 받침폭 ${m.lb1} / ${m.lb2} · 피복 ${m.cc}`],
          ["계수하중", ld ? usedLoads(m).map((l) => `P ${l.p} kN (x ${l.x}, 판 ${l.lp})`).concat(m.wu > 0 ? [`wu ${m.wu} kN/m`] : [], m.selfw ? [`자중 ${R.wSw.toFixed(1)} kN/m`] : []).join(" · ") : "아직 없음"],
          ["깊은보 판정", ld ? `ln ${R.ln.toFixed(0)} ${R.ln <= 4 * m.h ? "≤" : ">"} 4h ${4 * m.h} mm — ${R.isDeep ? "깊은보" : "깊은보 아님"}` : "하중을 넣으면 나옵니다"]],
        figs: ld ? [{ label: "단면", svg: secSvg(m, R, pdf ? 150 : 140, pdf ? 190 : 180), lines: barLines(m, R) }] : [], wide: ld ? { svg: elevSvg(m, R, 400, 230), w: 400, h: 230 } : null,
        tables, warns, foot: "파랑 = 스트럿(압축), 빨강 = 타이(인장). PC Basic Design 의 깊은보(STM) 와 같은 식. 정착 · 지압판 상세는 따로 확인해야 합니다." };
    },
    quick(m, R) {
      const worst = (arr) => arr.reduce((a, c) => (!a || c.ratio > a.ratio ? c : a), null), cm = worst(R.checks), cn = worst(R.ncheck);
      return { tables: [{ title: "검토비 (필요 / 강도)", head: ["값"], rows: [[`스트럿 · 타이 (${cm.name})`, RV.ratioCell(cm.ratio, cm.ok, 2)], [`절점 (${cn.node})`, RV.ratioCell(cn.ratio, cn.ok, 2)], ["전단 상한", RV.ratioCell(R.vu / R.phiVnMax, undefined, 2)], ["타이 철근량", RV.ratioCell(R.asReq / R.asProv, undefined, 2)]] },
        { title: "배근", head: ["값"], rows: [["하현 타이", { t: `${R.nBar}-${m.tieBar}`, st: "cap" }], ["수직", { t: `${m.vBar}@${R.web.sv}`, st: "cap" }], ["수평", { t: `${m.hBar}@${R.web.sh}`, st: "cap" }]] }],
        detail: `jd ${R.jd.toFixed(0)} · ws ${R.ws.toFixed(0)} · wt ${R.wt.toFixed(0)} mm<br>RA ${kN(R.R1)} · RB ${kN(R.R2)} kN<br>${R.anchor}` };
    },
  });
})();
