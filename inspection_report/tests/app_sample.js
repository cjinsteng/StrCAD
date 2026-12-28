// 시험용: 앱의 정기점검 화면(연습 자료)에서 보고서를 만들어 PC 자료(.zip) · 워드 · 한글 파일로 내보냄
//   node app_sample.js <저장할 폴더>      → drill.* (천공기 2차, 지난 회차 보완 있음) · build.* (건축물, 측정값 표 있음)
"use strict";
const { chromium } = require("playwright"), http = require("http"), fs = require("fs"), path = require("path");
const out = process.argv[2], root = path.resolve(__dirname, "../../strcad_cad_analysis/mobile");
const MIME = { ".js": "text/javascript", ".css": "text/css", ".html": "text/html" };
(async () => {
  const srv = http.createServer((q, r) => { const f = path.join(root, decodeURIComponent(q.url.split("?")[0])); fs.readFile(f, (e, b) => { r.writeHead(e ? 404 : 200, { "content-type": MIME[path.extname(f)] || "application/octet-stream" }); r.end(e ? "" : b); }); }).listen(0);
  const b = await chromium.launch(), pg = await b.newPage({ viewport: { width: 1280, height: 800 } }), errs = [];
  pg.on("pageerror", (e) => errs.push(e.message)); pg.on("dialog", (d) => d.accept());
  await pg.goto(`http://localhost:${srv.address().port}/modules/insp/index.html`); await pg.waitForFunction(() => typeof PREP !== "undefined" && TU.S.items.size > 0);
  for (const [name, kind] of [["drill", "천공기"], ["build", "건축물"]]) {
    await pg.evaluate(async ([kind, name]) => {
      const { T, S } = TU, J = T.jobs([1, 2]), all = J.flatMap((j) => T.rounds(j.id));
      let L = all.filter((x) => x.data.l === kind);
      if (!L.length) { T.put([{ kind: "round", team: J[0].team, job: J[0].id, data: Object.assign({}, all[0].data, { l: kind, t: "본관", r: "1차", i: 900 }) }]); L = J.flatMap((j) => T.rounds(j.id)).filter((x) => x.data.l === kind); }
      if (name === "drill") {                                  // 1차(보완 있음) → 2차가 이어받음
        T.edit(L[0].id, { data: { r: "1차", i: 0, bad: [["dri-8", "지반 지지", "철판이 부족함"], ["bs-2", "출입방지 시설", "울타리 일부가 빠짐"]] } });
        if (L.length < 2 || L[1].job !== L[0].job || L[1].data.t !== L[0].data.t) T.put([{ kind: "round", team: L[0].team, job: L[0].job, data: Object.assign({}, L[0].data, { r: "2차", i: 901, bad: undefined }) }]);
        L = T.rounds(L[0].job).filter((x) => x.data.l === kind && x.data.t === L[0].data.t);
      }
      const x = L[name === "drill" ? 1 : 0]; T.edit(x.id, { data: { rep: 1, del: "", cl: "", act: "2026-12-12", au: x.data.au && x.data.au[0] ? x.data.au : ["I1a", "이나래"] } });
      const own = "demo|" + x.id, stage = name === "drill" ? IFORM.guess(kind, 1, L.length) : IFORM.FORMS.find((f) => f.match.test(kind)).sheets[0][3][0], F = IFORM.of(kind, stage); let n = 0;
      const shot = async (w, h, hue, t) => { const c = document.createElement("canvas"); c.width = w; c.height = h; const g = c.getContext("2d"); g.fillStyle = `hsl(${hue} 45% 62%)`; g.fillRect(0, 0, w, h); g.fillStyle = "#fff"; g.font = `${w / 8}px sans-serif`; g.fillText(t, w / 10, h / 2); return new Promise((ok) => c.toBlob(ok, "image/jpeg", 0.8)); };
      const add = async (id, tall) => { const w = tall ? 480 : 640, h = tall ? 640 : 480, blob = await shot(w, h, (n * 37) % 360, id), p = { id: "p" + String(++n).padStart(3, "0"), own, at: Date.UTC(2026, 11, 12, 1, n), blob, th: blob, w, h, raw: false }; PST.put(p); return p.id; };
      const d = { own, stage, m: {}, rate: {}, note: {}, my: {}, con: {}, rep: {}, fix: {}, auto: {}, inf: { date: "2027-01-08", client: "가온개발", tilt: "0.4도", maker: "가상중기" } };
      for (const c of F.items) { if (c.id === "x-map" || c.id === "bs-7") continue; d.m[await add(c.id, c.sec === "doc")] = c.id; }
      F.checks.forEach((c, i) => { d.rate[c.id] = i % 7 === 3 ? "보완" : i % 9 === 8 ? "해당 없음" : "양호"; }); d.note[F.checks[3].id] = "동측 이동 구간 철판이 벌어짐."; d.my[F.checks[1].id] = "두 줄로\n직접 쓴 <글> & 확인"; d.con[F.secs[1].id] = "직접 쓴 결론입니다.";
      const two = await add("둘째"); d.m[two] = F.checks[0].id; d.rep[F.checks[0].id] = two; await add("남은 사진"); if (name === "drill") d.fix = { "dri-8": "조치됨", "bs-2": "아직" };
      PST.save(d); await PREP.open(x.id); 
    }, [kind, name]);
    for (const [label, ext] of [["PC 프로그램용 자료", "zip"], ["워드 파일", "docx"], ["한글 파일", "hwpx"]]) {
      await pg.evaluate(() => document.querySelectorAll(".pr-top .seg button")[2].click()); await pg.click(".pr-top .mk");
      const [dl] = await Promise.all([pg.waitForEvent("download"), pg.click(`button.op.o3:has-text("${label}")`)]); await dl.saveAs(path.join(out, `${name}.${ext}`)); await pg.waitForTimeout(200);
    }
    await pg.click(".pr-top .bk");
  }
  await b.close(); srv.close(); if (errs.length) { console.error(errs.join("\n")); process.exit(1); }
})().catch((e) => { console.error(e); process.exit(1); });
