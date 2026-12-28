# -*- coding: utf-8 -*-
"""정기점검 첫 창의 파이썬 쪽 (화면은 web/home.html · home.js)

Home = 보고서 목록 · 용역관리 · 기성관리가 있는 창.   팀 자료(용역 · 회차 · 청구)는 pc_web/host.py 가 앱과 같은 서버로 이어 주고,
       여기서는 이 PC 에 있는 보고서를 다룸: 목록 list · 새로 만들기 new · 열기 open · 초안 받기(upload) · 빼기 trash · 보관함 box
보고서를 열면 server.py 의 Session 이 저마다 창으로 뜸 (여러 개 가능)
"""
import base64
import json
import os
import re

from pc_web.host import KEEP, Host, HostError, front, open_window

from . import content as CT
from .draft import DraftError, Store, read_zip
from .server import WEB, Session

WINDOW = os.path.join(os.path.dirname(KEEP), "window")        # 엣지 창의 설정 폴더 (모든 창이 같이 씀)
KEY = re.compile(r"[A-Za-z0-9_-]{1,80}").fullmatch             # 보고서 번호 = 폴더 이름


def bad_of(R):
    """보완 항목 [[id, 이름, 내용]] — 다음 회차가 이어받음 (앱 photo.js badOf() 와 같은 모양)"""
    d = R.d
    out = [[c["id"], c["n"], str(d["my"].get(c["id"]) or d["note"].get(c["id"]) or c["say"]["보완"]).strip()[:300]] for c in d["checks"] if d["rate"].get(c["id"]) == "보완"]
    ids = {c["id"] for c in d["checks"]}
    return out + [[o["id"], o["n"], o["was"]] for o in (d.get("prev") or {"list": []})["list"] if o["id"] not in ids and o["fix"] == "아직"]


