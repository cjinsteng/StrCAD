# -*- coding: utf-8 -*-
"""[AI와 작업]의 이름 가리기 — 밖으로 보내는 글의 이름 · 현장 · 회사 · 주소 · 연락처를 [현장명1] 같은 표시로 바꾸고(hide), AI 의 답에서 되돌림(show)

가리는 것: ① 보고서 정보에 적힌 것(terms) ② 사용자가 적어 둔 말(words) ③ 모양으로 알아보는 것(SHAPES: 전화 · 메일 · 주소 · 회사 · 직함 붙은 이름)
못 가리는 것: 보고서 정보에 없고 모양으로도 알 수 없는 이름, 사진 속 글씨.  짝(표시 ↔ 원래 말)은 이 PC 의 메모리에만 있음
고칠 곳: 흔한 말이라 가리지 않을 낱말 = PLAIN
"""
import re

KINDS = ("현장명", "건물명", "회사명", "사람이름", "주소", "연락처", "등록번호", "가린말")
MARK = re.compile(r"\[?(" + "|".join(KINDS) + r")\s?(\d+)(?!\d)\]?")
J = r"(?=은|는|이|가|을|를|과|와|의|에|도|로|으로|에서|에게|께|님|만|까지|부터|및|[^가-힣]|$)"      # 낱말 뒤에 올 수 있는 것
CITY = r"(?:서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충청?[북남]|충청[북남]|전라?[북남]|전라[북남]|경상?[북남]|경상[북남]|제주)"
SUR = "[김이박최정강조윤장임한오서신권황안송류유전홍고문양손배백허남심노하곽성차주우구민진지엄채원천방공현함변염여추도소석선설마길연위표명기반왕금옥육인맹제모탁국어은편용]"
FIRM = r"[가-힣A-Za-z&]{2,12}?"
SHAPES = [
    ("등록번호", re.compile(r"(?<!\d)(?:\d{6}-[1-4]\d{6}|\d{3}-\d{2}-\d{5})(?!\d)")),
    ("연락처", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+|(?<![\d-])0\d{1,2}[-. )]{0,2}\d{3,4}[-. ]?\d{4}(?!\d)|(?<![\d-])1[568]\d{2}-\d{4}(?!\d)")),
    ("등록번호", re.compile(r"(?<!\d)\d{2,3}[가나다라마거너더러머버서어저고노도로모보소오조구누두루무부수우주아바사자하허호배]\s?\d{4}(?!\d)")),
    ("주소", re.compile(CITY + r"(?:특별자치시|특별자치도|특별시|광역시|도|시)?\s+[가-힣]{1,6}[시군구](?:\s+[가-힣\d]+(?:[시군구읍면동리가로길]|번길))*(?:\s*산?\s?\d+(?:-\d+)?(?:번지|번길)?(?!\s?[\d.]*\s?(?:m|개|층|쪽|년|월|호기|차)))?")),
    ("회사명", re.compile(r"(?:\(주\)|㈜|주식회사)\s?" + FIRM + J + r"|" + FIRM + r"\s?(?:\(주\)|㈜|주식회사)")),
    ("회사명", re.compile(r"(?<![가-힣])[가-힣]{2,8}?(?:도시공사|도시개발공사|토지주택공사|교통공사|시설공단|시설관리공단|도시관리공단|환경공단)" + J)),
    ("회사명", re.compile(r"(?<![가-힣A-Za-z])[가-힣A-Za-z&]{2,10}?(?:엔지니어링|산업개발|이앤씨|이엔씨|종합건설|건축사사무소|기술사사무소|중공업)" + J)),
    ("회사명", re.compile(r"(?<![가-힣A-Za-z])(?!(?:토목|건축|종합|신축|도로|주택|전문|일반|해외|플랜트|교량|터널|공사)건설)[가-힣A-Za-z&]{2,6}?건설" + J)),
    ("사람이름", re.compile(r"(?<![가-힣])(?![가-힣]{2}주차장)" + SUR + r"[가-힣]{2}(?=\s?(?:현장소장|소장|이사|상무|전무|부장|차장|과장|대리|주임|대표이사|대표님|기술사|기사|팀장|반장|단장|감리원|씨)" + J + ")")),
]
# 현장 이름을 낱말로 나눌 때 남겨 둘 흔한 말
PLAIN = re.compile(r"[\d\W_]*|\d+\s?(?:호기|동|차|층|공구|단지|블록|호|구간)|[A-Za-z]-?\d*|제?\d+\w?|(?:지하|지상)?\d*층?|.{0,4}(?:공사|신축|증축|개축|건립|건설|조성|개발|정비|사업|용역|점검|현장|재개발|재건축|리모델링|보수|보강|설치|철거|해체)|"
                   r"(?:공동|단독|다세대|다가구|도시형|생활)?주택|아파트|오피스텔|빌딩|빌라|타워|주차(?:타워|장|동|건물)|지하주차장|지하|지상|근린생활시설|업무시설|상가|복합|복합시설|공장|창고|물류센터|학교|초등학교|중학교|고등학교|대학교|병원|교회|호텔|청사|교량|터널|도로|"
                   r"(?:정밀|정기|긴급|초기|구조)?(?:안전)?(?:진단|점검|성능평가)|건물|건축물|건축|토목|구조물|시설|시설물|본관|별관|신관|주거|업무|숙박|판매|문화|체육|센터|및|외|등|일원|일대|구역|지구|블록|단지|제|신설|현대화|환경|개선|가설|안전|정기|타워크레인|천공기|항타기|항발기|비계|거푸집|동바리|흙막이|굴착|갱폼|장비|호기")
