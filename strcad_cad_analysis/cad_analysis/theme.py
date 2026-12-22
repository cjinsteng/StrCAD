"""StrCAD 디자인 — 색 · 글꼴 · 아이콘 · ttk 스타일을 **이 파일 한 곳**에서 정합니다.

디자인 E : 슬레이트 남색(머리줄·탭) + 노르딕 파랑(선택·주요 버튼).

- PC  : 모든 창이 아래 상수(TH.NAVY, TH.ACCENT …)와 apply() 의 ttk 스타일을 씁니다.
- 어플 : 같은 색을 CSS 변수로 씁니다 → `python -m cad_analysis.theme` 를 실행하면
         mobile/css/theme.css 가 다시 만들어집니다 (APK·설치판 빌드 때도 자동으로 실행).
색을 바꾸려면 아래 COLORS 만 고치면 됩니다.
"""
from __future__ import annotations

import os
import sys
try:                       # 어플 색(CSS)만 만들 때는 tkinter 가 없어도 됨
    import tkinter as tk
    from tkinter import ttk
except ImportError:        # pragma: no cover
    tk = ttk = None

APP_NAME = "StrCAD"
APP_SUB = "CAD Analysis"
COPYRIGHT = "© 2026 StrCAD"

# ─────────────────────────────────────────────────────────────── 색 (여기만 고치면 PC·어플 같이 바뀜)
COLORS = {
    # 머리줄 · 탭 (어두운 남색)
    "top": "#14213D",        # 맨 위 머리줄 · 상태줄
    "top2": "#1B2A4A",       # 탭 줄 · 두 번째 막대
    "top3": "#2C3B5E",       # 머리줄 안 구분선 · 눌린 탭
    "top_ink": "#FFFFFF",    # 머리줄 글자
    "top_sub": "#A9B4CC",    # 머리줄 보조 글자
    "top_hi": "#9DB6FF",     # 머리줄 강조 글자 (BDOI Manager · 체험판)
    "top_off": "#8C97AB",    # 머리줄 흐린 글자 (버전)
    # 바탕 · 선 · 글자
    "bg": "#EEF0F4",         # 앱 바탕
    "panel": "#FFFFFF",      # 카드 · 입력창 · 목록 바탕
    "soft": "#F6F7FA",       # 연한 칸 (표 머리 · 안내 상자)
    "chip": "#F5F7FA",       # 버튼 · 칩 바탕
    "hover": "#EEF2F8",      # 마우스 올림
    "press": "#E3E8F0",      # 눌림 · 홈(트랙)
    "line": "#DCE1EA",       # 테두리 · 구분선
    "line2": "#C9D0DC",      # 진한 테두리
    "ink": "#1C2433",        # 기본 글자
    "muted": "#5F6B80",      # 보조 글자
    "faint": "#8C97AB",      # 흐린 글자 · 비활성
    # 선택 · 주요 버튼 (노르딕 파랑)
    "accent": "#2F5BEA",     # 주요 버튼 · 포인트
    "accent_d": "#2449C8",   # 주요 버튼 눌림
    "accent_h": "#4570F0",   # 주요 버튼 마우스 올림
    "sel_bg": "#EAF0FF",     # 선택된 칸 바탕
    "sel_ink": "#1D3FB8",    # 선택된 칸 글자
    "sel_line": "#B7C8FA",   # 선택된 칸 테두리
    # 상태 색
    "ok": "#16A34A",         # 완료 · 편집 켜짐
    "ng": "#C2362B",         # 오류 · 삭제
    "warn": "#B45309",       # 주의 글자
    "amber": "#E9A23B",      # 손(손가락) 모드 · 주의 점
    "danger_bg": "#FDF3F2", "danger_line": "#F3C9C5",
    "ok_bg": "#EEF8F1", "ok_line": "#BBE5C8",
    # 안내 막대 (영역 선택 · 캐드선 편집 등 '지금 하는 중' 표시)
    "note_bg": "#FFF8EC", "note_line": "#F5D7A8", "note_ink": "#8A5A12",
    "input": "#FFFBEB",      # 숫자 입력 칸
    "draw_sel": "#F97316",   # 도면 위 선택 · 기준점 표시 (파랑 부재선과 잘 구분되게 주황)
}
# 조사 용도 색 (도면 번호 · 목록 점) — 어플과 같음
PURPOSE_COLORS = {"부재검측": "#D62828", "균열검토": "#EA580C", "하중조사": "#0F766E", "기타": "#64748B", "전차검토": "#16A34A"}

