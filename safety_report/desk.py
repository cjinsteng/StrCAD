# -*- coding: utf-8 -*-
"""장 편집 창 하나 (web/edit.html).   Desk(창의 Session, 장 번호)

이 PC 의 고치는 파일(Book.open)을 열어 고치고 1초쯤 뒤에 저절로 저장.  [보내기] 는 Book.send 그대로라 [한글에서 열기] 로 고친 것과 같은 길로 감
"""
import itertools
import os
import threading
import time

from . import check, toc
from .ai import Helper
from .edit import Edit, EditError
from .hwpx_tpl import TplError
from .share import BookError

WAIT = 1.2                                                             # 고친 뒤 저장하기까지(초)
GEN = itertools.count(int(time.time()))                                # 파일을 새로 읽을 때마다 다른 번호 → 화면이 처음부터 다시 그림
FAR = 60_000                                                           # 함께 보는 장 하나에서 보낼 글자 수


class Desk:
    def __init__(self, S, k):
        self.S, self.k, self.book = S, k, S.book
        self.lock = threading.RLock()
        self.rev, self.here, self.gen, self.err, self.timer, self.found, self.at, self.withs, self.far = 0, 0, 0, "", None, None, -1, [], {}
        self.book.hold(k)
        try:
            self.open()
        except Exception:
            if self.book.mine(k) != "edit":
                self.book.free(k)
            raise
        self.ai = Helper(self)

    def hold(self):
        """고치기 전에: 그 사이 다른 사람이 대신 수정하고 있으면 BookError"""
        if self.k not in self.book.held:
            self.book.hold(self.k)

    def open(self):
        path = self.book.open(self.k)
        if not path.lower().endswith(".hwpx"):
            raise EditError("한글(.hwpx) 파일만 이 창에서 고칠 수 있습니다. [한글에서 열기]로 열어 .hwpx 로 저장한 뒤 넣어 주세요.")
        self.E = Edit(path, f"/ed/img?id={self.k}&f=")
        self.gen = next(GEN)
        self.err = ""

    def stop(self):
        self.ai.stop()
        self.ai._quit()
        try:
            self.save()
        except EditError:
            pass

    # ---------------------------------------------- 저장
    def later(self):
        if self.timer:
            self.timer.cancel()
        self.timer = threading.Timer(WAIT, self._save)
        self.timer.daemon = True
        self.timer.start()

    def _save(self):
        try:
            self.save()
        except EditError as e:
            self.err = str(e)
        except Exception as e:  # noqa: BLE001
            self.err = f"저장하지 못했습니다. ({type(e).__name__}: {e})"

    def save(self):
        with self.lock:
            if self.timer:
                self.timer.cancel()
                self.timer = None
            self.E.save()
            self.err = ""

    def fresh(self):
        """한글에서 고쳤거나 다른 사람이 새로 보낸 것을 받음 (여기서 고친 것이 있으면 그대로 두고 알림)"""
        if self.E.outside():
            if self.E.dirty:
                self.err = "이 파일이 한글에서도 바뀌었습니다. 어느 것을 쓸지 골라 주세요."
                return
            self.E.load()
            self.gen = next(GEN)
        if not self.E.dirty and self.book.newer(self.k) and self.book.mine(self.k) == "same":
            self.open()

    # ---------------------------------------------- 화면
    def state(self, rev=None, **more):
        """AI 칸(inspection_report/ai.py)도 부름"""
        with self.lock:
            v = self.E.view(self.rev if rev is None else rev)
            self.rev = v["rev"]
            P = self.book.parts
            d = self.book.info(self.k)
            n = self.book.newer(self.k)
            k = None if self.k in self.book.held else self.book.lock(self.k)
            err = f"{k['who']} 님이 대신 수정하고 있습니다. 여기서 고친 것은 이 PC에만 남습니다." if k and not k["me"] else self.err
            return dict(v, gen=self.gen, err=err, asks=self.book.asks(self.k), one=P.BY[self.k].part == "Ⅰ", clash=self.E.outside() and self.E.dirty, id=self.k, name=P.label(self.k), task=self.book.task, building=self.book.building, state=d["state"],
                        mine="edit" if self.E.dirty else self.book.mine(self.k), newer=f"{n['who']} 님이 {n['at']} 에 이 장을 보냈습니다" if n else "", toc=self.k == toc.ID,
                        found=self.found, old=self.at != self.E.rev, withs=self.withs, parts=[[k, P.label(k)] for k in P.IDS if k != self.k and (self.book.path(k) or "").lower().endswith((".hwpx", ".pdf"))], **more)

    def do(self, q):
        """화면에서 온 일.  rev = 화면이 가진 판"""
        with self.lock:
            op, rev = q.get("op"), int(q.get("rev") or 0)
            if op not in ("look", "with", "skip"):
                self.hold()
            if op == "undo" or op == "redo":
                self.E.step(op == "undo")
                got = None
            elif op == "look":
                got = self.look()
            elif op == "fix":
                got = self.fix(q.get("ns") or [])
            elif op == "toc":
                got = self.toc()
            elif op == "take":
                got = {"say": self.S.take(self.k, q.get("ids") or [])}
            elif op == "skip":
                got = self.S.skip(self.k, q.get("ids") or [])
            elif op == "with":
                self.withs = [k for k in q.get("ks") or [] if k in self.book.parts.BY and k != self.k][:8]
                got = None
            elif op == "mine":                                         # 한글에서 고친 것 대신 여기 것으로
                self.E.stat = self.E._stat()
                self.save()
                got = None
            elif op == "reload":
                self.E.load()
                self.gen, self.err, got = next(GEN), "", None
            elif str(op).startswith("_") or op in ("whole",) or "file" in q or "fn" in q:
                raise EditError("모르는 명령입니다.")
            else:
                got = self.E.do(q)
            if self.E.dirty:
                self.later()
            return self.state(rev, got=got)

    def picture(self, q, path):
        """그림 파일로 하는 일: v = add 넣기 · file 바꾸기"""
        with self.lock:
            self.hold()
            if q.get("v") == "add":
                got = self.E.run(lambda: self.E.op_add({"b": int(q["b"]), "v": "pic", "file": path}))
            else:
                got = self.E.run(lambda: self.E.op_pic({"b": int(q["b"]), "z": q.get("z"), "v": "file", "file": path}))
            self.later()
            return self.state(int(q.get("rev") or 0), got=got)

    # ---------------------------------------------- 검사 · 목차
    def look(self):
        self.save()
        L, _ = check.look(self.book, self.k, {self.k: self.E.path})
        self.found, self.at = L.get(self.k, []), self.E.rev
        return None

    def fix(self, ns):
        if self.found is None or self.at != self.E.rev:
            raise EditError("그 사이 내용이 바뀌었습니다. 다시 검사해 주세요.")
        xs = [self.found[n] for n in ns if isinstance(n, int) and 0 <= n < len(self.found) and self.found[n]["fix"]]
        if not xs:
            raise EditError("고칠 것이 없습니다. 다시 검사해 주세요.")

        def fn(H, L):
            for x in xs:
                if not check._fix(H, x["fix"]):
                    raise EditError("고칠 곳을 찾지 못했습니다. 다시 검사해 주세요.")
        self.E.run(lambda: self.E.op_whole({"fn": fn}))
        self.look()
        return {"say": f"{len(xs)}곳을 고쳤습니다. [되돌리기]로 되돌릴 수 있습니다."}

    def toc(self, files=None, old=None):
        """이 창이 목차일 때: 각 장에 맞춤 → 알릴 말"""
        P = self.book.parts
        fn, did = toc.lines(files or {k: self.book.path(k) for k in P.IDS if P.BY[k].part}, old, P), []

        def go(H, L):
            new, d = fn(L)
            did.extend(d)
            return new
        self.E.run(lambda: self.E.op_whole({"fn": go}))
        self.gen = next(GEN)                                                  # 줄이 많이 바뀌므로 화면을 새로
        if self.E.dirty:
            self.later()
        return {"did": did, "say": f"목차를 {len(did)}군데 맞췄습니다." if did else "목차가 본문과 맞습니다."}

    # ---------------------------------------------- AI 에게 함께 보낼 것
    def extra(self):
        out = []
        if self.found:
            out += ["\n## 검사에서 찾은 것 (틀렸을 수 있는 곳)"] + [f"- {x['at']}: 지금 '{x['now']}' / 제안 '{x['want']}' / {x['why']}" for x in self.found]
        for k in self.withs:
            p = self.book.path(k)
            if not p:
                continue
            if p not in self.far:
                try:
                    s = "\n".join(x for _, x in check.load(p).rows())
                except (TplError, OSError, ValueError):
                    s = "(읽지 못함)"
                self.far[p] = s if len(s) <= FAR else s[:FAR] + "\n(뒤는 길어서 뺌)"
            out += [f"\n## 함께 보는 장: {self.book.parts.label(k)} (고칠 수 없음)", self.far[p]]
        return out


