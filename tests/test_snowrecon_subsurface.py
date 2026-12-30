"""Frozen public mineral evidence, including partial coverage and PLSS edge cases."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_subsurface as sub

t = sub.t
cards = t.read(sub.CARDS)
docs = {k: t.read(t.DD / (k + ".title.json")) for k in cards}


def test_all_sites_and_only_allowed_changes():
    prior = {}
    seen = {}
    assert len(cards) == 145
    for site in sub.sites():
        key = site["id"]
        doc = docs[key]
        assert cards[key] == sub.line(doc)
        assert [x["lot"] for x in doc["subsurface"]] == site["lots"]
        for x in doc["subsurface"]:
            assert x == seen.setdefault(x["lot"], x)
        if "title_history" not in doc:
            assert set(doc) == {"subsurface"} and key.startswith(("FSE-291-ID-", "OBW-WA-"))
        else:
            old = json.loads(json.dumps(doc))
            old.pop("subsurface")
            old["title_history"].pop("plss_followup", None)
            prior[key] = old
    # #393 with the new report fields removed. No tier or existing evidence edits.
    assert len(seen) == 172
    assert (
        hashlib.sha256(json.dumps(prior, sort_keys=True).encode()).hexdigest()
        == "846ddfc22b7d3fc24ceccdc3ab0e0f318ec10b0446a1d2082a3670cd7827d891"
    )


def test_section_replay_and_exact_dominant_results():
    bylot = {}
    for doc in docs.values():
        h = doc.get("title_history", {})
        for lot in h.get("lots", []):
            if not lot["patents"].get("records"):
                continue
            r = h["plss_followup"][lot["lot"]]
            assert r == bylot.setdefault(lot["lot"], r)
            assert r["section"] == max(r["section_m2"], key=r["section_m2"].get)
            assert 0 < r["overlap_share"] <= 1
            # Replay the earlier intersection rule using newly derived section keys.
            divisions = [
                dict(
                    division_type="SN",
                    plssid=k[:15],
                    section=k[16:],
                    meridian=k[2:4],
                    township=k[4:9],
                    range=k[9:14],
                )
                for k in r["section_m2"]
            ]
            copy = dict(lot, legal=dict(divisions=divisions))
            sub.glo.enrich(copy)
            assert copy["patents"]["records"] == lot["patents"]["records"]
            assert r["dominant_matches_legacy"] == (r["section"] in r["legacy_matches"])
    assert len(bylot) == 31
    assert sum(bool(r["legacy_matches"]) for r in bylot.values()) == 29
    assert sum(r["dominant_matches_legacy"] for r in bylot.values()) == 16
    for lot, section, n in [
        ("49025805301010000", "MT200080S0060E0-05", 1),
        ("49034101301010000", "MT200070S0060E0-01", 2),
    ]:
        r = bylot[lot]
        assert r["status"] == "glo_matched" and r["section"] == section and r["overlap_share"] > 0.999
        assert len(r["records"]) == n and all(x["matching_rows_by_page_100"] for x in r["records"])


def test_public_fields_coverage_and_activity():
    rows = {x["lot"]: x for d in docs.values() for x in d["subsurface"]}
    assert Counter(x["verdict"] for x in rows.values()) == {
        "unknown": 84,
        "active_federal_activity": 14,
        "split_estate": 74,
    }
    assert Counter(x["mineral_reserved_to_US"] for x in rows.values()) == {
        "unknown": 141,
        "yes": 6,
        "no": 25,
    }
    text = json.dumps(
        [rows, cards, [x.get("title_history", {}).get("plss_followup") for x in docs.values()]]
    )
    assert not re.search(r"claimant|lessee|grantee|mailing|owner|cust_nm|customer|holder|@", text, re.I)
    for x in rows.values():
        assert set(x["sources"]) == set(sub.FED) | {"estate", "state"}
        for k, v in x["sources"].items():
            assert v["checked_on"] and v["url"].startswith("https://")
            if v["status"] != "checked":
                assert v["reason"] and k not in sub.FED
            elif k == "estate":
                assert 0 <= v["share"] <= 1
            else:
                assert v["radius_m"] == 1000
                for case in v["records"]:
                    assert set(case) == {
                        "serial",
                        "status",
                        "type",
                        "distance_m",
                        "overlaps_lot",
                        "effective_year",
                    }
                    assert case["status"] in ("Authorized", "Active") and re.fullmatch(
                        r"[A-Z]+\d+", case["serial"]
                    )
                    assert 0 <= case["distance_m"] <= 1000
                    if k == "oil_gas":
                        assert case["effective_year"]
    assert rows["25069419101010000"]["sources"]["mining"]["records"][0]["overlaps_lot"]
    assert 810 < rows["25069430101010000"]["sources"]["mining"]["records"][0]["distance_m"] < 811
