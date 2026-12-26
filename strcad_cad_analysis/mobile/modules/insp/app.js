// StrCAD 정기점검 — 용역관리 · 보고서 · 기성관리
//   용역관리: 찾기 · 상태별 → 용역 표(휴대폰 = 카드) → 누르면 상세(회차별 진행)  → proj() · projDrawer()    용역 등록 · 고치기 → jobForm()
//            남은 회차 날짜 한 번에 잡기                              → planSheet()
//   보고서: 납품 기한이 가까운 순서 → 단계 바꾸기                      → rep() · repSheet()
//   기성관리: 계약 · 청구할 것 · 받을 돈 → 누르면 청구 · 입금            → bill() · billDrawer() · payForm()    오래된 미입금 → lateView()    월별 합계 → monthView()
//   청구서 문서(공문 · 내역서 · 첨부)는 claim.js 의 CLAIM.open()
//   현장 사진 보고서(촬영 → 사진 넣고 평가 → 초안 → 한글 · 워드)는 photo.js 의 PREP.open()
//   팀장은 위쪽 전체 / 1팀 / 2팀 버튼으로 거름 (TU.vis())
//   자료와 계산은 ../../js/team.js (T)
"use strict";

(() => {
  const { T, S, V, h, wide, won, md, mdw, tag, ttag, dtag, STG, chips, can, toast, vis, go, draw, sheet, field, group, input, ok, opt, ck, schedule, busy, callBtn, mapBtn } = TU;
  const Q = { pid: "", uid: "", rf: "all", drop: new Set(), q: "", st: "all", bv: "job", y: 0 };      // 연 용역 · 고른 회차 · 보고서 거르기 · 청구에서 뺀 회차 · 용역 찾는 글 · 용역 상태 · 기성 보기 · 월별 합계의 해
  const jn = (x) => (T.jobOf(x) || { data: {} }).data.s || "", who = (w) => (w || [])[1] || "미정", set = (o) => { Object.assign(Q, o); draw(); };
  const jobsIn = () => T.jobs(vis()), team = (t) => (S.me.lead ? ttag(t) : "");

  // ------------------------------------------------------------------ 용역관리
  function bar(s) { const q = Math.max(s.q, s.act, 1), w = (n) => `width:${(Math.max(0, n) / q) * 100}%`; return h("div", { class: "pb", "aria-hidden": "true" }, h("i", { class: "b3", style: w(s.cl) }), h("i", { class: "b2", style: w(s.dl - s.cl) }), h("i", { class: "b1", style: w(s.act - s.dl) })); }
  const cnt = (s) => `계약 ${s.q} · 조사 ${s.act} · 납품 ${s.dl} · 청구 ${s.cl}`, nx = (j, s) => (j.data.stop ? "중지" : s.next ? mdw(s.next.data.plan) : "미정");
  const open = (j) => () => set({ pid: Q.pid === j.id ? "" : j.id, uid: "", drop: new Set() });
  const cell = (j) => h("button", { class: "nm", "aria-label": j.data.s + " 상세 열기" }, h("b", {}, j.data.s), h("small", { class: "mu" }, j.data.con || "\u00a0"));
  // 상태로 거르기. '날짜 미정' = 남은 회차가 있는데 다음 날짜가 없는 용역
  const SF = [["all", "전체", () => true], ["late", "기한 지남", (s) => s.st[0] === "기한 지남"], ["date", "날짜 미정", (s, j) => !j.data.stop && !s.next && s.act < s.R.length], ["go", "진행 중", (s) => s.st[0] === "진행 중" || /초과/.test(s.st[0])], ["new", "새 용역", (s) => s.st[0] === "새 용역"], ["end", "납품 끝", (s) => s.st[0] === "납품 끝"], ["stop", "공사 중지", (s) => s.st[0] === "공사 중지"]];
  const flat = (t) => String(t || "").toLowerCase().replace(/\s+/g, "");
  // 용역 이름 · 회사 · 주소 · 담당자 · 연락처 이름에서 찾음 (띄어쓰기는 안 따짐, 낱말이 여럿이면 모두 들어 있는 것)
  const found = (j) => { const t = flat([j.data.s, j.data.con, j.data.addr, who(j.data.own), ...(j.data.ct || []).flat()].join("|")); return Q.q.split(/\s+/).filter(Boolean).every((w) => t.includes(flat(w))); };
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
  const rst = (x) => { const d = x.data, l = T.left(x); return l != null && l < 0 ? ["r", "기한 지남"] : d.cl ? ["a", "청구"] : d.del ? ["g", "납품 " + md(d.del)] : d.act ? ["y", "조사 " + md(d.act)] : d.plan ? ["n", "예정 " + md(d.plan)] : ["w", "날짜 미정"]; };
  const head = (j, s) => h("header", {}, h("div", { class: "g1" }, h("div", { class: "row wrap" }, ttag(j.team), tag(...s.st)), h("h2", {}, j.data.s), h("span", { class: "mu" }, [j.data.con, "담당 " + who(j.data.own)].filter(Boolean).join(" · "))), h("button", { class: "bt", onclick: () => set({ pid: "", uid: "" }) }, "닫기"));
  function projDrawer(j) {
    const s = T.stat(j), x = s.R.find((r) => r.id === Q.uid), g = new Map(); for (const r of s.R) { const k = r.data.l + "|" + (r.data.t || ""); if (!g.has(k)) g.set(k, []); g.get(k).push(r); }
    const k = (a, b) => h("div", {}, h("span", { class: "mu" }, a), h("b", {}, String(b)));
    const sel = x ? h("section", { class: "cd sel" }, h("b", {}, T.rName(x.data)), h("div", { style: "margin:2px 0 9px;font-size:14px" }, [x.data.act ? "조사 " + mdw(x.data.act) : x.data.plan ? "예정 " + mdw(x.data.plan) + (x.data.tm ? " " + x.data.tm : "") : "날짜 미정", T.names(x.data.w).join(", ") || "사람 미정", x.data.act && !x.data.del ? "납품 기한 " + mdw(x.data.due) : ""].filter(Boolean).join(" · ")),
      h("div", { class: "row wrap" }, !x.data.act ? [h("button", { class: "bt", onclick: () => schedule({ round: x.id }) }, "날짜 · 사람 정하기"), photoBtn(x), h("button", { class: "bt p", onclick: () => doneForm(x) }, "조사 완료"), h("button", { class: "bt x", onclick: () => { if (can() && confirm(`${T.rName(x.data)} 회차를 지울까요?`)) { Q.uid = ""; T.del(x.id); } } }, "회차 지우기")]
        : [h("button", { class: "bt p", onclick: () => repSheet(x.id) }, x.data.del ? "보고서 보기" : "보고서 단계 바꾸기"), x.data.del ? "" : photoBtn(x), !x.data.del ? h("button", { class: "bt", onclick: () => doneForm(x) }, "조사일 고치기") : "", !x.data.del && !x.data.rep ? h("button", { class: "bt x", onclick: () => { if (can() && confirm("조사 완료를 취소하고 예정으로 돌릴까요?")) T.edit(x.id, { data: { act: "", due: "", rep: 0 } }); } }, "조사 완료 취소") : ""])) : "";
    return h("aside", { class: "dr", "aria-label": j.data.s + " 상세" }, head(j, s), h("div", { class: "in2", "data-keep": "p" + j.id },
      h("div", { class: "kp" }, k("계약", s.q), k("조사", s.act), k("납품", s.dl), k("청구", s.cl)),
      h("div", { class: "row" }, h("span", { class: "mu" }, `기간 ${(j.data.a || "").replace("-", ".")} ~ ${(j.data.b || "").replace("-", ".")}`), h("span", { class: "sp" }), h("b", {}, `계약 ${won(s.k)}원`)),
      sel || h("div", { class: "mu" }, "회차를 누르면 날짜를 정하거나 조사 완료로 바꿀 수 있습니다."),
      h("section", { class: "cd" }, h("h3", {}, "회차별 진행", h("span", { class: "sp" }), s.R.some((r) => !r.data.act) && !j.data.stop ? h("button", { class: "bt", onclick: () => planSheet(j) }, "날짜 한 번에 잡기") : ""), [...g].map(([key, L]) => h("div", { class: "ln" }, h("div", { class: "row", style: "margin-bottom:5px" }, h("b", {}, L[0].data.l), h("span", { class: "mu" }, L[0].data.t || ""), h("span", { class: "sp" }), h("button", { class: "bt", "aria-label": `${L[0].data.l} ${L[0].data.t || ""} 회차 더하기`, onclick: () => addRound(j, L) }, "+ 회차")), h("div", { class: "row wrap" }, L.map((r) => { const [c, t] = rst(r); return h("button", { class: `rc c-${c}` + (Q.uid === r.id ? " on" : ""), "aria-pressed": String(Q.uid === r.id), onclick: () => set({ uid: Q.uid === r.id ? "" : r.id }) }, h("b", {}, r.data.r), h("span", {}, t)); })))), g.size ? "" : h("div", { class: "emp" }, "회차가 없습니다. [용역 고치기]에서 점검 항목을 더해 주세요.")),
      j.data.addr ? h("section", { class: "cd" }, h("div", { class: "it" }, h("span", { class: "g1" }, h("small", {}, "현장 주소"), h("b", {}, j.data.addr)), mapBtn(j.data.addr))) : "",
      (j.data.ct || []).length ? h("section", { class: "cd" }, h("h3", {}, "현장 연락처"), j.data.ct.map((c) => h("div", { class: "it" }, h("span", { class: "g1" }, h("b", {}, c[1]), h("small", {}, c[0])), c[2] ? h("a", { class: "bt", style: "display:flex;align-items:center;text-decoration:none;color:inherit", href: "tel:" + String(c[2]).replace(/[^\d+]/g, "") }, c[2]) : ""))) : "",
      j.data.memo ? h("section", { class: "cd" }, h("h3", {}, "메모"), h("div", { class: "emp", style: "white-space:pre-wrap;color:inherit" }, j.data.memo)) : "",
      h("div", { class: "row wrap" }, h("button", { class: "bt", onclick: () => jobForm(j) }, "용역 고치기"), h("button", { class: "bt", onclick: () => { if (can()) T.edit(j.id, { data: { stop: !j.data.stop } }); } }, j.data.stop ? "공사 다시 시작" : "공사 중지"), S.me.lead ? h("button", { class: "bt x", onclick: () => { if (can() && confirm(`'${j.data.s}' 용역을 지울까요?\n회차 ${s.R.length}개와 청구 ${s.C.length}건도 함께 지워지고 되돌릴 수 없습니다.`)) { Q.pid = ""; T.del(j.id); toast("용역을 지웠습니다"); } } }, "용역 지우기") : "")));
  }
  const photoBtn = (x) => (IFORM.of(x.data.l) ? h("button", { class: "bt", onclick: () => PREP.open(x.id) }, "현장 사진 · 보고서") : "");
  function addRound(j, L) { if (!can()) return; const last = L[L.length - 1].data, i = Math.max(...T.rounds(j.id).map((x) => x.data.i || 0)) + 1; const [id] = T.put({ kind: "round", team: j.team, job: j.id, data: blank(last.l, last.t, `${L.length + 1}차`, last.pr, i, j.data.own) }); set({ uid: id }); toast("회차를 더했습니다"); }
  const blank = (l, t, r, pr, i, own) => ({ i, l, t, r, pr: +pr || 0, plan: "", tm: "종일", w: [], act: "", due: "", rep: 0, note: "", link: "", del: "", au: own || [], cl: "" });
  // 날짜 한 번에 잡기: 첫 날짜 + 간격 → 남은 회차에 차례로. 쉬는 날이면 다음 평일로. 줄마다 고칠 수 있음
  const EVERY = [["1w", "매주"], ["2w", "2주마다"], ["1m", "매월"], ["2m", "2개월마다"], ["3m", "3개월마다"], ["n", "직접"]];
  function planSheet(j) {
    if (!can()) return; const G = new Map(); for (const r of T.rounds(j.id)) if (!r.data.act) { const k = [r.data.l, r.data.t].filter(Boolean).join(" "); if (!G.has(k)) G.set(k, []); G.get(k).push(r); }
    const T0 = T.today(), own = T.staff(0).some((p) => p.id === (j.data.own || [])[0]) ? [j.data.own] : [], F = { g: G.size > 1 ? "" : [...G.keys()][0], d: T0, ev: "1m", n: "30", tm: "종일", w: own.slice(), over: false, skip: true, my: {} };
    const pick = () => [...G].filter(([k]) => !F.g || k === F.g).map(([k, L]) => [k, L.filter((r) => F.over || !r.data.plan)]).filter((x) => x[1].length);
    const nth = (i) => { const [, n, u] = /^(\d*)(\w)$/.exec(F.ev); let d = u === "w" ? T.addDay(F.d, 7 * n * i) : u === "m" ? T.addMonth(F.d, n * i) : T.addDay(F.d, Math.max(1, +F.n || 1) * i); while (F.skip && T.rest(d)) d = T.addDay(d, 1); return d; };
    sheet("회차 날짜 한 번에 잡기", ({ close, paint, fail }) => {
      const P = pick(), all = P.flatMap((x) => x[1]), had = [...G].filter(([k]) => !F.g || k === F.g).flatMap((x) => x[1]).filter((r) => r.data.plan).length, reset = () => { F.my = {}; paint(); }, end = j.data.b || "";
      const row = (r, i) => { const d = F.my[r.id] || nth(i), B = F.w.map((p) => [p[1], busy(p[0], d, r.id)]).filter((x) => x[1]), note = [T.holiday(d) || (T.rest(d) ? "주말" : ""), end && d.slice(0, 7) > end ? "계약 기간 뒤" : "", ...B.map(([n, t]) => `${n} ${t}`)].filter(Boolean).join(" · "); r.nd = d;
        return h("div", { class: "it pl" }, h("span", { class: "g1" }, h("b", {}, r.data.r), h("small", { class: note ? "c-r" : "", style: note ? "color:var(--ci)" : "" }, note || `${TU.wd(d)}요일`)), h("input", { class: "in", type: "date", "aria-label": r.data.r + " 날짜", value: d, onchange: (e) => { if (e.target.value) { F.my[r.id] = e.target.value; paint(); } } })); };
      return { body: [h("b", { style: "font-size:17px" }, j.data.s),
        G.size > 1 ? group("어느 점검인가요", chips([["", "모두 같은 날짜로"], ...[...G.keys()].map((k) => [k, k])], F.g, (k) => { F.g = k; reset(); })) : "",
        h("div", { class: "g2 one" }, field("첫 날짜", h("input", { class: "in", type: "date", value: F.d, onchange: (e) => { if (e.target.value) { F.d = e.target.value; reset(); } } })), F.ev === "n" ? field("며칠마다", h("input", { class: "in", type: "number", inputmode: "numeric", min: 1, max: 365, value: F.n, onchange: (e) => { F.n = e.target.value; reset(); } })) : ""),
        group("간격", chips(EVERY, F.ev, (k) => { F.ev = k; reset(); })), group("시간", chips(["종일", "오전", "오후"].map((x) => [x, x]), F.tm, (k) => { F.tm = k; paint(); })),
        group("누가 가나요 (비우면 나중에 정함)", h("div", { class: "ops" }, T.staff(j.team).map((p) => { const on = F.w.some((x) => x[0] === p.id); return opt(on, () => { F.w = on ? F.w.filter((x) => x[0] !== p.id) : [...F.w, [p.id, p.name]]; paint(); }, ck(on), h("b", { class: "g1 el" }, p.name)); }))),
        h("div", { class: "ops" }, opt(F.skip, () => { F.skip = !F.skip; reset(); }, ck(F.skip), "주말과 공휴일이면 다음 평일로"), had ? opt(F.over, () => { F.over = !F.over; reset(); }, ck(F.over), `이미 정한 ${had}회도 다시 잡기`) : ""),
        all.length ? group(`이렇게 들어갑니다 (${all.length}회)`, P.map(([k, L]) => h("section", { class: "cd", style: "margin-bottom:8px" }, h("h3", {}, k), L.map(row)))) : h("div", { class: "nt" }, "날짜를 정할 회차가 없습니다.")],
        foot: [h("button", { class: "bt", onclick: close }, "취소"), all.length ? ok(`${all.length}회 날짜 넣기`) : ""],
        submit: () => { if (!all.length) return; if (all.some((r) => r.nd < T0) && !confirm("지난 날짜가 있습니다. 그대로 넣을까요?")) return; const was = all.map((r) => ({ id: r.id, kind: "round", team: r.team, job: r.job, data: S.items.get(r.id).data })); close(); T.put(all.map((r) => ({ id: r.id, kind: "round", team: r.team, job: r.job, data: Object.assign({}, S.items.get(r.id).data, { plan: r.nd, tm: F.tm }, F.w.length ? { w: F.w } : {}) }))); TU.undo(`${all.length}회 날짜를 넣었습니다`, () => T.put(was)); } };
    });
  }
  // 조사 완료: 조사일 · 납품 기한(조사일에서 1개월 뒤, 고칠 수 있음) · 보고서 쓸 사람
  function doneForm(x) {
    if (!can()) return; const d = x.data, T0 = T.today(), F = { act: d.act || (d.plan && d.plan < T0 ? d.plan : T0), au: d.au && d.au[0] ? d.au : (d.w || [])[0] || [] }; F.due = d.due || T.addMonth(F.act, 1);
    sheet("조사 완료", ({ close, paint, fail }) => ({
      body: [h("div", {}, h("b", { style: "display:block;font-size:17px" }, jn(x)), T.rName(d)), h("div", { class: "g2 one" }, field("조사한 날", h("input", { class: "in", type: "date", max: T0, value: F.act, onchange: (e) => { if (e.target.value) { F.act = e.target.value; F.due = T.addMonth(F.act, 1); paint(); } } })), field("보고서 납품 기한 (조사일에서 1개월 뒤)", input(F, "due", { type: "date" }))),
        group("보고서 쓸 사람", chips(T.staff(x.team).map((p) => [p.id, p.name]), F.au[0], (k) => { F.au = [k, T.staff(0).find((p) => p.id === k).name]; paint(); }))],
      foot: [h("button", { class: "bt", onclick: close }, "취소"), ok("조사 완료로 바꾸기")],
      submit: () => { if (!F.act || F.act > T0) return fail("조사한 날을 확인해 주세요"); if (!F.due || F.due < F.act) return fail("납품 기한을 확인해 주세요"); if (!F.au[0]) return fail("보고서 쓸 사람을 골라 주세요"); close(); T.edit(x.id, { data: { act: F.act, plan: d.plan || F.act, due: F.due, au: F.au } }); toast("조사 완료로 바꿨습니다. 보고서 목록에 나옵니다"); } }));
  }

  // ------------------------------------------------------------------ 용역 등록 · 고치기
  function jobForm(j) {
    if (!can()) return;
    const d = j ? j.data : {}, own0 = d.own || (S.me.lead ? [] : [S.me.id, S.me.name]), F = { s: d.s || "", con: d.con || "", a: d.a || T.today().slice(0, 7), b: d.b || "", k: d.k || "", q: d.q || "", memo: d.memo || "", addr: d.addr || "", own: own0, team: j ? j.team : vis()[0], ct: (d.ct || []).map((c) => ({ co: c[0], nm: c[1], tel: c[2] })), L: j ? [] : [{ l: "", t: "", n: "", pr: "" }], kSet: !!j };
    if (!F.ct.length) F.ct.push({ co: "", nm: "", tel: "" });
    const num = (v) => +String(v).replace(/[^\d]/g, "") || 0, lines = () => F.L.filter((x) => x.l.trim()), auto = () => T.vat(T.sum(lines(), (x) => num(x.n) * num(x.pr))), KIND = ["건축물", "굴착공사", "흙막이 지보공", "거푸집/동바리", "비계", "타워크레인", "천공기", "항타 및 항발기", "갱폼"];
    sheet(j ? "용역 고치기" : "용역 등록", ({ close, paint, fail }) => {
      const kIn = h("input", { class: "in num", inputmode: "numeric", value: F.k ? won(F.k) : "", oninput: (e) => { F.k = num(e.target.value); F.kSet = !!F.k; }, onblur: (e) => { e.target.value = F.k ? won(F.k) : ""; } });
      const re = () => { if (!F.kSet) { F.k = auto(); kIn.value = F.k ? won(F.k) : ""; } };
      const li = (x, k, lb, a) => input(x, k, Object.assign({ "aria-label": lb, placeholder: lb, maxlength: 40, onchange: re }, a));
      return {
        body: [h("div", { class: "g2 one" }, field("용역(현장) 이름", input(F, "s", { maxlength: 80, required: true })), field("계약한 회사", input(F, "con", { maxlength: 80 }))), field("현장 주소 (길찾기와 보고서에 씁니다)", input(F, "addr", { maxlength: 120, placeholder: "예: 서울특별시 중구 세종대로 110" })),
          S.me.lead ? group("맡은 팀", chips([[1, T.nameOf(1)], [2, T.nameOf(2)]], F.team, (k) => { F.team = k; F.own = []; paint(); })) : "",
          group("담당자", T.staff(F.team).length ? chips(T.staff(F.team).map((p) => [p.id, p.name]), F.own[0], (k) => { F.own = [k, T.staff(0).find((p) => p.id === k).name]; paint(); }) : h("div", { class: "nt" }, "이 팀에 정해진 직원이 없습니다.")),
          h("div", { class: "g2" }, field("시작", input(F, "a", { type: "month" })), field("끝", input(F, "b", { type: "month" }))),
          group(j ? "점검 항목 더하기 (이미 있는 회차는 그대로 둡니다)" : "점검 항목 (회당 금액은 부가세 별도)", F.L.map((x, i) => h("div", { class: "lnf" }, li(x, "l", "공종", { list: "kinds" }), li(x, "t", "대상 (예: 1호기)"), li(x, "n", "회수", { inputmode: "numeric" }), li(x, "pr", "회당 금액", { inputmode: "numeric", onblur: (e) => { x.pr = num(x.pr) || ""; e.target.value = x.pr ? won(x.pr) : ""; } }), h("button", { class: "bt x", "aria-label": "이 항목 빼기", onclick: () => { F.L.splice(i, 1); re(); paint(); } }, "✕"))), h("datalist", { id: "kinds" }, KIND.map((k) => h("option", { value: k }))), h("button", { class: "bt", onclick: () => { F.L.push({ l: "", t: "", n: "", pr: "" }); paint(); } }, "+ 항목")),
          h("div", { class: "g2 one" }, field("계약금액 (부가세 포함, 원)", kIn), field("계약 회수 (비우면 점검 항목에서 셈)", input(F, "q", { inputmode: "numeric" }))),
          group("현장 연락처", F.ct.map((c, i) => h("div", { class: "ctf" }, input(c, "co", { "aria-label": "회사", placeholder: "회사", maxlength: 40 }), input(c, "nm", { "aria-label": "이름 · 직책", placeholder: "이름 · 직책", maxlength: 40 }), input(c, "tel", { "aria-label": "전화", placeholder: "전화", type: "tel", maxlength: 20 }), h("button", { class: "bt x", "aria-label": "이 연락처 빼기", onclick: () => { F.ct.splice(i, 1); paint(); } }, "✕"))), h("button", { class: "bt", onclick: () => { F.ct.push({ co: "", nm: "", tel: "" }); paint(); } }, "+ 연락처")),
          field("메모", h("textarea", { class: "in", maxlength: 1000, oninput: (e) => { F.memo = e.target.value; } }, F.memo))],
        foot: [h("button", { class: "bt", onclick: close }, "취소"), ok(j ? "저장" : "용역 등록")],
        submit: () => {
          const L = lines(), n0 = j ? T.rounds(j.id).length : 0, add = T.sum(L, (x) => num(x.n) || 1);
          if (!F.s.trim()) return fail("용역 이름을 적어 주세요"); if (!F.own[0]) return fail("담당자를 골라 주세요"); if (F.b && F.b < F.a) return fail("기간을 확인해 주세요"); if (F.L.some((x) => !x.l.trim() && (x.t || x.n || x.pr))) return fail("공종을 적어 주세요"); if (n0 + add > 250) return fail("회차는 250개까지 넣을 수 있습니다");
          const id = j ? j.id : T.nid("job"), data = Object.assign({}, d, { s: F.s.trim(), con: F.con.trim(), a: F.a, b: F.b, own: F.own, k: num(F.k), q: num(F.q) || (n0 + add), memo: F.memo.trim(), addr: F.addr.trim(), stop: !!d.stop, ct: F.ct.filter((c) => c.co || c.nm || c.tel).map((c) => [c.co, c.nm, c.tel]) });
          const out = [{ id, kind: "job", team: F.team, data }]; let i = j ? Math.max(-1, ...T.rounds(j.id).map((x) => x.data.i || 0)) + 1 : 0;
          for (const x of L) { const old = j ? T.rounds(j.id).filter((r) => r.data.l === x.l.trim() && (r.data.t || "") === x.t.trim()).length : 0; for (let k = 1; k <= (num(x.n) || 1); k++) out.push({ kind: "round", team: F.team, job: id, data: blank(x.l.trim(), x.t.trim(), `${old + k}차`, num(x.pr), i++, F.own) }); }
          close(); if (V.f && V.f !== F.team) V.f = 0; Q.pid = id; Q.uid = ""; T.put(out); toast(j ? "저장했습니다" : `용역을 등록했습니다 (회차 ${add && L.length ? add : 0}개)`);
        } };
    });
  }

  // ------------------------------------------------------------------ 보고서
  const RF = { all: () => true, me: (x) => T.isMe(x.data.au), rv: (x) => x.data.rep === 2, late: (x) => T.left(x) != null && T.left(x) <= 7 };
  function rep() {
    const lead = S.me.lead, A = T.reports(vis()), K = lead ? [["all", "전체"], ["rv", "검토할 것"], ["late", "7일 안"]] : [["all", "우리 팀"], ["me", "내 보고서"], ["late", "7일 안"]]; if (!K.some((k) => k[0] === Q.rf)) Q.rf = "all";
    const L = A.filter(RF[Q.rf]), act = (x) => (x.data.rep === 2 ? (lead ? "검토하기" : "검토 기다림") : lead ? "상세 보기" : ["보고서 쓰기", "이어서 쓰기", "", "납품 확인"][x.data.rep || 0]), hot = (x) => (lead ? x.data.rep === 2 : T.isMe(x.data.au) && T.left(x) <= 0 && x.data.rep !== 2), op = (x) => () => repSheet(x.id);
    const body = !L.length ? h("section", { class: "cd emp" }, A.length ? "해당하는 보고서가 없습니다." : "납품할 보고서가 없습니다. 용역 상세에서 [조사 완료]를 누르면 여기에 나옵니다.") : wide() ? h("section", { class: "cd" }, h("table", { class: "tb" }, h("thead", {}, h("tr", {}, [[17, "납품 기한"], [25, "용역"], [22, "회차"], [11, "단계"], [10, "작성자"], [15, "할 일"]].map(([w, t]) => h("th", { style: `width:${w}%` }, t)))),
      h("tbody", {}, L.map((x) => h("tr", { onclick: op(x) }, h("td", {}, h("div", { class: "row" }, dtag(T.left(x)), h("span", { class: "mu" }, md(x.data.due) + "까지"))), h("td", {}, h("div", { class: "row" }, h("b", { class: "el" }, jn(x)), team(x.team))), h("td", {}, T.rName(x.data)), h("td", {}, tag(...STG[x.data.rep || 0])), h("td", {}, who(x.data.au)), h("td", {}, h("button", { class: "bt" + (hot(x) ? " p" : ""), style: "width:124px" }, act(x))))))))
      : h("section", { class: "cd" }, L.map((x) => h("button", { class: "cl", onclick: op(x) }, h("div", { class: "row", style: "margin-bottom:4px" }, dtag(T.left(x)), team(x.team), h("span", { class: "sp" }), tag(...STG[x.data.rep || 0])), h("b", { class: "el" }, jn(x)), h("small", { class: "mu" }, `${T.rName(x.data)} · ${who(x.data.au)}`))));
    return h("main", { class: "mn" }, h("div", { class: "hd" }, h("h2", {}, "기한이 가까운 순서"), chips(K.map(([k, t]) => [k, `${t} ${A.filter(RF[k]).length}`]), Q.rf, (k) => set({ rf: k }))), body);
  }
  function repSheet(id) {
    const x0 = S.items.get(id); if (!x0) return; const F = { note: "", link: x0.data.link || "", del: x0.data.del || T.today() }, boss = S.people.find((p) => p.lead);
    sheet("보고서", ({ close, paint, fail }) => {
      const x = S.items.get(id) || x0, d = x.data, r = d.rep || 0, lead = S.me.lead, mv = (o, t) => { if (!can()) return; close(); T.edit(id, { data: Object.assign({ link: F.link.trim() }, o) }); toast(t); };
      const url = () => { const u = F.link.trim(); return !u || /^https?:\/\/\S+$/i.test(u); };
      const save = (o, t) => () => (url() ? mv(o, t) : fail("파일 주소는 http 로 시작해야 합니다")), B = (t, fn, p) => h("button", { class: "bt" + (p ? " p" : ""), onclick: fn }, t);
      const inf = (a, b) => h("div", {}, h("span", { class: "mu" }, a), h("b", {}, b));
      const foot = d.del ? [lead && !d.cl ? B("납품 취소", save({ del: "" }, "납품 대기로 돌렸습니다")) : "", B("닫기", close, 1)]
        : r === 2 && lead ? [B("수정 요청", () => (F.note.trim() ? save({ rep: 1, note: F.note.trim() }, "수정을 요청했습니다. 작성 중으로 돌아갑니다")() : fail("고칠 부분을 적어 주세요"))), B("승인", save({ rep: 3, note: "" }, "승인했습니다. 납품 대기로 옮겼습니다"), 1)]
        : r === 2 ? [B("검토 요청 취소", save({ rep: 1 }, "작성 중으로 돌렸습니다"))]
        : r === 3 ? [lead ? B("승인 취소", save({ rep: 2 }, "검토 중으로 돌렸습니다")) : "", B("납품 완료", () => (!F.del || F.del < d.act || F.del > T.today() ? fail("납품한 날을 확인해 주세요") : save({ del: F.del }, "납품 완료로 바꿨습니다. 기성관리의 청구할 것에 나옵니다")()), 1)]
        : [B("저장", save(r ? {} : { rep: 1 }, "저장했습니다")), B(lead ? "바로 승인" : "검토 요청", save(lead ? { rep: 3, note: "" } : { rep: 2 }, lead ? "승인했습니다" : "팀장에게 검토를 요청했습니다"), 1)];
      return { foot, submit: () => {}, body: [
        h("div", {}, h("div", { class: "row wrap" }, ttag(x.team), d.del ? tag("납품 완료", "g") : [dtag(T.left(x)), tag(...STG[r])]), h("b", { style: "display:block;font-size:19px;margin-top:5px" }, jn(x)), T.rName(d)),
        h("div", { class: "st" }, STG.map(([t], i) => h("div", { class: d.del || i < r ? "d" : i === r ? "n" : "" }, h("i"), t))),
        h("div", { class: "inf" }, inf("조사일", mdw(d.act)), inf(d.del ? "납품한 날" : "납품 기한", mdw(d.del || d.due)), inf("작성", who(d.au)), inf("검토", boss ? boss.name : "팀장")),
        d.note && r < 3 ? h("div", { class: "nt y" }, "팀장 수정 의견: " + d.note) : "",
        r === 2 && !lead ? h("div", { class: "nt" }, "팀장이 검토하고 있습니다. 승인되면 납품 대기로 바뀝니다.") : r === 3 && !d.del ? h("div", { class: "nt" }, "검토가 끝났습니다. 납품한 뒤 완료로 바꿔 주세요.") : "",
        IFORM.of(d.l) ? PREP.card(x, () => { close(); PREP.open(id); }, paint) : h("div", { class: "mu" }, `이 공종은 아직 사진 보고서 양식이 없습니다. 쓸 수 있는 공종: ${IFORM.FORMS.map((f) => f.name).join(", ")}`),
        h("div", { class: "row", style: "align-items:flex-end" }, h("div", { class: "g1" }, field("보고서 파일 주소 (드라이브 · 회사 서버 링크)", input(F, "link", { type: "url", placeholder: "https://", maxlength: 500, readonly: !!d.del }))), h("button", { class: "bt", style: "min-height:46px", onclick: () => { if (!F.link.trim()) return fail("파일 주소가 없습니다"); if (!url()) return fail("파일 주소는 http 로 시작해야 합니다"); STR.openUrl(F.link.trim()); } }, "열기")),
        r === 2 && lead ? field("검토 의견", h("textarea", { class: "in", maxlength: 500, placeholder: "수정을 요청할 때 고칠 부분을 적습니다", oninput: (e) => { F.note = e.target.value; } }, F.note)) : "",
        r === 3 && !d.del ? field("납품한 날", input(F, "del", { type: "date", max: T.today(), min: d.act })) : ""] };
    });
  }

  // ------------------------------------------------------------------ 기성관리
  // 아직 덜 받은 청구 [{c 청구, j 용역, rest 남은 돈, n 청구한 지 며칠}] 오래된 것부터
  const unpaid = (J) => J.flatMap((j) => T.claims(j.id).map((c) => ({ c, j, rest: c.data.a - T.sum(c.data.pays || [], (p) => p.a), n: T.diff(T.today(), c.data.date) }))).filter((x) => x.rest > 0).sort((a, b) => b.n - a.n);
  function lateView(U) {
    const G = [["60일 넘음", "r", U.filter((x) => x.n >= 60)], ["30일 넘음", "y", U.filter((x) => x.n >= 30 && x.n < 60)], ["30일 안", "n", U.filter((x) => x.n < 30)]];
    return !U.length ? h("section", { class: "cd emp" }, "받을 돈이 없습니다.") : G.filter((g) => g[2].length).map(([t, c, L]) => h("section", { class: "cd" }, h("h3", {}, tag(t, c), h("i", {}, L.length + "건"), h("span", { class: "sp" }), h("span", { class: "num" }, won(T.sum(L, (x) => x.rest)) + "원")),
      L.map((x) => h("button", { class: "it", onclick: () => set({ pid: x.j.id }) }, h("span", { class: "g1" }, h("b", { class: "el" }, x.j.data.s), h("small", { class: "el" }, `제${x.c.data.no}회 · ${mdw(x.c.data.date)} 청구 · ${x.n}일 지남${x.j.data.con ? " · " + x.j.data.con : ""}`)), team(x.j.team), h("b", { class: "num" }, won(x.rest)), h("span", { class: "go" }, "›")))));
  }
  // 월별 청구액(청구한 날) · 입금액(입금된 날)
  const months = (J, y) => { const M = Array.from({ length: 12 }, () => [0, 0]), at = (d, i, a) => { if (String(d).slice(0, 4) === String(y)) M[+d.slice(5, 7) - 1][i] += +a || 0; }; for (const j of J) for (const c of T.claims(j.id)) { at(c.data.date, 0, c.data.a); for (const p of c.data.pays || []) at(p.d, 1, p.a); } return M; };
  function monthView(J) {
    const y = Q.y || +T.today().slice(0, 4), M = months(J, y), n = (v) => h("td", { class: "r num" }, v ? won(v) : h("span", { class: "mu" }, "-")), now = T.today().slice(0, 7);
    return h("section", { class: "cd" }, h("h3", {}, h("button", { class: "bt sq", "aria-label": "지난해", onclick: () => set({ y: y - 1 }) }, "‹"), `${y}년`, h("button", { class: "bt sq", "aria-label": "다음 해", onclick: () => set({ y: y + 1 }) }, "›")),
      h("table", { class: "tb mt" }, h("thead", {}, h("tr", {}, ["월", "청구액", "입금액"].map((t, i) => h("th", { style: `width:${[22, 39, 39][i]}%`, class: i ? "r" : "" }, t)))), h("tbody", {}, M.map(([a, b], i) => h("tr", { class: `${y}-${String(i + 1).padStart(2, "0")}` === now ? "on" : "" }, h("td", {}, `${i + 1}월`), n(a), n(b))), h("tr", { class: "tot" }, h("td", {}, "합계"), n(T.sum(M, (m) => m[0])), n(T.sum(M, (m) => m[1]))))));
  }
  function bill() {
    const J = jobsIn(), L = J.map((j) => [j, T.stat(j)]).sort((a, b) => b[1].can - a[1].can), pct = (s) => (s.k ? Math.round((s.billed / s.k) * 100) : 0), g = (s) => h("div", { class: "row" }, h("div", { class: "pb g1" }, h("i", { style: `width:${Math.min(100, pct(s))}%;background:var(--accent)` })), h("span", { class: "num", style: "width:42px;text-align:right;font-size:14px" }, pct(s) + "%"));
    const U = unpaid(J), both = S.me.lead && !V.f, box = (t, k, c) => h("section", { class: "cd" }, h("div", { class: "row" }, h("span", { class: "mu" }, t), h("b", { class: "num c-" + c }, won(T.sum(L, (x) => x[1][k])))), both ? h("p", { class: "num" }, [1, 2].map((n) => `${n}팀 ${won(T.sum(L.filter((x) => x[0].team === n), (x) => x[1][k]))}`).join("  ·  ")) : "");
    const m = (n, c) => (n ? h("b", { class: "num c-" + c, style: "color:var(--ci)" }, won(n)) : h("span", { class: "mu" }, "없음")), w = S.me.lead ? [21, 8, 9, 13, 12, 15, 11, 11] : [25, 0, 10, 13, 13, 16, 11, 12];
    return h("main", { class: "mn" }, h("div", { class: "hd" }, h("h2", {}, "기성관리"), h("span", { class: "mu" }, "부가세 포함 · 원"), h("span", { class: "sp" }), h("button", { class: "bt", onclick: () => CLAIM.corpSheet() }, "회사 정보 · 서류"), h("button", { class: "bt", onclick: () => (Q.bv === "month" ? excelMonth(J) : excel(L)) }, "엑셀로 저장")),
      h("div", { class: "mon" }, box("계약금액", "k", ""), box("청구할 것", "can", "a"), box("받을 돈", "rest", "r")),
      J.length ? chips([["job", "용역별"], ["late", `오래된 미입금 ${U.filter((x) => x.n >= 30).length}`], ["month", "월별 합계"]], Q.bv, (k) => set({ bv: k, pid: "" })) : "",
      J.length && Q.bv === "late" ? lateView(U) : J.length && Q.bv === "month" ? monthView(J) : !J.length ? h("section", { class: "cd emp" }, "등록된 용역이 없습니다.") : wide() ? h("section", { class: "cd" }, h("table", { class: "tb" }, h("thead", {}, h("tr", {}, ["용역", "팀", "담당자", "계약금액", "청구 누계", "기성률", "받을 돈", "청구할 금액"].map((t, i) => (w[i] ? h("th", { style: `width:${w[i]}%`, class: [3, 4, 6, 7].includes(i) ? "r" : "" }, t) : "")))),
        h("tbody", {}, L.map(([j, s]) => h("tr", { class: Q.pid === j.id ? "on" : "", onclick: open(j) }, h("td", {}, cell(j)), S.me.lead ? h("td", {}, ttag(j.team)) : "", h("td", {}, who(j.data.own)), h("td", { class: "r num" }, won(s.k)), h("td", { class: "r num" }, won(s.billed)), h("td", {}, g(s)), h("td", { class: "r" }, m(s.rest, "r")), h("td", { class: "r" }, m(s.can, "a")))))))
        : h("section", { class: "cd" }, L.map(([j, s]) => h("button", { class: "cl", onclick: open(j) }, h("div", { class: "row", style: "margin-bottom:6px" }, h("b", { class: "g1 el" }, j.data.s), team(j.team)), g(s), h("div", { class: "row", style: "justify-content:space-between;margin-top:4px;font-size:14px" }, h("span", {}, "청구할 ", m(s.can, "a")), h("span", {}, "받을 돈 ", m(s.rest, "r")))))));
  }
  function billDrawer(j) {
    const s = T.stat(j), L = s.R.filter((x) => x.data.del && !x.data.cl), on = L.filter((x) => !Q.drop.has(x.id)), tot = T.vat(T.sum(on, (x) => x.data.pr));
    return h("aside", { class: "dr", "aria-label": j.data.s + " 기성" }, head(j, s), h("div", { class: "in2", "data-keep": "b" + j.id },
      h("section", { class: "cd" }, h("h3", {}, "청구할 회차 고르기"), L.length ? [L.map((x) => h("button", { class: "it" + (Q.drop.has(x.id) ? "" : " on"), "aria-pressed": String(!Q.drop.has(x.id)), onclick: () => { if (Q.drop.has(x.id)) Q.drop.delete(x.id); else Q.drop.add(x.id); draw(); } }, TU.ck(!Q.drop.has(x.id)), h("span", { class: "g1" }, h("b", {}, T.rName(x.data)), h("small", {}, "납품 " + md(x.data.del))), h("b", { class: "num" }, won(T.vat(x.data.pr))))), h("div", { class: "row", style: "padding:11px 13px" }, h("b", {}, "이번 청구 금액"), h("span", { class: "sp" }), h("b", { class: "num", style: "font-size:21px" }, won(tot))), h("div", { class: "row", style: "padding:0 13px 13px" }, h("button", { class: "bt p g1", disabled: !on.length, onclick: () => CLAIM.open(j, { L: on }, (doc, done) => claimForm(j, on, tot, doc, done)) }, "청구서 만들기"), h("button", { class: "bt", disabled: !on.length, onclick: () => claimForm(j, on, tot) }, "청구 기록하기"))] : h("div", { class: "emp" }, "납품이 끝나고 청구하지 않은 회차가 없습니다.")),
      h("section", { class: "cd" }, h("h3", {}, "청구 · 입금 이력"), s.C.length ? s.C.map((c) => { const p = T.sum(c.data.pays || [], (y) => y.a), full = p >= c.data.a, lp = (c.data.pays || []).slice(-1)[0]; return h("div", { class: "it" }, h("span", { class: "g1" }, h("b", {}, `제${c.data.no}회 청구 ${md(c.data.date)}`), h("small", { class: "c-" + (full ? "g" : "r"), style: "color:var(--ci);font-weight:600" }, full ? "입금 완료 " + md(lp && lp.d) : p ? `${won(p)} 입금 · ${won(c.data.a - p)} 남음` : "아직 입금 전")), h("b", { class: "num" }, won(c.data.a)), h("div", { class: "bb" }, h("button", { class: "bt", "aria-label": `제${c.data.no}회 청구서 보기`, onclick: () => CLAIM.open(j, { c }) }, "청구서"), h("button", { class: "bt", onclick: () => payForm(c) }, full ? "입금 보기" : "입금"))); }) : h("div", { class: "emp" }, "아직 청구한 적이 없습니다.")),
      h("div", { class: "row" }, h("span", { class: "mu" }, "계약금액"), h("span", { class: "sp" }), h("b", { class: "num" }, won(s.k) + "원"))));
  }
  function claimForm(j, L, tot, doc, done) {
    if (!can()) return; const F = { date: (doc && doc.date) || T.today(), a: tot }, C = T.claims(j.id), no = C.length ? C[C.length - 1].data.no + 1 : 1;
    sheet(`제${no}회 청구 기록`, ({ close, fail }) => ({
      body: [h("div", {}, h("b", { style: "display:block;font-size:17px" }, j.data.s), `회차 ${L.length}개`), h("div", { class: "g2 one" }, field("청구한 날", input(F, "date", { type: "date" })), field("청구 금액 (부가세 포함, 원)", money(F, "a"))), h("div", { class: "nt" }, "청구서를 실제로 보낸 뒤에 기록해 주세요. 고른 회차가 청구한 것으로 바뀝니다.")],
      foot: [h("button", { class: "bt", onclick: close }, "취소"), ok("기록하기")],
      submit: () => { if (!F.date) return fail("청구한 날을 골라 주세요"); if (!(F.a > 0)) return fail("청구 금액을 적어 주세요"); close(); const id = T.nid("claim"); T.put([{ id, kind: "claim", team: j.team, job: j.id, data: Object.assign({ no, date: F.date, a: F.a, pays: [] }, doc ? { doc: Object.assign({}, doc, { date: F.date }) } : {}) }, ...L.map((x) => ({ id: x.id, kind: "round", team: x.team, job: x.job, data: Object.assign({}, x.data, { cl: id }) }))]); toast(`제${no}회 청구를 기록했습니다`); if (done) done(id); } }));
  }
  const money = (o, k) => h("input", { class: "in num", inputmode: "numeric", value: o[k] ? won(o[k]) : "", oninput: (e) => { o[k] = +e.target.value.replace(/[^\d]/g, "") || 0; }, onblur: (e) => { e.target.value = o[k] ? won(o[k]) : ""; } });
  function payForm(c0) {
    const rest = () => { const c = S.items.get(c0.id) || c0; return c.data.a - T.sum(c.data.pays || [], (p) => p.a); }, F = { d: T.today(), a: rest() };
    sheet(`제${c0.data.no}회 청구 · 입금`, ({ close, paint, fail }) => {
      const c = S.items.get(c0.id) || c0, P = c.data.pays || [], left = rest();
      return { body: [h("div", { class: "row" }, h("span", { class: "mu" }, `청구 ${mdw(c.data.date)}`), h("span", { class: "sp" }), h("b", { class: "num", style: "font-size:19px" }, won(c.data.a) + "원")),
        P.length ? h("section", { class: "cd" }, P.map((p, i) => h("div", { class: "it" }, h("span", { class: "g1" }, mdw(p.d)), h("b", { class: "num" }, won(p.a)), h("button", { class: "bt x", "aria-label": "이 입금 지우기", onclick: () => { if (can() && confirm("이 입금 기록을 지울까요?")) { T.edit(c.id, { data: { pays: P.filter((_, k) => k !== i) } }); F.a = rest(); paint(); } } }, "✕")))) : h("div", { class: "mu" }, "아직 입금 기록이 없습니다."),
        left > 0 ? h("div", { class: "g2 one" }, field("입금된 날", input(F, "d", { type: "date" })), field(`입금 금액 (남은 돈 ${won(left)})`, money(F, "a"))) : h("div", { class: "nt" }, "입금이 모두 끝났습니다.")],
        foot: [h("button", { class: "bt x", onclick: () => { if (can() && confirm("이 청구 기록을 지울까요?\n들어 있던 회차는 청구할 것으로 돌아갑니다.")) { close(); T.del(c.id); toast("청구 기록을 지웠습니다"); } } }, "청구 지우기"), h("button", { class: "bt", onclick: close }, "닫기"), left > 0 ? ok("입금 기록") : ""],
        submit: () => { if (left <= 0 || !can()) return; if (!F.d) return fail("입금된 날을 골라 주세요"); if (!(F.a > 0)) return fail("입금 금액을 적어 주세요"); if (F.a > left) return fail("남은 돈보다 많습니다"); close(); T.edit(c.id, { data: { pays: [...P, { d: F.d, a: F.a }].sort((x, y) => (x.d < y.d ? -1 : 1)) } }); toast("입금을 기록했습니다"); } };
    });
  }
  // 엑셀에서 바로 열리는 CSV.  = + - @ 로 시작하는 글은 식으로 읽히지 않게 앞에 ' 를 붙임
  async function excel(L) {
    const q = (v) => (typeof v === "number" ? v : `"${String(v == null ? "" : v).replace(/^[=+\-@\t]/, "'$&").replace(/"/g, '""')}"`), f = [["용역", "회사", "팀", "담당자", "계약금액", "청구 누계", "입금 누계", "받을 돈", "청구할 금액", "계약 회수", "조사", "납품", "청구"], ...L.map(([j, s]) => [j.data.s, j.data.con, T.nameOf(j.team), who(j.data.own), s.k, s.billed, s.paid, s.rest, s.can, s.q, s.act, s.dl, s.cl])];
    return csv(f.map((r) => r.map(q)), `기성관리_${T.today()}.csv`);
  }
  const excelMonth = (J) => { const y = Q.y || +T.today().slice(0, 4), M = months(J, y); return csv([["월", "청구액", "입금액"], ...M.map((m, i) => [`${y}-${String(i + 1).padStart(2, "0")}`, ...m]), ["합계", T.sum(M, (m) => m[0]), T.sum(M, (m) => m[1])]], `월별기성_${y}.csv`); };
  async function csv(f, name) {
    const bytes = new TextEncoder().encode("\ufeff" + f.map((r) => r.join(",")).join("\r\n"));
    try { if (STR.saveFile) await STR.saveFile(name, bytes, "text/csv"); else { const a = h("a", { href: URL.createObjectURL(new Blob([bytes], { type: "text/csv" })), download: name }); document.body.append(a); a.click(); a.remove(); } } catch (e) { toast("저장하지 못했습니다: " + (e.message || e)); }
  }

  const leave = () => { Q.pid = ""; Q.uid = ""; Q.drop = new Set(); };
  TU.mount({ title: "정기점검", dept: "I", tabs: [["proj", "용역관리"], ["rep", "보고서"], ["bill", "기성관리"]], filter: true, leave,
    render: (t) => { const j = Q.pid && S.items.get(Q.pid), d = j && vis().includes(j.team); return [t === "proj" ? proj() : t === "rep" ? rep() : bill(), d && t === "proj" ? projDrawer(j) : d && t === "bill" ? billDrawer(j) : ""]; },
    back: () => { if (PREP.back() || CLAIM.back()) return true; if (Q.pid) { set({ pid: "", uid: "" }); return true; } if (V.tab !== "proj") { go("proj"); return true; } return false; } });
  // 일정관리에서 눌러 들어온 자리
  const box = STR.inbox(), o = box && box.data; if (o && S.mode !== "none") { if (o.job) { Q.pid = o.job; Q.uid = o.round || ""; } go(o.tab || "proj"); if (o.rep) repSheet(o.rep); if (o.edit) jobForm(S.items.get(o.job)); if (o.shoot) PREP.open(o.shoot, true); }
})();
