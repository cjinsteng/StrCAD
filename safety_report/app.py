# -*- coding: utf-8 -*-
"""보고서 창 (안전진단 › 용역 › 건물 줄의 [보고서])

open_report(부모 창, 과업 데이터 폴더, 과업 이름, 건물, 사용자)      건물 = {"uid", "name"}
서버와 창의 바탕은 pc_web/host.py · door.py.   길: / · /web/… 화면   /file?id=&v= 파일 받기   /view?id= 보기 전용(/view/state · /view/img)   /diff?id=&v= 보낸 기록의 비교(/diff/state)   /api/state · /api/do · /api/upload · /api/zip
장 편집 창(desk.py): /edit?id=   /insp/… 정기점검과 같이 쓰는 화면 파일   /ed/state · /ed/do · /ed/pic · /ed/img · /ed/here · /ed/gone · /ed/ai/…   (모두 id = 장 번호)
"""
import json
import os
import queue
import re
import shutil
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

from . import check, diff, meet, pdf, pics, plan, ripple, share, toc
from .book import Book, BookError, Clash
from .desk import Desk, follow
from .edit import EditError
from .hwpx_tpl import TplError
from .layout import font_file
from .edit import Edit
from .parts import MAIN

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
        self.views, self.vlock = {}, threading.RLock()                                     # 보기 전용으로 연 장 {번호: (표, Edit)}
        self.desks, self.seats, self.dlock = {}, {}, threading.RLock()                     # 열려 있는 장 편집 창, 마지막 소식
        self.asks = queue.Queue()                                  # Door 가 봄 (다른 창 열기. 여기서는 안 씀)
        self.over = threading.Event()

    def start(self):
        r = super().start()
        for k in self.book.parts.IDS:                              # 지난번에 비정상으로 끝나 남은 '내가 수정 중'을 정리
            d = self.book.lock(k)
            if d and d["me"]:
                self._done(k)
        threading.Thread(target=self._beat, daemon=True).start()
        return r

    def _beat(self):
        """1분마다: 수정 중이라는 소식"""
        while not self.over.wait(60):
            try:
                self.book.beat()
            except (BookError, OSError):
                pass                                               # 공유 폴더가 잠깐 끊김

    def _done(self, k):
        """수정 끝.  보내지 않은 것이 있으면 계속 잡고 있음"""
        if self.book.mine(k) == "edit":
            self.book.hold(k)
        else:
            self.book.free(k)

    # ---------------------------------------------- 장 편집 창
    def desk(self, k):
        if k not in self.book.parts.BY:
            raise BookError("목록에 없는 장입니다")
        with self.dlock:
            if k not in self.desks:
                self.meet([k])
                self.desks[k] = Desk(self, k)
            return self.desks[k]

    def leave(self, k):
        with self.dlock:
            self.seats.pop(k, None)
            D = self.desks.pop(k, None)
        if D:
            D.stop()
            try:
                self._done(k)
            except (BookError, OSError):
                pass

    def closed(self):
        now = time.monotonic()
        for k in [k for k, t in self.seats.items() if now - t > AWAY and not self._alive()]:
            self.leave(k)
        return super().closed() and not self.seats

    def stop(self):
        for k in list(self.desks):
            self.leave(k)
        self.over.set()
        for k in list(self.book.held):
            try:
                self._done(k)
            except (BookError, OSError):
                pass
        super().stop()

    def _flush(self, k):
        """편집 창에서 고친 것을 파일에"""
        if k in self.desks:
            self.desks[k].save()

    def state(self):
        B = self.book
        L = B.view()
        for p in L:                                                # 한글에서 고친 것이 있으면 수정 중으로
            if p["mine"] == "edit" and p["id"] not in B.held and (not p["lock"] or p["lock"]["me"]):
                B.hold(p["id"])
                p["lock"] = B.lock(p["id"])
        return {"task": B.task, "building": B.building, "who": B.who, "me": [B.me["id"], "n:" + B.me["name"]], "parts": L, "found": self.found, "bad": self.bad, "people": B.people(),
                "news": self.news(),
                "gone": [[g[0], g[1], f"{g[4]}. {g[2]}" if g[1] != MAIN else g[2]] for g in B.gone][::-1]}

    def news(self):
        """이 보고서에서 나에게 온 안 본 알림 (새것부터)"""
        try:
            L = [x for x in share.news(self.book.folder, self.book.me) if x.get("uid") == self.book.uid]
        except OSError:
            return []
        share.SHOWN.update(x["id"] for x in L)
        return L[:30]

    def tell(self, k, text, ref=""):
        """참여한 사람들에게 알림.  못 남겨도 보낸 것은 그대로"""
        try:
            self.book.changed(k, text, ref)
        except (BookError, OSError, KeyError):
            pass

    # ---------------------------------------------- 보기 전용
    def view(self, k):
        """장 k 를 보기만 → (표, Edit, 알릴 말).   이 PC 에서 고치는 중이면 그것까지, 아니면 마지막으로 보낸 파일.  누가 수정 중이어도 됨"""
        B = self.book
        if "@" in k:                                                   # "장@판" = 보낸 기록의 그 파일
            return self._past(*k.split("@"))
        if k not in B.parts.BY or not (B.path(k) or "").lower().endswith(".hwpx"):
            raise BookError("볼 수 있는 파일이 없습니다")
        self._flush(k)
        mine, last, d = B.mine(k) == "edit", B.info(k)["files"][-1], B.lock(k)
        src = B.open(k) if mine else B.path(k)
        st = os.stat(src)
        key = f"{'m' if mine else last['v']}-{st.st_size}-{st.st_mtime_ns}"
        note = "이 PC에서 고친 내용까지 보입니다" if mine else (f"{d['who']} 님이 수정 중입니다. " if d and not d["me"] else "") + f"{last['who']} 님이 {last['at'][5:]} 에 보낸 파일"
        return key, self._copy(k, key, src), note

    def _copy(self, k, key, src):
        """파일 src 를 보기 전용으로 엶.  셋까지 열어 둠"""
        with self.vlock:
            if self.views.get(k, ("",))[0] != key:
                p = os.path.join(self.book.work, "_view", f"{k}.hwpx")   # 읽다가 고쳐 쓰는 일이 있으므로(mend) 베껴서 엶
                os.makedirs(os.path.dirname(p), exist_ok=True)
                shutil.copyfile(src, p)
                self.views.pop(k, None)
                while len(self.views) > 2:
                    self.views.pop(next(iter(self.views)))
                self.views[k] = key, Edit(p, f"/view/img?id={quote(k)}&v={key}&f=")
            return self.views[k][1]

    def _past(self, k, v):
        """보낸 기록의 파일 (판 v) → view() 와 같은 꼴"""
        B = self.book
        f = next((x for x in B.info(k)["files"] if str(x["v"]) == v), None) if k in B.parts.BY else None
        p = B.path(k, f["v"]) if f else None
        if not p or not os.path.isfile(p) or not p.lower().endswith(".hwpx"):
            raise BookError("견줄 수 있는 파일이 없습니다")
        return v, self._copy(f"{k}@{v}", v, p), f"{f['who']} 님이 {f['at'][5:]} 에 보낸 파일"

    def diff(self, k, v):
        """보낸 기록의 파일과 지금 파일의 다른 곳"""
        _, a, was = self.view(f"{k}@{int(v)}")
        _, b, now = self.view(k)
        with self.vlock:
            return dict(diff.show(a, b), name=self.book.parts.label(k), was=was, now=now, last=self.book.info(k)["files"][-1]["v"] == int(v))

    def look(self):
        with self.lock:                                            # 두 번 눌러도 한 번씩
            self.found, self.bad = check.look(self.book)

    def do(self, j):
        B, op, k = self.book, j.get("op"), j.get("id")
        out = {}
        if op == "open":
            self._flush(k)
            if (B.path(k) or "").lower().endswith(".pdf"):           # 보기만
                self.opener(B.open(k))
            else:
                B.hold(k)
                self.opener(B.open(k))
        elif op == "free":
            if B.mine(k) == "edit":
                raise BookError("보내지 않은 내용이 있습니다. [보내기]를 누르거나 [고친 것 버리기]를 눌러 주세요")
            if k in self.desks:
                raise BookError("편집 창이 열려 있습니다. 그 창을 닫으면 끝납니다")
            B.free(k)
        elif op == "instead":
            B.hold(k, force=True)
            B.free(k)
        elif op == "drop":
            if k in self.desks:
                self.desks[k].E.dirty = False
            B.drop(k)
            if k in self.desks:
                self.desks[k].open()
            else:
                B.free(k)
        elif op == "send":
            self._flush(k)
            old = B.path(k)
            try:
                B.send(k, bool(j.get("force")))
                self.tell(k, ripple.gist(old, B.path(k)))
                out = self.after(k, old)
                if k not in self.desks:
                    B.free(k)
            except Clash as e:
                out = {"clash": str(e)}
        elif op == "state":
            B.set_state(k, j.get("v"))
        elif op == "note":
            B.set_note(k, j.get("v") or "")
        elif op == "back":
            old = B.path(k)
            B.back(k, int(j.get("v") or 0))
            self.tell(k, "예전 파일로 되돌렸습니다")
            out = self.after(k, old)
        elif op == "look":
            self.look()
        elif op == "fix":
            self.fix(k, j.get("ns") or [])
        elif op == "meet":
            out = {"first": self.meet(j.get("ids") or [])}
        elif op == "take":
            out = {"say": self.take(k, j.get("ids") or [])}
        elif op == "skip":
            self.skip(k, j.get("ids") or [])
        elif op in ("add", "remove", "restore", "rename"):
            out = {"say": self.plan(op, j)}
            self.tell("", {"add": "장 목록에 새로 넣었습니다", "remove": "장 목록에서 지웠습니다", "restore": "지운 장을 되살렸습니다", "rename": "장의 이름을 바꿨습니다"}[op] + (f". {out['say']}" if out["say"] else ""), "list")
        elif op == "join":
            B.join()
        elif op == "quit":
            B.leave()
        elif op == "team":
            return {"team": self.team()}
        elif op == "invite":
            for p in (j.get("who") or [])[:50]:
                B.invite(p.get("id"), p.get("name"))
        elif op == "uninvite":
            B.uninvite(str(j.get("pid") or ""))
        elif op == "talk":
            B.talk(k, str(j.get("to") or ""), j.get("v"))
        elif op == "pics":
            d, n, bad = pics.gather(B)
            if not n:
                raise BookError("꺼낼 그림이 없습니다. 한글(.hwpx) 파일을 먼저 넣어 주세요")
            self.opener(d)
            out = {"say": f"그림 {n}개를 모았습니다: {d}" + (f". 꺼내지 못한 그림: {', '.join(bad)}" if bad else "")}
        elif op == "seen":
            for i in (j.get("ids") or [])[:60]:
                B.saw(str(i))
        elif op == "ack":
            B.done(str(j.get("n") or ""))
        else:
            raise BookError("모르는 명령입니다")
        return dict(self.state(), **out)

    # ---------------------------------------------- 장 목록 · 반영할 것
    def plan(self, op, j):
        """장 넣기 · 지우기 · 되살리기 · 이름 바꾸기"""
        B, k = self.book, j.get("id")
        for x in list(self.desks):
            self._flush(x)
        if op == "add":
            _, s = plan.add(B, j.get("kind"), str(j.get("after") or ""), j.get("name"), bool(j.get("make")), group=bool(j.get("group")))
        elif op == "remove":
            if k in self.desks:
                raise BookError("이 장의 편집 창이 열려 있습니다. 닫은 뒤에 지워 주세요")
            s = plan.drop(B, k)
            self.found.pop(k, None)
        elif op == "restore":
            s = plan.restore(B, k)
        else:
            s = plan.rename(B, k, j.get("name"))
        return s

    def after(self, k, old, ask=True):
        """장 k 의 새 파일을 보낸 뒤: 목차를 맞추고 다른 장에 반영할 것을 찾음"""
        out = {"toc": self._follow(k, old) if old or k.startswith("x") else "", "asks": []}
        if ask:
            try:
                out["asks"] = [[x, self.book.parts.label(x)] for x in ripple.spread(self.book, k, old)]
            except (BookError, TplError, OSError, ValueError) as e:
                out["toc"] = (out["toc"] + f" 다른 장에 반영할 것은 찾지 못했습니다. ({e})").strip()
        return out

    def meet(self, ks):
        """새로 넣거나 처음 여는 장에서 먼저 고칠 것을 찾아 남김 → 그 장들"""
        try:
            return meet.meet(self.book, [k for k in ks if k in self.book.parts.BY])
        except (BookError, TplError, OSError, ValueError):             # 못 견줘도 여는 것은 그대로
            return []

    def skip(self, k, ids):
        no = [x["fix"] or x["now"] for x in self.book.asks(k) if x["id"] in ids]
        if no:                                                     # 다시 견줄 때 또 묻지 않게
            d, v = self.book.met(k), (self.book.info(k)["files"] or [{"v": 0}])[-1]["v"]
            self.book.met(k, dict(d, v=v, no=(d.get("no", []) if d.get("v") == v else []) + no))
        self.gone(k, ids)

    def gone(self, k, ids):
        self.book.asked(k, lambda L: [x for x in L if x["id"] not in ids])

    def take(self, k, ids):
        """반영할 것(ids)을 장 k 에 반영.   편집 창이 열려 있으면 그 창에서, 아니면 새 파일로 저장 → 알릴 말"""
        B = self.book
        xs = [x for x in B.asks(k) if x["id"] in ids and x["fix"]]
        if not xs:
            raise BookError("반영할 것이 없습니다. 이미 반영했거나 직접 고쳐야 하는 것입니다")
        say, ps = [], [x for x in xs if x["fix"]["do"] == "part"]
        for x in ps:                                               # 목차에 적은 새 장
            f = x["fix"]
            for y in list(self.desks):
                self._flush(y)
            ends = [p for p in B.parts.L if p.part == "Ⅱ"]
            a = next((p for p in ends if f["after"] and re.sub(r"\W", "", p.name).endswith(re.sub(r"\W", "", f["after"]))), ends[-1] if ends else None)
            say.append(plan.add(B, MAIN, a.id if a else "", f["title"], True, f["secs"], f["title"])[1])
            self.gone(k, [x["id"]])
        xs = [x for x in xs if x not in ps]
        if not xs:
            return ". ".join(say)
        D, had, tmp = self.desks.get(k), k in B.held, None
        B.hold(k)
        try:
            mine = D is None and B.mine(k) == "edit"
            if D:
                E = D.E
            elif mine:
                E = Edit(B.open(k))
            else:
                old = B.path(k)
                fd, tmp = tempfile.mkstemp(".hwpx")
                os.close(fd)
                with open(old, "rb") as a, open(tmp, "wb") as b:
                    b.write(a.read())
                E = Edit(tmp)
            n, no = 0, 0
            for x in xs:
                f = x["fix"]
                if f["do"] == "toc":
                    fn = toc.lines({f["k"]: B.path(f["k"])}, {f["k"]: B.path(f["k"], f["v"])} if f["v"] else None, B.parts)
                    E.run(lambda fn=fn: E.op_whole({"fn": lambda _H, L: fn(L)[0]}))
                    n += 1
                elif ripple.take(E, f):
                    n += 1
                else:
                    no += 1
            if D:
                D.later()
            elif E.dirty:
                E.save()
                if not mine:
                    B.put(k, tmp, B.info(k)["files"][-1]["name"], "다른 장에 맞춰 고침: " + ", ".join(x["want"][:30] for x in xs[:3]) + (f" 외 {len(xs) - 3}곳" if len(xs) > 3 else ""))
                    self._follow(k, old)
                    self.tell(k, ripple.gist(old, B.path(k)))
            self.gone(k, [x["id"] for x in xs])
        finally:
            if tmp:
                os.remove(tmp)
            if not had and B.mine(k) != "edit":
                B.free(k)
        say.append(f"{n}건을 반영했습니다" + (f". {no}건은 그 글이 이미 바뀌어 지웠습니다" if no else "") + (". 다 고쳤으면 [보내기]를 눌러 주세요" if D or mine else ""))
        return ". ".join(say)

    def team(self):
        """부를 수 있는 회사 팀원 [{id, name, team}].   로그인 전이거나 팀이 없으면 []"""
        try:
            import accounts
            r = accounts.rpc("team_sync", {"p_tag": None, "p_items": []}) or {}
        except Exception:  # noqa: BLE001      # 인터넷이 없거나 계정 부품 없이 연 때: 이름을 적어 부름
            return []
        return [{"id": str(p.get("id") or ""), "name": str(p.get("name") or ""), "team": str(p.get("team") or "")} for p in r.get("people") or [] if p.get("id") and p.get("id") != self.book.me["id"]]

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
        self.book.guard(k)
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
        self.tell(k, ripple.gist(old, self.book.path(k)))
        self.look()

    def zip(self, path):
        """마지막 파일을 모두 한 파일로"""
        with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:
            BY = self.book.parts.BY
            for k in BY:
                p = self.book.path(k)
                if p and os.path.isfile(p):
                    z.write(p, f"{BY[k][1]}/{self.book.file_name(k)}")


