# -*- coding: utf-8 -*-
"""정기점검 최종보고서의 글 — 평가에서 저절로 만들어지는 조사 결과 · 결론, 빠진 것 찾기, 보고서에 넣을 내용 모으기

R = draft.Report (R.d = 저장되는 내용).  직접 고친 글(my · con)이 있으면 그것을, 없으면 자동 글을 씀.
자동 글은 어플 mobile/modules/insp/photo.js 의 auto() · conAuto() 와 같은 규칙 (tests/test_same_as_app.py)
"""
import os
import re

from . import edit
from .report import BLANK, build, paper

RATES = ("양호", "보완", "해당 없음")
ORG = (("org", "점검기관 이름"), ("orgNo", "점검기관 등록번호"), ("orgAddr", "점검기관 주소"), ("ceo", "대표자"), ("licLead", "책임기술자 자격"), ("licAu", "작성자 자격"))


def auto(R, c):
    """조사 결과: 양호 · 해당 없음 = 정해진 글, 보완 = 적은 내용 + '보완이 필요함'"""
    r, n = R.d["rate"].get(c["id"]) or "", str(R.d["note"].get(c["id"]) or "").strip()
    if not r:
        return ""
    if r != "보완" or not n:
        return c["say"][r]
    return n if re.search("보완|필요", n) else re.sub(r"[.\s]+$", "", n) + ". 보완이 필요함"


def text(R, c):
    my = R.d["my"].get(c["id"])
    return auto(R, c) if my is None else my


def con_name(R, k):
    return {"all": "종합결론", "care": "특별히 관리할 사항"}.get(k) or next(s["n"] for s in R.d["secs"] if s["id"] == k) + " 결론"


def con_auto(R, k):
    """결론: k = 표 id · all 종합결론 · care 특별히 관리할 사항"""
    d = R.d
    if k == "care":
        return "\n".join(d["form"]["care"])
    sec = any(s["id"] == k for s in d["secs"])
    L = [c for c in d["checks"] if c["sec"] == k] if sec else d["checks"]
    g, b, n = ([c for c in L if d["rate"].get(c["id"]) == r] for r in RATES)
    un, o = len(L) - len(g) - len(b) - len(n), []

    def nm(a):
        return ", ".join(c["n"] for c in a)
    if un == len(L):
        return ""
    if not sec:
        rep = d["report"]
        parts = [f"{len(g)}개가 양호" if g else "", f"{len(b)}개는 보완이 필요" if b else "", f"{len(n)}개는 이번 점검에 해당하지 않음" if n else ""]
        o.append(f"{rep['obj']}의 {rep['r'] or '이번'} 점검 결과, {len(L)}개 항목 가운데 {', '.join(p for p in parts if p)}한 것으로 조사되었습니다.".replace("않음한", "않는", 1))
        o.append(f"보완이 필요한 항목은 {nm(b)}입니다. 조치하고 확인한 뒤 작업을 진행해야 합니다." if b else "" if un else "전반적으로 양호하므로 지금의 안전관리 상태를 유지하기 바랍니다.")
    else:
        if g:
            o.append(f"{len(L)}개 항목 모두 양호한 것으로 조사되었습니다." if len(g) == len(L) else f"{nm(g)} 항목은 양호한 것으로 조사되었습니다.")
        for c in b:
            say = c["say"]["보완"]
            why = re.sub(r"[.\s]*(보완이 필요함)?[.\s]*$", "", (d["my"].get(c["id"]) or d["note"].get(c["id"]) or say).strip(), count=1) or say
            s = f"{c['n']} 항목은 보완이 필요합니다({why.replace(chr(10), ' ')}). {c['fix']}해야 합니다."
            o.append(re.sub("(함|음|갖춤|알림)해야", lambda m: {"갖춤": "갖춰야", "알림": "알려야"}.get(m[1], m[1]), s, count=1))
        if n:
            o.append(f"{nm(n)} 항목은 이번 점검에 해당하지 않습니다.")
    if un:
        o.append(f"아직 평가하지 않은 항목이 {un}개 있습니다.")
    return "\n".join(x for x in o if x)


def con(R, k):
    v = R.d["con"].get(k)
    return con_auto(R, k) if v is None else v


def shots(R, cid):
    """이 항목의 사진 (맨 앞 = 대표사진). 따로 넣은 것이 없으면 '지난 보완' 칸에 넣은 조치 뒤 사진"""
    return R.d["put"].get(cid) or R.d["put"].get("old-" + cid) or []


def info_groups(R):
    """입력칸으로도 고치는 정보 [(묶음 이름, [(자료 b, 화면 글)])]"""
    must, meas = info_fields(R)
    return [("i:info", [("i:date", "제출일"), ("r:site", "용역(현장) 이름"), ("r:con", "시공자"), ("r:obj", "점검 대상"), ("r:r", "회차"), ("r:act", "점검일")] + [("i:" + k, t) for k, t in must[1:] + meas]),
            ("i:org", [("r:org", ORG[0][1])] + [("i:" + k, t) for k, t in ORG[1:4]]), ("i:men", [("r:lead", "책임기술자"), ("i:licLead", "책임기술자 자격")])]


