# -*- coding: utf-8 -*-
"""장별 파일 검사: 쪽이 밀리는 곳 · 장끼리 안 맞는 값 · 계산이 틀린 곳 → 수정 제안

look(book) → {번호: [제안]}      제안 = {"kind": "쪽" | "값" | "계산" | "글", "at": 어디, "now": 지금, "want": 제안, "why": 까닭, "fix": 고치는 방법 또는 None}
apply(파일, [고치는 방법], 새 파일)     [고치기]

쪽 번호는 한글이 저장할 때 적어 둔 줄 배치(lineseg)에서 읽음. 한글 프로그램이 없어도 정확함.
줄 배치가 없는 문단이 있으면 어림한 값이므로 쪽 번호 제안은 하지 않음 (한글에서 한 번 저장하면 생김)
새 검사를 더할 때는 아래 _c_ 로 시작하는 함수를 하나 더 만들면 됨
"""
import os
import re
from collections import Counter

from . import ch7
from .hwpx_tpl import HP, MARK, Hwpx, TplError, _int, own_text, swap_text
from .parts import APP, BY, IDS, label

HEAD = re.compile(r"^\s*(\d{1,2}\.\d{1,2})\.?\s+(\S.*)")              # 7.1 보수ㆍ보강 방안
TOC = re.compile(r"^\s*(.*?)\s*([ⅠⅡ])\s*-\s*(\d+)\s*$")
CAP = re.compile(r"^\s*[<\[]\s*(표|그림|사진)\s*(\d+)\.(\d+)\s*[>\]](.*)")
TOL = 1500                                                           # 약 5 mm. 이보다 적게 넘치면 한글이 아래 여백에 그려 표가 안 남


def _flat(s):
    return re.sub(r"[\s·ㆍ⋅⦁‧]", "", s)


# ------------------------------------------------------------------ 파일 읽기
class Page:
    """한글 파일 하나: 문단마다 몇 쪽인지"""

    def __init__(self, path):
        self.doc = d = Hwpx(path)
        self.guess, self.top, self.start, self.at = 0, [], None, 0      # 줄 배치 없는 문단 수, [(문단, 시작 쪽, 끝 쪽, 새 쪽인가, 맨 위, 맨 아래)]
        pg = 1
        for si, sec in enumerate(d.secs.values()):
            L = sec.findall(f"{HP}p")
            W, H = d._body(L[0])
            pg += bool(si)
            y, last = 0, -1
            for i, p in enumerate(L):
                cut = bool(i) and p.get("pageBreak") == "1"
                if cut:
                    pg, y, last = pg + 1, 0, -1
                first, top = None, None
                seg = p.findall(f"{HP}linesegarray/{HP}lineseg")
                if seg:
                    for s in seg:
                        v = _int(s, "vertpos")
                        if v < last:
                            pg += 1
                        last, first, top = v, first or pg, v if top is None else top
                        y = v + _int(s, "vertsize")
                else:
                    self.guess += 1
                    ls, pre, post, _ = d.pars.get(p.get("paraPrIDRef"), (1.6, 0, 0, 0))
                    z, n = d._font(p)[0], d.lines(p, W)
                    obj = max([_int(t.find(f"{HP}sz"), "height") for t in p.iterfind(f"{HP}run/{HP}tbl") if t.find(f"{HP}pos").get("treatAsChar") == "1"] or [0])
                    y += pre
                    for j in range(n):
                        h = z if j else max(z, obj)
                        if y + h > H:
                            pg, y = pg + 1, 0
                        last, first, top = y, first or pg, y if top is None else top
                        y += h + z * (ls - 1)
                    y += post
                self.top.append((p, first, pg, cut, top, y, H))
                for e in p.iterfind(f"{HP}run/{HP}ctrl/{HP}newNum"):
                    if e.get("numType") == "PAGE":
                        self.start, self.at = _int(e, "num"), first          # 처음 것이 아니라 마지막 것 (한 파일에 하나)
        self.pages = pg
        self.head = next((h for s in d.secs.values() for h in s.iter(f"{HP}header")), None)

    def rows(self):
        """(쪽, 글) — 본문 문단과 표의 줄. 표의 줄은 칸을 | 로 이음"""
        for p, a, *_ in self.top:
            s = own_text(p)
            if s.strip():
                yield a, s
            for tr in p.iter(f"{HP}tr"):
                yield a, " | ".join(" ".join(own_text(q) for q in tc.iterfind(f"{HP}subList/{HP}p")) for tc in tr.iterfind(f"{HP}tc"))


