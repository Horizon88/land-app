"""Reconcile the USGS retry audit and the previously unregistered footprint offline."""

from pathlib import Path
import sys
from unittest.mock import patch

import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_gaps_finish as finish
    import snowrecon_access as access

gaps = finish.gaps
report = gaps.read(gaps.OUT)


def test_same_window_per_host_and_claim():
    plan = gaps.read(gaps.PLAN)
    claims = {v["id"]: v["status"] for v in gaps.read(gaps.CLAIMS).values() if v["lane"] == gaps.LANE}
    targets = list(finish.targets(report))
    assert sorted(k for k, _, _ in targets) == plan["unreachable"]
    assert len(targets) == 10 and not plan["retry"]
    for k, s, item in targets:
        lidar = item["lidar"]
        assert lidar["status"] == "unreachable"
        if item is s:
            assert claims[k] == lidar["status"]
        else:
            assert k not in claims and s["id"] in claims
        assert lidar["proposed_tier"] == "pending_lidar"
        assert "metrics" not in lidar
        if item is s:
            assert s["final"]["L"] == "unreachable"
        src = lidar["source"]
        attempts = lidar["attempts"]
        assert [(a["host"], a["attempt"]) for a in attempts] == [
            (host, i) for host in (finish.S3, finish.TNM) for i in range(1, 4)
        ]
        for a in attempts:
            assert a["error"] and a["error"] in src["reason"]
            assert a["bounds"] == src["bounds"] and a["epsg"] == src["epsg"]
            assert a["urls"] == [a["host"] + u.removeprefix(finish.S3) for u in src["urls"]]
            assert all(u.startswith(a["host"] + "Elevation/1m/") for u in a["urls"])
        assert any(src["reason"] in line for line in gaps.card(s))
    with pytest.raises(ValueError):
        finish.mirror(finish.S3 + "Elevation/13/test.tif", finish.TNM)
    meter = report["retry_meter"]
    assert 0 < meter["used"] <= meter["limit"] == 2**31
    assert min(meter["start"], meter["low"], meter["after"]) >= 5 * 2**30


def test_idaho_uses_own_geometry():
    key = finish.VARIANT
    site = next(s for s in report["sites"] if key in s["access"])
    assert site["final"]["G"] == "sourced"
    row = next(r for r in gaps.read(gaps.US / "r2-shadow/id.json")["rows"] if r["snowrecon_id"] == key)
    assert row["shadow_only"] and row["superseded_by_r0"] == site["id"]
    table = gaps.read(gaps.ROOT / site["access"][key])
    data = table["plots"][key]
    assert len(data) == 22 and data != table["plots"][site["id"]]
    center = access.origin(row["geometry"])
    assert data[1::2] == [
        round(access.distance(center, table["points"][i][-2:]) * 10) for i in data[::2]
    ]
    assert site["shadow_travel"]["km"] == [n / 10 for n in data[1::2]]
    assert any(key in line and "shadow only" in line for line in gaps.card(site))


def test_shadow_story_matches_registered_footprint():
    key = finish.VARIANT
    snapshot = gaps.read(gaps.ROOT / "scripts/snowrecon_story_gazetteer.json")["records"][key]
    record = gaps.read(gaps.ROOT / "docs/snowrecon_story.json")["plots"][key]
    row = next(r for r in gaps.read(gaps.US / "r2-shadow/id.json")["rows"] if r["snowrecon_id"] == key)
    assert snapshot["origin"] == pytest.approx(access.origin(row["geometry"]), abs=1e-7, rel=0)
    assert record["tab"] == "r2-shadow-evidence"
    assert record["aspect"] == snapshot["aspect"]
