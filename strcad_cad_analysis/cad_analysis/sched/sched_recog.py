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
import re
import tkinter as tk
from tkinter import ttk

from cad_analysis.common import db
from cad_analysis.sched import schedlist as SL
from cad_analysis import theme as TH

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


# ---- 이름(부호)만 — 배근은 Auto Table 에서. 묶음 표기 '2-5G1,2-5G1A,RG5' · 층 나눈 기둥 'C4B' · '-2C1'
_ST = r"(?:-\s?\d{1,2}|B\d{1,2}|PH\d?|R|\d{1,2})"
TOKEN_RE = re.compile(rf"^(?P<st>{_ST}(?:[-~]{_ST})?)?(?P<code>(?P<letters>[A-Z]{{1,3}})(?P<num>\d{{1,3}})(?P<suf>[A-Z]{{0,2}})(?:-\d{{1,2}})?)$")
KIND_OF = {"G": "girder", "B": "beam", "C": "column", "W": "wall", "S": "slab"}
NOT_NAME = re.compile(r"^(?:[A-Z]*D\d{2}|X\d+|Y\d+|HD\d+|SHD\d+|UHD\d+|SD\d+|FC\d+)$")


def _st_norm(t):
    t = t.replace(" ", "")
    return ("-" + t[1:]) if t.startswith("B") and t[1:].isdigit() else t


def split_names(text):
    """'2-5G1,2-5G1A,RG5' → [('2~5', 'G1', 'girder', '2-5G1'), …] — 글자 전체가 부호일 때만 (메모·설명 글자는 빼려고)"""
    t = re.sub(r"\s+", "", str(text or "").upper())
    if not t or len(t) > 60:
        return []
    out = []
    for tok in re.split(r"[,，、/·]+", t):
        if not tok:
            continue
        m = TOKEN_RE.match(tok)
        if not m or NOT_NAME.match(tok):
            return []
        kind = KIND_OF.get(m.group("letters")[-1])
        if kind is None:
            return []
        st = m.group("st") or ""
        if st:
            a, _sep, b = re.split(r"([-~])", st, maxsplit=1) if re.search(r"\d[-~]", st) or re.search(r"R[-~]", st) else (st, "", "")
            st = f"{_st_norm(a)}~{_st_norm(b)}" if b else _st_norm(a)
        out.append((st, m.group("code"), kind, tok))
    return out


def _story_num(s):
    s = str(s or "").upper().replace(" ", "")
    if s.startswith("-") and s[1:].isdigit():
        return -int(s[1:])
    if s.isdigit():
        return int(s)
    if s == "R":
        return 900
    if s.startswith("PH"):
        return 901 + int(s[2:] or 1)
    k = SL.story_key(s)
    if k.startswith("B") and k[1:].isdigit():
        return -int(k[1:])
    return int(k) if k.isdigit() else (900 if k == "R" else None)


def story_in(st, rng):
    """목록 부재 층 st 가 인식한 층(범위 '2~5' · 하나 · 빈칸=모든 층)에 드는지"""
    if not rng:
        return True
    a, _s, b = str(rng).partition("~")
    n, na, nb = _story_num(st), _story_num(a), _story_num(b or a)
    if n is None or na is None or nb is None:
        return str(st) == str(rng)
    return min(na, nb) <= n <= max(na, nb)


