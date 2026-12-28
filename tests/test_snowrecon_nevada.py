import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest
from shapely.geometry import shape

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    from check_nevada import check_nevada
    from check_snowrecon_polygons import check_inholdings
    from snowrecon_stale import changes
    from snowrecon_nevada import rank, WINDOWS, west


def bundle():
    return json.loads((west.DOCS / "nevada/index.json").read_bytes())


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


def test_nevada_inventory():
    data = bundle()
    check_nevada(data)
    assert set(data["screened"]) == set(WINDOWS)
    with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
        assert not check_inholdings(data["rows"])
    published = [
        shape(f["geometry"])
        for f in json.loads((west.DOCS / "snowrecon_plots.geojson").read_bytes())["features"]
        if f["properties"]["deck"] == "ruby"
    ]
    seen = set()
    for i, v in enumerate(data["rows"], 1):
        assert v["deck_rank"] == i and (v["drop"] >= 150 or v["tier"] in ("discretion", "unverified"))
        g = shape(v["geometry"])
        assert all(g.intersection(old).area < min(old.area, g.area) * 0.01 for old in published)
        for apn in v["parcel"].split(" + "):
            key = (v["area"].split(" · ")[1], apn)
            assert key not in seen
            seen.add(key)
        original = v.copy()
        rank(v)
        assert original == v
    data["rows"][0]["geometry"]["extra"] = "unexpected"
    with pytest.raises(ValueError):
        check_nevada(data)


def test_exception_cannot_override_a_second_gate():
    row = dict(bundle()["rows"][0], return_15_25_m=145, road_m=1001)
    rank(row)
    assert row["tier"] == "fail" and not row["passed"]
    row.update(road_m=0, vert_above_snowline_m=144, return_15_25_m=150)
    rank(row)
    assert row["tier"] == "fail"
    row.update(vert_above_snowline_m=151, drop=145)
    rank(row)
    assert row["tier"] == "discretion" and not row["passed"]


def test_stamp_and_geometry_only():
    assert not changes("docs/nevada/index.json")
    data = bundle()
    data["rows"][0]["parcel_shapes"][0]["extra"] = "unexpected"
    with pytest.raises(ValueError):
        check_nevada(data)


def test_santa_rosa_unverified():
    from shapely import union_all

    data = bundle()
    for v in data["rows"]:
        assert (
            shape(v["geometry"])
            .symmetric_difference(union_all([shape(x) for x in v["parcel_shapes"]]))
            .area
            < 1e-12
        )
    row = next(v for v in data["rows"] if v["snowrecon_id"] == "NV-HUMBOLDT-4014113")
    assert row["tier"] == "unverified" and 145 <= row["return_15_25_m"] < 150
    assert row["binding_gate"] == "floor"
    assert all(
        v["deck_rank"] < row["deck_rank"]
        for v in data["rows"]
        if v["tier"] == "unverified" and False not in v["gates"].values()
    )
    assert not row["passed"] and row["floor_verdict"] == "unverified" and row["private_days"] is None


@pytest.mark.parametrize("ret,tier", [(144.999, "fail"), (145, "unverified"), (149.9, "unverified")])
def test_unknown_floor_short_return(ret, tier):
    row = dict(
        bundle()["rows"][0],
        floor_m=None,
        se_m=None,
        vert_above_snowline_m=None,
        ski_ac_above_floor=None,
        private_days=None,
        return_15_25_m=ret,
    )
    rank(row)
    assert row["tier"] == tier and not row["passed"]
    assert row["gates"]["floor"] is row["gates"]["capacity"] is None
    row["road_m"] = 1001
    rank(row)
    assert row["tier"] == "fail"


def test_reject_discretion_with_unverified_floor():
    data = bundle()
    row = next(v for v in data["rows"] if v["floor_verdict"] == "unverified")
    row.update(tier="discretion", binding_gate="intermediate", return_15_25_m=145)
    row["gates"]["intermediate"] = False
    with pytest.raises(ValueError, match="Nevada discretion"):
        check_nevada(data)
