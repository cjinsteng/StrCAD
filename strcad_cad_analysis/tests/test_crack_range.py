"""(v2.122) 균열폭 처음~최대 · 검측점 아래 조사 미리 고르기 · 지시선없음 · PDF 쪽 한 번에 고르기 — 어플 화면(브라우저) + PC"""
import base64
import io

import pytest

from cad_analysis.common.model import AnalysisResult
from cad_analysis.survey import report_out as RO
from cad_analysis.survey import survey as SV


# ------------------------------------------------------------------ PC
@pytest.mark.parametrize("a,b,txt,mx", [("0.2", None, "0.2", 0.2), ("0.2", "", "0.2", 0.2), ("0.1", "0.3", "0.1~0.3", 0.3), ("0.5", "0.2", "0.2~0.5", 0.5),
                                        ("0.3", "0.3", "0.3", 0.3), ("", "0.3", "0.3", 0.3), (None, None, "", None)])
def test_width_range(a, b, txt, mx):
    assert SV.width_range(a, b) == (txt, mx)


def _crack(uid, no, w, w2=None, **kw):
    f = {"ctype": "균열", "cmem": "기둥", "crack_w": w, "crack_l": "2"}
    if w2:
        f["crack_w2"] = w2
    return dict(dict(id=no, uid=uid, no=no, label=str(no), purpose="균열검토", x=3000.0 * no, y=3000, bx=900, by=900, fields=f, photos=[]), **kw)


def _items(recs):
    res = AnalysisResult()
    res.extents, res.surveys = (0, 0, 30000, 30000), recs
    return res, RO.items(res, SV.purposes({}), sheet="1F")


def test_repair_by_max_width(tmp_path):
    import openpyxl
    _r, its = _items([_crack("a", 1, "0.1", "0.3"), _crack("b", 2, "0.1"), _crack("c", 3, "0.3"), _crack("d", 4, "0.1", "0.2")])
    assert [i["repair"] for i in its] == ["건식주입공법", "표면처리공법(구)", "건식주입공법", "표면처리공법(구)"]
    assert [i["F"] for i in its] == ["0.1~0.3", 0.1, 0.3, "0.1~0.2"] and all(i["qty"] == 2 for i in its)
    assert RO.scale_text(its[0]) == "cw=0.1~0.3mm, L=2.0m" and RO.size_text(its[0]) == "cw=0.1~0.3mm, L=2m"
    f = str(tmp_path / "a.xlsx")
    RO.write_excel(f, [("1F", its)], log=lambda m: None)
    ws = openpyxl.load_workbook(f).worksheets[0]
    assert [ws["F2"].value, ws["F3"].value] == ["0.1~0.3", 0.1] and ws["N2"].value == "건식주입공법" and ws.column_dimensions["F"].width >= 8


def test_dxf_without_leader(tmp_path):
    import ezdxf
    from cad_analysis.survey import survey_dxf
    n = {}
    for mark in ("dot", "none"):
        res, _i = _items([_crack("a", 1, "0.1", mark=mark)])
        f = str(tmp_path / f"{mark}.dxf")
        survey_dxf.export(f, res, SV.purposes({}))
        E = [e for e in ezdxf.readfile(f).modelspace() if e.dxf.layer.startswith("SV-") and not e.dxf.layer.startswith("SV-LIST")]
        n[mark] = [(e.dxftype(), tuple(round(v) for v in e.dxf.center)[:2]) if e.dxftype() == "CIRCLE" else (e.dxftype(),) for e in E]
    assert sum(t[0] == "LWPOLYLINE" for t in n["dot"]) > sum(t[0] == "LWPOLYLINE" for t in n["none"])
    assert ("CIRCLE", (3900, 3900)) in n["none"]                       # 놓은 자리 그대로 (밀어내지 않음)


# ------------------------------------------------------------------ 어플
pytest.importorskip("playwright.sync_api")

import strsv_util as U  # noqa: E402
from test_task_file_app import browser, phone, shot  # noqa: E402,F401


@pytest.fixture(params=[(412, 900), (1280, 800)], ids=["phone", "tab"])
def app(browser, tmp_path, request):  # noqa: F811
    pg = phone(browser, *request.param)
    pg.tag = request.node.callspec.id
    f = U.make(tmp_path / "a.strsv", [dict(name="1F", suid="s1", image=U.png())], recs=[])
    pg.evaluate("async (b) => { await openBytes(Uint8Array.from(atob(b), (c) => c.charCodeAt(0)), 'a.strsv'); HOME.hide && HOME.hide(); }",
                base64.b64encode(open(f, "rb").read()).decode())
    pg.wait_for_function("S.db && S.sheets.length === 1")
    pg.evaluate("() => { document.querySelector('#home').classList.add('hidden'); S.penOnly = false; loadSheet(0); setMode('point'); }")
    pg.wait_for_timeout(300)
    yield pg
    assert not pg.errs, pg.errs
    pg.context.close()


