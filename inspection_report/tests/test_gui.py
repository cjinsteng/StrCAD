"""뒤에서 지켜보는 창(Tk, 보이지 않음): 정기점검 창 띄우기 → 보고서 창이 남아 있으면 기다림 → 모두 닫히면 끝"""
import pytest

from pc_web.tests.fake import Account

from .test_draft import make, read_zip

tk = pytest.importorskip("tkinter")


def test_door(store, tmp_path, monkeypatch):
    import inspection_report
    from inspection_report import home as HM
    from pc_web import door
    monkeypatch.setattr(door, "open_window", lambda H, folder: "window")
    monkeypatch.setattr(HM, "open_window", lambda S, folder: "window")
    monkeypatch.setattr(door, "KEEP", str(tmp_path / "k"))
    store.install(*read_zip(make(tmp_path / "a.zip")))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("화면(DISPLAY) 없음")
    errs, got = [], []
    root.report_callback_exception = lambda *a: errs.append(a)
    root.withdraw()
    D = inspection_report.open_inspection_report(root, "시험", data={"tab": "bill"}, on_module=lambda *a: got.append(a), store=store, account=Account())
    H = D.host
    assert D.alive()
    H.asks.put(("plan", {"a": 1}))
    H.open({"id": "round_1"})
    H.seen, H.bye = 1.0, 2.0                                  # 첫 창만 닫음
    D.root.after_cancel(D.job)
    D.watch()
    root.update()
    assert got == [("plan", {"a": 1})] and D.alive() and D.root.state() == "withdrawn"
    S = H.reps["round_1"]
    S.seen, S.bye = 1.0, 2.0
    D.root.after_cancel(D.job)
    D.watch()
    root.update()
    assert not D.alive() and S.http is None and not errs
    root.destroy()
