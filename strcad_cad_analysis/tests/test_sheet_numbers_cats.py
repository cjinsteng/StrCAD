"""도면마다 1번부터 매기는 번호 · 도면 분류 추가/삭제 시험 (v2.113) — 진짜 어플 화면(브라우저) + PC 가져오기"""
import base64
import json
import sqlite3

import pytest

pytest.importorskip("playwright.sync_api")

import strsv_util as U
from cad_analysis.common import db, settings
from cad_analysis.link import sync
from test_task_file_app import browser, phone, shot  # noqa: F401


def crack(uid, no, x, **kw):
    return dict(U.rec(uid, no, x, 9000), purpose="균열검토", label=str(no), fields={"ctype": "균열"}, **kw)


def equip(uid, no, x, **eq):
    return dict(U.rec(uid, no, x, 15000), purpose="장비조사", fields={"eq": {k: {"no": v, "v": {}} for k, v in eq.items()}})


def pack(path, meta=None):
    f = U.make(path, [dict(name="1F", suid="s1", image=U.png()), dict(name="2F", suid="s2", image=U.png())],
               recs=[(1, crack("c1", 1, 5000)), (1, crack("c2", 2, 9000)), (1, crack("c4", 4, 12000)), (1, equip("e1", 1, 5000, SH="1", DS="3")),
                     (2, crack("d1", 1, 5000))])
    con = sqlite3.connect(f)
    for k, v in (meta or {}).items():
        con.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (k, json.dumps(v, ensure_ascii=False)))
    con.commit()
    con.close()
    return f


@pytest.fixture
def app(browser, tmp_path):  # noqa: F811
    pg = phone(browser)
    f = pack(tmp_path / "a.strsv")
    pg.evaluate("async (b) => { await openBytes(Uint8Array.from(atob(b), (c) => c.charCodeAt(0)), 'a.strsv'); HOME.hide && HOME.hide(); }",
                base64.b64encode(open(f, "rb").read()).decode())
    pg.wait_for_function("S.db && S.sheets.length === 2")
    pg.evaluate("() => { document.querySelector('#home').classList.add('hidden'); loadSheet(0); }")
    pg.wait_for_timeout(300)
    yield pg
    assert not pg.errs, pg.errs
    pg.context.close()


GO = "(n) => loadSheet(S.sheets.findIndex((s) => s.name === n))"


def test_numbers_per_sheet(app):
    pg = app
    nx = "[crackNew(), crackMissing(), eqNextNo('SH'), eqNextNo('DS'), eqMissing('DS')]"
    assert pg.evaluate(nx) == ["5", [3], 2, 4, [1, 2]]
    pg.evaluate(GO, "2F")
    assert pg.evaluate(nx) == ["2", [], 1, 1, []]
    assert pg.evaluate("crackCount('1', '')") == 1                     # 1F 의 1번과 따로 셈
    # 2F 1번을 고쳐도 1F 1번은 그대로
    pg.evaluate("() => { const r = JSON.parse(JSON.stringify(S.recs[0])); r.memo = '2층'; saveRec(r); syncCrackSiblings(r); }")
    assert pg.evaluate("JSON.parse(q(\"SELECT rec FROM surveys WHERE uid='c1'\")[0].rec).memo || ''") == ""
    # 촬영 목록에서 다른 도면 기록을 찍을 때는 그 기록의 도면 기준
    assert pg.evaluate("() => { S.photoSheet = S.sheets.find((s) => s.name === '1F'); const n = eqNextNo('SH'); S.photoSheet = null; return n; }") == 2
    # 1F 의 균열을 2F 에 놓으면 2F 의 새 번호
    pg.evaluate(GO, "1F")
    pg.evaluate("() => startPlacing(S.recs.find((r) => r.uid === 'c4'), true)")
    pg.evaluate(GO, "2F")
    pg.evaluate("placeRec(9000, 9000)")
    assert sorted(pg.evaluate("S.recs.map((r) => r.label)")) == ["1", "2"]


MAKE_DEV = """async () => { setMode('dev'); DV.dialog(null, [3000, 3000, 8000, 3000]); document.querySelector('.ov2 .b.ok').click(); await new Promise((r) => setTimeout(r, 600)); }"""


