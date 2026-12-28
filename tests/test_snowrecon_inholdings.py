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
    from snowrecon_inholdings import DOCS, ZONES, rank, storm_days


def bundle():
    return json.loads((DOCS / "snowrecon_inholdings.json").read_bytes())


def test_storm_clusters_and_gaps():
    start = date(2020, 12, 1)
    daily = {start + timedelta(days=i): 10 * sum(j <= i for j in (5, 6, 12, 32)) for i in range(121)}
    assert storm_days(daily) == 13.5
    del daily[start + timedelta(days=17)]
    assert storm_days(daily) == 7
    assert storm_days({}) is None


def test_gate_and_score_boundaries():
    v = dict(
        low=1700,
        floor_m=1700,
        drop=150,
        road_m=1000,
        steep_sustained=False,
        return_15_25_m=150,
        cat=dict(feasible=True, round_trip_m_per_km=100),
        lift=True,
        capacity_days=3,
        storm=5,
        view_rays=8,
        usfs_adjacent=True,
    )
    rank(v)
    assert v["passed"] and not v["gates"]["five"]
    score = v["score"]
    v["steep_sustained"] = True
    rank(v)
    assert not v["passed"] and v["score"] == pytest.approx(score - 20)
    v.update(steep_sustained=False, road_m=1001)
    rank(v)
    assert not v["passed"]


def test_published_cards():
    data = bundle()
    check_inholdings(data)
    rows = data["rows"]
    assert {v["area"][-2:] for v in rows} == set(ZONES)
    assert len(set(v["snowrecon_id"] for v in rows)) == len(rows)
    for v in rows:
        assert v["drop"] >= 150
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
