"""Offline checks for the Western cadastral pilot."""

from datetime import date, timedelta
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest
from shapely.geometry import box, Point, shape

from scripts.check_snowrecon_privacy import check_inholdings

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    from check_snowrecon_polygons import check_inholdings as check_outlines
    from snowrecon_inholdings import DOCS, ZONES, rank
    import snowrecon_us_gates as us


def bundle():
    return json.loads((DOCS / "snowrecon_inholdings.json").read_bytes())


def test_storm_clusters_and_gaps():
    start = date(2020, 12, 1)
    daily = {start + timedelta(days=i): 10 * sum(j <= i for j in (5, 6, 12, 32)) for i in range(121)}
    assert us.storm_days(daily)["interval"] == 13.5
    del daily[start + timedelta(days=17)]
    assert us.storm_days(daily)["interval"] == 7
    assert us.storm_days({})["interval"] is None


def test_gate_and_score_boundaries():
    v = dict(
        deck="west-us",
        low=1700,
        floor_m=1690,
        high=1850,
        se_m=10,
        drop=150,
        road_m=1000,
        steep_sustained=False,
        return_15_25_m=150,
        cat=dict(feasible=True, round_trip_m_per_km=100),
        lift=True,
        calibration=dict(
            vert_above_floor_m=150,
            ski_ac_above_floor=300,
            floor_m=1690,
            se_m=10,
            n=8,
            models=us.capacity(300, 150),
            gross_models=us.capacity(300, 150),
        ),
        pilot_storm_days=5,
        view_rays=8,
        usfs_adjacent=True,
    )
    rank(v)
    assert v["passed"] and v["vert_above_snowline_m"] == 150
    score = v["score"]
    v["steep_sustained"] = True
    rank(v)
    assert not v["passed"] and v["score"] == pytest.approx(score - 20)
    v.update(steep_sustained=False, road_m=1001)
    rank(v)
    assert not v["passed"]


def test_uncertain_floor_and_outline_checks():
    rows = bundle()["rows"]
    assert not check_outlines(rows)
    assert check_outlines([rows[0], rows[0]])
    assert check_outlines([dict(rows[0], m2=0)])
    v = dict(rows[0])
    v["calibration"].update(
        floor_m=None,
        se_m=None,
        vert_above_floor_m=None,
        ski_ac_above_floor=None,
        models=us.capacity(None, None),
    )
    rank(v)
    assert v["floor_verdict"] == "unverified" and v["gates"]["floor"] is None
    assert not v["passed"] and v["vert_above_snowline_m"] is None
    v["calibration"].update(
        floor_m=v["low"],
        se_m=10,
        vert_above_floor_m=v["drop"],
        ski_ac_above_floor=300,
        models=us.capacity(300, v["drop"]),
    )
    rank(v)
    assert v["floor_verdict"] == "pass" and v["gates"]["floor"] is True


def test_published_cards():
    data = bundle()
    check_inholdings(data)
    rows = data["rows"]
    assert {v["area"][-2:] for v in rows} == set(ZONES)
    assert len(set(v["snowrecon_id"] for v in rows)) == len(rows)
    for v in rows:
        assert us.publishable(v)
        poly = shape(v["geometry"])
        assert poly.is_valid
        assert poly.centroid.distance(Point(v["lon"], v["lat"])) < 0.0001
        assert not poly.intersects(box(-114.6, 45.7, -114, 46.6))
        original = v.copy()
        rank(v)
        assert v == original
    rows[0]["cat"]["extra"] = "unexpected text"
    with pytest.raises(ValueError):
        check_inholdings(data)
