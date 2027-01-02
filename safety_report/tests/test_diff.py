"""보낸 기록의 [비교]: 예전 파일과 지금 파일의 다른 곳"""
import shutil

import pytest

from safety_report import diff
from safety_report.app import Session
from safety_report.book import BookError
from safety_report.edit import Edit
from safety_report.hwpx_tpl import HP

from .conftest import ch7


@pytest.fixture()
def two(tmp_path):
    """go(고치기) → (예전 Edit, 고쳐 저장하고 다시 연 Edit)"""
    a = ch7(tmp_path / "a.hwpx")

    def go(fn):
        b = tmp_path / "b.hwpx"
        shutil.copyfile(a, b)
        E = Edit(str(b))
        fn(E)
        E.save()
        return Edit(a), Edit(str(b))
    return go


def bid(E, s):
    return [b.id for b in E.blocks if s in E.text(b)][-1]


def kinds(r):
    return [(e["what"], e["why"]) for e in r["edits"]]


def test_same(two):
    assert diff.show(*two(lambda E: None))["edits"] == []


def test_each(two):
    def fn(E):
        i = bid(E, "누수를 확인")
        E.do({"op": "style", "ps": [f"{i}/0"], "set": {"b": 1}})
        j = bid(E, "균열의 진전")
        E.do({"op": "text", "p": f"{j}/0", "paras": [[[E.text(E.blocks[E.at(j)]) + " 더 본다", "0"]]]})
        E.do({"op": "add", "b": i, "v": "body", "text": "전혀 새로운 내용"})
    a, b = two(fn)
    r = diff.show(a, b)
    k = [x[0] for x in kinds(r)]
    assert sorted(k) == ["글 고침", "들어감", "모양 바뀜"], kinds(r)
    for e in r["edits"]:
        (x, y), = e["go"]
        assert any(x in L for L in r["a"]["pages"]) and any(y in L for L in r["b"]["pages"])
    e = r["edits"][k.index("들어감")]
    assert e["new"][0] in r["b"]["html"] and "전혀 새로운 내용" in r["b"]["html"][e["new"][0]] and e["new"][0] not in r["a"]["html"]
    back = diff.show(b, a)                                             # 거꾸로 보면 빠진 것
    assert "빠짐" in [x[0] for x in kinds(back)]


def test_table(two):
    def fn(E):
        b = next(b for b in E.blocks if "천장 누수" in "".join(b.el.itertext()))
        n = next(i for i, p in enumerate(b.el.iter(f"{HP}p")) if "천장 누수" in "".join(p.itertext()) and i)
        E.do({"op": "table", "p": f"{b.id}/{n}", "v": "down"})
    assert kinds(diff.show(*two(fn))) == [("표 고침", "줄이나 칸의 수가 달라졌습니다")]


def test_drop_section(two):
    """절을 지우면 빠진 것은 한 묶음, 번호가 당겨진 제목은 고친 것"""
    r = diff.show(*two(lambda E: E.run(lambda: E.drop(set(E.section(bid(E, "7.1 보수")))))))
    assert "빠짐" in [e["what"] for e in r["edits"]] and any(e["what"] == "글 고침" and "7.1 주요" in e["why"] for e in r["edits"]), kinds(r)


def test_book(book, tmp_path, two):
    """판마다, 그리고 보내지 않은 것까지"""
    book.put("10", ch7(tmp_path / "c.hwpx"), "7장.hwpx")
    S = Session(book)
    try:
        r = S.diff("10", 1)
        assert r["last"] and not r["edits"]
        E = S.desk("10").E
        E.do({"op": "add", "b": bid(E, "균열의 진전"), "v": "body", "text": "아직 안 보낸 글"})
        r = S.diff("10", 1)
        assert r["last"] and kinds(r) == [("들어감", "아직 안 보낸 글")]
        with pytest.raises(BookError):
            S.diff("10", 9)
        with pytest.raises(BookError):
            S.diff("../x", 1)
    finally:
        S.stop()
