# -*- coding: utf-8 -*-
"""보고서 창 (안전진단 › 용역 › 건물 줄의 [보고서])

open_report(부모 창, 과업 데이터 폴더, 과업 이름, 건물, 사용자)      건물 = {"uid", "name"}
서버와 창의 바탕은 pc_web/host.py · door.py.   길: / · /web/… 화면   /file?id=&v= 파일 받기   /api/state · /api/do · /api/upload · /api/zip
장 편집 창(desk.py): /edit?id=   /insp/… 정기점검과 같이 쓰는 화면 파일   /ed/state · /ed/do · /ed/pic · /ed/img · /ed/here · /ed/gone · /ed/ai/…   (모두 id = 장 번호)
"""
import json
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from urllib.parse import quote, unquote

from inspection_report.draft import DraftError
from inspection_report.server import WEB as INSP
from pc_web.host import Handler as Base
from pc_web.host import AWAY, HostError, Web

from . import check, pdf
from .book import Book, BookError, Clash
from .desk import Desk, follow
from .hwpx_tpl import TplError
from .layout import font_file
from .parts import BY, label, match

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")


NOPIC = ('<svg xmlns="http://www.w3.org/2000/svg" width="300" height="200"><rect width="300" height="200" fill="#eef1f5" stroke="#9aa5b3"/><text x="150" y="104" font-size="15" text-anchor="middle" fill="#5a6675">한글에서 보이는 그림</text></svg>').encode("utf-8")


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
        self.desks, self.seats, self.dlock = {}, {}, threading.RLock()                     # 열려 있는 장 편집 창, 마지막 소식
        self.asks = queue.Queue()                                  # Door 가 봄 (다른 창 열기. 여기서는 안 씀)

    # ---------------------------------------------- 장 편집 창
    def desk(self, k):
        if k not in BY:
            raise BookError("모르는 장입니다")
        with self.dlock:
            if k not in self.desks:
                self.desks[k] = Desk(self, k)
            return self.desks[k]

    def leave(self, k):
        with self.dlock:
            self.seats.pop(k, None)
            D = self.desks.pop(k, None)
        if D:
            D.stop()

    def closed(self):
        now = time.monotonic()
        for k in [k for k, t in self.seats.items() if now - t > AWAY and not self._alive()]:
            self.leave(k)
        return super().closed() and not self.seats

    def stop(self):
        for k in list(self.desks):
            self.leave(k)
        super().stop()

    def _flush(self, k):
        """편집 창에서 고친 것을 파일에"""
        if k in self.desks:
            self.desks[k].save()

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
            self._flush(k)
            self.opener(B.open(k))
        elif op == "drop":
            if k in self.desks:
                self.desks[k].E.dirty = False
            B.drop(k)
            if k in self.desks:
                self.desks[k].open()
        elif op == "send":
            self._flush(k)
            old = B.path(k)
            try:
                B.send(k, bool(j.get("force")))
                out = {"toc": self._follow(k, old)}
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

    def _follow(self, k, old):
        """목차 맞추기.  장은 이미 보냈으므로 여기서 잘못되어도 알리기만 함"""
        try:
            return follow(self, k, old)
        except (BookError, TplError, DraftError, OSError) as e:
            return f"목차는 맞추지 못했습니다. ({e})"

    def fix(self, k, ns):
        """검사에서 찾은 것 가운데 고른 것(ns)을 고쳐 새 판으로 저장하고 다시 검사"""
        L = self.found.get(k) or []
        xs = [L[n] for n in ns if isinstance(n, int) and 0 <= n < len(L) and L[n]["fix"]]
        if not xs:
            raise BookError("고칠 것이 없습니다. 다시 검사해 주세요")
        self._flush(k)
        if self.book.mine(k) == "edit":
            raise BookError("이 장에 아직 보내지 않은 내용이 있습니다. 먼저 [보내기]를 눌러 주세요")
        fd, tmp = tempfile.mkstemp(".hwpx")
        os.close(fd)
        old = self.book.path(k)
        try:
            check.apply(self.book.path(k), [x["fix"] for x in xs], tmp)
            name = self.book.info(k)["files"][-1]["name"]
            self.book.put(k, tmp, name, "검사 제안대로 고침: " + ", ".join(x["now"][:30] for x in xs[:3]) + (f" 외 {len(xs) - 3}곳" if len(xs) > 3 else ""))
        finally:
            os.remove(tmp)
        self._follow(k, old)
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
            if path == "/edit":
                k = q.get("id", "")
                return self._file(WEB, "pdf.html" if k in BY and (S.book.path(k) or "").lower().endswith(".pdf") else "edit.html")
            if path in ("/pdf/info", "/pdf/page"):
                k = q.get("id", "")
                return self._pdf(path, k, q) if k in BY and S.book.path(k) else self._json({"error": "파일이 없습니다"}, 400)
            if path.startswith("/insp/"):
                return self._file(INSP, path[6:])
            if path.startswith("/ed/"):
                return self._ed_get(path[4:], q)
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
        except (BookError, DraftError, OSError, ValueError) as e:
            if path.startswith("/ed/"):
                return self._json({"error": str(e)}, 400)
            return self._send(404, str(e).encode("utf-8"))
        return self._send(404)

    def _pdf(self, path, k, q):
        B = self.session.book
        p = B.open(k)
        if path == "/pdf/page":
            return self._send(200, pdf.page(p, int(q.get("n") or 0), float(q.get("z") or 1)), "image/jpeg")
        try:
            pages = pdf.sizes(p)
        except Exception as e:  # noqa: BLE001      # pdfium 이 못 여는 파일
            return self._json({"error": f"PDF 를 열지 못했습니다. ({type(e).__name__})"}, 400)
        return self._json({"pages": pages, "name": label(k), "task": B.task, "building": B.building, "state": B.info(k)["state"]})

    def _ed_get(self, path, q):
        S, k = self.session, q.get("id", "")
        if path == "here":                                             # 편집 창이 살아 있음
            S.seats[k] = time.monotonic()
            return self._json({})
        D = S.desk(k)
        if path == "state":
            S.seats[k] = time.monotonic()
            with D.lock:
                D.fresh()
                return self._json(D.state(int(q.get("rev") or 0)))
        if path == "img":
            try:
                b, kind = D.E.img(q.get("f"))
            except DraftError:                                         # WMF 처럼 브라우저가 못 보는 것
                b, kind = NOPIC, "image/svg+xml"
            return self._send(200, b, kind, cache="private, max-age=600")
        if path == "font":                                             # 한글이 저만 쓰는 글꼴
            p = font_file(q.get("f", ""))
            return self._file(*os.path.split(p[0])) if p else self._send(404)
        if path == "ai":
            return self._json(D.ai.view())
        return self._send(404)

    def _ed_post(self, path, q, n):
        S, k = self.session, q.get("id", "")
        if path == "pic":
            with self.saved(os.path.basename(unquote(q.get("name", ""))) or "x", n) as p:
                return self._json(S.desk(k).picture(q, p))
        j = json.loads(self.rfile.read(n) or b"{}")
        if path == "gone":
            S.leave(k)
            return self._json({})
        D = S.desk(k)
        if path == "do":
            return self._json(D.do(j))
        if path.startswith("ai/"):
            with D.lock:
                D.rev = int(j.pop("rev", 0) or 0)
                r = D.ai.call(path[3:], j)
                if D.E.dirty:
                    D.later()
                return self._json(r)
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
            if path.startswith("/ed/"):
                return self._ed_post(path[4:], q, n)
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
        except (BookError, DraftError, TplError) as e:
            raise HostError(str(e)) from None
        return self._send(404)


def open_report(parent, folder, task, building, who, on_close=None):
    from pc_web.door import Door
    S = Session(Book(folder, building["uid"], task, building["name"], who))
    return Door(parent, S, f"보고서 {building['name']}")
