"""새로 넣거나 처음 여는 장을 이미 고친 장들과 견줌"""
from safety_report import meet
from safety_report.app import Session
from safety_report.hwpx_tpl import Hwpx

from .test_team import T, chap, sent, two, user                      # noqa: F401

INFO = ["위 치 : 경기도 가나시 다라구 마바동 12-3", "연 면 적 : 12,345㎡", "준공일자 : 1995년 12월 22일(약 31년 경과)", "규 모 : 지하2층, 지상1층"]
OTHER = ["위 치 : 서울특별시 사아구 자차로 77", "연면적(㎡) : 9,876.5㎡", "준공년도 : 2001. 3. 5.", "규 모 : 지하1층, 지상5층", "대상은 서울특별시 사아구 자차로 77에 있으며 연면적 9,876.5㎡이다."]


def test_first(two, tmp_path):                                         # noqa: F811
    """넣을 때 알림 → 반영 · 안 함"""
    a, b = two
    S = Session(a, opener=print)
    a.put("04", chap(tmp_path / "i", 1, "시설물 개요", 1, body=INFO), "1.hwpx")
    assert sent(S, "04", {"op": "replace", "a": "12,345㎡", "b": "12,999㎡"}) and meet.edited(a, "04") and not meet.edited(a, "05")
    a.put("06", chap(tmp_path / "o", 3, "외관조사", 9, body=OTHER), "3.hwpx")                # 다른 용역에서 가져온 파일
    assert S.meet(["06"]) == ["06"] and S.meet(["06"]) == []                               # 두 번 묻지 않음
    L = a.asks("06")
    assert [x["now"] for x in L] == ["위치: 서울특별시 사아구 자차로 77", "연면적: 9,876.5㎡", "층수: 지하1층, 지상5층", "준공일: 2001. 3. 5."]
    assert all(x["src"] == "04" and x["why"].startswith("이미 고친 제2편 1장. 시설물 개요에는") for x in L) and L[1]["want"] == "연면적: 12,999㎡"
    S.do({"op": "skip", "id": "06", "ids": [L[2]["id"]]})
    S.do({"op": "take", "id": "06", "ids": [x["id"] for x in (L[0], L[1], L[3])]})
    t = T(a, "06")
    assert t[-5:] == ["위 치 : 경기도 가나시 다라구 마바동 12-3", "연면적(㎡) : 12,999㎡", "준공년도 : 1995년 12월 22일", "규 모 : 지하1층, 지상5층", "대상은 경기도 가나시 다라구 마바동 12-3에 있으며 연면적 12,999㎡이다."]
    assert not a.asks("06") and not S.meet(["06"])


def test_open(two, tmp_path):                                          # noqa: F811
    """나중에 넣은 파일에도 그 전에 고친 말을 알림.  처음 여는 창에서, 고치기 시작한 장은 다시 묻지 않음"""
    a, _ = two
    S = Session(a, opener=print)
    sent(S, "05", {"op": "replace", "a": "12,345.67", "b": "12,999.10"}, {"op": "replace", "a": "검토하였다", "b": "살펴보았다"})
    a.put("06", chap(tmp_path / "n", 3, "외관조사", 9, body=["연면적 12,345.67㎡로 준공 도면을 검토하였다."]), "3.hwpx")
    L = S.desk("06").state()["asks"]
    assert [x["want"] for x in L] == ["연면적 12,999.10㎡로 준공 도면을 검토하였다.", "연면적 12,345.67㎡로 준공 도면을 살펴보았다."] and "이미 고쳤습니다" in L[-1]["why"]
    S.skip("06", [x["id"] for x in L])
    S.leave("06")
    S.desk("06")
    assert not a.asks("06")
    S.leave("06")
    sent(S, "04", {"op": "replace", "a": "외관조사는", "b": "현장조사는"})                       # 다른 장을 더 고치면 다시 견주되 [안 함] 한 것은 빼고
    assert not S.meet(["06"]) and a.met("06")["sig"]["04"] == 2
    a.set_state("06", "완료")
    assert not S.meet(["06", "없는장"])


def test_quiet(tmp_path, two):                                         # noqa: F811
    """함께 넣은 두 장이 서로 다르거나 반올림만 다르면 조용히.  용역명은 이 용역의 것과 견줌"""
    c = user(tmp_path / "q", "u3", "이")
    c.put("04", chap(tmp_path / "x", 1, "가", 1, body=["연면적 : 100.4㎡", "규모 : 지하1층, 지상2층"]), "1.hwpx")
    c.put("05", chap(tmp_path / "y", 2, "나", 5, body=["연면적 : 100㎡", "규모 : 지하1층, 지상3층"]), "2.hwpx")
    assert meet.meet(c, ["04", "05"]) == []
    c.put("06", chap(tmp_path / "z", 3, "다", 9, body=["규모 : 지하1층, 지상4층", "2024년 옛날 용역"]), "3.hwpx")
    c.put("07", chap(tmp_path / "w", 4, "라", 13, body=["규모 : 지하1층, 지상3층"]), "4.hwpx")
    assert meet.meet(c, ["06"]) == ["06"]
    assert [x["want"] for x in c.asks("06")] == ["용역명: 2026년 가나 용역", "층수: 지하1층, 지상3층"]
    assert ("용역명", "2026년 가나 용역") in [x[:2] for x in meet.facts(Hwpx(c.path("04")).secs.values())]      # 머리말
