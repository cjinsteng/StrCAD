"""어플 조사 파일(.strsv) 불러오기 — 도면이 안 보이던 경우들"""
import os

import pytest

from cad_analysis.common import db
from cad_analysis.common.model import AnalysisResult
from cad_analysis.link import sync
from cad_analysis.survey import sheets as SH
import strsv_util as U

quiet = dict(log=lambda *a: None)


def visible(aid):
    """이 도면을 열면 바탕이 보이나 (그림 파일이 열리거나 선이 있음)"""
    from PIL import Image
    _n, res, _c = db.load(aid)
    if res.bg_image:
        try:
            with Image.open(res.bg_image) as im:
                im.load()
            return bool(res.bg_rect)
        except OSError:
            return False
    return bool(res.background or res.members or (res.orig or {}).get("l"))


def test_new_photo_sheet(home):
    f = U.make(home / "a.strsv", [dict(name="1F", suid="sh_a", image=U.png())], recs=[(1, U.rec("r1", 1, 1000, 1000))])
    r = sync.import_package(f, {}, project="P", **quiet)
    assert r["new_sheets"] == 1 and visible(r["aids"][0])


def test_missing_image_file_is_restored(home):
    """PC 의 도면 그림 파일이 없어졌으면(폴더 정리 · 다른 PC 의 DB) 조사 파일 안의 그림으로 되살림"""
    f = U.make(home / "a.strsv", [dict(name="1F", suid="sh_a", image=U.png())])
    aid = sync.import_package(f, {}, project="P", **quiet)["aids"][0]
    os.remove(db.load(aid)[1].bg_image)
    sync.import_package(f, {}, project="P", **quiet)
    assert visible(aid)


def test_broken_image_file_is_restored(home):
    f = U.make(home / "a.strsv", [dict(name="1F", suid="sh_a", image=U.png())])
    aid = sync.import_package(f, {}, project="P", **quiet)["aids"][0]
    p = db.load(aid)[1].bg_image
    with open(p, "r+b") as fh:
        fh.truncate(200)
    sync.import_package(f, {}, project="P", **quiet)
    assert visible(aid)


def test_image_arrives_later(home):
    """처음엔 그림이 빠진 파일(현장 공유로 덜 받은 도면) → 다음에 그림이 든 파일을 불러오면 채워짐"""
    a = U.make(home / "a.strsv", [dict(name="1F", suid="sh_a", image=None)])
    r1 = sync.import_package(a, {}, project="P", **quiet)
    b = U.make(home / "b.strsv", [dict(name="1F", suid="sh_a", image=U.png())])
    r2 = sync.import_package(b, {}, project="P", **quiet)
    assert r1["aids"] == r2["aids"] and visible(r2["aids"][0])
    assert r1["no_image"] == ["1F"] and not r2["no_image"]


def test_pdf_only_sheet(home):
    """그림은 없고 PDF 원본만 든 도면 → PDF 로 바탕을 만듦"""
    pdfium = pytest.importorskip("pypdfium2")
    import io
    d = pdfium.PdfDocument.new()
    d.new_page(400, 300)
    b = io.BytesIO()
    d.save(b)
    f = U.make(home / "a.strsv", [dict(name="1F", suid="sh_a", image=None, pdf=b.getvalue())])
    assert visible(sync.import_package(f, {}, project="P", **quiet)["aids"][0])


def test_same_sheet_in_other_project(home):
    """같은 도면이 다른 프로젝트에 이미 있어도 지금 프로젝트에 들어와야 목록에 보임"""
    f = U.make(home / "a.strsv", [dict(name="1F", suid="sh_a", image=U.png())], recs=[(1, U.rec("r1", 1, 1000, 1000))])
    a1 = sync.import_package(f, {}, project="다른 과업", **quiet)["aids"][0]
    r = sync.import_package(f, {}, project="P", **quiet)
    a2 = r["aids"][0]
    assert a1 != a2 and db.meta(a2)[1] == "P" and visible(a2) and len(db.load(a2)[1].surveys) == 1


