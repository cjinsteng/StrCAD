// 여러 명이 함께: 장 넣기 · 지우기 · 수정 중 표시 · 반영 · 참여 · 요청 · 알림      node team.js 김의주소 박의주소 [그림파일]
const { chromium } = require("playwright");
(async () => {
  const [ua, ub, shot] = process.argv.slice(2), br = await chromium.launch(), errs = [];
  const open = async u => { const c = await br.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: shot ? 2 : 1 }), p = await c.newPage(); p.setDefaultTimeout(8000); p.on("pageerror", e => errs.push(e.stack)); await p.goto(u); await p.waitForSelector(".r"); return p; };
  const ok = (n, v, x = "") => console.log(v ? "ok" : "FAIL", n, v ? "" : JSON.stringify(x));
  const idle = async p => { await p.waitForTimeout(250); await p.waitForFunction(() => !document.querySelector("#look").disabled); await p.waitForTimeout(80); };
  const row = (p, k) => p.locator(`.r[data-id="${k}"]`), pick = async (p, k) => { await row(p, k).locator(".nm").click(); await idle(p); }, fresh = async p => { await p.evaluate(() => fresh()); await idle(p); };
  const names = p => p.locator(".ls section").first().locator(".nm").allTextContents();
  const a = await open(ua), b = await open(ub); await idle(a); await idle(b);
  // 참여 · 요청
  await a.click('[data-a="join"]'); await idle(a); await a.click('[data-a="invite"]'); await a.fill("#iv", "박점검"); await a.click("dialog button.p"); await idle(a);
  ok("요청", (await a.locator("#pp").textContent()).includes("박점검 · 요청함"), await a.locator("#pp").textContent());
  await fresh(b); ok("요청이 보임", (await b.locator("#pp").textContent()).includes("김진단 님이 함께 만들자고"), await b.locator("#pp").textContent());
  await b.click('[data-a="join"]'); await idle(b); await fresh(a); ok("참여", (await a.locator(".pp .ch").allTextContents()).join() === "김진단,박점검", await a.locator(".pp .ch").allTextContents());
  // 수정 중
  await pick(a, "06"); const [e] = await Promise.all([a.waitForEvent("popup"), row(a, "06").locator('[data-a="edit"]').click()]); e.on("pageerror", x => errs.push(x.stack)); e.setDefaultTimeout(8000); await e.waitForSelector(".bd .e");
  await fresh(b); await pick(b, "06"); ok("수정 중이면 못 엶", await row(b, "06").locator('[data-a="edit"]').isDisabled() && (await row(b, "06").textContent()).includes("김진단 님 수정 중") && (await b.locator("#sd").textContent()).includes("김진단 님이 수정 중입니다"), await row(b, "06").textContent());
  // 고쳐 보내면 다른 장에 제안
  await e.click('[data-a="lt:rep"]'); await e.fill("#ra", "12,345.67"); await e.fill("#rb", "12,999.10"); await e.click('[data-a="rep"]'); await e.waitForTimeout(500);
  await e.click("#sd"); await e.waitForFunction(() => document.querySelector("#say").textContent.includes("다른 장에도")); await e.close({ runBeforeUnload: false }); await a.waitForTimeout(400);
  await fresh(b); ok("잠금이 풀림", !(await row(b, "06").locator('[data-a="edit"]').isDisabled()), await row(b, "06").textContent());
  ok("반영할 것 표시", (await row(b, "05").textContent()).includes("반영할 것 1"), await row(b, "05").textContent());
  ok("위에 알림", (await b.locator("#nw").textContent()).includes("제2편 3장. 외관조사 · 김진단 님이 수정했습니다") && !(await a.locator("#nw .nw").count()), await b.locator("#nw").textContent());
  if (shot) await b.screenshot({ path: shot.replace(".png", "_news.png") });
  await b.click('#nw [data-n="go"]'); await idle(b); await fresh(b); ok("알림에서 보기", !(await b.locator("#nw .nw").count()) && (await b.locator("#sd h2").textContent()).includes("외관조사"), await b.locator("#nw").textContent());
  await pick(b, "05"); await b.fill("#note", "메모"); await b.locator("#sum").click(); await idle(b);
  // 알림
  await b.selectOption("#to", { label: "김진단" }); await b.fill("#tk", "연면적을 <b>확인</b>해 주세요"); await b.click('[data-a="talk"]'); await idle(b);
  await fresh(a); await pick(a, "05"); ok("알림이 옴", (await row(a, "05").textContent()).includes("알림 1") && (await a.locator(".v.me").textContent()).includes("연면적을 <b>확인</b>해 주세요"), await row(a, "05").textContent());
  if (shot) await a.screenshot({ path: shot });
  await a.click('[data-a="ack"]'); await idle(a); ok("알림 확인", !(await row(a, "05").textContent()).includes("알림"));
  await b.locator('#sd [data-a="take"]').first().click(); await idle(b); ok("반영", !(await row(b, "05").textContent()).includes("반영할 것") && (await b.locator("#sd").textContent()).includes("다른 장에 맞춰 고침"), await b.locator("#sd").textContent());
  // 장 넣기 · 지우기
  await b.locator('[data-a="addpart"]').first().click(); await b.fill("#an", "추가 조사"); await b.selectOption("#aw", "05"); await b.click("dialog button.p"); await idle(b);
  ok("장 넣기", (await names(b)).slice(8, 12).join() === "제2편 1장. 시설물 개요,제2편 2장. 기초자료 조사,제2편 3장. 추가 조사,제2편 4장. 외관조사", await names(b));
  const k = await b.locator(".r", { hasText: "추가 조사" }).getAttribute("data-id"); await pick(b, k); await b.click('#sd [data-a="remove"]'); await b.click("dialog button.p"); await idle(b);
  ok("장 지우기", !(await names(b)).join().includes("추가 조사") && (await b.locator(".gn").textContent()).includes("추가 조사"), await names(b));
  await b.locator(".gn summary").click(); await b.locator(`.gn [data-id="${k}"]`).click(); await idle(b); ok("되살리기", (await names(b))[10] === "제2편 3장. 추가 조사", await names(b));
  for (const w of [1440, 1100]) { await a.setViewportSize({ width: w, height: 760 }); ok("가로로 넘치지 않음 " + w, await a.evaluate(() => [...document.querySelectorAll(".r, aside, header, .pp")].every(e => e.scrollWidth <= e.clientWidth + 1))); }
  ok("오류 없음", !errs.length, errs); await br.close();
})().catch(e => { console.log("FAIL", e.message); process.exit(1); });
