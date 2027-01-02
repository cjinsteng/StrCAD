"""AI와 작업을 내 구독으로(ai_cli.py): 가짜 claude · codex 로.  무엇을 건네는지, 끊겼을 때 어떻게 되는지"""
import json
import os
import re
import time

import pytest

from inspection_report import ai, ai_cli, ai_login
from inspection_report.draft import DraftError, read_zip
from inspection_report.server import Session

from .fake_cli import FakeCli, ans
from .test_draft import make

pytestmark = pytest.mark.skipif(os.name == "nt", reason="가짜 프로그램이 윈도우용이 아님")


@pytest.fixture()
def S(store, tmp_path, monkeypatch):
    monkeypatch.setattr(ai, "SETTINGS", str(tmp_path / "set.json"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    s = Session(store.install(*read_zip(make(tmp_path / "a.zip"))), store)
    s.f = FakeCli(tmp_path / "bin", monkeypatch)
    s.store = store
    return s


def wait(S, f=lambda v: not v["busy"] and not v["link"].get("wait")):
    t = time.time()
    while time.time() - t < 15:
        v = S.ai.view()
        if f(v):
            return v
        time.sleep(0.02)
    raise AssertionError(v)


def on(S, e):
    S.ai.call("use", {"e": e})
    assert wait(S)["ready"]
    S.ai.call("agree", {})


E1 = {"kind": "replace", "target": "{T:벌어짐}", "text": "이음부가 벌어져 보완이 필요함", "value": "", "rows": [], "why": "문구"}


@pytest.mark.parametrize("e", ["claude", "codex"])
def test_ask(S, e):
    assert S.ai.view()["eng"] == "" and not S.ai.view()["ready"]
    S.f.set(answers=[ans(photos=["P1", "P2"]), ans("봤습니다.", edits=[E1]), ans("네")])
    S.ai.call("use", {"e": e})
    v = wait(S)
    assert v["ready"] and not v["agreed"] and v["link"]["plan"] == {"claude": "Claude 구독 · Max", "codex": "ChatGPT 구독"}[e] and {"claude": "Anthropic", "codex": "OpenAI"}[e] in v["to"]
    with pytest.raises(DraftError):                           # 안내를 확인하기 전에는 보내지 않음
        S.ai.call("ask", {"text": "안녕"})
    S.ai.call("agree", {})
    old = S.E.now
    S.ai.call("ask", {"text": "사진 보고 다듬어줘"})
    assert wait(S, lambda v: v["ask"])["ask"]["n"] == 2 and len(S.f.asked()) == 1
    S.ai.call("allow", {"ok": True})
    v = wait(S)
    (x,) = v["msgs"][-1]["edits"]
    assert v["msgs"][-1]["t"] == "봤습니다." and not v["msgs"][-1]["cost"] and x["old"] == "벌어짐. 보완이 필요함" and S.E.now == old
    S.ai.call("apply", {"n": str(x["n"])})
    assert S.E.R.d["my"] == {"b": "이음부가 벌어져 보완이 필요함"}
    S.ai.call("ask", {"text": "고마워"})
    wait(S)
    a, b, c = S.f.asked()
    assert a["who"] == e and a["files"] == [] and not os.path.exists(a["cwd"]) and "[현장명1]" in a["q"] and "요청: 사진 보고 다듬어줘" in a["q"]
    if e == "claude":
        n = [sum(b["type"] == "image" for b in json.loads(x["q"])["message"]["content"]) for x in (a, b, c)]
        assert a["argv"][a["argv"].index("--tools") + 1] == "" and "--safe-mode" in a["argv"] and "--bare" not in a["argv"]
    else:
        n = [len(x["pic"]) for x in (a, b, c)]
        assert set(b["pic"]) == {"ffd8ff"} and "붙인 그림 2번째" in b["q"] and a["argv"][a["argv"].index("--sandbox") + 1] == "read-only" and "shell_tool" in a["argv"] and "--ignore-user-config" in a["argv"]
    assert n == [0, 2, 2] and "적용함" in c["q"] and "고마워" in c["q"]
    # 다음에 열어도 고른 연결 그대로
    assert Session(S.E.R, S.store).ai.eng == e


@pytest.mark.parametrize("e", ["claude", "codex"])
def test_not_ready(S, e, monkeypatch):
    S.f.set(claude={"loggedIn": False, "authMethod": "none"}, codex="Not logged in")
    S.ai.call("use", {"e": e})
    v = wait(S)
    assert not v["ready"] and v["link"]["need"] == "login" and v["link"]["cmd"].endswith("login")
    S.f.set(claude={"loggedIn": True, "authMethod": "api_key"}, codex="Logged in using an API key - sk-***")
    S.ai.call("check", {})
    v = wait(S)
    assert v["ready"] and v["link"]["api"] and "구독이 아닌" in v["link"]["plan"]      # 요금이 나오는 연결임을 숨기지 않음
    monkeypatch.setattr(S.ai.cli[e], "find", lambda: None)
    S.ai.call("check", {})
    assert wait(S)["link"]["need"] == "install"


@pytest.mark.parametrize("e", ["claude", "codex"])
def test_errors(S, e):
    on(S, e)
    S.f.set(answers=["You've hit your session limit · resets 3pm", "Not logged in · Please run /login", {"say": 1}, "hang", ans("이제 됨")])
    for w in ("한도", "로그인", "형식"):
        S.ai.call("ask", {"text": "하나"})
        m = wait(S)["msgs"][-1]
        assert m["r"] == "err" and w in m["t"] and S.ai.hist == []
    S.ai.call("ask", {"text": "멈출 것"})
    t = time.time()
    while len(S.f.asked()) < 4 and time.time() - t < 10:
        time.sleep(0.02)
    S.ai.call("stop", {})
    pid, t = S.f.asked()[3]["pid"], time.time()
    while time.time() - t < 5:                                # 켜 둔 프로그램도 꺼짐
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    else:
        raise AssertionError("꺼지지 않음")
    n = len(S.ai.msgs)
    S.ai.call("ask", {"text": "둘"})
    assert wait(S)["msgs"][-1]["t"] == "이제 됨" and len(S.ai.msgs) == n + 2
    assert "멈출 것" not in S.f.asked()[-1]["q"] and "[현장명1]" in S.f.asked()[-1]["q"]


def test_switch(S):
    on(S, "claude")
    S.f.set(answers=[ans("하나")])
    S.ai.call("ask", {"text": "안녕"})
    wait(S)
    S.ai.call("use", {"e": "codex"})
    v = wait(S)
    assert v["msgs"] == [] and not v["agreed"]                # 다른 회사로 보내는 것은 다시 확인
    S.ai.call("use", {"e": "claude"})
    assert wait(S)["agreed"]


def test_too_many_photos(S, monkeypatch):
    real, size = ai_cli.trim, []

    def trim(h):
        size[:] = [len(b["source"]["data"]) for m in h for b in m["content"] if b["type"] == "image"]
        monkeypatch.setattr(ai_cli, "ROOM", max(size, default=0) + 10)      # 한 장만 들어가는 자리
        return real(h)
    monkeypatch.setattr(ai_cli, "trim", trim)
    on(S, "codex")
    S.f.set(answers=[ans(photos=["P1"]), ans(photos=["P2"]), ans("끝")])
    S.ai.call("ask", {"text": "하나"})
    wait(S, lambda v: v["ask"])
    S.ai.call("allow", {"ok": True})
    wait(S, lambda v: v["ask"])
    S.ai.call("allow", {"ok": True})
    wait(S)
    q = S.f.asked()[2]
    assert len(q["pic"]) == 1 and "자리가 모자라" in q["q"] and S.ai.seen == {"P2"}      # 뺀 것은 뺐다고 알리고, 다시 볼 수 있음


@pytest.mark.parametrize("e", ["claude", "codex"])
def test_buttons(S, e, monkeypatch):
    """[설치하기] → [로그인하기] → 바로 쓸 수 있음.  중간에 그만둘 수 있음"""
    cli, there = S.ai.cli[e], []
    real = cli.find
    monkeypatch.setattr(cli, "find", lambda: real() if there else None)
    S.f.set(claude={"loggedIn": False}, codex="Not logged in")
    S.ai.call("use", {"e": e})
    assert wait(S)["link"]["need"] == "install"
    monkeypatch.setattr(cli, "url", "file:///nowhere/install")
    S.ai.call("install", {})
    assert S.ai.view()["link"]["doing"] == "install"
    assert "설치하지 못했습니다" in wait(S)["link"]["why"]
    monkeypatch.setattr(cli, "_wait", lambda *a, **k: there.append(1))
    S.ai.call("install", {})
    v = wait(S)
    assert v["link"]["need"] == "login" and not v["link"].get("why")
    monkeypatch.undo()
    monkeypatch.setenv("PATH", S.f.d + os.pathsep + os.environ["PATH"])
    monkeypatch.setattr(ai, "SETTINGS", S.f.d + "/set.json")
    S.f.patch()
    S.f.set(slow=True)
    S.ai.call("login", {})
    wait(S, lambda v: len(getattr(S.ai.link.get("p"), "L", ())) == 2)
    L = S.ai.link["p"].L
    S.ai.call("quit", {})
    assert all(p.wait(5) for p in L) and wait(S)["link"]["need"] == "login"      # 프로그램도 창도 꺼짐
    S.f.set(slow=False)
    S.ai.call("login", {})
    v = wait(S)
    assert v["ready"] and not v["agreed"]


@pytest.mark.parametrize("e", ["claude", "codex"])
def test_logout(S, e):
    """[로그아웃] → 로그인 화면 → 다시 로그인하면 안내부터 새로"""
    on(S, e)
    S.f.set(answers=[ans("하나"), ans("둘")])
    S.ai.call("ask", {"text": "안녕"})
    wait(S)
    S.ai.call("logout", {})
    assert S.ai.view()["link"]["doing"] == "logout" and not S.ai.view()["ready"]
    v = wait(S)
    assert v["link"]["need"] == "login" and not v["link"].get("why") and v["msgs"] == [] and S.ai.hist == [] and v["eng"] == e
    with pytest.raises(DraftError):
        S.ai.call("ask", {"text": "안녕"})
    S.ai.call("login", {})
    v = wait(S)
    assert v["ready"] and not v["agreed"]                     # 다른 계정일 수 있어 안내를 다시 확인
    S.ai.call("agree", {})
    S.ai.call("ask", {"text": "다시"})
    assert wait(S)["msgs"][-1]["t"] == "둘" and "안녕" not in S.f.asked()[-1]["q"]


@pytest.mark.parametrize("stuck, word", [("key", "환경 변수"), ("error", "network down")])
def test_logout_stuck(S, stuck, word):
    """풀리지 않았으면 풀렸다고 하지 않음"""
    on(S, "claude")
    S.f.set(stuck=stuck)
    S.ai.call("logout", {})
    v = wait(S)
    assert v["ready"] and v["msgs"][-1]["r"] == "err" and word in v["msgs"][-1]["t"]


def test_logout_offline(S):
    on(S, "claude")
    S.f.set(bye="Logged out on this computer, but Anthropic didn't confirm the login was revoked.")
    S.ai.call("logout", {})
    v = wait(S)
    assert v["link"]["need"] == "login" and "알리지 못했습니다" in v["link"]["why"] and v["msgs"] == []


@pytest.mark.parametrize("e", ["claude", "codex"])
def test_login_window(S, e):
    """로그인 화면은 늘 기록이 없는 새 창에: 브라우저에 남은 로그인으로 저절로 들어가지 않음"""
    S.f.set(claude={"loggedIn": False}, codex="Not logged in")
    S.ai.call("use", {"e": e})
    wait(S)
    seen = set()
    for _ in range(2):
        S.ai.call("login", {})
        assert wait(S)["ready"]
        S.ai.call("logout", {})
        assert wait(S)["link"]["need"] == "login"
    with open(S.f.d + "/opened", encoding="utf-8") as f:
        W = [x.split("\n") for x in f.read().split("\n\n") if x]
    for w in W:
        d = next(x for x in w if x.startswith("--user-data-dir="))[16:]
        seen.add(d)
        assert "--incognito" in w and w[-1] == "https://login.test/" + e and not os.path.exists(os.path.dirname(d))
    assert len(W) == len(seen) == 2


def test_login_closed(S):
    """창을 닫거나 회사 쪽에서 거절하면 알려 줌"""
    S.f.set(codex="Not logged in", deny=True)
    S.ai.call("use", {"e": "codex"})
    wait(S)
    S.ai.call("login", {})
    v = wait(S)
    assert v["link"]["need"] == "login" and "denied" in v["link"]["why"]
    open(S.f.d + "/closed", "w").close()
    S.ai.call("login", {})
    assert "창이 닫혔습니다" in wait(S)["link"]["why"]


def test_launcher_catches():
    """설치한 StrCAD 는 launcher.py 맨 위에서 주소를 받아 적음"""
    with open(os.path.join(os.path.dirname(ai.__file__), "..", "launcher.py"), encoding="utf-8") as f:
        s = f.read()
    assert ai_login.NOTE in s and s.index(ai_login.NOTE) < s.index("import tkinter")
