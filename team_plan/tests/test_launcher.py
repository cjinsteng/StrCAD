"""런처 첫 화면의 [일정관리] 카드 → 창 하나, 정기점검에서 넘어온 값 (화면이 있어야 함: 리눅스는 xvfb-run -a)"""
import pytest

tk = pytest.importorskip("tkinter")


def test_card(monkeypatch, tmp_path):
    import launcher as L
    from pc_web import door
    from pc_web.tests.fake import Account
    import team_plan
    monkeypatch.setattr(L.ACC_DB, "resume", lambda: None)
    monkeypatch.setattr(L.messagebox, "showerror", lambda *a, **k: pytest.fail(str(a)))
    monkeypatch.setattr(door, "open_window", lambda S, folder: "window")
    make = team_plan.make_host
    monkeypatch.setattr(team_plan, "make_host", lambda: make(Account("S", 1), str(tmp_path)))
    try:
        A = L.Launcher()
    except tk.TclError:
        pytest.skip("화면(DISPLAY) 없음")
    try:
        assert [h[1] for h in A._HOME] == ["일정관리", "안전진단", "정기점검", "구조검토"]
        A._home["plan"]._click()
        assert A._plan is None                                # 로그인 전에는 안 열림
        A._user, A._uinfo = "ga", {"id": "ga", "name": "가다온", "plan": "expired"}
        A._set_plan()
        assert not A._home["plan"]._locked and A._home["insp"]._locked      # 기간이 끝나도 일정은 보임
        A._home["plan"]._click()
        w = A._plan
        assert w.alive() and w.host.boot()["inbox"] is None
        A._open_module("plan", {"a": 1})
        assert A._plan is w and w.host.boot()["inbox"] == {"from": "insp", "data": {"a": 1}}
        w.close()
        A._home["plan"]._click()
        assert A._plan is not w and A._plan.alive()
        A._plan.close()
    finally:
        A.destroy()
