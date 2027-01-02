"""장 편집: 글 · 표 · 제목 번호 · 저장 · 목차 · AI 제안"""
import re
import time

import pytest

from inspection_report.draft import DraftError
from inspection_report.tests.fake_ai import text as said
from inspection_report.tests.fake_ai import tool
from safety_report import toc as TOC
from safety_report.app import Session
from safety_report.edit import Edit, EditError
from safety_report.hwpx_tpl import HP, Hwpx, _addr, _int, own_text
from safety_report.paper import text
from safety_report.tests.test_book import edit as outside

from .conftest import ch7, ch8, para, seen, table, tag, toc, write


@pytest.fixture()
def E(tmp_path):
    return Edit(ch7(tmp_path / "a.hwpx"))


def bid(E, s, last=True):
    return [b.id for b in E.blocks if s in E.text(b)][-1 if last else 0]


def all_text(E):
    return [text(b.el) for b in E.blocks]


def names(E):
    c = E.heads()[7]
    return [f"{x[2]} {x[3]}" for x in c.body], [f"7.{m} {t}" for _, m, t in c.cover]


def cell(E, s):
    """글 s 가 든 칸의 문단 번호"""
    for b in E.blocks:
        for i, p in enumerate(b.el.iter(f"{HP}p")):
            if text(p) == s and next(p.iterancestors(f"{HP}tc"), None) is not None:
                return f"{b.id}/{i}"
    raise AssertionError(s)


def grid(E, p):
    """표가 빈틈없이 맞물리는지 보고 → (줄, 칸)"""
    tb = next(E.p(p, False).iterancestors(f"{HP}tbl"))
    R, C = _int(tb, "rowCnt"), _int(tb, "colCnt")
    seen = sorted((i, j) for tc in tb.iterfind(f"{HP}tr/{HP}tc") for r, c, rs, cs in [_addr(tc)] for i in range(r, r + rs) for j in range(c, c + cs))
    assert seen == [(i, j) for i in range(R) for j in range(C)]
    return R, C


def test_text(E, tmp_path):
    was, b = all_text(E), bid(E, "보수 방안은 다음과")
    r = E.do({"op": "text", "p": f"{b}/0", "paras": [[["첫 문단", "0"]], [["둘째", "0"]]]})
    assert E.do({"op": "join", "p": r["focus"]})["pos"] == 4 and "첫 문단둘째" in all_text(E)
    E.do({"op": "style", "ps": [f"{b}/0"], "a": 0, "b": 2, "set": {"b": "t"}})
    E.save()
    assert all_text(Edit(E.path)) == all_text(E)                       # 저장한 것을 다시 읽으면 같음
    while E.view()["undo"]:
        E.step(True)
    assert all_text(E) == was
    assert E.do({"op": "join", "p": cell(E, "바닥 균열")}) is None        # 칸의 첫 문단은 앞에 붙일 것이 없음
    assert all_text(E) == was


def test_untouched(E, tmp_path):
    """고치지 않은 문단은 한글이 다시 놓을 줄 배치만 빼고 바이트까지 그대로"""
    a = Hwpx(E.path).secs["Contents/section0.xml"]
    E.do({"op": "replace", "a": "누수를 확인한다", "b": "누수를 본다"})
    E.save()
    b = Hwpx(E.path).secs["Contents/section0.xml"]
    from lxml import etree
    for x in list(a.iter(f"{HP}linesegarray")):
        x.getparent().remove(x)
    same = [etree.tostring(x) == etree.tostring(y) for x, y in zip(a, b)]
    assert len(a) == len(b) and same[:12] == [True] * 12 and not all(same)


