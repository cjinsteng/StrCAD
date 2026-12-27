"""한글에서 마무리: 조각 · 최종본 파일 · 바뀐 항목 · 도우미 창 (한글 프로그램은 흉내 낸 것)"""
import os
import xml.dom.minidom
import zipfile

import pytest

from inspection_report import content as CT
from inspection_report import hwp_work as HW
from inspection_report.draft import read_zip

from .test_draft import make
from .test_gui import app  # noqa: F401


@pytest.fixture()
def R(store, tmp_path):
    return store.install(*read_zip(make(tmp_path / "a.zip")))


def ids(L):
    return {(k, p["id"].split(":")[0], p["n"]) for k, p, _ in L}


def test_pieces(R, tmp_path):
    P = {p["id"]: p for p in HW.pieces(R)}
    assert len(P) == len(HW.pieces(R)) and {p["g"] for p in P.values()} == set(HW.GROUPS)
    assert P["i:b"]["x"] == "벌어짐. 보완이 필요함" and P["c:all"]["x"] == CT.con(R, "all") and P["n:act"]["x"] == "2026. 12. 12."
    names = [p["n"] for p in P.values() if p["g"] == "표"]
    assert "분야별 결과" in names and "보완이 필요한 사항" in names and "철근탐사" in names and "참여기술진 명단" in names and "목차" not in names
    # 조각 파일: 쪽 번호 · 표지 숨김이 없고, 사진이 들어 있음
    f = str(tmp_path / "p.hwpx")
    HW.write_part(HW.photo_blocks([p for p in P.values() if p["pic"]] * 2), f)
    with zipfile.ZipFile(f) as z:
        s = z.read("Contents/section0.xml").decode()
        xml.dom.minidom.parseString(s)
        assert "pageHiding" not in s and "pageNum " not in s and s.count("<hp:pic ") == 4 and sum(n.startswith("BinData/") for n in z.namelist()) == 2


def test_changes(R, store, tmp_path):
    W = HW.Work(R)
    W.make()
    assert W.exists() and not W.changes(HW.pieces(R)) and not W.olds()
    R.d["note"]["b"] = "볼트 풀림"
    R.d["rate"]["a"] = "보완"
    R.d["put"]["b"] = ["photos/002.jpg"]
    L = W.changes(HW.pieces(R))
    assert {("바뀜", "i", "2. 항목b (보완)"), ("바뀜", "i", "1. 항목a (보완)"), ("바뀜", "c", "종합결론"), ("바뀜", "t", "분야별 결과"), ("새로 생김", "p", "사진 2. 항목b (보완)")} <= ids(L)
    assert next(o for k, p, o in L if p["id"] == "i:b")["x"] == "벌어짐. 보완이 필요함"
    W.seen(L)
    assert not W.changes(HW.pieces(R))
    R.d["put"]["b"] = []
    assert ("없어짐", "p", "사진 2. 항목b (보완)") in ids(W.changes(HW.pieces(R)))
    # 어플에서 다시 받아도 최종본과 '들어 있는 내용'이 따라옴.  사진은 파일 이름이 바뀌어도 내용이 같으면 그대로
    R.save()
    with open(W.file, "ab") as f:
        f.write(b"edited")
    z = make(tmp_path / "b.zip", photos=[{"file": "photos/007.jpg"}], put={"a": ["photos/007.jpg"]}, note={"b": "볼트 풀림"}, rate={"a": "보완", "b": "보완"})
    W2 = HW.Work(store.install(*read_zip(z)))
    with open(W2.file, "rb") as f:
        assert f.read().endswith(b"edited")
    assert not [x for x in W2.changes(HW.pieces(W2.R)) if x[1]["id"].startswith("p:a:")]


