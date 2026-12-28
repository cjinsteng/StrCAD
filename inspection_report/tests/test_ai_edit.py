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


TOC = r"\| \[T\d+\] [^|]* \| \[T\d+\] \d* \|"                     # 목차의 줄


def at(S, w, k="T"):
    """그 글이 든 줄의 번호"""
    return next(re.search(rf"\[({k}\d+)\] [^|]*{w}", x)[1] for x in S.ai.hand.report() if re.search(rf"\[{k}\d+\] [^|]*{w}", x) and not re.fullmatch(TOC, x))


def table_after(S, w):
    L = S.ai.hand.report()
    i = next(n for n, x in enumerate(L) if w in x and not re.fullmatch(TOC, x))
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
    last = [x for x in S.ai.hand.report()[:next(i for i, x in enumerate(S.ai.hand.report()) if x.startswith("\n## ") and "제3장" in x)] if re.match(r"\[[TB]\d+\]", x)][-1]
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
              q("style", T, value="반짝"), q("set_table", table_after(S, "점검대상물 위치도"), rows=[["a"]]), q("page_break", T, value="빼기"), q("cell", T, value="합치기"), q("size", table_after(S, "제출문"), value="50"), q("replace", S.ai.hand.tag("T", "r:act"), "엉터리"), q("move", at(S, "제1장"), value=at(S, "점검 범위")), q("restore", T), q("photo_out", "P2"), {"kind": "replace"}, {"kind": "없음"}, "x"):
        no(S, x)
    # 제안한 뒤에 사람이 고치면 지우지 않음
    out = {"r": "ai", "t": "", "edits": []}
    S.ai._propose(out, [q("delete", T)])
    S.ai.msgs.append(out)
    S.do({"op": "text", "id": next(b for b in S.E.R.blocks if str(b.get("x")).startswith("이 점검은"))["id"], "x": "사람이 고침"})
    now = S.E.now
    r = S.ai.call("apply", {"n": "0"})
    e = r["ai"]["msgs"][-1]["edits"][0]
    assert S.E.now == now and not e["state"] and "바뀌었습니다" in e["late"] and e["now"] == "사람이 고침" and e["can"] and "물어봅니다" in r["say"]
    r = S.ai.call("apply", {"n": "0", "force": 1})             # 보고도 하겠다고 하면 함
    assert r["ai"]["msgs"][-1]["edits"][0]["state"] == "done" and "사람이 고침" not in text(S)


def ask(S, *L):
    out = {"r": "ai", "t": "", "edits": []}
    t, _ = S.ai._propose(out, list(L))
    assert "받지 못한 것" not in t, t
    S.ai.msgs.append(out)
    r = S.ai.call("apply", {"n": f"all:{len(S.ai.msgs) - 1}"})
    return r["ai"]["msgs"][-1]["edits"], r


def test_same_place_twice(S):
    """한 번에 낸 제안이 같은 글을 두 번 고침: 다른 곳이면 합치고, 같은 곳이면 물어봄"""
    T, was = at(S, "이 점검은 「건설기술"), "이 점검은 「건설기술 진흥법」 제62조와 같은 법 시행령 제100조, 「건설공사 안전관리 업무수행 지침」에 따라 실시했습니다."
    L, r = ask(S, q("replace", T, was.replace("이 점검은", "본 점검은")), q("replace", T, was.replace("실시했습니다", "수행했습니다")))
    assert [e["state"] for e in L] == ["done", "done"] and "합쳐" in L[1]["note"] and not r["say"]
    assert was.replace("이 점검은", "본 점검은").replace("실시했습니다", "수행했습니다") in text(S)
    S.E.step()
    assert was in text(S)
    L, r = ask(S, q("replace", T, was.replace("실시했습니다", "하였습니다")), q("replace", T, was.replace("실시했습니다", "마쳤습니다")), q("add_after", T, "다른 제안"))
    assert [e["state"] for e in L] == ["done", "", "done"] and L[1]["now"].endswith("하였습니다.") and "2개를 적용" in r["say"] and "다른 제안" in text(S)
    S.ai.call("apply", {"n": f"all:{len(S.ai.msgs) - 1}", "force": 1})
    assert "마쳤습니다" in text(S) and "하였습니다" not in text(S)


