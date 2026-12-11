# -*- coding: utf-8 -*-
"""
입력 자료 분석 → 보고서 칸에 넣을 값 제안 ([보고서에 입히기])

자료 종류별
  Midas Gen NX 모델 (.mgbx / .mgb) : 파일을 직접 읽음 (Midas 실행 불필요)
      층(이름·레벨) → 규모 · 층고 · 건물 높이,  재료 → 사용재료 표,  하중케이스·하중조합 → 1.8 하중조합,
      저장된 모델 그림 → 2.1 해석 모델 그림
  Midas 텍스트 (.mgt)                : *STORY · *MATERIAL · *STLDCASE · *LOADCOMB
  Midas 슬래브/기초 (.msb · .mfb 등)  : 저장된 평면 그림 → 3.1 슬래브설계(또는 기초설계) 첨부
  PDF · 그림 (Midas 출력 · 계산근거)  : 파일 이름으로 1.7.x · 2.2.x · 3.x 첨부 칸 판단
  개요 (txt · pdf · docx · xlsx · hwp · hwpx) : '공사명 : …' 같은 항목을 찾아 1.1 건물개요 등

결과는 Proposal 목록. 화면에서 사용자가 골라서 넣는다 (자동으로 덮어쓰지 않음).
"""
import os
import re
import struct
import zipfile

IMG_EXT = (".png", ".jpg", ".jpeg", ".bmp", ".gif")


class Proposal:
    """key: 구역 안 칸 이름(예 'scale') 또는 '=project_name'(공통 칸)
    mode: 'set' 덮어쓰기, 'add' (첨부 목록에 더하기)"""
    def __init__(self, key, value, source, note="", mode="set"):
        self.key, self.value, self.source, self.note, self.mode = key, value, source, note, mode

    def __repr__(self):
        return f"<{self.key} = {str(self.value)[:40]!r} ({os.path.basename(self.source)})>"


# ── Midas Gen NX (.mgbx) ─────────────────────────────────
class MidasModel:
    def __init__(self):
        self.stories = []        # [(이름, 레벨 m)]
        self.materials = []      # [(종류 C/S, 이름, 규격, 강종)]
        self.rebars = []         # [강종]
        self.load_cases = []     # [(이름, 종류 D/L/W/E…)]
        self.combos = []         # [(이름, 설명)]
        self.images = []         # [png bytes]
        self.sections = []

    @property
    def ok(self):
        return bool(self.stories or self.materials or self.combos or self.images)


_NAME = re.compile(rb"[A-Za-z0-9][\x20-\x7e]{0,19}")


def _pad_str(b):
    try:
        s = b.decode("ascii")
    except UnicodeDecodeError:
        return None
    s2 = s.rstrip(" \x00")
    if not s2 or any(ord(c) < 32 for c in s2) or "  " in s2.strip():
        return None
    return s2.strip()


def _stories(d):
    """층 레코드: 이름 20바이트(공백 채움) + 레벨(double). 레코드 간격은 버전마다 달라서
    (GenNX 188, 220 …) 120~400 바이트 사이에서 가장 길게 이어지는 간격을 고른다."""
    best = []
    for m in re.finditer(rb"(?:B\d+|PIT|\d+F|F\d+|Roof|ROOF|RF|PH\d*|Top|TOP|GL)[ ]{8,}", d):
        i = m.start()
        for stride in range(120, 404, 4):
            chain = []
            j = i
            while j + 28 <= len(d):
                nm = _pad_str(d[j:j + 20])
                if not nm:
                    break
                lv = struct.unpack("<d", d[j + 20:j + 28])[0]
                if not (-500 < lv < 2000) or (chain and lv <= chain[-1][1] + 1e-6):
                    break
                chain.append((nm, round(lv, 4)))
                j += stride
            if len(chain) > len(best):
                best = chain
    return best if len(best) >= 2 else []


