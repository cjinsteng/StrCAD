"""PC 가 만든 한글 · 워드 파일 = 앱이 만든 파일 (글 · 쪽 나누기 · 사진 자리까지).  report.js · out.js · photo.js 를 고쳤는데 여기서 틀리면 PC 쪽도 고칠 것"""
import re
import zipfile

import pytest

from inspection_report import content, out_doc
from inspection_report.draft import read_zip


def parts(path):
    with zipfile.ZipFile(path) as z:
        return {n: z.read(n) for n in z.namelist() if not n.endswith(".jpg")}, [n for n in z.namelist() if n.endswith(".jpg")]


@pytest.mark.parametrize("name", ["drill", "build"])
def test_files_equal(sample, store, tmp_path, name):
    R = store.install(*read_zip(sample / f"{name}.zip"))
    M = content.model(R)
    for ext, fn in (("docx", out_doc.docx), ("hwpx", out_doc.hwpx)):
        if ext == "hwpx":
            M.pop("pg")                                       # 앱의 한글 파일에는 머리말이 없음
        fn(M, tmp_path / f"pc.{ext}")
        (a, ai), (b, bi) = parts(sample / f"{name}.{ext}"), parts(tmp_path / f"pc.{ext}")
        assert ai == bi and list(a) == list(b)
        for n in a:
            x, y = a[n].decode("utf-8"), b[n].decode("utf-8")
            if x != y:
                X, Y = re.split("(?=<)", x), re.split("(?=<)", y)
                i = next((i for i, (p, q) in enumerate(zip(X, Y)) if p != q), min(len(X), len(Y)))
                pytest.fail(f"{ext} {n}: 앱 {''.join(X[i - 6:i + 3])!r}\n PC {''.join(Y[i - 6:i + 3])!r}")
