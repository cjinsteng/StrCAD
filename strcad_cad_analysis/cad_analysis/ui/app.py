"""StrCAD — CAD Analysis window (Tkinter).

Flow: DXF 열기 → 전체 도면 미리보기 → 평면(영역) 선택(표시만) → [구조도면/건축도면 분석] ▶ 분석 시작
      → 레이어 분류(Ollama/규칙) → 매핑 확인 → 1차 형상 분석 + 절점 공유
      → 2차 AI 검토(레이어 역할 · 거더 끝 기둥 · 절점 · 기둥/벽) → 클릭/편집 → DB 저장
"""
from __future__ import annotations

import copy
import math
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

from cad_analysis.common import settings as S
from cad_analysis.common import db
from cad_analysis.recog import topology as T
from cad_analysis.recog.analyzer import analyze
from cad_analysis.recog.arch import classify_arch_layers, analyze_arch, ARCH_DEFAULTS
from cad_analysis.recog.classifier import classify_layers, fallback_auto
from cad_analysis.ui.dialogs import LayerDialog, CoordDialog, DbDialog, ReviewDialog, TextWindow, SaveDialog
from cad_analysis.recog.osnap import OSnap, MODES as OS_MODES, MODE_KO, RANK
from cad_analysis.recog.postprocess import remove_wall_girders
from cad_analysis.recog import review as RV
from cad_analysis.survey import survey as SV
from cad_analysis.survey import survey_ui as SU
from cad_analysis.sched import schedule as SC
from cad_analysis.sched.schedule_ui import SchedulePanel
from cad_analysis.building.detail_ui import DetailDialog
from cad_analysis.recog.dxf_loader import load_drawing
from cad_analysis.recog.exporter import export_csv, export_json, export_dxf
from cad_analysis.recog.geometry import dist_point_seg, point_in_poly
from cad_analysis.common.model import KIND_KO, LAYER_ROLES, LAYER_ROLE_KO, SRC_KO, SRC_LABEL, SRC_USER, CoordSystem, role_valid, role_ko
from cad_analysis.common.ollama_client import OllamaClient, OllamaError
from cad_analysis.recog.region import detect_plans, crop, robust_extents
from cad_analysis import theme as TH
from cad_analysis.survey import sheets as SH
from cad_analysis.ui.stage_ui import StageMixin, bind_list_drag
from cad_analysis.ui.result_sel import ResultSelMixin
from cad_analysis.ui.works import WorksMixin
from cad_analysis.sched.sched_app import ScheduleMixin
from cad_analysis.ui.stage_ui import dims_of
from cad_analysis.recog.staged import STYLE_KO

IMG_EXT = (".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp", ".heic", ".pdf")
COLORS = {"column": "#d62828", "girder": "#1d4ed8", "beam": "#15803d", "wall": "#374151", "masonry": "#b45309"}
ALL_KINDS = ("column", "girder", "beam", "wall", "masonry")
SEL = TH.DRAW_SEL
BG = "#ffffff"
FONT = TH.FONT
FONT_B = TH.FONT_B
KO2KIND = {v: k for k, v in KIND_KO.items()}

TOOLS = (("select", "선택"), ("move", "이동"), ("add_col", "기둥 추가"), ("add_line", "선부재 추가"),
         ("delete", "삭제"))
TOOL_HELP = {
    "select": "클릭: 부재 선택 · 드래그: 화면 이동 · Delete: 선택 부재 삭제",
    "move": "절점(□)을 끌어 이동 → 다른 절점 위에 놓으면 합쳐짐(공유), 부재 위에 놓으면 T접합.\n"
            "부재 몸통을 끌면 부재 전체 이동(연결 부재는 따라 늘어남). 곡선부재 절점은 고정.",
    "add_col": "클릭한 위치(절점/그리드 교점/부재 위 스냅)에 기둥 추가. 크기는 아래 b×h, 방향은 좌표계 회전각.",
    "add_line": "시점 클릭 → 종점 클릭. 절점·그리드 교점·부재 위에 스냅되어 자동 연결. Shift: 좌표축 방향 고정, Esc: 취소",
    "delete": "클릭한 부재 삭제 (Ctrl+Z로 되돌리기)",
}


SV_BG = TH.PANEL          # 오른쪽 입력창 바탕 (흰 카드)
SV_BLUE = TH.ACCENT       # 주요 버튼 (편집 · 저장)
SV_BLUE_D = TH.ACCENT_D

SV_HELP = {
    "select": "번호 원을 클릭 = 선택(오른쪽에 조사 내용) · 번호 원을 끌면 표시 위치 이동 · 다른 곳 클릭 = 부재 선택",
    "point": "검측위치를 클릭하면 번호가 붙고 오른쪽 입력란에 조사 내용을 적습니다.\n"
             "보·벽은 축선 위로, 기둥은 단면 안 위치로 붙습니다. 번호 원은 끌어서 옮길 수 있습니다.\n"
             "용도가 '하중조사'면 두 모서리를 클릭해 영역(사각형)을 그립니다.",
    "span": "보·거더·벽 위에서 구간 시작점 클릭 → 끝점 클릭 (같은 부재 위로 고정, Esc 취소)",
    "delete": "삭제할 검측위치(번호 원)를 클릭 (Ctrl+Z로 되돌리기)",
}

HELP_USAGE = """[메뉴 구성 (v2.32)]
· 파일: 도면(새 프로젝트 / 기존 프로젝트 불러오기) · DB(저장 Ctrl+S / 다른 이름 저장) · 내보내기(엑셀 CSV / 중심선 DXF / GEN txt)
· 구조도면 분석: 도면(빈 도면 / DXF / PDF / 사진 열기) · 분석(종류 · 레이어 파악·분석 · 영역 선택 · 분석 시작)
                · 후처리(부재네임 수정 / 🧱 Member 편집 도구) · AI 검토 모델
· 건축도면 분석 · 일람표 분석(부재리스트) · 현장조사 · 도움말
· 보기(부재 종류·원도면선·절점 표시, 전체보기, 좌표계)는 화면 아래 줄의 '👁 보기 ▾'

[구조도면 단계 인식]
1. 구조도면 분석 › 📂 도면 열기 ▾ 에서 DXF / PDF / 사진을 엽니다. 종류(인식 스타일)는 파일에 맞게 자동으로 정해집니다.
   (종류 · 미표기 이름 추정 · 벽/기둥 최소 크기 = ⚙ 분석 설정, AI 검토 항목·Ollama = AI 검토 › ⚙ AI 설정)
   - DXF: 레이어·벡터 좌표 그대로 (허용오차 작게)
   - PDF: CAD에서 내보낸 PDF는 벡터 선을 그대로 읽고, 선 색·굵기가 같은 것끼리 '레이어'로 묶습니다
          (레이어 매핑 창에 색 견본이 보임 → 파랑=거더, 초록=보 처럼 지정). 스캔 PDF는 그림으로 인식.
   - 사진: 네 모서리를 맞춰 펴고 선을 찾습니다 (허용오차 크게).
2. 🗂 레이어 파악: 캐드 레이어 목록 (👁 칸 = 켜기/끄기). 🔍 레이어 분석(또는 창 안 🔍 분석) = 역할 정리.
   역할 칸 클릭 → 형상(기둥·거더·보·벽체·조적·자동판별)은 여러 개 함께 선택 가능. 저장하면 다시 열 때 분석 없이 바로 보임.
3. ⬚ 영역 선택 → ▶ 분석 시작 (리본)
4. ① 수직재(기둥·벽·조적) 확인 화면 — 보·거더도 함께 인식해 같은 어두운 색으로 보여 줌('선택 가능' 끄면 안 골라짐)
   - 클릭 = 종류 변경 메뉴, Ctrl+클릭 = 여러 개, Ctrl+Shift+S = 클릭 ↔ 드래그 선택
   - 드래그 선택: 상자 안에 다 들어온 부재만 선택에 더함, Shift+드래그 = 선택 취소, Esc = 해제
   - 오른쪽 Works 목록(부재/축/단면): 줄 선택(Ctrl/Shift 여러 줄) = 도면에서 선택, 더블클릭 = 그쪽으로 이동,
     줄을 도면에 끌어 놓기 = 선택한 부재를 그 종류·단면으로, 오른쪽 클릭 = Property(부재 정보)·종류 바꾸기·삭제
   - 도면 위 도구줄: 재인식 영역(▭ 영역 지정 → 영역 아래 버튼으로 종류 → 🔄), 캐드선 편집(✏ 선택 → 🗑 삭제 /
     레이어 변경 / ➕ 선 / 끝점 □ 끌기, 🗂 레이어 역할) → 🔄 이 단계 다시 인식
   - '축선(중심선)에 맞춤': 축 근처 부재를 축 위로 옮기고, 같은 자리에 겹친 벽·보는 하나로 합침
5. [수평재 인식 ▶] → ② 수평재(거더·보) — 수직재(색)를 지점으로 다시 찾음. 종류는 표기 이름이 먼저(G… = 거더,
   B… = 보), 이름이 없으면 형상(기둥에서 기둥까지 이어진 선 = 거더, 기둥에 이어지지 않은 부재 = 보).
   같은 선에 겹친 거더·보는 하나로(표기 이름 있는 쪽 우선). 벽 위 보는 벽과 같은 선에 함께.
   벽 길이 ≤ 400mm, 기둥 < 300mm 는 인식에서 뺌 (리본 '분석'·단계 패널에서 숫자 변경)
   - 보 레이어 보의 한쪽 선과 같은 선으로 보 폭 안에 그려진 선 쌍 = 보 외곽선(벽 아님), 보 양쪽 선보다 안쪽 = 보 밑 벽
   - 기둥에 붙은 벽은 기둥 중심선에 그림
6. [다음 ▶] → ③ 노드·중심선 생성 — 보·거더를 먼저 맞추고, 보 중심선 가까이 끝나는 벽 끝은 그 점으로 보정
   → 부재가 지나가는 절점·교차점마다 부재를 나눔 → 결과 화면 (슬래브는 후처리 › ▦ 슬래브 인식)
   - 부재를 선택하면 끝점(□) 표시 → 끌어서 노드 이동 (다른 노드에 놓으면 합침, 부재 위면 T접합)
   - 후처리 › ▦ 슬래브 인식 = 고친 뒤 슬래브 다시 나누기, ✎ 부재네임 수정, 🧱 Member 편집
   - 🗺 캐드도면 켜기/끄기(곡선·원·글씨까지), 진행 중인 작업은 아래 상태줄에 ⏳ 막대로 표시
7. 목록 위치: 보기 ▾ › 목록: 오른쪽만 / 양쪽(왼쪽+오른쪽). 중심선 축은 그리드 레이어에서 읽고 이름(X1, Y1…)을 붙임
8. 영역을 클릭·드래그로 고르면 영역 이름을 물음 (예: B1 구조평면도) → 저장 이름 = 프로젝트의 층별 도면

[층 정보 (Story) · 일람표 분석]
· 파일 › 🏢 층 정보 (또는 일람표 분석 탭): 층 이름 · 레벨(m) 입력 → 층고 = 위층 레벨 − 이 층 레벨 (자동),
  Tracing Drawing = 저장된 층별 도면(영역 이름) 연결 — 프로젝트에 저장
· 일람표 분석 › 📂 일람표 DXF 열기 (여러 개): 보·거더·기둥 일람표를 읽어 프로젝트에 한 번 넣음 (모든 층)
  - 부호 앞 층 표시: -1G1 / B1G1 = 지하1층, 1G1 = 1층, RG1 = 지붕층, 앞 표시 없으면 모든 층 공통
  - 단면 = 치수선(가로 b · 세로 h), 철근 = '4-D22' (보: 위 줄 상부근 · 다음 줄 하부근 / 기둥: 주근), 'D10@200' = 늑근·대근
· 🔗 도면 부재와 매칭: 지금 도면의 층(Story 연결 → 없으면 도면 이름 → 없으면 물음) 일람표와 부재명으로 연결
  - 부재 Property › 일람표 에 부호·단면·철근, 보 춤 D 와 부재리스트 단면이 채워짐, 크기가 다른 부재는 결과 창에서 표시
· 구조도면 분석 › 후처리 › 📥 일람표 가져오기: Auto Table 로 읽음 (작업파일 .atbl · CAD DXF · 엑셀 · TXT · MIDAS MGT · PDF)
  - 일람표와 안 맞는 부재 = 이름 뒤 '_Listcheck', 이유는 부재 정보 비고 '일람표 확인: …' (다시 가져오면 새로 판정)
  - Property › 일람표 단면 = Auto Table 단면 그림, ✎ 일람표 고치기 = 그림 보며 B·H·철근 수정 → 프로젝트 일람표 · 연결 부재 모두
  - 📋 Auto Table 에서 고치기 = Auto Table 창에서 표로 고친 뒤 [⇦ StrCAD로 보내기]
· Works › 부재 Elements = 종류별 개수만, 단면 Section = 이름·단면별 (도면에서 부재를 고른 뒤 Section 줄을 도면으로 끌어 놓으면 그 단면으로)
  - 예: C1_Listcheck 줄 클릭(그 부재들 선택) → C1 줄을 도면으로 끌어 놓기 = C1 로 바뀜 · 목록 줄 더블클릭 = 도면에서 위치 표시(확대 + 주황 동그라미)
· 🔍 층별 부재검토 (층 정보 창 · 일람표 분석 탭): 층별 도면을 축 이름으로 맞춰 위치를 'L-2', 'I (3~4)' 처럼 표시
  - 아래층 기둥·벽 없음(불연속, 벽/보 위 기둥) · 위 기둥이 더 큼 · 기둥 중심 어긋남 · 아래 벽이 덜 받침 · 지지 안 된 보 끝 · _Listcheck · 이름 없음 · 축 간격 차이
  - 더블클릭 = 그 층 도면을 열고 부재 선택 → 고친 뒤 Ctrl+S → ↻ 다시 검토
  - 검토 전에 '층별 맞춤' 먼저 (맞춘 층은 자동 저장, 부재 비고 '층별 맞춤: …'):
    · 위층 절점(보 끝·벽 끝·기둥) → 아래층 기둥·벽 절점에 맞춤 (300mm 안, 기둥끼리 100mm) · 그 자리에 절점이 있으면 합침
    · 위·아래층 벽 나눔을 같게 (한쪽만 중간에서 나뉘어 있으면 다른 쪽도 같은 자리에서 나눔)
    · 모든 부재를 절점에서 나눔 (기둥을 지나는 벽은 기둥 절점에서), 지지 안 된 보 끝 → 아래층 기둥·벽까지 늘리거나 줄여 이음
    · 보와 벽이 겹치면 보 중심선이 기준 → 벽을 보 중심선 위로 옮김(같은 선상), 보 위의 벽·기둥 절점에서 보도 나눔
    · 위·아래층엔 있는데 이 층에 없는 기둥·보 → 그 층 DXF 의 그 자리 선으로 다시 인식해 추가
· ⊕ 기준점 찍기: 층마다 같은 자리(예: X1-Y1 교차 기둥)를 클릭 → 3D·층별 검토가 그 점끼리 층을 맞춤
  (기준점이 없으면 같은 이름 축 → 기둥 위치 겹치기 → 축 범위 순으로 자동 맞춤)
· 🧊 3D 모델 = 도면 화면 위 '🧊 3D 모델' 탭 (📐 2D 도면 탭과 오가기, MIDAS Gen NX 처럼)
  - 왼쪽 끌기 = 돌리기 · 오른쪽 끌기 = 옮기기 · 휠 = 마우스 자리 기준 확대·축소
  - 클릭 = 요소·절점 선택, Ctrl+클릭 = 더하기, Shift+끌기 = 상자 선택, Esc = 해제, 오른쪽 클릭 = 메뉴(수정·종류·삭제·2D 도면에서 보기)
  - 3D 에서 고치기: Del = 삭제, 더블클릭 = 이름·크기 수정, Works 의 Section/Thickness 줄을 3D 에 끌어 놓기 = 그 단면으로,
    Ctrl+Z = 되돌리기 (고친 층 도면은 바로 저장)
  - 절점·요소 번호(= MGT 번호) 표시, 위 연두색 칸에 번호 입력 (예: 724 725 3252, 10to20) → 선택·확대
  - 3D 탭에서 Works = Stories · Nodes · Elements · Section · Thickness (고르면 3D 에서 선택)
· Works › Stories: 프로젝트 층 목록, 더블클릭 = 그 층 도면 열기 (▶ = 지금 도면)
  3D 모델:, 도면의 기둥·벽 = 그 층 → 위층 (MIDAS Story, 옵션 '아래층'),
  도면 없는 아래층은 위 도면 기둥·벽을 이어 내림 → 📄 GEN(txt) 내보내기 = MIDAS Gen MGT
  (*NODE *ELEMENT *SECTION *THICKNESS *STORY *REBAR-BEAM *REBAR-COLUMN, 단위 KN·M, 원점 = 축 가장 왼쪽·아래 교점)

[PDF 도면]
· 파일 › 열기 또는 현장조사 › 📷 새 조사 도면 › '사진·PDF 선택'에서 PDF를 고름 → 쪽 번호 · 축척(1/N) 선택
  - 용지 크기를 PDF에서 읽어 실제 치수가 자동으로 맞음 (축척 맞추기 불필요)
  - '배경으로' 또는 '부재 인식' (CAD PDF는 부재명 글자를 그대로 읽음, 스캔 PDF는 '영역 지정' 권장)

[하중조사 · 용도별 표시]
· 현장조사 › 새 검측 용도 '하중조사' → 검측점 도구로 영역의 두 모서리를 클릭 (휴대폰은 손가락으로 끌기)
  - 실 용도 · 바닥 마감 · 마감 두께 · 천장 · 천장고 · 칸막이 · 설비를 고르면
    면적과 하중 참고값(마감+천장 DL, KDS 41 12 00 표 3.2-1 활하중 LL, 경량칸막이 +1.0)이 나옵니다
· 👁 표시할 조사 ▾: 부재검측 / 균열검토 / 하중조사를 따로 또는 같이 보기 (휴대폰은 👁 버튼)

[DXF가 없을 때]
· 시작 화면 '📷 도면 없이 조사' 또는 현장조사 › 📷 새 조사 도면
  - 빈 도면(격자): 가로·세로(m)를 정하면 1 m 격자 위에 검측위치·스케치를 기록
  - 사진·이미지를 배경으로: 도면 사진/스캔/캡처를 깔고 그 위에 기록 (비스듬히 찍었으면 네 모서리를 맞춰 반듯하게)
  - 종이 도면 사진 → 부재 인식: 기둥(사각형)·보/벽(평행선)·부재명(G1, B1, C1 …)을 찾아 후보로 만듦.
    결과는 사진을 배경으로 띄운 채 구조도면 분석 › 🧱 Member 에서 고치세요. (파일 › DXF 열기에서 사진을 골라도 같음)
· 📏 축척 맞추기: 길이를 아는 두 점(그리드 간격 등)을 클릭하고 실제 길이(m)를 넣으면 전체 축척이 맞춰집니다.
· 휴대폰에서도 '＋ 새 조사 (DXF 없이)'로 바로 시작할 수 있고, PC로 가져오면 새 도면으로 추가됩니다.
· Ctrl+S = 저장 (입력 중인 현장조사 항목도 함께 저장)

[기본 흐름]
1. 파일 › DXF 열기 → 전체 도면이 보이고 평면 후보가 파란 점선 박스로 표시됩니다.
2. 분석할 평면을 클릭하면 주황색으로 '선택' 표시만 됩니다(바로 분석하지 않음).
   드래그 = 영역 직접 지정, 박스 밖 빈 곳 더블클릭 = 도면 전체 선택. 다른 박스를 누르면 선택이 바뀝니다.
3. 도면 종류에 맞는 탭에서 ▶ 분석 시작을 누릅니다 (선택 영역 옆에 뜨는 버튼도 같음).
   - 구조도면 분석: 구조평면도(기둥·거더·보·벽 + 부재표기 C1/G1/B1)
   - 건축도면 분석: 구조도면이 없을 때 건축평면도에서 기둥·콘크리트 벽을 찾습니다.
4. 레이어 매핑 창에서 역할을 확인합니다. 레이어가 정리되지 않은 도면은 '형상 자동판별'로 지정합니다.
5. 1차 분석이 끝나면 2차 AI 검토가 자동으로 실행되어 오류 후보를 보여줍니다(체크한 것만 적용).
6. 기둥은 점, 거더·보·벽은 중심선으로 표시되고 만나는 부재는 절점을 공유합니다.
   부재를 클릭하면 오른쪽에 이름·크기·길이·좌표·절점이 나옵니다.

[형상 우선 — 레이어보다 모양으로 판단]
- 닫힌 외곽선/선 묶음이 작고 뭉툭하면(긴변/짧은변 ≤ 2.5) 기둥(크기 b×h), 길쭉하거나 꺾인 모양이면 벽(두께)으로 봅니다.
  레이어가 '기둥'으로 잘못 잡혀 있어도 벽 모양은 벽으로 그려지고, 벽선에 붙어 그려진 기둥은 따로 떼어 기둥으로 잡습니다.
- 벽선 사이에 그려진, 벽보다 확실히 두꺼운 사각형은 기둥으로 봅니다(샤프트·덕트처럼 안쪽이 빈 칸은 제외).
- 꺾이는 벽은 꺾이는 곳마다 절점으로 나뉘어 각각의 벽 부재가 되고 모서리 절점을 공유합니다.
- 벽이 먼저 인식되므로, 벽 위에 겹쳐 그려진(벽보다 두꺼운) 거더선은 WallGirder로 지워지고 벽만 남습니다.

[구조도면 분석 탭 — 2차 AI 검토]
- 레이어 역할 검증: 레이어 이름이 틀린 경우가 많아, 각 레이어의 실제 내용으로 다시 확인합니다.
  · 부재표기(C1, G1, B1, W1)가 어느 레이어 선에 가장 가까운지, 1차 분석에서 부재를 못 찾은 표기는 어디 있는지
  · 평행선 쌍(보·벽) / 작은 사각형(기둥) 비율, 1차 분석에서 그 레이어로 만들어진 부재 수
  → '거더 레이어인데 실제로는 보' / '무시된 레이어에 벽이 있음' 같은 제안. 적용하면 자동으로 다시 분석합니다.
- 거더 끝 기둥 추정: 거더는 보통 기둥과 기둥 사이에 걸리므로, 기둥 없이 끝나는 거더 끝을 찾아
  다른 레이어의 기둥 외곽선 · 근처 C표기 · 그리드 교점 · 모이는 거더 수를 근거로 기둥 추가를 제안합니다.
  (다른 거더 옆면이나 벽에 걸린 끝은 제외)
- 미연결 절점, 기둥으로 잡혔지만 벽으로 보이는 부재 검토.
- 결과 목록에서 체크한 항목만 적용되며 Ctrl+Z 한 번으로 모두 되돌릴 수 있습니다.
- WallGirder 정리: 벽 위에 겹쳐 그려진 보/거더를 지우고 벽으로 표현합니다(보 이름은 벽 비고에 기록).

[건축도면 분석 탭]
- AI(또는 이름 규칙)가 기둥·콘크리트벽·조적/경량 칸막이·문·창·가구·마감 레이어를 구분합니다.
- 기둥: 기둥 레이어 외곽선, 해치(채움)된 사각형, 그리드 교점의 사각형.
- 벽: 평행선 쌍. '비내력벽 포함'을 끄면 두께 기준(기본 150) 미만은 칸막이로 보고 뺍니다.
- 그리드 번호(X1, Y3 …)를 읽어 기둥 이름을 'X2-Y3'처럼 붙입니다.
- '기둥열 사이 거더 추정'을 켜면 같은 그리드선 위 이웃 기둥 사이에 거더를 추정해서 넣습니다(확인 필요).

[🧱 Member 편집 (구조도면 분석 › 후처리)]
- 도구: 선택 / 이동 / 기둥 추가 / 선부재 추가 / 삭제 (Member 도구줄이 열려 있을 때만 동작)
- 객체 스냅(F3): 절점·끝점·중간점·교차점·수직·근접·그리드·부재 위. 원도면 선의 점에 스냅됩니다.
- 절점 위에 다른 절점을 놓으면 합쳐지고(공유), 부재 위에 놓으면 T접합이 됩니다.

[현장조사 탭]
- 새 검측 용도(부재검측·균열검토·직접 추가한 용도)를 고르고 도면에서 검측위치를 클릭합니다.
  번호(1, 2, 3 …)가 붙은 원이 생기고, 오른쪽 입력란에 번호·부재명·용도·치수·길이·철근·부재유무·
  사진·추가사항을 적습니다. 철근 버튼 → I단/중앙/J단 × 상부근/하부근/스터럽 표.
- 검측구간: 같은 부재 위에서 시작점·끝점 클릭. 번호 원은 끌어서 보기 좋은 곳으로 옮길 수 있습니다.
- 아래 '조사 목록'은 용도별로 걸러 보고, 행을 누르면 도면에서 그 위치로 이동합니다.
- ‹ n/N › : 같은 프로젝트로 DB에 저장된 도면(층)끼리 넘겨 봅니다. 도면 LIST에서 순서 변경.
- '＋ 용도 추가'로 새 용도를 만들면 입력 항목(쉼표 구분)과 치수/길이/철근/부재유무 포함 여부를 정합니다.
- 📋 부재리스트: 오른쪽이 부재리스트로 바뀝니다(슬래브/거더/보/기둥/벽체/기타 탭).
  부재일람은 도면에서 먼저 추정해서 채우고(⟳ 도면에서 추정), 칸을 누르면 고칠 수 있습니다.
  부재 = 이름 변경(연결된 검측기록 부재명도 같이 바뀜) · 부재일람 = 설계 단면 · 현장검측 = 검측기록 보기/직접 입력
  · 조사여부 = 자동→조사됨→조사안됨. 검측 입력의 부재명 목록에 '부재리스트'가 나오고, 새 부재명으로 저장하면
  리스트에 자동 추가됩니다. 설계와 ±20mm 넘게 다르면 빨간 줄, 조사된 부재는 초록 줄.
- INPUT: 검측 입력창의 INPUT을 누르면 상세 부재입력 창이 열립니다.
  철근콘크리트/철골/합성부재 × 수직(기둥)/수평(보), 지점(Pin·SemiFix·Fix) 클릭 전환, 하중 D·L, B·H·L,
  I단/중앙/J단 상·하·스터럽 배근 → [계산] = 휨·전단(기둥은 축력·P-M) O.K / N.G, [입력] = 검측기록에 반영.

[저장]
- 파일 › DB 저장: 분석·편집·현장조사 기록이 모두 저장되며 원본 DXF 없이도 다시 열립니다.
"""

HELP_KEYS = """마우스
  휠                 확대 / 축소
  드래그(선택 도구)   화면 이동
  가운데·오른쪽 드래그  화면 이동
  클릭               부재 선택
  더블클릭(현장조사 탭) 조사 입력

키보드
  F3        객체 스냅 켜기/끄기
  Shift     선부재 그릴 때 좌표축 방향 고정
  Esc       그리던 선 취소
  Delete    선택 부재 삭제
  Ctrl+S    저장 (현장조사 입력 중이면 입력 내용도 함께 저장)
  Ctrl+Shift+S  다른 이름으로 저장
  Ctrl+Z    되돌리기
  Ctrl+Y    다시실행
"""


