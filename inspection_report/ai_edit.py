# -*- coding: utf-8 -*-
"""[AI와 작업]의 손 — 보고서를 AI 가 읽을 글로 바꾸고(report), AI 가 낸 고치기를 확인하고(plan), [적용]을 누르면 넣음(apply)

번호: [T1] 글 · [B1] 표와 그림 · [X1] 지운 자리 · I1 점검 항목(보고서의 항목 번호) · P1 사진.  한 번 붙인 번호는 대화가 끝날 때까지 그대로
고치기 하나 = {kind, target, text, value, rows, why}.  할 수 있는 일 = KINDS, 새 일을 더하려면 KINDS 에 넣고 plan() 과 _put() 에 한 갈래씩
"""
import difflib
import re

from . import content as CT
from .draft import DraftError
from .edit import FONTS, _name, day_ok, put
from .report import NOS, SET, SHAPE, downs

KINDS = {
    "replace": ("글 고치기", "target(T) 의 글 전체를 text 로 바꿈"),
    "add_after": ("글 넣기", "target(T 또는 B) 뒤에 text. value = body 문단(빈 글이면 이것) · list 목록 · h3 작은 제목 · h2 절 제목 · h1 새 장 제목(새 쪽에서 시작)"),
    "delete": ("지우기", "target(T 또는 B) 의 문단이나 표나 그림을 뺌"),
    "delete_section": ("장·절 빼기", "target(제목의 T) 과 그 아래 내용을 다음 같은 단계 제목 앞까지 모두 뺌"),
    "delete_page": ("쪽 빼기", "target(쪽 번호, 예: 7) 의 내용을 모두 뺌"),
    "restore": ("되살리기", "target(X) 의 뺀 내용을 다시 넣음"),
    "add_table": ("표 넣기", "target(T 또는 B) 뒤에 새 표. rows = 줄마다 칸 글, 첫 줄은 제목 줄"),
    "set_table": ("표 고치기", "표 target(B) 를 rows 로 바꿈. 모든 줄과 칸을 제목 줄부터 빠짐없이 씀(안 바꾸는 칸은 지금 글 그대로, 번호표 없이). 줄 차례 바꾸기, 여러 칸 고치기, 줄과 칸을 한꺼번에 넣고 빼기에 씀. 자동으로 만든 표도 됨. 사진 표는 안 됨"),
    "row_add": ("줄 넣기", "target(그 줄에 있는 T) 아래에 한 줄. rows = [[칸 글, …]]"),
    "row_delete": ("줄 빼기", "target(그 줄에 있는 T) 의 줄을 뺌"),
    "col_add": ("칸 넣기", "target(그 칸에 있는 T) 오른쪽에 세로 칸. rows = [[맨 윗줄 글, 둘째 줄 글, …]]"),
    "col_delete": ("칸 빼기", "target(그 칸에 있는 T) 의 세로 칸을 뺌"),
    "cell": ("칸 모양", "표 모양. value = 합치기(target T 를 오른쪽 칸과) · 합치기 T30(target 부터 T30 까지, 두 칸을 모서리로 하는 네모 안의 칸을 모두. 위아래도 됨) · 나누기(합친 칸 T 를 처음 칸들로) · 나누기 2줄 3칸(한 칸 T 를 그만큼으로, 하나만 써도 됨) · 바탕 #FFF4CC(T) · 바탕 없음(T) · 너비 1,3,2(target B, 모든 칸의 비율)"),
    "move": ("옮기기", "target(T 또는 B) 을 value(T 또는 B) 바로 뒤로 옮김. target 이 장·절 제목이면 그 아래 내용까지 모두. 장 맨 앞에 두려면 value 에 그 제목의 T"),
    "page_break": ("쪽 나누기", "target(T 또는 B) 을 다음 쪽 맨 위에서 시작하게 함. 바로 위의 제목도 함께 넘어감. value 가 '빼기'면 나눈 것을 없애 앞에 이음"),
    "size": ("사진 크기", "따로 넣은 사진 target(B) 의 너비를 value(20~100, 종이 너비의 %) 로"),
    "add_photo": ("사진 넣기", "target(T 또는 B) 뒤에 사진 value(P) 와 설명 text"),
    "photo_in": ("사진 올리기", "사진 value(P) 를 점검 항목 target(I) 이나 '위치도' · '전경사진' 자리에. 위치도와 전경사진은 원래 사진을 바꿈. text 가 '대표'면 그 항목의 대표사진으로"),
    "photo_out": ("사진 빼기", "사진 target(P) 을 보고서에서 뺌. 파일은 남음"),
    "rate": ("평가 바꾸기", "점검 항목 target(I) 의 평가를 value(양호 · 보완 · 해당 없음) 로. 사용자가 평가를 콕 집어 말한 때만"),
    "para": ("문단 모양", "target(T, 표 전체면 B, 같은 문단 모두면 '본문' · '목록' · '장 제목' · '절 제목' · '작은 제목') 의 문단 모양. value 에 쉼표로, 숫자는 mm: 들여쓰기 4 · 내어쓰기 4(둘째 줄부터 들어감, '· ' 목록에 씀) · 왼쪽 10 · 오른쪽 5 · 위 2 · 아래 3 · 줄간격 1.8 · 처음대로. 들여쓰기 0 이면 없앰"),
    "page_set": ("쪽 모양", "보고서 모든 쪽의 여백과 쪽 번호. target 은 비움. value 에 쉼표로: 위 25 · 아래 23 · 왼쪽 20 · 오른쪽 20(여백 mm) · 머리말 12 · 꼬리말 12(종이 끝에서의 거리 mm) · 번호모양 1 또는 - 1 - 또는 1 / 9 또는 없음 · 번호자리 왼쪽/가운데/오른쪽 · 시작번호 1(표지 다음 쪽의 번호) · 처음대로. 바꿀 것만"),
    "header": ("머리말", "target = 머리말 또는 꼬리말, text = 넣을 글(비우면 없앰), value = 왼쪽 · 가운데 · 오른쪽(비우면 지금 자리) · 처음대로"),
    "toc": ("목차", "목차만 바꿈. value = 빼기(target 목차 줄 T) · 넣기(target 본문의 T 나 B 를 목차에, 목차에 쓸 글을 text 에) · 줄 넣기(target 목차 줄 T 아래에 text 를, 쪽 번호는 rows = [[번호]]) · 큰 줄 · 작은 줄(target 목차 줄 T) · 처음대로(목차 전체, target 비움). 목차 줄의 글이나 번호는 replace"),
    "style": ("모양 바꾸기", "target(T, 표 전체면 B) 글의 모양. value 에 쉼표로: 굵게 · 보통 · 기울임 · 밑줄 · 14pt · #C00000 · 바탕체 · 돋움체 · 왼쪽 · 가운데 · 오른쪽 · 줄간격 1.8"),
}
LEVEL, SPOTS, ALIGN = {"h1": 1, "h2": 2, "h3": 3}, {"위치도": "x-map", "전경사진": "x-view"}, {"왼쪽": "LEFT", "가운데": "CENTER", "오른쪽": "RIGHT", "양쪽": "JUSTIFY"}
PARA = {"들여쓰기": "ind", "내어쓰기": "ind", "왼쪽": "li", "오른쪽": "ri", "위": "sb", "아래": "sa", "줄간격": "lh"}
PAGE = {"위": "top", "아래": "bottom", "왼쪽": "left", "오른쪽": "right", "머리말": "head", "꼬리말": "foot"}
WHOLE = {"본문": "body", "목록": "list", "장 제목": "h1", "절 제목": "h2", "작은 제목": "h3"}
MANY = 60                                                     # 한 번에 받을 고치기 수


