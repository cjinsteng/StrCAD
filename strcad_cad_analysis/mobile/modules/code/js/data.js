// 기준확인 — 데이터 (data/*.json 읽기 · 분류 · 허가일로 판 찾기 · 검색)
//   catalog.json : 현행 기준 목록   {items:[{id:"KDS 14 20 52", t, n:이름, v:판 연도, u:수정일, g:[분류 경로]}]}
//   history-<종류>.json : 제·개정 연혁 (KDS · KCS 는 처음에, 전문시방서는 필요할 때 읽음) {codes:{"KDS 14 20 52":[[날짜, 판 이름, 제정|개정|폐지, 주요내용, 관련단체], …]}}
//   legacy.json  : 코드화 이전 기준 {items:[{id, n:제목, k:설계기준|표준시방서, y:연도, org, toc:목차}]}
//   만드는 법: tools/build_data.py
"use strict";
window.CD = (function () {
  const D = { cat: [], byId: {}, hist: {}, legacy: [], evalIdx: [], ready: null, histLoaded: {} };

  // 4분류 (색은 style.css 의 --c-<key>)
  const CATS = [
    { key: "kds", name: "설계기준", sub: "KDS 전체 + 코드화 이전 과거 기준" },
    { key: "kcs", name: "시방서", sub: "표준시방서 KCS · 전문시방서" },
    { key: "law", name: "건축법령", sub: "건축법 · 시행령 · 구조기준 규칙" },
    { key: "eval", name: "내진성능평가", sub: "기존 건축물 평가 기준 · 요령" },
  ];
  // 허가일로 찾기 결과를 묶는 무리 (앞에서부터 처음 맞는 것)
  const FAMILY = [
    { re: /^KDS 41/, name: "건축구조기준 (KDS 41)", cat: "kds" },
    { re: /^KDS 14 20/, name: "콘크리트구조 (KDS 14 20)", cat: "kds" },
    { re: /^KDS 14 3/, name: "강구조 (KDS 14 30 · 31)", cat: "kds" },
    { re: /^KDS 1[47]/, name: "구조 · 내진 공통 (KDS 14 · 17)", cat: "kds" },
    { re: /^KCS 14 20/, name: "콘크리트공사 (KCS 14 20)", cat: "kcs" },
    { re: /^KCS 14 3/, name: "강구조공사 (KCS 14 31)", cat: "kcs" },
    { re: /^KCS 41 30/, name: "건축 콘크리트공사 (KCS 41 30)", cat: "kcs" },
    { re: /^KCS 41 31/, name: "건축 강구조공사 (KCS 41 31)", cat: "kcs" },
  ];
  // 시방서 종류 (codeType) — 표준시방서 + 기관별 전문시방서
  const TYPES = [
    { t: "KCS", name: "표준시방서", org: "국토교통부 (KCS)" },
    { t: "SMCS", name: "서울특별시", org: "서울특별시 전문시방서" },
    { t: "LHCS", name: "LH", org: "한국토지주택공사 전문시방서" },
    { t: "EXCS", name: "도로공사", org: "한국도로공사 전문시방서" },
    { t: "KWCS", name: "수자원공사", org: "한국수자원공사 전문시방서" },
    { t: "KRCCS", name: "KRCCS", org: "전문시방서 (KRCCS)" },
    { t: "KRACS", name: "KRACS", org: "전문시방서 (KRACS · 철도건설)" },
    { t: "NHCS", name: "NHCS", org: "전문시방서 (NHCS)" },
  ];
  // 내진성능평가 분류에 보이는 기준 (현행 목록에 있는 것) + 아직 자료가 없는 것
  const EVAL_CODES = ["KDS 14 20 90", "KDS 17 10 00", "KDS 41 17 00", "KDS 14 20 80", "KDS 14 31 60"];
  // 앱 안에 넣은 자료(data/eval/index.json — tools/build_eval.py) 말고 아직 없는 것
  const EVAL_DOCS = [
    { n: "기존 건축물 내진성능 평가요령 (본문)", org: "국토교통부 · 국토안전관리원", note: "PDF 를 가져오면 여기서 바로 봅니다." },
  ];
  // 건축법령 — 법령 본문 · 연혁은 국가법령정보 공동활용 자료를 받으면 넣음 (지금은 목록 · 안내만)
  const LAWS = [
    { n: "건축법", what: "구조내력(제48조) · 건축물 내진등급 · 구조안전 확인", q: "건축법" },
    { n: "건축법 시행령", what: "구조안전 확인 대상(제32조) · 구조기술사 협력 대상(제91조의3)", q: "건축법시행령" },
    { n: "건축물의 구조기준 등에 관한 규칙", what: "구조설계 방법 · 구조안전 확인서 · 건축구조기준 위임", q: "건축물의구조기준등에관한규칙" },
    { n: "건축물의 설계도서 작성기준", what: "구조계산서 · 구조도면 작성 (고시)", q: "건축물의설계도서작성기준" },
    { n: "지진 · 화산재해대책법", what: "내진설계 대상 시설 · 기존 시설물 내진보강", q: "지진화산재해대책법" },
    { n: "시설물의 안전 및 유지관리에 관한 특별법", what: "정밀안전진단 · 성능평가 (내진성능평가 포함)", q: "시설물의안전및유지관리에관한특별법" },
  ];

  const catOf = (id) => (id.startsWith("KDS") ? "kds" : "kcs");
  const typeOf = (id) => id.split(" ")[0];
  const famOf = (id) => FAMILY.find((f) => f.re.test(id)) || { name: "기타", cat: catOf(id) };

  function load() {
    const J = (n) => fetch(`data/${n}.json`).then((r) => r.json());
    if (!D.ready) D.ready = Promise.all([J("catalog"), J("history-KDS"), J("history-KCS"), J("legacy"), J("eval/index").catch(() => [])])
      .then(([c, h1, h2, l, ev]) => {
        D.cat = c.items; D.hist = Object.assign({}, h1.codes, h2.codes); D.legacy = l.items; D.meta = c.meta; D.evalIdx = ev;
        D.histLoaded = { KDS: true, KCS: true };
        for (const r of D.cat) D.byId[r.id] = r;
        // 연혁에는 있지만 지금 목록에 없는 옛 번호도 보이게
        for (const id of Object.keys(D.hist)) if (!D.byId[id]) { const r = { id, t: id.slice(0, 3), n: "(지금 목록에 없음 — 번호 변경 또는 폐지)", v: "", u: "", g: ["옛 번호"], old: true }; D.cat.push(r); D.byId[id] = r; }
        return D;
      });
    return D.ready;
  }
  // 전문시방서 연혁은 그 종류를 열 때 읽기
  async function loadHist(t) {
    if (D.histLoaded[t]) return;
    D.histLoaded[t] = true;
    try {
      const h = await fetch(`data/history-${t}.json`).then((r) => r.json());
      Object.assign(D.hist, h.codes);
      for (const id of Object.keys(h.codes)) if (!D.byId[id]) { const r = { id, t, n: "(지금 목록에 없음 — 번호 변경 또는 폐지)", v: "", u: "", g: ["옛 번호"], old: true }; D.cat.push(r); D.byId[id] = r; }
    } catch (e) { console.warn(e); }
  }
  // 앱 안 내진평가 자료 (글 · 조항) — 열 때 읽기
  const evalCache = {};
  function loadEval(id) { if (!evalCache[id]) evalCache[id] = fetch(`data/eval/${id}.json`).then((r) => r.json()).then((d) => Object.assign(d, { id: "ev:" + id, kind: "builtin", cat: "eval", code: "" })); return evalCache[id]; }
  const loadAllEval = () => Promise.all(D.evalIdx.map((x) => loadEval(x.id)));

  // 판 이름 보기 좋게: "KDS 14 20 52 : 2022" 그대로, 옛 기준은 "콘크리트구조설계기준 (2007.10)"
  function edName(row) {
    const [d, n] = row;
    if (/^(KDS|KCS)\s/.test(n)) return n.replace(/\s*:\s*/, " : ");
    return `${n} (${d.slice(0, 7).replace("-", ".")})`;
  }
  const eds = (id) => D.hist[id] || [];

  // 날짜(YYYY-MM-DD) 에 시행 중이던 판: 그 날짜 이전 마지막 제·개정
  function editionAt(id, date) {
    const e = eds(id); let at = -1;
    for (let i = 0; i < e.length; i++) if (e[i][0] <= date) at = i;
    return { idx: at, row: at >= 0 ? e[at] : null, next: e[at + 1] || null, list: e };
  }

  // 허가일로 찾기: 무리마다 그때 판을 묶어서 [{fam, groups:[{name, date, codes:[], next}]}]
  function lookup(date) {
    const out = new Map();
    for (const r of D.cat) {
      if (!D.hist[r.id]) continue;
      const f = famOf(r.id); if (!f.re) continue;           // 허가일 찾기는 건축 구조 관련 무리만
      const a = editionAt(r.id, date);
      if (!out.has(f.name)) out.set(f.name, { fam: f, groups: new Map(), none: [] });
      const F = out.get(f.name);
      if (!a.row) { F.none.push(r.id); continue; }
      const key = edName(a.row).replace(/^(KDS|KCS) [\d ]+ : /, "코드 : ");   // 코드화 뒤는 연도끼리 묶음
      if (!F.groups.has(key)) F.groups.set(key, { name: edName(a.row), date: a.row[0], codes: [], next: a.next, codified: /^(KDS|KCS)/.test(a.row[1]) });
      const G = F.groups.get(key); G.codes.push(r.id);
      if (a.next && (!G.next || a.next[0] < G.next[0])) G.next = a.next;
    }
    const ord = (F) => FAMILY.indexOf(F.fam) < 0 ? 99 : FAMILY.indexOf(F.fam);
    return [...out.values()].sort((a, b) => ord(a) - ord(b)).map((F) => ({ fam: F.fam, none: F.none, groups: [...F.groups.values()].sort((a, b) => b.codes.length - a.codes.length) }));
  }

  // 옛 기준 이름 → 과거 기준(legacy) 목차 찾기 (같은 무리 · 같은 연도)
  function legacyFor(edRow) {
    if (!edRow) return null;
    const n = edRow[1].replace(/\s/g, ""), y = +edRow[0].slice(0, 4);
    const key = /콘크리트구조/.test(n) ? /콘크리트\s?구조/ : /건축구조/.test(n) ? /건축\s?구조/ : /강구조/.test(n) ? /강구조\s?설계/ : /콘크리트표준시방서/.test(n) ? /콘크리트 표준시방서/ : /강구조공사/.test(n) ? /강구조공사/ : /건축공사표준시방서/.test(n) ? /건축공사 표준시방서/ : null;
    if (!key) return null;
    return D.legacy.find((l) => key.test(l.n) && l.y === y && l.toc) || D.legacy.find((l) => key.test(l.n) && l.y === y) || null;
  }

  // ── 검색 ─────────────────────────────────────────
  const norm = (s) => (s || "").toLowerCase().replace(/\s+/g, "");
  function search(q, docs) {
    const qs = q.trim().split(/\s+/).filter(Boolean).map(norm);
    if (!qs.length) return [];
    // 숫자만 6자리(142052) 는 코드 번호로
    const hit = (s) => { const t = norm(s); return qs.every((w) => t.includes(w)); };
    const res = [];
    for (const r of D.cat) if (hit(`${r.id} ${r.n} ${(r.g || []).join(" ")}`)) res.push({ type: "code", id: r.id, title: `${r.id} ${r.n}`, sub: (r.g || []).join(" › "), cat: catOf(r.id) });
    const seenH = new Set();
    for (const [id, rows] of Object.entries(D.hist)) for (const row of rows) {
      const key = row[0] + row[3]; if (seenH.has(key)) continue;
      if (hit(`${row[1]} ${row[3]}`)) { seenH.add(key); res.push({ type: "hist", id, title: `${edName(row)} — ${row[2]}`, sub: row[3], cat: catOf(id), date: row[0] }); }
    }
    for (const l of D.legacy) {
      if (hit(l.n)) { res.push({ type: "legacy", id: l.id, title: l.n, sub: `${l.k} · ${l.y}`, cat: l.k === "설계기준" ? "kds" : "kcs" }); continue; }
      const lines = l.toc.split("\n").filter((x) => hit(x));
      for (const x of lines.slice(0, 3)) res.push({ type: "legacy", id: l.id, title: x.trim(), sub: l.n, cat: l.k === "설계기준" ? "kds" : "kcs", line: x.trim() });
    }
    for (const d of docs || []) (d.pages || []).forEach((p, i) => {
      if (!hit(p)) return;
      const k = norm(p).indexOf(qs[0]); // 대략 위치로 앞뒤 글 자르기
      const raw = p.replace(/\s+/g, " "); const at = Math.max(0, Math.round(k * raw.length / Math.max(1, norm(p).length)) - 30);
      res.push({ type: "doc", id: d.id, page: i + 1, title: `${d.code || d.name} · ${d.kind === "api" ? (d.items[i].lb + " " + d.items[i].t).trim() : (i + 1) + "쪽"}`, sub: raw.slice(at, at + 110), cat: d.cat || catOf(d.code || "KDS") });
    });
    // 목차 쪽(점선이 많은 쪽)은 뒤로
    const toc = (r) => (r.type === "doc" && /[·…]{8,}/.test(r.sub) ? 1 : 0);
    return res.map((r, i) => [r, i]).sort((a, b) => toc(a[0]) - toc(b[0]) || a[1] - b[1]).map((x) => x[0]);
  }

  return { D, CATS, FAMILY, TYPES, EVAL_CODES, EVAL_DOCS, LAWS, load, loadHist, loadEval, loadAllEval, typeOf, eds, edName, editionAt, lookup, legacyFor, search, catOf, famOf };
})();
