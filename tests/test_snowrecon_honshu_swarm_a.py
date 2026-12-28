import re
import sys
from pathlib import Path
from unittest.mock import patch

import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_honshu_swarm_a as audit


def test_edges_and_no_clearing():
    def lot(x, y, **flags):
        return sh.box(x, y, x+1, y+1), dict(dict(direct=True, kokuyu=False, hoan=False, farm=False), **flags)
    lots = [lot(0, 0), lot(1, 0), lot(2, 0, hoan=True), lot(2, 1, kokuyu=True, hoan=True),
            lot(0, 1, farm=True), lot(-1, -1, hoan=True)]
    assert audit.components(lots) == [dict(base=[0, 1], through=[2])]
    assert audit.components([lot(0, 0, hoan=True)]) == []
    assert not audit.edges(sh.box(0, 0, 1, 1), sh.box(.9, 0, 2, 1))


def test_public_resort_lots():
    rows = audit.read(audit.OUT)["sites"]
    assert {r["id"] for r in rows} == {pid for pid, *_ in audit.sites()}
    keys = set()
    for r in rows:
        assert r["pref_forest"] == "registry hold" and r["private_title"] == "unverified"
        assert r["source"] or r["osm_ids"]
        assert r["terrain"]["dem"] != "DEM1A" or r["terrain"]["dem1a_coverage"] == 1
        g = sh.geometry.shape(r["geometry"])
        lots = []
        for p in r["lots"]:
            assert set(p) == {"所在", "地番", "direct", "kokuyu", "hoan", "private_plan", "farm", "geometry"}
            assert re.fullmatch(r"[0-9０-９]+(?:[-－の][0-9０-９]+)*", p["地番"])
            assert re.fullmatch(r"[一-龯々ヶァ-ヿぁ-ゟ０-９0-9ー之]+", p["所在"])
            key = r["code"], p["所在"], p["地番"]
            assert key not in keys
            keys.add(key)
            h = sh.geometry.shape(p["geometry"])
            assert h.is_valid and not h.is_empty and h.geom_type in ("Polygon", "MultiPolygon")
            assert p["direct"] == (h.intersection(g).area > 0)
            lots.append((h, p))
        assert audit.components(lots) == [{k: a[k] for k in ("base", "through")} for a in r["groups"]]
        for a in r["groups"]:
            for lane in ("base", "combined") if a["through"] else ("base",):
                assert a[lane+"_check"] == audit.diagnostic(a[lane+"_metrics"])


def test_unreviewed_parcel_attribute_rejected():
    import pytest
    with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
        import check_snowrecon_privacy as privacy
    data = {"sites": audit.read(audit.OUT)["sites"]}
    privacy.check_resort_parcels(data)
    next(r for r in data["sites"] if r["lots"])["lots"][0]["unexpected"] = True
    with pytest.raises(ValueError):
        privacy.check_resort_parcels(data)
