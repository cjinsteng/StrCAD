"""
basic_design/steel/member_calc.py
Steel Beam / Column — 철골 보 · 기둥 부재 검토 (Tk 비의존 계산 + 계산서 + 단면 그림)

  하중저항계수설계법 — KDS 41 30 10 : 2022 (부재 설계는 KDS 14 31 10, AISC 360 과 같은 체계)
  단면 종류별 시트
  · H형강      압축 E3 · E4(비틀림) · E7(세장판),  휨 F2 · F3 (강축: 소성 · 횡좌굴 · 플랜지 국부좌굴),  F6 (약축)
                전단 G2 (압연 H, h/tw ≤ 2.24√(E/Fy) 이면 φv = 1.0),  약축 전단 G7
  · 각형강관   압축 E3 · E7 (유효폭),  휨 F7 (항복 · 플랜지 · 웨브 국부좌굴),  전단 G5
  · 원형강관   압축 E3 · E7,  휨 F8,  전단 G6
  · ㄷ형강     압축 E3 · E4(휨비틀림, x축 대칭) · E7,  휨 F2 (c = ho/2·√(Iy/Cw)) · F6,  전단 G2 · G7
  · ㄱ형강     압축 E3 (최소 회전반지름 rv) · E7,  휨 F10 (기하축, 등변 기준),  전단 G4
  · 조합력     H1-1  Pr/Pc ≥ 0.2: Pr/Pc + 8/9(Mrx/Mcx + Mry/Mcy),  < 0.2: Pr/(2Pc) + (Mrx/Mcx + Mry/Mcy)
  · 인장       항복 φPn = 0.9·Fy·Ag (파단은 순단면 · 접합부 검토에서)

단위: 입력 kN · kN·m · m, 내부 N · mm
"""
import math

from ..report import Report, fonts
from .. import theme as T
from . import sections as S

DESIGN_CODE = "KDS 41 30 10 : 2022 (LRFD)"
TYPES = [("H", "H형강"), ("BOX", "각형강관"), ("PIPE", "원형강관"), ("C", "ㄷ형강"), ("L", "ㄱ형강")]
TYPE_NAMES = [t for _, t in TYPES]
FAM_OF = {t: f for f, t in TYPES}
# 강종: 판두께별 Fy (≤16, ≤40, ≤75, ≤100), Fu
MATERIALS = {
    "SS275": ((275, 265, 245, 245), 410), "SM275": ((275, 265, 255, 245), 410),
    "SM355": ((355, 345, 335, 325), 490), "SM420": ((420, 410, 400, 390), 520), "SM460": ((460, 450, 430, 420), 570),
    "SN275": ((275, 275, 255, 255), 410), "SN355": ((355, 355, 335, 335), 490),
    "SHN275": ((275, 275, 275, 275), 410), "SHN355": ((355, 355, 355, 355), 490),
    "SS400 (구, 235)": ((235, 225, 215, 205), 400),
}
MAT_LIST = list(MATERIALS)
USER_DIMS = {"H": ["H", "B", "t1", "t2", "r"], "BOX": ["H", "B", "t"], "PIPE": ["D", "t"],
             "C": ["H", "B", "t1", "t2", "r"], "L": ["A", "B", "t", "r"]}
PHI_C = PHI_B = PHI_T = 0.90


class SteelInputError(ValueError):
    pass


def fy_of(mat, tmax):
    fys, fu = MATERIALS[mat]
    k = 0 if tmax <= 16 else (1 if tmax <= 40 else (2 if tmax <= 75 else 3))
    return float(fys[k]), float(fu)


def _tmax(e):
    d = e["dims"]
    return max(d.get("t1", 0), d.get("t2", 0), d.get("t", 0))


# ── 압축 ────────────────────────────────────────────────────
def fcr_flex(fe, fy, q=1.0):
    if fe <= 0:
        return 0.0
    if q * fy / fe <= 2.25:
        return q * 0.658 ** (q * fy / fe) * fy
    return 0.877 * fe


def eff_width(b, t, E, f, c1):
    """보강판 유효폭 (E7)  be = 1.92t√(E/f)[1 − c1/(b/t)·√(E/f)] ≤ b"""
    if b / t <= 1.49 * math.sqrt(E / f):
        return b
    be = 1.92 * t * math.sqrt(E / f) * (1 - c1 / (b / t) * math.sqrt(E / f))
    return max(min(be, b), 0.0)


def qs_unstiff(bt, E, fy, rolled=True, angle=False):
    if angle:
        lo, hi = 0.45, 0.91
        if bt <= lo * math.sqrt(E / fy):
            return 1.0
        if bt <= hi * math.sqrt(E / fy):
            return 1.34 - 0.76 * bt * math.sqrt(fy / E)
        return 0.53 * E / (fy * bt ** 2)
    if bt <= 0.56 * math.sqrt(E / fy):
        return 1.0
    if bt <= 1.03 * math.sqrt(E / fy):
        return 1.415 - 0.74 * bt * math.sqrt(fy / E)
    return 0.69 * E / (fy * bt ** 2)


