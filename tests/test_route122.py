import json, sys
from unittest.mock import patch

with patch.object(sys, "path", ["scripts", *sys.path]):
    import snowrecon_route122 as m
    from check_snowrecon_story import safe


def load(key):
    return m.read(m.D / (key + ".json"))


def test_guard():
    assert m.role(0, 1000, 900, 3, 4) == "centroid_only"
    assert m.role(0, 1001, 1000, 3, 4) == "road_lot"
    assert m.role(0, 1000, 900, 2.99, 3) == "capacity_lot"
    assert m.role(0, 1000, 900, 2.99, None) == "centroid_only"
    assert m.role(1, 1000, 900, 3, 4) == "track"
    sg = load("benchmark")
    assert sg["lots"] == ["40111708101010000", "40111705101010000", "40111707101010000"]
    assert sg["capacity_alone"] == "centroid_only" and sg["role"] == "track"
    assert sg["alternate_cat_on_west_m"] > 827 and sg["alternate_max_deg"] < 25
    assert sg["main_return_on_west_m"] == sg["main_cat_on_west_m"] == 0
    assert [sg[k] for k in ["floor_m", "return_m", "vertical_m"]] == [
        2236.420707153126,
        482.558837890625,
        804.4054647218741,
    ]


def test_connected():
    edges = load("edges")
    sets = {frozenset([m.ROOT])}
    for _ in range(2):
        sets |= {s | {j} for s in sets for i in s for j, v in edges[i].items() if v > 0}
    rows = load("layouts")
    assert len(rows) == len(sets) == 14
    assert rows.keys() == load("travel").keys() == {"+".join(sorted(s)) for s in sets}
    assert set(m.shortlist(rows)) == load("native").keys()
    lot = "18049620101010000"
    days = []
    for k, r in rows.items():
        assert (
            not r["lead"] and not r["discretion"] and r["status"] == "floor_near_miss"
        )
        for fit in [r["fit"], r["route_fit"]]:
            assert fit["n"] == 5 and fit["floor_m"] is None
        if lot in r["lots"]:
            role = r["roles"][lot]
            assert role["role"] == "centroid_only"
            assert r["fit"] == rows[role["without"]]["sensitivity"]["fit"]
            assert r["sensitivity"]["fit"]["n"] == 6
            assert r["sixth"]["km"] > 60 > r["sensitivity"]["sixth"]["km"]
            days.append(role["before_days"])
        if r["source"] == "10 m estimate only":
            assert r["reason"] and r["proxy_m"] > 0 and "diagnostic" not in r
    assert sorted(days) == [3.1433090007524584, 3.417159437465631]


def test_replays():
    fresh = load("native")
    assert len(fresh) == 6 and load("source")["identity"] == [
        dict(valid=15875874, different=0, resolution_m=1)
    ]
    for r in fresh.values():
        assert r["missing"] == 0 and r["diagnostic_only"]
        assert r["exposure"]["area_m2"] == 10694 and r["return_m"] == 150.232666015625
        assert r["base_road_m"] < 1000 and r["days"] >= 3
        for part in r["track_m"].values():
            assert sum(part.values()) == part[m.ROOT] > 423


def test_no_controls():
    c, r = load("controls"), load("retry")
    assert c["status"] == "closed_by_data: no independent controls"
    assert not c["tnm"]["urls"] and c["independent_controls"] == c["ngs_marks"] == 0
    assert len(c["surfaces"]) == 15 and not any(
        v["intersects"] for v in c["surfaces"].values()
    )
    assert (
        r["attempts"] == 1
        and r["supported"] == sum(r["support"]) == 3
        and r["valid"] == 2450
    )
    assert not r["gate"] and not r["solver_run"] and not c["solver_run"]


def test_audit():
    for path in m.D.glob("*.json"):
        safe(m.read(path))
    rows = list(map(json.loads, (m.D / "disk.jsonl").read_text().splitlines()))
    for r in rows:
        safe(r)
    assert sum(r.get("bytes", 0) for r in rows) < 2**30
    assert min(r["free"] for r in rows if "free" in r) >= 6 * 2**30
    assert [r["stage"] for r in rows if "stage" in r and r["removed_bytes"]] == [
        "MT complete",
        "end",
    ]
    assert [r["status"] for r in rows if r.get("kind") == "Kenai 002603"] == [200]
