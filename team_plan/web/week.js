// StrCAD PC 일정관리 — 주간표 (구글 시트처럼 쓰는 표)
//   한 사람 세 줄, 요일마다 [과업 | 진행업무] 두 칸, 맨 오른쪽 비고.  진행업무 칸은 위 = 프로젝트(점검팀은 공정, data.pj) · 아래 = 내용(data.sub).  칸 하나 = 일정(ev) 하나 (자료 설명은 mobile/js/team.js 맨 위)
//   줄 세우기 layout() · 표 그리기 table() · 고치기 Draft · 글 → 일정 write() · 고르기와 자판 keys() · 붙여넣기 paste() (구글 시트 · 엑셀의 색과 취소선도 읽음)
//   골라 보기로 숨긴 일정은 자리만 남기고(점 하나) 못 고침 → build() 의 hid, 방금 적은 것은 고른 것에 안 맞아도 보임 → fresh
//   여러 날 · 여러 사람 일정의 한 칸만 고치면 그 칸만 떼어 냄 → Draft.piece()
"use strict";

const WEEK = (() => {
  const { T, S, V, h, toast, can, draw, schedule, md, wd } = TU;
  const SITE = ["업무", "현장", "파견", "납품"], BLOCK = ["휴가", "교육", "파견"];                      // SITE 현장 이름과 내용이 따로인 종류 · BLOCK 하루 칸을 통째로 칠하는 종류
  const TYPES = [["업무", ""], ["현장", "b"], ["파견", "p"], ["휴가", "r"], ["교육", "y"]], COLORS = [["", "색 없음"], ["y", "노랑"], ["g", "초록"], ["b", "파랑"], ["p", "보라"], ["r", "분홍"], ["o", "주황"], ["l", "연두"], ["t", "청록"], ["m", "자주"], ["k", "회색"]];
  const monday = (d) => T.addDay(d, -((T.D_(d).getDay() + 6) % 7)), NOTE = 14;                           // 칸 번호: 0 ~ 13 = 요일 × 2 + (0 현장명 · 1 내용), 14 = 비고
  let R = [], sel = null, ed = null, edit = null, clip = null, box = null, drag = null;                 // R 화면의 모든 줄 · sel {r, c, r2, c2} · ed 글 칸 · edit 고치는 중
  let bar = null;
  const undoL = [], redoL = [], fresh = new Set(); let sig = "";                                          // fresh 이 보기에서 적은 일정 · sig 지금 골라 보기

  // ------------------------------------------------------------------ 줄 세우기
  //   팀장 줄은 맡은 팀 가운데 화면에 나오는 첫 팀에 한 번만, 실장부터 위는 맨 위 팀에
  const sections = () => { const L = T.leads(), all = T.teams(), has = all.filter((t) => T.staff(t).length || L.some((p) => (p.teams || []).length === 1 && p.teams[0] === t)), ts = has.length ? has : all.slice(0, 1), at = (p) => { const i = ts.findIndex((t) => (p.teams || []).includes(t)); return i < 0 ? 0 : i; }; return ts.map((t, i) => ({ t, ppl: [...L.filter((p) => at(p) === i), ...T.staff(t)] })); };
  // 하루 일정을 줄에 놓기: 정한 줄이 먼저, 나머지는 오전 = 첫 줄 · 오후 = 셋째 줄 · 그 밖 = 가운데
  function layout(E) {
    const L = [], free = (i) => !L[i], put = (e, i) => { L[i] = e; }, ln = (e) => { const x = S.items.get(e.id); return x && x.data.ln != null ? +x.data.ln : null; };
    for (const e of E) { const i = ln(e); if (i != null && i >= 0 && i < 30 && free(i)) put(e, i); }
    for (const e of E) if (!L.includes(e)) { const w = e.tm === "오전" ? 0 : e.tm === "오후" ? 2 : 1; let i = [w, 1, 2, 0].find(free); if (i == null) { i = 3; while (!free(i)) i++; } put(e, i); }
    return L;
  }
  function build(ws, sec, by, show) {
    const days = Array.from({ length: 7 }, (_, i) => T.addDay(ws, i)), rows = [];
    const N = T.all("ev").filter((x) => x.data.type === "비고" && x.data.d0 === ws && x.team === sec.t).sort((a, b) => (a.data.i || 0) - (b.data.i || 0) || (a.id < b.id ? -1 : 1)), notes = [];
    for (const x of N) { let i = +x.data.i || 0; while (notes[i]) i++; notes[i] = x; }
    sec.ppl.forEach((p, k) => {
      const D = days.map((d) => layout((by.get(d) || []).filter((e) => e.w.some((w) => w[0] === p.id)))), n = Math.max(3, ...D.map((L) => L.length + (L.filter(Boolean).length > 2 ? 1 : 0)), k === sec.ppl.length - 1 ? notes.length - rows.length : 0);
      const full = D.map((L) => L.filter(Boolean).length === 1 && L.find((e) => e && show(e) && !e.cut && BLOCK.includes(e.type) && e.tm === "종일"));
      for (let i = 0; i < n; i++) rows.push({ ws, days, sec, p, ln: i, n, ev: D.map((L) => (L[i] && show(L[i]) ? L[i] : null)), hid: D.map((L) => !!L[i] && !show(L[i])), full, idx: rows.length, note: null });
    });
    rows.forEach((r) => { r.note = notes[r.idx] || null; });
    return rows;
  }
  // 칸에 보이는 글.  [현장명, 내용]
  function text(e) {
    const x = S.items.get(e.id), d = x ? x.data : {};
    if (e.kind !== "ev") return [e.s, e.sub + "\n"];                                                  // 점검 회차: 위 공정, 아래 시간
    if (d.pj && SITE.includes(e.type)) return [e.sv ? e.sv.s : T.coName(d) || (d.s === e.type ? "" : d.s || ""), d.pj + "\n" + (d.sub || "")];      // 위 프로젝트 · 공정, 아래 내용
    if (SITE.includes(e.type)) return [e.sv ? e.sv.s : T.coName(d) || (d.s === e.type ? "" : d.s || ""), d.sub || (d.s && d.s !== e.type ? "" : e.type === "업무" ? "" : e.type)];
    return ["", [d.s || e.type, d.sub].filter(Boolean).join(" ")];
  }
  const cellText = (r, c) => { if (c === NOTE) return r.note ? r.note.data.s : ""; const e = r.ev[c >> 1]; return e ? text(e)[c & 1] : ""; };
  const tone = (e) => { const d = (S.items.get(e.id) || { data: {} }).data; return d.c || (e.ok ? "g" : e.type === "현장" || e.kind === "round" ? "b" : BLOCK.includes(e.type) ? TYPES.find((x) => x[0] === e.type)[1] : ""); };
  const locked = (e) => (e.sup ? "다른 팀 일정은 볼 수만 있습니다" : e.kind === "round" ? "점검 일정은 [자세히]나 정기점검에서 바꿉니다" : e.kind !== "ev" ? "여기서는 볼 수만 있습니다" : "");

  const shut = (r, k) => (r.hid[k] ? "골라 보기로 숨긴 일정이 있는 칸입니다" : r.ev[k] ? locked(r.ev[k]) : "");

  // ------------------------------------------------------------------ 주말 칸.  평소에는 좁고, 일정이 있거나 눌러서 적을 때만 넓음
  //   화면에 있는 모든 표(주마다 · 팀마다)에 같이 걸어서 세로줄이 늘 맞음.  너비는 plan_pc.css 의 .n5(토) · .n6(일)
  const full_ = new Set(), wide = new Set(); let span = "", moved = 0;                                   // full_ 주말 일정이 있는 요일(5 토 · 6 일) · wide 비었지만 눌러서 연 요일 · moved 너비가 바뀐 때
  const long = (e) => { const d = (S.items.get(e.id) || { data: {} }).data; return BLOCK.includes(e.type) && T.diff(d.d1 || d.d0, d.d0) > 1; };      // 주말을 지나가기만 하는 긴 휴가 · 파견은 색만
  function widths() { const was = box.className; for (const i of [5, 6]) box.classList.toggle("n" + i, !full_.has(i) && !wide.has(i)); if (was !== box.className) { moved = Date.now(); if (box.isConnected) { mark(); if (edit) grow(); } } }
  const widen = (c) => { const i = c >> 1; if (c < NOTE && i > 4 && !full_.has(i) && !wide.has(i)) { wide.add(i); widths(); } };
  function tidy() { if (edit || !wide.size || !box) return; const a = sel && area(); for (const i of [...wide]) if (!a || a.c2 < i * 2 || a.c > i * 2 + 1) wide.delete(i); widths(); }

  // ------------------------------------------------------------------ 표
  //   top = 그 주의 첫 팀. 둘째 팀부터는 날짜 줄 없이 바로 이어짐 (팀장이 1 · 2팀을 같이 볼 때)
  const mark_ = (d) => (d.b ? " b" : "") + (d.cl ? " cl" : ""), star = (d) => (d.star ? h("i", { class: "st", title: "별표" }, "★ ") : "");
  function table(rows, common, T0, top) {
    const { ws, days, sec } = rows[0], base = R.length; R.push(...rows);
    const hol = days.map((d) => T.holiday(d)), m = (d) => +d.slice(5, 7);
    const head = [h("tr", {}, h("th", { class: "mon", colspan: 2, rowspan: 2 }, `${m(ws)}월`), days.map((d, i) => h("th", { colspan: 2, "data-w": i > 4 ? i : null, title: i > 4 ? "누르면 넓어집니다" : null, class: (i > 4 || hol[i] ? "red" : "") + (d === T0 ? " now" : "") }, "월화수목금토일"[i])), h("th", { class: "bi", rowspan: 2 }, "비고")),
      h("tr", {}, days.map((d, i) => h("th", { colspan: 2, "data-w": i > 4 ? i : null, title: hol[i] || null, class: (i > 4 || hol[i] ? "red" : "") + (d === T0 ? " now" : "") }, String(+d.slice(8)))))];
    const cm = common.some((L) => L.length) ? h("tr", { class: "cm" }, h("th", { colspan: 2 }, "마감 · 회의"), common.map((L, k) => h("td", { colspan: 2, class: k > 4 ? "e" + k : null }, L.map((e) => h("button", { class: "due" + (e.due ? (e.left < 0 ? " late" : "") : " meet"), title: [e.s, e.sub].join(" · "), onclick: X.openEv(e) }, h("b", {}, e.due ? X.dueName(e, e.left < 0) : e.type), " " + (e.due || e.s !== e.type ? e.s : ""))))), h("td", { class: "bi" })) : "";
    const body = rows.map((r, i) => h("tr", { class: (r.ln === 0 ? "p0" : "") + (r.p.id === S.me.id ? " me" : "") }, i ? "" : h("th", { class: "tm" + (S.me.lead ? " tc" + (sec.t % 2 ? 1 : 2) : ""), rowspan: rows.length }, h("span", {}, T.nameOf(sec.t))), r.ln ? "" : h("th", { class: "pn", rowspan: r.n }, r.p.name),
      days.flatMap((d, k) => {
        const e = r.ev[k], f = r.full[k], c = e && tone(e) || (f ? tone(f) : ""), t = e ? text(e) : ["", ""], x = e && (S.items.get(e.id) || {}).data || {}, pj = e && (e.kind !== "ev" || (x.pj && SITE.includes(e.type))) ? t[1].slice(0, t[1].indexOf("\n")) : "", sr = star(x), hd = !e && !r.hid[k] && hol[k] && r.ln === 1 && !r.full[k] ? hol[k] : "", time = e && e.type !== "업무" && !["종일", "기한"].includes(e.tm) ? e.tm : "", a = { "data-r": base + i, class: [c ? "k-" + c : hol[k] ? "k-h" : "", e && e.cut ? "cut" : "", mark_(x), e && locked(e) ? "ro" : "", d === T0 ? "now" : "", r.hid[k] ? "hz" : "", k > 4 ? "e" + k : ""].join(" "), title: r.hid[k] ? "숨긴 일정" : e && k > 4 ? t.filter(Boolean).join(" · ") : null };
        return [h("td", { ...a, class: a.class + " s", "data-c": k * 2 }, t[1] ? "" : sr, t[0]), h("td", { ...a, class: a.class + " w", "data-c": k * 2 + 1 }, t[1] ? sr : "", pj ? h("b", { class: "pj" }, pj) : "", time ? h("i", {}, time + " ") : "", pj ? t[1].slice(pj.length + 1) : t[1], hd ? h("em", {}, hd) : "")];
      }), h("td", { class: "bi nt-" + (r.note ? r.note.data.c || "n" : "n") + (r.note && r.note.data.x ? " cut" : "") + (r.note ? mark_(r.note.data) : ""), "data-r": base + i, "data-c": NOTE }, r.note ? star(r.note.data) : "", r.note ? r.note.data.s : "")));
    return h("table", { class: "wt_", "data-ws": ws }, h("colgroup", {}, h("col", { class: "w-t" }), h("col", { class: "w-p" }), days.flatMap((d, i) => [h("col", { class: "w-s d" + i }), h("col", { class: "w-w d" + i })]), h("col", { class: "w-b" })), top ? h("thead", {}, head) : "", h("tbody", {}, cm, body));
  }

  // ------------------------------------------------------------------ 고치기.  한 번에 여러 칸을 고치고 한 번에 되돌림
  class Draft {
    constructor() { this.M = new Map(); this.kids = {}; this.at_ = {}; this.no = new Set(); }
    get(id) { return this.M.has(id) ? this.M.get(id) : S.items.get(id) || null; }
    set(id, x) { this.M.set(id, x && { id, kind: "ev", team: x.team, job: "", data: x.data }); }
    // 그 사람 그 날만 담은 일정으로 떼어 냄 → id
    piece(id, p, day) {
      const id0 = (this.kids[id] || [id]).find((k) => { const x = this.get(k); return x && x.data.w.some((w) => w[0] === p) && x.data.d0 <= day && (x.data.d1 || x.data.d0) >= day; }); if (!id0) return null;
      const x = this.get(id0), d = x.data, a = d.d0, b = d.d1 || d.d0, me = d.w.filter((w) => w[0] === p), rest = d.w.filter((w) => w[0] !== p); if (a === b && !rest.length) return id0;
      const span = (d0, d1, w) => ({ team: x.team, data: { ...d, d0, d1: d1 > d0 ? d1 : "", w } }), out = [];
      if (rest.length) out.push(span(a, b, rest)); if (a < day) out.push(span(a, T.addDay(day, -1), me)); if (b > day) out.push(span(T.addDay(day, 1), b, me));
      const mine = T.nid("ev"), ids = [mine]; this.set(mine, span(day, day, me));
      out.forEach((y, i) => { const k = i ? T.nid("ev") : id0; this.set(k, y); ids.push(k); });
      this.kids[id] = [...(this.kids[id] || []).filter((k) => k !== id0), ...ids]; return mine;
    }
    // 줄 r 의 k 번째 날 칸에 놓인 일정 (없으면 null)
    cell(r, k) { const key = r.ws + r.p.id + "|" + r.ln + "|" + k; if (key in this.at_) return this.at_[key]; const e = r.ev[k]; return (this.at_[key] = e ? this.piece(e.id, r.p.id, r.days[k]) : null); }
    make(r, k, data) { const id = T.nid("ev"); this.set(id, { team: S.me.lead ? r.p.team : S.me.team, data: { type: "업무", s: "", sub: "", d0: r.days[k], d1: "", tm: "종일", w: [[r.p.id, r.p.name]], ln: r.ln, ...data } }); this.at_[r.ws + r.p.id + "|" + r.ln + "|" + k] = id; return id; }
    // 칸의 일정 자료를 바꿈.  born = 빈 칸이면 이 자료로 새로 만듦
    change(r, k, fn, born) {
      const no = shut(r, k); if (no) { this.no.add(no); return; }
      let id = this.cell(r, k); if (!id) { if (!born) return; id = this.make(r, k, born); }
      const x = this.get(id), d = { ...x.data }; if (d.ln == null) d.ln = r.ln; fn(d); this.set(id, { team: x.team, data: d });
    }
    note(r, fn) { const key = "n" + r.ws + r.idx + r.sec.t; let id = this.at_[key] || (r.note && r.note.id); if (!id) { id = this.at_[key] = T.nid("ev"); this.set(id, { team: r.sec.t, data: { type: "비고", d0: r.ws, i: r.idx, s: "", c: "r" } }); } const x = this.get(id), d = { ...x.data }; fn(d); this.set(id, { team: x.team, data: d }); }
    done() {
      const L = []; for (const [id, x] of this.M) { const d = x && x.data, was = S.items.get(id), gone = !x || (!d.s && !d.sub && !d.pj && (d.type === "업무" || d.type === "비고")); if (gone && !was) continue; if (!gone && was && JSON.stringify(was.data) === JSON.stringify(d)) continue; L.push({ id, was: was ? { id, kind: "ev", team: was.team, job: "", data: was.data } : null, now: gone ? null : x }); }
      if (this.no.size) toast([...this.no][0]); if (L.length) { L.forEach((x) => fresh.add(x.id)); undoL.push(L); if (undoL.length > 100) undoL.shift(); redoL.length = 0; apply(L, "now"); } else draw(); return L.length;
    }
  }
  function apply(L, k) { V.hold = true; try { const P = L.map((x) => x[k]).filter(Boolean); if (P.length) T.put(P); for (const x of L) if (!x[k]) T.del(x.id); } finally { V.hold = false; } draw(); }
  function step(from, to, k) { if (!can()) return; const L = from.pop(); if (!L) return toast(k === "was" ? "되돌릴 것이 없습니다" : "다시 할 것이 없습니다"); to.push(L); apply(L, k); }
  const undo = () => step(undoL, redoL, "was"), redo = () => step(redoL, undoL, "now");

  // 칸에 적은 글을 일정으로.  휴가 · 파견 · 완료는 글을 보고 알아챔
  const OFF = /^(오전|오후)?\s*(연차|휴가|월차|병가|반차|반반차|경조사|대체휴무)\s*(\(.*\)|휴가)?$/;
  let chosen = null;                                                                          // 목록에서 고른 과업 {t 글, id}
  function write(d, col, t) {
    t = t.replace(/\s*\n\s*/g, "\n"); const cut = col ? t.indexOf("\n") : -1, top = cut > 0 ? t.slice(0, cut).trim() : "", low = top ? t.slice(cut + 1).trim() : ""; t = t.trim();      // 두 줄이면 첫 줄 = 프로젝트 · 공정
    if (!col) { if (!SITE.includes(d.type)) { if (!t) return; if (d.type !== "휴가") d.sub = d.s === d.type ? "" : d.s; d.type = "업무"; } if (t !== d.s) { d.s = t; d.pid = d.bid = ""; } link(d, chosen && chosen.t === t ? chosen.id : T.coOf(d) && [d.s, T.coName(d)].includes(t) ? d.co : T.coFind(t)); return; }
    if (OFF.test(t)) { d.type = "휴가"; d.s = t; d.sub = ""; delete d.pj; link(d); if (/반차/.test(t)) d.tm = /오후/.test(t) ? "오후" : "오전"; return; }
    if (d.type === "휴가" || (!SITE.includes(d.type) && !t)) { d.type = "업무"; d.s = ""; d.tm = "종일"; }
    if (SITE.includes(d.type)) { d.sub = top ? low : t; if (top) d.pj = top; else delete d.pj; if (d.type === "업무" && /파견$/.test(t)) d.type = "파견"; else if (d.type === "파견" && !/파견/.test(t)) d.type = "업무"; } else { d.s = t; d.sub = ""; }
    if (/\(완료\)$/.test(t)) d.ok = 1;
  }
  const link = (d, id) => { if (id) d.co = id; else delete d.co; };                             // 전체일정표의 과업과 잇기
  const put = (D, r, c, t) => { if (c === NOTE) return D.note(r, (d) => { d.s = t.trim(); }); if (t.trim() || r.ev[c >> 1] || D.cell(r, c >> 1)) D.change(r, c >> 1, (d) => write(d, c & 1, t), {}); };

  // ------------------------------------------------------------------ 고르기
  const area = () => { const a = { r: Math.min(sel.r, sel.r2), c: Math.min(sel.c, sel.c2), r2: Math.max(sel.r, sel.r2), c2: Math.max(sel.c, sel.c2) }; return a; };
  const cellsIn = (a) => { const o = []; for (let r = a.r; r <= a.r2; r++) for (let c = a.c; c <= a.c2; c++) o.push([R[r], c]); return o; };
  const td = (r, c) => box && box.querySelector(`td[data-r="${r}"][data-c="${c}"]`);
  function mark() {
    if (!box) return; box.querySelectorAll(".sel").forEach((e) => e.classList.remove("sel")); const fr = box.querySelector(".fr"); fr.hidden = !sel; paintBar(); if (!sel) return;
    const a = area(), n = (a.r2 - a.r + 1) * (a.c2 - a.c + 1); if (n > 1) for (const e of box.querySelectorAll("td[data-r]")) if (+e.dataset.r >= a.r && +e.dataset.r <= a.r2 && +e.dataset.c >= a.c && +e.dataset.c <= a.c2) e.classList.add("sel");
    const p = td(a.r, a.c), q = td(a.r2, a.c2), o = td(sel.r, sel.c); if (!p || !q || !o) { sel = null; fr.hidden = true; return; } const B = box.getBoundingClientRect(), P = p.getBoundingClientRect(), Q = q.getBoundingClientRect(), O = o.getBoundingClientRect();
    Object.assign(fr.style, { left: P.left - B.left + "px", top: P.top - B.top + "px", width: Q.right - P.left + "px", height: Q.bottom - P.top + "px" });
    Object.assign(ed.style, { left: O.left - B.left + "px", top: O.top - B.top + "px", width: O.width + "px", minHeight: O.height + "px", height: O.height + "px" });
  }
  function pick(r, c, more) { if (edit) commit(); if (!R[r]) return; c = Math.max(0, Math.min(NOTE, c)); sel = more && sel ? { ...sel, r2: r, c2: c } : { r, c, r2: r, c2: c }; mark(); ed.focus({ preventScroll: true }); const e = td(r, c); if (e) e.scrollIntoView({ block: "nearest", inline: "nearest" }); }
  const move = (dr, dc, more) => { if (!sel) return; const r = more ? sel.r2 : sel.r, c = more ? sel.c2 : sel.c; pick(Math.max(0, Math.min(R.length - 1, r + dr)), c + dc, more); tidy(); };

  // ------------------------------------------------------------------ 칸에 글 쓰기.  ed 는 늘 고른 칸 위에 있어서 한글 첫 글자부터 바로 들어감
  function begin(keep) { if (edit) return true; if (!sel) return false; const r = R[sel.r], no = sel.c < NOTE && shut(r, sel.c >> 1); if (no || !can()) { if (no) toast(no); ed.value = ""; return false; } widen(sel.c); edit = { r: sel.r, c: sel.c, i: -1 }; V.hold = true; box.classList.add("ing"); if (keep) { ed.value = cellText(r, sel.c); ed.setSelectionRange(ed.value.length, ed.value.length); } grow(); hint(); return true; }
  function grow() { ed.style.height = "0px"; const o = td(edit.r, edit.c); ed.style.width = Math.max(o.offsetWidth, (edit.c & 1) || edit.c === NOTE ? 170 : 110) + "px"; ed.style.height = Math.max(o.offsetHeight, ed.scrollHeight) + "px"; }
  function stop() { edit = null; V.hold = false; ed.value = ""; box.classList.remove("ing"); hint(); }
  function commit(all) { if (!edit) return; const { r, c } = edit, t = ed.value, a = all && sel ? cellsIn(area()) : [[R[r], c]]; stop(); if (!all && t === cellText(R[r], c)) return draw(); const D = new Draft(); for (const [row, k] of a) if (!all || (k & 1) === (c & 1)) put(D, row, k, t); D.done(); }
  function cancel() { stop(); draw(); }
  // 과업 칸의 목록: 전체일정표의 과업(번호 · 이름 · 발주처 · PM 으로 찾음) 다음에 전에 쓴 이름(많이 쓴 것부터).  진행업무 칸의 목록은 tops()
  function names() {
    const L = T.coList().map((x) => ({ id: x.id, t: T.coS(x.data), no: x.data.no, more: [x.data.s !== T.coS(x.data) ? x.data.s : "", x.data.pm].filter(Boolean).join(" · ") })), had = new Set(L.map((x) => T.nosp(x.t))), M = new Map(), from = T.addDay(T.today(), -120);
    for (const x of T.all("ev")) { const d = x.data; if (d.s && d.s !== d.type && !T.coOf(d) && SITE.includes(d.type) && (d.d0 || "9") > from) M.set(d.s, (M.get(d.s) || 0) + 1); } for (const j of T.jobs(T.teams())) if (!M.has(j.data.s)) M.set(j.data.s, 0);
    return [...L, ...[...M].filter(([t]) => !had.has(T.nosp(t))).sort((a, b) => b[1] - a[1]).map(([t]) => ({ id: "", t, no: "", more: "" }))];
  }
  // 진행업무 칸의 첫 줄 목록: 점검팀은 그 용역의 공정(회차), 그 밖은 같은 과업에 전에 적은 프로젝트.  고르면 위 줄에 들어가고 아래 줄에 내용을 이어 적음
  const TOP = () => (S.me.dept === "I" ? "공정" : "프로젝트");
  function tops() {
    const r = R[edit.r], e = r.ev[edit.c >> 1], d = e && (S.items.get(e.id) || {}).data || {}, name = T.nosp(cellText(r, edit.c - 1)), M = new Map(), from = T.addDay(T.today(), -365), add = (t, n) => { if (t) M.set(t, (M.get(t) || 0) + n); };
    const same = (x) => !!name && ((d.co && x.co === d.co) || T.nosp(T.coName(x) || x.s) === name);
    for (const x of T.all("ev")) if (x.data.pj && (x.data.d0 || "9") > from) add(x.data.pj, same(x.data) ? 1e6 : 1);
    if (S.me.dept === "I") { const J = T.jobs(T.teams()).filter((j) => name && T.nosp(j.data.s) === name); if (J.length) for (const j of J) T.rounds(j.id).filter((x) => !x.data.act).forEach((x, i) => add(T.rName(x.data), 9e5 - i)); else for (const x of T.rounds()) add(x.data.l, 1); }
    const L = [...M].sort((a, b) => b[1] - a[1]), near = L.filter((x) => x[1] >= 1e5); return { near: near.length || name ? near : L, all: L };
  }
  function topList() {
    const v = ed.value, cut = v.indexOf("\n"), one = (cut < 0 ? v : v.slice(0, cut)).trim(), q = T.nosp(one), was = v === cellText(R[edit.r], edit.c); if (cut >= 0 && (was || ed.selectionStart > cut)) return [];
    const { near, all } = tops(), L = (!q || was ? near : all.filter(([t]) => T.nosp(t).includes(q))).slice(0, 40).map(([t]) => ({ id: "", t, no: "", more: "" })); if (one && !L.some((x) => T.nosp(x.t) === q)) L.push({ id: "", t: one, no: TOP() + "로", more: "위 줄에 두고 아래 줄에 내용 적기", own: 1 }); return L;
  }
  function takeTop(x) { const v = ed.value, cut = v.indexOf("\n"), low = cut >= 0 ? v.slice(cut + 1) : !x.own && v === cellText(R[edit.r], edit.c) ? v : ""; ed.value = x.t + "\n" + low; ed.setSelectionRange(ed.value.length, ed.value.length); edit.i = -1; grow(); hint(); }

  let list = [];                                                                               // 지금 펼친 목록
  function hint() {
    const b = box.querySelector(".hn"); b.hidden = true; list = []; if (!edit || edit.c === NOTE || (!(edit.c & 1) && ed.value.includes("\n"))) return; const q = T.nosp(ed.value), was = T.nosp(cellText(R[edit.r], edit.c));
    list = edit.c & 1 ? topList() : names().filter((x) => !q || q === was || T.nosp(x.no + x.t + x.more).includes(q)).slice(0, 60); if (!list.length) return; edit.i = Math.min(edit.i, list.length - 1);
    b.replaceChildren(...list.map((x, i) => h("button", { class: i === edit.i ? "on" : "", role: "option", "aria-selected": String(i === edit.i), onmousedown: (e) => { e.preventDefault(); take(i); } }, x.no ? h("i", {}, x.no) : "", h("b", {}, x.t), x.more ? h("small", {}, x.more) : ""))); b.hidden = false; b.style.left = ed.style.left; const e = ed.getBoundingClientRect(), w = box.getBoundingClientRect(), up = Math.min(w.bottom, innerHeight) - e.bottom < b.offsetHeight + 4 && e.top - Math.max(w.top, 90) > b.offsetHeight; b.style.top = (up ? ed.offsetTop - b.offsetHeight - 2 : ed.offsetTop + ed.offsetHeight + 2) + "px";      // 아래에 자리가 없으면 위로
    const on = b.children[edit.i]; b.scrollTop = on ? Math.max(0, on.offsetTop - 120) : 0;
  }
  const step_ = (n) => { edit.i = Math.max(-1, Math.min(list.length - 1, edit.i + n)); hint(); };
  // 고른 과업을 넣고 옆의 진행업무 칸으로
  function take(i, all) { const x = list[i]; if (edit.c & 1) return takeTop(x); ed.value = x.t; chosen = x; commit(all); chosen = null; if (!all) move(0, 1); }

  let after = null, last = 0;                                                               // 한글 조합 중에 누른 Enter · Tab 은 조합이 끝난 뒤에
  function leave(k) { if (k.ctrl) return commit(true); commit(); if (k.key === "Tab") move(0, k.shift ? -1 : 1); else move(k.shift ? -1 : 1, 0); }
  function keys(e) {
    const K = e.key, cc = e.ctrlKey || e.metaKey, go = () => { e.preventDefault(); e.stopPropagation(); };
    if (e.isComposing || e.keyCode === 229) { if (edit && list.length && /^Arrow(Up|Down)$/.test(e.code)) after = { step: e.code === "ArrowDown" ? 1 : -1 }; if (e.code === "Enter" || e.code === "NumpadEnter" || e.code === "Tab") { if (e.code === "Tab") e.preventDefault(); after = { key: e.code === "Tab" ? "Tab" : "Enter", shift: e.shiftKey, ctrl: cc }; } return; }
    if (/^(Enter|Tab|Arrow(Up|Down))$/.test(K) && (after || Date.now() - last < 60)) return go();
    if (edit) {
      if (K === "Escape") { go(); return cancel(); }
      if ((K === "ArrowDown" || K === "ArrowUp") && list.length) { go(); return step_(K === "ArrowDown" ? 1 : -1); }
      if (K === "Enter" && e.altKey) { go(); ed.setRangeText("\n", ed.selectionStart, ed.selectionEnd, "end"); edit.i = -1; grow(); return hint(); }
      if (K === "Enter" || K === "Tab") { go(); if (edit.i >= 0 && list[edit.i]) return take(edit.i, cc); return leave({ key: K, shift: e.shiftKey, ctrl: cc }); }
      return;
    }
    if (!sel) return; const A = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] }[K];
    if (A) { go(); return move(...A, e.shiftKey); }
    if (K === "Tab") { go(); return move(0, e.shiftKey ? -1 : 1); }
    if (K === "Enter" || K === "F2") { go(); return void begin(true); }
    if (K === "Delete" || K === "Backspace") { go(); return clear(); }
    if (K === "Escape") { go(); clip = null; sel = null; return mark(); }
    if (cc && /^[zZㅋ]$/.test(K)) { go(); return e.shiftKey ? redo() : undo(); }
    if (cc && /^[yYㅛ]$/.test(K)) { go(); return redo(); }
    if (cc && /^[bBㅠ]$/.test(K)) { go(); return flip("b"); }
    if (cc && /^[rRㄱ]$/.test(K)) { go(); return stretch(); }
    if (cc && /^[aAㅁ]$/.test(K)) go();
  }
  function clear() { if (!sel || !can()) return; const D = new Draft(); for (const [r, c] of cellsIn(area())) { if (c === NOTE) { if (r.note) D.note(r, (d) => { d.s = ""; }); } else if (r.ev[c >> 1]) { const both = !SITE.includes(r.ev[c >> 1].type) || (area().c <= (c | 1) - 1 && area().c2 >= (c | 1)); D.change(r, c >> 1, (d) => { if (both || r.ev[c >> 1].type !== "업무") { d.type = "업무"; d.s = d.sub = ""; delete d.pj; } else write(d, c & 1, ""); }); } } D.done(); }

  // ------------------------------------------------------------------ 복사 · 붙여넣기
  const cut4 = (r, c) => { const e = c < NOTE ? r.ev[c >> 1] : null, d = e ? (S.items.get(e.id) || {}).data || {} : c === NOTE && r.note ? r.note.data : {}; return { t: cellText(r, c), st: e && e.kind === "ev" ? { type: d.type, c: d.c || "", x: d.x || 0, ok: d.ok || 0, co: d.co || "", tm: d.tm || "종일", b: d.b || 0, star: d.star || 0, cl: d.cl || 0 } : c === NOTE && r.note ? { c: d.c || "", x: d.x || 0, b: d.b || 0, star: d.star || 0, cl: d.cl || 0 } : null, c }; };
  const grab = () => { const a = area(), G = []; for (let r = a.r; r <= a.r2; r++) { G.push([]); for (let c = a.c; c <= a.c2; c++) G[r - a.r].push(cut4(R[r], c)); } return G; };
  const tsv = (G) => G.map((L) => L.map((x) => (/[\n\t"]/.test(x.t) ? '"' + x.t.replace(/"/g, '""') + '"' : x.t)).join("\t")).join("\n");
  function copy(e, cutIt) { if (edit || !sel) return; e.preventDefault(); const G = grab(), t = tsv(G); clip = { G, t }; e.clipboardData.setData("text/plain", t); if (cutIt) clear(); }
  function parse(t) { const G = [[]]; let s = "", q = false; t = t.replace(/\r\n?/g, "\n").replace(/\n$/, ""); for (let i = 0; i < t.length; i++) { const c = t[i]; if (q) { if (c === '"') { if (t[i + 1] === '"') { s += '"'; i++; } else q = false; } else s += c; } else if (c === '"' && !s) q = true; else if (c === "\t" || c === "\n") { G[G.length - 1].push({ t: s }); s = ""; if (c === "\n") G.push([]); } else s += c; } G[G.length - 1].push({ t: s }); return G; }
  // 구글 시트 · 엑셀의 표: 합친 칸은 한 칸으로, 배경색과 취소선도 읽음
  const hue = (css) => { const m = /rgba?\((\d+), (\d+), (\d+)/.exec(css || ""); if (!m) return ""; const [r, g, b] = m.slice(1).map(Number), M = Math.max(r, g, b), n = M - Math.min(r, g, b); if (n < 12) return M > 90 && M < 241 ? "k" : ""; const H = (60 * (M === r ? ((g - b) / n + 6) % 6 : M === g ? (b - r) / n + 2 : (r - g) / n + 4)); return H < 20 || H > 345 ? "r" : H < 40 ? "o" : H < 66 ? "y" : H < 90 ? "l" : H < 165 ? "g" : H < 200 ? "t" : H < 235 ? "b" : H < 300 ? "p" : "m"; };
  function fromHtml(s) {
    const doc = new DOMParser().parseFromString(s, "text/html"), tb = doc.querySelector("table"); if (!tb) return null; const G = [], down = {};
    [...tb.rows].forEach((tr, i) => { G[i] = []; let v = 0; for (const c of tr.cells) { while (down[i + "," + v]) { G[i].push({ t: "" }); v++; } for (const b of c.querySelectorAll("br")) b.replaceWith("\n"); const dec = [c, ...c.querySelectorAll("*")].some((x) => /line-through/.test(x.style.textDecoration + x.style.textDecorationLine) || /^(S|STRIKE|DEL)$/.test(x.tagName)); G[i].push({ t: c.textContent.replace(/\u00a0/g, " ").trim(), b: [c, ...c.querySelectorAll("*")].some((x) => /^(bold|[6-9]00)$/.test(x.style.fontWeight) || /^(B|STRONG)$/.test(x.tagName)), bg: hue(c.style.backgroundColor || (/^#/.test(c.bgColor) ? c.style.backgroundColor = c.bgColor : "")), x: dec }); for (let k = 1; k < c.rowSpan; k++) down[i + k + "," + v] = 1; v++; } });
    return G.length ? G : null;
  }
  function paste(e) {
    if (edit || !sel) return; e.preventDefault(); if (!can()) return; const t = e.clipboardData.getData("text/plain"), ht = e.clipboardData.getData("text/html"); const mineIt = clip && clip.t === t.replace(/\r\n?/g, "\n").replace(/\n$/, ""); fill(mineIt ? clip.G : (ht && fromHtml(ht)) || parse(t));
  }
  // G 를 고른 자리에.  고른 곳이 더 넓으면 되풀이해서 채움
  //   more = 이어 채우기: 처음 칸은 그대로 두고, 완료 · 취소선은 따라가지 않음
  function fill(G, to, more) {
    const a = to || area(), n = G.length, m = Math.max(...G.map((L) => L.length)), H = Math.max(n, a.r2 - a.r + 1), W = Math.max(m, a.c2 - a.c + 1), D = new Draft(); if (!n || !m) return; let lost = 0, side = 0;
    for (let i = 0; i < H; i++) for (let j = 0; j < W; j++) {
      const x = (G[i % n] || [])[j % m], r = R[a.r + i], c = a.c + j; if (!x || (more && i < n && j < m)) continue; if (!r || c > NOTE) { if (x.t) lost++; continue; } if (x.st && c !== NOTE && x.c !== NOTE && (x.c & 1) !== (c & 1)) { side = 1; }
      if (c < NOTE && x.t && T.holiday(r.days[c >> 1]) && T.holiday(r.days[c >> 1]).includes(x.t)) continue;                      // 공휴일 이름은 저절로 나옴
      put(D, r, c, x.t); if (!x.t) continue;
      if (c === NOTE) { D.note(r, (d) => { if (x.st) Object.assign(d, x.st, { type: "비고" }); if (x.x) d.x = 1; if (x.b) d.b = 1; }); continue; }
      D.change(r, c >> 1, (d) => { if (x.st) { const off = !SITE.includes(d.type) && !SITE.includes(x.st.type), { co, ...st } = x.st; if (!(c & 1) && co) d.co = co; Object.assign(d, st, more ? { ok: 0, x: 0 } : {}, { type: off || (SITE.includes(d.type) && SITE.includes(x.st.type)) ? x.st.type : d.type }); } else { if (x.x) d.x = 1; if (x.b) d.b = 1; if (x.bg === "g") d.ok = 1; else if (x.bg && !BLOCK.includes(d.type)) d.c = x.bg; } });
    }
    const k = D.done(); sel = { r: a.r, c: a.c, r2: Math.min(R.length - 1, a.r + H - 1), c2: Math.min(NOTE, a.c + W - 1) }; mark(); if (k) toast(lost ? `표 밖으로 나간 ${lost}칸은 넣지 못했습니다` : side ? "현장명 칸과 업무 칸이 엇갈렸습니다. 아니면 되돌리기를 눌러 주세요" : `${k}건을 넣었습니다`);
  }

  // 이어쓰기: 고른 칸의 과업과 진행업무를 다음 일하는 날에도 (토 · 일 · 공휴일은 건너뜀).  누를 때마다 하루씩 더 이어짐
  function stretch() {
    if (edit) commit(); if (!sel || !can()) return; const a = area(); if (a.c === NOTE) return toast("일정 칸을 골라 주세요"); const k = Math.min(NOTE - 1, a.c2) >> 1, src = []; for (let r = a.r; r <= a.r2; r++) if (R[r].ev[k]) src.push(R[r]);
    if (!src.length) return toast("글이 있는 칸을 골라 주세요"); let ws = src[0].ws, to = k + 1; while (to < 7 && T.rest(src[0].days[to])) to++; if (to > 6) { ws = T.addDay(ws, 7); to = 0; while (to < 7 && T.rest(T.addDay(ws, to))) to++; if (to > 6) return toast("다음 주는 모두 쉬는 날입니다"); }
    const D = new Draft(), key = (r) => [r.ws, r.sec.t, r.p.id, r.ln].join("|"), L = []; for (const r of src) { const no = locked(r.ev[k]); if (no) return toast(no); const q = R.find((x) => key(x) === [ws, r.sec.t, r.p.id, r.ln].join("|")); if (!q) return toast(ws === r.ws ? "이어 쓸 줄이 없습니다" : "다음 주가 화면에 없습니다. 위에서 2주나 4주를 누르면 이어집니다"); if (q.ev[to] || q.hid[to] || q.full[to]) return toast(`${+q.days[to].slice(8)}일 칸에 이미 일정이 있습니다`); L.push([r, q]); }
    for (const [r, q] of L) { const { ok, x, d1, ...d } = S.items.get(r.ev[k].id).data; D.make(q, to, { ...d, d0: q.days[to], d1: "", w: [[q.p.id, q.p.name]], ln: q.ln }); }
    const K = L.map((x) => key(x[1])); D.done(); const at = R.map((r, i) => (K.includes(key(r)) ? i : -1)).filter((i) => i >= 0); sel = { r: at[0], c: to * 2, r2: at[at.length - 1], c2: to * 2 + 1 }; mark(); const e = td(at[0], to * 2); if (e) e.scrollIntoView({ block: "nearest", inline: "nearest" });
  }

  // ------------------------------------------------------------------ 위 단추
  const picked = () => { if (!sel) return []; const seen = new Set(), o = []; for (const [r, c] of cellsIn(area())) { const k = c === NOTE ? "n" : c >> 1, key = r.idx + r.ws + r.sec.t + k; if (seen.has(key)) continue; seen.add(key); o.push([r, k]); } return o; };
  const dataOf = ([r, k]) => { const x = k === "n" ? r.note : r.ev[k] && S.items.get(r.ev[k].id); return x ? x.data : null; };
  function flip(key) { if (!sel || !can()) return; const L = picked().filter(dataOf), on = !L.every((x) => dataOf(x)[key]), D = new Draft(); if (!L.length) return toast("글이 있는 칸을 골라 주세요"); for (const [r, k] of L) { const f = (d) => { if (on) d[key] = 1; else delete d[key]; }; if (k === "n") { if (key !== "ok") D.note(r, f); } else D.change(r, k, f); } D.done(); }
  function color(c) { if (!sel || !can()) return; const L = picked().filter(dataOf), D = new Draft(); if (!L.length) return toast("글이 있는 칸을 골라 주세요"); for (const [r, k] of L) { const f = (d) => { d.c = c; if (!c && k !== "n") delete d.ok; }; if (k === "n") D.note(r, f); else D.change(r, k, f); } D.done(); }
  // 종류 바꾸기.  빈 칸을 골라도 휴가 · 파견 · 교육은 바로 들어감 (하루에 하나)
  function kind(t) {
    if (!sel || !can()) return; const L = picked().filter((x) => x[1] !== "n"), D = new Draft(), had = new Set(L.filter(dataOf).map(([r, k]) => r.p.id + r.days[k])), made = new Set(); let empty = 0;
    for (const [r, k] of L) {
      const key = r.p.id + r.days[k], e = r.ev[k]; if (!e) { if (!BLOCK.includes(t)) { empty++; continue; } if (had.has(key) || made.has(key) || (L.length > 1 && T.rest(r.days[k]))) continue; made.add(key); }
      D.change(r, k, (d) => { if (d.type === t) return; const to = SITE.includes(t), was = SITE.includes(d.type); if (was && !to) { d.s = [d.s, d.pj, d.sub].filter(Boolean).join(" ") || t; d.sub = ""; delete d.pj; d.pid = d.bid = ""; link(d); } else if (!was && to) { d.sub = d.s === d.type ? "" : d.s; d.s = ""; } d.type = t; }, { type: t, s: SITE.includes(t) ? "" : t });
    }
    if (!D.done() && empty) toast("글이 있는 칸을 골라 주세요");
  }
  function detail() { const x = picked().find((y) => y[1] !== "n"); if (!x) return toast("일정 칸을 골라 주세요"); const [r, k] = x, e = r.ev[k]; if (e) X.openEv(e)(); else schedule({ day: r.days[k], w: [[r.p.id, r.p.name]], team: r.p.team || T.teams()[0] }); }
  const btn = (t, fn, a) => h("button", { class: "tb", onmousedown: (e) => e.preventDefault(), onclick: fn, ...a }, t);
  function makeBar() {
    return h("div", { class: "bar", role: "toolbar", "aria-label": "고른 칸" }, btn("되돌리기", undo, { "data-k": "undo", title: "Ctrl+Z" }), btn("다시", redo, { "data-k": "redo", title: "Ctrl+Y" }), h("i", {}), btn("이어쓰기 →", stretch, { title: "고른 칸의 과업과 진행업무를 다음 날에도 (Ctrl+R). 누를 때마다 하루씩" }), h("i", {}), TYPES.map(([t, c]) => btn([h("u", { class: "k-" + (c || "n") }), t], () => kind(t), { "data-k": "t:" + t })), h("i", {}),
      btn([h("u", { class: "k-g" }), "완료"], () => flip("ok"), { "data-k": "ok" }), btn(h("s", {}, "취소선"), () => flip("x"), { "data-k": "x" }), btn(h("b", {}, "굵게"), () => flip("b"), { "data-k": "b", title: "Ctrl+B" }), btn([h("em", { class: "st" }, "★"), "별표"], () => flip("star"), { "data-k": "star" }), btn([h("em", { class: "cld" }), "구름마크"], () => flip("cl"), { "data-k": "cl", title: "칸 둘레에 구름 모양 테두리" }), h("i", {}), COLORS.map(([c, t]) => btn("", () => color(c), { class: "tb dot k-" + (c || "n"), "aria-label": t, title: t })), h("i", {}), btn("지우기", clear, { title: "Delete" }), btn("자세히", detail, { title: "시간 · 여러 날 · 여러 사람" }));
  }
  function paintBar() { if (!bar) return; const L = sel ? picked().map(dataOf).filter(Boolean) : []; for (const b of bar.querySelectorAll("[data-k]")) { const k = b.dataset.k; if (k === "undo") b.disabled = !undoL.length; else if (k === "redo") b.disabled = !redoL.length; else { const on = L.length > 0 && L.every((d) => (k[1] === ":" ? d.type === k.slice(2) : d[k])); b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); } } }

  // ------------------------------------------------------------------ 그리기
  let X = null;
  function view(x, ws, n, F) {                                                              // F = 골라 보기 {key, who(사람) 그 줄을 보일까, team(팀), site 현장을 골랐나, all() 모두 보기}
    X = x; if (edit) stop(); if (sig !== F.key) { sig = F.key; fresh.clear(); sel = null; } const show = (e) => X.seen(e) || fresh.has(e.id), T0 = T.today(), E = T.events(T.teams()), by = new Map(), com = new Map(), end = T.addDay(ws, 7 * n); R = [];
    for (const e of E) if (e.d >= ws && e.d < end) { const M = e.due || !e.w.length ? com : by; if (M === by || show(e)) M.set(e.d, [...(M.get(e.d) || []), e]); }
    const has = new Set(F.site ? [...by.values()].flat().filter(show).flatMap((e) => e.w.map((w) => w[0])) : []), secs = sections().map((s, k) => ({ ...s, k, ppl: s.ppl.filter((p) => F.who(p) && (!F.site || has.has(p.id))) })).filter((s) => F.team(s.t) && s.ppl.length);
    ed = h("textarea", { class: "ed", rows: 1, spellcheck: "false", "aria-label": "고른 칸" }); bar = makeBar();
    if (span !== ws + n) { span = ws + n; wide.clear(); }
    full_.clear(); for (const M of [by, com]) for (const [d, L] of M) { const i = (T.D_(d).getDay() + 6) % 7; if (i > 4 && L.some((e) => show(e) && !long(e) && (M === com || secs.some((s) => s.ppl.some((p) => e.w.some((w) => w[0] === p.id)))))) full_.add(i); }
    const out = []; for (let i = 0; i < n; i++) secs.forEach((sec, k) => { const w = T.addDay(ws, 7 * i), rows = build(w, sec, by, show); const D = rows[0].days.map((d) => (com.get(d) || []).filter((e) => (e.team ? e.team === sec.t : !k))); out.push(table(rows, D, T0, !k)); });
    if (!out.length) out.push(h("div", { class: "emp" }, F.key ? ["고른 것에 맞는 일정이 이 기간에 없습니다. ", h("button", { class: "bt", onclick: F.all }, "모두 보기")] : "팀에 정해진 사람이 없습니다."));
    box = h("div", { class: "wbox" }, out, h("div", { class: "fr", hidden: true }, h("b", { title: "끌어서 채우기" })), ed, h("div", { class: "hn", hidden: true })); wire(); widths();
    queueMicrotask(() => { if (!box.isConnected) return; if (sel && (!R[sel.r] || !R[sel.r2])) sel = null; mark(); const a = document.activeElement; if (sel && (!a || a === document.body) && !document.querySelector(".sh")) ed.focus({ preventScroll: true }); });
    return [bar, box];
  }
  function wire() {
    const at = (e) => { const c = e.target.closest && e.target.closest("td[data-r]"); return c && box.contains(c) ? [+c.dataset.r, +c.dataset.c] : null; };
    box.addEventListener("mousedown", (e) => {
      if (e.button || e.target === ed) return; if (e.target.parentNode.className === "fr") { e.preventDefault(); drag = { raw: area(), fill: area(), x: e.clientX, y: e.clientY }; return; }
      if (e.detail > 1 && Date.now() - moved < 700) { e.preventDefault(); return; }                             // 두 번 누르는 사이에 칸 너비가 바뀐 때
      const p = at(e); if (!p) return; e.preventDefault(); const again = edit; if (again) { commit(); } pick(p[0], p[1], e.shiftKey); widen(p[1]); drag = { sel: 1, x: e.clientX, y: e.clientY };
    });
    box.addEventListener("mouseover", (e) => { if (!drag || !(e.buttons & 1) || Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 4) return; const p = at(e); if (!p) return; if (drag.sel) { sel = { ...sel, r2: p[0], c2: p[1] }; mark(); } else { let a = drag.raw; const side = p[1] > a.c2, down = p[0] > a.r2; if (side && a.c2 < NOTE && !(down && p[1] - a.c2 < p[0] - a.r2)) { a = { ...a, c: a.c & ~1, c2: a.c2 | 1 }; p[1] = Math.min(NOTE - 1, p[1] | 1); } drag.fill = a;      // 옆으로 끌면 과업과 진행업무를 같이
      drag.to = side || down ? { ...a, c2: side && (!down || p[1] - a.c2 >= p[0] - a.r2) ? p[1] : a.c2, r2: down && !(side && p[1] - a.c2 >= p[0] - a.r2) ? p[0] : a.r2 } : null; const t = drag.to || a; sel = { r: t.r, c: t.c, r2: t.r2, c2: t.c2 }; mark(); } });
    box.addEventListener("dblclick", (e) => { if (at(e) || Date.now() - moved < 900) begin(true); });
    box.addEventListener("click", (e) => { const t = e.target.closest("th[data-w]"), i = t && +t.dataset.w; if (!t || full_.has(i)) return; if (edit) commit(); if (wide.has(i)) wide.delete(i); else wide.add(i); widths(); });
    box.addEventListener("contextmenu", (e) => { const p = at(e); if (!p) return; e.preventDefault(); const a = sel && area(); if (!a || p[0] < a.r || p[0] > a.r2 || p[1] < a.c || p[1] > a.c2) pick(...p); });
    ed.addEventListener("keydown", keys); ed.addEventListener("compositionstart", () => { after = null; if (!edit && !begin()) ed.blur(); });
    ed.addEventListener("compositionend", () => { const k = after; after = null; if (k) last = Date.now(); if (k) setTimeout(() => { last = Date.now(); if (edit && k.step) step_(k.step); else if (edit) leave(k); }, 0); });
    ed.addEventListener("input", () => { if (!edit && !begin()) return; edit.i = -1; grow(); hint(); }); ed.addEventListener("blur", () => { const me = ed; setTimeout(() => { if (edit && me === ed && document.activeElement !== ed && document.hasFocus()) commit(); }, 0); });
    ed.addEventListener("copy", (e) => copy(e)); ed.addEventListener("cut", (e) => copy(e, true)); ed.addEventListener("paste", paste);
  }
  window.addEventListener("mouseup", () => { const d = drag; drag = null; if (d && d.fill && d.to) { const G = []; const a = d.fill; for (let r = a.r; r <= a.r2; r++) { G.push([]); for (let c = a.c; c <= a.c2; c++) G[r - a.r].push(cut4(R[r], c)); } if (can()) fill(G, d.to, true); } if (d) tidy(); });
  window.addEventListener("resize", () => { if (box && box.isConnected) mark(); });
  window.addEventListener("pagehide", () => { if (edit) commit(); });
  return { view, Draft, write, monday, sections, SITE, undo, parse, forget: () => { undoL.length = redoL.length = 0; sel = null; }, leave: () => { if (edit) commit(); sel = null; wide.clear(); } };
})();
