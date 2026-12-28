"""AI와 작업을 로컬 AI 로(ai_local.py), 그리고 밖으로 보낼 때의 이름 가리기(veil.py)"""
import json
import os
import re
import time

import pytest

import local_ai as LA
from inspection_report import ai
from inspection_report.draft import DraftError, read_zip
from inspection_report.server import Session
from inspection_report.veil import Veil
from local_ai.tests.fake_ollama import FakeOllama

from .fake_ai import FakeAI, text, tool
from .fake_cli import FakeCli, ans
from .test_draft import make

E4 = "gemma4:e4b-it-qat"
NAMES = ("다온지구", "예시건설", "가상엔지니어링", "한팀장", "이나래", "김가온", "제일로", "가온개발", "010-1234-5678")


@pytest.fixture()
def S(store, tmp_path, monkeypatch):
    monkeypatch.setattr(ai, "SETTINGS", str(tmp_path / "set.json"))
    monkeypatch.setattr(LA, "KEEP", str(tmp_path / "local.json"))
    monkeypatch.setattr(LA, "JOB", LA.Job())
    monkeypatch.setattr(LA, "find", lambda: None)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    z = make(tmp_path / "a.zip", inf={"date": "", "addr": "경기도 가온시 제일로 12", "client": "(주)가온개발"}, note={"b": "다온지구 동측이 벌어짐. 김가온이 010-1234-5678 로 알림"})
    s = Session(store.install(*read_zip(z)), store)
    s.o = FakeOllama(models=[E4])
    monkeypatch.setenv("OLLAMA_HOST", f"127.0.0.1:{s.o.port}")
    yield s
    s.stop()
    s.o.close()


def wait(S, f=lambda v: not v["busy"] and not v["link"].get("wait")):
    t = time.time()
    while time.time() - t < 15:
        v = S.ai.view()
        if f(v):
            return v
        time.sleep(0.02)
    raise AssertionError(v)


def edit(t, x, **k):
    return dict({"kind": "replace", "target": t, "text": x, "value": "", "rows": [], "why": ""}, **k)


def t_of(q, w):
    return re.search(r"\[(T\d+)\] [^|\n]*" + w, q)[1]


# ------------------------------------------------------------------ 로컬 AI
def test_local(S):
    S.ai.call("use", {"e": "local"})
    v = wait(S)
    assert v["ready"] and v["agreed"] and v["inside"] and not v["veil"]["on"] and v["link"]["plan"] == "로컬 AI · Gemma 4 E4B" and [m["have"] for m in v["local"]["models"]] == [False, True, False, False]
    S.o.answers = [ans(photos=["P1", "P2"]), {"say": "빨간 판"}, lambda q: ans("봤습니다.", edits=[edit(t_of(q["messages"][1]["content"], "벌어짐"), "동측이 벌어져 보완이 필요함")])]
    S.ai.call("ask", {"text": "사진 보고 다듬어줘"})
    v = wait(S)                                               # 밖으로 나가지 않으므로 사진을 물어보지 않음
    S.ai.call("apply", {"n": str(v["msgs"][-1]["edits"][0]["n"])})
    assert S.E.R.d["my"] == {"b": "동측이 벌어져 보완이 필요함"}
    a, x, b = S.o.asked      # 두 사진이 똑같아 한 번만 봄
    assert a["model"] == E4 and a["think"] is False and a["format"]["required"] == ["say", "view_photos", "propose_edits"] and "page_break" in a["messages"][0]["content"] and "다온지구" in a["messages"][1]["content"]
    assert len(x["messages"][1]["images"]) == 1 and "항목a" not in str(x["messages"]) and b["messages"][3]["content"].count("빨간 판") == 2      # 사진은 보고서 없이 따로 봄
    assert b["messages"][:2] == a["messages"] and a["options"]["num_ctx"] == b["options"]["num_ctx"] == 32768


