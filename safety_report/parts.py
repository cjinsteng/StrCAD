# -*- coding: utf-8 -*-
"""보고서를 이루는 파일 목록 (본보고서 · 부록).  처음 목록의 이름 · 차례를 바꿀 때 여기만 고침

(번호, 묶음, 이름, 편)   번호 = 파일 이름 맨 앞의 번호.  편 = 쪽 번호가 이어지는 묶음 ("Ⅰ" · "Ⅱ" · "")
건물마다 더하고 뺀 목록은 <report/건물>/list.json 에 있고(plan.py), 그것을 읽은 것이 Parts.   Part.id = 바뀌지 않는 이름(폴더 이름), Part.no = 보이는 번호
"""
import re
from typing import NamedTuple

MAIN, APP = "본보고서", "부록"
PARTS = [
    ("00-1", MAIN, "표지", ""), ("00-2", MAIN, "제출문", ""), ("01-1", MAIN, "참여기술자 명단", ""), ("01-2", MAIN, "시설물 위치도 및 전경사진", ""),
    ("01-3", MAIN, "진단 결과표", ""), ("02-1", MAIN, "요약문", ""), ("02-2", MAIN, "목차", ""), ("03", MAIN, "제1편 일반사항", "Ⅰ"),
    ("04", MAIN, "제2편 1장. 시설물 개요", "Ⅱ"), ("05", MAIN, "제2편 2장. 기초자료 조사", "Ⅱ"), ("06", MAIN, "제2편 3장. 외관조사", "Ⅱ"),
    ("07", MAIN, "제2편 4장. 재료시험 및 측정", "Ⅱ"), ("08", MAIN, "제2편 5장. 구조안전성 검토 및 내진성능평가", "Ⅱ"),
    ("09", MAIN, "제2편 6장. 상태, 안전성 평가 및 종합평가", "Ⅱ"), ("10", MAIN, "제2편 7장. 보수, 보강 방안", "Ⅱ"), ("11", MAIN, "제2편 8장. 종합결론", "Ⅱ"),
    ("부록 0", APP, "표지 및 간지", ""), ("부록 1", APP, "과업지시서", ""), ("부록 2-1", APP, "사전검토보고서", ""), ("부록 2-2", APP, "과업수행계획서", ""),
    ("부록 3-1", APP, "손상현황표", ""), ("부록 3-2", APP, "손상 위치도", ""), ("부록 4", APP, "현장조사 사진첩", ""), ("부록 5-1", APP, "장비조사위치도", ""),
    ("부록 5-2-1", APP, "콘크리트 압축강도(슈미트해머) 조사자료", ""), ("부록 5-2-2", APP, "콘크리트 압축강도(초음파) 조사자료", ""),
    ("부록 5-2-3", APP, "콘크리트 압축강도(코어) 조사자료", ""), ("부록 5-3", APP, "철근배근상태 조사자료", ""), ("부록 5-4", APP, "염화물 함유량 조사자료", ""),
    ("부록 6", APP, "구조해석 DATA", ""), ("부록 7", APP, "건축물 평가결과", ""), ("부록 8", APP, "보수공사 개략공사비", ""),
    ("부록 9-1", APP, "건축물 관리대장", ""), ("부록 9-2", APP, "시설물 관리대장", ""),
]


class Part(NamedTuple):
    id: str
    kind: str
    name: str
    part: str
    no: str


def _plain(s):
    return re.sub(r"[\s.,·ㆍ⋅()_-]", "", s)


class Parts:
    def __init__(self, L):
        self.L = [Part(*p[:4], p[4] if len(p) > 4 else p[0]) for p in L]
        self.IDS, self.BY = [p.id for p in self.L], {p.id: p for p in self.L}

    def label(self, k):
        """화면에 보이는 이름"""
        p = self.BY.get(k)
        return "" if p is None else f"{p.no}. {p.name}" if p.kind == APP else p.name

    def chap(self, k):
        """제2편의 몇 장인가 (아니면 0)"""
        m = re.match(r"제2편\s*(\d+)장", self.BY[k].name) if k in self.BY and self.BY[k].part == "Ⅱ" else None
        return int(m[1]) if m else 0

    def match(self, name):
        """파일 이름 → 번호 (모르면 None).  맨 앞 번호를 먼저 보고, 없으면 이름으로 찾음"""
        s = re.sub(r"^v\d+_", "", name.rsplit(".", 1)[0]).strip()
        m = re.match(r"(부록\s*)?(\d+(?:-\d+)*)(?:\.\d+)?(?=[.\s_(])", s)
        if m:
            no = ("부록 " if m[1] else "") + m[2]
            k = next((p.id for p in self.L if p.no == no), None)
            if k:
                return k
        hits = [p for p in self.L if _plain(p.name) in _plain(s) and (p.kind == APP) == s.startswith("부록")]
        return max(hits, key=lambda p: len(p.name)).id if hits else None


FIRST = Parts(PARTS)
match, label = FIRST.match, FIRST.label
