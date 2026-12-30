// StrCAD PC 일정관리 — 전체일정표 (회사에 하나. 모든 팀이 보고 팀장부터 위가 고침. 주간회의에서 띄우거나 A4 가로로 인쇄)
//   왼쪽 달력 calendar(): 착수 · 준공이 저절로 나옴   오른쪽 company(): 업체마다 진행과업   아래 boxes(): 완료한 용역 · 3종시설물 · 신규 · 진행예정
//   넣기 · 고치기 창 form() · 표 붙여넣기 pasteSheet() · 업체 이름과 제목 setup() · 인쇄 크기 맞추기 fit()
//   어느 달에 무엇이 보이나 → going() · doneIn().  자료(kind co)의 칸 설명과 이름 규칙은 mobile/js/team.js, 누가 고치나는 서버 04_team.sql 의 team_sync
"use strict";

const BOARD = (() => {
  const { T, S, V, h, toast, can, draw, sheet, field, group, input, ok, chips } = TU;
  const B = { y: +T.today().slice(0, 4), m: +T.today().slice(5, 7) };                                      // 보고 있는 달
  const MARK = [["○", "●"], ["△", "▲"], ["□", "■"]], SET = "co_set";                                      // 업체마다 [착수, 준공] 표시
  const conf = () => { const x = S.items.get(SET), d = x ? x.data : {}; return { names: [0, 1, 2].map((i) => (d.names || [])[i] || (i ? `업체 ${i + 1}` : S.org || "업체 1")), tri: d.tri || "3종시설물 정기점검", new: d.new || "신규 건설공사 안전점검(계약진행)" }; };
  const may = () => { if (!can()) return false; if (!S.me.lead) toast("전체일정표는 팀장부터 고칠 수 있습니다"); return S.me.lead; };
  const ymd = (y, m) => `${y}-${String(m).padStart(2, "0")}`, ym = () => ymd(B.y, B.m), endOf = (M) => T.addDay(T.addMonth(M + "-01", 1), -1);
  const save = (x, d) => T.put({ id: x ? x.id : null, kind: "co", team: 0, data: d }), byNo = (a, b) => (a.data.no || "~").localeCompare(b.data.no || "~", "ko", { numeric: true }) || a.data.s.localeCompare(b.data.s, "ko");
  const short = (d) => (d ? `${d.slice(2, 4)}.${d.slice(5, 7)}.${d.slice(8)}` : ""), term = (d) => (d.a && d.z ? T.diff(d.z, d.a) + 1 : d.n || ""), endTxt = (d) => d.z || (d.n ? `착수일~${d.n}일` : "");

  // 그 달에 진행 중인 과업: 아직 안 끝났거나 그 달보다 뒤에 끝난 것.  지난달을 볼 때는 그때 시작하지 않은 것을, 다음 달을 볼 때는 그 전에 준공할 것을 뺌
  function going(d, M) {
    const now = T.today().slice(0, 7), a = (d.a || d.cr || "").slice(0, 7);
    return (!d.done || d.done.slice(0, 7) > M) && (M >= now || a <= M) && !(M > now && d.z && d.z.slice(0, 7) < M);
  }
  const doneIn = (d, M) => !!d.done && d.done.slice(0, 7) === M;

  // ------------------------------------------------------------------ 달력
  function calendar(M) {
    const first = M + "-01", start = T.addDay(first, -T.D_(first).getDay()), n = Math.ceil((T.D_(first).getDay() + +endOf(M).slice(8)) / 7) * 7, T0 = T.today(), by = new Map(), put = (d, e) => { if (d) by.set(d, [...(by.get(d) || []), e]); };
    for (const x of [...T.cos("run"), ...T.cos("tri")].sort(byNo)) { const d = x.data, t = T.coS(d); put(d.a, { x, k: `${MARK[d.b][0]}착수_${d.no}`, t }); put(d.done || d.z, { x, end: 1, k: `${MARK[d.b][1]}준공_${d.no}`, t }); }
    const memo = new Map(); for (const x of T.cos("memo")) memo.set(x.data.d, [...(memo.get(x.data.d) || []), x]);
    const line = (e) => h("button", { class: "b-e" + (e.end ? " z" : ""), title: `${e.k} ${e.x.data.s}`, onclick: () => open(e.x) }, e.k.slice(0, 4), h("wbr"), h("span", {}, e.k.slice(4)), " " + e.t), y = B.y, now = +T0.slice(0, 4), Y = Array.from({ length: 9 }, (_, i) => Math.min(y, now) - 4 + i).concat(y).filter((v, i, L) => L.indexOf(v) === i).sort((a, b) => a - b);
    const pick = (k, L, t) => h("select", { "aria-label": t, "data-f": "b-" + k, onchange: (e) => { B[k] = +e.target.value; draw(); } }, L.map((v) => h("option", { value: v, selected: B[k] === v }, (k === "m" ? String(v).padStart(2, "0") : v) + (k === "y" ? "년" : "월"))));
    return h("section", { class: "b-cal" }, h("h2", {}, h("span", { class: "scr" }, h("button", { class: "bt sq", "aria-label": "지난달", onclick: () => go(-1) }, "‹"), pick("y", Y, "년"), pick("m", Array.from({ length: 12 }, (_, i) => i + 1), "월"), "일정표", h("button", { class: "bt sq", "aria-label": "다음 달", onclick: () => go(1) }, "›")), h("span", { class: "ppr" }, `${B.y}년 ${String(B.m).padStart(2, "0")}월 일정표`)),
      h("div", { class: "b-g", style: `grid-template-rows: auto repeat(${n / 7}, minmax(var(--rh), 1fr))` }, ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"].map((t) => h("div", { class: "b-w" }, t)), Array.from({ length: n }, (_, i) => {
        const d = T.addDay(start, i), N = memo.get(d) || [], off = N.filter((x) => x.data.off), hol = T.holiday(d), w = i % 7, k = d.slice(0, 7) !== M ? " out" : "", say = (x, c) => h("button", { class: c, onclick: () => open(x) }, x.data.s);
        return h("div", { class: `b-d${w % 6 ? "" : " we"}${k}${d === T0 ? " now" : ""}`, "data-d": d, onclick: (e) => { if (!e.target.closest("button") && may()) form("memo", null, { d }); }, title: S.me.lead ? "빈 곳을 누르면 글을 적습니다" : null },
          h("div", { class: "b-n" + (hol || !w ? " red" : w === 6 ? " blue" : "") }, h("b", {}, k ? `${+d.slice(5, 7)}/${+d.slice(8)}` : String(+d.slice(8))), hol ? h("span", {}, hol) : "", off.map((x) => say(x, "b-off"))), (by.get(d) || []).map(line), N.filter((x) => !x.data.off).map((x) => say(x, "b-e m")));
      })));
  }
  const go = (n) => { const d = T.addMonth(ym() + "-01", n); B.y = +d.slice(0, 4); B.m = +d.slice(5, 7); draw(); };

  // ------------------------------------------------------------------ 업체마다 진행과업
  function company(b, M, C) {
    const T0 = T.today(), L = T.cos("run").filter((x) => x.data.b === b && going(x.data, M)).sort(byNo), lead = S.me.lead;
    const row = (x) => { const d = x.data, late = !d.done && d.z && d.z < T0; return h("tr", { onclick: () => open(x), class: late ? "late" : "" }, h("td", {}, d.no), h("td", { class: "l" }, h("button", {}, d.s)), h("td", { class: d.a.slice(0, 7) === M ? "st" : "" }, d.a), h("td", { class: d.z && d.z.slice(0, 7) === M ? "en" : "", title: late ? "준공 날짜가 지났습니다. 끝났으면 [완료]를 눌러 주세요" : null }, endTxt(d)), h("td", {}, String(term(d))), h("td", { class: "pm" }, d.pm || "", lead && !d.done ? h("button", { class: "bt fin", "aria-label": `${d.s} 완료`, onclick: (e) => { e.stopPropagation(); finish(x); } }, "완료") : "")); };
    return h("section", { class: "b-co c" + b }, h("h3", {}, MARK[b][1] + C.names[b], h("small", {}, `${L.length}건`), lead ? h("span", { class: "scr" }, h("button", { class: "bt", onclick: () => { if (may()) pasteSheet(b); } }, "표 붙여넣기"), h("button", { class: "bt", "aria-label": C.names[b] + " 과업 추가", onclick: () => { if (may()) form("run", null, { b }); } }, "+ 추가")) : ""),
      h("table", {}, h("colgroup", {}, ["no", "s", "d", "d", "n", "pm"].map((c) => h("col", { class: "k-" + c }))), h("thead", {}, h("tr", {}, ["번호", "용역명", "착수", "준공", "기간(일)", "PM"].map((t) => h("th", {}, t)))), h("tbody", {}, L.length ? L.map(row) : h("tr", { class: "no" }, h("td", { colspan: 6 }, "진행 중인 과업이 없습니다")))));
  }
  // 완료: 준공 날짜가 지났으면 그 날짜로, 아니면 오늘로 (그 달의 '완료한 용역'에 들어감)
  function finish(x) { if (!may()) return; const d = x.data, T0 = T.today(), done = d.z && d.z <= T0 ? d.z : T0; save(x, { ...d, done }); TU.undo(`${T.coS(d)} · ${+done.slice(5, 7)}월 완료한 용역으로 옮겼습니다`, () => save(x, d)); }

  // ------------------------------------------------------------------ 아래 네 칸
  function boxes(M, C) {
    const lead = S.me.lead, span = (d) => (d.a || d.z || d.n ? ` (${short(d.a)}~${d.z || d.done ? short(d.z || d.done) : d.n ? d.n + "일" : ""})` : ""), box = (t, L, c, say, pre) => h("section", { class: "b-x" }, h("h3", {}, "■ " + t, lead && c ? h("button", { class: "bt scr", "aria-label": t + " 추가", onclick: () => { if (may()) form(c, null, pre); } }, "+ 추가") : ""), L.length ? L.map((x) => h("div", { class: "b-i" }, h("button", { onclick: () => open(x) }, say(x.data)), c === "soon" && lead ? h("button", { class: "bt scr", "aria-label": x.data.s + " 올리기", onclick: () => up(x) }, "올리기") : "")) : h("p", {}, "없습니다"));
    return h("div", { class: "b-b" },
      box(`${B.m}월 완료한 용역`, T.cos("run").filter((x) => doneIn(x.data, M)).sort((a, b) => a.data.b - b.data.b || byNo(a, b)), "", (d) => `${MARK[d.b][1]}${[d.no, d.s].filter(Boolean).join(" ")}${span(d)}${d.pm ? " " + d.pm : ""}`),
      box(C.tri, T.cos("tri").filter((x) => going(x.data, M) || doneIn(x.data, M)).sort(byNo), "tri", (d) => `${MARK[d.b][d.done ? 1 : 0]}${[d.no, d.s].filter(Boolean).join(" ")}${span(d)}${d.done ? " 완료" : ""}`),
      box(`${B.m}월 ${C.new}`, T.cos("new").filter((x) => x.data.m === M).sort(byNo), "new", (d) => `○ ${[d.no, d.cl ? `(${d.cl})` : "", d.s].filter(Boolean).join(" ")}${d.k ? ` / ${(+d.k).toLocaleString("ko-KR")}만` : ""}`, { m: M }),
      box("진행예정인 용역(견적중)", T.cos("soon").sort((a, b) => (a.data.d || "9").localeCompare(b.data.d || "9") || a.data.s.localeCompare(b.data.s, "ko")), "soon", (d) => d.s + (d.d ? ` (${short(d.d)} 예정)` : "")));
  }
  const up = (x) => { if (may()) form("run", x, { ...x.data, c: "run", b: null, a: x.data.d || "", d: undefined }); };      // 견적중 → 진행과업

  // ------------------------------------------------------------------ 넣기 · 고치기.  c = run · tri · new · soon · memo,  x = 고칠 줄 (없으면 새로),  pre = 미리 채울 값
  const TITLE = { run: "진행과업", tri: "3종시설물 정기점검", new: "신규 안전점검", soon: "진행예정인 용역", memo: "달력에 적기" };
  const open = (x) => { if (may()) form(x.data.c, x); };
  function form(c, x, pre) {
    const job = c === "run" || c === "tri", rise = !!x && x.data.c !== c, F = Object.assign({ b: job ? 0 : undefined, no: "", s: "", sh: "", a: "", z: "", n: "", pm: "", done: "", cl: "", k: "", d: "", m: ym(), off: 0 }, x && !rise ? x.data : {}, pre), C = conf();
    const last = job && !(x && !rise) ? T.cos(c).filter((y) => y.data.b === F.b && y.data.no).sort(byNo).pop() : null, trim = (k) => String(F[k] == null ? "" : F[k]).trim();
    const date = (k, fn) => h("input", { class: "in", type: "date", value: F[k], max: "2099-12-31", onchange: (e) => { F[k] = e.target.value; if (fn) fn(); } });
    sheet(rise ? "진행과업으로 올리기" : TITLE[c] + (x ? " 고치기" : c === "memo" ? "" : " 추가"), ({ close, paint, fail }) => {
      const A = date("a", () => { if (F.a && F.z) len(); else if (F.a && +F.n) end(); }), Z = date("z", () => len()), N = h("input", { class: "in", inputmode: "numeric", maxlength: 4, placeholder: "저절로 계산", value: term(F), oninput: (e) => { F.n = e.target.value.replace(/\D/g, ""); if (F.a && +F.n) end(); else F.z = Z.value = ""; } });
      const len = () => { F.n = F.a && F.z && F.z >= F.a ? T.diff(F.z, F.a) + 1 : ""; N.value = F.n; }, end = () => { F.z = Z.value = T.addDay(F.a, +F.n - 1); };
      const body = c === "memo" ? [field(`${+F.d.slice(5, 7)}월 ${+F.d.slice(8)}일에 적을 글`, input(F, "s", { maxlength: 60, placeholder: "예: 징검다리 휴무", autofocus: true })), group("어디에 보일까요", chips([[0, "일정으로"], [1, "휴무 (날짜 옆에)"]], F.off ? 1 : 0, (k) => { F.off = k; paint(); }))]
        : c === "new" ? [h("div", { class: "g2" }, field("번호", input(F, "no", { maxlength: 30 })), field("발주처", input(F, "cl", { maxlength: 40 }))), field("과업명", input(F, "s", { maxlength: 100 })), h("div", { class: "g2" }, field("금액 (만원)", input(F, "k", { inputmode: "numeric", maxlength: 12, placeholder: "예: 9,497" })), field("어느 달에 보일까요", h("input", { class: "in", type: "month", value: F.m, onchange: (e) => { if (e.target.value) F.m = e.target.value; } })))]
        : c === "soon" ? [field("과업", input(F, "s", { maxlength: 100 })), field("진행예정일 (모르면 비워 두세요)", date("d")), x ? h("button", { class: "bt", onclick: () => { close(); up(S.items.get(x.id) || x); } }, "진행과업으로 올리기") : ""]
        : [group("업체", chips(C.names.map((t, i) => [i, MARK[i][1] + " " + t]), F.b, (k) => { F.b = k; paint(); })), h("div", { class: "g2" }, field("번호", input(F, "no", { maxlength: 30, placeholder: last ? `마지막 번호 ${last.data.no}` : "" })), field("PM", input(F, "pm", { maxlength: 60, placeholder: "예: 홍길동/김철수" }))),
          field(c === "tri" ? "과업명" : "용역명", input(F, "s", { maxlength: 120 })), field("짧은 이름 (달력과 주간표에 나옴. 비우면 앞의 괄호만 뺀 용역명)", input(F, "sh", { maxlength: 40, placeholder: F.s ? T.coS({ s: F.s }) : "" })), h("div", { class: "g2 b-3" }, field("착수", A), field("준공", Z), field("기간(일)", N)),
          h("div", { class: "mu" }, "착수와 기간만 적으면 준공 날짜를 계산합니다. 착수 날짜가 없으면 준공은 '착수일~15일'처럼 나옵니다."), F.done ? field("완료한 날", date("done")) : ""];
      const drop = () => { close(); T.del(x.id); TU.undo(`${x.data.s} · 지웠습니다`, () => save(x, x.data)); };
      return { body, foot: [x && !rise ? h("button", { class: "bt x", onclick: drop }, "지우기") : "", job && x && !rise ? (F.done ? h("button", { class: "bt", onclick: () => { F.done = ""; paint(); } }, "완료 취소") : h("button", { class: "bt", onclick: () => { close(); finish(x); } }, "완료")) : "", h("button", { class: "bt", onclick: close }, "취소"), ok("저장")],
        submit: () => {
          if (!trim("s")) return fail(c === "memo" ? "글을 적어 주세요" : "이름을 적어 주세요"); let d;
          if (job) { if (F.b == null) return fail("업체를 골라 주세요"); if (F.a && F.z && F.z < F.a) return fail("준공이 착수보다 빠릅니다"); d = { c, b: F.b, no: trim("no"), s: trim("s"), sh: trim("sh"), a: F.a, z: F.z, pm: trim("pm"), done: F.done, cr: F.cr || T.today(), ...(!F.z && +F.n ? { n: +F.n } : {}) }; }
          else if (c === "new") { const k = trim("k").replace(/[,\s만원]/g, ""); if (k && !/^\d+(\.\d+)?$/.test(k)) return fail("금액은 숫자로 적어 주세요"); d = { c, m: F.m, no: trim("no"), cl: trim("cl"), s: trim("s"), k: k ? +k : "" }; }
          else d = c === "soon" ? { c, s: trim("s"), d: F.d } : { c, s: trim("s"), d: F.d, off: F.off };
          close(); save(x, d); if (rise) TU.undo(`${C.names[d.b]} 진행과업으로 올렸습니다`, () => save(x, x.data));
        } };
    });
    const f = document.querySelector(`.sh:last-of-type ${c === "memo" || c === "soon" ? ".bd input" : ".bd .g2 input"}`); if (f) f.focus();
  }

  // ------------------------------------------------------------------ 구글 시트 · 엑셀의 표를 한 번에.  칸 차례: 번호 · 용역명 · 착수 · 준공 · 기간 · PM
  const asDate = (t) => { const m = /^(\d{4}|\d{2})\s*[-./년]\s*(\d{1,2})\s*[-./월]\s*(\d{1,2})\s*[일.]?$/.exec(t); if (!m || +m[2] > 12 || +m[3] > 31 || !+m[2] || !+m[3]) return ""; return `${m[1].length === 2 ? "20" + m[1] : m[1]}-${m[2].padStart(2, "0")}-${m[3].padStart(2, "0")}`; };
  function read(t) {
    const out = [];
    for (const R of WEEK.parse(t)) {
      const L = R.map((c) => c.t.replace(/\s+/g, " ").trim()).filter(Boolean), d = { no: "", s: "", a: "", z: "", pm: "" }; if (L.length < 2 || L[0] === "번호") continue;
      if (/^[A-Za-z]{0,4}\d{2}-\S+$/.test(L[0])) d.no = L.shift(); d.s = L.shift() || ""; if (!d.s || asDate(d.s)) continue;
      for (const c of L) { const g = asDate(c), q = /^착수일?\s*~\s*(\d+)\s*일$/.exec(c); if (g) { if (!d.a) d.a = g; else if (!d.z) d.z = g; } else if (q) d.n = +q[1]; else if (!/^\d[\d,]*일?$/.test(c)) d.pm = d.pm ? d.pm + " " + c : c; }
      if (d.a && d.n && !d.z) d.z = T.addDay(d.a, d.n - 1); if (d.z || !d.n) delete d.n; if (d.a || d.z || d.n || d.no) out.push(d);
    }
    return out;
  }
  function pasteSheet(b) {
    const F = { b, t: "" }, say = h("div", { class: "nt" }, "아직 붙여넣은 것이 없습니다."), had = new Set(T.cos("run").map((x) => x.data.no).filter(Boolean)); let L = [], old = 0;
    const look = () => { const A = read(F.t), seen = new Set(had); L = A.filter((d) => { if (!d.no) return true; if (seen.has(d.no)) return false; seen.add(d.no); return true; }); old = A.length - L.length; say.replaceChildren(!F.t.trim() ? "아직 붙여넣은 것이 없습니다." : h("div", {}, h("b", {}, `${L.length}건을 넣습니다${old ? ` (이미 있는 번호 ${old}건은 뺌)` : ""}`), L.slice(0, 40).map((d) => h("div", { class: "mu" }, [d.no, d.s, d.a || "착수 없음", endTxt(d) || "준공 없음", d.pm].filter(Boolean).join(" · "))), L.length > 40 ? `외 ${L.length - 40}건` : "")); };
    sheet("표 붙여넣기", ({ close, paint, fail }) => ({ body: [h("div", { class: "mu" }, "쓰던 구글 시트나 엑셀에서 번호부터 PM 까지 복사해 아래에 붙여넣으세요. 한 업체씩 넣습니다."), group("업체", chips(conf().names.map((t, i) => [i, MARK[i][1] + " " + t]), F.b, (k) => { F.b = k; paint(); })),
      h("textarea", { class: "in", rows: 6, "aria-label": "표 붙여넣는 곳", value: F.t, oninput: (e) => { F.t = e.target.value; look(); } }), say], foot: [h("button", { class: "bt", onclick: close }, "취소"), ok("넣기")],
      submit: () => { if (!L.length) return fail("넣을 과업이 없습니다"); close(); T.put(L.map((d) => ({ kind: "co", team: 0, data: { c: "run", b: F.b, sh: "", done: "", cr: T.today(), ...d } }))); toast(`${L.length}건을 넣었습니다`); } }));
    const e = document.querySelector(".sh:last-of-type textarea"); if (e) e.focus();
  }
  function setup() {
    if (!may()) return; const C = conf(), F = { a: C.names[0], b: C.names[1], c: C.names[2], tri: C.tri, new: C.new };
    sheet("업체 이름과 제목", ({ close, fail }) => ({ body: [["a", "첫째 업체 (○ ●)"], ["b", "둘째 업체 (△ ▲)"], ["c", "셋째 업체 (□ ■)"], ["tri", "아래 둘째 칸의 제목"], ["new", "아래 셋째 칸의 제목 (앞에 '5월'이 저절로 붙음)"]].map(([k, t]) => field(t, input(F, k, { maxlength: 50 }))), foot: [h("button", { class: "bt", onclick: close }, "취소"), ok("저장")],
      submit: () => { if (["a", "b", "c"].some((k) => !F[k].trim())) return fail("업체 이름을 적어 주세요"); close(); T.put({ id: SET, kind: "co", team: 0, data: { c: "set", names: [F.a.trim(), F.b.trim(), F.c.trim()], tri: F.tri.trim(), new: F.new.trim() } }); } }));
  }

  // ------------------------------------------------------------------ 인쇄: A4 가로 한 장에 들어가게 폭을 넓히며 줄임
  const PAGE = [1069, 740], root = document.documentElement;                                               // 여백 7mm 를 뺀 A4 가로 (px)
  function fit() { const b = document.querySelector(".b-all"); if (!b) return; V.hold = true; root.classList.add("prt"); b.style.zoom = 1; let z = 0.86; for (; z > 0.3; z -= 0.02) { b.style.width = Math.floor(PAGE[0] / z) + "px"; if (b.offsetHeight * z <= PAGE[1]) break; } b.style.minHeight = Math.floor(PAGE[1] / z) - 2 + "px"; b.style.zoom = z; }
  function unfit() { const b = document.querySelector(".b-all"); if (!root.classList.contains("prt")) return; root.classList.remove("prt"); V.hold = false; if (b) b.removeAttribute("style"); draw(); }
  window.addEventListener("beforeprint", fit); window.addEventListener("afterprint", unfit);

  function view() {
    if (!T.coOn()) return h("main", { class: "mn" }, h("div", { class: "nt y" }, "전체일정표는 계정 서버에 새 04_team.sql 을 한 번 넣어야 켜집니다."));
    const M = ym(), C = conf(), here = M === T.today().slice(0, 7);
    return h("main", { class: "mn b-mn" }, h("div", { class: "b-top" }, here ? "" : h("button", { class: "bt", onclick: () => { const t = T.today(); B.y = +t.slice(0, 4); B.m = +t.slice(5, 7); draw(); } }, "이번 달"), h("span", { class: "mu" }, S.me.lead ? "줄을 누르면 고칩니다. 준공이 끝나면 줄 끝의 [완료]를 눌러 주세요." : "모든 팀이 같이 보는 일정표입니다. 고치는 것은 팀장부터 할 수 있습니다."), h("span", { class: "sp" }), S.me.lead ? h("button", { class: "bt", onclick: setup }, "업체 이름과 제목") : "", h("button", { class: "bt p", onclick: () => window.print() }, "프린터 (A4 가로)")),
      h("div", { class: "b-all" }, h("div", { class: "b-up" }, calendar(M), h("div", { class: "b-r" }, [0, 1, 2].map((b) => company(b, M, C)))), boxes(M, C)));
  }
  return { view, B, read };
})();
