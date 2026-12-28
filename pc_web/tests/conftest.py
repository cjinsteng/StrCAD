"""시험: 저장소 맨 위에서  python -m pytest pc_web/tests"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [ROOT, os.path.join(ROOT, "strcad_cad_analysis")]
