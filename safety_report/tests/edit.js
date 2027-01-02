// 장 편집 창을 진짜 브라우저로 눌러 봄: node edit.js 주소 → 한 줄에 하나씩 "ok 이름" · "FAIL 이름 …"      (test_web.py 가 부름, 7장과 목차가 들어 있어야 함)
const { chromium } = require("playwright");
(async () => {
  const url = process.argv[2], shot = process.argv[3], br = await chromium.launch(), p = await br.newPage({ viewport: { width: 1500, height: 950 } }), errs = [];
  p.setDefaultTimeout(8000); p.on("pageerror", e => errs.push(e.stack)); p.on("console", m => m.type() == "error" && errs.push(m.text()));
  const diff = (a, b) => { const n = [...a].findIndex((c, i) => c != b[i]); return [a.length, b.length, a.slice(n - 30, n + 50), b.slice(n - 30, n + 50)]; };
  const ok = (n, v, x = "") => console.log(v ? "ok" : "FAIL", n, v ? "" : JSON.stringify(x));
  const idle = async () => { await p.waitForTimeout(120); await p.waitForFunction(() => document.querySelector("#sv").textContent && document.querySelector("#sv").textContent != "저장하는 중"); await p.waitForTimeout(80); };
  const e = t => p.locator(".sheet .e", { hasText: t }), txt = () => p.locator("#cv").textContent(), toc = () => p.locator(".oc span").allTextContents(), say = () => p.locator("#say").textContent();
  await p.goto(url); await p.waitForSelector(".r");
  const [w] = await Promise.all([p.waitForEvent("popup").catch(() => null), p.locator('.r[data-id="10"] [data-a="edit"]').click()]);
  if (w) await w.close();
  await p.goto(new URL(url).origin + "/edit?id=10"); await p.waitForSelector(".sheet .e"); await idle();
  ok("새 창으로 열림", !!w);
  ok("차례", (await toc()).some(t => t.startsWith("7.1 ")) && (await toc()).some(t => t.startsWith("7.2 ")), await toc());
  const h = e("7.2 주요 유지관리 사항").last(), t0 = await txt();
  // 글
  await h.click(); await p.keyboard.press("End"); await p.keyboard.type(" 및 점검"); await p.waitForTimeout(900); await idle();
  ok("제목을 고치면 차례와 표지도", (await toc()).some(t => t == "7.2 주요 유지관리 사항 및 점검") && await e("7.2 주요 유지관리 사항 및 점검").count() == 2, await toc());
  await p.keyboard.press("Enter"); await p.keyboard.type("새로 쓴 문단"); await p.keyboard.press("Enter"); await p.keyboard.type("둘째 문단"); await p.waitForTimeout(900); await idle();
  ok("Enter 로 문단 나누기", await e("새로 쓴 문단").count() == 1 && await e("둘째 문단").count() == 1, await e("문단").allTextContents());
  await p.route("**/ed/do*", async r => { await new Promise(f => setTimeout(f, 350)); r.continue(); });                                   // 느린 PC 에서 빨리 칠 때
  for (const t of ["하나", "둘", "셋"]) { await p.keyboard.press("Enter"); await p.keyboard.type("빠른 " + t, { delay: 15 }); } await p.waitForTimeout(900); await idle(); await p.unroute("**/ed/do*");
  ok("답을 기다리는 동안 친 글", (await e("빠른").allTextContents()).join() == "빠른 하나,빠른 둘,빠른 셋", await e("빠른").allTextContents());
  await e("둘째 문단").click(); await p.keyboard.press("Home"); await p.keyboard.press("Backspace"); await idle(); await p.keyboard.type("+"); await p.waitForTimeout(900); await idle();
  ok("Backspace 로 붙이기, 커서도 그 자리", (await txt()).includes("새로 쓴 문단+둘째 문단"), await e("문단").allTextContents());
  for (let i = 0; i < 30 && await p.locator("#un").isEnabled(); i++) { await p.click("#un"); await idle(); }
  const t9 = await txt(); ok("끝까지 되돌리기", t9 == t0, diff(t9, t0));
  // 절
  await e("7.2 주요 유지관리 사항").last().click(); await p.click('#lb [data-a="add:h1=end"]'); await idle(); await p.keyboard.type("긴급 조치"); await p.waitForTimeout(900); await idle();
  ok("절 넣기", (await toc()).some(t => t == "7.3 긴급 조치") && await e("7.3 긴급 조치").count() == 2 && (await p.locator(".bd .e").last().textContent()) == "7.3 긴급 조치", await toc());
  await e("7.1 보수").last().click(); await p.click('[data-a="mn:ins"]'); await p.click('[data-a="dsec"]'); await p.click('dialog [data-a="yes"]'); await idle();
  ok("절을 지우면 번호가 당겨짐", (await toc()).filter(t => /^7\.\d+ /.test(t)).join() == "7.1 주요 유지관리 사항,7.2 긴급 조치", await toc());
  await p.click("#un"); await idle();
  // 표
  const tb = p.locator(".bd table", { hasText: "물량" }).first(), td = tb.locator("td .e").nth(12), rows = () => tb.locator("tr").count(), r0 = await rows();
  await td.click(); await p.click('[data-a="mn:tbl"]');
  await p.click('[data-a="tb:down"]'); await idle(); ok("줄 넣기", await rows() == r0 + 1, await rows());
  await p.click("#un"); await idle(); ok("줄 되돌리기", await rows() == r0);
  await td.click(); await p.click('[data-a="mn:fmt"]'); await p.keyboard.press("Control+A"); await p.click('[data-a="sty:b"]'); await idle(); ok("굵게", await td.evaluate(x => +getComputedStyle(x.querySelector("[data-c]") || x).fontWeight >= 600));
  await p.click('[data-a="lt:rep"]'); await p.fill("#ra", "유지관리"); await p.fill("#rb", "점검관리"); await p.click('[data-a="rep"]'); await idle(); ok("모두 바꾸기", !(await txt()).includes("유지관리") && (await say()).includes("바꿨습니다"), await say());
  // AI
  await p.click("#aib"); await p.waitForSelector("#aq"); await p.fill("#aq", "다듬어줘"); await p.keyboard.press("Enter"); await p.waitForSelector('[data-a="aiapply:0"]');
  if (shot) await p.screenshot({ path: shot });
  ok("AI 제안은 누르기 전에는 안 들어감", !(await txt()).includes("AI가 고친 글"));
  await p.click('[data-a="aiapply:0"]'); await idle(); await p.waitForTimeout(300); ok("[적용]", (await txt()).includes("AI가 고친 글"));
  await p.click('#ai [data-a="ai"]');
  // 보내기
  await p.click('[data-a="lt:chk"]'); await idle(); await p.waitForTimeout(500); ok("검사", !(await p.locator("#lf").textContent()).includes("검사하는 중"));
  await p.click("#sd"); await p.waitForFunction(() => document.querySelector("#say").textContent.startsWith("보냈습니다")); await idle();
  ok("보내면 목차 파일도", (await say()).includes("목차도"), await say()); ok("보낸 파일과 같음", (await p.locator("#sv").textContent()) == "보낸 파일과 같습니다");
  const t1 = await txt(); await p.reload(); await p.waitForSelector(".sheet .e"); await idle(); const t2 = await txt(); ok("다시 열어도 그대로", t2 == t1, diff(t2, t1));
  for (const x of [1500, 1100]) { await p.setViewportSize({ width: x, height: 760 }); ok("가로로 넘치지 않음 " + x, await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)); }
  { // 좌우 칸의 너비 바꾸기
    const wide = c => p.locator(c).evaluate(e => e.offsetWidth), drag = async (i, d) => { const g = await p.locator(".grip:visible").nth(i).boundingBox(), x = g.x + g.width / 2, y = g.y + 200; await p.mouse.move(x, y); await p.mouse.down(); await p.mouse.move(x + d / 2, y); await p.mouse.move(x + d, y); await p.mouse.up(); await p.waitForTimeout(80); };
    await p.setViewportSize({ width: 1500, height: 900 }); if (await p.locator("#ai").isHidden()) await p.click("#aib"); await p.waitForTimeout(200); const l = await wide(".da"), a = await wide("#ai"), r = await wide(".re");
    await drag(0, 90); await drag(1, -70); ok("끌어서 넓힘", Math.abs(await wide(".da") - l - 90) < 3 && Math.abs(await wide("#ai") - a - 70) < 3 && Math.abs(r - await wide(".re") - 160) < 5, [l, a, r, await wide(".da"), await wide("#ai"), await wide(".re")]);
    await drag(0, -900); await drag(1, 900); ok("가장 좁은 너비", await wide(".da") == 170 && await wide("#ai") == 280, [await wide(".da"), await wide("#ai")]);
    await drag(1, -1400); ok("종이 자리는 남김", await wide(".re") >= 379, await wide(".re")); ok("기억함", /strcad_w_\w+=l170\.a\d+/.test(await p.evaluate(() => document.cookie)), await p.evaluate(() => document.cookie));
    await p.click('#ai [data-a="ai"]'); await p.waitForTimeout(100); ok("AI 칸을 닫으면 경계도 없음", await p.locator(".grip:visible").count() == 1); await p.click("#aib"); await p.waitForTimeout(100);
    await p.locator(".grip:visible").nth(0).dblclick(); await p.locator(".grip:visible").nth(1).dblclick(); await p.waitForTimeout(80); ok("두 번 누르면 처음 너비", await wide(".da") == l && await wide("#ai") == a, [await wide(".da"), await wide("#ai")]);
  }
  ok("오류 없음", !errs.length, errs); await br.close();
})().catch(e => { console.log("FAIL", e.message); process.exit(1); });
