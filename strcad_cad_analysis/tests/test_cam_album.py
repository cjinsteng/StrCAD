"""(v2.120) 앱 안 카메라 [사진첩] 비율 = PC 한글 사진첩의 사진 칸 — 찍은 사진이 칸에 꽉 차는지"""
import os
import re

import pytest
from PIL import Image

from cad_analysis.survey import report_out as RO

MOBILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mobile")


def _album_mm():
    s = open(os.path.join(MOBILE, "js", "camera.js"), encoding="utf-8").read()
    return tuple(int(v) for v in re.search(r"ALBUM_MM = \[(\d+), (\d+)\]", s).groups())


def _placed(tmp_path, size):
    """그 크기의 사진을 사진첩에 넣었을 때 종이에서의 (가로, 세로) mm"""
    docx = pytest.importorskip("docx")
    ph, out = str(tmp_path / "p.jpg"), str(tmp_path / "a.docx")
    Image.new("RGB", size, "gray").save(ph)
    RO.write_album_docx(out, [("손상현황", [{"photo": ph, "loc": "1층", "body": "균열"}])], log=lambda m: None)
    s = docx.Document(out).inline_shapes[0]
    return s.width.mm, s.height.mm


def test_album_cell_is_filled(tmp_path):
    w, h = _album_mm()
    assert _placed(tmp_path, (w * 20, h * 20)) == pytest.approx((w, h), abs=0.1)
    # 칸 크기 자체도 같은지: 옆으로 긴 사진은 가로가, 위로 긴 사진은 세로가 칸에 닿음
    assert _placed(tmp_path, (3000, 1000))[0] == pytest.approx(w, abs=0.1)
    assert _placed(tmp_path, (1000, 3000))[1] == pytest.approx(h, abs=0.1)


@pytest.mark.parametrize("view", [(412, 900), (360, 740), (1280, 800)])
def test_camera_album_ratio(view):
    pw = pytest.importorskip("playwright.sync_api")
    import functools
    import http.server
    import threading

    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Q, directory=MOBILE))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    errs = []
    try:
        with pw.sync_playwright() as p:
            b = p.chromium.launch(args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"])
            pg = b.new_page(viewport={"width": view[0], "height": view[1]}, service_workers="block")
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(f"http://127.0.0.1:{srv.server_address[1]}/index.html")
            pg.evaluate("document.querySelector('#login').classList.add('hidden')")
            ready = "() => { const v = document.querySelector('.cam-video'); return v && v.videoWidth > 0; }"
            pg.evaluate("() => { window._f = CAM.burst({ multi: true }); return 0; }")
            pg.wait_for_function(ready)
            pg.click(".cam-ratio [data-r=album]")
            box = pg.locator(".cam-sq").bounding_box()
            w, h = _album_mm()
            assert box["width"] / box["height"] == pytest.approx(w / h, abs=0.01)
            pg.click(".cam-shutter")
            pg.wait_for_selector(".cam-th")
            # 단추가 화면 밖으로 나가거나 서로 겹치지 않는지
            r = [pg.locator(q).bounding_box() for q in (".cam-ratio", ".cam-shutter", ".cam-ok")]
            assert r[0]["x"] >= 0 and r[2]["x"] + r[2]["width"] <= view[0]
            assert r[0]["x"] + r[0]["width"] <= r[1]["x"] and r[1]["x"] + r[1]["width"] <= r[2]["x"]
            if os.environ.get("CAM_SHOT"):
                pg.wait_for_timeout(2600)
                pg.screenshot(path=os.path.join(os.environ["CAM_SHOT"], f"cam_{view[0]}.png"))
            pg.click(".cam-ok")
            sz = pg.evaluate("async () => { const f = await window._f, i = await createImageBitmap(f[0]); return [f.length, i.width, i.height]; }")
            assert sz[0] == 1 and sz[1] / sz[2] == pytest.approx(w / h, abs=0.01)
            pg.evaluate("() => { window._f = CAM.burst({ multi: true }); return 0; }")          # 고른 비율은 다음에도 그대로
            pg.wait_for_function(ready)
            assert pg.get_attribute(".cam-ratio [data-r=album]", "aria-pressed") == "true"
            b.close()
    finally:
        srv.shutdown()
        srv.server_close()
    assert not errs
