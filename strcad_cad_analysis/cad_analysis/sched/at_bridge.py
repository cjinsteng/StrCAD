"""Auto Table(배근 일람표 모듈) ↔ CAD Analysis 연결.

· 일람표 가져오기: Auto Table 의 가져오기(작업파일 .atbl · CAD DXF · 엑셀 · TXT · MIDAS MGT · PDF)로 읽고
  → 일람표 항목(entry)으로 바꿔 프로젝트에 넣음.  CAD DXF 는 schedlist(치수선·부호 위치) 결과로 단면 크기·종류를 보충
· 항목마다 Auto Table 행을 같이 들고 있음 (entry["at"] = {"type": beam|column|wall|slab, "row": {...}})
  → 부재 정보 창에서 단면 그림(Auto Table sections)과 고치기, Auto Table 창으로 보내 고치고 다시 받기
"""
from __future__ import annotations

from cad_analysis import theme as TH
import os
import sys

from cad_analysis.sched import schedlist as SL

_AT_OK = None


def available():
    """at_core (Auto Table) 를 import 할 수 있게 경로를 잡음 → True/False"""
    global _AT_OK
    if _AT_OK is not None:
        return _AT_OK
    try:
        import at_core  # noqa: F401
        _AT_OK = True
        return True
    except Exception:       # noqa: BLE001
        pass
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # cad_analysis/ (이 파일은 cad_analysis/sched/)
    cands = [os.path.join(here, "..", "..", "autotable"), os.path.join(here, "..", "autotable"),
             os.path.join(getattr(sys, "_MEIPASS", here), "autotable"), os.path.join(os.getcwd(), "autotable")]
    for c in cands:
        c = os.path.abspath(c)
        if os.path.isdir(os.path.join(c, "at_core")):
            if c not in sys.path:
                sys.path.insert(0, c)
            try:
                import at_core  # noqa: F401
                _AT_OK = True
                return True
            except Exception:       # noqa: BLE001
                continue
    _AT_OK = False
    return False


def _M():
    available()
    from at_core import model as M
    return M


# ---------------------------------------------------------------------------- 행 ↔ 항목
ZONES = {"양단/중앙": (("단부", "e_"), ("중앙", "m_")), "전단면": (("전체", "e_"),),
         "외단/중앙/내단": (("외단", "e_"), ("중앙", "m_"), ("내단", "j_"))}
AT_TYPE = {"column": "column", "girder": "beam", "beam": "beam", "wall": "wall", "slab": "slab"}


def _num(v):
    try:
        f = float(str(v).replace(",", "").strip())
        return f if f > 0 else None
    except (TypeError, ValueError):
        return None


def _val(v):
    v = (v or "").strip()
    return "" if v in ("-", "—", "–", "－") else v


def row_to_entry(mtype, row, file=""):
    """Auto Table 행 → 일람표 항목 (없으면 None)"""
    name = (row.get("name") or "").strip()
    pc = SL.parse_code(name)
    if not pc:
        return None
    st, code, kind = pc
    if mtype == "column":
        kind = "column"
    elif mtype == "wall":
        kind = "wall"
    elif mtype == "slab":
        kind = "slab"
    elif kind not in ("girder", "beam"):
        kind = "girder" if "G" in code[:3] else "beam"
    if not st and mtype in ("column", "wall") and (row.get("floor") or "").strip():
        st = (row.get("floor") or "").strip()            # 층 칸 (기둥·벽 일람표)
    b, h = _num(row.get("b")), _num(row.get("h"))
    if mtype == "beam":
        pos = []
        for pname, pre in ZONES.get(row.get("kind") or "양단/중앙", ZONES["양단/중앙"]):
            pos.append({"pos": pname, "b": b, "h": h, "top": _val(row.get(pre + "top")),
                        "bot": _val(row.get(pre + "bot")), "stir": _val(row.get(pre + "stir"))})
    elif mtype == "column":
        if b and h and h > b:
            pass
        pos = [{"pos": "전체", "b": b, "h": h, "main": _val(row.get("main")),
                "hoop": _val(row.get("hoop_e")) or _val(row.get("hoop_m"))}]
    elif mtype == "wall":
        b = _num(row.get("t"))
        pos = [{"pos": "전체", "b": b, "vert": _val(row.get("vert")), "horz": _val(row.get("horz"))}]
    else:
        b = _num(row.get("t"))
        pos = [{"pos": "전체", "b": b}]
    return {"code": name, "story": st, "name": code, "kind": kind, "b": b, "h": h, "pos": pos,
            "file": file, "at": {"type": mtype, "row": dict(row)}}