def follow(S, k, old):
    """장 k 를 보낸 뒤 목차 파일을 맞춤 → 알릴 말 (바뀐 것이 없으면 "")"""
    B = S.book
    P, label = B.parts, B.parts.label
    path, new = B.path(toc.ID), B.path(k)
    if k == toc.ID or not P.BY[k].part or not path or not path.lower().endswith(".hwpx") or not (new or "").lower().endswith(".hwpx"):
        return ""
    d = B.lock(toc.ID)
    if d and not d["me"]:                                              # 다른 사람이 목차를 수정 중: 그 사람에게 남김
        from .hwpx_tpl import Hwpx
        did = toc.fix(Hwpx(path), toc.lines({k: new}, {k: old}, P))
        if not did or not old:
            return ""
        L = B.info(k)["files"]
        v = next((x["v"] for x in L if B.path(k, x["v"]) == old), None)
        if not any(x["fix"] and x["fix"]["do"] == "toc" and x["fix"]["k"] == k for x in B.asks(toc.ID)):
            B.ask(toc.ID, [{"now": f"{label(k)}의 제목이나 쪽이 바뀜", "want": "목차를 이 장에 맞추기: " + ", ".join(did[:4]) + (f" 외 {len(did) - 4}곳" if len(did) > 4 else ""), "why": "목차를 수정하는 동안 이 장이 바뀌었습니다", "fix": {"do": "toc", "k": k, "v": v}}], k)
        return f"목차는 {d['who']} 님이 수정 중이라 반영할 것으로 남겼습니다."
    if toc.ID in S.desks or B.mine(toc.ID) == "edit":                  # 이 PC 에서 목차를 고치는 중이면 거기에
        D = S.desk(toc.ID)
        did = D.toc({k: new}, {k: old})["did"]
        D.save()
        return f"고치고 있는 목차에도 {len(did)}군데 맞췄습니다. 목차도 보내 주세요." if did else ""
    from .hwpx_tpl import Hwpx
    doc = Hwpx(path)
    did = toc.fix(doc, toc.lines({k: new}, {k: old}, P))
    if not did:
        return ""
    tmp = f"{B.work}.toc.hwpx"
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    try:
        doc.save(tmp)
        B.put(toc.ID, tmp, B.info(toc.ID)["files"][-1]["name"], f"{label(k)}에 맞춤: " + ", ".join(did[:4]) + (f" 외 {len(did) - 4}곳" if len(did) > 4 else ""))
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return f"목차도 {len(did)}군데 맞췄습니다."
