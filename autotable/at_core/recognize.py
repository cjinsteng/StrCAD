"""
recognize.py — 도면 영역 → 부재 행 (보 · 기둥 · 벽 · 슬래브)

영역 인식: 사용자가 도면에서 드래그한 범위 안 글자·치수·선·철근만으로 읽음
    rows, warn = recognize(drawing, "column", (x0, y0, x1, y1))
행마다 row["src"] = 인식한 자리(파일·쪽·부재 칸 범위) → 나중에 '분석' 에서 그 자리를 띄움
"""
from __future__ import annotations

import re

from . import model as M
from . import parse_layout as PL
from .dxf_read import beam_post, set_src

WALL_ROWS = {"부호": "name", "부재": "name", "층": "floor", "구간": "floor", "두께": "t", "THK": "t", "수직근": "vert",
             "수직철근": "vert", "수평근": "horz", "수평철근": "horz", "단부보강근": "end", "단부근": "end", "비고": "note"}
SLAB_ROWS = {"부호": "name", "부재": "name", "두께": "t", "THK": "t", "형식": "kind", "비고": "note"}


def recognize(dr, mtype, bbox, log=print):
    """→ (rows, warnings)"""
    items, dims, segs, bars = dr.region_data(bbox, log)
    warn = []
    if not items:
        return [], ["영역 안에 글자가 없습니다."]
    if mtype == "beam":
        rows, info = PL.parse_beams(items, dims, log)
        warn += info.get("warn", [])
        warn += beam_post(rows, segs, bars)
    elif mtype == "column":
        rows, w = PL.parse_column_cards(items, dims, bars, log)
        if not rows:
            rows = [r for r in PL.parse_cards(items, PL.COL_ROWS, "column", dims, log) if r.get("main") or r.get("b")]
        warn += w if not rows else [x for x in w if "단면" in x]
    else:
        rows = PL.parse_table(items, mtype, log)
        if not rows:
            rows = PL.parse_cards(items, WALL_ROWS if mtype == "wall" else SLAB_ROWS, mtype, dims, log)
    for r in rows:
        set_src(r, dr.path, dr.page, r.pop("_bbox", None) or bbox)
        for k in [k for k in r if k.startswith("_")]:
            r.pop(k)
        M.set_floor_if_empty(mtype, r)
    return rows, warn


def recognize_one(dr, mtype, bbox, name="", log=print):
    """한 부재 다시 인식 → (row 또는 None, warnings).  여러 개면 부호가 같은 것."""
    rows, warn = recognize(dr, mtype, bbox, log)
    if not rows:
        return None, warn or ["영역에서 부재를 찾지 못했습니다."]
    want = re.sub(r"\s", "", name or "").upper()
    for r in rows:
        if re.sub(r"\s", "", r.get("name", "")).upper() == want:
            return r, warn
    if len(rows) > 1:
        warn = warn + [f"영역에 부재가 {len(rows)}개 있어 첫 번째({rows[0].get('name')})를 썼습니다."]
    return rows[0], warn