def test_olds(R):
    W = HW.Work(R)
    W.make()
    for i in range(HW.KEEP + 3):
        with open(W.file, "wb") as f:
            f.write(b"%d" % i)
        W.backup()
        W.backup()                                            # 같은 내용은 한 번만
    L = W.olds()
    assert len(L) == HW.KEEP
    with open(W.file, "wb") as f:
        f.write(b"now")
    W.restore(L[1][0])
    with open(W.file, "rb") as f:
        assert f.read() == b"%d" % (HW.KEEP + 1)
    with open(W.tmp("old/" + W.olds()[0][0]), "rb") as f:
        assert f.read() == b"now"


# ------------------------------------------------------------------ 흉내 낸 한글
class Obj:
    HSet = "set"

    def __init__(self, **kw):
        self.__dict__.update(kw)


class FakeHwp:
    """부른 명령을 log 에 적음"""
    def __init__(self):
        self.log, self.cell, self.found, self.fail = [], False, True, ""
        doc = Obj(SetActive_XHwpDocument=lambda: None, Close=lambda x: self.log.append(("Close",)))
        self.XHwpDocuments = Obj(Active_XHwpDocument=doc, Count=1)
        self.XHwpWindows = Obj(Active_XHwpWindow=Obj(WindowHandle=7))
        self.HParameterSet = Obj(HInsertText=Obj(), HInsertFile=Obj(), HFindReplace=Obj(), HFileOpenSave=Obj())
        self.HAction = Obj(GetDefault=lambda *a: True, Run=lambda n: self.log.append((n,)), Execute=self.execute)

    @property
    def ParentCtrl(self):
        return Obj(CtrlID="tbl") if self.cell else None

    def execute(self, name, _):
        if name == self.fail:
            raise RuntimeError("COM")
        p = {"InsertText": "HInsertText", "InsertFile": "HInsertFile", "RepeatFind": "HFindReplace", "FileSaveAs_S": "HFileOpenSave"}[name]
        a = dict(getattr(self.HParameterSet, p).__dict__)
        if name == "InsertFile":
            with zipfile.ZipFile(a["filename"]) as z:
                a["xml"] = z.read("Contents/section0.xml").decode()
        if name == "FileSaveAs_S":
            with open(a["filename"], "wb") as f:
                f.write(b"%PDF")
        self.log.append((name, a))
        return self.found if name == "RepeatFind" else True

    def FindDir(self, x):
        return x

    def Open(self, path, *a):
        self.log.append(("Open", path) + a)
        return os.path.exists(path)

    def SaveAs(self, path, fmt, arg):
        self.log.append(("SaveAs", path, fmt))
        if not os.path.exists(path):
            with open(path, "wb") as f:
                f.write(b"x")
        return True

    def InsertPicture(self, path, *a):
        self.log.append(("InsertPicture", os.path.getsize(path)) + a)
        return Obj()

    def Clear(self, _):
        self.log.append(("Clear",))

    def Quit(self):
        self.log.append(("Quit",))


@pytest.fixture()
def fake(monkeypatch):
    from cad_analysis.common import hwp
    h = FakeHwp()
    monkeypatch.setattr(hwp, "open_hwp", lambda visible=False, log=print: (h, True))
    return h


