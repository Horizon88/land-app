import os
import sys
from pathlib import Path
from unittest.mock import patch

with (
    patch.dict(os.environ, SNOW_NEIGHBOUR_WORK=os.devnull),
    patch.object(
        sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
    ),
):
    import snowrecon_idwa111 as lane
    from check_snowrecon_story import safe


def load(name):
    return lane.read(lane.D / (name + ".json"))


def test_match_and_connection():
    edge = {"same_record": True, "shared_m": 1.0}
    assert lane.admissible("a", "a", edge)
    assert not lane.admissible("a", "b", edge)
    assert not lane.admissible(None, None, edge)
    assert not lane.admissible("a", "a", dict(edge, shared_m=0))
    for unknown in (None, False):
        assert not lane.admissible("a", "a", dict(edge, same_record=unknown))
    edges = {"a": {"b"}, "b": {"a", "c"}, "c": {"b"}}
    assert lane.connected(["a", "b", "c"], edges)
    assert not lane.connected(["a", "c"], edges)


def test_trigger():
    def missed(k, margin):
        return {
            "pass": False,
            "value": 1000 + margin if k == "road" else 150 - margin,
            "threshold": 1000 if k == "road" else 150,
        }

    for gate in ["intermediate", "floor", "vertical", "road", "capacity"]:
        for margin in (4.99, 5, 5.01, 10, 10.01, 250, 250.01):
            expected = (
                margin <= 250
                if gate == "road"
                else gate != "capacity" and 5 < margin <= 10
            )
            assert lane.trigger({"gates": {gate: missed(gate, margin)}}) == expected
    q = {
        "gates": {"floor": missed("floor", 6), "steep": {"pass": False}},
        "routes": {"cat": {"clear": True}, "return": {"clear": True}},
    }
    assert lane.trigger(q)
    q["routes"]["cat"]["clear"] = False
    assert not lane.trigger(q)
    assert not lane.trigger(
        {
            "gates": {
                "intermediate": missed("intermediate", 7),
                "capacity": missed("capacity", 1),
            }
        }
    )


def test_blocks():
    blocks = load("blocks")
    idaho = blocks["Idaho"]
    contacts = idaho["ledger"]["contacts"]["I01"]
    assert len(contacts) == 2
    assert all(
        x["same_record"] and x["reason"] == "point contact" and not x["eligible"]
        for x in contacts
    )
    assert list(idaho["cases"]) == ["I01"]
    assert idaho["cases"]["I01"]["after"]["return_m"] == 143.8876953125
    k = blocks["Kootenai"]
    assert sum(map(len, k["ledger"]["contacts"].values())) == 19
    assert len(k["cases"]) == 8
    assert all(x["after"]["return_m"] == 143.494384765625 for x in k["cases"].values())
    assert sum(x["after"]["days"] >= 3 for x in k["cases"].values()) == 3
    for block in blocks.values():
        ledger = block["ledger"]
        for key, x in block["cases"].items():
            assert x["before"] == block["cases"][ledger["anchor"]]["after"]
            assert x["after"]["return_m"] >= x["before"]["return_m"]
            assert len(key.split("+")) <= 5
            for lot in x["added"]:
                assert any(
                    edge["lot"] == lot
                    and edge["eligible"]
                    and edge["block"] == ledger["block"]
                    for edge in ledger["contacts"][ledger["anchor"]]
                )


def test_queue():
    rows = load("queue")
    stops = load("stops")
    assert len(rows) == len(lane.queue()) == 42
    assert list(stops) == list(rows)[:30]
    for n, ((key, x), (source, old)) in enumerate(zip(rows.items(), lane.queue()), 1):
        assert key == f"q{n:02}" and int(source.split("/")[0]) == x["source_pr"]
        assert all(
            x[k] == old[k]
            for k in [
                "county",
                "travel",
                "return_m",
                "vertical_m",
                "relief_m",
                "road_m",
            ]
        )
        assert len(x["travel"]) == 7 and set(x["records"]) == set(x["lots"])
        if n <= 30:
            assert x["status"] == "done" and not x["trigger"]
            assert x["after"] == lane.figures(stops[key])
        else:
            assert x["status"] == "pending" and x["county"] == "Valley" and x["reason"]


def test_native_and_controls():
    a = load("audit")
    assert a["controls"] == lane.data("idwa110/controls")
    assert a["catalog"]["products"] == lane.data("c68/grids")["c68-a"]["products"]
    assert (
        a["grids"]["Valley"]["info"]["sha256"]
        == lane.data("c68/grids")["c68-a"]["info"]["sha256"]
    )
    for g in a["grids"].values():
        assert g["info"]["missing"] == 0 and sum(i["valid"] for i in g["identity"]) > 0
        assert all(
            i["different"] == 0 and i["resolution_m"] == 1 for i in g["identity"]
        )
    assert sum(x["bytes"] for x in a["meters"].values()) < 2**30
    assert min(min(x["disk"]) for x in a["meters"].values()) >= 6 * 2**30
    cases = list(load("stops").values())
    for block in load("blocks").values():
        cases.extend(block["cases"].values())
    for x in cases:
        m, s = x["measurement"], x["sweep"]
        assert m["required"] > 0 and not m["missing"]
        assert (
            m["fit"]["floor_m"] == s["fit"]["floor_m"]
            and s["fit"]["status"] == "qualified"
        )
        assert s["longest"]["drop_m"] == m["return_m"] < 145
        assert s["within"] == s["qualifying"] == 0
        assert x["verdict"] == "fail" and not any(x["operating"].values())
        assert len(s["travel"]) == 7
    for p in lane.D.glob("*.json"):
        safe(lane.read(p))
