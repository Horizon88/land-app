import json
import sys
from pathlib import Path
from unittest.mock import patch

import shapely as sh

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import check_ak_owner_blocks as privacy
    import snowrecon_ak_owner_blocks as a


def test_shared_edges_and_uncapped_sweet_grass():
    raw = a.read(a.ob.OUT)["benchmark_parcels"]
    lots = {k: sh.geometry.shape(v) for k, v in raw.items()}
    graph = a.ob.edges(lots)
    base, north, west = a.ob.SWEET_IDS[:3]
    groups = list(a.ob.groups(graph, [base]))
    assert tuple(sorted([base, north, west])) in groups
    assert list(map(len, groups)) == sorted(map(len, groups))
    big = {"1": sh.box(0, 0, 2000, 2000), "2": sh.box(2000, 0, 4000, 2000)}
    assert a.ob.component("1", a.ob.edges(big), dict.fromkeys(big, "x")) == set(big)


def test_in_memory_comparison(tmp_path, monkeypatch):
    sentinel = "SYNTHETIC_TRANSIENT_COMPARISON"
    monkeypatch.setattr(a, "W", tmp_path)
    monkeypatch.setattr(a, "seeds", lambda b: {"1": ["123"]})

    def fake(url, *args, **kwargs):
        if url == a.SMA:
            yield {"ADMIN_AGENCY_CODE": "PVT"}, sh.box(-1, -1, 100, 100)
        else:
            for i in range(2):
                yield (
                    {"Parcel_ID": str(i + 123), "Owner_Name": sentinel},
                    sh.box(i, 0, i + 1, 1),
                )

    monkeypatch.setattr(a, "query", fake)
    a.discover("anchorage")
    d = a.read(tmp_path / "anchorage/lots.json")
    assert d["blocks"] == [{"id": 1, "parcels": ["123", "124"], "same_owner": True}]
    assert sentinel.lower() not in json.dumps(d).lower()


def test_exclusions_and_strips():
    p = sh.box(0, 0, 100, 100)
    for k in [None, "NO DATA", "UND", "Native Allotment", "State"]:
        assert a.ownership("kenai", k, p, [("PVT", p)])[1] is None
    for k in ("NTVALL", "UND", None):
        assert a.ownership("kenai", "Private", p, [(k, p)])[1] is None
    assert a.ownership("kenai", "Native", p, [])[0] == "native_corporation"
    for width in (4.999, 5, 5.001):
        _, q, r = a.ownership(
            "kenai", "Private", p, [("BLM", sh.box(0, 0, width, 100))]
        )
        assert (q is None) == (width > 5)
        if q is not None:
            assert abs(q.area + r["area_m2"] - p.area) < 1e-6


def test_both_routes_and_margin():
    row = {
        "dem": "lidar",
        "steep_max_run_m": 125,
        "drop": 230,
        "return_m": 145,
        "road_m": 12,
        "dry_days": 4,
        "cat_clear": True,
        "return_clear": True,
    }
    assert a.classify(row)["steep_review"]
    assert a.classify(row)["terrain_class"] == "weakened"
    assert a.classify(dict(row, return_m=144.999))["terrain_class"] == "fails_terrain"
    for key in ("cat_clear", "return_clear"):
        d = a.classify(dict(row, **{key: False}))
        assert not d["steep_review"] and d["terrain_class"] == "fails_terrain"


def test_publication():
    privacy.check()
    old = a.prior_ids()
    for b in a.CONFIG:
        d = a.read(a.OUT / b / "report.json")
        assert len(d["layouts"]) == sum(x["measured"] for x in d["funnel"].values())
        for v in d["layouts"]:
            assert (v["site"] == "new_site") == old.isdisjoint(v["parcels"])
            if "reason" not in v:
                assert all(v[k] == x for k, x in a.classify(v).items())
                assert len(v["parcels"]) <= 5
            if b == "anchorage":
                assert v["dem"] == "lidar"
