"""Offline checks of the eastern Oregon comparison and direct native windows."""

from collections import Counter
import sys

sys.path.insert(0, "scripts")
from snowrecon_eor120 import ROOT, D, COUNTIES, read
from snowrecon_search_gate2 import floor_status
from check_snowrecon_story import safe
from check_snowrecon_privacy import check_dossiers


def load(s):
    return read(D / (s + ".json"))


def test_priority():
    assert load("prior")["terrain_clear"] == 0 and load("prior")["five"] == 144
    rows = [r for c in COUNTIES for r in load("reported" + c)]
    assert len(rows) == 345 and sum(r["status"] == "qualified" for r in rows) == 1
    (first,) = load("priority")
    assert (
        first["valid"] == first["cells"] > 0
        and first["stops"]["longest"]["margin_m"] < 0
    )
    assert first["outcome"] == "return short"
    assert sum("rank" in r for c in COUNTIES for r in load("inventory" + c)) == 37


def test_groups():
    assert set(load("summary")) == {"41001", "41061", "41063"}
    counts = Counter()
    for c in COUNTIES:
        groups = load("groups" + c)
        contacts = load("contacts" + c)
        cuts = load("cuts" + c)
        pool = {k: g[0] for g in groups for k in g}
        assert len(pool) == sum(map(len, groups)) == len(cuts)
        for k in pool:
            v = contacts[k]
            assert v["status"] == "record comparison" and not v["flags"]["public"]
            if c == "41063":
                assert v["overlap_ratio"] >= 0.995
            if all(
                max(m["depth_m"], m["width_m"]) <= 5 for m in cuts[k]["layers"].values()
            ):
                assert cuts[k]["removed_m2"] == 0
        for r in load("inventory" + c):
            if "rank" in r:
                continue
            counts[r["status"]] += 1
            assert len(r["travel"]) == 7
            assert (r["id"] in pool) == (r["status"] == "record comparison")
        for r in load("sets" + c) + load("reported" + c):
            lots = set(r["lots"])
            assert 1 <= len(lots) <= 3 and len({pool[k] for k in lots}) == 1
            reached = {min(lots)}
            for _ in lots:
                reached |= {
                    k
                    for j in reached
                    for k, v in contacts[j]["neighbors"].items()
                    if k in lots and v["same"] and v["edge_m"] > 0
                }
            assert reached == lots
            if r["fit"]:
                assert r["status"] == floor_status(r["fit"])
            if r.get("estimate"):
                assert (
                    r["status"] == "qualified" and r["estimate"]["status"] == "estimate"
                )
                assert r["estimate"]["best_m"] >= r["estimate"]["return_m"]
                assert "stops" not in r
    assert (
        sum(counts.values()) == 848 and counts["not a lead: resort or club land"] == 3
    )


def test_measurement():
    native = load("native")
    ranking = load("ranking")
    cap = load("capacity")
    assert len(ranking) == 431 and len(native) == 15
    assert [r["id"] for r in native] == ranking[:15]
    assert len(cap) == 2
    for r in native:
        assert r["fit"]["status"] == "qualified" and r["fit"]["n"] >= 6
        assert (
            r["transform"][0] == 1
            and r["transform"][4] == -1
            and r["valid"] == r["cells"] > 0
        )
        assert all(
            v["url"].startswith(
                "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1m/"
            )
            for v in r["products"]
        )
        assert len(r["travel"]) == 7
        s = r["stops"]
        if r["id"] not in cap:
            assert s["longest"]["drop_m"] < 145 and s["above_within"] == 0
            continue
        d = load(r["id"])
        assert (
            all(d["route"]["clear"].values()) and d["route"]["exposure"]["area_m2"] > 0
        )
        assert (
            d["endpoint"]["drop_m"] >= 150
            and d["endpoint"]["road_m"] <= 1000
            and d["endpoint"]["margin_m"] >= 0
        )
        assert d["component_fit"]["floor_m"] == r["fit"]["floor_m"]
        parts = cap[r["id"]]
        assert sum(v["endpoints"] for v in parts) == s["above_within"]
        assert max(v["days"] for v in parts) == d["terrain"]["days"] < 3
        assert all(
            not load("comparison")[k][t]
            for k in r["lots"]
            for t in ("entity_trigger", "zone_trigger", "mail_trigger")
        )
        assert load("overlay")[r["id"]]["operating_min_m"] > 5000
    assert sum(v["stops"]["above_within"] for v in native) == 1004


def test_release():
    check_dossiers()
    for p in D.glob("*.json"):
        safe(read(p))
    log = load("disk")
    assert sum(x["bytes"] for x in log["requests"]) == log["total_bytes"] <= 2**30
    assert min(r["free"] for r in log["requests"]) >= 6 * 2**30
    assert log["after_cleanup"]["free"] >= 5 * 2**30
    deck = read(ROOT / "docs/dossiers/us-eor120.json")
    targets = read(ROOT / "docs/dossiers/targets.json")["parcels"]
    assert len(deck) == len(load("locations")) == 2291
    for row in deck:
        k = "D-us-eor120-" + row["id"]
        assert targets[k] == ["dossier-us-eor120", k]
