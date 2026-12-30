// 두 사람이 서로 다른 PC 에서 같은 서버(시험용 PostgreSQL)를 쓰는 것처럼: node two.js 신입주소 팀장주소 본부장주소 프로그램관리자주소      (test_two_people.py 가 부름)
const { chromium } = require("playwright");
(async () => {
  const b = await chromium.launch(), errs = [], ok = (n, v, x = "") => console.log(v ? "ok" : "FAIL", n, v ? "" : JSON.stringify(x));
  const open = async (url) => { const p = await (await b.newContext({ viewport: { width: 1500, height: 900 } })).newPage(); p.setDefaultTimeout(20000); p.on("pageerror", (e) => errs.push(e.stack)); p.on("dialog", (d) => d.accept()); await p.goto(url); return p; };
  const [w, a, h, g] = await Promise.all(process.argv.slice(2, 6).map(open)), dlg = (p) => p.getByRole("dialog"), pick = (p, g, t) => dlg(p).last().getByRole("group", { name: g }).getByRole("button", { name: t, exact: true }).click(), mode = (p) => p.waitForFunction(() => TEAM.S.mode === "live");
  await Promise.all([mode(a), mode(h)]);

  // 처음 들어온 직원: 제 팀을 정하면 바로 쓸 수 있음
  await w.getByRole("button", { name: "내 팀 정하기" }).click(); await pick(w, "부서", "설계"); await pick(w, "팀", "1팀"); await dlg(w).getByRole("button", { name: "저장" }).click(); await mode(w); ok("처음 팀은 바로", await w.evaluate(() => TEAM.S.me.team === 1 && TEAM.S.me.role === "staff")); await dlg(w).getByRole("button", { name: "닫기" }).first().click();

  // 1 ~ 3팀 팀장이 가만히 있어도 직원이 적은 것이 나옴 (15초마다 받음)
  await w.locator('[data-f="td-sub"]').fill("도면 정리"); await w.keyboard.press("Enter"); const t0 = Date.now(); await a.waitForFunction(() => TEAM.all("ev").some((x) => x.data.sub === "도면 정리")); ok("남이 적은 것이 저절로 나옴", Date.now() - t0 < 19000, Date.now() - t0);
  for (const p of [w, a, h]) await p.evaluate(() => { setInterval(TEAM.sync, 1000); });                                        // 여기부터는 시험이 빨리 끝나게 1초마다
  ok("팀장은 맡은 팀만", await a.evaluate(() => String(TEAM.teams()) === "1,2,3" && !TEAM.all("ev").some((x) => x.team === 5)), await a.evaluate(() => TEAM.S.me));
  await a.getByRole("tab", { name: "캘린더" }).click(); ok("맡은 팀만 고르기 단추", (await a.locator(".vbar .chips button").allTextContents()).join() === "모두,1팀,2팀,3팀", await a.locator(".vbar .chips button").allTextContents());

  // 팀 이동: 옮겨 갈 팀의 팀장이 허가해야 바뀜
  await w.locator(".meb").click(); await pick(w, "팀", "2팀"); ok("허가가 필요하다고 알림", (await dlg(w).textContent()).includes("팀장이 허가하면")); await dlg(w).getByRole("button", { name: "허가 요청" }).click(); await dlg(w).getByText("허가를 기다리는 중").waitFor(); ok("허가 전에는 그대로", await w.evaluate(() => TEAM.S.me.team === 1));
  await a.locator(".meb i").waitFor(); ok("팀장에게 알림", (await a.locator(".meb i").textContent()) === "허가 1"); await a.locator(".meb").click(); await dlg(a).getByRole("button", { name: "신입 허가" }).click(); await a.waitForFunction(() => !TEAM.S.todo);
  await w.waitForFunction(() => TEAM.S.me && TEAM.S.me.team === 2); ok("허가하면 옮겨짐", true); await dlg(a).getByRole("button", { name: "닫기" }).first().click();

  // 본부장: 부서를 바꿔 가며 모두, 실장이 아니어도 팀장이 맡은 팀을 바꿔 줄 수 있음
  await h.getByLabel("보는 부서").selectOption("S"); await h.waitForFunction(() => TEAM.S.me && TEAM.S.me.dept === "S" && TEAM.S.mode === "live"); ok("본부장은 다른 부서도 모두", await h.evaluate(() => TEAM.teams().length === 7 && TEAM.all("ev").some((x) => x.team === 5) && TEAM.all("ev").some((x) => x.data.sub === "도면 정리")), await h.evaluate(() => TEAM.S.me));
  await h.locator(".meb").click(); await dlg(h).getByRole("button", { name: "일팀장 팀 바꾸기" }).click(); await pick(h, "맡은 팀 (여러 팀을 고를 수 있습니다)", "5팀"); await dlg(h).last().getByRole("button", { name: "저장" }).click(); await a.waitForFunction(() => String(TEAM.teams()) === "1,2,3,5" && TEAM.all("ev").some((x) => x.team === 5)); ok("맡은 팀이 늘면 그 팀 일정이 나옴", true);
  await h.getByRole("dialog").last().getByRole("button", { name: "설계 팀 줄이기" }).click(); await h.waitForFunction(() => /남아|6팀/.test(document.querySelector(".sh").textContent)); ok("빈 팀은 줄일 수 있음", await dlg(h).getByText("1팀 ~ 6팀").count() === 1);
  await a.evaluate(() => TEAM.put({ kind: "ev", team: 1, data: { type: "업무", s: "", sub: "빠른 확인", d0: TEAM.today(), d1: "", tm: "종일", w: [] } })); await h.waitForFunction(() => TEAM.all("ev").some((x) => x.data.sub === "빠른 확인")); ok("고른 부서 것을 계속 받음", await h.evaluate(() => TEAM.S.me.dept === "S"));

  // 프로그램 관리자: 직급이 없어도 모두 보고, 직원 화면을 그대로 (볼 수만)
  await mode(g); await g.evaluate(() => { setInterval(TEAM.sync, 1000); }); await g.getByLabel("보는 부서").selectOption("S"); await g.waitForFunction(() => TEAM.S.me && TEAM.S.me.dept === "S" && TEAM.all("ev").some((x) => x.team === 5)); ok("프로그램 관리자는 모두 봄", await g.evaluate(() => TEAM.S.me.role === "admin"));
  await g.locator(".meb").click(); await dlg(g).getByText("사람 관리").waitFor(); ok("관리자라고 나옴", (await dlg(g).textContent()).includes("프로그램 관리자")); await dlg(g).getByRole("button", { name: "신입 화면 보기" }).click(); await g.locator(".as", { hasText: "신입" }).waitFor();
  const v = await g.evaluate(() => { const n = TEAM.S.items.size, r = TEAM.put({ kind: "ev", team: 2, data: { type: "업무", s: "몰래", d0: TEAM.today() } }); return { me: TEAM.S.me.name, t: TEAM.teams().join(), five: TEAM.all("ev").some((x) => x.team === 5), same: n === TEAM.S.items.size && !r.length && !Object.keys(TEAM.S.pend).length }; }); ok("직원이 보는 그대로, 고칠 수 없음", v.me === "신입" && v.t === "2" && !v.five && v.same, v);
  if (process.env.SHOTS) await g.screenshot({ path: process.env.SHOTS + "/as.png" });
  await g.getByRole("button", { name: "내 화면으로" }).click(); await g.waitForFunction(() => TEAM.S.me && TEAM.S.me.role === "admin"); ok("내 화면으로 돌아옴", !(await g.locator(".as").count()));
  // 전체일정표: 본부장이 적으면 직원에게도 나옴, 직원은 못 고침
  await h.evaluate(() => TEAM.put({ kind: "co", team: 0, data: { c: "run", b: 0, no: "t26-01", s: "(예시시) 두 사람 과업", sh: "", a: TEAM.today(), z: "", pm: "", done: "", cr: TEAM.today() } })); await w.keyboard.press("Escape"); await w.getByRole("tab", { name: "전체일정표" }).click(); await w.locator(".b-co td", { hasText: "두 사람 과업" }).waitFor(); ok("전체일정표는 모두 봄", !(await w.locator(".b-co .bt").count()) && !(await h.evaluate(() => Object.keys(TEAM.S.pend).length))); await w.locator(".b-co td.l button").first().click(); ok("직원은 못 고침", !(await dlg(w).count()));
  ok("오류 없음", !errs.length, errs.slice(0, 3)); await b.close();
})().catch((e) => { console.log("FAIL 멈춤", e.stack.slice(0, 900)); process.exit(1); });
