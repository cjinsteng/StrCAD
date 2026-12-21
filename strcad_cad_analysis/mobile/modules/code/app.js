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
  const NAV = [["home", "", "찾기", "허가일 · 검색"], ...CD.CATS.map((c) => ["cat", c.key, c.name, c.sub]), ["tables", "", "자주 쓰는 표", "피복 · φ · 하중조합 · 정착길이"], ["favs", "", "즐겨찾기 · 최근", ""], ["lib", "", "내 기기 기준", "받기 · PDF 가져오기"]];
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
  function star(id) { return `<button class="c-star${isFav(id) ? " on" : ""}" data-fav="${esc(id)}" aria-label="즐겨찾기">${isFav(id) ? "★" : "☆"}</button>`; }
  function codeRow(r, extra = "") {
    const has = S.docs.some((d) => d.code === r.id);
    return `<button class="c-item" data-go="code:${esc(r.id)}"><i class="c-bar c-${CD.catOf(r.id)}"></i><span class="c-id">${esc(r.id)}</span><span class="c-nm">${esc(r.n)}${extra}</span>${has ? '<span class="c-badge ok">받음</span>' : ""}<span class="c-v">${esc(r.v)}</span></button>`;
  }
  function recent(id) { KV.recent = [id, ...KV.recent.filter((x) => x !== id)].slice(0, 20); CDB.save("recent"); }
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-fav]"); if (!b) return;
    e.stopPropagation(); e.preventDefault();
    const id = b.dataset.fav;
    KV.fav = isFav(id) ? KV.fav.filter((x) => x !== id) : [id, ...KV.fav]; CDB.save("fav");
    b.classList.toggle("on", isFav(id)); b.textContent = isFav(id) ? "★" : "☆";
    STR.toast(isFav(id) ? "즐겨찾기에 넣었습니다" : "즐겨찾기에서 뺐습니다");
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
        <button class="c-catcard" data-go="favs"><b>즐겨찾기 ${KV.fav.length || ""}</b><small>★ 표시한 기준 · 최근 본 기준</small></button>
        <button class="c-catcard" data-go="lib"><b>내 기기 기준 ${S.docs.length || ""}</b><small>기준 받기 · 받아 둔 PDF 가져오기</small></button>
      </div>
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
    const FIRST = key === "kds" ? ["건축 구조기준", "구조 설계기준", "내진 설계기준", "지반 설계기준"] : ["건축공사", "구조재료공사", "공통공사"];
    const gs = [...groups].sort((x, y) => { const a = FIRST.indexOf(x[0]), b = FIRST.indexOf(y[0]); return (a < 0 ? 99 : a) - (b < 0 ? 99 : b) || x[0].localeCompare(y[0], "ko"); });
    const legKind = key === "kcs" ? "표준시방서" : "설계기준";
    const leg = t === "KCS" || t === "KDS" ? CD.D.legacy.filter((l) => l.k === legKind).sort((a, b) => a.n.localeCompare(b.n, "ko") || a.y - b.y) : [];
    const T = CD.TYPES.find((x) => x.t === t);
    const sub2 = (g, rs) => { const m = new Map(); for (const r of rs) { const k = r.g[1] || ""; if (!m.has(k)) m.set(k, []); m.get(k).push(r); } return m.size > 1 ? [...m].map(([k, xs]) => `${k ? `<div class="c-sub">${esc(k)}</div>` : ""}${xs.map((r) => codeRow(r)).join("")}`).join("") : rs.map((r) => codeRow(r)).join(""); };
    view.innerHTML = `<div class="c-cat-h c-${key}"><b>${key === "kcs" ? esc(T ? T.org : t) : "설계기준 (KDS)"}</b><span>${items.length}개 · ${esc(CD.CATS.find((c) => c.key === key).sub)}</span></div>
      ${key === "kcs" ? `<div class="c-chips c-types">${CD.TYPES.map((x) => `<button class="c-chip${x.t === t ? " on" : ""}" data-go="cat:kcs" data-extra="${x.t}">${esc(x.name)} <small>${CD.D.cat.filter((r) => r.t === x.t && !r.old).length}</small></button>`).join("")}</div>` : ""}
      <div class="c-filter"><input class="m-input" id="flt" placeholder="이 분류에서 거르기 (예: 정착, 20 52, 콘크리트)"></div>
      <div id="list">${gs.map(([g, rs], i) => `<details class="m-card c-grp"${i < 2 ? " open" : ""}><summary class="c-h3">${esc(g)} <small>${rs.length}</small></summary>${sub2(g, rs)}</details>`).join("")}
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
    const docs = S.docs.filter((d) => d.code === id && d.kind !== "api"), api = S.docs.find((d) => d.id === "api:" + id);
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
          <i></i><b>${e[0].slice(0, 4)}</b><small>${e[0].slice(5, 7)}월 ${e[2]}</small></button>`).join("") || '<p class="m-muted">연혁 자료가 없습니다.</p>'}</div>
        <div class="c-legend"><span><i class="c-lg cur"></i>현행</span>${pa ? `<span><i class="c-lg permit"></i>허가일 ${esc(KV.permit)} 당시</span>` : ""}<span><i class="c-lg sel"></i>보는 판</span></div>
        ${sel ? `<div class="c-ed"><div><b>${esc(CD.edName(sel))}</b> <span class="c-badge">${esc(sel[2])}</span> <span class="m-muted">${esc(sel[0])} · ${esc(sel[4])}</span></div>
          <div class="c-ed-body">${esc(sel[3]).replace(/\n/g, "<br>") || "주요 내용 없음"}</div>
          ${leg ? `<button class="m-btn" data-go="legacy:${esc(leg.id)}">그때 기준 목차 보기 — ${esc(leg.n)}</button>` : ""}</div>` : ""}
      </section>
      ${cmpHtml}
      <section class="m-card c-orig"><h3 class="c-h3">원문</h3>
        ${api ? `<button class="c-item c-apibtn" data-go="doc:${esc(api.id)}"><i class="c-bar c-${CD.catOf(id)}"></i><span class="c-nm"><b>원문 보기 — ${esc(api.name)}</b><small class="m-muted">${esc(api.ver)}년판 · 조항 ${api.n}개 · ${esc(api.fetched)} 받음 (기기에 저장, 인터넷 없이 열림)</small></span>${newer ? '<span class="c-badge warn">새 개정판 있음</span>' : '<span class="c-badge ok">받음</span>'}</button>`
          : `<div class="c-getorig"><button class="m-btn ok" data-api="${esc(id)}">원문 받기 (국가건설기준센터)</button><span class="m-muted">조항별 본문을 받아 기기에 저장합니다. 한 번 받으면 인터넷 없이 봅니다.</span></div>`}
        ${api ? `<div class="c-btns"><button class="m-btn" data-api="${esc(id)}">원문 다시 받기</button></div>` : ""}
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
    setTitle("즐겨찾기 · 최근");
    const f = KV.fav.map((id) => CD.D.byId[id]).filter(Boolean), r = KV.recent.map((id) => CD.D.byId[id]).filter(Boolean);
    const memos = Object.keys(KV.memo).map((id) => CD.D.byId[id]).filter(Boolean);
    view.innerHTML = `<section class="m-card"><h3 class="c-h3">★ 즐겨찾기</h3>${f.map((x) => codeRow(x)).join("") || '<p class="m-muted">기준 화면의 ☆ 를 누르면 여기에 모입니다.</p>'}</section>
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

  // 원문 받기 (API) → 기기 저장
  async function getApi(id, quiet) {
    if (!STR.canWork()) { STR.toast("뷰어 상태입니다"); return false; }
    try {
      if (!quiet) openSheet(`<h3>${esc(id)} 원문 받는 중</h3><p class="m-muted">국가건설기준센터에서 받고 있습니다…</p>`);
      const d = await CKCSC.fetchCode(id);
      await CDB.put("docs", d.id, d);
      S.docs = S.docs.filter((x) => x.id !== d.id).concat(d);
      if (!quiet) { closeSheet(); STR.toast(`${id} 원문을 기기에 저장했습니다 (조항 ${d.n}개)`); }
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
    if (await getApi(b.dataset.api)) { if (S.cur.name === "code") go("doc", "api:" + b.dataset.api); else render(); }
  });

  // ── PDF 가져오기 ───────────────────────────
  const pick = $("#pick"); let pickFor = { code: "", cat: "" };
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-import]"); if (!b) return;
    e.preventDefault();
    if (!STR.canWork()) return STR.toast("뷰어 상태입니다");
    pickFor = { code: b.dataset.import || "", cat: b.dataset.cat || "" }; closeSheet(); pick.value = ""; pick.click();
  });
  pick.addEventListener("change", async () => {
    const f = pick.files[0]; if (!f) return;
    openSheet(`<h3>가져오는 중</h3><p id="prog">${esc(f.name)}</p>`);
    try {
      const { doc, buf } = await CPDF.importFile(f, (t) => { const p = $("#prog"); if (p) p.textContent = t; });
      if (!doc.code && pickFor.code) doc.code = pickFor.code;   // PDF 안에서 찾은 번호가 먼저
      doc.cat = pickFor.cat || (doc.code ? CD.catOf(doc.code) : "");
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
  V.doc = async function (id, page) {
    const d = await getDoc(id); if (!d) return V.lib();
    if (d.kind === "api") return V.api(d, page);
    setTitle(d.code || d.name);
    const P = { no: Math.max(1, Math.min(d.n, +page || 1)), zoom: 1 };
    view.innerHTML = `<div class="c-doc">
      <div class="c-doctool"><button class="c-tb" id="pv">‹</button><span id="pno"></span><button class="c-tb" id="nx">›</button>
        <button class="c-tb" id="zo">−</button><button class="c-tb" id="zi">+</button><span class="sp"></span>
        <input class="m-input c-dq" id="dq" placeholder="이 원문에서 찾기"><button class="c-tb c-tocbtn" id="tocb">조항</button></div>
      <div class="c-docbody"><aside class="c-doctoc" id="dtoc"><div class="c-dhits" id="hits"></div>${d.clauses.map((c) => `<button class="c-cl" data-p="${c.p}" style="padding-left:${8 + (c.no.split(".").length - 2) * 10}px"><b>${esc(c.no)}</b> ${esc(c.t)}</button>`).join("") || '<p class="m-muted">조항 번호를 못 찾았습니다.</p>'}</aside>
      <div class="c-page" id="pg"><canvas id="cv"></canvas><pre class="c-ptext" id="pt" hidden></pre></div></div></div>`;
    const cv = $("#cv"), pg = $("#pg");
    try { if (!S.pdf || S.pdfId !== id) { if (S.pdf) S.pdf.destroy(); S.pdf = null; const buf = d.kind === "builtin" ? null : await CDB.get("blobs", id); if (buf) { S.pdf = await CPDF.openDoc(buf); S.pdfId = id; } } }
    catch (e) { console.error(e); S.pdf = null; }
    async function show() {
      $("#pno").textContent = `${P.no} / ${d.n}`;
      S.cur.extra = P.no;
      if (S.pdf) { try { await CPDF.render(S.pdf, P.no, cv, Math.max(280, pg.clientWidth - 8) * P.zoom); } catch (e) { console.warn(e); } }
      else { cv.hidden = true; const t = $("#pt"); t.hidden = false; t.textContent = d.pages[P.no - 1] || ""; pg.scrollTop = 0; window.scrollTo(0, 0); }
    }
    $("#pv").onclick = () => { if (P.no > 1) { P.no--; show(); } };
    $("#nx").onclick = () => { if (P.no < d.n) { P.no++; show(); } };
    $("#zi").onclick = () => { P.zoom = Math.min(3, P.zoom + 0.25); show(); };
    $("#zo").onclick = () => { P.zoom = Math.max(0.5, P.zoom - 0.25); show(); };
    $("#tocb").onclick = () => $("#dtoc").classList.toggle("open");
    $("#dtoc").addEventListener("click", (e) => { const b = e.target.closest("[data-p]"); if (!b) return; P.no = +b.dataset.p; $("#dtoc").classList.remove("open"); show(); });
    let st = null;
    $("#dq").addEventListener("input", (e) => {
      clearTimeout(st); st = setTimeout(() => {
        const q = e.target.value.trim(); const h = $("#hits");
        if (!q) { h.innerHTML = ""; return; }
        const hs = CD.search(q, [d]).filter((x) => x.type === "doc");
        h.innerHTML = `<div class="c-h3">찾음 ${hs.length}쪽</div>` + hs.slice(0, 50).map((x) => `<button class="c-cl" data-p="${x.page}"><b>${x.page}쪽</b> ${esc(x.sub)}</button>`).join("");
        $("#dtoc").classList.add("open");
      }, 250);
    });
    // 좌우로 밀어 쪽 넘기기
    let sx = null;
    pg.addEventListener("touchstart", (e) => { sx = e.touches.length === 1 && P.zoom <= 1 ? e.touches[0].clientX : null; }, { passive: true });
    pg.addEventListener("touchend", (e) => { if (sx == null) return; const dx = e.changedTouches[0].clientX - sx; if (Math.abs(dx) > 70) { if (dx < 0 && P.no < d.n) P.no++; else if (dx > 0 && P.no > 1) P.no--; else return; show(); } });
    show();
  };

  // ── API 원문 보기 (조항별 HTML) ─────────────
  V.api = function (d, at) {
    setTitle(d.code);
    const r = CD.D.byId[d.code] || {};
    view.innerHTML = `<div class="c-doc">
      <div class="c-doctool"><b class="c-apit">${esc(d.code)} ${esc(d.name)}</b><span class="m-muted">${esc(d.ver)}년판 · ${esc(d.fetched)} 받음${r.v && d.ver && d.ver < r.v ? ' · <span class="c-badge warn">새 개정판 있음</span>' : ""}</span><span class="sp"></span>
        <input class="m-input c-dq" id="dq" placeholder="이 원문에서 찾기"><button class="c-tb c-tocbtn" id="tocb">목차</button></div>
      <div class="c-docbody"><aside class="c-doctoc" id="dtoc"><div class="c-dhits" id="hits"></div>${d.items.map((it, i) => it.t ? `<button class="c-cl" data-i="${i}" style="padding-left:${8 + (it.lv - 1) * 12}px">${it.lv <= 2 ? `<b>${esc(it.t)}</b>` : esc(it.t)}</button>` : "").join("")}</aside>
      <article class="c-art" id="art">${d.items.map((it, i) => { const has = it.t && CKCSC.text(it.h).replace(/\s/g, "").startsWith(it.t.replace(/\s/g, ""));   // 본문에 제목이 없으면 붙이기
        return `<section id="it-${i}" class="c-it lv${Math.min(it.lv, 4)}">${has || !it.t ? "" : `<div class="c-ith">${esc(it.t)}</div>`}${it.h}</section>`; }).join("")}
      <p class="m-muted c-foot">출처: 국가건설기준센터 (kcsc.re.kr) ${esc(d.code)} : ${esc(d.ver)} · 그림은 인터넷이 될 때만 보일 수 있습니다.</p></article></div></div>`;
    view.querySelectorAll(".c-art img").forEach((im) => im.addEventListener("error", () => { const n = document.createElement("span"); n.className = "c-noimg"; n.textContent = "[그림 — 인터넷이 될 때 보입니다]"; im.replaceWith(n); }));
    const jump = (i) => { const el = $("#it-" + i); if (!el) return; $("#dtoc").classList.remove("open"); el.scrollIntoView({ block: "start" }); window.scrollBy(0, -120); el.classList.add("c-flash"); setTimeout(() => el.classList.remove("c-flash"), 1500); S.cur.extra = i + 1; };
    $("#tocb").onclick = () => $("#dtoc").classList.toggle("open");
    $("#dtoc").addEventListener("click", (e) => { const b = e.target.closest("[data-i]"); if (b) jump(+b.dataset.i); });
    let st = null;
    $("#dq").addEventListener("input", (e) => {
      clearTimeout(st); st = setTimeout(() => {
        const q = e.target.value.trim(), h = $("#hits");
        if (!q) { h.innerHTML = ""; return; }
        const hs = CD.search(q, [d]).filter((x) => x.type === "doc");
        h.innerHTML = `<div class="c-h3">찾음 ${hs.length}곳</div>` + hs.slice(0, 60).map((x) => `<button class="c-cl" data-i="${x.page - 1}"><b>${esc((d.items[x.page - 1].t || "").slice(0, 30))}</b> ${esc(x.sub)}</button>`).join("");
        $("#dtoc").classList.add("open");
      }, 250);
    });
    if (at) setTimeout(() => jump(+at - 1), 50);
  };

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
    permitFromSurvey();
    // 다른 모듈에서 열 때: index.html#code=KDS%2014%2020%2052  ·  #permit=2010-05-01  ·  #q=정착
    if (!fromHash()) go("home");
  })();
})();