def read_mgbx(path):
    d = open(path, "rb").read()
    mm = MidasModel()
    mm.stories = _stories(d)
    seen = set()
    for m in re.finditer(rb"([CS])   (\S+) +(KS\d\d\((?:RC|S)\)) +(\S+)", d):
        t = tuple(x.decode("ascii", "replace") for x in m.groups())
        if t not in seen and "dummy" not in t[1].lower():
            seen.add(t)
            mm.materials.append(t)
    for m in re.finditer(rb"KS\d\d\(RC\) +(SD\w+) +(SD\w+)", d):
        g = m.group(1).decode()
        if g not in mm.rebars:
            mm.rebars.append(g)
    # 하중케이스: 번호(4) + 이름(40) + 종류(40, 첫 글자) …
    for m in re.finditer(rb"([A-Za-z][\w\-\.]{0,15})[ ]{20,}([DLWESTRC])[ ]{30,}", d):
        nm, ty = m.group(1).decode(), m.group(2).decode()
        if (nm, ty) not in mm.load_cases and len(m.group(0)) >= 60:
            mm.load_cases.append((nm, ty))
    # 하중조합: 이름(20) + 0 4바이트 + 설명
    for m in re.finditer(rb"([gc]?LCB\d+|[A-Za-z][\w\-]{1,15}COMB\d*)[ ]*\x00{4}([\x20-\x7e]{1,120})", d):
        nm = m.group(1).decode()
        desc = m.group(2).decode().strip()
        if nm not in [c[0] for c in mm.combos]:
            mm.combos.append((nm, desc))
    for m in re.finditer(rb"H \d+x\d+x\d+/\d+", d):
        s = m.group(0).decode()
        if s not in mm.sections:
            mm.sections.append(s)
    mm.images = _pngs(d)
    return mm


def _pngs(d):
    out = []
    for m in re.finditer(rb"\x89PNG\r\n\x1a\n", d):
        e = d.find(b"IEND", m.start())
        if e > 0:
            out.append(d[m.start():e + 8])
    return out


def read_mgt(path):
    """Midas 텍스트 (.mgt)"""
    raw = open(path, "rb").read()
    for enc in ("cp949", "utf-8", "latin-1"):
        try:
            txt = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    mm = MidasModel()
    sec = None
    for ln in txt.splitlines():
        s = ln.strip()
        if not s or s.startswith(";"):
            continue
        if s.startswith("*"):
            sec = s.split()[0].upper()
            continue
        f = [x.strip() for x in s.split(",")]
        if sec == "*STORY" and len(f) >= 2:
            try:
                mm.stories.append((f[0], float(f[1])))
            except ValueError:
                pass
        elif sec == "*MATERIAL" and len(f) >= 3:
            ty = f[1].upper()
            grade = next((x for x in reversed(f) if re.fullmatch(r"(C\d+|SD\d+\w*|S[MNHS]\w*\d+\w*|SS\d+)", x)), "")
            code = next((x for x in f if x.upper().startswith("KS")), "")
            if ty.startswith("CONC"):
                mm.materials.append(("C", f[2], code, grade or f[2]))
            elif ty.startswith("STEEL"):
                mm.materials.append(("S", f[2], code, grade or f[2]))
        elif sec == "*STLDCASE" and len(f) >= 2:
            mm.load_cases.append((f[0], f[1][:1].upper()))
        elif sec == "*LOADCOMB":
            if s.upper().startswith("NAME="):
                nm = f[0].split("=", 1)[1].strip()
                desc = f[5] if len(f) > 5 else ""
                mm.combos.append((nm, desc))
    mm.stories.sort(key=lambda x: x[1])
    return mm


# ── Midas 모델 → 보고서 칸 ───────────────────────────────
_USE = {"col": "기둥", "c": "기둥", "gir": "보", "g": "보", "b": "보", "beam": "보", "s": "슬래브", "slab": "슬래브",
        "w": "벽체", "wall": "벽체", "f": "기초", "found": "기초", "mat": "기초"}


def _is_basement(n):
    return bool(re.match(r"^(B\d+|PIT)", n, re.I))


def _is_roof(n):
    return bool(re.match(r"^(roof|rf|ph|top)", n, re.I))


def _story_label(n):
    m = re.match(r"^B(\d+)$", n, re.I)
    if m:
        return f"지하{m.group(1)}층"
    m = re.match(r"^(\d+)F$", n, re.I) or re.match(r"^F(\d+)$", n, re.I)
    if m:
        return f"{m.group(1)}층"
    return n


