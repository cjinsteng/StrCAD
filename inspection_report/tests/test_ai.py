"""AI와 작업(ai.py): 진짜 anthropic SDK + 흉내 낸 서버.  무엇을 언제 보내는지, 허락 없이 바뀌지 않는지"""
import re
import time

import pytest

pytest.importorskip("anthropic")
from inspection_report import ai  # noqa: E402
from inspection_report.draft import DraftError, read_zip  # noqa: E402
from inspection_report.server import Session  # noqa: E402

from .fake_ai import FakeAI, text, tool  # noqa: E402
from .test_draft import make  # noqa: E402


@pytest.fixture()
def S(store, tmp_path, monkeypatch):
    monkeypatch.setattr(ai, "SETTINGS", str(tmp_path / "set.json"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    (tmp_path / "set.json").write_text('{"provider": "ollama", "model": "x"}', encoding="utf-8")
    s = Session(store.install(*read_zip(make(tmp_path / "a.zip"))), store)
    s.f = FakeAI()
    s.ai.make = s.f.client
    return s


def ready(S):
    S.ai.call("key", {"key": "sk-ant-abc"})
    S.ai.call("agree", {})


def wait(S, f=lambda v: not v["busy"]):
    t = time.time()
    while time.time() - t < 10:
        v = S.ai.view()
        if f(v):
            return v
        time.sleep(0.02)
    raise AssertionError(v)


def said(q):
    return q["messages"][-1]["content"][0]["text"]


def t_of(q, w):
    return re.search(r"\[(T\d+)\] [^|\n]*" + w, q["messages"][0]["content"][0]["text"])[1]


def test_gate(S, tmp_path):
    assert not S.ai.view()["ready"]
    with pytest.raises(DraftError):
        S.ai.call("ask", {"text": "안녕"})
    with pytest.raises(DraftError):
        S.ai.call("key", {"key": "abc"})
    S.ai.call("key", {"key": "sk-ant-abc"})
    with pytest.raises(DraftError):                           # 안내를 확인하기 전에는 보내지 않음
        S.ai.call("ask", {"text": "안녕"})
    assert S.f.asked == [] and '"provider": "ollama"' in (tmp_path / "set.json").read_text(encoding="utf-8")


def test_rewrite(S):
    ready(S)
    S.f.answers = [lambda q: [tool("propose_edits", edits=[{"kind": "replace", "target": t_of(q, "벌어짐"), "text": "이음부가 벌어져 보완이 필요함", "value": "", "rows": [], "why": "문구"}, {"kind": "replace", "target": "T999", "text": "", "value": "", "rows": [], "why": ""}])],
                   [text("고친 글을 냈습니다.")], [text("네")]]
    old = S.E.now
    S.ai.call("ask", {"text": "다듬어줘"})
    v = wait(S)
    h, q = S.f.asked[0]
    assert q["model"] == ai.MODEL and q["fallbacks"] == "default" and "server-side-fallback" in h["anthropic-beta"] and q["output_config"] == {"effort": "medium"}
    assert "[현장명1]" in said(q) and "요청: 다듬어줘" in said(q) and "image" not in str(q["messages"])
    (e,) = v["msgs"][-1]["edits"]
    assert e["old"] == "벌어짐. 보완이 필요함" and "항목b" in e["where"] and S.E.now == old and v["msgs"][-1]["cost"] > 0      # 아직 바뀌지 않음
    assert "T999" in S.f.asked[1][1]["messages"][-1]["content"][0]["content"]
    r = S.ai.call("apply", {"n": str(e["n"])})
    assert S.E.R.d["my"] == {"b": "이음부가 벌어져 보완이 필요함"} and r["state"]["undo"] == 1
    # 다음 요청: 바뀐 줄과 선택만 보내고, 앞의 말은 그대로 이어짐
    S.ai.call("ask", {"text": "고마워"})
    wait(S)
    a, b = S.f.asked[1][1]["messages"], S.f.asked[2][1]["messages"]
    assert b[:len(a)] == a and "적용함" in b[-1]["content"][0]["text"] and "이음부가 벌어져" in b[-1]["content"][0]["text"] and "[현장명1]" not in b[-1]["content"][0]["text"]


def test_human_edit_wins(S):
    ready(S)
    S.f.answers = [lambda q: [tool("propose_edits", edits=[{"kind": "replace", "target": t_of(q, "벌어짐"), "text": "AI 글", "value": "", "rows": [], "why": ""}])], [text("네")]]
    S.ai.call("ask", {"text": "다듬어줘"})
    v = wait(S)
    S.do({"op": "note", "i": "b", "x": "사람이 고침"})
    n = str(v["msgs"][-1]["edits"][0]["n"])
    e = S.ai.call("apply", {"n": n})["ai"]["msgs"][-1]["edits"][0]
    assert S.E.R.d["my"] == {} and e["late"] and "사람이 고침" in e["now"] and not e["state"]      # 지금 글을 보여 주고 물어봄
    S.ai.call("apply", {"n": n, "force": 1})
    assert S.E.R.d["my"] == {"b": "AI 글"}


@pytest.mark.parametrize("ok", [True, False])
def test_photos(S, ok):
    ready(S)
    S.f.answers = [[tool("view_photos", photos=["P1", "P2", "P77"])], [text("봤습니다.")]]
    S.ai.call("ask", {"text": "사진 보고 써줘"})
    v = wait(S, lambda v: v["ask"])
    assert v["ask"]["n"] == 2 and len(S.f.asked) == 1         # 허락 전에는 보내지 않음
    S.ai.call("allow", {"ok": ok})
    wait(S)
    c = S.f.asked[1][1]["messages"][-1]["content"][0]["content"]
    assert (sum(b["type"] == "image" for b in c) == 2) if ok else "보내지 않기로" in c


def test_stop_and_errors(S):
    ready(S)
    S.f.answers = [[tool("view_photos", photos=["P1"])], 401, [text("이제 됨")]]
    S.ai.call("ask", {"text": "하나"})
    wait(S, lambda v: v["ask"])
    S.ai.call("stop", {})
    assert not S.ai.view()["busy"] and S.ai.hist == []
    S.ai.call("ask", {"text": "둘"})
    v = wait(S)
    assert v["msgs"][-1]["r"] == "err" and "키" in v["msgs"][-1]["t"] and not v["ready"] and S.ai.hist == []
    S.ai.call("key", {"key": "sk-ant-new"})
    S.ai.call("ask", {"text": "셋"})
    assert wait(S)["msgs"][-1]["t"] == "이제 됨"
    assert len(S.f.asked[-1][1]["messages"]) == 1 and "[현장명1]" in said(S.f.asked[-1][1])      # 끝내지 못한 요청은 빠지고 보고서를 처음부터 보냄


def test_chosen_photo_and_new_shape(S):
    """고른 사진은 물음과 함께 가고, 짜임이 바뀌면 보고서를 처음부터 다시 보냄"""
    ready(S)
    S.f.answers = [[text("난간 사진입니다.")], [text("네")], [text("네")]]
    S.ai.call("ask", {"text": "이 사진 어때?", "pic": "photos/002.jpg"})
    v = wait(S)
    c = S.f.asked[0][1]["messages"][0]["content"]
    assert "사용자가 고른 사진: P2 (아래에 붙임)" in c[0]["text"] and c[1]["text"].startswith("P2") and c[2]["type"] == "image" and v["msgs"][0]["pic"] == "photos/002.jpg" and not v["ask"]
    S.ai.call("ask", {"text": "하나 더", "pic": "photos/002.jpg"})
    wait(S)
    c = S.f.asked[1][1]["messages"][-1]["content"]
    assert len(c) == 1 and "이미 봄" in c[0]["text"] and "[현장명1]" not in c[0]["text"]
    S.do({"op": "page", "n": 3})
    S.ai.call("ask", {"text": "이제는?", "pic": "../x"})
    wait(S)
    c = S.f.asked[2][1]["messages"][-1]["content"]
    assert "처음부터 다시" in c[0]["text"] and "[현장명1]" in c[0]["text"] and "고른 사진" not in c[0]["text"]
