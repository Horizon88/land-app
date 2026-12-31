"""Western closure and exact-union regressions, offline."""

import re
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_west67 as a
    from check_snowrecon_story import safe


def load(name):
    return a.read(a.OUT / (name + ".json"))


def site(i):
    return load(a.R[i]["id"])


def test_scope_privacy():
    assert len(a.R) == 35 and [i for i in a.R if a.state(i) == "UT"] == [
        420,
        426,
        430,
        452,
        453,
    ]
    assert set(load("cards")) == {a.ID, *[r["id"] for r in a.R.values()]}
    for file in a.OUT.glob("*.json"):
        safe(a.read(file))
        assert not re.search(
            r'"[^"]*(?:address|mailing|owner_name|taxpayer|registry|assessment_code|person|serial_num|account_num|ein|cse_nr|name_one|zipcode|city_state|street)[^"]*"\s*:',
            file.read_text(),
            re.IGNORECASE,
        )
    for k in load("cards"):
        v = load(k)
        assert not v["lead"] and len(v["travel_km"]) == 7
    log = load("run")
    assert log["minimum_sample"] >= 5 * 2**30
    assert (
        0
        < log["tile_bytes"] + log["requests"]
        == log["reserved_bytes"]
        <= log["limit"]
        == 2**31
    )


def test_closure():
    d = load(a.ID)
    assert d["best"] == "230110005" and d["alternative"] == "230110005+230110010"
    assert d["outcome"] == "hold" and d["rule10"] == "unresolved"
    assert all(x["built_on"] == "conflicting" for x in d["flags"].values())
    assert sum(x["high_value"] for x in d["flags"].values()) == 2
    assert load("handoff")[0]["lots"] == a.LOTS
    v = d["layouts"][d["best"]]
    assert (v["return_m"], v["days"]) == (166.82421875, 6.045492900890252)
    assert d["layouts"][d["alternative"]]["capacity_gain_days"] == 1.7096100576787654
    assert len({x["fit"]["lon"] for x in d["layouts"].values()}) == 3
    for k, x in d["layouts"].items():
        assert not x["claim"] and x["clears_terrain"]
        if "+" in k:
            x["clears_terrain"] = False
    assert a.ut.a.choose(d["layouts"]) == d["best"]


def test_floor_first_and_screen():
    for i, r in a.R.items():
        d = site(i)
        assert d["score"] == r["score"] and d["lots"] == r["lots"]
        assert a.u.qualified(d["fit"]) == (i == 439)
        if i != 439:
            assert d["reasons"] and "layouts" not in d
        if i in (403, 424, 426, 439) or d["operating"]["distance_m"] <= 20000:
            assert d["review"] and d["references"]["rows"] > 0
        assert d["rule10"] == "unresolved"
    assert site(426)["fit"]["r2"] == 0.39868276924190077
    assert site(426)["review"]["zoning"]["error"] == "ConnectTimeout"
    assert [x["valid"] for x in site(404)["coverage"]] == [0, 2310305]
    assert a.verdict({"inside": True}, {}) == "not a lead: resort or club land"
    with (
        patch.object(a, "gate", side_effect=ValueError),
        patch.object(a.nw, "grid") as grid,
        pytest.raises(ValueError),
    ):
        a.measure()
    grid.assert_not_called()


def test_clusters():
    pairs = load("clusters")
    assert {k for k, v in pairs.items() if v["connected"]} == {
        "407+427",
        "413+435",
        "429+437",
    }
    for x in pairs.values():
        if x["connected"]:
            assert len(x["travel_km"]) == 7
            assert x["fit"]["n"] < 6 and not a.u.qualified(x["fit"])
    assert pairs["412+433"]["gap_m"] == 579.2494834982473


def test_own_footprints():
    d = site(439)
    shapes = {i: a.sh.geometry.shape(g) for i, g in d["parcel_shapes"].items()}
    assert len(shapes) == 11 and len(d["ledger"]) == 67
    layouts = d["layouts"]
    assert Counter(x["status"] for x in layouts.values()) == {
        "measured": 14,
        "pending_lidar": 6,
        "boundary_review": 4,
    }
    assert {x["fit"]["floor_m"] for x in layouts.values()} == {
        1064.2306390942638,
        1123.0617818994874,
    }
    for k, v in layouts.items():
        assert k.split("+") == v["lots"] and len(v["lots"]) <= 5
        assert len(v["travel_km"]) == 7 and not v["lead"]
        poly = a.sh.union_all([shapes[j] for j in v["lots"]])
        assert poly.geom_type == "Polygon"
        point = poly.centroid
        assert (point.x, point.y) == (v["fit"]["lon"], v["fit"]["lat"])
        assert len({d["ledger"][j]["block"] for j in v["lots"]}) == 1
        assert a.boundary(v["lots"], d["depths"], d["tribal"]) == (
            v["status"] != "boundary_review"
        )
        if v["status"] == "pending_lidar":
            assert v["missing_at_least"] * 100 > v["required"]
        if v["status"] == "measured":
            assert (
                v["assessment"] == "fail" and v["missing"] == 0 and v["return_m"] < 150
            )
            assert "exposure" in v and "steep_pct" in v
    assert max(x.get("return_m", 0) for x in layouts.values()) == 65.74951171875
    assert all("/Elevation/1m/" in url for url in d["sources"]["native"])


def test_strips_and_resolution():
    assert not a.native([{"downloadURL": "/Elevation/0.5m/", "title": "USGS 1 Meter"}])
    key = a.R[439]["lots"][0]
    for depth in [4.9999, 5, 5.0001]:
        check = {key: {"pad": {"depth_m": depth}, "sma": {"depth_m": 0}}}
        assert a.boundary([key], check, {key: False}) == (depth <= 5)
        assert not a.boundary([key], check, {key: True})
