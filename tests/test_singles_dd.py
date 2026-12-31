"""Offline checks on exact layouts only. No identity lookups."""

import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import snowrecon_singles_dd as d

OUT = ROOT / d.OUT
inputs = d.read(OUT / "inputs.json")
cards = d.read(OUT / "cards.json")
records = {k: d.read(OUT / (k + ".json")) for k in inputs}
prior = d.read(ROOT / d.h.OUT / (d.PAIR + ".json"))
ruby = d.read(ROOT / d.top.OUT / (d.ELKO + ".json"))


def test_exact_reuse_and_measured_values():
    assert len(inputs) == 5 and len(cards) == 4
    assert {tuple(c["lots"]) for c in inputs.values()} == {
        ("12-04-000-0001",),
        ("17-009-0002",),
        tuple(d.PAIR_LOTS),
        ("7070007", "7080091", "7080092"),
        ("7070007", "7080091", "7080117"),
    }
    for k, r in records.items():
        c = inputs[k]
        assert c == r["comparison"]
        if k == d.PAIR:
            assert prior["comparison"]["lots"] == c["lots"]
            for field in c.keys() - {"checks"}:
                assert c[field] == prior["comparison"][field]
            assert r["origin_lon_lat"] == prior["origin_lon_lat"]
            continue
        assert sorted(c["lots"]) == sorted(r["lots"])
        assert set(r["reused"]) == set(c["lots"]) & ruby["lots"].keys()
        for lot, v in r["lots"].items():
            if lot in r["reused"]:
                assert v == ruby["lots"][lot]
            else:
                assert v["glo_http"] == 401 and v["patent_scope"].startswith("section")
            assert v["deed"] == "not_available_public" and v["recorder"].startswith(
                "https://"
            )
            assert set(v["exchange"]) == {"acquisitions", "sales", "forest_exchange"}
            if v["mineral_share"] is not None:
                assert v["mineral_pct"] == 100 * v["mineral_share"]
        option = next(x for x in cards[r["parent"]] if x["key"] == k)
        assert option["lines"] == d.lines(r)
        assert str(c["return_m"]) + " m" in option["lines"][2]
        assert r["sale"]["radius_m"] == 250 and r["sale"]["checked_on"] == "2026-12-30"
    assert len({tuple(r["origin_lon_lat"]) for r in records.values()}) == 5
    assert len(cards[d.ELKO]) == 2


def test_crossing_chain_is_not_a_grant():
    for k, r in records.items():
        a = (prior if k == d.PAIR else r)["access"]
        total = sum(x["length_m"] for x in a["crossings"])
        assert abs(total - a["total_m"]) < 0.01 * a["total_m"]
        assert a["legal"] == a["winter"] == "unknown"
        for x in a["crossings"]:
            assert x["rights"] in ("not_queryable", "no_record_found")
            if x["winter"] == "plowed":
                assert (
                    a["terminal"]["source"].startswith("https://")
                    and a["terminal"]["offset_m"] <= 12
                )
        assert (
            abs(
                sum(x["length_m"] for x in a["crossings"] if x["winter"] == "unknown")
                - a["unknown_m"]
            )
            < 1e-7
        )
        draft = d.county_draft((prior if k == d.PAIR else r)["county_packet"])
        assert draft.count("DRAFT ONLY") == 1 and draft.count(k + ".json") == 1


def test_coverage_and_no_promotions():
    for k, r in records.items():
        c = inputs[k]
        assert c["before"] == c["after"] == "lead_with_open_items"
        assert c["resort"] == "owner not checked"
        assert c["both_clear"] and c["lidar"].startswith("confirmed")
        assert set(c["travel_km"]) == {
            "strip",
            "public",
            "airline",
            "major",
            "town",
            "city50k",
            "city100k",
        }
        assert all(v > 0 for v in c["travel_km"].values())
        assert set(c["checks"]) == {
            "owner type",
            "deed and exchange limits",
            "conservation easements",
            "subsurface",
            "legal access",
            "winter road",
            "sale status",
        }
        for item in c["checks"].values():
            assert (
                item["checked"]
                and item["sources"]
                and all(v.startswith("https://") for v in item["sources"])
            )
        layers = (prior if k == d.PAIR else r)["layers"]
        assert r["coverage"] == d.coverage(layers)
        assert c["easement_pct"] == max(
            v["pct"] for v in layers.values() if v["pct"] is not None
        )
        assert not r["coverage"]["terms_verified"]
        if r["parent"] == d.ELKO:
            assert r["coverage"]["label"] == "not_verifiable"
        if k.startswith("UT-CACHE"):
            assert (
                c["easement_pct"] == 2.7550349979823876
                and r["coverage"]["label"] == "edge"
            )
            assert r["ownership"]["owner_type"] == "ranch_entity"
    assert records[d.PAIR]["ownership"]["block"] == "ownership_unverified"


def test_class_only_and_reviewed_payload():
    for r in records.values():
        o = r["ownership"]
        assert set(o) == {
            "owner_type",
            "owners_count",
            "block",
            "status",
            "reason",
            "sources",
        }
        assert o["owner_type"] in d.top.dw.TYPES
        if o["owner_type"] == "unknown":
            assert o["status"].startswith("not_checked (") and o["reason"].startswith(
                "pending_retry ("
            )
            assert o["owners_count"] is None
    digest = hashlib.sha256()
    for p in sorted(OUT.glob("*.json")):
        assert not re.search(
            r'(?i)"(?:owner|owner_name|owner_id|name|address|holder|holder_name|contact|email|phone|grantee|registry_id)"\s*:|[\w.]+@[\w.]+',
            p.read_text(),
        )
        digest.update(p.name.encode())
        digest.update(p.read_bytes())
    assert (
        digest.hexdigest()
        == "429e03ee2cf92ce0202d1123a4af0f2961b4f956c939b1ef2e7f896f91f59899"
    )
