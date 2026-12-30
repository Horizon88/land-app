"""No live queries. Check the published capability metadata and ledger replay."""

import hashlib
import json
import re
import sys
from pathlib import Path
from unittest.mock import patch
from collections import Counter

import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_or_blocks_lidar as w

bundle = w.read(w.OUT)
sources = w.read(w.OR / "sources.json")
(card,) = w.read(w.OR / "layouts.json")["rows"]


def test_capabilities_and_zero_private_values():
    assert set(sources) == {n.replace("_", " ") for n in w.COUNTIES}
    assert {c for c, a in sources.items() if a["owner_field"]} == {
        "Harney",
        "Jefferson",
        "Hood River",
        "Lake",
        "Lane",
        "Marion",
    }
    assert {c: a["seed_count"] for c, a in sources.items() if a["seed_count"]} == {
        "Baker": 1,
        "Deschutes": 6,
    }
    for a in sources.values():
        assert a["field_count"] and a["url"].startswith("https://") and a["query"] == "f=json"
        assert a["owner_field"] == bool(a["comparison_fields"])
        assert not (a["owner_field"] and a["seed_count"])
    # Any unsolicited private column must be rejected before the parcel response can reach disk.
    marker = "sentinel-private-comparison"

    def response(url, **kwargs):
        if kwargs.get("returnIdsOnly"):
            return {"objectIds": [1]}
        assert kwargs["outFields"] == "TAXLOT"
        return {"features": [{"properties": {"TAXLOT": card["parcel"], "OWNER": marker}}]}

    with patch.object(w.ob, "request", response), pytest.raises(RuntimeError, match="unexpected fields"):
        w.get_geometry("OR", card)
    for file in [w.OUT, *w.DIR.glob("*.json"), *w.OR.glob("*.json")]:
        text = file.read_text()
        assert marker not in text
        assert not re.search(
            r'"(owner|ownername|ownerline[123]|situs|mailaddr|reference_owner_name)"\s*:', text, re.I
        )


def test_uncapped_sweet_grass_and_order():
    ob = w.ob.ob
    geom = {
        i: w.ob.transform(ob.mt.project, sh.geometry.shape(g))
        for i, g in ob.load(ob.OUT)["benchmark_parcels"].items()
    }
    benchmark = ("40111708101010000", "40111705101010000", "40111707101010000")
    assert min(geom[k].area for k in benchmark) > 2000000
    combos = list(ob.groups(ob.edges(geom), {benchmark[0]}))
    assert tuple(sorted(benchmark)) in combos
    sizes = list(map(len, combos))
    assert sizes == sorted(sizes) and max(sizes) <= 5
    assert json.loads(json.dumps(w.blocks(sources))) == bundle["blocks"]
    assert {c["basis"] for c in bundle["blocks"]} == {"contiguity"}
    assert (
        Counter(x["tier"] for x in w.ledger("OR")["layouts"]) == w.read(w.OR / "report.json")["tiers_10m"]
    )


def test_lidar_regression_and_card():
    ref = w.read(w.west.OUT)
    proof = ref["replay"]
    row = next(a for a in ref["rows"] if a["id"] == proof["id"])
    fields = {k: row["metrics"][k] for k in proof["fields"]}
    assert (
        hashlib.sha256(json.dumps(fields).encode()).hexdigest()
        == proof["sha256"]
        == "895222a0dd38d3270fa71384e623258d29d23182405deed4fa88505ec9dd9348"
    )
    r = w.layouts("OR")[w.key(card)]["result"]
    assert all(card[k] == v for k, v in r.items())
    assert card["return_m"] == 218.7374267578125 and card["vertical_m"] == 370.1478271484375
    assert card["tier"] == "pending_lidar" and not card["passed"]
    for k in ("cat_line", "descent"):
        assert sh.geometry.shape(card["geometry"]).buffer(1e-7).covers(sh.LineString(card[k]))


def test_no_new_decisions_or_duplicate_claims():
    rows = bundle["layouts"]
    assert set(rows) == set(w.layouts("OR")) and len(rows) == 49
    assert sum(bool(x["private_class_review"]) for x in rows.values()) == 48
    for uid, r in rows.items():
        source = w.layouts("OR")[uid]["result"]
        assert (r["published"], r["passed_at_source"]) == (source["tier"], source["passed"])
        assert r["reference"] == source["representative"] == w.key(card)
        assert r["proposed_tier_under_standing_rules"] != "pass"
        for lot, strip in (r["private_class_review"] or {}).items():
            assert lot in source["lots"] and strip["max_depth_m"] <= 5
            assert r["proposed_tier_under_standing_rules"] == "unverified"
    records = bundle["records"]
    assert Counter(r["state"] for r in records.values()) == {"OR": 1, "WA": 4, "UT": 3}
    assert len({r["prior_id"] for r in w.read(w.DIR / "retries.json")}) == 7
    claimed = set()
    for uid, r in records.items():
        assert r["claims"] and not r["lidar_pass"]
        assert r["lidar_check"]["status"] == "pending_retry" and r["lidar_check"]["reason"]
        assert r["dem"]["products"]
        assert all(t["cog"] for t in r["dem"]["tiles"])
        for ref in r["claims"]:
            assert set(ref["key"].split("+")).intersection(r["lots"])
            assert ref["key"] not in claimed
            claimed.add(ref["key"])
    assert w.read(w.DIR / "handoff_dd.json")["sites"] == []
    m = bundle["meter"]
    assert 0 < m["used"] <= m["limit"] == 2**31 and m["low"] > 5 * 2**30