def test_heads(E):
    E.do({"op": "add", "b": bid(E, "보수 방안은 다음과"), "v": "h1", "text": "긴급 조치", "end": True})
    want = ["7.1 보수ㆍ보강 방안", "7.2 긴급 조치", "7.3 주요 유지관리 사항"]
    assert names(E) == (want, want)
    E.do({"op": "move", "b": bid(E, "7.3 주요"), "v": -1})
    assert names(E)[0] == names(E)[1] == ["7.1 보수ㆍ보강 방안", "7.2 주요 유지관리 사항", "7.3 긴급 조치"]
    E.do({"op": "del", "v": "section", "b": bid(E, "7.1 보수")})
    assert names(E)[0] == names(E)[1] == ["7.1 주요 유지관리 사항", "7.2 긴급 조치"]
    for _ in range(3):
        E.step(True)
    assert names(E)[0] == names(E)[1] == ["7.1 보수ㆍ보강 방안", "7.2 주요 유지관리 사항"]


def test_table(E):
    p = cell(E, "천장 누수")
    n = grid(E, p)
    for v, d in (("down", (1, 0)), ("up", (1, 0)), ("right", (0, 1)), ("left", (0, 1))):
        E.do({"op": "table", "p": cell(E, "천장 누수"), "v": v})
        n = n[0] + d[0], n[1] + d[1]
        assert grid(E, cell(E, "천장 누수")) == n
    E.do({"op": "table", "p": cell(E, "천장 누수"), "v": "rd"})
    assert "천장 누수" not in str(all_text(E)[10]) and grid(E, cell(E, "바닥 균열"))[0] == n[0] - 1
    E.do({"op": "table", "p": cell(E, "바닥 균열"), "v": "mr", "to": cell(E, "충전공법")})
    grid(E, p)
    E.do({"op": "table", "p": next(f"{b.id}/{i}" for b in E.blocks for i, q in enumerate(b.el.iter(f"{HP}p")) if "바닥 균열" in text(q) and i), "v": "sp"})
    grid(E, p)


def test_toc(tmp_path):
    a, b = ch7(tmp_path / "a.hwpx"), ch8(tmp_path / "b.hwpx")
    t = toc(tmp_path / "t.hwpx", "제 7 장  보수ㆍ보강 방안Ⅱ-133", "7.1 보수ㆍ보강 방안Ⅱ-135", "7.2 주요 유지관리 사항Ⅱ-137", "제 8 장  종합결론Ⅱ-139", "8.1 주요 결과Ⅱ-141")
    d = Hwpx(t)
    assert TOC.fix(d, TOC.lines({"10": a, "11": b})) == []                  # 맞으면 손대지 않음
    E = Edit(a)
    E.do({"op": "del", "v": "section", "b": bid(E, "7.1 보수")})
    E.save()
    assert TOC.fix(d, TOC.lines({"10": a}))
    L = [own_text(p) for p in TOC.tops(d)]
    assert [x.split("Ⅱ")[0] for x in L] == ["목 차", "제 7 장  보수ㆍ보강 방안", "7.1 주요 유지관리 사항", "제 8 장  종합결론", "8.1 주요 결과"], L


def test_two_places(book, tmp_path):
    """한글과 이 창에서 같이 고치면 어느 것을 쓸지 물음"""
    book.put("10", ch7(tmp_path / "a.hwpx"), "7장.hwpx")
    S = Session(book)
    D = S.desk("10")
    outside(D.E.path)
    D.fresh()
    assert D.state(0)["gen"] and "고침" in str(all_text(D.E))                # 여기서 고친 것이 없으면 새로 읽음
    D.do({"op": "replace", "a": "누수", "b": "물샘"})
    outside(D.E.path)
    D.fresh()
    assert D.state(0)["clash"]
    with pytest.raises(EditError):
        D.save()
    D.do({"op": "mine"})
    assert not D.state(0)["clash"] and "물샘" in str(all_text(Edit(D.E.path)))
    for q in ({"op": "whole"}, {"op": "_titles"}, {"op": "add", "b": 1, "v": "pic", "file": "/etc/passwd"}):
        with pytest.raises(EditError):
            D.do(q)
    S.stop()


