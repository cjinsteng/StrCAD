"""도면 원본 열기 (DXF · PDF · 사진) 와 두 프로그램이 같이 쓰는 작은 도구

SourceMixin  : open_dxf · open_pdf · open_photo → 영역 고르기 화면 (ui/drawing.py DrawingApp 에 섞어 씀)
bind_list_drag · apply_section · dims_of · fully_inside : 부재 목록 끌어 놓기 · 단면 바꾸기 · 상자 선택
"""
from __future__ import annotations

import os
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from cad_analysis.recog import staged as ST
from cad_analysis import theme as TH
from cad_analysis.survey import sheets as SH
from cad_analysis.common.model import SRC_USER
from cad_analysis.recog.region import detect_plans

ST_COL = {"column": "#d62828", "wall": "#374151", "masonry": "#b45309", "girder": "#1d4ed8", "beam": "#15803d"}
GRAY, GRAY_F = "#a3a8b0", "#e5e7eb"


def bind_list_drag(app, tv, payload_fn, drop_fn):
    """Treeview 줄을 끌어 도면(캔버스)에 놓기. payload_fn(iid) → dict|None, drop_fn(payload, sx, sy)."""
    st = {"iid": None, "x": 0, "y": 0, "on": False, "prev": None}

    def is3d():
        return getattr(app, "view_mode", "2d") == "3d" and getattr(app, "v3d", None) is not None

    def target():
        return app.v3d.cv if is3d() else app.cv

    def down(e):
        # 줄을 누르면 목록 선택이 그 줄로 바뀌기 전에 지금 선택(도면 부재)을 기억 → 끌기 시작하면 되돌림
        st.update(iid=tv.identify_row(e.y), x=e.x_root, y=e.y_root, on=False,
                  prev=(list(getattr(app, "msel", []) or []), getattr(app, "sel", None),
                        list(getattr(app, "st_msel", []) or []), getattr(app, "st_sel", None), tv.selection()),
                  prev3=(set(app.v3d.sel_e), set(app.v3d.sel_n)) if is3d() else None)

    def restore():
        msel, sel, smsel, ssel, tsel = st["prev"]
        app._wskip_until = time.time() + 0.4          # 아래 selection_set 이 다시 선택을 바꾸지 않게
        try:
            tv.selection_set(tsel)
        except tk.TclError:
            pass
        if is3d() and st.get("prev3") is not None:
            app.v3d.sel_e, app.v3d.sel_n = set(st["prev3"][0]), set(st["prev3"][1])
            app.v3d._sel_changed()
            app.v3d.redraw()
            return len(app.v3d.sel_e)
        if app.mode == "stage":
            app.st_msel, app.st_sel = smsel, ssel
            app.redraw()
        elif app.mode == "result":
            app.msel, app.sel = msel, sel
            app.redraw()
        n = len(smsel if app.mode == "stage" else (msel or ([sel] if sel else [])))
        return n

    def move(e):
        if not st["iid"]:
            return
        if not st["on"] and abs(e.x_root - st["x"]) + abs(e.y_root - st["y"]) > 10:
            if payload_fn(st["iid"]) is None:
                st["iid"] = None
                return
            st["on"] = True
            st["n"] = restore() if st["prev"] is not None else 0
            tv.config(cursor="hand2")
            target().config(cursor="hand2")
        if st["on"]:
            w = app.root.winfo_containing(e.x_root, e.y_root)
            n = st.get("n", 0)
            app.status.config(text=(f"놓으면 선택한 부재 {n}개가 이 단면으로 바뀝니다" if n else
                                    "놓을 곳: 놓은 자리의 부재가 바뀝니다 (먼저 부재를 고르면 고른 부재가 바뀜)") if w is target()
                              else "도면 위로 끌어다 놓으세요")

    def up(e):
        on, iid = st["on"], st["iid"]
        st.update(iid=None, on=False)
        tv.config(cursor="")
        if is3d():
            app.v3d.cv.config(cursor="arrow")
        else:
            app._tool_changed() if hasattr(app, "_tool_changed") else app.cv.config(cursor="")
        if not on or not iid:
            return
        cv = target()
        if app.root.winfo_containing(e.x_root, e.y_root) is not cv:
            app.status.config(text="취소 (도면 밖에 놓음)")
            return
        p = payload_fn(iid)
        if p is not None:
            drop_fn(p, e.x_root - cv.winfo_rootx(), e.y_root - cv.winfo_rooty())
    tv.bind("<ButtonPress-1>", down, add="+")
    tv.bind("<B1-Motion>", move, add="+")
    tv.bind("<ButtonRelease-1>", up, add="+")


