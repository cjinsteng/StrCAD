"""시험용 .strsv 만들기 — 어플(mobile/js/newsheet.js addSheet)이 쓰는 모양 그대로"""
import io
import json
import sqlite3

from cad_analysis.link import sync


def png(w=400, h=300, fmt="JPEG"):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(im)
    d.rectangle((20, 20, w - 20, h - 20), outline="black", width=6)
    d.line((20, 20, w - 20, h - 20), fill="black", width=6)
    b = io.BytesIO()
    im.save(b, fmt)
    return b.getvalue()


def rec(uid, no, x, y, updated="2026-12-01T00:00:00.000Z"):
    return {"uid": uid, "id": no, "no": no, "purpose": "부재검측", "x": x, "y": y, "name": "G1", "updated": updated, "photos": [], "fields": {}}


def make(path, sheets, project="건물A", recs=()):
    """sheets = [{id, aid, name, w, h, kind, image, suid, cat, lv, bg, rect, ox, oy}] · recs = [(sheet_id, rec)]"""
    con = sqlite3.connect(path)
    con.executescript(sync.SCHEMA)
    con.executemany("INSERT INTO meta VALUES (?,?)", list({"format": sync.FORMAT, "version": "1", "project": project}.items()))
    for k, s in enumerate(sheets, 1):
        sid, w, h, ox, oy = s.get("id", k), s.get("w", 40000), s.get("h", 30000), s.get("ox", 0), s.get("oy", 0)
        org = {"ox": ox, "oy": oy}
        for a, b in (("cat", "cat"), ("lv", "lv")):
            if s.get(a):
                org[b] = s[a]
        con.execute("INSERT INTO sheets VALUES (?,?,?,?,?,?,?,?,?)", (sid, s.get("aid"), k, s["name"], json.dumps(org),
                    json.dumps({"w": w, "h": h}), json.dumps(s.get("members", [])), json.dumps(s.get("bg", [])), "[]"))
        if s.get("suid"):
            con.execute("INSERT INTO sheet_ext VALUES (?,?,?,?,?,?,?,?)", (sid, s["suid"], s.get("kind", "photo"), s.get("image"),
                        "image/jpeg" if s.get("image") else None, 400, 300, json.dumps(s.get("rect") or [ox, oy, ox + w, oy + h])))
        if s.get("pdf"):
            con.execute("INSERT INTO sheet_pdf VALUES (?,?,?)", (sid, 0, s["pdf"]))
    for sid, r in recs:
        con.execute("INSERT INTO surveys VALUES (?,?,?,0,?)", (r["uid"], sid, r["updated"], json.dumps(r, ensure_ascii=False)))
    con.commit()
    con.close()
    return str(path)