# ── 휨 보조 ─────────────────────────────────────────────────
def ltb_i(E, fy, sx, zx, ry, iy, cw, J, ho, lb, cb, c=1.0):
    """F2 횡좌굴 — 반환 dict"""
    mp = fy * zx
    lp = 1.76 * ry * math.sqrt(E / fy)
    rts = math.sqrt(math.sqrt(iy * cw) / sx) if cw > 0 else ry
    jc = J * c / (sx * ho)
    lr = 1.95 * rts * E / (0.7 * fy) * math.sqrt(jc + math.sqrt(jc ** 2 + 6.76 * (0.7 * fy / E) ** 2))
    if lb <= lp:
        mn, zone, fcr = mp, "Lb ≤ Lp : 소성", None
    elif lb <= lr:
        mn, zone, fcr = min(cb * (mp - (mp - 0.7 * fy * sx) * (lb - lp) / (lr - lp)), mp), "Lp < Lb ≤ Lr : 비탄성 횡좌굴", None
    else:
        fcr = cb * math.pi ** 2 * E / (lb / rts) ** 2 * math.sqrt(1 + 0.078 * jc * (lb / rts) ** 2)
        mn, zone = min(fcr * sx, mp), "Lb > Lr : 탄성 횡좌굴"
    return {"mp": mp, "lp": lp, "lr": lr, "rts": rts, "mn": mn, "zone": zone, "fcr": fcr, "jc": jc}


def flb_noncompact(mp, my, lam, lp, lr):
    return mp - (mp - my) * (lam - lp) / (lr - lp)


def cv_of(htw, E, fy, kv=5.0):
    a = 1.10 * math.sqrt(kv * E / fy)
    if htw <= a:
        return 1.0
    if htw <= 1.37 * math.sqrt(kv * E / fy):
        return a / htw
    return 1.51 * kv * E / (htw ** 2 * fy)


def box_se(H, B, t, E, fy, axis):
    """각형강관 세장 플랜지 유효단면계수 (압축 플랜지 유효폭만 줄임)"""
    h, b = (H, B) if axis == "x" else (B, H)
    bf = b - 3 * t
    be = eff_width(bf, t, E, fy, 0.38)
    e = S.box_entry(H, B, t)
    I = (e["Ix"] if axis == "x" else e["Iy"]) * 1e4
    A = e["A"] * 100
    dA = (bf - be) * t
    yf = (h - t) / 2.0
    ybar = -dA * yf / (A - dA)                     # 도심 이동 (압축측이 +)
    Ie = I - dA * yf ** 2 + A * 0 - (A - dA) * ybar ** 2
    return Ie / (h / 2.0 + abs(ybar)), be


