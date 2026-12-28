"""고치기(edit.py): 자료에 반영 · 종이 위에서 고친 것 · 되돌리기 · 다시 받기 · 세 파일에 똑같이 나오는지"""
import io
import json
import re
import zipfile

import pytest

from inspection_report import content as CT
from inspection_report import out_doc, out_pdf
from inspection_report.draft import DraftError, read_zip
from inspection_report.edit import Edit
from inspection_report.report import TW

from .test_draft import jpg, make

PREV = {"r": "지난", "act": "", "list": [{"id": "a", "n": "항목a", "was": "벌어짐", "fix": "", "before": "photos/002.jpg"}]}


@pytest.fixture()
def E(store, tmp_path):
    return Edit(store.install(*read_zip(make(tmp_path / "a.zip", prev=PREV))), store)


def cells(E):
    return [c for _, c in E.texts()]


def by(E, b):
    return [c for c in cells(E) if c.get("b") == b]


def test_every_source(E):
    """자료에서 온 글은 모두 고칠 수 있고, 고친 글이 그대로 보고서에 나옴"""
    E.do({"op": "rate", "i": "a", "v": "보완"})
    E.do({"op": "man", "v": "add"})
    for b in sorted({c["b"] for c in cells(E) if c.get("b")}):
        day = b in ("r:act", "i:date") or b.endswith(":day")
        x = "2027. 3. 4." if day else f"글<{b}>&"
        E.do({"op": "text", "id": by(E, b)[0]["id"], "x": x})
        assert {c["x"] for c in by(E, b)} <= {x, "· " + x, x + "      (직인)"}, b
    E.R.save()
    again = E.store.open("round_1")
    assert [[b.get("x") for b in p] for p in CT.model(again)["pages"]] == [[b.get("x") for b in p] for p in E.M["pages"]]


def test_auto_and_undo(E):
    i = by(E, "t:b")[0]["id"]
    E.do({"op": "note", "i": "b", "x": "볼트 풀림"})
    assert by(E, "t:b")[0]["x"] == "볼트 풀림. 보완이 필요함" and not by(E, "t:b")[0].get("me")
    E.do({"op": "text", "id": i, "x": "직접", "c": 1})
    E.do({"op": "text", "id": i, "x": "직접 씀", "c": 1})      # 이어 친 글 = 되돌리기 한 번
    assert by(E, "t:b")[0]["me"] and E.R.d["my"] == {"b": "직접 씀"}
    E.step()
    assert E.R.d["my"] == {} and E.R.d["note"]["b"] == "볼트 풀림"
    E.step(False)
    assert E.R.d["my"] == {"b": "직접 씀"}
    E.do({"op": "auto", "id": i})
    assert E.R.d["my"] == {}
    before = E.now
    for q in ({"op": "text", "id": by(E, "r:act")[0]["id"], "x": "모름"}, {"op": "text", "id": "없음", "x": ""}, {"op": "rate", "i": "a", "v": "좋음"}, {"op": "photo", "f": "photos/001.jpg", "at": ["모름", 0]}, {"op": "x"}):
        with pytest.raises(DraftError):
            E.do(q)
    assert E.now == before == json.dumps(E.R.d, ensure_ascii=False)


