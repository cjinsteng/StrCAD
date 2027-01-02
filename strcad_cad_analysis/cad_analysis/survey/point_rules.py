"""검측점 편집 규칙 — 어플(mobile/js/app.js)과 같은 계산 (화면 없음).  BDOI Manager 만 씀

부재명 나누기(종류 · 기호 · 번호) · 두께로 적는 부재 · 균열번호(빠진 번호 · 다음 번호 · 같은 번호) · 스케치 부재 찾기 · 위치 옮기기
화면은 point_ui.py(도면에서 놓기 · 이동 · 복사 …) · record_form.py(오른쪽 입력창) · crack_add.py(균열 추가 창)
"""
from __future__ import annotations

import json
import math
import re

from cad_analysis.common.model import KIND_KO
from cad_analysis.survey import survey as SV

MAIN = ("전경사진", "균열검토", "장비조사")             # '어떤 조사인가요?' 첫 장 (어플 MAIN_PURPOSES)
HIDDEN = ("부재검측",)                                 # 새로 고르는 칸에서는 뺌 — 장비조사 › 부재검측(DS) · 철근탐사(RC) 로 적음 (어플 HIDDEN_PURPOSES)
MEMBER_KINDS = ["기둥", "큰보", "작은보", "슬래브", "바닥", "내력벽", "조적벽", "직접입력"]
KIND_CODE = {"기둥": "C", "큰보": "G", "작은보": "B", "슬래브": "S", "바닥": "S", "내력벽": "W", "조적벽": "MW", "보": "B", "거더": "G", "벽체": "W"}
CODES = ["C", "G", "B", "S", "W", "MW", "TG", "CG", "FG", "SB"]
THK = {"슬래브": [120, 150, 180, 200, 210, 250, 300], "바닥": [120, 150, 180, 200, 210, 250, 300],
       "내력벽": [150, 180, 200, 250, 300, 350, 400], "벽체": [150, 180, 200, 250, 300, 350, 400]}
MW_BRICK = {"0.5B": "90", "1.0B": "190", "1.5B": "290", "2.0B": "390"}
KIND_TO_MEM = {"girder": "큰보", "beam": "작은보", "column": "기둥", "wall": "내력벽", "masonry": "조적벽", "slab": "슬래브"}      # 일람표 종류 → 부재 종류
CRACK_KINDS = ["미장", "개구부 주변", "이격"]
CUSTOM_MAX = 8


# ---------------------------------------------------------------------------- 부재명
def name_parts(r):
    """부재명 → (종류, 이름) : '큰보 G1' → ('큰보', 'G1')"""
    if r.get("mkind") is not None or r.get("mname") is not None:
        return r.get("mkind") or "", r.get("mname") or ""
    n = str(r.get("name") or "").strip()
    kinds = sorted({*MEMBER_KINDS[:-1], *KIND_KO.values(), "보", "벽체", "기초", "계단", "기타"}, key=len, reverse=True)
    k = next((x for x in kinds if n == x or n.startswith(x + " ")), None)
    return (k, n[len(k):].strip()) if k else ("", n)


def name_parts3(r):
    """부재명 → (종류, 기호, 번호) : '큰보 G12' → ('큰보', 'G', '12')"""
    if r.get("mcode") is not None or r.get("mnum") is not None:
        return r.get("mkind") or "", r.get("mcode") or "", str(r.get("mnum") or "")
    k, n = name_parts(r)
    m = re.match(r"^([A-Za-z]*)\s*(.*)$", n)
    return k, m.group(1).upper(), m.group(2)


def set_name(r, kind, code, num):
    r["mkind"], r["mcode"], r["mnum"], r["mname"] = kind, code, num, f"{code}{num}"
    r["name"] = " ".join(x for x in (kind, f"{code}{num}") if x)


def clear_name(r):
    for k in ("mkind", "mname", "mcode", "mnum"):
        r.pop(k, None)


