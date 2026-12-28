# -*- coding: utf-8 -*-
"""보고서 고치기 — 편집 화면(web/)과 AI 도우미(ai.py)가 시키는 일을 자료에 반영.  화면 없음

보고서는 늘 자료(Report.d)에서 새로 만들고(report.build), 종이 위에서 고친 것을 그 위에 덮음 → 자료가 바뀌어도 직접 고친 것이 남고, 한글 · 워드 · PDF 가 모두 같음
    자료에서 온 글(칸의 b 가 있음) → put():  그 자료를 바꿈. 같은 자료를 쓰는 다른 곳도 함께 바뀜
    나머지 글 · 넣은 글과 표와 그림 · 지운 것 → d["ed"] (모양은 draft.new_ed()) → overlay() 가 덮음
Edit.do({"op": 이름, …}) = 고치기 하나 (되돌리기 한 번).  할 수 있는 일은 op_이름() 들
자리(id) = "제목/종류와 차례" (예: "종합결론/p1"), 표의 칸은 "덩어리|줄|칸".  제목의 번호는 빼므로 장 번호가 바뀌어도 그대로
"""
import json
import re
import uuid
from datetime import date

from . import content as CT
from .draft import DONE, WORK, DraftError
from .report import BLANK, NOS, SET, SHAPE, ST, TW, downs, page_no, paper, spans

FONTS = ("바탕", "돋움")                                       # 맑은 고딕(기본) 말고 고를 수 있는 글꼴
STYLES = ("h1", "h2", "h3", "body", "list")                         # 새로 넣는 글의 모양
KEEP = 100                                                    # 되돌리기 횟수


def uid():
    return "n" + uuid.uuid4().hex[:10]


def norm_date(t):
    """'2027.1.8' · '20270108' · '2027. 1. 8.' → '2027-01-08'.  빈 글 = '',  날짜가 아니면 None"""
    t = str(t or "").strip()
    if not t:
        return ""
    m = re.fullmatch(r"(\d{4})\s*[-./년]?\s*(\d{1,2})\s*[-./월]?\s*(\d{1,2})\s*[.일]?", t)
    try:
        return date(*map(int, m.groups())).isoformat() if m else None
    except ValueError:
        return None


# ------------------------------------------------------------------ 자료에서 온 글
def _day(x):
    v = norm_date(x)
    if v is None:
        raise DraftError("날짜는 2027. 1. 8. 처럼 적어 주세요.")
    return v


def day_ok(c, x):
    """날짜만 들어가는 칸 c 에 x 를 넣을 수 있나"""
    b = str(c.get("b") or "")
    if b in ("r:act", "i:date") or b.startswith("a:") and b.endswith(":day"):
        _day("" if x.strip() == BLANK else x)


def put(R, b, x):
    """보고서의 글 x 를 그 글이 나온 자료 b 에 넣음"""
    d, x = R.d, str(x)
    if x.strip() == BLANK:
        x = ""
    k, _, a = b.partition(":")
    if k == "r":
        d["report"][a] = _day(x) if a == "act" else x.strip()
    elif k == "i":
        d["inf"][a] = _day(x) if a == "date" else re.sub(r"\s*\(직인\)\s*$", "", x).replace(BLANK, "").strip()
    elif k == "m":
        i, f = a.split(":")
        d["report"]["men"][int(i)][f] = x.strip()
        if f == "lic" and i == "0":
            d["inf"]["licAu"] = x.strip()
    elif k == "t":
        c = next(c for c in d["checks"] if c["id"] == a)
        d["my"].pop(a, None) if x == CT.auto(R, c) else d["my"].__setitem__(a, x)
    elif k == "f":
        c = next(c for c in d["checks"] if c["id"] == a)
        d["fixes"][a] = "" if x.strip() == c["fix"] else x
    elif k == "c":
        a, _, i = a.partition(":")
        if i:                                                 # 한 줄 = 한 문단
            L = CT.con(R, a).split("\n")
            L[int(i)] = "\n".join(re.sub(r"^\s*·\s*", "", y) for y in x.split("\n")) if a == "care" else x
            x = "\n".join(L)
        d["con"].pop(a, None) if x == CT.con_auto(R, a) else d["con"].__setitem__(a, x)
    elif k == "p":
        d["ed"]["p"][a] = x
    elif k == "o":
        i, f = a.split(":")
        d["prev"]["list"][int(i)][f] = x
    elif k == "s":
        name, i, j = a.rsplit(":", 2)
        V = d["sheets"].setdefault(name, [])
        while len(V) <= int(i):
            V.append([""] * 4)
        V[int(i)] = (list(V[int(i)]) + [""] * 4)[:4]
        V[int(i)][int(j)] = x
    elif k == "ref":
        d["refs"][int(a)]["n"] = x
    elif k == "a":
        i, f = a.rsplit(":", 1)
        d["acts"].setdefault(i, {})[f] = _day(x) if f == "day" else x
    else:
        raise DraftError("고칠 수 없는 자리입니다.")


def mine(R, b):
    """직접 쓴 글인가 (자동 글로 되돌릴 수 있는가)"""
    k, _, a = b.partition(":")
    return {"t": a in R.d["my"], "c": a.split(":")[0] in R.d["con"], "p": a in R.d["ed"]["p"], "f": bool(R.d["fixes"].get(a))}.get(k, False)


# ------------------------------------------------------------------ 자리 이름 · 덮기
def _name(x):
    return re.sub(r"^(제\d+장|\d+\.\d+|부록 \d+|붙임 \d+\.)\s*", "", x.split("\n")[0]).strip()


def mark(B):
    """덩어리와 칸마다 자리 이름(id)을 붙임"""
    had, head = {}, ""

    def one(k):
        had[k] = had.get(k, 0) + 1
        return k if had[k] == 1 else f"{k}#{had[k]}"
    for b in B:
        if b["k"] == "p" and b["s"] in ("h1", "h2"):
            head = b["id"] = one(_name(b["x"]))
            continue
        fx = b["k"] == "t" and any(r.get("fx") and not b.get("toc") for r in b["rows"])
        kind = "f" if fx else b["k"]
        n = had[(head, kind)] = had.get((head, kind), 0) + 1
        b["id"] = f"{head}/{kind}{n}"
        if fx:
            b["photo"] = 1
        if b["k"] == "t" and not b.get("toc"):
            seen = {}
            for i, r in enumerate(b["rows"]):
                g = r.get("go") or f"{i}"
                seen[g] = seen.get(g, 0) + 1
                for j, c in enumerate(r["c"]):
                    c["id"] = f"{b['id']}|{g}{'#' + str(seen[g]) if seen[g] > 1 else ''}|{j}"


def _pic_block(R, b):
    """따로 넣은 그림 = 가운데 놓인 한 칸 표 + 설명"""
    p = R.pic(b["f"])
    if p is None:
        return {"k": "p", "s": "small", "x": "(사진 파일을 찾을 수 없음)", "id": b["id"], "own": 1}
    pg = paper(R.d["ed"].get("g"))
    w, most = pg["tw"] * b["size"] / 100, min(190, pg["full"] - 40)
    h = (w - 4) * p["h"] / p["w"] + 3
    if h > most:
        w, h = (most - 3) * p["w"] / p["h"] + 4, most
    return {"k": "t", "W": [w * TW / pg["tw"]], "line": 1, "head": 0, "id": b["id"], "own": 1, "pic": 1, "keep": b.get("keep", 0),
            "rows": [{"with": 1, "c": [{"img": p, "x": "", "s": "ph", "h": h, "id": b["id"] + "|img"}]}, {"c": [{"x": b.get("cap") or "", "s": "tb", "id": b["id"] + "|cap"}]}]}


