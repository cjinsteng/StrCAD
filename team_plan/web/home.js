// StrCAD PC 일정관리 — 업무홈(우리 팀 일정 · 내가 할 일) · 캘린더 연간.  주간표는 week.js, 월간과 일정 창은 앱의 modules/plan/app.js
//   업무홈 home(): 왼쪽 team() 우리 팀 일정 (날짜를 눌러 그날 보기) · soon() 마감과 회의,  오른쪽 mine() 내가 할 일 — 여기 적으면 주간표 내 줄에도 들어감 (같은 자료)
//   연간 year() · 골라 보기(종류 · 사람 · 현장) viewer() — 고르는 칸의 속은 앱의 modules/plan/app.js viewBody()
"use strict";

window.PLAN_PC = (X) => {
  const { T, S, V, h, tag, toast, can, go, draw, schedule, chips, wd, mdw } = TU, { C, pref, keep } = X, { SITE, Draft, monday } = WEEK;
  const H = { day: "", s: "", sub: "", when: "0", date: "", past: 0 };                               // 업무홈에서 고른 날 · 적는 중인 할 일 · 지난 일을 며칠 전까지
  const day_ = (d) => `${+d.slice(5, 7)}월 ${+d.slice(8)}일 ${wd(d)}요일`;
  const nextWork = (d) => { do d = T.addDay(d, 1); while (T.rest(d)); return d; };
  const words = (e) => { const s = e.s !== e.type ? e.s : "", b = e.sub !== e.type && e.sub !== e.s ? e.sub : ""; return [s || b || e.type, s && b ? b : ""]; };
  const badge = (e) => (e.ok ? tag("완료", "g") : e.type && e.type !== "업무" ? tag(e.type, X.COL[X.kindOf(e)].slice(2)) : e.kind === "round" ? tag("점검", "b") : "");
  const time = (e) => (["종일", "기한"].includes(e.tm) ? "" : e.tm);

  // ------------------------------------------------------------------ 우리 팀 일정
  function team(E) {
    const T0 = T.today(), ws = monday(H.day), days = Array.from({ length: 7 }, (_, i) => T.addDay(ws, i)), D = E.filter((e) => e.d === H.day && !e.due), one = (e) => { const [a, b] = words(e); return h("button", { class: "te" + (e.cut ? " cut" : ""), onclick: X.openEv(e) }, e.star ? h("i", { class: "st-s" }, "★") : "", h("b", {}, a), b ? h("span", {}, b) : "", time(e) ? h("small", {}, time(e)) : "", badge(e)); };
    const secs = WEEK.sections();
    return h("section", { class: "cd team" }, h("h3", {}, "우리 팀 일정", h("span", { class: "sp" }), h("button", { class: "bt sq", "aria-label": "지난주", onclick: () => { H.day = T.addDay(H.day, -7); draw(); } }, "‹"), H.day === T0 ? "" : h("button", { class: "bt", onclick: () => { H.day = T0; draw(); } }, "오늘"), h("button", { class: "bt sq", "aria-label": "다음 주", onclick: () => { H.day = T.addDay(H.day, 7); draw(); } }, "›"), h("button", { class: "bt p", onclick: () => { C.day = H.day; pref().view = "w"; keep(); go("cal"); } }, "주간표 열기")),
      h("div", { class: "dstrip" }, days.map((d, i) => { const hol = T.holiday(d); return h("button", { class: (d === H.day ? "on" : "") + (i > 4 || hol ? " red" : "") + (d === T0 ? " now" : ""), "aria-pressed": String(d === H.day), title: hol || null, onclick: () => { H.day = d; draw(); } }, "월화수목금토일"[i], h("b", {}, String(+d.slice(8))), hol ? h("small", {}, hol) : ""); })),
      secs.map((sec) => [secs.length > 1 ? h("div", { class: "tsec" }, T.nameOf(sec.t)) : "", sec.ppl.map((p) => { const L = D.filter((e) => e.w.some((w) => w[0] === p.id)); return h("div", { class: "tr" + (p.id === S.me.id ? " me" : "") }, h("b", { class: "nm" }, p.name), h("div", { class: "tl" }, L.length ? L.map(one) : h("span", { class: "mu" }, T.holiday(H.day) || "적은 일정이 없습니다"))); })]));
  }
  // 앞으로 2주의 마감 · 회의, 이번 주 비고
  function soon(E) {
    const T0 = T.today(), L = E.filter((e) => (e.due || !e.w.length || e.type === "납품" || e.type === "회의") && !e.cut && !e.ok && (e.due ? e.left <= 14 : e.d >= T0 && e.d <= T.addDay(T0, 14))).slice(0, 12), N = T.all("ev").filter((x) => x.data.type === "비고" && x.data.d0 === monday(H.day) && x.data.s).sort((a, b) => a.data.i - b.data.i);
    return [h("section", { class: "cd" }, h("h3", {}, "마감 · 회의", h("i", {}, String(L.length))), L.length ? L.map((e) => h("button", { class: "it", onclick: X.openEv(e) }, h("span", { class: "k" }, mdw(e.d)), h("span", { class: "g1" }, h("b", { class: "el" }, words(e)[0]), h("small", { class: "el" }, [words(e)[1], X.ppl(e).map((w) => w[1]).join(", ")].filter(Boolean).join(" · "))), e.due ? TU.dtag(e.left) : badge(e))) : h("div", { class: "emp" }, "2주 안에 잡힌 것이 없습니다.")),
      N.length ? h("section", { class: "cd" }, h("h3", {}, "비고", h("small", { class: "mu" }, `${mdw(monday(H.day))} 주`)), h("ul", { class: "nts" }, N.map((x) => h("li", { class: "nt-" + (x.data.c || "n") + (x.data.x ? " cut" : "") }, x.data.s)))) : ""];
  }

  // ------------------------------------------------------------------ 내가 할 일
  const act = (e, fn) => () => { if (!can()) return; const D = new Draft(), id = D.piece(e.id, S.me.id, e.d), x = id && D.get(id); if (!x) return; const d = { ...x.data }; fn(d, D, id); if (D.get(id)) D.set(id, { team: x.team, data: d }); D.done(); };
  const check = (on, fn, no) => h("button", { class: "ckb" + (on ? " on" : ""), role: "checkbox", "aria-checked": String(!!on), "aria-label": "완료", disabled: !!no, title: no || null, onclick: fn }, on ? "✓" : "");
  function line(e, to) {
    const [a, b] = words(e), no = e.sup ? "다른 팀 일정은 볼 수만 있습니다" : e.kind !== "ev" ? "정기점검에서 완료합니다" : "";
    return h("div", { class: "td" + (e.ok ? " ok" : "") + (e.cut ? " cut" : "") }, check(e.ok || (no && e.done), act(e, (d) => { if (d.ok) delete d.ok; else d.ok = 1; }), no), h("button", { class: "tx", onclick: X.openEv(e) }, e.star ? h("i", { class: "st-s" }, "★") : "", h("b", {}, a), b ? h("span", {}, b) : "", time(e) ? h("small", {}, time(e)) : ""), badge(e.ok ? { ...e, ok: 0 } : e),
      to && !no && e.type === "업무" ? h("button", { class: "bt sm", title: day_(to) + "에도 넣기", onclick: () => again(e, to) }, to === T.today() ? "오늘 이어서" : `${wd(to)}요일에도`) : "", no ? "" : h("button", { class: "bt sm x", "aria-label": a + " 지우기", onclick: () => { act(e, (d, D, id) => D.set(id, null))(); TU.undo("할 일을 지웠습니다", WEEK.undo); } }, "지우기"));
  }
  // 같은 일을 다른 날에도 (지난 기록은 그대로 둠)
  function again(e, to) {
    if (!can()) return; const x = S.items.get(e.id), d = x.data; if (T.events(T.teams()).some((y) => y.d === to && T.isMe(y.w) && y.s === e.s && y.sub === e.sub)) return toast("그날에 이미 있습니다");
    add({ type: d.type, s: d.s, sub: d.sub, ...(d.pj ? { pj: d.pj } : {}), d0: to, tm: d.tm, ...(d.pid ? { pid: d.pid, bid: d.bid } : {}), ...(d.co ? { co: d.co } : {}) }); toast(`${mdw(to)}요일에도 넣었습니다`);
  }
  const add = (o) => { const D = new Draft(); D.set(T.nid("ev"), { team: S.me.team, data: { d1: "", tm: "종일", w: [[S.me.id, S.me.name]], ...o } }); D.done(); };
  function form() {
    const T0 = T.today(), n = nextWork(T0), hold = { oncompositionstart: () => { V.hold = true; }, oncompositionend: () => { V.hold = false; } }, box = (k, a) => h("input", { class: "in", value: H[k], "data-f": "td-" + k, maxlength: 200, autocomplete: "off", oninput: (e) => { H[k] = e.target.value; }, ...hold, ...a }), sites = [...new Set([...T.coList().map((x) => T.coS(x.data)), ...T.all("ev").filter((x) => SITE.includes(x.data.type) && x.data.s && x.data.s !== x.data.type).map((x) => x.data.s).reverse(), ...T.jobs(T.teams()).map((j) => j.data.s)])].slice(0, 200);
    return h("form", { class: "addf", onsubmit: (e) => { e.preventDefault(); if (!can()) return; const s = H.s.trim(), sub = H.sub.trim(); if (!s && !sub) return toast("할 일을 적어 주세요"); const d0 = H.when === "0" ? T0 : H.when === "1" ? n : H.when === "x" ? "" : H.date || T0, d = { type: "업무", s: "", sub: "", d0 }; WEEK.write(d, 1, sub); if (s) WEEK.write(d, 0, s); H.sub = ""; V.hold = false; add(d); const f = document.querySelector('[data-f="td-sub"]'); if (f) f.focus(); } },
      box("s", { list: "tdSites", placeholder: "과업 (없으면 비움)", "aria-label": "과업", style: "flex:2" }), box("sub", { placeholder: "할 일을 적고 Enter", "aria-label": "할 일", style: "flex:4" }), h("datalist", { id: "tdSites" }, sites.map((x) => h("option", { value: x }))), h("button", { class: "bt p", type: "submit" }, "넣기"),
      h("div", { class: "row wrap", style: "flex-basis:100%" }, chips([["0", "오늘"], ["1", mdw(n)], ["d", "날짜 고르기"], ["x", "날짜 없이"]], H.when, (k) => { H.when = k; draw(); }), H.when === "d" ? h("input", { class: "in", type: "date", style: "width:auto", "aria-label": "날짜", value: H.date || T0, onchange: (e) => { H.date = e.target.value; } }) : ""));
  }
  function mine(E) {
    const T0 = T.today(), my = E.filter((e) => !e.due && T.isMe(e.w)), of = (f) => my.filter(f), ord = (L) => L.sort((a, b) => !!a.ok - !!b.ok), now = ord(of((e) => e.d === T0)), next = of((e) => e.d > T0 && e.d <= T.addDay(T0, 7) && !e.cut), free = T.all("ev").filter((x) => !x.data.d0 && !x.sup && T.isMe(x.data.w) && !x.data.ok);
    const from = T.addDay(T0, -H.past), past = of((e) => e.d < T0 && e.d >= from).reverse(), left = of((e) => e.d < T0 && e.d >= T.addDay(T0, -7) && e.type === "업무" && !e.ok && !e.cut).length, group = (L, to) => { const o = []; let d = ""; for (const e of L) { if (e.d !== d) o.push(h("div", { class: "dh" }, day_((d = e.d)))); o.push(line(e, to)); } return o; };
    const head = (t, n) => h("div", { class: "gh" }, t, h("i", {}, String(n)));
    return h("section", { class: "cd todo" }, h("h3", {}, "내가 할 일", h("small", { class: "mu" }, "적은 일은 주간표 내 줄에도 들어갑니다")), form(),
      head("오늘", now.filter((e) => !e.ok && !e.cut).length), now.length ? now.map((e) => line(e, nextWork(T0))) : h("div", { class: "emp" }, "오늘 할 일을 위 칸에 적어 보세요."),
      free.length ? [head("날짜 없는 일", free.length), free.map((x) => h("div", { class: "td" }, check(false, () => { if (!can()) return; const D = new Draft(); D.set(x.id, { team: x.team, data: { ...x.data, d0: T0, ok: 1 } }); D.done(); toast("오늘 한 일로 넣었습니다"); }), h("button", { class: "tx", onclick: () => schedule({ ev: x.id }) }, h("b", {}, x.data.s || T.subOf(x.data)), x.data.s && T.subOf(x.data) ? h("span", {}, T.subOf(x.data)) : ""), h("button", { class: "bt sm", onclick: () => { if (!can()) return; const D = new Draft(); D.set(x.id, { team: x.team, data: { ...x.data, d0: T0 } }); D.done(); } }, "오늘로"), h("button", { class: "bt sm x", onclick: () => { if (!can()) return; const D = new Draft(); D.set(x.id, null); D.done(); TU.undo("할 일을 지웠습니다", WEEK.undo); } }, "지우기")))] : "",
      next.length ? [head("앞으로 7일", next.length), group(next)] : "",
      H.past ? [head("지난 일", past.length), past.length ? group(past, T0) : h("div", { class: "emp" }, "적은 일이 없습니다.")] : "",
      h("button", { class: "more", onclick: () => { H.past += 14; draw(); } }, H.past ? `${H.past}일보다 더 지난 일 보기` : left ? `지난 일 보기 · 지난 7일 중 완료 표시 없는 것 ${left}건` : "지난 일 보기"));
  }
  function home() {
    const T0 = T.today(); if (!H.day) H.day = T0; const E = T.events(T.teams());
    const more = S.me.dept === "S" ? [] : X.todo(T.teams(), !S.me.lead).slice(1).filter((x) => x[1].length);                    // 점검팀: 보고서 · 청구 (앱과 같은 목록)
    return h("main", { class: "mn" }, h("div", { class: "hd" }, h("h2", {}, day_(T0)), h("span", { class: "mu" }, `${S.me.name} 님`), h("span", { class: "sp" }), h("button", { class: "bt", onclick: () => schedule({ day: T0 }) }, "+ 일정 등록 (여러 날 · 여러 사람)")),
      h("div", { class: "two" }, h("div", { class: "col" }, team(E), soon(E)), h("div", { class: "col" }, mine(E), more.map(([t, L], i) => h("section", { class: "cd" }, h("h3", {}, t, h("i", {}, String(L.length))), X.list("p" + i, L, 6))))));
  }

  // ------------------------------------------------------------------ 캘린더 위 줄 (주간 · 연간. 월간은 앱 것)
  // 골라 보기: 왼쪽 칸. 연간 · 월간 · 주간에 같이 걸리고, 열어 둔 것과 고른 것은 이 PC 가 기억
  const any = () => X.hidden() > 0 || pref().who !== "all", all = () => { WEEK.leave(); X.showAll(); };
  const calm = { onmousedown: (e) => { if (e.target.tagName !== "INPUT") e.preventDefault(); } };                 // 누르는 순간 적던 칸이 닫히며 단추가 바뀌지 않게
  const toggle = () => { WEEK.leave(); pref().h.panel = pref().h.panel ? 0 : 1; keep(); draw(); };
  function viewer(main) {
    if (!pref().h.panel) return main; const box = h("aside", { class: "vp", "data-keep": "viewer", "aria-label": "골라 보기", ...calm }, h("header", {}, h("b", {}, "골라 보기"), any() ? h("button", { class: "bt sm", onclick: all }, "모두 보기") : "", h("button", { class: "bt sm", onclick: toggle }, "접기")), X.viewBody(() => {}));
    box.addEventListener("click", (e) => { if (e.target.tagName !== "INPUT") WEEK.leave(); }, true); return h("div", { class: "vwr" }, box, main);
  }
  const views = () => h("div", { class: "vw", role: "group", "aria-label": "보기" }, X.VIEWS.map(([k, t]) => h("button", { class: pref().view === k ? "on" : "", "aria-pressed": String(pref().view === k), onclick: () => { WEEK.leave(); pref().view = k; keep(); draw(); } }, t)));
  const top = (title, move, here, extra) => h("div", { class: "hd ch" }, h("h2", {}, title), h("button", { class: "bt sq", "aria-label": "이전", onclick: () => move(-1) }, "‹"), h("button", { class: "bt sq", "aria-label": "다음", onclick: () => move(1) }, "›"), here ? "" : h("button", { class: "bt", onclick: () => X.seeDay(T.today()) }, "오늘"), extra || "", h("span", { class: "sp" }), views(), h("button", { class: "bt p", onclick: () => schedule({ day: C.day, done: X.seeDay }) }, "+ 일정 등록"));
  const filter = (leg) => h("div", { class: "vbar", ...calm }, h("div", { class: "row wrap" }, chips(X.WHO(), pref().who, (k) => { WEEK.leave(); pref().who = k; keep(); draw(); }), X.viewBtn(), any() && !pref().h.panel ? h("button", { class: "bt", onclick: all }, "모두 보기") : ""), leg === false ? "" : h("div", { class: "row wrap leg" }, X.KIND.filter((k) => k[0] !== "work").map(([, t, c]) => h("span", { class: "lg " + c }, h("i", {}), t))));

  function week() {
    const p = pref(), ws = monday(C.day), n = [1, 2, 4].includes(pref().h.weeks) ? pref().h.weeks : 2, we = T.addDay(ws, 7 * n - 1), T0 = T.today(), f = (d) => `${+d.slice(5, 7)}월 ${+d.slice(8)}일`;
    return h("main", { class: "mn wkm" }, top(`${ws.slice(0, 4)}년 ${f(ws)} ~ ${f(we)}`, (k) => { WEEK.leave(); X.seeDay(T.addDay(ws, 7 * k)); }, T0 >= ws && T0 <= T.addDay(ws, 6), h("div", { class: "vw", role: "group", "aria-label": "몇 주" }, [1, 2, 4].map((k) => h("button", { class: k === n ? "on" : "", "aria-pressed": String(k === n), onclick: () => { WEEK.leave(); C.day = ws; pref().h.weeks = k; keep(); draw(); } }, k + "주")))),
      filter(false), WEEK.view(X, ws, n, { key: any() ? JSON.stringify([p.who, [...p.off], [...p.kind], [...p.site]]) : "", who: (x) => !p.off.has(x.id) && (S.me.lead || p.who === "all" || x.id === S.me.id), team: (t) => !S.me.lead || p.who === "all" || +p.who === t, site: p.site.size > 0, all }), h("p", { class: "mu tip" }, "칸을 누르고 바로 적습니다. 앞 칸은 과업(↓ ↑ 로 고르고 Enter), 뒤 칸은 진행업무입니다. 진행업무 칸의 위 줄에는 ", S.me.dept === "I" ? "공정을, 아래 줄에는 시간이나 업무 내용을" : "프로젝트명을(있을 때만), 아래 줄에는 내용을", " 적습니다. 목록에서 고르거나 Alt+Enter 를 누르면 아래 줄로 갑니다. 같은 일이 이어지면 [이어쓰기 →]를 하루에 한 번씩 누르거나 고른 칸의 파란 점을 옆으로 끄세요. Enter 아래 칸 · Tab 오른쪽 칸 · Delete 지우기 · 여러 칸을 고르고 적은 뒤 Ctrl+Enter 는 모두 같은 글. 구글 시트에서 복사한 칸도 붙여넣을 수 있습니다."));
  }

  // ------------------------------------------------------------------ 연간: 열두 달.  점 = 그날 있는 종류, 달 아래 = 마감 · 회의
  function year() {
    const y = C.y, T0 = T.today(), by = new Map(), sum = {}; for (const e of T.events(T.teams())) if (e.d.startsWith(y + "-") && !e.cut && X.kindOf(e) !== "work" && X.seen(e)) { by.set(e.d, [...(by.get(e.d) || []), e]); const m = +e.d.slice(5, 7), k = X.kindOf(e); (sum[m] = sum[m] || {})[k] = ((sum[m] || {})[k] || new Set()).add(k === "field" ? e.s + e.d : k === "rest" ? e.d + e.type + T.names(e.w).join() : e.id + e.d); }
    const say = (e) => [X.kindOf(e) === "due" ? X.dueName(e, X.late(e)) : e.type || "점검", words(e)[0] !== e.type ? words(e)[0] : "", X.ppl(e).map((w) => w[1]).join(", ")].filter(Boolean).join(" · ");
    const month = (m) => {
      const first = `${y}-${String(m).padStart(2, "0")}-01`, n = new Date(y, m, 0).getDate(), f0 = (T.D_(first).getDay() + 6) % 7, c = sum[m] || {}, big = [...new Map(Array.from({ length: n }, (_, i) => by.get(T.addDay(first, i)) || []).flat().filter((e) => ["due", "meet"].includes(X.kindOf(e))).map((e) => [e.id, e])).values()];
      return h("section", { class: "cd ym" + (first.slice(0, 7) === T0.slice(0, 7) ? " cur" : "") }, h("button", { class: "yt", onclick: () => { C.m = m; C.day = T0.startsWith(first.slice(0, 8)) ? T0 : first; pref().view = "m"; keep(); draw(); } }, h("b", {}, m + "월"), h("span", {}, X.KIND.filter((k) => c[k[0]]).map(([k, t, col]) => h("i", { class: col }, `${k === "rest" ? "휴가 등" : t.split(" ")[0]} ${c[k].size}`)))),
        h("div", { class: "yg" }, [..."월화수목금토일"].map((x) => h("span", {}, x)), Array.from({ length: f0 }, () => h("span", {})), Array.from({ length: n }, (_, i) => { const d = T.addDay(first, i), L = by.get(d) || [], hol = T.holiday(d), K = X.KIND.filter((k) => L.some((e) => X.kindOf(e) === k[0])); return h("button", { class: ((f0 + i) % 7 > 4 || hol ? "red" : "") + (d === T0 ? " now" : ""), title: [day_(d) + (hol ? " · " + hol : ""), ...L.slice(0, 12).map(say), L.length > 12 ? `외 ${L.length - 12}건` : ""].filter(Boolean).join("\n"), "aria-label": `${day_(d)} 일정 ${L.length}건`, onclick: () => { C.day = d; C.m = m; pref().view = "w"; keep(); draw(); } }, String(i + 1), h("span", {}, K.map((k) => h("i", { class: k[2] })))); })),
        h("div", { class: "yl" }, big.slice(0, 3).map((e) => h("button", { class: X.COL[X.kindOf(e)], onclick: X.openEv(e) }, h("b", {}, String(+e.d.slice(8)) + "일"), " " + say(e))), big.length > 3 ? h("small", { class: "mu" }, `외 ${big.length - 3}건`) : ""));
    };
    return h("main", { class: "mn" }, top(`${y}년`, (k) => { C.y += k; C.day = `${C.y}${C.day.slice(4, 8)}01`; draw(); }, y === +T0.slice(0, 4)), filter(), h("div", { class: "year" }, Array.from({ length: 12 }, (_, i) => month(i + 1))));
  }

  let who = "";
  return { render: (t) => { const k = S.mode + (S.me && S.me.id + S.me.dept); if (k !== who) { who = k; WEEK.forget(); H.past = 0; H.s = H.sub = ""; } if (t === "all") return BOARD.view(); if (t === "home") return home(); const v = pref().view; return viewer(v === "w" ? week() : v === "y" ? year() : X.cal()); }, viewer: toggle, leave: () => WEEK.leave() };
};
