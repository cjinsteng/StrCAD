// StrCAD — 팀 자료 (일정관리 · 정기점검 두 모듈이 같이 쓰는 저장 · 맞추기 · 계산)
//   · 앱(index.html)에서 한 번 만들어지고, 모듈은 STR.team 으로 씀. 모듈만 따로 열면(개발 모드) 모듈이 이 파일을 직접 읽어 '연습'으로 시작
//   · 누가 무엇을 볼 수 있는지는 서버(server/supabase/04_team.sql 의 team_sync)가 정함 — 여기는 받은 것만 보여 줌
//   · 인터넷이 없으면 고친 것을 기기(IndexedDB "strcad-team")에 두었다가 연결되면 보냄
//   줄(item) = {id, kind, team, job, data, at, rev, sup?}
//     job   용역   data {s 이름, con 회사, own [번호, 이름], a, b 기간(YYYY-MM), k 계약금액(부가세 포함), q 계약 회수, stop 공사 중지, ct [[회사, 이름, 전화]], memo, addr 현장 주소}
//     round 회차   data {l 공종, t 대상, r 회차, pr 금액(부가세 별도), plan, tm, w [[번호, 이름]], act 조사일, due 납품 기한, rep 0~3, note 수정 의견, link, del 납품일, cl 청구 번호, bad [[항목 id, 항목 이름, 지적 내용]] 보완 항목(다음 회차가 이어받음, 사진은 없음)}
//     claim 청구   data {no, date, a 금액(부가세 포함), pays [{d, a}]}
//     ev    일정   data {type 현장 · 납품 · 업무 · 파견 · 휴가 · 교육 · 회의 · 기타, s 제목(현장 · 업무 · 파견은 현장 이름), pj 프로젝트(점검팀은 공정, 없으면 안 씀), sub 내용, d0, d1, tm, w, ok 완료, x 취소선, c 칸 색, b 굵게, star 별표, cl 구름마크 (c · b · cl 은 PC 주간표만)}     team 0 = 부서 전체
//             PC 주간표가 더 씀: ln 몇째 줄(0 ~ 2), c 칸 색.  d0 가 빈 업무 = 날짜 없는 할 일.  type 비고 = 주간표의 비고 칸 {d0 월요일, i 몇째 줄, s, c} — 달력에는 안 나옴
//     co    전체일정표 (회사에 하나, 모든 팀이 보고 팀장부터 고침. 화면은 PC 의 team_plan/web/board.js)  team 늘 0, data.c 로 나뉨
//             run 진행과업 · tri 3종시설물 정기점검 {b 업체 0 ~ 2, no 번호, s 용역명, sh 짧은 이름, a 착수, z 준공, n 기간(준공 날짜가 없을 때만), pm, done 완료한 날, cr 적은 날}
//             new 신규 안전점검 {m 달 YYYY-MM, no, cl 발주처, s, k 금액(만원)} · soon 진행예정 {s, d 예정일} · memo 달력에 적은 글 {d, s, off 휴무} · set 업체 이름과 제목 {names, tri, new}
//             일정(ev)의 data.co = 이 과업의 번호 → 이름을 그때그때 가져옴
"use strict";