def test_side(app, fake, R, tmp_path, monkeypatch):  # noqa: F811
    A = app.A
    monkeypatch.setattr(A.messagebox, "askyesnocancel", lambda *a, **k: True)
    app.open("round_1")
    p = app.page
    p.in_hangul()
    app.root.update()
    s, h = p.side_win, fake
    assert h.log[0][:3] == ("Open", os.path.abspath(s.W.file), "HWPX")

    def pick(g, *want):
        s.g.set(g)
        s.load()
        s.tv.selection_set([x["id"] for x in s.P if x["g"] == g and x["n"] in want])
        s.update()
    # 결론 = 글
    pick("결론", "종합결론")
    s.put("text")
    assert h.log[-1][0] == "InsertText" and h.log[-1][1]["Text"] == CT.con(R, "all").replace("\n", "\r\n")
    # 표 · 사진 = 작은 한글 파일
    pick("표", "분야별 결과")
    s.put("part")
    assert [x[0] for x in h.log[-3:]] == ["MoveParaEnd", "BreakPara", "InsertFile"] and "해당 없음" in h.log[-1][1]["xml"] and h.log[-1][1]["KeepSection"] == 0
    pick("사진", "사진 1. 항목a (양호)", "넣지 않은 사진 1")
    s.put("part")
    assert h.log[-1][1]["xml"].count("<hp:pic ") == 2 and not os.path.exists(s.W.tmp("part.hwpx"))
    # 표 안: 사진은 칸에 맞춰 한 장, 표는 거절
    h.cell = True
    n = len(h.log)
    s.put("part")
    assert len(h.log) == n
    pick("사진", "사진 1. 항목a (양호)")
    s.put("part")
    assert h.log[-1][0] == "InsertPicture" and h.log[-1][3] == 3
    pick("표", "분야별 결과")
    n = len(h.log)
    s.put("part")
    assert len(h.log) == n
    h.cell = False
    # 마무리 화면에서 고치면 바뀐 항목에 나오고, 찾기는 예전 글로
    p.R.d["note"]["b"] = "볼트 풀림"
    p.changed()
    p.flush()
    s.cv.selection_set("i:b")
    s.update()
    assert "볼트 풀림" in s.old.cget("text") and "벌어짐" in s.old.cget("text")
    s.goto()
    assert h.log[-1][0] == "RepeatFind" and h.log[-1][1]["FindString"] == "벌어짐. 보완이 필요함"
    k = len(s.C)
    s.put_change()
    assert h.log[-1][1]["Text"] == "볼트 풀림. 보완이 필요함" and len(s.C) == k - 1
    # 한글이 안 들으면 바뀐 항목에 그대로 남음
    h.fail = "InsertText"
    s.cv.selection_set("c:body")
    s.put_change()
    assert "c:body" in s.cv.get_children()
    h.fail = ""
    # 내보내기
    assert s.to_pdf(str(tmp_path / "o.pdf")) and (tmp_path / "o.pdf").read_bytes() == b"%PDF"
    assert s.to_hwp(str(tmp_path / "o.hwp")) and [x[2] for x in h.log[-2:]] == ["HWP", "HWPX"] and s.to_hwp(str(tmp_path / "o.hwpx"))
    assert (tmp_path / "o.hwpx").read_bytes() == open(s.W.file, "rb").read()
    # 되돌리기 → 마치기
    with open(s.W.file, "ab") as f:
        f.write(b"!")
    s.W.backup()
    s._back(s.W.olds()[0][0])
    assert h.log[-1][0] == "Open"
    assert s.finish() and h.log[-1] == ("Quit",) and p.side_win is None
    # 다시 열면 이어서.  한글을 먼저 닫으면 도우미도 닫힘
    b = open(p.R.folder + "/hwp/최종본.hwpx", "rb").read()
    p.in_hangul()
    assert open(p.side_win.W.file, "rb").read() == b and p.side_win.C
    monkeypatch.setattr(p.side_win.han, "alive", lambda: False)
    p.side_win._watch()
    assert p.side_win is None
    # 최종본이 있으면 [한글] · [PDF]는 그것으로
    p.export("hwpx", str(tmp_path / "f.hwpx"))
    p.export("pdf", str(tmp_path / "f.pdf"))
    assert (tmp_path / "f.hwpx").read_bytes() == b and (tmp_path / "f.pdf").exists() and h.log[-1] == ("Quit",)


def test_no_hangul(app, R, monkeypatch):  # noqa: F811
    """한글이 없는 PC: 알려 주기만 하고 아무 파일도 만들지 않음"""
    seen = []
    monkeypatch.setattr(app.A.messagebox, "showerror", lambda t, m, **k: seen.append(m))
    app.open("round_1")
    app.page.in_hangul()
    assert "한글" in seen[0] and not HW.Work(app.page.R).exists() and app.page.side_win is None