def drag(pg, dx=0):
    b = pg.locator("#cv").bounding_box()
    x, y = b["x"] + b["width"] * .5 + dx, b["y"] + b["height"] * .5
    pg.mouse.move(x, y)
    pg.mouse.down()
    pg.mouse.move(x + 30, y - 40, steps=4)
    pg.mouse.up()
    pg.wait_for_selector(".lead-mk")


def test_default_asks_survey(app):
    pg = app
    assert pg.locator("#pointOpts .pre").all_inner_texts() == ["균열검토", "장비조사"] and pg.locator("#pointOpts .pre.on").count() == 0
    m, o = pg.locator("#modeSeg").bounding_box(), pg.locator("#pointOpts").bounding_box()
    k = pg.locator("#skOps").bounding_box()
    assert m["y"] + m["height"] <= o["y"] and o["y"] + o["height"] <= k["y"]          # 검측점 아래, 왼쪽 도구판 위
    shot(pg, f"pre_{pg.tag}")
    drag(pg)
    shot(pg, f"mark_{pg.tag}")
    pg.locator(".lead-mk", has_text="화살표").click()
    assert pg.locator("#modal").inner_text().startswith("어떤 조사인가요?")


def test_preselected_crack_range(app):
    pg = app
    pg.locator("#pointOpts .pre", has_text="균열검토").click()
    shot(pg, f"pre_on_{pg.tag}")
    drag(pg)
    pg.locator(".lead-mk", has_text="지시선없음").click()
    pg.locator(".crack-types .opt", has_text="균열").first.click()           # 조사 고르기 없이 바로 균열 입력
    pg.locator(".bigbtn", has_text="새로 만들기").click()
    row = pg.locator("#modal .cw-row")
    row.get_by_text("0.1", exact=True).click()
    row.get_by_label("균열폭 최대 (선택)").click()
    row.get_by_text("0.3", exact=True).click()
    shot(pg, f"crack_{pg.tag}")
    r = "(() => { const r = S.recs[0]; return [r.fields.crack_w, r.fields.crack_w2 ?? null, crackSize(r.fields), r.mark]; })()"
    pg.locator("#modal .b.ok", has_text="저장").click()
    assert pg.evaluate(r) == ["0.1", "0.3", "0.1~0.3mm × ?m", "none"]
    assert pg.evaluate("S.preSurvey") == "균열검토"                          # 이어서 놓을 수 있게 유지
    shot(pg, f"none_{pg.tag}")
    # 수정창: 최대를 다시 눌러 비우면 예전처럼 한 값
    pg.evaluate("() => { selectRec(S.recs[0].uid, true); beginEdit(); renderForm(); }")
    row = pg.locator("#panel .cw-row")
    row.get_by_label("균열폭 최대 (선택)").click()
    shot(pg, f"edit_{pg.tag}")
    row.get_by_role("button", name="0.3", exact=True).click()
    assert pg.evaluate("[crackSize(S.edit.fields), 'crack_w2' in S.edit.fields]") == ["0.1mm × ?m", False]
    pg.evaluate("() => { S.edit = null; S.sel = null; closePanel(); setMode('sketch'); setMode('point'); }")
    assert pg.evaluate("S.preSurvey") is None and pg.locator("#pointOpts .pre.on").count() == 0


def test_preselected_equip(app):
    pg = app
    b = pg.locator("#pointOpts .pre", has_text="장비조사")
    b.click(); b.click()                                                  # 다시 누르면 해제   # noqa: E702
    assert pg.evaluate("S.preSurvey") is None
    b.click()
    drag(pg)
    pg.locator(".lead-mk", has_text="점").first.click()
    assert pg.evaluate("[S.recs[0].purpose, S.recs[0].mark]") == ["장비조사", "dot"]
    shot(pg, f"equip_{pg.tag}")


def test_pdf_pages_one_tap(app):
    from PIL import Image
    pg = app
    ims = [Image.new("RGB", (400, 300), c) for c in ("white", "#eef", "#efe", "#fee")]
    buf = io.BytesIO()
    ims[0].save(buf, "PDF", save_all=True, append_images=ims[1:])
    pg.evaluate("() => { NS.dialog(); }")
    pg.locator('input[type=file][accept="application/pdf,.pdf"]').first.set_input_files({"name": "plan.pdf", "mimeType": "application/pdf", "buffer": buf.getvalue()})
    pg.wait_for_selector(".pp-card")
    on = lambda: [("on" in (c.get_attribute("class") or "").split()) for c in pg.locator(".pp-card").all()]      # noqa: E731
    assert on() == [True] * 4
    for i in (1, 2):
        pg.locator(".pp-card").nth(i).click()
    assert on() == [True, False, False, True]
    pg.locator(".pp-card").nth(2).click()
    assert on() == [True, False, True, True]
    shot(pg, f"pdf_{pg.tag}")