def ask(D, f, edits):
    """AI 가 edits(받은 글) 를 제안 → 모두 적용 → 카드"""
    f.answers += [lambda q: [tool("propose_edits", edits=[{"kind": "", "target": "", "text": "", "value": "", "rows": [], "why": ""} | e for e in edits(q)])], [said("끝")]]
    D.ai.call("ask", {"text": "해줘", "id": "", "pic": ""})
    end = time.time() + 10
    while D.ai.view()["busy"] and time.time() < end:
        time.sleep(.02)
    m = D.ai.view()["msgs"][-1]
    assert m["edits"], (m, f.asked[-1][1]["messages"][-1])
    was, css, n = D.E.view(0), D.E.head, len(D.E.past)
    see = D.ai.call("show", {"n": m["edits"][0]["n"]})["show"]         # 적용하기 전에 보기: 지금 것은 그대로, '바뀐 뒤'는 진짜 적용한 것과 같음
    assert D.E.view(0) == was and D.E.head is css and len(D.E.past) == n and not any(e["state"] for e in D.ai.view()["msgs"][-1]["edits"])
    assert [e["n"] for e in see["edits"]] == [e["n"] for e in m["edits"]] and all(e["go"] and not e["bad"] and not e["late"] for e in see["edits"]), [(e["what"], e["go"], e["bad"], e["late"]) for e in see["edits"]]
    assert all(see["a"][k] == was[k] for k in see["a"])
    for e in m["edits"]:
        D.ai.call("apply", {"n": e["n"]})
    now = D.E.view(0)
    assert all(see["b"][k] == now[k] for k in see["b"])
    return D.ai.view()["msgs"][-1]["edits"]


@pytest.fixture()
def D(book, tmp_path):
    book.put("10", ch7(tmp_path / "a.hwpx"), "7장.hwpx")
    S = Session(book)
    yield S.desk("10")
    S.stop()


def at(q, w):
    """표의 칸 w 의 번호"""
    return re.findall(r"\[(T\d+)\](?: \([^)]*합침\))? " + re.escape(w), seen(q))[-1]


KINDS = {
    "replace": (lambda q: [{"kind": "replace", "target": tag(q, "균열의 진전"), "text": "(1) 균열을 본다."}], lambda s: "(1) 균열을 본다." in s),
    "add_after": (lambda q: [{"kind": "add_after", "target": tag(q, "균열의 진전"), "text": "더한 글"}, {"kind": "add_after", "target": tag(q, "균열의 진전"), "text": "또 더한 글"}], lambda s: s.index("더한 글") + 1 == s.index("또 더한 글")),
    "h1": (lambda q: [{"kind": "add_after", "target": tag(q, "지붕 방수층"), "text": "긴급 조치", "value": "h1"}], lambda s: s.count("7.3 긴급 조치") == 2),
    "delete": (lambda q: [{"kind": "delete", "target": tag(q, "균열의 진전")}], lambda s: "균열의 진전" not in str(s)),
    "delete_section": (lambda q: [{"kind": "delete_section", "target": tag(q, "7.1 보수")}], lambda s: s.count("7.1 주요 유지관리 사항") == 2 and "표 7.1" not in str(s)),
    "add_table": (lambda q: [{"kind": "add_table", "target": tag(q, "균열의 진전"), "rows": [["가", "나"], ["다", "라"]]}], lambda s: True),
    "move": (lambda q: [{"kind": "move", "target": tag(q, "7.2 주요"), "value": tag(q, "제 7 장")}], lambda s: s.count("7.1 주요 유지관리 사항") == 2),
    "page_break": (lambda q: [{"kind": "page_break", "target": tag(q, "누수를 확인")}], lambda s: True),
    "style": (lambda q: [{"kind": "style", "target": tag(q, "누수를 확인"), "value": "굵게, 11pt, 가운데, 줄간격 180"}], lambda s: True),
}