class Pdf:
    def __init__(self, path):
        import pypdfium2
        self.lines = []
        d = pypdfium2.PdfDocument(path)
        try:
            for i in range(len(d)):
                self.lines += [(i + 1, s) for s in self._lines(d[i].get_textpage())]
        finally:
            d.close()

    @staticmethod
    def _lines(t):
        """글 조각을 높이가 같은 것끼리 왼쪽부터 이음 (PDF 에 적힌 차례는 보이는 차례와 다름)"""
        L = []
        for i in range(t.count_rects()):
            a, b, c, e = t.get_rect(i)
            s = t.get_text_bounded(a, b, c, e).strip()
            if s:
                L.append(((b + e) / 2, a, s))
        L.sort(key=lambda x: -x[0])
        out = []
        for y, x, s in L:
            if out and out[-1][0] - y < 3:
                out[-1][1].append((x, s))
            else:
                out.append((y, [(x, s)]))
        return [" ".join(s for _, s in sorted(r)) for _, r in out]

    def rows(self):
        return iter(self.lines)


# ------------------------------------------------------------------ 검사
class Look:
    """files = {번호: Page | Pdf}, task = 용역명"""

    def __init__(self, files, task):
        self.F, self.task = files, task
        self.H = {k: f for k, f in files.items() if isinstance(f, Page)}
        self.out, self.first = {k: [] for k in files}, {}

    def add(self, k, kind, at, now, want, why, fix=None):
        self.out[k].append({"kind": kind, "at": self.page(k, at) if isinstance(at, int) else at, "now": now, "want": want, "why": why, "fix": fix})

    def page(self, k, n):
        """파일 안의 n 번째 쪽 → 종이에 찍히는 쪽 번호"""
        f, part = self.F[k], BY[k][3]
        s = getattr(f, "start", None)
        return f"{part}-{s + n - f.at}쪽" if part and s is not None else f"{n}쪽"

    def run(self):
        for f in (self._c_start, self._c_toc, self._c_move, self._c_caption, self._c_blank, self._c_head, self._c_cost, self._c_floor, self._c_year, self._c_guide, self._c_ch7):
            f()
        return self.out

    # ---------------------------------------------- 쪽
    def _c_start(self):
        """앞 장이 길어지거나 짧아져서 다음 장의 시작 쪽 번호가 밀림 (장은 홀수 쪽에서 시작)"""
        for part in "ⅠⅡ":
            want, sure = None, True
            for k in (k for k in IDS if BY[k][3] == part):
                f = self.H.get(k)
                if not f or f.start is None:
                    want = None
                    continue
                if want and f.start != want and sure:
                    self.add(k, "쪽", "첫 쪽", f"{part}-{f.start}쪽에서 시작", f"{part}-{want}쪽에서 시작", "앞 장의 쪽 수가 바뀌어 번호가 밀렸습니다", {"do": "start", "num": want})
                begin = want if want and sure else f.start
                self.first[k] = begin
                sure = not f.guess
                want = begin + f.pages - f.at + 1
                want += 1 - want % 2                                   # 짝수면 빈 쪽을 하나 둠

    def _c_toc(self):
        """목차의 쪽 번호 · 제목과 각 장의 것"""
        t = self.H.get("02-2")
        if not t:
            return
        body, chap = {}, {}
        for k, f in self.H.items():
            part = BY[k][3]
            if not part or k not in self.first:
                continue
            seen = {}
            for p, a, *_ in f.top:
                m = HEAD.match(own_text(p))
                if m:
                    seen.setdefault(m[1], []).append((a, m[2].strip()))
            for n, L in seen.items():
                if len(L) > 1 or L[0][0] > f.at + 1:                      # 앞쪽 것은 장 표지의 차례
                    body[part, n] = (self.first[k] + L[-1][0] - f.at, L[-1][1], f.guess)
            m = re.search(r"(\d+)장", BY[k][2])
            if m and part == "Ⅱ":                                      # 장 표지의 쪽 = 본문의 '제 1 장' 바로 앞 것 (1장 파일 앞에는 편 표지가 있음)
                at = sorted({a for a, s in f.rows() if re.match(rf"\s*제\s*{m[1]}\s*장", s)})
                chap[m[1]] = self.first[k] + (at[-2] if len(at) > 1 else f.at) - f.at
        for i, (p, a, *_) in enumerate(t.top):
            s = own_text(p)
            m = TOC.match(s)
            if not m:
                continue
            h, c = HEAD.match(m[1]), re.match(r"\s*제\s*(\d+)\s*장", m[1])
            num, title, guess = body.get((m[2], h[1]), (None, "", 0)) if h else (chap.get(c[1]) if c and m[2] == "Ⅱ" else None, "", 0)
            if num and not guess and num != int(m[3]):
                self.add("02-2", "쪽", a, f"{m[1].strip()} … {m[2]}-{m[3]}", f"{m[2]}-{num}", "본문의 실제 쪽과 다릅니다", {"do": "text", "n": i, "old": m[3], "new": str(num), "last": True})
            if title and _flat(title) != _flat(h[2]):
                if _flat(title).startswith(_flat(h[2])) or _flat(h[2]).startswith(_flat(title)):
                    continue                                          # 목차에서 줄여 쓴 것
                fix = {"do": "text", "n": i, "old": h[2].strip(), "new": title}
                self.add("02-2", "글", a, f"{h[1]} {h[2].strip()}", f"{h[1]} {title}", "본문의 제목과 다릅니다", fix)

    def _c_move(self):
        """표 제목과 표가 갈라짐 · 제목만 쪽 끝에 남음 · 몇 줄만 다음 쪽으로 넘어감 · 표가 쪽 밖으로 나감"""
        for k, f in self.H.items():
            T = f.top
            if f.guess > len(T) * .5:
                self.add(k, "쪽", "전체", "줄 배치가 저장되지 않은 파일", "한글에서 열어 저장한 뒤 다시 검사", "쪽이 밀리는 곳은 한글이 저장한 파일에서만 정확히 찾을 수 있습니다")
                continue
            for (p, _, b, *_), (q, c, _, cut, *_) in zip(T, T[1:]):
                s = own_text(p).strip()
                if not s or b == c or cut or TOC.match(s) or not self._sure(p) or not self._sure(q):
                    continue
                tbl = q.find(f"{HP}run/{HP}tbl") is not None or q.find(f"{HP}run/{HP}pic") is not None
                if tbl and re.match(r"[<\[]", s):
                    self.add(k, "쪽", b, s[:60], "표 제목 앞에서 쪽 나누기", "표 제목만 앞쪽에 남고 표는 다음 쪽으로 밀렸습니다", {"do": "break", "find": own_text(p)})
                elif HEAD.match(s) or re.match(r"\d+\.\d+\.\d+\s", s):
                    self.add(k, "쪽", b, s[:60], "제목 앞에서 쪽 나누기", "제목만 앞쪽 끝에 남고 내용은 다음 쪽으로 밀렸습니다", {"do": "break", "find": own_text(p)})
            for i, (p, a, b, cut, top, y, H) in enumerate(T):
                if y > H + TOL and self._sure(p) and p.find(f"{HP}run/{HP}tbl") is not None and p.find(f"{HP}linesegarray") is not None:
                    self.add(k, "쪽", b, self._near(T, i), "표를 두 쪽으로 나누거나 줄 높이를 줄이기", f"표가 쪽 아래로 {(y - H) / 283.5:.0f} mm 넘칩니다")
            for n in range(2, f.pages + 1):
                L = [t for t in T if t[1] <= n <= t[2]]
                if not L or L[0][3] or any(not self._sure(t[0]) for t in L) or any(t[0].find(f".//{HP}tbl") is not None or t[0].find(f".//{HP}pic") is not None for t in L):
                    continue                                          # 일부러 나눈 쪽이거나 표 · 그림이 있음
                end, H = L[-1][5], L[-1][6]
                after = next((t for t in T if t[1] > n), None)
                if end < H * .12 and (after is None or after[3]):
                    s = " ".join(own_text(t[0]).strip() for t in L).strip()
                    if s:
                        self.add(k, "쪽", n, s[-60:], "앞쪽의 글을 몇 줄 줄이거나 표 높이를 조금 줄이기", "마지막 몇 줄만 다음 쪽으로 밀려 한 쪽이 거의 비었습니다")

    @staticmethod
    def _sure(p):
        return p.find(f"{HP}linesegarray") is not None

    @staticmethod
    def _near(T, i):
        s = next((own_text(t[0]).strip() for t in reversed(T[max(0, i - 2):i]) if own_text(t[0]).strip()), "")
        return s[:60] or "표"

    # ---------------------------------------------- 글
    def _c_caption(self):
        """표 · 그림 번호가 겹치거나 빠짐"""
        for k, f in self.H.items():
            seen = {}
            for p, a, *_ in f.top:
                m = CAP.match(own_text(p))
                if m:
                    seen.setdefault((m[1], int(m[2])), []).append((int(m[3]), a, m[4].strip()))
            for (kind, c), L in seen.items():
                old = None
                for n, a, s in L:
                    if old and n == old[0] and "계속" not in s and _flat(s) != _flat(old[1]):
                        self.add(k, "글", a, f"{kind} {c}.{n} {s}"[:60], f"{kind} {c}.{n + 1} 로 바꾸고 뒤 번호도 하나씩 올리기", f"{kind} {c}.{n} 번호가 두 번 쓰였습니다")
                    elif old and n > old[0] + 1:
                        self.add(k, "글", a, f"{kind} {c}.{old[0]} 다음에 {c}.{n}", f"{kind} {c}.{old[0] + 1} 부터 이어지게 하기", "번호가 건너뛰었습니다")
                    old = (n, s)

    def _c_blank(self):
        for k, f in self.H.items():
            for a, s in f.rows():
                for m in MARK.findall(s):
                    self.add(k, "글", a, "{{" + m + "}}", "값 넣기", "아직 채우지 않은 자리입니다")

    def _c_head(self):
        """머리말의 용역명 · 편 이름"""
        part = {}
        for k, f in self.H.items():
            if f.head is None:
                continue
            for p in f.head.iter(f"{HP}p"):
                s = own_text(p).strip()
                if re.match(r"20\d\d년.+용역$", s) and self.task and re.match(r"20\d\d년.+용역$", self.task) and _flat(s) != _flat(self.task):
                    self.add(k, "글", "머리말", s, self.task, "용역명이 다릅니다. 다른 용역에서 가져온 파일일 수 있습니다", {"do": "head", "old": s, "new": self.task})
                if re.match(r"<.*편.*>$", s) and BY[k][3]:
                    part.setdefault(BY[k][3], {})[k] = s
        for d in part.values():
            best = _most({k: [_flat(v)] for k, v in d.items()})
            if best is None:
                continue
            good = next(v for v in d.values() if _flat(v) == best)
            for k, v in d.items():
                if _flat(v) != best:
                    self.add(k, "글", "머리말", v, good, "다른 장의 머리말과 다릅니다", {"do": "head", "old": v, "new": good})

    # ---------------------------------------------- 값
    def _agree(self, what, V, show=str):
        """V = {번호: [(쪽, 값)]}.  가장 많은 장에서 쓴 값과 다른 장을 알림 (똑같이 갈리면 모두).  어느 값이 맞는지는 사람이 정함"""
        best = _most({k: [v for _, v in L] for k, L in V.items()})
        every = Counter(v for L in V.values() for v in {v for _, v in L})
        if len(every) < 2:
            return
        for k, L in V.items():
            done = set()
            for a, v in L:
                if v == best or v in done:
                    continue
                done.add(v)
                other = [f"{show(x)} ({', '.join(label(j) for j, M in V.items() if any(y == x for _, y in M))})" for x in every if x != v]
                self.add(k, "값", a, f"{what} {show(v)}", "맞는 값을 정해 모두 같게 하기" + (f" (가장 많은 장에서 쓴 값: {show(best)})" if best is not None else ""), f"다른 장에는 {' / '.join(other)}")

    def _c_cost(self):
        """총 공사비"""
        V, about = {}, {}
        for k, f in self.F.items():
            for a, s in f.rows():
                t = re.sub(r"[\s|]", "", s)
                m = re.search(r"(?:총공사비|도급액|개략공사비(?:\(원가계산후\))?)(?:약)?([\d,]{11,})", t)
                if m:
                    V.setdefault(k, []).append((a, int(m[1].replace(",", ""))))
                m = re.search(r"공사비.{0,20}?(\d+)억([\d,]+)만원", t)
                if m:
                    about.setdefault(k, []).append((a, int(m[1]) * 10 ** 8 + int(m[2].replace(",", "")) * 10 ** 4))
        for k, L in about.items():                                     # "약 10억 2,446만원" 은 만 원까지 같으면 같은 값
            for a, v in L:
                same = next((x for M in V.values() for _, x in M if abs(x - v) < 10 ** 4), None)
                V.setdefault(k, []).append((a, same or v))
        self._agree("전체 공사비", V, lambda v: f"{v:,}원")

    def _c_floor(self):
        """이 건물에 없는 층"""
        n = Counter()
        for k in ("04", "02-1", "01-3", "05", "07"):
            for _, s in (self.F[k].rows() if k in self.F else ()):
                n.update(re.findall(r"지하\s*(\d+)\s*층\s*[,/~ㆍ·]?\s*지상\s*(\d+)\s*층", s))
        if not n:
            return
        low, up = map(int, n.most_common(1)[0][0])
        for k, f in self.F.items():
            if k == "03":                                              # 제1편은 일반 글
                continue
            bad = {}
            for a, s in f.rows():
                for g, x in re.findall(r"(지상|지하)\s*(\d+)\s*층", s):
                    if int(x) > (up if g == "지상" else low):
                        bad.setdefault(f"{g}{x}층", []).append(a)
            for x, L in bad.items():
                self.add(k, "글", L[0], x + (f" (모두 {len(L)}곳)" if len(L) > 1 else ""), "이 용역의 것인지 확인하고 지우거나 바꾸기", f"이 건물은 지하{low}층, 지상{up}층입니다. 다른 보고서에서 남은 것일 수 있습니다")

    def _c_year(self):
        V = {}
        for k, f in self.H.items():
            for a, s in f.rows():
                for x in re.findall(r"약\s*(\d+)\s*년(?:이|간)?\s*(?:이상\s*)?경과", s):
                    V.setdefault(k, []).append((a, int(x)))
        self._agree("경과연수 약", V, lambda v: f"{v}년")

    def _c_guide(self):
        """세부지침의 연 · 월"""
        V = {}
        for k, f in self.H.items():
            for a, s in f.rows():
                for y, m in re.findall(r"세부지침[^()]{0,10}\([^()]{0,40}?(20\d\d)\.\s*(\d{1,2})\.?\s*\)", s):
                    V.setdefault(k, []).append((a, (int(y), int(m))))
        self._agree("세부지침", V, lambda v: f"{v[0]}.{v[1]}")

    # ---------------------------------------------- 계산
    def _c_ch7(self):
        f = self.H.get("10")
        if not f:
            return
        try:
            d = ch7.read(f.doc)
        except TplError as e:
            self.add("10", "계산", "표 7.1 · 7.2", str(e), "두 표를 같게 맞추기", "두 표는 같은 손상을 차례대로 적습니다")
            return
        for w in d["works"]:
            a = ch7.off(w)
            if a is not None:
                self.add("10", "계산", "표 7.2", f"{_flat(w['damage'])} 금액 {ch7.won(w['amount'])}원", f"{ch7.won(a)}원", f"물량 {w['qty']:,.2f} × 단가 {ch7.won(w['price'])}원과 다릅니다")
        s = ch7.net(d)
        if d["net"] is not None and d["net"] != s:
            self.add("10", "계산", "표 7.2 합계", f"순 공사비 {ch7.won(d['net'])}원", f"{ch7.won(s)}원", "금액을 모두 더한 값과 다릅니다")
        if d["total"] is not None and d["total"] < s:
            self.add("10", "계산", "표 7.2 합계", f"전체 개략공사비 {ch7.won(d['total'])}원", "원가계산 다시 하기", "전체 공사비가 순 공사비보다 적습니다")


