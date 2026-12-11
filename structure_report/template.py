# -*- coding: utf-8 -*-
"""
구조계산서 기본 틀 (Structure Report)

샘플: 경안2지구 주상복합 구조계산서 — 표지 · 목차 · 1. 구조계획 · 2. 구조해석 · 3. 구조설계
· FIELDS  : 사용자가 입력하는 칸 (key → 정의). 화면에서는 박스로 보이고, 클릭하면 입력 창이 열림
· PAGES   : 보고서 순서대로 쪽(장·절) 목록. 각 쪽은 블록 목록
· source  : 나중에 개요·도면·Midas·계산근거 파일에서 자동 입력할 때 어느 자료에서 오는지 표시

블록 종류
  ("cover",)                       표지 (전용 배치)
  ("toc",)                         목차 (제목·쪽 번호 자동)
  ("divider", "1", "구조계획")       장 표지
  ("h", level, "1.1", "건물개요")    제목 (level 1·2·3)
  ("p", "고정 문장")                 고정 문단
  ("field", key)                   여러 줄 글 박스
  ("kv", [(라벨, key), ...])        2열 표 (라벨 · 입력 박스)
  ("table", key)                   표 입력 박스
  ("image", key)                   그림 박스
  ("files", key)                   첨부(Midas 출력 · 계산근거) 박스
  ("calc", name)                   자동 계산 줄 (입력값으로 계산)
  ("break",)                       쪽 나눔
"""

COMPANY = "정우구조엔지니어링"
COMPANY_EN = "Jungwoo Structural Engineering"
REPORT_TITLE = "구 조 설 계 서"
REPORT_SUB = "Structural Design Report for"

# 나중에 자동 입력에 쓰일 자료 종류 (오른쪽 '입력 자료' 칸)
SOURCES = [
    ("overview", "개요", "건축 개요·설계 개요 (hwp, pdf, xlsx, txt)"),
    ("drawing", "도면", "구조·건축 도면 (dxf, dwg, pdf)"),
    ("midas", "Midas 파일", "Midas Gen 모델·해석 결과 (mgbx, mgt, XOUT, MSRX, msb, pdf)"),
    ("calc", "계산근거", "하중·부재 계산근거 (xlsx, pdf, hwp)"),
    ("ref", "참고 계산서", "이전에 낸 구조계산서 PDF — 도면·Midas 에 없는 칸을 채움"),
]

_COVER_TEXT = (
    "위 건축물(공작물)에 대하여 국토교통부 고시 KDS 41 10 05 6항 및 7항에 따라 책임구조기술자가 "
    "구조설계를 수행하여 구조안전을 확인하였으므로, 본 구조설계서에 표시된 구조형식, 사용재료 및 강도, "
    "하중조건, 지반특성, 구조설계의 취지를 올바르게 파악하여 구조설계도에 표기하시기 바랍니다. "
    "구조안전을 확인한 구조설계도서(구조설계도, 구조설계서, 구조체공사시방서)에는 사단법인 "
    "한국건축구조기술사회에 등록된 인장으로 날인합니다. 시공상세도서에 대한 구조안전 확인, "
    "시공 중 구조안전 확인, 유지관리 중 구조안전 확인이 필요한 경우에는 미리 책임구조기술자에게 "
    "구조안전의 확인을 요청하시기 바랍니다.")

