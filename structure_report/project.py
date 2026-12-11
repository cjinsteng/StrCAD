# -*- coding: utf-8 -*-
"""구조계산서 프로젝트 파일 (.strpt = JSON) — 입력값 · 구역 · 입력 자료

입력값 key
  보고서 공통 칸 : "project_name", "revisions" …
  구역별 칸      : "p1/site", "p2/materials" …  (구역 id / 칸 이름)
입력하지 않은 칸은 template.FIELDS 의 default 를 보여 준다.
"""
import copy
import datetime as _dt
import json
import os

from . import template as T

EXT = ".strpt"
VERSION = 1


def full_key(pid, k):
    """블록 안 key → 저장 key. '=x' 는 공통 칸"""
    return k[1:] if k.startswith("=") else f"{pid}/{k}"


class ReportProject:
    def __init__(self):
        self.path = ""
        self.values = {}
        self.parts = copy.deepcopy(T.DEFAULT_PARTS)
        self.sources = {k: [] for k, _, _ in T.SOURCES}   # 자동 입력용 자료
        self.basis = {}       # 칸 key → 작성 근거 {"src", "how", "at", "edited"}
        self.folder = ""      # 자료 폴더 (이 폴더의 파일로 보고서를 만듦)
        self.dirty = False

    # ── 구역 ──
    def add_part(self, name):
        n = 1
        ids = {p["id"] for p in self.parts}
        while f"p{n}" in ids:
            n += 1
        self.parts.append({"id": f"p{n}", "name": name, "hidden": [], "titles": {}, "custom": [], "newpage": []})
        self.dirty = True
        return f"p{n}"

    def remove_part(self, pid):
        self.parts = [p for p in self.parts if p["id"] != pid]
        for k in [k for k in self.values if k.startswith(pid + "/")]:
            del self.values[k]
        self.dirty = True

    # ── 값 ──
    @staticmethod
    def field(key):
        return T.field_def(T.base_key(key))

    def get(self, key):
        if key in self.values:
            return self.values[key]
        f = self.field(key)
        if "default" in f:
            return copy.deepcopy(f["default"])
        return [] if f.get("type") in ("table", "files") else ""

    def set(self, key, value):
        if self.get(key) != value or key not in self.values:
            self.values[key] = value
            self.dirty = True

    def apply(self, pid, pr):
        """입력 자료 분석 결과(Proposal) 하나를 칸에 넣고 근거를 남김"""
        fk = full_key(pid, pr.key)
        if pr.mode == "add":
            cur = list(self.get(fk) or [])
            cur += [x for x in pr.value if x not in cur]
            self.set(fk, cur)
        else:
            self.set(fk, pr.value)
        now = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
        b = {"src": os.path.basename(pr.source), "how": pr.note, "at": now}
        if pr.mode == "add" and fk in self.basis and self.basis[fk].get("src") != b["src"]:
            old = self.basis[fk]
            b = {"src": old["src"] + " · " + b["src"], "how": old["how"] + "\n" + b["how"], "at": now}
        self.basis[fk] = b
        self.dirty = True
        return fk

    def mark_edited(self, key):
        if key in self.basis:
            self.basis[key]["edited"] = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")

    def basis_text(self, key):
        b = self.basis.get(key)
        if not b:
            return ""
        t = f"자료: {b['src']}\n방법: {b['how']}\n넣은 때: {b['at']}"
        if b.get("edited"):
            t += f"  (그 뒤 {b['edited']} 에 직접 고침)"
        return t

    def filled(self, key):
        v = self.get(key)
        t = self.field(key).get("type")
        if t == "table":
            return any(any(str(c).strip() for c in r) for r in v)
        if t == "files":
            return bool(v)
        return bool(str(v).strip())

    def keys_of_page(self, pid, blocks):
        out = []
        for b in blocks:
            out += [full_key(pid, k) for k in T.blocks_keys(b)]
        return out

    def all_keys(self):
        """보고서에 보이는 입력 칸 (뺀 절은 제외)"""
        from .outline import stream
        out = []
        for _, blocks in T.FRONT_PAGES:
            out += self.keys_of_page("", blocks)
        for p in self.parts:
            out += self.keys_of_page(p["id"], stream(p)[0])
        return list(dict.fromkeys(out))

    # ── 목차 편집 (구역별) ──
    def part(self, pid):
        p = next(x for x in self.parts if x["id"] == pid)
        for k, d in (("hidden", []), ("titles", {}), ("custom", []), ("newpage", [])):
            p.setdefault(k, d)
        return p

    def toggle(self, pid, what, hid):
        lst = self.part(pid)[what]
        if hid in lst:
            lst.remove(hid)
        else:
            lst.append(hid)
        self.dirty = True

    def rename_heading(self, pid, hid, title):
        self.part(pid)["titles"][hid] = title
        self.dirty = True

    def add_custom(self, pid, after, title, level):
        p = self.part(pid)
        n = 1
        ids = {c["id"] for x in self.parts for c in x.get("custom", [])}
        while f"c{n}" in ids:
            n += 1
        p["custom"].append({"id": f"c{n}", "title": title, "level": level, "after": after})
        self.dirty = True
        return f"c{n}"

    def remove_custom(self, pid, cid):
        p = self.part(pid)
        gone = next((c for c in p["custom"] if c["id"] == cid), {})
        p["custom"] = [c for c in p["custom"] if c["id"] != cid]
        for c in p["custom"]:                       # 이 절 뒤에 붙인 절은 이 절이 붙어 있던 곳으로
            if c.get("after") == cid:
                c["after"] = gone.get("after")
        for k in [k for k in self.values if k.startswith(f"{pid}/{cid}_")]:
            del self.values[k]
        self.dirty = True

    def progress(self):
        ks = self.all_keys()
        return sum(1 for k in ks if self.filled(k)), len(ks)

    # ── 파일 ──
    def to_dict(self):
        return {"app": "StrCAD Structure Report", "version": VERSION,
                "saved": _dt.datetime.now().isoformat(timespec="seconds"),
                "parts": self.parts, "values": self.values, "sources": self.sources,
                "basis": self.basis, "folder": self.folder}

    def save(self, path=None):
        path = path or self.path
        if not path:
            raise ValueError("저장할 파일 경로가 없습니다.")
        if not path.lower().endswith(EXT):
            path += EXT
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fp:
            json.dump(self.to_dict(), fp, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
        self.path = path
        self.dirty = False
        return path

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as fp:
            d = json.load(fp)
        p = cls()
        p.values = dict(d.get("values") or {})
        if d.get("parts"):
            p.parts = [dict(x) for x in d["parts"]]
        for k, lst in (d.get("sources") or {}).items():
            p.sources[k] = list(lst)
        p.basis = dict(d.get("basis") or {})
        p.folder = d.get("folder", "")
        p.path = path
        p.dirty = False
        return p
