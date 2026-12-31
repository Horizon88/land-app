"""Offline review of the #395 county access scope."""

import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import pytest
import requests

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_county_roads as c

index = c.read(c.OUT / "sources.json")
cards = c.read(c.OUT / "cards.json")
sites = {k: c.read(c.filename(k)) for group in index["sites"].values() for k in group}
fields = {"legal_access", "winter_road_evidence"}


def test_scope_and_no_other_diligence_changes():
    assert set(index["sites"]) == set(index["counties"]) == set(c.COUNTIES)
    assert len(sites) == 106 and len(cards) == 70
    assert not any("401117" in k or k == "MT-4794AFC2C63919B1" for k in sites)
    assert "Sweet Grass" not in index["sites"]
    assert set(cards).isdisjoint(c.read(c.a.INDEX))
    assert sites.keys() <= cards.keys() | c.read(c.a.INDEX).keys()
    assert sites.keys() <= c.read(c.ROOT / "docs/snowrecon_access.json")["plots"].keys()
    # All non-access fields from 973f2a75. New access-only records contribute {}.
    rest = {
        k: {n: v for n, v in row.items() if n not in fields} for k, row in sites.items()
    }
    assert (
        hashlib.sha256(json.dumps(rest, sort_keys=True).encode()).hexdigest()
        == "1a7552474ad371622c3a96678a3dc01b31b4f8bda79a0a214896ec8c131a3d43"
    )
    assert all(set(sites[k]) == fields for k in cards)
    assert all(
        cards[k] == c.a.card(k, sites[k]) + " · County inquiry drafted" for k in cards
    )


def test_segments_and_receipts():
    totals = Counter()
    for k, d in sites.items():
        w = d["winter_road_evidence"]
        l = d["legal_access"]
        segments = w["segments"]
        path = (
            w.get("path")
            or d.get("winter")
            or d["winter_access"].get("path")
            or d["winter_access"]
        )
        assert w["total_m"] == pytest.approx(
            sum(s["length_m"] for s in segments), abs=0.01
        )
        assert w["total_m"] == pytest.approx(
            path["length_m"] + (path.get("boundary_gap_m") or 0), rel=0.01
        )
        for i, x in enumerate(path["segments"]):
            assert sum(
                s["length_m"] for s in segments if s.get("path_index") == i
            ) == pytest.approx(x["length_m"], abs=0.01)
        assert c.a.weakest(segments) == w["status"]
        assert c.verdict(segments) == l["status"] != "public_road_all_the_way"
        assert w["county_sources"] == l["county_sources"]
        for j, s in enumerate(segments, 1):
            totals[s["winter"]] += 1
            assert s["length_m"] > 0 and s["jurisdiction"] and s["access_status"]
            if s["winter"] == "plowed":
                assert s["route"] and w["sources"][s["source"]]["status"] == "checked"
            if s["winter"] == "unknown" or s["access_status"] != "public_road":
                assert s["reason"]
                for county in w["county_sources"]:
                    name = county.lower() + "_roads.md"
                    assert name in s["drafts"]
                    section = (
                        (c.DRAFT / name)
                        .read_text()
                        .split("## " + k + "\n")[1]
                        .split("## ")[0]
                    )
                    assert f"| {j} |" in section
            if s["access_status"] == "terms_not_public":
                assert any(
                    l["cases"][z]["disposition"] == "Authorized" for z in s["mlrs"]
                )
    assert totals == {"plowed": 92, "seasonal_closure": 1, "unknown": 785}


def test_dated_sources_and_drafts():
    for county, table in index["counties"].items():
        assert set(table) >= {
            "state_dot",
            "road_inventory",
            "winter",
            "forest_orders",
            "mvum",
            "public_gtlf",
            "limited_gtlf",
            "mlrs_grants",
            "mlrs_acquisitions",
        }
        for src in table.values():
            assert src["date"] == c.DATE and src["url"].startswith("https://")
            assert src["status"] in ("found", "unknown") and src["reason"]
        draft = (c.DRAFT / (county.lower() + "_roads.md")).read_text()
        assert draft.startswith(
            "# DRAFT ONLY — unsent\n\nRequester ____________________\nReply details ____________________\nDate ____________________"
        )
        assert (
            draft.count("To the ") == 1
            and f"To the {county} County road department" in draft
        )
        assert not re.search(r"@|\d{3}[-. ]\d{3}[-. ]\d{4}|Mr\.|Mrs\.|Dear ", draft)
        assert sorted(re.findall("^## (.+)$", draft, re.MULTILINE)) == sorted(
            index["sites"][county]
        )
    text = json.dumps([{f: x[f] for f in fields} for x in sites.values()])
    assert not re.search(
        "CUST_NM|CSE_NAME|situs|mailing|ownername|holdername|grantee|SUPERVISOR|@",
        text,
        re.IGNORECASE,
    )


def test_source_failure_never_sends(tmp_path):
    with (
        patch.object(c, "guard"),
        patch.object(requests, "get", side_effect=requests.ConnectionError),
        patch.object(requests, "post", side_effect=AssertionError) as post,
        patch.object(
            requests.sessions.Session, "send", side_effect=AssertionError
        ) as send,
    ):
        c.sources(tmp_path)
        assert all(
            v["status"] == "unknown"
            for t in c.read(tmp_path / "table").values()
            for v in t.values()
        )
        post.assert_not_called()
        send.assert_not_called()
