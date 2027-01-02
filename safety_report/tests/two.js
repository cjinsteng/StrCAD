// 편집 창 오른쪽에 다른 장을 보기 전용으로      node two.js 주소 신호파일 [그림파일]   (신호파일을 만들면 다른 사람이 06 을 고쳐 보냄)
const { chromium } = require("playwright"), fs = require("fs");
(async () => {
  const [url, go, shot] = process.argv.slice(2), br = await chromium.launch(), c = await br.newContext({ viewport: { width: 1500, height: 900 }, deviceScaleFactor: shot ? 2 : 1 }), p = await c.newPage(), errs = [];
  const ok = (n, v, x = "") => console.log(v ? "ok" : "FAIL", n, v ? "" : JSON.stringify(x));
  p.setDefaultTimeout(12000); p.on("pageerror", e => errs.push(e.stack)); p.on("console", m => m.type() == "error" && errs.push(m.text()));
  await p.goto(url); await p.waitForSelector(".r"); await p.goto(new URL("/edit?id=04", url).href); await p.waitForSelector(".bd .e"); await p.waitForTimeout(300);
  await p.click("#twb"); await p.selectOption("#vk", "06"); const f = p.frameLocator("#vf"); await f.locator(".bd .e").first().waitFor();
  const all = async () => (await f.locator(".bd").allTextContents()).join("");
  ok("수정 중인 장도 보임", (await all()).includes("손상") && (await f.locator("#nt").textContent()).includes("박점검 님이 수정 중입니다"), await f.locator("#nt").textContent());
  ok("고칠 수 없음", !(await f.locator('[contenteditable="true"]').count()));
  const box = async s => (await p.locator(s).boundingBox()), x = await box("#mn .re"), y = await box("#vw"); ok("반반", Math.abs(x.width - y.width) < 30 && y.x > x.x, [x, y]);
  ok("왼쪽 종이가 칸에 맞음", await p.evaluate(() => document.querySelector("#cv").scrollWidth <= document.querySelector("#cv").clientWidth + 1));
  await f.locator("#hs").selectOption({ index: 2 }); await p.waitForTimeout(200); ok("차례로 이동", await f.locator("#cv").evaluate(e => e.scrollTop) > 300);
  await p.click("#lfb"); ok("왼쪽 칸 켜기", await p.locator(".da").isVisible()); await p.click("#lfb");
  const e = p.locator("#cv .e", { hasText: "연면적은" }); await e.click(); await p.keyboard.press("End"); await p.keyboard.type(" 덧붙임"); await p.waitForTimeout(900); ok("왼쪽은 그대로 고침", (await p.locator("#cv").textContent()).includes("덧붙임"));
  fs.writeFileSync(go, ""); const at = await f.locator("#cv").evaluate(e => e.scrollTop);
  await f.locator(".bd", { hasText: "새 손상표" }).first().waitFor({ state: "attached" }); ok("새로 보낸 것이 그 자리에서 바뀜", Math.abs(await f.locator("#cv").evaluate(e => e.scrollTop) - at) < 5);
  await p.waitForSelector("#nw .nw"); ok("편집 중에도 위에 알림", (await p.locator("#nw").textContent()).includes("외관조사 · 박점검 님이 수정했습니다"), await p.locator("#nw").textContent());
  if (shot) await p.screenshot({ path: shot });
  await p.click('#nw [data-n="ok"]'); ok("확인하면 사라짐", !(await p.locator("#nw .nw").count()));
  await p.selectOption("#vk", "부록 1"); await f.locator(".pdf img[src]").first().waitFor(); ok("PDF 도", !(await f.locator("header").count()));
  await p.locator("#vw [data-a=two]").click(); ok("닫기", await p.locator(".da").isVisible() && !(await p.locator("#vw").isVisible()));
  ok("오류 없음", !errs.length, errs); await br.close();
})().catch(e => { console.log("FAIL", e.message); process.exit(1); });
