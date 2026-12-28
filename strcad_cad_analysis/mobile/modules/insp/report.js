// StrCAD 정기점검 › 최종 제출 보고서의 내용과 쪽 나누기 (미리보기 · 한글 · 워드가 모두 이것을 씀)
//   REPORT.build(D) → {title, short, pages: [[덩어리, …], …], imgs: [사진 …]}      D 는 photo.js 의 data() 가 만듦
//   순서는 「건설공사 안전관리 업무수행 지침」 별표 4 의 정기안전점검 보고서 목차
//   덩어리 = {k:"p", s 글자 모양, x 글} · {k:"g", h 빈 자리 mm} · {k:"t", W 칸 너비 mm, rows [{c:[칸], go 누르면 고칠 것, at [보고서 이동] 이 찾아올 자리}], head 제목 줄, line 테두리}
//   칸     = {x 글, s 글자 모양, bg 회색 바탕, img 사진, h 높이 mm}      claim.js 만 씀: cs 가로로 합침 · rs 세로로 두 줄 합침 · sk 합쳐진 자리(up = 위 칸에) · ln 아래 줄만 · thin 여백 좁게 · one 늘 한 줄
//   고칠 곳: 글자 크기 · 색 = ST,  쪽 여백 = PAGE,  사진 칸 높이(가장 작게, 가장 크게) = PH,  글 = build()
"use strict";

