// StrCAD 부재검토 — RC 보 화면 (재료 · 형식 · 배근 · 하중 · 검토서).  계산은 calc_beam.js (BEAM), 틀은 app.js, 공용 도구는 rv.js
"use strict";
(function () {
  const { esc, f2, range } = RV;
  const FORM_NAMES = { 1: "전단면", 2: "양단부", 3: "불연속부" };
  const DEF = { phiF: 0.85, phiV: 0.75, kcr: 210, frame: "omf", span: 0, ldMode: "mv", wD: 0, wL: 0, bSelf: true };
  // 하중 방식 ldMode: "mv" = 단면마다 Mu · Vu 를 직접,  "dl" = 고정 · 활하중(등분포 kN/m) + 순경간 + 양 끝 조건 → Mu · Vu 계산 + 처짐 검토 (calc_span.js)
  const isDl = (m) => m.ldMode === "dl", selfOf = (m) => (m.bSelf ? 24 * m.b * m.h / 1e6 : 0), r1 = (v) => Math.round(v * 10) / 10;
  function dlLoads(m) {        // → {wd, wl, wu, txt, f, loads:[{mn, mp, vu}]} 또는 null (경간이 없을 때)
    if (!isDl(m) || !(m.span > 0)) return null;
    const wd = m.wD + selfOf(m), wl = m.wL, u1 = 1.4 * wd, u2 = 1.2 * wd + 1.6 * wl, wu = Math.max(u1, u2), L = m.span, f = SPAN.forces(wu, L, m.e1, m.e2), n = m.secs.length;
    const vq = f.cant ? wu * L / 2 : Math.max(Math.abs(f.V1 - wu * L / 4), Math.abs(f.V1 - wu * 3 * L / 4)), mid = { mn: f.cant ? wu * L * L / 8 : 0, mp: f.Mpos, vu: vq };
    const mE = Math.max(f.M1, f.M2), vE = Math.max(f.V1, f.V2);
    const loads = n === 1 ? [{ mn: mE, mp: f.Mpos, vu: vE }] : n === 2 ? [{ mn: mE, mp: 0, vu: vE }, mid] : [{ mn: f.M1, mp: 0, vu: f.V1 }, mid, { mn: f.M2, mp: 0, vu: f.V2 }];
    loads.forEach((l) => { l.mn = r1(l.mn); l.mp = r1(l.mp); l.vu = r1(l.vu); });
    return { wd, wl, wu, txt: u1 > u2 ? "1.4D" : "1.2D + 1.6L", f, loads };
  }
  const effSecs = (m, dl) => (dl ? m.secs.map((s, i) => Object.assign({}, s, dl.loads[i])) : m.secs);
  // 처짐 검토 (사용하중).  균열 단면: 중앙 = 하부근 인장, 끝 = 상부근 인장 (반대쪽 철근은 압축철근으로 넣음)
  function deflOf(m, dl) {
    const n = m.secs.length, ec = SPAN.ecOf(m.fck), nr = SPAN.ES / ec;
    const geo = (s) => { const ly = BEAM.layersOf(s, m.b, m.h, m.cc), side = (t) => { const a = ly.filter((l) => l.tag[0] === t), cnt = a.reduce((x, l) => x + l.n, 0); return { as: cnt * BEAM.BARS[t === "t" ? s.tb : s.bb][1], y: cnt ? a.reduce((x, l) => x + l.n * l.y, 0) / cnt : 0 }; }; return { top: side("t"), bot: side("b") }; };
    const g = m.secs.map(geo), mid = g[n === 1 ? 0 : 1], ga = g[0], gb = g[n === 3 ? 2 : 0];
    const icrTop = (q) => SPAN.iCracked(m.b, q.top.as, m.h - q.top.y, nr, q.bot.as, m.h - q.bot.y);
    const cant = dl.f.cant, sup = cant ? (dl.f.fixedEnd === 1 ? ga : gb) : null;
    const D = SPAN.deflect({ b: m.b, h: m.h, fck: m.fck, L: m.span, e1: m.e1, e2: m.e2, wd: dl.wd, wl: dl.wl, icr: { mid: SPAN.iCracked(m.b, mid.bot.as, mid.bot.y, nr, mid.top.as, mid.top.y), e1: icrTop(ga), e2: icrTop(gb) },
      rhoC: cant ? sup.bot.as / (m.b * (m.h - sup.top.y)) : mid.top.as / (m.b * mid.bot.y) });
    D.okLive = D.live <= D.aLive + 1e-9; D.okLong = D.long <= D.aLong + 1e-9; D.okLong2 = D.long <= D.aLong2 + 1e-9;
    return D;
  }      // PC 프로그램 기본값과 같음. span = 순경간 m (0 = 안 넣음)
  const REBAR_KEYS = ["tn1", "tn2", "tb", "bn1", "bn2", "bb", "vb", "vl", "vs", "maxN"];

  function newSec(kind) {     // kind: "end" 단부 | "mid" 중앙
    const end = kind === "end";
    return { tn1: end ? 4 : 3, tn2: 0, tb: "D22", bn1: end ? 3 : 4, bn2: 0, bb: "D22", vb: "D10", vl: 2, vs: end ? 150 : 200, maxN: 0, mn: 0, mp: 0, vu: 0 };
  }
  function setForm(m, n) {     // 단면 구성 1 · 2 · 3개 로 바꾸기 (있던 값은 최대한 살림)
    const old = m.secs, k = old.length;
    if (n === k) return;
    const mid = k === 1 ? old[0] : old[1], end = old[0], end2 = k === 3 ? old[2] : old[0];
    const cp = (s) => JSON.parse(JSON.stringify(s));
    m.secs = n === 1 ? [cp(mid)] : n === 2 ? [cp(end), cp(mid)] : [cp(end), cp(mid), cp(end2)];
  }
  const labelsOf = (m) => BEAM.LABELS[m.secs.length];
  const autoMax = (m, sec, bar) => BEAM.maxBars(m.b, m.cc, sec.vb, bar);
  const maxOf = (m, sec, bar) => sec.maxN || autoMax(m, sec, bar);
  const rb = (n, bar) => (n > 0 ? `${n}-${bar}` : "없음");
  const rb2 = (n1, n2, bar) => `${n1}${n2 ? "+" + n2 : ""}-${bar}`;
  const stir = (s) => `${s.vl}-${s.vb}@${s.vs}`;

  // 보 단면 (실제 비율). hl = 강조할 단 "tn1" | "tn2" | "bn1" | "bn2".  dims = true 면 폭 · 춤 치수선을 같이 그림
  //   스터럽: 바깥 테두리 + leg 수가 2 보다 많으면 안쪽 다리를 같은 간격으로 그림
  function secSvg(m, sec, w, h, hl, dims) {
    const ml = dims ? 30 : 4, mb = dims ? 24 : 4, mt = 4, mr = 4;
    const sc = Math.min((w - ml - mr) / m.b, (h - mt - mb) / m.h), W = m.b * sc, H = m.h * sc, x0 = ml + (w - ml - mr - W) / 2, y0 = mt + (h - mt - mb - H) / 2;
    const ds = BEAM.BARS[sec.vb][0], c = m.cc * sc, sw = Math.max(ds * sc, 1.5);
    let o = `<rect x="${x0}" y="${y0}" width="${W}" height="${H}" fill="#F6F7FA" stroke="#1C2433" stroke-width="2"></rect>`
      + `<rect x="${x0 + c}" y="${y0 + c}" width="${Math.max(W - 2 * c, 2)}" height="${Math.max(H - 2 * c, 2)}" rx="${3 + ds * sc}" fill="none" stroke="#5F6B80" stroke-width="${sw}"></rect>`;
    for (let j = 1; j < sec.vl - 1; j++) {          // 안쪽 스터럽 다리 (등간격)
      const x = x0 + c + (W - 2 * c) * j / (sec.vl - 1);
      o += `<line x1="${x.toFixed(1)}" y1="${y0 + c}" x2="${x.toFixed(1)}" y2="${y0 + H - c}" stroke="#5F6B80" stroke-width="${sw}"></line>`;
    }
    const key = { top1: "tn1", top2: "tn2", bot1: "bn1", bot2: "bn2" };
    for (const l of BEAM.layersOf(sec, m.b, m.h, m.cc)) {
      const r = Math.max(l.db / 2 * sc, 2.6), xa = x0 + (m.cc + ds + l.db / 2) * sc, xb = x0 + W - (m.cc + ds + l.db / 2) * sc, y = y0 + l.y * sc;
      const on = key[l.tag] === hl, col = on ? "#B45309" : l.tag[0] === "t" ? "#14213D" : "#2F5BEA";
      for (let i = 0; i < l.n; i++) {
        const x = l.n === 1 ? (xa + xb) / 2 : xa + (xb - xa) * i / (l.n - 1);
        o += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r.toFixed(1)}" fill="${col}"></circle>`;
      }
    }
    if (dims) o += RV.dimH(x0, x0 + W, y0 + H + 10, m.b) + RV.dimV(x0 - 10, y0, y0 + H, m.h);
    return RV.svg(w, h, o, `보 단면 ${m.b} × ${m.h}`);
  }
  // 보 입면 띠 (단면 구성)
  function elevSvg(n, w, act) {
    const h = 40, L = w - 44, x0 = 22;
    const parts = n === 1 ? [[0, 1]] : [[0, .25], [.25, .75], [.75, 1]], names = n === 1 ? ["전단면"] : n === 2 ? ["단부", "중앙", "단부"] : BEAM.LABELS[3];
    let o = `<rect x="8" y="2" width="14" height="${h - 4}" fill="#5F6B80"></rect><rect x="${w - 22}" y="2" width="14" height="${h - 4}" fill="#5F6B80"></rect>`;
    parts.forEach(([a, b], i) => {
      const idx = n === 2 ? (i === 1 ? 1 : 0) : i, on = act === idx, mid = names[i] === "중앙" || n === 1;
      o += `<rect x="${x0 + L * a}" y="9" width="${L * (b - a)}" height="${h - 18}" fill="${on ? "#EAF0FF" : mid ? "#F6F7FA" : "#DCE1EA"}" stroke="${on ? "#2F5BEA" : "#5F6B80"}" stroke-width="${on ? 2 : 1}"></rect>`
        + `<text x="${x0 + L * (a + b) / 2}" y="${h / 2 + 4}" text-anchor="middle" font-size="11" font-weight="${on ? 800 : 500}" fill="${on ? "#1D3FB8" : "#1C2433"}">${names[i]}</text>`;
    });
    if (n === 3) o += `<line x1="0" y1="${h / 2}" x2="8" y2="${h / 2}" stroke="#1C2433" stroke-width="6"></line>`;
    return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="보 입면: ${FORM_NAMES[n]}">${o}</svg>`;
  }
  const secLines = (s) => [`상 ${rb2(s.tn1, s.tn2, s.tb)}`, `하 ${rb2(s.bn1, s.bn2, s.bb)}`, stir(s)];
  function picsHtml(m, hlKey, click) {
    const L = labelsOf(m), big = m.secs.length === 1, hi = hlKey ? hlKey.split(":") : null;
    return RV.pics(m.secs.map((s, i) => { const on = hi && +hi[1] === i; return { svg: secSvg(m, s, big ? 140 : 112, big ? 170 : 140, on ? hi[0] : null, true), title: L[i], lines: secLines(s), on, attr: click ? `data-pop="pic:${i}"` : "" }; }), click);
  }

  RV.reg("beam", {
    name: "RC 보", short: "보", desc: "휨 · 전단 · 균열", prefix: "B",
    create: () => Object.assign({ fck: 24, fy: 400, fys: 400, b: 400, h: 700, cc: 40, secs: [newSec("end"), newSec("mid")], e1: { k: "fix", r: 0.5 }, e2: { k: "fix", r: 0.5 } }, DEF),
    norm(m) {              // 예전에 저장한 부재에 새 항목(계수 · 골조 · 단면별 1단 최대 · 경간)을 채움
      for (const k in DEF) if (m[k] === undefined) m[k] = DEF[k];
      m.secs.forEach((s) => { if (s.maxN === undefined) s.maxN = m.maxN || 0; });
      delete m.maxN;
      if (!m.e1) m.e1 = { k: "fix", r: 0.5 }; if (!m.e2) m.e2 = { k: "fix", r: 0.5 };
    },
    calc(m) {
      const dl = dlLoads(m), R = BEAM.calc({ b: m.b, h: m.h, cc: m.cc, fck: m.fck, fy: m.fy, fys: m.fys, phiF: m.phiF, phiV: m.phiV, kcr: m.kcr, frame: m.frame, span: m.span, sections: effSecs(m, dl) });
      R.extraWarn = [];
      if (dl && dl.wu > 0) {
        const D = deflOf(m, dl), mm = (v) => v.toFixed(1) + " mm"; R.dl = dl; R.defl = D;
        R.checks.push({ sec: "", name: "처짐: 활하중 순간처짐", val: mm(D.live), lim: `L/360 = ${mm(D.aLive)} 이하`, st: D.okLive ? "ok" : "ng", ref: "KDS 14 20 30 표 4.2-2" },
          { sec: "", name: "처짐: 장기처짐 + 활하중 순간처짐", val: mm(D.long), lim: `L/240 = ${mm(D.aLong)} 이하`, st: D.okLong ? "ok" : "ng", ref: "KDS 14 20 30 표 4.2-2" },
          { sec: "", name: "처짐: 손상되기 쉬운 비구조 요소가 있을 때", val: mm(D.long), lim: `L/480 = ${mm(D.aLong2)} 이하`, st: D.okLong2 ? "ok" : "chk", ref: "KDS 14 20 30 표 4.2-2" });
        if (!D.okLive) R.extraWarn.push(`처짐: 활하중 순간처짐 ${mm(D.live)} > L/360 = ${mm(D.aLive)}`);
        if (!D.okLong) R.extraWarn.push(`처짐: 장기처짐 ${mm(D.long)} > L/240 = ${mm(D.aLong)}`);
        if (dl.f.cant && (dl.f.fixedEnd === 1 ? m.e1 : m.e2).k !== "fix") R.extraWarn.push("한쪽이 자유인 캔틸레버는 반대쪽을 완전 고정으로 보고 계산했습니다.");
        if (!D.okLive || !D.okLong) R.ok = false;
        R.maxRatio = Math.max(R.maxRatio, D.live / D.aLive, D.long / D.aLong);
      }
      return R;
    },
    hasLoad: (m) => (isDl(m) ? m.span > 0 && m.wD + selfOf(m) + m.wL > 0 : m.secs.some((s) => s.mn > 0 || s.mp > 0 || s.vu > 0)),
    size: (m) => `${m.b} × ${m.h}`,
    sums(m, R) {
      const mx = (k) => Math.max(...m.secs.map((s) => s[k]));
      return [`fck ${m.fck} · SD${m.fy}`, `${m.b} × ${m.h}`, `단면 ${m.secs.length}개`, !this.hasLoad(m) ? "아직 없음" : isDl(m) ? `D ${r1(m.wD + selfOf(m))} · L ${m.wL} kN/m` : `Mu ${Math.max(mx("mn"), mx("mp"))} · Vu ${mx("vu")}`];
    },
    panels: [
      (m) => RV.table(["값"], [RV.matRows.fck(m), RV.matRows.fy(m, "주근 fy", "상 · 하부근"),
        { label: "스터럽 fys", sub: "전단철근", cells: [{ k: "fys", t: `SD${m.fys}` }] }, RV.matRows.frame(m), RV.matRows.phiF(m), RV.matRows.phiV(m), RV.matRows.kcr(m)])
        + `<div class="rv-hint">${m.frame === "omf" ? "보통모멘트골조: 휨 · 전단 · 균열만 검토합니다." : `${RV.FRAMES[m.frame]}: 휨 · 전단 · 균열에 더해 내진 상세(접합면 휨강도 비, 후프 간격${m.frame === "smf" ? ", 주근비, 보 폭" : ""})를 같이 검토합니다. 설계전단력 Vu 는 내진 기준에 맞게 구한 값을 넣어 주세요.`}</div>`,
      (m) => {
        const n = m.secs.length;
        return `<div class="rv-hint"><b style="color:#1C2433">단면 구성</b></div>
          <div class="rv-pics">${[1, 2, 3].map((k) => `<button class="rv-pic${k === n ? " on" : ""}" data-set="form" data-v="${k}" style="flex-direction:column;align-items:stretch;gap:4px"><span class="t"><b>${FORM_NAMES[k]}</b></span>${elevSvg(k, 200).replace('width="200"', 'width="100%"')}</button>`).join("")}</div>`
          + RV.table(["값"], [
            { label: "이름", cells: [{ k: "name", t: esc(m.name) }] },
            { label: "폭 b", sub: "mm", cells: [{ k: "b", t: m.b }] },
            { label: "춤 h", sub: "mm", cells: [{ k: "h", t: m.h }] },
            { label: "피복", sub: "스터럽 바깥까지 mm", cells: [{ k: "cc", t: m.cc }] },
            { label: "순경간 L", sub: "처짐 · 깊은 보 검토용 (안 넣어도 됨)", cells: [{ k: "span", t: m.span ? m.span + " m" : "안 넣음", dim: !m.span }] },
          ]);
      },
      (m, R, pk) => {
        const L = labelsOf(m), row = (label, key, bar, sub) => ({ label, sub, cells: m.secs.map((s, i) => ({ k: `${key}:${i}`, t: rb(s[key], s[bar]), dim: !s[key], over: key[2] === "1" && s[key] > maxOf(m, s, s[bar]) })) });
        return picsHtml(m, pk && /^(tn|bn|pic)/.test(pk) ? pk : null, true)
          + RV.table(L, [row("상부 1단", "tn1", "tb"), row("상부 2단", "tn2", "tb"), row("하부 2단", "bn2", "bb"), row("하부 1단", "bn1", "bb"),
            { label: "스터럽", cells: m.secs.map((s, i) => ({ k: `st:${i}`, t: `${s.vb}@${s.vs}` })) },
            { label: "leg 수", cells: m.secs.map((s, i) => ({ k: `vl:${i}`, t: s.vl })) },
            { label: "1단 최대 개수", sub: "자동 = 순간격 25 mm", cells: m.secs.map((s, i) => ({ k: `maxN:${i}`, t: s.maxN ? `직접 ${s.maxN}` : `자동 ${autoMax(m, s, s.bb)}`, dim: !s.maxN })) }]);
      },
      (m, R) => {
        const L = labelsOf(m), row = (label, sub, key) => ({ label, sub, cells: m.secs.map((s, i) => ({ k: `${key}:${i}`, t: s[key] || "0", dim: !s[key] })) });
        const modes = `<div class="rv-pics">${[["mv", "Mu · Vu 직접", "단면마다 계수하중 값을 넣기"], ["dl", "DL · LL (처짐 계산)", "등분포 고정 · 활하중과 경간"]].map(([k, n, d]) => `<button class="rv-pic${m.ldMode === k ? " on" : ""}" data-set="ldMode" data-v="${k}" style="min-height:56px"><span class="t"><b>${n}</b><span>${d}</span></span></button>`).join("")}</div>`;
        if (isDl(m)) {
          const dl = R.dl, D = R.defl, f1 = (v) => v.toFixed(1);
          return modes + RV.table(["값"], [{ label: "순경간 L", sub: "m (꼭 넣기)", cells: [{ k: "span", t: m.span ? m.span + " m" : "안 넣음", dim: !m.span }] },
            { label: "왼쪽 끝", sub: "고정 · 고정률 · 핀 · 자유", cells: [{ k: "e1", t: SPAN.endText(m.e1) }] }, { label: "오른쪽 끝", sub: "고정 · 고정률 · 핀 · 자유", cells: [{ k: "e2", t: SPAN.endText(m.e2) }] },
            { label: "보 자중", sub: `${m.b} × ${m.h} = ${(24 * m.b * m.h / 1e6).toFixed(2)} kN/m`, cells: [{ k: "bSelf", t: m.bSelf ? "포함" : "미포함" }] },
            { label: "고정하중 DL", sub: m.bSelf ? "자중을 뺀 값 kN/m" : "자중까지 넣은 값 kN/m", cells: [{ k: "wD", t: m.wD || "0", dim: !m.wD }] }, { label: "활하중 LL", sub: "kN/m", cells: [{ k: "wL", t: m.wL || "0", dim: !m.wL }] }])
            + (!m.span ? `<div class="rv-hint"><b style="color:#C2362B">순경간 L 을 넣어야 계산됩니다.</b></div>` : !dl ? "" : `<div class="rv-hint">계수하중 wu = ${dl.wu.toFixed(2)} kN/m (${dl.txt})<br>`
              + L.map((nm, i) => `${nm}${L.length === 3 && i !== 1 ? (i ? " (오른쪽)" : " (왼쪽)") : ""}: Mu(−) ${dl.loads[i].mn} · Mu(+) ${dl.loads[i].mp} kN·m · Vu ${dl.loads[i].vu} kN`).join("<br>")
              + (D ? `<br>처짐: 활하중 ${f1(D.live)} mm (L/360 = ${f1(D.aLive)}) · 장기 ${f1(D.long)} mm (L/240 = ${f1(D.aLong)})` : "") + `<br>전단은 받침 중심의 값입니다 (d 만큼 떨어진 곳으로 줄이지 않음).</div>`);
        }
        return modes + `<div style="display:flex;justify-content:center">${elevSvg(m.secs.length, 300)}</div>`
          + RV.table(L, [row("Mu (−)", "상부 인장 kN·m", "mn"), row("Mu (+)", "하부 인장 kN·m", "mp"), row("Vu", "전단 kN", "vu")])
          + `<div class="rv-hint">계수하중으로 구한 값을 크기만 넣습니다. 0 이면 그 항목은 검토하지 않습니다.</div>`;
      },
    ],
    act(m, d) { if (d.set === "form") { setForm(m, +d.v); return true; } if (d.set === "ldMode") { m.ldMode = d.v; return true; } return false; },
    spec(m, key) {
      const [k, si] = key.split(":"), i = +si, s = m.secs[i], L = labelsOf(m), multi = m.secs.length > 1;
      const copyBtn = (keys) => (multi ? [{ t: "다른 단면에 복사", fn: () => { m.secs.forEach((x) => keys.forEach((q) => { x[q] = s[q]; })); STR.toast("모든 단면에 넣었습니다"); } }] : []);
      const ttl = (n) => (multi ? `${L[i]} · ${n}` : n);
      const ms = RV.matSpec(m, k); if (ms) return ms;
      switch (k) {
        case "e1": case "e2": { const e = m[k]; return { title: k === "e1" ? "왼쪽 끝" : "오른쪽 끝", eds: [{ t: "rail", wide: true, label: "종류", vals: ["fix", "part", "pin", "free"], fmt: (v) => SPAN.KINDS[v], get: () => e.k, set: (v) => { e.k = v; } },
          { t: "rail", label: "고정률 (0 = 핀, 1 = 고정) — 종류가 고정률일 때만 씀", vals: range(0.1, 0.9, 0.1), fmt: (v) => v.toFixed(1), get: () => e.r, set: (v) => { e.r = v; e.k = "part"; }, direct: { unit: "", max: 1 } }] }; }
        case "bSelf": return { title: "보 자중", eds: [{ t: "rail", wide: true, label: "콘크리트 24 kN/m³ × 단면을 고정하중에 더할지", vals: [true, false], fmt: (v) => (v ? "포함" : "미포함"), get: () => m.bSelf, set: (v) => { m.bSelf = v; } }] };
        case "wD": return RV.numSpec(m.bSelf ? "고정하중 DL (자중 빼고)" : "고정하중 DL (자중까지)", "kN/m", () => m.wD, (v) => { m.wD = v; });
        case "wL": return RV.numSpec("활하중 LL", "kN/m", () => m.wL, (v) => { m.wL = v; });
        case "b": return RV.dimSpec(m, "b", "폭 b (mm)", range(200, 1200, 50), "50 mm 씩");
        case "h": return RV.dimSpec(m, "h", "춤 h (mm)", range(300, 2000, 50), "50 mm 씩");
        case "cc": return RV.dimSpec(m, "cc", "피복 (mm)", [20, 30, 40, 50, 60, 80, 100], "스터럽 바깥까지");
        case "span": return { title: "순경간 L (m)", eds: [{ t: "rail", label: "0 = 안 넣음", vals: [0].concat(range(3, 15, 0.5)), fmt: (v) => (v ? v : "안 넣음"), get: () => m.span, set: (v) => { m.span = v; }, direct: { unit: "m" } }] };
        case "maxN": return { title: ttl("1단 최대 개수"), eds: [{ t: "rail", label: `자동 = 순간격 25 mm 또는 철근 지름 (지금 ${autoMax(m, s, s.bb)}개)`, vals: [0].concat(range(2, 14)), fmt: (v) => (v ? v : "자동"), get: () => s.maxN, set: (v) => { s.maxN = v; } }], btns: copyBtn(["maxN"]) };
        case "pic": return { title: `${L[i]} 단면`, plain: true, eds: [], btns: copyBtn(REBAR_KEYS) };
        case "tn1": case "tn2": case "bn1": case "bn2": {
          const top = k[0] === "t", bar = top ? "tb" : "bb", first = k[2] === "1", k2 = (top ? "tn" : "bn") + "2", mxn = () => maxOf(m, s, s[bar]);
          const eds = [{ t: "rail", label: "개수", vals: range(first ? 2 : 0, 14), get: () => s[k], set: (v) => { s[k] = v; }, lock: (v) => v > mxn(), note: () => (s[k] > mxn() ? `1단 최대 ${mxn()}개를 넘음` : s[k] === mxn() ? `가득 ${s[k]} / ${mxn()}` : `${s[k]} / 최대 ${mxn()}`) },
            { t: "rail", label: `지름 (${top ? "상부" : "하부"} 1 · 2단 같이)`, vals: RV.MAIN_BARS, get: () => s[bar], set: (v) => { s[bar] = v; } }];
          const btns = copyBtn([k, bar]);
          if (first) btns.unshift({ t: "넘는 만큼 2단으로", show: () => s[k] > mxn(), fn: () => { const over = s[k] - mxn(); s[k] = mxn(); s[k2] = Math.min(s[k2] + over, 14); } });
          return { title: ttl(`${top ? "상부" : "하부"} ${first ? 1 : 2}단`), eds, btns };
        }
        case "st": return RV.barSpec(ttl("스터럽"), s, "vb", "vs", RV.STIR_BARS, copyBtn(["vb", "vs"]));
        case "vl": return { title: ttl("스터럽 leg 수"), eds: [{ t: "rail", label: "leg 수 (그림에 같은 간격으로 그려짐)", vals: [2, 3, 4, 5, 6], get: () => s.vl, set: (v) => { s.vl = v; } }], btns: copyBtn(["vl"]) };
        case "mn": case "mp": case "vu": {
          const nm = { mn: "Mu (−) 상부 인장", mp: "Mu (+) 하부 인장", vu: "Vu 전단" }[k];
          return RV.numSpec(ttl(nm), k === "vu" ? "kN" : "kN·m", () => s[k], (v) => { s[k] = v; }, copyBtn([k]));
        }
      }
      return null;
    },
    // 검토서 내용.  pdf = true 면 PDF 용 (그림 크기만 다름)
    report(m, R, pdf) {
      const L = labelsOf(m), S = R.sections, head = [""].concat(L);
      const es = effSecs(m, R.dl), tr = (name, f) => [name].concat(S.map((s, i) => f(s, es[i])));
      const fl = (k, key) => [tr(`Mu (${k === "neg" ? "−" : "+"}) <small>kN·m</small>`, (s, c) => c[key].toFixed(1)),
        tr("설계강도 φMn <small>kN·m</small>", (s) => (s.flex[k] ? s.flex[k].phiMn.toFixed(1) : "–")),
        tr("검토비 Mu / φMn", (s) => (s.flex[k] ? RV.ratioCell(s.flex[k].ratio, s.flex[k].ok) : { t: "–", st: "z" }))];
      const tables = [
        { title: "휨 강도", head, rows: fl("neg", "mn").concat([null], fl("pos", "mp"), [null, tr("상부 철근량 As <small>mm²</small>", (s) => s.asTop.toFixed(0)), tr("하부 철근량 As <small>mm²</small>", (s) => s.asBot.toFixed(0))]) },
        { title: "전단 강도", head, rows: [tr("Vu <small>kN</small>", (s) => s.shear.vu.toFixed(1)), tr("콘크리트 φVc <small>kN</small>", (s) => s.shear.phiVc.toFixed(1)), tr("철근 φVs <small>kN</small>", (s) => (m.phiV * s.shear.vsProv).toFixed(1)),
          tr("전단철근량 Av/s <small>mm²/m</small>", (s) => s.shear.avs.toFixed(0)), tr("스터럽", (s, c) => stir(c)), tr("검토비 Vu / φVn", (s) => RV.ratioCell(s.ratioV, s.shear.ok && s.shear.sOk))] },
      ];
      if (R.seis) tables.push({ title: `내진 상세 (${R.seis.name})`, wrap: true, left: 2, head: ["단면", "항목", "값", "기준"], w: [14, 40, 16, 30],
        rows: R.seis.rows.flatMap((r) => r.items.map((it) => [r.label, it.name, { t: it.val, st: it.ok ? "ok" : "ng" }, it.lim])) });
      if (R.dl) {
        const dl = R.dl, D = R.defl, f1 = (v) => v.toFixed(1), e4 = (v) => (v / 1e9).toFixed(2);
        tables.unshift({ title: "하중 (DL · LL) 과 부재력", left: 1, head: ["항목", "값"], w: [56, 44], rows: [["고정하중 D" + (m.bSelf ? ` (자중 ${selfOf(m).toFixed(2)} 포함)` : "") + " <small>kN/m</small>", dl.wd.toFixed(2)], ["활하중 L <small>kN/m</small>", dl.wl.toFixed(2)],
          [`계수하중 wu (${dl.txt}) <small>kN/m</small>`, dl.wu.toFixed(2)], ["순경간 · 끝 조건", `${m.span} m · 왼쪽 ${SPAN.endText(m.e1)} · 오른쪽 ${SPAN.endText(m.e2)}`],
          ["끝 모멘트 M1 · M2 <small>kN·m</small>", `${f1(dl.f.M1)} · ${f1(dl.f.M2)}`], ["최대 정모멘트 <small>kN·m</small>", f1(dl.f.Mpos)], ["받침 전단 V1 · V2 <small>kN</small>", `${f1(dl.f.V1)} · ${f1(dl.f.V2)}`]] });
        if (D) tables.push({ title: "처짐 (사용하중)", left: 1, head: ["항목", "값"], w: [56, 44], rows: [["Ec <small>MPa</small> · n = Es/Ec", `${D.ec.toFixed(0)} · ${D.n.toFixed(2)}`], ["Ig <small>×10⁹ mm⁴</small> · Mcr <small>kN·m</small>", `${e4(D.ig)} · ${f1(D.mcr)}`],
          ["Ie (D) · Ie (D+L) <small>×10⁹ mm⁴</small>", `${e4(D.D.ie)} · ${e4(D.DL.ie)}`], ["순간처짐 Δ(D) · Δ(D+L) <small>mm</small>", `${f1(D.dD)} · ${f1(D.dDL)}`],
          ["활하중 순간처짐 Δ(D+L) − Δ(D) <small>mm</small>", { t: f1(D.live), st: D.okLive ? "ok" : "ng", sub: `L/360 = ${f1(D.aLive)}` }], [`지속하중 처짐 Δ(D + ${D.sus}L) <small>mm</small>`, f1(D.dS)], ["장기 계수 λΔ = ξ/(1 + 50ρ′), ξ = " + D.xi.toFixed(1), D.lam.toFixed(2)],
          ["장기처짐 + 활하중 순간처짐 <small>mm</small>", { t: f1(D.long), st: D.okLong ? "ok" : "ng", sub: `L/240 = ${f1(D.aLong)} · L/480 = ${f1(D.aLong2)}` }]] });
      }
      tables.push(RV.checksTable(R.checks));
      return { kind: "RC 보", name: m.name, size: this.size(m), loaded: this.hasLoad(m), ok: R.ok, maxRatio: R.maxRatio,
        info: [["기준", "KDS 14 20 : 2022 (KDS 41 20 00)"], ["재료", `fck ${m.fck} · fy ${m.fy} · fys ${m.fys} MPa`], ["단면", `${m.b} × ${m.h} mm · 피복 ${m.cc} mm${m.span ? ` · 순경간 ${m.span} m` : ""}`], ["골조 · 계수", `${RV.FRAMES[m.frame]} · φf ${f2(m.phiF)} · φv ${f2(m.phiV)} · κcr ${m.kcr}`]],
        figs: m.secs.map((s, i) => ({ label: L[i], svg: secSvg(m, s, pdf ? 150 : m.secs.length === 1 ? 140 : 112, pdf ? 170 : m.secs.length === 1 ? 170 : 140, null, true), lines: secLines(s) })),
        tables, warns: S.flatMap((s) => s.warn.map((w) => (L.length > 1 ? `[${s.label}] ` : "") + w)).concat(R.extraWarn || []),
        foot: "휨 · 균열 KDS 14 20 20, 전단 KDS 14 20 22, 처짐 KDS 14 20 30, 피복 · 간격 KDS 14 20 50" + (R.seis ? ", 내진 KDS 14 20 80" : "") };
    },
    quick(m, R) {
      const L = labelsOf(m), S = R.sections, fx = (s, k) => s.flex[k];
      const rc = (f) => (f ? Object.assign(RV.ratioCell(f.ratio, f.ok, 2), f.ratio > 0.9 && f.ratio <= 1 && f.ok ? { st: "w" } : {}) : { t: "–", st: "z" });
      const det = S.map((s) => {
        const sh = s.shear, one = (f, nm) => (f ? `${nm}: d ${f.d.toFixed(0)} · c ${f.c.toFixed(0)} mm · εt ${f.epsT.toFixed(4)} · φ ${f.phi.toFixed(3)} · 철근 간격 ${f.s === null ? "–" : f.s.toFixed(0)} / 제한 ${f.smax.toFixed(0)} mm<br>` : "");
        return `<b>${s.label}</b><br>${one(fx(s, "neg"), "휨 (−)")}${one(fx(s, "pos"), "휨 (+)")}1.2Mcr ${(1.2 * s.mcr).toFixed(0)} kN·m<br>전단: φVc ${sh.phiVc.toFixed(0)} · φVs ${(m.phiV * sh.vsProv).toFixed(0)} kN · 필요 간격 ${sh.sReq === null ? "–" : "@" + sh.sReq} · 최대 간격 ${sh.sMax.toFixed(0)} mm<br>`;
      }).join("") + "KDS 14 20 20 (휨 · 균열), KDS 14 20 22 (전단)";
      return { tables: [
        { title: "검토비 (필요 / 설계강도)", head: L, rows: [["휨 (−)"].concat(S.map((s) => rc(fx(s, "neg")))), ["휨 (+)"].concat(S.map((s) => rc(fx(s, "pos")))), ["전단"].concat(S.map((s) => RV.ratioCell(s.ratioV, s.shear.ok && s.shear.sOk, 2)))] },
        { title: "설계강도", head: L, note: "kN·m, kN", rows: [["φMn (−)"].concat(S.map((s) => ({ t: fx(s, "neg") ? fx(s, "neg").phiMn.toFixed(0) : "–", st: "cap" }))), ["φMn (+)"].concat(S.map((s) => ({ t: fx(s, "pos") ? fx(s, "pos").phiMn.toFixed(0) : "–", st: "cap" }))), ["φVn"].concat(S.map((s) => ({ t: s.shear.phiVn.toFixed(0), st: "cap" })))] },
      ], detail: det };
    },
  });
})();