def set_name_part(r, key, v):
    """한 칸만 바꾸기 — 종류를 고르면 기호는 저절로 (기둥 → C)"""
    k, c, n = name_parts3(r)
    v = str(v).strip()
    if key == "mkind":
        if not c or c == KIND_CODE.get(k):
            c = KIND_CODE.get(v, c)
        k = v
    elif key == "mcode":
        c = re.sub(r"[^A-Z]", "", v.upper())
    else:
        n = v
    set_name(r, k, c, n)


def size_kind(r):
    """'mw' = 조적벽(쌓기 + 두께) · 'thk' = 두께만 · '' = 가로 × 세로"""
    k = name_parts3(r)[0]
    return "mw" if k == "조적벽" else "thk" if k in THK else ""


def member_kind(r, m=None, sk=None):
    """철근 칸 모양: column · wall · slab · beam (어플 memberKind)"""
    k = name_parts(r)[0]
    if k.startswith(("슬래브", "바닥")):
        return "slab"
    if m is not None:
        return m.kind if m.kind in ("column", "wall") else "beam"
    if sk is not None:
        return sk.get("kind") if sk.get("kind") in ("column", "wall") else "beam"
    return "column" if k == "기둥" else "wall" if "벽" in k else "beam"


# ---------------------------------------------------------------------------- 일람표에서 찾기
def code_num(e):
    """일람표 부재 → (기호, 번호) : 'G12' → ('G', '12')"""
    n = re.sub(r"\s", "", str(e.get("name") or e.get("code") or "").upper())
    m = re.match(r"^([A-Z]+)(\d+[A-Z0-9\-]*)$", n) or re.search(r"([A-Z]+)(\d+[A-Z0-9\-]*)$", n)
    return (m.group(1), m.group(2)) if m else ("", n)


def _mm(v):
    try:
        return str(round(float(v)))
    except (TypeError, ValueError):
        return ""


def sched_size(e):
    b, h = _mm(e.get("b")), _mm(e.get("h"))
    if e.get("kind") in ("wall", "slab", "masonry"):
        return f"THK {b}" if b else ""
    return f"{b}×{h or '?'}" if b else ""


def sched_rebar(pos, k):
    """일람표 배근 → 철근 칸 {'상부근|I단': …} (어플 schedview toMap · 슬래브는 방향을 몰라 안 채움)"""
    out = {}
    if k == "slab":
        return out

    def put(key, v):
        if v:
            out[key] = re.sub(r"\s", "", str(v)).upper()
    for p in pos or []:
        at = p.get("pos") or ""
        if k == "wall":
            put("배근|수직근", p.get("vert"))
            put("배근|수평근", p.get("horz"))
            continue
        if k == "column":
            cols = [at] if at in ("중앙", "단부") else ["단부", "중앙"]
            rows = (("주근", "main"), ("띠철근", "hoop"))
        else:
            cols = {"단부": ["I단", "J단"], "중앙": ["중앙"], "I단": ["I단"], "J단": ["J단"]}.get(at, ["I단", "중앙", "J단"])
            rows = (("상부근", "top"), ("하부근", "bot"), ("스터럽", "stir"))
        for c in cols:
            for r, key in rows:
                m = re.match(r"^(\d+)/(\d+)-(.+)$", re.sub(r"\s", "", str(p.get(key) or ""))) if r in ("상부근", "하부근") else None
                if m:                                  # 2단 배근 '4/2-HD22' → 1단 4-HD22 · 2단 2-HD22
                    put(f"{r}|{c}", f"{m.group(1)}-{m.group(3)}")
                    put(f"{r}2|{c}", f"{m.group(2)}-{m.group(3)}")
                else:
                    put(f"{r}|{c}", p.get(key))
    return out


def apply_sched(rec, e, k=None):
    """일람표 줄 → 이 기록의 부재명 · 치수 · 설계값 (철근은 비어 있을 때만) → 채운 철근 칸 수"""
    c, n = code_num(e)
    set_name(rec, KIND_TO_MEM.get(e.get("kind")) or name_parts3(rec)[0], c, n)
    if _mm(e.get("b")):
        rec["size_b"] = _mm(e["b"])
    if _mm(e.get("h")):
        rec["size_h"] = _mm(e["h"])
    rec["design"] = {"code": e.get("code") or e.get("name"), "kind": e.get("kind"), "b": e.get("b"), "h": e.get("h"), "pos": e.get("pos") or []}
    if any((rec.get("rebar") or {}).values()):
        return 0
    rb = sched_rebar(e.get("pos"), k or member_kind(rec))
    if rb:
        rec["rebar"] = rb
    return len(rb)


