// test_home.py 가 돌림: node home.js <주소> <폴더>   맞으면 "ok …", 틀리면 "틀림 …"
const { chromium } = require("playwright"), path = require("path");
(async () => {
  const b = await chromium.launch(), c = await b.newContext({ viewport: { width: 1440, height: 900 }, acceptDownloads: true }), p = await c.newPage(), err = [], D = process.argv[3];
  p.on("pageerror", (e) => err.push(e.stack)); p.on("console", (m) => m.type() === "error" && err.push(m.text())); p.on("dialog", (d) => d.accept()); p.setDefaultTimeout(8000);
  const ok = (n, v) => console.log((v ? "ok " : "틀림 ") + n), wait = (f, a) => p.waitForFunction(f, a), txt = (s) => p.locator(s).innerText(), nav = (t) => p.click(`.pc-s nav >> text=${t}`), S = (e, a) => p.evaluate(e, a), into = (l) => p.locator(".sh .f", { hasText: l }).locator("input,select,textarea").first();
  const shot = async (n) => { if (process.env.SHOT) await p.screenshot({ path: path.join(process.env.SHOT, n + ".png") }); };
  await p.goto(process.argv[2]); await wait(() => TEAM.S.mode === "live" && TEAM.S.at);
  ok("처음", (await txt(".mn")).includes("아직 보고서가 없습니다"));

  // 용역 등록: 엑셀 표를 공종 칸에 붙여 넣기
  await nav("용역관리"); await p.click("text=+ 용역 등록"); await into("용역(현장) 이름").fill("가나현장"); await into("계약한 회사").fill("가나건설");
  await p.click(".sh .chips >> text=김가온");
  await S(() => { const e = document.querySelector('.sh [list="kinds"]'), d = new DataTransfer(); d.setData("text", "천공기\t1호기\t3\t500,000\n비계\t\t2\t400,000"); e.dispatchEvent(new ClipboardEvent("paste", { clipboardData: d, bubbles: true, cancelable: true })); });
  ok("붙여넣기", await S(() => [...document.querySelectorAll('.sh [list="kinds"]')].map((e) => e.value).join() === "천공기,비계")); await shot("job"); await p.click(".sh button[type=submit]"); await p.waitForSelector(".sh", { state: "detached" });
  await wait(() => !Object.keys(TEAM.S.pend).length && TEAM.all("round").length === 5); ok("용역 등록", (await p.locator(".tb tbody").textContent()).includes("가나건설"));

  // 회차표 → 1차 조사 완료 → 보고서
  await p.click("text=회차표"); ok("회차표 칸", await p.locator(".gx .rc").count() === 5); await p.locator(".gx .rc").first().click(); await p.click(".dr >> text=조사 완료"); await p.click(".sh button[type=submit]"); await p.waitForSelector(".sh", { state: "detached" });
  await nav("보고서"); ok("납품 기한", (await txt(".tb tbody")).includes("남음")); await p.locator("[data-row]").first().click(); await p.click(".dr >> text=만들기"); await shot("make");
  await p.click(".sh button[type=submit]"); await wait(() => document.querySelector(".tb tbody").innerText.includes("빠진 것")); ok("만들고 작성 중", await S(() => TEAM.all("round").find((x) => x.data.act).data.rep === 1));
  const id = await S(() => TEAM.all("round").find((x) => x.data.act).id);
  await S((i) => PC.call("_rate", { id: i }), id); await S(() => PC.call("_gone")); await S(() => PREP.load()); await wait((i) => (TEAM.S.items.get(i).data.bad || []).length === 1, id); ok("보완을 회차에 남김", 1);
  // 다음 회차가 이어받음
  await p.click("text=+ 새 보고서"); await p.fill(".sh input[type=search]", "천공기 2차"); await p.click(".pk button"); ok("이어받기", (await txt(".sh")).includes("보완 항목 1건")); await shot("next"); await p.click(".sh >> text=취소");

  // 승인 → 납품 → 청구 → 입금
  if (!(await p.locator(".dr h2").count())) await p.locator("[data-row]").first().click();
  await p.click(".dr >> text=바로 승인"); await p.click(".dr >> text=납품 완료"); await wait((i) => TEAM.S.items.get(i).data.del, id); await p.click(".chips >> text=납품 끝"); ok("납품 끝", (await txt(".tb tbody")).includes("납품"));
  await nav("기성관리"); await p.locator("[data-row]").first().click(); await p.click("text=청구서 만들기"); await p.waitForSelector(".pr-top"); await p.click(".pr button:has-text(\"회사 정보 · 서류\")");
  await p.waitForSelector(".sh"); await p.locator(".sh .g2 input").first().fill("가상엔지니어링");
  const [fc] = await Promise.all([p.waitForEvent("filechooser"), p.locator(".sh button", { hasText: "파일 고르기" }).first().click()]); await fc.setFiles(path.join(D, "biz.jpg")); await p.waitForTimeout(700); await shot("firm"); await p.click(".sh button[type=submit]"); await p.waitForTimeout(400);
  ok("회사 서류를 파일로", (await S(() => PC.call("firm", { do: "photos", own: "u-1|corps" }))).length === 1 && JSON.stringify(await S(() => PC.call("firm", { do: "draft", own: "u-1|corps" }))).includes("가상엔지니어링")); await shot("claim");
  await p.click("text=보낸 뒤 청구 기록하기"); await p.click(".sh button[type=submit]"); await wait(() => TEAM.all("claim").length === 1 && !Object.keys(TEAM.S.pend).length); await p.click(".pr-top .bk");
  await p.click(".dr .bb >> text=/^입금$/"); await p.click(".sh button[type=submit]"); await wait(() => TEAM.all("claim")[0].data.pays.length === 1); ok("청구와 입금", (await txt(".dr")).includes("입금 완료"));
  const [dl] = await Promise.all([p.waitForEvent("download"), p.click("text=엑셀로 저장")]); ok("엑셀", /기성관리_.*csv/.test(dl.suggestedFilename()));

  // 직접 적기 · 초안 끌어다 놓기
  await nav("보고서"); await p.click("text=+ 새 보고서"); await p.click("text=직접 적기"); await into("현장(용역) 이름").fill("직접현장"); await shot("blank"); await p.click(".sh button[type=submit]"); await p.click(".chips >> text=/^전체/"); await wait(() => document.querySelector(".tb tbody").innerText.includes("직접현장")); ok("직접 적기", 1);
  const [f2] = await Promise.all([p.waitForEvent("filechooser"), p.click("text=휴대폰 초안 받기")]); await f2.setFiles(path.join(D, "a.zip")); await wait(() => document.querySelector(".tb tbody").innerText.includes("휴대폰현장")); ok("초안 받기", 1);
  // 키보드 · 순서 · 찾기
  await p.click("body", { position: { x: 400, y: 880 } }); await p.keyboard.press("ArrowDown"); const a = await S(() => document.querySelector("tr.on").dataset.row); await p.keyboard.press("ArrowDown"); ok("↑↓", a !== await S(() => document.querySelector("tr.on").dataset.row));
  await p.click("th >> text=현장"); ok("순서", await S(() => { const L = [...document.querySelectorAll("tbody td.w")].map((t) => t.innerText); return L.join() === L.slice().sort((x, y) => x.localeCompare(y, "ko")).join() && L.length === 3; }));
  await p.keyboard.press("Control+f"); await p.keyboard.type("휴대폰"); ok("찾기", await p.locator("[data-row]").count() === 1); await shot("rep");
  await p.reload(); await p.waitForSelector("[data-row]"); ok("화면 설정이 남음", await p.locator('th[aria-sort="ascending"]').count() === 1);
  // 연습: 진짜 보고서가 섞이지 않음
  await p.click("text=연습 자료로 해 보기"); await p.waitForSelector(".demo"); ok("연습", !(await txt(".mn")).includes("휴대폰현장") && await p.locator("[data-row]").count() > 5); await shot("demo"); await p.click("text=연습 끝내기"); await p.waitForSelector(".demo", { state: "detached" });
  ok("오류 없음 " + err.join("\n"), !err.length); console.log("ok 끝"); await b.close();
})().catch((e) => { console.log("틀림 " + e.message); process.exit(1); });
