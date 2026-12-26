"""과업 파일(.strtask) — 보내기 · 받기 · 비교 · 덮어쓰기 · 합치기 · 되돌리기 (PC 쪽)"""
import copy
import json
import os
import sqlite3
import zipfile

import pytest

from cad_analysis.common import db, settings
from cad_analysis.link import sync
from cad_analysis.survey import bdoi_store as BS
from cad_analysis.survey import task_file as TF
import strsv_util as U

T0, T1, T2 = "2026-12-01T00:00:00.000Z", "2026-12-02T00:00:00.000Z", "2026-12-03T00:00:00.000Z"


@pytest.fixture()
def pc(home):
    """과업 하나 · 건물 하나 · 도면 하나(검측 r1 r2 r3)"""
    st = BS.Store(str(home / "bdoi"))
    tid = st.add_task("안전점검", "2026-12-31", "2026-12-01")
    st.add_project(tid, "본관", "홍길동")
    p = st.projects(tid)[0]
    f = U.make(home / "a.strsv", [dict(name="1F", suid="sh_a", image=U.png(), cat="구조평면도", lv="1F")],
               recs=[(1, U.rec("r1", 1, 1000, 1000, T0)), (1, U.rec("r2", 2, 2000, 1000, T0)), (1, U.rec("r3", 3, 3000, 1000, T0))])
    sync.import_package(f, {}, project=p["cad_project"], log=lambda *a: None, on_new_sheet=lambda *a, **k: TF.tag_sheet(p["cad_project"], {}, *a, **k))
    return st


def send(st, home, name="out.strtask"):
    f = str(home / name)
    TF.export(st, [t["id"] for t in st.tasks()], f, settings.load(), user="진")
    return f


def edit_app(path, home, fn, kind="app", name="back.strtask"):
    """받은 과업 파일을 어플에서 고친 것처럼: fn(sqlite 연결) → 다시 묶음"""
    out = str(home / name)
    with zipfile.ZipFile(path) as a, zipfile.ZipFile(out, "w") as b:
        man = json.loads(a.read("manifest.json"))
        man["from"] = {"kind": kind, "id": "app1", "dev": "갤럭시", "who": "진"}
        for n in a.namelist():
            if n.startswith("b/"):
                t = str(home / "tmp.strsv")
                with open(t, "wb") as fh:
                    fh.write(a.read(n))
                con = sqlite3.connect(t)
                with con:
                    fn(con)
                con.close()
                b.write(t, n)
        b.writestr("manifest.json", json.dumps(man, ensure_ascii=False))
    return out


def set_rec(con, uid, at, **kw):
    r = json.loads(con.execute("SELECT rec FROM surveys WHERE uid=?", (uid,)).fetchone()[0])
    r.update(kw, updated=at)
    con.execute("UPDATE surveys SET rec=?, updated=? WHERE uid=?", (json.dumps(r, ensure_ascii=False), at, uid))


def set_pc(st, uid, at=None, **kw):
    """PC 에서 고침 (at=None: 지움)"""
    aid = db.project_sheets(st.projects()[0]["cad_project"])[0][0]
    name, res, cs = db.load(aid)
    m = db.meta(aid)
    r = next(x for x in res.surveys if x["uid"] == uid)
    if at is None:
        res.surveys.remove(r)
    else:
        r.update(kw, updated=at)
    db.save(res, cs, name, aid, project=m[1], seq=m[2])


def recs(st, k=0):
    aid = db.project_sheets(st.projects()[k]["cad_project"])[0][0]
    return {r["uid"]: r for r in db.load(aid)[1].surveys}


def receive(st, home, f, act, k=[0]):
    k[0] += 1
    d = home / f"x{k[0]}"
    d.mkdir()
    pl = TF.plan(st, f, settings.load(), str(d))
    return pl, TF.apply(st, pl, {i: act for i in range(len(pl["tasks"]))}, settings.load())


def ops(pl):
    return sorted((x["who"], x["op"], x["uid"]) for x in TF.task_lines(pl["tasks"][0]))


def test_send_to_new_pc_keeps_everything(pc, home, monkeypatch, tmp_path):
    f = send(pc, home)
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "pc2" / "c.db"))
    other = BS.Store(str(home / "bdoi2"))
    pl, res = receive(other, home, f, "over")
    assert res[0]["act"] == "새 과업" and not pl["own"]
    t, p = other.tasks()[0], other.projects()[0]
    assert (t["name"], t["due"], t["start"], t["uid"]) == ("안전점검", "2026-12-31", "2026-12-01", pc.tasks()[0]["uid"])
    assert p["uid"] == pc.projects()[0]["uid"] and p["members"] == "홍길동"
    assert set(recs(other)) == {"r1", "r2", "r3"}
    aid = db.project_sheets(p["cad_project"])[0][0]
    assert os.path.exists(db.load(aid)[1].bg_image)
    assert db.project_info(p["cad_project"])["bdoi_sheets"][str(aid)] == {"type": "구조평면도", "story": "1F"}
    rx = TF.received()[t["uid"]]["pc"]
    assert rx["kind"] == "pc" and rx["who"] == "진" and rx["at"]
    pl2, _r = receive(other, home, f, "skip")
    assert TF.same(pl2["tasks"][0])


