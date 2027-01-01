"""Offline evidence checks for the frozen Montana split and Ravalli layout."""

import json, sys, math
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    from check_snowrecon_story import safe
    from snowrecon_mtaccess111 import same, classify
    from snowrecon_mtqueue111 import D, Q, order, read, shapes, sh
    from snowrecon_mtmeasure111 import trigger


def load(name):
    return read(D / (str(name) + ".json"))


def test_walk():
    v = load("walk")
    a, b = v["crossings"]
    assert a["end_m"] == b["start_m"] == 158.92542426733735
    assert v["legal"] == v["winter"] == "unknown" and not v["entirely_private"]
    assert all((D / p).exists() for p in b["sources"])
    assert not same([a, b], "G1") and same([a], "G1")
    for status in [
        "contact_only",
        "ownership_unverified",
        "other_owner",
        "same_block",
        "mail_only",
        "agent_only",
        "tax_only",
    ]:
        assert classify([a, dict(b, status=status, block="G2")], "G1") == "unresolved"
    assert classify([a, b], "G1") == v["reach"]
    assert load("loop") == read(D.parent / "report-ready/mt96/loop.json")
    services = load("services")
    assert len(services) == 10 and all(
        (len(x["responses"]) == 1 or x["responses"] == [302, 404])
        and x["at"]
        and x["status"].startswith("unavailable")
        for x in services.values()
    )


def test_queue():
    rows = load("queue")
    assert [x["rank"] for x in rows] == order and sorted(order) == list(range(1, 91))
    assert sum(x["status"].startswith("queued") for x in rows) == 65
    assert sum(x["status"] == "measured" for x in rows) == 24
    assert len(list(D.glob("stop-*.json"))) == 30
    for row in rows:
        assert row["lots"] == Q[row["rank"]]["lots"]
        if row["status"] != "measured":
            continue
        v = read(D / row["result"])
        assert v["longest"]["drop_m"] >= max(x["return_m"] or 0 for x in row["prior"])
        assert v["lots"] == row["lots"] and len(v["travel"]) == 7
        assert v["terrain"]["trigger"] == trigger(v["terrain"])
        assert v["fit"]["n"] >= 6 and v["fit"]["r2"] >= 0.4
    for path in D.glob("*/native.json"):
        for grid in read(path):
            assert all(
                t["valid"] and t["resolution_m"] == 1 and t["different"] == 0
                for t in grid["tests"]
            )
    assert load("chain/native")[0]["different"] == 147498


def test_extensions():
    additions = load("additions")
    core = load("stop-51")
    assert len(additions) == 8
    flags = {**load("flags"), **load("addition-flags")}
    for x in additions:
        v = load("stop-" + str(x["measurement"]))
        assert set(v["lots"]) == set(core["lots"]) | {x["added"]}
        assert len(v["lots"]) == 5 and all(
            flags[k]["block"] == x["block"] == "Q6" for k in v["lots"]
        )
        assert x["before"] == core["terrain"] and x["after"] == v["terrain"]
        assert x["after"]["return_m"] >= x["before"]["return_m"]
    assert 150 - load("stop-103")["terrain"]["return_m"] == 2.0390625
    assert load("stop-104")["fit"]["floor_m"] < core["fit"]["floor_m"]
    assert load("stop-105")["fit"]["stations"] == core["fit"]["stations"]
    assert (
        load("stop-105")["fit"]["floor_m"]
        == load("overlay")["pair_fit"]["floor_m"]
        == core["fit"]["floor_m"]
    )


def test_ravalli():
    v = load("stop-105")
    assert v["above_within"] == v["within"] == 45 and v["endpoints"] == 253257
    assert v["best"]["drop_m"] == 163.6060791015625 and v["terrain"]["days"] > 3
    assert v["terrain"]["peak_reachable"]
    assert load("site")["outside_m"] == 0
    assert math.isclose(load("roads")["boundary_gap_m"], v["best"]["road_m"])
    assert load("roads")["segments"][0]["winter"] == "unresolved"
    assert load("control")["indirect"] == "unresolved"
    assert not any(t for x in load("control")["lots"].values() for t in x.values())
    assert set(v["lots"]) <= set(load("neighbours")) | set(load("outer"))
    assert load("route-105")["exposure"]["area_m2"] == 16941
    lots = shapes("extra")
    pair = sh.union_all(
        [lots[k] for k, x in load("site")["sections"].items() if x["return_m"]]
    )
    from snowrecon_mtqueue111 import transform, edge

    for path in load("route-105")["paths"].values():
        assert path["max_deg"] <= 25 and pair.covers(
            transform(edge.xy, sh.LineString(path["polyline"]))
        )
    assert load("overlay")["lengths"]["descent"] > 142
    assert load("extra/upper-boundary")[v["lots"][0]]["sources"]["pad"]["depth_m"] > 5


def test_privacy():
    for p in D.rglob("*.json"):
        safe(read(p))
    for p in [D / "index.html", *D.parent.glob("report-ready/ravalli-163.*")]:
        text = p.read_text()
        assert (
            "lead" not in text.lower()
            and "terrain gates met (steep review); open:" in text
        )
        safe(text)
    disk = load("disk")
    assert disk["removed"] and disk["after"] >= 6 * 2**30
    log = load("requests")
    assert sum(x["reserved"] for x in log.values()) <= disk["metered"] < 2**30
    assert all(
        "?" not in r["url"] and r["free_bytes"] >= 6 * 2**30
        for x in log.values()
        for r in x["requests"]
    )


def test_untrimmed_neighbours():
    upper = load("stop-105")["lots"][0]
    orig = load("original")[upper]
    extra = set(orig) - set(load("outer")[upper])
    assert len(extra) == 3
    assert all(
        orig[k]["kind"] == "Exempt Property" or not orig[k]["connected"] for k in extra
    )
    assert not orig["13127433101010000"]["connected"]