def schema():
    """propose_edits 의 입력 모양"""
    s = {"type": "string"}
    p = {"kind": {"type": "string", "enum": list(KINDS), "description": " / ".join(f"{k}: {t}" for k, (_, t) in KINDS.items())},
         "target": dict(s, description="고칠 자리의 번호. kind 마다 무엇을 쓰는지는 kind 의 설명에"), "text": dict(s, description="들어갈 글. 안 쓰면 빈 글"), "value": dict(s, description="kind 가 쓰는 값. 안 쓰면 빈 글"),
         "rows": {"type": "array", "items": {"type": "array", "items": s}, "description": "표의 글. 안 쓰면 []"}, "why": dict(s, description="무엇을 왜 바꿨는지 한 줄. 할 말이 없으면 빈 글")}
    return {"type": "object", "properties": p, "required": list(p), "additionalProperties": False}


def _cells(b):
    return [b] if b["k"] == "p" else [c for r in b.get("rows", ()) for c in r["c"]]


def _plain(b):
    """덩어리의 글 (제목은 번호를 빼고: 앞 장을 빼면 번호가 바뀌므로)"""
    if b["k"] == "p":
        return _name(b["x"]) if b["s"] in ("h1", "h2") else b["x"]
    return "\n".join(" | ".join("(사진)" if c.get("img") else c["x"] for c in r["c"]) for r in b.get("rows", ()))


def merge(old, now, new):
    """글 old 를 한쪽은 now 로, 한쪽은 new 로 바꿨을 때 둘을 합친 글.  같은 자리를 고쳤으면 None"""
    a, L = re.findall(r"\s+|[^\s]+", old), []
    for x in (now, new):
        b = re.findall(r"\s+|[^\s]+", x)
        L += [(i, j, b[p:q]) for t, i, j, p, q in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if t != "equal"]
    L.sort(key=lambda x: x[:2])
    for (i, j, x), (m, n, y) in zip(L, L[1:]):
        if (i, j, x) != (m, n, y) and m <= j:                 # 맞닿은 곳도 겹친 것으로 봄
            return None
    out, p = [], 0
    for k, (i, j, x) in enumerate(L):
        if k and L[k - 1] == L[k]:
            continue
        out += a[p:i] + x
        p = j
    return "".join(out + a[p:])


class Late(DraftError):
    """제안을 받은 뒤 그 자리가 바뀌었음.  now = 지금 글 → 화면이 그래도 할지 물어봄.  can = 그래도 할 수 있는가"""
    def __init__(self, why, now="", can=True):
        super().__init__(why)
        self.now, self.can = now, can


