"""목록 화면: 받기 → 편집 창 띄우기 → 창이 닫히면 목록으로"""
import urllib.request

import pytest

from .test_draft import make

tk = pytest.importorskip("tkinter")


@pytest.fixture()
def app(store, monkeypatch):
    from inspection_report import app as A
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("화면(DISPLAY) 없음")
    errs = []
    root.report_callback_exception = lambda *a: errs.append(a)
    monkeypatch.setattr(A, "open_window", lambda S, folder: "window")
    monkeypatch.setattr(A.messagebox, "askyesno", lambda *a, **k: True)
    x = A.App(root, "시험", store)
    yield x
    root.destroy()
    assert not errs, errs


def test_open_and_back(app, tmp_path):
    f = str(make(tmp_path / "a.zip"))
    app.page.receive(f)
    app.root.update()
    S = app.page.S
    assert urllib.request.build_opener(urllib.request.HTTPCookieProcessor()).open(S.url(), timeout=5).status == 200 and not S.closed()
    S.do({"op": "rate", "i": "a", "v": "해당 없음"})
    S.seen, S.bye = 1.0, 2.0                                  # 창이 닫힘
    app.page.watch()
    app.root.update()
    assert app.page.tv.get_children() == ("round_1",) and S.http is None
    assert app.store.open("round_1").d["rate"]["a"] == "해당 없음"
    app.page.receive(f)                                       # 다시 받아도 열림
    app.root.update()
    assert app.page.S.E.R.d["rate"]["a"] == "양호"
