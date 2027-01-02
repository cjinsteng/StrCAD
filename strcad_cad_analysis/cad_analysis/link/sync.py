"""PC ↔ 휴대폰/패드 현장조사 교환 파일 (.strsv = SQLite).

Package layout
  meta(key, value)              format/version/project/exported/purposes/picklists
  sheets(id, analysis_id, seq, name, origin, extents, members, background, grid)   — drawings (JSON text)
  surveys(uid, sheet_id, updated, deleted, rec)  — one row per 검측위치, rec = full record JSON
  photos(uid, survey_uid, name, mime, data, created) — photo files as BLOBs
  sketches(uid, sheet_id, updated, deleted, data) — 현장 스케치 (보·기둥·자유선·글자), data = JSON (도면 절대좌표)
  sheet_ext(sheet_id, suid, kind, image, mime, iw, ih, rect) — DXF 없이 만든 도면(빈 도면·사진): 배경 이미지와 고유값

The PC exports a project (all saved floors), the phone app edits the same file
(adds/edits/deletes records, takes photos) and the PC imports it back:
newer `updated` wins per record uid, tombstones (deleted=1) remove records,
photos are written into the project photo folder.
"""
from __future__ import annotations

import hashlib
import math
import json
import shutil
import re
import mimetypes
import os
import sqlite3
from datetime import datetime

from cad_analysis.common import db
from cad_analysis.common import sheet_types as ST
from cad_analysis.survey import survey as SV

FORMAT = "strcad-survey"
VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS sheets (id INTEGER PRIMARY KEY, analysis_id INTEGER, seq INTEGER, name TEXT,
    origin TEXT, extents TEXT, members TEXT, background TEXT, grid TEXT);
CREATE TABLE IF NOT EXISTS surveys (uid TEXT PRIMARY KEY, sheet_id INTEGER, updated TEXT, deleted INTEGER DEFAULT 0,
    rec TEXT);
CREATE TABLE IF NOT EXISTS photos (uid TEXT PRIMARY KEY, survey_uid TEXT, name TEXT, mime TEXT, data BLOB,
    created TEXT);
CREATE TABLE IF NOT EXISTS sketches (uid TEXT PRIMARY KEY, sheet_id INTEGER, updated TEXT, deleted INTEGER DEFAULT 0,
    data TEXT);
CREATE TABLE IF NOT EXISTS sheet_ext (sheet_id INTEGER PRIMARY KEY, suid TEXT, kind TEXT, image BLOB, mime TEXT,
    iw INTEGER, ih INTEGER, rect TEXT);
