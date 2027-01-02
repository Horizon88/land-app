from collections import Counter
from lane121 import m, read
from report121 import OUT, page, targets, sites, build
from desk118 import grade
from check_snowrecon_story import safe
import json
import shapely as sh
from shapely.ops import transform
import grid
from blocks120 import n


def test_prior():
    assert m.load("calibration") == read("data/ut120/calibration.json")
    assert m.load("calibration")["hashes"] == 70
    assert m.load("prior") == dict(
        source="#768",
        weber=4,
        uintas=20,
        shortlist=15,
        measured=8,
        no_product=6,
        partial=1,
        qualified=0,
    )
    assert m.load("backlog")["contacts"] == 97
    assert all(v["verified"] for v in m.load("prior-ring").values())
    assert Counter(v["status"] for v in m.load("prior-blocks")["rows"]) == {
        "floor_fail": 35,
        "no retained edge": 19,
    }


def test_inventory():
    a = m.load("inventory")
    assert len(a) == 2867 == len({(r["county"], r["lot"]) for r in a})
    assert sum("sixth" in v for v in a) == 172
    for r in a + m.load("layouts"):
        assert "endpoints" not in r
        if "fit" in r:
            assert grade(r["fit"]) == r["fit_status"]
            if r["fit"]["n"] == 5:
                assert r["fit_status"] == "floor_near_miss" and not r.get("shortlist")
                assert r["sixth"][1] > 60 and r["sixth"][0] not in r["fit"]["stations"]


def test_blocks():
    groups = {g["block"]: g for g in m.load("groups")}
    assert len(groups) == 30 and sum(len(g["ring"]) for g in groups.values()) == 297
    rows = m.load("layouts")
    assert Counter(len(v["lots"]) for v in rows) == {1: 30, 2: 12, 3: 16}
    for v in rows:
        g = groups[v["key"].split("-")[0]]
        assert g["anchor"] == v["lots"][0]
        for i in v["lots"][1:]:
            assert v["identity"] == "available"
            assert any(
                x["lot"] == i and x["relation"] == "same" and x["edge_m"] > 0
                for x in g["ring"]
            )
        p = sh.geometry.shape(v["geometry"])
        assert p.area == v["area_m2"]
        geo = transform(grid.inv, p)
        assert list(geo.centroid.coords[0]) == v["origin"]
        assert n.nw.snow(geo) == v["fit"]
        assert len(v["travel"]) == 7 and set(v["flags"]) == set(v["lots"])
        assert v["rule10"]["trigger"] == (v["rule10"]["gap_m"] <= 25000)
    assert [r["rule10"]["intersections"] for r in rows] == [0] * 56 + [23, 1]
    for r in rows[-2:]:
        assert r["outcome"] == "not a lead: resort or club land" and not r["shortlist"]


def test_native():
    rows = m.load("results")
    assert len(rows) == 15
    assert set(rows) == {r["key"] for r in m.load("layouts") if r["shortlist"]}
    for r in rows.values():
        assert r["status"] == "no supported stop"
        assert (
            r["grid"]["missing"] == 0
            and r["valid_required_cells"] == r["grid"]["required"] > 0
        )
        assert all(w["identical"] for w in r["grid"]["windows"])
        assert not r["endpoints"]["supported"]
        q = r["endpoints"]["longest"]
        assert r["short_m"] == 150 - q["return_m"]
        assert r["margin_m"] == q["start_m"] - r["fit"]["floor_m"] < 0


def test_privacy_and_viewer():
    for p in m.D.glob("*.json"):
        safe(m.load(p.stem))
    assert m.load("sites") == json.loads(json.dumps(sites()))
    assert read(OUT / "reports.json")["us-ut121"] == "us-ut121"
    assert read(OUT / "us-ut121.json") == list(dict(targets()).values())
    assert page.read_text() == build()
    assert build().count(">Open on map</a>") == 58


def test_cleanup():
    d = m.load("disk")
    assert sum(r["bytes"] for r in d["requests"]) == d["bytes"] < 2**30
    assert min(r["free_kib"] for r in d["requests"]) >= 6 * 2**20
    assert d["cleanup"][-1]["stage"] == "end"


def test_photo_unknown():
    from report121 import photo_status

    assert photo_status(True, True) == "unknown"
    assert photo_status() == "not requested"