def apply_section(m, sec):
    """목록의 단면(이름·크기)을 부재에 입힘."""
    if not sec:
        return
    if sec.get("name"):
        m.name, m.name_source = sec["name"], SRC_USER
    d = sec.get("dims") or {}
    if m.kind == "column":
        if "b" in d:
            m.b, m.h = max(d["b"], d["h"]), min(d["b"], d["h"])
            m.shape = d.get("shape", "rect")
            m.diameter = d.get("dia", 0.0)
            if m.shape != "round":
                m.polygon = ST._rect(m.center, m.b, m.h, m.angle)
    else:
        if "w" in d:
            m.width = d["w"]
        elif "b" in d:
            m.width = min(d["b"], d["h"])
    m.user = True


def dims_of(m):
    if m.kind == "column":
        return {"b": m.b, "h": m.h, "shape": m.shape or "rect", "dia": m.diameter}
    return {"w": m.width}


def fully_inside(m, box):
    """부재 외곽이 상자 안에 다 들어왔는지 (드래그 선택)."""
    return all(box[0] <= x <= box[2] and box[1] <= y <= box[3] for x, y in ST.outline(m))


class SourceMixin:
    def _source_init(self):
        self._hl_axis = None
        self.drag_select = tk.BooleanVar(value=False)    # Ctrl+Shift+S : 클릭 ↔ 드래그 선택
        self.hidden_layers = set()                       # 레이어 창에서 끈 캐드 레이어
        self._roles_ok = False
        self.src_style = tk.StringVar(value=ST.STYLE_KO["dxf"])
        self._pre_bg = None           # (png, rect) 래스터 원본 그림 (미리보기·결과 배경)
        self._swatch_img = {}

    def style_key(self):
        v = self.src_style.get()
        return next((k for k, t in ST.STYLE_KO.items() if t == v), "dxf")

    def set_style(self, key):
        self.src_style.set(ST.STYLE_KO.get(key, ST.STYLE_KO["dxf"]))

    def swatch(self, color):
        im = self._swatch_img.get(color)
        if im is None:
            im = tk.PhotoImage(width=14, height=10)          # 목록 앞 작은 색 네모 (나머지는 투명)
            im.put(color, to=(3, 1, 11, 9))
            self._swatch_img[color] = im
        return im

    def toggle_drag_select(self, _e=None):
        self.drag_select.set(not self.drag_select.get())
        on = self.drag_select.get()
        self.status.config(text="왼쪽 버튼: 드래그(상자)로 여러 부재 선택" if on else "왼쪽 버튼: 클릭 선택 (드래그 = 화면 이동)")
        if hasattr(self, "sel_mode_lbl"):
            self.sel_mode_lbl.config(text=("▣ 드래그 선택" if on else "☝ 클릭 선택") + " (Ctrl+Shift+S)")
        self.redraw()
        return "break"

    def open_dxf(self):
        if self.busy or not self._confirm_discard():
            return
        path = filedialog.askopenfilename(parent=self.root, title="DXF 도면 열기",
                                          initialdir=self.cfg.get("last_dir") or None,
                                          filetypes=[("DXF / DWG", "*.dxf *.dwg"), ("모든 파일", "*.*")])
        if not path:
            return
        self.cfg["last_dir"] = os.path.dirname(path)
        self._save_cfg()
        self._pre_bg = None
        self.set_style("dxf")
        self.load_path(path)

    def open_pdf(self):
        if self.busy or not self._confirm_discard():
            return
        from cad_analysis.recog import pdf_plan as PD
        from cad_analysis.recog import pdf_vector as PV
        if not PV.available() and not self._offer_install("pdfminer.six", "PDF 벡터 선 읽기"):
            pass                                      # 설치 안 하면 그림(스캔)으로만 인식
        ok, why = PD.available()
        if not ok and not self._offer_install("pypdfium2", "PDF 쪽 그림 만들기"):
            messagebox.showwarning("PDF", why, parent=self.root)
        path = filedialog.askopenfilename(parent=self.root, title="PDF 도면 열기",
                                          initialdir=self.cfg.get("last_dir") or None,
                                          filetypes=[("PDF 도면", "*.pdf"), ("모든 파일", "*.*")])
        if not path:
            return
        self.cfg["last_dir"] = os.path.dirname(path)
        self._save_cfg()
        try:
            sizes = PD.page_sizes(path) if ok else []
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("PDF", str(e), parent=self.root)
            return
        SourceDialog(self.root, "PDF 도면 열기", self._open_pdf_go, pdf_sizes=sizes, path=path)

    def _open_pdf_go(self, o):
        from cad_analysis.recog import pdf_vector as PV
        path, page, scale, how = o["path"], o["page"], o["scale"], o["how"]
        self._pdf_page, self._pdf_scale = page, scale
        if how in ("auto", "vector") and not PV.available():
            if how == "vector":
                messagebox.showwarning("PDF", PV.MISSING_MSG, parent=self.root)
                return
            self.log("PDF 벡터 읽기 모듈(pdfminer.six)이 없어 그림으로 인식합니다 — " + PV.MISSING_HINT)

        def work():
            dd = None
            if how in ("auto", "vector") and PV.available():
                dd, info = PV.load_pdf_vector(path, page, scale, log=self.log,
                                              min_paths=1 if how == "vector" else 200)
                if dd is not None:
                    return dd, None, "pdf"
                self.log("벡터 선이 거의 없는 PDF(스캔본) → 그림으로 인식합니다.")
            return self._pdf_raster(path, page, scale)

        def done(r):
            dd, bg, style = r
            self._after_source(dd, bg, style)
        self._run_bg(work, done, "PDF 읽는 중…")

    def _offer_install(self, pkg, what):
        """모듈이 없을 때 — 소스로 실행 중이면 지금 pip 설치를 제안 (설치 파일 버전엔 들어 있음) → 설치됐으면 True"""
        import sys
        import importlib
        if getattr(sys, "frozen", False):
            messagebox.showwarning("PDF", f"{what} 모듈({pkg})이 이 설치본에 없습니다 — 최신 설치 파일로 다시 설치하세요.",
                                   parent=self.root)
            return False
        if not messagebox.askyesno("PDF", f"{what}에 필요한 모듈 '{pkg}' 이(가) 설치되어 있지 않습니다.\n"
                                          f"지금 설치할까요? (pip install {pkg})", parent=self.root):
            return False
        import subprocess
        self.status.config(text=f"{pkg} 설치 중… (잠시 기다리세요)")
        self.root.update_idletasks()
        try:
            r = subprocess.run([sys.executable, "-m", "pip", "install", pkg], capture_output=True, text=True, timeout=600)
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("PDF", f"설치 실패: {e}\n명령 프롬프트에서: pip install {pkg}", parent=self.root)
            return False
        if r.returncode != 0:
            self.log((r.stdout or "")[-800:] + (r.stderr or "")[-800:])
            messagebox.showerror("PDF", f"설치 실패 — 명령 프롬프트에서 직접: pip install {pkg}", parent=self.root)
            return False
        importlib.invalidate_caches()
        self.log(f"{pkg} 설치 완료")
        self.status.config(text=f"{pkg} 설치 완료")
        return True

    def _pdf_raster(self, path, page, scale):
        from cad_analysis.recog import pdf_plan as PD
        from cad_analysis.recog import photo_plan as PP
        import cv2
        import numpy as np
        ok, why = PP.available()
        if not ok:
            raise RuntimeError(why)
        pil, mm_px = PD.render(path, page, 5000)
        k = mm_px * float(scale)
        flat = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
        h, w = flat.shape[:2]
        texts = PD.pdf_texts(path, page, h, mm_px)
        if len(texts) < 3 and PP.ocr_available():
            texts = PP.ocr_texts(flat, log=self.log)
        layers, ext = PP.vectorize(flat, k, texts, log=self.log)
        dd = PP.to_drawing(layers, ext, path)
        png, _w, _h = SH.store_image(None, img=pil)
        return dd, (png, ext), "jpg"

    def open_photo(self):
        if self.busy or not self._confirm_discard():
            return
        from cad_analysis.recog import photo_plan as PP
        ok, why = PP.available()
        if not ok:
            messagebox.showerror("사진 열기", why + "\n\n터미널에서:  pip install -r requirements.txt", parent=self.root)
            return
        path = filedialog.askopenfilename(parent=self.root, title="도면 사진·스캔 열기",
                                          initialdir=self.cfg.get("last_dir") or None,
                                          filetypes=[("도면 사진·이미지", "*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp"),
                                                     ("모든 파일", "*.*")])
        if not path:
            return
        self.cfg["last_dir"] = os.path.dirname(path)
        self._save_cfg()
        SourceDialog(self.root, "도면 사진 열기", lambda o: self._open_photo_go(path, o), photo=True, path=path)

    def _open_photo_go(self, path, o):
        from cad_analysis.recog import photo_plan as PP
        try:
            img = PP.read_image(path)
            corners = PP.detect_corners(img) if o.get("warp") else None
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("사진 열기", str(e), parent=self.root)
            return

        def go(pts):
            def work():
                import cv2
                from PIL import Image
                if pts:
                    flat = PP.warp(img, pts)
                    k = PP.paper_k(pts, o["paper"], o["scale"])
                else:
                    flat = img
                    k = PP.mm_per_px(flat.shape[1], o["paper"], o["scale"], flat.shape[1] >= flat.shape[0])
                texts = PP.ocr_texts(flat, log=self.log) if PP.ocr_available() else []
                layers, ext = PP.vectorize(flat, k, texts, log=self.log)
                dd = PP.to_drawing(layers, ext, path)
                pil = Image.fromarray(cv2.cvtColor(flat, cv2.COLOR_BGR2RGB))
                png, _w, _h = SH.store_image(None, img=pil)
                return dd, (png, ext), "jpg"

            def done(r):
                self._after_source(*r)
            self._run_bg(work, done, "사진 도면 선 찾는 중…")
        if corners is not None:
            from PIL import Image
            import cv2
            pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
            from cad_analysis.ui.dialogs import CornerDialog
            CornerDialog(self.root, pil, corners, go)
        else:
            go(None)

    def _after_source(self, dd, bg, style):
        """PDF/사진 → DrawingData 준비 완료 → 미리보기(영역 선택)."""
        self._work_closed()
        self._pre_bg = bg
        self.set_style(style)
        self.dd, self.plans = dd, detect_plans(dd) if style != "jpg" else []
        self.res, self.members, self.sel = None, [], None
        self.db_id, self.db_name = None, ""
        self.region, self.region_label, self.sub = None, "", None
        self.undo_stack.clear(); self.redo_stack.clear()
        self._set_dirty(False)
        self._fill_tree(); self._show_info(None)
        self.mode = "preview"
        if len(self.plans) <= 1:
            self.select_region(self.plans[0] if self.plans else dd.extents, "평면 1" if self.plans else "도면 전체",
                               quiet=True)
        self.fit()
        self.log(f"{ST.STYLE_KO[style]} 준비 — 평면 {max(1, len(self.plans))}개. {self.OPEN_HINT}")
        self._preview_opened()


