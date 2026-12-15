"""
basic_design/rc/column_calc.py
RC Column Lite — 사각 · 원형 기둥 단면 검토 (Tk 비의존 계산 + 계산서 + 그림)

  · 축력 + 2축 휨   변형률 적합 해석 (중립축 각도 · 깊이를 찾아 Pu 일정 단면에서 작용 모멘트 방향의 강도)
                     등가직사각형 응력블록 0.85·η·fck, β1 · εcu (KDS 14 20 20 표 4.1-2), 압축측 철근 위치 콘크리트 공제
                     φ = εt 에 따라 0.65(압축지배, 띠철근) ~ 0.85(인장지배)
                     φPn,max = 0.80·φ·[0.85·η·fck·(Ag − Ast) + fy·Ast]
  · 세장효과 (횡구속 골조)  KLu/r ≤ 34 − 12(M1/M2) (≤ 40) 이면 무시, 넘으면 모멘트 확대
                     δns = Cm / (1 − Pu/(0.75·Pc)) ≥ 1.0,  Pc = π²EI/(KLu)²,  EI = 0.4·Ec·Ig/(1 + βdns)
                     Cm = 0.6 + 0.4·M1/M2,  M2 ≥ Pu·(15 + 0.03h)
  · 원형 기둥  D, 주근 n 개 등간격(위에서 시작), 띠철근(φ 0.65 · 0.80) / 나선철근(φ 0.70 · 0.85, ρs 검토),
               Mu = √(Mux² + Muy²), r = 0.25D, 전단 bw = D · d = 0.8D, Vu = √(Vux² + Vuy²)
  · 2단 배근   1단 · 2단 개수(Row) · 직경, 단 사이 중심 간격 s12 (2단은 안쪽으로 s12)
  · 전단      Vc = (1/6)(1 + Nu/(14Ag))·λ·√fck·bw·d,  Vs = Av·fyt·d/s ≤ (2/3)√fck·bw·d
  · 띠철근    간격 ≤ min(16db, 48dt, 최소 치수),  보강띠(크로스타이): 모서리 · 하나 건너 · 순간격 150 mm 초과 시
  · 철근비    0.01 ≤ ρ ≤ 0.08,  주근 순간격 ≥ max(40, 1.5db)

단위: 길이 mm, 힘 kN, 모멘트 kN·m, 강도 MPa (내부 계산은 N · mm)
"""
import math

from ..report import Report, fonts
from .. import theme as T
from . import slab_calc as S
from . import beam_calc as B

DESIGN_CODE = "KDS 14 20 20 : 2022  (KDS 41 20 00)"
TIE_LIST = ["D10", "D13", "D16"]
SHEAR_OPTS = ["전체전단근사용", "외곽후프만 사용"]
HOOP_TYPES = ["띠철근", "나선철근"]
EC_CODES = ["KDS 2021 (fck+Δf)", "KCI 2007 (fck+8)"]
ES = 200000.0
N_LC = 10


class ColumnInputError(ValueError):
    pass


# ── 배근 ────────────────────────────────────────────────────
def bar_layout(cx, cy, n, rows, e):
    """사각 한 단의 주근 좌표 [(x, y)]  (도심 원점, x: Cx 방향, y: Cy 방향, e: 면에서 철근 중심까지).
    rows = Cy 방향 한 줄(좌·우 면)의 철근 수(모서리 포함), Cx 면(상·하)의 철근 수 nx = (n − 2(rows − 2)) / 2"""
    nx2 = n - 2 * (rows - 2)
    if rows < 2 or nx2 < 4 or nx2 % 2:
        ok = sorted({2 * a + 2 * (rows - 2) for a in range(2, 12)})
        raise ColumnInputError(f"주근 {n}EA - {rows}Row 는 배치할 수 없습니다.\n"
                               f"{rows}Row 로 가능한 개수: {', '.join(map(str, ok[:8]))} …")
    nx = nx2 // 2
    if cx - 2 * e <= 0 or cy - 2 * e <= 0:
        raise ColumnInputError("단면이 작아 철근을 배치할 수 없습니다 (피복 · 2단 간격 확인).")
    xs = [-cx / 2 + e + i * (cx - 2 * e) / (nx - 1) for i in range(nx)]
    ys = [-cy / 2 + e + j * (cy - 2 * e) / (rows - 1) for j in range(rows)]
    pts = [(x, ys[0]) for x in xs] + [(x, ys[-1]) for x in xs]
    for y in ys[1:-1]:
        pts += [(xs[0], y), (xs[-1], y)]
    return pts, nx, xs, ys


def circle_layout(n, radius):
    """원형 한 단: 위(90°)에서 시작해 같은 간격"""
    if radius <= 0:
        raise ColumnInputError("단면이 작아 철근을 배치할 수 없습니다 (피복 · 2단 간격 확인).")
    return [(radius * math.cos(math.radians(90 + 360.0 * k / n)), radius * math.sin(math.radians(90 + 360.0 * k / n)))
            for k in range(n)]


def circle_poly(d, m=96):
    """원을 m 각형으로 — 면적이 원과 같도록 반지름 보정"""
    rad = d / 2 * math.sqrt(2 * math.pi / (m * math.sin(2 * math.pi / m)))
    return [(rad * math.cos(2 * math.pi * k / m), rad * math.sin(2 * math.pi * k / m)) for k in range(m)]


def supported_interior(coords, db):
    """한 면의 철근 좌표(정렬) → 보강띠로 지지해야 할 내부 철근 인덱스.
    모서리는 지지, 지지 안 된 철근이 연달아 오면 안 되고(하나 건너), 양옆 철근과 순간격 150 mm 이하일 때만 지지 생략"""
    n = len(coords)
    sup = [0]
    for i in range(1, n - 1):
        if i - sup[-1] >= 2:
            sup.append(i)
        elif coords[i] - coords[sup[-1]] - db > 150.0 or coords[i + 1] - coords[i] - db > 150.0:
            sup.append(i)
    return [i for i in sup if 0 < i < n - 1]


# ── 단면 해석 ───────────────────────────────────────────────
def _clip(poly, nx, ny, t0):
    """다각형을 n·p ≥ t0 쪽으로 자른 다각형"""
    out = []
    m = len(poly)
    for k in range(m):
        p, q = poly[k], poly[(k + 1) % m]
        fp, fq = nx * p[0] + ny * p[1] - t0, nx * q[0] + ny * q[1] - t0
        if fp >= 0:
            out.append(p)
        if (fp >= 0) != (fq >= 0):
            r = fp / (fp - fq)
            out.append((p[0] + r * (q[0] - p[0]), p[1] + r * (q[1] - p[1])))
    return out


