# -*- coding: utf-8 -*-
"""PDF 를 편집 창과 같은 모양의 창(web/pdf.html)에 원본 그대로 보임

sizes(파일) → [(너비, 높이) px]      page(파일, n, 배율) → JPEG 바이트.  PDF 의 글은 이 창에서 고칠 수 없음
"""
import io
import os
import threading

LOCK = threading.Lock()                                                # pdfium 은 한 번에 하나만
_doc = {}                                                              # 마지막에 연 것 하나 {열쇠: PdfDocument}
SIDE = 5000                                                            # 그림 한 변의 최대(px).  큰 도면이 메모리를 다 쓰지 않게


def _open(path):
    import pypdfium2
    k = path, os.stat(path).st_mtime_ns
    if k not in _doc:
        for d in _doc.values():
            d.close()
        _doc.clear()
        with open(path, "rb") as f:                                    # 파일을 붙잡지 않게 (다른 프로그램에서 저장할 수 있게)
            _doc[k] = pypdfium2.PdfDocument(f.read())
    return _doc[k]


def sizes(path):
    with LOCK:
        d = _open(path)
        return [tuple(round(v * 96 / 72, 1) for v in d.get_page_size(i)) for i in range(len(d))]


def page(path, n, zoom=1.0):
    with LOCK:
        d = _open(path)
        if not 0 <= n < len(d):
            raise ValueError("없는 쪽")
        w, h = d.get_page_size(n)
        z = min(max(.3, min(4.0, zoom)) * 96 / 72, SIDE / max(w, h))
        p = d[n]
        im = p.render(scale=z).to_pil().convert("RGB")
        p.close()
    b = io.BytesIO()
    im.save(b, "JPEG", quality=92, subsampling=0)
    return b.getvalue()
