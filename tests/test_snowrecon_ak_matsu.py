"""Offline checks of Alaska acquisition boundaries, ownership and tiering."""

import sys
from pathlib import Path
from unittest.mock import patch

import pytest
import shapely as sh

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_ak_matsu as a
    import snowrecon_ak_matsu_land as land
    import snowrecon_ak_matsu_routes as route


def test_road_table():
    d = a.read(a.OUT / "matsu_cells.json")
    assert d["crs"] == 3338 and d["grid_m"] == 25000 and d["pixel_m"] == 10
    assert d["road_limit_m"] == 1000 and d["relief_m"] == 150
    assert d["cells"] == len({r["cell"] for r in d["rows"]}) == len(d["rows"]) == 44
    assert d["selected"] == [r["cell"] for r in d["rows"] if r["blocks"]]
    keys = []
    for r in d["rows"]:
        i, j = map(int, r["cell"].split("_"))
        if r["road_pixels"]:
            assert len(r["sha256"]) == 64
            for key in r["tiles"]:
                name = d["tiles"][str(key)].upper()
                assert "IFSAR" in name and "DSM" not in name
        for x, y, low, high in r["blocks"]:
            keys.append((x, y))
            assert (x // 25, y // 25) == (i, j)
            assert high - low >= 150
    assert len(set(keys)) == len(keys) == d["selected_blocks"]


def test_class_and_trust_veto():
    whole = sh.box(0, 0, 60, 100)
    half = sh.box(0, 0, 30, 100)

    def classify(gen, *features):
        return land.ownership(
            gen, whole, (sh.STRtree([g for _, g in features]), [k for k, _ in features])
        )

    for code in ("NO DATA", None, "", "UND"):
        assert classify(code) == "unknown"
        assert classify(code, ("PVT", half)) == "unknown"
        assert classify(code, ("PVT", whole)) == "private"
        assert classify(code, ("NTVPIC", whole)) == "unknown"
    assert classify("PRIVATE", ("NTVALL", half), ("PVT", whole)) == "allotment"
    assert classify("PRIVATE", ("UND", half)) == "unknown"
    assert classify("NATIVE CORP", ("PVT", whole)) == "native_corporation"
    assert classify("PRIVATE", ("NTVPIC", half)) == "native_corporation"
    assert classify("PRIVATE", ("ST", half)) == "public"
    assert classify("MENTAL HEALTH", ("PVT", whole)) == "public"


@pytest.mark.parametrize(
    "drop,tier",
    [(144.999, "fail"), (145, "discretion"), (149.98, "discretion"), (150, "pass")],
)
def test_validation(drop, tier):
    metrics = {
        "return_15_25_m": drop,
        "road_m": 100,
        "transport": True,
        "steep_sustained": False,
        "vert_above_floor_m": 220,
        "ski_ac_above_floor": 200,
        "models": route.us.capacity(200, 220),
    }
    result = route.evaluate(metrics, True)
    assert result["tier"] == tier
    if tier == "discretion":
        assert (
            result["shortfall"]["value"] == drop and result["shortfall"]["margin"] >= -5
        )
    assert route.evaluate(metrics, False)["tier"] == (
        "fail" if tier == "fail" else "unverified"
    )
    assert route.evaluate(dict(metrics, road_m=1001), True)["tier"] == "fail"


def test_edge_connected_growth():
    lots = {str(i): sh.box(i * 30, 0, (i + 1) * 30, 40) for i in range(10)}
    lots["corner"] = sh.box(30, 40, 33, 45)
    lots["gap"] = sh.box(-40, 0, -0.01, 40)
    edges = route.graph(lots)
    assert not edges["gap"] and not edges["corner"]
    assert route.nearby("0", edges) == list("01234567")
    groups = list(route.growth("0", lots, {k: p.bounds[2] for k, p in lots.items()}))
    assert max(map(len, groups)) == 5

    def measure(ids):
        return len(ids) * 20, sh.LineString([(1, 20), (len(ids) * 30 - 1, 20)])

    extensions = list(route.extensions(("0",), lots, measure))
    assert max(len(g) for g, _ in extensions) == 8
    for g in groups + [g for g, _ in extensions]:
        assert not {"gap", "corner"}.intersection(g)
        assert route.asm.connected(g, route.asm.connections(g, lots))


@pytest.mark.parametrize(
    "url,fields", [(land.MSB, "P_ID,GENOWN"), (land.SMA, "ADMIN_AGENCY_CODE")]
)
def test_field_lists(tmp_path, monkeypatch, url, fields):
    monkeypatch.setattr(a, "WORK", tmp_path)
    with patch.object(land, "query", return_value={"features": []}) as query:
        assert land.fetch(url, []) == []
        query.assert_called_once_with(
            url, objectIds="", outFields=fields, outSR=3338, returnGeometry="true"
        )
    with (
        patch.object(
            land, "query", return_value={"features": [{"attributes": {"extra": None}}]}
        ),
        pytest.raises(ValueError, match="Unexpected fields"),
    ):
        land.fetch(url, [1])


def test_published():
    with patch.object(sys, "path", [str(a.ROOT / "scripts"), *sys.path]):
        from check_ak_matsu import check

        check()
    report = a.read(a.OUT / "matsu/report.json")
    cells = a.read(a.OUT / "matsu_cells.json")
    assert set(report["fit_cells"]) == set(cells["selected"])
    assert report["ak0"] == "not_validated"
    assert (
        report["passes"] == report["distinct_pass_sites"] == report["local_fits"] == 0
    )
    assert report["tiers"] == {"fail": 190}
    assert sum(report["binding_gates"].values()) == report["routed"]
    assert (
        report["counts"]["singles"] + report["assemblies"]
        == report["routed"]
        + report["counts"]["short_relief"]
        + report["counts"]["native_only"]
    )
    for r in a.read(a.OUT / "matsu.json")["rejected"]:
        fit, verified = route.fit_at(sh.Point(*a.forward(r["lon"], r["lat"])))
        assert (
            not verified and fit["floor_m"] is None and fit["n"] == r["floor_stations"]
        )
