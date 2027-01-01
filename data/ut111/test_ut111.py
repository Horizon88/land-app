from report111 import *
from rules111 import reach, classify, verdict
from check_snowrecon_story import safe
import math


def test_atomic_matching():
    target = (1, 2)
    assert verdict(target, (1, 2)) == "match"
    assert verdict(target, (3, 4)) == "no_match"
    for ref in [(3, 2), (1, 4), (None, 2), (1, None)]:
        assert verdict(target, ref) == "unresolved"
        assert classify(target, ref) != "same_block"
    assert package([{"outcome": "match"}]) == "not a lead: resort or club land"
    assert package([{"outcome": "no_match"}]) == "unresolved"


def test_private():
    part = dict(status="same_block", lot="CD-728", block="B1")
    assert reach([part])
    for status in [
        "unknown",
        "other_owner",
        "multi_owner",
        "contact_only",
        "ownership_unverified",
    ]:
        assert not reach([part, dict(part, status=status)])
    assert not reach([part, dict(part, block="B2")])
    assert not reach([part], range(5))
    assert not reach([dict(status="public")])
    assert not reach(load("gap")["chain"])
    assert reach(load("Cache")["parts"])
    assert load("gap")["shared_m"] == {"CD-728": 0, "CD-729": 0}


def test_output():
    cards, table = report()
    assert table == (D / "ledger.md").read_text() and cards == load("cards")
    assert len(load("comparisons")) == 44
    assert (
        len({(r["county"], r["area"], r["observation"]) for r in load("comparisons")})
        == 44
    )
    for v in cards:
        c = v["key"].split("|")[1]
        assert load(c)["legal"] == load(c)["winter"] == "unknown"
        assert math.isclose(
            sum(p["length_m"] for p in v["legs"]), v["after"]["road_m"], abs_tol=1e-7
        )
        assert v["before"] == v["after"]
        assert v["after"]["sha256"] == load("../ut110/stops")[v["key"]]["sha256"]
        assert len(v["travel"]) == 7 and v["status"] == "unresolved"
        assert len(v["comparisons"]) == (24 if c == "Summit" else 20)
        assert all(r["outcome"] == "unresolved" for r in v["comparisons"])
    assert len(load("singles")) == 3
    assert load("calibration") == load("../ut109/controls")["False"]
    for p in D.glob("*.json"):
        safe(json.loads(p.read_bytes()))
    m = load("disk")
    assert m["checks"] == len(m["before"]) and m["acquired_bytes"] < 2**30
