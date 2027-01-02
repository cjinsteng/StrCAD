"""장 목록 바꾸기 · 수정 중 잠금 · 반영 제안 · 작업자와 알림"""
import json
import os
import re
import time

import pytest

from safety_report import plan, share
from safety_report.app import Session
from safety_report.book import Book, BookError
from safety_report.edit import Edit
from safety_report.hwpx_tpl import Hwpx
from safety_report.outline import text, tops

from .conftest import head, num, para, toc, write


def chap(path, n, title, start, *secs, body=(), cover=()):
    """작은 장: 표지 · 빈 쪽 · 본문"""
    secs = secs or ("개 요",)
    return write(path, para(inner=head("2026년 가나 용역", f"제{n}장  {title}") + num(start), y=0), *[para(s, 1000 + 100 * i) for i, s in enumerate(cover)], para(f"제 {n} 장  {title}", 2000), *[para(f"{n}.{i} {s}", 4000 + 2000 * i) for i, s in enumerate(secs, 1)],
                 para(cut=1, y=0), para(f"제 {n} 장  {title}", 0, 1), *[x for i, s in enumerate(secs, 1) for x in (para(f"{n}.{i} {s}", 3000 + 4000 * i), para(f"이 장의 {s} 내용을 여기에 길게 적는다.", 5000 + 4000 * i))], *[para(s, 40000 + 2000 * i) for i, s in enumerate(body)])


def user(tmp_path, n, name):
    return Book(str(tmp_path / "data"), "c1", "2026년 가나 용역", "가나", name, work=str(tmp_path / n), ident={"id": n, "name": name}, pc="pc-" + n)


TOC = ["제출문", "진단 결과표", "", "제 Ⅱ 편  결과", "제 1 장  시설물 개요\tⅡ-1", "1.1 개 요\tⅡ-3", "", "제 2 장  기초자료 조사\tⅡ-5", "2.1 개 요\tⅡ-7", "2.2 자료의 검토\tⅡ-7", "", "제 3 장  외관조사\tⅡ-9", "3.1 개 요\tⅡ-11", "", "■ 부록", "부록 1. 과업지시서", "부록 2. 사전조사자료", "부록 3. 손상표"]


@pytest.fixture()
def two(tmp_path):
    a, b = user(tmp_path, "u1", "김진단"), user(tmp_path, "u2", "박점검")
    L = ["제 1 장  시설물 개요", "제 2 장  기초자료 조사", "제 3 장  외관조사"]
    a.put("04", chap(tmp_path / "1", 1, "시설물 개요", 1, cover=L, body=["외관조사는 제3장과 3.1절을 본다.", "연면적은 12,345.67㎡이다."]), "1.hwpx")
    a.put("05", chap(tmp_path / "2", 2, "기초자료 조사", 5, "개 요", "자료의 검토", body=["연면적은 12,345.67㎡이며 준공 도면을 검토하였다.", "부록 3에 손상표를 실었다."]), "2.hwpx")
    a.put("06", chap(tmp_path / "3", 3, "외관조사", 9, body=["&lt;표 3.1&gt; 손상", "연면적 12,345.67㎡"]), "3.hwpx")
    a.put("02-2", toc(tmp_path / "t", *TOC), "목차.hwpx")
    for k in ("07", "08", "09", "10", "11"):                            # 장 셋만 있는 보고서로
        plan.drop(a, k)
    return a, b


def T(B, k):
    return [s for p in tops(Hwpx(B.path(k))) if (s := text(p)).strip()]


def names(B):
    return [f"{p.no} {p.name}" for p in B.parts.L if p.part == "Ⅱ"]