def test_same_id_and_name_in_other_project(home):
    """다른 PC 파일의 도면 번호·이름이 우연히 다른 프로젝트 도면과 같아도 섞이지 않음"""
    other = db.save(AnalysisResult(extents=(0, 0, 10, 10)), None, "1F", None, project="다른 과업")
    f = U.make(home / "a.strsv", [dict(name="1F", aid=other, bg=[0, 0, 4000, 0])], recs=[(1, U.rec("r1", 1, 100, 100))])
    r = sync.import_package(f, {}, project="P", **quiet)
    assert r["aids"][0] != other and not db.load(other)[1].surveys


def test_same_project_id_clash(home):
    """같은 이름의 프로젝트라도 번호만 겹친 다른 도면(다른 PC)에 기록이 들어가지 않음"""
    wrong = db.save(SH.new_blank(10, 10), None, "지하1층", None, project="P")
    f = U.make(home / "a.strsv", [dict(name="3층", aid=wrong, suid="sh_3", image=U.png())], recs=[(1, U.rec("r1", 1, 100, 100))])
    r = sync.import_package(f, {}, project="P", **quiet)
    assert r["aids"][0] != wrong and not db.load(wrong)[1].surveys and visible(r["aids"][0])


def test_renamed_on_pc_still_matches(home):
    """PC 에서 도면 이름을 바꿨어도 같은 도면으로 알아봄 (고유값)"""
    f = U.make(home / "a.strsv", [dict(name="1F", suid="sh_a", image=U.png())])
    aid = sync.import_package(f, {}, project="P", **quiet)["aids"][0]
    db.rename(aid, "지상1층")
    assert sync.import_package(f, {}, project="P", **quiet)["aids"] == [aid]


def test_renamed_vector_sheet_still_matches(home):
    """고유값 없는 DXF 도면: 번호가 같고 크기도 같으면 이름을 바꿨어도 같은 도면"""
    s = dict(name="1F", bg=[0, 0, 4000, 0])
    aid = sync.import_package(U.make(home / "a.strsv", [s]), {}, project="P", **quiet)["aids"][0]
    db.rename(aid, "지상1층")
    f = U.make(home / "b.strsv", [dict(s, aid=aid)])
    assert sync.import_package(f, {}, project="P", **quiet)["aids"] == [aid]


def test_one_bad_sheet_does_not_stop_the_rest(home):
    import sqlite3
    f = U.make(home / "a.strsv", [dict(name="깨짐", suid="sh_x", image=U.png()), dict(name="2F", suid="sh_b", image=U.png())])
    con = sqlite3.connect(f)
    con.execute("UPDATE sheets SET extents='{' WHERE name='깨짐'")
    con.commit()
    con.close()
    r = sync.import_package(f, {}, project="P", **quiet)
    assert len(r["aids"]) == 1 and visible(r["aids"][0]) and r["failed"] and "깨짐" in r["failed"][0]


def test_not_a_survey_file(home):
    p = home / "x.strsv"
    p.write_bytes(b"not sqlite at all" * 100)
    with pytest.raises(ValueError):
        sync.import_package(str(p), {}, **quiet)


def test_roundtrip_keeps_image_and_records(home):
    f = U.make(home / "a.strsv", [dict(name="1F", suid="sh_a", image=U.png(), cat="구조평면도", lv="1F")], recs=[(1, U.rec("r1", 1, 1000, 1000))])
    aid = sync.import_package(f, {}, project="P", **quiet)["aids"][0]
    out = str(home / "out.strsv")
    sync.export_package(out, "P", {}, **quiet)
    db.delete(aid)
    r = sync.import_package(out, {}, project="P", **quiet)
    assert r["added"] == 1 and visible(r["aids"][0])
