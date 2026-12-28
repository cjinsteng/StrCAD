"""(v2.125) 기울기 · 부동침하 — 어플 화면(브라우저) · 계산 · PC DXF"""
import base64
import math

import pytest

from cad_analysis.common.model import AnalysisResult
from cad_analysis.survey import survey as SV
from test_apps_gui import bdoi, pump, root, wait  # noqa: F401
from test_equip_view import texts

SETTLE = dict(id=1, uid="s", no=1, purpose="부동침하", x=2000, y=5000, line=[2000, 5000, 8000, 5000, 8000, 9000], bx=-900, by=0, mark="none", photos=[],
              fields={"pts": [{"h": "1520", "d": ""}, {"h": "1523.5", "d": "5900"}, {"h": "", "d": ""}], "npt": "3", "diff": "3.5", "slope": "1/1686", "grade": "A"})
TILT = dict(id=2, uid="t", no=1, purpose="기울기", x=10000, y=2000, line=[10000, 2000, 10000, 5000], bx=0, by=-900, mark="none", photos=[],
            fields={"L": "20", "slope": "1/1023", "grade": "A"})

HIGH = dict(TILT, id=3, uid="h", no=2, x=14000, line=[14000, 2000, 14000, 5000], fields={"way": "높이변위법", "L": "20", "hH": "8", "hH2": "2", "hD": "10", "slope": "1/600", "grade": "B"})


def test_dxf(tmp_path):
    import ezdxf
    from cad_analysis.survey import survey_dxf
    assert SV.line_labels(SETTLE) == (["1520", "1523.5", ""], [("5,900", "1/1686"), ("4,000", "")], "")
    res = AnalysisResult()
    res.extents, res.surveys = (0, 0, 20000, 15000), [SETTLE, TILT]
    f = str(tmp_path / "a.dxf")
    survey_dxf.export(f, res, SV.purposes({}))
    E = list(ezdxf.readfile(f).modelspace())
    t = {e.dxf.text for e in E if e.dxftype() == "TEXT" and e.dxf.layer in ("SV-SETTLE", "SV-TILT")}
    assert {"1520", "1523.5", "5,900", "4,000", "1/1686", "1/1023 (A)"} <= t
    assert [e for e in E if e.dxf.layer == "SV-TILT" and e.dxftype() == "LWPOLYLINE"]


def test_scale_rotate_moves_line():
    from cad_analysis.survey import survey_dxf
    assert survey_dxf._moved_rec(TILT, 100, 10)["line"] == [10100, 2010, 10100, 5010]


def test_pc_canvas():
    """PC 화면 — 선 · 높이 · 거리 · 높이차 · 결과 글자"""
    import types

    from cad_analysis.survey.survey_app import SurveyMixin
    out = []
    cv = types.SimpleNamespace(**{k: (lambda *a, _k=k, **kw: out.append((_k, kw.get("text")))) for k in ("create_line", "create_text", "create_oval")})
    me = types.SimpleNamespace(cv=cv, w2s=lambda x, y: (x / 20, -y / 20))
    for r in (SETTLE, TILT):
        SurveyMixin._draw_sv_line(me, r, "#000", ("t",), False)
    assert {"1520", "1523.5", "5,900", "1/1686", "4,000", "1/1023 (A)"} <= {t for k, t in out if k == "create_text"}


def test_pc_window(bdoi, home):  # noqa: F811
    """어플 파일(.strsv) → PC 가져오기 → 도면 · 오른쪽 입력창"""
    import os

    import strsv_util as U
    recs = [(1, dict(U.rec(r["uid"], r["no"], r["x"], r["y"]), **{k: v for k, v in r.items() if k != "id"}, name="")) for r in (SETTLE, TILT, HIGH)]
    f = U.make(home / "a.strsv", [dict(name="1F 구조평면도", suid="s1", image=U.png(1600, 1200), cat="구조평면도", lv="1F")], recs=recs)
    bdoi.mobile_import(str(f))
    wait(bdoi, lambda: bdoi.res is not None and not bdoi.busy, 10)
    pump(bdoi)
    assert {s["purpose"]: s["line"] for s in bdoi.res.surveys if s["uid"] != "h"} == {"부동침하": SETTLE["line"], "기울기": TILT["line"]}
    on = {bdoi.cv.itemcget(i, "text") for i in bdoi.cv.find_all() if bdoi.cv.type(i) == "text"}
    assert {"1520", "1523.5", "1/1023 (A)"} <= on
    for u, want in (("s", ("부동침하", "3.5mm", "1/1686", "A")), ("t", ("기울기", "도분초법", "θH", "1/1023", "A")), ("h", ("높이변위법", "8m", "2m", "10mm", "1/600", "B"))):
        bdoi._sv_select(next(s["id"] for s in bdoi.res.surveys if s["uid"] == u), center=True)
        pump(bdoi)
        got = texts(bdoi.sv_form)
        assert all(x in got for x in want), got
        assert ("θH" in got) == (u == "t") and ("변위 δ" in got) == (u == "h")
        if os.environ.get("STRCAD_SHOT"):
            from PIL import ImageGrab
            bdoi.root.deiconify()
            pump(bdoi, sec=1)
            ImageGrab.grab(xdisplay=os.environ["DISPLAY"]).save(f"{os.environ['STRCAD_SHOT']}/pc_{u}.png")


