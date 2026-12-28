"""과업 파일(.strtask) — PC BDOI Manager 메인 ↔ 어플 현장조사 메인, 퀵 쉐어로 과업째 주고받기.

· 파일 = 압축 안 한 ZIP:  manifest.json (보낸 곳 · 과업 · 건물 정보) + b/<건물 번호>.strsv (건물마다 조사 파일: 도면 · 기록 · 스케치 · 사진)
· 받을 때 이미 있는 과업이면 비교(diff) → 과업마다 덮어쓰기 · 합치기 · 받지 않기
    them = 보낸 쪽이 바꾼 것, me = 이 PC 가 바꾼 것 (덮어쓰면 사라지는 것)
· 비교 규칙은 어플 mobile/js/taskfile.js 의 diff() 와 같아야 함 (tests/test_task_file.py 의 CASES 를 둘 다 씀)
· 받은 기록은 이 PC 의 도면 DB 옆 task_file.db 에 (bdoi.db 는 여러 PC 가 같이 쓸 수 있는데 도면은 PC 마다 따로라서):  rx = 받은 기록 (과업마다)   known = 마지막으로 주고받은 기록의 고친 때 (PC 에서 지운 것을 알아내려고)
· 덮어쓰기 · 합치기 전 도면 DB 를 backup 폴더에 복사 → undo() 로 되돌림
화면 없음 — 창은 task_file_ui.py
"""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import sqlite3
import tempfile
import uuid
import zipfile
from datetime import datetime

from cad_analysis.common import db
from cad_analysis.common import sheet_types as ST
from cad_analysis.link import sync
from cad_analysis.survey import bdoi_store as BS
from cad_analysis.survey import survey as SV
from cad_analysis.survey import task_share as TS

FORMAT, EXT, VERSION = "strcad-tasks", ".strtask", 1
PHOTO_SIDE = 1280                                   # 어플이 만드는 축소 사진과 같은 크기 (원본은 PC 에 그대로)
SCHEMA = """
CREATE TABLE IF NOT EXISTS rx (id INTEGER PRIMARY KEY AUTOINCREMENT, task TEXT, at TEXT, kind TEXT, dev TEXT, who TEXT, file TEXT, act TEXT, txt TEXT);
CREATE TABLE IF NOT EXISTS known (bld TEXT, uid TEXT, u TEXT, k TEXT, PRIMARY KEY (bld, uid));
CREATE TABLE IF NOT EXISTS tf_kv (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS tf_undo (task TEXT, bld TEXT, project TEXT, file TEXT, at TEXT, PRIMARY KEY (task, bld));
"""
TASK_KO = {"name": "과업명", "kind": "과업 구분", "client": "발주처", "start": "시작일", "end": "마감일", "members": "참여자", "state": "상태"}
BLD_KO = {"name": "건물명", "addr": "주소", "use": "주용도", "year": "준공년도", "struct": "구조", "b1": "지하", "f": "지상", "area": "연면적",
          "found": "기초형식", "target": "계획 검측점", "owners": "담당", "done": "조사 완료"}
KIND_KO = {"app": "어플", "pc": "PC"}


class Bad(Exception):
    """읽을 수 없는 파일 (화면에 그대로 보여 주는 글)"""


def _con():
    os.makedirs(os.path.dirname(db.DB_PATH), exist_ok=True)
    c = sqlite3.connect(os.path.join(os.path.dirname(db.DB_PATH), "task_file.db"), timeout=15)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    return c


def my_id():
    with _con() as c:
        r = c.execute("SELECT v FROM tf_kv WHERE k='me'").fetchone()
        if r:
            return r["v"]
        v = "pc" + uuid.uuid4().hex[:10]
        c.execute("INSERT INTO tf_kv VALUES ('me', ?)", (v,))
        return v


# ---------------------------------------------------------------------- 조사 내용 → 비교용 줄
#   {uid: {"u": 고친 때, "del": 지움, "k": "rec" | "sk", "link": PC 부재로 등록한 스케치, "d": 내용, "sheet": 도면 이름}}
def _item(k, u, dead, d, sheet):
    return {"u": u or "", "del": bool(dead), "k": k, "link": bool(k == "sk" and (d.get("pc_mid") or d.get("pc_ax"))), "d": d, "sheet": sheet}


def _js(t):
    try:
        d = json.loads(t or "{}")
    except ValueError:
        d = {}
    return d if isinstance(d, dict) else {}


