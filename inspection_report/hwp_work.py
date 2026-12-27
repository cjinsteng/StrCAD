# -*- coding: utf-8 -*-
"""한글에서 마무리 — 최종본 파일 · 끼워 넣을 조각 · 바뀐 항목 · 한글 프로그램 부리기.  화면은 hwp_side.py

[한글에서 마무리]를 누른 뒤에는 <회차 폴더>/hwp/최종본.hwpx 가 원본. 어플이나 마무리 화면에서 바뀐 것은 덮어쓰지 않고 '바뀐 항목'으로 알려 줌
    hwp/base.json = 그 파일에 이미 들어 있는 내용 {조각 id: {n 이름, g 묶음, x 글, s 표시}}     hwp/old/<때>.hwpx = 고치기 전 파일 (KEEP 개까지)
조각(pieces) = 한글의 커서 자리에 넣을 수 있는 것 {id, g 묶음, n 이름, x 글, pic 사진, blocks report.py 덩어리}
"""
import hashlib
import json
import os
import re
import shutil
from datetime import datetime

from . import content as CT
from . import out_doc
from .draft import DraftError, _write
from .report import PH, photos, table, ymd

GROUPS = ("사진", "점검 항목", "결론", "표", "정보")
KEEP = 20


def _sha(R, f):
    """사진 내용의 지문 (어플에서 다시 받으면 파일 이름이 바뀔 수 있어 내용으로 견줌)"""
    c = R.__dict__.setdefault("_sha", {})
    if f not in c:
        with open(R.file(f), "rb") as i:
            c[f] = hashlib.sha1(i.read()).hexdigest()[:12]
    return c[f]


def pieces(R, M=None):
    """지금 내용에서 만든 조각들"""
    d, M, out, had = R.d, M or CT.model(R), [], {}

    def add(g, k, n, x="", **o):
        had[k] = had.get(k, 0) + 1
        out.append(dict({"id": k if had[k] == 1 else f"{k}#{had[k]}", "g": g, "n": n, "x": x, "s": x, "pic": None, "blocks": None}, **o))

    def pic(where, cap, f, bad=False):
        p = R.pic(f)
        if p:
            add("사진", f"p:{where}:{_sha(R, f)}", cap, cap, pic=p, bad=bad, s="")
    # 사진
    for k, n in (("x-map", "점검대상물 위치도"), ("x-view", "점검대상물 전경사진")):
        for f in d["put"].get(k, [])[:1]:
            pic(k, n, f)
    for c in d["checks"]:
        r = d["rate"].get(c["id"]) or ""
        for i, f in enumerate(CT.shots(R, c["id"]) if r != "해당 없음" else []):
            pic(c["id"], f"사진 {c['no']}{f'-{i}' if i else ''}. {c['n']}" + (f" ({r})" if r and not i else ""), f, r == "보완")
    for i, o in enumerate((d.get("prev") or {"list": []})["list"]):
        pic("old-" + o["id"], f"{i + 1}. {o['n']} (지난)", o["before"])
    for i, f in enumerate(R.left()):
        pic("left", f"넣지 않은 사진 {i + 1}", f)
    # 점검 항목 · 결론
    for c in d["checks"]:
        r, t = d["rate"].get(c["id"]) or "", CT.text(R, c)
        fix = (d["fixes"].get(c["id"]) or c["fix"]) if r == "보완" else ""
        rows = [[str(c["no"]), c["n"], t, {"x": r, "s": "bad" if r == "보완" else "tc"}]]
        add("점검 항목", "i:" + c["id"], f"{c['no']}. {c['n']}" + (f" ({r})" if r else ""), t, s="\n".join((r, t, fix)),
            blocks=[table([11, 54, 85, 20], ["번호", "점검 항목", "조사 결과", "평가"], rows, ["tc"])])
    for k in ["all"] + [s["id"] for s in d["secs"]] + ["care"]:
        add("결론", "c:" + k, CT.con_name(R, k), CT.con(R, k))
    # 표: 보고서에 나오는 표 (사진 칸 · 목차 · 결론 칸은 빼고). 이름 = 바로 위 제목
    name = ""
    for b in M["blocks"]:
        if b["k"] == "p" and b["s"] in ("h1", "h2", "h3"):
            name = b["x"]
        if b["k"] != "t" or not b.get("line") or not name:
            continue
        rows, go = b["rows"], str(b["rows"][-1].get("go") or "")
        if go.startswith("c:") or any(r.get("fx") or any(c.get("img") or "h" in c and c.get("s") == "ph" for c in r["c"]) for r in rows):
            continue
        n = name + (f" · {rows[0]['c'][1]['x']}" if go.startswith("a:") else "")
        t = "\n".join(" | ".join(c["x"] for c in r["c"]) for r in rows)
        add("표", "t:" + re.sub(r"^(\d+\.\d+|부록 \d+) ", "", name) + (":" + go if go.startswith("a:") else ""), n, t, blocks=[b])
    # 여러 곳에 나오는 짧은 글
    rep, inf = d["report"], d["inf"]
    for k, n, v in (("site", "용역(현장) 이름", rep["site"]), ("con", "시공자", rep["con"]), ("obj", "점검 대상", rep["obj"]), ("r", "회차", rep["r"]), ("act", "점검일", rep["act"] and ymd(rep["act"])),
                    ("date", "제출일", inf.get("date") and ymd(inf["date"])), ("org", "점검기관", rep["org"]), ("lead", "책임기술자", rep["lead"])):
        add("정보", "n:" + k, n, v or "")
    return out