def test_list(two):
    a, _ = two
    was = {k: T(a, k) for k in ("04", "06", "02-2")}
    a.set_state("06", "완료")
    k, say = plan.add(a, "본보고서", "05", "추가 조사")
    assert names(a) == ["04 제2편 1장. 시설물 개요", "05 제2편 2장. 기초자료 조사", "06 제2편 3장. 추가 조사", "07 제2편 4장. 외관조사"] and "목차도" in say
    t = T(a, "02-2")
    i = t.index("제 3 장  추가 조사\tⅡ-9")
    assert t[i + 1:i + 4] == ["3.1 개 요\tⅡ-11", "제 4 장  외관조사\tⅡ-13", "4.1 개 요\tⅡ-15"], t
    assert T(a, k) == ["제 3 장  추가 조사", "3.1 개 요", "제 3 장  추가 조사", "3.1 개 요", "내용을 적어 주세요."]
    assert T(a, "06")[2:5] == ["제 4 장  외관조사", "4.1 개 요", "이 장의 개 요 내용을 여기에 길게 적는다."] and "<표 4.1> 손상" in T(a, "06") and a.info("06")["state"] == "완료"
    assert T(a, "04")[:4] == ["제 1 장  시설물 개요", "제 2 장  기초자료 조사", "제 3 장  추가 조사", "제 4 장  외관조사"]
    x, = a.asks("04")                                                 # 본문에서 그 장을 가리키던 글은 제안
    assert x["want"] == "외관조사는 제4장과 4.1절을 본다."
    plan.drop(a, k)
    assert {k: T(a, k) for k in was} == was and not a.asks("04")                  # 반영하기 전에 되돌리면 제안도 없어짐
    assert a.gone[-1][0] == k
    plan.restore(a, k)
    assert names(a)[2] == "06 제2편 3장. 추가 조사" and "제 4 장  외관조사\tⅡ-13" in T(a, "02-2")
    plan.rename(a, "06", "상세 외관조사")
    assert "제 4 장  상세 외관조사\tⅡ-13" in T(a, "02-2") and T(a, "06")[0] == "제 4 장  상세 외관조사" and "제 4 장  상세 외관조사" in T(a, "04")
    for bad in ("02-2", "04", "nope"):
        with pytest.raises(BookError):
            plan.drop(a, bad)
    with pytest.raises(BookError):
        plan.add(a, "본보고서", "05", "  ")


def test_appendix(two):
    a, _ = two
    was = T(a, "02-2")
    k, _ = plan.add(a, "부록", "부록 2-2", "열화상 자료")
    no = [p.no for p in a.parts.L if p.kind == "부록"]
    assert no[:7] == ["부록 0", "부록 1", "부록 2-1", "부록 2-2", "부록 3", "부록 4-1", "부록 4-2"] and no[-2:] == ["부록 10-1", "부록 10-2"]
    assert T(a, "02-2")[-3:] == ["부록 2. 사전조사자료", "부록 3. 열화상 자료", "부록 4. 손상표"]
    assert a.asks("05")[0]["want"] == "부록 4에 손상표를 실었다." and a.parts.match("부록 4-1. 손상.pdf") == "부록 3-1"
    plan.drop(a, k)
    assert T(a, "02-2") == was and [p.no for p in a.parts.L if p.kind == "부록"][-1] == "부록 9-2"
    k, _ = plan.add(a, "부록", "부록 5-3", "반발경도", group=True)
    assert a.parts.BY[k].no == "부록 5-4" and a.parts.BY["부록 5-4"].no == "부록 5-5" and a.parts.BY["부록 6"].no == "부록 6"
    k, _ = plan.add(a, "본보고서", "00-2", "인사말")
    assert a.parts.BY[k].no == "00-3" and T(a, "02-2")[1:3] == ["제출문", "인사말"]


