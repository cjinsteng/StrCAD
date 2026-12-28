"""장 목록 · 보내기 · 되돌리기 · 검사"""
import os

import pytest

from safety_report import check
from safety_report.book import Book, BookError, Clash
from safety_report.hwpx_tpl import HP, Hwpx, own_text
from safety_report.parts import match

from .conftest import HIGH, WORKS, ch7, ch8, para, table, toc, write


@pytest.mark.parametrize("name, k", [("10. 제2편 7장. 보수,보강 방안(2026년 가나 용역) - 완.hwpx", "10"), ("부록 4.1. 현장조사 사진첩(가나).pdf", "부록 4"), ("부록 5-2-1. 콘크리트 압축강도(슈미트해머).pdf", "부록 5-2-1"),
                                     ("01-3. 진단 결과표.hwpx", "01-3"), ("외관조사.hwpx", None), ("요약문 최종.hwpx", "02-1"), ("부록 손상현황표.pdf", "부록 3-1"), ("2026년 회의록.hwpx", None)])
def test_match(name, k):
    assert match(name) == k


def edit(path):
    d = Hwpx(path)
    d.secs["Contents/section0.xml"].find(f"{HP}p/{HP}run/{HP}t").text = "고침"
    d.save(path)


def test_send(book, tmp_path):
    f = ch7(tmp_path / "a.hwpx")
    with pytest.raises(BookError, match="아직 파일이 없습니다"):
        book.open("10")
    book.put("10", f, "7장.hwpx")
    book.set_state("10", "완료")
    p = book.open("10")
    assert book.mine("10") == "same" and book.info("10")["state"] == "완료" and "2026년 가나주차장 정밀안전진단 용역" in os.path.basename(p)
    with pytest.raises(BookError, match="고친 것이 없습니다"):
        book.send("10")
    edit(p)
    assert book.mine("10") == "edit" and book.open("10") == p and book.mine("10") == "edit"             # 다시 열어도 고친 것이 남음
    other = Book(os.path.dirname(os.path.dirname(book.dir)), "c1", book.task, "", "박점검", work=str(tmp_path / "w2"))
    q = other.open("10")
    edit(q)
    other.send("10")
    with pytest.raises(Clash, match="박점검"):
        book.send("10")
    assert book.send("10", force=True) == 3 and book.mine("10") == "same" and book.info("10")["state"] == "작성 중"
    assert [x["who"] for x in book.info("10")["files"]] == ["김진단", "박점검", "김진단"]
    book.back("10", 1)
    with open(book.path("10"), "rb") as a, open(f, "rb") as b:
        assert a.read() == b.read()
    assert book.open("10") and book.mine("10") == "same"                                           # 새 판을 받음
    with pytest.raises(BookError):
        book.path("../x")
    with pytest.raises(BookError):
        Book("x", "../../etc", "", "", "")


def found(book, k):
    out, bad = check.look(book)
    assert not bad
    return out[k]


def put(book, **k):
    for n, f in k.items():
        n = n[1:].replace("_", "-")
        book.put(n, f, n + ".hwpx")


def test_pages(book, tmp_path):
    """7장이 두 쪽 길어지면 8장의 시작 쪽과 목차가 밀림 → 고치면 없어짐"""
    t = toc(tmp_path / "t.hwpx", "제 7 장  보수ㆍ보강 방안Ⅱ-133", "7.1 보수ㆍ보강 방안Ⅱ-135", "7.2 주요 유지관리 사항Ⅱ-137", "제 8 장  종합결론Ⅱ-139", "8.1 주요 결콰Ⅱ-141")
    put(book, _10=ch7(tmp_path / "a.hwpx"), _11=ch8(tmp_path / "b.hwpx"), _02_2=t)
    assert not found(book, "11") and [x["want"] for x in found(book, "02-2")] == ["8.1 주요 결과"]
    put(book, _10=ch7(tmp_path / "a.hwpx", more=2))
    x, = found(book, "11")
    assert x["fix"] == {"do": "start", "num": 141}
    assert [y["want"] for y in found(book, "02-2") if y["kind"] == "쪽"] == ["Ⅱ-139", "Ⅱ-141", "Ⅱ-143"]
    for k in ("11", "02-2"):
        check.apply(book.path(k), [y["fix"] for y in found(book, k)], tmp_path / "o.hwpx")
        book.put(k, tmp_path / "o.hwpx", "o.hwpx")
    assert not found(book, "11") and not found(book, "02-2")
    d = Hwpx(book.path("02-2"))
    assert own_text(d.secs["Contents/section0.xml"][-1]) == "8.1 주요 결과Ⅱ-143"


def test_moved(book, tmp_path):
    """표 제목 · 제목만 남음, 몇 줄만 넘어감, 표가 쪽을 넘침"""
    T = table([["가", "나"]], [9000, 9000])
    put(book, _06=write(tmp_path / "a.hwpx", para("3.1 개 요", 0), para("글", HIGH - 6000), para("&lt;표 3.1&gt; 손상", HIGH - 1500), para(inner=T, y=0, h=2600), para("3.2 결과", HIGH - 1500), para("글", 0), para("끝", HIGH - 9000, h=1000),
                        para("넘어온 줄", 0), para("새 쪽", 0, 1), para(inner=T, y=HIGH - 2000, h=9000)))
    L = found(book, "06")
    assert [(x["at"], x["want"][:12]) for x in L] == [("1쪽", "표 제목 앞에서 쪽 나"), ("2쪽", "제목 앞에서 쪽 나누기"), ("5쪽", "표를 두 쪽으로 나누거"), ("4쪽", "앞쪽의 글을 몇 줄 줄")], L
    check.apply(book.path("06"), [L[0]["fix"]], tmp_path / "o.hwpx")
    p = Hwpx(tmp_path / "o.hwpx").secs["Contents/section0.xml"][2]
    assert p.get("pageBreak") == "1" and p.find(f"{HP}linesegarray") is None


def test_values(book, tmp_path):
    """공사비 · 머리말 · 계산"""
    bad = [(*WORKS[0][:6], "90,000", *WORKS[0][7:]), *WORKS[1:]]
    put(book, _10=ch7(tmp_path / "a.hwpx", works=bad, total="123,456,789,000"), _11=ch8(tmp_path / "b.hwpx", cost="9,900만원", header="&lt;제Ⅱ편 결과&gt;"), _09=ch8(tmp_path / "c.hwpx", cost="미정"))
    L = found(book, "10")
    assert [(x["kind"], x["want"]) for x in L if x["kind"] == "계산"] == [("계산", "10,000원"), ("계산", "177,500원")]
    assert any(x["now"] == "전체 공사비 123,456,789,000원" for x in L) and any(x["now"] == "전체 공사비 99,000,000원" for x in found(book, "11"))
    assert any(x["at"] == "머리말" for x in found(book, "11"))