C = COLORS
# 이름으로 쓰는 상수 (코드에서는 TH.NAVY, TH.ACCENT … 로 씀)
NAVY, NAVY_2, NAVY_3, NAVY_L = C["top"], C["top2"], C["top3"], C["top_off"]
TOP_INK, TOP_SUB, TOP_HI = C["top_ink"], C["top_sub"], C["top_hi"]
ACCENT, ACCENT_D, ACCENT_H = C["accent"], C["accent_d"], C["accent_h"]
SEL_BG, SEL_INK, SEL_LINE = C["sel_bg"], C["sel_ink"], C["sel_line"]
SURFACE, PANEL, SOFT, CHIP, HOVER, PRESS = C["bg"], C["panel"], C["soft"], C["chip"], C["hover"], C["press"]
LINE, LINE2, INK, MUTED, FAINT = C["line"], C["line2"], C["ink"], C["muted"], C["faint"]
OK, NG, WARN, AMBER = C["ok"], C["ng"], C["warn"], C["amber"]
OK_BG, OK_LINE, DANGER_BG, DANGER_LINE = C["ok_bg"], C["ok_line"], C["danger_bg"], C["danger_line"]
NOTE_BG, NOTE_LINE, NOTE_INK = C["note_bg"], C["note_line"], C["note_ink"]
INPUT, DRAW_SEL = C["input"], C["draw_sel"]
# 예전 이름 (남색 + 주황 시절) — 다른 모듈(보고서 도우미 등)이 쓰므로 남겨 둠. 포인트 색 = 지금은 파랑
ORANGE, ORANGE_D, ORANGE_L = ACCENT, ACCENT_D, SEL_BG

# ─────────────────────────────────────────────────────────────── 글꼴
FAM = "Malgun Gothic" if sys.platform.startswith("win") else "Noto Sans CJK KR"
MONO = "Consolas" if sys.platform.startswith("win") else "DejaVu Sans Mono"
FONT = (FAM, 9)
FONT_S = (FAM, 8)
FONT_M = (FAM, 10)
FONT_B = (FAM, 10, "bold")
FONT_L = (FAM, 12, "bold")
FONT_XL = (FAM, 18, "bold")
FONT_MONO = (MONO, 9)

# ─────────────────────────────────────────────────────────────── 파일 위치
# 설치판(PyInstaller)에서는 _MEIPASS 아래에 같은 구조로 풀림
ROOT = getattr(sys, "_MEIPASS", None) if getattr(sys, "frozen", False) else None
ROOT = ROOT or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "cad_analysis", "assets")


def resource(*parts):
    """mobile/, samples/ 등 프로그램과 함께 배포되는 폴더."""
    return os.path.join(ROOT, *parts)


def asset(name):
    return os.path.join(ASSETS, name)


_img_cache = {}


def image(name):
    """PhotoImage (cached, keeps a reference)."""
    if name not in _img_cache:
        try:
            _img_cache[name] = tk.PhotoImage(file=asset(name))
        except tk.TclError:
            _img_cache[name] = None
    return _img_cache[name]


def set_icon(win):
    try:
        if sys.platform.startswith("win") and os.path.exists(asset("icon.ico")):
            win.iconbitmap(default=asset("icon.ico"))
        im = image("icon_64.png")
        if im is not None:
            win.iconphoto(True, im)
    except tk.TclError:
        pass


# ─────────────────────────────────────────────────────────────── 아이콘 (assets/icons/*.png, 선 아이콘)
# 리본 버튼 글자 맨 앞의 그림 문자 → 선 아이콘. 새 버튼은 글자 앞에 아래 그림 문자를 쓰면 아이콘이 붙습니다.
EMOJI_ICON = {
    "🆕": "file-plus", "📁": "folder", "📂": "folder-open", "🏢": "building", "💾": "save", "📊": "table", "📐": "dxf",
    "📄": "file", "↶": "undo", "↷": "redo", "⬜": "grid", "🗺": "map", "⚙": "gear", "🗂": "layers", "🔍": "search",
    "⬚": "region", "▶": "play", "✎": "edit", "🧱": "member", "▦": "slab", "⟷": "span", "📥": "import", "⏩": "batch",
    "🤖": "ai", "↻": "refresh", "📋": "list", "📑": "pages", "🔗": "link", "🔑": "key", "ℹ": "info", "📤": "export",
    "📖": "book", "⌨": "keyboard", "⊕": "target", "🧊": "cube", "📷": "camera", "📏": "ruler", "📱": "phone",
    "📶": "wifi", "👥": "users", "#": "axis", "🖼": "image", "🧩": "overlay",
}