def test_lock(two, tmp_path):
    """한 사람이 고치는 동안 다른 사람은 열기 · 넣기 · 고치기 · 번호 바꾸기를 못 함"""
    a, b = two
    A, B = Session(a, opener=print), Session(b, opener=print)
    A.desk("06")
    assert next(p for p in B.state()["parts"] if p["id"] == "06")["lock"]["who"] == "김진단"
    for fn in (lambda: B.desk("06"), lambda: B.do({"op": "open", "id": "06"}), lambda: b.put("06", a.path("06"), "x.hwpx"), lambda: B.do({"op": "add", "kind": "본보고서", "after": "05", "name": "새 장"}), lambda: B.do({"op": "instead", "id": "06"})):
        with pytest.raises(BookError, match="김진단 님이"):
            fn()
    assert len(b.parts.L) == 16 - 5 + 18                              # 실패하면 목록도 그대로
    A.leave("06")                                                      # 고친 것 없이 닫으면 풀림
    assert not b.lock("06") and B.desk("06")
    B.leave("06")
    D = A.desk("06")
    D.do({"op": "replace", "a": "손상", "b": "결함"})
    A.leave("06")                                                      # 보내지 않은 것이 있으면 계속 잡고 있음
    assert b.lock("06")["who"] == "김진단"
    with pytest.raises(BookError, match="보내지 않은"):
        A.do({"op": "free", "id": "06"})
    A.do({"op": "send", "id": "06"})
    assert not b.lock("06") and "<표 3.1> 결함" in T(b, "06")
    A.desk("06").do({"op": "replace", "a": "결함", "b": "하자"})
    p = os.path.join(a.dir, "06", "lock.json")                         # 오래 소식이 없으면 대신 수정
    with open(p, encoding="utf-8") as f:
        d = json.load(f)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(dict(d, beat=time.time() - 4000), f)
    B.do({"op": "instead", "id": "06"})
    B.desk("06")
    assert a.beat() == ["06"] and "박점검 님이 대신" in A.desks["06"].state()["err"]
    with pytest.raises(BookError, match="박점검"):
        A.desks["06"].do({"op": "replace", "a": "하자", "b": "흠"})
    with pytest.raises(BookError, match="박점검"):
        A.do({"op": "send", "id": "06"})
    assert share.news(a.folder, a.me)[0]["kind"] == "lock"
    for S in (A, B):
        for k in list(S.desks):
            S.leave(k)


def test_mutex(tmp_path):
    """한꺼번에 눌러도 한 사람만 잡음"""
    import threading
    L = [user(tmp_path, f"u{i}", f"사람{i}") for i in range(6)]
    got = []

    def go(b):
        try:
            b.hold("06")
            got.append(b.who)
        except BookError:
            pass
    th = [threading.Thread(target=go, args=(b,)) for b in L]
    [t.start() for t in th]
    [t.join() for t in th]
    assert len(got) == 1 and not [f for f in os.listdir(tmp_path / "data/report/c1/06") if f != "lock.json"]
    p = str(tmp_path / "data" / "x.json")                              # 꺼진 PC 가 남긴 것은 기다렸다 치움
    open(p + ".busy", "w").close()
    with share.mutex(p, wait=.2):
        pass


def sent(S, k, *ops):
    D = S.desk(k)
    for q in ops:
        D.do(q)
    r = S.do({"op": "send", "id": k})
    S.leave(k)
    return r


def test_spread(two):
    """바뀐 값을 다른 장에서 찾아 제안 → 반영"""
    a, _ = two
    S = Session(a, opener=print)
    r = sent(S, "05", {"op": "replace", "a": "12,345.67", "b": "12,999.10"})
    assert [x[0] for x in r["asks"]] == ["04", "06"]
    x, = a.asks("04")
    assert x["want"] == "연면적은 12,999.10㎡이다." and x["who"] == "김진단"
    S.do({"op": "take", "id": "04", "ids": [x["id"]]})
    assert "연면적은 12,999.10㎡이다." in T(a, "04") and not a.asks("04") and not a.lock("04") and a.info("04")["files"][-1]["why"].startswith("다른 장에 맞춰")
    S.do({"op": "skip", "id": "06", "ids": [a.asks("06")[0]["id"]]})
    assert not a.asks("06") and "연면적 12,345.67㎡" in T(a, "06")
    r = sent(S, "05", {"op": "replace", "a": "12,999.10", "b": "13,000.55"})          # 되돌리면 제안도 사라짐
    assert a.asks("04") and sent(S, "05", {"op": "replace", "a": "13,000.55", "b": "12,999.10"}) and not a.asks("04")
    r = sent(S, "05", {"op": "replace", "a": "검토하였다", "b": "살펴보았다"})             # 다른 장에 없는 말은 조용히
    assert r["asks"] == []


