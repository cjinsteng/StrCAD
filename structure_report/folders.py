# -*- coding: utf-8 -*-
"""자료 폴더 — 폴더에 파일을 넣어 두면 그 파일들로 보고서를 만든다

  <자료 폴더>/
    1_개요/        건축 개요 · 설계 개요 (hwp, pdf, xlsx, txt)
    2_도면/        구조도면 PDF (구조일반사항 · 일람표 · 평면도)
    3_Midas/       Midas 모델(.mgbx · .mgt) · 해석 결과(.XOUT · .MSRX) · 출력 PDF
    4_계산근거/    하중 · 부재 계산근거
    5_참고계산서/  이전에 낸 구조계산서 PDF (도면 · Midas 에 없는 칸을 채움)
    보고서/        만든 보고서(.strpt · .docx)와 작성 근거 목록이 저장되는 곳

명령줄:  python -m structure_report build <자료 폴더>   → 보고서/<공사명>.strpt · .docx · 작성근거.csv
"""
import csv
import os

SUBDIRS = [
    ("overview", "1_개요"),
    ("drawing", "2_도면"),
    ("midas", "3_Midas"),
    ("calc", "4_계산근거"),
    ("ref", "5_참고계산서"),
]
OUT_DIR = "보고서"
_SKIP = (".tmp", ".bak", ".lnk", ".ini", ".db")

_README = """Structure Report 자료 폴더

각 폴더에 자료를 넣고 Structure Report 의 [폴더로 보고서 만들기] 를 누르면
폴더의 파일을 분석해 보고서 칸을 채웁니다. 칸마다 어느 자료의 어디에서 읽었는지(작성 근거)가 남습니다.

  1_개요        건축 개요 · 설계 개요 (hwp, pdf, xlsx, txt)
  2_도면        구조도면 PDF (구조일반사항 · 부재 일람표 · 평면도)
  3_Midas       Midas 모델(.mgbx · .mgt), 해석 결과(.XOUT · .MSRX), 슬래브(.msb), 출력 PDF
                (출력 PDF 이름에 '풍하중', '보정계수', '층간변위', '기둥' 같은 말을 넣으면 맞는 칸에 붙습니다)
  4_계산근거    하중 · 부재 계산근거 (xlsx, pdf)
  5_참고계산서  이전에 낸 구조계산서 PDF — 도면 · Midas 에 없는 칸(층고, 중력하중표, 설하중 …)을 채웁니다
  보고서        만든 보고서와 작성근거.csv 가 저장됩니다

같은 칸에 값이 여럿이면 도면 > Midas · 개요 > 참고 계산서 순으로 믿습니다.
"""


def create(root):
    """자료 폴더와 하위 폴더 만들기 → root"""
    os.makedirs(root, exist_ok=True)
    for _, d in SUBDIRS:
        os.makedirs(os.path.join(root, d), exist_ok=True)
    os.makedirs(os.path.join(root, OUT_DIR), exist_ok=True)
    rd = os.path.join(root, "읽어주세요.txt")
    if not os.path.exists(rd):
        with open(rd, "w", encoding="utf-8") as fp:
            fp.write(_README)
    return root


def scan(root):
    """폴더 안 파일 → {종류: [경로]}  (하위 폴더까지, 숨김 · 임시 파일 제외)"""
    out = {k: [] for k, _ in SUBDIRS}
    for k, d in SUBDIRS:
        base = os.path.join(root, d)
        if not os.path.isdir(base):
            continue
        for dp, dns, fns in os.walk(base):
            dns[:] = [x for x in dns if not x.startswith((".", "_", "~"))]
            for fn in sorted(fns):
                if fn.startswith((".", "~$")) or fn.lower().endswith(_SKIP):
                    continue
                out[k].append(os.path.join(dp, fn))
    return out


def asset_dir(root):
    return os.path.join(root, OUT_DIR, "_자료")


