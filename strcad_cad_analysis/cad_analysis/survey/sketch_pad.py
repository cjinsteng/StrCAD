"""추가사항 그리기 판 — ＋스케치(흰 종이) · ＋촬영본 스케치(사진 위) (어플 app.js sketchNote · photoSketchPad 와 같은 자료 모양)

스케치   : {"t": "sketch", "img": "data:image/png;base64,…", "d", "strokes": [{"c", "w"(px), "p": [[0~1, 0~1]]}]}
촬영본   : {"t": "photo", "ph": 원본, "sk": 스케치 사진, "pn", "sn", "d", "strokes": [{"c", "w"(사진 폭 비율), "p"}], "texts": [{"x", "y", "s", "c", "text"}]}
"""
from __future__ import annotations

import base64
import io
import math
import os
import tkinter as tk

from cad_analysis import theme as TH
from cad_analysis.survey import survey as SV
from cad_analysis.survey.sheet_dlg import Sheet, ask_text

PAPER = (620, 384)                                      # 어플 스케치 판 크기
PENS = [("#111827", "검정"), ("#e11d48", "빨강"), ("#2563eb", "파랑")]
PHOTO_PENS = [("#ef4444", "빨강"), ("#facc15", "노랑"), ("#3b82f6", "파랑"), ("#22c55e", "초록"), ("#111827", "검정"), ("#ffffff", "흰색")]
WIDTHS = [(0.003, "가늘게"), (0.006, "보통"), (0.012, "굵게")]
ERASE = 20


def _font(px):
    from PIL import ImageFont
    for n in ("malgunbd.ttf", "malgun.ttf", "NanumGothicBold.ttf", "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(n, max(6, int(px)))
        except OSError:
            continue
    return ImageFont.load_default()


def _line(d, pts, color, w):
    w = max(1, round(w))
    if len(pts) > 1:
        d.line(pts, fill=color, width=w, joint="curve")
    for x, y in (pts[0], pts[-1]):
        d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=color)


def render(base, strokes, texts=(), photo=False):
    """바탕 그림 위에 획 · 글자 → 새 그림 (원래 크기 그대로)"""
    from PIL import ImageDraw
    im = base.convert("RGB").copy()
    d, (W, H) = ImageDraw.Draw(im), im.size
    for s in strokes:
        _line(d, [(x * W, y * H) for x, y in s["p"]], s["c"], s["w"] * W if photo else s["w"])
    for t in texts:
        fs = max(10, t["s"] * W)
        d.text((t["x"] * W, t["y"] * H), t["text"], fill=t["c"], font=_font(fs), stroke_width=max(1, round(fs / 12)), stroke_fill="#000000" if t["c"] == "#ffffff" else "#ffffff")
    return im


