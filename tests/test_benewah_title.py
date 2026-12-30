"""Offline validation against pinned #393 and #395 data."""

import json
from pathlib import Path
import re
import sys
from unittest.mock import patch
from copy import deepcopy

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_benewah_title as t
    import snowrecon_glo as glo
    import snowrecon_benewah_lidar as b

data = b.e.read(t.OUT)
replay = b.e.read(b.OUT)


def test_measurement():
    assert replay["status"] == "measured"
    assert (
        replay["lidar_class"] == "weakened" and replay["proposed_tier"] == "discretion"
    )
    assert all(tile["cog"] for tile in replay["source"]["tiles"])
    assert replay["source"]["products"]
    m = replay["metrics"]
    assert m["return_m"] == 149.01953125
    assert m["vert_above_floor_m"] == 285.84621307759176
    assert replay["margin"] == m["return_m"] - 150 == -0.98046875
    assert [k for k, v in m["gates"].items() if not v["pass"]] == ["intermediate"]
    assert replay["check"]["shortfall"]["value"] == m["return_m"]
    assert m["private_road"]["route"] and m["return_line"]["polyline"]
    meter = replay["meter"]
    assert 0 < meter["used"] + data["queries_bytes"] < meter["limit"] == 2**31
    assert min(meter["start"], meter["low"], meter["end"]) >= 5 * 2**30


def test_all_sites_and_public_evidence():
    assert len(data["sites"]) == 124 and len(data["lots"]) == 149
    assert set(data["sites"]) == set(b.e.read(t.LINES))
    assert set(data["lots"]) == {k for lots in data["sites"].values() for k in lots}
    for k, v in data["lots"].items():
        assert set(v) == {"title_history", "subsurface"}
        h = v["title_history"]
        assert k == h["lot"] == v["subsurface"]["lot"]
        assert h["county"] != "Sweet Grass"
        assert h["status"] == "checked" or h["reason"]
        assert h["legal"]["divisions"] and h["trust"]
        assert h["deeds"]["status"] == "not_available_public"
        assert h["deeds"]["url"].startswith("https://")
        assert len(h["section_searches"]) == 3
        assert "usfs_decisions" in h
        assert all(
            r["status"] == "checked" or r.get("error") for r in h["section_searches"]
        )
    assert not re.search(
        r'"[^"]*(?:grantee|claimant|ownername|holdername|address|mailing|party_name)[^"]*"\s*:',
        t.OUT.read_text(),
        re.I,
    )


def test_reconcile_prior_section_matches():
    matches = set()
    for key in b.e.read(b.e.ROOT / "data/snowrecon_us_sale_title/sites.json"):
        doc = b.e.read(
            b.e.ROOT / "data/snowrecon_us_due_diligence" / (key + ".title.json")
        )
        for lot in doc["title_history"]["lots"]:
            if not glo.candidates(lot):
                continue
            previous = deepcopy(lot["patents"]["records"])
            glo.enrich(lot)
            assert lot["patents"]["records"] == previous
            if any(x["status"] == "section match" for x in previous):
                matches.add(lot["lot"])
    assert len(matches) == 29


def test_card_does_not_promote_unmeasured_or_hard_misses():
    assert "pending" in t.lidar_line({"status": "pending_retry"})
    assert "no 1 m coverage" in t.lidar_line({"status": "no_lidar"})
    row = deepcopy(replay)
    row["proposed_tier"] = "fail"
    row["metrics"]["return_m"] = 144.99999
    assert "fail" in t.lidar_line(row) and "discretion" not in t.lidar_line(row)


def test_benewah_matches_published_card_and_retains_travel():
    root = b.e.OUT
    card = next(r for r in b.e.read(root / "id-counties.json")["rows"] if r["snowrecon_id"] == b.UID)
    assert card["tier"] == "discretion" and not card["passed"]
    assert card["return_m"] == replay["metrics"]["return_m"]
    assert card["vertical_m"] == replay["metrics"]["vert_above_floor_m"]
    assert len(b.e.read(root / "id-counties/access.json")["plots"][b.UID]) == 22
    assert b.UID in data["sites"]
    assert data["sites"][b.UID] == replay["lots"]
    assert all(v["title_history"]["deeds"]["reason"] for v in data["lots"].values())
