"use strict";
/* 앱의 photo.js(PREP) · store.js(PST) 자리에 들어가는 PC 것
   PREP.open(회차 id) = 그 회차의 보고서를 편집 창으로 엶 (없으면 만들기 창)    PREP.card() = 보고서 단계 창에 들어가는 'PC 보고서' 칸
   form() · make() = 양식(forms.js)과 회차 자료 → 앱의 pcFiles() 와 같은 모양의 보고서 내용      PST = 회사 정보 · 첨부를 이 PC 의 파일로 */
const PREP = (() => {
  const { T, S, h, md, tag, chips, can, toast, sheet, field, group, input, ok } = TU;
  let L = [], on = () => {};                                // 이 PC 의 보고서들 (home.py list)
  const rep = (id) => L.find((p) => p.id === id) || null, demo = () => S.mode === "demo", mine = () => L.filter((p) => !demo() || p.demo);
  async function load() {
    const j = await PC.call("list"), was = JSON.stringify(L); L = j.list.sort((a, b) => b.saved.localeCompare(a.saved));
    // 창을 닫은 보고서의 보완 항목을 회차 자료에 남김 → 다음 회차(휴대폰 · PC)가 이어받음
    const done = []; for (const [id, o] of Object.entries(j.over)) { const x = S.items.get(id); if (S.mode === "none" || S.why === "load") continue; if (x && !x.sup && o.demo === demo() && JSON.stringify(x.data.bad || []) !== JSON.stringify(o.bad)) T.edit(id, { data: { bad: o.bad } }); done.push(id); }
    if (done.length) await PC.call("told", { ids: done });
    if (JSON.stringify(L) !== was) on();
  }
  const fail = (e) => toast(e.message, 5000);
  async function show(r) {
    if (r.already) { sheet("이미 열려 있습니다", ({ close }) => ({ body: h("div", {}, "이 보고서의 편집 창이 열려 있습니다. 작업 표시줄에서 찾아 주세요."), foot: [h("button", { class: "bt", onclick: () => { close(); PC.call("open", { id: r.id, again: 1 }).then(show).catch(fail); } }, "창이 안 보여서 다시 띄우기"), h("button", { class: "bt p", onclick: close }, "확인")] })); return; }
    if (!r.how) sheet("창을 띄우지 못했습니다", ({ close }) => ({ body: field("아래 주소를 엣지나 크롬에 붙여 넣어 주세요", h("input", { class: "in", readonly: true, value: r.url })), foot: h("button", { class: "bt p", onclick: close }, "닫기") }));
    await load();
  }
  const edit = (id) => PC.call("open", { id }).then((r) => show(Object.assign(r, { id }))).catch(fail);

  // ------------------------------------------------ 새 보고서
  const same = (x) => (x.job ? T.rounds(x.job).filter((y) => y.data.l === x.data.l && (y.data.t || "") === (x.data.t || "")) : [x]);
  const guess = (x) => { const A = same(x), i = A.findIndex((y) => y.id === x.id); return IFORM.guess(x.data.l, A.length > 1 ? i : (parseInt(x.data.r, 10) || 1) - 1, A.length); };
  // 지난 회차의 보완 항목: 이 PC 의 보고서가 있으면 그것, 없으면 회차 자료(휴대폰이 남긴 것)
  function prev(x) { for (const y of same(x).filter((y) => (y.data.i || 0) < (x.data.i || 0)).reverse()) { const p = rep(y.id), bad = p && p.rated ? p.bad : y.data.bad; if (Array.isArray(bad)) return { key: y.id, r: y.data.r || "지난 회차", act: y.data.act || y.data.plan || "", list: bad }; } return null; }
  const mon = (m) => (m ? `${+m.slice(0, 4)}. ${+m.slice(5, 7)}.` : "");
  // o = {key, job, site, con, obj, r, act, kind 공종, stage, men, lead, inf, prev}
  function make(o) {
    const F = IFORM.of(o.kind, o.stage), str = (v) => String(v == null ? "" : v);
    return { format: "strcad-insp-report", v: 3, key: o.key, job: o.job || "", demo: demo(), at: new Date().toISOString(), by: S.me ? S.me.name : "",
      report: { site: str(o.site), con: str(o.con), obj: str(o.obj), r: str(o.r), when: F.when, act: str(o.act), org: !demo() && S.org ? S.org : "", lead: str(o.lead), men: o.men.filter(Boolean) }, inf: o.inf || {},
      form: { id: F.id, name: F.name, stage: F.stage, stageN: F.stageN, why: F.why, basic: str(F.basic), spec: F.spec, meas: F.meas, sheets: F.sheets, temp: F.temp, care: F.care, refs: F.refs },
      secs: F.secs.map((s) => ({ id: s.id, n: s.n, h: s.h })), checks: F.checks.map((c) => ({ id: c.id, no: c.no, sec: c.sec, n: c.n, q: c.q, fix: c.fix, say: c.say })),
      rate: {}, note: {}, my: {}, con: {}, photos: [], put: {}, prev: o.prev && o.prev.list.length ? { r: o.prev.r, act: o.prev.act, list: o.prev.list.map(([id, n, was]) => ({ id, n, was, fix: "", before: "" })) } : null };
  }
  const kinds = () => IFORM.FORMS.map((f) => h("option", { value: f.name }, f.name)), stages = (kind) => { const f = IFORM.of(kind); return f ? f.stages : []; };
  const select = (F, k, opts, fn) => { const e = h("select", { class: "in", onchange: () => { F[k] = e.value; if (fn) fn(); } }, opts); e.value = F[k]; return e; };
  // 회차에서 만들기
  function open(id) {
    if (rep(id)) return edit(id);
    const x = S.items.get(id); if (!x || !can()) return; const d = x.data, j = (T.jobOf(x) || { data: {} }).data, boss = S.people.find((p) => p.lead), P = prev(x), own = IFORM.of(d.l), F = { kind: own ? own.name : "", stage: own ? guess(x) : "", act: d.act || (d.plan && d.plan <= T.today() ? d.plan : T.today()), old: true };
    sheet("보고서 만들기", ({ close, paint, fail: no }) => ({
      body: [h("div", {}, h("b", { style: "display:block;font-size:17px" }, j.s || ""), T.rName(d)),
        h("div", { class: "g2" }, field("보고서 양식", select(F, "kind", [own ? "" : h("option", { value: "" }, "골라 주세요"), ...kinds()], () => { F.stage = (stages(F.kind)[0] || [""])[0]; paint(); })), field("점검 시기", select(F, "stage", stages(F.kind).map(([k, n]) => h("option", { value: k }, n)))), field("점검일", input(F, "act", { type: "date", max: T.today() }))),
        own ? "" : h("div", { class: "nt y" }, `'${d.l}'은 정해진 양식이 없습니다. 가장 가까운 양식을 골라 주세요.`),
        P && P.list.length ? h("section", { class: "cd" }, h("h3", {}, `지난 회차(${P.r})의 보완 항목 ${P.list.length}건`), h("div", { class: "row", style: "padding:9px 14px 0" }, h("label", {}, h("input", { type: "checkbox", checked: F.old, onchange: (e) => { F.old = e.target.checked; } }), " 이어받아 조치 여부를 적기")), h("p", { class: "ms", style: "padding-top:6px" }, P.list.map((b) => b[1]).join(", "))) : "",
        h("div", { class: "mu" }, "만들면 편집 창이 열립니다. 사진은 그 창에 끌어다 놓으면 됩니다.")],
      foot: [h("button", { class: "bt", onclick: close }, "취소"), ok("만들고 열기")],
      submit: () => {
        if (!F.kind) return no("양식을 골라 주세요"); if (!F.act) return no("점검일을 골라 주세요");
        const au = (d.au || [])[1] || S.me.name, doc = make({ key: id, job: x.job, site: j.s, con: j.con, obj: [d.l, d.t].filter(Boolean).join(" "), r: d.r, act: F.act, kind: F.kind, stage: F.stage, lead: boss ? boss.name : "", men: [au, ...T.names(d.w).filter((y) => y !== au && !(boss && y === boss.name))], inf: { addr: j.addr || "", term: j.a ? `${mon(j.a)} ~ ${mon(j.b)}` : "" }, prev: F.old ? P : null });
        close(); PC.call("new", { j: doc, prevKey: P && F.old ? P.key : "" }).then((r) => { if (d.act && !d.rep) T.edit(id, { data: { rep: 1 } }); return show(Object.assign(r, { id })); }).catch(fail);
      } }));
  }
  // 용역에 없는 것: 직접 적어 만들기
  function blank() {
    const own = S.me ? S.me.name : ((PC.boot.user || {}).name || ""), F = { site: "", con: "", kind: IFORM.FORMS[0].name, t: "", r: "1차", stage: IFORM.FORMS[0].stages[0][0], act: T.today(), men: own, lead: "", addr: "" }, sites = [...new Map([...mine().map((p) => [p.site, p.con]), ...T.jobs().map((j) => [j.data.s, j.data.con])]).entries()].filter((s) => s[0]);
    sheet("직접 적어 새 보고서 만들기", ({ close, paint, fail: no }) => {
      const con = input(F, "con", { maxlength: 80 });
      return { body: [h("div", { class: "g2" }, field("현장(용역) 이름", input(F, "site", { list: "sites", maxlength: 80, onchange: () => { const s = sites.find((y) => y[0] === F.site); if (s && !F.con) { F.con = con.value = s[1] || ""; } } })), field("시공자 (계약한 회사)", con)), h("datalist", { id: "sites" }, sites.map((s) => h("option", { value: s[0] }))),
        field("공사 위치", input(F, "addr", { maxlength: 120 })),
        h("div", { class: "g2" }, field("공종 (보고서 양식)", select(F, "kind", kinds(), () => { F.stage = stages(F.kind)[0][0]; paint(); })), field("점검 시기", select(F, "stage", stages(F.kind).map(([k, n]) => h("option", { value: k }, n)))), field("대상 (예: 1호기, 없으면 비움)", input(F, "t", { maxlength: 40 })), field("회차", input(F, "r", { maxlength: 20 })), field("점검일", input(F, "act", { type: "date" })), field("책임기술자", input(F, "lead", { maxlength: 30 }))),
        field("참여기술자 (여러 명이면 쉼표로)", input(F, "men", { maxlength: 120 }))],
        foot: [h("button", { class: "bt", onclick: close }, "취소"), ok("만들고 열기")],
        submit: () => { if (!F.site.trim()) return no("현장 이름을 적어 주세요"); if (!F.act) return no("점검일을 골라 주세요"); const id = T.nid("pc"); close();
          PC.call("new", { j: make({ key: id, site: F.site.trim(), con: F.con.trim(), obj: [F.kind, F.t.trim()].filter(Boolean).join(" "), r: F.r.trim(), act: F.act, kind: F.kind, stage: F.stage, lead: F.lead.trim(), men: F.men.split(/[,，]/).map((n) => n.trim()), inf: { addr: F.addr.trim() } }) }).then((r) => show(Object.assign(r, { id }))).catch(fail); } };
    });
  }
  // [+ 새 보고서]: 회차에서 고르기 (점검일이 가까운 것부터) 또는 직접 적기
  function pick() {
    const live = S.mode !== "none" && S.me && S.me.dept === "I"; if (!live) return blank(); if (!can()) return;
    const at = (x) => x.data.act || x.data.plan || "", far = (x) => (at(x) ? Math.abs(T.diff(at(x), T.today())) : 9999), A = T.all("round").filter((x) => !x.sup && TU.vis().includes(x.team) && !x.data.del && !rep(x.id) && T.jobOf(x) && !T.jobOf(x).data.stop).sort((a, b) => far(a) - far(b)); let q = "";
    sheet("어느 회차의 보고서인가요", ({ close }) => {
      const ul = h("ul", { class: "pk" }), fill = () => { const W = q.toLowerCase().split(/\s+/).filter(Boolean), hit = A.filter((x) => { const t = [T.jobOf(x).data.s, T.rName(x.data), (x.data.au || [])[1]].join(" ").toLowerCase(); return W.every((w) => t.includes(w)); }).slice(0, 80);
        ul.replaceChildren(...(hit.length ? hit.map((x) => h("li", {}, h("button", { onclick: () => { close(); open(x.id); } }, h("span", { class: "g1" }, h("b", {}, T.jobOf(x).data.s), h("small", { class: "mu" }, T.rName(x.data))), x.data.act ? tag("조사 " + md(x.data.act), "y") : x.data.plan ? tag("예정 " + md(x.data.plan), "n") : tag("날짜 미정", "w")))) : [h("li", { class: "emp" }, "찾는 회차가 없습니다.")])); };
      fill(); return { body: [h("input", { class: "in", type: "search", "aria-label": "회차 찾기", placeholder: "현장, 공종, 작성자로 찾기", oninput: (e) => { q = e.target.value; fill(); } }), ul], foot: [h("button", { class: "bt", onclick: () => { close(); blank(); } }, "용역에 없는 현장이면 직접 적기"), h("button", { class: "bt", onclick: close }, "닫기")] };
    });
  }

  // ------------------------------------------------ 초안 받기 (어플의 PC 프로그램용 자료)
  async function take(file, force) {
    try { const r = await PC.upload({ name: file.name, force: force ? 1 : 0 }, file); if (r.dup) { if (confirm(`이미 있는 보고서입니다.\n${r.dup}\n\n새 자료로 바꿀까요?\n평가, 글, 사진은 어플 것으로 바뀝니다. PC에서 넣은 사진, 첨부서류, 측정값, 자격은 그대로 옮깁니다.\n지금 것은 [보관함]에 남습니다.`)) return take(file, 1); return null; } await load(); toast("초안을 받았습니다"); await edit(r.id); return r.id; } catch (e) { fail(e); return null; }
  }
  const receive = () => { const i = h("input", { type: "file", accept: ".zip", style: "display:none" }); document.body.append(i); i.addEventListener("cancel", () => i.remove()); i.addEventListener("change", () => { const f = i.files[0]; i.remove(); if (f) take(f); }); i.click(); };
  function remove(id) { if (confirm("이 보고서를 목록에서 뺄까요?\n[보관함]에서 다시 꺼낼 수 있습니다.")) PC.call("trash", { id }).then(load).then(() => toast("보관함으로 옮겼습니다")).catch(fail); }
  async function box() {
    let B; try { B = await PC.call("box"); } catch (e) { return fail(e); }
    sheet("보관함", ({ close }) => ({ body: [h("div", { class: "mu" }, "목록에서 뺐거나 초안을 다시 받기 전의 보고서입니다. 같은 회차가 목록에 있으면 그것을 대신 보관합니다."), B.length ? h("ul", { class: "pk" }, B.map((o) => h("li", {}, h("button", { onclick: () => PC.call("restore", { n: o.n }).then(() => { close(); toast("목록으로 꺼냈습니다"); return load(); }).catch(fail) }, h("span", { class: "g1" }, h("b", {}, o.t), h("small", { class: "mu" }, `고친 때 ${o.saved}`)), h("span", { class: "mu" }, `보관 ${o.at}`), h("span", { class: "tag c-a" }, "꺼내기"))))) : h("div", { class: "nt" }, "보관한 보고서가 없습니다.")], foot: h("button", { class: "bt p", onclick: close }, "닫기") }));
  }

  // 'PC 보고서' 칸
  const state = (p) => (p.state === "완료" ? tag("완료", "g") : p.miss.length ? tag(`빠진 것 ${p.miss.length}`, "y") : tag("작성 중", "a"));
  function body(id, noNew) {
    const p = rep(id);
    if (!p) return h("section", { class: "cd" }, h("div", { class: "it" }, h("span", { class: "g1" }, h("b", {}, "PC 보고서"), h("small", {}, "아직 없습니다. 새로 만들거나 휴대폰 초안을 받아 주세요.")), noNew ? "" : h("button", { class: "bt p", onclick: () => open(id) }, "만들기"), h("button", { class: "bt", onclick: receive }, "초안 받기")));
    return h("section", { class: "cd" }, h("h3", {}, "PC 보고서", state(p), p.open ? tag("창 열림", "a") : "", h("span", { class: "sp" }), h("button", { class: "bt p", onclick: () => edit(id) }, "열기")),
      h("p", { class: "ms", style: "padding-top:9px" }, `평가 ${p.rated} / ${p.n} · 사진 ${p.ph}장 · 고친 때 ${p.saved}`), p.miss.length ? h("p", { class: "ms" }, `빠진 것: ${p.miss.slice(0, 6).join(", ")}${p.miss.length > 6 ? ` 외 ${p.miss.length - 6}개` : ""}`) : "",
      h("button", { class: "more", onclick: () => remove(id) }, "이 PC의 목록에서 빼기"));
  }
  return { open, edit, back: () => false, card: (x) => body(x.id), body, state, load, pick, take, receive, box, rep, mine, make, onload: (f) => { on = f; } };
})();

/* 청구서의 회사 정보 · 사업자등록증 · 통장사본: 브라우저 저장소 대신 이 PC 의 파일 (home.py firm) */
{
  const b64 = (b) => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result.split(",")[1]); r.onerror = () => no(r.error); r.readAsDataURL(b); });
  const blob = (s) => new Blob([Uint8Array.from(atob(s), (c) => c.charCodeAt(0))], { type: "image/jpeg" }), firm = (o) => PC.call("firm", o);
  Object.assign(PST, {
    photos: async (own) => (await firm({ do: "photos", own })).map((p) => Object.assign(p, { blob: blob(p.blob), th: blob(p.th) })).sort((a, b) => a.at - b.at),
    put: async (p) => firm({ do: "put", own: p.own, v: Object.assign({}, p, { blob: await b64(p.blob), th: await b64(p.th) }) }),
    del: (own, id) => firm({ do: "del", own, id }), draft: async (own) => (await firm({ do: "draft", own })) || { own }, save: (d) => firm({ do: "save", own: d.own, v: d }),
  });
}
