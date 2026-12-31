"""Offline audit of terrain-first Idaho screening."""

import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_id73 as x
    from check_snowrecon_story import safe

D = x.read(x.OUT / "index.json")
F = x.read(x.OUT / "corridors.geojson")["features"]


def test_controls():
    b, *sites = x.read(x.OUT / "calibration.json")
    assert set(b["lots"]) == {
        "40111708101010000",
        "40111705101010000",
        "40111707101010000",
    }
    assert (
        b["distance_m"] == 0
        and b["lidar_m"] == 482.558837890625
        and b["qualified_m"] == 405.627197265625
    )
    assert len(sites) == 4
    for s in sites:
        assert s["ratio"] == s["lidar_m"] / s["coarse_m"]


def test_before_parcel(tmp_path, monkeypatch):
    monkeypatch.setattr(x, "W", tmp_path)
    with patch.object(x, "parcel_check") as query:
        with pytest.raises(FileNotFoundError):
            x.land()
        query.assert_not_called()


def test_path_gate(tmp_path, monkeypatch):
    monkeypatch.setattr(x, "W", tmp_path)
    monkeypatch.setattr(x.m, "init", lambda: None)
    x.init()
    z = np.tile(np.arange(75, dtype="f4") * 3.5, (9, 1))
    floor = np.zeros_like(z)
    assert len(x.search(z, None, floor)[5]) == 0
    z[:, 55:] += np.arange(20) * 3
    assert len(x.search(z, None, floor)[5]) > 0
    floor[:, :25] = np.inf
    assert len(x.search(z, None, floor)[5]) == 0


def test_corridors():
    assert len(F) == 6994 and len(x.nodes()) == 11593
    keys = []
    tops = []
    seen = set()
    for f in F:
        v = f["properties"]
        assert v["status"] in ("terrain shortlist", "cited")
        assert (
            v["top_m"] - v["bottom_m"] == v["return_m"] >= 150 and v["relief_m"] >= 150
        )
        assert v["bottom_m"] >= v["floor_m"]
        assert tuple(x.nodes()[tuple(v["node"])]) == (v["n"], v["r2"], v["floor_m"])
        assert (
            v["upper_m"] >= 50 and v["upslope_m"] <= 500 and 0 <= v["steep_pct"] <= 100
        )
        seen.add(tuple(f["geometry"]["coordinates"][-1]))
        keys.append((v["return_m"], v["upper_m"]))
        if "sources" not in v:
            tops.append(v)
    assert keys == sorted(keys, reverse=True) and len(seen) == len(F)
    assert len(F) - len(tops) == 39
    assert len(D["top"]) == 40
    for i, (a, b) in enumerate(zip(D["top"], tops), 1):
        assert b["rank"] == i and all(a[k] == v for k, v in b.items()) and a["services"]
        if a["land"].startswith("public_corridor"):
            assert a["public_base"] and not a["outside_public_m"] and not a["lots"]
        for lot in a["lots"]:
            if "block" in lot:
                assert lot["length_m"] >= a["length_m"] / 2 or lot["base"]


def test_measurements():
    returns = []
    for d in D["blocks"]:
        for j, v in d["layouts"].items():
            if "return_m" not in v:
                assert v["status"] == "no forest contact"
                continue
            records = [d["contacts"][i] for i in j.split("+")]
            assert v["connected"] and 1 <= len(records) <= 5
            assert all(
                r["same"] and r["block"] == d["block"] and not r["operating"]["trigger"]
                for r in records
            )
            for source in ["pad", "idl", "sma"]:
                assert all(r["cuts"][source]["depth_m"] <= 5 for r in records)
                assert min(r["forest_m"][source] for r in records) <= 5
            assert (
                v["status"] == "terrain short"
                and v["missing"] == 0
                and v["required"] > 0
            )
            assert all("/Elevation/1m/" in t["url"] for t in d["dem"]["windows"])
            assert x.m.qualifies(v["fit"]) and v["fit"]["floor_m"] == 1319.7895291099082
            assert set(v["clear"]) == {"cat", "tracked", "return"}
            assert v["exposure"]["avalanche_exposure"]["source_cell_m"] == 1
            assert len(v["travel_km"]) == 7 and (x.OUT / v["lines"]).exists()
            returns.append(v["return_m"])
    assert len(returns) == 6 and max(returns) == 143.494384765625
    assert not x.read(x.OUT / "handoff.json")
    assert (
        D["blocks"][1]["contacts"]["48N01E331800"]["cuts"]["idl"]["depth_m"]
        == 5.445812001123687
    )


def test_privacy_and_meter():
    for p in x.OUT.rglob("*.json"):
        safe(x.read(p))
    meter = x.read(x.OUT / "meter.json")
    assert min(meter["free_bytes"]) == meter["minimum_free"] >= 5 * 2**30
    assert meter["bytes"] < 2**31 and len(meter["tiles"]) == 21
    assert all(t["status"] == "projected" for t in meter["tiles"].values())
