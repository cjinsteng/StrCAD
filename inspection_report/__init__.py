# -*- coding: utf-8 -*-
"""정기점검 — PC 에서 보고서를 새로 만들거나 어플 초안을 받아 마무리하고, 용역 · 기성을 관리 (StrCAD 런처 첫 화면의 '정기점검' 카드)

app.py 창 띄우기 → home.py + web/home.* 보고서 목록 · 용역관리 · 기성관리 → server.py + web/index.html 보고서 편집 창 → edit.py 고치기 · ai.py AI와 작업
draft.py 받기 · 저장 → content.py 글 · 빠진 것 → report.py 쪽 나누기 → out_doc.py 한글 · 워드, out_pdf.py PDF
"""


def open_inspection_report(parent=None, username="", **k):
    from .app import open_inspection_report as _open
    return _open(parent, username, **k)