def icon(name, white=False):
    """선 아이콘 PhotoImage (없으면 None). white=True → 파란 버튼 위 흰 아이콘"""
    return image(os.path.join("icons", name + ("_w" if white else "") + ".png"))


def split_icon(text):
    """'📂\\n도면 열기' → ('folder-open', '도면 열기'). 그림 문자가 없으면 (None, text)"""
    first, _, rest = text.partition("\n")
    key = EMOJI_ICON.get(first.strip())
    return (key, rest) if key and rest else (None, text)


def header(parent, sub, height=48):
    """창 맨 위 남색 머리줄: 파란 사각 로고 + StrCAD + 부제(연파랑) + 구분선 → 머리줄 Frame (오른쪽에 더 붙이면 됨)"""
    hd = tk.Frame(parent, bg=NAVY, height=height)
    hd.pack(fill="x")
    hd.pack_propagate(False)
    lg = tk.Frame(hd, bg=ACCENT, width=26, height=26)
    lg.pack(side="left", padx=(16, 10))
    lg.pack_propagate(False)
    im = image(os.path.join("icons", "logo_w16.png"))
    if im is not None:
        tk.Label(lg, image=im, bg=ACCENT).place(relx=.5, rely=.5, anchor="center")
    tk.Label(hd, text=APP_NAME, bg=NAVY, fg=TOP_INK, font=(FAM, 14, "bold")).pack(side="left")
    tk.Label(hd, text=sub, bg=NAVY, fg=TOP_HI, font=(FAM, 10, "bold")).pack(side="left", padx=(8, 0), pady=(3, 0))
    tk.Frame(hd, bg=NAVY_3, width=1).pack(side="left", fill="y", padx=16, pady=13)
    return hd


# ─────────────────────────────────────────────────────────────── ttk 스타일
_applied = False


def ensure(widget):
    """다른 화면(런처 등)에서 StrCAD 창을 띄울 때 스타일이 없으면 적용."""
    if not _applied:
        top = widget.winfo_toplevel()
        bg = top.cget("bg")
        apply(top)
        top.configure(bg=bg)                                    # 띄운 쪽(런처) 바탕색은 그대로