def file_items(path):
    """조사 파일(.strsv) → (줄, [(도면 번호, PC 번호, 이름, 고유값, 크기)])"""
    con = sqlite3.connect(path)
    try:
        sheets = con.execute("SELECT s.id, s.analysis_id, s.name, COALESCE(x.suid,''), s.extents FROM sheets s LEFT JOIN sheet_ext x ON x.sheet_id=s.id ORDER BY s.seq").fetchall()
        nm = {s[0]: s[2] for s in sheets}
        out = {u: _item("rec", t, d, _js(r), nm.get(s, "")) for u, s, t, d, r in con.execute("SELECT uid, sheet_id, updated, deleted, rec FROM surveys")}
        try:
            for u, s, t, d, r in con.execute("SELECT uid, sheet_id, updated, deleted, data FROM sketches"):
                out[u] = _item("sk", t, d, _js(r), nm.get(s, ""))
        except sqlite3.OperationalError:                    # 스케치 기능 이전 파일
            pass
        return out, sheets
    except sqlite3.DatabaseError as e:
        raise Bad(f"조사 파일을 읽을 수 없습니다 ({e})") from e
    finally:
        con.close()


def local_items(project):
    """PC DB 의 한 프로젝트 → (줄, {도면 id: 이름})"""
    out, names = {}, {}
    for aid, _n in db.project_sheets(project):
        name, res, _cs = db.load(aid)
        names[aid] = name
        for r in res.surveys:
            SV.migrate(r)
            out[r["uid"]] = _item("rec", r.get("updated"), False, r, name)
        for s in getattr(res, "sketches", None) or []:
            if s.get("uid"):
                out[s["uid"]] = _item("sk", s.get("updated"), s.get("deleted"), s, name)
        for s in sync.pc_sketches(aid, res):
            out[s["uid"]] = _item("sk", sync.PC_STAMP, False, s, name)
        for v in out.values():
            v.setdefault("aid", aid)
    return out, names


# ---------------------------------------------------------------------- 비교 (어플 taskfile.js diff() 와 같은 규칙)
def _sk_same(a, b):
    def f(x):
        return [[round(float(v)) for v in x.get("pts") or []], x.get("name") or "", x.get("text") or ""] + [round(float(x.get(k) or 0)) for k in ("b", "h", "w", "t")]
    try:
        return f(a) == f(b)
    except (TypeError, ValueError):
        return a == b


def diff(inc, loc, known, side):
    """inc = 받은 것, loc = 내 것, side = 내 쪽 "pc" | "app".  → [(누가 "them"|"me", "add"|"mod"|"del", uid, 양쪽 모두 고침)]
    · 부재 · 축(pcm-/pcx-)은 PC 가 기준: PC 에서 보낸 그대로(PC_STAMP)면 어플에서만 바뀐 것으로 봄"""
    out = []
    for uid in list(inc) + [u for u in loc if u not in inc]:
        i, m = inc.get(uid), loc.get(uid)
        kn = known.get(uid)
        if uid.startswith(("pcm-", "pcx-")):
            if side == "pc":                                 # 어플이 고친 부재 · 축만 (한 번 받은 것은 다시 안 봄)
                if i and i["u"] != sync.PC_STAMP and kn != i["u"] and m:
                    if i["del"]:
                        out.append(("them", "del", uid, False))
                    elif not _sk_same(i["d"], m["d"]):
                        out.append(("them", "mod", uid, False))
                continue
            if i and m and m["u"] == i["u"] == sync.PC_STAMP:
                if not _sk_same(i["d"], m["d"]):
                    out.append(("them", "mod", uid, False))
                continue
            if i and m and i["u"] == sync.PC_STAMP:          # 이 어플에서 고친 부재 — PC 로 보낸 뒤(known)에도 다르면 PC 가 다시 바꾼 것
                if m["del"] or not _sk_same(i["d"], m["d"]):
                    out.append(("them", "add" if m["del"] else "mod", uid, False) if kn == m["u"] else ("me", "del" if m["del"] else "mod", uid, False))
                continue
            if m and not i:
                if m["u"] == sync.PC_STAMP and not m["del"]:
                    out.append(("them", "del", uid, False))
                continue
        if (i and i["link"]) or (m and m["link"]):           # 스케치 → PC 부재로 등록됨 (지운 것이 아님)
            continue
        ia, la = bool(i) and not i["del"], bool(m) and not m["del"]
        if ia and la:
            if i["u"] != m["u"]:
                both = kn is not None and kn not in (i["u"], m["u"])
                out.append(("them" if i["u"] > m["u"] else "me", "mod", uid, both))
        elif ia:
            if m:
                out.append(("them", "add", uid, False) if i["u"] > m["u"] else ("me", "del", uid, False))
            else:
                out.append(("me", "del", uid, False) if kn is not None and kn == i["u"] else ("them", "add", uid, False))
        elif la:
            if not i:
                out.append(("me", "add", uid, False))
            elif i["u"] >= m["u"]:
                out.append(("them", "del", uid, False))
            else:
                out.append(("me", "mod", uid, True))
    return out


# ---------------------------------------------------------------------- 바뀐 내용을 글로
_REC_KO = (("purpose", "조사"), ("label", "번호"), ("name", "부재"), ("size_b", "폭"), ("size_h", "춤"), ("length", "길이"), ("exist", "존재"), ("memo", "메모"), ("inspector", "조사자"))
_SK_KO = {"column": "기둥", "beam": "보", "wall": "벽체", "axis": "축", "text": "글자", "img": "그림", "free": "자유선"}


