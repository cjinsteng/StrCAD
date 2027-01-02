// 보고서 창을 진짜 브라우저로 눌러 봄: node web.js 주소 파일… → 한 줄에 하나씩 "ok 이름" · "FAIL 이름 …"      (test_web.py 가 부름)
const { chromium } = require("playwright");
(async () => {
  const [url, a, b, odd] = process.argv.slice(2), br = await chromium.launch(), p = await br.newPage({ viewport: { width: 1440, height: 900 } }), errs = [];
  p.setDefaultTimeout(8000); p.on("pageerror", e => errs.push(e.stack));
  const ok = (n, v, x = "") => console.log(v ? "ok" : "FAIL", n, v ? "" : JSON.stringify(x));
  const idle = async () => { await p.waitForTimeout(250); await p.waitForFunction(() => !document.querySelector("#look").disabled); await p.waitForTimeout(80); };
  const row = k => p.locator(`.r[data-id="${k}"]`), pick = async k => { await row(k).locator(".nm").click(); await idle(); };
  await p.goto(url); await p.waitForSelector(".r");
  ok("본보고서와 부록", (await p.locator(".ls h2").allTextContents()).join() === "본보고서0 / 16 완료장 넣기,부록0 / 18 완료부록 넣기", await p.locator(".ls h2").allTextContents());
  ok("처음은 작업 전", (await p.locator("#sum").textContent()).endsWith("작업 전 34"));
  await p.setInputFiles("#fi", [a, b, odd]); await p.waitForSelector("dialog[open]");
  await p.selectOption("#w0", "부록 1"); await p.click("dialog button.p"); await idle();
  ok("파일을 제자리에 넣음", (await p.locator("#sum").textContent()).includes("작성 중 3"), await p.locator("#sum").textContent());
  await p.click('[data-a="pics"]'); await idle(); ok("그림 모으기", (await p.locator("body").textContent()).includes("꺼낼 그림이 없습니다"));
  await pick("11"); ok("쪽이 밀린 것을 제안", (await p.locator("#sd").textContent()).includes("Ⅱ-141쪽에서 시작"), await p.locator("#sd").textContent());
  await p.locator('.f [data-a="fix"]').first().click(); await idle(); ok("고치기", !(await p.locator("#sd").textContent()).includes("Ⅱ-141쪽에서 시작") && await p.locator(".v").count() === 2, await p.locator("#sd").textContent());
  const f = p.frameLocator("#df"), cmp = async () => { await p.click('.v [data-a="diff"]'); await f.locator("#tv .t-on").first().waitFor(); };
  await cmp(); ok("보낸 기록 비교", (await f.locator("#ta").textContent()).length > 50 && (await f.locator("#tn").textContent()).startsWith("1 / ") && await f.locator('[data-t^="ok"],[data-t^="no"]').count() === 0 && await p.locator('.v [data-a="diff"]').count() === 1, await f.locator(".tl2").textContent());
  await p.keyboard.press("Escape"); await p.waitForSelector("#df", { state: "detached" }); ok("비교만 하면 그대로", await p.locator(".v").count() === 2);
  await cmp(); await f.locator('[data-t="back"]').click(); await idle(); ok("비교 창에서 되돌리기", await p.locator(".v").count() === 3 && (await p.locator("#sd").textContent()).includes("Ⅱ-141쪽에서 시작"), await p.locator("#sd").textContent());
  await p.locator('.v [data-a="back"]').first().click(); await idle(); ok("되돌린 것을 다시", !(await p.locator("#sd").textContent()).includes("Ⅱ-141쪽에서 시작"));
  await p.locator('.v [data-a="back"]').last().click(); await idle(); ok("되돌리기", (await p.locator("#sd").textContent()).includes("Ⅱ-141쪽에서 시작"));
  await p.selectOption('select.s[data-id="11"]', "완료"); await idle(); ok("완료로 바꿈", (await p.locator("#sum").textContent()).startsWith("완료 1"));
  await p.fill("#note", "금액 <b>확인</b>"); await p.locator("#sum").click(); await idle(); ok("메모", await p.inputValue("#note") === "금액 <b>확인</b>", await p.inputValue("#note"));
  await pick("10"); await p.locator('#sd [data-a="open"]').click(); await idle(); ok("열기", !(await row("10").locator('[data-a="send"]').count()));
  await p.waitForTimeout(700); await p.evaluate(() => fresh()); await row("10").locator('[data-a="send"]').click(); await idle();
  ok("고친 것 보내기", !(await row("10").locator('[data-a="send"]').count()) && (await p.locator("#sd").textContent()).includes("고쳐서 보냄"), await p.locator("#sd").textContent());
  const [v] = await Promise.all([p.waitForEvent("popup"), row("부록 1").locator('[data-a="edit"]').click()]); v.on("pageerror", e => errs.push(e.stack)); await v.waitForFunction(() => document.querySelector(".pdf img")?.naturalWidth > 100);
  ok("PDF 도 창에서 봄", (await v.locator("#no").textContent()) === "1 / 1쪽", await v.locator("#no").textContent()); await v.close();
  for (const w of [1440, 1100]) { await p.setViewportSize({ width: w, height: 760 }); ok("가로로 넘치지 않음 " + w, await p.evaluate(() => [...document.querySelectorAll(".r, aside, header")].every(e => e.scrollWidth <= e.clientWidth + 1))); }
  ok("오류 없음", !errs.length, errs); await br.close();
})().catch(e => { console.log("FAIL", e.message); process.exit(1); });
