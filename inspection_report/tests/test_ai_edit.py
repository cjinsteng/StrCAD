"""AI 의 손(ai_edit.py): 표 · 사진 · 장 · 쪽을 넣고 고치고 빼기.  번호가 맞춰지는지, 한 번에 되돌아가는지, 한글 · 워드 · PDF 로도 나오는지"""
import io
import re
import zipfile

import pytest

from inspection_report import ai, out_doc, out_pdf
from inspection_report.draft import DraftError, read_zip
from inspection_report.server import Session

from .test_draft import make


@pytest.fixture()
def S(store, tmp_path, monkeypatch):
    monkeypatch.setattr(ai, "SETTINGS", str(tmp_path / "set.json"))
    s = Session(store.install(*read_zip(make(tmp_path / "a.zip"))), store)
    s.ai.hand.report()
    return s


def q(kind, target, text="", value="", rows=(), why=""):
    return {"kind": kind, "target": target, "text": text, "value": value, "rows": [list(r) for r in rows], "why": why}


def go(S, *L):
    """제안 → 모두 적용"""
    out = {"r": "ai", "t": "", "edits": []}
    t, bad = S.ai._propose(out, list(L))
    assert "받지 못한 것" not in t, t
    S.ai.msgs.append(out)
    S.ai.call("apply", {"n": f"all:{len(S.ai.msgs) - 1}"})


def no(S, x):
    out = {"edits": []}
    assert S.ai._propose(out, [x])[1] and out["edits"] == []


def at(S, w, k="T"):
    """그 글이 든 줄의 번호"""
    return next(re.search(rf"\[({k}\d+)\] [^|]*{w}", x)[1] for x in S.ai.hand.report() if re.search(rf"\[{k}\d+\] [^|]*{w}", x))


def table_after(S, w):
    L = S.ai.hand.report()
    i = next(n for n, x in enumerate(L) if w in x)
    return next(re.match(r"\[(B\d+)\]", x)[1] for x in L[i:] if re.match(r"\[B\d+\]", x))


def col(S, w, j):
    """첫 칸이 w 인 줄의 j번째 칸"""
    return re.findall(r"\[(T\d+)\]", next(x for x in S.ai.hand.report() if re.match(rf"\| \[T\d+\] {w} ", x)))[j]


def heads(S):
    return [b["x"].split("\n")[0] for b in S.E.R.blocks if b["k"] == "p" and b["s"] in ("h1", "h2")]


def text(S):
    return "\n".join(S.ai.hand.report())


def test_new_chapter_and_numbers(S):
    n0, old = heads(S), S.E.now
    last = [x for x in S.ai.hand.report()[:next(i for i, x in enumerate(S.ai.hand.report()) if "제3장" in x)] if re.match(r"\[[TB]\d+\]", x)][-1]
    t = re.match(r"\[([TB]\d+)\]", last)[1]
    go(S, q("add_after", t, "제9장 추가 검토", "h1"), q("add_after", t, "9.9 검토 내용", "h2"), q("add_after", t, "첫 문단\n둘째 문단"), q("add_table", t, rows=[["부재", "결과"], ["기둥", "양호"], ["보"]]))
    n = heads(S)
    i = n.index("제3장 추가 검토")
    assert n[i + 1] == "3.1 검토 내용" and n[i + 2] == "제4장 종합결론" and "4.1 점검 결과 종합결론" in n
    toc = [x for x, *_ in S.E.M["toc"]]
    assert "제3장 추가 검토" in toc and "제4장 종합결론" in toc
    B = S.E.R.blocks
    k = next(j for j, b in enumerate(B) if b.get("x") == "첫 문단")
    assert B[k + 1]["x"] == "둘째 문단" and [[c["x"] for c in r["c"]] for r in B[k + 2]["rows"]] == [["부재", "결과"], ["기둥", "양호"], ["보", ""]]
    S.E.step()                                                # 네 개를 한 번에 되돌림
    assert S.E.now == old and heads(S) == n0
    S.E.step(False)
    # 넣은 표를 말로 이어서 고치기
    go(S, q("row_add", at(S, "기둥"), rows=[["벽", "보완"]]), q("row_add", at(S, "기둥"), rows=[["슬래브", "양호"]]), q("col_add", col(S, "부재", 1), rows=[["비고", "", "재확인"]]), q("replace", at(S, "부재"), "부재 이름"))
    b = next(b for b in S.E.R.blocks if b.get("own") and b["k"] == "t")
    assert [[c["x"] for c in r["c"]] for r in b["rows"]] == [["부재 이름", "결과", "비고"], ["기둥", "양호", ""], ["벽", "보완", "재확인"], ["슬래브", "양호", ""], ["보", "", ""]]
    go(S, q("row_delete", at(S, "벽")), q("col_delete", at(S, "비고")))
    go(S, q("set_table", S.ai.hand.tag("B", b["id"]), rows=[["가", "나"], ["1", "2"]]))
    assert "| 가" in re.sub(r"\[T\d+\] ", "", text(S))


