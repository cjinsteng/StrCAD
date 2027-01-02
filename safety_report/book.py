# -*- coding: utf-8 -*-
"""건물 하나의 보고서 = 장마다 따로 있는 파일 묶음.  과업 데이터 폴더(공유 폴더면 여러 사람이 같이 씀) 안에 저장

<과업 데이터 폴더>/report/<건물 uid>/<번호>/info.json      {"state", "note", "files": [{"v", "name", "who", "at", "why", "size"}]}
                                          /v003.hwpx      보낸 파일.  지우지 않고 판(v)을 더하므로 되돌릴 수 있음
                                          /list.json    더하고 뺀 목록 {"parts", "gone"} (없으면 parts.py 의 처음 목록.  바꾸는 것은 plan.py)
누가 수정 중인지 · 반영할 것 · 작업자 · 알림 = share.py
~/.strcad/report_work/<건물 uid>/<번호>/                   이 PC 에서 고치는 파일과 base.json (어느 판에서 시작했나)

여러 사람이 같은 장을 고쳐도 덮어쓰지 않게: [보내기] 할 때 그 사이 다른 사람이 보낸 판이 있으면 Clash
"""
import hashlib
import os
import re
import shutil
import threading
from datetime import datetime

from .hwpx_tpl import mend
from .parts import FIRST, Parts
from .share import BookError, Busy, Clash, Share, me, mutex, pc_id, read as _read, write as _write      # noqa: F401

STATES = ("작업 전", "작성 중", "완료")
WORK = os.path.join(os.path.expanduser("~"), ".strcad", "report_work")
EXTS = (".hwpx", ".hwp", ".pdf", ".xlsx", ".xls", ".docx", ".dwg", ".dxf", ".zip")