class Home(Host):
    def __init__(self, store=None, account=None, folder=None):
        super().__init__("insp", WEB, account=account, folder=folder)
        self.store, self.reps, self.over, self.memo = store or Store(), {}, {}, {}
        self.over_f = os.path.join(self.store.folder, ".over.json")      # 창을 먼저 닫아도 다음에 이어서 회차에 적도록 파일로 남김
        try:
            with open(self.over_f, encoding="utf-8") as f:
                self.over = json.load(f)
        except (OSError, ValueError):
            pass
        self.handler.page = "home.html"
        self.api = {"list": self.list, "open": self.open, "new": self.new, "trash": self.trash, "box": self.box, "restore": self.restore, "told": self.told, "firm": self.firm}

    # ---------------------------------------------- 목록
    def list(self, _=None):
        """이 PC 의 보고서 요약과, 창을 닫은 보고서의 보완 항목(over: 화면이 회차에 적고 told 로 알림)"""
        self.reap()
        out = []
        for n in os.listdir(self.store.folder):
            if ".old-" in n or n.startswith(".") or not self.store.has(n):
                continue
            f = os.path.join(self.store.path(n), "report.json")
            try:
                at = os.stat(f).st_mtime_ns
                if self.memo.get(n, (0,))[0] != at:            # 바뀐 것만 다시 읽음
                    self.memo[n] = (at, self._sum(self.store.open(n)))
                out.append(dict(self.memo[n][1], open=n in self.reps))
            except (DraftError, OSError, KeyError, TypeError):
                pass
        return {"list": out, "over": self.over}

    @staticmethod
    def _sum(R):
        d, rep = R.d, R.d["report"]
        miss = CT.missing(R)
        return {"id": d["key"], "job": d.get("job") or "", "demo": bool(d.get("demo")), "site": rep["site"], "con": rep["con"], "obj": rep["obj"], "r": rep["r"], "act": rep["act"], "men": [m["n"] for m in rep["men"]], "form": d["form"]["id"],
                "state": d["state"], "saved": d["saved"][:16], "miss": [t for _, t in miss], "rated": len(d["rate"]), "n": len(d["checks"]), "ph": len(d["photos"]), "bad": bad_of(R)}

    def reap(self):
        """창이 닫힌 보고서를 정리"""
        for k, S in list(self.reps.items()):
            if S.closed():
                self.reps.pop(k)
                S.stop()
                self._over(k)

    def _over(self, k):
        try:
            R = self.store.open(k)
        except DraftError:
            return
        if R.d["rate"]:
            self.over[k] = {"bad": bad_of(R), "demo": bool(R.d.get("demo"))}
            self._keep_over()

    def _keep_over(self):
        try:
            with open(self.over_f, "w", encoding="utf-8") as f:
                json.dump(self.over, f, ensure_ascii=False)
        except OSError:
            pass

    def told(self, j):
        for k in j["ids"]:
            self.over.pop(k, None)
        self._keep_over()
        return {}

    # ---------------------------------------------- 열기 · 만들기
    def open(self, j):
        """보고서 창 띄우기.  이미 떠 있으면 앞으로 꺼냄 → {"how": window · browser · "" , "url"} 또는 {"already": 1}"""
        k = str(j.get("id"))
        self.reap()
        S = self.reps.get(k)
        if S and not j.get("again"):
            rep = S.E.R.d["report"]
            title = "  ".join(x for x in (rep["site"], rep["obj"], rep["r"]) if x) + " - 정기점검 보고서"
            return {"how": "window"} if front(title) else {"already": 1}
        if not S:
            if not KEY(k) or not self.store.has(k):
                raise HostError("보고서가 없습니다.")
            try:
                S = Session(self.store.open(k), self.store)
            except DraftError as e:
                raise HostError(str(e)) from None
            S.kin = self
            S.start()
            self.reps[k] = S
        return {"how": open_window(S, WINDOW), "url": S.url()}

    def new(self, j):
        """화면이 만든 보고서 내용(앱의 PC 자료와 같은 모양) → 저장하고 열기.  prevKey = 이 PC 에 있는 지난 회차 보고서 (고치기 전 사진을 가져옴)"""
        d, pics, last = j["j"], {}, str(j.get("prevKey") or "")
        if not KEY(str(d.get("key"))):
            raise HostError("보고서 번호가 맞지 않습니다.")
        if self.store.has(d["key"]):
            return self.open({"id": d["key"]})
        if d.get("prev") and KEY(last) and self.store.has(last):
            P = self.store.open(last)
            for o in d["prev"]["list"]:
                f = next((f for f in P.d["put"].get(o["id"]) or [] if f in P.d["photos"] and os.path.exists(P.file(f))), None)
                if f:
                    o["before"] = f"photos/prev-{len(pics) + 1:03d}.jpg"
                    with open(P.file(f), "rb") as i:
                        pics[o["before"]] = i.read()
        try:
            self.store.install(d, pics)
        except DraftError as e:
            raise HostError(str(e)) from None
        return self.open({"id": d["key"]})

    def upload(self, h, q, n):
        """초안 받기: 앱의 [PC 프로그램용 자료].  이미 있으면 {"dup"} 를 돌려주고, force 로 다시 보내면 바꿈"""
        with h.saved("a.zip", n) as path:
            try:
                j, pics = read_zip(path)
                k, r = j["key"], j["report"]
                self.reap()
                if k in self.reps:
                    raise HostError("이 보고서의 창이 열려 있습니다. 창을 닫은 뒤 다시 받아 주세요.")
                if self.store.has(k) and q.get("force") != "1":
                    return h._json({"dup": "  ".join(str(r.get(x) or "") for x in ("site", "obj", "r"))})
                self.store.install(j, pics)
            except (DraftError, OSError) as e:
                raise HostError(str(e)) from None
        return h._json({"id": k})

    # ---------------------------------------------- 보관함
    def trash(self, j):
        self.reap()
        k = str(j["id"])
        if k in self.reps:
            raise HostError("이 보고서의 창이 열려 있습니다. 창을 닫은 뒤 다시 해 주세요.")
        if not KEY(k) or not self.store.has(k):
            raise HostError("보고서가 없습니다.")
        try:
            self.store.trash(k)
        except OSError as e:
            raise HostError(f"옮기지 못했습니다. 열려 있는 파일을 닫고 다시 해 주세요. ({e})") from None
        return {}

    def box(self, _=None):
        return [{"n": n, "t": "  ".join(x for x in (R.d["report"][k] for k in ("site", "obj", "r")) if x), "at": at, "saved": R.d["saved"][:16]} for n, R, at in self.store.olds()]

    def restore(self, j):
        n = str(j["n"])
        self.reap()
        if n not in {x["n"] for x in self.box()}:
            raise HostError("보관한 보고서가 없습니다.")
        if n.split(".old-")[0] in self.reps:
            raise HostError("같은 회차의 보고서 창이 열려 있습니다. 창을 닫은 뒤 다시 해 주세요.")
        try:
            return {"id": self.store.restore(n)}
        except OSError as e:
            raise HostError(f"꺼내지 못했습니다. ({e})") from None

    # ---------------------------------------------- 청구서에 쓰는 회사 정보 · 사업자등록증 · 통장사본 (앱은 기기에, PC 는 firm 폴더에)
    def firm(self, j):
        """앱 store.js 의 PST 와 같은 일: 사진 photos · put · del, 글 draft · save"""
        own = str(j.get("own"))
        if not re.fullmatch(r"[0-9A-Za-z-]{1,60}\|corps", own):
            raise HostError("모르는 자료입니다.")
        d = os.path.join(self.store.folder, ".firm", own.split("|")[0])
        do, idx = j.get("do"), os.path.join(d, "list.json")
        try:
            with open(idx, encoding="utf-8") as f:
                L = json.load(f)
        except (OSError, ValueError):
            L = {"draft": None, "pics": {}}

        def path(i, k):
            if not re.fullmatch(r"[0-9A-Za-z_]{1,60}", i):
                raise HostError("모르는 그림입니다.")
            return os.path.join(d, f"{i}.{k}.jpg")
        if do == "draft":
            return L["draft"]
        if do == "photos":
            out = []
            for i, p in L["pics"].items():
                o = dict(p, id=i, own=own)
                for k in ("blob", "th"):
                    with open(path(i, k), "rb") as f:
                        o[k] = base64.b64encode(f.read()).decode()
                out.append(o)
            return out
        os.makedirs(d, exist_ok=True)
        if do == "save":
            L["draft"] = j["v"]
        elif do == "put":
            p = j["v"]
            for k in ("blob", "th"):
                with open(path(p["id"], k), "wb") as f:
                    f.write(base64.b64decode(p[k]))
            L["pics"][p["id"]] = {k: p[k] for k in ("at", "corp", "kind", "w", "h")}
        elif do == "del" and L["pics"].pop(j["id"], None):
            for k in ("blob", "th"):
                if os.path.exists(path(j["id"], k)):
                    os.remove(path(j["id"], k))
        with open(idx + ".tmp", "w", encoding="utf-8") as f:
            json.dump(L, f, ensure_ascii=False)
        os.replace(idx + ".tmp", idx)
        return None

    def stop(self):
        for k, S in self.reps.items():
            S.stop()
            self._over(k)
        self.reps.clear()
        super().stop()