def test_local_stop_and_errors(S):
    S.ai.call("use", {"e": "local"})
    wait(S)
    S.o.answers = ["hang", (500, "model requires more system memory (9 GiB) than is available (3 GiB)"), "{반쪽", ans("네")]
    S.ai.call("ask", {"text": "멈출 것"})
    while not S.o.asked:
        time.sleep(0.02)
    S.ai.call("stop", {})
    t = time.time()
    while not S.o.cut and time.time() - t < 5:                # 요청이 끊겨 모델도 일을 멈춤
        time.sleep(0.02)
    assert S.o.cut and not S.ai.view()["busy"]
    for w in ("메모리", "형식"):
        S.ai.call("ask", {"text": "다시"})
        assert w in wait(S)["msgs"][-1]["t"]
    S.ai.call("ask", {"text": "이제는?"})
    assert wait(S)["msgs"][-1]["t"] == "네" and "멈출 것" not in str(S.o.asked[-1])


def test_local_install(S):
    S.o.models.clear()
    S.ai.call("use", {"e": "local"})
    v = wait(S)
    assert not v["ready"] and v["link"]["need"] == "model"
    S.ai.call("pull", {"m": LA.MODELS[0]["id"]})
    t = time.time()
    while not S.ai.view()["ready"] and time.time() - t < 10:
        time.sleep(0.05)
    v = S.ai.view()
    assert v["link"]["plan"] == "로컬 AI · Gemma 4 E2B" and v["local"]["job"]["done"]
    S.ai.call("drop", {"m": LA.MODELS[0]["id"]})
    assert not wait(S)["ready"] and S.o.models == []


# ------------------------------------------------------------------ 이름 가리기
@pytest.mark.skipif(os.name == "nt", reason="가짜 프로그램이 윈도우용이 아님")
def test_veil(S, tmp_path, monkeypatch):
    f = FakeCli(tmp_path / "bin", monkeypatch)
    S.ai.call("use", {"e": "claude"})
    wait(S)
    S.ai.call("agree", {})
    f.set(answers=[ans("[현장명1]은 [사람이름3]이 확인했습니다.", photos=["P1", "P2"], edits=[edit("{T:벌어짐}", "[현장명1] 동측 이음부가 벌어져 [사람이름3]가 알림"), edit("{T:벌어짐}", "[사람이름99] 확인")]), ans("끝"), ans("네"), ans("네")])
    S.ai.call("ask", {"text": "다온지구 김가온 과장 말대로 고쳐줘"})
    v = wait(S, lambda v: v["ask"])
    assert [x["p"] for x in v["ask"]["list"]] == ["P1", "P2"]
    S.ai.call("allow", {"ok": True, "ps": ["P2"]})
    v = wait(S)
    two = "\n".join(x["q"] for x in f.asked())
    assert not [n for n in NAMES if n in two] and "[현장명1]" in two and "보내지 않기로 한 사진: P1" in two and "보고서에 없는 이름 표시" in two
    assert sum(b["type"] == "image" for b in json.loads(f.asked()[1]["q"])["message"]["content"]) == 1
    back = dict(v["veil"]["list"])
    assert v["msgs"][0]["t"].startswith("다온지구 김가온") and v["msgs"][-1]["t"].startswith(f"다온지구는 {back['[사람이름3]']}") and "[" not in v["msgs"][-1]["edits"][0]["new"]
    S.ai.call("apply", {"n": str(v["msgs"][-1]["edits"][0]["n"])})
    assert S.E.R.d["my"]["b"].startswith("다온지구 동측 이음부가 벌어져 ") and "[" not in S.E.R.d["my"]["b"]
    # 더 가릴 말을 적으면 앞서 보낸 것까지 처음부터 다시 가려서 보냄
    assert "항목a" in f.asked()[-1]["q"]
    S.ai.call("veil", {"words": "항목a\n가\n항목a"})
    assert S.ai.view()["veil"]["words"] == ["항목a"]
    S.ai.call("ask", {"text": "항목a 는?"})
    wait(S)
    assert "항목a" not in f.asked()[-1]["q"] and "[가린말1]" in f.asked()[-1]["q"] and "항목a" not in S.ai.call("peek", {})["peek"]
    # 끄면 그대로
    S.ai.call("veil", {"on": False})
    S.ai.call("ask", {"text": "이제는?"})
    wait(S)
    assert "다온지구" in f.asked()[-1]["q"] and not S.ai.view()["veil"]["on"]