def _v(v):
    t = str(v if v not in (None, "") else "없음").replace("\n", " ")
    return t if len(t) <= 16 else t[:15] + "…"


def rec_title(d):
    no = d.get("label") or d.get("no")
    return " · ".join(x for x in (f"{d.get('purpose') or '검측'} {no if no is not None else ''}".strip(), str(d.get("name") or "")) if x)


def sk_title(d):
    return " ".join(x for x in ("스케치", _SK_KO.get(d.get("kind"), ""), str(d.get("name") or d.get("text") or "")) if x)


def changes(a, b, fields=None):
    """기록 a → b 에서 바뀐 칸 → '폭 400 → 450 · 사진 1 → 3장'"""
    out = []
    for k, ko in _REC_KO:
        if str(a.get(k) or "") != str(b.get(k) or ""):
            out.append(f"{ko} {_v(a.get(k))} → {_v(b.get(k))}")
    fa, fb = a.get("fields") or {}, b.get("fields") or {}
    for k in dict.fromkeys(list(fa) + list(fb)):
        if (fa.get(k) or "") == (fb.get(k) or ""):
            continue
        if k == "eq":
            out.append("장비조사 값")
        elif isinstance(fa.get(k), (dict, list)) or isinstance(fb.get(k), (dict, list)):
            out.append((fields or {}).get(k, "입력값"))
        else:
            out.append(f"{(fields or {}).get(k, '입력값')} {_v(fa.get(k))} → {_v(fb.get(k))}")
    if (a.get("rebar") or {}) != (b.get("rebar") or {}):
        out.append("배근")
    pa, pb = len(a.get("photos") or []), len(b.get("photos") or [])
    if pa != pb:
        out.append(f"사진 {pa} → {pb}장")
    if (a.get("notes") or []) != (b.get("notes") or []):
        out.append("추가사항")
    if any(str(a.get(k) or "") != str(b.get(k) or "") for k in ("x", "y", "t0", "t1")) or (a.get("pts") or []) != (b.get("pts") or []):
        out.append("위치")
    return " · ".join(dict.fromkeys(out)) or "내용"


def _fields(cfg):
    return {f[0]: f[1] for p in SV.purposes(cfg).values() for f in p.get("fields") or ()}


def lines(df, inc, loc, cfg):
    """diff 결과 → [{"who", "op", "both", "t": 제목, "sheet", "d": 바뀐 칸}]"""
    out, ko = [], _fields(cfg)
    for who, op, uid, both in df:
        i, m = inc.get(uid), loc.get(uid)
        x = (i if op != "del" and who == "them" else m) or i or m
        if not x["d"] or (x["del"] and not (x["d"].get("purpose") or x["d"].get("kind"))):
            x = (m if x is i else i) or x
        d = ""
        if op == "mod" and x["k"] == "rec" and i and m and not i["del"] and not m["del"]:
            d = changes(m["d"], i["d"], ko) if who == "them" else changes(i["d"], m["d"], ko)
        out.append({"who": who, "op": op, "both": both, "t": rec_title(x["d"]) if x["k"] == "rec" else sk_title(x["d"]), "sheet": x["sheet"], "d": d, "uid": uid})
    return out


def info_lines(inc, loc, ko):
    """과업 · 건물 정보에서 다른 칸 → ['마감일 2026-12-01 → 2026-12-31'] (앞 = 이 PC, 뒤 = 받은 것)"""
    out = []
    for k, t in ko.items():
        a, b = loc.get(k), inc.get(k)
        if isinstance(a, list) or isinstance(b, list):
            a, b = ", ".join(map(str, a or [])), ", ".join(map(str, b or []))
        if k == "done":
            a, b = ("예" if a else ""), ("예" if b else "")
        if str(a or "") != str(b or ""):
            out.append(f"{t} {_v(a)} → {_v(b)}")
    return out


def count(ls):
    """→ {"them": {"add": n, "mod": n, "del": n}, "me": {…}}"""
    c = {w: {o: 0 for o in ("add", "mod", "del")} for w in ("them", "me")}
    for x in ls:
        c[x["who"]][x["op"]] += 1
    return c


def count_txt(c):
    return " · ".join(f"{t} {c[k]}" for k, t in (("add", "추가"), ("mod", "수정"), ("del", "삭제")) if c[k])


# ---------------------------------------------------------------------- 보내기
def safe(t):
    return re.sub(r'[\\/:*?"<>|\s]+', "_", str(t or "")).strip("_.")[:40] or "과업"


def file_name(names, dev="PC"):
    n = safe(names[0]) if names else "과업"
    return f"과업_{n}{f'_외{len(names) - 1}건' if len(names) > 1 else ''}_{dev}_{datetime.now():%m%d-%H%M}{EXT}"