def test_devview_continues_plan_numbers(app):
    """전개도의 번호 = 그 평면도의 다음 번호부터, 평면도도 전개도 다음 번호로"""
    pg = app
    pg.evaluate(MAKE_DEV)
    assert pg.evaluate("S.sheet.name") == "1F 전개도 A" and pg.evaluate("S.recs.length") == 0
    assert pg.evaluate("[crackNew(), crackMissing(), eqNextNo('SH'), eqNextNo('DS'), nextNo('균열검토')]") == ["5", [3], 2, 4, 5]
    pg.evaluate("saveRec({uid: 'v1', id: 1, no: 5, label: '5', purpose: '균열검토', x: 4000, y: 4000, photos: [], fields: {ctype: '균열'}})")
    pg.evaluate(GO, "1F")
    assert pg.evaluate("[crackNew(), nextNo('균열검토')]") == ["6", 6]
    pg.evaluate(GO, "2F")
    assert pg.evaluate("[crackNew(), eqNextNo('SH')]") == ["2", 1]
    # 받은 파일이라 평면도의 도면 번호가 달라도 구간 표시로 찾음
    pg.evaluate("() => { const r = DV.rows()[0], o = r.origin; o.dev.parent = S.sheet.id; run('UPDATE sheets SET origin=? WHERE id=?', [JSON.stringify(o), r.id]); }")
    assert pg.evaluate("crackNew()") == "2"


def test_same_sheet_name_gets_number_in_photo(app):
    pg = app
    pg.evaluate("() => { for (const s of S.sheets) setSheetMeta(s.id, {name: '1F'}); }")
    got = pg.evaluate("""() => S.sheets.map((s) => { S.photoSheet = s; const r = crackPhotoName({uid: 'n', label: '9'}); const b = photoBase({no: 1, purpose: '전경사진'}); S.photoSheet = null; return [r, b.split('_')[1]]; })""")
    assert got == [["1F_No.09", "1F"], ["1F(2)_No.09", "1F(2)"]]


def test_photo_names_do_not_clash(app):
    pg = app
    add = """async ([uid, eqc]) => { const c = document.createElement('canvas'); c.width = c.height = 20; const b = await new Promise((r) => c.toBlob(r, 'image/jpeg'));
      const r = S.recs.find((x) => x.uid === uid), ids = await addPhotoFiles([new File([b], 'a.jpg', {type: 'image/jpeg'})], r, eqc); r.photos = [...(r.photos || []), ...ids]; saveRec(r); await PHQ.flush();
      return r.photos.map((id) => photoName(id)); }"""
    assert pg.evaluate(add, ["c1", None]) == ["1F_No.01.jpg"]
    assert pg.evaluate(add, ["c1", None]) == ["1F_No.01-01.jpg", "1F_No.01-02.jpg"]
    assert pg.evaluate(add, ["e1", "SH"]) == ["1F_장비조사_SH-01.jpg"]
    # 예전 이름 사진이 있는 기록 = 이름은 그대로, 다음 장은 -02
    pg.evaluate("() => { run(\"INSERT INTO photos (uid, survey_uid, name, mime, data, created) VALUES ('old1','c2','No.02.jpg','image/jpeg',x'00','')\"); S.recs.find((r) => r.uid === 'c2').photos = ['old1']; }")
    assert pg.evaluate(add, ["c2", None]) == ["No.02.jpg", "1F_No.02-02.jpg"]
    pg.evaluate(GO, "2F")
    assert pg.evaluate(add, ["d1", None]) == ["1F_No.01.jpg".replace("1F", "2F")]
    # 번호를 고치면 사진 이름도
    pg.evaluate(GO, "1F")
    got = pg.evaluate("""() => { const o = S.recs.find((r) => r.uid === 'c1'), r = JSON.parse(JSON.stringify(o)); r.label = '7'; renameCrackLabel(o, r); saveRec(r); return r.photos.map((id) => photoName(id)); }""")
    assert got == ["1F_No.07-01.jpg", "1F_No.07-02.jpg"]
    assert pg.evaluate("q('SELECT name FROM photos GROUP BY name HAVING COUNT(*) > 1').length") == 0


