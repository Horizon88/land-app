import csv
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    import snowrecon_honshu_disposals as d
    import check_snowrecon_privacy as privacy


def test_funnel():
    privacy.check_disposals()
    data = d.read(d.inputs.HONSHU_DISPOSALS)
    sources = d.read(d.SOURCES)
    assert len(sources["coverage"]) == 39
    assert {r["source_sha256"] for r in data["registers"]} == {x["sha256"] for x in d.assets()}
    entries = [lot for r in data["registers"] for lot in r["entries"]]
    assert len(entries) == data["funnel"]["lots"]
    assert all("reason" in x and "key" not in x for x in entries if x["match"] != "public")
    assert d.Counter(x["match"] for x in entries) == data["funnel"]["match"]
    groups = data["rows"]
    keys = [k for r in groups for k in r["lot_keys"]]
    assert len(keys) == len(set(keys)) == 355
    assert set(keys) == {x["key"] for x in entries if x["match"] == "public"}
    assert d.Counter(r["first_stop"] for r in groups) == data["funnel"]["first_stop"]
    for r in groups:
        assert r["registry"]["status"] == "hold" and r["tier"] == "municipal_asset_hold"
        assert r["terrain"]["tier"] == "fail"
        assert all(f"snow_g02_{edition}_v{version}" in r for edition in (12, 22) for version in (1, 2))
        assert "snow_regional_g02_22" in r
    assert len(list(csv.DictReader(d.PACKET.open()))) == 20


@pytest.mark.parametrize("field", ["seller_name", "owner", "住所", "電話", "email"])
def test_private_keys_and_values(tmp_path, field):
    path = tmp_path / d.inputs.HONSHU_DISPOSALS
    path.parent.mkdir()
    for item in (d.SOURCES, d.PACKET):
        (tmp_path / item).parent.mkdir(exist_ok=True)
        (tmp_path / item).write_bytes(item.read_bytes())
    path.write_bytes(Path(d.inputs.HONSHU_DISPOSALS).read_bytes())
    privacy.check_disposals(tmp_path)
    for pair in ({field: "REDACTED"}, {"所在": field}, {"所在": "test@example.invalid"}):
        obj = d.read(d.inputs.HONSHU_DISPOSALS)
        obj["registers"][0]["entries"][0].update(pair)
        path.write_text(json.dumps(obj, ensure_ascii=False))
        with pytest.raises(ValueError, match="disposal"):
            privacy.check_disposals(tmp_path)


def test_whole_label():
    assert d.parse("大字木谷８９０－１") == ("木谷", "890-1")
    assert d.parse("木谷890-1ほか") is None
    assert d.parse("木谷890番の一部") is None


def test_holds_and_snow():
    row = dict(land_stop=None, low=[0, 0], dem="DEM1A", relief_m=145, return_m=150,
               robustness=dict(median_m=150, p25_m=140, max_steep_m=0), road_m=20,
               snow_v2="pass", snow_g02_22_v2="pass", snow_regional_g02_22="marginal")
    d.adjudicate(row)
    assert row["terrain"]["tier"] == "unverified"
    row["snow_regional_g02_22"] = "pass"
    d.adjudicate(row)
    assert row["terrain"]["tier"] == "discretion"
    assert row["tier"] == "municipal_asset_hold"
    row["return_m"] = 120
    d.adjudicate(row)
    assert row["terrain"]["tier"] == "fail"


@pytest.mark.parametrize(
    "changes,tier,gap",
    [
        ({}, "discretion", "5"),
        ({"return_m": 144.99}, "fail", None),
        ({"relief_m": 144}, "fail", None),
        ({"median_m": 144.999}, "fail", None),
        ({"p25_m": 134.999}, "fail", None),
        ({"return_m": 149, "p25_m": 135.25}, "discretion", "4.75"),
        ({"road_m": 1001}, "fail", None),
        ({"land_stop": "farm"}, "fail", None),
        ({"max_steep_m": 100}, "fail", None),
        ({"dem": "DEM5A"}, "fail", None),
        ({"return_m": None}, "fail", None),
        ({"snow_g02_22_v2": None}, "unverified", "5"),
        ({"snow_v2": "fail"}, "fail", None),
        ({"snow_regional_g02_22": "marginal"}, "unverified", "5"),
    ],
)
def test_limiting_vertical(changes, tier, gap):
    row = dict(land_stop=None, low=[0, 0], dem="DEM1A", relief_m=148, return_m=145,
               robustness=dict(median_m=147, p25_m=137, max_steep_m=10), road_m=20,
               snow_v2="pass", snow_g02_22_v2="pass", snow_regional_g02_22="pass")
    for key, value in changes.items():
        target = row["robustness"] if key in row["robustness"] else row
        target[key] = value
    d.adjudicate(row)
    assert row["terrain"]["tier"] == tier
    assert row["terrain"]["shortfall_m"] == gap
    assert row["gates"]["G4"] is False and row["gates"]["G6"] is False
    assert row["tier"] == "municipal_asset_hold" and row["registry"]["status"] == "hold"
    if tier == "discretion":
        label = row["terrain"]["label"]
        assert label.startswith("p25 135.25 m" if changes else "connected return 145.00 m")
