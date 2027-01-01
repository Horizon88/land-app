import pytest, shapely as sh
from width108 import shared, audit
from unittest.mock import patch


@pytest.mark.parametrize(
    "depth,width,trim",
    [(4.9, 4.9, False), (5, 5, False), (4.9, 12, True), (5.1, 5.1, True)],
)
def test_source(depth, width, trim):
    a = sh.box(0, 0, 40, 40)
    pad = sh.box(40 - depth, 0, 40, 40)
    # A 12 m inscribed diameter cannot fit in a 4.9 m edge strip.
    # Inject this specified width reading at the measurement boundary only.
    real = shared.a.m.width

    def measurement(g):
        return width if width == 12 and g.equals(pad) else real(g)

    with patch.object(shared.a.m, "width", measurement):
        q, r = shared.permitted_footprint(a, dict(pad=pad, sma=sh.box(0, 0, 0.1, 40)))
    assert r["pad"]["width_m"] == pytest.approx(width, abs=5e-6)
    assert r["pad"]["depth_m"] == pytest.approx(depth, abs=1e-6)
    assert q.equals(a.difference(pad) if trim else a)
    assert (q.union(sh.box(40, 0, 50, 40)).geom_type == "Polygon") == (not trim)


def test_replay():
    a = audit()
    assert len(a["layouts"]) == 369
    assert all(r["parts"][0].startswith("ID|Clearwater|") for r in a["layouts"][-48:])


def test_real_shallow_wide():
    p = sh.box(0, 0, 9.8, 40)
    q, r = shared.permitted_footprint(
        p, {"pad": sh.box(0, 15, 9.8, 30), "sma": sh.box(0, 0, 0.1, 40)}
    )
    assert r["pad"]["depth_m"] <= 5 < r["pad"]["width_m"]
    assert q.area == pytest.approx(9.8 * 25)
    assert q.covers(sh.Point(0.05, 1))