def _known(c, bld, kind=None):
    return {r["uid"]: r["u"] for r in c.execute("SELECT uid, u, k FROM known WHERE bld=?", (bld,)) if kind in (None, r["k"])}


def _remember(c, bld, items):
    c.executemany("INSERT OR REPLACE INTO known VALUES (?,?,?,?)", [(bld, u, x["u"], x["k"]) for u, x in items.items() if x["u"] != sync.PC_STAMP])


def _bury(path, known):
    """PC 에서 지운 검측 기록(주고받은 적은 있는데 지금 없는 것) → 조사 파일에 '지움' 표시로 넣음"""
    con = sqlite3.connect(path)
    with con:
        have = {r[0] for r in con.execute("SELECT uid FROM surveys")}
        sid = con.execute("SELECT MIN(id) FROM sheets").fetchone()[0]
        for u, t in known.items():
            if u not in have and sid is not None:
                con.execute("INSERT INTO surveys VALUES (?,?,?,1,?)", (u, sid, t, json.dumps({"uid": u, "updated": t})))
    con.close()


def file_label(task, blds, total):
    """파일 이름에 쓸 과업 이름 — 건물을 골라 보내면 '과업_본관' · '과업_2동'"""
    return task if len(blds) == total else f"{task[:24]}_{blds[0] if len(blds) == 1 else f'{len(blds)}동'}"


def export(store, tids, path, cfg, user="", progress=None, log=lambda m: None, blds=None):
    """고른 과업(tids) → 과업 파일. blds = 보낼 프로젝트(건물) id 모음 (None = 과업의 건물 모두)
    돌려줌: {"tasks", "bld", "rec", "ph", "size"}"""
    tasks = [t for t in store.tasks() if t["id"] in set(tids)]
    if not tasks:
        raise Bad("보낼 과업이 없습니다")
    rep = {"tasks": len(tasks), "bld": 0, "rec": 0, "ph": 0}
    man = {"format": FORMAT, "ver": VERSION, "created": datetime.now().isoformat(timespec="seconds"),
           "from": {"kind": "pc", "id": my_id(), "dev": platform.node() or "PC", "who": user}, "tasks": []}
    tmp = tempfile.mkdtemp(prefix="strtask_")
    seen = []
    try:
        part = path + ".part"
        with zipfile.ZipFile(part, "w", zipfile.ZIP_STORED, allowZip64=False) as z:
            for t in tasks:
                mt = {"id": t["uid"], "data": TS.task_data(t), "buildings": []}
                every = store.projects(t["id"])
                ps = [p for p in every if blds is None or p["id"] in blds]
                if len(ps) < len(every):                     # 건물을 골라 보냄: 이 과업의 건물 수 (받는 쪽에 "몇 동 중 몇 동")
                    mt["total"] = len(every)
                rep["bld"] += len(ps)
                for p in ps:
                    if progress:
                        progress(f"{t['name']} › {p['name']}")
                    b = {"id": p["uid"], "data": TS.bld_data(p), "file": ""}
                    if db.project_sheets(p["cad_project"]):
                        f = os.path.join(tmp, p["uid"] + ".strsv")
                        r = sync.export_package(f, p["cad_project"], cfg, log=log, photo_side=PHOTO_SIDE)
                        with _con() as c:
                            _bury(f, _known(c, p["uid"], "rec"))
                        items, _sh = file_items(f)
                        seen.append((p["uid"], items))
                        b["file"] = f"b/{p['uid']}.strsv"
                        b["sum"] = {"rec": r["records"], "ph": r["photos"], "sh": r["sheets"]}
                        rep["rec"] += r["records"]
                        rep["ph"] += r["photos"]
                        z.write(f, b["file"])
                        os.remove(f)
                    mt["buildings"].append(b)
                man["tasks"].append(mt)
            z.writestr("manifest.json", json.dumps(man, ensure_ascii=False))
        os.replace(part, path)
    except zipfile.LargeZipFile as e:
        raise Bad("한 번에 보내기에 너무 큽니다. 과업을 나눠서 보내세요.") from e
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if os.path.exists(path + ".part"):
            os.remove(path + ".part")
    with _con() as c:
        for bld, items in seen:
            _remember(c, bld, items)
    rep["size"] = os.path.getsize(path)
    return rep


# ---------------------------------------------------------------------- 받기 ① 읽고 비교
def read(path):
    """→ manifest. 과업 파일이 아니면 Bad"""
    try:
        with zipfile.ZipFile(path) as z:
            man = json.loads(z.read("manifest.json").decode("utf-8"))
    except (zipfile.BadZipFile, KeyError, ValueError, OSError) as e:
        raise Bad("StrCAD 과업 파일(.strtask)이 아니거나 덜 받은 파일입니다.") from e
    if not isinstance(man, dict) or man.get("format") != FORMAT or not isinstance(man.get("tasks"), list):
        raise Bad("StrCAD 과업 파일(.strtask)이 아닙니다.")
    if int(man.get("ver") or 1) > VERSION:
        raise Bad("더 새 버전의 StrCAD 에서 보낸 파일입니다. 이 PC 의 StrCAD 를 업데이트하세요.")
    for t in man["tasks"]:
        if not isinstance(t.get("id"), str) or not isinstance(t.get("data"), dict) or not isinstance(t.get("buildings"), list):
            raise Bad("과업 파일의 내용이 잘못되었습니다.")
        for b in t["buildings"]:
            if not isinstance(b.get("id"), str) or not isinstance(b.get("data"), dict):
                raise Bad("과업 파일의 내용이 잘못되었습니다.")
    return man


