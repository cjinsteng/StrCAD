// StrCAD 모듈 — 기준확인 (code)
// 앱 기능은 STR (../_shared/host.js). 데이터 CD (js/data.js) · 저장 CDB (js/db.js) · PDF CPDF (js/pdf.js) · 표 CTAB (js/tables.js)
// 화면(view) 하나 = 함수 하나:  V.home · V.cat · V.code · V.legacy · V.law · V.eval · V.tables · V.favs · V.lib · V.doc · V.search
// 화면 이동: go("code", "KDS 14 20 52") — 뒤로는 stack 에서 꺼냄 (STR.onBack · 맨 위 ‹)
"use strict";
(function () {
  const $ = (s, el = document) => el.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const view = $("#view"), sheet = $("#sheet");
  const KV = CDB.KV;
  const S = { docs: [], stack: [], cur: null, sel: null, cmp: null, pdf: null };   // sel = 연혁 띠에서 고른 판 번호, cmp = 비교 시작 판
  const ymd = (d) => d.slice(0, 7).replace("-", ".");
  const catName = (k) => (CD.CATS.find((c) => c.key === k) || {}).name || "";

  // ── 머리줄 · 옆 메뉴 · 아래 탭 ─────────────────────
  const u = STR.user();
  $("#who").textContent = u ? `${u.name} · ${STR.planText()}` : "";
  if (STR.standalone) document.body.insertAdjacentHTML("beforeend", '<div class="m-dev">개발 모드 (브라우저)</div>');
  const NAV = [["home", "", "찾기", "허가일 · 검색"], ...CD.CATS.map((c) => ["cat", c.key, c.name, c.sub]), ["tables", "", "자주 쓰는 표", "피복 · φ · 하중조합 · 정착길이"], ["marks", "", "책갈피 · 메모", "형광펜 · 메모 모아 보기"], ["favs", "", "자주 보는 기준", "★ 표시 · 최근 본 기준"], ["lib", "", "내 기기 기준", "받기 · PDF 가져오기"]];
  $("#side").innerHTML = NAV.map(([v, a, n, s]) => `<button class="c-nav" data-go="${v}${a ? ":" + a : ""}" data-k="${a || v}"><i class="c-dot c-${a || "etc"}"></i><span><b>${n}</b>${s ? `<small>${s}</small>` : ""}</span></button>`).join("");
  const TABS = [["home", "", "찾기"], ["cat", "kds", "설계기준"], ["cat", "kcs", "시방서"], ["cat", "law", "법령"], ["cat", "eval", "내진평가"], ["tables", "", "표 · 계산"]];
  $("#tabs").innerHTML = TABS.map(([v, a, n]) => `<button class="c-tab" data-go="${v}${a ? ":" + a : ""}" data-k="${a || v}"><i class="c-dot c-${a || "etc"}"></i>${n}</button>`).join("");

  // ── 이동 ───────────────────────────────────
  function go(name, arg, opt = {}) {
    if (S.cur && !opt.back && !opt.replace) S.stack.push(S.cur);
    S.cur = { name, arg, extra: opt.extra };
    if (!opt.back) window.scrollTo(0, 0);
    render();
  }
  function back() {
    if (!sheet.hidden) { closeSheet(); return true; }
    if (!S.stack.length) return false;
    const p = S.stack.pop(); S.cur = null; go(p.name, p.arg, { back: true, extra: p.extra }); return true;
  }
  STR.onBack(back);
  $("#up").onclick = back;
  function render() {
    const { name, arg } = S.cur;
    const k = name === "cat" ? arg : name === "code" ? CD.catOf(arg) : name;
    document.querySelectorAll(".c-nav,.c-tab").forEach((b) => b.classList.toggle("on", b.dataset.k === k || (name === "home" && b.dataset.k === "home")));
    $("#up").hidden = !S.stack.length;
    if (S.pdf && name !== "doc") { S.pdf.destroy(); S.pdf = null; }
    CMARK.detach(); (S.obs || []).forEach((o) => o.disconnect()); S.obs = [];
    (V[name] || V.home)(arg, S.cur.extra);
  }
  document.addEventListener("click", (e) => {
    const g = e.target.closest("[data-go]"); if (!g) return;
    e.preventDefault();
    const [n, ...rest] = g.dataset.go.split(":"); const a = rest.join(":");
    if (n === "search" && !a && S.cur && S.cur.name === "search") return $("#q") && $("#q").focus();
    if (g.closest(".c-side,.c-tabs")) { S.stack = []; S.cur = null; }   // 메뉴에서 누르면 새로 시작
    go(n, a, { extra: g.dataset.extra });
  });

  // ── 공통 조각 ──────────────────────────────
  const isFav = (id) => KV.fav.includes(id);
  function star(id) { return `<button class="c-star${isFav(id) ? " on" : ""}" data-fav="${esc(id)}" aria-label="자주 보는 기준">${isFav(id) ? "★" : "☆"}</button>`; }
  function codeRow(r, extra = "") {
    const has = S.docs.some((d) => d.code === r.id);
    return `<button class="c-item" data-go="code:${esc(r.id)}"><i class="c-bar c-${CD.catOf(r.id)}"></i><span class="c-id">${esc(r.id)}</span><span class="c-nm">${esc(r.n)}${extra}</span>${has ? '<span class="c-badge ok">받음</span>' : ""}<span class="c-v">${esc(r.v)}</span><span class="c-rstar${isFav(r.id) ? " on" : ""}" data-fav="${esc(r.id)}" role="button" aria-label="자주 보는 기준">${isFav(r.id) ? "★" : "☆"}</span></button>`;
  }
  function recent(id) { KV.recent = [id, ...KV.recent.filter((x) => x !== id)].slice(0, 20); CDB.save("recent"); }
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-fav]"); if (!b) return;
    e.stopPropagation(); e.preventDefault();
    const id = b.dataset.fav;
    KV.fav = isFav(id) ? KV.fav.filter((x) => x !== id) : [id, ...KV.fav]; CDB.save("fav");
    b.classList.toggle("on", isFav(id)); b.textContent = isFav(id) ? "★" : "☆";
    STR.toast(isFav(id) ? "자주 보는 기준에 넣었습니다" : "자주 보는 기준에서 뺐습니다");
    view.querySelectorAll(`[data-fav="${CSS.escape(id)}"]`).forEach((x) => { x.classList.toggle("on", isFav(id)); x.textContent = isFav(id) ? "★" : "☆"; });
  }, true);
  function setTitle(t) { $("#title").textContent = t; }
  function openSheet(html) { sheet.innerHTML = `<div class="c-sheet-in">${html}</div>`; sheet.hidden = false; }
  function closeSheet() { sheet.hidden = true; sheet.innerHTML = ""; }
  sheet.addEventListener("click", (e) => { if (e.target === sheet || e.target.closest("[data-close]")) closeSheet(); });

  // ── 허가일 ─────────────────────────────────
  function permitCard() {
    const d = KV.permit;
    let body = "";
    if (d) {
      const res = CD.lookup(d);
      body = res.filter((F) => F.groups.length).map((F) => `
        <div class="c-pf"><div class="c-pf-h"><i class="c-dot c-${F.fam.cat}"></i>${esc(F.fam.name)}</div>
        ${F.groups.slice(0, 3).map((G) => `<button class="c-pg" data-go="code:${esc(G.codes[0])}"><b>${esc(G.name)}</b>
          <small>${ymd(G.date)} 제·개정 · ${G.codes.length}개 기준${G.next ? ` · 다음 개정 ${ymd(G.next[0])}` : " · 지금도 현행"}</small></button>`).join("")}
        ${F.none.length ? `<small class="m-muted">그때 없던 기준 ${F.none.length}개</small>` : ""}</div>`).join("");
      body = `<div class="c-pgrid">${body}</div><p class="m-muted">날짜는 제·개정(고시)일 기준입니다. 시행일 · 경과규정(적용 유예)은 원문에서 확인하세요.</p>`;
    }
    return `<section class="m-card c-permit"><div class="c-permit-h"><b>허가일로 그때 기준 찾기</b><span class="m-muted">날짜 하나로 그때 시행 중이던 판을 한 번에</span></div>
      <div class="c-permit-in"><input type="date" id="permit" class="m-input" value="${esc(d)}" min="1960-01-01" max="2100-12-31">
      ${[1999, 2005, 2009, 2012, 2016, 2019].map((y) => `<button class="c-chip" data-permit="${y}-06-30">${y}</button>`).join("")}
      ${d ? '<button class="c-chip" data-permit="">지우기</button>' : ""}</div>${body}</section>`;
  }
  function setPermit(v) { KV.permit = v || ""; CDB.save("permit"); render(); }
  document.addEventListener("change", (e) => { if (e.target.id === "permit") setPermit(e.target.value); });
  document.addEventListener("click", (e) => { const b = e.target.closest("[data-permit]"); if (b) setPermit(b.dataset.permit); });
  // 조사 파일 meta 에 허가일이 있으면 (키 이름은 REQUESTS.md 참고) 자동으로
  function permitFromSurvey() {
    try {
      if (!STR.survey()) return;
      const rows = STR.query("SELECT key, value FROM meta WHERE key IN ('permit_date','허가일','start_date','착공일')") || [];
      const r = rows.find((x) => /^\d{4}-\d{2}-\d{2}/.test(x.value || ""));
      if (r && !KV.permit) { KV.permit = r.value.slice(0, 10); CDB.save("permit"); STR.toast(`조사 파일의 ${r.key}(${KV.permit})로 그때 기준을 찾았습니다`); }
    } catch (e) { console.warn(e); }
  }

  // ── 화면들 ─────────────────────────────────
  const V = {};

  V.home = function () {
    setTitle("기준확인");
    const rec = KV.recent.map((id) => CD.D.byId[id]).filter(Boolean).slice(0, 6);
    view.innerHTML = `
      <button class="c-searchbar" data-go="search"><span>⌕</span> 기준 이름 · 번호 · 단어로 찾기 <small>(모든 판 · 받은 원문까지)</small></button>
      ${permitCard()}
      <div class="c-home-grid">
        ${CD.CATS.map((c) => `<button class="c-catcard c-${c.key}" data-go="cat:${c.key}"><b>${c.name}</b><small>${c.sub}</small></button>`).join("")}
      </div>
      <div class="c-home-grid c-small">
        <button class="c-catcard" data-go="tables"><b>자주 쓰는 표</b><small>피복 · φ · 하중조합 · 정착길이 계산</small></button>
        <button class="c-catcard" data-go="marks"><b>책갈피 · 메모 ${CMARK.list().length || ""}</b><small>🔖 책갈피 · 형광펜 · 메모 모아 보기</small></button>
        <button class="c-catcard" data-go="favs"><b>자주 보는 기준 ${KV.fav.length || ""}</b><small>★ 표시한 기준 · 최근 본 기준</small></button>
        <button class="c-catcard" data-go="lib"><b>내 기기 기준 ${S.docs.length || ""}</b><small>기준 받기 · 받아 둔 PDF 가져오기</small></button>
      </div>
      ${CMARK.list().length ? `<section class="m-card"><div class="c-h3row"><h3 class="c-h3">최근 책갈피 · 메모</h3><span class="sp"></span><button class="c-chip" data-go="marks">모두 보기</button></div>${CMARK.list().slice(0, 4).map((m) => `<button class="c-item" data-go="doc:${esc(m.doc)}" data-extra="${m.at}"><i class="c-mkk ${m.kind} ${m.color || "y"}">${m.kind === "bm" ? "🔖" : m.kind === "memo" ? "✎" : ""}</i><span class="c-nm"><b>${esc(m.title)} · ${esc(m.label)}</b>${m.note ? `<small class="c-mn">${esc(m.note.slice(0, 80))}</small>` : m.quote ? `<small class="c-mq">“${esc(m.quote.slice(0, 80))}”</small>` : ""}</span></button>`).join("")}</section>` : ""}
      ${rec.length ? `<section class="m-card"><h3 class="c-h3">최근 본 기준</h3>${rec.map((r) => codeRow(r)).join("")}</section>` : ""}
      <p class="m-muted c-foot">목록 · 연혁: 공공데이터포털 국가건설기준센터 자료 (${esc(CD.D.meta ? CD.D.meta.built : "")} 정리). 원문은 각자 받아 기기에 저장합니다.</p>`;
  };

  V.cat = async function (key, sub) {
    setTitle(catName(key));
    if (key === "law") return V.law();
    if (key === "eval") return V.eval();
    const t = key === "kcs" ? (sub || S.kcsType || "KCS") : "KDS";
    if (key === "kcs") { S.kcsType = t; S.cur.extra = t; await CD.loadHist(t); }
    const items = CD.D.cat.filter((r) => r.t === t);
    // 묶음: 분류 경로 첫 단계 (KDS: 구조 설계기준 · 건축 구조기준 … / 시방서: 건축공사 · 구조재료공사 …)
    const groups = new Map();
    for (const r of items) { const g = r.old ? "옛 번호 (지금 목록에 없음)" : (r.g[0] || "기타"); if (!groups.has(g)) groups.set(g, []); groups.get(g).push(r); }
    // 묶음 이름: "KDS 14 00 00 (구조 설계기준)" — 그 묶음 기준 번호 앞 두 자리(가장 많은 것)
    const pre = (rs) => { const c = {}; for (const r of rs) { const p = (r.id.split(" ")[1] || ""); c[p] = (c[p] || 0) + 1; } return Object.entries(c).sort((a, b) => b[1] - a[1])[0][0]; };
    const gs = [...groups].map(([g, rs]) => [g, rs, pre(rs)]).sort((x, y) => (x[0].startsWith("옛 번호") ? 1 : 0) - (y[0].startsWith("옛 번호") ? 1 : 0) || x[2].localeCompare(y[2]) || x[0].localeCompare(y[0], "ko"));
    const favs = KV.fav.map((x) => CD.D.byId[x]).filter((r) => r && r.t === t);
    const legKind = key === "kcs" ? "표준시방서" : "설계기준";
    const leg = t === "KCS" || t === "KDS" ? CD.D.legacy.filter((l) => l.k === legKind).sort((a, b) => a.n.localeCompare(b.n, "ko") || a.y - b.y) : [];
    const T = CD.TYPES.find((x) => x.t === t);
    const sub2 = (g, rs) => { const m = new Map(); for (const r of rs) { const k = r.g[1] || ""; if (!m.has(k)) m.set(k, []); m.get(k).push(r); } return m.size > 1 ? [...m].map(([k, xs]) => `${k ? `<div class="c-sub">${esc(k)}</div>` : ""}${xs.map((r) => codeRow(r)).join("")}`).join("") : rs.map((r) => codeRow(r)).join(""); };
    view.innerHTML = `<div class="c-cat-h c-${key}"><b>${key === "kcs" ? esc(T ? T.org : t) : "설계기준 (KDS)"}</b><span>${items.length}개 · ${esc(CD.CATS.find((c) => c.key === key).sub)}</span></div>
      ${key === "kcs" ? `<div class="c-chips c-types">${CD.TYPES.map((x) => `<button class="c-chip${x.t === t ? " on" : ""}" data-go="cat:kcs" data-extra="${x.t}">${esc(x.name)} <small>${CD.D.cat.filter((r) => r.t === x.t && !r.old).length}</small></button>`).join("")}</div>` : ""}
      <div class="c-filter"><input class="m-input" id="flt" placeholder="이 분류에서 거르기 (예: 정착, 20 52, 콘크리트)"></div>
      <div id="list"><details class="m-card c-grp c-favgrp" open><summary class="c-h3">★ 자주 보는 기준 <small>${favs.length}</small></summary>${favs.map((r) => codeRow(r)).join("") || '<p class="m-muted">아래 목록의 ☆ 를 누르면 여기에 모입니다.</p>'}</details>
      ${gs.map(([g, rs, pp]) => `<details class="m-card c-grp"><summary class="c-h3">${g.startsWith("옛 번호") ? esc(g) : `<span class="c-gid">${esc(t)} ${esc(pp)} 00 00</span> ${esc(g)}`} <small>${rs.length}</small></summary>${sub2(g, rs)}</details>`).join("")}
      ${leg.length ? `<details class="m-card c-grp"><summary class="c-h3">코드화 이전 과거 기준 <small>${leg.length} · 목차만</small></summary>
      ${leg.map((l) => `<button class="c-item" data-go="legacy:${esc(l.id)}"><i class="c-bar c-${key}"></i><span class="c-id">${l.y}</span><span class="c-nm">${esc(l.n)}</span>${l.toc ? "" : '<span class="c-badge">목차 없음</span>'}</button>`).join("")}</details>` : ""}</div>`;
    $("#flt").addEventListener("input", (e) => {
      const q = e.target.value.replace(/\s/g, "").toLowerCase();
      view.querySelectorAll("#list .c-item").forEach((b) => { b.hidden = q && !b.textContent.replace(/\s/g, "").toLowerCase().includes(q); });
      view.querySelectorAll("#list .c-grp").forEach((s) => { s.hidden = q && !s.querySelector(".c-item:not([hidden])"); if (q) s.open = true; });
    });
  };

  V.code = async function (id) {
    await CD.loadHist(CD.typeOf(id));
    const r = CD.D.byId[id] || { id, n: "", v: "", g: [] };
    setTitle(id); recent(id);
    const eds = CD.eds(id), last = eds.length - 1;
    const pa = KV.permit ? CD.editionAt(id, KV.permit) : null;
    if (S.sel == null || S.sel > last || S.selFor !== id) { S.sel = pa && pa.idx >= 0 ? pa.idx : last; S.cmp = null; S.selFor = id; }
    const docs = S.docs.filter((d) => d.code === id && d.kind !== "api"), vers = apiDocs(id), api = vers[0];
    const origFor = (row) => S.docs.filter((d) => d.code === id && String(d.ver) === verOf(row));   // 그 판 원문 (API · PDF)
    const newer = api && r.v && api.ver && api.ver < r.v;
    const sel = eds[S.sel];
    let cmpHtml = "";
    if (S.cmp != null && S.cmp !== S.sel) {
      const [a, b] = [Math.min(S.cmp, S.sel), Math.max(S.cmp, S.sel)];
      cmpHtml = `<section class="m-card c-cmp"><h3 class="c-h3">비교: ${esc(CD.edName(eds[a]))} → ${esc(CD.edName(eds[b]))}</h3>
        <p class="m-muted">그 사이 바뀐 때 ${b - a}번. 문장 단위 비교는 두 판 원문을 받아 두면 됩니다.</p>
        ${eds.slice(a + 1, b + 1).map((e) => `<div class="c-chg"><b>${ymd(e[0])} ${esc(e[2])}</b> <span>${esc(CD.edName(e))}</span><div>${esc(e[3]).replace(/\n/g, "<br>")}</div></div>`).join("")}</section>`;
    }
    const leg = sel ? CD.legacyFor(sel) : null;
    view.innerHTML = `
      <section class="m-card c-head c-${CD.catOf(id)}"><div class="c-head-t"><span class="c-id">${esc(id)}</span>${star(id)}</div>
        <h2>${esc(r.n)}</h2><div class="m-muted">${esc((r.g || []).join(" › "))}${r.v ? ` · 현행 ${esc(r.v)}년판 (수정 ${esc(r.u)})` : ""}</div></section>
      <section class="m-card"><div class="c-h3row"><h3 class="c-h3">연혁 ${eds.length}판</h3><span class="sp"></span>
        <button class="c-chip${S.cmp != null ? " on" : ""}" id="cmpBtn">${S.cmp != null ? "비교 끄기" : "두 판 비교"}</button></div>
        ${S.cmp != null && S.cmp === S.sel ? '<p class="c-hint">비교할 다른 판을 누르세요</p>' : ""}
        <div class="c-line" id="line">${eds.map((e, i) => `<button class="c-node${i === last ? " cur" : ""}${pa && i === pa.idx ? " permit" : ""}${i === S.sel ? " sel" : ""}${i === S.cmp ? " cmp" : ""}" data-ed="${i}">
          <i></i><b>${e[0].slice(0, 4)}</b><small>${e[0].slice(5, 7)}월 ${e[2]}</small>${origFor(e).length ? '<em class="c-has">원문</em>' : ""}</button>`).join("") || '<p class="m-muted">연혁 자료가 없습니다.</p>'}</div>
        <div class="c-legend"><span><i class="c-lg cur"></i>현행</span>${pa ? `<span><i class="c-lg permit"></i>허가일 ${esc(KV.permit)} 당시</span>` : ""}<span><i class="c-lg sel"></i>보는 판</span></div>
        ${sel ? `<div class="c-ed"><div><b>${esc(CD.edName(sel))}</b> <span class="c-badge">${esc(sel[2])}</span> <span class="m-muted">${esc(sel[0])} · ${esc(sel[4])}</span></div>
          <div class="c-ed-body">${esc(sel[3]).replace(/\n/g, "<br>") || "주요 내용 없음"}</div>
          <div class="c-btns">${origFor(sel).map((d) => `<button class="m-btn ok" data-go="doc:${esc(d.id)}">${esc(verOf(sel))}년판 원문 보기${d.kind === "api" ? "" : " (PDF)"}</button>`).join("")
            || (S.sel === last && !api ? `<button class="m-btn ok" data-api="${esc(id)}">이 판 원문 받기</button>` : `<button class="m-btn" data-import="${esc(id)}" data-ver="${esc(verOf(sel))}">${esc(verOf(sel))}년판 원문 PDF 넣기</button>`)}
          ${codified(sel) ? `<button class="m-btn" data-site="${esc(siteFor(id, sel))}">사이트에서 이 판 보기 ↗</button>` : ""}
          ${leg ? `<button class="m-btn" data-go="legacy:${esc(leg.id)}">그때 기준 목차 보기 — ${esc(leg.n)}</button>` : ""}</div></div>` : ""}
      </section>
      ${cmpHtml}
      <section class="m-card c-orig"><h3 class="c-h3">원문</h3>
        ${vers.slice(1).map((v) => `<button class="c-item" data-go="doc:${esc(v.id)}"><i class="c-bar c-${CD.catOf(id)}"></i><span class="c-nm">예전 판 원문 — ${esc(v.ver)}년판 <small class="m-muted">${esc(v.fetched)} 받음</small></span></button>`).join("")}
        ${api ? `<button class="c-item c-apibtn" data-go="doc:${esc(api.id)}"><i class="c-bar c-${CD.catOf(id)}"></i><span class="c-nm"><b>원문 보기 — ${esc(api.name)}</b><small class="m-muted">${esc(api.ver)}년판 · 조항 ${api.n}개 · ${esc(api.fetched)} 받음 (기기에 저장, 인터넷 없이 열림)</small></span>${newer ? '<span class="c-badge warn">새 개정판 있음</span>' : '<span class="c-badge ok">받음</span>'}</button>`
          : `<div class="c-getorig"><button class="m-btn ok" data-api="${esc(id)}">원문 받기 (국가건설기준센터)</button><span class="m-muted">조항별 본문을 받아 기기에 저장합니다. 한 번 받으면 인터넷 없이 봅니다.</span></div>`}
        <div class="c-btns">${api ? `<button class="m-btn" data-api="${esc(id)}">원문 다시 받기</button>` : ""}<button class="m-btn" data-site="${esc(siteFor(id))}">사이트에서 원문 보기 ↗</button></div>
        ${docs.length ? '<h3 class="c-h3" style="margin-top:12px">가져온 PDF</h3>' : ""}
        ${docs.map((d) => `<button class="c-item" data-go="doc:${d.id}"><i class="c-bar c-${CD.catOf(id)}"></i><span class="c-nm">${esc(d.name)} <small class="m-muted">${d.ver ? d.ver + "년판 · " : ""}${d.n}쪽 · 조항 ${d.clauses.length}개</small></span>${r.v && d.ver && d.ver < r.v ? '<span class="c-badge warn">새 개정판 있음</span>' : ""}</button>`).join("")}
        <div class="c-btns"><button class="m-btn" data-import="${esc(id)}">PDF 가져오기 (쪽 그림으로 보기)</button></div></section>
      <section class="m-card"><h3 class="c-h3">내 메모</h3><textarea class="m-input c-memo" id="memo" placeholder="이 기준에 대한 메모 (기기에만 저장)">${esc(KV.memo[id] || "")}</textarea></section>`;
    view.querySelectorAll("[data-ed]").forEach((b) => b.onclick = () => { S.sel = +b.dataset.ed; V.code(id); });
    $("#cmpBtn").onclick = () => { S.cmp = S.cmp != null ? null : S.sel; V.code(id); };
    const ln = $("#line"), sn = ln.querySelector(".sel"); if (sn) ln.scrollLeft = sn.offsetLeft - ln.clientWidth / 2;
    let tm = null;
    $("#memo").addEventListener("input", (e) => {
      if (!STR.canWork()) { e.target.value = KV.memo[id] || ""; return STR.toast("뷰어 상태입니다"); }
      clearTimeout(tm); tm = setTimeout(() => { if (e.target.value) KV.memo[id] = e.target.value; else delete KV.memo[id]; CDB.save("memo"); }, 400);
    });
  };

  V.legacy = function (lid, line) {
    const l = CD.D.legacy.find((x) => x.id === lid); if (!l) return V.home();
    setTitle(`${l.n}`);
    const toc = l.toc ? l.toc.split("\n") : [];
    view.innerHTML = `<section class="m-card c-head c-${l.k === "설계기준" ? "kds" : "kcs"}"><div class="c-head-t"><span class="c-id">${l.y} · ${esc(l.k)}</span></div><h2>${esc(l.n)}</h2>
      <div class="m-muted">${esc(l.org)} · 코드화 이전 기준 — 자료에는 목차만 있습니다. 원문 PDF 가 있으면 [내 기기 기준 › PDF 가져오기].</div></section>
      <section class="m-card"><div class="c-filter"><input class="m-input" id="flt" placeholder="목차에서 거르기" value="${esc(line || "")}"></div>
      <div class="c-toc" id="toc">${toc.map((t) => `<div style="padding-left:${Math.min(6, (t.match(/^\s*/)[0].length)) * 6}px">${esc(t.trim())}</div>`).join("") || '<p class="m-muted">목차 자료가 없습니다.</p>'}</div></section>`;
    const f = () => { const q = $("#flt").value.replace(/\s/g, ""); view.querySelectorAll("#toc div").forEach((d) => { d.hidden = q && !d.textContent.replace(/\s/g, "").includes(q); }); };
    $("#flt").oninput = f; if (line) f();
  };

  V.law = function () {
    setTitle("건축법령");
    view.innerHTML = `<div class="c-cat-h c-law"><b>건축법령</b><span>법 · 시행령 · 규칙 (연혁 법령)</span></div>
      <section class="m-card c-note"><b>법령 본문 · 시행일별 연혁은 준비 중입니다.</b><br>국가법령정보 공동활용(연혁법령) 자료를 받으면 허가일로 그때 조문까지 찾게 됩니다. 지금은 국가법령정보센터 원문으로 연결합니다 (인터넷 필요).</section>
      <section class="m-card">${CD.LAWS.map((x) => `<a class="c-item" href="https://www.law.go.kr/법령/${encodeURIComponent(x.n.replace(/ · /g, "ㆍ").replace(/\s/g, ""))}" target="_blank" rel="noopener"><i class="c-bar c-law"></i><span class="c-nm"><b>${esc(x.n)}</b><small class="m-muted">${esc(x.what)}</small></span><span class="c-v">원문 ›</span></a>`).join("")}</section>
      <section class="m-card"><h3 class="c-h3">받아 둔 법령 PDF</h3>${docList((d) => d.cat === "law")}
        <div class="c-btns"><button class="m-btn ok" data-import="" data-cat="law">법령 PDF 가져오기</button></div></section>`;
  };

  V.eval = function () {
    setTitle("내진성능평가");
    const codes = CD.EVAL_CODES.map((id) => CD.D.byId[id]).filter(Boolean);
    view.innerHTML = `<div class="c-cat-h c-eval"><b>내진성능평가기준</b><span>기존 건축물 · 학교시설 평가 · 보강</span></div>
      <section class="m-card"><h3 class="c-h3">평가 지침 · 매뉴얼 <small>앱 안에 들어 있음 · 인터넷 없이</small></h3>
      ${CD.D.evalIdx.map((x) => `<button class="c-item" data-go="doc:ev:${esc(x.id)}"><i class="c-bar c-eval"></i><span class="c-nm"><b>${esc(x.name)}</b><small class="m-muted">${esc([x.org, x.note].filter(Boolean).join(" · "))} · ${x.n}쪽 · 목차 ${x.cl}개</small></span><span class="c-v">${esc(x.year)}</span></button>`).join("")}
      ${CD.EVAL_DOCS.map((x) => `<div class="c-item c-off"><i class="c-bar c-eval"></i><span class="c-nm"><b>${esc(x.n)}</b><small class="m-muted">${esc(x.org)} — ${esc(x.note)}</small></span><span class="c-badge">자료 없음</span></div>`).join("")}
      ${docList((d) => d.cat === "eval")}
      <div class="c-btns"><button class="m-btn" data-import="" data-cat="eval">다른 평가 자료 PDF 가져오기</button></div>
      <p class="m-muted">앱 안 자료는 글만 들어 있습니다 (그림 · 표 모양은 원본 PDF 를 가져오면 쪽 그림으로 봅니다).</p></section>
      <section class="m-card"><h3 class="c-h3">관련 설계기준</h3>${codes.map((r) => codeRow(r)).join("")}</section>`;
  };

  V.tables = function (key) {
    setTitle("자주 쓰는 표");
    view.innerHTML = `<div class="c-chips c-jump">${CTAB.T.map((t) => `<a class="c-chip" href="#tab-${t.key}">${t.title.split(" (")[0].split(" —")[0]}</a>`).join("")}</div>
      <div class="c-tables">${CTAB.T.map((t) => CTAB.card(t)).join("")}</div>`;
    view.onclick = (e) => CTAB.onClick(e, () => { const el = $("#tab-ld"); el.outerHTML = CTAB.card(CTAB.T.find((t) => t.key === "ld")); });
    if (key) { const el = $("#tab-" + key); if (el) el.scrollIntoView(); }
  };

  V.favs = function () {
    setTitle("자주 보는 기준 · 최근");
    const f = KV.fav.map((id) => CD.D.byId[id]).filter(Boolean), r = KV.recent.map((id) => CD.D.byId[id]).filter(Boolean);
    const memos = Object.keys(KV.memo).map((id) => CD.D.byId[id]).filter(Boolean);
    view.innerHTML = `<section class="m-card"><h3 class="c-h3">★ 자주 보는 기준</h3>${f.map((x) => codeRow(x)).join("") || '<p class="m-muted">기준 화면의 ☆ 를 누르면 여기에 모입니다.</p>'}</section>
      <section class="m-card"><h3 class="c-h3">메모 있는 기준</h3>${memos.map((x) => codeRow(x, `<small class="m-muted c-memo1">${esc(KV.memo[x.id].slice(0, 60))}</small>`)).join("") || '<p class="m-muted">없음</p>'}</section>
      <section class="m-card"><h3 class="c-h3">최근 본 기준</h3>${r.map((x) => codeRow(x)).join("") || '<p class="m-muted">없음</p>'}</section>`;
  };

  function docList(filter) {
    const ds = S.docs.filter(filter);
    return ds.map((d) => `<div class="c-docrow"><button class="c-item" data-go="doc:${esc(d.id)}"><i class="c-bar c-${d.cat || CD.catOf(d.code || "KDS")}"></i><span class="c-id">${esc(d.code || "—")}</span><span class="c-nm">${esc(d.name)} <small class="m-muted">${d.kind === "api" ? "원문 (API) · " : "PDF · "}${d.ver ? d.ver + "년판 · " : ""}${d.n}${d.kind === "api" ? "조항" : "쪽"} · ${(d.size / 1048576).toFixed(1)} MB · ${d.added || d.fetched}</small></span></button><button class="c-del" data-del="${d.id}">지우기</button></div>`).join("");
  }

  V.lib = async function () {
    setTitle("내 기기 기준");
    let est = "";
    try { const e = await navigator.storage.estimate(); est = `${(e.usage / 1048576).toFixed(1)} MB 사용 / 남은 곳 ${((e.quota - e.usage) / 1073741824).toFixed(1)} GB`; } catch (e) { est = ""; }
    const used = S.docs.reduce((a, d) => a + d.size, 0);
    const want = CD.D.cat.filter((r) => !r.old && (r.id.startsWith("KDS 41") || r.id.startsWith("KDS 14 20") || r.id.startsWith("KDS 14 3") || r.id.startsWith("KDS 17") || r.id.startsWith("KCS 14 20 1")));
    const via = typeof STR.kcsc === "function";
    const upd = KV.apiList ? Object.keys(KV.apiList.items).length : 0;
    const newCnt = S.docs.filter((d) => d.kind === "api" && KV.apiList && KV.apiList.items[d.code] && KV.apiList.items[d.code].v > d.ver).length;
    view.innerHTML = `<section class="m-card c-keycard"><h3 class="c-h3">국가건설기준센터 연결</h3>
      ${via ? '<p>앱 서버를 거쳐 받습니다 (인증키 입력 필요 없음).</p>' : `<p class="m-muted">인증키는 이 기기에만 저장되고 저장소 · 서버로 보내지 않습니다. (앱 업데이트 뒤에는 서버를 거쳐 받아 입력이 필요 없어집니다.)</p>
      <div class="c-keyrow"><input class="m-input" id="kkey" type="password" autocomplete="off" placeholder="인증키 (OpenAPI)" value="${esc(KV.kcscKey || "")}"><button class="m-btn" id="kshow">보기</button><button class="m-btn ok" id="ksave">저장</button></div>`}
      <div class="c-btns"><button class="m-btn" id="klist">기준 목록 새로 받기 (새 개정판 확인)</button></div>
      <p class="m-muted">${KV.apiList ? `목록 ${upd}개 · ${esc(KV.apiList.at)} 받음${newCnt ? ` · <b>받아 둔 원문 중 ${newCnt}개에 새 개정판</b>` : ""}` : "목록은 앱 안 자료(공공데이터, " + esc(CD.D.meta ? CD.D.meta.built : "") + ")를 씁니다."}</p></section>
      <section class="m-card"><h3 class="c-h3">받은 원문 ${S.docs.length}개 · ${(used / 1048576).toFixed(1)} MB</h3>
      <div class="c-bar-w"><i style="width:${Math.min(100, used / 1048576 / 5)}%"></i></div><p class="m-muted">${esc(est)}</p>
      ${docList(() => true) || '<p class="m-muted">아직 없음</p>'}
      <div class="c-btns"><button class="m-btn ok" data-import="">받아 둔 PDF 에서 가져오기</button></div>
      <p class="m-muted">원문은 이 기기에만 저장되고 서버로 보내지 않습니다. 인터넷이 없어도 열립니다.</p></section>
      <section class="m-card"><h3 class="c-h3">원문 받기 — 건축 구조 주요 기준 ${want.length}개</h3>
      <div class="c-btns"><button class="m-btn ok" id="getall">아직 안 받은 것 모두 받기</button></div>
      ${want.map((r) => { const d = S.docs.find((x) => x.id === "api:" + r.id); const st = !d ? `<button class="c-chip" data-api="${esc(r.id)}">받기</button>` : d.ver && r.v && d.ver < r.v ? `<button class="c-chip warn" data-api="${esc(r.id)}">새 개정판 받기</button>` : '<span class="c-badge ok">받음 ✓</span>';
        return `<div class="c-dlrow"><button class="c-item" data-go="code:${esc(r.id)}"><i class="c-bar c-${CD.catOf(r.id)}"></i><span class="c-id">${esc(r.id)}</span><span class="c-nm">${esc(r.n)}</span><span class="c-v">${esc(r.v)}</span></button>${st}</div>`; }).join("")}</section>`;
    const kk = $("#kkey");
    if (kk) {
      $("#kshow").onclick = () => { kk.type = kk.type === "password" ? "text" : "password"; };
      $("#ksave").onclick = () => { KV.kcscKey = kk.value.trim(); CDB.save("kcscKey"); STR.toast(KV.kcscKey ? "인증키를 이 기기에 저장했습니다" : "인증키를 지웠습니다"); };
    }
    $("#klist").onclick = async () => {
      try { STR.toast("목록 받는 중…"); const items = await CKCSC.fetchList(); KV.apiList = { at: new Date().toISOString().slice(0, 10), items }; CDB.save("apiList"); STR.toast(`목록 ${Object.keys(items).length}개를 받았습니다`); V.lib(); }
      catch (e) { openSheet(`<h3>목록을 못 받았습니다</h3><p>${esc(e.message)}</p><button class="m-btn" data-close>닫기</button>`); }
    };
    $("#getall").onclick = async () => {
      const todo = want.filter((r) => !S.docs.some((d) => d.id === "api:" + r.id));
      if (!todo.length) return STR.toast("모두 받아 두었습니다");
      for (let i = 0; i < todo.length; i++) { STR.toast(`받는 중 ${i + 1} / ${todo.length} — ${todo[i].id}`); if (!(await getApi(todo[i].id, true))) break; }
      V.lib();
    };
  };

  // 사이트에서 원문 보기 (국가건설기준센터 화면). 코드화 뒤 판만 (날짜 = 제·개정일)
  const codified = (row) => /^[A-Z]{3,5}\s\d/.test(row[1] || "");
  function siteFor(id, row) { if (!row) { const e = CD.eds(id).filter(codified); row = e[e.length - 1]; } return CKCSC.siteUrl(id, row && codified(row) ? row[0] : ""); }
  function openUrl(u) { if (typeof STR.openUrl === "function") return STR.openUrl(u); const w = window.open(u, "_blank", "noopener"); if (!w) location.href = u; }
  document.addEventListener("click", (e) => { const b = e.target.closest("[data-site]"); if (!b) return; e.preventDefault(); e.stopPropagation(); openUrl(b.dataset.site); }, true);

  // 원문 받기 (API) → 기기 저장. 판(연도)이 다르면 예전 판은 그대로 두고 새 판을 더함 → 연혁 · 과거 이력에서 씀
  const apiDocs = (code) => S.docs.filter((d) => d.kind === "api" && d.code === code).sort((a, b) => String(b.ver).localeCompare(String(a.ver)));
  const verOf = (row) => { const m = (row[1] || "").match(/:\s*((?:19|20)\d\d)/); return m ? m[1] : row[0].slice(0, 4); };   // 연혁 한 줄 → 판 연도
  async function getApi(id, quiet) {
    if (!STR.canWork()) { STR.toast("뷰어 상태입니다"); return false; }
    try {
      if (!quiet) openSheet(`<h3>${esc(id)} 원문 받는 중</h3><p class="m-muted">국가건설기준센터에서 받고 있습니다…</p>`);
      const ds = await CKCSC.fetchCode(id);
      for (const d of ds) {
        for (const o of S.docs.filter((x) => x.kind === "api" && x.code === id && String(x.ver) === String(d.ver) && x.id !== d.id)) { await CDB.del("docs", o.id); }   // 같은 판 예전 저장은 바꿔치기
        await CDB.put("docs", d.id, d);
        S.docs = S.docs.filter((x) => !(x.kind === "api" && x.code === id && String(x.ver) === String(d.ver))).concat(d);
      }
      if (!quiet) { closeSheet(); STR.toast(`${id} 원문을 저장했습니다 (${ds.map((d) => d.ver + "년판").join(" · ")})`); }
      S.lastGot = ds[0];
      return true;
    } catch (e) {
      console.warn(e);
      openSheet(`<h3>원문을 못 받았습니다</h3><p>${esc(e.message)}</p><p class="m-muted">인터넷이 안 되면 kcsc.re.kr 에서 받은 PDF 를 [PDF 가져오기] 로 넣을 수도 있습니다.</p>
        <div class="c-btns">${/인증키/.test(e.message) ? '<button class="m-btn ok" data-go="lib" data-close>인증키 넣으러 가기</button>' : ""}<button class="m-btn" data-import="${esc(id)}">PDF 가져오기</button><button class="m-btn" data-close>닫기</button></div>`);
      return false;
    }
  }
  document.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-api]"); if (!b) return;
    e.preventDefault();
    if (await getApi(b.dataset.api)) { if (S.cur.name === "code" && S.lastGot) go("doc", S.lastGot.id); else render(); }
  });

  // ── PDF 가져오기 ───────────────────────────
  const pick = $("#pick"); let pickFor = { code: "", cat: "", ver: "", link: "" };
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-import]"); if (!b) return;
    e.preventDefault();
    if (!STR.canWork()) return STR.toast("뷰어 상태입니다");
    pickFor = { code: b.dataset.import || "", cat: b.dataset.cat || "", ver: b.dataset.ver || "", link: b.dataset.link || "" }; closeSheet(); pick.value = ""; pick.click();
  });
  pick.addEventListener("change", async () => {
    const f = pick.files[0]; if (!f) return;
    openSheet(`<h3>가져오는 중</h3><p id="prog">${esc(f.name)}</p>`);
    try {
      const { doc, buf } = await CPDF.importFile(f, (t) => { const p = $("#prog"); if (p) p.textContent = t; });
      if (!doc.code && pickFor.code) doc.code = pickFor.code;   // PDF 안에서 찾은 번호가 먼저
      doc.cat = pickFor.cat || (doc.code ? CD.catOf(doc.code) : "");
      if (pickFor.ver) doc.ver = pickFor.ver;
      if (pickFor.link) { doc.link = pickFor.link; doc.cat = "eval"; }   // 앱 안 자료의 원본 PDF
      confirmDoc(doc, buf);
    } catch (err) { console.error(err); openSheet(`<h3>못 읽었습니다</h3><p>${esc(err.message || err)}</p><button class="m-btn" data-close>닫기</button>`); }
  });
  function confirmDoc(doc, buf) {
    const opts = CD.D.cat.filter((r) => !r.old).map((r) => `<option value="${esc(r.id)}"${r.id === doc.code ? " selected" : ""}>${esc(r.id)} ${esc(r.n)}</option>`).join("");
    openSheet(`<h3>이 PDF 는 어떤 기준인가요?</h3><p class="m-muted">${esc(doc.name)} · ${doc.n}쪽 · 찾은 조항 ${doc.clauses.length}개</p>
      <label class="c-lab">분류<select class="m-input" id="dcat">${[["kds", "설계기준"], ["kcs", "시방서"], ["law", "건축법령"], ["eval", "내진성능평가"]].map(([k, n]) => `<option value="${k}"${(doc.cat || "kds") === k ? " selected" : ""}>${n}</option>`).join("")}</select></label>
      <label class="c-lab">기준 번호<select class="m-input" id="dcode"><option value="">(번호 없음 — 법령 · 평가요령 · 과거 기준)</option>${opts}</select></label>
      <label class="c-lab">판 연도<input class="m-input" id="dver" inputmode="numeric" value="${esc(doc.ver)}" placeholder="예: 2022"></label>
      <label class="c-lab">이름<input class="m-input" id="dname" value="${esc(doc.name)}"></label>
      <div class="c-btns"><button class="m-btn ok" id="dok">저장</button><button class="m-btn" data-close>그만두기</button></div>`);
    $("#dok").onclick = async () => {
      doc.code = $("#dcode").value; doc.ver = $("#dver").value.trim(); doc.name = $("#dname").value.trim() || doc.name; doc.cat = $("#dcat").value;
      try { await CDB.put("blobs", doc.id, buf); await CDB.put("docs", doc.id, doc); } catch (e) { return STR.toast("저장 공간이 모자랍니다"); }
      S.docs.push(doc); closeSheet(); STR.toast("기기에 저장했습니다"); go("doc", doc.id);
    };
  }
  document.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-del]"); if (!b) return;
    e.preventDefault();
    if (!b.classList.contains("sure")) { b.classList.add("sure"); b.textContent = "한 번 더"; setTimeout(() => { b.classList.remove("sure"); b.textContent = "지우기"; }, 2500); return; }
    const id = b.dataset.del; await CDB.del("docs", id); await CDB.del("blobs", id);
    S.docs = S.docs.filter((d) => d.id !== id); STR.toast("지웠습니다"); render();
  });

  // ── 원문 보기 ──────────────────────────────
  async function getDoc(id) {
    if (id.startsWith("ev:")) { try { return await CD.loadEval(id.slice(3)); } catch (e) { return null; } }
    return S.docs.find((x) => x.id === id) || null;
  }
  // 쪽을 이어서 스크롤: PDF 가 있으면 보이는 쪽만 그림으로 그리고(멀어지면 지움), 없으면 쪽별 글
  V.doc = async function (id, page) {
    const d = await getDoc(id); if (!d) return V.lib();
    if (d.kind === "api") return V.api(d, page);
    setTitle(d.code || d.name);
    // 앱 안 자료는 기기에 가져온 원본 PDF 와 이어 줌 (pickFor.link)
    const src = d.kind === "builtin" ? S.docs.find((x) => x.link === d.id) : d;
    const P = { no: Math.max(1, Math.min(d.n, +page || 1)), zoom: 1 };
    view.innerHTML = `<div class="c-doc">
      <div class="c-doctool"><span id="pno" class="c-pno"></span><button class="c-tb" id="zo" aria-label="작게">−</button><button class="c-tb" id="zi" aria-label="크게">+</button>
        <button class="c-tb c-bmb" id="bmb" title="이 쪽 책갈피">🔖</button><span class="sp"></span>
        ${findBar()}<button class="c-tb c-tocbtn" id="tocb" title="쪽 미리보기 · 목차">☰ 쪽</button></div>
      ${d.kind === "builtin" && !src ? `<div class="c-linkpdf m-muted">글만 보는 중입니다. <button class="c-chip" data-import="" data-link="${esc(d.id)}">원본 PDF 가져오기 → 쪽 그림으로 보기</button></div>` : ""}
      <div class="c-docbody${KV.sideOff ? " side-off" : ""}" id="dbody"><aside class="c-doctoc" id="dtoc" data-st="${KV.sideTab === "toc" ? "toc" : "thumb"}">
        <div class="c-stabs"><button class="c-st" data-stab="thumb">쪽 미리보기</button><button class="c-st" data-stab="toc">목차</button><button class="c-st c-shide" id="shide" title="숨기기">◀ 숨기기</button></div>
        <div class="c-thumbs" id="thumbs"></div>
        <div class="c-tocl">${(d.clauses || []).map((c) => `<button class="c-cl" data-p="${c.p}" style="padding-left:${8 + Math.max(0, c.no.split(".").length - 2) * 10}px"><b>${esc(c.no)}</b> ${esc(c.t)}</button>`).join("") || '<p class="m-muted">목차를 못 찾았습니다.</p>'}</div></aside>
      <div class="c-pages" id="pg" style="--fs:${KV.fontScale || 1}"></div></div></div>`;
    const pg = $("#pg");
    let pdf = null;
    try { if (src) { const buf = await CDB.get("blobs", src.id); if (buf) { if (S.pdf && S.pdfId === src.id) pdf = S.pdf; else { if (S.pdf) S.pdf.destroy(); pdf = S.pdf = await CPDF.openDoc(buf); S.pdfId = src.id; } } } }
    catch (e) { console.error(e); pdf = null; }
    let ratio = 1.414;
    if (pdf) { try { const v = (await pdf.getPage(1)).getViewport({ scale: 1 }); ratio = v.height / v.width; } catch (e) { /* 기본 A4 */ } }
    const W = () => Math.max(260, pg.clientWidth - 12) * P.zoom;
    const np = pdf ? pdf.numPages : 0;   // 이어 준 PDF 쪽 수가 다르면 넘는 쪽은 글로
    pg.innerHTML = Array.from({ length: d.n }, (_, i) => `<div class="c-pw" id="pw-${i + 1}" data-p="${i + 1}"><div class="c-pl">${i + 1}쪽</div>${i < np ? `<div class="c-pc" style="height:${Math.round(W() * ratio)}px"></div>` : `<div class="c-ptext">${esc(d.pages[i] || "")}</div>`}</div>`).join("");
    // 왼쪽 쪽 미리보기: PDF 쪽은 작은 그림(보이는 것만, 하나씩 차례로), 글 쪽은 글을 작게
    $("#thumbs").innerHTML = Array.from({ length: d.n }, (_, i) => `<button class="c-th" id="th-${i + 1}" data-p="${i + 1}"><span class="c-thb" style="aspect-ratio:${(1 / ratio).toFixed(3)}">${i < np ? "" : `<span class="c-tht">${esc((d.pages[i] || "").slice(0, 700))}</span>`}</span><span class="c-thn">${i + 1}</span></button>`).join("");
    let tq = Promise.resolve();
    const tio = pdf && new IntersectionObserver((ents) => ents.forEach((en) => {
      const b = en.target; if (!en.isIntersecting || b.dataset.done || +b.dataset.p > np) return;
      b.dataset.done = "1"; tio.unobserve(b);
      tq = tq.then(async () => {
        if (S.pdf !== pdf) return;
        try { const cv = document.createElement("canvas"); await CPDF.render(pdf, +b.dataset.p, cv, 120); const im = new Image(); im.alt = ""; im.src = cv.toDataURL("image/jpeg", 0.7); b.querySelector(".c-thb").append(im); }
        catch (e) { console.warn(e); }
      });
    }), { root: $("#dtoc"), rootMargin: "600px 0px" });
    if (tio) $("#thumbs").querySelectorAll(".c-th").forEach((b) => tio.observe(b));
    const markThumb = () => {
      const old = $("#thumbs .c-th.cur"); if (old) old.classList.remove("cur");
      const t = $("#th-" + P.no); if (!t) return; t.classList.add("cur");
      const box = $("#dtoc"); if (box.offsetParent && box.dataset.st === "thumb") { const y = t.offsetTop - box.clientHeight / 2 + t.offsetHeight / 2; if (Math.abs(box.scrollTop - y) > box.clientHeight / 3) box.scrollTop = y; }
    };
    // 그림 그리기 (보이는 쪽 근처만)
    const drawn = new Set();
    const io = pdf && new IntersectionObserver((ents) => ents.forEach(async (en) => {
      const no = +en.target.dataset.p, box = en.target.querySelector(".c-pc"); if (!box) return;
      if (en.isIntersecting && !drawn.has(no)) { drawn.add(no); const cv = document.createElement("canvas"); box.append(cv); try { await CPDF.render(pdf, no, cv, W()); box.style.height = ""; } catch (e) { console.warn(e); } }
      else if (!en.isIntersecting && drawn.has(no)) { drawn.delete(no); box.style.height = box.offsetHeight + "px"; box.innerHTML = ""; }
    }), { rootMargin: "1200px 0px" });
    // 지금 쪽 표시
    const io2 = new IntersectionObserver((ents) => ents.forEach((en) => { if (en.isIntersecting) { P.no = +en.target.dataset.p; $("#pno").textContent = `${P.no} / ${d.n}쪽`; if (S.cur) S.cur.extra = P.no; markBm(); markThumb(); } }), { rootMargin: "-45% 0px -50% 0px" });
    pg.querySelectorAll(".c-pw").forEach((el) => { if (io) io.observe(el); io2.observe(el); });
    S.obs = [io, io2, tio].filter(Boolean);
    const jump = (no) => { const el = $("#pw-" + no); if (!el) return; $("#dtoc").classList.remove("open"); el.scrollIntoView({ block: "start" }); window.scrollBy(0, -112); P.no = no; markThumb(); };
    const rezoom = () => { drawn.clear(); pg.querySelectorAll(".c-pc").forEach((b) => { b.innerHTML = ""; b.style.height = Math.round(W() * ratio) + "px"; }); if (io) pg.querySelectorAll(".c-pw").forEach((el) => { io.unobserve(el); io.observe(el); }); jump(P.no); };
    // 확대 · 축소: 쪽 그림이면 그림 크기, 글이면 글자 크기
    const fz = (k) => { KV.fontScale = Math.max(0.8, Math.min(1.8, Math.round(((KV.fontScale || 1) + 0.1 * k) * 10) / 10)); CDB.save("fontScale"); pg.style.setProperty("--fs", KV.fontScale); };
    $("#zi").onclick = () => { if (!pdf) return fz(1); P.zoom = Math.min(3, P.zoom + 0.25); rezoom(); };
    $("#zo").onclick = () => { if (!pdf) return fz(-1); P.zoom = Math.max(0.5, P.zoom - 0.25); rezoom(); };
    const title = d.code ? `${d.code} ${d.name}` : d.name;
    const markBm = () => $("#bmb").classList.toggle("on", CMARK.hasBm(d.id, P.no));
    $("#bmb").onclick = () => { CMARK.toggleBm(d.id, title, P.no, `${P.no}쪽`); markBm(); };
    sidePanel(() => { if (pdf) rezoom(); }, () => markThumb());
    $("#dtoc").addEventListener("click", (e) => { const b = e.target.closest("[data-p]"); if (b) jump(+b.dataset.p); });
    // 찾기: 다음 · 이전 으로 그 쪽으로 바로. 글 쪽은 찾은 글자에 색, 그림 쪽은 쪽으로 이동
    finder({
      clear: () => CFIND.clear(pg),
      collect: (q) => {
        const marks = CFIND.paint([...pg.querySelectorAll(".c-ptext")], q);
        const hs = marks.map((m) => ({ unit: +m.closest(".c-pw").dataset.p, el: m }));
        for (let i = 0; i < Math.min(np, d.n); i++) { const c = CFIND.count(d.pages[i], q); for (let k = 0; k < c; k++) hs.push({ unit: i + 1 }); }
        return hs.sort((a, b) => a.unit - b.unit);
      },
      cur: () => P.no,
      label: (h) => `${h.unit}쪽`,
      go: (h) => { if (h.el) { h.el.scrollIntoView({ block: "center" }); P.no = h.unit; markThumb(); } else jump(h.unit); const w = $("#pw-" + h.unit); w.classList.add("c-flash"); setTimeout(() => w.classList.remove("c-flash"), 1200); },
      hits: (set) => $("#thumbs").querySelectorAll(".c-th").forEach((t) => t.classList.toggle("hit", set.has(+t.dataset.p))),
    });
    // 글 보기일 때만 형광펜 · 메모 (그림 쪽은 책갈피만)
    const paintAll = () => { if (pdf) return; pg.querySelectorAll("mark.c-mk").forEach((m) => m.replaceWith(...m.childNodes)); for (const m of CMARK.of(d.id)) CMARK.paint(pg.querySelector(`#pw-${m.at} .c-ptext`), d.id, m.at); };
    if (!pdf) CMARK.attach({ root: pg, doc: d.id, title, unitOf: (n) => { const w = (n.nodeType === 3 ? n.parentNode : n).closest(".c-pw"); return w ? { at: +w.dataset.p, label: `${w.dataset.p}쪽` } : null; }, repaint: paintAll });
    paintAll();
    setTimeout(() => jump(P.no), 30);
  };

  // ── 원문 화면 공통: 찾기 줄 · 왼쪽 칸(쪽 미리보기 · 목차) 숨기기 ─────
  function findBar() {
    return `<span class="c-find"><input class="m-input c-dq" id="dq" placeholder="이 원문에서 찾기" enterkeyhint="search"><span class="c-fcnt" id="fcnt"></span>
      <button class="c-tb" id="fprev" title="이전 찾기" aria-label="이전 찾기">▲</button><button class="c-tb" id="fnext" title="다음 찾기" aria-label="다음 찾기">▼</button></span>`;
  }
  // o: { clear(), collect(q) → [{unit, el?}] (순서대로), cur() → 지금 위치, label(h), go(h), hits(Set) }
  function finder(o) {
    const inp = $("#dq"), cnt = $("#fcnt"); let list = [], k = -1, st = null, lastQ = "";
    const show = () => { cnt.textContent = !inp.value.trim() ? "" : list.length ? `${k + 1}/${list.length} · ${o.label(list[k])}` : "없음"; };
    const run = () => {
      const q = inp.value.trim(); if (q === lastQ) return; lastQ = q;
      o.clear(); list = q ? o.collect(q) : []; k = -1;
      if (o.hits) o.hits(new Set(list.map((h) => h.unit)));
      if (list.length) { const c = o.cur(); const i = list.findIndex((h) => h.unit >= c); step(0, i < 0 ? 0 : i); } else show();
    };
    const step = (dir, at) => {
      if (!list.length) return;
      if (list[k] && list[k].el) list[k].el.classList.remove("cur");
      k = at !== undefined ? at : (k + dir + list.length) % list.length;
      if (list[k].el) list[k].el.classList.add("cur");
      o.go(list[k]); show();
    };
    inp.addEventListener("input", () => { clearTimeout(st); st = setTimeout(run, 300); });
    inp.addEventListener("keydown", (e) => { if (e.key !== "Enter") return; e.preventDefault(); clearTimeout(st); if (inp.value.trim() !== lastQ) run(); else step(e.shiftKey ? -1 : 1); });
    $("#fnext").onclick = () => { clearTimeout(st); if (inp.value.trim() !== lastQ) run(); else step(1); };
    $("#fprev").onclick = () => { clearTimeout(st); if (inp.value.trim() !== lastQ) run(); else step(-1); };
  }
  // 넓은 화면: 왼쪽 칸 보이기/숨기기 (기기에 기억) · 좁은 화면: 덮는 창 열기/닫기
  // relayout = 넓은 화면에서 칸을 숨기거나 보여서 쪽 너비가 바뀐 뒤, show = 칸이 보이게 된 뒤 (지금 쪽 표시)
  function sidePanel(relayout, show) {
    const body = $("#dbody"), box = $("#dtoc"), wide = () => matchMedia("(min-width: 1000px)").matches;
    const toggle = () => {
      if (!wide()) { box.classList.toggle("open"); if (box.classList.contains("open") && show) setTimeout(show, 0); return; }
      KV.sideOff = !KV.sideOff; CDB.save("sideOff"); body.classList.toggle("side-off", KV.sideOff); if (relayout) relayout();
      if (!KV.sideOff && show) setTimeout(show, 0);
    };
    $("#tocb").onclick = toggle; $("#shide").onclick = toggle;
    box.addEventListener("click", (e) => {
      const t = e.target.closest("[data-stab]"); if (!t) return;
      box.dataset.st = KV.sideTab = t.dataset.stab; CDB.save("sideTab"); if (show) setTimeout(show, 0);
    });
  }

  // ── API 원문 보기 (조항별 HTML) ─────────────
  V.api = function (d, at) {
    setTitle(d.code);
    const r = CD.D.byId[d.code] || {};
    const vers = apiDocs(d.code), title = `${d.code} ${d.name} (${d.ver})`;
    view.innerHTML = `<div class="c-doc">
      <div class="c-doctool"><b class="c-apit">${esc(d.code)} ${esc(d.name)}</b>
        ${vers.length > 1 ? `<select class="m-input c-versel" id="vsel">${vers.map((v) => `<option value="${esc(v.id)}"${v.id === d.id ? " selected" : ""}>${esc(v.ver)}년판</option>`).join("")}</select>` : `<span class="m-muted">${esc(d.ver)}년판</span>`}
        ${r.v && d.ver && d.ver < r.v ? '<span class="c-badge warn">새 개정판 있음</span>' : ""}
        <button class="c-tb c-fz" data-fz="-1" aria-label="글자 작게">가−</button><button class="c-tb c-fz" data-fz="1" aria-label="글자 크게">가+</button>
        <button class="c-tb c-fz" data-site="${esc(siteFor(d.code, (CD.eds(d.code).filter(codified).filter((e) => verOf(e) === String(d.ver)).pop())))}">사이트 ↗</button><span class="sp"></span>
        ${findBar()}<button class="c-tb c-tocbtn" id="tocb" title="목차">☰ 목차</button></div>
      <div class="c-docbody${KV.sideOff ? " side-off" : ""}" id="dbody"><aside class="c-doctoc" id="dtoc" data-st="toc"><div class="c-stabs"><span class="c-st on">목차</span><button class="c-st c-shide" id="shide" title="숨기기">◀ 숨기기</button></div><div class="c-tocl">${tocOf(d)}</div></aside>
      <article class="c-art" id="art" style="--fs:${KV.fontScale || 1}">${d.items.map((it, i) => `<section id="it-${i}" class="c-it lv${Math.min(it.lv, 4)}" data-i="${i}">
          ${it.t ? `<div class="c-ith"><span>${esc(it.t)}</span><button class="c-ib c-bmi${CMARK.hasBm(d.id, i + 1) ? " on" : ""}" data-bm="${i}" title="책갈피">🔖</button><button class="c-ib" data-hist="${i}">과거 이력</button></div>` : ""}
          <div class="c-ibody">${it.h}</div></section>`).join("")}
      <p class="m-muted c-foot">출처: 국가건설기준센터 (kcsc.re.kr) ${esc(d.code)} : ${esc(d.ver)} · ${esc(d.fetched)} 받음 · 글을 길게 눌러 고르면 형광펜 · 메모 · 책갈피</p></article></div></div>`;
    view.querySelectorAll(".c-art img").forEach((im) => im.addEventListener("error", () => { const n = document.createElement("span"); n.className = "c-noimg"; n.textContent = "[그림 — 인터넷이 될 때 보입니다]"; im.replaceWith(n); }));
    const jump = (i) => { const el = $("#it-" + i); if (!el) return; $("#dtoc").classList.remove("open"); el.scrollIntoView({ block: "start" }); window.scrollBy(0, -120); el.classList.add("c-flash"); setTimeout(() => el.classList.remove("c-flash"), 1500); S.cur.extra = i + 1; };
    sidePanel();
    $("#dtoc").addEventListener("click", (e) => { const b = e.target.closest("[data-i]"); if (b) jump(+b.dataset.i); });
    const vs = $("#vsel"); if (vs) vs.onchange = () => go("doc", vs.value, { replace: true });
    $("#art").addEventListener("click", (e) => {
      const b = e.target.closest("[data-bm]"); if (b) { const i = +b.dataset.bm; b.classList.toggle("on", CMARK.toggleBm(d.id, title, i + 1, d.items[i].t)); return; }
      const h = e.target.closest("[data-hist]"); if (h) clauseHist(d, +h.dataset.hist);
    });
    const paintAll = () => { view.querySelectorAll("#art mark.c-mk").forEach((m) => m.replaceWith(...m.childNodes)); for (const m of CMARK.of(d.id)) CMARK.paint(view.querySelector(`#it-${m.at - 1} .c-ibody`), d.id, m.at); };
    CMARK.attach({ root: $("#art"), doc: d.id, title, unitOf: (n) => { const sct = (n.nodeType === 3 ? n.parentNode : n).closest(".c-it"); if (!sct) return null; const i = +sct.dataset.i; return { at: i + 1, label: d.items[i].t || `${i + 1}번째 조항` }; }, repaint: paintAll });
    paintAll();
    // 찾기: 다음 · 이전 으로 찾은 곳으로 바로
    const art = $("#art"); let curI = 0;
    finder({
      clear: () => CFIND.clear(art),
      collect: (q) => CFIND.paint([...art.querySelectorAll(".c-ith > span, .c-ibody")], q).map((m) => ({ unit: +m.closest(".c-it").dataset.i, el: m })),
      cur: () => curI,
      label: (h) => (d.items[h.unit].t || "").replace(/\s+/g, " ").slice(0, 24),
      go: (h) => { h.el.scrollIntoView({ block: "center" }); curI = h.unit; S.cur.extra = h.unit + 1; },
    });
    if (at) setTimeout(() => jump(+at - 1), 50);
  };

  // 목차: 같은 제목은 한 번만, 단계는 번호 점 개수로 (API 의 level 이 들쭉날쭉해도)
  function tocOf(d) {
    const seen = new Set();
    return d.items.map((it, i) => {
      if (!it.t) return ""; const k = sq(it.t); if (seen.has(k)) return ""; seen.add(k);
      const m = it.t.match(/^(\d+(?:\.\d+)*)\.?\s/); const lv = m ? m[1].split(".").length : it.lv;
      return `<button class="c-cl" data-i="${i}" style="padding-left:${8 + (lv - 1) * 12}px">${lv <= 2 ? `<b>${esc(it.t)}</b>` : esc(it.t)}</button>`;
    }).join("");
  }
  // 글자 크기 (원문 · 글 보기): KV.fontScale 0.8 ~ 1.8
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-fz]"); if (!b) return;
    KV.fontScale = Math.max(0.8, Math.min(1.8, Math.round(((KV.fontScale || 1) + 0.1 * +b.dataset.fz) * 10) / 10)); CDB.save("fontScale");
    view.querySelectorAll(".c-art, .c-pages").forEach((el) => el.style.setProperty("--fs", KV.fontScale));
    STR.toast(`글자 ${Math.round(KV.fontScale * 100)}%`);
  });

  // ── 조항 과거 이력: 같은 조항을 기기에 있는 다른 판(API 원문 · PDF)에서 찾기 ──
  const sq = CKCSC.sq;
  function findItem(doc, it) {
    const lb = sq(it.lb), t = sq(it.t);
    let j = lb ? doc.items.findIndex((x) => sq(x.lb) === lb) : -1;
    if (j < 0 && t) j = doc.items.findIndex((x) => sq(x.t) === t);
    if (j < 0 && t) { const tt = t.replace(/^[\d.]+/, ""); if (tt) j = doc.items.findIndex((x) => sq(x.t).replace(/^[\d.]+/, "") === tt); }   // 번호가 바뀐 경우 제목으로
    return j;
  }
  function clauseHist(d, i) {
    const it = d.items[i], no = (it.lb || it.t.match(/^[\d.]+/) || [""])[0].toString().replace(/\.$/, "");
    const others = apiDocs(d.code).filter((x) => x.id !== d.id);
    const pdfs = S.docs.filter((x) => x.kind !== "api" && x.code === d.code);
    const rows = others.map((o) => {
      const j = findItem(o, it);
      if (j < 0) return `<div class="c-hrow"><b>${esc(o.ver)}년판</b><span class="c-badge">이 판에는 없음</span></div>`;
      const same = CDIFF.same(CKCSC.text(o.items[j].h), CKCSC.text(it.h));
      return `<div class="c-hrow"><b>${esc(o.ver)}년판</b>${same ? '<span class="c-badge ok">같음</span>' : '<span class="c-badge warn">바뀜</span>'}<span class="sp"></span>
        ${same ? "" : `<button class="c-chip" data-go="diff:${esc(o.id)}|${j}|${esc(d.id)}|${i}" data-close>바뀐 곳</button>`}<button class="c-chip" data-go="doc:${esc(o.id)}" data-extra="${j + 1}" data-close>그 판 원문</button></div>`;
    }).concat(pdfs.map((p) => { const c = (p.clauses || []).find((x) => x.no === no); return `<div class="c-hrow"><b>${esc(p.ver || "?")}년판 PDF</b><span class="m-muted">${c ? c.p + "쪽" : "조항 못 찾음"}</span><span class="sp"></span><button class="c-chip" data-go="doc:${esc(p.id)}" data-extra="${c ? c.p : 1}" data-close>그 판 보기</button></div>`; }));
    const hist = CD.eds(d.code).filter((e) => verOf(e) !== String(d.ver));
    openSheet(`<h3>과거 이력 — ${esc(it.t)}</h3><p class="m-muted">${esc(d.code)} · 지금 보는 판 ${esc(d.ver)}</p>
      ${rows.join("") || `<p>기기에 다른 판 원문이 없습니다.</p><p class="m-muted">새 개정판이 나와 [원문 다시 받기] 를 하면 지금 판은 지우지 않고 남겨 둡니다. 예전 판은 그 판 PDF 를 가져오면 여기서 이어 줍니다.</p>`}
      <div class="c-btns"><button class="m-btn" data-import="${esc(d.code)}">예전 판 PDF 가져오기</button><button class="m-btn" data-go="code:${esc(d.code)}" data-close>연혁 보기</button></div>
      ${hist.length ? `<h3 class="c-h3" style="margin-top:12px">이 기준의 개정 (주요 내용)</h3>${hist.slice(-6).reverse().map((e) => `<div class="c-chg"><b>${ymd(e[0])} ${esc(e[2])}</b> <span>${esc(CD.edName(e))}</span><div>${esc(e[3]).replace(/\n/g, "<br>")}</div></div>`).join("")}` : ""}
      <div class="c-btns"><button class="m-btn" data-close>닫기</button></div>`);
  }
  V.diff = async function (arg) {
    const [aId, ai, bId, bi] = arg.split("|");
    const A = await getDoc(aId), B = await getDoc(bId); if (!A || !B) return V.home();
    const a = A.items[+ai], b = B.items[+bi], r = CDIFF.diff(CKCSC.text(a.h), CKCSC.text(b.h));
    setTitle("바뀐 곳");
    view.innerHTML = `<section class="m-card c-head c-${CD.catOf(B.code)}"><div class="c-head-t"><span class="c-id">${esc(B.code)}</span></div><h2>${esc(b.t)}</h2>
      <div class="m-muted">${esc(A.ver)}년판 → ${esc(B.ver)}년판 · 빠진 문장 ${r.del} · 새 문장 ${r.add}</div>
      <div class="c-legend"><span><i class="c-lg c-lgdel"></i>빠짐 (${esc(A.ver)})</span><span><i class="c-lg c-lgins"></i>새로 (${esc(B.ver)})</span></div></section>
      <section class="m-card c-diff">${r.same ? "<p>두 판의 글이 같습니다.</p>" : r.html}</section>
      <div class="c-btns"><button class="m-btn" data-go="doc:${esc(A.id)}" data-extra="${+ai + 1}">${esc(A.ver)}년판 원문</button><button class="m-btn" data-go="doc:${esc(B.id)}" data-extra="${+bi + 1}">${esc(B.ver)}년판 원문</button></div>`;
  };

  // ── 책갈피 · 형광펜 · 메모 모아 보기 ─────────
  V.marks = function (tab) {
    setTitle("책갈피 · 메모");
    const t = tab || S.markTab || "all"; S.markTab = t;
    const all = CMARK.list();
    const ms = all.filter((m) => t === "all" || m.kind === t);
    const by = new Map(); for (const m of ms) { if (!by.has(m.doc)) by.set(m.doc, []); by.get(m.doc).push(m); }
    const N = { all: "모두", bm: "책갈피", hl: "형광펜", memo: "메모" };
    view.innerHTML = `<div class="c-chips c-types">${Object.entries(N).map(([k, n]) => `<button class="c-chip${k === t ? " on" : ""}" data-go="marks:${k}">${n} <small>${k === "all" ? all.length : all.filter((m) => m.kind === k).length}</small></button>`).join("")}</div>
      ${[...by].map(([doc, xs]) => `<section class="m-card"><h3 class="c-h3">${esc(xs[0].title)}</h3>${xs.map((m) => `<div class="c-mrow"><button class="c-item" data-go="doc:${esc(doc)}" data-extra="${m.at}"><i class="c-mkk ${m.kind} ${m.color || "y"}">${m.kind === "bm" ? "🔖" : m.kind === "memo" ? "✎" : ""}</i><span class="c-nm"><b>${esc(m.label)}</b>${m.quote ? `<small class="c-mq">“${esc(m.quote.slice(0, 120))}”</small>` : ""}${m.note ? `<small class="c-mn">${esc(m.note)}</small>` : ""}</span><span class="c-v">${esc(m.t)}</span></button><button class="c-del" data-mopen="${m.id}">고치기</button></div>`).join("")}</section>`).join("")
      || '<section class="m-card"><p class="m-muted">원문을 볼 때 글을 길게 눌러 고르면 [형광펜 · 메모 · 책갈피] 가 나옵니다. 조항 제목 옆 🔖 로도 책갈피를 넣습니다.</p></section>'}
      ${t === "all" || t === "memo" ? `<section class="m-card"><h3 class="c-h3">기준에 남긴 메모</h3>${Object.keys(KV.memo).map((id) => CD.D.byId[id]).filter(Boolean).map((x) => codeRow(x, `<small class="m-muted c-memo1">${esc(KV.memo[x.id].slice(0, 80))}</small>`)).join("") || '<p class="m-muted">없음</p>'}</section>` : ""}`;
  };
  document.addEventListener("click", (e) => { const b = e.target.closest("[data-mopen]"); if (!b) return; const m = CMARK.list().find((x) => x.id === b.dataset.mopen); if (m) { CMARK.open(m); } });
  CMARK.setSheet((html) => { if (html == null) { closeSheet(); if (S.cur && S.cur.name === "marks") render(); } else openSheet(html); });

  // ── 검색 ───────────────────────────────────
  V.search = function (q0) {
    setTitle("찾기");
    view.innerHTML = `<div class="c-filter c-sticky"><input class="m-input" id="q" placeholder="예: 정착길이, 피복, 14 20 52, 내진, 무량판" value="${esc(q0 || "")}" enterkeyhint="search"></div><div id="res"></div>`;
    const NAMES = { code: "기준", hist: "개정 내용", legacy: "과거 기준 목차", doc: "원문 · 평가 자료" };
    const run = () => {
      const q = $("#q").value; S.cur.arg = q;
      const res = CD.search(q, S.docs.concat(S.evalDocs || [])), el = $("#res");
      if (!q.trim()) { el.innerHTML = `<p class="m-muted">모든 판의 기준 이름 · 번호 · 개정 내용 · 과거 기준 목차 · 받아 둔 원문을 한꺼번에 찾습니다. 인터넷 없이 됩니다.</p>`; return; }
      const by = {}; for (const r of res) (by[r.type] = by[r.type] || []).push(r);
      el.innerHTML = Object.keys(NAMES).filter((k) => by[k]).map((k) => `<section class="m-card"><h3 class="c-h3">${NAMES[k]} <small>${by[k].length}</small></h3>
        ${by[k].slice(0, 40).map((r) => `<button class="c-item" data-go="${r.type === "hist" ? "code" : r.type}:${esc(r.id)}"${r.page ? ` data-extra="${r.page}"` : r.line ? ` data-extra="${esc(r.line)}"` : ""}><i class="c-bar c-${r.cat}"></i><span class="c-nm"><b>${esc(r.title)}</b><small class="m-muted">${esc(r.sub).slice(0, 140)}</small></span></button>`).join("")}
        ${by[k].length > 40 ? `<p class="m-muted">… ${by[k].length - 40}개 더 — 단어를 더 넣어 좁혀 보세요</p>` : ""}</section>`).join("") || '<p class="m-muted">찾은 것이 없습니다.</p>';
    };
    let t = null; $("#q").addEventListener("input", () => { clearTimeout(t); t = setTimeout(run, 200); });
    if (!S.evalDocs) CD.loadAllEval().then((ds) => { S.evalDocs = ds; if (S.cur && S.cur.name === "search") run(); }).catch((e) => console.warn(e));
    run(); if (!q0) setTimeout(() => $("#q").focus(), 50);
  };

  // ── 시작 ───────────────────────────────────
  function fromHash() {
    const h = new URLSearchParams(location.hash.slice(1));
    if (h.get("permit")) { KV.permit = h.get("permit"); CDB.save("permit"); }
    if (h.get("code")) go("code", h.get("code"));
    else if (h.get("q")) go("search", h.get("q"));
    else return false;
    return true;
  }
  window.addEventListener("hashchange", fromHash);
  (async function start() {
    await CDB.load();
    try { await CD.load(); } catch (e) { console.error(e); view.innerHTML = '<div class="m-card m-soon"><b>기준 목록을 못 읽었습니다</b>앱을 다시 열어 주세요.</div>'; return; }
    try { S.docs = (await CDB.all("docs")) || []; } catch (e) { S.docs = []; }
    // 예전에 받은 API 원문: 중복 정리 + 판별 id 로 (CKCSC.upgrade)
    for (const d of S.docs) if (CKCSC.upgrade(d)) { try { if (d.newId) { await CDB.del("docs", d.id); d.id = d.newId; delete d.newId; } await CDB.put("docs", d.id, d); } catch (e) { console.warn(e); } }
    permitFromSurvey();
    // 다른 모듈에서 열 때: index.html#code=KDS%2014%2020%2052  ·  #permit=2010-05-01  ·  #q=정착
    if (!fromHash()) go("home");
  })();
})();
