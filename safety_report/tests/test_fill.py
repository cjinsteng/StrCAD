"""7장 틀 만들기 · 채우기"""
import pytest

from safety_report import ch7
from safety_report.hwpx_tpl import HP, Hwpx, TplError, _addr, cell_text, own_text

from .conftest import HIGH
from .conftest import ch7 as make

NAMES = {"용역명": "2026년 가나주차장 정밀안전진단 용역", "시설물": "가나주차장"}


@pytest.fixture()
def tpl(tmp_path):
    """→ (틀 경로, 자료)"""
    d = Hwpx(make(tmp_path / "a.hwpx"))
    D = ch7.read(d, NAMES)
    ch7.make_template(d, D)
    assert d.save(tmp_path / "t.hwpx") == ["#", "감시대상", "감시번호", "시설물", "용역명", "유지관리"]
    return tmp_path / "t.hwpx", D


def fit(d):
    """표마다: 칸이 빈틈없이 놓였고 쪽 안에 들어가는가"""
    for cap in (ch7.T1, ch7.T2):
        for x in d.parts(cap):
            cells = [_addr(tc) for tr in x.rows for tc in tr]
            n, m = int(x.tbl.get("rowCnt")), int(x.tbl.get("colCnt"))
            assert sorted((i, j) for r, c, rs, cs in cells for i in range(r, r + rs) for j in range(c, c + cs)) == [(i, j) for i in range(n) for j in range(m)]
            assert d._top(x.p) + int(x.tbl.find(f"{HP}sz").get("height")) <= HIGH


def test_read(tpl):
    D = tpl[1]
    assert [w["group"] for w in D["works"]] == ["지하\n1층", "지하\n1층", "지상층"] and D["net"] == ch7.net(D) == 97500 and D["total"] == 150000
    assert D["care"] == ["균열의 진전을 확인한다.", "누수를 확인한다."] and D["watch"] == ["지하1층 바닥", "지붕 방수층"]


def test_same(tpl, tmp_path):
    """같은 자료를 넣으면 같은 글"""
    d = Hwpx(tpl[0])
    assert ch7.fill(d, tpl[1]) == {ch7.T1: 1, ch7.T2: 1} and not d.save(tmp_path / "b.hwpx")
    a, b = Hwpx(tmp_path / "a.hwpx"), Hwpx(tmp_path / "b.hwpx")
    fit(b)
    text = lambda x: "".join(own_text(p) for s in x.secs.values() for p in s.iter(f"{HP}p")).replace(" ", "")  # noqa: E731
    assert text(a) == text(b)
    assert not list(b.secs["Contents/section0.xml"].iter(f"{HP}linesegarray"))
    assert b.files[0][0] == "mimetype" and b.files[0][2] == 0


def test_more(tpl, tmp_path):
    """줄이 많으면 (계속) 표로 나누고, 이름과 합계가 바뀜"""
    D = dict(tpl[1], 용역명="2027년 다라청사 정밀안전진단 용역", 시설물="다라청사", care=["하나", "둘", "셋"], watch=["기둥"], total=9e9)
    D["works"] = [dict(w, damage=f"{w['damage']} {i}", qty=1.5, amount=None) for i in range(30) for w in D["works"]]
    d = Hwpx(tpl[0])
    n = ch7.fill(d, D)
    d.save(tmp_path / "b.hwpx")
    d = Hwpx(tmp_path / "b.hwpx")
    fit(d)
    assert n[ch7.T1] > 2 and len(d.parts(ch7.T1)) == n[ch7.T1]
    assert [r[2] for r in d.rows(ch7.T1)] == [w["damage"] for w in D["works"]] == [r[1] for r in d.rows(ch7.T2)]
    caps = [own_text(x.cap) for x in d.parts(ch7.T2)]
    assert "(계속)" not in caps[0] and all(c.endswith("(계속)") for c in caps[1:])
    last = d.parts(ch7.T2)[-1]
    assert [cell_text(tr[1]) for tr in last.foot[:2]] == [f"{ch7.net(D):,.0f}", "9,000,000,000"] and all(len(x.foot) == 1 for x in d.parts(ch7.T2)[:-1])
    body = [own_text(p) for p in d.secs["Contents/section0.xml"]if p.tag == f"{HP}p"]
    assert body[-5:] == ["(1) 하나", "(2) 둘", "(3) 셋", "(4) 주요 감시대상 부재", " • 기둥"] and "다라청사의 보수 방안은 다음과 같다." in body
    assert "2027년 다라청사 정밀안전진단 용역" in [own_text(p) for p in d.secs["Contents/section0.xml"].iter(f"{HP}p")]
    back = ch7.read(d)
    assert len(back["works"]) == 90 and back["net"] == ch7.net(D)


def test_bad(tpl, tmp_path):
    (tmp_path / "x.hwpx").write_text("x")
    with pytest.raises(TplError):
        Hwpx(tmp_path / "x.hwpx")
    with pytest.raises(TplError, match="표 9.9"):
        Hwpx(tpl[0]).fill("<표 9.9>", [["1"]])
