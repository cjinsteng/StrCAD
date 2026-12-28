"""시험: 저장소 맨 위에서  python -m pytest team_plan/tests   (화면 시험은 node 와 playwright 가 있어야 함)"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [ROOT, os.path.join(ROOT, "strcad_cad_analysis")]
