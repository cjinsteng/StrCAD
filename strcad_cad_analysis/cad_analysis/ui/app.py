"""StrCAD — CAD Analysis 창 (Tkinter) : 도면 분석 전용

구조도면 분석 · 건축도면 분석 · 일람표 분석. 현장조사(검측위치 · 사진 · 휴대폰 파일)는 BDOI Manager (survey/bdoi_app.py) 에만 있음.
흐름: DXF 열기 → 전체 도면 미리보기 → 평면(영역) 선택(표시만) → [구조도면/건축도면 분석] ▶ 분석 시작
      → 레이어 분류(Ollama/규칙) → 매핑 확인 → 1차 형상 분석 + 절점 공유
      → 2차 AI 검토(레이어 역할 · 거더 끝 기둥 · 절점 · 기둥/벽) → 클릭/편집 → DB 저장
코드: 이 파일 = 메뉴(리본) · 시작 화면 · 내보내기 / ui/analysis_ui.py = 분석 · ui/stage_ui.py = 단계 인식
      ui/member_edit.py = 부재 편집 도구 / ui/drawing.py = 도면 화면 공통(BDOI 와 같이 씀)
"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

from cad_analysis.common import db
from cad_analysis.common.model import CoordSystem
from cad_analysis.recog.exporter import export_csv, export_json, export_dxf
from cad_analysis.sched import schedule as SC
from cad_analysis.sched.schedule_ui import SchedulePanel
from cad_analysis.ui.analysis_ui import AnalysisMixin
from cad_analysis.ui.dialogs import TextWindow
from cad_analysis.ui.drawing import DrawingApp, HELP_KEYS
from cad_analysis.ui.member_edit import MemberEditMixin
from cad_analysis.ui.stage_ui import StageMixin, NameDialog
from cad_analysis import theme as TH

IMG_EXT = (".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp", ".heic", ".pdf")

HELP_USAGE = """[메뉴 구성 (v2.32)]
· 파일: 도면(새 프로젝트 / 기존 프로젝트 불러오기) · DB(저장 Ctrl+S / 다른 이름 저장) · 내보내기(엑셀 CSV / 중심선 DXF / GEN txt)
· 구조도면 분석: 도면(빈 도면 / DXF / PDF / 사진 열기) · 분석(종류 · 레이어 파악·분석 · 영역 선택 · 분석 시작)
                · 후처리(부재네임 수정 / 🧱 Member 편집 도구) · AI 검토 모델
· 건축도면 분석 · 일람표 분석(부재리스트) · 도움말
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

[PDF · 사진 · 빈 도면]
· 구조도면 분석 › 📂 도면 열기 ▾ › PDF: 쪽 번호 · 축척(1/N) 선택 — 용지 크기를 PDF에서 읽어 실제 치수가 자동으로 맞음
· 사진: 비스듬히 찍은 종이 도면도 네 모서리를 맞춰 펴서 기둥·보·벽 후보를 찾음 → 🧱 Member 에서 고치기
· 빈 도면 열기: 격자 위에 🧱 Member 도구로 부재를 직접 그림
· 📏 축척 맞추기: 길이를 아는 두 점(그리드 간격 등)을 클릭하고 실제 길이(m)를 넣으면 전체 축척이 맞춰짐

[부재리스트]
· 일람표 분석 › 📋 부재리스트: 오른쪽이 부재리스트로 바뀝니다(슬래브/거더/보/기둥/벽체/기타 탭).
  부재일람은 도면에서 먼저 추정해서 채우고(⟳ 도면에서 추정), 칸을 누르면 이름·설계 단면을 고칠 수 있습니다.

[현장조사는 BDOI Manager 에서]
· 휴대폰 조사 파일(.strsv) · 검측위치 · 사진 · 손상물량표는 런처 › 현장조사 › BDOI Manager 에서 다룹니다.
· 여기서 분석해 저장한 도면은 BDOI › 불러오기 ▾ › 'CAD Analysis 자료 불러오기'로 가져갑니다.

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

