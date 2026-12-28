"""시험: 저장소 맨 위에서  python -m pytest safety_report/tests

작은 한글(.hwpx) 파일을 만들어 씀. 진짜 보고서는 용역 내용이라 저장소에 두지 않음"""
import os
import re
import sys
import zipfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [ROOT, os.path.join(ROOT, "strcad_cad_analysis")]

NS = " ".join(f'xmlns:{k}="http://www.hancom.co.kr/hwpml/2011/{v}"' for k, v in (("hp", "paragraph"), ("hs", "section"), ("hc", "core"), ("hh", "head")))
LINE = "".join(f'<hh:{k}Border type="SOLID" width="0.12 mm" color="#000000"/>' for k in ("left", "right", "top", "bottom"))
HEAD = (f'<hh:head {NS}><hh:refList><hh:borderFills itemCnt="2"><hh:borderFill id="1">{LINE}</hh:borderFill><hh:borderFill id="2">{LINE}</hh:borderFill></hh:borderFills>'
        '<hh:charProperties itemCnt="1"><hh:charPr id="0" height="1000"><hh:ratio hangul="100"/><hh:spacing hangul="0"/><hh:offset hangul="0"/><hh:underline type="NONE" shape="SOLID" color="#000000"/></hh:charPr></hh:charProperties>'
        '<hh:paraProperties itemCnt="1"><hh:paraPr id="0"><hh:align horizontal="JUSTIFY" vertical="BASELINE"/><hh:margin><hc:intent value="0"/><hc:left value="0"/><hc:right value="0"/><hc:prev value="0"/><hc:next value="0"/></hh:margin>'
        '<hh:lineSpacing type="PERCENT" value="160"/></hh:paraPr></hh:paraProperties></hh:refList></hh:head>')
PAGE = '<hp:secPr><hp:pagePr landscape="WIDELY" width="59528" height="84188"><hp:margin header="2834" footer="2836" left="6236" right="6236" top="4252" bottom="4252"/></hp:pagePr></hp:secPr>'
HIGH = 70014                                                          # 본문 높이


def seg(y, h=1000):
    return f'<hp:linesegarray><hp:lineseg textpos="0" vertpos="{y}" vertsize="{h}" spacing="600"/></hp:linesegarray>' if y is not None else ""


def para(s="", y=None, cut=0, inner="", h=1000):
    return f'<hp:p id="0" paraPrIDRef="0" styleIDRef="0" pageBreak="{cut}"><hp:run charPrIDRef="0">{inner}<hp:t>{s}</hp:t></hp:run>{seg(y, h)}</hp:p>'


def num(n):
    return f'<hp:ctrl><hp:newNum num="{n}" numType="PAGE"/></hp:ctrl>'


def head(*L):
    return f'<hp:ctrl><hp:header><hp:subList>{"".join(para(s) for s in L)}</hp:subList></hp:header></hp:ctrl>'


def table(rows, wide, high=2600):
    """rows = [[(글, 가로 칸, 세로 칸) 또는 글 또는 None(합쳐진 자리)]]"""
    out = []
    for r, row in enumerate(rows):
        t = ""
        for c, x in enumerate(row):
            if x is not None:
                s, cs, rs = x if isinstance(x, tuple) else (x, 1, 1)
                t += (f'<hp:tc borderFillIDRef="{1 + (r == 1)}"><hp:subList>{"".join(para(q, 0) for q in s.split(chr(10)))}</hp:subList><hp:cellAddr colAddr="{c}" rowAddr="{r}"/><hp:cellSpan colSpan="{cs}" rowSpan="{rs}"/>'
                      f'<hp:cellSz width="{sum(wide[c:c + cs])}" height="{high * rs}"/><hp:cellMargin left="141" right="141" top="141" bottom="141"/></hp:tc>')
        out.append(f"<hp:tr>{t}</hp:tr>")
    return (f'<hp:tbl id="{100 + len(rows)}" rowCnt="{len(rows)}" colCnt="{len(wide)}" pageBreak="NONE"><hp:sz width="{sum(wide)}" height="{high * len(rows)}"/><hp:pos treatAsChar="1"/>'
            f'<hp:outMargin left="0" right="0" top="0" bottom="0"/>{"".join(out)}</hp:tbl>')


def write(path, *body):
    """첫 문단 앞에 쪽 설정을 넣어 .hwpx 로"""
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/hwp+zip")
        z.writestr("Contents/header.xml", HEAD)
        z.writestr("Contents/section0.xml", f'<hs:sec {NS}>{body[0].replace("<hp:t>", PAGE + "<hp:t>", 1)}{"".join(body[1:])}</hs:sec>', zipfile.ZIP_DEFLATED)
        z.writestr("Preview/PrvText.txt", "")
    return str(path)