def _extract(z, name, folder, k):
    f = os.path.join(folder, f"{k}.strsv")                  # 파일 안의 이름은 쓰지 않음 (엉뚱한 폴더에 풀리지 않게)
    with z.open(name) as a, open(f, "wb") as b:
        shutil.copyfileobj(a, b)
    return f


def plan(store, path, cfg, folder, progress=None):
    """과업 파일을 풀어(folder) 내 과업과 비교.
    → {"man", "file", "own", "tasks": [{"id", "name", "local": 내 과업 | None, "blocked": 못 받는 까닭, "info": [..], "sum", "blds": [
         {"id", "name", "local": 내 프로젝트 | None, "f": 조사 파일 | "", "lines": [...], "info", "only": [이 PC 에만 있는 도면], "new_sheets"}], "extra": [이 PC 에만 있는 건물]}]}"""
    man = read(path)
    out = {"man": man, "file": os.path.basename(path), "own": (man.get("from") or {}).get("id") == my_id(), "tasks": []}
    mine, every = store.tasks(hidden=True), store.projects(hidden=True)      # 안 보이는 과업도 같은 번호로 찾아야 두 개가 되지 않음
    n = 0
    with zipfile.ZipFile(path) as z:
        for t in man["tasks"]:
            nm = str(t["data"].get("name") or "(이름 없음)")
            if progress:
                progress(nm)
            lt = next((x for x in mine if x["uid"] == t["id"]), None) or next((x for x in mine if TS._key(x["name"]) == TS._key(nm)), None)
            pt = {"id": t["id"], "name": nm, "data": t["data"], "local": lt, "blocked": "", "info": info_lines(t["data"], TS.task_data(lt), TASK_KO) if lt else [], "blds": [], "extra": []}
            if lt is None:
                with store._con() as c:
                    r = c.execute("SELECT deleted FROM tasks WHERE uid=?", (t["id"],)).fetchone()
                if r and not r["deleted"]:
                    pt["blocked"] = "예전 회사에서 쓰던 과업이라 지금 회사 목록으로 받을 수 없습니다"
            left = store.projects(lt["id"]) if lt else []
            for b in t["buildings"]:
                bn = str(b["data"].get("name") or "(이름 없음)")
                lp = next((x for x in left if x["uid"] == b["id"]), None) or next((x for x in left if TS._key(x["name"]) == TS._key(bn)), None) \
                    or next((x for x in every if x["uid"] == b["id"]), None)                      # 이 PC 에서는 다른 과업에 있는 건물
                if lp in left:
                    left.remove(lp)
                pb = {"id": b["id"], "name": bn, "data": b["data"], "sum": b.get("sum") or {}, "local": lp, "f": "", "lines": [], "only": [], "new_sheets": [], "skip": set(),
                      "info": info_lines(b["data"], TS.bld_data(lp), BLD_KO) if lp else []}
                if b.get("file"):
                    try:
                        n += 1
                        pb["f"] = _extract(z, b["file"], folder, n)
                    except (KeyError, zipfile.BadZipFile) as e:
                        raise Bad(f"'{nm} › {bn}' 의 조사 파일이 깨졌습니다. 다시 받아 주세요.") from e
                    inc, sheets = file_items(pb["f"])
                    if lp and db.project_sheets(lp["cad_project"]):
                        loc, names = local_items(lp["cad_project"])
                        with _con() as c:
                            known = _known(c, lp["uid"])
                        hit = {}
                        for sid, aid, sn, suid, ext in sheets:
                            a = sync._local_sheet(aid, sn, lp["cad_project"], suid, ext)
                            if a is None:
                                pb["new_sheets"].append(sn)
                            else:
                                hit[a] = sid
                        pb["only"] = [s for a, s in names.items() if a not in hit]
                        loc = {u: x for u, x in loc.items() if x["aid"] in hit or u in inc}       # 이 PC 에만 있는 도면은 그대로 두므로 비교하지 않음
                        df = diff(inc, loc, known, "pc")
                        pb["lines"] = lines(df, inc, loc, cfg)
                        pb["skip"] = {u for w, o, u, _b in df if (w, o) == ("me", "del")}         # 합칠 때 다시 살리지 않을 것
                        pb["done"] = {u for u, x in inc.items() if u.startswith(("pcm-", "pcx-")) and known.get(u) == x["u"]}
                pt["blds"].append(pb)
            pt["extra"] = [x["name"] for x in left]
            pt["total"] = BS._int(t.get("total"))
            out["tasks"].append(pt)
    return out