def test_remove_and_restore(S):
    old = S.E.now
    go(S, q("delete_section", at(S, "제1장")))
    n = heads(S)
    assert "제1장 점검대상물의 평가" in n and "제2장 종합결론" in n and "2.1 점검 결과 종합결론" in n and not any("개요" in x for x in n)
    assert "점검대상물 개요" in text(S) and "제1장 점검대상물의 평가" in [x for x, *_ in S.E.M["toc"]]
    go(S, *[q("restore", re.match(r"\[(X\d+)", x)[1]) for x in S.ai.hand.report() if x.startswith("[X")])
    assert "1.1 점검대상물 개요" in heads(S) and "제3장 종합결론" in heads(S) and "[X" not in text(S)
    S.E.step()
    S.E.step()
    assert S.E.now == old
    p = next(i for i, P in enumerate(S.E.M["pages"]) if any(b.get("x") == "점검대상물 위치도" for b in P)) + 1
    go(S, q("delete_page", str(p)))
    assert "점검대상물 위치도" not in heads(S)
    go(S, q("delete", at(S, "이 점검은 「건설기술")))
    assert "이 점검은" not in "\n".join(b.get("x", "") for b in S.E.R.blocks)


def test_photos_rate_style(S):
    go(S, q("photo_in", "I2", value="P2"), q("photo_in", "위치도", value="P2"), q("add_photo", at(S, "제3장"), "덧붙인 사진", "P1"))
    assert S.E.R.d["put"]["b"] == ["photos/002.jpg"] and S.E.R.d["put"]["x-map"] == ["photos/002.jpg"] and "덧붙인 사진" in text(S) and "(사진 P2)" in text(S)
    go(S, q("photo_out", "P2"), q("photo_out", "P1"))
    assert not S.E.R.d["put"]["b"] and not S.E.R.d["put"]["x-map"] and "덧붙인 사진" not in text(S) and "(사진 P" not in text(S)
    go(S, q("rate", "I2", value="양호"))
    assert S.E.R.d["rate"]["b"] == "양호"
    go(S, q("style", at(S, "이 점검은 「건설기술"), value="굵게, 14pt, 가운데"))
    b = next(b for b in S.E.R.blocks if str(b.get("x")).startswith("이 점검은"))
    assert b["al"] == "CENTER" and b["rt"][0][1] == {"b": 1, "z": 14.0}


def test_conclusion_line(S):
    n = len([b for b in S.E.R.blocks if str(b.get("b", "")).startswith("c:all:")])
    i = [b for b in S.E.R.blocks if str(b.get("b", "")).startswith("c:all:")][-1]
    go(S, q("delete", S.ai.hand.tag("T", i["b"])))
    assert len([b for b in S.E.R.blocks if str(b.get("b", "")).startswith("c:all:")]) == n - 1 and S.E.R.d["ed"]["x"] == []


def test_refuse(S):
    T = at(S, "이 점검은 「건설기술")
    for x in (q("delete", "T999"), q("delete_page", "99"), q("delete_section", T), q("row_add", T, rows=[["a"]]), q("add_table", T), q("photo_in", "I9", value="P1"), q("photo_in", "I1", value="P9"), q("rate", "I1", value="최고"),
              q("style", T, value="반짝"), q("set_table", table_after(S, "제출문"), rows=[["a"]]), q("restore", T), q("photo_out", "P2"), {"kind": "replace"}, {"kind": "없음"}, "x"):
        no(S, x)
    # 제안한 뒤에 사람이 고치면 지우지 않음
    out = {"r": "ai", "t": "", "edits": []}
    S.ai._propose(out, [q("delete", T)])
    S.ai.msgs.append(out)
    S.do({"op": "text", "id": next(b for b in S.E.R.blocks if str(b.get("x")).startswith("이 점검은"))["id"], "x": "사람이 고침"})
    now = S.E.now
    with pytest.raises(DraftError):
        S.ai.call("apply", {"n": "0"})
    assert S.E.now == now


def test_files(S, tmp_path):
    """넣은 장과 표가 세 파일에 나옴"""
    go(S, q("add_after", at(S, "제3장"), "제3장 새로 넣은 장", "h1"), q("add_table", at(S, "제3장"), rows=[["머리", "값"], ["새로 넣은 칸", "1"]]))
    out_doc.docx(S.E.M, tmp_path / "a.docx")
    out_doc.hwpx(S.E.M, tmp_path / "a.hwpx")
    out_pdf.pdf(S.E.M, str(tmp_path / "a.pdf"), lambda p: io.BytesIO(out_doc.jpeg(p)[0]))
    for f, name in (("a.docx", "word/document.xml"), ("a.hwpx", "Contents/section0.xml")):
        x = zipfile.ZipFile(tmp_path / f).read(name).decode("utf-8")
        assert "제4장 새로 넣은 장" in x and "새로 넣은 칸" in x
    assert (tmp_path / "a.pdf").stat().st_size > 5000
