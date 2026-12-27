"""화면: 받기 → 고치기 → 저장 → 되돌리기 → 내보내기"""
import os
import time

import pytest

from .test_draft import jpg, make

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
    for f in ("askyesno", "showinfo", "showwarning", "showerror"):
        monkeypatch.setattr(A.messagebox, f, lambda *a, _f=f, **k: _f == "askyesno" and "열까요" not in a[1])
    x = A.App(root, "시험", store)
    x.A = A
    yield x
    root.destroy()
    assert not errs, errs


def test_all(app, store, tmp_path, monkeypatch):
    app.page.receive(str(make(tmp_path / "a.zip", prev={"r": "지난", "act": "", "list": [{"id": "a", "n": "항목a", "was": "벌어짐", "fix": "", "before": "photos/002.jpg"}]})))
    p = app.page
    app.root.update()
    assert p.shown and p.miss.size() == len(p.miss_go) > 5
    for g in p.order() + ["i:info", "i:org", "i:men", "i:refs", "i:sheet", "x-map", "x-view", "old-a", "a:b"]:      # 모든 입력칸이 열림
        p.jump(g)
        app.root.update()
    # 보완할 내용을 고치면 조사 결과의 자동 글이 따라 바뀌고, 저장됨
    p.jump("b")
    ent = [w for w in p.side.body.winfo_children() if isinstance(w, tk.Entry)][0]
    ent.delete(0, "end")
    ent.insert(0, "볼트 풀림")
    app.root.update()
    ta = [w for w in p.side.body.winfo_children() if isinstance(w, tk.Text)][0]
    assert ta.get("1.0", "end-1c") == "볼트 풀림. 보완이 필요함" and p.R.d["my"] == {}
    ta.insert("end", "!")
    app.root.update()
    p.flush()
    assert store.open("round_1").d["my"] == {"b": "볼트 풀림. 보완이 필요함!"}
    # 기술진 순서를 바꿔도 자격이 사람을 따라감
    p.R.d["inf"]["licAu"] = "기사1"
    p.R.d["report"]["men"][1]["lic"] = "기사2"
    p.men_first(1)
    assert [(m["n"], m["lic"]) for m in p.R.d["report"]["men"]] == [("김가온", "기사2"), ("이나래", "기사1")] and p.R.d["inf"]["licAu"] == "기사2"
    p.flush()
    p.undo()
    assert p.R.d["report"]["men"][0]["n"] == "이나래"
    # 사진 넣기
    (tmp_path / "m.jpg").write_bytes(jpg())
    monkeypatch.setattr(app.A.filedialog, "askopenfilename", lambda **k: str(tmp_path / "m.jpg"))
    p.jump("x-map")
    [b for r in p.side.body.winfo_children() for b in r.winfo_children() if b.winfo_class() == "TButton" and b.cget("text") == "PC에서 넣기"][0].invoke()
    p.flush()
    assert len(p.R.d["put"]["x-map"]) == 1 and "x-map" not in p.miss_go
    # 완료 → 고치면 다시 작성 중
    p.toggle_done()
    assert store.open("round_1").d["state"] == "완료"
    p.changed()
    p.flush()
    assert store.open("round_1").d["state"] == "작성 중"
    for ext in ("hwpx", "docx", "pdf"):
        f = str(tmp_path / f"out.{ext}")
        p.export(ext, f)
        t = time.time()
        while p.busy and time.time() - t < 20:
            app.root.update()
            time.sleep(0.02)
        assert os.path.getsize(f) > 3000 and not os.path.exists(f + ".tmp")
    p.to_list()
    app.root.update()
    assert app.page.tv.get_children() == ("round_1",)
