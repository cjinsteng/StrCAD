# -*- coding: utf-8 -*-
"""참고 계산서(이전에 낸 구조계산서 PDF) 읽기

도면 · Midas 에서 얻지 못하는 칸을 참고 계산서의 같은 항목으로 채운다.
  · 1.1~1.3 의 층고 · 바닥구조 · 설계방법 · 참고기준
  · 1.7.1 중력하중표 (실별 고정하중 · 활하중 · 계수하중)
  · 1.7.4 설하중 계수
넣은 값마다 "참고 계산서 몇 쪽 어떤 줄"을 근거로 남기고, 이 프로젝트에 맞는지 확인하라고 적는다.
"""
import os
import re

from .sources import Proposal

try:
    import fitz
except ImportError:  # pragma: no cover
    fitz = None

CHECK = "참고 계산서 값 — 이 프로젝트에 맞는지 확인"


def _rows(page, tol=3.5):
    """같은 높이(±tol)의 글을 왼쪽부터 이어 붙인 줄 목록 [(y, x0, 글)]"""
    ws = sorted(page.get_text("words"), key=lambda w: (w[1] + w[3]) / 2)
    groups = []
    for w in ws:
        y = (w[1] + w[3]) / 2
        if groups and abs(groups[-1][0] - y) <= tol:
            g = groups[-1]
            g[1].append(w)
            g[0] = sum((x[1] + x[3]) / 2 for x in g[1]) / len(g[1])
        else:
            groups.append([y, [w]])
    out = []
    for y, g in groups:
        g.sort(key=lambda w: w[0])
        out.append((y, g[0][0], " ".join(w[4] for w in g)))
    return out


def _tidy(s):
    s = re.sub(r"\s+([)\],.])", r"\1", s)
    s = re.sub(r"([(\[])\s+", r"\1", s)
    s = re.sub(r"(\d)\s+층", r"\1층", s)
    return re.sub(r"\s{2,}", " ", s).strip()


_KV = [
    (r"^층\s*고\s+(.+)$", "story_h"),
    (r"^바닥구조\s*시스템\s+(.+)$", "floor_sys"),
    (r"^참고기준\s+(.+)$", "refs"),
]


def _snow(rows):
    out = {}
    txt = [t for _, _, t in rows]
    for i, t in enumerate(txt):
        for pat, key in ((r"기본지상설하중", "snow_sg"), (r"기본지붕설하중계수", "snow_cb"), (r"노출계수", "snow_ce"),
                         (r"온도계수", "snow_ct"), (r"중요도계수\s*\(Is\)", "snow_is")):
            if re.search(pat, t) and key not in out:
                rest = re.sub(r"^.*?\)\s*", "", t) if ")" in t else ""
                cand = rest if re.search(r"\d", rest) else (txt[i + 1] if i + 1 < len(txt) else "")
                m = re.search(r"\d+(?:\.\d+)?", cand)
                if m:
                    out[key] = (m.group(0), t + (" / " + cand if cand != rest else ""))
    return out


def _gravity(rows):
    """C.S 하중표 형식: 번호 + 실명 → 고정하중 층들 → 소계 → 활하중 → total"""
    out, cur, group = [], None, ""
    num = r"\d+(?:\.\d+)?"
    for _, x, t in rows:
        if re.fullmatch(r"<.+>", t.strip()):
            group = t.strip("<> ")
            continue
        m = re.match(r"^(\d{1,2})\s+([^\d].*)$", t)
        if m and not re.search(num + r"\s*$", m.group(2)):
            cur = {"name": m.group(2).strip(), "group": group, "layers": []}
            continue
        if not cur:
            continue
        if t.startswith("소계"):
            v = re.findall(num, t)
            cur["D"] = v[0] if v else ""
        elif t.startswith("활하중"):
            v = re.findall(num, t)
            cur["L"] = v[0] if v else ""
        elif t.lower().startswith("total"):
            v = re.findall(num, t)
            cur["F"] = v[-1] if len(v) >= 2 else ""
            out.append(cur)
            cur = None
        elif t.startswith("고정하중"):
            continue
        else:
            m = re.match(r"^([^\d].*?)\s+((?:" + num + r"\s*){1,3})$", t)
            if m:
                parts = m.group(2).split()
                thick = parts[0] if len(parts) == 3 else ""
                cur["layers"].append(m.group(1).strip() + (f" {thick}" if thick else ""))
    return out


def analyze(path, log=None):
    """참고 계산서 PDF → (Proposal 목록, 메시지 목록)"""
    if fitz is None:
        return [], ["PyMuPDF(fitz)가 없어 PDF를 읽지 못합니다"]
    name = os.path.basename(path)
    props, got, grav, grav_pages = [], set(), [], []
    with fitz.open(path) as pdf:
        for i, page in enumerate(pdf):
            rows = _rows(page)
            if not rows:
                continue
            ref = f"{name} {i + 1}쪽"
            for _, _, t in rows:
                for pat, key in _KV:
                    m = re.match(pat, t)
                    if m and key not in got:
                        got.add(key)
                        props.append(Proposal(key, _tidy(m.group(1)), path, f"{ref} '{_tidy(t)}' — {CHECK}"))
            txt = " ".join(t for _, _, t in rows)
            if "설하중" in txt and "기본지상설하중" in txt:
                for key, (v, line) in _snow(rows).items():
                    if key not in got:
                        got.add(key)
                        props.append(Proposal(key, v, path, f"{ref} '{_tidy(line)}' — {CHECK}"))
            if "고정하중" in txt and "소계" in txt and "활하중" in txt:
                g = _gravity(rows)
                if g:
                    grav += g
                    grav_pages.append(i + 1)
    if grav:
        tbl = []
        for r in grav:
            nm = r["name"] + (f" ({r['group']})" if r["group"] and r["group"] not in ("기준층",) else "")
            try:
                f = f"{float(r.get('F', '')):.2f}"
            except ValueError:
                f = r.get("F", "")
            tbl.append([nm, ", ".join(r["layers"]), r.get("D", ""), r.get("L", ""), f])
        props.append(Proposal("gravity_tbl", tbl, path,
                              f"{name} {grav_pages[0]}~{grav_pages[-1]}쪽 하중표의 실명 · 마감층 · 소계 · 활하중 · total(1.2D+1.6L) — {CHECK}"))
    msgs = [f"{name}: 참고 계산서 — 항목 {len(got)}개 · 실별 하중 {len(grav)}개"]
    return props, msgs


def looks_like_report(path):
    """구조계산서 PDF 인지 (앞쪽에 '목 차' 와 '구조계획')"""
    if fitz is None or not path.lower().endswith(".pdf"):
        return False
    try:
        with fitz.open(path) as pdf:
            t = " ".join(pdf[i].get_text() for i in range(min(4, len(pdf))))
        t = re.sub(r"\s", "", t)
        return "목차" in t and ("구조계획" in t or "구조계산서" in t)
    except Exception:  # noqa: BLE001
        return False
