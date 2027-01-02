"""보고서 창을 진짜 브라우저로: web.js 를 돌림 (node 와 playwright 가 있어야 함)"""
import os
import subprocess
import threading
import time
import urllib.error
import urllib.request

import pytest

from inspection_report.tests.fake_ai import text, tool
from safety_report.app import Session
from safety_report.hwpx_tpl import HP, Hwpx, own_text

from .conftest import ch7, ch8, tag, toc
from .test_book import edit


def run(js, *a):
    try:
        r = subprocess.run(["node", os.path.join(os.path.dirname(__file__), js), *a], capture_output=True, text=True, encoding="utf-8", timeout=90)
    except FileNotFoundError:
        pytest.skip("node 없음")
    if "Cannot find module 'playwright'" in r.stderr:
        pytest.skip("playwright 없음")
    bad = [x for x in r.stdout.splitlines() if not x.startswith("ok")]
    assert r.returncode == 0 and not bad and "오류 없음" in r.stdout, "\n".join(bad) + r.stderr


def test_screen(book, tmp_path):
    a, b = ch7(tmp_path / "10. 7jang.hwpx", more=2), ch8(tmp_path / "11. 8jang.hwpx")
    odd = tmp_path / "scan.pdf"
    from PIL import Image
    Image.new("RGB", (200, 200), "#fff").save(odd)
    S = Session(book, opener=lambda p: threading.Timer(.4, edit, (p,)).start())             # 한글에서 고쳐 저장한 것처럼
    url = S.start()
    try:
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(url.split("?")[0] + "api/state")                        # 열쇠 없이는 못 봄
        run("web.js", url, a, b, str(odd))
    finally:
        S.stop()


def test_edit(book, tmp_path, fake):
    book.put("10", ch7(tmp_path / "a.hwpx"), "7장.hwpx")
    book.put("02-2", toc(tmp_path / "t.hwpx", "제 7 장  보수ㆍ보강 방안Ⅱ-133", "7.1 보수ㆍ보강 방안Ⅱ-135", "7.2 주요 유지관리 사항Ⅱ-137", "제 8 장  종합결론Ⅱ-139", "8.1 주요 결과Ⅱ-141"), "목차.hwpx")
    S = Session(book, opener=print)
    url = S.start()
    fake(S.desk("10"), [lambda q: [tool("propose_edits", edits=[{"kind": "replace", "target": tag(q, "균열의 진전"), "text": "(1) AI가 고친 글", "value": "", "rows": [], "why": "짧게"}])], [text("다듬었습니다.")]])
    try:
        run("edit.js", url, *os.environ.get("SHOT", "").split())
    finally:
        S.stop()
    p = [own_text(x) for x in Hwpx(book.path("02-2")).secs["Contents/section0.xml"].iter(f"{HP}p")]
    assert [x.split("\t")[0] for x in p if "7." in x] == ["7.1 보수ㆍ보강 방안Ⅱ-135", "7.2 주요 점검관리 사항Ⅱ-137", "7.3 긴급 조치Ⅱ-137"], p


def test_trial(book, tmp_path, fake):
    book.put("10", ch7(tmp_path / "a.hwpx"), "7장.hwpx")
    S = Session(book, opener=print)
    url, e = S.start(), {"value": "", "rows": [], "why": "짧게"}
    fake(S.desk("10"), [lambda q: [tool("propose_edits", edits=[{"kind": "replace", "target": tag(q, "균열의 진전"), "text": "(1) 균열의 진전을 AI가 고친 글", **e}, {**e, "kind": "add_after", "target": tag(q, "지붕 방수층"), "text": "긴급 조치", "value": "h1"}, {"kind": "delete", "target": tag(q, "누수를 확인"), "text": "", **e}])], [text("다듬었습니다.")]])
    try:
        run("trial.js", url, *os.environ.get("SHOT", "").split())
    finally:
        S.stop()


def test_team(tmp_path, monkeypatch):
    """두 사람이 같은 폴더로"""
    from .test_team import two                                   # noqa: F401
    a, b = two.__wrapped__(tmp_path)
    A, B = Session(a, opener=print), Session(b, opener=print)
    monkeypatch.setattr(Session, "team", lambda self: [])
    ua, ub = A.start(), B.start()
    try:
        run("team.js", ua, ub, *os.environ.get("SHOT", "").split())
    finally:
        A.stop()
        B.stop()


def test_first(tmp_path):
    """새로 넣은 장 · 처음 여는 장에서 먼저 고칠 것을 알림"""
    from .test_meet import INFO, OTHER
    from .test_team import chap, sent, user
    a = user(tmp_path, "u1", "김진단")
    a.put("04", chap(tmp_path / "1", 1, "시설물 개요", 1, body=INFO), "1.hwpx")
    a.put("05", chap(tmp_path / "2", 2, "기초자료 조사", 5, body=OTHER[:2]), "2.hwpx")
    S = Session(a, opener=print)
    url = S.start()
    sent(S, "04", {"op": "replace", "a": "12,345㎡", "b": "12,999㎡"})
    a.asked("05", lambda _: [])
    try:
        run("first.js", url, chap(tmp_path / "06. 3jang.hwpx", 3, "외관조사", 9, body=OTHER), *os.environ.get("SHOT", "").split())
    finally:
        S.stop()


def test_two(tmp_path):
    """고치면서 다른 장을 나란히: 다른 사람이 수정 중인 장 · 새로 보낸 파일 · PDF"""
    from PIL import Image

    from .test_team import sent, two, user                       # noqa: F401
    a, b = two.__wrapped__(tmp_path)
    Image.new("RGB", (300, 400), "#fff").save(tmp_path / "s.pdf")
    a.put("부록 1", str(tmp_path / "s.pdf"), "부록 1.pdf")
    a.join()
    b.join()
    A, B = Session(a, opener=print), Session(b, opener=print)
    url = A.start()
    b.hold("06")
    go = tmp_path / "go"

    def other():
        while not go.exists():
            time.sleep(.1)
        sent(B, "06", {"op": "replace", "a": "손상", "b": "새 손상표"})
    threading.Thread(target=other, daemon=True).start()
    try:
        run("two.js", url, str(go), *os.environ.get("SHOT", "").split())
    finally:
        go.touch()
        A.stop()
        B.stop()
