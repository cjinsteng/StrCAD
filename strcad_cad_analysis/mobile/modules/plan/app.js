// StrCAD 일정관리 — 업무홈 · 캘린더
//   업무홈: 직원 = 내 하루(할 일 3칸 + 우리 팀이 오늘 어디에) / 팀장부터 위 = 맡은 팀마다 나눠 보기          → home()
//   캘린더 월간: 하루를 현장(누구 · 누구 어디) · 납품 · 휴가 교육 · 회의로 묶어 보임      → cal() · blocks() · chip()
//           달력을 아래로 끌면 커짐 → pull() · cellsOf()
//   캘린더 주간: 한 줄에 한 사람, 월 ~ 일                                              → week()
//   일정 끌어서 옮기기(휴대폰은 길게 누른 뒤) → dragger() · moveTo()
//   업무홈의 전화 · 길찾기 · 사진 찍기 → acts(),  아침 알림 → bell() (글은 T.morning(), 휴대폰에 맡기는 것은 ../../js/morning.js)
//           색은 종류(KIND)만, 진한 색은 내 일 → mine(),  보고 싶은 것만 → viewSheet(),  하루 자세히 → daySheet() · rows()
//   자료와 계산은 ../../js/team.js (T), 일정 넣는 창은 ../_shared/team-ui.js 의 schedule()
//   PC(team_plan/web/pc-*.js)는 window.PLAN_PC 를 먼저 두고 업무홈 · 주간표 · 연간을 제 것으로 바꿈. 월간과 창은 여기 것을 같이 씀
"use strict";