def data(R):
    """보고서에 넣을 내용 → report.build()"""
    d, pic = R.d, R.pic
    rep = d["report"]
    C = [{"id": c["id"], "no": c["no"], "n": c["n"], "sec": c["sec"], "fix": d["fixes"].get(c["id"]) or c["fix"], "rate": d["rate"].get(c["id"]) or "", "text": text(R, c),
          "ph": [] if d["rate"].get(c["id"]) == "해당 없음" else [p for p in map(pic, shots(R, c["id"])) if p]} for c in d["checks"]]

    def first(k):
        L = d["put"].get(k)
        return pic(L[0]) if L else None
    prev = d.get("prev")
    if prev and prev["list"]:
        prev = {"r": prev["r"], "act": prev["act"], "list": [{"id": "old-" + o["id"], "n": o["n"], "was": o["was"], "fix": o["fix"], "before": pic(o["before"]),
                                                               "after": first("old-" + o["id"]) or first(o["id"])} for o in prev["list"]]}
    refs, atts = [], []
    for r in d["refs"]:
        n = sum(len(f["pages"]) for f in r["files"])
        refs.append({"n": r["n"], "mark": r.get("mark") or (f"붙임 ({n}쪽)" if n else "")})
        for i, f in enumerate(r["files"]):
            L = [p for p in map(pic, f["pages"]) if p]
            if L:
                atts.append((f"붙임 {len(atts) + 1}. {r['n']}", L))
    return {"F": d["form"], "secs": [dict(s, items=[c for c in C if c["sec"] == s["id"]]) for s in d["secs"]], "checks": C, "con_": lambda k: con(R, k), "inf": d["inf"],
            "site": rep["site"], "con": rep["con"], "obj": rep["obj"], "r": rep["r"], "when": rep["when"], "act": rep["act"], "org": rep["org"], "lead": rep["lead"], "men": rep["men"],
            "map": first("x-map"), "view": first("x-view"), "prev": prev or None, "sheet_v": d["sheets"], "refs": refs, "atts": atts,
            "caps": d["ed"]["p"], "edit": lambda B, TOC: edit.overlay(R, B, TOC), "pg": paper(d["ed"].get("g")), "toc": lambda rows, TOC: edit.toc_own(R, rows, TOC),
            "act_x": {k: dict(v, before=pic(v.get("before")), after=pic(v.get("after"))) for k, v in d["acts"].items()}}


def model(R):
    return build(data(R))


# ------------------------------------------------------------------ 빠진 것
def info_fields(R):
    """보고서 정보 칸 [(이름, 화면 글)] — 측정값(meas)은 비워도 되는 칸"""
    F = R.d["form"]
    return [("date", "제출일"), ("addr", "공사 위치"), ("client", "발주자"), ("term", "공사 기간")] + [tuple(x[:2]) for x in F["spec"]], [tuple(x[:2]) for x in F["meas"]]


def missing(R):
    """보고서를 내기 전에 채울 것 [(누르면 갈 곳, 글)].  갈 곳 = 항목 id · i:info · i:org · i:men · a:항목 …"""
    d, o = R.d, []
    rep, inf = d["report"], d["inf"]

    def blank(v):
        return not str(v or "").strip() or BLANK in str(v)
    for k, n in (("site", "용역(현장) 이름"), ("con", "시공자"), ("act", "점검일")):
        if blank(rep[k]):
            o.append(("i:info", n))
    o += [("i:info", n) for k, n in info_fields(R)[0] if blank(inf.get(k))]
    if inf.get("date") and rep["act"] and inf["date"] < rep["act"]:
        o.append(("i:info", "제출일이 점검일보다 빠름"))
    if blank(rep["org"]):
        o.append(("i:org", "점검기관 이름"))
    o += [("i:org", n) for k, n in ORG[1:4] if blank(inf.get(k))]
    if blank(rep["lead"]):
        o.append(("i:men", "책임기술자 이름"))
    if blank(inf.get("licLead")):
        o.append(("i:men", "책임기술자 자격"))
    if not rep["men"]:
        o.append(("i:men", "참여기술자"))
    for i, m in enumerate(rep["men"]):
        if blank(m["n"]):
            o.append(("i:men", "참여기술자 이름"))
        if blank(m.get("lic") or ("" if i else inf.get("licAu"))):
            o.append(("i:men", f"{m['n'] or '참여기술자'} 자격"))
    for k, n in (("x-map", "위치도"), ("x-view", "전경사진")):
        if not d["put"].get(k):
            o.append((k, n))
    if d.get("prev"):
        o += [("old-" + x["id"], f"지난 보완 '{x['n']}' 조치 확인") for x in d["prev"]["list"] if not x["fix"]]
    for c in d["checks"]:
        r = d["rate"].get(c["id"])
        if not r:
            o.append((c["id"], f"{c['no']}. {c['n']} 평가"))
        elif not text(R, c).strip():
            o.append((c["id"], f"{c['no']}. {c['n']} 조사 결과"))
        if r != "해당 없음" and not shots(R, c["id"]):
            o.append((c["id"], f"{c['no']}. {c['n']} 사진"))
    for sid, name, _ in d["form"]["sheets"]:
        if d["rate"].get(sid) != "해당 없음" and not any(any(str(v).strip() for v in row) for row in d["sheets"].get(name) or []):
            o.append(("i:sheet", f"{name} 측정값"))
    for i, k in enumerate([s["id"] for s in d["secs"]] + ["all"]):
        if d["con"].get(k) is not None and not d["con"][k].strip():
            o.append(("c:" + k, con_name(R, k)))
    # 사진 파일이 없어진 것
    lost = {f for L in d["put"].values() for f in L if not os.path.exists(R.file(f))}
    if lost:
        o.append(("", f"사진 파일 {len(lost)}개를 찾을 수 없음"))
    return o
