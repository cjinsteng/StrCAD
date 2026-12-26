// StrCAD — 과업 목록 공유 (PC BDOI Manager ↔ 어플 현장조사 메인)
//   같은 회사로 확인된 회원끼리(그 밖에는 같은 계정의 PC · 휴대폰 · 탭끼리) 과업 · 건물 · 진행률을 서버(work_sync, server/supabase/03_work_share.sql)로 맞춤
//   도면 · 사진 · 조사 기록(.strsv)은 보내지 않음 — 과업 정보와 '검측 몇 점 · 마지막 작업' 요약만
//   화면 없음(계산 · 맞추기만). 화면은 projects.js. PC 쪽 짝은 cad_analysis/survey/task_share.py (칸 이름이 같아야 함)
//   D(pj:index) 에 더한 칸:
//     p.state  "" = 건물 단계대로 · 중지 (PC 에서 고른 작업전 · 진행중 · 완료 도 읽음)
//     b.stage  조사중 · 추가조사 · 보고서작성 ("" = 조사 기록이 있으면 조사중, 없으면 조사전), 완료 = b.done  → bStage() · setStage()
//         p.nosync / b.nosync = 다른 기기에서 지웠지만 이 기기에 조사가 있어 남긴 것
//     D.acts   다른 기기의 조사 요약 {id: {parent, data}}      D.progs  PC 작업자별 진행률 {id: {parent, data}}
//     D.space  지금 과업함: "c:…" = 회사 · 회원 번호 = 나만      D.org 회사 이름 · D.wait 회사 확인 대기
//     D.stash  {과업함: {projects, acts, progs, hidden}} 예전 회사 · 다른 계정의 과업 — 이 기기에서 숨김, 그 회사로 돌아오면 다시 보임
//     D.share  {과업함: {rev, first, items: {id: [rev, 보낸 내용 표시]}}}     D.ed  {id: [내용 표시, 고친 때 ms]}     D.hidden {과업 id: 1} 이 기기에서만 지움
"use strict";

