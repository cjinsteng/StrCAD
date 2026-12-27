"""도면 바로 열기 · 도면에서 뒤로가기 시험 (v2.112, mobile/js/leave.js) — 진짜 어플 화면(브라우저)"""
import base64
import os

import pytest

pytest.importorskip("playwright.sync_api")

import strsv_util as U
from test_task_file_app import browser, phone, shot  # noqa: F401

SETUP = """async (b64) => { const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
  const mk = (id, name) => Object.assign(PJ.blankB(name), {id, hasSurvey: true});
  PJ.data.projects.unshift({id: "p1", name: "평촌 지하주차장", kind: "", client: "", start: "", end: "", members: [], done: false, created: nowIso(), buildings: [mk("b1", "A동"), mk("b2", "B동")]});
  for (const b of ["b1", "b2"]) await IDB.put("b:" + b, {bytes, name: b + ".strsv", saved: nowIso()});
  await PJ.saveNow(); HOME.show("apps"); }"""
WHERE = """() => { const on = (s) => { const e = document.querySelector(s); return !!e && !e.classList.contains("hidden"); };
  if (document.querySelector(".lv-ask")) return "ask"; if (document.querySelector(".shoot")) return "shoot";
  if (HOME.isShown()) return HOME.view === "apps" ? "apps" : document.querySelector(".pj-dtop") ? "project" : "list";
  return document.querySelector("#welcome").classList.contains("show") ? "welcome" : "sheet"; }"""
PUT = """([uid, ch]) => { const r = Object.assign(JSON.parse(q("SELECT rec FROM surveys WHERE uid=?", [uid])[0].rec), ch); saveRec(r); loadRecs(); draw(); }"""
SAVED = """async (k) => { const v = await IDB.get(k), d = new S.SQL.Database(new Uint8Array(v.bytes)), g = (s) => (d.exec(s)[0] || {values: []}).values;
  const o = {names: Object.fromEntries(g("SELECT uid, rec FROM surveys WHERE deleted=0").map(([u, r]) => [u, JSON.parse(r).name])), photos: g("SELECT uid FROM photos").flat()}; d.close(); return o; }"""


def where(pg):
    return pg.evaluate(WHERE)


def back(pg):
    r = pg.evaluate("backStep()")
    pg.wait_for_timeout(80)
    return r


def idle(pg):
    pg.wait_for_function("!document.querySelector('.busy') && !document.querySelector('.lv-ask')")
    pg.wait_for_timeout(150)


def resume(pg, b="A동"):
    pg.click(f".pj-btabs button:has-text('{b}')")
    pg.click(".pj-start-btn")
    pg.wait_for_function("!HOME.isShown() && S.db && S.cur && !document.querySelector('.busy')")
    pg.wait_for_timeout(900)


@pytest.fixture
def app(browser, tmp_path):
    f = U.make(tmp_path / "a.strsv", [dict(name="1F", suid="s1", image=U.png()), dict(name="2F", suid="s2", image=U.png())],
               recs=[(1, U.rec("r1", 1, 9000, 9000)), (1, U.rec("r2", 2, 20000, 9000))])
    pg = phone(browser)
    pg.evaluate(SETUP, base64.b64encode(open(f, "rb").read()).decode())
    pg.click(".hm-card[data-app=survey]")
    pg.click(".pj-card:has-text('평촌')")
    yield pg
    assert not pg.errs, pg.errs
    pg.context.close()


def test_resume_shows_sheet_and_back_order(app):
    pg = app
    assert where(pg) == "project"
    resume(pg)
    assert where(pg) == "sheet"                                   # 휴대폰도 촬영 목록이 아니라 도면
    assert not pg.evaluate("S.viewOnly || SH.modeOn()")
    shot(pg, "leave_sheet")
    seen = []
    for _ in range(3):
        assert back(pg)
        seen.append(where(pg))
    assert seen == ["project", "list", "apps"]                    # 고친 것이 없으면 묻지 않음
    assert back(pg) is False                                      # 메인페이지에서만 종료
    pg.click(".hm-card[data-app=survey]")
    assert where(pg) == "list"                                    # 다시 들어가도 목록부터


