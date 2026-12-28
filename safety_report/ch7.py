# -*- coding: utf-8 -*-
"""제2편 7장 보수ㆍ보강 방안

자료 = {"용역명", "시설물", "works": [손상 한 줄], "total": 원가계산 후 개략공사비, "net": 표에 적힌 순 공사비(읽을 때만), "care": [유지관리 사항], "watch": [주요 감시대상]}
손상 한 줄 = {"part": 보수 | 보강, "group": 구분(줄 바꿈 그대로), "damage": 손상, "method": 공법, "qty": 물량, "unit": 단위, "price": 단가, "amount": 금액, "rank": 1 | 2 | 3 | None}
  amount 를 비우면 물량 × 단가(원 아래 버림)
read(doc)            완성된 7장 → 자료          make_template(doc, 자료)  완성된 7장 → 틀
fill(doc, 자료)      틀 → 7장                  off(줄)                  금액이 틀린 줄의 맞는 금액
"""
import math
import re

from .hwpx_tpl import HP, TplError, own_text, set_text

T1, T2 = "<표 7.1>", "<표 7.2>"
WHEN = {1: "1~2년 이내", 2: "3~5년 이내", 3: "유지관리\n보수 시", None: "-"}            # 우선순위 → 보수시기
CARE, WATCH = re.compile(r"^\((\d+)\)\s*(.+)"), re.compile(r"^\s*•\s*(.+)")


def _num(s):
    s = re.sub(r"[,\s]", "", s)
    return float(s) if re.fullmatch(r"-?\d+(\.\d+)?", s) else None


def won(v):
    return "-" if v is None else f"{v:,.0f}"


def amount(w):
    if w.get("amount") is not None:
        return w["amount"]
    return None if w.get("price") is None else math.floor(round(w["qty"] * w["price"], 4))


def net(d):
    return sum(amount(w) or 0 for w in d["works"])


def _rank(s):
    m = re.match(r"(\d)순위", s)
    return int(m[1]) if m else None


def _flat(s):
    return re.sub(r"\s", "", s)


def _tail(doc):
    """7.2 주요 유지관리 사항의 문단들"""
    for sec in doc.secs.values():
        L = sec.findall(f"{HP}p")
        at = [i for i, p in enumerate(L) if re.match(r"7\.2\s", own_text(p))]
        if at:
            return L[at[-1] + 1:]                                  # 앞의 것은 장 표지의 차례
    raise TplError("틀에서 7.2 주요 유지관리 사항을 찾지 못했습니다")


# ------------------------------------------------------------------ 읽기
def read(doc, names=None):
    A, B = doc.rows(T1), doc.rows(T2)
    if len(A) != len(B):
        raise TplError(f"{T1} 은 {len(A)}줄, {T2} 는 {len(B)}줄로 서로 다릅니다")
    works = []
    for i, (a, b) in enumerate(zip(A, B)):
        if (_flat(a[2]), _flat(a[3]), a[4], a[5]) != (_flat(b[1]), _flat(b[2]), b[3], b[4]):
            raise TplError(f"{i + 1}번째 줄이 {T1} 과 {T2} 에서 서로 다릅니다: {_flat(a[2])}")
        works.append({"part": _flat(a[0]), "group": b[0], "damage": a[2], "method": a[3], "qty": _num(a[4]), "unit": a[5],
                      "price": _num(b[5]), "amount": _num(b[6]), "rank": _rank(a[6])})
    foot = doc.parts(T2)[-1].foot
    care, watch = [], []
    for p in _tail(doc):
        s = own_text(p)
        m, w = CARE.match(s), WATCH.match(s)
        if w:
            watch.append(w[1])
        elif m:
            care.append(m[2])
    if watch:
        care.pop()                                                 # 마지막 번호는 감시대상의 제목
    total = _num("".join(own_text(p) for p in foot[1][1].iter(f"{HP}p")))
    s = _num("".join(own_text(p) for p in foot[0][1].iter(f"{HP}p")))
    return dict(names or {}, works=works, net=s, total=total, care=care, watch=watch)


def off(w):
    """금액이 물량 × 단가와 다르면 맞는 금액, 같으면 None.  물량은 둘째 자리까지만 적히므로 그만큼의 차이는 같은 것으로 봄"""
    if None in (w.get("price"), w.get("amount"), w.get("qty")):
        return None
    v = w["qty"] * w["price"]
    return None if abs(v - w["amount"]) <= 3 + w["price"] * 0.0051 else math.floor(v)


# ------------------------------------------------------------------ 틀 만들기 · 채우기
def make_template(doc, d):
    """용역마다 달라지는 글을 {{이름}} 으로 바꿈. 표의 줄은 모양을 본뜨는 데 쓰므로 그대로 둠"""
    doc.moved = True
    names = sorted(((d[k], k) for k in ("용역명", "시설물") if d.get(k)), key=lambda x: -len(x[0]))
    care = watch = False
    for p in _tail(doc):
        s = own_text(p)
        if WATCH.match(s):
            if watch:
                p.getparent().remove(p)
            else:
                set_text(p, s[:s.index("•") + 1] + " {{감시대상}}")
            watch = True
        elif CARE.match(s):
            m = CARE.match(s)
            if d["watch"] and int(m[1]) == len(d["care"]) + 1:
                set_text(p, "({{감시번호}}) " + m[2])
            elif care:
                p.getparent().remove(p)
            else:
                set_text(p, "({{#}}) {{유지관리}}")
                care = True
    for sec in doc.secs.values():
        for p in sec.iter(f"{HP}p"):
            s = t = own_text(p)
            for v, k in names:
                t = t.replace(v, "{{" + k + "}}")
            if t != s:
                set_text(p, t)


def fill(doc, d):
    """→ {표 이름: 쪽 수}"""
    doc.put({"용역명": d["용역명"], "시설물": d["시설물"], "유지관리": d["care"], "감시대상": d["watch"], "감시번호": len(d["care"]) + 1})
    W = d["works"]

    def rank(w):
        return f"{w['rank']}순위" if w["rank"] else "-"
    A = [[w["part"], w["group"], w["damage"], w["method"], f"{w['qty']:,.2f}", w["unit"], rank(w), WHEN[w["rank"]]] for w in W]
    B = [[w["group"], w["damage"], w["method"], f"{w['qty']:,.2f}", w["unit"], won(w["price"]), won(amount(w)), rank(w), WHEN[w["rank"]].replace("년 ", "년\n")] for w in W]
    foot = [[None, won(net(d))], [None, won(d["total"])]]
    return {T1: doc.fill(T1, A, merge=(0, 1)), T2: doc.fill(T2, B, merge=(0,), tail=foot)}