@pytest.mark.parametrize("k", KINDS)
def test_ai(D, fake, k):
    f, (edits, good) = fake(D, []), KINDS[k]
    was = all_text(D.E)
    L = ask(D, f, edits)
    assert all(e["state"] == "done" for e in L), L
    s = [x.strip() for x in all_text(D.E)]
    assert good(s), s
    while D.E.view()["undo"]:
        D.do({"op": "undo"})
    assert all_text(D.E) == was


def test_ai_table(D, fake):
    f = fake(D, [])

    def full():
        return "\n".join(text(p) for b in D.E.blocks for p in b.el.iter(f"{HP}p"))
    e, = ask(D, f, lambda q: [{"kind": "row_add", "target": at(q, "천장 누수"), "rows": [["새 손상", "새 공법", "1.00", "m", "1순위", "바로"]]}])
    assert e["state"] == "done" and grid(D.E, cell(D.E, "새 손상"))== (8, 9)
    L = ask(D, f, lambda q: [{"kind": "set_table", "target": re.findall(r"\[(B\d+)\]", seen(q))[-1], "rows": [[at(q, "천장 누수"), "천장의 누수"]]}, {"kind": "cell", "target": at(q, "바닥 균열"), "value": "바탕 #FFF4CC"}])
    assert [x["state"] for x in L] == ["done", "done"] and "천장의 누수" in full()
    e, = ask(D, f, lambda q: [{"kind": "row_delete", "target": at(q, "새 손상")}])
    assert e["state"] == "done" and "새 손상" not in full()
    e, = ask(D, f, lambda q: [{"kind": "col_add", "target": at(q, "바닥 균열"), "rows": [["비고", "가"]]}])
    assert e["state"] == "done" and "비고" in full()
    grid(D.E, cell(D.E, "비고"))


def test_ai_late(D, fake):
    """제안한 뒤에 그 글을 고쳤으면 그대로 넣지 않고 물음"""
    f = fake(D, [])
    f.answers = [lambda q: [tool("propose_edits", edits=[{"kind": "replace", "target": tag(q, "균열의 진전"), "text": "(1) 완전히 다른 글", "value": "", "rows": [], "why": ""}])], [said("끝")]]
    D.ai.call("ask", {"text": "해줘", "id": "", "pic": ""})
    while D.ai.view()["busy"]:
        time.sleep(.02)
    b = bid(D.E, "균열의 진전")
    D.do({"op": "text", "p": f"{b}/0", "paras": [[["(1) 사람이 새로 쓴 글", "0"]]]})
    D.ai.call("apply", {"n": 0})
    e = D.ai.view()["msgs"][-1]["edits"][0]
    assert e["late"] and not e["state"] and "사람이 새로 쓴 글" in str(all_text(D.E))
    see = D.ai.call("show", {"n": "all:1"})["show"]
    assert see["edits"][0]["late"] and "완전히 다른 글" in str(see["b"]["html"]) and "사람이 새로 쓴 글" in str(all_text(D.E))
    D.ai.call("apply", {"n": 0, "force": 1})
    assert "완전히 다른 글" in str(all_text(D.E))


def test_ai_shift(D, fake):
    """앞의 제안으로 절 번호가 밀려도 뒤의 제안이 그대로 들어감.  이미 쓴 제안은 다시 보지 못함"""
    f = fake(D, [])
    L = ask(D, f, lambda q: [{"kind": "add_after", "target": tag(q, "제 7 장"), "text": "먼저 할 일", "value": "h1"}, {"kind": "page_break", "target": tag(q, "7.2 주요"), "value": "빼기"}, {"kind": "delete_section", "target": tag(q, "7.1 보수")}])
    assert [x["state"] for x in L] == ["done"] * 3, L
    with pytest.raises(DraftError):
        D.ai.call("show", {"n": L[0]["n"]})


