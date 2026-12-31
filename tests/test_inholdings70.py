from pathlib import Path
from unittest.mock import patch
import sys
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_inholdings70 as a
    from check_snowrecon_story import safe

cards = a.read(a.DOC / "cards.json")
rows = cards["layouts"]


@pytest.mark.parametrize("st", ["MT", "WY"])
def test_mask_first_and_dedupe(st):
    grid = a.read(a.OUT / (st + ".json"))
    assert grid["spacing_m"] == 2000
    assert len({(i, j) for i, j, _ in grid["nodes"]}) == len(grid["nodes"])
    assert all(v["ghcn"].startswith("USS") for v in grid["stations"].values())
    for fit in grid["fits"]:
        replay = a.us.fitted([grid["stations"][i] for i in fit["stations"]])
        assert all(replay[k] == fit[k] for k in ("n", "r2", "floor_m"))
        if fit["floor_m"] is not None:
            assert fit["n"] >= 6 and fit["r2"] >= 0.4
    assert (
        sum(grid["fits"][k]["floor_m"] is not None for i, j, k in grid["nodes"])
        == grid["qualified"]
    )
    records = a.read(a.OUT / (st + "-inventory.json"))
    triage = a.read(a.OUT / (st + "-triage.json"))
    cited = {r["pid"] for r in records.values() if r.get("citation")}
    assert len(records) == cards["summary"][st]["records"]
    assert set(triage) == {i for i, r in records.items() if r["reason"] == "triage"}
    for i, t in triage.items():
        r = records[i]
        assert r["pid"] not in cited and r["outside_m2"] == 0 and r["gap_m"] <= 5
        assert t["status"] == "triage_only" and t["reason"] and "pass" not in t
        assert t["floor_m"] == r["fit"]["floor_m"]
    rings = a.read(a.OUT / (st + "-rings.json"))
    assert set(rings) == {
        i for i, t in triage.items() if t.get("high_m", 0) - t["floor_m"] >= 145
    }
    for i, r in rings.items():
        assert all(
            v["reason"] and (i == j or v["boundary"]) for j, v in r["contacts"].items()
        )


def test_own_mask_and_native():
    geo = a.read(a.OUT / "footprints.json")
    assert len(rows) == len(geo) == 12
    masks = {s: a.sh.geometry.shape(a.read(a.DOC / (s + ".geojson"))) for s in a.STATES}
    for k, r in rows.items():
        g = a.sh.geometry.shape(geo[k])
        assert masks[r["state"]].covers(g)
        f = r["fit"]
        assert (f["lat"], f["lon"]) == pytest.approx(
            (g.centroid.y, g.centroid.x), abs=1e-10, rel=0
        )
        stations = a.read(a.OUT / (r["state"] + ".json"))["stations"]
        near = [
            i
            for i, v in stations.items()
            if a.us.sl.distance((f["lat"], f["lon"]), (v["lat"], v["lon"])) <= 60
        ]
        assert [v["id"] for v in f["stations"]] == near
        assert (
            f["floor_m"]
            == a.us.fitted([stations[i] for i in near])["floor_m"]
            == r["lidar"]["fit"]["floor_m"]
        )
        assert (
            not r["grid"]["missing"]
            and not r["lidar"]["missing"]
            and len(r["grid"]["sha256"]) == 64
        )
        assert r["native"] and all("USGS_1M_" in u for u in r["native"])
        assert r["lidar"]["assessment"] == "fail" and r["lidar"]["return_m"] < 150
        assert (
            set(r["rule10"]) == set(r["lots"]) and not r["claim"] and not r["promote"]
        )
        assert len(r["getting_there_km"]) == 7
        for v in r["details"].values():
            assert a.m.permitted(v["sources"])
            assert max(v["high"]["pad_m"], v["high"]["sma_m"]) <= 5
    assert max(r["lidar"]["return_m"] for r in rows.values()) == 103.78515625


def test_combinations_and_per_lot():
    assert set(a.benchmark()) == {
        "40111708101010000",
        "40111705101010000",
        "40111707101010000",
    }
    g = {i: set(range(7)) - {i} for i in range(7)}
    opts = a.candidates(g, {i: 1 if i < 6 else 2 for i in g}, {0})
    assert (
        (0,) in opts
        and (0, 1) in opts
        and max(map(len, opts)) == 5
        and all(6 not in x for x in opts)
    )
    pair = next(v["lots"] for v in rows.values() if len(v["lots"]) == 2)
    assert all([i] in [v["lots"] for v in rows.values()] for i in pair)
    assert a.m.permitted({"pad": dict(depth_m=5, width_m=5)})
    assert not a.m.permitted({"pad": dict(depth_m=5, width_m=5.001)})


def test_gate_and_operating_land():
    for s in ("MT Phase 6", "MT QL2", "WY state"):
        c = dict(area="one", passed=True)
        assert not a.lidar_gate(s, [c, c])
        assert a.lidar_gate(s, [c, dict(area="two", passed=True)])
    assert not a.lidar_gate("10 m")
    audit = a.read(a.OUT / "rule10.json")
    for i in ["25033610101010000", "25033611101010000", "25033614101010000"]:
        assert audit["cadastral"]["lots"][i]["inside"]
    assert all(
        a.disposition(v) == v["status"] != "clear" for v in audit["lots"].values()
    )
    assert sum(v["status"].startswith("not a lead") for v in rows.values()) == 2
    assert sum(v["status"] == "operating land review" for v in rows.values()) == 2


def test_privacy_claims_and_budget():
    for p in [*a.OUT.glob("*.json"), *a.DOC.glob("*json")]:
        safe(a.read(p))
    claims = a.read(a.edge.ROOT / "data/snowrecon_us_lidar_claims.json")
    lots = [i for k in claims for i in k.split("+")]
    assert len(lots) == len(set(lots)) and not set(lots).intersection(
        i for r in rows.values() for i in r["lots"]
    )
    run = a.read(a.OUT / "run.json")
    assert 0 < run["bytes"] <= 2**31 and min(run["free_bytes"]) >= 5 * 2**30
