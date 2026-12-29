// 편집 화면을 진짜 브라우저로 눌러 봄: node web.js 주소 폴더 PDF → 한 줄에 하나씩 "ok 이름" · "FAIL 이름 …"      (test_web.py 가 부름)
const { chromium } = require("playwright"), fs = require("fs");
(async () => {
  const [url, dir, pdf] = process.argv.slice(2), b = await chromium.launch(), c = await b.newContext({ viewport: { width: 1600, height: 950 }, acceptDownloads: true }), p = await c.newPage(), errs = [];
  p.setDefaultTimeout(8000); p.on("pageerror", e => errs.push(e.stack));
  const ok = (n, v, x = "") => console.log(v ? "ok" : "FAIL", n, v ? "" : JSON.stringify(x));
  const idle = async (ms = 100) => { await p.waitForTimeout(ms); await p.waitForFunction(() => document.getElementById("sv").textContent.startsWith("저장됨")); await p.waitForTimeout(60); };
  const typed = () => idle(850), all = async () => (await p.locator(".sheet .e").allTextContents()).join("\n"), src = s => p.locator(`.sheet [data-src="${s}"]`), a = s => p.locator(`[data-a="${s}"]`);
  await p.goto(url); await p.waitForSelector(".sheet .e"); await idle();
  ok("글이 쪽을 넘치지 않음", !(await p.evaluate(() => [...document.querySelectorAll(".sheet")].some(s => s.offsetHeight > 297 * 3.7796 + 2))));

  // 한 곳을 고치면 모두 바뀌고, 커서가 그대로 있어 이어서 침
  const site = src("r:site"); await site.nth(1).click(); await p.keyboard.press("Control+A"); await p.keyboard.type("새현장 A동"); await typed();
  ok("현장명이 모든 곳에서 바뀜", (await site.allTextContents()).every(x => x == "새현장 A동"), await site.allTextContents());
  await p.keyboard.type("!"); await typed(); ok("이어서 침", await site.first().textContent() == "새현장 A동!");
  await p.keyboard.press("Control+z"); await idle(); ok("되돌리기", await site.first().textContent() == "새현장 A동"); await p.keyboard.press("Control+y"); await idle(); ok("다시", await site.first().textContent() == "새현장 A동!");
  const day = src("r:act").first(), d0 = await day.textContent(); await day.click(); await p.keyboard.press("Control+A"); await p.keyboard.type("엉터리"); await p.locator("#dn").click(); await idle();
  ok("틀린 날짜는 되돌아옴", await day.textContent() == d0 && (await p.locator("#say").textContent()).includes("날짜"));

  // 한글 조합: 저장되는 동안에도 글자가 깨지거나 빠지지 않음
  const cdp = await c.newCDPSession(p), comp = async L => { for (const t of L) { await cdp.send("Input.imeSetComposition", { text: t, selectionStart: t.length, selectionEnd: t.length }); await p.waitForTimeout(30); } await cdp.send("Input.insertText", { text: L[L.length - 1] }); };
  const con = () => src("c:all:0").last(); await con().scrollIntoViewIfNeeded(); await con().click(); await p.keyboard.press("Control+End");
  for (const s of [["ㅎ", "하", "한"], ["ㄱ", "그", "글"], [" "]]) await comp(s);
  await cdp.send("Input.imeSetComposition", { text: "시", selectionStart: 1, selectionEnd: 1 }); await p.waitForTimeout(900); await comp(["시", "시험"]); await p.waitForTimeout(710); await comp(["ㅈ", "중"]); await comp(["ㅇ", "요"]); await typed();
  ok("한글 조합", (await con().textContent()).endsWith("한글 시험중요"), await con().textContent());
  await p.keyboard.press("Enter"); await p.keyboard.type("새 줄"); await typed(); await p.keyboard.type("X"); await typed();
  ok("엔터 = 다음 문단", await src("c:all:1").textContent() == "새 줄X" && (await con().textContent()).endsWith("시험중요"), await all());

  // 채우기
  await a("gr:item").click(); await p.locator(".row").nth(1).click(); await a("rate:보완").click(); await idle(); await p.locator("#f1").fill("볼트 하나가 풀림"); await typed(); ok("평가 → 자동 글", (await all()).includes("볼트 하나가 풀림. 보완이 필요함"));
  await p.locator("#dn").click(); const n = await p.locator("#fm .lk").count(); await p.locator(".pt").last().dragTo(p.locator(".row").nth(1)); await idle(); ok("사진을 항목에 끌어 놓기", await p.locator("#fm .lk").count() == n + 1);

  // 다듬기
  await a("mode:fin").click(); await idle(); await con().scrollIntoViewIfNeeded(); await con().click(); await p.keyboard.press("End"); await p.keyboard.press("Shift+Home"); await p.keyboard.press("Control+b"); await idle(); await p.locator("#fz").selectOption("16"); await idle();
  ok("굵게 · 크기", /font-weight:\s*700.*font-size:\s*16pt/.test(await con().innerHTML()), await con().innerHTML());
  await a("mn:ins").click(); await a("add:h2").click(); await idle(); await p.keyboard.press("Control+A"); await p.keyboard.type("추가 검토"); await typed();
  await a("mn:ins").click(); await a("add:table").click(); await idle(); await p.keyboard.type("첫 칸"); await p.keyboard.press("Tab"); await p.keyboard.type("둘째"); await typed(); await a("mn:tbl").click(); await a("tb:mg").click(); await idle(); ok("칸 합치기", await p.locator('.sheet td[colspan="2"]').count() == 1);
  await p.locator(".pt").first().click(); await a("mn:ins").click(); await a("add:pic").click(); await idle(); const pic = p.locator("td.pic[data-own]"); await pic.click(); const w = (await pic.boundingBox()).width; await a("size:12").click(); await idle(); ok("사진 넣고 키우기", (await pic.boundingBox()).width > w);
  await a("mn:pag").click(); const pg = await p.locator(".sheet").count(); await a("pgadd").click(); await idle(); ok("쪽 추가", await p.locator(".sheet").count() > pg);
  await a("mn:pag").click(); await a("pgdel").click(); await a("yes").click(); await idle(); ok("쪽 지우기", await p.locator(".sheet").count() == pg);

  // PDF 에서 잘라 쓰기
  await a("src:pdf").click(); const [f] = await Promise.all([p.waitForEvent("filechooser"), a("pdf").click()]); await f.setFiles(pdf); await idle(); await p.waitForFunction(() => document.querySelector("#pdf img")?.naturalWidth); const r = await p.locator("#pdf").boundingBox();
  await p.mouse.move(r.x + 30, r.y + 40); await p.mouse.down(); await p.mouse.move(r.x + 150, r.y + 160, { steps: 4 }); await p.mouse.up(); await idle(); ok("PDF 잘라 사진으로", await p.locator('.pt[aria-pressed="true"]').count() == 1); await p.locator('.pt[aria-pressed="true"]').click();

  // AI와 작업
  await a("ai").first().click(); await a("aiuse:claude").click(); await a("aiagree").waitFor(); ok("구독 연결", (await p.locator("#ab a.btn").getAttribute("href")).includes("claude.ai/settings")); await a("aiagree").click(); await p.locator("#aq").fill("안녕"); await p.keyboard.press("Enter"); await p.locator(".mg.ai", { hasText: "구독으로 답함" }).waitFor(); ok("구독 이름", (await p.locator("#ab").textContent()).includes("Claude 구독 · Max"));
  await a("aiset").click(); await a("aiuse:codex").click(); await a("ailogin").waitFor(); ok("로그인 안내", (await p.locator("#ab").textContent()).includes("비밀번호는 OpenAI의 화면에만 넣고") && (await p.locator("#ab code").textContent()) == "codex login"); await a("ailogin").click(); await a("aiagree").waitFor(); ok("단추로 로그인", true); await a("ailogout").click(); await a("yes").click(); await a("ailogin").waitFor(); ok("로그아웃", true); if (process.env.SHOT) await p.locator("#ai").screenshot({ path: process.env.SHOT + "/out.png" }); await a("ailogin").click(); await a("aiagree").waitFor(); ok("다시 로그인", true); await a("aiagree").click(); await a("ailogout").waitFor(); if (process.env.SHOT) await p.locator("#ai").screenshot({ path: process.env.SHOT + "/foot.png" }); await a("ailogout").click(); if (process.env.SHOT) await p.screenshot({ path: process.env.SHOT + "/ask.png" }); await a("no").click(); ok("로그아웃 그만두기", await a("aiask").count() == 1); await a("aiset").click(); await a("aiuse:key").click(); await p.locator("#ak").fill("sk-ant-x"); await a("aikey").click(); await p.locator("#aq").fill("종합결론을 다듬어줘"); await p.keyboard.press("Enter"); await a("aiok:1").click(); await p.locator('[data-a^="aiapply:all"]').click(); await idle(400);
  ok("AI 표 · 장", (await all()).includes("AI가 넣은 칸") && (await all()).includes("제4장 AI가 넣은 장")); ok("AI 제안 적용", (await all()).includes("AI가 다듬은 결론") && (await all()).includes("AI가 더한 문단")); await p.locator(".pt").first().click(); ok("고른 사진 함께", await p.locator("#ap img").count() == 1); await a("ainopic").click(); ok("고른 사진 빼기", await p.locator("#ap img").count() == 0); await p.locator(".pt").first().click(); await p.locator('.sheet td.pic').first().click(); await p.locator("#ap img").waitFor({ timeout: 3000 }).catch(() => {}); ok("종이의 사진 고르기", await p.locator("#ap img").count() == 1); await p.locator("#dn").click(); await a("undo").click(); await idle(); ok("AI 제안 한 번에 되돌리기", !/AI가/.test(await all()));

  // 제안한 뒤에 바뀐 글: 카드가 물어보고, 그래도 하면 들어감
  await p.locator("#aq").fill("두 번 고쳐줘"); await p.keyboard.press("Enter"); await p.locator('[data-a^="aiapply:all"]').last().waitFor(); await p.locator('[data-a^="aiapply:all"]').last().click(); await p.locator(".lt").waitFor();
  ok("바뀐 글은 물어봄", (await p.locator(".lt").textContent()).includes("첫째로 고침") && (await all()).includes("첫째로 고침")); if (process.env.SHOT) await p.screenshot({ path: process.env.SHOT + "/late.png" }); await p.locator('[data-a^="aiforce:"]').click(); await idle(400); ok("그래도 하기", (await all()).includes("둘째로 고침") && !(await all()).includes("첫째로 고침"));
  await p.locator(".sheet .b td .e, .sheet .b td[data-id]").last().click(); await a("mn:tbl").click(); const n0 = await p.locator(".sheet").count(); await a("brk:1").click(); await idle(400); ok("표를 다음 쪽으로", await p.locator(".sheet").count() >= n0 && !(await a("undo").isDisabled())); if (process.env.SHOT) await p.screenshot({ path: process.env.SHOT + "/brk.png" }); await a("brk:0").click(); await idle(400); ok("앞쪽에 잇기", await p.locator(".sheet").count() == n0);
  await p.evaluate(() => { window.showSaveFilePicker = undefined; });
  for (const e of ["hwpx", "docx", "pdf"]) { await a("exm").click(); const d = p.waitForEvent("download"); await a("exp:" + e).click(); await a("yes").click(); await (await d).saveAs(`${dir}/out.${e}`); ok("내보내기 " + e, fs.statSync(`${dir}/out.${e}`).size > 5000); await idle(); }
  ok("오류 없음", !errs.length, errs.slice(0, 3)); await b.close();
})().catch(e => { console.log("FAIL 멈춤", e.message.slice(0, 900)); process.exit(1); });
