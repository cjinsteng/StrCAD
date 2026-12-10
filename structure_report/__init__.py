# -*- coding: utf-8 -*-
"""Structure Report — 구조계산서 작성 환경 (StrCAD 런처의 'Structure Report' 카드)"""


def open_structure_report(parent=None, username=""):
    from .app import open_structure_report as _open
    return _open(parent, username)