def model_proposals(mm, src):
    out = []
    st = mm.stories
    if st:
        under = [n for n, _ in st if _is_basement(n)]
        above = [n for n, _ in st if not _is_basement(n) and not _is_roof(n)]
        txt = " / ".join(x for x in ((f"지하{len(under)}층" if under else ""),
                                      (f"지상{len(above)}층" if above else "")) if x)
        out.append(Proposal("scale", txt, src, f"층 {len(st)}개: " + ", ".join(n for n, _ in st)))
        # 층고: 다음 층 레벨 - 이 층 레벨, 같은 값끼리 묶음
        hs = [(st[i][0], round(st[i + 1][1] - st[i][1], 3)) for i in range(len(st) - 1)]
        groups = []
        for n, h in hs:
            if groups and abs(groups[-1][2] - h) < 1e-6:
                groups[-1][1] = n
            else:
                groups.append([n, n, h])
        parts = []
        for a, b, h in groups:
            rng = _story_label(a) if a == b else f"{_story_label(a)}~{_story_label(b)}"
            parts.append(f"{h:g}m({rng})")
        out.append(Proposal("story_h", ", ".join(parts), src))
        ground = next((lv for n, lv in st if re.match(r"^1F$|^F1$", n, re.I)), 0.0)
        H = st[-1][1] - ground
        if H > 0:
            rows = [["", "X 방향", f"{H:.2f}", "", ""], ["", "Y 방향", f"{H:.2f}", "", ""]]
            out.append(Proposal("wdisp_tbl", rows, src, f"건물 높이 H = {H:.2f} m (1층 바닥 ~ {st[-1][0]})"))
    # 재료
    rows = []
    conc = {}
    for ty, nm, code, grade in mm.materials:
        if ty == "C":
            g = conc.setdefault(grade, [])
            suf = nm.split("_")[-1].lower() if "_" in nm else ""
            u = _USE.get(suf)
            if u and u not in g:
                g.append(u)
    for grade in sorted(conc, key=lambda x: int(re.sub(r"\D", "", x) or 0)):
        fck = re.sub(r"\D", "", grade)
        rows.append(["콘크리트", "KS F 2405", grade, f"fck = {fck} MPa" if fck else "",
                     ("적용: " + ", ".join(conc[grade])) if conc[grade] else ""])
    for g in mm.rebars:
        fy = re.sub(r"\D", "", g)
        rows.append(["철근", "KS D 3504", g, f"fy = {fy} MPa" if fy else "", ""])
    for ty, nm, code, grade in mm.materials:
        if ty == "S" and grade not in [r[2] for r in rows]:
            fy = re.sub(r"\D", "", grade)
            ks = {"SM": "KS D 3515", "SN": "KS D 3861", "SS": "KS D 3503", "SH": "KS D 3866"}.get(grade[:2].upper(), "")
            rows.append(["철골", ks, grade, f"fy = {fy} MPa" if fy else "", ""])
    if rows:
        out.append(Proposal("materials", rows, src, f"Midas 재료 {len(mm.materials)}개 + 철근 {len(mm.rebars)}개"))
    # 하중조합
    if mm.combos:
        names = {"D": "고정하중", "L": "활하중", "W": "풍하중", "E": "지진하중", "S": "설하중", "T": "온도하중"}
        order = "DLSWETR"
        cases = sorted(mm.load_cases, key=lambda c: (order.find(c[1]) if c[1] in order else 9, c[0]))
        lc = "\n".join(f"{n} : {names.get(t, t)}" for n, t in cases)
        strength = ([d for n, d in mm.combos if n.lower().startswith("glcb") and d]
                    or [d for n, d in mm.combos if d and "SERV" not in d and not n.lower().startswith("clcb")
                        and "COMB" not in n.upper()])
        serv = [d.replace("SERV :", "").strip() for n, d in mm.combos if "SERV" in d]
        design = [d for n, d in mm.combos if n.lower().startswith("clcb") and d and "SERV" not in d]
        txt = ("구조물에 작용하는 하중은 독립적인 것이 아닌 복합적인 형태로 작용하게 된다. 구조물의 부재 설계 시 "
               "이러한 복합하중을 반영하기 위해 건축구조기준 설계하중(KDS 41 12 00)을 준수하여 가능한 모든 하중 중 "
               "가장 불리한 조건의 하중 조합으로 설계하였다.\n\n")
        if lc:
            txt += lc + "\n\n"
        txt += "- 강도설계법 또는 한계상태설계법\n" + "\n".join(dict.fromkeys(strength or design)) + "\n"
        if serv:
            txt += "\n- 사용성 검토 (허용응력설계법)\n" + "\n".join(dict.fromkeys(serv)) + "\n"
        out.append(Proposal("combos", txt.rstrip(), src, f"하중조합 {len(mm.combos)}개"))
    return out