_COMBOS = (
    "구조물에 작용하는 하중은 독립적인 것이 아닌 복합적인 형태로 작용하게 된다. 구조물의 부재 설계 시 "
    "이러한 복합하중을 반영하기 위해 건축구조기준 설계하중(KDS 41 12 00)을 준수하여 가능한 모든 하중 중 "
    "가장 불리한 조건의 하중 조합으로 설계하였다.\n\n"
    "D : 고정하중    L : 활하중\nWx : 풍하중    Wy : 풍하중\nRx : 지진하중    Ry : 지진하중\n\n"
    "- 강도설계법 또는 한계상태설계법\n"
    "1.4D\n1.2D + 1.6L\n1.2D + 1.0L ± 1.0Wx\n1.2D + 1.0L ± 1.0Wy\n0.9D ± 1.0Wx\n0.9D ± 1.0Wy\n"
    "1.2D + 1.0L ± 1.0Rx\n1.2D + 1.0L ± 1.0Ry\n0.9D ± 1.0Rx\n0.9D ± 1.0Ry\n\n"
    "- 허용응력설계법\n"
    "D\nD + L\nD ± 0.65Wx\nD ± 0.65Wy\nD ± 0.7Rx\nD ± 0.7Ry\n"
    "D ± 0.75(0.65Wx) + 0.75L\nD ± 0.75(0.65Wy) + 0.75L\nD ± 0.75(0.7Rx) + 0.75L\nD ± 0.75(0.7Ry) + 0.75L\n"
    "0.6D ± 0.65Wx\n0.6D ± 0.65Wy\n0.6D ± 0.7Rx\n0.6D ± 0.7Ry\n\n"
    "NOTE * 부재 설계 시 지진하중에 Scale Up Factor 적용.")

