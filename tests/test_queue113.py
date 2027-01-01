"""Offline Montana remainder checks."""

import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
with (
    patch.dict(os.environ, SNOW_NEIGHBOUR_WORK=os.devnull),
    patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]),
):
    import snowrecon_queue113 as lane
    from check_snowrecon_story import safe


def load(name):
    return json.loads((lane.D / (name + ".json")).read_bytes())


def test_inventory():
    old = [x for x in lane.data("queue112/montana") if x["status"] == "queued"]
    rows = load("queue")
    assert len(rows) == len(old) == 42 and rows[0]["rank"] == 5
    for before, row in zip(old, rows):
        assert all(row[k] == before[k] for k in ("rank", "priority", "lots", "prior"))
        assert row["reason"]
    excluded = {47, 48, 50, 53, 60, 61, 64, 67}
    assert (
        {r["rank"] for r in rows if r["status"] == "excluded"}
        == excluded
        == lane.EXCLUDED
    )
    replayed = set(map(int, load("routes")))
    assert replayed == {r["rank"] for r in rows if r["status"] == "done"}
    assert len(replayed) == 28 and not replayed.intersection(
        excluded | lane.old.CHAIN | {51, 56, 70} | set(range(91, 166))
    )
    assert all(not (set(lane.SOURCES[i]["lots"]) & lane.CORRIDOR) for i in replayed)
    assert {r["rank"] for r in rows if r["status"] == "queued"} == {
        5,
        16,
        17,
        31,
        32,
        33,
    }


def test_contacts():
    for row in load("queue"):
        if row["status"] == "excluded":
            continue
        assert len(row["travel"]) == 7
        groups = {v["block"] for v in row["records"].values()}
        if row["rank"] in (31, 32, 33):
            assert len(groups) == 2
        elif row["rank"] in (16, 17):
            assert (
                row["edges"]["M11"]["M33"] == 0
                and row["overlap_m2"] == 0.06683871843419245
            )
        elif row["rank"] == 5:
            assert row["uncovered_m2"] > 0
        else:
            assert len(groups) == 1 and None not in groups
            edges = {
                i: {k for k, m in v.items() if m > 0} for i, v in row["edges"].items()
            }
            assert lane.idaho.connected(row["lots"], edges)
            assert not row["operating"]["inside_or_5m"]
            assert not any(x["resort_match"] for x in row["records"].values())


def test_stop_gates():
    routes = load("routes")
    blocks = load("blocks")
    assert len(blocks) == len(routes) and not any(x["trigger"] for x in blocks)
    assert sum(r["sweep"]["endpoints"] for r in routes.values()) == 2494254
    for x in load("queue"):
        if x["status"] != "done":
            continue
        r = routes[str(x["rank"])]
        s = r["sweep"]
        t = x["terrain"]
        assert s["fit"] == x["fit"] and s["lots"] == x["lots"]
        assert all(r["routes"]["clear"].values())
        assert r["routes"]["exposure"]["area_m2"] >= 0
        assert t["return_m"] == r["routes"]["paths"]["descent"]["vertical_m"]
        assert lane.trigger(t) is None
        if x["fit"]["floor_m"] is None:
            assert t["days"] is t["vertical_m"] is s["above_within"] is None
            assert x["disposition"] == "diagnostic only"
        if x["rank"] == 15:
            assert s["within"] == 317 and s["above_within"] == 0
            assert (
                t["return_m"] == 218.2061767578125
                and t["above_floor_m"] == -185.91955021579315
            )
            assert x["disposition"] == "below floor"
        else:
            assert s["within"] == 0
    assert "lead" not in (lane.D / "index.html").read_text().lower()


def test_gate_boundaries():
    base = {
        "above_floor_m": 0,
        "return_m": 150,
        "road_m": 1000,
        "vertical_m": 150,
        "relief_m": 150,
        "days": 3,
        "peak_reachable": True,
    }
    for k in ("return_m", "vertical_m", "relief_m"):
        for gap in (5, 5.01, 10, 10.01):
            assert bool(lane.trigger(dict(base, **{k: 150 - gap}))) == (5 < gap <= 10)
    assert lane.trigger(dict(base, road_m=1250)) == "road_m"
    assert not lane.trigger(dict(base, road_m=1250.01))
    assert not lane.trigger(dict(base, days=2.99, return_m=143))
    assert not lane.trigger(dict(base, above_floor_m=-1, return_m=143))


def test_grids_and_privacy():
    audit = load("audit")
    assert audit["minimum_free"] >= 6 * 2**30 and audit["bytes"] < 2**30
    assert len(audit["grids"]) == 14
    assert all(g["actual"] == g["expected"] and g["valid"] > 0 for g in audit["grids"])
    for row in load("queue"):
        if row["status"] != "done":
            continue
        i = row["rank"]
        expected = (
            lane.data("fs-edge/mt/report")["sources"]["FSE-12-MT-608EC5FC3880B611"]
            if 6 <= i <= 9
            else lane.frame(i)
        )
        assert row["grid"]["actual"] == expected["sha256"]
    for p in lane.D.glob("*.json"):
        raw = p.read_text()
        safe(json.loads(raw))
        assert not any(i in raw for r in lane.SOURCES.values() for i in r["lots"])