def save_png(png, path):
    """Midas 저장 그림 — 검은 여백 잘라 저장"""
    import io
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(png)).convert("RGB")
        gray = im.convert("L").point(lambda v: 1 if v > 24 else 0)
        w, h = im.size
        px = gray.load()
        corner = (lambda x, y: x > w * 0.85 and y < h * 0.3)    # 오른쪽 위 좌표축·보기 버튼 무시
        cols = [sum(px[x, y] for y in range(0, h, 2) if not corner(x, y)) for x in range(w)]
        rows = [sum(px[x, y] for x in range(0, w, 2) if not corner(x, y)) for y in range(h)]

        def span(v):                       # 밝은 점의 1% ~ 99% 구간 (모서리의 좌표축·버튼 아이콘 무시)
            tot = sum(v)
            if not tot:
                return 0, len(v)
            acc, a, b = 0, 0, len(v)
            for i, c in enumerate(v):
                acc += c
                if acc >= tot * 0.01 and a == 0:
                    a = i
                if acc >= tot * 0.99:
                    b = i + 1
                    break
            return a, b
        (x0, x1), (y0, y1) = span(cols), span(rows)
        pad = 40
        im = im.crop((max(0, x0 - pad), max(0, y0 - pad), min(w, x1 + pad), min(h, y1 + pad)))
        im.save(path)
    except Exception:  # noqa: BLE001
        with open(path, "wb") as fp:
            fp.write(png)
    return path


# ── 파일 이름 → 첨부 칸 ──────────────────────────────────
_FILE_RULES = [
    (r"풍하중|wind|풍동", "wind_files"),
    (r"지진|seis|응답스펙|spectrum", "seis_files"),
    (r"고유치|eigen|mode|모드|주기", "eigen_files"),
    (r"보정|scale", "scale_files"),
    (r"층간|변위|drift|비정형|irreg|안정계수|stabil", "drift_files"),
    (r"중력|고정하중|활하중|하중표|load", "gravity_files"),
    (r"슬래브|slab|sds|\.msb$", "slab_files"),
    (r"기둥|col", "col_files"),
    (r"벽체|벽|wall", "wall_files"),
    (r"기초|found|매트|mat|pile|말뚝|\.mfb$", "found_files"),
    (r"계단|stair", "stair_files"),
    (r"(?<![a-z])보|beam|girder|거더", "beam_files"),
]


def attach_target(path):
    n = os.path.basename(path).lower()
    for pat, key in _FILE_RULES:
        if re.search(pat, n):
            return key
    return None


# ── 개요 문서 ────────────────────────────────────────────
_OV_KEYS = [
    (r"공\s*사\s*명|사\s*업\s*명|건\s*명|과\s*업\s*명", "=project_name"),
    (r"대\s*지\s*위\s*치|소\s*재\s*지|위\s*치|주\s*소", "site"),
    (r"건\s*물\s*용\s*도|주\s*용\s*도|용\s*도", "use"),
    (r"규\s*모|층\s*수", "scale"),
    (r"층\s*고", "story_h"),
    (r"구\s*조\s*형\s*식|구\s*조\s*형\s*태|주\s*구\s*조|구\s*조", "struct_type"),
    (r"기\s*초\s*형\s*식|기\s*초", "found_type"),
    (r"지\s*내\s*력", "found_fe"),
]


