// StrCAD 정기점검 — 용역관리 · 보고서 · 기성관리
//   (용역 등록 · 단계 바꾸기 · 청구 같은 창과 계산은 act.js 의 INSP. PC 와 같이 씀)
//   용역관리: 찾기 · 상태별 → 용역 표(휴대폰 = 카드) → 누르면 상세(회차별 진행)  → proj() · projDrawer()    용역 등록 · 고치기 → jobForm()
//            남은 회차 날짜 한 번에 잡기                              → planSheet()
//   보고서: 납품 기한이 가까운 순서 → 단계 바꾸기                      → rep() · repSheet()
//   기성관리: 계약 · 청구할 것 · 받을 돈 → 누르면 청구 · 입금            → bill() · billDrawer() · payForm()    오래된 미입금 → lateView()    월별 합계 → monthView()
//   청구서 문서(공문 · 내역서 · 첨부)는 claim.js 의 CLAIM.open()
//   현장 사진 보고서(촬영 → 사진 넣고 평가 → 초안 → 한글 · 워드)는 photo.js 의 PREP.open()
//   팀장은 위쪽 전체 / 1팀 / 2팀 … 버튼으로 거름 (TU.vis())
//   자료와 계산은 ../../js/team.js (T)
"use strict";

(() => {
  const { T, S, V, h, wide, won, md, mdw, tag, ttag, dtag, STG, chips, vis, go } = TU;
  const { Q, jn, who, set, jobsIn, team, bar, cnt, nx, open, cell, SF, found, projDrawer, jobForm, RF, repSheet, unpaid, lateView, monthView, billDrawer, excel, excelMonth, leave } = INSP;

  // ------------------------------------------------------------------ 용역관리
  // 찾는 글을 치는 동안: 입력칸은 그대로 두고 나머지만 바꿈 (다시 만들면 한글 조합이 끊김)
  function refind(m) { const n = proj(); for (const k of [".hd", ".fnd .chips"]) m.querySelector(k).replaceWith(n.querySelector(k)); while (m.lastChild !== m.querySelector(".fnd")) m.lastChild.remove(); while (n.querySelector(".fnd").nextSibling) m.append(n.querySelector(".fnd").nextSibling); }
  function proj() {
    const J = jobsIn(), A = J.map((j) => [j, T.stat(j)]), hit = A.filter(([j]) => found(j)), F = SF.map(([k, t, fn]) => [k, t, hit.filter(([j, s]) => fn(s, j))]).filter(([k, , X]) => k === "all" || X.length || k === Q.st), L = (F.find((x) => x[0] === Q.st) || F[0])[2];
    const find = !J.length ? "" : h("div", { class: "fnd" }, h("input", { class: "in", type: "search", "data-f": "q", "aria-label": "용역 찾기", placeholder: "현장 이름, 회사, 담당자로 찾기", value: Q.q, oninput: (e) => { Q.q = e.target.value; refind(e.target.closest("main")); } }), chips(F.map(([k, t, X]) => [k, `${t} ${X.length}`]), Q.st, (k) => set({ st: k })));
    const hd = h("div", { class: "hd" }, h("h2", {}, L.length < J.length ? `용역 ${L.length} / ${J.length}건` : `용역 ${J.length}건`), wide() ? h("span", { class: "mu" }, "용역을 누르면 상세가 열립니다.") : "", h("span", { class: "sp" }), h("button", { class: "bt p", onclick: () => jobForm() }, "+ 용역 등록"));
    const w = S.me.lead ? [20, 8, 8, 10, 10, 21, 13, 10] : [23, 0, 9, 11, 11, 22, 14, 10], th = ["용역", "팀", "담당자", "다음 점검", "납품 기한", "진행", "계약금액(원)", "상태"];
    const none = h("section", { class: "cd emp" }, "등록된 용역이 없습니다. [+ 용역 등록]으로 시작해 주세요.");
    const body = !J.length ? none : !L.length ? h("section", { class: "cd emp" }, "찾는 용역이 없습니다. ", h("button", { class: "bt", onclick: () => set({ q: "", st: "all" }) }, "모두 보기")) : wide() ? h("section", { class: "cd" }, h("table", { class: "tb" }, h("thead", {}, h("tr", {}, th.map((t, i) => (w[i] ? h("th", { style: `width:${w[i]}%`, class: i === 6 ? "r" : "" }, t) : "")))),
      h("tbody", {}, L.map(([j, s]) => h("tr", { class: Q.pid === j.id ? "on" : "", onclick: open(j) }, h("td", {}, cell(j)), S.me.lead ? h("td", {}, ttag(j.team)) : "", h("td", {}, who(j.data.own)), h("td", { class: s.over ? "c-r" : "", style: s.over ? "color:var(--ci)" : "" }, nx(j, s)), h("td", {}, dtag(s.due ? T.left(s.due) : null)), h("td", {}, bar(s), h("span", { class: "mu el", style: "display:block" }, cnt(s))), h("td", { class: "r num" }, won(s.k)), h("td", {}, tag(...s.st)))))))
      : h("section", { class: "cd" }, L.map(([j, s]) => h("button", { class: "cl", onclick: open(j) }, h("div", { class: "row" }, h("div", { class: "g1" }, h("b", { class: "el" }, j.data.s), h("small", { class: "mu el" }, `${who(j.data.own)} · 다음 점검 ${nx(j, s)}`)), h("div", { style: "display:grid;gap:4px;justify-items:end" }, team(j.team), tag(...s.st))), bar(s), h("small", { class: "mu" }, cnt(s)))));
    return h("main", { class: "mn" }, hd, find, body, L.length ? h("div", { class: "lg" }, "진행 막대", [["청구", "#1E3A8A"], ["납품", "#4F7DEB"], ["조사", "#E9A23B"]].map(([t, c]) => h("span", {}, h("i", { style: "background:" + c }), t))) : "");
  }

  // ------------------------------------------------------------------ 보고서
  function rep() {
    const lead = S.me.lead, A = T.reports(vis()), K = lead ? [["all", "전체"], ["rv", "검토할 것"], ["late", "7일 안"]] : [["all", "우리 팀"], ["me", "내 보고서"], ["late", "7일 안"]]; if (!K.some((k) => k[0] === Q.rf)) Q.rf = "all";
    const L = A.filter(RF[Q.rf]), act = (x) => (x.data.rep === 2 ? (lead ? "검토하기" : "검토 기다림") : lead ? "상세 보기" : ["보고서 쓰기", "이어서 쓰기", "", "납품 확인"][x.data.rep || 0]), hot = (x) => (lead ? x.data.rep === 2 : T.isMe(x.data.au) && T.left(x) <= 0 && x.data.rep !== 2), op = (x) => () => repSheet(x.id);
    const body = !L.length ? h("section", { class: "cd emp" }, A.length ? "해당하는 보고서가 없습니다." : "납품할 보고서가 없습니다. 용역 상세에서 [조사 완료]를 누르면 여기에 나옵니다.") : wide() ? h("section", { class: "cd" }, h("table", { class: "tb" }, h("thead", {}, h("tr", {}, [[17, "납품 기한"], [25, "용역"], [22, "회차"], [11, "단계"], [10, "작성자"], [15, "할 일"]].map(([w, t]) => h("th", { style: `width:${w}%` }, t)))),
      h("tbody", {}, L.map((x) => h("tr", { onclick: op(x) }, h("td", {}, h("div", { class: "row" }, dtag(T.left(x)), h("span", { class: "mu" }, md(x.data.due) + "까지"))), h("td", {}, h("div", { class: "row" }, h("b", { class: "el" }, jn(x)), team(x.team))), h("td", {}, T.rName(x.data)), h("td", {}, tag(...STG[x.data.rep || 0])), h("td", {}, who(x.data.au)), h("td", {}, h("button", { class: "bt" + (hot(x) ? " p" : ""), style: "width:124px" }, act(x))))))))
      : h("section", { class: "cd" }, L.map((x) => h("button", { class: "cl", onclick: op(x) }, h("div", { class: "row", style: "margin-bottom:4px" }, dtag(T.left(x)), team(x.team), h("span", { class: "sp" }), tag(...STG[x.data.rep || 0])), h("b", { class: "el" }, jn(x)), h("small", { class: "mu" }, `${T.rName(x.data)} · ${who(x.data.au)}`))));
    return h("main", { class: "mn" }, h("div", { class: "hd" }, h("h2", {}, "기한이 가까운 순서"), chips(K.map(([k, t]) => [k, `${t} ${A.filter(RF[k]).length}`]), Q.rf, (k) => set({ rf: k }))), body);
  }

  // ------------------------------------------------------------------ 기성관리
  function bill() {
    const J = jobsIn(), L = J.map((j) => [j, T.stat(j)]).sort((a, b) => b[1].can - a[1].can), pct = (s) => (s.k ? Math.round((s.billed / s.k) * 100) : 0), g = (s) => h("div", { class: "row" }, h("div", { class: "pb g1" }, h("i", { style: `width:${Math.min(100, pct(s))}%;background:var(--accent)` })), h("span", { class: "num", style: "width:42px;text-align:right;font-size:14px" }, pct(s) + "%"));
    const U = unpaid(J), both = S.me.lead && !V.f, box = (t, k, c) => h("section", { class: "cd" }, h("div", { class: "row" }, h("span", { class: "mu" }, t), h("b", { class: "num c-" + c }, won(T.sum(L, (x) => x[1][k])))), both ? h("p", { class: "num" }, T.teams().map((n) => `${n}팀 ${won(T.sum(L.filter((x) => x[0].team === n), (x) => x[1][k]))}`).join("  ·  ")) : "");
    const m = (n, c) => (n ? h("b", { class: "num c-" + c, style: "color:var(--ci)" }, won(n)) : h("span", { class: "mu" }, "없음")), w = S.me.lead ? [21, 8, 9, 13, 12, 15, 11, 11] : [25, 0, 10, 13, 13, 16, 11, 12];
    return h("main", { class: "mn" }, h("div", { class: "hd" }, h("h2", {}, "기성관리"), h("span", { class: "mu" }, "부가세 포함 · 원"), h("span", { class: "sp" }), h("button", { class: "bt", onclick: () => CLAIM.corpSheet() }, "회사 정보 · 서류"), h("button", { class: "bt", onclick: () => (Q.bv === "month" ? excelMonth(J) : excel(L)) }, "엑셀로 저장")),
      h("div", { class: "mon" }, box("계약금액", "k", ""), box("청구할 것", "can", "a"), box("받을 돈", "rest", "r")),
      J.length ? chips([["job", "용역별"], ["late", `오래된 미입금 ${U.filter((x) => x.n >= 30).length}`], ["month", "월별 합계"]], Q.bv, (k) => set({ bv: k, pid: "" })) : "",
      J.length && Q.bv === "late" ? lateView(U) : J.length && Q.bv === "month" ? monthView(J) : !J.length ? h("section", { class: "cd emp" }, "등록된 용역이 없습니다.") : wide() ? h("section", { class: "cd" }, h("table", { class: "tb" }, h("thead", {}, h("tr", {}, ["용역", "팀", "담당자", "계약금액", "청구 누계", "기성률", "받을 돈", "청구할 금액"].map((t, i) => (w[i] ? h("th", { style: `width:${w[i]}%`, class: [3, 4, 6, 7].includes(i) ? "r" : "" }, t) : "")))),
        h("tbody", {}, L.map(([j, s]) => h("tr", { class: Q.pid === j.id ? "on" : "", onclick: open(j) }, h("td", {}, cell(j)), S.me.lead ? h("td", {}, ttag(j.team)) : "", h("td", {}, who(j.data.own)), h("td", { class: "r num" }, won(s.k)), h("td", { class: "r num" }, won(s.billed)), h("td", {}, g(s)), h("td", { class: "r" }, m(s.rest, "r")), h("td", { class: "r" }, m(s.can, "a")))))))
        : h("section", { class: "cd" }, L.map(([j, s]) => h("button", { class: "cl", onclick: open(j) }, h("div", { class: "row", style: "margin-bottom:6px" }, h("b", { class: "g1 el" }, j.data.s), team(j.team)), g(s), h("div", { class: "row", style: "justify-content:space-between;margin-top:4px;font-size:14px" }, h("span", {}, "청구할 ", m(s.can, "a")), h("span", {}, "받을 돈 ", m(s.rest, "r")))))));
  }

  TU.mount({ title: "정기점검", dept: "I", tabs: [["proj", "용역관리"], ["rep", "보고서"], ["bill", "기성관리"]], filter: true, leave,
    render: (t) => { const j = Q.pid && S.items.get(Q.pid), d = j && vis().includes(j.team); return [t === "proj" ? proj() : t === "rep" ? rep() : bill(), d && t === "proj" ? projDrawer(j) : d && t === "bill" ? billDrawer(j) : ""]; },
    back: () => { if (PREP.back() || CLAIM.back()) return true; if (Q.pid) { set({ pid: "", uid: "" }); return true; } if (V.tab !== "proj") { go("proj"); return true; } return false; } });
  // 일정관리에서 눌러 들어온 자리
  const box = STR.inbox(), o = box && box.data; if (o && S.mode !== "none") { if (o.job) { Q.pid = o.job; Q.uid = o.round || ""; } go(o.tab || "proj"); if (o.rep) repSheet(o.rep); if (o.edit) jobForm(S.items.get(o.job)); if (o.shoot) PREP.open(o.shoot, true); }
})();