# ── 입력 칸 정의 ──────────────────────────────────────────
# type: text(한 줄) · memo(여러 줄) · table · image · files
FIELDS = {
    # 표지
    "doc_no":        {"label": "도서 번호", "type": "text", "hint": "예: D1-20-09"},
    "project_name":  {"label": "공사명", "type": "text", "hint": "예: ○○지구 주상복합 신축공사", "source": "overview"},
    "cover_text":    {"label": "표지 문구", "type": "memo", "default": _COVER_TEXT},
    "revisions":     {"label": "설계 단계 이력", "type": "table",
                      "columns": ["차례", "일자", "구조설계단계", "설계자", "검토자", "승인자"],
                      "default": [["1", "", "건축 심의용 도서", "", "", ""]]},
    "ceo":           {"label": "대표이사 / 건축구조기술사", "type": "text", "hint": "성명"},
    "reg_no":        {"label": "등록번호", "type": "text", "hint": "예: 제00-00-000호"},
    "address":       {"label": "사업장 주소", "type": "memo", "hint": "주소 · TEL · FAX · E-mail"},

    # 1.1 건물개요
    "site":          {"label": "대지위치", "type": "text", "source": "overview"},
    "use":           {"label": "건물용도", "type": "text", "source": "overview", "hint": "예: 공동주택, 근린생활시설"},
    "scale":         {"label": "규모", "type": "text", "source": "overview", "hint": "예: 지하5층 / 지상36층"},
    "story_h":       {"label": "층고", "type": "text", "source": "drawing", "hint": "예: 6.35m(1층), 2.87m(기준층)"},
    # 1.2 구조개요
    "struct_type":   {"label": "구조형식", "type": "text", "default": "철근콘크리트 구조"},
    "floor_sys":     {"label": "바닥구조 시스템", "type": "text", "source": "drawing", "hint": "예: 플랫 플레이트 슬래브(THK.220)"},
    "lateral_sys":   {"label": "횡력(지진력) 저항시스템", "type": "text", "hint": "예: 내력벽시스템 - 철근콘크리트 보통전단벽(R=4.0)"},
    "found_type":    {"label": "기초형식", "type": "text", "default": "지내력 기초"},
    "found_fe":      {"label": "지내력 / 말뚝 지지력", "type": "text", "hint": "예: fe = 1,500 kN/m²"},
    "struct_note":   {"label": "특기사항", "type": "memo", "default": "-"},
    # 1.3 설계방법·기준
    "design_method": {"label": "설계방법", "type": "text", "default": "극한강도설계법(철근콘크리트구조), 한계상태설계법(강구조)"},
    "law":           {"label": "적용법령", "type": "text", "default": "건축법 / 건축법시행령"},
    "rule":          {"label": "적용규칙", "type": "text", "default": "건축물의 구조기준 등에 관한 규칙"},
    "codes":         {"label": "적용기준", "type": "memo",
                      "default": "건축구조기준(KDS 41 00 00)\n내진설계기준(KDS 41 17 00)\n"
                                 "콘크리트 설계기준(KDS 41 20 00)\n강구조 설계기준(KDS 41 30 00)"},
    "specs":         {"label": "적용시방", "type": "memo",
                      "default": "건축공사표준시방서(대한건축학회)\n콘크리트표준시방서(한국콘크리트학회)"},
    "refs":          {"label": "참고기준", "type": "text", "default": "ASCE 7-10, ACI 318-14"},
    # 1.4 재료
    "materials":     {"label": "사용재료의 종류 및 설계기준강도", "type": "table", "source": "drawing",
                      "columns": ["사용재료", "규격", "강종", "설계기준강도", "비고"],
                      "default": [
                          ["콘크리트", "KS F 2405", "C27", "fck = 27 MPa", ""],
                          ["콘크리트", "KS F 2405", "C30", "fck = 30 MPa", ""],
                          ["철근", "KS D 3504", "SD500", "fy = 500 MPa", "SHD 표기(D13이하)"],
                          ["철근", "KS D 3504", "SD600", "fy = 600 MPa", "UHD 표기(D16이상)"],
                          ["철골", "KS D 3515", "SM355", "fy = 355 MPa", "두께 16mm이하"],
                      ]},
    "material_note": {"label": "재료 비고", "type": "memo", "hint": "예: * 코어벽체의 연결보 주근은 SD500S 적용"},
    # 1.5 지내력·지하수위
    "bearing":       {"label": "설계요구지내력", "type": "table", "source": "calc",
                      "columns": ["종류", "설계 요구 지내력"],
                      "default": [["지내력 기초", "주동부: fe = 1,500 kN/m²"]]},
    "gwl":           {"label": "설계 지하수위", "type": "memo",
                      "default": "GL -0 m 가정(지반조사가 시행되지 않아 만수위로 가정 추후 지반조사 시행 후 반영 예정.)\n"
                                 "시공자는 기초 공사 전 지하수위를 확인하여 설계지하수위와 일치하는지 확인하여야 하며 "
                                 "다를 경우 해당 구조 기술자의 승인을 득하여 조치하여야 한다."},
    # 1.6 프로그램
    "programs":      {"label": "구조해석 및 설계 프로그램", "type": "table",
                      "columns": ["프로그램", "용도"],
                      "default": [["midas Gen", "전체골조에 대한 3차원 구조해석 및 부재설계"],
                                  ["midas SDS", "기초해석"],
                                  ["midas Design+", "부재설계"],
                                  ["기타", "기타 필요 부재 설계에 대해 excel sheet 사용"]]},
    # 1.7.1 중력하중
    "gravity_text":  {"label": "중력하중 설명", "type": "memo",
                      "default": "고정하중 및 활하중은 국토교통부 고시 건축구조기준 설계하중(KDS 41 12 00 : 2022)에 따라 "
                                 "산정하였으며, 고정하중은 골조하중 및 모든 영구설비와 마감하중 등을 고려하여 산정하였다.\n"
                                 "※ 시공 시 발생하는 하중에 대해서는 시공계획 수립 후 구조기술자의 확인을 득할 것."},
    "gravity_tbl":   {"label": "실별 하중표", "type": "table", "source": "calc",
                      "columns": ["구분(실명)", "마감·구성", "고정하중 (kN/m²)", "활하중 (kN/m²)", "계수하중 (kN/m²)"],
                      "default": [["거실, 침실, 주방", "", "", "2.00", ""]]},
    "gravity_files": {"label": "중력하중 계산근거", "type": "files", "source": "calc"},
    # 1.7.2 풍하중
    "wind_tbl":      {"label": "풍하중 계수", "type": "table", "source": "overview",
                      "columns": ["항목", "값", "비고"],
                      "default": [["기본풍속(V0)", "", ""], ["중요도계수(Iw)", "1.0", "중요도 (1)"],
                                  ["지표면조도", "", ""], ["지형계수(Kzt)", "1.0", ""]]},
    "wind_text":     {"label": "풍동실험 필요 유무 판정", "type": "memo",
                      "hint": "예: H/√Af = 3.6 > 3.0 : 해당 → KDS 41 12 00 5.1.4에 따라 풍동실험 수행"},
    "wind_files":    {"label": "풍하중 산정 (Midas 출력)", "type": "files", "source": "midas"},
    # 1.7.3 지진하중
    "seis_S":        {"label": "지역계수 (S)", "type": "text", "hint": "예: 0.176 (지진구역1, 지진재해도 이용)"},
    "seis_site":     {"label": "지반분류", "type": "text", "hint": "예: S3 (얕고 연약한 지반)"},
    "seis_sds":      {"label": "단주기 설계스펙트럼 가속도 (SDS)", "type": "text"},
    "seis_sd1":      {"label": "주기1초 설계스펙트럼 가속도 (SD1)", "type": "text"},
    "seis_ie":       {"label": "중요도계수 (IE)", "type": "text", "hint": "예: 1.2 (중요도 1)"},
    "seis_cat":      {"label": "내진설계범주", "type": "text"},
    "seis_cs":       {"label": "지진응답계수 (Cs)", "type": "text", "default": "SD1·IE / [R·T]"},
    "seis_ta":       {"label": "근사 고유주기 (Ta)", "type": "text", "hint": "예: 0.0488hn^3/4 (철근콘크리트 전단벽구조)"},
    "seis_r":        {"label": "반응수정계수 (R)", "type": "text"},
    "seis_omega":    {"label": "시스템초과강도계수 (Ω0)", "type": "text"},
    "seis_cd":       {"label": "변위증폭계수 (Cd)", "type": "text"},
    "seis_note":     {"label": "지진하중 비고", "type": "memo", "hint": "지역계수 산정 근거 등"},
    "seis_fa":       {"label": "단주기 지반증폭계수 (Fa)", "type": "text", "hint": "예: 1.548"},
    "nonstruct":     {"label": "비구조요소의 내진설계", "type": "memo",
                      "default": "아래에 해당하는 비구조요소는 KDS 41 17 00 : 2022 18장의 규정에 따라 내진설계를 진행하여야 한다.\n"
                                 "- 건축비구조요소 : 파라펫, 건축외장재, 칸막이벽, 천장, 계단 및 비상계단 등\n"
                                 "- 기계·전기 비구조요소 : 지진발생 후에도 반드시 기능을 유지하여야 하는 요소\n"
                                 "* 위의 비구조요소의 내진설계 여부는 건축주와의 협의에 따른다."},
    "seis_spec":     {"label": "설계응답스펙트럼", "type": "image", "source": "midas"},
    "seis_files":    {"label": "지진하중 산정 (Midas 출력)", "type": "files", "source": "midas"},
    # 1.7.4 설하중
    "snow_sg":       {"label": "기본지상설하중 (Sg, kN/m²)", "type": "text", "hint": "예: 0.5"},
    "snow_cb":       {"label": "기본지붕설하중계수 (Cb)", "type": "text", "default": "0.7"},
    "snow_ce":       {"label": "노출계수 (Ce)", "type": "text", "default": "1.0"},
    "snow_ct":       {"label": "온도계수 (Ct)", "type": "text", "default": "1.0"},
    "snow_is":       {"label": "중요도계수 (Is)", "type": "text", "default": "1.0"},
    "snow_note":     {"label": "설하중 비고", "type": "memo", "hint": "비로 인한 추가하중 등"},
    # 1.8 하중조합
    "combos":        {"label": "하중조합", "type": "memo", "default": _COMBOS},
    # 2. 구조해석
    "anal_text":     {"label": "구조해석 시 고려사항", "type": "memo", "source": "midas",
                      "default": "· 중력하중 및 횡하중에 대한 사용성 평가 및 부재 설계를 위하여 3차원 구조해석을 수행하였다.\n"
                                 "· 해석 모델에 대한 경계조건으로 기초 하부의 기초지점은 고정단으로 고려하였다."},
    "anal_model":    {"label": "3차원 구조해석 모델링", "type": "image", "source": "midas"},
    "eigen_text":    {"label": "고유치해석 설명", "type": "memo", "source": "midas",
                      "hint": "총 중량, 1차 고유주기, 누적 질량참여율 (XOUT 파일을 넣으면 자동)"},
    "eigen_tbl":     {"label": "고유주기 및 질량참여율", "type": "table", "source": "midas",
                      "columns": ["모드", "주기 (sec)", "진동수 (Hz)", "질량참여 X (%)", "누적 X (%)",
                                  "질량참여 Y (%)", "누적 Y (%)", "회전 RZ (%)"],
                      "default": []},
    "eigen_img":     {"label": "모드 형상", "type": "image", "source": "midas"},
    "eigen_files":   {"label": "고유치해석 결과 (Midas 출력)", "type": "files", "source": "midas"},
    "scale_text":    {"label": "보정계수 설명", "type": "memo",
                      "default": "응답스펙트럼해석에 의한 밑면전단력 Vt가 고유주기를 사용하여 등가정적해석법으로 산정한 "
                                 "밑면전단력 V의 85% 보다 작은 경우에는 다음과 같은 보정계수 Cm을 곱하여 사용한다.\n"
                                 "Cm = 0.85·V / Vt ≥ 1.0"},
    "scale_tbl":     {"label": "밑면전단력 비교", "type": "table", "source": "midas",
                      "columns": ["동", "구분", "V (kN, 등가정적)", "Vt (kN, 응답스펙트럼)", "보정계수 Cm"],
                      "default": [["", "X 방향", "", "", ""], ["", "Y 방향", "", "", ""]]},
    "scale_files":   {"label": "보정계수 (Midas 출력)", "type": "files", "source": "midas"},
    "drift_text":    {"label": "횡하중 사용성 검토 설명", "type": "memo",
                      "default": "구조해석 결과를 토대로 풍하중에 대한 전체 건물 변위를 검토하였고, 검토 결과는 다음과 같다."},
    "wdisp_tbl":     {"label": "풍하중에 대한 변위검토", "type": "table", "source": "midas",
                      "columns": ["동", "구분", "H (m)", "최상층 변위 (mm)", "비고"],
                      "default": [["", "X 방향", "", "", ""], ["", "Y 방향", "", "", ""]]},
    "sdrift_limit":  {"label": "허용 층간변위비", "type": "text", "default": "0.015",
                      "hint": "내진등급 특:0.010, Ⅰ:0.015, Ⅱ:0.020"},
    "sdrift_tbl":    {"label": "지진하중에 대한 층간변위비 검토", "type": "table", "source": "midas",
                      "columns": ["동", "구분", "최대 층간변위비", "비고"],
                      "default": [["", "X 방향", "", ""], ["", "Y 방향", "", ""]]},
    "drift_files":   {"label": "층간변위·비정형 검토 (Midas 출력)", "type": "files", "source": "midas"},
}

