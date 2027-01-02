# -*- coding: utf-8 -*-
"""AI 의 제안을 [적용] 하기 전에 보고서 모습으로 보기 (web/trial.js 가 그림)

show(ai.Helper, n)     n = 제안 번호 또는 all:말 번호 → {"a": 지금 모습, "b": 그 말의 제안을 모두 넣은 모습, "edits": [제안마다 바뀌는 문단]}
보고서를 베낀 것(clone)에 진짜 [적용] 과 같은 길(Hands.apply)로 넣어 보므로 쪽 넘김 · 번호 · 차례까지 적용한 뒤와 같음.  원래 것은 건드리지 않음
"""
import copy
import threading
from types import SimpleNamespace

from inspection_report.ai_edit import Late
from inspection_report.draft import DraftError

from .paper import Look


def clone(E):
    """따로 고쳐도 되는 Edit.  문단은 고칠 때 떠서 쓰므로(Edit.el) 그대로 같이 씀"""
    T = copy.copy(E)
    T.lock, T.blocks, T.past, T.next, T.sent, T.tx = threading.RLock(), list(E.blocks), [], [], {}, None
    T.files, T.head, T._var, T._txt, T._html, T._was, T._pages = dict(E.files), copy.deepcopy(E.head), dict(E._var), dict(E._txt), dict(E._html), {}, (None,)
    T.look = Look(T.files, T.head)                                     # 글자 모양을 더할 수 있으므로 머리도 따로
    T.look.src = E.look.src
    for k in ("_shape", "_par", "_line", "_unit", "_cell"):            # 이미 잰 너비는 다시 재지 않음
        setattr(T.look.lay, k, dict(getattr(E.look.lay, k)))
    return T


def _view(E):
    return {k: v for k, v in E.view(0).items() if k in ("pages", "info", "sides", "down", "over", "html", "paper", "css")}


def _near(L, ids, i):
    """차례 L 에서 i 의 앞쪽으로 ids 에 든 첫 것 (없으면 뒤쪽)"""
    at = L.index(i)
    return next((x for x in L[at::-1] if x in ids), None) or next((x for x in L[at:] if x in ids), None)


def show(H, n):
    """H = 장 편집의 AI (Helper)"""
    E = H.S.E
    n = str(n)
    m = next((m for i, m in enumerate(H.msgs) if n == f"all:{i}" or n.isdigit() and int(n) in m.get("edits", ())), None)
    todo = [i for i in (m or {}).get("edits", ()) if not H.edits[i]["state"]]
    if not todo:
        raise DraftError("이미 적용했거나 쓰지 않기로 한 제안입니다.")
    T = clone(E)
    hand = copy.copy(H.hand)
    hand.S = SimpleNamespace(E=T)
    mine = {i: copy.deepcopy(H.edits[i]) for i in m["edits"]}
    out, did, order = [], {i for i in m["edits"] if H.edits[i]["state"] == "done"}, [b.id for b in E.blocks]
    for i in m["edits"]:
        if i not in todo:
            continue
        e, was, late, bad = mine[i], T.blocks, "", ""
        spot = hand.spot(e)
        mates = [mine[j] for j in m["edits"] if j < i and j in did]
        try:
            try:
                hand.apply(e, object(), mates)
            except Late as x:
                if not x.can:
                    raise
                late = str(x)
                hand.apply(e, object(), mates, True)
            did.add(i)
        except DraftError as x:
            bad = str(x)
        a, b = {x.id: x.el for x in was}, {x.id: x.el for x in T.blocks}
        new, gone = [k for k in b if k not in a], [k for k in a if k not in b]
        chg = [k for k in b if k in a and b[k] is not a[k]]
        if e["kind"] == "move" and not bad:
            new, gone = new + e["ids"], gone + e["ids"]
        k = spot.split("/")[0]
        main = (new or gone or [None])[0] or (int(k) if k.isdigit() and int(k) in chg else (chg or [None])[0])
        out.append({"n": i, "what": H.kinds[e["kind"]][0], "where": e["where"], "why": e["why"], "late": late, "bad": bad, "new": new, "gone": gone, "chg": [x for x in chg if x not in new], "main": main, "seq": [x.id for x in was]})
    last = [b.id for b in T.blocks]
    for x in out:                                                      # 눌렀을 때 갈 곳: [지금 쪽의 문단, 바뀐 뒤 쪽의 문단]
        def spots(k, x=x):
            seq = x["seq"] if k in x["seq"] else last
            left = k if k in order else k in seq and _near(seq, set(order), k) or None
            right = k if k in last else k in seq and _near(seq, set(last), k) or None
            return [left, right]
        L = [x["main"]] + [k for k in x["chg"] if k != x["main"] and k not in x["gone"]] if x["main"] else []
        x["go"] = [s for s in map(spots, L) if any(s)]
        del x["seq"], x["main"]
    return {"m": H.msgs.index(m), "a": _view(copy.copy(E)), "b": _view(T), "edits": out}
