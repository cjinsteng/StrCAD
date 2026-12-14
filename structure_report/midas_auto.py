# -*- coding: utf-8 -*-
"""Midas Gen NX API 로 해석을 돌리고, 결과 값과 그림을 보고서 칸에 넣는다 (2장 구조해석 중심).

흐름  run(out_dir, model_path=None, …)
  1  (선택) 모델 열기         POST /doc/OPEN   {"Argument": 경로}
  2  해석 실행                POST /doc/ANAL   {"Assign": {}}
  3  모델 정보                GET  /db/STOR · MATL · STLD · LCOM-GEN · SPLC  → 1장 칸 (규모 · 층고 · 재료 · 하중조합)
  4  단위를 kN · m 로 맞춤    PUT  /db/UNIT  (끝나면 원래 단위로 되돌림)
  5  고유치해석               모델 옆 .XOUT 이 있으면 그 파일, 없으면 POST /post/table  EIGENVALUEMODE
  6  밑면전단력 V · Vt        등가정적 지진 케이스 반력 합(REACTIONG) / 응답스펙트럼은 모델 옆 .MSRX, 없으면 반력 합
  7  풍하중 최상층 변위       STORY_DISPLACEMENT_X · _Y
  8  지진 층간변위비          STORY_DRIFT_X · _Y  × Cd / Ie
  9  그림                     POST /view/CAPTURE  (모델, 모드 형상 1~3, 풍하중 변형, 지진 변위)
 10  받은 값 전부             <out_dir>/midas_결과.json  (검토용)

Midas 는 사용자 PC 에서 켜져 있어야 하고 (Apps > API Settings 가 Connected), 이 프로그램도 같은 PC 에서
돌려야 모델 옆 .XOUT · .MSRX 파일을 읽을 수 있다 (API 만으로도 대부분은 채움).

엔드포인트와 JSON 모양은 MIDAS 공식 파이썬 SDK (midas-gen · midas-civil, PyPI) 에서 확인한 것.
결과 표의 열 이름은 버전에 따라 조금씩 달라서 이름 일부(정규식)로 찾는다.
"""
import base64
import datetime as _dt
import json
import os
import re

from . import midas_api as MA
from .sources import Eigen, Proposal, eigen_proposals, model_proposals, read_msrx, read_xout

TABLE = "/post/table"
CAPTURE = "/view/CAPTURE"


class Options:
    def __init__(self, model_path=None, analyse=True, save_model=False, image_size=(1600, 1000),
                 n_mode_images=3, cd_ie=None, drift_limit=0.015, wind_limit=500, view_angle=(30, 15),
                 anal_timeout=3600):
        self.model_path = model_path          # 열 모델 (.mgb · .mgbx). 없으면 지금 Midas 에 열린 모델
        self.analyse = analyse                # 해석을 다시 돌릴지
        self.save_model = save_model          # 해석 뒤 저장
        self.image_size = image_size          # (가로, 세로) px
        self.n_mode_images = n_mode_images
        self.cd_ie = cd_ie                    # 층간변위 증폭 Cd / Ie (없으면 1.0 으로 두고 알림)
        self.drift_limit = drift_limit
        self.wind_limit = wind_limit          # H / 500
        self.view_angle = view_angle          # 모델 그림 (수평, 수직) 각도
        self.anal_timeout = anal_timeout      # 해석 기다리는 시간 (초)


# ── 도움 함수 ───────────────────────────────────────────
def _dir(name):
    """하중 이름에서 방향 X / Y (EX, EQX, WX+, RY, SPECY …)"""
    n = re.sub(r"\(.*?\)", "", str(name)).upper()
    x = bool(re.search(r"X", n))
    y = bool(re.search(r"Y", n))
    if x and not y:
        return "X"
    if y and not x:
        return "Y"
    return None


