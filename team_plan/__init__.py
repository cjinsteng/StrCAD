# -*- coding: utf-8 -*-
"""일정관리 — 업무홈 · 캘린더(연간 · 월간 · 주간표).  StrCAD 런처 첫 화면의 '일정관리' 카드

자료는 어플의 일정관리와 같은 것 (mobile/js/team.js → 계정 서버의 team_sync).  창과 서버 길은 pc_web/ 의 것을 씀
web/board.js 전체일정표(회사에 하나, A4 가로 인쇄) · web/week.js 주간표 · web/home.js 업무홈과 연간 · web/plan_pc.css 모양 · 월간과 일정 넣는 창은 어플의 mobile/modules/plan/app.js, _shared/team-ui.js
"""
import os

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")


def make_host(account=None, folder=None):
    from pc_web.host import Host
    return Host("plan", WEB, account=account, folder=folder)


def open_team_plan(parent=None, on_module=None, data=None):
    """data = 정기점검 창이 열어 달라며 보낸 값"""
    from pc_web.door import Door
    host = make_host()
    if data is not None:
        host.send("insp", data)
    return Door(parent, host, "일정관리", on_module=on_module)