def entry_row(e):
    """항목 → Auto Table 행 (없으면 만들어 붙임)"""
    M = _M()
    at = e.get("at")
    if at and at.get("row") is not None:
        return at["type"], at["row"]
    mtype = AT_TYPE.get(e["kind"], "beam")
    r = M.new_row(mtype)
    r["name"] = e["code"]
    if e.get("b"):
        r["b" if mtype in ("beam", "column") else "t"] = f"{e['b']:.0f}"
    if e.get("h") and mtype in ("beam", "column"):
        r["h"] = f"{e['h']:.0f}"
    ps = e.get("pos") or []
    if mtype == "beam":
        labels = [p.get("pos") for p in ps]
        r["kind"] = "외단/중앙/내단" if len(ps) >= 3 else ("전단면" if len(ps) <= 1 else "양단/중앙")
        for p, (pname, pre) in zip(ps, ZONES[r["kind"]]):
            r[pre + "top"], r[pre + "bot"], r[pre + "stir"] = p.get("top") or "-", p.get("bot") or "-", p.get("stir") or ""
        del labels
    elif mtype == "column":
        p = ps[0] if ps else {}
        r["main"], r["hoop_m"] = p.get("main", ""), p.get("hoop", "")
        if e.get("story"):
            r["floor"] = SL.story_key(e["story"])
    e["at"] = {"type": mtype, "row": r}
    return mtype, r


def refresh_entry(e):
    """at.row 을 고친 뒤 항목 값 다시 계산 (부호가 바뀌면 층·이름·종류도)"""
    at = e.get("at") or {}
    ne = row_to_entry(at.get("type", "beam"), at.get("row") or {}, e.get("file", ""))
    if ne:
        f = e.get("file", "")
        keep = {k: e[k] for k in ("path", "box") if e.get(k)}       # 원본 파일·칸 범위는 그대로
        e.clear()
        e.update(ne)
        e["file"] = f
        e.update(keep)
    return e


# ---------------------------------------------------------------------------- 가져오기
EXTS = (".atbl", ".dxf", ".xlsx", ".xlsm", ".txt", ".csv", ".tsv", ".mgt", ".pdf")


def import_file(path, log=print):
    """파일 → (entries, 알림 목록).  Auto Table 가져오기 사용 (DXF 는 schedlist 로 보충)."""
    fname = os.path.basename(path)
    ext = os.path.splitext(path)[1].lower()
    warns = []
    rows_by = {}
    if available():
        try:
            rows_by, warns = _at_import(path, ext, log)
        except Exception as ex:     # noqa: BLE001
            warns.append(f"Auto Table 가져오기 실패: {ex}")
            rows_by = {}
    else:
        warns.append("Auto Table 모듈(autotable 폴더)을 찾지 못해 기본 읽기로 가져왔습니다.")
    entries = []
    for mtype, rows in rows_by.items():
        for r in rows:
            e = row_to_entry(mtype, r, fname)
            if e:
                entries.append(e)
    if ext == ".dxf":
        entries = _merge_dxf(entries, SL.parse_dxf(path, log=lambda *a: None), fname)
    for e in entries:
        e.setdefault("path", os.path.abspath(path))
    nk = {}
    for e in entries:
        nk[e["kind"]] = nk.get(e["kind"], 0) + 1
    log(f"일람표 {fname}: 부재 {len(entries)}개 (" + ", ".join(f"{SL.KO.get(k, k)} {v}" for k, v in nk.items()) + ")"
        + (" — Auto Table" if rows_by else ""))
    return entries, warns


