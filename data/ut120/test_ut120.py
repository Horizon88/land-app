from collections import Counter
import pytest
from run120 import m
from report120 import sites, targets, build, page, OUT
from check_snowrecon_story import safe
from report114 import eligibility
from desk118 import grade
from layouts119 import classify
import json


def test_inputs():
    assert m.load("prior") == dict(
        result="v21.19: no terrain-clear extension",
        originals=299,
        checked=4,
        centroid_only=1,
        terrain_clear=0,
    )
    assert m.load("calibration") == json.load(open("data/ut119/calibration.json"))
    assert m.load("calibration")["hashes"] == 70
    assert eligibility(-0.01, dict(return_m=1), "unknown", True) == "floor failure"
    assert grade(dict(n=5, r2=0.85)) == "floor_near_miss"
    assert (
        classify(dict(edge_m=2, same=True), {}, {}, dict(n=6, r2=0.5, floor_m=2500))[0]
        == "centroid_only"
    )


def test_weber():
    rings = m.load("rings")
    before = {v["key"]: v for v in json.load(open("data/ut118/desk.json"))}
    for old in json.load(open("data/ut118/rings.json")):
        r = rings[old["block"]]
        assert r["edge_m"] == old["verified_edge_m"] == r["retained_edge_m"]
        for x, y in (r["ids"], r["ids"][::-1]):
            assert [
                a["lot"]
                for a in r["contacts"][x]
                if a["relation"] == "same" and a["edge_m"] > 0
            ] == [y]
        assert (
            len(r["contacts"][old["extension"]]) == {"B04": 20, "B05": 8}[old["block"]]
        )
    for v in m.load("weber"):
        prior = before[v["key"]]
        assert v["area_m2"] == prior["area_m2"] and v["fit"] == prior["fit"]
        a = m.load("weber-results")[v["key"]]
        assert a["endpoints"]["longest_m"] == (
            135.5263671875 if v["key"].startswith("B04") else 101.973388671875
        )
        assert a["short_m"] > 5 and not a["endpoints"]["supported"]


def test_layouts():
    population = m.load("inventory")
    assert (
        len(population) == 677
        and len({(r["county"], r["lot"]) for r in population}) == 677
    )
    assert all(r["status"] != "estimate" or "r_p90_m" in r for r in population)
    assert not any("endpoints" in r for r in population)
    rows = m.load("uintas")
    assert (
        len(rows) == 20
        and len({(v["county"], tuple(sorted(v["lots"]))) for v in rows}) == 20
    )
    assert sum(v["shortlist"] for v in rows) == 15
    assert set(m.load("uintas-results")) == {v["key"] for v in rows if v["shortlist"]}
    assert all(v["rule10"]["status"] == "unresolved" for v in rows)
    for v in rows:
        g = next(g for g in m.load("groups") if v["key"].startswith(g["block"] + "-"))
        assert v["lots"][0] == g["anchor"]
        assert 1 <= len(v["lots"]) <= 3
        for i in v["lots"][1:]:
            assert g["identity"] == "available"
            assert any(
                a["lot"] == i and a["relation"] == "same" and a["edge_m"] > 0
                for a in g["ring"]
            )
        assert len(v["travel"]) == 7 and v["flags"].keys() == set(v["lots"])
        assert v["rule10"]["trigger"] == (v["rule10"]["gap_m"] <= 25000)


def test_native():
    for stage in ["weber", "uintas"]:
        rows = m.load(stage + "-results")
        for row in rows.values():
            if "endpoints" not in row:
                assert stage == "uintas" and row["status"] in (
                    "pending_lidar",
                    "no eligible native grid",
                )
                continue
            assert not row["grid"]["missing"]
            assert row["valid_required_cells"] == row["grid"]["required"] > 0
            assert (
                sum(q.get("new_required_cells", 0) for q in row["products"])
                == row["grid"]["required"]
            )
            assert all(w["identical"] for w in row["grid"]["windows"] if w.get("cells"))
            assert not row["endpoints"]["supported"]
            assert (
                row["margin_m"]
                == row["endpoints"]["longest"]["start_m"] - row["fit"]["floor_m"]
            )


def test_no_discretion_below_floor():
    results = m.load("uintas-results")
    for key in ["U09-4", "U09-3"]:
        v = results[key]
        assert v["short_m"] == 1.560546875
        assert v["margin_m"] < 0 and not v["endpoints"]["supported"]
        assert (
            eligibility(v["margin_m"], {"return": v["short_m"]}, "unresolved", True)
            == "floor failure"
        )
    assert "Below the snow floor · no discretion." in build()


def test_meter(tmp_path):
    d = m.load("disk")
    assert sum(v["bytes"] for v in d["requests"]) == d["bytes"] < 2**30
    assert all(v["free_kib"] >= 6 * 2**20 for v in d["requests"])
    assert d["cleanup"][-1]["stage"] == "end"
    with pytest.raises(ValueError):
        m.validate(tmp_path, [])
    (tmp_path / m.marker).touch()
    with pytest.raises(ValueError):
        m.validate(tmp_path, [tmp_path])


def test_publish():
    for p in m.D.glob("*.json"):
        safe(m.load(p.stem))
    assert m.load("sites") == json.loads(json.dumps(sites()))
    assert json.load(open(OUT / "us-ut120.json")) == list(dict(targets()).values())
    assert json.load(open(OUT / "reports.json"))["us-ut120"] == "us-ut120"
    assert len(dict(targets())) == 24
    assert page.read_text() == build()