def _copy(b):
    """저장해 둔 덩어리 → 보고서에 쓸 새 dict"""
    return dict(b, rows=[dict(r, c=[dict(c) for c in r["c"]]) for r in b["rows"]]) if b["k"] == "t" else dict(b)


def renumber(B):
    """장 · 절 · 부록을 빼거나 넣었으면 제목의 번호를 차례대로 맞춤 → 번호가 바뀐 덩어리의 id()"""
    ch = sec = ap = 0
    out = set()
    for b in B:
        if b["k"] != "p" or b["s"] not in ("h1", "h2"):
            continue
        x = b["x"]
        if b["s"] == "h1" and re.match(r"제\d+장", x):
            ch, sec = ch + 1, 0
            new = re.sub(r"^제\d+장", f"제{ch}장", x)
        elif b["s"] == "h1" and re.match(r"부록 \d+", x):
            ap += 1
            new = re.sub(r"^부록 \d+", f"부록 {ap}", x)
        elif b["s"] == "h2" and ch and re.match(r"\d+\.\d+(?=\s)", x):
            sec += 1
            new = re.sub(r"^\d+\.\d+", f"{ch}.{sec}", x)
        else:
            continue
        if new != x:
            b["x"] = new
            b.pop("rt", None)
            out.add(id(b))
    return out


def overlay(R, B, TOC):
    """자료에서 만든 덩어리 B 위에 직접 고친 것(d["ed"])을 덮음 → 새 B.  목차(TOC)도 맞춤"""
    mark(B)
    ed = R.d["ed"]
    vals, rate = {}, {}
    for b in B:
        for c in [b] if b["k"] == "p" else [c for r in b.get("rows", ()) for c in r["c"]]:
            if c.get("b"):
                vals[c["b"]] = c["x"]
            if c.get("v"):
                rate[c["v"]] = c
    # 앞 덩어리가 없어졌으면 같은 제목 아래 마지막, 그것도 없으면 맨 뒤에
    ids, ins = {b["id"] for b in B}, {}
    for a, L in ed["i"].items():
        if a not in ids:
            same = [b["id"] for b in B if b["id"].split("/")[0] == a.split("/")[0]]
            a = same[-1] if same else B[-1]["id"]
        ins.setdefault(a, []).extend(L)
    out, brk, R.gone = [], 0, []                              # gone = 지운 덩어리 (AI 도우미가 되살릴 것을 고를 때 씀)

    def add(b):
        nonlocal brk
        if brk and b["k"] != "g":
            b["brk"], brk = 1, 0
        out.append(b)
    for b in B:
        if b["id"] in ed["x"]:
            R.gone.append(b)
            brk = brk or b.get("brk", 0)                      # 새 쪽에서 시작하던 것을 지우면 그다음 것이 새 쪽에서 시작
        else:
            if b["id"] in ed["k"]:
                b.update(_copy(ed["k"][b["id"]]), my=1)
                for r in b["rows"]:
                    for c in r["c"]:
                        if c.get("b") in vals:
                            c["x"] = vals[c["b"]]
                        if c.get("v") in rate:
                            c.update(x=rate[c["v"]]["x"], s=rate[c["v"]]["s"])
            add(b)
        for n in ins.get(b["id"], ()):
            if n["k"] == "end":
                brk = 1
                continue
            add(_pic_block(R, n) if n["k"] == "pic" else dict(_copy(n), own=1))
            if n["k"] != "p":
                add({"k": "g", "h": 3})
    for i, a in ed.get("m") or ():
        _shift(out, i, a)
    for b in out:
        v = (ed.get("b") or {}).get(b.get("id"))
        if v is not None:
            b.pop("brk", None)
            b.update({"brk": 1} if v else {})
        for c in [b] if b["k"] == "p" else [c for r in b.get("rows", ()) for c in r["c"]]:
            i = c.get("id")
            if not c.get("b") and i in ed["t"]:
                c["x"], c["me"] = ed["t"][i], 1
            elif c.get("b") and mine(R, c["b"]):
                c["me"] = 1
            f = dict((ed.get("s") or {}).get(b["s"], {}) if b["k"] == "p" else {}, **ed["r"].get(i, {}))
            c.update({k: f[k] for k in SHAPE if f.get(k) is not None and (b["k"] == "p" or k not in ("sb", "sa"))})
            if f.get("rt") and f["x"] == c["x"]:
                c["rt"] = f["rt"]
    new, old, t = renumber(out), {id(b): (x, lv) for x, lv, b in TOC}, ed.get("c") or {}
    on, free = t.get("on") or [], {}
    for x in t.get("add") or []:                              # 손으로 넣은 목차 줄: 앞 줄이 없어졌으면 맨 위
        free.setdefault(x["after"], []).append(("", 1, {"toc": x["id"]}))
    TOC[:], had = [], {b.get("id") for b in out}

    def line(e, i):
        TOC.append(e)
        for f in free.pop(i, []):
            line(f, f[2]["toc"])
    line((None, 0, None), "")
    for b in out:
        i = b.get("id")
        if i in on:
            line((_line(b) if b["k"] == "p" else "표", 1 if b.get("s") == "h1" else 2, {"toc": i}), i)
        elif i not in (t.get("off") or []) and (id(b) in old or b.get("own") and b.get("s") in ("h1", "h2") and _line(b)):
            line((_line(b) if b.get("me") or b.get("own") or id(b) in new else old[id(b)][0], old[id(b)][1] if id(b) in old else int(b["s"][1]), b), i)
        elif i in free:
            line((None, 0, None), i)
    for i in [i for i in free if i not in had]:
        line((None, 0, None), i)
    TOC[:] = [(x, (t.get("lv") or {}).get(b.get("toc") or b.get("id"), lv), b) for x, lv, b in TOC if x is not None]
    R.blocks = out
    return out


def toc_own(R, rows, TOC):
    """목차 줄에 자리 이름(id)을 붙이고 직접 고친 글과 번호를 덮음.  R.toc = {자리: 자동 글}"""
    t, R.toc = R.d["ed"].get("c") or {}, {}
    for r, (x, lv, b) in zip(rows, TOC):
        i = b.get("toc") or b["id"]
        for c, k, v in ((r["c"][0], "x", x), (r["c"][1], "n", r["c"][1]["x"])):
            c["id"] = f"toc|{k}|{i}"
            R.toc[c["id"]] = v
            if i in (t.get(k) or {}):
                c.update(x=("    " if k == "x" and lv > 1 else "") + t[k][i], me=1)
        r["c"][0]["lv"] = lv


def _shift(B, i, a):
    """덩어리 i 를 덩어리 a 바로 뒤로 (따라오는 빈 자리도 함께).  둘 가운데 없는 것이 있으면 그대로"""
    n = next((n for n, b in enumerate(B) if b.get("id") == i), None)
    if n is None or i == a or not any(b.get("id") == a for b in B):
        return
    L = B[n:n + (2 if B[n]["k"] != "g" and n + 1 < len(B) and B[n + 1]["k"] == "g" and B[n + 1].get("id") != a else 1)]
    del B[n:n + len(L)]
    b = L[0]
    if b.get("brk") == 1 and not b.get("own") and b.get("s") not in ("h1", "h2") and n < len(B):
        b.pop("brk")                                          # 새 쪽의 첫 글이었으면 그다음 것이 새 쪽의 첫 글
        B[n]["brk"] = 1
    n = next(n for n, b in enumerate(B) if b.get("id") == a) + 1
    if n < len(B) and B[n]["k"] == "g":
        n += 1
    B[n:n] = L


def _line(b):
    return b["x"].split("\n")[0].strip()


