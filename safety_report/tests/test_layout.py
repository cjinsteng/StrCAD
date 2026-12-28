"""줄 바꿈 · 쪽 넘김: 한글이 저장한 자리와 고친 뒤의 자리"""
from lxml import etree

from safety_report.edit import Edit
from safety_report.eqn import mathml
from safety_report.hwpx_tpl import HH, HP
from safety_report.layout import Layout

from .conftest import HEAD, HIGH, PAGE, ch7, para, table, write

W = 47056


def lay(**kw):
    """word = 어절 단위, ind = 첫 줄 들여쓰기, lh = 줄 간격"""
    h = etree.fromstring(HEAD)
    p = h.find(f".//{HH}paraPr")
    etree.SubElement(p, f"{HH}breakSetting", breakLatinWord="KEEP_WORD", breakNonLatinWord="BREAK_WORD" if kw.get("word") else "KEEP_WORD")
    p.find(f".//{HH}lineSpacing").set("value", str(kw.get("lh", 160)))
    next(x for x in p.iter() if x.tag.endswith("intent")).set("value", str(kw.get("ind", 0)))
    return Layout.of(h)


def lines(L, s, width):
    p = etree.fromstring(f'<x xmlns:hp="{HP[1:-1]}">{para(s)}</x>')[0]
    U = L.units(p)
    return ["".join(u.z for u in U[ln.a:ln.b]) for ln in L.para(p, width)], L.para(p, width)


def test_break():
    s = "가나다라 마바사아 자차카타"                                        # 글자 1000, 빈칸 500
    assert lines(lay(), s, 6500)[0] == ["가나다라 마바", "사아 자차카타"]
    assert lines(lay(word=1), s, 6500)[0] == ["가나다라 ", "마바사아 ", "자차카타"]
    assert lines(lay(word=1), s, 8500)[0] == ["가나다라 마바사아 ", "자차카타"]          # 줄 끝의 빈칸은 넘쳐도 됨
    assert lines(lay(), "가나다라마.바사", 5000)[0] == ["가나다라", "마.바사"]             # 마침표는 줄 앞에 못 옴
    assert lines(lay(), "가나 concrete 다", 5000)[0][0] == "가나 "                          # 영어 낱말은 안 나눔
    assert lines(lay(ind=-1000), "가" * 12, 5000)[0] == ["가" * 5, "가" * 4, "가" * 3]       # 내어쓰기
    assert [x.x for x in lines(lay(ind=-1000), "가" * 12, 5000)[1]] == [0, 1000, 1000]


def flow(L, *ps):
    P = [(p, "s", False, False) for p in etree.fromstring(f'<x xmlns:hp="{HP[1:-1]}">{"".join(ps)}</x>')]
    return [x.at for x in L.flow(P, {"s": (W, 5000)})]


def test_pages():
    L = lay(lh=200)
    assert flow(L, para("가"), para("나"), para("다")) == [[(1, 0)], [(1, 2000)], [(1, 4000)]]              # 줄 사이는 넘쳐도 됨
    assert flow(L, para("가"), para("나"), para("다"), para("라"))[-1] == [(2, 0)]
    assert flow(L, para("가" * 47 * 4))[0] == [(1, 0), (1, 2000), (1, 4000), (2, 0)]                       # 문단 가운데서 넘어감
    a = flow(L, para("가" * 47 * 2), para("나"), para(), para(), para("다"))                               # 빈 문단은 쪽 끝에 매달림
    assert a[2:] == [[(1, 6000)], [(1, 6000)], [(2, 0)]]


def test_push_and_back(tmp_path):
    """위에서 늘어나면 아래가 밀리고, 되돌리면 저장된 자리로"""
    f = write(tmp_path / "a.hwpx", para("첫째", 0), para("둘째", 1600), *[para(f"문단 {i}", 3200 + 1600 * i) for i in range(41)], para("쪽 끝", 68800), para("다음 쪽", 0), para("새 쪽", 0, 1))
    E = Edit(f)
    assert E.view()["pages"][1][0] == E.blocks[-2].id and not E.stale
    E.do({"op": "text", "p": "1/0", "paras": [[["긴 글 " * 40, "0"]]]})
    v = E.view()
    assert len(v["pages"]) == 3 and E.blocks[-3].id in v["pages"][1] and E.blocks[-1].id in v["pages"][2] and E.blocks[-1].id not in E.stale
    E.save()
    assert [p for p in Edit(f).view()["pages"]] == v["pages"]                                           # 저장하고 다시 열어도 같은 쪽
    E.step(True)
    assert len(E.view()["pages"]) == 3 and not E.stale


def test_cell_grows(tmp_path):
    E = Edit(ch7(tmp_path / "a.hwpx"))
    i = next(n for n, b in enumerate(E.blocks) if b.el.find(f"{HP}run/{HP}tbl") is not None)
    b, was = E.blocks[i], sum(E.look.lay.rows(E.blocks[i].el.find(f"{HP}run/{HP}tbl")))
    E.do({"op": "text", "p": f"{b.id}/9", "paras": [[["아주 긴 글입니다 " * 20, "0"]]]})
    now = sum(E.look.lay.rows(E.blocks[i].el.find(f"{HP}run/{HP}tbl")))
    E.pages()
    assert now > was + 5000 and E.spots[i].lines[0].h == now


def test_screen_lines(tmp_path):
    """화면의 줄 = 계산한 줄, 읽을 글은 그대로"""
    s = "평소보다 긴 글을 넣어 여러 줄이 되게 합니다. " * 6
    E = Edit(write(tmp_path / "a.hwpx", para(), para(s), para(inner=table([["가", "나"]], [9000, 9000]))))
    h = etree.HTML(E.view()["html"][2])
    L = h.findall(".//span[@class='ln']")
    assert len(L) == len(E.spots[1].lines) > 2 and "".join(h.itertext()) == s


def test_equation():
    assert mathml("V _{s} = {A _{v} f} over {s}").count("<mfrac>") == 1
    assert "≤" in mathml("a LEQ b") and "<msqrt>" in mathml("sqrt {E} over {F}") and "&lt;" in mathml("a<b")
    for s in ("", "{", "}", "LEFT (", "over", "a over", "_ ^", "cases {a # b", None):                       # 덜 쓴 수식도 멈추지 않음
        etree.fromstring(mathml(s).replace("=normal", '="normal"').replace("=false", '="false"').replace("=0", '="0"'))
