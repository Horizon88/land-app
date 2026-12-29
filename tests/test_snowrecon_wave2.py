"""Offline Western Wave 2 gate, provenance and geometry regressions."""

from datetime import date, timedelta
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_wave2 as wave
    import check_snowrecon_polygons
    import check_snowrecon_privacy


def bundle():
    return json.loads(wave.OUTPUT.read_bytes())


def test_shard():
    data = bundle()
    wave.validate(data)
    assert data["rows"] == sorted(data["rows"], key=wave.priority)
    for row in data["rows"]:
        capacity = row["active_capacity_days"]
        evidence = row["calibration"]
        assert evidence["gates"]["floor"]["value"] == row["vert_above_snowline_m"]
        assert evidence["gates"]["capacity"]["value"] == capacity
        assert evidence["tier"] == row["tier"]
        assert row["gates"]["capacity"] == (
            None if capacity is None else capacity >= wave.CFG["capacity_target_days"]
        )
        assert row["gates"]["intermediate"] == (row["return_15_25_m"] >= wave.CFG["minimum_return_m"])
        assert row["gates"]["road"] and row["gates"]["steep"] and row["gates"]["cat"]
        if row["tier"] == "unverified":
            assert row["binding_gate"] in ("floor", "return", "relief") and capacity is None
            assert row["gates"]["floor"] is None
        if row["tier"] == "discretion":
            assert row["gates"]["floor"] is True and row["gates"]["capacity"] is True
        if row["tier"] == "near":
            assert row["gates"][row["binding_gate"]] is False
            assert capacity >= wave.CFG["near_capacity_ratio"] * wave.CFG["capacity_target_days"]


@pytest.mark.parametrize("field", ["extra", "cat", "geometry", "station", "parcels", "calibration"])
def test_reject_unknown_text(field):
    data = bundle()
    row = data["rows"][0]
    if field == "parcels":
        row["parcels"][0]["extra"] = "unexpected"
    elif field in ("cat", "geometry", "calibration"):
        row[field]["extra"] = "unexpected"
    else:
        row[field] = "unexpected"
    with pytest.raises(ValueError):
        wave.validate(data)


@pytest.mark.parametrize(
    "length,road,tier",
    [
        (134, 0, "fail"),
        (135, 0, "fail"),
        (144, 0, "fail"),
        (145, 0, "discretion"),
        (149, 0, "discretion"),
        (149, 1001, "fail"),
        (150, 0, "pass"),
    ],
)
@pytest.mark.parametrize("unknown_floor", [False, True])
def test_return_band(length, road, tier, unknown_floor):
    row = next(r for r in bundle()["rows"] if r["passed"])
    row.update(road_m=road, return_15_25_m=length)
    row["calibration"] = dict(
        floor_m=row["floor_m"],
        se_m=row["se_m"],
        n=row["floor_stations"],
        vert_above_floor_m=row["vert_above_snowline_m"],
        ski_ac_above_floor=row["ski_ac_above_floor"],
        models=wave.us.capacity(row["ski_ac_above_floor"], row["vert_above_snowline_m"]),
        gross_models=wave.us.capacity(row["ski_ac_above_floor"], row["drop"]),
    )
    if unknown_floor:
        row["calibration"].update(
            floor_m=None,
            se_m=None,
            n=3,
            vert_above_floor_m=None,
            ski_ac_above_floor=None,
            models=wave.us.capacity(None, None),
        )
        if tier == "pass":
            tier = "unverified"
    wave.vertical_rank(row)
    if length < 150:
        assert row["binding_gate"] == "return"
    if tier == "discretion":
        assert row["discretion"] == dict(measured_m=length, shortfall_m=str(150 - length), threshold_m=150)
        if unknown_floor:
            assert row["floor_verdict"] == "unverified"
            tier = "unverified"
    assert row["tier"] == tier
    assert row["passed"] == (tier == "pass")
    assert row["gates"]["intermediate"] == (length >= 150)


def test_clustered_storm_interval():
    start = date(2020, 12, 1)
    daily = {start + timedelta(days=i): 10 * sum(j <= i for j in (5, 6, 12, 32)) for i in range(121)}
    assert wave.us.storm_days(daily)["interval"] == 13.5


def test_discretion_requires_one_miss_and_keeps_precision():
    row = next(r for r in bundle()["rows"] if r["passed"])
    row["gates"]["intermediate"] = False
    row["return_15_25_m"] = 145.125
    tier, reason, evidence = wave.decide(row, wave.CFG)
    assert (tier, reason, evidence["shortfall_m"]) == ("discretion", "return", "4.875")
    row["gates"]["capacity"] = False
    assert wave.decide(row, wave.CFG)[0] == "fail"
    row["gates"]["capacity"] = True
    row["gates"]["floor"] = False
    row["vert_above_snowline_m"] = 149
    assert wave.decide(row, wave.CFG)[0] == "fail"
    row["gates"]["floor"] = True
    row["return_15_25_m"] = 144.999
    assert wave.decide(row, wave.CFG)[0] == "fail"


def test_unknown_floor_cannot_claim_discretion():
    data = bundle()
    row = next(r for r in data["rows"] if r["floor_m"] is None and r["discretion"])
    assert row["tier"] == "unverified"
    row["tier"] = row["calibration"]["tier"] = "discretion"
    with pytest.raises(ValueError):
        wave.validate(data)


def test_first_screen_discretion_preserves_evidence():
    old = json.loads((wave.west.DOCS / "snowrecon_inholdings.json").read_bytes())["rows"]
    original = {v["snowrecon_id"]: v for v in old}
    changes = bundle()["adjustments"]
    assert changes
    for key, overlay in changes.items():
        assert overlay["discretion"]["measured_m"] == original[key]["return_15_25_m"]
        assert {k for k, passed in overlay["gates"].items() if not passed} == {"intermediate"}
        assert overlay["tier"] == "discretion" and not overlay["passed"]


def test_frozen_provenance_and_shared_gate_parity(monkeypatch):
    data = bundle()
    inputs = data["_inputs"]
    for suffix in ("py", "json"):
        assert f"scripts/snowrecon_wave2_gates.{suffix}" in inputs
        assert f"scripts/snowrecon_us_gates.{suffix}" not in inputs
    monkeypatch.setitem(wave.us.CFG, "minimum_return_m", wave.FROZEN["minimum_return_m"] - 1)
    with pytest.raises(ValueError, match="shared gate minimum_return_m"):
        wave.validate(data)


def test_shared_discretion_margin_cannot_widen(monkeypatch):
    monkeypatch.setitem(wave.us.CFG, "discretion_margin_m", wave.FROZEN["discretion_margin_m"] + 1)
    with pytest.raises(ValueError, match="shared gate discretion_margin_m"):
        wave.validate(bundle())