def _at_import(path, ext, log):
    if ext == ".atbl":
        M = _M()
        p = M.Project.load(path)
        return {t: M.clean_rows(t, rs) for t, rs in p.rows.items() if rs}, []
    if ext == ".dxf":
        from at_core.dxf_read import import_dxf
        res, warn, _meta = import_dxf(path, "auto", log=lambda *a: None)
        return res, list(warn)
    if ext == ".pdf":
        from at_core import image_io as IO
        res, warn = IO.import_pdf(path, 0, "auto", lambda *a: None)
        return res, list(warn)
    from at_core import table_io as TI
    if not ext.startswith(".xls"):
        txt = TI.read_text(path)
        if TI.is_mgt(txt):
            rows, warn = TI.parse_mgt(txt)
            return {"beam": rows}, list(warn)
    grids = TI.read_grids(path)
    own = TI.own_format(grids)
    if own:
        return own, []
    out, warn = {}, []
    M = _M()
    for _name, g in grids.items():           # 머리글 자동 인식 (보 → 기둥 → 벽 순으로 가장 잘 맞는 것)
        if not g:
            continue
        best = None
        for t in ("beam", "column", "wall", "slab"):
            h, _hdr, mp, lf = TI.detect_header(g, t)
            sc = len(mp) + (3 if "name" in mp else -5)
            if h >= 0 and (best is None or sc > best[0]):
                best = (sc, t, h, mp, lf)
        if best and best[0] >= 4:
            _sc, t, h, mp, lf = best
            out.setdefault(t, []).extend(M.clean_rows(t, TI.apply_mapping(g, h, mp, t, lf)))
        else:
            warn.append(f"'{_name}' 시트의 머리글을 알아보지 못했습니다 — Auto Table 에서 열어 매핑하세요.")
    return out, warn


def _merge_dxf(at_entries, sl_entries, fname):
    """Auto Table(DXF) + schedlist(DXF) → 부호마다 하나. 철근은 Auto Table(2단 배근·그림 대조), 크기·종류는 빈 것을 서로 채움."""
    by = {}
    for e in at_entries:
        by.setdefault(e["code"], e)
    out = []
    for s in sl_entries:
        a = by.pop(s["code"], None)
        if a is None:
            s["file"] = fname
            entry_row(s)
            out.append(s)
            continue
        if s["kind"] == "column" and a["kind"] != "column":     # 기둥을 보로 읽은 경우 → 기둥 행으로
            r = a["at"]["row"]
            main = _val(r.get("e_bot")) or _val(r.get("e_top")) or (s["pos"][0].get("main") if s["pos"] else "")
            hoop = _val(r.get("e_stir")) or (s["pos"][0].get("hoop") if s["pos"] else "")
            M = _M()
            cr = M.new_row("column")
            cr.update({"name": a["code"], "main": main, "hoop_m": hoop,
                       "b": f"{s['b']:.0f}" if s.get("b") else "", "h": f"{s['h']:.0f}" if s.get("h") else ""})
            a = row_to_entry("column", cr, fname)
        for k in ("path", "box"):
            if s.get(k):
                a[k] = s[k]
        r = a["at"]["row"]
        if s.get("b") and not _num(r.get("b")):
            r["b"] = f"{s['b']:.0f}"
        if s.get("h") and not _num(r.get("h")):
            r["h"] = f"{s['h']:.0f}"
        out.append(refresh_entry(a))
    out += list(by.values())
    return out


# ---------------------------------------------------------------------------- Auto Table 로 내보내기 · 창
def to_project_rows(entries):
    M = _M()
    rows = {t: [] for t in M.TYPES}
    for e in entries:
        t, r = entry_row(e)
        rows.setdefault(t, []).append(dict(r))
    return rows


def save_atbl(path, entries):
    M = _M()
    p = M.Project()
    p.rows.update(to_project_rows(entries))
    p.save(path)