def test_sheet_cats_add_delete(app):
    pg = app
    pg.evaluate("() => { localStorage.removeItem('sheetTab'); showSheets(); }")
    pg.locator(".sh-more").first.click()
    tabs = "() => [...document.querySelectorAll('.sh-tabs button')].map((b) => b.firstChild.textContent).slice(1)"
    chips = "() => [...document.querySelectorAll('.sh-edit .sk-chips button:not(.cat-add)')].map((b) => b.textContent)"
    assert pg.evaluate(tabs) == pg.evaluate(chips) == ["미정", "평면도(건축)", "평면도(구조)", "입면도", "기타"]
    pg.click(".cat-add")
    pg.fill(".cat-list >> xpath=../div[1]/input", "단면도")
    pg.click("text=＋ 추가")
    shot(pg, "cat_dialog")
    pg.locator(".cat-row:has-text('기타') button").click()
    pg.locator(".btns button:has-text('닫기')").last.click()
    assert pg.evaluate(tabs) == pg.evaluate(chips) == ["미정", "평면도(건축)", "평면도(구조)", "입면도", "단면도"]
    pg.locator(".sh-edit .sk-chips button:has-text('단면도')").click()
    assert pg.evaluate("S.sheets.map((s) => s.cat).sort()") == ["단면도", "미정"]
    assert pg.evaluate(tabs) == pg.evaluate(chips)
    shot(pg, "cat_list")
    # 도면이 있는 분류를 지우면 도면은 '미정' 으로 남음
    pg.once("dialog", lambda d: d.accept())
    pg.evaluate("() => catDialog(() => {})")
    pg.locator(".cat-row:has-text('단면도') button").click()
    assert pg.evaluate("S.sheets.map((s) => s.cat)") == ["미정", "미정"] and "단면도" not in pg.evaluate("sheetCats()")
    assert pg.evaluate("addSheetCat('입면도')") and not pg.evaluate("addSheetCat('기타')") and "기타" in pg.evaluate("sheetCats()")
    # 팀원 파일의 추가 분류는 합치고, 내가 지운 것은 되살리지 않음
    pg.evaluate("mergeSheetCats(JSON.stringify({add: ['단면도', '상세도'], del: ['입면도']}))")
    c = pg.evaluate("sheetCats()")
    assert "상세도" in c and "단면도" not in c and "입면도" in c


def test_team_merge_renumbers_within_sheet(app, tmp_path):
    """다른 사람이 같은 도면에 같은 번호를 만들었을 때만, 그 도면의 다음 번호로 (다른 도면의 같은 번호는 겹침이 아님)"""
    late = {"author": "dev_b", "date": "2026-12-05", "inspector": "팀원"}
    f = U.make(tmp_path / "b.strsv", [dict(name="1F", suid="s1", image=U.png()), dict(name="2F", suid="s2", image=U.png())],
               recs=[(1, dict(equip("x1", 9, 8000, SH="1"), **late)), (2, crack("x2", 1, 9000, **late)), (2, crack("x3", 4, 9500, **late)), (2, dict(equip("x4", 9, 8000, SH="1"), **late))])
    app.evaluate("async (b) => { await FX.mergeBytes(Uint8Array.from(atob(b), (c) => c.charCodeAt(0)), 'b.strsv'); }", base64.b64encode(open(f, "rb").read()).decode())
    got = app.evaluate("""() => Object.fromEntries(q('SELECT uid, rec FROM surveys WHERE deleted=0').map((x) => { const r = JSON.parse(x.rec), e = (r.fields.eq || {}).SH; return [r.uid, e ? e.no : r.label]; }))""")
    assert got == {"c1": "1", "c2": "2", "c4": "4", "e1": "1", "d1": "1", "x1": "2", "x2": "5", "x3": "4", "x4": "1"}


def test_pc_keeps_app_cats(home):
    cfg = settings.load()
    f = pack(home / "a.strsv", {"sheet_cats_m": {"add": ["단면상세", "평면도(구조)"], "del": ["기타"]}})
    r = sync.import_package(str(f), cfg, log=lambda m: None, originals_dir=None, project="건물A")
    assert not r["failed"] and cfg["bdoi_types"] == ["단면상세"]
    sync.export_package(str(home / "b.strsv"), "건물A", cfg, log=lambda m: None)
    con = sqlite3.connect(home / "b.strsv")
    assert json.loads(con.execute("SELECT value FROM meta WHERE key='sheet_cats_m'").fetchone()[0])["del"] == ["기타"]
    con.close()


def test_pc_follows_uncategorized(home):
    seen = []
    f = pack(home / "a.strsv")
    imp = lambda: sync.import_package(str(f), settings.load(), log=lambda m: None, originals_dir=None, project="건물A",  # noqa: E731
                                      on_new_sheet=lambda aid, nm, cat, lv, existing=False: seen.append((nm, cat, existing)))
    imp()
    con = sqlite3.connect(f)
    con.execute("UPDATE sheets SET origin=? WHERE id=1", (json.dumps({"ox": 0, "oy": 0, "cat": "미정", "catm": 1}),))
    con.execute("UPDATE sheets SET origin=? WHERE id=2", (json.dumps({"ox": 0, "oy": 0, "cat": "미정"}),))
    con.commit()
    con.close()
    seen.clear()
    imp()
    assert seen == [("1F", "미정", True)] and len(db.project_sheets("건물A")) == 2
