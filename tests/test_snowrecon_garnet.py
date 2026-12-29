"""Offline checks for the Garnet and Gravelly branch."""

from itertools import combinations
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import check_snowrecon_privacy
    import snowrecon_garnet as g


def test_no_intersection_with_prior_windows():
    history = json.loads(Path(__file__).with_name("garnet_windows.json").read_bytes())
    assert set(history) == {
        str(v) for v in [151, 152, 162, 163, 164, 165, 167, 170, 172, 173, 183, 184, 185, 186]
    } | {"swan-bigbelt", "bear-river", "central-cascades", "snake-schell", "rich"}
    prior = [sh.box(*b) for bundle in history.values() for b in bundle["windows"].values()]
    assert any(p.contains(sh.Point(*g.REFERENCE[::-1])) for p in prior)
    windows = [sh.box(*g.mt.bounds(*point)) for point in g.WINDOWS.values()]
    for a, b in combinations(windows, 2):
        assert a.intersection(b).area == 0
    for a in windows:
        assert all(a.intersection(b).area == 0 for b in prior)


def test_fit_table_and_export():
    table = json.loads((g.OUT / "fits.json").read_bytes())
    assert g.CFG["radius_km"] == 60
    assert set(table) == set(g.WINDOWS) | {"reference"}
    for name, p in dict(reference=g.REFERENCE, **g.WINDOWS).items():
        f = table[name]
        assert set(f) == {"center", "bounds", "n", "r2", "floor_m", "se_m", "basis"}
        assert f["center"] == list(p)
        assert f["bounds"] == (None if name == "reference" else list(g.mt.bounds(*p)))
        assert f["basis"] in ("unverified", "D_star")
        assert (f["floor_m"] is None) == (f["basis"] == "unverified")
    g.check()
    for path in g.OUT.glob("*.json"):
        assert not g.re.search(
            r"owner|mail_|situs_|site_add|PropertyCardLink|CoParcel_URL|Geocode|svc\.mt\.gov/msl/cadastral",
            path.read_text(),
            g.re.I,
        )


def test_cadastral_fields_are_closed(tmp_path, monkeypatch):
    calls = []

    def query(url, params):
        calls.append(params)
        if "returnCountOnly" in params:
            return {"count": 1}
        return {"features": [{"properties": {"extra": "unexpected"}, "geometry": None}]}

    monkeypatch.setattr(g, "CACHE", tmp_path)
    monkeypatch.setattr(g.mt, "query", query)
    with pytest.raises(ValueError, match="response fields"):
        g.layer("avon", g.mt.bounds(*g.WINDOWS["avon"]))
    assert calls[-1]["outFields"] == "PARCELID,COUNTYCD,PropType"
    assert calls[-1]["orderByFields"] == "OBJECTID ASC"
    assert not list(tmp_path.iterdir())


def test_shared_edges_are_not_proximity_or_double_counted():
    lot = sh.box(0, 0, 100, 100)
    lands = [
        dict(Own_Type=t, Own_Name=n)
        for t, n in [("FED", "USFS"), ("FED", "BLM"), ("STAT", "SDNR"), ("LOC", "CNTY")]
    ]
    polys = [
        sh.box(-20, 0, 0, 100),
        sh.box(0, -20, 100, 0),
        sh.box(100, 0, 120, 100),
        sh.box(0, 100, 100, 120),
    ]
    assert all(g.public_fee(a) for a in lands)
    assert not g.public_fee({"Own_Type": "PVT"})
    close = g.edges(lot, lands, sh.STRtree([sh.box(-20, 0, -1, 100)]))
    assert close["usfs_adjacent"] and close["public_shared_m"] == 0 and not close["inholding"]
    exact = g.edges(lot, lands + [lands[0]], sh.STRtree(polys + polys[:1]))
    assert exact["public_shared_m"] == 300 and exact["inholding"]
    polys[2] = sh.box(100, 0, 120, 99.99)
    assert not g.edges(lot, lands, sh.STRtree(polys))["inholding"]


def test_pass_components():
    rows = [dict(passed=True, parcel=s) for s in ["A + B", "C", "D", "B + C"]]
    rows.append(dict(passed=False, parcel="A + D"))
    assert g.distinct_pass_sites(rows) == 2


@pytest.mark.parametrize("key", ["inholding", "neighbors", "tier", "gates", "extra"])
def test_audit_tampering(key):
    deck = json.loads((g.OUT / "index.json").read_bytes())
    report = json.loads((g.OUT / "report.json").read_bytes())
    r = deck["rows"][0]
    if key == "inholding":
        r[key] = not r[key]
    elif key == "tier":
        r[key] = "pass" if not r["passed"] else "fail"
    elif key == "extra":
        r[key] = "unexpected"
    else:
        r[key]["extra"] = "unexpected"
    with pytest.raises(ValueError):
        g.validate(deck, report)


def test_supported_vertical_counted_once():
    r = dict(
        gates=dict(
            floor=False, vertical=False, road=True, steep=True, cat=True, intermediate=True, capacity=True
        ),
        vert_above_snowline_m=147.125,
        drop=148,
        road_m=0,
        steep_sustained=False,
        return_15_25_m=151,
        cat=dict(feasible=True),
        active_capacity_days=3.1,
        ski_ac_above_floor=40,
    )
    assert g.verdict(r) == (
        "discretion",
        "floor",
        dict(measured_m=147.125, threshold_m=150, shortfall_m="2.875"),
    )
    r["gates"]["capacity"] = False
    r["active_capacity_days"] = 2.8
    assert g.verdict(r)[0] == "fail"