class SourceDialog(tk.Toplevel):
    """PDF(쪽·축척·방식) / 사진(용지·축척·모서리 맞춤) 열기 옵션."""
    SCALES = ("50", "100", "150", "200", "250", "300", "400", "500", "600")
    PAPERS = ("A0", "A1", "A2", "A3", "A4")

    def __init__(self, master, title, on_ok, pdf_sizes=None, photo=False, path=""):
        super().__init__(master)
        self.title(title)
        self.transient(master)
        self.resizable(False, False)
        self.on_ok, self.path, self.photo = on_ok, path, photo
        f = ttk.Frame(self, padding=16)
        f.pack(fill="both")
        ttk.Label(f, text=os.path.basename(path), font=TH.FONT_B).grid(row=0, column=0, columnspan=3, sticky="w")
        r = 1
        self.page = tk.IntVar(value=1)
        if pdf_sizes:
            from cad_analysis.recog import pdf_plan as PD
            ttk.Label(f, text="쪽").grid(row=r, column=0, sticky="w", pady=4)
            ttk.Spinbox(f, from_=1, to=max(1, len(pdf_sizes)), textvariable=self.page, width=6,
                        command=self._paper).grid(row=r, column=1, sticky="w")
            self.paper_lbl = ttk.Label(f, text="", foreground=TH.MUTED)
            self.paper_lbl.grid(row=r, column=2, sticky="w", padx=6)
            self.sizes = pdf_sizes
            self._pdname = PD.paper_name
            r += 1
        self.paper = tk.StringVar(value="A3")
        if photo:
            ttk.Label(f, text="용지").grid(row=r, column=0, sticky="w", pady=4)
            ttk.Combobox(f, textvariable=self.paper, values=self.PAPERS, width=6, state="readonly").grid(
                row=r, column=1, sticky="w")
            r += 1
        ttk.Label(f, text="축척 1/").grid(row=r, column=0, sticky="w", pady=4)
        self.scale = tk.StringVar(value="200" if photo else "100")
        ttk.Combobox(f, textvariable=self.scale, values=self.SCALES, width=6).grid(row=r, column=1, sticky="w")
        ttk.Label(f, text="(도면에 적힌 축척)", foreground=TH.MUTED).grid(row=r, column=2, sticky="w", padx=6)
        r += 1
        self.how = tk.StringVar(value="auto")
        self.warp = tk.BooleanVar(value=True)
        if pdf_sizes is not None and not photo:
            ttk.Label(f, text="인식 방식").grid(row=r, column=0, sticky="nw", pady=4)
            hf = ttk.Frame(f)
            hf.grid(row=r, column=1, columnspan=2, sticky="w")
            for v, t in (("auto", "자동 (CAD PDF는 벡터 선, 스캔본은 그림)"), ("vector", "벡터 선만"),
                         ("raster", "그림(래스터)으로 — 사진처럼")):
                ttk.Radiobutton(hf, text=t, value=v, variable=self.how).pack(anchor="w")
            r += 1
        if photo:
            ttk.Checkbutton(f, text="네 모서리 맞추기 (비스듬히 찍은 사진)", variable=self.warp).grid(
                row=r, column=0, columnspan=3, sticky="w", pady=4)
            r += 1
        b = ttk.Frame(f)
        b.grid(row=r, column=0, columnspan=3, sticky="e", pady=(10, 0))
        ttk.Button(b, text="취소", command=self.destroy).pack(side="right")
        ttk.Button(b, text="열기", style="Accent.TButton", command=self._ok).pack(side="right", padx=6)
        if pdf_sizes:
            self._paper()
        self.grab_set()

    def _paper(self):
        try:
            w, h = self.sizes[max(0, int(self.page.get()) - 1)]
            self.paper_lbl.config(text=f"용지 {self._pdname(w, h)} ({w:.0f}×{h:.0f}mm)")
        except (ValueError, IndexError, tk.TclError, AttributeError):
            pass

    def _ok(self):
        try:
            sc = float(self.scale.get())
            pg = max(0, int(self.page.get()) - 1)
        except (ValueError, tk.TclError):
            messagebox.showerror("열기", "축척/쪽에 숫자를 넣으세요.", parent=self)
            return
        o = {"path": self.path, "page": pg, "scale": sc, "how": self.how.get(), "paper": self.paper.get(),
             "warp": self.warp.get()}
        self.destroy()
        self.on_ok(o)
