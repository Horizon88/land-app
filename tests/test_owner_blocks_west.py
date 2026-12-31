import gzip
import json
import os
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import pytest
import shapely as sh
from west_audit_snapshot import audit_read

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_owner_blocks_west as w


def ledger(state):
    return json.loads(gzip.decompress((w.OUT / state.lower() / "ledger.json.gz").read_bytes()))


def cards(state):
    return w.read(w.OUT / state.lower() / "layouts.json")["rows"]


def test_unchanged_sweet_grass_builder_no_size_cap():
    ob = w.ob
    raw = {
        k: w.transform(ob.mt.project, sh.geometry.shape(v))
        for k, v in ob.load(ob.OUT)["benchmark_parcels"].items()
    }
    base, north, west, *_ = ob.SWEET_IDS
    assert min(raw[i].area for i in (base, north, west)) > 2000000
    layouts = list(ob.groups(ob.edges(raw), {base}))
    assert tuple(sorted([base, north, west])) in layouts
    sizes = list(map(len, layouts))
    assert sizes == sorted(sizes)
    assert max(v["m2"] for v in cards("ID")) > 2000000


def test_regression():
    row = next(r["result"] for r in ledger("ID")["layouts"] if r["lots"] == ["RP57N03W030001A"])
    assert row["return_m"] == 261.6080322265625
    assert row["known_site_variant"] and row["lidar_class"] == "confirmed"


def test_no_lidar_no_pass():
    assert w.final(dict(snowrecon_id="missing", tier="pass"))[0]["tier"] == "pending_lidar"
    assert w.final(dict(snowrecon_id="OBW-AK-missing", tier="pass"))[0]["tier"] == "unverified"


def test_coverage():
    sources = w.read(w.OUT / "sources.json")
    assert all(s["checked"] for s in sources.values())
    assert all(sources[k]["allow_in_memory"] for k in ["ID", "WY"])
    assert all(not sources[k]["allow_in_memory"] for k in ["WA", "NV", "AK-KPB", "AK-MatSu"])
    assert sum(s["deck"] == "top_15" for state in w.ORDER for s in ledger(state)["seeds"]) == 15
    plan = w.read(w.OUT / "plan.json")
    assert plan["lidar_bytes"] <= 2**31 and plan["free_at_publish_bytes"] >= 5 * 2**30
    assert not cards("AK")
    assert sorted(x["snowrecon_id"] for x in w.read(w.OUT / "handoff_dd.json")["sites"]) == sorted(
        v["snowrecon_id"]
        for state in w.ORDER
        for v in cards(state)
        if not v["known_site_variant"] and v["lidar_class"].startswith("confirmed")
    )


@pytest.mark.parametrize("state", w.ORDER)
def test_verdicts(state):
    data = ledger(state)
    report = w.read(w.OUT / state.lower() / "report.json")
    known = {
        i for r in data["seeds"] if r["tier"] in ("pass", "discretion", "shadow_only") for i in r["ids"]
    }
    roots = {i for c in data["clusters"] for i in c["roots"]}
    assert all(set(r["ids"]) <= roots for r in data["seeds"])
    assert Counter(r["tier"] for r in data["layouts"]) == report["tiers_10m"]
    for d in data["layouts"]:
        assert 1 <= len(d["lots"]) <= 5
        if "result" not in d:
            continue
        r = d["result"]
        assert r["known_site_variant"] == bool(known.intersection(r["lots"]))
        if state in ["WA", "NV", "UT"]:
            assert r["block_basis"] == w.BASIS and r["same_owner"] is None
        assert r["passed"] == (r["tier"] == "pass")
        if r["passed"]:
            assert r["lidar_class"] in ("confirmed", "no_lidar")
            assert all(g["pass"] for g in r["gates"].values())
        if r["tier"] == "discretion":
            assert -5 <= r["shortfall"]["margin"] < 0
            assert all(
                g["pass"] for k, g in r["gates"].items() if k not in ("steep", r["shortfall"]["gate"])
            )
        if r["tier"] in ("pass", "discretion", "steep terrain review"):
            assert r["cat_clear"] and r["return_clear"]
            if not r["gates"]["steep"]["pass"]:
                assert not r["passed"]
    seen = set()
    for v in cards(state):
        assert not seen.intersection(v["lots"])
        seen.update(v["lots"])
        assert len(v["parcel_shapes"]) == len(v["lots"])
        assert all(v[k] in v["lots"] for k in ("upper_lot", "return_lot", "road_lot"))
        assert all(s["max_depth_m"] <= 5.000001 for s in v["strips"])


def test_private_value_guard(tmp_path, monkeypatch):
    monkeypatch.setattr(w, "OUT", tmp_path)
    (tmp_path / "ledger.json.gz").write_bytes(gzip.compress(b'{"text":"test-only sentinel"}'))
    with pytest.raises(ValueError, match="private"):
        w.privacy_scan({"test only sentinel"})


@pytest.mark.skipif(not os.getenv("OBW_LIVE"), reason="live parcel comparison only during builds")
def test_all_comparison_values_absent():
    w.live_privacy()


def test_existing_decisions_and_seed_coverage():
    published = {
        (r["deck"], r["id"]): r["tier"]
        for state in w.ORDER
        for r in ledger(state)["seeds"]
        if r["deck"] != "top_15"
    }
    # Compare seed decisions at the time of the audit.
    for deck in {f for f, _ in published}:
        for row in audit_read(w.ROOT / deck)["rows"]:
            key = (deck, row.get("snowrecon_id"))
            if key not in published:
                continue
            tier = (
                "shadow_only"
                if "/r2-shadow/" in deck
                else row.get("tier", row.get("calibration", {}).get("tier"))
            )
            assert tier == published.pop(key)
    assert not published


def test_unrounded_discretion_alternatives():
    triple = next(v for v in cards("ID") if v["snowrecon_id"] == "OBW-ID-D3FC52A63B4DA93F")
    single = next(x for x in triple["discretion_variants"] if x["parcel"] == "43N07E010200")
    assert single["value"] == 149.95263671875
    assert single["margin"] == single["value"] - 150


def test_pass_diligence_matches_parcels_and_ledger():
    leads = w.read(w.OUT / "handoff_dd.json")["sites"]
    passing = [s for s in leads if s["tier"] == "pass"]
    assert len(passing) == 1
    cards = w.read(w.DOC / "dd-new-leads.json")
    for site in passing:
        assert site["snowrecon_id"] in cards
        assert site["land_exchange_or_deed_limits"] == "unknown"
        assert site["sale_status"] == "no_listing_found" and site["availability"] == "unknown"
        assert site["easement_map"]["easement_pct"] == 0
        assert site["easement_map"]["recorded_rights"] == "unknown"
        expected = "company_or_llc" if site["area"].endswith("ID") else "unknown"
        assert site["owner_type"] == expected
        assert w.attach_pass_checks([dict(site)]) == [site]
        with pytest.raises(ValueError, match="does not match"):
            w.attach_pass_checks([dict(site, lots=[])])