# 3. 구조설계 — 부재별 같은 구성
DESIGN_PARTS = [("3.1", "slab", "슬래브설계"), ("3.2", "beam", "보설계"), ("3.3", "col", "기둥설계"),
                ("3.4", "wall", "벽체설계"), ("3.5", "found", "기초설계"), ("3.6", "stair", "계단설계"), ("3.7", "etc", "기타")]
for _no, _k, _t in DESIGN_PARTS:
    FIELDS[f"{_k}_text"] = {"label": f"{_t} 개요", "type": "memo", "source": "calc",
                            "hint": "설계 대상 부재, 설계 방법, 사용 프로그램"}
    FIELDS[f"{_k}_list"] = {"label": f"{_t} 부재 일람", "type": "table", "source": "drawing",
                            "columns": ["부재명", "단면/두께", "배근", "검토 결과", "비고"], "default": []}
    FIELDS[f"{_k}_files"] = {"label": f"{_t} 계산서 (Midas · 계산근거)", "type": "files", "source": "midas"}

# ── 보고서 쪽 구성 ────────────────────────────────────────
# 앞부분(표지·목차)은 보고서 전체에 하나, PART_PAGES 는 구역(주동부 · 포디움 및 지하층 …)마다 반복.
# 구역 안 입력 칸은 "구역id/key" 로 따로 저장된다 (예: p1/site, p2/site).
COVER_KEYS = ["doc_no", "project_name", "cover_text", "revisions", "ceo", "reg_no", "address"]
DEFAULT_PARTS = [{"id": "p1", "name": "주동부"}]

