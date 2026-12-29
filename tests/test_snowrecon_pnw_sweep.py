import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import check_pnw_sweep as checker
    import snowrecon_pnw_sweep as p
    from check_snowrecon_privacy import check_us_metrics

FIELDS = {
    "Union": "MapTaxlot,ORTaxlot",
    "Grant": "MapTaxlot",
    "Wallowa": "OBJECTID,Taxlot",
    "Baker": "MapTaxlot",
    "Harney": "MapTaxlot",
    "Deschutes": "TAXLOT",
    "Klamath": "MAPTAXLOT_",
    "Lake": "MapTaxlot",
    "Hood River": "MAPTAXLOT",
    "Wasco": "MapTaxlot",
    "Jefferson": "MapTaxlot",
    "Lane": "maptaxlot",
    "Linn": "PIN",
    "Marion": "TAXLOT",
    "Clackamas": "OBJECTID,TLNO",
    "WA": "OBJECTID,COUNTY_NM,ORIG_PARCEL_ID,LANDUSE_CD",
    "Umatilla": "map_tax",
    "Jackson": "MAPTAXLOT",
    "Josephine": "TAXLOT",
    "Multnomah": "ORTAXLOT",
}


def load(name):
    return json.loads((p.OUT / (name + ".json")).read_bytes())


@pytest.mark.parametrize("source", FIELDS)
def test_source(source):
    assert set(p.SOURCES) == set(FIELDS)
    assert p.SOURCES[source][1] == FIELDS[source]
    fields = dict.fromkeys(FIELDS[source].split(","))
    with pytest.raises(ValueError, match="Unexpected parcel fields"):
        p.identify(source, dict(fields, extra="unexpected"))


def test_county_codes(monkeypatch):
    monkeypatch.setattr(
        p, "counties", lambda: {k: (v, None) for k, v in checker.COUNTIES.items()}
    )
    assert p.county_code("33") == "53033"
    assert p.county_code("Walla Walla") == "53071"
    assert p.county_code("PendOreille") == "53051"
    assert p.county_code("ONF") is None


def test_reference_grid():
    rows = load("fits")["rows"]
    assert len(rows) == 418 and len(p.active(rows)) == 73
    by_point = {(r["lat"], r["lon"]): r for r in rows}
    for lat, lon, floor, se in [
        (44.88, -118, 1719, 30),
        (44.88, -118.4, 1770, 58),
        (44.88, -118.8, 1766, 46),
        (45.20, -118, 1726, 72),
        (45.2, -118.4, 1735, 80),
        (45.52, -118, 1607, 64),
        (42.64, -122.4, 1700, 40),
        (42.64, -122.8, 1700, 41),
        (42.32, -122.4, 1734, 47),
        (42.32, -122.8, 1745, 46),
        (42.96, -122.4, 1683, 74),
        (48.72, -120.8, 1073, 83),
        (48.72, -120.4, 1269, 100),
        (46.8, -122, 1206, 54),
        (47.12, -121.6, 1127, 55),
    ]:
        v = by_point[lat, lon]
        assert (round(v["floor_m"]), round(v["se_m"])) == (floor, se)


def test_complete_reconciled_sweep():
    checker.check(p.OUT, check_us_metrics)
    rows = load("index")["rows"]
    checker.check_geometry(rows)
    report = load("report")
    t = report["totals"]
    assert t["received"] == sum(
        t[k]
        for k in ["records", "duplicate", "extra_parts", "invalid_id", "bad_geometry"]
    )
    assert t["records"] == t["screened"] + t["ambiguous"] + t["outside"] + t["prior"]
    assert t["screened"] == t["private"] + t["public"] + t["tribal"] == 1670
    assert (
        t["singles"] + t["assemblies"]
        == t["road_reject"] + t["relief_reject"] + t["routed"]
    )
    assert sum(report["tiers"].values()) == t["routed"] == 259
    assert len(report["also_in"]) == t["prior"] == 6
    assert report["also_in"]["41001:08S38E03500"] == ["ORID-033"]
    assert "664" in report["union_note"] and "14 failed" in report["union_note"]
    assert (
        len(load("sources")["41019"]["cells"]) == 6 and t["source_gap_pixels"] == 13026
    )
    assert len(report["sites"]) == 10 and sum(r["passed"] for r in rows) == 11
    (hit,) = [r for r in rows if r["tier"] == "discretion"]
    assert hit["parcel"] == "0126089001" and not hit["passed"]
    assert hit["calibration"]["shortfall"] == {
        "gate": "intermediate",
        "value": 149.40883903180202,
        "threshold": 150,
        "margin": -0.59116096819798,
    }