def test_gap(E):
    """문단을 빼거나 옮기면 그대로인 다음 문단도 당겨짐 (빈자리가 남지 않음).  되돌리면 한글이 저장한 자리로"""
    was = E.view(0)
    i = E.at(bid(E, "균열의 진전"))
    a, b = E.blocks[i], E.blocks[i + 1]
    E.run(lambda: E.drop({a.id}))
    assert E.view(0)["down"][b.id][1] <= was["down"][a.id][1] < was["down"][b.id][1]
    E.step(True)
    assert E.view(0)["down"] == was["down"]


def test_ai_veil(book, tmp_path, fake):
    """밖으로 보내는 글에서 건물 · 발주처 · 참여기술자 이름을 가리고, [적용]하면 원래 이름으로"""
    book.put("00-2", write(tmp_path / "s.hwpx", para("제 출 문", 0), para("나라시설공단 이사장 귀하", 2000), para("대표이사  한 가 람 (인)", 4000)), "제출문.hwpx")
    book.put("01-1", write(tmp_path / "m.hwpx", para("참여기술자 명단", 0), para(inner=table([["구분", "성 명", "자격"], ["책임기술자", "오 나 래", "기술사"], ["참여기술자", "윤다솜", "기사"]], [3000] * 3), y=2000)), "명단.hwpx")
    book.put("10", ch7(tmp_path / "a.hwpx"), "7장.hwpx")
    S = Session(book, opener=print)
    D = S.desk("10")
    f = fake(D, [lambda q: [tool("propose_edits", edits=[{"kind": "replace", "target": tag(q, "보수 방안은 다음과"), "text": "[건물명1]은 [사람이름9]와 다르다.", "value": "", "rows": [], "why": ""}, {"kind": "replace", "target": tag(q, "보수 방안은 다음과"), "text": "[건물명1]는 보수한다.", "value": "", "rows": [], "why": ""}])], [said("[건물명1]을 고쳤습니다.")]])
    b = bid(D.E, "균열의 진전")
    D.do({"op": "text", "p": f"{b}/0", "paras": [[["나라시설공단 이사장, 한가람, 오나래, 윤다솜 기사, 보수ㆍ보강", "0"]]]})
    D.ai.call("ask", {"text": "가나주차장 고쳐줘", "id": "", "pic": ""})
    while D.ai.view()["busy"]:
        time.sleep(.02)
    v = D.ai.view()
    sent = str([q for _, q in f.asked])
    assert not [w for w in ("가나주차장", "나라시설공단", "한가람", "오나래", "윤다솜", "김진단") if w in sent] and "보수ㆍ보강" in sent and "보고서에 없는 이름 표시" in sent and "정밀안전진단" not in str(v["veil"]["list"])
    m = v["msgs"][-1]
    assert m["t"] == "가나주차장을 고쳤습니다." and len(m["edits"]) == 1
    D.ai.call("apply", {"n": m["edits"][0]["n"]})
    assert "가나주차장은 보수한다." in all_text(D.E)
    t = "\n".join(D.ai.hand.report())
    assert D.ai.veil.show(D.ai.veil.hide(t)) == t
    assert "row_add:" in D.ai.cli["local"].guide and "rate" not in D.ai.cli["local"].guide
    S.stop()


def test_ai_veil_more(book, tmp_path):
    """줄여 쓴 건물 이름 · 공사와 공단 · 사장 이름 · 한 글자씩 띄운 회사 이름.  '지하주차장' 은 사람(○○○ 차장)이 아님"""
    book.put("00-2", write(tmp_path / "s.hwpx", para("제 출 문", 0), para("(주)튼튼구조엔지니어링", 2000)), "제출문.hwpx")
    book.put("01-3", write(tmp_path / "r.hwpx", para("진단 결과표", 0), para("가나도시공사 사장 김라온", 2000)), "결과표.hwpx")
    book.put("10", ch7(tmp_path / "a.hwpx"), "7장.hwpx")
    book.building = "가나지하공영주차장"
    S = Session(book, opener=print)
    D = S.desk("10")
    t = "가나지하주차장 건축물은 가나도시공사 자체점검. 사장 김라온이 확인. 튼 튼 구 조 엔 지 니 어 링. 책임기술자의 판단, 지하주차장 균열"
    D.do({"op": "text", "p": f"{bid(D.E, '균열의 진전')}/0", "paras": [[[t, "0"]]]})
    D.ai._learn()
    m = D.ai.veil.hide(t)
    assert not re.search("가나|김라온|튼|링", m) and "책임기술자의 판단, 지하주차장 균열" in m and D.ai.veil.show(m) == t
    S.stop()


