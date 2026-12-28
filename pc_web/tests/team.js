const { chromium } = require("playwright");
const ok = (n, v) => console.log((v ? "ok " : "FAIL ") + n);
(async () => {
  const b = await chromium.launch(), p = await b.newPage(), er = []; p.on("pageerror", (e) => er.push(e.message)); await p.goto(process.argv[2]);
  const until = (f, a) => p.waitForFunction(f, a, { timeout: 8000 }).then(() => true, () => false);
  ok("받기", await until(() => TEAM.S.mode === "live"));
  await p.evaluate(() => TEAM.put({ id: "job_0001", kind: "job", team: 1, data: { s: "가람" } }));
  ok("보내기", await until(() => TEAM.S.items.get("job_0001").rev === 1));
  await p.evaluate(async () => { await PC.call("off", { on: true }); TEAM.put({ id: "job_0002", kind: "job", team: 2, data: { s: "나루" } }); });
  ok("연결 안 됨", await until(() => /인터넷/.test(TEAM.S.msg)));
  await p.evaluate(() => { localStorage.setItem("plan.view", "week"); localStorage.setItem("x.y", "1"); }); await p.waitForTimeout(500); await p.evaluate(() => localStorage.clear());
  await p.reload(); ok("화면 설정", await p.evaluate(() => localStorage.getItem("plan.view") === "week" && localStorage.getItem("x.y") === null)); ok("다시 열어도 남음", await until(() => TEAM.S.items.has("job_0002") && Object.keys(TEAM.S.pend).length === 1));
  await p.evaluate(() => PC.call("off", { on: false }).then(TEAM.sync)); ok("다시 연결되면 보냄", await until(() => TEAM.S.items.get("job_0002").rev === 2));
  await p.evaluate(() => { window.OLD = 1; return PC.call("swap", { id: "u-9" }); }); ok("로그인이 바뀌면 새로 읽음", await until(() => !window.OLD && window.TEAM && PC_BOOT.uid === "u-9"));
  ok("오류 없음 " + er, !er.length); console.log("ok 끝"); await b.close();
})().catch((e) => { console.log("FAIL " + e.message); process.exit(1); });