pytest.importorskip("playwright.sync_api")

import strsv_util as U  # noqa: E402
from test_task_file_app import browser, phone, shot  # noqa: E402,F401


@pytest.fixture(params=[(412, 900), (1280, 800)], ids=["phone", "tab"])
def app(browser, tmp_path, request):  # noqa: F811
    pg = phone(browser, *request.param)
    pg.tag = request.node.callspec.id
    f = U.make(tmp_path / "a.strsv", [dict(name="1F", suid="s1", image=U.png()), dict(name="2F", suid="s2", image=U.png())], recs=[])
    pg.evaluate("async (b) => { await openBytes(Uint8Array.from(atob(b), (c) => c.charCodeAt(0)), 'a.strsv'); HOME.hide && HOME.hide(); }",
                base64.b64encode(open(f, "rb").read()).decode())
    pg.wait_for_function("S.db && S.sheets.length === 2")
    pg.evaluate("() => { document.querySelector('#home').classList.add('hidden'); S.penOnly = false; loadSheet(0); setMode('point'); }")
    pg.wait_for_timeout(300)
    yield pg
    assert not pg.errs, pg.errs
    pg.context.close()


def at(pg, x, y):
    """도면 좌표(mm) → 화면"""
    b = pg.locator("#cv").bounding_box()
    sx, sy = pg.evaluate("([x, y]) => w2s(x, y)", [x, y])
    return b["x"] + sx, b["y"] + sy


def drag(pg, a, b, name=None):
    pg.mouse.move(*at(pg, *a))
    pg.mouse.down()
    pg.mouse.move(*at(pg, *b), steps=5)
    if name:
        shot(pg, f"{name}_{pg.tag}")
    pg.mouse.up()


def enter(pg, kind):
    pg.click("#modeMore")
    shot(pg, f"menu_open_{pg.tag}")
    pg.click("#modeSeg [data-mode=tilt]")
    pg.locator("#pointOpts .pre", has_text=kind).click()


def test_menu_fold(app):
    pg = app
    vis = lambda: [m for m in ("point", "sketch", "load", "tilt", "dev") if pg.locator(f"#modeSeg [data-mode={m}]").is_visible()]  # noqa: E731
    assert vis() == ["point", "sketch"]
    shot(pg, f"menu_{pg.tag}")
    pg.click("#modeMore")
    assert vis() == ["point", "sketch", "load", "tilt", "dev"]
    pg.click("#modeSeg [data-mode=load]")
    assert vis() == ["point", "sketch", "load", "tilt", "dev"]           # 골라도 펼친 그대로 (화살표를 눌러야 접힘)
    pg.click("#modeMore")
    assert vis() == ["point", "sketch", "load"]                          # 접어도 고른 것은 보임
    pg.click("#modeMore")
    assert pg.evaluate("S.mode") == "load"


