"""과업 목록 공유 — BDOI Manager 메인 ↔ 어플 현장조사 메인 (같은 회사로 확인된 회원끼리, 그 밖에는 같은 계정의 기기끼리).

· 서버 함수 work_sync (server/supabase/03_work_share.sql) 하나로 '바꾼 것 올리기 + 바뀐 것 받기'
· 줄 종류: task 과업 · bld 프로젝트(건물) · prog PC 작업자별 진행률 · act 어플 조사 요약 (칸 이름은 mobile/js/taskshare.js 와 같음)
· 과업함(space): "c:…" = 회사, 계정 번호 = 나만. 어느 것을 쓸지는 서버가 정함 (회사가 바뀌면 _switch).
  tasks.space 에 올린 회사를 적어 두어, 회사를 옮기면 예전 회사 과업은 숨기고 새 회사로 올리지 않음
· 도면 · 사진 · 조사 기록(.strsv)은 보내지 않음
· 바뀐 줄 찾기: 지금 내용의 표시(h)와 마지막으로 맞춘 표시(share_items.h)가 다르면 바뀐 것. 둘 다 고쳤으면 나중에 고친 쪽
· 공유 전부터 PC 와 어플에 따로 있던, 이름이 같은 과업은 하나로 합침 (_adopt — 어플 번호를 따름)
화면 없음 — 창은 bdoi_main.py (뒤에서 도는 스레드로 부름).
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime

from cad_analysis.survey import bdoi_store as BS

CHUNK = 200
RANK = {"task": 0, "bld": 1, "act": 2, "prog": 3}


class NotReady(Exception):
    """로그인 전이거나 서버에 03_work_share.sql 을 아직 넣지 않음 (화면에 그대로 보여 주는 글)"""


def _h(parent, data):
    return hashlib.md5(json.dumps([parent, data], ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def _ms(txt):
    try:
        return int(datetime.fromisoformat(str(txt)).timestamp() * 1000)
    except (TypeError, ValueError):
        return 1


def _txt(ms):
    try:
        return datetime.fromtimestamp(int(ms) / 1000).strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError, OSError, OverflowError):
        return BS.now()


def _obj(txt):
    try:
        d = json.loads(txt or "{}")
    except ValueError:
        d = {}
    return d if isinstance(d, dict) else {}


def _s(v):
    return "" if v is None else str(v)


def _names(txt):
    return [x.strip() for x in (txt or "").split(",") if x.strip()]


def _key(name):
    return "".join(_s(name).split()).lower()


# ---------------------------------------------------------------------- PC 줄 → 보낼 내용
def task_data(t):
    d = dict(_obj(t["extra"]), name=t["name"], start=BS.norm_date(t["start"]) or _s(t["start"]), end=BS.norm_date(t["due"]) or _s(t["due"]),
             state=t["state"] or "", created=_s(t["created"]).replace(" ", "T"))
    d.setdefault("members", [])
    d.pop("pre", None)
    if t["pre"]:
        d["pre"] = 1
    return d


def bld_data(p):
    return dict(_obj(p["extra"]), name=p["name"], owners=_names(p["members"]), sort=p["sort"] or 0)


def prog_id(uid, worker, cat):
    return f"g:{uid}:" + hashlib.md5(f"{worker}|{cat}".encode("utf-8")).hexdigest()[:12]


def _rows(c, space):
    """이 과업함에 올릴 수 있는 줄 → {id: {id, kind, parent, data, at, deleted, h}}"""
    out = {}

    def put(id_, kind, parent, data, at, deleted=False):
        out[id_] = {"id": id_, "kind": kind, "parent": parent, "data": {} if deleted else data, "at": _ms(at), "deleted": deleted,
                    "h": "" if deleted else _h(parent, data)}
    tuid, puid = {}, {}
    for t in c.execute("SELECT * FROM tasks WHERE space IN ('', ?)", (space,)):
        tuid[t["id"]] = t["uid"]
        put(t["uid"], "task", "", task_data(t), t["updated"], bool(t["deleted"]))
    for p in c.execute("SELECT * FROM projects"):
        if p["task_id"] not in tuid:
            continue
        if not p["deleted"]:
            puid[p["id"]] = p["uid"]
        put(p["uid"], "bld", tuid[p["task_id"]], bld_data(p), p["updated"], bool(p["deleted"]))
    for r in c.execute("SELECT * FROM progress"):
        u = puid.get(r["project_id"])
        if u:
            put(prog_id(u, r["worker"], r["cat"]), "prog", u,
                {"worker": r["worker"], "cat": r["cat"], "status": r["status"], "pct": int(r["pct"] or 0), "updated": r["updated"]}, r["updated"])
    return out


def _synced(c, acct):
    return {r["id"]: (r["rev"], r["h"]) for r in c.execute("SELECT id, rev, h FROM share_items WHERE acct=?", (acct,))}


def _mark(c, acct, id_, rev, h):
    c.execute("INSERT OR REPLACE INTO share_items VALUES (?,?,?,?)", (acct, id_, rev, h))


def _dirty(c, acct):
    seen, out = _synced(c, acct), []
    for it in _rows(c, acct).values():
        s = seen.get(it["id"])
        if it["deleted"] and (s is None or s[1] == ""):       # 보낸 적 없거나 이미 지운 것으로 맞춘 것
            continue
        if s is None or s[1] != it["h"]:
            out.append(dict(it, base=s[0] if s else None))
    return out


# ---------------------------------------------------------------------- 받은 줄 → PC
def _adopt(c, it, blds, acct):
    """공유 전에 PC 에도 따로 만들어 둔 같은 이름의 과업이면 받은 번호로 바꿈 → True.

    PC 에만 있는 칸(준공일 · 진행률 · 도면)은 그대로 남고, 옛 번호는 서버에서 지움."""
    d, seen = it["data"], _synced(c, acct)
    if not d.get("pre"):
        return None
    k = _key(d.get("name"))
    for t in c.execute("SELECT * FROM tasks WHERE deleted=0 AND pre=1 AND uid LIKE 't%' AND space IN ('', ?)", (acct,)).fetchall():
        if _key(t["name"]) != k or (t["uid"] in seen and not it["id"].startswith("p")):
            continue
        old = [t["uid"]]
        c.execute("UPDATE tasks SET uid=? WHERE id=?", (it["id"], t["id"]))
        mine = c.execute("SELECT * FROM projects WHERE task_id=? AND deleted=0", (t["id"],)).fetchall()
        for b in blds:
            if b["parent"] != it["id"] or c.execute("SELECT 1 FROM projects WHERE uid=?", (b["id"],)).fetchone():
                continue
            p = next((x for x in mine if x["uid"].startswith("c") and _key(x["name"]) == _key(b["data"].get("name"))), None)
            if p:
                mine.remove(p)
                old.append(p["uid"])
                c.execute("UPDATE projects SET uid=? WHERE id=?", (b["id"], p["id"]))
        # 옛 번호는 지운 줄로 남겨 서버에서도 지워지게 (화면에는 안 보임)
        dead = c.execute("INSERT INTO tasks (name, updated, uid, space, deleted) VALUES (?,?,?,?,1)", (t["name"], BS.now(), old[0], t["space"])).lastrowid
        for u in old[1:]:
            c.execute("INSERT INTO projects (task_id, name, updated, uid, deleted) VALUES (?,?,?,?,1)", (dead, "", BS.now(), u))
        return t
    return None


def _apply(c, acct, items):
    items = [it for it in items if it.get("kind") in RANK and isinstance(it.get("data"), dict)]
    blds = [it for it in items if it["kind"] == "bld" and not it["deleted"]]
    order = sorted((it for it in items if not it["deleted"]), key=lambda it: RANK[it["kind"]]) \
        + sorted((it for it in items if it["deleted"]), key=lambda it: -RANK[it["kind"]])
    n, before, seen = 0, _rows(c, acct), _synced(c, acct)
    done = {}                                               # 반영한 줄 {id: (rev, 지움, PC 값으로 채움)}
    taken = {}                                              # 이름으로 합친 과업: 빈 칸은 PC 값으로 채움
    for it in order:
        kind, d, id_ = it["kind"], it["data"], it["id"]
        if kind == "act":
            if it["deleted"]:
                c.execute("DELETE FROM acts WHERE id=?", (id_,))
            else:
                c.execute("INSERT OR REPLACE INTO acts VALUES (?,?,?)", (id_, it["parent"], json.dumps(d, ensure_ascii=False)))
            n += 1
            continue
        if kind == "task" and not it["deleted"] and not c.execute("SELECT 1 FROM tasks WHERE uid=?", (id_,)).fetchone():
            t = _adopt(c, it, blds, acct)
            if t:
                taken[id_] = t
        mine, s, filled = before.get(id_), seen.get(id_), False
        if mine and (s is None or s[1] != mine["h"]) and mine["at"] > it["at"]:       # 내가 더 나중에 고침 → 다음에 보냄
            _mark(c, acct, id_, it["rev"], s[1] if s and s[1] else "x")
            continue
        at = _txt(it["at"])
        if kind == "task":
            row = c.execute("SELECT * FROM tasks WHERE uid=?", (id_,)).fetchone()
            if it["deleted"]:
                if row:
                    c.execute("UPDATE tasks SET deleted=1, updated=? WHERE id=?", (at, row["id"]))
            else:
                keep = taken.get(id_)
                v = (_s(d.get("name")) or "(이름 없음)", _s(d.get("start")) or (keep["start"] if keep else ""),
                     _s(d.get("end")) or (keep["due"] if keep else ""), d.get("state") if d.get("state") in BS.TASK_STATES else "",
                     json.dumps(d, ensure_ascii=False), 1 if d.get("pre") else 0, at)
                filled = (v[1], v[2]) != (_s(d.get("start")), _s(d.get("end")))
                if row:
                    c.execute("UPDATE tasks SET name=?, start=?, due=?, state=?, extra=?, pre=?, updated=?, deleted=0 WHERE id=?", (*v, row["id"]))
                else:
                    c.execute("INSERT INTO tasks (name, start, due, state, extra, pre, updated, created, uid) VALUES (?,?,?,?,?,?,?,?,?)",
                              (*v, _s(d.get("created")).replace("T", " ") or at, id_))
        elif kind == "bld":
            row = c.execute("SELECT * FROM projects WHERE uid=?", (id_,)).fetchone()
            t = c.execute("SELECT * FROM tasks WHERE uid=?", (it["parent"],)).fetchone()
            if it["deleted"]:
                if row:
                    c.execute("UPDATE projects SET deleted=1, updated=? WHERE id=?", (at, row["id"]))
            elif t:
                ow = d.get("owners") if isinstance(d.get("owners"), list) else []
                v = (t["id"], _s(d.get("name")) or "(이름 없음)", ", ".join(_s(x) for x in ow), BS._int(d.get("sort")), json.dumps(d, ensure_ascii=False), at)
                if row and mine is None and not ow and row["members"]:       # 이름으로 합친 프로젝트: 어플에 담당이 없으면 PC 작업인원
                    v, filled = (*v[:2], row["members"], *v[3:]), True
                if row:
                    c.execute("UPDATE projects SET task_id=?, name=?, members=?, sort=?, extra=?, updated=?, deleted=0 WHERE id=?", (*v, row["id"]))
                else:
                    c.execute("INSERT INTO projects (task_id, name, members, sort, extra, updated, created, cad_project, uid) VALUES (?,?,?,?,?,?,?,?,?)",
                              (*v, at, BS.Store.cad_name(c, t["name"], v[1]), id_))
        elif kind == "prog" and not it["deleted"]:
            p = c.execute("SELECT id FROM projects WHERE uid=? AND deleted=0", (it["parent"],)).fetchone()
            if p and d.get("worker") and d.get("cat") in BS.CATS:
                c.execute("INSERT OR REPLACE INTO progress VALUES (?,?,?,?,?,?)",
                          (p["id"], _s(d["worker"]), d["cat"], d.get("status") if d.get("status") in BS.STATES else "작업전",
                           BS._int(d.get("pct")), _s(d.get("updated")) or at))
        done[id_] = (it["rev"], it["deleted"], filled)
        n += 1
    after = _rows(c, acct)
    for id_, (rv, dead, filled) in done.items():
        # 합치면서 PC 값으로 채운 칸이 있으면 '바뀐 것'(x) 으로 남겨 어플에도 보냄
        _mark(c, acct, id_, rv, "" if dead or id_ not in after else "x" if filled else after[id_]["h"])
    return n


# ---------------------------------------------------------------------- 맞추기
class _Moved(Exception):
    """회사(과업함)가 바뀜"""


def _switch(store, user, space):
    """계정의 과업함을 바꿈. 예전 회사 과업은 PC 에 남지만 이 계정에는 안 보임 (그 회사로 돌아오면 다시 보임)"""
    with store._con() as c:
        c.execute("BEGIN IMMEDIATE")
        r = c.execute("SELECT space FROM share_acct WHERE acct=?", (user,)).fetchone()
        if r and r["space"].startswith("c:"):
            c.execute("INSERT OR REPLACE INTO share_left VALUES (?,?)", (user, r["space"]))
        c.execute("DELETE FROM share_left WHERE acct=? AND space=?", (user, space))
        c.execute("INSERT OR REPLACE INTO share_acct VALUES (?,?,'',0)", (user, space))


def sync(store, acct, rpc):
    """과업 목록을 서버와 맞춤 → 받아서 바뀐 줄 수.  rpc(since, items, 과업함) → 서버 결과"""
    for k in range(3):
        try:
            return max(_sync(store, acct, rpc), 1 if k else 0)       # 회사가 바뀌었으면 받은 것이 없어도 화면을 다시 그리게
        except _Moved as e:
            _switch(store, acct, e.args[0])
    raise NotReady("소속이 바뀌는 중입니다")


def _sync(store, user, rpc):
    with store._con() as c:
        r = c.execute("SELECT space FROM share_acct WHERE acct=?", (user,)).fetchone()
    acct = r["space"] if r else user                         # 아래의 acct = 과업함
    said = {}

    def rev():
        with store._con() as c:
            r = c.execute("SELECT rev FROM share_state WHERE acct=?", (acct,)).fetchone()
            return None if r is None else r["rev"]

    def go(send):
        got, since, more, batch, ok = [], rev() or 0, True, send, {}
        while more:                                         # 다 받은 뒤 한 번에 반영 (프로젝트가 과업보다 먼저 올 수 있음)
            r = rpc(since, [{k: v for k, v in x.items() if k != "h"} for x in batch], acct)
            if not isinstance(r, dict) or not isinstance(r.get("items"), list):
                raise NotReady("서버의 응답을 읽을 수 없습니다")
            said.update(org=r.get("org") or "", wait=1 if r.get("wait") else 0)
            if (r.get("space") or user) != acct:             # 서버가 v2.101 의 03_work_share.sql 이면 space 가 없음 = 나만
                raise _Moved(r.get("space") or user)
            ok.update(r.get("ok") or {})
            got += r["items"]
            since, more, batch = r["rev"], bool(r.get("more")), []
        with store._con() as c:
            c.execute("BEGIN IMMEDIATE")
            for x in send:
                if x["id"] in ok:
                    _mark(c, acct, x["id"], ok[x["id"]], x["h"])
            n = _apply(c, acct, got)
            if acct.startswith("c:"):                        # 이 회사에 올린 과업으로 표시
                c.execute("UPDATE tasks SET space=? WHERE space<>? AND uid IN (SELECT id FROM share_items WHERE acct=?)", (acct, acct, acct))
            c.execute("INSERT OR REPLACE INTO share_state VALUES (?,?,?)", (acct, since, BS.now()))
            c.execute("INSERT OR REPLACE INTO share_acct VALUES (?,?,?,?)", (user, acct, said["org"], said["wait"]))
        return n
    n = go([]) if rev() is None else 0                       # 처음: 받기부터 (이름이 같은 과업을 두 번 만들지 않게)
    for k in range(2):                                      # 받은 것과 합치면서 새로 보낼 것이 생기면 바로 한 번 더
        with store._con() as c:
            out = _dirty(c, acct)
        if k and not out:
            break
        for i in range(0, max(1, len(out)), CHUNK):
            n += go(out[i:i + CHUNK])
    return n


def see(store, acct, rpc):
    """직급 · 팀에 맞게 볼 과업을 받아 둠 → 바뀌었으면 True.  rpc(표시) → 서버 work_see 의 결과 (없는 서버면 None = 모두)

    과업은 회사 것이 모두 이 PC 에 있고, 목록에서만 거름 (bdoi_store.Store._see)"""
    space = store.company()["space"]
    with store._con() as c:
        old = c.execute("SELECT space, tag FROM share_see WHERE acct=?", (acct,)).fetchone()
    r = rpc(old["tag"] if old and old["space"] == space else None)
    if r and r.get("same"):
        return False
    with store._con() as c:
        if r is None or r.get("all") or not isinstance(r.get("ids"), list):
            return c.execute("DELETE FROM share_see WHERE acct=?", (acct,)).rowcount > 0
        c.execute("INSERT OR REPLACE INTO share_see VALUES (?,?,?,?)", (acct, space, _s(r.get("tag")), json.dumps(r["ids"])))
    return True


def account():
    """런처에서 로그인한 계정 번호 (없으면 '')"""
    try:
        import accounts
        return accounts.uid()
    except ImportError:
        return ""


def sync_account(store):
    """런처에서 로그인한 계정으로 맞춤. 못 하면 NotReady(까닭)"""
    try:
        import accounts
    except ImportError:
        raise NotReady("StrCAD 런처에서 로그인하면 어플과 과업이 맞춰집니다") from None
    acct = accounts.uid()
    if not acct:
        raise NotReady("로그인하면 어플과 과업이 맞춰집니다")

    store.acct = acct

    def rpc(since, items, space):
        if accounts.uid() != acct:                           # 맞추는 사이에 다른 계정으로 로그인
            raise NotReady("로그인이 바뀌었습니다")
        a = {"p_since": since, "p_items": items}
        try:
            return accounts.rpc("work_sync", dict(a, p_space=space))
        except accounts.AccountError as e:
            if getattr(e, "status", None) != 404:
                raise
            return accounts.rpc("work_sync", a)              # 서버가 아직 v2.101 의 03_work_share.sql
    try:
        n = sync(store, acct, rpc)

        def ask(tag):
            try:
                return accounts.rpc("work_see", {"p_tag": tag})
            except accounts.AccountError as e:
                if getattr(e, "status", None) != 404:
                    raise
                return None                                  # 서버가 아직 직급 전의 04_team.sql
        return n + (1 if see(store, acct, ask) else 0)
    except accounts.AccountError as e:
        if getattr(e, "status", None) == 404:
            raise NotReady("계정 서버에 과업 공유가 아직 준비되지 않았습니다") from None
        raise NotReady(str(e).splitlines()[0]) from None
