import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest
from shapely.geometry import shape

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    from check_carson import check_carson
    from check_snowrecon_polygons import check_inholdings
    from snowrecon_stale import changes
    from snowrecon_carson import rank, WINDOWS, west


def bundle():
    return json.loads((west.DOCS / "snowrecon_us/carson/index.json").read_bytes())


def test_floor_uses_top_vertical_and_uncertainty():
    row = dict(
        bundle()["rows"][0],
        low=1800,
        high=2400,
        drop=600,
        floor_m=2250,
        se_m=10,
        vert_above_snowline_m=150,
        private_days=3,
    )
    rank(row)
    assert row["passed"]
    row.update(vert_above_snowline_m=149)
    rank(row)
    assert row["tier"] == "discretion" and not row["passed"] and row["binding_gate"] == "floor"
    row.update(floor_m=None, se_m=None, vert_above_snowline_m=None, private_days=None)
    rank(row)
    assert row["tier"] == "unverified" and row["gates"]["floor"] is None


@pytest.mark.parametrize(
    "ret,tier",
    [
        (134, "fail"),
        (135, "fail"),
        (144, "fail"),
        (145, "discretion"),
        (149, "discretion"),
        (150, "pass"),
    ],
)
def test_return_band(ret, tier):
    row = dict(bundle()["rows"][0], return_15_25_m=ret)
    rank(row)
    assert row["tier"] == row["return_tier"] == tier
    assert row["passed"] == (ret >= 150)
    assert row["binding_gate"] == ("intermediate" if ret < 150 else None)


def test_carson_inventory():
    data = bundle()
    check_carson(data)
    assert set(data["screened"]) == set(WINDOWS)
    with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
        assert not check_inholdings(data["rows"])
    seen = set()
    for i, v in enumerate(data["rows"], 1):
        assert v["deck_rank"] == i and (v["drop"] >= 150 or v["tier"] in ("discretion", "unverified"))
        g = shape(v["geometry"])
        from shapely import union_all

        assert g.symmetric_difference(union_all([shape(x) for x in v["parcel_shapes"]])).area < 1e-12
        assert v["tier"] in ("pass", "discretion", "near", "unverified")
        for apn in v["parcel"].split(" + "):
            key = (v["area"].split(" · ")[1], apn)
            assert key not in seen
            seen.add(key)
        original = v.copy()
        rank(v)
        assert original == v
    data["rows"][0]["geometry"]["extra"] = "unexpected"
    with pytest.raises(ValueError):
        check_carson(data)


def test_exception_cannot_override_a_second_gate():
    row = dict(bundle()["rows"][0], return_15_25_m=145, road_m=1001)
    rank(row)
    assert row["tier"] == "fail" and not row["passed"]
    row.update(road_m=0, se_m=5, vert_above_snowline_m=144, return_15_25_m=150)
    rank(row)
    assert row["tier"] == "fail"
    row.update(vert_above_snowline_m=151, drop=145)
    rank(row)
    assert row["tier"] == "discretion" and not row["passed"]


def test_stamp_and_geometry_only():
    assert not changes("docs/snowrecon_us/carson/index.json")
    data = bundle()
    data["rows"][0]["parcel_shapes"][0]["extra"] = "unexpected"
    with pytest.raises(ValueError):
        check_carson(data)


def test_control_is_separate_from_new_leads():
    from shapely.geometry import Point

    rows = bundle()["rows"]
    assert [v["parcel"] for v in rows if v["resort_control"]] == ["12601060 + 13001009"]
    for v in rows:
        assert v["resort_control"] == shape(v["geometry"]).covers(
            Point(-119.91605283384614, 39.25359379046155)
        )


def test_unknown_floor_does_not_qualify_for_discretion():
    row = dict(bundle()["rows"][0], return_15_25_m=145, private_days=None, vert_above_snowline_m=None)
    rank(row)
    assert not row["passed"] and row["tier"] == "unverified" and row["floor_verdict"] == "unverified"
    row.update(return_15_25_m=144.99)
    rank(row)
    assert row["tier"] == "fail"


def test_publish_rechecks_discretion_and_passes():
    data = bundle()
    row = data["rows"][0]
    row["gates"]["road"] = False
    with pytest.raises(ValueError, match="Carson tier"):
        check_carson(data)
    row["return_15_25_m"] = 145
    rank(row)
    check_carson(data)
    for changes in (
        dict(passed=True),
        dict(return_15_25_m=144.999),
        dict(road_m=1001),
        dict(return_15_25_m=150),
        dict(tier="pass", passed=True),
    ):
        original = row.copy()
        row.update(changes)
        with pytest.raises(ValueError, match="Carson tier"):
            check_carson(data)
        row.update(original)


def test_neighbors_geometry_only():
    data = bundle()
    for row in data["rows"]:
        assert row["neighbors"] and all(shape(line).is_valid for line in row["neighbors"])
    data["rows"][0]["neighbors"][0]["properties"] = {}
    with pytest.raises(ValueError, match="Carson neighbor"):
        check_carson(data)


@pytest.mark.parametrize("unknown", ["floor", "capacity"])
def test_publish_short_return_with_unknown_gate(unknown):
    data = bundle()
    row = data["rows"][0]
    row.update(return_15_25_m=147, private_days=None)
    if unknown == "floor":
        row.update(floor_m=None, se_m=None, ski_ac_above_floor=None, vert_above_snowline_m=None)
    rank(row)
    assert row["tier"] == "unverified" and row["binding_gate"] == unknown and not row["passed"]
    check_carson(data)
    row["return_15_25_m"] = 144.99
    with pytest.raises(ValueError, match="Carson tier"):
        check_carson(data)
    rank(row)
    assert row["tier"] == "fail"


def test_unknown_capacity_cannot_hide_large_floor_miss():
    row = dict(bundle()["rows"][0], private_days=None, vert_above_snowline_m=144.99, se_m=10)
    rank(row)
    assert row["tier"] == "fail"


@pytest.mark.parametrize("height,tier", [(140, "fail"), (144.999, "fail"), (145, "discretion"), (149, "discretion")])
def test_relief_and_supported_vertical_count_once(height, tier):
    row = dict(bundle()["rows"][0], drop=height, vert_above_snowline_m=height, se_m=10)
    rank(row)
    assert row["tier"] == tier and row["binding_gate"] == "floor" and not row["passed"]
    assert "vertical" not in row["gates"]
    row.update(return_15_25_m=149)
    rank(row)
    assert row["tier"] == "fail"


def test_short_relief_without_fit_stays_unverified():
    row = dict(bundle()["rows"][0], drop=145, vert_above_snowline_m=None, private_days=None)
    rank(row)
    assert row["tier"] == "unverified" and row["gates"]["vertical"] is False
    row.update(drop=144.999)
    rank(row)
    assert row["tier"] == "fail"