FRONT_PAGES = [
    ("표지", [("cover",)]),
    ("목차", [("toc",)]),
]

PART_PAGES = [
    ("1. 구조계획", [("divider", "1", "구조계획")]),
    ("1.1 건물개요 · 1.2 구조개요", [
        ("h", 2, "1.1", "건물개요"),
        ("kv", [("공 사 명", "=project_name"), ("대지위치", "site"), ("건물용도", "use"),
                ("규    모", "scale"), ("층    고", "story_h")]),
        ("h", 2, "1.2", "구조개요"),
        ("kv", [("구조형식", "struct_type"), ("바닥구조 시스템", "floor_sys"),
                ("횡력(지진력) 저항시스템", "lateral_sys"), ("기초형식", "found_type"),
                ("지내력", "found_fe"), ("특기사항", "struct_note")]),
    ]),
    ("1.3 구조설계방법 및 적용기준", [
        ("h", 2, "1.3", "구조설계방법 및 적용기준"),
        ("kv", [("설계방법", "design_method"), ("적용법령", "law"), ("적용규칙", "rule"),
                ("적용기준", "codes"), ("적용시방", "specs"), ("참고기준", "refs")]),
    ]),
    ("1.4 사용재료의 종류 및 설계기준강도", [
        ("h", 2, "1.4", "사용재료의 종류 및 설계기준강도"),
        ("table", "materials"), ("field", "material_note"),
    ]),
    ("1.5 설계요구지내력 및 지하수위", [
        ("h", 2, "1.5", "설계요구지내력 및 지하수위"),
        ("h", 3, "1.5.1", "설계요구지내력"), ("table", "bearing"),
        ("h", 3, "1.5.2", "설계 지하수위"), ("field", "gwl"),
    ]),
    ("1.6 구조해석 및 설계 프로그램", [
        ("h", 2, "1.6", "구조해석 및 설계 프로그램"), ("table", "programs"),
    ]),
    ("1.7.1 중력하중", [
        ("h", 2, "1.7", "하중조건"), ("h", 3, "1.7.1", "중력하중"),
        ("field", "gravity_text"), ("table", "gravity_tbl"), ("files", "gravity_files"),
    ]),
    ("1.7.2 풍하중", [
        ("h", 3, "1.7.2", "풍하중"),
        ("p", "풍하중은 국토교통부 고시 건축구조기준 설계하중(KDS 41 12 00 : 2022)에 따라 산정하였다. "
              "본 건물에는 주골조설계용 풍하중을 적용하였다."),
        ("table", "wind_tbl"), ("field", "wind_text"), ("files", "wind_files"),
    ]),
    ("1.7.3 지진하중", [
        ("h", 3, "1.7.3", "지진하중"),
        ("p", "지진하중은 국토교통부 고시 건축구조기준 내진설계기준(KDS 41 17 00 : 2022)에 따라 산정하였으며, "
              "지진하중산정에 적용한 계수는 다음과 같다."),
        ("kv", [("지역계수 (S)", "seis_S"), ("지반분류", "seis_site"),
                ("단주기 설계스펙트럼 가속도 (SDS)", "seis_sds"), ("주기1초 설계스펙트럼 가속도 (SD1)", "seis_sd1"),
                ("중요도계수 (IE)", "seis_ie"), ("내진설계범주", "seis_cat"), ("지진응답계수 (Cs)", "seis_cs"),
                ("근사 고유주기 (Ta)", "seis_ta"), ("반응수정계수 (R)", "seis_r"),
                ("시스템초과강도계수 (Ω0)", "seis_omega"), ("변위증폭계수 (Cd)", "seis_cd")]),
        ("field", "seis_note"),
        ("p", "상기 계수를 적용하여 산정한 설계응답스펙트럼은 다음과 같다."),
        ("image", "seis_spec"),
        ("h", 4, "", "내진능력 산정 (응답 스펙트럼 방식)"),
        ("kv", [("단주기 지반증폭계수 (Fa)", "seis_fa")]),
        ("calc", "mmi"),
        ("field", "nonstruct"), ("files", "seis_files"),
    ]),
    ("1.7.4 설하중", [
        ("h", 3, "1.7.4", "설하중"),
        ("p", "설하중은 국토교통부 고시 건축구조기준 설계하중(KDS 41 12 00 : 2022)에 따라 산정하였으며, "
              "지붕에 작용하는 설하중은 지붕의 최소 활하중보다 클 때에 적용한다."),
        ("kv", [("기본지상설하중 (Sg)", "snow_sg"), ("기본지붕설하중계수 (Cb)", "snow_cb"),
                ("노출계수 (Ce)", "snow_ce"), ("온도계수 (Ct)", "snow_ct"), ("중요도계수 (Is)", "snow_is")]),
        ("calc", "snow"), ("field", "snow_note"),
    ]),
    ("1.8 하중조합", [("h", 2, "1.8", "하중조합"), ("field", "combos")]),
    ("2. 구조해석", [("divider", "2", "구조해석")]),
    ("2.1 구조해석 개요", [
        ("h", 2, "2.1", "구조해석 개요"), ("h", 3, "2.1.1", "구조해석 시 고려사항"),
        ("field", "anal_text"), ("image", "anal_model"),
    ]),
    ("2.2.1 고유치해석", [
        ("h", 2, "2.2", "구조해석"), ("h", 3, "2.2.1", "고유치해석"),
        ("field", "eigen_text"), ("table", "eigen_tbl"), ("image", "eigen_img"), ("files", "eigen_files"),
    ]),
    ("2.2.2 보정계수", [
        ("h", 3, "2.2.2", "보정계수"), ("field", "scale_text"), ("table", "scale_tbl"),
        ("calc", "scale"), ("files", "scale_files"),
    ]),
    ("2.2.3 횡하중에 대한 사용성 검토", [
        ("h", 3, "2.2.3", "횡하중에 대한 사용성 검토"),
        ("h", 4, "", "(1) 풍하중에 대한 변위 검토"), ("field", "drift_text"), ("table", "wdisp_tbl"), ("calc", "wdisp"),
        ("h", 4, "", "(2) 지진하중에 대한 층간변위비 검토"),
        ("kv", [("허용 층간변위비 (Δa / hsx)", "sdrift_limit")]), ("table", "sdrift_tbl"), ("calc", "sdrift"),
        ("files", "drift_files"),
    ]),
    ("3. 구조설계", [("divider", "3", "구조설계")]),
] + [
    (f"{_no} {_t}", [("h", 2, _no, _t), ("field", f"{_k}_text"), ("table", f"{_k}_list"), ("files", f"{_k}_files")])
    for _no, _k, _t in DESIGN_PARTS
]

