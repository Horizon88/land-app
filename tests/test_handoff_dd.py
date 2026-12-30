"""Check the published sidecar offline. No network requests or live owner records."""

import hashlib
import json
import re
import sys
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import snowrecon_handoff_dd as h

out = h.OUT
inputs = h.read(out / "inputs.json")
records = {k: h.read(out / (k + ".json")) for k in inputs}
owners = h.read(out / "owners.json")
cards = h.read(out / "cards.json")


def test_exact_lot_reuse():
    old = {
        l: v
        for k in h.top.IDS
        for l, v in h.read(h.top.OUT / (k + ".json"))["lots"].items()
    }
    assert len(records) == 10 and sum(len(r["lots"]) for r in records.values()) == 17
    assert sum(len(r["reused"]) for r in records.values()) == 7
    assert sum(len(r["added"]) for r in records.values()) == 5
    for k, r in records.items():
        assert r["parent"] == k and r["comparison"] == inputs[k]
        assert r["reused"] == sorted(set(r["lots"]) & old.keys())
        assert set(r["lots"]) == set(inputs[k]["lots"])
        for lot, value in r["lots"].items():
            if lot in old:
                assert value == old[lot]
            else:
                assert value["glo_http"] == 401 and value["patent_scope"] in (
                    "unverified",
                    "section match only",
                )
                assert value["survey"] and value["recorder"].startswith("https://")
                assert set(value["exchange"]) == {
                    "acquisitions",
                    "sales",
                    "forest_exchange",
                }
            assert value["mineral_pct"] == 100 * value["mineral_share"]
            assert (
                str(value["mineral_pct"]) + "%"
                in cards[k]["lines"][
                    4 if inputs[k]["lidar"] == "confirmed_with_steep_review" else 3
                ]
            )
        layer, source = h.top.easement_source(r["layers"])
        assert f"{layer['pct']}% of this layout ({source})" in " ".join(cards[k]["lines"])
        assert inputs[k]["easement_pct"] == max(x["pct"] for x in r["layers"].values())


def test_chains_and_unsent_drafts():
    assert sum(len(r["access"]["crossings"]) for r in records.values()) == 367
    for k, r in records.items():
        a = r["access"]
        assert abs(sum(s["length_m"] for s in a["crossings"]) - a["total_m"]) < 0.01
        assert (
            a["legal"] == "unknown" and a["winter"] == "unknown" and a["unknown_m"] > 0
        )
        for s in a["crossings"]:
            assert s["rights"] in ("no_record_found", "not_queryable")
            if s["cases"]:
                assert s["rights"] == "not_queryable"
            if s["winter"] == "plowed":
                assert (
                    a["terminal"]["source"].startswith("https://")
                    and a["terminal"]["offset_m"] <= 12
                )
            assert all(re.fullmatch(r"(?=.*\d)[0-9A-Z-]{3,40}", l) for l in s["lots"])
        packet = h.county_draft(r["county_packet"])
        assert packet.count("DRAFT ONLY") == 1 and k + ".json" in packet


def test_class_only():
    assert len(owners) == 16 and len(cards) == 14
    for o in owners.values():
        assert set(o) == {
            "source",
            "owner_type",
            "owners_count",
            "one_class",
            "block",
            "status",
            "reason",
        }
        assert o["owner_type"] in {*h.top.dw.TYPES, "mixed"}
        assert o["block"] in ("ownership_unverified", "single_block", "multiple_blocks")
        if o["owner_type"] == "unknown":
            assert o["status"].startswith("not_checked (")
        if o["owners_count"] is None:
            assert o["block"] == "ownership_unverified"
    rich = owners["OBW-UT-320BEED9961412A3"]
    assert rich["owners_count"] is None and rich["one_class"] is None
    assert owners["UT-WEBER-230070021--230070023"]["owner_type"] == "ranch_entity"


def test_comparison_only():
    assert Counter(v["after"] for v in inputs.values()) == {
        "reportable_with_stated_unknowns": 3,
        "lead_with_open_items": 7,
    }
    for k, v in inputs.items():
        assert not set(v) & {"tier", "passed", "claim", "score"}
        assert set(v["checks"]) == {
            "owner type",
            "conservation easements",
            "deed and exchange limits",
            "legal access",
            "winter road",
            "sale status",
            "subsurface",
        }
        assert all(x["checked"] and x["sources"] for x in v["checks"].values())
        assert set(v["travel_km"]) == set(
            "strip public airline major town city50k city100k".split()
        )
        assert all(x > 0 for x in v["travel_km"].values())
        assert v["resort"] in (h.top.PENDING, "owner not checked")
        assert v["both_clear"] and v["before"] == "lead_with_open_items"
        assert records[k]["sale"]["checked_on"] == "2026-12-30"
    assert h.screen("no resort or club evidence", True) == h.top.PENDING
    assert h.screen("owner not checked", True, [h.top.CLUB]) == h.top.CLUB
    assert h.screen(h.top.CLUB, False) == h.top.CLUB


def test_closed_public_payload():
    digest = hashlib.sha256()
    for p in sorted(out.glob("*.json")):
        assert not re.search(
            r'(?i)"(?:owner|owner_name|owner_id|name|address|holder|holder_name|contact|email|phone|grantee|registry_id)"\s*:|[\w.]+@[\w.]+',
            p.read_text(),
        )
        digest.update(p.name.encode())
        digest.update(p.read_bytes())
    assert (
        digest.hexdigest()
        == "7c2f5d3184a8844ed3ba9230a7ef57fb3b117cdb42932ec14a9720b178645817"
    )