def app_edit(con):
    set_rec(con, "r1", T2, name="G9")                                   # 수정
    con.execute("UPDATE surveys SET deleted=1, updated=? WHERE uid='r2'", (T2,))       # 삭제
    r = U.rec("r9", 9, 500, 500, T2)                                    # 추가
    con.execute("INSERT INTO surveys VALUES ('r9',(SELECT MIN(id) FROM sheets),?,0,?)", (T2, json.dumps(r)))


def test_diff_tells_add_mod_del_on_both_sides(pc, home):
    back = edit_app(send(pc, home), home, app_edit)
    set_pc(pc, "r3", T1, size_b=500)
    pl, _ = receive(pc, home, back, "skip")
    assert ops(pl) == [("me", "mod", "r3"), ("them", "add", "r9"), ("them", "del", "r2"), ("them", "mod", "r1")]
    d = {x["uid"]: x for x in TF.task_lines(pl["tasks"][0])}
    assert d["r1"]["d"] == "부재 G1 → G9" and "폭" in d["r3"]["d"] and d["r2"]["t"].startswith("부재검측 2")
    assert set(recs(pc)) == {"r1", "r2", "r3"} and TF.received() == {}          # 받지 않기 = 그대로


def test_merge_keeps_both(pc, home):
    back = edit_app(send(pc, home), home, app_edit)
    set_pc(pc, "r3", T1, size_b=500)
    receive(pc, home, back, "merge")
    r = recs(pc)
    assert set(r) == {"r1", "r3", "r9"} and r["r1"]["name"] == "G9" and r["r3"]["size_b"] == 500
    assert TF.received()[pc.tasks()[0]["uid"]]["app"]["act"] == "합치기"


def test_overwrite_and_undo(pc, home):
    back = edit_app(send(pc, home), home, app_edit)
    set_pc(pc, "r3", T1, size_b=500)
    before = recs(pc)
    receive(pc, home, back, "over")
    r = recs(pc)
    assert set(r) == {"r1", "r3", "r9"} and r["r3"].get("size_b") != 500
    t = pc.tasks()[0]["uid"]
    assert TF.undo_info(t) and TF.undo(t) == 1
    assert recs(pc) == before and not TF.undo_info(t)
    assert TF.received(t)[0]["kind"] == "undo"


def test_deleted_on_pc(pc, home):
    """주고받은 뒤 PC 에서 지운 것 → '이 PC 에서 삭제'. 합치기 = 지운 채로, 덮어쓰기 = 다시 생김. 다음에 보낼 때는 지움 표시가 들어감"""
    f = send(pc, home)
    set_pc(pc, "r2")
    back = edit_app(f, home, lambda con: None)
    pl, _ = receive(pc, home, back, "merge")
    assert ops(pl) == [("me", "del", "r2")] and "r2" not in recs(pc)
    items, _s = TF.file_items(zip_one(send(pc, home), home))
    assert items["r2"]["del"] and items["r2"]["u"] == T0
    receive(pc, home, back, "over")
    assert "r2" in recs(pc)


def zip_one(path, home):
    with zipfile.ZipFile(path) as z:
        n = next(x for x in z.namelist() if x.startswith("b/"))
        f = home / "one.strsv"
        f.write_bytes(z.read(n))
    return str(f)


def test_photo_stays_one_photo(pc, home):
    """어플 사진이 PC 를 거쳐 다시 가도 같은 고유값 — 두 장이 되지 않음"""
    def add(con):
        con.execute("INSERT INTO photos VALUES ('ph_0123456789abcdef','r1','a.jpg','image/jpeg',?,?)", (U.png(2000, 1500), T2))
        set_rec(con, "r1", T2, photos=["ph_0123456789abcdef"])
    receive(pc, home, edit_app(send(pc, home), home, add), "merge")
    assert len(recs(pc)["r1"]["photos"]) == 1
    f = zip_one(send(pc, home), home)
    items, _s = TF.file_items(f)
    assert items["r1"]["d"]["photos"] == ["ph_0123456789abcdef"]
    con = sqlite3.connect(f)
    from PIL import Image
    import io
    assert max(Image.open(io.BytesIO(con.execute("SELECT data FROM photos").fetchone()[0])).size) == TF.PHOTO_SIDE
    con.close()