def _num(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def _col(head, *pats, exclude=None):
    """열 이름(HEAD)에서 정규식 pats 를 모두 만족하는 첫 열 번호"""
    for i, h in enumerate(head):
        hh = str(h)
        if all(re.search(p, hh, re.I) for p in pats) and not (exclude and re.search(exclude, hh, re.I)):
            return i
    return None


def _cols(head, *pats):
    return [i for i, h in enumerate(head) if all(re.search(p, str(h), re.I) for p in pats)]


def _sub(t, *prefix):
    """SS_Table 의 SUB_TABLES 에서 이름이 prefix 로 시작하는 표"""
    for st in t.get("SUB_TABLES") or []:
        if not isinstance(st, dict):
            continue
        for k, v in st.items():
            kn = re.sub(r"\s", "", k).upper()
            if any(kn.startswith(p) for p in prefix) and isinstance(v, dict):
                return v
    return None


class Run:
    """한 번 실행 — 단계마다 실패해도 다음 단계로 넘어가고 메시지를 남긴다"""
    def __init__(self, client, out_dir, opt=None, log=print):
        self.c = client
        self.out = out_dir
        self.img_dir = os.path.join(out_dir, "midas_그림")
        self.opt = opt or Options()
        self.log = log or (lambda s: None)
        self.props, self.msgs = [], []
        self.raw = {"시각": _dt.datetime.now().isoformat(timespec="seconds"), "base_url": client.base}
        self.st_cases, self.rs_cases, self.stories = [], [], []
        self.src = "Midas API"
        self.model_path = self.opt.model_path

    # ── 공통 ──
    def _p(self, key, value, note, mode="set"):
        pr = Proposal(key, value, self.src, note, mode)
        pr.prio = 2               # 도면(1) 다음, 참고 계산서(5) 보다 앞
        self.props.append(pr)

    def _step(self, name, fn):
        self.log(f"▶ {name}")
        try:
            fn()
        except MA.MidasAPIError as e:
            self.msgs.append(f"{name}: {e}")
            self.log(f"  ! {e}")
        except Exception as e:  # noqa: BLE001  (결과 모양이 예상과 다를 때 등)
            self.msgs.append(f"{name}: 처리 실패 ({type(e).__name__}: {e})")
            self.log(f"  ! {type(e).__name__}: {e}")

    def table(self, ttype, cases=None, extra=None):
        arg = {"TABLE_NAME": "SS_Table", "TABLE_TYPE": ttype, "STYLES": {"FORMAT": "Fixed", "PLACE": 5}}
        if cases:
            arg["LOAD_CASE_NAMES"] = list(cases)
        if extra:
            arg.update(extra)
        d = self.c.post(TABLE, {"Argument": arg}, timeout=600)
        t = d.get("SS_Table")
        if t is None:
            t = next((v for v in d.values() if isinstance(v, dict)), {})
        self.raw.setdefault("tables", {})[ttype + ("" if not cases else " " + ",".join(cases))] = t
        return t

    def capture(self, fname, result_graphic=None, mode="pre", angle=None):
        a = {"SET_MODE": mode, "SET_HIDDEN": True, "WIDTH": self.opt.image_size[0], "HEIGHT": self.opt.image_size[1]}
        if angle:
            a["ANGLE"] = {"HORIZONTAL": angle[0], "VERTICAL": angle[1]}
        if result_graphic:
            a["SET_MODE"] = "post"
            a["RESULT_GRAPHIC"] = result_graphic
        d = self.c.post(CAPTURE, {"Argument": a}, timeout=300)
        b64 = d.get("base64String")
        if not b64:
            raise MA.MidasAPIError(f"{fname}: 그림이 오지 않았습니다 ({str(d)[:120]})")
        os.makedirs(self.img_dir, exist_ok=True)
        p = os.path.join(self.img_dir, fname)
        with open(p, "wb") as fp:
            fp.write(base64.b64decode(b64))
        return p

    @staticmethod
    def _display():
        return {"CONTOUR": {"OPT_CHECK": True, "NUM_OF_COLOR": 12, "COLOR_TYPE": "rgb"},
                "DEFORM": {"OPT_CHECK": True, "SCALE_FACTOR": 1.0, "REL_DISP": False, "REAL_DISP": False,
                           "REAL_DEFORM": False},
                "LEGEND": {"OPT_CHECK": True, "POSITION": "right", "VALUE_EXP": False, "DECIMAL_PT": 2},
                "VALUES": {"OPT_CHECK": False, "VALUE_EXP": False, "DECIMAL_PT": 2, "SET_ORIENT": 0},
                "UNDEFORMED": {"OPT_CHECK": True}}

    # ── 1 · 2 모델 열기 · 해석 ──
    def open_model(self):
        p = os.path.abspath(self.model_path)
        self.c.post("/doc/OPEN", {"Argument": p}, timeout=600)
        self.msgs.append(f"모델 열기: {os.path.basename(p)}")

    def analyse(self):
        self.c.post("/doc/ANAL", {"Assign": {}}, timeout=self.opt.anal_timeout)
        self.msgs.append("해석 실행 완료")
        if self.opt.save_model:
            self.c.post("/doc/SAVE", {"Argument": {}}, timeout=600)

    # ── 3 모델 정보 ──
    def model_info(self):
        mm = MA.read_model(self.c)
        self.stories = mm.stories
        self.raw["stories"] = mm.stories
        for p in model_proposals(mm, self.src):
            p.prio = 2
            p.note = (p.note + " · " if p.note else "") + "Midas Gen NX 에서 API 로 읽음"
            self.props.append(p)
        for _, v in self.c.get("STLD").items():
            nm, ty = str(v.get("NAME", "")), str(v.get("TYPE", "")).upper()
            self.st_cases.append((nm, ty))
        try:
            for _, v in self.c.get("SPLC").items():
                nm = str(v.get("NAME", ""))
                d = _dir(nm)
                if d is None:
                    ang = _num(v.get("ANGLE"))
                    d = "X" if ang in (0.0, 180.0) else ("Y" if ang in (90.0, 270.0) else None)
                self.rs_cases.append((nm, d))
        except MA.MidasAPIError:
            pass
        self.raw["static_cases"], self.raw["rs_cases"] = self.st_cases, self.rs_cases
        self.msgs.append(f"모델: 층 {len(mm.stories)}개 · 재료 {len(mm.materials)}개 · 하중조합 {len(mm.combos)}개 · "
                         f"정적 하중 {len(self.st_cases)}개 · 응답스펙트럼 {len(self.rs_cases)}개")
        if not self.model_path:
            try:
                info = self.c._req("GET", "/ope/PROJECTSTATUS")
                self.raw["project_status"] = info
                fp = _find_path(info)
                if fp:
                    self.model_path = fp
            except MA.MidasAPIError:
                pass

    def seismic_static(self):
        return [(n, _dir(n)) for n, t in self.st_cases if t.startswith("E") or re.match(r"^(E|EQ)[XY]", n, re.I)]

    def wind(self):
        return [(n, _dir(n)) for n, t in self.st_cases if t.startswith("W") or re.match(r"^W[XY]", n, re.I)]

    # ── 4 단위 ──
    def set_unit(self):
        try:
            self.old_unit = self.c.get("UNIT")
        except MA.MidasAPIError:
            self.old_unit = None
        u = {"FORCE": "KN", "DIST": "M"}
        if self.old_unit:
            first = next(iter(self.old_unit.values()))
            u = dict(first, FORCE="KN", DIST="M")
        self.c.put("/db/UNIT", {"Assign": {"1": u}})

    def restore_unit(self):
        if getattr(self, "old_unit", None):
            self.c.put("/db/UNIT", {"Assign": self.old_unit})

    # ── 5 고유치 ──
    def eigen(self):
        xo = _side_file(self.model_path, ".XOUT")
        if xo:
            eg = read_xout(xo)
            if eg.modes:
                for p in eigen_proposals(eg, xo):
                    p.prio = 2
                    p.note = (p.note + " · " if p.note else "") + "해석 후 모델 옆 XOUT 파일"
                    self.props.append(p)
                self.raw["eigen_source"] = xo
                self.msgs.append(f"고유치: XOUT 에서 모드 {len(eg.modes)}개, T1 = {eg.modes[0][2]:.3f} sec")
                self.n_modes = len(eg.modes)
                return
        n = 30
        try:
            for _, v in self.c.get("EIGV").items():
                for k, x in v.items():
                    if "FREQ" in k.upper() and isinstance(x, int) and x > 0:
                        n = x
        except MA.MidasAPIError:
            pass
        t = self.table("EIGENVALUEMODE", extra={"MODES": [f"Mode{i}" for i in range(1, n + 1)],
                                                "COMPONENTS": ["Node", "Mode", "UX", "UY", "UZ", "RX", "RY", "RZ"]})
        eg = parse_eigen(t)
        if not eg.modes:
            raise MA.MidasAPIError("고유치 결과 표에서 모드를 찾지 못했습니다 (고유치해석 조건 · 해석 여부 확인)")
        for p in eigen_proposals(eg, self.src):
            p.prio = 2
            p.note = (p.note + " · " if p.note else "") + "POST /post/table EIGENVALUEMODE"
            self.props.append(p)
        self.n_modes = len(eg.modes)
        self.msgs.append(f"고유치: API 에서 모드 {len(eg.modes)}개, T1 = {eg.modes[0][2]:.3f} sec")

    # ── 6 밑면전단력 ──
    def _base_shear(self, cases, kind):
        """{방향: (값, 케이스)}  반력 합 (FX 또는 FY)"""
        out = {}
        names = [f"{n}({kind})" for n, _ in cases]
        t = self.table("REACTIONG", names)
        head, data = t.get("HEAD") or [], t.get("DATA") or []
        cl = _col(head, r"^load") if head else None
        fx, fy = _col(head, r"^FX"), _col(head, r"^FY")
        if cl is None or fx is None or fy is None:
            raise MA.MidasAPIError(f"반력 표 열을 찾지 못했습니다 ({head[:8]})")
        sums = {}
        for r in data:
            lc = str(r[cl])
            s = sums.setdefault(lc, [0.0, 0.0])
            s[0] += _num(r[fx]) or 0.0
            s[1] += _num(r[fy]) or 0.0
        for n, d in cases:
            s = next((v for k, v in sums.items() if k.split("(")[0].strip() == n), None)
            if not s:
                continue
            d = d or ("X" if abs(s[0]) >= abs(s[1]) else "Y")
            val = abs(s[0] if d == "X" else s[1])
            if val > out.get(d, (0, ""))[0]:
                out[d] = (val, n)
        return out

    def base_shear(self):
        eq = self.seismic_static()
        V = self._base_shear(eq, "ST") if eq else {}
        Vt, how = {}, ""
        ms = _side_file(self.model_path, ".MSRX")
        if ms and self.rs_cases:
            rs = read_msrx(ms)
            for case, rows in sorted(rs.items()):
                if not rows:
                    continue
                base = min(rows, key=lambda r: r[1])
                nm, d = self.rs_cases[case - 1] if 0 < case <= len(self.rs_cases) else (f"RS{case}", None)
                vx, vy = abs(base[2]), abs(base[3])
                d = d or ("X" if vx >= vy else "Y")
                v = vx if d == "X" else vy
                if v > Vt.get(d, (0, ""))[0]:
                    Vt[d] = (v, nm)
            how = "Vt = MSRX 모드조합 밑면 층전단력"
        elif self.rs_cases:
            Vt = self._base_shear(self.rs_cases, "RS")
            how = "Vt = 응답스펙트럼 반력 합 (절점마다 모드조합한 값의 합이라 실제보다 클 수 있음 → Midas Story Shear 표로 확인)"
        self.raw["V"], self.raw["Vt"] = V, Vt
        if not V and not Vt:
            raise MA.MidasAPIError("지진 하중케이스(등가정적 E* · 응답스펙트럼)를 찾지 못했습니다")
        rows = []
        for d in ("X", "Y"):
            v, vt = V.get(d, (None, ""))[0], Vt.get(d, (None, ""))[0]
            cm = f"{max(0.85 * v / vt, 1.0):.3f}" if v and vt else ""
            rows.append(["", f"{d} 방향", f"{v:,.1f}" if v else "", f"{vt:,.1f}" if vt else "", cm])
        note = (f"V = 등가정적 지진 반력 합 ({', '.join(f'{d}:{c}' for d, (_, c) in sorted(V.items()))}) · "
                + (how or "Vt 없음") + (f" ({', '.join(f'{d}:{c}' for d, (_, c) in sorted(Vt.items()))})" if Vt else ""))
        self._p("scale_tbl", rows, note)
        self.msgs.append("밑면전단력: " + ", ".join(f"{r[1]} V={r[2] or '-'} Vt={r[3] or '-'} Cm={r[4] or '-'}"
                                                   for r in rows))

    # ── 7 풍하중 변위 ──
    def _story_rows(self, ttype, case, extra=None):
        t = self.table(ttype, [case], extra)
        return t.get("HEAD") or [], t.get("DATA") or []

    def wind_disp(self):
        wc = self.wind()
        if not wc:
            raise MA.MidasAPIError("풍하중 케이스(TYPE W 또는 이름 WX · WY)를 찾지 못했습니다")
        best = {}
        for n, d in wc:
            for dd in ([d] if d else ["X", "Y"]):
                head, data = self._story_rows(f"STORY_DISPLACEMENT_{dd}", f"{n}(ST)")
                lv = _col(head, r"level|elev")
                ci = (_col(head, r"max", r"disp") or _col(head, r"disp", exclude=r"drift|ratio|avg|aver"))
                if ci is None:
                    continue
                vals = [(_num(r[lv]) if lv is not None else 0.0, abs(_num(r[ci]) or 0.0), r) for r in data]
                if not vals:
                    continue
                top = max(vals, key=lambda x: (x[0] or 0.0, x[1]))
                mm = top[1] * 1000.0
                if mm > best.get(dd, (0, ""))[0]:
                    best[dd] = (mm, n)
        if not best:
            raise MA.MidasAPIError("층 변위 표에서 값을 찾지 못했습니다")
        st = self.stories
        ground = next((lv for n, lv in st if re.match(r"^1F$|^F1$", n, re.I)), 0.0) if st else 0.0
        H = (st[-1][1] - ground) if st else None
        rows = []
        for d in ("X", "Y"):
            mm = best.get(d, (None, ""))[0]
            note = ""
            if mm is not None and H:
                lim = H * 1000 / self.opt.wind_limit
                note = f"H/{self.opt.wind_limit} = {lim:.1f} mm → {'O.K' if mm <= lim else 'N.G'}"
            rows.append(["", f"{d} 방향", f"{H:.2f}" if H else "", f"{mm:.2f}" if mm is not None else "", note])
        self.raw["wind_top_disp_mm"] = best
        self._p("wdisp_tbl", rows, "최상층 변위 = STORY_DISPLACEMENT 표 최상층 값 ("
                + ", ".join(f"{d}:{c}" for d, (_, c) in sorted(best.items())) + ")")
        self.msgs.append("풍하중 최상층 변위: " + ", ".join(f"{d} {v:.2f} mm" for d, (v, _) in sorted(best.items())))

    # ── 8 층간변위비 ──
    def drift(self):
        cases = [(f"{n}(RS)", d) for n, d in self.rs_cases] or [(f"{n}(ST)", d) for n, d in self.seismic_static()]
        if not cases:
            raise MA.MidasAPIError("지진 하중케이스를 찾지 못했습니다")
        amp = self.opt.cd_ie or 1.0
        best = {}
        for cname, d in cases:
            for dd in ([d] if d else ["X", "Y"]):
                head, data = self._story_rows(
                    f"STORY_DRIFT_{dd}", cname,
                    {"SET_STORY_DRIFT_PARAMS": {"RESPONSE_MOD_FACTOR_CHECK": True, "RESPONSE_MOD_FACTOR_VALUE": 1,
                                                "SCALE_FACTOR_VALUE": 1, "ALLOWABLE_RATIO": self.opt.drift_limit}})
                ci = _col(head, r"drift", r"ratio", exclude=r"allow") or _col(head, r"ratio", exclude=r"allow")
                si = _col(head, r"^story|^층")
                if ci is None:
                    continue
                for r in data:
                    v = _num(r[ci])
                    if v is None:
                        continue
                    v = abs(v) * amp
                    if v > best.get(dd, (0, "", ""))[0]:
                        best[dd] = (v, cname, str(r[si]) if si is not None else "")
        if not best:
            raise MA.MidasAPIError("층간변위 표에서 값을 찾지 못했습니다")
        lim = self.opt.drift_limit
        rows = [["", f"{d} 방향", f"{best[d][0]:.5f}" if d in best else "",
                 (f"{best[d][2]} · {best[d][1]} · {'O.K' if best[d][0] <= lim else 'N.G'}" if d in best else "")]
                for d in ("X", "Y")]
        self.raw["drift"] = best
        note = (f"STORY_DRIFT 표 최대값 × Cd/Ie = {amp:g}" if self.opt.cd_ie else
                "STORY_DRIFT 표 최대값 (Cd/Ie 를 몰라 곱하지 않음 → 지진하중 칸의 Cd · IE 를 넣고 다시 실행)")
        self._p("sdrift_tbl", rows, note)
        self._p("sdrift_limit", f"{lim:g}", "실행 옵션의 허용 층간변위비")
        if not self.opt.cd_ie:
            self.msgs.append("층간변위비: Cd/Ie 를 몰라 그대로 넣었습니다 (지진하중 칸에 Cd · IE 를 넣으면 곱함)")
        self.msgs.append("층간변위비: " + ", ".join(f"{d} {v:.5f} ({s})" for d, (v, _, s) in sorted(best.items())))

    # ── 9 그림 ──
    def images(self):
        got = []
        try:
            p = self.capture("모델.png", mode="pre", angle=self.opt.view_angle)
            self._p("anal_model", p, "POST /view/CAPTURE (전처리 화면, 숨은선 · 3차원 단면)")
            got.append(p)
        except MA.MidasAPIError as e:
            self.msgs.append(f"모델 그림: {e}")
        modes = []
        for i in range(1, min(self.opt.n_mode_images, getattr(self, "n_modes", 3)) + 1):
            g = {"CURRENT_MODE": "VibrationModeShapes", "LOAD_CASE_COMB": {"NAME": f"Mode{i}"},
                 "COMPONENTS": {"COMP": "Md-XYZ"},
                 "TYPE_OF_DISPLAY": {"VALUES": self._display()["VALUES"], "MODE_SHAPE": {"OPT_CHECK": True},
                                     "UNDEFORMED": {"OPT_CHECK": True}, "LEGEND": self._display()["LEGEND"],
                                     "CONTOUR": self._display()["CONTOUR"]}}
            try:
                modes.append(self.capture(f"모드{i}.png", g, angle=self.opt.view_angle))
            except MA.MidasAPIError as e:
                self.msgs.append(f"모드 {i} 그림: {e}")
                break
        if modes:
            joined = _join_images(modes, os.path.join(self.img_dir, "모드형상.png"))
            self._p("eigen_img", joined, f"모드 1~{len(modes)} 형상 (POST /view/CAPTURE VibrationModeShapes)")
            got += modes
        files = []
        for n, d in self.wind():
            comp = f"D{d}" if d else "DXY"
            g = {"CURRENT_MODE": "DeformedShape",
                 "LOAD_CASE_COMB": {"TYPE": "ST", "NAME": n, "MINMAX": "Max", "STEP_INDEX": 2},
                 "COMPONENTS": {"COMP": comp, "OPT_LOCAL_CHECK": False},
                 "TYPE_OF_DISPLAY": {k: v for k, v in self._display().items() if k != "CONTOUR"}}
            try:
                files.append(self.capture(f"풍하중변형_{_safe(n)}.png", g, angle=self.opt.view_angle))
            except MA.MidasAPIError as e:
                self.msgs.append(f"풍하중 변형 그림 {n}: {e}")
        for n, d in self.rs_cases:
            g = {"CURRENT_MODE": "DisplacementContour",
                 "LOAD_CASE_COMB": {"TYPE": "RS", "NAME": n, "MINMAX": "Max", "STEP_INDEX": 2},
                 "COMPONENTS": {"COMP": f"D{d}" if d else "DXY", "OPT_LOCAL_CHECK": False},
                 "TYPE_OF_DISPLAY": self._display()}
            try:
                files.append(self.capture(f"지진변위_{_safe(n)}.png", g, angle=self.opt.view_angle))
            except MA.MidasAPIError as e:
                self.msgs.append(f"지진 변위 그림 {n}: {e}")
        if files:
            self._p("drift_files", files, "풍하중 변형 · 응답스펙트럼 변위 그림 (POST /view/CAPTURE)", mode="add")
            got += files
        self.msgs.append(f"그림 {len(got)}장 → {self.img_dir}")

    # ── 전체 ──
    def run(self):
        if self.model_path:
            self._step("모델 열기", self.open_model)
        if self.opt.analyse:
            self._step("해석", self.analyse)
        self._step("모델 정보", self.model_info)
        self._step("단위 kN·m", self.set_unit)
        try:
            self._step("고유치해석 결과", self.eigen)
            self._step("밑면전단력 · 보정계수", self.base_shear)
            self._step("풍하중 변위", self.wind_disp)
            self._step("층간변위비", self.drift)
            self._step("그림", self.images)
        finally:
            self._step("단위 되돌리기", self.restore_unit)
        # 모델 정보의 풍하중 표(H 만)는 해석 결과 표가 있으면 뺀다
        if any(p.key == "wdisp_tbl" and p.source == self.src and "STORY_DISPLACEMENT" in p.note for p in self.props):
            self.props = [p for p in self.props if not (p.key == "wdisp_tbl" and "STORY_DISPLACEMENT" not in p.note)]
        os.makedirs(self.out, exist_ok=True)
        self.raw["messages"] = self.msgs
        self.raw["proposals"] = [{"key": p.key, "value": p.value, "note": p.note} for p in self.props]
        with open(os.path.join(self.out, "midas_결과.json"), "w", encoding="utf-8") as fp:
            json.dump(self.raw, fp, ensure_ascii=False, indent=1, default=str)
        return self.props, self.msgs


def parse_eigen(t):
    """EIGENVALUEMODE 표(SUB_TABLES) → sources.Eigen"""
    eg = Eigen()
    ev = _sub(t, "EIGENVALUEANALYSIS")
    if ev:
        h = ev.get("HEAD") or []
        cm = _col(h, r"^mode")
        cp = _col(h, r"period")
        ch = _col(h, r"cycle|hz") if _col(h, r"cycle|hz") is not None else None
        for r in ev.get("DATA") or []:
            no = _num(r[cm]) if cm is not None else None
            per = _num(r[cp]) if cp is not None else None
            if no is None or not per:
                continue
            hz = _num(r[ch]) if ch is not None else 1.0 / per
            eg.modes.append((int(no), hz, per))
    ms = _sub(t, "MODALPARTICIPATIONMASSESPRINTOUT(1)", "MODALPARTICIPATIONMASS")
    if ms:
        h = ms.get("HEAD") or []
        cm = _col(h, r"^mode")

        def pair(*pat):
            ii = _cols(h, *pat)
            m = [i for i in ii if not re.search(r"sum", str(h[i]), re.I)]
            s = [i for i in ii if re.search(r"sum", str(h[i]), re.I)]
            if m and s:
                return m[0], s[0]
            if len(ii) >= 2:
                return ii[0], ii[1]
            return (ii[0], None) if ii else (None, None)
        x, y, rz = pair(r"TRAN.?X|^UX"), pair(r"TRAN.?Y|^UY"), pair(r"ROTN.?Z|^RZ")
        for r in ms.get("DATA") or []:
            no = _num(r[cm]) if cm is not None else None
            if no is None:
                continue
            g = (lambda i: (_num(r[i]) or 0.0) if i is not None else 0.0)
            eg.mass[int(no)] = (g(x[0]), g(x[1]), g(y[0]), g(y[1]), g(rz[0]), g(rz[1]))
    return eg


def _find_path(d):
    """PROJECTSTATUS 응답 안의 모델 파일 경로 (있으면)"""
    if isinstance(d, dict):
        for v in d.values():
            r = _find_path(v)
            if r:
                return r
    elif isinstance(d, list):
        for v in d:
            r = _find_path(v)
            if r:
                return r
    elif isinstance(d, str) and re.search(r"\.mgbx?$|\.mcbx?$", d, re.I):
        return d
    return None


def _side_file(model_path, ext):
    """모델 옆 같은 이름의 결과 파일 (예 모델.XOUT) — 모델보다 새 것만"""
    if not model_path:
        return None
    base = os.path.splitext(model_path)[0]
    for e in (ext, ext.lower()):
        p = base + e
        if os.path.exists(p):
            if os.path.exists(model_path) and os.path.getmtime(p) + 5 < os.path.getmtime(model_path):
                return None
            return p
    return None


def _safe(s):
    return re.sub(r'[\\/:*?"<>|\s]+', "_", str(s))[:40]


def _join_images(paths, out):
    """모드 형상 그림 여러 장 → 가로로 한 장 (PIL 없으면 첫 장)"""
    try:
        from PIL import Image
    except ImportError:
        return paths[0]
    ims = [Image.open(p).convert("RGB") for p in paths]
    if len(ims) == 1:
        return paths[0]
    h = min(im.height for im in ims)
    ims = [im.resize((int(im.width * h / im.height), h)) for im in ims]
    canvas = Image.new("RGB", (sum(im.width for im in ims) + 10 * (len(ims) - 1), h), "white")
    x = 0
    for im in ims:
        canvas.paste(im, (x, 0))
        x += im.width + 10
    canvas.save(out)
    return out


def run(out_dir, opt=None, client=None, log=print):
    """Midas API 로 해석 → (Proposal 목록, 메시지 목록). 키가 없으면 MidasAPIError"""
    c = client or MA.Client(timeout=60)
    return Run(c, out_dir, opt, log).run()


def cd_ie_from(project, pid):
    """보고서 지진하중 칸의 Cd · IE → Cd/Ie (둘 다 숫자일 때만)"""
    from .project import full_key
    cd = _num(project.get(full_key(pid, "seis_cd")))
    ie = _num(project.get(full_key(pid, "seis_ie")))
    return cd / ie if cd and ie else None


__all__ = ["Options", "Run", "run", "parse_eigen", "cd_ie_from"]