# ---------------------------------------------------------------------------- 균열번호 (도면마다 1, 2, 3 … 종류와 상관없이)
def prev_key(r):
    return str((r.get("fields") or {}).get("prev_key") or "")


def same_crack(a, b):
    """같은 번호 = 같은 균열의 다른 위치. 전차 손상과 새 손상은 번호가 같아도 다른 것"""
    return bool(a.get("label")) and a.get("label") == b.get("label") and str(a.get("owner") or "") == str(b.get("owner") or "") \
        and prev_key(a) == prev_key(b)


def _num(r):
    t = str(r.get("label") or "")
    return int(t) if t.isdigit() else None


def crack_nums(recs, P):
    return {n for r in recs if (P.get(r.get("purpose")) or {}).get("crack") and (n := _num(r)) is not None}


def crack_next(recs, P, prev=()):
    return max([0, *crack_nums(recs, P), *prev]) + 1


def crack_missing(recs, P, prev=()):
    """지워서 빠진 번호 (새 손상 번호 사이의 빈 곳, 전차번호는 빼고)"""
    used = crack_nums(recs, P)
    mx = max([0, *crack_nums([r for r in recs if not prev_key(r)], P)])
    return [n for n in range(1, mx) if n not in used and n not in prev]


def crack_dups(recs, P, no, rec=None):
    u = (rec or {}).get("uid")
    return [r for r in recs if r.get("uid") != u and (P.get(r.get("purpose")) or {}).get("crack") and str(r.get("label") or "") == str(no)]


def ea_of(r):
    try:
        return max(1, int(float((r.get("fields") or {}).get("ea") or 1)))
    except (TypeError, ValueError):
        return 1


def set_ea(r, n):
    fl = r.setdefault("fields", {})
    if int(n) > 1:
        fl["ea"] = str(int(n))
    else:
        fl.pop("ea", None)


def crack_changed(old, new):
    """내용(크기 · 형태 · 종류 …)이 바뀌었나 — 흔적 · 개소는 위치마다 따로라 빼고"""
    def pick(r):
        return {k: v for k, v in (r.get("fields") or {}).items() if k not in ("trace", "ea") and v not in (None, "")}
    return pick(old) != pick(new)


def crack_sync(rec, o):
    """같은 번호의 다른 위치 o 에 내용 · 추가사항 글을 똑같이 (개소 · 사진은 위치마다 따로)"""
    ea = (o.get("fields") or {}).get("ea")
    o["fields"] = json.loads(json.dumps(rec.get("fields") or {}))
    o["memo"] = rec.get("memo", "")
    if ea:
        o["fields"]["ea"] = ea
    else:
        o["fields"].pop("ea", None)
    o["updated"] = rec.get("updated") or SV.now_iso()


def prev_no(it):
    """전차 손상의 번호 — 옆 칸 글자가 섞여도 번호만 (어플 PV.noOf)"""
    m = re.search(r"(?<![\d.])\d+(?:\.\d+)*(?![\d.]|\s*층)", str((it or {}).get("no") or ""))
    return m.group(0) if m else ""


def prev_nos(items, aid):
    """그 도면에 그려진 전차번호 (정수만) — 새 손상은 이 번호를 피함"""
    return {int(n) for it in items or [] if any(len(p) > 4 and p[4] == aid for p in it.get("pts") or []) and (n := prev_no(it)).isdigit()}