W1, W2 = [2400, 3500, 15000, 8900, 4400, 2500, 4200, 5600], [3500, 15000, 8900, 4400, 2500, 4200, 5000, 3500, 3000]
WORKS = [("지하\n1층", "바닥 균열", "충전공법", "10.00", "m", "1,000", "10,000", "1순위", "1~2년 이내"), ("지하\n1층", "천장 누수", "습식주입", "2.50", "m", "3,000", "7,500", "2순위", "3~5년 이내"),
         ("지상층", "방수층 열화", "방수층 재시공", "4.00", "㎡", "20,000", "80,000", "3순위", "유지관리\n보수 시")]


def ch7(path, start=133, works=WORKS, net="97,500", total="150,000", more=0):
    """작은 7장. more = 늘어난 쪽 수"""
    def group(i, w):
        n = sum(x[0] == w[0] for x in works)
        return (w[0], 1, n) if not i or works[i - 1][0] != w[0] else None
    A = [[("구분", 2, 1), None, "손상", "공법", "물량", "단위", "순위", "시기"]] + [
        [("보수", 1, len(works)) if not i else None, group(i, w), *w[1:5], w[7], w[8]] for i, w in enumerate(works)] + [[("※ 1순위 : 단기", 8, 1)] + [None] * 7]
    B = [["구분", "손상", "공법", "물량", "단위", "단가", "금액", "순위", "시기"]] + [[group(i, w), *w[1:9]] for i, w in enumerate(works)] + [
        [("순 공사비", 5, 1), *[None] * 4, (net, 4, 1), *[None] * 3], [("전체 개략공사비(원가계산 후)", 5, 1), *[None] * 4, (total, 4, 1), *[None] * 3], [("※ 참고용", 9, 1), *[None] * 8]]
    return write(path, para(inner=head("2026년 가나주차장 정밀안전진단 용역", "&lt;제Ⅱ편 정밀안전진단 결과&gt;") + num(start), y=0), para("7.1 보수ㆍ보강 방안", 2000), para("7.2 주요 유지관리 사항", 4000),
                 para(cut=1, y=0), para("제 7 장  보수ㆍ보강 방안", 0, 1), para("7.1 보수ㆍ보강 방안", 3000), para("가나주차장의 보수 방안은 다음과 같다.", 6000),
                 para("&lt;표 7.1&gt; 보수 방안", 8000), para(inner=table(A, W1), y=9600, h=13000), para("&lt;표 7.2&gt; 개략공사비", 0, 1), para(inner=table(B, W2), y=1600, h=18200),
                 *[para("덧붙인 쪽", 0, 1) for _ in range(more)],
                 para("7.2 주요 유지관리 사항", 0, 1), para("(1) 균열의 진전을 확인한다.", 2000), para("(2) 누수를 확인한다.", 4000), para("(3) 주요 감시대상 부재", 6000), para(" • 지하1층 바닥", 8000), para(" • 지붕 방수층", 10000))


def ch8(path, start=139, cost="15만원", header="&lt;제Ⅱ편 정밀안전진단 결과&gt;"):
    return write(path, para(inner=head("2026년 가나주차장 정밀안전진단 용역", header) + num(start), y=0), para("8.1 주요 결과", 2000), para(cut=1, y=0), para("제 8 장  종합결론", 0, 1), para("8.1 주요 결과", 3000),
                 para(f"개략공사비는 약 0억 {cost}으로 산정되었다. 약 30년 경과", 5000))


def toc(path, *L):
    return write(path, para("목 차", 0), *[para(s, 2000 * (i + 1)) for i, s in enumerate(L)])


@pytest.fixture()
def book(tmp_path):
    from safety_report.book import Book
    return Book(str(tmp_path / "data"), "c1", "2026년 가나주차장 정밀안전진단 용역", "가나주차장", "김진단", work=str(tmp_path / "work"))


def seen(q):
    """AI 가 지금까지 받은 보고서 글"""
    return "\n".join(c["text"] for m in q["messages"] if m["role"] == "user" for c in m["content"] if c["type"] == "text")


def tag(q, w):
    """AI 가 받은 글에서 w 가 든 자리의 번호"""
    return re.findall(r"\[(T\d+)\] [^|\n]*" + re.escape(w), seen(q))[-1]


@pytest.fixture()
def fake(tmp_path, monkeypatch):
    """fake(장 편집, 답들) → 가짜 AI 서버를 붙임"""
    pytest.importorskip("anthropic")
    from inspection_report import ai
    from inspection_report.tests.fake_ai import FakeAI
    monkeypatch.setattr(ai, "SETTINGS", str(tmp_path / "set.json"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    def go(D, answers):
        f = FakeAI()
        f.answers, D.ai.make = answers, f.client
        for k, q in (("use", {"e": "key"}), ("key", {"key": "sk-ant-abc"}), ("agree", {})):
            D.ai.call(k, q)
        return f
    return go
