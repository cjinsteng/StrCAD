"""PC 에서 도면 돌리기 (시계 방향 90 · 180 · 270) — 어플 도면 LIST '현재도면 회전' 과 같은 결과

· why(...)        : 돌릴 수 없는 도면이면 그 이유
· turn_sheet(...) : 저장된 도면 한 장 돌리기 — 그림 · PDF · 검측점 · 스케치 · 축(sheets.turn) + 좌표계 · 전차 위치 · 일람표 칸 → 저장
· turn_info(...)  : 프로젝트 자료(전차보고서 위치 · 일람표 칸)만 — 어플 가져오기(link/sync.py)도 같이 씀
"""
from __future__ import annotations

from cad_analysis.common import db
from cad_analysis.survey import sheets as SH

NAMES = {90: "오른쪽으로 90°", 180: "180°", 270: "왼쪽으로 90°"}


def why(res, sheet_type=""):
    """돌릴 수 없으면 그 이유, 되면 ''"""
    dxf = str(getattr(res, "source_file", "") or "").lower().endswith((".dxf", ".dwg"))
    if getattr(res, "dev", None):
        return "전개도는 돌릴 수 없습니다"
    if not getattr(res, "bg_image", "") and getattr(res, "kind", "") not in ("photo", "blank"):
        return "선으로 분석한 CAD 도면은 돌릴 수 없습니다"
    if getattr(res, "bg_image", "") and not SH.image_ok(res.bg_image):
        return "도면 그림 파일이 없거나 열 수 없습니다"
    if dxf and res.members:
        return "부재를 인식한 CAD 도면은 돌릴 수 없습니다"
    if dxf and sheet_type == "일람표":
        return "CAD 일람표는 돌릴 수 없습니다"
    return ""


def turn_cs(cs, deg, extents):
    """사용자 좌표계(원점 · X축 방향)도 같이. extents = 돌리기 전 도면 범위"""
    if cs is not None and not cs.is_identity():
        cs.x0, cs.y0 = SH.turn_fn(extents, deg)[0](cs.x0, cs.y0)
        cs.rot = (cs.rot - deg + 180) % 360 - 180


def turn_info(info, aid, deg, extents):
    """프로젝트 자료에서 이 도면 위의 자리를 같이 돌림 → (전차 손상 위치 수, 바뀌었나)"""
    from cad_analysis.survey import prev_report as PR
    n, hit = 0, False
    if info.get("prev_report"):
        n, hit = PR.turn(info["prev_report"], aid, deg, extents), True
    P = SH.turn_fn(extents, deg)[0]
    for es in (info.get("schedule") or {}).values():           # 일람표 인식 칸 (그 도면 좌표)
        for e in es:
            if e.get("aid") != aid:
                continue
            for k in ("box", "rect"):
                if e.get(k) and len(e[k]) == 4:
                    (ax, ay), (bx, by) = P(*e[k][:2]), P(*e[k][2:])
                    e[k], hit = [round(min(ax, bx)), round(min(ay, by)), round(max(ax, bx)), round(max(ay, by))], True
    return n, hit


def turn_sheet(aid, deg, sheet_type=""):
    """저장된 도면 한 장을 돌려 다시 저장 → {name, prev} (돌릴 수 없으면 ValueError). 몇 초 걸릴 수 있음 — 작업 스레드에서"""
    deg = int(deg) % 360
    if deg not in NAMES:
        raise ValueError("90° 단위로만 돌릴 수 있습니다")
    name, res, cs = db.load(aid)
    bad = why(res, sheet_type)
    if bad:
        raise ValueError(f"{name}: {bad}")
    project, seq = (list(db.meta(aid) or ()) + ["", None, None])[1:3]
    ext, had = tuple(res.extents), int(res.turn or 0) % 360
    SH.turn(res, deg)
    turn_cs(cs, deg, ext)
    old = list(res.turn_old or [])
    res.turn_old = old[:old.index(res.turn)] if res.turn in old else old + [had]      # 제자리로 되돌리면 기록도 되돌림
    info = db.project_info(project) if project else {}
    n, hit = turn_info(info, aid, deg, ext)
    db.save(res, None if cs.is_identity() else cs, name, aid, project=project or "", seq=seq)
    if hit:
        db.save_project_info(project, info)
    return {"name": name, "prev": n}