def doc_text(path):
    """문서에서 글 꺼내기 → 줄 목록 (표는 칸을 ' | ' 로 이음)"""
    low = path.lower()
    lines = []
    if low.endswith(".txt") or low.endswith(".csv"):
        raw = open(path, "rb").read()
        for enc in ("utf-8", "cp949"):
            try:
                return raw.decode(enc).splitlines()
            except UnicodeDecodeError:
                pass
        return raw.decode("latin-1").splitlines()
    if low.endswith(".pdf"):
        try:
            import fitz
        except ImportError:
            import pymupdf as fitz
        d = fitz.open(path)
        for pg in d:
            lines += pg.get_text().splitlines()
        return lines
    if low.endswith(".docx"):
        import docx
        doc = docx.Document(path)
        lines = [p.text for p in doc.paragraphs]
        for t in doc.tables:
            for r in t.rows:
                lines.append(" | ".join(c.text.strip() for c in r.cells))
        return lines
    if low.endswith((".xlsx", ".xlsm")):
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
        for ws in wb.worksheets:
            for row in ws.iter_rows(values_only=True):
                cells = [str(c).strip() for c in row if c is not None and str(c).strip()]
                if cells:
                    lines.append(" | ".join(cells))
        return lines
    if low.endswith(".hwp"):
        import olefile
        ole = olefile.OleFileIO(path)
        if ole.exists("PrvText"):
            return ole.openstream("PrvText").read().decode("utf-16le", "ignore").replace("<", "\n").replace(">", " | ").splitlines()
        return []
    if low.endswith(".hwpx"):
        with zipfile.ZipFile(path) as z:
            for n in sorted(z.namelist()):
                if n.startswith("Contents/section") and n.endswith(".xml"):
                    x = z.read(n).decode("utf-8", "ignore")
                    x = re.sub(r"</hp:p>", "\n", x)
                    x = re.sub(r"</hp:tc>", " | ", x)
                    lines += re.sub(r"<[^>]+>", "", x).splitlines()
        return lines
    return []


def overview_proposals(path):
    out, got = [], set()
    for ln in doc_text(path):
        s = ln.strip()
        if not s:
            continue
        for pat, key in _OV_KEYS:
            if key in got:
                continue
            m = re.match(rf"^\s*[-·•□■○◦]?\s*(?:{pat})\s*(?:[:：|]|\s{{2,}})\s*(.+)$", s)
            if m:
                v = m.group(1).strip(" |:")
                v = re.sub(r"\s*\|\s*", ", ", v)
                if 1 < len(v) < 150:
                    out.append(Proposal(key, v, path))
                    got.add(key)
                break
    return out


# ── Midas Gen 해석 결과 (텍스트 출력) ───────────────────────────
_NUM = r"[-+]?\d+(?:\.\d*)?(?:[Ee][-+]?\d+)?"


class Eigen:
    def __init__(self):
        self.weight = None          # kN
        self.modes = []             # [(no, Hz, sec)]
        self.mass = {}              # no → (X, sumX, Y, sumY, RZ, sumRZ)  (%)


def read_xout(path):
    """Midas Gen .XOUT (해석 로그): 총 중량, 고유주기, 모드별 질량참여율"""
    lines = open(path, encoding="cp949", errors="replace").read().splitlines()
    eg = Eigen()
    sec = None
    for ln in lines:
        t = ln.strip()
        m = re.match(r"TOTAL WEIGHT \.+:\s*(" + _NUM + ")", t)
        if m:
            eg.weight = float(m.group(1))
            continue
        if t.startswith("MODE") and "F  R  E  Q" in t:
            sec = "freq"
            continue
        if t.startswith("MODAL PARTICIPATION MASSES"):
            sec = "mass"
            continue
        if t.startswith(("MAJOR MODE", "MODAL EQRTHQUAKE", "MODAL EARTHQUAKE", "EFFECTIVE MODAL",
                         "MODAL DIRECTION", "EIGEN VALUE ANALYSIS TIME")):
            sec = None
            continue
        nums = re.findall(_NUM, t)
        if sec == "freq" and len(nums) >= 4 and re.match(r"^\d+\s", t):
            eg.modes.append((int(nums[0]), float(nums[2]), float(nums[3])))
        elif sec == "mass" and len(nums) == 13 and re.match(r"^\d+\s", t):
            v = [float(x) for x in nums[1:]]
            eg.mass[int(nums[0])] = (v[0], v[1], v[2], v[3], v[10], v[11])
    return eg


def read_msrx(path):
    """Midas Gen .MSRX (응답스펙트럼 층전단력): 하중케이스별 모드조합 결과
    → {케이스번호: [(층ID, 레벨, 층전단력X, 층전단력Y)]}"""
    out, case, comb = {}, None, False
    for ln in open(path, encoding="cp949", errors="replace").read().splitlines():
        t = ln.strip()
        m = re.search(r"RESPONSE SPECTRUM LOADCASE =\s*(\d+)", t)
        if m:
            case, comb = int(m.group(1)), False
            continue
        if "MODE NUMBER" in t:
            comb = False
            continue
        if "MODAL COMBINATION" in t:
            comb = True
            out.setdefault(case, [])
            continue
        if comb and re.match(r"^\d+\s+" + _NUM, t):
            v = re.findall(_NUM, t)
            if len(v) >= 8:
                out[case].append((int(v[0]), float(v[1]), float(v[6]), float(v[7])))
    return out