[저장]
- 파일 › DB 저장: 분석·편집 내용이 모두 저장되며 원본 DXF 없이도 다시 열립니다.
"""


class CadAnalysisApp(MemberEditMixin, AnalysisMixin, StageMixin, DrawingApp):
    WIN_TITLE = f"{TH.APP_NAME} {TH.APP_SUB}"
    OPEN_HINT = "분석할 평면을 클릭해서 선택한 뒤, [구조도면 분석] 또는 [건축도면 분석] 탭의 ▶ 분석 시작을 누르세요."
    REGION_HINT = " → ▶ 분석 시작 (구조도면 / 건축도면)"
    KEYS_TEXT = HELP_KEYS + "  Shift     선부재 그릴 때 좌표축 방향 고정\n"
    TABS = (("file", "파일"), ("struct", "구조도면 분석"), ("arch", "건축도면 분석"), ("sched", "일람표 분석"), ("help", "도움말"))

    # ------------------------------------------------------------------ 메뉴(리본)
    def _build_ribbon(self):
        self.rb = ttk.Notebook(self.root)
        self.rb.pack(fill="x", padx=0, pady=(0, 0))
        self.tabs = {}
        for key, title in self.TABS:
            f = ttk.Frame(self.rb, padding=(6, 4), style="Rib.TFrame")
            self.rb.add(f, text=f"  {title}  ")
            self.tabs[key] = f
            getattr(self, "_rib_" + key)(f)
        self.rb.bind("<<NotebookTabChanged>>", self._tab_changed)
        TH.paint_ribbon(self.rb)                            # 리본 안 글자·체크 = 흰 바탕
        self._build_edit_bar()

    def _build_side(self, right, left):
        self._build_stage_panel(right, left)
        self._sched_on = False
        self.sched_box = SchedulePanel(right, self, on_close=lambda: self.toggle_schedule(False), survey=False)

    def _tab_key(self):
        try:
            cur = self.rb.select()
        except tk.TclError:
            return None
        return next((k for k, f in self.tabs.items() if str(f) == cur), None)

    def _goto_tab(self, key):
        self.rb.select(self.tabs[key])

    def _tab_changed(self, _e=None):
        if not hasattr(self, "status"):                     # 화면을 만드는 중
            return
        if self.member_mode.get() and self._tab_key() not in ("struct", "arch"):
            self.toggle_member(False)
        if self.mode == "stage":
            self.redraw()
            return
        super()._tab_changed(_e)
        self._show_sched()

    def _preview_opened(self):
        if self._tab_key() not in ("struct", "arch"):
            self._goto_tab("arch" if self.analysis_kind == "arch" else "struct")

    def _result_opened(self):
        super()._result_opened()
        self._show_sched()

    def _data_changed(self):
        super()._data_changed()
        if self.sched_box.winfo_ismapped():
            self.sched_box.refresh()

    def _ns_opened(self, o):
        """빈 도면 · 사진으로 만든 도면 → 부재를 그리거나 고치게"""
        self._goto_tab("struct")
        self.toggle_member(True)
        self.log("🧱 Member 도구(기둥 추가 · 선부재 추가)로 부재를 그리거나 고치세요."
                 + ("  인식 결과는 후보입니다." if o["mode"] == "recognize" else ""))

    # ------------------------------------------------------------------ 부재리스트 (오른쪽 창, 일람표 분석 탭)
    def toggle_schedule(self, on=None):
        on = (not self._sched_on) if on is None else on
        if on and self.res is None:
            messagebox.showinfo("부재리스트", "먼저 도면을 분석하거나 DB에서 불러오세요.", parent=self.root)
            return
        self._sched_on = on
        if on and self._tab_key() != "sched":
            self._goto_tab("sched")               # 탭이 바뀌면 _tab_changed 가 창을 띄움
        else:
            self._show_sched()

    def _show_sched(self):
        """부재리스트 창 띄우기/접기 — 켜 둔 채 다른 탭에 가면 접었다가 돌아오면 다시 보임"""
        if self.mode == "stage":
            return
        if self._sched_on and self.res is not None and self._tab_key() == "sched":
            self.info_box.pack_forget()
            if not self.sched_box.winfo_ismapped():
                self.sched_box.pack(fill="both", expand=True)
            if not getattr(self.res, "schedule", None):
                self.res.schedule = []
                a, _u = SC.merge_estimate(self.res.schedule, self.res)
                if a:
                    self.log(f"부재리스트: 도면에서 {a}개 부재 추정")
            self.sched_box.refresh()
        else:
            self.sched_box.pack_forget()
            if not self.info_box.winfo_ismapped():
                self.info_box.pack(fill="both", expand=True)

    # ------------------------------------------------------------------ 메뉴 단추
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

    def _rib_struct(self, p):
        g = self._grp(p, "도면")
        self._big(g, "⬜\n빈 도면\n열기", self.open_blank, 7)
        ob = self._big(g, "📂\n도면 열기\n▾", None, 8, accent=True)
        ob.config(command=lambda b=ob: self._open_menu(b))
        self._big(g, "🗺\n캐드도면\n켜기/끄기", self.toggle_cad, 8)
        self._big(g, "📏\n축척\n맞추기", self.calibrate_scale, 6)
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
        self._ollama_fields(self._grp(p, "Ollama"))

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

    def _rib_help(self, p):
        g = self._grp(p, "도움말")
        self._big(g, "📖\n사용법", self.help_usage)
        self._big(g, "⌨\n단축키", self.help_keys)
        self._big(g, "🔑\n라이선스", self.help_license)
        self._big(g, "ℹ\n정보", self.help_about)

    # ------------------------------------------------------------------ 파일
    def open_file(self):
        if self.busy or not self._confirm_discard():
            return
        path = filedialog.askopenfilename(
            parent=self.root, title="도면 열기", initialdir=self.cfg.get("last_dir") or None,
            filetypes=[("DXF / DWG / PDF / 도면 사진", "*.dxf *.dwg *.pdf *.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp"),
                       ("DXF", "*.dxf"), ("PDF 도면", "*.pdf"), ("도면 사진·이미지", "*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp"),
                       ("모든 파일", "*.*")])
        if not path:
            return
        self.cfg["last_dir"] = os.path.dirname(path)
        self._save_cfg()
        if os.path.splitext(path)[1].lower() in IMG_EXT:
            self.new_field_sheet(path=path, mode="recognize", confirmed=True)
            return
        if path.lower().endswith(".strsv"):
            messagebox.showinfo("도면 열기", "휴대폰 현장조사 파일(.strsv)은 BDOI Manager 에서 불러옵니다.\n(런처 › 현장조사)", parent=self.root)
            return
        self.load_path(path)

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
        self._goto_tab("struct")
        self.redraw()
        self.log(f"새 프로젝트 '{self.project or '-'}' — 구조도면 분석 › 도면에서 DXF / PDF / 사진 / 빈 도면을 여세요. "
                 "저장하면 이 프로젝트에 층(도면)으로 쌓입니다.")

    def open_blank(self):
        """빈 도면(격자)에 부재를 직접 그리기"""
        self._ensure_2d()
        self.new_field_sheet(mode="blank")

    def name_editor(self):
        """✎ 부재네임 수정"""
        if not self.res:
            messagebox.showinfo("부재네임 수정", "먼저 분석을 끝내세요 (③ 노드·중심선 생성 후).", parent=self.root)
            return
        NameDialog(self.root, self)

    # ------------------------------------------------------------------ 내보내기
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

    # ------------------------------------------------------------------ 도움말 · 시작 화면
    def help_usage(self):
        TextWindow(self.root, "사용법", HELP_USAGE)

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
        tk.Label(tt, text="구조도면 · 건축도면 · 일람표 분석  ·  부재리스트  ·  층별 검토 · 3D", bg=TH.PANEL,
                 fg=TH.MUTED, font=TH.FONT_M).pack(anchor="w")
        tk.Frame(f, bg=TH.LINE, height=1).pack(fill="x", pady=16)
        acts = tk.Frame(f, bg=TH.PANEL)
        acts.pack(fill="x")
        for i, (t, d, cmd, acc) in enumerate((
                ("📂  DXF / DWG 열기", "평면도를 열고 분석할 영역을 고릅니다", self.open_file, True),
                ("📷  도면 사진 열기", "종이 도면 사진·스캔에서 부재를 찾습니다", self.open_photo, False),
                ("📁  DB에서 불러오기", "저장한 분석을 이어서 합니다", self.open_db, False),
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