# ── 설계 ────────────────────────────────────────────────────
def calc_member(inp):
    g = inp.get
    fam = g("fam")
    e = g("sec")
    if e is None:
        raise SteelInputError("단면을 선택하세요.")
    E, G = g("E", 210000.0), 81000.0
    fy, fu = fy_of(g("mat"), _tmax(e))
    Lx, Ly, Lb = g("Lx") * 1e3, g("Ly") * 1e3, g("Lb") * 1e3
    Kx, Ky, Cb = g("Kx"), g("Ky"), g("Cb")
    for nm, v in (("Lx", Lx), ("Ly", Ly), ("Lb", Lb), ("Kx", Kx), ("Ky", Ky), ("Cb", Cb), ("E", E)):
        if v <= 0:
            raise SteelInputError(f"'{nm}' 은(는) 0 보다 커야 합니다.")
    d = e["dims"]
    A = e["A"] * 100
    Ix, Iy = e["Ix"] * 1e4, e["Iy"] * 1e4
    Sx, Sy, Zx, Zy = e["Zx"] * 1e3, e["Zy"] * 1e3, e["Zpx"] * 1e3, e["Zpy"] * 1e3
    rx, ry = e["rx"] * 10, e["ry"] * 10
    J = e.get("J", 0) * 1e4
    Cw = e.get("Cw", 0) * 1e6
    sq = math.sqrt(E / fy)
    R = {"fam": fam, "sec": e, "name": g("name", ""), "mat": g("mat"), "fy": fy, "fu": fu, "E": E, "G": G,
         "Lx": Lx, "Ly": Ly, "Lb": Lb, "Kx": Kx, "Ky": Ky, "Cb": Cb, "A": A, "Ix": Ix, "Iy": Iy, "Sx": Sx, "Sy": Sy,
         "Zx": Zx, "Zy": Zy, "rx": rx, "ry": ry, "J": J, "Cw": Cw, "notes": []}
    notes = R["notes"]

    # ── 폭두께비 ──
    wt = []      # (요소, λ, 휨 λp, 휨 λr, 압축 λr, 비고)
    if fam in ("H", "C"):
        tw, tf, r = d["t1"], d["t2"], d["r"]
        bt = d["B"] / 2 / tf if fam == "H" else d["B"] / tf
        htw = (d["H"] - 2 * tf - 2 * r) / tw
        wt.append(("플랜지  b/t", bt, 0.38 * sq, 1.0 * sq, 0.56 * sq, "bf/2tf" if fam == "H" else "bf/tf"))
        wt.append(("웨브  h/tw", htw, 3.76 * sq, 5.70 * sq, 1.49 * sq, "h = H − 2tf − 2r"))
        ho = d["H"] - tf
        if fam == "C":                                     # ㄷ형강 비틀림 상수
            bp, hp = d["B"] - tw / 2, d["H"] - tf
            J = (2 * bp * tf ** 3 + hp * tw ** 3) / 3.0
            Cw = tf * bp ** 3 * hp ** 2 / 12.0 * (3 * bp * tf + 2 * hp * tw) / (6 * bp * tf + hp * tw)
            ecc = 3 * bp ** 2 * tf / (6 * bp * tf + hp * tw)
            x0 = ecc + (e["Cy"] * 10 - tw / 2)
            R.update(J=J, Cw=Cw, x0=x0)
    elif fam == "BOX":
        t = d["t"]
        b_, h_ = d["B"] - 3 * t, d["H"] - 3 * t
        wt.append(("플랜지  b/t", b_ / t, 1.12 * sq, 1.40 * sq, 1.40 * sq, "b = B − 3t"))
        wt.append(("웨브  h/t", h_ / t, 2.42 * sq, 5.70 * sq, 1.40 * sq, "h = H − 3t"))
    elif fam == "PIPE":
        dt = d["D"] / d["t"]
        wt.append(("D/t", dt, 0.07 * E / fy, 0.31 * E / fy, 0.11 * E / fy, ""))
    elif fam == "L":
        bt = max(d["A"], d["B"]) / d["t"]
        wt.append(("다리  b/t", bt, 0.54 * sq, 0.91 * sq, 0.45 * sq, "긴 다리"))
    R["wt"] = wt

    # ── 압축강도 ──
    comp = {}
    q = 1.0
    if fam == "H":
        qs = qs_unstiff(wt[0][1], E, fy)
        hw = d["H"] - 2 * d["t2"] - 2 * d["r"]
        be = eff_width(hw, d["t1"], E, fy, 0.34)
        qa = (A - (hw - be) * d["t1"]) / A
        q = qs * qa
    elif fam == "C":
        qs = qs_unstiff(wt[0][1], E, fy)
        hw = d["H"] - 2 * d["t2"] - 2 * d["r"]
        be = eff_width(hw, d["t1"], E, fy, 0.34)
        qa = (A - (hw - be) * d["t1"]) / A
        q = qs * qa
    elif fam == "BOX":
        t = d["t"]
        lost = 0.0
        for w_ in (d["B"] - 3 * t, d["H"] - 3 * t):
            lost += 2 * (w_ - eff_width(w_, t, E, fy, 0.38)) * t
        q = (A - lost) / A
    elif fam == "PIPE":
        dt = d["D"] / d["t"]
        q = 1.0 if dt <= 0.11 * E / fy else min(0.038 * E / (fy * dt) + 2 / 3.0, 1.0)
    elif fam == "L":
        q = qs_unstiff(wt[0][1], E, fy, angle=True)
    kl_rx, kl_ry = Kx * Lx / rx, Ky * Ly / ry
    fex, fey = math.pi ** 2 * E / kl_rx ** 2, math.pi ** 2 * E / kl_ry ** 2
    modes = [("x축 휨좌굴", kl_rx, fex), ("y축 휨좌굴", kl_ry, fey)]
    if fam == "H" and Cw > 0:
        fez = (math.pi ** 2 * E * Cw / Lb ** 2 + G * J) / (Ix + Iy)
        modes.append(("비틀림좌굴", None, fez))
    if fam == "C":
        x0 = R["x0"]
        ro2 = x0 ** 2 + (Ix + Iy) / A
        Hh = 1 - x0 ** 2 / ro2
        fez = (math.pi ** 2 * E * R["Cw"] / Lb ** 2 + G * R["J"]) / (A * ro2)
        fe_ft = (fex + fez) / (2 * Hh) * (1 - math.sqrt(1 - 4 * fex * fez * Hh / (fex + fez) ** 2))
        modes = [("x축 휨비틀림좌굴", kl_rx, fe_ft), ("y축 휨좌굴", kl_ry, fey)]
        comp.update(x0=x0, ro2=ro2, H=Hh, fez=fez)
    if fam == "L":
        rv = e["rv"] * 10
        kl_rv = max(Kx * Lx, Ky * Ly) / rv
        modes = [("최소축(v) 휨좌굴", kl_rv, math.pi ** 2 * E / kl_rv ** 2)]
        comp["rv"] = rv
    gov = min(modes, key=lambda m: m[2])
    fcr = fcr_flex(gov[2], fy, q)
    pn = fcr * A
    comp.update(q=q, modes=modes, gov=gov, fcr=fcr, pn=pn, phi_pn=PHI_C * pn, kl_r_max=max(m[1] or 0 for m in modes))
    R["comp"] = comp
    R["tens"] = {"pn": fy * A, "phi_pn": PHI_T * fy * A}

    # ── 휨강도 ──
    mx, my = {}, {}
    if fam in ("H", "C"):
        bt_, lpf, lrf = wt[0][1], wt[0][2], wt[0][3]
        c = 1.0 if fam == "H" else ho / 2 * math.sqrt(Iy / R["Cw"])
        lt = ltb_i(E, fy, Sx, Zx, ry, Iy, R["Cw"] if fam == "C" else Cw, R["J"] if fam == "C" else J, ho, Lb, Cb, c)
        mx.update(lt)
        mx["c"] = c
        cands = [("소성 · 횡좌굴", lt["mn"])]
        if bt_ > lpf:
            if bt_ <= lrf:
                m_flb = flb_noncompact(lt["mp"], 0.7 * fy * Sx, bt_, lpf, lrf)
            else:
                kc = min(max(4 / math.sqrt(wt[1][1]), 0.35), 0.76)
                m_flb = 0.9 * E * kc * Sx / bt_ ** 2
            cands.append(("플랜지 국부좌굴", m_flb))
            mx["flb"] = m_flb
        if wt[1][1] > wt[1][2]:
            cands.append(("웨브 비조밀 (FySx 로 제한)", fy * Sx))
            notes.append("웨브가 비조밀 — 강축 휨강도를 FySx 로 제한 (F4 미적용, 보수적)")
        mx["mn"] = min(v for _, v in cands)
        mx["cands"] = cands
        mpy = min(fy * Zy, 1.6 * fy * Sy)
        cy_ = [("소성", mpy)]
        if bt_ > lpf:
            m = flb_noncompact(mpy, 0.7 * fy * Sy, bt_, lpf, lrf) if bt_ <= lrf else 0.69 * E / bt_ ** 2 * Sy
            cy_.append(("플랜지 국부좌굴", m))
        my.update(mp=mpy, cands=cy_, mn=min(v for _, v in cy_))
    elif fam == "BOX":
        t = d["t"]
        for ax, M, Zp, Se_ in (("x", mx, Zx, Sx), ("y", my, Zy, Sy)):
            hh, bb = (d["H"], d["B"]) if ax == "x" else (d["B"], d["H"])
            bf, hw = bb - 3 * t, hh - 3 * t
            mp = fy * Zp
            cands = [("소성", mp)]
            lam_f = bf / t
            if lam_f > 1.12 * sq:
                if lam_f <= 1.40 * sq:
                    m = min(mp - (mp - fy * Se_) * (3.57 * lam_f * math.sqrt(fy / E) - 4.0), mp)
                else:
                    se, _ = box_se(d["H"], d["B"], t, E, fy, ax)
                    m = fy * se
                cands.append(("플랜지 국부좌굴", m))
            lam_w = hw / t
            if lam_w > 2.42 * sq:
                cands.append(("웨브 국부좌굴", min(mp - (mp - fy * Se_) * (0.305 * lam_w * math.sqrt(fy / E) - 0.738), mp)))
            M.update(mp=mp, cands=cands, mn=min(v for _, v in cands))
        notes.append("각형강관은 폐단면 — 횡좌굴 검토 생략")
    elif fam == "PIPE":
        dt = d["D"] / d["t"]
        mp = fy * Zx
        if dt <= 0.07 * E / fy:
            cands = [("소성 (조밀)", mp)]
        elif dt <= 0.31 * E / fy:
            cands = [("국부좌굴 (비조밀)", (0.021 * E / dt + fy) * Sx)]
        else:
            cands = [("국부좌굴 (세장)", 0.33 * E / dt * Sx)]
        mn = min(min(v for _, v in cands), mp)
        mx.update(mp=mp, cands=cands, mn=mn)
        my.update(mp=mp, cands=cands, mn=mn)
    elif fam == "L":
        bt = wt[0][1]
        b = max(d["A"], d["B"])
        t = d["t"]
        for ax, M, S_ in (("x", mx, Sx), ("y", my, Sy)):
            myld = fy * S_
            cands = [("항복 1.5My", 1.5 * myld)]
            me = 0.66 * E * b ** 4 * t * Cb / Lb ** 2 * (math.sqrt(1 + 0.78 * (Lb * t / b ** 2) ** 2) - 1)
            my8 = 0.8 * myld
            if me <= my8:
                mlt = (0.92 - 0.17 * me / my8) * me
            else:
                mlt = min((1.92 - 1.17 * math.sqrt(my8 / me)) * my8, 1.5 * my8)
            cands.append(("횡좌굴", mlt))
            if bt > 0.54 * sq:
                if bt <= 0.91 * sq:
                    cands.append(("다리 국부좌굴", fy * S_ * (2.43 - 1.72 * bt * math.sqrt(fy / E))))
                else:
                    cands.append(("다리 국부좌굴", 0.71 * E / bt ** 2 * S_))
            M.update(mp=1.5 * myld, me=me, cands=cands, mn=min(v for _, v in cands))
        notes.append("ㄱ형강 휨은 기하축 · 등변 ㄱ형강 식 (부등변은 근사)")

    # ── 전단강도 ──
    sh = {}
    if fam in ("H", "C"):
        tw, tf = d["t1"], d["t2"]
        htw = wt[1][1]
        aw = d["H"] * tw
        rolled_ok = fam == "H" and htw <= 2.24 * sq
        cv = 1.0 if rolled_ok else cv_of(htw, E, fy)
        phv = 1.0 if rolled_ok else 0.9
        sh["y"] = {"aw": aw, "cv": cv, "phi": phv, "vn": 0.6 * fy * aw * cv, "lab": f"Aw = H·tw = {aw:,.0f} mm²",
                   "lam": htw}
        bf = d["B"] / 2 if fam == "H" else d["B"]
        aw2 = 2 * d["B"] * tf
        cv2 = cv_of(bf / tf, E, fy, 1.2)
        sh["x"] = {"aw": aw2, "cv": cv2, "phi": 0.9, "vn": 0.6 * fy * aw2 * cv2, "lab": f"Aw = 2·bf·tf = {aw2:,.0f} mm²",
                   "lam": bf / tf}
    elif fam == "BOX":
        t = d["t"]
        for ax, hh in (("y", d["H"]), ("x", d["B"])):
            h_ = hh - 3 * t
            aw = 2 * h_ * t
            cv = cv_of(h_ / t, E, fy)
            sh[ax] = {"aw": aw, "cv": cv, "phi": 0.9, "vn": 0.6 * fy * aw * cv, "lab": f"Aw = 2·h·t = {aw:,.0f} mm²",
                      "lam": h_ / t}
    elif fam == "PIPE":
        D_, t = d["D"], d["t"]
        lv = max(Lx / 2.0, 1.0)
        fcr_v = min(max(1.60 * E / (math.sqrt(lv / D_) * (D_ / t) ** 1.25), 0.78 * E / (D_ / t) ** 1.5), 0.6 * fy)
        v = {"aw": A / 2, "cv": None, "phi": 0.9, "vn": fcr_v * A / 2, "fcr": fcr_v, "lv": lv,
             "lab": f"Fcr = {fcr_v:.1f} MPa (Lv = Lx/2),  Vn = Fcr·Ag/2", "lam": D_ / t}
        sh["y"] = sh["x"] = v
    elif fam == "L":
        t = d["t"]
        for ax, b_ in (("y", d["A"]), ("x", d["B"])):
            aw = b_ * t
            cv = cv_of(b_ / t, E, fy, 1.2)
            sh[ax] = {"aw": aw, "cv": cv, "phi": 0.9, "vn": 0.6 * fy * aw * cv, "lab": f"Aw = b·t = {aw:,.0f} mm²",
                      "lam": b_ / t}
    for v in sh.values():
        v["phi_vn"] = v["phi"] * v["vn"]
    R["mx"], R["my"], R["sh"] = mx, my, sh
    R["phi_mnx"], R["phi_mny"] = PHI_B * mx["mn"], PHI_B * my["mn"]

    # ── 하중조합 ──
    cases = []
    for k, (pu, mux, muy, vux, vuy) in enumerate(g("cases"), 1):
        why = []
        tension = pu < 0
        pc = R["tens"]["phi_pn"] if tension else comp["phi_pn"]
        pr = abs(pu) * 1e3
        rx_ = abs(mux) * 1e6 / R["phi_mnx"] if R["phi_mnx"] > 0 else 99
        ry_ = abs(muy) * 1e6 / R["phi_mny"] if R["phi_mny"] > 0 else 99
        p_ratio = pr / pc if pc > 0 else 99
        if p_ratio >= 0.2:
            ratio = p_ratio + 8 / 9.0 * (rx_ + ry_)
            eq = "H1-1a"
        else:
            ratio = p_ratio / 2 + (rx_ + ry_)
            eq = "H1-1b"
        vy_r = abs(vuy) * 1e3 / sh["y"]["phi_vn"] if sh["y"]["phi_vn"] > 0 else 99
        vx_r = abs(vux) * 1e3 / sh["x"]["phi_vn"] if sh["x"]["phi_vn"] > 0 else 99
        if ratio > 1 + 1e-6:
            why.append(f"조합력 비 {ratio:.3f} > 1.0")
        if vy_r > 1 + 1e-6:
            why.append(f"전단 Vuy 비 {vy_r:.3f} > 1.0")
        if vx_r > 1 + 1e-6:
            why.append(f"전단 Vux 비 {vx_r:.3f} > 1.0")
        if not tension and pu > 0 and comp["kl_r_max"] > 200:
            why.append(f"세장비 KL/r = {comp['kl_r_max']:.0f} > 200")
        cases.append({"no": k, "pu": pu, "mux": mux, "muy": muy, "vux": vux, "vuy": vuy, "tension": tension, "pc": pc,
                      "p_ratio": p_ratio, "rx": rx_, "ry": ry_, "ratio": ratio, "eq": eq, "vy_r": vy_r, "vx_r": vx_r,
                      "ok": not why, "why": why})
    R["cases"] = cases
    R["gov"] = max(cases, key=lambda c: max(c["ratio"], c["vy_r"], c["vx_r"]))
    R["ok"] = all(c["ok"] for c in cases)
    return R