# MMI 등급 (건축물의 구조기준 등에 관한 규칙 별표 13)
MMI = [(0.002, "Ⅰ"), (0.004, "Ⅱ"), (0.008, "Ⅲ"), (0.017, "Ⅳ"), (0.033, "Ⅴ"), (0.066, "Ⅵ"),
       (0.133, "Ⅶ"), (0.264, "Ⅷ"), (0.528, "Ⅸ"), (1.050, "Ⅹ"), (2.100, "Ⅺ"), (4.191, "Ⅻ")]


def _num(s):
    """'0.5 kN/m²' · '18,765 kN' → float (없으면 None)"""
    import re
    m = re.search(r"[-+]?\d[\d,]*\.?\d*", str(s or ""))
    if not m:
        return None
    try:
        return float(m.group(0).replace(",", ""))
    except ValueError:
        return None


def _bld(r):
    return f"<{r[0]}> " if str(r[0]).strip() else ""


def calc_lines(name, val):
    """자동 계산 블록 → 표시할 줄 목록. val(key) 는 이 구역의 입력값 (표는 list)"""
    if name == "snow":
        sg, cb, ce, ct, is_ = (_num(val(k)) for k in ("snow_sg", "snow_cb", "snow_ce", "snow_ct", "snow_is"))
        if None in (sg, cb, ce, ct, is_):
            return ["Sf = Cb · Ce · Ct · Is · Sg  (계수를 모두 입력하면 자동 계산)"]
        sf = cb * ce * ct * is_ * sg
        out = ["이에 따라 산정한 평지붕설하중(Sf)은 다음과 같다.",
               f"Sf = Cb · Ce · Ct · Is · Sg = {cb:g} · {ce:g} · {ct:g} · {is_:g} · {sg:g} = {sf:.2f} kN/m²"]
        if sf < 0.5:
            out.append("→ 0.5 kN/m² 미만이므로 최소 지상설하중 0.5 kN/m² 적용 (KDS 41 12 00 4.2.1 (3))")
        return out
    if name == "mmi":
        s, ie, fa = _num(val("seis_S")), _num(val("seis_ie")), _num(val("seis_fa"))
        if None in (s, ie, fa):
            return ["최대지반가속도 = 2/3 × S × I × Fa  (S · IE · Fa 를 입력하면 자동 계산)"]
        a = 2 / 3 * s * ie * fa
        grade = "Ⅰ"
        for lo, g in MMI:
            if a >= lo:
                grade = g
        return [f"최대지반가속도 = 2/3 × S × I × Fa = 2/3 × {s:g} × {ie:g} × {fa:g} = {a:.3f} g",
                f"내진능력 : {grade} - {a:.3f} g  (수정 메르칼리 진도 등급 - 최대지반가속도)"]
    if name == "scale":
        out = []
        for r in val("scale_tbl"):
            v, vt = _num(r[2] if len(r) > 2 else ""), _num(r[3] if len(r) > 3 else "")
            if v and vt:
                cm = max(0.85 * v / vt, 1.0)
                out.append(f"{_bld(r)}{r[1]} : Cm = 0.85 × {v:,.0f} / {vt:,.0f} = {0.85 * v / vt:.3f} → {cm:.3f}")
        return out or ["Cm = 0.85·V / Vt ≥ 1.0  (표에 V · Vt 를 입력하면 자동 계산)"]
    if name == "wdisp":
        out = []
        for r in val("wdisp_tbl"):
            h, d = _num(r[2] if len(r) > 2 else ""), _num(r[3] if len(r) > 3 else "")
            if h and d is not None:
                lim = h * 1000 / 500
                out.append(f"{_bld(r)}{r[1]} : {d:g} mm {'<' if d <= lim else '>'} H/500 = {lim:.1f} mm"
                           f" → {'O.K' if d <= lim else 'N.G'}")
        return out or ["최상층 변위 ≤ H/500  (표에 H · 변위를 입력하면 자동 판정)"]
    if name == "sdrift":
        lim = _num(val("sdrift_limit")) or 0.015
        out = []
        for r in val("sdrift_tbl"):
            d = _num(r[2] if len(r) > 2 else "")
            if d is not None:
                out.append(f"{_bld(r)}{r[1]} : {d:g} {'<' if d <= lim else '>'} {lim:g} → {'O.K' if d <= lim else 'N.G'}")
        return out or [f"최대 층간변위비 ≤ {lim:g}  (표에 값을 입력하면 자동 판정)"]
    return []