def open_auto_table(master, entries, on_send, username=""):
    """Auto Table 창을 열어 지금 일람표를 넣고, [⇦ StrCAD로 보내기] 로 고친 표를 돌려받음."""
    if not available():
        raise RuntimeError("Auto Table 모듈(autotable 폴더)을 찾지 못했습니다.")
    import tkinter as tk
    from at_core.app import AutoTableApp
    win = AutoTableApp(parent=master, username=username)
    rows = to_project_rows(entries)
    for t in win.project.rows:
        win.project.rows[t] = rows.get(t, [])
    try:
        win._reload()
    except Exception:       # noqa: BLE001
        pass
    bar = tk.Frame(win, bg=TH.NOTE_BG)
    bar.pack(fill="x", before=win.winfo_children()[1] if len(win.winfo_children()) > 1 else None)
    tk.Label(bar, text="StrCAD CAD Analysis 에서 연 일람표 — 고친 뒤 오른쪽 버튼으로 돌려보내면 프로젝트 일람표가 바뀌고 다시 매칭합니다",
             bg=TH.NOTE_BG, fg=TH.NOTE_INK).pack(side="left", padx=10, pady=4)

    def send():
        M = _M()
        es = []
        for t, rs in win.project.rows.items():
            for r in M.clean_rows(t, rs):
                e = row_to_entry(t, r, "Auto Table")
                if e:
                    es.append(e)
        on_send(es)
    tk.Button(bar, text="⇦ StrCAD로 보내기", command=send, bg=TH.ACCENT, fg="white", relief="flat",
              padx=12).pack(side="right", padx=8, pady=3)
    return win


# ---------------------------------------------------------------------------- 단면 그림 (Auto Table sections)
def section_prims(e):
    """→ (그림 요소 목록, 범위) 또는 (None, 이유)"""
    if not available():
        return None, "Auto Table 모듈 없음"
    from at_core import sections as S
    t, r = entry_row(e)
    try:
        if t == "beam":
            ps = [p for p in (e.get("pos") or [])]
            mid = next((p for p in ps if p.get("pos") == "중앙"), ps[0] if ps else {})
            end = next((p for p in ps if p.get("pos") != "중앙"), mid)
            return [(end.get("pos", ""), S.beam_section(r.get("b"), r.get("h"), r.get("slab") or 0, end.get("top", ""),
                                                        end.get("bot", ""), end.get("stir", ""))),
                    (mid.get("pos", ""), S.beam_section(r.get("b"), r.get("h"), r.get("slab") or 0, mid.get("top", ""),
                                                        mid.get("bot", ""), mid.get("stir", "")))
                    ] if mid is not end else [(mid.get("pos", ""), S.beam_section(
                        r.get("b"), r.get("h"), r.get("slab") or 0, mid.get("top", ""), mid.get("bot", ""),
                        mid.get("stir", "")))], None
        if t == "column":
            return [("", S.column_section(r.get("b"), r.get("h"), r.get("shape") or "사각", r.get("main", ""),
                                          r.get("hoop_m") or r.get("hoop_e", ""), r.get("tie_x", ""), r.get("tie_y", ""),
                                          r.get("arr", "")))], None
        if t == "wall":
            return [("", S.wall_section(r.get("t"), r.get("layer") or "복배근", r.get("vert", ""), r.get("horz", "")))], None
    except Exception as ex:     # noqa: BLE001
        return None, str(ex)
    return None, "그림 없음"


COLORS = {"ELE": "#C0392B", "bar2": "#D9741A", "dim": "#6B7280"}


