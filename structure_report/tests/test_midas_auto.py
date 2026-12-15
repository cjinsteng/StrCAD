# -*- coding: utf-8 -*-
"""Midas API 해석 → 보고서 흐름 (가짜 Midas 서버로)   python -m pytest structure_report/tests"""
import os

import pytest

from structure_report import folders, midas_api, midas_auto
from structure_report.tests import fake_midas


@pytest.fixture()
def fake(monkeypatch, tmp_path):
    srv, st, url = fake_midas.serve()
    monkeypatch.setenv("MIDAS_BASE_URL", url)
    monkeypatch.setenv("MIDAS_MAPI_KEY", fake_midas.KEY)
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    yield st
    srv.shutdown()


def _by_key(props):
    return {p.key: p for p in props}


def test_run_fills_chapter2(fake, tmp_path):
    opt = midas_auto.Options(cd_ie=5.0 / 1.2)
    props, msgs = midas_auto.run(str(tmp_path), opt, log=None)
    k = _by_key(props)
    assert fake.analysed
    # 고유치
    assert k["eigen_tbl"].value[0][:2] == ["1", "0.812"]
    assert "T1 = 0.812" in k["eigen_text"].value
    assert "90% 이상" in k["eigen_text"].value
    # 밑면전단력 · 보정계수
    rows = k["scale_tbl"].value
    assert rows[0][1:4] == ["X 방향", "1,850.0", "1,420.0"]
    assert rows[0][4] == f"{0.85 * 1850 / 1420:.3f}"
    assert rows[1][4] == "1.000"            # 0.85·1790/1600 < 1 → 1.0
    # 풍하중 최상층 변위 (16.5 + 0 = H)
    w = k["wdisp_tbl"].value
    assert w[0][2] == "16.50" and w[0][3] == "12.30" and "O.K" in w[0][4]
    # 층간변위비 × Cd/Ie
    d = k["sdrift_tbl"].value
    assert abs(float(d[1][2]) - 0.0024 * 1.0 * 5 / 1.2) < 1e-5
    assert "N.G" not in d[0][3]
    # 그림
    assert os.path.exists(k["anal_model"].value)
    assert os.path.exists(k["eigen_img"].value)
    assert len(k["drift_files"].value) == 4
    # 단위는 원래대로
    assert fake.unit["1"]["FORCE"] == "TONF"
    assert os.path.exists(tmp_path / "midas_결과.json")
    assert not [m for m in msgs if "실패" in m or "!" in m], msgs


def test_open_model_and_no_analysis(fake, tmp_path):
    m = tmp_path / "모델.mgbx"
    m.write_bytes(b"x")
    fake.analysed = True
    props, msgs = midas_auto.run(str(tmp_path), midas_auto.Options(model_path=str(m), analyse=False), log=None)
    assert fake.opened == str(m)
    assert not any(c[1].lower() == "/doc/anal" for c in fake.calls)
    assert any("Cd/Ie" in x for x in msgs)


def test_not_analysed_reports_error(fake, tmp_path):
    props, msgs = midas_auto.run(str(tmp_path), midas_auto.Options(analyse=False), log=None)
    assert any("Analysis results do not exist" in x for x in msgs)
    assert "scale" in _by_key(props)        # 모델 정보(1장)는 해석 없이도 들어감


def test_bad_key(fake, monkeypatch, tmp_path):
    monkeypatch.setenv("MIDAS_MAPI_KEY", "wrong")
    with pytest.raises(midas_api.MidasAPIError):
        midas_api.Client().ping()


def test_folder_build_with_midas(fake, tmp_path):
    root = tmp_path / "프로젝트"
    folders.create(str(root))
    sp, dp, msgs = folders.build(str(root), log=lambda s: None, midas=True)
    assert os.path.exists(sp) and dp and os.path.exists(dp)
    from structure_report.project import ReportProject
    pr = ReportProject.load(sp) if hasattr(ReportProject, "load") else None
    if pr:
        pid = pr.parts[0]["id"]
        assert pr.get(f"{pid}/scale_tbl")[0][2] == "1,850.0"