const REPORT = (() => {
  const PAGE = { w: 210, h: 297, side: 20, top: 25, bottom: 23, head: 12 }, TW = PAGE.w - PAGE.side * 2, FULL = PAGE.h - PAGE.top - PAGE.bottom - 11;   // mm. 11 = 글꼴이 달라도 넘치지 않게 남기는 자리
  // 사진 칸 높이 [가장 작게, 가장 크게]: 가로 · 세로(서류) 두 장씩, 한 줄에 석 장일 때, 위치도 · 전경, 조치 전후, 목차 줄. 이 안에서 쪽의 빈 자리가 가장 적게 저절로 정함
  const PH = { wide: [46, 62], tall: [86, 118], wide3: [38, 44], tall3: [68, 80], view: [88, 108], act: [44, 62], toc: [5.6, 8.4] }, LINE = 1.6, CELL = 2.6, PT = 0.3528;                          // 사진 칸 높이 (가로 · 세로 사진 · 전경) · 줄 간격 · 칸 위아래 여백
  const NAVY = "#1F3A5F", RED = "#B42318", GRAY = "#5B6675", HEAD = "#EAF0F7", BLANK = "○○○○";
  // 글자 모양: [크기 pt, 굵게, 색, 맞춤, 위 간격 mm, 아래 간격 mm]
  const ST = {
    body: [11, 0, "", "LEFT", 0, 2], list: [11, 0, "", "LEFT", 0, 1], h1: [18, 1, NAVY, "LEFT", 0, 4], h2: [13, 1, "", "LEFT", 4, 2], h3: [12, 1, "", "LEFT", 3, 1.5],
    title: [28, 1, NAVY, "CENTER", 5, 5], name: [18, 1, "", "CENTER", 0, 0], big: [15, 1, "", "CENTER", 0, 0], mid: [13, 0, "", "CENTER", 0, 0], to: [14, 1, "", "LEFT", 0, 6], small: [9.5, 0, GRAY, "LEFT", 0, 0],
    th: [10, 1, "", "CENTER", 0, 0], td: [10, 0, "", "LEFT", 0, 0], tc: [10, 0, "", "CENTER", 0, 0], tb: [10, 1, "", "CENTER", 0, 0], bad: [10, 1, RED, "CENTER", 0, 0], ph: [10, 0, GRAY, "CENTER", 0, 0], toc1: [10, 1, "", "LEFT", 0, 0], toc2: [9.5, 0, "", "LEFT", 0, 0], tocn: [9.5, 0, "", "RIGHT", 0, 0], gap: [5, 0, "", "LEFT", 0, 0],
  };

  // ------------------------------------------------------------------ 높이 어림 (mm)
  const em = (c) => (c > "\u2e7f" || c === "○" ? 1 : c === " " ? 0.36 : /[A-Z0-9mw%]/.test(c) ? 0.64 : 0.5);
  const seen = new Map();                                                                                     // 같은 글은 다시 재지 않음 (쪽 나누기를 여러 번 해 보므로)
  function wraps(t, w, pt) { const key = `${w}|${pt}|${t}`, was = seen.get(key); if (was) return was; let n = 0; for (const l of String(t || "").split("\n")) { const u = pt * PT; let x = 0, k = 1; for (const word of l.split(/(?<= )/)) { const a = [...word].reduce((s, c) => s + em(c) * u, 0); if (x + a > w && x) { k++; x = 0; } if (a > w) { k += Math.floor(a / w); x = a % w; } else x += a; } n += k; } if (seen.size > 3000) seen.clear(); seen.set(key, n); return n; }
  const cellH = (c, w) => Math.max(c.h || 0, c.img ? 0 : (c.one ? 1 : wraps(c.x, w - (c.thin ? 1.6 : 4), ST[c.s || "td"][0])) * ST[c.s || "td"][0] * PT * LINE) + CELL;
  const rowH = (r, W) => Math.max(...r.c.map((c, i) => cellH(c, c.cs ? W.slice(i, i + c.cs).reduce((a, w) => a + w, 0) : W[i])));
  const high = (b) => (b.k === "g" ? b.h : b.k === "p" ? wraps(b.x, TW, ST[b.s][0]) * ST[b.s][0] * PT * LINE + ST[b.s][4] + ST[b.s][5] : b.rows.reduce((s, r) => s + rowH(r, b.W), 0) + 1);

  // ------------------------------------------------------------------ 쪽 나누기: brk 1 = 새 쪽부터, 2 = 자리가 넉넉하면(room mm, 보통 80) 이어서 · keep 다음 덩어리와 같은 쪽 · split 줄 사이에서 나눠도 됨 (줄의 with = 다음 줄과 함께)
  function lay(B) {
    const pages = []; let y = 0, cur = null; const turn = () => { cur = []; pages.push(cur); y = 0; }, put = (b, h) => { if (b.k === "g" && !cur.length && !b.top) return; cur.push(b); b.page = pages.length; y += h; };
    const sets = (b) => { const o = []; for (let i = b.head ? 1 : 0; i < b.rows.length; i++) { const g = [b.rows[i]]; while (b.rows[i].with && i + 1 < b.rows.length) g.push(b.rows[++i]); o.push(g); } return o; }, hs = (b, g) => g.reduce((s, r) => s + rowH(r, b.W), 0);
    turn();
    B.forEach((b, i) => {
      if (b.brk && cur.length) { if (b.brk === 1 || y + (b.room || 80) > FULL) turn(); else put({ k: "g", h: 9 }, 9); }
      const H = high(b), cut = b.k === "t" && (b.split || H > FULL), h0 = cut && b.head ? rowH(b.rows[0], b.W) : 0;
      let need = 0; for (let j = i; j < B.length; j++) { const c = B[j], last = !c.keep; if (c.k === "t" && (c.split || high(c) > FULL)) { need += (c.head ? rowH(c.rows[0], c.W) : 0) + hs(c, sets(c)[0] || []); break; } need += high(c); if (last) break; }
      if (y && y + need > FULL) turn();
      if (!cut) { put(b, H); return; }
      let part = null; for (const g of sets(b)) { const h = hs(b, g); if (part && y + h > FULL) { turn(); part = null; } if (!part) { part = Object.assign({}, b, { rows: b.head ? [b.rows[0]] : [] }); put(part, h0 + 1); } part.rows.push(...g); y += h; }
    });
    return pages;
  }
  // 사진 칸 높이를 바꿔 가며 쪽을 나눠 보고 빈 자리가 가장 적은 것을 고름. 쪽마다 남은 자리는 그 쪽의 사진 칸을 키워 채움
  function fit(B) {
    const FX = B.flatMap((b) => (b.k === "t" ? b.rows.filter((r) => r.fx) : [])), size = (r, h) => { for (const c of r.c) c.h = h; };
    const run = (a, b) => {
      for (const r of FX) { const [lo, hi] = PH[r.fx]; size(r, lo + (hi - lo) * (/^wide/.test(r.fx) ? a : /^tall/.test(r.fx) ? b : 0)); }
      const pages = lay(B); let bad = 0;
      pages.forEach((P, i) => {
        let left = FULL - P.reduce((s, x) => s + high(x), 0), L = P.flatMap((x) => (x.k === "t" ? x.rows.filter((r) => r.fx) : []));
        while (left > 0.5 && L.length) { const add = left / L.length; for (const r of L) { const h = Math.min(PH[r.fx][1], r.c[0].h + add); left -= h - r.c[0].h; size(r, h); } L = L.filter((r) => r.c[0].h < PH[r.fx][1] - 0.01); }
        if (i && i < pages.length - 1) bad += left * left;
      });
      return { pages, bad };
    };
    let best = null; const S = [0, 0.2, 0.4, 0.6, 0.8, 1]; for (const a of S) for (const b of S) { const { bad } = run(a, b); if (!best || bad < best.bad - 1) best = { bad, a, b }; }
    return run(best.a, best.b).pages;
  }

  // ------------------------------------------------------------------ 내용
  function build(D) {
    const B = [], V = (k) => (D.inf[k] || "").trim() || BLANK, add = (...a) => B.push(...a), p = (x, s, o) => Object.assign({ k: "p", s: s || "body", x }, o), g = (h) => ({ k: "g", h: h || 4 }), TOC = [];
    const h = (x, lv, o) => { const b = p(x, "h" + lv, Object.assign({ keep: 1 }, o)); TOC.push([x, lv, b]); return b; };
    const cell = (c, s) => (c && typeof c === "object" ? c : { x: String(c == null ? "" : c), s }), t = (W, head, rows, S, o) => Object.assign({ k: "t", W: W.map((w) => (w * TW) / W.reduce((a, c) => a + c, 0)), line: 1, head: head ? 1 : 0, rows: [...(head ? [{ c: head.map((x) => ({ x, s: "th", bg: 1 })) }] : []), ...rows.map((r) => { const R = r.c ? r : { c: r }; return Object.assign({}, R, { c: R.c.map((c, i) => cell(c, (S || [])[i] || "td")) }); })] }, o);
    const kv = (rows, W, o) => t(W || [32, 48, 32, 48], null, rows.map((r) => r.map((x, i) => (i % 2 ? x : { x, s: "th", bg: 1 }))), null, o);
    // 사진 칸: 두 장씩, 홀수면 마지막 줄만 석 장(빈칸이 남지 않게). 세로로 긴 사진(서류 캡쳐)이 있는 줄은 칸도 세로로 길게. 돌려주는 것 = 표 여러 개
    const isTall = (q) => q && q.h > q.w * 1.15, photos = (L, empty) => {
      const two = L.length === 1 ? 0 : L.length % 2 ? L.length - 3 : L.length;
      const grid = (Q, n) => { const rows = []; for (let i = 0; i < Q.length; i += n) { const q = Q.slice(i, i + n), fx = (q.some((x) => (x.img ? isTall(x.img) : x.tall)) ? "tall" : "wide") + (n === 3 ? 3 : ""); rows.push({ with: 1, fx, c: q.map((x) => ({ img: x.img, x: x.img ? "" : x.empty || empty, s: "ph", h: PH[fx][0], bg: x.img ? 0 : 1, go: x.go })) }, { c: q.map((x) => ({ x: n === 3 ? x.cap.replace(" (양호)", "") : x.cap, s: x.bad ? "bad" : "tb" })) }); } return t(Array(n).fill(1), null, rows, null, { split: 1 }); };
      return [...(two ? [grid(L.slice(0, two), 2)] : []), ...(two && two < L.length ? [g(2)] : []), ...(two < L.length ? [grid(L.slice(two), L.length - two)] : [])];
    };
    const one = (img, empty, go) => t([TW], null, [{ fx: "view", c: [{ img, x: img ? "" : empty, s: "ph", h: PH.view[0], bg: img ? 0 : 1, go, at: go }] }]);
    const C = D.checks, by = (r) => C.filter((x) => x.rate === r), bad = by("보완"), none = C.filter((x) => !x.rate), obj = D.obj, ymd = (d) => (d ? `${+d.slice(0, 4)}. ${+d.slice(5, 7)}. ${+d.slice(8)}.` : BLANK), kor = (d) => (d ? `${+d.slice(0, 4)}년 ${+d.slice(5, 7)}월 ${+d.slice(8)}일` : `${BLANK}년 ○월 ○일`), out = D.inf.date || "";

    // 표지 · 제출문 · 기술진
    add(g(45), p(D.site || BLANK, "name"), g(12), t([TW], null, [[{ x: "정기안전점검 보고서", s: "title", bg: 1, h: 26 }]]), g(12), p([obj, D.r && D.r + " 점검"].filter(Boolean).join("  "), "big"), g(70), p(out ? kor(out).replace(/ \d+일$/, "") : `${BLANK}년 ○월`, "mid"), g(16), p(D.org || BLANK, "name")); B[0].top = 1;
    add(h("제출문", 1, { brk: 1 }), g(8), p(`${D.con || BLANK} 대표이사 귀하`, "to"), p(`귀사와 계약한 「${D.site || BLANK} 정기안전점검 용역」 가운데 ${[obj, D.r].filter(Boolean).join(" ")} 정기안전점검을 마치고, 그 결과를 이 보고서로 제출합니다.`), p("이 점검은 「건설기술 진흥법」 제62조와 같은 법 시행령 제100조, 「건설공사 안전관리 업무수행 지침」에 따라 실시했습니다."), g(28), p(kor(out), "mid"), g(24),
      kv([["점검기관", D.org || BLANK], ["등록번호", V("orgNo")], ["주소", V("orgAddr")], ["대표자", `${V("ceo")}      (직인)`]], [46, 114]));
    add(h("참여기술진 명단", 1, { brk: 2, room: 30 }), t([30, 28, 46, 28, 28], ["구분", "성명", "자격", "담당", "서명"], [[{ x: "책임기술자", h: 11 }, D.lead || BLANK, V("licLead"), "총괄 · 검토", ""], ...D.men.map((n, i) => [{ x: "참여기술자", h: 11 }, n || BLANK, i ? BLANK : V("licAu"), i ? "현장조사" : "현장조사 · 작성", ""])], ["tc", "tc", "tc", "tc", "tc"]));
    // 목차 (쪽 번호는 쪽을 나눈 뒤에 채움)
    const toc = { k: "t", W: [TW - 16, 16], line: 0, rows: [] }; add(p("목차", "h1", { brk: 1, keep: 1 }), toc);
    add(h("점검대상물 위치도", 1, { brk: 1 }), one(D.map, "위치도 넣는 자리", "x-map"), g(6), h("점검대상물 전경사진", 1), one(D.view, "전경사진 넣는 자리", "x-view"));
    // 요약문
    const cnt = (L) => ["양호", "보완", "해당 없음"].map((r) => String(L.filter((x) => x.rate === r).length));
    add(h("정기안전점검 실시결과 요약문", 1, { brk: 1 }), p(D.con_("all").split("\n")[0]), kv([["공사명", D.site || BLANK, "시공자", D.con || BLANK], ["점검대상", obj, "점검일", ymd(D.act)], ["점검 시기", D.when || D.r || BLANK, "점검기관", D.org || BLANK]]), p("분야별 결과", "h3", { keep: 1 }),
      t([60, 25, 25, 25, 25], ["분야", "항목 수", "양호", "보완", "해당 없음"], [...D.secs.map((s) => [s.n, String(s.items.length), ...cnt(s.items)]), [{ x: "합계", s: "tb" }, ...[String(C.length), ...cnt(C)].map((x) => ({ x, s: "tb" }))]], ["td", "tc", "tc", "tc", "tc"]));
    if (bad.length) add(p("보완이 필요한 사항", "h3", { keep: 1 }), t([11, 53, 55, 51], ["번호", "항목", "확인된 상태", "조치 방법"], bad.map((x) => ({ go: x.id, c: [String(x.no), x.n, x.text, x.fix] })), ["tc"]));
    // 1장
    let k = 0; const H2 = (n, x, o) => h(`${n}.${++k} ${x}`, 2, o), F = D.F, MS = F.meas.filter(([a]) => (D.inf[a] || "").trim()), sp = F.spec.map(([a, l]) => [l, V(a)]), pr = []; for (let i = 0; i < sp.length; i += 2) pr.push([...sp[i], ...(sp[i + 1] || ["", ""])]);
    add(h("제1장 정기안전점검의 개요", 1, { brk: 2 }), H2(1, "점검대상물 개요"), kv([["공사명", D.site || BLANK, "공사 위치", V("addr")], ["발주자", V("client"), "시공자", D.con || BLANK], ["공사 기간", V("term"), "점검대상", obj], ...pr]),
      H2(1, "점검 목적과 근거"), p(F.why + (D.when ? ` 이번 점검 시기는 ${D.when}입니다.` : "")), p("· 「건설기술 진흥법」 제62조, 같은 법 시행령 제98조와 제100조", "list"), p("· 「건설공사 안전관리 업무수행 지침」 제21조, 제23조와 별표 1, 별표 4", "list"),
      H2(1, "점검 범위"), t([40, 120], ["구분", "점검 내용"], D.secs.map((s) => [{ x: s.n, s: "th", bg: 1 }, s.items.map((x) => x.n).join(", ")])),
      H2(1, "사용장비"), t([53, 54, 53], ["장비", "용도", "비고"], [["카메라", "외관 상태 기록", ""], ...MS.map((m) => [m[3], m[4], ""])]),
      H2(1, "점검 수행 일정"), t([53, 54, 53], ["단계", "날짜", "담당"], [["현장조사", ymd(D.act), D.men.filter(Boolean).join(", ")], ["보고서 작성", `~ ${ymd(out)}`, D.men[0] || BLANK], ["검토와 제출", ymd(out), D.lead || BLANK]]));
    // 2장: 표 → 결론 → 항목마다 대표사진
    k = 0; const shot = (x) => ({ img: x.ph[0], tall: x.sec === "doc", go: x.id, bad: x.rate === "보완", cap: `사진 ${x.no}. ${x.n}${x.rate ? ` (${x.rate})` : ""}` }), more = C.flatMap((x) => x.ph.slice(1).map((q, i) => ({ img: q, go: x.id, bad: x.rate === "보완", cap: `사진 ${x.no}-${i + 1}. ${x.n}` })));
    add(h("제2장 점검대상물의 평가", 1, { brk: 2 }), p("평가는 현장에서 확인한 상태에 따라 양호, 보완, 해당 없음으로 나누었습니다. 표 아래에는 결론과 점검 항목마다 대표사진을 한 장씩 실었고, 사진 번호는 항목 번호와 같습니다."));
    // 지난 회차에 보완이던 항목: 조치 결과 표 → 지난 사진과 이번 사진을 나란히
    if (D.prev) {
      const O = D.prev.list, done = O.filter((x) => x.fix === "조치됨").length, left = O.filter((x) => x.fix === "아직").length, res = (x) => (x.fix === "조치됨" ? { x: "조치됨", s: "tc" } : x.fix ? { x: "조치 안 됨", s: "bad" } : { x: "", s: "tc" });
      add(H2(2, "이전 점검 지적사항 조치 결과", { keep: 1 }), p(`${D.prev.r} 점검${D.prev.act ? `(${ymd(D.prev.act)})` : ""}에서 보완이 필요했던 ${O.length}개 항목을 다시 확인했습니다. ${[done ? `${done}개는 조치되었습니다` : "", left ? `${left}개는 조치가 더 필요합니다` : ""].filter(Boolean).join(". ")}${done || left ? "." : ""}`.trim(), "body", { keep: 1 }),
        t([11, 49, 82, 28], ["번호", "점검 항목", "지난 점검 지적 내용", "조치 결과"], O.map((x, i) => ({ go: x.id, at: x.id, c: [String(i + 1), x.n, x.was, res(x)] })), ["tc"]), g(3), ...photos(O.flatMap((x, i) => [{ img: x.before, go: x.id, cap: `${i + 1}. ${x.n} (지난)`, empty: "지난 사진 넣는 자리" }, { img: x.after, go: x.id, cap: `${i + 1}. ${x.n} (이번)` }]), "이번 사진 넣는 자리"));
    }
    const table = (s) => add(H2(2, s.h), t([11, 54, 74, 20, 11], ["번호", "점검 항목", "조사 결과", "평가", "사진"], s.items.map((x) => ({ go: x.id, at: x.id, c: [String(x.no), x.n, x.text, { x: x.rate, s: x.rate === "보완" ? "bad" : "tc" }, x.ph.length ? String(x.no) : "-"] })), ["tc", "td", "td", "tc", "tc"], { keep: 1 }), Object.assign(g(3), { keep: 1 }), t([20, 150], null, [{ go: "c:" + s.id, c: [{ x: "결론", s: "th", bg: 1 }, D.con_(s.id)] }]), g(3), ...photos(s.items.filter((x) => x.rate !== "해당 없음").map(shot), "대표사진 넣는 자리"));
    D.secs.forEach((s, i) => { if (i === D.secs.length - 1) add(H2(2, "임시시설과 가설공법의 안전성"), t([11, 54, 85, 20], ["번호", "점검 항목", "조사 결과", "평가"], F.temp.map((id) => C.find((x) => x.id === id)).filter(Boolean).map((x) => ({ go: x.id, c: [String(x.no), x.n, x.text, { x: x.rate, s: x.rate === "보완" ? "bad" : "tc" }] })), ["tc"])); table(s); });
    add(H2(2, "기본조사 결과"), p([...MS.map((m) => `${m[2]} 측정값은 ${D.inf[m[0]].trim()}입니다.`), F.basic].join(" ")));
    for (const [id, x, n] of F.sheets) add(p(x, "h3", { keep: 1 }), C.some((c) => c.id === id && c.rate === "해당 없음") ? p("이번 점검에 해당하지 않습니다.") : t([14, 56, 34, 34, 32], ["번호", "측정 위치", "설계값", "측정값", "판정"], Array.from({ length: n }, (_, i) => [String(i + 1), "", "", "", ""]), ["tc"]));
    // 3장
    k = 0; add(h("제3장 종합결론", 1, { brk: 2 }), H2(3, "점검 결과 종합결론"), ...D.con_("all").split("\n").map((x) => p(x, "body", { go: "c:all" })), H2(3, "시공할 때 특별히 관리할 사항"), ...D.con_("care").split("\n").filter(Boolean).map((x) => p("· " + x, "list", { go: "c:care" })));
    if (bad.length) add(H2(3, "그 밖에 필요한 사항"), p("시공자는 보완 사항을 조치한 뒤 부록의 조치 확인서에 사진을 붙여 보관하고, 점검기관에 결과를 알려 주시기 바랍니다."));
    // 부록
    let a = 0; const ap = (x, o) => h(`부록 ${++a} ${x}`, 1, Object.assign({ brk: 2 }, o));
    if (more.length) add(ap("현장 상세사진"), ...photos(more, ""));
    if (bad.length) { add(ap("보완사항 조치 확인서")); bad.forEach((x) => add(kv([["항목", `${x.no}. ${x.n}`, "조치할 내용", x.fix], ["조치한 날", "", "확인한 사람", ""]], [22, 62, 26, 60], { keep: 1 }), Object.assign(g(2), { keep: 1 }), t([1, 1], null, [{ fx: "act", c: ["조치 전 사진", "조치 후 사진"].map((y) => ({ x: y, s: "ph", bg: 1, h: PH.act[0] })) }]), g(6))); }
    add(ap("참고자료 목록", { room: 30 }), t([16, 94, 50], ["번호", "자료", "붙임 여부"], F.refs.map((x, i) => [String(i + 1), x, ""]), ["tc", "td", "tc"]));

    // 목차는 한 쪽에: 줄이 많으면 제3장의 작은 제목은 뺌
    if (TOC.length > 27) { const c3 = TOC.findIndex(([x]) => x.startsWith("제3장")); for (let i = c3 + 1; i < TOC.length && TOC[i][1] > 1;) TOC.splice(i, 1); }
    toc.rows = TOC.map(([x, lv]) => ({ fx: "toc", c: [{ x: (lv > 1 ? "    " : "") + x, s: lv > 1 ? "toc2" : "toc1" }, { x: "00", s: "tocn" }] }));
    const pages = fit(B); TOC.forEach(([, , b], i) => { toc.rows[i].c[1].x = String(b.page); });
    const imgs = []; for (const P of pages) for (const b of P) if (b.k === "t") for (const r of b.rows) for (const c of r.c) if (c.img && !imgs.includes(c.img)) imgs.push(c.img);
    return { title: `${D.site || ""} 정기안전점검 보고서`.trim(), pages, imgs, none: none.length };
  }
  return { build, ST, PAGE, TW, PH, HEAD, LINE, high, rowH };
})();
