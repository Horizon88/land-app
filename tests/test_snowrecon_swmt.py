"""Offline checks for the southwest Montana deck and its acquisition boundary."""

import json
from pathlib import Path
import re
import sys
from unittest.mock import patch

import numpy as np
import shapely as sh

from scripts.check_snowrecon_privacy import check_us_metrics

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_swmt as mt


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
            found.setdefault(r["snowrecon_id"], r)
            assert r["floor_m"] == zone["fit"]["floor_m"]
            assert r["zone"] == name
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


def test_no_personal_fields_or_free_text():
    allowed = set(mt.WINDOWS) | {
        "Feature",
        "FeatureCollection",
        "Polygon",
        "west-us",
        "pass",
        "near",
        "unverified",
        "D_star",
        "floor",
        "capacity",
        "intermediate",
    }

    def validate(item):
        if isinstance(item, dict):
            for value in item.values():
                validate(value)
        elif isinstance(item, list):
            for value in item:
                validate(value)
        elif isinstance(item, str):
            assert (
                item in allowed
                or re.fullmatch(
                    r"SWMT-[A-F0-9]{16}|\d{17}(?:\+\d{17})*|USS[0-9A-Z]{8}|\d+:[A-Z]{2}:SNTL|[a-f0-9]{64}",
                    item,
                )
                or (item.endswith(", MT") and set(item[:-4].split(", ")) <= set(mt.COUNTIES))
            ), item

    for file in mt.OUT.iterdir():
        text = file.read_text()
        assert not re.search(r"PropertyDetails|svc\.mt\.gov|owner|address|recipient|mailing", text, re.I)
        if file.suffix in (".json", ".geojson"):
            assert not re.search(r"https?://", text)
            validate(json.loads(text))