def _most(V):
    """가장 많은 장에서 쓴 값.  똑같이 갈리면 None"""
    n = Counter(v for L in V.values() for v in set(L)).most_common(2)
    return n[0][0] if n and (len(n) < 2 or n[0][1] > n[1][1]) else None


# ------------------------------------------------------------------ 책 하나 검사 · 고치기
_keep = {}                                                             # 읽은 파일 (경로, 크기, 시각) → Page | Pdf


def load(path):
    st = os.stat(path)
    key = (path, st.st_size, st.st_mtime_ns)
    if key not in _keep:
        for k in [k for k in _keep if k[0] == path]:
            del _keep[k]
        _keep[key] = (Page if path.lower().endswith(".hwpx") else Pdf)(path)
    return _keep[key]


def look(book, only=None, swap=None):
    """→ ({번호: [제안]}, [검사하지 못한 파일의 글]).  only = 그 장의 제안만 (다른 장과 맞춰 보는 것은 그대로)   swap = {번호: 보낸 파일 대신 볼 파일}"""
    files, bad = {}, []
    for k in IDS:
        p = (swap or {}).get(k) or book.path(k)
        if not p or not p.lower().endswith((".hwpx", ".pdf")):
            if p and p.lower().endswith(".hwp"):
                bad.append(f"{label(k)}: .hwp 파일은 검사하지 못합니다. 한글에서 .hwpx 로 저장해 주세요")
            continue
        try:
            files[k] = load(p)
        except Exception as e:  # noqa: BLE001 — 한 파일이 잘못되어도 나머지는 검사
            bad.append(f"{label(k)}: 파일을 읽지 못했습니다 ({e})")
    out = Look(files, book.task).run()
    return ({only: out.get(only, [])} if only else out), bad