const TS = (() => {
  const STATES = ["작업전", "진행중", "완료", "중지"];                                  // PC 와 주고받는 과업 상태
  const STAGES = ["조사전", "조사중", "추가조사", "보고서작성", "완료"], VIEW = [...STAGES, "중지"], ORDER = ["조사중", "추가조사", "보고서작성", "조사전", "중지", "완료"];      // 어플 화면의 단계
  const T_KEYS = ["name", "kind", "client", "start", "end"], B_KEYS = ["name", "addr", "use", "year", "struct", "b1", "f", "area", "found", "target"];
  const str = (v) => (v == null ? "" : String(v));
  const ms = (iso) => { const t = Date.parse(iso || ""); return isNaN(t) ? 0 : t; };
  const mark = (o) => { let h1 = 0xdeadbeef, h2 = 0x41c6ce57; const s = JSON.stringify(o); for (let i = 0; i < s.length; i++) { const c = s.charCodeAt(i); h1 = Math.imul(h1 ^ c, 2654435761); h2 = Math.imul(h2 ^ c, 1597334677); } return (h1 >>> 0).toString(36) + (h2 >>> 0).toString(36); };

  // ------------------------------------------------------------------ 진행률 · 상태 (PC bdoi_store.py 의 project_summary · task_state 와 같은 규칙)
  const actsOf = (D, bid) => Object.values(D.acts || {}).filter((a) => a.parent === bid).map((a) => a.data || {});
  const progsOf = (D, bid) => Object.values(D.progs || {}).filter((a) => a.parent === bid).map((a) => a.data || {});
  function nRec(D, b) { return Math.max((b.sum && b.sum.nRec) || 0, ...actsOf(D, b.id).map((a) => +a.n || 0)); }
  // PC 에서 넣은 진행 + 검측 기록 → 작업전 · 진행중 · 완료
  function worked(D, b) {
    const R = progsOf(D, b.id);
    if (R.some((r) => r.status && r.status !== "작업전" && r.status !== "해당없음")) {
      const on = R.filter((r) => r.status !== "해당없음"), cats = new Set(R.map((r) => r.cat));
      return ["외관조사", "하중조사", "재료시험"].every((c) => cats.has(c)) && on.every((r) => r.status === "완료") ? "완료" : "진행중";
    }
    return nRec(D, b) ? "진행중" : "작업전";
  }
  // 건물 단계: 고른 것이 먼저, 없으면 조사 기록이 들어온 때 저절로 조사중
  function bStage(D, b) {
    if (b.done) return "완료";
    if (STAGES.includes(b.stage) && b.stage !== "조사전") return b.stage;
    const w = worked(D, b); return w === "완료" ? "완료" : w === "진행중" ? "조사중" : "조사전";
  }
  // 단계 고르기 → 실제로 된 단계 (조사 기록이 있으면 조사전으로는 못 돌아가고 조사중)
  function setStage(D, p, b, st) {
    b.done = st === "완료"; b.stage = st === "완료" || st === "조사전" ? "" : st;
    if (st === "조사전" && bStage(D, b) !== "조사전") b.stage = "조사중";
    p.state = ""; return bStage(D, b);
  }
  // 과업 단계 = 건물이 모두 같으면 그것, 조사가 남은 건물이 있으면 조사중, 아니면 가장 덜 된 건물의 단계
  function stageOf(D, p) {
    if (p.state === "중지" || p.state === "완료") return p.state;
    const L = p.buildings.map((b) => STAGES.indexOf(bStage(D, b))), lo = L.length ? Math.min(...L) : 0, st = STAGES[lo === 0 && Math.max(0, ...L) > 0 ? 1 : lo];
    return p.state === "진행중" && st === "조사전" ? "조사중" : st;
  }
  // 다른 기기 · PC 에서 한 마지막 작업 {who, at, text}
  function remoteLast(D, b) {
    let best = null;
    for (const a of actsOf(D, b.id)) if (a.last && a.last.at && (!best || a.last.at > best.at)) best = a.last;
    for (const r of progsOf(D, b.id)) { const at = str(r.updated).replace(" ", "T"); if (at && r.status !== "작업전" && (!best || at > best.at)) best = { who: r.worker, at, text: `${r.cat} ${r.status}` }; }
    return best;
  }
  const remoteWho = (D, b) => [...actsOf(D, b.id).flatMap((a) => a.who || []), ...progsOf(D, b.id).filter((r) => r.status !== "작업전").map((r) => r.worker)];

  // ------------------------------------------------------------------ 내 목록 → 보낼 줄
  function taskData(p) { const d = {}; for (const k of T_KEYS) d[k] = str(p[k]).slice(0, 300); d.members = (p.members || []).slice(0, 100).map(str); d.state = p.state || ""; d.created = str(p.created); if (p.pre) d.pre = 1; return d; }
  function bldData(b) { const d = {}; for (const k of B_KEYS) d[k] = str(b[k]).slice(0, 300); d.owners = (b.owners || []).slice(0, 100).map(str); d.done = !!b.done; if (b.stage) d.stage = str(b.stage); d.sort = +b.sort || 0; return d; }
  function actData(s) { const g = s.log && s.log[0]; return { n: s.nRec || 0, ph: s.nPhoto || 0, cr: s.nCrack || 0, sh: s.nSheet || 0, who: [...new Set((s.log || []).map((x) => x.who))].slice(0, 20), last: g ? { who: g.who, at: g.at, text: g.text } : null }; }
  function exportItems(D, dev) {
    const M = new Map();
    for (const p of D.projects) {
      if (p.nosync) continue;
      M.set(p.id, { id: p.id, kind: "task", parent: "", data: taskData(p) });
      p.buildings.forEach((b, i) => { if (b.sort == null) b.sort = i ? Math.max(i, (+p.buildings[i - 1].sort || 0) + 1) : 0; });
      for (const b of p.buildings) {
        if (b.nosync) continue;
        M.set(b.id, { id: b.id, kind: "bld", parent: p.id, data: bldData(b) });
        if (dev && b.sum && b.sum.nRec) { const id = `a:${b.id}:${dev.slice(0, 16)}`; M.set(id, { id, kind: "act", parent: b.id, data: actData(b.sum) }); }
      }
    }
    return M;
  }
  // 고친 때 기억 (저장할 때마다 부름) — 처음 보는 줄은 과업의 마지막 수정 때
  function note(D, dev) {
    const ed = D.ed || (D.ed = {}), M = exportItems(D, dev), now = Date.now();
    for (const p of D.projects) for (const x of [p, ...p.buildings]) if (!ed[x.id] && M.has(x.id)) ed[x.id] = [mark([M.get(x.id).parent, M.get(x.id).data]), Math.min(now, ms((p.lastEdit && p.lastEdit.at) || p.created) || 1)];
    for (const it of M.values()) { const h = mark([it.parent, it.data]); if (!ed[it.id] || ed[it.id][0] !== h) ed[it.id] = [h, now]; it.h = h; it.at = ed[it.id][1]; }
    for (const id of Object.keys(ed)) if (!M.has(id)) delete ed[id];
    return M;
  }
  function dirty(D, st, M) {
    const out = [];
    for (const it of M.values()) { const s = st.items[it.id]; if (!s || s[1] !== it.h) out.push({ id: it.id, kind: it.kind, parent: it.parent, data: it.data, at: it.at, deleted: false, base: s ? s[0] : null, h: it.h }); }
    // 보낸 적 있는데 지금 없는 과업 · 건물 = 여기서 지운 것
    for (const [id, s] of Object.entries(st.items)) if (s[1] && s[2] && !M.has(id)) out.push({ id, kind: s[2], parent: "", data: {}, at: Date.now(), deleted: true, base: s[0], h: "" });
    return out;
  }

  // ------------------------------------------------------------------ 받은 줄 → 내 목록. 바뀐 것이 있으면 true
  const RANK = { task: 0, bld: 1, act: 2, prog: 3 };
  function findB(D, id) { for (const p of D.projects) { const b = p.buildings.find((x) => x.id === id); if (b) return [p, b]; } return [null, null]; }
  function apply(D, st, items, dev, blank) {
    D.acts = D.acts || {}; D.progs = D.progs || {}; D.hidden = D.hidden || {};
    const M = note(D, dev), K = (it) => (it.kind === "task" || it.kind === "bld" ? it.kind : "");
    let ch = false;
    const seen = (it, h) => { st.items[it.id] = [it.rev, h, K(it)]; };
    const live = items.filter((x) => !x.deleted).sort((a, b) => RANK[a.kind] - RANK[b.kind]), dead = items.filter((x) => x.deleted).sort((a, b) => RANK[b.kind] - RANK[a.kind]);
    for (const it of [...live, ...dead]) {
      if (it.kind === "act" || it.kind === "prog") {
        if (it.kind === "act" && dev && it.id === `a:${it.parent}:${dev.slice(0, 16)}`) { if (!M.has(it.id)) seen(it, ""); else if (!st.items[it.id]) seen(it, ""); continue; }   // 내가 보낸 요약
        const box = it.kind === "act" ? D.acts : D.progs;
        if (it.deleted) { if (box[it.id]) { delete box[it.id]; ch = true; } } else { box[it.id] = { parent: it.parent, data: it.data || {} }; ch = true; }
        continue;
      }
      const mine = M.get(it.id), s = st.items[it.id];
      if (mine && (!s || s[1] !== mine.h) && mine.at > it.at) { seen(it, (s && s[1]) || "x"); continue; }          // 내가 더 나중에 고침 → 다음에 보냄
      const d = it.data || {};
      if (it.kind === "task") {
        let p = D.projects.find((x) => x.id === it.id);
        if (it.deleted) {
          seen(it, "");
          if (!p) continue;
          if (p.buildings.some((b) => b.hasSurvey)) p.nosync = true; else D.projects = D.projects.filter((x) => x !== p);
          ch = true; continue;
        }
        if (D.hidden[it.id]) { seen(it, ""); continue; }
        if (!p) p = unstash(D, it.id);
        if (!p) { p = { id: it.id, members: [], done: false, created: d.created || "", buildings: [], lastEdit: null }; D.projects.unshift(p); }
        delete p.nosync;
        for (const k of T_KEYS) p[k] = str(d[k]);
        p.members = Array.isArray(d.members) ? d.members.map(str) : []; p.state = STATES.includes(d.state) ? d.state : ""; if (d.pre) p.pre = 1; else delete p.pre;
        seen(it, mark(["", taskData(p)])); ch = true;
      } else if (it.kind === "bld") {
        let [p0, b] = findB(D, it.id);
        if (it.deleted) {
          seen(it, "");
          if (!b) continue;
          if (b.hasSurvey) b.nosync = true; else p0.buildings = p0.buildings.filter((x) => x !== b);
          ch = true; continue;
        }
        const p = D.projects.find((x) => x.id === it.parent);
        if (!p) { seen(it, ""); continue; }
        if (!b) { b = Object.assign(blank(""), { id: it.id }); p.buildings.push(b); }
        else if (p0 !== p) { p0.buildings = p0.buildings.filter((x) => x !== b); p.buildings.push(b); }
        delete b.nosync;
        for (const k of B_KEYS) b[k] = str(d[k]);
        b.owners = Array.isArray(d.owners) ? d.owners.map(str) : []; b.done = !!d.done; b.stage = STAGES.includes(d.stage) ? d.stage : ""; b.sort = +d.sort || 0;
        p.buildings.sort((x, y) => (+x.sort || 0) - (+y.sort || 0));
        seen(it, mark([p.id, bldData(b)])); ch = true;
      }
    }
    note(D, dev);
    return ch;
  }

  // ------------------------------------------------------------------ 회사(과업함)가 바뀜
  // 숨긴 과업 중 하나를 꺼냄 (회사 이름만 바뀌어 같은 과업이 새 과업함으로 온 경우 — 이 기기의 조사를 잇기)
  function unstash(D, id) {
    for (const [sp, x] of Object.entries(D.stash || {})) {
      const p = x.projects.find((q) => q.id === id); if (!p) continue;
      x.projects = x.projects.filter((q) => q !== p);
      const st = (D.share || {})[sp]; if (st) for (const k of [p.id, ...p.buildings.map((b) => b.id)]) if (st.items[k]) st.items[k][1] = "";
      D.projects.unshift(p); return p;
    }
    return null;
  }
  const inStash = (D, id) => Object.values(D.stash || {}).some((x) => x.projects.some((p) => p.id === id));
  // 과업함을 to 로 바꿈 → 숨긴 과업 수.  나만 보던 과업 · 아직 보낸 적 없는 과업은 새 과업함으로 가져가고, 예전 회사(다른 계정) 과업은 숨김
  function moveTo(D, acct, to) {
    const from = D.space || (D.share && D.share[acct] ? acct : Object.keys(D.share || {})[0]) || acct;
    D.space = to; if (from === to) return 0;
    D.share = D.share || {}; D.stash = D.stash || {};
    let n = 0;
    if (from === acct) delete D.share[from];
    else {
      const st = D.share[from] || { items: {} }, old = D.projects.filter((p) => st.items[p.id]);
      n = old.length;
      D.stash[from] = { projects: old, acts: D.acts || {}, progs: D.progs || {}, hidden: D.hidden || {} };
      D.projects = D.projects.filter((p) => !st.items[p.id]); D.acts = {}; D.progs = {}; D.hidden = {};
    }
    const back = D.stash[to];
    if (back) { D.projects.push(...back.projects.filter((p) => !D.projects.some((q) => q.id === p.id))); Object.assign(D.acts = D.acts || {}, back.acts); Object.assign(D.progs = D.progs || {}, back.progs); D.hidden = Object.assign({}, back.hidden, D.hidden); delete D.stash[to]; }
    return n;
  }

  // ------------------------------------------------------------------ 이 기기에서만 지우기 · 다시 받기
  function hide(D, p) {
    (D.hidden = D.hidden || {})[p.id] = 1;
    const ids = [p.id, ...p.buildings.map((b) => b.id)];
    for (const st of Object.values(D.share || {})) for (const id of ids) if (st.items[id]) st.items[id][1] = "";
  }
  const nHidden = (D) => Object.keys(D.hidden || {}).length;
  function unhide(D) { D.hidden = {}; for (const st of Object.values(D.share || {})) st.rev = 0; }

  // ------------------------------------------------------------------ 맞추기 (rpc = (since, items, 과업함) → 서버 결과). ok() 가 false 면 받은 것을 버리고 다음에 다시
  async function sync(D, acct, dev, rpc, blank, ok = () => true) {
    let away = 0;
    for (let k = 0; k < 3; k++) {
      const r = await sync1(D, acct, dev, rpc, blank, ok);
      if (!r.moved) return Object.assign(r, { ch: r.ch || k > 0, away });
      away += moveTo(D, acct, r.moved);
    }
    return { ch: true, done: false, away };
  }
  async function sync1(D, acct, dev, rpc, blank, ok) {
    D.share = D.share || {};
    const sp = D.space || (D.share[acct] ? acct : Object.keys(D.share)[0]) || "";
    const legacy = !Object.keys(D.share).length;
    const st = D.share[sp] || { rev: 0, first: true, items: {} };
    let ch = false, moved = "";
    const pull = async (send) => {
      const got = []; let more = true, batch = send, rev = st.rev;
      while (more) {                                 // 다 받은 뒤 한 번에 반영 (건물이 과업보다 먼저 올 수 있음)
        const r = await rpc(rev, batch.map(({ h, ...x }) => x), sp);
        if (r && r.error) throw new Error(r.error);
        if (!r || !Array.isArray(r.items)) throw new Error("서버의 응답을 읽을 수 없습니다");
        if (!ok()) return false;
        const now = r.space || acct;                 // 03_work_share.sql 이 v2.101 것이면 space 가 없음 = 나만
        D.org = r.org || ""; D.wait = !!r.wait;
        if (now !== sp) { moved = now; return false; }
        for (const x of batch) if (r.ok && r.ok[x.id]) st.items[x.id] = [r.ok[x.id], x.h, x.kind === "act" ? "" : x.kind];
        got.push(...r.items); rev = r.rev; batch = []; more = !!r.more;
      }
      if (apply(D, st, got, dev, blank)) ch = true;
      st.rev = rev; D.space = sp; D.share[sp] = st;
      return true;
    };
    note(D, dev);
    if (st.first) {                                  // 처음: 받기부터 (다른 기기에서 받은 과업을 두 번 만들지 않게)
      const mine = new Set(D.projects.map((p) => p.id));
      if (!(await pull([]))) return { ch, moved, done: false };
      if (legacy) for (const p of D.projects) if (mine.has(p.id) && !st.items[p.id]) p.pre = 1;      // 공유 전부터 있던 과업 → PC 가 이름이 같은 과업과 하나로 합침
      delete st.first;
    }
    const out = dirty(D, st, note(D, dev));
    for (let i = 0; i < Math.max(1, out.length); i += 200) if (!(await pull(out.slice(i, i + 200)))) return { ch, moved, done: false };
    return { ch, done: true };
  }

  return { STAGES, VIEW, ORDER, bStage, setStage, stageOf, nRec, remoteLast, remoteWho, note, apply, sync, taskData, bldData, actData, inStash, hide, unhide, nHidden };
})();
if (typeof window !== "undefined") window.TS = TS;