# ------------------------------------------------------------------ 고치기
def _runs(x, rt):
    """화면에서 온 글자 모양을 검사해 정리. 모양이 없으면 None"""
    out = []
    for t, o in rt or []:
        q = {}
        for k in ("b", "i", "u"):
            if k in o:
                q[k] = 1 if o[k] else 0
        if re.fullmatch(r"#[0-9a-fA-F]{6}", str(o.get("c") or "")):
            q["c"] = o["c"]
        if o.get("z"):
            q["z"] = min(60, max(6, float(o["z"])))
        if o.get("f") in FONTS:
            q["f"] = o["f"]
        if t:
            out.append([str(t), q])
    return out if "".join(t for t, _ in out) == x and any(o for _, o in out) else None


def _grid(cells):
    """글로 된 표 [[글, …], …] → (칸 너비, 줄).  첫 줄이 제목 줄이고, 글이 긴 칸을 넓게"""
    rows = [[str(x) for x in r] for r in cells if r]
    n = max((len(r) for r in rows), default=0)
    if not n or n > 12 or len(rows) > 60:
        raise DraftError("표는 60줄, 12칸까지 넣을 수 있습니다.")
    rows = [r + [""] * (n - len(r)) for r in rows]
    w = [min(24, max(5, *(len(r[j]) for r in rows))) for j in range(n)]
    return [TW * x / sum(w) for x in w], [{"c": [{"x": x, "s": "td" if i else "th", "bg": 0 if i else 1, "id": uid()} for x in r]} for i, r in enumerate(rows)]


def _new(like, body=False):
    """like 와 같은 모양의 빈 칸.  body = 제목 줄을 닮지 않게"""
    s, bg = {"bad": "tc"}.get(like.get("s"), like.get("s") or "td"), like.get("bg")
    if body and s == "th":
        s, bg = "td", 0
    return {"x": "", "s": s, "id": uid(), **({"bg": bg} if bg else {})}


