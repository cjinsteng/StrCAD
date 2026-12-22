"""도면 바탕 그림 파일 — 온전한지 보기 · 저장"""
import os

from cad_analysis.survey import sheets as SH
import strsv_util as U


def test_photo_with_camera_trailer_is_ok(home):
    """갤럭시 사진처럼 끝에 카메라 정보가 붙은 파일은 깨진 것이 아님 → 조사 파일의 줄인 그림으로 바꾸지 않음"""
    p = home / "a.jpg"
    p.write_bytes(U.png() + b"SEFT" * 100)
    assert SH.image_ok(str(p))
    p.write_bytes(U.png()[:500])
    assert not SH.image_ok(str(p))


def test_store_keeps_existing_good_image(home):
    a = SH.store_bytes(U.png(800, 600), "sh_a")
    size = os.path.getsize(a)
    b = SH.store_bytes(U.png(), "sh_a")
    assert a != b and os.path.getsize(a) == size
    assert SH.store_bytes(U.png(800, 600), "sh_a") == a
