# -*- coding: utf-8 -*-
"""[AI와 작업]의 손 — 보고서를 AI 가 읽을 글로 바꾸고(report), AI 가 낸 고치기를 확인하고(plan), [적용]을 누르면 넣음(apply)

번호: [T1] 글 · [B1] 표와 그림 · [X1] 지운 자리 · I1 점검 항목(보고서의 항목 번호) · P1 사진.  한 번 붙인 번호는 대화가 끝날 때까지 그대로
고치기 하나 = {kind, target, text, value, rows, why}.  할 수 있는 일 = KINDS, 새 일을 더하려면 KINDS 에 넣고 plan() 과 _put() 에 한 갈래씩
"""
import re

from . import content as CT
from .draft import DraftError
from .edit import _name, put

KINDS = {
    "replace": ("글 고치기", "target(T) 의 글 전체를 text 로 바꿈"),
    "add_after": ("글 넣기", "target(T 또는 B) 뒤에 text. value = body 문단(빈 글이면 이것) · list 목록 · h3 작은 제목 · h2 절 제목 · h1 새 장 제목(새 쪽에서 시작)"),
    "delete": ("지우기", "target(T 또는 B) 의 문단이나 표나 그림을 뺌"),
    "delete_section": ("장·절 빼기", "target(제목의 T) 과 그 아래 내용을 다음 같은 단계 제목 앞까지 모두 뺌"),
    "delete_page": ("쪽 빼기", "target(쪽 번호, 예: 7) 의 내용을 모두 뺌"),
    "restore": ("되살리기", "target(X) 의 뺀 내용을 다시 넣음"),
    "add_table": ("표 넣기", "target(T 또는 B) 뒤에 새 표. rows = 줄마다 칸 글, 첫 줄은 제목 줄"),
    "set_table": ("표 바꾸기", "넣은 표 target(B) 를 rows 로 통째로 바꿈. 보고서가 자동으로 만든 표에는 못 씀"),
    "row_add": ("줄 넣기", "target(그 줄에 있는 T) 아래에 한 줄. rows = [[칸 글, …]]"),
    "row_delete": ("줄 빼기", "target(그 줄에 있는 T) 의 줄을 뺌"),
    "col_add": ("칸 넣기", "target(그 칸에 있는 T) 오른쪽에 세로 칸. rows = [[맨 윗줄 글, 둘째 줄 글, …]]"),
    "col_delete": ("칸 빼기", "target(그 칸에 있는 T) 의 세로 칸을 뺌"),
    "add_photo": ("사진 넣기", "target(T 또는 B) 뒤에 사진 value(P) 와 설명 text"),
    "photo_in": ("사진 올리기", "사진 value(P) 를 점검 항목 target(I) 이나 '위치도' · '전경사진' 자리에. 위치도와 전경사진은 원래 사진을 바꿈"),
    "photo_out": ("사진 빼기", "사진 target(P) 을 보고서에서 뺌. 파일은 남음"),
    "rate": ("평가 바꾸기", "점검 항목 target(I) 의 평가를 value(양호 · 보완 · 해당 없음) 로. 사용자가 평가를 콕 집어 말한 때만"),
    "style": ("모양 바꾸기", "target(T) 글의 모양. value 에 쉼표로: 굵게 · 보통 · 14pt · #C00000 · 왼쪽 · 가운데 · 오른쪽"),
}
LEVEL, SPOTS, ALIGN = {"h1": 1, "h2": 2, "h3": 3}, {"위치도": "x-map", "전경사진": "x-view"}, {"왼쪽": "LEFT", "가운데": "CENTER", "오른쪽": "RIGHT", "양쪽": "JUSTIFY"}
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
            if c.get("img"):
                return f"(사진 {P.get(c['img']['key'], '')})"
            if c.get("v") or not c.get("id") or c.get("s") == "ph" or (c.get("s") in ("th", "tc") and not c.get("b") and not c.get("me") and "|" in c["id"]):
                return c["x"]                                 # 자동으로 채우는 칸
            t = self.tag("T", self.key(c))
            if t in had:
                return f"[{t}] (위와 같은 글)"
            had.add(t)
            return f"[{t}] {c['x']}"
        for b in R.blocks:
            if b["k"] == "g":
                continue
            if page.get(b.get("id"), no) > no:
                no = page[b["id"]]
                out.append(f"({no}쪽)")
            if b["k"] == "p":
                out.append({"h1": "\n## ", "h2": "\n### ", "h3": "\n#### "}.get(b["s"], "") + one(b))
            elif b.get("toc"):
                out.append("(목차: 제목에서 자동으로 만듦)")
            else:
                out.append(f"[{self.tag('B', b['id'])}] " + ("넣은 사진" if b.get("pic") else "사진 표" if b.get("photo") else "넣은 표" if b.get("own") else "표"))
                out += ["| " + " | ".join(one(c) for c in r["c"]) + " |" for r in b["rows"]]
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
        e = {"kind": k, "to": t, "text": q["text"].strip("\n") if k == "replace" else q["text"].strip(), "v": v, "rows": [], "why": q["why"].strip(), "old": "", "where": "", "pic": "", "ids": [], "key": "", "state": "", "made": ""}
        b = c = None
        if k in ("replace", "style", "row_add", "row_delete", "col_add", "col_delete"):
            b, c = self._at(t, "T")
            e["key"], e["old"] = self.key(c), c["x"]
            if k[:3] in ("row", "col") and (b["k"] != "t" or b.get("photo") or b.get("pic")):
                raise DraftError("줄과 칸을 바꿀 수 있는 표가 아님")
        elif k in ("add_after", "add_table", "add_photo", "delete"):
            b, c = self._at(t)
        elif k == "set_table":
            b, _ = self._at(t, "B")
            if not b.get("own") or b.get("pic"):
                raise DraftError("자동으로 만든 표는 row_add 같은 것으로 고침")
        elif k == "delete_section":
            b, _ = self._at(t, "T")
            if b["k"] != "p" or b["s"] not in LEVEL:
                raise DraftError("제목이 아님")
        if k in ("add_table", "set_table", "row_add", "col_add"):
            e["rows"] = [r for r in q["rows"] if r]
            if not e["rows"] or len(e["rows"]) > 60 or max(map(len, e["rows"])) > (60 if k == "col_add" else 12):
                raise DraftError("rows 는 60줄, 12칸까지. 비울 수 없음")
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
        elif k == "delete_section":
            B, lv = E.R.blocks, LEVEL[b["s"]]
            i = next(n for n, x in enumerate(B) if x is b)
            j = next((n for n in range(i + 1, len(B)) if B[n]["k"] == "p" and LEVEL.get(B[n]["s"], 9) <= lv), len(B))
            e["ids"] = [x["id"] for x in B[i:j] if x.get("id")]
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
        if e["ids"] and k != "restore":
            e["old"] = self._snap(e["ids"])
        if b is not None:
            names = {x["id"]: f"{x['no']}. {x['n']}" for x in E.R.d["checks"]}
            f, _, a = str((c or {}).get("b") or "").partition(":")
            e["where"] = self._head(b) + (f" › {names[a]}" if f in ("t", "f") and a in names else "")
        return e

    @staticmethod
    def _style(v):
        o, al = {}, ""
        for x in (x.strip() for x in v.split(",")):
            m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*pt", x)
            if x in ("굵게", "보통"):
                o["b"] = 1 if x == "굵게" else 0
            elif m:
                o["z"] = float(m[1])
            elif re.fullmatch(r"#[0-9a-fA-F]{6}", x):
                o["c"] = x
            elif x in ALIGN:
                al = ALIGN[x]
            elif x:
                raise DraftError(f"모르는 모양: {x}")
        if not o and not al:
            raise DraftError("모양이 비어 있음")
        return o, al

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
    def apply(self, e, turn, mates):
        """고치기 하나를 보고서에.  turn 이 같으면 되돌리기 한 번.  mates = 같은 답에서 먼저 적용한 것 (같은 자리 뒤에 차례대로 넣으려고)"""
        self.E.do({"op": "_put", "fn": lambda: self._put(e, mates), "c": turn})

    def _late(self):
        raise DraftError("제안을 받은 뒤에 이 자리가 바뀌었습니다.")

    def _put(self, e, mates):
        E, k = self.E, e["kind"]
        before = next((m["made"] for m in reversed(mates) if m["made"] and m["to"] == e["to"] and (m["kind"][:3] == e["kind"][:3])), "")
        if k in ("replace", "style"):
            _, c = self.cell(e["key"])
            if c is None or c["x"] != e["old"] and (k == "replace" and _name(c["x"]) != _name(e["old"])):
                self._late()                                  # 제안한 뒤에 사람이 고친 글은 덮어쓰지 않음
            if k == "replace":
                E.op_text({"id": c["id"], "x": e["text"]})
            else:
                o, al = e["style"]
                if o:
                    E.op_text({"id": c["id"], "x": c["x"], "rt": [[t, dict(p, **o)] for t, p in c.get("rt") or [[c["x"], {}]]]})
                if al:
                    E.op_shape({"id": c["id"], "al": al})
        elif k in ("add_after", "add_table", "add_photo"):
            at = before
            if not at or not any(b.get("id") == at for b in E.R.blocks):
                try:
                    at = self._at(e["to"])[0]["id"]
                except DraftError:
                    self._late()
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
            if self._snap(e["ids"]) != e["old"]:
                self._late()
            E.op_fill({"id": e["ids"][0], "cells": e["rows"]})
        elif k in ("delete", "delete_section", "delete_page"):
            if self._snap(e["ids"]) != e["old"]:
                self._late()
            if e["key"].startswith("c:"):
                _, a, i = e["key"].split(":")
                L = CT.con(E.R, a).split("\n")
                L.pop(int(i))
                put(E.R, "c:" + a, "\n".join(L))
            else:
                E.dels([i for i in e["ids"] if any(b.get("id") == i for b in E.R.blocks)])
        elif k == "restore":
            E.op_revive({"ids": e["ids"]})
        elif k in ("row_add", "row_delete", "col_add", "col_delete"):
            _, c = self.cell(before or e["key"])
            if c is None or not before and c["x"] != e["old"]:
                self._late()
            v, bid = {"row_add": "r+", "row_delete": "r-", "col_add": "c+", "col_delete": "c-"}[k], E.cell(c["id"])[0]["id"]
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
            E.op_photo({"f": e["pic"], "at": [e["go"], 99]})
        elif k == "photo_out":
            for _ in range(50):
                L = self._uses(e["pic"])
                if not L:
                    break
                how, x = L[0]
                E.op_unphoto({"at": x}) if how == "at" else E.op_del({"id": x})
        elif k == "rate":
            if (E.R.d["rate"].get(e["go"]) or "평가 없음") != e["old"]:
                self._late()
            E.op_rate({"i": e["go"], "v": e["v"]})
