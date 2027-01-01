"""Check the endpoint audit independently of network availability."""

import json, sys, math
from pathlib import Path
from unittest.mock import patch
import numpy as np

D = Path(__file__).resolve().parents[1] / "docs/snowrecon_us/reach109"
with patch.object(sys, "path", [str(D.parents[2] / "scripts"), *sys.path]):
    import snowrecon_sweep109 as sweep
    from check_snowrecon_story import safe


def read(k):
    return json.loads((D / (k + ".json")).read_bytes())


def test_no_road_or_shorter_discretion():
    assert sweep.gate(150, 1000)
    assert not sweep.gate(150, 1000.0000001)
    assert not sweep.gate(149.99999, 500)
    # A transit cell may be the only stop within range.
    z = np.array([2230.0, 2200.0, 2080.0, 2010.0])
    start, parent = sweep.highest(z, np.array([1, 2, 0]), np.array([2, 3, 1]))
    assert start[2] == 0 and parent[2] == 1
    assert sweep.gate(z[start[2]] - z[2], 999) and not sweep.gate(
        z[start[3]] - z[3], 1001
    )
    stops = read("stops")
    assert len(stops) == 39 and sum(s["eligible"] for s in stops) == 23
    assert all(s["eligible"] == sweep.gate(s["drop_m"], s["road_m"]) for s in stops)
    assert stops[23]["short_m"] == 0.4991455078125


def test_windows_and_lots():
    old = read("../mt96/dossier")
    data = read("layouts")
    assert set(data) == set(sweep.options) and len(data) == 35
    assert read("upper-neighbours") == read("../mt96/upper-neighbours")
    assert sum(map(len, read("upper-neighbours").values())) == 44
    assert all(x["same_full_tuple"] for x in read("record").values())
    assert len(read("upper-boundary")) == 6
    for v in read("upper-boundary").values():
        assert all(max(x["depth_m"], x["width_m"]) <= 5 for x in v["sources"].values())
    assert all(
        v["different"] == 0 and v["resolution_m"] == 1
        for v in read("native")["identity"]
    )
    assert read("native")["grid"]["missing"] == 0
    for k, v in data.items():
        ref = old if k == old["key"] else sweep.options[k]
        assert v["fit"] == ref["fit"]
        if "native" in ref:
            assert v["sha256"] == ref["native"]["sha256"]
        assert len(v["travel"]) == 7 and v["travel"] == read("travel")[k]
        if v["best"]:
            assert (
                v["status"] == "road_gate_clears"
                and v["within"] == v["above_within"] == 23
            )
            assert (
                v["best"]["drop_m"] == 157.9189453125
                and v["best"]["road_m"] == 784.0867941459047
            )
            assert v["closest"]["road_m"] == 771.792222994546
        else:
            assert v["status"] == "road_gate_fails" and v["longest"]["drop_m"] < 150
    assert data[old["key"]]["longest"]["drop_m"] == 241.3802490234375
    assert data[old["key"]]["longest"]["road_m"] > 1215


def test_loop_and_private():
    rows = read("capacity")
    assert (
        set(rows)
        == set(read("bounds"))
        == {k for k, v in read("layouts").items() if v["best"]}
    )
    assert len(rows) == 18
    assert all(
        v["clear"] and v["peak_reachable"] and 4 < v["days"] < 5 for v in rows.values()
    )
    lines = read("short")
    assert lines["cat"]["polyline"][0] == lines["descent"]["polyline"][-1]
    assert lines["cat"]["polyline"][-1] == lines["descent"]["polyline"][0]
    assert all(-25 <= g <= -15 for g in lines["descent"]["grade_deg"])
    assert lines["cat"]["max_deg"] <= 25
    assert (
        min(
            v["nearest_private_m"]
            for v in read("bounds").values()
            if v["nearest_private_m"]
        )
        == 2179.033426394912
    )
    gap = read("lots")["gap"]
    assert gap["track_overlap_m"] == read("../mt96/map")["overlap_m"]["internal"] > 13
    assert math.isclose(
        gap["designated_m"], read("../mt96/verification")["gap_to_road_m"]
    )
    assert gap["inside"] and gap["nearest_m"] == gap["overlap_m"] > 0
    for v in read("variants").values():
        assert v["length_m"] > 1000 and v["gap_m"] > 0 and v["overlap_m"] == 0


def test_evidence_only():
    s = read("status")
    assert (
        not s["claim"]
        and not s["promote"]
        and s["result"] == read("../mt96/dossier")["verdict"]
    )
    assert s["avalanche"] == s["ten"] == "unresolved"
    assert all(x["land"] == "unresolved" for x in read("land").values())
    assert read("roads")["unverified_m"] == 650.9399312163174
    assert len(read("south")["segments"]) == 6
    e = read("exposure")
    assert (
        e["kind"] == "avalanche_review_evidence"
        and e["status"] == "avalanche review: unresolved"
    )
    for name, n in [("original", 1938), ("short", 325)]:
        cells = read(name + "-cells")
        v = e["results"][name]
        assert len(cells) == n and v["mean_pct"] == sum(x["canopy"] for x in cells) / n
        for x in cells:
            assert (
                30 <= x["slope"] <= 50
                and 0 <= x["aspect"] < 360
                and 0 <= x["canopy"] <= 100
            )
            assert x["path"][0] == x["y"] * e["width"] + x["x"]
            assert all(h["entry"] in x["path"] for h in x["hits"].values())
        for target, stats in v["stats"].items():
            drops = [
                x["hits"][target]["drop_m"]
                for x in cells
                if target in x["hits"] and x["hits"][target]["drop_m"] > 0
            ]
            assert max(drops) == stats["max_drop_m"] and len(drops) == stats[
                "above"
            ] == sum(stats["segments"].values())


def test_release():
    for p in D.glob("*.json"):
        safe(json.loads(p.read_bytes()))
    for p in ["index.html", "review.js"]:
        safe((D / p).read_text())
    disk = read("disk")
    assert (
        disk["removed"]
        and disk["metered"] + disk["additional_metadata_reserved"] < 2**30
    )
    assert all(
        "?" not in x["url"] and x["free_bytes"] >= 6 * 2**30
        for log in read("requests").values()
        for x in log["requests"]
    )
