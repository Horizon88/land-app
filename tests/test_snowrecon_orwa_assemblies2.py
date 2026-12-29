import sys
from pathlib import Path
from unittest.mock import patch

import pytest
import shapely as sh

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_orwa_assemblies2 as o
    from check_orwa_assemblies2 import check
    from check_snowrecon_privacy import check_us_metrics


def test_inventory():
    check(o.OUT, check_us_metrics)
    plan = o.read(o.OUT / "seeds.json")
    assert (
        plan["regeneration_sha256"]
        == "ffcb2df8e47c57a134684277fb4b1f83f61407f63e56e37d133f389ff76a587d"
    )
    assert [v["cell"] for v in plan["cells"]] == list(o.CELLS)
    assert (plan["totals"]["a"], plan["totals"]["b"]) == (17, 0)
    report = o.read(o.OUT / "report.json")
    assert report["areas"]["North Blues / Elkhorns"]["closed_under_r0"]
    assert (report["totals"]["passes"], report["totals"]["distinct_pass_sites"]) == (
        1,
        1,
    )


def test_old_tiers_and_decisions():
    assert (
        o.digest(
            {
                d: [(r["snowrecon_id"], r["tier"], r["passed"]) for r in o.a.deck(d)]
                for d in o.DECKS
            }
        )
        == "abe211631d3a09d702a781e98fb6a720f60b71fa40bc9db3d962d70152838410"
    )


def test_discretion():
    rows = [r for r in o.a.deck(o.SLUG) if r["tier"] == "discretion"]
    assert len(rows) == 3
    for r in rows:
        gates = r["calibration"]["gates"]
        assert all(g["pass"] is (k != "floor") for k, g in gates.items())
        assert r["passed"] is False and r["floor_m"] is not None
        gap = r["calibration"]["shortfall"]
        assert gap["value"] == r["vert_above_snowline_m"] == 148.12539652895566
        assert -o.us.CFG["discretion_margin_m"] <= gap["margin"] < 0


def test_exact_edges_and_cap():
    lots = {i: sh.box(i * 20, 0, i * 20 + 20, 20) for i in range(7)}
    assert o.growth.shared(lots[0], lots[1]) == 20
    assert not o.growth.connections([0, 1], {0: lots[0], 1: sh.box(20, 0, 40, 19.999)})
    chains = list(o.growth.grow([0], lots, lambda _: True, lambda _: 0))
    assert list(map(len, chains)) == [2, 3, 4, 5]
    assert not list(o.growth.grow([0], lots, lambda i: i != 1, lambda _: 0))


@pytest.mark.parametrize("layer", ["public", "tribal"])
def test_exclusion_before_growth(layer):
    region = sh.box(-1, -1, 61, 21)
    obstacle = sh.STRtree([sh.box(25, 5, 35, 15)])
    empty = sh.STRtree([])
    records = {
        ("41001", str(i)): {0: (None, sh.box(i * 20, 0, i * 20 + 20, 20))}
        for i in range(3)
    }
    with patch.multiple(
        o.p,
        counties=lambda: {"41001": ("Baker", region)},
        land=lambda: region,
        tribal=lambda: obstacle if layer == "tribal" else empty,
        public=lambda state: (obstacle if layer == "public" else empty, None),
    ):
        lots, counts = o.prev.private_parts(records)
    assert counts == {"private": 2, layer: 1}
    assert not list(
        o.growth.grow([next(iter(lots))], lots, lambda _: True, lambda _: 0)
    )


def test_public_boundary_does_not_double_count():
    poly = sh.box(0, 0, 20, 20)
    left = sh.box(-20, 0, 0, 20)
    assert o.frontage(poly, sh.STRtree([left, left]))["public_shared_m"] == 20
    assert (
        o.frontage(poly, sh.STRtree([sh.box(-21, 0, -1, 20)]))["public_shared_m"] == 0
    )
    assert o.frontage(
        poly, sh.STRtree([left, sh.box(0, 20, 20, 40), sh.box(20, 0, 40, 20)])
    )["inholding"]


@pytest.mark.parametrize(
    "code,fields",
    [
        ("41001", "MapTaxlot"),
        ("41061", "MapTaxlot,ORTaxlot"),
        ("41059", "map_tax"),
        ("41023", "MapTaxlot"),
        ("53015", "OBJECTID,COUNTY_NM,ORIG_PARCEL_ID,LANDUSE_CD"),
    ],
)
def test_request_fields(tmp_path, code, fields):
    with (
        patch.object(o, "WORK", tmp_path),
        patch.object(o, "guard"),
        patch.object(
            o.p,
            "counties",
            return_value={
                "41001": ("Baker", None),
                "41061": ("Union", None),
                "41059": ("Umatilla", None),
                "41023": ("Grant", None),
            },
        ),
        patch.object(
            o.p,
            "request",
            side_effect=[{"count": 1}, {"objectIds": [1]}, {"features": []}],
        ) as query,
        pytest.raises(ValueError, match="page"),
    ):
        o.fetch({"code": code, "cell": 185}, sh.box(-118, 45, -117.99, 45.01))
    assert query.call_args.kwargs["outFields"] == fields