def apply(root):
    """ttk 전체 스타일 (clam 기반)."""
    global _applied
    _applied = True
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except tk.TclError:
        pass
    root.option_add("*Font", FONT)
    root.option_add("*Background", SURFACE)
    root.option_add("*selectBackground", SEL_BG)
    root.option_add("*selectForeground", SEL_INK)
    root.option_add("*Menu.activeBackground", SEL_BG)
    root.option_add("*Menu.activeForeground", SEL_INK)
    root.option_add("*Menu.background", PANEL)
    root.option_add("*Menu.relief", "flat")
    for w in ("Entry", "Spinbox", "Listbox", "Text"):          # tk 기본 입력칸: 흰 바탕 + 얇은 테두리 (누르면 파랑)
        root.option_add(f"*{w}.background", PANEL)
        root.option_add(f"*{w}.relief", "flat")
        root.option_add(f"*{w}.highlightThickness", 1)
        root.option_add(f"*{w}.highlightBackground", LINE)
        root.option_add(f"*{w}.highlightColor", ACCENT)
    root.option_add("*Button.activeBackground", HOVER)
    root.option_add("*Checkbutton.selectColor", PANEL)
    try:
        root.configure(bg=SURFACE)
    except tk.TclError:
        pass
    st.configure(".", background=SURFACE, foreground=INK, font=FONT, bordercolor=LINE, lightcolor=PANEL,
                 darkcolor=LINE, troughcolor=PRESS, focuscolor=ACCENT, selectbackground=SEL_BG,
                 selectforeground=SEL_INK, insertcolor=INK)
    st.configure("TFrame", background=SURFACE)
    st.configure("Card.TFrame", background=PANEL)
    st.configure("Rib.TFrame", background=PANEL)                       # 리본(메뉴 탭 아래 기능 줄)
    st.configure("TLabel", background=SURFACE, foreground=INK)
    st.configure("Muted.TLabel", foreground=MUTED)
    st.configure("Card.TLabel", background=PANEL)
    st.configure("Rib.TLabel", background=PANEL, foreground=INK)
    st.configure("TLabelframe", background=PANEL, bordercolor=LINE, relief="solid", borderwidth=1)
    st.configure("TLabelframe.Label", background=PANEL, foreground=INK, font=FONT_B)
    # 패널 (Works 목록 · 입력창): 흰 카드 + 굵은 제목
    st.configure("Panel.TLabelframe", background=PANEL, bordercolor=LINE, relief="solid", borderwidth=1)
    st.configure("Panel.TLabelframe.Label", background=PANEL, foreground=INK, font=(FAM, 11, "bold"))
    # 리본 묶음: 테두리 없이 제목만 (묶음 사이는 세로 구분선)
    st.configure("Grp.TLabelframe", background=PANEL, relief="flat", borderwidth=0)
    st.configure("Grp.TLabelframe.Label", background=PANEL, foreground=MUTED, font=(FAM, 9, "bold"))
    # 탭 (CAD Analysis 리본 탭): 남색 줄 위, 고른 탭 = 밝은 바탕
    st.configure("TNotebook", background=NAVY_2, borderwidth=0, tabmargins=(10, 4, 10, 0))
    st.configure("TNotebook.Tab", background=NAVY_2, foreground="#C4CCDD", padding=(16, 7), borderwidth=0,
                 font=FONT_B)
    st.map("TNotebook.Tab", background=[("selected", PANEL), ("active", NAVY_3)],
           foreground=[("selected", INK), ("active", "#FFFFFF")], expand=[("selected", (0, 2, 0, 0))])
    st.configure("Light.TNotebook", background=SURFACE)                # 창 안의 보통 탭
    st.configure("Light.TNotebook.Tab", background=CHIP, foreground=MUTED, padding=(12, 5))
    st.map("Light.TNotebook.Tab", background=[("selected", PANEL)], foreground=[("selected", SEL_INK)])
    # 버튼
    st.configure("TButton", background=PANEL, foreground=INK, bordercolor=LINE, focusthickness=0, padding=(10, 4),
                 relief="flat")
    st.map("TButton", background=[("pressed", PRESS), ("active", HOVER), ("disabled", SOFT)],
           bordercolor=[("active", LINE2)], foreground=[("disabled", FAINT)])
    st.configure("Accent.TButton", background=ACCENT, foreground="#FFFFFF", bordercolor=ACCENT, font=FONT_B)
    st.map("Accent.TButton", background=[("pressed", ACCENT_D), ("active", ACCENT_H), ("disabled", SEL_LINE)],
           bordercolor=[("active", ACCENT_H)], foreground=[("disabled", "#FFFFFF")])
    st.configure("Navy.TButton", background=NAVY, foreground="#FFFFFF", bordercolor=NAVY, font=FONT_B)
    st.map("Navy.TButton", background=[("pressed", NAVY), ("active", NAVY_2)])
    st.configure("Danger.TButton", background=DANGER_BG, foreground=NG, bordercolor=DANGER_LINE)
    st.map("Danger.TButton", background=[("active", "#FBE6E4")])
    # 리본 큰 버튼: 아이콘 위 · 글자 아래, 연한 칩 바탕 + 얇은 테두리
    st.configure("Ribbon.TButton", background=CHIP, foreground=INK, bordercolor=LINE, padding=(6, 4),
                 justify="center", font=FONT)
    st.map("Ribbon.TButton", background=[("pressed", SEL_BG), ("active", HOVER)],
           bordercolor=[("active", SEL_LINE)], foreground=[("pressed", SEL_INK)])
    st.configure("RibbonAccent.TButton", background=ACCENT, foreground="#FFFFFF", bordercolor=ACCENT,
                 padding=(6, 4), font=(FAM, 9, "bold"), justify="center")
    st.map("RibbonAccent.TButton", background=[("pressed", ACCENT_D), ("active", ACCENT_H)],
           bordercolor=[("active", ACCENT_H)])
    # 켬/끔 버튼 (Toolbutton): 켜지면 연파랑 바탕 + 파랑 글자
    st.configure("Toolbutton", background=CHIP, foreground=INK, bordercolor=LINE, padding=(8, 4), anchor="center")
    st.map("Toolbutton", background=[("selected", SEL_BG), ("active", HOVER)],
           foreground=[("selected", SEL_INK)], bordercolor=[("selected", SEL_LINE)])
    for s, bg in (("TCheckbutton", PANEL), ("Rib.TCheckbutton", PANEL), ("TRadiobutton", PANEL), ("Rib.TRadiobutton", PANEL)):
        st.configure(s, background=bg)
        st.map(s, indicatorcolor=[("selected", ACCENT), ("!selected", PANEL)], background=[("active", bg)])
    st.configure("TEntry", fieldbackground=PANEL, bordercolor=LINE, padding=3)
    st.map("TEntry", bordercolor=[("focus", ACCENT)], lightcolor=[("focus", SEL_LINE)])
    st.configure("TCombobox", fieldbackground=PANEL, bordercolor=LINE, arrowcolor=MUTED, padding=2)
    st.map("TCombobox", bordercolor=[("focus", ACCENT)], fieldbackground=[("readonly", PANEL)],
           selectbackground=[("readonly", PANEL)], selectforeground=[("readonly", INK)])
    st.configure("TSpinbox", fieldbackground=PANEL, bordercolor=LINE, arrowcolor=MUTED)
    # 목록 (Works 등): 선택 = 연파랑, 머리 = 연한 회색
    st.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=INK, rowheight=25, font=FONT,
                 bordercolor=LINE)
    st.map("Treeview", background=[("selected", SEL_BG)], foreground=[("selected", SEL_INK)])
    st.configure("Treeview.Heading", background=SOFT, foreground=MUTED, font=(FAM, 9, "bold"), relief="flat",
                 padding=(4, 5), bordercolor=LINE)
    st.map("Treeview.Heading", background=[("active", HOVER)])
    st.configure("TScrollbar", background="#D3D9E3", troughcolor=SURFACE, bordercolor=SURFACE, arrowcolor=MUTED,
                 lightcolor="#D3D9E3", darkcolor="#D3D9E3")
    st.map("TScrollbar", background=[("active", "#BFC7D4")])
    st.configure("TPanedwindow", background=LINE)
    st.configure("TProgressbar", background=ACCENT, troughcolor=PRESS, bordercolor=PRESS)
    st.configure("TSeparator", background=LINE)
    st.configure("Status.TLabel", background=NAVY, foreground="#DCE3F0", padding=(12, 4))
    return st