def part_text(pt):
    """건물을 골라 보낸 파일이면 '건물 3동 중 1동만 받음: 본관' (아니면 '')"""
    nm = [b["name"] for b in pt["blds"]]
    return f"건물 {pt['total']}동 중 {len(nm)}동만 받음: {', '.join(nm[:5])}{' …' if len(nm) > 5 else ''}" if pt["total"] else ""


def task_lines(pt):
    return [x for b in pt["blds"] for x in b["lines"]]


def same(pt):
    """이미 있는 과업인데 달라진 것이 없음"""
    return bool(pt["local"]) and not pt["info"] and not task_lines(pt) and not any(b["info"] or b["new_sheets"] or not b["local"] or (
        b["f"] and not db.project_sheets(b["local"]["cad_project"])) for b in pt["blds"])


# ---------------------------------------------------------------------- 받기 ② 넣기
def tag_sheet(project, cfg, aid, name, cat, lv, existing=False):
    """받은 도면 → Works 도면 종류 · 층 표시 (프로젝트 창을 열지 않았을 때. 규칙은 bdoi_app._bd_pkg_sheet 와 같음)"""
    info = db.project_info(project)
    tags = info.setdefault("bdoi_sheets", {})
    cat, cur = ST.norm(cat), tags.get(str(aid)) or {}
    if existing:
        if cur.get("type") == cat and (not lv or cur.get("story") == lv or str(cur.get("story")).startswith(f"{lv} (")):
            return
        lv = lv or cur.get("story") or ""
    base = nm = lv or name
    st = info.get("stories", [])
    used = {v.get("story") for k, v in tags.items() if v.get("type") == cat and k != str(aid)}
    if cat == "구조평면도":
        used |= {r.get("name") for r in st if r.get("drawing") not in (None, aid)}
    k = 2
    while nm in used:
        nm, k = f"{base} ({k})", k + 1
    own = info.setdefault("bdoi_levels", {}).setdefault(cat, [])
    if nm not in own and not (cat == "구조평면도" and any(r.get("name") == nm for r in st)):
        own.append(nm)
    if cat not in ST.ordered(cfg.get("bdoi_types")) and cat != ST.UNSET:
        cfg.setdefault("bdoi_types", []).append(cat)
    tags[str(aid)] = {"type": cat, "story": nm}
    if cat == "구조평면도":
        for r in st:
            if r.get("name") == nm:
                r["drawing"], r["drawing_name"] = aid, name
    db.save_project_info(project, info)


TABLES = (("analyses", "project=:p"), ("members", "analysis_id IN (SELECT id FROM main.analyses WHERE project=:p)"),
          ("surveys", "analysis_id IN (SELECT id FROM main.analyses WHERE project=:p)"), ("project_info", "project=:p"))


def _backup(task, bld, project):
    """도면 DB 에서 이 프로젝트 줄을 통째로 복사해 둠 (사진 · 바탕 그림 파일은 지우지 않으므로 복사하지 않음)"""
    d = os.path.join(os.path.dirname(db.DB_PATH), "backup")
    os.makedirs(d, exist_ok=True)
    f = os.path.join(d, f"{safe(bld)}.db")
    if os.path.exists(f):
        os.remove(f)
    con = db.connect()
    con.execute("ATTACH ? AS bk", (f,))
    with con:
        for t, w in TABLES:
            con.execute(f"CREATE TABLE bk.{t} AS SELECT * FROM main.{t} WHERE {w}", {"p": project})
    con.close()
    with _con() as c:
        c.execute("INSERT OR REPLACE INTO tf_undo VALUES (?,?,?,?,?)", (task, bld, project, f, BS.now()))


def undo_info(task):
    """→ 되돌릴 수 있는 때 '2026-12-23 14:10:00' 또는 ''"""
    with _con() as c:
        rs = c.execute("SELECT file, at FROM tf_undo WHERE task=?", (task,)).fetchall()
    return max([r["at"] for r in rs if os.path.exists(r["file"])] or [""])


def undo(task):
    """마지막으로 받기 전 도면 · 기록으로 되돌림 → 되돌린 프로젝트 수"""
    n = 0
    with _con() as c:
        rs = c.execute("SELECT * FROM tf_undo WHERE task=?", (task,)).fetchall()
    for r in rs:
        if not os.path.exists(r["file"]):
            continue
        con = db.connect()
        con.execute("ATTACH ? AS bk", (r["file"],))
        with con:
            for t, w in reversed(TABLES):
                con.execute(f"DELETE FROM main.{t} WHERE {w}", {"p": r["project"]})
            for t, _w in TABLES:
                cols = ", ".join(x[1] for x in con.execute(f"PRAGMA bk.table_info({t})"))
                con.execute(f"INSERT INTO main.{t} ({cols}) SELECT {cols} FROM bk.{t}")
        con.close()
        os.remove(r["file"])
        n += 1
    with _con() as c:
        c.execute("DELETE FROM tf_undo WHERE task=?", (task,))
        if n:
            c.execute("INSERT INTO rx (task, at, kind, dev, who, file, act, txt) VALUES (?,?,'undo','','','','되돌림',?)", (task, BS.now(), "마지막으로 받기 전 도면 · 기록으로"))
    return n