# ── 계산서 ───────────────────────────────────────────────────
def _ok(good):
    return ("O.K.", "ok") if good else ("N.G.", "ng")


def _kn(v):
    return f"{v / 1e3:,.1f}"


def _knm(v):
    return f"{v / 1e6:,.2f}"


def _cls(lam, lp, lr):
    return "Compact" if lam <= lp else ("Noncompact" if lam <= lr else "Slender")


def build_report(r):
    rep = Report()
    e, c = r["sec"], r["gov"]
    fam = r["fam"]
    rep.h("Design Conditions")
    rep.t(f"Design Code   :  {DESIGN_CODE}", 1)
    rep.t(f"Section Size  :  {e['name']}", 1)
    rep.t(f"Steel Material  Fy = {r['fy']:g} N/mm²  ({r['mat']},  Fu = {r['fu']:g}),  E = {r['E']:,.0f}", 1)
    rep.t(f"Unbraced Lengths  Lx = {r['Lx'] / 1e3:.2f},  Ly = {r['Ly'] / 1e3:.2f},  Lb = {r['Lb'] / 1e3:.2f} m", 1)
    rep.t(f"Effective Length Fact.  Kx = {r['Kx']:g},  Ky = {r['Ky']:g}     Cb = {r['Cb']:g}", 1)

    if len(r["cases"]) > 1:
        rep.h("Load Case Summary")
        rows = []
        for k in r["cases"]:
            sel = k is c
            rows.append([(f"LC{k['no']}" + (" ◀" if sel else ""), "sel" if sel else "n"), f"{k['pu']:,.1f}",
                         f"{k['mux']:,.1f}", f"{k['muy']:,.1f}", f"{k['vux']:,.1f}", f"{k['vuy']:,.1f}",
                         (f"{k['ratio']:.3f}", "n" if k["ratio"] <= 1 else "ng"),
                         (f"{max(k['vy_r'], k['vx_r']):.3f}", "n" if max(k["vy_r"], k["vx_r"]) <= 1 else "ng"),
                         _ok(k["ok"])])
        rep.table([["LC", "Pu (kN)", "Mux", "Muy", "Vux", "Vuy", "조합 비", "전단 비", "판정"]], rows,
                  [70, 90, 86, 86, 76, 76, 84, 84, 80], ["c", "r", "r", "r", "r", "r", "c", "c", "c"])
        rep.t(f"◀ 지배 하중조합 LC{c['no']} 의 상세 검토", 1, "dim")

    rep.h("Design Force and Moment" + (f"  (LC{c['no']})" if len(r["cases"]) > 1 else ""))
    rep.t(f"Pu = {c['pu']:,.1f} kN" + ("  (인장)" if c["tension"] else ("  (압축)" if c["pu"] > 0 else "")), 1)
    rep.t(f"Mux = {c['mux']:,.1f},   Muy = {c['muy']:,.1f} kN·m", 1)
    rep.t(f"Vux = {c['vux']:,.1f},   Vuy = {c['vuy']:,.1f} kN", 1)

    rep.h("Check Width-Thickness Ratios")
    rows = []
    for nm, lam, lpf, lrf, lrc, note in r["wt"]:
        rows.append([nm, f"{lam:.2f}", f"{lpf:.2f}", f"{lrf:.2f}", (_cls(lam, lpf, lrf), "n" if lam <= lrf else "warn"),
                     f"{lrc:.2f}", ("Nonslender" if lam <= lrc else "Slender", "n" if lam <= lrc else "warn"), note])
    rep.table([["요소", "λ", "휨 λp", "휨 λr", "휨 분류", "압축 λr", "압축 분류", "비고"]], rows,
              [120, 70, 80, 80, 110, 80, 110, 198], ["l", "r", "r", "r", "c", "r", "c", "l"])

    cp = r["comp"]
    if c["pu"] > 0:
        rep.h("Check Compressive Strength")
        for nm, klr, fe in cp["modes"]:
            rep.t(f"{nm} :  " + (f"KL/r = {klr:.1f},  " if klr else "") + f"Fe = {fe:,.1f} N/mm²", 1,
                  "b" if (nm, klr, fe) == cp["gov"] else "n")
        if fam == "C":
            rep.t(f"x0 = {cp['x0']:.1f} mm,  ro² = {cp['ro2']:,.0f} mm²,  H = {cp['H']:.3f},  Fez = {cp['fez']:,.1f}", 2, "dim")
        if cp["q"] < 1:
            rep.t(f"세장판 감소계수  Q = {cp['q']:.3f}", 1, "warn")
        lim = 4.71 * math.sqrt(r["E"] / (cp["q"] * r["fy"]))
        rep.t(f"Fcr = " + ("Q·0.658^(QFy/Fe)·Fy" if cp["q"] * r["fy"] / cp["gov"][2] <= 2.25 else "0.877·Fe")
              + f" = {cp['fcr']:.1f} N/mm²    (4.71√(E/QFy) = {lim:.1f})", 1)
        rep.t(f"φcPn = 0.9 × Fcr × Ag = 0.9 × {cp['fcr']:.1f} × {r['A']:,.0f} = {_kn(cp['phi_pn'])} kN", 1, "b")
    elif c["pu"] < 0:
        rep.h("Check Tensile Strength")
        rep.t(f"φtPn = 0.9 × Fy × Ag = 0.9 × {r['fy']:g} × {r['A']:,.0f} = {_kn(r['tens']['phi_pn'])} kN   (총단면 항복)", 1, "b")
        rep.t("순단면 파단은 접합부(볼트 구멍) 검토에서 확인", 2, "dim")

    mx, my = r["mx"], r["my"]
    rep.h("Check Flexural Strength about Major Axis")
    if fam in ("H", "C"):
        rep.t("Compute Yielding Strength", 1, "sub")
        rep.t(f"Mp = Fy × Zx = {r['fy']:g} × {r['Zx']:,.0f} = {_knm(mx['mp'])} kN·m", 2)
        rep.t("Compute Lateral-Torsional Buckling", 1, "sub")
        rep.t(f"Lp = 1.76·ry·√(E/Fy) = {mx['lp'] / 1e3:.2f} m", 2)
        rep.t(f"Lr = 1.95·rts·E/(0.7Fy)·√(Jc/(Sx·ho) + √(…)) = {mx['lr'] / 1e3:.2f} m   (rts = {mx['rts']:.1f} mm"
              + (f", c = {mx['c']:.3f}" if fam == "C" else "") + ")", 2)
        if mx["fcr"]:
            rep.t(f"Fcr = Cb·π²E/(Lb/rts)²·√(1 + 0.078·Jc/(Sx·ho)·(Lb/rts)²) = {mx['fcr']:.2f} N/mm²", 2)
        rep.t(f"Mn,LTB = {_knm(next(v for n_, v in mx['cands'] if n_.startswith('소성')))} kN·m   ({mx['zone']})", 2)
        if "flb" in mx:
            rep.t(f"Mn,FLB = {_knm(mx['flb'])} kN·m   (플랜지 국부좌굴)", 2)
    else:
        for nm, v in mx["cands"]:
            rep.t(f"{nm} :  Mn = {_knm(v)} kN·m", 1)
        if fam == "L":
            rep.t(f"Me = 0.66·E·b⁴·t·Cb/Lb²·[√(1 + 0.78(Lb·t/b²)²) − 1] = {_knm(mx['me'])} kN·m", 2, "dim")
    rep.t(f"Mnx = {_knm(mx['mn'])} kN·m,   φMnx = 0.9 × Mnx = {_knm(r['phi_mnx'])} kN·m", 1, "b")

    rep.h("Check Flexural Strength about Minor Axis")
    for nm, v in my["cands"]:
        rep.t(f"{nm} :  Mn = {_knm(v)} kN·m", 1)
    if fam in ("H", "C"):
        rep.t(f"Mp = Min[Fy·Zy, 1.6·Fy·Sy] = {_knm(my['mp'])} kN·m", 2, "dim")
    rep.t(f"Mny = {_knm(my['mn'])} kN·m,   φMny = 0.9 × Mny = {_knm(r['phi_mny'])} kN·m", 1, "b")

    rep.h("Check Shear Strength")
    for ax, vu, ratio, nm in (("y", c["vuy"], c["vy_r"], "Y-Y (Vuy, 웨브)"), ("x", c["vux"], c["vx_r"], "X-X (Vux)")):
        s = r["sh"][ax]
        rep.t(nm, 1, "sub")
        rep.t(s["lab"] + (f",  Cv = {s['cv']:.3f}" if s["cv"] is not None else "") + f",  φv = {s['phi']:.1f}", 2)
        rep.t(f"φvVn = {s['phi']:.1f} × " + ("0.6·Fy·Aw·Cv" if s["cv"] is not None else "Fcr·Ag/2")
              + f" = {_kn(s['phi_vn'])} kN  {'≥' if ratio <= 1 else '<'}  {abs(vu):,.1f} kN   ({ratio:.3f})  ---> "
              + _ok(ratio <= 1 + 1e-6)[0], 2, "ok" if ratio <= 1 + 1e-6 else "ng")

    rep.h("Check Interaction of Combined Strength")
    pc_lab = "φtPn" if c["tension"] else "φcPn"
    rep.t(f"Pr/Pc = {abs(c['pu']):,.1f} / {_kn(c['pc'])} = {c['p_ratio']:.3f}  {'≥' if c['p_ratio'] >= 0.2 else '<'}  0.2"
          f"   ({pc_lab})", 1)
    if c["eq"] == "H1-1a":
        expr = "Pr/Pc + 8/9·(Mux/φMnx + Muy/φMny)"
    else:
        expr = "Pr/(2Pc) + (Mux/φMnx + Muy/φMny)"
    rep.t(f"Ratio = {expr} = {c['ratio']:.3f}  {'≤' if c['ratio'] <= 1 else '>'}  1.000  ---> " + _ok(c["ratio"] <= 1)[0],
          1, "ok" if c["ratio"] <= 1 + 1e-6 else "ng")
    rep.t(f"(Mux/φMnx = {abs(c['mux']):,.1f}/{_knm(r['phi_mnx'])} = {c['rx']:.3f},   Muy/φMny = {abs(c['muy']):,.1f}/"
          f"{_knm(r['phi_mny'])} = {c['ry']:.3f})", 2, "dim")
    if r["notes"]:
        rep.h("Notes")
        for n_ in r["notes"]:
            rep.t("· " + n_, 1, "dim")
    multi = len(r["cases"]) > 1
    why = [(f"LC{k['no']} : " if multi else "") + w for k in r["cases"] for w in k["why"]]
    if why:
        rep.h("N.G. 사유")
        for i, w in enumerate(why):
            rep.t(f"{i + 1}. {w}", 1, "ng")
    return rep