def test_paper(E, tmp_path):
    n0, a = len(E.M["pages"]), by(E, "c:all:0")[-1]["id"]
    x = by(E, "c:all:0")[-1]["x"]
    E.do({"op": "text", "id": a, "x": x + " 더함", "rt": [[x, {}], [" 더함", {"b": 1, "c": "#b42318", "z": 16, "f": "바탕", "나쁨": 1}]]})
    E.do({"op": "shape", "id": a, "al": "JUSTIFY", "lh": 2})
    c = by(E, "c:all:0")[-1]
    assert c["rt"][1][1] == {"b": 1, "c": "#b42318", "z": 16.0, "f": "바탕"} and (c["al"], c["lh"]) == ("JUSTIFY", 2) and "rt" not in by(E, "c:all:0")[0]
    h = E.do({"op": "add", "after": a, "v": "h2", "x": "넣은 제목"})
    t = E.do({"op": "add", "after": h, "v": "table", "rows": 3, "cols": 3})
    E.do({"op": "text", "id": t, "x": "왼쪽"})
    E.do({"op": "table", "id": t, "v": "mg"})
    E.do({"op": "table", "id": t, "v": "bg", "bg": "#fff4cc"})
    r = E.do({"op": "table", "id": t, "v": "r+"})
    for v in ("c+", "w+"):
        E.do({"op": "table", "id": r, "v": v})
    b, _ = E.cell(t)
    E.do({"op": "table", "id": b["rows"][0]["c"][0]["id"], "v": "c-"})      # 합친 칸의 반만 지움
    b, c = E.cell(t)
    assert len(b["W"]) == 3 and not c.get("span", 1) > 1
    E.do({"op": "table", "id": t, "v": "mg"})
    b, _ = E.cell(t)
    assert all(sum(c.get("span") or 1 for c in q["c"]) == len(b["W"]) for q in b["rows"]) and abs(sum(b["W"]) - TW) < 0.01
    E.do({"op": "add", "after": h, "v": "pic", "f": "photos/002.jpg", "x": "넣은 사진"})
    assert "photos/002.jpg" not in E.R.left()
    assert any(x == "넣은 제목" for x, _, _ in E.M["toc"])
    # 자료에서 온 표에 줄을 넣어도 자료와 이어진 칸은 계속 따라감
    i = by(E, "t:a")[0]["id"]
    new = E.do({"op": "table", "id": i, "v": "r+"})
    E.do({"op": "text", "id": new, "x": "끼운 줄"})
    E.do({"op": "rate", "i": "a", "v": "보완"})
    T = E.cell(new)[0]
    assert T["my"] and any(c.get("v") == "a" and c["x"] == "보완" and c["s"] == "bad" for q in T["rows"] for c in q["c"])
    # 새 쪽: 앞뒤 쪽과 섞이지 않음
    n1 = len(E.M["pages"])
    p = E.do({"op": "page", "n": 4})
    assert len(E.M["pages"]) >= n1 + 1 and [q for q in E.M["pages"][5] if q["k"] == "p"][0]["id"] == p and len([q for q in E.M["pages"][5] if q["k"] != "g"]) == 2
    E.do({"op": "text", "id": p, "x": "별도 검토"})
    out_doc.docx(E.M, tmp_path / "a.docx")
    out_doc.hwpx(E.M, tmp_path / "a.hwpx")
    out_pdf.pdf(E.M, str(tmp_path / "a.pdf"), lambda q: io.BytesIO(out_doc.jpeg(q)[0]))
    import docx
    import pypdfium2
    D = docx.Document(str(tmp_path / "a.docx"))
    pdf = pypdfium2.PdfDocument(str(tmp_path / "a.pdf"))
    H = {n: zipfile.ZipFile(tmp_path / "a.hwpx").read(f"Contents/{n}.xml").decode() for n in ("header", "section0")}
    texts = ("".join(D.element.body.itertext()), "".join(pdf[i].get_textpage().get_text_range() for i in range(len(pdf))), re.sub("<[^>]+>", "", H["section0"]))
    for w in ("더함", "넣은 제목", "왼쪽", "넣은 사진", "끼운 줄", "별도 검토"):
        assert all(w in x for x in texts), w
    assert len(pdf) == len(E.M["pages"]) >= n0 + 1
    # 한글 파일: 쓰인 모양 번호가 모두 정의되어 있음
    for ref, tag in (("charPrIDRef", "charPr"), ("paraPrIDRef", "paraPr"), ("borderFillIDRef", "borderFill")):
        assert set(re.findall(f'{ref}="(\\d+)"', H["section0"])) <= set(re.findall(f'<hh:{tag} id="(\\d+)"', H["header"]))
    assert 'textColor="#b42318"' in H["header"] and 'face="바탕"' in H["header"] and 'horizontal="JUSTIFY"' in H["header"] and 'colSpan="2"' in H["section0"]
    # 지우기 · 되살리기
    E.do({"op": "unpage", "n": 5})
    assert len(E.M["pages"]) == n1
    k = next(b["id"] for b in E.R.blocks if b["k"] == "t" and not b.get("own") and not b.get("toc"))
    E.do({"op": "del", "id": k})
    assert all(b["id"] != k for b in E.R.blocks if b.get("id"))
    E.do({"op": "revive"})
    assert any(b.get("id") == k for b in E.R.blocks)


def test_lost_anchor(E):
    """앞에 있던 문단이 없어져도 넣은 글은 같은 제목 아래에 남음"""
    E.do({"op": "put", "b": "c:all", "x": "하나\n둘\n셋"})
    i = E.do({"op": "add", "after": by(E, "c:all:2")[0]["id"], "v": "body", "x": "넣은 글"})
    E.do({"op": "put", "b": "c:all", "x": "하나"})
    n = [b.get("id") for b in E.R.blocks]
    assert n.index(i) == n.index(by(E, "c:all:0")[-1]["id"]) + 1


def test_photos(E):
    E.do({"op": "photo", "f": "photos/001.jpg", "at": ["b", 0]})
    assert E.R.d["put"]["a"] == [] and E.R.d["put"]["b"] == ["photos/001.jpg"]
    E.do({"op": "photo", "f": "photos/002.jpg", "at": ["b", 9]})
    E.do({"op": "photo", "f": "photos/002.jpg", "at": ["b", -1]})
    assert E.R.d["put"]["b"] == ["photos/002.jpg", "photos/001.jpg"]
    cap = by(E, "p:photos/002.jpg")[0]
    E.do({"op": "text", "id": cap["id"], "x": "고친 설명"})
    E.do({"op": "photo", "f": "photos/002.jpg", "at": ["b", 1]})      # 자리를 바꿔도 설명은 사진을 따라감
    assert by(E, "p:photos/002.jpg")[0]["x"] == "고친 설명"
    E.do({"op": "photo", "f": "photos/001.jpg", "at": ["a:b", "after"]})
    E.do({"op": "photo", "f": "photos/001.jpg", "at": ["old-a", "before"]})
    E.do({"op": "photo", "f": "photos/001.jpg", "at": ["x-map", 0]})
    assert E.R.d["acts"]["b"]["after"] == E.R.d["prev"]["list"][0]["before"] == E.R.d["put"]["x-map"][0] == "photos/001.jpg"
    E.do({"op": "unphoto", "at": ["b", 0]})
    E.do({"op": "unphoto", "at": ["old-a", "before"]})
    assert len(E.R.d["put"]["b"]) == 1 and E.R.d["prev"]["list"][0]["before"] == ""


