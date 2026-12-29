"""Offline source, fit, site and screen checks for the Idaho windows."""

import json
from itertools import combinations
from pathlib import Path
import sys
from unittest.mock import patch

import pytest
from shapely.geometry import box

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_bear_river as br
    import check_snowrecon_privacy  # imported lazily by the offline validator


def test_window_separation():
    previous = json.loads(Path(__file__).with_name("bear_river_windows.json").read_bytes())
    assert set(map(int, previous)) == {151, 152, 162, 163, 164, 165, 167, 170, 172, 173, 183, 184, 185, 186}
    new = [box(*b) for county, b in br.ZONES.values()]
    for a, b in combinations(new, 2):
        assert not a.intersection(b).area
    for source in previous.values():
        assert source["windows"] and len(source["commit"]) == 40
        for b in source["windows"].values():
            assert all(not a.intersection(box(*b)).area for a in new)


def test_fits_and_funnel():
    br.check()
    fits = json.loads((br.OUT / "fits.json").read_bytes())
    for name, (county, b) in br.ZONES.items():
        row = fits[name]
        assert row["lon"] == (b[0] + b[2]) / 2 and row["lat"] == (b[1] + b[3]) / 2
        assert (row["basis"] == "unverified") == (row["floor_m"] is None)
    report = json.loads((br.OUT / "report.json").read_bytes())
    for zone, stats in report["zones"].items():
        assert stats["floor_m"] == fits[zone]["floor_m"]
        assert stats["queried"] >= stats["private_proxy"] >= stats["screened"]
        assert stats["assemblies"] <= stats["relief_options"]
        assert stats["distinct_pass_sites"] <= stats["passes"]
    for row in report["failures"]:
        if " + " in row["parcel"]:
            assert row["acres"] * br.west.ACRE <= 200 * 10000
        if row["floor_m"] is None:
            assert row["above_m"] is None
    report["failures"][0]["extra"] = "unexpected"
    with pytest.raises(ValueError):
        br.check_report(report)


def test_sources_and_public_fee():
    for zone in br.ACTIVE:
        county = br.ZONES[zone][0]
        _, fields, where, order = br.source(zone)
        if county == "Bear Lake":
            assert fields == "PARCEL_ID,County,FIPS,ASR_ACRES,PUBLIC_STD,ASR_CATS"
            assert "VAL_LAND>0" in where
        else:
            assert county == "Blaine" and fields == "Parcel_Num" and "Taxbl_Val>0" in where
        assert order
    assert not br.public_fee({"Own_Type": "PVT"})
    for category in ("FED", "LOC", "STAT", "NGO", "DIST", None):
        assert br.public_fee({"Own_Type": category})


def test_distinct_pass_sites_are_transitive():
    rows = [dict(tier="pass", parcel=p) for p in ("A + B", "C", "D + E", "B + C")]
    rows.append(dict(tier="discretion", parcel="A + D"))
    assert br.distinct_pass_sites(rows) == 2


@pytest.mark.parametrize(
    "metric,gate",
    [("drop", "vertical"), ("return_15_25_m", "intermediate"), ("vert_above_snowline_m", "floor")],
)
def test_discretion_precision(metric, gate):
    gates = dict.fromkeys(["vertical", "floor", "intermediate", "road", "steep", "cat", "capacity"], True)
    gates[gate] = False
    row = dict(
        gates=gates,
        drop=200,
        return_15_25_m=200,
        vert_above_snowline_m=180,
        active_capacity_days=4,
        floor_m=2000,
        ski_ac_above_floor=180,
    )
    row[metric] = 145.125
    tier, _, evidence = br.verdict(row)
    assert tier == "discretion" and evidence["shortfall_m"] == "4.875"
    row[metric] = 144.9999
    assert br.verdict(row)[0] == "fail"
    row[metric] = 149
    gates["road"] = False
    assert br.verdict(row)[0] == "fail"
    gates["road"] = True
    gates["capacity"] = gates["floor"] = None
    row["floor_m"] = None
    assert br.verdict(row)[0] == "unverified"
