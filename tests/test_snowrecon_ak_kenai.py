import re
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_ak_kenai as k


def test_source_scope():
    source = k.load(k.OUT / "sources.json")
    assert source["outFields"] == k.FIELDS == "PARCEL_ID,OWN_TYPE_1,USE_TYPE_1,ACREAGE"
    assert source["sma_fields"] == k.BLM_FIELDS == "ADMIN_AGENCY_CODE"
    assert source["all_rows"] == sum(source["classes"].values()) == 66557
    assert source["classes"] == k.REFERENCE
    assert all(0 < n <= k.REFERENCE[name] for name, n in source["masked"].items())
    assert sum(source["screened"].values()) == sum(source["masked"][c] for c in ("Private", "Native"))
    for layer in (k.KPB, k.SMA):
        with pytest.raises(ValueError, match="Fields"):
            k.request(layer, outFields="*")
    for p in [*k.OUT.glob("*.json"), k.SHARD]:
        assert not re.search(
            r'"(?:owner|mail|situs|legal|value_|attention|plat|subname|physical_address)(?!ship")[^"]*"\s*:',
            p.read_text(),
            re.I,
        )


def test_eligibility():
    for label in ("Native Allotment", None, "NO DATA", "State", "Borough", "Municipal", "Federal"):
        assert k.classify(label, set()) not in ("private", "native_corporation")
    assert k.classify("Native", set()) == "native_corporation"
    assert k.classify("Private", {"NTVPIC"}) == "native_corporation"
    for label in ("Native", "Private"):
        assert k.classify(label, {"NTVALL", "PVT"}) == "restricted"
        assert k.classify(label, {"UND"}) == "unknown"
        assert k.classify(label, {"USFS", "PVT"}) == "public_conflict"


def test_thresholds():
    data = dict(
        drop=180,
        vert_above_floor_m=175,
        ski_ac_above_floor=150,
        road_m=10,
        steep_sustained=False,
        transport=True,
        models={k.us.CFG["active"]: dict(days_without_refill=4)},
    )
    for ret, tier in [(150, "pass"), (149.83, "discretion"), (145, "discretion"), (144.999, "fail")]:
        m = dict(data, return_15_25_m=ret)
        outcome = k.decide(m, "validated")
        assert outcome == k.us.evaluate(m) and outcome["tier"] == tier
        assert k.decide(m, "not_validated")["tier"] == ("fail" if tier == "fail" else "unverified")
        if tier == "discretion":
            assert outcome["shortfall"]["value"] == ret
            assert k.decide(dict(m, vert_above_floor_m=149), "validated")["tier"] == "fail"
            assert (
                k.decide(dict(m, vert_above_floor_m=None, ski_ac_above_floor=None), "validated")["tier"]
                == "unverified"
            )


def test_connectivity():
    p = {str(i): sh.box(25 * i, 0, 25 * i + 25, 30) for i in range(10)}
    p["corner"] = sh.box(250, 30, 300, 60)
    net = k.graph(p)
    assert not net["corner"] and net["0"] == ["1"]
    assert k.asm.EDGE == 20 and k.asm.MAX_PARTS == 5 and k.directed.CAP == 8
    assert k.neighborhood("0", net) == list("01234567")
    assert max(map(len, k.asm.grow(("0",), p, lambda _: True, int))) == 5
    assert not list(k.asm.grow(("0",), p, lambda i: i != "1", int))


def test_kenai_totals():
    cells = k.load(k.OUT / "cells.json")["cells"]
    assert len(cells) == 43 and all(c["near"] == c["covered"] for c in cells)
    assert sum(c["relief150"] > 0 for c in cells) == 24
    dtm = k.load(k.OUT / "dtm.json")
    assert all("DSM" not in url.upper() for url in dtm["tiles"].values())
    assert len(dtm["blocks"]) == 60
    for b in dtm["blocks"].values():
        assert len(b["sha256"]) == 64
        if "source" in b:
            assert b["source"] == k.GAP_TILE and "_DTM_" in b["source"]
        else:
            assert b["ids"] and all(str(i) in dtm["tiles"] for i in b["ids"])
    report = k.load(k.OUT / "report.json")
    shard = k.load(k.SHARD)
    snow = k.load(k.OUT / "r0.json")
    rows = k.load(k.OUT / "evidence.json")
    assert report["thresholds_sha256"] == k.us.file_digest(k.ROOT / "scripts/snowrecon_us_gates.json")
    assert report["ak_validation"] == snow["verdict"]
    assert report["routed"] == len(rows) == sum(report["tiers"].values())
    assert report["screen"].get("dtm_gap", 0) == 0
    assert report["routed_by_mode"] == Counter(r["mode"] for r in rows)
    assert len({r["parcel"] for r in rows}) == len(rows)
    assert report["binding"] == Counter(r["binding_gate"] for r in rows if r["tier"] != "pass")
    assert report["published"] == len(shard["rows"])
    assert report["passes"] == sum(r["passed"] for r in shard["rows"])
    assert report["distinct_pass_sites"] == len(k.asm.sites(shard["rows"]))
    assert report["disk_bytes"]["peak"] <= k.MAX
    assert min(report["disk_bytes"][s] for s in ["before", "after"]) >= 5 * 2**30
    expected = set()
    for r in rows:
        assert set(r) == set(
            "parcel mode ownership drop return_15_25_m road_m usfs_shared_m floor_m vert_above_snowline_m capacity_days ski_ac_above_floor steep_sustained floor_stations tier binding_gate gates".split()
        )
        result = k.decide(
            dict(
                drop=r["drop"],
                return_15_25_m=r["return_15_25_m"],
                road_m=r["road_m"],
                steep_sustained=r["steep_sustained"],
                transport=r["gates"]["transport"],
                vert_above_floor_m=r["vert_above_snowline_m"],
                ski_ac_above_floor=r["ski_ac_above_floor"],
                models={k.us.CFG["active"]: dict(days_without_refill=r["capacity_days"])},
            ),
            snow["verdict"],
        )
        assert (r["tier"], r["binding_gate"]) == (result["tier"], result["binding_gate"])
        assert r["gates"] == {key: g["pass"] for key, g in result["gates"].items()}
        assert re.fullmatch(r"\d+(?: \+ \d+){0,7}", r["parcel"])
        assert r["ownership"] in ("private", "native_corporation")
        assert len(k.asm.members(r)) <= {"single": 1, "high_point": 5, "return_directed": 8}[r["mode"]]
        if r["tier"] in ("pass", "discretion"):
            assert snow["verdict"] == "validated"
        if r["tier"] in ("pass", "discretion", "unverified"):
            expected.add(r["parcel"])
    assert expected == {r["parcel"] for r in shard["rows"]}
    for r in shard["rows"]:
        assert r["passed"] == (r["tier"] == "pass")
        assert r["ak_validation"] == snow["verdict"]
        parts = [sh.geometry.shape(g) for g in r["parcels"]]
        assert all(g.is_valid and g.geom_type == "Polygon" for g in parts)
        assert len(parts) == len(k.asm.members(r))
        assert sh.union_all(parts).symmetric_difference(sh.geometry.shape(r["geometry"])).area < 1e-10
