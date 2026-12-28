# -*- coding: utf-8 -*-
"""런처 없이 열기 (개발용): 저장소 맨 위에서  python -m inspection_report"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "strcad_cad_analysis"))

if __name__ == "__main__":
    from . import open_inspection_report
    open_inspection_report().root.mainloop()
