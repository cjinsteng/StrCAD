// StrCAD 모듈 — 부재검토 (review) · 화면과 동작
// 계산은 calc_beam.js (BEAM), PDF 만들기는 report.js (REPORT). 앱 기능은 STR (../_shared/host.js).
// 순서: ① 재료 ② 형식 ③ 배근 ④ 하중 → 결과.  입력 방식: 표의 칸을 누르면 입력창이 뜨고, 그 안에서 좌우로 밀어(또는 눌러) 고른다.
// 저장: localStorage "review.project.v1" (이 기기에 자동 저장)
"use strict";
(function () {
  const $ = (s, r) => (r || document).querySelector(s);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const KEY = "review.project.v1";
  const MAIN_BARS = ["D13", "D16", "D19", "D22", "D25", "D29", "D32"], STIR_BARS = ["D10", "D13", "D16"];
  const STEPS = ["① 재료", "② 형식", "③ 배근", "④ 하중", "결과"];
  const FORM_NAMES = { 1: "전단면", 2: "양단부", 3: "불연속부" };
  const FRAMES = { omf: "보통모멘트골조", imf: "중간모멘트골조", smf: "특수모멘트골조" };
  const KCR = { 210: "210 (그 외 환경)", 280: "280 (건조 환경)" };
  const DEF = { phiF: 0.85, phiV: 0.75, kcr: 210, frame: "omf" };      // PC 프로그램 기본값과 같음
  const REBAR_KEYS = ["tn1", "tn2", "tb", "bn1", "bn2", "bb", "vb", "vl", "vs", "maxN"];
  const NAME_RE = /^(.*?)(\d+)$/;
  const range = (a, b, s) => { const o = []; for (let v = a; v <= b + 1e-9; v += s || 1) o.push(Math.round(v * 100) / 100); return o; };

  // ── 상태 ──────────────────────────────────────────────
  let P = load();                 // {members:[…], cur:id}
  let view = "home", step = 2, pop = null, detOpen = false;
  const undo = [];

  function norm(m) {              // 예전에 저장한 부재에 새 항목(계수 · 골조 · 단면별 1단 최대)을 채움
    for (const k in DEF) if (m[k] === undefined) m[k] = DEF[k];
    m.secs.forEach((s) => { if (s.maxN === undefined) s.maxN = m.maxN || 0; });
    delete m.maxN;
    return m;
  }
  function load() {
    try { const p = JSON.parse(localStorage.getItem(KEY)); if (p && Array.isArray(p.members)) { p.members.forEach(norm); return p; } } catch (e) { /* 처음 */ }
    return { members: [], cur: null };
  }
  function save() { try { localStorage.setItem(KEY, JSON.stringify(P)); } catch (e) { STR.toast("저장 공간이 부족합니다"); } }
  function snap() { const s = JSON.stringify(P); if (undo[undo.length - 1] !== s) { undo.push(s); if (undo.length > 40) undo.shift(); } }
  function canEdit() { if (STR.canWork()) return true; STR.toast("뷰어 상태입니다"); return false; }
  const cur = () => P.members.find((m) => m.id === P.cur) || null;

  // ── 보 자료 ────────────────────────────────────────────
  function newSec(kind) {     // kind: "end" 단부 | "mid" 중앙
    const end = kind === "end";
    return { tn1: end ? 4 : 3, tn2: 0, tb: "D22", bn1: end ? 3 : 4, bn2: 0, bb: "D22", vb: "D10", vl: 2, vs: end ? 150 : 200, maxN: 0, mn: 0, mp: 0, vu: 0 };
  }
  // 이름 번호: "B3" → 머리글 "B" + 번호 3.  같은 머리글끼리 빈 번호(gap) · 마지막 다음 번호(next)를 찾음
  function numbering(base) {
    const mt = NAME_RE.exec(base ? base.name : "B1"), pre = mt ? mt[1] : base.name;
    const used = new Set();
    P.members.forEach((m) => { const x = NAME_RE.exec(m.name); if (x && x[1] === pre) used.add(+x[2]); });
    const max = used.size ? Math.max(...used) : 0;
    let gap = 0;
    for (let n = 1; n < max; n++) if (!used.has(n)) { gap = n; break; }
    return { pre, gap, next: max + 1 };
  }
  // 부재 추가. base 가 있으면 그 부재를 복사. num = 붙일 번호(빈 번호) — 없으면 마지막 다음 번호로 맨 끝에
  function addBeam(base, num) {
    if (!canEdit()) return;
    snap();
    const nb = numbering(base);
    const m = base ? JSON.parse(JSON.stringify(base)) : Object.assign({ type: "beam", fck: 24, fy: 400, fys: 400, b: 400, h: 700, cc: 40, secs: [newSec("end"), newSec("mid")] }, DEF);
    m.id = "m" + Date.now().toString(36) + Math.floor(Math.random() * 1e4).toString(36);
    m.name = nb.pre + (num || nb.next);
    const at = num ? P.members.findIndex((x) => { const q = NAME_RE.exec(x.name); return q && q[1] === nb.pre && +q[2] > num; }) : -1;
    if (at >= 0) P.members.splice(at, 0, m); else P.members.push(m);
    P.cur = m.id; save();
    STR.toast(base ? `${m.name} 추가 (${base.name} 복사)` : `${m.name} 추가`);
    view = "work"; render();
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
  function calcOf(m) {
    return BEAM.calc({ b: m.b, h: m.h, cc: m.cc, fck: m.fck, fy: m.fy, fys: m.fys, phiF: m.phiF, phiV: m.phiV, kcr: m.kcr, frame: m.frame, sections: m.secs });
  }
  const hasLoad = (m) => m.secs.some((s) => s.mn > 0 || s.mp > 0 || s.vu > 0);
  const rb = (n, bar) => (n > 0 ? `${n}-${bar}` : "없음");
  const rb2 = (n1, n2, bar) => `${n1}${n2 ? "+" + n2 : ""}-${bar}`;
  const stir = (s) => `${s.vl}-${s.vb}@${s.vs}`;
  const f2 = (v) => v.toFixed(2);

  // ── 그림 ──────────────────────────────────────────────
  // 보 단면 (실제 비율). hl = 강조할 단 "tn1" | "tn2" | "bn1" | "bn2".  dims = true 면 폭 · 춤 치수선을 같이 그림
  function secSvg(m, sec, w, h, hl, dims) {
    const ml = dims ? 30 : 4, mb = dims ? 24 : 4, mt = 4, mr = 4;
    const sc = Math.min((w - ml - mr) / m.b, (h - mt - mb) / m.h), W = m.b * sc, H = m.h * sc, x0 = ml + (w - ml - mr - W) / 2, y0 = mt + (h - mt - mb - H) / 2;
    const ds = BEAM.BARS[sec.vb][0], c = m.cc * sc;
    let o = `<rect x="${x0}" y="${y0}" width="${W}" height="${H}" fill="#F6F7FA" stroke="#1C2433" stroke-width="2"></rect>`
      + `<rect x="${x0 + c}" y="${y0 + c}" width="${Math.max(W - 2 * c, 2)}" height="${Math.max(H - 2 * c, 2)}" rx="${3 + ds * sc}" fill="none" stroke="#5F6B80" stroke-width="${Math.max(ds * sc, 1.5)}"></rect>`;
    const key = { top1: "tn1", top2: "tn2", bot1: "bn1", bot2: "bn2" };
    for (const l of BEAM.layersOf(sec, m.b, m.h, m.cc)) {
      const r = Math.max(l.db / 2 * sc, 2.6), xa = x0 + (m.cc + ds + l.db / 2) * sc, xb = x0 + W - (m.cc + ds + l.db / 2) * sc, y = y0 + l.y * sc;
      const on = key[l.tag] === hl, col = on ? "#B45309" : l.tag[0] === "t" ? "#14213D" : "#2F5BEA";
      for (let i = 0; i < l.n; i++) {
        const x = l.n === 1 ? (xa + xb) / 2 : xa + (xb - xa) * i / (l.n - 1);
        o += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r.toFixed(1)}" fill="${col}"></circle>`;
      }
    }
    if (dims) {      // 치수선: 아래 = 폭 b, 왼쪽 = 춤 h
      const yb = y0 + H + 10, xl = x0 - 10, st = `stroke="#5F6B80" stroke-width="1"`, tx = `font-size="11" fill="#1C2433" font-family="sans-serif" text-anchor="middle"`;
      o += `<line x1="${x0}" y1="${yb}" x2="${x0 + W}" y2="${yb}" ${st}></line><line x1="${x0}" y1="${yb - 4}" x2="${x0}" y2="${yb + 4}" ${st}></line><line x1="${x0 + W}" y1="${yb - 4}" x2="${x0 + W}" y2="${yb + 4}" ${st}></line>`
        + `<text x="${x0 + W / 2}" y="${yb + 12}" ${tx}>${m.b}</text>`
        + `<line x1="${xl}" y1="${y0}" x2="${xl}" y2="${y0 + H}" ${st}></line><line x1="${xl - 4}" y1="${y0}" x2="${xl + 4}" y2="${y0}" ${st}></line><line x1="${xl - 4}" y1="${y0 + H}" x2="${xl + 4}" y2="${y0 + H}" ${st}></line>`
        + `<text x="${xl - 5}" y="${y0 + H / 2}" ${tx} transform="rotate(-90 ${xl - 5} ${y0 + H / 2})">${m.h}</text>`;
    }
    return `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="보 단면 ${m.b} × ${m.h}">${o}</svg>`;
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

  // ── 화면 그리기 ────────────────────────────────────────
  const app = $("#app");
  function render() {
    closePop(true);
    const wk = view === "work" && cur();
    $("#btnList").classList.toggle("rv-hide", !wk); $("#btnUndo").classList.toggle("rv-hide", !wk); $("#btnMenu").classList.toggle("rv-hide", !wk);
    if (!wk) { view = "home"; app.innerHTML = homeHtml(); return; }
    app.innerHTML = `<div class="rv-wk"><nav class="rv-list" aria-label="부재 목록"></nav><div class="rv-res" id="res" aria-label="검토 결과"></div>`
      + `<div class="rv-steps" role="tablist" aria-label="입력 단계"></div><section class="rv-panel" id="panel" aria-label="입력"></section><div class="rv-nav"></div></div>`;
    refresh();
  }
  function refresh() {      // 값이 바뀔 때마다: 목록 · 단계 · 입력 · 결과를 다시 그림 (입력창은 그대로 둠)
    const m = cur(); if (!m || view !== "work") return;
    const R = calcOf(m), ld = hasLoad(m);
    $(".rv-list").innerHTML = `<div class="rv-list-in">` + P.members.map((x) => {
      const r = x === m ? R : calcOf(x), l = hasLoad(x), t = l ? f2(r.maxRatio) : "–", c = !l ? "#5F6B80" : !r.ok ? "#C2362B" : r.maxRatio > 0.9 ? "#B45309" : "#166534";
      return `<button class="rv-li${x.id === m.id ? " on" : ""}" data-open="${x.id}"><b>${esc(x.name)}</b><i style="color:${c}">${t}</i></button>`;
    }).join("") + `</div><button class="rv-add" data-act="add">＋ 추가</button>`;
    const mx = (k) => Math.max(...m.secs.map((s) => s[k]));
    const sum = [`fck ${m.fck} · SD${m.fy}`, `${m.b} × ${m.h}`, `단면 ${m.secs.length}개`, ld ? `Mu ${Math.max(mx("mn"), mx("mp"))} · Vu ${mx("vu")}` : "아직 없음", ld ? `${R.ok ? "O.K" : "N.G"} ${f2(R.maxRatio)}` : "강도만"];
    $(".rv-steps").innerHTML = STEPS.map((l, i) => `<button class="rv-step${i === step ? " on" : ""}" role="tab" aria-selected="${i === step}" data-step="${i}"><span class="l">${l}</span><span class="v">${sum[i]}</span></button>`).join("");
    const pn = $("#panel"), st = pn.scrollTop;
    pn.innerHTML = [panelMat, panelForm, panelBars, panelLoad, panelReport][step](m, R);
    pn.scrollTop = st;
    $(".rv-nav").innerHTML = (step > 0 ? `<button class="rv-btn" data-step="${step - 1}">← ${STEPS[step - 1]}</button>` : "")
      + (step < 3 ? `<button class="rv-btn pri" data-step="${step + 1}">${STEPS[step + 1]} →</button>` : step === 3 ? `<button class="rv-btn pri" data-step="4">결과 보기 →</button>` : `<button class="rv-btn pri" data-act="pdf">PDF로 저장</button>`);
    $("#res").innerHTML = resHtml(m, R);
  }

  function homeHtml() {
    const types = [["slab", "슬래브", "1방향 · 2방향"], ["beam", "보", "휨 · 전단 · 균열"], ["col", "기둥", "P-M · 전단"], ["wall", "벽체", "면내 전단 · 경계요소"], ["found", "기초", "지내력 · 뚫림 전단"]];
    const list = P.members.map((x) => {
      const r = calcOf(x), cls = !hasLoad(x) ? "none" : r.ok ? "" : "ng", t = !hasLoad(x) ? "하중 없음" : (r.ok ? "O.K " : "N.G ") + f2(r.maxRatio);
      return `<button class="rv-mrow" data-open="${x.id}"><b>${esc(x.name)}</b><span>RC 보 · ${x.b} × ${x.h}</span><i class="rv-pill ${cls}" style="font-style:normal">${t}</i></button>`;
    }).join("");
    return `<div class="rv-home">
      <div class="rv-h2">새로 검토할 부재</div>
      <div class="rv-types">${types.map(([id, n, d]) => `<button class="rv-type${id === "beam" ? "" : " soon"}" data-new="${id}"><b>${n}</b><span>${d}</span><i class="rv-tag" style="font-style:normal">${id === "beam" ? "RC" : "준비 중"}</i></button>`).join("")}</div>
      ${list ? `<div class="rv-h2">이어서 하기</div><div class="rv-mlist">${list}</div>` : ""}
      <div class="rv-note">넣은 값은 이 기기에 자동으로 저장됩니다. 인터넷이 없어도 됩니다.<br>계산은 PC 프로그램 Basic Design 의 RC Beam Lite 와 같은 식입니다 (KDS 14 20 20 · 22).</div>
    </div>`;
  }

  // 표: cols = 열 제목, rows = [{label, sub, cells:[{k, t, dim, over}]}]
  function tableHtml(cols, rows, hint) {
    const lw = cols.length >= 3 ? 22 : cols.length === 2 ? 24 : 34, cw = (100 - lw) / cols.length;
    return `<table class="rv-tb"><thead><tr><th scope="col" style="width:${lw}%;text-align:left;font-size:12px;color:#5F6B80;font-weight:500">${hint || "칸을 눌러 고치기"}</th>`
      + cols.map((c) => `<th scope="col" style="width:${cw}%">${c}</th>`).join("") + `</tr></thead><tbody>`
      + rows.map((r) => `<tr><th scope="row">${r.label}${r.sub ? `<small>${r.sub}</small>` : ""}</th>` + r.cells.map((c) =>
        `<td><button class="rv-cell${c.dim ? " dim" : ""}${c.over ? " over" : ""}${pop && pop.key === c.k ? " sel" : ""}" data-k="${c.k}">${c.t}</button></td>`).join("") + `</tr>`).join("")
      + `</tbody></table>`;
  }
  function panelMat(m) {
    return tableHtml(["값"], [
      { label: "콘크리트 fck", sub: "설계기준 압축강도", cells: [{ k: "fck", t: m.fck + " MPa" }] },
      { label: "주근 fy", sub: "상 · 하부근", cells: [{ k: "fy", t: `SD${m.fy}` }] },
      { label: "스터럽 fys", sub: "전단철근", cells: [{ k: "fys", t: `SD${m.fys}` }] },
      { label: "골조 종류", sub: "내진 상세 기준", cells: [{ k: "frame", t: FRAMES[m.frame] }] },
      { label: "휨 강도감소계수", sub: "φf (인장지배)", cells: [{ k: "phiF", t: f2(m.phiF) }] },
      { label: "전단 강도감소계수", sub: "φv", cells: [{ k: "phiV", t: f2(m.phiV) }] },
      { label: "균열 계수 κcr", sub: "노출 환경", cells: [{ k: "kcr", t: KCR[m.kcr] || m.kcr }] },
    ]) + `<div class="rv-hint">${m.frame === "omf" ? "보통모멘트골조: 휨 · 전단 · 균열만 검토합니다." : `${FRAMES[m.frame]}: 휨 · 전단 · 균열에 더해 내진 상세(접합면 휨강도 비, 후프 간격${m.frame === "smf" ? ", 주근비, 보 폭" : ""})를 같이 검토합니다. 설계전단력 Vu 는 내진 기준에 맞게 구한 값을 넣어 주세요.`}</div>`;
  }
  function panelForm(m) {
    const n = m.secs.length;
    return `<div class="rv-hint"><b style="color:#1C2433">단면 구성</b></div>
      <div class="rv-pics">${[1, 2, 3].map((k) => `<button class="rv-pic${k === n ? " on" : ""}" data-form="${k}" style="flex-direction:column;align-items:stretch;gap:4px"><span class="t"><b>${FORM_NAMES[k]}</b></span>${elevSvg(k, 200).replace('width="200"', 'width="100%"')}</button>`).join("")}</div>`
      + tableHtml(["값"], [
        { label: "이름", cells: [{ k: "name", t: esc(m.name) }] },
        { label: "폭 b", sub: "mm", cells: [{ k: "b", t: m.b }] },
        { label: "춤 h", sub: "mm", cells: [{ k: "h", t: m.h }] },
        { label: "피복", sub: "스터럽 바깥까지 mm", cells: [{ k: "cc", t: m.cc }] },
      ]);
  }
  // 단면 그림 줄. click = true 면 누를 수 있는 버튼 (③ 배근), false 면 그림만 (결과)
  function picsHtml(m, hlKey, click) {
    const L = labelsOf(m), n = m.secs.length, big = n === 1, hi = hlKey ? hlKey.split(":") : null, tag = click ? "button" : "div";
    return `<div class="rv-pics">` + m.secs.map((s, i) => {
      const on = hi && +hi[1] === i;
      return `<${tag} class="rv-pic${on ? " on" : ""}"${click ? ` data-pic="${i}"` : ""}>${secSvg(m, s, big ? 140 : 112, big ? 170 : 140, on ? hi[0] : null, true)}<span class="t"><b>${L[i]}</b>`
        + `<span>상 ${rb2(s.tn1, s.tn2, s.tb)}</span><span>하 ${rb2(s.bn1, s.bn2, s.bb)}</span><span>${stir(s)}</span></span></${tag}>`;
    }).join("") + `</div>`;
  }
  function panelBars(m) {
    const L = labelsOf(m), row = (label, key, bar, sub) => ({ label, sub, cells: m.secs.map((s, i) => ({ k: `${key}:${i}`, t: rb(s[key], s[bar]), dim: !s[key], over: key[2] === "1" && s[key] > maxOf(m, s, s[bar]) })) });
    return picsHtml(m, pop && /^(tn|bn|pic)/.test(pop.key) ? pop.key : null, true)
      + tableHtml(L, [row("상부 1단", "tn1", "tb"), row("상부 2단", "tn2", "tb"), row("하부 2단", "bn2", "bb"), row("하부 1단", "bn1", "bb"),
        { label: "스터럽", cells: m.secs.map((s, i) => ({ k: `st:${i}`, t: `${s.vb}@${s.vs}` })) },
        { label: "leg 수", cells: m.secs.map((s, i) => ({ k: `vl:${i}`, t: s.vl })) },
        { label: "1단 최대 개수", sub: "자동 = 순간격 25 mm", cells: m.secs.map((s, i) => ({ k: `maxN:${i}`, t: s.maxN ? `직접 ${s.maxN}` : `자동 ${autoMax(m, s, s.bb)}`, dim: !s.maxN })) }]);
  }
  function panelLoad(m) {
    const L = labelsOf(m), row = (label, sub, key) => ({ label, sub, cells: m.secs.map((s, i) => ({ k: `${key}:${i}`, t: s[key] || "0", dim: !s[key] })) });
    return `<div style="display:flex;justify-content:center">${elevSvg(m.secs.length, 300)}</div>`
      + tableHtml(L, [row("Mu (−)", "상부 인장 kN·m", "mn"), row("Mu (+)", "하부 인장 kN·m", "mp"), row("Vu", "전단 kN", "vu")])
      + `<div class="rv-hint">계수하중으로 구한 값을 크기만 넣습니다. 0 이면 그 항목은 검토하지 않습니다.</div>`;
  }

  // 결과 화면 (계산서 모양): 위에 단면 그림, 아래에 휨 · 전단 표.  PDF 는 같은 내용을 report.js 가 만듦
  const rcls = (v, ok) => (v <= 0 ? "z" : !ok || v > 1 + 1e-9 ? "ng" : "");
  function panelReport(m, R) {
    const L = labelsOf(m), ld = hasLoad(m), S = R.sections;
    const head = `<thead><tr><th scope="col" style="width:${100 - 20 * L.length}%"></th>${L.map((l) => `<th scope="col" style="width:20%">${l}</th>`).join("")}</tr></thead>`;
    const tr = (name, f, cls) => `<tr><th scope="row">${name}</th>${S.map((s, i) => `<td class="${cls ? cls(s) : ""}">${f(s, m.secs[i])}</td>`).join("")}</tr>`;
    const fl = (k, key) => tr(`Mu (${k === "neg" ? "−" : "+"}) <small>kN·m</small>`, (s, c) => c[key].toFixed(1))
      + tr(`설계강도 φMn <small>kN·m</small>`, (s) => (s.flex[k] ? s.flex[k].phiMn.toFixed(1) : "–"))
      + tr(`검토비 Mu / φMn`, (s) => (s.flex[k] && s.flex[k].mu > 0 ? s.flex[k].ratio.toFixed(3) : "–"), (s) => "r " + (s.flex[k] ? rcls(s.flex[k].ratio, s.flex[k].ok) : "z"));
    const seis = !R.seis ? "" : `<h3>4. 내진 상세 (${R.seis.name})</h3><table class="rv-rp"><thead><tr><th scope="col" style="width:16%;text-align:left">단면</th><th scope="col" style="width:38%;text-align:left">항목</th><th scope="col" style="width:16%">값</th><th scope="col" style="width:30%">기준</th></tr></thead><tbody>`
      + R.seis.rows.map((r) => r.items.map((it) => `<tr><th scope="row">${r.label}</th><td style="text-align:left">${it.name}</td><td class="r ${it.ok ? "" : "ng"}">${it.val}</td><td>${it.lim}</td></tr>`).join("")).join("") + `</tbody></table>`;
    const warns = S.flatMap((s) => s.warn.map((w) => `<li>${L.length > 1 ? `[${s.label}] ` : ""}${esc(w)}</li>`));
    return `<div class="rv-rpt">
      <div class="rv-ban${!ld ? " none" : R.ok ? "" : " ng"}"><b class="k">${!ld ? "–" : R.ok ? "✓ O.K" : "✕ N.G"}</b><span class="d"><b>${esc(m.name)} · RC 보 ${m.b} × ${m.h}</b><span>${ld ? `가장 큰 비 ${f2(R.maxRatio)}` : "하중을 넣으면 판정합니다"}</span></span></div>
      <h3>1. 설계 정보</h3>
      <div class="rv-info"><span>기준</span><b>KDS 14 20 : 2022 (KDS 41 20 00)</b><span>재료</span><b>fck ${m.fck} · fy ${m.fy} · fys ${m.fys} MPa</b><span>단면</span><b>${m.b} × ${m.h} mm · 피복 ${m.cc} mm</b><span>골조 · 계수</span><b>${FRAMES[m.frame]} · φf ${f2(m.phiF)} · φv ${f2(m.phiV)} · κcr ${m.kcr}</b></div>
      ${picsHtml(m, null, false)}
      <h3>2. 휨 강도</h3>
      <table class="rv-rp">${head}<tbody>${fl("neg", "mn")}<tr class="gap"><td></td></tr>${fl("pos", "mp")}<tr class="gap"><td></td></tr>
        ${tr("상부 철근량 As <small>mm²</small>", (s) => s.asTop.toFixed(0))}${tr("하부 철근량 As <small>mm²</small>", (s) => s.asBot.toFixed(0))}</tbody></table>
      <h3>3. 전단 강도</h3>
      <table class="rv-rp">${head}<tbody>
        ${tr("Vu <small>kN</small>", (s) => s.shear.vu.toFixed(1))}${tr("콘크리트 φVc <small>kN</small>", (s) => s.shear.phiVc.toFixed(1))}${tr("철근 φVs <small>kN</small>", (s) => (m.phiV * s.shear.vsProv).toFixed(1))}
        ${tr("전단철근량 Av/s <small>mm²/m</small>", (s) => s.shear.avs.toFixed(0))}${tr("스터럽", (s, c) => stir(c))}
        ${tr("검토비 Vu / φVn", (s) => (s.shear.vu > 0 ? s.ratioV.toFixed(3) : "–"), (s) => "r " + rcls(s.ratioV, s.shear.ok && s.shear.sOk))}</tbody></table>
      ${seis}
      ${warns.length ? `<h3>확인할 것</h3><ul class="rv-warn">${warns.join("")}</ul>` : ""}
    </div>`;
  }

  // 오른쪽(탭 가로) · 위쪽 띠(좁은 화면)의 짧은 결과
  function resHtml(m, r) {
    const L = labelsOf(m), ld = hasLoad(m);
    const cls = (v, ok) => (v <= 0 ? "z" : !ok || v > 1 + 1e-9 ? "ng" : v > 0.9 ? "w" : "");
    const cell = (v, ok) => `<td class="${cls(v, ok)}">${v > 0 ? f2(v) : "–"}</td>`;
    const head = `<tr><th scope="col" style="width:${100 - 22 * L.length}%"></th>${L.map((l) => `<th scope="col" style="width:22%">${l}</th>`).join("")}</tr>`;
    const fx = (s, k) => s.flex[k];
    const ban = !ld ? `<button class="rv-ban none" data-step="4"><b class="k">–</b><span class="d"><b>하중을 넣으면 판정합니다</b><span>지금은 설계강도만 보여 줍니다</span></span><span class="tg">›</span></button>`
      : `<button class="rv-ban${r.ok ? "" : " ng"}" data-step="4"><b class="k">${r.ok ? "✓ O.K" : "✕ N.G"}</b><span class="d"><b>${r.ok ? "모두 만족" : "만족하지 못함"}</b><span>가장 큰 비 ${f2(r.maxRatio)}</span></span><span class="tg">›</span></button>`;
    const warns = r.sections.flatMap((s) => s.warn.map((w) => `<li>${L.length > 1 ? `[${s.label}] ` : ""}${esc(w)}</li>`));
    const det = !detOpen ? "" : `<div class="rv-det">` + r.sections.map((s) => {
      const p = fx(s, "pos"), n = fx(s, "neg"), sh = s.shear, one = (f, nm) => (f ? `${nm}: d ${f.d.toFixed(0)} · c ${f.c.toFixed(0)} mm · εt ${f.epsT.toFixed(4)} · φ ${f.phi.toFixed(3)} · 철근 간격 ${f.s === null ? "–" : f.s.toFixed(0)} / 제한 ${f.smax.toFixed(0)} mm<br>` : "");
      return `<b>${s.label}</b><br>${one(n, "휨 (−)")}${one(p, "휨 (+)")}1.2Mcr ${(1.2 * s.mcr).toFixed(0)} kN·m<br>전단: φVc ${sh.phiVc.toFixed(0)} · φVs ${(m.phiV * sh.vsProv).toFixed(0)} kN · 필요 간격 ${sh.sReq === null ? "–" : "@" + sh.sReq} · 최대 간격 ${sh.sMax.toFixed(0)} mm<br>`;
    }).join("") + `KDS 14 20 20 (휨 · 균열), KDS 14 20 22 (전단)</div>`;
    return ban + `<div class="rv-box"><h3>검토비 (필요 / 설계강도)</h3><table class="rv-rt"><thead>${head}</thead><tbody>
        <tr><th scope="row">휨 (−)</th>${r.sections.map((s) => (fx(s, "neg") ? cell(fx(s, "neg").ratio, fx(s, "neg").ok) : `<td class="z">–</td>`)).join("")}</tr>
        <tr><th scope="row">휨 (+)</th>${r.sections.map((s) => (fx(s, "pos") ? cell(fx(s, "pos").ratio, fx(s, "pos").ok) : `<td class="z">–</td>`)).join("")}</tr>
        <tr><th scope="row">전단</th>${r.sections.map((s) => cell(s.ratioV, s.shear.ok && s.shear.sOk)).join("")}</tr></tbody></table></div>`
      + `<div class="rv-box"><h3>설계강도</h3><table class="rv-rt"><thead>${head}</thead><tbody>
        <tr><th scope="row">φMn (−)</th>${r.sections.map((s) => `<td class="cap">${fx(s, "neg") ? fx(s, "neg").phiMn.toFixed(0) : "–"}</td>`).join("")}</tr>
        <tr><th scope="row">φMn (+)</th>${r.sections.map((s) => `<td class="cap">${fx(s, "pos") ? fx(s, "pos").phiMn.toFixed(0) : "–"}</td>`).join("")}</tr>
        <tr><th scope="row">φVn</th>${r.sections.map((s) => `<td class="cap">${s.shear.phiVn.toFixed(0)}</td>`).join("")}</tr></tbody></table><span class="rv-hint">kN·m, kN</span></div>`
      + (warns.length ? `<div class="rv-box"><h3>확인할 것</h3><ul class="rv-warn">${warns.join("")}</ul></div>` : "")
      + `<button class="rv-btn" data-act="det" style="text-align:left">${detOpen ? "계산 과정 접기 ▴" : "계산 과정 보기 ▾"}</button>` + det;
  }

  // ── PDF ──────────────────────────────────────────────
  async function savePdf() {
    const m = cur(); if (!m) return;
    if (!STR.canWork()) return STR.toast("뷰어 상태입니다");
    STR.toast("PDF 를 만드는 중…");
    try {
      const bytes = await REPORT.beamPdf({ m, R: calcOf(m), L: labelsOf(m), frame: FRAMES[m.frame], figs: m.secs.map((s) => secSvg(m, s, 150, 170, null, true)), date: new Date().toISOString().slice(0, 10) });
      const name = `부재검토_${m.name}.pdf`;
      if (typeof STR.saveFile === "function") {                                                                        // 앱: 공유 창으로 내보내기 (js/home.js STRHOST.saveFile)
        try { await STR.saveFile(name, bytes, "application/pdf"); }
        catch (e) { if (!/cancel|abort/i.test(String((e && e.message) || e))) { console.error(e); STR.toast("PDF 를 내보내지 못했습니다"); } }
        return;
      }
      const a = document.createElement("a");                                                                           // 브라우저: 내려받기
      a.href = URL.createObjectURL(new Blob([bytes], { type: "application/pdf" })); a.download = name;
      document.body.append(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
      STR.toast(STR.standalone ? `${name} 저장` : "저장을 요청했습니다. 파일이 안 보이면 앱 업데이트가 필요합니다.", 3500);
    } catch (e) { console.error(e); STR.toast("PDF 를 만들지 못했습니다"); }
  }

  // ── 입력창 ────────────────────────────────────────────
  // 칸 이름(key) → 입력창 내용 {title, eds:[편집기], btns:[{t, fn}]}
  //   편집기: {t:"rail", label, vals, get, set, fmt, lock, wide, direct:{unit}} | {t:"num", label, unit, get, set} | {t:"text", get, set}
  function specFor(key) {
    const m = cur(), [k, si] = key.split(":"), i = +si, s = m.secs[i], L = labelsOf(m), multi = m.secs.length > 1;
    const sd = (v) => "SD" + v, copyBtn = (keys) => (multi ? [{ t: "다른 단면에 복사", fn: () => { m.secs.forEach((x) => keys.forEach((q) => { x[q] = s[q]; })); STR.toast("모든 단면에 넣었습니다"); } }] : []);
    const ttl = (n) => (multi ? `${L[i]} · ${n}` : n);
    switch (k) {
      case "fck": return { title: "콘크리트 fck (MPa)", eds: [{ t: "rail", label: "자주 쓰는 강도", vals: [18, 21, 24, 27, 30, 35, 40, 50], get: () => m.fck, set: (v) => { m.fck = v; }, direct: { unit: "MPa" } }] };
      case "fy": return { title: "주근 강도", eds: [{ t: "rail", label: "철근 종류", vals: [300, 400, 500, 600], fmt: sd, get: () => m.fy, set: (v) => { m.fy = v; } }] };
      case "fys": return { title: "스터럽 강도", eds: [{ t: "rail", label: "철근 종류", vals: [300, 400, 500], fmt: sd, get: () => m.fys, set: (v) => { m.fys = v; } }] };
      case "frame": return { title: "골조 종류 (내진 상세 기준)", eds: [{ t: "rail", wide: true, label: "모멘트골조", vals: ["omf", "imf", "smf"], fmt: (v) => FRAMES[v].replace("모멘트골조", ""), get: () => m.frame, set: (v) => { m.frame = v; } }] };
      case "phiF": return { title: "휨 강도감소계수 φf", eds: [{ t: "rail", label: "인장지배 단면의 값 (기본 0.85)", vals: range(0.65, 0.9, 0.05), fmt: f2, get: () => m.phiF, set: (v) => { m.phiF = v; }, direct: { unit: "", max: 1 } }] };
      case "phiV": return { title: "전단 강도감소계수 φv", eds: [{ t: "rail", label: "기본 0.75", vals: range(0.6, 0.85, 0.05), fmt: f2, get: () => m.phiV, set: (v) => { m.phiV = v; }, direct: { unit: "", max: 1 } }] };
      case "kcr": return { title: "균열 계수 κcr", eds: [{ t: "rail", wide: true, label: "노출 환경", vals: [210, 280], fmt: (v) => (v === 210 ? "210 그 외" : "280 건조"), get: () => m.kcr, set: (v) => { m.kcr = v; }, direct: { unit: "" } }] };
      case "name": return { title: "부재 이름", eds: [{ t: "text", get: () => m.name, set: (v) => { m.name = v.trim().slice(0, 12) || m.name; } }] };
      case "b": return { title: "폭 b (mm)", eds: [{ t: "rail", label: "50 mm 씩", vals: range(200, 1200, 50), get: () => m.b, set: (v) => { m.b = v; }, direct: { unit: "mm" } }] };
      case "h": return { title: "춤 h (mm)", eds: [{ t: "rail", label: "50 mm 씩", vals: range(300, 2000, 50), get: () => m.h, set: (v) => { m.h = v; }, direct: { unit: "mm" } }] };
      case "cc": return { title: "피복 (mm)", eds: [{ t: "rail", label: "스터럽 바깥까지", vals: [20, 30, 40, 50, 60, 80, 100], get: () => m.cc, set: (v) => { m.cc = v; }, direct: { unit: "mm" } }] };
      case "maxN": return { title: ttl("1단 최대 개수"), eds: [{ t: "rail", label: `자동 = 순간격 25 mm 또는 철근 지름 (지금 ${autoMax(m, s, s.bb)}개)`, vals: [0].concat(range(2, 14)), fmt: (v) => (v ? v : "자동"), get: () => s.maxN, set: (v) => { s.maxN = v; } }], btns: copyBtn(["maxN"]) };
      case "pic": return { title: `${L[i]} 단면`, plain: true, eds: [], btns: copyBtn(REBAR_KEYS) };
      case "tn1": case "tn2": case "bn1": case "bn2": {
        const top = k[0] === "t", bar = top ? "tb" : "bb", first = k[2] === "1", k2 = (top ? "tn" : "bn") + "2", mxn = () => maxOf(m, s, s[bar]);
        const eds = [{ t: "rail", label: "개수", vals: range(first ? 2 : 0, 14), get: () => s[k], set: (v) => { s[k] = v; }, lock: (v) => v > mxn(), note: () => (s[k] > mxn() ? `1단 최대 ${mxn()}개를 넘음` : s[k] === mxn() ? `가득 ${s[k]} / ${mxn()}` : `${s[k]} / 최대 ${mxn()}`) },
          { t: "rail", label: `지름 (${top ? "상부" : "하부"} 1 · 2단 같이)`, vals: MAIN_BARS, get: () => s[bar], set: (v) => { s[bar] = v; } }];
        const btns = copyBtn([k, bar]);
        if (first) btns.unshift({ t: "넘는 만큼 2단으로", show: () => s[k] > mxn(), fn: () => { const over = s[k] - mxn(); s[k] = mxn(); s[k2] = Math.min(s[k2] + over, 14); } });
        return { title: ttl(`${top ? "상부" : "하부"} ${first ? 1 : 2}단`), eds, btns };
      }
      case "st": return { title: ttl("스터럽"), eds: [{ t: "rail", label: "지름", vals: STIR_BARS, get: () => s.vb, set: (v) => { s.vb = v; } },
        { t: "rail", label: "간격 (mm)", vals: [100, 125, 150, 175, 200, 250, 300, 400], get: () => s.vs, set: (v) => { s.vs = v; }, direct: { unit: "mm" } }], btns: copyBtn(["vb", "vs"]) };
      case "vl": return { title: ttl("스터럽 leg 수"), eds: [{ t: "rail", label: "leg 수", vals: [2, 3, 4, 5, 6], get: () => s.vl, set: (v) => { s.vl = v; } }], btns: copyBtn(["vl"]) };
      case "mn": case "mp": case "vu": {
        const nm = { mn: "Mu (−) 상부 인장", mp: "Mu (+) 하부 인장", vu: "Vu 전단" }[k];
        return { title: ttl(nm), eds: [{ t: "num", unit: k === "vu" ? "kN" : "kN·m", get: () => s[k], set: (v) => { s[k] = v; } }], btns: copyBtn([k]) };
      }
    }
    return null;
  }

  function openPop(key, anchor) {
    if (!canEdit()) return;
    const spec = specFor(key); if (!spec) return;
    closePop(true); snap();
    pop = { key, spec, anchor: anchor ? anchor.getBoundingClientRect() : null };
    refresh(); drawPop();
  }
  function menuPop(title, items) { closePop(true); pop = { key: "menu", spec: { title, menu: items } }; drawPop(); }
  function openMenu() {
    const m = cur(); if (!m) return;
    let sure = false;
    menuPop(m.name, [
      { t: "이름 바꾸기", fn: () => { openPop("name"); return true; } },
      { t: "PDF로 저장", fn: () => { closePop(); savePdf(); return true; } },
      { t: "현장조사 자료 가져오기 (준비 중)", fn: () => { STR.toast("다음 업데이트에서 넣을 예정입니다"); return true; } },
      { t: "이 부재 삭제", fn: (b) => { if (!canEdit()) return true; if (!sure) { sure = true; b.textContent = "한 번 더 누르면 삭제합니다"; b.style.color = "#C2362B"; return true; } snap(); P.members = P.members.filter((x) => x.id !== m.id); P.cur = P.members[0] ? P.members[0].id : null; save(); return false; } },
    ]);
  }
  function askAdd() {          // [＋ 추가]: 지금 부재를 복사. 번호가 비어 있으면 어느 번호로 넣을지 물음
    const m = cur(), nb = numbering(m);
    if (!nb.gap) return addBeam(m);
    menuPop(`${m.name} 복사해서 추가`, [
      { t: `빈 번호로 추가 (${nb.pre}${nb.gap})`, fn: () => { addBeam(m, nb.gap); return true; } },
      { t: `마지막 번호로 추가 (${nb.pre}${nb.next})`, fn: () => { addBeam(m); return true; } },
    ]);
  }
  function closePop(quiet) {
    if (!pop) return false;
    pop = null;
    const b = $(".rv-back"), p = $(".rv-pop"); if (b) b.remove(); if (p) p.remove();
    const pn = $("#panel"); if (pn) pn.style.paddingBottom = "";
    if (!quiet) refresh();
    return true;
  }
  function commit() { save(); refresh(); syncPop(); }

  function drawPop() {
    const old = $(".rv-pop"); if (old) old.remove();
    let back = $(".rv-back");
    if (!back) { back = document.createElement("div"); back.className = "rv-back"; app.append(back); }
    const el = document.createElement("div"); el.className = "rv-pop"; el.setAttribute("role", "dialog"); el.setAttribute("aria-label", pop.spec.title + " 입력창");
    const sp = pop.spec;
    let h = `<div class="hd"><b>${esc(sp.title)}</b>${sp.menu || sp.plain ? "" : `<span>좌우로 밀거나 눌러서</span>`}</div>`;
    if (sp.menu) h += `<div class="mn">${sp.menu.map((x, i) => `<button class="rv-btn" data-menu="${i}">${x.t}</button>`).join("")}</div>`;
    (sp.eds || []).forEach((e, i) => {
      if (e.t === "rail") {
        h += `<div class="rv-ed"><div class="lb"><span>${e.label} <em data-note="${i}"></em></span>${e.direct ? `<button class="rv-mini" data-direct="${i}">직접 입력</button>` : ""}</div>`
          + `<div class="rv-rail${e.wide ? " wide" : ""}" data-rail="${i}">${e.vals.map((v, j) => `<button data-j="${j}">${e.fmt ? e.fmt(v) : v}</button>`).join("")}</div></div>`;
      } else if (e.t === "num") {
        h += `<div class="rv-ed">${e.label ? `<div class="lb"><span>${e.label}</span></div>` : ""}<div class="rv-num" data-num="${i}"><span></span><small>${e.unit || ""}</small></div>`
          + `<div class="rv-keys" data-keys="${i}">${["7", "8", "9", "4", "5", "6", "1", "2", "3", ".", "0", "⌫"].map((c) => `<button data-c="${c}"${c === "⌫" ? ' aria-label="지우기"' : ""}>${c}</button>`).join("")}</div></div>`;
      } else if (e.t === "text") {
        h += `<div class="rv-ed"><input class="rv-text" data-text="${i}" maxlength="12" value="${esc(e.get())}" aria-label="${esc(sp.title)}"></div>`;
      }
    });
    if (!sp.menu) h += `<div class="bt">${(sp.btns || []).map((b, i) => `<button class="rv-btn" data-pbtn="${i}">${b.t}</button>`).join("")}<button class="rv-btn pri" data-done>완료 ✓</button></div>`;
    el.innerHTML = h; app.append(el);
    // 자리: 넓은 화면 = 누른 칸 바로 아래 (자리가 없으면 옆), 좁은 화면 = 아래에서 올라오는 판 (CSS)
    const ar = app.getBoundingClientRect(), a = pop.anchor;
    if (a && window.innerWidth >= 720) {
      const w = el.offsetWidth, hh = el.offsetHeight;
      let left = Math.max(8, Math.min(a.left + a.width / 2 - w / 2 - ar.left, ar.width - w - 8));
      let top = a.bottom - ar.top + 8;
      if (top + hh > ar.height - 8) {      // 아래에 자리가 없으면: 칸 옆(오른쪽, 안 되면 왼쪽)에 바닥을 맞춰 띄움 — 위 그림과 누른 칸을 가리지 않게
        top = Math.max(8, ar.height - hh - 8);
        left = a.right - ar.left + 10 + w <= ar.width - 8 ? a.right - ar.left + 10 : Math.max(8, a.left - ar.left - w - 10);
      }
      el.style.left = left + "px"; el.style.top = top + "px";
    } else if (window.innerWidth >= 720) { el.style.right = "12px"; el.style.top = "8px"; }
    else { const pn = $("#panel"); if (pn) { pn.style.paddingBottom = el.offsetHeight + "px"; const c = $(".rv-cell.sel"); if (c) c.scrollIntoView({ block: "nearest" }); } }
    // 레일: 지금 값을 가운데로, 밀어서 멈춘 자리의 값을 고름
    el.querySelectorAll(".rv-rail").forEach((rail) => {
      const e = sp.eds[+rail.dataset.rail];
      const center = (j, smooth) => { const b = rail.children[j]; if (b) rail.scrollTo({ left: b.offsetLeft - (rail.clientWidth - b.offsetWidth) / 2, behavior: smooth ? "smooth" : "auto" }); };
      center(nearest(e.vals, e.get()), false);
      let tm = 0, ready = false;
      setTimeout(() => { ready = true; }, 120);
      rail.addEventListener("scroll", () => {
        if (!ready) return;
        clearTimeout(tm);
        tm = setTimeout(() => {
          const mid = rail.scrollLeft + rail.clientWidth / 2;
          let best = 0, bd = 1e9;
          for (let j = 0; j < rail.children.length; j++) { const b = rail.children[j], d = Math.abs(b.offsetLeft + b.offsetWidth / 2 - mid); if (d < bd) { bd = d; best = j; } }
          if (e.vals[best] !== e.get()) { e.set(e.vals[best]); try { if (navigator.vibrate) navigator.vibrate(8); } catch (x) { /* 진동 없음 */ } commit(); }
        }, 90);
      }, { passive: true });
      rail.addEventListener("click", (ev) => {
        const b = ev.target.closest("button"); if (!b) return;
        const j = +b.dataset.j;
        if (e.vals[j] !== e.get()) { e.set(e.vals[j]); commit(); }
        center(j, true);
      });
    });
    el.querySelectorAll("[data-num]").forEach((box) => { const e = sp.eds[+box.dataset.num]; e.str = String(e.get() || 0); e.fresh = true; });
    const tx = $(".rv-text", el);
    if (tx) { tx.addEventListener("input", () => { sp.eds[+tx.dataset.text].set(tx.value); save(); }); tx.addEventListener("keydown", (ev) => { if (ev.key === "Enter") closePop(); }); tx.focus(); tx.select(); }
    syncPop();
  }
  const nearest = (vals, v) => { let b = 0; if (typeof v !== "number") return Math.max(0, vals.indexOf(v)); vals.forEach((x, j) => { if (Math.abs(x - v) < Math.abs(vals[b] - v)) b = j; }); return b; };
  function syncPop() {       // 입력창 안의 표시(고른 값 · 넘는 값 · 안내 글 · 버튼)를 지금 값에 맞춤
    const el = $(".rv-pop"); if (!el || !pop) return;
    const sp = pop.spec;
    el.querySelectorAll(".rv-rail").forEach((rail) => {
      const i = +rail.dataset.rail, e = sp.eds[i], v = e.get();
      for (const b of rail.children) { const x = e.vals[+b.dataset.j]; b.setAttribute("aria-pressed", x === v); b.classList.toggle("lock", !!(e.lock && e.lock(x))); }
      const nt = $(`[data-note="${i}"]`, el); if (nt) nt.textContent = e.note ? "· " + e.note() : e.vals.includes(v) ? "" : `· 지금 ${v}`;
    });
    el.querySelectorAll("[data-num]").forEach((box) => { box.firstElementChild.textContent = sp.eds[+box.dataset.num].str; });
    el.querySelectorAll("[data-pbtn]").forEach((b) => { const x = sp.btns[+b.dataset.pbtn]; b.classList.toggle("rv-hide", !!(x.show && !x.show())); });
  }

  // ── 누르기 ────────────────────────────────────────────
  app.addEventListener("click", (ev) => {
    const t = ev.target;
    if (t.classList.contains("rv-back")) {        // 입력창 바깥: 닫고, 그 자리에 다른 칸이 있으면 바로 그 칸을 엶
      t.style.display = "none";
      const under = document.elementFromPoint(ev.clientX, ev.clientY), cell = under && under.closest(".rv-cell"), k = cell && cell.dataset.k;
      closePop();
      if (k) { const c = $(`.rv-cell[data-k="${k}"]`); if (c) openPop(k, c); }
      return;
    }
    const inPop = t.closest(".rv-pop");
    if (inPop) {
      const sp = pop.spec, key = t.closest("[data-c]"), done = t.closest("[data-done]"), pb = t.closest("[data-pbtn]"), mb = t.closest("[data-menu]"), dr = t.closest("[data-direct]");
      if (key) {
        const e = sp.eds[+key.parentElement.dataset.keys], c = key.dataset.c;
        if (c === "⌫") e.str = e.fresh ? "0" : e.str.slice(0, -1) || "0";
        else if (c === ".") e.str = e.fresh ? "0." : e.str.includes(".") ? e.str : e.str + ".";
        else e.str = e.fresh || e.str === "0" ? c : (e.str.replace(".", "").length < 6 ? e.str + c : e.str);
        e.fresh = false; e.set(parseFloat(e.str) || 0); commit();
      } else if (dr) {
        const e = sp.eds[+dr.dataset.direct], mx = e.direct.max || 1e9;
        pop.spec = { title: sp.title, eds: [{ t: "num", unit: e.direct.unit, get: e.get, set: (v) => { if (v > 0 && v <= mx) e.set(v); } }], btns: [] };
        drawPop();
      } else if (pb) { sp.btns[+pb.dataset.pbtn].fn(); commit(); if (pop) drawPop(); }
      else if (mb) { const keep = sp.menu[+mb.dataset.menu].fn(mb); if (!keep) render(); }
      else if (done) closePop();
      return;
    }
    const b = t.closest("button"); if (!b) return;
    const d = b.dataset;
    if (d.k) return openPop(d.k, b);
    if (d.new) {
      if (d.new !== "beam") return STR.toast(`${b.querySelector("b").textContent} 검토는 준비 중입니다`);
      step = 1; return addBeam(null);
    }
    if (d.open) { P.cur = d.open; save(); view = "work"; return render(); }
    if (d.step) { step = +d.step; closePop(true); $("#panel").scrollTop = 0; return refresh(); }
    if (d.form) { if (!canEdit()) return; snap(); setForm(cur(), +d.form); return commit(); }
    if (d.pic) return openPop(`pic:${d.pic}`, b);
    if (d.act === "add") return askAdd();
    if (d.act === "pdf") return savePdf();
    if (d.act === "det") { detOpen = !detOpen; return refresh(); }
  });
  $("#btnList").addEventListener("click", () => { view = "home"; render(); });
  $("#btnMenu").addEventListener("click", openMenu);
  $("#btnUndo").addEventListener("click", () => {
    if (!undo.length) return STR.toast("되돌릴 것이 없습니다");
    let s = undo.pop(); if (s === JSON.stringify(P) && undo.length) s = undo.pop();
    P = JSON.parse(s); save(); if (!cur()) view = "home"; render(); STR.toast("되돌렸습니다");
  });
  // 안드로이드 뒤로 버튼: 입력창 닫기 → 결과에서 하중으로 → 부재 목록 → 홈
  STR.onBack(() => {
    if (closePop()) return true;
    if (view === "work" && step === 4) { step = 3; refresh(); return true; }
    if (view === "work") { view = "home"; render(); return true; }
    return false;
  });
  let rz = 0;
  window.addEventListener("resize", () => { clearTimeout(rz); rz = setTimeout(() => { if (pop && pop.key !== "name") closePop(); }, 150); });

  const u = STR.user();
  $("#who").textContent = u ? `${u.name} · ${STR.planText()}` : "";
  if (STR.standalone) document.body.insertAdjacentHTML("beforeend", '<div class="m-dev">개발 모드 (브라우저)</div>');
  if (cur()) view = "work";
  render();
})();