def test_ai_local(book, tmp_path, monkeypatch):
    """로컬 AI: 이름을 가리지 않고, 긴 장은 보고 있는 곳의 둘레만.  고친 것은 카드로 와서 [적용]하면 들어감"""
    import local_ai as LA
    from inspection_report import ai
    from inspection_report.tests.fake_cli import ans
    from local_ai.tests.fake_ollama import FakeOllama
    from safety_report import ai as mine
    monkeypatch.setattr(ai, "SETTINGS", str(tmp_path / "set.json"))
    monkeypatch.setattr(LA, "KEEP", str(tmp_path / "local.json"))
    monkeypatch.setattr(LA, "JOB", LA.Job())
    monkeypatch.setattr(LA, "find", lambda: None)
    monkeypatch.setattr(mine, "NEAR", 700)
    o = FakeOllama(models=["gemma4:e4b-it-qat"])
    monkeypatch.setenv("OLLAMA_HOST", f"127.0.0.1:{o.port}")
    book.put("10", ch7(tmp_path / "a.hwpx", more=60), "7장.hwpx")
    S = Session(book, opener=print)
    D = S.desk("10")

    def wait():
        t = time.time()
        while time.time() - t < 15:
            v = D.ai.view()
            if not v["busy"] and not v["link"].get("wait"):
                return v
            time.sleep(.02)
        raise AssertionError(v)
    try:
        D.ai.call("use", {"e": "local"})
        assert wait()["ready"]
        o.answers = [lambda q: ans("고쳤습니다.", edits=[{"kind": "replace", "target": re.findall(r"\[(T\d+)\] [^|\n]*누수를 확인", q["messages"][-1]["content"])[-1], "text": "(2) 누수를 살핀다.", "value": "", "rows": [], "why": ""}]), ans("네")]
        D.ai.call("ask", {"text": "다듬어줘", "id": f"{bid(D.E, '누수를 확인')}/0", "pic": ""})
        v = wait()
        q = o.asked[0]["messages"][-1]["content"]
        assert v["part"] and "가나주차장" not in q and "7.1 보수ㆍ보강 방안" in q and q.count("덧붙인 쪽") < 60 and "둘레만" in q
        D.ai.call("apply", {"n": v["msgs"][-1]["edits"][0]["n"]})
        assert "(2) 누수를 살핀다." in all_text(D.E)
        D.ai.call("ask", {"text": "앞부분은?", "id": f"{bid(D.E, '보수 방안은 다음과')}/0", "pic": ""})      # 다른 곳을 누르면 그 둘레만 새로 보냄
        wait()
        assert len(o.asked[1]["messages"]) == 2 and "가나주차장의 보수 방안" in o.asked[1]["messages"][-1]["content"]
    finally:
        S.stop()
        o.close()


