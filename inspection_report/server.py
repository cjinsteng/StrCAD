# -*- coding: utf-8 -*-
"""보고서 편집 화면(web/)의 서버

Session(R, store) = 보고서 하나.  서버와 창의 바탕(열쇠 · 닫힘 알기 · 엣지 창)은 pc_web/host.py
길: / · /web/… 화면   /img?f=사진   /src?i=&p= PDF 쪽   /api/state · /api/do · /api/upload · /api/export · /api/ai/…
"""
import io
import json
import os
import re
import tempfile
import threading
from urllib.parse import quote, unquote

from pc_web.host import Handler as Base
from pc_web.host import HostError, Web

from . import ai, out_doc, out_pdf
from .draft import DraftError
from .edit import Edit

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")


def out_name(d):
    rep = d["report"]
    return re.sub(r'[\\/:*?"<>|\r\n]', "·", "_".join(x for x in (rep["site"], rep["obj"], rep["r"], "정기안전점검보고서") if x))


class Session(Web):
    def __init__(self, R, store):
        super().__init__()
        self.handler = Handler
        self.E, self.lock = Edit(R, store), threading.RLock()
        self.ai = ai.Helper(self)

    def stop(self):
        self.ai.stop()
        self.ai._quit()
        super().stop()

    # ---------------------------------------------- 하는 일
    def state(self):
        with self.lock:
            return dict(self.E.state(), out=out_name(self.E.R.d))

    def do(self, q):
        with self.lock:
            if q.get("op") in ("undo", "redo"):
                self.E.step(q["op"] == "undo")
                out = None
            else:
                out = self.E.do(q)
            return dict(self.state(), got=out)

    def upload(self, kind, name, path, i):
        """사진 · PDF 자료 · 붙임 서류 넣기"""
        with self.lock:
            R = self.E.R
            if kind == "photo":
                return self.do({"op": "_put", "fn": lambda: R.add_photo(path)})
            if kind == "src":
                return self.do({"op": "_put", "fn": lambda: R.add_src(path, name)})
            if kind == "ref":
                return self.do({"op": "_put", "fn": lambda: R.d["refs"][i]["files"].append(dict(R.add_doc(path), name=name))})
            raise DraftError("모르는 파일입니다.")

    def export(self, ext):
        """→ 만든 파일 경로 (다 보낸 뒤 지움)"""
        with self.lock:
            M = self.E.M
            fd, tmp = tempfile.mkstemp("." + ext)
            os.close(fd)
            try:
                if ext == "pdf":
                    out_pdf.pdf(M, tmp, lambda p: io.BytesIO(out_doc.jpeg(p)[0]))
                else:
                    getattr(out_doc, ext)(M, tmp)
            except BaseException:
                os.remove(tmp)
                raise
            return tmp


class Handler(Base):
    web = WEB
    who = "StrCAD 의 정기점검에서 보고서를 열어 주세요."

    def get(self, path, q):
        S = self.session
        try:
            if path == "/img":
                with S.lock:
                    if q.get("f") not in S.E.R.d["photos"]:
                        raise DraftError("없는 사진")
                    path = S.E.R.file(q["f"]) if q.get("big") else S.E.R.thumb(q["f"])
                with open(path, "rb") as f:
                    return self._send(200, f.read(), "image/jpeg", cache="private, max-age=86400")
            if path == "/src":
                with S.lock:
                    im = S.E.R.src_page(int(q["i"]), int(q["p"]))
                b = io.BytesIO()
                im.save(b, "JPEG", quality=85)
                return self._send(200, b.getvalue(), "image/jpeg", cache="private, max-age=3600")
            if path == "/api/state":
                return self._json(S.state())
            if path == "/api/ai":
                return self._json(S.ai.view())
        except (DraftError, OSError, KeyError, ValueError, IndexError):
            pass
        return self._send(404)

    def post(self, path, q, n):
        S = self.session
        try:
            if path == "/api/upload":
                return self._upload(S, q, n)
            j = json.loads(self.rfile.read(n) or b"{}")
            if path == "/api/do":
                if str(j.get("op", "")).startswith("_"):
                    raise DraftError("모르는 명령입니다.")
                return self._json(S.do(j))
            if path == "/api/export" and j.get("ext") in ("hwpx", "docx", "pdf"):
                return self._export(S, j["ext"])
            if path.startswith("/api/ai/"):
                return self._json(S.ai.call(path[8:], j))
        except DraftError as e:
            raise HostError(str(e)) from None
        return self._send(404)

    def _upload(self, S, q, n):
        name = os.path.basename(unquote(q.get("name", "")).replace("\\", "/")) or "파일"
        with self.saved(name, n) as path:
            return self._json(S.upload(q.get("kind"), name, path, int(q.get("i") or 0)))

    def _export(self, S, ext):
        tmp = S.export(ext)
        try:
            with open(tmp, "rb") as f:
                b = f.read()
        finally:
            os.remove(tmp)
        kind = {"pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "hwpx": "application/hwp+zip"}[ext]
        self._send(200, b, kind, Content_Disposition=f"attachment; filename*=UTF-8''{quote(out_name(S.E.R.d))}.{ext}")
