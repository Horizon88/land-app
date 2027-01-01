import shapely as sh
import pytest
from rule105 import permitted_footprint


@pytest.mark.parametrize("depth", [4.9, 5, 5.1])
def test_retained(depth):
    a = sh.box(0, 0, 40, 40)
    b = sh.box(40, 0, 60, 40)
    p, r = permitted_footprint(
        a, dict(pad=sh.box(40 - depth, 0, 40, 40), sma=sh.box(0, 0, 0.1, 40))
    )
    assert r["pad"]["depth_m"] == pytest.approx(depth, abs=1e-6)
    assert r["sma"]["depth_m"] == pytest.approx(0.1, abs=1e-6)
    assert not r["sma"]["trim"] and r["pad"]["trim"] == (depth > 5)
    if depth <= 5:
        assert p.equals(a) and p.union(b).geom_type == "Polygon"
    else:
        assert p.equals(sh.box(0, 0, 34.9, 40))
