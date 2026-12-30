import json
from unittest.mock import patch

import numpy as np
import pytest
from rasterio.transform import from_bounds

from pathlib import Path
import sys

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_nv_r0_newcells as elko


def test_selection_and_floor():
    with patch("requests.sessions.Session.request", side_effect=AssertionError):
        rows = elko.selected()
    assert set(rows) == {331, 346}
    for r in json.loads(elko.REFIT.read_bytes())["nevada"]["cells"]:
        if r["cell"] in rows:
            assert rows[r["cell"]]["floor_m"] == r["after"]["floor_m"]


def test_no_high_ground_and_void():
    r = elko.selected()[331]
    grid = from_bounds(*elko.nv.sweep.bounds(r), 2, 2)
    z = np.full((2, 2), r["floor_m"] + 149.999)
    assert elko.measure(r, z, grid)["high_area_m2"] == 0
    z[0, 1] += 0.01
    assert elko.measure(r, z, grid)["high_pixels"] == 1
    z[0, 1] = np.nan
    with pytest.raises(ValueError, match="Incomplete"):
        elko.measure(r, z, grid)


def test_discretion_exact():
    us = elko.nv.us
    metrics = dict(
        return_15_25_m=151,
        road_m=20,
        steep_sustained=False,
        transport=True,
        ski_ac_above_floor=100,
        models={us.CFG["active"]: dict(days_without_refill=4)},
    )
    for v, expected in [
        (150, "pass"),
        (149.123, "discretion"),
        (145, "discretion"),
        (144.999, "fail"),
    ]:
        verdict = us.evaluate(dict(metrics, vert_above_floor_m=v))
        assert verdict["tier"] == expected
        if expected == "discretion":
            assert verdict["shortfall"]["value"] == v
            assert verdict["shortfall"]["margin"] == pytest.approx(v - 150)


def test_private_only_and_no_bridging():
    sh = elko.sh
    lots = {str(i): sh.box(20 * i, 0, 20 * i + 20, 20) for i in range(9)}
    keys = tuple(lots)
    assert elko.connected(keys[:5], "high_point", lots)
    assert not elko.connected(keys[:6], "high_point", lots)
    assert elko.connected(keys[:8], "return_directed", lots)
    assert not elko.connected(keys, "return_directed", lots)
    assert not elko.connected(("0", "2"), "high_point", lots)
    lots["1"] = sh.box(20, 0, 40, 19.99)
    assert not elko.connected(("0", "1"), "high_point", lots)
    del lots["1"]
    assert not elko.connected(keys[:3], "high_point", lots)


def test_meter_and_windowed_sources():
    r = json.loads((elko.OUT / "report.json").read_bytes())
    m = r["meter"]
    assert m["peak_bytes"] <= m["limit"] == 500 * 2**20
    for c in m["checkpoints"]:
        assert c["free"] >= 5 * 2**30
        assert c["downloads"] + c["scratch"] <= m["peak_bytes"]
    assert set(m["tiles"]) == {
        f"{elko.nv.TNM}/{key}/USGS_13_{key}.tif" for key in ["n42w116", "n42w117"]
    }
    assert all(
        t["cog"] and 0 < t["bytes"] < t["size"] and t["requests"] > 1
        for t in m["tiles"].values()
    )
    assert (
        sum(t["bytes"] for t in m["tiles"].values()) < m["checkpoints"][-1]["downloads"]
    )
    with patch.object(elko, "disk", return_value=5 * 2**30 - 1), pytest.raises(
        SystemExit
    ):
        elko.Meter()
    with patch.object(elko, "disk", return_value=6 * 2**30):
        meter = elko.Meter()
        with pytest.raises(RuntimeError):
            meter.charge(elko.LIMIT)
        with elko.gateway(meter) as register, pytest.raises(ValueError):
            register("https://wcc.sc.egov.usda.gov/stations.tif")


def test_results_and_no_terrain_overreach():
    report = json.loads((elko.OUT / "report.json").read_bytes())
    sources = json.loads((elko.OUT / "sources.json").read_bytes())
    assert sources["fields"] == ["APN", "Acres", "County", "PIN"]
    for c in report["cells"]:
        assert c["floor_m"] == elko.selected()[c["cell"]]["floor_m"]
        assert c["threshold_m"] == c["floor_m"] + 150
        assert not c["passes"] and not c["counts"]["routed"]
        assert c["max_vertical_above_floor_m"] is None
    first, second = report["cells"]
    assert first["dem_max_m"] < first["threshold_m"] and not first["batches"]
    assert (
        second["batches"] == [len(second["parcels"])] == [second["counts"]["screened"]]
    )
    assert second["counts"]["public"] == len(second["parcels"]) > 0
    assert all(0 < p["public_overlap_m2"] <= p["area_m2"] for p in second["parcels"])
    assert not json.loads(elko.OUT.with_suffix(".json").read_bytes())["rows"]


def test_no_parcel_calls_below_threshold():
    row = elko.selected()[331]
    grid = from_bounds(*elko.nv.sweep.bounds(row), 2, 2)
    with patch.object(elko, "window", return_value=(np.zeros((2, 2)), grid)), patch(
        "requests.sessions.Session.request", side_effect=AssertionError
    ):
        assert elko.inspect_cell(row, None)["status"] == "no_high_ground"


def test_refuse_extra_fields_before_request():
    with patch("requests.sessions.Session.request", side_effect=AssertionError):
        with pytest.raises(ValueError, match="Unexpected fields"):
            elko.query(dict(outFields="*"), None)


def test_live_nevada_decisions_unchanged():
    # Frozen tier and passed fields only, excluding unrelated presentation metadata.
    import hashlib

    tiers = {}
    for name in (
        "nevada/index",
        "snowrecon_us/nv-sweep/index",
        "snowrecon_us/nvca-assemblies/index",
        "nevada/terrain_shadow",
    ):
        rows = json.loads((elko.ROOT / "docs" / (name + ".json")).read_bytes())["rows"]
        tiers[name] = [
            (r.get("snowrecon_id"), r.get("tier"), r.get("passed")) for r in rows
        ]
    assert (
        hashlib.sha256(json.dumps(tiers).encode()).hexdigest()
        == "4296e499f0b3ae6f6464527c0a1e0e6d9cb89ecd3ec7abebfa9c79c0b0cf4f3f"
    )
