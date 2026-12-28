"""편집 화면을 진짜 브라우저로: web.js 를 돌림 (node 와 playwright 가 있어야 함)"""
import os
import re
import subprocess

import pytest
from PIL import Image

pytest.importorskip("anthropic")
from inspection_report import ai  # noqa: E402
from inspection_report.draft import read_zip  # noqa: E402
from inspection_report.server import Session  # noqa: E402

from .fake_ai import FakeAI, text, tool  # noqa: E402
from .fake_cli import FakeCli, ans  # noqa: E402
from .test_draft import make  # noqa: E402


def test_screen(store, tmp_path, monkeypatch):
    monkeypatch.setattr(ai, "SETTINGS", str(tmp_path / "set.json"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    S = Session(store.install(*read_zip(make(tmp_path / "a.zip"))), store)
    FakeCli(tmp_path / "bin", monkeypatch).set(codex="Not logged in", answers=[ans("구독으로 답함")])
    F = FakeAI()
    S.ai.make = F.client

    def edits(q):
        t = re.search(r"\[(T\d+)\] [^|\n]*점검 결과, ", q["messages"][0]["content"][0]["text"])[1]
        return [tool("propose_edits", edits=[{"kind": "replace", "target": t, "text": "AI가 다듬은 결론입니다.", "value": "", "rows": [], "why": "짧게"}, {"kind": "add_after", "target": t, "text": "AI가 더한 문단입니다.", "value": "", "rows": [], "why": ""},
                                            {"kind": "add_after", "target": t, "text": "제4장 AI가 넣은 장", "value": "h1", "rows": [], "why": ""}, {"kind": "add_table", "target": t, "text": "", "value": "", "rows": [["머리", "값"], ["AI가 넣은 칸", "1"]], "why": "표로 정리"}])]

    def twice(q):
        t = re.search(r"\[(T\d+)\] [^|\n]*점검 결과, ", next(m["content"][0]["text"] for m in q["messages"][::-1] if m["role"] == "user" and "점검 결과, " in m["content"][0].get("text", "")))[1]
        return [tool("propose_edits", edits=[{"kind": "replace", "target": t, "text": x, "value": "", "rows": [], "why": ""} for x in ("첫째로 고침", "둘째로 고침")])]
    F.answers = [[tool("view_photos", photos=["P1", "P2"])], edits, [text("두 개 냈습니다.")], twice, [text("또 냈습니다.")]]
    Image.new("RGB", (595, 842), "#cde").save(tmp_path / "plan.pdf")
    url = S.start()
    try:
        r = subprocess.run(["node", os.path.join(os.path.dirname(__file__), "web.js"), url, str(tmp_path), str(tmp_path / "plan.pdf")], capture_output=True, text=True, timeout=120)
    except FileNotFoundError:
        pytest.skip("node 없음")
    finally:
        S.stop()
    if "Cannot find module 'playwright'" in r.stderr:
        pytest.skip("playwright 없음")
    bad = [x for x in r.stdout.splitlines() if not x.startswith("ok")]
    assert r.returncode == 0 and not bad and "내보내기 pdf" in r.stdout, "\n".join(bad) + r.stderr


def test_form(store, tmp_path):
    """표 칸 합치기 · 문단 모양 · 쪽 여백과 머리말 · 목차"""
    S = Session(store.install(*read_zip(make(tmp_path / "a.zip"))), store)
    url = S.start()
    try:
        r = subprocess.run(["node", os.path.join(os.path.dirname(__file__), "web_form.js"), url, str(tmp_path)], capture_output=True, text=True, timeout=120)
    except FileNotFoundError:
        pytest.skip("node 없음")
    finally:
        S.stop()
    if "Cannot find module 'playwright'" in r.stderr:
        pytest.skip("playwright 없음")
    bad = [x for x in r.stdout.splitlines() if not x.startswith("ok")]
    assert r.returncode == 0 and not bad and "내보내기 pdf" in r.stdout, "\n".join(bad) + r.stderr


def test_ai_panel(store, tmp_path, monkeypatch):
    """이름 가리기 · 사진 골라 보내기 · 로컬 AI 받기"""
    import local_ai as LA
    from local_ai.tests.fake_ollama import FakeOllama
    monkeypatch.setattr(ai, "SETTINGS", str(tmp_path / "set.json"))
    monkeypatch.setattr(LA, "KEEP", str(tmp_path / "local.json"))
    monkeypatch.setattr(LA, "JOB", LA.Job())
    monkeypatch.setattr(LA, "find", lambda: None)
    monkeypatch.setattr(LA, "spec", lambda: {"ram": 16, "vram": 0, "gpu": "", "disk": 100})
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    O = FakeOllama()
    O.slow, O.answers = 0.25, [ans("여기서 답함")]
    monkeypatch.setenv("OLLAMA_HOST", f"127.0.0.1:{O.port}")
    FakeCli(tmp_path / "bin", monkeypatch).set(answers=[ans(photos=["P1", "P2"]), ans("[현장명1]은 양호합니다.")])
    S = Session(store.install(*read_zip(make(tmp_path / "a.zip"))), store)
    try:
        r = subprocess.run(["node", os.path.join(os.path.dirname(__file__), "web_ai.js"), S.start()], capture_output=True, text=True, timeout=120)
    except FileNotFoundError:
        pytest.skip("node 없음")
    finally:
        S.stop()
        O.close()
    if "Cannot find module 'playwright'" in r.stderr:
        pytest.skip("playwright 없음")
    bad = [x for x in r.stdout.splitlines() if not x.startswith("ok")]
    assert r.returncode == 0 and not bad and "오류 없음" in r.stdout, "\n".join(bad) + r.stderr