def test_lines_move(S):
    """앞 제안이 결론에 문단을 넣거나 빼도 뒤 제안이 제 문단을 찾아감"""
    L = [b for b in S.E.R.blocks if str(b.get("b", "")).startswith("c:all:")]
    a, b = (S.ai.hand.tag("T", x["b"]) for x in (L[-2], L[-1]))
    E, _ = ask(S, q("replace", a, "첫 문단\n더한 문단"), q("replace", b, "마지막 문단"))
    assert [e["state"] for e in E] == ["done", "done"] and [x["x"] for x in S.E.R.blocks if str(x.get("b", "")).startswith("c:all:")][-3:] == ["첫 문단", "더한 문단", "마지막 문단"]


def test_anchor_gone(S):
    T = at(S, "이 점검은 「건설기술")
    E, _ = ask(S, q("delete", T), q("add_after", T, "뒤에 넣을 글"), q("replace", T, "지운 글"))
    assert [e["state"] for e in E] == ["done", "", ""] and E[1]["can"] and not E[2]["can"]
    S.ai.call("apply", {"n": str(E[1]["n"]), "force": 1})
    assert heads(S)[1:2] and [b.get("x") for b in S.E.R.blocks].index("뒤에 넣을 글") < [b.get("x") for b in S.E.R.blocks].index("참여기술진 명단")


def grid(S, t):
    return [[c["x"] for c in r["c"]] for r in S.ai.hand._at(t)[0]["rows"]]


def test_auto_table(S):
    """보고서가 자동으로 만든 표를 통째로 고침: 자료와 이어진 칸은 그대로 이어짐"""
    B = table_after(S, "2.2 외관조사")
    G = grid(S, B)
    A = [r[:] for r in G]
    A[0][2], A[2][2] = "조사한 결과", "이음부가 벌어짐"
    go(S, q("set_table", B, rows=A))
    assert grid(S, B) == A and S.E.R.d["my"]["b"] == "이음부가 벌어짐" and S.E.R.d["ed"]["k"] == {}
    A = [A[0], A[2], A[1], ["3", "더한 항목", "좋음", "", "-"]]      # 줄 차례를 바꾸고 하나 더함
    go(S, q("set_table", B, rows=A))
    assert grid(S, B) == A
    S.do({"op": "rate", "i": "b", "v": "양호"})                # 옮긴 줄도 평가를 따라감
    assert grid(S, B)[1][3] == "양호"
    A = [[r[1], r[2], r[3], "비고" if not i else ""] for i, r in enumerate(grid(S, B))]
    go(S, q("set_table", B, rows=A))
    assert grid(S, B) == A and abs(sum(S.ai.hand._at(B)[0]["W"]) - 170) < 0.01
    S.do({"op": "rate", "i": "b", "v": "보완"})
    assert grid(S, B)[1][2] == "보완"
    A[1][2] = "아주 좋음"
    no(S, q("set_table", B, rows=A))                          # 평가는 표에서 못 바꿈
    B = table_after(S, "1.1 점검대상물 개요")                  # 제목 줄이 없는 표
    A = grid(S, B)[:-1] + [["특이사항", "없음", "", ""]]
    go(S, q("set_table", B, rows=A))
    assert grid(S, B) == A
    go(S, q("replace", at(S, "특이사항"), "참고"))
    go(S, q("cell", at(S, "참고 "), value="바탕 #FFF4CC"), q("cell", at(S, "참고 "), value="합치기"), q("cell", B, value="너비 1,1,1,2"), q("style", B, value="9pt, 줄간격 1.4"))
    b = S.ai.hand._at(B)[0]
    assert b["rows"][-1]["c"][0]["span"] == 2 and b["rows"][-1]["c"][0]["bg"] == "#FFF4CC" and round(b["W"][3]) == 68 and b["rows"][0]["c"][0]["rt"][0][1]["z"] == 9
    go(S, q("set_table", B, rows=[["가", "나"], ["다", "라"]]))      # 칸 수가 아주 다르면 새 표
    assert grid(S, B) == [["가", "나"], ["다", "라"]]


def page(S, t):
    return S.ai.hand.pages()[S.ai.hand._at(t)[0]["id"]]