def _merge_info(mine, inc, act, keys):
    """덮어쓰기 = 받은 값, 합치기 = 내 빈 칸만 받은 값으로"""
    out = dict(mine)
    for k in keys:
        if k in inc and (act == "over" or not mine.get(k)):
            out[k] = inc[k]
    return out


def _put_task(store, pt, act):
    """과업 줄 만들기 · 고치기 → (과업 id, 과업 uid)"""
    lt, d, at = pt["local"], pt["data"], BS.now()
    if lt:
        old = TS.task_data(lt)
        new = _merge_info(old, d, act, TASK_KO)
        if new != old:
            new.pop("pre", None)
            store.update_task(lt["id"], name=str(new.get("name") or lt["name"]), start=str(new.get("start") or ""), due=str(new.get("end") or ""),
                              state=new.get("state") if new.get("state") in BS.TASK_STATES else "", extra=json.dumps(new, ensure_ascii=False))
        return lt["id"], lt["uid"]
    d = {k: v for k, v in d.items() if k != "pre"}
    v = (pt["name"], str(d.get("start") or ""), str(d.get("end") or ""), d.get("state") if d.get("state") in BS.TASK_STATES else "", json.dumps(d, ensure_ascii=False), at)
    with store._con() as c:
        r = c.execute("SELECT id FROM tasks WHERE uid=?", (pt["id"],)).fetchone()          # 지웠던 과업을 다시 받음
        if r:
            c.execute("UPDATE tasks SET name=?, start=?, due=?, state=?, extra=?, updated=?, deleted=0, space='' WHERE id=?", (*v, r["id"]))
            return r["id"], pt["id"]
        cur = c.execute("INSERT INTO tasks (name, start, due, state, extra, updated, created, uid) VALUES (?,?,?,?,?,?,?,?)", (*v, at, pt["id"]))
        return cur.lastrowid, pt["id"]


def _put_bld(store, tid, tname, pb, act):
    """프로젝트(건물) 줄 → 프로젝트 dict"""
    lp, d, at = pb["local"], pb["data"], BS.now()
    names = lambda x: ", ".join(str(o) for o in x.get("owners") or [])          # noqa: E731
    if lp:
        if lp["task_id"] != tid:
            store.update_project(lp["id"], task_id=tid)
        old = TS.bld_data(lp)
        new = _merge_info(old, d, act, BLD_KO)
        if new != old:
            store.update_project(lp["id"], name=str(new.get("name") or lp["name"]), members=names(new), extra=json.dumps(new, ensure_ascii=False))
        return store.project(lp["id"])
    with store._con() as c:
        v = (tid, pb["name"], names(d), BS._int(d.get("sort")), json.dumps(d, ensure_ascii=False), at)
        r = c.execute("SELECT id FROM projects WHERE uid=?", (pb["id"],)).fetchone()
        if r:
            c.execute("UPDATE projects SET task_id=?, name=?, members=?, sort=?, extra=?, updated=?, deleted=0 WHERE id=?", (*v, r["id"]))
            pid = r["id"]
        else:
            pid = c.execute("INSERT INTO projects (task_id, name, members, sort, extra, updated, created, cad_project, uid) VALUES (?,?,?,?,?,?,?,?,?)",
                            (*v, at, BS.Store.cad_name(c, tname, pb["name"]), pb["id"])).lastrowid
    return store.project(pid)


