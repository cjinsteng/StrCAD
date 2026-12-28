# -*- coding: utf-8 -*-
"""보고서 창 (안전진단 › 용역 › 건물 줄의 [보고서])

open_report(부모 창, 과업 데이터 폴더, 과업 이름, 건물, 사용자)      건물 = {"uid", "name"}
서버와 창의 바탕은 pc_web/host.py · door.py.   길: / · /web/… 화면   /file?id=&v= 파일 받기   /api/state · /api/do · /api/upload · /api/zip
"""
import json
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import zipfile
from urllib.parse import quote, unquote

from pc_web.host import Handler as Base
from pc_web.host import HostError, Web

from . import check
from .book import Book, BookError, Clash
from .hwpx_tpl import TplError
from .parts import BY, label, match

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")


def start_file(path):
    """그 파일을 여는 프로그램(한글 등)으로 열기"""
    if os.name == "nt":
        os.startfile(path)                                         # noqa: S606
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Session(Web):
    def __init__(self, book, opener=start_file):
        super().__init__()
        self.handler, self.book, self.opener = Handler, book, opener
        self.lock, self.found, self.bad = threading.Lock(), {}, []
        self.asks = queue.Queue()                                  # Door 가 봄 (다른 창 열기. 여기서는 안 씀)

    def state(self):
        B = self.book
        return {"task": B.task, "building": B.building, "who": B.who, "parts": B.view(), "found": self.found, "bad": self.bad}

    def look(self):
        with self.lock:                                            # 두 번 눌러도 한 번씩
            self.found, self.bad = check.look(self.book)

    def do(self, j):
        B, op, k = self.book, j.get("op"), j.get("id")
        out = {}
        if op == "open":
            self.opener(B.open(k))
        elif op == "drop":
            self.opener(B.drop(k))
        elif op == "send":
            try:
                B.send(k, bool(j.get("force")))
            except Clash as e:
                out = {"clash": str(e)}
        elif op == "state":
            B.set_state(k, j.get("v"))
        elif op == "note":
            B.set_note(k, j.get("v") or "")
        elif op == "back":
            B.back(k, int(j.get("v") or 0))
        elif op == "look":
            self.look()
        elif op == "fix":
            self.fix(k, j.get("ns") or [])
        else:
            raise BookError("모르는 명령입니다")
        return dict(self.state(), **out)

    def fix(self, k, ns):
        """검사에서 찾은 것 가운데 고른 것(ns)을 고쳐 새 판으로 저장하고 다시 검사"""
        L = self.found.get(k) or []
        xs = [L[n] for n in ns if isinstance(n, int) and 0 <= n < len(L) and L[n]["fix"]]
        if not xs:
            raise BookError("고칠 것이 없습니다. 다시 검사해 주세요")
        if self.book.mine(k) == "edit":
            raise BookError("이 장에 아직 보내지 않은 내용이 있습니다. 먼저 [보내기]를 눌러 주세요")
        fd, tmp = tempfile.mkstemp(".hwpx")
        os.close(fd)
        try:
            check.apply(self.book.path(k), [x["fix"] for x in xs], tmp)
            name = self.book.info(k)["files"][-1]["name"]
            self.book.put(k, tmp, name, "검사 제안대로 고침: " + ", ".join(x["now"][:30] for x in xs[:3]) + (f" 외 {len(xs) - 3}곳" if len(xs) > 3 else ""))
        finally:
            os.remove(tmp)
        self.look()

    def zip(self, path):
        """마지막 파일을 모두 한 파일로"""
        with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:
            for k in BY:
                p = self.book.path(k)
                if p and os.path.isfile(p):
                    z.write(p, f"{BY[k][1]}/{self.book.file_name(k)}")


class Handler(Base):
    web = WEB
    who = "StrCAD 의 안전진단에서 보고서를 열어 주세요."

    def get(self, path, q):
        S = self.session
        try:
            if path == "/api/state":
                return self._json(S.state())
            if path == "/file":
                k = q.get("id", "")
                p = S.book.path(k, int(q.get("v") or 0) or None)
                if p and os.path.isfile(p):
                    return self._out(p, os.path.splitext(S.book.file_name(k))[0] + os.path.splitext(p)[1])
            if path == "/api/zip":
                fd, tmp = tempfile.mkstemp(".zip")
                os.close(fd)
                try:
                    S.zip(tmp)
                    return self._out(tmp, re.sub(r'[\\/:*?"<>|]', " ", S.book.task) + ".zip")
                finally:
                    os.remove(tmp)
        except (BookError, OSError, ValueError) as e:
            return self._send(404, str(e).encode("utf-8"))
        return self._send(404)

    def _out(self, path, name):
        """파일 보내기 (큰 파일은 나눠서)"""
        self.send_response(200)
        for a, b in (("Content-Type", "application/octet-stream"), ("Content-Length", str(os.path.getsize(path))), ("Content-Disposition", f"attachment; filename*=UTF-8''{quote(name)}"),
                     ("X-Content-Type-Options", "nosniff"), ("Cache-Control", "no-store")):
            self.send_header(a, b)
        self.end_headers()
        with open(path, "rb") as f:
            while b := f.read(1 << 20):
                self.wfile.write(b)

    def post(self, path, q, n):
        S = self.session
        try:
            if path == "/api/upload":
                name = os.path.basename(unquote(q.get("name", "")).replace("\\", "/")) or "파일"
                with self.saved(name, n) as p:
                    k = unquote(q.get("id", "")) or match(name)
                    if k not in BY:
                        return self._json({"unknown": name})
                    S.book.put(k, p, name)
                return self._json({"id": k, "name": label(k)})
            if path == "/api/do":
                return self._json(S.do(json.loads(self.rfile.read(n) or b"{}")))
        except (BookError, TplError) as e:
            raise HostError(str(e)) from None
        return self._send(404)


def open_report(parent, folder, task, building, who, on_close=None):
    from pc_web.door import Door
    S = Session(Book(folder, building["uid"], task, building["name"], who))
    return Door(parent, S, f"보고서 {building['name']}")
