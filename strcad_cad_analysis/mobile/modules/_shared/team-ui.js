// StrCAD — 일정관리 · 정기점검 공용 화면 조각 (위 막대 · 창 · 일정 넣는 창). 자료와 계산은 mobile/js/team.js (T)
"use strict";

const TU = (() => {
  const T = STR.team || window.TEAM, S = T.S;
  // h("button", {class, onclick, …}, 글 · 요소 · 배열) → 요소.  글은 늘 글자로만 넣음 (HTML 로 해석하지 않음)
  function h(tag, a, ...kids) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(a || {})) { if (v == null || v === false) continue; if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else if (k === "value") e.value = v; else e.setAttribute(k, v === true ? "" : v); }
    if (tag === "button" && !(a && a.type)) e.type = "button";
    for (const c of kids.flat(3)) if (c != null && c !== false && c !== "") e.append(c);
    return e;
  }
  const wide = () => window.matchMedia("(min-width: 900px)").matches;
  const won = (n) => Math.round(n || 0).toLocaleString("ko-KR");
  const WD = "일월화수목금토", wd = (d) => WD[T.D_(d).getDay()], md = (d) => (d ? `${+d.slice(5, 7)}.${+d.slice(8)}` : ""), mdw = (d) => (d ? `${md(d)} ${wd(d)}` : "미정");
  const tag = (t, c) => h("span", { class: "tag c-" + c }, t), ttag = (t) => h("span", { class: "tag t" + t }, T.nameOf(t));
  const dtag = (n) => (n == null ? tag("없음", "w") : n < 0 ? tag(`${-n}일 지남`, "r") : n === 0 ? tag("오늘까지", "r") : tag(`${n}일 남음`, n <= 7 ? "y" : "n"));
  const STG = [["작성 전", "w"], ["작성 중", "y"], ["검토 중", "a"], ["납품 대기", "g"]];
  const chips = (L, on, fn) => h("div", { class: "chips" }, L.map(([k, t]) => h("button", { class: k === on ? "on" : "", "aria-pressed": String(k === on), onclick: () => fn(k) }, t)));
  const can = () => { if (S.as) { STR.toast("다른 사람 화면은 볼 수만 있습니다"); return false; } if (S.mode === "demo" || STR.canWork()) return true; STR.toast("뷰어 상태입니다"); return false; };
  const toast = (t) => STR.toast(t, 2600);

  // ------------------------------------------------------------------ 화면 틀
  const app = document.getElementById("app"); let M = null, last = "", auto = 0;
  const V = { tab: "", f: 0, hold: false };                     // f: 팀장이 고른 팀 (0 전체) · hold: 일정을 끄는 동안에는 다시 그리지 않음
  const vis = () => (S.me && S.me.lead && V.f && T.teams().includes(V.f) ? [V.f] : T.teams());
  function mount(m) { M = m; V.tab = m.first || m.tabs[0][0]; const off = T.on(draw, true); window.addEventListener("pagehide", () => { off(); T.look(""); }); window.addEventListener("resize", () => { const w = String(wide()); if (w !== mount.w) { mount.w = w; draw(); } }); mount.w = String(wide()); STR.onBack(back); if (STR.standalone && S.mode === "none") T.demo(); draw(); T.sync(); }
  function go(tab, o) { Object.assign(V, o || {}, { tab }); draw(); }
  function back() { if (sheets.length) { sheets[sheets.length - 1](); return true; } return !!(M.back && M.back()); }
  const NONE = { login: ["로그인이 필요합니다", "로그인하면 우리 팀 자료가 나옵니다."], load: ["불러오는 중", "잠시만 기다려 주세요."], wait: ["회사 확인을 기다리는 중입니다", "관리자가 회사를 확인하면 내 팀을 정하고 쓸 수 있습니다."], team: ["아직 팀이 정해지지 않았습니다", "내 부서와 팀을 정하면 우리 팀 일정이 나옵니다."],
    server: ["서버 준비 전입니다", "계정 서버에 팀 기능이 아직 들어가지 않았습니다."], offline: ["인터넷 연결이 필요합니다", "처음 한 번은 인터넷이 있어야 자료를 받습니다."], error: ["자료를 받지 못했습니다", "잠시 뒤 다시 열어 주세요."] };
  function draw() {
    if (V.hold || !M) return;
    const foc = document.activeElement, fk = foc && app.contains(foc) && foc.dataset.f, sel = fk && foc.selectionStart;
    const mn0 = app.querySelector(".mn"), key = V.tab + V.f + (S.me && S.me.id + S.me.dept), top = mn0 && last === key ? mn0.scrollTop : 0, dr0 = app.querySelector("[data-keep]"), dt = dr0 ? dr0.scrollTop : 0;
    const bar = h("div", { class: "tt" }, h("button", { class: "bk", "data-str-close": true }, "← 홈"), h("h1", {}, M.title));
    if (S.me && M.dept && S.me.dept !== M.dept && S.me.all && Date.now() - auto > 15000) { auto = Date.now(); T.see(M.dept); if (!S.me || S.me.dept !== M.dept) return; auto = 0; }      // 모든 부서를 보는 사람은 정기점검을 열면 점검 부서로 (연습은 바로, 아니면 받은 뒤 다시 그림)
    const deptBad = S.me && M.dept && S.me.dept !== M.dept, ok = S.mode !== "none" && !deptBad;
    if (ok) bar.append(h("div", { class: "seg", role: "tablist" }, M.tabs.map(([k, t]) => h("button", { role: "tab", "aria-selected": String(V.tab === k), class: V.tab === k ? "on" : "", onclick: () => { if (M.leave) M.leave(); go(k); } }, t))));
    bar.append(h("span", { class: "sp" }));
    if (ok && S.me.lead && M.filter) bar.append(teamSeg((k) => { if (M.leave) M.leave(); V.f = k; draw(); }));
    if (ok) bar.append(deptSeg(seeDept)); if (S.me) bar.append(meBtn());
    const out = [];
    if (S.mode === "demo") out.push(h("div", { class: "demo" }, h("span", {}, "연습 (예시 자료 · 저장 안 됨)"), h("select", { "aria-label": "보는 사람", onchange: (e) => { if (M.leave) M.leave(); V.f = 0; T.demo(e.target.value); } }, T.ROLES.map(([k, t]) => h("option", { value: k, selected: S.me.id === k }, t))), h("span", { class: "sp" }), STR.standalone ? "" : h("button", { class: "bt", onclick: () => { if (M.leave) M.leave(); V.f = 0; T.endDemo(); } }, "연습 끝내기")));
    if (S.as) out.push(asBar());
    out.push(bar);
    if (S.mode === "live") { const n = Object.keys(S.pend).length; if (S.msg) out.push(h("div", { class: "net" }, `${S.msg} · ${n ? `아직 못 보낸 것 ${n}개는 연결되면 보냅니다` : "마지막으로 받은 자료입니다"}`)); }
    if (!ok) { const [t, s] = deptBad ? ["정기점검팀만 쓰는 메뉴입니다", "진단팀은 현장조사와 일정관리를 씁니다."] : NONE[S.why] || NONE.error; out.push(h("div", { class: "mn" }, h("div", { class: "none" }, h("b", {}, t), h("p", {}, s), S.why === "team" && !deptBad ? h("button", { class: "bt p", onclick: myTeam }, "내 팀 정하기") : "", S.why === "load" || S.mode === "demo" ? "" : h("button", { class: "bt" + (S.why === "team" ? "" : " p"), onclick: () => T.demo() }, "예시로 둘러보기")))); }
    else if (!M.frame) out.push(...[M.render(V.tab)].flat().filter(Boolean));
    if (M.frame) out.splice(0, out.length, M.frame({ ok, none: deptBad ? ["정기점검팀만 쓰는 메뉴입니다", "진단팀은 현장조사와 일정관리를 씁니다."] : NONE[S.why] || NONE.error, body: () => [M.render(V.tab)].flat().filter(Boolean) }));      // PC: 틀을 직접 그림 (inspection_report/web/home.js)
    app.replaceChildren(...out); last = key;
    const mn = app.querySelector(".mn"), dr = app.querySelector("[data-keep]"); if (mn && top) mn.scrollTop = top; if (dr && dr0 && dr.dataset.keep === dr0.dataset.keep) dr.scrollTop = dt;
    if (fk) { const e = app.querySelector(`[data-f="${fk}"]`); if (e) { e.focus(); if (sel != null) e.setSelectionRange(sel, sel); } }
  }

  // ------------------------------------------------------------------ 창.  build(닫기, 다시 그리기) → {body, foot, submit}
  const sheets = [];
  function sheet(title, build, onclose) {
    const from = document.activeElement, box = h("form", { role: "dialog", "aria-modal": "true", "aria-label": title, novalidate: true }), ov = h("div", { class: "sh" }, box);
    const close = () => { const i = sheets.indexOf(close); if (i < 0) return; sheets.splice(i, 1); ov.remove(); if (from && from.isConnected) from.focus(); if (onclose) onclose(); };
    let submit = null;
    const err = h("span", { class: "err", role: "alert" });
    const fail = (t) => { err.textContent = t; return false; };
    const paint = () => { const o = box.querySelector(".bd"), y = o ? o.scrollTop : 0, r = build({ close, paint, fail }); submit = r.submit; err.textContent = "";
      box.replaceChildren(h("header", {}, h("h2", {}, title), h("button", { class: "bt", onclick: close }, "닫기")), h("div", { class: "bd" }, r.body), h("footer", {}, err, r.foot)); box.querySelector(".bd").scrollTop = y; };
    box.addEventListener("submit", (e) => { e.preventDefault(); if (submit) submit(); });
    paint(); document.body.append(ov); sheets.push(close); return close;
  }
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && sheets.length) sheets[sheets.length - 1](); });
  // 바꾼 뒤 아래에 잠깐 뜨는 [되돌리기]
  let ub = null, ut = null;
  function undo(text, fn, warn) { if (ub) ub.remove(); clearTimeout(ut); const off = () => { if (ub) ub.remove(); ub = null; }; ub = h("div", { class: "undo", role: "status" }, h("span", { class: "g1" }, text, warn ? h("b", {}, warn) : ""), h("button", { class: "bt", onclick: () => { off(); fn(); } }, "되돌리기")); document.body.append(ub); ut = setTimeout(off, 8000); }
  // 전화 걸기: 번호가 하나면 바로, 여럿이면 고르는 창.  L = [[회사, 이름, 전화]]
  const tel = (n) => "tel:" + String(n).replace(/[^\d+]/g, ""), link = (href, t, c) => h("a", { class: "bt lk " + (c || ""), href }, t);
  function callBtn(L) { L = (L || []).filter((c) => c[2]); return !L.length ? "" : L.length === 1 ? link(tel(L[0][2]), "전화") : h("button", { class: "bt", onclick: () => sheet("누구에게 전화할까요", ({ close }) => ({ foot: h("button", { class: "bt", onclick: close }, "닫기"), body: h("section", { class: "cd" }, L.map((c) => h("div", { class: "it" }, h("span", { class: "g1" }, h("b", {}, c[1] || c[0]), h("small", {}, c[1] ? c[0] : "")), link(tel(c[2]), c[2], "p")))) })) }, "전화"); }
  const mapBtn = (addr) => h("button", { class: "bt", onclick: () => STR.openUrl("https://map.kakao.com/?q=" + encodeURIComponent(addr)) }, "길찾기");      // 카카오맵에서 주소 찾기 (현장조사의 지도 버튼과 같은 곳)
  let fid = 0;
  const field = (lb, input) => { const id = "f" + ++fid; input.id = id; return h("div", { class: "f" }, h("label", { for: id }, lb), input); };
  const group = (lb, ...k) => h("div", { class: "f", role: "group", "aria-label": lb }, h("span", { class: "lb" }, lb), k);
  const input = (o, k, a) => h("input", Object.assign({ class: "in", value: o[k] == null ? "" : o[k], oninput: (e) => { o[k] = e.target.value; } }, a));
  const ok = (t) => h("button", { class: "bt p", type: "submit" }, t);
  const opt = (on, fn, ...k) => h("button", { class: "op" + (on ? " on" : ""), "aria-pressed": String(!!on), onclick: fn }, k);
  const ck = (on) => h("span", { class: "ck", "aria-hidden": "true" }, on ? "✓" : "");

  // ------------------------------------------------------------------ 내 팀: 자리 정하기 · 허가 · 사람 관리 · 팀 수
  //   place(F, n, paint) 부서 · 직급 · 팀 고르는 칸 (내 것과 남의 것이 같이 씀),  규칙은 T.free() · T.may() 와 서버의 team_my
  const seatOf = (x) => ({ dept: x ? x.dept : "", role: x ? x.role : "staff", team: x ? x.team : 0, teams: x ? [...x.teams] : [] });
  function place(F, n, paint, roles) {
    const N = F.dept ? Array.from({ length: n[F.dept] }, (_, i) => i + 1) : [], lead = F.role === "lead";
    return [group("부서", chips(Object.entries(T.DN), F.dept, (k) => { F.dept = k; F.team = 0; F.teams = []; paint(); })), group("직급", chips(roles.map((k) => [k, T.ROLE[k]]), F.role, (k) => { F.role = k; F.team = 0; F.teams = []; paint(); })),
      F.dept && (lead || F.role === "staff") ? group(lead ? "맡은 팀 (여러 팀을 고를 수 있습니다)" : "팀", h("div", { class: "chips" }, N.map((t) => { const on = lead ? F.teams.includes(t) : F.team === t; return h("button", { class: on ? "on" : "", "aria-pressed": String(on), onclick: () => { if (lead) F.teams = on ? F.teams.filter((x) => x !== t) : [...F.teams, t].sort((a, b) => a - b); else F.team = t; paint(); } }, t + "팀"); }))) : ""];
  }
  const placeBad = (F) => (!F.dept ? "부서를 골라 주세요" : F.role === "staff" && !F.team ? "팀을 골라 주세요" : F.role === "lead" && !F.teams.length ? "맡은 팀을 골라 주세요" : "");
  function myTeam() {
    let R = null, F = null, err = "", busy_ = false;
    sheet("내 팀", ({ close, paint, fail }) => {
      const take = (r) => { R = r; F = seatOf(r.req || r.me); }, act = async (what, v, say) => { if (busy_) return; busy_ = true; try { const r = await T.my(what, v); if (r.error && !r.n) return fail(r.error); take(r); paint(); if (r.error) return fail(r.error); if (say) toast(typeof say === "function" ? say(r) : say); } catch (e) { fail(e.offline ? "인터넷 연결이 필요합니다" : e.status === 404 ? "서버 준비 전입니다" : e.message || "하지 못했습니다"); } finally { busy_ = false; } };
      if (!R && !err) T.my().then((r) => { if (r.error || r.wait) err = r.error || NONE.wait[1]; else take(r); paint(); }, (e) => { err = e.offline ? "인터넷 연결이 필요합니다." : e.status === 404 ? "계정 서버에 직급 · 팀 기능이 아직 들어가지 않았습니다." : "불러오지 못했습니다."; paint(); });
      if (!R) return { body: h("div", { class: "nt" }, err || "불러오는 중입니다."), foot: h("button", { class: "bt", onclick: close }, "닫기") };
      const same = JSON.stringify(seatOf(R.me)) === JSON.stringify(F), now = R.admin || T.free(R.me, F), bad = placeBad(F), who = (x) => (x.length ? `${x.slice(0, 3).join(", ")}${x.length > 3 ? ` 외 ${x.length - 3}명` : ""} 님` : "앱 관리자");
      const line = (name, sub, ...b) => h("div", { class: "it" }, h("span", { class: "g1" }, h("b", { class: "el" }, name), h("small", {}, sub)), b);
      return { body: [h("section", { class: "cd" }, line(R.name || "나", [R.admin ? "프로그램 관리자 (모든 부서 · 모든 팀)" : "", R.me ? T.seat(R.me) : R.admin ? "직급은 정하지 않아도 됩니다" : "아직 팀을 정하지 않았습니다"].filter(Boolean).join(" · ")), R.req ? h("div", { class: "it" }, h("span", { class: "g1" }, h("b", {}, T.seat(R.req) + " 허가를 기다리는 중"), h("small", {}, who(R.req.who) + "이 허가하면 바뀝니다")), h("button", { class: "bt", onclick: () => act("cancel", {}, "요청을 거두었습니다") }, "요청 거두기")) : ""),
        R.todo.length ? h("section", { class: "cd" }, h("h3", {}, "허가할 것", h("i", {}, String(R.todo.length))), R.todo.map((x) => line(x.name, `${T.seat(x.from)} › ${T.seat(x.to)}`, h("button", { class: "bt", "aria-label": x.name + " 거절", onclick: () => act("no", { id: x.id, at: x.at }, "거절했습니다") }, "거절"), h("button", { class: "bt p", "aria-label": x.name + " 허가", onclick: () => act("ok", { id: x.id, at: x.at }, "허가했습니다") }, "허가")))) : "",
        place(F, R.n, paint, T.RK), h("div", { class: "nt" }, bad || (same ? "지금 내 자리입니다." : now ? "저장하면 바로 바뀝니다." : F.role === "staff" ? "옮겨 갈 팀의 팀장이 허가하면 바뀝니다. 그때까지는 지금 팀으로 씁니다." : `${F.role === "lead" ? "실장" : F.role === "chief" ? "본부장" : "관리자나 대표"} 또는 더 위 직급이 허가하면 바뀝니다.`)),
        R.crew.length ? h("section", { class: "cd" }, h("h3", {}, "사람 관리", h("i", {}, String(R.crew.length))), R.crew.map((x) => line(x.name, T.seat(x.role ? x : null), R.admin && x.role && S.mode === "live" ? h("button", { class: "bt", "aria-label": x.name + " 화면 보기", onclick: () => { close(); if (M.leave) M.leave(); V.f = 0; T.look(x.id); } }, "화면 보기") : "", h("button", { class: "bt", "aria-label": x.name + " 팀 바꾸기", onclick: () => give(R, x, (r) => { take(r); paint(); }) }, "바꾸기")))) : "",
        R.count.length ? h("section", { class: "cd" }, h("h3", {}, R.count.length > 1 ? "부서마다 몇 팀인가요" : "우리 부서는 몇 팀인가요"), R.count.map((d) => [d, T.DN[d]]).map(([d, t]) => line(t, `1팀 ~ ${R.n[d]}팀`, h("button", { class: "bt", disabled: R.n[d] < 2, "aria-label": t + " 팀 줄이기", onclick: () => act("count", { dept: d, n: R.n[d] - 1 }) }, "−"), h("b", {}, R.n[d] + "팀"), h("button", { class: "bt", disabled: R.n[d] > 8, "aria-label": t + " 팀 늘리기", onclick: () => act("count", { dept: d, n: R.n[d] + 1 }) }, "+")))) : ""],
      foot: [h("button", { class: "bt", onclick: close }, "닫기"), same ? "" : ok(now ? "저장" : "허가 요청")],
      submit: () => { if (same) return close(); if (bad) return fail(bad); act("set", F, (r) => (r.done ? `${T.seat(r.me)}(으)로 바꿨습니다` : "허가를 요청했습니다")); } };
    });
  }
  // 다른 사람의 자리 바꾸기 (자기가 허가할 수 있는 자리까지만)
  function give(R, x, done) {
    const F = seatOf(x.role ? x : null), can_ = (y) => R.admin || T.may(R.me, y), roles = T.RK.filter((k) => R.admin || Object.keys(T.DN).some((d) => T.may(R.me, { dept: d, role: k, team: R.me.teams[0] })));
    sheet(x.name + " 님의 팀", ({ close, paint, fail }) => ({
      body: [h("div", { class: "mu" }, "지금: " + T.seat(x.role ? x : null)), place(F, R.n, paint, roles)], foot: [h("button", { class: "bt", onclick: close }, "취소"), ok("저장")],
      submit: async () => { const bad = placeBad(F) || (can_(F) ? "" : "내가 맡지 않은 부서나 팀입니다. 본인이 [내 팀]에서 요청하면 그 팀의 팀장이 허가합니다"); if (bad) return fail(bad); try { const r = await T.my("give", { id: x.id, ...F }); if (r.error) return fail(r.error); close(); done(r); toast(`${x.name} 님: ${T.seat(F)}`); } catch (e) { fail(e.offline ? "인터넷 연결이 필요합니다" : e.message || "하지 못했습니다"); } },
    }));
  }
  // 위 막대의 팀 고르기 · 부서 고르기.  팀이 넷이 넘으면 펼침 목록
  const teamSeg = (fn) => { const L = T.teams(), O = [[0, "전체"], ...L.map((t) => [t, t + "팀"])]; if (L.length < 2) return ""; return L.length > 4 ? h("select", { class: "in tsel", "aria-label": "보는 팀", onchange: (e) => fn(+e.target.value) }, O.map(([k, t]) => h("option", { value: k, selected: V.f === k }, t))) : h("div", { class: "seg" }, O.map(([k, t]) => h("button", { class: V.f === k ? "on" : "", "aria-pressed": String(V.f === k), onclick: () => fn(k) }, t))); };
  const deptSeg = (fn) => (S.me && S.me.all && !(M && M.dept) ? h("select", { class: "in tsel", "aria-label": "보는 부서", onchange: (e) => fn(e.target.value) }, Object.entries(T.DN).map(([k, t]) => h("option", { value: k, selected: S.me.dept === k }, t))) : "");
  const seeDept = (d) => { if (M.leave) M.leave(); V.f = 0; T.see(d); };
  // 프로그램 관리자가 직원 화면을 보고 있을 때 맨 위 줄 (PC 정기점검은 home.js frame() 이 넣음)
  const asBar = () => (S.as ? h("div", { class: "demo as", role: "status" }, h("span", {}, S.me ? `${S.me.name} 님(${T.title()})이 보는 화면입니다 · 볼 수만 있음` : "직원 화면을 불러오는 중"), h("span", { class: "sp" }), h("button", { class: "bt", onclick: () => { if (M.leave) M.leave(); V.f = 0; T.look(""); } }, "내 화면으로")) : "");
  const meBtn = () => S.as ? h("span", { class: "me" }, S.me.name) : h("button", { class: "bt meb", "aria-label": `내 팀: ${S.me.name} ${T.title()}${S.todo ? `, 허가할 것 ${S.todo}건` : ""}`, onclick: myTeam }, h("span", { class: "tag t" + (S.me.lead ? 0 : S.me.team) }, T.myTeams()), h("span", { class: "me" }, S.me.name), S.todo ? h("i", {}, "허가 " + S.todo) : "");

  // 그날 그 사람이 바쁜가 (휴가 · 교육 · 다른 일정. 사무실 업무는 빼고). skip = 지금 고치는 일정
  function busy(id, d, skip) { const L = T.events(T.teams()).filter((e) => e.d === d && !e.due && !e.cut && e.type !== "업무" && e.id !== skip && e.w.some((x) => x[0] === id)), o = L.find((e) => e.off); return o ? o.type : L.length ? "일정 있음" : ""; }
  const TIMES = ["오전", "오후", "종일"], TYPES = [["현장", "현장"], ["업무", "업무"], ["파견", "파견"], ["휴가", "휴가"], ["교육", "교육"], ["회의", "회의"], ["기타", "기타"]];

  // ------------------------------------------------------------------ 진행 단계 (현장조사의 건물마다): 조사전 · 조사중 · 추가조사 · 보고서작성 · 완료
  const SG = { 조사전: "w", 조사중: "a", 추가조사: "y", 보고서작성: "n", 완료: "g" }, stag = (st) => tag(st, SG[st] || "w");
  const dueTxt = (x) => { const n = x.end ? T.diff(x.end, T.today()) : null; return n == null ? "" : n < 0 ? `마감 ${-n}일 지남` : n === 0 ? "오늘 마감" : `마감 ${n}일 남음`; };
  const nextTxt = (bid) => { const v = T.visits(bid)[0]; return v ? (v.data.d0 <= T.today() ? "오늘 일정" : mdw(v.data.d0) + " 예정") : "일정 없음"; };
  // 일정에서 바로 새 과업 만들기 (현장조사의 과업 목록에 들어감)
  function newTask(done) {
    const F = { name: "", kind: "", end: "", blds: "", addr: "", who: S.me.lead ? [] : [S.me.name] };
    sheet("새 과업", ({ close, paint, fail }) => ({
      body: [h("div", { class: "nt" }, "현장조사의 과업 목록에도 바로 들어갑니다. 건물 개요와 도면은 나중에 현장조사에서 채우면 됩니다."),
        field("과업 이름", input(F, "name", { maxlength: 80, placeholder: "예: 가온빌딩 정밀안전진단" })),
        group("과업 구분", chips(["정밀안전진단", "정밀점검", "내진성능평가", "구조검토", "리모델링"].map((k) => [k, k]), F.kind, (k) => { F.kind = F.kind === k ? "" : k; paint(); })),
        h("div", { class: "g2 one" }, field("건물 이름 (여러 동이면 쉼표로)", input(F, "blds", { maxlength: 200, placeholder: "예: 본관, 별관" })), field("마감 날짜", h("input", { class: "in", type: "date", value: F.end, onchange: (e) => { F.end = e.target.value; } }))),
        field("주소 (길찾기에 씁니다)", input(F, "addr", { maxlength: 120, placeholder: "없으면 비워 두세요" })),
        group("담당자", h("div", { class: "ops" }, T.staff(0).map((p) => { const on = F.who.includes(p.name); return opt(on, () => { F.who = on ? F.who.filter((n) => n !== p.name) : [...F.who, p.name]; paint(); }, ck(on), h("b", { class: "g1 el" }, p.name)); })))],
      foot: [h("button", { class: "bt", onclick: close }, "취소"), ok("과업 만들기")],
      submit: () => {
        if (!F.name.trim()) return fail("과업 이름을 적어 주세요"); if (!F.who.length) return fail("담당자를 골라 주세요");
        const r = T.addTask({ name: F.name.trim(), kind: F.kind, end: F.end, addr: F.addr.trim(), who: F.who, blds: [...new Set(F.blds.split(/[,，]/).map((x) => x.trim()).filter(Boolean))] });
        if (!r) return fail("과업을 만들지 못했습니다. 현장조사를 한 번 연 뒤 다시 해 주세요"); close(); done(r);
      } }));
  }
  // 어느 건물인가요: 우리 팀 건물 먼저, [회사 전체] 로 나머지.  F.bid 를 고르면 한 줄로 접힘
  function sitePick(F, paint, pickBld) {
    const cur = T.site(F.bid) || (F.bid ? { s: F.s, who: [], st: "" } : null);      // PC 에는 현장조사 목록이 없으므로 저장해 둔 이름만
    if (cur) return group("어느 건물인가요", h("div", { class: "op on one" }, h("span", { class: "g1" }, h("b", {}, cur.s), h("small", { class: "mu" }, [cur.who.join(", "), dueTxt(cur)].filter(Boolean).join(" · "))), cur.st ? stag(cur.st) : "", h("button", { class: "bt", onclick: () => { F.bid = F.pid = ""; paint(); } }, "바꾸기")));
    const box = h("div", { class: "ops one" }), N = 6;
    const fill = () => {
      const q = (F.q || "").replace(/\s/g, "").toLowerCase(), end = (x) => x.end || "9999", hit = (L) => L.filter((x) => !q || (x.s + x.who.join("")).replace(/\s/g, "").toLowerCase().includes(q)).sort((a, b) => end(a).localeCompare(end(b)));
      const mine = hit(T.surveys(T.teams())), L = F.every ? hit(T.surveys(T.teams(), true)) : mine, out = L.slice(0, F.more ? 200 : N), rest = L.length - out.length;
      box.replaceChildren(...out.map((x) => { const nx = nextTxt(x.bid); return opt(false, () => pickBld(x), h("span", { class: "g1" }, h("b", {}, x.s), h("small", { class: "mu" }, [nx, dueTxt(x)].filter(Boolean).join(" · "))), stag(x.st)); }),
        ...(L.length ? [] : [h("div", { class: "nt" }, q ? "찾는 건물이 없습니다." : F.every ? "진행 중인 과업이 없습니다." : "우리 팀 이름이 들어간 과업이 없습니다.")]),
        ...(rest > 0 ? [h("button", { class: "bt", onclick: () => { F.more = 1; fill(); } }, `${rest}개 더 보기`)] : []));
    };
    fill();
    return group("어느 건물인가요", h("input", { class: "in", type: "search", "aria-label": "건물 찾기", placeholder: "과업, 건물, 담당자 이름으로 찾기", value: F.q || "", oninput: (e) => { F.q = e.target.value; fill(); } }),
      h("div", { class: "row wrap", style: "margin:7px 0" }, !T.wholeCo() ? "" : chips([[0, "우리 팀"], [1, "회사 전체"]], F.every ? 1 : 0, (k) => { F.every = k; F.more = 0; paint(); }), h("span", { class: "sp" }), h("button", { class: "bt", onclick: () => newTask((r) => { pickBld(T.site(r.bid)); toast("현장조사에 과업을 만들었습니다"); }) }, "+ 새 과업")),
      box, h("button", { class: "more", onclick: () => { F.free = 1; paint(); } }, "과업이 아닌 곳이면 직접 적기"));
  }

  // ------------------------------------------------------------------ 일정 넣기 · 고치기.  o = {round: 회차 id} | {ev: 일정 id} | {day} | {bid: 현장조사 건물}.  o.closed = 창이 닫힌 뒤
  function schedule(o = {}) {
    if (!can()) return;
    const ins = S.me.dept === "I", R0 = o.round && S.items.get(o.round), E0 = o.ev && S.items.get(o.ev), src = R0 || E0, d0 = src ? src.data : {};
    if (src && src.sup) { toast("다른 팀 일정은 볼 수만 있습니다"); return; }
    const F = { type: E0 ? d0.type : o.type || (S.me.dept === "S" ? "업무" : "현장"), job: R0 ? R0.job : "", rid: o.round || "", s: T.coName(d0) || d0.s || "", pj: d0.pj || "", sub: d0.sub || "", d: (R0 ? d0.plan : d0.d0) || o.day || T.today(), d1: d0.d1 || "", tm: d0.tm || (S.me.dept === "S" ? "종일" : "오전"), w: (d0.w || o.w || []).slice(), team: src ? src.team : o.team || T.teams()[0], pid: d0.pid || "", bid: d0.bid || "", free: (E0 || ins || S.me.dept === "S" || !T.hasSites()) && !d0.bid ? 1 : 0 };
    // 건물을 고르면 이름 · 담당자를 채움 (사람을 직접 고른 뒤에는 그대로 둠)
    const take = (x) => { F.pid = x.pid; F.bid = x.bid; F.s = x.s; if (!F.sub && x.st === "추가조사") F.sub = "추가조사"; const P0 = T.staff(0).filter((p) => x.who.includes(p.name)); if (P0.length && (!F.w.length || F.w === F.auto)) F.w = F.auto = P0.map((p) => [p.id, p.name]); if (S.me.lead && P0.length && T.teams().includes(P0[0].team)) F.team = P0[0].team; };
    if (!src && o.bid) { const x = T.site(o.bid); if (x) take(x); }
    const lead = S.me.lead, atSite = () => F.type === "현장" || F.type === "납품" || F.type === "업무" || F.type === "파견";
    sheet(R0 ? "날짜 · 사람 정하기" : E0 ? "일정 고치기" : "일정 등록", ({ close, paint, fail }) => {
      const byRound = ins && F.type === "현장" && !E0, bySite = !ins && F.type === "현장" && !F.free, J = byRound ? T.jobs(T.teams()).filter((j) => !j.data.stop) : [];
      if (byRound && !F.job && J.length) { F.job = (J.find((j) => j.team === F.team) || J[0]).id; }
      const open = byRound && F.job ? T.rounds(F.job).filter((x) => !x.data.act) : [];
      if (byRound && !R0 && !open.some((x) => x.id === F.rid)) F.rid = (open.find((x) => !x.data.plan) || open[0] || {}).id || "";
      const team = byRound ? (S.items.get(F.job) || {}).team || 0 : F.team, ppl = team || F.type === "회의" ? T.staff(team) : T.staff(0);
      const set = (k, v) => () => { F[k] = v; paint(); };
      const dIn = h("input", { class: "in", type: "date", value: F.d, onchange: (e) => { if (e.target.value) { F.d = e.target.value; if (F.d1 && F.d1 < F.d) F.d1 = F.d; paint(); } } });
      const names = byRound || R0 ? [] : [...new Set([...T.surveys(T.teams()).map((x) => x.s).slice(0, 12), ...T.coList().map((x) => T.coS(x.data))])];
      const body = [
        src ? "" : group("무슨 일정인가요", chips(ins ? TYPES : [TYPES[0], ["납품", "납품"], ...TYPES.slice(1)], F.type, (k) => { F.type = k; if (k === "회의" && lead) F.team = 0; else if (!F.team) F.team = T.teams()[0]; paint(); })),
        R0 ? h("div", {}, h("b", { style: "display:block;font-size:17px" }, (T.jobOf(R0) || { data: {} }).data.s), T.rName(d0)) : "",
        byRound && !R0 ? (J.length ? group("어느 용역인가요", h("div", { class: "ops" }, J.map((j) => opt(j.id === F.job, () => { F.job = j.id; F.rid = ""; F.w = []; paint(); }, h("b", { class: "g1 el" }, j.data.s), lead ? ttag(j.team) : "")))) : h("div", { class: "nt" }, "등록된 용역이 없습니다. 정기점검의 용역관리에서 먼저 용역을 등록해 주세요.")) : "",
        byRound && !R0 && J.length ? group("어느 회차인가요", open.length ? h("div", { class: "ops" }, open.map((x) => opt(x.id === F.rid, () => { F.rid = x.id; paint(); }, h("span", { class: "g1" }, h("b", { class: "el" }, T.rName(x.data)), h("small", { class: "mu" }, x.data.plan ? "예정 " + mdw(x.data.plan) : "날짜 미정"))))) : h("div", { class: "nt" }, "남은 회차가 없습니다. 용역 상세에서 회차를 더할 수 있습니다.")) : "",
        bySite ? [sitePick(F, paint, (x) => { take(x); paint(); }), group("무슨 조사인가요", chips([...new Set(["외관조사", "하중조사", "재료시험", "추가조사", ...(F.sub ? [F.sub] : [])])].map((k) => [k, k]), F.sub, (k) => { F.sub = F.sub === k ? "" : k; paint(); }), h("input", { class: "in", style: "margin-top:7px", "aria-label": "조사 이름 직접 적기", maxlength: 60, placeholder: "다른 조사면 직접 적기", onchange: (e) => { F.sub = e.target.value.trim(); paint(); } }))] : "",
        !ins && F.type === "현장" && F.free && T.hasSites() ? h("button", { class: "bt", onclick: () => { F.free = 0; paint(); } }, "현장조사의 과업에서 고르기") : "",
        !byRound && !R0 && lead ? group("어느 팀 일정인가요", chips([...T.teams().map((t) => [t, T.nameOf(t)]), ...(F.type === "현장" ? [] : [[0, T.DN[S.me.dept] + " 부서 모두"]])], F.team, (k) => { F.team = k; F.w = []; paint(); })) : "",
        !byRound && !bySite && !R0 ? h("div", { class: "g2 one" }, field(atSite() ? "현장 이름" : "제목", input(F, "s", { list: "svNames", maxlength: 60, placeholder: atSite() ? "예: 가온빌딩 본관" : F.type })), atSite() ? field(ins ? "공정 (없으면 비워 두세요)" : "프로젝트 (없으면 비워 두세요)", input(F, "pj", { maxlength: 60, placeholder: ins ? "예: 흙막이 2차" : "예: 본관 증축" })) : "", field(F.type === "현장" ? "무슨 조사인가요" : F.type === "업무" ? "무슨 일인가요" : "덧붙일 말", input(F, "sub", { maxlength: 200, placeholder: F.type === "현장" ? "예: 외관조사" : F.type === "업무" ? "예: 보고서 검토" : "없으면 비워 두세요" })), h("datalist", { id: "svNames" }, names.map((n) => h("option", { value: n })))) : "",
        h("div", { class: "g2 one" }, field(byRound || R0 ? "날짜" : "시작 날짜", dIn), byRound || R0 ? "" : field("끝 날짜 (하루면 비워 두세요)", h("input", { class: "in", type: "date", min: F.d, value: F.d1, onchange: (e) => { F.d1 = e.target.value; } })),
          group("시간", h("div", { class: "row wrap" }, chips(TIMES.map((x) => [x, x]), F.tm, (k) => { F.tm = k; paint(); }), h("input", { class: "in", type: "time", "aria-label": "정확한 시각", style: "width:auto;min-width:130px", value: /^\d/.test(F.tm) ? F.tm : "", onchange: (e) => { F.tm = e.target.value || "종일"; paint(); } })))),
        group(F.type === "회의" ? "누가 가나요 (비우면 팀 모두)" : F.type === "현장" ? "누가 가나요" : "누구 일정인가요", h("div", { class: "ops" }, ppl.map((p) => { const on = F.w.some((x) => x[0] === p.id), y = busy(p.id, F.d, src && src.id); return opt(on, () => { F.w = on ? F.w.filter((x) => x[0] !== p.id) : [...F.w, [p.id, p.name]]; paint(); }, ck(on), h("span", { class: "g1" }, h("b", { class: "el" }, p.name), h("small", { class: y ? "c-r" : "c-g", style: "color:var(--ci)" }, y || "비어 있음"))); }), F.w.filter((x) => !ppl.some((p) => p.id === x[0])).map((x) => opt(true, () => { F.w = F.w.filter((y) => y !== x); paint(); }, ck(true), h("span", { class: "g1" }, h("b", {}, x[1]), h("small", { class: "mu" }, "다른 팀"))))),
          lead && byRound || lead && R0 ? h("div", { style: "margin-top:8px" }, h("span", { class: "mu" }, "다른 팀에서 지원"), h("div", { class: "chips", style: "margin-top:5px" }, T.staff(0).filter((p) => p.team !== team && !F.w.some((x) => x[0] === p.id)).map((p) => h("button", { onclick: () => { F.w = [...F.w, [p.id, p.name]]; paint(); } }, "+ " + p.name)))) : ""),
      ];
      const foot = [E0 ? h("button", { class: "bt x", onclick: () => { if (confirm("이 일정을 지울까요?")) { close(); T.del(E0.id); toast("일정을 지웠습니다"); } } }, "지우기") : R0 && d0.plan ? h("button", { class: "bt x", onclick: () => { close(); T.edit(R0.id, { data: { plan: "", w: [] } }); toast("날짜를 비웠습니다"); } }, "날짜 비우기") : "", h("button", { class: "bt", onclick: close }, "취소"), ok(src ? "저장" : "일정에 넣기")];
      const submit = () => {
        if (byRound || R0) {
          if (!F.rid) return fail("회차를 골라 주세요"); if (!F.w.length) return fail("갈 사람을 골라 주세요");
          close(); T.edit(F.rid, { data: { plan: F.d, tm: F.tm, w: F.w } });
        } else {
          if (bySite && !F.bid) return fail("건물을 골라 주세요"); if ((F.type === "현장" || F.type === "납품") && !F.s.trim()) return fail("현장 이름을 적어 주세요"); if (F.type === "업무" && !F.s.trim() && !F.sub.trim() && !F.pj.trim()) return fail("무슨 일인지 적어 주세요"); if (F.type !== "회의" && F.type !== "기타" && !F.w.length) return fail("사람을 골라 주세요");
          if (F.d1 && (F.d1 < F.d || T.diff(F.d1, F.d) > 365)) return fail("끝 날짜를 확인해 주세요");
          const same = E0 && F.s.trim() === T.coName(d0), co = !atSite() || bySite ? "" : same ? d0.co : T.coFind(F.s);      // 전체일정표의 과업과 이어 둠
          close(); T.put({ id: E0 ? E0.id : null, kind: "ev", team: F.team, data: { ...(E0 ? E0.data : {}), type: F.type, s: F.s.trim() || (F.type === "업무" || F.type === "파견" ? "" : F.type), sub: F.sub.trim(), ...(F.pj.trim() || d0.pj ? { pj: atSite() ? F.pj.trim() : "" } : {}), d0: F.d, d1: F.d1 && F.d1 !== F.d ? F.d1 : "", tm: F.tm, w: F.w, ...(bySite ? { pid: F.pid, bid: F.bid } : { pid: "", bid: "" }), ...(co || d0.co ? { co } : {}) } });
        }
        toast(`${mdw(F.d)} 일정에 넣었습니다`); if (o.done) o.done(F.d);
      };
      return { body, foot, submit };
    }, o.closed);
  }
  return { T, S, V, h, wide, won, wd, md, mdw, tag, ttag, dtag, STG, chips, can, toast, vis, mount, go, draw, sheet, field, group, input, ok, opt, ck, schedule, myTeam, teamSeg, deptSeg, seeDept, meBtn, asBar, NONE, busy, undo, callBtn, mapBtn, stag, SG, dueTxt, nextTxt };
})();