def blocks_keys(b):
    """블록이 쓰는 입력 칸 key ('=' 로 시작하면 보고서 공통 칸)"""
    if b[0] == "cover":
        return ["=" + k for k in COVER_KEYS]
    if b[0] == "kv":
        return [k for _, k in b[1]]
    if b[0] in ("field", "table", "image", "files"):
        return [b[1]]
    return []


def base_key(key):
    """'p1/site' → 'site', '=project_name' → 'project_name'"""
    return key.split("/")[-1].lstrip("=")


# 목차 편집으로 추가한 절(c1, c2 …)의 입력 칸
CUSTOM_FIELDS = {
    "text":  {"label": "본문", "type": "memo", "hint": "설명 · 검토 내용"},
    "tbl":   {"label": "표", "type": "table", "columns": ["구분", "내용", "결과", "비고"], "default": []},
    "img":   {"label": "그림", "type": "image"},
    "files": {"label": "첨부 (Midas · 계산근거)", "type": "files", "source": "midas"},
}


def field_def(base):
    """칸 이름 → 정의 (추가한 절 'c3_tbl' 도 처리)"""
    if base in FIELDS:
        return FIELDS[base]
    head, _, tail = base.partition("_")
    if head[:1] == "c" and head[1:].isdigit() and tail in CUSTOM_FIELDS:
        return CUSTOM_FIELDS[tail]
    return {}
