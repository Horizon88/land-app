"""Offline verification. Source lots and published claims remain unchanged."""

import gzip, json, sys, subprocess
from pathlib import Path
from collections import Counter
from unittest.mock import patch

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_review84 as v
    from check_snowrecon_story import safe
read = v.read
doc = v.OUT
audit, grass, region = [
    read(doc / (name + ".json")) for name in ("review", "grass", "field")
]


def test_compare():
    assert (
        audit["module"]
        == v.idaho.blob(v.gate.__file__)
        == "639e9d5b48280e4d83a252400cbc9f5b9386950d"
    )
    rows = audit["comparison"]
    assert len(rows) == 1595 and set(rows) == set(v.flagged)
    assert (
        Counter(r["classification"] for r in rows.values())
        == audit["counts"]
        == dict(unchanged=1465, pass_to_fail=7, delegated=123)
    )
    history = v.earlier()
    assert len(audit["attention"]) == 1
    for k, r in rows.items():
        parent = v.flagged[k]
        assert (
            parent["fit"]["floor_m"] == r["own"]
            and parent["earlier_floor_m"] == r["old"] != r["own"]
        )
        for f in [r["own"], r["old"]]:
            fit = audit["fits"][str(f)]
            assert fit["n"] == len(fit["stations"]) >= 6 and fit["r2"] >= 0.4
        assert len(r["travel"]) == 7
        if r["delegated"]:
            assert parent["state"] == "WA" and "after" not in r
            continue
        x = history[k, r["old"]]
        inp = v.b.raw_inputs(x)
        assert r["before"] == v.tier(inp, x)
        assert r["after"] == v.tier(dict(inp, vert_above_floor_m=r["vertical_m"]), x)
        if r["classification"] == "pass_to_fail":
            assert r["margin_m"] < -5 and r["after"] == "fail"
            assert r["old_vertical_m"] < r["relief_m"]
    (item,) = audit["attention"].values()
    assert (
        item["labels"] == ["FSE-19-MT-5C0A3CA49977601A"]
        and item["vertical_m"] == 139.2060153968614
    )
    assert not subprocess.check_output(
        [
            "git",
            "diff",
            "--name-only",
            audit["base"],
            "--",
            "scripts/snowrecon_search_gate2.py",
            "data/snowrecon_us_lidar_claims.json",
            "docs/snowrecon_us/audit82",
            ":(exclude)docs/snowrecon_us/audit82/index.html",
            "scripts/snowrecon_us_gates.py",
        ]
    )


def test_holds():
    source = read(v.b.DOC / "blocks.json")
    assert len(audit["land"]) == 57
    for k, r in audit["land"].items():
        assert r["decision"] == "review"
        x = source["layouts"][k]
        assert x["decision"] == "review" and not x["fragments"]
        assert r["grid"] == source["grids"][x["grid"]]["info"]["sha256"]
        for layers in r["sources"].values():
            assert set(layers) == {"pad", "sma", "state"}
            assert all(max(t["width_m"], t["depth_m"]) <= 5 for t in layers.values())
    assert sorted(
        x["missing"]
        for x in audit["coverage"].values()
        if x["decision"] == "pending_lidar"
    ) == [496108, 1343195]
    assert audit["u08"]["lots"] == v.read(v.us("close66/396.json"))["roots"]
    assert audit["u08"]["fit"]["status"] == "no_R0_floor"


def test_sweet_grass():
    b = grass["benchmark"]
    assert set(b["lots"]) == set(v.edge.ob.SWEET_IDS[:3])
    assert (b["floor_m"], b["return_m"], b["vertical_m"]) == (
        2236.420707153126,
        482.558837890625,
        804.4054647218741,
    )
    assert v.b.key(b["lots"]) not in audit["comparison"]
    assert set(grass["references"]) == {"base-east", "base-north-west"}
    assert (
        len(grass["first"]) == 12
        and sum(x["same_owner"] for x in grass["first"].values()) == 2
    )
    assert len(grass["second"]) == 22
    assert (set(grass["first"]) | set(grass["second"])) <= grass["checks"].keys()
    assert not any(
        "measurement" in r
        for r in grass["layouts"].values()
        if set(r["lots"]) == set(b["lots"])
    )
    assert set(x["land"] for x in audit["controls"]) == {v.gate.EXCLUDED}
    assert {i for x in audit["controls"] for i in x["lots"]} >= set(v.idaho.YC) | {
        "16-014-0002",
        "230120211",
        "25042535101010000",
    }


