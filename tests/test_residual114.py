"""Offline Montana and Oregon residual checks."""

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
    import snowrecon_residual114 as lane
    from check_snowrecon_story import safe


def load(name):
    return json.loads((lane.D / (name + ".json")).read_bytes())


def test_scope():
    rows = load("resolution")
    assert {x["rank"] for x in rows} == {5, 16, 17, 31, 32, 33}
    for r in rows:
        assert r["reason"] and len(r["travel"]) == 7
        if r["rank"] in (16, 17):
            assert r["edges"]["M11"]["M33"] == 0 and r["status"] == "disconnected"
        if r["rank"] >= 31:
            assert {x["block"] for x in r["records"].values()} == {"B5", "B6"}
    layouts = load("layouts")
    replayed = {x["rank"] for x in layouts}
    assert replayed == {31, 32, 33}
    assert not replayed.intersection(
        lane.prior.EXCLUDED | lane.prior.old.CHAIN | {4, 15, 51, 74, 75, 83, 86, 122}
    )
    assert ["+".join(r["lots"]) for r in layouts] == [
        "M19.1",
        "M19.2",
        "M20",
        "M21",
        "M20+M21",
    ]
    for x in layouts:
        assert x["grid"]["actual"] == lane.prior.frame(x["rank"])["sha256"]
        assert x["fit"]["n"] >= 6 and x["fit"]["r2"] >= 0.4
        assert len(x["travel"]) == 7 and x["sweep"]["within"] == 0
        assert {r["block"] for r in x["records"].values()} == {"B6"}
        t = x["terrain"]
        assert t["return_m"] == x["routes"]["paths"]["descent"]["vertical_m"]
        assert t["above_floor_m"] == t["start_m"] - x["fit"]["floor_m"]
        assert lane.discretion(t) is lane.prior.trigger(t) is None
    assert layouts[-1]["edges"]["M20"]["M21"] == 1591.241798620788
    assert (
        layouts[-1]["terrain"]["return_m"]
        == max(x["terrain"]["return_m"] for x in layouts[:-1])
        == 122.1058349609375
    )


def test_floor():
    base = {
        "above_floor_m": 0,
        "return_m": 145,
        "vertical_m": 150,
        "relief_m": 150,
        "road_m": 1000,
        "days": 3,
        "peak_reachable": True,
    }
    assert lane.discretion(base) == 5
    for k, v in [
        ("above_floor_m", -44.985198910878125),
        ("above_floor_m", None),
        ("vertical_m", 149),
        ("relief_m", 149),
        ("road_m", 1001),
        ("days", 2.99),
        ("return_m", 144.99),
    ]:
        assert lane.discretion({**base, k: v}) is None
    assert (
        lane.discretion(
            next(x for x in lane.data("queue113/queue") if x["rank"] == 15)["terrain"]
        )
        is None
    )
    b = next(x for x in lane.data("mtfinish/summary")["ranks"] if x["rank"] == 122)[
        "paired"
    ]["retained"]
    assert (b["drop_m"], b["road_m"]) == (162.933349609375, 298.75053301348777)


def test_sources():
    r = load("review")
    assert (
        r["status"] == "unresolved"
        and r["features"]["runs"]["inside_m"] == 307.5134723240649
    )
    assert (
        r["features"]["polygon"]["gap_m"] > 5
        and r["features"]["lifts"]["inside_m"] == 0
    )
    o = load("oregon")
    assert [x["rank"] for x in o] == list(range(11, 23))
    assert all(
        x["utc"]
        and x["status"] == "pending lidar"
        and not x["controls_pass"]
        and len(x["travel"]) == 7
        for x in o
    )
    assert all(
        x["previous_missing"] == x["required"] > 0 for x in o if x["http"] == 200
    )
    a = load("audit")
    assert a["minimum_free"] >= 6 * 2**30 and a["bytes"] < 2**30 and a["tnm"] == 13
    for p in lane.D.iterdir():
        raw = p.read_text()
        if p.suffix == ".json":
            safe(json.loads(raw))
        assert not any(i in raw for r in lane.prior.SOURCES.values() for i in r["lots"])
        assert "lead" not in raw.lower()