def test_move(S, tmp_path):
    B, T0 = table_after(S, "1.3 점검 범위"), at(S, "1.3 점검 범위")
    p = page(S, B)
    go(S, q("page_break", B))
    assert page(S, B) == page(S, T0) and S.ai.hand._at(T0)[0]["brk"] == 1 and page(S, T0) >= p      # 표의 제목도 함께
    first = next(b for b in S.E.M["pages"][page(S, T0) - 1] if b["k"] == "p")
    assert "점검 범위" in first["x"]
    go(S, q("page_break", B, value="빼기"))
    assert not S.ai.hand._at(T0)[0].get("brk")
    # 표를 제3장 맨 앞으로, 그 뒤에 새 글
    go(S, q("move", B, value=at(S, "제3장")), q("add_after", B, "표 설명"))
    x = [b for b in S.E.R.blocks if b["k"] != "g"]
    i = next(i for i, b in enumerate(x) if str(b.get("x")).startswith("제3장"))
    assert x[i + 1]["id"] == S.ai.hand._at(B)[0]["id"] and x[i + 2]["x"] == "표 설명"
    # 절을 통째로 옮기면 번호와 목차가 따라 바뀜
    go(S, q("move", at(S, "1.2 점검 목적"), value=table_after(S, "1.5 점검 수행")))
    assert [h for h in heads(S) if h.startswith("1.")] == ["1.1 점검대상물 개요", "1.2 점검 범위", "1.3 사용장비", "1.4 점검 수행 일정", "1.5 점검 목적과 근거"]
    toc = [t for t, *_ in S.E.M["toc"]]
    assert toc.index("1.4 점검 수행 일정") + 1 == toc.index("1.5 점검 목적과 근거")
    # 기준이 된 것을 지워도 옮긴 것은 제자리
    go(S, q("delete", at(S, "표 설명")), q("move", at(S, "표 아래에는 결론"), value=at(S, "이 점검은 「건설기술")), q("delete", at(S, "이 점검은 「건설기술")))
    y = [b.get("x", "") for b in S.E.R.blocks]
    assert y.index("제출문") < next(i for i, t in enumerate(y) if "표 아래에는 결론" in t) < y.index("참여기술진 명단")
    out_doc.docx(S.E.M, tmp_path / "a.docx")
    out_doc.hwpx(S.E.M, tmp_path / "a.hwpx")


def test_step_buttons(S):
    """화면의 [위로] · [아래로] · [다음 쪽으로] · [앞쪽에 잇기]"""
    def order():
        return [b["id"] for b in S.E.R.blocks if b["k"] != "g"]
    i, o = next(b["id"] for b in S.E.R.blocks if str(b.get("x")).startswith("이 점검은")), order()
    S.do({"op": "step", "id": i, "v": -1})
    n = o.index(i)
    assert order() == o[:n - 1] + [o[n], o[n - 1]] + o[n + 1:]
    S.do({"op": "step", "id": i, "v": 1})
    assert order() == o
    S.do({"op": "break", "id": i, "v": 1})
    assert S.E.block(i)["brk"] == 1
    S.do({"op": "break", "id": i, "v": 0})
    assert not S.E.block(i).get("brk")
    with pytest.raises(DraftError, match="나눈 곳"):
        S.do({"op": "break", "id": i, "v": 0})


def test_photo_first_and_size(S):
    go(S, q("photo_in", "I1", "대표", "P2"), q("add_photo", at(S, "제3장"), "설명", "P1"))
    assert S.E.R.d["put"]["a"][0] == "photos/002.jpg"
    b = next(b for b in S.E.R.blocks if b.get("pic"))
    go(S, q("size", S.ai.hand.tag("B", b["id"]), value="80%"))
    assert next(b for b in S.E.R.blocks if b.get("pic"))["W"][0] > b["W"][0]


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


def toc(S):
    b = next(b for b in S.E.R.blocks if b.get("toc"))
    return [[c["x"].strip() for c in r["c"]] for r in b["rows"]]


def toc_t(S, w):
    return re.findall(r"\[(T\d+)\]", next(x for x in S.ai.hand.report() if re.fullmatch(TOC, x) and w in x))


def test_cells_down(S):
    """위아래 칸 합치기와 나누기"""
    go(S, q("add_table", at(S, "점검 결과, "), rows=[["층", "부재", "폭"], ["1층", "보", "300"], ["1층", "기둥", "400"], ["2층", "보", "250"]]))
    B = table_after(S, "3.1 점검 결과")
    L = [re.findall(r"\[(T\d+)\]", x) for x in S.ai.hand.report() if re.match(r"\| \[T\d+\] (층|1층|2층) ", x)]
    no(S, q("cell", L[1][0], value="나누기"))
    no(S, q("cell", L[1][0], value="합치기 " + at(S, "이 점검은 「건설기술")))
    go(S, q("cell", L[1][0], value="합치기 " + L[2][0]))
    assert grid(S, B)[1:3] == [["1층", "보", "300"], ["", "기둥", "400"]] and any("(위 칸과 합침) | " in x for x in S.ai.hand.report())
    A = grid(S, B)                                            # 합친 표를 통째로 고쳐도 합친 칸은 그대로
    A[2][0], A[2][2] = "(위 칸과 합침)", "450"
    go(S, q("set_table", B, rows=A))
    b = S.ai.hand._at(B)[0]
    assert b["rows"][2]["c"][0]["up"] and b["rows"][2]["c"][2]["x"] == "450"
    go(S, q("cell", L[1][0], value="나누기"), q("cell", L[3][1], value="나누기 2줄 2칸"))
    b = S.ai.hand._at(B)[0]
    assert len(b["W"]) == 4 and len(b["rows"]) == 5 and not b["rows"][2]["c"][0].get("up")