@pytest.mark.parametrize("app", [(w, 800) for w in (320, 360, 384, 412, 480, 599)], ids=lambda v: str(v[0]), indirect=True)
def test_menu_all_tappable(app):
    """(v2.126) 휴대폰: 펼친 메뉴는 아이콘만 — 다섯 개 + 화살표가 서로 · 화면 밖으로 가리지 않고 실제로 눌림"""
    pg, w = app, app.viewport_size["width"]
    pg.set_default_timeout(4000)
    hit = """(all) => [...document.querySelectorAll('#modeSeg button')].filter((b) => b.offsetWidth).map((b) => { const r = b.getBoundingClientRect();
        const ok = [0.15, 0.5, 0.85].every((k) => b.contains(document.elementFromPoint(r.left + r.width * k, r.top + r.height / 2)));
        return [b.dataset.mode || "more", ok && r.width >= 44 && r.height >= 36 && r.right <= innerWidth, getComputedStyle(b).fontSize === "0px"]; })"""
    tall = "document.querySelector('#modeSeg').offsetHeight"
    h0 = pg.evaluate(tall)
    for m in ("point", "sketch", "load", "tilt", "dev"):
        pg.click("#modeMore")
        assert pg.evaluate(tall) == h0                                    # 펼쳐도 줄 높이가 그대로 (아래 도구창에 안 닿게)
        got = pg.evaluate(hit)
        assert [g[0] for g in got] == ["point", "sketch", "load", "tilt", "dev", "more"] and all(g[1] and g[2] for g in got), (w, m, got)
        if m == "point" and w in (360, 412):
            shot(pg, f"icons_{w}")
        pg.click(f"#modeSeg [data-mode={m}]")
        assert pg.evaluate("S.mode") == m and pg.locator(f"#modeSeg [data-mode={m}]").get_attribute("aria-label")
        got = pg.evaluate(hit)
        assert len(got) == 6 and all(g[1] and g[2] for g in got), (w, m, got)      # 눌러도 아이콘 그대로
        if m == "tilt" and w == 412:
            shot(pg, "icons_picked")
        pg.click("#modeMore")
        got = pg.evaluate(hit)                                           # 접은 뒤에도 가려지는 것 없음
        assert all(g[1] for g in got), (w, m, got)
        if m == "tilt" and w in (360, 412):
            shot(pg, f"folded_{w}")