class Handler(Base):
    web = WEB
    who = "StrCAD 의 안전진단에서 보고서를 열어 주세요."

    def get(self, path, q):
        S = self.session
        BY = S.book.parts.BY
        try:
            if path == "/api/state":
                return self._json(S.state())
            if path == "/edit":
                k = q.get("id", "")
                return self._file(WEB, "pdf.html" if k in BY and (S.book.path(k) or "").lower().endswith(".pdf") else "edit.html")
            if path == "/view":                                          # 보기 전용 (편집 창의 오른쪽 칸 · 따로 연 창)
                k = q.get("id", "")
                return self._file(WEB, "pdf.html" if k in BY and (S.book.path(k) or "").lower().endswith(".pdf") else "view.html")
            if path == "/diff":                                          # 보낸 기록의 [비교] (보고서 창 위에 뜸)
                return self._file(WEB, "diff.html")
            if path == "/diff/state":
                try:
                    return self._json(S.diff(q.get("id", ""), q.get("v") or 0))
                except (BookError, DraftError, ValueError) as e:
                    return self._json({"error": str(e)}, 400)
            if path == "/view/state":
                key, e, note = S.view(q.get("id", ""))
                v = {"key": key, "note": note, "name": S.book.parts.label(q["id"])}
                return self._json(v if q.get("key") == key else dict(e.view(0), **v))
            if path == "/view/img":
                try:
                    k = q.get("id", "")
                    b, kind = (S.views.get(k) or S.view(k))[1].img(q.get("f"))       # 그림마다 공유 폴더를 다시 보지 않게
                except EditError:
                    b, kind = NOPIC, "image/svg+xml"
                return self._send(200, b, kind, cache="private, max-age=600")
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
        p = B.path(k) if q.get("view") else B.open(k)
        if path == "/pdf/page":
            return self._send(200, pdf.page(p, int(q.get("n") or 0), float(q.get("z") or 1)), "image/jpeg")
        try:
            pages = pdf.sizes(p)
        except Exception as e:  # noqa: BLE001      # pdfium 이 못 여는 파일
            return self._json({"error": f"PDF 를 열지 못했습니다. ({type(e).__name__})"}, 400)
        return self._json({"pages": pages, "name": B.parts.label(k), "task": B.task, "building": B.building, "state": B.info(k)["state"]})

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
                return self._json(D.state(int(q.get("rev") or 0), news=S.news()))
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
                D.hold()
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
                    k = unquote(q.get("id", "")) or S.book.parts.match(name)
                    if k not in S.book.parts.BY:
                        return self._json({"unknown": name})
                    old = S.book.path(k)
                    S.book.put(k, p, name)
                    out = S.after(k, old)
                    S.tell(*((k, ripple.gist(old, S.book.path(k))) if old else ("", S.book.parts.label(k), "put")))
                return self._json({"id": k, "name": S.book.parts.label(k), **out})
            if path == "/api/do":
                return self._json(S.do(json.loads(self.rfile.read(n) or b"{}")))
        except (BookError, DraftError, TplError) as e:
            raise HostError(str(e)) from None
        return self._send(404)


def open_report(parent, folder, task, building, who, on_close=None):
    from pc_web.door import Door
    S = Session(Book(folder, building["uid"], task, building["name"], who))
    return Door(parent, S, f"보고서 {building['name']}")