def eigen_proposals(eg, src):
    out = []
    if not eg.modes:
        return out
    rows = []
    for no, hz, sec in eg.modes:
        m = eg.mass.get(no)
        rows.append([str(no), f"{sec:.3f}", f"{hz:.3f}"]
                    + ([f"{m[0]:.2f}", f"{m[1]:.2f}", f"{m[2]:.2f}", f"{m[3]:.2f}", f"{m[4]:.2f}"] if m else [""] * 5))
    out.append(Proposal("eigen_tbl", rows, src, f"모드 {len(rows)}개"))
    txt = []
    if eg.weight:
        txt.append(f"해석 모델의 총 중량은 W = {eg.weight:,.1f} kN 이다.")
    txt.append(f"고유치해석 결과 1차 고유주기는 T1 = {eg.modes[0][2]:.3f} sec 이다.")
    last = eg.mass.get(eg.modes[-1][0])
    if last:
        sx, sy = last[1], last[3]
        txt.append(f"고려한 모드 {len(eg.modes)}개의 누적 질량참여율은 X 방향 {sx:.1f}%, Y 방향 {sy:.1f}% 이다.")
        if min(sx, sy) < 90:
            txt.append("※ KDS 41 17 00 에 따라 누적 질량참여율이 90% 이상이 되도록 모드 수를 늘려 재해석할 것.")
        else:
            txt.append("두 방향 모두 90% 이상으로 KDS 41 17 00 의 모드 수 요건을 만족한다.")
    out.append(Proposal("eigen_text", "\n".join(txt), src))
    return out


def rs_proposals(rs, src):
    """밑면전단력 Vt: 각 응답스펙트럼 케이스에서 가장 아래층의 층전단력 (큰 쪽 방향)"""
    picks = []
    for case, rows in sorted(rs.items()):
        if not rows:
            continue
        base = min(rows, key=lambda r: r[1])
        vx, vy = abs(base[2]), abs(base[3])
        picks.append((case, "X" if vx >= vy else "Y", max(vx, vy)))
    if not picks:
        return []
    if sorted(d for _, d, _ in picks) == ["X", "Y"]:
        rows = [["", f"{d} 방향", "", f"{v:,.1f}", ""] for _, d, v in sorted(picks, key=lambda p: p[1])]
        note = "케이스 2개 → X·Y 방향"
    else:
        rows = [["", f"{d} 방향 (RS{c})", "", f"{v:,.1f}", ""] for c, d, v in picks]
        note = "케이스마다 큰 쪽 방향을 넣었으니 방향을 확인하세요"
    return [Proposal("scale_tbl", rows, src, f"Vt = 모드조합 밑면 층전단력, {note}. V(등가정적)는 직접 입력")]