def test_settle(app):
    pg = app
    enter(pg, "부동침하")
    oy = pg.evaluate("S.view.oy")
    drag(pg, (9000, 17000), (10000, 18000))
    c = pg.locator("#tsCard")
    assert c.get_by_label("거리 (mm)", exact=True).count() == 0            # 첫 점은 높이만
    c.get_by_label("점 1 높이 (mm)").fill("1520")
    drag(pg, (20000, 17000), (25873, 18000), "settle_drag")              # 높이를 적었으면 바로 다음 점
    raw = pg.evaluate("Math.hypot(S.recs[0].line[2]-S.recs[0].line[0], S.recs[0].line[3]-S.recs[0].line[1])")
    d = c.get_by_label("거리 (mm)", exact=True)
    assert int(d.input_value()) == pytest.approx(raw, abs=1) and abs(raw - 15873) < 150
    d.fill("15873")
    for b, v in (("10", "15870"), ("100", "15900"), ("1000", "16000")):
        c.locator(".ts-rd").get_by_text(b, exact=True).click()
        assert d.input_value() == v
    for b, v in (("＋10", "16010"), ("＋50", "16060"), ("－10", "16050"), ("－50", "16000")):
        c.get_by_text(b, exact=True).click()
        assert d.input_value() == v
    shot(pg, f"settle_card_{pg.tag}")
    drag(pg, (24000, 17000), (26000, 18000))                             # 높이를 안 적었으면 같은 점 다시 찍기
    assert pg.evaluate("S.recs[0].line.length") == 4
    big = c.locator(".ts-final strong")
    assert big.all_inner_texts() == ["-", "-"]                            # 높이를 안 적었으면 비움
    for h, want in (("1520", ["0", "A"]), ("1552", ["1/500", "B"]), ("1600", ["1/200", "D"]), ("1523.5", ["1/4571", "A"])):
        c.get_by_label("점 2 높이 (mm)").fill(h)
        assert big.all_inner_texts() == want
    c.get_by_label("점 2 높이 (mm)").fill("1552")
    d.fill("8000")                                                       # 거리를 고쳐도 바로
    assert big.all_inner_texts() == ["1/250", "C"]
    c.get_by_text("산정기준").click()
    assert pg.locator(".ov2 tr.on th").inner_text() == "C"
    pg.locator(".ov2").get_by_text("닫기").click()
    d.fill("16000")
    y = pg.evaluate("w2s(...S.recs[0].line.slice(2))[1]")
    assert y + 18 <= c.evaluate("(e) => e.offsetTop")                     # 점 아래 1/n 글자가 입력창에 안 가림
    shot(pg, f"settle_grade_{pg.tag}")
    c.get_by_label("점 2 높이 (mm)").fill("1523.5")
    c.get_by_text("다음 점 찍기").click()
    drag(pg, (25000, 13000), (26000, 13000))
    c.get_by_label("점 3 높이 (mm)").fill("1518")
    assert "(5.5 / " in c.locator(".ts-final small").first.inner_text()
    c.get_by_text("완료", exact=True).click()
    assert pg.evaluate("[S.recs.length, TLS.rec, S.recs[0].fields.npt, S.recs[0].fields.diff, S.recs[0].no]") == [1, None, "3", "5.5", 1]
    assert pg.evaluate("S.view.oy") == pytest.approx(oy)                  # 입력창 때문에 밀린 도면은 제자리로
    pg.wait_for_timeout(2800)
    shot(pg, f"settle_done_{pg.tag}")
    drag(pg, (9000, 9000), (10000, 9000))                                # 두 번째 곳 · 점 1개로 나가면 안 남음
    assert pg.evaluate("TLS.rec.no") == 2
    pg.evaluate("setMode('point')")
    assert pg.evaluate("S.recs.length") == 1
    # 입력창에서 고치기 · 저장 · 이어서 찍기
    pg.evaluate("() => { selectRec(S.recs[0].uid, true); beginEdit(); renderForm(); }")
    p = pg.locator("#panel")
    p.get_by_label("점 1 높이 (mm)").fill("1510")
    p.locator(".ts-seg").first.click()
    shot(pg, f"settle_panel_{pg.tag}")
    p.locator(".b.ok", has_text="저장").click()
    assert pg.evaluate("S.recs[0].fields.diff") == "13.5"
    assert pg.evaluate("[S.recs[0].fields.slope, S.recs[0].fields.grade]") == ["1/909", "A"]         # 두 구간 가운데 큰 쪽 (5000 / 5.5)
    pg.evaluate("PO.undo()")
    assert pg.evaluate("S.recs.length") == 0
    pg.evaluate("PO.redo()")
    assert pg.evaluate("S.recs.length") == 1
    pg.evaluate("() => { selectRec(S.recs[0].uid, true); beginEdit(); renderForm(); }")
    p.get_by_text("이어서 점 찍기").click()
    drag(pg, (13000, 13000), (14000, 12000))
    pg.locator("#pointOpts .go").click()
    assert pg.evaluate("[S.recs.length, S.recs[0].line.length]") == [1, 8]
    pg.evaluate("loadSheet(1)")                                          # 도면을 바꿔도 이 도면 기록은 그대로
    assert pg.evaluate("S.recs.length") == 0
    pg.evaluate("loadSheet(0)")
    assert pg.evaluate("S.recs[0].line.length") == 8


def tool(pg, t):
    pg.locator(f'#skOps button[title="{t}"]').click()


