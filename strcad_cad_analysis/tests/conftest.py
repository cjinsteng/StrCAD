"""시험용 준비 — 진짜 ~/.strcad 를 건드리지 않게 임시 폴더를 집으로 쓴다.

실행: cd strcad_cad_analysis && python -m pytest tests        (화면 시험은 리눅스에서 xvfb-run -a 로)
"""
import os
import sys
import tempfile

_HOME = tempfile.mkdtemp(prefix="strcad_test_")
os.environ["HOME"] = os.environ["USERPROFILE"] = _HOME
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402


@pytest.fixture()
def home(tmp_path, monkeypatch):
    """시험마다 새 PC 처럼: 빈 DB · 빈 도면 폴더 · 기본 설정"""
    from cad_analysis.common import db, settings
    from cad_analysis.survey import sheets
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "pc" / "cad_analysis.db"))
    monkeypatch.setattr(settings, "PATH", str(tmp_path / "pc" / "cad_analysis.json"))
    monkeypatch.setattr(sheets, "SHEET_DIR", str(tmp_path / "pc" / "sheets"))
    return tmp_path


@pytest.fixture(scope="session")
def tkroot():
    """프로그램처럼 Tk 는 하나만 (아이콘을 한 번만 읽어 같이 씀)"""
    tk = pytest.importorskip("tkinter")
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip("화면(DISPLAY) 없음")
    r.withdraw()
    yield r
    r.destroy()
