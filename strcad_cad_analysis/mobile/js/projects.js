// StrCAD — 프로젝트 메인 화면 (v2.93)
//   프로젝트(과업) → 건물(동) → 건물마다 현장조사 1개 (조사 파일은 앱 안 IndexedDB "b:<건물 id>" 에 따로 보관)
//   휴대폰: 목록 → 프로젝트(건물 탭) → [A동 현장조사 시작]   ·   탭(가로 900px 이상): 목록 | 건물 | 개요 · 작업 기록 · 현장조사 3단
//   조사 파일 안 meta: pj_id · pj_bid · pj_info(과업 · 건물 개요 JSON) — 실시간 협업으로 받은 팀원도 같은 프로젝트로 들어감
//   진(지창진) 이 코드를 직접 고칠 때: 화면 = render*(), 저장 = save(), 조사 묶기 = onOpen(), 요약 = summarize()
"use strict";

const PJ = (() => {
  const KEY = "pj:index";
  const closeModal = () => $("#modal").classList.remove("show");
  const KINDS = ["정밀안전진단", "정밀점검", "내진성능평가", "구조검토", "리모델링"];
  const STRUCTS = ["RC", "SRC", "철골", "조적"];
  const KIND_TONE = { 정밀안전진단: "blue", 정밀점검: "violet", 내진성능평가: "amber", 구조검토: "green", 리모델링: "teal" };
  let D = { projects: [] }, loaded = false;
  const V = { pid: null, bid: null, tab: "all", q: "", sort: "due", showDone: false, every: false };      // every: 회사 전체 과업 (false = 우리 팀 먼저)
  try { Object.assign(V, JSON.parse(localStorage.getItem("pj:view") || "{}"), { q: "" }); if (V.tab !== "all" && !TS.VIEW.includes(V.tab)) V.tab = "all"; } catch (e) { /* ignore */ }
  const keepV = () => { try { localStorage.setItem("pj:view", JSON.stringify({ pid: V.pid, bid: V.bid, tab: V.tab, sort: V.sort, showDone: V.showDone, every: V.every })); } catch (e) { /* ignore */ } };

  // ------------------------------------------------------------------ 저장 (IndexedDB: 같은 "strcad-survey" 의 files)
  async function load() { try { const v = await IDB.get(KEY); if (v && Array.isArray(v.projects)) D = v; canShare = true; } catch (e) { console.warn("프로젝트 불러오기", e); }
    for (const p of D.projects) if (p.done) { p.state = p.state || "완료"; p.done = false; }        // 예전 '완료 처리' → 상태
    loaded = true; shareSoon(1500); }
  let saveT = null;
  const store = () => IDB.put(KEY, D).catch((e) => console.warn("프로젝트 저장", e));
  function save() { TS.note(D, devId()); clearTimeout(saveT); saveT = setTimeout(store, 250); shareSoon(2500); }

  // ------------------------------------------------------------------ 과업 공유 (PC · 다른 기기, js/taskshare.js) — 로그인했을 때만
  let canShare = false, shT = null, shRun = false, shAgain = false, devC = "";
  const SHST = { at: 0, msg: "" };                       // 마지막으로 맞춘 때 · 안 된 까닭
  const devId = () => devC;
  const editing = () => { const h = host(), a = document.activeElement; return !!(document.querySelector(".pj-wiz") || $("#modal").classList.contains("show")
    || (a && h && h.contains(a) && /^(INPUT|SELECT|TEXTAREA)$/.test(a.tagName) && !a.classList.contains("pj-search"))); };
  function shareSoon(t) { clearTimeout(shT); shT = setTimeout(() => share(false), t); }
  async function share(byHand) {
    const id = window.ACC && ACC.loggedIn() && ACC.status && ACC.status.id;
    if (!loaded || !canShare || !id) { if (byHand) toast("로그인하면 PC · 다른 기기와 과업 목록이 맞춰집니다"); return; }
    if (shRun) { shAgain = true; return; }
    if (editing()) { shareSoon(4000); return; }          // 입력 중인 칸이 바뀌지 않게 나중에
    shRun = true; shAgain = false;
    try {
      devC = (await ACC.myDev()).id || "";
      const r = await TS.sync(D, id, devC, async (since, items, space) => {
        const a = { p_since: since, p_items: items };
        try { return await ACC.rpc("work_sync", Object.assign({ p_space: space }, a)); }
        catch (e) { if (e.status !== 404) throw e; return ACC.rpc("work_sync", a); }       // 서버가 아직 v2.101 의 03_work_share.sql
      }, blankB, () => !editing() && ACC.status && ACC.status.id === id);
      if (r.done) {                                        // 직급 · 팀에 맞게 볼 과업 (서버 04_team.sql 의 work_see). 목록에서만 거르고 자료는 그대로
        const o = D.see && D.see.id === id && D.see.space === D.space ? D.see : null; let w = null;
        try { w = await ACC.rpc("work_see", { p_tag: o ? o.tag : null }); } catch (e) { if (e.status !== 404) throw e; }
        if (!(w && w.same)) { D.see = w && Array.isArray(w.ids) ? { id, space: D.space, tag: w.tag, ids: w.ids } : null; if (o || D.see) r.ch = true; }
      }
      if (r.done) { SHST.at = Date.now(); SHST.msg = ""; if (byHand) toast("과업 목록을 맞췄습니다"); } else shareSoon(4000);
      if (r.away) toast(`소속이 바뀌어 예전 과업 ${r.away}개를 이 기기에서 숨겼습니다`, 4000);
      if (S.cur && !P(S.cur.pid)) S.cur = null;            // 열어 둔 조사가 예전 회사 과업
      await store();
      if (r.ch && window.TEAM) TEAM.poke();                    // 일정관리에 새 과업 · 단계
      if (r.ch && window.HOME && HOME.isShown() && !editing()) { if (V.pid && !P(V.pid)) V.pid = null; render(); }
    } catch (e) {
      SHST.msg = e.offline ? "인터넷 연결 안 됨" : e.status === 404 ? "서버 준비 전" : "맞추지 못함";
      if (!e.offline && e.status !== 404) console.warn("과업 공유", e);
      if (byHand) toast(e.status === 404 ? "계정 서버에 과업 공유가 아직 준비되지 않았습니다" : e.offline ? e.message : "과업 목록을 맞추지 못했습니다: " + (e.message || e), 3500);
    } finally { shRun = false; paintShare(); if (shAgain) shareSoon(1500); }
  }
  setInterval(() => { if (document.visibilityState === "visible" && window.HOME && HOME.isShown()) share(false); }, 60 * 1000);
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") shareSoon(800); });
  window.addEventListener("online", () => shareSoon(800));
  const shareTxt = () => (!(window.ACC && ACC.loggedIn()) ? "☁ 로그인하면 PC 와 과업 공유"
    : [D.org ? `☁ ${D.org} 과업 공유` : "☁ PC 와 과업 공유", SHST.msg || (SHST.at ? rel(SHST.at) : ""), D.wait ? "회사 확인 대기" : ""].filter(Boolean).join(" · "));
  const shareBtn = () => el("button", { class: "pj-share", onclick: () => share(true) }, shareTxt());
  function paintShare() { const h = host(); if (h) h.querySelectorAll(".pj-share").forEach((x) => { x.textContent = shareTxt(); }); }
  async function idbDel(key) { try { const db = await IDB.open(); await new Promise((res) => { const tx = db.transaction("files", "readwrite"); tx.objectStore("files").delete(key); tx.oncomplete = res; tx.onerror = res; }); } catch (e) { /* ignore */ } }
  const P = (id) => D.projects.find((p) => p.id === id) || null;
  const B = (p, bid) => (p ? p.buildings.find((b) => b.id === bid) || null : null);
  const nid = (k) => k + uid().replace(/-/g, "").slice(0, 10);
  const me = () => inspector() || (window.ACC && ACC.status && ACC.status.name) || "나";
  const blankB = (name) => ({ id: nid("b"), name: name || "", addr: "", use: "", year: "", struct: "", b1: "", f: "", area: "", found: "", target: "", owners: [], done: false, stage: "", sum: null });

  // ------------------------------------------------------------------ 날짜 · 표시
  const today0 = () => { const d = new Date(); d.setHours(0, 0, 0, 0); return d; };
  const pd = (s) => { if (!s) return null; const d = new Date(String(s).slice(0, 10) + "T00:00:00"); return isNaN(d) ? null : d; };
  const fmtD = (s) => (s ? String(s).slice(0, 10).replace(/-/g, ".") : "");
  const WK = "일월화수목금토";
  function period(p) {
    const a = pd(p.start), b = pd(p.end), t = today0();
    if (!b) return null;
    const total = a ? Math.round((b - a) / 864e5) + 1 : null, left = Math.round((b - t) / 864e5);
    const gone = a ? Math.min(total, Math.max(0, Math.round((t - a) / 864e5) + 1)) : null;
    return { total, left, gone, end: b, wk: WK[b.getDay()] };
  }
  function dday(p) {
    const r = period(p); if (!r) return null;
    const t = r.left > 0 ? `D-${r.left}` : r.left === 0 ? "D-day" : `D+${-r.left}`;
    return { t, cls: r.left < 0 ? "over" : r.left <= 7 ? "hot" : r.left <= 30 ? "warm" : "" };
  }
  function rel(iso) {
    if (!iso) return ""; const d = new Date(iso); if (isNaN(d)) return "";
    const t = today0(), d0 = new Date(d); d0.setHours(0, 0, 0, 0);
    const n = Math.round((t - d0) / 864e5), hm = `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
    return n === 0 ? `오늘 ${hm}` : n === 1 ? `어제 ${hm}` : n < 7 ? `${n}일 전` : `${d.getMonth() + 1}.${String(d.getDate()).padStart(2, "0")}`;
  }
  const COLORS = ["#2563eb", "#16a34a", "#b45309", "#7c3aed", "#0891b2", "#db2777", "#475569"];
  const colorOf = (n) => { let h = 0; for (const c of String(n)) h = (h * 31 + c.charCodeAt(0)) >>> 0; return COLORS[h % COLORS.length]; };
  const av = (n, size) => el("span", { class: "pj-av" + (size ? " " + size : ""), style: `background:${colorOf(n)}`, title: n }, String(n || "?").trim().charAt(0));
  const avs = (names, max = 3) => el("span", { class: "pj-avs" }, ...[...new Set(names.filter(Boolean))].slice(0, max).map((n) => av(n)));
  const kindBadge = (k) => (k ? el("span", { class: "pj-kind " + (KIND_TONE[k] || "gray") }, k) : "");
  const ddBadge = (p) => { const d = dday(p); return d ? el("span", { class: "pj-dd " + d.cls }, d.t) : ""; };

  // 건물 개요 채운 정도 (노란 칸 = 빈 항목)
  const OV_KEYS = ["addr", "use", "year", "struct", "b1", "f", "area", "found"];
  const ovPct = (b) => Math.round((OV_KEYS.filter((k) => String(b[k] || "").trim() !== "").length / OV_KEYS.length) * 100);
  const scale = (b) => (b.b1 !== "" || b.f !== "" ? `B${b.b1 || 0} / ${b.f || 0}F` : "");
  const scaleLong = (b) => (b.b1 !== "" || b.f !== "" ? `지하 ${b.b1 || 0}층 / 지상 ${b.f || 0}층` : "");
  const bStatus = (b) => { const t = TS.bStage(D, b); return { t, cls: ST_CLS[t] }; };
  const pRec = (p) => p.buildings.reduce((a, b) => a + TS.nRec(D, b), 0);
  const pTarget = (p) => p.buildings.reduce((a, b) => a + (parseInt(b.target) || 0), 0);
  function lastAct(p) {
    let best = null;
    for (const b of p.buildings) { const g = b.sum && b.sum.log && b.sum.log[0]; if (g && (!best || g.at > best.at)) best = { who: g.who, at: g.at, text: g.ph ? `사진 ${g.ph}장` : `${g.purpose} ${g.n}점` }; }
    for (const b of p.buildings) { const g = TS.remoteLast(D, b); if (g && (!best || g.at > best.at)) best = g; }
    const e = p.lastEdit; if (e && (!best || e.at > best.at)) best = { who: e.who, at: e.at, text: e.what };
    return best;
  }
  const workers = (p) => [...p.members, ...p.buildings.flatMap((b) => [...((b.sum && b.sum.log) || []).map((g) => g.who), ...TS.remoteWho(D, b)])];
  const stOf = (p) => TS.stageOf(D, p), ST_CLS = { 조사전: "wait", 조사중: "doing", 추가조사: "more", 보고서작성: "rep", 완료: "done", 중지: "stop" };
  const stBadge = (p) => { const s = stOf(p); return el("span", { class: "pj-state " + ST_CLS[s] }, s); };
  const setStage = (p, b, st) => { const r = TS.setStage(D, p, b, st); p.lastEdit = { who: me(), at: nowIso(), what: `${b.name} ${r}` }; save(); if (r !== st) toast(`조사 기록이 있어 ${r}(으)로 둡니다`); return r; };

  // ------------------------------------------------------------------ 팀 (js/team.js): 우리 팀 과업 먼저 · 다음 일정
  const team = () => (window.TEAM && TEAM.S.mode === "live" && TEAM.S.me && TEAM.S.me.dept === "D" ? TEAM : null);
  // 직원 · 팀장 · 실장은 부서가 어디든 자기 팀 과업만, [회사 전체] 는 본부장부터 위와 프로그램 관리자만 (TEAM.wholeCo)
  const grp = () => team() || (window.TEAM && TEAM.S.mode === "live" && !TEAM.wholeCo() ? TEAM : null), every = () => !seeIds() && (!grp() || (V.every && grp().wholeCo()));
  // 서버가 정해 준 것이 있으면 그대로 (아직 안 올린 새 과업은 보임), 없으면 아는 이름으로
  const seeIds = () => { const s = D.see; return s && window.ACC && ACC.status && ACC.status.id === s.id && D.space === s.space && !(window.TEAM && TEAM.S.as) ? s.ids : null; }, sent = (p) => { const st = (D.share || {})[D.space]; return !!(st && st.items[p.id]); };
  const ours = (p) => { const ids = seeIds(); if (ids) return ids.includes(p.id) || !sent(p); const t = grp(); if (t && t.S.as) return t.ourTask(p) || p.members.includes(t.S.me.name); return !t || t.ourTask(p) || p.members.includes(me()) || p.buildings.some((b) => (b.owners || []).includes(me())) || !!(p.lastEdit && p.lastEdit.who === me()); };
  const pool = () => (every() ? D.projects : D.projects.filter(ours));      // 목록에 나올 과업
  function teamPick() {
    if (!team() || !team().wholeCo()) return "";
    const b = (all, t, n) => el("button", { class: V.every === all ? "on" : "", "aria-pressed": String(V.every === all), onclick: () => { V.every = all; keepV(); render(); } }, `${t} ${n}`);
    return el("div", { class: "pj-team", role: "group", "aria-label": "과업 범위" }, b(false, "우리 팀", D.projects.filter(ours).length), b(true, "회사 전체", D.projects.length));
  }
  // 이 건물에 잡힌 일정 (일정관리의 일정과 같은 것). 고치기 · 새로 잡기는 일정관리의 창에서
  function schedCard(p, b) {
    const t = team(); if (!t) return "";
    const plan = (o) => STRHOST.openModule("plan", Object.assign({ pid: p.id, bid: b.id }, o)), L = t.visits(b.id);
    return el("div", { class: "pj-cardbox pj-sched" + (L.length ? " on" : "") }, el("div", { class: "pj-cardh" }, el("b", {}, "다음 일정"), el("span", { class: "sp" }), el("button", { class: "pj-btn-s", onclick: () => plan({ add: 1 }) }, "+ 일정 잡기")),
      L.length ? L.slice(0, 3).map((x) => { const d = x.data.d0, n = t.diff(d, t.today()); return el("button", { class: "pj-visit", onclick: () => plan({ ev: x.id }) }, el("b", {}, n <= 0 ? "오늘" : n === 1 ? "내일" : `${+d.slice(5, 7)}.${+d.slice(8)} ${WK[pd(d).getDay()]}`), el("span", {}, el("b", {}, [x.data.tm, t.subOf(x.data)].filter(Boolean).join(" ")), el("small", {}, t.names(x.data.w).map((w) => (w === t.S.me.name ? "나" : w)).join(", "))), el("span", { "aria-hidden": "true" }, "›")); })
        : el("p", { class: "small" }, "잡힌 일정이 없습니다."), L.length > 3 ? el("small", { class: "small" }, `외 ${L.length - 3}건`) : "");
  }
  function stageCard(p, b) {
    const now = TS.bStage(D, b);
    return el("div", { class: "pj-cardbox pj-stage" }, el("div", { class: "pj-cardh" }, el("b", {}, "진행 단계"), el("span", { class: "sp" }), stOf(p) === "중지" ? stBadge(p) : ""),
      el("div", { class: "pj-steps5", role: "group", "aria-label": "진행 단계" }, ...TS.STAGES.map((s) => el("button", { class: s === now ? "on " + ST_CLS[s] : "", "aria-pressed": String(s === now), onclick: () => { if (s === now && !p.state) return; setStage(p, b, s); render(); } }, s === "보고서작성" ? "보고서\u200b작성" : s))));
  }
  // 일정관리의 [+ 새 과업] → {pid, bid}
  function quickAdd(o) {
    const p = { id: nid("p"), name: o.name, kind: o.kind || "", client: "", start: "", end: o.end || "", members: o.who && o.who.length ? o.who.slice() : [me()], done: false, created: nowIso(), buildings: (o.blds && o.blds.length ? o.blds : ["본동"]).map((n) => Object.assign(blankB(n), { addr: o.addr || "" })), lastEdit: { who: me(), at: nowIso(), what: "일정관리에서 만듦" } };
    D.projects.unshift(p); save(); return { pid: p.id, bid: p.buildings[0].id };
  }

  // ------------------------------------------------------------------ 조사 파일 ↔ 건물 묶기
  function infoOf(p, b) { return { name: p.name, kind: p.kind, client: p.client, start: p.start, end: p.end, members: p.members, b: Object.assign({}, b, { sum: undefined, id: undefined }) }; }
  function writeInfoMeta(p, b) {
    if (!S.db) return;
    const j = JSON.stringify(infoOf(p, b));
    if (S.meta.pj_info !== j) saveMeta("pj_info", j);
  }
  // openBytes 가 부름: bind = {pid, bid} (프로젝트에서 연 경우) / 없으면 파일 안 표시(pj_bid)로
  function onOpen(bind) {
    const m = S.meta || {};
    let pid = bind && bind.pid, bid = bind && bind.bid;
    if (!bid && m.pj_bid) { pid = m.pj_id; bid = m.pj_bid; }
    if (!bid || !pid) { S.cur = null; return; }
    let info = {}; try { info = JSON.parse(m.pj_info || "{}"); } catch (e) { info = {}; }
    let p = P(pid);
    if (!p && TS.inStash(D, pid)) { S.cur = null; return; }          // 예전 회사 과업의 조사 파일 → 지금 회사 과업으로 올리지 않음
    if (!p) {                                       // 팀원에게서 받은 조사 = 그 프로젝트를 내 목록에도 만듦
      p = { id: pid, name: info.name || m.project || "프로젝트", kind: info.kind || "", client: info.client || "", start: info.start || "", end: info.end || "",
        members: info.members || [], done: false, created: nowIso(), buildings: [], lastEdit: { who: me(), at: nowIso(), what: "팀원에게서 받음" } };
      D.projects.unshift(p);
    }
    let b = B(p, bid);
    if (!b) { b = Object.assign(blankB(), info.b || {}, { id: bid, sum: null }); if (!b.name) b.name = m.bld_name || "본동"; p.buildings.push(b); }
    b.hasSurvey = true;
    S.cur = { pid, bid };
    if (m.pj_id !== pid) saveMeta("pj_id", pid);
    if (m.pj_bid !== bid) saveMeta("pj_bid", bid);
    writeInfoMeta(p, b);
    V.pid = pid; V.bid = bid; keepV(); save(); summarySoon(400);
    if (window.HOME) HOME.hide();
  }
  // 묶이지 않은 조사(파일로 연 것)를 프로젝트로 (실시간 협업 방장 등)
  function ensureBound() {
    if (!S.db) return null;
    if (S.cur) return S.cur;
    const p = { id: nid("p"), name: S.meta.project || "현장조사", kind: "", client: "", start: "", end: "", members: [me()], done: false, created: nowIso(), buildings: [], lastEdit: { who: me(), at: nowIso(), what: "조사 파일로 만듦" } };
    const b = blankB("본동"); p.buildings.push(b); D.projects.unshift(p); save();
    S.opening = true; onOpen({ pid: p.id, bid: b.id }); S.opening = false;
    persistSoon();
    return S.cur;
  }
  // 실시간 협업: 프로젝트로 묶이지 않은 같은 조사 파일(이름 같음)을 연 참가자 → 방장의 프로젝트 · 건물로 묶음 (예전 방식: 모두 같은 .strsv 로 시작)
  function adopt(pj) {
    if (!S.db || !pj || !pj.bid) return;
    let p = P(pj.pid);
    if (!p) { p = { id: pj.pid, name: pj.pname || S.meta.project || "프로젝트", kind: "", client: "", start: "", end: "", members: [], done: false, created: nowIso(), buildings: [], lastEdit: { who: me(), at: nowIso(), what: "방장 프로젝트로 묶음" } }; D.projects.unshift(p); }
    if (!B(p, pj.bid)) p.buildings.push(Object.assign(blankB(pj.bname || "본동"), { id: pj.bid }));
    S.opening = true; try { onOpen({ pid: pj.pid, bid: pj.bid }); } finally { S.opening = false; }
    persistSoon();
  }
  const curInfo = () => { if (!S.cur) return null; const p = P(S.cur.pid), b = B(p, S.cur.bid); return p && b ? { pid: p.id, bid: b.id, pname: p.name, bname: b.name } : null; };
  async function hasLocal(bid) { try { const v = await IDB.get("b:" + bid); return !!(v && v.bytes); } catch (e) { return false; } }

  // ------------------------------------------------------------------ 작업 요약 (조사 파일에서): 검측 수 · 사진 · 균열 · 작업 기록
  let sumT = null;
  function summarySoon(ms) { clearTimeout(sumT); sumT = setTimeout(summarize, ms || 3000); }
  function summarize() {
    if (!S.db || !S.cur) return;
    const p = P(S.cur.pid), b = B(p, S.cur.bid); if (!b) return;
    try {
      const sh = new Map((S.sheets || []).map((x) => [x.id, x.name]));
      const G = new Map(); let nRec = 0, nCrack = 0;
      for (const row of q("SELECT rec, sheet_id, updated FROM surveys WHERE deleted=0")) {
        let r; try { r = JSON.parse(row.rec); } catch (e) { continue; }
        if (window.PV && PV.isPrev && PV.isPrev(r)) continue;
        nRec++;
        const P0 = S.purposes[r.purpose] || {};
        if (P0.crack) nCrack++;
        const who = r.inspector || "?", at = r.updated || row.updated || r.date || "", day = String(at).slice(0, 10);
        const k = `${who}|${day}|${row.sheet_id}|${r.purpose}`;
        const g = G.get(k) || { who, at: "", sheet: sh.get(row.sheet_id) || "", purpose: r.purpose || "", n: 0, ph: 0, photoOnly: !!P0.photoOnly };
        g.n++; g.ph += (r.photos || []).length; if (at > g.at) g.at = at; G.set(k, g);
      }
      const nPhoto = q("SELECT COUNT(*) AS n FROM photos")[0].n;
      let nSk = 0; try { nSk = q("SELECT COUNT(*) AS n FROM sketches WHERE deleted=0")[0].n; } catch (e) { /* 표 없음 */ }
      const log = [...G.values()].sort((a, c) => String(c.at).localeCompare(String(a.at))).slice(0, 40)
        .map((g) => ({ who: g.who, at: g.at, ph: g.photoOnly ? g.ph : 0, n: g.n, purpose: g.purpose, text: `${g.sheet} ${g.purpose}${g.photoOnly ? ` ${g.ph}장` : ` ${g.n}점`}${!g.photoOnly && g.ph ? ` · 사진 ${g.ph}장` : ""}` }));
      b.sum = { nRec, nPhoto, nCrack, nSk, nSheet: (S.sheets || []).length, log, at: nowIso() };
      b.hasSurvey = true;
      save();
      if (window.HOME && HOME.isShown()) render();
    } catch (e) { console.warn("작업 요약", e); }
  }

  // ------------------------------------------------------------------ 현장조사 열기
  async function startSurvey(pid, bid) {
    const p = P(pid), b = B(p, bid); if (!b) return;
    if (S.db && S.cur && S.cur.bid === bid) { $("#welcome").classList.remove("show"); HOME.hide(); afterOpen(); return; }
    let v = null; try { v = await IDB.get("b:" + bid); } catch (e) { v = null; }
    if (!v || !v.bytes) { startOptions(p, b); return; }
    if (S.db && !S.cur && !(await askSaveBefore(`${b.name} 조사`))) return;
    if (S.cur) await persistNow();
    try { await withBusy("조사 여는 중…", () => openBytes(v.bytes, v.name, { pid, bid }), b.name); } catch (e) { alert("조사를 열지 못했습니다: " + (e.message || e)); return; }
    restoreView(v.name);
    afterOpen();
  }
  // (v2.112) 현장조사 이어서 = 바로 도면. 촬영 목록이 먼저 나오는 것은 현장 촬영용 화면을 직접 켰거나 팀원 방에 참가한 휴대폰(join)만
  function afterOpen(join) { if (window.SH && SH.autoShoot) SH.autoShoot(join); }
  function startOptions(p, b) {
    const bind = () => { S.bindTo = { pid: p.id, bid: b.id, at: Date.now() }; };
    sheet((b0) => {
      const box = el("div", { class: "pj-start" }); b0.append(box);
      const opt = (ic0, t, sub, fn) => el("button", { class: "pj-opt", onclick: () => { closeModal(); fn(); } }, el("span", { class: "pj-opt-ic" }, ic0), el("span", {}, el("b", {}, t), el("small", {}, sub)));
      box.append(el("h3", {}, `${b.name} — 현장조사 시작`), el("p", { class: "small" }, "이 건물은 아직 조사가 없습니다. 어떻게 시작할까요?"),
        TS.nRec(D, b) ? el("p", { class: "small acc-warn" }, `다른 기기에서 조사 중입니다 (${[...new Set(TS.remoteWho(D, b))].slice(0, 3).join(", ")} · 검측 ${TS.nRec(D, b)}점). 이어서 하려면 그 기기의 조사 파일(.strsv)을 불러오거나 팀원 방에 참가하세요.`) : "",
        opt("📄", "도면으로 새 조사", "PDF · 도면 사진 · 빈 도면", () => { bind(); HOME.hide(); NS.dialog(true, `${p.name} · ${b.name}`); }),
        opt("📂", "조사 파일 불러오기", "받은 .strsv 파일", () => { bind(); $("#fileOpen").click(); }),
        opt("⚡", "팀원 방에 참가", "근처 방장의 조사를 받아 함께", () => { if (window.LV) LV.search(); }),
        (NATIVE || S.pc) ? opt("🖥", "PC에서 받기", "PC 프로그램에서 만든 조사", () => { bind(); pcGet(); }) : "",
        el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: closeModal }, "닫기")));
    });
  }

  // ------------------------------------------------------------------ 화면
  const wide = () => window.innerWidth >= 900;
  const host = () => document.getElementById("home");
  function filtered(tab) {
    const qq = V.q.trim().toLowerCase();
    let L = pool().filter((p) => tab === "all" || stOf(p) === tab);
    if (qq) L = L.filter((p) => [p.name, p.kind, p.client, ...p.members, ...p.buildings.map((b) => b.name), ...workers(p)].join(" ").toLowerCase().includes(qq));
    const due = (p) => { const r = period(p); return r ? r.left : 99999; };
    const last = (p) => { const a = lastAct(p); return a ? a.at : p.created || ""; };
    const ord = (a, b) => (tab === "all" ? TS.ORDER.indexOf(stOf(a)) - TS.ORDER.indexOf(stOf(b)) : 0);      // TS.ORDER 차례
    const by = (V.sort === "name" ? (a, b) => a.name.localeCompare(b.name, "ko") : V.sort === "recent" ? (a, b) => String(last(b)).localeCompare(String(last(a))) : (a, b) => due(a) - due(b));
    return L.sort((a, b) => ord(a, b) || by(a, b));
  }
  const SORTS = { due: "마감 가까운 순", recent: "최근 작업 순", name: "이름순" };
  function userChip() {
    const st = (window.ACC && ACC.status) || {};
    return el("button", { class: "pj-me", onclick: () => window.ACC && ACC.myInfo() }, el("span", {}, st.name || me()), window.ACC && ACC.isPro && ACC.isPro() ? el("i", { class: "pj-pro" }, "PRO") : "");
  }
  function searchBox() {
    const i = el("input", { type: "search", class: "pj-search", placeholder: "과업명 · 건물 · 작업자 검색", value: V.q });
    // (v2.94) 입력칸은 그대로 두고 목록만 다시 그림 — 화면 전체를 다시 그리면 한글 조합이 끊겨 자음 · 모음이 갈라지고 자판이 닫혔다 열림
    i.addEventListener("input", () => { V.q = i.value; refreshLists(); });
    return el("label", { class: "pj-sbox" }, ic("search", 17), i);
  }
  const emptyMsg = () => el("div", { class: "pj-empty" }, D.projects.length ? (every() || pool().length ? "해당하는 프로젝트가 없습니다" : "우리 팀 이름이 들어간 과업이 없습니다." + (!seeIds() && grp().wholeCo() ? "\n[회사 전체]에서 찾아보세요." : "\n담당자에 우리 팀 사람을 넣으면 나옵니다.")) : "아직 프로젝트가 없습니다.\n아래 [+]로 새 프로젝트를 만드세요.");
  // 상태마다 제목 줄을 넣은 목록 (item = 카드 만들기)
  function grouped(L, item) {
    const out = []; let cur = null;
    for (const p of L) { const s = stOf(p); if (s !== cur) { cur = s; out.push(el("div", { class: "pj-group" }, el("i", { class: "pj-gdot " + ST_CLS[s] }), `${s} ${L.filter((x) => stOf(x) === s).length}`)); } out.push(item(p)); }
    return out;
  }
  const phoneItems = () => { const L = filtered(V.tab); return L.length ? (V.tab === "all" ? grouped(L, (p) => card(p)) : L.map((p) => card(p))) : [emptyMsg()]; };
  const leftItems = () => grouped(filtered("all").filter((p) => stOf(p) !== "완료"), leftItem);
  function refreshLists() {
    const pl = host().querySelector(".pj-plist"); if (pl) pl.replaceChildren(...phoneItems());
    const ll = host().querySelector(".pj-llist"); if (ll) ll.replaceChildren(...leftItems());
    const dl = host().querySelector(".pj-dlist"); if (dl) dl.replaceChildren(...(V.showDone ? filtered("완료").map(leftItem) : []));
  }
  const mainBtn = () => el("button", { class: "pj-mainbtn", "aria-label": "메인 화면", title: "메인 화면 (현장조사 · 부재검토 · 기준확인 · 3D View)", onclick: () => HOME.show("apps") }, ic("chevl", 18), el("span", {}, "메인"));
  function card(p, sel) {
    const r = period(p), n = pRec(p), tg = pTarget(p), a = lastAct(p);
    const incomplete = p.buildings.filter((b) => ovPct(b) < 100).length, allDone = p.buildings.length && p.buildings.every((b) => TS.bStage(D, b) === "완료");
    return el("button", { class: "pj-card" + (sel ? " sel" : ""), onclick: () => { V.pid = p.id; V.bid = (p.buildings[0] || {}).id || null; keepV(); render(); } },
      el("div", { class: "pj-card-top" }, stBadge(p), kindBadge(p.kind), el("span", { class: "sp" }), stOf(p) === "완료" ? "" : ddBadge(p)),
      el("b", { class: "pj-title" }, p.name),
      el("small", {}, `건물 ${p.buildings.length}동 · ${allDone ? "현장조사 완료" : p.start || p.end ? `${fmtD(p.start)} ~ ${fmtD(p.end)}` : incomplete ? `개요 작성 중 ${incomplete}동` : "개요 완료"}`),
      r && r.total ? el("div", { class: "pj-prog" }, el("div", { class: "pj-prog-l" }, el("span", {}, `기간 경과 ${r.gone} / ${r.total}일`), el("span", {}, tg ? `검측 ${n} / ${tg}점` : `검측 ${n}점`)),
        el("div", { class: "pj-bar" }, el("i", { style: `width:${Math.min(100, (r.gone / r.total) * 100)}%` }))) : "",
      TF.badges(p),
      a || p.members.length ? el("div", { class: "pj-foot" }, avs(workers(p)), el("small", {}, a ? `${a.who} · ${rel(a.at)} · ${a.text}` : "")) : "");
  }
  // ---------------- 휴대폰: 목록
  function phoneList() {
    const all = pool(), cnt = (s) => all.filter((p) => stOf(p) === s).length;
    const sort = el("select", { class: "pj-sort" }, ...Object.entries(SORTS).map(([k, t]) => el("option", { value: k, selected: V.sort === k ? "" : null }, t)));
    sort.onchange = () => { V.sort = sort.value; keepV(); render(); };
    return [
      el("div", { class: "pj-top" }, mainBtn(), el("div", { class: "pj-brand" }, el("div", {}, el("b", {}, "현장조사"), el("small", {}, "프로젝트"))), el("span", { class: "sp" }), userChip()),
      el("div", { class: "pj-topsearch" }, searchBox()),
      el("div", { class: "pj-body" }, teamPick(),
        el("div", { class: "pj-tabs st" }, ...["all", ...TS.VIEW].map((s) => el("button", { class: V.tab === s ? "on" : "", onclick: () => { V.tab = s; keepV(); render(); } }, s === "all" ? `전체 ${all.length}` : `${s} ${cnt(s)}`))),
        el("div", { class: "pj-row" }, shareBtn(), el("span", { class: "sp" }), sort),
        el("button", { class: "pj-join", onclick: () => window.LV && LV.search() }, "⚡ 근처 팀원 방에 참가 — 방장의 프로젝트로 함께 조사"),
        TF.bar(),
        el("div", { class: "pj-plist" }, ...phoneItems()),
        el("button", { class: "pj-legacy", onclick: legacy }, "📂 프로젝트 없이 조사 파일로 열기 (예전 방식)")),
      el("div", { class: "pj-nav" }, el("button", { onclick: () => HOME.show("apps") }, ic("menu", 20), el("span", {}, "메인")),
        el("button", { class: "pj-fab", onclick: () => wizard(null) }, ic("plus", 26)),
        el("button", { onclick: () => window.ACC && ACC.myInfo() }, ic("user", 20), el("span", {}, "내 정보"))),
    ];
  }
  function legacy() { HOME.hide(); $("#welcome").classList.add("show"); }
  // ---------------- 휴대폰: 프로젝트 상세
  function phoneDetail(p) {
    if (!B(p, V.bid)) V.bid = (p.buildings[0] || {}).id || null;
    const b = B(p, V.bid), r = period(p);
    return [
      el("div", { class: "pj-dtop" },
        el("div", { class: "pj-dhead" }, el("button", { class: "pj-iconbtn", onclick: () => { V.pid = null; keepV(); render(); } }, ic("chevl", 22)),
          el("div", { class: "pj-dtitle" }, el("b", {}, p.name), el("small", {}, [stOf(p), p.kind, `건물 ${p.buildings.length}동`].filter(Boolean).join(" · "))),
          el("button", { class: "pj-iconbtn", onclick: () => projMenu(p) }, ic("edit", 20))),
        r ? el("div", { class: "pj-ddbox" }, el("div", {}, el("b", {}, r.left >= 0 ? `${r.left}일 남음` : `${-r.left}일 지남`), el("small", {}, ` 마감 ${fmtD(p.end)} (${r.wk})`),
          r.total ? el("span", { class: "pj-ddbox-r" }, `${r.gone} / ${r.total}일`) : ""), r.total ? el("div", { class: "pj-bar amber" }, el("i", { style: `width:${Math.min(100, (r.gone / r.total) * 100)}%` })) : "") : "",
        el("div", { class: "pj-btabs" }, ...p.buildings.map((x) => el("button", { class: x.id === V.bid ? "on" : "", onclick: () => { V.bid = x.id; keepV(); render(); } }, x.name || "(이름 없음)")),
          el("button", { class: "add", onclick: () => addBuilding(p) }, "+ 건물"))),
      el("div", { class: "pj-body" }, b ? [TF.rxCard(p), schedCard(p, b), stageCard(p, b), overviewCard(p, b, false), logCard(p, b)] : el("div", { class: "pj-empty" }, "건물이 없습니다. [+ 건물]로 추가하세요.")),
      b ? el("div", { class: "pj-cta" }, el("button", { class: "pj-start-btn", onclick: () => startSurvey(p.id, b.id) }, "📋 ", `${b.name} 현장조사 ${b.hasSurvey ? "이어서" : "시작"}`),
        el("small", {}, `${me()} 님 이름으로 기록됩니다`)) : "",
    ];
  }
  function overviewCard(p, b, inline) {
    const st = bStatus(b), pct = ovPct(b);
    if (!inline) {
      return el("div", { class: "pj-cardbox" }, el("div", { class: "pj-cardh" }, el("b", {}, "건물 개요"), el("span", { class: "sp" }), el("button", { class: "pj-link", onclick: () => buildingForm(p, b) }, "수정")),
        el("div", { class: "pj-ovgrid" }, ...[["구조", b.struct], ["규모", scale(b)], ["준공", b.year]].map(([k, v]) => el("div", { class: "pj-ov" + (v ? "" : " empty") }, el("small", {}, k), el("b", {}, v || "-")))),
        el("small", { class: "pj-ovline" }, [b.use, b.addr, b.sum ? `도면 ${b.sum.nSheet}장` : "", pct < 100 ? `개요 ${pct}%` : ""].filter(Boolean).join(" · ") || "개요를 채워 주세요"),
        el("div", { class: "pj-chips" }, el("span", { class: "pj-st " + st.cls }, st.t), b.owners.length ? el("small", {}, "담당 " + b.owners.join(", ")) : ""));
    }
    // 탭: 바로 고치는 칸 (빈 칸 = 노란색)
    const f = (k, lab, ph, type) => {
      const i = el("input", { type: type || "text", class: "pj-in" + (String(b[k] || "").trim() ? "" : " empty"), value: b[k] || "", placeholder: ph || "" });
      i.addEventListener("change", () => { b[k] = i.value.trim(); i.classList.toggle("empty", !b[k]); touchEdit(p, b); });
      return el("label", { class: "pj-f" }, el("small", {}, lab), i);
    };
    const stsel = el("select", { class: "pj-in" + (b.struct ? "" : " empty") }, el("option", { value: "" }, "-"), ...[...STRUCTS, "기타"].map((x) => el("option", { value: x, selected: b.struct === x ? "" : null }, x)));
    stsel.onchange = () => { b.struct = stsel.value; stsel.classList.toggle("empty", !b.struct); touchEdit(p, b); };
    const b1 = el("input", { type: "number", class: "pj-in" + (b.b1 !== "" ? "" : " empty"), value: b.b1, placeholder: "지하" }), f1 = el("input", { type: "number", class: "pj-in" + (b.f !== "" ? "" : " empty"), value: b.f, placeholder: "지상" });
    b1.onchange = () => { b.b1 = b1.value; touchEdit(p, b); }; f1.onchange = () => { b.f = f1.value; touchEdit(p, b); };
    return el("div", { class: "pj-cardbox" }, el("div", { class: "pj-cardh" }, el("b", {}, "건물 개요"), p.lastEdit ? el("small", {}, ` 마지막 수정 ${p.lastEdit.who} · ${rel(p.lastEdit.at)}`) : "", el("span", { class: "sp" }),
        el("button", { class: "pj-link", onclick: () => buildingForm(p, b) }, "자세히")),
      el("div", { class: "pj-ovform" }, el("div", { class: "pj-row3" }, f("addr", "주소", "주소"), f("use", "주용도"), f("year", "준공년도", "", "number")),
        el("div", { class: "pj-row4" }, el("label", { class: "pj-f" }, el("small", {}, "구조형식"), stsel),
          el("label", { class: "pj-f" }, el("small", {}, "규모 (지하 / 지상)"), el("div", { class: "pj-two" }, b1, f1)), f("area", "연면적(㎡)", "[면적]", "number"), f("found", "기초형식"))));
  }
  function touchEdit(p, b) {
    p.lastEdit = { who: me(), at: nowIso(), what: "개요 수정" }; save();
    if (S.cur && S.cur.bid === b.id) writeInfoMeta(p, b);
  }
  function logCard(p, b, max) {
    const L = (b.sum && b.sum.log) || [];
    return el("div", { class: "pj-cardbox" }, el("div", { class: "pj-cardh" }, el("b", {}, "작업 기록"), el("span", { class: "sp" }),
        el("small", {}, b.sum ? `검측 ${b.sum.nRec}${parseInt(b.target) ? " / " + b.target : ""}점` : "")),
      L.length ? el("div", { class: "pj-log" }, ...L.slice(0, max || 3).map(logRow)) : el("p", { class: "small" }, b.hasSurvey ? "아직 기록이 없습니다" : "현장조사를 시작하면 누가 언제 무엇을 했는지 여기에 보입니다."),
      L.length > (max || 3) ? el("button", { class: "pj-more", onclick: () => allLog(b) }, "기록 모두 보기") : "");
  }
  const logRow = (g) => el("div", { class: "pj-logrow" }, av(g.who), el("div", {}, el("b", {}, g.who), el("small", {}, " · " + rel(g.at)), el("div", { class: "pj-logt" }, g.text)));
  function allLog(b) { sheet((b0) => { const x = el("div", { class: "pj-start" }); b0.append(x); x.append(el("h3", {}, `${b.name} — 작업 기록`), el("div", { class: "pj-log" }, ...((b.sum && b.sum.log) || []).map(logRow)), el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: closeModal }, "닫기"))); }); }

  // ---------------- 탭: 3단
  function tabletView() {
    const done = filtered("완료"), L = filtered("all").filter((p) => stOf(p) !== "완료");
    if (!P(V.pid)) V.pid = (L[0] || done[0] || {}).id || null;
    const p = P(V.pid);
    if (p && !B(p, V.bid)) V.bid = (p.buildings[0] || {}).id || null;
    const b = p ? B(p, V.bid) : null;
    const left = el("div", { class: "pj-col pj-left" },
      el("button", { class: "pj-newbtn", onclick: () => wizard(null) }, "+ 새 프로젝트"), teamPick(),
      el("button", { class: "pj-join", onclick: () => window.LV && LV.search() }, "⚡ 근처 팀원 방에 참가"),
      TF.bar(),
      el("div", { class: "pj-colh" }, el("b", {}, `과업 · ${L.length}`), el("span", { class: "sp" }), (() => { const s0 = el("select", { class: "pj-sort" }, ...Object.entries(SORTS).map(([k, t]) => el("option", { value: k, selected: V.sort === k ? "" : null }, t))); s0.onchange = () => { V.sort = s0.value; keepV(); render(); }; return s0; })()),
      el("div", { class: "pj-llist" }, ...leftItems()),
      el("button", { class: "pj-donebtn", onclick: () => { V.showDone = !V.showDone; keepV(); render(); } }, `완료 · ${done.length} ${V.showDone ? "접기 ▴" : "펼쳐 보기 ▾"}`),
      el("div", { class: "pj-dlist" }, ...(V.showDone ? done.map(leftItem) : [])),
      el("button", { class: "pj-legacy", onclick: legacy }, "📂 프로젝트 없이 파일로 열기"), shareBtn());
    const mid = el("div", { class: "pj-col pj-mid" },
      p ? [el("div", { class: "pj-colh" }, el("b", {}, "건물"), el("span", { class: "sp" }), el("button", { class: "pj-dash", onclick: () => addBuilding(p) }, "+ 건물 추가")),
        ...p.buildings.map((x) => { const st = bStatus(x), pc = ovPct(x), g = x.sum && x.sum.log && x.sum.log[0];
          return el("button", { class: "pj-bcard" + (b && x.id === b.id ? " sel" : ""), onclick: () => { V.bid = x.id; keepV(); render(); } },
            el("b", {}, x.name || "(이름 없음)"), el("small", {}, [x.struct, scale(x).replace(" / ", " · "), x.year].filter(Boolean).join(" · ") || "개요 없음"),
            el("div", { class: "pj-chips" }, el("span", { class: "pj-st " + st.cls }, st.t), el("span", { class: "pj-st " + (pc === 100 ? "ok" : "warn") }, pc === 100 ? "개요 완료" : `개요 ${pc}%`)),
            el("small", {}, g ? `최근 ${g.who} · ${rel(g.at)}` : x.owners.length ? `담당 ${x.owners.join(", ")}` : "")); })]
        : el("p", { class: "small" }, "왼쪽에서 프로젝트를 고르세요"));
    const right = el("div", { class: "pj-col pj-right" });
    if (p && b) {
      const r = period(p), n = TS.nRec(D, b), tg = parseInt(b.target) || 0;
      right.append(
        el("div", { class: "pj-rhead" }, el("div", {}, el("button", { class: "pj-crumb", onclick: () => projMenu(p) }, `${p.name} ›`), el("h2", {}, b.name)), el("span", { class: "sp" }),
          r ? el("div", { class: "pj-ddark" }, el("div", {}, el("b", {}, r.left >= 0 ? `${r.left}일 남음` : `${-r.left}일 지남`), el("small", {}, ` ~ ${fmtD(p.end)}`)),
            r.total ? el("div", { class: "pj-bar amber" }, el("i", { style: `width:${Math.min(100, (r.gone / r.total) * 100)}%` })) : "",
            el("small", {}, `${r.total ? `${r.gone} / ${r.total}일 경과 · ` : ""}검측 ${n}${tg ? ` / ${tg}점` : "점"}`)) : el("button", { class: "pj-link", onclick: () => wizard(p) }, "과업 기간 넣기")),
        TF.rxCard(p),
        el("div", { class: "pj-row2 st" }, stageCard(p, b), schedCard(p, b)),
        overviewCard(p, b, true),
        el("div", { class: "pj-row2" }, logCard(p, b, 5),
          el("div", { class: "pj-survey" }, el("div", { class: "pj-survey-h" }, el("span", { class: "pj-survey-ic" }, "📋"), el("div", {}, el("b", {}, "현장조사"), el("small", {}, "검측점 · 사진 · 스케치 · 하중조사 · 전개도"))),
            el("div", { class: "pj-stats" }, ...[["검측점", n], ["사진", (b.sum && b.sum.nPhoto) || 0], ["균열", (b.sum && b.sum.nCrack) || 0]].map(([k, v]) => el("div", {}, el("b", {}, String(v)), el("small", {}, k)))),
            el("span", { class: "sp" }),
            el("button", { class: "pj-start-btn orange", onclick: () => startSurvey(p.id, b.id) }, `${b.name} 현장조사 ${b.hasSurvey ? "이어서" : "시작"} →`),
            el("small", { class: "pj-who" }, `${me()} 님 이름으로 기록됩니다`))));
    } else right.append(el("div", { class: "pj-empty" }, D.projects.length ? "건물을 고르세요" : "[+ 새 프로젝트]로 시작하세요"));
    return [el("div", { class: "pj-top wide" }, mainBtn(), el("div", { class: "pj-brand" }, el("b", {}, "현장조사"), el("small", {}, "프로젝트")), searchBox(), el("span", { class: "sp" }), userChip()),
      el("div", { class: "pj-cols" }, left, mid, right)];
  }
  function leftItem(p) {
    const a = lastAct(p);
    return el("button", { class: "pj-litem" + (p.id === V.pid ? " sel" : ""), onclick: () => { V.pid = p.id; V.bid = null; keepV(); render(); } },
      el("div", { class: "pj-litem-t" }, el("b", {}, p.name), ddBadge(p)),
      TF.badges(p),
      el("div", { class: "pj-foot" }, avs(workers(p)), el("small", {}, [`건물 ${p.buildings.length}`, a ? rel(a.at) : ""].filter(Boolean).join(" · "))));
  }
  let rT = null, lastW = window.innerWidth;
  function render() {
    const h = host(); if (!h) return;
    if (!loaded) { load().then(render); return; }
    h.classList.toggle("pj-wide", wide());
    const p = P(V.pid);
    const wz = h.querySelector(".pj-wiz");                 // 입력 중인 새 프로젝트 창은 그대로 둠
    // (v2.96) 검색칸에 글을 쓰는 중이면 다시 그린 뒤에도 그 칸에 커서를 돌려 둠 (자판이 닫히지 않게)
    const ae = document.activeElement, typing = ae && ae.classList && ae.classList.contains("pj-search") && h.contains(ae);
    const sel = typing ? [ae.selectionStart, ae.selectionEnd] : null;
    h.replaceChildren(...(wide() ? tabletView() : p ? phoneDetail(p) : phoneList()).flat().filter(Boolean));
    if (wz) h.append(wz);
    if (typing) { const ni = h.querySelector(".pj-search"); if (ni) { ni.focus({ preventScroll: true }); try { ni.setSelectionRange(sel[0], sel[1]); } catch (e) { /* ignore */ } } }
    lastW = window.innerWidth;
  }
  // (v2.96) 과업명 검색칸을 누르면 자판이 올라오며 화면 높이만 바뀜(resize) → 예전엔 이때 화면 전체를 다시 그려
  //   검색칸이 새로 만들어지면서 커서를 잃고 자판이 바로 닫혔음 → 가로 폭이 바뀔 때(회전 · 창 크기)만 다시 그림
  window.addEventListener("resize", () => { clearTimeout(rT); rT = setTimeout(() => {
    if (window.innerWidth === lastW) return;               // 높이만 바뀜 = 자판 열림/닫힘
    const ae = document.activeElement;
    if (ae && /^(INPUT|TEXTAREA|SELECT)$/.test(ae.tagName) && host() && host().contains(ae) && !ae.classList.contains("pj-search")) return;   // 다른 칸 입력 중
    if (window.HOME && HOME.isShown() && !document.querySelector(".pj-wiz")) render(); }, 200); });

  // ------------------------------------------------------------------ 프로젝트 메뉴 (수정 · 완료 · 지우기)
  function projMenu(p) {
    sheet((b0) => {
      const x = el("div", { class: "pj-start" }); b0.append(x);
      const opt = (t, sub, fn, cls) => el("button", { class: "pj-opt" + (cls ? " " + cls : ""), onclick: () => { closeModal(); fn(); } }, el("span", {}, el("b", {}, t), el("small", {}, sub)));
      x.append(el("h3", {}, p.name),
        opt("✏️ 과업 · 건물 수정", "과업명 · 구분 · 기간 · 참여자 · 건물", () => wizard(p)),
        stateRow(p),
        opt("📤 이 과업 보내기", "과업 전체 또는 건물을 골라 퀵 쉐어로 PC 나 다른 기기에", () => TF.sendDialog(false, p.id)),
        (p.rx || []).length ? opt("📥 받은 파일", "받은 기록 보기 · 받기 전으로 되돌리기", () => TF.history(p)) : "",
        p.nosync || p.buildings.some((b) => b.nosync) ? opt("☁ 다시 공유하기", "PC 나 다른 기기에서 지운 과업 — 이 기기의 내용으로 다시 올림", () => { delete p.nosync; p.buildings.forEach((b) => { delete b.nosync; }); save(); render(); }) : "",
        ...(p.nosync ? [false] : [false, true]).map((all) => opt(all ? (D.org ? "🗑 회사 과업 목록에서 지우기" : "🗑 PC · 다른 기기에서도 지우기") : "🗑 이 기기에서만 지우기",
          all ? (D.org ? `${D.org} 모든 사람의 목록에서 지움 (PC 의 도면은 남음)` : "과업 목록에서 모두 지움 (PC 의 도면은 남음)") : "이 기기의 과업과 건물 조사를 지움 · PC 목록에는 남음 (먼저 파일로 저장 권장)", async () => {
          if (prompt(`'${p.name}' 를 ${all ? (D.org ? "회사 모든 사람의 목록" : "모든 기기의 목록") : "이 기기"}에서 지우려면 "지우기" 라고 쓰세요.\n건물 조사 ${p.buildings.filter((b) => b.hasSurvey).length}개도 이 기기에서 지워집니다.`) !== "지우기") return;
          if (!all) TS.hide(D, p);
          for (const b of p.buildings) { await idbDel("b:" + b.id); await TF.forget(b.id); }
          if (S.cur && S.cur.pid === p.id) S.cur = null;
          D.projects = D.projects.filter((x0) => x0 !== p); V.pid = null; keepV(); save(); render(); toast("지웠습니다");
        }, "danger")),
        TS.nHidden(D) ? opt("↺ 이 기기에서 지운 과업 다시 받기", `${TS.nHidden(D)}개 · 과업 정보만 (조사 파일은 되살아나지 않음)`, () => { TS.unhide(D); save(); share(true); }) : "",
        el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: closeModal }, "닫기")));
    });
  }
  // 과업 전체를 한 번에: 단계를 고르면 모든 건물이 그 단계로, 중지는 과업만
  function stateRow(p) {
    const now = stOf(p);
    return el("div", { class: "pj-stpick" }, el("small", {}, p.buildings.length > 1 ? `진행 단계 · 건물 ${p.buildings.length}동을 한 번에 바꿉니다` : "진행 단계"), el("div", {}, ...TS.VIEW.map((s) => el("button", { type: "button", class: now === s ? "on" : "", onclick: () => {
      if (s === "중지") { p.state = s; p.lastEdit = { who: me(), at: nowIso(), what: "과업 중지" }; save(); } else for (const b of p.buildings) setStage(p, b, s);
      closeModal(); render(); } }, s))));
  }
  function addBuilding(p) {
    if (wide()) { wizard(p, true); return; }
    const b = blankB(`${String.fromCharCode(65 + p.buildings.length)}동`); p.buildings.push(b); save();
    V.bid = b.id; keepV(); render(); buildingForm(p, b, true);
  }

  // ------------------------------------------------------------------ 건물 개요 입력 (휴대폰 · 한 건물)
  function bFields(b, members) {
    const box = el("div", { class: "pj-bform" });
    const f = (k, lab, ph, type) => { const i = el("input", { type: type || "text", class: "pj-in" + (String(b[k] || "").trim() ? "" : " empty"), value: b[k] || "", placeholder: ph || "" });
      i.addEventListener("input", () => { b[k] = i.value; i.classList.toggle("empty", !String(b[k]).trim()); }); return el("label", { class: "pj-f" }, el("small", {}, lab), i); };
    const seg = el("div", { class: "pj-seg" });
    const paintSeg = () => seg.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x.dataset.v === b.struct));
    for (const s0 of STRUCTS) seg.append(el("button", { type: "button", "data-v": s0, onclick: () => { b.struct = b.struct === s0 ? "" : s0; paintSeg(); } }, s0));
    paintSeg();
    const addr = f("addr", "주소", "예: 경기도 안양시 동안구 평촌동 [번지]");
    const map = el("button", { type: "button", class: "pj-mapbtn", onclick: () => { const a = (b.addr || "").trim(); if (!a) { toast("주소를 먼저 넣으세요"); return; } window.open("https://map.kakao.com/?q=" + encodeURIComponent(a), "_blank"); } }, "지도");
    const owners = el("div", { class: "pj-owners" });
    const paintOw = () => owners.replaceChildren(el("small", {}, "이 건물 담당"), ...members.map((m) => el("button", { type: "button", class: "pj-ow" + (b.owners.includes(m) ? " on" : ""), onclick: () => { b.owners = b.owners.includes(m) ? b.owners.filter((x) => x !== m) : [...b.owners, m]; paintOw(); } }, av(m), m)));
    paintOw();
    box.append(f("name", "건물명", "예: A동 · 지하주차장"), el("div", { class: "pj-addr" }, addr, map),
      el("div", { class: "pj-row2f" }, f("use", "주용도", "예: 주차장"), f("year", "준공년도", "예: 2004", "number")),
      el("label", { class: "pj-f" }, el("small", {}, "구조형식"), seg),
      el("div", { class: "pj-row3f" }, f("b1", "지하", "층", "number"), f("f", "지상", "층", "number"), f("area", "연면적(㎡)", "[면적]", "number")),
      el("div", { class: "pj-row2f" }, f("found", "기초형식", "예: 직접기초"), f("target", "계획 검측점 (선택)", "예: 128", "number")),
      members.length ? owners : "");
    return box;
  }
  function buildingForm(p, b, isNew) {
    const draft = JSON.parse(JSON.stringify(b));
    sheet((b0) => {
      const x = el("div", { class: "pj-start" }); b0.append(x);
      x.append(el("h3", {}, isNew ? "건물 추가" : `${b.name} — 개요`), bFields(draft, p.members),
        el("div", { class: "btns" }, !isNew && p.buildings.length > 1 ? el("button", { class: "b danger", onclick: async () => {
          if (!confirm(`${b.name} 을(를) 지울까요?${b.hasSurvey ? "\n이 건물의 현장조사도 이 기기에서 지워집니다." : ""}`)) return;
          await idbDel("b:" + b.id); await TF.forget(b.id); p.buildings = p.buildings.filter((y) => y !== b); if (S.cur && S.cur.bid === b.id) S.cur = null; V.bid = null; save(); closeModal(); render(); } }, "지우기") : "",
          el("span", { class: "sp" }), el("button", { class: "b gray", onclick: closeModal }, "취소"),
          el("button", { class: "b ok", onclick: () => { if (!String(draft.name || "").trim()) { toast("건물명을 넣어 주세요"); return; }
            Object.assign(b, draft, { name: draft.name.trim() }); touchEdit(p, b); closeModal(); render(); } }, "저장")));
    });
  }

  // ------------------------------------------------------------------ 새 프로젝트 · 수정 (휴대폰 2단계 / 탭 한 화면 표)
  function wizard(p0, focusAdd) {
    const isNew = !p0;
    const d = p0 ? JSON.parse(JSON.stringify(p0)) : { id: nid("p"), name: "", kind: "", client: "", start: "", end: "", members: [me()], done: false, created: nowIso(), buildings: [blankB("A동")] };
    if (!d.members.length) d.members = [me()];
    if (focusAdd) d.buildings.push(blankB(`${String.fromCharCode(65 + d.buildings.length)}동`));
    const wiz = el("div", { class: "pj-wiz" + (wide() ? " wide" : "") });
    host().append(wiz);
    const close = () => wiz.remove();
    const commit = (andStart) => {
      if (!d.name.trim()) { toast("과업명을 넣어 주세요"); return false; }
      d.name = d.name.trim();
      d.buildings = d.buildings.filter((b) => String(b.name || "").trim() || b.hasSurvey);
      if (!d.buildings.length) d.buildings.push(blankB("본동"));
      d.buildings.forEach((b) => { b.name = String(b.name || "").trim() || "본동"; });
      d.lastEdit = { who: me(), at: nowIso(), what: isNew ? "프로젝트 만듦" : "개요 수정" };
      if (isNew) D.projects.unshift(d); else { const i = D.projects.findIndex((x) => x.id === d.id); if (i >= 0) D.projects[i] = d; }
      save(); V.pid = d.id; V.bid = (d.buildings[0] || {}).id; keepV();
      if (S.cur && S.cur.pid === d.id) { const b = B(d, S.cur.bid); if (b) writeInfoMeta(d, b); else S.cur = null; }
      close(); render();
      if (andStart) startSurvey(d.id, d.buildings[0].id);
      return true;
    };
    const kindChips = (onPick) => {
      const box = el("div", { class: "pj-kinds" });
      const paint = () => box.replaceChildren(...[...KINDS, ...(d.kind && !KINDS.includes(d.kind) ? [d.kind] : [])].map((k) => el("button", { type: "button", class: d.kind === k ? "on" : "", onclick: () => { d.kind = d.kind === k ? "" : k; paint(); onPick && onPick(); } }, k)),
        el("button", { type: "button", class: "dash", onclick: () => { const v = prompt("과업 구분 직접 입력", ""); if (v && v.trim()) { d.kind = v.trim(); paint(); } } }, "+ 직접 입력"));
      paint(); return box;
    };
    const memberChips = () => {
      const box = el("div", { class: "pj-members" });
      const paint = () => box.replaceChildren(...d.members.map((m, i) => el("span", { class: "pj-mchip" }, av(m), m, i === 0 ? el("small", {}, "책임") : el("button", { type: "button", class: "x", onclick: () => { d.members.splice(i, 1); paint(); } }, "×"))),
        el("button", { type: "button", class: "pj-mchip dash", onclick: () => { const v = prompt("참여자 이름 (작업 기록에 이 이름이 남습니다)", ""); if (v && v.trim() && !d.members.includes(v.trim())) { d.members.push(v.trim()); paint(); } } }, "+ 초대"));
      paint(); return box;
    };
    const periodTxt = () => { const r = period(d); return r && r.total ? `과업 기간 ${r.total}일 · 오늘 기준 ${r.left >= 0 ? r.left + "일 남음" : -r.left + "일 지남"}` : r ? `마감까지 ${r.left}일` : ""; };
    const inp = (k, ph, type, cls) => { const i = el("input", { type: type || "text", class: "pj-in " + (cls || ""), value: d[k] || "", placeholder: ph || "" }); i.addEventListener("input", () => { d[k] = i.value; }); return i; };

    if (wide()) {                                    // ---------------- 탭: 한 화면 (과업 + 건물 표)
      const per = el("span", { class: "pj-perpill" });
      const paintPer = () => { per.textContent = periodTxt() || "기간을 넣으면 남은 날을 보여 줍니다"; };
      const ksel = el("select", { class: "pj-in" }, el("option", { value: "" }, "선택"), ...[...KINDS, ...(d.kind && !KINDS.includes(d.kind) ? [d.kind] : [])].map((k) => el("option", { value: k, selected: d.kind === k ? "" : null }, k)), el("option", { value: "__c" }, "+ 직접 입력"));
      ksel.onchange = () => { if (ksel.value === "__c") { const v = prompt("과업 구분", ""); if (v && v.trim()) { d.kind = v.trim(); ksel.prepend(el("option", { value: d.kind, selected: "" }, d.kind)); } else ksel.value = d.kind || ""; } else d.kind = ksel.value; };
      const sD = inp("start", "", "date"), eD = inp("end", "", "date");
      sD.addEventListener("change", paintPer); eD.addEventListener("change", paintPer); paintPer();
      const tbody = el("tbody");
      const COLS = [["name", "건물명", "text"], ["use", "주용도", "text"], ["struct", "구조", "sel"], ["b1", "지하", "number"], ["f", "지상", "number"], ["area", "연면적 ㎡", "number"], ["year", "준공", "number"], ["_dwg", "도면", "ro"], ["owners", "담당", "text"]];
      const paintRows = () => {
        tbody.replaceChildren(...d.buildings.map((b, ri) => el("tr", {}, el("td", { class: "n" }, String(ri + 1)), ...COLS.map(([k, , t], ci) => {
          if (t === "ro") return el("td", { class: "ro" }, b.hasSurvey ? el("span", { class: "pj-dwg" }, b.sum ? `도면 ${b.sum.nSheet}장` : "조사 있음") : el("small", {}, "조사 때"));
          if (t === "sel") { const s0 = el("select", { class: "pj-cell" + (b.struct ? "" : " empty"), "data-r": ri, "data-c": ci }, el("option", { value: "" }, ""), ...[...STRUCTS, "기타"].map((x) => el("option", { value: x, selected: b.struct === x ? "" : null }, x))); s0.onchange = () => { b.struct = s0.value; s0.classList.toggle("empty", !b.struct); }; return el("td", {}, s0); }
          const v = k === "owners" ? b.owners.join(", ") : b[k] || "";
          const i = el("input", { type: t, class: "pj-cell" + (String(v).trim() || k === "owners" ? "" : " empty") + (k === "name" ? " bold" : ""), value: v, "data-r": ri, "data-c": ci, placeholder: k === "name" ? "건물명 입력…" : "" });
          i.addEventListener("input", () => { if (k === "owners") b.owners = i.value.split(/[,，]/).map((x) => x.trim()).filter(Boolean); else b[k] = i.value; i.classList.toggle("empty", !String(i.value).trim() && k !== "owners"); });
          return el("td", {}, i);
        }), el("td", {}, d.buildings.length > 1 && !b.hasSurvey ? el("button", { type: "button", class: "pj-rowx", onclick: () => { d.buildings.splice(ri, 1); paintRows(); } }, "×") : ""))),
        el("tr", { class: "ghost" }, el("td", { class: "n" }, String(d.buildings.length + 1)), el("td", { colspan: String(COLS.length + 1) }, (() => { const g = el("input", { class: "pj-cell", placeholder: "건물명 입력…" }); g.addEventListener("input", () => { if (!g.value.trim()) return; const b = blankB(g.value); d.buildings.push(b); paintRows(); const nx = tbody.querySelector(`[data-r="${d.buildings.length - 1}"][data-c="0"]`); if (nx) { nx.focus(); nx.setSelectionRange(nx.value.length, nx.value.length); } }); return g; })())));
      };
      // 방향키로 칸 이동 (위 · 아래 · Enter = 아래)
      tbody.addEventListener("keydown", (e) => {
        const t = e.target; if (!t.dataset || t.dataset.r == null) return;
        const r = +t.dataset.r, c = +t.dataset.c; let nr = r, nc = c;
        if (e.key === "ArrowDown" || e.key === "Enter") nr = r + 1; else if (e.key === "ArrowUp") nr = r - 1;
        else if (e.key === "ArrowRight" && t.selectionStart === (t.value || "").length && t.type !== "number") nc = c + 1; else if (e.key === "ArrowLeft" && t.selectionStart === 0 && t.type !== "number") nc = c - 1; else return;
        const nx = tbody.querySelector(`[data-r="${nr}"][data-c="${nc}"]`); if (nx) { e.preventDefault(); nx.focus(); }
      });
      paintRows();
      const name = inp("name", "예: 평촌 지하주차장 정밀안전진단", "text", "big");
      wiz.append(el("div", { class: "pj-modal" },
        el("div", { class: "pj-mh" }, el("b", {}, isNew ? "새 프로젝트" : "프로젝트 수정"), el("small", {}, " 한 화면에서 과업과 건물을 한 번에 입력"), el("span", { class: "sp" }), el("button", { class: "pj-iconbtn", onclick: close }, "✕")),
        el("div", { class: "pj-mb" },
          el("div", { class: "pj-row3w" }, el("label", { class: "pj-f" }, el("small", {}, "과업명"), name), el("label", { class: "pj-f" }, el("small", {}, "과업 구분"), ksel),
            el("label", { class: "pj-f" }, el("small", {}, "과업 기간"), el("div", { class: "pj-two" }, sD, eD))),
          el("div", { class: "pj-row" }, el("small", { class: "pj-lab" }, "참여자"), memberChips(), el("span", { class: "sp" }), per),
          el("label", { class: "pj-f" }, el("small", {}, "발주처"), inp("client", "예: ○○시설관리공단")),
          el("div", { class: "pj-row" }, el("b", {}, "건물 목록"), el("small", {}, " 표에 바로 입력 · 방향키로 이동")),
          el("div", { class: "pj-tablewrap" }, el("table", { class: "pj-table" }, el("thead", {}, el("tr", {}, el("th", {}, "#"), ...COLS.map(([, t]) => el("th", {}, t)), el("th", {}, ""))), tbody)),
          el("button", { type: "button", class: "pj-dash", onclick: () => { d.buildings.push(blankB("")); paintRows(); const nx = tbody.querySelector(`[data-r="${d.buildings.length - 1}"][data-c="0"]`); if (nx) nx.focus(); } }, "+ 행 추가")),
        el("div", { class: "pj-mf" }, el("small", {}, "노란 칸 = 비어 있는 개요 항목 (나중에 채워도 됩니다) · 주소 · 기초형식은 건물 개요에서"), el("span", { class: "sp" }),
          el("button", { class: "pj-btn2", onclick: () => commit(false) }, "저장만 하기"),
          el("button", { class: "pj-btn1", onclick: () => commit(true) }, "저장하고 첫 건물 현장조사 시작 →"))));
      setTimeout(() => (focusAdd ? tbody.querySelector(`[data-r="${d.buildings.length - 1}"][data-c="0"]`) : name).focus(), 80);
      return;
    }
    // ---------------- 휴대폰: 2단계
    let step = focusAdd ? 2 : 1, bi = focusAdd ? d.buildings.length - 1 : 0;
    const paint = () => {
      const head = el("div", { class: "pj-wh" }, el("div", { class: "pj-dhead" }, el("button", { class: "pj-iconbtn", onclick: () => { if (step === 2 && !focusAdd) { step = 1; paint(); } else close(); } }, ic("chevl", 22)),
          el("div", { class: "pj-dtitle" }, el("b", {}, step === 1 ? (isNew ? "새 프로젝트" : "프로젝트 수정") : "건물 · 개요"), step === 2 ? el("small", {}, d.name) : ""), el("small", { class: "pj-stepn" }, `${step} / 2`)),
        el("div", { class: "pj-steps" }, el("div", { class: "on" }, el("i"), "① 과업 정보"), el("div", { class: step === 2 ? "on" : "" }, el("i"), "② 건물 · 개요")));
      if (step === 1) {
        const per = el("p", { class: "pj-per" }, periodTxt());
        const sD = inp("start", "", "date"), eD = inp("end", "", "date");
        const up = () => { per.textContent = periodTxt(); }; sD.addEventListener("change", up); eD.addEventListener("change", up);
        const name = inp("name", "예: 평촌 지하주차장 정밀안전진단", "text", "big");
        wiz.replaceChildren(head, el("div", { class: "pj-wb" },
          el("label", { class: "pj-f" }, el("small", {}, "과업명 ", el("em", {}, "필수")), name),
          el("div", { class: "pj-f" }, el("small", {}, "과업 구분"), kindChips()),
          el("label", { class: "pj-f" }, el("small", {}, "발주처"), inp("client", "예: ○○시설관리공단")),
          el("div", { class: "pj-row2f" }, el("label", { class: "pj-f" }, el("small", {}, "시작일"), sD), el("label", { class: "pj-f" }, el("small", {}, "종료일"), eD)), per,
          el("div", { class: "pj-f" }, el("small", {}, "참여자 · 작업 기록에 이름이 남습니다"), memberChips()),
          el("div", { class: "pj-note" }, "과업명만 있으면 바로 다음으로 갈 수 있어요. 나머지는 나중에 고칠 수 있습니다.")),
          el("div", { class: "pj-wf" }, el("button", { class: "pj-btn2", onclick: close }, "취소"),
            el("button", { class: "pj-btn1", onclick: () => { if (!String(d.name).trim()) { toast("과업명을 넣어 주세요"); name.focus(); return; } step = 2; paint(); } }, "다음 · 건물 추가")));
        if (isNew) setTimeout(() => name.focus(), 80);
      } else {
        if (!d.buildings[bi]) bi = 0;
        const b = d.buildings[bi];
        wiz.replaceChildren(head, el("div", { class: "pj-wb" },
          el("div", { class: "pj-btabs light" }, ...d.buildings.map((x, i) => el("button", { class: i === bi ? "on" : "", onclick: () => { bi = i; paint(); } }, x.name || "(이름 없음)", el("i", { class: "dot " + (ovPct(x) === 100 ? "ok" : "warn") }))),
            el("button", { class: "add", onclick: () => { d.buildings.push(blankB(`${String.fromCharCode(65 + d.buildings.length)}동`)); bi = d.buildings.length - 1; paint(); } }, "+ 건물")),
          el("div", { class: "pj-cardbox" }, bFields(b, d.members),
            el("div", { class: "pj-dwgbox" }, el("small", {}, "도면 (선택)"), el("div", { class: "pj-dwgnote" }, b.hasSurvey ? `도면 ${b.sum ? b.sum.nSheet : "?"}장 — 현장조사에 있음` : "도면(PDF · 사진)은 [현장조사 시작]에서 불러옵니다")),
            d.buildings.length > 1 && !b.hasSurvey ? el("button", { class: "pj-link danger", onclick: () => { d.buildings.splice(bi, 1); bi = 0; paint(); } }, "이 건물 빼기") : ""),
          el("p", { class: "pj-legend" }, el("i", { class: "dot warn" }), " 작성 중 · ", el("i", { class: "dot ok" }), " 완료")),
          el("div", { class: "pj-wf" }, el("button", { class: "pj-btn1 full", onclick: () => commit(false) }, isNew ? "프로젝트 만들기" : "저장")));
      }
    };
    paint();
  }

  // ------------------------------------------------------------------ 실시간 협업에서 받은 '방장 조사 통째' 열기
  async function receiveFull(bytes, hostMe, wm) {
    if (S.cur) await persistNow();
    else if (S.db && S.changed) { try { await PHQ.flush(); await IDB.put("backup:" + Date.now(), { bytes: S.db.export(), name: S.fileName, saved: nowIso() }); } catch (e) { /* ignore */ } }
    await openBytes(bytes, null);
    if (window.FX) {
      FX.ensure && FX.ensure();
      for (const sql of ["DELETE FROM fx_log", "DELETE FROM fx_phdel", "DELETE FROM fx_kv WHERE k LIKE 'live_%' OR k='sent'"]) { try { run(sql); } catch (e) { /* 표 없음 */ } }
      FX.setK("live_rx:" + hostMe, wm || "");
      FX.setK("live_base", FX.nowT());                 // 이 때 뒤에 내가 바꾼 것만 방장에게 보냄
    }
    persistSoon(); S.changed = false; summarySoon(500);
    if (window.HOME) HOME.hide();
    afterOpen(true);
  }
  // 이 기기에 있는 그 건물 조사로 바꾸기
  async function openLocal(pid, bid) {
    let v = null; try { v = await IDB.get("b:" + bid); } catch (e) { v = null; }
    if (!v || !v.bytes) return false;
    if (S.cur) await persistNow();
    await openBytes(v.bytes, v.name, { pid, bid });
    if (window.HOME) HOME.hide();
    afterOpen(true);
    return true;
  }
  const toList = () => { if (!wide()) { V.pid = null; keepV(); } };      // 휴대폰: 프로젝트 목록부터
  function focus(cur) { if (cur) { V.pid = cur.pid; V.bid = cur.bid; keepV(); } }
  function back() { if (document.querySelector(".pj-wiz")) { document.querySelector(".pj-wiz").remove(); return true; } if (!wide() && V.pid) { V.pid = null; keepV(); render(); return true; } return false; }

  load().then(() => window.TEAM && TEAM.poke());
  // 일정이 바뀌면 열어 둔 건물의 [다음 일정] 칸만 다시 그림 (입력 중인 칸은 그대로)
  if (window.TEAM) TEAM.on(() => { const h = host(), c = h && h.querySelector(".pj-sched"), p = P(V.pid), b = B(p, V.bid); if (c && b) c.replaceWith(schedCard(p, b) || ""); });
  return { render, setStage, quickAdd, onOpen, ensureBound, adopt, curInfo, hasLocal, summarySoon, summarize, startSurvey, receiveFull, openLocal, focus, toList, back, wizard,
    share, blankB, saveNow: () => { save(); clearTimeout(saveT); return store(); }, get data() { return D; }, get view() { return V; }, period, dday, orgSafe: null };
})();
window.PJ = PJ;
