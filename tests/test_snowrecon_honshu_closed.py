from copy import deepcopy
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_honshu_closed as closed
import snowrecon_honshu_ledger as ledger


def test_rules():
    tier = closed.vertical_tier
    assert tier(145, 150, 140, snow=True, steep_warning=True)[0] == "discretion"
    assert tier(144.99, 150, 140, snow=True)[0] == "fail"
    assert tier(149, 149, 140, snow=True)[0] == "fail"
    assert tier(150, 150, 135, snow=True)[0] == "discretion"
    assert tier(150, 150, 140, snow=True, steep_warning=True) == ("pass", None)
    assert tier(150, 150, 140, snow=True, low_on_base=False) == ("fail", "low_outside_base")
    assert tier(150, 150, 140)[0] == "unverified"
    for key in ("08", "10"):
        a = {k: dict(area_m2=0.0) for k in ("08", "10")}
        assert closed.base_clear(a)
        a[key]["area_m2"] = 1e-10
        assert not closed.base_clear(a)
    assert not closed.gap_stop(3, 10) and closed.gap_stop(2, 10)


def test_public_census_and_injection():
    closed.check_public()
    d = closed.read(closed.OUT)
    assert ledger.closed_holds() == d["rows"]
    f = d["funnel"]
    assert f["sources"] == {"HON": 36, "OpenSkiMap": 126}
    assert sum(f["screen"].values()) == 158
    assert sum(f["categories"].values()) == 55
    assert f["low_archive"] == 65 and f["numbered_low"] == 10
    assert f["northern_snow_stops"] == 21
    assert f["gap_hold"] == 84 and f["assemblies"] == 0
    assert sum(r["diagnosis"]["on_strip"] for r in d["rows"]) == 7
    assert all(
        0 <= r["diagnosis"]["near"]["distance_m"] <= 50
        for r in d["rows"]
        if r["diagnosis"]["category"] == "a"
    )
    for path in [("rows", 0, "diagnosis"), ("seeds", 0), ("windows", 0)]:
        bad = deepcopy(d)
        target = bad
        for key in path:
            target = target[key]
        target["owner_name"] = "forbidden"
        with pytest.raises(ValueError):
            closed.check(bad)


def test_forest_stops_survive_status_correction():
    cards = closed.read(closed.inputs.HONSHU_ORDER)["cards"]
    facts = closed.read("data/snowrecon_story_facts_jp.json")["plots"]
    for pid, status, expected in [("HON-013", "suspended", [97, 33]), ("HON-018", "closed", [21, 23])]:
        c = cards[pid]
        assert c["class"] == 3
        assert c["verified_status"]["status"] == facts[pid]["current_use"]["value"] == status
        assert [r["value"] for r in c["fails"]] == expected
        assert c["verified_status"]["sources"] == facts[pid]["current_use"]["sources"]


def test_no_relabelled_lot_or_card():
    d = closed.read(closed.OUT)
    for r in d["rows"]:
        for lot in r["coverage"]["low_lots"]:
            assert lot["fingerprint"] == ledger.fingerprint(lot["code"], [lot])
            assert not lot["existing"]
        assert r["tier"] == "gap_hold" and r["registry"] == "hold"