class CadAnalysisApp(StageMixin, ResultSelMixin, WorksMixin, ScheduleMixin):
    def __init__(self, root: tk.Misc):
        self.root = root
        self.cfg = S.load()
        self.dd = None            # full drawing (preview)
        self.plans = []
        self.region = None
        self.sub = None           # cropped drawing used for the analysis
        self._roles = {}
        self.res = None
        self.members = []
        self.sel = None
        self.cs = CoordSystem()
        self.mode = None          # None / "preview" / "result"
        self.region_label = ""
        self.region_name, self._region_named = "", False
        self.analysis_kind = "struct"   # struct 구조도면 / arch 건축도면
        self._review_next = None        # stages of the review to run after the next analysis
        self.tool = tk.StringVar(value="select")
        self.db_id = None
        self.db_name = ""
        self.dirty = False
        self.undo_stack, self.redo_stack = [], []
        self.q = queue.Queue()
        self.busy = False
        self.pick_origin = False
        self.grid_pts = []
        # view
        self.s, self.ox, self.oy = 1.0, 0.0, 0.0
        self._press = None        # (sx, sy, last_sx, last_sy, moved)
        self._mv = None           # move-tool drag state
        self._line_start = None   # (snap info) for add_line
        self._region_drag = None
        self._snap = None
        self.osnap = None
        self.sel_sv = None        # selected survey record id
        self.project = ""         # 프로젝트(건물) — groups drawings for the ‹ n/N › pager
        self._sv_drag = None
        self._sv_start = None     # (member, t0, (x, y)) while placing a section
        self._sv_area0 = None     # (x, y) — 하중조사 영역 첫 모서리

        root.title(f"{TH.APP_NAME} {TH.APP_SUB}")
        try:
            root.geometry("1440x880")
            root.minsize(1100, 680)
        except tk.TclError:
            pass
        TH.apply(root)
        TH.set_icon(root)
        self._stage_init()
        self._rs_init()
        self._works_init()
        self._build()
        self._poll()
        self.root.after(200, self._refresh_models)
        if isinstance(root, (tk.Tk, tk.Toplevel)):
            root.protocol("WM_DELETE_WINDOW", self._on_close)
        for seq, fn in (("<Escape>", self._esc), ("<Delete>", lambda e: self.delete_selected()),
                        ("<Control-z>", lambda e: self.undo()), ("<Control-y>", lambda e: self.redo()),
                        ("<F3>", self._toggle_osnap),
                        ("<Control-s>", self._ctrl_s), ("<Control-S>", self._ctrl_s),
                        ("<Control-Shift-s>", self.toggle_drag_select),     # 클릭 ↔ 드래그 선택
                        ("<Control-Shift-S>", self.toggle_drag_select)):
            root.bind(seq, fn)

    # ======================================================================= UI
    def _build(self):
        self.show = {k: tk.BooleanVar(value=True) for k in ALL_KINDS}
        self.show_slab = tk.BooleanVar(value=True)
        self.member_mode = tk.BooleanVar(value=False)
        self.show_bg = tk.BooleanVar(value=True)
        self.show_grid = tk.BooleanVar(value=True)
        self.show_names = tk.BooleanVar(value=True)
        self.show_outline = tk.BooleanVar(value=True)
        self.show_nodes = tk.BooleanVar(value=False)
        self.show_survey = tk.BooleanVar(value=True)
        self.show_sketch = tk.BooleanVar(value=True)
        self.show_photo = tk.BooleanVar(value=True)
        self._bgimg = SH.BgImage()
        self._bgimg.on_ready = lambda: self.redraw()            # PDF 도면: 확대한 곳을 선명하게 다시 그린 뒤
        self._calib = None
        self.sv_tool = tk.StringVar(value="point")
        self.P = SV.purposes(self.cfg)
        self.sv_purpose = tk.StringVar(value="부재검측")
        self.sv_hidden = set(self.cfg.get("survey_hidden") or [])      # 도면에 안 그릴 용도
        self.infer = tk.BooleanVar(value=self.cfg["infer_names"])
        self.wg_var = tk.BooleanVar(value=self.cfg.get("wall_girder", True))
        self.use_ai = tk.BooleanVar(value=self.cfg["use_ollama"])
        self.auto_review = tk.BooleanVar(value=self.cfg.get("auto_review", True))
        self.rv_layers = tk.BooleanVar(value=self.cfg.get("review_layers", True))
        self.rv_cols = tk.BooleanVar(value=self.cfg.get("review_columns", True))
        ao = dict(ARCH_DEFAULTS, **self.cfg.get("arch", {}))
        self.ar_part = tk.BooleanVar(value=ao["include_partitions"])
        self.ar_minw = tk.IntVar(value=int(ao["min_wall"]))
        self.ar_grid = tk.BooleanVar(value=ao["grid_names"])
        self.ar_girder = tk.BooleanVar(value=ao["infer_girders"])
        self.ar_gw = tk.IntVar(value=int(ao["girder_width"]))
        self.host = tk.StringVar(value=self.cfg["ollama_host"])
        self.model = tk.StringVar(value=self.cfg["ollama_model"])
        osc = self.cfg.get("osnap", {})
        self.os_on = tk.BooleanVar(value=osc.get("on", True))
        self.os_modes = {k: tk.BooleanVar(value=osc.get(k, d)) for k, d in
                         (("node", True), ("end", True), ("mid", True), ("int", True), ("per", True),
                          ("nea", False), ("grid", True), ("member", True))}
        self.snap_px = tk.IntVar(value=osc.get("px", 10))

        self._build_header()
        self.rb = ttk.Notebook(self.root)
        self.rb.pack(fill="x", padx=0, pady=(0, 0))
        tabs = {}
        for key, title in (("file", "파일"), ("struct", "구조도면 분석"), ("arch", "건축도면 분석"),
                           ("sched", "일람표 분석"), ("survey", "현장조사"), ("help", "도움말")):
            f = ttk.Frame(self.rb, padding=(6, 4), style="Rib.TFrame")
            self.rb.add(f, text=f"  {title}  ")
            tabs[key] = f
        self.tabs = tabs
        self.rb.bind("<<NotebookTabChanged>>", self._tab_changed)
        self._rib_file(tabs["file"])
        self._rib_struct(tabs["struct"])
        self._rib_arch(tabs["arch"])
        self._rib_sched(tabs["sched"])
        self._rib_survey(tabs["survey"])
        self._rib_help(tabs["help"])
        TH.paint_ribbon(self.rb)                            # 리본 안 글자·체크 = 흰 바탕
        # 🧱 Member (부재 편집) 도구줄 — 후처리 › Member 를 누르면 리본 아래에 펼쳐짐
        self.edit_bar = tk.Frame(self.root, bg=TH.PANEL, highlightthickness=1, highlightbackground=TH.ACCENT)
        hdr = tk.Frame(self.edit_bar, bg=TH.ACCENT)
        hdr.pack(side="left", fill="y")
        tk.Label(hdr, text="🧱\nMember\n편집", bg=TH.ACCENT, fg="white", font=(TH.FAM, 9, "bold")).pack(padx=6, pady=4)
        ttk.Button(hdr, text="✕ 닫기", width=7, command=lambda: self.toggle_member(False)).pack(padx=4, pady=(0, 4))
        eb = ttk.Frame(self.edit_bar, padding=(4, 4), style="Rib.TFrame")
        eb.pack(side="left", fill="x")
        self._rib_edit(eb)
        TH.paint_ribbon(eb)

        pw = ttk.PanedWindow(self.root, orient="horizontal")
        pw.pack(fill="both", expand=True)
        self.pw = pw
        self.left_dock = ttk.Frame(pw, width=320)          # 목록 '양쪽' 일 때 왼쪽 Works (Tree Menu 2)
        left = ttk.Frame(pw)
        right = ttk.Frame(pw, width=430)
        pw.add(left, weight=4)
        pw.add(right, weight=1)

        self._build_view_tabs(left)                         # 📐 2D 도면 | 🧊 3D 모델 탭
        self.cv = tk.Canvas(left, bg=BG, highlightthickness=0, cursor="crosshair")
        self.cv.pack(fill="both", expand=True)
        bar = ttk.Frame(left)
        bar.pack(fill="x")
        self._build_view_menu(bar)
        self.coord_lbl = ttk.Label(bar, text="", anchor="w", font=("Consolas", 9))
        self.coord_lbl.pack(side="left", fill="x", expand=True)
        self.os_lbl = ttk.Label(bar, text="", anchor="e", font=FONT)
        self.os_lbl.pack(side="right", padx=6)
        self._os_status()
        cv = self.cv
        cv.bind("<ButtonPress-1>", self._b1_down)
        cv.bind("<B1-Motion>", self._b1_move)
        cv.bind("<ButtonRelease-1>", self._b1_up)
        for b in ("<ButtonPress-2>", "<ButtonPress-3>"):
            cv.bind(b, self._pan_start)
        for b in ("<B2-Motion>", "<B3-Motion>"):
            cv.bind(b, self._pan_move)
        for b in ("<ButtonRelease-2>", "<ButtonRelease-3>"):
            cv.bind(b, lambda e: self.redraw())
        cv.bind("<Double-Button-1>", self._dbl)
        cv.bind("<MouseWheel>", self._wheel)
        cv.bind("<Button-4>", lambda e: self._zoom_at(e.x, e.y, 1.2))
        cv.bind("<Button-5>", lambda e: self._zoom_at(e.x, e.y, 1 / 1.2))
        cv.bind("<Motion>", self._motion)
        cv.bind("<Configure>", lambda e: self.redraw_soon())       # 창 크기 변화가 여러 번 와도 한 번만 그림

        self.info_box = ttk.Frame(right)
        self.info_box.pack(fill="both", expand=True)
        self._build_works(self.info_box, "Works (목록)")          # 오른쪽 목록 = 메인
        self._build_works(self.left_dock, "Works 2")             # 왼쪽 목록 (보기 ▾ › 목록 양쪽)
        self._build_prop()                                       # 부재 정보 = 목록 오른쪽 클릭 › Property
        if self.list_dock.get() == "both":
            pw.insert(0, self.left_dock, weight=1)
        self._build_stage_panel(right, left)
        self._build_sv_panel(right)
        self._build_sv_strip(left)

        lf = tk.Frame(self.root, bg=TH.LINE)
        lf.pack(fill="x", side="bottom", before=pw)       # 로그·상태줄은 창이 작아도 항상 보이게 (아래부터 자리 확보)
        self.log_txt = tk.Text(lf, height=3, font=TH.FONT_MONO, bg=TH.PANEL, fg=TH.MUTED, relief="flat",
                               padx=10, pady=4, highlightthickness=0)
        self.log_txt.pack(fill="x", side="left", expand=True, pady=(1, 0))
        sbar = tk.Frame(self.root, bg=TH.LINE)
        sbar.pack(fill="x", side="bottom", before=lf)
        self.prog = ttk.Progressbar(sbar, mode="indeterminate", length=220)
        self.prog_lbl = ttk.Label(sbar, text="", style="Status.TLabel", foreground=TH.TOP_HI)
        self.status = ttk.Label(sbar, text="DXF 평면도를 열거나 DB에서 불러오세요.", anchor="w",
                                style="Status.TLabel")
        self.status.pack(side="left", fill="x", expand=True)

    def _build_header(self):
        from cad_analysis import __version__
        hd = self._hd_logo(TH.APP_SUB)
        self.hd_doc = tk.Label(hd, text="도면을 열거나 DB에서 불러오세요", bg=TH.NAVY, fg=TH.TOP_SUB, font=TH.FONT_M)
        self.hd_doc.pack(side="left")
        tk.Label(hd, text=f"v{__version__}", bg=TH.NAVY, fg=TH.NAVY_L, font=TH.FONT_MONO).pack(side="right", padx=(6, 16))
        self.hd_ai = tk.Label(hd, text="● AI 확인 중", bg=TH.NAVY, fg=TH.NAVY_L, font=TH.FONT)
        self.hd_ai.pack(side="right", padx=6)
        self.hd_lic = tk.Label(hd, text="", bg=TH.NAVY, fg=TH.NAVY_L, font=TH.FONT, cursor="hand2")
        self.hd_lic.pack(side="right", padx=10)
        self.hd_lic.bind("<Button-1>", lambda e: self.help_license())
        self.root.after(200, self._show_license)

    def _hd_logo(self, sub):
        """머리줄 왼쪽: 파란 사각 로고 + StrCAD + 부제(연파랑) + 구분선 — CAD Analysis · BDOI 같이 씀"""
        return TH.header(self.root, sub)

    # ---------------------------------------------------------------- ribbon helpers
    @staticmethod
    def _grp(parent, title):
        """리본 묶음 — 제목만 있고 테두리 없음, 묶음 사이는 세로 구분선 (theme: Grp.TLabelframe)"""
        if parent.winfo_children():
            tk.Frame(parent, bg=TH.LINE, width=1).pack(side="left", fill="y", padx=(4, 4), pady=(6, 4))
        g = ttk.LabelFrame(parent, text=title, padding=(4, 2, 4, 4), style="Grp.TLabelframe")
        g.pack(side="left", fill="y", padx=2)
        return g

    @staticmethod
    def _big(parent, text, cmd, w=9, accent=False):
        """리본 큰 버튼 — 글자 첫 줄의 그림 문자(📂 …)는 선 아이콘으로 바뀜 (theme.EMOJI_ICON)"""
        key, rest = TH.split_icon(text)
        im = TH.icon(key, white=accent) if key else None
        b = ttk.Button(parent, text=rest if im is not None else text, command=cmd, width=w,
                       style="RibbonAccent.TButton" if accent else "Ribbon.TButton")
        if im is not None:
            b.configure(image=im, compound="top")
            b._icon = im
        b.pack(side="left", padx=2, pady=2, fill="y")
        return b

    def _rib_file(self, p):
        g = self._grp(p, "도면")
        self._big(g, "🆕\n새\n프로젝트", self.new_project, 8, accent=True)
        self._big(g, "📁\n기존 프로젝트\n불러오기", self.open_db, 11)
        self._big(g, "🏢\n층 정보\n(Story)", self.open_story, 8)
        g = self._grp(p, "DB")
        self._big(g, "💾\n저장\n(Ctrl+S)", self.save_db, 8)
        self._big(g, "💾\n다른 이름\n저장", lambda: self.save_db(as_new=True), 8)
        g = self._grp(p, "내보내기")
        self._big(g, "📊\n엑셀\n(CSV)", lambda: self.export("csv"), 7)
        self._big(g, "📐\n중심선\n(DXF)", lambda: self.export("dxf"), 7)
        self._big(g, "📄\nGEN\n(txt)", self.export_gen, 7)

    def _build_view_menu(self, bar):
        """보기 (부재 표시·원도면선·화면) — 화면 아래 줄의 👁 보기 ▾ 에서 언제든."""
        mb = ttk.Menubutton(bar, text="👁 보기 ▾", direction="above")
        mn = tk.Menu(mb, tearoff=0)
        mb["menu"] = mn
        for k in ALL_KINDS:
            mn.add_checkbutton(label=KIND_KO[k], variable=self.show[k], command=self.redraw)
        mn.add_checkbutton(label="슬래브", variable=self.show_slab, command=self.redraw)
        mn.add_separator()
        for t, v in (("캐드 도면(원도면선)", self.show_bg), ("그리드", self.show_grid), ("기둥외곽", self.show_outline),
                     ("부재명", self.show_names), ("절점", self.show_nodes), ("검측위치", self.show_survey),
                     ("스케치", self.show_sketch), ("배경 사진", self.show_photo)):
            mn.add_checkbutton(label=t, variable=v, command=self.redraw)
        mn.add_separator()
        mn.add_command(label="🗺 캐드 도면 켜기/끄기", command=self.toggle_cad)
        mn.add_radiobutton(label="목록: 오른쪽만", value="right", variable=self.list_dock, command=self.set_dock)
        mn.add_radiobutton(label="목록: 양쪽 (왼쪽+오른쪽)", value="both", variable=self.list_dock, command=self.set_dock)
        mn.add_command(label="⛶ 전체보기", command=self.fit)
        mn.add_command(label="＋ 확대", command=lambda: self._zoom_at(self.cv.winfo_width() / 2,
                                                                    self.cv.winfo_height() / 2, 1.5))
        mn.add_command(label="－ 축소", command=lambda: self._zoom_at(self.cv.winfo_width() / 2,
                                                                    self.cv.winfo_height() / 2, 1 / 1.5))
        mn.add_command(label="📐 좌표계…", command=self.coord_dialog)
        mn.add_separator()
        mn.add_command(label="범례: 실선 = 도면 표기 이름 · 점선 = 추정/미표기 · ◆ = 형상판별", state="disabled")
        mb.pack(side="left", padx=(4, 2))
        # 원본(캐드 도면선 · PDF/사진 배경)만 바로 켜고 끄는 버튼 — 보기 메뉴와 따로 (수시로 껐다 켰다)
        self.show_orig = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="📄 원본", variable=self.show_orig, style="Toolbutton",
                        command=self.toggle_original).pack(side="left", padx=(0, 8))
        ttk.Button(bar, text="⛶", width=3, command=self.fit).pack(side="left")
        self.sel_mode_lbl = tk.Label(bar, text="☝ 클릭 선택 (Ctrl+Shift+S)", fg="#1d4ed8", bg=TH.PANEL, cursor="hand2",
                                     font=(TH.FAM, 9, "bold"))
        self.sel_mode_lbl.pack(side="left", padx=8)
        self.sel_mode_lbl.bind("<Button-1>", lambda e: self.toggle_drag_select())

    def _rib_edit(self, p):
        g = self._grp(p, "도구")
        for i, (k, t) in enumerate(TOOLS):
            ttk.Radiobutton(g, text=t, value=k, variable=self.tool, command=self._tool_changed,
                            style="Toolbutton").grid(row=i // 3, column=i % 3, sticky="ew", padx=1, pady=1)
        g = self._grp(p, "새 부재")
        ttk.Label(g, text="선부재").grid(row=0, column=0, sticky="w")
        self.new_kind = tk.StringVar(value=KIND_KO["girder"])
        ttk.Combobox(g, textvariable=self.new_kind, state="readonly", width=6,
                     values=[KIND_KO[k] for k in ("girder", "beam", "wall", "masonry")]).grid(row=0, column=1, sticky="w")
        ttk.Label(g, text="폭/두께").grid(row=0, column=2, sticky="w", padx=(6, 0))
        self.new_w = tk.StringVar(value="400")
        ttk.Entry(g, textvariable=self.new_w, width=6).grid(row=0, column=3, sticky="w")
        ttk.Label(g, text="기둥 b×h").grid(row=1, column=0, sticky="w")
        cf = ttk.Frame(g)
        cf.grid(row=1, column=1, columnspan=2, sticky="w")
        self.new_b = tk.StringVar(value="600")
        self.new_h = tk.StringVar(value="600")
        ttk.Entry(cf, textvariable=self.new_b, width=5).pack(side="left")
        ttk.Label(cf, text="×").pack(side="left")
        ttk.Entry(cf, textvariable=self.new_h, width=5).pack(side="left")
        ttk.Label(g, text="이름").grid(row=1, column=2, sticky="e", padx=(6, 0))
        self.new_name = tk.StringVar(value="")
        ttk.Entry(g, textvariable=self.new_name, width=6).grid(row=1, column=3, sticky="w")

        g = self._grp(p, "객체 스냅 (F3)")
        ttk.Checkbutton(g, text="사용", variable=self.os_on, command=self._os_changed).grid(row=0, column=0, sticky="w")
        labels = (("node", "절점"), ("end", "끝점"), ("mid", "중간점"), ("int", "교차점"),
                  ("per", "수직"), ("nea", "근접"), ("grid", "그리드"), ("member", "부재 위"))
        for i, (k, t) in enumerate(labels):
            ttk.Checkbutton(g, text=t, variable=self.os_modes[k], command=self._os_changed).grid(
                row=i % 2, column=1 + i // 2, sticky="w", padx=2)
        ttk.Label(g, text="감도(px)").grid(row=1, column=0, sticky="w")
        sp = ttk.Spinbox(g, from_=3, to=40, textvariable=self.snap_px, width=4, command=self._os_changed)
        sp.grid(row=1, column=0, sticky="e", padx=(52, 0))

        g = self._grp(p, "실행 취소")
        self._big(g, "↶\n되돌리기", self.undo, 7)
        self._big(g, "↷\n다시실행", self.redo, 7)
        g = self._grp(p, "도움말")
        self.tool_help = ttk.Label(g, text=TOOL_HELP["select"], foreground="#555", wraplength=250,
                                   justify="left", font=(TH.FAM, 8))
        self.tool_help.pack()

    def _rib_struct(self, p):
        g = self._grp(p, "도면")
        self._big(g, "⬜\n빈 도면\n열기", self.open_blank, 7)
        ob = self._big(g, "📂\n도면 열기\n▾", None, 8, accent=True)
        ob.config(command=lambda b=ob: self._open_menu(b))
        self._big(g, "🗺\n캐드도면\n켜기/끄기", self.toggle_cad, 8)
        g = self._grp(p, "분석")
        self._big(g, "⚙\n분석\n설정", self.analysis_settings, 6)
        self._big(g, "🗂\n레이어\n파악", lambda: self.open_layers(False), 6)
        self._big(g, "🔍\n레이어\n분석", lambda: self.open_layers(True), 6)
        self._big(g, "⬚\n영역\n선택", self.back_to_preview, 6)
        self._big(g, "▶\n분석\n시작", lambda: self.start_analysis("struct"), 6, accent=True)
        g = self._grp(p, "후처리")
        self._big(g, "✎\n부재네임\n수정", self.name_editor, 8)
        self.member_btn = self._big(g, "🧱\nMember", lambda: self.toggle_member(), 7)
        self._big(g, "▦\n슬래브\n인식", self.recognize_slabs, 6)
        self._big(g, "⟷\n일자로\n펴기", self.straighten_now, 6)
        self._big(g, "📥\n일람표\n가져오기", self.import_schedule, 7, accent=True)
        g = self._grp(p, "층")
        self._big(g, "⏩\n층별\n일괄 분석", self.open_batch, 7, accent=True)
        sm = ttk.Frame(g)                                  # 좁은 화면에서도 보이게 작은 버튼 세로로
        sm.pack(side="left", padx=2, fill="y")
        for t, c in (("⊕ 기준점 찍기", self.pick_ref_point), ("🔍 층별 부재검토", self.story_check), ("🧊 3D 모델", self.view_3d)):
            ttk.Button(sm, text=t, command=c, width=13).pack(fill="x", pady=1)
        g = self._grp(p, "AI 검토")
        self._big(g, "🤖\nAI 검토\n실행", self.ai_review, 7)
        self._big(g, "⚙\nAI\n설정", self.ai_settings, 6)

    def _open_menu(self, btn):
        """📂 도면 열기 ▾ — 버튼 바로 아래에 DXF / PDF / 사진"""
        mn = tk.Menu(self.root, tearoff=0)
        mn.add_command(label="📂  DXF 열기", command=self.open_dxf)
        mn.add_command(label="📄  PDF 열기", command=self.open_pdf)
        mn.add_command(label="📷  사진 열기", command=self.open_photo)
        mn.add_separator()
        mn.add_command(label="📑  PDF 시트 등록 (쪽마다 구조도면·일람표·건축도면 → Works › Sheets)", command=self.register_pdf)
        try:
            mn.tk_popup(btn.winfo_rootx(), btn.winfo_rooty() + btn.winfo_height())
        finally:
            mn.grab_release()

    def _popup(self, attr, title):
        """설정 팝업 (한 번 만들고 닫으면 숨김) → (창, 새로 만들었는지)"""
        w = getattr(self, attr, None)
        if w is not None and w.winfo_exists():
            w.deiconify()
            w.lift()
            return w, False
        w = tk.Toplevel(self.root)
        w.title(title)
        w.transient(self.root)
        w.resizable(False, False)
        w.protocol("WM_DELETE_WINDOW", lambda: (self._save_cfg(), w.withdraw()))
        w.bind("<Escape>", lambda e: (self._save_cfg(), w.withdraw()))
        setattr(self, attr, w)
        return w, True

    def _place_popup(self, w):
        w.update_idletasks()
        x = self.root.winfo_pointerx() - 40
        y = self.root.winfo_pointery() + 20
        w.geometry(f"+{max(0, x)}+{max(0, y)}")

    def analysis_settings(self):
        """⚙ 분석 설정 — 인식 스타일 · 미표기 이름 추정 · 벽/기둥 최소 크기"""
        w, new = self._popup("_an_win", "분석 설정")
        if new:
            f = ttk.Frame(w, padding=12)
            f.pack(fill="both")
            ttk.Label(f, text="종류 (인식 스타일)", font=TH.FONT_B).pack(anchor="w")
            ttk.Combobox(f, textvariable=self.src_style, state="readonly", width=22,
                         values=list(STYLE_KO.values())).pack(anchor="w", pady=(2, 8))
            ttk.Checkbutton(f, text="미표기 이름 추정", variable=self.infer, command=self._save_cfg).pack(anchor="w")
            ttk.Label(f, text="작은 부재 제외", font=TH.FONT_B).pack(anchor="w", pady=(10, 2))
            self.size_fields(f).pack(anchor="w")
            ttk.Button(f, text="닫기", command=lambda: (self._save_cfg(), w.withdraw())).pack(anchor="e", pady=(12, 0))
        self._place_popup(w)

    def ai_settings(self):
        """⚙ AI 설정 — AI 검토 옵션 · Ollama 주소 · 모델"""
        w, new = self._popup("_ai_win", "AI 검토 설정")
        if new:
            f = ttk.Frame(w, padding=12)
            f.pack(fill="both")
            ttk.Label(f, text="AI 검토 항목", font=TH.FONT_B).pack(anchor="w")
            ttk.Checkbutton(f, text="레이어 역할 검증", variable=self.rv_layers, command=self._save_cfg).pack(anchor="w")
            ttk.Checkbutton(f, text="거더 끝 기둥 추정", variable=self.rv_cols, command=self._save_cfg).pack(anchor="w")
            ttk.Label(f, text="Ollama (AI 모델)", font=TH.FONT_B).pack(anchor="w", pady=(10, 2))
            of = ttk.Frame(f)
            of.pack(anchor="w")
            self._ollama_fields(of)
            ttk.Button(f, text="닫기", command=lambda: (self._save_cfg(), w.withdraw())).pack(anchor="e", pady=(12, 0))
            self._refresh_models() if hasattr(self, "_refresh_models") else None
        self._place_popup(w)

    def _rib_arch(self, p):
        g = self._grp(p, "1. 영역 → 분석")
        self._big(g, "⬚\n영역 선택", self.back_to_preview, 8)
        self._big(g, "▶\n분석 시작", lambda: self.start_analysis("arch"), 9, accent=True)
        self._big(g, "🗂\n레이어\n매핑", self.show_layers, 7)
        self._big(g, "↻\n다시 분석", self.reanalyze, 8)
        g = self._grp(p, "건축도면 → 구조부재")
        ttk.Checkbutton(g, text="비내력벽(조적·경량) 포함", variable=self.ar_part, command=self._save_cfg).grid(
            row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(g, text="벽 최소 두께").grid(row=1, column=0, sticky="w")
        ttk.Spinbox(g, from_=80, to=400, increment=10, textvariable=self.ar_minw, width=5,
                    command=self._save_cfg).grid(row=1, column=1, sticky="w")
        ttk.Label(g, text="mm 미만 제외").grid(row=1, column=2, sticky="w")
        ttk.Checkbutton(g, text="그리드 이름으로 기둥 명명 (X2-Y3)", variable=self.ar_grid,
                        command=self._save_cfg).grid(row=0, column=3, columnspan=3, sticky="w", padx=(10, 0))
        ttk.Checkbutton(g, text="기둥열 사이 거더 추정, 폭", variable=self.ar_girder,
                        command=self._save_cfg).grid(row=1, column=3, sticky="w", padx=(10, 0))
        ttk.Spinbox(g, from_=200, to=1200, increment=50, textvariable=self.ar_gw, width=5,
                    command=self._save_cfg).grid(row=1, column=4, sticky="w")
        g = self._grp(p, "후처리")
        self._big(g, "✎\n부재네임\n수정", self.name_editor, 8)
        self._big(g, "🧱\nMember", lambda: self.toggle_member(), 7)
        g = self._grp(p, "2. AI 2차 검토")
        self._big(g, "🤖\n2차 검토\n실행", self.ai_review, 9)
        ttk.Checkbutton(g, text="분석 후\n자동 실행", variable=self.auto_review, command=self._save_cfg).pack(
            side="left", padx=4)
        self._ollama_group(p)

    def _ollama_group(self, p):
        g = self._grp(p, "Ollama")
        self._ollama_fields(g)

    def _ollama_fields(self, g):
        if not hasattr(self, "model_cbs"):
            self.model_cbs, self.ai_states = [], []
        f = ttk.Frame(g)
        f.pack(side="left", padx=2)
        ttk.Checkbutton(f, text="Ollama", variable=self.use_ai, command=self._save_cfg).grid(row=0, column=0, sticky="w")
        st = ttk.Label(f, text="●", foreground="#999")
        st.grid(row=0, column=1, sticky="w")
        self.ai_states.append(st)
        ttk.Entry(f, textvariable=self.host, width=22).grid(row=0, column=2, columnspan=2, sticky="w")
        ttk.Label(f, text="모델").grid(row=1, column=0, sticky="w")
        cb = ttk.Combobox(f, textvariable=self.model, width=18)
        cb.grid(row=1, column=1, columnspan=2, sticky="w")
        cb.bind("<<ComboboxSelected>>", lambda e: self._save_cfg())
        self.model_cbs.append(cb)
        ttk.Button(f, text="⟳", width=3, command=self._refresh_models).grid(row=1, column=3, sticky="w")

    def _rib_sched(self, p):
        g = self._grp(p, "부재리스트")
        self._big(g, "📋\n부재\n리스트", lambda: self.toggle_schedule(), 8, accent=True)
        g = self._grp(p, "일람표 (모든 층)")
        self._big(g, "📥\n일람표\n가져오기", self.import_schedule, 8, accent=True)
        self._big(g, "📑\n일람표\n보기", self.show_schedule_list, 7)
        self._big(g, "🔗\n도면 부재와\n매칭", self.match_schedule, 9)
        self._big(g, "📋\nAuto Table\n에서 고치기", self.edit_in_autotable, 9)
        self._big(g, "💾\n.atbl\n저장", self.export_atbl, 6)
        g = self._grp(p, "층")
        self._big(g, "🏢\n층 정보\n(Story)", self.open_story, 8)
        self._big(g, "⏩\n층별\n일괄 분석", self.open_batch, 7, accent=True)
        self._big(g, "⊕\n기준점\n찍기", self.pick_ref_point, 6)
        self._big(g, "🔍\n층별\n부재검토", self.story_check, 7)
        self._big(g, "🧊\n3D\n모델", self.view_3d, 6)
        g = self._grp(p, "안내")
        ttk.Label(g, font=(TH.FAM, 9), foreground="#555", justify="left", wraplength=430,
                  text="일람표는 모든 층이 한 파일에 묶여 있어 프로젝트에 한 번 넣습니다 (부호 앞 -1 = B1, R = 지붕층).\n"
                       "층별 도면은 🏢 층 정보에서 Tracing Drawing 으로 연결 → 🔗 매칭 때 그 층의 부재와 이어집니다.").pack(
            side="left", padx=6)

    def _rib_survey(self, p):
        g = self._grp(p, "검측 도구")
        for i, (k, t) in enumerate((("select", "선택"), ("point", "검측점"), ("span", "검측구간"),
                                    ("delete", "삭제"))):
            ttk.Radiobutton(g, text=t, value=k, variable=self.sv_tool, command=self._sv_tool_changed,
                            style="Toolbutton").grid(row=i // 2, column=i % 2, sticky="ew", padx=1, pady=1)
        g = self._grp(p, "새 검측 용도")
        self.sv_purpose_cb = ttk.Combobox(g, textvariable=self.sv_purpose, values=list(self.P), state="readonly",
                                          width=14, font=(TH.FAM, 10))
        self.sv_purpose_cb.pack(anchor="w")
        ttk.Button(g, text="＋ 용도 추가", command=self._sv_add_purpose).pack(anchor="w", pady=(4, 0))
        g = self._grp(p, "도면 없이")
        self._big(g, "📷\n새 조사\n도면", self.new_field_sheet, 7)
        self._big(g, "📏\n축척\n맞추기", self.calibrate_scale, 7)
        g = self._grp(p, "기록")
        self._big(g, "📤\n조사표 CSV", self.survey_export, 10)
        self._big(g, "🧹\n검측점\n정리", self.survey_arrange, 8)
        self._big(g, "📐\n검측·스케치\nDXF", self.survey_dxf, 10)
        self._big(g, "📑\n손상물량표\n·사진첩", self.damage_report, 10)
        self._big(g, "📑\n도면 LIST", self._sv_sheet_list, 9)
        ttk.Checkbutton(g, text="검측위치\n표시", variable=self.show_survey, command=self.redraw).pack(side="left", padx=4)
        self.sv_vis_mb = ttk.Menubutton(g, text="👁 표시할\n조사 ▾", direction="below")
        self.sv_vis_menu = tk.Menu(self.sv_vis_mb, tearoff=0, postcommand=self._sv_vis_build)
        self.sv_vis_mb["menu"] = self.sv_vis_menu
        self.sv_vis_mb.pack(side="left", padx=4)
        ttk.Checkbutton(g, text="현장\n스케치", variable=self.show_sketch, command=self.redraw).pack(side="left", padx=4)
        g = self._grp(p, "부재")
        self.sched_btn = self._big(g, "📋\n부재\n리스트", lambda: self.toggle_schedule(), 8)
        g = self._grp(p, "휴대폰·패드")
        self._big(g, "📱\n모바일로\n내보내기", self.mobile_export, 9)
        self._big(g, "📥\n모바일 DB\n가져오기", self.mobile_import, 9)
        self._big(g, "📷\n원본 사진\n불러오기", self.originals_import, 9)
        self.wifi_btn = self._big(g, "📶\nWi-Fi\n연결", self.mobile_wifi, 7)
        self._big(g, "👥\n검토자\n협업", self.collab_dialog, 7)
        g = self._grp(p, "안내")
        self.sv_help = ttk.Label(g, font=(TH.FAM, 8), foreground="#555", justify="left", wraplength=360,
                                 text=SV_HELP["point"])
        self.sv_help.pack()

    def _rib_help(self, p):
        g = self._grp(p, "도움말")
        self._big(g, "📖\n사용법", self.help_usage)
        self._big(g, "⌨\n단축키", self.help_keys)
        self._big(g, "🔑\n라이선스", self.help_license)
        self._big(g, "ℹ\n정보", self.help_about)

    def _build_info(self, parent):
        info = ttk.LabelFrame(parent, text="부재 정보", padding=8)
        info.pack(fill="x", padx=2, pady=(4, 2))
        nm = ttk.Frame(info)
        nm.pack(fill="x")
        self.name_var = tk.StringVar(value="-")
        self.name_lbl = ttk.Label(nm, textvariable=self.name_var, font=(TH.FAM, 14, "bold"))
        self.name_lbl.pack(side="left")
        self.edit_btn = ttk.Button(nm, text="✎", width=3, command=self._edit_name)
        self.edit_btn.pack(side="left", padx=6)
        self.name_edit = ttk.Frame(nm)
        self.name_entry = ttk.Entry(self.name_edit, width=12, font=FONT_B)
        self.name_entry.pack(side="left")
        ttk.Button(self.name_edit, text="✔", width=3, command=self._edit_ok).pack(side="left", padx=2)
        ttk.Button(self.name_edit, text="✖", width=3, command=self._edit_cancel).pack(side="left")
        self.name_entry.bind("<Return>", lambda e: self._edit_ok())
        self.name_entry.bind("<Escape>", lambda e: self._edit_cancel())

        kf = ttk.Frame(info)
        kf.pack(fill="x", pady=(6, 0))
        ttk.Label(kf, text="종류", foreground="#555", font=FONT, width=11).pack(side="left")
        self.kind_var = tk.StringVar()
        self.kind_cb = ttk.Combobox(kf, textvariable=self.kind_var, state="disabled", width=8,
                                    values=[KIND_KO[k] for k in ALL_KINDS])
        self.kind_cb.pack(side="left")
        self.kind_cb.bind("<<ComboboxSelected>>", self._kind_changed)
        self.kind_note = ttk.Label(kf, text="", foreground="#888", font=FONT)
        self.kind_note.pack(side="left", padx=6)

        self.info_rows = {}
        grid = ttk.Frame(info)
        grid.pack(fill="x", pady=(4, 0))
        for r, key in enumerate(("크기", "길이 L(중심)", "순경간 ln", "시점", "종점", "중심", "각도", "절점",
                                 "레이어", "이름 근거", "도면 표기", "일람표", "현장조사", "비고")):
            ttk.Label(grid, text=key, foreground="#555", font=FONT, width=11).grid(row=r, column=0, sticky="nw")
            v = tk.StringVar(value="")
            ttk.Label(grid, textvariable=v, font=FONT, wraplength=300, justify="left").grid(
                row=r, column=1, sticky="w")
            self.info_rows[key] = v

        sf = ttk.Frame(info)
        sf.pack(fill="x", pady=(6, 0))
        self.sel_lbl = ttk.Label(sf, text="")      # kept for compatibility (not shown)
        ttk.Label(sf, text="폭/b", font=FONT).pack(side="left")
        self.ed_w = tk.StringVar()
        ttk.Entry(sf, textvariable=self.ed_w, width=6).pack(side="left", padx=2)
        ttk.Label(sf, text="춤/h", font=FONT).pack(side="left")
        self.ed_d = tk.StringVar()
        ttk.Entry(sf, textvariable=self.ed_d, width=6).pack(side="left", padx=2)
        ttk.Button(sf, text="크기 적용", command=self.apply_size).pack(side="left", padx=2)
        ttk.Button(sf, text="i분리", width=5, command=lambda: self.detach_end(1)).pack(side="left")
        ttk.Button(sf, text="j분리", width=5, command=lambda: self.detach_end(2)).pack(side="left", padx=2)
        ttk.Button(sf, text="삭제", width=5, command=self.delete_selected).pack(side="left")

        df = ttk.LabelFrame(parent, text="일람표 단면 (Auto Table 그림)", padding=4)
        df.pack(fill="x", padx=2, pady=(2, 2))
        self.design_cv = tk.Canvas(df, height=190, bg=TH.SOFT, highlightthickness=1, highlightbackground=TH.LINE)
        self.design_cv.pack(fill="x")
        self.design_cv.bind("<Configure>", lambda e: self._draw_design())
        dbf = ttk.Frame(df)
        dbf.pack(fill="x", pady=(4, 0))
        ttk.Button(dbf, text="✎ 일람표 고치기", command=self.edit_design).pack(side="left")
        ttk.Button(dbf, text="Auto Table 에서 열기", command=self.edit_in_autotable).pack(side="left", padx=4)
        ttk.Label(parent, text="목록에서 부재를 오른쪽 클릭 › Property 로 이 창을 엽니다. 도면에서 부재를 고르면 여기 내용이 바뀝니다.",
                  font=(TH.FAM, 8), foreground="#6B7280", wraplength=360).pack(fill="x", padx=6, pady=4)

    # ======================================================================= infra
    def log(self, msg):
        self.q.put(("log", str(msg)))

    def _poll(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "log":
                    self.log_txt.insert("end", payload + "\n")
                    self.log_txt.see("end")
                    self.status.config(text=("⏳ " if self.busy else "") + payload)
                elif kind == "call":
                    payload()
        except queue.Empty:
            pass
        self.root.after(80, self._poll)

    def _run_bg(self, fn, done=None, busy_msg="처리 중…"):
        if self.busy:
            return
        import gc
        gc.collect()          # 버려진 Tk 변수는 메인 스레드에서 정리 (작업 스레드에서 정리되면 경고)
        self.busy = True
        self.status.config(text=busy_msg)
        self.root.config(cursor="watch")
        self._busy_msg = busy_msg
        self.prog_lbl.config(text="⏳ " + busy_msg)
        self.prog.pack(side="right", padx=8, pady=2)
        self.prog_lbl.pack(side="right")
        self.prog.start(12)

        def work():
            try:
                r, err = fn(), None
            except Exception as e:      # noqa: BLE001 — show any failure to the user
                import traceback
                r, err = None, e
                self.log(traceback.format_exc())

            def fin():
                self.busy = False
                self.root.config(cursor="")
                self.prog.stop()
                self.prog.pack_forget()
                self.prog_lbl.pack_forget()
                if err:
                    messagebox.showerror("오류", str(err), parent=self.root)
                elif done:
                    done(r)
            self.q.put(("call", fin))
        threading.Thread(target=work, daemon=True).start()

    def _save_cfg(self):
        self.cfg.update(ollama_host=self.host.get().strip(), ollama_model=self.model.get().strip(),
                        use_ollama=self.use_ai.get(), infer_names=self.infer.get(),
                        wall_girder=self.wg_var.get(), auto_review=self.auto_review.get(),
                        review_layers=self.rv_layers.get(), review_columns=self.rv_cols.get(),
                        analysis_kind=self.analysis_kind, arch=self._arch_opts())
        S.save(self.cfg)

    def _arch_opts(self):
        def iv(v, d):
            try:
                return int(v.get())
            except (tk.TclError, ValueError):
                return d
        return {"include_partitions": self.ar_part.get(), "min_wall": iv(self.ar_minw, 150),
                "grid_names": self.ar_grid.get(), "infer_girders": self.ar_girder.get(),
                "girder_width": iv(self.ar_gw, 400)}

    def _client(self):
        if not self.use_ai.get() or not self.model.get().strip():
            return None
        return OllamaClient(self.host.get().strip(), self.model.get().strip())

    def _refresh_models(self):
        host = self.host.get().strip()

        def work():
            try:
                ms = OllamaClient(host).list_models()
            except OllamaError as e:
                ms = e

            def fin():
                # 확인 도중 닫힌 AI 설정 창의 글자·목록은 빼고 (닫힌 창을 고치려다 오류 나지 않게)
                self.ai_states = [w for w in self.ai_states if w.winfo_exists()]
                self.model_cbs = [c for c in self.model_cbs if c.winfo_exists()]
                if isinstance(ms, Exception):
                    for w in self.ai_states:
                        w.config(foreground=TH.NG)
                    self.hd_ai.config(text="● AI 꺼짐 (규칙 사용)", fg=TH.TOP_SUB)
                    self.log(f"Ollama 미연결 — 규칙 기반으로 동작합니다. ({host})")
                    return
                for cb in self.model_cbs:
                    cb["values"] = ms
                if ms and self.model.get() not in ms:
                    self.model.set(ms[0])
                for w in self.ai_states:
                    w.config(foreground=TH.OK if ms else TH.AMBER)
                self.hd_ai.config(text=f"● AI {self.model.get() or '모델 없음'}", fg="#7EE0A1" if ms else TH.AMBER)
                self.log(f"Ollama 연결됨: 모델 {len(ms)}개" + ("" if ms else " (ollama pull 로 모델 설치 필요)"))
                self._save_cfg()
            self.q.put(("call", fin))
        threading.Thread(target=work, daemon=True).start()

    def _set_dirty(self, v=True):
        self.dirty = v
        base = f"{TH.APP_NAME} {TH.APP_SUB}"
        name = self.db_name or (os.path.basename(self.res.source_file) if self.res else "")
        self.root.title(f"{base} — {name}{' *' if v else ''}" if name else base)
        if hasattr(self, "hd_doc"):
            kind = {"arch": "건축도면", "struct": "구조도면"}.get(getattr(self.res, "kind", ""), "") if self.res else ""
            parts = [p for p in (self.project, name, kind) if p]
            self.hd_doc.config(text=("  ·  ".join(parts) + ("   ● 저장 안 됨" if v else "")) if parts
                               else "도면을 열거나 DB에서 불러오세요")

    def _confirm_discard(self):
        if self.mode == "stage" and self.st:
            if not messagebox.askyesno("단계 인식", "단계 인식 중인 결과가 사라집니다. 계속할까요?", parent=self.root):
                return False
            self._stage_close()
            return True
        if hasattr(self, "_sv_edit") and not self._sv_guard():
            return False
        if not self.dirty:
            return True
        r = messagebox.askyesnocancel("저장", "현재 분석(편집 포함)이 저장되지 않았습니다. DB에 저장할까요?",
                                      parent=self.root)
        if r is None:
            return False
        if r:
            return self.save_db()
        return True

    def _on_close(self):
        if self._confirm_discard():
            self.root.destroy()

    # ======================================================================= open / region / analyse
    def open_file(self):
        if self.busy or not self._confirm_discard():
            return
        path = filedialog.askopenfilename(
            parent=self.root, title="구조평면도 열기", initialdir=self.cfg.get("last_dir") or None,
            filetypes=[("DXF / DWG / PDF / 도면 사진 / 현장조사(.strsv)", "*.dxf *.dwg *.pdf *.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp *.strsv"),
                       ("DXF", "*.dxf"), ("PDF 도면", "*.pdf"), ("도면 사진·이미지", "*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp"),
                       ("모든 파일", "*.*")])
        if not path:
            return
        self.cfg["last_dir"] = os.path.dirname(path)
        self._save_cfg()
        if os.path.splitext(path)[1].lower() in IMG_EXT:
            self.new_field_sheet(path=path, mode="recognize", confirmed=True)
            return
        if path.lower().endswith(".strsv"):                 # 휴대폰 현장조사 파일 → 가져와서 바로 열기
            self.mobile_import(path=path, confirmed=True)
            return
        self.load_path(path)

    def load_path(self, path):
        self._ensure_2d()
        self.log_txt.delete("1.0", "end")
        self.log(f"열기: {path}")

        def work():
            dd = load_drawing(path, progress=self.log)
            plans = detect_plans(dd)
            return dd, plans

        def done(r):
            self._stage_close()
            self._pre_bg = None
            self.set_style("dxf")
            self.dd, self.plans = r
            self._roles, self._roles_ok = {}, False
            self.res, self.members, self.sel = None, [], None
            self.db_id, self.db_name = None, ""
            self.region, self.region_label, self.sub = None, "", None
            self.undo_stack.clear(); self.redo_stack.clear()
            self._set_dirty(False)
            self._fill_tree(); self._show_info(None)
            self.mode = "preview"
            self._pv_osnap_build()
            n = len(self.plans)
            if n == 1:
                self.select_region(self.plans[0], "평면 1", quiet=True)
            self.fit()
            self.log(f"평면 후보 {n}개 — 분석할 평면을 클릭해서 선택한 뒤, [구조도면 분석] 또는 [건축도면 분석] 탭의 "
                     f"▶ 분석 시작을 누르세요. (드래그 = 영역 지정, 빈 곳 더블클릭 = 전체)")
            if self._tab_key() not in ("struct", "arch"):
                self.rb.select(self.tabs["arch" if self.analysis_kind == "arch" else "struct"])
        self._run_bg(work, done, "도면 읽는 중…")

    def back_to_preview(self):
        self._ensure_2d()
        if self.mode == "preview":
            return
        if self.mode == "stage":
            self.stage_back() if self.stage == "vert" else (
                messagebox.askyesno("영역 선택", "단계 인식을 끝내고 영역 선택으로 돌아갈까요?", parent=self.root)
                and (self._stage_close(), setattr(self, "mode", "preview"), self.fit()))
            return
        if self.dd is None:
            path = self.res.source_file if self.res else ""
            if path and os.path.exists(path):
                if self._confirm_discard():
                    self.load_path(path)
            else:
                messagebox.showinfo("영역 선택", "원본 DXF를 먼저 여세요.", parent=self.root)
            return
        if not self._confirm_discard():
            return
        self.mode = "preview"
        self.sel = None
        self.fit()
        self.log("분석할 평면을 클릭(또는 드래그)해서 선택한 뒤 ▶ 분석 시작을 누르세요."
                 + (f" 현재 선택: {self.region_label}" if self.region else ""))

    def select_region(self, rect, label="", quiet=False, ask=False):
        """Mark the area to analyse (nothing is analysed until ▶ 분석 시작).
        ask=True (도면을 클릭·드래그해서 고를 때) → 영역 이름을 받음 = 저장되는 도면(층) 이름 · Story 의 Tracing Drawing"""
        x0, y0, x1, y1 = rect
        self.region = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
        w, h = (self.region[2] - self.region[0]) / 1000, (self.region[3] - self.region[1]) / 1000
        self.region_name, self._region_named = label or "지정 영역", False
        bd = getattr(self, "_batch_dlg", None)
        if ask and bd is not None and bd.winfo_exists():          # 층별 일괄 분석 창이 열려 있으면 → 고른 층에 지정
            self.region_label = f"{label or '지정 영역'} ({w:,.1f} × {h:,.1f} m)"
            bd.assign_from_region(self.region, label or "지정 영역")
            return
        if ask:
            if self.mode == "preview":
                self.redraw()
            self.region_name, self._region_named = self._ask_region_name(self.region, label or "지정 영역"), True
            label = self.region_name
        self.region_label = f"{label or '지정 영역'} ({w:,.1f} × {h:,.1f} m)"
        self.sub = None
        if self.mode == "preview":
            self.redraw()
        msg = f"선택: {self.region_label} → ▶ 분석 시작 (구조도면 / 건축도면)"
        self.status.config(text=msg)
        if not quiet:
            self.log(msg)

    def _mem_key(self, kind=None):
        return "layer_memory_arch" if (kind or self.analysis_kind) == "arch" else "layer_memory"

    def start_analysis(self, kind):
        self._ensure_2d()
        if self.busy:
            return
        if self.dd is None:
            path = self.res.source_file if self.res else ""
            if path and os.path.exists(path):
                messagebox.showinfo("분석 시작", "원본 DXF를 다시 읽은 뒤 영역을 선택하고 ▶ 분석 시작을 누르세요.",
                                    parent=self.root)
                if self._confirm_discard():
                    self.load_path(path)
            else:
                messagebox.showinfo("분석 시작", "먼저 파일 › DXF 열기로 도면을 여세요.", parent=self.root)
            return
        if self.region is None:
            if len(self.plans) == 1:
                self.select_region(self.plans[0], "평면 1", quiet=True)
            elif messagebox.askyesno("분석 시작", "분석할 평면이 선택되지 않았습니다.\n도면 전체를 분석할까요?\n"
                                     "(아니오 → 평면을 클릭해서 선택한 뒤 다시 누르세요)", parent=self.root):
                self.select_region(self.dd.extents, "도면 전체", quiet=True)
            else:
                if self.mode != "preview":
                    self.back_to_preview()
                return
        if self.res is not None and self.dirty and self.undo_stack and not messagebox.askyesno(
                "분석 시작", "현재 분석의 편집 내용이 사라집니다. 계속할까요?", parent=self.root):
            return
        if getattr(self, "_region_named", False) and self.region_name and self.region_name != self.db_name:
            # 이름 붙인 새 영역 = 프로젝트의 새 도면(층) — 저장하면 앞 도면을 덮지 않고 새로 쌓임
            self.db_id, self.db_name = None, self.region_name
        self.analysis_kind = kind
        self._review_next = None
        self._save_cfg()
        self.rb.select(self.tabs[kind])
        self.sub = crop(self.dd, self.region)
        n = sum(len(l.segments) for l in self.sub.layers.values())
        ko = "건축도면" if kind == "arch" else "구조도면"
        self.log(f"[{ko} 분석] {self.region_label}: 선 {n:,}개 · 레이어 {len(self.sub.layers)}개")
        client = self._client()
        sub = self.sub
        part = self.ar_part.get()
        mem = self.cfg.get(self._mem_key(kind), {})
        style = self.style_key()
        if kind == "struct" and getattr(self, "_roles_ok", False) and all(k in self._roles for k in sub.layers):
            self.log("레이어 역할: 🗂 레이어 파악에서 확인한 매핑 사용 → ① 수직재 인식")
            self.stage_start({k: v[0] for k, v in self._roles.items()})
            return

        rctx = self._roles_ctx(kind)
        if kind == "struct" and self._roles:          # 이미 정리한 역할이 있으면 분석 없이 창만 (빠진 레이어는 규칙)
            missing = [k for k in sub.layers if k not in self._roles]
            if not missing:
                self.show_layers()
                return

        def work():
            self.log(f"{'Ollama(' + client.model + ')' if client else '규칙'}로 레이어 분류 중…")
            sums = sub.layer_summaries()
            if kind == "struct" and self._roles:
                r = self._classify_roles(sub, "struct", rctx)
                r.update({k: v for k, v in self._roles.items() if k in r})
                return r
            if kind == "struct" and style in ("pdf", "jpg"):
                from cad_analysis.recog import pdf_vector as PV
                roles = PV.raster_roles(sub) if any(n.startswith("사진_") for n in sub.layers) else PV.guess_roles(sub)
                for k in roles:
                    if k in mem and role_valid(mem[k]):
                        roles[k] = (mem[k], "저장됨")
                return roles
            if kind == "arch":
                roles = classify_arch_layers(sums, client, part, log=self.log)
            else:
                roles = classify_layers(sums, client, log=self.log)
            for k in roles:
                if k in mem and role_valid(mem[k]):
                    roles[k] = (mem[k], "저장됨")
            if kind == "arch":
                return roles
            roles2 = fallback_auto(sums, roles)
            if roles2 != roles:
                self.log("구조 레이어를 찾지 못해 선 레이어를 '형상 자동판별'로 지정했습니다.")
            return roles2

        def done(roles):
            self._roles = roles
            self.show_layers()
        self._run_bg(work, done, "레이어 분류 중…")

    def show_layers(self, dd=None, on_ok=None, ok_text=None):
        dd = dd or self.sub
        if not dd:
            messagebox.showinfo("레이어 매핑", "도면을 열고 영역을 선택하세요.", parent=self.root)
            return
        if ok_text is None:
            ok_text = "확인 후 ① 수직재 인식 ▶" if self.analysis_kind == "struct" else "확인 후 분석 ▶"
        LayerDialog(self.root, dd.layer_summaries(), self._roles, on_ok or self._layers_ok,
                    on_reclassify=self._reclassify if self._client() else None, ok_text=ok_text,
                    on_analyze=lambda dlg: self._layer_analyze(dd, dlg, self.analysis_kind),
                    hidden=self.hidden_layers, on_vis=lambda _h: self.redraw())

    def _roles_ctx(self, kind="struct"):
        """Tk 값은 메인 스레드에서 미리 읽어 둠 (백그라운드 스레드에서 Tk 변수를 읽으면 오류)."""
        return {"client": self._client(), "style": self.style_key(), "part": self.ar_part.get(),
                "mem": dict(self.cfg.get(self._mem_key(kind), {}))}

    def _classify_roles(self, dd, kind="struct", ctx=None):
        """레이어 역할 자동 정리 (백그라운드에서 호출, ctx 는 _roles_ctx()) → {layer: (role, 근거)}."""
        ctx = ctx or {}
        client, style, part, mem = ctx.get("client"), ctx.get("style", "dxf"), ctx.get("part", False), ctx.get("mem", {})
        sums = dd.layer_summaries()
        if kind == "struct" and style in ("pdf", "jpg"):
            from cad_analysis.recog import pdf_vector as PV
            roles = PV.raster_roles(dd) if any(n.startswith("사진_") for n in dd.layers) else PV.guess_roles(dd)
        elif kind == "arch":
            roles = classify_arch_layers(sums, client, part, log=self.log)
        else:
            roles = fallback_auto(sums, classify_layers(sums, client, log=self.log))
        for k in roles:
            if k in mem and role_valid(mem[k]):
                roles[k] = (mem[k], "저장됨")
        return roles

    def _layer_analyze(self, dd, dlg, kind="struct"):
        """레이어 창의 🔍 분석 → 역할 정리 후 창에 채움."""
        def done(roles):
            self._roles = roles
            if dlg.winfo_exists():
                dlg.set_roles(roles)
        ctx = self._roles_ctx(kind)
        self._run_bg(lambda: self._classify_roles(dd, kind, ctx), done, "레이어 역할 분석 중…")

    def _layer_dd(self):
        if self.dd is None:
            return None
        return self.sub if (self.sub is not None and self.mode in ("stage", "result")) else (
            crop(self.dd, self.region) if self.region else self.dd)

    def open_layers(self, analyze=False):
        """구조도면 분석 › 🗂 레이어 파악 — 캐드 레이어 목록(켜기/끄기). 저장된 역할이 있으면 분석 없이 바로 보여줌.
        🔍 레이어 분석(analyze=True) = 창을 열면서 역할 정리."""
        if self.busy:
            return
        dd = self._layer_dd()
        if dd is None:
            roles = getattr(self.res, "layer_roles", None) if self.res else None
            if roles:
                if not self._roles:
                    self._roles = {k: (v, "저장됨") for k, v in roles.items()}
                LayerDialog(self.root, [], self._roles, lambda r, e: self._layers_saved(r, e), ok_text="✔ 역할 저장",
                            hidden=self.hidden_layers, on_vis=lambda _h: self.redraw(), title="레이어 (저장된 역할)")
                return
            messagebox.showinfo("레이어", "먼저 구조도면 분석 › 도면에서 DXF / PDF / 사진을 여세요.", parent=self.root)
            return
        if self.analysis_kind not in ("struct", "arch"):
            self.analysis_kind = "struct"
        kind = "arch" if self._tab_key() == "arch" else "struct"
        LayerDialog(self.root, dd.layer_summaries(), self._roles if self._roles_ok or self._roles else {},
                    self._layers_saved, ok_text="✔ 역할 저장 (분석은 ▶ 분석 시작)",
                    on_analyze=lambda dlg: self._layer_analyze(dd, dlg, kind), hidden=self.hidden_layers,
                    on_vis=lambda _h: self.redraw(), analyze_now=analyze,
                    title="레이어 파악" if not analyze else "레이어 분석")

    def struct_layers(self):
        self.open_layers(analyze=True)

    def _layers_saved(self, roles, edited):
        self._roles = {k: (v, "저장됨" if k in edited else self._roles.get(k, (v, "규칙"))[1]) for k, v in roles.items()}
        self._roles_ok = True
        if edited:
            self.cfg.setdefault(self._mem_key("struct"), {}).update(edited)
            self._save_cfg()
        n = {}
        for r, _src in self._roles.values():
            n[r] = n.get(r, 0) + 1
        self.log("레이어 역할 저장: " + ", ".join(f"{role_ko(k)} {v}" for k, v in n.items() if k != "ignore")
                 + " → 다시 볼 때는 🗂 레이어 파악 (분석 없이 바로) · 영역을 확인하고 ▶ 분석 시작")

    def _reclassify(self):
        client, sub = self._client(), self.sub

        def work():
            return classify_layers(sub.layer_summaries(), client, log=self.log)

        def done(roles):
            self._roles = roles
            self.show_layers()
        self._run_bg(work, done, "Ollama 레이어 재분류 중…")

    def _layers_ok(self, roles, edited):
        self._roles = {k: (v, "저장됨" if k in edited else self._roles.get(k, (v, "규칙"))[1])
                       for k, v in roles.items()}
        if edited:
            self.cfg.setdefault(self._mem_key(), {}).update(edited)
            self._save_cfg()
        if self.analysis_kind == "struct":
            self._roles_ok = True
            self.stage_start(roles)
            return
        self._run_analysis(roles)

    def reanalyze(self):
        if not self.sub:
            messagebox.showinfo("다시 분석", "원본 DXF를 열고 영역을 선택해야 합니다.", parent=self.root)
            return
        if self.dirty and self.undo_stack and not messagebox.askyesno(
                "다시 분석", "편집 내용이 사라집니다. 계속할까요?", parent=self.root):
            return
        self._run_analysis({k: v[0] for k, v in self._roles.items()})

    def _run_analysis(self, roles, review=("layer", "member")):
        client, sub, infer, wg = self._client(), self.sub, self.infer.get(), self.wg_var.get()
        kind, aopts = self.analysis_kind, self._arch_opts()
        from_review = self._review_next is not None
        keep = (self.db_id, self.db_name) if from_review else (None, "")

        def work():
            if kind == "arch":
                return analyze_arch(sub, roles, client=client, opts=aopts, log=self.log)
            return analyze(sub, roles, client=client, infer_names=infer, wall_girder=wg, log=self.log)

        def done(res):
            res.region = self.region
            res.source_file = self.dd.path if self.dd else sub.path
            res.kind = kind
            self._set_result(res, keep_cs=True)
            self.db_id, self.db_name = keep
            self._set_dirty(True)
            stages, self._review_next = (self._review_next or review), None
            if (self.auto_review.get() or from_review) and stages:
                self.log("1차 분석 완료 → 2차 AI 검토를 시작합니다.")
                self.root.after(50, lambda: self.ai_review(stages=stages, auto=True))
        self._run_bg(work, done, ("건축도면" if kind == "arch" else "구조도면") + " 1차 분석 중…")

    def _set_result(self, res, keep_cs=False):
        self._ensure_2d()
        self._stage_close()
        if not getattr(res, "orig", None) and self.sub is not None and str(res.source_file or "").lower().endswith((".dxf", ".dwg")):
            try:                                   # 원본 DXF (영역 안 모든 선·글자) — 다시 열거나 휴대폰에서도 '원본'으로
                from cad_analysis.recog import orig_dwg
                res.orig = orig_dwg.capture(self.sub, getattr(self, "hidden_layers", ()))
            except Exception as ex:     # noqa: BLE001
                self.log(f"원본 도면 담기 실패: {ex}")
        self.res = res
        self.analysis_kind = getattr(res, "kind", "struct") or "struct"
        if not getattr(res, "schedule", None):
            res.schedule = []
            SC.merge_estimate(res.schedule, res)
        if hasattr(self, "sched_box") and self.sched_box.winfo_ismapped():
            self.sched_box.refresh()
        self.members = res.members
        self.sel = None
        self.mode = "result"
        self.undo_stack.clear(); self.redo_stack.clear()
        self._grid_intersections()
        self.osnap = OSnap(res.background + res.grid)
        for r in res.surveys:
            SV.migrate(r)
        self.sel_sv = None
        self._sv_edit = None
        if hasattr(self, "sv_tv"):
            self._sv_refresh_list()
            self._sv_fill_form()
        self._fill_tree()
        self.fit()
        self._show_info(None)

    def _grid_intersections(self):
        pts = []
        g = self.res.grid if self.res else []
        for i in range(len(g)):
            a = g[i]
            for j in range(i + 1, len(g)):
                b = g[j]
                d1x, d1y = a.x2 - a.x1, a.y2 - a.y1
                d2x, d2y = b.x2 - b.x1, b.y2 - b.y1
                den = d1x * d2y - d1y * d2x
                if abs(den) < 1e-9 * (a.length * b.length + 1):
                    continue
                t = ((b.x1 - a.x1) * d2y - (b.y1 - a.y1) * d2x) / den
                u = ((b.x1 - a.x1) * d1y - (b.y1 - a.y1) * d1x) / den
                if -0.02 <= t <= 1.02 and -0.02 <= u <= 1.02:
                    pts.append((a.x1 + d1x * t, a.y1 + d1y * t))
        self.grid_pts = pts

    # ======================================================================= 도면 없이 현장조사
    def new_field_sheet(self, path="", mode="blank", confirmed=False, struct=False):
        """빈 도면 / 사진 배경 / 종이 도면 사진 인식으로 조사 도면 만들기."""
        self._ns_struct = struct
        if self.busy or (not confirmed and not self._confirm_discard()):
            return
        if confirmed and not self._confirm_discard():
            return
        from cad_analysis.ui.dialogs import NewSheetDialog
        NewSheetDialog(self.root, self.project, self._ns_go, mode=mode, path=path)

    def _ns_go(self, o):
        if o["mode"] == "blank":
            res = SH.new_blank(o["w"], o["h"])
            self._ns_finish(res, o, f"빈 도면 {o['w']:g}×{o['h']:g} m")
            return
        if o.get("pdf"):
            self._ns_pdf(o)
            return
        from cad_analysis.recog import photo_plan as PP
        ok, why = PP.available()
        if not ok and (o["mode"] == "recognize" or o.get("warp")):
            if o["mode"] == "recognize":
                messagebox.showerror("도면 사진 인식", why + "\n\n터미널에서:  pip install -r requirements.txt\n"
                                     f"(지금 파이썬: {sys.executable})", parent=self.root)
                return
            o["warp"] = False
        corners = None
        if o.get("warp") and ok:
            try:
                img = PP.read_image(o["path"])
                corners = PP.detect_corners(img)
                o["k_mm"] = PP.paper_k(corners, o["paper"], o["scale"])    # 용지 기준 축척 (영역을 잘라도 유지)
                from PIL import Image
                import cv2
                pil = Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
            except Exception as e:      # noqa: BLE001
                messagebox.showerror("사진 열기", str(e), parent=self.root)
                return
            from cad_analysis.ui.dialogs import CornerDialog
            CornerDialog(self.root, pil, corners, lambda pts: self._ns_photo(o, pts))
            return
        self._ns_photo(o, None)

    def _ns_pdf(self, o):
        """PDF 도면 — 용지 크기를 PDF에서 읽으므로 축척(1/N)만으로 실제 치수가 정해짐."""
        from cad_analysis.recog import pdf_plan as PD
        from cad_analysis.recog import photo_plan as PP
        ok, why = PD.available()
        if not ok:
            messagebox.showerror("PDF 도면", why, parent=self.root)
            return
        src, page, scale = o["path"], o.get("page", 0), float(o["scale"])
        if o["mode"] == "recognize":
            ok2, why2 = PP.available()
            if not ok2:
                messagebox.showerror("PDF 부재 인식", why2 + "\n\n터미널에서:  pip install -r requirements.txt", parent=self.root)
                return
        if o["mode"] == "recognize" and o.get("warp"):
            # 영역 지정: 그림으로 바꿔 사진과 같은 순서로 (축척은 PDF 용지 기준으로 고정)
            def prep():
                pil, mm_px = PD.render(src, page, 5000)
                import os as _os
                _os.makedirs(SH.SHEET_DIR, exist_ok=True)
                png = _os.path.join(SH.SHEET_DIR, f"pdf_{SH.new_uid()}.png")
                pil.save(png)
                return pil, png, mm_px

            def ready(r):
                pil, png, mm_px = r
                o2 = dict(o, path=png, k_mm=mm_px * scale, pdf_src=src)
                W, H = pil.size
                from cad_analysis.ui.dialogs import CornerDialog
                CornerDialog(self.root, pil, [(0, 0), (W, 0), (W, H), (0, H)], lambda pts: self._ns_photo(o2, pts))
            self._run_bg(prep, ready, "PDF 그리는 중…")
            return

        def work():
            if o["mode"] == "recognize":
                flat, res, _k, _t = PD.recognize_pdf(src, page, scale, log=self.log)
                import cv2
                from PIL import Image
                pil = Image.fromarray(cv2.cvtColor(flat, cv2.COLOR_BGR2RGB))
                p, _iw, _ih = SH.store_image(None, img=pil)
                res.bg_image, res.bg_rect, res.sheet_uid = p, tuple(res.extents), SH.new_uid()
                res.source_file = src
                return res
            pil, mm_px = PD.render(src, page, SH.MAX_SIDE)
            res = SH.new_image(src, mm_per_px=mm_px * scale, img=pil)
            return res

        def done(res):
            self._ns_finish(res, o, f"PDF {page + 1}쪽 " + ("부재 인식" if o["mode"] == "recognize" else "배경")
                            + f" (1/{scale:g})")
        self._run_bg(work, done, "PDF 도면 인식 중…" if o["mode"] == "recognize" else "PDF 그리는 중…")

    def _ns_photo(self, o, corners):
        from cad_analysis.recog import photo_plan as PP
        path = o["path"]

        def work():
            if o["mode"] == "recognize":
                flat, res, k, _t = PP.recognize_photo(path, corners=corners, k_mm=o.get("k_mm"), paper=o["paper"],
                                                      scale=o["scale"], log=self.log)
                import cv2
                from PIL import Image
                pil = Image.fromarray(cv2.cvtColor(flat, cv2.COLOR_BGR2RGB))
                p, _iw, _ih = SH.store_image(None, img=pil)
                res.bg_image, res.bg_rect, res.sheet_uid = p, tuple(res.extents), SH.new_uid()   # 펴진 사진 전체 = 도면 범위
                res.source_file = o.get("pdf_src") or path
                return res
            if corners:
                import cv2
                from PIL import Image
                flat = PP.warp(PP.read_image(path), corners)
                pil = Image.fromarray(cv2.cvtColor(flat, cv2.COLOR_BGR2RGB))
                w = pil.size[0]
            else:
                from PIL import Image, ImageOps
                pil = ImageOps.exif_transpose(Image.open(path))
                w = pil.size[0]
            k = o.get("k_mm") or PP.mm_per_px(w, o["paper"], o["scale"], pil.size[0] >= pil.size[1])
            return SH.new_image(path, mm_per_px=k, img=pil)

        def done(res):
            what = "종이 도면 사진 인식" if o["mode"] == "recognize" else "사진 배경"
            self._ns_finish(res, o, what)
        self._run_bg(work, done, "도면 사진 처리 중…" if o["mode"] == "recognize" else "사진 준비 중…")

    def _ns_finish(self, res, o, what):
        self.dd, self.sub, self.plans = None, None, []
        self.region, self.region_label = None, ""
        self.cs = CoordSystem()
        self.analysis_kind = "struct"
        self._set_result(res)
        self.db_id, self.db_name, self.project = None, o["name"], o["project"]
        try:
            self.db_id = db.save(res, None, o["name"], None, project=o["project"])
            self._set_dirty(False)
        except Exception as e:      # noqa: BLE001
            self._set_dirty(True)
            self.log(f"DB 저장 실패: {e}")
        self._sv_refresh_pager()
        if getattr(self, "_ns_struct", False):
            self._ns_struct = False
            self.rb.select(self.tabs["struct"])
            self.toggle_member(True)
            self.log("빈 도면 — 🧱 Member 도구(기둥 추가 · 선부재 추가)로 부재를 그리세요.")
            return
        self.rb.select(self.tabs["struct" if o["mode"] == "recognize" else "survey"])
        self.log(f"새 조사 도면: [{o['project'] or '-'}] '{o['name']}' — {what}"
                 + ("  · 인식 결과는 후보입니다. 사진을 배경으로 구조도면 분석 › 🧱 Member 에서 고치세요." if o["mode"] == "recognize" else
                    "  · 현장조사 탭에서 검측위치를 찍으세요."))
        if o["mode"] != "blank":
            self.log("축척이 다르면 현장조사 › 📏 축척 맞추기로 아는 길이 두 점을 찍어 맞추세요.")

    def _after_rescale(self, f, ox, oy):
        """축척 맞추기 뒤 (BDOI 에서 씀)"""
        return None

    def calibrate_scale(self):
        if not self.res:
            messagebox.showinfo("축척 맞추기", "먼저 조사 도면을 여세요.", parent=self.root)
            return
        if getattr(self.res, "kind", "") not in ("photo", "blank"):
            if not messagebox.askyesno("축척 맞추기", "DXF에서 분석한 도면은 이미 실제 치수입니다.\n그래도 축척을 바꿀까요?",
                                       parent=self.root):
                return
        self._calib = []
        self.status.config(text="📏 축척 맞추기: 길이를 아는 두 점(예: 그리드 간격·기둥 중심)을 차례로 클릭하세요. (Esc 취소)")
        self.log("축척 맞추기: 두 점을 클릭하세요.")

    def _calib_click(self, x, y):
        self._calib.append((x, y))
        r = 6
        sx, sy = self.w2s(x, y)
        self.cv.create_oval(sx - r, sy - r, sx + r, sy + r, outline=TH.DRAW_SEL, width=3, tags="calib")
        if len(self._calib) < 2:
            return
        (ax, ay), (bx, by) = self._calib
        self._calib = None
        self.cv.create_line(*self.w2s(ax, ay), *self.w2s(bx, by), fill=TH.DRAW_SEL, width=3, tags="calib")
        cur = math.hypot(bx - ax, by - ay)
        if cur < 1e-6:
            self.redraw()
            return
        v = simpledialog.askfloat("축척 맞추기", f"두 점 사이 실제 길이 (m)\n(지금 도면상 {cur / 1000:.3f} m)",
                                  parent=self.root, minvalue=0.001)
        if not v:
            self.redraw()
            self.status.config(text="축척 맞추기 취소")
            return
        f = v * 1000 / cur
        SH.rescale(self.res, f, ax, ay)
        self._after_rescale(f, ax, ay)                   # (BDOI: 전차보고서 인식 위치도 같이)
        self.osnap = OSnap(self.res.background + self.res.grid)
        self._grid_intersections()
        self._set_dirty(True)
        self.s /= f
        self.ox, self.oy = ax - (ax - self.ox) * f, ay - (ay - self.oy) * f
        self.redraw()
        self.undo_stack.clear(); self.redo_stack.clear()
        self.log(f"축척 맞춤: ×{f:.4f} (두 점 = {v:g} m). 저장하려면 Ctrl+S · 되돌리려면 다시 축척 맞추기")
        self.status.config(text=f"축척을 맞췄습니다 (×{f:.3f}).")

    # ======================================================================= DB
    def _ctrl_s(self, event=None, as_new=False):
        """Ctrl+S — 입력 중인 현장조사 항목을 먼저 확정하고 DB에 저장."""
        if self.busy:
            return "break"
        if getattr(self, "_sv_edit", None) is not None:
            try:
                self._sv_save_edit()
            except Exception as e:      # noqa: BLE001
                self.log(f"현장조사 입력 저장 실패: {e}")
        if self.res is None:
            self.status.config(text="저장할 분석이 없습니다.")
            return "break"
        if self.save_db(as_new=as_new):
            self._flash_saved()
        return "break"

    def _flash_saved(self):
        try:
            self.hd_doc.config(text="✔ 저장했습니다  (Ctrl+S)", fg=TH.TOP_HI)
            self.root.after(1500, lambda: (self.hd_doc.config(fg=TH.TOP_SUB), self._set_dirty(False)))
        except (tk.TclError, AttributeError):
            pass

    def save_db(self, as_new=False):
        if not self.res:
            messagebox.showinfo("저장", "저장할 분석이 없습니다.", parent=self.root)
            return False
        aid = None if as_new else self.db_id
        project, name = self.project, self.db_name
        if aid is None:
            base = os.path.splitext(os.path.basename(self.res.source_file or "분석"))[0]
            out = {}
            dlg = SaveDialog(self.root, project, self.db_name or base,
                             lambda p, n: out.update(p=p, n=n))
            self.root.wait_window(dlg)
            if not out:
                return False
            project, name = out["p"], out["n"]
            try:
                same = [i for i, n in db.project_sheets(project) if n == name]
            except Exception:       # noqa: BLE001
                same = []
            if same and messagebox.askyesno("저장", f"프로젝트 [{project or '-'}] 에 '{name}' 도면이 이미 있습니다.\n"
                                            "덮어쓸까요? (아니오 = 같은 이름으로 하나 더)", parent=self.root):
                aid = same[0]
        cs = None if self.cs.is_identity() else self.cs
        try:
            self.db_id = db.save(self.res, cs, name, aid, project=project)
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("DB 저장", str(e), parent=self.root)
            return False
        self.project, self.db_name = project, name
        self._set_dirty(False)
        self._sv_refresh_pager()
        self.log(f"DB 저장: [{project or '-'}] '{name}' (id {self.db_id}) → {db.DB_PATH}")
        return True

    def open_db(self):
        if self.busy or not self._confirm_discard():
            return
        DbDialog(self.root, self._open_db_id)

    def _open_db_id(self, aid):
        self._ensure_2d()
        try:
            name, res, cs = db.load(aid)
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("불러오기", str(e), parent=self.root)
            return
        self.dd, self.sub, self.region = None, None, res.region
        self.cs = cs
        self._set_result(res)
        self.db_id, self.db_name = aid, name
        mt = db.meta(aid)
        self.project = (mt[1] or "") if mt else ""
        self._set_dirty(False)
        self._sv_refresh_pager()
        self.log(f"DB 불러오기: [{self.project or '-'}] '{name}' — 부재 {len(res.members)}개, "
                 f"절점 {len(res.nodes)}개, 검측위치 {len(res.surveys)}개")

    # ======================================================================= view
    def w2s(self, x, y):
        return (x - self.ox) * self.s, (self.oy - y) * self.s

    def s2w(self, sx, sy):
        return sx / self.s + self.ox, self.oy - sy / self.s

    def fit(self):
        if self.mode == "preview" and self.dd:
            if self.plans:
                xs = [p[0] for p in self.plans] + [p[2] for p in self.plans]
                ys = [p[1] for p in self.plans] + [p[3] for p in self.plans]
                ext = (min(xs), min(ys), max(xs), max(ys))
            else:
                ext = robust_extents(self.dd)
        elif self.mode == "stage" and self.st:
            ext = self.st["base"].extents
        elif self.res:
            ext = self.res.extents
        else:
            return
        x0, y0, x1, y1 = ext
        w = max(self.cv.winfo_width(), 200)
        h = max(self.cv.winfo_height(), 200)
        self.s = 0.92 * min(w / max(x1 - x0, 1), h / max(y1 - y0, 1))
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        self.ox = cx - w / 2 / self.s
        self.oy = cy + h / 2 / self.s
        self.redraw()

    def _view_box(self):
        W, H = self.cv.winfo_width(), self.cv.winfo_height()
        x0, y1 = self.s2w(0, 0)
        x1, y0 = self.s2w(W, H)
        return x0, y0, x1, y1

    def redraw_soon(self):
        """곧(쉬는 틈에) 한 번만 다시 그림 — 마우스 이동 같은 잦은 호출을 모아서"""
        if not getattr(self, "_rd_pending", False):
            self._rd_pending = True
            self.root.after_idle(self._redraw_now)

    def _redraw_now(self):
        self._rd_pending = False
        self.redraw()

    def redraw(self):
        self.cv.delete("all")
        if self.mode is None:
            self._draw_welcome()
            return
        if self.cv.cget("bg") != BG:
            self.cv.configure(bg=BG)
        if self.mode == "preview":
            self._draw_preview()
        elif self.mode == "stage" and self.st:
            self._stage_draw()
        elif self.mode == "result" and self.res:
            self._draw_result()
        if getattr(self, "_axpick", None):
            try:
                self._axpick.draw()
            except Exception:       # noqa: BLE001
                pass

    def _draw_preview(self):
        cv = self.cv
        x0, y0, x1, y1 = self._view_box()
        minlen = 1.0 / self.s
        if self._pre_bg:
            import types as _ty
            self._bgimg.draw(cv, _ty.SimpleNamespace(bg_image=self._pre_bg[0], bg_rect=self._pre_bg[1]), self.w2s,
                             (x0, y0, x1, y1), cv.winfo_width(), cv.winfo_height())
        if self.show_bg.get():
            self._draw_cad_layers(self.dd, "#9aa1a9", minlen=minlen)
        for i, p in enumerate(self.plans, 1):
            a = self.w2s(p[0], p[3])
            b = self.w2s(p[2], p[1])
            if self.region and all(abs(u - v) < 1e-6 for u, v in zip(p, self.region)):
                continue
            cv.create_rectangle(*a, *b, outline="#2563eb", dash=(6, 4), width=2, tags=("plan", f"plan{i}"))
            bw = abs(b[0] - a[0])                       # 작은 박스(합본 DXF 의 시트 여러 장)는 글자도 작게
            if bw >= 24:
                cv.create_text(a[0] + 4, a[1] + 4, anchor="nw", text=f"평면 {i}" if bw >= 70 else str(i), fill="#2563eb",
                               font=(TH.FAM, int(max(7, min(12, bw / 9))), "bold"))
        W = self.cv.winfo_width()
        if self.region:
            a = self.w2s(self.region[0], self.region[3])
            b = self.w2s(self.region[2], self.region[1])
            cv.create_rectangle(*a, *b, outline="", fill="#f59e0b", stipple="gray12")
            cv.create_rectangle(*a, *b, outline="#f59e0b", width=4)
            tx, ty = max(a[0], 8), max(a[1], 34)
            cv.create_text(tx + 8, ty + 8, anchor="nw", text="✔ 선택됨: " + self.region_label, fill="#b45309",
                           font=(TH.FAM, 12, "bold"))
            hint = "선택한 영역을 확인하고 리본의 ▶ 분석 시작을 누르세요 · 다른 평면 클릭 = 선택 변경 · 드래그 = 영역 직접 지정"
        else:
            hint = "① 분석할 평면(파란 박스)을 클릭  ② 또는 드래그로 영역 지정  ③ 빈 곳 더블클릭 = 도면 전체 선택"
        self._draw_plan_assign()
        bd = getattr(self, "_batch_dlg", None)
        if bd is not None and bd.winfo_exists():
            hint = "층별 일괄 분석: 창에서 층을 고른 뒤 평면(파란 박스)을 클릭하면 그 층의 도면으로 지정됩니다"
        cv.create_rectangle(0, 0, W, 28, fill=TH.NOTE_BG, outline="")
        cv.create_text(10, 14, anchor="w", fill="#111", font=(TH.FAM, 10, "bold"), text=hint)

    def _draw_cad_layers(self, dd, color, minlen=None):
        """캐드 원도면 (레이어 창에서 끈 레이어는 빼고)."""
        if dd is None:
            return
        cv = self.cv
        x0, y0, x1, y1 = self._view_box()
        minlen = (1.2 / self.s) if minlen is None else minlen
        hid = self.hidden_layers
        tcol = "#9ca3af" if color in ("#d4d4d4", "#dcdcdc") else "#6b7280"
        for name, ld in dd.layers.items():
            if name in hid:
                continue
            for g in ld.segments:
                if max(g.x1, g.x2) < x0 or min(g.x1, g.x2) > x1 or max(g.y1, g.y2) < y0 or min(g.y1, g.y2) > y1:
                    continue
                if abs(g.x2 - g.x1) + abs(g.y2 - g.y1) < minlen:
                    continue
                cv.create_line(*self.w2s(g.x1, g.y1), *self.w2s(g.x2, g.y2), fill=color)
            for a in ld.arcs:                          # 곡선(호)
                r = a.r if hasattr(a, "r") else a[2]
                cx, cy = (a.cx, a.cy) if hasattr(a, "cx") else (a[0], a[1])
                if cx + r < x0 or cx - r > x1 or cy + r < y0 or cy - r > y1 or r * self.s < 0.8:
                    continue
                a0, a1 = (a.a0, a.a1) if hasattr(a, "a0") else (a[3], a[4])
                (sx0, sy0), (sx1, sy1) = self.w2s(cx - r, cy + r), self.w2s(cx + r, cy - r)
                cv.create_arc(sx0, sy0, sx1, sy1, start=math.degrees(a0), extent=math.degrees(a1 - a0),
                              style="arc", outline=color)
            for cx, cy, r in ld.circles:               # 원
                if cx + r < x0 or cx - r > x1 or cy + r < y0 or cy - r > y1 or r * self.s < 0.8:
                    continue
                (sx0, sy0), (sx1, sy1) = self.w2s(cx - r, cy + r), self.w2s(cx + r, cy - r)
                cv.create_oval(sx0, sy0, sx1, sy1, outline=color)
            if self.s * 250 >= 4:                      # 글씨 (화면에서 읽힐 만큼 커졌을 때)
                for t in ld.texts:
                    if not (x0 <= t.x <= x1 and y0 <= t.y <= y1):
                        continue
                    px = t.height * self.s
                    if px < 4:
                        continue
                    sx, sy = self.w2s(t.x, t.y)
                    rot = t.rot if t.rot <= 90 or t.rot >= 270 else t.rot - 180
                    try:
                        cv.create_text(sx, sy, text=t.text, fill=tcol, font=(TH.FAM, max(5, min(int(px * 0.75), 40))),
                                       angle=rot)
                    except tk.TclError:
                        cv.create_text(sx, sy, text=t.text, fill=tcol, font=(TH.FAM, max(5, min(int(px * 0.75), 40))))

    def _draw_axes(self, axes):
        """중심선 축 + 양 끝 버블(축 이름)."""
        cv = self.cv
        hl = getattr(self, "_hl_axis", None)
        r = 11
        for a in axes:
            (x1, y1), (x2, y2) = self.w2s(*a["p1"]), self.w2s(*a["p2"])
            on = hl is a
            cv.create_line(x1, y1, x2, y2, fill="#e11d48" if on else "#f9a8b8", width=2 if on else 1, dash=(10, 3, 2, 3))
            L = math.hypot(x2 - x1, y2 - y1) or 1
            ux, uy = (x2 - x1) / L, (y2 - y1) / L
            for (px, py, sg) in ((x1, y1, -1), (x2, y2, 1)):
                bx, by = px + ux * r * sg, py + uy * r * sg
                cv.create_oval(bx - r, by - r, bx + r, by + r, outline="#e11d48", fill="white", width=1.5 if on else 1)
                cv.create_text(bx, by, text=a["name"], fill="#be123c", font=(TH.FAM, 8, "bold"))
        try:                                       # 나란한 이웃 축 간격 (mm)
            from cad_analysis.ui import axes_ui
            axes_ui.draw_spacing(self, axes, r)
        except Exception:       # noqa: BLE001
            pass

    def toggle_original(self, on=None):
        """원본 도면(DXF 선 · PDF/사진 배경) 켜기/끄기 — 분석 부재·검측·스케치는 그대로"""
        on = self.show_orig.get() if on is None else on
        self.show_orig.set(on)
        self.show_bg.set(on)
        self.show_photo.set(on)
        self.status.config(text="원본 도면 " + ("켬" if on else "끔 (분석 부재·검측·스케치만)"))
        self.redraw()

    def toggle_cad(self):
        self.show_bg.set(not self.show_bg.get())
        self.status.config(text="캐드 도면 " + ("켬" if self.show_bg.get() else "끔"))
        self.redraw()

    def _start_bar(self):
        if getattr(self, "_sbar", None) is None:
            f = tk.Frame(self.cv, bg="#ffffff", highlightthickness=1, highlightbackground="#f59e0b")
            ttk.Button(f, text="▶ 구조도면 단계 분석", style="Accent.TButton",
                       command=lambda: self.start_analysis("struct")).pack(side="left", padx=3, pady=3)
            ttk.Button(f, text="▶ 건축도면 분석 시작", style="Accent.TButton",
                       command=lambda: self.start_analysis("arch")).pack(side="left", padx=3, pady=3)
            self._sbar = f
        return self._sbar

    def _node_degree(self):
        deg = {}
        for m in self.members:
            for nid in (m.node, m.n1, m.n2):
                if nid is not None:
                    deg[nid] = deg.get(nid, 0) + 1
            for i in m.inner:
                deg[i[0]] = deg.get(i[0], 0) + 1
        return deg

    def _draw_result(self):
        cv = self.cv
        x0, y0, x1, y1 = self._view_box()
        if getattr(self.res, "bg_image", "") and self.show_photo.get():
            self._bgimg.draw(cv, self.res, self.w2s, (x0, y0, x1, y1), cv.winfo_width(), cv.winfo_height())

        def vis(xa, ya, xb, yb):
            return not (max(xa, xb) < x0 or min(xa, xb) > x1 or max(ya, yb) < y0 or min(ya, yb) > y1)

        if self.show_grid.get() and not getattr(self.res, "axes", None):
            for g in self.res.grid:
                if vis(g.x1, g.y1, g.x2, g.y2):
                    cv.create_line(*self.w2s(g.x1, g.y1), *self.w2s(g.x2, g.y2), fill="#a5d8e6", dash=(6, 3))
        if self.show_bg.get():
            if self.sub is not None and self.res.source_file in (getattr(self.sub, "path", None),
                                                                 getattr(self.dd, "path", None)):
                self._draw_cad_layers(self.sub, "#dcdcdc")      # 방금 분석한 도면 = 캐드 레이어 전부
            elif getattr(self.res, "orig", None):               # DB 에서 연 도면 = 담아 둔 원본 DXF
                from cad_analysis.recog import orig_dwg
                orig_dwg.draw(self, self.res.orig, "#dcdcdc")
            else:
                for g in self.res.background:
                    if vis(g.x1, g.y1, g.x2, g.y2):
                        cv.create_line(*self.w2s(g.x1, g.y1), *self.w2s(g.x2, g.y2), fill="#dcdcdc")
        if self.show_grid.get() and getattr(self.res, "axes", None):
            self._draw_axes(self.res.axes)
        name_ok = self.show_names.get() and self.s * 300 > 5
        if self.show_slab.get() and getattr(self.res, "slabs", None):
            for sl in self.res.slabs:
                xs = [q[0] for q in sl["polygon"]]; ys = [q[1] for q in sl["polygon"]]
                if not vis(min(xs), min(ys), max(xs), max(ys)):
                    continue
                pts = [c for q in sl["polygon"] for c in self.w2s(*q)]
                cv.create_polygon(*pts, fill="#fef3c7", outline="#f5c26b", tags=(f"sl{sl['id']}",))
                if name_ok:
                    cx, cy = self.w2s(*sl["center"])
                    cv.create_text(cx, cy, text=sl.get("name") or "S?", fill="#b45309", font=(TH.FAM, 8),
                                   tags=(f"sl{sl['id']}",))
        for kind in ("wall", "masonry", "girder", "beam", "column"):
            if not self.show[kind].get():
                continue
            col = COLORS[kind]
            for m in self.members:
                if m.kind != kind:
                    continue
                tag = f"m{m.id}"
                dash = () if m.name_source in (SRC_LABEL, SRC_USER) else (5, 3)
                if kind == "column":
                    cx, cy = m.center
                    if not vis(cx, cy, cx, cy):
                        continue
                    if self.show_outline.get() and m.polygon and self.s * m.b > 4:
                        pts = [c for p in m.polygon for c in self.w2s(*p)]
                        cv.create_polygon(*pts, outline="#f4a3a3", fill="", tags=(tag,))
                    sx, sy = self.w2s(cx, cy)
                    r = 4
                    if m.auto:
                        cv.create_polygon(sx, sy - 6, sx + 6, sy, sx, sy + 6, sx - 6, sy, outline=col,
                                          fill=BG if dash else col, width=2, tags=(tag,))
                    else:
                        cv.create_oval(sx - r, sy - r, sx + r, sy + r, fill=col if not dash else BG,
                                       outline=col, width=2, tags=(tag,))
                    if name_ok and (m.name or m.layer != "사진"):        # 사진 인식의 이름 없는 부재는 글자 생략
                        cv.create_text(sx + 7, sy - 6, text=m.display_name(), anchor="sw",
                                       fill=col, font=(TH.FAM, 8), tags=(tag,))
                    continue
                pts = m.polyline()
                xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
                if not vis(min(xs), min(ys), max(xs), max(ys)):
                    continue
                flat = [c for p in pts for c in self.w2s(*p)]
                cv.create_line(*flat, fill=col, width=3 if kind in ("wall", "masonry") else 2, dash=dash, tags=(tag,))
                if name_ok and m.length_cc * self.s > 40 and (m.name or m.layer != "사진"):
                    if m.curved:
                        mx, my = self.w2s(*pts[len(pts) // 2]); ang = 0
                    else:
                        mx, my = self.w2s((pts[0][0] + pts[-1][0]) / 2, (pts[0][1] + pts[-1][1]) / 2)
                        ang = m.angle if m.angle <= 90 else m.angle - 180
                    txt = m.display_name() if kind not in ("wall", "masonry") else (
                        m.name or f"{'W' if kind == 'wall' else 'MW'}{m.width:.0f}")
                    if m.auto:
                        txt = "◆" + txt
                    try:
                        cv.create_text(mx, my - 7, text=txt, angle=ang, fill=col, font=(TH.FAM, 8),
                                       tags=(tag,))
                    except tk.TclError:
                        cv.create_text(mx, my - 7, text=txt, fill=col, font=(TH.FAM, 8), tags=(tag,))
        # nodes
        if self.show_nodes.get() or self._edit_tab():
            deg = self._node_degree()
            hosts = {i[0] for m in self.members for i in m.inner}
            for n in self.res.nodes.values():
                if not vis(n.x, n.y, n.x, n.y):
                    continue
                sx, sy = self.w2s(n.x, n.y)
                d = deg.get(n.id, 0)
                if n.id in hosts:
                    cv.create_polygon(sx, sy - 4, sx + 4, sy, sx, sy + 4, sx - 4, sy, fill="#7c3aed",
                                      outline="", tags=("node",))
                elif d >= 2:
                    cv.create_rectangle(sx - 3, sy - 3, sx + 3, sy + 3, fill="#7c3aed", outline="", tags=("node",))
                else:
                    cv.create_rectangle(sx - 3, sy - 3, sx + 3, sy + 3, outline="#f97316", width=1.5,
                                        tags=("node",))
        # 현장 스케치 (휴대폰에서 그린 보·기둥·벽·자유선·글자)
        if self.show_sketch.get() and getattr(self.res, "sketches", None):
            self._draw_sketches()
        # survey points / sections
        if self.show_survey.get() and self.res.surveys:
            byid = self.res.by_id()
            for rec in self.res.surveys:
                if rec.get("purpose") not in self.sv_hidden:
                    self._draw_survey(rec, byid)
        # origin marker
        if not self.cs.is_identity():
            sx, sy = self.w2s(self.cs.x0, self.cs.y0)
            r = math.radians(self.cs.rot)
            cv.create_line(sx, sy, sx + 40 * math.cos(r), sy - 40 * math.sin(r), fill="#e11d48", width=2,
                           arrow="last")
            cv.create_line(sx, sy, sx - 40 * math.sin(r), sy - 40 * math.cos(r), fill="#16a34a", width=2,
                           arrow="last")
            cv.create_text(sx + 46 * math.cos(r), sy - 46 * math.sin(r), text="X", fill="#e11d48")
            cv.create_text(sx - 46 * math.sin(r), sy - 46 * math.cos(r), text="Y", fill="#16a34a")
        self._draw_check_marks()
        self._draw_ref_point()
        self._draw_selection()
        self._draw_snap()

    def _draw_sketches(self):
        """휴대폰 현장 스케치 표시 (절점 연동 없음, 도면 좌표 그대로)."""
        cv = self.cv
        for sk in self.res.sketches:
            if sk.get("deleted"):
                continue
            p = sk.get("pts") or []
            col = sk.get("color") or "#e11d48"
            kind = sk.get("kind")
            tag = ("sketch",)
            try:
                if kind in ("beam", "wall") and len(p) >= 4:
                    a, b = self.w2s(p[0], p[1]), self.w2s(p[2], p[3])
                    thick = float(sk.get("t") or 200) if kind == "wall" else float(sk.get("w") or 400)
                    L = math.hypot(p[2] - p[0], p[3] - p[1]) or 1
                    nx, ny = -(p[3] - p[1]) / L * thick / 2, (p[2] - p[0]) / L * thick / 2
                    band = [self.w2s(p[0] + nx, p[1] + ny), self.w2s(p[2] + nx, p[3] + ny),
                            self.w2s(p[2] - nx, p[3] - ny), self.w2s(p[0] - nx, p[1] - ny)]
                    wpx = thick * self.s
                    if kind == "wall" and wpx >= 5:
                        cv.create_polygon(*[c for q in band for c in q], fill=col, stipple="gray50", outline=col, tags=tag)
                    elif kind == "beam" and sk.get("dbl") and wpx >= 3:          # 복선 보
                        cv.create_line(*band[0], *band[1], fill=col, width=2, tags=tag)
                        cv.create_line(*band[3], *band[2], fill=col, width=2, tags=tag)
                        cv.create_line(*a, *b, fill=col, width=1, dash=(6, 3), tags=tag)
                    else:
                        cv.create_line(*a, *b, fill=col, width=9 if kind == "wall" else 4, capstyle="round",
                                       stipple="gray75" if kind == "wall" else "", tags=tag)
                        if kind == "beam":
                            for q in (a, b):
                                cv.create_oval(q[0] - 3, q[1] - 3, q[0] + 3, q[1] + 3, fill=col, outline="", tags=tag)
                    if sk.get("name") and math.hypot(b[0] - a[0], b[1] - a[1]) > 30:
                        cv.create_text((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 - max(9, wpx / 2 + 7), text=sk["name"],
                                       fill=col, font=(TH.FAM, 9, "bold"), tags=tag)
                elif kind == "column" and len(p) >= 4:
                    a, b = self.w2s(p[0], p[1]), self.w2s(p[2], p[3])
                    cv.create_rectangle(*a, *b, outline=col, width=2, fill=col, stipple="gray25", tags=tag)
                    cv.create_line(*a, *b, fill=col, tags=tag)
                    cv.create_line(a[0], b[1], b[0], a[1], fill=col, tags=tag)
                    w, h = sk.get("b") or abs(p[2] - p[0]), sk.get("h") or abs(p[3] - p[1])
                    if abs(b[0] - a[0]) > 22:
                        cv.create_text((a[0] + b[0]) / 2, min(a[1], b[1]) - 3, anchor="s",
                                       text=(f"{sk['name']} " if sk.get("name") else "") + f"{w:.0f}×{h:.0f}",
                                       fill=col, font=(TH.FAM, 8, "bold"), tags=tag)
                elif kind == "dim" and len(p) >= 4:             # 치수 (값은 그릴 때 저장한 mm)
                    a, b = self.w2s(p[0], p[1]), self.w2s(p[2], p[3])
                    L = math.hypot(b[0] - a[0], b[1] - a[1]) or 1
                    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
                    cv.create_line(*a, *b, fill=col, width=1.5, tags=tag)
                    for q in (a, b):
                        cv.create_line(q[0] - (ux + uy) * 5, q[1] - (uy - ux) * 5, q[0] + (ux + uy) * 5, q[1] + (uy - ux) * 5,
                                       fill=col, width=2, tags=tag)
                        cv.create_line(q[0] + uy * 8, q[1] - ux * 8, q[0] - uy * 8, q[1] + ux * 8, fill=col, tags=tag)
                    ang = -math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
                    if ang > 90 or ang < -90:
                        ang += 180
                    val = sk.get("val") or math.hypot(p[2] - p[0], p[3] - p[1])
                    cv.create_text((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 - 9,
                                   text=f"{float(val):,.0f}", angle=ang, fill=col, font=(TH.FAM, 9, "bold"), tags=tag)
                elif kind == "free" and len(p) >= 6 and sk.get("fill"):     # 휴대폰 사각형·다각형·자유형: 채움 (솔리드 / 해치)
                    spts = [c for i in range(0, len(p) - 1, 2) for c in self.w2s(p[i], p[i + 1])]
                    if sk.get("hatch") == "none":                       # (v2.76) 채움 없음 = 테두리만
                        cv.create_polygon(*spts, fill="", outline=col, width=2, tags=tag)
                    elif sk.get("hatch"):
                        cv.create_polygon(*spts, fill="", outline=col, width=2, tags=tag)
                        for seg in hatch_segments(spts, sk["hatch"]):
                            cv.create_line(*seg, fill=col, width=1, tags=tag)
                    else:
                        cv.create_polygon(*spts, fill=col, stipple="gray25", outline=col, width=2, tags=tag)
                elif kind == "free" and len(p) >= 4:
                    cv.create_line(*[c for i in range(0, len(p) - 1, 2) for c in self.w2s(p[i], p[i + 1])],
                                   fill=col, width=2.5, capstyle="round", joinstyle="round", smooth=True, tags=tag)
                elif kind == "axis" and len(p) >= 4:          # X·Y 축(그리드) + 양 끝 버블
                    a, b = self.w2s(p[0], p[1]), self.w2s(p[2], p[3])
                    cv.create_line(*a, *b, fill=col, width=1.5, dash=(12, 4, 2, 4), tags=tag)
                    L = math.hypot(b[0] - a[0], b[1] - a[1]) or 1
                    ux, uy, R = (b[0] - a[0]) / L, (b[1] - a[1]) / L, 12
                    for q, sg in ((a, -1), (b, 1)):
                        cx, cy = q[0] + ux * R * sg, q[1] + uy * R * sg
                        cv.create_oval(cx - R, cy - R, cx + R, cy + R, outline=col, fill="white", width=2, tags=tag)
                        cv.create_text(cx, cy, text=sk.get("text", ""), fill=col, font=(TH.FAM, 9, "bold"), tags=tag)
                elif kind == "text" and len(p) >= 2:
                    x, y = self.w2s(p[0], p[1])
                    fpx = -int(max(9, min(300, float(sk.get("h") or 0) * self.s))) if sk.get("h") else 10      # (v2.76) 손글씨 글자 = 높이(mm)
                    cv.create_text(x, y, text=sk.get("text", ""), fill=col, font=(TH.FAM, fpx, "bold"), tags=tag)
                if sk.get("inspector") and kind not in ("axis", "dim") and len(p) >= 2:        # 작성자 서명
                    ex, ey = self.w2s(p[-2], p[-1]) if kind != "column" else self.w2s((p[0] + p[2]) / 2, min(p[1], p[3]))
                    sx0, sy0 = self.w2s(p[0], p[1])
                    if kind in ("column", "text") or math.hypot(ex - sx0, ey - sy0) > 40:
                        cv.create_text(ex, ey + 11, text="✍ " + sk["inspector"], fill="#64748b", font=(TH.FAM, 7, "italic"), tags=tag)
            except tk.TclError:
                pass

    def _draw_survey(self, rec, byid, hl=False):
        cv = self.cv
        col = self.P.get(rec.get("purpose"), {}).get("color", "#d62828")
        if not SV.is_placed(rec):
            return
        g = SV.geometry(rec, byid)
        tag = ("survey", f"sv{rec['id']}") + (("sel",) if hl else ())
        if g[0] == "area":
            x0, y0, x1, y1 = g[1]
            a, b = self.w2s(x0, y1), self.w2s(x1, y0)
            pl = SV.poly_pts(rec)
            if pl:                                  # 다각형 영역
                flat = [c for q in pl for c in self.w2s(*q)]
                cv.create_polygon(*flat, fill=col, stipple="gray25" if hl else "gray12", outline="", tags=tag)
                cv.create_polygon(*flat, fill="", outline=col, width=3 if hl else 2, dash=(10, 5), tags=tag)
            else:
                cv.create_rectangle(*a, *b, fill=col, stipple="gray25" if hl else "gray12", outline="", tags=tag)
                cv.create_rectangle(*a, *b, outline=col, width=3 if hl else 2, dash=(10, 5), tags=tag)
            fl = rec.get("fields") or {}
            w, h = b[0] - a[0], b[1] - a[1]
            if w > 80 and h > 24:
                lines = [x for x in (rec.get("name") or "", fl.get("use"),
                                     " ".join(x for x in (fl.get("fin"), f"{fl['fin_t']}mm" if fl.get("fin_t") else "") if x),
                                     fl.get("ceil"), SV.load_text(fl)) if x]
                lines = lines[:max(1, int(h // 16))]
                cy = (a[1] + b[1]) / 2 - (len(lines) - 1) * 8
                for i, t in enumerate(lines):
                    cv.create_text((a[0] + b[0]) / 2, cy + i * 16, text=t, fill=col, width=w - 8,
                                   font=(TH.FAM, 9, "bold"), tags=tag)
            px, py = self.w2s(*SV.anchor(rec, byid))
        elif g[0] == "span":
            a, b = self.w2s(*g[1]), self.w2s(*g[2])
            cv.create_line(*a, *b, fill=col, width=7 if not hl else 11, capstyle="butt", tags=tag)
            for q in (a, b):
                cv.create_line(q[0] - 1, q[1] - 1, q[0] + 1, q[1] + 1, fill=col, width=12, capstyle="round", tags=tag)
            px, py = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        else:
            px, py = self.w2s(*g[1])
            if rec.get("mark") != "arrow":
                cv.create_oval(px - 3, py - 3, px + 3, py + 3, fill=col, outline=col, tags=tag)
        bx, by = self.w2s(*SV.bubble(rec, byid))
        r = 11 if not hl else 13
        # leader from the bubble edge to the point (휴대폰에서 '화살표'를 고르면 끝이 화살표)
        d = 0 if (g[0] == "area" and rec.get("mark") == "top") else math.hypot(px - bx, py - by)   # 하중조사(어플 v2.73): 번호는 영역 위, 지시선 없음
        if d > r:
            arr = {"arrow": "last", "arrowshape": (11, 13, 5)} if rec.get("mark") == "arrow" else {}
            cv.create_line(bx + (px - bx) * r / d, by + (py - by) * r / d, px, py, fill=col, width=2, tags=tag, **arr)
        eql = SV.eq_labels(rec) if (self.P.get(rec.get("purpose")) or {}).get("equip") else []
        if eql:                                        # 장비조사(어플 v2.75): 빨간 글자 상자 PH-10 / CO-10 / RC-01
            hw2 = max(len(t) for t in eql) * 3.8 + 6
            hh2 = len(eql) * 7 + 4
            cv.create_rectangle(bx - hw2, by - hh2, bx + hw2, by + hh2, fill="white", outline=col, width=2 if not hl else 3, tags=tag)
            if hl:
                cv.create_rectangle(bx - hw2 - 4, by - hh2 - 4, bx + hw2 + 4, by + hh2 + 4, outline=SEL, width=3, tags=tag)
            for i, t in enumerate(eql):
                cv.create_text(bx, by - hh2 + 4 + 7 + i * 14, text=t, fill=col, font=(TH.FAM, 9, "bold"), tags=tag)
            return
        txt = str(rec.get("label") or rec.get("no", ""))
        hw = max(r, len(txt) * 4 + 6)                  # 균열 번호(CR1 …)는 알약 모양
        if hw > r:
            wd = 3 if not hl else 4
            cv.create_rectangle(bx - hw + r, by - r, bx + hw - r, by + r, fill="white", outline="", tags=tag)
            for cx0 in (bx - hw, bx + hw - 2 * r):
                cv.create_oval(cx0, by - r, cx0 + 2 * r, by + r, fill="white", outline="", tags=tag)
            cv.create_arc(bx - hw, by - r, bx - hw + 2 * r, by + r, start=90, extent=180, outline=col, width=wd, style="arc", tags=tag)
            cv.create_arc(bx + hw - 2 * r, by - r, bx + hw, by + r, start=-90, extent=180, outline=col, width=wd, style="arc", tags=tag)
            for yy in (by - r, by + r):
                cv.create_line(bx - hw + r, yy, bx + hw - r, yy, fill=col, width=wd, tags=tag)
        else:
            cv.create_oval(bx - r, by - r, bx + r, by + r, fill="white", outline=col, width=3 if not hl else 4, tags=tag)
        if hl:
            cv.create_oval(bx - hw - 4, by - r - 4, bx + hw + 4, by + r + 4, outline=SEL, width=3, tags=tag)
        cv.create_text(bx, by, text=txt, fill=col, font=(TH.FAM, 9, "bold"), tags=tag)

    def _draw_selection(self):
        self.cv.delete("sel")
        self._draw_msel_grips()
        if self.sel_sv is not None and self.res and self.mode == "result":
            rec = next((r for r in self.res.surveys if r["id"] == self.sel_sv), None)
            if rec:
                self._draw_survey(rec, self.res.by_id(), hl=True)
        m = self.sel
        if not m or self.mode != "result":
            self.cv.tag_raise("survey")
            return
        if m.kind == "column":
            sx, sy = self.w2s(*m.center)
            self.cv.create_oval(sx - 9, sy - 9, sx + 9, sy + 9, outline=SEL, width=3, tags="sel")
            if m.polygon:
                pts = [c for p in m.polygon for c in self.w2s(*p)]
                self.cv.create_polygon(*pts, outline=SEL, fill="", width=2, tags="sel")
        else:
            flat = [c for p in m.polyline() for c in self.w2s(*p)]
            self.cv.create_line(*flat, fill=SEL, width=6, capstyle="round", tags="sel")
            for p in (m.p1, m.p2):
                sx, sy = self.w2s(*p)
                self.cv.create_oval(sx - 4, sy - 4, sx + 4, sy + 4, fill=SEL, outline="", tags="sel")
            if m.c1 and m.c2 and not m.curved:
                for p in (m.c1, m.c2):
                    sx, sy = self.w2s(*p)
                    self.cv.create_line(sx - 5, sy - 5, sx + 5, sy + 5, fill="#000", tags="sel")
                    self.cv.create_line(sx - 5, sy + 5, sx + 5, sy - 5, fill="#000", tags="sel")
            sx, sy = self.w2s(*m.p1)
            self.cv.create_text(sx, sy - 12, text="i", fill="#000", font=FONT_B, tags="sel")
            sx, sy = self.w2s(*m.p2)
            self.cv.create_text(sx, sy - 12, text="j", fill="#000", font=FONT_B, tags="sel")
        self.cv.tag_raise("sel")
        self.cv.tag_raise("survey")

    def _draw_snap(self):
        self.cv.delete("snap")
        sn = self._snap
        C = "#e11d48"
        if self._line_start:
            a = self.w2s(*self._line_start[2])
            if sn:
                b = self.w2s(*sn[2])
                self.cv.create_line(*a, *b, fill=C, dash=(4, 3), width=2, tags="snap")
        if not sn or sn[0] == "free":
            return
        x, y = self.w2s(*sn[2])
        k = sn[0]
        cv = self.cv
        if k == "node":
            cv.create_oval(x - 7, y - 7, x + 7, y + 7, outline=C, width=2, tags="snap")
            cv.create_line(x - 5, y - 5, x + 5, y + 5, fill=C, width=2, tags="snap")
            cv.create_line(x - 5, y + 5, x + 5, y - 5, fill=C, width=2, tags="snap")
        elif k == "end":
            cv.create_rectangle(x - 6, y - 6, x + 6, y + 6, outline=C, width=2, tags="snap")
        elif k == "mid":
            cv.create_polygon(x, y - 7, x + 7, y + 5, x - 7, y + 5, outline=C, fill="", width=2, tags="snap")
        elif k == "int":
            cv.create_line(x - 7, y - 7, x + 7, y + 7, fill=C, width=2, tags="snap")
            cv.create_line(x - 7, y + 7, x + 7, y - 7, fill=C, width=2, tags="snap")
        elif k == "per":
            cv.create_line(x - 7, y + 6, x + 7, y + 6, fill=C, width=2, tags="snap")
            cv.create_line(x, y + 6, x, y - 7, fill=C, width=2, tags="snap")
        elif k == "nea":
            cv.create_polygon(x - 6, y - 6, x + 6, y - 6, x - 6, y + 6, x + 6, y + 6, outline=C, fill="",
                              width=2, tags="snap")
        elif k == "grid":
            cv.create_line(x - 8, y, x + 8, y, fill=C, width=2, tags="snap")
            cv.create_line(x, y - 8, x, y + 8, fill=C, width=2, tags="snap")
        elif k == "member":
            cv.create_polygon(x, y - 7, x + 7, y, x, y + 7, x - 7, y, outline=C, fill="", width=2, tags="snap")
        cv.create_text(x + 10, y + 10, text=MODE_KO.get(k, ""), anchor="nw", fill=C,
                       font=(TH.FAM, 8, "bold"), tags="snap")

    # ======================================================================= mouse
    def _tab_key(self):
        try:
            cur = self.rb.select()
        except tk.TclError:
            return None
        return next((k for k, f in getattr(self, "tabs", {}).items() if str(f) == cur), None)

    def _edit_tab(self):
        """🧱 Member 편집 도구줄이 열려 있고 결과 화면일 때만 편집 도구가 동작."""
        return bool(self.member_mode.get()) and self.mode == "result" and self._tab_key() in ("struct", "arch")

    def toggle_member(self, on=None):
        self._ensure_2d()
        on = (not self.member_mode.get()) if on is None else on
        if on and self.mode != "result":
            messagebox.showinfo("Member", "분석이 끝난 결과(③ 노드·중심선 생성 후)나 DB에서 불러온 도면에서 편집합니다.",
                                parent=self.root)
            return
        self.member_mode.set(on)
        if on:
            if self._tab_key() not in ("struct", "arch"):
                self.rb.select(self.tabs["arch" if self.analysis_kind == "arch" else "struct"])
            self.edit_bar.pack(fill="x", after=self.rb)
        else:
            self.edit_bar.pack_forget()
            self.tool.set("select")
        self._tool_changed()
        self.redraw()

    def _survey_tab(self):
        return self._tab_key() == "survey"

    def _active_tool(self):
        return self.tool.get() if self._edit_tab() else "select"

    def _tab_changed(self, _e=None):
        if not hasattr(self, "cv") or not hasattr(self, "tool_help"):
            return
        if self.member_mode.get() and self._tab_key() not in ("struct", "arch"):
            self.toggle_member(False)
        if self.mode == "stage":
            self.redraw()
            return
        self._line_start = None
        self._snap = None
        self._tool_changed()
        self._sv_start = None
        self._sv_area0 = None
        if self._survey_tab():
            self.status.config(text=SV_HELP[self.sv_tool.get()].split("\n")[0])
            if not (self.sv_box.winfo_ismapped() or self.sched_box.winfo_ismapped()):
                self.info_box.pack_forget()
                self.sv_strip.pack(fill="x", side="bottom", before=self.cv)
            self._show_sv_right()
            self._sv_refresh_pager()
            self._sv_refresh_list()
            self._sv_fill_form()
        elif self.sv_box.winfo_ismapped() or self.sched_box.winfo_ismapped():
            self._sv_guard()
            self.sv_box.pack_forget()
            self.sched_box.pack_forget()
            self.sv_strip.pack_forget()
            self.info_box.pack(fill="both", expand=True)
        self.redraw_soon()

    def _tool_changed(self):
        t = self._active_tool()
        self._line_start = None
        self.tool_help.config(text=TOOL_HELP[self.tool.get()])
        self.cv.config(cursor={"select": "crosshair", "move": "fleur", "add_col": "plus", "add_line": "pencil",
                               "delete": "X_cursor"}.get(t, "crosshair"))
        if self._edit_tab():
            self.status.config(text=TOOL_HELP[self.tool.get()].split("\n")[0])

    def _tol(self):
        return max(3, int(self.snap_px.get() or 10)) / self.s

    def _b1_down(self, e):
        if getattr(self, "_axpick", None):                 # 축 읽기 — 대상 선 고르기 (axes_ui.AxisPicker)
            self._axpick.down(e)
            return
        if self.mode == "stage":
            self._stage_down(e)
            return
        self._press = [e.x, e.y, e.x, e.y, False]
        self._sv_drag = None
        if self.mode == "result" and self._survey_tab() and self.sv_tool.get() != "delete" and not self._sv_start:
            rec = self._sv_bubble_hit(*self.s2w(e.x, e.y))
            if rec:
                self._sv_drag = {"rec": rec, "pushed": False}
                return
        if self.mode == "preview":
            sx, sy = self._pv_snap_xy(e.x, e.y)             # 범위 지정도 도면 선에 스냅 (끝점·교차점·중간점)
            self._press = [sx, sy, e.x, e.y, False]
            self._region_drag = (sx, sy)
            return
        if self.mode != "result":
            return
        if getattr(self, "_pick_ref", False):              # ⊕ 기준점 찍기
            self._press = None
            self._ref_swallow = True
            self._ref_click(e)
            return
        if self._active_tool() == "select" and not self._survey_tab():
            nid = None if e.state & 0x1 else self._grip_hit(e.x, e.y)   # 끝점(□) 잡기 = 노드 이동 (Shift = 상자 빼기)
            if nid is not None:
                if T.locked_node(self.res, nid):
                    self.status.config(text="곡선부재의 절점은 이동할 수 없습니다.")
                else:
                    self._mv = {"type": "node", "nid": nid, "pushed": False}
                return
            if self.drag_select.get():
                self._box = (e.x, e.y)
                return
        if self._active_tool() == "move":
            x, y = self.s2w(e.x, e.y)
            nid = T.find_node(self.res, x, y, self._tol())
            if nid is not None:
                if T.locked_node(self.res, nid):
                    self.status.config(text="곡선부재의 절점은 이동할 수 없습니다.")
                    self._mv = None
                else:
                    self._mv = {"type": "node", "nid": nid, "pushed": False}
                return
            m = self._hit(x, y)
            if m is not None and not m.curved:
                self._mv = {"type": "member", "m": m, "last": (x, y), "pushed": False}
                self.select(m)
                return
            self._mv = None

    def _b1_move(self, e):
        if getattr(self, "_axpick", None):
            self._axpick.move(e)
            return
        if self.mode == "stage":
            self._stage_move(e)
            return
        p = self._press
        if not p:
            return
        if not p[4] and abs(e.x - p[0]) + abs(e.y - p[1]) < 5:
            return
        p[4] = True
        if self._box:
            self.cv.delete("rubber")
            self.cv.create_rectangle(*self._box, e.x, e.y, outline="#2563eb", width=2, dash=(4, 2), tags="rubber")
            return
        if self._sv_drag:
            if not self._sv_drag["pushed"]:
                self._push_undo(light=True)
                self._sv_drag["pushed"] = True
            rec = self._sv_drag["rec"]
            rec = next((r for r in self.res.surveys if r["id"] == rec["id"]), rec)
            self._sv_drag["rec"] = rec
            ax, ay = SV.anchor(rec, self.res.by_id())
            x, y = self.s2w(e.x, e.y)
            rec["bx"], rec["by"] = x - ax, y - ay
            self.redraw_soon()                   # 끄는 동안 움직임이 쌓이면 한 번만 다시 그림
            return
        if self.mode == "preview":
            ex, ey = self._pv_snap_xy(e.x, e.y, mark=True)
            self.cv.delete("rubber")
            self.cv.create_rectangle(p[0], p[1], ex, ey, outline="#f59e0b", width=2, dash=(4, 2), tags="rubber")
            return
        if self._mv:
            x, y = self.s2w(e.x, e.y)
            if not self._mv["pushed"]:
                self._push_undo()
                self._mv["pushed"] = True
            if self._mv["type"] == "node":
                nid = self._mv["nid"]
                sn = self._snap_point(x, y, exclude_nodes={nid}, members=False)
                self._snap = sn if sn[0] not in ("free", "member") else None
                h, _ = T.host_of(self.res, nid)
                if h is not None:
                    d, _t = dist_point_seg(*sn[2], *h.p1, *h.p2)
                    if d > 3 * self._tol():          # pulled away from the host → free node
                        T.detach_node(self.res, nid)
                        self.status.config(text=f"T접합 해제 ({h.display_name()} #{h.id})")
                T.move_node(self.res, nid, *sn[2])
            else:
                lx, ly = self._mv["last"]
                T.translate_member(self.res, self._mv["m"], x - lx, y - ly)
                self._mv["last"] = (x, y)
            self.redraw_soon()
            return
        # pan
        self.cv.move("all", e.x - p[2], e.y - p[3])
        self.ox -= (e.x - p[2]) / self.s
        self.oy += (e.y - p[3]) / self.s
        p[2], p[3] = e.x, e.y

    def _b1_up(self, e):
        if getattr(self, "_axpick", None):
            self._axpick.up(e)
            return
        if self.mode == "stage":
            self._stage_up(e)
            return
        p = self._press
        self._press = None
        if getattr(self, "_ref_swallow", False):            # 기준점 찍은 클릭은 선택으로 안 넘김
            self._ref_swallow = False
            return
        if self._box:
            if self._res_box_finish(e):
                return
        if self._sv_drag:
            dr, self._sv_drag = self._sv_drag, None
            if dr["pushed"]:
                self._set_dirty(True)
            self._sv_select(dr["rec"]["id"])
            return
        if self.mode == "preview":
            self.cv.delete("rubber")
            self.cv.delete("snap")
            if p and p[4]:
                ex, ey = self._pv_snap_xy(e.x, e.y)
                a = self.s2w(p[0], p[1])
                b = self.s2w(ex, ey)
                if abs(ex - p[0]) > 10 and abs(ey - p[1]) > 10:
                    self.select_region((min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])),
                                       "드래그 영역", ask=True)
                else:
                    self.redraw()
            else:
                x, y = self.s2w(e.x, e.y)
                hits = [r for r in self.plans if r[0] <= x <= r[2] and r[1] <= y <= r[3]]
                if hits:
                    r = min(hits, key=lambda r: (r[2] - r[0]) * (r[3] - r[1]))
                    self.select_region(r, f"평면 {self.plans.index(r) + 1}", ask=True)
            return
        if self._mv:
            mv, self._mv = self._mv, None
            if mv["type"] == "node" and mv["pushed"]:
                self._finish_node_drop(mv["nid"])
            if mv["pushed"]:
                self._after_edit()
            return
        if p and p[4]:
            self.redraw()
            return
        if self.mode == "result" and not self._survey_tab() and self._active_tool() == "select":
            if e.state & 0x4:                       # Ctrl+클릭 = 여러 개 선택에 더하기/빼기
                m = self._hit(*self.s2w(e.x, e.y))
                if m is not None:
                    base = self.msel or ([self.sel] if self.sel else [])
                    self.msel = [x for x in base if x is not m] if m in base else base + [m]
                    self.sel = self.msel[0] if len(self.msel) == 1 else None
                    self._draw_selection()
                    self._show_info(self.sel)
                return
            self.msel = []
        self._click(e.x, e.y)

    def _dbl(self, e):
        if getattr(self, "_axpick", None):
            return
        if self.mode == "result" and self._survey_tab():
            return
        if self.mode != "preview" or not self.dd:
            return
        x, y = self.s2w(e.x, e.y)
        if not any(r[0] <= x <= r[2] and r[1] <= y <= r[3] for r in self.plans):
            self.select_region(self.dd.extents, "도면 전체", ask=True)

    def _finish_node_drop(self, nid):
        res = self.res
        n = res.nodes.get(nid)
        if n is None:
            return
        tgt = T.find_node(res, n.x, n.y, self._tol(), exclude={nid})
        if tgt is not None:
            src_col = any(m.kind == "column" and m.node == nid for m in res.members)
            dst_col = any(m.kind == "column" and m.node == tgt for m in res.members)
            if src_col and dst_col:
                self.log("기둥 두 개를 한 절점에 합칠 수 없습니다.")
                return
            if src_col:
                tx, ty = res.nodes[tgt].xy
                T.merge_nodes(res, tgt, nid)
                T.move_node(res, nid, tx, ty)
            else:
                T.merge_nodes(res, nid, tgt)
            self.log("절점 합침 (부재 공유)")
            return
        own = {m.id for m in T.members_at(res, nid)}
        h, t = T.find_member_body(res, n.x, n.y, self._tol(), exclude=own)
        if h is not None:
            T.attach_node_to_member(res, nid, h, t)
            self.log(f"T접합: {h.display_name()} #{h.id} 위에 연결")

    def _pan_start(self, e):
        self._pan = (e.x, e.y)

    def _pan_move(self, e):
        lx, ly = self._pan
        self.cv.move("all", e.x - lx, e.y - ly)
        self.ox -= (e.x - lx) / self.s
        self.oy += (e.y - ly) / self.s
        self._pan = (e.x, e.y)

    def _wheel(self, e):
        self._zoom_at(e.x, e.y, 1.2 if e.delta > 0 else 1 / 1.2)

    def _zoom_at(self, sx, sy, f):
        wx, wy = self.s2w(sx, sy)
        self.s *= f
        self.ox = wx - sx / self.s
        self.oy = wy + sy / self.s
        self.redraw()

    def _motion(self, e):
        if not self.mode:
            return
        x, y = self.s2w(e.x, e.y)
        txt = f"X={x:,.1f}  Y={y:,.1f}"
        if not self.cs.is_identity():
            lx, ly = self.cs.to_local(x, y)
            txt += f"    (국부) x={lx:,.1f}  y={ly:,.1f}"
        self.coord_lbl.config(text=txt)
        if self.mode == "preview":
            self._pv_snap_xy(e.x, e.y, mark=True)
            return
        t = self._active_tool()
        if self.mode == "result" and self._survey_tab() and self.sv_tool.get() in ("point", "span") and \
                self.P.get(self.sv_purpose.get(), {}).get("area"):
            self._snap = None
            self._draw_snap()
            if self._sv_area0:
                a, b = self.w2s(*self._sv_area0), self.w2s(x, y)
                col = self.P[self.sv_purpose.get()].get("color", "#0f766e")
                self.cv.create_rectangle(*a, *b, outline=col, width=2, dash=(6, 4), tags="snap")
                w, h = abs(x - self._sv_area0[0]) / 1000, abs(y - self._sv_area0[1]) / 1000
                self.cv.create_text(min(a[0], b[0]) + 4, min(a[1], b[1]) - 8, anchor="w", fill=col,
                                    font=(TH.FAM, 9, "bold"), text=f"{w:.2f} × {h:.2f} m · {w * h:.1f} m²", tags="snap")
            return
        if self.mode == "result" and self._survey_tab() and self.sv_tool.get() in ("point", "span"):
            p = self._sv_locate(x, y, self._sv_start[0] if self._sv_start else None)
            self._snap = ("member", None, p[3]) if p[0] is not None else None
            self._draw_snap()
            if self._sv_start:
                a = self.w2s(*self._sv_start[2])
                b = self.w2s(*p[3])
                self.cv.create_line(*a, *b, fill=self.P.get(self.sv_purpose.get(), {}).get("color", "#d62828"),
                                    width=7, tags="snap")
            return
        if self.mode == "result" and t in ("add_col", "add_line", "move") and not self._mv:
            ref = self._line_start[2] if (t == "add_line" and self._line_start) else None
            sn = self._snap_point(x, y, members=(t != "move"), ref=ref)
            if t == "add_line" and self._line_start and (e.state & 0x0001):
                sn = self._ortho(sn)
            self._snap = sn if (sn[0] != "free" or t == "add_line") else None
            if t == "move" and sn[0] != "node":
                self._snap = None
            self._draw_snap()

    # ---- 미리보기(범위 지정)에서도 도면 선 스냅
    def _pv_osnap_build(self):
        """DXF 를 띄우면 모든 선으로 스냅 색인을 만듦 (뒤에서 — 화면은 바로 씀)"""
        import threading
        self._pv_osnap, dd = None, self.dd
        if dd is None:
            return

        def work():
            try:
                segs = [g for ld in dd.layers.values() for g in ld.segments]
                os_ = OSnap(segs)
            except Exception:       # noqa: BLE001
                return
            if self.dd is dd:
                self._pv_osnap = os_
        threading.Thread(target=work, daemon=True).start()

    def _pv_snap_xy(self, sx, sy, mark=False):
        """화면 좌표 → 가까운 도면 끝점·교차점·중간점에 붙인 화면 좌표 (스냅 꺼짐·색인 없음이면 그대로)"""
        os_ = getattr(self, "_pv_osnap", None)
        if os_ is None or not self.os_on.get():
            if mark:
                self.cv.delete("snap")
            return sx, sy
        x, y = self.s2w(sx, sy)
        md = {k: v.get() for k, v in self.os_modes.items()}
        modes = {k for k in ("end", "int", "mid", "per") if md.get(k)}
        hits = os_.query(x, y, self._tol(), modes) if modes else []
        if not hits:
            if mark:
                self._snap = None
                self._draw_snap()
            return sx, sy
        rk, d, k, p = hits[0]
        if mark:
            self._snap = (k, None, p)
            self._draw_snap()
        return self.w2s(*p)

    def _ortho(self, sn):
        x0, y0 = self._line_start[2]
        x, y = sn[2]
        r = math.radians(self.cs.rot)
        ux, uy = math.cos(r), math.sin(r)
        a = (x - x0) * ux + (y - y0) * uy
        b = -(x - x0) * uy + (y - y0) * ux
        if abs(a) >= abs(b):
            p = (x0 + ux * a, y0 + uy * a)
        else:
            p = (x0 - uy * b, y0 + ux * b)
        return ("free", None, p)

    def _snap_point(self, x, y, exclude_nodes=(), members=True, ref=None):
        """→ (kind, ref, (x, y)); kind = node / end / mid / int / per / nea / grid / member / free.
        Object snap (F3) on: model points, plan-line points and grid points compete;
        the best-ranked one inside the aperture wins (절점·끝점·교차점 > 중간점·그리드 > 수직 > 부재위 > 근접)."""
        if not self.os_on.get() or not self.res:
            return ("free", None, (x, y))
        tol = self._tol()
        md = {k: v.get() for k, v in self.os_modes.items()}
        cands = []
        if md["node"]:
            nid = T.find_node(self.res, x, y, tol, exclude=exclude_nodes)
            if nid is not None:
                n = self.res.nodes[nid]
                cands.append((RANK["node"], math.hypot(n.x - x, n.y - y), "node", nid, n.xy))
        if md["grid"]:
            for p in self.grid_pts:
                d = math.hypot(p[0] - x, p[1] - y)
                if d <= tol:
                    cands.append((RANK["grid"], d, "grid", None, p))
        if self.osnap is not None:
            modes = {k for k in OS_MODES if md.get(k)}
            for rk, d, k, p in self.osnap.query(x, y, tol, modes, ref=ref)[:6]:
                cands.append((rk, d, k, None, p))
        if members and md["member"]:
            h, t = T.find_member_body(self.res, x, y, tol)
            if h is not None:
                p = (h.p1[0] + (h.p2[0] - h.p1[0]) * t, h.p1[1] + (h.p2[1] - h.p1[1]) * t)
                cands.append((RANK["member"], math.hypot(p[0] - x, p[1] - y), "member", (h, t), p))
        if not cands:
            return ("free", None, (x, y))
        rk, d, k, r, p = min(cands, key=lambda c: (c[0], c[1]))
        return (k, r, p)

    def _os_changed(self):
        self.cfg["osnap"] = {"on": self.os_on.get(), "px": int(self.snap_px.get() or 10),
                             **{k: v.get() for k, v in self.os_modes.items()}}
        S.save(self.cfg)
        self._os_status()

    def _os_status(self):
        if not self.os_on.get():
            self.os_lbl.config(text="스냅 OFF (F3)", foreground=TH.FAINT)
            return
        on = [MODE_KO[k] for k, v in self.os_modes.items() if v.get()]
        self.os_lbl.config(text="스냅: " + " ".join(on), foreground=TH.MUTED)

    def _toggle_osnap(self, _e=None):
        self.os_on.set(not self.os_on.get())
        self._os_changed()
        self.status.config(text="객체 스냅 " + ("켜짐" if self.os_on.get() else "꺼짐"))
        if not self.os_on.get():
            self._snap = None
            self._draw_snap()

    def _node_from_snap(self, sn):
        res = self.res
        if sn[0] == "node":
            return sn[1]
        nid = T._new_node(res, *sn[2])
        if sn[0] == "member":
            h, t = sn[1]
        else:   # grid point / free point that happens to lie on a member axis
            h, t = T.find_member_body(res, *sn[2], max(2.0, 1.0 / self.s))
        if h is not None:
            T.attach_node_to_member(res, nid, h, t)
        return nid

    def _hit(self, x, y):
        tol = 8 / self.s
        best, bd = None, tol
        for m in self.members:
            if not self.show[m.kind].get():
                continue
            if m.kind == "column":
                d = math.dist(m.center, (x, y))
                if m.polygon and point_in_poly(x, y, m.polygon):
                    d = min(d, tol * 0.5)
                d *= 0.8
            else:
                pts = m.polyline()
                d = min(dist_point_seg(x, y, *pts[i], *pts[i + 1])[0] for i in range(len(pts) - 1))
            if d < bd:
                best, bd = m, d
        return best

    def _click(self, sx, sy):
        if self.mode != "result":
            return
        x, y = self.s2w(sx, sy)
        if self._calib is not None:
            self._calib_click(x, y)
            return
        if self._survey_tab() and not self.pick_origin:
            self._survey_click(x, y)
            return
        if self.pick_origin:
            self.pick_origin = False
            self._tool_changed()
            snap = min((m for m in self.members if m.kind == "column"),
                       key=lambda m: math.dist(m.center, (x, y)), default=None)
            if snap and math.dist(snap.center, (x, y)) < max(30 / self.s, snap.b):
                x, y = snap.center
            self.cs = CoordSystem(x, y, self.cs.rot)
            self.log(f"원점 지정: X={x:,.1f}, Y={y:,.1f}")
            self._set_dirty(True)
            self.redraw()
            self._show_info(self.sel)
            return
        t = self._active_tool()
        if t == "add_col":
            sn = self._snap_point(x, y)
            try:
                b, h = float(self.new_b.get()), float(self.new_h.get())
            except ValueError:
                messagebox.showerror("기둥 추가", "b, h에 숫자를 입력하세요.", parent=self.root)
                return
            if sn[0] == "node" and any(m.kind == "column" and m.node == sn[1] for m in self.members):
                self.status.config(text="이미 기둥이 있는 절점입니다.")
                return
            self._push_undo()
            nid = self._node_from_snap(sn)
            m = T.add_column(self.res, *self.res.nodes[nid].xy, b, h, self.cs.rot, 1.0,
                             name=self.new_name.get().strip())
            self._after_edit(select=m)
            return
        if t == "add_line":
            sn = self._snap_point(x, y, ref=self._line_start[2] if self._line_start else None)
            if self._line_start is None:
                self._line_start = sn
                self.status.config(text="종점을 클릭하세요 (Shift: 축방향, Esc: 취소)")
                return
            if self._snap and self._snap[0] == "free" and sn[0] == "free":
                sn = self._snap                       # keep ortho-constrained point
            try:
                w = float(self.new_w.get())
            except ValueError:
                messagebox.showerror("선부재 추가", "폭에 숫자를 입력하세요.", parent=self.root)
                return
            start, self._line_start = self._line_start, None
            if math.dist(start[2], sn[2]) < 1.0:
                return
            self._push_undo()
            n1 = self._node_from_snap(start)
            n2 = self._node_from_snap(sn)
            m = T.add_linear(self.res, KO2KIND[self.new_kind.get()], n1, n2, w, name=self.new_name.get().strip())
            self._snap = None
            self._after_edit(select=m)
            return
        m = self._hit(x, y)
        if t == "delete":
            if m:
                self._push_undo()
                T.delete_member(self.res, m)
                self.sel = None
                self._after_edit()
            return
        self.select(m)

    def _esc(self, _e=None):
        if getattr(self, "view_mode", "2d") == "3d" and getattr(self, "v3d", None) is not None:
            if isinstance(self.root.focus_get(), (tk.Entry, ttk.Entry, ttk.Spinbox)):
                return
            self.v3d.select([], [], add=False)
            return
        if self.mode == "stage":
            self._stage_esc()
            return
        if self.mode == "result" and not (self._line_start or self._snap or self._sv_start or self._sv_area0
                                          or self._calib is not None):
            self._res_esc()
        if self._calib is not None:
            self._calib = None
            self.cv.delete("calib")
            self.status.config(text="축척 맞추기 취소")
        if self._sv_start or self._sv_area0:
            self._sv_start = None
            self._sv_area0 = None
            self._snap = None
            self._draw_snap()
        if self._line_start or self._snap:
            self._line_start = None
            self._snap = None
            self._draw_snap()
            self.status.config(text="취소")

    # ======================================================================= editing infra
    def _push_undo(self, light=False):
        """light=True — 현장조사 기록·스케치만 바꾸는 동작 (부재·절점 2천 개를 통째로 복사하지 않아 빠름)"""
        if not self.res:
            return
        self.undo_stack.append(self._snapshot(light))
        if len(self.undo_stack) > 60:
            self.undo_stack.pop(0)
        self.redo_stack.clear()

    def _snapshot(self, light=False):
        if light:
            return ("L", copy.deepcopy(self.res.surveys), copy.deepcopy(getattr(self.res, "schedule", []) or []),
                    copy.deepcopy(getattr(self.res, "sketches", []) or []))
        return (copy.deepcopy(self.res.members), copy.deepcopy(self.res.nodes), copy.deepcopy(self.res.surveys),
                copy.deepcopy(getattr(self.res, "schedule", []) or []), copy.deepcopy(getattr(self.res, "slabs", []) or []),
                copy.deepcopy(getattr(self.res, "sketches", []) or []))

    def _restore(self, snap):
        self._sv_edit = None
        if snap and snap[0] == "L":                  # 현장조사·스케치만
            self.res.surveys, self.res.schedule, self.res.sketches = snap[1], snap[2], snap[3]
            if self.sched_box.winfo_ismapped():
                self.sched_box.refresh()
            if self.sel_sv is not None and not any(r["id"] == self.sel_sv for r in self.res.surveys):
                self.sel_sv = None
            self._sv_refresh_list()
            self._sv_fill_form()
            self._works_fill()
            self.redraw()
            return
        sel_id = self.sel.id if self.sel else None
        self.res.members, self.res.nodes, self.res.surveys = snap[:3]
        if len(snap) > 3:
            self.res.schedule = snap[3]
        if len(snap) > 4:
            self.res.slabs = snap[4]
        if len(snap) > 5:
            self.res.sketches = snap[5]
        if self.sched_box.winfo_ismapped():
            self.sched_box.refresh()
        self.members = self.res.members
        self.sel = next((m for m in self.members if m.id == sel_id), None)
        self._after_edit(select=self.sel, push=False)

    def undo(self):
        if getattr(self, "view_mode", "2d") == "3d" and getattr(self, "v3d", None) is not None:
            if isinstance(self.root.focus_get(), (tk.Entry, ttk.Entry, ttk.Spinbox)):
                return
            self.v3d_undo()
            return
        if self.mode == "stage":
            self._stage_undo()
            return
        if not self.undo_stack or not self.res:
            return
        snap = self.undo_stack.pop()
        self.redo_stack.append(self._snapshot(light=bool(snap) and snap[0] == "L"))
        self._restore(snap)
        self.log("되돌리기")

    def redo(self):
        if not self.redo_stack or not self.res:
            return
        snap = self.redo_stack.pop()
        self.undo_stack.append(self._snapshot(light=bool(snap) and snap[0] == "L"))
        self._restore(snap)
        self.log("다시실행")

    def _after_edit(self, select=None, push=True):
        self.members = self.res.members
        if self.sel_sv is not None and not any(r["id"] == self.sel_sv for r in self.res.surveys):
            self.sel_sv = None
        if self._survey_tab():
            self._sv_fill_form()
            self._sv_refresh_list()
        if select is not None:
            self.sel = select
        elif self.sel is not None and self.sel not in self.members:
            self.sel = next((m for m in self.members if m.id == self.sel.id), None)
        self._set_dirty(True)
        self._fill_tree()
        self.redraw()
        self._show_info(self.sel)
        self._works_show_member(self.sel)

    def delete_selected(self):
        if getattr(self, "view_mode", "2d") == "3d" and getattr(self, "v3d", None) is not None:
            if isinstance(self.root.focus_get(), (tk.Entry, ttk.Entry, ttk.Spinbox)):
                return
            self.v3d_delete()
            return
        if self.mode == "stage":
            if isinstance(self.root.focus_get(), (tk.Entry, ttk.Entry, ttk.Spinbox)):
                return
            if self.st_tool == "cad" and self.cad_sel:
                self.cad_delete()
            elif self.st_msel:
                self._st_delete_many(self.st_msel)
            elif self.st_sel:
                self._st_delete(*self.st_sel)
            return
        if self.msel and self.res and self.mode == "result" and len(self.msel) > 1:
            if not isinstance(self.root.focus_get(), (tk.Entry, ttk.Entry, ttk.Spinbox)):
                self._res_delete_many(self.msel)
            return
        if self.sel and self.res and self.mode == "result":
            if isinstance(self.root.focus_get(), (tk.Entry, ttk.Entry, ttk.Spinbox)):
                return
            self._push_undo()
            T.delete_member(self.res, self.sel)
            self.sel = None
            self._after_edit()

    def apply_size(self):
        m = self.sel
        if not m:
            return
        try:
            w = float(self.ed_w.get()) if self.ed_w.get().strip() else None
            d = float(self.ed_d.get()) if self.ed_d.get().strip() else None
        except ValueError:
            messagebox.showerror("크기", "숫자를 입력하세요.", parent=self.root)
            return
        self._push_undo()
        if m.kind == "column":
            if w and d:
                cx, cy = m.center
                m.b, m.h = max(w, d), min(w, d)
                m.polygon = T._rect(cx, cy, w, d, m.angle)
                m.shape = "rect"
        else:
            if w:
                m.width = w
            m.depth = d
        m.user = True
        m.notes.append("크기 수정 (사용자)")
        T.sync_all(self.res)
        self._after_edit(select=m)

    def detach_end(self, which):
        m = self.sel
        if not m or m.kind == "column":
            return
        nid = m.n1 if which == 1 else m.n2
        if len(T.members_at(self.res, nid)) <= 1:
            self.status.config(text="이미 다른 부재와 공유되지 않은 절점입니다.")
            return
        self._push_undo()
        new = T._new_node(self.res, *self.res.nodes[nid].xy)
        setattr(m, "n1" if which == 1 else "n2", new)
        T.sync_all(self.res)
        self.log(f"#{m.id} {'i' if which == 1 else 'j'}단 절점 분리 (이동 도구로 원하는 위치로 옮기세요)")
        self._after_edit(select=m)

    def rebuild_nodes(self):
        if not self.res:
            return
        if not messagebox.askyesno("절점 다시 연결", "현재 위치 기준으로 절점 공유를 처음부터 다시 계산합니다.\n"
                                                 "(수동으로 합치거나 분리한 연결은 초기화됩니다)", parent=self.root):
            return
        self._push_undo()
        T.build_topology(self.res, log=self.log)
        self._after_edit()

    def _kind_changed(self, _e=None):
        m = self.sel
        new = KO2KIND.get(self.kind_var.get())
        if not m or not new or new == m.kind:
            return
        self._push_undo()
        nm = T.change_kind(self.res, m, new)
        self.log(f"#{m.id} 종류 변경: {KIND_KO[m.kind]} → {KIND_KO[new]}")
        self._after_edit(select=nm)

    # ======================================================================= selection / info
    def select(self, m, from_tree=False):
        self.sel = m
        self._edit_cancel()
        self._draw_selection()
        self._show_info(m)
        if m and not from_tree:
            self._works_show_member(m)

    def _fmt_pt(self, p):
        s = f"X={p[0]:,.1f}, Y={p[1]:,.1f}"
        if not self.cs.is_identity():
            lx, ly = self.cs.to_local(*p)
            s += f"\n(국부) x={lx:,.1f}, y={ly:,.1f}"
        return s

    def _node_txt(self, nid):
        if nid is None:
            return "-"
        others = [o for o in T.members_at(self.res, nid)]
        h, _ = T.host_of(self.res, nid)
        s = f"N{nid}"
        if h is not None:
            s += f" (T접합: {h.display_name()} #{h.id})"
        s += f" · 공유 {len(others)}"
        return s

    def _show_info(self, m):
        if not self.prop_win.winfo_exists():       # Property 창이 닫혀(파괴돼) 있으면 다시 만듦
            self._build_prop()
        for v in self.info_rows.values():
            v.set("")
        if not m:
            self.name_var.set("-")
            self.kind_var.set("")
            self.kind_cb.config(state="disabled")
            self.kind_note.config(text="")
            self.sel_lbl.config(text="(없음)")
            self.ed_w.set(""); self.ed_d.set("")
            self._draw_design(None)
            return
        self.name_var.set(m.display_name())
        self.kind_var.set(KIND_KO[m.kind])
        self.kind_cb.config(state="readonly")
        self.kind_note.config(text=f"#{m.id}" + ("  ◆형상판별" if m.auto else "") + ("  ✎사용자" if m.user else ""))
        self.sel_lbl.config(text=f"{KIND_KO[m.kind]} {m.display_name()}  #{m.id}  {m.size_text()}")
        R = self.info_rows
        if m.kind == "column":
            if m.shape == "round":
                R["크기"].set(f"원형 Ø{m.diameter:.0f}")
            else:
                R["크기"].set(f"{m.b:.0f} × {m.h:.0f} mm" + ("  (비정형, 외접사각형)" if m.shape == "polygon" else ""))
            R["중심"].set(self._fmt_pt(m.center))
            R["각도"].set(f"{m.angle:.2f}° (긴 변 방향)")
            R["절점"].set(self._node_txt(m.node))
            self.ed_w.set(f"{m.b:.0f}"); self.ed_d.set(f"{m.h:.0f}")
        else:
            if m.kind == "wall":
                R["크기"].set(f"두께 t = {m.width:.0f} mm")
            else:
                R["크기"].set(f"폭 B = {m.width:.0f} mm" + (f",  춤 D = {m.depth:.0f} mm" if m.depth else
                                                             "  (춤: 평면도에 없음)"))
            R["길이 L(중심)"].set(f"{m.length_cc:,.0f} mm  (절점 i–j)")
            R["순경간 ln"].set(f"{m.length_clear:,.0f} mm" + (f"  (지지면 i {m.off1:.0f} / j {m.off2:.0f})"
                                                            if m.off1 or m.off2 else ""))
            R["시점"].set("i: " + self._fmt_pt(m.p1))
            R["종점"].set("j: " + self._fmt_pt(m.p2))
            R["각도"].set(f"{m.angle:.2f}°" if not m.curved else f"곡선 R={m.arc['r']:,.0f}")
            inner = f"  · 중간 T접합 {len(m.inner)}" if m.inner else ""
            R["절점"].set(f"i {self._node_txt(m.n1)}\nj {self._node_txt(m.n2)}{inner}")
            self.ed_w.set(f"{m.width:.0f}"); self.ed_d.set(f"{m.depth:.0f}" if m.depth else "")
        R["레이어"].set(m.layer)
        R["이름 근거"].set(SRC_KO.get(m.name_source, ""))
        R["도면 표기"].set(", ".join(dict.fromkeys(m.labels)) or "-")
        dz = getattr(m, "design", None) or {}
        if dz:
            from cad_analysis.sched import schedlist as SL
            R["일람표"].set(f"{dz.get('code', '')}  {SL.size_text(dz)}\n" +
                           SL.rebar_text({"kind": m.kind, "pos": dz.get("pos", [])}))
        else:
            R["일람표"].set("-")
        self._draw_design(m)
        R["현장조사"].set(SV.member_summary(self.res.surveys, m, self.P))
        R["비고"].set("\n".join(m.notes) or "-")

    def _edit_name(self):
        if not self.sel:
            return
        self.name_lbl.pack_forget()
        self.edit_btn.pack_forget()
        self.name_edit.pack(side="left")
        self.name_entry.delete(0, "end")
        self.name_entry.insert(0, self.sel.name)
        self.name_entry.focus_set()
        self.name_entry.select_range(0, "end")

    def _edit_ok(self):
        if self.sel:
            new = self.name_entry.get().strip()
            if new != self.sel.name:
                self._push_undo()
                self.sel.name = new
                self.sel.name_source = SRC_USER
                self.log(f"#{self.sel.id} 이름 변경 → {new or '(미표기)'}")
                self._edit_cancel()
                self._after_edit(select=self.sel)
                return
        self._edit_cancel()

    def _edit_cancel(self):
        if self.name_edit.winfo_ismapped():
            self.name_edit.pack_forget()
            self.name_lbl.pack(side="left")
            self.edit_btn.pack(side="left", padx=6)

    # ======================================================================= tree
    def _fill_tree(self):
        """부재 목록 = Works 트리 (works.py)."""
        self._works_fill()

    # ======================================================================= 해석: WallGirder / AI 검토
    def wall_girder_cleanup(self):
        if not self.res:
            return
        from cad_analysis.recog.postprocess import find_wall_girders
        n = len(find_wall_girders(self.res))
        if not n:
            messagebox.showinfo("WallGirder", "벽과 겹친 보/거더가 없습니다.", parent=self.root)
            return
        if not messagebox.askyesno("WallGirder", f"벽과 겹친 보/거더 {n}개를 삭제하고 벽으로 표현할까요?\n"
                                                 "(보 이름·크기는 벽의 비고에 기록, Ctrl+Z로 되돌리기)", parent=self.root):
            return
        self._push_undo()
        remove_wall_girders(self.res, log=self.log)
        self._after_edit()

    def ai_review(self, stages=("layer", "member"), auto=False):
        """2차 검토: 1차 분석 결과를 다시 보고 오류 후보를 찾는다 (레이어 역할 · 거더 끝 기둥 · 절점 · 기둥/벽)."""
        if not self.res or self.busy:
            if not self.res and not auto:
                messagebox.showinfo("AI 검토", "먼저 도면을 분석하세요.", parent=self.root)
            return
        client, res, sub = self._client(), self.res, self.sub
        roles = {k: v[0] for k, v in self._roles.items()} if sub is not None else {}
        do_layers = "layer" in stages and sub is not None and self.rv_layers.get()
        do_cols = "member" in stages and self.rv_cols.get() and getattr(res, "kind", "struct") == "struct"
        do_members = "member" in stages

        def work():
            labels = RV.collect_labels(sub) if sub is not None else []
            cands = []
            if do_layers:
                cands += RV.find_layer_candidates(sub, roles, res, labels, log=self.log)
            if do_members:
                cands += RV.find_candidates(res)
            if do_cols:
                cands += RV.find_missing_columns(res, sub, labels)
            n = {t: sum(c["type"] == t for c in cands) for t in RV.TYPE_KO}
            self.log("2차 검토 대상: " + ", ".join(f"{RV.TYPE_KO[t]} {v}" for t, v in n.items() if v)
                     + (f" · Ollama({client.model}) 판단 중…" if client else " · Ollama 꺼짐 → 규칙 판단"))
            return RV.decide(cands, client, log=self.log)

        def done(cands):
            todo = [c for c in cands if c["action"] != "keep"]
            if not todo:
                self.log("2차 검토: 수정할 항목이 없습니다.")
                if not auto:
                    messagebox.showinfo("AI 2차 검토", "수정할 항목이 없습니다.", parent=self.root)
                return
            n = {RV.TYPE_KO[t]: sum(c["type"] == t for c in todo) for t in RV.TYPE_KO}
            self.log("2차 검토 제안: " + ", ".join(f"{k} {v}" for k, v in n.items() if v))
            ReviewDialog(self.root, cands, self._review_apply, self._review_focus)
        self._run_bg(work, done, "AI 2차 검토 중…")

    def _review_focus(self, c):
        self._review_mark = c
        (x0, y0), (x1, y1) = c["where"], c["to"]
        W, H = self.cv.winfo_width(), self.cv.winfo_height()
        if c["type"] == "layer":
            self.s = 0.9 * min(W / max(x1 - x0, 1000), H / max(y1 - y0, 1000))
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            self.ox, self.oy = cx - W / 2 / self.s, cy + H / 2 / self.s
            self.redraw()
            ld = self.sub.layers.get(c["layer"]) if self.sub is not None else None
            if ld is not None:
                for g in ld.segments[:8000]:
                    self.cv.create_line(*self.w2s(g.x1, g.y1), *self.w2s(g.x2, g.y2), fill="#db2777", width=2,
                                        tags="rv")
                for t in ld.texts[:2000]:
                    self.cv.create_text(*self.w2s(t.x, t.y), text=t.text, fill="#db2777", tags="rv",
                                        font=(TH.FAM, 8, "bold"))
            self.status.config(text=f"분홍색 = 레이어 '{c['layer']}'의 선/글자")
            return
        span = max(abs(x1 - x0), abs(y1 - y0), 3000)
        self.s = min(W, H) / (span * 3)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        self.ox, self.oy = cx - W / 2 / self.s, cy + H / 2 / self.s
        m = self.res.by_id().get(c["member"])
        if m:
            self.select(m)
        self.redraw()
        a, b = self.w2s(x0, y0), self.w2s(x1, y1)
        self.cv.create_oval(a[0] - 14, a[1] - 14, a[0] + 14, a[1] + 14, outline="#db2777", width=3, tags="rv")
        if c["type"] == "joint":
            self.cv.create_line(*a, *b, fill="#db2777", width=2, dash=(4, 2), arrow="last", tags="rv")
        if c["type"] == "add_col":
            pl = c["place"]
            if pl.get("polygon"):
                pts = [v for q in pl["polygon"] for v in self.w2s(*q)]
            else:
                pts = [v for q in T._rect(pl["x"], pl["y"], pl["b"], pl["h"], pl["angle"]) for v in self.w2s(*q)]
            self.cv.create_polygon(*pts, outline="#db2777", fill="", width=3, dash=(4, 2), tags="rv")

    def _review_apply(self, sel):
        lay = [c for c in sel if c["type"] == "layer" and c.get("new_role")]
        if lay:
            # layer roles changed → the first pass must run again; member suggestions are re-checked afterwards
            mem = self.cfg.setdefault(self._mem_key(), {})
            for c in lay:
                self._roles[c["layer"]] = (c["new_role"], "검토")
                mem[c["layer"]] = c["new_role"]
                self.log(f"레이어 '{c['layer']}': {LAYER_ROLE_KO.get(c['features']['current_role'])} → "
                         f"{LAYER_ROLE_KO.get(c['new_role'])}")
            self._save_cfg()
            if self.sub is None:
                return
            other = len(sel) - len(lay)
            self.log(f"레이어 {len(lay)}개 역할 변경 → 다시 분석합니다."
                     + (f" (나머지 {other}건은 새 결과로 다시 검토)" if other else ""))
            if self.analysis_kind == "struct":
                self.stage_start({k: v[0] for k, v in self._roles.items()})
                return
            self._review_next = ("member",)
            self._run_analysis({k: v[0] for k, v in self._roles.items()})
            return
        self._push_undo()
        done = []
        for c in sel:
            try:
                r = RV.apply(self.res, c)
            except Exception as e:     # noqa: BLE001
                r = None
                self.log(f"{c['id']} 적용 실패: {e}")
            if r:
                done.append(r)
        self.log(f"AI 검토 적용 {len(done)}/{len(sel)}건 (Ctrl+Z로 한 번에 되돌리기)")
        self._after_edit()

    # ======================================================================= 현장조사
    def _sv_tool_changed(self):
        self._sv_start = None
        self._sv_area0 = None
        self._snap = None
        self.sv_help.config(text=SV_HELP[self.sv_tool.get()])
        self.status.config(text=SV_HELP[self.sv_tool.get()].split("\n")[0])
        self._draw_snap()

    def _sv_current(self):
        if self.sel_sv is None or not self.res:
            return None
        return next((r for r in self.res.surveys if r["id"] == self.sel_sv), None)

    def _sv_hit(self, x, y):
        """Record whose number bubble (or point / section) is under the cursor."""
        if not self.show_survey.get() or not self.res:
            return None
        byid = self.res.by_id()
        best = None
        for rec in self.res.surveys:
            if rec.get("purpose") in self.sv_hidden or not SV.is_placed(rec):
                continue
            bx, by = SV.bubble(rec, byid)
            d = math.hypot(x - bx, y - by) * self.s - 12          # px outside the bubble
            g = SV.geometry(rec, byid)
            if g[0] == "area":                                     # 테두리 근처만 (안쪽은 다른 검측점 찍기)
                x0, y0, x1, y1 = g[1]
                d2 = min(dist_point_seg(x, y, *q)[0] for q in ((x0, y0, x1, y0), (x1, y0, x1, y1),
                                                               (x1, y1, x0, y1), (x0, y1, x0, y0))) * self.s - 5
            elif g[0] == "span":
                d2 = dist_point_seg(x, y, *g[1], *g[2])[0] * self.s - 5
            else:
                d2 = math.hypot(x - g[1][0], y - g[1][1]) * self.s - 5
            d = min(d, d2)
            if d <= 2 and (best is None or d < best[0]):
                best = (d, rec)
        return best[1] if best else None

    def _sv_bubble_hit(self, x, y):
        if not self.show_survey.get() or not self.res:
            return None
        byid = self.res.by_id()
        for rec in reversed(self.res.surveys):
            if rec.get("purpose") in self.sv_hidden or not SV.is_placed(rec):
                continue
            bx, by = SV.bubble(rec, byid)
            if math.hypot(x - bx, y - by) * self.s <= 13:
                return rec
        return None

    def _sv_locate(self, x, y, only=None):
        """Where a click lands: (member, t, (dx, dy) for columns, point on member axis)."""
        tol = 15 / self.s
        if only is not None:                    # 2nd click of a section: project on the same member
            d, t = dist_point_seg(x, y, *only.p1, *only.p2)
            t = min(1.0, max(0.0, t))
            return (only, t, None, (only.p1[0] + (only.p2[0] - only.p1[0]) * t,
                                    only.p1[1] + (only.p2[1] - only.p1[1]) * t))
        best = None          # (distance, member, t)
        for m in self.members:
            if not self.show[m.kind].get():
                continue
            if m.kind == "column":
                if m.polygon and point_in_poly(x, y, m.polygon):
                    return (m, None, (x - m.center[0], y - m.center[1]), (x, y))
                d = math.dist((x, y), m.center)
                if d <= tol and (best is None or d < best[0]):
                    best = (d, m, None)
                continue
            if m.curved:
                continue
            d, t = dist_point_seg(x, y, *m.p1, *m.p2)
            if d <= max(tol, m.width / 2) and (best is None or d < best[0]):
                best = (d, m, min(1.0, max(0.0, t)))
        if best:
            _, m, t = best
            if m.kind == "column":
                return (m, None, (0.0, 0.0), m.center)
            return (m, t, None, (m.p1[0] + (m.p2[0] - m.p1[0]) * t, m.p1[1] + (m.p2[1] - m.p1[1]) * t))
        return (None, None, None, (x, y))

    def _sv_new(self, m, t0, t1, p, dxy=None):
        if not self._sv_guard():
            return
        purpose = self.sv_purpose.get()
        if purpose not in self.P:
            purpose = "부재검측"
        rec = SV.new_record(self.res.surveys, purpose, m, t0, t1, p[0], p[1], bubble=(20 / self.s, 24 / self.s))
        rec["inspector"] = self.cfg.get("inspector", "")
        if dxy:
            rec["dx"], rec["dy"] = dxy
        self._push_undo(light=True)
        self.res.surveys.append(rec)
        self.log(f"검측위치 #{rec['no']} 추가 ({purpose}) — {SV.position_text(rec, self.res.by_id())}")
        if m is None:
            self.status.config(text="부재가 없는 위치입니다 — 좌표만 기록합니다.")
        self._set_dirty(True)
        self._sv_select(rec["id"])
        self._sv_begin_edit()             # new location → straight into editing

    def _sv_new_area(self, r):
        if not self._sv_guard():
            return
        purpose = self.sv_purpose.get()
        rec = SV.new_record(self.res.surveys, purpose, None, None, None, (r[0] + r[2]) / 2, (r[1] + r[3]) / 2,
                            bubble=(-14 / self.s, 14 / self.s))
        rec["area"] = [round(v, 1) for v in r]
        rec["inspector"] = self.cfg.get("inspector", "")
        self._push_undo(light=True)
        self.res.surveys.append(rec)
        self.log(f"하중조사 영역 #{rec['no']} 추가 — {SV.position_text(rec, {})}")
        self._set_dirty(True)
        self._sv_select(rec["id"])
        self._sv_begin_edit()

    def _sv_vis_build(self):
        """리본 › 👁 표시할 조사 — 용도별로 도면에 보이기/숨기기 (따로 또는 같이)."""
        mn = self.sv_vis_menu
        mn.delete(0, "end")
        cnt = {}
        for r in (self.res.surveys if self.res else []):
            cnt[r.get("purpose")] = cnt.get(r.get("purpose"), 0) + 1
        for name in self.P:
            v = tk.BooleanVar(value=name not in self.sv_hidden)
            mn.add_checkbutton(label=f"{name}  ({cnt.get(name, 0)}건)", variable=v, onvalue=True, offvalue=False,
                               command=lambda n=name, v=v: self._sv_set_visible(n, v.get()))
            mn._vars = getattr(mn, "_vars", []) + [v]
        mn.add_separator()
        mn.add_command(label="모두 보기", command=lambda: self._sv_set_visible(None, True))
        for name in self.P:
            mn.add_command(label=f"{name}만 보기", command=lambda n=name: self._sv_only(n))

    def _sv_set_visible(self, name, on):
        if name is None:
            self.sv_hidden.clear()
        elif on:
            self.sv_hidden.discard(name)
        else:
            self.sv_hidden.add(name)
        self.cfg["survey_hidden"] = sorted(self.sv_hidden)
        S.save(self.cfg)
        self.redraw()

    def _sv_only(self, name):
        self.sv_hidden = {n for n in self.P if n != name}
        self._sv_set_visible(name, True)

    def _survey_click(self, x, y):
        tool = self.sv_tool.get()
        hit = self._sv_hit(x, y)
        if tool == "delete":
            if hit:
                self._sv_delete(hit)
            return
        if hit and not self._sv_start and not self._sv_area0:
            self._sv_select(hit["id"])
            return
        if tool == "select":
            self.sel_sv = None
            self.select(self._hit(x, y))
            self._sv_fill_form()
            self._sv_refresh_list()
            return
        if tool in ("point", "span") and self.P.get(self.sv_purpose.get(), {}).get("area"):
            if self._sv_area0 is None:
                self._sv_area0 = (x, y)
                self.status.config(text="영역의 반대쪽 모서리를 클릭하세요 (Esc 취소)")
                return
            (x0, y0), self._sv_area0 = self._sv_area0, None
            self._snap = None
            self._draw_snap()
            if abs(x - x0) * self.s < 8 or abs(y - y0) * self.s < 8:
                self.status.config(text="영역이 너무 작습니다.")
                return
            self._sv_new_area((min(x0, x), min(y0, y), max(x0, x), max(y0, y)))
            return
        if tool == "point":
            m, t, dxy, p = self._sv_locate(x, y)
            self._sv_new(m, t, None, p, dxy)
            return
        # section: two clicks on one linear member
        if self._sv_start is None:
            m, t, _dxy, p = self._sv_locate(x, y)
            if m is None or m.kind == "column":
                self.status.config(text="검측구간은 보·거더·벽 위에서 시작하세요.")
                return
            self._sv_start = (m, t, p)
            self.select(m)
            self.status.config(text=f"{m.display_name()} #{m.id} 위에서 구간 끝점을 클릭하세요 (Esc 취소)")
            return
        m, t0, p0 = self._sv_start
        self._sv_start = None
        self._snap = None
        _m, t1, _dxy, p1 = self._sv_locate(x, y, only=m)
        if abs(t1 - t0) * m.length_cc < 50:
            self.status.config(text="구간이 너무 짧습니다.")
            self._draw_snap()
            return
        a, b = sorted((t0, t1))
        self._sv_new(m, a, b, ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2))

    def _sv_select(self, sid, center=False):
        if getattr(self, "_sched_on", False):
            self._sched_on = False
            self._show_sv_right()
        if sid != self.sel_sv and not self._sv_guard():
            return
        self.sel_sv = sid
        rec = self._sv_current()
        if rec is None:
            return
        m = self.res.by_id().get(rec.get("member"))
        self.sel = m
        self._show_info(m)
        if center and SV.is_placed(rec):
            x, y = SV.anchor(rec, self.res.by_id())
            W, H = self.cv.winfo_width(), self.cv.winfo_height()
            sx, sy = self.w2s(x, y)
            if not (60 < sx < W - 60 and 60 < sy < H - 60):
                self.ox, self.oy = x - W / 2 / self.s, y + H / 2 / self.s
                self.redraw()
        self._draw_selection()
        self._sv_fill_form()
        if getattr(self, "sv_scroll", None) is not None:
            self.sv_scroll.yview_moveto(0)
        self._sv_refresh_list()

    def _sv_delete(self, rec):
        if rec is None:
            return
        if self._sv_edit is not None and self._sv_edit.get("id") == rec["id"]:
            self._sv_edit = None
        phs = [p for p in rec.get("photos", []) if isinstance(p, str) and os.path.isfile(p)]
        trash = False
        if phs:                                           # (v2.76) 찍은 사진도 같이 삭제 ('_삭제사진' 폴더로)
            a = messagebox.askyesnocancel("검측위치 삭제", f"#{rec.get('no')} 검측위치를 삭제합니다.\n\n사진 {len(phs)}장도 같이 삭제할까요?\n"
                                          "(예 = 사진도 삭제 → 사진 폴더의 '_삭제사진' 으로 옮김 · 아니오 = 기록만)", parent=self.root)
            if a is None:
                return
            trash = bool(a)
        self._push_undo(light=True)
        self.res.surveys = [s for s in self.res.surveys if s["id"] != rec["id"]]
        if self.sel_sv == rec["id"]:
            self.sel_sv = None
        nt = SV.trash_photos(self.cfg, self.project, phs, [p for s in self.res.surveys for p in s.get("photos", [])]) if trash else 0
        self.log(f"검측위치 #{rec['no']} 삭제" + (f" · 사진 {nt}장 → _삭제사진" if nt else ""))
        self._after_edit(select=self.sel)

    # ---------------------------------------------------------------- right panel (form)
    def _build_sv_panel(self, parent):
        box = tk.Frame(parent, bg=SV_BG)
        self.sv_box = box
        head = tk.Frame(box, bg=SV_BG)
        head.pack(fill="x", padx=8, pady=(8, 2))
        tk.Label(head, text="현장조사", bg=SV_BG, font=(TH.FAM, 12, "bold")).pack(side="left")
        self.sv_mode_lbl = tk.Label(head, text="", bg=SV_BG, fg=TH.SEL_INK, font=(TH.FAM, 9, "bold"))
        self.sv_mode_lbl.pack(side="right")
        self.sv_pos_lbl = tk.Label(box, text="", bg=SV_BG, fg=TH.MUTED, font=FONT, justify="left", wraplength=360,
                                   anchor="w")
        self.sv_pos_lbl.pack(fill="x", padx=8)
        # 아래 고정 버튼줄 (위치 삭제 · 편집/저장 · 닫기) — 입력 칸이 길어도 항상 보이게 먼저 아래에 붙임
        self.sv_act = tk.Frame(box, bg=SV_BG)
        self.sv_act.pack(fill="x", side="bottom", padx=8, pady=(4, 8))
        # 입력 칸 — 길어지면 굴려서 (균열·손상 입력 · 추가사항 그림)
        sc = tk.Frame(box, bg=SV_BG)
        sc.pack(fill="both", expand=True, padx=(8, 0), pady=4)
        cvs = tk.Canvas(sc, bg=SV_BG, highlightthickness=0)
        ysb = ttk.Scrollbar(sc, orient="vertical", command=cvs.yview)
        cvs.configure(yscrollcommand=ysb.set)
        ysb.pack(side="right", fill="y")
        cvs.pack(side="left", fill="both", expand=True)
        self.sv_form = tk.Frame(cvs, bg=SV_BG)
        win = cvs.create_window(0, 0, window=self.sv_form, anchor="nw")
        self.sv_form.bind("<Configure>", lambda e: cvs.configure(scrollregion=cvs.bbox("all")))
        cvs.bind("<Configure>", lambda e: cvs.itemconfigure(win, width=e.width - 4))

        def _wheel(e, c=cvs):
            if c.winfo_exists() and c.bbox("all") and c.bbox("all")[3] > c.winfo_height():
                c.yview_scroll(-1 if (getattr(e, "delta", 0) > 0 or getattr(e, "num", 0) == 4) else 1, "units")
        for w_ in (cvs, self.sv_form):
            w_.bind("<Enter>", lambda e, c=cvs: (c.bind_all("<MouseWheel>", _wheel), c.bind_all("<Button-4>", _wheel), c.bind_all("<Button-5>", _wheel)))
            w_.bind("<Leave>", lambda e, c=cvs: (c.unbind_all("<MouseWheel>"), c.unbind_all("<Button-4>"), c.unbind_all("<Button-5>")))
        self.sv_scroll = cvs
        self._sv_edit = None          # working copy while editing
        self._sv_fill_form()
        self._sched_on = False
        self.sched_box = SchedulePanel(parent, self, on_close=lambda: self.toggle_schedule(False))

    # ---- 부재리스트 (right panel, 현장조사 tab)
    def toggle_schedule(self, on=None):
        on = (not self._sched_on) if on is None else on
        if on and self.res is None:
            messagebox.showinfo("부재리스트", "먼저 도면을 분석하거나 DB에서 불러오세요.", parent=self.root)
            return
        if on and not self._sv_guard():
            return
        self._sched_on = on
        if not self._survey_tab():
            self.rb.select(self.tabs["survey"])
            return                        # _tab_changed shows the right panel
        self._show_sv_right()

    def _show_sv_right(self):
        if self._sched_on:
            self.sv_box.pack_forget()
            if not self.sched_box.winfo_ismapped():
                self.sched_box.pack(fill="both", expand=True)
            if self.res is not None and not getattr(self.res, "schedule", None):
                self.res.schedule = []
                a, _u = SC.merge_estimate(self.res.schedule, self.res)
                if a:
                    self.log(f"부재리스트: 도면에서 {a}개 부재 추정")
            self.sched_box.refresh()
        else:
            self.sched_box.pack_forget()
            if not self.sv_box.winfo_ismapped():
                self.sv_box.pack(fill="both", expand=True)
        try:
            self.sched_btn.configure(text="✎\n검측\n입력" if self._sched_on else "📋\n부재\n리스트")
        except tk.TclError:
            pass

    def _sv_open_record(self, sid):
        self.toggle_schedule(False)
        self._sv_select(sid, center=True)

    def _sched_entry(self, rec):
        sch = getattr(self.res, "schedule", None) or []
        k, n = SC.split_name(rec.get("name", ""))
        return SC.find(sch, k, n) if n else None

    def _sv_detail(self):
        if not self._sv_begin_edit():
            return
        e = self._sv_edit
        m = self.res.by_id().get(e.get("member"))

        def save(upd):
            if self._sv_edit is not e:
                return
            e.update(upd)
            r = (upd.get("calc") or {}).get("result")
            self.log(f"검측위치 #{e['no']} 상세입력" + (f" — {r['summary']}" if r else "") + " (저장을 누르면 확정)")
            self._sv_fill_form()
        DetailDialog(self.root, e, m, self._sched_entry(e), save)

    def _pill(self, parent, text, r, cmd=None):
        lb = tk.Label(parent, text=text, bg=SV_BG, fg=TH.MUTED, font=(TH.FAM, 9, "bold"), width=6, anchor="w",
                      height=2, wraplength=48, cursor="hand2" if cmd else "")
        lb.grid(row=r, column=0, sticky="nsew", padx=(0, 4), pady=3)
        if cmd:
            lb.bind("<Button-1>", lambda e: cmd())
        return lb

    def _sv_button(self, parent, text, cmd, dim=False):
        if dim:   # 보기 모드: 연한 칸 + 글자 (누르면 편집 시작)
            return tk.Button(parent, text=text, command=cmd, bg=TH.SOFT, fg=TH.INK, relief="flat",
                             activebackground=TH.SEL_BG, activeforeground=TH.SEL_INK, highlightthickness=1,
                             highlightbackground=TH.LINE, bd=0, font=(TH.FAM, 12), cursor="hand2")
        # 편집 중: 흰 칸 + 파랑 테두리 (값을 누르면 고르기 창)
        return tk.Button(parent, text=text, command=cmd, bg=TH.PANEL, fg=TH.SEL_INK, relief="flat",
                         activebackground=TH.SEL_BG, activeforeground=TH.SEL_INK, highlightthickness=1,
                         highlightbackground=TH.SEL_LINE, bd=0, font=(TH.FAM, 12), cursor="hand2")

    def _sv_rec(self):
        """Record shown in the form: the edit buffer while editing, else the stored record."""
        return self._sv_edit if self._sv_edit is not None else self._sv_current()

    def _sv_equip_view(self, f, rec, r):
        """장비조사 기록 보기 (PC): 시험 | 번호 | 값 | 사진 — 입력 · 촬영은 어플에서"""
        eq = (rec.get("fields") or {}).get("eq") or {}
        box = tk.Frame(f, bg="#fef2f2", padx=6, pady=4)
        box.grid(row=r, column=0, columnspan=4, sticky="ew", pady=(4, 4))
        tk.Label(box, text="장비조사 (어플에서 등록 · 입력 · 촬영)", bg="#fef2f2", fg="#b91c1c",
                 font=(TH.FAM, 9, "bold")).grid(row=0, column=0, columnspan=4, sticky="w")
        k = 1
        for c, t, fs in SV.EQUIP_TYPES:
            e = eq.get(c) if isinstance(eq, dict) else None
            if not isinstance(e, dict) or not e.get("no"):
                continue
            v = e.get("v") or {}
            vs = " / ".join(f"{lab} {v[key]}{u}" for key, lab, u in fs if v.get(key) not in (None, ""))
            if c in ("DS", "RC"):                          # (v2.78) 부재검측 · 철근탐사 = 기록의 부재명 · 치수 · 철근 포함
                one = dict(rec, fields={"eq": {c: e}})
                sm = SV.eq_summary(one)
                vs = sm.split(" ", 1)[1] if " " in sm else ""
            if v.get("memo"):
                vs = (vs + "  · " if vs else "") + str(v["memo"])
            tk.Label(box, text=f"{SV.eq_mark(c)}-{SV.eq_no_txt(e['no'])}", bg="#fef2f2", fg="#dc2626",
                     font=(TH.FAM, 10, "bold")).grid(row=k, column=0, sticky="w", padx=(0, 6))
            tk.Label(box, text=t, bg="#fef2f2", font=(TH.FAM, 9)).grid(row=k, column=1, sticky="w")
            tk.Label(box, text=vs or "-", bg="#fef2f2", font=(TH.FAM, 9), wraplength=220, justify="left").grid(
                row=k, column=2, sticky="w", padx=6)
            tk.Label(box, text=f"사진 {len(e.get('ph') or [])}", bg="#fef2f2", fg="#64748b",
                     font=(TH.FAM, 9)).grid(row=k, column=3, sticky="e")
            k += 1
        if k == 1:
            tk.Label(box, text="등록한 시험이 없습니다", bg="#fef2f2", fg="#64748b", font=(TH.FAM, 9)).grid(
                row=1, column=0, columnspan=4, sticky="w")
        return r + 1

    def _sv_fill_form(self):
        f = getattr(self, "sv_form", None)
        if f is None:
            return
        for w in f.winfo_children():
            w.destroy()
        act = getattr(self, "sv_act", None)
        if act is not None:
            for w in act.winfo_children():
                w.destroy()
        rec = self._sv_rec()
        f.columnconfigure(1, weight=1)
        f.columnconfigure(3, weight=1)
        editing = self._sv_edit is not None
        self.sv_mode_lbl.config(text="✎ 편집 중 — 저장을 누르세요" if editing else "")
        if rec is None:
            self.sv_pos_lbl.config(text="")
            tk.Label(f, bg=SV_BG, fg="#555", font=(TH.FAM, 10), justify="left",
                     text="도면에서 검측위치를 클릭하면\n여기에 조사 내용을 입력합니다.\n\n"
                          "· 검측점: 부재 위 한 번 클릭\n· 검측구간: 같은 부재 위 두 번 클릭\n"
                          "· 번호 원을 클릭하면 선택, 끌면 위치 이동\n"
                          "· 항목(번호·부재명·치수…)을 누르면 선택 목록이 열립니다").grid(row=0, column=0, sticky="w",
                                                                         pady=20)
            return
        byid = self.res.by_id()
        m = byid.get(rec.get("member"))
        P = self.P.get(rec["purpose"], SV.DEFAULT_PURPOSES["부재검측"])
        ent = self._sched_entry(rec)
        self.sv_pos_lbl.config(text=SV.position_text(rec, byid) + ("\n" + SV.drawing_text(rec, byid)
                                                                   if SV.drawing_text(rec, byid) else "")
                               + (f"\n부재일람 {SC.full_name(ent)}: {SC.design_text(ent)}" if ent else ""))
        r = 0

        def val_btn(key, row, col=1, span=3, field=False, choices=None):
            v = (rec.get("fields", {}) if field else rec).get(key, "")
            unit = SV.FIELD_UNIT.get(key, "")
            txt = f"{v}{unit if v and unit else ''}" if str(v) else "선택"
            b = self._sv_button(f, txt, lambda: self._sv_pick(key, field, choices), dim=not editing)
            b.grid(row=row, column=col, columnspan=span, sticky="nsew", pady=3)
            return b

        self._pill(f, "번호", r, lambda: self._sv_pick("no"))
        val_btn("no", r)
        r += 1
        area = bool(P.get("area"))
        nch = SV.AREA_NAMES if area else None
        if P.get("exist") and not area and not P.get("crack"):          # 부재유무는 부재명 위 (어플과 같게)
            self._pill(f, "부재\n유무", r, lambda: self._sv_pick("exist"))
            val_btn("exist", r)
            r += 1
        if not P.get("photo_only") and not P.get("equip"):                 # 전경사진 · 장비조사는 부재명 없음
            self._pill(f, "구역명" if area else "부재명", r, lambda: self._sv_pick("name", choices=nch))
            val_btn("name", r, choices=nch)
            r += 1
        self._pill(f, "용도", r, lambda: self._sv_pick("purpose", choices=list(self.P)))
        val_btn("purpose", r, choices=list(self.P))
        r += 1
        insp = [self.cfg["inspector"]] if self.cfg.get("inspector") else []
        self._pill(f, "검토자", r, lambda: self._sv_pick("inspector", choices=insp))
        val_btn("inspector", r, choices=insp)
        r += 1
        calc = (rec.get("calc") or {}).get("result")
        it = "INPUT" + (f"\n{'✔' if calc.get('ok') else '✘'} {calc.get('summary', '')}" if calc else
                        "\n상세 입력 · 휨/전단 검토")
        ib = tk.Button(f, text=it, bg="white", fg=("#16a34a" if calc and calc.get("ok") else
                                                  "#dc2626" if calc else "#111"),
                       font=(TH.FAM, 13 if not calc else 11, "bold"), relief="flat", height=2,
                       cursor="hand2", command=self._sv_detail)
        if not area and not P.get("crack") and not P.get("photo_only") and not P.get("equip"):
            ib.grid(row=r, column=0, columnspan=4, sticky="nsew", pady=4)
            r += 1
        if P.get("size"):
            self._pill(f, "치수", r, lambda: self._sv_pick("size_b"))
            val_btn("size_b", r, 1, 1)
            tk.Label(f, text="X", bg=SV_BG, font=(TH.FAM, 12)).grid(row=r, column=2, padx=4)
            val_btn("size_h", r, 3, 1)
            r += 1
        if P.get("length"):
            self._pill(f, "길이", r, lambda: self._sv_pick("length"))
            val_btn("length", r)
            r += 1
        if P.get("rebar"):
            self._pill(f, "철근", r, self._sv_rebar)
            self._sv_button(f, "입력됨." if SV.rebar_filled(rec) else "선택", self._sv_rebar, dim=not editing).grid(
                row=r, column=1, columnspan=3, sticky="nsew", pady=3)
            r += 1
        if P.get("exist") and (area or P.get("crack")):
            self._pill(f, "부재\n유무", r, lambda: self._sv_pick("exist"))
            val_btn("exist", r)
            r += 1
        if P.get("crack"):                                   # 균열·손상 = 어플과 같은 입력 (crack_form.py)
            from cad_analysis.survey import crack_form as CF
            r = CF.build(self, f, rec, editing, r)
        if P.get("equip"):                                   # (v2.75) 장비조사 — 어플에서 입력한 시험 · 번호 · 값 · 사진 수
            r = self._sv_equip_view(f, rec, r)
        for key, lab, unit, choices in ([] if P.get("crack") else P.get("fields", [])):
            self._pill(f, lab, r, lambda k=key, c=choices: self._sv_pick(k, True, c))
            v = rec.get("fields", {}).get(key, "")
            b = self._sv_button(f, f"{v}{unit if v and unit else ''}" if v else "선택",
                                lambda k=key, c=choices: self._sv_pick(k, True, c), dim=not editing)
            b.grid(row=r, column=1, columnspan=3, sticky="nsew", pady=3)
            r += 1
        if area:
            lt = SV.load_text(rec.get("fields")) or "용도·마감·천장을 고르면 하중 참고값이 나옵니다"
            tk.Label(f, text=f"하중 참고  ·  면적 {SV.area_m2(rec):.1f} m²\n{lt}\n"
                             "활하중 = KDS 41 12 00 표 3.2-1 · 마감·천장 = 일반 단위중량 참고값",
                     bg="#ecfdf5", fg="#0f766e", font=(TH.FAM, 9, "bold"), justify="left", anchor="w",
                     padx=8, pady=6, wraplength=360).grid(row=r, column=0, columnspan=4, sticky="ew", pady=(6, 2))
            r += 1
        n_ph = len(rec.get("photos", []))
        pb = self._sv_button(f, (f"사진등록 ({n_ph})" if n_ph else "사진등록") + "   ⇩ 끌어다 놓기", self._sv_photos)
        pb.grid(row=r, column=0, columnspan=4, sticky="nsew", pady=(8, 3))
        SU.add_drop(pb, self._sv_drop_photos)
        r += 1
        from cad_analysis.survey import crack_form as CF
        if not (P.get("crack") and (rec.get("fields") or {}).get("prev_key")):
            r = CF.photos_view(self, f, rec, r)               # 사진 작게 (누르면 크게) — 전차검측처럼 입력창에서 바로 보기
        memo = rec.get("memo", "")
        nn = len(rec["notes"]) if isinstance(rec.get("notes"), list) else (1 if memo else 0)
        self._sv_button(f, "추가사항" + (f" ({nn})" if nn else ""), self._sv_memo).grid(
            row=r, column=0, columnspan=4, sticky="nsew", pady=3)
        r += 1
        from cad_analysis.survey import crack_form as CF
        r = CF.notes_view(self, f, rec, r)                  # 어플에서 타이핑 · 스케치한 것
        dr = tk.Frame(f, bg=SV_BG)
        dr.grid(row=r, column=0, columnspan=4, sticky="ew", pady=(8, 0))
        tk.Label(dr, text="조사일", bg=SV_BG, font=FONT).pack(side="left")
        tk.Button(dr, text=rec.get("date", "") or "-", relief="flat", bg="white",
                  command=lambda: self._sv_pick("date", choices=[SV.date.today().isoformat()])).pack(side="left", padx=4)
        r += 1
        if act is not None:
            bf = act
        else:
            bf = tk.Frame(f, bg=SV_BG)
            bf.grid(row=r, column=0, columnspan=4, sticky="ew", pady=(10, 0))
        ttk.Button(bf, text="위치 삭제", style="Danger.TButton", command=lambda: self._sv_delete(self._sv_current())).pack(side="left")
        ttk.Button(bf, text="닫기", command=self._sv_close).pack(side="right", padx=(6, 0))
        if editing:
            tk.Button(bf, text="💾 저장", bg=TH.ACCENT, fg="white", activebackground=TH.ACCENT_D, activeforeground="white", relief="flat", font=(TH.FAM, 11, "bold"),
                      padx=14, command=self._sv_save_edit).pack(side="right")
            ttk.Button(bf, text="취소", command=self._sv_cancel_edit).pack(side="right", padx=6)
        else:
            tk.Button(bf, text="✎ 편집", bg=SV_BLUE, fg="white", activebackground=SV_BLUE_D, activeforeground="white", relief="flat", font=(TH.FAM, 11, "bold"),
                      padx=14, command=self._sv_begin_edit).pack(side="right")

    # ---- edit buffer
    def _sv_begin_edit(self):
        rec = self._sv_current()
        if rec is None:
            return False
        if self._sv_edit is None or self._sv_edit.get("id") != rec["id"]:
            self._sv_edit = copy.deepcopy(rec)
        self._sv_fill_form()
        return True

    def _sv_save_edit(self):
        e = self._sv_edit
        if e is None:
            return
        self._push_undo(light=True)
        e["updated"] = SV.now_iso()
        if not e.get("inspector"):
            e["inspector"] = self.cfg.get("inspector", "")
        for i, s in enumerate(self.res.surveys):
            if s["id"] == e["id"]:
                self.res.surveys[i] = e
        self._sv_edit = None
        self._set_dirty(True)
        self.log(f"검측위치 #{e['no']} 저장 — {SV.summary(e, self.P) or '-'}")
        if not hasattr(self.res, "schedule") or self.res.schedule is None:
            self.res.schedule = []
        ne = SC.ensure_from_record(self.res.schedule, e)
        if ne:
            self.log(f"부재리스트에 {SC.full_name(ne)} 추가 (검측 부재명)")
        if self.sched_box.winfo_ismapped():
            self.sched_box.refresh()
        self.redraw()
        self._sv_fill_form()
        self._sv_refresh_list(keep_sel=True)
        self._show_info(self.sel)

    def _sv_close(self):
        """입력 창 닫기 — 선택 풀기 (편집 중이면 저장할지 물어봄)"""
        if not self._sv_guard():
            return
        self.sel_sv = None
        self._sv_fill_form()
        self.redraw()

    def _sv_cancel_edit(self):
        self._sv_edit = None
        self._sv_fill_form()

    def _sv_guard(self):
        """Unsaved edit buffer → ask before leaving it. Returns False if the user cancels."""
        if self._sv_edit is None:
            return True
        cur = self._sv_current()
        if cur is not None and cur == self._sv_edit:
            self._sv_edit = None
            return True
        r = messagebox.askyesnocancel("현장조사", f"#{self._sv_edit['no']} 편집 내용을 저장할까요?", parent=self.root)
        if r is None:
            return False
        if r:
            self._sv_save_edit()
        else:
            self._sv_edit = None
        return True

    def _sv_pick(self, key, field=False, choices=None):
        if not self._sv_begin_edit():
            return
        e = self._sv_edit
        m = self.res.by_id().get(e.get("member"))
        P = self.P.get(e["purpose"], {})
        unit = SV.FIELD_UNIT.get(key, "")
        title = SV.FIELD_LABEL.get(key, key)
        if field:
            for k, lab, u, ch in P.get("fields", []):
                if k == key:
                    title, unit, choices = lab, u, choices or ch
        others = [s for s in self.res.surveys if s["id"] != e["id"]]
        groups = SV.pick_groups(key, m, others, self.cfg, choices, field)
        if key == "name" and getattr(self.res, "schedule", None):
            names = SC.names_for_pick(self.res.schedule, m.kind if m is not None else None)
            groups.insert(1 if groups and groups[0][0] == "도면값" else 0, ("부재리스트", names[:60], False))
        cur = str((e.get("fields", {}) if field else e).get(key, ""))
        pkey = f"{e['purpose']}.{key}" if field else key

        def done(v):
            if key == "no":
                if not v.strip().isdigit():
                    return
                v = int(v)
            if field:
                e.setdefault("fields", {})[key] = v
            else:
                e[key] = v
            self._sv_fill_form()
            if key == "size_b" and P.get("size") and not e.get("size_h"):
                self.root.after(50, lambda: self._sv_pick("size_h"))

        def add(v):
            SV.add_pick(self.cfg, pkey, v)
            S.save(self.cfg)

        def rem(v):
            SV.remove_pick(self.cfg, pkey, v)
            S.save(self.cfg)
        if key in ("purpose",):
            add = rem = None
        groups = SV.pick_groups(pkey if field else key, m, others, self.cfg, choices, field) if field else groups
        if field:     # recent values for custom fields are stored under the plain key
            rec_vals = SV.recent_values([s for s in others if s["purpose"] == e["purpose"]], key, True)
            groups = [g for g in groups if g[0] != "최근 입력"]
            if rec_vals:
                groups.insert(0, ("최근 입력", rec_vals, False))
        SU.PickDialog(self.root, title, groups, cur, done, add, rem, unit=unit)

    def _sv_rebar(self):
        if not self._sv_begin_edit():
            return
        e = self._sv_edit
        m = self.res.by_id().get(e.get("member"))
        rows, cols = SV.rebar_layout(m.kind if m else "beam")

        def save(d):
            e["rebar"] = d
            self._sv_fill_form()
        SU.RebarDialog(self.root, f"#{e['no']} {e.get('name', '')}", rows, cols, e.get("rebar", {}), save)

    def _sv_photo_add(self, files):
        e = self._sv_rec()
        folder = SV.photo_folder(self.cfg, self.project, self.db_name or "미저장")
        if not e:
            return SU.copy_photos(files, folder)
        folder = SV.purpose_folder(folder, e.get("purpose"))          # 검측 용도별 폴더
        code = SV.purpose_code(e.get("purpose"), self.P)
        if e.get("label") and self.P.get(e.get("purpose"), {}).get("crack"):       # crack_CR1_01
            return SU.copy_photos(files, folder, namer=lambda f: "crack_" + SV.safe_part(e["label"]))
        return SU.copy_photos(files, folder, namer=lambda f: SV.photo_base(
            self.project or "프로젝트", self.db_name or "도면", SV.photo_date(f), e.get("no"), code))

    def _sv_drop_photos(self, files):
        if not self._sv_begin_edit():
            return
        new = self._sv_photo_add(files)
        added = 0
        for p in new:
            if p not in self._sv_edit["photos"]:
                self._sv_edit["photos"].append(p)
                added += 1
        self.status.config(text=f"사진 {added}장 추가 — 저장을 누르세요" if added else "추가할 사진(이미지 파일)이 없습니다")
        self._sv_fill_form()

    def _sv_photos(self):
        if not self._sv_begin_edit():
            return
        e = self._sv_edit

        def save(ps):
            e["photos"] = ps
            self._sv_fill_form()
        SU.PhotoDialog(self.root, f"사진 — #{e['no']} {e.get('name', '')}", e.get("photos", []), save,
                       self._sv_photo_add)

    def _sv_memo(self):
        if not self._sv_begin_edit():
            return
        e = self._sv_edit

        def save(t):
            e["memo"] = t
            if isinstance(e.get("notes"), list):            # 어플 추가사항(글·스케치·촬영본) — 글만 바꾸고 그림은 그대로
                e["notes"] = [n for n in e["notes"] if n.get("t") in ("sketch", "photo")] + ([{"t": "text", "text": t}] if t.strip() else [])
            self._sv_fill_form()
        SV.MemoDialog(self.root, e, save)

    # kept for compatibility with older calls
    def _sv_set(self, key, val):
        if self._sv_begin_edit():
            self._sv_edit[key] = val

    def _sv_set_field(self, key, val):
        if self._sv_begin_edit():
            self._sv_edit.setdefault("fields", {})[key] = val

    def _sv_add_purpose(self):
        def save(name, fields, **flags):
            if name in self.P:
                messagebox.showinfo("용도 추가", "이미 있는 용도입니다.", parent=self.root)
                return
            SV.add_purpose(self.cfg, name, fields, **flags)
            S.save(self.cfg)
            self.P = SV.purposes(self.cfg)
            self.sv_purpose_cb["values"] = list(self.P)
            self.sv_purpose.set(name)
            self._sv_build_filters()
            self._sv_fill_form()
            self.log(f"용도 추가: {name}")
        SV.PurposeDialog(self.root, save)

    # ---------------------------------------------------------------- bottom strip (pager + list)
    def _build_sv_strip(self, parent):
        st = ttk.Frame(parent)
        self.sv_strip = st
        pg = ttk.Frame(st)
        pg.pack(fill="x", pady=(2, 2))
        ttk.Button(pg, text="‹", width=3, command=lambda: self._sv_page(-1)).pack(side="left", padx=(4, 0))
        self.sv_page_lbl = ttk.Label(pg, text="-/-", width=7, anchor="center")
        self.sv_page_lbl.pack(side="left")
        ttk.Button(pg, text="›", width=3, command=lambda: self._sv_page(1)).pack(side="left")
        self.sv_floor_btn = tk.Button(pg, text="(저장 안 됨)", bg=SV_BLUE, fg="white", relief="flat",
                                      font=(TH.FAM, 11, "bold"), width=22, command=self._sv_floor_rename)
        self.sv_floor_btn.pack(side="left", padx=12)
        self.sv_proj_lbl = ttk.Label(pg, text="", foreground="#666")
        self.sv_proj_lbl.pack(side="left")
        self.sv_insp = tk.StringVar(value=self.cfg.get("inspector", ""))
        ie = ttk.Entry(pg, textvariable=self.sv_insp, width=10, font=(TH.FAM, 11))
        ie.pack(side="right", padx=(0, 6))
        ttk.Label(pg, text="👤 검토자").pack(side="right", padx=(10, 2))

        def _insp(*_):
            self.cfg["inspector"] = self.sv_insp.get().strip()
            S.save(self.cfg)
        self.sv_insp.trace_add("write", _insp)
        tk.Button(pg, text="도면LIST", bg=SV_BLUE, fg="white", relief="flat", font=(TH.FAM, 11),
                  width=10, command=self._sv_sheet_list).pack(side="right", padx=4)
        lf = ttk.Frame(st)
        lf.pack(fill="x")
        top = ttk.Frame(lf)
        top.pack(fill="x")
        ttk.Label(top, text="조사 목록", font=(TH.FAM, 10, "bold")).pack(side="left", padx=(4, 8))
        self.sv_count = ttk.Label(top, text="", foreground="#b91c1c")
        self.sv_count.pack(side="left", padx=(0, 6))
        self.sv_filters = ttk.Frame(top)
        self.sv_filters.pack(side="left")
        self.sv_filter = tk.StringVar(value="전체")
        self._sv_build_filters()
        cols = ("no", "purpose", "name", "summary", "ph")
        self.sv_tv = ttk.Treeview(lf, columns=cols, show="headings", height=5, selectmode="browse")
        for c, t, w in (("no", "번호", 50), ("purpose", "용도", 80), ("name", "부재명", 110),
                        ("summary", "내용", 360), ("ph", "사진", 45)):
            self.sv_tv.heading(c, text=t)
            self.sv_tv.column(c, width=w, anchor="center" if c in ("no", "ph") else "w")
        self.sv_tv.pack(fill="x", padx=4, pady=(2, 4))
        self.sv_tv.bind("<<TreeviewSelect>>", self._sv_list_pick)

    def _sv_build_filters(self):
        for w in self.sv_filters.winfo_children():
            w.destroy()
        for name in ["전체"] + list(self.P):
            col = self.P.get(name, {}).get("color", "#475569")
            on = self.sv_filter.get() == name
            tk.Button(self.sv_filters, text=name, relief="flat", font=(TH.FAM, 10),
                      bg=col if on else SV_BLUE, fg="white", padx=8,
                      command=lambda n=name: (self.sv_filter.set(n), self._sv_build_filters(),
                                              self._sv_refresh_list())).pack(side="left", padx=2)
        tk.Button(self.sv_filters, text="＋ 용도 추가", relief="flat", font=(TH.FAM, 10), bg=TH.NAVY_L,
                  fg="white", padx=8, command=self._sv_add_purpose).pack(side="left", padx=(8, 2))

    def _sv_refresh_list(self, keep_sel=False):
        if not hasattr(self, "sv_tv"):
            return
        tv = self.sv_tv
        tv.delete(*tv.get_children())
        if not self.res:
            self.sv_count.config(text="")
            return
        flt = self.sv_filter.get()
        recs = [r for r in self.res.surveys if flt == "전체" or r["purpose"] == flt]
        self.sv_count.config(text=f"{len(recs)}건")
        SV.P_CACHE = self.P
        cols = SV.list_columns(flt, self.P)
        if tuple(tv["columns"]) != tuple(c[0] for c in cols):
            tv["columns"] = [c[0] for c in cols]
            for key, title, w in cols:
                tv.heading(key, text=title)
                tv.column(key, width=w, anchor="center" if w <= 70 else "w", stretch=key in ("summary", "rebar"))
        for r in sorted(recs, key=lambda r: r["no"]):
            tv.insert("", "end", iid=str(r["id"]), values=[SV.list_value(r, c[0]) for c in cols])
        if self.sel_sv is not None and tv.exists(str(self.sel_sv)):
            self._sv_list_lock = True
            tv.selection_set(str(self.sel_sv))
            tv.see(str(self.sel_sv))
            self._sv_list_lock = False

    def _sv_list_pick(self, _e=None):
        if getattr(self, "_sv_list_lock", False):
            return
        s = self.sv_tv.selection()
        if s and int(s[0]) != self.sel_sv:
            self._sv_select(int(s[0]), center=True)

    def _sv_refresh_pager(self):
        if not hasattr(self, "sv_page_lbl"):
            return
        if self.db_id is None:
            self.sv_page_lbl.config(text="-/-")
            self.sv_floor_btn.config(text=self.db_name or "(저장 안 됨)")
            self.sv_proj_lbl.config(text=self.project or "")
            return
        sheets = db.project_sheets(self.project)
        ids = [i for i, _ in sheets]
        k = ids.index(self.db_id) + 1 if self.db_id in ids else 0
        self.sv_page_lbl.config(text=f"{k}/{len(ids)}")
        self.sv_floor_btn.config(text=self.db_name or "-")
        self.sv_proj_lbl.config(text=self.project or "(프로젝트 없음)")

    def _sv_page(self, d):
        if self.db_id is None:
            messagebox.showinfo("도면 이동", "먼저 DB에 저장하세요. (같은 프로젝트로 저장된 도면끼리 넘겨 봅니다)",
                                parent=self.root)
            return
        ids = [i for i, _ in db.project_sheets(self.project)]
        if self.db_id not in ids:
            return
        j = ids.index(self.db_id) + d
        if not (0 <= j < len(ids)) or not self._confirm_discard():
            return
        self._open_db_id(ids[j])

    def _sv_floor_rename(self):
        new = simpledialog.askstring("도면(층) 이름", "도면(층) 이름:", initialvalue=self.db_name, parent=self.root)
        if not new:
            return
        self.db_name = new.strip()
        if self.db_id is not None:
            db.rename(self.db_id, self.db_name)
        self._set_dirty(self.dirty)
        self._sv_refresh_pager()

    def _sv_sheet_list(self):
        if self.busy or not self._confirm_discard():
            return
        DbDialog(self.root, self._open_db_id, project=self.project if self.db_id is not None else None)

    # ---------------------------------------------------------------- 휴대폰·패드 연동
    def _mobile_ready(self):
        if not self.res or self.db_id is None:
            messagebox.showinfo("모바일", "먼저 DB에 저장하세요.\n(같은 프로젝트로 저장된 도면이 모두 휴대폰으로 갑니다)",
                                parent=self.root)
            return False
        if not self._confirm_discard():
            return False
        if self.dirty:
            return False
        return True

    def mobile_export(self):
        if not self._mobile_ready():
            return
        from cad_analysis.link import sync
        n = len(db.project_sheets(self.project))
        fname = f"{self.project or '현장조사'}_현장조사.strsv"
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".strsv", initialfile=fname,
                                            filetypes=[("현장조사 파일", "*.strsv")],
                                            title=f"모바일로 내보내기 — 도면 {n}장")
        if not path:
            return
        try:
            rep = sync.export_package(path, self.project, self.cfg, log=self.log)
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("모바일로 내보내기", str(e), parent=self.root)
            return
        messagebox.showinfo("모바일로 내보내기",
                            f"도면 {rep['sheets']}장 · 검측위치 {rep['records']}개 · 사진 {rep['photos']}장\n\n{path}\n\n"
                            "이 파일을 휴대폰/패드로 옮겨(카카오톡·메일·드라이브·USB) 현장조사 앱에서 여세요.",
                            parent=self.root)

    def originals_import(self, paths=None):
        """원본 사진 불러오기 — 어플 '📷 원본 사진 따로 내보내기' 파일(.strsv, 여러 개) 또는 어플 사진 폴더 → PC 사진을 원본으로"""
        from cad_analysis.link import sync
        if not paths:
            paths = list(filedialog.askopenfilenames(parent=self.root, title="원본 사진 파일 (어플 '원본 사진 따로 내보내기')",
                                                     filetypes=[("원본 사진 파일", "*.strsv"), ("모든 파일", "*.*")]))
            if not paths:
                if not messagebox.askyesno("원본 사진 불러오기", "파일을 고르지 않았습니다.\n어플의 'StrCAD/사진' 폴더를 통째로 옮겼으면 그 폴더를 고를까요?",
                                           parent=self.root):
                    return
                d = filedialog.askdirectory(parent=self.root, title="원본 사진 폴더")
                if not d:
                    return
                paths = [d]
        bad = [p for p in paths if os.path.isfile(p) and not sync.is_originals_package(p)]
        if bad:
            messagebox.showinfo("원본 사진 불러오기", "원본 사진 파일이 아닙니다 (조사 파일은 '어플 자료 불러오기'로):\n" +
                                "\n".join(os.path.basename(p) for p in bad), parent=self.root)
            paths = [p for p in paths if p not in bad]
            if not paths:
                return
        proj = self.project or getattr(self, "bd_project", None)

        def work():
            return sync.import_originals(paths, self.cfg, project=proj, log=lambda m: self.root.after(0, self.log, m))

        def done(r):
            if isinstance(getattr(self, "_photo_cache", None), dict):
                self._photo_cache.clear()
            self.redraw()
            messagebox.showinfo("원본 사진 불러오기", f"원본으로 바꾼 사진 {r['ok']}장" +
                                (f"\n연결 못 한 사진 {r['loose']}장 → 사진 폴더 '_원본(미연결)'" if r["loose"] else "") +
                                "\n\n이제 PC에서 사진을 열면 원본이 보입니다.", parent=self.root)
        self._run_bg(work, done, f"원본 사진 불러오는 중… (파일 {len(paths)}개)")

    def mobile_import(self, path=None, confirmed=False):
        if not confirmed and not self._confirm_discard():
            return
        from cad_analysis.link import sync
        path = path or filedialog.askopenfilename(parent=self.root, title="모바일 DB 가져오기",
                                                  filetypes=[("현장조사 파일", "*.strsv"), ("모든 파일", "*.*")])
        if not path:
            return
        if sync.is_originals_package(path):                  # 어플 '원본 사진 따로 내보내기' 파일 → 원본 사진 불러오기
            return self.originals_import([path])
        try:
            rep = sync.import_package(path, self.cfg, log=self.log, **self._import_opts())
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("모바일 DB 가져오기", str(e), parent=self.root)
            return
        self._after_mobile_import(rep)
        aids = rep.get("aids") or []
        if aids and self.db_id not in aids:                  # 가져온 도면을 바로 열기
            try:
                self._open_db_id(aids[0])
                self.fit()
            except Exception as e:  # noqa: BLE001
                self.log(f"가져온 도면 열기 실패: {e}")
        messagebox.showinfo("모바일 DB 가져오기",
                            f"추가 {rep['added']} · 수정 {rep['updated']} · 삭제 {rep['deleted']} · 그대로 {rep['kept']}\n"
                            f"사진 {rep['photos']}장" + (f"\n번호 겹침으로 바뀐 번호 {rep['renumbered']}건 (추가사항에 기록)"
                                                       if rep["renumbered"] else "")
                            + (f"\n휴대폰에서 새로 만든 도면 {rep['new_sheets']}장 추가" + (" (나머지는 DB에서 불러오기)" if len(aids) > 1 else "")
                               if rep.get("new_sheets") else "")
                            + (f"\n스케치 {rep['sketches']}건" if rep.get("sketches") else "")
                            + (f"\n\nPC DB에 없는 도면: {', '.join(rep['missing'])}" if rep["missing"] else ""),
                            parent=self.root)

    def _import_opts(self):
        """모바일 가져오기 설정 — BDOI 는 지금 프로젝트로 넣고 새 도면에 종류·층 표시 (survey/bdoi_app.py 에서 바꿈)"""
        return {}

    def _after_mobile_import(self, rep):
        S.save(self.cfg)
        self.P = SV.purposes(self.cfg)
        if hasattr(self, "sv_purpose_cb"):
            self.sv_purpose_cb["values"] = list(self.P)
            self._sv_build_filters()
        if self.db_id is not None and not self.dirty:
            keep = (self.s, self.ox, self.oy)
            self._open_db_id(self.db_id)
            self.s, self.ox, self.oy = keep
            self.redraw()

    def mobile_wifi(self):
        from cad_analysis.link import sync
        if getattr(self, "_link", None):
            self._link.stop()
            self._link = None
            self.wifi_btn.config(text="📶\nWi-Fi\n연결")
            self.log("Wi-Fi 연결 종료")
            return
        if not os.path.isdir(sync.MOBILE_DIR):
            messagebox.showerror("Wi-Fi 연결", f"모바일 앱 폴더가 없습니다:\n{sync.MOBILE_DIR}", parent=self.root)
            return
        link = sync.LinkServer(self.cfg, port=int(self.cfg.get("link_port", 8765)), log=self.log,
                               on_imported=lambda rep: self.q.put(("call", lambda: (
                                   self._after_mobile_import(rep),
                                   self.log(f"휴대폰에서 받음: 추가 {rep['added']}, 수정 {rep['updated']}, "
                                            f"삭제 {rep['deleted']}, 사진 {rep['photos']}")))))
        try:
            url = link.start()
        except OSError as e:
            messagebox.showerror("Wi-Fi 연결", f"포트를 열 수 없습니다: {e}", parent=self.root)
            return
        self._link = link
        self.wifi_btn.config(text="📶\n연결 중\n(끄기)")
        self.log(f"Wi-Fi 연결: 휴대폰 브라우저에서 {url} 접속")
        TextWindow(self.root, "휴대폰 연결 (같은 Wi-Fi)",
                   f"휴대폰·패드 브라우저 주소창에 입력하세요:\n\n    {url}\n\n"
                   "· 앱 화면의 'PC에서 받기' → 이 PC에 저장된 프로젝트를 바로 엽니다.\n"
                   "· 조사 후 메뉴 › 'PC로 보내기' → 이 PC의 DB에 바로 합쳐집니다.\n"
                   "· 현장(인터넷 없음)에서 쓰려면 앱을 https 주소(예: GitHub Pages)에 올려 홈 화면에 설치하고,\n"
                   "  파일(.strsv)로 주고받으세요. (README 참고)\n\n"
                   "Windows 방화벽이 묻으면 '개인 네트워크' 허용을 눌러 주세요.", "620x330")

    # ---------------------------------------------------------------- 검토자 협업 (StrCAD 협업 서버)
    def collab_dialog(self):
        """이 PC에서 협업 서버 열기 · 서버 프로젝트를 PC DB로 가져오기 · PC 프로젝트를 서버에 올리기."""
        import json as _json
        import tempfile
        import urllib.request
        import urllib.parse
        from cad_analysis.link import collab as CB, sync
        w = tk.Toplevel(self.root)
        w.title("검토자 협업 — StrCAD 협업 서버")
        w.geometry("720x640")
        w.transient(self.root)
        st = {"token": self.cfg.get("collab_token", ""), "projects": []}
        # --- 서버 열기
        f1 = ttk.LabelFrame(w, text=" ① 이 PC를 협업 서버로 (회사 PC·서버에서 켜 두기) ", padding=8)
        f1.pack(fill="x", padx=10, pady=(10, 6))
        r = ttk.Frame(f1)
        r.pack(fill="x")
        ttk.Label(r, text="포트").pack(side="left")
        port = tk.StringVar(value=str(self.cfg.get("collab_port", 8780)))
        ttk.Entry(r, textvariable=port, width=7).pack(side="left", padx=4)
        ttk.Label(r, text="데이터 폴더").pack(side="left", padx=(10, 0))
        ddir = tk.StringVar(value=self.cfg.get("collab_dir") or os.path.join(os.path.expanduser("~"), ".strcad", "collab"))
        ttk.Entry(r, textvariable=ddir, width=34).pack(side="left", padx=4, fill="x", expand=True)
        ttk.Button(r, text="…", width=3, command=lambda: ddir.set(filedialog.askdirectory(parent=w) or ddir.get())).pack(side="left")
        info = tk.Text(f1, height=8, wrap="word", font=(TH.FAM, 9), relief="flat", background=TH.SOFT)
        btn = ttk.Button(f1, text="")

        def show():
            info.config(state="normal")
            info.delete("1.0", "end")
            srv = getattr(self, "_collab", None)
            if srv:
                info.insert("end", "● 서버 켜짐\n")
                for u in srv.urls():
                    info.insert("end", f"   주소: {u}\n")
                info.insert("end", f"   팀 코드: {srv.team_code}   (가입할 때 필요 · 처음 가입한 사람이 관리자)\n"
                            "   휴대폰: 앱 › 메뉴 › 👥 협업 › 위 주소 입력 → 가입/로그인\n"
                            "   현장(모바일 데이터)에서: 이 PC에서  cloudflared tunnel --url http://localhost:" + str(srv.port) +
                            "  → 나오는 https://….trycloudflare.com 주소를 앱에 입력 (README 참고)\n"
                            "   ※ 이 창·프로그램을 닫으면 서버도 꺼집니다. 계속 켜 두려면 collab_server.py 로 실행")
                btn.config(text="서버 끄기")
            else:
                info.insert("end", "○ 꺼져 있음 — [서버 켜기]를 누르면 같은 Wi-Fi·사내망 휴대폰이 접속할 수 있습니다.\n"
                            "   데이터(계정·기록·사진)는 위 데이터 폴더에 저장됩니다.")
                btn.config(text="서버 켜기")
            info.config(state="disabled")

        def toggle():
            srv = getattr(self, "_collab", None)
            if srv:
                srv.stop()
                self._collab = None
                self.log("협업 서버 끔")
            else:
                try:
                    self._collab = CB.CollabServer(ddir.get(), int(port.get()), log=lambda m: self.q.put(("call", lambda: self.log(m)))).start()
                except OSError as e:
                    messagebox.showerror("협업 서버", f"포트를 열 수 없습니다: {e}", parent=w)
                    return
                self.cfg["collab_port"], self.cfg["collab_dir"] = int(port.get()), ddir.get()
                S.save(self.cfg)
                self.log(f"협업 서버 켬: {self._collab.urls()[0]} · 팀 코드 {self._collab.team_code}")
            show()
        btn.config(command=toggle)
        btn.pack(anchor="w", pady=4)
        info.pack(fill="x")
        show()
        # --- 서버 ↔ PC
        f2 = ttk.LabelFrame(w, text=" ② 협업 서버 ↔ 이 PC DB ", padding=8)
        f2.pack(fill="both", expand=True, padx=10, pady=6)
        g = ttk.Frame(f2)
        g.pack(fill="x")
        url = tk.StringVar(value=self.cfg.get("collab_url") or f"http://localhost:{port.get()}/")
        uid_ = tk.StringVar(value=self.cfg.get("collab_login", ""))
        pw = tk.StringVar()
        for i, (lab, var, show_) in enumerate((("서버 주소", url, ""), ("아이디", uid_, ""), ("비밀번호", pw, "*"))):
            ttk.Label(g, text=lab).grid(row=i, column=0, sticky="w", pady=2)
            ttk.Entry(g, textvariable=var, show=show_, width=48).grid(row=i, column=1, sticky="ew", pady=2)
        g.columnconfigure(1, weight=1)
        lb = tk.Listbox(f2, height=8, font=(TH.FAM, 10))
        msg = ttk.Label(f2, text="", foreground=TH.NAVY_L)

        def api(path, body=None, raw=None, binary=False):
            base = url.get().strip()
            if not base.startswith("http"):
                base = "http://" + base
            base = base.rstrip("/") + "/"
            data = raw if raw is not None else (_json.dumps(body).encode() if body is not None else None)
            rq = urllib.request.Request(base + path, data=data, method="POST" if data is not None else "GET")
            if st["token"]:
                rq.add_header("Authorization", "Bearer " + st["token"])
            if body is not None:
                rq.add_header("Content-Type", "application/json")
            try:
                with urllib.request.urlopen(rq, timeout=120) as resp:
                    b = resp.read()
                    return b if binary else _json.loads(b.decode("utf-8") or "{}")
            except urllib.error.HTTPError as e:
                try:
                    raise RuntimeError(_json.loads(e.read().decode("utf-8")).get("error") or str(e))
                except ValueError:
                    raise RuntimeError(str(e))

        def login():
            try:
                r = api("api/login", {"login": uid_.get().strip(), "password": pw.get()})
            except Exception as e:      # noqa: BLE001
                msg.config(text=f"로그인 실패: {e}")
                return False
            st["token"] = r["token"]
            self.cfg.update(collab_token=r["token"], collab_url=url.get().strip(), collab_login=uid_.get().strip())
            S.save(self.cfg)
            msg.config(text=f"{r['user']['name']} 님 로그인")
            return True

        def load():
            try:
                if not st["token"] and not login():
                    return
                try:
                    ps = api("api/projects")["projects"]
                except RuntimeError:
                    if not login():
                        return
                    ps = api("api/projects")["projects"]
            except Exception as e:      # noqa: BLE001
                msg.config(text=f"서버 연결 실패: {e}")
                return
            st["projects"] = ps
            lb.delete(0, "end")
            for p in ps:
                lb.insert("end", f"{p['name']}   —  기록 {p['records']}건 · 검토자 {p['people']}명 · 도면 {p['sheets']}장 · 최근 {str(p['updated'])[:16].replace('T', ' ')}")
            msg.config(text=f"프로젝트 {len(ps)}개")

        def pull():
            sel = lb.curselection()
            if not sel:
                msg.config(text="가져올 프로젝트를 고르세요")
                return
            p = st["projects"][sel[0]]
            if not self._confirm_discard():
                return
            try:
                data = api(f"api/package?project={p['id']}", binary=True)
                fd, tmp = tempfile.mkstemp(suffix=".strsv")
                with os.fdopen(fd, "wb") as f:
                    f.write(data)
                rep = sync.import_package(tmp, self.cfg, log=self.log, **self._import_opts())
                os.remove(tmp)
            except Exception as e:      # noqa: BLE001
                messagebox.showerror("협업 서버에서 가져오기", str(e), parent=w)
                return
            self._after_mobile_import(rep)
            messagebox.showinfo("협업 서버에서 가져오기",
                                f"'{p['name']}' — 추가 {rep['added']} · 수정 {rep['updated']} · 삭제 {rep['deleted']} · 사진 {rep['photos']}장"
                                + (f"\n새 도면 {rep['new_sheets']}장 (DB에서 불러오기로 여세요)" if rep.get("new_sheets") else ""), parent=w)

        def push():
            if not self.project or self.db_id is None:
                messagebox.showinfo("협업 서버에 올리기", "먼저 DB에 저장된 프로젝트를 여세요.", parent=w)
                return
            try:
                if not st["token"] and not login():
                    return
                fd, tmp = tempfile.mkstemp(suffix=".strsv")
                os.close(fd)
                sync.export_package(tmp, self.project, self.cfg, log=self.log)
                with open(tmp, "rb") as f:
                    data = f.read()
                os.remove(tmp)
                r = api("api/projects?name=" + urllib.parse.quote(self.project), raw=data)
            except Exception as e:      # noqa: BLE001
                messagebox.showerror("협업 서버에 올리기", str(e), parent=w)
                return
            messagebox.showinfo("협업 서버에 올리기", f"협업 프로젝트 '{r['name']}' 를 만들었습니다.\n"
                                "검토자들은 휴대폰 앱 › 👥 협업 에서 이 프로젝트를 열면 됩니다.", parent=w)
            load()

        b = ttk.Frame(f2)
        b.pack(fill="x", pady=6)
        ttk.Button(b, text="로그인 · 프로젝트 목록", command=lambda: (login() and load())).pack(side="left")
        ttk.Button(b, text="⬇ 골라서 PC DB로 가져오기", command=pull).pack(side="left", padx=6)
        ttk.Button(b, text="⬆ 지금 PC 프로젝트를 협업 프로젝트로 올리기", command=push).pack(side="left")
        lb.pack(fill="both", expand=True)
        msg.pack(anchor="w", pady=(4, 0))
        ttk.Label(f2, text="가져오기는 여러 검토자의 기록을 PC DB에 합칩니다 (휴대폰 DB 가져오기와 같음). "
                           "계정·인원 관리는 휴대폰 앱 › 👥 협업 › 인원 관리(관리자)에서 합니다.",
                  foreground="#555", wraplength=680, font=(TH.FAM, 8)).pack(anchor="w", pady=(4, 0))
        ttk.Button(w, text="닫기", command=w.destroy).pack(pady=8)

    # ---------------------------------------------------------------- compat / misc
    def survey_edit(self, sid):
        self._sv_select(sid, center=True)

    def survey_input(self):
        if self.sel_sv is not None:
            self._sv_select(self.sel_sv, center=True)

    def survey_list(self):
        self.rb.select(self.tabs["survey"])

    def _pick_member(self, mid):
        m = self.res.by_id().get(mid)
        if not m:
            return
        self.select(m)
        p = m.center if m.kind == "column" else ((m.p1[0] + m.p2[0]) / 2, (m.p1[1] + m.p2[1]) / 2)
        W, H = self.cv.winfo_width(), self.cv.winfo_height()
        self.ox, self.oy = p[0] - W / 2 / self.s, p[1] + H / 2 / self.s
        self.redraw()

    def survey_export(self):
        if not self.res or not self.res.surveys:
            messagebox.showinfo("조사표", "검측위치가 없습니다.", parent=self.root)
            return
        base = (self.db_name or os.path.splitext(os.path.basename(self.res.source_file))[0]) + "_현장조사.csv"
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".csv", initialfile=base,
                                            filetypes=[("CSV", "*.csv")])
        if path:
            n = SV.export_csv(path, self.res.surveys, self.res.by_id(), self.P, floor=self.db_name)
            self.log(f"조사표 저장: 검측위치 {n}개 → {path}")

    def damage_report(self):
        """조사 내용 → 손상물량표(엑셀, 회사 양식) · 현황조사 사진첩(한글, 한 쪽 6칸).
        왼쪽: 넣을 조사 용도(전차검토 따로) · 넣을 범위(도면 → 오른쪽으로 옮겨 [보기]) · 추출 방식
        오른쪽: 목록(용도 칸 · 여러 줄 고르기 Ctrl/Shift · Sorting · ↑↓ 순서) — 목록 순서 그대로 엑셀·사진첩에"""
        from cad_analysis.survey import report_out as RO
        import re as _re
        if not self.res:
            messagebox.showinfo("손상물량표·사진첩", "도면을 먼저 여세요.", parent=self.root)
            return
        w = tk.Toplevel(self.root)
        w.title("손상물량표 · 현황조사 사진첩")
        w.geometry("1360x760")
        w.minsize(1060, 600)
        w.transient(self.root)
        pw = ttk.PanedWindow(w, orient="horizontal")
        pw.pack(fill="both", expand=True)
        f = ttk.Frame(pw, padding=12)
        right = ttk.Frame(pw, padding=(6, 12, 12, 12))
        pw.add(f, weight=0)
        pw.add(right, weight=1)
        ON, OFF = (TH.SEL_BG, TH.SEL_INK), (TH.CHIP, TH.INK)

        def tbtn(parent, text, var, cmd=None, width=10):
            b = tk.Label(parent, text=text, width=width, pady=5, cursor="hand2", font=TH.FONT_B)

            def paint():
                bg, fg = ON if var.get() else OFF
                b.config(bg=bg, fg=fg)

            def click(_e=None):
                var.set(not var.get())
                paint()
                if cmd:
                    cmd()
            b.bind("<Button-1>", click)
            paint()
            return b
        # ---- 넣을 조사 용도 (전차검토 = 전차보고서 손상 다시 조사한 것, 균열검토와 따로)
        ttk.Label(f, text="넣을 조사 용도", font=(TH.FAM, 10, "bold")).pack(anchor="w")
        pf = ttk.Frame(f)
        pf.pack(fill="x", pady=(2, 8))
        pvars = {}
        names = list(self.P) + [RO.PREV_PURPOSE]
        for k, name in enumerate(names):
            v = tk.BooleanVar(value=name in ("균열검토", "기타", RO.PREV_PURPOSE) or self.P.get(name, {}).get("crack", False))
            pvars[name] = v
            tbtn(pf, name, v, lambda: reload(), width=9).grid(row=k // 3, column=k % 3, padx=2, pady=2, sticky="ew")
        # ---- 넣을 범위 : 도면 목록 → (→) → 넣을 도면 → [보기]
        ttk.Label(f, text="넣을 범위", font=(TH.FAM, 10, "bold")).pack(anchor="w", pady=(4, 0))
        rf = ttk.Frame(f)
        rf.pack(fill="x", pady=(2, 4))
        sheets = list(db.project_sheets(self.project)) if self.project else []
        if not sheets or not any(a == self.db_id for a, _n in sheets):
            sheets = [(self.db_id, self.db_name or "도면")] + sheets
        lb_l = tk.Listbox(rf, selectmode="extended", height=8, width=18, exportselection=False, font=TH.FONT)
        lb_r = tk.Listbox(rf, selectmode="extended", height=8, width=18, exportselection=False, font=TH.FONT)
        mid = ttk.Frame(rf)
        lb_l.grid(row=0, column=0, sticky="nsew")
        mid.grid(row=0, column=1, padx=6)
        lb_r.grid(row=0, column=2, sticky="nsew")
        chosen = [self.db_id]                                   # 처음 = 지금 도면

        def fill_lists():
            lb_l.delete(0, "end")
            lb_r.delete(0, "end")
            for aid, nm in sheets:
                if aid not in chosen:
                    lb_l.insert("end", nm)
            for aid in chosen:
                lb_r.insert("end", next((nm for a, nm in sheets if a == aid), "도면"))

        def move(to_right):
            src, lst = (lb_l, [a for a, _n in sheets if a not in chosen]) if to_right else (lb_r, list(chosen))
            pick = [lst[i] for i in src.curselection()]
            if to_right:
                chosen.extend(a for a in pick if a not in chosen)
                chosen.sort(key=lambda a: [x for x, _n in sheets].index(a))
            else:
                for a in pick:
                    chosen.remove(a)
            fill_lists()
        ttk.Button(mid, text="→", width=3, command=lambda: move(True)).pack(pady=2)
        ttk.Button(mid, text="←", width=3, command=lambda: move(False)).pack(pady=2)
        ttk.Button(mid, text="⇉", width=3, command=lambda: (chosen.clear(), chosen.extend(a for a, _n in sheets), fill_lists())).pack(pady=(8, 2))
        lb_l.bind("<Double-1>", lambda e: move(True))
        lb_r.bind("<Double-1>", lambda e: move(False))
        fill_lists()
        bv = ttk.Frame(f)
        bv.pack(fill="x")
        ttk.Button(bv, text="보기", style="Accent.TButton", command=lambda: reload()).pack(side="right")
        ttk.Label(bv, text="왼쪽에서 고르고(Ctrl·Shift) → 로 옮긴 뒤 [보기]", foreground="#666", font=(TH.FAM, 8)).pack(side="left")
        ttk.Separator(f).pack(fill="x", pady=8)
        # ---- 추출 방식
        ttk.Label(f, text="추출 방식", font=(TH.FAM, 10, "bold")).pack(anchor="w")
        do_x, do_h = tk.BooleanVar(value=True), tk.BooleanVar(value=True)
        tbtn(f, "손상물량표(엑셀) 뽑기", do_x, width=24).pack(anchor="w", pady=(4, 2))
        tf = ttk.Frame(f)
        tf.pack(fill="x", padx=(4, 0), pady=(0, 2))
        tpl = tk.StringVar(value=self.cfg.get("damage_xlsx_template") or "")
        ttk.Label(tf, text="양식", foreground="#666").pack(side="left")
        ttk.Entry(tf, textvariable=tpl, width=24).pack(side="left", padx=4, fill="x", expand=True)
        ttk.Button(tf, text="…", width=3, command=lambda: tpl.set(filedialog.askopenfilename(
            parent=w, filetypes=[("엑셀", "*.xlsx")]) or tpl.get())).pack(side="left")
        tbtn(f, "현황조사 사진첩(한글) 뽑기", do_h, width=24).pack(anchor="w", pady=(6, 2))
        ttk.Label(f, text="  한 쪽 6칸 · 칸마다 사진·위치·내용 · 넘치면 쪽 추가", foreground="#666", font=(TH.FAM, 8)).pack(anchor="w")
        hf = ttk.Frame(f)
        hf.pack(fill="x", pady=2)
        task = (getattr(self, "bd_task", None) or {}).get("name") if isinstance(getattr(self, "bd_task", None), dict) else None
        title = tk.StringVar(value=task or self.cfg.get("album_title") or f"{self.project or ''} 정밀안전진단 용역".strip())
        header = tk.StringVar(value=self.cfg.get("album_header") or "현황조사 사진첩")
        sect = tk.StringVar(value=self.cfg.get("album_section") or "손상현황")
        nophoto = tk.BooleanVar(value=False)
        for i, (lab, var) in enumerate((("제목(●)", title), ("머리말", header), ("구 분", sect))):
            ttk.Label(hf, text=lab).grid(row=i, column=0, sticky="w", pady=1)
            ttk.Entry(hf, textvariable=var, width=30).grid(row=i, column=1, sticky="ew", pady=1)
        ttk.Checkbutton(hf, text="사진 없는 항목도 칸 넣기", variable=nophoto).grid(row=3, column=1, sticky="w")
        msg = ttk.Label(f, text="", foreground=TH.NAVY_L, wraplength=330)

        # ---------------------------------------------------------------- 오른쪽: 조사 목록 (고르기 · 정렬 · 순서)
        st = {"rows": [], "off": set(), "ph_off": set(), "cache": {}, "imgs": [],
              "sort": list(self.cfg.get("damage_sort") or ["도면", "용도", "번호"])}
        group = tk.BooleanVar(value=self.cfg.get("damage_group", True))
        hd = ttk.Frame(right)
        hd.pack(fill="x")
        ttk.Label(hd, text="조사 목록 — 가져올 것 고르기", font=(TH.FAM, 10, "bold")).pack(side="left")
        cnt = ttk.Label(hd, text="", foreground=TH.NAVY)
        cnt.pack(side="left", padx=10)
        ttk.Checkbutton(hd, text="같은 균열 묶기", variable=group, command=lambda: reload()).pack(side="right")
        bar = ttk.Frame(right)
        bar.pack(fill="x", pady=(4, 4))
        cols = ("chk", "purpose", "sheet", "no", "member", "desc", "size", "count", "cmp", "repair", "ph", "axis")
        heads = {"chk": "✓", "purpose": "용도", "sheet": "도면", "no": "번호", "member": "부재", "desc": "손상내용", "size": "크기",
                 "count": "개소", "cmp": "전차비교", "repair": "보수방안 (구조/비구조)", "ph": "사진", "axis": "위치(축)"}
        widths = {"chk": 34, "purpose": 70, "sheet": 100, "no": 60, "member": 70, "desc": 170, "size": 130, "count": 40, "cmp": 70,
                  "repair": 140, "ph": 50, "axis": 100}
        SORT_COLS = [heads[c] for c in cols if c != "chk"]
        lf = ttk.Frame(right)
        lf.pack(fill="both", expand=True)
        tv = ttk.Treeview(lf, columns=cols, show="headings", selectmode="extended", height=12)
        for c in cols:
            tv.heading(c, text=heads[c])
            tv.column(c, width=widths[c], anchor="center" if c in ("chk", "count", "ph", "no", "purpose", "cmp") else "w",
                      stretch=c in ("desc", "axis"))
        vs = ttk.Scrollbar(lf, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=vs.set)
        tv.pack(side="left", fill="both", expand=True)
        vs.pack(side="right", fill="y")
        tv.tag_configure("off", foreground="#A0A7B4")
        tv.tag_configure("edited", background=TH.NOTE_BG)             # 직접 고친 줄 (고친 칸은 ✎ 표시)
        # ---- 목록에서 직접 고치기 — 고친 값은 프로젝트에 기억 (다음에 열어도 그대로), 엑셀 · 사진첩에 그 값으로
        import json as _json
        EDIT_COLS = {"no": "no", "member": "member", "desc": "desc", "size": "size", "count": "count", "cmp": "cmp",
                     "repair": "repair", "axis": "axis"}
        try:
            _pi = self._pinfo() if self.project else {}
        except Exception:       # noqa: BLE001
            _pi = {}
        edits = dict(_pi.get("damage_edits") or {})

        def ekey(it):
            k = it["key"]
            return _json.dumps([it.get("_aid"), list(k) if isinstance(k, (tuple, list)) else k], ensure_ascii=False)

        def save_edits():
            if not self.project:
                return
            try:
                info = self._pinfo()
                info["damage_edits"] = edits
                self._pinfo_save(info)
            except Exception as ex:     # noqa: BLE001
                self.log(f"직접 수정 저장 실패: {ex}")

        def apply_edits(it):
            ov = edits.get(ekey(it)) or {}
            it.setdefault("_orig", {})
            for f_, v in ov.items():
                if f_ == "size":
                    it["_orig"].setdefault("F", it.get("F"))
                    it["_orig"].setdefault("I", it.get("I"))
                    it["F"], it["I"] = v[0], v[1]
                else:
                    it["_orig"].setdefault(f_, it.get(f_))
                    it[f_] = v
            it["_edited"] = set(ov)
            it["qty"] = RO.qty_of(it)
        # 사진 고르기
        phf = ttk.LabelFrame(right, text=" 사진 — 줄을 고르면 그 항목 사진이 보입니다. 넣을 사진만 체크 ", padding=6)
        phf.pack(fill="x", pady=(8, 0))
        phbar = ttk.Frame(phf)
        phbar.pack(fill="x")
        phinfo = ttk.Label(phbar, text="", foreground=TH.NAVY)
        phinfo.pack(side="left")
        phc = tk.Canvas(phf, height=172, bg="white", highlightthickness=0)
        phs = ttk.Scrollbar(phf, orient="horizontal", command=phc.xview)
        phc.configure(xscrollcommand=phs.set)
        phc.pack(fill="x")
        phs.pack(fill="x")
        phin = tk.Frame(phc, bg="white")
        phc.create_window(0, 0, window=phin, anchor="nw")
        phin.bind("<Configure>", lambda e: phc.configure(scrollregion=phc.bbox("all")))

        def row_tags(it):
            return (() if is_on(it) else ("off",)) + (("edited",) if it.get("_edited") else ())

        def is_on(it):
            return any(u not in st["off"] for u in it["uids"]) if it["uids"] else True

        def ph_on(it):
            return [p for p in it["photos"] if p not in st["ph_off"]]

        def row_vals(nm, it):
            n_all, n_on = len(it["photos"]), len(ph_on(it))
            on_u = [u for u in it["uids"] if u not in st["off"]]
            c = it["count"] if len(on_u) == len(it["uids"]) else f"{len(on_u)}/{it['count']}"
            rp = it.get("repair") or ""
            rp = f"{rp} ({'구' if it.get('struct') else '비'})" if rp else "-"
            vals = ["☑" if is_on(it) else "☐", it.get("purpose") or "", nm, it["no"], it["member"], it["desc"], RO.size_text(it), c,
                    it.get("cmp") or "", rp, f"{n_on}/{n_all}" if n_all else "-", it.get("axis") or ""]
            for f_ in it.get("_edited") or ():                       # 직접 고친 칸 = ✎ 표시
                if f_ in cols:
                    vals[cols.index(f_)] = f"✎ {vals[cols.index(f_)]}"
            return tuple(vals)

        def nat(v):
            return [int(t) if t.isdigit() else t for t in _re.split(r"(\d+)", str(v or ""))]

        def sort_key(row):
            nm, it = row
            vals = dict(zip(SORT_COLS, [str(v).replace("✎ ", "") for v in row_vals(nm, it)[1:]]))
            vals["도면"] = [a for a, _n in sheets].index(it.get("_aid")) if it.get("_aid") in [a for a, _n in sheets] else 999
            vals["용도"] = names.index(it.get("purpose")) if it.get("purpose") in names else 99
            return [nat(vals.get(k)) if k not in ("도면", "용도") else vals.get(k) for k in st["sort"]]

        def refresh_counts():
            on = [it for _nm, it in st["rows"] if is_on(it)]
            nph = sum(len(ph_on(it)) for it in on)
            cnt.config(text=f"고른 항목 {len(on)} / {len(st['rows'])}  ·  사진 {nph}장")

        def load_groups():
            purposes = [k for k, v in pvars.items() if v.get()]
            out = []
            if not purposes:
                return out
            g = group.get()
            for aid in list(chosen):
                if aid == self.db_id:
                    nm, res = self.db_name or "도면", self.res
                else:
                    if aid not in st["cache"]:
                        try:
                            st["cache"][aid] = db.load(aid)[:2]
                        except Exception:  # noqa: BLE001
                            st["cache"][aid] = None
                    if not st["cache"][aid]:
                        continue
                    nm, res = st["cache"][aid]
                its = RO.items(res, self.P, purposes, sheet=nm, group=g)
                for it in its:
                    it["_aid"] = aid
                if its:
                    out.append((nm, its))
            return out

        def paint_rows(sel_keys=()):
            tv.delete(*tv.get_children())
            for i, (nm, it) in enumerate(st["rows"]):
                tv.insert("", "end", iid=str(i), values=row_vals(nm, it), tags=row_tags(it))
            refresh_counts()
            again = [str(i) for i, (nm, it) in enumerate(st["rows"]) if it["key"] in sel_keys]
            if again:
                tv.selection_set(again)
                tv.see(again[0])
            show_photos()

        def reload():
            keep = {st["rows"][int(i)][1]["key"] for i in tv.selection()} if st["rows"] else set()
            st["rows"] = [(nm, it) for nm, its in load_groups() for it in its]
            for _nm, it in st["rows"]:
                apply_edits(it)
            st["rows"].sort(key=sort_key)
            paint_rows(keep)

        def sel_keys():
            return {st["rows"][int(i)][1]["key"] for i in tv.selection()}

        def move_rows(d):
            idx = sorted(int(i) for i in tv.selection())
            if not idx:
                return
            keys = sel_keys()
            rows = st["rows"]
            if d < 0 and idx[0] > 0:
                for i in idx:
                    rows[i - 1], rows[i] = rows[i], rows[i - 1]
            elif d > 0 and idx[-1] < len(rows) - 1:
                for i in reversed(idx):
                    rows[i + 1], rows[i] = rows[i], rows[i + 1]
            paint_rows(keys)

        def sorting():
            sw = tk.Toplevel(w)
            sw.title("Sorting Information")
            sw.transient(w)
            sw.resizable(False, False)
            fr = ttk.Frame(sw, padding=12)
            fr.pack()
            ttk.Label(fr, text="Table Columns").grid(row=0, column=0)
            ttk.Label(fr, text="Sort Key Columns").grid(row=0, column=2)
            la = tk.Listbox(fr, height=10, width=16, exportselection=False, font=TH.FONT)
            lk = tk.Listbox(fr, height=10, width=16, exportselection=False, font=TH.FONT)
            la.grid(row=1, column=0, sticky="ns")
            lk.grid(row=1, column=2, sticky="ns")
            keys = list(st["sort"])

            def fill():
                la.delete(0, "end")
                lk.delete(0, "end")
                for c in SORT_COLS:
                    if c not in keys:
                        la.insert("end", c)
                for c in keys:
                    lk.insert("end", c)

            def add():
                for i in la.curselection():
                    keys.append(la.get(i))
                fill()

            def rem():
                for i in reversed(lk.curselection()):
                    keys.pop(i)
                fill()

            def pri(dd):
                s2 = lk.curselection()
                if not s2:
                    return
                i = s2[0]
                j = i + dd
                if 0 <= j < len(keys):
                    keys[i], keys[j] = keys[j], keys[i]
                    fill()
                    lk.selection_set(j)
            mc = ttk.Frame(fr)
            mc.grid(row=1, column=1, padx=8)
            ttk.Button(mc, text="→", width=3, command=add).pack(pady=2)
            ttk.Button(mc, text="←", width=3, command=rem).pack(pady=2)
            ttk.Label(mc, text="Priority", foreground="#666").pack(pady=(10, 0))
            ttk.Button(mc, text="Up", width=5, command=lambda: pri(-1)).pack(pady=2)
            ttk.Button(mc, text="Down", width=5, command=lambda: pri(1)).pack(pady=2)
            la.bind("<Double-1>", lambda e: add())
            lk.bind("<Double-1>", lambda e: rem())
            fill()

            def do_sort():
                st["sort"] = list(keys) or ["도면", "용도", "번호"]
                self.cfg["damage_sort"] = st["sort"]
                S.save(self.cfg)
                k2 = sel_keys()
                st["rows"].sort(key=sort_key)
                paint_rows(k2)
            bb = ttk.Frame(fr)
            bb.grid(row=2, column=0, columnspan=3, sticky="e", pady=(10, 0))
            ttk.Button(bb, text="닫기", command=sw.destroy).pack(side="right")
            ttk.Button(bb, text="Sort", style="Accent.TButton", command=do_sort).pack(side="right", padx=6)
            ttk.Button(bb, text="기본값", command=lambda: (keys.clear(), keys.extend(["도면", "용도", "번호"]), fill())).pack(side="left")
            sw.grab_set()
            return sw

        def update_row(i):
            nm, it = st["rows"][int(i)]
            tv.item(i, values=row_vals(nm, it), tags=row_tags(it))
            refresh_counts()

        def edit_cell(i, col):
            """더블클릭한 칸을 그 자리에서 고치기 (크기 = 두 칸 창). Enter = 확정, Esc = 취소, 원래 값과 같으면 표시 지움"""
            _nm, it = st["rows"][int(i)]
            f_ = EDIT_COLS[col]
            k = ekey(it)

            def commit(v):
                orig = (it.get("_orig") or {})
                ov = edits.setdefault(k, {})
                if f_ == "size":
                    o = (orig.get("F", it.get("F")), orig.get("I", it.get("I")))
                    same = list(v) == [o[0], o[1]]
                else:
                    o = orig.get(f_, it.get(f_))
                    same = str(v) == str(o)
                if same:
                    ov.pop(f_, None)
                else:
                    ov[f_] = list(v) if f_ == "size" else v
                if not ov:
                    edits.pop(k, None)
                if f_ == "size":
                    it.setdefault("_orig", {}).setdefault("F", it.get("F"))
                    it["_orig"].setdefault("I", it.get("I"))
                    it["F"], it["I"] = v
                else:
                    it.setdefault("_orig", {}).setdefault(f_, it.get(f_))
                    it[f_] = v
                it["_edited"] = set(edits.get(k) or {})
                it["qty"] = RO.qty_of(it)
                save_edits()
                update_row(i)
            if f_ == "size":
                if it.get("kind") not in ("crack", "area", "length"):
                    messagebox.showinfo("직접 수정", "이 항목은 크기 칸이 없습니다.", parent=w)
                    return
                labs = {"crack": ("균열폭 (mm)", "길이 (m)"), "area": ("가로 (m)", "세로 (m)"), "length": ("길이 (m)", "")}[it["kind"]]
                d = tk.Toplevel(w)
                d.title("크기 직접 수정")
                d.transient(w)
                fr = ttk.Frame(d, padding=12)
                fr.pack()
                vs_ = []
                for r_, (lab, cur) in enumerate(zip(labs, (it.get("F"), it.get("I")))):
                    if not lab:
                        vs_.append(None)
                        continue
                    ttk.Label(fr, text=lab).grid(row=r_, column=0, sticky="w", pady=2)
                    v_ = tk.StringVar(value="" if cur is None else str(cur))
                    e_ = ttk.Entry(fr, textvariable=v_, width=12)
                    e_.grid(row=r_, column=1, padx=6, pady=2)
                    if not vs_:
                        d.after(60, lambda e_=e_: (e_.focus_set(), e_.select_range(0, "end")))
                    vs_.append(v_)

                def num(v_):
                    try:
                        return float(v_.get()) if v_ is not None and v_.get().strip() else None
                    except ValueError:
                        return None

                def ok():
                    commit((num(vs_[0]), num(vs_[1]) if vs_[1] is not None else it.get("I")))
                    d.destroy()
                ttk.Button(fr, text="확인", style="Accent.TButton", command=ok).grid(row=3, column=1, sticky="e", pady=(8, 0))
                d.bind("<Return>", lambda e: ok())
                d.bind("<Escape>", lambda e: d.destroy())
                return
            bb = tv.bbox(i, col)
            if not bb:
                return
            x, y, cw, ch = bb
            raw = it.get(f_)
            ev = tk.StringVar(value="" if raw is None else str(raw))
            ent = tk.Entry(tv, textvariable=ev, font=TH.FONT, relief="solid", bd=1)
            ent.place(x=x, y=y, width=max(cw, 80), height=ch)
            ent.focus_set()
            ent.select_range(0, "end")
            done = {"v": False}

            def fin(save):
                if done["v"]:
                    return
                done["v"] = True
                v = ev.get().strip()
                ent.destroy()
                if not save:
                    return
                if f_ == "count":
                    try:
                        v = max(1, int(float(v)))
                    except ValueError:
                        return
                commit(v)
            ent.bind("<Return>", lambda e: fin(True))
            ent.bind("<Escape>", lambda e: fin(False))
            ent.bind("<FocusOut>", lambda e: fin(True))

        def undo_edits():
            n = 0
            for i in tv.selection():
                _nm, it = st["rows"][int(i)]
                if edits.pop(ekey(it), None) is not None:
                    n += 1
                    for f_, v in (it.get("_orig") or {}).items():
                        it[f_] = v
                    it["_orig"], it["_edited"] = {}, set()
                    it["qty"] = RO.qty_of(it)
                    update_row(i)
            if n:
                save_edits()
            msg.config(text=f"직접 수정 되돌림 {n}줄" if n else "되돌릴 직접 수정이 없습니다 (✎ 줄을 고르세요)")

        def on_dbl(e):
            i, c = tv.identify_row(e.y), tv.identify_column(e.x)
            if not i or c == "#1":
                return "break"
            col = cols[int(c[1:]) - 1]
            if col in EDIT_COLS:
                edit_cell(i, col)
            else:
                toggle(i)
            return "break"

        def toggle(i):
            _nm, it = st["rows"][int(i)]
            if is_on(it):
                st["off"].update(it["uids"])
            else:
                st["off"].difference_update(it["uids"])
            update_row(i)

        def set_all(on):
            for _nm, it in st["rows"]:
                (st["off"].difference_update if on else st["off"].update)(it["uids"])
            for i in tv.get_children():
                update_row(i)

        def on_click(e):
            if tv.identify_region(e.x, e.y) == "cell" and tv.identify_column(e.x) == "#1":
                i = tv.identify_row(e.y)
                if i:
                    sel = tv.selection()
                    for j in (sel if i in sel and len(sel) > 1 else (i,)):    # 여러 줄 골라 놓고 ✓ = 한꺼번에
                        toggle(j)
                    return "break"
            return None

        def on_key(_e):
            for i in tv.selection():
                toggle(i)
            return "break"

        tv.bind("<Button-1>", on_click)
        tv.bind("<space>", on_key)
        tv.bind("<Double-1>", on_dbl)
        tv.bind("<<TreeviewSelect>>", lambda e: show_photos())
        tv.bind("<Alt-Up>", lambda e: (move_rows(-1), "break")[1])
        tv.bind("<Alt-Down>", lambda e: (move_rows(1), "break")[1])

        def set_photos(on):
            for i in tv.selection():
                _nm, it = st["rows"][int(i)]
                (st["ph_off"].difference_update if on else st["ph_off"].update)(it["photos"])
                update_row(i)
            show_photos()

        def show_photos():
            for c in phin.winfo_children():
                c.destroy()
            st["imgs"] = []
            sel = tv.selection()
            if not sel:
                phinfo.config(text="(줄을 고르세요)")
                return
            i = sel[0]
            _nm, it = st["rows"][int(i)]
            phinfo.config(text=f"[{it['no']}] {it['member']} {it['desc']} — 사진 {len(it['photos'])}장"
                               + (f"  (고른 줄 {len(sel)}개 — 첫 줄 사진)" if len(sel) > 1 else "")
                               + (" · 묶음: 사진첩에 넣을 사진을 고르세요" if len(it["uids"]) > 1 else ""))
            if not it["photos"]:
                tk.Label(phin, text="(사진 없음)", bg="white", fg="#888").pack(padx=20, pady=40)
                return
            try:
                from PIL import Image, ImageTk
            except ImportError:
                Image = None
            for k, ph in enumerate(it["photos"]):
                cell = tk.Frame(phin, bg="white", bd=1, relief="solid")
                cell.grid(row=0, column=k, padx=4, pady=4, sticky="n")
                img = None
                src = self._photo_best(ph) if hasattr(self, "_photo_best") else ph
                if Image is not None and os.path.isfile(str(src)):
                    try:
                        im = Image.open(src)
                        im.thumbnail((170, 120))
                        img = ImageTk.PhotoImage(im)
                        st["imgs"].append(img)
                    except Exception:  # noqa: BLE001
                        img = None
                lab = tk.Label(cell, image=img, bg="white", cursor="hand2") if img else \
                    tk.Label(cell, text="(파일 없음)" if not os.path.isfile(str(ph)) else "(미리보기 없음)",
                             width=20, height=6, bg="#f3f4f6", fg="#888")
                lab.pack()
                v = tk.BooleanVar(value=ph not in st["ph_off"])

                def flip(p=ph, var=v):
                    (st["ph_off"].discard if var.get() else st["ph_off"].add)(p)
                    update_row(i)

                cb = tk.Checkbutton(cell, text=RO.photo_stem(ph)[:24], variable=v, command=flip, bg="white",
                                    font=(TH.FAM, 8), anchor="w")
                cb.pack(fill="x")
                lab.bind("<Button-1>", lambda e, var=v, fn=flip: (var.set(not var.get()), fn()))

        ttk.Button(bar, text="모두 선택", command=lambda: set_all(True)).pack(side="left")
        ttk.Button(bar, text="모두 해제", command=lambda: set_all(False)).pack(side="left", padx=4)
        ttk.Button(bar, text="직접 수정 되돌리기", command=lambda: undo_edits()).pack(side="left", padx=(0, 4))
        ttk.Label(bar, text="✓칸 클릭 · Space = 넣기·빼기 · 칸 더블클릭 = 직접 수정(✎ 표시) · Ctrl·Shift = 여러 줄", foreground="#666",
                  font=(TH.FAM, 8)).pack(side="left", padx=8)
        ttk.Button(bar, text="↓", width=3, command=lambda: move_rows(1)).pack(side="right")
        ttk.Button(bar, text="↑", width=3, command=lambda: move_rows(-1)).pack(side="right", padx=2)
        ttk.Button(bar, text="Sorting", command=sorting).pack(side="right", padx=6)
        ttk.Button(phbar, text="사진 모두 해제", command=lambda: set_photos(False)).pack(side="right")
        ttk.Button(phbar, text="사진 모두 선택", command=lambda: set_photos(True)).pack(side="right", padx=4)

        def go():
            purposes = [k for k, v in pvars.items() if v.get()]
            if not purposes:
                msg.config(text="용도를 하나 이상 고르세요")
                return
            if not (do_x.get() or do_h.get()):
                msg.config(text="추출 방식(엑셀 · 사진첩)을 하나 이상 고르세요")
                return
            order, grouped = [], {}
            for nm, it in st["rows"]:                       # 목록 순서 그대로 (도면별로 모음)
                if nm not in grouped:
                    order.append(nm)
                    grouped[nm] = []
                grouped[nm].append(it)
            groups = RO.apply_pick([(nm, grouped[nm]) for nm in order], st["off"], st["ph_off"])
            if not groups:
                msg.config(text="고른 항목이 없습니다. 오른쪽 목록에서 ✓ 하세요.")
                return
            folder = filedialog.askdirectory(parent=w, title="저장할 폴더", initialdir=self.cfg.get("last_dir") or None)
            if not folder:
                return
            self.cfg.update(damage_xlsx_template=tpl.get().strip(), album_title=title.get(), album_header=header.get(),
                            album_section=sect.get(), damage_group=bool(group.get()))
            S.save(self.cfg)
            base = os.path.join(folder, f"{self.project or self.db_name or '현장조사'}")
            done, n = [], sum(len(g[1]) for g in groups)
            try:
                if do_x.get():
                    path = base + "_손상물량표.xlsx"
                    RO.write_excel(path, groups, template=tpl.get().strip() or None, log=self.log)
                    done.append(path)
                if do_h.get():
                    blocks = RO.album_blocks(groups, with_nophoto=nophoto.get())
                    dx = base + "_현황조사사진첩.docx"
                    pages = RO.write_album_docx(dx, blocks, title=title.get().strip(), header=header.get().strip(),
                                                section=sect.get().strip(), log=self.log)
                    hw = base + "_현황조사사진첩.hwp"
                    msg.config(text="한글로 변환 중…")
                    w.update()
                    if RO.docx_to_hwp(dx, hw, log=self.log):
                        done.append(hw)
                        try:
                            os.remove(dx)
                        except OSError:
                            pass
                    else:
                        done.append(dx + "  (한글 자동화를 쓸 수 없어 Word 파일로 저장 — 한글에서 열어 '다른 이름으로 저장 → 한글 문서')")
                    self.log(f"사진첩: 사진 {len(blocks)}칸 · {pages}쪽")
            except Exception as e:  # noqa: BLE001
                messagebox.showerror("손상물량표·사진첩", str(e), parent=w)
                return
            msg.config(text="")
            self.log(f"손상물량표·사진첩: 항목 {n}개 → " + " / ".join(done))
            messagebox.showinfo("손상물량표·사진첩", f"항목 {n}개 (도면 {len(groups)}장)\n\n" + "\n".join(done), parent=w)
            try:
                os.startfile(folder)  # noqa: S606 — Windows 탐색기로 폴더 열기
            except Exception:  # noqa: BLE001
                pass

        ttk.Button(f, text="만들기", style="Accent.TButton", command=go).pack(anchor="e", pady=(12, 4))
        msg.pack(anchor="w")
        ttk.Label(f, text="· 오른쪽 목록에서 ✓한 항목·체크한 사진만, 목록 순서대로 들어갑니다\n"
                          "· '같은 균열 묶기'를 켜면 같은 균열번호(CR1 등)는 한 줄, 개소 = 위치 수",
                  foreground="#666", font=(TH.FAM, 8), justify="left").pack(anchor="w", pady=(6, 0))
        reload()
        if tv.get_children():
            tv.selection_set(tv.get_children()[0])
        w._dr = {"tv": tv, "st": st, "reload": reload, "sorting": sorting, "move": move_rows, "move_sheet": move,
                 "lb_l": lb_l, "lb_r": lb_r, "chosen": chosen, "pvars": pvars, "go": go, "title": title}      # (시험용)
        return w

    def _dxf_extra_images(self):
        """검측·스케치 DXF 에 같이 넣을 그림 (BDOI: 겹친 전차도면)"""
        return []

    def survey_arrange(self):
        """(v2.77) 검측점 정리 — 번호 동그라미끼리 · 다른 점과 겹치지 않게 자리 잡기 (DXF 실제 크기 기준, 되돌리기 가능)"""
        if not self.res or not any(SV.is_placed(r) for r in self.res.surveys):
            messagebox.showinfo("검측점 정리", "도면에 놓인 검측점이 없습니다.", parent=self.root)
            return
        a = messagebox.askyesnocancel(
            "검측점 정리", "번호 동그라미가 서로 겹치거나 점을 가리는 것을 옮겨 정리합니다.\n(DXF 로 내보낼 때의 동그라미 크기 기준)\n\n"
            "예 = 겹치거나 지시선이 안 보이는 것만 옮김\n아니오 = 전부 다시 배치\n\n정리 후 '되돌리기'로 되돌릴 수 있습니다.", parent=self.root)
        if a is None:
            return
        self._push_undo(light=True)
        n = SV.arrange_bubbles(self.res, self.P, only_conflicts=bool(a), log=self.log)
        if not n:
            self.status.config(text="검측점 정리: 겹친 검측점이 없습니다.")
        self._after_edit(select=self.sel)

    def _dev_sheets(self):
        """(v2.75) 이 도면의 어플 전개도 → [(dev, 스케치, 이름)] (라벨 순)"""
        if not self.db_id:
            return []
        out = []
        try:
            for r in db.list_analyses():
                if r[0] == self.db_id or (self.project and r[8] != self.project):
                    continue
                try:
                    nm, rs, _cs = db.load(r[0])
                except Exception:       # noqa: BLE001
                    continue
                dv = getattr(rs, "dev", None) or {}
                if dv and not dv.get("del") and dv.get("parent_aid") == self.db_id:
                    out.append((dv, list(getattr(rs, "sketches", []) or []), nm))
        except Exception:       # noqa: BLE001
            return []
        return sorted(out, key=lambda t: str(t[0].get("label") or ""))

    def survey_dxf(self):
        """검측점(용도별 레이어) · 스케치(종류·색별 레이어) → DXF (원래 도면 좌표)."""
        devs = self._dev_sheets()
        if not self.res or not (self.res.surveys or getattr(self.res, "sketches", None) or devs):
            messagebox.showinfo("DXF", "검측위치·스케치가 없습니다.", parent=self.root)
            return
        base = (self.db_name or os.path.splitext(os.path.basename(self.res.source_file or "현장조사"))[0]) + "_검측스케치.dxf"
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".dxf", initialfile=base, filetypes=[("DXF", "*.dxf")])
        if not path:
            return
        base_too = messagebox.askyesno("DXF", "바탕 도면도 함께 넣을까요?\n"
                                       "· 원본 DXF 선·글자 (BASE-ORIG)\n· PDF·사진 도면 = 그림 (BASE-IMAGE — DXF 옆에 PNG 같이 저장)\n"
                                       "· 분석한 부재·격자선\n\n(아니요 = 검측점·스케치만 — 원본 DXF에 겹쳐 쓸 때)", parent=self.root)
        try:
            from cad_analysis.survey import survey_dxf
            extra = self._dxf_extra_images() if base_too else []
            n = survey_dxf.export(path, self.res, self.P, include_base=base_too, extra_images=extra, devs=devs)
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("DXF", str(e), parent=self.root)
            return
        self.log(f"검측·스케치 DXF 저장 (레이어 {n}개{f' · 전개도 {len(devs)}장' if devs else ''}) → {path}")
        messagebox.showinfo("DXF", f"저장했습니다 — 레이어 {n}개\n검측: SV-SEC · SV-CRACK-종류 · SV-LOAD · SV-ETC\n스케치: SK-종류-색", parent=self.root)

    # ======================================================================= 도움말
    def help_usage(self):
        TextWindow(self.root, "사용법", HELP_USAGE)

    def help_keys(self):
        TextWindow(self.root, "단축키", HELP_KEYS, "520x420")

    def help_about(self):
        from cad_analysis.ui.dialogs import AboutDialog
        from cad_analysis.license import licensing as LC
        st = LC.status()
        AboutDialog(self.root, [("라이선스", st.get("message", "")), ("기기 코드", st.get("code", "")),
                                ("DB", db.DB_PATH), ("설정", S.PATH),
                                ("Ollama", f"{self.host.get()}  ·  모델 {self.model.get() or '-'}")])

    def help_license(self):
        from cad_analysis.license.licensing_ui import LicenseDialog
        dlg = LicenseDialog(self.root)
        self.root.wait_window(dlg)
        self._show_license()

    def _show_license(self):
        from cad_analysis.license import licensing as LC
        try:
            st = LC.status()
        except Exception:  # noqa: BLE001
            return
        col = "#7EE0A1" if st.get("state") == "licensed" else TH.TOP_HI if st.get("ok") else "#F3A3A3"
        self.hd_lic.config(text=LC.short_text(st), fg=col)

    # ======================================================================= 시작 화면
    def _draw_welcome(self):
        W, H = self.cv.winfo_width(), self.cv.winfo_height()
        self.cv.configure(bg=TH.SURFACE)
        if getattr(self, "_welcome", None) is None:
            self._welcome = self._build_welcome()
        self.cv.create_window(W / 2, H / 2, window=self._welcome, anchor="center")

    def _build_welcome(self):
        from cad_analysis import __version__
        f = tk.Frame(self.cv, bg=TH.PANEL, highlightthickness=1, highlightbackground=TH.LINE, padx=36, pady=28)
        top = tk.Frame(f, bg=TH.PANEL)
        top.pack(fill="x")
        logo = TH.image("icon_64.png")
        if logo is not None:
            tk.Label(top, image=logo, bg=TH.PANEL).pack(side="left", padx=(0, 14))
        tt = tk.Frame(top, bg=TH.PANEL)
        tt.pack(side="left")
        tk.Label(tt, text=f"{TH.APP_NAME} {TH.APP_SUB}", bg=TH.PANEL, fg=TH.NAVY, font=TH.FONT_XL).pack(anchor="w")
        tk.Label(tt, text="구조·건축 평면도 분석  ·  부재리스트  ·  현장조사(휴대폰 연동)  ·  간이 검토", bg=TH.PANEL,
                 fg=TH.MUTED, font=TH.FONT_M).pack(anchor="w")
        tk.Frame(f, bg=TH.LINE, height=1).pack(fill="x", pady=16)
        acts = tk.Frame(f, bg=TH.PANEL)
        acts.pack(fill="x")
        for i, (t, d, cmd, acc) in enumerate((
                ("📂  DXF / DWG 열기", "평면도를 열고 분석할 영역을 고릅니다", self.open_file, True),
                ("📷  도면 없이 조사", "빈 도면·사진 배경·종이 도면 사진 인식", self.new_field_sheet, False),
                ("📁  DB에서 불러오기", "저장한 분석·현장조사를 이어서 합니다", self.open_db, False),
                ("📖  사용법", "처음 쓰신다면 흐름을 확인하세요", self.help_usage, False))):
            c = tk.Frame(acts, bg=TH.PANEL)
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 10, 0))
            ttk.Button(c, text=t, command=cmd, style="Accent.TButton" if acc else "TButton", width=20).pack(
                fill="x", ipady=6)
            tk.Label(c, text=d, bg=TH.PANEL, fg=TH.MUTED, font=TH.FONT_S).pack(anchor="w", pady=(4, 0))
        rec = []
        try:
            rec = db.list_analyses()[:6]
        except Exception:       # noqa: BLE001
            rec = []
        if rec:
            tk.Label(f, text="최근 분석", bg=TH.PANEL, fg=TH.NAVY, font=TH.FONT_B).pack(anchor="w", pady=(18, 4))
            for r in rec:
                aid, name, _p, upd, nc, ng, nb, nw, project, _seq = r[:10]
                row = tk.Frame(f, bg=TH.PANEL, cursor="hand2")
                row.pack(fill="x")
                l1 = tk.Label(row, text=f"{project + '  ·  ' if project else ''}{name}", bg=TH.PANEL, fg=TH.INK,
                              font=TH.FONT_M, anchor="w", cursor="hand2")
                l1.pack(side="left", fill="x", expand=True, pady=3)
                l2 = tk.Label(row, text=f"기둥 {nc} · 보 {ng + nb} · 벽 {nw}    {str(upd)[:16]}", bg=TH.PANEL,
                              fg=TH.MUTED, font=TH.FONT_S, cursor="hand2")
                l2.pack(side="right")
                for w in (row, l1, l2):
                    w.bind("<Button-1>", lambda e, a=aid: self._open_recent(a))
                    w.bind("<Enter>", lambda e, rw=row, ws=(l1, l2): [x.configure(bg=TH.HOVER) for x in (rw,) + ws])
                    w.bind("<Leave>", lambda e, rw=row, ws=(l1, l2): [x.configure(bg=TH.PANEL) for x in (rw,) + ws])
        smp = TH.resource("samples")
        if os.path.isdir(smp) and any(n.lower().endswith(".dxf") for n in os.listdir(smp)):
            tk.Label(f, text="예제 도면 열어 보기", bg=TH.PANEL, fg=TH.NAVY, font=TH.FONT_B).pack(anchor="w", pady=(16, 4))
            ex = tk.Frame(f, bg=TH.PANEL)
            ex.pack(anchor="w")
            for n in sorted(os.listdir(smp)):
                if n.lower().endswith(".dxf"):
                    ttk.Button(ex, text=os.path.splitext(n)[0],
                               command=lambda p=os.path.join(smp, n): self.load_path(p)).pack(side="left", padx=(0, 6))
        tk.Label(f, text=f"v{__version__}   {TH.COPYRIGHT}", bg=TH.PANEL, fg=TH.NAVY_L, font=TH.FONT_S).pack(
            anchor="e", pady=(18, 0))
        return f

    def _open_recent(self, aid):
        if self.busy or not self._confirm_discard():
            return
        self._open_db_id(aid)

    # ======================================================================= coord / export
    def coord_dialog(self):
        CoordDialog(self.root, self.cs, self._set_cs, self._start_pick, self._auto_rot)

    def _set_cs(self, cs):
        self.cs = cs
        self._set_dirty(True)
        self.redraw()
        self._show_info(self.sel)

    def _start_pick(self):
        self.pick_origin = True
        self.cv.config(cursor="target")
        self.status.config(text="원점으로 쓸 기둥(또는 점)을 클릭하세요.")

    def _auto_rot(self):
        hist = {}
        for m in self.members:
            if m.kind in ("girder", "beam") and not m.curved:
                a = round(m.angle % 90, 1)
                hist[a] = hist.get(a, 0) + m.length_cc
        if not hist:
            return 0.0
        a = max(hist, key=hist.get)
        return a if a < 45 else a - 90

    def new_project(self):
        """파일 › 새 프로젝트 — 프로젝트(건물·과업) 이름을 정하고 빈 화면에서 시작."""
        if self.busy or not self._confirm_discard():
            return
        try:
            known = db.projects()
        except Exception:       # noqa: BLE001
            known = []
        name = simpledialog.askstring("새 프로젝트", "프로젝트(건물·과업) 이름" +
                                      (f"\n(기존: {', '.join(known[:6])}{' …' if len(known) > 6 else ''})" if known else ""),
                                      parent=self.root)
        if name is None:
            return
        self._stage_close()
        self.project = name.strip()
        self.dd, self.sub, self.plans, self.region, self.region_label = None, None, [], None, ""
        self.res, self.members, self.sel, self.db_id, self.db_name = None, [], None, None, ""
        self._pre_bg, self._roles, self._roles_ok = None, {}, False
        self.cs = CoordSystem()
        self.undo_stack.clear(); self.redo_stack.clear()
        self.mode = None
        self._fill_tree(); self._show_info(None)
        self._set_dirty(False)
        self.rb.select(self.tabs["struct"])
        self.redraw()
        self.log(f"새 프로젝트 '{self.project or '-'}' — 구조도면 분석 › 도면에서 DXF / PDF / 사진 / 빈 도면을 여세요. "
                 "저장하면 이 프로젝트에 층(도면)으로 쌓입니다.")

    def recognize_slabs(self):
        """후처리 › ▦ 슬래브 인식 — 지금의 기둥·보·벽 중심선(노드)으로 슬래브 칸을 다시 나눔 (직접 고친 이름은 유지)."""
        if not self.res or self.mode != "result":
            messagebox.showinfo("슬래브 인식", "노드·중심선 생성(③) 뒤에 사용합니다.", parent=self.root)
            return
        from cad_analysis.recog import staged as ST
        self._push_undo()
        T.sync_all(self.res)
        self.res.slabs = ST.slabs_from_result(self.res, self.sub, log=self.log, keep=getattr(self.res, "slabs", None))
        self._after_edit()
        self.redraw()

    def export(self, fmt):
        if not self.res:
            messagebox.showinfo("내보내기", "먼저 도면을 분석하세요.", parent=self.root)
            return
        base = (self.db_name or os.path.splitext(os.path.basename(self.res.source_file))[0]) + "_부재"
        ext = {"csv": ".csv", "json": ".json", "dxf": ".dxf"}[fmt]
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=ext, initialfile=base + ext,
                                            filetypes=[(fmt.upper(), "*" + ext)])
        if not path:
            return
        cs = None if self.cs.is_identity() else self.cs
        try:
            if fmt == "csv":
                export_csv(path, self.members, cs, slabs=getattr(self.res, "slabs", None))
            elif fmt == "json":
                export_json(path, self.res, cs)
            else:
                export_dxf(path, self.members, slabs=getattr(self.res, "slabs", None))
        except Exception as e:      # noqa: BLE001
            messagebox.showerror("내보내기", str(e), parent=self.root)
            return
        self.log(f"저장: {path}")


# ============================================================================
def open_window(master=None, path=None):
    """Launcher entry: open_window(root) → Toplevel; open_window() → standalone."""
    if master is None:
        root = tk.Tk()
        root.withdraw()
        TH.apply(root)
        TH.set_icon(root)
        from cad_analysis.license.licensing_ui import ensure_license
        if ensure_license(root, "cad_analysis") is None:      # 체험 종료·만료 → 키 등록 전에는 실행 안 함
            root.destroy()
            return None
        root.deiconify()
        app = CadAnalysisApp(root)
        if path:
            root.after(300, lambda: app.load_path(path))
        root.mainloop()
        return app
    win = tk.Toplevel(master)
    app = CadAnalysisApp(win)
    if path:
        win.after(300, lambda: app.load_path(path))
    return app


def hatch_segments(spts, kind, gap=9.0):
    """화면 다각형(x, y, x, y …) 안을 채우는 해치 선분 — diag ／ · rdiag ＼ · cross ✕ · horiz ═ · vert ‖ · dots ·"""
    pts = [(spts[i], spts[i + 1]) for i in range(0, len(spts) - 1, 2)]
    if len(pts) < 3:
        return []
    angs = {"diag": [45], "rdiag": [135], "cross": [45, 135], "horiz": [0], "vert": [90], "dots": [0]}.get(kind, [45])
    out = []
    for ang in angs:
        a = math.radians(ang)
        ux, uy = math.cos(a), -math.sin(a)                 # 화면 y 는 아래로
        nx, ny = -uy, ux
        offs = [nx * x + ny * y for x, y in pts]
        o = min(offs) + gap / 2
        while o < max(offs):
            xs = []
            for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
                d1, d2 = nx * x1 + ny * y1 - o, nx * x2 + ny * y2 - o
                if (d1 < 0) != (d2 < 0):
                    t = d1 / (d1 - d2)
                    xs.append((x1 + (x2 - x1) * t, y1 + (y2 - y1) * t))
            xs.sort(key=lambda q: ux * q[0] + uy * q[1])
            for q1, q2 in zip(xs[0::2], xs[1::2]):
                if kind == "dots":
                    L = math.hypot(q2[0] - q1[0], q2[1] - q1[1])
                    k = gap / 2
                    while k < L:
                        cx, cy = q1[0] + ux * k, q1[1] + uy * k
                        out.append((cx - 0.8, cy, cx + 0.8, cy))
                        k += gap
                else:
                    out.append((q1[0], q1[1], q2[0], q2[1]))
            o += gap
            if len(out) > 4000:
                return out
    return out
