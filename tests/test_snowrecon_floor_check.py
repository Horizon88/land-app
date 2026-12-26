"""Offline tests for the advisory regional lift comparison."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    import snowrecon_floor_check as check


def way(key, coords, **tags):
    return dict(type="way", id=key, tags=tags, geometry=[dict(lon=x, lat=y) for x, y in coords])


def test_active_only_and_reversed_lift():
    square = way(1, [(0, 0), (1, 0), (1, 1), (0, 1), (0, 0)], landuse="winter_sports")
    upper = way(2, [(0, 1), (0, .5)], aerialway="chair_lift")
    lower = way(3, [(0, 0), (0, .5)], aerialway="t-bar")
    elements = [square, upper, lower]
    for i, tags in enumerate([{"disused": "yes"}, {"abandoned:aerialway": "chair_lift"},
                              {"operational_status": "closed"}, {"construction": "yes"},
                              {"aerialway": "zip_line"}]):
        elements.append(way(4+i, [(0, 0), (0, 1)], **{"aerialway": "gondola", **tags}))
    (_, ways), = check.candidates(elements, [(.5, .5)], 30)
    assert ways == [upper, lower]
    base, top = check.extremes(ways, lambda p: 100+500*p[1])
    assert base[:2] == (100, 3)
    assert top[:2] == (600, 2)
    square["tags"]["abandoned"] = "yes"
    assert not list(check.candidates(elements, [(.5, .5)], 30))


def test_polygon_distance():
    poly = check.Polygon([(0, 0), (1, 0), (1, 1), (0, 1)])
    assert check.radius("Iwate") == check.radius("Tohoku") == 30
    assert check.radius("Ruby") == check.radius("Montana MT-O09") == 60
    assert check.in_range(poly, [(.5, .5)], 30)
    assert not check.in_range(poly, [(1.3, .5)], 30)
    assert check.in_range(poly, [(1.3, .5)], 60)
    assert not check.in_range(poly, [(1.6, .5)], 60)


@pytest.mark.parametrize("delta,expected", [(-6, "fail"), (-5, "marginal"), (4, "marginal"), (5, "pass")])
def test_published_boundaries(delta, expected):
    mesh = dict(mesh_src="G02-12", mesh_cm_star=142, mesh_se_cm=5)
    assert check.assess(2000, 142+delta, mesh) == expected
    assert check.assess(1700+delta, None, dict(floor_m=1700, se_m=5)) == expected
    assert check.assess(2000, None, mesh) is None


def test_no_floor_nearest_eligible_snotel():
    stations = [dict(id=i, elev_m=h, snow_days=h/10) for i, h in enumerate([1001, 1000, 800])]
    sites = {0: (0, 0), 1: (0, .1), 2: (0, .2)}
    assert check.station_reference((0, 0), 1000, stations, sites)["snow_days"] == 100
    assert check.station_reference((0, 0), 700, stations, sites) is None
    assert check.assess(1000, None, dict(floor_m=None, se_m=None)) is None
    s = check.summary([dict(base_m=1000, base_verdict=None)], [(None, 1200)], True)
    assert s["reference_only"] and not s["floor_suspect"]
    assert s["pass"] == s["fail"] == s["marginal"] == s["flips"] == 0


def test_no_areas_and_bootstrap():
    empty = check.summary([], [("fail", 500)], False)
    assert empty["operator_floor_m"] is empty["median_base_m"] is empty["lowest_pass_m"] is None
    assert not empty["floor_suspect"] and empty["flips"] == 0
    heights = [100, 200, 300, 400]
    assert check.operator_floor(heights) == check.operator_floor(heights[::-1])
    assert check.operator_floor(heights) == pytest.approx((175, 73.14255209549844))


def test_half_failing_and_report_only():
    rows = [dict(base_m=100, base_verdict="fail"), dict(base_m=300, base_verdict="pass")]
    plots = [("fail", 500), ("pass", 500), (None, 400), ("fail", None)]
    s = check.summary(rows, plots, False)
    assert s["floor_suspect"] and s["flips"] == 1 and s["compared"] == 2
    assert s["median_base_m"] == 200 and s["lowest_pass_m"] == 300
    assert plots[0] == ("fail", 500)
    rows.append(dict(base_m=250, base_verdict="marginal"))
    assert not check.summary(rows, plots, False)["floor_suspect"]


def test_committed_audit_matches_original_verdicts():
    def load(path):
        return json.loads((ROOT / path).read_bytes())
    plots = load("data/snowrecon_snowline.json")["plots"]
    public = load("docs/snowrecon_snowline.json")["rows"]
    audit = load("data/snowrecon_floor_check.json")["regions"]
    assert set(audit) == set(check.regions())
    for pid, row in plots.items():
        assert public[pid]["floor_verdict"] == row["verdict"]
    for name, result in audit.items():
        assert result["count"] == len(result["areas"])
        assert result["radius_km"] == check.radius(name)
        assert all(a["base_m"] <= a["top_m"] for a in result["areas"])