def photo_blocks(L):
    """사진 조각들 → 설명이 붙은 사진 표 (두 장씩, 홀수면 마지막 줄 석 장)"""
    B = photos([{"img": p["pic"], "cap": p["n"], "bad": p.get("bad")} for p in L])
    for b in B:
        for r in b.get("rows", ()):
            for c in r["c"]:
                if r.get("fx"):
                    c["h"] = PH[r["fx"]][1]
    return B


def write_part(blocks, path):
    """덩어리들 → 한글에 끼워 넣을 작은 .hwpx"""
    imgs = {id(c["img"]): c["img"] for b in blocks for r in b.get("rows", ()) for c in r["c"] if c.get("img")}
    out_doc.hwpx({"title": "", "pages": [blocks], "imgs": list(imgs.values())}, path, part=True)


# ------------------------------------------------------------------ 최종본 파일
class Work:
    def __init__(self, R):
        self.R = R
        self.dir = os.path.join(R.folder, "hwp")
        self.file = os.path.join(self.dir, "최종본.hwpx")
        self._base = os.path.join(self.dir, "base.json")

    def exists(self):
        return os.path.exists(self.file)

    def tmp(self, name):
        return os.path.join(self.dir, name)

    def base(self):
        try:
            with open(self._base, encoding="utf-8") as f:
                b = json.load(f)
            return b if isinstance(b, dict) else {}
        except (OSError, ValueError):
            return {}

    @staticmethod
    def _keep(p):
        return {k: p[k] for k in ("n", "g", "x", "s")}

    def make(self):
        """지금 내용으로 최종본을 새로 만듦 (있던 것은 old 에 남김)"""
        os.makedirs(self.dir, exist_ok=True)
        M = CT.model(self.R)
        t = self.tmp("new.hwpx")
        out_doc.hwpx(M, t)
        self.backup()
        os.replace(t, self.file)
        _write(self._base, {p["id"]: self._keep(p) for p in pieces(self.R, M)})

    def backup(self):
        """고치기 전 파일을 남김. 마지막에 남긴 것과 같으면 그대로"""
        if not self.exists():
            return
        L, old = self.olds(), os.path.join(self.dir, "old")
        with open(self.file, "rb") as f:
            b = f.read()
        if L:
            with open(os.path.join(old, L[0][0]), "rb") as f:
                if f.read() == b:
                    return
        os.makedirs(old, exist_ok=True)
        shutil.copy2(self.file, os.path.join(old, f"{datetime.now():%Y%m%d-%H%M%S-%f}.hwpx"))
        for n, _ in self.olds()[KEEP:]:
            os.remove(os.path.join(old, n))

    def olds(self):
        """[(파일 이름, 남긴 때)] 새 것부터"""
        out = []
        for n in os.listdir(os.path.join(self.dir, "old")) if os.path.isdir(os.path.join(self.dir, "old")) else []:
            m = re.fullmatch(r"(\d{8}-\d{6})-\d{6}\.hwpx", n)
            if m:
                out.append((n, datetime.strptime(m[1], "%Y%m%d-%H%M%S").strftime("%Y-%m-%d %H:%M:%S")))
        return sorted(out, reverse=True)

    def restore(self, name):
        """예전 파일을 최종본으로 (지금 것도 old 에 남김). 한글에서 닫은 뒤에 부름"""
        t = self.tmp("new.hwpx")
        shutil.copyfile(os.path.join(self.dir, "old", name), t)
        self.backup()
        os.replace(t, self.file)

    def changes(self, P):
        """최종본에 넣은 뒤로 달라진 것 [(종류, 조각, 예전 {n, g, x, s} 또는 None)]     종류 = 새로 생김 · 바뀜 · 없어짐"""
        B, out, now = self.base(), [], set()
        for p in P:
            now.add(p["id"])
            o = B.get(p["id"])
            if o is None:
                if not p["id"].startswith("p:left:"):         # 아직 자리를 안 정한 사진은 알리지 않음
                    out.append(("새로 생김", p, None))
            elif o["s"] != p["s"]:
                out.append(("바뀜", p, o))
        out += [("없어짐", dict(o, id=k, pic=None, blocks=None), o) for k, o in B.items() if k not in now and not k.startswith("p:left:")]
        return out

    def seen(self, L):
        """바뀐 항목을 한글에 반영했음 → 목록에서 뺌.  L = changes() 의 줄들"""
        B = self.base()
        for kind, p, _ in L:
            if kind == "없어짐":
                B.pop(p["id"], None)
            else:
                B[p["id"]] = self._keep(p)
        _write(self._base, B)


