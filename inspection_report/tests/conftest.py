"""시험: 저장소 맨 위에서  python -m pytest inspection_report/tests   (화면 시험은 리눅스에서 xvfb-run -a 로)"""
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [ROOT, os.path.join(ROOT, "strcad_cad_analysis")]


@pytest.fixture(scope="session")
def sample(tmp_path_factory):
    """앱이 실제로 만든 PC 자료 · 워드 · 한글 파일 (node 와 playwright 가 있어야 함)"""
    d = tmp_path_factory.mktemp("app")
    try:
        r = subprocess.run(["node", os.path.join(HERE, "app_sample.js"), str(d)], capture_output=True, text=True, timeout=120)
    except FileNotFoundError:
        pytest.skip("node 없음")
    if "Cannot find module 'playwright'" in r.stderr:
        pytest.skip("playwright 없음")
    assert r.returncode == 0, r.stderr
    return d


@pytest.fixture()
def store(tmp_path):
    from inspection_report.draft import Store
    return Store(str(tmp_path / "insp"))
