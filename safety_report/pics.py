# -*- coding: utf-8 -*-
"""보고서에 든 그림을 폴더에 모음

gather(B)     <과업 데이터 폴더>/보고서 그림/<과업> <건물>/<장>/001 그림 4.1 ….jpg      → (폴더, 그림 수, 못 꺼낸 글들)
그림마다 이름은 그림 제목 · 사진 밑의 글에서 가져옴.   JPG 와 PNG 는 들어 있던 그대로, 나머지(BMP · WMF · 캐드 개체 …)는 PNG 로
다시 모을 때는 그 사이 새로 보낸 장만 다시 꺼냄 (폴더의 .strcad.json 에 적어 둔 판 번호와 견줌).  사람이 그 폴더에 넣은 다른 파일은 건드리지 않음
"""
import contextlib
import hashlib
import io
import itertools
import os
import re

from PIL import Image

from . import metafile
from .book import _safe
from .hwpx_tpl import HC, HP, Hwpx, _parse
from .outline import text
from .share import BookError, mutex, read, write

HEAD = re.compile(r"^\s*(\d{1,2}\.\d{1,2}(\.\d{1,2})?)\.?\s+(\S.{0,60})$")
CAP = re.compile(r"^\s*[<\[【(]?\s*(그림|사진)\s*[\d.\-]+\s*[>\]】)]?")
NOTE = ".strcad.json"


def _words(ps):
    return " ".join(s for p in ps for s in [text(p).strip()] if s)


def _near_cell(p):
    """표 안의 사진: 같은 칸의 글, 바로 아래 칸, 바로 위 칸의 글"""
    tc = next(p.iterancestors(f"{HP}tc"), None)
    if tc is None:
        return ""
    s = _words(tc.iterfind(f"{HP}subList/{HP}p"))
    if s:
        return s
    tb = next(tc.iterancestors(f"{HP}tbl"))
    a, sp = tc.find(f"{HP}cellAddr"), tc.find(f"{HP}cellSpan")
    r, c, n = int(a.get("rowAddr")), int(a.get("colAddr")), int(sp.get("rowSpan"))
    for want in (r + n, r - 1):
        for x in tb.iterfind(f"{HP}tr/{HP}tc"):
            b, q = x.find(f"{HP}cellAddr"), x.find(f"{HP}cellSpan")
            if int(b.get("rowAddr")) == want and int(b.get("colAddr")) <= c < int(b.get("colAddr")) + int(q.get("colSpan")):
                s = _words(x.iterfind(f"{HP}subList/{HP}p"))
                if s:
                    return s
    return ""


def _has(p):
    return p.find(f".//{HP}pic") is not None or p.find(f".//{HP}ole") is not None


def find(doc):
    """문서의 차례대로 [(그림 번호, 이름)]"""
    T = [p for s in doc.secs.values() for p in s.findall(f"{HP}p")]
    out, seen = [], set()
    for i, top in enumerate(T):
        for x in top.iter(f"{HP}pic", f"{HP}ole"):
            e = x if x.tag == f"{HP}ole" else x.find(f"{HC}img")
            k = e.get("binaryItemIDRef") if e is not None else None
            if not k or k in seen:
                continue
            seen.add(k)
            p = next(x.iterancestors(f"{HP}p"))
            cap = next((c for y in (x, *x.iterancestors()) for c in [y.find(f"{HP}caption")] if c is not None and y.tag != f"{HP}p"), None)
            s = _words(cap.iterfind(f"{HP}subList/{HP}p")) if cap is not None else ""
            s = s or _near_cell(p)
            if not s:                                                  # 바로 아래(없으면 위)의 <그림 4.1> …
                after = list(itertools.takewhile(lambda q: not _has(q), T[i + 1:i + 3]))
                above = [q for j, q in ((j, T[j]) for j in (i - 1, i - 2) if j >= 0) if not (_has(q) or j and _has(T[j - 1]))]       # 앞 그림의 제목은 빼고
                L = [text(q) for q in (*after, top, *above)]
                s = next((q for q in L if CAP.match(q)), "") or text(p).strip() or next((q for q in L[:2] if re.match(r"\s*[<\[【(]", q) and len(q) < 60), "")
                s = s or next((m[3] for q in reversed(T[:i + 1]) if (m := HEAD.match(text(q)))), "")      # 없으면 그 절의 제목
            out.append((k, s))
    return out


