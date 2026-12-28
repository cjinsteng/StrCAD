"use strict";
/* 정기점검 첫 창 (PC) — 보고서 · 용역관리 · 기성관리
   틀(왼쪽 메뉴 · 가운데 표 · 오른쪽 상세) → frame()     표 하나(열 제목을 누르면 순서) → table()
   보고서 → reps() · repSide()     용역관리 → jobs() 목록 · grid() 회차표     기성관리 → bills()
   용역 등록 · 회차 · 청구 · 입금 창과 상세 칸은 앱과 같은 파일: mobile/modules/insp/act.js (INSP), 청구서 문서는 claim.js
   새 보고서 · 초안 받기 · 보관함은 prep.js (PREP), 이 PC 의 보고서는 ../home.py */
{
  const { T, S, V, h, won, md, mdw, tag, ttag, dtag, STG, chips, vis, go, draw } = TU;
  const { Q, jn, who, set, jobsIn, bar, cnt, nx, SF, found, rst, projDrawer, jobForm, RF, repF, repBody, doneForm, unpaid, lateView, months, monthView, billDrawer, excel, excelMonth, csv, leave } = INSP;
  const P = Object.assign({ rf: "todo", jv: "list", sort: {} }, JSON.parse(localStorage.getItem("insp.pc") || "{}")), keep = (o) => { Object.assign(P, o); localStorage.setItem("insp.pc", JSON.stringify(P)); draw(); };      // 화면 설정 (다음에 열어도 그대로)
  const W = { rid: "", rq: "", F: null, rows: [], enter: null };      // rid 고른 보고서 · rq 찾는 글 · rows 화면의 줄(↑↓) · enter 그 줄에서 Enter
  const on = () => S.mode !== "none" && S.me && S.me.dept === "I", lead = () => on() && S.me.lead;

  // ------------------------------------------------------------------ 틀
  function frame({ ok, none, body }) {
    const R = ok ? T.reports(vis()) : [], late = R.filter((x) => T.left(x) < 0).length, rv = lead() ? R.filter((x) => x.data.rep === 2).length : 0, n = Object.keys(S.pend).length;
    const nav = [["rep", "보고서", ok ? R.length : PREP.mine().length, late + rv], ["proj", "용역관리", ok ? jobsIn().length : "", 0], ["bill", "기성관리", "", 0]];
    const seg = (L, k, fn) => h("nav", {}, L.map(([v, t, c, hot]) => h("button", { class: v === k ? "on" : "", "aria-current": v === k ? "page" : null, onclick: () => fn(v) }, t, c === "" || c == null ? "" : h("i", { class: hot ? "hot" : "", title: hot ? `기한 지남 ${late}건${rv ? `, 검토할 것 ${rv}건` : ""}` : null }, String(hot || c)))));
    const side = h("aside", { class: "pc-s" }, h("h1", {}, "정기점검"), h("div", { class: "who" }, S.me ? `${S.me.name} · ${T.title()}` : (PC.boot.user || {}).name || "로그인 전", (S.me && !S.as) || S.why === "team" ? h("button", { class: "bt", onclick: () => { leave(); TU.myTeam(); } }, "내 팀", S.todo ? h("i", {}, "허가 " + S.todo) : "") : ""),
      seg(nav, V.tab, (k) => { leave(); W.rid = ""; go(k); }),
      lead() && T.teams().length > 1 ? [h("div", { class: "lb" }, "보는 팀"), seg([[0, "전체"], ...T.teams().map((t) => [t, t + "팀"])], V.f, (k) => { leave(); V.f = k; draw(); })] : "",
      h("div", { class: "ft" }, S.mode === "live" ? h("div", { role: "status" }, S.msg ? `${S.msg}${n ? ` · 못 보낸 것 ${n}개` : ""}` : n ? `보내는 중 ${n}개` : S.at ? `맞춤 ${new Date(S.at).toTimeString().slice(0, 5)}` : "") : "", S.mode === "demo" ? h("button", { onclick: () => { leave(); W.rid = ""; V.f = 0; T.endDemo(); PREP.load(); } }, "연습 끝내기") : h("button", { onclick: () => { leave(); W.rid = ""; V.f = 0; T.demo("IL"); } }, "연습 자료로 해 보기")));
    const demo = S.mode === "demo" ? h("div", { class: "demo" }, "연습 (예시 자료 · 용역과 기성은 저장 안 됨)", h("select", { "aria-label": "보는 사람", onchange: (e) => { leave(); V.f = 0; T.demo(e.target.value); } }, T.ROLES.filter((r) => /^(I|HQ)/.test(r[0])).map(([k, t]) => h("option", { value: k, selected: S.me.id === k }, t)))) : "";
    W.rows = []; W.enter = null;
    const B = ok ? body() : V.tab === "rep" ? reps(none) : [h("div", { class: "mn" }, h("div", { class: "none" }, h("b", {}, none[0]), h("p", {}, none[1])))];
    return h("div", { class: "pc" }, side, h("div", { class: "pc-w" }, TU.asBar(), demo, h("div", { class: "pc-b" + (B[1] ? " two" : "") }, B)));
  }
  const hint = (t) => h("aside", { class: "dr" }, h("p", { class: "hint" }, t));

  // cols = [[열쇠, 제목, 칸(row), 순서 값(row), 모양]]   순서 값이 없으면 누를 수 없는 열
  function table(name, cols, rows, { sel, pick, foot, key = (r) => r.id }) {
    cols = cols.filter(Boolean); const st = P.sort[name] || ["", 1], c0 = cols.find((c) => c[0] === st[0] && c[3]);
    if (c0) { const v = (r) => c0[3](r), e = (x) => x == null || x === ""; rows = rows.slice().sort((a, b) => { const x = v(a), y = v(b); return e(x) || e(y) ? e(x) - e(y) : (typeof x === "number" ? x - y : String(x).localeCompare(String(y), "ko")) * st[1]; }); }
    W.rows = rows.map((r) => [key(r), () => pick(r)]);
    return h("section", { class: "cd tw", "data-keepx": name }, h("table", { class: "tb" }, h("thead", {}, h("tr", {}, cols.map(([k, t, , val, c]) => h("th", { class: c || "", "aria-sort": st[0] === k ? (st[1] > 0 ? "ascending" : "descending") : null }, val ? h("button", { onclick: () => keep({ sort: Object.assign({}, P.sort, { [name]: st[0] === k ? (st[1] > 0 ? [k, -1] : ["", 1]) : [k, 1] }) }) }, t + (st[0] === k ? (st[1] > 0 ? " ▲" : " ▼") : "")) : h("span", {}, t))))),
      h("tbody", {}, rows.map((r) => h("tr", { class: key(r) === sel ? "on" : "", "data-row": key(r), onclick: () => pick(r) }, cols.map(([, , cell, , c]) => h("td", { class: c || "" }, cell(r)))))), foot ? h("tfoot", {}, h("tr", {}, cols.map(([k, , , , c], i) => h("td", { class: c || "" }, i ? foot[k] || "" : foot._)))) : ""));
  }
  const find = (v, fn, ph) => h("input", { class: "in", type: "search", "data-f": "q", "aria-label": "찾기", placeholder: ph, title: "Ctrl+F", value: v, oninput: (e) => { if (!e.isComposing) fn(e.target.value); }, onchange: (e) => fn(e.target.value), oncompositionend: (e) => fn(e.target.value) });
  const none = (t) => h("section", { class: "cd emp" }, t);

  // ------------------------------------------------------------------ 보고서: 회차(납품 기한 · 단계) + 이 PC 의 보고서를 한 표에
  const RL = { todo: ["납품 전", (r) => !r.x || !r.x.data.del], me: ["내 보고서", (r) => r.x && !r.x.data.del && RF.me(r.x)], rv: ["검토할 것", (r) => r.x && !r.x.data.del && RF.rv(r.x)], late: ["7일 안", (r) => r.x && !r.x.data.del && RF.late(r.x)], none: ["PC 보고서 없음", (r) => !r.p && !r.x.data.del], end: ["납품 끝", (r) => r.x && r.x.data.del], all: ["전체", () => true] };
  function repRows() {
    const M = PREP.mine(), X = on() ? T.all("round").filter((x) => !x.sup && vis().includes(x.team)) : [], ids = new Set(X.map((x) => x.id)), out = [];
    for (const x of X) { const p = PREP.rep(x.id), q = p && (S.mode === "demo") === p.demo ? p : null; if (x.data.act || q) out.push({ id: x.id, x, p: q, s: jn(x), sub: T.rName(x.data), act: x.data.act || (q ? q.act : ""), left: T.left(x), who: who(x.data.au) }); }
    const other = on() ? new Set(T.all("round").map((x) => x.id)) : new Set();      // 다른 팀을 보고 있을 때 그 팀 것이 '직접 만든 것'으로 섞이지 않게
    for (const p of M) if (!ids.has(p.id) && !other.has(p.id)) out.push({ id: p.id, x: null, p, s: p.site, sub: [p.obj, p.r].filter(Boolean).join(" "), act: p.act, left: null, who: p.men[0] || "" });
    return out.sort((a, b) => (a.x && a.x.data.del ? 1 : 0) - (b.x && b.x.data.del ? 1 : 0) || (a.left ?? 9999) - (b.left ?? 9999) || String(b.act).localeCompare(a.act));
  }
  function reps(off) {
    const A = repRows(), w = W.rq.toLowerCase().split(/\s+/).filter(Boolean), hit = A.filter((r) => { const t = `${r.s} ${r.sub} ${r.who} ${r.p ? r.p.con : ""}`.toLowerCase(); return w.every((k) => t.includes(k)); });
    const K = on() ? ["todo", lead() ? "rv" : "me", "late", "none", "end", "all"] : [], f = K.includes(P.rf) ? P.rf : on() ? "todo" : "all", L = hit.filter(RL[f][1]), r0 = L.find((r) => r.id === W.rid);
    const stage = (r) => (!r.x ? h("span", { class: "mu" }, "용역에 없음") : r.x.data.del ? tag("납품 " + md(r.x.data.del), "g") : r.x.data.act ? tag(...STG[r.x.data.rep || 0]) : tag("조사 전", "w"));
    const main = h("main", { class: "mn" }, h("div", { class: "hd" }, h("h2", {}, "보고서"), find(W.rq, (v) => { W.rq = v; draw(); }, "현장, 공종, 작성자로 찾기"), h("span", { class: "sp" }), h("button", { class: "bt", onclick: PREP.box }, "보관함"), h("button", { class: "bt", onclick: PREP.receive, title: "어플의 [파일 만들기] › [PC 프로그램용 자료]. 이 창에 끌어다 놓아도 됩니다" }, "휴대폰 초안 받기"), h("button", { class: "bt p", onclick: PREP.pick }, "+ 새 보고서")),
      off ? h("div", { class: "nt" }, `${off[0]}. 보고서는 지금도 만들 수 있고, 팀 자료가 오면 납품 기한과 단계도 같이 보입니다.`) : chips(K.map((k) => [k, `${RL[k][0]} ${hit.filter(RL[k][1]).length}`]), f, (k) => keep({ rf: k })),
      !L.length ? none(A.length ? "해당하는 보고서가 없습니다." : "아직 보고서가 없습니다. [+ 새 보고서]로 만들거나, 휴대폰에서 만든 초안을 이 창에 끌어다 놓아 주세요.")
        : table("rep", [on() && ["due", "납품 기한", (r) => (r.left == null ? "" : h("div", { class: "row" }, dtag(r.left), h("span", { class: "mu" }, md(r.x.data.due)))), (r) => r.left], ["s", "현장", (r) => h("b", {}, r.s), (r) => r.s, "w"], lead() && ["team", "팀", (r) => (r.x ? ttag(r.x.team) : ""), (r) => (r.x ? r.x.team : null), "x2"], ["sub", "회차", (r) => r.sub, (r) => r.sub], ["act", "점검일", (r) => (r.act ? r.act.replace(/-/g, ".") : ""), (r) => r.act],
          on() && ["st", "단계", stage, (r) => (r.x ? (r.x.data.del ? 9 : r.x.data.act ? r.x.data.rep || 0 : -1) : null)], ["who", "작성자", (r) => r.who, (r) => r.who], ["pc", "PC 보고서", (r) => (r.p ? [PREP.state(r.p), r.p.open ? h("small", { class: "mu" }, " 창 열림") : ""] : h("span", { class: "mu" }, "없음")), (r) => (r.p ? r.p.miss.length : null)], ["sv", "고친 때", (r) => h("span", { class: "mu" }, r.p ? r.p.saved.slice(5).replace("-", ".") : ""), (r) => (r.p ? r.p.saved : ""), "x1"]],
        L, { sel: W.rid, pick: (r) => { if (W.rid !== r.id) W.F = null; W.rid = r.id; draw(); } }));
    W.enter = () => { if (r0) PREP.open(r0.id); };
    return [main, r0 ? repSide(r0) : hint("보고서를 고르면 여기에서 열고, 검토와 납품 단계를 바꿀 수 있습니다. 두 번 누르거나 Enter를 누르면 바로 열립니다.")];
  }
  function repSide(r) {
    const { x, p } = r; if (!W.F || W.F.id !== r.id) W.F = Object.assign({ id: r.id }, x ? repF(x) : {});
    const top = h("header", {}, h("div", { class: "g1" }, h("h2", {}, r.s || "현장 이름 없음"), h("span", { class: "mu" }, [r.sub, r.act ? "점검 " + mdw(r.act) : ""].filter(Boolean).join(" · "))), h("button", { class: "bt", onclick: () => { W.rid = ""; draw(); } }, "닫기"));
    let bd, ft = "";
    if (x && x.data.act) { const err = h("span", { class: "err", role: "alert" }), o = repBody(x.id, W.F, x, { close: () => { W.F = null; }, paint: draw, fail: (t) => { err.textContent = t; return false; } }), old = o.foot.filter((b) => b && b.textContent !== "닫기"); bd = o.body.slice(1); bd.unshift(o.body[0].firstChild); ft = old.length ? h("div", { class: "fo" }, err, old) : ""; }
    else bd = [PREP.body(r.id), x ? [h("div", { class: "nt" }, "아직 조사 완료 전인 회차입니다. 조사 완료로 바꾸면 납품 기한이 정해집니다."), h("button", { class: "bt", onclick: () => doneForm(x) }, "조사 완료로 바꾸기")] : h("div", { class: "mu" }, "용역관리에 없는 현장이라 납품 기한과 검토 단계는 없습니다.")];
    return h("aside", { class: "dr", "aria-label": r.s + " 보고서" }, top, h("div", { class: "in2", "data-keep": "r" + r.id }, bd, ft));
  }

  // ------------------------------------------------------------------ 용역관리
  function jobs() {
    const J = jobsIn(), A = J.map((j) => [j, T.stat(j)]), hit = A.filter(([j]) => found(j)), F = SF.map(([k, t, fn]) => [k, t, hit.filter(([j, s]) => fn(s, j))]).filter(([k, , X]) => k === "all" || X.length || k === Q.st), L = (F.find((x) => x[0] === Q.st) || F[0])[2], j0 = Q.pid && S.items.get(Q.pid);
    const pick = (j) => set({ pid: j.id, uid: "", drop: new Set() });
    const main = h("main", { class: "mn" }, h("div", { class: "hd" }, h("h2", {}, "용역관리"), find(Q.q, (v) => set({ q: v }), "현장, 회사, 담당자로 찾기"), chips([["list", "목록"], ["grid", "회차표"]], P.jv, (k) => keep({ jv: k })), h("span", { class: "sp" }), h("button", { class: "bt", disabled: !L.length, onclick: () => sheetOut(L) }, "엑셀로 저장"), h("button", { class: "bt p", onclick: () => jobForm() }, "+ 용역 등록")),
      J.length ? chips(F.map(([k, t, X]) => [k, `${t} ${X.length}`]), Q.st, (k) => set({ st: k })) : "",
      !J.length ? none("등록된 용역이 없습니다. [+ 용역 등록]으로 시작해 주세요.") : !L.length ? none("찾는 용역이 없습니다.") : P.jv === "grid" ? grid(L, pick)
        : table("job", [["s", "용역", (r) => h("b", {}, r.j.data.s), (r) => r.j.data.s, "w"], ["con", "회사", (r) => r.j.data.con || "", (r) => r.j.data.con, "x1"], lead() && ["team", "팀", (r) => ttag(r.j.team), (r) => r.j.team, "x2"], ["own", "담당자", (r) => who(r.j.data.own), (r) => who(r.j.data.own)], ["next", "다음 점검", (r) => h("span", { class: r.s.over ? "c-r" : "", style: r.s.over ? "color:var(--ci)" : "" }, nx(r.j, r.s)), (r) => (r.s.next ? r.s.next.data.plan : "")], ["due", "납품 기한", (r) => (r.s.due ? dtag(T.left(r.s.due)) : ""), (r) => (r.s.due ? T.left(r.s.due) : null)],
          ["go", "진행", (r) => h("div", { style: "min-width:170px", title: cnt(r.s) }, bar(r.s), h("small", { class: "mu" }, `조사 ${r.s.act} · 납품 ${r.s.dl} · 청구 ${r.s.cl} / ${r.s.q}`)), (r) => r.s.act / Math.max(1, r.s.q)], ["end", "끝나는 달", (r) => (r.j.data.b || "").replace("-", "."), (r) => r.j.data.b, "x1"], ["k", "계약금액", (r) => h("span", { class: "num" }, won(r.s.k)), (r) => r.s.k, "r"], ["st", "상태", (r) => tag(...r.s.st), (r) => r.s.st[0]]],
        L.map(([j, s]) => ({ id: j.id, j, s })), { sel: Q.pid, pick: (r) => pick(r.j), foot: { _: `${L.length}건`, k: h("span", { class: "num" }, won(T.sum(L, (x) => x[1].k))) } }));
    return [main, j0 && vis().includes(j0.team) ? projDrawer(j0) : hint(P.jv === "grid" ? "칸을 누르면 그 회차의 날짜와 사람을 정하거나 조사 완료로 바꿀 수 있습니다." : "용역을 고르면 여기에 회차별 진행과 연락처가 나옵니다.")];
  }
  // 회차표: 줄 = 용역의 점검 항목, 칸 = 1차 · 2차 …
  function grid(L, pick) {
    const R = L.map(([j, s]) => { const G = new Map(); for (const r of s.R) { const k = [r.data.l, r.data.t].filter(Boolean).join(" "); G.set(k, [...(G.get(k) || []), r]); } return [j, s, [...G]]; }), N = Math.max(1, ...R.flatMap(([, , G]) => G.map((g) => g[1].length)));
    W.rows = L.map(([j]) => [j.id, () => pick(j)]);
    return h("section", { class: "cd tw", "data-keepx": "grid" }, h("table", { class: "gx" }, h("thead", {}, h("tr", {}, h("th", { class: "s" }, "용역"), h("th", { class: "s2" }, "점검 항목"), Array.from({ length: N }, (_, i) => h("th", {}, `${i + 1}번째`)))),
      h("tbody", {}, R.map(([j, s, G]) => (G.length ? G : [["회차 없음", []]]).map(([k, A], i) => h("tr", { class: i ? "" : "j" }, i ? "" : h("td", { class: "s", rowspan: Math.max(1, G.length) }, h("button", { onclick: () => pick(j) }, j.data.s), h("small", { class: "mu" }, `${who(j.data.own)} · 계약 ${s.q}회`)), h("td", { class: "s2" }, k),
        Array.from({ length: N }, (_, n) => { const r = A[n]; if (!r) return h("td", {}); const [c, t] = rst(r), names = T.names(r.data.w).join(", "); return h("td", {}, h("button", { class: `rc c-${c}` + (Q.uid === r.id ? " on" : ""), title: [r.data.r, t, names].filter(Boolean).join(" · "), "aria-pressed": String(Q.uid === r.id), onclick: () => set({ pid: j.id, uid: r.id }) }, h("b", {}, r.data.r), h("span", {}, t))); })))))));
  }
  function sheetOut(L) {
    const f = [["용역", "회사", "팀", "담당자", "현장 주소", "시작", "끝", "계약금액", "계약 회수", "공종", "대상", "회차", "회당 금액(부가세 별도)", "예정일", "점검자", "조사일", "납품 기한", "보고서 단계", "납품일", "청구"]], q = (v) => (typeof v === "number" ? v : `"${String(v == null ? "" : v).replace(/^[=+\-@\t]/, "'$&").replace(/"/g, '""')}"`);
    for (const [j, s] of L) { const d = j.data, C = new Map(s.C.map((c) => [c.id, c.data.no])), a = [d.s, d.con, T.nameOf(j.team), who(d.own), d.addr, d.a, d.b, s.k, s.q]; for (const r of s.R.length ? s.R : [null]) { const e = r ? r.data : null; f.push([...a, ...(e ? [e.l, e.t, e.r, +e.pr || 0, e.plan, T.names(e.w).join(", "), e.act, e.act ? e.due : "", e.del ? "납품" : e.act ? STG[e.rep || 0][0] : "", e.del, e.cl && C.has(e.cl) ? `제${C.get(e.cl)}회` : ""] : [])]); } }
    csv(f.map((r) => r.map(q)), `용역회차_${T.today()}.csv`);
  }

  // ------------------------------------------------------------------ 기성관리
  function bills() {
    const J = jobsIn(), L = J.map((j) => [j, T.stat(j)]), hit = L.filter(([j]) => found(j)), U = unpaid(J), pct = (s) => (s.k ? Math.round((s.billed / s.k) * 100) : 0), j0 = Q.pid && S.items.get(Q.pid), both = lead() && !V.f, tot = (k) => won(T.sum(hit, (x) => x[1][k])), num = (v, c) => (v ? h("span", { class: "num" + (c ? " c-" + c : ""), style: c ? "color:var(--ci);font-weight:600" : "" }, won(v)) : h("span", { class: "mu" }, "-"));
    const card = (t, k, c) => h("section", { class: "cd" }, h("div", { class: "row" }, h("span", { class: "mu" }, t), h("b", { class: "num c-" + c }, won(T.sum(L, (x) => x[1][k])))), both ? h("p", { class: "num" }, T.teams().map((n) => `${n}팀 ${won(T.sum(L.filter((x) => x[0].team === n), (x) => x[1][k]))}`).join("  ·  ")) : "");
    const main = h("main", { class: "mn" }, h("div", { class: "hd" }, h("h2", {}, "기성관리"), Q.bv === "job" ? find(Q.q, (v) => set({ q: v }), "현장, 회사, 담당자로 찾기") : "", h("span", { class: "mu" }, "부가세 포함, 원"), h("span", { class: "sp" }), h("button", { class: "bt", onclick: () => CLAIM.corpSheet() }, "회사 정보 · 첨부 서류"), h("button", { class: "bt", disabled: !J.length, onclick: () => (Q.bv === "month" ? excelMonth(J) : excel(hit)) }, "엑셀로 저장")),
      h("div", { class: "mon" }, card("계약금액", "k", ""), card("청구할 것", "can", "a"), card("받을 돈", "rest", "r")),
      J.length ? chips([["job", "용역별"], ["late", `미입금 ${U.length}`], ["month", "월별 합계"]], Q.bv, (k) => set({ bv: k, pid: "" })) : "",
      !J.length ? none("등록된 용역이 없습니다. 용역관리에서 먼저 등록해 주세요.") : Q.bv === "late" ? lateView(U) : Q.bv === "month" ? h("div", { class: "mt2" }, monthView(J)) : !hit.length ? none("찾는 용역이 없습니다.")
        : table("bill", [["s", "용역", (r) => h("b", {}, r.j.data.s), (r) => r.j.data.s, "w"], ["con", "회사", (r) => r.j.data.con || "", (r) => r.j.data.con, "x1"], lead() && ["team", "팀", (r) => ttag(r.j.team), (r) => r.j.team, "x2"], ["own", "담당자", (r) => who(r.j.data.own), (r) => who(r.j.data.own)], ["k", "계약금액", (r) => num(r.s.k), (r) => r.s.k, "r"], ["billed", "청구 누계", (r) => num(r.s.billed), (r) => r.s.billed, "r"], ["pct", "기성률", (r) => h("span", { class: "num" }, pct(r.s) + "%"), (r) => pct(r.s), "r x2"], ["paid", "입금 누계", (r) => num(r.s.paid), (r) => r.s.paid, "r"], ["rest", "받을 돈", (r) => num(r.s.rest, "r"), (r) => r.s.rest, "r"], ["can", "청구할 금액", (r) => num(r.s.can, "a"), (r) => r.s.can, "r"]],
        hit.slice().sort((a, b) => b[1].can - a[1].can).map(([j, s]) => ({ id: j.id, j, s })), { sel: Q.pid, pick: (r) => set({ pid: r.j.id, uid: "", drop: new Set() }), foot: { _: `${hit.length}건`, k: tot("k"), billed: tot("billed"), paid: tot("paid"), rest: tot("rest"), can: tot("can") } }));
    return [main, j0 && vis().includes(j0.team) ? billDrawer(j0) : Q.bv === "month" ? "" : hint("용역을 고르면 청구할 회차를 골라 청구서를 만들고, 입금을 기록할 수 있습니다.")];
  }

  // ------------------------------------------------------------------ 키보드 · 끌어 놓기 · 시작
  document.addEventListener("keydown", (e) => {
    if (document.querySelector(".sh, .pr")) return;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "f") { const q = document.querySelector('[data-f="q"]'); if (q) { e.preventDefault(); q.focus(); q.select(); } return; }
    if (e.key === "Escape") { if (W.rid || Q.pid) { W.rid = ""; leave(); draw(); } return; }
    if (e.isComposing || /^(SELECT|TEXTAREA|BUTTON)$/.test(e.target.tagName) && e.key === "Enter" || /^(SELECT|TEXTAREA)$/.test(e.target.tagName) || (e.target.tagName === "INPUT" && e.target.dataset.f !== "q")) return;
    if (e.key === "Enter" && W.enter) { e.preventDefault(); W.enter(); }
    if ((e.key === "ArrowDown" || e.key === "ArrowUp") && W.rows.length) { e.preventDefault(); const i = W.rows.findIndex((r) => r[0] === (V.tab === "rep" ? W.rid : Q.pid)), n = i < 0 ? 0 : Math.min(W.rows.length - 1, Math.max(0, i + (e.key === "ArrowDown" ? 1 : -1))), id = W.rows[n][0]; W.rows[n][1](); const t = document.querySelector(`[data-row="${CSS.escape(id)}"]`); if (t) t.scrollIntoView({ block: "nearest" }); }
  });
  let ck = ["", 0]; document.addEventListener("click", (e) => { const t = V.tab === "rep" && e.target.closest("[data-row]"); if (!t) return; const now = Date.now(); if (ck[0] === t.dataset.row && now - ck[1] < 450) { ck = ["", 0]; PREP.open(t.dataset.row); } else ck = [t.dataset.row, now]; });      // 두 번 누르기 (누르면 표를 다시 그리므로 dblclick 을 못 씀)
  const file = (e) => [...(e.dataTransfer ? e.dataTransfer.items : [])].some((i) => i.kind === "file");
  document.addEventListener("dragover", (e) => { if (file(e)) { e.preventDefault(); if (!document.querySelector(".sh, .pr")) document.body.classList.add("drop"); } });
  document.addEventListener("dragleave", (e) => { if (!e.relatedTarget) document.body.classList.remove("drop"); });
  document.addEventListener("drop", async (e) => { const b = document.body.classList; if (!e.dataTransfer.files.length) return; e.preventDefault(); if (!b.contains("drop")) return; b.remove("drop"); for (const f of [...e.dataTransfer.files]) { if (/\.zip$/i.test(f.name)) await PREP.take(f); else TU.toast("어플에서 만든 .zip 자료를 놓아 주세요"); } });

  PREP.onload(draw);
  TU.mount({ title: "정기점검", dept: "I", tabs: [["rep", "보고서"], ["proj", "용역관리"], ["bill", "기성관리"]], frame, leave, render: (t) => (t === "rep" ? reps() : t === "proj" ? jobs() : bills()), back: () => CLAIM.back() });
  const load = () => PREP.load().catch((e) => TU.toast(e.message, 5000)); load(); PC.every(4000, () => PREP.load().catch(() => {})); addEventListener("focus", load);
  // 일정관리에서 눌러 들어온 자리: 자료가 오면 엶  {tab, job, round, rep, edit, shoot}
  const box = STR.inbox(), o = box && box.data; if (o) { const off = T.on(() => { if (S.mode === "none" || !S.items.size) return; off(); if (o.job) { Q.pid = o.job; Q.uid = o.round || ""; } if (o.rep || o.shoot) { W.rid = o.rep || o.shoot; P.rf = "all"; } go(o.rep || o.shoot ? "rep" : o.tab || (o.job ? "proj" : "rep")); if (o.edit) jobForm(S.items.get(o.job)); if (o.shoot) PREP.open(o.shoot); }); }
}
