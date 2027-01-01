from report114 import *
from check_snowrecon_story import safe
import inspect, subprocess
import snowrecon_search_gate2_m1b as m


def test_discretion():
    def label(margin, **gaps):
        return eligibility(margin, gaps, "clear", True)

    assert label(-44.985198910878125, **{"return": 2.0390625}) == "floor failure"
    assert label(1934.6490478515625 - 2120.5685980673557, vertical=1) == "floor failure"
    for vertical in [117.54829766499552, 76.63789727437052]:
        assert (
            label(1, **{"return": 0.25830078125, "vertical": 150 - vertical})
            == "outside discretion"
        )
    for gate in ("road", "capacity"):
        assert label(1, **{gate: 0.01}) == "outside discretion"
    for gate in ("return", "vertical", "relief"):
        assert label(0, **{gate: 5}) == "M1 review only"
        assert label(0, **{gate: 5.0001}) == "outside discretion"
    assert (
        eligibility(1, {"return": 1}, "match", True)
        == "not a lead: resort or club land"
    )
    assert eligibility(1, {"return": 1}, "unresolved", True) == "M1 review only"
    assert eligibility(1, {"return": 1}, "clear", False) == "diagnostic only"


def test_checklist():
    r = get("row")
    assert r["margin_m"] == r["start_m"] - r["fit"]["floor_m"] == 139.37202887260764
    assert r["block"] == "ownership_unverified" and r["label"] is None
    assert r["short_m"] == 0.353759765625 and r["historical_short_m"] == 0.350341796875
    assert r["keyless_edge_m"] == 24.10139526260382 and r["anchor_edge_m"] == 0
    assert get("operations")["result"] == "unresolved"
    assert not connected(["a", "b"], [dict(a="a", b="b", edge_m=0, same=True)])


def test_scope():
    q, cards, t = report()
    assert (
        q == get("queue")
        and cards == get("cards")
        and t == (D / "ledger.md").read_text()
    )
    assert q["counts"] == {"done": 30, "queued": 1081}
    assert len({v["anchor"] for v in cards[:4]}) == 4
    assert {r["key"] for r in q["rows"]} == {
        r["key"] for r in load("queue")["rows"] if r["stage"] == "queued"
    }
    for a in q["anchors"]:
        grid = get(a + "-grid")
        assert grid["missing"] == 0 and all(w["identical"] for w in grid["windows"])
    assert sum(v["endpoints"] for v in cards) == 2570628
    for v in cards:
        assert v["margin_m"] >= 0 and len(v["travel"]) == 7
        assert v["status"] in ["diagnostic only", "outside discretion", "M1 review only"]
        assert v["fit"]["n"] >= 6 and v["fit"]["r2"] >= 0.4
        if v["above_within"]:
            assert v["native"]["vertical_m"] < 145
    assert [c for c in cards if c["status"] == "M1 review only"] == [cards[1]]
    assert cards[1]["rule10"] == "unresolved"
    assert cards[1]["inside"]["return_m"] == 147.423583984375
    assert cards[1]["block"] == "verified"
    assert get("230070012-add")["210170001"]["retained_m2"] > 0


def test_controls():
    assert (
        get("calibration") == load("../ut109/controls")["False"]
        and get("calibration")["hashes"] == 70
    )
    assert inspect.signature(m.decision).parameters["m1b"].default is False
    for p in ["cache-16-012-0001-16-012-0004", "summit-cd728-729"]:
        assert (
            "Flag off" in Path("docs/snowrecon_us/report-ready", p + ".md").read_text()
        )
    broad = Path("data/snowrecon_us_mtfinish/README.md").read_text()
    assert "162.933349609375" in broad and "298.75053301348777" in broad
    for p in D.glob("*.json"):
        safe(get(p.stem))
    mtr = get("disk")
    assert (
        mtr["checks"] == len(mtr["root"])
        and min(map(int, mtr["before"])) >= 6 * 2**20
        and mtr["acquired_bytes"] < 2**30
    )


def test_exclusion_last(monkeypatch):
    import report114

    def matched(name):
        data = get(name)
        if name == "230070012-ring":
            data["exclusion_comparisons"]["230070013"][0] = "same_block"
        return data

    monkeypatch.setattr(report114, "get", matched)
    _, cards, table = report114.report()
    assert cards[-1]["anchor"] == "230070012"
    assert cards[-1]["status"] == "not a lead: resort or club land"
    assert cards[-1]["reason"] in table.splitlines()[-1]
