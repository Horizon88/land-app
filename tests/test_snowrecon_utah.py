import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest
from shapely.geometry import shape

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    from check_utah import check_utah
    from check_snowrecon_polygons import check_inholdings
    from snowrecon_utah import rank, WINDOWS, west, unique_candidates
    from snowrecon_stale import changes


def bundle():
    return json.loads((west.DOCS / "snowrecon_us/utah/index.json").read_bytes())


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


def test_utah_inventory():
    data = bundle()
    check_utah(data)
    assert set(data["screened"]) == set(WINDOWS)
    with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
        assert not check_inholdings(data["rows"])
    seen = set()
    for i, v in enumerate(data["rows"], 1):
        assert v["deck_rank"] == i and (v["drop"] >= 150 or v["tier"] in ("discretion", "unverified"))
        g = shape(v["geometry"])
        from shapely import union_all

        assert g.symmetric_difference(union_all([shape(x) for x in v["parcel_shapes"]])).area < 1e-12
        assert v["tier"] in ("pass", "discretion", "near", "unverified", "not a lead: resort or club land")
        for apn in v["parcel"].split(" + "):
            key = (v["area"].split(" · ")[1], apn)
            assert key not in seen
            seen.add(key)
        original = v.copy()
        rank(v)
        assert original == v
    data["rows"][0]["geometry"]["extra"] = "unexpected"
    with pytest.raises(ValueError):
        check_utah(data)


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
    assert not changes("docs/snowrecon_us/utah/index.json")
    data = bundle()
    data["rows"][0]["parcel_shapes"][0]["extra"] = "unexpected"
    with pytest.raises(ValueError):
        check_utah(data)


def test_finalists_checked_countywide_without_area_or_window_filters():
    pair = dict(area="Ogden Valley · Weber, UT", parcel="230070010 + 230070012")
    single = dict(pair, parcel="230070012")
    with patch("snowrecon_utah.requests.get") as get:
        response = get.return_value
        response.json.return_value = {
            "features": [
                {"attributes": {"PARCEL_ID": pid}} for pid in ["230070010", "230070012", "230070010"]
            ]
        }
        assert unique_candidates([pair, single]) == [single]
        params = get.call_args.kwargs["params"]
        assert params["where"] == "PARCEL_ID IN ('230070010','230070012')"
        assert params["outFields"] == "PARCEL_ID" and "geometry" not in params
        response.json.return_value = {"features": [], "exceededTransferLimit": True}
        with pytest.raises(ValueError):
            unique_candidates([pair])


def test_weber_fragments_do_not_reappear():
    ids = {pid for row in bundle()["rows"] for pid in row["parcel"].split(" + ")}
    assert ids.isdisjoint({"230070010", "220010018", "230120138"})


@pytest.mark.parametrize("ret,tier", [(144.999, "fail"), (145, "unverified"), (149, "unverified")])
def test_unknown_floor_with_return_miss(ret, tier):
    row = dict(next(v for v in bundle()["rows"] if v["floor_m"] is None), return_15_25_m=ret)
    rank(row)
    assert row["tier"] == tier and not row["passed"]
    if tier == "unverified":
        assert row["binding_gate"] == "floor"


def test_ambiguous_wasatch_id_excluded_even_when_unverified():
    # UGRC returns two disjoint polygons for this ID in the countywide query.
    pid = "00-0017-2507"
    row = dict(area="Heber East · Wasatch, UT", parcel=pid, tier="unverified")
    with patch("snowrecon_utah.requests.get") as get:
        get.return_value.json.return_value = {"features": [{"attributes": {"PARCEL_ID": pid}}] * 2}
        assert unique_candidates([row]) == []
    assert all(pid not in v["parcel"].split(" + ") for v in bundle()["rows"])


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


def test_weber_any_lot_match_overrides_terrain_and_sorts_last():
    from check_utah import EXCLUDED, resort_match
    v = bundle()["rows"][-1]
    assert v["snowrecon_id"] == "UT-WEBER-230440009--230440010"
    for pid in v["parcel"].split(" + "):
        assert resort_match(v, {pid: {"mail_unit_match": True}})
    assert v["tier"] == EXCLUDED and not v["passed"]
    assert not resort_match(v, {})
