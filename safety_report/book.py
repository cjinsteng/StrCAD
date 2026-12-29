# -*- coding: utf-8 -*-
"""건물 하나의 보고서 = 장마다 따로 있는 파일 묶음.  과업 데이터 폴더(공유 폴더면 여러 사람이 같이 씀) 안에 저장

<과업 데이터 폴더>/report/<건물 uid>/<번호>/info.json      {"state", "note", "files": [{"v", "name", "who", "at", "why", "size"}]}
                                          /v003.hwpx      보낸 파일.  지우지 않고 판(v)을 더하므로 되돌릴 수 있음
~/.strcad/report_work/<건물 uid>/<번호>/                   이 PC 에서 고치는 파일과 base.json (어느 판에서 시작했나)

여러 사람이 같은 장을 고쳐도 덮어쓰지 않게: [보내기] 할 때 그 사이 다른 사람이 보낸 판이 있으면 Clash
"""
import hashlib
import json
import os
import re
import shutil
import threading
import time
from datetime import datetime

from .hwpx_tpl import mend
from .parts import IDS, PARTS, label

STATES = ("작업 전", "작성 중", "완료")
WORK = os.path.join(os.path.expanduser("~"), ".strcad", "report_work")
EXTS = (".hwpx", ".hwp", ".pdf", ".xlsx", ".xls", ".docx", ".dwg", ".dxf", ".zip")


class BookError(Exception):
    """화면에 그대로 보여 줄 글"""


class Clash(BookError):
    """내가 고치는 동안 다른 사람이 먼저 보냄"""


def _read(path, d):
    for i in range(3):                                             # 공유 폴더에서 다른 PC 가 바꾸는 순간을 넘김
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return d
        except (OSError, ValueError) as e:
            if i == 2:
                raise BookError(f"자료를 읽지 못했습니다. 잠시 뒤 다시 해 주세요. ({os.path.basename(os.path.dirname(path))}: {e})") from e
            time.sleep(.15)


def _write(path, v):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(v, f, ensure_ascii=False, indent=1)
    for i in range(5):
        try:
            return os.replace(tmp, path)
        except PermissionError:                                    # 윈도우: 다른 PC 가 읽는 중
            if i == 4:
                os.remove(tmp)
                raise
            time.sleep(.2)


def _sum(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _safe(s):
    return re.sub(r'[\\/:*?"<>|\r\n\t]', " ", s).strip(" .") or "이름 없음"


class Book:
    def __init__(self, folder, uid, task, building, who, work=None):
        if not re.fullmatch(r"[0-9A-Za-z_-]{1,60}", uid or ""):
            raise BookError("건물 번호가 없습니다. 과업 화면을 새로고침해 주세요")
        self.dir, self.work = os.path.join(folder, "report", uid), os.path.join(work or WORK, uid)
        self.task, self.building, self.who, self.lock = task, building, who, threading.RLock()

    # ---------------------------------------------- 자료
    def _p(self, k, *a):
        if k not in IDS:
            raise BookError("모르는 장입니다")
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
        return _safe(f"{k}. {next(p[2] for p in PARTS if p[0] == k)}({self.task})") + (os.path.splitext(L[-1]["name"])[1].lower() if L else "")

    def view(self):
        """화면에 보낼 목록"""
        out = []
        for k, kind, _, _ in PARTS:
            d = self.info(k)
            last = d["files"][-1] if d["files"] else None
            out.append({"id": k, "kind": kind, "name": label(k), "state": d["state"], "note": d["note"], "files": d["files"][::-1], "last": last, "mine": self.mine(k, last)})
        return out

    # ---------------------------------------------- 상태 · 메모
    def _change(self, k, **kw):
        with self.lock:
            d = dict(self.info(k), **kw)
            _write(self._p(k, "info.json"), d)

    def set_state(self, k, s):
        if s not in STATES:
            raise BookError("모르는 상태입니다")
        self._change(k, state=s)

    def set_note(self, k, s):
        self._change(k, note=str(s)[:2000])

    # ---------------------------------------------- 파일
    def put(self, k, path, name, why="파일 넣기"):
        """파일을 새 판으로 저장"""
        ext = os.path.splitext(name)[1].lower()
        if ext not in EXTS:
            raise BookError(f"넣을 수 없는 파일입니다: {name}")
        with self.lock:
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
            d = self.info(k)
            d["files"].append({"v": v, "name": name, "who": self.who, "at": datetime.now().strftime("%Y-%m-%d %H:%M"), "why": why, "size": os.path.getsize(dst)})
            d["state"] = STATES[1]                                 # 새로 보냈으면 다시 볼 것이 있으므로 완료도 '작성 중'으로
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
        with self.lock:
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
        with self.lock:
            d, b, p = self._w(k)
            if not p:
                raise BookError("먼저 [열기]로 파일을 열어 고쳐 주세요")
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
        with self.lock:
            d, _, p = self._w(k)
            if p:
                try:
                    os.remove(p)
                except OSError:
                    raise BookError("한글에서 열려 있는 파일을 닫고 다시 눌러 주세요") from None
            return self.open(k)
