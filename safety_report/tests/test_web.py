"""보고서 창을 진짜 브라우저로: web.js 를 돌림 (node 와 playwright 가 있어야 함)"""
import os
import subprocess
import threading
import urllib.error
import urllib.request

import pytest

from safety_report.app import Session

from .conftest import ch7, ch8
from .test_book import edit


def test_screen(book, tmp_path):
    a, b = ch7(tmp_path / "10. 7jang.hwpx", more=2), ch8(tmp_path / "11. 8jang.hwpx")
    odd = tmp_path / "scan.pdf"
    from PIL import Image
    Image.new("RGB", (200, 200), "#fff").save(odd)
    S = Session(book, opener=lambda p: threading.Timer(.4, edit, (p,)).start())             # 한글에서 고쳐 저장한 것처럼
    url = S.start()
    try:
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(url.split("?")[0] + "api/state")                        # 열쇠 없이는 못 봄
        r = subprocess.run(["node", os.path.join(os.path.dirname(__file__), "web.js"), url, a, b, str(odd)], capture_output=True, text=True, timeout=90)
    except FileNotFoundError:
        pytest.skip("node 없음")
    finally:
        S.stop()
    if "Cannot find module 'playwright'" in r.stderr:
        pytest.skip("playwright 없음")
    bad = [x for x in r.stdout.splitlines() if not x.startswith("ok")]
    assert r.returncode == 0 and not bad and "오류 없음" in r.stdout, "\n".join(bad) + r.stderr