def test_both_ways(two):
    """목차에 넣은 절 · 장 → 본문,  본문에 넣은 절 → 목차"""
    a, _ = two
    S = Session(a, opener=print)
    D = S.desk("02-2")
    b = next(b for b in D.E.blocks if D.E.text(b).startswith("2.1"))
    r = sent(S, "02-2", {"op": "add", "v": "body", "b": b.id, "text": "2.2 청취조사\tⅡ-7"})
    assert [x[0] for x in r["asks"]] == ["05"] and a.asks("05")[0]["fix"] == {"do": "sec", "ch": 2, "title": "청취조사", "after": "개 요"}
    sent(S, "05", {"op": "replace", "a": "준공 도면", "b": "설계 도면"})                    # 본문을 먼저 보내도 목차에 적은 것이 지워지지 않음
    assert "2.2 청취조사\tⅡ-7" in T(a, "02-2")
    S.do({"op": "take", "id": "05", "ids": [a.asks("05")[0]["id"]]})
    assert [s for s in T(a, "05") if re.match(r"2\.\d ", s)] == ["2.1 개 요", "2.2 청취조사", "2.3 자료의 검토"] * 2
    assert [s.split("\t")[0] for s in T(a, "02-2") if re.match(r"2\.\d ", s)] == ["2.1 개 요", "2.2 청취조사", "2.3 자료의 검토"]
    D = S.desk("02-2")                                                 # 새 장
    b = next(b for b in D.E.blocks if D.E.text(b).startswith("2.3"))
    r = sent(S, "02-2", {"op": "add", "v": "body", "b": b.id, "text": "제 3 장  내진조사\tⅡ-9"})
    x, = a.asks("02-2")
    assert x["fix"]["do"] == "part" and r["asks"]
    S.do({"op": "take", "id": "02-2", "ids": [x["id"]]})
    assert names(a)[2:] == ["06 제2편 3장. 내진조사", "07 제2편 4장. 외관조사"]
    t = [s.split("\t")[0] for s in T(a, "02-2")]
    assert t[t.index("제 3 장  내진조사"):][:4] == ["제 3 장  내진조사", "3.1 개 요", "제 4 장  외관조사", "4.1 개 요"] and not a.asks("02-2")


def test_toc_held(two):
    """다른 사람이 목차를 수정 중이면 목차를 바꾸지 않고 반영할 것으로 남김"""
    a, b = two
    A, B = Session(a, opener=print), Session(b, opener=print)
    D = B.desk("02-2")
    E = A.desk("05")
    r = sent(A, "05", {"op": "add", "v": "h1", "b": next(x.id for x in reversed(E.E.blocks) if E.E.text(x).startswith("2.2")), "end": True, "text": "결과"})
    assert "박점검" in r["toc"] and not any("2.3" in s for s in T(a, "02-2"))
    x, = D.state()["asks"]
    D.do({"op": "take", "ids": [x["id"]]})
    assert any(D.E.text(b).startswith("2.3 결과") for b in D.E.blocks) and not a.asks("02-2")
    B.leave("02-2")


def one(tmp_path):
    """장이 셋인 한 파일 (제1편)"""
    def c(n, t):
        return [para(f"제 {n} 장  {t}", 0, 1), para(f"{n}.1 개 요", 2000), para(cut=1, y=0), para(f"제 {n} 장  {t}", 0, 1), para(f"{n}.1 개 요", 2000), para(f"{t}에 대한 설명을 여기에 적는다.", 4000), para(f"{n}.2 방법", 6000)]
    return write(tmp_path / "one.hwpx", para("제 Ⅰ 편", 0), *[para(f"제 {i} 장  {t}", 1000 * i) for i, t in enumerate("가나다", 1)], *[p for i, t in enumerate(("가", "나", "다"), 1) for p in c(i, t)])


def test_one_file(tmp_path):
    E = Edit(one(tmp_path))
    was = [E.text(b) for b in E.blocks]
    i = next(b.id for b in E.blocks if E.text(b) == "2.2 방법")
    E.do({"op": "chap", "v": "add", "b": i, "text": "새것"})
    t = [E.text(b) for b in E.blocks]
    assert t[1:5] == ["제 1 장  가", "제 2 장  나", "제 3 장  새것", "제 4 장  다"] and {n: (c.title, len(c.body), c.tidy()) for n, c in E.heads().items()} == {1: ("가", 2, True), 2: ("나", 2, True), 3: ("새것", 1, True), 4: ("다", 2, True)}
    E.do({"op": "chap", "v": "del", "b": next(b.id for b in reversed(E.blocks) if E.text(b) == "제 3 장  새것")})
    assert [E.text(b) for b in E.blocks] == was
    E.step(True)
    assert [E.text(b) for b in E.blocks] == t


