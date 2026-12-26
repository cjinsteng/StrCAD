"""(v2.116) 평면도의 전개도 표시 = 굵은 선 + 선을 바라보는 삼각형 (첫 점 → 둘째 점의 오른편) — DXF · PC 화면"""
import math
from types import SimpleNamespace

import ezdxf
import pytest

from cad_analysis.common.model import AnalysisResult
from cad_analysis.survey import survey_dxf
from cad_analysis.survey.survey_app import SurveyMixin

# 구간 (첫 점 → 둘째 점) · 삼각형이 놓일 쪽 (도면 좌표, 위가 +y)
CASES = [((0, 0, 6000, 0), (0, -1)), ((6000, 0, 0, 0), (0, 1)), ((0, 0, 0, 6000), (1, 0)), ((0, 6000, 0, 0), (-1, 0))]


def _side(tri, line, up=1):
    """삼각형: (꼭짓점이 선에 가장 가까운가, 선 가운데에서 삼각형 쪽 방향)"""
    mx, my = (line[0] + line[2]) / 2, (line[1] + line[3]) / 2
    d = [math.hypot(x - mx, y - my) for x, y in tri]
    cx, cy = sum(p[0] for p in tri) / 3 - mx, sum(p[1] for p in tri) / 3 - my
    n = math.hypot(cx, cy)
    return d[0] == min(d), (round(cx / n), round(cy / n) * up)


def _dim(pts, **kw):
    return dict(uid="d1", kind="dim", color="#dc2626", pts=list(pts), val=6000, **kw)


@pytest.mark.parametrize("line,side", CASES)
def test_dxf_triangle_on_right(tmp_path, line, side):
    res = AnalysisResult()
    res.extents, res.sketches = (-10000, -10000, 20000, 20000), [_dim(line, dev="A")]
    f = str(tmp_path / "a.dxf")
    survey_dxf.export(f, res, {})
    E = [e for e in ezdxf.readfile(f).modelspace() if e.dxf.layer.startswith("SK-DIM")]
    pl = [e for e in E if e.dxftype() == "LWPOLYLINE"]
    thick = [e for e in pl if e.dxf.hasattr("const_width") and e.dxf.const_width > 0]
    assert len(thick) == 1 and [tuple(p[:2]) for p in thick[0]] == [line[:2], line[2:]]
    tri = [[tuple(p[:2]) for p in e] for e in pl if e.closed]
    assert len(tri) == 1 and len(tri[0]) == 3 and _side(tri[0], line) == (True, side)
    assert [e.dxf.text for e in E if e.dxftype() == "TEXT"] == ["A"]              # 치수 글자는 없음
    assert {e.dxf.layer for e in E} == {"SK-DIM-GREEN"}                           # 예전 빨강으로 저장돼 있어도 초록


def test_plain_dim_unchanged(tmp_path):
    res = AnalysisResult()
    res.extents, res.sketches = (0, 0, 20000, 20000), [_dim((0, 0, 6000, 0))]
    f = str(tmp_path / "a.dxf")
    survey_dxf.export(f, res, {})
    assert "6,000" in [e.dxf.text for e in ezdxf.readfile(f).modelspace().query("TEXT")]


@pytest.mark.parametrize("line,side", CASES)
def test_pc_triangle_on_right(line, side):
    got = {}
    cv = SimpleNamespace(create_line=lambda *a, **k: got.update(line=(a, k)), create_text=lambda *a, **k: got.update(text=k["text"]),
                         create_polygon=lambda *a, **k: got.update(tri=list(zip(a[::2], a[1::2]))))
    s = (line[0] / 20, -line[1] / 20, line[2] / 20, -line[3] / 20)                # 화면은 아래가 +y
    SurveyMixin._draw_dev_mark(SimpleNamespace(cv=cv), "A", s[:2], s[2:], "#dc2626", ("sketch",))
    assert got["text"] == "A" and got["line"][1]["width"] >= 6 and _side(got["tri"], s, -1) == (True, side)
