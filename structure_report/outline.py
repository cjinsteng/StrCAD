# -*- coding: utf-8 -*-
"""
구역별 보고서 흐름 (목차 편집 반영)

template.PART_PAGES 의 블록을 한 줄로 이어 붙인 뒤, 구역(part)에 저장된 목차 편집을 적용한다.
  part["hidden"]  : 뺀 절 id 목록 (하위 절도 함께 빠짐)
  part["titles"]  : {절 id: 바꾼 제목}
  part["custom"]  : 추가한 절 [{"id": "c1", "title": "...", "level": 2|3, "after": 절 id}]
  part["newpage"] : 새 쪽에서 시작할 절 id 목록
절 번호는 보이는 절 순서대로 자동으로 매긴다 (뺀 절은 번호를 차지하지 않음).
절 id 는 처음 틀의 번호("1.7.1")이거나 추가한 절의 "c1" — 입력값 key 와 무관하므로 번호가 바뀌어도 값은 그대로.

출력 블록 (layout · export 공용)
  ("divider", 번호, 제목, id)
  ("h", level, 번호, 제목, id, 새쪽여부)      level 1~3 (번호 있는 제목)
  그 밖의 블록은 template 과 같음 (h level 4 = 번호 없는 소제목)
"""
from . import template as T

CUSTOM_BLOCKS = [("field", "{cid}_text"), ("table", "{cid}_tbl"), ("image", "{cid}_img"), ("files", "{cid}_files")]


def _head(b):
    """제목 블록이면 (id, level), 아니면 None"""
    if b[0] == "divider":
        return b[1], 1
    if b[0] == "h" and b[1] <= 3 and b[2]:
        return b[2], b[1]
    return None


def raw_blocks(part):
    """틀 블록 + 추가한 절 (아직 빼기·번호 적용 전)"""
    out = [b for _, blocks in T.PART_PAGES for b in blocks]
    for c in part.get("custom", []):
        cid, lv = c["id"], int(c.get("level", 2))
        i = next((k for k, b in enumerate(out) if _head(b) and _head(b)[0] == c.get("after")), None)
        if i is None:
            j = len(out)
        else:
            alv = _head(out[i])[1]
            # 같은 수준이든 하위 절이든 그 절(하위 절 포함)이 끝나는 곳에 넣음
            j = next((k for k in range(i + 1, len(out)) if _head(out[k]) and _head(out[k])[1] <= alv), len(out))
        new = [("h", lv, cid, c.get("title") or "새 절")] + [(k, f.format(cid=cid)) for k, f in CUSTOM_BLOCKS]
        out[j:j] = new
    return out


def stream(part):
    """→ (blocks, headings)
    blocks  : 화면·Word 에 낼 블록 (뺀 절 제외, 번호·제목 적용)
    headings: 목차 편집용 [{"id","level","no","title","hidden","custom","newpage","parent_hidden"}] (뺀 절 포함)"""
    hidden = set(part.get("hidden", []))
    titles = part.get("titles", {})
    newpage = set(part.get("newpage", []))
    customs = {c["id"] for c in part.get("custom", [])}
    cnt = [0, 0, 0]
    skip = None
    blocks, heads = [], []
    for b in raw_blocks(part):
        h = _head(b)
        if h:
            hid, lv = h
            if skip is not None and lv > skip:
                heads.append(dict(id=hid, level=lv, no="", title=titles.get(hid, b[2] if b[0] == "divider" else b[3]),
                                  hidden=hid in hidden, custom=hid in customs, newpage=hid in newpage,
                                  parent_hidden=True))
                continue
            skip = None
            title = titles.get(hid) or (b[2] if b[0] == "divider" else b[3])
            if hid in hidden:
                heads.append(dict(id=hid, level=lv, no="", title=title, hidden=True, custom=hid in customs,
                                  newpage=hid in newpage, parent_hidden=False))
                skip = lv
                continue
            cnt[lv - 1] += 1
            for k in range(lv, 3):
                cnt[k] = 0
            no = ".".join(str(c) for c in cnt[:lv])
            heads.append(dict(id=hid, level=lv, no=no, title=title, hidden=False, custom=hid in customs,
                              newpage=hid in newpage, parent_hidden=False))
            if b[0] == "divider":
                blocks.append(("divider", no, title, hid))
            else:
                blocks.append(("h", lv, no, title, hid, hid in newpage))
            continue
        if skip is not None:
            continue
        blocks.append(b)
    return blocks, heads


def chapters(blocks):
    """divider 단위로 나눔 → [(divider 블록, [내용 블록…])]"""
    out = []
    for b in blocks:
        if b[0] == "divider":
            out.append((b, []))
        elif out:
            out[-1][1].append(b)
        else:
            out.append((None, [b]))
    return out
