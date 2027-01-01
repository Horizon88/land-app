"""Offline checks for the Gallatin return dossier."""

import json
import sys
from pathlib import Path
from unittest.mock import patch
from math import isclose

D = Path(__file__).resolve().parents[1] / "docs/snowrecon_us/mt96"
with patch.object(sys, "path", [str(D.parents[2] / "scripts"), *sys.path]):
    from check_snowrecon_story import safe
    import snowrecon_search_gate2 as gate


def load(name):
    return json.loads((D / (name + ".json")).read_bytes())


def test_neighbour_closure():
    links = load("upper-neighbours")
    assert len(links) == 6 and sum(map(len, links.values())) == 44
    graph = {
        k: {i for i, v in row.items() if v["reason"] == "same group"}
        for k, row in links.items()
    }
    assert sum(map(len, graph.values())) == 12
    records = load("control")
    assert records["complete_references"] == 1388
    for row in records["lots"].values():
        assert row["same_full_tuple"] and row["complete"]
        assert not any(
            row[k]
            for k in (
                "entity_match",
                "mail_match",
                "tuple_match",
                "subdivision_present",
            )
        )
        assert not any(
            row["prior"][k]
            for k in ("inside", "built", "high_value", "subdivision_trigger")
        )
    assert load("upper-control") == dict(
        same_full_tuple=True,
        inside=False,
        built=False,
        high_value=False,
        subdivision_present=False,
    )
    boundaries = {**load("boundary"), **load("upper-boundary")}
    assert set(boundaries) == set(graph) == set(load("upper-polygons"))
    for row in boundaries.values():
        assert set(row["sources"]) == {"sma", "pad", "tribal", "state"}
        for s in row["sources"].values():
            assert max(s["depth_m"], s["width_m"]) <= 5
    choices = {**load("options"), **load("upper-options")}
    assert set(choices) == {
        "+".join(x)
        for x in gate.same_owner(graph, dict.fromkeys(graph, 1), list(graph))
    }
    assert len(choices) == 35
    assert sum(len(x["lots"]) <= 3 for x in choices.values()) == 21
    assert all(
        len(x["travel_km"]) == 7 and x["reason"] != "queued" for x in choices.values()
    )
    measurements = [x["measurement"] for x in choices.values() if "measurement" in x]
    assert len(measurements) == 8
    assert all(
        not m["missing"] and m["return_m"] == 241.3802490234375 for m in measurements
    )
    assert (
        max(m["days"] for m in measurements)
        == load("dossier")["gates"]["capacity"]["value"]
    )
    assert all(
        x["reason"] == "steep terrain review"
        for x in choices.values()
        if "measurement" in x
    )


def test_native():
    d = load("dossier")
    source = load("../corners104/layouts")[d["key"]]
    assert (
        d["native"]["sha256"] == source["native"]["sha256"]
        and not d["native"]["missing"]
    )
    assert all(x["resolution_m"] == 1 and not x["different"] for x in d["identity"])
    assert d["fit"] == source["fit"] and d["fit"]["n"] == 7
    assert d["gates"] == source["measurement"]["gates"]
    assert [k for k, x in d["gates"].items() if not x["pass"]] == ["steep"]
    assert d["verdict"] == "steep terrain review" and not (d["claim"] or d["promote"])
    assert d["travel"] == source["travel_km"] and len(d["travel"]) == 7
    assert d["exposure"]["area_m2"] == 1938
    assert d["exposure"] == source["exposure"]
    v = load("verification")
    routes = load("routes")
    assert set(routes) == set(v["checks"]) == set(load("map")["routes"])
    for k, x in routes.items():
        z = v["checks"][k]
        assert z["clear"] and z["sustained_cells"] == 0
        assert isclose(sum(z["by_lot"].values()), x["length_m"])
        assert max(map(abs, x["grade_deg"])) <= 25
    cat, down, ret = [
        routes[k]["polyline"] for k in ("cat", "connector", "return_line")
    ]
    assert (
        cat[-1] == down[0]
        and down[-1] == ret[0]
        and ret[-1] == cat[0] == routes["internal"]["polyline"][0]
    )
    assert routes["connector"]["uphill_m"] == 0
    assert isclose(
        routes["cat"]["vertical_m"],
        routes["connector"]["vertical_m"] + routes["return_line"]["vertical_m"],
    )
    assert routes["return_line"]["vertical_m"] == d["gates"]["intermediate"]["value"]


def test_open_items():
    d = load("dossier")
    assert all(
        d["checks"][k] == "unresolved"
        for k in ("indirect_control", "winter_access", "availability", "deed_limits")
    )
    assert load("map")["overlap_m"] == dict(
        internal=13.272535616043818, cat=0, connector=0, return_line=0
    )
    assert load("verification")["gap_to_road_m"] == 1.5194631414295372
    assert [v["winter"] for v in load("roads")["segments"]] == [
        "unresolved",
        "published service",
    ]
    for source in ["MT", "PAD", "NCED"]:
        assert [k for k, v in load("title")[source]["by_lot"].items() if v] == [
            d["ids"][1]
        ]
    stations = load("storms")["stations"]
    assert len(stations) == 7 and stations[0]["snwd"]["interval"] == 14.17
    assert {s["triplet"] for s in stations} == {s["id"] for s in d["fit"]["stations"]}
    assert 4 < d["gates"]["capacity"]["value"] < 5


def test_publication():
    for p in D.glob("*.json"):
        safe(json.loads(p.read_bytes()))
    safe((D / "index.html").read_text())
    assert load("disk")["removed"]
    for log in load("requests").values():
        assert log["reserved"] <= 2**30
        assert all(
            "?" not in r["url"] and r["free_bytes"] >= 6 * 2**30
            for r in log["requests"]
        )
