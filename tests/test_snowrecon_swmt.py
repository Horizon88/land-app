"""Offline checks for the southwest Montana deck and its acquisition boundary."""

import json
from pathlib import Path
import shutil
import sys
from unittest.mock import patch

import numpy as np
import pytest
import shapely as sh

from scripts.check_snowrecon_privacy import check_us_metrics, check_swmt as check_privacy

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_swmt as mt
    from check_snowrecon_polygons import check_swmt as check_outlines


def test_relief_components_and_null_floor():
    z = np.array([[1900, 1950, 2149, 1800, 1950, 2150]], float)
    assert mt.relief_mask(z, dict(floor_m=2000, se_m=50)).tolist() == [
        [False, False, False, False, True, True]
    ]
    assert not mt.relief_mask(z, dict(floor_m=2500, se_m=50)).any()
    assert mt.relief_mask(z, dict(floor_m=None, se_m=None)).all()
    assert not mt.relief_mask(np.array([[1000, 1149]]), dict(floor_m=None, se_m=None)).any()


def test_assemblies():
    lots = {
        "a": sh.box(0, 0, 1000, 1000),
        "b": sh.box(1000, 0, 2000, 1000),
        "c": sh.box(2000, 0, 3000, 1000),
        "d": sh.box(-1, 0, 0, 19),
    }
    pairs = [g for g in mt.assemblies(lots) if len(g) > 1]
    assert pairs == [("a", "b"), ("b", "c")]
    lots = {k: sh.box(i * 10, 0, i * 10 + 10, 20) for i, k in enumerate("abc")}
    assert ("a", "b", "c") in mt.assemblies(lots)


def test_count_mismatch_refetch_and_fields(tmp_path, monkeypatch):
    monkeypatch.setattr(mt, "CACHE", tmp_path)
    calls = []

    def query(url, p):
        calls.append(p)
        if p.get("returnCountOnly"):
            return {"count": 1}
        assert set(p["outFields"].split(",")) == {"OBJECTID", "CountyName", "PropType", "PARCELID"}
        return {
            "features": [
                {
                    "properties": dict(
                        OBJECTID=1, CountyName="Granite", PropType="Vacant Land", PARCELID=None
                    )
                }
            ]
        }

    monkeypatch.setattr(mt, "query", query)
    args = ("test", (0, 0, 1, 1))
    mt.layer(*args)
    next(tmp_path.rglob("*.json")).write_text('{"count":1,"features":[]}')
    assert len(mt.layer(*args)) == 1 and len(calls) == 4


def load(name):
    return json.loads((mt.OUT / (name + ".json")).read_bytes())


def test_published_screen():
    index = load("index")
    report = load("report")
    assert not report["failed"] and set(report["windows"]) == set(mt.WINDOWS)
    assert report["windows"] == index["screened"]
    assert set(report["unique_cadastral_records_by_county"]) == set(mt.COUNTIES)
    assert report["possible_tiles"] == len(mt.WINDOWS) * 12
    assert report["totals"]["tiles"] <= report["possible_tiles"]
    assert sum(report["unique_cadastral_records_by_county"].values()) <= report["totals"]["queried"]
    found = {}
    for name in sorted(mt.WINDOWS):
        zone = load(name)
        assert zone["fit"] == mt.us.fitted(zone["fit"]["stations"])
        assert zone["stats"] == index["screened"][name]
        stats = zone["stats"]
        assert sum(stats.get(t, 0) for t in ("fail", "pass", "near", "unverified")) == stats.get(
            "routed", 0
        )
        geo = json.loads((mt.OUT / (name + ".geojson")).read_bytes())
        assert geo == dict(
            type="FeatureCollection",
            features=[
                dict(
                    type="Feature",
                    properties=dict(id=r["snowrecon_id"], tier=r["tier"]),
                    geometry=r["geometry"],
                )
                for r in zone["rows"]
            ],
        )
        for r in zone["rows"]:
            key = r["snowrecon_id"]
            if key not in found or mt.us.tier_order(r) > mt.us.tier_order(found[key]):
                found[key] = r
            assert r["floor_m"] == zone["fit"]["floor_m"]
            assert r["zone"] == name
    for key in report["suppressed_by_failure"]:
        del found[key]
    rows = index["rows"]
    assert report["published"] == {
        tier: sum(r["tier"] == tier for r in rows) for tier in ("pass", "near", "unverified")
    }
    assert rows == [
        dict(r, deck_rank=i)
        for i, r in enumerate(
            sorted(found.values(), key=lambda v: (mt.us.tier_order(v), -v["score"], v["snowrecon_id"])),
            1,
        )
    ]
    for r in rows:
        check_us_metrics(r)
        assert r["tier"] == r["calibration"]["tier"] in ("pass", "near", "unverified")
        assert r["binding_gate"] == r["calibration"]["binding_gate"]
        g = sh.geometry.shape(r["geometry"])
        assert g.is_valid and not g.is_empty
        p = mt.transform(mt.project, g)
        assert abs(p.area - r["m2"]) < 1
        assert p.centroid.distance(sh.Point(*mt.project(r["lon"], r["lat"]))) < 0.1
        assert "+" not in r["parcel"] or r["m2"] <= 2_000_000
        copy = json.loads(json.dumps(r))
        mt.west.rank(copy)
        assert copy == r


def test_boundary_sliver_tolerance():
    assert mt.overlap_limit(10000) == 1
    assert mt.overlap_limit(80000) == 4
    assert mt.overlap_limit(2_000_000) == 5


@pytest.mark.parametrize("tiers", [("pass", "near"), ("unverified", "near"), ("near", "unverified")])
def test_overlap_keeps_worse_tier(tmp_path, monkeypatch, tiers):
    monkeypatch.setattr(mt, "OUT", tmp_path)

    def result(tier):
        row = dict(snowrecon_id="alternative", score=1, tier=tier, calibration=dict(tier=tier))
        return dict(stats={}, rows=[row]), {}, set()

    results = {"a": result(tiers[0]), "b": result(tiers[1])}
    mt.publish(results, {}, [])
    assert load("index")["rows"][0]["tier"] == ("unverified" if "unverified" in tiers else "near")
    results["c"] = (dict(stats={}, rows=[]), {}, {"alternative"})
    mt.publish(results, {}, [])
    assert load("index")["rows"] == []
    assert load("report")["suppressed_by_failure"] == ["alternative"]


def test_repository_checks_cover_all_shards(tmp_path):
    folder = tmp_path / "swmt"
    shutil.copytree(mt.OUT, folder)
    check_privacy(folder)
    assert not check_outlines(folder)
    zone = load("index")["rows"][0]["zone"]
    data = load(zone)
    data["rows"][0]["parcel"] = "unexpected free text"
    (folder / (zone + ".json")).write_text(json.dumps(data))
    with pytest.raises(ValueError):
        check_privacy(folder)
    data["rows"][0]["lat"] += 0.01
    (folder / (zone + ".json")).write_text(json.dumps(data))
    assert check_outlines(folder) == 1
    shutil.copy(mt.OUT / (zone + ".json"), folder)
    (folder / (zone + ".geojson")).write_text('{"type":"FeatureCollection","features":[]}')
    assert check_outlines(folder) == 1