class Pad:
    """on_ok(획, 글자, 합친 그림). photo = 사진 위 (펜 굵기 · 글자 · 획 지우개)"""

    def __init__(self, app, title, base, on_ok, strokes=(), texts=(), photo=False):
        self.base, self.on_ok, self.photo = base.convert("RGB"), on_ok, photo
        self.strokes = [{**s, "p": [list(q) for q in s["p"]]} for s in strokes]
        self.texts = [dict(t) for t in texts]
        self.hist = ["s"] * len(self.strokes) + ["t"] * len(self.texts)
        self.pens = PHOTO_PENS if photo else PENS
        self.col, self.wid, self.tool, self.cur, self.app = self.pens[0][0], 0.006, "pen", None, app
        k = min(app.root.winfo_screenwidth() * 0.6 / base.width, app.root.winfo_screenheight() * 0.58 / base.height, 900 / base.width)
        k = k if photo else min(k, 1)
        self.W, self.H = max(60, round(base.width * k)), max(60, round(base.height * k))
        self.title, self.msg = title, ""
        self.sheet = Sheet(app, title, self.draw, width=max(self.W, 560) + 30)

    def draw(self, s):
        s.head(self.title)
        from PIL import ImageTk
        self.cv = tk.Canvas(s.body, width=self.W, height=self.H, bg="white", highlightthickness=1, highlightbackground=TH.LINE2, cursor="pencil")
        self.cv.pack()
        self._img = ImageTk.PhotoImage(self.base.resize((self.W, self.H)), master=self.cv)
        for b, f in (("<Button-1>", self.down), ("<B1-Motion>", self.move), ("<ButtonRelease-1>", lambda e: setattr(self, "cur", None))):
            self.cv.bind(b, f)
        r1, r2 = tk.Frame(s.body, bg=s.body["bg"]), tk.Frame(s.body, bg=s.body["bg"])
        r1.pack(anchor="w", pady=(8, 2))
        r2.pack(anchor="w")
        self.btns = {}

        def b(p, key, text, cmd, dot=None):
            w = tk.Button(p, text=("● " if dot else "") + text, command=cmd, relief="flat", padx=8, pady=4, cursor="hand2", font=TH.FONT, highlightthickness=1,
                          highlightbackground=TH.LINE)
            w.pack(side="left", padx=2)
            if key:
                self.btns[key] = (w, dot)
        for c, n in self.pens:
            b(r1, ("c", c), n, lambda c=c: self.set(col=c, tool="pen" if self.tool == "eraser" else self.tool), c)
        if self.photo:
            for w, n in WIDTHS:
                b(r2, ("w", w), n, lambda w=w: self.set(wid=w))
            b(r2, ("t", "pen"), "✎ 펜", lambda: self.set(tool="pen"))
            b(r2, ("t", "text"), "T 글자", lambda: self.set(tool="text"))
        r = r2 if self.photo else r1
        b(r, ("t", "eraser"), "🧽 지우개", lambda: self.set(tool="eraser"))
        b(r, None, "↶", self.undo)
        b(r, None, "지우기", self.clear)
        self.note = tk.Label(s.body, text=self.msg, bg=s.body["bg"], fg=TH.MUTED, font=TH.FONT)
        self.note.pack(anchor="w")
        s.right("저장" if self.photo else "확인", self.ok, main=True)
        s.right("취소", s.cancel)
        self.set()
        self.paint()

    def set(self, **k):
        self.__dict__.update(k)
        for (kind, v), (w, dot) in self.btns.items():
            on = {"c": self.col == v and self.tool != "eraser", "w": self.wid == v, "t": self.tool == v}[kind]
            fg = (TH.INK if dot in ("#ffffff", "#facc15") else dot) if dot else TH.SEL_INK if on else TH.INK
            w.configure(bg=TH.SEL_BG if on else TH.CHIP, fg=fg, font=(TH.FAM, 9, "bold" if on else "normal"))
        self.note.configure(text="글자 넣을 곳을 누르세요" if self.tool == "text" else "")

    def paint(self):
        c, W, H = self.cv, self.W, self.H
        c.delete("all")
        c.create_image(0, 0, image=self._img, anchor="nw")
        for s in self.strokes:
            p = [v for x, y in s["p"] for v in (x * W, y * H)]
            w = max(1, s["w"] * W if self.photo else s["w"] * W / PAPER[0])
            if len(p) == 2:
                c.create_oval(p[0] - w / 2, p[1] - w / 2, p[0] + w / 2, p[1] + w / 2, fill=s["c"], outline="")
            else:
                c.create_line(*p, fill=s["c"], width=w, capstyle="round", joinstyle="round")
        for t in self.texts:
            f = (TH.FAM, -max(10, round(t["s"] * W)), "bold")
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                c.create_text(t["x"] * W + dx, t["y"] * H + dy, text=t["text"], anchor="nw", font=f, fill="black" if t["c"] == "#ffffff" else "white")
            c.create_text(t["x"] * W, t["y"] * H, text=t["text"], anchor="nw", font=f, fill=t["c"])

    def _pos(self, e):
        return [round(min(1, max(0, e.x / self.W)), 4), round(min(1, max(0, e.y / self.H)), 4)]

    def down(self, e):
        p = self._pos(e)
        if self.tool == "text":
            def put(v):
                if v:
                    self.texts.append({"x": p[0], "y": p[1], "s": round(self.wid * 5, 4), "c": self.col, "text": v})
                    self.hist.append("t")
                    self.paint()
            ask_text(self.app, "글자 넣기", put, hint="예: cw=0.3mm, L=1.5m")
            return
        if self.tool == "eraser" and self.photo:
            self.cur = "erase"
            self.erase(p)
            return
        er = self.tool == "eraser"                        # 흰 종이 지우개 = 굵은 흰 선 (끈 자리만 지워짐)
        self.cur = {"c": "#ffffff" if er else self.col, "w": self.wid if self.photo else ERASE if er else 3, "p": [p]}
        self.strokes.append(self.cur)
        self.hist.append("s")
        self.paint()

    def move(self, e):
        if self.cur == "erase":
            self.erase(self._pos(e))
        elif self.cur:
            self.cur["p"].append(self._pos(e))
            self.paint()

    def erase(self, p):
        """닿은 획 · 글자를 통째로"""
        r, ar = 12 / self.W, self.H / self.W
        for i in range(len(self.strokes) - 1, -1, -1):
            s = self.strokes[i]
            if any(math.hypot(x - p[0], (y - p[1]) * ar) < r + s["w"] for x, y in s["p"]):
                self.hist.append(("s", self.strokes.pop(i), i))
        for i in range(len(self.texts) - 1, -1, -1):
            t = self.texts[i]
            if t["x"] - r < p[0] < t["x"] + t["s"] * len(t["text"]) * 0.9 + r and t["y"] - r < p[1] < t["y"] + t["s"] / ar * 1.2 + r:
                self.hist.append(("t", self.texts.pop(i), i))
        self.paint()

    def undo(self):
        if not self.hist:
            return
        h = self.hist.pop()
        if h == "s":
            self.strokes.pop()
        elif h == "t":
            self.texts.pop()
        else:
            (self.strokes if h[0] == "s" else self.texts).insert(h[2], h[1])
        self.paint()

    def clear(self):
        self.strokes, self.texts, self.hist = [], [], []
        self.paint()

    def ok(self):
        if not self.strokes and not self.texts:
            self.note.configure(text="그린 것이 없습니다")
            return
        im = render(self.base, self.strokes, self.texts, self.photo)
        self.sheet.close()
        self.on_ok(self.strokes, self.texts, im)