# ── 그림 ────────────────────────────────────────────────────
def sketch(r):
    e = r["sec"]

    def draw(cv, x, y, w, h):
        F = fonts(cv)
        shapes = S.outline(e)
        xs = [px for p, _ in shapes for px, _ in p]
        ys = [py for p, _ in shapes for _, py in p]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        top_h = h * 0.55
        sc = min((w - 110) / (x1 - x0), (top_h - 50) / (y1 - y0))
        ox = x + w / 2 - (x0 + x1) / 2 * sc
        oy = y + 22 + (top_h - 30) / 2 + (y0 + y1) / 2 * sc

        def P(px, py):
            return ox + px * sc, oy - py * sc
        for p, hole in shapes:
            cv.create_polygon(*[c for q in p for c in P(*q)], fill="white" if hole else "#CBD5E1", outline=T.INK)
        cx, cy = P(0, 0)
        hw = (x1 - x0) / 2 * sc + 16
        hh = (y1 - y0) / 2 * sc + 12
        cv.create_line(cx - hw, cy, cx + hw, cy, fill=T.MUTED, arrow="last", arrowshape=(6, 7, 2))
        cv.create_line(cx, cy + hh, cx, cy - hh, fill=T.MUTED, arrow="last", arrowshape=(6, 7, 2))
        cv.create_text(cx + hw + 6, cy, text="x", font=F["s"], fill=T.MUTED)
        cv.create_text(cx, cy - hh - 8, text="y", font=F["s"], fill=T.MUTED)
        d = e["dims"]
        bx0, by0 = P(x0, y0)
        bx1, by1 = P(x1, y1)
        cv.create_line(bx0, by0 + 12, bx1, by0 + 12, fill=T.INK, arrow="both", arrowshape=(5, 6, 2))
        cv.create_text((bx0 + bx1) / 2, by0 + 21, text=f"{d.get('B', d.get('D', 0)):g}", font=F["s"], fill=T.INK)
        if "D" not in d:
            cv.create_line(bx0 - 12, by1, bx0 - 12, by0, fill=T.INK, arrow="both", arrowshape=(5, 6, 2))
            cv.create_text(bx0 - 20, (by0 + by1) / 2, text=f"{d.get('H', d.get('A', 0)):g}", font=F["s"], fill=T.INK,
                           angle=90)
        # 성능표
        ty = y + top_h + 6
        cv.create_line(x + 10, ty, x + w - 10, ty, fill=T.LINE)
        cv.create_text(x + w - 12, ty - 8, text="Unit : cm", font=F["s"], fill=T.MUTED, anchor="e")
        items = [("A", e["A"]), ("Ix", e["Ix"]), ("Iy", e["Iy"]), ("Sx", e["Zx"]), ("Sy", e["Zy"]), ("Zx", e["Zpx"]),
                 ("Zy", e["Zpy"]), ("rx", e["rx"]), ("ry", e["ry"])]
        if r.get("J"):
            items.append(("J", r["J"] / 1e4))
        if r.get("Cw"):
            items.append(("Cw", r["Cw"] / 1e6))
        for i, (k, v) in enumerate(items):
            col, row = i % 2, i // 2
            px = x + 22 + col * (w / 2)
            py = ty + 13 + row * 16
            cv.create_text(px, py, text=k, font=F["s"], fill=T.NAVY, anchor="w")
            cv.create_text(px + w / 2 - 40, py, text=f"{v:,.2f}" if v < 100 else f"{v:,.0f}", font=F["s"], fill=T.INK,
                           anchor="e")
    return draw


def sketch_box(r):
    return (600, 18, 280, 300)
