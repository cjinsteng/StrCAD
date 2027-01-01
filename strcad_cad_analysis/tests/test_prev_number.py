"""전차 손상을 다시 조사할 때 전차번호 그대로 · 번호가 겹치면 고르기 — 진짜 어플 화면(브라우저)"""
import base64
import json
import sqlite3

import pytest

pytest.importorskip("playwright.sync_api")

import strsv_util as U
from test_task_file_app import browser, phone, shot  # noqa: F401

OPEN = """async (b) => { await openBytes(Uint8Array.from(atob(b), (c) => c.charCodeAt(0)), "a.strsv"); HOME.hide(); }"""
RECS = "() => q(\"SELECT rec FROM surveys WHERE deleted=0\").map((r) => JSON.parse(r.rec)).map((r) => [r.label, r.fields.prev_key || '', r.fields.cmem || '']).sort()"


def item(key, story, no, aid, x, member="벽체"):
    return dict(key=key, story=story, no=no, member=member, cmem=member, content="수직균열", ctype="균열", size="", b="0.3", d="1000", skind="cw",
                ea="1", cmp="", photos=[], ph=[], pts=[[x, 9000, x + 2000, 11000, aid]])


@pytest.fixture(params=((412, 900), (1280, 800)), ids=("phone", "tablet"))
def pg(browser, tmp_path, request):
    items = [item("1-1", "1층", "5", 11, 6000), item("1-2", "1층", "12", 11, 12000), item("1-3", "1층", "3.1", 11, 18000),
             item("2-1", "계단실1", "5", 11, 24000, "슬래브"), item("3-1", "2층", "7", 12, 9000), item("3-2", "2층", "-", 12, 15000)]
    old = U.rec("c1", 1, 30000, 20000)
    old.update(purpose="균열검토", label="12", fields={"ctype": "누수", "cmem": "보"})
    f = U.make(tmp_path / "a.strsv", [dict(name="1F", aid=11, suid="s1", cat="전차도면", lv="1F", image=U.png()),
                                       dict(name="2F", aid=12, suid="s2", cat="전차도면", lv="2F", image=U.png())], recs=[(1, old)])
    con = sqlite3.connect(f)
    con.execute("INSERT OR REPLACE INTO meta VALUES ('prev_report',?)", (json.dumps({"floors": [], "items": items, "photos": []}, ensure_ascii=False),))
    con.commit()
    con.close()
    p = phone(browser, *request.param)
    p.size = request.param[0]
    p.set_default_timeout(6000)
    p.evaluate(OPEN, base64.b64encode(open(f, "rb").read()).decode())
    p.wait_for_function("S.sheet && S.sheet.img && PV.has()")
    yield p
    assert not p.errs, p.errs
    p.context.close()


def info(pg, key):
    """목록의 [정보보기] 와 같은 길"""
    pg.evaluate("(k) => { S.listTab = 'prev'; S.pvFloor = '(전체)'; renderList(); const it = PV.itemOf(k), rows = [...document.querySelectorAll('.pv-cardrow')];"
                "rows[PV.data().items.indexOf(it)].querySelector('.pv-b.on').click(); }", key)
    pg.wait_for_selector("#modal.show", timeout=5000)


def save(pg):
    pg.click("#modal .btns .ok")
    pg.wait_for_function("!document.querySelector('#modal').classList.contains('show')")


def test_keeps_number(pg):
    info(pg, "1-1")
    assert pg.inner_text("#modal .pv-title").startswith("5번")
    assert not pg.locator(".ck-dup").count()
    assert "1F_전차No.05" in pg.inner_text("#modal")
    save(pg)
    info(pg, "1-3")
    save(pg)
    assert pg.evaluate(RECS) == [["12", "", "보"], ["3.1", "1-3", "벽체"], ["5", "1-1", "벽체"]]
    assert pg.evaluate("crackNew()") == "13" and pg.evaluate("crackMissing()") == [n for n in range(1, 12) if n != 5]      # 새 손상은 전차번호를 피함
    shot(pg, f"prevno_{pg.size}")
    info(pg, "3-2")                                                         # 번호가 없는 손상은 전처럼 기호로
    assert pg.inner_text("#modal .pv-title").startswith("OCR1")