def apply(path, fixes, out):
    """fixes 대로 고친 파일을 out 에 저장"""
    d = Hwpx(path)
    for fix in fixes:
        if not _fix(d, fix):
            raise TplError("그 사이 파일이 바뀌어 고칠 곳을 찾지 못했습니다. 다시 검사해 주세요")
    d.save(out)


def _fix(d, fix):
    """→ 고친 곳의 수"""
    do, n = fix["do"], 0
    tops = [p for s in d.secs.values() for p in s.findall(f"{HP}p")]
    if do == "start":                                                  # 시작 쪽 번호
        L = [e for s in d.secs.values() for e in s.iter(f"{HP}newNum") if e.get("numType") == "PAGE"]
        for e in L[-1:]:
            e.set("num", str(int(fix["num"])))
            n = 1
    elif do == "text":                                                 # n 번째 문단의 글
        n = swap_text(tops[fix["n"]], fix["old"], fix["new"], fix.get("last")) if fix["n"] < len(tops) else 0
    elif do == "head":                                                 # 머리말
        for p in (p for s in d.secs.values() for h in s.iter(f"{HP}header") for p in h.iter(f"{HP}p")):
            if own_text(p).strip() == fix["old"]:
                n += swap_text(p, fix["old"], fix["new"])
    elif do == "break":                                                # 그 문단 앞에서 쪽 나누기
        i = next((i for i in reversed(range(len(tops))) if own_text(tops[i]) == fix["find"]), None)
        if i is not None:
            tops[i].set("pageBreak", "1")
            n = 1
            for j in range(i, len(tops)):                              # 뒤 문단은 자리가 바뀌므로 한글이 다시 놓게 함
                if j > i and tops[j].get("pageBreak") == "1":
                    break
                for e in tops[j].findall(f"{HP}linesegarray"):
                    tops[j].remove(e)
    return n
