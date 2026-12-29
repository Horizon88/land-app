"""Eastern Oregon release, privacy and gate boundaries."""

import json
import math
import re
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_east_or as eo
    import snowrecon_mountain_checks as checks
    from check_snowrecon_polygons import check_inholdings
    from check_snowrecon_privacy import coordinates


def bundle():
    return json.loads((eo.OUT / "index.json").read_bytes())


def test_gates():
    v = {
        "vert_above_snowline_m": 150,
        "ski_ac_above_floor": 1,
        "se_m": 10,
        "road_m": 1000,
        "steep_sustained": False,
        "return_15_25_m": 150,
        "cat": {"feasible": True},
        "capacity_days": 3,
        "drop": 300,
    }
    eo.decide(v)
    assert v["passed"] and v["tier"] == "pass" and v["binding_gate"] is None
    for key, value, tier in [
        ("return_15_25_m", 135, "fail"),
        ("return_15_25_m", 144.999, "fail"),
        ("return_15_25_m", 145, "discretion"),
        ("return_15_25_m", 149.75, "discretion"),
        ("drop", 145, "discretion"),
        ("drop", 144, "fail"),
        ("vert_above_snowline_m", 145, "discretion"),
        ("return_15_25_m", 134, "fail"),
        ("vert_above_snowline_m", 140, "fail"),
        ("vert_above_snowline_m", 139, "fail"),
        ("capacity_days", 2.25, "near"),
        ("capacity_days", 2.24, "fail"),
        ("road_m", 1001, "fail"),
        ("steep_sustained", True, "fail"),
        ("ski_ac_above_floor", 0, "fail"),
    ]:
        row = {**v, key: value}
        eo.decide(row)
        assert not row["passed"] and row["tier"] == tier and row["binding_gate"]
        assert row["shortfall_m"] == (150 - value if tier == "discretion" else None)
    for extra in (
        {"capacity_days": 2.9},
        {"vert_above_snowline_m": 147},
        {"road_m": 1001},
        {"steep_sustained": True},
    ):
        row = dict(v, return_15_25_m=149, **extra)
        eo.decide(row)
        assert row["tier"] == "fail" and row["shortfall_m"] is None
    for unknown in [
        {"capacity_days": None},
        {"vert_above_snowline_m": None, "ski_ac_above_floor": None},
        {
            "vert_above_snowline_m": None,
            "ski_ac_above_floor": None,
            "capacity_days": None,
        },
    ]:
        for field in ["drop", "return_15_25_m"]:
            for measured in (145, 147.25, 149, 149.99):
                row = {**v, **unknown, field: measured}
                eo.decide(row)
                assert row["tier"] == "unverified" and not row["passed"]
                assert row["shortfall_m"] == 150 - measured
                assert row["binding_gate"] in {"capacity", "floor"}
    row = dict(v, capacity_days=None, vert_above_snowline_m=146)
    eo.decide(row)
    assert row["tier"] == "unverified" and row["shortfall_m"] == 4
    v.update(vert_above_snowline_m=None, capacity_days=None)
    eo.decide(v)
    assert v["tier"] == "unverified" and v["binding_gate"] == "floor"
    v.update(return_15_25_m=149)
    eo.decide(v)
    assert v["floor_verdict"] == v["tier"] == v["return_tier"] == "unverified"
    assert v["shortfall_m"] == 1 and not v["passed"]
    for extra in [
        {"return_15_25_m": 144.99},
        {"road_m": 1001},
        {"drop": 149},
        {"steep_sustained": True},
    ]:
        row = {**v, **extra}
        eo.decide(row)
        assert row["tier"] == "fail" and row["shortfall_m"] is None


def parcel(county, pid):
    pattern = (
        r"\d{6}-\d{1,5}" if county == "Wallowa" else r"\d{2}[NS]\d{2}V?E[A-Z0-9]{3,12}"
    )
    return re.fullmatch(pattern, pid)


def validate(v):
    text = {
        "deck",
        "snowrecon_id",
        "county",
        "area",
        "parcel",
        "station",
        "floor_verdict",
        "binding_gate",
        "tier",
        "return_tier",
    }
    numbers = {
        "m2",
        "lat",
        "lon",
        "road_m",
        "station_km",
        "pilot_storm_days",
        "floor_stations",
        "floor_m",
        "se_m",
        "pilot_capacity_days",
        "vert_above_snowline_m",
        "ski_ac_above_floor",
        "capacity_days",
        "low",
        "high",
        "drop",
        "intermediate",
        "return_15_25_m",
        "steep_max_run_m",
        "deck_rank",
        "view_rays",
        "score",
    }
    flags = {
        "usfs_adjacent",
        "blm_adjacent",
        "public_adjacent",
        "steep_sustained",
        "lift",
        "passed",
    }
    numbers.add("shortfall_m")
    assert set(v) == text | numbers | flags | {"gates", "cat", "tracked", "geometry"}
    assert all(
        v[k] is None or (type(v[k]) in (int, float) and math.isfinite(v[k]))
        for k in numbers
    )
    assert all(type(v[k]) is bool for k in flags)
    c = v["county"]
    assert c in eo.WINDOWS and v["deck"] == "east-or"
    ids = v["parcel"].split(" + ")
    assert 1 <= len(ids) <= 2 and all(parcel(c, p) for p in ids)
    assert v["snowrecon_id"] == "EOR-" + eo.FIPS[c] + "-" + "-".join(ids)
    assert v["area"] == eo.group(c, v["lon"], v["lat"]) + ", " + c + " Co., OR"
    assert re.fullmatch(r"USS\d{4}[A-Z]\d\dS", v["station"])
    for key in ["cat", "tracked"]:
        assert set(v[key]) <= {"feasible", "km", "round_trip_m_per_km"}
        assert all(type(x) in (int, float, bool) for x in v[key].values())
    geom = v["geometry"]
    assert set(geom) == {"coordinates", "type"} and coordinates(
        geom["coordinates"], {"Polygon": 2, "MultiPolygon": 3}[geom["type"]]
    )
    copy = v.copy()
    eo.decide(copy)
    assert copy == v and v["tier"] in ("pass", "discretion", "near", "unverified")


