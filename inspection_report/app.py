# -*- coding: utf-8 -*-
"""정기점검 창 띄우기 (StrCAD 런처 첫 화면의 '정기점검')

home.py + web/home.*   보고서 목록 · 용역관리 · 기성관리 → 보고서를 열면 server.py + web/index.html(편집 화면)
여기는 그 창들이 떠 있는 동안의 작은 안내 창 (pc_web/door.py)
"""
from pc_web.door import Door

from .home import Home


class InspDoor(Door):
    def tick(self):
        """첫 창과 보고서 창이 모두 닫히면 끝"""
        self.host.reap()
        n = len(self.host.reps)
        if n and self.host.closed():
            self.msg.config(text=f"보고서 창 {n}개가 열려 있습니다.\n고친 것은 바로 저장됩니다.")
        return not n and self.host.closed()


def open_inspection_report(parent=None, username="", data=None, on_module=None, store=None, account=None):
    """data = 다른 창이 보낸 값 {tab, job, round, rep …} (home.js 가 받음)"""
    home = Home(store, account)
    if data:
        home.send("plan", data)
    return InspDoor(parent, home, "정기점검", on_module)
