// AI 의 제안을 적용하기 전에 보고서 모습으로 보는 창: node trial.js 주소      (test_web.py 가 부름.  제안 셋 = 글 고치기 · 절 넣기 · 지우기)
const { chromium } = require("playwright");
(async () => {
  const url = process.argv[2], shot = process.argv[3], br = await chromium.launch(), p = await br.newPage({ viewport: { width: 1500, height: 950 } }), errs = [];
  p.setDefaultTimeout(8000); p.on("pageerror", e => errs.push(e.stack)); p.on("console", m => m.type() == "error" && errs.push(m.text()));
  const ok = (n, v, x = "") => console.log(v ? "ok" : "FAIL", n, v ? "" : JSON.stringify(x));
  const live = () => p.locator("#cv").textContent(), side = i => p.locator(i ? "#tb" : "#ta"), lit = k => p.evaluate(k => [...CSS.highlights.get(k)].map(r => r.toString()).join("|"), k), on = i => side(i).locator(".t-on").first().evaluate(x => { const r = x.getBoundingClientRect(), c = x.closest(".cv").getBoundingClientRect(); return r.top >= c.top - 1 && r.top < c.bottom; });
  await p.goto(new URL(url).origin + "/?" + new URL(url).search.slice(1)); await p.goto(new URL(url).origin + "/edit?id=10"); await p.waitForSelector("#cv .e"); const t0 = await live();
  await p.click("#aib"); await p.fill("#aq", "다듬어줘"); await p.keyboard.press("Enter"); await p.click('[data-a="aitry:0"]'); await p.waitForSelector("#tv .t-on");
  ok("보고서는 그대로", await live() == t0 && await p.locator("#un").isDisabled());
  ok("지금 · 바뀐 뒤", !(await side(0).textContent()).includes("AI가 고친 글") && (await side(1).textContent()).includes("AI가 고친 글") && await on(0) && await on(1));
  ok("바뀐 글만 색으로", (await lit("now")).includes("AI가 고친") && !(await lit("now")).includes("균열의 진전") && (await lit("was")).length > 0, [await lit("was"), await lit("now")]);
  ok("줄 너비를 두 쪽 다 맞춤", await p.evaluate(() => ["#ta", "#tb"].every(c => (L => L.length && L.every(x => x.fit || x.closest(".loose")))([...document.querySelector(c + " .t-on").closest(".sheet").querySelectorAll(".ln[data-w]")]))));
  ok("고칠 수 없음", await p.locator("#tv [contenteditable]").count() == 0 && await p.evaluate(() => document.getElementById("mn").inert));
  if (shot) await p.screenshot({ path: shot });
  await p.click('[data-t="next"]'); ok("다음: 새로 들어갈 절", await side(1).locator(".t-nu.t-on").count() == 1 && (await p.locator("#tn").textContent()) == "2 / 3" && await on(1));
  await p.click('[data-t="next"]'); ok("다음: 없어질 글", (await side(0).locator(".t-go.t-on").textContent()).includes("누수를 확인") && await on(0) && !(await side(1).textContent()).includes("누수를 확인"));
  await p.hover("#ta"); await p.mouse.wheel(0, -4000); await p.waitForTimeout(300); ok("한쪽을 굴리면 다른 쪽도", await p.evaluate(() => document.querySelector("#ta").scrollTop < 5 && document.querySelector("#tb").scrollTop < 60), await p.evaluate(() => ["#ta", "#tb"].map(x => document.querySelector(x).scrollTop)));
  await p.keyboard.press("Control+z"); await p.keyboard.press("Escape"); ok("Esc 로 닫기", await p.locator("#tv").count() == 0 && await live() == t0 && !await p.evaluate(() => document.getElementById("mn").inert));
  await p.click('[data-a="aitry:all:1"]'); await p.waitForSelector("#tv .t-on"); await p.click('[data-t="ok:0"]'); await p.waitForFunction(() => document.querySelectorAll(".ti2").length == 2);
  ok("[이것 적용] 하면 나머지가 남음", (await live()).includes("AI가 고친 글") && !(await live()).includes("긴급 조치") && (await side(0).textContent()).includes("AI가 고친 글"));
  await p.click('[data-t="no:1"]'); await p.waitForFunction(() => document.querySelectorAll(".ti2").length == 1); ok("[안 씀]", !(await side(1).textContent()).includes("지붕 방수층이 없음") && (await side(1).textContent()).includes("누수를 확인") == (await p.locator(".ti2").textContent()).includes("글 넣기"));
  await p.click('[data-t="ok:0"]'); await p.waitForSelector("#tv", { state: "detached" }); ok("마지막 것까지 하면 닫힘", (await live()).includes("긴급 조치") && (await live()).includes("누수를 확인") && await p.locator('[data-a^="aitry"]').count() == 0);
  await p.click("#un"); await p.click("#un"); await p.waitForTimeout(400); ok("되돌리기", await live() == t0);
  ok("오류 없음", !errs.length, errs); await br.close();
})().catch(e => { console.log("FAIL", e.message); process.exit(1); });
