"""Offline controls for the scored layout and unsent county packets."""
import hashlib
from pathlib import Path
import re
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_top5_pair as p

pair = p.read(p.OUT / "pair.json")
cards = p.read(p.OUT / "cards.json")


def test_replay_scope():
    assert p.RANK["version"] == 2 and p.SHA == pair["owner"]["revision"]
    assert p.RANK["ranking"] == p.prev.PINS["ranking"]
    assert p.RANK["ranking"][2] == [p.SINGLE, 64.5]
    assert (p.RANK["pair"]["rank"], p.RANK["pair"]["score"]) == (23, 57.8)
    assert [s["score"] for s in p.RANK["sites"]] == [67.9, 67.2, 63.8, 62.6, 61.6]
    assert p.PAIR not in {s["id"] for s in p.RANK["sites"]}
    assert set(cards) == {r["id"] for r in p.prev.ROWS} | {p.PAIR, p.EXTRA["id"]}


def test_no_layout_inheritance():
    prior = p.read(p.prev.OUT / (p.SINGLE + ".json"))
    assert p.reuse(p.LOTS[1], prior["lots"], pair["lots"]) == pair["lots"][p.LOTS[1]]
    with pytest.raises(ValueError):
        p.reuse(p.LOTS[0], prior["lots"], pair["lots"])
    assert pair["origin"] != prior["origin"]
    assert pair["travel_km"] == p.top.travel(p.read(Path("docs/snowrecon_access.json")), p.PAIR)
    assert len(pair["travel_km"]) == 7
    assert pair["owner"]["owners_count"] == 1 and pair["owner"]["same_owner"]
    assert set(pair["lots"]) == set(p.LOTS) == set(pair["contacts"])
    assert pair["rule10"]["revision"] == p.prev.C
    assert pair["rule10"]["status"] == "owner not checked"
    assert pair["checks"].keys() == p.QUESTIONS.keys()
    assert all(x["checked"] and x["sources"] and x["value"] for x in pair["checks"].values())
    assert pair["coverage"]["label"] == "not_verifiable"
    assert pair["contacts"][p.LOTS[0]]["strip"]["max_depth_m"] == 0.045970886333955296
    assert pair["terrain"]["days"] == 9.229808698154741
    assert pair["sale"]["radius_m"] == 250
    a = pair["access"]
    assert abs(sum(x["length_m"] for x in a["crossings"]) / a["total_m"] - 1) < .01
    assert a["total_m"] == a["unknown_m"] == 12163.860670045195
    assert a["legal"] == "unknown" and "gis.blm.gov" in a["pending_retry"]
    assert all(x["rights"] == "not_queryable" for x in a["crossings"])


def test_duplicate_requests_merge():
    assert p.merge_requests([("winter road", "Where?", "prior"),
                             ("winter road", "  WHERE? ", "later")]) == [
        dict(item="winter road", question="Where?", replaces=["prior", "later"])
    ]


def test_one_packet_per_county():
    packets = {v["packet"] for v in cards.values()}
    assert {f.name for f in p.OUT.glob("*.md")} - {"README.md"} == packets
    assert len(packets) == 6
    for r in p.prev.ROWS + [dict(p.EXTRA, county="Broadwater")]:
        doc = (p.OUT / cards[r["id"]]["packet"]).read_text()
        assert doc == p.packet(r, pair) and "draft only · unsent" in doc
        assert all(lot in doc for lot in r["lots"])
        rows = [line.split(" | ") for line in doc.splitlines() if line.startswith("| ")][1:]
        assert {row[2] for row in rows} == set(p.QUESTIONS)
        assert len(rows) == len(set(row[3] for row in rows)) == 7
        assert all(row[1].startswith("S1") and row[4].strip(" |") for row in rows)
        for ref in re.findall(r"\]\(([^)]+)\)", doc):
            assert (p.OUT / ref).is_file()
    assert cards[p.PAIR]["packet"] == cards[p.SINGLE]["packet"]
    assert p.LOTS[0] in (p.OUT/"deschutes.md").read_text()


def test_redacted_payload():
    digest = hashlib.sha256()
    for f in sorted(p.OUT.iterdir()):
        if f.name == "README.md":
            continue
        raw = f.read_bytes()
        assert not re.search(rb'"[^"]*(?:name|address|holder|grantee|email|phone)"\s*:|[\w.-]+@[\w.-]+', raw, re.I)
        digest.update(raw)
    assert digest.hexdigest() == "37eaae08646e03106850d9d0cbead026fa16c98d19823cb8a792e9359cc523a3"
