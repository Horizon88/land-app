"""Offline checks against the merged native inventories and actual route evidence."""

import os
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

with (
    patch.dict(
        os.environ, SNOW_NEIGHBOUR_WORK=str(Path(".west/usac-scratch").resolve())
    ),
    patch.object(sys, "path", [str(Path("scripts").resolve()), *sys.path]),
):
    import snowrecon_sweep122 as s
    from check_snowrecon_story import safe


def ledger(k):
    return s.read(s.D / (k + ".json"))


def test_cross_state():
    a = ledger("population")
    assert len(a) == 3377 and all(x["reason"] for x in a)
    assert Counter(x["state"] for x in a) == {
        "MT": 1327,
        "ID": 192,
        "WA": 130,
        "UT": 1399,
        "WY": 129,
        "OR": 187,
        "NV": 13,
    }
    assert len(ledger("followups")) == 180
    assert not any(x["state"] == "AK" for x in a)
    assert sum(len(r["extensions"]) for r in ledger("parents").values()) == 40
    assert len([x for x in ledger("photos").values() if x["status"] == "unknown"]) == 36
    assert all(r["gnis"] != "783272" for r in ledger("photos").values())


def test_eight_native():
    rows = ledger("layouts")
    assert len(rows) == len({tuple(sorted(x["sweep"]["lots"])) for x in rows}) == 8
    assert sum(r["sweep"]["endpoints"] for r in rows) == 1376594
    known = {
        frozenset(r["sweep"]["lots"])
        for r in s.read(s.US / "queue112/stops.json").values()
    }
    assert Counter(x["role"] for x in rows) == {"track": 2, "centroid_only": 6}
    for r in rows:
        sw = r["sweep"]
        assert frozenset(sw["lots"]) not in known
        assert not r["lead"] and not r["discretion"]
        assert len(sw["lots"]) <= 5 and r["edge_m"] > 0
        assert all(f["block"] == "Q6" for f in r["flags"])
        p = ledger("parents")[r["parent"]]
        assert (
            p["start_m"] >= p["floor_m"]
            and p["road_m"] <= 1000
            and p["gate"] == "return"
        )
        assert any(
            x["added"] == r["added"] and x["status"] == r["id"] for x in p["extensions"]
        )
        assert r["role"] == s.role(r["track_m"], r["before"], r["terrain"])
        if r["role"] == "centroid_only":
            assert r["route_floor_m"] == p["floor_m"]
        assert sw["fit"]["n"] >= 6 and sw["fit"]["r2"] >= 0.4
        assert all(r["routes"]["clear"].values()) and len(r["travel"]) == 7
    assert [r["start_margin_m"] for r in rows if r["start_margin_m"] < 0] == [
        -44.985198910878125
    ]
    assert [r["id"] for r in rows if r["status"] == "cleared"] == ["SW122-04"]
    v = rows[0]
    assert v["routes"]["overlay"]["route_m"]["descent"] == 142.48215089948712
    assert (
        v["diligence"]["smaller"]["return_m"]
        == v["terrain"]["return_m"]
        == 163.6060791015625
    )
    assert not any(any(x.values()) for x in v["diligence"]["direct"])
    assert s.gate_result(v["terrain"], 99, 100) != "cleared"
    assert s.gate_result(v["terrain"], 99, None) != "cleared"
    assert s.gate_result(dict(v["terrain"], days=2.999), 100, 100) == "capacity"


def test_guard():
    g = ledger("controls")
    assert len(g["triples"]) == 2
    for v in g["triples"].values():
        assert v["pair_fit"]["n"] == 5 and v["route"]["floor_m"] is None
        assert (
            v["track_m"] == 0
            and v["role"] == "centroid_only"
            and v["diagnostic_days_without"] >= 3
        )
    x = g["sweetgrass"]
    assert x["lots"] == ["40111708101010000", "40111705101010000", "40111707101010000"]
    assert (
        x["west_role_for_floor"] == "centroid_only" and x["days"] > x["before_days"] > 3
    )
    assert x["floor_m"] == x["pair_floor_m"] == 2236.420707153126
    assert x["vertical_m"] == 804.4054647218741 and x["return_m"] == 482.558837890625
    a = {"road_m": 1100, "days": 2}
    assert s.role({}, a, dict(a, days=3)) == "capacity"
    assert s.role({}, a, dict(a, road_m=1000)) == "road"
    assert s.role({}, dict(a, days=3), dict(a, days=4)) == "centroid_only"


def test_meter_and_privacy():
    n = ledger("native")[0]
    assert (
        n["info"]["sha256"]
        == s.read(s.US / "mtqueue111/extra/native.json")[0]["info"]["sha256"]
    )
    assert not n["info"]["missing"] and sum(t["valid"] for t in n["tests"]) == 19926486
    assert all(t["resolution_m"] == 1 and not t["different"] for t in n["tests"])
    disk = ledger("disk")
    assert all(r["deleted"] for r in disk["tiles"])
    assert sum(x["bytes"] for x in ledger("log")) == disk["bytes"] < 2**30
    hosts = {}
    for r in ledger("log"):
        assert r["free"] >= 6 * 2**30
        h = hosts.setdefault(r["host"], [])
        assert sum(z["code"] == 429 for z in h) < 2
        if h:
            assert r["epoch"] >= h[-1]["next"]
        h.append(r)
    for p in s.D.glob("*.json"):
        safe(s.read(p))
