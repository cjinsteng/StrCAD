// 일정관리 화면을 진짜 브라우저로 눌러 봄: node web.js 주소 [그림 폴더] → 한 줄에 하나씩 "ok 이름" · "FAIL 이름 …"      (test_web.py 가 부름)
const { chromium } = require("playwright");
(async () => {
  const [url, shots] = process.argv.slice(2), b = await chromium.launch(), c = await b.newContext({ viewport: { width: 1600, height: 950 }, permissions: [] }), p = await c.newPage(), errs = [];
  p.setDefaultTimeout(6000); p.on("pageerror", (e) => errs.push(e.stack)); p.on("console", (m) => { if (m.type() === "error") errs.push(m.text()); });
  const ok = (n, v, x = "") => console.log(v ? "ok" : "FAIL", n, v ? "" : JSON.stringify(x)), K = (k) => p.keyboard.press(k), type = (t) => p.keyboard.type(t);
  const evs = () => p.evaluate(() => TEAM.all("ev").map((x) => x.data)), cell = (r, col) => p.locator(`td[data-r="${r}"][data-c="${col}"]`), txt = async (r, col) => (await cell(r, col).textContent()).trim(), find = async (f) => (await evs()).filter(f);
  await p.goto(url); await p.waitForFunction(() => window.TEAM && TEAM.S.mode === "live");
  const D = await p.evaluate(() => { const m = WEEK.monday(TEAM.today()); return Array.from({ length: 14 }, (_, i) => TEAM.addDay(m, i)); }), T0 = await p.evaluate(() => TEAM.today());

  // 업무홈: 적으면 오늘 할 일과 주간표에
  await p.locator('[data-f="td-s"]').fill("한빛 주차장"); await p.locator('[data-f="td-sub"]').click(); await type("하중 검토"); await K("Enter");
  await p.locator(".todo .td", { hasText: "하중 검토" }).waitFor(); ok("할 일 적기", (await find((d) => d.sub === "하중 검토" && d.s === "한빛 주차장" && d.d0 === T0 && d.type === "업무")).length === 1, await evs());
  ok("이어서 적을 수 있음", await p.evaluate(() => document.activeElement.dataset.f === "td-sub" && document.activeElement.value === ""));
  await p.getByRole("button", { name: "날짜 없이" }).click(); await p.locator('[data-f="td-s"]').fill(""); await p.locator('[data-f="td-sub"]').fill("기준 정리"); await K("Enter"); ok("날짜 없는 일", (await find((d) => d.sub === "기준 정리" && !d.d0)).length === 1);
  await p.locator(".td", { hasText: "하중 검토" }).getByRole("checkbox").click(); ok("완료 표시", (await find((d) => d.sub === "하중 검토"))[0].ok === 1); await p.locator(".td", { hasText: "하중 검토" }).getByRole("checkbox").click();
  await p.locator(".td", { hasText: "하중 검토" }).hover(); await p.locator(".td", { hasText: "하중 검토" }).first().locator(".bt.sm").first().click(); ok("다음 날에도", (await find((d) => d.sub === "하중 검토")).length === 2);
  await p.locator(".td", { hasText: "기준 정리" }).hover(); await p.locator(".td", { hasText: "기준 정리" }).getByRole("button", { name: "지우기" }).click(); ok("할 일 지우기", !(await find((d) => d.sub === "기준 정리")).length); await p.locator(".undo .bt").click(); ok("지운 것 되돌리기", (await find((d) => d.sub === "기준 정리")).length === 1);

  // 주간표. 줄 0 ~ 2 = 팀장, 3 ~ 5 = 나, 6 ~ 8 = 다음 사람 (다음 주 = +사람 수 × 3)
  await p.getByRole("tab", { name: "캘린더" }).click(); await p.locator(".wt_").first().waitFor(); const ppl = await p.locator(".wt_").first().locator(".pn").allTextContents(), N = ppl.length * 3; ok("두 주 · 사람마다 세 줄", (await p.locator(".wt_").count()) === 2 && (await p.locator(".wt_").first().locator("tbody td.bi").count()) >= N, ppl);
  const r = N + 6;                                                                              // 다음 주, 셋째 사람 첫 줄 (빈 칸)
  await cell(r, 0).click(); await type("가람 주차타워"); await K("Tab"); await type("도면 검토"); await K("Enter");
  ok("현장명과 업무", (await txt(r, 0)) === "가람 주차타워" && (await txt(r, 1)) === "도면 검토" && (await find((d) => d.sub === "도면 검토"))[0].d0 === D[7], [await txt(r, 0), await txt(r, 1)]);
  ok("아래 칸으로 · 사람은 그 줄 사람", (await p.evaluate(() => TEAM.all("ev").find((x) => x.data.sub === "도면 검토").data.w[0][1])) === ppl[2]);
  // 한글 조합: 첫 글자부터, 조합 중에 Enter
  const cdp = await c.newCDPSession(p), comp = async (L) => { for (const t of L) await cdp.send("Input.imeSetComposition", { text: t, selectionStart: t.length, selectionEnd: t.length }); };
  await comp(["ㅎ", "하", "한"]); await cdp.send("Input.insertText", { text: "한" }); await comp(["ㄱ", "그", "글"]); await p.evaluate(() => { const e = document.querySelector(".ed"); e.dispatchEvent(new KeyboardEvent("keydown", { key: "Process", code: "Enter", keyCode: 229, isComposing: true, bubbles: true })); }); await cdp.send("Input.insertText", { text: "글" }); await K("Enter"); await p.waitForTimeout(120);
  ok("한글 조합", (await txt(r + 1, 1)) === "한글" && !(await txt(r + 2, 1)), [await txt(r + 1, 1), await txt(r + 2, 1)]);
  ok("한 칸만 내려감", await p.evaluate((x) => { const f = document.querySelector(".fr").getBoundingClientRect(), t = document.querySelector(`td[data-r="${x}"][data-c="1"]`).getBoundingClientRect(); return Math.abs(f.top - t.top) < 3; }, r + 2));
  // 끌어서 채우기, 되돌리기
  await cell(r, 0).click(); await cell(r, 1).click({ modifiers: ["Shift"] }); const h = await p.locator(".fr b").boundingBox(), to = await cell(r, 7).boundingBox(); await p.mouse.move(h.x + 4, h.y + 4); await p.mouse.down(); await p.mouse.move(to.x + 10, to.y + 8, { steps: 6 }); await p.mouse.up();
  ok("옆으로 채우기", (await find((d) => d.sub === "도면 검토" && d.s === "가람 주차타워")).length === 4, (await evs()).length); await K("Control+z"); ok("한 번에 되돌리기", (await find((d) => d.sub === "도면 검토")).length === 1); await K("Control+y"); ok("다시", (await find((d) => d.sub === "도면 검토")).length === 4);
  // 여러 칸에 같은 글
  await cell(r + 2, 1).click(); await cell(r + 2, 5).click({ modifiers: ["Shift"] }); await type("자료 정리"); await K("Control+Enter"); ok("Ctrl+Enter", (await find((d) => d.sub === "자료 정리" && !d.s)).length === 3, await find((d) => d.sub === "자료 정리"));
  // 휴가 · 파견 · 완료 · 취소선 · 색
  const q = +(await p.locator(".wt_").nth(1).locator("tbody tr", { has: p.locator(".pn", { hasText: ppl[3] }) }).locator("td.s").first().getAttribute("data-r")); await cell(q, 1).click(); await cell(q + 2, 5).click({ modifiers: ["Shift"] }); await p.locator('[data-k="t:휴가"]').click(); ok("휴가 단추: 하루에 하나", (await find((d) => d.type === "휴가")).length === 3, await find((d) => d.type === "휴가")); ok("하루 칸이 모두 칠해짐", (await cell(q + 2, 2).getAttribute("class")).includes("k-r"));
  await cell(q + 1, 7).click(); await type("인천 진단 파견"); await K("Enter"); await cell(q + 1, 9).click(); await type("오후반차"); await K("Enter"); ok("글을 보고 종류를 알아챔", (await find((d) => d.type === "파견" && d.sub === "인천 진단 파견")).length === 1 && (await find((d) => d.s === "오후반차"))[0].tm === "오후", await evs());
  await cell(r, 1).click(); await p.locator('[data-k="ok"]').click(); await cell(r, 3).click(); await p.locator('[data-k="x"]').click(); await cell(r, 5).click(); await p.locator(".dot.k-y").click(); ok("완료 · 취소선 · 색", (await cell(r, 0).getAttribute("class")).includes("k-g") && (await cell(r, 2).getAttribute("class")).includes("cut") && (await cell(r, 5).getAttribute("class")).includes("k-y"));
  // 비고
  await cell(r, 14).click(); await type("1/10 준공"); await K("Enter"); await type("자문회의 미정"); await K("Enter"); ok("비고", (await txt(r, 14)) === "1/10 준공" && (await txt(r + 1, 14)) === "자문회의 미정" && (await find((d) => d.type === "비고" && d.d0 === D[7])).length === 2);
  // 지우기: 업무 칸만 지우면 현장명은 남고, 둘 다 지우면 없어짐
  await cell(r, 7).click(); await K("Delete"); ok("내용만 지우기", (await txt(r, 6)) === "가람 주차타워" && !(await txt(r, 7))); await cell(r, 6).click(); await K("Delete"); ok("둘 다 지우면 일정이 없어짐", !(await txt(r, 6)) && (await find((d) => d.d0 === D[10] && d.w && d.w[0][1] === ppl[2])).length === 0, [await txt(r, 6), await find((d) => d.d0 === D[10])]);
  // Esc
  await cell(r + 1, 1).click(); await type("버릴 글"); await K("Escape"); ok("Esc 는 버림", (await txt(r + 1, 1)) === "한글");

  // 여러 날 · 여러 사람 일정의 한 칸만 고치기
  await p.evaluate(([a, z]) => { const P = TEAM.S.people; TEAM.put({ kind: "ev", team: 1, data: { type: "현장", s: "두 사람 현장", sub: "조사", d0: a, d1: z, tm: "종일", w: P.slice(1, 3).map((x) => [x.id, x.name]) } }); }, [D[0], D[4]]);
  const r2 = await p.evaluate(() => +[...document.querySelectorAll("td.s")].find((e) => e.textContent === "두 사람 현장" && +e.dataset.r >= 3).dataset.r); await cell(r2, 5).click(); await type("실내 정리"); await K("Enter");
  const J = await find((d) => d.s === "두 사람 현장"), days = (n) => J.filter((d) => d.w.some((w) => w[1] === n)).map((d) => [d.d0, d.d1, d.sub]).sort();
  ok("그 칸만 떼어 냄", JSON.stringify(days(ppl[1])) === JSON.stringify([[D[0], D[1], "조사"], [D[2], "", "실내 정리"], [D[3], D[4], "조사"]]) && JSON.stringify(days(ppl[2])) === JSON.stringify([[D[0], D[4], "조사"]]), J); await K("Control+z"); ok("떼어 낸 것 되돌리기", (await find((d) => d.s === "두 사람 현장")).length === 1);

  // 구글 시트에서 붙여넣기 (합친 칸 · 색 · 취소선), 엑셀 · 글, 표 안에서 복사
  const paste = (html, text) => p.evaluate(([h, t]) => { const d = new DataTransfer(); if (h) d.setData("text/html", h); d.setData("text/plain", t); document.querySelector(".ed").dispatchEvent(new ClipboardEvent("paste", { clipboardData: d, bubbles: true, cancelable: true })); }, [html, text]);
  await cell(0, 0).click(); await K("Control+z").catch(() => {}); await K("Control+y"); await cell(N + 0, 0).click();
  await paste(`<google-sheets-html-origin><table><tbody><tr><td>다온<br>업무시설</td><td colspan="2" style="background-color:#d9ead3">보고서 검토 및 수정(완료)</td><td style="text-decoration:line-through">새봄 센터</td><td colspan="2" style="text-decoration:line-through">부록 작성</td><td></td><td colspan="2" style="background-color:#f4cccc">연차(휴가)</td></tr><tr><td></td><td colspan="2" style="background-color:rgb(217, 210, 233)">인천 진단 파견</td><td></td><td colspan="2" style="background-color:#fff2cc">4시 퇴근</td></tr></tbody></table>`, "x");
  const L = (await evs()).filter((d) => d.d0 >= D[7] && d.w && d.w[0][1] === ppl[0]); const g = (s) => L.find((d) => (d.sub + d.s).includes(s)) || {};
  ok("구글 시트 붙여넣기", g("보고서 검토").ok === 1 && g("보고서 검토").s === "다온\n업무시설" && g("부록").x === 1 && g("부록").s === "새봄 센터" && g("연차").type === "휴가" && g("연차").d0 === D[9] && g("인천").type === "파견" && g("4시").c === "y", L);
  await cell(N + 2, 0).click(); await paste("", '마루 센터\t"두 줄\n업무"\r\n'); ok("글 붙여넣기", (await find((d) => d.s === "마루 센터" && d.sub === "두 줄\n업무")).length === 1);
  const clip = await p.evaluate(() => { const d = new DataTransfer(); document.querySelector(".ed").dispatchEvent(new ClipboardEvent("copy", { clipboardData: d, bubbles: true, cancelable: true })); return d.getData("text/plain"); }); ok("복사", clip.startsWith("마루 센터"), clip);

  // 아래로 넘치면 줄이 늘어남
  await p.evaluate((d) => { const m = TEAM.S.people[1]; TEAM.put([1, 2, 3, 4].map((i) => ({ kind: "ev", team: 1, data: { type: "업무", s: "", sub: "겹침" + i, d0: d, d1: "", tm: "종일", w: [[m.id, m.name]] } }))); }, D[11]); ok("넘치면 줄이 늘어남", (await p.locator("td.w", { hasText: "겹침" }).count()) === 4);
  if (shots) await p.screenshot({ path: shots + "/week.png" });
  // 적는 중에 새 자료가 와도 글이 그대로
  await cell(r + 1, 9).click(); await type("쓰는 중"); await p.evaluate(() => TEAM.poke()); await type("입니다"); await K("Enter"); ok("쓰는 중에 새 자료", (await txt(r + 1, 9)) === "쓰는 중입니다" || (await find((d) => d.sub === "쓰는 중입니다")).length === 1);

  // 굵게 · 별표 · 구름마크 · 더한 색.  글자 칸은 그대로고, 복사해도 따라감
  const hr = await p.locator("td.w", { hasText: "한글" }).getAttribute("data-r"); await cell(hr, 1).click(); await K("Control+b"); await p.locator('[data-k="star"]').click(); await p.locator('[data-k="cl"]').click(); await p.locator(".dot.k-o").click(); const dk = (await find((d) => d.sub === "한글"))[0], kc = await cell(hr, 1).getAttribute("class");
  ok("굵게 · 별표 · 구름 · 주황", dk.b === 1 && dk.star === 1 && dk.cl === 1 && dk.c === "o" && / b\b/.test(kc) && / cl\b/.test(kc) && kc.includes("k-o") && (await txt(hr, 1)) === "★ 한글" && (await cell(hr, 1).evaluate((e) => getComputedStyle(e).backgroundImage.includes("svg") && getComputedStyle(e).backgroundColor === "rgb(252, 221, 191)")), [dk, kc]);
  await K("F2"); ok("고칠 때 별표는 글에 안 섞임", (await p.locator(".ed").inputValue()) === "한글"); await K("Escape"); await cell(hr, 1).click(); await K("Control+b"); ok("한 번 더 누르면 풀림", !(await find((d) => d.sub === "한글"))[0].b); await K("Control+z");
  await p.locator("td.bi", { hasText: "1/10 준공" }).click(); await p.locator('[data-k="cl"]').click(); await p.locator('[data-k="star"]').click(); await p.locator(".dot.k-t").click(); const nn = (await find((d) => d.type === "비고" && d.s === "1/10 준공"))[0]; ok("비고에도", nn.cl === 1 && nn.star === 1 && nn.c === "t", nn); if (shots) await p.screenshot({ path: shots + "/marks.png" });

  // 주말: 비면 좁고, 누르거나 일정이 들어가면 넓어짐.  어느 때나 모든 표의 세로줄이 같음
  const lines = () => p.evaluate(() => [...document.querySelectorAll(".wt_")].map((t) => [...t.querySelectorAll("tbody tr:not(.cm)")].map((tr) => [...tr.querySelectorAll("td")].map((c) => Math.round(c.getBoundingClientRect().left)).join()).filter((x, k, A) => A.indexOf(x) === k))), even = (l) => { const o = l[0][0].split(","); return o.length === 15 && l.flat().every((x) => x.split(",").every((v, k) => Math.abs(v - o[k]) <= 1)); };      // 1px 은 반올림
  const wk = async (n, sat, sun) => { const w = await p.evaluate(() => [...document.querySelectorAll(".wt_ thead tr:nth-child(2) th")].map((e) => Math.round(e.getBoundingClientRect().width))), l = await lines(), day = w[0], bad = w.some((x, k) => { const d = k % 7; return d < 5 ? Math.abs(x - day) > 1 : (d === 5 ? sat : sun) ? Math.abs(x - day) > 1 : x > 40; }); ok(n, even(l) && !bad, [w, l]); };
  await wk("주말이 비면 좁음"); if (shots) await p.screenshot({ path: shots + "/weekend0.png" });
  await cell(r + 2, 10).click(); await wk("누르면 토요일만 넓어짐", 1); await cell(r + 2, 1).click(); await wk("안 적고 나오면 다시 좁음");
  await cell(1, 9).click(); await K("ArrowRight"); await K("ArrowRight"); await wk("화살표로 지나갈 때는 그대로"); await type("ㄱ"); await wk("적기 시작하면 넓어짐", 1); await K("Escape"); await cell(1, 1).click(); await wk("버리면 다시 좁음");
  await p.locator('.wt_ th[data-w="6"]').first().click(); await wk("요일을 눌러도 넓어짐", 0, 1); await p.locator('.wt_ th[data-w="6"]').first().click(); await wk("한 번 더 누르면 좁음");
  await cell(r + 2, 11).dblclick(); await type("주말 조사"); await K("Enter"); await cell(1, 1).click(); await wk("토요일에 적으면 넓은 채로", 1); ok("두 번 눌러도 그 칸에", (await find((d) => d.sub === "주말 조사")).map((d) => d.d0).join() === D[12], await find((d) => d.sub === "주말 조사"));
  await cell(1, 13).click(); await type("일요일 당직"); await K("Enter"); await cell(1, 1).click(); await wk("일요일에도", 1, 1); if (shots) await p.screenshot({ path: shots + "/weekend.png" });
  for (const v of ["1주", "4주", "2주"]) { await p.getByRole("button", { name: v }).click(); await wk(v, v !== "1주", 1); }
  await p.getByRole("button", { name: "다음", exact: true }).click(); await wk("다음 주부터: 토요일만", 1); await p.getByRole("button", { name: "다음", exact: true }).click(); await wk("주말 일정이 없는 주로 가면 좁음"); await p.getByRole("button", { name: "오늘" }).click(); await wk("돌아오면 넓음", 1, 1);
  const wr = await p.locator("td.w", { hasText: "주말 조사" }).getAttribute("data-r"); await cell(wr, 11).click(); await K("Delete"); await cell(1, 1).click(); await wk("지우면 다시 좁음", 0, 1); await K("Control+z"); await wk("되돌리면 넓음", 1, 1);
  await p.evaluate(([a, z]) => { const m = TEAM.S.people[1]; TEAM.put({ id: "ev-long", kind: "ev", team: 1, data: { type: "휴가", s: "긴 휴가", sub: "", d0: a, d1: z, tm: "종일", w: [[m.id, m.name]] } }); }, [D[13].slice(0, 10), await p.evaluate((d) => TEAM.addDay(d, 12), D[13])]); await p.getByRole("button", { name: "다음", exact: true }).click(); await p.getByRole("button", { name: "다음", exact: true }).click(); await wk("주말을 지나가는 긴 휴가는 좁은 채로 색만"); ok("좁아도 색은 보임", (await p.locator("td.e5.k-r").count()) >= 3); await p.evaluate(() => TEAM.del("ev-long")); await p.getByRole("button", { name: "오늘" }).click();

  // 골라 보기: 현장 · 사람 · 종류
  const vp = p.locator(".vp"), names = () => p.locator(".wt_").first().locator(".pn").allTextContents(), all = () => vp.locator("header").getByRole("button", { name: "모두 보기" }).click();
  await p.locator(".vb").click(); await vp.waitFor(); const row = (t) => vp.locator(".vr", { hasText: t }).first();
  await row("가람 주차타워").locator(".op").click(); ok("현장만 보기", (await names()).join() === ppl[2] && !(await p.locator("td.w", { hasText: "일요일 당직" }).count()) && (await p.locator("td.s", { hasText: "가람 주차타워" }).count()) >= 1 && (await p.locator(".vb").textContent()).includes("현장 1곳만"), await names()); if (shots) await p.screenshot({ path: shots + "/viewer.png" });
  const l2 = await lines(); ok("골라 볼 때도 줄이 맞음", (await p.locator("td.hz").count()) > 2 && even(l2), l2);
  const hd = p.locator("td.hz.w").first(); await hd.click(); const n1 = (await evs()).length; await type("덮어쓰기"); await K("Enter"); ok("숨긴 칸은 못 고침", (await evs()).length === n1 && !(await find((d) => d.sub === "덮어쓰기")).length);
  const em = p.locator("td.w:not(.hz)", { hasText: /^$/ }).first(), er = await em.getAttribute("data-r"), ec = await em.getAttribute("data-c"); await em.click(); await type("고른 중에 적기"); await K("Enter"); ok("골라 보는 중에 적은 것은 바로 보임", (await txt(er, ec)) === "고른 중에 적기", await txt(er, ec)); await K("Control+z");
  for (const v of ["월간", "연간"]) { await p.getByRole("button", { name: v, exact: true }).click(); ok(v + "에도 같이", (await vp.count()) === 1 && (await p.locator(".vb").textContent()).includes("현장 1곳만")); } await p.getByRole("button", { name: "주간", exact: true }).click();
  await all(); ok("모두 보기", (await names()).join() === ppl.join());
  await row(ppl[3]).locator(".op").click(); ok("사람 빼기", !(await names()).includes(ppl[3]) && (await names()).length === ppl.length - 1); await row(ppl[2]).hover(); await row(ppl[2]).getByRole("button", { name: "만 보기" }).click(); ok("이 사람만", (await names()).join() === ppl[2]); await all();
  await row("업무").hover(); await row("휴가").locator(".op").click(); ok("종류 빼기", !(await p.locator("td.k-r").count()) && (await names()).length === ppl.length, await p.locator("td.k-r").count()); await all();
  await p.getByRole("button", { name: "내 일만" }).click(); ok("내 일만", (await names()).join() === "가다온"); await all();
  await cell(1, 5).click(); await type("적던 글"); await row("휴가").locator(".op").click(); ok("적던 글은 남고 단추도 눌림", (await find((d) => d.sub === "적던 글")).length === 1 && (await p.locator(".vb").textContent()).includes("1개 숨김")); await all(); await vp.getByRole("button", { name: "접기" }).click(); ok("접기", !(await vp.count()));

  // 월간 · 연간 · 다시 열어도 그 보기
  await p.getByRole("button", { name: "월간" }).click(); ok("월간", (await p.locator(".mo .ev").count()) > 3); await p.getByRole("button", { name: "연간" }).click(); ok("연간", (await p.locator(".ym").count()) === 12 && (await p.locator(".yg button i").count()) > 3); if (shots) await p.screenshot({ path: shots + "/year.png" });
  await p.locator(".ym").nth(4).locator(".yt").click(); ok("달을 누르면 월간", (await p.locator(".ch h2").textContent()).includes("5월"));
  await p.getByRole("button", { name: "주간" }).click(); await p.getByRole("button", { name: "4주" }).click(); await p.waitForTimeout(500); await p.waitForFunction(() => !Object.keys(TEAM.S.pend).length); const n0 = (await evs()).length; await p.reload(); await p.waitForFunction(() => window.TEAM && TEAM.S.mode === "live"); await p.getByRole("tab", { name: "캘린더" }).click(); ok("다시 열어도 남아 있음", (await p.locator(".wt_").count()) === 4 && (await evs()).length === n0, [n0, (await evs()).length]);

  // 연습 자료로 팀마다 화면이 넘치거나 오류 나지 않는지
  await p.evaluate(() => TEAM.demo("S1a")); await p.getByRole("tab", { name: "업무홈" }).click();
  const due = await p.locator(".cd", { hasText: "마감 · 회의" }).first().innerText(); ok("담당자가 있는 납품도 마감에 나옴", due.includes("가람 주차타워") && due.includes("주간 업무 회의"), due);
  for (const who of ["S1a", "SL", "D1a", "DL", "I1a", "IL"]) { await p.evaluate((x) => TEAM.demo(x), who); for (const v of ["업무홈", "연간", "월간", "주간"]) { if (v === "업무홈") await p.getByRole("tab", { name: v }).click(); else { await p.getByRole("tab", { name: "캘린더" }).click(); await p.getByRole("button", { name: v, exact: true }).click(); } const w = await p.evaluate(() => document.querySelector(".mn").scrollWidth - document.querySelector(".mn").clientWidth); if (w > 1) ok(`${who} ${v} 넘침`, false, w); if (shots) await p.screenshot({ path: `${shots}/${who}_${v}.png` }); } }
// 팀장: 한 주에 날짜 줄은 한 번, 팀끼리 세로줄이 맞음.  팀원: 자기 팀과 팀장만
  for (const who of ["DL", "IL"]) { await p.evaluate((x) => TEAM.demo(x), who); const o = await p.evaluate(() => ({ t: document.querySelectorAll(".wt_").length, hd: document.querySelectorAll(".wt_ thead").length, tm: [...document.querySelectorAll(".wt_ .tm")].map((e) => e.textContent) })), l = await lines(); ok(who + " 팀 사이에 날짜 줄이 없음", o.t === 4 && o.hd === 2 && o.tm[0].includes("1팀") && o.tm[1].includes("2팀") && even(l), [o, l]); if (shots) await p.screenshot({ path: `${shots}/lead_${who}.png` });
    await p.getByRole("button", { name: "2팀", exact: true }).click(); ok(who + " 2팀만", await p.evaluate(() => [...document.querySelectorAll(".wt_")].every((t) => t.querySelector("thead") && t.querySelector(".tm").textContent.includes("2팀")))); await p.getByRole("button", { name: "모두", exact: true }).click(); }
  for (const who of ["S1a", "D1a", "I2a"]) { await p.evaluate((x) => TEAM.demo(x), who); const o = await p.evaluate(() => { const S = TEAM.S; return { bad: S.people.filter((x) => !x.lead && x.team !== S.me.team).map((x) => x.name), tm: [...new Set([...document.querySelectorAll(".wt_ .tm")].map((e) => e.textContent))], ev: TEAM.all("ev").filter((x) => !x.sup && x.team && x.team !== S.me.team).length }; }); ok(who + " 는 자기 팀만", !o.bad.length && o.tm.length === 1 && !o.ev, o); }
  // 직급: 실장 = 부서의 모든 팀, 본부장 = 부서를 바꿔 가며, 3팀 팀장 = 3팀만.  허가하면 사람이 옮겨짐
  const see = () => p.evaluate(() => { const S = TEAM.S; return { d: S.me.dept, t: TEAM.teams().join(), out: TEAM.all("ev").filter((x) => !x.sup && x.team && !TEAM.teams().includes(x.team)).length, tm: [...new Set([...document.querySelectorAll(".wt_ .tm")].map((e) => e.textContent))].join() }; });
  await p.evaluate(() => TEAM.demo("DM")); let v = await see(); ok("맡은 팀이 하나인 팀장", v.t === "3" && v.tm === "진단3팀" && !v.out, v); await p.evaluate(() => TEAM.demo("DC")); v = await see(); ok("실장", v.t === "1,2,3" && v.tm === "진단1팀,진단2팀,진단3팀", v);
  await p.evaluate(() => TEAM.demo("HQ")); await p.getByLabel("보는 부서").selectOption("S"); v = await see(); ok("본부장이 다른 부서 보기", v.d === "S" && v.tm.includes("설계1팀"), v);
  await p.evaluate(() => TEAM.demo("DL")); await p.locator(".meb").click(); await p.getByRole("button", { name: "허가람 허가" }).click(); ok("팀 이동 허가", await p.evaluate(() => TEAM.S.people.find((x) => x.id === "D3a").team === 1 && !TEAM.S.todo)); await p.getByRole("dialog").getByRole("button", { name: "닫기" }).first().click();
  ok("오류 없음", !errs.length, errs.slice(0, 4)); await b.close();
})().catch((e) => { console.log("FAIL 멈춤", e.stack.slice(0, 900)); process.exit(1); });