def prev_init(rec, it, recs, types):
    """전차 손상을 다시 조사하는 기록으로 (어플 PV.initRec)"""
    t = it.get("ctype") if it.get("ctype") in types else "기타"
    code = "O" + SV.CRACK_CODE.get(t, "ET")
    nx = max([0] + [int(m.group(1)) for r in recs if (m := re.match(rf"^{code}(\d+)$", str(r.get("label") or "")))]) + 1
    rec["label"] = prev_no(it) or f"{code}{nx}"
    m = re.match(r"\d+", rec["label"])
    if m:
        rec["no"] = int(m.group(0))
    rec["fields"] = {"ctype": t, "cmem": it.get("cmem") or it.get("member") or "", "cx_b": it.get("b") or "", "cx_d": it.get("d") or "",
                     "prev_key": it.get("key"), "prev_txt": it.get("content") or "", "prev_skind": it.get("skind") or "", "prev_cmp": ""}
    if it.get("ea") and str(it["ea"]) != "1":
        rec["fields"]["ea"] = str(it["ea"])


# ---- 직접 추가한 종류 (고정불량 …) · 종류 칩 (미장 · 이격 …) — 설정에 두고 휴대폰 파일로 같이 오감 (link/sync.py)
def custom_types(cfg):
    return [t for t in cfg.get("crack_types") or [] if isinstance(t, dict) and t.get("k")][:CUSTOM_MAX]