class Edit:
    def __init__(self, R, store):
        self.R, self.store = R, store
        self.hist, self.redo, self.last, self.now = [], [], None, json.dumps(R.d, ensure_ascii=False)
        self.build()

    # ---------------------------------------------- 저장 · 되돌리기
    def build(self):
        self.M = CT.model(self.R)

    def do(self, q):
        """고치기 하나. 잘못되면 DraftError (자료는 그대로)"""
        f = getattr(self, "op_" + str(q.get("op")), None)
        if f is None:
            raise DraftError("모르는 명령입니다.")
        try:
            out = f(q)
            if q["op"] != "done":
                self.R.d["state"] = WORK
            self.build()
            new = json.dumps(self.R.d, ensure_ascii=False)
            if new != self.now:
                self._save()
                if not (q.get("c") and q["c"] == self.last):      # 이어서 치는 글은 되돌리기 한 번으로
                    self.hist = self.hist[-KEEP:] + [self.now]
                self.last, self.redo, self.now = q.get("c"), [], new
        except DraftError:
            self._back(self.now)
            raise
        except OSError as e:
            self._back(self.now)
            raise DraftError(f"저장하지 못했습니다. 디스크 자리와 열려 있는 파일을 확인해 주세요.\n({e})") from None
        except (KeyError, IndexError, ValueError, TypeError, StopIteration, AttributeError):
            self._back(self.now)
            raise DraftError("고칠 자리를 찾지 못했습니다. 화면을 새로 고친 뒤 다시 해 주세요.") from None
        return out

    def _save(self):
        self.R.save()
        self.store.remember(self.R)

    def _back(self, s):
        self.R.d = json.loads(s)
        self.build()

    def step(self, back=True):
        """되돌리기 · 다시 하기"""
        a, b = (self.hist, self.redo) if back else (self.redo, self.hist)
        if a:
            b.append(self.now)
            self.now, self.last = a.pop(), None
            self._back(self.now)
            self._save()

    def op__put(self, q):
        """파일 넣기 (server.py 의 upload 만 씀)"""
        return q["fn"]()

    # ---------------------------------------------- 찾기
    def block(self, i):
        return next(b for b in self.R.blocks if b.get("id") == i)

    def cell(self, i):
        """자리 → (덩어리, 칸 또는 문단)"""
        for b in self.R.blocks:
            if b.get("id") == i and b["k"] == "p":
                return b, b
            for r in b.get("rows", ()):
                for c in r["c"]:
                    if c.get("id") == i:
                        return b, c
        raise KeyError(i)

    def texts(self):
        """고칠 수 있는 글 전부 → [(덩어리, 칸)] (AI 도우미가 씀)"""
        return [(b, c) for b in self.R.blocks for c in ([b] if b["k"] == "p" else [c for r in b.get("rows", ()) for c in r["c"]]) if not c.get("img") and not c.get("up") and c.get("id")]

    def _spot(self, i):
        """넣은 덩어리가 들어 있는 (목록, 번호).  자료에서 온 덩어리면 (그 뒤에 넣은 것의 목록, -1)"""
        for L in self.R.d["ed"]["i"].values():
            for n, b in enumerate(L):
                if b["id"] == i:
                    return L, n
        self.block(i)
        return self.R.d["ed"]["i"].setdefault(i, []), -1

    # ---------------------------------------------- 글
    def op_text(self, q):
        ed, x = self.R.d["ed"], str(q["x"]).replace("\r", "").replace("\u200b", "")
        _, c = self.cell(q["id"])
        if q["id"].startswith("toc|"):
            _, k, i = q["id"].split("|", 2)
            f, x = ed.setdefault("c", {}).setdefault(k, {}), " ".join(x.split())
            f.pop(i, None) if x == self.R.toc[q["id"]] else f.__setitem__(i, x)
            return
        if c.get("v") or c.get("img"):
            raise DraftError("평가는 단추로 바꿉니다.")
        if x != c["x"]:
            if c.get("b"):
                put(self.R, c["b"], x)
            else:
                ed["t"][q["id"]] = x
        if "rt" in q:
            f, rt = ed["r"].setdefault(q["id"], {}), _runs(x, q["rt"])
            f.pop("rt", None)
            if rt:
                f.update(x=x, rt=rt)
            if not f:
                ed["r"].pop(q["id"])

    def op_put(self, q):
        """입력칸에서 고침"""
        put(self.R, str(q["b"]), q["x"])

    def op_shape(self, q):
        """문단 모양: al 맞춤 · lh 줄 간격 · ind li ri sb sa (mm, None = 처음대로).  id = 글 하나 · ids = 여러 칸 · style = 그 글자 모양의 문단 모두"""
        ed, new = self.R.d["ed"], {}
        for k in SHAPE:
            if k in q and q[k] is None:
                new[k] = None
            elif k == "al" and q.get(k) in ("LEFT", "CENTER", "RIGHT", "JUSTIFY"):
                new[k] = q[k]
            elif k == "lh" and q.get(k):
                new[k] = min(3, max(1, float(q[k])))
            elif k not in ("al", "lh") and k in q:
                new[k] = round(min(60 if k in ("li", "ri") else 40, max(-40 if k == "ind" else 0, float(q[k]))), 1)
        if q.get("style"):
            if q["style"] not in STYLES:
                raise KeyError(q["style"])
            for b in self.R.blocks:                           # 하나씩 바꾼 것보다 나중에 모두 바꾼 것이 이김
                if b.get("s") == q["style"]:
                    for k in new:
                        ed["r"].get(b["id"], {}).pop(k, None)
            L = [ed.setdefault("s", {}).setdefault(q["style"], {})]
        else:
            ids = [i for i in q.get("ids") or [q["id"]] if not i.startswith("toc|")]
            for i in ids:
                self.cell(i)
            L = [ed["r"].setdefault(i, {}) for i in ids]
        for f in L:
            f.update(new)
            for k in [k for k in new if new[k] is None]:
                f.pop(k)

    def op_auto(self, q):
        """직접 고친 글을 자동 글로"""
        ed, d = self.R.d["ed"], self.R.d
        b = q.get("b")
        if str(q.get("id")).startswith("toc|"):
            _, k, i = q["id"].split("|", 2)
            (ed.get("c") or {}).get(k, {}).pop(i, None)
            return
        if not b:
            _, c = self.cell(q["id"])
            b = c.get("b")
            ed["t"].pop(q["id"], None)
            ed["r"].pop(q["id"], None)
        k, _, a = (b or "").partition(":")
        {"t": d["my"], "c": d["con"], "p": ed["p"], "f": d["fixes"]}.get(k, {}).pop(a.split(":")[0] if k == "c" else a, None)

    # ---------------------------------------------- 점검 항목
    def op_rate(self, q):
        d, i, v = self.R.d, q["i"], q["v"]
        if v and v not in CT.RATES or i not in {c["id"] for c in d["checks"]}:
            raise KeyError(i)
        d["rate"].pop(i, None) if not v else d["rate"].__setitem__(i, v)
        d["my"].pop(i, None)

    def op_note(self, q):
        self.R.d["note"][q["i"]] = str(q["x"])
        self.R.d["my"].pop(q["i"], None)

    def op_fixed(self, q):
        """지난 보완 항목의 조치 결과"""
        if q["v"] not in ("조치됨", "아직", ""):
            raise KeyError
        next(o for o in self.R.d["prev"]["list"] if "old-" + o["id"] == q["i"])["fix"] = q["v"]

    def op_done(self, q):
        self.R.d["state"] = DONE if q["v"] else WORK

    # ---------------------------------------------- 사진
    def op_photo(self, q):
        """사진 f 를 자리 at = [갈 곳, 번호 또는 before · after] 에.  번호가 끝을 넘으면 더함"""
        d, f, (go, n) = self.R.d, q["f"], q["at"]
        if f not in d["photos"]:
            raise KeyError(f)
        if go.startswith("a:"):
            if n not in ("before", "after") or go[2:] not in {c["id"] for c in d["checks"]}:
                raise KeyError(n)
            d["acts"].setdefault(go[2:], {})[n] = f
        elif n == "before":
            next(o for o in d["prev"]["list"] if "old-" + o["id"] == go)["before"] = f
        else:
            item = go in {c["id"] for c in d["checks"]}
            if not (item or go in ("x-map", "x-view") or (go.startswith("old-") and d.get("prev"))):
                raise KeyError(go)
            L = [] if go in ("x-map", "x-view") else list(CT.shots(self.R, go) if item else d["put"].get(go) or [])
            if f in L:
                L.remove(f)
            if item:                                          # 사진은 한 항목에만
                for c in d["checks"]:
                    if f in d["put"].get(c["id"], ()):
                        d["put"][c["id"]].remove(f)
            n = int(n)
            L[max(n, 0):n + 1] = [f]                          # -1 = 맨 앞에 (대표사진)
            d["put"][go] = L
            if item and d["rate"].get(go) == "해당 없음":
                return "해당 없음으로 평가한 항목의 사진은 보고서에 나오지 않습니다."

    def op_unphoto(self, q):
        d, (go, n) = self.R.d, q["at"]
        if go.startswith("a:"):
            d["acts"][go[2:]][n] = ""
        elif n == "before":
            next(o for o in d["prev"]["list"] if "old-" + o["id"] == go)["before"] = ""
        else:
            L = list(CT.shots(self.R, go) if go in {c["id"] for c in d["checks"]} else d["put"].get(go) or [])
            L.pop(int(n))
            d["put"][go] = L

    def op_crop(self, q):
        return self.R.crop_src(int(q["i"]), int(q["page"]), q["box"])

    # ---------------------------------------------- 기술진 · 붙임 · 측정값
    def op_man(self, q):
        d, i = self.R.d, int(q.get("i", -1))
        men = d["report"]["men"]
        if men:
            men[0]["lic"] = men[0]["lic"] or d["inf"].get("licAu") or ""      # 맨 위 사람의 자격은 inf.licAu 에도 있음
        if q["v"] == "add":
            n = str(q.get("n") or "")
            men.append({"n": n, "lic": self.store.company()["lic"].get(n, ""), "work": ""})
        elif q["v"] == "del":
            men.pop(i)
        elif q["v"] == "up" and i > 0:
            men[i - 1], men[i] = men[i], men[i - 1]
        d["inf"]["licAu"] = men[0]["lic"] if men else ""

    def op_ref(self, q):
        L, i = self.R.d["refs"], int(q.get("i", -1))
        if q["v"] == "add":
            L.append({"n": "", "files": []})
        elif q["v"] == "del":
            L.pop(i)
        elif q["v"] == "off":
            L[i]["files"].pop(int(q["j"]))

    def op_sheet(self, q):
        """측정값 표에 줄 더하기"""
        name, n = next((x[1], x[2]) for x in self.R.d["form"]["sheets"] if x[1] == q["n"])
        V = self.R.d["sheets"].setdefault(name, [])
        V.extend([""] * 4 for _ in range(max(n, len(V)) + 1 - len(V)))

    # ---------------------------------------------- 덩어리 넣기 · 지우기
    def op_add(self, q):
        """덩어리 뒤에 넣기: v = h1(새 장, 새 쪽부터) · h2 · h3 · body · list(글 x) · table(rows · cols 또는 글 cells) · pic(사진 f) → 새 자리"""
        L, n = self._spot(q["after"])
        v, i = q["v"], uid()
        if v in STYLES:
            b = {"k": "p", "s": v, "x": str(q.get("x") or ""), "id": i, "keep": 1 if v[0] == "h" else 0}
            if v == "h1":
                b["brk"] = 1
        elif v == "table" and q.get("cells"):
            W, rows = _grid(q["cells"])
            b = {"k": "t", "W": W, "line": 1, "head": 1, "id": i, "rows": rows}
        elif v == "table":
            rows, cols = min(30, max(1, int(q.get("rows", 3)))), min(8, max(1, int(q.get("cols", 3))))
            b = {"k": "t", "W": [TW / cols] * cols, "line": 1, "head": 1, "id": i,
                 "rows": [{"c": [{"x": "제목" if not r else "", "s": "td" if r else "th", "bg": 0 if r else 1, "id": uid()} for _ in range(cols)]} for r in range(rows)]}
        elif v == "pic":
            if q["f"] not in self.R.d["photos"]:
                raise KeyError
            b = {"k": "pic", "f": q["f"], "size": 62, "id": i, "cap": str(q.get("x") or "사진 설명")}
        else:
            raise KeyError(v)
        L.insert(n + 1, b)
        self._follow(q["after"], i)
        return b["rows"][-1 if len(b["rows"]) == 1 else 1]["c"][0]["id"] if v == "table" else i

    def _follow(self, a, i):
        """옮긴 덩어리 a 뒤에 새로 넣은 것 i 도 옮긴 자리로 따라가게"""
        m = self.R.d["ed"].setdefault("m", [])
        if any(a == x for x, _ in m):
            m.append([i, a])

    def op_move(self, q):
        """덩어리들 ids 를 (차례대로) after 뒤로 옮김"""
        a, ids, m = q["after"], q["ids"], self.R.d["ed"].setdefault("m", [])
        self.block(a)
        if a in ids:
            raise DraftError("옮길 내용 안으로는 옮길 수 없습니다.")
        for i in ids:
            self.block(i)
            m.append([i, a])
            a = i

    def op_step(self, q):
        """[위로] · [아래로]: 이웃한 글이나 표와 자리를 바꿈.  v = -1 · 1"""
        L = [b for b in self.R.blocks if b["k"] != "g"]
        n = next(n for n, b in enumerate(L) if b["id"] == q["id"])
        a = n - 2 if int(q["v"]) < 0 else n + 1
        if L[n].get("toc") or L[n].get("s") in ("h1", "h2") or not 0 <= a < len(L) or n < 1:
            raise DraftError("더 옮길 수 없습니다.")
        self.op_move({"ids": [q["id"]], "after": L[a]["id"]})

    def top(self, i):
        """덩어리 i 를 새 쪽에서 시작하려면 쪽을 나눌 곳 = 바로 위에 붙어 있는 제목까지"""
        B = self.R.blocks
        n = m = next(n for n, b in enumerate(B) if b.get("id") == i)
        while n and (B[n - 1]["k"] == "g" or B[n - 1]["k"] == "p" and B[n - 1].get("keep")):
            n -= 1
            if B[n]["k"] == "p":
                m = n
        return B[m]["id"]

    def op_break(self, q):
        """덩어리를 다음 쪽 맨 위에서 시작(v 1) · 앞 내용에 이어서(v 0)"""
        i, b = self.top(q["id"]), self.R.d["ed"].setdefault("b", {})
        if q["v"]:
            b[i] = 1
            return
        L = [x for x in {i, q["id"]} if self.block(x).get("brk")]
        if not L:
            raise DraftError("쪽을 나눈 곳이 아닙니다. 앞쪽에 자리가 모자라 넘어온 것은 앞쪽 내용을 줄여야 올라갑니다.")
        for x in L:
            b[x] = 0

    def align(self, i, cells):
        """표 i 를 cells 로 바꿀 때 어느 칸이 어느 칸이 되는지 → [(옛 줄 또는 None, [(옛 칸 또는 None, 글)])].  칸 수를 맞출 수 없으면 None (새 표로 바꿈)
        같은 칸은 글자 모양과 자료(점검 항목 · 측정값)의 이어짐이 그대로 남음"""
        b = self.block(i)
        if b["k"] != "t" or b.get("toc") or b.get("photo") or b.get("pic"):
            raise DraftError("사진 표는 글로 바꿀 수 없습니다.")
        new = [[str(x) for x in r] for r in cells if r]
        n, old = max((len(r) for r in new), default=0), b["rows"]
        if not n or n > 12 or len(new) > 60:
            raise DraftError("표는 60줄, 12칸까지 넣을 수 있습니다.")
        if len(new) == len(old) and all(len(r) == len(o["c"]) for r, o in zip(new, old)) and not self._moved(old, new):
            out = [(o, [(c, c["x"] if c.get("up") else x) for c, x in zip(o["c"], r)]) for o, r in zip(old, new)]
        else:
            if any(c.get("span") or c.get("up") for r in old for c in r["c"]) or len({len(r["c"]) for r in old}) > 1:
                return None
            new, w = [r + [""] * (n - len(r)) for r in new], len(old[0]["c"])
            T = [c["x"].strip() for c in old[0]["c"]]
            J = [None] * n                                    # 새 칸 → 옛 칸: 제목이 같은 것끼리
            for j, x in enumerate(new[0]):
                k = next((k for k, t in enumerate(T) if t == x.strip() and k not in J), None)
                J[j] = k
            if n == w:
                left = [k for k in range(w) if k not in J]
                J = [left.pop(0) if k is None else k for k in J]
            elif not b.get("head") and J.count(None) > abs(n - w):
                return None
            elif not any(k is not None for k in J):
                return None

            def same(o, r):
                return sum(1 for j, k in enumerate(J) if k is not None and o["c"][k]["x"].strip() == r[j].strip() and r[j].strip())
            use, first = [None] * len(new), 1 if b.get("head") else 0
            if first:
                use[0] = 0
            free = list(range(first, len(old)))
            m = sum(k is not None for k in J)
            for y in range(first, len(new)):                  # 그대로인 줄 먼저
                k = next((k for k in free if any(new[y]) and all(k_ is None or old[k]["c"][k_]["x"].strip() == new[y][j].strip() for j, k_ in enumerate(J))), None)
                if k is not None:
                    use[y] = k
                    free.remove(k)
            for y in range(first, len(new)):                  # 다음은 가장 비슷한 줄
                k = max(free, key=lambda k: (same(old[k], new[y]), -abs(k - y)), default=None)
                if use[y] is None and k is not None and same(old[k], new[y]) * 2 >= m:
                    use[y] = k
                    free.remove(k)
            rest = [y for y in range(len(new)) if use[y] is None]
            if len(new) == len(old):                          # 줄 수가 그대로면 남은 것은 차례대로
                for y, k in zip(rest, free):
                    use[y] = k
            out = [(None if k is None else old[k], [(None if k is None or J[j] is None else old[k]["c"][J[j]], x) for j, x in enumerate(r)]) for k, r in zip(use, new)]
        for _, L in out:
            for c, x in L:
                if c is not None and c.get("v") and x.strip() != c["x"].strip():
                    raise DraftError("평가 칸의 글은 평가를 바꿔야 바뀝니다.")
                if c is not None and x.strip() != c["x"].strip():
                    day_ok(c, x)
        return out

    @staticmethod
    def _moved(old, new):
        """줄의 차례만 바꾼 것인가 (그러면 글이 아니라 줄을 옮겨야 자료가 섞이지 않음)"""
        a, b = ([[x.strip() for x in r] for r in L] for L in ([[c["x"] for c in r["c"]] for r in old], new))
        return any(x != y and len(x) > 1 and any(x) and a.count(x) == b.count(x) for x, y in zip(a, b))

    def op_fill(self, q):
        """표를 통째로 새 글 cells 로"""
        i, A = q["id"], self.align(q["id"], q["cells"])
        b = self.block(i)
        if A is None:
            T = self._own(b)
            T["W"], T["rows"] = _grid(q["cells"])
            if not b.get("head"):
                for r in T["rows"]:
                    for c in r["c"]:
                        c.update(s="td", bg=0)
            return
        was = [[c.get("id") for c in r["c"]] for r in b["rows"]]
        if [[c and c.get("id") for c, _ in L] for _, L in A] != was:
            T = self._own(b)
            have = {c["id"]: c for r in T["rows"] for c in r["c"]}
            rowof = {r["c"][0]["id"]: r for r in T["rows"]}
            rows = []
            for y, (o, L) in enumerate(A):
                near = (A[y - 1][0] or b["rows"][-1]) if y else b["rows"][0]
                like, top = near["c"], y and b.get("head") and near is b["rows"][0]
                R = {k: v for k, v in (rowof[o["c"][0]["id"]] if o else {}).items() if k != "c"}
                R["c"] = []
                for j, (c, x) in enumerate(L):
                    if c is not None:
                        R["c"].append(have[c["id"]])
                    else:
                        m = (o["c"] if o else like)[min(j, len(like) - 1)]
                        R["c"].append(dict(_new(m, top and not o), x=x))
                rows.append(R)
            if len(A[0][1]) != len(T["W"]):
                col = {c["id"]: w for c, w in zip(b["rows"][0]["c"], T["W"])}
                W = [col.get(c and c["id"], sum(T["W"]) / len(T["W"])) for c, _ in A[0][1]]
                T["W"] = [w * TW / sum(W) for w in W]
            T["rows"] = rows
        for _, L in A:
            for c, x in L:
                if c is not None and x.strip() != c["x"].strip():
                    self.op_text({"id": c["id"], "x": x})

    def op_widths(self, q):
        """칸 너비를 비율로"""
        T = self._own(self.block(q["id"]))
        w = [max(1.0, float(x)) for x in q["w"]]
        if len(w) != len(T["W"]):
            raise DraftError(f"이 표는 {len(T['W'])}칸입니다.")
        w = [x * TW / sum(w) for x in w]
        if min(w) < 8:
            raise DraftError("칸이 너무 좁습니다.")
        T["W"] = w

    def op_page(self, q):
        """이 쪽 뒤에 새 쪽"""
        L, n = self._spot([b for b in self.M["pages"][int(q["n"])] if b.get("id")][-1]["id"])
        i = uid()
        a, j = [b for b in self.M["pages"][int(q["n"])] if b.get("id")][-1]["id"], uid()
        new = [{"k": "p", "s": "h2", "x": "새 쪽", "id": i, "brk": 1, "keep": 1}, {"k": "p", "s": "body", "x": "", "id": j}]
        if any(a == x for x, _ in self.R.d["ed"].get("m") or ()):      # 옮긴 덩어리 뒤면 새 쪽도 따라가고, 그다음 것이 새 쪽에서 시작
            B = self.R.blocks
            nxt = next((b["id"] for b in B[next(k for k, b in enumerate(B) if b.get("id") == a) + 1:] if b.get("id") and b["k"] != "g"), None)
            L[n + 1:n + 1] = new
            self._follow(a, i)
            self._follow(i, j)
            if nxt:
                self.R.d["ed"].setdefault("b", {})[nxt] = 1
        else:
            L[n + 1:n + 1] = new + [{"k": "end", "id": uid()}]
        return i

    def _del(self, i):
        L, n = self._spot(i)
        ed = self.R.d["ed"]
        if any(a == i for _, a in ed.get("m") or ()):         # 이 뒤로 옮긴 것이 있으면 앞 덩어리 뒤로 이어 줌
            B = self.R.blocks
            k = next(k for k, b in enumerate(B) if b.get("id") == i)
            p = next((b["id"] for b in B[:k][::-1] if b.get("id") and b["id"] not in ed["x"]), None)
            for x in ed["m"]:
                if x[1] == i and p:
                    x[1] = p
        if n >= 0:
            L.pop(n)
        else:
            self.R.d["ed"]["x"].append(i)

    def op_del(self, q):
        self._del(q["id"])

    def page_ids(self, n):
        """이 쪽에만 있는 덩어리들"""
        P = self.M["pages"]
        ids = [b["id"] for b in P[n] if b.get("id")]
        if len(P) < 2 or any(b.get("id") in ids for m, pg in enumerate(P) if m != n for b in pg if b.get("id")):
            raise DraftError("앞뒤 쪽으로 이어지는 표가 있어 쪽째로 지울 수 없습니다.\n지울 글이나 표를 누르고 [지우기]를 써 주세요.")
        return ids

    def dels(self, ids):
        """덩어리 여러 개 지우기"""
        L = [L for L in self.R.d["ed"]["i"].values() if any(b["id"] in ids for b in L)]
        for i in ids:
            self._del(i)
        for x in L:                                           # 글이 다 지워진 새 쪽의 끝 표시
            x[:] = [b for m, b in enumerate(x) if b["k"] != "end" or m and x[m - 1]["k"] != "end"]

    def op_unpage(self, q):
        """이 쪽 지우기"""
        self.dels(self.page_ids(int(q["n"])))

    def op_revive(self, q):
        """지운 것 되살리기 (ids 가 없으면 모두)"""
        self.R.d["ed"]["x"] = [i for i in self.R.d["ed"]["x"] if i not in q["ids"]] if "ids" in q else []

    def op_size(self, q):
        L, n = self._spot(q["id"])
        L[n]["size"] = min(100, max(20, float(q["size"])))

    # ---------------------------------------------- 쪽 모양 · 목차
    def op_paper(self, q):
        """쪽 여백 · 머리말 · 꼬리말 · 쪽 번호.  p = 바꿀 것만 (report.py SET),  None = 처음대로"""
        g = dict(self.R.d["ed"].get("g") or {})
        for k, v in q["p"].items():
            if k not in SET:
                raise KeyError(k)
            if v is None:
                g.pop(k, None)
                continue
            if k in ("left", "right", "top", "bottom", "head", "foot"):
                lo, hi, n = (5, 40, "머리말과 꼬리말 자리는") if k in ("head", "foot") else (10, 50, "여백은")
                v = float(v)
                if not lo <= v <= hi:
                    raise DraftError(f"{n} {lo}mm 에서 {hi}mm 까지 됩니다.")
            elif k in ("hda", "fta", "noa"):
                if v not in ("LEFT", "CENTER", "RIGHT"):
                    raise KeyError(v)
            elif k == "no":
                if v not in NOS:
                    raise KeyError(v)
            elif k == "n1":
                v = min(999, max(1, int(v)))
            else:
                v = " ".join(str(v).split())[:120]
            g[k] = v
        p = paper(g)
        for a, b in (("top", "head"), ("bottom", "foot")):    # 머리말이 본문에 닿지 않게
            if p[b] > p[a] - 7:
                g[b] = max(5, p[a] - 7)
        self.R.d["ed"]["g"] = {k: v for k, v in g.items() if v != SET[k]}

    def op_toc(self, q):
        """목차: v = add(id 가 목차 줄이면 아래에 빈 줄, 본문의 덩어리면 그것을 목차에) · del · lv(단계 바꾸기) · auto(목차 전체를 처음대로)"""
        t, v, i = self.R.d["ed"].setdefault("c", {}), q["v"], str(q.get("id") or "")
        if v == "auto":
            self.R.d["ed"]["c"] = {}
            return None
        inside = i.startswith("toc|")
        key = i.split("|", 2)[2] if inside else self._home(i)
        on, off, add = (t.setdefault(k, []) for k in ("on", "off", "add"))
        now = {x.split("|", 2)[2] for x in self.R.toc}
        if v == "add" and inside:
            j = uid()
            add.insert(0, {"id": j, "after": key})
            return f"toc|x|{j}"
        if v == "add":
            if key in now:
                raise DraftError("이미 목차에 있습니다.")
            if key in off:
                off.remove(key)
            else:
                on.append(key)
                if q.get("x"):
                    t.setdefault("x", {})[key] = str(q["x"])
            return f"toc|x|{key}"
        if key not in now:
            raise DraftError("목차에 없는 글입니다. 목차의 줄이나 목차에 있는 제목을 눌러 주세요.")
        if v == "lv":
            r = next(r for b in self.R.blocks if b.get("toc") for r in b["rows"] if r["c"][0]["id"] == f"toc|x|{key}")
            t.setdefault("lv", {})[key] = 1 if r["c"][0]["lv"] > 1 else 2
        elif v == "del":
            me = next((x for x in add if x["id"] == key), None)
            if key in on:
                on.remove(key)
            elif me:
                add.remove(me)
                for x in add:                                 # 이 줄 아래에 넣은 줄은 윗줄 아래로
                    if x["after"] == key:
                        x["after"] = me["after"]
            else:
                off.append(key)
            for k in ("x", "n", "lv"):
                t.get(k, {}).pop(key, None)
        else:
            raise KeyError(v)
        return None

    def _home(self, i):
        """칸이나 덩어리의 자리 → 덩어리의 자리"""
        return i if any(b.get("id") == i for b in self.R.blocks) else self.cell(i)[0]["id"]

    # ---------------------------------------------- 표의 줄 · 칸
    def _own(self, b):
        """줄과 칸을 고칠 수 있는 표의 자료.  자료에서 온 표는 지금 모양을 저장해 두고 고침"""
        if b.get("photo") or b.get("pic") or b["k"] != "t":
            raise DraftError("사진 표는 줄과 칸을 바꿀 수 없습니다. 사진을 끌어 놓아 바꿔 주세요.")
        if b.get("toc"):
            raise DraftError("목차는 [목차] 메뉴에서 고칩니다.")
        if b.get("own"):
            L, n = self._spot(b["id"])
            return L[n]
        return self.R.d["ed"]["k"].setdefault(b["id"], {"k": "t", "W": [w * TW / self.M["pg"]["tw"] for w in b["W"]], "rows": [
            dict({k: r[k] for k in ("go", "with") if r.get(k)}, c=[{k: x[k] for k in ("id", "x", "s", "bg", "h", "b", "v", "span", "up", "go") if x.get(k) or k == "x"} for x in r["c"]]) for r in b["rows"]]})

    def op_table(self, q):
        """v = r+ r- c+ c- 줄 · 칸 · mg 오른쪽과 md 아래와 합치기 · mr 칸 to 까지 네모로 합치기 · sp 나누기(rows 줄, cols 칸으로) · bg 바탕(ids 여러 칸) · w+ w- · auto,  id = 칸"""
        ed, v = self.R.d["ed"], q["v"]
        b, _ = self.cell(q["id"])
        if b["k"] != "t":
            raise DraftError("먼저 종이의 표 안을 눌러 주세요.")
        if v == "auto":
            ed["k"].pop(b["id"], None)
            return None
        T = self._own(b)
        rows, W = T["rows"], T["W"]

        def find(i):
            """칸 → (줄, 줄에서 몇 번째 칸, 몇 번째 자리, 너비, 높이)"""
            y, r = next((n, r) for n, r in enumerate(rows) if any(x["id"] == i for x in r["c"]))
            j = next(n for n, x in enumerate(r["c"]) if x["id"] == i)
            at = sum(x.get("span") or 1 for x in r["c"][:j])
            return y, j, at, r["c"][j].get("span") or 1, downs(rows, y, at)
        y, j, at, wide, high = find(q["id"])
        row, out, new = rows[y]["c"], None, _new
        if v == "r+":
            y += high - 1
            L = []
            for x, n, _ in list(spans(rows[y], W)):           # 위아래로 합친 칸의 가운데면 그 칸을 늘림
                more = y + 1 < len(rows) and any(k.get("up") and m == n for k, m, _ in spans(rows[y + 1], W))
                L.append(dict({"x": "", "up": 1, "id": uid()} if more else new(x, not y and b.get("head")), **({"span": x["span"]} if x.get("span") else {})))
            rows.insert(y + 1, {"c": L})
            out = next(x["id"] for x, n, _ in spans(rows[y + 1], W) if n == at)
        elif v == "r-":
            if len(rows) < 2:
                raise DraftError("마지막 줄은 지울 수 없습니다. 표를 지우려면 [표 지우기]를 써 주세요.")
            if y + 1 < len(rows):                             # 아래 줄로 이어지던 칸은 아래 줄에 남음
                top = {n: x for x, n, _ in spans(rows[y], W) if not x.get("up")}
                rows[y + 1]["c"] = [top.get(n, x) if x.get("up") else x for x, n, _ in list(spans(rows[y + 1], W))]
            rows.pop(y)
        elif v == "c+":
            if len(W) >= 12:
                raise DraftError("칸은 12개까지 넣을 수 있습니다.")
            end, tot = at + wide, sum(W)
            for r in rows:
                x = 0
                for n, k in enumerate(r["c"]):
                    s = k.get("span") or 1
                    if x + s >= end:
                        if x + s == end:
                            r["c"].insert(n + 1, new(k))
                        else:
                            k["span"] = s + 1
                        break
                    x += s
            W.insert(end, tot / len(W))
            W[:] = [w * tot / sum(W) for w in W]
        elif v == "c-":
            if len(W) - wide < 1:
                raise DraftError("마지막 칸은 지울 수 없습니다. 표를 지우려면 [표 지우기]를 써 주세요.")
            tot = sum(W)
            for r in rows:
                x, keep = 0, []
                for k in r["c"]:
                    s = k.get("span") or 1
                    left = s - max(0, min(x + s, at + wide) - max(x, at))
                    x += s
                    if left:
                        k["span"] = left
                        keep.append(k)
                r["c"] = keep or [new(r["c"][0])]
                if not keep:
                    r["c"][0]["span"] = len(W) - wide
            del W[at:at + wide]
            W[:] = [w * tot / sum(W) for w in W]
        elif v in ("mg", "md", "mr"):
            y1, x1 = y + high - 1, at + wide - 1
            if v == "mr":
                Y, _, X, w, h = find(q["to"])
                y, at, y1, x1 = min(y, Y), min(at, X), max(y1, Y + h - 1), max(x1, X + w - 1)
            elif v == "mg":
                x1 += 1
            else:
                y1 += 1
            if x1 >= len(W) or y1 >= len(rows):
                raise DraftError("오른쪽에 합칠 칸이 없습니다." if v == "mg" else "아래에 합칠 칸이 없습니다.")
            out = self._merge(b, T, y, at, y1, x1)
        elif v == "sp":
            if wide > 1 or high > 1:                          # 합친 칸 → 처음 칸들로
                c = row[j]
                for n in range(high):
                    m = next(m for m, (_, x, _) in enumerate(spans(rows[y + n], W)) if x == at)
                    rows[y + n]["c"][m:m + 1] = [new(c) for _ in range(wide)]
                row[j] = c
                c.pop("span", None)
            else:
                self._split(T, y, at, int(q.get("rows") or 1), int(q.get("cols") or 1))
        elif v == "bg":
            if q.get("bg") and not re.fullmatch(r"#[0-9a-fA-F]{6}", q["bg"]):
                raise KeyError
            for i in q.get("ids") or [q["id"]]:
                Y, J, *_ = find(i)
                k = rows[Y]["c"][J]
                k.update(bg=q["bg"]) if q.get("bg") else k.pop("bg", None)
        elif v in ("w+", "w-"):
            o = at + wide if at + wide < len(W) else at - 1
            m = 5 if v == "w+" else -5
            if o < 0 or W[o] - m < 10 or W[at] + m < 10:
                raise DraftError("더 바꿀 수 없습니다.")
            W[at] += m
            W[o] -= m
        else:
            raise KeyError(v)
        self._tidy(T)
        return out

    @staticmethod
    def _tidy(T):
        """윗줄과 이어지지 않는 up 은 보통 칸으로, 이어지는 칸은 맨 윗칸과 같은 바탕으로, 이어지는 칸뿐인 줄은 없앰"""
        rows, W = T["rows"], T["W"]
        for y, r in enumerate(rows):
            up = {n: x for x, n, _ in spans(rows[y - 1], W)} if y else {}
            for x, n, _ in list(spans(r, W)):
                if x.get("up"):
                    a = up.get(n)
                    if a is None or (a.get("span") or 1) != (x.get("span") or 1):
                        x.pop("up")
                        x.setdefault("s", "td")
                    else:
                        x.update({k: a[k] for k in ("s", "bg") if a.get(k)})
                        if not a.get("bg"):
                            x.pop("bg", None)
        rows[:] = [r for r in rows if not all(x.get("up") for x in r["c"])]

    def _merge(self, b, T, y0, x0, y1, x1):
        """(y0, x0) 부터 (y1, x1) 까지 합침.  걸친 칸이 있으면 그 칸까지 넓힘 → 합친 칸의 자리"""
        rows, W = T["rows"], T["W"]
        L = [(y, n, y + downs(rows, y, n) - 1, n + (c.get("span") or 1) - 1, c) for y, r in enumerate(rows) for c, n, _ in spans(r, W) if not c.get("up")]
        while True:
            hit = [k for k in L if k[0] <= y1 and k[2] >= y0 and k[1] <= x1 and k[3] >= x0]
            box = min(k[0] for k in hit), min(k[1] for k in hit), max(k[2] for k in hit), max(k[3] for k in hit)
            if box == (y0, x0, y1, x1):
                break
            y0, x0, y1, x1 = box
        if len(hit) < 2:
            raise DraftError("합칠 칸을 둘 이상 골라 주세요.")
        ed, now = self.R.d["ed"], {c.get("id"): c["x"] for r in b["rows"] for c in r["c"]}
        txt = {}
        for y, _, _, _, c in hit:
            x = now.get(c["id"], c["x"]).strip()
            if x and x not in txt.get(y, []):
                txt.setdefault(y, []).append(x)
        rowsx = []
        for y in sorted(txt):                                 # 같은 글은 한 번만
            x = " ".join(txt[y])
            if x not in rowsx:
                rowsx.append(x)
        c = next(k[4] for k in hit if k[:2] == (y0, x0))
        c.pop("b", None)                                      # 합친 글은 자료와 이어지지 않음
        c.pop("v", None)
        ed["t"][c["id"]] = "\n".join(rowsx)
        ed["r"].get(c["id"], {}).pop("rt", None)
        for y in range(y0, y1 + 1):
            A = [k for k, n, _ in spans(rows[y], W) if n < x0]
            Z = [k for k, n, _ in spans(rows[y], W) if n > x1]
            rows[y]["c"] = A + [c if y == y0 else {"x": "", "up": 1, "id": uid(), "span": x1 - x0 + 1}] + Z
        c["span"] = x1 - x0 + 1
        return c["id"]

    @staticmethod
    def _split(T, y, at, m, n):
        """한 칸을 m 줄 n 칸으로"""
        rows, W = T["rows"], T["W"]
        if not (1 <= m <= 10 and 1 <= n <= 6) or m * n < 2:
            raise DraftError("줄은 10개, 칸은 6개까지 나눌 수 있습니다.")
        if len(W) + n - 1 > 12 or n > 1 and W[at] / n < 8:
            raise DraftError("칸이 너무 좁아집니다. 표 전체는 12칸까지, 한 칸은 8mm 보다 넓어야 합니다.")
        if len(rows) + m - 1 > 60:
            raise DraftError("표는 60줄까지 넣을 수 있습니다.")
        for k, r in enumerate(rows):
            for j, (c, x, _) in enumerate(list(spans(r, W))):
                if x <= at < x + (c.get("span") or 1):
                    if k == y:
                        r["c"][j + 1:j + 1] = [_new(c) for _ in range(n - 1)]
                    elif n > 1:
                        c["span"] = (c.get("span") or 1) + n - 1
                    break
        W[at:at + 1] = [W[at] / n] * n
        for _ in range(m - 1):
            rows.insert(y + 1, dict({k: v for k, v in rows[y].items() if k == "go"}, c=[
                dict(_new(c) if at <= x < at + n else {"x": "", "up": 1, "id": uid()}, **({"span": c["span"]} if c.get("span") else {})) for c, x, _ in spans(rows[y], W)]))

    # ---------------------------------------------- 화면에 보낼 것
    def state(self):
        R, d, M = self.R, self.R.d, self.M

        def txt(c):
            return {k: c[k] for k in ("id", "x", "s", "rt", "b", "me", "v") + SHAPE if c.get(k) or k == "x" or k in SHAPE and c.get(k) is not None}

        def cell(c, go, rs):
            o = txt(c)
            if rs > 1:
                o["rs"] = rs
            for k in ("bg", "h", "span"):
                if c.get(k):
                    o[k] = c[k]
            if c.get("img"):
                o["img"] = c["img"]["key"]
            if c.get("at"):
                o["at"] = c["at"]
            o["go"] = c.get("go") or go
            return o

        def block(b):
            o = {k: b[k] for k in ("id", "k", "h", "W", "line", "go", "own", "my", "photo", "pic", "toc") if b.get(k)}
            if b["k"] == "p":
                o.update(txt(b))
            if b["k"] == "t":
                o["rows"] = [{"c": [{"up": 1} if c.get("up") else cell(c, r.get("go"), downs(b["rows"], y, n)) for c, n, _ in spans(r, b["W"])], **({"page": r["page"]} if r.get("page") else {})} for y, r in enumerate(b["rows"])]
                if b.get("toc"):
                    for r in o["rows"]:                       # 작은 제목 앞의 빈칸은 화면에서 여백으로
                        r["c"][0].update(x=r["c"][0]["x"].strip(), li=4 if r["c"][0]["x"][:1] == " " else 0)
            return o
        used = {}
        for c in d["checks"]:
            for f in CT.shots(R, c["id"]):
                used.setdefault(f, []).append(c["no"])
        free = set(R.left())
        rep = d["report"]
        fields = [[g, [[b, t, self._get(b)] for b, t in L]] for g, L in CT.info_groups(R)]
        return {
            "title": "  ".join(x for x in (rep["site"], rep["obj"], rep["r"]) if x), "name": M["title"], "act": rep["act"], "demo": bool(d.get("demo")), "state": d["state"], "saved": d["saved"],
            "undo": len(self.hist), "redo": len(self.redo), "gone": len(d["ed"]["x"]), "miss": CT.missing(R),
            "pages": [[block(b) for b in pg] for pg in M["pages"]], "toc": M["toc"],
            "items": [{"id": c["id"], "no": c["no"], "n": c["n"], "q": c["q"], "sec": c["sec"], "rate": d["rate"].get(c["id"]) or "", "note": d["note"].get(c["id"]) or "", "fix": d["fixes"].get(c["id"]) or c["fix"],
                       "text": CT.text(R, c), "me": c["id"] in d["my"], "ph": CT.shots(R, c["id"])} for c in d["checks"]],
            "cons": [{"id": k, "n": CT.con_name(R, k), "x": CT.con(R, k), "me": k in d["con"]} for k in [s["id"] for s in d["secs"]] + ["all", "care"]],
            "photos": [{"f": f, "used": used.get(f, []), "free": f in free} for f in d["photos"] if not any(f in x["pages"] for r in d["refs"] for x in r["files"])],
            "srcs": [{"name": s["name"], "n": s["n"]} for s in d["srcs"]], "fields": fields,
            "old": [dict(o, id="old-" + o["id"], ph=d["put"].get("old-" + o["id"]) or []) for o in (d.get("prev") or {"list": []})["list"]],
            "acts": [{"id": "a:" + c["id"], "n": f"{c['no']}. {c['n']}", **{k: (d["acts"].get(c["id"]) or {}).get(k) or "" for k in ("day", "who", "before", "after")}} for c in d["checks"] if d["rate"].get(c["id"]) == "보완"],
            "front": {k: (d["put"].get(k) or [""])[0] for k in ("x-map", "x-view")}, "men": rep["men"], "people": [n for n in self.store.company()["lic"] if n not in [m["n"] for m in rep["men"]] + [rep["lead"]]][:6],
            "refs": [{"n": r["n"], "files": [{"name": f["name"], "n": len(f["pages"])} for f in r["files"]]} for r in d["refs"]], "sheets": [x[1] for x in d["form"]["sheets"]], "full": M["pg"]["full"], "pg": dict(M["pg"], own=sorted(d["ed"].get("g") or {}), nos=[page_no(M["pg"], n + 1, len(M["pages"])) for n in range(len(M["pages"]))]),
            "styles": d["ed"].get("s") or {}, "tocn": sum(len(v) for v in (d["ed"].get("c") or {}).values()),
            "st": {k: v[:4] for k, v in ST.items()}, "gaps": {k: v[4:] for k, v in ST.items()}}

    def _get(self, b):
        k, _, a = b.partition(":")
        return (self.R.d["report"] if k == "r" else self.R.d["inf"]).get(a) or ""