def _name(s):
    s = re.sub(r"^\s*[<\[【]\s*(.*?)\s*[>\]】]", r"\1 ", s)
    s = re.sub(r"\s+", " ", s).strip(" .-<>[]")
    return re.sub(r" +", " ", _safe(s))[:50].strip(" .") if s else ""


def _bytes(b):
    """→ (바이트, 확장자)"""
    if b[:3] == b"\xff\xd8\xff":
        return b, ".jpg"
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return b, ".png"
    if metafile.is_wmf(b) or metafile.is_emf(b) or metafile.OLE2 in b[:64]:
        return metafile.png(b), ".png"
    with Image.open(io.BytesIO(b)) as im:
        o = io.BytesIO()
        (im if im.mode in ("RGB", "RGBA", "L", "P", "1") else im.convert("RGB")).save(o, "PNG")
        return o.getvalue(), ".png"


def pull(path, folder):
    """파일 하나의 그림을 folder 에 → ([파일 이름], 못 꺼낸 수)"""
    d = Hwpx(path)
    F = {n: b for n, b, _ in d.files}
    hpf = _parse(F["Contents/content.hpf"]) if "Contents/content.hpf" in F else None
    bins = {} if hpf is None else {x.get("id"): x.get("href") for x in hpf.iter("{http://www.idpf.org/2007/opf/}item")}
    names, bad, had = [], 0, set()
    for k, s in find(d):
        b = F.get(bins.get(k) or "")
        if b is None:
            bad += 1
            continue
        h = hashlib.sha1(b).digest()
        if h in had:                                                   # 같은 그림을 여러 번 쓴 것
            continue
        had.add(h)
        try:
            b, ext = _bytes(b)
        except (ValueError, OSError, Image.DecompressionBombError):
            bad += 1
            continue
        n = f"{len(names) + 1:03d} {_name(s) or '그림'}{ext}"
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, n), "wb") as f:
            f.write(b)
        names.append(n)
    return names, bad


def place(B):
    return os.path.join(B.folder, "보고서 그림", _safe(f"{B.task} {B.building}")[:80].strip() + f" ({B.uid[-4:]})")


def gather(B):
    root = place(B)
    note = os.path.join(root, NOTE)
    bad = []
    with mutex(note, 120):
        was, now = read(note, {}), {}
        for p in B.parts.L:
            path = B.path(p.id)
            if not path or not path.lower().endswith(".hwpx"):
                continue
            folder = _safe(f"{p.no}. {p.name}" if p.kind != "부록" else B.parts.label(p.id))
            o = was.pop(p.id, None)
            v = B.info(p.id)["files"][-1]["v"]
            if o and o["v"] == v and o["dir"] == folder and all(os.path.isfile(os.path.join(root, folder, n)) for n in o["files"]):
                now[p.id] = o
            else:
                if o:
                    _clear(root, o)
                try:
                    names, n = pull(path, os.path.join(root, folder))
                except (OSError, ValueError, KeyError) as e:
                    raise BookError(f"'{B.parts.label(p.id)}'의 그림을 꺼내지 못했습니다. ({e})") from e
                now[p.id] = {"v": v, "dir": folder, "files": names, "bad": n}
            if now[p.id]["bad"]:
                bad.append(f"{B.parts.label(p.id)} {now[p.id]['bad']}개")
            write(note, {**was, **now})
        for o in was.values():                                         # 목록에서 지운 장
            _clear(root, o)
        write(note, now)
    return root, sum(len(x["files"]) for x in now.values()), bad


def _clear(root, o):
    """예전에 꺼낸 것만 지움"""
    d = os.path.join(root, o["dir"])
    for n in o["files"]:
        with contextlib.suppress(OSError):
            os.remove(os.path.join(d, n))
    with contextlib.suppress(OSError):
        os.rmdir(d)