def _area_centroid(poly):
    a = cx = cy = 0.0
    m = len(poly)
    if m < 3:
        return 0.0, 0.0, 0.0
    for k in range(m):
        x0, y0 = poly[k]
        x1, y1 = poly[(k + 1) % m]
        cr = x0 * y1 - x1 * y0
        a += cr
        cx += (x0 + x1) * cr
        cy += (y0 + y1) * cr
    a *= 0.5
    if abs(a) < 1e-9:
        return 0.0, 0.0, 0.0
    return abs(a), cx / (6 * a), cy / (6 * a)


class Section:
    """poly: 콘크리트 외곽 다각형, bars: [(x, y, 면적)], spiral: 나선철근(φ 0.70, Pn,max 0.85) 여부"""

    def __init__(self, poly, bars, fck, fy, spiral=False):
        self.poly, self.bars, self.fck, self.fy = poly, bars, fck, fy
        self.eta, self.beta1, self.ecu = S.stress_block(fck)
        self.fc = 0.85 * self.eta * fck
        self.ag = _area_centroid(poly)[0]
        self.ast = sum(a for _, _, a in bars)
        self.ey, self.etl, _ = S.strain_limits(fy)
        self.spiral = spiral
        self.phic = 0.70 if spiral else 0.65
        self.kmax = 0.85 if spiral else 0.80
        self.po = self.fc * (self.ag - self.ast) + fy * self.ast
        self.pn_max = self.kmax * self.po
        self.phi_pmax = self.phic * self.pn_max

    def phi(self, eps_t):
        if eps_t <= self.ey:
            return self.phic
        if eps_t >= self.etl:
            return 0.85
        return self.phic + (0.85 - self.phic) * (eps_t - self.ey) / (self.etl - self.ey)

    def state(self, alpha, c):
        """중립축: 압축 방향 단위벡터 n = (cos α, sin α), 압축연단에서 깊이 c.
        반환 Pn, Mnx(x축 회전, +y 압축), Mny(y축 회전, +x 압축), εt, φ"""
        nx, ny = math.cos(alpha), math.sin(alpha)
        tmax = max(nx * x + ny * y for x, y in self.poly)
        a = min(self.beta1 * c, 1e9)
        cpoly = _clip(self.poly, nx, ny, tmax - a)
        ac, gx, gy = _area_centroid(cpoly)
        P = self.fc * ac
        Mx = P * gy
        My = P * gx
        eps_t = -1e9
        for x, y, ab in self.bars:
            dist = tmax - (nx * x + ny * y)
            eps = self.ecu * (c - dist) / c
            fs = max(-self.fy, min(self.fy, ES * eps))
            if dist <= a:
                fs -= self.fc
            F = fs * ab
            P += F
            Mx += F * y
            My += F * x
            eps_t = max(eps_t, -eps)
        return P, Mx, My, eps_t, self.phi(eps_t)

    def design(self, alpha, c):
        P, Mx, My, et, ph = self.state(alpha, c)
        return min(ph * P, self.phi_pmax), ph * Mx, ph * My, et, ph, P, Mx, My

    def at_load(self, alpha, pu):
        """주어진 α 에서 φPn = Pu 인 c → (φMnx, φMny, c, φ, εt, Mnx, Mny). 불가하면 None"""
        lo, hi = 1.0, 1e6
        if self.design(alpha, hi)[0] < pu or self.design(alpha, lo)[0] > pu:
            return None
        for _ in range(60):
            mid = math.sqrt(lo * hi)
            if self.design(alpha, mid)[0] < pu:
                lo = mid
            else:
                hi = mid
            if hi / lo < 1.0 + 1e-7:
                break
        d = self.design(alpha, hi)
        return d[1], d[2], hi, d[4], d[3], d[6], d[7]


