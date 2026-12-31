import hashlib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_bonner2 as b
from snowrecon_lot_flags import valuation
from snowrecon_rule10_us34 import BLOCK, CLEAR

review = b.read(b.OUT / "review.json")
screen = review["rule10"]


def test_contacts():
    ledger = b.read(b.DATA / "adjacency.json")["lots"][b.LOT]["neighbours"]
    rows = review["neighbours"]["contacts"]
    assert review["neighbours"]["result"] == "no_eligible_neighbours"
    assert len(ledger) == len(rows) == 8
    for old in ledger:
        row = rows[old["lot"]]
        assert row["basis"] == "different_owner"
        assert row == {k: old[k] for k in row}
    assert sum(x["contact"] == "corner" for x in rows.values()) == 3


def test_rule10():
    assert b.decision(None, 5, False, False, False) == BLOCK
    assert b.decision(None, 5.000001, True, False, False) == CLEAR
    assert b.decision(None, None, False, True, False) == CLEAR
    assert b.decision(None, None, True, True, False) == BLOCK
    ref = {"entity": "Fixture X", "parent": "Fixture P", "addresses": ["Fixture Lane"]}
    for owner, kind in [
        ({"entity": "Fixture X"}, "entity"),
        ({"entity": "Fixture P"}, "parent"),
        ({"entity": "Example", "addresses": ["FIXTURE LANE"]}, "address"),
        ({"entity": "Example", "managers": ["Fixture X"]}, "manager"),
    ]:
        assert b.match(owner, ref) == kind
        assert b.decision(kind, None, None, None, True) == BLOCK
    assert screen["outcome"] == "unresolved" and screen["affiliation"] == "not_checked"
    assert screen["operating_boundary_m"] is None
    assert screen["nearest_mapped"] == min(
        (x for st in screen["osm"] for x in st["features"] if x["kind"] == "ski"),
        key=lambda x: x["distance_m"],
    )
    assert screen["nearest_mapped"]["distance_m"] > 5
    assert review["county"]["plats"]["intersections"] == 0
    assert all(not x["exact_name_hit"] for x in screen["osm"])


def test_flags_and_checks():
    flags = screen["flags"]
    old = b.read(b.DOC / "lot-flags/lots.json")["lots"][b.LOT]
    assert all(old[k] == v for k, v in flags.items())
    assert flags["built_on"] == "none" and flags["high_assessed_value"] is False
    assert valuation(10000000, 1, 1)["high_assessed_value"]
    assert b.decision(None, None, None, None, screen["missing"]) == screen["outcome"]
    checks = review["rule7"]
    assert set(checks) == {"title", "owner_type", "winter", "sale", "conservation"}
    assert all(v["check"] == "checked" for v in checks.values())
    assert all(
        v["status"] == "strip" and 0 < v["max_depth_m"] <= 5
        for v in checks["title"]["state_boundary"].values()
    )
    assert checks["winter"]["crossing_count"] == 44
    assert checks["winter"]["unknown_m"] == checks["winter"]["total_m"]
    assert (
        checks["sale"]["radius_m"] == 250
        and checks["sale"]["availability"] == "unknown"
    )
    old = b.read(b.DOC / "top5-dd" / (b.KEY + ".json"))
    assert len(review["rule9"]["km"]) == 7 and review["rule9"]["km"] == old["travel_km"]
    assert [round(v, 7) for v in review["rule9"]["centroid_lon_lat"]] == old["origin"]


def test_packet_and_scope():
    packet = (b.DOC / "top5-pair/bonner.md").read_text()
    assert "draft only · unsent" in packet
    rows = [x.split(" | ") for x in packet.splitlines() if x.startswith("| ")][1:]
    assert len(rows) == len({r[2] for r in rows}) == len({r[3] for r in rows}) == 7
    assert "acquisition-deed" in packet
    raw = (b.OUT / "review.json").read_bytes()
    assert not re.search(
        rb'"(?:owner[0-9]*|name|address|mailing|holder|grantee|email|phone|registry_id|token)"\s*:|[\w.-]+@[\w.-]+',
        raw,
        re.IGNORECASE,
    )
    assert not {"tier", "claims", "score"} & review.keys()
    assert (
        hashlib.sha256(raw).hexdigest()
        == "a347445ec1ef29c8a57abd56eaaacc6b68762990173aca27449bbfff903b7263"
    )