JOSA = {"은": "은는", "는": "은는", "이": "이가", "가": "이가", "을": "을를", "를": "을를", "과": "과와", "와": "과와", "으로": "으로", "로": "으로"}


def parts(s, least=2):
    """이름 전체와, 그 가운데 흔한 말이 아닌 낱말"""
    s = " ".join(str(s or "").split())
    return [s] + [w for w in re.split(r"[\s,·/()\[\]「」]+", s) if len(w) >= least and w != s and not PLAIN.fullmatch(w)] if len(s) >= 2 else []


def firm(s):
    s = " ".join(str(s or "").split())
    core = re.sub(r"\(주\)|㈜|주식회사|\(유\)|유한회사", "", s).strip()
    return [s, core] if len(core) >= 2 else []


def _addr(s):
    L = str(s or "").split()
    return [" ".join(L)] + [" ".join(L[i:]) for i in range(1, len(L) - 1)] + [w for w in L if len(w) >= 3 and re.search(r"(?:로|길|동|읍|면|리)$", w)] if L else []


def add(out, kind, L):
    """가릴 말 목록 out 에 더함 (흔한 말 · 빈칸 표시는 빼고)"""
    for w in L:
        w = w.strip()
        if len(w) >= 2 and "○" not in w and (kind == "회사명" or not PLAIN.fullmatch(w)):
            out.setdefault(w, kind)


def terms(d, company):
    """보고서와 회사 정보에 적힌 이름 {말: 갈래}"""
    r, inf, out = d["report"], d["inf"], {}

    def put(kind, L):
        add(out, kind, L)
    put("현장명", parts(r["site"]))
    put("건물명", re.split(r"[\s,·/()]+", str(r["obj"] or "")))    # '타워크레인 1호기' 는 그대로, '본관 한빛동' 이면 한빛동만
    for f in (r["con"], r["org"], company.get("org"), inf.get("client")):
        put("회사명", firm(f))
    men = [r["lead"], inf.get("ceo"), d.get("by"), *[m["n"] for m in r["men"]], *company.get("lic", ()), *[a.get("who") for a in d["acts"].values()]]
    for n in men:
        put("사람이름", [w for w in re.split(r"[\s,·/()]+", str(n or "")) if re.fullmatch(r"[가-힣]{2,4}|[A-Za-z]{3,}", w)])
    for a in (inf.get("addr"), inf.get("orgAddr"), company["inf"].get("orgAddr")):
        put("주소", _addr(a))
    for n in (inf.get("orgNo"), company["inf"].get("orgNo"), inf.get("licLead"), inf.get("licAu"), *[m.get("lic") for m in r["men"]], *company.get("lic", {}).values()):
        put("등록번호", re.findall(r"[\dA-Za-z][\dA-Za-z-]{3,}", str(n or "")))
    for k, name in ((x[0], x[1]) for x in d["form"]["spec"]):
        v = str(inf.get(k) or "").strip()
        if "번호" in name:
            put("등록번호", [v])
        elif re.search("제조사|제작사|업체|회사", name):
            put("회사명", firm(v))
    return out