def test_release():
    d = bundle()
    assert set(d) == {"screened", "also_in", "rows"}
    assert set(d["screened"]) == set(d["also_in"]) == set(eo.WINDOWS)
    assert not check_inholdings(d["rows"])
    legacy = eo.legacy()
    found = set()
    for c, m in d["also_in"].items():
        for pid, ids in m.items():
            assert parcel(c, pid) and set(ids) <= legacy.keys()
            found.update(ids)
    assert len(found) == 19
    assert any(
        v["tier"] == "unverified" and v["shortfall_m"] is not None for v in d["rows"]
    )
    for i, v in enumerate(d["rows"], 1):
        validate(v)
        if v["return_15_25_m"] < eo.CFG["minimum_return_m"]:
            assert v["shortfall_m"] == eo.CFG["minimum_return_m"] - v["return_15_25_m"]
            assert 0 < v["shortfall_m"] <= eo.CFG["discretion_margin_m"]
            assert not v["passed"]
            if v["floor_m"] is None or v["capacity_days"] is None:
                assert v["tier"] == v["return_tier"] == "unverified"
        assert v["deck_rank"] == i and v["drop"] >= 145
        p = eo.br.projected(v)
        assert not any(
            g.intersection(p).area > 0.01 * min(p.area, g.area) for g in legacy.values()
        )
    for c, stats in d["screened"].items():
        for area, s in stats.items():
            assert area in {
                "Blue Mountains",
                "Wallowas",
                "Elkhorn / Blue",
                "Baker foothills",
                "Steens",
            }
            assert set(s) == {
                "singles",
                "pairs",
                "missing",
                "relief",
                "prefiltered",
                "tiers",
                "published",
            }
            assert set(s["tiers"]) <= {
                "pass",
                "fail",
                "discretion",
                "near",
                "unverified",
            }
            assert all(type(x) is int for k, x in s.items() if k != "tiers")
            assert all(type(x) is int for x in s["tiers"].values())
            assert sum(s["tiers"].values()) + s["prefiltered"] == s["relief"]
            assert (
                sum(v["area"] == area + ", " + c + " Co., OR" for v in d["rows"])
                == s["published"]
            )
    with pytest.raises(AssertionError):
        validate(dict(d["rows"][0], extra="unexpected"))


def test_above_floor_ignores_valley_tail():
    import numpy as np
    from rasterio.io import MemoryFile

    # Continuous 21.8° face. The base is below the floor but there is 152 m left.
    z = np.tile(np.arange(44, dtype="float32") * 8 + 1400, (12, 1))
    grid = eo.rasterio.transform.from_origin(0, 240, 20, 20)
    with (
        MemoryFile() as file,
        file.open(
            driver="GTiff", width=44, height=12, count=1, dtype=z.dtype, transform=grid
        ) as ds,
    ):
        ds.write(z, 1)
        plot = eo.box(40, 40, 840, 200)
        row = {"floor_m": 1576}
        eo.band(row, ds, plot)
        assert row["vert_above_snowline_m"] == 152
        assert row["ski_ac_above_floor"] == pytest.approx(20 * 8 * 400 / eo.west.ACRE)
        assert row["capacity_days"] > 0
        row["floor_m"] = None
        eo.band(row, ds, plot)
        assert row["capacity_days"] is None and row["vert_above_snowline_m"] is None
        assert row["pilot_capacity_days"] > 0


def test_neighbor_files():
    folder = eo.OUT / "neighbors"
    rows = bundle()["rows"]
    assert {p.name for p in folder.iterdir()} == {
        v["snowrecon_id"] + ".json" for v in rows
    }
    for v in rows:
        data = json.loads((folder / (v["snowrecon_id"] + ".json")).read_bytes())
        assert set(data) == {"type", "coordinates"}
        assert data["type"] == "MultiLineString" and coordinates(data["coordinates"], 2)
        lines = eo.west.to_metres(eo.shape(data), eo.br.UTM)
        parcel = eo.br.projected(v)
        assert lines.is_valid and parcel.envelope.buffer(751).covers(lines)
        assert lines.difference(parcel.buffer(1)).length > 0


def test_repository_checks_reject_unexpected_fields(tmp_path):
    import shutil

    folder = tmp_path / "snowrecon_us" / eo.OUT.name
    shutil.copytree(eo.OUT, folder)
    shutil.copytree(eo.OUT.parent / "east-or-evidence", folder.parent / "east-or-evidence")
    data = bundle()
    row = data["rows"][0]
    row["gates"]["unexpected"] = "unexpected"
    (folder / "index.json").write_text(json.dumps(data))
    with pytest.raises(ValueError):
        checks.check_privacy(tmp_path, coordinates)
    (folder / "index.json").write_bytes((eo.OUT / "index.json").read_bytes())
    path = folder / "neighbors" / (row["snowrecon_id"] + ".json")
    lines = json.loads(path.read_bytes())
    path.write_text(json.dumps(dict(lines, unexpected="unexpected")))
    with pytest.raises(ValueError):
        checks.check_privacy(tmp_path, coordinates)
    lines["coordinates"] = [[[0, 0], [1, 1]]]
    path.write_text(json.dumps(lines))
    with pytest.raises(ValueError):
        checks.check_polygons(tmp_path, check_inholdings)