def draw_prims(cv, prims, box, label=""):
    """요소들을 캔버스 box(x0,y0,x1,y1) 안에 맞춰 그림."""
    import math
    pts_all = []
    for p in prims:
        if p["t"] == "poly":
            pts_all += [(x, y) for x, y, *_ in p["pts"]]
        elif p["t"] in ("donut", "circle"):
            (x, y), r = p["c"], p["r"]
            pts_all += [(x - r, y - r), (x + r, y + r)]
        elif p["t"] == "dim":
            pts_all += [p["p1"], p["p2"], p["base"]]
    if not pts_all:
        return
    xs, ys = [q[0] for q in pts_all], [q[1] for q in pts_all]
    xmin, xmax, ymin, ymax = min(xs), max(xs), min(ys), max(ys)
    bx0, by0, bx1, by1 = box
    s = min((bx1 - bx0 - 16) / max(xmax - xmin, 1), (by1 - by0 - 30) / max(ymax - ymin, 1))
    ox = (bx0 + bx1) / 2 - (xmin + xmax) / 2 * s
    oy = (by0 + by1) / 2 + 8 + (ymin + ymax) / 2 * s

    def P(x, y):
        return ox + x * s, oy - y * s
    if label:
        cv.create_text((bx0 + bx1) / 2, by0 + 8, text=label, fill="#334155", font=("맑은 고딕", 9, "bold"))
    for p in prims:
        col = COLORS.get(p.get("layer"), "#334155")
        if p["t"] == "poly":
            seq = []
            pts = p["pts"] + ([p["pts"][0]] if p.get("closed") else [])
            for (x0, y0, b), (x1, y1, _b) in zip(pts, pts[1:]):
                seq.append((x0, y0))
                if abs(b) > 1e-6:                 # 호 (bulge) → 몇 점으로
                    th = 4 * math.atan(b)
                    ch = math.dist((x0, y0), (x1, y1))
                    if ch > 1e-9:
                        rr = ch / (2 * math.sin(abs(th) / 2))
                        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
                        dd = math.sqrt(max(rr * rr - ch * ch / 4, 0))
                        nx, ny = -(y1 - y0) / ch, (x1 - x0) / ch
                        sg = 1 if (b > 0) == (abs(th) < math.pi) else -1
                        cx, cy = mx + nx * dd * sg, my + ny * dd * sg
                        a0, a1 = math.atan2(y0 - cy, x0 - cx), math.atan2(y1 - cy, x1 - cx)
                        da = (a1 - a0) % (2 * math.pi) if b > 0 else -((a0 - a1) % (2 * math.pi))
                        for k in range(1, 6):
                            a = a0 + da * k / 6
                            seq.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
            seq.append(pts[-1][:2])
            flat = [c for q in seq for c in P(*q)]
            if len(flat) >= 4:
                cv.create_line(*flat, fill=col, width=1.6 if p.get("layer") == "ELE" else 1.2)
        elif p["t"] in ("donut", "circle"):
            (x, y), r = p["c"], p["r"]
            sx, sy = P(x, y)
            rr = max(r * s, 2.5)
            cv.create_oval(sx - rr, sy - rr, sx + rr, sy + rr, fill=col if p["t"] == "donut" else "", outline=col)
        elif p["t"] == "dim":
            (x1, y1), (x2, y2), (bxx, byy) = p["p1"], p["p2"], p["base"]
            if p.get("angle", 0) == 0:
                a, b = P(x1, byy * 0 + max(y1, y2) + 0), P(x2, max(y1, y2))
                yy = P(0, max(y1, y2) + 160)[1]
                cv.create_line(a[0], yy, b[0], yy, fill=COLORS["dim"], arrow="both", arrowshape=(5, 6, 2))
                cv.create_text((a[0] + b[0]) / 2, yy - 7, text=p.get("text", ""), fill=COLORS["dim"], font=("맑은 고딕", 8))
            else:
                a, b = P(min(x1, x2), y1), P(min(x1, x2), y2)
                xx = P(min(x1, x2) - 160, 0)[0]
                cv.create_line(xx, a[1], xx, b[1], fill=COLORS["dim"], arrow="both", arrowshape=(5, 6, 2))
                cv.create_text(xx - 8, (a[1] + b[1]) / 2, text=p.get("text", ""), fill=COLORS["dim"], angle=90,
                               font=("맑은 고딕", 8))