def add_custom(cfg, name):
    """→ 안내 글 ('' = 넣음)"""
    name = str(name or "").strip()
    cur = custom_types(cfg)
    if not name:
        return "이름을 적으세요"
    if name in SV.CRACK_CODE or any(t["k"] == name for t in cur):
        return "이미 있는 이름입니다"
    if len(cur) >= CUSTOM_MAX:
        return f"{CUSTOM_MAX}개까지 넣을 수 있습니다"
    used = {*SV.CRACK_CODE.values(), *(t.get("code") for t in cur)}
    code = next(c for i in range(676) if (c := "U" + chr(65 + i // 26) + chr(65 + i % 26)) not in used)
    cfg["crack_types"] = cur + [{"k": name, "code": code}]
    return ""


def crack_kinds(cfg):
    v = cfg.get("crack_kinds")
    return list(v) if isinstance(v, list) else list(CRACK_KINDS)


def list_of(v):
    return [x.strip() for x in str(v or "").split(",") if x.strip()]


def toggle_in(v, x):
    a = list_of(v)
    a.remove(x) if x in a else a.append(x)
    return ",".join(a)


# ---------------------------------------------------------------------------- 스케치 부재
def sketch_info(sk):
    """스케치 보 · 기둥 · 벽체 → {uid, kind, ko, name, label, b, h} (어플 SK.memberInfo)"""
    if not sk or sk.get("kind") not in ("beam", "column", "wall"):
        return None
    k, nm = sk["kind"], str(sk.get("name") or "")
    b, h = {"column": (sk.get("b"), sk.get("h")), "wall": (sk.get("t"), ""), "beam": (sk.get("w"), "")}[k]
    ko = "기둥" if k == "column" else "내력벽" if k == "wall" else "작은보" if nm.upper().startswith("B") else "큰보"
    return {"uid": sk.get("uid"), "kind": k, "ko": ko, "name": nm, "label": f"{ko} {nm}".strip(), "b": _mm(b), "h": _mm(h)}


def sketch_at(sketches, x, y, tol):
    """검측점 위치의 스케치 부재 → (스케치, 점) 또는 None — 가장 가까운 것 (어플 SK.memberAt)"""
    best = None
    for sk in reversed(list(sketches or [])):
        p = sk.get("pts") or []
        if sk.get("deleted") or len(p) < 4 or sk.get("kind") not in ("beam", "column", "wall"):
            continue
        if sk["kind"] == "column":
            x0, x1, y0, y1 = min(p[0], p[2]), max(p[0], p[2]), min(p[1], p[3]), max(p[1], p[3])
            d, q = math.hypot(max(x0 - x, 0, x - x1), max(y0 - y, 0, y - y1)), (x, y)
        else:
            L2 = (p[2] - p[0]) ** 2 + (p[3] - p[1]) ** 2 or 1
            t = max(0.0, min(1.0, ((x - p[0]) * (p[2] - p[0]) + (y - p[1]) * (p[3] - p[1])) / L2))
            q = (p[0] + (p[2] - p[0]) * t, p[1] + (p[3] - p[1]) * t)
            d = max(0.0, math.dist((x, y), q) - float((sk.get("t") if sk["kind"] == "wall" else sk.get("w")) or 200) / 2)
        if d <= tol and (best is None or d < best[0] or (d == best[0] == 0 and sk["kind"] == "column")):
            best = (d, sk, q)
    return best[1:] if best else None


def apply_sketch(rec, info, P):
    """스케치 부재에 잇기 — 이름 · 크기를 같이 씀"""
    rec["skm"], rec["name"] = info["uid"], info["label"]
    clear_name(rec)
    rec["exist"] = rec.get("exist") or "존재"
    if (P.get(rec.get("purpose")) or {}).get("size"):
        rec["size_b"] = info["b"]
        if info["kind"] == "column":
            rec["size_h"] = info["h"]


def sketch_mismatch(rec, sketches, P):
    """검측 크기 ≠ 이어진 스케치 부재 크기 → (스케치, 정보)"""
    if not rec.get("skm") or not (P.get(rec.get("purpose")) or {}).get("size"):
        return None
    sk = next((s for s in sketches or [] if s.get("uid") == rec["skm"] and not s.get("deleted")), None)
    info = sketch_info(sk)
    if not info:
        return None
    ok = (not rec.get("size_b") or str(rec["size_b"]) == info["b"]) and \
        (info["kind"] != "column" or not rec.get("size_h") or str(rec["size_h"]) == info["h"])
    return None if ok else (sk, info)


def set_sketch_size(sk, b, h):
    def n(v, old):
        try:
            return round(float(v)) or old
        except (TypeError, ValueError):
            return old
    if sk["kind"] == "beam":
        sk["w"] = n(b, sk.get("w"))
    elif sk["kind"] == "wall":
        sk["t"] = n(b, sk.get("t"))
    else:
        p = sk["pts"]
        cx, cy = (p[0] + p[2]) / 2, (p[1] + p[3]) / 2
        sk["b"], sk["h"] = n(b, sk.get("b")), n(h, sk.get("h"))
        w, d = float(sk.get("b") or 0), float(sk.get("h") or 0)
        sk["pts"] = [round(cx - w / 2), round(cy - d / 2), round(cx + w / 2), round(cy + d / 2)]


# ---------------------------------------------------------------------------- 놓기 · 옮기기
def put_at(rec, loc):
    """loc = (부재, t, (dx, dy), 점) — 기록을 그 자리에"""
    m, t, dxy, p = loc
    rec.update({"member": m.id if m is not None else None, "t0": t, "t1": None, "x": p[0], "y": p[1]})
    if dxy:
        rec["dx"], rec["dy"] = dxy
    else:
        rec.pop("dx", None)
        rec.pop("dy", None)


def shift(rec, dx, dy):
    """영역 · 다각형 · 기울기 선을 통째로 옮김"""
    if rec.get("area"):
        a = rec["area"]
        rec["area"] = [a[0] + dx, a[1] + dy, a[2] + dx, a[3] + dy]
    for k in ("poly", "line"):
        if rec.get(k):
            rec[k] = [round(v + (dy if i % 2 else dx)) for i, v in enumerate(rec[k])]
    rec["x"], rec["y"] = (rec.get("x") or 0) + dx, (rec.get("y") or 0) + dy


def set_lead(rec, byid, bub=None, mark=None):
    if bub:
        ax, ay = SV.anchor(rec, byid)
        rec["bx"], rec["by"] = bub[0] - ax, bub[1] - ay
    if mark:
        rec["mark"] = mark


def ortho(a, p, rot=0.0):
    """점 a 에서 p 로 가는 선을 가로 · 세로로만 (rot = 도면 좌표 돌림각, °)"""
    r = math.radians(rot)
    ux, uy = math.cos(r), math.sin(r)
    u = (p[0] - a[0]) * ux + (p[1] - a[1]) * uy
    v = -(p[0] - a[0]) * uy + (p[1] - a[1]) * ux
    return (a[0] + ux * u, a[1] + uy * u) if abs(u) >= abs(v) else (a[0] - uy * v, a[1] + ux * v)