def test_toc_row(tmp_path):
    """목차 옆에 '7.3 제목 II-21' 을 치면 옆 줄과 같은 점선 탭이 들어감"""
    p = write(tmp_path / "t.hwpx", para("목 차", 0), *[para(s, 2000 * (i + 1)).replace("@", '<hp:tab width="9000" leader="3" type="2"/>') for i, s in enumerate(["제 7 장  보수@Ⅱ-15", "7.1 방안@Ⅱ-17", "7.2 유지@Ⅱ-19"])], para("그 밖", 9000))
    E = Edit(p)
    b = bid(E, "7.2 유지")
    n = E.do({"op": "text", "p": f"{b}/0", "paras": [[["7.2 유지", "0"], {"o": 0}, ["Ⅱ-19", "0"]], []]})["focus"]
    E.do({"op": "text", "p": n, "paras": [[["7.3 추가 조사 II-2", "0"]]]})
    assert "7.3 추가 조사\tⅡ-2" in all_text(E)
    E.do({"op": "text", "p": n, "paras": [[["7.3 추가 조사 II-21", "0"]]]})      # 이어서 친 것
    p2 = E.p(n, False)
    assert text(p2) == "7.3 추가 조사\tⅡ-21" and p2.find(f".//{HP}tab").get("leader") == "3"
    E.do({"op": "text", "p": f"{bid(E, '그 밖')}/0", "paras": [[["그 밖 I 구역 2-3", "0"]]]})
    assert "그 밖 I 구역 2-3" in all_text(E)


def test_save_bare(tmp_path):
    """저장한 파일에는 줄 배치가 하나도 없고(한글이 다시 놓음), 다시 열면 손대지 않은 곳은 저장된 자리 그대로.  예전에 일부만 남겨 저장한 파일은 열 때 고침"""
    def count(p):
        return [q.find(f"{HP}linesegarray") is not None for s in Hwpx(p).secs.values() for q in s.iter(f"{HP}p")]
    p = ch7(tmp_path / "a.hwpx")
    E = Edit(p)
    E.do({"op": "text", "p": f"{bid(E, '균열의 진전')}/0", "paras": [[["(1) 고친 글", "0"]]]})
    E.pages()
    was = [s.at for s in E.spots]
    E.save()
    assert not any(count(p))
    E = Edit(p)
    E.pages()
    assert [s.at for s in E.spots] == was and any(q.find(f"{HP}linesegarray") is not None for b in E.blocks for q in b.el.iter(f"{HP}p"))
    old = ch7(tmp_path / "b.hwpx")
    H = Hwpx(old)
    q = next(iter(H.secs.values())).findall(f"{HP}p")[5]
    q.remove(q.find(f"{HP}linesegarray"))
    H.save(old)
    assert H.torn() and Edit(old) and not any(count(old))


def test_lost_chapter(tmp_path):
    """앞의 목록에만 '제 2 장' 이 있고 본문에는 그 제목 줄이 빠진 장도 차례에 나오고, 검사가 알려 줌"""
    p = write(tmp_path / "a.hwpx", para("제 1 장  서론", 0), para("제 2 장  평가", 2000), para("제 3 장  관리", 4000), para("1.1 목적", 6000), para("제 1 장  서론", 0, 1), para("1.1 목적", 2000), para("글", 4000),
              para("2.1 총칙", 0, 1), para("2.2 절차", 2000), para("2.1 총칙", 0, 1), para("2.1.1 목적", 2000), para("글", 4000), para("2.2 절차", 6000), para("3.1 개요", 0, 1), para("제 3 장  관리", 0, 1), para("3.1 개요", 2000))
    E = Edit(p)
    L = [(x["lv"], x["t"]) for x in E.view(0)["heads"]]
    assert L == [(0, "제 1 장  서론"), (1, "1.1 목적"), (0, "제 2 장  평가"), (1, "2.1 총칙"), (2, "2.1.1 목적"), (1, "2.2 절차"), (0, "제 3 장  관리"), (1, "3.1 개요")]
    assert [t for _, _, t in E.heads()[2].cover] == ["총칙", "절차"] and len(E.section(E.blocks[E.heads()[2].at].id)) == 3
    from safety_report import check
    k = check.Look({"03": check.load(p)}, "")
    k._c_chap()
    assert "제 2 장  평가" in str(k.out) and "제 3 장" not in str(k.out)
