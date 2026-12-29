# -*- coding: utf-8 -*-
"""PC 에서 앱의 화면 조각과 팀 자료를 쓰는 창 (정기점검 · 일정관리가 같이 씀)

host.py  이 PC 안에서만 여는 작은 서버(Web) + 앱 자료를 쓰는 창(Host) + 엣지 앱 창 띄우기(open_window)
door.py  창이 떠 있는 동안 뒤에서 지켜보는 것 (Tkinter, 화면 창을 못 띄웠을 때만 보임)
web/pc.js  앱의 STR · ACC 와 같은 것을 PC 에 맞게 만들어 줌 → mobile/js/team.js 와 modules/_shared/team-ui.js 를 그대로 씀
"""
