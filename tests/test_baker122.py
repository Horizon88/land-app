"""Offline Baker capacity, archive, extension and privacy checks."""

import sys

sys.path.insert(0, "scripts")
from snowrecon_baker122 import D, ROOT, OLD, BASE, read, role, us
from check_snowrecon_privacy import check_dossiers
from check_snowrecon_story import safe


def load(n):
    return read(D / (n + ".json"))


def test_precheck():
    before = load("precheck")
    assert before["prior"]["leads"] == 0
    for key, r in before["sites"].items():
        assert r["endpoint"]["start_m"] >= r["fit"]["floor_m"]
        assert r["endpoint"]["road_m"] <= 1000
        assert r["terrain"] == read(OLD / (key + ".json"))["terrain"]
        lots = key.split("-")
        edges = load("contacts")
        neighbors = {
            j
            for k in lots
            for j, v in edges[k]["neighbors"].items()
            if v["same"] and v["edge_m"] > 0 and j not in lots
        }
        assert neighbors == set(load("neighbors")[key])
    assert [len(load("neighbors")[k]) for k in BASE] == [8, 0]
    assert all(
        not r[f]
        for r in load("comparison").values()
        for f in (
            "entity_trigger",
            "mail_trigger",
            "zone_trigger",
            "built",
            "high_value",
        )
    )


def test_guard():
    assert role(0, 0, 0, 3, 4) == "centroid_only"
    assert role(0, 1001, 1000, 3, 3) == "road"
    assert role(1, 0, 0, 3, 3) == "route"
    assert role(0, 0, 0, 2, 2.1) == "capacity"
    controls = load("guard")
    assert len(controls["triples"]) == 2
    for r in controls["triples"].values():
        assert (
            r["lot"] == "18049620101010000"
            and r["remaining_fit"]["n"] == 5
            and r["remaining_fit"]["floor_m"] is None
        )
        assert (
            role(
                r["return_on_lot_m"],
                r["without_road_m"],
                r["road_m"],
                r["without_days"],
                r["days"],
            )
            == r["classification"]
            == "centroid_only"
        )
    g = controls["sweet_grass"]
    assert set(g["lots"]) == {
        "40111708101010000",
        "40111705101010000",
        "40111707101010000",
    }
    assert g["without_days"] == 4.742419609834572 and g["days"] == 7.797399069314837
    assert g["pair"]["floor_m"] == g["trio"]["floor_m"] == 2236.420707153126
    assert g["return_m"] == 482.558837890625 and g["vertical_m"] == 804.4054647218741
    assert (
        role(
            sum(g["west_track_m"].values()),
            g["without_road_m"],
            g["road_m"],
            g["without_days"],
            g["days"],
        )
        == g["classification"]
        == "centroid_only"
    )


def test_outcomes():
    desk = load("desk")
    a = load("attribution")
    assert len(desk) == 41 and len(a) == 8
    assert {x["id"] for x in desk[:8]} == set(a)
    assert all(
        len(x["lots"]) <= 5
        and x["fit"]["n"] == 8
        and x["fit"]["floor_m"] == 1745.8342904246324
        for x in desk
    )
    for k, v in a.items():
        r = load(k)
        assert r["cells"] == r["valid"] > 0 and r["stops"]["above_within"] == 868
        (comp,) = r["components"]
        assert (
            comp["endpoints"] == 868
            and comp["days"] == v["days"] == r["terrain"]["days"] < 3
        )
        assert (
            v["gain"] > 0
            and r["shortfall_days"] == 3 - v["days"]
            and r["outcome"] == "capacity_short"
        )
        assert (
            sum(v["reachable_ski_cells"].values()) * 9 / us.ACRE
            == comp["ski_ac_above_floor"]
        )
        assert v["reachable_ski_cells"]["B04405"] == 0
        assert all(
            x["role"] == "capacity" and x["held_vertical_days"] < v["days"]
            for x in v["roles"].values()
        )
        assert r["route"]["exposure"]["area_m2"] == 1820 and all(
            r["route"]["clear"].values()
        )
        assert (
            load("route-fits")[k]["without_B04405"]["floor_m"]
            == r["fit"]["floor_m"]
            == load("route-fits")[k]["route_fit"]["floor_m"]
        )
    assert max(x["days"] for x in a.values()) == 2.941632539819497
    assert all(
        k not in a and x["status"] == "unmeasured substitution"
        for k, x in load("alternatives").items()
    )


def test_release():
    check_dossiers()
    for p in D.glob("*.json"):
        safe(read(p))
    log = load("disk")
    assert sum(x["bytes"] for x in log["requests"]) == log["total_bytes"] <= 2**30
    assert (
        min(x["free"] for x in log["requests"]) >= 6 * 2**30
        and log["after_cleanup"]["free"] >= 5 * 2**30
    )
    assert len(log["tiles"]) == 3
    last = ""
    for tile in log["tiles"]:
        times = [tile[k]["utc"] for k in ("before", "fetched", "used", "deleted")]
        assert last < times[0] and times == sorted(times) and tile["cells"] > 0
        last = times[-1]
    deck = read(ROOT / "docs/dossiers/us-baker122.json")
    targets = read(ROOT / "docs/dossiers/targets.json")["parcels"]
    assert len(deck) == len(load("locations")) == len(load("travel")) == 45
    assert all(len(x) == 7 for x in load("travel").values())
    for r in deck:
        key = "D-us-baker122-" + r["id"]
        assert targets[key] == ["dossier-us-baker122", key]