def _ang(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def capacity(sec, pu, mux, muy, n_alpha=144):
    """Pu 일정 단면에서 작용 모멘트 방향 ψ 의 설계 휨강도.
    반환 dict(ratio, phi_mx, phi_my, alpha, c, phi, eps_t, contour[(φMx, φMy, Mnx, Mny)])"""
    contour = []
    pts = []
    for k in range(n_alpha):
        al = 2 * math.pi * k / n_alpha
        r = sec.at_load(al, pu)
        if r is None:
            return None
        contour.append((r[0], r[1], r[5], r[6]))
        pts.append((al, r))
    mu = math.hypot(mux, muy)
    if mu < 1e-9:
        best = min(pts, key=lambda t: math.hypot(t[1][0], t[1][1]))
        al, r = best
        return {"ratio": 0.0, "phi_mx": r[0], "phi_my": r[1], "alpha": al, "c": r[2], "phi": r[3], "eps_t": r[4],
                "contour": contour}
    psi = math.atan2(muy, mux)

    def diff(al):
        r = sec.at_load(al, pu)
        return _ang(math.atan2(r[1], r[0]) - psi), r
    best = None
    for k in range(n_alpha):
        a0, a1 = pts[k][0], pts[(k + 1) % n_alpha][0] + (2 * math.pi if k == n_alpha - 1 else 0)
        r0, r1 = pts[k][1], pts[(k + 1) % n_alpha][1]
        d0 = _ang(math.atan2(r0[1], r0[0]) - psi)
        d1 = _ang(math.atan2(r1[1], r1[0]) - psi)
        if abs(d0) < 1e-12:
            best = (a0, r0)
            break
        if d0 * d1 < 0 and abs(d0 - d1) < math.pi:
            lo, hi = a0, a1
            dlo = d0
            r = r0
            for _ in range(40):
                mid = (lo + hi) / 2
                dm, r = diff(mid)
                if dm * dlo <= 0:
                    hi = mid
                else:
                    lo, dlo = mid, dm
            best = (hi, r)
            break
    if best is None:
        best = min(pts, key=lambda t: abs(_ang(math.atan2(t[1][1], t[1][0]) - psi)))
    al, r = best
    cap = math.hypot(r[0], r[1])
    return {"ratio": mu / cap if cap > 0 else 99.0, "phi_mx": r[0], "phi_my": r[1], "alpha": al, "c": r[2],
            "phi": r[3], "eps_t": r[4], "contour": contour, "cap": cap}


def pm_curve(sec, alpha, n=90):
    """α 방향 P-M 곡선 [(Pn, Mn, φPn, φMn)]  (M = 작용 방향 크기)"""
    out = []
    for k in range(n + 1):
        c = 10 ** (0.3 + 5.7 * k / n)                  # 2 mm ~ 1e6 mm
        P, Mx, My, et, ph = sec.state(alpha, c)
        out.append((min(P, sec.pn_max), math.hypot(Mx, My), min(ph * P, sec.phi_pmax), ph * math.hypot(Mx, My)))
    t = -sec.fy * sec.ast
    out.insert(0, (t, 0.0, 0.85 * t, 0.0))
    return out


# ── 설계 ────────────────────────────────────────────────────
def slender(pu, m2, m1m2, h, r, ig, klu, ec, beta_d):
    """한 방향 세장효과 (h: 그 방향 단면 깊이, r: 회전반경, ig: 단면2차모멘트).  반환 dict"""
    kl_r = klu / r
    lim = min(34.0 - 12.0 * m1m2, 40.0)
    ei = 0.4 * ec * ig / (1.0 + beta_d)
    pc = math.pi ** 2 * ei / klu ** 2 if klu > 0 else float("inf")
    cm = 0.6 + 0.4 * m1m2
    m2min = pu * (15.0 + 0.03 * h) / 1e3              # kN·m (pu kN, h mm)
    slender_ = kl_r > lim
    m_use = max(abs(m2), m2min) if slender_ else abs(m2)
    if slender_ and abs(m2) < m2min:
        cm = 1.0
    unstable = slender_ and pu >= 0.75 * pc / 1e3
    delta = 1.0
    if slender_ and not unstable:
        delta = max(cm / (1.0 - pu * 1e3 / (0.75 * pc)), 1.0)
    sg = 1 if m2 >= 0 else -1
    d_act = 1.0
    if slender_ and not unstable:
        d_act = max((0.6 + 0.4 * m1m2) / (1.0 - pu * 1e3 / (0.75 * pc)), 1.0)
    return {"r": r, "kl_r": kl_r, "lim": lim, "ig": ig, "ei": ei, "pc": pc, "cm": cm, "m2min": m2min,
            "slender": slender_, "delta": delta, "m_use": m_use, "unstable": unstable, "over100": kl_r > 100,
            "dm": delta * m_use * sg, "dm_act": d_act * abs(m2) * sg, "d_act": d_act,
            "use_min": slender_ and m_use > abs(m2) + 1e-9}


def ec_by(fck, code):
    """Ec: KDS 2021 = 8500·∛(fck + Δf),  KCI 2007 = 8500·∛(fck + 8)"""
    return 8500.0 * (fck + 8.0) ** (1 / 3.0) if code == EC_CODES[1] else S.ec_of(fck)


def shear_dir(pu, vu, bw, d, ag, fck, fys, av, s, tie_s_lim, phi_v=0.75):
    lam = 1.0
    nu = pu * 1e3
    if nu >= 0:
        vc = (1 / 6.0) * (1 + nu / (14.0 * ag)) * lam * math.sqrt(fck) * bw * d
    else:
        vc = max((1 / 6.0) * (1 + nu / (3.5 * ag)) * lam * math.sqrt(fck) * bw * d, 0.0)
    fyt = min(fys, 500.0)
    vs = av * fyt * d / s
    vs_max = 2.0 / 3.0 * math.sqrt(fck) * bw * d
    vu_n = abs(vu) * 1e3
    req = [tie_s_lim]
    case = "띠철근 간격"
    if vu_n > phi_v * vc / 2:
        av_min_coef = max(0.0625 * math.sqrt(fck), 0.35)
        req += [d / 2.0, 600.0, av * fyt / (av_min_coef * bw)]
        case = "최소 전단철근"
    vs_req = max(vu_n / phi_v - vc, 0.0)
    if vs_req > 0:
        req.append(av * fyt * d / vs_req)
        if vs_req > math.sqrt(fck) / 3.0 * bw * d:
            req += [d / 4.0, 300.0]
        case = "전단철근 소요"
    s_req = min(req)
    cap = phi_v * (vc + min(vs, vs_max))
    return {"vu": abs(vu), "bw": bw, "d": d, "vc": vc, "vs": vs, "phi_vc": phi_v * vc, "phi_vs": phi_v * min(vs, vs_max),
            "cap": cap, "s_req": s_req, "case": case, "vs_req": vs_req, "vs_max": vs_max,
            "ok": cap >= vu_n - 1e-6 and s <= s_req + 1e-6 and vs_req <= vs_max}


def calc_column(inp):
    g = inp.get
    circ = g("shape", "rect") == "circ"
    cx, cy = (g("dia"), g("dia")) if circ else (g("cx"), g("cy"))
    klu_m = g("klu")
    fck, fy, fys, cc = g("fck"), g("fy"), g("fys"), g("cc")
    tie, ts = g("tie"), g("ts")
    spiral = circ and g("hoop_type") == HOOP_TYPES[1]
    for nm, v in ((("D", cx),) if circ else (("Cx", cx), ("Cy", cy))) + (("fck", fck), ("fy", fy), ("fys", fys),
                                                                          ("띠철근 간격", ts)):
        if v <= 0:
            raise ColumnInputError(f"'{nm}' 은(는) 0 보다 커야 합니다.")
    if klu_m < 0:
        raise ColumnInputError("KLu 는 0 이상이어야 합니다.")
    if cc < 20:
        raise ColumnInputError("순피복은 20 mm 이상이어야 합니다.")
    dt, at = B.BARS[tie]
    # 주근 단 (1단 · 2단)
    layers = [{"n": int(g("n")), "rows": int(g("rows")), "bar": g("bar")}]
    if g("two"):
        layers.append({"n": int(g("n2")), "rows": int(g("rows2")), "bar": g("bar2") if not g("same_dia") else g("bar")})
        s12 = g("s12")
        if s12 <= 0:
            raise ColumnInputError("1단 · 2단 철근 중심 간격을 입력하세요.")
    n_min = 6 if spiral else 4
    for k, L in enumerate(layers, 1):
        if L["n"] < (n_min if k == 1 else (3 if circ else 4)):
            raise ColumnInputError(f"{k}단 주근은 {n_min if k == 1 else (3 if circ else 4)}개 이상이어야 합니다"
                                   + (" (나선철근 기둥 6개 이상)" if spiral and k == 1 else "") + ".")
    db1 = B.BARS[layers[0]["bar"]][0]
    e = cc + dt + db1 / 2.0
    bars = []
    for k, L in enumerate(layers):
        L["db"], L["ab"] = B.BARS[L["bar"]]
        L["e"] = e + (g("s12") if k == 1 else 0.0)
        if circ:
            L["radius"] = cx / 2.0 - L["e"]
            L["pts"] = circle_layout(L["n"], L["radius"])
            L["clear"] = 2 * L["radius"] * math.sin(math.pi / L["n"]) - L["db"]
        else:
            L["pts"], L["nx"], L["xs"], L["ys"] = bar_layout(cx, cy, L["n"], L["rows"], L["e"])
            L["clear"] = min(((L["xs"][1] - L["xs"][0]) if L["nx"] > 1 else 1e9), L["ys"][1] - L["ys"][0]) - L["db"]
        bars += [(x, y, L["ab"]) for x, y in L["pts"]]
    poly = circle_poly(cx) if circ else [(-cx / 2, -cy / 2), (cx / 2, -cy / 2), (cx / 2, cy / 2), (-cx / 2, cy / 2)]
    sec = Section(poly, bars, fck, fy, spiral)
    ec = ec_by(fck, g("ec_code", EC_CODES[0]))
    klu = klu_m * 1000.0
    rho = sec.ast / sec.ag
    db_max = max(L["db"] for L in layers)

    # 보강띠 · 전단 다리 수 (사각: 바깥 단 기준)
    L1 = layers[0]
    if circ:
        sup_x = sup_y = []
        legs_x = legs_y = 2
    else:
        sup_x = supported_interior(L1["xs"], L1["db"])
        sup_y = supported_interior(L1["ys"], L1["db"])
        all_legs = g("shear_opt", SHEAR_OPTS[0]) == SHEAR_OPTS[0]
        legs_y = 2 + (len(sup_x) if all_legs else 0)       # Y-Y 전단(Vuy)에 저항하는 y 방향 다리
        legs_x = 2 + (len(sup_y) if all_legs else 0)
    tie_lim = min(16 * db_max, 48 * dt, min(cx, cy))

    clear_min = max(40.0, 1.5 * db_max)
    layer_clear = None
    if len(layers) > 1:
        layer_clear = g("s12") - (layers[0]["db"] + layers[1]["db"]) / 2.0
    detail = {
        "rho_ok": 0.01 - 1e-9 <= rho <= 0.08 + 1e-9, "clear_min": clear_min,
        "clears": [L["clear"] for L in layers], "layer_clear": layer_clear,
        "clear_ok": min(L["clear"] for L in layers + ([{"clear": layer_clear}] if layer_clear is not None else []))
        >= clear_min - 1e-6,
        "tie_lim": tie_lim, "tie_ok": spiral or ts <= tie_lim + 1e-6,
        "tie_size_ok": not (db_max > 31.8 + 1e-6 and dt < 12.7 - 1e-6), "sup_x": sup_x, "sup_y": sup_y,
    }
    if spiral:
        dcore = cx - 2 * cc
        ach = math.pi * dcore ** 2 / 4.0
        rho_s = 4 * at / (dcore * ts)
        rho_s_min = 0.45 * (sec.ag / ach - 1) * fck / min(fys, 700.0)
        detail.update(rho_s=rho_s, rho_s_min=rho_s_min, pitch_clear=ts - dt,
                      spiral_ok=rho_s >= rho_s_min - 1e-9 and 25.0 <= ts - dt <= 75.0)

    cases = []
    pmax = sec.phi_pmax / 1e3
    for k, lc in enumerate(g("cases"), 1):
        pu, mux, muy, vux, vuy = lc
        why = []
        if circ:
            mu = math.hypot(mux, muy)
            ig = math.pi * cx ** 4 / 64.0
            sr = slender(pu, mu, g("m1m2_x"), cx, 0.25 * cx, ig, klu, ec, g("beta_d"))
            ux, uy = (mux / mu, muy / mu) if mu > 1e-9 else (1.0, 0.0)
            sx = sy = sr
            combos = [(sr["dm"] * ux, sr["dm"] * uy, "")]
        else:
            sx = slender(pu, mux, g("m1m2_x"), cy, 0.3 * cy, cx * cy ** 3 / 12.0, klu, ec, g("beta_d"))
            sy = slender(pu, muy, g("m1m2_y"), cx, 0.3 * cx, cy * cx ** 3 / 12.0, klu, ec, g("beta_d"))
            # 2축: 확대한 실제 모멘트로 검토, 최소 모멘트 M2,min 은 축마다 따로(다른 축 0) 검토해 불리한 쪽을 택한다
            combos = [(sx["dm_act"], sy["dm_act"], "")]
            if sx["use_min"]:
                combos.append((sx["dm"], 0.0, "x"))
            if sy["use_min"]:
                combos.append((0.0, sy["dm"], "y"))
        p_ok = pu <= pmax + 1e-9
        cap, dmx, dmy, min_ax = None, combos[0][0], combos[0][1], combos[0][2]
        if p_ok and pu * 1e3 >= -0.85 * fy * sec.ast:
            for mx_, my_, ax_ in combos:
                cp = capacity(sec, pu * 1e3, mx_ * 1e6, my_ * 1e6, 72 if circ else 144)
                if cp and (cap is None or cp["ratio"] > cap["ratio"]):
                    cap, dmx, dmy, min_ax = cp, mx_, my_, ax_
        if not p_ok:
            why.append(f"Pu = {pu:,.1f} kN > φPn,max = {pmax:,.1f} kN")
        if cap is None and p_ok:
            why.append("축인장력이 인장강도를 넘습니다")
        ratio = cap["ratio"] if cap else 99.0
        if cap and ratio > 1.0 + 1e-6:
            why.append(("휨: δMu/φMn" if circ else "2축 휨: δM/φMn") + f" = {ratio:.3f} > 1.0")
        for s_, ax in (((sx, ""),) if circ else ((sx, "x "), (sy, "y "))):
            if s_["unstable"]:
                why.append(f"{ax}방향 Pu ≥ 0.75Pc — 좌굴 불안정 (단면 확대)")
            if s_["over100"]:
                why.append(f"{ax}방향 KLu/r = {s_['kl_r']:.1f} > 100 — 2차 해석 필요")
        if circ:
            sh = shear_dir(pu, math.hypot(vux, vuy), cx, 0.8 * cx, sec.ag, fck, fys, 2 * at, ts,
                           1e9 if spiral else tie_lim)
            shy = shx = sh
            shs = ((sh, "전단"),)
        else:
            shy = shear_dir(pu, vuy, cx, cy - e, sec.ag, fck, fys, legs_y * at, ts, tie_lim)
            shx = shear_dir(pu, vux, cy, cx - e, sec.ag, fck, fys, legs_x * at, ts, tie_lim)
            shs = ((shy, "전단 Y-Y"), (shx, "전단 X-X"))
        for sh, nm in shs:
            if not sh["ok"]:
                why.append(f"{nm}: " + ("φVn < Vu" if sh["cap"] < sh["vu"] * 1e3 else
                                       f"띠철근 간격 {ts:g} > 소요 {sh['s_req']:.0f} mm"))
        cases.append({"no": k, "pu": pu, "mux": mux, "muy": muy, "vux": vux, "vuy": vuy, "sx": sx, "sy": sy,
                      "min_ax": min_ax, "dmx": dmx, "dmy": dmy, "cap": cap, "ratio": ratio, "p_ratio": pu / pmax,
                      "shy": shy, "shx": shx, "ok": not why, "why": why})
    dwhy = []
    if not detail["rho_ok"]:
        dwhy.append(f"철근비 ρ = {rho:.4f} (0.01 ~ 0.08)")
    if not detail["clear_ok"]:
        dwhy.append(f"주근 순간격 부족 (< {clear_min:.0f} mm)")
    if not detail["tie_ok"]:
        dwhy.append(f"띠철근 간격 {ts:g} > {tie_lim:.0f} mm")
    if not detail["tie_size_ok"]:
        dwhy.append("D35 이상 주근은 D13 이상 띠철근")
    if spiral and not detail["spiral_ok"]:
        dwhy.append("나선철근: ρs 부족 또는 순간격 25 ~ 75 mm 벗어남")

    def worst(c):
        return max(c["ratio"], c["p_ratio"], c["shy"]["vu"] * 1e3 / max(c["shy"]["cap"], 1),
                   c["shx"]["vu"] * 1e3 / max(c["shx"]["cap"], 1))
    gov = max(cases, key=lambda c: (worst(c), not c["ok"]))
    return {"name": g("name", ""), "circ": circ, "spiral": spiral, "cx": cx, "cy": cy, "klu": klu, "fck": fck,
            "fy": fy, "fys": fys, "cc": cc, "layers": layers, "tie": tie, "dt": dt, "ts": ts, "e": e,
            "bars": bars, "sec": sec, "ec": ec, "ec_code": g("ec_code", EC_CODES[0]), "rho": rho,
            "legs_x": legs_x, "legs_y": legs_y, "detail": detail, "dwhy": dwhy, "cases": cases, "gov": gov,
            "m1m2_x": g("m1m2_x"), "m1m2_y": g("m1m2_y"), "beta_d": g("beta_d"), "shear_opt": g("shear_opt"),
            "s12": g("s12") if len(layers) > 1 else None, "hoop_type": g("hoop_type"),
            "ok": all(c["ok"] for c in cases) and not dwhy}


def rebar_text(r):
    out = []
    for k, L in enumerate(r["layers"], 1):
        t = f"{L['n']}EA" + ("" if r["circ"] else f" - {L['rows']}Row") + f" - {L['bar']}"
        out.append((f"{k}단 " if len(r["layers"]) > 1 else "") + t)
    return " + ".join(out)


# ── 계산서 ───────────────────────────────────────────────────
def _ok(good):
    return ("O.K.", "ok") if good else ("N.G.", "ng")


def _lt(a, b):
    return "<" if a < b else ("=" if abs(a - b) < 1e-9 else ">")


def build_report(r, figures=True):
    rep = Report()
    sec, c = r["sec"], r["gov"]
    circ = r["circ"]
    rep.h("Design Conditions")
    rep.t(f"Design Code :  {DESIGN_CODE}", 1)
    rep.t("Material Data", 1, "sub")
    rep.t(f"fck = {r['fck']:g} N/mm²  (η = {sec.eta:.2f}, β1 = {sec.beta1:.3f}, εcu = {sec.ecu:.4f})", 2)
    rep.t(f"fy = {r['fy']:g},   fys = {r['fys']:g} N/mm²", 2)
    rep.t("Section Data", 1, "sub")
    if circ:
        rep.t(f"D = {r['cx']:g} mm,  KLu = {r['klu'] / 1e3:.2f} m   ({r['hoop_type']})", 2)
    else:
        rep.t(f"Cx = {r['cx']:g} mm,  Cy = {r['cy']:g} mm,  KLu = {r['klu'] / 1e3:.2f} m", 2)
    rep.t("Rebar Data", 1, "sub")
    rep.t(f"Vert. = {rebar_text(r)}  (Cc = {r['cc']:g} mm)", 2)
    if r["s12"]:
        rep.t(f"1단 · 2단 중심 간격 = {r['s12']:g} mm", 2)
    rep.t(f"Total Rebar Area = {sec.ast:,.0f} mm²  (ρ = {r['rho']:.4f})", 2)
    if circ:
        rep.t(f"{'Spiral' if r['spiral'] else 'Hoop'} = {r['tie']} @ {r['ts']:g}", 2)
    else:
        rep.t(f"Hoop = {r['tie']} @ {r['ts']:g}  (Y-Y {r['legs_y']}-leg, X-X {r['legs_x']}-leg)", 2)

    def sh_ratio(k):
        return max(k["shy"]["vu"] * 1e3 / max(k["shy"]["cap"], 1), k["shx"]["vu"] * 1e3 / max(k["shx"]["cap"], 1))
    if len(r["cases"]) > 1:
        rep.h("Load Case Summary")
        rows = []
        for k in r["cases"]:
            sel = k is c
            rows.append([(f"LC{k['no']}" + (" ◀" if sel else ""), "sel" if sel else "n"), f"{k['pu']:,.1f}",
                         f"{k['mux']:,.1f}", f"{k['muy']:,.1f}", f"{k['vux']:,.1f}", f"{k['vuy']:,.1f}",
                         (f"{k['p_ratio']:.3f}", "n" if k["p_ratio"] <= 1 else "ng"),
                         (f"{k['ratio']:.3f}" if k["cap"] else "-", "n" if k["ratio"] <= 1 else "ng"),
                         (f"{sh_ratio(k):.3f}", "n" if sh_ratio(k) <= 1 else "ng"), _ok(k["ok"])])
        rep.table([["LC", "Pu (kN)", "Mux", "Muy", "Vux", "Vuy", "P 비", "휨 비", "전단 비", "판정"]], rows,
                  [70, 90, 80, 80, 74, 74, 70, 70, 70, 70], ["c", "r", "r", "r", "r", "r", "c", "c", "c", "c"])
        rep.t(f"◀ 지배 하중조합 LC{c['no']} 의 상세 검토", 1, "dim")

    rep.h("Design Force and Moment" + (f"  (LC{c['no']})" if len(r["cases"]) > 1 else ""))
    rep.t(f"Pu = {c['pu']:,.1f} kN", 1)
    rep.t(f"Mux = {c['mux']:,.1f},   Muy = {c['muy']:,.1f} kN·m", 1)
    if circ:
        s_ = c["sx"]
        mu = math.hypot(c["mux"], c["muy"])
        rep.t(f"Mu = √(Mux² + Muy²) = {mu:,.1f} kN·m", 1)
        items = (("", s_, s_["use_min"], s_["delta"], s_["m_use"], math.hypot(c["dmx"], c["dmy"])),)
    else:
        items = []
        for s_, ax in ((c["sx"], "x"), (c["sy"], "y")):
            use_min = c["min_ax"] == ax
            dm = c["dmx"] if ax == "x" else c["dmy"]
            d_ = s_["delta"] if use_min else s_["d_act"]
            m_ = s_["m_use"] if use_min else (0.0 if c["min_ax"] else abs(c["mux" if ax == "x" else "muy"]))
            items.append((ax, s_, use_min, d_, m_, abs(dm)))
    for ax, s_, use_min, d_, m_, dm in items:
        m1m2 = r["m1m2_y"] if ax == "y" else r["m1m2_x"]
        cm_ = s_["cm"] if use_min else 0.6 + 0.4 * m1m2
        rel = ">" if s_["slender"] else "≤"
        rep.t(f"KLu/r{ax} = {r['klu']:,.0f}/{s_['r']:.0f} = {s_['kl_r']:.2f}  {rel}  34 − 12(M1/M2) = "
              f"{s_['lim']:.2f}" + ("" if s_["slender"] else "   → 세장효과 무시"), 1)
        if s_["slender"]:
            rep.t(f"Pc = π²EI/(KLu)² = {s_['pc'] / 1e3:,.0f} kN   (EI = 0.4EcIg/(1+βdns), Ec = {r['ec']:,.0f} MPa, "
                  f"βdns = {r['beta_d']:g}),   Cm = {cm_:.2f}", 2, "dim")
            if s_["unstable"]:
                rep.t(f"δ{ax} : Pu ≥ 0.75Pc  → 불안정", 1, "ng")
            else:
                rep.t(f"δ{ax} = MAX[{cm_:.2f}/(1 − Pu/0.75/{s_['pc'] / 1e3:,.0f}), 1.0] = {d_:.3f}", 1)
        if use_min:
            rep.t(f"M2,min = Pu(15 + 0.03h) = {s_['m2min']:.1f} kN·m 적용 (Cm = 1.0)", 2, "warn")
        rep.t(f"δ{ax}Mu{ax} = {d_:.3f} × {m_:,.1f} = {dm:,.1f} kN·m", 1, "b")
    if c["min_ax"]:
        rep.t(f"(실제 모멘트 2축 검토보다 {c['min_ax']} 축 최소 모멘트 M2,min 단독 검토가 불리 — 다른 축 0)", 2, "warn")

    rep.h("Check Flexure Capacity")
    cap = c["cap"]
    pmax = sec.phi_pmax / 1e3
    if cap:
        rep.t(f"Strength Reduction Factor  φ = {cap['phi']:.4f}   (εt = {cap['eps_t']:.5f})", 1)
        rep.t(f"Depth to the Neutral Axis  c = {cap['c']:,.0f} mm"
              + ("" if circ else f"   (중립축 각도 θ = {math.degrees(cap['alpha']) - 90:.2f}°)"), 1)
        if circ:
            rep.t(f"Moment Capacity  φMn = {cap['cap'] / 1e6:,.1f} kN·m", 1)
    rep.t(f"Pu/φPn(max) = {c['pu']:,.1f} / {pmax:,.1f} = {c['p_ratio']:.3f}  {_lt(c['p_ratio'], 1)}  1.000  ---> "
          + _ok(c["p_ratio"] <= 1)[0], 1, "ok" if c["p_ratio"] <= 1 else "ng")
    if cap and circ:
        rr = c["ratio"]
        rep.t(f"Combined Ratio  δMu/φMn = {math.hypot(c['dmx'], c['dmy']):,.1f} / {cap['cap'] / 1e6:,.1f} = {rr:.3f}  "
              f"{_lt(rr, 1)}  1.000  ---> " + _ok(rr <= 1 + 1e-6)[0], 1, "ok" if rr <= 1 + 1e-6 else "ng")
    elif cap:
        axes = [t for t in (("x", c["dmx"], cap["phi_mx"]), ("y", c["dmy"], cap["phi_my"])) if abs(t[1]) > 1e-9]
        for lab, m, pm in axes or [("x", c["dmx"], cap["phi_mx"])]:
            rr = c["ratio"]
            rep.t(f"δ{lab}Mu{lab}/φMn{lab} = {abs(m):,.1f} / {abs(pm) / 1e6:,.1f} = {rr:.3f}  {_lt(rr, 1)}  1.000  ---> "
                  + _ok(rr <= 1 + 1e-6)[0], 1, "ok" if rr <= 1 + 1e-6 else "ng")
        if len(axes) == 2:
            rep.t("(2축 휨: Pu 일정 단면의 모멘트 상관곡선에서 작용 모멘트 방향의 강도와 비교 — 두 방향 비율이 같음)", 2, "dim")
    if figures and cap:
        rep.fig(330, draw_charts(r), "P-M / Mx-My")

    rep.h("Check Shear Capacity")
    rep.t("Strength Reduction Factor  φs = 0.750", 1)
    if circ:
        sh = c["shy"]
        rep.t(f"Design Force  Vu = √(Vux² + Vuy²) = {sh['vu']:,.1f} kN   (Pu = {c['pu']:,.1f} kN)", 2)
        rep.t(f"bw = D = {sh['bw']:g} mm,  d = 0.8D = {sh['d']:.0f} mm   (KDS 14 20 22 4.2.1(3))", 2, "dim")
        shs = ((sh, "", 2),)
    else:
        shs = ((c["shy"], "Y-Y Direction", r["legs_y"]), (c["shx"], "X-X Direction", r["legs_x"]))
    for sh, nm, legs in shs:
        if nm:
            rep.t(nm, 1, "sub")
            rep.t(f"Design Force  Vu = {sh['vu']:,.1f} kN   (Pu = {c['pu']:,.1f} kN)", 2)
        rep.t(f"Vc = (1/6)(1 + Pu/(14Ag))·√fck·bw·d = (1/6)(1 + {c['pu'] * 1e3:,.0f}/(14×{sec.ag:,.0f}))×√{r['fck']:g}"
              f"×{sh['bw']:g}×{sh['d']:.1f} = {sh['vc'] / 1e3:,.1f} kN", 2)
        rep.t(f"φsVs,req = Vu − φsVc = {sh['vs_req'] * 0.75 / 1e3:,.1f} kN   ({sh['case']})", 2)
        rep.t(f"Provided Tie Spacing : {legs} - {r['tie']} @ {r['ts']:g}", 2)
        rep.t(f"Required Tie Spacing : {legs} - {r['tie']} @ {sh['s_req']:.0f}", 2)
        rep.t(f"φsVc + φsVs = {sh['phi_vc'] / 1e3:,.1f} + {sh['phi_vs'] / 1e3:,.1f} = {sh['cap'] / 1e3:,.1f} kN  "
              f"{'>' if sh['cap'] >= sh['vu'] * 1e3 else '<'}  {sh['vu']:,.1f} kN  ---> " + _ok(sh["ok"])[0],
              2, "ok" if sh["ok"] else "ng")

    rep.h("Check Rebar Detail")
    d = r["detail"]
    rep.t(f"철근비  0.01 ≤ ρ = {r['rho']:.4f} ≤ 0.08  ---> " + _ok(d["rho_ok"])[0], 1, "ok" if d["rho_ok"] else "ng")
    cl = ",  ".join((f"{k}단 " if len(d["clears"]) > 1 else "") + f"{v:.0f}" for k, v in enumerate(d["clears"], 1))
    if d["layer_clear"] is not None:
        cl += f",  단 사이 {d['layer_clear']:.0f}"
    rep.t(f"주근 순간격  {cl} mm ≥ max(40, 1.5db) = {d['clear_min']:.0f} mm  ---> " + _ok(d["clear_ok"])[0], 1,
          "ok" if d["clear_ok"] else "ng")
    if r["spiral"]:
        rep.t(f"나선철근비  ρs = 4As/(Dc·s) = {d['rho_s']:.4f}  ≥  0.45(Ag/Ach − 1)fck/fyt = {d['rho_s_min']:.4f},   "
              f"순간격 {d['pitch_clear']:.0f} mm (25 ~ 75)  ---> " + _ok(d["spiral_ok"])[0], 1,
              "ok" if d["spiral_ok"] else "ng")
    else:
        dbm = max(L["db"] for L in r["layers"])
        rep.t(f"띠철근 간격  {r['ts']:g} ≤ min(16db, 48dt, 최소치수) = min({16 * dbm:.0f}, {48 * r['dt']:.0f}, "
              f"{min(r['cx'], r['cy']):g}) = {d['tie_lim']:.0f} mm  ---> " + _ok(d["tie_ok"])[0], 1,
              "ok" if d["tie_ok"] else "ng")
    if not circ:
        rep.t(f"보강띠(크로스타이)  X 방향 {len(d['sup_y'])}개, Y 방향 {len(d['sup_x'])}개  "
              "(1단 기준 · 모서리 · 하나 건너 · 순간격 150 mm 초과 시)", 1, "dim")
    multi = len(r["cases"]) > 1
    why = [(f"LC{k['no']} : " if multi else "") + w for k in r["cases"] for w in k["why"]] + r["dwhy"]
    if why:
        rep.h("N.G. 사유")
        for i, w in enumerate(why):
            rep.t(f"{i + 1}. {w}", 1, "ng")
    return rep


# ── 그림 ────────────────────────────────────────────────────
def sketch(r):
    def draw(cv, x, y, w, h):
        F = fonts(cv)
        cx, cy = r["cx"], r["cy"]
        sc = min((w - 90) / cx, (h - 70) / cy)
        ox, oy = x + w / 2 + 10, y + h / 2 - 6

        def P(px, py):
            return ox + px * sc, oy - py * sc
        o = r["cc"] + r["dt"] / 2
        if r["circ"]:
            cv.create_oval(*P(-cx / 2, cy / 2), *P(cx / 2, -cy / 2), fill="#FEF9E7", outline=T.INK, width=1.5)
            cv.create_oval(*P(-cx / 2 + o, cy / 2 - o), *P(cx / 2 - o, -cy / 2 + o), outline=T.NG, width=1.5)
        else:
            cv.create_rectangle(*P(-cx / 2, cy / 2), *P(cx / 2, -cy / 2), fill="#FEF9E7", outline=T.INK, width=1.5)
            cv.create_rectangle(*P(-cx / 2 + o, cy / 2 - o), *P(cx / 2 - o, -cy / 2 + o), outline=T.NG, width=1.5)
            d = r["detail"]
            L1 = r["layers"][0]
            xs, ys = L1["xs"], L1["ys"]
            for i in d["sup_y"]:                          # x 방향 크로스타이
                cv.create_line(*P(xs[0], ys[i]), *P(xs[-1], ys[i]), fill=T.NG)
            for i in d["sup_x"]:
                cv.create_line(*P(xs[i], ys[0]), *P(xs[i], ys[-1]), fill=T.NG)
            if len(r["layers"]) > 1:                      # 2단 둘레 띠
                e2 = r["layers"][1]["e"] - r["layers"][1]["db"] / 2 - r["dt"] / 2
                cv.create_rectangle(*P(-cx / 2 + e2, cy / 2 - e2), *P(cx / 2 - e2, -cy / 2 + e2), outline="#F87171")
        for k, L in enumerate(r["layers"]):
            rr = max(L["db"] / 2 * sc, 2.5)
            col = "#1F2937" if k == 0 else "#2563EB"
            for bx, by in L["pts"]:
                px, py = P(bx, by)
                cv.create_oval(px - rr, py - rr, px + rr, py + rr, fill=col, outline=col)
        yb = P(0, -cy / 2)[1] + 16
        cv.create_line(P(-cx / 2, 0)[0], yb, P(cx / 2, 0)[0], yb, fill=T.INK, arrow="both", arrowshape=(6, 7, 2))
        cv.create_text(ox, yb + 11, text=f"{cx:g}", font=F["s"], fill=T.INK)
        xl = P(-cx / 2, 0)[0] - 16
        cv.create_line(xl, P(0, cy / 2)[1], xl, P(0, -cy / 2)[1], fill=T.INK, arrow="both", arrowshape=(6, 7, 2))
        cv.create_text(xl - 10, oy, text=f"{cy:g}", font=F["s"], fill=T.INK, angle=90)
        hoop = ("Spiral " if r["spiral"] else "Hoop ") + f"{r['tie']}@{r['ts']:g}"
        if len(r["layers"]) > 1:
            cv.create_text(x + 8, y + 10, text=rebar_text(r), font=F["s"], fill=T.MUTED, anchor="w")
            cv.create_text(x + 8, y + 24, text=f"{hoop}  (2단 파랑, 단 간격 {r['s12']:g})", font=F["s"], fill=T.MUTED,
                           anchor="w")
        else:
            cv.create_text(x + 8, y + 10, text=f"{rebar_text(r)}   {hoop}", font=F["s"], fill=T.MUTED, anchor="w")
    return draw


def sketch_box(r):
    return (600, 18, 280, 260)


def _axes(cv, F, x0, y0, w, h, xr, yr, xlab, ylab):
    """축 · 격자, 좌표 변환 반환"""
    (xa, xb), (ya, yb) = xr, yr

    def Q(vx, vy):
        return x0 + (vx - xa) / (xb - xa) * w, y0 + h - (vy - ya) / (yb - ya) * h
    cv.create_rectangle(x0, y0, x0 + w, y0 + h, outline="#1d4ed8", fill="white")
    for k in range(1, 8):
        gx = x0 + w * k / 8
        gy = y0 + h * k / 8
        cv.create_line(gx, y0, gx, y0 + h, fill="#DBEAFE")
        cv.create_line(x0, gy, x0 + w, gy, fill="#DBEAFE")
    for k in range(0, 9, 2):
        vx = xa + (xb - xa) * k / 8
        vy = ya + (yb - ya) * k / 8
        cv.create_text(x0 + w * k / 8, y0 + h + 9, text=f"{vx:,.0f}", font=F["s"], fill=T.MUTED)
        cv.create_text(x0 - 4, y0 + h - h * k / 8, text=f"{vy:,.0f}", font=F["s"], fill=T.MUTED, anchor="e")
    cv.create_text(x0 + w / 2, y0 + h + 22, text=xlab, font=F["s"], fill=T.INK)
    cv.create_text(x0 + 4, y0 - 9, text=ylab, font=F["s"], fill=T.INK, anchor="w")
    if xa < 0 < xb:
        cv.create_line(*Q(0, ya), *Q(0, yb), fill="#93C5FD")
    if ya < 0 < yb:
        cv.create_line(*Q(xa, 0), *Q(xb, 0), fill="#93C5FD")
    return Q


def _nice(v):
    if v <= 0:
        return 1.0
    e = 10 ** math.floor(math.log10(v))
    for m in (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if m * e >= v:
            return m * e
    return 10 * e


def draw_charts(r):
    c = r["gov"]
    sec = r["sec"]
    cap = c["cap"]
    curve = pm_curve(sec, cap["alpha"])

    def draw(cv, x, y, w, h):
        F = fonts(cv)
        cw = (w - 40) / 2
        # P-M
        mmax = _nice(max(m for _, m, _, _ in curve) / 1e6 * 1.1)
        pmx = _nice(max(p for p, _, _, _ in curve) / 1e3 * 1.05)
        pmn = -_nice(sec.fy * sec.ast / 1e3 * 1.1)
        Q = _axes(cv, F, x + 50, y + 26, cw - 60, h - 60, (0, mmax), (pmn, pmx), "M (kN·m)", "P (kN)")
        nom = [Q(m / 1e6, p / 1e3) for p, m, _, _ in curve]
        des = [Q(pm / 1e6, pp / 1e3) for _, _, pp, pm in curve]
        cv.create_line(*[v for pt in nom for v in pt], fill="#9CA3AF", width=1)
        cv.create_line(*[v for pt in des for v in pt], fill=T.NG, width=2)
        mu = math.hypot(c["dmx"], c["dmy"])
        px, py = Q(mu, c["pu"])
        cv.create_line(*Q(0, 0), px, py, fill="#16a34a")
        cv.create_line(px - 5, py - 5, px + 5, py + 5, fill=T.NG, width=2)
        cv.create_line(px - 5, py + 5, px + 5, py - 5, fill=T.NG, width=2)
        cv.create_text(px + 8, py - 8, text=f"({mu:,.0f}, {c['pu']:,.0f})", font=F["s"], fill=T.NG, anchor="w")
        cv.create_text(x + 50 + (cw - 60) / 2, y + 12, text=f"P-M  (중립축 θ = {math.degrees(cap['alpha']) - 90:.1f}°)",
                       font=F["s"], fill=T.MUTED)
        # Mx-My
        ct = cap["contour"]
        lim = _nice(max(max(abs(a), abs(b), abs(cc_) , abs(d)) for a, b, cc_, d in ct) / 1e6 * 1.1)
        size = min(cw - 60, h - 60)
        x2 = x + cw + 40 + (cw - 60 - size) / 2 + 10
        Q2 = _axes(cv, F, x2, y + 26, size, size, (-lim, lim), (-lim, lim), "Mux (kN·m)", "Muy (kN·m)")
        nom = [Q2(a / 1e6, b / 1e6) for _, _, a, b in ct]
        des = [Q2(a / 1e6, b / 1e6) for a, b, _, _ in ct]
        cv.create_polygon(*[v for pt in nom for v in pt], fill="", outline="#9CA3AF")
        cv.create_polygon(*[v for pt in des for v in pt], fill="", outline=T.NG, width=2)
        cpx, cpy = Q2(cap["phi_mx"] / 1e6, cap["phi_my"] / 1e6)
        cv.create_line(*Q2(0, 0), cpx, cpy, fill="#16a34a")
        lx, ly = Q2(c["dmx"], c["dmy"])
        cv.create_line(lx - 5, ly - 5, lx + 5, ly + 5, fill=T.NG, width=2)
        cv.create_line(lx - 5, ly + 5, lx + 5, ly - 5, fill=T.NG, width=2)
        cv.create_oval(cpx - 3, cpy - 3, cpx + 3, cpy + 3, fill="#1d4ed8", outline="#1d4ed8")
        cv.create_text(cpx + 6, cpy - 8, text=f"({cap['phi_mx'] / 1e6:,.0f}, {cap['phi_my'] / 1e6:,.0f})", font=F["s"],
                       fill="#1d4ed8", anchor="w")
        cv.create_text(x2 + size / 2, y + 12, text=f"φPn = {c['pu']:,.0f} kN", font=F["b"], fill=T.INK)
    return draw
