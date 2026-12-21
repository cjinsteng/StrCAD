// StrCAD 부재검토 — RC 슬래브 화면 (재료 · 형식 · 배근 · 하중 · 검토서).  계산은 calc_slab.js (SLAB), 틀은 app.js, 공용 도구는 rv.js
//   1방향: 순경간 L · 지지 조건,  2방향: Lx(짧은 변) · Ly(긴 변) · 지지 형식(Case 1~9, 4변이 보로 지지된 슬래브)
//   배근: 단부(상부근) · 중앙(하부근) 을 "지름@간격" 으로.  se · sm = 주근/단변 방향,  le · lm = 장변 방향,  temp = 배력근(1방향)
"use strict";
(function () {
  const { esc, f2, range } = RV;
  const DEF = { phiF: 0.85, phiV: 0.75, kcr: 210, selfW: false, wuMode: "dl", wu: 0, em: "case",
    defl: false, dfL: 0, dfLive: 360, dfLong: 480, dfMon: 60,       // 처짐 고려: 경간(0 = 자동), 단기 · 장기 허용 처짐 L/값, 지속하중 재하 기간(개월)
    k1: 1.4, kd: 1.2, kl: 1.6 };                                    // 하중조합 계수: k1·Wd,  kd·Wd + kl·Wl
  const MON = { 3: "3개월", 6: "6개월", 12: "1년", 60: "5년 이상" };
  // e1 · e2 = 1방향 양 끝 조건 (지지 조건 "직접 설정"일 때),  ed = 2방향 네 변 조건 (em = "user" 일 때).  {k: fix | part | pin | free, r: 고정률}
  const END0 = () => ({ k: "fix", r: 0.5 }), isUser2 = (m) => !is1(m) && m.em === "user", isWu = (m) => m.wuMode === "wu";
  const EDGE_NM = { t: "위", b: "아래", l: "왼쪽", r: "오른쪽" };      // selfW: 자중(24 kN/m³ × 두께)을 고정하중에 자동으로 더할지
  const swOf = (m) => (m.selfW ? 24 * m.t / 1000 : 0);
  const bt = (o) => `${o.b}@${o.s}`;
  const is1 = (m) => m.kind === "1way";

  function inputOf(m) {
    const c = { kind: m.kind, t: m.t, cc: m.cc, fck: m.fck, fy: m.fy, phiF: m.phiF, phiV: m.phiV, kcr: m.kcr, wd: m.wd + swOf(m), wl: m.wl };
    if (isWu(m)) c.wuDirect = m.wu;
    c.combo = { d1: m.k1, d2: m.kd, l: m.kl };
    if (m.defl) c.defl = { L: m.dfL, live: m.dfLive, long: m.dfLong, months: m.dfMon };
    return is1(m) ? Object.assign(c, { L: m.L, sup: m.sup, spans: m.spans, e1: m.e1, e2: m.e2, main: { e: m.se, m: m.sm }, temp: m.temp })
      : Object.assign(c, isUser2(m) ? { edges: m.ed } : {}, { lx: m.lx, ly: m.ly, cs: m.cs, short: { e: m.se, m: m.sm }, long: { e: m.le, m: m.lm } });
  }
  // 슬래브 단면 띠 (폭 1 m). top = true 면 상부근(단부), false 면 하부근(중앙). cross = 직각 방향 철근(선으로)
  function stripSvg(m, bar, top, w, h, hl) {
    const ml = 28, mb = 22, W = w - ml - 6, sc = W / 1000, H = Math.max(m.t * sc * 1.6, 22), x0 = ml, y0 = (h - mb - H) / 2 + 2, vs = H / m.t;
    const db = BEAM.BARS[bar.b][0], n = Math.floor(1000 / bar.s + 1e-9) + 1, r = Math.max(db / 2 * sc * 1.6, 2.4), y = top ? y0 + (m.cc + db / 2) * vs : y0 + H - (m.cc + db / 2) * vs, off = (1000 - (n - 1) * bar.s) / 2;
    let o = `<rect x="${x0}" y="${y0}" width="${W}" height="${H}" fill="#F6F7FA" stroke="#1C2433" stroke-width="2"></rect>`
      + `<line x1="${x0 + 4}" y1="${top ? y + r + 2 : y - r - 2}" x2="${x0 + W - 4}" y2="${top ? y + r + 2 : y - r - 2}" stroke="#5F6B80" stroke-width="1.5"></line>`;
    for (let i = 0; i < n; i++) o += `<circle cx="${(x0 + (off + i * bar.s) * sc).toFixed(1)}" cy="${y.toFixed(1)}" r="${r.toFixed(1)}" fill="${hl ? "#B45309" : top ? "#14213D" : "#2F5BEA"}"></circle>`;
    o += RV.dimH(x0, x0 + W, y0 + H + 8, "1000") + RV.dimV(x0 - 10, y0, y0 + H, m.t);
    return RV.svg(w, h, o, `슬래브 단면 두께 ${m.t}`);
  }
  // 2방향 평면: 연속인 변은 굵은 이중선. edges = [상, 하, 좌, 우]
  function planSvg(m, w, h) {
    if (isUser2(m)) return planUserSvg(m, w, h);
    const e = SLAB.CASE_EDGES[m.cs], ml = 30, mb = 24, sc = Math.min((w - ml - 10) / m.lx, (h - mb - 10) / m.ly), W = m.lx * sc, H = m.ly * sc, x0 = ml + (w - ml - 10 - W) / 2, y0 = 6 + (h - mb - 10 - H) / 2;
    const edge = (x1, y1, x2, y2, on) => `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${on ? "#2F5BEA" : "#5F6B80"}" stroke-width="${on ? 6 : 1.5}"${on ? "" : ' stroke-dasharray="5 4"'}></line>`;
    const o = `<rect x="${x0}" y="${y0}" width="${W}" height="${H}" fill="#F6F7FA"></rect>` + edge(x0, y0, x0 + W, y0, e[0]) + edge(x0, y0 + H, x0 + W, y0 + H, e[1]) + edge(x0, y0, x0, y0 + H, e[2]) + edge(x0 + W, y0, x0 + W, y0 + H, e[3])
      + RV.dimH(x0, x0 + W, y0 + H + 10, `Lx ${m.lx}`) + RV.dimV(x0 - 10, y0, y0 + H, `Ly ${m.ly}`);
    return RV.svg(w, h, o, `2방향 슬래브 평면: ${SLAB.CASE_DESC[m.cs]}`);
  }
  // 네 변을 직접 설정한 평면: 고정 = 굵은 파랑, 고정률 = 굵은 파랑 점선, 핀 = 가는 실선, 자유 = 흐린 점선
  function planUserSvg(m, w, h) {
    const ml = 34, mb = 24, mt = 16, mr = 34, sc = Math.min((w - ml - mr) / m.lx, (h - mb - mt) / m.ly), W = m.lx * sc, H = m.ly * sc, x0 = ml + (w - ml - mr - W) / 2, y0 = mt + (h - mb - mt - H) / 2;
    const ST = { fix: `stroke="#2F5BEA" stroke-width="6"`, part: `stroke="#2F5BEA" stroke-width="5" stroke-dasharray="9 4"`, pin: `stroke="#1C2433" stroke-width="2"`, free: `stroke="#9AA3B2" stroke-width="1.5" stroke-dasharray="3 4"` };
    const ln = (x1, y1, x2, y2, e) => `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" ${ST[e.k]}></line>`, tx = (x, y, e, rot) => `<text x="${x}" y="${y}" font-size="10.5" fill="#1C2433" font-family="sans-serif" text-anchor="middle"${rot ? ` transform="rotate(90 ${x} ${y})"` : ""}>${SPAN.endText(e)}</text>`;
    const o = `<rect x="${x0}" y="${y0}" width="${W}" height="${H}" fill="#F6F7FA"></rect>` + ln(x0, y0, x0 + W, y0, m.ed.t) + ln(x0, y0 + H, x0 + W, y0 + H, m.ed.b) + ln(x0, y0, x0, y0 + H, m.ed.l) + ln(x0 + W, y0, x0 + W, y0 + H, m.ed.r)
      + tx(x0 + W / 2, y0 - 5, m.ed.t) + tx(x0 + W / 2, y0 + H - 6, m.ed.b) + tx(x0 + 8, y0 + H / 2, m.ed.l, true) + tx(x0 + W + 8, y0 + H / 2, m.ed.r, true)
      + RV.dimH(x0, x0 + W, y0 + H + 10, `Lx ${m.lx}`) + RV.dimV(x0 - 12, y0, y0 + H, `Ly ${m.ly}`);
    return RV.svg(w, h, o, "2방향 슬래브 평면: 네 변 직접 설정");
  }
  // 끝 · 변 조건 입력창: 종류(고정 / 고정률 / 핀 / 자유) + 고정률 값
  function endSpec(title, e) {
    return { title, eds: [{ t: "rail", wide: true, label: "종류", vals: ["fix", "part", "pin", "free"], fmt: (v) => SPAN.KINDS[v], get: () => e.k, set: (v) => { e.k = v; } },
      { t: "rail", label: "고정률 (0 = 핀, 1 = 고정) — 종류가 고정률일 때만 씀", vals: range(0.1, 0.9, 0.1), fmt: (v) => v.toFixed(1), get: () => e.r, set: (v) => { e.r = v; e.k = "part"; }, direct: { unit: "", max: 1 } }] };
  }
  // 지지 형식(Case 1 ~ 9) 고르기용 작은 평면 그림: 굵은 파란 변 = 연속
  function caseSvg(cs) {
    const e = SLAB.CASE_EDGES[cs], ln = (x1, y1, x2, y2, on) => `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${on ? "#2F5BEA" : "#5F6B80"}" stroke-width="${on ? 5 : 1.3}"${on ? "" : ' stroke-dasharray="4 3"'}></line>`;
    return `<svg width="100%" height="58" viewBox="0 0 80 58" role="img" aria-label="Case ${cs}: ${SLAB.CASE_DESC[cs]}"><rect x="22" y="5" width="36" height="48" fill="#F6F7FA"></rect>${ln(22, 5, 58, 5, e[0]) + ln(22, 53, 58, 53, e[1]) + ln(22, 5, 22, 53, e[2]) + ln(58, 5, 58, 53, e[3])}</svg>`;
  }
  function kindSvg(two) {
    const a = `stroke="#2F5BEA" stroke-width="2"`, o = `<rect x="40" y="6" width="${two ? 70 : 110}" height="48" fill="#F6F7FA" stroke="#5F6B80" stroke-width="1.5"></rect>`
      + (two ? `<line x1="48" y1="30" x2="102" y2="30" ${a}></line><line x1="75" y1="12" x2="75" y2="48" ${a}></line>` : `<line x1="48" y1="30" x2="142" y2="30" ${a}></line>`);
    return `<svg width="100%" height="60" viewBox="0 0 190 60" role="img" aria-label="${two ? "2방향" : "1방향"} 슬래브">${o}</svg>`;
  }
  const rowLabel = (m, r) => (is1(m) ? r.loc : `${r.dir} ${r.loc}`);
  function figsOf(m, w, h, pk) {
    return [{ label: is1(m) ? "단부 (상부근)" : isUser2(m) ? "가로(X) 상부근" : "단변 단부 (상부근)", svg: stripSvg(m, m.se, true, w, h, pk === "se"), lines: [bt(m.se)], on: pk === "se" },
      { label: is1(m) ? "중앙 (하부근)" : isUser2(m) ? "가로(X) 하부근" : "단변 중앙 (하부근)", svg: stripSvg(m, m.sm, false, w, h, pk === "sm"), lines: [bt(m.sm)], on: pk === "sm" }];
  }

  RV.reg("slab", {
    name: "RC 슬래브", short: "슬래브", desc: "1방향 · 2방향", prefix: "S", listNg: true,
    create: () => Object.assign({ kind: "1way", fck: 24, fy: 400, t: 150, cc: 20, L: 3.6, sup: "CC", spans: 3, lx: 4, ly: 6, cs: 2,
      se: { b: "D10", s: 200 }, sm: { b: "D10", s: 200 }, le: { b: "D10", s: 200 }, lm: { b: "D10", s: 200 }, temp: { b: "D10", s: 200 }, wd: 0, wl: 0, e1: END0(), e2: END0(), ed: { t: END0(), b: END0(), l: END0(), r: END0() } }, DEF),
    norm(m) {
      for (const k in DEF) if (m[k] === undefined) m[k] = DEF[k];
      if (!m.e1) m.e1 = END0(); if (!m.e2) m.e2 = END0();
      if (!m.ed) m.ed = { t: END0(), b: END0(), l: END0(), r: END0() };
    },
    calc: (m) => SLAB.calc(inputOf(m)),
    hasLoad: (m) => (isWu(m) ? m.wu > 0 : m.wd + swOf(m) + m.wl > 0),
    size: (m) => (is1(m) ? `1방향 t${m.t} · L ${m.L} m` : `2방향 t${m.t} · ${m.lx} × ${m.ly} m`),
    sums(m, R) { return [`fck ${m.fck} · SD${m.fy}`, is1(m) ? `1방향 · L ${m.L} m` : `2방향 · ${m.lx} × ${m.ly}`, `t ${m.t} · ${bt(m.sm)}`, this.hasLoad(m) ? `Wu ${R.F.wu.toFixed(1)} kN/m²` : "아직 없음"]; },
    panels: [
      (m) => RV.table(["값"], [RV.matRows.fck(m), RV.matRows.fy(m, "철근 fy"), RV.matRows.phiF(m), RV.matRows.phiV(m), RV.matRows.kcr(m)]),
      (m) => {
        const rows = [{ label: "이름", cells: [{ k: "name", t: esc(m.name) }] }, { label: "두께 t", sub: "mm", cells: [{ k: "t", t: m.t }] }, { label: "피복", sub: "철근 바깥까지 mm", cells: [{ k: "cc", t: m.cc }] }];
        if (is1(m)) {
          rows.push({ label: "순경간 L", sub: "m", cells: [{ k: "L", t: m.L + " m" }] }, { label: "지지 조건", sub: "양 끝", cells: [{ k: "sup", t: SLAB.SUPPORTS[m.sup][0] }] });
          if (m.sup === "USER") rows.push({ label: "왼쪽 끝", sub: "고정 · 고정률 · 핀 · 자유", cells: [{ k: "e1", t: SPAN.endText(m.e1) }] }, { label: "오른쪽 끝", sub: "고정 · 고정률 · 핀 · 자유", cells: [{ k: "e2", t: SPAN.endText(m.e2) }] });
          if (m.sup === "DC" || m.sup === "DCI") rows.push({ label: "경간 수", sub: "첫 내부 받침부 모멘트", cells: [{ k: "spans", t: m.spans === 2 ? "2경간" : "3경간 이상" }] });
        } else {
          const u = isUser2(m);
          rows.push({ label: u ? "가로 Lx" : "짧은 변 Lx", sub: "순경간 m", cells: [{ k: "lx", t: m.lx + " m" }] }, { label: u ? "세로 Ly" : "긴 변 Ly", sub: "순경간 m", cells: [{ k: "ly", t: m.ly + " m" }] },
            { label: "지지 방식", sub: "변 조건을 주는 방법", cells: [{ k: "em", t: u ? "변마다 직접 설정" : "Case 1 ~ 9 (계수법)" }] });
          if (u) for (const k of ["t", "b", "l", "r"]) rows.push({ label: `${EDGE_NM[k]} 변`, sub: "고정 · 고정률 · 핀 · 자유", cells: [{ k: "ed:" + k, t: SPAN.endText(m.ed[k]) }] });
        }
        rows.push({ label: "처짐 고려", sub: "처짐을 계산해서 검토", cells: [{ k: "defl", t: m.defl ? "고려함" : "안 함", dim: !m.defl }] });
        if (m.defl) rows.push({ label: "처짐 경간", sub: `자동 = ${is1(m) ? "순경간 L" : "짧은 쪽 경간"}`, cells: [{ k: "dfL", t: m.dfL ? m.dfL + " m" : "자동", dim: !m.dfL }] },
          { label: "단기 처짐 기준", sub: "활하중 순간처짐", cells: [{ k: "dfLive", t: "L/" + m.dfLive }] }, { label: "장기 처짐 기준", sub: "장기처짐 + 활하중 순간처짐", cells: [{ k: "dfLong", t: "L/" + m.dfLong }] },
          { label: "장기처짐 기간", sub: "지속하중이 실리는 기간", cells: [{ k: "dfMon", t: MON[m.dfMon] || m.dfMon + "개월" }] });
        const cases = !is1(m) && !isUser2(m) ? `<div class="rv-hint"><b style="color:#1C2433">지지 형식</b> — 굵은 파란 변이 연속인 변입니다 (지금: ${m.cs}. ${SLAB.CASE_DESC[m.cs]})</div><div class="rv-cases">${range(1, 9).map((c) => `<button class="rv-pic${m.cs === c ? " on" : ""}" data-set="cs" data-v="${c}" aria-label="Case ${c} ${SLAB.CASE_DESC[c]}">${caseSvg(c)}<span class="t"><b>${c}</b></span></button>`).join("")}</div>` : "";
        return `<div class="rv-pics">${[["1way", "1방향"], ["2way", "2방향"]].map(([k, n]) => `<button class="rv-pic${m.kind === k ? " on" : ""}" data-set="kind" data-v="${k}" style="flex-direction:column;align-items:stretch;gap:4px"><span class="t"><b>${n}</b></span>${kindSvg(k === "2way")}</button>`).join("")}</div>`
          + (is1(m) ? "" : isUser2(m) ? `<div style="display:flex;justify-content:center">${planSvg(m, 240, 170)}</div>` : "") + RV.table(["값"], rows) + cases
          + (m.defl ? `<div class="rv-hint">처짐: 사용하중(Wd, Wl)으로 유효 단면 2차모멘트 Ie 를 써서 계산합니다. 지속하중은 고정하중 + 활하중의 50 % 로 봅니다.${is1(m) ? "" : " 2방향은 판의 탄성 처짐에 Ig/Ie 를 곱하는 근사 계산입니다."} "계수하중 직접" 방식에서는 계산하지 않습니다.</div>` : "")
          + (is1(m) ? (m.sup === "USER" ? `<div class="rv-hint">고정률: 0 = 핀, 1 = 완전 고정. 끝 모멘트는 고정도 계수 식으로 구합니다 (양쪽 고정 Wu·L²/12, 한쪽 고정 · 한쪽 핀 Wu·L²/8). 한쪽이 자유이면 캔틸레버로 봅니다.</div>` : "")
            : isUser2(m) ? `<div class="rv-hint">굵은 파랑 = 고정, 파랑 점선 = 고정률, 가는 선 = 핀, 흐린 점선 = 자유. 네 변 조건으로 판을 해석해(유한요소) 모멘트와 전단을 구합니다. 비틀림 모멘트를 더한 값이라 계수법보다 조금 크게 나올 수 있습니다.</div>`
              : `<div class="rv-hint">2방향은 네 변이 보로 지지된 슬래브(계수법)로 검토합니다. Ly / Lx 가 2 를 넘으면 1방향으로 넣어 주세요.</div>`);
      },
      (m, R, pk) => {
        const cell = (k) => ({ k, t: bt(m[k]) });
        const rows = is1(m) ? [{ label: "주근", sub: "경간 방향", cells: [cell("se"), cell("sm")] }, { label: "배력근", sub: "직각 방향 (수축 · 온도)", cells: [cell("temp"), null] }]
          : [{ label: isUser2(m) ? "가로(X) 방향" : "단변 방향", sub: "Lx 방향 철근 (바깥쪽)", cells: [cell("se"), cell("sm")] }, { label: isUser2(m) ? "세로(Y) 방향" : "장변 방향", sub: "Ly 방향 철근 (안쪽)", cells: [cell("le"), cell("lm")] }];
        return RV.pics(figsOf(m, 200, 100, pk).map((f) => ({ svg: f.svg, title: f.label, lines: f.lines, on: f.on })), false, true)
          + RV.table(["단부 (상부근)", "중앙 (하부근)"], rows) + `<div class="rv-hint">그림은 폭 1 m 를 자른 모습입니다. 단순 지지 끝에는 상부근 검토가 없습니다.</div>`;
      },
      (m, R) => `<div class="rv-pics">${[["dl", "고정 · 활하중", "Wd · Wl 로 계수하중 계산"], ["wu", "계수하중 직접", "Wu 값을 바로 넣기"]].map(([k, n, d]) => `<button class="rv-pic${m.wuMode === k ? " on" : ""}" data-set="wuMode" data-v="${k}" style="min-height:56px"><span class="t"><b>${n}</b><span>${d}</span></span></button>`).join("")}</div>`
        + (isWu(m) ? RV.table(["값"], [{ label: "계수하중 Wu", sub: "자중까지 넣은 값 kN/m²", cells: [{ k: "wu", t: m.wu || "0", dim: !m.wu }] }])
          + `<div class="rv-hint">넣은 Wu 를 그대로 씁니다.${!is1(m) && !isUser2(m) ? " 2방향 계수법의 중앙 모멘트는 활하중 계수(더 큰 쪽)로 계산합니다." : ""}<br>` + (R.rows || []).map((r) => `${rowLabel(m, r)}: Mu = ${r.mu.toFixed(2)} kN·m/m &nbsp;(${r.formula})`).join("<br>") + `</div>`
        : RV.table(["값"], [{ label: "슬래브 자중", sub: `두께 ${m.t} mm = ${(24 * m.t / 1000).toFixed(2)} kN/m²`, cells: [{ k: "selfW", t: m.selfW ? "포함" : "미포함" }] },
        { label: "고정하중 Wd", sub: m.selfW ? "자중을 뺀 값 kN/m²" : "자중까지 넣은 값 kN/m²", cells: [{ k: "wd", t: m.wd || "0", dim: !m.wd }] }, { label: "활하중 Wl", sub: "kN/m²", cells: [{ k: "wl", t: m.wl || "0", dim: !m.wl }] }])
        + RV.table(["고정만", "고정", "활"], [{ label: "하중조합 계수", sub: `${m.k1}Wd, ${m.kd}Wd + ${m.kl}Wl`, cells: [{ k: "k1", t: m.k1, dim: m.k1 === 1.4 }, { k: "kd", t: m.kd, dim: m.kd === 1.2 }, { k: "kl", t: m.kl, dim: m.kl === 1.6 }] }], "기본 1.4 · 1.2 · 1.6")
        + `<div class="rv-hint">${m.selfW ? `고정하중 합계 = ${m.wd} + 자중 ${swOf(m).toFixed(2)} = ${(m.wd + swOf(m)).toFixed(2)} kN/m²<br>` : ""}계수하중 Wu = max(${m.k1}Wd, ${m.kd}Wd + ${m.kl}Wl) = <b style="color:#1C2433">${R.F ? R.F.wu.toFixed(2) : "–"} kN/m²</b> (${R.F ? R.F.txt : ""})<br>`
        + ((R.rows || []).map((r) => `${rowLabel(m, r)}: Mu = ${r.mu.toFixed(2)} kN·m/m &nbsp;(${r.formula})`).join("<br>")) + `</div>`),
    ],
    act(m, d) { if (d.set === "kind") { m.kind = d.v; return true; } if (d.set === "wuMode") { m.wuMode = d.v; return true; } if (d.set === "cs") { m.cs = +d.v; return true; } return false; },
    spec(m, key) {
      const ms = RV.matSpec(m, key); if (ms) return ms;
      const rail = (k, title, label, vals, fmt, extra) => ({ title, eds: [Object.assign({ t: "rail", label, vals, fmt, get: () => m[k], set: (v) => { m[k] = v; } }, extra || {})] });
      if (key.startsWith("ed:")) return endSpec(`${EDGE_NM[key.slice(3)]} 변`, m.ed[key.slice(3)]);
      switch (key) {
        case "defl": return rail("defl", "처짐 고려", "처짐을 계산해서 기준과 비교할지", [false, true], (v) => (v ? "고려함" : "안 함"), { wide: true });
        case "dfL": return { title: "처짐 경간 (m)", eds: [{ t: "rail", label: "자동 = 형식에 넣은 경간", vals: [0].concat(range(1.5, 10, 0.5)), fmt: (v) => (v ? v : "자동"), get: () => m.dfL, set: (v) => { m.dfL = v; }, direct: { unit: "m" } }] };
        case "dfLive": return rail("dfLive", "단기 처짐 기준 (활하중 순간처짐)", "L / 값", [180, 240, 360, 480], (v) => "L/" + v, { direct: { unit: "" } });
        case "dfLong": return rail("dfLong", "장기 처짐 기준 (장기 + 활하중)", "L/480 = 손상되기 쉬운 비구조 요소가 있을 때, L/240 = 그 밖", [240, 360, 480], (v) => "L/" + v, { direct: { unit: "" } });
        case "dfMon": return rail("dfMon", "장기처짐 기간", "시간경과계수 ξ: 3개월 1.0 · 6개월 1.2 · 1년 1.4 · 5년 이상 2.0", [3, 6, 12, 60], (v) => MON[v], { wide: true });
        case "k1": return RV.dimSpec(m, "k1", "고정하중만일 때 계수 (기본 1.4)", [1.0, 1.2, 1.35, 1.4, 1.5], "k·Wd", "");
        case "kd": return RV.dimSpec(m, "kd", "고정하중 계수 (기본 1.2)", [0.9, 1.0, 1.1, 1.2, 1.3, 1.35, 1.4], "활하중과 같이 실릴 때", "");
        case "kl": return RV.dimSpec(m, "kl", "활하중 계수 (기본 1.6)", [1.0, 1.3, 1.5, 1.6, 1.7, 1.8], "", "");
        case "e1": return endSpec("왼쪽 끝", m.e1);
        case "e2": return endSpec("오른쪽 끝", m.e2);
        case "em": return rail("em", "지지 방식", "Case = 네 변이 보로 지지된 슬래브의 계수법, 직접 = 변마다 고정 · 고정률 · 핀 · 자유", ["case", "user"], (v) => (v === "user" ? "변마다 직접 설정" : "Case 1 ~ 9"), { wide: true, xwide: true });
        case "wu": return RV.numSpec("계수하중 Wu (자중까지)", "kN/m²", () => m.wu, (v) => { m.wu = v; });
        case "t": return RV.dimSpec(m, "t", "두께 t (mm)", range(100, 400, 10), "10 mm 씩");
        case "cc": return RV.dimSpec(m, "cc", "피복 (mm)", [20, 25, 30, 40, 50, 60, 80], "철근 바깥까지");
        case "L": return RV.dimSpec(m, "L", "순경간 L (m)", range(1.5, 8, 0.1), "0.1 m 씩", "m");
        case "lx": return RV.dimSpec(m, "lx", "짧은 변 Lx (m)", range(2, 9, 0.1), "0.1 m 씩", "m");
        case "ly": return RV.dimSpec(m, "ly", "긴 변 Ly (m)", range(2, 12, 0.1), "0.1 m 씩", "m");
        case "sup": return rail("sup", "지지 조건", "양 끝이 어떻게 받쳐지는지", ["SS", "DC", "DCI", "CC", "CANT", "USER"], (v) => SLAB.SUPPORTS[v][0].replace("불연속", "불연속").replace(" – ", "–"), { wide: true, xwide: true });
        case "spans": return rail("spans", "경간 수", "", [2, 3], (v) => (v === 2 ? "2경간" : "3경간 이상"), { wide: true });
        case "cs": return rail("cs", "지지 형식 (Case)", "연속인 변", range(1, 9), null, { note: () => SLAB.CASE_DESC[m.cs] });
        case "se": case "sm": case "le": case "lm": {
          const nm = { se: "단부 (상부근)", sm: "중앙 (하부근)", le: "장변 단부 (상부근)", lm: "장변 중앙 (하부근)" }[key], pair = key[0] === "s" ? ["se", "sm"] : ["le", "lm"], other = pair[0] === key ? pair[1] : pair[0];
          return RV.barSpec((is1(m) ? "주근 · " : key[0] === "s" ? "단변 " : "") + nm, m[key], "b", "s", RV.SLAB_BARS, [{ t: key[1] === "e" ? "중앙에도 같게" : "단부에도 같게", fn: () => { m[other] = Object.assign({}, m[key]); STR.toast("같게 넣었습니다"); } }]);
        }
        case "temp": return RV.barSpec("배력근 (수축 · 온도)", m.temp, "b", "s", RV.SLAB_BARS);
        case "selfW": return { title: "슬래브 자중", eds: [{ t: "rail", wide: true, label: "콘크리트 24 kN/m³ × 두께를 고정하중에 더할지", vals: [true, false], fmt: (v) => (v ? "포함" : "미포함"), get: () => m.selfW, set: (v) => { m.selfW = v; } }] };
        case "wd": return RV.numSpec(m.selfW ? "고정하중 Wd (자중 빼고)" : "고정하중 Wd (자중까지)", "kN/m²", () => m.wd, (v) => { m.wd = v; });
        case "wl": return RV.numSpec("활하중 Wl", "kN/m²", () => m.wl, (v) => { m.wl = v; });
      }
      return null;
    },
    report(m, R, pdf) {
      const ld = this.hasLoad(m), head = [""].concat(R.rows.map((r) => rowLabel(m, r))), tr = (name, f) => [name].concat(R.rows.map(f));
      const tables = [
        { title: "휨 강도 (폭 1 m)", head, rows: [tr("Mu <small>kN·m/m</small>", (r) => r.mu.toFixed(2)), tr("배근", (r) => bt(r.bar)), tr("철근량 As <small>mm²/m</small>", (r) => r.as.toFixed(0)), tr("유효깊이 d <small>mm</small>", (r) => r.d.toFixed(0)),
          tr("설계강도 φMn <small>kN·m/m</small>", (r) => r.phiMn.toFixed(2)), tr("검토비 Mu / φMn", (r) => RV.ratioCell(r.ratio, r.okStr && r.okEps))] },
        { title: "전단 강도 (폭 1 m)", head: [""].concat(R.shear.map((s) => s.label)), rows: [["Vu <small>kN/m</small>"].concat(R.shear.map((s) => s.vu.toFixed(2))), ["식"].concat(R.shear.map((s) => s.txt)),
          ["콘크리트 φVc <small>kN/m</small>"].concat(R.shear.map((s) => s.phiVc.toFixed(2))), ["검토비 Vu / φVc"].concat(R.shear.map((s) => RV.ratioCell(s.vu / s.phiVc, s.ok)))] },
        { title: "하중 · 모멘트 식", wrap: true, left: 2, head: ["위치", "식", "값"], w: [22, 56, 22],
          rows: [["계수하중 Wu", R.F.txt, `${R.F.wu.toFixed(2)} kN/m²`]].concat(R.rows.map((r) => [rowLabel(m, r), r.formula, `${r.mu.toFixed(2)} kN·m/m`])) },
      ];
      if (R.defl) { const D = R.defl, f1 = (v) => v.toFixed(1), e6 = (v) => (v / 1e6).toFixed(1);
        tables.push({ title: "처짐 (사용하중, 폭 1 m)" + (D.plate ? " — 근사" : ""), left: 1, head: ["항목", "값"], w: [58, 42], rows: [["처짐 경간 <small>mm</small>", D.L.toFixed(0)], ["Ec <small>MPa</small> · Ig <small>×10⁶ mm⁴</small> · Mcr <small>kN·m</small>", `${D.ec.toFixed(0)} · ${e6(D.ig)} · ${f1(D.mcr)}`],
          ["Ie (D) · Ie (D+L) <small>×10⁶ mm⁴</small>", `${e6(D.D.ie)} · ${e6(D.DL.ie)}`], ["순간처짐 Δ(D) · Δ(D+L) <small>mm</small>", `${f1(D.dD)} · ${f1(D.dDL)}`],
          ["활하중 순간처짐 <small>mm</small>", { t: f1(D.live), st: D.okLive ? "ok" : "ng", sub: `L/${D.limLive} = ${f1(D.aLive)}` }], [`지속하중 처짐 Δ(D + ${D.sus}L) <small>mm</small> · ξ`, `${f1(D.dS)} · ${D.xi.toFixed(1)}`],
          ["장기처짐 + 활하중 순간처짐 <small>mm</small>", { t: f1(D.long), st: D.okLong ? "ok" : "ng", sub: `L/${D.limLong} = ${f1(D.aLong)}` }]] }); }
      tables.push(RV.checksTable(R.checks));
      return { kind: "RC 슬래브", figCol: true, name: m.name, size: this.size(m), loaded: ld, ok: R.ok, maxRatio: R.maxRatio,
        info: [["기준", "KDS 14 20 : 2022 (KDS 41 20 00)"], ["재료", `fck ${m.fck} · fy ${m.fy} MPa`], ["단면", `두께 ${m.t} mm · 피복 ${m.cc} mm`],
          is1(m) ? ["형식", `1방향 · 순경간 ${m.L} m · ${SLAB.SUPPORTS[m.sup][0]}` + (m.sup === "USER" ? ` (왼쪽 ${SPAN.endText(m.e1)}, 오른쪽 ${SPAN.endText(m.e2)})` : "")]
            : ["형식", `2방향 · Lx ${m.lx} × Ly ${m.ly} m · ` + (isUser2(m) ? `변 직접 설정 (${["t", "b", "l", "r"].map((k) => `${EDGE_NM[k]} ${SPAN.endText(m.ed[k])}`).join(", ")})` : `Case ${m.cs} (${SLAB.CASE_DESC[m.cs]})`)],
          ["하중 · 계수", (isWu(m) ? `Wu ${m.wu} kN/m² (직접 입력)` : `Wd ${m.wd}${m.selfW ? ` + 자중 ${swOf(m).toFixed(2)}` : ""} · Wl ${m.wl} kN/m² (조합 ${m.k1}D, ${m.kd}D + ${m.kl}L)`) + ` · φf ${f2(m.phiF)} · φv ${f2(m.phiV)} · κcr ${m.kcr}`]],
        figs: figsOf(m, pdf ? 220 : 200, pdf ? 120 : 100).map((f) => ({ label: f.label, svg: f.svg, lines: f.lines })).concat(is1(m) ? [] : [{ label: isUser2(m) ? "평면 (변 조건)" : "평면 (굵은 변 = 연속)", svg: planSvg(m, isUser2(m) ? 230 : 200, pdf ? 170 : 160), lines: [] }]),
        tables, warns: R.warn,
        foot: (isUser2(m) ? "모멘트 · 전단: 판 유한요소 해석 (ν 0.2, Wood–Armer — 앱에서 새로 만든 해석, 값 확인 필요), 휨" : is1(m) && m.sup === "USER" ? "모멘트: 고정도 계수 식 (앱에서 새로 만든 식), 휨" : "모멘트 KDS 14 20 10 (1방향 근사해법) · 계수법(2방향), 휨") + " KDS 14 20 20, 전단 KDS 14 20 22, 처짐 KDS 14 20 30, 최소 철근 KDS 14 20 50" };
    },
    quick(m, R) {
      const head = R.rows.map((r) => (is1(m) ? r.loc : r.dir[0] + r.loc));
      return { tables: [
        { title: "검토비 (필요 / 설계강도)", head, rows: [["휨"].concat(R.rows.map((r) => RV.ratioCell(r.ratio, r.ok, 2))), ["배근"].concat(R.rows.map((r) => ({ t: r.ok ? "O.K" : "N.G", st: r.ok ? "ok" : "ng" })))] },
        { title: "전단", head: R.shear.map((s) => s.label.replace(" 방향 전단", "")), rows: [["Vu / φVc"].concat(R.shear.map((s) => RV.ratioCell(s.vu / s.phiVc, s.ok, 2))), ["φVc"].concat(R.shear.map((s) => ({ t: s.phiVc.toFixed(0), st: "cap" })))], note: "kN/m" },
        { title: "설계강도 φMn", head, rows: [["φMn"].concat(R.rows.map((r) => ({ t: r.phiMn.toFixed(1), st: "cap" }))), ["Mu"].concat(R.rows.map((r) => ({ t: r.mu.toFixed(1), st: "cap" })))], note: "kN·m/m" },
      ], detail: R.rows.map((r) => `<b>${rowLabel(m, r)}</b>: d ${r.d.toFixed(0)} mm · As ${r.as.toFixed(0)} / 최소 ${r.asMin.toFixed(0)} mm²/m · εt ${r.epsT.toFixed(4)} · φ ${r.phi.toFixed(3)} · 간격 제한 ${r.sMax.toFixed(0)} mm<br>`).join("")
        + `최소 두께 ${R.hReq.toFixed(0)} mm (${R.hTxt})` };
    },
  });
})();
