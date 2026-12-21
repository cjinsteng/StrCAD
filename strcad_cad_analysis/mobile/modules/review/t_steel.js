// StrCAD 부재검토 — STEEL 화면: 철골부재 LIST (st_list) · 철골보 / 기둥 검토 (st_bc).  계산은 calc_steel.js (STEEL), 단면표는 steel_data.js, 틀은 app.js
//   LIST: ① 종류 ② 단면 → 결과 = 그 종류의 단면 성능 일람표 + 고른 단면의 그림 · 성능
//   보 / 기둥: ① 재료(강종) ② 단면 ③ 길이(좌굴 길이 · 횡지지 길이 · K · Cb) ④ 하중(LC1 ~ 3: Pu, Mux, Muy, Vux, Vuy) → 결과
"use strict";
(function () {
  const { esc, range } = RV;
  const FAMS = { H: "H형강", PIPE: "강관", BAR: "강봉", BOX: "각형강관", C: "ㄷ형강", L: "ㄱ형강" }, CLS = { ALL: "전체", HW: "광폭 (기둥)", HM: "중폭 (보 · 기둥)", HN: "세폭 (보)" };
  const listOf = (fam, cls) => STEEL.DATA[fam].filter((e) => fam !== "H" || !cls || cls === "ALL" || e.cls === cls);
  const secOf = (m) => STEEL.find(m.fam, m.sec) || listOf(m.fam, m.cls)[0] || STEEL.DATA[m.fam][0];
  const f = (v, n) => (v === undefined || v === null ? "–" : v >= 1000 ? v.toFixed(0) : v.toFixed(n === undefined ? (v >= 100 ? 0 : v >= 10 ? 1 : 2) : n));
  const kN = (v) => (v / 1e3).toFixed(1), kNm = (v) => (v / 1e6).toFixed(1);

  // 단면 그림 (실제 비율, 치수선 포함)
  function secSvg(e, fam, w, h) {
    const d = e.dims, ml = 30, mb = 24, HH = d.H || d.D || d.A, BB = d.B || d.D, sc = Math.min((w - ml - 8) / BB, (h - mb - 8) / HH), W = BB * sc, H = HH * sc, x0 = ml + (w - ml - 8 - W) / 2, y0 = 4 + (h - mb - 8 - H) / 2;
    const st = `fill="#DCE4F7" stroke="#14213D" stroke-width="1.5" stroke-linejoin="round"`, P = (pts) => `<path d="M${pts.map(([x, y]) => `${(x0 + x * sc).toFixed(1)} ${(y0 + y * sc).toFixed(1)}`).join(" L")} Z" ${st}></path>`;
    let o = "";
    if (fam === "H") { const a = (d.B - d.t1) / 2; o = P([[0, 0], [d.B, 0], [d.B, d.t2], [a + d.t1, d.t2], [a + d.t1, d.H - d.t2], [d.B, d.H - d.t2], [d.B, d.H], [0, d.H], [0, d.H - d.t2], [a, d.H - d.t2], [a, d.t2], [0, d.t2]]); }
    else if (fam === "C") o = P([[0, 0], [d.B, 0], [d.B, d.t2], [d.t1, d.t2], [d.t1, d.H - d.t2], [d.B, d.H - d.t2], [d.B, d.H], [0, d.H]]);
    else if (fam === "L") o = P([[0, 0], [d.t, 0], [d.t, d.A - d.t], [d.B, d.A - d.t], [d.B, d.A], [0, d.A]]);
    else if (fam === "BOX") o = `<rect x="${x0}" y="${y0}" width="${W}" height="${H}" rx="${2 * d.t * sc}" ${st}></rect><rect x="${x0 + d.t * sc}" y="${y0 + d.t * sc}" width="${W - 2 * d.t * sc}" height="${H - 2 * d.t * sc}" rx="${d.t * sc}" fill="#fff" stroke="#14213D" stroke-width="1.2"></rect>`;
    else o = `<circle cx="${x0 + W / 2}" cy="${y0 + H / 2}" r="${W / 2}" ${st}></circle>` + (fam === "PIPE" ? `<circle cx="${x0 + W / 2}" cy="${y0 + H / 2}" r="${Math.max(W / 2 - d.t * sc, 1)}" fill="#fff" stroke="#14213D" stroke-width="1.2"></circle>` : "");
    o += RV.dimH(x0, x0 + W, y0 + H + 9, BB) + RV.dimV(x0 - 9, y0, y0 + H, HH);
    return RV.svg(w, h, o, `${FAMS[fam]} 단면 ${e.name}`);
  }
  const dimText = (e) => Object.entries(e.dims).map(([k, v]) => `${k} ${v}`).join(" · ");
  const propRows = (e) => [["단면적 A <small>cm²</small>", f(e.A)], ["단위중량 W <small>kg/m</small>", f(e.W)], ["Ix · Iy <small>cm⁴</small>", `${f(e.Ix)} · ${f(e.Iy)}`], ["탄성 Zx · Zy <small>cm³</small>", `${f(e.Zx)} · ${f(e.Zy)}`],
    ["소성 Zpx · Zpy <small>cm³</small>", `${f(e.Zpx)} · ${f(e.Zpy)}`], ["rx · ry <small>cm</small>", `${f(e.rx)} · ${f(e.ry)}`]].concat(e.J !== undefined ? [["비틀림 J <small>cm⁴</small>" + (e.Cw !== undefined ? " · Cw <small>cm⁶</small>" : ""), f(e.J) + (e.Cw !== undefined ? " · " + f(e.Cw) : "")]] : [],
    e.rv !== undefined ? [["최소 rv <small>cm</small> · 도심 Cx · Cy <small>cm</small>", `${f(e.rv)} · ${f(e.Cx)} · ${f(e.Cy)}`]] : e.Cy !== undefined ? [["도심 Cy <small>cm</small>", f(e.Cy)]] : []);
  // 종류 · 구분 고르기 버튼
  const famBtns = (m, fams) => `<div class="rv-cases">${fams.map((k) => `<button class="rv-pic${m.fam === k ? " on" : ""}" data-set="fam" data-v="${k}" style="min-height:56px"><span class="t"><b>${FAMS[k]}</b></span></button>`).join("")}</div>`
    + (m.fam === "H" ? `<div class="rv-pics">${Object.keys(CLS).map((k) => `<button class="rv-pic${m.cls === k ? " on" : ""}" data-set="cls" data-v="${k}" style="min-height:48px"><span class="t"><b>${CLS[k]}</b></span></button>`).join("")}</div>` : "");
  const secPanel = (m) => { const e = secOf(m); return RV.pics([{ svg: secSvg(e, m.fam, 150, 170), title: e.name, lines: [dimText(e), `A ${f(e.A)} cm² · ${f(e.W)} kg/m`] }], false)
    + RV.table(["값"], [{ label: "단면", sub: `${FAMS[m.fam]} ${listOf(m.fam, m.cls).length}개 중`, cells: [{ k: "sec", t: e.name }] }])
    + `<table class="rv-tb"><tbody>${propRows(e).map(([a, b]) => `<tr><th scope="row">${a}</th><td style="text-align:right;font-weight:700;padding:8px 10px">${b}</td></tr>`).join("")}</tbody></table>`; };
  const secSpec = (m) => ({ title: `${FAMS[m.fam]} 단면`, eds: [{ t: "rail", wide: true, xwide: true, label: m.fam === "H" ? CLS[m.cls] : "", vals: listOf(m.fam, m.cls).map((e) => e.name), fmt: (v) => v.replace(/^[^-]+-/, ""), get: () => secOf(m).name, set: (v) => { m.sec = v; } }] });
  const actFam = (m, d, fams) => { if (d.set === "fam" && fams.includes(d.v)) { m.fam = d.v; m.sec = listOf(m.fam, m.cls)[0].name; return true; } if (d.set === "cls" && CLS[d.v]) { m.cls = d.v; m.sec = listOf(m.fam, m.cls)[0].name; return true; } return false; };

  // ── 철골부재 LIST ──
  RV.reg("st_list", {
    name: "철골부재 LIST", short: "철골 LIST", prefix: "SL", steps: ["① 종류", "② 단면"], none: ["일람표", "단면 성능 일람표", "판정은 없습니다"],
    create: () => ({ fam: "H", cls: "ALL", sec: "H-400×200×8×13" }),
    norm() {}, calc: () => ({ ok: true, maxRatio: 0, checks: [], warn: [] }), hasLoad: () => false,
    size: (m) => `${FAMS[m.fam]} · ${secOf(m).name}`,
    sums: (m) => [FAMS[m.fam] + (m.fam === "H" && m.cls !== "ALL" ? " " + m.cls : ""), secOf(m).name],
    panels: [(m) => famBtns(m, Object.keys(FAMS)) + `<div class="rv-hint">${FAMS[m.fam]} ${listOf(m.fam, m.cls).length}개. 결과 화면에서 모든 단면의 성능을 한 표로 봅니다. 값은 치수로 계산한 것이라 KS 표와 1 ~ 2 % 다를 수 있습니다.</div>`, (m) => secPanel(m)],
    act: (m, d) => actFam(m, d, Object.keys(FAMS)),
    spec: (m, key) => (key === "sec" ? secSpec(m) : null),
    report(m, R, pdf) {
      const e = secOf(m), list = listOf(m.fam, m.cls), on = (x) => (x.name === e.name ? "ok" : "");
      return { kind: "철골부재 LIST", name: m.name, size: this.size(m), loaded: false, none: this.none, ok: true, maxRatio: 0,
        info: [["종류", FAMS[m.fam] + (m.fam === "H" ? ` · ${CLS[m.cls]}` : "")], ["고른 단면", `${e.name} (${dimText(e)})`], ["단위", "A cm² · W kg/m · I cm⁴ · Z cm³ · r cm (Zp = 소성단면계수)"]],
        figs: [{ label: e.name, svg: secSvg(e, m.fam, pdf ? 150 : 140, pdf ? 170 : 160), lines: [dimText(e)] }],
        tables: [{ title: `${e.name} 성능`, left: 1, head: ["항목", "값"], w: [60, 40], rows: propRows(e) },
          { title: `${FAMS[m.fam]} 일람표 (${list.length}개)`, wrap: true, left: 1, head: ["단면", "W", "A", "Ix", "Iy", "Zx", "Zy", "Zpx", "rx", "ry"], w: [28, 8, 8, 9, 9, 8, 8, 8, 7, 7],
            rows: list.map((x) => [{ t: x.name.replace(/^[^-]+-/, ""), st: on(x), sub: x.cls || "" }, f(x.W), f(x.A), f(x.Ix), f(x.Iy), f(x.Zx), f(x.Zy), f(x.Zpx), f(x.rx), f(x.ry)]) }],
        warns: [], foot: "KS D 3502 · 3566 · 3568 치수로 계산한 성능 (PC Basic Design 의 철골부재 LIST 와 같은 값)" };
    },
    quick(m) { const e = secOf(m); return { tables: [{ title: e.name, head: ["값"], rows: [["A cm²", { t: f(e.A), st: "cap" }], ["W kg/m", { t: f(e.W), st: "cap" }], ["Ix cm⁴", { t: f(e.Ix), st: "cap" }], ["Iy cm⁴", { t: f(e.Iy), st: "cap" }], ["Zx cm³", { t: f(e.Zx), st: "cap" }], ["Zpx cm³", { t: f(e.Zpx), st: "cap" }], ["rx · ry cm", { t: `${f(e.rx)} · ${f(e.ry)}`, st: "cap" }]] }], detail: dimText(e) }; },
  });

  // ── 철골보 / 기둥 ──
  const BC_FAMS = ["H", "BOX", "PIPE", "C", "L"];
  const LC_ROWS = [["pu", "Pu", "축력 kN (압축 +, 인장 −)"], ["mux", "Mux", "강축 휨 kN·m"], ["muy", "Muy", "약축 휨 kN·m"], ["vux", "Vux", "약축 방향 전단 kN"], ["vuy", "Vuy", "강축 방향 전단 kN"]];
  const used = (lc) => LC_ROWS.some(([k]) => lc[k] !== 0);
  const inputOf = (m) => ({ fam: m.fam, sec: secOf(m), mat: m.mat, Lx: m.Lx, Ly: m.Ly, Lb: m.Lb, Kx: m.Kx, Ky: m.Ky, Cb: m.Cb, cases: (m.lcs.some(used) ? m.lcs.filter(used) : [{ pu: 0, mux: 0, muy: 0, vux: 0, vuy: 0 }]).map((c) => [c.pu, c.mux, c.muy, c.vux, c.vuy]) });
  RV.reg("st_bc", {
    name: "철골보 / 기둥", short: "철골 보·기둥", prefix: "SB", steps: ["① 재료", "② 단면", "③ 길이", "④ 하중"],
    create: () => ({ mat: "SM355", fam: "H", cls: "ALL", sec: "H-400×200×8×13", Lx: 6, Ly: 6, Lb: 6, Kx: 1, Ky: 1, Cb: 1, lcs: [0, 1, 2].map(() => ({ pu: 0, mux: 0, muy: 0, vux: 0, vuy: 0 })) }),
    norm() {}, calc: (m) => STEEL.calc(inputOf(m)), hasLoad: (m) => m.lcs.some(used),
    size: (m) => `${secOf(m).name} · ${m.mat}`,
    sums(m, R) { const n = m.lcs.filter(used).length; return [`${m.mat} · Fy ${R.fy}`, secOf(m).name, `Lx ${m.Lx} · Ly ${m.Ly} · Lb ${m.Lb} m`, n ? `하중조합 ${n}개` : "아직 없음"]; },
    panels: [
      (m, R) => RV.table(["값"], [{ label: "강종", sub: "판 두께에 따라 Fy 가 달라짐", cells: [{ k: "mat", t: m.mat }] }])
        + `<div class="rv-hint">${R.error ? "" : `이 단면(가장 두꺼운 판 ${STEEL.tmaxOf(secOf(m))} mm)의 Fy = <b style="color:#1C2433">${R.fy} MPa</b>, Fu = ${R.fu} MPa. `}탄성계수 E = 210,000 MPa. 강도감소계수는 0.90 (압연 H형강 웨브 전단은 조건이 맞으면 1.0) 으로 고정입니다.</div>`,
      (m) => famBtns(m, BC_FAMS) + secPanel(m),
      (m) => RV.table(["강축 x", "약축 y"], [{ label: "좌굴 길이 L", sub: "지지점 사이 m", cells: [{ k: "Lx", t: m.Lx + " m" }, { k: "Ly", t: m.Ly + " m" }] }, { label: "유효좌굴길이 계수 K", sub: "양단 핀 1.0", cells: [{ k: "Kx", t: m.Kx }, { k: "Ky", t: m.Ky }] }])
        + RV.table(["값"], [{ label: "횡지지 길이 Lb", sub: "압축 플랜지가 옆으로 잡힌 간격 m", cells: [{ k: "Lb", t: m.Lb + " m" }] }, { label: "모멘트 분포 계수 Cb", sub: "균등 모멘트 1.0", cells: [{ k: "Cb", t: m.Cb }] }], "횡좌굴")
        + `<div class="rv-hint">보로 쓸 때는 Lb 와 Cb 가, 기둥으로 쓸 때는 L 과 K 가 중요합니다. Cb: 단순보 등분포 1.14, 가운데 집중하중 1.32, 한쪽 끝 모멘트만 1.67.</div>`,
      (m) => RV.lcTable(m, LC_ROWS) + `<div class="rv-hint">계수하중으로 구한 값을 넣습니다. 축력은 압축이 +, 인장이 − 입니다. 모두 0 인 하중조합은 검토하지 않습니다. 숫자판에는 − 가 없어서 인장은 값 칸을 눌러 자판으로 넣어 주세요.</div>`,
    ],
    act: (m, d) => actFam(m, d, BC_FAMS),
    spec(m, key) {
      const [k, si] = key.split(":"), i = +si;
      switch (k) {
        case "mat": return { title: "강종", eds: [{ t: "rail", wide: true, label: "KS 강종", vals: Object.keys(STEEL.MATERIALS), get: () => m.mat, set: (v) => { m.mat = v; } }] };
        case "sec": return secSpec(m);
        case "Lx": case "Ly": case "Lb": return RV.dimSpec(m, k, { Lx: "강축 좌굴 길이 Lx (m)", Ly: "약축 좌굴 길이 Ly (m)", Lb: "횡지지 길이 Lb (m)" }[k], range(1, 15, 0.5), "0.5 m 씩", "m");
        case "Kx": case "Ky": return RV.dimSpec(m, k, `유효좌굴길이 계수 ${k}`, [0.5, 0.65, 0.7, 0.8, 1, 1.2, 1.5, 2, 2.1], "양단 핀 1.0 · 양단 고정 0.65 · 캔틸레버 2.1", "");
        case "Cb": return RV.dimSpec(m, "Cb", "모멘트 분포 계수 Cb", [1, 1.14, 1.32, 1.67, 2.27], "균등 1.0 · 등분포 1.14 · 집중 1.32", "");
        default: { const row = LC_ROWS.find((r) => r[0] === k); if (row) return { title: `LC${i + 1} · ${row[1]} (${row[2]})`, eds: [{ t: "num", unit: /^v|^p/.test(k) ? "kN" : "kN·m", neg: k === "pu", get: () => m.lcs[i][k], set: (v) => { m.lcs[i][k] = v; } }], btns: [] }; }
      }
      return null;
    },
    report(m, R, pdf) {
      const e = secOf(m), c = R.comp, ld = this.hasLoad(m), cls = (l, lp, lr) => (l <= lp ? "조밀" : l <= lr ? "비조밀" : "세장");
      const tables = [
        { title: "폭두께비", wrap: true, left: 1, head: ["요소", "λ", "휨 λp", "휨 λr", "휨 구분", "압축 λr", "압축 구분"], w: [22, 11, 12, 12, 15, 13, 15],
          rows: R.wt.map((w) => [{ t: w[0], sub: w[5] }, w[1].toFixed(2), w[2].toFixed(2), w[3].toFixed(2), { t: cls(w[1], w[2], w[3]), st: w[1] <= w[2] ? "" : "chk" }, w[4].toFixed(2), { t: w[1] <= w[4] ? "비세장" : "세장", st: w[1] <= w[4] ? "" : "chk" }]) },
        { title: "압축 · 인장 강도", left: 1, head: ["항목", "값"], w: [60, 40], rows: c.modes.map((x) => [`${x[0]}` + (x[1] ? ` · KL/r ${x[1].toFixed(1)}` : "") + " — Fe <small>MPa</small>", x[2].toFixed(1)]).concat([["지배 좌굴", c.gov[0]], ["세장판 감소 Q · Fcr <small>MPa</small>", `${c.q.toFixed(3)} · ${c.fcr.toFixed(1)}`],
          ["압축 φPn <small>kN</small>", { t: kN(c.phiPn), st: "cap" }], ["인장 φPn = 0.9·Fy·Ag <small>kN</small>", { t: kN(R.tens.phiPn), st: "cap" }], ["가장 큰 세장비 KL/r", { t: c.klMax.toFixed(1), st: c.klMax > 200 ? "chk" : "", sub: "200 이하 권장" }]]) },
        { title: "휨 강도", head: ["", "강축 x", "약축 y"], rows: [["소성 Mp <small>kN·m</small>", kNm(R.mx.mp), kNm(R.my.mp)]].concat(R.mx.lp !== undefined ? [["Lp · Lr <small>m</small>", `${(R.mx.lp / 1e3).toFixed(2)} · ${(R.mx.lr / 1e3).toFixed(2)}`, "–"], ["횡좌굴 구간 (Lb " + m.Lb + " m)", R.mx.zone, "–"]] : [],
          [["지배", R.mx.gov, R.my.gov], ["공칭 Mn <small>kN·m</small>", kNm(R.mx.mn), kNm(R.my.mn)], ["설계 φMn <small>kN·m</small>", { t: kNm(R.phiMnx), st: "cap" }, { t: kNm(R.phiMny), st: "cap" }]]) },
        { title: "전단 강도", head: ["", "강축 방향 Vy", "약축 방향 Vx"], rows: [["전단 면적 Aw <small>mm²</small>", `${R.sh.y.aw.toFixed(0)} (${R.sh.y.lab})`, `${R.sh.x.aw.toFixed(0)} (${R.sh.x.lab})`], ["Cv · φv", `${R.sh.y.cv === null ? "–" : R.sh.y.cv.toFixed(3)} · ${R.sh.y.phi}`, `${R.sh.x.cv === null ? "–" : R.sh.x.cv.toFixed(3)} · ${R.sh.x.phi}`],
          ["설계 φVn <small>kN</small>", { t: kN(R.sh.y.phiVn), st: "cap" }, { t: kN(R.sh.x.phiVn), st: "cap" }]] },
      ];
      if (ld) tables.push({ title: "하중조합 검토 (조합력 H1-1 · 전단)", wrap: true, head: ["LC", "Pu", "Pu/φPn", "Mux/φMnx", "Muy/φMny", "조합력 비", "Vuy 비", "Vux 비"], w: [8, 12, 13, 15, 15, 14, 12, 11],
        rows: R.cases.map((x) => [`${x.no}`, { t: `${x.pu}`, sub: x.tension ? "인장" : "압축" }, x.pR.toFixed(3), x.rx.toFixed(3), x.ry.toFixed(3), Object.assign(RV.ratioCell(x.ratio), { sub: x.eq }), RV.ratioCell(x.vyR), RV.ratioCell(x.vxR)]) });
      return { kind: "철골보 / 기둥", name: m.name, size: this.size(m), loaded: ld, ok: R.ok, maxRatio: R.maxRatio,
        info: [["기준", "KDS 41 30 10 : 2022 (하중저항계수설계법)"], ["재료", `${m.mat} · Fy ${R.fy} · Fu ${R.fu} MPa · E 210,000 MPa`], ["단면", `${e.name} · A ${f(e.A)} cm² · Zx ${f(e.Zx)} · Zpx ${f(e.Zpx)} cm³ · rx ${f(e.rx)} · ry ${f(e.ry)} cm`],
          ["길이", `Lx ${m.Lx} m (Kx ${m.Kx}) · Ly ${m.Ly} m (Ky ${m.Ky}) · Lb ${m.Lb} m · Cb ${m.Cb}`]],
        figs: [{ label: e.name, svg: secSvg(e, m.fam, pdf ? 150 : 140, pdf ? 170 : 160), lines: [dimText(e)] }], tables, warns: R.warn.concat(R.notes),
        foot: "압축 E3 · E4 · E7, 휨 F2 · F3 · F6 ~ F8 · F10, 전단 G2 ~ G7, 조합력 H1 (PC Basic Design 의 철골보 / 기둥과 같은 식). 인장 파단 · 접합부 · 처짐은 따로 검토해야 합니다." };
    },
    quick(m, R) {
      const g = R.cases.reduce((a, b) => (Math.max(b.ratio, b.vyR, b.vxR) > Math.max(a.ratio, a.vyR, a.vxR) ? b : a));
      return { tables: [{ title: `검토비 (가장 불리한 LC${g.no})`, head: ["값"], rows: [["조합력 " + g.eq, RV.ratioCell(g.ratio, undefined, 2)], ["전단 Vuy", RV.ratioCell(g.vyR, undefined, 2)], ["전단 Vux", RV.ratioCell(g.vxR, undefined, 2)]] },
        { title: "설계강도", head: ["값"], note: "kN, kN·m", rows: [["압축 φPn", { t: kN(R.comp.phiPn), st: "cap" }], ["인장 φPn", { t: kN(R.tens.phiPn), st: "cap" }], ["φMnx", { t: kNm(R.phiMnx), st: "cap" }], ["φMny", { t: kNm(R.phiMny), st: "cap" }], ["φVny", { t: kN(R.sh.y.phiVn), st: "cap" }]] }],
        detail: `지배 좌굴: ${R.comp.gov[0]} · Fcr ${R.comp.fcr.toFixed(0)} MPa · Q ${R.comp.q.toFixed(2)}<br>휨 지배: ${R.mx.gov}${R.mx.zone ? ` (${R.mx.zone})` : ""}` };
    },
  });
})();
