// StrCAD 일정관리 — 업무홈 · 캘린더
//   업무홈: 직원 = 내 하루(할 일 3칸 + 우리 팀이 오늘 어디에) / 팀장 = 1팀 · 2팀 나눠 보기          → home()
//   캘린더: 직원 = 우리 팀 한 달 / 팀장 = 두 팀. 내 일은 진한 색 + '나', 남의 일은 옅은 색 + 이름      → cal() · mine() · cls()
//           달력을 아래로 끌면 커지며 칸에 내용이 보임 → pull() · cellsOf(),  보고 싶은 것만 → viewSheet()
//   자료와 계산은 ../../js/team.js (T), 일정 넣는 창은 ../_shared/team-ui.js 의 schedule()
"use strict";

(() => {
  const { T, S, V, h, wide, won, wd, mdw, tag, ttag, toast, go, draw, schedule, sheet, chips } = TU;
  const C = { y: +T.today().slice(0, 4), m: +T.today().slice(5, 7), day: T.today() };       // 보고 있는 달 · 고른 날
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
  // 보기 설정 (기기가 사람마다 기억): who 모두 · 내 일 · 남의 일, off 끈 사람, kind 끈 종류, h 달력 한 줄 높이(휴대폰 · 탭 따로)
  const KIND = [["field", "현장 예정"], ["done", "조사 완료"], ["due", "납품 기한"], ["rest", "휴가 · 교육"], ["meet", "회의 · 기타"]], kindOf = (e) => (e.due ? "due" : e.off ? (e.type === "휴가" || e.type === "교육" ? "rest" : "meet") : e.done ? "done" : "field");
  const vkey = () => "plan.cal." + (S.mode === "demo" ? "demo." : "") + ((S.me || {}).id || ""); let P0 = null, pk = "";
  function pref() { if (P0 && pk === vkey()) return P0; pk = vkey(); let o = {}; try { o = JSON.parse(localStorage.getItem(pk) || "{}") || {}; } catch (e) { /* 처음 값으로 */ } P0 = { who: o.who || "all", off: new Set(o.off || []), kind: new Set(o.kind || []), h: o.h || {} }; return P0; }
  function keep() { const p = pref(); try { localStorage.setItem(pk, JSON.stringify({ who: p.who, off: [...p.off], kind: [...p.kind], h: p.h })); } catch (e) { /* 저장이 안 되면 이번만 */ } }
  // 내 일인가: 내가 가는 일정, 내가 쓰는 보고서 기한, 사람을 정하지 않은 우리 팀 회의
  const ppl = (e) => (e.due ? (e.au && e.au.length ? [e.au] : []) : e.w), mine = (e) => T.isMe(ppl(e)) || (e.off && !e.w.length && (e.team === 0 || e.team === S.me.team));
  const seen = (e) => { const p = pref(), w = ppl(e); return (p.who === "all" || mine(e) === (p.who === "me")) && !p.kind.has(kindOf(e)) && (!w.length || w.some((x) => !p.off.has(x[0]))); };
  const whoIs = (e) => { const n = ppl(e).map((x) => x[1]); return mine(e) ? "나" : n.length ? n[0] + (n.length > 1 ? ` 외 ${n.length - 1}` : "") : e.off ? "팀 모두" : ""; };
  const short = (e) => (e.off ? `${e.type}${e.s !== e.type ? " " + e.s : ""}` : (e.due ? "기한 " : e.sup ? "지원 " : "") + e.s.split(" ")[0].replace(/지구$/, "") + " " + e.sub.replace(" 납품 기한", "").replace("/동바리", "").replace(" 지보공", "").replace(" 및 항발기", "").replace("타워크레인", "타워").replace("공사", "").replace("호기", "호"));
  // 색: 내 일 = 진한 바탕(예정 파랑 · 완료 초록 · 기한 노랑/빨강), 남의 일 = 옅은 바탕(직원 회색, 팀장 팀 색)
  const cls = (e) => { const m = mine(e), d = e.left <= 0 ? "c-r" : "c-y"; return m ? "me " + (e.due ? d : e.off ? "t0" : e.done ? "c-g" : "c-b") : e.due ? d + " ln" : e.off ? "t0 ln" : S.me.lead ? "t" + e.team : "t0"; };

  // ---------------- 달력 크기: 아래로 끌면 한 줄이 높아지고, 높이에 맞춰 칸에 내용이 들어감
  const LIM = () => (wide() ? [112, 250] : [52, 150]), TXT = 84;                     // 한 줄 높이 [작게, 크게] · 글이 보이기 시작하는 높이 (px)
  const rowH = () => { const [a, b] = LIM(); return Math.min(b, Math.max(a, pref().h[wide() ? "w" : "n"] || a)); }, fits = (H) => (wide() ? Math.floor((H - 34) / 25) : H < TXT ? 0 : Math.floor((H - 30) / 33));
  const lines = (k, H) => Math.max(1, Math.min(4, Math.floor(((H - (wide() ? 32 : 28)) / Math.max(1, k) - (wide() ? 9 : 3)) / (wide() ? 18 : 14))));      // 일정 하나를 몇 줄까지
  function cellsOf(M, H) {
    const W = wide(), cap = fits(H);
    return Array.from({ length: M.n }, (_, i) => {
      const d = T.addDay(M.start, i), L = M.by[d] || [], hol = T.holiday(d), red = hol || i % 7 === 6, me = L.filter(mine).length, k = L.length > cap ? Math.max(1, cap - (W ? 1 : 0)) : cap;
      return h("button", { class: "dy" + (d.slice(0, 7) !== M.ym ? " out" : "") + (d === C.day ? " sel" : "") + (d === M.T0 ? " now" : ""), "aria-label": `${+d.slice(5, 7)}월 ${+d.slice(8)}일 일정 ${L.length}건${me ? `, 내 일 ${me}건` : ""}`, "aria-pressed": String(d === C.day), onclick: () => { C.day = d; draw(); } },
        h("span", { class: "n" + (red ? " red" : "") }, h("b", {}, String(+d.slice(8))), W && hol ? h("small", {}, hol) : "", !W && cap && L.length > k ? h("small", { class: "mu" }, "+" + (L.length - k)) : ""),
        cap ? [L.slice(0, k).map((e) => h("span", { class: "ev " + cls(e), style: `-webkit-line-clamp:${lines(Math.min(L.length, k + 1) - (W || L.length <= k ? 0 : 1), H)}` }, whoIs(e) ? h("b", {}, whoIs(e)) : "", " " + (e.done && !e.off ? "✓ " : "") + short(e))), W && L.length > k ? h("span", { class: "mu" }, `+${L.length - k}건`) : ""] : h("span", { class: "dots" }, L.slice(0, 4).map((e) => h("i", { class: cls(e) }))));
    });
  }
  function pull(box, grip, M) {                                                      // 끄는 동안 칸(.dy)은 그대로 두고 속만 바꿈 (칸을 없애면 끌기가 끊김)
    const [lo, hi] = LIM(); const look = (v) => fits(v) + "." + [1, 2, 3].map((k) => lines(k, v)); let H = rowH(), cap = look(H), y0 = 0, h0 = 0, gain = 1, on = false, moved = false;
    const say = () => { const big = H > lo + 8; grip.setAttribute("aria-expanded", String(big)); grip.lastChild.textContent = big ? "위로 끌면 작게" : "아래로 끌면 크게"; };
    const set = (v) => { H = Math.min(hi, Math.max(lo, v)); box.style.setProperty("--dh", H + "px"); if (look(H) !== cap) { cap = look(H); box.classList.toggle("txt", !!fits(H)); const N = cellsOf(M, H); box.querySelectorAll(".dy").forEach((e, i) => e.replaceChildren(...N[i].childNodes)); } say(); };
    const start = (y, g) => { gain = g || 1; y0 = y; h0 = H; on = true; moved = false; }, drag = (y) => { if (Math.abs(y - y0) > 6) moved = true; if (moved) set(h0 + (gain * (y - y0)) / (M.n / 7)); };
    const end = () => { if (!on) return; on = false; if (!moved) return; if (H < lo + 12) set(lo); else if (!wide() && H < TXT) set(H > h0 ? TXT : lo); done(); }, done = () => { pref().h[wide() ? "w" : "n"] = Math.round(H); keep(); };
    grip.addEventListener("pointerdown", (e) => { start(e.clientY); grip.setPointerCapture(e.pointerId); }); grip.addEventListener("pointermove", (e) => { if (on) drag(e.clientY); }); grip.addEventListener("pointerup", end); grip.addEventListener("pointercancel", end);
    grip.addEventListener("click", () => { if (moved) { moved = false; return; } set(H > lo + 8 ? lo : wide() ? 200 : 118); done(); });
    // 달력 위에서 바로 아래로 끌기. 손가락이 움직인 것보다 1.5배 커짐. 화면이 맨 위일 때만 (아니면 보통 스크롤), 위로 미는 것은 늘 스크롤
    let t0 = null; box.addEventListener("touchstart", (e) => { const m = box.closest(".mn"); t0 = e.touches.length === 1 && m && m.scrollTop <= 0 && H < hi ? [e.touches[0].clientX, e.touches[0].clientY] : null; }, { passive: true });
    box.addEventListener("touchmove", (e) => { if (!t0) return; const x = e.touches[0].clientX - t0[0], y = e.touches[0].clientY - t0[1]; if (!on) { if (Math.abs(x) < 7 && Math.abs(y) < 7) return; if (y <= 0 || Math.abs(x) > y) { t0 = null; return; } start(t0[1], 1.5); } if (e.cancelable) e.preventDefault(); drag(e.touches[0].clientY); }, { passive: false });
    for (const k of ["touchend", "touchcancel"]) box.addEventListener(k, () => { if (t0 && on) end(); t0 = null; moved = false; });
    say();
  }
  // ---------------- 보기 설정 창: 종류 · 사람을 골라 보기
  const hidden = () => { const p = pref(), ids = new Set(T.staff(0).map((x) => x.id)); return [...p.off].filter((x) => ids.has(x)).length + p.kind.size; };
  function viewSheet() {
    sheet("보고 싶은 것만 고르기", ({ close, paint }) => {
      const p = pref(), flip = (set, k) => () => { if (set.has(k)) set.delete(k); else set.add(k); keep(); paint(); draw(); }, L = KIND.filter(([k]) => S.me.dept === "I" || k !== "due"), only = (set, all, k) => () => { all.forEach((x) => (x === k ? set.delete(x) : set.add(x))); keep(); paint(); draw(); };
      const line = (set, all, k, t, sub) => h("div", { class: "vr" }, TU.opt(!set.has(k), flip(set, k), TU.ck(!set.has(k)), h("span", { class: "g1" }, h("b", { class: "el" }, t), sub ? h("small", { class: "mu" }, sub) : "")), h("button", { class: "bt", "aria-label": t + "만 보기", onclick: only(set, all, k) }, "이것만"));
      const ST = T.staff(0), ids = ST.map((x) => x.id), ks = L.map((x) => x[0]);
      return { submit: close, foot: [h("button", { class: "bt", onclick: () => { p.who = "all"; p.off.clear(); p.kind.clear(); keep(); paint(); draw(); } }, "모두 보기"), TU.ok("확인")], body: [
        TU.group("누구 일", chips(WHO, p.who, (k) => { p.who = k; keep(); paint(); draw(); })),
        TU.group("종류", h("div", { class: "vs" }, L.map(([k, t]) => line(p.kind, ks, k, t)))),
        TU.group("사람", h("div", { class: "vs" }, ST.map((x) => line(p.off, ids, x.id, x.name + (x.id === S.me.id ? " (나)" : ""), S.me.lead ? T.nameOf(x.team) : ""))))] };
    });
  }
  const WHO = [["all", "모두"], ["me", "내 일만"], ["you", "남의 일만"]];
  function cal() {
    const lead = S.me.lead, first = `${C.y}-${String(C.m).padStart(2, "0")}-01`, f0 = (T.D_(first).getDay() + 6) % 7, start = T.addDay(first, -f0), days = new Date(C.y, C.m, 0).getDate(), n = Math.ceil((f0 + days) / 7) * 7, end = T.addDay(start, n), T0 = T.today();
    const p = pref(), rank = (e) => (mine(e) ? 0 : 2) + (e.due ? 0 : 1), E0 = T.events(T.teams()).filter((e) => e.d >= start && e.d < end), by = {}; for (const e of E0) if (seen(e)) (by[e.d] = by[e.d] || []).push(e);
    for (const k in by) by[k].sort((a, b) => rank(a) - rank(b));
    const move = (k) => () => { const m = C.m - 1 + k; C.y += Math.floor(m / 12); C.m = ((m % 12) + 12) % 12 + 1; const p = `${C.y}-${String(C.m).padStart(2, "0")}-`; C.day = T0.startsWith(p) ? T0 : p + "01"; draw(); };
    const D = by[C.day] || [], gone = E0.filter((e) => e.d === C.day).length - D.length;
    const leg = h("div", { class: "row wrap leg" }, h("span", { class: "ev me c-b" }, h("b", {}, "나"), " 내 일"), h("span", { class: "ev me c-g" }, h("b", {}, "나"), " ✓ 조사 완료"), S.me.dept === "I" ? h("span", { class: "ev me c-y" }, h("b", {}, "나"), " 납품 기한") : "", lead ? [1, 2].map((t) => h("span", { class: "ev t" + t }, h("b", {}, "이름"), " " + T.nameOf(t))) : h("span", { class: "ev t0" }, h("b", {}, "이름"), " 남의 일"));
    const nh = hidden(), pick = h("div", { class: "row wrap" }, chips(WHO, p.who, (k) => { p.who = k; keep(); draw(); }), h("button", { class: "bt" + (nh ? " hid" : ""), onclick: viewSheet }, nh ? `골라 보기 · ${nh}개 숨김` : "골라 보기"));
    const who = lead && wide() ? h("section", { class: "cd who", "aria-label": "사람 골라 보기" }, [1, 2].map((t, i) => [i ? h("span", { class: "br" }) : "", ttag(t), i || wide() ? "" : "", T.staff(t).map((p) => { const off = pref().off, on = !off.has(p.id), c = E0.filter((e) => !e.due && !e.off && e.d.slice(0, 7) === first.slice(0, 7) && e.w.some((x) => x[0] === p.id)).length; return h("button", { class: "p" + (on ? " on" : ""), style: `--kc:${t === 1 ? "#1D4ED8" : "#115E59"}`, "aria-pressed": String(on), onclick: () => { if (on) off.add(p.id); else off.delete(p.id); keep(); draw(); } }, TU.ck(on), p.name, h("i", { class: "mu" }, c + "건")); })])) : "";
    const day = h("section", { class: "cd dl" }, h("h3", {}, `${+C.day.slice(5, 7)}월 ${+C.day.slice(8)}일 ${wd(C.day)}요일`, h("i", {}, D.length + "건"), h("span", { class: "sp" }), h("button", { class: "bt sq add", "aria-label": "이 날 일정 등록", onclick: () => schedule({ day: C.day, done: seeDay }) }, "+")),
      D.length ? D.map((e, i) => { const m = mine(e), t = !i || mine(D[i - 1]) !== m ? h("div", { class: "gp" + (m ? " me" : "") }, m ? "내 일" : "남의 일", h("i", {}, String(D.filter((x) => mine(x) === m).length))) : "";
        return [t, h("button", { class: "it" + (m ? " me" : ""), onclick: openEv(e) }, h("span", { class: "bar " + cls(e) }), h("span", { class: "k" }, e.tm), h("span", { class: "g1" }, h("b", { class: "el" }, e.off && e.s !== e.type ? `${e.type} · ${e.s}` : e.s), h("small", { class: "el" }, [e.sub !== e.s && e.sub !== e.type ? e.sub : "", ppl(e).map((x) => (T.isMe([x]) ? "나" : x[1])).join(", ")].filter(Boolean).join(" · "))), e.sup ? h("span", { class: "tag c-n" }, "지원") : e.done && !e.off ? tag("완료", "g") : "", lead && (e.team || e.off) ? ttag(e.team) : "")]; }) : h("div", { class: "emp" }, gone ? "보이는 일정이 없습니다." : "일정이 없습니다."),
      gone ? h("button", { class: "more", onclick: () => { p.who = "all"; p.off.clear(); p.kind.clear(); keep(); draw(); } }, `숨긴 일정 ${gone}건 · 모두 보기`) : "");
    const M = { start, n, by, T0, ym: first.slice(0, 7) }, H = rowH(), box = h("section", { class: "cd mo" + (fits(H) ? " txt" : ""), style: `--dh:${H}px` }, [..."월화수목금토일"].map((x) => h("span", { class: "dw" }, x)), cellsOf(M, H)), grip = h("button", { class: "grip" }, h("i", { "aria-hidden": "true" }), h("span", {}, "")); pull(box, grip, M);
    return h("main", { class: "mn" }, h("div", { class: "hd" }, h("h2", {}, wide() ? `${C.y}년 ${C.m}월` : `${C.y === +T0.slice(0, 4) ? "" : C.y + "."}${C.m}월`), h("button", { class: "bt sq", "aria-label": "지난달", onclick: move(-1) }, "‹"), h("button", { class: "bt sq", "aria-label": "다음 달", onclick: move(1) }, "›"), first.slice(0, 7) !== T0.slice(0, 7) ? h("button", { class: "bt", onclick: () => seeDay(T0) }, "오늘") : "", h("span", { class: "sp" }), h("button", { class: "bt p", onclick: () => schedule({ day: C.day, done: seeDay }) }, "+ 일정 등록")),
      h("div", { class: "vbar" }, pick, leg),
      h("div", { class: "cal" + (lead ? " pick" : "") }, who, h("div", { class: "mbox" }, box, grip), day));
  }

  TU.mount({ title: "일정관리", tabs: [["home", "업무홈"], ["cal", "캘린더"]], filter: false, render: (t) => (t === "home" ? home() : cal()), back: () => { if (V.tab !== "home") { go("home"); return true; } return false; } });
})();