def test_people(two):
    a, b = two
    a.join()
    a.invite("", "박점검")                                              # 번호를 몰라도 이름으로
    a.invite("u3", "이보강")
    assert [(x["name"], x["state"]) for x in b.people()] == [("김진단", "in"), ("박점검", "asked"), ("이보강", "asked")]
    n, = share.news(b.folder, b.me)
    assert n["kind"] == "ask" and n["who"] == "김진단" and n["building"] == "가나"
    b.join()
    assert [(x["id"], x["state"]) for x in b.people() if x["name"] == "박점검"] == [("u2", "in")] and not share.news(b.folder, b.me)
    with pytest.raises(BookError, match="이미"):
        a.invite("u2", "박점검")
    a.uninvite("u3")
    a.talk("06", "u2", "3.1절을 확인해 주세요")
    x, = next(p for p in b.view() if p["id"] == "06")["talk"]
    assert x["text"] == "3.1절을 확인해 주세요" and share.news(b.folder, b.me)[0]["part"] == "제2편 3장. 외관조사"
    a.done(x["id"])                                                    # 받는 사람만 확인할 수 있음
    assert not b.talks()[0]["done"]
    b.done(x["id"])
    assert b.talks()[0]["done"] and not share.news(b.folder, b.me)
    with pytest.raises(BookError):
        a.talk("06", "u9", "없는 사람")
    b.leave()
    assert [x["name"] for x in a.people()] == ["김진단"]


def test_changed(two, tmp_path):
    """고쳐 보내면 참여한 다른 사람에게만 알림.  같은 장은 마지막 것 하나만"""
    a, b = two
    c = user(tmp_path, "u3", "이보강")
    a.join()
    b.join()
    a.invite("u3", "이보강")
    share.seen(c.folder, c.me, share.news(c.folder, c.me)[0]["id"])
    S, N = Session(a, opener=print), Session(b, opener=print)
    sent(S, "05", {"op": "replace", "a": "검토하였다", "b": "살펴보았다"})
    sent(S, "05", {"op": "replace", "a": "살펴보았다", "b": "확인하였다"})
    x, = [x for x in N.news() if x["kind"] == "edit"]
    assert x["part"] == "제2편 2장. 기초자료 조사" and x["who"] == "김진단" and x["text"].startswith("1군데를 고쳤습니다: 연면적은") and x["id"] in share.SHOWN
    assert not S.news() and not share.news(c.folder, c.me)                  # 나와, 아직 참여하지 않은 사람은 아님
    assert not N.do({"op": "seen", "ids": [x["id"]]})["news"]
    S.tell("", "표지", "put")
    S.tell("", "제출문", "put")
    assert [x["text"] for x in N.news()] == ["표지, 제출문"]
    a.talk("06", "u2", "확인 바람")
    N.do({"op": "seen", "ids": [x["id"] for x in N.news() if x["kind"] == "talk"]})
    assert a.talks()[0]["done"]


def test_view(two):
    """보기만: 잠그지도, 보낸 파일을 건드리지도 않음"""
    a, b = two
    S = Session(a, opener=print)
    b.hold("06")
    was = open(a.path("06"), "rb").read()
    k, e, note = S.view("06")
    assert e.view(0)["html"] and "박점검 님이 수정 중입니다" in note and S.view("06")[1] is e and a.lock("06")["who"] == "박점검" and open(a.path("06"), "rb").read() == was
    S.desk("05").do({"op": "replace", "a": "검토하였다", "b": "살펴보았다"})
    _, e, note = S.view("05")                                            # 이 PC 에서 고치는 중인 것까지
    assert "살펴보았다" in str(e.view(0)["html"]) and "이 PC" in note
    S.leave("05")
    with pytest.raises(BookError):
        S.view("없음")
