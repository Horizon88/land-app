import json
from run122 import m, read, old
from guard122 import role
from report122 import build, page, targets, sites, OUT
from check_snowrecon_story import safe


def test_control():
    assert m.load("calibration") == read("data/ut121/calibration.json")
    assert m.load("calibration")["hashes"] == 70
    assert role(0, 1000, 100, 3, 7) == "centroid_only"
    assert role(0, 1001, 1000, 3, 7) == "road"
    assert role(0, 100, 100, 2.9, 3) == "capacity"
    assert role(0, 100, 100, 2.8, 2.9) == "centroid_only"
    controls = m.load("controls")["rows"]
    assert len(controls) == 3
    for k, r in controls.items():
        if k.startswith("180496"):
            assert (
                r["without_days"] > 3
                and r["track_m"] == 0
                and r["role"] == "centroid_only"
            )
            assert r["n"] == 5 and r["floor_m"] is None
        else:
            assert k == "40111705101010000+40111707101010000+40111708101010000"
            assert r["west_descent_m"] > 137 and r["role"] == "route"
            assert (
                r["without_days"] == 4.742419609834572
                and r["with_days"] == 7.797399069314837
            )
            assert (
                r["return_m"] == 482.558837890625
                and r["vertical_m"] == 804.4054647218741
            )


def test_rings():
    assert m.load("prior")["qualified"] == 0
    for k, n, drop in [("B04", 20, 135.5263671875), ("B05", 8, 101.973388671875)]:
        r = m.load("rings")[k]
        assert r["before_m"] == r["after_m"] == drop and r["short_m"] == 150 - drop
        assert r["status"] == "no_untried_neighbour" and not r["new_checks"]
        assert len(r["contacts"][r["ids"][1]]) == n
        for i, contacts in r["contacts"].items():
            assert [
                {k: v for k, v in a.items() if k != "role"} for a in contacts
            ] == old("rings")[k]["contacts"][i]
            assert all(a["role"] != "untried" for a in contacts)
            assert all(
                a["lot"] in r["ids"]
                for a in contacts
                if a["relation"] == "same" and a["edge_m"] > 0
            )


def test_coverage():
    catalog = m.load("catalog")
    assert set(catalog) == {
        k for k, v in old("uintas-results").items() if "endpoints" not in v
    }
    assert {k for k, v in catalog.items() if v.get("http") == 504} == {"U01-3", "U05-1"}
    assert sum(v.get("items") == [] for v in catalog.values()) == 4
    c = m.load("coverage")["U10-1"]
    assert c["valid"] == sum(x.get("added", 0) for x in c["tiles"]) == 579761
    assert c["required"] - c["valid"] == c["missing"] == 781064
    assert (
        len(c["tiles"]) == 4
        and sum(x["status"] == "native grid mismatch" for x in c["tiles"]) == 2
    )
    assert all(x["start"]["utc"] < x["deleted"]["utc"] for x in c["tiles"])
    assert all(
        a["deleted"]["utc"] <= b["start"]["utc"]
        for a, b in zip(c["tiles"], c["tiles"][1:])
    )
    d = m.load("disk")
    assert len([r for r in d["requests"] if r["kind"] == "metadata"]) == 7
    assert d["bytes"] == sum(r["bytes"] for r in d["requests"]) < 2**30
    assert min(r["free_kib"] for r in d["requests"]) >= 6 * 2**20
    assert d["cleanup"][-1]["stage"] == "end"


def test_publish():
    for p in m.D.glob("*.json"):
        safe(m.load(p.stem))
    assert m.load("sites") == json.loads(json.dumps(sites()))
    assert read(OUT / "reports.json")["us-ut122"] == "us-ut122"
    assert read(OUT / "us-ut122.json") == list(dict(targets()).values())
    assert all(r in read(OUT / "us-ut120.json") for r in read(OUT / "us-ut122.json"))
    assert build() == page.read_text() and build().count(">Open on map</a>") == 11