class Hands:
    def __init__(self, S):
        self.S, self.names, self.keys = S, {}, {}             # 자리 → 번호, 번호 → 자리

    @property
    def E(self):
        return self.S.E

    # ---------------------------------------------- 번호
    def tag(self, kind, key):
        k = kind + "|" + key
        if k not in self.names:
            self.names[k] = f"{kind}{len(self.names) + 1}"
            self.keys[self.names[k]] = (kind, key)
        return self.names[k]

    @staticmethod
    def key(c):
        return c.get("b") or c["id"]

    def cell(self, key):
        """자리 → (덩어리, 칸).  종합결론은 요약문에도 나오므로 뒤의 것"""
        L = [x for x in self.E.texts() if self.key(x[1]) == key] or [(None, None)]
        return L[-1 if str(key).startswith("c:all") else 0]

    def photos(self):
        """P번호 → 사진 파일 (붙임 서류의 쪽도 번호는 있지만 목록에는 안 나옴)"""
        return {f"P{i + 1}": f for i, f in enumerate(self.E.R.d["photos"])}

    def pages(self):
        """덩어리 → 처음 나오는 쪽"""
        out = {}
        for n, P in enumerate(self.E.M["pages"]):
            for b in P:
                if b.get("id"):
                    out.setdefault(b["id"], n + 1)
        return out

    # ---------------------------------------------- 보고서 → 글
    def report(self):
        R, out, had, page, no = self.E.R, [], set(), self.pages(), 0
        P = {f: p for p, f in self.photos().items()}

        def one(c):
            if c.get("up"):
                return "(위 칸과 합침)"
            if c.get("img"):
                return f"(사진 {P.get(c['img']['key'], '')})"
            if c.get("v") or not c.get("id") or c.get("s") == "ph":
                return c["x"]                                 # 평가(rate 로 바꿈) · 사진 자리
            t = self.tag("T", self.key(c))
            if t in had:
                return f"[{t}] (위와 같은 글)"
            had.add(t)
            return f"[{t}] {c['x'].strip() if c['id'].startswith('toc|') else c['x']}"
        for b in R.blocks:
            if b["k"] == "g":
                continue
            if page.get(b.get("id"), no) > no:
                no = page[b["id"]]
                out.append(f"({no}쪽)")
            if b["k"] == "p":
                out.append({"h1": "\n## ", "h2": "\n### ", "h3": "\n#### "}.get(b["s"], "") + one(b))
            elif b.get("toc"):
                out.append("(목차: 제목과 쪽에서 자동으로 만듦)")
                out += ["| " + " | ".join(one(c) for c in r["c"]) + " |" for r in b["rows"]]
            else:
                out.append(f"[{self.tag('B', b['id'])}] " + ("넣은 사진" if b.get("pic") else "사진 표" if b.get("photo") else "넣은 표" if b.get("own") else "표"))
                out += ["| " + " | ".join(one(c) for c in r["c"]) + " |" for r in b["rows"]]
        g = self.E.M["pg"]
        side = {v: k for k, v in ALIGN.items()}
        out.append(f"\n## 쪽 모양\n여백 위 {g['top']} 아래 {g['bottom']} 왼쪽 {g['left']} 오른쪽 {g['right']} mm · 머리말 '{self.E.M['title'] if g['hd'] is None else g['hd']}' {side[g['hda']]} · 꼬리말 '{g['ft']}' {side[g['fta']]} · "
                   f"쪽 번호 모양 '{g['no'] or '없음'}' {side[g['noa']]}, 표지 다음 쪽이 {g['n1']}")
        d, use = R.d, {}
        out.append("\n## 점검 항목")
        for c in d["checks"]:
            L = CT.shots(R, c["id"])
            for i, f in enumerate(L):
                use.setdefault(f, []).append(f"{c['no']}. {c['n']}{' 대표사진' if not i else ''}")
            out.append(f"I{c['no']}: {c['n']} · 평가 {d['rate'].get(c['id']) or '없음'} · 사진 {', '.join(P[f] for f in L if f in P) or '없음'}")
        for o in (d.get("prev") or {"list": []})["list"]:
            if o["before"]:
                use.setdefault(o["before"], []).append(f"지난 점검의 {o['n']}")
        for n, k in SPOTS.items():
            for f in d["put"].get(k) or []:
                use.setdefault(f, []).append(n)
        for b in (b for L in d["ed"]["i"].values() for b in L if b.get("f")):
            use.setdefault(b["f"], []).append("따로 넣은 사진")
        docs = {f for r in d["refs"] for x in r["files"] for f in x["pages"]}
        out.append("\n## 사진 목록")
        out += [f"{P[f]}: {', '.join(use.get(f, ['항목에 넣지 않은 사진']))}" for f in d["photos"] if f not in docs]
        gone = {}
        for b in R.gone:
            if b["k"] != "g":
                gone.setdefault(b["id"].split("/")[0], []).append(b)
        if gone:
            out.append("\n## 뺀 내용 (보고서에 나오지 않음, restore 로 되살림)")
            out += [f"[{self.tag('X', h)}] {h or '표지'}: {_plain(L[0])[:40]}{f' 등 {len(L)}개' if len(L) > 1 else ''}" for h, L in gone.items()]
        return out

    @staticmethod
    def shape(L):
        """짜임(번호의 차례와 쪽) — 달라졌으면 바뀐 줄만 보내서는 어디인지 알 수 없음"""
        return [y for x in L for y in re.findall(r"\[[TBX]\d+\]|^\(\d+쪽\)$", x)]

    # ---------------------------------------------- 고치기 확인
    def _at(self, t, only=""):
        """번호 → (덩어리, 칸 또는 None)"""
        k, key = self.keys.get(t, ("", ""))
        if k == "T" and "T" in (only or "TB"):
            b, c = self.cell(key)
            if c is not None and not c.get("v"):
                return b, c
        if k == "B" and "B" in (only or "TB"):
            b = next((b for b in self.E.R.blocks if b.get("id") == key), None)
            if b:
                return b, None
        raise DraftError("그런 자리가 없음" if not k else "그 번호에는 할 수 없는 일")

    def _real(self, t):
        i = self.keys.get(t, ("", ""))[1]
        if not i.startswith("toc|"):
            return t
        b = next((b for b in self.E.R.blocks if b["k"] == "p" and b.get("id") == i.split("|", 2)[2]), None)
        return self.tag("T", self.key(b)) if b else t

    def _item(self, t):
        c = next((c for c in self.E.R.d["checks"] if f"I{c['no']}" == t), None)
        if c is None:
            raise DraftError("그런 점검 항목이 없음")
        return c

    def _head(self, b):
        """이 덩어리가 들어 있는 제목"""
        h = ""
        for x in self.E.R.blocks:
            if x["k"] == "p" and x["s"] in ("h1", "h2"):
                h = x["x"].split("\n")[0]
            if x is b:
                return h or "표지"
        return h

    def _snap(self, ids):
        s = set(ids)
        return "\n".join(_plain(b) for b in self.E.R.blocks if b.get("id") in s and b["k"] != "g")

    def _uses(self, f):
        """사진 f 가 놓인 곳 [("at", [갈 곳, 번호]) 또는 ("id", 덩어리)]"""
        d, R = self.E.R.d, self.E.R
        ids = {c["id"] for c in d["checks"]}
        out = [("at", [i, CT.shots(R, i).index(f)]) for i in ids if f in CT.shots(R, i)]
        out += [("at", [k, L.index(f)]) for k, L in d["put"].items() if k not in ids and f in L and not (k.startswith("old-") and k[4:] in ids and f in CT.shots(R, k[4:]))]
        out += [("at", ["old-" + o["id"], "before"]) for o in (d.get("prev") or {"list": []})["list"] if o["before"] == f]
        out += [("at", ["a:" + i, k]) for i, a in d["acts"].items() for k in ("before", "after") if a.get(k) == f]
        return out + [("id", b["id"]) for L in d["ed"]["i"].values() for b in L if b.get("f") == f]

    def plan(self, q):
        """AI 가 낸 고치기 하나를 확인 → 카드로 보일 것.  할 수 없으면 DraftError(까닭)"""
        if not (isinstance(q, dict) and q.get("kind") in KINDS and all(isinstance(q.get(k), str) for k in ("target", "text", "value", "why")) and isinstance(q.get("rows"), list)
                and all(isinstance(r, list) and all(isinstance(x, str) for x in r) for r in q["rows"])):
            raise DraftError("값이 맞지 않음")
        k, t, v, E = q["kind"], q["target"].strip("[] "), q["value"].strip(), self.E
        if k not in ("replace", "toc"):                       # 목차 줄을 가리켰으면 그 줄의 제목
            t, v = self._real(t), self._real(v.strip("[] ")) if k == "move" else v
        e = {"kind": k, "to": t, "text": q["text"].strip("\n") if k == "replace" else q["text"].strip(), "v": v, "rows": [], "why": q["why"].strip(), "old": "", "where": "", "pic": "", "ids": [], "key": "", "state": "", "made": "", "note": "", "now": "", "late": ""}
        b = c = None
        if k in ("para", "page_set", "header", "toc"):
            return self._plan_form(e, q)
        if k == "style" and t[:1] == "B" or k == "cell" and v.startswith("너비"):
            b, _ = self._at(t, "B")
            e["ids"] = [b["id"]]
        elif k in ("replace", "style", "cell", "row_add", "row_delete", "col_add", "col_delete"):
            b, c = self._at(t, "T")
            e["key"], e["old"] = self.key(c), c["x"]
            if k == "replace":
                day_ok(c, e["text"])
            if k[:3] in ("row", "col"):
                self._grid_ok(b, c)
        elif k in ("add_after", "add_table", "add_photo", "delete"):
            b, c = self._at(t)
        elif k == "set_table":
            b, _ = self._at(t, "B")
        elif k in ("move", "page_break", "size"):
            b, c = self._at(t, "B" if k == "size" else "")
        elif k == "delete_section":
            b, _ = self._at(t, "T")
            if b["k"] != "p" or b["s"] not in LEVEL:
                raise DraftError("제목이 아님")
        if k in ("add_table", "set_table", "row_add", "col_add"):
            e["rows"] = [r for r in q["rows"] if r]
            if not e["rows"] or len(e["rows"]) > 60 or max(map(len, e["rows"])) > (60 if k == "col_add" else 12):
                raise DraftError("rows 는 60줄, 12칸까지. 비울 수 없음")
            if k == "add_table" and len(e["rows"]) < 2:
                raise DraftError("제목 줄만 있고 내용 줄이 없음. rows 에 내용 줄도 모두 넣음")
        if k == "add_after":
            if v not in ("", "body", "list", "h1", "h2", "h3") or not e["text"]:
                raise DraftError("value 나 text 가 맞지 않음")
        elif k == "delete":
            e["ids"] = [b["id"]]
            if c is not None and b["k"] == "t":
                raise DraftError("표의 칸은 지울 수 없음. replace 로 비우거나 표(B)나 줄을 지움")
            if c is not None and str(c.get("b") or "").startswith("c:"):
                e["key"] = c["b"]                             # 결론의 한 줄은 자료에서 뺌
        elif k == "set_table":
            e["ids"] = [b["id"]]
            try:
                A = E.align(b["id"], e["rows"])
            except DraftError as x:
                raise DraftError(f"{x} 평가는 rate 로, 사진은 photo_in 으로 바꿈") from None
            if A is None and not b.get("own"):
                e["note"] = "칸이 많이 달라져 새 표로 바꿉니다. 이 표의 글은 앞으로 점검 항목과 따로 움직입니다."
        elif k == "delete_section":
            e["ids"] = self._sect(b)
        elif k == "move":
            head = b["k"] == "p" and b["s"] in LEVEL
            e["ids"] = self._sect(b) if head else [b["id"]]
            o, _ = self._at(v.strip("[] "))
            if o["id"] in e["ids"]:
                raise DraftError("옮길 내용 안으로는 옮길 수 없음")
            if b["k"] == "p" and str(b.get("b") or "").startswith("c:"):
                raise DraftError("자동으로 쓰는 결론의 문단은 옮길 수 없음. replace 로 글의 차례를 바꿈")
            e["dest"] = v.strip("[] ")
            e["text"] = f"'{_plain(o).split(chr(10))[0][:40] or '표'}' 뒤로" if o["k"] == "p" else f"'{self._head(o)}'의 {'사진' if o.get('photo') or o.get('pic') else '표'} 뒤로"
        elif k == "page_break":
            if v not in ("", "빼기"):
                raise DraftError("value 는 비우거나 '빼기'")
            if v and not any(E.block(x).get("brk") for x in {b["id"], E.top(b["id"])}):
                raise DraftError("쪽을 나눈 곳이 아님. 앞쪽 자리가 모자라 넘어온 것")
            e["ids"], e["text"] = [b["id"]], "앞 내용에 이어서" if v else "다음 쪽 맨 위에서 시작"
        elif k == "size":
            if not b.get("pic") or not re.fullmatch(r"\d+(\.\d+)?\s*%?", v) or not 20 <= float(v.strip("% ")) <= 100:
                raise DraftError("따로 넣은 사진(B)과 20~100 만 됨. 점검 항목 사진의 크기는 쪽에 맞춰 저절로 정해짐")
            e["v"], e["text"], e["ids"] = v.strip("% "), f"너비 {v.strip('% ')}%", [b["id"]]
        elif k == "delete_page":
            m = re.fullmatch(r"(\d+)\s*쪽?", t)
            if not m or not 0 < int(m[1]) <= len(E.M["pages"]):
                raise DraftError("그런 쪽이 없음")
            e["ids"], e["where"] = E.page_ids(int(m[1]) - 1), f"{m[1]}쪽"
        elif k == "restore":
            kind, h = self.keys.get(t, ("", ""))
            e["ids"] = [x["id"] for x in E.R.gone if x["id"].split("/")[0] == h] if kind == "X" else []
            if not e["ids"]:
                raise DraftError("뺀 내용의 번호(X)가 아님")
            e["where"], e["text"] = h or "표지", "\n".join(_plain(x) for x in E.R.gone if x["id"] in e["ids"] and x["k"] != "g")
        elif k in ("add_photo", "photo_in", "photo_out"):
            e["pic"] = self.photos().get(t if k == "photo_out" else v)
            if not e["pic"]:
                raise DraftError("그런 사진이 없음")
            if k == "photo_in":
                x = None if t in SPOTS else self._item(t)
                e["go"], e["where"] = (SPOTS[t], t) if x is None else (x["id"], f"{x['no']}. {x['n']}")
                e["first"], e["text"] = e["text"].startswith("대표"), "대표사진으로" if e["text"].startswith("대표") else ""
            elif k == "photo_out":
                if not self._uses(e["pic"]):
                    raise DraftError("보고서에 넣지 않은 사진")
                e["where"] = f"사진 {t}"
        elif k == "rate":
            x = self._item(t)
            if v not in CT.RATES:
                raise DraftError("평가는 양호 · 보완 · 해당 없음")
            e.update(go=x["id"], where=f"{x['no']}. {x['n']}", old=E.R.d["rate"].get(x["id"]) or "평가 없음", text=v)
        elif k == "style":
            e["style"], e["text"] = self._style(v), v
        elif k == "cell":
            e["text"] = v
            if v.startswith("너비"):
                w = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", v)]
                if b.get("photo") or b.get("pic") or len(w) != len(b["W"]) or min(w) <= 0 or min(w) / sum(w) < 0.05:
                    raise DraftError(f"이 표의 너비는 {len(b['W'])}개를 5% 이상씩")
                e["w"] = w
            else:
                self._grid_ok(b, c)
                L = next(r["c"] for r in b["rows"] if any(x is c for x in r["c"]))
                m, o, z = re.fullmatch(r"바탕\s*(#[0-9a-fA-F]{6}|없음)", v), re.fullmatch(r"합치기\s*\[?(T\d+)\]?", v), re.fullmatch(r"나누기(?:\s*(\d+)\s*줄)?(?:\s*(\d+)\s*칸)?", v)
                whole = (c.get("span") or 1) > 1 or any(len(r["c"]) > j and r["c"][j] is c and downs(b["rows"], y, sum(x.get("span") or 1 for x in r["c"][:j])) > 1 for y, r in enumerate(b["rows"]) for j in range(len(r["c"])))
                if o:
                    b2, c2 = self._at(o[1], "T")
                    if b2 is not b or c2 is c:
                        raise DraftError("같은 표의 다른 칸이 아님")
                    e["cell"], e["end"] = {"v": "mr"}, self.key(c2)
                    e["text"] = f"'{c['x'][:20] or '빈 칸'}'부터 '{c2['x'][:20] or '빈 칸'}'까지 합치기"
                elif z and (whole or int(z[1] or 1) * int(z[2] or 1) > 1):
                    if whole and (z[1] or z[2]):
                        raise DraftError("합친 칸은 먼저 '나누기'로 풂")
                    e["cell"] = {"v": "sp", "rows": int(z[1] or 1), "cols": int(z[2] or 1)}
                elif m or v == "합치기" and L[-1] is not c:
                    e["cell"] = {"v": "bg", "bg": "" if m[1] == "없음" else m[1]} if m else {"v": "mg"}
                else:
                    raise DraftError("value 가 맞지 않거나, 오른쪽에 칸이 없거나, 합친 칸이 아님(보통 칸은 '나누기 2칸'처럼 수를 씀)")
        if e["ids"] and k != "restore":
            e["old"] = self._snap(e["ids"])
        if b is not None:
            names = {x["id"]: f"{x['no']}. {x['n']}" for x in E.R.d["checks"]}
            f, _, a = str((c or {}).get("b") or "").partition(":")
            e["where"] = self._head(b) + (f" › {names[a]}" if f in ("t", "f") and a in names else "")
        return e

    def _plan_form(self, e, q):
        """문단 모양 · 쪽 모양 · 머리말 · 목차"""
        k, t, v, E = e["kind"], e["to"], e["v"], self.E
        parts = [x.strip() for x in v.split(",") if x.strip()]
        if k == "para":
            if t in WHOLE:
                e["style"], e["where"] = WHOLE[t], f"보고서의 {t} 모두"
            else:
                b, c = self._at(t)
                if b.get("toc") or b.get("pic") and c is None:
                    raise DraftError("이 자리에는 쓸 수 없음")
                e["where"], e["old"] = self._head(b), c["x"] if c is not None else ""
                e["key"], e["ids"] = (self.key(c), []) if c is not None else ("", [b["id"]])
            e["set"], e["text"] = {}, v
            for x in parts:
                m = re.fullmatch(r"(들여쓰기|내어쓰기|왼쪽|오른쪽|위|아래|줄\s*간격)\s*(\d+(?:\.\d+)?)\s*(?:mm)?", x)
                if x == "처음대로":
                    e["set"].update({y: None for y in SHAPE})
                elif m:
                    n = float(m[2])
                    name = PARA[m[1].replace(" ", "")]
                    if n > (3 if name == "lh" else 40) or name == "lh" and n < 1:
                        raise DraftError(f"값이 너무 크거나 작음: {x}")
                    e["set"][name] = -n if m[1] == "내어쓰기" else n
                else:
                    raise DraftError(f"모르는 모양: {x}")
            if not e["set"]:
                raise DraftError("value 가 비어 있음")
        elif k == "page_set":
            e["where"], e["text"], e["set"] = "모든 쪽", v, {}
            for x in parts:
                m = re.fullmatch(r"(위|아래|왼쪽|오른쪽|머리말|꼬리말)\s*(\d+(?:\.\d+)?)\s*(?:mm)?", x)
                s = re.fullmatch(r"번호\s*모양\s*(.+)", x)
                a = re.fullmatch(r"번호\s*자리\s*(왼쪽|가운데|오른쪽)", x)
                n = re.fullmatch(r"시작\s*번호\s*(\d{1,3})", x)
                if x == "처음대로":
                    e["set"].update({y: None for y in SET if y not in ("hd", "hda", "ft", "fta")})
                elif m:
                    lo, hi = (5, 40) if PAGE[m[1]] in ("head", "foot") else (10, 50)
                    if not lo <= float(m[2]) <= hi:
                        raise DraftError(f"{m[1]} 는 {lo}~{hi}mm")
                    e["set"][PAGE[m[1]]] = float(m[2])
                elif s and (s[1] in NOS or s[1] == "없음"):
                    e["set"]["no"] = "" if s[1] == "없음" else s[1]
                elif a:
                    e["set"]["noa"] = ALIGN[a[1]]
                elif n and int(n[1]):
                    e["set"]["n1"] = int(n[1])
                else:
                    raise DraftError(f"모르는 값: {x}")
            if not e["set"]:
                raise DraftError("value 가 비어 있음")
        elif k == "header":
            if t not in ("머리말", "꼬리말") or v and v not in ("왼쪽", "가운데", "오른쪽", "처음대로"):
                raise DraftError("target 은 머리말이나 꼬리말, value 는 자리")
            a, g = "hd" if t == "머리말" else "ft", E.M["pg"]
            e["where"], e["old"] = t, (E.M["title"] if g[a] is None else g[a]) or "(없음)"
            e["set"] = {a: None, a + "a": None} if v == "처음대로" else {a: e["text"], **({a + "a": ALIGN[v]} if v else {})}
            e["text"] = "처음대로" if v == "처음대로" else (e["text"] or "(없앰)") + (f"  ({v})" if v else "")
        else:
            m = {"빼기": "del", "넣기": "add", "줄 넣기": "line", "큰 줄": "lv", "작은 줄": "lv", "처음대로": "auto"}.get(v)
            if not m:
                raise DraftError("value 가 맞지 않음")
            e["where"], e["toc"] = "목차", m
            if m != "auto":
                b, c = self._at(t)
                if bool(b.get("toc")) == (m == "add"):
                    raise DraftError("본문의 번호가 필요함" if m == "add" else "목차 줄의 T 가 필요함")
                e["at"] = c["id"] if c is not None else b["id"]
                if m == "add":
                    if f"toc|x|{b['id']}" in E.R.toc:
                        raise DraftError("이미 목차에 있음")
                    e["at"], e["text"] = b["id"], e["text"] or _plain(b).split("\n")[0][:60]
                else:
                    e["at"] = "toc|x|" + e["at"].split("|", 2)[2]
                    r = next(r for r in b["rows"] if r["c"][0]["id"] == e["at"])
                    e["old"] = "" if m == "line" else r["c"][0]["x"].strip()
                    if m == "lv" and (r["c"][0]["lv"] > 1) == (v == "작은 줄"):
                        raise DraftError(f"이미 {v}임")
                    if m == "line":
                        if not e["text"]:
                            raise DraftError("text 가 비어 있음")
                        e["no"] = str(q["rows"][0][0]).strip() if q["rows"] and q["rows"][0] else ""
                        e["note"] = f"'{r['c'][0]['x'].strip()[:40]}' 아래에 넣습니다." + (f" 쪽 번호 {e['no']}" if e["no"] else "")
                    else:
                        e["text"] = {"del": "", "lv": v}[m]
        return e

    def _grid_ok(self, b, c):
        if b["k"] != "t" or b.get("photo") or b.get("pic") or b.get("toc"):
            raise DraftError("줄과 칸을 바꿀 수 있는 표가 아님")
        if c.get("b") and len({id(x) for x, y in self.E.texts() if self.key(y) == c["b"] and x["k"] == "t"}) > 1:
            raise DraftError("여러 표에 나오는 글이라 어느 표인지 모름. 그 줄이나 칸의 다른 T 를 쓰거나 set_table 을 씀")

    def _sect(self, b):
        """제목 b 와 그 아래, 다음 같은 단계 제목 앞까지"""
        B, lv = self.E.R.blocks, LEVEL[b["s"]]
        i = next(n for n, x in enumerate(B) if x is b)
        j = next((n for n in range(i + 1, len(B)) if B[n]["k"] == "p" and LEVEL.get(B[n]["s"], 9) <= lv), len(B))
        return [x["id"] for x in B[i:j] if x.get("id")]

    @staticmethod
    def _style(v):
        o, al, lh = {}, "", 0
        for x in (x.strip() for x in v.split(",")):
            m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*pt", x)
            if x in ("굵게", "보통"):
                o["b"] = 1 if x == "굵게" else 0
            elif m:
                o["z"] = float(m[1])
            elif re.fullmatch(r"#[0-9a-fA-F]{6}", x):
                o["c"] = x
            elif x in ("기울임", "밑줄"):
                o["i" if x == "기울임" else "u"] = 1
            elif x in ("바탕체", "돋움체") and x[:-1] in FONTS:
                o["f"] = x[:-1]
            elif re.fullmatch(r"줄\s*간격\s*[1-3](\.\d+)?", x):
                lh = float(re.search(r"[\d.]+$", x)[0])
            elif x in ALIGN:
                al = ALIGN[x]
            elif x:
                raise DraftError(f"모르는 모양: {x}")
        if not o and not al and not lh:
            raise DraftError("모양이 비어 있음")
        return o, al, lh

    # ---------------------------------------------- 화면
    def spot(self, e):
        """[자리 보기]로 갈 곳: 글 칸 또는 덩어리의 id"""
        if e["made"] or e["key"]:
            b, c = self.cell(e["made"] or e["key"])
            if c:
                return c["id"]
        ids = {e["made"], *e["ids"]}
        if e["to"] in self.keys:
            ids.add(self.keys[e["to"]][1])
        b = next((b for b in self.E.R.blocks if b.get("id") in ids and b["k"] != "g"), None)
        if b is None and self.keys.get(e["to"], ("",))[0] == "T":
            b, c = self.cell(self.keys[e["to"]][1])
            return c["id"] if c else ""
        return b["id"] if b else ""

    # ---------------------------------------------- 넣기
    def apply(self, e, turn, mates, force=False):
        """고치기 하나를 보고서에.  turn 이 같으면 되돌리기 한 번.  mates = 같은 답에서 먼저 적용한 것 (같은 자리 뒤에 차례대로 넣으려고)
        제안한 뒤에 그 자리가 바뀌었으면 Late.  force = 사용자가 바뀐 것을 보고도 하겠다고 함"""
        late = []

        def fn():
            try:
                return self._put(e, mates, force)
            except Late as x:
                late.append(x)
                raise
        try:
            self.E.do({"op": "_put", "fn": fn, "c": turn})
        except DraftError:
            if late:
                raise late[0] from None
            raise

    def _find(self, e):
        """제안한 글의 지금 자리.  앞의 제안이 줄이나 문단을 넣고 빼서 번호가 밀렸으면 같은 글을 찾아감 → (덩어리, 칸)"""
        b, c = self.cell(e["key"])
        if c is not None and _name(c["x"]) == _name(e["old"]) and (c["x"] == e["old"] or c.get("s") in ("h1", "h2")):
            return b, c
        k = e["key"]
        near = k.rsplit(":", 1)[0] + ":" if k.startswith("c:") else k.split("/")[0] + "/" if "/" in k else None
        L = [(x, y) for x, y in self.E.texts() if near and e["old"].strip() and y["x"] == e["old"] and self.key(y).startswith(near)]
        if len({self.key(y) for _, y in L}) == 1:
            return L[-1]
        return b, c

    def _same(self, e, force):
        """표나 문단이 제안한 때 그대로인가"""
        now = self._snap(e["ids"])
        if now != e["old"] and not force:
            raise Late("제안한 뒤에 이 내용이 바뀌었습니다.", now, bool(now)) if now else DraftError("이미 빠진 내용입니다.")

    def _anchor(self, t, force):
        """번호 t 의 덩어리.  없어졌으면 물어보고 같은 제목의 맨 뒤"""
        try:
            return self._at(t)[0]["id"]
        except DraftError:
            h = self.keys.get(t, ("", ""))[1].split("|")[0].split("/")[0]
            L = [b["id"] for b in self.E.R.blocks if b.get("id") and b["id"].split("/")[0] == h]
            if not L or not h:
                raise DraftError("넣을 자리가 없어졌습니다. 다시 요청해 주세요.") from None
            if not force:
                raise Late(f"넣을 자리에 있던 내용이 없어졌습니다. 그래도 하면 '{h}'의 맨 뒤에 넣습니다.") from None
            return L[-1]

    def _put(self, e, mates, force):
        E, k = self.E, e["kind"]
        side = "dest" if k == "move" else "to"
        before = next((m["made"] for m in reversed(mates) if m["made"] and m.get(side) == e.get(side) and m["kind"][:3] == k[:3]), "")
        if k == "replace" or k == "style" and e["key"]:
            _, c = self._find(e)
            if c is None:
                raise DraftError("이 글이 없어졌습니다. 다시 요청해 주세요.")
            if k == "style":
                self._shape(c, e["style"])
                return
            x, now = e["text"], c["x"]
            if now != e["old"] and not (c.get("s") in ("h1", "h2") and _name(now) == _name(e["old"])):
                if now == x:
                    return                                    # 이미 그렇게 바뀌어 있음
                y = merge(e["old"], now, x)
                if y is None and not force:                   # 사람이나 앞의 제안이 고친 글은 물어보고 바꿈
                    raise Late("제안한 뒤에 이 글이 바뀌었습니다.", now)
                if y is not None and not force:
                    x, e["note"] = y, "먼저 바뀐 글과 합쳐 넣었습니다."
            E.op_text({"id": c["id"], "x": x})
        elif k == "style":
            for c in _cells(E.block(e["ids"][0])):
                if not c.get("img") and not c.get("v") and c.get("id"):
                    self._shape(c, e["style"])
        elif k == "cell":
            if e["ids"]:
                E.op_widths({"id": e["ids"][0], "w": e["w"]})
                return
            _, c = self._find(e)
            if c is None:
                raise DraftError("이 칸이 없어졌습니다. 다시 요청해 주세요.")
            if e.get("end"):
                b2, c2 = self.cell(e["end"])
                if c2 is None or b2["id"] != E.cell(c["id"])[0]["id"]:
                    raise DraftError("합칠 칸이 없어졌습니다. 다시 요청해 주세요.")
                e["cell"]["to"] = c2["id"]
            E.op_table(dict(e["cell"], id=c["id"]))
        elif k == "para":
            c = self._find(e)[1] if e["key"] else None
            if e["key"] and c is None:
                raise DraftError("이 글이 없어졌습니다. 다시 요청해 주세요.")
            E.op_shape(dict(e["set"], **({"style": e["style"]} if e.get("style") else {"ids": [c["id"]] if c else [x["id"] for x in _cells(E.block(e["ids"][0])) if x.get("id") and not x.get("img") and not x.get("up")]})))
        elif k in ("page_set", "header"):
            E.op_paper({"p": e["set"]})
        elif k == "toc":
            if e["toc"] == "line":
                i = E.op_toc({"v": "add", "id": before if before in E.R.toc else e["at"]})
                c = E.R.d["ed"]["c"]
                c.setdefault("x", {})[i.split("|", 2)[2]] = e["text"]
                if e["no"]:
                    c.setdefault("n", {})[i.split("|", 2)[2]] = e["no"]
                e["made"] = i
            else:
                E.op_toc({"v": e["toc"], "id": e.get("at"), "x": e["text"]})
        elif k in ("add_after", "add_table", "add_photo"):
            at = before
            if not at or not any(b.get("id") == at for b in E.R.blocks):
                at = self._anchor(e["to"], force)
            if k == "add_after":
                for x in e["text"].split("\n") if e["v"] in ("", "body", "list") else [e["text"]]:
                    if x.strip():
                        at = E.op_add({"after": at, "v": e["v"] or "body", "x": x.strip()})
                        E.build()
                e["made"] = at
            elif k == "add_table":
                cell = E.op_add({"after": at, "v": "table", "cells": e["rows"]})
                E.build()
                e["made"] = E.cell(cell)[0]["id"]
            else:
                e["made"] = E.op_add({"after": at, "v": "pic", "f": e["pic"], "x": e["text"]})
        elif k == "set_table":
            self._same(e, force)
            E.op_fill({"id": e["ids"][0], "cells": e["rows"]})
        elif k == "move":
            have = {b.get("id") for b in E.R.blocks}
            ids = [i for i in e["ids"] if i in have]
            if not ids:
                raise DraftError("이미 빠진 내용입니다.")
            E.op_move({"ids": ids, "after": before if before in have and before not in ids else self._anchor(e["dest"], force)})
            e["made"] = [i for i in ids if E.block(i)["k"] != "g"][-1]
        elif k == "page_break":
            E.op_break({"id": e["ids"][0], "v": 0 if e["v"] else 1})
        elif k == "size":
            E.op_size({"id": e["ids"][0], "size": e["v"]})
        elif k in ("delete", "delete_section", "delete_page"):
            if e["key"].startswith("c:"):
                _, c = self._find(e)
                if c is None:
                    raise DraftError("이미 빠진 내용입니다.")
                if c["x"] != e["old"] and not force:
                    raise Late("제안한 뒤에 이 글이 바뀌었습니다.", c["x"])
                _, a, i = c["b"].split(":")
                L = CT.con(E.R, a).split("\n")
                L.pop(int(i))
                put(E.R, "c:" + a, "\n".join(L))
            else:
                self._same(e, force)
                E.dels([i for i in e["ids"] if any(b.get("id") == i for b in E.R.blocks)])
        elif k == "restore":
            E.op_revive({"ids": e["ids"]})
        elif k in ("row_add", "row_delete", "col_add", "col_delete"):
            _, c = self.cell(before) if before and k.endswith("add") else self._find(e)
            if c is None:
                raise DraftError("이 줄이나 칸이 없어졌습니다. 다시 요청해 주세요.")
            v, bid = {"row_add": "r+", "row_delete": "r-", "col_add": "c+", "col_delete": "c-"}[k], E.cell(c["id"])[0]["id"]
            if k.endswith("delete") and c["x"] != e["old"] and not force:
                raise Late("제안한 뒤에 이 줄이나 칸의 글이 바뀌었습니다.", c["x"])
            had = {x["id"] for x in _cells(E.block(bid))}
            E.op_table({"id": c["id"], "v": v})
            E.build()
            if k.endswith("add"):
                new = [x for x in _cells(E.block(bid)) if x["id"] not in had]
                if k == "col_add":                            # 줄마다 하나씩
                    new = [next((x for x in r["c"] if x["id"] not in had), None) for r in E.block(bid)["rows"]]
                for x, t in zip(new, e["rows"][0]):
                    if x and t:
                        E.op_text({"id": x["id"], "x": t})
                e["made"] = next(x["id"] for x in new if x)
        elif k == "photo_in":
            E.op_photo({"f": e["pic"], "at": [e["go"], -1 if e["first"] else 99]})
        elif k == "photo_out":
            for _ in range(50):
                L = self._uses(e["pic"])
                if not L:
                    break
                how, x = L[0]
                E.op_unphoto({"at": x}) if how == "at" else E.op_del({"id": x})
        elif k == "rate":
            now = E.R.d["rate"].get(e["go"]) or "평가 없음"
            if now != e["old"] and now != e["v"] and not force:
                raise Late("제안한 뒤에 평가가 바뀌었습니다.", now)
            E.op_rate({"i": e["go"], "v": e["v"]})

    def _shape(self, c, st):
        """글자 모양 · 맞춤 · 줄 간격"""
        o, al, lh = st
        if o:
            self.E.op_text({"id": c["id"], "x": c["x"], "rt": [[t, dict(p, **o)] for t, p in c.get("rt") or [[c["x"], {}]]]})
        if al or lh:
            self.E.op_shape({"id": c["id"], "al": al, "lh": lh})