# ── 전체 ────────────────────────────────────────────────
def analyze(sources, asset_dir=None, log=None):
    """sources: {종류: [경로]} → (Proposal 목록, 메시지 목록)"""
    log = log or (lambda s: None)
    props, msgs = [], []
    for kind, files in sources.items():
        for f in files:
            name = os.path.basename(f)
            if not os.path.exists(f):
                msgs.append(f"{name}: 파일이 없습니다")
                continue
            low = f.lower()
            log(f"분석 중: {name}")
            try:
                if low.endswith((".mgbx", ".mgb")):
                    mm = read_mgbx(f)
                    p = model_proposals(mm, f)
                    if mm.images and asset_dir:
                        os.makedirs(asset_dir, exist_ok=True)
                        img = save_png(mm.images[0], os.path.join(asset_dir, os.path.splitext(name)[0] + "_모델.png"))
                        p.append(Proposal("anal_model", img, f, "Midas 파일에 저장된 모델 그림"))
                    props += p
                    msgs.append(f"{name}: 층 {len(mm.stories)}개 · 재료 {len(mm.materials)}개 · 하중조합 {len(mm.combos)}개"
                                + (" · 모델 그림" if mm.images else ""))
                elif low.endswith(".mgt"):
                    mm = read_mgt(f)
                    props += model_proposals(mm, f)
                    msgs.append(f"{name}: 층 {len(mm.stories)}개 · 재료 {len(mm.materials)}개 · 하중조합 {len(mm.combos)}개")
                elif low.endswith(".xout"):
                    eg = read_xout(f)
                    props += eigen_proposals(eg, f)
                    msgs.append(f"{name}: 모드 {len(eg.modes)}개"
                                + (f" · T1 = {eg.modes[0][2]:.3f} sec" if eg.modes else "")
                                + (f" · 총 중량 {eg.weight:,.0f} kN" if eg.weight else ""))
                elif low.endswith(".msrx"):
                    rs = read_msrx(f)
                    props += rs_proposals(rs, f)
                    msgs.append(f"{name}: 응답스펙트럼 케이스 {len(rs)}개의 층전단력")
                elif low.endswith((".gax1", ".gd2", ".geigx", ".sa1", ".gax", ".mrb")):
                    msgs.append(f"{name}: Midas 결과 바이너리라 아직 읽지 못합니다. "
                                "층간변위·부재검토는 Midas 표를 엑셀/PDF로 내보내 넣어 주세요")
                elif low.endswith(".out"):
                    msgs.append(f"{name}: 해석 진행 기록만 있어 보고서에 넣을 값이 없습니다")
                elif low.endswith((".msb", ".mfb", ".mdb", ".mcb")):
                    d = open(f, "rb").read()
                    pngs = _pngs(d)
                    key = attach_target(f) or "slab_files"
                    if pngs and asset_dir:
                        os.makedirs(asset_dir, exist_ok=True)
                        img = save_png(pngs[0], os.path.join(asset_dir, os.path.splitext(name)[0] + "_평면.png"))
                        props.append(Proposal(key, [img], f, "Midas 파일에 저장된 평면 그림", mode="add"))
                    msgs.append(f"{name}: 저장된 평면 그림 {'있음' if pngs else '없음'}")
                elif low.endswith(".pdf") and (kind == "ref" or (kind != "drawing" and _ref_mod().looks_like_report(f))):
                    p, m = _ref_mod().analyze(f, log)
                    props += [_prio(x, 5) for x in p]
                    msgs += m
                elif low.endswith(".pdf") and (kind == "drawing" or _dw_mod().is_structural(f)):
                    p, m = _dw_mod().analyze(f, asset_dir, log)
                    props += [_prio(x, 1) for x in p]
                    msgs += m
                elif low.endswith(".pdf") or low.endswith(IMG_EXT):
                    key = attach_target(f)
                    if kind == "overview" and low.endswith(".pdf"):
                        props += overview_proposals(f)
                    if key:
                        props.append(Proposal(key, [f], f, "파일 이름으로 판단", mode="add"))
                    elif kind != "overview":
                        msgs.append(f"{name}: 넣을 곳을 파일 이름으로 정하지 못했습니다 (예: '풍하중', '보정계수', '슬래브' 를 이름에 넣어 주세요)")
                elif low.endswith((".txt", ".docx", ".xlsx", ".xlsm", ".hwp", ".hwpx", ".csv")):
                    p = overview_proposals(f)
                    props += p
                    msgs.append(f"{name}: 개요 항목 {len(p)}개")
                else:
                    msgs.append(f"{name}: 아직 읽지 못하는 형식입니다")
            except Exception as e:  # noqa: BLE001
                msgs.append(f"{name}: 읽기 실패 ({e})")
    return _dedupe(props), msgs


def _prio(p, n):
    p.prio = n
    return p


def _dedupe(props):
    """같은 칸에 값이 여럿이면 믿을 만한 자료 하나만 (도면 > Midas·개요 > 참고 계산서). 첨부(add)는 모두"""
    best = {}
    for i, p in enumerate(props):
        if p.mode == "add":
            continue
        k = p.key
        if k not in best or getattr(p, "prio", 3) < getattr(props[best[k]], "prio", 3):
            best[k] = i
    return [p for i, p in enumerate(props) if p.mode == "add" or best.get(p.key) == i]


def _ref_mod():
    from . import reference
    return reference


def _dw_mod():
    from . import drawings
    return drawings