def find_names(texts, rect=None):
    """일람표 도면 글자 → 부호 머리 [{st, name, kind, tok, x, y, h, box}] (중복 없이: 같은 표기는 글자 큰 것 하나)"""
    if rect:
        x0, y0, x1, y1 = rect
        texts = [t for t in texts if x0 <= t[1] <= x1 and y0 <= t[2] <= y1]
    cand = []
    for s, x, y, h in texts:
        ns = split_names(s)
        if ns:
            cand.append((s, x, y, h, ns))
    if not cand:
        return []
    hs = sorted(c[3] for c in cand)
    hmed = hs[len(hs) // 2]
    cand = [c for c in cand if 0.55 * hmed <= c[3] <= 2.2 * hmed]          # 부호 글자 크기가 고른 것만 (본문 속 우연한 글자 제외)
    heads = []
    for s, x, y, h, ns in cand:
        ln = len(re.sub(r"\s+", "", s))
        heads.append({"s": s, "x": x, "y": y, "h": h, "ns": ns, "w": ln * h * 0.75})
    for hd in heads:                                    # 칸 크기 짐작: 같은 줄 이웃 머리까지, 아래 줄 머리까지
        h = hd["h"]
        row = [o for o in heads if o is not hd and abs(o["y"] - hd["y"]) < h * 1.2]
        gx = [abs(o["x"] - hd["x"]) for o in row if abs(o["x"] - hd["x"]) > h * 3]
        w = min(gx) if gx else 30 * h
        w = max(min(w, 80 * h), 14 * h, hd["w"] * 1.4)
        below = [hd["y"] - o["y"] for o in heads if o is not hd and o["y"] < hd["y"] - h * 4 and abs(o["x"] - hd["x"]) < w / 2]
        gy = min(below) if below else 24 * h
        gy = max(min(gy, 60 * h), 10 * h)
        hd["box"] = [round(hd["x"] - w / 2), round(hd["y"] - gy + 1.5 * h), round(hd["x"] + w / 2), round(hd["y"] + 2 * h)]
    best = {}
    for hd in heads:                                    # 같은 표기(층 포함)는 하나만 — 큰 글자, 위쪽 먼저
        for st, code, kind, tok in hd["ns"]:
            k = (st, code)
            o = best.get(k)
            if o is None or (hd["h"], hd["y"]) > (o["h"], o["y"]):
                best[k] = {"st": st, "name": code, "kind": kind, "tok": tok, "x": hd["x"], "y": hd["y"], "h": hd["h"], "box": hd["box"]}
    return list(best.values())


def pdf_texts_world(path, page, bg_rect):
    """PDF 낱말 → 도면 좌표 [(글자, x, y, 높이)] (넣을 때 그린 그림 범위 bg_rect 에 맞춤)"""
    from cad_analysis.recog import pdf_plan as PD
    ws, size = PD.pdf_words(path, page)
    if not ws or not size:
        return []
    x0, y0, x1, y1 = bg_rect
    kx, ky = (x1 - x0) / max(size[0], 1e-9), (y1 - y0) / max(size[1], 1e-9)
    return [(t, x0 + cx * kx, y0 + cy * ky, h * ky) for t, cx, cy, h in ws]


def recognize(info, aids, log=print):
    """일람표 도면들에서 부재 이름(부호)만 읽기 → info['schedule'] 에 위치 붙이기 (info 를 고침). → 보고 dict
    배근은 읽지 않음 (Auto Table 에서) — 이름 주변 칸을 보여 주면 PC 팝업·휴대폰 캡쳐본에서 바로 확인"""
    names = dict(sched_sheets(info))
    tcache, found, n_sheet, skipped = {}, [], 0, []
    for aid in aids:
        try:
            nm, res, _cs = db.load(aid)
        except Exception:       # noqa: BLE001
            continue
        path, rect = getattr(res, "source_file", "") or "", getattr(res, "region", None)
        label = names.get(aid) or nm
        pdf = None
        if not path.lower().endswith(".dxf"):
            from cad_analysis.survey import sheets as SH
            pdf = SH.pdf_source(res)
        if pdf and getattr(res, "bg_rect", None):           # PDF 일람표 = PDF 글자(낱말) 위치 → 도면 좌표
            texts = pdf_texts_world(pdf[0], pdf[1], tuple(res.bg_rect))
            if not texts:
                skipped.append(f"{label} (PDF 에 글자 없음 — 스캔 PDF)")
                continue
            hs = find_names(texts, tuple(rect) if rect else None)
            path = pdf[0] if not (path and os.path.exists(path)) else path
        elif not path.lower().endswith(".dxf") or not os.path.exists(path) or not rect:
            skipped.append(f"{label} (원본 DXF·PDF·영역 없음)")
            continue
        else:
            key = os.path.abspath(path)
            if key not in tcache:
                from cad_analysis.recog.dxf_loader import read_doc
                tcache[key] = SL._texts(read_doc(path).modelspace())
            hs = find_names(tcache[key], tuple(rect))
        rect = rect or tuple(res.bg_rect)
        n_sheet += 1
        for h in hs:
            found.append({"code": h["tok"], "name": h["name"], "story": h["st"], "kind": h["kind"], "file": os.path.basename(path),
                          "path": os.path.abspath(path), "box": h["box"], "rect": [round(v) for v in rect],
                          "sheet": label, "aid": aid, "loc": "recog"})
        log(f"  일람표 인식 {label}: 부재 이름 {len(hs)}개")
    # 도면이 여러 장이어도 같은 표기는 하나만
    uniq, seen = [], set()
    for f in found:
        k = (f["story"], f["name"])
        if k not in seen:
            seen.add(k)
            uniq.append(f)
    sched = info.setdefault("schedule", {})
    sched.pop(REC_KEY, None)                              # 전에 인식해 넣은 묶음은 새로
    lst = [e for es in sched.values() for e in es]
    for e in lst:                                          # 전에 인식으로 붙인 위치는 지우고 다시
        if e.get("loc") == "recog":
            for k in ("path", "box", "rect", "sheet", "aid", "loc"):
                e.pop(k, None)
    matched, extra = 0, []
    for f in uniq:
        nm = f["name"].upper()
        tg = [e for e in lst if str(e.get("name") or "").upper() == nm and story_in(e.get("story"), f["story"])]
        if not tg:
            tg = [e for e in lst if str(e.get("code") or "").upper() == f["code"].upper()]
        hit = False
        for t in tg:
            if t.get("box") and t.get("path"):
                continue                                  # 일람표 DXF 로 가져온 부재는 원래 위치 그대로
            t.update({k: f[k] for k in ("path", "box", "rect", "sheet", "aid", "loc")})
            hit = True
        if hit:
            matched += 1
        elif not tg:
            extra.append(f)
    if extra:
        sched[REC_KEY] = extra
    n_fill = fill_rebar_by_name(info)                   # 이름 같은 부재 배근 입히기
    allv = [e for es in sched.values() for e in es]
    return {"filled": n_fill, "sheets": n_sheet, "found": len(uniq), "matched": matched, "added": len(extra), "skipped": skipped,
            "located": sum(1 for e in allv if e.get("box")), "total": len(allv)}


def _has_rebar(e):
    return any(p.get(k) for p in e.get("pos") or [] for k in ("top", "bot", "stir", "main", "hoop", "vert", "horz"))


def fill_rebar_by_name(info):
    """배근 없는 부재(일람표 인식 등) ← 이름이 같은 부재(Auto Table · 일람표 분석 · 현장 확인)의 배근·크기
    같은 층(범위)에 드는 것 먼저, 없으면 이름만 같은 것. → 채운 부재 수"""
    import copy as _c
    allv = entries(info)
    donors = {}
    for e in allv:
        if _has_rebar(e):
            donors.setdefault(str(e.get("name") or "").upper(), []).append(e)
    n = 0
    for e in allv:
        if _has_rebar(e):
            continue
        ds = donors.get(str(e.get("name") or "").upper()) or []
        if not ds:
            continue
        d = next((x for x in ds if story_in(x.get("story"), e.get("story")) or story_in(e.get("story"), x.get("story"))), ds[0])
        e["pos"] = _c.deepcopy(d.get("pos") or [])
        for k in ("b", "h"):
            if not e.get(k) and d.get(k):
                e[k] = d[k]
        e["pos_from"] = d.get("code") or d.get("name")
        n += 1
    return n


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
        self.img, self.rect, self.vec, self.pdf = None, None, None, None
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
                    from cad_analysis.survey import sheets as SH
                    self.pdf = SH.pdf_source(res)               # PDF 일람표 = 확대하면 PDF 에서 선명하게
        except Exception:       # noqa: BLE001
            self.img = None
        if self.img is None and e.get("path") and os.path.exists(e["path"]):
            try:
                from cad_analysis.sched import sched_dwg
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
                ib = (max(0, box[0]), max(0, box[1]), min(iw, box[2]), min(ih, box[3]))      # 그림 밖 = 흰색 (검은 띠 없이)
                pad = Image.new("L", (box[2] - box[0], box[3] - box[1]), 255)
                if ib[2] > ib[0] and ib[3] > ib[1]:
                    pad.paste(self.img.crop(ib), (ib[0] - box[0], ib[1] - box[1]))
                bg = pad.resize((W, H), Image.LANCZOS if (box[2] - box[0]) > W else Image.BILINEAR)
                if getattr(self, "pdf", None) and (box[2] - box[0]) * 1.1 < W and box[0] >= 0 and box[1] >= 0 \
                        and box[2] <= iw and box[3] <= ih:                     # 그림보다 크게 확대 → PDF 그 부분만
                    try:
                        from cad_analysis.survey import sheets as SH
                        bg = SH.pdf_region(self.pdf, (box[0] / iw, box[1] / ih, box[2] / iw, box[3] / ih), (W, H))
                    except Exception:       # noqa: BLE001
                        self.pdf = None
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
