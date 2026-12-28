// 표 칸 합치기 · 문단 모양 · 쪽 여백과 머리말 · 목차를 진짜 브라우저로: node web_form.js 주소 폴더 → 한 줄에 하나씩 "ok 이름" · "FAIL 이름 …"      (test_web.py 가 부름)
const { chromium } = require("playwright"), fs = require("fs");
(async () => {
  const [url, dir] = process.argv.slice(2), b = await chromium.launch(), c = await b.newContext({ viewport: { width: 1600, height: 950 }, acceptDownloads: true }), p = await c.newPage(), errs = [];
  p.setDefaultTimeout(8000); p.on("pageerror", e => errs.push(e.stack));
  const ok = (n, v, x = "") => console.log(v ? "ok" : "FAIL", n, v ? "" : JSON.stringify(x)), shot = n => process.env.SHOT && p.screenshot({ path: `${process.env.SHOT}/${n}.png` });
  const idle = async (ms = 100) => { await p.waitForTimeout(ms); await p.waitForFunction(() => document.getElementById("sv").textContent.startsWith("저장됨")); await p.waitForTimeout(60); }, typed = () => idle(850);
  const a = s => p.locator(`[data-a="${s}"]`), src = s => p.locator(`.sheet [data-src="${s}"]`), menu = async (m, s) => { await a("mn:" + m).click(); await a(s).click(); await idle(); };
  await p.goto(url); await p.waitForSelector(".sheet .e"); await a("mode:fin").click(); await idle();

  // 표: 끌어서 고르고 합치기, 아래와 합치기, 나누기
  const con = src("c:all:0").last(); await con.scrollIntoViewIfNeeded(); await con.click(); await menu("ins", "add:table");
  const T = p.locator(".b[data-my], .b", { has: p.locator("table.l", { hasText: "제목" }) }).last(), td = (y, x) => T.locator("tr").nth(y).locator("td").nth(x), size = async () => [await T.locator("td").count(), await T.locator("[rowspan],[colspan]").count()];
  await td(1, 0).click(); await p.keyboard.type("왼쪽"); await p.keyboard.press("Tab"); await p.keyboard.type("오른쪽"); await typed();
  const drag = async (A, B) => { const r = await A.boundingBox(), s = await B.boundingBox(); await p.mouse.move(r.x + 20, r.y + r.height / 2); await p.mouse.down(); await p.mouse.move(s.x + s.width / 2, s.y + s.height / 2, { steps: 5 }); await p.mouse.up(); };
  await drag(td(1, 0), td(2, 1)); ok("끌어서 칸 고르기", await T.locator("td[data-cs]").count() == 4); await shot("pick"); await menu("tbl", "tb:mr");
  ok("위아래까지 합치기", await td(1, 0).getAttribute("rowspan") == "2" && await td(1, 0).getAttribute("colspan") == "2" && (await td(1, 0).textContent()) == "왼쪽 오른쪽", await T.innerHTML());
  await td(1, 0).click(); await menu("tbl", "split"); ok("합친 칸 풀기", (await size()).join() == "9,0", await size());
  await td(1, 2).click(); await menu("tbl", "tb:md"); ok("아래와 합치기", await td(1, 2).getAttribute("rowspan") == "2"); await shot("merged");
  await td(1, 0).click(); await a("split").click(); await p.locator(".dl [name=rows]").fill("2"); await p.locator(".dl [name=cols]").fill("2"); await shot("split"); await p.locator(".dl .p").click(); await idle(); ok("칸 나누기", await T.locator("tr").count() == 4 && await td(0, 0).getAttribute("colspan") == "2", await T.innerHTML());
  await td(1, 0).click(); await td(2, 1).click({ modifiers: ["Shift"] }); ok("Shift 로 고르기", await T.locator("td[data-cs]").count() == 4); await a("tb:bg=#fff4cc").click(); await idle(); ok("고른 칸 모두 바탕색", await T.locator('td[style*="fff4cc"], td[style*="255, 244, 204"]').count() == 4, await T.innerHTML());

  // 문단 모양
  await con.click(); await a("mn:fmt").click(); await a("para").click(); await p.locator(".dl [name=how]").selectOption("1"); await p.locator(".dl [name=ind]").fill("6"); await p.locator(".dl [name=li]").fill("10"); await p.locator(".dl [name=sa]").fill("8"); await shot("para"); await p.locator(".dl .p").click(); await idle();
  ok("들여쓰기", /margin-left:\s*10mm.*text-indent:\s*6mm/.test(await con.getAttribute("style")), await con.getAttribute("style"));
  await con.click(); await p.keyboard.press("Control+End"); await p.keyboard.type("!"); await typed(); ok("들여 쓴 글 이어 치기", (await con.textContent()).endsWith("!"));
  await a("para").click(); await p.locator(".dl [name=how]").selectOption("-1"); await p.locator(".dl [value=all]").check(); await p.locator(".dl .p").click(); await idle(); const ind = await p.locator('.sheet .e[data-ind="-6"]').count(); ok("같은 문단 모두", ind > 3, ind); await shot("all");
  await con.click(); await a("para").click(); await p.locator(".dl [value=all]").check(); await p.locator(".dl [name=clear]").click(); await idle(); ok("처음 모양으로", await p.locator(".sheet .e[data-ind]").count() == 0);

  // 쪽 여백 · 머리말 · 쪽 번호
  await a("mn:pag").click(); await a("paper:mar").click(); await p.locator(".dl [name=left]").fill("30"); await p.locator(".dl [name=top]").fill("35"); await shot("margin"); await p.locator(".dl .p").click(); await idle(300);
  ok("쪽 여백", await p.evaluate(() => getComputedStyle(document.querySelector(".sheet")).paddingLeft.startsWith("113"))); ok("글이 쪽을 넘치지 않음", !(await p.evaluate(() => [...document.querySelectorAll(".sheet")].some(s => s.offsetHeight > 297 * 3.7796 + 2))));
  ok("표가 여백 안에", !(await p.evaluate(() => [...document.querySelectorAll(".sheet table")].some(t => t.offsetWidth > 160 * 3.7796 + 2))));
  await a("paper:hf").click(); await p.locator(".dl [name=hd]").fill("새 머리말"); await p.locator(".dl [name=hda]").selectOption("LEFT"); await p.locator(".dl [name=ft]").fill("구조사무소"); await shot("head"); await p.locator(".dl .p").click(); await idle(); ok("머리말", await p.locator(".sheet .tt").nth(1).textContent() == "새 머리말" && await p.locator(".sheet .tt").first().textContent() == "" && (await p.locator(".sheet .no").nth(1).textContent()).includes("구조사무소"));
  const toc = p.locator(".toc tr"), n0 = +(await toc.nth(3).locator("td").nth(1).textContent()); await p.locator(".sheet .no").nth(4).dblclick(); await p.locator(".dl [name=no]").selectOption("- 1 -"); await p.locator(".dl [name=n1]").fill("1"); await p.locator(".dl .p").click(); await idle(); ok("쪽 번호", (await p.locator(".sheet .no").nth(4).textContent()).includes("- 4 -") && +(await toc.nth(3).locator("td").nth(1).textContent()) == n0 - 1);

  // 목차
  await a("mn:toc").click(); await a("toc:here").click(); const t = toc.nth(2).locator(".e"), n = await toc.count(); await t.first().click(); await p.keyboard.press("Control+A"); await p.keyboard.type("고친 목차"); await t.nth(1).click(); await p.keyboard.press("Control+A"); await p.keyboard.type("99"); await typed(); ok("목차 글과 번호", await t.first().textContent() == "고친 목차" && await t.nth(1).textContent() == "99");
  await a("toc:add").click(); await idle(); await p.keyboard.type("손으로 넣은 줄"); await typed(); ok("목차 줄 추가", await toc.count() == n + 1 && await toc.nth(3).locator(".e").first().textContent() == "손으로 넣은 줄"); await shot("toc");
  await a("toc:del").click(); await idle(); ok("목차 줄 빼기", await toc.count() == n); await con.click(); await menu("toc", "toc:put"); ok("본문 글을 목차에", await toc.count() == n + 1);
  await a("toc:auto").click(); await a("yes").click(); await idle(); ok("목차 처음대로", await toc.count() == n && await t.nth(1).textContent() != "99");
  await p.evaluate(() => { window.showSaveFilePicker = undefined; });
  for (const e of ["hwpx", "docx", "pdf"]) { await a("exm").click(); const d = p.waitForEvent("download"); await a("exp:" + e).click(); await a("yes").click(); await (await d).saveAs(`${dir}/form.${e}`); ok("내보내기 " + e, fs.statSync(`${dir}/form.${e}`).size > 5000); await idle(); }
  ok("오류 없음", !errs.length, errs.slice(0, 3)); await b.close();
})().catch(e => { console.log("FAIL 멈춤", e.message.slice(0, 900)); process.exit(1); });