def test_left_tools(app):
    """왼쪽 도구 — 직교 · 되돌리기(점 / 조사) · 지우기 · 영역선택 이동 · 복사"""
    pg = app
    pg.on("dialog", lambda d: d.accept())
    enter(pg, "부동침하")
    n = "S.recs.length"
    tool(pg, "직교")
    oy = pg.evaluate("S.view.oy")
    drag(pg, (12000, 17000), (14000, 18000))
    c = pg.locator("#tsCard")
    c.get_by_label("점 1 높이 (mm)").fill("1520")
    drag(pg, (24000, 17000), (26000, 18900), "tools_ortho")               # 비스듬히 끌어도 가로로
    c.get_by_label("점 2 높이 (mm)").fill("1540")
    c.get_by_text("다음 점 찍기").click()
    drag(pg, (24000, 13000), (25000, 11000))                             # 세로로
    ln = pg.evaluate("S.recs[0].line")
    assert ln[1] == ln[3] and ln[2] == ln[4] and ln[5] < ln[3] and len(ln) == 6
    c.get_by_text("다음 점 찍기").click()
    assert pg.evaluate("S.view.oy") == pytest.approx(oy)                  # 다음 점을 찍을 땐 도면이 제자리
    shot(pg, f"tools_settle_{pg.tag}")
    tool(pg, "영역선택")                                                  # 찍는 중에는 안 켜짐
    assert pg.evaluate("PO.op") is None
    tool(pg, "되돌리기")                                                  # 찍는 중 = 마지막 점
    assert pg.evaluate("S.recs[0].line") == ln[:4]
    tool(pg, "앞으로")
    assert pg.evaluate("[S.recs[0].line, S.recs[0].fields.npt]") == [ln, "3"]
    tool(pg, "되돌리기")
    pg.locator("#pointOpts .go").click()
    tool(pg, "되돌리기")                                                  # 완료한 뒤 = 조사 하나
    assert pg.evaluate(n) == 0
    tool(pg, "앞으로")
    assert pg.evaluate("S.recs[0].line") == ln[:4]
    pg.locator("#pointOpts").get_by_text("기울기", exact=True).click()
    drag(pg, (30000, 8000), (31000, 13000))
    m = pg.locator("#modal")
    a = pg.evaluate("TLS.rec.line")
    assert a[0] == a[2] and a[3] > a[1]                                  # 화살표도 세로로
    m.locator(".b.ok").click()
    assert pg.evaluate(n) == 2
    tool(pg, "영역선택")
    drag(pg, (28500, 7000), (32000, 14500))                              # 화살표만 고름
    assert pg.evaluate("PO.selSet.size") == 1
    drag(pg, (30000, 10000), (33000, 10500))                             # 이동 (직교 = 가로)
    b = pg.evaluate("S.recs.find((r) => r.purpose === '기울기').line")
    assert b[1::2] == a[1::2] and b[0] - a[0] == pytest.approx(3000, abs=150) and b[2] - a[2] == b[0] - a[0]
    shot(pg, f"tools_area_{pg.tag}")
    tool(pg, "되돌리기")
    assert pg.evaluate("S.recs.find((r) => r.purpose === '기울기').line") == a
    made = pg.evaluate("() => { const o = S.recs.find((r) => r.purpose === '기울기'), p = anchor(o), q = bubble(o); return copyRecTo(o, [p[0] - 4000, p[1]], [q[0] - 4000, q[1]], { quiet: true }).line; }")
    assert made == [v - 4000 if i % 2 == 0 else v for i, v in enumerate(a)] and pg.evaluate(n) == 3
    tool(pg, "지우기")
    pg.mouse.click(*at(pg, 18000, ln[1]))                                # 선을 눌러도 지워짐
    assert pg.evaluate("S.recs.map((r) => r.purpose)") == ["기울기", "기울기"]
    tool(pg, "되돌리기")
    assert pg.evaluate(n) == 3
    pg.evaluate("setMode('point')")                                      # 메뉴를 옮기면 도구는 꺼짐
    assert pg.evaluate("PO.op") is None
    tool(pg, "직교")


def test_buttons_do_not_stick(app):
    """저장 · 취소 줄이 입력칸 위에 떠 있지 않음 — 새로 만들 때 · 고칠 때"""
    pg = app
    enter(pg, "기울기")
    drag(pg, (20000, 8000), (20000, 14000))
    css = "(s) => getComputedStyle(document.querySelector(s)).position"
    assert pg.evaluate(css, "#modal .ts-foot") == "static"
    pg.set_viewport_size({"width": pg.viewport_size["width"], "height": 480})      # 키보드가 올라온 높이
    x = pg.locator("#modal").get_by_label("L 수평거리 (m)")
    x.click()
    pg.wait_for_timeout(300)
    shot(pg, f"key_{pg.tag}")
    b, k = x.bounding_box(), pg.locator("#modal .ts-foot").bounding_box()
    assert k["y"] >= b["y"] + b["height"] + 200                          # 버튼 줄은 입력칸들 아래에
    pg.locator("#modal .b.ok").click()                                   # 밀어서 누를 수 있음
    pg.evaluate("() => { selectRec(S.recs[0].uid, true); beginEdit(); renderForm(); }")
    assert pg.evaluate("getComputedStyle(document.querySelector('#form > .btns:last-child')).position") == "static"
    pg.locator("#form .b.ok", has_text="저장").click()


def slope(L, h, lo, d):
    r = math.radians
    return (L * math.tan(r(90 - h)) + L * math.tan(r(lo - 90)) / math.cos(r(d))) / (L * math.tan(r(d)))