def apply(store, pl, acts, cfg, opened=None, progress=None, log=lambda m: None):
    """acts = {과업 순번: "over" 덮어쓰기 | "merge" 합치기 | "skip" 받지 않기}  (새 과업은 skip 이 아니면 그대로 넣음)
    opened = {프로젝트 id: 불러오기(파일, **옵션) → report} — 창이 열려 있는 프로젝트는 그 창의 설정으로
    → [{"name", "act", "txt", "warn": [..]}]"""
    fr = pl["man"].get("from") or {}
    kind = "pc" if fr.get("kind") == "pc" else "app"
    out = []
    for k, pt in enumerate(pl["tasks"]):
        act = acts.get(k, "skip")
        if act == "skip" or pt["blocked"]:
            continue
        nothing = same(pt)
        tid, tuid = _put_task(store, pt, act)
        tname = pt["name"] if not pt["local"] else pt["local"]["name"]
        warn, nrec = [], 0
        with _con() as c:                             # 되돌리기는 마지막으로 받은 것만
            for r in c.execute("SELECT file FROM tf_undo WHERE task=?", (tuid,)).fetchall():
                if os.path.exists(r["file"]):
                    os.remove(r["file"])
            c.execute("DELETE FROM tf_undo WHERE task=?", (tuid,))
        for pb in pt["blds"]:
            if progress:
                progress(f"{pt['name']} › {pb['name']}")
            p = _put_bld(store, tid, tname, pb, act)
            if not pb["f"]:
                continue
            nrec += int(pb["sum"].get("rec") or 0)
            proj = p["cad_project"]
            has = bool(db.project_sheets(proj))
            if has:
                _backup(tuid, p["uid"], proj)
            over = act == "over" or not pb["local"]
            opt = {"over": over, "skip": pb.get("done", set()) | (set() if over else pb["skip"]), "trash": False, "originals_dir": None}
            if p["id"] in (opened or {}):
                rep = opened[p["id"]](pb["f"], **opt)
            else:
                rep = sync.import_package(pb["f"], cfg, log=log, project=proj, on_new_sheet=lambda *a, **kw: tag_sheet(proj, cfg, *a, **kw), **opt)
            warn += [f"{pb['name']}: {x}" for x in rep.get("failed") or []] + [f"{pb['name']}: 바탕 그림 없음 — {x}" for x in rep.get("no_image") or []]
            inc, _s = file_items(pb["f"])
            with _con() as c:
                _remember(c, p["uid"], inc)
            if kind == "app":                              # 로그인으로 맞추지 않아도 PC 메인에 '검측 n점' 이 보이게
                s = pb["sum"]
                with store._con() as c:
                    c.execute("INSERT OR REPLACE INTO acts VALUES (?,?,?)", ("f:" + p["uid"], p["uid"], json.dumps(
                        {"n": s.get("rec") or 0, "ph": s.get("ph") or 0, "who": s.get("who") or [], "last": s.get("last")}, ensure_ascii=False)))
            store.touch(p["id"])
        c0 = count(task_lines(pt))
        ko = "새 과업" if not pt["local"] else "바뀐 것 없음" if nothing else "덮어쓰기" if act == "over" else "합치기"
        txt = f"건물 {len(pt['blds'])}동 · 검측 {nrec}점" if not pt["local"] else "" if nothing else count_txt(c0["them"]) or "과업 정보 · 도면"
        with _con() as c:
            c.execute("INSERT INTO rx (task, at, kind, dev, who, file, act, txt) VALUES (?,?,?,?,?,?,?,?)",
                      (tuid, BS.now(), kind, str(fr.get("dev") or ""), str(fr.get("who") or ""), pl["file"], ko, " · ".join(x for x in (part_text(pt), txt) if x)))
        out.append({"name": tname, "act": ko, "txt": txt, "warn": warn})
    return out


# ---------------------------------------------------------------------- 받은 기록
def received(task=None):
    """task=None → {과업 uid: {"app" · "pc": 마지막으로 받은 줄}}   task=uid → [받은 줄 …] 최근 것부터"""
    with _con() as c:
        if task is None:
            out = {}
            for r in c.execute("SELECT * FROM rx WHERE kind IN ('app','pc') ORDER BY id"):
                out.setdefault(r["task"], {})[r["kind"]] = dict(r)
            return out
        return [dict(r) for r in c.execute("SELECT * FROM rx WHERE task=? ORDER BY id DESC", (task,))]


def download_dirs():
    d = os.path.join(os.path.expanduser("~"), "Downloads")
    return [x for x in (os.path.join(d, "Quick Share"), d) if os.path.isdir(x)]      # 퀵 쉐어(윈도우) 기본 저장 위치 = 다운로드 › Quick Share


def new_files(days=3):
    """다운로드 폴더에 새로 받은 과업 파일 (연 적 없는 것, 최근 것부터)"""
    with _con() as c:
        r = c.execute("SELECT v FROM tf_kv WHERE k='seen'").fetchone()
    seen = set(json.loads(r["v"])) if r else set()
    out = []
    for d in download_dirs():
        try:
            for e in os.scandir(d):
                if e.name.lower().endswith(EXT) and e.is_file():
                    st = e.stat()
                    if datetime.now().timestamp() - st.st_mtime < days * 86400 and f"{e.name}|{st.st_size}" not in seen:
                        out.append((st.st_mtime, e.path))
        except OSError:
            pass
    return [p for _t, p in sorted(out, reverse=True)]


def mark_seen(path):
    try:
        key = f"{os.path.basename(path)}|{os.path.getsize(path)}"
    except OSError:
        return
    with _con() as c:
        r = c.execute("SELECT v FROM tf_kv WHERE k='seen'").fetchone()
        s = json.loads(r["v"]) if r else []
        if key not in s:
            c.execute("INSERT OR REPLACE INTO tf_kv VALUES ('seen', ?)", (json.dumps((s + [key])[-200:], ensure_ascii=False),))
