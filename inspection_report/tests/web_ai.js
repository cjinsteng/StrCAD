/* AI와 작업 칸: 이름 가리기 · 사진 골라 보내기 · 로컬 AI 받기.  node web_ai.js 주소 */
const { chromium } = require("playwright");
(async () => {
  const [url] = process.argv.slice(2), b = await chromium.launch(), p = await b.newPage({ viewport: { width: 1600, height: 950 } }), errs = [], ok = (n, v, x) => console.log(v ? "ok" : "틀림", n, v ? "" : JSON.stringify(x) ?? "");
  p.on("pageerror", e => errs.push(e.message)); p.on("console", m => m.type() == "error" && !/404/.test(m.text()) && errs.push(m.text()));
  const a = s => p.locator(`#ai [data-a="${s}"]`), ab = () => p.locator("#ab").textContent(), shot = async n => process.env.SHOT && p.locator("#ai").screenshot({ path: `${process.env.SHOT}/w_${n}.png` });
  await p.goto(url); await p.waitForSelector(".sheet .e"); await p.locator("#aib").click(); await a("aiuse:claude").waitFor(); await shot("pick");
  ok("연결 넷", await p.locator("#ab .pk").count() == 4);

  await a("aiuse:claude").click(); await a("aiagree").waitFor(); ok("안내에 가린다고 나옴", (await ab()).includes("[현장명1]")); await shot("gate");
  await a("aiveil").click(); await p.locator("#ab td", { hasText: "다온지구" }).first().waitFor(); ok("가린 말 목록", (await ab()).includes("[현장명1]") && (await ab()).includes("이나래"));
  await p.locator("#vw").fill("항목a"); await p.waitForTimeout(700); ok("쓰는 글이 지워지지 않음", await p.locator("#vw").inputValue() == "항목a");
  await a("aipeek").click(); const pv = p.locator("#al .pv pre"); await pv.waitFor(); const t = await pv.textContent(); ok("보낼 글 미리 보기", t.includes("[현장명1]") && t.includes("[가린말1]") && !/다온지구|이나래|항목a/.test(t), t.slice(0, 200)); await shot("veil");
  await a("aiveilon").click(); await p.waitForTimeout(300); ok("끄기", !(await p.locator("#vo").isChecked()) && !(await ab()).includes("[현장명1]")); await a("aiveilon").click(); await p.waitForTimeout(300); ok("켜기", await p.locator("#vo").isChecked() && (await ab()).includes("[현장명1]"));
  await a("aiveil").click(); await a("aiagree").click();
  await p.locator("#aq").fill("다온지구 사진 봐줘"); await p.keyboard.press("Enter"); await a("aipk:P1").waitFor(); ok("사진 고르기", (await ab()).includes("고른 2장") && (await ab()).includes("간판")); await a("aipk:P1").click(); ok("한 장 빼기", (await ab()).includes("고른 1장")); await shot("photos"); await a("aiok:1").click();
  await p.locator(".mg.ai", { hasText: "다온지구는 양호" }).waitFor(); ok("답에서 되돌림", !(await p.locator("#al").textContent()).includes("[현장명")); ok("가림 표시", (await ab()).includes("이름 가림 켬")); await shot("answer");

  await a("aiset").click(); await a("aiuse:local").click(); await p.locator("#ab .md2").first().waitFor(); ok("모델 목록", await p.locator("#ab .md2").count() == 4 && (await ab()).includes("권함") && (await ab()).includes("메모리가 모자람")); await shot("models");
  await a("aipull:gemma4:e4b-it-qat").click(); await p.waitForFunction(() => /\d+%/.test(document.getElementById("ab").textContent)); ok("받는 중", (await ab()).includes("받는 중")); await shot("pull");
  await p.locator("#aq").waitFor(); ok("받으면 바로 씀", (await ab()).includes("로컬 AI · Gemma 4 E4B") && !(await ab()).includes("이름 가림"));
  await p.locator("#aq").fill("안녕"); await p.keyboard.press("Enter"); await p.locator(".mg.ai", { hasText: "여기서 답함" }).waitFor(); ok("로컬로 답함", true);
  await a("ailoc").click(); ok("모델 바꾸기", (await ab()).includes("쓰는 중")); await a("ailoc").click(); ok("닫기", await p.locator("#aq").count() == 1);
  { // 좌우 칸의 너비 바꾸기
    const wide = c => p.locator(c).evaluate(e => e.offsetWidth), drag = async (i, d) => { const g = await p.locator(".grip").nth(i).boundingBox(), x = g.x + g.width / 2, y = g.y + 200; await p.mouse.move(x, y); await p.mouse.down(); await p.mouse.move(x + d / 2, y); await p.mouse.move(x + d, y); await p.mouse.up(); await p.waitForTimeout(80); };
    await p.setViewportSize({ width: 1500, height: 900 }); if (await p.locator("#ai").isHidden()) await p.click("#aib"); await p.waitForTimeout(200); const l = await wide(".da"), a = await wide("#ai"), r = await wide(".re");
    await drag(0, 90); await drag(1, -70); ok("끌어서 넓힘", Math.abs(await wide(".da") - l - 90) < 3 && Math.abs(await wide("#ai") - a - 70) < 3 && Math.abs(r - await wide(".re") - 160) < 5, [l, a, r, await wide(".da"), await wide("#ai"), await wide(".re")]);
    await drag(0, -900); await drag(1, 900); ok("가장 좁은 너비", await wide(".da") == 170 && await wide("#ai") == 280, [await wide(".da"), await wide("#ai")]);
    await drag(1, -1400); ok("종이 자리는 남김", await wide(".re") >= 379, await wide(".re")); ok("기억함", /strcad_w_\w+=l170\.a\d+/.test(await p.evaluate(() => document.cookie)), await p.evaluate(() => document.cookie));
    await p.click('#ai [data-a="ai"]'); await p.waitForTimeout(100); ok("AI 칸을 닫으면 경계도 없음", await p.locator(".grip:visible").count() == 1); await p.click("#aib"); await p.waitForTimeout(100);
    await p.locator(".grip").nth(0).dblclick(); await p.locator(".grip").nth(1).dblclick(); await p.waitForTimeout(80); ok("두 번 누르면 처음 너비", await wide(".da") == l && await wide("#ai") == a, [await wide(".da"), await wide("#ai")]);
  }
  ok("오류 없음", !errs.length, errs.slice(0, 3)); await b.close();
})().catch(e => { console.log("FAIL 멈춤", e.message.slice(0, 900)); process.exit(1); });