def test_duplicate_choices(pg):
    info(pg, "1-2")                                                         # 새로 조사한 12번과 겹침
    assert "12번이 이미 있습니다" in pg.inner_text(".ck-dup") and "새로 조사한 손상 · 누수 · 보" in pg.inner_text(".ck-duplist")
    for b in pg.locator("#modal .bigbtn").all():
        assert b.bounding_box()["height"] >= 44
    shot(pg, f"prevdup_{pg.size}")
    pg.click("#modal .bigbtn:has-text('12번 그대로')")
    assert pg.inner_text("#modal .pv-title").startswith("12번") and pg.locator(".ck-dupnote").count()
    save(pg)
    # 번호만 같고 기록은 따로 — 한쪽을 고쳐도 다른 쪽 내용은 그대로
    pg.evaluate("() => { const r = S.recs.find((x) => prevKey(x) === '1-2'); r.fields.cmem = '기둥'; saveRec(r); syncCrackSiblings(r); }")
    assert pg.evaluate(RECS) == [["12", "", "보"], ["12", "1-2", "기둥"]]
    assert pg.evaluate("crackCount('12', '')") == 1

    info(pg, "1-1")
    save(pg)
    info(pg, "2-1")                                                         # 계단실1 의 5번 = 1층 5번과 겹침
    assert "전차 · 1층 5번" in pg.inner_text(".ck-duplist")
    pg.click("#modal .bigbtn:has-text('새 번호 13번')")
    save(pg)
    assert ["13", "2-1", "슬래브"] in pg.evaluate(RECS)


def test_type_number_and_cancel(pg):
    info(pg, "1-2")
    pg.fill(".ck-dupin", "12")
    pg.click("#modal button:has-text('이 번호로')")
    assert pg.locator(".ck-dup").count() == 1                               # 또 겹치면 다시 물음
    pg.fill(".ck-dupin", "40")
    pg.click("#modal button:has-text('이 번호로')")
    assert pg.inner_text("#modal .pv-title").startswith("40번")
    save(pg)
    assert ["40", "1-2", "벽체"] in pg.evaluate(RECS)
    # 기록 창에서 전차번호로 되돌리기 → 겹치므로 다시 물음
    pg.evaluate("() => { const r = S.recs.find((x) => prevKey(x) === '1-2'); selectRec(r.uid, true); beginEdit(); renderForm(); }")
    pg.evaluate("() => [...document.querySelectorAll('.ck-norow .miss')].find((b) => b.textContent === '전차번호 12').click()")
    pg.click("#modal .bigbtn:has-text('12번 그대로')")
    assert pg.evaluate("[S.edit.label, S.edit.no]") == ["12", 12]
    pg.evaluate("cancelEdit()")
    info(pg, "1-1")
    pg.click("#modal .btns .gray:has-text('취소')")
    assert len(pg.evaluate(RECS)) == 2


def test_same_damage_again(pg):
    """'전차보고서 내용' 에서 이미 조사한 손상을 또 고르면 그 기록을 열 수 있음"""
    info(pg, "1-1")
    save(pg)
    pg.evaluate("crackAdd(null)")
    pg.click("#modal .pv-entry")
    pg.click("#modal .pv-opt >> nth=0")
    assert "이미 조사했습니다" in pg.inner_text("#modal")
    pg.click("#modal button:has-text('조사한 기록 열기')")
    pg.wait_for_function("(S.edit || S.sel) && (S.edit || S.sel).label === '5'")
    assert len(pg.evaluate(RECS)) == 2


def test_report_keeps_them_apart():
    """손상물량표: 번호가 같아도 다른 전차 손상이면 따로, 같은 손상의 두 위치는 한 줄"""
    from cad_analysis.common.model import AnalysisResult
    from cad_analysis.survey import report_out as RO
    from cad_analysis.survey import survey as SV
    res = AnalysisResult(extents=(0, 0, 1000, 1000), source_file="", kind="struct")
    res.surveys = [dict(U.rec(u, 5, 10 * k, 10), purpose="균열검토", label="5", fields={"ctype": "균열", "prev_key": pk}) for k, (u, pk) in
                   enumerate((("a", "1-1"), ("b", "1-1"), ("c", "2-1")), 1)]
    its = RO.items(res, SV.DEFAULT_PURPOSES, [RO.PREV_PURPOSE], "1F")
    assert sorted((i["no"], i["count"]) for i in its) == [("5", 1), ("5", 2)]
