"""BDOI 일람표 인식 — Works › Story › 일람표 의 도면(기둥1, 보1 …)에서 부재를 읽어 프로젝트 일람표에 '칸 위치'를 붙임.

· 일람표 도면 = 합본 DXF 의 한 영역 (넣을 때 원본 경로·영역을 기억) → 그 영역 글자만 읽음 (schedlist.parse_dxf rect=)
  — 평면도의 부재 표기(1G1 …)를 일람표로 잘못 읽지 않게
· 부재리스트(Auto Table 등)에 이미 있는 부재 = 이름(부호)으로 맞춰 위치(path·box·rect·도면)만 붙임 (이름만 읽혀도 OK)
· 리스트에 없는 부재 = '일람표 인식' 묶음으로 추가
· Works '인식 단면 Section' 더블클릭 → SchedBoxView: 그 일람표 도면을 띄우고 그 부재 칸을 확대 (밀기·휠 확대)
· 휴대폰: 같은 위치 정보로 '찾기 › 보기' 캡쳐본 (sync._schedule_rows → 영역만 선·글자)
"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk

from . import db
from . import schedlist as SL
from . import theme as TH

REC_KEY = "일람표 인식"
KO = {"girder": "거더", "beam": "보", "column": "기둥", "wall": "벽체", "slab": "슬래브", "masonry": "조적벽"}


def sched_sheets(info):
    """BDOI 일람표 도면 → [(aid, 이름(층/종류))]"""
    out = []
    for k, v in (info.get("bdoi_sheets") or {}).items():
        if v.get("type") == "일람표":
            try:
                out.append((int(k), v.get("story", "")))
            except ValueError:
                pass
    return out


def recognize(info, aids, log=print):
    """일람표 도면들에서 부재 읽기 → info['schedule'] 에 위치 붙이기 (info 를 고침). → 보고 dict"""
    names = dict(sched_sheets(info))
    cache, found, n_sheet, skipped = {}, [], 0, []
    for aid in aids:
        try:
            nm, res, _cs = db.load(aid)
        except Exception:       # noqa: BLE001
            continue
        path, rect = getattr(res, "source_file", "") or "", getattr(res, "region", None)
        label = names.get(aid) or nm
        if not path.lower().endswith(".dxf") or not os.path.exists(path) or not rect:
            skipped.append(f"{label} (원본 DXF·영역 없음)")
            continue
        es = SL.parse_dxf(path, log=lambda *a: None, rect=tuple(rect), cache=cache)
        n_sheet += 1
        for e in es:
            e["rect"] = [round(v) for v in rect]
            e["sheet"], e["aid"], e["loc"] = label, aid, "recog"
        log(f"  일람표 인식 {label}: 부재 {len(es)}개")
        found += es
    sched = info.setdefault("schedule", {})
    sched.pop(REC_KEY, None)                              # 전에 인식해 넣은 묶음은 새로
    lst = [e for es in sched.values() for e in es]
    by_code, by_name = {}, {}
    for e in lst:
        by_code.setdefault(str(e.get("code") or "").upper(), []).append(e)
        by_name.setdefault((str(e.get("name") or "").upper(), str(e.get("story") or "")), []).append(e)
    matched, extra, seen = 0, [], set()
    for f in found:
        key = (str(f.get("code") or "").upper(), tuple(f.get("box") or ()))
        if key in seen:
            continue
        seen.add(key)
        tg = by_code.get(key[0]) or by_name.get((str(f.get("name") or "").upper(), str(f.get("story") or "")))
        if tg:
            for t in tg:
                if t.get("box") and t.get("loc") != "recog" and t.get("path"):
                    continue                                  # 일람표 DXF 로 가져온 부재는 원래 위치 그대로
                t.update(path=f["path"], box=f["box"], rect=f["rect"], sheet=f["sheet"], aid=f["aid"], loc="recog")
                if not t.get("pos") and f.get("pos"):
                    t["pos"] = f["pos"]
                if not t.get("b") and f.get("b"):
                    t["b"], t["h"] = f.get("b"), f.get("h")
            matched += 1
        else:
            extra.append(f)
    if extra:
        sched[REC_KEY] = extra
    allv = [e for es in sched.values() for e in es]
    return {"sheets": n_sheet, "found": len(found), "matched": matched, "added": len(extra), "skipped": skipped,
            "located": sum(1 for e in allv if e.get("box")), "total": len(allv)}


def entries(info):
    return [e for es in (info.get("schedule") or {}).values() for e in es]


# --------------------------------------------------------------------------- 일람표 도면 팝업 (그 부재 칸 확대)
class SchedBoxView(tk.Toplevel):
    """일람표 도면(넣을 때 만든 이미지 — 빠름, 없으면 원본 DXF 선) 위에 그 부재 칸을 확대. 밀기 = 이동, 휠 = 확대"""

    def __init__(self, master, e, sketch=None):
        super().__init__(master)
        self.e, self.sketch = e, sketch
        self.title(f"일람표 — {e.get('code') or e.get('name')}  ·  {e.get('sheet') or e.get('file') or ''}")
        self.geometry("900x640")
        self.transient(master)
        top = ttk.Frame(self, padding=(8, 6))
        top.pack(fill="x")
        ps = e.get("pos") or []
        txt = " / ".join(f"{p.get('pos', '')} {p.get('top', '') or p.get('main', '')} {p.get('bot', '')} {p.get('stir', '') or p.get('hoop', '')}".strip()
                         for p in ps)
        ttk.Label(top, text=f"{e.get('code') or e.get('name')} · {KO.get(e.get('kind'), e.get('kind', ''))} · {SL.size_text(e)}"
                  + (f" · {txt}" if txt else ""), font=TH.FONT_B).pack(side="left")
        ttk.Button(top, text="닫기", command=self.destroy).pack(side="right")
        ttk.Button(top, text="⛶ 그 칸", command=self.home).pack(side="right", padx=4)
        ttk.Button(top, text="－", width=3, command=lambda: self.zoom(1 / 1.3)).pack(side="right")
        ttk.Button(top, text="＋", width=3, command=lambda: self.zoom(1.3)).pack(side="right", padx=4)
        self.cv = tk.Canvas(self, bg="#FFFFFF", highlightthickness=0)
        self.cv.pack(fill="both", expand=True)
        ttk.Label(self, text="밀기 = 이동 · 휠 = 확대/축소 · 주황 = 인식한 부재 칸 · 빨강 = 휴대폰 현장 스케치",
                  foreground=TH.MUTED).pack(anchor="w", padx=8, pady=2)
        self.img, self.rect, self.vec = None, None, None
        self._load()
        self.v = None
        self._tk = None
        self.cv.bind("<Configure>", lambda ev: (self.home() if self.v is None else self.draw()))
        self.cv.bind("<ButtonPress-1>", self._down)
        self.cv.bind("<B1-Motion>", self._move)
        self.cv.bind("<MouseWheel>", lambda ev: self.zoom(1.2 if ev.delta > 0 else 1 / 1.2, ev.x, ev.y))
        self.cv.bind("<Button-4>", lambda ev: self.zoom(1.2, ev.x, ev.y))
        self.cv.bind("<Button-5>", lambda ev: self.zoom(1 / 1.2, ev.x, ev.y))

    def _load(self):
        e = self.e
        aid = e.get("aid")
        try:
            if aid is not None:
                _n, res, _c = db.load(int(aid))
                p = getattr(res, "bg_image", "")
                if p and os.path.exists(p) and getattr(res, "bg_rect", None):
                    from PIL import Image
                    self.img = Image.open(p).convert("L")
                    self.rect = tuple(res.bg_rect)
        except Exception:       # noqa: BLE001
            self.img = None
        if self.img is None and e.get("path") and os.path.exists(e["path"]):
            try:
                from . import sched_dwg
                self.vec = sched_dwg.collect(e["path"])
            except Exception:       # noqa: BLE001
                self.vec = None

    def home(self):
        W, H = max(self.cv.winfo_width(), 100), max(self.cv.winfo_height(), 100)
        b = self.e.get("box") or self.e.get("rect") or (self.rect or (0, 0, 1000, 1000))
        x0, y0, x1, y1 = b
        big = self.e.get("loc") == "recog"                   # 일람표 인식 칸은 작게 잡히기도 → 둘레를 넉넉히
        mx, my = (x1 - x0) * (0.9 if big else 0.25), (y1 - y0) * (1.3 if big else 0.25)
        x0, y0, x1, y1 = x0 - mx, y0 - my, x1 + mx, y1 + my
        self.v = {"cx": (x0 + x1) / 2, "cy": (y0 + y1) / 2, "k": min(W / max(x1 - x0, 1), H / max(y1 - y0, 1))}
        self.draw()

    def zoom(self, f, sx=None, sy=None):
        if not self.v:
            return
        W, H = self.cv.winfo_width(), self.cv.winfo_height()
        sx, sy = (W / 2 if sx is None else sx), (H / 2 if sy is None else sy)
        wx, wy = self.s2w(sx, sy)
        self.v["k"] *= f
        self.v["cx"] = wx - (sx - W / 2) / self.v["k"]
        self.v["cy"] = wy + (sy - H / 2) / self.v["k"]
        self.draw()

    def s2w(self, sx, sy):
        W, H = self.cv.winfo_width(), self.cv.winfo_height()
        return self.v["cx"] + (sx - W / 2) / self.v["k"], self.v["cy"] - (sy - H / 2) / self.v["k"]

    def w2s(self, x, y):
        W, H = self.cv.winfo_width(), self.cv.winfo_height()
        return W / 2 + (x - self.v["cx"]) * self.v["k"], H / 2 - (y - self.v["cy"]) * self.v["k"]

    def _down(self, ev):
        self._p = (ev.x, ev.y, self.v["cx"], self.v["cy"])

    def _move(self, ev):
        p = getattr(self, "_p", None)
        if not p or not self.v:
            return
        self.v["cx"] = p[2] - (ev.x - p[0]) / self.v["k"]
        self.v["cy"] = p[3] + (ev.y - p[1]) / self.v["k"]
        self.draw()

    def draw(self):
        cv = self.cv
        cv.delete("all")
        if not self.v:
            return
        W, H = max(cv.winfo_width(), 50), max(cv.winfo_height(), 50)
        x0, y1 = self.s2w(0, 0)
        x1, y0 = self.s2w(W, H)
        if self.img is not None:
            from PIL import Image, ImageTk
            rx0, ry0, rx1, ry1 = self.rect
            iw, ih = self.img.size
            px = lambda x: (x - rx0) / (rx1 - rx0) * iw          # noqa: E731
            py = lambda y: (ry1 - y) / (ry1 - ry0) * ih          # noqa: E731
            box = (int(px(x0)), int(py(y1)), int(px(x1)) + 1, int(py(y0)) + 1)
            if box[2] - box[0] > 1 and box[3] - box[1] > 1:
                cr = self.img.crop(box).resize((W, H), Image.LANCZOS if (box[2] - box[0]) > W else Image.BILINEAR)
                bg = Image.new("L", cr.size, 255)
                bg.paste(cr)
                self._tk = ImageTk.PhotoImage(bg)
                cv.create_image(0, 0, anchor="nw", image=self._tk)
        elif self.vec:
            segs, texts, _c = self.vec
            n = 0
            for a in segs:
                if max(a[0], a[2]) < x0 or min(a[0], a[2]) > x1 or max(a[1], a[3]) < y0 or min(a[1], a[3]) > y1:
                    continue
                cv.create_line(*self.w2s(a[0], a[1]), *self.w2s(a[2], a[3]), fill="#334155")
                n += 1
                if n > 30000:
                    break
            for t, tx, ty, hh, rot, al in texts:
                if x0 <= tx <= x1 and y0 <= ty <= y1 and hh * self.v["k"] >= 5:
                    cv.create_text(*self.w2s(tx, ty), text=t, angle=rot, fill="#0F172A", font=(TH.FAM, max(6, int(hh * self.v["k"] * 0.8))),
                                   anchor={"c": "center", "r": "e"}.get(al, "w"))
        else:
            cv.create_text(W / 2, H / 2, text="일람표 도면(이미지·원본 DXF)을 찾을 수 없습니다", fill="#B91C1C", font=TH.FONT_B)
        b = self.e.get("box")
        if b:
            a1, a2 = self.w2s(b[0], b[3]), self.w2s(b[2], b[1])
            cv.create_rectangle(*a1, *a2, outline="#F97316", width=3)
        for st in (self.sketch or {}).get("s") or []:
            p = st.get("p") if isinstance(st, dict) else st
            if p and len(p) >= 4:
                cv.create_line(*[v for i in range(0, len(p) - 1, 2) for v in self.w2s(p[i], p[i + 1])], fill="#EF4444", width=2.5)
