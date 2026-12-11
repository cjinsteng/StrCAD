# -*- coding: utf-8 -*-
"""구조도면 PDF 읽기

1) 도면 목록 : 각 쪽 오른쪽 아래 도면 표제란의 도면번호(S03-001)와 도면명
2) 구조일반사항 : '2.1 공사명 : …' 같은 항목, 동그라미 친 선택지(대상 / 대상아님), 재료 표
3) 부재 일람표 : 기둥 · 보 일람표의 부호 / 층 / 단면 / 배근
4) 도면 쪽 나누기 : 기둥 · 보 · 벽 · 슬래브 · 기초 · 계단 도면을 따로 PDF 로 만들어 3장 첨부 칸에 넣음

넣은 값마다 Proposal.note 에 "어느 도면 몇 쪽의 무슨 글에서 읽었는지"를 남긴다 (작성 근거).
"""
import os
import re

from .sources import Proposal

try:
    import fitz  # PyMuPDF
except ImportError:  # pragma: no cover
    fitz = None


# ── 기본 도구 ─────────────────────────────────────────────
def _segments(page, x_max=None, gap=18):
    """쪽의 글을 줄 단위 토막으로: [(x0, y0, x1, y1, 글)] — 같은 높이라도 멀리 떨어지면 다른 토막"""
    rows = {}
    for w in page.get_text("words"):
        if x_max and w[0] > x_max:
            continue
        rows.setdefault(round((w[1] + w[3]) / 2 / 2.5), []).append(w)
    out = []
    for k in sorted(rows):
        ws = sorted(rows[k], key=lambda w: w[0])
        cur = [ws[0]]
        for w in ws[1:]:
            if w[0] - cur[-1][2] > gap and not w[4].startswith(":"):
                out.append(cur)
                cur = [w]
            else:
                cur.append(w)
        out.append(cur)
    return [(s[0][0], min(w[1] for w in s), s[-1][2], max(w[3] for w in s), " ".join(w[4] for w in s)) for s in out]


