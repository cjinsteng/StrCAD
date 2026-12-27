/* StrCAD 현장조사 — 목록 (조사목록 · 스케치목록 · 일람표 공통 모양)
 *
 *   번호 | 부재명 | 내용 | EA
 *   ▾ 부재 SECTION (총 N)
 *       ▸ Girder(총 N / 조사 n)      ← 종류별
 *           RB1   450x?   8          ← 단면(부재 이름) · 도면 크기 · 도면 개수
 *        1  RB1-01 450x600           ← 그 단면의 부재검측 기록 (누르면 아래에 배근표 — 일람표와 다르면 빨강)
 *        OS RB11  450x?   2          ← (스케치·일람표) 휴대폰에서 그린 부재, 일람표에 같은 이름이 있으면 OS(A)
 *   ▾ 부재검측 (조사 n) · 균열검토 · 하중조사 · 기타   ← (조사목록) 용도별
 *   ▸ 자유선 · 그림 …                                 ← (스케치목록)
 *   일람표: 단면을 길게 누르면  배근보기(단면 그림) · 일람표 도면 보기(그 부재 칸)
 */
(function () {
  const KG = [["girder", "Girder", "거더"], ["beam", "Beam", "보"], ["column", "Column", "기둥"], ["wall", "Wall", "벽체"], ["slab", "Slab", "슬래브"]];
  const KG_KO = Object.fromEntries(KG.map(([k, , ko]) => [k, ko]));
  const KO_KG = { 거더: "girder", 보: "beam", 기둥: "column", 벽체: "wall", 슬래브: "slab" };
  const SK_GROUPS = [["free", "자유선"], ["axis", "축"], ["dim", "치수"], ["text", "글자"], ["img", "그림"]];
  const st = { open: new Set(["SEC", "P:*"]), auto: null, hl: null, crackOpen: new Set() };

  // ------------------------------------------------------------------ 이름 → 기호 · 종류
  function codeOf(nm) {
    const t = String(nm || "").replace(/_Listcheck/ig, "").trim(); if (!t) return "";
    const ps = t.split(/\s+/); return ps[ps.length - 1].toUpperCase();
  }
  function kindOfCode(code, fb) {
    const m = /([A-Z]+)\d/.exec(code || "");
    if (m) { const L = m[1].slice(-1); const k = { G: "girder", B: "beam", C: "column", W: "wall", S: "slab" }[L]; if (k) return k; }
    return fb || "beam";
  }
  function skKind(sk) {                            // 스케치 부재 → 거더/보/기둥/벽체
    if (sk.kind === "column") return "column";
    if (sk.kind === "wall") return "wall";
    const fb = sk.pck === "girder" ? "girder" : sk.pck === "beam" ? "beam" : sk.bk === "B" ? "beam" : "girder";
    const k = kindOfCode(codeOf(sk.name), fb); return k === "girder" || k === "beam" ? k : fb;
  }
  function recCode(r) {
    const [, c, n] = nameParts3(r); const cn = `${c || ""}${n || ""}`.toUpperCase();
    return cn || codeOf(r.name);
  }
  function recKind(r) {
    const m = S.sheet && S.sheet.byId.get(r.member), k = memberKind(r, m);
    if (k === "c") return "column"; if (k === "w") return "wall";
    return kindOfCode(recCode(r), m && m.k === "g" ? "girder" : m && m.k === "b" ? "beam" : nameParts(r)[0] === "작은보" ? "beam" : "girder");
  }
  const xs = (a, b) => (a || b ? `${a ? Math.round(a) : "?"}x${b ? Math.round(b) : "?"}` : "");
  function skSize(sk) {
    if (sk.kind === "column") return xs(sk.b, sk.h);
    if (sk.kind === "wall") return sk.t ? `THK ${Math.round(sk.t)}` : "";
    return xs(sk.w, sk.d);
  }
  function memSize(m) { return m.k === "c" ? xs(m.b, m.h) : m.k === "w" ? (m.w ? `THK ${Math.round(m.w)}` : "") : xs(m.w, m.d); }
  function schedSize(e) { if (!e) return ""; return e.kind === "wall" || e.kind === "slab" ? (e.b ? `THK ${Math.round(e.b)}` : "") : xs(e.b, e.h); }
  function sheetStory() {                          // 'B1F 구조평면도' → '-1', '1F' → '1', 'Roof' → 'R'
    const n = String((S.sheet && S.sheet.name) || "").toUpperCase();
    let m = /(?:^|\s)B(\d{1,2})F?(?:\s|$)/.exec(n) || /지하\s*(\d{1,2})/.exec(n); if (m) return "-" + m[1];
    if (/ROOF|지붕|(?:^|\s)RF?(?:\s|$)/.test(n)) return "R";
    m = /(?:^|\s)(\d{1,2})F?(?:\s|$)/.exec(n) || /(\d{1,2})\s*층/.exec(n); return m ? m[1] : "";
  }
  // ---- 일람표 층: '-1'·'B1'·'B1F'·'지하1층' → '-1', '1'·'1F'·'1층' → '1', R·RF·지붕 → 'R', PH1. 범위 '1~3F', 'B2~1F', 여러 개 '1,2'
  function stKey(t) {
    t = String(t || "").trim().toUpperCase().replace(/\s/g, ""); if (!t) return "";
    if (/^(R|RF|ROOF.*|지붕층?|옥상|옥탑)$/.test(t)) return "R";
    let m = /^PH(\d*)/.exec(t); if (m) return "PH" + (m[1] || "1");
    m = /^(?:B|-|지하)(\d{1,2})(?:F|층)?$/.exec(t); if (m) return "-" + (+m[1]);
    m = /^(?:지상)?(\d{1,2})(?:F|층)?$/.exec(t); if (m) return String(+m[1]);
    return t;
  }
  const stOrd = (k) => (k === "R" ? 1000 : /^PH/.test(k) ? 1000 + (+k.slice(2) || 1) : /^-?\d+$/.test(k) ? +k : NaN);
  const stLab = (k) => (/^-\d+$/.test(k) ? "B" + k.slice(1) : /^\d+$/.test(k) ? k + "F" : k);
  function storyList(st) {
    const out = [];
    for (const tok of String(st || "").split(/[,·/\s]+/).filter(Boolean)) {
      const r = tok.split("~");
      if (r.length === 2) {
        let a = stKey(r[0]), b = stKey(r[1]);
        const oa = stOrd(a), ob = stOrd(b);
        if (!isNaN(oa) && !isNaN(ob) && oa < 1000 && ob < 1000) {
          for (let i = Math.min(oa, ob); i <= Math.max(oa, ob); i++) if (i !== 0) out.push(String(i));
          continue;
        }
        out.push(a, b);
      } else out.push(stKey(tok));
    }
    return [...new Set(out.filter(Boolean))];
  }
  function schedScope() {
    const cur = sheetStory();
    if (!cur) return "all";
    return S.schedScope || (() => { try { return localStorage.getItem("schedScope") || "story"; } catch (e) { return "story"; } })();
  }
  function setScope(v) { S.schedScope = v; try { localStorage.setItem("schedScope", v); } catch (e) { /* ignore */ } S.rowMenu = null; renderList(); }
  function storyCell(s) {                       // 일람표 목록 마지막 칸 = 적용 층 (많으면 '다수층' → 눌러서 보기)
    const L = s.stories || [];
    if (!s.sched) return s.ms.length ? `도면 ${s.ms.length}` : "";
    if (!L.length) return el("span", { class: "st-none" }, "미표기");
    if (L.length <= 2) return L.map(stLab).join(",");
    return el("button", { class: "st-many", onclick: (ev) => { ev.stopPropagation(); toast(`${s.code} 적용 층: ${L.map(stLab).join(", ")}`, 4000); } }, "다수층");
  }
  function schedFor(code) {                        // 도면 기호(G1, RB1) → 일람표 항목 (층이 같은 것 먼저)
    const L = (S.sched || []).filter((e) => e.src !== "section");
    let c = L.filter((e) => String(e.code || "").toUpperCase() === code);
    if (!c.length) c = L.filter((e) => String(e.name || "").toUpperCase() === code);
    if (c.length < 2) return c[0] || null;
    const s0 = sheetStory(); return c.find((e) => String(e.story || "") === s0) || c.find((e) => !e.story) || c[0];
  }
  const schedNames = () => new Set((S.sched || []).filter((e) => e.src !== "section").flatMap((e) => [String(e.code || "").toUpperCase(), String(e.name || "").toUpperCase()]).filter(Boolean));

  // ------------------------------------------------------------------ 단면 모으기
  function build(tab, opt) {                       // opt = {recs, skl} : 전체 목록 (모든 도면) — 도면 부재선은 안 씀
    const secs = new Map();
    const sec = (kg, code, key) => {
      key = key || `${kg}|${code}`;
      if (!secs.has(key)) secs.set(key, { key, kg, code, ms: [], hl: [], os: [], recs: [], size: "", sched: null });
      return secs.get(key);
    };
    const pc = opt ? (opt.skl || []).some((o) => o.src === "pc") : window.SK && SK.hasPc && SK.hasPc();
    const skl = opt ? opt.skl || [] : window.SK ? SK.list.filter((o) => !o.deleted) : [];
    const osList = [];
    if (pc) {
      for (const sk of skl) if (["beam", "column", "wall"].includes(sk.kind) && sk.src === "pc") {
        const code = codeOf(sk.name) || "(미표기)", s = sec(skKind(sk), code); s.ms.push(sk); s.hl.push(sk.uid); if (!s.size) s.size = skSize(sk);
      }
    } else if (S.sheet && !opt) {
      for (const m of S.sheet.members) {
        const kg = m.k === "c" ? "column" : m.k === "w" ? "wall" : m.k === "g" ? "girder" : "beam";
        const code = codeOf(m.n) || "(미표기)", s = sec(kind2(kg, code), code); s.ms.push(m); s.mids = s.mids || []; s.mids.push(m.i); if (!s.size) s.size = memSize(m);
      }
    }
    for (const sk of skl) if (["beam", "column", "wall"].includes(sk.kind) && sk.src !== "pc") osList.push(sk);
    const P = S.purposes;
    for (const r of opt ? opt.recs || [] : S.recs) {
      if (!ownerVisible(r) || !(P[r.purpose] || {}).size) continue;
      const code = recCode(r); if (!code) continue;
      sec(recKind(r), code).recs.push(r);
    }
    for (const s of secs.values()) {
      s.sched = schedFor(s.code);
      if (!s.size) s.size = schedSize(s.sched);
      else if (/x\?$/.test(s.size) && s.sched && s.sched.h && s.kg !== "column") s.size = s.size.replace(/\?$/, String(Math.round(s.sched.h)));   // 도면에 없는 춤 = 일람표
    }
    // 휴대폰에서 그린 부재 (OS): 이름 + 색깔이 같으면 한 줄
    const names = schedNames(), osRows = new Map();
    for (const sk of osList) {
      const code = codeOf(sk.name), kg = skKind(sk), k = `${kg}|${code || "#" + sk.uid}|${SK.colKey(sk)}`;
      if (!osRows.has(k)) osRows.set(k, { kg, code, sks: [], match: !!code && names.has(code) });
      osRows.get(k).sks.push(sk);
    }
    // 일람표 탭: 일람표 항목 하나하나가 단면 (층 표시 -1G1 · 1G1 따로)
    let schedSecs = null;
    if (tab === "sched") {
      schedSecs = new Map();
      const used = new Set();
      for (const e of S.sched || []) {
        if (e.src === "section") continue;
        const code = String(e.code || e.name || "").toUpperCase(), kg = e.kind === "masonry" ? "wall" : (e.kind || kindOfCode(code));
        const s = { key: "E|" + code, kg, code, ms: [], hl: [], recs: [], size: schedSize(e), sched: e, stories: storyList(e.story) };
        const ds = [...secs.values()].find((x) => x.sched === e);           // 이 도면에 같은 부재가 있으면 개수·조사
        if (ds) { s.ms = ds.ms; s.hl = ds.hl; s.mids = ds.mids; s.recs = ds.recs; used.add(ds.key); }
        if (!schedSecs.has(s.key)) schedSecs.set(s.key, s);
      }
      for (const ds of secs.values()) if (!used.has(ds.key)) { ds.local = true; schedSecs.set(ds.key, ds); }      // 일람표에 없는 도면 부재
      for (const e of S.sched || []) if (e.src === "section") {                             // PC 도면 단면 (일람표 없음)
        const code = String(e.name || "").toUpperCase(), kg = e.kind === "masonry" ? "wall" : e.kind;
        if ([...schedSecs.values()].some((x) => x.kg === kg && (x.code === code || String((x.sched && x.sched.name) || "").toUpperCase() === code))) continue;
        schedSecs.set(`S|${kg}|${code}`, { key: `S|${kg}|${code}`, kg, code, ms: [], hl: [], recs: [], size: schedSize(e), sched: e, fromSec: true, local: true, stories: [] });
      }
    }
    return { secs: schedSecs || secs, os: [...osRows.values()], skl };
  }
  function kind2(kg, code) { return kg === "girder" || kg === "beam" ? (kindOfCode(code, kg) === "beam" ? "beam" : kindOfCode(code, kg) === "girder" ? "girder" : kg) : kg; }

  // ------------------------------------------------------------------ 필터
  function filterOpts(tab) {
    if (tab === "sk") return ["전체", "부재", "자유선"];
    if (tab === "sched") return ["전체", "슬래브", "거더", "보", "기둥", "벽체"];
    return ["전체", ...Object.keys(S.purposes)];
  }
  function curFilter(tab) {
    const o = filterOpts(tab);
    const v = tab === "sk" ? S.skFilter : tab === "sched" ? S.schedKind : S.filter;
    return o.includes(v) ? v : "전체";
  }
  function setFilter(tab, v) {
    if (tab === "sk") S.skFilter = v; else if (tab === "sched") S.schedKind = v; else { S.filter = v; if (v !== "전체") S.purpose = v; }
    S.rowMenu = null; renderList();
  }
  function paintFilter(tab) {
    const f = $("#ltFilter"); if (!f) return;
    const cur = curFilter(tab);
    f.innerHTML = ""; for (const o of filterOpts(tab)) f.append(el("option", { value: o }, o === "전체" ? "(전체)" : o));
    f.value = cur; f.onchange = () => setFilter(tab, f.value);
  }

  // ------------------------------------------------------------------ 그리기
  let tb, NC = 4;
  const isOpen = (k) => st.open.has(k);
  const toggle = (k) => { if (st.open.has(k)) st.open.delete(k); else st.open.add(k); S.rowMenu = null; renderList(); };
  function grpRow(key, text, small, cls) {
    const open = isOpen(key);
    const tr = el("tr", { class: "tg " + (cls || "") + (open ? " open" : "") }, el("td", { colspan: String(NC) }, `${open ? "▾" : "▸"} ${text}`, small ? el("small", {}, small) : ""));
    tr.addEventListener("click", () => toggle(key)); tb.append(tr); return open;
  }
  function row(cls, cells, onTap, onLong) {
    const tr = el("tr", { class: cls }, cells.map((c, i) => el("td", { class: ["c-no", "c-nm", "c-ct", "c-ea"][i] }, c)));
    rowGestures(tr, onTap || (() => {}), onLong || (() => {})); tb.append(tr); return tr;
  }
  const curRec = () => S.edit || S.sel;
  const recSize = (r) => (r.size_b || r.size_h ? xs(r.size_b, r.size_h) : "-");
  let shownDetail = false;
  function recRow(r, label, sub) {
    const cur = curRec(), sel = cur && cur.uid === r.uid;
    row(`tr-rec${sub ? " sub" : ""}${sel ? " sel" : ""}${isPlaced(r) ? "" : " unplaced"}${isMine(r) ? "" : " others"}`,
      [isPlaced(r) ? listNo(r) : "📍" + listNo(r), label, recSize(r), st.allMode ? sheetTag(r) : ""],
      () => { if (window.SK) SK.clearSel(); (isPlaced(r) || !isMine(r) ? openRec(r.uid) : placeOrOpen(r)); },
      () => { if (window.SK) SK.clearSel(); openRec(r.uid, true); S.rowMenu = r.uid; renderList(); });
    if (sel && !S.edit && !shownDetail) { shownDetail = true; tb.append(rebarDetail(r)); }
    if (S.rowMenu === r.uid) tb.append(rowMenuRow(r, NC));
  }
  function secLabels(s) {                          // RB1-01, RB1-02 … (번호 순)
    const out = new Map();
    [...s.recs].sort((a, b) => (+a.no || 0) - (+b.no || 0)).forEach((r, i) => out.set(r.uid, `${recCode(r) || s.code}-${String(i + 1).padStart(2, "0")}`));
    return out;
  }
  function hlSec(s) {                              // 단면 누르기 → 도면에 같은 부재 모두 (한 번 더 = 해제)
    const on = st.hl === s.key;
    st.hl = on ? null : s.key;
    if (window.SK) SK.selectSet(on ? null : s.hl);
    S.hlMem = on || !s.mids ? null : new Set(s.mids);
    draw(); renderList();
  }
  function secRow(s, tab, osRows, other) {
    const lab = secLabels(s);
    const nm = el("b", { style: s.hl.length && window.SK ? `color:${s.ms[0] ? SK.colorOf(s.ms[0]) : "#2563eb"}` : "" }, s.code,
      s.sched && window.SVW && SVW.hasSketch(s.sched) ? el("i", { class: "fd-dot sk", title: "현장 스케치" }, "●") : "");
    // 대표 줄만 보이고 그 아래(검측 기록 · 스케치)는 누르면 펼침 — 목록이 길어지지 않게. 지금 고른 기록이 있으면 펼친 채
    const cur0 = curRec(), kids = s.recs.length + (osRows || []).length;
    const open = kids && (st.hl === s.key || (cur0 && s.recs.some((r) => r.uid === cur0.uid)));
    row("tr-sec" + (st.hl === s.key ? " sel" : "") + (s.sched ? " has-sched" : ""), [
      (kids ? (open ? "▾ " : "▸ ") : "") + (s.fromSec ? "도면" : ""), nm, tab === "sched" ? schedSize(s.sched) || s.size : s.size || schedSize(s.sched),
      tab === "sched" ? storyCell(s) : s.ms.length ? String(s.ms.length) : ""],
    () => { if (tab === "sched" && s.sched) useSched(s.sched); hlSec(s); },
    () => { if (other) otherMenu(s); else if (tab === "sched") secMenu(s); else if (s.sched) secMenu(s); });
    if (tab === "sched" && s.sched && st.hl === s.key && typeof newUI === "function" && newUI()) tb.append(schedTblRow(s));    // 새 UI: 누르면 배근 표
    if (!open) return;
    for (const r of [...s.recs].sort((a, b) => (+a.no || 0) - (+b.no || 0))) recRow(r, lab.get(r.uid), true);
    for (const o of osRows || []) osRow(o);
  }
  function schedTblRow(s) {                       // 새 UI — 일람표 줄 아래 배근 표 (그림 대신)
    const e = s.sched, ps = e.pos || [];
    const kk = e.kind === "column" ? [["주근", "main"], ["대근", "hoop"]] : e.kind === "wall" ? [["수직근", "vert"], ["수평근", "horz"]] : [["상부", "top"], ["하부", "bot"], ["늑근", "stir"]];
    const pl = (p) => (p.pos === "단부" && ps.length === 2 ? "양단부" : p.pos || "단면");
    const g = el("div", { class: "rb-tbl", style: `grid-template-columns: 52px repeat(${Math.max(1, ps.length)}, minmax(84px, 1fr))` });
    g.append(el("div", { class: "h" }, ""), ...ps.map((p) => el("div", { class: "h" }, pl(p))));
    for (const [t, k] of kk) g.append(el("div", { class: "r" }, t), ...ps.map((p) => el("div", { class: "v" + (p[k] && p[k] !== "-" ? "" : " none") }, p[k] || "-")));
    const foot = [`B×H ${Math.round(e.b || 0)}×${Math.round(e.h || 0)}`];
    if (e.kind !== "column" && e.kind !== "wall") for (const p of ps) foot.push(`${pl(p)} As상 ${asOf(p.top)} / As하 ${asOf(p.bot)} mm²`);
    else if (e.kind === "column") foot.push(`주근 As ${asOf((ps[0] || {}).main)} mm²`);
    const stop = (fn) => (ev) => { ev.stopPropagation(); fn(); };
    return el("tr", { class: "detail-row rb-detail nu-sched-row" }, el("td", { colspan: String(NC) },
      el("div", { class: "rb-head" }, el("b", {}, "배근"), el("small", {}, `${e.code || e.name || ""} ${schedSize(e)}`)),
      ps.length ? el("div", { class: "rb-scroll" }, g) : el("div", { class: "small" }, "일람표 배근 없음"),
      el("small", { class: "rb-info" }, foot.join(" · ")),
      el("div", { class: "nu-sched-btns three" },              // (v2.74) 일람표확인 · 부재복사 · 지금부재로
        el("button", { class: "b gray", onclick: stop(() => showDwg(e, s)) }, "📄 일람표확인"),
        el("button", { class: "b gray", onclick: stop(() => copyAs(e)) }, "📋 부재복사"),
        el("button", { class: "b ok", onclick: stop(() => nowMember(e)) }, "✎ 지금부재로"))));
  }
  // 지금부재로: 고르거나 고치는 검측 기록이 있으면 그 기록에 부재명·치수·설계값(배근) · 없으면 스케치 단면으로
  function nowMember(e) {
    const rec = S.edit || S.sel;
    if (rec && (S.purposes[rec.purpose] || {}).size && window.SVW && SVW.applyBasic) { SVW.applyBasic(e); return; }
    useSched(e);
  }
  function osRow(o) {
    const sk = o.sks[0], sel = window.SK && (SK.selected() === sk.uid || (SK.selSet && o.sks.every((x) => SK.selSet.has(x.uid))));
    row("tr-os" + (sel ? " sel" : ""), [o.match ? "OS(A)" : "OS", el("b", { style: `color:${sk.color || "#2563eb"}` }, sk.name || SK.KIND_NM[sk.kind]), skSize(sk), String(o.sks.length)],
      () => { if (S.sel) { S.sel = null; closePanel(); } st.hl = null; S.hlMem = null;
        if (o.sks.length > 1) { if (sel) SK.clearSel(); else SK.selectSet(o.sks.map((x) => x.uid)); renderList(); }
        else if (SK.selected() === sk.uid) { SK.clearSel(); renderList(); } else focusSk(sk); },
      () => { S.rowMenu = "sk:" + sk.uid; renderList(); });
    if (S.rowMenu === "sk:" + sk.uid) tb.append(skMenuRow(sk, true));
  }
  function skMenuRow(sk, mem) {
    const close = () => { S.rowMenu = null; renderList(); };
    return el("tr", { class: "sk-rowmenu" }, el("td", { colspan: String(NC) },
      el("button", { class: "b edit", onclick: () => { close(); SK.editItem(sk); } }, "✎ 수정"),
      mem && SK.memberInfo(sk) ? el("button", { class: "b ok", onclick: () => { close(); skSurvey(sk, SK.memberInfo(sk)); } }, "📍 검측") : "",
      SK.mineSk(sk) ? el("button", { class: "b danger", onclick: () => { S.rowMenu = null; SK.remove(sk); toast(`${SK.KIND_NM[sk.kind]} 삭제 — ↶ 되돌리기 가능`); renderList(); } }, "삭제") : "",
      el("button", { class: "b gray", onclick: close }, "닫기"),
      el("small", {}, sk.inspector ? `✍ ${sk.inspector}${sk.date ? " · " + sk.date : ""}` : "")));
  }
  function sectionTree(tab, data, kindFilter) {
    let secs = [...data.secs.values()].filter((s) => tab === "sched" || s.ms.length || s.recs.length);
    const cur = sheetStory(), byStory = tab === "sched" && schedScope() === "story" && !!cur;
    const others = byStory ? secs.filter((s) => s.sched && !s.local && !(s.stories || []).includes(cur)) : [];     // 다른 층 · 미표기
    if (byStory) secs = secs.filter((s) => !others.includes(s));
    const kinds = KG.filter(([k]) => (!kindFilter || kindFilter === k) && (tab === "sched" || k !== "slab" || secs.some((s) => s.kg === "slab")));
    const totOf = (k) => (tab === "sched" ? secs.filter((s) => s.kg === k).length : secs.filter((s) => s.kg === k).reduce((a, s) => a + s.ms.length, 0));
    const osOf = (k) => (tab === "rec" ? [] : data.os.filter((o) => o.kg === k));
    const all = kinds.reduce((a, [k]) => a + totOf(k) + osOf(k).reduce((x, o) => x + o.sks.length, 0), 0);
    const cr = curRec();
    if (cr && st.auto !== cr.uid && (S.purposes[cr.purpose] || {}).size) { st.auto = cr.uid; st.open.add("SEC"); st.open.add("K:" + recKind(cr)); }
    if (!grpRow("SEC", `부재 SECTION (총 ${all})`, byStory ? `${stLab(cur)} 일람` : "", "tg-top")) return;
    for (const [k, en] of kinds) {
      const ss = secs.filter((s) => s.kg === k).sort((a, b) => a.code.localeCompare(b.code, "ko", { numeric: true }));
      const os = osOf(k), oth = others.filter((s) => s.kg === k).sort((a, b) => a.code.localeCompare(b.code, "ko", { numeric: true }));
      if (!ss.length && !os.length && tab !== "sched") continue;
      const nrec = ss.reduce((a, s) => a + s.recs.length, 0), nos = os.reduce((a, o) => a + o.sks.length, 0);
      if (!grpRow("K:" + k, `${en}(총 ${totOf(k) + nos} / 조사 ${nrec})`, "", "tg-kind")) continue;
      if (!ss.length && !os.length && !oth.length) { tb.append(el("tr", { class: "tr-empty" }, el("td", { colspan: String(NC) }, "없음"))); continue; }
      if (!ss.length && byStory) tb.append(el("tr", { class: "tr-empty" }, el("td", { colspan: String(NC) }, `${stLab(cur)} 일람 없음`)));
      const byCode = new Map(); for (const o of os) { const c = o.code || ""; if (!byCode.has(c)) byCode.set(c, []); byCode.get(c).push(o); }
      for (const s of ss) { secRow(s, tab, byCode.get(s.code)); byCode.delete(s.code); }
      for (const lst of byCode.values()) lst.forEach(osRow);       // 도면에 없는 이름의 OS
      if (oth.length && grpRow(`O:${k}`, `다른층 / 미표기 (${oth.length})`, "길게 눌러 이 층에 복사·바꾸기", "tg-other")) for (const s of oth) secRow(s, tab, null, true);
    }
  }
  // ---- 조사목록 · 용도별 묶음
  function purposeGroups(recs, only) {
    const P = S.purposes;
    const order = [...Object.keys(P), ...new Set(recs.map((r) => r.purpose))].filter((v, i, a) => a.indexOf(v) === i);
    for (const pu of order) {
      const i0 = tb.children.length;
      try {                                        // (v2.70) 용도 색으로 그 묶음의 줄을 표시 (왼쪽 색 띠 · 머리 글자색)
      if (only && only !== pu) continue;
      const its = recs.filter((r) => r.purpose === pu), p = P[pu] || {};
      if (!its.length && !only && !p.crack) continue;
      const key = "P:" + pu;
      if (!st.open.has(key) && st.open.has("P:*") && !st.seen?.has(key)) { st.open.add(key); (st.seen = st.seen || new Set()).add(key); }
      const title = p.crack ? `${pu} (조사 ${new Set(its.map((r) => r.label || r.uid)).size}종 · ${its.filter(isPlaced).length}곳)` : `${pu} (조사 ${its.length})`;
      const un = its.filter((r) => !isPlaced(r)).length;
      if (!grpRow(key, title, un ? `미배치 ${un}` : "", "tg-top")) continue;
      if (p.crack) crackRows(its, pu);
      else if (p.size) {
        const lab = new Map(); const by = new Map();
        for (const r of its) { const c = recCode(r) || "-"; if (!by.has(c)) by.set(c, []); by.get(c).push(r); }
        for (const [c, l] of by) l.sort((a, b) => (+a.no || 0) - (+b.no || 0)).forEach((r, i) => lab.set(r.uid, c === "-" ? (r.name || "-") : `${c}-${String(i + 1).padStart(2, "0")}`));
        its.sort((a, b) => (+a.no || 0) - (+b.no || 0)).forEach((r) => recRow(r, lab.get(r.uid)));
      } else {
        its.sort((a, b) => (+a.no || 0) - (+b.no || 0)).forEach((r) => {
          const cur = curRec(), sel = cur && cur.uid === r.uid;
          row(`tr-rec${sel ? " sel" : ""}${isPlaced(r) ? "" : " unplaced"}${isMine(r) ? "" : " others"}`,
            [isPlaced(r) ? listNo(r) : "📍" + listNo(r), p.photoOnly ? viewText(r) : p.line ? (r.fields.grade ? r.fields.grade + "등급" : r.fields.npt ? r.fields.npt + "점" : "-") : r.name || (p.area ? "구역" : "-"),
              p.photoOnly ? `사진 ${(r.photos || []).length}장` : p.line ? r.fields.slope || (r.fields.diff ? `높이차 ${r.fields.diff}mm` : "값 입력 전") : p.area ? areaTxt(r) : shortSum(r) || "-", ""],
            () => (isPlaced(r) || !isMine(r) ? openRec(r.uid) : placeOrOpen(r)),
            () => { openRec(r.uid, true); S.rowMenu = r.uid; renderList(); });
          if (sel && !S.edit) tb.append(detailRow(r, NC));
          if (S.rowMenu === r.uid) tb.append(rowMenuRow(r, NC));
        });
      }
      } finally { const c = purposeColor(pu); for (const tr of [...tb.children].slice(i0)) { tr.classList.add("pc-row"); tr.style.setProperty("--pc", c); } }
    }
  }
  function areaTxt(r) {
    const A = areaOf(r), L = loadCalc(r.fields || {});
    return [A ? `${A.toFixed(1)}m²` : "", L.dl != null ? `DL ${(+L.dl).toFixed(2)}` : "", L.ll != null ? `LL ${(+L.ll).toFixed(2)}` : ""].filter(Boolean).join(" · ") || "-";
  }
  function shortCrack(fl) {                         // 0.3mm × 1.2m → 0.3x1.2 (한 줄)
    const t = String(crackSize(fl) || "").replace(/\s*(mm|m²|m)\b/g, "").replace(/\s*[×xX*]\s*/g, "x").replace(/\s+/g, " ").trim();
    return t || (fl.ctype || "-");
  }
  function crackRows(its, pu) {
    const groups = new Map();
    for (const r of its.sort((a, b) => a.no - b.no)) { const k = r.label ? `${r.owner || ""}|${r.label}` : r.uid; if (!groups.has(k)) groups.set(k, []); groups.get(k).push(r); }
    const cur = curRec();
    for (const [k, lst] of [...groups.entries()].sort((a, b) => String(a[1][0].label).localeCompare(String(b[1][0].label), "ko", { numeric: true }))) {
      const r = lst.find(isPlaced) || lst[0], pl = lst.filter(isPlaced), multi = pl.length >= 1, fl = r.fields || {};    // 도면에 놓으면 하나여도 -1 부터
      const curIn0 = cur && lst.some((x) => x.uid === cur.uid);
      const open = multi && (st.crackOpen.has(k) || (curIn0 && !st.crackShut?.has(k)));     // 기본 = 대표 줄만 (누르면 위치별)
      const eaOf = (x) => Math.max(1, parseInt((x.fields || {}).ea) || 1), tot = pl.reduce((a, x) => a + eaOf(x), 0);
      const curIn = cur && lst.some((x) => x.uid === cur.uid);
      const add = isMine(r) && pl.length && !st.allMode ? el("button", { class: "mini-add", onclick: (ev) => { ev.stopPropagation(); startPlacing(r, true); } }, "📍＋") : "";
      row(`tr-rec${curIn && !open ? " sel" : ""}${pl.length ? "" : " unplaced"}${isMine(r) ? "" : " others"}`,
        [(multi ? (open ? "▾ " : "▸ ") : "") + (r.label || listNo(r)), fl.cmem || "-", shortCrack(fl),
          el("span", {}, pl.length ? (tot !== pl.length ? `${pl.length}곳·${tot}` : `${pl.length}`) : "📍", add)],
        () => { if (!pl.length && isMine(r)) { placeOrOpen(r); return; } if (multi) { st.crackShut = st.crackShut || new Set(); if (open) { st.crackOpen.delete(k); st.crackShut.add(k); } else { st.crackOpen.add(k); st.crackShut.delete(k); } renderList(); } else openRec(r.uid); },
        () => { openRec(r.uid, true); S.rowMenu = r.uid; renderList(); });
      if (open) pl.forEach((x, i) => { const s2 = cur && cur.uid === x.uid, n = eaOf(x);
        const pm = (d) => (ev) => { ev.stopPropagation(); if (!isMine(x)) return; if (typeof guardEdit === "function" && !guardEdit()) return;     // 이 위치 개소 ＋/－
          const o = JSON.parse(JSON.stringify(S.recs.find((y) => y.uid === x.uid) || x)), v = Math.max(1, n + d); o.fields = o.fields || {};
          if (v > 1) o.fields.ea = String(v); else delete o.fields.ea; o.updated = nowIso(); saveRec(o); renderList(); };
        const ctl = isMine(x) ? el("span", { class: "ea-ctl" }, el("button", { class: "ea-pm sm", onclick: pm(-1) }, "－"), el("b", {}, `${n}`), el("button", { class: "ea-pm sm", onclick: pm(1) }, "＋")) : `${n}`;
        row("tr-rec sub" + (s2 ? " sel" : ""), [`${r.label}-${i + 1}`, (x.fields || {}).cmem || "", shortCrack(x.fields || {}), ctl], () => openRec(x.uid), () => { openRec(x.uid, true); S.rowMenu = x.uid; renderList(); });
        if (s2 && !S.edit) tb.append(detailRow(x, NC)); if (S.rowMenu === x.uid) tb.append(rowMenuRow(x, NC)); });
      else { if (curIn && !S.edit) tb.append(detailRow(cur, NC)); if (S.rowMenu && lst.some((x) => x.uid === S.rowMenu)) tb.append(rowMenuRow(lst.find((x) => x.uid === S.rowMenu), NC)); }
    }
    if (S.db) tb.append(el("tr", { class: "add-row" }, el("td", { colspan: String(NC) },
      el("button", { class: "b ok", onclick: (ev) => { ev.stopPropagation(); S.purpose = pu; crackAdd(null); } }, "＋ 균열·손상 추가 (종류 → 크기 → 사진)"))));
  }
  // ---- 스케치목록 · 자유선 · 그림 …
  function skGroups(skl) {
    for (const [k, nm] of SK_GROUPS) {
      const its = skl.filter((o) => o.kind === k); if (!its.length) continue;
      if (!grpRow("G:" + k, `${nm} (${its.length})`, "", "tg-top")) continue;
      its.forEach((sk, i) => {
        const sel = SK.selected() === sk.uid;
        row("tr-os" + (sel ? " sel" : ""), [String(i + 1), el("b", { style: `color:${sk.color || "#111"}` }, sk.name || sk.text || (k === "free" ? (sk.fill ? ({ 사각형: "▭ 사각형", 자유형: "◌ 자유형" }[SK.freeName(sk)] || "⬠ 다각형") : sk.pts.length === 4 ? "╱ 직선" : "〰 곡선") : SK.KIND_NM[k])), SK.sizeText(sk), st.allMode ? sheetTag(sk) : ""],
          () => { st.hl = null; if (sel) { SK.clearSel(); renderList(); } else focusSk(sk); }, () => { S.rowMenu = "sk:" + sk.uid; renderList(); });
        if (S.rowMenu === "sk:" + sk.uid) tb.append(skMenuRow(sk, false));
      });
    }
  }

  // ---- 조사목록 · 스케치목록: [전체 목록 | 이 층 목록] (일람표처럼)
  function listScope(tab) { return (S.lscope || {})[tab] || (() => { try { return localStorage.getItem("listScope_" + tab) || "story"; } catch (e) { return "story"; } })(); }
  function setListScope(tab, v) { S.lscope = Object.assign({}, S.lscope || {}, { [tab]: v }); try { localStorage.setItem("listScope_" + tab, v); } catch (e) { /* ignore */ } S.rowMenu = null; renderList(); }
  function curSheetLabel() { const sh = (S.sheets || [])[S.sheetIdx] || {}; return sh.lv || (typeof sheetLabel === "function" ? sheetLabel(S.sheet && S.sheet.name) : "") || "이 도면"; }
  function scopeBtns(tab, cnt) {
    const lc = $("#listCount"), sc = listScope(tab); lc.textContent = "";
    lc.append(el("span", { class: "sched-scope" },
      el("button", { class: sc === "all" ? "on" : "", onclick: () => setListScope(tab, "all") }, "전체 목록"),
      el("button", { class: sc !== "all" ? "on" : "", onclick: () => setListScope(tab, "story") }, `${curSheetLabel()} 목록`)), el("small", { class: "ls-cnt" }, ` ${cnt}`));
  }
  // 목록 줄을 눌러 다른 도면으로 갈 때는 보던 목록 탭 그대로 (전차도면이라도 '전차비교'로 바뀌지 않게)
  function goSheet(i, then) { if (i !== S.sheetIdx) { const t = listTab(); loadSheet(i); if (S.listTab !== t) { S.listTab = t; paintListTabs(); renderList(); } } setTimeout(then, 60); }
  // 전체 목록: 다른 도면 기록·스케치는 누르면 그 도면으로 가서 보여 줌
  const allIdx = new Map(), SI = new WeakMap();       // 기록·스케치 → 도면 번호 (저장되는 객체는 건드리지 않음)
  const siOf = (o) => (SI.has(o) ? SI.get(o) : S.sheetIdx);
  function openRec(uid, ...a) {
    const r = allIdx.get(uid), si = r ? siOf(r) : S.sheetIdx;
    if (si !== S.sheetIdx) { goSheet(si, () => showRec(uid, ...a)); return; }
    showRec(uid, ...a);
  }
  function placeOrOpen(r) { if (siOf(r) !== S.sheetIdx) openRec(r.uid); else startPlacing(r); }
  function focusSk(sk) {
    const si = siOf(sk);
    if (si !== S.sheetIdx) { goSheet(si, () => window.SK && SK.focusUid(sk.uid)); return; }
    if (window.SK) SK.focusUid(sk.uid);
  }
  function sheetTag(o) { const si = siOf(o), sh = (S.sheets || [])[si]; return sh ? el("small", { class: "sh-tag" + (si === S.sheetIdx ? " cur" : "") }, sh.lv || sh.name) : ""; }
  function allRecList() {
    const out = [];
    (S.sheets || []).forEach((sh, i) => {
      const rs = i === S.sheetIdx ? S.recs : q("SELECT rec FROM surveys WHERE sheet_id=? AND deleted=0", [sh.id]).map((x) => { try { return JSON.parse(x.rec); } catch (e) { return null; } }).filter(Boolean);
      for (const r of rs) { if ((r.fields || {}).prev_key) continue; SI.set(r, i); out.push(r); allIdx.set(r.uid, r); }      // 전차비교 기록 빼고
    });
    return out.filter(ownerVisible);
  }
  function allSkList() {
    const out = [];
    (S.sheets || []).forEach((sh, i) => {
      const ks = i === S.sheetIdx && window.SK ? SK.list.filter((o) => !o.deleted)
        : q("SELECT data FROM sketches WHERE sheet_id=? AND deleted=0", [sh.id]).map((x) => { try { return JSON.parse(x.data); } catch (e) { return null; } }).filter(Boolean);
      for (const o of ks) { SI.set(o, i); out.push(o); }
    });
    return out;
  }
  const SK_F = { 부재: ["beam", "column", "wall"], 자유선: ["free", "img", "text", "dim"] };
  function allCount(tab, f) {
    if (tab === "rec") return allRecList().filter((r) => f === "전체" || r.purpose === f).length;
    return allSkList().filter((o) => o.kind !== "axis" && (!SK_F[f] || SK_F[f].includes(o.kind))).length;
  }

  function render(tab) {
    tb = $("#lt-b"); if (!tb) return;
    const lb = $("#listBody"); lb.classList.remove("memtbl", "hide-chk"); lb.classList.add("trtbl");
    paintFilter(tab);
    $("#lt-h").innerHTML = "";
    $("#lt-h").append(el("tr", {}, ["번호", "부재명", "내용", tab === "sched" ? "층" : "EA"].map((t, i) => el("th", { class: ["c-no", "c-nm", "c-ct", "c-ea"][i] }, t))));
    tb.innerHTML = ""; shownDetail = false;
    if (!S.db || !S.sheet) { tb.append(el("tr", {}, el("td", { colspan: "4", class: "empty" }, "조사 파일을 열면 목록이 나옵니다"))); return; }
    const data = build(tab), f = curFilter(tab);
    if (tab === "rec") {
      const recs = S.recs.filter(ownerVisible).filter((r) => !(r.fields || {}).prev_key);      // 전차비교 기록은 전차비교 탭에만
      const P = S.purposes[f] || {};
      const all = listScope("rec") === "all";
      if (all) {                                   // 전체 목록 = 모든 도면(층)의 조사 기록을 제원(부재 SECTION · 용도)별로
        const AR = allRecList(); st.allMode = true;
        try { if (f === "전체" || P.size) sectionTree(tab, build(tab, { recs: AR, skl: [] })); purposeGroups(AR, f === "전체" ? null : f); } finally { st.allMode = false; }
      } else { if (f === "전체" || P.size) sectionTree(tab, data); purposeGroups(recs, f === "전체" ? null : f); }
      scopeBtns("rec", all ? `${allCount("rec", f)}건` : `${(f === "전체" ? recs : recs.filter((r) => r.purpose === f)).length}건`);
    } else if (tab === "sk") {
      const all = listScope("sk") === "all";
      if (all) {                                   // 전체 목록 = 모든 도면의 스케치를 제원(부재 단면 · 종류)별로
        const AS = allSkList(); st.allMode = true;
        try { const d2 = build(tab, { recs: [], skl: AS }); if (f !== "자유선") sectionTree(tab, d2); if (f !== "부재") skGroups(d2.skl); } finally { st.allMode = false; }
      } else { if (f !== "자유선") sectionTree(tab, data); if (f !== "부재") skGroups(data.skl); }
      scopeBtns("sk", all ? `${allCount("sk", f)}개` : `${data.skl.length}개`);
      if (!all && !data.skl.length) tb.append(el("tr", {}, el("td", { colspan: "4", class: "empty" }, "부재·축·자유선을 그리면 여기에 나옵니다 (자동네임: 거더 G1~ · 보 B1~ · 기둥 C1~ · 벽 W1~)")));
    } else {
      sectionTree(tab, data, f === "전체" ? null : KO_KG[f]);
      const cur = sheetStory(), sc = schedScope(), lc = $("#listCount");          // '일람표 N개' 자리에 전체 / 이 층 일람표 버튼
      lc.textContent = "";
      lc.append(el("span", { class: "sched-scope" },
        el("button", { class: sc === "all" ? "on" : "", onclick: () => setScope("all") }, "전체 일람표"),
        el("button", { class: sc === "story" ? "on" : "", disabled: cur ? null : "", title: cur ? "" : "도면 이름에서 층을 못 찾았습니다",
          onclick: () => { if (cur) setScope("story"); } }, cur ? `${stLab(cur)} 일람표` : "층별 일람표")));
      if (!(S.sched || []).length) tb.append(el("tr", {}, el("td", { colspan: "4", class: "empty" },
        "PC 에서 일람표를 가져온 뒤(일람표 분석) 현장조사 파일을 다시 내보내면 여기에 나옵니다")));
    }
  }

  // ------------------------------------------------------------------ 부재검측 배근표 (일람표와 다르면 빨강)
  const COLS_KO = { I단: "I단", 중앙: "중앙", J단: "J단", 단부: "단부", 수직근: "수직근", 수평근: "수평근" };
  const ROW_KO = { 상부근: "상부", 상부근2: "상부 2단", 하부근: "하부", 하부근2: "하부 2단", 스터럽: "늑근", 주근: "주근", 띠철근: "대근", 배근: "배근", 단변상부근: "단변 상부", 단변하부근: "단변 하부", 장변상부근: "장변 상부", 장변하부근: "장변 하부" };
  const FIELD = { 상부근: "top", 하부근: "bot", 스터럽: "stir", 주근: "main", 띠철근: "hoop", 수직근: "vert", 수평근: "horz" };
  function designOf(r) {
    if (r.design && (r.design.pos || []).length) return r.design;
    const e = schedFor(recCode(r)); return e && (e.pos || []).length ? e : null;
  }
  function designVal(d, rowk, col) {
    if (!d) return "";
    const ps = d.pos || [];
    let p = null;
    if (ps.length === 1) p = ps[0];
    else if (col === "중앙") p = ps.find((x) => /중앙/.test(x.pos || ""));
    else if (col === "I단" || col === "단부") p = ps.find((x) => /외단|I단|^단부|양단|단부/.test(x.pos || "") && !/중앙/.test(x.pos || "")) || ps[0];
    else if (col === "J단") p = ps.find((x) => /내단|J단/.test(x.pos || "")) || ps.find((x) => /양단|단부/.test(x.pos || "") && !/중앙/.test(x.pos || "")) || ps[0];
    if (!p) return "";
    const k = rowk === "배근" ? FIELD[col] : FIELD[rowk];
    const v = k ? p[k] : ""; return v && v !== "-" ? String(v) : "";
  }
  function sameBar(a, b) {
    const A = parseBar(String(a).split("+")[0]), B = parseBar(String(b).split("+")[0]);
    if (!A.d || !B.d) return String(a).replace(/\s/g, "").toUpperCase() === String(b).replace(/\s/g, "").toUpperCase();
    return A.n === B.n && A.d === B.d && (A.sp || 0) === (B.sp || 0);
  }
  function rebarDetail(r) {
    const P = S.purposes[r.purpose] || {};
    if (!P.size) return detailRow(r, NC);
    const k = memberKind(r, S.sheet.byId.get(r.member)), [rows0, cols] = rebarLayout(k), rb = r.rebar || {}, d = designOf(r);
    const rows = rows0.filter((x) => x !== "주근배치" && (!/2$/.test(x) || cols.some((c) => rb[`${x}|${c}`])));
    const g = el("div", { class: "rb-tbl", style: `grid-template-columns: 52px repeat(${cols.length}, minmax(96px, 1fr))` });
    g.append(el("div", { class: "h" }, ""), ...cols.map((c) => el("div", { class: "h" }, COLS_KO[c] || c)));
    let anyDiff = false, any = false;
    for (const rk of rows) {
      g.append(el("div", { class: "r" }, ROW_KO[rk] || rk));
      for (const c of cols) {
        const v = rb[`${rk}|${c}`] || "", dv = /2$/.test(rk) ? "" : designVal(d, rk, c), diff = !!(v && dv && !sameBar(v, dv));
        if (v) any = true; if (diff) anyDiff = true;
        g.append(el("div", { class: "v" + (diff ? " diff" : "") + (v ? "" : " none") }, v || (dv ? "" : "-"), dv && (diff || !v) ? el("small", {}, `설계 ${dv}`) : ""));
      }
    }
    const info = [r.inspector, r.date, (r.photos || []).length ? `사진 ${r.photos.length}` : "", r.memo].filter(Boolean).join(" · ");
    return el("tr", { class: "detail-row rb-detail" }, el("td", { colspan: String(NC) },
      el("div", { class: "rb-head" }, el("b", {}, "배근"), d ? el("small", {}, `일람표 ${d.code || d.name || ""} ${schedSize(d)}`) : el("small", {}, "일람표 없음 — 비교 안 함"),
        anyDiff ? el("span", { class: "rb-warn" }, "일람표와 다름") : ""),
      any || d ? el("div", { class: "rb-scroll" }, g) : el("div", { class: "small" }, "철근 입력 없음 — 수정 › 철근에서 입력"),
      info ? el("small", { class: "rb-info" }, info) : ""));
  }

  // ------------------------------------------------------------------ 다른 층 일람 → 이 층에 복사 / 이 층으로 바꾸기
  function otherMenu(s) {
    const e = s.sched, cur = sheetStory(); if (!e || !cur) return;
    const L = s.stories || [], nc = cur + String(e.name || codeOf(e.code)).toUpperCase();
    sheet((b) => {
      const close = () => $("#modal").classList.remove("show");
      b.append(el("h3", {}, `${e.code || e.name} · ${KG_KO[s.kg] || ""}`),
        el("p", { class: "small" }, `지금 적용 층: ${L.length ? L.map(stLab).join(", ") : "미표기"} → ${stLab(cur)} 일람 '${nc}'`),
        el("button", { class: "bigbtn", onclick: () => { close(); schedEdit("copy", e, cur, nc); } }, `📋 ${stLab(cur)}에 일람 복사`),
        el("button", { class: "bigbtn", onclick: () => { close(); schedEdit("move", e, cur, nc); } }, `↪ ${stLab(cur)}로 일람 바꾸기`),
        el("div", { class: "btns" },
          el("button", { class: "b gray", onclick: () => { close(); if ((e.pos || []).length) showRebar(e); } }, "🔩 배근보기"),
          el("button", { class: "b gray", onclick: () => { close(); showDwg(e, s); } }, "📄 일람표 도면"),
          el("span", { class: "sp" }), el("button", { class: "b ok", onclick: close }, "닫기")));
    });
  }
  function schedEdit(op, e, cur, nc, newName) {
    const L = S.sched || [];
    if (L.some((x) => x !== e && String(x.code || "").toUpperCase() === nc && x.src !== "section")) { toast(`${nc} 일람이 이미 있습니다`, 2500); return false; }
    const old = e.code;
    if (op === "copy") { const ne = JSON.parse(JSON.stringify(e)); ne.code = nc; ne.story = cur; ne.copiedFrom = old; if (newName) ne.name = newName;
      for (const k of ["loc"]) delete ne[k]; L.push(ne); }
    else { e.code = nc; e.story = cur; }
    let eds = []; try { eds = JSON.parse((S.meta && S.meta.sched_edits) || "[]"); } catch (er) { eds = []; }
    eds.push({ op, code: old, name: e.name, kind: e.kind, story: cur, new: nc, newname: newName || "", by: typeof inspector === "function" ? inspector() : "", at: new Date().toISOString() });
    saveMeta("sched_edits", JSON.stringify(eds));                // PC 로 들여오면 프로젝트 일람표에 반영 (sync.apply_sched_edits)
    saveMeta("schedule", JSON.stringify(L));
    toast(op === "copy" ? `${old} → ${nc} 복사 (${stLab(cur) || "층 미표기"})` : `${old} → ${nc} (${stLab(cur)}로 바꿈)`, 2200);
    renderList();
    return true;
  }
  // ---- 부재 복사: 층·이름을 바꿔 새 일람으로 등록 (길게 누르기) → PC 로 들여오면 프로젝트 일람표에도
  function copyAs(e, after) {
    if (!e) return;
    overlay((b, close) => {
      const st = el("input", { type: "text", class: "sk-input", value: sheetStory() || e.story || "", placeholder: "층 (예: 1 · -1 · R · 2~5)" });
      const nm = el("input", { type: "text", class: "sk-input", value: String(e.name || codeOf(e.code) || "").toUpperCase(), placeholder: "이름 (예: G1, 2B3)" });
      const pv = el("div", { class: "small" }, "");
      const codeOfNew = () => { const s0 = st.value.trim().toUpperCase().replace(/\s/g, "").replace("~", "-").replace(/^B(\d)/, "-$1"); return s0 + nm.value.trim().toUpperCase().replace(/\s/g, ""); };
      const upd = () => { pv.textContent = `새 일람: ${codeOfNew() || "-"}  (${e.code || e.name} 배근·크기·캡쳐본 그대로)`; };
      st.oninput = nm.oninput = upd; upd();
      const ok = () => {
        const n = nm.value.trim().toUpperCase().replace(/\s/g, ""), stv = st.value.trim().toUpperCase().replace(/\s/g, "").replace(/^B(\d)/, "-$1");
        if (!n) { toast("이름을 적으세요"); return; }
        if (schedEdit("copy", e, stv, codeOfNew(), n) !== false) { close(); if (after) after(); }
      };
      b.append(el("h3", {}, `부재 복사 — ${e.code || e.name}`), el("div", { class: "sk-numrow" }, el("span", { class: "sk-lab" }, "층"), st),
        el("div", { class: "sk-numrow" }, el("span", { class: "sk-lab" }, "이름"), nm), pv,
        el("div", { class: "btns" }, el("span", { class: "sp" }), el("button", { class: "b gray", onclick: close }, "취소"), el("button", { class: "b ok", onclick: ok }, "복사해서 등록")));
      setTimeout(() => nm.focus(), 60);
    });
  }

  // ------------------------------------------------------------------ 일람표: 길게 누르기 메뉴
  function secMenu(s) {
    const e = s.sched;
    sheet((b) => {
      b.append(el("h3", {}, `${s.code} · ${KG_KO[s.kg] || ""}`),
        el("p", { class: "small" }, [schedSize(e) || s.size, e ? schedRebar(e) : "일람표 없음"].filter(Boolean).join("  ·  ")),
        el("div", { class: "sec-menu" },
          el("button", { class: "bigbtn", onclick: () => { if (!e || !(e.pos || []).length) { toast("일람표 배근이 없습니다"); return; } showRebar(e); } }, "🔩 배근보기"),
          el("button", { class: "bigbtn", onclick: () => showDwg(e, s) }, "📄 일람표 도면 보기"),
          e ? el("button", { class: "bigbtn", onclick: () => { $("#modal").classList.remove("show"); copyAs(e); } }, "📋 부재 복사 (층·이름 바꿔 등록)") : "",
          e ? el("button", { class: "bigbtn ghost", onclick: () => { $("#modal").classList.remove("show"); useSched(e); } }, S.edit ? "📋 이 기록에 설계값 연결" : "✎ 이 단면으로 그리기") : ""),
        el("button", { class: "bigbtn ghost", onclick: () => $("#modal").classList.remove("show") }, "닫기"));
    });
  }
  // ---- 배근보기: 단면 그림 (양단부 · 중앙부 …)
  const AREA = { 10: 71.3, 13: 126.7, 16: 198.6, 19: 286.5, 22: 387.1, 25: 506.7, 29: 642.4, 32: 794.2, 35: 956.6 };
  function bars(t) {                               // '4-D22' · '4/2-D22' · '3-D22+2-D19' → [{n1, n2, d}]
    const out = [];
    for (const m of String(t || "").toUpperCase().matchAll(/(\d+)(?:\/(\d+))?\s*-\s*[A-Z]*D(\d{2})/g)) out.push({ n1: +m[1], n2: m[2] ? +m[2] : 0, d: +m[3] });
    return out;
  }
  const asOf = (t) => Math.round(bars(t).reduce((a, x) => a + (x.n1 + x.n2) * (AREA[x.d] || Math.PI * x.d * x.d / 4), 0));
  function drawSec(c, e, p) {
    const W = c.width, H = c.height, g = c.getContext("2d"), col = e.kind === "column";
    const b = +(p.b || e.b) || 400, h = +(p.h || e.h) || (col ? b : 600);
    const k = Math.min((W - 70) / b, (H - 70) / h), x0 = (W - b * k) / 2 + 12, y0 = (H - h * k) / 2 + 6, bw = b * k, bh = h * k;
    g.clearRect(0, 0, W, H); g.lineWidth = 1.4; g.strokeStyle = "#111"; g.fillStyle = "#111";
    if (!col) { g.setLineDash([4, 3]); g.strokeStyle = "#64748b"; g.beginPath(); g.moveTo(x0 - 26, y0); g.lineTo(x0, y0); g.moveTo(x0 + bw, y0); g.lineTo(x0 + bw + 26, y0);
      g.moveTo(x0 - 26, y0 + 14); g.lineTo(x0, y0 + 14); g.moveTo(x0 + bw, y0 + 14); g.lineTo(x0 + bw + 26, y0 + 14); g.stroke(); g.setLineDash([]); g.strokeStyle = "#111"; }
    g.strokeRect(x0, y0, bw, bh);
    const cv = 40 * k, sr = Math.max(2.5, 4), cc = "#ea580c";
    g.strokeStyle = cc; g.lineWidth = 1.8; g.beginPath(); g.roundRect ? g.roundRect(x0 + cv, y0 + cv, bw - 2 * cv, bh - 2 * cv, 4) : g.rect(x0 + cv, y0 + cv, bw - 2 * cv, bh - 2 * cv); g.stroke();
    g.beginPath(); g.moveTo(x0 + cv + 2, y0 + cv + 2); g.lineTo(x0 + cv + 12, y0 + cv + 12); g.moveTo(x0 + bw - cv - 2, y0 + cv + 2); g.lineTo(x0 + bw - cv - 12, y0 + cv + 12); g.stroke();
    const dots = (n, y, dy) => { if (!n) return; const xa = x0 + cv + sr + 3, xb = x0 + bw - cv - sr - 3;
      for (let i = 0; i < n; i++) { const x = n === 1 ? (xa + xb) / 2 : xa + (xb - xa) * i / (n - 1); g.beginPath(); g.arc(x, y + (dy || 0), sr, 0, 7); g.fill(); } };
    g.fillStyle = cc;
    if (col) {
      const bs = bars(p.main), n = bs.reduce((a, x) => a + x.n1 + x.n2, 0);
      const xa = x0 + cv + sr + 3, xb = x0 + bw - cv - sr - 3, ya = y0 + cv + sr + 3, yb = y0 + bh - cv - sr - 3;
      const per = Math.max(4, n), sides = [[xa, ya, xb, ya], [xb, ya, xb, yb], [xb, yb, xa, yb], [xa, yb, xa, ya]];
      const L = 2 * (xb - xa) + 2 * (yb - ya);
      for (let i = 0; i < per; i++) { let t = (i / per) * L; for (const [ax, ay, bx, by] of sides) { const l = Math.hypot(bx - ax, by - ay); if (t <= l) { g.beginPath(); g.arc(ax + (bx - ax) * t / l, ay + (by - ay) * t / l, sr, 0, 7); g.fill(); break; } t -= l; } }
    } else {
      const T = bars(p.top), B = bars(p.bot), tn1 = T.reduce((a, x) => a + x.n1, 0), tn2 = T.reduce((a, x) => a + x.n2, 0), bn1 = B.reduce((a, x) => a + x.n1, 0), bn2 = B.reduce((a, x) => a + x.n2, 0);
      dots(tn1, y0 + cv + sr + 3); dots(tn2, y0 + cv + sr + 3, 2 * sr + 5); dots(bn1, y0 + bh - cv - sr - 3); dots(bn2, y0 + bh - cv - sr - 3, -(2 * sr + 5));
    }
    g.fillStyle = "#111"; g.strokeStyle = "#111"; g.lineWidth = 1; g.font = "11px sans-serif"; g.textAlign = "center";
    g.beginPath(); g.moveTo(x0, y0 - 16); g.lineTo(x0 + bw, y0 - 16); g.moveTo(x0, y0 - 20); g.lineTo(x0, y0 - 12); g.moveTo(x0 + bw, y0 - 20); g.lineTo(x0 + bw, y0 - 12); g.stroke();
    g.fillText(String(Math.round(b)), x0 + bw / 2, y0 - 20);
    g.beginPath(); g.moveTo(x0 - 16, y0); g.lineTo(x0 - 16, y0 + bh); g.moveTo(x0 - 20, y0); g.lineTo(x0 - 12, y0); g.moveTo(x0 - 20, y0 + bh); g.lineTo(x0 - 12, y0 + bh); g.stroke();
    g.save(); g.translate(x0 - 21, y0 + bh / 2); g.rotate(-Math.PI / 2); g.fillText(String(Math.round(h)), 0, 0); g.restore();
  }
  function showRebar(e) {
    const ps = e.pos || [];
    sheet((b) => {
      const grid = el("div", { class: "rebar-pop" });
      for (const p of ps) {
        const c = el("canvas", { width: "190", height: "210" });
        const lines = e.kind === "column" ? [["주근", p.main], ["대근", p.hoop]] : e.kind === "wall" ? [["수직근", p.vert], ["수평근", p.horz]] : [["상부", p.top], ["하부", p.bot], ["늑근", p.stir]];
        grid.append(el("div", { class: "rp-cell" }, el("b", {}, p.pos === "단부" && ps.length === 2 ? "양단부" : p.pos === "중앙" ? "중앙부" : (p.pos || "단면")), c,
          ...lines.map(([t, v]) => el("div", { class: "rp-l" }, el("span", {}, t), " ", v || "-"))));
        requestAnimationFrame(() => drawSec(c, e, p));
      }
      const foot = [`B×H = ${Math.round(e.b || 0)}×${Math.round(e.h || 0)}`];
      if (e.kind !== "column" && e.kind !== "wall") for (const p of ps) foot.push(`${p.pos || ""}: As상 ${asOf(p.top)} / As하 ${asOf(p.bot)} mm²`);
      else if (e.kind === "column") foot.push(`주근 As ${asOf((ps[0] || {}).main)} mm²`);
      b.append(el("h3", {}, `${e.code || e.name} · ${KG_KO[e.kind === "masonry" ? "wall" : e.kind] || ""}`), grid,
        el("div", { class: "rp-foot" }, foot.join("\n")),
        el("button", { class: "bigbtn ghost", onclick: () => $("#modal").classList.remove("show") }, "닫기"));
    });
  }
  // ---- 일람표 도면 보기: 그 부재 칸 (PC 가 일람표 DXF 에서 잘라 넣은 선·글자)
  function showDwg(e, s) {
    if (e && window.SVW && (e.dwgf != null || e.dwg || e.aid != null)) { SVW.viewer(e); return; }     // 캡쳐본 보기 (인식 · 위치 맞추기 · 스케치) — schedview.js
    const d = e && e.dwg;
    sheet((b) => {
      b.append(el("h3", {}, `${(e && (e.code || e.name)) || s.code} · 일람표 도면${e && e.file ? " — " + e.file : ""}`));
      if (!d) {
        b.append(el("p", { class: "small" }, "이 부재의 일람표 도면 정보가 없습니다. PC 에서 일람표 DXF 를 (다시) 가져온 뒤 휴대폰으로 내보내면 그 부재 칸이 여기에 나옵니다."),
          el("button", { class: "bigbtn ghost", onclick: () => $("#modal").classList.remove("show") }, "닫기"));
        return;
      }
      const wrap = el("div", { class: "dwg-wrap" }), c = el("canvas", {}); wrap.append(c);
      const v = { k: 1, ox: 0, oy: 0 };
      const paint = () => {
        const W = wrap.clientWidth || 320, H = Math.round(Math.min(window.innerHeight * 0.6, W * d.h / d.w + 8));
        const dpr = window.devicePixelRatio || 1; c.width = W * dpr; c.height = H * dpr; c.style.width = W + "px"; c.style.height = H + "px";
        const g = c.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.fillStyle = "#fff"; g.fillRect(0, 0, W, H);
        const k0 = Math.min((W - 8) / d.w, (H - 8) / d.h), k = k0 * v.k, ox = (W - d.w * k) / 2 + v.ox, oy = (H + d.h * k) / 2 + v.oy;
        const X = (x) => ox + x * k, Y = (y) => oy - y * k;
        g.strokeStyle = "#1f2937"; g.lineWidth = 0.8; g.beginPath();
        for (let i = 0; i + 3 < d.l.length; i += 4) { g.moveTo(X(d.l[i]), Y(d.l[i + 1])); g.lineTo(X(d.l[i + 2]), Y(d.l[i + 3])); }
        g.stroke();
        g.fillStyle = "#ea580c"; for (const [x, y, r] of d.c || []) { g.beginPath(); g.arc(X(x), Y(y), Math.max(1.5, r * k), 0, 7); g.fill(); }
        g.fillStyle = "#111";
        for (const [t, x, y, hh, rot, al] of d.t || []) {
          const fs = hh * k; if (fs < 4) continue;
          g.save(); g.translate(X(x), Y(y)); if (rot) g.rotate(-rot * Math.PI / 180);
          g.font = `${fs.toFixed(1)}px sans-serif`; g.textAlign = al === "c" ? "center" : al === "r" ? "right" : "left"; g.textBaseline = al === "c" ? "middle" : "alphabetic";
          g.fillText(t, 0, 0); g.restore();
        }
      };
      let drag = null;
      c.addEventListener("pointerdown", (ev) => { drag = [ev.clientX, ev.clientY, v.ox, v.oy]; c.setPointerCapture(ev.pointerId); });
      c.addEventListener("pointermove", (ev) => { if (!drag) return; v.ox = drag[2] + ev.clientX - drag[0]; v.oy = drag[3] + ev.clientY - drag[1]; paint(); });
      c.addEventListener("pointerup", () => { drag = null; });
      c.addEventListener("wheel", (ev) => { ev.preventDefault(); v.k = Math.max(0.5, Math.min(8, v.k * (ev.deltaY < 0 ? 1.2 : 1 / 1.2))); paint(); }, { passive: false });
      b.append(wrap, el("div", { class: "btns" },
        el("button", { class: "b gray", onclick: () => { v.k = Math.min(8, v.k * 1.4); paint(); } }, "＋"),
        el("button", { class: "b gray", onclick: () => { v.k = Math.max(0.5, v.k / 1.4); paint(); } }, "－"),
        el("button", { class: "b gray", onclick: () => { v.k = 1; v.ox = v.oy = 0; paint(); } }, "⛶"),
        el("span", { class: "sp" }), el("button", { class: "b ok", onclick: () => $("#modal").classList.remove("show") }, "닫기")));
      requestAnimationFrame(paint);
    });
  }

  window.TR = { storyList, sheetStory, drawSec, copyAs, render, build, codeOf, kindOfCode, schedFor, showRebar, showDwg, secMenu, st };
  try { if (S.db) renderList(); } catch (e) { console.error(e); }
})();
