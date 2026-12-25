// StrCAD 일정관리 — 업무홈 · 캘린더
//   업무홈: 직원 = 내 하루(할 일 3칸 + 우리 팀이 오늘 어디에) / 팀장 = 1팀 · 2팀 나눠 보기          → home()
//   캘린더: 직원 = 우리 팀 한 달 / 팀장 = 두 팀 + 사람 골라 보기                                   → cal()
//   자료와 계산은 ../../js/team.js (T), 일정 넣는 창은 ../_shared/team-ui.js 의 schedule()
"use strict";

(() => {
  const { T, S, V, h, wide, won, wd, mdw, tag, ttag, toast, go, draw, schedule } = TU;
  const C = { y: +T.today().slice(0, 4), m: +T.today().slice(5, 7), day: T.today(), off: new Set() };       // 보고 있는 달 · 고른 날 · 끈 사람
  const lab = (n) => (n < 0 ? `${-n}일 지남` : n === 0 ? "오늘" : `${n}일 남음`), tone = (n) => (n <= 0 ? "r" : n <= 7 ? "y" : "n");
  const item = (k, c, t, s, team, fn) => h("button", { class: "it", onclick: fn }, h("span", { class: "k c-" + c }, k), h("span", { class: "g1" }, h("b", { class: "el" }, t), h("small", { class: "el" }, s)), team, h("span", { class: "go", "aria-hidden": "true" }, "›"));
  const insp = (o) => () => { if (STR.openModule) STR.openModule("insp", o); };            // 정기점검의 그 자리로
  const openEv = (e) => () => { if (e.sup) return toast("다른 팀 일정은 볼 수만 있습니다"); if (e.kind === "ev") return schedule({ ev: e.id }); const x = S.items.get(e.id); if (x && x.data.act) insp(x.data.act && !x.data.del ? { tab: "rep", rep: x.id } : { tab: "proj", job: x.job, round: x.id })(); else schedule({ round: e.id }); };

  // ------------------------------------------------------------------ 업무홈
  // 할 일 세 묶음: [현장, 보고서(진단 = 조사), 확인할 일]
  function todo(ts, mineOnly) {
    const T0 = T.today(), lead = S.me.lead, L = T.events(T.teams()).filter((e) => e.d === T0 && !e.due && !e.off && (e.sup || ts.includes(e.team)) && (!mineOnly || T.isMe(e.w)));
    const a = [lead ? "오늘 현장" : "오늘 갈 현장", L.map((e) => item(e.tm, "n", e.s, [e.sub, lead ? T.names(e.w).join(", ") : e.sup ? "다른 팀 지원" : ""].filter(Boolean).join(" · "), "", openEv(e)))];
    if (S.me.dept === "D") {
      const X = T.surveys(ts).filter((x) => !mineOnly || x.who.includes(S.me.name)), end = (x) => (x.end ? T.diff(x.end, T0) : 999), op = (x) => () => { if (!STR.openSurvey || !STR.openSurvey(x.pid, x.bid)) toast("현장조사는 앱 안에서 열립니다"); };
      return [a, ["조사 마무리", X.filter((x) => x.n || x.pct).sort((p, q) => end(p) - end(q)).map((x) => item(x.pct == null ? "조사 중" : x.pct + "%", end(x) <= 7 ? "y" : "n", x.s, (x.target ? `검측점 ${x.n} / ${x.target}` : `검측점 ${x.n}점`) + (end(x) < 999 ? ` · 마감 ${lab(end(x))}` : ""), "", op(x)))],
        [lead ? "배정 · 준비할 일" : "확인할 일", X.filter((x) => !x.n && !x.pct).sort((p, q) => end(p) - end(q)).map((x) => item("조사 전", end(x) <= 14 ? "y" : "n", x.s, x.who.join(", ") + (end(x) < 999 ? ` · 마감 ${lab(end(x))}` : ""), "", op(x)))]];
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
    const L = T.events([0, 1, 2]).filter((e) => e.d === T.today() && !e.due), am = (e) => e.tm === "종일" || e.tm === "오전" || /^(0|1[01])/.test(e.tm), pm = (e) => e.tm === "종일" || e.tm === "오후" || /^(1[2-9]|2)/.test(e.tm);
    const slot = (E, full) => (E.length ? h("div", { class: "sl on" + (full ? " full" : "") + (E[0].off ? " t0" : "") }, h("b", { class: "el" }, `${E[0].tm} ${E[0].s}`), h("span", { class: "el" }, [E[0].sub !== E[0].s ? E[0].sub : "", E.length > 1 ? `외 ${E.length - 1}건` : ""].filter(Boolean).join(" · ") || "\u00a0")) : h("div", { class: "sl" }, h("b", {}, "비어 있음"), h("span", {}, "배정할 수 있음")));
    const P = T.staff(t);
    return P.length ? P.map((p) => { const E = L.filter((e) => (e.w.length ? e.w.some((x) => x[0] === p.id) : e.off)), a = E.filter(am), b = E.filter(pm), whole = a.length === 1 && b.length === 1 && a[0] === b[0]; return h("div", { class: "pp t" + t }, h("b", { class: "el" }, p.name), whole ? slot(a, true) : [slot(a), slot(b)]); }) : h("div", { class: "emp" }, "이 팀에 정해진 사람이 없습니다.");
  }
  function kpis(t) {
    const T0 = T.today(), n = T.events([t]).filter((e) => e.d === T0 && !e.due && !e.off && e.team === t).length, k = (a, b, c) => h("div", {}, h("span", { class: "mu" }, a), h("b", { class: c && b ? "c-" + c : "" }, String(b)));
    if (S.me.dept === "D") { const X = T.surveys([t]); return h("div", { class: "kp" }, k("오늘 현장", n), k("조사 중", X.filter((x) => x.n || x.pct).length, "a"), k("조사 전", X.filter((x) => !x.n && !x.pct).length, "y"), k("팀원", T.staff(t).length)); }
    const R = T.reports([t]); return h("div", { class: "kp" }, k("오늘 현장", n), k("기한 지남", R.filter((x) => T.left(x) < 0).length, "r"), k("검토할 것", R.filter((x) => x.data.rep === 2).length, "a"), k("날짜 미정", T.jobs([t]).filter((j) => !j.data.stop).reduce((a, j) => a + T.rounds(j.id).filter((x) => !x.data.act && !x.data.plan).length, 0)));
  }
  function home() {
    const T0 = T.today(), d = `${+T0.slice(5, 7)}월 ${+T0.slice(8)}일 ${wd(T0)}요일`, add = h("button", { class: "bt p", onclick: () => schedule({ done: seeDay }) }, "+ 일정 등록");
    if (!S.me.lead) return h("main", { class: "mn" },
      h("div", { class: "row" }, h("div", { class: "g1 hd" }, h("h2", {}, `${S.me.name} 님의 하루`), h("span", { class: "mu" }, d)), add),
      h("div", { class: "cols" }, todo([S.me.team], true).map(([t, L], i) => h("section", { class: "cd" }, h("h3", {}, t, h("i", {}, String(L.length))), list("h" + i, L, 4)))),
      h("section", { class: "cd" }, h("div", { class: "row", style: "padding:9px 12px" }, ttag(S.me.team), h("span", { class: "mu" }, `오늘 누가 어디에 · ${T.staff(S.me.team).length}명`)), board(S.me.team)));
    return h("main", { class: "mn" }, h("div", { class: "row" }, h("div", { class: "g1 hd" }, h("h2", {}, d)), add),
      h("div", { class: "pans" }, [1, 2].map((t) => { const [, b, c] = todo([t], false), seen = [...b[1], ...c[1]]; return h("section", { class: "pan t" + t }, h("h2", {}, T.nameOf(t)), kpis(t), h("div", { class: "cd" }, h("h3", {}, "오늘 누가 어디에"), board(t)), h("div", { class: "cd" }, h("h3", {}, "급한 일 · 확인할 일", h("i", {}, String(seen.length))), list("l" + t, seen, 5))); })));
  }

  // ------------------------------------------------------------------ 캘린더
  const seeDay = (d) => { C.day = d; C.y = +d.slice(0, 4); C.m = +d.slice(5, 7); go("cal"); };
  const short = (e) => (e.off ? `${e.type}${T.names(e.w).length ? " " + T.names(e.w).join(", ") : e.s !== e.type ? " " + e.s : ""}` : (e.due ? "기한 " : e.sup ? "지원 " : "") + e.s.split(" ")[0].replace(/지구$/, "") + " " + e.sub.replace(" 납품 기한", "").replace("/동바리", "").replace(" 지보공", "").replace(" 및 항발기", "").replace("타워크레인", "타워").replace("공사", "").replace("호기", "호"));
  // 색: 팀장 = 팀 색, 직원 = 예정 · 조사 완료
  const cls = (e) => (e.due ? (e.left <= 0 ? "c-r ln" : "c-y ln") : e.off ? "t0 ln" : e.sup ? "sup" : S.me.lead ? "t" + e.team : e.done ? "c-g" : "c-b");
  function cal() {
    const lead = S.me.lead, first = `${C.y}-${String(C.m).padStart(2, "0")}-01`, f0 = (T.D_(first).getDay() + 6) % 7, start = T.addDay(first, -f0), days = new Date(C.y, C.m, 0).getDate(), n = Math.ceil((f0 + days) / 7) * 7, end = T.addDay(start, n), T0 = T.today();
    const E0 = T.events(T.teams()).filter((e) => e.d >= start && e.d < end), E = E0.filter((e) => !lead || !e.w.length || e.w.some((x) => !C.off.has(x[0]))), by = {}; for (const e of E) (by[e.d] = by[e.d] || []).push(e);
    const move = (k) => () => { const m = C.m - 1 + k; C.y += Math.floor(m / 12); C.m = ((m % 12) + 12) % 12 + 1; const p = `${C.y}-${String(C.m).padStart(2, "0")}-`; C.day = T0.startsWith(p) ? T0 : p + "01"; draw(); };
    const cells = Array.from({ length: n }, (_, i) => {
      const d = T.addDay(start, i), L = (by[d] || []).slice().sort((a, b) => (b.due ? 1 : 0) - (a.due ? 1 : 0)), hol = T.holiday(d), red = hol || i % 7 === 6;
      return h("button", { class: "dy" + (d.slice(0, 7) !== first.slice(0, 7) ? " out" : "") + (d === C.day ? " sel" : "") + (d === T0 ? " now" : ""), "aria-label": `${+d.slice(5, 7)}월 ${+d.slice(8)}일 일정 ${L.length}건`, "aria-pressed": String(d === C.day), onclick: () => { C.day = d; draw(); } },
        h("span", { class: "n" + (red ? " red" : "") }, h("b", {}, String(+d.slice(8))), wide() && hol ? h("small", {}, hol) : ""),
        wide() ? [L.slice(0, L.length > 3 ? 2 : 3).map((e) => h("span", { class: "ev " + cls(e) }, (lead && e.done && !e.off ? "✓ " : "") + short(e))), L.length > 3 ? h("span", { class: "mu" }, `+${L.length - 2}건`) : ""] : h("span", { class: "dots" }, L.slice(0, 4).map((e) => h("i", { class: cls(e) }))));
    });
    const D = by[C.day] || [];
    const leg = h("div", { class: "row wrap" }, lead ? [ttag(1), ttag(2)] : [tag("예정", "b"), tag("조사 완료", "g")], S.me.dept === "I" ? tag("납품 기한", "y") : "", tag("휴가 · 회의", "n"));
    const who = lead ? h("section", { class: "cd who", "aria-label": "사람 골라 보기" }, [1, 2].map((t, i) => [i ? h("span", { class: "br" }) : "", ttag(t), i || wide() ? "" : "", T.staff(t).map((p) => { const on = !C.off.has(p.id), c = E0.filter((e) => !e.due && !e.off && e.d.slice(0, 7) === first.slice(0, 7) && e.w.some((x) => x[0] === p.id)).length; return h("button", { class: "p" + (on ? " on" : ""), style: `--kc:${t === 1 ? "#1D4ED8" : "#115E59"}`, "aria-pressed": String(on), onclick: () => { if (on) C.off.add(p.id); else C.off.delete(p.id); draw(); } }, TU.ck(on), p.name, h("i", { class: "mu" }, c + "건")); })])) : "";
    const day = h("section", { class: "cd dl" }, h("h3", {}, `${+C.day.slice(5, 7)}월 ${+C.day.slice(8)}일 ${wd(C.day)}요일`, h("i", {}, D.length + "건"), h("span", { class: "sp" }), h("button", { class: "bt sq add", "aria-label": "이 날 일정 등록", onclick: () => schedule({ day: C.day, done: seeDay }) }, "+")),
      D.length ? D.map((e) => h("button", { class: "it", onclick: openEv(e) }, h("span", { class: "bar " + cls(e) }), h("span", { class: "k" }, e.tm), h("span", { class: "g1" }, h("b", { class: "el" }, e.off && e.s !== e.type ? `${e.type} · ${e.s}` : e.s), h("small", { class: "el" }, [e.sub !== e.s && e.sub !== e.type ? e.sub : "", T.names(e.w).join(", ")].filter(Boolean).join(" · "))), e.sup ? h("span", { class: "tag c-n" }, "지원") : lead && (e.team || e.off) ? ttag(e.team) : e.done && !e.off ? tag("완료", "g") : "")) : h("div", { class: "emp" }, "일정이 없습니다."));
    return h("main", { class: "mn" }, h("div", { class: "hd" }, h("h2", {}, wide() ? `${C.y}년 ${C.m}월` : `${C.y === +T0.slice(0, 4) ? "" : C.y + "."}${C.m}월`), h("button", { class: "bt sq", "aria-label": "지난달", onclick: move(-1) }, "‹"), h("button", { class: "bt sq", "aria-label": "다음 달", onclick: move(1) }, "›"), first.slice(0, 7) !== T0.slice(0, 7) ? h("button", { class: "bt", onclick: () => seeDay(T0) }, "오늘") : "", h("span", { class: "sp" }), wide() ? leg : "", h("button", { class: "bt p", onclick: () => schedule({ day: C.day, done: seeDay }) }, "+ 일정 등록")),
      h("div", { class: "cal" + (lead ? " pick" : "") }, who, h("section", { class: "cd mo" }, [..."월화수목금토일"].map((x) => h("span", { class: "dw" }, x)), cells), wide() ? "" : leg, day));
  }

  TU.mount({ title: "일정관리", tabs: [["home", "업무홈"], ["cal", "캘린더"]], filter: false, render: (t) => (t === "home" ? home() : cal()), back: () => { if (V.tab !== "home") { go("home"); return true; } return false; } });
})();