def test_men(E):
    E.do({"op": "put", "b": "m:0:lic", "x": "기사1"})
    E.do({"op": "put", "b": "m:1:lic", "x": "기사2"})
    E.do({"op": "man", "v": "up", "i": 1})
    assert [(m["n"], m["lic"]) for m in E.R.d["report"]["men"]] == [("김가온", "기사2"), ("이나래", "기사1")] and E.R.d["inf"]["licAu"] == "기사2"


def test_again(E, store, tmp_path):
    """어플 자료를 다시 받아도 종이 위에서 넣은 글과 PC 사진은 남음"""
    (tmp_path / "x.png").write_bytes(jpg())
    f = E.R.add_photo(str(tmp_path / "x.png"))
    a = by(E, "c:all:0")[-1]["id"]
    E.do({"op": "add", "after": a, "v": "pic", "f": f, "x": "PC 사진"})
    E.do({"op": "add", "after": a, "v": "pic", "f": "photos/001.jpg", "x": "어플 사진"})
    E.do({"op": "add", "after": a, "v": "body", "x": "넣은 글"})
    N = Edit(store.install(*read_zip(tmp_path / "a.zip")), store)
    x = {c["x"] for c in cells(N)}
    assert {"PC 사진", "넣은 글"} <= x and "어플 사진" not in x


def test_state_is_json(E):
    s = json.loads(json.dumps(E.state(), ensure_ascii=False))
    assert len(s["pages"]) == len(E.M["pages"]) and {"items", "cons", "photos", "miss", "toc"} <= set(s)


def test_merge_down(E, tmp_path):
    """위아래로 합친 칸: 줄과 칸을 넣고 빼도 표가 맞고, 한글 · 워드에 합친 칸으로 나감"""
    a = by(E, "c:all:0")[-1]["id"]
    t = E.do({"op": "add", "after": a, "v": "table", "rows": 4, "cols": 3})
    i = E.cell(t)[0]["id"]

    def up():
        b = E.block(i)
        assert all(sum(c.get("span") or 1 for c in r["c"]) == len(b["W"]) for r in b["rows"])
        return [["^" if c.get("up") else c["x"] for c in r["c"]] for r in b["rows"]]
    c = [r["c"] for r in E.block(i)["rows"]]
    E.do({"op": "text", "id": c[1][0]["id"], "x": "가"})
    E.do({"op": "text", "id": c[2][0]["id"], "x": "나"})
    E.do({"op": "table", "id": c[1][0]["id"], "v": "mr", "to": c[3][0]["id"]})
    assert up()[1:] == [["가\n나", "", ""], ["^", "", ""], ["^", "", ""]]
    E.do({"op": "table", "id": c[2][1]["id"], "v": "r+"})      # 가운데에 줄을 넣으면 합친 칸이 늘어남
    assert [r[0] for r in up()][1:] == ["가\n나", "^", "^", "^"]
    E.do({"op": "table", "id": c[1][1]["id"], "v": "r-"})      # 첫 줄을 빼면 다음 줄이 이어받음
    assert [r[0] for r in up()][1:] == ["가\n나", "^", "^"]
    out_doc.docx(E.M, tmp_path / "m.docx")
    out_doc.hwpx(E.M, tmp_path / "m.hwpx")
    d = zipfile.ZipFile(tmp_path / "m.docx").read("word/document.xml").decode()
    h = zipfile.ZipFile(tmp_path / "m.hwpx").read("Contents/section0.xml").decode()
    assert d.count("<w:vMerge/>") == 2 and d.count('<w:vMerge w:val="restart"/>') == 1 and h.count('rowSpan="3"') == 1
    E.do({"op": "table", "id": c[1][0]["id"], "v": "sp"})
    assert [r[0] for r in up()][1:] == ["가\n나", "", ""]
    # 한 쪽보다 긴 합친 칸도 쪽마다 표가 맞게 나뉨
    x = next(r["c"][1]["id"] for r in E.block(i)["rows"][1:])
    for _ in range(35):
        E.do({"op": "table", "id": x, "v": "r+"})
    b = E.block(i)
    E.do({"op": "table", "id": b["rows"][1]["c"][0]["id"], "v": "mr", "to": b["rows"][-1]["c"][0]["id"]})
    P = [q for pg in E.M["pages"] for q in pg if q.get("id") == i]
    assert len(P) > 1 and all(not any(c.get("up") for c in q["rows"][1]["c"]) for q in P)