def test_form(S, tmp_path):
    """문단 모양 · 쪽 모양 · 머리말 · 목차"""
    T = at(S, "점검 결과, ")
    for x in (q("para", T, value="들여쓰기 큼"), q("para", T), q("page_set", "", value="위 5"), q("page_set", "", value="번호모양 가"), q("header", "제목", "x"), q("toc", T, value="빼기"), q("toc", "", value="빼기")):
        no(S, x)
    go(S, q("para", T, value="들여쓰기 5, 왼쪽 3, 아래 4, 줄간격 1.8"), q("para", "목록", value="내어쓰기 3"), q("page_set", "", value="왼쪽 30, 위 30, 번호모양 - 1 -, 번호자리 오른쪽, 시작번호 1"), q("header", "머리말", "다온 정기점검", "왼쪽"), q("header", "꼬리말", "구조사무소"))
    c = S.ai.hand._at(T)[1]
    assert (c["ind"], c["li"], c["sa"], c["lh"]) == (5, 3, 4, 1.8) and all(b["ind"] == -3 for b in S.E.R.blocks if b.get("s") == "list")
    g = S.E.M["pg"]
    assert (g["tw"], g["no"], g["noa"], g["n1"], g["hd"], g["ft"]) == (160, "- 1 -", "RIGHT", 1, "다온 정기점검", "구조사무소")
    assert all(abs(sum(b["W"]) - 160) < 0.01 or b.get("toc") for b in S.E.R.blocks if b["k"] == "t")
    n = dict(toc(S))
    assert n["제출문"] == "1"
    go(S, q("toc", at(S, "점검대상물 위치도"), value="넣기", text="x")) if "점검대상물 위치도" not in n else None
    go(S, q("toc", toc_t(S, "제출문")[0], value="빼기"), q("replace", toc_t(S, "제1장")[0], "제1장 개요"), q("replace", toc_t(S, "제1장")[1], "77"), q("toc", toc_t(S, "제1장")[0], "따로 붙인 도면", "줄 넣기", [["별첨"]]), q("toc", T, "종합 의견", "넣기"))
    L = toc(S)
    i = L.index(["제1장 개요", "77"])
    assert L[i + 1] == ["따로 붙인 도면", "별첨"] and "제출문" not in dict(L) and dict(L)["종합 의견"].isdigit()
    assert any(b.get("x") == "제1장 정기안전점검의 개요" for b in S.E.R.blocks)      # 본문의 제목은 그대로
    M = S.E.M
    out_doc.docx(M, tmp_path / "a.docx")
    out_doc.hwpx(M, tmp_path / "a.hwpx")
    out_pdf.pdf(M, str(tmp_path / "a.pdf"), lambda p: p["path"])
    w, h = zipfile.ZipFile(tmp_path / "a.docx"), zipfile.ZipFile(tmp_path / "a.hwpx")
    d, x = w.read("word/document.xml").decode(), h.read("Contents/section0.xml").decode()
    assert 'w:start="0"' in d and "w:hanging=" in d and "w:firstLine=" in d and "다온 정기점검" in w.read("word/header.xml").decode() and "구조사무소" in w.read("word/footer.xml").decode()
    assert '<hp:newNum num="1" numType="PAGE"/>' in x and 'pos="BOTTOM_RIGHT"' in x and 'sideChar="-"' in x and "<hp:header" in x and "<hp:footer" in x
    go(S, q("toc", "", value="처음대로"), q("page_set", "", value="처음대로"), q("header", "머리말", value="처음대로"), q("header", "꼬리말", value="처음대로"), q("para", "목록", value="처음대로"))
    assert dict(toc(S))["제출문"] == "2" and S.E.R.d["ed"]["g"] == {} and not any(b.get("ind") for b in S.E.R.blocks if b.get("s") == "list")
