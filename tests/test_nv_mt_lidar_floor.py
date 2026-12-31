"""Offline audit of the native DEM follow-up."""

import json, sys
from pathlib import Path
from unittest.mock import patch
import numpy as np
import pytest
import rasterio as rio

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_nv_mt_lidar_floor as f


def data(name="results"):
    return f.read(f.OUT / (name + ".json"))


def test_pixels(tmp_path, monkeypatch):
    monkeypatch.setattr(f.e, "guard", lambda: 10 * 2**30)
    path = tmp_path / "native.tif"
    a = np.arange(128 * 128, dtype=np.float32).reshape(128, 128)
    a[0, 0] = -999999.0
    with rio.open(
        path,
        "w",
        driver="GTiff",
        width=128,
        height=128,
        count=1,
        dtype="float32",
        crs=26911,
        nodata=-999999.0,
        transform=rio.transform.from_origin(100, 200, 1, 1),
    ) as d:
        d.write(a, 1)
    source, cog = f.convert(path, tmp_path / "converted.tif")
    assert source == cog
    with rio.open(path, "r+") as d:
        a[1, 2] += 0.125
        d.write(a, 1)
    assert f.identity(path) != cog
    tiles = data("sources")["tiles"]
    assert len(tiles) == 10
    for t in tiles:
        assert t["native"] == t["local"] and t["max_pixel_difference_m"] == 0
        assert t["bytes"] > 0 and t["native"]["crs"] and len(t["native"]["sha256"]) == 64


def test_station_decisions():
    d = data()["floors"]
    for k, fit in d.items():
        assert all(
            s["distance_km"] <= 60 and s["ghcn_id"].startswith("USS") and s["id"].endswith(":SNTL")
            for s in fit["stations"]
        )
        assert f.us.fitted(fit["stations"])["floor_m"] == fit["floor_m"]
        if k == f.C:
            assert fit["floor_m"] is None and fit["n"] == 4 and len(fit["excluded"]) == 2
            assert fit["reason"].startswith("no_R0_floor")
        else:
            assert fit["n"] == 6 and fit["floor_m"] == 2442.5921944246443
            assert f.us.fitted(fit["stations"][:5])["floor_m"] is None


def test_meter(tmp_path, monkeypatch):
    for m in data("sources")["meter"].values():
        assert m["bytes_reserved"] <= 2**31 and m["minimum_at_transfer"] >= 5 * 2**30
    monkeypatch.setattr(f.e, "WORK", tmp_path)
    with patch.object(f.e.shutil, "disk_usage") as space:
        space.return_value.free = 5 * 2**30
        f.e.charge(2**31)
        with pytest.raises(RuntimeError, match="meter"):
            f.e.charge(1)
        space.return_value.free -= 1
        with pytest.raises(RuntimeError, match="disk"):
            f.e.guard()


@pytest.mark.parametrize(
    "value,tier", [(144.9999, "fail"), (145, "discretion"), (149.9999, "discretion"), (150, "pass")]
)
def test_exact(value, tier):
    r = f.us.evaluate(
        dict(
            vert_above_floor_m=200,
            road_m=10,
            steep_sustained=False,
            transport=True,
            ski_ac_above_floor=300,
            return_15_25_m=value,
            models={f.us.CFG["active"]: dict(days_without_refill=4)},
        )
    )
    assert r["tier"] == tier
    if tier == "discretion":
        assert r["shortfall"]["value"] == value


def test_complete():
    d = data()
    groups = d["parents"]
    assert [len(groups[k]) for k in (f.A, f.B, f.C)] == [257, 30, 16]
    assert set(groups[f.B]) <= set(groups[f.A])
    assert len(d["layouts"]) == 273 and len(d["top"]) == 2
    for k in groups[f.C]:
        v = d["layouts"][k]
        assert v["status"] == "no_R0_floor" and "vertical_m" not in v
    for r in [d["layouts"][k] for k in groups[f.A]] + list(d["top"].values()):
        if r["status"] == "pending":
            assert r["id"].startswith("FSE-28-") and r["host"] == "ftpgeoinfo.msl.mt.gov"
            assert 0 < r["missing_cells"] == len(r["missing_grid_indices"]) < r["required_cells"]
            assert "return_m" not in r
            continue
        assert r["status"] == "measured"
        assert r["return_m"] == r["gates"]["intermediate"]["value"]
        assert r["vertical_m"] == r["gates"]["floor"]["value"]
        if r["assessment"] == "pass":
            assert r["both_clear"] and not r.get("boundary_review") and not r.get("disconnected")
            assert all(g["pass"] for g in r["gates"].values())
        if r.get("boundary_review"):
            assert r["assessment"] == "boundary_review"
    assert d["counts"][f.B] == {"pass": 2, "fail": 11, "boundary_review": 17}


def test_no_new_claim_or_tier():
    assert not any("nv_mt_lidar" in r["source"] for r in f.read(f.n.CLAIMS).values())
    assert {k: r.get("tier") for k, r in f.cards()} == {f.A: "pending_lidar", f.B: "pass", f.C: None}
    assert all(x["tier"] == "pending_lidar" and not x["passed"] for x in f.mt_rows().values())
