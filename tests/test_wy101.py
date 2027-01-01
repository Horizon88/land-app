"""Offline checks for the WY boundary review and forest-edge strip."""

import sys, json, gzip
from collections import Counter

sys.path.insert(0, "scripts")
from snowrecon_wy101 import OUT, DOC, FIVE, UP, gate, read, sh, edges, preserve, resolve, large
from check_snowrecon_story import safe


def test_thresholds_and_holds():
    r = read(OUT / "review.json")
    assert len(r["layouts"]) == 15
    for x in r["layouts"].values():
        assert len(x["getting_there_km"]) == 7
        for k in x["lots"]:
            layers = r["table"][k]["layers"]
            assert set(layers) == {"pad", "sma", "state", "county"}
            assert large(layers) == (k in x["drop"])
        assert x["status"] in ["survey_only", "floor_near_miss"]
        assert x["status"] == resolve(x["lots"], r["table"], x["fit"])["status"]
    assert sum(bool(x["drop"]) for x in r["layouts"].values()) == 14
    assert len(r["remnants"]) == 5 and all(not x["paths"] for x in r["remnants"].values())
    five = r["layouts"][FIVE]
    assert five["fit"]["n"] == 5 and five["fit"]["r2"] == 0.9895205550133657
    assert five["status"] == "floor_near_miss" and five["fit"]["floor_m"] is None
    assert not any(x["same"] for x in r["table"][UP]["neighbors"])
    assert len(r["table"][UP]["neighbors"]) == 3
    assert r["upper"]["upper_m"] == 25.54541015625
    for source in ["pad", "sma", "state", "county"]:
        for field in ["width_m", "depth_m"]:
            layers = {s: dict(width_m=5, depth_m=5) for s in ["pad", "sma", "state", "county"]}
            assert not large(layers)
            layers[source][field] = 5.00000001
            assert (
                resolve(["a"], {"a": {"layers": layers}}, {"status": "qualified"})["status"]
                == "survey_only"
            )


def test_adjacent_strips_keep_seam():
    a = sh.box(0, 0, 12, 10)
    b = sh.box(12, 0, 24, 10)
    c = sh.box(1025, 0, 1035, 10)
    parts = list(
        preserve(
            [("a", a), ("b", b), ("c", c)],
            sh.STRtree([sh.union_all([a, b, c])]),
            edges(sh.LineString([(0, 0), (0, 10)])),
        )
    )
    assert [k for k, _, _ in parts] == ["a", "b"]
    assert parts[0][1].boundary.intersection(parts[1][1].boundary).length == 10


def test_edge_population():
    c = read(OUT / "coverage.json")
    assert len(c["mask_hashes"]) == 23 and len(c["tiles"]) == 32
    rows = dict(map(json.loads, gzip.open(OUT / "strip.jsonl.gz")))
    assert len(rows) == c["counts"]["private"] == 33890
    assert all(len(x["sha256"]) == 64 and x["gap_m"] <= 1000 for x in rows.values())
    assert sum("peak" in x for x in rows.values()) == 5809
    ranking = read(OUT / "ranking.json")
    assert len(ranking) == 1793
    assert all(x["corner"]["nf_m"] <= 5 and x["corner"]["fit"]["n"] >= 5 for x in ranking)
    assert sum(x["shortlist"] for x in ranking) == 16
    assert ranking[-1]["status"] == gate.EXCLUDED
    assert all(len(x["getting_there_km"]) == 7 for x in ranking)
    assert not any("geometry" in x or "cell" in x.get("peak", {}) for x in rows.values())


def test_screens():
    options = read(OUT / "options.json")
    v = read(OUT / "verified.json")
    n = read(OUT / "neighbors.json")
    assert len(options) == 68
    for x in options.values():
        ids = x["lots"]
        assert 1 <= len(ids) <= 5 and x["fit"]["status"] == "qualified"
        assert len(x["getting_there_km"]) == 7 and x["coarse"]["triage_only"]
        assert all(v[i]["status"] == "within tolerance" and not large(v[i]["layers"]) for i in ids)
        assert v[x["root"]]["sma_nf_m"] <= 5
        seen = {x["root"]}
        for _ in ids:
            seen.update(
                {
                    a["lot"]
                    for i in seen
                    for a in n[i]["contacts"]
                    if a["edge_m"] > 0 and a["lot"] in ids and a["lot"] in n[i]["connected"]
                }
            )
        assert seen == set(ids)


def test_identity_and_exclusions():
    d = read(DOC / "summary.json")
    assert len(d["native"]) == 8 and len({x["id"] for x in d["native"]}) == 8
    assert len(d["excluded"]) == 18 and list(d)[-1] == "excluded"
    assert all(x["status"] == gate.EXCLUDED for x in d["excluded"])
    for x in d["native"]:
        assert x["rule10"] != "clear" and x["outcome"] != "pass"
        assert x["fit"]["n"] >= 6 and x["fit"]["r2"] >= 0.4
        if x["status"] == "measured":
            m = x["measurement"]
            assert m["missing"] == 0 and m["fit"]["floor_m"] == x["fit"]["floor_m"]
            assert x["proofs"] and all(t["native"] == t["verified"] for t in x["proofs"])
        else:
            assert x["status"] == "pending_lidar" and (x.get("reason") or x["measurement"]["missing"])


def test_privacy_and_meter():
    for f in [*OUT.glob("*.json"), DOC / "summary.json"]:
        safe(read(f))
        assert not any(
            s in f.read_text().lower() for s in ["ownername", "mailaddres", "mailcity", "grantee", "@"]
        )
    with gzip.open(OUT / "strip.jsonl.gz", "rt") as stream:
        for line in stream:
            safe(json.loads(line))
    disk = read(OUT / "disk.json")
    assert all(x["bytes"] <= 2**30 and x["minimum_before"] >= 6 * 2**30 for x in disk["runs"].values())
    assert all(x["deleted"] for x in disk["cleanup"].values())