def test_veil_api(S):
    """API 키 연결도: 보고서에 새로 적은 이름은 다음 요청부터, 앞서 보낸 글에 있었으면 대화를 새로 보냄"""
    f = FakeAI()
    S.ai.make = f.client
    S.ai.call("key", {"key": "sk-ant-abc"})
    S.ai.call("agree", {})
    f.answers = [[tool("propose_edits", edits=[edit("T1", "[현장명1] 보고서")])], [text("[현장명1]을 고쳤습니다.")], [text("네")]]
    S.ai.call("ask", {"text": "표지 고쳐줘. 새이름은 그대로"})
    v = wait(S)
    assert v["msgs"][-1]["t"] == "다온지구를 고쳤습니다." and v["msgs"][-1]["edits"][0]["new"] == "다온지구 보고서" and not [n for n in NAMES if n in str([q for _, q in f.asked])]
    S.E.R.d["report"]["men"].append({"n": "새이름", "lic": "", "work": ""})
    S.E.build()
    S.ai.call("ask", {"text": "이제는?"})
    wait(S)
    q = f.asked[-1][1]
    assert len(q["messages"]) == 1 and "새이름" not in str(q["messages"])


@pytest.mark.parametrize("t,gone,left", [
    ("현장소장 김철수 소장과 홍길동 과장, 010-1234-5678, a.b@c.co.kr", ["김철수", "홍길동", "1234", "a.b@"], ["현장소장", "과장"]),
    ("(주)대한건설은 시공, 한빛엔지니어링이 감리", ["대한건설", "한빛"], ["시공", "감리"]),
    ("경기도 용인시 처인구 이동읍 천리 123-4 현장", ["용인", "천리", "123"], ["현장"]),
    ("이음부 대표사진, 정면의 대표 사진, 전기기사 배치, 「건설기술 진흥법」 제62조, 고시 제2022-791호, 25톤 1200, 토목건설 도로건설", [], ["이음부 대표사진, 정면의 대표 사진, 전기기사 배치, 「건설기술 진흥법」 제62조, 고시 제2022-791호, 25톤 1200, 토목건설 도로건설"]),
    ("사업자 123-45-67890, 차 12가 3456, 폭 0.3 mm, 2026. 12. 12.", ["67890", "3456"], ["0.3 mm", "2026. 12. 12."]),
])
def test_shapes(t, gone, left):
    v = Veil()
    h = v.hide(t)
    assert not [x for x in gone if x in h] and all(x in h for x in left) and v.show(h) == t and v.hide(h) == h


def test_whole(sample, store):
    """앱이 만든 진짜 보고서: 가렸다 되돌리면 한 글자도 다르지 않고, 적힌 이름은 하나도 남지 않음"""
    for n in ("drill", "build"):
        s = Session(store.install(*read_zip(str(sample / f"{n}.zip"))), store)
        r, t = s.E.R.d["report"], "\n".join(s.ai.hand.report())
        s.ai._learn()
        h = s.ai.veil.hide(t)
        assert s.ai.veil.show(h) == t and not [x for x in (r["site"], r["con"], r["lead"], s.E.R.d["inf"]["addr"], s.E.R.d["inf"]["client"], *[m["n"] for m in r["men"]]) if x in h] and h.count("[T") == t.count("[T")
        s.stop()
