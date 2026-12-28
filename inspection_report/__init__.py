# -*- coding: utf-8 -*-
"""정기점검 최종보고서 — 어플에서 만든 초안을 받아 PC 에서 마무리 (StrCAD 런처 첫 화면의 '정기점검' 카드)

app.py 목록 → server.py 편집 창(web/) → edit.py 고치기 · ai.py AI와 작업
draft.py 받기 · 저장 → content.py 글 · 빠진 것 → report.py 쪽 나누기 → out_doc.py 한글 · 워드, out_pdf.py PDF
"""


def open_inspection_report(parent=None, username=""):
    from .app import open_inspection_report as _open
    return _open(parent, username)