def test_tilt(app):
    pg = app
    enter(pg, "기울기")
    drag(pg, (20000, 8000), (20000, 14000), "tilt_drag")
    m = pg.locator("#modal")
    m.locator(".ts-guide img").wait_for()
    pg.wait_for_function("document.querySelector('#modal .ts-guide img').naturalWidth > 0")
    shot(pg, f"tilt_sheet_{pg.tag}")
    m.get_by_text("계산", exact=True).click()
    assert m.locator(".ts-final").count() == 0                           # 값이 없으면 계산 안 함
    m.get_by_label("L 수평거리 (m)").fill("20")
    for lab, v in (("θH", (65, 12, 30)), ("θL", (94, 5, 0)), ("θd", (0, 1, 48))):
        for u, x in zip(("도", "분", "초"), v):
            m.get_by_label(f"{lab} {u}").fill(str(x))
    m.get_by_text("계산", exact=True).click()
    n = slope(20, 65 + 12 / 60 + 30 / 3600, 94 + 5 / 60, 1.8 / 60)
    assert m.locator(".ts-final strong").all_inner_texts() == [f"1/{round(n)}", "A"]
    assert pg.evaluate("() => { const w = document.querySelector('#modal .ts-tilt').getBoundingClientRect().right + 1; return [...document.querySelectorAll('#modal .ts-dms > *')].every((e) => e.getBoundingClientRect().right <= w); }")      # 초(″) 칸이 안 잘림
    shot(pg, f"tilt_result_{pg.tag}")
    m.get_by_text("산정기준").click()
    ov = pg.locator(".ov2")
    assert ov.locator("tr.on th").inner_text() == "A" and ov.locator("tr").count() == 6
    shot(pg, f"tilt_criteria_{pg.tag}")
    ov.get_by_text("닫기").click()
    assert m.get_by_text("도(소수)").count() == 0                        # 각도는 도 · 분 · 초로만
    m.get_by_label("θL 도").fill("95")
    assert m.locator(".ts-final").count() == 0                           # 값을 고치면 예전 결과는 지움
    m.get_by_label("θL 도").fill("94")
    m.locator(".b.ok").click()                                           # 저장하면 자동 계산
    assert pg.evaluate("[S.recs[0].fields.slope, S.recs[0].fields.grade]") == [f"1/{round(n)}", "A"]
    pg.wait_for_timeout(2800)
    shot(pg, f"tilt_done_{pg.tag}")
    before = pg.evaluate("S.recs[0].line")
    pg.evaluate("() => { const a = anchor(S.recs[0]); moveRecTo(S.recs[0], [a[0] + 1000, a[1] - 500], null); }")      # 이동 = 화살표 전체
    assert pg.evaluate("S.recs[0].line") == [v + (-500 if i % 2 else 1000) for i, v in enumerate(before)]
    pg.mouse.click(*at(pg, *pg.evaluate("bubble(S.recs[0])")))            # 번호를 누르면 고치기
    assert pg.evaluate("S.edit && S.edit.purpose") == "기울기"
    shot(pg, f"tilt_panel_{pg.tag}")


def test_tilt_height(app):
    """높이변위법 — (H − H₂) / δ = x → 1/x"""
    pg = app
    enter(pg, "기울기")
    drag(pg, (20000, 8000), (20000, 14000))
    m = pg.locator("#modal")
    m.get_by_text("높이변위법", exact=True).click()
    pg.wait_for_function("(i => i.src.includes('_hd') && i.naturalWidth > 0)(document.querySelector('#modal .ts-guide img'))")
    assert m.get_by_label("θH 도").count() == 0
    shot(pg, f"hd_sheet_{pg.tag}")
    lab = {"L": "L 수평거리 (m)", "H": "H 상부 검측점 ~ 변위 검측부분 (m)", "H2": "H2 변위 검측부분 ~ 건축물 하부 (m)", "d": "δ 변위 검측부분의 변위값 (mm)"}
    put = lambda **k: [m.get_by_label(lab[a], exact=True).fill(v) for a, v in k.items()]  # noqa: E731
    calc = lambda: m.get_by_text("계산", exact=True).click()  # noqa: E731
    big = m.locator(".ts-final strong")
    put(L="20", H="8")
    calc()
    assert big.count() == 0                                              # 값이 덜 들어감
    put(H2="9", d="10")
    calc()
    assert big.count() == 0 and "H 가 H₂ 보다" in pg.locator("body").inner_text()
    put(H2="2")
    calc()
    assert big.all_inner_texts() == ["1/600", "B"] and "10.000 m" in m.locator(".ts-vals").inner_text()
    assert pg.evaluate("() => { const w = document.querySelector('#modal .ts-tilt').getBoundingClientRect().right + 1; return [...document.querySelectorAll('#modal .ts-dms > *, #modal .ts-unit > *')].every((e) => e.getBoundingClientRect().right <= w); }")
    pg.wait_for_timeout(3200)
    shot(pg, f"hd_result_{pg.tag}")
    m.get_by_text("도분초법", exact=True).click()                        # 바꿨다가 돌아와도 적은 값 그대로
    assert big.count() == 0 and m.get_by_label(lab["L"]).input_value() == "20"
    m.get_by_text("높이변위법", exact=True).click()
    assert big.all_inner_texts() == ["1/600", "B"]
    put(d="12")
    m.locator(".b.ok").click()                                           # 저장하면 자동 계산
    f = pg.evaluate("S.recs[0].fields")
    assert (f["way"], f["hH"], f["hH2"], f["hD"], f["slope"], f["grade"]) == ("높이변위법", "8", "2", "12", "1/500", "B")
    pg.evaluate("() => { selectRec(S.recs[0].uid, true); beginEdit(); renderForm(); }")
    assert pg.locator("#panel").get_by_label(lab["d"]).input_value() == "12"
    shot(pg, f"hd_panel_{pg.tag}")
    assert [pg.evaluate("(a) => { const c = TLS.calcHeight({ hH: a[0], hH2: a[1], hD: a[2] }); return c.err ? 'err' : c.txt + c.g; }", a)
            for a in (["8", "8", "1"], ["8", "0", "0"], ["8", "-1", "3"], ["7.5", "0", "10"], ["9", "1.5", "50"], ["9", "1.5", "50.1"])] == ["err", "0A", "err", "1/750A", "1/150D", "1/149E"]