def paint_ribbon(w):
    """리본(흰 바탕) 안의 글자·체크·프레임을 흰 바탕 스타일로 — 묶음을 다 만든 뒤 한 번 부름."""
    for c in w.winfo_children():
        cls = c.winfo_class()
        try:
            if cls in ("TLabel", "TCheckbutton", "TFrame") and not str(c.cget("style")):
                c.configure(style="Rib." + cls)
            elif cls == "TRadiobutton" and not str(c.cget("style")):
                c.configure(style="Rib.TRadiobutton")
            elif cls in ("Frame", "Label") and str(c.cget("bg")) == SURFACE:
                c.configure(bg=PANEL)
        except tk.TclError:
            pass
        paint_ribbon(c)


# ─────────────────────────────────────────────────────────────── 어플(휴대폰 · 태블릿) 색 → CSS
def css():
    """mobile/css/theme.css 내용 — 어플은 var(--accent) 처럼 씀"""
    out = ["/* 자동 생성 파일 — 고치지 마세요. 색은 cad_analysis/theme.py 의 COLORS 에서 고친 뒤",
           "   python -m cad_analysis.theme  (strcad_cad_analysis 폴더에서) 를 실행하면 다시 만들어집니다. */",
           ":root {"]
    out += [f"  --{k.replace('_', '-')}: {v};" for k, v in COLORS.items()]
    out += [f"  --p-{i}: {v};  /* {k} */" for i, (k, v) in enumerate(PURPOSE_COLORS.items())]
    out += ['  --mono: "Roboto Mono", ui-monospace, Menlo, Consolas, monospace;', "}", ""]
    return "\n".join(out)


def write_css(path=None):
    path = path or resource("mobile", "css", "theme.css")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(css())
    return path


if __name__ == "__main__":
    print("written", write_css(sys.argv[1] if len(sys.argv) > 1 else None))
