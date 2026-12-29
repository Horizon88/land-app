import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_clearwater as c
    import snowrecon_clearwater_mt as backup
    from check_snowrecon_privacy import check_swan


def load(name):
    return json.loads((c.OUT / (name + ".json")).read_bytes())


def test_r0_windows_and_guard(monkeypatch):
    fits = load("fits")
    assert list(fits) == list(c.footprints())
    assert [(r["n"], round(r["r2"], 2), round(r["floor_m"]), round(r["se_m"])) for r in fits.values()] == [
        (9, 0.98, 1278, 25),
        (8, 0.98, 1274, 28),
        (8, 0.96, 1296, 31),
        (6, 0.97, 1261, 40),
        (7, 0.95, 1301, 34),
    ]
    monkeypatch.setitem(c.WINDOWS, "collision", c.WINDOWS["pierce"])
    with pytest.raises(ValueError, match="Overlapping"):
        c.footprints()


@pytest.mark.parametrize(
    "county,fields", [("Clearwater", "PARCEL_ID,ACRES,ClassCd,PropClsDes"), ("Latah", "PARCEL_ID")]
)
def test_idaho_allowlist_and_page_count(tmp_path, monkeypatch, county, fields):
    monkeypatch.setattr(c, "CACHE", tmp_path)

    def query(url, args):
        if args.get("returnCountOnly"):
            assert "outFields" not in args
            return {"count": 1}
        assert args["outFields"] == fields
        return {"features": [dict(properties=dict.fromkeys(fields.split(",")), geometry=None)]}

    monkeypatch.setattr(c.mt, "query", query)
    assert len(c.parcels("elk-river", county)) == 1
    path = next(tmp_path.glob("*.json"))
    data = json.loads(path.read_bytes())
    c.mt.save(path, dict(data, count=2))
    with pytest.raises(ValueError, match="parity"):
        c.parcels("elk-river", county)
    data["features"][0]["properties"]["extra"] = None
    c.mt.save(path, data)
    with pytest.raises(ValueError, match="fields"):
        c.parcels("elk-river", county)


def test_masked_dnrc_query(tmp_path, monkeypatch):
    monkeypatch.setattr(backup, "WORK", tmp_path)
    mask = load("mt-mask")["rows"][0]
    path = tmp_path / (str(mask["cell"]) + ".json")
    c.mt.save(path, mask)
    np.savez(path.with_suffix(".npz"), candidate=np.array([[True, False], [False, False]]))
    fields = "PARCELID,COUNTYCD,GISAcres,PropType,ForestAcres,GrazingAcres"

    def query(params):
        if "objectIds" in params:
            assert params["outFields"] == fields and params["objectIds"] == "1"
            return {"features": [dict(properties=dict.fromkeys(fields.split(",")), geometry=None)]}
        assert params["geometryType"] == "esriGeometryPolygon" and "outFields" not in params
        assert len(json.loads(params["geometry"])["rings"]) == 1
        return {"count": 1} if "returnCountOnly" in params else {"objectIds": [1]}

    monkeypatch.setattr(backup, "query", query)
    backup.acquire(path)
    assert json.loads((tmp_path / ("dnrc-" + path.name)).read_bytes())["counts"] == [1]


def test_screening_funnel_and_exact_decisions():
    check_swan(c.OUT, clearwater=True)
    rows = load("index")["rows"]
    c.check_geometry(rows)
    report = load("report")
    assert len(load("mt-fits")["rows"]) == 255
    assert sum(r["floor_m"] is not None for r in load("mt-fits")["rows"]) == 89
    assert len(load("mt-mask")["rows"]) == 63
    assert report["sites"] == c.swan.pass_sites(rows)
    assert report["passes"] == 17 and report["distinct_pass_sites"] == 16
    for name, stats in report["windows"].items():
        cards = [r for r in rows if r["zone"] == name]
        assert stats["passes"] == sum(r["passed"] for r in cards)
        assert stats["distinct_pass_sites"] == len(c.swan.pass_sites(cards))
        assert stats["screened"] == stats["public"] + stats["tribal"] + stats["private"] + stats.get(
            "ambiguous", 0
        )
        assert stats["routed"] == sum(stats[k] for k in c.swan.TIERS)
        assert stats["singles"] + stats["assemblies"] == sum(
            stats[k] for k in ("invalid", "road_reject", "relief_reject", "routed")
        )
        assert sum(v for k, v in stats.items() if k.startswith("binding_")) == stats["routed"] - stats["pass"]
    for r in rows:
        if r["tier"] == "discretion":
            assert not r["passed"]
            assert r["calibration"]["shortfall"]["value"] == r["return_15_25_m"]
            assert -c.us.CFG["discretion_margin_m"] <= r["calibration"]["shortfall"]["margin"] < 0