def _sum(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _safe(s):
    return re.sub(r'[\\/:*?"<>|\r\n\t]', " ", s).strip(" .") or "이름 없음"


class Book(Share):
    def __init__(self, folder, uid, task, building, who, work=None, ident=None, pc=None):
        if not re.fullmatch(r"[0-9A-Za-z_-]{1,60}", uid or ""):
            raise BookError("건물 번호가 없습니다. 과업 화면을 새로고침해 주세요")
        self.dir, self.work = os.path.join(folder, "report", uid), os.path.join(work or WORK, uid)
        self.folder, self.uid, self.me, self.pc, self.held = folder, uid, ident or me(who), pc or pc_id(), set()
        self.task, self.building, self.who, self.lk, self._list = task, building, who, threading.RLock(), (None, FIRST, [])

    # ---------------------------------------------- 장 목록
    def _load(self):
        p = os.path.join(self.dir, "list.json")
        try:
            st = os.stat(p)
            key = st.st_size, st.st_mtime_ns
        except OSError:
            key = None
        if key != self._list[0]:
            d = _read(p, {}) if key else {}
            self._list = key, Parts(d["parts"]) if d.get("parts") else FIRST, d.get("gone") or []
        return self._list

    @property
    def parts(self):
        return self._load()[1]

    @property
    def gone(self):
        """목록에서 지운 장 [[id, 묶음, 이름, 편, 번호]].  파일은 그대로 있음"""
        return self._load()[2]

    def relist(self, fn):
        """fn([Part], 지운 것) → (새 목록, 지운 것)"""
        p = os.path.join(self.dir, "list.json")
        with self.lk, mutex(p):
            L, gone = fn(list(self.parts.L), list(self.gone))
            _write(p, {"parts": [list(x) for x in L], "gone": [list(x) for x in gone]})

    # ---------------------------------------------- 자료
    def _p(self, k, *a):
        if k not in self.parts.BY and not any(x[0] == k for x in self.gone):
            raise BookError("목록에 없는 장입니다")
        return os.path.join(self.dir, k, *a)

    def info(self, k):
        d = _read(self._p(k, "info.json"), {})
        return {"state": d.get("state") if d.get("state") in STATES else STATES[0], "note": str(d.get("note") or ""), "files": d.get("files") or []}

    def path(self, k, v=None):
        """보낸 파일의 경로.  v = 판 번호 (없으면 마지막 것).  파일이 없으면 None"""
        L = self.info(k)["files"]
        f = next((x for x in L if x["v"] == v), None) if v else (L[-1] if L else None)
        return self._p(k, f"v{f['v']:03d}{os.path.splitext(f['name'])[1].lower()}") if f else None

    def file_name(self, k):
        """내보낼 때의 이름: 번호. 이름(용역명).확장자"""
        L = self.info(k)["files"]
        return _safe(f"{self.parts.BY[k].no}. {self.parts.BY[k].name}({self.task})") + (os.path.splitext(L[-1]["name"])[1].lower() if L else "")

    def view(self):
        """화면에 보낼 목록"""
        out = []
        talk = self.talks()
        for k, kind, *_ in self.parts.L:
            d = self.info(k)
            last = d["files"][-1] if d["files"] else None
            out.append({"id": k, "kind": kind, "name": self.parts.label(k), "no": self.parts.BY[k].no, "chap": self.parts.chap(k), "lock": self.lock(k), "asks": self.asks(k), "talk": [x for x in talk if x["k"] == k][::-1], "state": d["state"], "note": d["note"], "files": d["files"][::-1], "last": last, "mine": self.mine(k, last)})
        return out

    # ---------------------------------------------- 상태 · 메모
    def _change(self, k, **kw):
        with self.lk:
            with mutex(self._p(k, "info.json")):
                _write(self._p(k, "info.json"), dict(self.info(k), **kw))

    def set_state(self, k, s):
        if s not in STATES:
            raise BookError("모르는 상태입니다")
        self._change(k, state=s)

    def set_note(self, k, s):
        self._change(k, note=str(s)[:2000])

    # ---------------------------------------------- 파일
    def put(self, k, path, name, why="파일 넣기", keep=False):
        """파일을 새 판으로 저장.   keep = 상태를 그대로 (번호만 바뀐 때)"""
        ext = os.path.splitext(name)[1].lower()
        if ext not in EXTS:
            raise BookError(f"넣을 수 없는 파일입니다: {name}")
        self.guard(k)
        with self.lk:
            os.makedirs(self._p(k), exist_ok=True)
            d = self.info(k)
            v = d["files"][-1]["v"] + 1 if d["files"] else 1
            have = {int(m[1]) for m in (re.match(r"v(\d+)\.", f) for f in os.listdir(self._p(k))) if m}
            v = max([v, *(x + 1 for x in have)])
            dst = self._p(k, f"v{v:03d}{ext}")
            try:
                with open(dst, "xb") as o, open(path, "rb") as i:  # x = 다른 PC 가 같은 번호를 먼저 만들었으면 실패
                    shutil.copyfileobj(i, o, 1 << 20)
            except FileExistsError:
                raise Clash("같은 때에 다른 사람이 이 장을 보냈습니다. 새로고침한 뒤 다시 해 주세요") from None
            with mutex(self._p(k, "info.json")):
                d = self.info(k)
                d["files"].append({"v": v, "name": name, "who": self.who, "at": datetime.now().strftime("%Y-%m-%d %H:%M"), "why": why, "size": os.path.getsize(dst)})
                d["state"] = d["state"] if keep and d["state"] != STATES[0] else STATES[1]      # 새로 보냈으면 다시 볼 것이 있으므로 완료도 '작성 중'으로
                _write(self._p(k, "info.json"), d)
            return v

    def back(self, k, v):
        """예전 판으로 되돌리기 = 그 판을 새 판으로 한 번 더 저장"""
        p, f = self.path(k, v), next((x for x in self.info(k)["files"] if x["v"] == v), None)
        if not p or not f or not os.path.isfile(p):
            raise BookError("그 파일이 없습니다")
        return self.put(k, p, f["name"], f"{v}번째 파일로 되돌림")

    # ---------------------------------------------- 이 PC 에서 고치기
    def _w(self, k):
        d = os.path.join(self.work, k)
        b = _read(os.path.join(d, "base.json"), None)
        p = os.path.join(d, b["name"]) if b else None
        return d, b, p if p and os.path.isfile(p) else None

    def mine(self, k, last=None):
        """이 PC 의 고치는 파일: "" 없음 · "same" 고친 것 없음 · "edit" 보내지 않은 것이 있음"""
        _, b, p = self._w(k)
        if not p:
            return ""
        st = os.stat(p)
        if [st.st_size, st.st_mtime_ns] == b.get("stat"):
            return "same"
        return "edit" if _sum(p) != b["sum"] else "same"

    def newer(self, k):
        """이 PC 의 파일보다 나중에 온 판 (없으면 None)"""
        L, (_, b, p) = self.info(k)["files"], self._w(k)
        return L[-1] if p and L and L[-1]["v"] != b["v"] else None

    def open(self, k):
        """고칠 파일을 이 PC 에 준비 → 경로.  보내지 않은 것이 있으면 그 파일 그대로"""
        with self.lk:
            src, L = self.path(k), self.info(k)["files"]
            d, b, p = self._w(k)
            if p and (self.mine(k) == "edit" or (L and b["v"] == L[-1]["v"])):
                mend(p)
                return p
            if not src:
                raise BookError("아직 파일이 없습니다. [파일 넣기]로 먼저 넣어 주세요")
            os.makedirs(d, exist_ok=True)
            if p:
                try:
                    os.remove(p)
                except OSError:
                    raise BookError("한글에서 열려 있는 예전 파일을 닫고 다시 눌러 주세요") from None
            name = self.file_name(k)
            p = os.path.join(d, name)
            shutil.copyfile(src, p)
            mend(p)
            self._base(d, p, L[-1]["v"])
            if self.info(k)["state"] == STATES[0]:
                self.set_state(k, STATES[1])
            return p

    @staticmethod
    def _base(d, p, v):
        st = os.stat(p)
        _write(os.path.join(d, "base.json"), {"v": v, "name": os.path.basename(p), "sum": _sum(p), "stat": [st.st_size, st.st_mtime_ns]})

    def send(self, k, force=False):
        """이 PC 에서 고친 파일을 보냄 → 판 번호"""
        with self.lk:
            d, b, p = self._w(k)
            if not p:
                raise BookError("먼저 [열기]로 파일을 열어 고쳐 주세요")
            self.guard(k)
            if self.mine(k) != "edit":
                raise BookError("고친 것이 없습니다. 한글에서 저장했는지 확인해 주세요")
            L = self.info(k)["files"]
            if L and L[-1]["v"] != b["v"] and not force:
                raise Clash(f"{L[-1]['who']} 님이 {L[-1]['at']} 에 이 장을 먼저 보냈습니다")
            try:
                v = self.put(k, p, b["name"], "고쳐서 보냄")
            except PermissionError:
                raise BookError("파일이 한글에서 열려 있습니다. 저장하고 닫은 뒤 다시 보내 주세요") from None
            self._base(d, p, v)
            return v

    def drop(self, k):
        """이 PC 에서 고치던 것을 버리고 보낸 파일을 다시 받음"""
        with self.lk:
            d, _, p = self._w(k)
            if p:
                try:
                    os.remove(p)
                except OSError:
                    raise BookError("한글에서 열려 있는 파일을 닫고 다시 눌러 주세요") from None
            return self.open(k)
