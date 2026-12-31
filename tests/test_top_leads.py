import hashlib
import json
import re
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/snowrecon_us/top-leads"


def read(p):
    return json.loads(p.read_text())


inputs = read(OUT / "inputs.json")
cards = read(OUT / "cards.json")
sites = {k: read(OUT / (k + ".json")) for k in inputs}


def test_fields_and_verdict_scope():
    assert len(inputs) == 12 and set(inputs) == set(cards)
    assert sum(len(x["lots"]) for x in sites.values()) == 25
    assert Counter(x["after"] for x in inputs.values()) == {
        "lead_with_open_items": 7,
        "reportable_with_stated_unknowns": 5,
    }
    for k, v in inputs.items():
        assert set(v) == {
            "before",
            "after",
            "lots",
            "checks",
            "resort",
            "travel_km",
            "easement_pct",
        }
        assert v["before"] == "lead_with_open_items"
        assert v["resort"] in {
            "no resort or club evidence",
            "operating resort or private club land",
            "owner not checked",
            "pending (owned elsewhere)",
        }
        if v["resort"] == "operating resort or private club land":
            assert v["after"] == "reject"
        if v["resort"] == "owner not checked":
            assert v["after"] == "lead_with_open_items"
        assert set(v["lots"]) == set(sites[k]["lots"])
        assert v["checks"] == sites[k]["checks"]
        assert set(v["checks"]) == {
            "owner type",
            "conservation easements",
            "deed and exchange limits",
            "legal access",
            "winter road",
            "sale status",
        }
        assert v["checks"]["owner type"]["value"] in {
            "LLC or company",
            "ranch or agricultural entity",
            "unknown",
        }
        for name, c in v["checks"].items():
            assert (
                c["checked"] is True
                and c["sources"]
                and all(url.startswith("https://") for url in c["sources"])
            )
            if name != "owner type":
                assert c["value"] in {
                    "zero mapped overlap",
                    "mapped overlap",
                    "unknown",
                }
        assert sites[k]["listing"]["checked_on"] == "2026-12-30"
        assert sites[k]["listing"]["result"] == "no_listing_found_in_repo_sources"
        assert "tier" not in sites[k] and "score" not in sites[k]


def test_distances():
    data = read(ROOT / "docs/snowrecon_access.json")
    for k, r in sites.items():
        travel = r["travel_km"]
        assert travel == inputs[k]["travel_km"]
        assert travel == {
            n: data["plots"][k][2 * i + 1] / 10
            for n, i in zip(
                ("strip", "public", "airline", "major", "town", "city50k", "city100k"),
                (0, 1, 3, 5, 6, 9, 10),
            )
        }
        assert all(x > 0 for x in travel.values())


def test_mapped_road_is_not_a_right():
    for k, r in sites.items():
        a = r["access"]
        assert a["legal"] in {"depends_on_unverified_row", "no_public_access_found"}
        assert (
            r["checks"]["legal access"]["value"] == "unknown"
            and a["winter"] == "unknown"
        )
        segments = read(ROOT / a["source"])["winter_road_evidence"]["segments"]
        assert abs(sum(c["length_m"] for c in a["crossings"]) - a["total_m"]) < 0.01
        for i, s in enumerate(segments):
            pieces = [x for x in a["crossings"] if x["segment"] == i]
            assert abs(sum(x["length_m"] for x in pieces) - s["length_m"]) < 0.001
            assert all(x["winter"] == s["winter"] for x in pieces)
        for c in a["crossings"]:
            assert c["land"] in {"USFS", "BLM", "unknown", "private", "state"}
            assert c["rights"] in {"not_queryable", "no_record_found"}
            if c["cases"]:
                assert c["rights"] == "not_queryable"
            assert all(re.fullmatch("[A-Z]{4}[0-9]+", x) for x in c["cases"])
            assert all(re.fullmatch(r"(?=.*\d)[A-Z0-9-]{3,40}", x) for x in c["lots"])
        draft = (
            ROOT / "docs/snowrecon_records_requests" / r["county_packet"]
        ).read_text()
        assert k in draft and "unsent" in draft.lower()


def test_measurements_and_missing_sources():
    source = read(ROOT / "data/snowrecon_us_benewah_title.json")["lots"]
    for k, r in sites.items():
        layers = r["easements"]
        assert set(layers) == {"state", "nced", "pad"}
        assert r["easement_pct"] == max(
            x["pct"] for x in layers.values() if x["pct"] is not None
        )
        for layer in layers.values():
            assert set(layer.get("holder_class", [])) <= {
                "unknown",
                "NGO",
                "FED",
                "PVT",
                "TRIB",
                "JNT",
                "STAT",
                "LOC",
            }
            if layer["pct"] is None:
                assert layer["status"] != "checked"
        if r["easement_pct"]:
            assert str(r["easement_pct"]) in cards[k]["lines"][1]
            assert cards[k]["overlap"]
        for lot, p in r["lots"].items():
            assert (
                p["survey"]
                and p["deed"] == "not_available_public"
                and p["recorder"].startswith("https://")
            )
            assert set(p["exchange"]) == {"acquisitions", "sales", "forest_exchange"}
            assert p["patent_terms"] == p["exchange_terms"] == "unknown"
            share = source[lot]["subsurface"]["sources"]["estate"].get("share")
            assert p["mineral_share"] == share
            assert p["mineral_pct"] == (None if share is None else 100 * share)
            if share is not None:
                assert str(100 * share) + "%" in cards[k]["lines"][2]


def test_no_personal_fields():
    for file in OUT.glob("*.json"):
        assert not re.search(
            r'(?i)"(?:owner_?name|holder|holder_name|grantee|address|email|phone|contact|owner_full|registry_id|owner_id)"\s*:|[\w.]+@[\w.]+|\b\d+ [\w ]+ (?:street|road|avenue)\b',
            file.read_text(),
        )


def test_reviewed_evidence_only():
    # Pin the complete public payload, including links, free text and geometry.
    digest = hashlib.sha256()
    for path in sorted(OUT.glob("*.json")):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    assert digest.hexdigest() == "16ffc651765c0609b9fce2f24072ebc15d5325cc18b62ae471dd4833493a3cf7"


def test_easement_caption_matches_overlay():
    cards = read(OUT / "cards.json")
    for key, source, name in [
        ("FSE-40-MT-9E932E6F128AC778", "state", "Montana Conservation Easements"),
        ("UT-SUMMIT-PP-59--PP-67-A-X", "state", "Utah Conservation Easements (UGRC)"),
        ("FSE-6-MT-13EA6937E34E8E9D", "pad", "PAD-US 4.0"),
    ]:
        layer = read(OUT / (key + ".json"))["easements"][source]
        caption = cards[key]["lines"][1]
        assert cards[key]["overlap"] == [layer["geometry"]]
        assert name in caption and f"{layer['pct']}%" in caption
        assert ("likely restricts development" in caption) == (layer["pct"] >= 80)
