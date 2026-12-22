"""도면 종류 — PC BDOI 'Works › 도면보기' 와 어플 '도면 LIST' 가 같이 쓰는 분류 (여기만 고치면 둘 다 바뀜).

어플에는 조사 파일을 내보낼 때 meta sheet_cats 로 같은 순서를 보냄 (link/sync.py export_package).
"""
from __future__ import annotations

SHEET_TYPES = ("구조평면도", "건축평면도", "일람표", "단면도", "주심도", "전차도면")      # 늘 보이는 종류 (순서대로)
UNSET = "미정"                                                                # 어플에서 분류를 정하지 않은 도면 — 늘 맨 뒤
APP_NAMES = {"평면도(구조)": "구조평면도", "평면도(건축)": "건축평면도"}             # PC 없이 어플에서 시작한 조사의 분류 이름


def norm(cat):
    """어플 분류 이름 → PC 도면 종류 (비었으면 '미정')"""
    cat = (cat or "").strip()
    return APP_NAMES.get(cat, cat) or UNSET


def ordered(*extra):
    """기본 종류 + 추가한 종류(중복 · '미정' 빼고)"""
    out = list(SHEET_TYPES)
    for lst in extra:
        for t in lst or ():
            t = norm(t)
            if t != UNSET and t not in out:
                out.append(t)
    return out