# ------------------------------------------------------------------ 한글 프로그램 (윈도우 + 한글 설치)
class HwpError(DraftError):
    """화면에 그대로 보여 주는 글"""


class Hangul:
    """한글 창 하나.  명령 이름은 한글 오토메이션의 것 (InsertFile · InsertText · RepeatFind · FileSaveAs_S)"""
    def __init__(self, visible=True):
        from cad_analysis.common import hwp
        try:
            self.h, self.sec = hwp.open_hwp(visible)
        except RuntimeError as e:
            raise HwpError(str(e)) from None
        self.doc = self.hwnd = None

    def _do(self, what, fn):
        try:
            ok = fn()
        except Exception as e:  # noqa: BLE001 — COM 오류는 종류가 여럿
            raise HwpError(f"{what}\n한글에 열려 있는 창(대화 상자)이 있으면 닫고 다시 해 주세요.\n({e})") from None
        if not ok:
            raise HwpError(what)
        return ok

    def open(self, path):
        def go():
            if not self.h.Open(os.path.abspath(path), "HWPX", "lock:false;forceopen:true"):
                return False
            self.doc = self.h.XHwpDocuments.Active_XHwpDocument
            return True
        self._do("한글에서 최종본을 열지 못했습니다. 한글 창에 접근을 허용할지 묻는 글이 있으면 [모두 허용]을 눌러 주세요.", go)
        try:
            self.hwnd = int(self.h.XHwpWindows.Active_XHwpWindow.WindowHandle)
        except Exception:  # noqa: BLE001 — 창 번호를 몰라도 나머지는 됨
            self.hwnd = None

    def alive(self):
        """한글 창이 아직 있는가 (한글에 묻지 않고 윈도우에 물음 → 한글이 바빠도 멈추지 않음)"""
        if not self.hwnd or os.name != "nt":
            return True
        import ctypes
        return bool(ctypes.windll.user32.IsWindow(ctypes.c_void_p(self.hwnd)))

    def place(self, x, y, w, h):
        """한글 창의 자리"""
        if self.hwnd and os.name == "nt":
            import ctypes
            u, hw = ctypes.windll.user32, ctypes.c_void_p(self.hwnd)
            u.ShowWindow(hw, 9)                               # 최대화를 풂 (SW_RESTORE)
            u.MoveWindow(hw, int(x), int(y), int(w), int(h), True)

    def front(self):
        if self.hwnd and os.name == "nt":
            import ctypes
            ctypes.windll.user32.SetForegroundWindow(ctypes.c_void_p(self.hwnd))

    def _act(self, name, pset, **kw):
        ps = getattr(self.h.HParameterSet, pset)
        self.h.HAction.GetDefault(name, ps.HSet)
        for k, v in kw.items():
            setattr(ps, k, v)
        return self.h.HAction.Execute(name, ps.HSet)

    def in_table(self):
        """커서가 표 안에 있는가"""
        try:
            c = self.h.ParentCtrl
            return c is not None and str(c.CtrlID).strip() == "tbl"
        except Exception:  # noqa: BLE001 — 본문이면 ParentCtrl 이 없음
            return False

    def text(self, t):
        self._do("글을 넣지 못했습니다.", lambda: self._act("InsertText", "HInsertText", Text=re.sub(r"\r?\n", "\r\n", t)))

    def part(self, path):
        """커서가 있는 문단 아래에 작은 .hwpx 를 끼워 넣음"""
        if self.in_table():
            raise HwpError("커서가 표 안에 있습니다. 표 밖의 본문을 누른 뒤 다시 넣어 주세요.")

        def go():
            self.h.HAction.Run("MoveParaEnd")
            self.h.HAction.Run("BreakPara")
            return self._act("InsertFile", "HInsertFile", filename=os.path.abspath(path), KeepSection=0, KeepCharshape=1, KeepParashape=1, KeepStyle=0)
        self._do("한글에 넣지 못했습니다.", go)

    def picture(self, path):
        """표의 칸 안에 사진을 칸 크기에 맞춰 (비율 그대로)"""
        self._do("사진을 넣지 못했습니다.", lambda: self.h.InsertPicture(os.path.abspath(path), True, 3, False, False, 0, 0, 0) is not None)

    def find(self, t):
        """글을 찾아 그 자리로 (문서 끝까지 없으면 처음부터).  찾으면 True"""
        t = next((x.strip() for x in t.splitlines() if x.strip()), "")[:40].strip()
        if not t:
            return False
        try:
            ok = self._act("RepeatFind", "HFindReplace", FindString=t, Direction=self.h.FindDir("AllDoc"), IgnoreMessage=1, MatchCase=1, FindRegExp=0, WholeWordOnly=0,
                           UseWildCards=0, SeveralWords=0, AllWordForms=0, FindJaso=0, FindType=1)
        except Exception as e:  # noqa: BLE001
            raise HwpError(f"한글에서 찾지 못했습니다. 한글에 열려 있는 창(대화 상자)이 있으면 닫고 다시 해 주세요.\n({e})") from None
        return bool(ok)

    def _ours(self):
        """한글에 다른 문서를 함께 열어 두었어도 최종본을 앞으로"""
        self.doc.SetActive_XHwpDocument()

    def save(self, path):
        def go():
            self._ours()
            return self.h.SaveAs(os.path.abspath(path), "HWPX", "lock:false") and os.path.exists(path)
        self._do("한글에서 저장하지 못했습니다.", go)

    def save_hwp(self, path, back):
        """예전 형식(.hwp)으로 하나 더 저장하고, 고치던 파일(back)로 돌아옴"""
        def go():
            self._ours()
            ok = self.h.SaveAs(os.path.abspath(path), "HWP", "lock:false")
            return self.h.SaveAs(os.path.abspath(back), "HWPX", "lock:false") and ok and os.path.exists(path)
        self._do("한글 파일(.hwp)로 저장하지 못했습니다.", go)

    def pdf(self, path):
        def go():
            self._ours()
            if os.path.exists(path):
                os.remove(path)
            self._act("FileSaveAs_S", "HFileOpenSave", filename=os.path.abspath(path), Format="PDF", Attributes=0)
            return os.path.exists(path) and os.path.getsize(path) > 0
        self._do("한글에서 PDF로 저장하지 못했습니다. 한글의 [파일] › [PDF로 저장하기]를 써 주세요.", go)

    def close_doc(self):
        """저장한 최종본을 닫음 (한글은 켜 둠)"""
        def go():
            self._ours()
            self.h.Clear(1)
            return True
        self._do("한글에서 최종본을 닫지 못했습니다.", go)

    def quit(self):
        """저장한 뒤에 부름. 함께 열어 둔 다른 문서가 있으면 최종본만 닫고 한글은 그대로 둠"""
        try:
            if self.h.XHwpDocuments.Count > 1:
                self._ours()
                self.doc.Close(False)
                return
            self.h.Clear(1)
            self.h.Quit()
        except Exception:  # noqa: BLE001 — 이미 닫힌 한글
            pass
