"""로컬 AI: 이 PC 에 맞는 모델 고르기, 받기 · 멈추기 · 이어 받기.  가짜 Ollama 로"""
import time

import pytest

import local_ai as LA

from .fake_ollama import FakeOllama

E4 = "gemma4:e4b-it-qat"


@pytest.fixture()
def O(tmp_path, monkeypatch):
    o = FakeOllama()
    monkeypatch.setenv("OLLAMA_HOST", f"0.0.0.0:{o.port}")
    monkeypatch.setattr(LA, "KEEP", str(tmp_path / "s" / "local_ai.json"))
    monkeypatch.setattr(LA, "JOB", LA.Job())
    monkeypatch.setattr(LA, "find", lambda: None)
    monkeypatch.setattr(LA, "spec", lambda: {"ram": 16, "vram": 0, "gpu": "", "disk": 100})
    yield o
    o.close()


def end():
    t = time.time()
    while time.time() - t < 10:
        v = LA.JOB.view()
        if not v.get("on"):
            return v
        time.sleep(0.02)
    raise AssertionError(v)


def test_best():
    def b(ram, vram):
        return (LA.model(LA.best({"ram": ram, "vram": vram})) or {"n": ""})["n"]
    assert [b(8, 0), b(16, 0), b(64, 0), b(16, 8), b(32, 12), b(64, 24)] == ["", "Gemma 4 E4B", "Gemma 4 E4B", "Gemma 4 E4B", "Gemma 4 12B", "Qwen 3.8 27B"]
    assert LA.fit(LA.MODELS[3], {"ram": 16, "vram": 0}) == "no" and LA.spec()["ram"] > 0
    assert len({m["id"] for m in LA.MODELS}) == len(LA.MODELS) and not any("cloud" in m["id"] for m in LA.MODELS)      # 밖에서 도는 모델은 넣지 않음


def test_pull(O):
    assert LA.version() == (0, 40, 22) and LA.have() == []
    LA.JOB.start(E4)
    v = end()
    assert v["done"] and v["got"] == 5_000_000_000 and LA.have() == [E4] and LA.load()["model"] == E4
    LA.drop(E4)
    assert LA.have() == []


def test_stop(O):
    O.slow = 0.2
    LA.JOB.start(E4)
    while not LA.JOB.view()["got"]:
        time.sleep(0.02)
    LA.JOB.start(LA.MODELS[0]["id"])                          # 하나씩만
    assert LA.JOB.view()["model"] == E4
    LA.JOB.stop()
    v = end()
    assert "멈췄" in v["err"] and not v["done"] and LA.have() == [] and "model" not in LA.load()
    O.slow = 0
    LA.JOB.start(E4)
    assert end()["done"]


def test_no(O, monkeypatch):
    monkeypatch.setattr(LA, "spec", lambda: {"ram": 16, "vram": 0, "gpu": "", "disk": 5})
    LA.JOB.start(E4)
    assert "5GB 남아" in end()["err"]
    monkeypatch.setattr(LA, "spec", lambda: {"ram": 16, "vram": 0, "gpu": "", "disk": 500})
    O.version = "0.21.0"                                      # 오래된 실행기는 새로 깔아야 함 (단추는 윈도우에서만)
    LA.JOB.start(E4)
    assert LA.WIN or "윈도우에서만" in end()["err"]
    for t, w in (('{"error":"model requires more system memory (9.8 GiB) than is available"}', "메모리"), ("dial tcp: lookup registry.ollama.ai: no such host", "이어서"), ("write: no space left on device", "빈자리")):
        assert w in LA.why(t)
