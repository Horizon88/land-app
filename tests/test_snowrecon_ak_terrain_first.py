"""AK-5t diagnostic guardrails, offline."""

import sys
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pytest
import shapely as sh

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_ak5_land as land
    import snowrecon_ak5_routes as r
    import snowrecon_ak_matsu_routes as route
    import snowrecon_ak_terrain_first as t


def test_terrain_needs_each_gate():
    metrics = {
        "road_m": 1000,
        "steep_sustained": False,
        "drop": 150,
        "return_15_25_m": 150,
        "vert_above_floor_m": None,
        "ski_ac_above_floor": None,
        "transport": True,
        "models": route.us.capacity(None, None),
    }
    for value in [144.9999, 145, 149.9999, 150]:
        result = route.us.evaluate(dict(metrics, return_15_25_m=value))
        gates = {k: v["pass"] for k, v in result["gates"].items()}
        assert r.ready(gates) == (value >= 150)
        assert result["tier"] == ("fail" if value < 145 else "unverified")
        assert gates["floor"] is gates["capacity"] is None
    for k in r.NON_SNOW:
        for invalid in [None, False]:
            assert not r.ready({**gates, k: invalid})
        assert not r.ready({k1: v for k1, v in gates.items() if k1 != k})


@pytest.mark.parametrize("name", t.FIPS)
def test_trust_and_unknown(name):
    def classify(codes, covered=False, tax="TAXABLE"):
        return land.classify(tax, set(codes), covered, name)

    assert classify(["PVT", "NTVALL"]) == "allotment"
    assert classify(["NTVPIC"]) == "native_corporation"
    assert classify(["UND", "PVT"]) == "unknown"
    assert classify(["ST", "PVT"]) == "public"
    assert classify(["PVT"], True) == "private"
    assert classify([]) == ("private_proxy" if name == "fairbanks" else "unknown")
    assert classify(["PVT"]) != "private"
    if name == "fairbanks":
        assert classify(["PVT"], True, None) == "unknown"
        assert classify(["PVT"], True, "FEDERAL EXEMPT") == "public"


def test_grow():
    p = {str(i): sh.box(i * 40, 0, i * 40 + 40, 80) for i in range(10)}
    p.update(gap=sh.box(-40, 0, -1, 80), point=sh.box(0, 80, 1, 82))
    edges = route.graph(p)
    assert not edges["gap"] and not edges["point"]
    assert route.nearby("0", edges) == list("01234567")
    groups = list(route.growth("0", p, {k: g.bounds[2] for k, g in p.items()}))
    assert max(map(len, groups)) == 5

    def measure(group):
        return len(group), sh.LineString([(1, 1), (len(group) * 40 - 1, 1)])

    extensions = list(route.extensions(("0",), p, measure))
    assert max(len(g) for g, _ in extensions) == 8
    for group in groups + [g for g, _ in extensions]:
        assert not {"gap", "point"}.intersection(group)
        assert route.asm.connected(group, route.asm.connections(group, p))


@pytest.mark.parametrize(
    "url,fields",
    [
        (land.FNSB, "PAN,Tax_Status"),
        (land.MOA, "Parcel_ID,Property_Type,Class,Land_Use"),
        (land.land.SMA, "ADMIN_AGENCY_CODE"),
    ],
)
def test_field_lists(tmp_path, monkeypatch, url, fields):
    monkeypatch.setattr(t.ak, "WORK", tmp_path)
    monkeypatch.setattr(land.land, "FIELDS", land.FIELDS)
    with patch.object(land.land, "query", return_value={"features": []}) as query:
        assert land.land.fetch(url, []) == []
        query.assert_called_once_with(
            url, objectIds="", outFields=fields, outSR=3338, returnGeometry="true"
        )
    with (
        patch.object(
            land.land,
            "query",
            return_value={"features": [{"attributes": {"extra": None}}]},
        ),
        pytest.raises(ValueError, match="Unexpected fields"),
    ):
        land.land.fetch(url, [1])


@pytest.mark.parametrize("name", t.FIPS)
def test_publication(name):
    with patch.object(sys, "path", [str(t.ROOT / "scripts"), *sys.path]):
        from check_ak_terrain_first import check

        check(name)
    assert name in t.ak.read(t.OUT / "index.json")["shards"]
    cells = t.ak.read(t.OUT / name / "cells.json")
    assert cells["crs"] == 3338 and cells["borough"] == t.FIPS[name]
    assert (
        cells["road_limit_m"] == 1000
        and cells["relief_m"] == 150
        and cells["pixel_m"] == 10
    )
    assert cells["selected"] == [c["cell"] for c in cells["rows"] if c["blocks"]]
    assert all(
        "DSM" not in url.upper()
        and ("IFSAR" in url.upper() or "AK_Mid-Accuracy_CarryOver-" in url)
        for url in cells["tiles"].values()
    )
    if name == "anchorage":
        assert (
            cells["lidar"]["tiles"]
            and sum(
                c["composite"]["lidar_pixels"] for c in cells["rows"] if "bbox" in c
            )
            > 0
        )
    assert not any(
        row["tier"] in ("pass", "discretion")
        for row in t.ak.read(t.OUT / (name + ".json"))["rows"]
    )


def test_anchorage_leads_and_shortfalls():
    rows = t.ak.read(t.OUT / "anchorage.json")["rows"]
    leaders = rows[:5]
    assert [len(v["parcels"]) for v in leaders] == [1, 1, 1, 3, 3]

    def order(v):
        return len(v["parcels"]), -v["return_15_25_m"], v["parcel"]

    for leader in leaders:
        layouts = [v for v in rows if v["site_id"] == leader["snowrecon_id"]]
        assert min(layouts, key=order) == leader
    assert rows[5:] == sorted(rows[5:], key=order)
    misses = [v for v in rows if not v["terrain_ready"]]
    assert len(misses) == 5
    assert misses[0]["parcel"] == "02016137000 + 02016138000 + 02016139000"
    for v in misses:
        miss = v["calibration"]["shortfall"]
        assert v["tier"] == "unverified" and not v["passed"]
        assert miss["value"] == v["return_15_25_m"]
        assert Decimal(str(miss["margin"])) == Decimal(str(miss["value"])) - 150
        assert round(-miss["margin"], 2) == 0.74
