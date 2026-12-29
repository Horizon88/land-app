import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_bigbelt as seam
    from check_snowrecon_privacy import check_swan


def load(name):
    return json.loads((seam.OUT / (name + ".json")).read_bytes())


def test_guards_and_fits(monkeypatch):
    areas = seam.footprints()
    fits = load("fits")
    assert list(fits) == list(areas)
    assert areas["bangtail"].bounds[0] > -110.83
    assert areas["centennial-mt-east"].bounds[2] < -111.59
    assert areas["centennial-mt-east"].bounds[3] < 44.79
    for name, area in areas.items():
        assert sh.Polygon(fits[name]["ring"]).equals(area)
        assert area.intersection(sh.box(*seam.wave.ZONES["North Bridger"][2])).area == 0
    assert [(f["n"], round(f["r2"], 2), round(f["floor_m"]), round(f["se_m"])) for f in fits.values()] == [
        (7, 0.82, 2050, 53),
        (6, 0.43, 2142, 119),
        (9, 0.54, 2129, 77),
        (6, 0.47, 2131, 115),
        (14, 0.44, 2124, 95),
    ]
    monkeypatch.setitem(seam.WINDOWS, "collision", (46.44, -110.85))
    with pytest.raises(ValueError, match="overlap"):
        seam.footprints()


def test_parcel_fields_and_count(tmp_path, monkeypatch):
    monkeypatch.setattr(seam, "CACHE", tmp_path)
    pages = []

    def query(url, args):
        assert url == seam.swan.DNRC
        assert args["geometryType"] == "esriGeometryPolygon"
        if args.get("returnCountOnly"):
            return {"count": 2}
        assert args["outFields"] == "PARCELID,GISAcres"
        pages.append(args["resultOffset"])
        return {"features": [dict(geometry=None, properties=dict(PARCELID=str(len(pages)), GISAcres=None))]}

    monkeypatch.setattr(seam.mt, "query", query)
    assert len(seam.parcels("bangtail")) == 2 and pages == [0, 2000]
    path = next(tmp_path.glob("*.json"))
    data = json.loads(path.read_bytes())
    data["count"] = 3
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="count"):
        seam.parcels("bangtail")
    data["count"] = 2
    data["features"][0]["properties"]["extra"] = None
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="fields"):
        seam.parcels("bangtail")


def test_publication():
    report, data = load("report"), load("index")
    assert report["fits"] == load("fits")
    total = seam.Counter()
    for window in report["windows"].values():
        total.update(window)
    assert dict(total) == report["totals"]
    assert data["routed"] == total["routed"]
    assert data["floor_rejects"] == total["bind_floor"]
    for stats in report["windows"].values():
        assert stats["screened"] == stats["private"] + stats["tribal"] + stats["public"]
        assert stats["private"] >= stats["above_floor"]
        assert stats["in_mask"] + stats["assemblies"] == sum(
            stats.get(k, 0) for k in ("invalid", "road_reject", "relief_reject", "routed")
        )
        assert stats["routed"] == sum(stats[t] for t in seam.swan.TIERS)
        assert stats["fail"] == sum(v for k, v in stats.items() if k.startswith("bind_"))
    assert report["passes"] == data["passes"] == sum(r["passed"] for r in data["rows"])
    assert report["sites"] == seam.swan.pass_sites(data["rows"])
    assert data["distinct_pass_sites"] == len(report["sites"])
    assert report["tiers"] == {k: report["totals"][k] for k in seam.swan.TIERS}
    assert len(seam.previous()) == 6
    assert all(len(r["parcel"].split("+")) <= 3 for r in data["rows"])
    seam.check_geometry(data["rows"])
    check_swan(seam.OUT, seam=True)