def _circled(page):
    """동그라미(타원) 안에 든 글 → 고른 선택지"""
    words = page.get_text("words")
    got = []
    for dr in page.get_drawings():
        kinds = [i[0] for i in dr["items"]]
        r = dr["rect"]
        if kinds.count("c") >= 4 and 8 < r.width < 90 and 6 < r.height < 25:
            inside = [w[4] for w in words if fitz.Rect(w[:4]).intersects(r) and w[4] not in (":", "/")]
            if inside:
                got.append(((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2, " ".join(inside)))
    return got


def sheets(pdf, limit=None):
    """도면 목록 [(쪽번호 1~, 도면번호, 도면명)]"""
    out = []
    for i, p in enumerate(pdf):
        if limit and i >= limit:
            break
        w = p.rect.width
        ws = [x for x in p.get_text("words") if x[0] > w * 0.87 and x[1] > p.rect.height * 0.7]
        t = " ".join(x[4] for x in sorted(ws, key=lambda x: (round(x[1]), x[0])))
        no = re.search(r"\b([A-Z]\d{2}-\d{3})\b", t)
        nm = re.search(r"도\s*면\s*명\s+(.+?)\s+축\s*척", t)
        title = nm.group(1).strip() if nm else ""
        if not title:   # 표제란이 비어 있으면 쪽 왼쪽 위 '■ 제목'
            top = [s for s in _segments(p) if s[1] < p.rect.height * 0.08 and s[4].startswith("■")]
            title = top[0][4].lstrip("■ ").strip() if top else ""
        out.append((i + 1, no.group(1) if no else "", title))
    return out


def _ref(sh):
    pg, no, title = sh
    return f"{no + ' ' if no else ''}{title} ({pg}쪽)".strip()


# ── 구조일반사항 ──────────────────────────────────────────
# (찾을 글 → 칸, 값 다듬기)
_GEN = [
    (r"공\s*사\s*명", "=project_name"),
    (r"대\s*지\s*위\s*치", "site"),
    (r"규\s*모", "scale"),
    (r"용\s*도", "use"),
    (r"구\s*조\s*형\s*식", "struct_type"),
    (r"적\s*용\s*법\s*령", "law"),
    (r"적\s*용\s*규\s*칙", "rule"),
    (r"시\s*방\s*서", "specs"),
]
_WIND = [
    (r"설계기본풍속", "기본풍속(V0)"),
    (r"중요도계수\s*\(Iw\)", "중요도계수(Iw)"),
    (r"지표면조도", "지표면조도"),
    (r"지형계수", "지형계수(Kzt)"),
]
_SEIS = [
    (r"유효지반가속도", "seis_S"),
    (r"중요도계수\s*\(IE\)", "seis_ie"),
    (r"지반분류", "seis_site"),
    (r"\(SDS\)", "seis_sds"),
    (r"\(SD1\)", "seis_sd1"),
    (r"내진설계범주", "seis_cat"),
    (r"반응수정계수", "seis_r"),
    (r"시스템초과강도계수", "seis_omega"),
    (r"변위증폭계수", "seis_cd"),
]


def _val(seg_text, label):
    m = re.search(label + r"[^:]*:\s*(.+)$", seg_text)
    return m.group(1).strip() if m else None


def _fix_typo(s):
    return s.replace("철근콘트리트", "철근콘크리트")


def _general(pdf, sh, path):
    """구조일반사항 쪽 하나 → Proposal 목록"""
    p = pdf[sh[0] - 1]
    ref = _ref(sh)
    segs = _segments(p, x_max=p.rect.width * 0.87)
    texts = [s[4] for s in segs]
    circ = _circled(p)
    out, got = [], set()

    def put(key, val, how):
        if key not in got and val:
            got.add(key)
            out.append(Proposal(key, val, path, f"{ref} — {how}"))

    def find(label):
        for t in texts:
            v = _val(t, label)
            if v:
                return v, t
        return None, None

    for pat, key in _GEN:
        v, t = find(pat)
        if v:
            put(key, _fix_typo(v), f"'{t}'")
    # 구조설계기준
    v, t = find(r"구조설계기준")
    if v:
        codes = ["건축구조기준(KDS 41 00 00)", "내진설계기준(KDS 41 17 00)",
                 "콘크리트 설계기준(KDS 41 20 00)", "강구조 설계기준(KDS 41 30 00)"]
        put("codes", "\n".join(codes), f"'{t}' + 참고 계산서와 같은 세부 기준")

    # 풍하중
    rows = []
    for pat, name in _WIND:
        v, t = find(pat)
        if v:
            rows.append([name, v.split("(")[0].strip(), ("(" + v.split("(", 1)[1]) if "(" in v else ""])
    if rows:
        put("wind_tbl", rows, "2.7 주요설계하중 2) 풍하중 ①~④")
    # 동그라미 선택지
    def chosen(label):
        for t in segs:
            if re.search(label, t[4]):
                near = [c for c in circ if abs(c[1] - (t[1] + t[3]) / 2) < 10 and c[0] > t[0]]
                if near:
                    return min(near, key=lambda c: c[0] - t[0])[2], t[4]
        return None, None
    c, t = chosen(r"풍동실험")
    if c:
        if c.startswith("대상") and "아님" not in c:
            put("wind_text", "풍동실험 : 대상\n→ KDS 41 12 00 에 따라 풍동실험을 수행하여 설계풍하중을 산정한다.",
                f"'{t}' 에서 동그라미 친 '{c}'")
        else:
            put("wind_text", "풍동실험 : 대상아님", f"'{t}' 에서 동그라미 친 '{c}'")

    # 지진하중
    for pat, key in _SEIS:
        v, t = find(pat)
        if v:
            put(key, v, f"'{t}'")
    v, t = find(r"지진력저항시스템")
    if v:
        r = next((o.value for o in out if o.key == "seis_r"), "")
        put("lateral_sys", v + (f" (R={r})" if r else ""), f"'{t}'" + (" + 반응수정계수" if r else ""))
    lat = next((o.value for o in out if o.key == "lateral_sys"), "")
    if "전단벽" in lat:
        put("seis_ta", "0.0488·hn^(3/4)  (철근콘크리트 전단벽구조, 기타골조)",
            f"지진력저항시스템 '{lat}' → KDS 41 17 00 근사고유주기 Ta = Ct·hn^x (기타골조 Ct=0.0488, x=0.75)")
    elif "모멘트" in lat:
        put("seis_ta", "0.0466·hn^0.9  (철근콘크리트 모멘트골조)",
            f"지진력저항시스템 '{lat}' → KDS 41 17 00 근사고유주기 (RC 모멘트골조 Ct=0.0466, x=0.9)")
    # Fa = 1.5·SDS / (2.5·S)
    try:
        s = float(re.match(r"[\d.]+", next(o.value for o in out if o.key == "seis_S")).group(0))
        sds = float(re.match(r"[\d.]+", next(o.value for o in out if o.key == "seis_sds")).group(0))
        fa = sds * 1.5 / (2.5 * s)
        put("seis_fa", f"{fa:.3f}", f"SDS = S × 2.5 × Fa × 2/3 에서 거꾸로 계산: Fa = 1.5 × {sds} / (2.5 × {s})")
    except (StopIteration, AttributeError, ValueError, ZeroDivisionError):
        pass
    notes = []
    for lab in (r"성능목표", r"특별지진하중", r"내진능력"):
        for t in segs:
            if re.search(lab, t[4]):
                line = re.sub(r"^[①-⑩]\s*", "", t[4])
                follow, y = [], t[3]
                for x in segs:
                    if x[1] > y - 1 and x[1] < y + 16 and t[0] < x[0] < t[0] + 150 and x[4].startswith("-"):
                        follow.append(x[4].lstrip("- ").strip())
                        y = x[3]
                if follow:
                    line = re.sub(r":\s*-?\s*", ": ", line).rstrip() + (", " if ":" in line and not line.endswith(":") else " : ") + ", ".join(follow)
                notes.append(line)
                break
    if notes:
        put("seis_note", "\n".join(notes), "③ 성능목표 · ⑧ 특별지진하중 · ⑨ 내진능력 줄")

    # 지하수위
    g = []
    for lab in (r"지하외벽 설계", r"부력안정성", r"영구배수공법"):
        for t in texts:
            if re.search(lab, t):
                g.append(re.sub(r"^[①-⑩]\s*", "", t).replace(" :", " :"))
                break
    c, t = chosen(r"영구배수공법")
    if g:
        txt = "\n".join(g)
        if c:
            txt = re.sub(r":\s*적용\s*/\s*미적용", f": {c}", txt)
        txt += ("\n시공자는 기초 공사 전 지하수위를 확인하여 설계지하수위와 일치하는지 확인하여야 하며 "
                "다를 경우 해당 구조 기술자의 승인을 득하여 조치하여야 한다.")
        put("gwl", txt, "4) 설계지하수위 ①~③" + (f", 영구배수공법은 동그라미 친 '{c}'" if c else ""))
    c, t = chosen(r"특수\s*구조물\s*건축물\s*:")
    if c:
        put("struct_note", "특수구조 건축물 " + ("대상 — 건축법 시행령 제91조의3에 따른 구조감리 협력 대상"
                                              if "아님" not in c else "대상아님"), f"'{t}' 에서 동그라미 친 '{c}'")

    # 기초 · 지내력
    fe = [(t[4], t) for t in segs if re.search(r"Fe\s*=", t[4])]
    if fe:
        rows = []
        for txt, s in fe:
            label = next((x[4] for x in segs if abs((x[1] + x[3]) / 2 - (s[1] + s[3]) / 2) < 5 and x[0] > s[2]), "")
            v = re.sub(r"Fe\s*=\s*", "fe = ", txt).replace("㎡", "m²")
            rows.append(["지내력 기초", f"{label}: {v}" if label else v])
        put("bearing", rows, "2.10 기초시스템 표의 '설계요구지지력' 줄")
        put("found_fe", ", ".join(r[1] for r in rows), "2.10 기초시스템 표")
    for t in segs:
        if t[4].strip() in ("지내력 기초", "말뚝 기초", "파일 기초", "전면기초"):
            put("found_type", t[4].strip(), "2.10 기초시스템 표의 '기초시스템' 줄")
            break

    # 재료 표
    mats = _materials(p, segs)
    if mats:
        put("materials", mats[0], "2.9 구조재료의 종류 및 설계기준강도 표 (강종 · 강도 · 비고 칸을 줄 맞춰 읽음)")
        if mats[1]:
            put("material_note", "\n".join(mats[1]), "2.9 표 안의 '*' 주석")
    return out


def _materials(page, segs):
    """재료 표: 강종(C40, SD500, SM355 …) 줄을 기준으로 강도와 비고를 붙임"""
    head = next((s for s in segs if re.fullmatch(r"사용재료", s[4])), None)
    if not head:
        return None
    x0 = head[0] - 5
    bigo = next((s for s in segs if re.fullmatch(r"비\s*고", s[4]) and s[0] > x0 and abs(s[1] - head[1]) < 6), None)
    x1 = bigo[2] + 55 if bigo else head[0] + 330
    tbl = [s for s in segs if x0 <= s[0] < x1 and s[1] > head[1] + 4]
    cy = lambda s: (s[1] + s[3]) / 2  # noqa: E731
    SRE = r"(f[cky]+|F[yu])\s*=\s*([\d,]+)\s*MPa"
    # '*' 주석 (다음 줄로 이어지는 글 포함)
    notes, note_segs = [], set()
    for s in sorted([s for s in tbl if s[4].startswith("*")], key=lambda s: s[1]):
        txt, y = s[4], s[3]
        note_segs.add(id(s))
        for x in tbl:
            if id(x) not in note_segs and 0 <= x[1] - y < 6 and x[0] > s[0]:
                txt += " " + x[4]
                note_segs.add(id(x))
                y = x[3]
        notes.append(txt)
    grades = []
    for s in tbl:
        m = re.search(r"\b(C\d{2}|SD\d{3}S?|SM\d{3}|SN\d{3}|SHN\d{3}|F\d{1,2}T|4\.6)\b", s[4])
        if m and id(s) not in note_segs and (not bigo or s[0] < bigo[0] - 30):
            grades.append((s, m.group(1)))
    strengths = []
    for s in tbl:
        for m in re.finditer(SRE, s[4]):
            strengths.append([cy(s), f"{m.group(1).replace('Fy', 'fy').replace('Fu', 'fu')} = {m.group(2)} MPa", None])
    ys = [cy(g[0]) for g in grades]
    # 같은 줄 강도 먼저, 없으면 가장 가까운 남은 강도 (칸이 합쳐진 SN355 등)
    for i, y in enumerate(ys):
        for st in strengths:
            if st[2] is None and abs(st[0] - y) < 5:
                st[2] = i
                break
    for i, y in enumerate(ys):
        if not any(st[2] == i for st in strengths):
            free = [st for st in strengths if st[2] is None and abs(st[0] - y) < 12]
            if free:
                min(free, key=lambda st: abs(st[0] - y))[2] = i
    mat_names = [(s, s[4]) for s in tbl if re.fullmatch(r"(콘크리트|철\s*근|철\s*골|고력볼트|앵커볼트)", s[4])]
    std_names = [(s, re.search(r"KS [A-Z] \d{4}", s[4]).group(0)) for s in tbl if re.search(r"KS [A-Z] \d{4}", s[4])]

    used_b = set()

    def bigo_at(y, tol=6):
        if not bigo:
            return ""
        b = [x for x in tbl if x[0] >= bigo[0] - 70 and abs(cy(x) - y) < tol and id(x) not in note_segs
             and not re.search(SRE, x[4]) and id(x) not in used_b]
        for x in b:
            used_b.add(id(x))
        return ", ".join(x[4] for x in sorted(b, key=lambda x: x[1]))

    rows, last_mat, last_std = [], "", ""
    for i, (s, g) in enumerate(grades):
        y = ys[i]
        mat = [n for n in mat_names if n[0][1] <= y + 4]
        mat = re.sub(r"\s", "", mat[-1][1]) if mat else last_mat
        mat = {"철근": "철    근", "철골": "철    골"}.get(mat, mat)
        std = [n for n in std_names if n[0][1] <= y + 4]
        std = std[-1][1] if std else last_std
        mine = sorted([st for st in strengths if st[2] == i], key=lambda st: st[0])
        lo = (ys[i - 1] + y) / 2 if i else y - 14
        hi = (ys[i + 1] + y) / 2 if i + 1 < len(ys) else y + 14
        first = mine[0] if mine else None
        tol = max(6.0, min(y - lo, hi - y))
        others = [st[0] for st in strengths if st is not first]
        band = [x for x in tbl if bigo and x[0] >= bigo[0] - 70 and abs(cy(x) - y) < tol
                and not any(abs(cy(x) - o) < 5 for o in others) and id(x) not in note_segs
                and not re.search(SRE, x[4]) and id(x) not in used_b]
        for x in band:
            used_b.add(id(x))
        rows.append([mat, std, g, first[1] if first else "", ", ".join(x[4] for x in sorted(band, key=lambda x: x[1]))])
        last_mat, last_std = mat, std
        for st in mine[1:]:
            rows.append(["", "", "", st[1], bigo_at(st[0])])
        # 이 강종 아래 남은 강도 줄 (SM355 두께별)
        for st in sorted([st for st in strengths if st[2] is None and y < st[0] < hi + 30
                          and not any(y < yy < st[0] for yy in ys)], key=lambda st: st[0]):
            st[2] = i
            rows.append(["", "", "", st[1], bigo_at(st[0])])
    # 강도 줄이 강종보다 위에 있는 경우 (SM355 첫 줄)
    for st in strengths:
        if st[2] is None:
            nxt = min([i for i, yy in enumerate(ys) if yy > st[0]], default=None)
            if nxt is not None:
                k = next(j for j, r in enumerate(rows) if r[2] == grades[nxt][1] and r[0])
                # 강종 줄 위에 있던 강도가 먼저 오도록: 강종 줄 값과 자리를 바꿈
                g_row = rows[k]
                rows.insert(k + 1, ["", "", "", g_row[3], g_row[4]])
                g_row[3], g_row[4] = st[1], bigo_at(st[0])
                st[2] = nxt
    return rows, notes


# ── 부재 일람표 ───────────────────────────────────────────
_LIST_KIND = [
    (r"기둥\s*일람표", "col"), (r"보\s*일람표", "beam"), (r"(지하외벽|벽체|버트레스).*일람표", "wall"),
    (r"(슬래브).*일람표", "slab"), (r"기초.*일람표", "found"),
]
_ROWLAB = {
    "부호": "name", "층별": "story", "MAINBAR": "main", "MAINBAR(2단)": "main", "HOOP(MID/END)": "hoop",
    "STEELSIZE": "steel", "상부근": "top", "하부근": "bot", "늑근": "stir", "철골": "steel", "단면": "sect",
    "단면형태및크기": "sect", "단면형태": "sect", "표피철근": "skin",
}


def _schedule(page):
    """일람표 쪽 → [{name, story, sect, main, …}]  (왼쪽 행 이름 칸 기준)"""
    W = page.get_text("words")
    xmax = page.rect.width * 0.87
    segs = _segments(page, x_max=xmax, gap=12)
    # 행 이름: 회색 행 이름 칸(부 호, MAIN BAR …)
    labs = []
    for s in segs:
        k = re.sub(r"\s", "", s[4])
        if k in _ROWLAB:
            labs.append((s, _ROWLAB[k]))
    if not labs:
        return []
    # 블록: '부 호' 행 이름마다 하나 (같은 높이에 둘이면 좌우 블록)
    heads = [s for s, k in labs if k == "name"]
    out = []
    for h in heads:
        hy = (h[1] + h[3]) / 2
        right = [s for s in heads if abs((s[1] + s[3]) / 2 - hy) < 4 and s[0] > h[2]]
        x_end = min([s[0] for s in right], default=xmax) - 2
        below = [s for s in heads if (s[1] + s[3]) / 2 > hy + 8 and abs(s[0] - h[0]) < 20]
        y_end = min([s[1] for s in below], default=page.rect.height * 0.97) - 1
        names = [s for s in segs if abs((s[1] + s[3]) / 2 - hy) < 4 and h[2] < s[0] < x_end]
        rowlabs = [(s, k) for s, k in labs if abs(s[0] - h[0]) < 20 and hy < (s[1] + s[3]) / 2 < y_end]
        # 열 나누기: 층별 행이 있으면 그 토막들, 없으면 부호 토막들
        story_row = next((s for s, k in rowlabs if k == "story"), None)
        cols = [s for s in segs if story_row and abs((s[1] + s[3]) / 2 - (story_row[1] + story_row[3]) / 2) < 4
                and h[2] < s[0] < x_end] or names
        if not cols:
            continue
        centers = [((c[0] + c[2]) / 2, c) for c in cols]
        bounds = []
        for i, (cx, c) in enumerate(centers):
            lo = (centers[i - 1][0] + cx) / 2 if i else h[2]
            hi = (centers[i + 1][0] + cx) / 2 if i + 1 < len(centers) else x_end
            bounds.append((lo, hi))
        for lo, hi in bounds:
            item = {}
            if not names:
                continue
            cx = (lo + hi) / 2
            item["name"] = min(names, key=lambda s: abs((s[0] + s[2]) / 2 - cx))[4]
            for s, k in rowlabs:
                if k in ("name",):
                    continue
                ry = (s[1] + s[3]) / 2
                if k == "sect":
                    nxt = [x for x, _ in rowlabs if (x[1] + x[3]) / 2 > ry + 5]
                    top = min([x for x, _ in rowlabs if (x[1] + x[3]) / 2 < ry], key=lambda x: ry - (x[1] + x[3]) / 2,
                              default=h)
                    y0, y1 = top[3], (min(x[1] for x in nxt) if nxt else y_end)
                    nums = [w for w in W if lo <= (w[0] + w[2]) / 2 < hi and y0 < w[1] < y1
                            and re.fullmatch(r"\d{1},?\d{3}|\d{3}", w[4])]
                    horiz = [w for w in nums if (w[2] - w[0]) > (w[3] - w[1])]
                    vert = [w for w in nums if (w[2] - w[0]) <= (w[3] - w[1])]
                    if horiz and vert:
                        item["sect"] = f"{horiz[0][4]}×{vert[0][4]}"
                    elif horiz:
                        item["sect"] = horiz[0][4]
                    continue
                v = [x[4] for x in segs if abs((x[1] + x[3]) / 2 - ry) < 4 and x[0] < hi and x[2] > lo and x is not s]
                if v:
                    item[k] = v[0]
            out.append(item)
    return out


def _member_rows(kind, items, ref):
    rows = []
    for it in items:
        name = it.get("name", "")
        if it.get("story"):
            name = f"{name} ({it['story']})"
        if kind == "col":
            bar = ", ".join(x for x in (it.get("main"), it.get("hoop")) if x and x != "-")
        else:
            bar = ", ".join(f"{t} {it[k]}" for k, t in (("top", "상부"), ("bot", "하부"), ("stir", "늑근"))
                            if it.get(k))
        steel = it.get("steel", "")
        note = (f"철골 {steel}" if steel and steel != "-" else "") + (f" · {ref}" if not rows else "")
        rows.append([name, it.get("sect", ""), bar, "", note.strip(" ·")])
    return rows


# ── 도면 쪽 나누기 (첨부) ─────────────────────────────────
_ATTACH = [
    (r"기둥", "col_files", "기둥"), (r"보\s*일람표|보\s*배근", "beam_files", "보"),
    (r"벽체|지하외벽|버트레스", "wall_files", "벽체"), (r"슬래브", "slab_files", "슬래브"),
    (r"기초", "found_files", "기초"), (r"계단", "stair_files", "계단"),
]
_PART_NAME = {"col_files": ("col", "기둥"), "beam_files": ("beam", "보"), "wall_files": ("wall", "벽체"),
              "slab_files": ("slab", "슬래브"), "found_files": ("found", "기초"), "stair_files": ("stair", "계단")}
_PROG = {"slab": "midas SDS 또는 슬래브 설계 시트", "found": "midas SDS", "stair": "계단 설계 시트"}


def _split_pdf(pdf, pages, dst):
    out = fitz.open()
    for pg in pages:
        out.insert_pdf(pdf, from_page=pg - 1, to_page=pg - 1)
    out.save(dst)
    out.close()
    return dst


# ── 전체 ─────────────────────────────────────────────────
def is_structural(path):
    """구조도면 PDF 인지 (표제란에 S00-000 도면번호가 여러 개)"""
    if fitz is None or not path.lower().endswith(".pdf"):
        return False
    try:
        with fitz.open(path) as pdf:
            n = sum(1 for _, no, _ in sheets(pdf, limit=8) if no.startswith("S"))
            return n >= 2
    except Exception:  # noqa: BLE001
        return False


def analyze(path, asset_dir=None, log=None):
    """구조도면 PDF → (Proposal 목록, 메시지 목록)"""
    log = log or (lambda s: None)
    if fitz is None:
        return [], ["PyMuPDF(fitz)가 없어 도면 PDF를 읽지 못합니다 (pip install pymupdf)"]
    out, msgs = [], []
    name = os.path.basename(path)
    with fitz.open(path) as pdf:
        sh = sheets(pdf)
        msgs.append(f"{name}: 도면 {len(sh)}장 — " + ", ".join(f"{no or '?'} {t}" for _, no, t in sh[:6])
                    + (" …" if len(sh) > 6 else ""))
        # 구조일반사항 (첫 장)
        gen = [s for s in sh if re.search(r"(철근콘크리트구조|구조)\s*일반사항\s*-?\s*1?$", s[2])]
        gen = gen[:1] or [s for s in sh if "일반사항" in s[2]][:1]
        for s in gen:
            log(f"도면 읽는 중: {s[1]} {s[2]}")
            out += _general(pdf, s, path)
        # 부재 일람표
        lists = {}
        for s in sh:
            kind = next((k for pat, k in _LIST_KIND if re.search(pat, s[2])), None)
            if kind in ("col", "beam"):
                log(f"일람표 읽는 중: {s[1]} {s[2]}")
                items = _schedule(pdf[s[0] - 1])
                if items:
                    lists.setdefault(kind, []).extend(_member_rows(kind, items, _ref(s)))
                    lists.setdefault(kind + "_ref", []).append(_ref(s))
        for kind in ("col", "beam"):
            if lists.get(kind):
                out.append(Proposal(f"{kind}_list", lists[kind], path,
                                    " · ".join(lists[kind + "_ref"]) + " — 일람표의 부호 · 층별 · 단면 치수 · 배근 행을 열마다 읽음"))
        # 도면 쪽 나누어 첨부
        if asset_dir:
            os.makedirs(asset_dir, exist_ok=True)
            groups = {}
            for s in sh:
                hit = next(((key, nm) for pat, key, nm in _ATTACH if re.search(pat, s[2])), None)
                if hit:
                    groups.setdefault(hit, []).append(s)
            for (key, nm), ss in groups.items():
                dst = os.path.join(asset_dir, f"도면_{nm}.pdf")
                _split_pdf(pdf, [s[0] for s in ss], dst)
                out.append(Proposal(key, [dst], path,
                                    f"도면명에 '{nm}' 이 든 {len(ss)}장: " + ", ".join(s[1] or f'{s[0]}쪽' for s in ss),
                                    mode="add"))
                k, label = _PART_NAME[key]
                first = ss[0]
                more = f" 외 {len(ss) - 1}장" if len(ss) > 1 else ""
                n = len(lists.get(k, []))
                txt = (f"{label} 부재는 구조도면 {first[1]} {first[2]}{more}에 표기된 단면과 배근을 따른다."
                       + (f" 일람표의 {label} {n}개(부호 · 층별)를 아래 표에 정리하였다." if n else "")
                       + f"\n부재 검토는 midas Gen 해석 결과를 이용하여 {_PROG.get(k, 'midas Design+')}(으)로 수행한다.")
                out.append(Proposal(f"{k}_text", txt, path,
                                    f"도면 목록에서 '{nm}' 도면({first[1]} 등)을 찾아 문장을 만듦, 프로그램은 1.6 표 기준"))
    msgs.append(f"{name}: 구조일반사항 {len(gen)}장 · 기둥 {len(lists.get('col', []))}개 · 보 {len(lists.get('beam', []))}개 읽음")
    return out, msgs
