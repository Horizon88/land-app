"""Offline queue boundaries, gate controls and uncut easement evidence."""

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
    import snowrecon_queue112 as lane
    from check_snowrecon_story import safe


def load(name):
    return json.loads((lane.D / (name + ".json")).read_bytes())


def test_assignment():
    frozen = lane.data("mtqueue111/queue")
    tied = {83, 84, 85, 87, 88, 89, 90}
    pending = [r for r in frozen if r["status"].startswith("queued")]
    assert (
        len(pending) == 65
        and {x["rank"] for x in pending if 22 <= x["priority"] <= 28} == tied
    )
    expected = [r for r in pending if r["rank"] not in tied]
    actual = load("montana")
    assert len(expected) == len(actual) == 58
    assert not ({r["rank"] for r in actual} & (tied | set(range(91, 166))))
    for n, (r, x) in enumerate(zip(expected, actual)):
        assert (x["rank"], x["priority"]) == (r["rank"], r["priority"])
        assert len(x["lots"]) == len(r["lots"])
        assert x["prior"][0]["return_m"] == r["prior"][0]["return_m"]
        if n < 16:
            assert x["status"] == "done" and str(x["rank"]) in load("stops")
        else:
            assert x["status"] == "queued" and x["reason"]
    assert len(load("valley")) + len(load("stops")) == 30


def test_valley():
    old = lane.data("idwa111/queue")
    rows = load("valley")
    assert list(rows) == [k for k, x in old.items() if x["status"] == "pending"]
    for k, x in rows.items():
        assert x["sweep"]["lots"] == old[k]["lots"]
        assert x["sweep"]["fit"]["floor_m"] == x["measurement"]["fit"]["floor_m"]
        assert (
            x["grid_sha256"]
            == lane.data("idwa111/audit")["grids"]["Valley"]["info"]["sha256"]
        )
        assert x["before"] == x["after"]["return_m"] == 132.2279052734375
        assert not x["trigger"] and x["verdict"] == "fail"
        assert not x["measurement"]["missing"] and x["measurement"]["required"] > 0


def test_no_easement_clipping():
    shape = lane.sh.box(0, 0, 10, 10)
    paths = {
        "descent": {"polyline": [(0, 1), (10, 1)]},
        "cat": {"polyline": [(1, 5), (2, 5)]},
    }
    area = lane.sh.box(3, 0, 7, 5)
    x = lane.intersections(shape, paths, area, lambda x, y: (x, y))
    assert x["route_m"] == {"descent": 4, "cat": 0} and x["area_m2"] == 20
    assert lane.sh.LineString(paths["descent"]["polyline"]).length == 10
    assert shape.area == 100


def test_block_search():
    rows = load("stops")
    blocks = load("blocks")
    assert set(blocks) == {k for k, v in rows.items() if v["terrain"]["trigger"]}
    for rank, choices in blocks.items():
        for choice in choices:
            if choice["reference"]:
                assert choice["best_retained_m"] >= rows[rank]["terrain"]["return_m"]
                assert choice["best_retained_m"] >= choice["measured"]["return_m"]
    for k, x in rows.items():
        records = x["records"]
        assert len({r["block"] for r in records.values()}) == 1
        assert all(r["block"] and not r["subdivision"] for r in records.values())
        edges = {
            i: {j for j, m in v.items() if m > 0} for i, v in x["contacts"].items()
        }
        assert lane.idaho.connected(x["sweep"]["lots"], edges)
        assert (
            x["grid_sha256"]
            == lane.data("mtqueue111/" + x["grid"] + "/native")[0]["info"]["sha256"]
        )
        assert x["terrain"]["return_m"] == x["routes"]["paths"]["descent"]["vertical_m"]
        if k.startswith("plus"):
            parent = rows[k[4:]]
            assert set(parent["records"]) < set(records) and len(records) <= 5
            assert x["terrain"]["return_m"] >= parent["terrain"]["return_m"]
            assert all(
                v["direct"]
                and not v["direct"]["operating_match"]
                and not v["direct"]["inside"]
                for v in records.values()
            )
            assert x["routes"]["overlay"]["route_m"]["descent"] > 0
            assert x["routes"]["overlay"]["area_m2"] > 0
            assert all(x["routes"]["clear"].values())
            assert x["sweep"]["within"] == x["sweep"]["above_within"] == 45
            assert x["approach"]["outside_m"] == x["approach"]["easement_m"] == 0
            assert x["approach"]["rights"] == x["approach"]["winter"] == "unresolved"
            assert x["routes"]["overlay"]["route_m"] == {
                "cat": 138.76176804651283,
                "descent": 142.48215089948712,
            }
            assert x["routes"]["exposure"]["area_m2"] == 14537


def test_guards():
    audit = load("audit")
    assert sum(x["bytes"] for x in audit["meters"].values()) < 2**30
    assert min(x["minimum"] for x in audit["meters"].values()) >= 6 * 2**30
    for g in audit["grids"].values():
        assert not g["info"]["missing"] and sum(x["valid"] for x in g["identity"])
        assert all(
            x["resolution_m"] == 1 and x["different"] == 0 for x in g["identity"]
        )
    for x in [*load("stops").values(), *load("valley").values()]:
        assert not any(x["operating"].values()) and len(x["sweep"]["travel"]) == 7
        assert x["sweep"]["fit"]["status"] == "qualified"
    parcels = {i for x in lane.data("mtqueue111/queue") for i in x["lots"]}
    for p in lane.D.glob("*.json"):
        text = p.read_text()
        safe(json.loads(text))
        assert not any(parcel in text for parcel in parcels)
    assert "lead" not in (lane.D / "index.html").read_text().lower()