class Veil:
    def __init__(self):
        self.of, self.back = {}, {}                           # 원래 말 → 표시, 표시 → 원래 말.  한 번 붙인 표시는 대화가 끝날 때까지 그대로
        self.words, self.flat, self.known = {}, {}, None

    def learn(self, found, extra):
        """가릴 말을 다시 모음 (보고서를 고치면 달라지므로 보낼 때마다).  found = {말: 갈래}, extra = 사용자가 적어 둔 말"""
        self.words = {**found, **{w: "가린말" for w in extra if len(w) >= 2}}
        L = sorted(self.words, key=len, reverse=True)
        # 네 글자 이상은 '한 빛 건 설' 처럼 띄어 적은 것도 찾음
        self.flat = {re.sub(r"\s", "", w): w for w in L}
        # 두 글자 이름은 다른 낱말의 한 부분일 때가 많아 낱말 첫머리에서, 뒤에 토가 올 때만
        self.known = re.compile("|".join((r"(?<![가-힣])" + re.escape(w) + J if len(w) == 2 and w not in extra else re.escape(w) if len(w) < 4 else r"[ \u00a0]?".join(re.escape(c) for c in w if not c.isspace())) for w in L)) if L else None

    def _tag(self, kind, w):
        if w not in self.of:
            n = 1 + sum(k.startswith(f"[{kind}") for k in self.back)
            self.of[w], self.back[f"[{kind}{n}]"] = f"[{kind}{n}]", w
        return self.of[w]

    def hide(self, t):
        if self.known:
            t = self.known.sub(lambda m: self._tag(self.words[self.flat[re.sub(r"\s", "", m[0])]], m[0]), t)
        for kind, r in SHAPES:
            t = r.sub(lambda m: self._tag(kind, m[0]), t)
        return t

    def leaks(self, t):
        """이미 보낸 글에, 그 뒤로 가리기로 한 말이 있나"""
        return bool(self.known and self.known.search(t))

    def show(self, t):
        """표시 → 원래 말.  바로 뒤의 토(은 · 는 …)는 원래 말의 받침에 맞춤"""
        def one(m):
            w = self.back.get(f"[{m[1]}{m[2]}]")
            if w is None:
                return m[0]
            j, c = m[3] or "", ord(w[-1]) - 0xAC00
            if j and 0 <= c < 11172:
                b, pair = c % 28, JOSA[j]
                j = ("로" if b in (0, 8) else "으로") if pair == "으로" else pair[0 if b else 1]
            return w + j
        return re.sub(MARK.pattern + r"(?:(으로|은|는|이|가|을|를|과|와|로)(?![가-힣]))?", one, t)

    def deep(self, x):
        """AI 가 낸 고치기 속의 글을 모두 되돌림"""
        return self.show(x) if isinstance(x, str) else [self.deep(y) for y in x] if isinstance(x, list) else {k: self.deep(v) for k, v in x.items()} if isinstance(x, dict) else x

    def list(self):
        """화면에 보일 짝 [[표시, 원래 말]] 갈래 차례로"""
        return sorted(([k, w] for k, w in self.back.items()), key=lambda x: (KINDS.index(re.match(r"\[(\D+)", x[0])[1]), int(re.search(r"\d+", x[0])[0])))
