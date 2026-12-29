"""Check Colorado gates, geometry and public data independently of network access."""

from collections import Counter
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch

import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_colorado as co


@pytest.mark.parametrize(
    "value,tier", [(150, "pass"), (149, "discretion"), (145, "discretion"), (144.99, "fail")]
)
@pytest.mark.parametrize("field", ["return_15_25_m", "vert_above_floor_m", "drop"])
def test_discretion(value, tier, field):
    def classify(**kwargs):
        entry = dict(
            drop=160,
            vert_above_floor_m=160,
            ski_ac_above_floor=300,
            road_m=1000,
            steep_sustained=False,
            return_15_25_m=150,
            transport=True,
            se_m=100,
            models=co.us.capacity(300, 160),
        )
        entry[field] = value
        entry.update(kwargs)
        row = dict(drop=entry["drop"], calibration=co.us.evaluate(entry))
        co.classify(row)
        assert row["passed"] == (row["tier"] == "pass")
        return row["tier"]

    assert classify() == tier
    if tier == "discretion":
        assert classify(road_m=1001) == "fail"
        assert classify(models=co.us.capacity(None, None)) == "unverified"
        assert (
            classify(vert_above_floor_m=None, ski_ac_above_floor=None, models=co.us.capacity(None, None))
            == "unverified"
        )
        assert classify(return_15_25_m=149, drop=146) == "fail"


@pytest.mark.parametrize("supported, descent, tier", [
    (147, 150, "discretion"), (145, 150, "discretion"),
    (144.99, 150, "fail"), (147, 147, "fail"),
])
def test_relief_and_supported_vertical_are_one_miss(supported, descent, tier):
    entry = dict(drop=147, vert_above_floor_m=supported, ski_ac_above_floor=300, se_m=50,
                 road_m=20, steep_sustained=False, return_15_25_m=descent,
                 transport=True, models=co.us.capacity(300, supported))
    row = dict(drop=147, calibration=co.us.evaluate(entry))
    co.classify(row)
    assert row["tier"] == tier and row["passed"] is False
    assert row["binding_gate"] == "floor"
    if tier == "discretion":
        assert row["calibration"]["shortfall_m"] == 150 - supported


