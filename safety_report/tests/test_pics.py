"""윈도우 메타파일 · 개체를 그림으로, 그림 모으기"""
import io
import os
import struct
import zipfile

import pytest
from PIL import Image

from safety_report import metafile, pics
from safety_report.app import Session
from safety_report.edit import Edit
from safety_report.hwpx_tpl import HC, HP

from .conftest import para, write


def rec(f, *v, tail=b""):
    b = struct.pack(f"<{len(v)}h", *v) + tail
    b += b"\0" * (len(b) % 2)
    return struct.pack("<IH", 3 + len(b) // 2, f) + b


def dib(w, h, c):
    row = bytes(c[::-1]) * w
    return struct.pack("<IiiHHIIiiII", 40, w, h, 1, 24, 0, 0, 0, 0, 0, 0) + (row + b"\0" * (-len(row) % 4)) * h


def wmf(*R):
    """200 × 100 짜리"""
    b = b"".join([rec(0x0103, 8), rec(0x020B, 0, 0), rec(0x020C, 100, 200), *R, rec(0)])
    return struct.pack("<HHHIHIH", 1, 9, 0x300, 9 + len(b) // 2, 4, 50, 0) + b


RED = rec(0x02FC, 0, 255, 0, 0) + rec(0x012D, 0)                       # 빨간 붓


def at(b, x, y):
    im = Image.open(io.BytesIO(metafile.png(b))).convert("RGB")
    return im.getpixel((int(im.width * x), int(im.height * y)))


def near(a, b):
    return all(abs(x - y) < 40 for x, y in zip(a, b))


def test_wmf():
    b = wmf(RED, rec(0x041B, 50, 100, 0, 0), rec(0x0325, 2, 150, 0, 150, 100), rec(0x0B41, 0x20, 0xCC, 10, 10, 0, 0, 40, 40, 55, 5, tail=dib(10, 10, (0, 0, 255))))
    im = Image.open(io.BytesIO(metafile.png(b)))
    assert im.size == (2200, 1100)
    assert near(at(b, .25, .25), (255, 0, 0)) and near(at(b, .1, .75), (0, 0, 255)) and near(at(b, .6, .6), (255, 255, 255)) and not near(at(b, .7502, .5), (255, 255, 255))
    hole = wmf(RED, rec(0x0538, 2, 4, 4, 0, 0, 200, 0, 200, 100, 0, 100, 50, 25, 150, 25, 150, 75, 50, 75))
    assert near(at(hole, .1, .5), (255, 0, 0)) and near(at(hole, .5, .5), (255, 255, 255))                  # 겹친 곳은 비움
    t = wmf(rec(0x02FB, -40, 0, 0, 0, 400, 0, (129 << 8) - 65536, 0, 0, tail="굴림".encode("cp949") + b"\0\0"), rec(0x012D, 0), rec(0x0A32, 10, 10, 4, 0, tail="도면".encode("cp949")))
    g = Image.open(io.BytesIO(metafile.png(t))).convert("L")
    assert g.crop((0, 0, 1000, 600)).getextrema()[0] < 80 and g.crop((1400, 0, 2200, 1100)).getextrema()[0] == 255
    for bad in (b"", b"x" * 90, b[:30], metafile.OLE2 + b"\0" * 600):
        try:
            metafile.png(bad)
        except ValueError:
            pass


def test_emf():
    def r(t, b=b""):
        return struct.pack("<II", t, 8 + len(b)) + b
    h = struct.pack("<8i", 0, 0, 199, 99, 0, 0, 20000, 10000) + b" EMF" + struct.pack("<IIIHHIII", 0x10000, 0, 0, 3, 0, 0, 0, 0) + struct.pack("<4i", 200, 100, 200, 100)
    body = r(39, struct.pack("<II", 1, 0) + bytes((0, 128, 0, 0)) + struct.pack("<I", 0)) + r(37, struct.pack("<I", 1)) + r(43, struct.pack("<4i", 0, 0, 100, 100)) + r(14, b"\0" * 12)
    b = r(1, h) + body
    assert metafile.is_emf(b) and near(at(b, .25, .5), (0, 128, 0)) and near(at(b, .75, .5), (255, 255, 255))


PIC = ('<hp:pic id="7" zOrder="0"><hp:orgSz width="7500" height="3750"/><hp:curSz width="7500" height="3750"/><hp:renderingInfo><hc:transMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/><hc:scaMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/><hc:rotMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/></hp:renderingInfo>'
       '<hc:img binaryItemIDRef="{}"/><hp:imgClip left="0" right="7500" top="0" bottom="3750"/><hp:imgDim dimwidth="7500" dimheight="3750"/><hp:sz width="7500" height="3750"/><hp:pos treatAsChar="1"/><hp:outMargin left="0" right="0" top="0" bottom="0"/></hp:pic>')
OLE = ('<hp:ole id="9" zOrder="3" binaryItemIDRef="ole3"><hp:orgSz width="7200" height="7200"/><hp:curSz width="15000" height="7500"/><hp:sz width="15000" height="7500"/><hp:pos treatAsChar="1"/><hp:outMargin left="0" right="0" top="100" bottom="0"/></hp:ole>')


def doc(path, files, *body):
    """그림이 든 작은 파일.  files = {번호: (이름, 바이트)}"""
    write(path, *body)
    with zipfile.ZipFile(path, "a") as z:
        for n, b in files.values():
            z.writestr("BinData/" + n, b)
        z.writestr("Contents/content.hpf", '<opf:package xmlns:opf="http://www.idpf.org/2007/opf/"><opf:manifest>' + "".join(f'<opf:item id="{k}" href="BinData/{n}" media-type="x"/>' for k, (n, _) in files.items()) + "</opf:manifest></opf:package>")
    return str(path)


def img(kind, c="green"):
    o = io.BytesIO()
    Image.new("RGB", (40, 20), c).save(o, kind)
    return o.getvalue()


@pytest.fixture()
def one(tmp_path, monkeypatch):
    """JPG · WMF · 개체(캐드처럼 WMF 가 든 것)"""
    real = metafile.inside                                             # OLE 파일을 만드는 도구가 없어 안을 여는 것만 흉내
    monkeypatch.setattr(metafile, "inside", lambda b: real(b) if metafile.OLE2 not in b[:64] else b.split(b"MODEL", 1)[1])
    draw = wmf(RED, rec(0x041B, 100, 200, 0, 0))
    F = {"image1": ("image1.jpg", img("JPEG")), "image2": ("image2.wmf", draw), "ole3": ("ole3.ole", metafile.OLE2 + b"MODEL" + draw), "image4": ("image4.bmp", img("BMP"))}
    return doc(tmp_path / "a.hwpx", F, para("1.1 개 요", 0), para(inner=PIC.format("image1"), y=2000), para("&lt;그림 1.1&gt; 전경", 6000), para(inner=PIC.format("image2"), y=8000), para("본문", 12000), para(inner=OLE, y=14000), para("&lt;그림 1.2&gt; 도면 / 단면", 22000),
               para(inner=PIC.format("image4"), y=24000), para("[사진 1] 기둥", 28000), para(inner=PIC.format("image1"), y=30000))


def test_show(one, tmp_path):
    """편집 창에서 보이고, 개체도 다른 그림으로 바꿀 수 있음"""
    E = Edit(one)
    v = str(E.view()["html"])
    assert "한글에서" not in v and v.count("<image ") == 5
    for k in ("image2", "ole3"):
        b, kind = E.img(k)
        assert kind == "image/png" and near(Image.open(io.BytesIO(b)).convert("RGB").getpixel((500, 500)), (255, 0, 0))
    i = next(b.id for b in E.blocks if b.el.find(f".//{HP}ole") is not None)
    f = tmp_path / "new.png"
    f.write_bytes(img("PNG", "blue"))
    E.run(lambda: E.op_pic({"b": i, "z": "9", "v": "file", "file": str(f)}))
    p = E.blocks[E.at(i)].el
    x = p.find(f".//{HP}pic")
    assert p.find(f".//{HP}ole") is None and x.get("id") == "9" and x.find(f"{HP}sz").get("width") == "15000" and x.find(f"{HP}outMargin").get("top") == "100"
    b, kind = E.img(x.find(f"{HC}img").get("binaryItemIDRef"))
    assert kind == "image/jpeg"
    E.save()
    assert "한글에서" not in str(Edit(one).view()["html"])


def test_gather(book, one, tmp_path):
    book.put("04", one, "1장.hwpx")
    root, n, bad = pics.gather(book)
    d = os.path.join(root, "04. 제2편 1장. 시설물 개요")
    assert n == 4 and not bad and sorted(os.listdir(d)) == ["001 그림 1.1 전경.jpg", "002 개 요.png", "003 그림 1.2 도면 단면.png", "004 사진 1 기둥.png"]
    with open(os.path.join(d, "001 그림 1.1 전경.jpg"), "rb") as f:
        assert f.read() == img("JPEG")
    went = []
    assert "그림 4개" in Session(book, opener=went.append).do({"op": "pics"})["say"] and went == [root]
    mine = os.path.join(d, "내가 넣은 것.txt")
    open(mine, "w").close()
    book.put("04", doc(tmp_path / "b.hwpx", {"image1": ("image1.jpg", img("JPEG"))}, para(inner=PIC.format("image1"), y=0), para("&lt;그림 1.1&gt; 새 전경", 6000)), "1장.hwpx")
    assert pics.gather(book)[1] == 1 and sorted(os.listdir(d)) == ["001 그림 1.1 새 전경.jpg", "내가 넣은 것.txt"]