const TEAM = (() => {
  const DN = { D: "진단", I: "점검", S: "설계" }, ROLE = { staff: "직원", lead: "팀장", chief: "실장", head: "본부장", mgr: "관리자", ceo: "대표" }, RK = Object.keys(ROLE);      // 직급은 낮은 것부터
  const S = { mode: "none", why: "", org: "", me: null, people: [], items: new Map(), pend: {}, tag: null, at: 0, msg: "", uid: "", see: "", as: "", todo: 0 };   // as 프로그램 관리자가 보고 있는 직원(볼 수만 있음) · see 본부장부터 위가 고른 부서 · todo 내가 허가할 요청 수 · mode: live 회사 자료 · demo 연습 · none 팀 없음
  const subs = new Set(), quick = new Set(); let demoSaved = null;
  const emit = () => { for (const f of [...subs]) { try { f(); } catch (e) { subs.delete(f); quick.delete(f); } } };   // 닫힌 모듈(iframe)의 함수는 버림
  const on = (f, fast) => { subs.add(f); if (fast) quick.add(f); return () => { subs.delete(f); quick.delete(f); }; };      // fast = 이 화면이 열려 있는 동안 15초마다 맞춤 (아니면 1분)

  // ------------------------------------------------------------------ 날짜 · 돈
  const p2 = (n) => String(n).padStart(2, "0"), iso = (d) => `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}`;
  const today = () => iso(new Date());
  const D_ = (s) => new Date(s + "T12:00:00");
  const addDay = (s, n) => { const d = D_(s); d.setDate(d.getDate() + n); return iso(d); };
  const addMonth = (s, n) => { const d = D_(s), k = d.getDate(); d.setDate(1); d.setMonth(d.getMonth() + n); d.setDate(Math.min(k, new Date(d.getFullYear(), d.getMonth() + 1, 0).getDate())); return iso(d); };
  const diff = (a, b) => Math.round((D_(a) - D_(b)) / 864e5);          // a - b (일)
  const nid = (k) => k + "_" + Array.from(crypto.getRandomValues(new Uint8Array(8)), (x) => x.toString(16).padStart(2, "0")).join("");

  // ------------------------------------------------------------------ 기기에 저장 (PC 는 pc_web/web/pc.js 의 TEAM_DB → 파일)
  const DB = window.TEAM_DB || { open: () => new Promise((res, rej) => { const r = indexedDB.open("strcad-team", 1); r.onupgradeneeded = () => r.result.createObjectStore("kv"); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); }),
    async do(mode, f) { const db = await this.open(); try { return await new Promise((res, rej) => { const tx = db.transaction("kv", mode), q = f(tx.objectStore("kv")); tx.oncomplete = () => res(q && q.result); tx.onerror = () => rej(tx.error); }); } finally { db.close(); } } };
  const pack = () => ({ org: S.org, me: S.me, people: S.people, items: [...S.items.values()], pend: S.pend, tag: S.tag, at: S.at, see: S.see });
  let keep = Promise.resolve();
  function store() { if (S.mode !== "live" || S.as) return keep; const u = S.uid, v = JSON.parse(JSON.stringify(pack())); keep = keep.then(() => DB.do("readwrite", (o) => o.put(v, u))).catch((e) => console.warn("팀 자료 저장", e)); return keep; }
  const rememberDept = () => { try { if (S.uid && !S.as) localStorage.setItem("team.me", JSON.stringify({ uid: S.uid, dept: S.me && !S.me.all ? S.me.dept : "" })); } catch (e) { /* ignore */ } };
  // 홈 카드용: 이 사람의 부서 ("D" · "I" · "S" · "" = 팀 없음 · 모든 부서를 보는 사람). 앱을 막 켰을 때는 지난번 값
  function dept(uid) { if (S.mode === "live" && S.me && (!uid || uid === S.uid)) return S.me.all ? "" : S.me.dept; try { const m = JSON.parse(localStorage.getItem("team.me") || "null"); return m && uid && m.uid === uid ? m.dept : ""; } catch (e) { return ""; } }

  // ------------------------------------------------------------------ 맞추기
  let run = false, again = false, timer = null, wantUid = "", prev = null;
  const acc = () => (typeof window !== "undefined" && window.ACC) || null;
  const liveUid = () => { const A = acc(); return A && A.loggedIn() && A.status && A.status.id ? A.status.id : ""; };
  const soon = (t) => { clearTimeout(timer); timer = setTimeout(sync, t == null ? 1200 : t); };
  function clear(uid) { Object.assign(S, { mode: "none", why: uid ? "load" : "login", org: "", me: null, people: [], items: new Map(), pend: {}, tag: null, at: 0, msg: "", uid, see: "", as: "", todo: 0 }); }
  // 로그인한 사람이 바뀌었으면 그 사람 자료를 꺼냄
  async function start() {
    const uid = liveUid(); if (uid === wantUid) return;
    wantUid = uid; demoSaved = null; prev = null; clear(uid); emit();
    if (!uid) return;
    let v = null; try { v = await DB.do("readonly", (o) => o.get(uid)); } catch (e) { console.warn("팀 자료 읽기", e); }
    if (wantUid !== uid) return;
    if (v && v.me && S.mode === "none") { Object.assign(S, v, { items: new Map(v.items.map((x) => [x.id, x])), mode: "live", why: "" }); emit(); }
    soon(0);
  }
  async function sync() {
    const uid = liveUid(); if (!uid || uid !== wantUid) return;
    if (demoSaved) return;                                              // 연습 중에는 안 맞춤
    if (run) { again = true; return; }
    run = true; again = false; const see_ = S.see, as_ = S.as;
    try {
      const L = Object.keys(S.pend).slice(0, 200), sent = L.map((id) => { const p = S.pend[id], x = S.items.get(id); return p.deleted ? { id, kind: p.kind, team: p.team, job: p.job, data: {}, at: p.at, deleted: true, base: p.base } : { id, kind: x.kind, team: x.team, job: x.job, data: x.data, at: p.at, deleted: false, base: p.base }; });
      sent.sort((a, b) => (a.kind === "job" ? 0 : 1) - (b.kind === "job" ? 0 : 1));       // 용역이 먼저 있어야 회차를 넣을 수 있음
      const r = await acc().rpc("team_sync", { p_tag: S.mode === "live" && S.tag ? S.tag + "+" : null, p_items: sent, ...(see_ ? { p_dept: see_ } : {}), ...(as_ ? { p_as: as_ } : {}) });
      if (liveUid() !== uid || demoSaved) return; if (S.see !== see_ || S.as !== as_) { again = true; return; }      // 그 사이 다른 부서를 골랐음
      if (r && r.error) throw new Error(r.error);
      S.msg = ""; prev = null;
      if (!r.me && as_) { Object.assign(S, { as: "", tag: null }); again = true; return; }
      if (!r.me) { const had = S.mode === "live"; clear(uid); S.why = r.wait ? "wait" : "team"; if (had) DB.do("readwrite", (o) => o.delete(uid)).catch(() => {}); rememberDept(); emit(); return; }
      S.at = Date.now(); S.mode = "live"; S.why = ""; S.tag = r.tag; S.me = r.me; S.todo = r.todo || 0; if (!r.me.all) S.see = "";
      if (!r.same) {
        S.org = r.org || ""; S.people = r.people || [];
        const bad = [];
        for (const x of sent) { const p = S.pend[x.id]; if (!p) continue; if (r.bad && r.bad[x.id]) { bad.push(r.bad[x.id]); delete S.pend[x.id]; } else if (r.ok && r.ok[x.id] != null) { if (p.at === x.at) delete S.pend[x.id]; else p.base = r.ok[x.id]; } }
        const M = new Map(r.part ? S.items : []); if (r.part) for (const id of r.gone || []) M.delete(id);      // part = 지난번 뒤로 바뀐 것만 옴 (gone 은 지워졌거나 이제 못 보는 것)
        for (const x of r.items) M.set(x.id, x);
        for (const [id, p] of Object.entries(S.pend)) { if (p.deleted) M.delete(id); else if (S.items.has(id)) M.set(id, S.items.get(id)); }      // 아직 못 보낸 것은 내 것을 보여 줌
        S.items = M;
        if (bad.length) { S.tag = null; again = true; }                  // 받아 주지 않은 것이 있으면 전부 다시 받음 (지운 용역의 회차까지 되살아나게)
        if (bad.length && window.toast) toast(`저장하지 못한 것 ${bad.length}개: ${[...new Set(bad)].join(" · ")}`, 5000);
        store(); if (Object.keys(S.pend).length) again = true;
      }
      rememberDept(); emit();
    } catch (e) {
      S.msg = e.offline ? "인터넷 연결 안 됨" : e.status === 404 ? "서버 준비 전" : "맞추지 못함";
      if (prev) { Object.assign(S, prev); prev = null; if (window.toast) toast(e.offline ? "인터넷이 연결되면 볼 수 있습니다" : e.message || "불러오지 못했습니다", 3500); }
      if (S.mode === "none") S.why = e.offline ? "offline" : e.status === 404 ? "server" : "error";
      if (!e.offline && e.status !== 404) console.warn("팀 자료 맞추기", e);
      emit();
    } finally { run = false; if (again) soon(300); }
  }

  // 다른 부서 보기 (본부장부터 위). 못 보낸 것은 먼저 보냄
  async function see(d) {
    if (!S.me || !S.me.all || S.me.dept === d) return;
    if (S.mode === "demo") { pick(S.me.id, d); emit(); return; }
    return swap({ see: d });
  }
  // 프로그램 관리자: 그 직원의 화면 그대로 보기 (고칠 수 없음, 이 기기에 저장하지 않음).  id 없으면 내 화면으로
  const look = (id) => (S.mode === "demo" || (S.as || "") === (id || "") || (id && !(S.me && S.me.role === "admin")) ? undefined : swap({ as: id || "", see: "" }));
  async function swap(o) {
    if (Object.keys(S.pend).length) { await sync(); if (Object.keys(S.pend).length) { if (window.toast) toast("아직 못 보낸 것이 있습니다. 잠시 뒤 다시 눌러 주세요", 3500); return; } }
    prev = { mode: S.mode, me: S.me, people: S.people, items: S.items, tag: S.tag, see: S.see, as: S.as, why: S.why, todo: S.todo };
    Object.assign(S, o, { mode: "none", why: "load", me: null, items: new Map(), people: [], tag: null }); emit(); sync();
  }

  // ------------------------------------------------------------------ 직급 · 팀 · 허가 (서버 04_team.sql 의 team_my · _team_may 와 같은 규칙)
  const rank = (r) => RK.indexOf(r) + 1;
  const may = (m, x) => !!m && (m.role === "ceo" || m.role === "mgr" || (m.role === "head" ? rank(x.role) < 4 : m.role === "chief" ? m.dept === x.dept && rank(x.role) < 3 : m.role === "lead" && m.dept === x.dept && x.role === "staff" && m.teams.includes(x.team)));
  // 허가 없이 바로 되는가: m 지금 자리(없으면 null) → x
  const free = (m, x) => (!m ? x.role === "staff" : (m.role === x.role && (rank(m.role) >= 4 || (m.dept === x.dept && m.team === x.team && x.teams.every((t) => m.teams.includes(t))))) || (rank(x.role) < rank(m.role) && may(m, x)));
  // [1, 2, 3, 5] → "1~3 · 5"
  const span = (ts) => { const o = []; for (const t of [...ts].sort((a, b) => a - b)) { const g = o[o.length - 1]; if (g && g[g.length - 1] === t - 1) g.push(t); else o.push([t]); } return o.map((g) => (g.length > 2 ? `${g[0]}~${g[g.length - 1]}` : g.join(" · "))).join(" · "); };
  // 자리 → "진단1팀 직원" · "진단 1~3팀 팀장" · "진단 실장" · "본부장"
  const seat = (x) => (!x ? "팀 없음" : x.role === "staff" ? `${DN[x.dept]}${x.team}팀 직원` : x.role === "lead" ? `${DN[x.dept]} ${span(x.teams)}팀 팀장` : x.role === "chief" ? DN[x.dept] + " 실장" : ROLE[x.role]);
  // my() 보기 · my("set" · "cancel" · "ok" · "no" · "give" · "count", 값) → 지금 상태 (값과 결과는 04_team.sql 의 team_my 설명)
  async function my(what, v) {
    if (S.mode === "demo") return demoMy(what, v || {});
    const r = await acc().rpc("team_my", { p_do: what || null, p_v: v || {} }); if (what) sync(); return r;
  }

  // ------------------------------------------------------------------ 고치기
  const uniqAt = () => { const n = Date.now(); uniqAt.v = Math.max(n, (uniqAt.v || 0) + 1); return uniqAt.v; };
  const noEdit = () => { if (S.as && window.toast) toast("다른 사람 화면은 볼 수만 있습니다", 2600); return !!S.as; };
  // put({id?, kind, team, job, data}) — data 는 통째로. 여러 줄은 배열로 → id 목록
  function put(xs) {
    if (noEdit()) return []; const L = Array.isArray(xs) ? xs : [xs], ids = [];
    for (const x of L) {
      const id = x.id || nid(x.kind), old = S.items.get(id), at = uniqAt(), q = S.pend[id];
      S.items.set(id, { id, kind: x.kind, team: x.team, job: x.job || "", data: JSON.parse(JSON.stringify(x.data)), at, rev: old ? old.rev : null });
      if (S.mode === "live") S.pend[id] = { at, base: q ? q.base : old ? old.rev : null };
      if (x.kind === "job" && old && old.team !== x.team) for (const y of S.items.values()) if (y.job === id) y.team = x.team;
      ids.push(id);
    }
    store(); emit(); soon(); return ids;
  }
  const edit = (id, o) => { const x = S.items.get(id); return x ? put({ id, kind: x.kind, team: o.team != null ? o.team : x.team, job: x.job, data: Object.assign({}, x.data, o.data) }) : []; };
  function del(id) {
    const x = S.items.get(id); if (!x || noEdit()) return;
    for (const y of [...S.items.values()]) if (x.kind === "job" && y.job === id) { S.items.delete(y.id); delete S.pend[y.id]; } else if (x.kind === "claim" && y.data.cl === id) { delete y.data.cl; }
    S.items.delete(id);
    if (S.mode === "live") { if (x.rev == null && !(S.pend[id] && S.pend[id].base != null)) S.pend[id] = { at: uniqAt(), base: null, deleted: true, kind: x.kind, team: x.team, job: x.job }; else S.pend[id] = { at: uniqAt(), base: x.rev, deleted: true, kind: x.kind, team: x.team, job: x.job }; }
    store(); emit(); soon();
  }

  // ------------------------------------------------------------------ 계산 (화면이 씀)
  const all = (kind) => [...S.items.values()].filter((x) => x.kind === kind);
  const teams = () => (!S.me ? [] : S.me.teams || (S.me.lead ? [1, 2] : [S.me.team]));      // 내가 보는 팀 (직원은 자기 팀, 팀장은 맡은 팀, 실장부터 위는 모두)
  const nameOf = (t) => (t ? DN[S.me ? S.me.dept : "I"] + t + "팀" : "전체");
  const staff = (t) => S.people.filter((p) => !p.lead && (!t || p.team === t));      // t 없으면 부서 전체 (다른 팀에서 지원)
  const crew = () => S.people.filter((p) => !p.lead && teams().includes(p.team));      // 내가 보는 팀의 직원
  const leads = () => S.people.filter((p) => p.lead && (p.id === S.me.id || (rank(p.role || "lead") < 4 && (!(p.teams || []).length || p.teams.some((t) => teams().includes(t))))));      // 우리 팀의 팀장 · 실장
  const boss = (t) => { const L = S.people.filter((p) => p.lead && (p.role || "lead") === "lead"); return L.find((p) => (p.teams || []).includes(t)) || L.find((p) => !(p.teams || []).length) || S.people.find((p) => p.role === "chief") || null; };      // 그 팀의 팀장 (보고서의 책임기술자)
  const myTeams = () => (!S.me ? "" : S.me.lead ? `${DN[S.me.dept]} ${span(teams())}팀` : nameOf(S.me.team));
  const title = () => (!S.me ? "" : S.me.lead ? (S.me.role === "admin" ? "프로그램 관리자" : ROLE[S.me.role] || "팀장") : nameOf(S.me.team));
  const isMe = (w) => !!w && !!S.me && (Array.isArray(w[0]) ? w.some((x) => x[0] === S.me.id) : w[0] === S.me.id);
  const names = (w) => (w || []).map((x) => x[1]);
  const jobOf = (x) => S.items.get(x.job);
  const rName = (d) => [d.l, d.t, d.r].filter(Boolean).join(" ");
  const rounds = (jid) => all("round").filter((x) => !x.sup && (!jid || x.job === jid)).sort((a, b) => (a.data.i || 0) - (b.data.i || 0));
  const claims = (jid) => all("claim").filter((x) => !jid || x.job === jid).sort((a, b) => a.data.no - b.data.no);
  const jobs = (ts) => all("job").filter((x) => !ts || ts.includes(x.team)).sort((a, b) => String(a.data.s).localeCompare(b.data.s, "ko"));
  const sum = (a, f) => a.reduce((x, y) => x + (+f(y) || 0), 0);
  const left = (x) => (x.data.act && !x.data.del && x.data.due ? diff(x.data.due, today()) : null);   // 납품까지 남은 날 (음수 = 지남)
  // 전체일정표의 과업 (진행과업 · 3종).  이름은 짧은 이름, 없으면 앞의 (발주처)를 뺀 용역명
  const subOf = (d) => [d.pj, d.sub].filter(Boolean).join(" · ");      // 프로젝트(공정) · 내용
  const cos = (c) => all("co").filter((x) => !c || x.data.c === c), coOn = () => S.mode === "demo" || !!(S.me && S.me.co), nosp = (s) => String(s || "").replace(/\s/g, "").toLowerCase();
  const coS = (d) => d.sh || d.s.replace(/^(\s*\([^)]*\))+\s*/, "") || d.s;
  const coOf = (d) => { const x = d.co && ["업무", "현장", "파견", "납품"].includes(d.type) && S.items.get(d.co); return x && x.kind === "co" ? x : null; }, coName = (d) => { const x = coOf(d); return x ? coS(x.data) : ""; };
  const coList = () => [...cos("run"), ...cos("tri")].filter((x) => !x.data.done).sort((a, b) => (a.data.no || "~").localeCompare(b.data.no || "~", "ko", { numeric: true }));      // 아직 안 끝난 과업, 번호 차례
  const coFind = (t) => { const q = nosp(t), L = q ? coList().filter((x) => nosp(coS(x.data)) === q || nosp(x.data.s) === q) : []; return L.length === 1 ? L[0].id : ""; };      // 적은 글이 꼭 한 과업의 이름이면 그 번호
  const vat = (n) => Math.round(n * 1.1);
  const reports = (ts) => all("round").filter((x) => !x.sup && x.data.act && !x.data.del && (!ts || ts.includes(x.team))).sort((a, b) => (left(a) ?? 9999) - (left(b) ?? 9999));
  // 용역 하나의 회수 · 돈
  function stat(j) {
    const R = rounds(j.id), C = claims(j.id), act = R.filter((x) => x.data.act).length, dl = R.filter((x) => x.data.del).length, cl = R.filter((x) => x.data.cl).length;
    const can = vat(sum(R.filter((x) => x.data.del && !x.data.cl), (x) => x.data.pr)), billed = sum(C, (c) => c.data.a), paid = sum(C, (c) => sum(c.data.pays || [], (p) => p.a));
    const q = +j.data.q || R.length, late = R.some((x) => left(x) != null && left(x) < 0), T0 = today();
    const next = j.data.stop ? null : R.filter((x) => !x.data.act && x.data.plan).sort((a, b) => (a.data.plan < b.data.plan ? -1 : 1))[0] || null;
    const due = R.filter((x) => left(x) != null).sort((a, b) => left(a) - left(b))[0] || null;
    const st = j.data.stop ? ["공사 중지", "y"] : late ? ["기한 지남", "r"] : act > q ? [`${act - q}회 초과`, "y"] : !act && !next ? ["새 용역", "a"] : R.length && dl >= R.length && dl >= q ? ["납품 끝", "g"] : ["진행 중", "n"];
    return { q, act, dl, cl, can, billed, paid, rest: billed - paid, k: +j.data.k || 0, next, due, st, R, C, over: next && next.data.plan < T0 };
  }
  // 달력에 놓을 일정 목록 [{id, kind, d, team, tm, s 현장, sub, w, done, due, off, sup}]
  const ORD = { 종일: "00", 오전: "08:00", 오후: "13:00", 기한: "99" };
  function events(ts) {
    const o = [], see = (t) => t === 0 || ts.includes(t);
    for (const x of all("round")) {
      const d = x.data, j = jobOf(x), s = x.sup ? d.s : j ? j.data.s : "", day = d.act || d.plan;
      if (!x.sup && !see(x.team)) continue;
      if (day) o.push({ id: x.id, kind: "round", d: day, team: x.team, tm: d.tm || "종일", s, sub: rName(d), w: d.w || [], done: !!d.act, sup: !!x.sup });
      if (!x.sup && left(x) != null) o.push({ id: x.id, kind: "round", d: d.due, team: x.team, tm: "기한", s, sub: rName(d) + " 납품 기한", w: [], au: d.au || [], due: true, left: left(x) });
    }
    const X = S.me && S.me.dept === "D" ? new Map(sites().map((x) => [x.bid, x])) : new Map();      // 현장조사와 이어진 일정은 이름 · 단계를 그때그때 가져옴
    for (const x of all("ev")) {
      const d = x.data, sv = d.bid && X.get(d.bid); if (!d.d0 || d.type === "비고" || (!x.sup && !see(x.team))) continue;
      for (let k = d.d0, n = 0; k <= (d.d1 || d.d0) && n < 366; k = addDay(k, 1), n++) o.push({ id: x.id, kind: "ev", d: k, team: x.team, tm: d.tm || "종일", s: (sv && sv.s) || coName(d) || d.s || d.type, sub: subOf(d) || d.type, w: d.w || [], sv: sv || null, off: d.type !== "현장", type: d.type, sup: !!x.sup, cut: !!d.x, star: !!d.star, ok: !!d.ok, done: !!d.ok || (d.type === "현장" && k < today()) });
    }
    // 과업 마감일: 과업마다 하나 (우리 팀 과업, 완료 · 중지 빼고)
    const G = new Map(); if (X.size) for (const x of surveys(ts)) G.set(x.pid, [...(G.get(x.pid) || []), x]);
    for (const g of G.values()) {
      const x = g[0], who = new Set(g.flatMap((y) => y.all)), t = [...new Set(g.flatMap((y) => y.teams))]; if (!x.end) continue;
      o.push({ id: "pj:" + x.pid, kind: "pj", d: x.end.slice(0, 10), team: t.length === 1 ? t[0] : 0, tm: "기한", s: x.p, sub: "과업 마감", w: [], aus: S.people.filter((p) => !p.lead && who.has(p.name)).map((p) => [p.id, p.name]), due: true, left: diff(x.end.slice(0, 10), today()), sv: x });
    }
    return o.sort((a, b) => a.d.localeCompare(b.d) || (ORD[a.tm] || a.tm).localeCompare(ORD[b.tm] || b.tm));
  }
  // 공휴일 (「관공서의 공휴일에 관한 규정」 2026. 4. 30. 개정까지). 선거일 · 임시공휴일은 그때그때 정해지므로 없음
  //   LUNAR = 해마다 [설날, 부처님오신날, 추석] 양력 날짜. 2036년 뒤를 쓰려면 여기에 더하기
  const LUNAR = { 2025: ["01-29", "05-05", "10-06"], 2026: ["02-17", "05-24", "09-25"], 2027: ["02-07", "05-13", "09-15"], 2028: ["01-27", "05-02", "10-03"], 2029: ["02-13", "05-20", "09-22"], 2030: ["02-03", "05-09", "09-12"], 2031: ["01-23", "05-28", "10-01"], 2032: ["02-11", "05-16", "09-19"], 2033: ["01-31", "05-06", "09-08"], 2034: ["02-19", "05-25", "09-27"], 2035: ["02-08", "05-15", "09-16"], 2036: ["01-28", "05-03", "10-04"] };
  const hol = {};
  function holidays(y) {
    if (hol[y]) return hol[y]; const M = {}, add = (d, n, sub) => { (M[d] = M[d] || []).push([n, sub]); };      // sub: "" 대체 없음 · "w" 토 · 일과 겹치면 · "s" 일요일과 겹치면 (둘 다 다른 공휴일과 겹쳐도)
    for (const [d, n, sub, from] of [["01-01", "신정", ""], ["03-01", "삼일절", "w"], ["05-01", "노동절", "w", 2026], ["05-05", "어린이날", "w"], ["06-06", "현충일", ""], ["07-17", "제헌절", "w", 2026], ["08-15", "광복절", "w"], ["10-03", "개천절", "w"], ["10-09", "한글날", "w"], ["12-25", "성탄절", "w"]]) if (!from || y >= from) add(`${y}-${d}`, n, sub);
    const L = LUNAR[y]; if (L) { add(`${y}-${L[1]}`, "부처님오신날", "w"); for (const [d, n] of [[L[0], "설날"], [L[2], "추석"]]) for (const k of [-1, 0, 1]) add(addDay(`${y}-${d}`, k), k ? n + " 연휴" : n, "s"); }
    const out = Object.fromEntries(Object.entries(M).map(([d, X]) => [d, X.map((x) => x[0]).join(" · ")])), dow = (d) => D_(d).getDay();
    for (const d of Object.keys(M).sort()) { const X = M[d], w = dow(d); if (!X.some(([, s]) => s && (X.length > 1 || w === 0 || (s === "w" && w === 6)))) continue; let t = addDay(d, 1); while (out[t] || dow(t) % 6 === 0) t = addDay(t, 1); out[t] = "대체공휴일"; }
    return (hol[y] = out);
  }
  const holiday = (d) => holidays(+d.slice(0, 4))[d] || "", rest = (d) => D_(d).getDay() % 6 === 0 || !!holiday(d);      // rest = 토 · 일 · 공휴일

  // ------------------------------------------------------------------ 아침 알림 글 (js/morning.js 가 휴대폰에 맡기고, 업무홈이 미리 보여 줌)
  //   그날 갈 현장 · 회의, 납품 3일 전 · 오늘 · 지남.  알릴 것이 없으면 null.  기한 지남만 있으면 쉬는 날에는 안 알림
  function morning(d) {
    if (!S.me || S.as) return null; const lead = S.me.lead, E = events(teams()).filter((e) => e.d === d && !e.due && !e.done && !e.cut && (lead ? !e.off : isMe(e.w) || (e.off && !e.w.length))), F = E.filter((e) => !e.off), O = E.filter((e) => e.off);
    const R = reports(teams()).filter((x) => (lead || isMe(x.data.au)) && x.data.due).map((x) => [diff(x.data.due, d), ((jobOf(x) || { data: {} }).data.s || "") + " " + rName(x.data)]), at = (n) => R.filter((x) => x[0] === n), old = R.filter((x) => x[0] < 0), rv = lead && diff(d, today()) <= 1 ? reports(teams()).filter((x) => x.data.rep === 2).length : 0;
    const head = [], text = [], put1 = (L, h1, f) => { if (L.length) { head.push(h1(L.length)); for (const x of L.slice(0, 5)) text.push(f(x)); if (L.length > 5) text.push(`외 ${L.length - 5}건`); } };
    put1(F, () => `현장 ${new Set(F.map((e) => e.s)).size}곳`, (e) => `${e.tm} ${e.s}${lead ? " · " + names(e.w).join(", ") : e.sub && e.sub !== e.s ? " · " + e.sub : ""}`); put1(O, (n) => `일정 ${n}건`, (e) => (e.type === "업무" ? [e.s !== e.type ? e.s : "", e.sub !== e.type ? e.sub : ""].filter(Boolean).join(" ") : `${e.tm} ${e.s}`));
    put1(at(0), (n) => `오늘 납품 ${n}건`, (x) => "오늘 납품: " + x[1]); put1(at(3), (n) => `납품 3일 전 ${n}건`, (x) => "3일 뒤 납품: " + x[1]);
    if (rv) { head.push(`검토할 것 ${rv}건`); text.push(`검토를 기다리는 보고서 ${rv}건`); }
    if (old.length && (head.length || !rest(d))) { head.push(`기한 지남 ${old.length}건`); text.push(`납품 기한이 지난 보고서 ${old.length}건`); }
    return head.length ? { title: head.join(" · "), text: text.join("\n") } : null;
  }

  // ------------------------------------------------------------------ 연습 (예시 자료 — 저장되지 않음)
  const DEMO = [["D1a", "오하늘", "D", 1], ["D1b", "서지안", "D", 1], ["D2a", "민도윤", "D", 2], ["D2b", "윤서우", "D", 2], ["DL", "강팀장", "D", 0], ["I1a", "김가온", "I", 1], ["I1b", "이나래", "I", 1], ["I1c", "정마루", "I", 1], ["I2a", "박다솔", "I", 2], ["I2b", "최라온", "I", 2], ["IL", "한팀장", "I", 0], ["S1a", "가다온", "S", 1], ["S1b", "나로운", "S", 1], ["S1c", "두리안", "S", 1], ["S1d", "라임하", "S", 1], ["SL", "마팀장", "S", 0], ["D3a", "허가람", "D", 3], ["D3b", "모도담", "D", 3], ["DM", "남팀장", "D", 0, "lead", [3]], ["DC", "표실장", "D", 0, "chief"], ["HQ", "윤본부장", "D", 0, "head"]];      // [번호, 이름, 부서, 팀, 직급, 맡은 팀]
  const ROLES = [["D1a", "진단1팀 직원"], ["D2a", "진단2팀 직원"], ["DL", "진단 1 · 2팀 팀장"], ["DC", "진단 실장"], ["HQ", "본부장 (모든 부서)"], ["I1a", "점검1팀 직원"], ["I2a", "점검2팀 직원"], ["IL", "점검 팀장"], ["S1a", "설계1팀 직원"], ["SL", "설계 팀장"]];
  let demoAll = null, demoSur = null, demoNew = null;                                   // demoNew = {P 사람들의 자리, n 부서의 팀 수, Q 허가를 기다리는 요청}
  const dm = () => demoNew || (demoNew = { P: DEMO.map(([id, name, d, t, role, ts]) => ({ id, name, dept: d, team: t, role: role || (t ? "staff" : "lead"), teams: ts || (t || role ? [] : [1, 2]) })), n: { D: 3, I: 2, S: 2 }, Q: [{ id: "D3a", at: "1", to: { dept: "D", role: "staff", team: 1, teams: [] } }, { id: "D2b", at: "2", to: { dept: "D", role: "lead", team: 0, teams: [2] } }] });
  function demoMy(what, v) {
    const D = dm(), id = S.me.id, of = (x) => D.P.find((p) => p.id === x), put_ = (x, o) => { Object.assign(of(x), { dept: o.dept, role: o.role, team: o.role === "staff" ? o.team : 0, teams: o.role === "lead" ? [...o.teams].sort() : [] }); D.Q = D.Q.filter((q) => q.id !== x); }, out = {}, m0 = of(id), q0 = D.Q.find((q) => q.id === v.id);
    if (what === "set") { if (free(m0, v)) { put_(id, v); out.done = true; } else { D.Q = [...D.Q.filter((q) => q.id !== id), { id, at: String(Date.now()), to: { dept: v.dept, role: v.role, team: v.team, teams: v.teams } }]; out.asked = true; } }
    if (what === "cancel") D.Q = D.Q.filter((q) => q.id !== id); if (what === "ok" && q0) put_(v.id, q0.to); if (what === "no") D.Q = D.Q.filter((q) => q.id !== v.id); if (what === "give") put_(v.id, v);
    if (what === "count") { const own = m0.role === "lead" && m0.dept === v.dept; if (own && m0.teams.join() === String(v.n + 1)) out.error = "맡은 팀이 이 팀뿐이라 없앨 수 없습니다"; else if (D.P.some((p) => p.dept === v.dept && !(own && p === m0) && Math.max(p.team, ...p.teams) > v.n) || (demoAll || []).some((x) => x.dept === v.dept && x.team > v.n)) out.error = "없애려는 팀에 사람이나 일정이 남아 있습니다"; else { if (own) m0.teams = v.n > D.n[v.dept] ? [...m0.teams, v.n] : m0.teams.filter((t) => t <= v.n); D.n[v.dept] = v.n; } }
    if (what) { pick(id, S.me.dept); emit(); }
    const m = of(id), q = D.Q.find((x) => x.id === id), T_ = (x) => ({ ...x, from: of(x.id), name: of(x.id).name });
    return Promise.resolve({ ...out, id, name: m.name, me: m, wait: false, n: { ...D.n }, count: rank(m.role) >= 4 ? Object.keys(DN) : rank(m.role) > 1 ? [m.dept] : [], req: q ? { ...q.to, who: D.P.filter((p) => p.id !== id && may(p, q.to)).sort((a, b) => rank(a.role) - rank(b.role)).map((p) => p.name) } : null, todo: D.Q.filter((x) => x.id !== id && may(m, x.to)).map(T_), crew: rank(m.role) > 1 ? D.P.filter((p) => p.id !== id && may(m, p)) : [] });
  }
  function sample() {
    const T0 = today(), o = [], P = (id) => { const x = DEMO.find((y) => y[0] === id); return [x[0], x[1]]; }, add = (kind, dept_, team, job, data, id) => { id = id || `x${o.length}`; o.push({ id, kind, dept: dept_, team, job: job || "", data, at: 1, rev: 1 }); return id; };
    // 회차 글: c-90 청구 끝(90일 전 조사) · d-40 납품 · a-20:1 조사 끝(보고서 단계 1) · p0 예정(0일 뒤) · - 날짜 미정.  @09:30 시간 · +I1b 같이 가는 사람
    const J = (s, con, team, own, q, lines, more = {}) => {
      const jid = add("job", "I", team, "", Object.assign({ s, con, own: P(own), a: addMonth(T0, -8).slice(0, 7), b: addMonth(T0, 16).slice(0, 7), q, k: 0, ct: [[con, "문가상 안전관리자", "010-0000-0101"], ["예시장비", "오보기 소장", "010-0000-0102"]], addr: "서울특별시 중구 세종대로 110" }, more));
      let i = 0, k = 0, cs = [];
      for (const [l, t, pr, spec] of lines) spec.split(" ").forEach((z, n) => {
        const m = /^([cdap-])(-?\d+)?(?::(\d))?(?:@([^+]+))?(?:\+(\w+))?$/.exec(z), day = m[2] != null ? addDay(T0, +m[2]) : "";
        const d = { i: i++, l, t, r: `${n + 1}차`, pr, plan: day, tm: m[4] || "종일", w: day ? [P(own), ...(m[5] ? [P(m[5])] : [])] : [], act: "", due: "", rep: 0, del: "", au: P(own) }; k += pr;
        if (/[cda]/.test(m[1])) { d.act = day; d.due = addMonth(day, 1); d.rep = m[1] === "a" ? +m[3] || 0 : 3; if (m[1] !== "a") d.del = addDay(day, 18); }
        const rid = add("round", "I", team, jid, d); if (m[1] === "c") cs.push([rid, d]);
      });
      o.find((x) => x.id === jid).data.k = vat(k);
      if (cs.length) { const a = vat(sum(cs, (x) => x[1].pr)), cid = add("claim", "I", team, jid, { no: 1, date: addDay(T0, -40), a, pays: more.half ? [{ d: addDay(T0, -15), a: a / 2 }] : [{ d: addDay(T0, -15), a }] }); cs.forEach((x) => { x[1].cl = cid; }); }
      return jid;
    };
    J("한빛지구 공동주택", "가상종합건설", 1, "I1a", 14, [["건축물", "", 24e5, "c-200 d-28 -"], ["굴착공사", "", 12e5, "c-180 c-150"], ["타워크레인", "1호기", 15e5, "d-60 a-30:1 p0@09:30+I1b -"], ["타워크레인", "2호기", 15e5, "a-20:0 p5 -"], ["흙막이 지보공", "", 8e5, "a-34:1 -"], ["거푸집/동바리", "", 8e5, "p0@14:00 -"]], { half: 1 });
    J("다온지구 업무시설", "예시건설", 1, "I1b", 6, [["천공기", "2호기", 16e5, "c-120 a-13:0 p4"], ["흙막이 지보공", "", 16e5, "d-50 a-23:3 p0@오후"]]);
    J("도담초 증축", "모형건설", 1, "I1a", 3, [["건축물", "", 33e5, "- - -"]]);
    J("가람 주차타워", "예시건설", 1, "I1c", 4, [["천공기", "1호기", 6e6, "c-170 c-100 d-60"], ["건축물", "", 6e6, "d-70 d-45"]]);
    J("온새미 체육관", "견본산업개발", 1, "I1c", 6, [["거푸집/동바리", "", 15e5, "d-55 a-1:0 p0@오전"], ["비계", "B동", 15e5, "a-8:0 p6 -"]]);
    J("새봄 물류센터", "견본산업개발", 2, "I2a", 6, [["거푸집/동바리", "", 34e5, "c-130 d-65 a-27:2"], ["비계", "B동", 34e5, "p0@10:00 - -"]]);
    J("누리 업무단지", "모형건설", 2, "I2b", 7, [["천공기", "2호기", 16e5, "d-50 a-9:1 p0@오후"], ["항타 및 항발기", "2호기", 16e5, "a-16:1 p5 -"], ["굴착공사", "", 16e5, "a-2:0+I1c"]]);
    J("은하 복합시설", "가상종합건설", 2, "I2b", 4, [["건축물", "", 3e6, "c-140 d-90 - -"]], { stop: true, half: 1 });
    const old = o.find((x) => x.kind === "round" && x.data.l === "타워크레인" && x.data.t === "1호기" && x.data.r === "2차"); old.data.bad = [["tc-7", "연결 볼트 · 핀", "마스트 3단 연결 볼트 2개가 풀려 있음"], ["tc-13", "신호수 · 출입 통제", "작업구역 출입 통제 줄이 끊어져 있음"]];      // 3차에서 이어받기 연습
    const SV = Object.fromEntries(DSUR().map((x) => [x.s, x])), E = (dept_, team, type, s, sub, a, b, w, tm) => add("ev", dept_, team, "", Object.assign({ type, s, sub, d0: addDay(T0, a), d1: b > a ? addDay(T0, b) : "", tm: tm || "종일", w: w.map(P) }, SV[s] ? { pid: SV[s].pid, bid: SV[s].bid } : {}));
    E("I", 0, "회의", "연말 안전 회의", "", 7, 7, [], "15:00"); E("I", 1, "교육", "보수교육", "", 4, 5, ["I1c"]); E("I", 2, "휴가", "휴가", "", 5, 6, ["I2a"]); E("I", 1, "휴가", "휴가", "", 6, 6, ["I1b"], "오후");
    E("D", 0, "회의", "주간 업무 회의", "", 4, 4, [], "09:00"); E("D", 1, "현장", "가온빌딩 별관", "외관조사", -1, 0, ["D1a", "D1b"]); E("D", 1, "현장", "솔빛도서관 본관", "추가조사", 4, 5, ["D1a", "D1b"]); E("D", 1, "현장", "가온빌딩 본관", "외관조사", -16, -14, ["D1a"]); E("D", 1, "현장", "가온빌딩 본관", "재료시험", 2, 2, ["D1a"], "오전");
    E("D", 2, "현장", "해솔중학교 체육관", "외관조사", 0, 0, ["D2a"]); E("D", 2, "현장", "늘봄아파트 101동", "하중조사", 4, 6, ["D2a", "D2b"]); E("D", 2, "휴가", "휴가", "", 3, 3, ["D2b"]);
    week(E, o); board(o);
    return o;
  }
  // 전체일정표 연습
  function board(o) {
    const T0 = today(), M = T0.slice(0, 7), at = (n) => addDay(M + "-10", n), y = T0.slice(2, 4), add = (c, d) => o.push({ id: "xc" + o.length, kind: "co", dept: "D", team: 0, job: "", data: { c, ...d }, at: 1, rev: 1 }), R = (b, no, s, a, z, pm, more) => add("run", { b, no: no.replace("26", y), s, sh: "", a: a == null ? "" : at(a), z: z == null ? "" : at(z), pm, done: "", cr: at(-90), ...more });
    o.push({ id: "co_set", kind: "co", dept: "D", team: 0, job: "", data: { c: "set", names: ["예시구조엔지니어링", "예시이앤씨", "예시안전"], tri: "3종시설물 정기점검", new: "신규 건설공사 안전점검(계약진행)" }, at: 1, rev: 1 });
    R(0, "a26-01", "(예시시) 다온 업무시설 구조설계", -120, 12, "마팀장/가다온", { sh: "다온 업무시설" }); R(0, "a26-02", "한빛 주차장 구조안전성 검토", -6, 60, "마팀장"); R(0, "a26-03", "가람 주차타워 보강설계", -40, 5, "마팀장/나로운"); R(0, "a26-04", "늘봄아파트 정밀안전점검", 8, 90, "강팀장"); R(0, "a26-05", "육교 현판 구조검토", null, null, "강팀장", { n: 15 });
    R(1, "e26-01", "(모형구) 솔빛도서관 내진성능평가", -30, 45, "강팀장/서지안"); R(1, "e26-02", "제3종시설물 실태조사 (14개소)", -20, 14, "강팀장"); R(1, "e26-03", "해솔중학교 정기안전점검", 2, 33, "강팀장/민도윤"); R(2, "s26-01", "(모형시) 풍경고가 정밀안전점검", -60, 100, "한팀장"); R(2, "s26-02", "급경사지 안전점검", -8, 19, "한팀장");
    R(0, "a26-00", "의료시설 실태조사 (5개소)", -50, -3, "강팀장", { done: at(-3) }); add("tri", { b: 0, no: `a${y}-C01`, s: "예시중학교 (상반기)", sh: "", a: at(3), z: at(31), pm: "", done: "", cr: at(-9) }); add("tri", { b: 1, no: `e${y}-C02`, s: "모형여고 (상반기)", sh: "", a: at(16), z: at(150), pm: "", done: "", cr: at(-9) });
    add("new", { m: M, no: `b${y}-30`, cl: "모형시", s: "예시 4구역", k: 9000 }); add("new", { m: M, no: `b${y}-31`, cl: "가상본부", s: "가-00시설", k: 390 }); add("soon", { s: "제2공장 옥상층 구조안전진단", d: at(40) }); add("soon", { s: "모형시 3종 실태조사 (2개소)", d: "" });
  }
  // 주간표 연습: 이번 주와 지난주 (월요일 기준 a · b 번째 날)
  function week(E, o) {
    const T0 = today(), m0 = -((D_(T0).getDay() + 6) % 7), M = addDay(T0, m0), W = (dept_, team, type, s, sub, a, b, w, more) => { for (let k = a; k <= b; k++) for (const p of w) { if (rest(addDay(M, k))) continue; E(dept_, team, type, s, sub, m0 + k, m0 + k, [p]); Object.assign(o[o.length - 1].data, more); } };
    for (const z of [-7, 0, 7]) {
      W("S", 0, "업무", "", "설계 검토 회의 준비", z, z + 3, ["SL"], { ln: 1 }); W("S", 1, "업무", "다온 업무시설", z < 0 ? "보고서 작성" : "보고서 검토 및 수정", z, z + 1, ["S1a"], { ln: 1, ok: z < 0 ? 1 : 0 }); W("S", 1, "업무", "한빛 주차장", "구조 안전성 검토", z + 1, z + 4, ["S1a"], { ln: 2, pj: "지하 1층 보강" });
      W("S", 1, "업무", "가람 주차타워", "보고서 검토 및 수정", z, z + 3, ["S1b"], { ln: 1, pj: "승강기 증설" }); W("S", 1, "파견", "", "진단팀 파견", z, z + 2, ["S1c"], { ln: 1 }); W("S", 1, "업무", "한빛 주차장", "도면 검토 및 기본 모델링", z + 3, z + 4, ["S1c"], { ln: 1 }); W("S", 1, "업무", "한빛 주차장", "도면 검토 및 기본 모델링 작성", z, z + (z ? 4 : 1), ["S1d"], { ln: 1 });
    }
    E("S", 0, "회의", "주간 업무 회의", "", m0 + 7, m0 + 7, [], "09:00"); E("S", 1, "현장", "한빛 주차장", "현장 확인", m0 + 8, m0 + 9, ["S1a", "S1b"], "오후"); E("S", 1, "납품", "가람 주차타워", "보고서", m0 + 3, m0 + 3, ["S1b"]);
    W("S", 1, "휴가", "연차", "", 2, 4, ["S1d"], { ln: 1 }); W("S", 1, "업무", "다온 업무시설", "부록 작성", 2, 2, ["S1a"], { ln: 1, x: 1 });
    [["가람 주차타워", "r"], ["보고서 발송 (발주처 두 곳)", "r"], ["자문회의 날짜는 아직 미정", ""]].forEach(([s, c], i) => o.push({ id: "xn" + i, kind: "ev", dept: "S", team: 1, job: "", data: { type: "비고", s, c, d0: M, i }, at: 1, rev: 1 }));
    [["업무", "가람 주차타워", "보강안 비교표 만들기"], ["업무", "", "새 기준 정리해서 팀에 돌리기"]].forEach(([type, s, sub], i) => o.push({ id: "xu" + i, kind: "ev", dept: "S", team: 1, job: "", data: { type, s, sub, d0: "", d1: "", tm: "종일", w: [["S1a", "가다온"]] }, at: 1, rev: 1 }));
  }
  const DSUR = () => [["가온빌딩", "본관", "조사중", 86, "오하늘", 20, "g", -1], ["가온빌딩", "별관", "조사중", 14, "서지안", 20, "g", 0], ["솔빛도서관", "본관", "추가조사", 60, "서지안", 40, "s", -6], ["솔빛도서관", "서고동", "조사전", 0, "서지안", 40, "s"], ["해솔중학교", "본관", "보고서작성", 80, "민도윤", 6, "h", -9], ["해솔중학교", "체육관", "조사중", 21, "민도윤", 6, "h", 0], ["늘봄아파트", "101동", "조사중", 72, "윤서우", 33, "n", -3], ["늘봄아파트", "102동", "조사전", 0, "민도윤", 33, "n"]]
    .map(([p, b, st, n, who, e, k, l], i) => ({ pid: "demo-" + k, bid: "demo-b" + i, p, b, s: p + " " + b, st, n, last: l == null ? "" : addDay(today(), l), who: [who], all: [who], addr: "서울특별시 중구 세종대로 110", end: addDay(today(), e), stop: false }));
  const pick = (id, at) => { const d = dm().P.find((x) => x.id === id), lead = d.role !== "staff", all_ = rank(d.role) > 3, dp = (all_ && at) || d.dept, n = dm().n[dp], ts = !lead ? [d.team] : d.role === "lead" ? d.teams : Array.from({ length: n }, (_, i) => i + 1), me = { id, name: d.name, dept: dp, team: d.team, lead, role: d.role, teams: ts, n, all: all_ };
    if (demoAll) for (const x of S.items.values()) if (!x.sup) { const i = demoAll.findIndex((y) => y.id === x.id), v = Object.assign({ dept: S.me.dept }, x); if (i < 0) demoAll.push(v); else demoAll[i] = v; }      // 방금 고친 것 기억
    if (demoAll && S.me) demoAll = demoAll.filter((x) => (x.dept !== S.me.dept && x.kind !== "co") || !(x.team === 0 || S.me.teams.includes(x.team)) || S.items.has(x.id)); else demoAll = sample();
    const see = demoAll.filter((x) => x.dept === me.dept || x.kind === "co"), L = see.filter((x) => x.team === 0 || ts.includes(x.team)), sup = see.filter((x) => !L.includes(x) && (x.data.w || []).some((w) => w[0] === id)).map((x) => ({ id: x.id, kind: x.kind, team: x.team, job: "", sup: true, data: Object.assign({}, x.data, { s: x.data.s || (see.find((y) => y.id === x.job) || { data: {} }).data.s }) }));
    Object.assign(S, { mode: "demo", why: "", org: "연습", me, todo: dm().Q.filter((q) => q.id !== id && may(d, q.to)).length, people: dm().P.filter((x) => x.dept === dp && (lead || x.role === "chief" || x.team === d.team || x.teams.includes(d.team))).map((x) => ({ id: x.id, name: x.name, team: x.team, lead: x.role !== "staff", role: x.role, teams: x.teams })), items: new Map([...L, ...sup].map((x) => [x.id, JSON.parse(JSON.stringify(x))])), pend: {}, tag: null, msg: "" }); };
  function demo(id) { if (S.mode !== "demo") { demoSaved = Object.assign({}, S); S.me = null; demoAll = null; demoSur = null; demoNew = null; } pick(id || "I1a"); emit(); }
  function endDemo() { const v = demoSaved; demoSaved = null; demoAll = null; demoSur = null; demoNew = null; if (v) Object.assign(S, v); else clear(""); emit(); soon(0); }

  // ------------------------------------------------------------------ 현장조사와 연결 (진단팀). 과업 · 건물은 현장조사(js/projects.js)에 하나만 있고, 일정(ev)은 그 번호(pid · bid)만 가짐
  const live = () => S.mode === "live" && window.PJ && window.TS;
  const dayOf = (t) => { const d = new Date(t || ""); return isNaN(d) ? "" : iso(d); };
  let memo = null;                                                                    // 한 번 그리는 동안은 같은 목록을 다시 씀
  // 모든 건물 [{pid, bid, p 과업, b 건물, s 이름, st 단계, n 검측점, last 마지막 기록 날, who 담당, all 관련된 사람, end 마감, stop}]
  function sites() {
    if (S.mode === "demo") return demoSur || (demoSur = DSUR());
    if (!live()) return []; if (memo) return memo; Promise.resolve().then(() => { memo = null; });
    const D = PJ.data; return memo = D.projects.flatMap((p) => { const stop = TS.stageOf(D, p) === "중지", fin = p.state === "완료"; return p.buildings.map((b) => { const g = b.sum && b.sum.log && b.sum.log[0], r = TS.remoteLast(D, b);
      return { pid: p.id, bid: b.id, p: p.name, b: b.name, s: [p.name, b.name].filter(Boolean).join(" "), st: fin ? "완료" : TS.bStage(D, b), n: TS.nRec(D, b), last: [g && dayOf(g.at), r && dayOf(r.at)].filter(Boolean).sort().pop() || "", addr: b.addr || "", who: b.owners && b.owners.length ? b.owners : p.members || [], all: [...(p.members || []), ...p.buildings.flatMap((x) => x.owners || [])], end: p.end || "", stop }; }); });
  }
  const hasSites = () => S.mode === "demo" ? !!S.me && S.me.dept === "D" : !!live();      // 현장조사의 과업 목록을 쓸 수 있나 (PC 에는 없음)
  const site = (bid) => (bid ? sites().find((x) => x.bid === bid) || null : null);
  // 이름 → 팀 (팀장은 빼고), 일정이 잡힌 건물 → 팀
  const teamMaps = () => { const N = {}, B = {}; for (const p of S.people) if (!p.lead) N[p.name] = p.team; for (const x of all("ev")) if (x.data.bid && !x.sup) (B[x.data.bid] = B[x.data.bid] || []).push(x.team); return { N, B }; };
  // 우리 팀 건물: 과업에 우리 팀 이름이 있거나 우리 팀 일정이 잡힌 것. 완료 · 중지는 뺌.  every = 회사 전체
  function surveys(ts, every) {
    const { N, B } = teamMaps();
    return sites().filter((x) => x.st !== "완료" && !x.stop).map((x) => Object.assign({}, x, { teams: [...new Set([...x.all.map((n) => N[n]), ...(B[x.bid] || [])].filter(Boolean))] })).filter((x) => every || x.teams.some((t) => ts.includes(t)));
  }
  // 회사 전체의 과업까지 볼 수 있나: 본부장부터 위와 프로그램 관리자만 (직급을 모르는 예전 서버에서는 전처럼 모두)
  const wholeCo = () => !S.me || !!S.me.all || !S.me.role;
  // 담당자가 아무도 없는 과업은 팀장부터 위에게 보임 (배정하게)
  function ourTask(p) { const { N, B } = teamMaps(), ts = teams(); if (S.me && S.me.lead && !p.members.length && !p.buildings.some((b) => (b.owners || []).length)) return true; return [...p.members, ...p.buildings.flatMap((b) => b.owners || [])].some((n) => ts.includes(N[n])) || p.buildings.some((b) => (B[b.id] || []).length); }
  const visits = (bid) => all("ev").filter((x) => !x.sup && x.data.bid === bid && (x.data.d1 || x.data.d0) >= today()).sort((a, b) => a.data.d0.localeCompare(b.data.d0));      // 오늘부터 뒤의 일정
  const poke = () => { memo = null; emit(); };                                                         // 현장조사 쪽이 바뀌었을 때 화면 다시 그리기
  function setStage(pid, bid, st) {
    if (S.mode === "demo") { const x = site(bid); if (x) x.st = st === "조사전" && x.n ? "조사중" : st; emit(); return x && x.st; }
    const p = live() && PJ.data.projects.find((x) => x.id === pid), b = p && p.buildings.find((x) => x.id === bid); if (!b) return "";
    if (noEdit()) return ""; const r = PJ.setStage(p, b, st); poke(); return r;
  }
  // 새 과업 {name, kind, end, blds: [건물 이름], addr, who: [이름]} → {pid, bid}
  function addTask(o) {
    if (S.mode === "demo") { const pid = nid("demo"), B = o.blds.length ? o.blds : ["본동"]; sites().unshift(...B.map((b, i) => ({ pid, bid: pid + i, p: o.name, b, s: o.name + " " + b, st: "조사전", n: 0, last: "", addr: o.addr, who: o.who, all: o.who, end: o.end, stop: false }))); emit(); return { pid, bid: pid + 0 }; }
    if (!live() || noEdit()) return null; const r = PJ.quickAdd(o); poke(); return r;
  }

  if (typeof document !== "undefined") {
    // 남이 바꾼 것 받기: 일정관리 · 정기점검 화면이 열려 있으면 15초, 아니면 1분마다 (바뀐 것이 없으면 답이 아주 짧음)
    let beat = 0; setInterval(() => { if (++beat % 4 && !quick.size) return; if (document.visibilityState === "visible" && wantUid) { start(); if (!run) soon(0); } }, 15 * 1000);
    document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") { start(); if (wantUid) soon(500); } });
    window.addEventListener("online", () => soon(500));
  }
  return { S, DN, ROLE, RK, ROLES, see, look, my, may, free, rank, span, seat, crew, leads, boss, myTeams, title, on, start, sync, put, edit, del, demo, endDemo, dept, today, addDay, addMonth, diff, holiday, rest, morning, nid, all, teams, nameOf, staff, isMe, names, jobOf, rName, rounds, claims, jobs, sum, left, vat, reports, stat, events, cos, coOn, coS, coOf, coName, coList, coFind, nosp, subOf, surveys, hasSites, site, visits, ourTask, wholeCo, setStage, addTask, poke, D_ };
})();
window.TEAM = TEAM;