def test_count_and_field_allowlist(tmp_path, monkeypatch):
    monkeypatch.setattr(co, "CACHE", tmp_path)
    calls = []

    def query(url, req):
        calls.append(req)
        if "returnCountOnly" in req:
            return {"count": 1}
        return {"features": []}

    monkeypatch.setattr(co.mt, "query", query)
    for name in co.WINDOWS:
        with pytest.raises(ValueError, match="Incomplete"):
            co.parcels(name)
        assert calls[-1]["outFields"] == ",".join(co.SOURCES[co.COUNTY[name]][2:])
    for name in co.BACKUP:
        with pytest.raises(ValueError, match="Incomplete"):
            co.parcels(name)
        assert calls[-1]["outFields"] == "PARCELID,COUNTYCD,GISAcres,PropType,ForestAcres,GrazingAcres"
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("backup", [False, True])
def test_published(backup):
    prefix = "montana-" if backup else ""
    project = co.mt.project if backup else co.project
    report = json.loads((co.OUT / (prefix + "report.json")).read_bytes())
    data = json.loads((co.OUT / (prefix + "index.json")).read_bytes())
    rows = data["rows"]
    assert all(r["tier"] == "fail" for r in data["rejected"])
    assert all(r["tier"] != "fail" for r in rows)
    assert set(report["windows"]) == set(co.BACKUP if backup else co.WINDOWS)
    counts = Counter()
    for name, w in report["windows"].items():
        assert w["fit"] == co.us.fitted(w["fit"]["stations"])
        if backup:
            assert set(w["county"]) <= {c for c, _ in co.MT_CODES.values()}
        else:
            assert w["county"] == co.COUNTY[name]
        assert w["bounds"] == list(co.bounds(name))
        s = Counter(w["stats"])
        assert w["tribal_intersections"] == 0
        assert s["routed"] == sum(s[k] for k in (*co.TIERS, "fail"))
        assert s["candidates"] == sum(s[k] for k in ("relief_reject", "road_reject", "invalid", "routed"))
        counts.update(s)
    assert counts == Counter(report["totals"])
    assert report["published"] == {t: sum(r["tier"] == t for r in rows) for t in co.TIERS}
    rows = rows + data["rejected"]
    assert rows
    assert len(set(r["snowrecon_id"] for r in rows)) == len(rows)
    for r in rows:
        c = r["calibration"]
        assert c["floor_m"] == report["windows"][r["zone"]]["fit"]["floor_m"]
        assert r["tier"] == c["tier"] in (*co.TIERS, "fail")
        assert r["passed"] == (r["tier"] == "pass")
        if backup:
            assert r["area"].endswith(", MT")
            assert set(r["area"][:-4].split(", ")) <= set(report["windows"][r["zone"]]["county"])
        else:
            assert r["area"] == co.COUNTY[r["zone"]] + ", CO"
        assert r["neighbors"]["type"] == "MultiLineString"
        g = co.transform(project, co.sh.geometry.shape(r["geometry"]))
        assert g.is_valid and g.area > 0 and abs(g.area - r["m2"]) < 1
        assert g.centroid.distance(co.sh.Point(*project(r["lon"], r["lat"]))) < 0.1
        assert "+" not in r["parcel"] or r["m2"] <= 2_000_000
        copy = json.loads(json.dumps(r))
        copy["calibration"] = {
            k: v for k, v in c.items() if k not in ("tier", "binding_gate", "gates", "shortfall_m")
        }
        co.west.rank(copy)
        co.classify(copy)
        assert r == copy
        if r["tier"] in ("pass", "discretion"):
            assert c["floor_m"] is not None and c["gates"]["capacity"]["pass"]
            assert all(g["pass"] is not None for g in c["gates"].values())
            misses = {"floor" if k == "vertical" else k for k, g in c["gates"].items() if not g["pass"]}
            assert len(misses) == int(r["tier"] == "discretion")


def test_privacy():
    words = set(co.WINDOWS) | set(co.COUNTY.values()) | {v + ", CO" for v in co.COUNTY.values()}
    words.update(
        "west-us fail D_star Polygon MultiLineString floor steep vertical road intermediate transport capacity".split()
    )
    words.update(co.TIERS)
    words.update(co.BACKUP)
    counties = {c for c, _ in co.MT_CODES.values()}
    words.update(counties)

    def check(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                assert k in words or re.fullmatch(
                    r"[a-zA-Z0-9_]+|tl_2025_[0-9a-z_]+[.]zip|dem-[-.0-9]+[.]tif", k
                )
                check(v)
        elif isinstance(obj, list):
            for v in obj:
                check(v)
        elif isinstance(obj, str):
            assert (
                obj in words
                or (obj.endswith(", MT") and set(obj[:-4].split(", ")) <= counties)
                or re.fullmatch(
                    r"(?:CO|MT)-[A-F0-9]{16}|USS[A-Z0-9]{8}|[0-9]+:(?:CO|MT):SNTL|\d{17}(?:[+]\d{17})*|[a-f0-9]{64}|(?:[CN]\d{4}|\d{12}|\d{4}-\d{4}-\d{2}-\d{3})(?:[+](?:[CN]\d{4}|\d{12}|\d{4}-\d{4}-\d{2}-\d{3}))*",
                    obj,
                )
            ), obj

    for p in co.OUT.iterdir():
        assert not re.search(
            r"owner|mailing|situs|address|propertycard|recipient|@gmail|geocode=", p.read_text(), re.I
        )
        if p.suffix == ".json":
            check(json.loads(p.read_bytes()))
