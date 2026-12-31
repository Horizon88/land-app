from pathlib import Path
import sys, csv
from collections import Counter
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_eor_edges as f
from snowrecon_eor_edges import mask, OUT, read, sh
from snowrecon_rank59 import fit
from check_snowrecon_story import safe

C = read(OUT / "candidates.json")
B = read(OUT / "blocks.json")
M = read(OUT / "stations.json")


def test_mask_first_and_replay(monkeypatch, tmp_path):
    assert mask.qualifies(dict(n=6, r2=0.4, floor_m=1500))
    assert not mask.qualifies(dict(n=5, r2=0.99, floor_m=1500))
    assert not mask.qualifies(dict(n=7, r2=0.39999999, floor_m=1500))
    assert not mask.qualifies(dict(n=7, r2=0.8, floor_m=None))
    monkeypatch.setattr(mask, "OUT", tmp_path)
    mask.build()
    for name in ["nodes.csv", "mask.geojson", "stations.json"]:
        assert (tmp_path / name).read_bytes() == (OUT / name).read_bytes()
    monkeypatch.setattr(f, "masks", lambda: {})
    with pytest.raises(AssertionError):
        f.prep()


def test_grid():
    with (OUT / "nodes.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 16995
    assert sum(bool(x["floor_m"]) for x in rows) == 3051
    assert len({(x["easting"], x["northing"]) for x in rows}) == len(rows)
    grid = read(f.PUBLIC / "grid.json")
    assert len(grid["nodes"]) == len(rows)
    assert set(C) == set(f.masks()) == set(mask.COUNTIES) - {"41025"}
    for r, (x, y, c, j) in zip(rows, grid["nodes"]):
        assert x * 2000 == int(r["easting"]) and y * 2000 == int(r["northing"])
        assert r["county"] == mask.COUNTIES[c]
        assert grid["fits"][j] == [r[k] for k in ["n", "r2", "floor_m", "stations"]]
        keys = r["stations"].split("|") if r["stations"] else []
        assert int(r["n"]) == len(keys)
        assert all(M["stations"][k]["ghcn"].startswith("USS") for k in keys)
    for r in rows[::131]:
        lon, lat = mask.inverse(float(r["easting"]), float(r["northing"]))
        a = fit(lat, lon)
        assert (a["n"], a["r2"], a["floor_m"]) == (
            int(r["n"]),
            float(r["r2"]) if r["r2"] else None,
            float(r["floor_m"]) if r["floor_m"] else None,
        )


def test_inventory_and_floor():
    stats = Counter()
    for code, rows in C.items():
        prior = f.prior(code)
        assert len({r["oid"] for r in rows}) == len(rows)
        for r in rows:
            stats[r["status"]] += 1
            if r["lot"] in prior or r["status"] == "cited":
                assert r["status"] == "cited" and r["sources"] and "fit" not in r
            if "high_m" in r:
                fit_at = r["fit"]
                assert fit(fit_at["lat"], fit_at["lon"]) == fit_at and mask.qualifies(fit_at)
                assert r["gap_m"] <= 5 and r.get("depth_m", 0) <= 5
                assert r["vertical_m"] == max(0, r["high_m"] - max(r["low_m"], fit_at["floor_m"]))
                assert r["vertical_m"] < 145
            if r["status"] == "boundary_review":
                assert r["depth_m"] > 5
            if r["status"] == "mask_edge":
                assert r["outside_m2"] > 0
    assert sum(stats.values()) == 3061 and stats["cited"] == 1491 and stats["below_vertical"] == 363


def test_rings():
    assert len(B["seeds"]) == 5 and len(B["lots"]) == 25
    assert B["sma"]["10S35E09DD02402"]["depth_m"] == 36.731961292613676
    assert len(B["layouts"]) == 412
    for k, r in B["layouts"].items():
        ids = k.split("+")
        assert set(ids) & set(B["seeds"]) and len(ids) <= 5
        a = r["fit"]
        assert fit(a["lat"], a["lon"]) == a
        assert not {"tier", "claim", "pass", "score"} & r.keys()
        assert len(r["getting_there_km"]) == 7
        if any(B["sma"][j]["depth_m"] > 5 for j in ids):
            assert r["status"] == "boundary_review"
        else:
            assert all(B["lots"][j].get("depth_m", 0) <= 5 for j in ids)
            assert r.get("optimistic", r)["vertical_m"] < 145
    assert set(B["operating"]["footprints"]) == set(B["sma"])
    assert all(not x["inside"] and x["distance_m"] > 5 for x in B["operating"]["footprints"].values())
    assert all(x["irs"] == "incomplete" for x in B["review"]["seeds"].values())


def test_scope_privacy_and_budget():
    for p in [*OUT.glob("*.json"), f.PUBLIC / "grid.json"]:
        safe(read(p))
    s = read(OUT / "sources.json")
    assert sum(r["bytes"] for r in s["requests"]) == s["bytes"] <= 2**31
    assert (
        min(min(r["before"], r["after"]) for r in s["requests"]) == s["minimum_free_bytes"] >= 5 * 2**30
    )
    for r in s["requests"]:
        if "start" in r:
            assert (
                r["http"] == 206 and len(r["sha256"]) == 64 and r["end"] - r["start"] + 1 == r["bytes"]
            )
