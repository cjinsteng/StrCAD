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
        self.sources = {k: [] for k, _, _ in T.SOURCES}   # 자동 입력용 자료 (다음 단계)
        self.dirty = False

    # ── 구역 ──
    def add_part(self, name):
        n = 1
        ids = {p["id"] for p in self.parts}
        while f"p{n}" in ids:
            n += 1
        self.parts.append({"id": f"p{n}", "name": name})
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
        return T.FIELDS.get(T.base_key(key), {})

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
        out = []
        for _, blocks in T.FRONT_PAGES:
            out += self.keys_of_page("", blocks)
        for p in self.parts:
            for _, blocks in T.PART_PAGES:
                out += [k for k in self.keys_of_page(p["id"], blocks) if k not in out]
        return list(dict.fromkeys(out))

    def progress(self):
        ks = self.all_keys()
        return sum(1 for k in ks if self.filled(k)), len(ks)

    # ── 파일 ──
    def to_dict(self):
        return {"app": "StrCAD Structure Report", "version": VERSION,
                "saved": _dt.datetime.now().isoformat(timespec="seconds"),
                "parts": self.parts, "values": self.values, "sources": self.sources}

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
        p.path = path
        p.dirty = False
        return p