def test_tilt_old_decimal(app):
    """예전에 도(소수)로 적은 기록 — 도 · 분 · 초로 보이고 결과는 그대로"""
    pg = app
    old = dict(TILT, x=20000, y=8000, line=[20000, 8000, 20000, 14000], fields={"L": "20", "thH": "65.208333", "thL": "94.083333", "thd": "0.03", "slope": "1/1018", "grade": "A"})
    pg.evaluate("(r) => { delete r.id; saveRec(r); selectRec('t', true); beginEdit(); renderForm(); }", old)
    p = pg.locator("#panel")
    v = [[p.get_by_label(f"{k} {u}").input_value() for u in ("도", "분", "초")] for k in ("θH", "θL", "θd")]
    assert v == [["65", "12", "30"], ["94", "5", "0"], ["0", "1", "48"]]
    assert p.locator(".ts-final strong").first.inner_text() == "1/1018"
    assert pg.evaluate("S.recs[0].fields.thH") == "65.208333"


@pytest.mark.parametrize("n,g", [(750, "A"), (749.7, "B"), (500, "B"), (499, "C"), (250, "C"), (249, "D"), (150, "D"), (149, "E")])
def test_grade_limits(browser, n, g):  # noqa: F811
    pg = phone(browser)
    td = math.degrees(math.atan(20 / n / 20 * (1 + 1e-9 if n != int(n) else 1 - 1e-9)))      # H1 ≈ 20 m (a = 45°, b = 0)
    r = pg.evaluate("(td) => TLS.calcTilt({ L: '20', thH: '45', thL: '90', thd: String(td) })", td)
    assert r["g"] == g and r["txt"] == f"1/{math.floor(n)}"
    assert pg.evaluate("[TLS.ang('359-59-20'), TLS.ang('0-61-0'), TLS.calcTilt({ L: '20', thH: '45', thL: '90', thd: '359-59-20' }).dl > 0]") == [pytest.approx(359.98889, abs=1e-4), None, True]
    pg.context.close()


def test_slope_same_on_pc(browser):  # noqa: F811
    """PC slope_of 와 어플 부동침하 기울기 · 등급이 같은지 (경계 포함)"""
    from test_sketch_pline import phone
    pg = phone(browser, 412, 900)
    for d, dh in ((5000, 10), (7499, 10), (7500, 10), (7496, 10), (2499, 10), (1500, 10), (1494, 10), (100, 0), (900, 7), (10, 30)):
        r = dict(SETTLE, line=[0, 0, d, 0], fields={"pts": [{"h": "0", "d": ""}, {"h": str(dh), "d": ""}]})
        assert pg.evaluate("(r) => TLS.short(r)", r) == "2점 · {} ({})".format(*SV.slope_of(d, dh)), (d, dh)