def test_matched_by_name_keeps_my_id(pc, home):
    f = send(pc, home)
    with zipfile.ZipFile(f) as z:
        man = json.loads(z.read("manifest.json"))
        sv = z.read(man["tasks"][0]["buildings"][0]["file"])
    man["tasks"][0]["id"], man["tasks"][0]["buildings"][0]["id"] = "pOTHER", "bOTHER"
    man["tasks"][0]["data"]["client"] = "서울시"
    g = str(home / "n.strtask")
    with zipfile.ZipFile(g, "w") as z:
        z.writestr(man["tasks"][0]["buildings"][0]["file"], sv)
        z.writestr("manifest.json", json.dumps(man))
    uid = pc.tasks()[0]["uid"]
    receive(pc, home, g, "merge")
    assert [t["uid"] for t in pc.tasks()] == [uid] and len(pc.projects()) == 1
    assert json.loads(pc.tasks()[0]["extra"])["client"] == "서울시"


def test_other_company_task_is_refused(pc, home):
    f = send(pc, home)
    with pc._con() as c:
        c.execute("UPDATE tasks SET space='c:old'")
        c.execute("INSERT INTO share_left VALUES ('', 'c:old')")
    pl, res = receive(pc, home, f, "over")
    assert pl["tasks"][0]["blocked"] and res == [] and pc.tasks() == []


def test_bad_files(pc, home):
    p = home / "x.strtask"
    p.write_bytes(b"hello")
    with pytest.raises(TF.Bad):
        TF.read(str(p))
    f = send(pc, home)
    (home / "cut.strtask").write_bytes(open(f, "rb").read()[:-3000])
    with pytest.raises(TF.Bad):
        TF.read(str(home / "cut.strtask"))
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("manifest.json", json.dumps({"format": TF.FORMAT, "ver": 99, "tasks": []}))
    with pytest.raises(TF.Bad, match="업데이트"):
        TF.read(str(p))


# ---------------------------------------------------------------------- 비교 규칙 — 어플(taskfile.js)도 같은 표로 시험 (tests/task_diff_cases.json)
CASES = json.load(open(os.path.join(os.path.dirname(__file__), "task_diff_cases.json"), encoding="utf-8"))


@pytest.mark.parametrize("c", CASES, ids=[c["name"] for c in CASES])
def test_diff_rules(c):
    def side(d):
        return {u: {"u": x["u"], "del": x.get("del", False), "k": x.get("k", "rec"), "link": x.get("link", False), "d": x.get("d", {}), "sheet": ""} for u, x in copy.deepcopy(d).items()}
    assert [list(x) for x in TF.diff(side(c["inc"]), side(c["loc"]), c.get("known", {}), c["side"])] == c["want"]


def two(st, home):
    """건물 하나 더 (별관, 검측 q1)"""
    tid = st.tasks()[0]["id"]
    st.add_project(tid, "별관", "")
    p = st.projects(tid)[1]
    f = U.make(home / "b.strsv", [dict(name="1F", suid="sh_b", image=U.png())], recs=[(1, U.rec("q1", 1, 1000, 1000, T0))])
    sync.import_package(f, {}, project=p["cad_project"], log=lambda *a: None)
    return p


def test_send_one_building(pc, home):
    """건물 하나만 보내기 → 그 건물만 바뀌고, 안 보낸 건물은 덮어쓰기여도 그대로"""
    p2 = two(pc, home)
    p1 = pc.projects()[0]
    f = str(home / "one.strtask")
    r = TF.export(pc, [pc.tasks()[0]["id"]], f, settings.load(), blds={p1["id"]})
    man = TF.read(f)
    assert r["bld"] == 1 and man["tasks"][0]["total"] == 2 and [b["id"] for b in man["tasks"][0]["buildings"]] == [p1["uid"]]
    back = edit_app(f, home, app_edit)
    pl, _ = receive(pc, home, back, "over")
    pt = pl["tasks"][0]
    assert pt["extra"] == ["별관"] and TF.part_text(pt) == "건물 2동 중 1동만 받음: 본관"
    assert set(recs(pc)) == {"r1", "r3", "r9"} and set(recs(pc, 1)) == {"q1"} and len(pc.projects()) == 2
    assert "본관" in TF.received()[pc.tasks()[0]["uid"]]["app"]["txt"]
    assert "total" not in TF.read(send(pc, home))["tasks"][0]                      # 모두 보내면 표시 없음
    assert TF.file_label("안전점검", ["별관"], 2) == "안전점검_별관" and p2["name"] == "별관"