(() => {
  const { T, S, V, h, wide, won, wd, mdw, tag, ttag, toast, can, go, draw, schedule, sheet, chips, busy, undo, callBtn, mapBtn, stag, SG, dueTxt, nextTxt } = TU;
  const C = { y: +T.today().slice(0, 4), m: +T.today().slice(5, 7), day: T.today() };       // 보고 있는 달 · 고른 날
  const lab = (n) => (n < 0 ? `${-n}일 지남` : n === 0 ? "오늘" : `${n}일 남음`), tone = (n) => (n <= 0 ? "r" : n <= 7 ? "y" : "n");
  const item = (k, c, t, s, team, fn) => h("button", { class: "it", onclick: fn }, h("span", { class: "k c-" + c }, k), h("span", { class: "g1" }, h("b", { class: "el" }, t), h("small", { class: "el" }, s)), team, h("span", { class: "go", "aria-hidden": "true" }, "›"));
  const insp = (o) => () => { if (STR.openModule) STR.openModule("insp", o); };            // 정기점검의 그 자리로
  const fresh = (e) => e.d === T.today() && e.sv.last === e.d, today_ = (e) => (fresh(e) ? tag("오늘 기록됨", "g") : stag(e.sv.st));      // 오늘 일정에 현장조사 기록이 들어왔으면 그것, 아니면 단계
  const survey = (x, start) => { if (S.mode === "demo") toast("연습에서는 현장조사가 열리지 않습니다"); else if (!STR.openSurvey || !STR.openSurvey(x.pid, x.bid, start)) toast("현장조사에서 이 과업을 찾지 못했습니다"); };
  const goBtn = (x) => h("button", { class: "bt p wide", onclick: () => survey(x, true) }, x.n || x.last ? "조사 이어서 하기" : "조사 시작하기");
  // 건물 하나: 단계 바꾸기 · 일정 · 길찾기 · 조사 시작.  id = 누른 일정 (없으면 건물만)
  function siteSheet(bid, id) {
    sheet((T.site(bid) || { s: "건물" }).s, ({ close, paint }) => {
      const x = T.site(bid), e = id && S.items.get(id), L = T.visits(bid), again = () => siteSheet(bid, id); if (!x) return { body: h("div", { class: "nt" }, "현장조사에서 지워진 건물입니다."), foot: h("button", { class: "bt", onclick: close }, "닫기") };
      const row = (y) => h("button", { class: "it" + (y.id === id ? " me" : ""), onclick: () => { close(); schedule({ ev: y.id }); } }, h("span", { class: "k" }, mdw(y.data.d0)), h("span", { class: "g1" }, h("b", { class: "el" }, [y.data.tm, T.subOf(y.data)].filter(Boolean).join(" ")), h("small", { class: "el" }, T.names(y.data.w).join(", "))), h("span", { class: "mu" }, "고치기"));
      return { body: [h("div", { class: "mu" }, [x.who.length ? "담당 " + x.who.join(", ") : "", dueTxt(x), x.n ? `검측점 ${x.n}점` : "", x.last ? "마지막 기록 " + mdw(x.last) : ""].filter(Boolean).join(" · ")),
        TU.group("진행 단계", chips(Object.keys(SG).map((k) => [k, k]), x.st, (k) => { if (!can()) return; T.setStage(x.pid, bid, k); paint(); })),
        h("section", { class: "cd dl" }, h("h3", {}, "일정", h("i", {}, String(L.length)), h("span", { class: "sp" }), h("button", { class: "bt", onclick: () => { close(); schedule({ bid, day: C.day >= T.today() ? C.day : T.today(), done: seeDay }); } }, "+ 일정 잡기")), e && !L.some((y) => y.id === id) ? row(e) : "", L.length || e ? L.map(row) : h("div", { class: "emp" }, "잡힌 일정이 없습니다."))],
        foot: [x.addr ? mapBtn(x.addr) : "", x.st === "완료" ? h("button", { class: "bt", onclick: () => survey(x) }, "현장조사 보기") : goBtn(x)] };
    });
  }
  const openEv = (e) => () => { if (e.kind === "pj") return survey(e.sv); if (e.sup) return toast("다른 팀 일정은 볼 수만 있습니다"); if (e.sv) return siteSheet(e.sv.bid, e.id); if (e.kind === "ev") return schedule({ ev: e.id }); const x = S.items.get(e.id); if (x && x.data.act) insp(x.data.act && !x.data.del ? { tab: "rep", rep: x.id } : { tab: "proj", job: x.job, round: x.id })(); else schedule({ round: e.id }); };

  // ------------------------------------------------------------------ 업무홈
  // 오늘 갈 현장 아래 버튼: 전화 · 길찾기, 점검팀은 사진 찍기(그 회차 보고서의 촬영 화면)
  function acts(e) {
    if (e.sup) return ""; const x = S.items.get(e.id), j = x && T.jobOf(x), sv = e.sv, addr = j ? j.data.addr : sv && sv.addr;
    const B = [j ? callBtn(j.data.ct) : "", addr ? mapBtn(addr) : j ? h("button", { class: "bt", onclick: insp({ tab: "proj", job: j.id, edit: 1 }) }, "주소 넣기") : "", j && !x.data.del ? h("button", { class: "bt p", onclick: insp({ tab: "rep", shoot: x.id }) }, "사진 찍기") : "", sv ? goBtn(sv) : ""].filter(Boolean);
    return B.length ? h("div", { class: "acts" }, B) : "";
  }
  // 아침 알림 켜기 · 시각 · 미리 보기
  function bell() {
    const M = STR.morning, F = Object.assign({ on: false, time: "07:30" }, M && S.mode === "live" ? M.get() : {}), app = !!(M && M.native && S.mode === "live");
    let d = T.today(), m = null; for (let i = 1; i < 15 && !m; i++) m = T.morning((d = T.addDay(T.today(), i)));
    sheet("아침 알림", ({ close, paint, fail }) => ({
      body: [h("div", {}, "오늘 갈 현장과 회의, 납품 3일 전과 납품하는 날을 휴대폰 알림으로 알려 드립니다."), app ? "" : h("div", { class: "nt y" }, S.mode === "demo" ? "연습 중에는 켤 수 없습니다." : "알림은 안드로이드 앱에서만 켤 수 있습니다."),
        TU.group("알림", chips([[true, "켜기"], [false, "끄기"]], F.on, (k) => { F.on = k; paint(); })), TU.field("알림 시각", h("input", { class: "in", type: "time", value: F.time, onchange: (e) => { if (e.target.value) F.time = e.target.value; } })),
        m ? h("div", {}, h("span", { class: "mu" }, `이렇게 보입니다 (${mdw(d)})`), h("div", { class: "noti" }, h("b", {}, m.title), h("span", {}, m.text))) : "",
        h("div", { class: "mu" }, "휴대폰이 받아 둔 일정으로 알립니다. 앱을 마지막으로 연 뒤에 다른 사람이 바꾼 일정은 빠질 수 있고, 휴대폰이 절전 중이면 조금 늦게 올 수 있습니다.")],
      foot: [app ? h("button", { class: "bt", onclick: async () => { if (!(await M.test())) fail("휴대폰 설정에서 StrCAD 알림을 켜 주세요"); } }, "지금 한 번 보내기") : "", app ? TU.ok("저장") : h("button", { class: "bt", onclick: close }, "닫기")],
      submit: async () => { if (!app) return close(); if (await M.set({ on: F.on, time: F.time })) { close(); draw(); toast(F.on ? `매일 ${F.time}에 알려 드립니다` : "아침 알림을 껐습니다"); } else { fail("휴대폰 설정에서 StrCAD 알림을 켜 주세요"); M.settings(); } } }));
  }
  // 할 일 세 묶음: [현장, 보고서(진단 = 조사), 확인할 일]
  function todo(ts, mineOnly) {
    const T0 = T.today(), lead = S.me.lead, work = (e) => e.type === "업무" || e.type === "파견", L = T.events(T.teams()).filter((e) => e.d === T0 && !e.due && !e.cut && (!e.off || (work(e) && !lead)) && (e.sup || ts.includes(e.team)) && (!mineOnly || T.isMe(e.w)));
    const a = [lead ? "오늘 현장" : L.some(work) ? "오늘 할 일" : "오늘 갈 현장", L.map((e) => [item(work(e) ? e.type : e.tm, "n", e.s, [e.sub !== e.type ? e.sub : "", lead ? T.names(e.w).join(", ") : e.sup ? "다른 팀 지원" : ""].filter(Boolean).join(" · "), e.sv ? today_(e) : e.ok ? tag("완료", "g") : "", openEv(e)), lead ? "" : acts(e)])];
    if (S.me.dept === "S") {                                                            // 설계팀: 사무실 업무가 대부분이라 앞으로 할 일과 날짜 없는 일
      const go_ = (id) => () => schedule({ ev: id }), N = T.events(T.teams()).filter((e) => e.d > T0 && e.d <= T.addDay(T0, 7) && !e.cut && !e.ok && !e.sup && ts.includes(e.team) && (!mineOnly || T.isMe(e.w)));
      const U = T.all("ev").filter((x) => !x.data.d0 && !x.data.ok && !x.data.x && ts.includes(x.team) && (!mineOnly || T.isMe(x.data.w)));
      return [a, ["앞으로 할 일", N.map((e) => item(mdw(e.d), "n", e.s, [e.sub !== e.type ? e.sub : "", mineOnly ? "" : T.names(e.w).join(", ")].filter(Boolean).join(" · "), "", go_(e.id)))], ["날짜 없는 일", U.map((x) => item("할 일", "n", x.data.s || T.subOf(x.data), [x.data.s ? T.subOf(x.data) : "", mineOnly ? "" : T.names(x.data.w).join(", ")].filter(Boolean).join(" · "), "", go_(x.id)))]];
    }
    if (S.me.dept === "D") {
      const X = T.surveys(ts).filter((x) => !mineOnly || x.who.includes(S.me.name)).sort((p, q) => (p.end || "9").localeCompare(q.end || "9")), near = (x, n) => (x.end && T.diff(x.end, T0) <= n ? "y" : "n");
      const line = (x) => item(x.st.replace("서작", "서\u200b작"), near(x, x.st === "조사전" ? 14 : 7), x.s, [mineOnly ? "" : x.who.join(", "), nextTxt(x.bid), dueTxt(x)].filter(Boolean).join(" · "), "", () => siteSheet(x.bid));
      return [a, ["진행 중인 건물", X.filter((x) => x.st !== "조사전").map(line)], [lead ? "배정 · 준비할 일" : "조사 전인 건물", X.filter((x) => x.st === "조사전").map(line)]];
    }
    const R = T.reports(ts).filter((x) => (lead ? T.left(x) <= 10 || x.data.rep === 2 : T.isMe(x.data.au))), jn = (x) => (T.jobOf(x) || { data: {} }).data.s, J = T.jobs(ts).filter((j) => lead || T.isMe(j.data.own)).map((j) => [j, T.stat(j)]);
    const rest = [];
    if (lead) for (const x of R.filter((y) => y.data.rep === 2)) rest.push(item("검토", "a", jn(x), T.rName(x.data) + " · " + (x.data.au || [])[1], "", insp({ tab: "rep", rep: x.id })));
    else for (const x of R.filter((y) => y.data.note && y.data.rep === 1)) rest.push(item("수정", "r", jn(x), x.data.note, "", insp({ tab: "rep", rep: x.id })));
    for (const x of T.all("round")) if (!x.sup && ts.includes(x.team) && x.data.plan && !x.data.act && x.data.plan < T0 && (lead || T.isMe(x.data.w))) rest.push(item("날짜 지남", "y", jn(x), T.rName(x.data) + " · 예정 " + mdw(x.data.plan), "", insp({ tab: "proj", job: x.job, round: x.id })));
    for (const [j, s] of J) if (!j.data.stop && !s.next && s.act < s.R.length) rest.push(item("날짜", "n", j.data.s, `남은 ${s.R.length - s.act}회 날짜 정하기`, "", insp({ tab: "proj", job: j.id })));
    for (const [j, s] of J.filter((x) => x[1].can).sort((p, q) => q[1].can - p[1].can)) rest.push(item("청구", "n", j.data.s, won(s.can) + "원 청구할 것", "", insp({ tab: "bill", job: j.id })));
    return [a, [lead ? "급한 보고서" : "납품할 보고서", R.map((x) => item(lab(T.left(x)), tone(T.left(x)), jn(x), T.rName(x.data) + (lead ? " · " + (x.data.au || [])[1] : ""), "", insp({ tab: "rep", rep: x.id })))], [lead ? "검토 · 확인할 일" : "확인할 일", rest]];
  }
  const openMore = new Set();
  function list(id, L, n) { const all = openMore.has(id) || L.length <= n; return [L.length ? (all ? L : L.slice(0, n)) : h("div", { class: "emp" }, "없습니다."), all ? "" : h("button", { class: "more", onclick: () => { openMore.add(id); draw(); } }, `${L.length - n}개 더 보기`)]; }
  // 오늘 누가 어디에 (오전 · 오후)
  function board(t) {
    const L = T.events(T.teams()).filter((e) => e.d === T.today() && !e.due && !e.cut && e.type !== "납품"), am = (e) => e.tm === "종일" || e.tm === "오전" || /^(0|1[01])/.test(e.tm), pm = (e) => e.tm === "종일" || e.tm === "오후" || /^(1[2-9]|2)/.test(e.tm);
    const slot = (E, full) => (E.length ? h("div", { class: "sl on" + (full ? " full" : "") + (E[0].off ? " t0" : "") }, h("b", { class: "el" }, `${E[0].tm} ${E[0].s}`), h("span", { class: "el" }, [E[0].sub !== E[0].s ? E[0].sub : "", E.length > 1 ? `외 ${E.length - 1}건` : ""].filter(Boolean).join(" · ") || "\u00a0")) : h("div", { class: "sl" }, h("b", {}, "비어 있음"), h("span", {}, "배정할 수 있음")));
    const P = T.staff(t);
    return P.length ? P.map((p) => { const E = L.filter((e) => (e.w.length ? e.w.some((x) => x[0] === p.id) : e.off)), a = E.filter(am), b = E.filter(pm), whole = a.length === 1 && b.length === 1 && a[0] === b[0]; return h("div", { class: "pp t" + t }, h("b", { class: "el" }, p.name), whole ? slot(a, true) : [slot(a), slot(b)]); }) : h("div", { class: "emp" }, "이 팀에 정해진 사람이 없습니다.");
  }
  function kpis(t) {
    const T0 = T.today(), n = T.events([t]).filter((e) => e.d === T0 && !e.due && !e.off && e.team === t).length, k = (a, b, c) => h("div", {}, h("span", { class: "mu" }, a), h("b", { class: c && b ? "c-" + c : "" }, String(b)));
    if (S.me.dept === "D") { const X = T.surveys([t]); return h("div", { class: "kp k5" }, k("오늘 현장", n), Object.keys(SG).slice(0, 4).map((st) => k(st, X.filter((x) => x.st === st).length))); }
    if (S.me.dept === "S") { const W = T.events([t]).filter((e) => e.d === T0 && !e.due && !e.cut && e.team === t), c = (y) => new Set(W.filter((e) => e.type === y).flatMap((e) => e.w.map((x) => x[0]))).size; return h("div", { class: "kp" }, k("오늘 업무", W.filter((e) => e.type === "업무").length), k("현장", n), k("파견", c("파견")), k("휴가", c("휴가"))); }
    const R = T.reports([t]); return h("div", { class: "kp" }, k("오늘 현장", n), k("기한 지남", R.filter((x) => T.left(x) < 0).length, "r"), k("검토할 것", R.filter((x) => x.data.rep === 2).length, "a"), k("날짜 미정", T.jobs([t]).filter((j) => !j.data.stop).reduce((a, j) => a + T.rounds(j.id).filter((x) => !x.data.act && !x.data.plan).length, 0)));
  }
  function home() {
    const T0 = T.today(), d = `${+T0.slice(5, 7)}월 ${+T0.slice(8)}일 ${wd(T0)}요일`, on = STR.morning && S.mode === "live" && STR.morning.get(), add = [h("button", { class: "bt", "aria-label": "아침 알림", onclick: bell }, on && on.on ? `알림 ${on.time}` : wide() ? "아침 알림 켜기" : "아침 알림"), h("button", { class: "bt p", onclick: () => schedule({ done: seeDay }) }, wide() ? "+ 일정 등록" : "+ 일정")];
    if (!S.me.lead) return h("main", { class: "mn" },
      h("div", { class: "row" }, h("div", { class: "g1 hd" }, h("h2", {}, `${S.me.name} 님의 하루`), h("span", { class: "mu" }, d)), add),
      h("div", { class: "cols" }, todo([S.me.team], true).map(([t, L], i) => h("section", { class: "cd" }, h("h3", {}, t, h("i", {}, String(L.length))), list("h" + i, L, 4)))),
      h("section", { class: "cd" }, h("div", { class: "row", style: "padding:9px 12px" }, ttag(S.me.team), h("span", { class: "mu" }, `오늘 누가 어디에 · ${T.staff(S.me.team).length}명`)), board(S.me.team)));
    return h("main", { class: "mn" }, h("div", { class: "row" }, h("div", { class: "g1 hd" }, h("h2", {}, d)), add),
      h("div", { class: "pans" }, T.teams().filter((t, i, L) => T.staff(t).length || !(i || L.some((x) => T.staff(x).length))).map((t) => { const [, b, c] = todo([t], false), seen = [...b[1], ...c[1]]; return h("section", { class: "pan t" + t }, h("h2", {}, T.nameOf(t)), kpis(t), h("div", { class: "cd" }, h("h3", {}, "오늘 누가 어디에"), board(t)), h("div", { class: "cd" }, h("h3", {}, "급한 일 · 확인할 일", h("i", {}, String(seen.length))), list("l" + t, seen, 5))); })));
  }

  // ------------------------------------------------------------------ 캘린더 (월간 · 주간)
  const seeDay = (d) => { C.day = d; C.y = +d.slice(0, 4); C.m = +d.slice(5, 7); go("cal"); };
  // 종류 다섯 가지 = 색 다섯 가지. 칸 안에서도 늘 이 차례 (현장 → 납품 → 휴가 · 교육 · 파견 → 회의 → 업무)
  const KIND = [["field", "현장", "c-b"], ["due", "납품", "c-y"], ["rest", "휴가 · 교육 · 파견", "c-g"], ["meet", "회의 · 기타", "c-n"], ["work", "업무", "c-w"]], KN = KIND.map((x) => x[0]), COL = Object.fromEntries(KIND.map((x) => [x[0], x[2]]));
  const kindOf = (e) => (e.due || e.type === "납품" ? "due" : e.off ? (e.type === "휴가" || e.type === "교육" || e.type === "파견" ? "rest" : e.type === "업무" ? "work" : "meet") : "field");
  // 보기 설정 (기기가 사람마다 기억): view m 월간 · w 주간, who 모두 · 내 일 (팀장부터 위는 팀마다), off 끈 사람, kind 끈 종류, site 고른 현장(비면 모두), h 달력 한 줄 높이(휴대폰 · 탭 따로)
  const WHO = () => (S.me.lead ? [["all", "모두"], ...(T.teams().length > 1 ? T.teams().map((t) => [String(t), t + "팀"]) : [])] : [["all", "모두"], ["me", "내 일만"]]);
  const VIEWS = window.PLAN_PC ? [["y", "연간"], ["m", "월간"], ["w", "주간"]] : [["m", "월간"], ["w", "주간"]];
  const vkey = () => "plan.cal." + (S.mode === "demo" ? "demo." : "") + ((S.me || {}).id || "") + (S.me && S.me.all ? S.me.dept : ""); let P0 = null, pk = "";
  function pref() { if (P0 && pk === vkey()) return P0; pk = vkey(); let o = {}; try { o = JSON.parse(localStorage.getItem(pk) || "{}") || {}; } catch (e) { /* 처음 값으로 */ } P0 = { view: VIEWS.some((x) => x[0] === o.view) ? o.view : VIEWS.length > 2 ? "w" : "m", who: WHO().some((x) => x[0] === o.who) ? o.who : "all", off: new Set(o.off || []), kind: new Set((o.kind || []).filter((k) => KN.includes(k))), site: new Set(o.site || []), h: o.h || {} }; return P0; }
  function keep() { const p = pref(); try { localStorage.setItem(pk, JSON.stringify({ view: p.view, who: p.who, off: [...p.off], kind: [...p.kind], site: [...p.site], h: p.h })); } catch (e) { /* 저장이 안 되면 이번만 */ } }
  const showAll = () => { const p = pref(); p.who = "all"; p.off.clear(); p.kind.clear(); p.site.clear(); keep(); draw(); };
  // 내 일인가: 내가 가는 일정, 내가 쓰는 보고서 기한, 사람을 정하지 않은 우리 팀 회의
  const ppl = (e) => (e.aus ? e.aus : e.due ? (e.au && e.au.length ? [e.au] : []) : e.w), mine = (e) => T.isMe(ppl(e)) || (e.off && !e.w.length && (e.team === 0 || e.team === S.me.team));
  // 현장 이름 (휴가 · 교육 · 회의처럼 현장이 없으면 "").  띄어쓰기만 다른 이름은 같은 현장
  const siteOf = (e) => ((e.kind !== "ev" || ["현장", "납품", "업무", "파견"].includes(e.type)) && e.s !== e.type ? e.s.replace(/\s+/g, " ").trim() : ""), nosp = (s) => s.replace(/\s/g, ""), inSite = (e) => { const s = nosp(siteOf(e)); return !!s && [...pref().site].some((x) => nosp(x) === s); };
  const seen = (e) => { const p = pref(), w = ppl(e); return (!p.site.size || inSite(e)) && (p.who === "all" || (S.me.lead ? !e.team || e.team === +p.who : mine(e))) && !p.kind.has(kindOf(e)) && (!w.length || w.some((x) => !p.off.has(x[0]))); };
  const site = (s) => (wide() ? s : s.split(" ")[0].replace(/지구$/, "")), late = (e) => e.due && e.left < 0;

  // ---------------- 월간: 하루 일정을 묶음으로 (업무는 하루에 한 묶음). 현장 = 같은 현장끼리 '누구 · 누구 어디', 납품 = 현장마다, 휴가 · 교육 = 종류마다 이름
  function blocks(L) {
    const M = new Map();
    for (const e of L) {
      if (e.cut) continue;                                                            // 취소한 것은 하루 자세히에서만
      const k = kindOf(e), key = k + "|" + (k === "rest" ? e.type : k === "meet" ? e.id : k === "work" ? "" : e.s), b = M.get(key) || { k, e, L: [], w: new Map(), me: false, late: false }; b.L.push(e);
      for (const [id, n] of ppl(e)) b.w.set(id, n);
      b.me = b.me || mine(e); b.late = b.late || late(e); M.set(key, b);
    }
    return [...M.values()].sort((a, b) => KN.indexOf(a.k) - KN.indexOf(b.k) || b.me - a.me);
  }
  const who = (b) => [...b.w].sort((x, y) => (y[0] === S.me.id) - (x[0] === S.me.id)).map(([id, n]) => (id === S.me.id ? "나" : n)).join("·");
  const dueName = (e, late_) => (e.kind === "pj" ? "마감" : "납품") + (late_ ? " 지남" : "");
  const own = (el, L) => { el.evs = L; return el; };                                  // 끌어 옮길 때 쓰려고 조각에 일정을 붙여 둠
  function chip(b, n) {
    const e = b.e, w = who(b), t = b.k === "field" ? [w || "미정", site(e.s)] : b.k === "due" ? [dueName(e, b.late), [site(e.s), w].filter(Boolean).join(" · ")] : b.k === "rest" ? [e.type, w] : b.k === "work" ? ["업무", w] : [e.type, e.s !== e.type ? e.s : ""];
    return own(h("span", { class: "ev " + COL[b.k] + (b.me ? " me" : ""), style: `-webkit-line-clamp:${n}` }, h("b", {}, t[0]), " " + t[1]), b.L);
  }
  // 달력 크기: 아래로 끌면 한 줄이 높아지고, 높이에 맞춰 칸에 내용이 들어감. 탭은 작을 때도 여섯 묶음까지 보임
  const LIM = () => (wide() ? [window.PLAN_PC ? 128 : 104, 250] : [74, 170]), TXT = 100, MIN = 6;            // 한 줄 높이 [작게, 크게] · 휴대폰에서 글이 보이기 시작하는 높이 (px)
  const rowH = () => { const [a, b] = LIM(); return Math.min(b, Math.max(a, pref().h[wide() ? "w" : "n"] || a)); }, fits = (H) => (wide() ? Math.max(MIN, Math.floor((H - 34) / 25)) : H < TXT ? 0 : Math.floor((H - 30) / 33));
  const lines = (k, H) => Math.max(1, Math.min(4, Math.floor(((H - (wide() ? 32 : 28)) / Math.max(1, k) - (wide() ? 9 : 3)) / (wide() ? 18 : 14))));      // 묶음 하나를 몇 줄까지
  function cellsOf(M, H) {
    const W = wide(), cap = fits(H);
    return Array.from({ length: M.n }, (_, i) => {
      const d = T.addDay(M.start, i), L = M.by[d] || [], B = blocks(L), hol = T.holiday(d), red = hol || i % 7 === 6, me = L.filter(mine).length, k = B.length > cap ? Math.max(1, cap - (W ? 1 : 0)) : cap;
      return h("button", { class: "dy" + (d.slice(0, 7) !== M.ym ? " out" : "") + (d === C.day ? " sel" : "") + (d === M.T0 ? " now" : ""), "aria-label": `${+d.slice(5, 7)}월 ${+d.slice(8)}일 일정 ${L.length}건${me ? `, 내 일 ${me}건` : ""}`, "aria-pressed": String(d === C.day), "data-d": d, onclick: () => { C.day = d; draw(); if (wide()) daySheet(d); } },
        h("span", { class: "n" + (red ? " red" : "") }, h("b", {}, String(+d.slice(8))), W && hol ? h("small", {}, hol) : "", !W && cap && B.length > k ? h("small", { class: "mu" }, "+" + (B.length - k)) : ""),
        cap ? [B.slice(0, k).map((b) => chip(b, lines(Math.min(B.length, k + 1) - (W || B.length <= k ? 0 : 1), H))), W && B.length > k ? h("span", { class: "mu" }, `+${B.length - k}건`) : ""]
          : KIND.map(([key, t]) => { const X = B.filter((b) => b.k === key); return X.length ? h("span", { class: "cn " + COL[key] + (X.some((b) => b.me) ? " me" : "") }, `${key === "rest" ? X[0].e.type : key === "meet" ? "회의" : t} ${key === "rest" || key === "work" ? X.reduce((a, b) => a + b.w.size, 0) : L.filter((e) => kindOf(e) === key).length}`) : ""; }));
    });
  }
  function pull(box, grip, M) {                                                      // 끄는 동안 칸(.dy)은 그대로 두고 속만 바꿈 (칸을 없애면 끌기가 끊김)
    const [lo, hi] = LIM(); const look = (v) => fits(v) + "." + [1, 2, 3].map((k) => lines(k, v)); let H = rowH(), cap = look(H), y0 = 0, h0 = 0, gain = 1, on = false, moved = false;
    const say = () => { const big = H > lo + 8; grip.setAttribute("aria-expanded", String(big)); grip.lastChild.textContent = big ? "위로 끌면 작게" : "아래로 끌면 크게"; };
    const set = (v) => { H = Math.min(hi, Math.max(lo, v)); box.style.setProperty("--dh", H + "px"); if (look(H) !== cap) { cap = look(H); box.classList.toggle("txt", !!fits(H)); const N = cellsOf(M, H); box.querySelectorAll(".dy").forEach((e, i) => e.replaceChildren(...N[i].childNodes)); } say(); };
    const start = (y, g) => { gain = g || 1; y0 = y; h0 = H; on = true; moved = false; }, drag = (y) => { if (Math.abs(y - y0) > 6) moved = true; if (moved) set(h0 + (gain * (y - y0)) / (M.n / 7)); };
    const end = () => { if (!on) return; on = false; if (!moved) return; if (H < lo + 12) set(lo); else if (!wide() && H < TXT) set(H > h0 ? TXT : lo); done(); }, done = () => { pref().h[wide() ? "w" : "n"] = Math.round(H); keep(); };
    grip.addEventListener("pointerdown", (e) => { start(e.clientY); grip.setPointerCapture(e.pointerId); }); grip.addEventListener("pointermove", (e) => { if (on) drag(e.clientY); }); grip.addEventListener("pointerup", end); grip.addEventListener("pointercancel", end);
    grip.addEventListener("click", () => { if (moved) { moved = false; return; } set(H > lo + 8 ? lo : wide() ? 200 : 134); done(); });
    // 달력 위에서 바로 아래로 끌기. 손가락이 움직인 것보다 1.5배 커짐. 화면이 맨 위일 때만 (아니면 보통 스크롤), 위로 미는 것은 늘 스크롤
    let t0 = null; box.addEventListener("touchstart", (e) => { const m = box.closest(".mn"); t0 = e.touches.length === 1 && m && m.scrollTop <= 0 && H < hi ? [e.touches[0].clientX, e.touches[0].clientY] : null; }, { passive: true });
    box.addEventListener("touchmove", (e) => { if (!t0) return; const x = e.touches[0].clientX - t0[0], y = e.touches[0].clientY - t0[1]; if (!on) { if (Math.abs(x) < 7 && Math.abs(y) < 7) return; if (y <= 0 || Math.abs(x) > y) { t0 = null; return; } start(t0[1], 1.5); } if (e.cancelable) e.preventDefault(); drag(e.touches[0].clientY); }, { passive: false });
    for (const k of ["touchend", "touchcancel"]) box.addEventListener(k, () => { if (t0 && on) end(); t0 = null; moved = false; });
    say();
  }
  // ---------------- 끌어서 옮기기: 마우스는 바로, 손가락은 길게 누른 뒤.  칸 = [data-d 날짜, data-p 사람(주간)]
  function dragger(box) {
    const at = (x, y) => { const c = document.elementFromPoint(x, y), e = c && c.closest("[data-d]"); return e && box.contains(e) ? e : null; };
    const pick = (x, y) => { const c = at(x, y), e = c && [...c.children].find((k) => { const r = k.getBoundingClientRect(); return k.evs && x >= r.left && x <= r.right && y >= r.top && y <= r.bottom; }); return e ? { el: e, c } : null; };
    let G = null, timer = null, raf = 0;
    const lit = (c) => { if (G.over === c) return; if (G.over) G.over.classList.remove("over"); G.over = c; if (c) c.classList.add("over"); };
    function begin(p, x, y) {
      if (!can()) return false; const no = refuse(p.el.evs); if (no) { toast(no); return false; }
      const r = p.el.getBoundingClientRect(), g = p.el.cloneNode(true); g.classList.add("ghost"); g.style.width = r.width + "px"; document.body.append(g); p.el.classList.add("lift");
      G = { p, g, over: null, dx: x - r.left, dy: y - r.top, x, y }; V.hold = true; put(); if (navigator.vibrate) try { navigator.vibrate(15); } catch (e) { /* 없어도 됨 */ } roll(); return true;
    }
    const put = () => { G.g.style.transform = `translate(${G.x - G.dx}px, ${G.y - G.dy}px)`; lit(at(G.x, G.y)); };
    // 가장자리로 가져가면 화면이 따라 움직임
    function roll() { raf = requestAnimationFrame(() => { if (!G) return; const b = box.getBoundingClientRect(), m = box.closest(".mn"), q = m.getBoundingClientRect(), left = Math.max(b.left, 0) + (box.classList.contains("wk") && !wide() ? 100 : 0), k = (d) => Math.sign(d) * Math.min(7, Math.abs(d) / 5); if (box.scrollWidth > box.clientWidth) { if (G.x < left + 24) box.scrollLeft += k(G.x - left - 24); else if (G.x > b.right - 40) box.scrollLeft += k(G.x - b.right + 40); } if (G.y < q.top + 40) m.scrollTop += k(G.y - q.top - 40); else if (G.y > q.bottom - 40) m.scrollTop += k(G.y - q.bottom + 40); lit(at(G.x, G.y)); roll(); }); }
    function end(ok) { clearTimeout(timer); timer = null; if (!G) return; cancelAnimationFrame(raf); const { p, over } = G; G.g.remove(); p.el.classList.remove("lift"); if (over) over.classList.remove("over"); G = null; V.hold = false; if (ok && over && over !== p.c) moveTo(p.el.evs, p.c.dataset, over.dataset); else draw(); }
    // 손가락
    let t0 = null; const off = () => { clearTimeout(timer); timer = null; t0 = null; };
    box.addEventListener("touchstart", (e) => { off(); if (e.touches.length !== 1) return end(false); const t = e.touches[0], p = pick(t.clientX, t.clientY); if (!p) return; t0 = [t.clientX, t.clientY]; timer = setTimeout(() => { if (t0) begin(p, ...t0); }, 380); }, { passive: true });
    box.addEventListener("touchmove", (e) => { const t = e.touches[0]; if (G) { e.stopImmediatePropagation(); if (e.cancelable) e.preventDefault(); G.x = t.clientX; G.y = t.clientY; put(); } else if (t0 && Math.hypot(t.clientX - t0[0], t.clientY - t0[1]) > 8) off(); }, { passive: false });
    box.addEventListener("touchend", (e) => { if (G) { if (e.cancelable) e.preventDefault(); end(true); } off(); }); box.addEventListener("touchcancel", () => { off(); end(false); });
    box.addEventListener("contextmenu", (e) => { if (t0 || G) e.preventDefault(); });
    // 마우스
    box.addEventListener("pointerdown", (e) => {
      if (e.pointerType !== "mouse" || e.button) return; const p = pick(e.clientX, e.clientY); if (!p) return; const x = e.clientX, y = e.clientY; let bad = false;
      const mv = (v) => { if (G) { G.x = v.clientX; G.y = v.clientY; put(); } else if (!bad && Math.hypot(v.clientX - x, v.clientY - y) > 6) bad = !begin(p, v.clientX, v.clientY); }, key = (v) => { if (v.key === "Escape") { v.stopPropagation(); up(null); } };
      const up = (v) => { window.removeEventListener("pointermove", mv); window.removeEventListener("pointerup", up); window.removeEventListener("keydown", key, true); if (G || bad) { const stop = (c) => { c.stopPropagation(); c.preventDefault(); }; window.addEventListener("click", stop, { capture: true, once: true }); setTimeout(() => window.removeEventListener("click", stop, true), 50); } end(!!v); };
      window.addEventListener("pointermove", mv); window.addEventListener("pointerup", up); window.addEventListener("keydown", key, true);
    });
  }
  // 옮길 수 없는 까닭 ("" = 옮길 수 있음)
  function refuse(L) {
    for (const e of L) { if (e.kind === "pj") return "과업 마감일은 현장조사의 과업에서 바꿉니다"; const x = S.items.get(e.id); if (!x) return "지워진 일정입니다"; if (e.sup) return "다른 팀 일정은 볼 수만 있습니다"; if (e.due) return "납품 기한은 정기점검의 보고서에서 바꿉니다"; if (x.kind === "round" && x.data.act) return "조사가 끝난 일정은 옮길 수 없습니다"; }
    if (L.length > 1 && L.some((e) => e.type === "업무")) return "업무는 주간에서 하나씩 옮겨 주세요";
    return "";
  }
  // from · to = 칸의 {d 날짜, p 사람 번호, n 이름, t 팀}.  p 가 없으면(월간) 날짜만
  function moveTo(L, from, to) {
    const n = T.diff(to.d, from.d), who = to.p !== from.p, was = [], now = [];
    if (who && (!from.p || !to.p)) { toast(from.p ? "사람이 있는 줄로 옮겨 주세요" : "팀 모두의 일정은 날짜만 옮길 수 있습니다"); return draw(); }
    if (who && L.some((e) => kindOf(e) === "rest")) { toast("휴가 · 교육 · 파견은 날짜만 옮길 수 있습니다"); return draw(); }
    for (const e of L) {
      const x = S.items.get(e.id), d = Object.assign({}, x.data); let team = x.team; was.push({ id: x.id, kind: x.kind, team: x.team, job: x.job, data: x.data });
      if (who) { d.w = (d.w || []).some((w) => w[0] === to.p) ? d.w.filter((w) => w[0] !== from.p) : d.w.map((w) => (w[0] === from.p ? [to.p, to.n] : w)); if (x.kind === "ev" && S.me.lead && d.w.length === 1 && +to.t && x.team) team = +to.t; }
      if (x.kind === "round") d.plan = T.addDay(d.plan, n); else { d.d0 = T.addDay(d.d0, n); if (d.d1) d.d1 = T.addDay(d.d1, n); }
      now.push({ id: x.id, kind: x.kind, team, job: x.job, data: d });
    }
    C.day = to.d; C.sx = null; if (V.tab === "cal") { C.y = +to.d.slice(0, 4); C.m = +to.d.slice(5, 7); }
    const off = [...new Map(now.flatMap((x) => (x.data.w || []).map((w) => [w[0], [w[1], busy(w[0], to.d, x.id)]]))).values()].filter((x) => x[1] === "휴가" || x[1] === "교육").map((x) => `${x[0]} 님은 그날 ${x[1]}입니다`);
    T.put(now); undo(`${L[0].s}${L.length > 1 ? ` 외 ${L.length - 1}건` : ""} · ${mdw(to.d)}요일${who ? ", " + to.n + " 님에게" : "로"} 옮겼습니다`, () => T.put(was), off.concat(!who && T.holiday(to.d) ? [`${T.holiday(to.d)}입니다`] : []).join(" · "));
  }

  // ---------------- 하루 일정 목록 (종류마다 묶음, 내 일이 먼저)
  const full = (d) => `${+d.slice(5, 7)}월 ${+d.slice(8)}일 ${wd(d)}요일`;
  function rows(L, before) {
    return KIND.map(([k, t]) => { const X = L.filter((e) => kindOf(e) === k).sort((a, b) => mine(b) - mine(a)); return X.length ? [h("div", { class: "gp " + COL[k] }, t, h("i", {}, String(X.length))), X.map((e) => h("button", { class: "it" + (mine(e) ? " me" : "") + (e.cut ? " cut" : ""), onclick: () => { if (before) before(); openEv(e)(); } },
      h("span", { class: "k" }, late(e) ? "지남" : e.kind === "pj" ? "마감" : e.type === "업무" ? "업무" : e.tm), h("span", { class: "g1" }, h("b", { class: "el" }, e.star ? "★ " : "", e.off && e.type !== "업무" && e.s !== e.type ? `${e.type} · ${e.s}` : e.s === "업무" && e.sub !== e.type ? e.sub : e.s), h("small", { class: "el" }, [e.sub !== e.s && e.sub !== e.type && !(e.type === "업무" && e.s === e.type) ? e.sub : "", ppl(e).map((x) => (T.isMe([x]) ? "나" : x[1])).join(", ")].filter(Boolean).join(" · "))), e.sup ? h("span", { class: "tag c-n" }, "지원") : e.sv && e.kind === "ev" ? today_(e) : e.ok || (e.done && !e.off && S.me.dept === "I") ? tag("완료", "g") : "", S.me.lead && (e.team || e.off) ? ttag(e.team) : ""))] : ""; });
  }
  const between = (a, b) => T.events(T.teams()).filter((e) => e.d >= a && e.d < b);
  function daySheet(d, p) {                                                          // p: 주간에서 고른 사람 {id, name, team}
    sheet((p ? p.name + " · " : "") + full(d), ({ close }) => { const all = between(d, T.addDay(d, 1)), L = all.filter((e) => seen(e) && (!p || p.has(e))), gone = p ? 0 : all.length - L.length, add = () => { close(); schedule({ day: d, w: p && p.id ? [[p.id, p.name]] : null, team: p && p.id ? p.team : null, done: seeDay }); };
      return { submit: add, body: [h("div", { class: "cd dl" }, L.length ? rows(L, close) : h("div", { class: "emp" }, gone ? "보이는 일정이 없습니다." : "일정이 없습니다."), gone ? h("button", { class: "more", onclick: () => { close(); showAll(); daySheet(d); } }, `숨긴 일정 ${gone}건 · 모두 보기`) : "")], foot: [TU.ok("+ 일정 등록")] }; });
  }

  // ---------------- 주간: 한 줄에 한 사람, 월요일부터 일요일까지. 칸을 누르면 자세히, 빈 칸은 그 사람 그 날 일정 등록
  function week(start, E, T0) {
    const p = pref(), days = Array.from({ length: 7 }, (_, i) => T.addDay(start, i)), lead = S.me.lead, man = (x) => ({ id: x.id, name: x.name, team: x.team, has: (e) => ppl(e).some((w) => w[0] === x.id) });
    const st = (t) => T.staff(t).filter((x) => !p.off.has(x.id) && (p.who === "all" || lead || x.id === S.me.id)).sort((a, b) => (b.id === S.me.id) - (a.id === S.me.id)).map(man);
    const known = new Set([...T.crew(), ...S.people.filter((x) => x.lead)].map((x) => x.id)), away = new Map(); for (const e of E) if (!e.sup) for (const [id, name] of ppl(e)) if (!known.has(id) && !p.off.has(id)) away.set(id, { id, name, team: 0 });
    const line = (x) => { const mineRow = x.id === S.me.id, n = E.filter(x.has).length;
      return [h("div", { class: "wn" + (mineRow ? " me" : ""), role: "rowheader" }, h("b", { class: "el" }, x.name), h("small", {}, mineRow ? "나" : n ? n + "건" : "")), days.map((d) => { const L = E.filter((e) => e.d === d && x.has(e)).sort((a, b) => KN.indexOf(kindOf(a)) - KN.indexOf(kindOf(b)));
        return h("button", { "data-d": d, "data-p": x.id, "data-n": x.name, "data-t": x.team, class: "wc" + (d === T0 ? " now" : "") + (mineRow ? " me" : ""), "aria-label": `${x.name} ${full(d)} 일정 ${L.length}건`, onclick: () => { C.day = d; if (L.length) daySheet(d, x); else schedule({ day: d, w: x.id ? [[x.id, x.name]] : null, team: x.id ? x.team : null, done: seeDay }); } },
          L.map((e) => { const k = kindOf(e); return own(h("span", { class: "wv " + COL[k] + (mineRow ? " me" : "") + (e.cut ? " cut" : "") }, e.star ? "★ " : "", k === "field" ? h("b", {}, e.s) : k === "work" ? [e.s !== e.type ? h("b", {}, e.s) : "", e.sub !== e.type ? h("i", {}, e.sub) : "", e.ok ? h("small", {}, "완료") : ""] : [h("b", {}, k === "due" ? dueName(e, late(e)) : e.type), k === "due" || e.s !== e.type ? h("i", {}, e.s) : ""], (k === "field" || /^\d|오전|오후/.test(e.tm)) ? h("small", {}, [e.tm, k === "field" && e.sub !== e.s ? e.sub : ""].filter(Boolean).join(" ")) : "", k === "field" && e.sv ? h("em", {}, fresh(e) ? "오늘 기록됨" : e.sv.st) : ""), [e]); })); })]; };
    const cut = (t, L) => (L.length ? [t ? h("div", { class: "wt" }, h("span", {}, t === "x" ? "다른 팀에서 지원" : T.nameOf(t))) : "", L.map(line)] : "");
    const team = { id: "", name: "팀 모두", team: 0, has: (e) => !ppl(e).length }, body = [E.some(team.has) ? line(team) : "", lead ? T.teams().filter((t) => p.who === "all" || +p.who === t).map((t) => cut(t, st(t))) : cut(0, st(S.me.team)), cut("x", [...away.values()].map(man))];
    const box = h("section", { class: "cd wk" }, h("div", { class: "wh" }), days.map((d, i) => h("div", { class: "wh" + (d === T0 ? " now" : "") + (i === 6 || T.holiday(d) ? " red" : "") }, h("span", {}, "월화수목금토일"[i]), h("b", {}, String(+d.slice(8))), T.holiday(d) ? h("small", {}, T.holiday(d)) : "")), body.flat(9));
    dragger(box);
    // 휴대폰: 이름은 왼쪽에 붙어 있고 요일은 좌우로 밀어 봄. 처음에는 고른 날이 보이게, 다시 그릴 때는 보던 자리 그대로
    if (!wide()) { box.addEventListener("scroll", () => { C.sx = [start, box.scrollLeft]; }, { passive: true }); requestAnimationFrame(() => { if (!box.isConnected) return; const i = days.indexOf(C.day), c = box.querySelectorAll(".wh"); box.scrollLeft = C.sx && C.sx[0] === start ? C.sx[1] : i > 0 ? c[i + 1].offsetLeft - c[0].offsetWidth : 0; }); }
    return box;
  }

  // ---------------- 골라 보기: 종류 · 사람 · 현장
  const folk = () => [...T.leads(), ...T.crew()];
  const hidden = () => { const p = pref(), ids = new Set(folk().map((x) => x.id)); return [...p.off].filter((x) => ids.has(x)).length + p.kind.size + p.site.size; };
  const viewBtn = () => { const p = pref(), n = hidden() - p.site.size, t = [p.site.size ? `현장 ${p.site.size}곳만` : "", n ? `${n}개 숨김` : ""].filter(Boolean); return h("button", { class: "bt vb" + (t.length ? " hid" : ""), onclick: () => (M0.viewer ? M0.viewer() : viewSheet()) }, ["골라 보기", ...t].join(" · ")); };
  // 지금 보는 기간에 있는 현장 + 골라 둔 현장
  function siteList() {
    const p = pref(), ws = T.addDay(C.day, -((T.D_(C.day).getDay() + 6) % 7)), m1 = `${C.y}-${String(C.m).padStart(2, "0")}-01`, [a, b] = p.view === "y" ? [`${C.y}-01-01`, `${C.y + 1}-01-01`] : p.view === "w" ? [ws, T.addDay(ws, window.PLAN_PC ? 7 * (p.h.weeks || 2) : 7)] : [T.addDay(m1, -6), T.addDay(m1, 37)], M = new Map([...p.site].map((s) => [nosp(s), s]));
    for (const e of between(a, b)) { const s = siteOf(e); if (s && !M.has(nosp(s))) M.set(nosp(s), s); }
    return [...M.values()].sort((x, y) => x.localeCompare(y, "ko"));
  }
  // 고르는 칸 세 묶음: 종류 · 사람은 끄고 켜기, 현장은 고른 것만 보기.  휴대폰은 창 viewSheet(), PC 는 왼쪽 칸 (team_plan/web/home.js viewer())
  function viewBody(paint) {
    const p = pref(), again = () => { keep(); paint(); draw(); }, flip = (set, k) => () => { if (set.has(k)) set.delete(k); else set.add(k); again(); }, only = (set, all, k) => () => { all.forEach((x) => (x === k ? set.delete(x) : set.add(x))); again(); };
    const line = (set, all, k, t, sub) => h("div", { class: "vr" }, TU.opt(!set.has(k), flip(set, k), TU.ck(!set.has(k)), h("span", { class: "g1" }, h("b", { class: "el" }, t), sub ? h("small", { class: "mu" }, sub) : "")), h("button", { class: "bt", "aria-label": t + "만 보기", onclick: only(set, all, k) }, "이것만"));
    const ST = folk(), ids = ST.map((x) => x.id), L = siteList(), on = (s) => [...p.site].find((x) => nosp(x) === nosp(s)), pick = (s) => () => { const o = on(s); if (o) p.site.delete(o); else p.site.add(s); again(); };
    const rows = L.map((s) => h("div", { class: "vr", "data-s": nosp(s).toLowerCase() }, TU.opt(!!on(s), pick(s), TU.ck(!!on(s)), h("span", { class: "g1" }, h("b", { class: "el", title: s }, s)))));
    return [TU.group("종류", h("div", { class: "vs" }, KIND.map(([k, t]) => line(p.kind, KN, k, t)))),
      TU.group("사람", h("div", { class: "vs" }, ST.map((x) => line(p.off, ids, x.id, x.name + (x.id === S.me.id ? " (나)" : ""), S.me.lead && !x.lead ? T.nameOf(x.team) : "")))),
      TU.group("현장", h("div", { class: "mu vh" }, p.site.size ? "고른 현장의 일정만 보입니다" : L.length ? "고르면 그 현장의 일정만 보입니다" : "지금 보는 기간에 적힌 현장이 없습니다"), L.length > 8 ? h("input", { class: "in vq", type: "search", placeholder: "현장 찾기", "aria-label": "현장 찾기", oninput: (e) => { const q = nosp(e.target.value).toLowerCase(); rows.forEach((r) => { r.hidden = !r.dataset.s.includes(q); }); } }) : "", h("div", { class: "vs" }, rows))];
  }
  function viewSheet() {
    sheet("보고 싶은 것만 고르기", ({ close, paint }) => ({ submit: close, foot: [h("button", { class: "bt", onclick: () => { showAll(); paint(); } }, "모두 보기"), TU.ok("확인")], body: viewBody(paint) }));
  }
  // 진단팀: 갈 일이 남았는데(조사전 · 추가조사) 앞으로 잡힌 일정이 없는 건물
  function noPlan() {
    if (S.me.dept !== "D") return "";
    const ts = S.me.lead && pref().who !== "all" ? [+pref().who] : T.teams(), L = T.surveys(ts).filter((x) => (x.st === "조사전" || x.st === "추가조사") && !T.visits(x.bid).length && (pref().who !== "me" || x.who.includes(S.me.name))).sort((a, b) => (a.end || "9").localeCompare(b.end || "9"));
    return L.length ? h("section", { class: "cd np" }, h("h3", {}, "일정 없는 건물", h("i", {}, String(L.length))), list("np", L.map((x) => h("div", { class: "it" }, h("button", { class: "g1 tx", onclick: () => siteSheet(x.bid) }, h("b", { class: "el" }, x.s), h("small", { class: "el" }, [x.st, x.who.join(", "), dueTxt(x)].filter(Boolean).join(" · "))), h("button", { class: "bt", "aria-label": x.s + " 일정 잡기", onclick: () => schedule({ bid: x.bid, day: C.day >= T.today() ? C.day : T.today(), done: seeDay }) }, "일정 잡기"))), 4)) : "";
  }
  function cal() {
    const p = pref(), W = wide(), T0 = T.today(), isW = p.view === "w", ws = T.addDay(C.day, -((T.D_(C.day).getDay() + 6) % 7)), we = T.addDay(ws, 6);
    const first = `${C.y}-${String(C.m).padStart(2, "0")}-01`, f0 = (T.D_(first).getDay() + 6) % 7, start = isW ? ws : T.addDay(first, -f0), n = isW ? 7 : Math.ceil((f0 + new Date(C.y, C.m, 0).getDate()) / 7) * 7;
    const E0 = between(start, T.addDay(start, n)), E = E0.filter(seen);
    const move = (k) => () => { if (isW) { seeDay(T.addDay(ws, 7 * k)); return; } const m = C.m - 1 + k; C.y += Math.floor(m / 12); C.m = ((m % 12) + 12) % 12 + 1; const q = `${C.y}-${String(C.m).padStart(2, "0")}-`; C.day = T0.startsWith(q) ? T0 : q + "01"; draw(); };
    const m = (d) => +d.slice(5, 7), dd = (d) => +d.slice(8), title = isW ? (W ? `${ws.slice(0, 4)}년 ${m(ws)}월 ${dd(ws)}일 ~ ${m(we) !== m(ws) ? m(we) + "월 " : ""}${dd(we)}일` : `${m(ws)}.${dd(ws)} ~ ${m(we) !== m(ws) ? m(we) + "." : ""}${dd(we)}`) : W ? `${C.y}년 ${C.m}월` : `${C.y === +T0.slice(0, 4) ? "" : C.y + "."}${C.m}월`, here = isW ? T0 >= ws && T0 <= we : first.slice(0, 7) === T0.slice(0, 7);
    const view = h("div", { class: "vw", role: "group", "aria-label": "보기" }, VIEWS.map(([k, t]) => h("button", { class: p.view === k ? "on" : "", "aria-pressed": String(p.view === k), onclick: () => { p.view = k; keep(); draw(); } }, t)));
    const now = here ? "" : h("button", { class: "bt", onclick: () => seeDay(T0) }, "오늘");
    const top = h("div", { class: "hd ch" }, h("h2", {}, title), h("button", { class: "bt sq", "aria-label": isW ? "지난주" : "지난달", onclick: move(-1) }, "‹"), h("button", { class: "bt sq", "aria-label": isW ? "다음 주" : "다음 달", onclick: move(1) }, "›"), W ? now : "", h("span", { class: "sp" }), view, h("button", { class: "bt p" + (W ? "" : " sq"), "aria-label": "일정 등록", onclick: () => schedule({ day: C.day, done: seeDay }) }, W ? "+ 일정 등록" : "+"));
    const bar = h("div", { class: "vbar" }, h("div", { class: "row wrap" }, chips(WHO(), p.who, (k) => { p.who = k; keep(); draw(); }), viewBtn(), W ? "" : now),
      h("div", { class: "row wrap leg" }, KIND.map(([, t, c]) => h("span", { class: "lg " + c }, h("i", {}), W ? t : t.replace(" · 기타", "").replace(" · 교육 · 파견", " 등"))), S.me.lead ? "" : h("span", { class: "lg c-b" }, h("i", { class: "me" }), W ? "진한 색은 내 일" : "내 일"), W ? h("span", { class: "mu" }, "일정을 끌면 옮겨집니다") : ""));
    if (isW) return h("main", { class: "mn" }, top, bar, W ? "" : h("div", { class: "mu", style: "text-align:center;margin:-4px 0 -6px" }, "‹ 좌우로 밀어서 보세요 ›  일정은 길게 눌러 옮기기"), week(ws, E, T0), E0.length > E.length ? h("button", { class: "bt", onclick: showAll }, `숨긴 일정 ${E0.length - E.length}건 · 모두 보기`) : "", noPlan());
    const by = {}; for (const e of E) (by[e.d] = by[e.d] || []).push(e);
    const M = { start, n, by, T0, ym: first.slice(0, 7) }, H = rowH(), box = h("section", { class: "cd mo" + (fits(H) ? " txt" : ""), style: `--dh:${H}px` }, [..."월화수목금토일"].map((x) => h("span", { class: "dw" }, x)), cellsOf(M, H)), grip = h("button", { class: "grip" }, h("i", { "aria-hidden": "true" }), h("span", {}, "")); dragger(box); pull(box, grip, M);
    const D = by[C.day] || [], gone = E0.filter((e) => e.d === C.day).length - D.length;
    return h("main", { class: "mn" }, top, bar, h("div", { class: "mbox" }, box, grip), W ? "" : h("section", { class: "cd dl" }, h("h3", {}, full(C.day), h("i", {}, D.length + "건"), h("span", { class: "sp" }), h("button", { class: "bt sq add", "aria-label": "이 날 일정 등록", onclick: () => schedule({ day: C.day, done: seeDay }) }, "+")),
      D.length ? rows(D) : h("div", { class: "emp" }, gone ? "보이는 일정이 없습니다." : "일정이 없습니다."), gone ? h("button", { class: "more", onclick: showAll }, `숨긴 일정 ${gone}건 · 모두 보기`) : ""), noPlan());
  }

  const M0 = { title: "일정관리", tabs: [["home", "업무홈"], ["cal", "캘린더"]], filter: false, render: (t) => (t === "home" ? home() : cal()), back: () => { if (V.tab !== "home") { go("home"); return true; } return false; } };
  TU.mount(window.PLAN_PC ? Object.assign(M0, { first: "home", tabs: [["all", "전체일정표"], ...M0.tabs] }, window.PLAN_PC({ TU, C, VIEWS, KIND, COL, kindOf, ppl, mine, seen, late, pref, keep, showAll, hidden, viewBtn, viewBody, WHO, cal, todo, list, openEv, daySheet, seeDay, dueName, between })) : M0);
  // 현장조사의 [다음 일정] 에서 넘어옴: 창을 닫으면 그 건물로 돌아감
  const box = STR.inbox(), o = box && box.data; if (o && o.bid && S.mode === "live") { go("cal"); schedule(Object.assign(o.ev ? { ev: o.ev } : { bid: o.bid }, { closed: () => STR.openSurvey && STR.openSurvey(o.pid, o.bid) })); }
})();