def test_measurements():
    for d in [grass, region]:
        flags = []
        measured = 0
        for k, r in d["layouts"].items():
            flags.append(r["land"] == v.gate.EXCLUDED)
            assert r["decision"] != "pass" and not r["claim"] and not r["promote"]
            assert len(r["travel_km"]) == 7 and 1 <= len(r["lots"]) <= 3
            assert {d["ledger"][i]["block"] for i in r["objects"]} == {r["block"]}
            if "measurement" not in r:
                continue
            measured += 1
            assert r["boundary_ok"] and r["fit"]["status"] == "qualified"
            assert all(v.a.m.permitted(d["ledger"][i]["sources"]) for i in r["objects"])
            assert not flags[-1]
            assert all(
                t["valid"] > 0 and t["resolution_m"] == 1 and t["different"] == 0
                for t in d["grids"][r["grid"]]["tests"]
            )
            assert not r["measurement"]["missing"] and r["exposure"] is not None
        assert flags == sorted(flags) and measured <= 10


def test_coverage_privacy_claims():
    for d in [grass, region, audit]:
        safe(d)
    for f in v.DATA84.glob("*.json"):
        safe(read(f))
    assert all(
        0 <= x["meter"] <= 2**31 and x["minimum_free"] >= 5 * 2**30
        for x in region["runs"].values()
    )
    claims = read(v.us("lidar_claims.json"))
    lots = [i for k in claims for i in k.split("+")]
    assert len(lots) == len(set(lots))
    count = 0
    for file in v.DATA84.rglob("paths.jsonl.gz"):
        with gzip.open(file) as f:
            for line in f:
                x = json.loads(line)
                safe(x)
                assert v.gate.shortlist(
                    x["drop_m"], v.r.CAL["corridor"]["calibration"]
                )["keep"]
                count += 1
    assert count == sum(g.get("kept", 0) for g in region["groups"].values())
    assert region["after"] + region["pending"] == 2787 - 62


def test_bounds_and_pending():
    w = read(v.DATA84 / "windows.json")
    b = read(v.DATA84 / "bounds.json")
    proof = b["windows"]
    scans = {k for k, r in w.items() if "kept" in r}
    missing = {k for k, r in w.items() if "missing_tiles" in r}
    assert (
        len(w) == 1593
        and len(scans) == 509
        and len(proof) == 1072
        and len(missing) == 12
    )
    assert set(w) == scans | proof.keys() | missing
    assert all(w[k]["missing_tiles"] == ["n50w111"] for k in missing)
    assert region["after"] == 2713 and region["pending"] == 12
    for k, x in proof.items():
        assert x["max_terrain_m"] + 1 < x["min_node_floor_m"] + 150
        for t in x["tiles"]:
            h = b["tiles"][t]
            if (
                h.get("maximum")
                and not h.get("approximate")
                and float(h["maximum"]) <= x["max_terrain_m"]
            ):
                continue
            top = b["extrema"][t][k]
            assert top is None or top <= x["max_terrain_m"]
    poly = read(v.DATA84 / "crazy.geojson")
    assert v.sh.geometry.shape(poly["geometry"]).covers(
        v.sh.geometry.shape(v.r.CAL["corridor"]["line"])
    )
    assert not set(poly["properties"]["intersecting"]) & set(w)
    assert Counter(
        x["grid_missing_cells"]
        for x in region["layouts"].values()
        if "attempted_grid" in x
    ) == {3243830: 7, 335722: 1}
    assert len(region["near"]) == 99
    assert set(region["near"]) == {
        k
        for d in (region, grass)
        for k, x in d["layouts"].items()
        if x["fit"]["status"] == "floor_near_miss"
    }
