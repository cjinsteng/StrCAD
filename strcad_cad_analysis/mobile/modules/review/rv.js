// StrCAD 부재검토 — 공용 도구 (RV).  부재 종류 파일(t_beam.js · t_slab.js · t_col.js · t_wall.js · t_found.js)과 app.js 가 같이 씀.
//   RV.reg(id, T) 로 부재 종류를 등록하면 app.js 가 홈 · 단계 · 입력창 · 결과 · PDF 를 알아서 붙인다.
//   부재 종류 T 가 갖춰야 할 것:
//     name "RC 보", short "보", desc 한 줄 설명, prefix 이름 머리글 "B"
//     create() 새 부재 값, norm(m) 예전 저장분 고치기, calc(m) 계산 결과 {ok, maxRatio, …}, hasLoad(m), size(m) "400 × 700"
//     sums(m, R) 단계 버튼 아래 글 4개, panels [재료, 형식, 배근, 하중] 각 (m, R, popKey) → HTML
//     spec(m, key) 칸 이름 → 입력창 내용 (app.js drawPop 참고), act(m, dataset) 그 밖의 버튼 (처리했으면 true)
//     report(m, R) 검토서 내용 D (아래 "검토서 내용" 참고), quick(m, R) 오른쪽 짧은 결과 {tables, detail}
//   검토서 내용 D = {kind, name, size, loaded, ok, maxRatio, info:[[이름, 값]], figs:[{label, svg, lines:[글]}], wide:{svg, w, h},
//                    tables:[{title, head:[…], left:왼쪽 정렬 열 수, w:[열 너비 %], rows:[[칸…] | null(빈 줄)]}], warns:[…], foot}
//     칸 = "글" 또는 {t:"글", st:"ok" | "ng" | "chk" | "z"}
"use strict";
const RV = (function () {
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const f2 = (v) => (+v).toFixed(2);
  const range = (a, b, s) => { const o = []; for (let v = a; v <= b + 1e-9; v += s || 1) o.push(Math.round(v * 100) / 100); return o; };
  const types = {};
  // 홈 화면 차림: 탭(RC · STEEL · SRC) → 부재 묶음 → 검토 종류 [부재 종류 id, 이름, 설명].  새 종류를 더하면 여기에 한 줄
  const menu = [
    { id: "rc", name: "RC", sub: "철근콘크리트", groups: [
      { name: "슬래브", items: [["slist", "리스트", "두께 · 배근별 강도 일람표"], ["slab", "1 · 2방향 검토", "등분포하중 단일 슬래브"]] },
      { name: "보", items: [["beam", "일반보 검토", "휨 · 전단 · 균열 · 처짐"], ["deep", "깊은보 검토", "스트럿-타이 모델"], ["bstr", "보 보강 검토", "강판 · 탄소섬유 휨 · 전단 보강"]] },
      { name: "기둥", items: [["col", "기둥 검토", "P-M · 전단 · 띠철근"]] },
      { name: "벽체", items: [["wall", "벽체 검토", "면내 휨 · 전단 · 철근비"]] },
      { name: "기초", items: [["found", "기초 검토", "지내력기초 · 파일기초"]] }] },
    // STEEL 은 PC 프로그램 Basic Design 의 Steel 메뉴와 같은 구성. 아직 화면이 없는 종류(RV.reg 안 된 id)는 홈에서 "준비 중"으로 보임
    { id: "steel", name: "STEEL", sub: "강구조", groups: [
      { name: "부재 LIST", items: [["st_list", "철골부재 LIST", "H형강 · 강관 · 강봉 · 박스 · ㄷ · ㄱ 단면 성능"]] },
      { name: "보 · 기둥", items: [["st_bc", "철골보 / 기둥", "압축 · 휨 · 전단 · 조합력"]] },
      { name: "합성보", items: [["st_cexp", "노출형 합성보", "데크 · 스터드 합성보"], ["st_cemb", "매립형 합성보", "콘크리트 매립 강재보"]] },
      { name: "접합", items: [["st_conn", "보 접합", "전단접합 · 모멘트접합"], ["st_base", "베이스플레이트", "기둥 주각 · 앵커볼트"]] },
      { name: "계단", items: [["st_stair", "철골 계단", "측판 · 디딤판"]] }] },
    // SRC 는 PC 프로그램에 아직 없어 앱에서 정한 구성
    { id: "src", name: "SRC", sub: "철골철근콘크리트", groups: [
      { name: "보", items: [["src_beam", "SRC 보", "휨 · 전단"]] },
      { name: "기둥", items: [["src_col", "SRC 기둥", "매입형 · 충전형(CFT) 압축 · 휨"]] }] },
  ];
  const R = {
    esc, f2, range, types, menu, selKey: null,
    MAIN_BARS: ["D13", "D16", "D19", "D22", "D25", "D29", "D32"], STIR_BARS: ["D10", "D13", "D16"], SLAB_BARS: ["D10", "D13", "D16", "D19", "D22"],
    SPACINGS: [100, 125, 150, 175, 200, 250, 300, 350, 400, 450],
    FRAMES: { omf: "보통모멘트골조", imf: "중간모멘트골조", smf: "특수모멘트골조" },
    KCR: { 210: "210 (그 외 환경)", 280: "280 (건조 환경)" },
    ST: { ok: "O.K", ng: "N.G", chk: "확인" },
    reg(id, T) { T.id = id; types[id] = T; },
    of: (m) => types[m.type],
    // 입력 표: cols = 열 제목, rows = [{label, sub, cells:[{k 칸 이름, t 글, dim 흐리게, over 넘음}]}]
    table(cols, rows, hint) {
      const lw = cols.length >= 3 ? 22 : cols.length === 2 ? 24 : 34, cw = (100 - lw) / cols.length;
      return `<table class="rv-tb"><thead><tr><th scope="col" style="width:${lw}%;text-align:left;font-size:12px;color:#5F6B80;font-weight:500">${hint || "칸을 눌러 고치기"}</th>`
        + cols.map((c) => `<th scope="col" style="width:${cw}%">${c}</th>`).join("") + `</tr></thead><tbody>`
        + rows.map((r) => `<tr><th scope="row">${r.label}${r.sub ? `<small>${r.sub}</small>` : ""}</th>` + r.cells.map((c) => (c ?
          `<td><button class="rv-cell${c.dim ? " dim" : ""}${c.over ? " over" : ""}${R.selKey === c.k ? " sel" : ""}" data-k="${c.k}">${c.t}</button></td>` : "<td></td>")).join("") + `</tr>`).join("")
        + `</tbody></table>`;
    },
    // 재료 표에 자주 쓰는 줄 · 입력창
    matRows: {
      fck: (m) => ({ label: "콘크리트 fck", sub: "설계기준 압축강도", cells: [{ k: "fck", t: m.fck + " MPa" }] }),
      fy: (m, lb, sub) => ({ label: lb || "철근 fy", sub: sub || "", cells: [{ k: "fy", t: `SD${m.fy}` }] }),
      phiF: (m) => ({ label: "휨 강도감소계수", sub: "φf (인장지배)", cells: [{ k: "phiF", t: f2(m.phiF) }] }),
      phiV: (m) => ({ label: "전단 강도감소계수", sub: "φv", cells: [{ k: "phiV", t: f2(m.phiV) }] }),
      kcr: (m) => ({ label: "균열 계수 κcr", sub: "노출 환경", cells: [{ k: "kcr", t: R.KCR[m.kcr] || m.kcr }] }),
      frame: (m) => ({ label: "골조 종류", sub: "내진 상세 기준", cells: [{ k: "frame", t: R.FRAMES[m.frame] }] }),
    },
    matSpec(m, k) {
      const sd = (v) => "SD" + v, rail = (o) => Object.assign({ t: "rail", get: () => m[k], set: (v) => { m[k] = v; } }, o);
      switch (k) {
        case "fck": return { title: "콘크리트 fck (MPa)", eds: [rail({ label: "자주 쓰는 강도", vals: [18, 21, 24, 27, 30, 35, 40, 50], direct: { unit: "MPa" } })] };
        case "fy": return { title: "철근 강도", eds: [rail({ label: "철근 종류", vals: [300, 400, 500, 600], fmt: sd })] };
        case "fys": return { title: "띠철근 · 스터럽 강도", eds: [rail({ label: "철근 종류", vals: [300, 400, 500], fmt: sd })] };
        case "frame": return { title: "골조 종류 (내진 상세 기준)", eds: [rail({ wide: true, label: "모멘트골조", vals: ["omf", "imf", "smf"], fmt: (v) => R.FRAMES[v].replace("모멘트골조", "") })] };
        case "phiF": return { title: "휨 강도감소계수 φf", eds: [rail({ label: "인장지배 단면의 값 (기본 0.85)", vals: range(0.65, 0.9, 0.05), fmt: f2, direct: { unit: "", max: 1 } })] };
        case "phiV": return { title: "전단 강도감소계수 φv", eds: [rail({ label: "기본 0.75", vals: range(0.6, 0.85, 0.05), fmt: f2, direct: { unit: "", max: 1 } })] };
        case "kcr": return { title: "균열 계수 κcr", eds: [rail({ wide: true, label: "노출 환경", vals: [210, 280], fmt: (v) => (v === 210 ? "210 그 외" : "280 건조"), direct: { unit: "" } })] };
      }
      return null;
    },
    // 치수 칸 입력창: 레일 + 직접 입력
    dimSpec: (m, k, title, vals, label, unit) => ({ title, eds: [{ t: "rail", label: label || "", vals, get: () => m[k], set: (v) => { m[k] = v; }, direct: { unit: unit === undefined ? "mm" : unit } }] }),
    // 지름@간격 입력창. o = 값이 든 객체, kb · ks = 지름 · 간격 키
    barSpec: (title, o, kb, ks, bars, btns) => ({ title, eds: [{ t: "rail", label: "지름", vals: bars, get: () => o[kb], set: (v) => { o[kb] = v; } },
      { t: "rail", label: "간격 (mm)", vals: R.SPACINGS, get: () => o[ks], set: (v) => { o[ks] = v; }, direct: { unit: "mm" } }], btns: btns || [] }),
    numSpec: (title, unit, get, set, btns) => ({ title, eds: [{ t: "num", unit, get, set }], btns: btns || [] }),
    // 하중 표 (하중조합 LC1 ~ 3): rows = [[키, 이름, 설명]]
    lcTable: (m, rows) => R.table(m.lcs.map((x, i) => `LC${i + 1}`), rows.map(([k, label, sub]) => ({ label, sub, cells: m.lcs.map((lc, i) => ({ k: `${k}:${i}`, t: lc[k] || "0", dim: !lc[k] })) }))),
    // 기준 검토 표 (검토서용). checks = [{sec, name, val, lim, st, ref}]
    checksTable(checks, title) {
      const hasSec = checks.some((c) => c.sec);
      return { title: title || "기준 검토 (KDS)", wrap: true, left: hasSec ? 2 : 1, head: (hasSec ? ["위치"] : []).concat(["항목", "값", "기준", "판정"]), w: hasSec ? [12, 30, 12, 34, 12] : [36, 14, 38, 12],
        rows: checks.map((c) => (hasSec ? [c.sec || "–"] : []).concat([{ t: c.name, sub: c.ref }, { t: c.val, st: c.st === "ok" ? "" : c.st }, c.lim, { t: R.ST[c.st], st: c.st }])) };
    },
    ratioCell: (v, ok, dec) => ({ t: v > 0 ? v.toFixed(dec === undefined ? 3 : dec) : "–", st: v <= 0 ? "z" : ok === false || v > 1 + 1e-9 ? "ng" : "ok" }),
    // 치수선 (SVG 조각). 아래쪽 가로 · 왼쪽 세로
    dimH(x0, x1, y, text) { const st = `stroke="#5F6B80" stroke-width="1"`; return `<line x1="${x0}" y1="${y}" x2="${x1}" y2="${y}" ${st}></line><line x1="${x0}" y1="${y - 4}" x2="${x0}" y2="${y + 4}" ${st}></line><line x1="${x1}" y1="${y - 4}" x2="${x1}" y2="${y + 4}" ${st}></line><text x="${(x0 + x1) / 2}" y="${y + 12}" font-size="11" fill="#1C2433" font-family="sans-serif" text-anchor="middle">${text}</text>`; },
    dimV(x, y0, y1, text) { const st = `stroke="#5F6B80" stroke-width="1"`; return `<line x1="${x}" y1="${y0}" x2="${x}" y2="${y1}" ${st}></line><line x1="${x - 4}" y1="${y0}" x2="${x + 4}" y2="${y0}" ${st}></line><line x1="${x - 4}" y1="${y1}" x2="${x + 4}" y2="${y1}" ${st}></line><text x="${x - 5}" y="${(y0 + y1) / 2}" font-size="11" fill="#1C2433" font-family="sans-serif" text-anchor="middle" transform="rotate(-90 ${x - 5} ${(y0 + y1) / 2})">${text}</text>`; },
    svg: (w, h, body, label) => `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(label || "")}">${body}</svg>`,
    // 그림 줄 (버튼 또는 그림만). items = [{svg, title, lines:[…], on, attr}].  col = true 면 글을 그림 아래에 둠
    pics: (items, click, col) => `<div class="rv-pics">` + items.map((it) => `<${click ? "button" : "div"} class="rv-pic${col ? " col" : ""}${it.on ? " on" : ""}"${it.attr ? " " + it.attr : ""}>${it.svg}<span class="t"><b>${it.title}</b>${(it.lines || []).map((l) => `<span>${l}</span>`).join("")}</span></${click ? "button" : "div"}>`).join("") + `</div>`,
  };
  return R;
})();
