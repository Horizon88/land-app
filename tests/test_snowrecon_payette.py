"""Offline guards for the Payette and Cuddy decks."""

from pathlib import Path
import json
import sys
from unittest.mock import patch

import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import check_snowrecon_privacy
    import snowrecon_payette as p
    from snowrecon_stale import changes


def test_fits_and_study_area(monkeypatch):
    regions = p.guard()
    table = json.loads((p.OUT / "fits.json").read_bytes())
    expected = {
        "crouch": (7, 0.98, 1737, 15),
        "crouch-east": (9, 0.90, 1758, 34),
        "smiths-ferry": (7, 0.89, 1712, 35),
        "cascade-west": (8, 0.88, 1721, 33),
        "west-mtn-west": (9, 0.86, 1705, 35),
        "cuddy-north": (9, 0.63, 1682, 71),
        "cuddy-south": (6, 0.66, 1703, 59),
    }
    assert set(expected) == set(regions) == set(table)
    assert regions["smiths-ferry"][1] == ["ORID-001", "ORID-013"]
    for name, r in table.items():
        assert r["radius_km"] == 60
        assert (r["n"], round(r["r2"], 2), round(r["floor_m"]), round(r["se_m"])) == expected[name]
        assert regions[name][0].bounds[3] < 46
        assert all(regions[name][0].intersection(g).area == 0 for g in p.exclusions()[0].values())
    monkeypatch.setitem(p.WINDOWS, "crouch", p.WINDOWS["smiths-ferry"])
    with pytest.raises(ValueError, match="Window conflict"):
        p.guard()


@pytest.mark.parametrize("bad", ["attribute", "parity", "duplicate"])
def test_exact_allowlist_and_paging(bad, monkeypatch, tmp_path):
    calls = []

    def query(url, params):
        calls.append(params)
        if params.get("returnCountOnly"):
            return {"count": 1 if bad == "attribute" else 2}
        props = dict.fromkeys(p.FIELDS.split(","))
        if bad == "attribute":
            props["unexpected"] = None
        return {"features": [dict(properties=props, geometry=None)] * (2 if bad == "duplicate" else 1)}

    monkeypatch.setattr(p.mt, "query", query)
    monkeypatch.setattr(p, "CACHE", tmp_path)
    with pytest.raises(ValueError):
        p.layer("crouch", p.mt.bounds(*p.WINDOWS["crouch"]), "Boise")
    assert calls[1]["outFields"] == "PARCEL_ID,County,FIPS,ASR_ACRES,PUBLIC_STD,ASR_CATS"
    assert calls[1]["orderByFields"] == "OBJECTID ASC"
    assert calls[1]["geometryType"] == "esriGeometryEnvelope"
    assert not list(tmp_path.iterdir())


def test_any_nonprivate_edge_only_once():
    lot = sh.box(0, 0, 100, 100)
    parts = [sh.box(-20, 0, 0, 100), sh.box(0, -20, 100, 0), sh.box(100, 0, 110, 100)]
    land = [dict(Own_Name=k) for k in ["USFS", "BLM", "CNTY", "CNTY"]]
    out = p.edges(lot, land, sh.STRtree(parts + parts[2:]))
    assert out["inholding"] and out["public_shared_m"] == 300
    parts[2] = sh.box(100.01, 0, 110, 100)
    assert not p.edges(lot, land, sh.STRtree(parts))["inholding"]


def test_discretion_one_verified_miss_only():
    r = dict(
        drop=170,
        vert_above_snowline_m=145,
        ski_ac_above_floor=100,
        steep_sustained=False,
        road_m=0,
        return_15_25_m=150,
        cat=dict(feasible=True),
        active_capacity_days=3,
    )
    assert p.verdict(r)["tier"] == "discretion"
    r.update(vert_above_snowline_m=144.999999)
    assert p.verdict(r)["tier"] == "fail"
    r.update(vert_above_snowline_m=149.375, active_capacity_days=2)
    v = p.verdict(r)
    assert v["tier"] == "fail"
    assert p.shortfalls(v["gates"])["floor"]["margin"] == -0.625
    r.update(
        vert_above_snowline_m=None, active_capacity_days=None, ski_ac_above_floor=None, return_15_25_m=147
    )
    assert p.verdict(r)["tier"] == "unverified"


def test_stamps_and_full_inventory():
    assert not changes(p.PRODUCT)
    p.check()
    data = json.loads((p.OUT / "index.json").read_bytes())
    assert all(
        all(g["pass"] is not None for g in r["gates"].values())
        for r in data["rows"]
        if r["tier"] == "discretion"
    )
    assert all(not set(r["parcel"].split(" + ")) & p.exclusions()[1] for r in data["rows"])


@pytest.mark.parametrize("key", ["geometry", "neighbors", "gates", "misses", "tracked"])
def test_reject_extra_fields(key):
    deck = p.payload(p.PRODUCT, json.loads((p.OUT / "index.json").read_bytes()))
    deck["rows"][0][key]["unexpected"] = True
    with pytest.raises(ValueError):
        p.validate(deck, json.loads((p.OUT / "report.json").read_bytes()))