def test_ask_then_stay_or_save(app):
    pg = app
    resume(pg)
    pg.evaluate(PUT, ["r1", {"name": "G9"}])
    back(pg)
    assert where(pg) == "ask"
    t = pg.locator(".lv-ask").inner_text()
    assert "수정된 부분이 있습니다. 저장하시겠습니까?" in t and "검측 기록 1개" in t
    assert pg.locator(".lv-btns button").all_inner_texts() == ["저장하고 나가기", "저장 안 하고 나가기", "계속하기"]
    shot(pg, "leave_ask")
    pg.click("[data-lv=stay]")
    assert where(pg) == "sheet"
    back(pg)
    back(pg)                                                      # 창이 떠 있을 때 뒤로 = 계속하기
    assert where(pg) == "sheet"
    back(pg)
    pg.click("[data-lv=save]")
    idle(pg)
    assert where(pg) == "project"
    assert pg.evaluate(SAVED, "b:b1")["names"] == {"r1": "G9", "r2": "G1"}
    resume(pg)
    back(pg)
    assert where(pg) == "project"                                 # 저장한 뒤에는 다시 묻지 않음


@pytest.mark.parametrize("wait", [0, 1500])                       # 자동 보관 전 · 뒤
def test_leave_without_saving(app, wait):
    pg = app
    resume(pg)
    pg.evaluate("loadSheet(1)")
    pg.evaluate(PUT, ["r1", {"name": "G9"}])
    pg.evaluate("""() => { run("UPDATE surveys SET deleted=1 WHERE uid='r2'"); run("INSERT INTO photos VALUES ('ph9','r1','a.jpg','image/jpeg',?,'t')", [new Uint8Array(9)]);
      run("INSERT INTO sketches VALUES ('k1',1,'t',0,'{}')"); persistSoon(); }""")
    pg.wait_for_timeout(wait)
    if wait:
        assert pg.evaluate(SAVED, "b:b1")["names"] == {"r1": "G9"}   # 앱이 꺼져도 남도록 자동 보관은 그대로
    back(pg)
    assert "검측 기록 2개 · 스케치 1개 · 사진 1장" in pg.locator(".lv-ask").inner_text()
    pg.click("[data-lv=drop]")
    idle(pg)
    pg.wait_for_function("HOME.isShown()")
    assert where(pg) == "project"
    pg.wait_for_timeout(1000)
    want = {"names": {"r1": "G1", "r2": "G1"}, "photos": []}
    assert pg.evaluate(SAVED, "b:b1") == want and pg.evaluate(SAVED, "current") == want
    assert pg.evaluate("IDB.get('base')") is None
    resume(pg)
    assert pg.evaluate("[S.recs.length, S.sheetIdx, S.cur.bid]") == [0, 1, "b1"]      # 보던 도면(2F) 그대로
    pg.evaluate("loadSheet(0)")
    assert pg.evaluate("S.recs.map((r) => r.name)") == ["G1", "G1"]


def test_discard_only_since_last_save(app):
    pg = app
    resume(pg)
    pg.evaluate(PUT, ["r1", {"name": "G2"}])
    pg.wait_for_timeout(900)
    back(pg)
    pg.click("[data-lv=save]")
    idle(pg)
    resume(pg)
    pg.evaluate(PUT, ["r1", {"name": "G3"}])
    back(pg)
    pg.click("[data-lv=drop]")
    idle(pg)
    pg.wait_for_function("HOME.isShown()")
    assert pg.evaluate(SAVED, "b:b1")["names"]["r1"] == "G2"


def test_real_photo_then_discard(app):
    """사진 등록 줄(photoq)에 넣은 사진도 버리면 다시 붙지 않음"""
    pg = app
    resume(pg)
    pg.evaluate("""async (b64) => { const f = new File([Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))], "x.jpg", {type: "image/jpeg"});
      const r = JSON.parse(JSON.stringify(S.recs[0])); r.photos = await addPhotoFiles([f], r); saveRec(r); }""", base64.b64encode(U.png()).decode())
    back(pg)
    assert "사진 1장" in pg.locator(".lv-ask").inner_text()
    pg.click("[data-lv=drop]")
    idle(pg)
    pg.wait_for_function("HOME.isShown()")
    pg.reload()
    pg.wait_for_function("window.PJ && PJ.data.projects.length")
    pg.evaluate("document.querySelector('#login').classList.add('hidden'); ACC.canWork = () => true; HOME.open('survey')")
    pg.click(".pj-card:has-text('평촌')")
    resume(pg)
    assert pg.evaluate("[q('SELECT COUNT(*) AS n FROM photos')[0].n, S.recs[0].photos.length]") == [0, 0]