def write_basis_csv(project, path):
    """작성 근거 목록 (엑셀에서 열리는 CSV)"""
    from . import template as T
    rows = []
    names = {p["id"]: p["name"] for p in project.parts}
    for k in project.all_keys():
        f = project.field(k)
        b = project.basis.get(k)
        pid = k.split("/")[0] if "/" in k else ""
        v = project.get(k)
        if isinstance(v, list):
            v = f"표 {len(v)}행" if v and isinstance(v[0], list) else ", ".join(os.path.basename(str(x)) for x in v)
        rows.append([names.get(pid, "공통"), f.get("label", k), str(v)[:200].replace("\n", " / "),
                     "자동 입력" if b else ("기본 문구" if "default" in f and k not in project.values else
                                         ("직접 입력" if project.filled(k) else "비어 있음")),
                     b["src"] if b else "", b["how"].replace("\n", " / ") if b else "",
                     (b.get("edited") and "직접 고침") or "" if b else ""])
    with open(path, "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(["구역", "칸", "값", "구분", "자료", "읽은 곳 · 방법", "비고"])
        w.writerows(rows)
    _ = T
    return path


def find_model(root):
    """3_Midas 폴더의 Midas Gen 모델 (.mgbx · .mgb) — 가장 최근 것"""
    ms = [f for f in scan(root).get("midas", []) if f.lower().endswith((".mgbx", ".mgb"))]
    return max(ms, key=os.path.getmtime) if ms else None


def build(root, log=print, docx=True, midas=False, model=None, analyse=True, save_model=False):
    """명령줄 · 자동 실행: 폴더 자료로 보고서를 만들고 저장 → (strpt 경로, docx 경로, 메시지)
    midas=True 면 Midas Gen NX API 로 모델을 열고(model, 없으면 3_Midas 폴더 모델 · 그것도 없으면 지금 열린 모델)
    해석해서 결과 값 · 그림을 2장 칸에 넣는다 (midas_auto)."""
    from .project import ReportProject
    from . import sources as SRC
    create(root)
    proj = ReportProject()
    proj.folder = os.path.abspath(root)
    proj.sources = scan(root)
    n_files = sum(len(v) for v in proj.sources.values())
    log(f"자료 {n_files}개")
    props, msgs = SRC.analyze(proj.sources, asset_dir(root), log=log)
    for m in msgs:
        log("· " + m)
    pid = proj.parts[0]["id"]
    for pr in props:
        proj.apply(pid, pr)
    if midas:
        from . import midas_auto as MX
        model = model or find_model(root)
        opt = MX.Options(model_path=model, analyse=analyse, save_model=save_model,
                         cd_ie=MX.cd_ie_from(proj, pid))
        lim = MX._num(proj.get(f"{pid}/sdrift_limit"))
        if lim:
            opt.drift_limit = lim
        log(f"Midas API 해석: {os.path.basename(model) if model else '지금 열린 모델'}")
        try:
            mp, mm = MX.run(os.path.join(root, OUT_DIR), opt, log=log)
        except Exception as e:  # noqa: BLE001  (키 없음 · 연결 실패)
            mp, mm = [], [f"Midas API: {e}"]
        for m in mm:
            log("· " + m)
        for pr in mp:
            proj.apply(pid, pr)
        props, msgs = props + mp, msgs + mm
    name = (proj.get("project_name") or "구조계산서").replace("/", "_").strip() or "구조계산서"
    out = os.path.join(root, OUT_DIR)
    os.makedirs(out, exist_ok=True)
    sp = proj.save(os.path.join(out, f"{name}.strpt"))
    write_basis_csv(proj, os.path.join(out, "작성근거.csv"))
    dp = None
    if docx:
        from . import export_docx as X
        dp = os.path.join(out, f"{name} 구조계산서.docx")
        X.export(proj, dp, log=log)
    a, b = proj.progress()
    log(f"칸 {len(props)}개 자동 입력 · 전체 {a}/{b} 칸 채움 → {sp}")
    return sp, dp, msgs
