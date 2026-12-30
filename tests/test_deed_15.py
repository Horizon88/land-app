import json
import re
import sys
from pathlib import Path
from unittest.mock import patch
import shapely as sh
import pytest
import subprocess

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_deed_15 as d
    import snowrecon_deed_collect as collect

data = json.loads(d.DATA.read_bytes())
lots = data["lots"]
report = json.loads(d.COMPARE.read_bytes())
cards = json.loads(d.CARDS.read_bytes())


def test_aliquot_positive_area_only():
    a = dict(PLSSID="survey", FRSTDIVNO="01", QSEC="NE", QQSEC="NWNE", GOVLOT=None)
    p = sh.box(-113, 46, -112.999, 46.001)
    rows = collect.aliquots(
        p, [(p, a), (sh.box(-113.001, 46, -113, 46.001), dict(a, QQSEC="NENE"))]
    )
    assert len(rows) == 1 and rows[0]["aliquot"] == "NWNE" and rows[0]["m2"] > 0
    for v in lots.values():
        assert v["survey"] and v["match"] == "section_match_only"
        for patent in v["patents"]:
            assert set(patent["sections_in_common"]) & {q["section"] for q in v["survey"]}
        assert v["deed"]["status"] == "not_available_public" and v["deed"]["url"].startswith(
            "https://"
        )
        assert v["listing_match"]["checked_on"] == data["checked_on"]
        assert v["state_searches"] and v["reservations"]["row"] == "unknown"


def test_minerals():
    assert len(lots) == 29
    for k, x in [
        ("43169519101010000", 468.94089962883453),
        ("43169533101010000", 90.9205115584065),
        ("43169521302010000", 0),
    ]:
        m = lots[k]["subsurface"]
        assert m["federal_m2"] == x and m["percent"] == x / m["lot_m2"] * 100
        assert m["active_overlap"] is False
    for k, v in lots.items():
        m = v["subsurface"]
        if not k.isnumeric():
            assert m["percent"] is m["federal_m2"] is None
        assert m["active_overlap"] == any(r["overlaps_lot"] for r in m["active_nearby"])
    assert min(data["disk"]["start_free"], data["disk"]["end_free"]) >= 5 * 2**30


def test_supplement_only():
    assert d.ENABLED is report["enabled"] is False
    assert len(report["rows"]) == 20 and len(cards) == 15 and d.SWEET not in cards
    assert all(
        r["previous"] in (None, r["aligned"]) and len(r["travel_km"]) == 7 for r in report["rows"]
    )
    assert d.TABLE.read_text() == d.table(report)
    assert "Easement review" in cards[d.PARK][0]
    assert "0.0467529296875" in cards[d.SHOSHONE][0]
    assert all(99 < x["pct"] <= 100 for x in data["park"].values())
    for p in [d.DATA, d.COMPARE, d.CARDS, d.DATA.with_name("snowrecon_us_deed_sources.json")]:
        assert not re.search(
            r"ownername|owner_name|mailing|grantee|claimant|holder_name|email|@|easeholder",
            p.read_text(),
            re.I,
        )


def test_replay_pinned_policy(tmp_path, monkeypatch):
    # A shallow CI checkout may lack the unmerged branches. Never run a
    # different policy version in their place.
    for ref in ("rule6", "broadwater", "meagher"):
        if subprocess.run(["git", "cat-file", "-e", data[ref]], cwd=d.ROOT).returncode:
            pytest.skip(f"Missing pinned {ref} evidence")
    names = ("snowrecon_rule6", "snowrecon_lead_verdicts")
    for name in names:
        (tmp_path / (name + ".py")).write_bytes(d.pinned(data["rule6"], "scripts/" + name + ".py"))
    monkeypatch.syspath_prepend(str(tmp_path))
    with patch.dict(sys.modules):
        for name in names:
            sys.modules.pop(name, None)
        assert d.build(data) == d.build(data) == (report, cards)
