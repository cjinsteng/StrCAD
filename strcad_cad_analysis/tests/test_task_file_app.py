"""과업 파일 왕복 시험 — 진짜 어플 화면(브라우저) ↔ PC.  playwright 가 없으면 건너뜀"""
import functools
import glob
import http.server
import json
import os
import threading

import pytest

pw = pytest.importorskip("playwright.sync_api")

from cad_analysis.common import db, settings
from cad_analysis.survey import bdoi_store as BS
from cad_analysis.survey import task_file as TF
import strsv_util as U
from test_task_file import CASES, T1, T2, ops, pc, receive, recs, send, set_pc  # noqa: F401

MOBILE = os.path.join(os.path.dirname(__file__), "..", "mobile")
SHOT = os.environ.get("STRCAD_SHOT")


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def browser():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=MOBILE))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    exe = next(iter(glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome")), None)
    with pw.sync_playwright() as p:
        try:
            b = p.chromium.launch(executable_path=exe)
        except Exception as e:      # noqa: BLE001
            pytest.skip(f"브라우저 없음: {e}")
        b.url = f"http://127.0.0.1:{srv.server_port}/index.html"
        yield b
        b.close()
    srv.shutdown()


def phone(browser, w=412, h=900):
    cx = browser.new_context(viewport={"width": w, "height": h}, service_workers="block")
    pg = cx.new_page()
    pg.errs, pg.said = [], []
    pg.on("pageerror", lambda e: pg.errs.append(str(e)))
    pg.on("console", lambda m: pg.errs.append(m.text) if m.type in ("error", "warning") and not any(x in m.text for x in ("net::", "Failed to load", "Service Worker")) else None)
    pg.on("dialog", lambda d: (pg.said.append(d.message), d.accept()))
    pg.goto(browser.url)
    pg.wait_for_function("window.TF && window.PJ && window.HOME")
    pg.evaluate("localStorage.setItem('inspector','김현장'); document.querySelector('#login').classList.add('hidden'); ACC.canWork = () => true; HOME.show()")
    pg.wait_for_selector(".tf-bar")
    return pg


@pytest.fixture
def app(browser):
    pg = phone(browser)
    yield pg
    assert not pg.errs, pg.errs
    pg.context.close()


def shot(pg, name):
    if SHOT:
        pg.wait_for_timeout(150)
        pg.screenshot(path=os.path.join(SHOT, name + ".png"))


def take(pg, f, act="merge", go=True, name=None):
    """받기 → act → [정한 대로 받기]"""
    pg.set_input_files("#taskOpen", f)
    pg.wait_for_selector(".tf-card")
    if name:
        shot(pg, name)
    if pg.locator(f".tf-opts button.{act}").count():
        pg.locator(f".tf-opts button.{act}").first.click()
    out = pg.locator(".tf-card").first.inner_text()
    if go:
        pg.click(".tf-sheet .btns .ok")
        pg.wait_for_function("!document.querySelector('.tf-sheet') && !document.querySelector('.busy') && HOME.isShown()")
        pg.wait_for_timeout(200)
    else:
        pg.click(".tf-sheet .btns .gray")
    return out


def give(pg, home, name):
    """전체 보내기 → 받은 파일 경로"""
    pg.click(".tf-bar button:nth-child(1)")
    pg.click(".tf-sheet .btns .ok")
    with pg.expect_download() as d:
        pg.click(".tf-sheet .btns .ok:has-text('퀵')")
    f = str(home / name)
    d.value.save_as(f)
    pg.wait_for_function("!document.querySelector('.tf-sheet')")
    assert d.value.suggested_filename.endswith(".strtask")
    return f


OPEN = """async () => { const p = PJ.data.projects[0]; await PJ.startSurvey(p.id, p.buildings[0].id); }"""
DONE = "async () => { await persistNow(); HOME.show(); PJ.view.pid = null; PJ.render(); }"
SETREC = """([uid, at, ch]) => { const r = Object.assign(JSON.parse(q("SELECT rec FROM surveys WHERE uid=?", [uid])[0].rec), ch, {updated: at}); run("UPDATE surveys SET rec=?, updated=? WHERE uid=?", [JSON.stringify(r), at, uid]); }"""


def app_recs(pg):
    return pg.evaluate("""async () => { const p = PJ.data.projects[0], v = await IDB.get("b:" + p.buildings[0].id), d = new S.SQL.Database(new Uint8Array(v.bytes));
      const o = {}; for (const [u, x, r] of d.exec("SELECT uid, deleted, rec FROM surveys")[0].values) if (!x) o[u] = JSON.parse(r); d.close(); return o; }""")


def edit(pg, *js):
    pg.evaluate(OPEN)
    for code, arg in js:
        pg.evaluate(code, arg)
    pg.evaluate(DONE)


def test_same_diff_rules_as_pc(app):
    got = app.evaluate("""(cs) => cs.map((c) => { const f = (d) => Object.fromEntries(Object.entries(d).map(([u, x]) => [u, Object.assign({del: false, k: "rec", link: false, d: {}}, x)]));
      return TF.diff(f(c.inc), f(c.loc), c.known || {}, c.side); })""", CASES)
    for c, g in zip(CASES, got):
        assert g == c["want"], c["name"]


def test_round_trip(pc, home, app):
    """PC → 휴대폰 → (양쪽에서 고침) → PC → 휴대폰"""
    pg = app
    f = send(pc, home)
    shot(pg, "app_empty")
    assert "새 과업" in take(pg, f, name="app_new")
    assert set(app_recs(pg)) == {"r1", "r2", "r3"}
    assert "PC에서 받음" in pg.locator(".pj-card").first.inner_text()
    assert pg.evaluate("[PJ.data.projects[0].id, PJ.data.projects[0].end]") == [pc.tasks()[0]["uid"], "2026-12-31"]
    assert "바뀐 것 없음" in take(pg, f, go=False)

    edit(pg, (SETREC, ["r1", T2, {"name": "G9"}]), ("(t) => run(\"UPDATE surveys SET deleted=1, updated=? WHERE uid='r2'\", [t])", T2),
         ("""([t, r]) => { run("INSERT INTO surveys VALUES (?,?,?,0,?)", ["r9", S.sheets[0].id, t, JSON.stringify(r)]);
              run("INSERT INTO photos VALUES ('ph_00000000000000aa','r9','a.jpg','image/jpeg',?,?)", [new Uint8Array(500).fill(7), t]); }""", [T2, dict(U.rec("r9", 9, 500, 500, T2), photos=["ph_00000000000000aa"])]))
    set_pc(pc, "r3", T1, size_b=500)
    back = give(pg, home, "p1.strtask")
    pl, res = receive(pc, home, back, "merge")
    assert ops(pl) == [("me", "mod", "r3"), ("them", "add", "r9"), ("them", "del", "r2"), ("them", "mod", "r1")]
    assert pl["man"]["from"]["who"] == "김현장" and not pl["tasks"][0]["info"] and not res[0]["warn"]
    r = recs(pc)
    assert set(r) == {"r1", "r3", "r9"} and r["r1"]["name"] == "G9" and r["r3"]["size_b"] == 500 and len(r["r9"]["photos"]) == 1
    assert TF.received()[pc.tasks()[0]["uid"]]["app"]["who"] == "김현장"
    assert pc.acts()[pc.projects()[0]["uid"]][0]["n"] == 3                 # PC 메인에 검측점 수

    set_pc(pc, "r1")                                                       # PC 에서 지움
    txt = take(pg, send(pc, home, "o2.strtask"), "merge", name="app_receive")
    assert "PC에서 바뀐 것" in txt and "수정 1" in txt and "삭제 1" in txt and "추가 0" in txt
    a = app_recs(pg)
    assert set(a) == {"r3", "r9"} and a["r3"]["size_b"] == 500 and a["r9"]["photos"] == ["ph_00000000000000aa"]
    assert pg.evaluate("async () => { const v = await IDB.get('b:' + PJ.data.projects[0].buildings[0].id), d = new S.SQL.Database(new Uint8Array(v.bytes)); const n = d.exec('SELECT uid FROM photos')[0].values.flat(); d.close(); return n; }") == ["ph_00000000000000aa"]
    assert "바뀐 것 없음" in take(pg, send(pc, home, "o3.strtask"), go=False)


def test_sheet_turned_on_pc(pc, home, app):
    """PC 에서 돌린 도면을 다시 받으면 어플에 있던 검측점 · 스케치도 돌린 자리에 (고친 때는 그대로라 '같은 것' 이어도)"""
    from cad_analysis.survey import sheet_turn as TN
    aid = db.project_sheets(pc.projects()[0]["cad_project"])[0][0]
    name, res, _cs = db.load(aid)
    res.surveys[0].update(bx=300, by=100)
    res.sketches.append({"uid": "s1", "kind": "free", "pts": [1000, 2000, 3000, 2500], "updated": T1})
    db.save(res, None, name, aid, project=pc.projects()[0]["cad_project"])
    from PIL import Image
    from cad_analysis.survey import mono
    pdf = os.path.splitext(res.bg_image)[0] + ".pdf"
    Image.new("RGB", (400, 300), "white").save(pdf)
    mono.save_gray(res, {"rings": [[100, 50, 8]], "bars": [[10, 20, 40, 25]]})
    take(app, send(pc, home))
    w = __import__("pypdfium2").PdfDocument(pdf)[0].get_size()[0]
    TN.turn_sheet(aid, 90)
    take(app, send(pc, home, "o2.strtask"))
    a = app_recs(app)
    assert {u: (r["x"], r["y"]) for u, r in a.items()} == {"r1": (1000, 39000), "r2": (1000, 38000), "r3": (1000, 37000)}
    assert (a["r1"]["bx"], a["r1"]["by"]) == (100, -300)
    app.evaluate(OPEN)
    assert app.evaluate("""() => [JSON.parse(q("SELECT data FROM sketches WHERE uid='s1'")[0].data).pts, JSON.parse(q("SELECT extents FROM sheets")[0].extents)]""") == [
        [2000, 39000, 2500, 37000], {"w": 30000, "h": 40000}]
    got = app.evaluate("""async () => { const o = sheetPdf(S.sheet.id), pg = await (await pdfDocOf(o)).getPage(o.page), v = pg.getViewport({scale: 1, rotation: pdfRotOf(pg, o)});
      return [v.width < v.height, JSON.parse(q("SELECT data FROM sheet_marks")[0].data)]; }""")
    assert got == [True, {"rings": [[50, w - 100, 8]], "bars": [[20, w - 40, 25, w - 10]]}]                  # 확대용 PDF · 회색 번호 자리도 돌린 방향


def test_overwrite_and_undo_on_app(pc, home, app):
    pg = app
    take(pg, send(pc, home))
    edit(pg, (SETREC, ["r1", T2, {"name": "G9"}]), ("(t) => run(\"UPDATE surveys SET deleted=1, updated=? WHERE uid='r2'\", [t])", T2),
         ("([t, r]) => run('INSERT INTO surveys VALUES (?,?,?,0,?)', ['r9', S.sheets[0].id, t, JSON.stringify(r)])", [T2, U.rec("r9", 9, 500, 500, T2)]))
    before = app_recs(pg)
    set_pc(pc, "r3", T1, size_b=500)
    pg.set_input_files("#taskOpen", send(pc, home, "o2.strtask"))
    pg.wait_for_selector(".tf-card")
    t = pg.locator(".tf-card").inner_text()
    assert "추가 1\n수정 1\n삭제 1" in t and "추가 0\n수정 1\n삭제 0" in t
    shot(pg, "app_compare")
    pg.click(".tf-card .tf-mini")
    assert pg.locator(".tf-line").count() == 4 and "부재 G1 → G9" in pg.locator(".tf-sheet").last.inner_text()
    shot(pg, "app_detail")
    pg.locator(".tf-sheet").last.locator(".btns .gray").click()
    pg.click(".tf-opts .over")
    shot(pg, "app_over")
    pg.click(".tf-sheet .btns .ok")
    pg.wait_for_function("!document.querySelector('.tf-sheet') && HOME.isShown() && PJ.data.projects[0].rx.length === 2")
    pg.wait_for_timeout(300)
    assert any("G" not in s and "3건" in s for s in pg.said)
    a = app_recs(pg)
    assert set(a) == {"r1", "r2", "r3"} and a["r1"]["name"] == "G1" and a["r3"]["size_b"] == 500
    shot(pg, "app_list")
    pg.click(".pj-card")
    pg.wait_for_selector(".tf-rx")
    shot(pg, "app_task")
    pg.click(".tf-rx")
    shot(pg, "app_history")
    pg.click(".tf-sheet .btns .gray")
    pg.wait_for_function("PJ.data.projects[0].rx[0].k === 'undo'")
    pg.wait_for_timeout(300)
    assert app_recs(pg) == before


def test_photo_removed_on_pc(pc, home, app):
    """PC 에서 사진을 뺌 → 어플에서도 빠짐. 양쪽에서 고쳤으면 사진은 남김"""
    pg = app
    def photo(con):
        for k in ("a", "b"):
            con.execute("INSERT INTO photos VALUES (?,'r1',?,'image/jpeg',?,?)", (f"ph_{k * 16}", k + ".jpg", U.png(60, 40 + ord(k)), T1))
        set_rec(con, "r1", T1, photos=["ph_" + "a" * 16, "ph_" + "b" * 16])
    from test_task_file import edit_app, set_rec
    receive(pc, home, edit_app(send(pc, home), home, photo), "merge")
    take(pg, send(pc, home, "o1.strtask"))
    assert len(app_recs(pg)["r1"]["photos"]) == 2
    set_pc(pc, "r1", T2, photos=recs(pc)["r1"]["photos"][:1])
    take(pg, send(pc, home, "o2.strtask"))
    assert app_recs(pg)["r1"]["photos"] == ["ph_" + "a" * 16]


def test_members_from_pc(pc, home, app):
    """PC 부재: 어플에 스케치로 보이고, PC 에서 바꾸면 '수정' 하나로 — 어플에서 그린 보는 PC 부재로 등록됨"""
    pg = app
    aid = db.project_sheets(pc.projects()[0]["cad_project"])[0][0]
    take(pg, send(pc, home))
    sk = {"uid": "s1", "kind": "beam", "pts": [1000, 1000, 6000, 1000], "name": "G7", "w": 400, "updated": T1}
    edit(pg, ("([t, s]) => run('INSERT INTO sketches VALUES (?,?,?,0,?)', ['s1', S.sheets[0].id, t, JSON.stringify(s)])", [T1, sk]))
    pl, _ = receive(pc, home, give(pg, home, "a1.strtask"), "merge")
    assert ops(pl) == [("them", "add", "s1")]
    assert [m.name for m in db.load(aid)[1].members] == ["G7"]
    txt = take(pg, send(pc, home, "o2.strtask"))
    live = """async () => { const v = await IDB.get('b:' + PJ.data.projects[0].buildings[0].id), d = new S.SQL.Database(new Uint8Array(v.bytes)); const n = d.exec('SELECT uid, data FROM sketches WHERE deleted=0')[0].values.map(([u, x]) => [u, JSON.parse(x).name]); d.close(); return n; }"""
    got = pg.evaluate(live)
    assert len(got) == 1 and got[0][0].startswith("pcm-") and got[0][1] == "G7", (got, txt)
    n, res, cs = db.load(aid)
    m = db.meta(aid)
    res.members[0].name = "G8"
    db.save(res, cs, n, aid, project=m[1], seq=m[2])
    assert "수정 1" in take(pg, send(pc, home, "o3.strtask"))
    assert [x[1] for x in pg.evaluate(live)] == ["G8"]


def test_app_to_app_and_tablet(pc, home, browser, app):
    take(app, send(pc, home))
    f = give(app, home, "a1.strtask")
    tab = phone(browser, 1280, 800)
    assert "새 과업" in take(tab, f)
    assert "어플에서 받음" in tab.locator(".pj-litem").first.inner_text() and tab.locator(".tf-rx").count() == 1
    shot(tab, "tab_main")
    tab.click(".tf-bar button:nth-child(2)")
    assert tab.locator(".tf-pick.on").count() == 0 and tab.locator(".tf-sheet .ok").is_disabled()
    tab.click(".tf-pick")
    shot(tab, "tab_send")
    tab.click(".tf-sheet .btns .gray")
    edit(tab, (SETREC, ["r1", T2, {"name": "G5"}]))
    b = give(tab, home, "a2.strtask")
    assert "수정 1" in take(app, b)
    assert app_recs(app)["r1"]["name"] == "G5"
    assert not tab.errs, tab.errs
    tab.context.close()


def test_new_task_made_on_app_goes_to_pc(home, app, pc):  # noqa: F811
    """어플에서 만든 과업(도면 없는 건물 포함) → PC 에 새 과업"""
    pg = app
    pg.evaluate("""async () => { const p = { id: "pNEW", name: "어플 과업", kind: "정밀점검", client: "시청", start: "", end: "2027-01-31", members: ["김현장"], created: nowIso(), buildings: [Object.assign(PJ.blankB(), {id: "bNEW", name: "별관"})] };
      PJ.data.projects.unshift(p); await PJ.saveNow(); PJ.render(); }""")
    receive(pc, home, give(pg, home, "a.strtask"), "merge")
    t = next(x for x in pc.tasks() if x["uid"] == "pNEW")
    assert t["due"] == "2027-01-31" and json.loads(t["extra"])["client"] == "시청"
    assert [p["name"] for p in pc.projects(t["id"])] == ["별관"]


def test_bad_file(app, home):
    p = home / "x.strtask"
    p.write_bytes(b"PK junk")
    app.set_input_files("#taskOpen", str(p))
    app.wait_for_function("() => !document.querySelector('.busy')")
    app.wait_for_timeout(300)
    assert any("과업 파일" in s for s in app.said)
    app.errs.clear()


CAP = """window.Capacitor = { isNativePlatform: () => true, getPlatform: () => "android", Plugins: new Proxy({
  Filesystem: { _f: {}, async writeFile(o) { this._f[o.path] = [o.data]; return { uri: "file:///c/" + o.path }; }, async appendFile(o) { this._f[o.path].push(o.data); },
    async getUri(o) { return { uri: "file:///c/" + o.path }; }, async readdir() { return { files: Object.keys(this._f).map((name) => ({ name })) }; }, async deleteFile(o) { delete this._f[o.path]; },
    async checkPermissions() { return { publicStorage: "granted" }; } },
  Share: { async share(o) { window._shared = o; } } }, { get: (t, k) => t[k] || new Proxy({}, { get: () => async () => ({}) }) }) };"""


def test_send_on_android(pc, home, browser):
    """안드로이드 껍데기 흉내: 조각으로 쓴 파일이 온전하고 공유 창에 그 파일이 넘어가나 (큰 파일 = 조각 여러 개)"""
    import base64
    cx = browser.new_context(viewport={"width": 412, "height": 900}, service_workers="block")
    cx.add_init_script(CAP)
    pg = cx.new_page()
    pg.goto(browser.url)
    pg.wait_for_function("window.TF && window.PJ && window.HOME")
    pg.evaluate("document.querySelector('#login').classList.add('hidden'); ACC.canWork = () => true; HOME.show()")
    assert pg.evaluate("NATIVE")
    take(pg, send(pc, home))
    edit(pg, ("""(t) => { for (let k = 0; k < 14; k++) { const u = new Uint8Array(500000); for (let i = 0; i < u.length; i += 4) u[i] = (i * 7 + k) & 255;
              run("INSERT INTO photos VALUES (?,'r1',?,'image/jpeg',?,?)", ["ph_" + String(k).padStart(16, "0"), k + ".jpg", u, t]); } }""", T1),)
    for _ in range(2):                                    # 두 번째에는 앞 파일이 지워져야 함
        pg.click(".tf-bar button:nth-child(1)")
        pg.click(".tf-sheet .btns .ok")
        pg.click(".tf-sheet .btns .ok:has-text('퀵')")
        pg.wait_for_function("window._shared && !document.querySelector('.tf-sheet')")
    fs = pg.evaluate("Object.entries(Capacitor.Plugins.Filesystem._f).filter(([k]) => k.endsWith('.strtask'))")
    assert len(fs) == 1 and len(fs[0][1]) >= 3 and pg.evaluate("window._shared.files") == ["file:///c/" + fs[0][0]]
    f = home / "n.strtask"
    f.write_bytes(b"".join(base64.b64decode(x) for x in fs[0][1]))
    pl, _ = receive(pc, home, str(f), "merge")
    assert pl["tasks"][0]["blds"][0]["sum"]["ph"] == 14
    cx.close()


def test_send_picked_building(pc, home, app):
    """어플에서 건물 골라 보내기 → PC 는 그 건물만 바뀜 / PC 에서 한 건물만 받아도 다른 건물은 그대로"""
    from test_task_file import two
    two(pc, home)
    pg = app
    take(pg, send(pc, home))
    edit(pg, (SETREC, ["r1", T2, {"name": "G9"}]))
    pg.click(".tf-bar button:nth-child(2)")
    pg.click(".tf-more")
    pg.locator(".tf-blds .tf-pick").nth(1).click()
    assert pg.locator(".tf-task > .tf-pick.some").count() == 1 and "2동 중 1동" in pg.locator(".tf-more").inner_text()
    assert "건물 1동 보내기" in pg.locator(".tf-sheet .ok").inner_text()
    shot(pg, "app_send_bld")
    pg.click(".tf-task > .tf-pick")                                            # 일부 → 모두
    assert pg.locator(".tf-blds .tf-pick.on").count() == 2
    pg.locator(".tf-blds .tf-pick").nth(1).click()
    pg.click(".tf-sheet .btns .ok")
    with pg.expect_download() as d:
        pg.click(".tf-sheet .btns .ok:has-text('퀵')")
    f = str(home / "one.strtask")
    d.value.save_as(f)
    assert "안전점검_본관" in d.value.suggested_filename
    pl, _ = receive(pc, home, f, "over")
    assert [b["name"] for b in pl["tasks"][0]["blds"]] == ["본관"] and pl["tasks"][0]["total"] == 2
    assert recs(pc)["r1"]["name"] == "G9" and set(recs(pc, 1)) == {"q1"}
    set_pc(pc, "r1", "2026-12-04T00:00:00.000Z", name="G1")
    g = str(home / "two.strtask")
    TF.export(pc, [pc.tasks()[0]["id"]], g, settings.load(), blds={pc.projects()[0]["id"]})
    txt = take(pg, g, "over", name="app_recv_bld")
    assert "건물 2동 중 1동만 받음: 본관" in txt and "보내지 않은 건물은 그대로" in txt
    assert pg.evaluate("PJ.data.projects[0].buildings.map((b) => b.name)") == ["본관", "별관"] and pg.evaluate("PJ.data.projects[0].buildings[1].sum.nRec") == 1
    assert "본관" in pg.evaluate("PJ.data.projects[0].rx[0].txt")
