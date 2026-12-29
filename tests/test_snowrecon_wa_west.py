"""Offline coverage, privacy and exact gate replay for Washington west Cascades."""

import json
import sys
from itertools import combinations
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import check_wa_west as checks
    import snowrecon_wa_west as wa
    import snowrecon_warners as east
    from check_snowrecon_polygons import check_inholdings
    from check_snowrecon_privacy import coordinates
    from snowrecon_stale import changes


def read(file):
    return json.loads((wa.OUT / file).read_bytes())


def test_public_requests():
    for name in wa.CENTERS:
        p = wa.page_params(name)
        assert p["outFields"] == (
            "OBJECTID,TLNO"
            if name.startswith("hood-")
            else "OBJECTID,COUNTY_NM,ORIG_PARCEL_ID,LANDUSE_CD"
        )
        assert p["geometryType"] == "esriGeometryEnvelope" and list(
            map(float, p["geometry"].split(","))
        ) == wa.bounds(name)
        assert wa.params(name)["geometry"] == p["geometry"]


def test_windows_and_r0():
    fits = read("fits.json")
    wanted = {
        "st-helens-w": (8, 0.64, 1026, 65),
        "st-helens-e": (10, 0.64, 1030, 59),
        "lewis-river": (10, 0.63, 1034, 52),
        "mineral": (15, 0.64, 1162, 68),
        "snoqualmie-w": (17, 0.44, 1024, 75),
        "stevens-pass-w": (12, 0.40, 948, 72),
        "hood-west": (11, 0.84, 1182, 36),
        "hood-south": (10, 0.80, 1179, 40),
    }
    assert set(fits) == set(wanted) == set(wa.CENTERS)
    zones = []
    for n, f in fits.items():
        assert (
            f["n"],
            round(f["r2"], 2),
            round(f["floor_m"]),
            round(f["se_m"]),
        ) == wanted[n]
        assert f["bounds"] == wa.bounds(n)
        if n.startswith("hood-"):
            assert f["bounds"][2] < -121.81
        zone = wa.box(*wa.bounds(n))
        zones.append(zone)
        for b in [*wa.south.WINDOWS.values(), *east.WINDOWS.values()]:
            assert zone.intersection(wa.box(*b)).area == 0
    assert all(a.intersection(b).area == 0 for a, b in combinations(zones, 2))


def test_accounting():
    d = read("index.json")
    report = read("report.json")
    assert not changes((wa.OUT / "index.json").as_posix())
    assert report["passes"] == sum(r["passed"] for r in d["rows"]) == 0
    assert report["distinct_pass_sites"] == wa.distinct_pass_sites(d["rows"]) == 0
    for n, c in report["windows"].items():
        assert c["screened"] == sum(
            c[k] for k in ("invalid_id", "private", "tribal", "public")
        )
        assert c["private"] == c["singles"] + c["outside_dem"]
        assert (
            c["singles"] + c["assemblies"]
            == sum(c["tiers"].values())
            == sum(c["binding_gates"].values()) + c["passes"]
        )
        assert c["routed"] + c["binding_gates"]["road"] == sum(
            c[k] for k in ("above_floor", "within_margin", "unknown_floor")
        )
        rows = [r for r in d["rows"] if r["area"].split(" · ")[0] == n]
        assert (
            len(rows) == c["published"] == sum(c["tiers"].values()) - c["tiers"]["fail"]
        )
        assert c["passes"] == c["tiers"]["pass"] == sum(r["passed"] for r in rows)
        assert c["distinct_pass_sites"] == wa.distinct_pass_sites(rows)


def test_published_gates():
    rows = read("index.json")["rows"]
    assert len(rows) == 6
    assert sum(v["shortfall_m"] is not None for v in rows) == 3
    for v in rows:
        result = wa.us.evaluate(
            {
                **v,
                "vert_above_floor_m": v["vert_above_snowline_m"],
                "transport": v["cat"]["feasible"],
                "models": {
                    wa.us.CFG["active"]: {"days_without_refill": v["capacity_days"]}
                },
            }
        )
        assert result["tier"] == v["tier"] == "unverified"
        assert result["binding_gate"] == v["binding_gate"] == "floor"
        assert v["gates"] == {k: g["pass"] for k, g in result["gates"].items()}
        assert not v["passed"] and v["floor_m"] is v["capacity_days"] is None
        assert v["high"] - v["low"] == v["drop"]
        if "shortfall" in result:
            assert v["shortfall_gate"] == result["shortfall"]["gate"] == "intermediate"
            assert (
                0
                < v["shortfall_m"]
                == -result["shortfall"]["margin"]
                <= wa.us.CFG["discretion_margin_m"]
            )


def test_public_schema():
    checks.privacy(wa.OUT, coordinates)
    checks.polygons(wa.OUT, check_inholdings)
    row = read("index.json")["rows"][0]
    for invalid in [
        dict(row, extra=True),
        dict(row, cat=dict(row["cat"], extra=True)),
        dict(row, parcel="bad"),
    ]:
        with pytest.raises(ValueError):
            checks.validate(invalid)