def paper(app, on_note, old=None):
    """흰 종이 스케치 (새로 · 고치기)"""
    from PIL import Image
    base = Image.new("RGB", PAPER, "white")
    if old and not old.get("strokes") and old.get("img"):        # 획이 없는 예전 그림 = 바탕으로
        try:
            base = Image.open(io.BytesIO(base64.b64decode(old["img"].split(",", 1)[1]))).convert("RGB").resize(PAPER)
        except Exception:       # noqa: BLE001
            pass

    def done(strokes, _t, im):
        b = io.BytesIO()
        im.save(b, "PNG")
        n = {"t": "sketch", "img": "data:image/png;base64," + base64.b64encode(b.getvalue()).decode("ascii"), "d": SV.date.today().isoformat()}
        on_note(n if base.getextrema() != ((255, 255),) * 3 else {**n, "strokes": strokes})
    return Pad(app, "추가사항 — 스케치" + (" 수정" if old else ""), base, done, (old or {}).get("strokes") or ())


def on_photo(app, path, on_note, old=None):
    """사진 위 스케치 → '원본이름_스케치.jpg' (원본 폴더에 따로)"""
    from PIL import Image, ImageOps
    base = ImageOps.exif_transpose(Image.open(path)).convert("RGB")

    def done(strokes, texts, im):
        stem, n = os.path.splitext(path)[0] + "_스케치", 1
        out = stem + ".jpg"
        while os.path.exists(out):                       # 저장을 취소할 수 있으므로 예전 것은 덮어쓰지 않음
            n += 1
            out = f"{stem}{n}.jpg"
        im.save(out, "JPEG", quality=88)
        on_note({"t": "photo", "ph": path, "sk": out, "pn": os.path.basename(path), "sn": os.path.basename(out), "d": SV.date.today().isoformat(),
                 "strokes": [{**s, "w": round(s["w"], 5)} for s in strokes], "texts": texts})
    return Pad(app, "촬영본 스케치" + (" — 수정" if old else ""), base, done, (old or {}).get("strokes") or (), (old or {}).get("texts") or (), photo=True)


def type_note(app, on_ok, text=""):
    """추가사항 글 (여러 줄) — 빈 글 = 지우기"""
    def draw(s):
        s.head("추가사항 — 타이핑")
        s.text = tk.Text(s.body, width=48, height=6, font=(TH.FAM, 11), relief="flat", highlightthickness=1, highlightbackground=TH.LINE2, highlightcolor=TH.ACCENT, undo=True)
        s.text.pack(fill="x")
        s.text.insert("1.0", text)
        s.right("확인", ok, main=True)
        s.right("취소", s.cancel)
        s.after(60, lambda: s.text.winfo_exists() and s.text.focus_set())

    def ok():
        v = sh.text.get("1.0", "end").strip()
        sh.close()
        on_ok(v)
    sh = Sheet(app, "추가사항", draw, width=440)
    sh.ok = ok
    return sh
