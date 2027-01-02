// 먼저 고칠 것: 파일을 넣은 뒤, 처음 여는 편집 창에서      node first.js 주소 새파일 [그림파일]
const { chromium } = require("playwright");
(async () => {
  const [url, file, shot] = process.argv.slice(2), br = await chromium.launch(), c = await br.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: shot ? 2 : 1 }), p = await c.newPage(), errs = [];
  const ok = (n, v, x = "") => console.log(v ? "ok" : "FAIL", n, v ? "" : JSON.stringify(x));
  p.setDefaultTimeout(8000); p.on("pageerror", e => errs.push(e.stack));
  await p.goto(url); await p.waitForSelector(".r"); await p.waitForTimeout(400); await p.waitForFunction(() => !document.querySelector("#look").disabled);
  await p.setInputFiles("#fi", file); await p.waitForSelector("dialog[open] .fs");
  const t = await p.locator("#dlg").textContent(); ok("넣은 뒤 알림", t.includes("먼저 고칠 것 4건") && t.includes("제2편 3장. 외관조사") && t.includes("연면적: 12,999㎡"), t);
  ok("창이 넘치지 않음", await p.evaluate(() => { const d = document.querySelector("#dlg"); return d.scrollWidth <= d.clientWidth + 1 && d.getBoundingClientRect().bottom < innerHeight; }));
  if (shot) await p.screenshot({ path: shot });
  await p.locator("#dlg .fk", { hasText: "층수" }).locator("input").uncheck(); await p.click("#dlg button.p"); await p.waitForTimeout(300); await p.waitForFunction(() => !document.querySelector("#look").disabled);
  ok("고른 것만 반영", (await p.locator('.r[data-id="06"]').textContent()).includes("반영할 것 1"), await p.locator('.r[data-id="06"]').textContent());
  const [e] = await Promise.all([p.waitForEvent("popup"), p.locator('.r[data-id="05"] [data-a="edit"]').click()]); e.setDefaultTimeout(8000); e.on("pageerror", x => errs.push(x.stack));
  await e.waitForSelector("dialog.fst[open]"); const u = await e.locator(".fst").textContent(); ok("처음 여는 창에서 알림", u.includes("먼저 고칠 것 2건") && u.includes("위치: 경기도 가나시"), u);
  if (shot) await e.screenshot({ path: shot.replace(".png", "2.png") });
  await e.click(".fst button.p"); await e.waitForFunction(() => [...document.querySelectorAll(".bd")].some(x => x.textContent.includes("12,999㎡"))); ok("창에서 반영", !(await e.locator(".bd").allTextContents()).join("").includes("9,876.5"));
  await e.reload(); await e.waitForSelector(".bd .e"); await e.waitForTimeout(600); ok("다시 열면 묻지 않음", !(await e.locator("dialog[open]").count()));
  ok("오류 없음", !errs.length, errs); await br.close();
})().catch(e => { console.log("FAIL", e.message); process.exit(1); });
