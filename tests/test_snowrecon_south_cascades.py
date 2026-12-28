"""Gate, publication and boundary checks for the South Cascades scan."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_south_cascades as sc
    import snowrecon_south_checks as checks
    from check_snowrecon_polygons import check_inholdings
    from check_snowrecon_privacy import coordinates


@pytest.mark.parametrize(
    ("change", "tier"),
    [
        ({}, "pass"),
        ({"return_15_25_m": 149.6}, "discretion"),
        ({"return_15_25_m": 145}, "discretion"),
        ({"return_15_25_m": 144.999}, "fail"),
        ({"return_15_25_m": 147, "capacity_days": 2.4}, "fail"),
        ({"return_15_25_m": 147, "drop": 148}, "fail"),
        (
            {
                "return_15_25_m": 147,
                "vert_above_snowline_m": None,
                "ski_ac_above_floor": None,
                "capacity_days": None,
            },
            "fail",
        ),
        ({"return_15_25_m": 147, "capacity_days": None}, "fail"),
        ({"vert_above_snowline_m": 146}, "discretion"),
        ({"drop": 145}, "discretion"),
        ({"road_m": 1001}, "fail"),
        ({"capacity_days": 2.4}, "near"),
    ],
)
def test_gate(change, tier):
    v = {
        "vert_above_snowline_m": 150,
        "ski_ac_above_floor": 10,
        "drop": 250,
        "return_15_25_m": 150,
        "road_m": 1000,
        "capacity_days": 3,
        "se_m": 10,
        "steep_sustained": False,
        "cat": {"feasible": True},
        **change,
    }
    sc.decide(v)
    assert v["tier"] == tier and v["passed"] == (tier == "pass")
    if v["return_15_25_m"] < sc.CFG["minimum_return_m"]:
        assert v["return_tier"] == tier and tier in {"fail", "discretion"}
    if tier == "discretion":
        d = v["discretion"]
        assert 0 < d["shortfall_m"] == d["threshold"] - d["value"] <= sc.MARGIN
        assert [k for k, val in v["gates"].items() if val is not True] == [d["gate"]]
    else:
        assert v["discretion"] is None


def test_bundle():
    checks.privacy(sc.OUT, coordinates)
    checks.polygons(sc.OUT, check_inholdings)
    data = json.loads((sc.OUT / "index.json").read_bytes())
    for county, info in data["audit"].items():
        stats = data["screened"][county][sc.group(county)]
        rows = [r for r in data["rows"] if r["county"] == county]
        assert info["parcel_count"] >= stats["singles"] > 0
        assert stats["published"] == len(rows)
        assert stats["relief"] == stats["prefiltered"] + sum(stats["tiers"].values())
        for row in rows:
            if info["fit"]["floor_m"] is None:
                assert row["floor_m"] is None and row["tier"] == "unverified"
            if row["tier"] == "unverified":
                assert row["return_15_25_m"] >= sc.CFG["minimum_return_m"]
            copy = row.copy()
            sc.decide(copy)
            assert copy == row


@pytest.mark.parametrize(
    "field",
    ["SITUS_ADDRESS", "SUB_ADDRESS", "SITUS_CITY_NM", "SITUS_ZIP_NR", "DATA_LINK"],
)
def test_closed_schema(field):
    v = json.loads((sc.OUT / "index.json").read_bytes())["rows"][0]
    with pytest.raises(ValueError):
        checks.validate({**v, field: "unexpected"}, coordinates)


def test_incomplete_or_wrong_county_stops(tmp_path, monkeypatch):
    monkeypatch.setattr(sc, "CACHE", tmp_path, raising=False)
    monkeypatch.setattr(sc, "window_fit", lambda c: None)

    def request(url, params, timeout):
        assert params["where"] == "COUNTY_NM='77'"
        if "outFields" in params:
            assert params["outFields"] == "ORIG_PARCEL_ID"
        return type(
            "Response",
            (),
            {
                "raise_for_status": lambda self: None,
                "json": lambda self: {"count": 2, "features": []},
            },
        )()

    monkeypatch.setattr(sc.requests, "get", request)
    with pytest.raises(ValueError, match="incomplete page"):
        sc.query("Yakima", False)
