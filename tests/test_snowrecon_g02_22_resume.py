"""Boundary and lineage tests for the read-only current-normal resume."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import snowrecon_g02_22_resume as r
from check_snowrecon_g02_22_resume import source_rows


def test_only_limit_and_exact_coverage():
    for group in r.GROUPS:
        towns = r.scope(group)
        rows = [dict(t["trials"][i], town=n, index=i) for n,t in towns.items() for i in r.limits(t).values()]
        assert rows and all(x["gate"] == "limit" for x in rows)
        source_rows(rows, towns)
        with pytest.raises(ValueError, match="missing"):
            source_rows(rows[:-1], towns)
        with pytest.raises(ValueError, match="duplicate"):
            source_rows(rows + rows[:1], towns)
        with pytest.raises(ValueError, match="mismatch"):
            source_rows([dict(rows[0], outline=""), *rows[1:]], towns)


def test_budget_and_remaining_work():
    for group, (slots, tiles) in r.CAPS.items():
        expected = (80, 1000) if group == "niseko-registry" else (120, 1500)
        assert expected == (slots, tiles)
        budget = r.c.Budget(components=slots, tiles=tiles)
        assert budget.reserve(set(range(tiles)), slots)
        assert not budget.reserve(set())
        assert not budget.reserve({tiles}, 0)
        assert budget.used == slots and len(budget.keys) == tiles
    rows = [dict(gate="limit"), dict(gate="floor", coverage_ratio=1), dict(gate="coverage",coverage_ratio=.5)]
    f = r.funnel(rows)
    assert (f["records"], f["measured"], f["full"], f["limit"]) == (3,2,1,1)


def test_priority_and_rank():
    item = dict(priority_cm=1, km={"base":2}, coarse_m=1, outline="a", stage="bst")
    for change in (dict(priority_cm=2), dict(km={"base":1}), dict(coarse_m=2)):
        assert r.priority(dict(item, **change)) < r.priority(item)
    assert r.priority(dict(item, priority_cm=None)) > r.priority(item)
    site = dict(needs=["mesh_src=G02-22"], snow_robust=False, view_targets=[],
                cat_km_per_100m=2, road_m=2, steep=2, fingerprint="a")
    assert r.rank_key(dict(site, snow_robust=True)) < r.rank_key(dict(site, view_targets=["target"]))
    assert r.rank_key(dict(site, cat_km_per_100m=1)) < r.rank_key(dict(site, road_m=1))
    assert r.rank_key(site) < r.rank_key(dict(site, needs=site["needs"]+["discretion"], snow_robust=True))


def test_minimal_needs():
    assert r.needs(True, True, None, False) == ["mesh_src=G02-22"]
    assert r.needs(True, True, True, False) == ["mesh_src=G02-22", "discretion"]
    for natural, fits, registry in [(False, True, False), (True, False, False), (True, True, True)]:
        with pytest.raises(ValueError, match="discretion"):
            r.needs(natural, fits, True, registry)


def test_exception_requires_every_other_gate():
    metrics = dict(return_msr=dict(median=146, p25=135), relief_1a=150)
    _, miss = r.exception(metrics)
    assert r.classification(metrics, "pass", True, True, miss, False) == "discretion"
    for floor in (None, "marginal", "unknown"):
        assert r.classification(metrics, floor, True, True, miss, False) == "unverified"
    assert r.classification(metrics, "fail", True, True, miss, False) is None
    for natural, fits, registry in [(False, True, False), (True, False, False), (True, True, True)]:
        assert r.classification(metrics, "pass", natural, fits, miss, registry) is None


def test_separate_counts_and_packet_stamp():
    data = r.inputs.cached_payload(r.inputs.RESUME)
    assert r.inputs.RESUME_PACKET in json.loads(r.REPORT.read_bytes())["_inputs"]
    trims = data["groups"]["otaru"]["towns"]["小樽市"]["expansions"]
    assert trims["discretion"] == trims["finds"] == 1
    assert trims["gates"]["passed"] == trims["gates"]["discretion"] == 1


def test_discretion():
    def check(median, p25=135):
        return r.exception(dict(return_msr=dict(median=median, p25=p25), relief_1a=150))
    assert check(145)[1]["shortfall_m"] == "5"
    assert check(149.999)[1]["shortfall_m"] == "0.001"
    assert check(144.99) is None
    assert check(145,134) is None
    assert check(150) is None
    assert check(150,130)[1]["metric"] == "Return p25"


def test_dedup_and_policy():
    search = r.Resume({}, "otaru")
    assert r.exclusions() <= search.used
    for row in r.inputs.cached_payload(r.inputs.BATCH)["plots"].values():
        assert r.bst.parcel_keys(row["municipality"], r.inputs.parcel_refs(row)) <= search.used
    with pytest.raises(TypeError):
        json.dumps(search.policy)
    with pytest.raises(TypeError):
        r.inputs.encode_policy(search.policy)
    assert r.inputs.policy()["mesh_src"] == "G02-12"
    with pytest.raises(ValueError):
        r.inputs.ready({}, search.policy)


def test_published_gate_decisions_and_lookup_rows():
    import csv
    from collections import Counter
    from decimal import Decimal
    data = json.loads(r.REPORT.read_bytes())
    sites = data["sites"]
    counts = Counter()
    for s in sites:
        assert s["audit"]["status"] in r.inputs.PASSING
        assert s["snow"]["G02-22"]["verdict"] == "pass"
        assert s["snow_robust"] == (s["snow"]["G02-12"]["verdict"] == "pass")
        assert s["road_m"] <= 1000 and s["steep"] < r.inputs.STEEP_LIMIT
        assert s["cat_max_deg"] <= 25 and s["share_le25"] == 1
        assert ("verify-doyu" in s["needs"]) == (s["town"] in r.GROUPS["niseko-registry"])
        assert ("tbar_flag" in s["needs"]) == s["flag"]
        assert ("return_graded" in s["needs"]) == (not s["natural"])
        if s["miss"]:
            assert s["tier"] == "discretion" and s["needs"] == ["mesh_src=G02-22", "discretion"]
            m = s["miss"]
            assert 0 < Decimal(m["cutoff_m"]) - Decimal(m["measured_m"]) == Decimal(
                m["shortfall_m"]) <= r.discretion.MARGIN
        else:
            scenario = dict(fixed=True, natural=r.inputs.natural_pass(s), fits=not s["flag"],
                            town=s["town"], graded=s["graded"], v1=True, v2=True)
            expected = ["mesh_src=G02-22", *r.preview.needs(scenario)]
            if s["lane"] == "verify-doyu":
                expected.append("verify-doyu")
            assert s["needs"] == expected
            assert s["tier"] == "conditional"
        for p in s["map"]["parcels"]:
            assert set(p) == {"所在", "地番", "geometry", "area_m2"}
            counts[s["town"],p["所在"],p["地番"]] += 1
    assert all(n == 1 for n in counts.values())
    with r.PACKET.open() as f:
        assert Counter((p["town"],p["所在"],p["地番"]) for p in csv.DictReader(f)) == counts
