"""런처의 로컬 AI 창: 처음 한 번 저절로, 받는 동안과 끝난 뒤 (화면이 있어야 함: 리눅스는 xvfb-run -a)"""
import os
import time

import pytest

import local_ai as LA

from .test_local_ai import E4, O  # noqa: F401

tk = pytest.importorskip("tkinter")


def words(w):
    return "\n".join([str(w.cget("text"))] if "text" in w.keys() else []) + "\n" + "".join(words(x) for x in w.winfo_children())


def test_window(O, monkeypatch):  # noqa: F811
    import launcher as L
    from local_ai import window as W
    monkeypatch.setattr(L.ACC_DB, "resume", lambda: None)
    try:
        A = L.Launcher()
    except tk.TclError:
        pytest.skip("화면(DISPLAY) 없음")

    def run(f, sec=10):
        t = time.time()
        while time.time() - t < sec:
            A.update()
            if f():
                return
            time.sleep(0.02)
        raise AssertionError(words(W.LocalAI.one))

    def shot(n):
        if os.environ.get("SHOT"):
            A.update()
            os.system(f"import -window root {os.environ['SHOT']}/ai_{n}.png")
    try:
        A._first_ai()
        assert W.LocalAI.one is None and not LA.load()        # 로그인 전에는 안 뜸
        A._login({"id": "ga", "name": "가다온", "plan": "pro"}, quiet=True)
        run(lambda: W.LocalAI.one and "나중에" in words(W.LocalAI.one))
        w = W.LocalAI.one
        run(lambda: not w.why)
        assert words(w).count("받아서 설치") == len(LA.MODELS) and words(w).count("(권함)") == 1
        shot(1)
        O.slow = 0.15
        w.pull(LA.model(E4))
        run(lambda: "모델을 받는 중" in words(w) and w.num.cget("text").startswith("1"))
        shot(2)
        w.destroy()                                           # 창을 닫아도 받기는 이어짐
        run(lambda: "%" in A._ailb.cget("text"))
        run(lambda: LA.JOB.view().get("done"))
        A._open_ai()
        run(lambda: "설치됨" in words(W.LocalAI.one))
        shot(3)
        W.LocalAI.one.destroy()
        W.LocalAI.one = None
        A._first_ai()
        assert W.LocalAI.one is None                          # 두 번째부터는 저절로 뜨지 않음
    finally:
        A.destroy()
