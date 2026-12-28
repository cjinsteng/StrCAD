"""받기 · 다시 받기 · 보관 · 회사 정보 기억 · 빠진 것 (화면 없음)"""
import io
import json
import zipfile

import pytest
from PIL import Image

from inspection_report import content as CT
from inspection_report import out_doc, out_pdf
from inspection_report.draft import DraftError, read_zip


def jpg(w=64, h=48, col="red"):
    b = io.BytesIO()
    Image.new("RGB", (w, h), col).save(b, "JPEG")
    return b.getvalue()


def make(path, **over):
    """작은 어플 자료"""
    say = {"양호": "좋음", "보완": "나쁨", "해당 없음": "없음"}
    j = {"format": "strcad-insp-report", "v": 3, "key": "round_1", "job": "job_1", "demo": False, "at": "", "by": "이나래",
         "report": {"site": "다온지구", "con": "예시건설", "obj": "천공기 2호기", "r": "1차", "when": "", "act": "2026-12-12", "org": "가상엔지니어링", "lead": "한팀장", "men": ["이나래", "김가온"]},
         "inf": {"date": ""}, "form": {"id": "drill", "name": "천공기", "stage": "1", "stageN": "", "why": "목적", "basic": "해당하지 않습니다.", "spec": [["maker", "장비 제조사"]], "meas": [], "sheets": [["a", "철근탐사", 3]], "temp": ["a"], "care": ["조심"], "refs": ["작업계획서"]},
         "secs": [{"id": "body", "n": "장비", "h": "외관조사 결과"}], "checks": [{"id": i, "no": n + 1, "sec": "body", "n": f"항목{i}", "q": "확인", "fix": "보수", "say": say} for n, i in enumerate("ab")],
         "rate": {"a": "양호", "b": "보완"}, "note": {"b": "벌어짐"}, "my": {}, "con": {}, "photos": [{"file": "photos/001.jpg"}, {"file": "photos/002.jpg"}], "put": {"a": ["photos/001.jpg"]}, "prev": None}
    j.update(over)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("report.json", json.dumps(j, ensure_ascii=False))
        for p in j["photos"]:
            z.writestr(p["file"], jpg())
    return path


def test_install_and_again(store, tmp_path):
    R = store.install(*read_zip(make(tmp_path / "a.zip")))
    assert R.left() == ["photos/002.jpg"] and [r.d["key"] for r in store.all()] == ["round_1"]
    (tmp_path / "x.png").write_bytes(jpg())
    f = R.add_photo(str(tmp_path / "x.png"))
    R.d["put"]["b"] = [f]
    R.d["inf"].update(orgNo="제1호", licLead="기술사", maker="가상중기")
    R.d["report"]["men"][1]["lic"] = "기사"
    R.d["my"]["a"] = "PC 에서 고침"
    R.d["sheets"]["철근탐사"] = [["기둥", "D22", "D22", "적합"]]
    R.save()
    store.remember(R)
    R2 = store.install(*read_zip(make(tmp_path / "b.zip", note={"b": "새 글"})))
    d = R2.d
    assert d["note"] == {"b": "새 글"} and d["my"] == {}                       # 평가와 글은 어플 것
    assert d["put"]["b"] == [f] and R2.pic(f) and d["inf"]["orgNo"] == "제1호" and d["report"]["men"][1]["lic"] == "기사" and d["sheets"]["철근탐사"][0][0] == "기둥"
    (old,) = store.olds()
    assert old[1].d["my"] == {"a": "PC 에서 고침"}
    store.restore(old[0])
    assert store.open("round_1").d["my"] == {"a": "PC 에서 고침"} and len(store.olds()) == 1
    # 같은 현장 · 대상의 다음 회차: 정보와 자격이 채워짐
    R3 = store.install(*read_zip(make(tmp_path / "c.zip", key="round_2")))
    assert R3.d["inf"]["maker"] == "가상중기" and R3.d["inf"]["orgNo"] == "제1호" and R3.d["inf"]["licLead"] == "기술사" and R3.d["report"]["men"][1]["lic"] == "기사"


@pytest.mark.parametrize("over", [{"v": 2}, {"v": 4}, {"format": "x"}, {"key": "../x"}, {"photos": [{"file": "../../x.jpg"}]}, {"photos": [{"file": "photos/../x.jpg"}]}, {"checks": []}, {"form": {}}, {"report": {"men": 3}}])
def test_bad_files(store, tmp_path, over):
    with pytest.raises(DraftError):
        store.install(*read_zip(make(tmp_path / "a.zip", **over)))
    assert store.all() == [] and not [p for p in (tmp_path / "insp").iterdir()]


def test_not_a_zip(tmp_path):
    (tmp_path / "a.zip").write_bytes(b"PK123")
    with pytest.raises(DraftError):
        read_zip(tmp_path / "a.zip")


def test_text_missing_and_attach(store, tmp_path):
    R = store.install(*read_zip(make(tmp_path / "a.zip")))
    assert CT.text(R, R.d["checks"][1]) == "벌어짐. 보완이 필요함"
    miss = [t for _, t in CT.missing(R)]
    assert {"제출일", "발주자", "위치도", "전경사진", "2. 항목b 사진", "철근탐사 측정값", "김가온 자격"} <= set(miss) and "1. 항목a 사진" not in miss
    n0 = len(CT.model(R)["pages"])
    # PDF 두 쪽을 붙임 → 보고서도 두 쪽 늘고 목차에 나옴
    a, b = Image.new("RGB", (595, 842), "white"), Image.new("RGB", (842, 595), "white")
    a.save(tmp_path / "plan.pdf", save_all=True, append_images=[b])
    R.d["refs"][0]["files"].append(R.add_doc(str(tmp_path / "plan.pdf")))
    R.d["sheets"]["철근탐사"] = [["기둥 C1", "D22", "D22", "적합"]]
    R.d["acts"]["b"] = {"day": "2027-01-05", "who": "박소장", "after": "photos/002.jpg"}
    M = CT.model(R)
    assert len(M["pages"]) == n0 + 2 and M["toc"][-1][0] == "붙임 1. 작업계획서" and M["toc"][-1][2] == n0 + 1
    cells = [c["x"] for p in M["pages"] for x in p if x["k"] == "t" for r in x["rows"] for c in r["c"]]
    assert {"붙임 (2쪽)", "기둥 C1", "2027. 1. 5.", "박소장"} <= set(cells)
    hits = out_pdf.pdf(M, str(tmp_path / "r.pdf"), lambda p: io.BytesIO(out_doc.jpeg(p)[0]))
    import pypdfium2 as P
    pdf = P.PdfDocument(str(tmp_path / "r.pdf"))
    txt = "".join(pdf[i].get_textpage().get_text_range() for i in range(len(pdf)))
    assert len(pdf) == len(hits) == n0 + 2 and "기둥 C1" in txt and "벌어짐" in txt
    out_doc.docx(M, tmp_path / "r.docx")
    import docx
    assert len(docx.Document(str(tmp_path / "r.docx")).inline_shapes) == 4      # 대표사진 · 조치 후 · 붙임 두 쪽