def test_other_building_and_team(app):
    pg = app
    resume(pg)
    pg.evaluate(PUT, ["r1", {"name": "G9"}])
    back(pg)
    pg.click("[data-lv=save]")
    idle(pg)
    resume(pg, "B동")
    assert pg.evaluate(SAVED, "b:b2")["names"]["r1"] == "G1"
    pg.evaluate(PUT, ["r2", {"name": "B1"}])
    pg.evaluate("LV.active() || (LV.st.role = 'host')")            # 협업 중 = 이미 전해진 내용은 되돌릴 수 없음
    back(pg)
    assert pg.locator("[data-lv=drop]").is_disabled() and "협업 중" in pg.locator(".lv-ask").inner_text()
    pg.evaluate("LV.st.role = null")
    pg.click("[data-lv=save]")
    idle(pg)
    assert pg.evaluate(SAVED, "b:b1")["names"]["r1"] == "G9"


def test_shoot_mode_only_when_turned_on(app):
    pg = app
    pg.evaluate("localStorage.setItem('shootMode', '1')")
    resume(pg)
    assert where(pg) == "shoot"
    back(pg)
    assert where(pg) == "project"
    pg.evaluate("localStorage.setItem('shootMode', '0')")
    resume(pg)
    assert where(pg) == "sheet"


def test_menu_project_asks_too_and_tablet(browser, app):
    pg = app
    pg.set_viewport_size({"width": 1280, "height": 800})
    pg.evaluate("PJ.render()")
    pg.click(".pj-start-btn")
    pg.wait_for_function("!HOME.isShown() && S.cur && !document.querySelector('.busy')")
    pg.wait_for_timeout(900)
    pg.evaluate(PUT, ["r1", {"name": "G9"}])
    pg.click("#btnMenu")
    pg.click("#miHome")
    assert where(pg) == "ask"
    shot(pg, "leave_ask_tab")
    pg.click("[data-lv=drop]")
    idle(pg)
    pg.wait_for_function("HOME.isShown()")
    assert back(pg) and where(pg) == "apps" and back(pg) is False


def test_file_without_project(app, tmp_path):
    pg = app
    f = U.make(tmp_path / "z.strsv", [dict(name="1F", suid="s1", image=U.png())], project="파일만", recs=[(1, U.rec("r1", 1, 9000, 9000))])
    pg.set_input_files("#fileOpen", f)
    pg.wait_for_function("S.db && S.meta.project === '파일만' && !document.querySelector('.busy')")
    pg.evaluate("HOME.hide()")
    pg.wait_for_timeout(900)
    pg.evaluate(PUT, ["r1", {"name": "G9"}])
    pg.wait_for_timeout(900)
    back(pg)
    pg.click("[data-lv=drop]")
    idle(pg)
    assert where(pg) == "welcome"
    assert pg.evaluate(SAVED, "current")["names"] == {"r1": "G1"}


def test_only_looking_around_does_not_ask(app):
    pg = app
    resume(pg)
    for m in ("sketch", "load", "dev", "point"):
        if not pg.locator(f"#modeSeg [data-mode={m}]").is_visible():      # (v2.125) 하중조사 · 전개도는 접혀 있음
            pg.click("#modeMore")
        pg.click(f"#modeSeg [data-mode={m}]")
        pg.wait_for_timeout(100)
        pg.evaluate("for (const o of document.querySelectorAll('.modal.show:not(#welcome)')) o.classList.remove('show')")
    for t in ("sk", "sched", "dev", "rec"):
        pg.evaluate("(t) => setListTab(t)", t)
    pg.click("#pgNext")
    pg.click("#pgPrev")
    pg.evaluate("S.sel = S.recs[0]; showRec('r1', true)")
    pg.wait_for_timeout(800)
    for _ in range(5):
        back(pg)
        if where(pg) != "sheet":
            break
    assert where(pg) == "project"


def test_join_team_room_on_phone_starts_with_shoot_list(app):
    pg = app
    resume(pg)
    pg.evaluate("FX.isPhone = () => true")
    pg.evaluate("async () => { const v = await IDB.get('b:b1'); await PJ.receiveFull(v.bytes, 'host', ''); }")
    assert where(pg) == "shoot" and pg.evaluate("SH.modeOn()")
    pg.wait_for_timeout(900)
    back(pg)
    assert where(pg) == "project"
    resume(pg)
    assert where(pg) == "sheet"