CREATE TABLE IF NOT EXISTS sheet_pdf (sheet_id INTEGER PRIMARY KEY, page INTEGER, data BLOB);
CREATE TABLE IF NOT EXISTS sheet_marks (sheet_id INTEGER PRIMARY KEY, data TEXT);
"""
KIND_CODE = {"column": "c", "girder": "g", "beam": "b", "wall": "w", "masonry": "w"}   # 조적벽은 휴대폰에선 벽으로


def photo_uid(path):
    h = hashlib.sha1()
    try:
        with open(path, "rb") as f:
            h.update(f.read(1 << 20))
        h.update(str(os.path.getsize(path)).encode())
    except OSError:
        h.update(path.encode("utf-8"))
    return "ph_" + h.hexdigest()[:16]


def _sheet_geometry(res):
    x0, y0, x1, y1 = res.extents
    ox, oy = round(x0), round(y0)

    def P(x, y):
        return [round(x - ox), round(y - oy)]
    mem = []
    for m in res.members:
        d = {"i": m.id, "k": KIND_CODE[m.kind], "n": m.name or "", "s": m.size_text()}
        if m.kind == "column":
            d["c"] = P(*m.center)
            d["p"] = [v for q in m.polygon for v in P(*q)] if m.polygon else []
            d["b"], d["h"] = round(m.b), round(m.h)
        else:
            pts = m.polyline(12)
            d["l"] = [v for q in pts for v in P(*q)]
            d["L"] = round(m.length_cc)
            d["ln"] = round(m.length_clear)
            d["w"] = round(m.width)
            if m.depth:
                d["d"] = round(m.depth)
            if m.curved:
                d["cv"] = 1
        mem.append(d)
    org = getattr(res, "orig", None) or {}
    if org.get("l"):                                  # 원본 DXF 선 (휴대폰 '원본' 버튼)
        L = org["l"]
        bg = [L[i] - (ox if i % 2 == 0 else oy) for i in range(len(L))]
    else:
        bg = [v for s in res.background for v in (*P(s.x1, s.y1), *P(s.x2, s.y2))]
    gr = [v for s in res.grid for v in (*P(s.x1, s.y1), *P(s.x2, s.y2))]
    origin = {"ox": ox, "oy": oy}
    if org.get("t"):                                  # 원본 글자 (확대하면 보임)
        origin["bgt"] = [[t[0], t[1] - ox, t[2] - oy, t[3], t[4]] for t in org["t"]]
    if org.get("ax"):                                 # 축 이름 글자 (이미지로 넣은 도면 — 휴대폰 '축 인식')
        origin["axt"] = [[t[0], t[1] - ox, t[2] - oy, t[3]] for t in org["ax"]]
    return origin, {"w": round(x1 - x0), "h": round(y1 - y0)}, mem, bg, gr


def _write_sheet_ext(con, k, res):
    """빈 도면·사진 도면이면 배경 이미지(축소본)와 고유값을 함께 보냄."""
    kind = getattr(res, "kind", "")
    if kind not in ("photo", "blank") and not getattr(res, "bg_image", ""):
        return
    if not getattr(res, "sheet_uid", ""):
        from cad_analysis.survey.sheets import new_uid
        res.sheet_uid = new_uid()
    blob, iw, ih = None, 0, 0
    p = getattr(res, "bg_image", "")
    if p and os.path.exists(p):
        try:
            import io
            from PIL import Image
            im = Image.open(p).convert("RGB")
            iw, ih = im.size
            kk = min(1.0, (4096 if p.lower().endswith(".png") else 2400) / max(iw, ih))     # DXF 를 이미지로 넣은 도면은 더 크게 (선이 보이게)
            if kk < 1:
                im = im.resize((round(iw * kk), round(ih * kk)), Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=82)
            blob = buf.getvalue()
            iw, ih = im.size
        except Exception:  # noqa: BLE001
            blob = None
    con.execute("INSERT OR REPLACE INTO sheet_ext VALUES (?,?,?,?,?,?,?,?)",
                (k, res.sheet_uid, kind or "photo", blob, "image/jpeg" if blob else None, iw, ih,
                 json.dumps(list(res.bg_rect)) if getattr(res, "bg_rect", None) else None))
    try:                                                    # PDF 도면: 그 한 쪽 PDF 도 같이 → 휴대폰에서 확대하면 PDF 에서 선명하게
        from cad_analysis.survey import sheets as SH
        src = SH.pdf_source(res)
        if src and blob:
            if src[1] != 0 or not src[0].lower().startswith(os.path.abspath(SH.SHEET_DIR).lower()):
                import tempfile
                import pypdfium2 as pdfium
                d = pdfium.PdfDocument(src[0])
                n = pdfium.PdfDocument.new()
                n.import_pages(d, [src[1]])
                tmp = os.path.join(tempfile.gettempdir(), f"strcad_pg_{res.sheet_uid}.pdf")
                n.save(tmp)
                n.close()
                d.close()
                src = (tmp, 0)
            if os.path.getsize(src[0]) <= 25 * 1024 * 1024:
                with open(src[0], "rb") as f:
                    con.execute("INSERT OR REPLACE INTO sheet_pdf VALUES (?,?,?)", (k, 0, f.read()))
                from cad_analysis.survey import mono
                gray = mono.load_gray(res)                  # 전차도면의 회색 손상 번호 자리 → 어플의 '색 표시 숨기기' 가 씀
                if gray.get("rings"):
                    con.execute("INSERT OR REPLACE INTO sheet_marks VALUES (?,?)", (k, json.dumps(gray)))
    except Exception:  # noqa: BLE001
        pass


KIND_FROM_CODE = {"c": "column", "g": "girder", "b": "beam", "w": "wall"}


def _members_from_package(memj, ox, oy):
    """패키지 sheets.members (휴대폰용 부재 중심선) → PC Member — 다른 PC 에서 만든 도면을 다시 세울 때"""
    from cad_analysis.common.model import Member
    out = []
    for d in json.loads(memj or "[]"):
        k = KIND_FROM_CODE.get(d.get("k"), "beam")
        m = Member(id=int(d.get("i") or len(out) + 1), kind=k, name=d.get("n") or "")
        if k == "column":
            c = d.get("c") or [0, 0]
            m.center = (c[0] + ox, c[1] + oy)
            pl = d.get("p") or []
            m.polygon = [(pl[i] + ox, pl[i + 1] + oy) for i in range(0, len(pl) - 1, 2)]
            m.b, m.h = float(d.get("b") or 0), float(d.get("h") or 0)
            m.shape = "rect" if len(m.polygon) in (0, 4) else "polygon"
        else:
            ln = d.get("l") or []
            pts = [(ln[i] + ox, ln[i + 1] + oy) for i in range(0, len(ln) - 1, 2)]
            if len(pts) < 2:
                continue
            m.p1, m.p2 = pts[0], pts[-1]
            m.c1, m.c2 = m.p1, m.p2
            m.length_cc = float(d.get("L") or math.dist(m.p1, m.p2))
            m.length_clear = float(d.get("ln") or m.length_cc)
            m.width = float(d.get("w") or 0)
            m.depth = float(d["d"]) if d.get("d") else None
            m.angle = math.degrees(math.atan2(m.p2[1] - m.p1[1], m.p2[0] - m.p1[0])) % 180
        out.append(m)
    return out


def _package_ext(con, sid):
    """조사 파일 안의 도면 부속 (그림 · 고유값) → {suid, kind, image, rect}"""
    try:
        r = con.execute("SELECT suid, kind, image, rect FROM sheet_ext WHERE sheet_id=?", (sid,)).fetchone()
    except sqlite3.OperationalError:                # 예전 파일: 표가 없음
        r = None
    if not r:
        return None
    try:
        rect = json.loads(r[3]) if r[3] else None
    except ValueError:
        rect = None
    return {"suid": r[0] or "", "kind": r[1] or "", "image": r[2], "rect": rect}


def _pdf_as_image(con, sid, origin, log):
    """그림 없이 PDF 원본만 든 도면 → 그 쪽을 그림(JPEG bytes)으로. 없거나 못 그리면 None"""
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(sheet_pdf)")}
        if "data" not in cols:
            return None
        r = con.execute(f"SELECT page, data, {'fid' if 'fid' in cols else 'NULL'} FROM sheet_pdf WHERE sheet_id=?", (sid,)).fetchone()
        if not r:
            return None
        page, data, fid = r
        if not data and fid:
            q = con.execute("SELECT data FROM pdf_src WHERE fid=?", (fid,)).fetchone()
            data = q[0] if q else None
        if not data:
            return None
        import io
        import pypdfium2 as pdfium
        d = pdfium.PdfDocument(bytes(data))
        try:
            pg = d[int(page or 0)]
            im = pg.render(scale=4000 / max(pg.get_size())).to_pil().convert("RGB")
        finally:
            d.close()
        rot = int(json.loads(origin or "{}").get("pdfRot") or 0) % 360
        if rot:
            im = im.rotate(-rot, expand=True)       # 어플에서 넣을 때 오른쪽으로 돌린 각도
        b = io.BytesIO()
        im.save(b, "JPEG", quality=88)
        return b.getvalue()
    except Exception as ex:     # noqa: BLE001
        log(f"  PDF 원본으로 바탕 그리기 실패: {ex}")
        return None


def _has_background(res):
    """이 도면을 열면 바탕이 보이나"""
    from cad_analysis.survey.sheets import image_ok
    if getattr(res, "bg_image", ""):
        return bool(res.bg_rect) and image_ok(res.bg_image)
    return bool(res.background or res.members or (getattr(res, "orig", None) or {}).get("l"))


def _fill_background(con, sid, ext, row, res, log):
    """PC 도면에 바탕이 없으면(그림 파일이 없어짐 · 깨짐 · 처음에 그림 없이 받음) 조사 파일 안의 그림 · 선으로 채움 → 바꿨으면 True"""
    from cad_analysis.survey.sheets import store_bytes, new_uid
    if _has_background(res):
        return False
    name, origin, extents, bg, _grid, _memj = row
    image = (ext or {}).get("image") or _pdf_as_image(con, sid, origin, log)
    if image:
        res.sheet_uid = res.sheet_uid or (ext or {}).get("suid") or new_uid()
        res.bg_image = store_bytes(image, res.sheet_uid)
        if not res.bg_rect:
            res.bg_rect = tuple((ext or {}).get("rect") or res.extents)
        log(f"도면 '{name}': 바탕 그림을 조사 파일에서 채웠습니다")
        return True
    flat = json.loads(bg or "[]")
    if flat and not res.bg_image:
        from cad_analysis.common.model import Segment
        o = json.loads(origin or "{}")
        ox, oy = o.get("ox", 0), o.get("oy", 0)
        res.background = [Segment(flat[i] + ox, flat[i + 1] + oy, flat[i + 2] + ox, flat[i + 3] + oy, "0")
                          for i in range(0, len(flat) - 3, 4)]
        return True
    return False


def _sheet_from_package(con, sid, row, project, log):
    """PC DB 에 없는 도면 → 패키지 안의 도면 정보로 새 분석을 만듦. → aid (만들 내용이 없으면 None)
    - 휴대폰에서 만든 빈 도면·사진 도면 (sheet_ext 고유값)
    - 다른 PC 에서 만든 DXF · PDF 도면 (부재 중심선 · 원본 선 · 배경 그림이 패키지에 들어 있음) — 새 PC 에 설치해 처음 불러올 때"""
    from cad_analysis.common.model import AnalysisResult, Segment
    from cad_analysis.survey.sheets import new_uid
    ext = _package_ext(con, sid)
    name, origin, extents, bg, grid, memj = row
    o = json.loads(origin or '{"ox":0,"oy":0}')
    e = json.loads(extents or '{"w":30000,"h":20000}')
    ox, oy = o.get("ox", 0), o.get("oy", 0)
    res = AnalysisResult(extents=(ox, oy, ox + e["w"], oy + e["h"]),
                         kind=(ext and (ext["kind"] or "photo")) or "struct", source_file="")
    flat = json.loads(bg or "[]")
    res.background = [Segment(flat[i] + ox, flat[i + 1] + oy, flat[i + 2] + ox, flat[i + 3] + oy, "0")
                      for i in range(0, len(flat) - 3, 4)]
    gflat = json.loads(grid or "[]")
    res.grid = [Segment(gflat[i] + ox, gflat[i + 1] + oy, gflat[i + 2] + ox, gflat[i + 3] + oy, "grid")
                for i in range(0, len(gflat) - 3, 4)]
    if not ext and flat:                              # DXF 원본 선 · 글자 → '원본' 보기도 되게
        res.orig = {"l": [v + (ox if i % 2 == 0 else oy) for i, v in enumerate(flat)],
                    "t": [[t[0], t[1] + ox, t[2] + oy, t[3], t[4]] for t in o.get("bgt", [])]}
    res.members = _members_from_package(memj, ox, oy)
    if res.members:                                   # 절점 (부재 끝·교점) 다시 만들기 — 절점 이동 · 층별 검토에 필요
        try:
            from cad_analysis.recog.topology import build_topology
            build_topology(res)
        except Exception as ex:     # noqa: BLE001
            log(f"  절점 만들기 실패 (부재는 그대로): {ex}")
    res.sheet_uid = (ext or {}).get("suid") or new_uid()
    if ext and ext["image"]:
        from cad_analysis.survey.sheets import store_bytes
        res.bg_image = store_bytes(ext["image"], res.sheet_uid)
        res.bg_rect = tuple(ext["rect"] or res.extents)
    elif ext:
        _fill_background(con, sid, ext, row, res, log)
    if not ext and not res.members and not res.background and not res.grid:
        return None
    res.turn = int(o.get("turn") or 0) % 360           # (v2.111) 이미 돌려서 온 도면
    aid = db.save(res, None, name, None, project=project)
    log(f"PC DB 에 없던 도면 '{name}' — 가져온 파일 안의 도면으로 새로 만듦 (id {aid}, 부재 {len(res.members)}개)")
    return aid


def _phone_turn(res, cs, aid, project, origin, log, over=False):
    """(v2.111) 어플 도면 LIST '현재도면 회전' — 조사 파일의 돌린 각도(origin.turn)와 PC 도면이 다르면 PC 도면 · 전차 위치도 같은 만큼 돌림
    (그다음 기록 · 스케치를 합쳐야 자리가 맞음). → (돌렸나, 되돌릴 각도)
    PC 에서 돌리기 전에 내보낸 자료면(res.turn_old) PC 방향을 지킴: 좌표만 잠깐 어플 방향으로 → 합친 뒤 '되돌릴 각도' 만큼 다시 돌림"""
    deg = _turn_gap(res, origin)
    if not deg:
        return False, 0
    from cad_analysis.survey import sheet_turn as TN
    from cad_analysis.survey import sheets as SH
    if not over and (int(getattr(res, "turn", 0) or 0) + deg) % 360 in (getattr(res, "turn_old", None) or []):
        SH.turn(res, deg, image=False)
        log("PC 에서 돌린 도면 — 돌리기 전에 내보낸 어플 자료를 PC 방향에 맞춰 넣음")
        return False, 360 - deg
    old = tuple(res.extents)
    SH.turn(res, deg)
    res.turn_old = []
    TN.turn_cs(cs, deg, old)
    info = db.project_info(project) if project else {}
    n, hit = TN.turn_info(info, aid, deg, old)
    if hit:
        db.save_project_info(project, info)
        log(f"  전차보고서 위치 {n}곳도 같이 돌림")
    log(f"어플에서 돌린 도면 — PC 도면도 시계 방향 {deg}°")
    return True, 0


def _turn_gap(res, origin):
    """PC 도면을 조사 파일의 방향으로 맞추려면 시계 방향으로 몇 도 (같으면 0)"""
    if not (getattr(res, "bg_image", "") or getattr(res, "kind", "") in ("photo", "blank")):
        return 0
    try:
        want = int(json.loads(origin or "{}").get("turn") or 0)
    except (ValueError, TypeError, AttributeError):
        return 0
    deg = (want - int(getattr(res, "turn", 0) or 0)) % 360
    return deg if deg in (90, 180, 270) else 0


def _marks_to_pc(con, meta, project, log=print):
    """어플이 적은 전차 위치 · 일람표 칸(도면 좌표) → PC 도면이 지금 놓인 방향으로 (meta 를 고침). 도면을 맞추기 전에 프로젝트 자료에 넣기 때문"""
    try:
        marks, boxes = json.loads(meta.get("prev_marks") or "{}") or {}, json.loads(meta.get("sched_boxes") or "{}") or {}
    except ValueError:
        return
    if not isinstance(marks, dict) or not isinstance(boxes, dict) or not (marks or boxes):
        return
    from cad_analysis.survey.sheets import turn_fn
    fn = {}
    for aid, origin, extents in con.execute("SELECT analysis_id, origin, extents FROM sheets WHERE analysis_id IS NOT NULL"):
        try:
            if (db.meta(aid) or ("", ""))[1] != project:
                continue
            deg = _turn_gap(db.load(aid)[1], origin)
            if deg:
                o, e = json.loads(origin or "{}"), json.loads(extents)
                ox, oy = o.get("ox", 0), o.get("oy", 0)
                fn[aid] = turn_fn((ox, oy, ox + e["w"], oy + e["h"]), 360 - deg)[0]
        except Exception as ex:     # noqa: BLE001 — 깨진 도면은 아래 도면 가져오기에서 알림
            log(f"도면 방향 확인 실패: {ex}")
    if not fn:
        return
    for m in marks.values():
        P = fn.get(m.get("aid")) if isinstance(m, dict) else None
        if P and m.get("x") is not None:
            m["x"], m["y"] = (round(v, 1) for v in P(m["x"], m["y"]))
            if m.get("bx") is not None:
                m["bx"], m["by"] = (round(v, 1) for v in P(m["bx"], m["by"]))
    if boxes:
        aids = {f"{e.get('code') or e.get('name') or ''}|{e.get('story') or ''}": e.get("aid")
                for es in (db.project_info(project).get("schedule") or {}).values() for e in es}
        for k, b in boxes.items():
            P = fn.get(aids.get(k))
            if P and isinstance(b, dict) and len(b.get("box") or ()) == 4:
                (ax, ay), (bx, by) = P(*b["box"][:2]), P(*b["box"][2:])
                b["box"] = [min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)]
    meta["prev_marks"], meta["sched_boxes"] = json.dumps(marks), json.dumps(boxes)


def _phone_rescale(res, aid, project, origin, extents, log):
    """어플 '축척 맞추기'(사진·PDF 도면)는 도면 원점 기준 × f — 패키지 도면 크기가 PC 와 다르면 PC 도면 · 전차 위치도 똑같이.
    → 바꿨으면 True"""
    if not (getattr(res, "bg_image", "") or getattr(res, "kind", "") in ("photo", "blank")) or res.members:
        return False
    try:
        o = json.loads(origin or "{}")
        e = json.loads(extents or "{}")
        x0, y0, x1, y1 = res.extents
        w = x1 - x0
        if not e.get("w") or w <= 0:
            return False
        f = float(e["w"]) / w
        if abs(f - 1) < 0.003:
            return False
        ox, oy = float(o.get("ox", round(x0))), float(o.get("oy", round(y0)))
        from cad_analysis.survey.sheets import rescale
        rescale(res, f, ox, oy)
        info = db.project_info(project) if project else {}
        if (info.get("prev_report") or {}).get("items") is not None or (info.get("prev_report") or {}).get("overlays"):
            from cad_analysis.survey import prev_report as PR
            n = PR.xform(info["prev_report"], aid, [(aid, f, ox, oy)])
            db.save_project_info(project, info)
            log(f"  전차보고서 위치 {n}곳도 같이 옮김")
        log(f"어플에서 축척을 맞춘 도면 — PC 도면도 × {f:.4f}")
        return True
    except Exception as ex:     # noqa: BLE001
        log(f"어플 축척 반영 실패: {ex}")
        return False


def _same_size(aid, extents):
    """PC 도면과 조사 파일 도면의 크기(mm)가 같은가 (2% 안) — 이름·번호만 같은 다른 도면을 가려냄"""
    try:
        e = json.loads(extents or "{}")
        x0, y0, x1, y1 = db.load(aid)[1].extents
        return all(abs(a - b) <= max(50.0, 0.02 * max(abs(a), abs(b))) for a, b in ((x1 - x0, float(e["w"])), (y1 - y0, float(e["h"]))))
    except Exception:       # noqa: BLE001
        return False


def _local_sheet(aid, name, project, suid="", extents=None):
    """패키지 도면 → 이 PC 의 같은 도면 id, 없으면 None (→ 새로 만듦). 넣을 프로젝트 안에서만 찾음:
    ① 고유값이 같은 도면 ② 번호와 이름이 같은 도면 ③ 번호가 같고 크기도 같은 도면 (PC 에서 이름만 바꿈) ④ 이름과 크기가 같은 도면
    다른 PC 에서 만든 파일은 번호·이름이 우연히 겹칠 수 있어 고유값이나 크기까지 맞아야 같은 도면으로 봄"""
    uids = db.sheet_uids(project)
    if suid:
        hit = next((i for i, u in uids.items() if u == suid), None)
        if hit is not None:
            return hit
    differ = lambda i: bool(suid and uids.get(i) and uids[i] != suid)          # noqa: E731 — 둘 다 고유값이 있는데 다름
    if aid in uids and not differ(aid) and ((db.meta(aid) or ("",))[0] == name or _same_size(aid, extents)):
        return aid
    names = db.project_sheets(project) if project else [(r[0], r[1]) for r in db.list_analyses()]
    return next((i for i, nm in names if nm == name and not differ(i) and _same_size(i, extents)), None)


PC_STAMP = "2000-01-01T00:00:00.000Z"          # PC 에서 보낸 그대로인 스케치 (휴대폰에서 고치면 updated 가 바뀜)
SK_KIND = {"column": "column", "girder": "beam", "beam": "beam", "wall": "wall", "masonry": "wall"}


def pc_sketches(aid, res):
    """PC 분석의 부재·축 → 휴대폰 스케치 항목 (uid pcm-<도면>-<부재 id>, pcx-<도면>-<축 순번>, src='pc')"""
    out = []
    for m in res.members:
        k = SK_KIND.get(m.kind)
        if not k:
            continue
        d = {"uid": f"pcm-{aid}-{m.id}", "kind": k, "name": m.name or "", "src": "pc", "pck": m.kind, "mid": m.id,
             "color": "#2563eb", "auto": False}
        if k == "column":
            cx, cy = m.center
            b, h = (m.b, m.h) if abs(math.cos(math.radians(m.angle or 0))) >= 0.7 else (m.h, m.b)
            d.update(b=round(m.b), h=round(m.h), pts=[round(cx - b / 2), round(cy - h / 2), round(cx + b / 2), round(cy + h / 2)])
        else:
            if m.curved or m.p1 is None or m.p2 is None:
                continue
            d["pts"] = [round(m.p1[0]), round(m.p1[1]), round(m.p2[0]), round(m.p2[1])]
            if k == "wall":
                d["t"] = round(m.width)
            else:
                d["w"] = round(m.width)
                d["dbl"] = False
        out.append(d)
    for i, a in enumerate(getattr(res, "axes", []) or []):
        try:
            (x1, y1), (x2, y2) = a["p1"], a["p2"]
        except (KeyError, TypeError, ValueError):
            continue
        out.append({"uid": f"pcx-{aid}-{i}", "kind": "axis", "text": a.get("name", ""), "src": "pc", "ax": i,
                    "color": "#94a3b8", "pts": [round(x1), round(y1), round(x2), round(y2)]})
    return out


def _schedule_rows(project, sheet_ids, files=None):
    """휴대폰 '일람표' 목록 — 프로젝트 일람표(PC 일람표 분석) + 도면 부재 단면(이름·크기)
    files: {} 를 넘기면 일람표 DXF 마다 전체 선·글자를 한 번씩 담음 (meta 'sched_dwg' — 부재는 dwgf·box 로 칸 위치만)"""
    rows = []
    try:
        info = db.project_info(project) if project else {}
    except Exception:       # noqa: BLE001
        info = {}
    fkeys = {}
    for es in (info.get("schedule") or {}).values():
        for e in es:
            r = {"src": "list", "code": e.get("code", ""), "name": e.get("name", ""), "story": e.get("story", ""),
                 "kind": e.get("kind", ""), "b": e.get("b"), "h": e.get("h")}
            pos = []
            for p in e.get("pos") or []:
                pos.append({k: p.get(k) for k in ("pos", "b", "h", "top", "bot", "stir", "main", "hoop") if p.get(k)})
            if pos:
                r["pos"] = pos
            if e.get("box") and e.get("path"):           # 휴대폰 '일람표 도면 보기' — 그 부재 칸 (파일 전체 선 + 칸 범위)
                path = e["path"]
                rect = tuple(e["rect"]) if e.get("rect") else None      # BDOI 일람표 도면(합본 DXF 의 한 영역)
                if files is not None:
                    fkk = (path, rect)
                    if fkk not in fkeys:
                        try:
                            from cad_analysis.sched import sched_dwg
                            wd = sched_dwg.whole(path, rect)
                        except Exception:       # noqa: BLE001
                            wd = None
                        fkeys[fkk] = str(len(files)) if wd else None
                        if wd:
                            files[fkeys[fkk]] = wd
                    fk = fkeys.get(fkk)
                    if fk is not None:
                        ox, oy = files[fk]["ox"], files[fk]["oy"]
                        x0, y0, x1, y1 = e["box"]
                        r["dwgf"], r["box"] = fk, [round(x0 - ox), round(y0 - oy), round(x1 - ox), round(y1 - oy)]
                        if e.get("loc"):
                            r["loc"] = e["loc"]
                else:
                    try:
                        from cad_analysis.sched import sched_dwg
                        dw = sched_dwg.crop(path, e["box"])
                    except Exception:       # noqa: BLE001
                        dw = None
                    if dw:
                        r["dwg"] = dw
            if e.get("file"):
                r["file"] = e["file"]
            if e.get("aid") is not None and e.get("box"):      # (v2.74) 인식한 일람표 도면 — 휴대폰 '일람표확인' 에서 그 도면을 띄우고 이 칸으로 확대
                r["aid"], r["abox"] = e["aid"], [round(v) for v in e["box"]]
            rows.append(r)
    seen = set()
    for aid in sheet_ids or []:
        try:
            _n, res, _c = db.load(aid)
        except Exception:       # noqa: BLE001
            continue
        for m in res.members:
            if not m.name or m.kind not in SK_KIND:
                continue
            b, h = (m.b, m.h) if m.kind == "column" else (m.width, m.depth or 0)
            key = (m.kind, m.name, round(b), round(h))
            if key in seen:
                continue
            seen.add(key)
            rows.append({"src": "section", "name": m.name.replace("_Listcheck", ""), "kind": m.kind, "b": round(b),
                         "h": round(h) or None})
    return rows


def _small_photo(path, side):
    """사진을 긴 변 side px 로 줄인 JPEG (못 줄이면 원본 그대로) — 어플 메모리에 맞게"""
    try:
        import io
        from PIL import Image, ImageOps
        with Image.open(path) as im:
            if max(im.size) > side:
                im = ImageOps.exif_transpose(im).convert("RGB")
                im.thumbnail((side, side), Image.LANCZOS)
                buf = io.BytesIO()
                im.save(buf, "JPEG", quality=78)
                return buf.getvalue(), "image/jpeg"
    except Exception:       # noqa: BLE001
        pass
    with open(path, "rb") as f:
        return f.read(), mimetypes.guess_type(path)[0] or "image/jpeg"


def _photo_refs(rec, uid_of):
    """PC 에서 넣은 장비조사 시험 사진 · 촬영본 스케치가 가리키는 파일 자리 → 어플 고유값 (rec 는 얕은 사본이라 바꿀 곳만 새로)"""
    at = lambda p: uid_of.get(p) or (None if os.path.isabs(str(p)) else p)      # noqa: E731 — 어플에서 온 고유값은 그대로, 없어진 파일은 뺌
    eq = (rec.get("fields") or {}).get("eq")
    if isinstance(eq, dict):
        rec["fields"] = {**rec["fields"], "eq": {c: {**e, "ph": [u for u in map(at, e["ph"]) if u]} if isinstance(e, dict) and isinstance(e.get("ph"), list) else e
                                                for c, e in eq.items()}}
    if isinstance(rec.get("notes"), list):
        rec["notes"] = [{**n, **{k: at(n[k]) for k in ("ph", "sk") if n.get(k)}} if isinstance(n, dict) and n.get("t") == "photo" else n for n in rec["notes"]]


def export_package(path, project, cfg, sheet_ids=None, log=print, photo_side=0):
    """Write all saved floors of `project` (or the given analysis ids) to a .strsv file.
    photo_side: 0 = 사진 원본 그대로, 숫자 = 긴 변을 그만큼으로 줄여서 (과업 보내기)"""
    if sheet_ids is None:
        sheet_ids = [i for i, _ in db.project_sheets(project)]
    if os.path.exists(path):
        os.remove(path)
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    P = SV.purposes(cfg)
    meta = {"format": FORMAT, "version": str(VERSION), "project": project,
            "exported": datetime.now().isoformat(timespec="seconds"), "app": "StrCAD CAD Analysis",
            "purposes": json.dumps(P, ensure_ascii=False),
            "picklists": json.dumps(cfg.get("picklists", {}), ensure_ascii=False),
            **{k: json.dumps(cfg[k], ensure_ascii=False) for k in ("crack_types", "crack_kinds") if isinstance(cfg.get(k), list)},      # 직접 추가한 손상 종류 · 종류 칩
            "pc_sketch": "1"}
    sdw = {}
    meta["schedule"] = json.dumps(_schedule_rows(project, sheet_ids, sdw), ensure_ascii=False, separators=(",", ":"))
    if sdw:
        meta["sched_dwg"] = json.dumps(sdw, ensure_ascii=False, separators=(",", ":"))
    try:                                    # 휴대폰 일람표 '스케치' · '캡쳐본 위치' (PC 에 들여온 것 → 다시 휴대폰으로)
        pinfo = db.project_info(project) if project else {}
        for k in ("sched_sketch", "sched_views"):
            if pinfo.get(k):
                meta[k] = json.dumps(pinfo[k], ensure_ascii=False, separators=(",", ":"))
    except Exception:       # noqa: BLE001
        pass
    try:                                    # 도면 분류 = Works 와 같게 (도면 종류 · 층/종류 순서)
        pinfo2 = db.project_info(project) if project else {}
        tags = pinfo2.get("bdoi_sheets") or {}
    except Exception:       # noqa: BLE001
        pinfo2, tags = {}, {}
    if tags:
        # PC Works › 도면보기 와 똑같은 순서 (survey/bdoi_app.py _bd_types · _bd_levels 와 같게: 기본 종류 + 추가한 종류, 구조평면도 층 = 레벨 높은 층부터)
        types = ST.ordered(cfg.get("bdoi_types"), [v.get("type") for v in tags.values()])
        levels = {t: list((pinfo2.get("bdoi_levels") or {}).get(t, [])) for t in types}
        sts = [r.get("name") for r in sorted(pinfo2.get("stories", []), key=lambda r: -float(r.get("level") or 0))]
        levels["구조평면도"] = sts + [x for x in levels.get("구조평면도", []) if x not in sts]
        meta["sheet_cats"] = json.dumps(types, ensure_ascii=False)
        meta["sheet_levels"] = json.dumps(levels, ensure_ascii=False)
    if pinfo2.get("sheet_cats_m"):          # 어플에서 추가 · 삭제한 분류
        meta["sheet_cats_m"] = json.dumps(pinfo2["sheet_cats_m"], ensure_ascii=False)
    n_prev = _prev_export(con, pinfo2, meta)
    con.executemany("INSERT INTO meta VALUES (?,?)", list(meta.items()))
    n_rec = n_ph = n_sk = 0
    kof = {a: k for k, a in enumerate(sheet_ids, 1)}       # (v2.75) 전개도 → 어플 도면 번호로 상위 도면 잇기
    for k, aid in enumerate(sheet_ids, 1):
        name, res, cs = db.load(aid)
        mt = db.meta(aid)
        origin, ext, mem, bg, gr = _sheet_geometry(res)
        if getattr(res, "turn", 0):
            origin["turn"] = res.turn
        tg = tags.get(str(aid)) if tags else None
        if tg and ST.norm(tg.get("type")) != ST.UNSET:
            origin["cat"], origin["lv"] = tg["type"], tg.get("story", "")
        if getattr(res, "dev", None):                       # 어플 전개도 (상위 도면 · 축 · 크기)
            dv = dict(res.dev)
            dv["parent"] = kof.get(dv.get("parent_aid"))
            origin["dev"] = dv
            origin["cat"] = "전개도"
        con.execute("INSERT INTO sheets VALUES (?,?,?,?,?,?,?,?,?)",
                    (k, aid, mt[2] if mt else k, name, json.dumps(origin), json.dumps(ext),
                     json.dumps(mem, ensure_ascii=False, separators=(",", ":")),
                     json.dumps(bg, separators=(",", ":")), json.dumps(gr, separators=(",", ":"))))
        uid0 = getattr(res, "sheet_uid", "")
        _write_sheet_ext(con, k, res)
        stamped = getattr(res, "sheet_uid", "") != uid0         # 새로 붙인 고유값도 저장 (다시 받을 때 같은 도면으로 알아보게)
        for r in res.surveys:
            if "uid" not in r or "updated" not in r:
                stamped = True
            SV.migrate(r)
        if stamped:      # keep the uids just given to older records, or the phone's edits would look new
            db.save(res, cs if not cs.is_identity() else None, name, aid,
                    project=mt[1] if mt else project, seq=mt[2] if mt else None)
        for r in res.surveys:
            rec = dict(r)
            uids = []
            phs = [p for p in r.get("photos", []) if os.path.exists(p)]
            keep = db.photo_uids(phs)                          # 어플에서 온 사진은 어플 고유값 그대로 (같은 사진이 두 장이 되지 않게)
            for p in phs:
                u = keep.get(p) or photo_uid(p)
                uids.append(u)
                if not con.execute("SELECT 1 FROM photos WHERE uid=?", (u,)).fetchone():
                    if photo_side:
                        data, mime = _small_photo(p, photo_side)
                    else:
                        with open(p, "rb") as f:
                            data = f.read()
                        mime = mimetypes.guess_type(p)[0] or "image/jpeg"
                    con.execute("INSERT INTO photos VALUES (?,?,?,?,?,?)",
                                (u, r["uid"], os.path.basename(p), mime, data, r.get("updated", "")))
                    n_ph += 1
            rec["photos"] = uids
            _photo_refs(rec, dict(zip(phs, uids)))
            con.execute("INSERT INTO surveys VALUES (?,?,?,?,?)",
                        (r["uid"], k, r.get("updated", ""), 0, json.dumps(rec, ensure_ascii=False)))
            n_rec += 1
        for sk in pc_sketches(aid, res):                   # PC 부재·축 → 휴대폰 스케치(부재·축)로 (같이 고치고 다시 가져옴)
            con.execute("INSERT OR REPLACE INTO sketches VALUES (?,?,?,?,?)",
                        (sk["uid"], k, PC_STAMP, 0, json.dumps(sk, ensure_ascii=False, separators=(",", ":"))))
        for sk in getattr(res, "sketches", []):
            con.execute("INSERT OR REPLACE INTO sketches VALUES (?,?,?,?,?)",
                        (sk["uid"], k, sk.get("updated", ""), 1 if sk.get("deleted") else 0,
                         json.dumps(sk, ensure_ascii=False, separators=(",", ":"))))
            n_sk += 0 if sk.get("deleted") else 1
    con.commit()
    con.close()
    log(f"모바일 내보내기: 도면 {len(sheet_ids)}장, 검측위치 {n_rec}개, 사진 {n_ph}장"
        + (f", 스케치 {n_sk}개" if n_sk else "") + (f", 전차보고서 손상 {n_prev}개" if n_prev else "") + f" → {path}")
    return {"sheets": len(sheet_ids), "records": n_rec, "photos": n_ph, "sketches": n_sk, "prev": n_prev}


def apply_prev_marks(project, meta, log=print):
    """meta 'prev_marks' = {uid(사진·손상 key): {'aid': 도면, 'x', 'y'(mm)}} → 전차보고서 사진 pos · 손상 pts 첫 자리"""
    try:
        mk = json.loads(meta.get("prev_marks") or "{}") or {}
    except ValueError:
        mk = {}
    if not mk or not project:
        return 0
    info = db.project_info(project)
    pr = info.get("prev_report") or {}
    n = 0
    for ph in pr.get("photos", []):
        m = mk.get(ph.get("uid"))
        if m and m.get("x") is not None:
            ph["pos"] = [m["x"], m["y"], m.get("aid")] + ([m["bx"], m["by"]] if m.get("bx") is not None else [])
            n += 1
    for it in pr.get("items", []):
        m = mk.get(it.get("key"))
        if m and m.get("x") is not None:
            pts = it.setdefault("pts", [])
            p0 = [m["x"], m["y"], m["x"], m["y"], m.get("aid")]
            if pts:
                pts[0][0], pts[0][1], pts[0][4] = m["x"], m["y"], m.get("aid")
            else:
                pts.append(p0)
            n += 1
    if n:
        db.save_project_info(project, info)
        log(f"전차보고서: 휴대폰에서 찍은 위치 {n}개 반영")
    return n


PREV_KEYS = ("key", "story", "no", "member", "cmem", "content", "ctype", "size", "skind", "cw", "b", "d", "ea", "qty", "cmp",
             "repair", "cause", "part", "photos", "ph", "pts")


def _prev_export(con, pinfo, meta):
    """전차보고서(외관조사망도 · 사진첩) → meta 'prev_report' + prev_photos 표 (어플 '전차비교')"""
    pr = (pinfo or {}).get("prev_report") or {}
    if not pr.get("items") and not pr.get("photos") and not pr.get("overlays"):
        return 0
    con.execute("CREATE TABLE IF NOT EXISTS prev_photos (uid TEXT PRIMARY KEY, name TEXT, mime TEXT, data BLOB)")
    photos = []
    for ph in pr.get("photos", []):
        fp = ph.get("file", "")
        if not fp or not os.path.exists(fp):
            continue
        with open(fp, "rb") as f:
            con.execute("INSERT OR REPLACE INTO prev_photos VALUES (?,?,?,?)",
                        (ph["uid"], os.path.basename(fp), mimetypes.guess_type(fp)[0] or "image/jpeg", f.read()))
        photos.append({k: ph.get(k) for k in ("uid", "no", "loc", "content")})
    ovs = []                                # 전차도면 겹치기 (색 있는 부분만 · 평면도 좌표)
    for o in pr.get("overlays", []):
        fp = o.get("file", "")
        if not fp or not os.path.exists(fp):
            continue
        with open(fp, "rb") as f:
            con.execute("INSERT OR REPLACE INTO prev_photos VALUES (?,?,?,?)", (o["uid"], os.path.basename(fp), "image/png", f.read()))
        ovs.append({"uid": o["uid"], "src": o.get("src"), "dst": o.get("dst"), "rect": o.get("rect")})
    out = {"overlays": ovs,
           "floors": [{"story": f.get("story"), "sheets": f.get("sheets", [])} for f in pr.get("floors", [])],
           "items": [{k: it.get(k) for k in PREV_KEYS if it.get(k) not in (None, "", [])} for it in pr.get("items", [])],
           "photos": photos}
    meta["prev_report"] = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    mk = {ph["uid"]: dict({"aid": ph["pos"][2], "x": ph["pos"][0], "y": ph["pos"][1]},
                          **({"bx": ph["pos"][3], "by": ph["pos"][4]} if len(ph["pos"]) >= 5 else {}))
          for ph in pr.get("photos", []) if ph.get("pos") and len(ph["pos"]) >= 3}
    if mk:                                  # 휴대폰에서 찍은 외관사진 위치 → 다시 휴대폰으로
        meta["prev_marks"] = json.dumps(mk, separators=(",", ":"))
    return len(out["items"])


def read_meta(path):
    con = sqlite3.connect(path)
    try:
        return dict(con.execute("SELECT key, value FROM meta").fetchall())
    finally:
        con.close()


PH_RE = re.compile(r"ph_[0-9a-f]{16}")


def originals_index(base, depth=4):
    """휴대폰 원본 사진(파일명에 ph_<id>) 찾기 → {uid: path}. .strsv 옆에 'StrCAD/사진/…' 폴더째 옮긴 경우."""
    out = {}
    if not base or not os.path.isdir(base):
        return out
    base_depth = base.rstrip(os.sep).count(os.sep)
    for root, dirs, files in os.walk(base):
        if root.count(os.sep) - base_depth >= depth:
            dirs[:] = []
        for fn in files:
            if not fn.lower().endswith((".jpg", ".jpeg", ".png", ".heic", ".webp")):
                continue
            m = PH_RE.search(fn)
            key = m.group(0) if m else "name:" + os.path.splitext(fn)[0]      # 새 이름 규칙은 파일 이름으로 찾음
            p = os.path.join(root, fn)
            if key not in out or os.path.getsize(p) > os.path.getsize(out[key]):
                out[key] = p
    return out


def apply_original(cfg, project, uid, name, data):
    """휴대폰 원본 사진 1장 → 가져오기로 만든 축소본(이름에 uid)을 원본으로 바꿈. → (경로, 연결됨)"""
    name = os.path.basename(name or "") or f"{uid}.jpg"
    cur = find_photo_file(cfg, project, uid, name if not PH_RE.search(name) else None)
    ext = os.path.splitext(name)[1].lower() or ".jpg"
    if cur is None:
        folder = os.path.join(os.path.dirname(SV.photo_folder(cfg, project, "x")), "_원본(미연결)")
        os.makedirs(folder, exist_ok=True)
        dst = os.path.join(folder, name)
    else:
        dst = os.path.splitext(cur)[0] + ext
    with open(dst, "wb") as f:
        f.write(data)
    if cur is not None and dst != cur:
        _repoint_photo(project, cur, dst)
        try:
            os.remove(cur)
        except OSError:
            pass
    return dst, cur is not None


def is_originals_package(path):
    try:
        con = sqlite3.connect(path)
        kind = con.execute("SELECT value FROM meta WHERE key='kind'").fetchone()
        con.close()
        return bool(kind and kind[0] == "originals")
    except sqlite3.Error:
        return False


def import_originals(paths, cfg, project=None, log=print, progress=None):
    """원본 사진 불러오기: 어플 '원본 사진 따로 내보내기' 파일(.strsv) 여러 개 또는 사진 폴더 → 축소본을 원본으로.
    → {'ok': 바꾼 수, 'loose': 연결 못 함(_원본(미연결) 폴더), 'files': 처리한 파일 수}"""
    ok = loose = nfile = 0
    for path in paths:
        if os.path.isdir(path):                               # 폴더 (어플 StrCAD/사진/… 를 통째로 옮긴 것)
            idx = originals_index(path)
            for k, (key, fp) in enumerate(idx.items()):
                if not key.startswith("ph_"):
                    continue
                with open(fp, "rb") as f:
                    _dst, hit = apply_original(cfg, project or "", key, os.path.basename(fp), f.read())
                ok, loose = ok + hit, loose + (not hit)
                if progress:
                    progress(k + 1, len(idx))
            nfile += 1
            continue
        con = sqlite3.connect(path)
        try:
            meta = dict(con.execute("SELECT key, value FROM meta").fetchall())
            proj = project or meta.get("project") or ""
            rows = con.execute("SELECT uid, name, data FROM orig_photos").fetchall()
        finally:
            con.close()
        for k, (uid, name, data) in enumerate(rows):
            if not data:
                continue
            _dst, hit = apply_original(cfg, proj, uid, name, data)
            ok, loose = ok + hit, loose + (not hit)
            if progress:
                progress(k + 1, len(rows))
        nfile += 1
        log(f"원본 사진 불러오기: {os.path.basename(path)} — {len(rows)}장")
    log(f"원본 사진: {ok}장을 원본으로 바꿈" + (f" · 연결 못 한 {loose}장은 사진 폴더 '_원본(미연결)'" if loose else ""))
    return {"ok": ok, "loose": loose, "files": nfile}


def find_photo_file(cfg, project, uid, name=None):
    """프로젝트 사진 폴더에서 이름에 uid가 들어간 파일 — 새 이름 규칙(프로젝트_도면_날짜_번호_용도_순번)은 이름으로."""
    base = os.path.dirname(SV.photo_folder(cfg, project, "x"))
    stem = os.path.splitext(os.path.basename(name))[0] if name else None
    for root, _d, files in os.walk(base):
        for fn in files:
            if uid in fn or (stem and os.path.splitext(fn)[0] == stem):
                return os.path.join(root, fn)
    return None


def _repoint_photo(project, old, new):
    """확장자가 바뀐 원본: DB 검측기록의 사진 경로 갱신"""
    for aid, _name in db.project_sheets(project):
        nm, res, cs = db.load(aid)
        hit = False
        for r in res.surveys:
            if old in r.get("photos", []):
                r["photos"] = [new if p == old else p for p in r["photos"]]
                hit = True
        if hit:
            mt = db.meta(aid)
            db.save(res, cs if not cs.is_identity() else None, nm, aid, project=mt[1] if mt else project,
                    seq=mt[2] if mt else None)


def merge_sketches(con, sid, res, report, over=False, skip=()):
    """휴대폰 스케치를 PC 도면에 합침 (uid별 최신 updated 우선, 삭제는 표시만 남김).
    over=True: 받은 파일과 같게 (PC 가 더 나중이어도 바꾸고, 받은 파일에 없는 스케치는 지움 표시)"""
    try:
        rows = con.execute("SELECT uid, updated, deleted, data FROM sketches WHERE sheet_id=?", (sid,)).fetchall()
    except sqlite3.OperationalError:        # 스케치 기능 이전 파일
        return False
    if not hasattr(res, "sketches") or res.sketches is None:
        res.sketches = []
    have = {s.get("uid"): i for i, s in enumerate(res.sketches)}
    changed = False
    for uid, updated, deleted, data in rows:
        if (uid or "").startswith(("pcm-", "pcx-")):
            continue                                 # PC 부재·축 스케치 → link_sketches 에서
        i = have.get(uid)
        if uid in skip:
            continue
        if i is not None:
            t = res.sketches[i].get("updated") or ""
            if t == (updated or "") or (t > (updated or "") and not over):
                continue
        try:
            sk = json.loads(data)
        except ValueError:
            continue
        sk["uid"] = uid
        sk["updated"] = updated
        if deleted:
            sk["deleted"] = 1
        if i is not None and not deleted:
            _keep_link(res, res.sketches[i], sk)
        if i is None:
            have[uid] = len(res.sketches)
            res.sketches.append(sk)
        else:
            res.sketches[i] = sk
        report["sketches"] += 1
        changed = True
    if over:
        inc = {r[0] for r in rows}
        for s in res.sketches:
            if s.get("uid") not in inc and not s.get("deleted"):
                s["deleted"], s["updated"] = 1, SV.now_iso()
                report["sketches"] += 1
                changed = True
    return changed


def _same_axis(a, b, tol=100.0):
    """이름 · 방향이 같고 같은 자리(가운데가 tol mm 안)에 있는 축인가"""
    if a.get("name") != b["name"] or a.get("grp") != b["grp"] or not (a.get("p1") and a.get("p2")):
        return False
    i = 0 if b["grp"] == "v" else 1
    return abs(a["p1"][i] + a["p2"][i] - b["p1"][i] - b["p2"][i]) / 2 < tol


def _keep_link(res, old, sk):
    """(v2.111) 이미 PC 축 · 부재로 등록한 스케치가 어플에서 바뀌어(축척 · 회전 · 이름) 다시 왔을 때:
    또 등록하면 같은 축 · 부재가 두 개가 되므로, 전에 등록한 축 · 부재를 고치고 '등록됨' 표시를 이어 감"""
    p, q = old.get("pts") or [], sk.get("pts") or []
    if len(p) < 4 or len(q) < 4:
        return
    if old.get("pc_ax"):
        ax = next((a for a in getattr(res, "axes", None) or [] if a.get("name") == old.get("text") and a.get("p1") and a.get("p2")
                   and math.dist((*a["p1"], *a["p2"]), p[:4]) < 20), None)
        if ax is None:                                # PC 에서 지웠거나 옮긴 축 → 예전처럼 새로 등록
            return
        ang = math.degrees(math.atan2(q[3] - q[1], q[2] - q[0])) % 180.0
        ax.update(name=sk.get("text") or ax["name"], p1=(q[0], q[1]), p2=(q[2], q[3]), ang=round(ang, 2), grp="v" if 45 <= ang < 135 else "h")
        sk["pc_ax"], sk["deleted"] = 1, 1
    elif old.get("pc_mid"):
        m = next((m for m in res.members if m.id == old["pc_mid"]), None)
        if m is None:
            return
        keys = ("name", "b", "h", "w", "t")
        if math.dist(p[:4], q[:4]) > 5 or any((old.get(k) or "") != (sk.get(k) or "") for k in keys):
            d = dict(sk)
            if m.kind == "column" and sk.get("b") and sk.get("h"):
                d["b"], d["h"] = max(sk["b"], sk["h"]), min(sk["b"], sk["h"])
                m.angle = 0.0 if sk["b"] >= sk["h"] else 90.0
            _apply_sk(res, m, d)
        sk["pc_mid"], sk["deleted"] = m.id, 1


def link_sketches(con, sid, aid, res, report, log=print, promote=True, skip=()):
    """휴대폰 스케치 ↔ PC 부재·축 연동
    · PC 에서 보낸 부재·축(pcm-/pcx-)을 휴대폰에서 고쳤으면 → PC 부재·축에 반영 (이름·크기·위치), 지웠으면 → 지움
    · 휴대폰에서 새로 그린 보·기둥·벽체·축 → PC 부재·축으로 등록 (그 스케치는 '등록됨'으로 숨기고, 그 스케치에 단 검측 기록은 새 부재로)
    → 바뀌었으면 True"""
    from cad_analysis.recog import topology as TP
    try:
        rows = con.execute("SELECT uid, updated, deleted, data FROM sketches WHERE sheet_id=?", (sid,)).fetchall()
    except sqlite3.OperationalError:
        return False
    by_id = {m.id: m for m in res.members}
    changed = False
    ax_del = []
    for uid, updated, deleted, data in rows:
        if not (uid or "").startswith(("pcm-", "pcx-")) or (updated or "") == PC_STAMP or uid in skip:
            continue
        try:
            sk = json.loads(data)
        except ValueError:
            continue
        if not uid.startswith(f"pcm-{aid}-") and not uid.startswith(f"pcx-{aid}-"):
            continue
        if uid.startswith("pcx-"):
            i = sk.get("ax")
            axes = getattr(res, "axes", None) or []
            if i is None or not (0 <= int(i) < len(axes)):
                continue
            if deleted:
                ax_del.append(int(i))
            else:
                p = sk.get("pts") or []
                if len(p) >= 4:
                    axes[int(i)]["p1"], axes[int(i)]["p2"] = (p[0], p[1]), (p[2], p[3])
                if sk.get("text"):
                    axes[int(i)]["name"] = sk["text"]
            report["linked"] = report.get("linked", 0) + 1
            changed = True
            continue
        m = by_id.get(sk.get("mid"))
        if m is None:
            continue
        if deleted:
            TP.delete_member(res, m)
            report["linked"] = report.get("linked", 0) + 1
            changed = True
            continue
        _apply_sk(res, m, sk)
        m.notes.append("현장(휴대폰) 스케치에서 수정")
        report["linked"] = report.get("linked", 0) + 1
        changed = True
    for i in sorted(set(ax_del), reverse=True):
        del res.axes[i]
    # 휴대폰에서 새로 그린 부재·축 → PC 로 등록
    alive = {m.id for m in res.members}
    new_map = {s.get("uid"): s["pc_mid"] for s in getattr(res, "sketches", []) or [] if s.get("pc_mid") in alive}      # 전에 등록한 부재에 단 기록도
    for sk in (list(getattr(res, "sketches", []) or []) if promote else []):     # (v2.75) 전개도 도면은 그림 그대로 (부재 등록 안 함)
        if sk.get("deleted") or sk.get("pc_mid") or sk.get("pc_ax") or sk.get("dev"):
            continue                                 # (v2.75) 전개도 축 · 구간 표시는 스케치 그대로 (어플에서 크기 고치면 다시 그림)
        k = sk.get("kind")
        p = sk.get("pts") or []
        if k == "axis" and len(p) >= 4:
            res.axes = list(getattr(res, "axes", []) or [])
            ang = math.degrees(math.atan2(p[3] - p[1], p[2] - p[0])) % 180.0
            ax = {"name": sk.get("text") or f"S{len(res.axes) + 1}", "p1": (p[0], p[1]), "p2": (p[2], p[3]),
                  "ang": round(ang, 2), "grp": "v" if 45 <= ang < 135 else "h"}
            same = next((a for a in res.axes if _same_axis(a, ax)), None)
            if same is not None:                      # (v2.111) 어플에서 축을 다시 인식함 → 두 개로 만들지 않고 고침
                same.update(ax)
            else:
                res.axes.append(ax)
            sk["pc_ax"], sk["deleted"] = 1, 1
            report["promoted"] = report.get("promoted", 0) + 1
            changed = True
        elif k in ("column", "beam", "wall") and len(p) >= 4:
            m = _new_member_from_sk(res, sk)
            if m is None:
                continue
            sk["pc_mid"], sk["deleted"] = m.id, 1
            new_map[sk.get("uid")] = m.id
            report["promoted"] = report.get("promoted", 0) + 1
            changed = True
    if new_map or any((r.get("skm") or "").startswith("pcm-") for r in res.surveys):
        for r in res.surveys:                         # 스케치에 단 검측 기록 → 부재로
            sk_uid = r.get("skm") or ""
            if sk_uid in new_map:
                r["member"] = new_map[sk_uid]
                r.pop("skm", None)
                changed = True
            elif sk_uid.startswith(f"pcm-{aid}-"):
                try:
                    r["member"] = int(sk_uid.rsplit("-", 1)[1])
                    r.pop("skm", None)
                    changed = True
                except ValueError:
                    pass
    if changed:
        TP.sync_all(res)
    return changed


def _apply_sk(res, m, sk):
    from cad_analysis.recog import topology as TP
    from cad_analysis.recog import staged as ST
    if sk.get("name") is not None:
        m.name = sk["name"]
        m.name_source = "user"
    p = sk.get("pts") or []
    if m.kind == "column":
        if sk.get("b"):
            m.b, m.h = float(sk["b"]), float(sk.get("h") or sk["b"])
        if len(p) >= 4:
            cx, cy = (p[0] + p[2]) / 2, (p[1] + p[3]) / 2
            if m.node in res.nodes and math.dist((cx, cy), res.nodes[m.node].xy) > 5:
                TP.move_node(res, m.node, cx, cy)
        m.polygon = ST._rect(res.nodes[m.node].xy if m.node in res.nodes else m.center, m.b, m.h, m.angle)
    else:
        if sk.get("t"):
            m.width = float(sk["t"])
        if sk.get("w"):
            m.width = float(sk["w"])
        if len(p) >= 4:
            for nid, q in ((m.n1, (p[0], p[1])), (m.n2, (p[2], p[3]))):
                if nid in res.nodes and math.dist(q, res.nodes[nid].xy) > 5:
                    TP.move_node(res, nid, q[0], q[1])
    m.user = True


def _new_member_from_sk(res, sk):
    from cad_analysis.recog import topology as TP
    p = sk["pts"]
    name = sk.get("name") or ""
    if sk["kind"] == "column":
        cx, cy = (p[0] + p[2]) / 2, (p[1] + p[3]) / 2
        b, h = float(sk.get("b") or abs(p[2] - p[0]) or 500), float(sk.get("h") or abs(p[3] - p[1]) or 500)
        m = TP.add_column(res, cx, cy, max(b, h), min(b, h), 0.0 if b >= h else 90.0, 300.0, name=name)
    else:
        mm = re.match(r"^[^A-Z]*([A-Z]+)\d", name.upper())          # RB1 · B1 → 보, G1 · -1G1 → 거더 (이름 없으면 휴대폰의 거더/보 선택)
        is_b = mm.group(1)[-1] == "B" if mm else sk.get("bk") == "B"
        kind = "wall" if sk["kind"] == "wall" else ("beam" if is_b else "girder")
        n1 = TP.resolve_point(res, p[0], p[1], 300.0)
        n2 = TP.resolve_point(res, p[2], p[3], 300.0)
        if n1 == n2:
            return None
        m = TP.add_linear(res, kind, n1, n2, float(sk.get("t") or sk.get("w") or 200), name=name)
    if m is not None:
        m.notes.append("현장(휴대폰) 스케치에서 등록")
        m.user = True
    return m


def apply_sched_marks(project, meta, log=print):
    """meta 'sched_sketch' · 'sched_views' (키 = 부호|층) → project_info 에 합치기 (나중 것이 이김). → 새로 들어온 스케치 수"""
    if not project:
        return 0
    info = db.project_info(project)
    n, changed = 0, False
    try:                                    # 휴대폰 '영역 수정' — 일람표 칸(인식 영역)을 다시 잡은 것 → 부재 box
        boxes = json.loads(meta.get("sched_boxes") or "{}")
    except ValueError:
        boxes = {}
    if isinstance(boxes, dict) and boxes:
        for es in (info.get("schedule") or {}).values():
            for e in es:
                b = boxes.get(f"{e.get('code') or e.get('name') or ''}|{e.get('story') or ''}")
                if b and b.get("box") and e.get("box") != b["box"]:
                    e["box"] = [round(v) for v in b["box"]]
                    changed = True
    for k in ("sched_sketch", "sched_views"):
        try:
            new = json.loads(meta.get(k) or "{}")
        except ValueError:
            new = {}
        if not isinstance(new, dict) or not new:
            continue
        cur = info.get(k) or {}
        for key, v in new.items():
            old = cur.get(key)
            if v is None or (isinstance(v, dict) and v.get("del")):
                if key in cur:
                    cur.pop(key)
                    changed = True
                continue
            if old != v and (not old or str((v or {}).get("t", "")) >= str((old or {}).get("t", ""))):
                cur[key] = v
                changed = True
                if k == "sched_sketch":
                    n += 1
        info[k] = cur
    if changed:
        db.save_project_info(project, info)
        log(f"휴대폰 일람표 스케치 {n}개 반영")
    return n


def apply_sched_edits(project, edits, log=print):
    """휴대폰에서 고친 일람표(다른 층 일람 → 이 층에 복사 / 이 층으로 바꾸기)를 프로젝트 일람표에 반영.
    edits = [{"op": "copy"|"move", "code": 원래 부호, "name": "G1", "kind": .., "story": 새 층, "new": 새 부호}]
    같은 파일을 여러 번 들여와도 한 번만 반영됨 (새 부호가 이미 있으면 건너뜀)."""
    import copy as _copy
    if not edits or not project:
        return 0
    info = db.project_info(project)
    sched = info.get("schedule") or {}
    n = 0
    for ed in edits:
        new, op = ed.get("new"), ed.get("op")
        if op == "rebar":                               # 휴대폰 캡쳐본 인식 › 배근에 입히기 = 현장 확인한 일람표 배근으로 저장
            for es in sched.values():
                for e in es:
                    if e.get("code") == ed.get("code") and str(e.get("story") or "") == str(ed.get("story") or ""):
                        if ed.get("pos") and e.get("pos") != ed["pos"]:
                            e["pos"] = ed["pos"]
                            n += 1
                        if ed.get("b"):
                            e["b"] = ed["b"]
                        if ed.get("h"):
                            e["h"] = ed["h"]
                        e["checked"] = {"by": ed.get("by", ""), "at": ed.get("at", "")}
            continue
        if not new or op not in ("copy", "move"):
            continue
        if any(e.get("code") == new for es in sched.values() for e in es):
            continue                                    # 이미 반영
        src = next(((f, e) for f, es in sched.items() for e in es
                    if e.get("code") == ed.get("code") and e.get("name") == ed.get("name")
                    and (not ed.get("kind") or e.get("kind") == ed.get("kind"))), None)
        if not src:
            continue
        f, e = src
        if op == "copy":
            ne = _copy.deepcopy(e)
            ne["code"], ne["story"] = new, ed.get("story", "")
            if ed.get("newname"):                       # 휴대폰 '부재 복사' — 층·이름 바꿔 등록
                ne["name"] = ed["newname"]
            sched[f].append(ne)
        else:
            e["code"], e["story"] = new, ed.get("story", "")
        n += 1
    if n:
        info["schedule"] = sched
        db.save_project_info(project, info)
        log(f"휴대폰 일람표 수정 {n}건 반영 (다른 층 일람 → 복사·바꾸기)")
    return n


def import_package(path, cfg, log=print, originals_dir="auto", project=None, on_new_sheet=None, over=False, skip=(), trash=True):
    """Merge a .strsv edited on the phone back into the local DB. Returns a report dict.
    originals_dir: 휴대폰 원본 사진을 찾을 폴더 ('auto' = .strsv 가 있는 폴더, None = 찾지 않음)
    project: 넣을 프로젝트 (BDOI 는 지금 연 프로젝트 — 다른 PC 에서 프로젝트 이름이 달라도 여기로)
    on_new_sheet(aid, name, cat, lv): 이 PC 에 없어 새로 만든 도면마다 (BDOI → Works 도면 종류·층 표시)
    over: False = 합치기(나중에 고친 쪽), True = 덮어쓰기(받은 도면의 기록 · 스케치를 받은 파일과 같게) — survey/task_file.py
    skip: 건드리지 않을 기록 · 스케치 고유값   trash: 지운 검측의 사진 파일을 '_삭제사진' 으로 옮김 (False = 그대로 둠)"""
    if is_originals_package(path):              # 어플 '원본 사진 따로 내보내기' 파일
        r = import_originals([path], cfg, log=log)
        return {"originals": r["ok"], "added": 0, "updated": 0, "deleted": 0, "photos": r["ok"], "sheets": 0, "only_originals": True}
    originals = originals_index(os.path.dirname(os.path.abspath(path)) if originals_dir == "auto" else originals_dir)
    con = sqlite3.connect(path)
    try:
        meta = dict(con.execute("SELECT key, value FROM meta").fetchall())
    except sqlite3.DatabaseError as ex:         # 다른 파일 · 덜 받은 파일
        con.close()
        raise ValueError("현장조사 파일(.strsv)을 읽을 수 없습니다. 덜 받은 파일이거나 다른 파일입니다.\n"
                         "휴대폰에서 다시 내보내거나 다시 내려받아 주세요.") from ex
    if meta.get("format") != FORMAT:
        con.close()
        raise ValueError("StrCAD 현장조사 파일(.strsv)이 아닙니다.")
    try:
        return _import_open(con, meta, cfg, log, originals, project, on_new_sheet, over, set(skip), trash)
    finally:
        con.close()


def _merge_sheet_cats(meta, cfg, project):
    """(v2.113) 어플 도면 LIST 에서 추가 · 삭제한 분류 → 추가한 것은 PC 도면 종류에도, 추가 · 삭제 목록은 다음에 내보낼 때 다시 어플로"""
    try:
        d = json.loads(meta.get("sheet_cats_m") or "null")
    except ValueError:
        return
    if not isinstance(d, dict):
        return
    lst = cfg.setdefault("bdoi_types", [])
    for c in d.get("add") or []:
        t = ST.norm(c) if isinstance(c, str) else ST.UNSET
        if t != ST.UNSET and t not in lst and t not in ST.SHEET_TYPES:
            lst.append(t)
    if project:
        info = db.project_info(project)
        if info.get("sheet_cats_m") != d:
            info["sheet_cats_m"] = d
            db.save_project_info(project, info)


def _import_open(con, meta, cfg, log, originals, project, on_new_sheet, over=False, skip=frozenset(), trash=True):
    """열어 둔 조사 파일(con) → PC DB. 도면 하나가 잘못돼도 나머지 도면은 계속 가져옴 (import_package 에서 부름)"""
    project = project or meta.get("project", "")
    # purposes / pick lists added on the phone → keep them on the PC too
    try:
        for name, p in json.loads(meta.get("purposes", "{}")).items():
            if name not in SV.DEFAULT_PURPOSES:
                cfg.setdefault("survey_purposes", {}).setdefault(name, p)
        ct = [t for t in json.loads(meta.get("crack_types") or "[]") if isinstance(t, dict) and t.get("k")]      # 직접 추가한 손상 종류 · 종류 칩 (양쪽 것 모두)
        if ct:
            have = {t.get("k") for t in cfg.get("crack_types") or []}
            cfg["crack_types"] = list(cfg.get("crack_types") or []) + [t for t in ct if t["k"] not in have]
        ck = json.loads(meta.get("crack_kinds") or "[]")
        if isinstance(ck, list) and ck:
            cfg["crack_kinds"] = list(dict.fromkeys([*ck, *(cfg.get("crack_kinds") or [])]))
        for k, vals in json.loads(meta.get("picklists", "{}")).items():
            for v in vals:
                SV.add_pick(cfg, k, v)
    except ValueError:
        pass
    _merge_sheet_cats(meta, cfg, project)
    report = {"sheets": 0, "added": 0, "updated": 0, "deleted": 0, "kept": 0, "photos": 0, "renumbered": 0,
              "missing": [], "originals": 0, "sketches": 0,
              "no_image": [], "failed": []}         # 바탕 그림이 없는 도면 이름 · 못 가져온 도면 '이름: 이유'
    try:                                    # 휴대폰 일람표 '이 층에 복사 · 이 층으로 바꾸기'
        report["sched"] = apply_sched_edits(project, json.loads(meta.get("sched_edits") or "[]"), log)
    except Exception as ex:     # noqa: BLE001
        log(f"일람표 수정 반영 실패: {ex}")
    _marks_to_pc(con, meta, project, log)
    try:                                    # 휴대폰 일람표 '스케치'(현장 배근 스케치) · '캡쳐본 위치' → 프로젝트에
        report["sched_sketch"] = apply_sched_marks(project, meta, log)
    except Exception as ex:     # noqa: BLE001
        log(f"일람표 스케치 반영 실패: {ex}")
    try:                                    # 휴대폰 '전차비교' 외관사진 위치 찍기 · 전차 손상 위치 옮김 → 프로젝트 전차보고서에
        report["prev_marks"] = apply_prev_marks(project, meta, log)
    except Exception as ex:     # noqa: BLE001
        log(f"전차보고서 위치 반영 실패: {ex}")
    photos = {u: (n, d) for u, n, d in con.execute("SELECT uid, name, data FROM photos")}
    rows = con.execute("SELECT id, analysis_id, name, origin, extents, background, grid, members FROM sheets ORDER BY seq").fetchall()
    sid2aid, devs = {}, []                               # (v2.75) 전개도 → 상위 도면(PC aid) 잇기

    def one(sid, aid, name, origin, extents, bgj, gridj, memj):
        """도면 하나 가져오기"""
        ext, row = _package_ext(con, sid), (name, origin, extents, bgj, gridj, memj)
        json.loads(extents or "{}"), json.loads(origin or "{}")          # 깨진 도면은 여기서 걸러짐
        aid = _local_sheet(aid, name, project, (ext or {}).get("suid", ""), extents)
        if aid is None:
            aid = _sheet_from_package(con, sid, row, project, log)
            if aid is None:
                report["missing"].append(name)
                return
            report["new_sheets"] = report.get("new_sheets", 0) + 1
            if on_new_sheet:
                try:
                    o = json.loads(origin or "{}")
                    on_new_sheet(aid, name, o.get("cat") or "", o.get("lv") or "")
                except Exception as ex:     # noqa: BLE001
                    log(f"새 도면 분류 표시 실패: {ex}")
        elif on_new_sheet:                               # 어플 도면 LIST 에서 분류 · 층을 바꿨으면 PC Works 도 같게
            try:
                o = json.loads(origin or "{}")
                if o.get("cat") and (o["cat"] != ST.UNSET or o.get("catm")):      # catm = 어플에서 일부러 '미정' 으로 (분류 삭제 …)
                    on_new_sheet(aid, name, o["cat"], o.get("lv") or "", existing=True)
            except Exception as ex:     # noqa: BLE001
                log(f"도면 분류 맞추기 실패: {ex}")
        lname, res, cs = db.load(aid)
        sid2aid[sid] = aid
        try:
            _dv = json.loads(origin or "{}").get("dev")
        except Exception:       # noqa: BLE001
            _dv = None
        if isinstance(_dv, dict):
            devs.append((aid, _dv))
        report.setdefault("aids", []).append(aid)
        turned, back = _phone_turn(res, cs, aid, project, origin, log, over)      # 어플에서 돌린 도면 → PC 도면도 같이 (맨 먼저)
        filled = _fill_background(con, sid, ext, row, res, log)              # PC 에 바탕 그림이 없으면 조사 파일 것으로
        if (res.bg_image or (ext and ext["kind"] == "photo")) and not _has_background(res):
            report["no_image"].append(name)
        scaled = _phone_rescale(res, aid, project, origin, extents, log)      # 어플에서 축척을 맞춘 도면 → PC 도면도 같이
        mt = db.meta(aid)
        folder = SV.photo_folder(cfg, mt[1] if mt else project, lname)
        local = {}
        for r in res.surveys:
            SV.migrate(r)
            local[r["uid"]] = r
        known_paths, ph_new = {}, {}                          # ph_new: 이번에 꺼낸 사진 {파일: 어플 고유값}
        mine = [p for r in res.surveys for p in r.get("photos", []) if os.path.exists(p)]
        for p in mine:
            known_paths[photo_uid(p)] = p
        for p, u in db.photo_uids(mine).items():
            known_paths[u] = p
        changed = False

        def drop(cur):
            res.surveys.remove(cur)
            report["deleted"] += 1
            if not trash:
                return
            try:                                        # (v2.76) 어플에서 지운 검측 → 그 사진도 '_삭제사진' 으로
                keep = [p for r in res.surveys for p in r.get("photos", [])]
                report["photos_trashed"] = report.get("photos_trashed", 0) + SV.trash_photos(
                    cfg, mt[1] if mt else project, cur.get("photos", []), keep)
            except Exception:       # noqa: BLE001
                pass
        if over:                                         # 덮어쓰기: 받은 파일에 없는 검측은 지움 (번호가 겹쳐 바뀌지 않게 먼저)
            inc = {r[0] for r in con.execute("SELECT uid FROM surveys WHERE sheet_id=?", (sid,))}
            for cur in [r for r in res.surveys if r["uid"] not in inc]:
                drop(cur)
                changed = True
        for uid, updated, deleted, rj in con.execute(
                "SELECT uid, updated, deleted, rec FROM surveys WHERE sheet_id=?", (sid,)).fetchall():
            cur = local.get(uid)
            if uid in skip:
                continue
            if cur is not None:
                t = cur.get("updated") or ""
                if (t == (updated or "") and not deleted) or (t > (updated or "") and not over):
                    report["kept"] += 1
                    continue
            if deleted:
                if cur is not None:
                    drop(cur)
                    changed = True
                continue
            rec = json.loads(rj)
            if cur is None and any(int(x.get("no") or 0) == int(rec.get("no") or 0)
                                   and SV.no_group(x.get("purpose")) == SV.no_group(rec.get("purpose")) for x in res.surveys):
                old = rec.get("no")                  # (하중조사 · 전경사진은 번호를 따로 셈 — 같은 묶음 안에서만 겹침)
                rec["no"] = SV.next_no(res.surveys, rec.get("purpose"))
                rec["memo"] = (rec.get("memo", "") + f"\n(가져오기 시 번호 {old}→{rec['no']} 변경)").strip()
                report["renumbered"] += 1
            # photo uids → files in the project photo folder (용도별 하위 폴더: 균열검토 · 하중조사 …)
            rfolder0 = rfolder = SV.purpose_folder(folder, rec.get("purpose"))
            paths = []
            for u in rec.get("photos", []):
                rfolder = SV.equip_photo_folder(rfolder0, rec, u)     # (v2.76) 장비조사 = 시험별 폴더
                if u in known_paths:
                    paths.append(known_paths[u])
                elif u in photos and PH_RE.fullmatch(u or ""):
                    # 휴대폰 사진: 파일 이름에 uid → 같은 사진은 한 파일, 원본이 있으면 원본으로
                    pname, data = photos[u]
                    pre = f"{int(rec.get('no') or 0):03d}_"
                    if not pname.startswith("ph_"):
                        pre = ""                          # 새 이름 규칙(프로젝트_도면_날짜_번호_용도_순번)은 그대로
                    orig = originals.get(u) or originals.get("name:" + os.path.splitext(pname)[0])
                    if orig:
                        pname = os.path.splitext(pname)[0] + os.path.splitext(orig)[1].lower()
                    os.makedirs(rfolder, exist_ok=True)
                    dst = find_photo_file(cfg, mt[1] if mt else project, u, None if PH_RE.search(pname) else pname) or \
                        os.path.join(rfolder, pname if pname.startswith(pre) else pre + pname)
                    if orig and os.path.splitext(dst)[1].lower() != os.path.splitext(orig)[1].lower():
                        dst = os.path.splitext(dst)[0] + os.path.splitext(orig)[1].lower()
                    if orig and (not os.path.exists(dst) or os.path.getsize(dst) != os.path.getsize(orig)):
                        shutil.copyfile(orig, dst)
                        report["originals"] += 1
                        report["photos"] += 1
                    elif not os.path.exists(dst):
                        with open(dst, "wb") as f:
                            f.write(data)
                        report["photos"] += 1
                    known_paths[u] = dst
                    paths.append(dst)
                elif u in photos:
                    pname, data = photos[u]
                    os.makedirs(rfolder, exist_ok=True)
                    pre = f"{int(rec.get('no') or 0):03d}_"
                    dst = os.path.join(rfolder, pname if pname.startswith(pre) else pre + pname)
                    k = 1
                    while os.path.exists(dst) and photo_uid(dst) != u:
                        stem, ext = os.path.splitext(dst)
                        dst = f"{stem}_{k}{ext}"
                        k += 1
                    if not os.path.exists(dst):
                        with open(dst, "wb") as f:
                            f.write(data)
                        report["photos"] += 1
                    known_paths[u] = dst
                    paths.append(dst)
            rec_uids, rec["photos"] = rec.get("photos", []), paths
            if cur is not None:
                rec["id"] = cur["id"]
                res.surveys[res.surveys.index(cur)] = rec
                report["updated"] += 1
            else:
                rec["id"] = max((s["id"] for s in res.surveys), default=0) + 1
                res.surveys.append(rec)
                report["added"] += 1
            local[uid] = rec
            ph_new.update((known_paths[u], u) for u in rec_uids if PH_RE.fullmatch(u or "") and u in known_paths)
            changed = True
        db.set_photo_uids(ph_new)
        if merge_sketches(con, sid, res, report, over, skip):
            changed = True
        if link_sketches(con, sid, aid, res, report, log=log, skip=skip, promote=not isinstance(_dv, dict) and not getattr(res, "dev", None)):
            changed = True
        if back and (changed or scaled or filled):       # PC 에서 돌린 도면: 합친 뒤 PC 방향으로
            from cad_analysis.survey import sheets as SH
            SH.turn(res, back, image=filled)
        if changed or scaled or filled or turned:
            db.save(res, cs if not cs.is_identity() else None, lname, aid,
                    project=mt[1] if mt else project, seq=mt[2] if mt else None)
        report["sheets"] += 1

    for r in rows:
        try:
            one(*r)
        except Exception as ex:     # noqa: BLE001 — 한 장이 잘못돼도 나머지는 가져옴
            report["failed"].append(f"{r[2]}: {ex}")
            log(f"도면 '{r[2]}' 가져오기 실패: {ex}")
    for daid, dv in devs:                                 # 전개도: 상위 도면 = PC aid 로 (DXF 내보내기 때 도면 옆에)
        try:
            nd = {k: v for k, v in dv.items() if k != "parent"}
            nd["parent_aid"] = sid2aid.get(dv.get("parent"), dv.get("parent_aid"))
            dname, dres, dcs = db.load(daid)
            if (getattr(dres, "dev", None) or {}) != nd:
                dres.dev = nd
                dmt = db.meta(daid)
                db.save(dres, dcs if not dcs.is_identity() else None, dname, daid,
                        project=dmt[1] if dmt else project, seq=dmt[2] if dmt else None)
            report["devs"] = report.get("devs", 0) + 1
        except Exception as ex:     # noqa: BLE001
            log(f"전개도 잇기 실패: {ex}")
    log(f"모바일 가져오기: 추가 {report['added']}, 수정 {report['updated']}, 삭제 {report['deleted']}, "
        f"변경 없음 {report['kept']}, 사진 {report['photos']}장"
        + (f" (원본 {report['originals']}장)" if report["originals"] else "")
        + (f", 번호 변경 {report['renumbered']}" if report["renumbered"] else "")
        + (f", 스케치 {report['sketches']}건 반영" if report["sketches"] else "")
        + (f", 부재·축 수정 {report['linked']}건" if report.get("linked") else "")
        + (f", 스케치 → 부재·축 등록 {report['promoted']}건" if report.get("promoted") else "")
        + (f" · DB에 없는 도면: {', '.join(report['missing'])}" if report["missing"] else "")
        + (f" · 바탕 그림이 없는 도면: {', '.join(report['no_image'])}" if report["no_image"] else "")
        + (f" · 가져오지 못한 도면 {len(report['failed'])}장" if report["failed"] else ""))
    return report


# ============================================================================
#  Wi-Fi link: the PC serves the mobile app and the package to phones on the same network
# ============================================================================
import socket
import tempfile
import threading
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

from cad_analysis.theme import resource as _resource  # noqa: E402
MOBILE_DIR = _resource("mobile")


def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


class LinkServer:
    """http://<PC IP>:<port>/  → mobile app (PC에서 받기 / PC로 보내기 enabled)."""

    def __init__(self, cfg, port=8765, on_imported=None, log=print, importer=None):
        self.cfg, self.port, self.on_imported, self.log = cfg, port, on_imported, log
        self.importer = importer            # 받은 파일을 합치는 함수(path) → report. 없으면 import_package 그대로
        self.httpd = None
        self.lock = threading.Lock()

    @property
    def url(self):
        return f"http://{local_ip()}:{self.port}/"

    def start(self):
        outer = self

        class H(SimpleHTTPRequestHandler):
            def __init__(self, *a, **k):
                super().__init__(*a, directory=MOBILE_DIR, **k)

            def log_message(self, *a):
                pass

            def end_headers(self):
                # the Android app (APK) calls from its own origin → allow cross-origin requests on the LAN
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                super().end_headers()

            def do_OPTIONS(self):
                self.send_response(204)
                self.end_headers()

            def _photo(self, qs):
                """휴대폰 원본 사진 1장: 가져오기로 만든 축소본(이름에 uid)을 원본으로 교체"""
                uid = qs.get("uid", [""])[0]
                project = qs.get("project", [""])[0]
                name = os.path.basename(qs.get("name", [""])[0]) or f"{uid}.jpg"
                n = int(self.headers.get("Content-Length") or 0)
                data = self.rfile.read(n)
                if not PH_RE.fullmatch(uid) or not data:
                    return self._json(400, {"error": "bad photo"})
                with outer.lock:
                    dst, _ok = apply_original(outer.cfg, project, uid, name, data)
                outer.log(f"원본 사진 수신: {os.path.basename(dst)} ({len(data) / 1e6:.1f} MB)")
                return self._json(200, {"ok": True, "path": dst})

            def _json(self, code, obj):
                b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                u = urlparse(self.path)
                if u.path == "/api/ping":
                    return self._json(200, {"app": "strcad", "ok": True})
                if u.path == "/api/projects":
                    return self._json(200, [p for p in db.projects() if p is not None])
                if u.path == "/api/package":
                    project = parse_qs(u.query).get("project", [""])[0]
                    if not db.project_sheets(project):
                        return self._json(404, {"error": f"프로젝트 '{project}' 에 저장된 도면이 없습니다."})
                    fd, tmp = tempfile.mkstemp(suffix=".strsv")
                    os.close(fd)
                    try:
                        with outer.lock:
                            export_package(tmp, project, outer.cfg, log=outer.log)
                        with open(tmp, "rb") as f:
                            data = f.read()
                    finally:
                        os.remove(tmp)
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                if u.path in ("", "/"):
                    self.path = "/index.html"
                return super().do_GET()

            def do_POST(self):
                u = urlparse(self.path)
                if u.path == "/api/photo":
                    return self._photo(parse_qs(u.query))
                if u.path != "/api/upload":
                    return self._json(404, {"error": "not found"})
                n = int(self.headers.get("Content-Length") or 0)
                data = self.rfile.read(n)
                fd, tmp = tempfile.mkstemp(suffix=".strsv")
                with os.fdopen(fd, "wb") as f:
                    f.write(data)
                try:
                    with outer.lock:
                        rep = (outer.importer or (lambda f: import_package(f, outer.cfg, log=outer.log, originals_dir=None)))(tmp)
                    if outer.on_imported:
                        outer.on_imported(rep)
                    return self._json(200, {k: v for k, v in rep.items() if not k.startswith("_")})
                except Exception as e:      # noqa: BLE001
                    return self._json(400, {"error": str(e)})
                finally:
                    os.remove(tmp)

        H.extensions_map = dict(SimpleHTTPRequestHandler.extensions_map, **{
            ".wasm": "application/wasm", ".webmanifest": "application/manifest+json", ".js": "text/javascript"})
        self.httpd = ThreadingHTTPServer(("0.0.0.0", self.port), H)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        return self.url

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None
