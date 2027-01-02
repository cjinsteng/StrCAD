"""화면 시험에서 같이 쓰는 도면 누르기 · 끌기 · 버튼 누르기"""


def at(app, x, y):
    a, b = app.w2s(x, y)
    return int(a), int(b)


def drag(app, a, b):
    (x0, y0), (x1, y1) = at(app, *a), at(app, *b)
    app.cv.event_generate("<ButtonPress-1>", x=x0, y=y0)
    for k in (0.3, 0.7, 1):
        app.cv.event_generate("<B1-Motion>", x=int(x0 + (x1 - x0) * k), y=int(y0 + (y1 - y0) * k), state=0x100)
    app.cv.event_generate("<ButtonRelease-1>", x=x1, y=y1)
    app.root.update()


def click(app, x, y):
    a, b = at(app, x, y)
    app.cv.event_generate("<ButtonPress-1>", x=a, y=b)
    app.cv.event_generate("<ButtonRelease-1>", x=a, y=b)
    app.root.update()


def texts(w):
    out = []
    for c in w.winfo_children():
        try:
            out.append((str(c.cget("text")), c))
        except Exception:       # noqa: BLE001
            pass
        out += texts(c)
    return out


def press(w, t):
    """글자가 t 로 시작하는 버튼 누르기"""
    for s, c in sorted(texts(w), key=lambda x: "Button" not in x[1].winfo_class()):
        if s.startswith(t):
            if c.winfo_class() in ("Button", "TButton"):
                c.invoke()
            else:
                c.event_generate("<Button-1>")
            c.winfo_toplevel().update() if c.winfo_exists() else None
            return
    raise AssertionError(f"'{t}' 버튼이 없음: {[s for s, _c in texts(w)]}")


def add(app, purpose, a=(10000, 10000), b=(13000, 13000), mark="● "):
    drag(app, a, b)
    sh = app._pt_sheet
    press(sh, mark)
    press(sh, purpose)
    return app.res.surveys[-1] if app.res.surveys else None


def crack_new(app):
    """균열 추가 창: 종류 = 균열 → 새 번호 → 크기 · 사진 칸까지"""
    s = app._pt_sheet.sheet
    press(s, "균열")
    press(s, "＋ 새로")
    return app._pt_sheet


def crack(app, a=(10000, 10000), b=(13000, 13000)):
    add(app, "균열검토", a, b, "➤ ")
    return crack_new(app)
