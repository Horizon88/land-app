"""Sweep evidence, rule boundaries and regression controls. No external cache."""

from pathlib import Path
import sys
import pytest
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_honshu_sweep as sweep
from snowrecon_honshu_sweep import rules


def test_public_boundaries():
    assert rules.national(5.0, 5.0, False, 0) is None
    for a, b in [(5.0000001, 0), (0, 5.0000001)]:
        assert rules.national(a, b, False, 0) == "national_depth"
    assert rules.national(0, 0, False, 1e-12) == "protected_base"
    assert rules.national(0, 0, True, 0) == "contract_10m"
    assert rules.resort_land(0.10000001)


def test_exact_discretion_and_steep():
    assert rules.vertical(145, 150, 140) == (
        "discretion",
        [dict(metric="relief", value_m=145, shortfall_m=5)],
    )
    for triple in [(144.99, 150, 140), (149, 149, 140), (150, 149, 139)]:
        assert rules.vertical(*triple)[0] == "fail"
    for cat, ret in [(True, False), (False, False), (False, True)]:
        assert rules.steep(100, cat, ret) == "steep"
    assert rules.steep(100, True, True) == "steep_penalty"


def test_base_required():
    with pytest.raises(ValueError, match="lot count"):
        sweep.measure(None, range(6), None)
    base = sh.box(0, 0, 1, 1)
    assert sweep.low_stop(base, sh.Point(1.1, 0.5)) == "low_outside_base"
    assert sweep.low_stop(base, sh.Point(0.1, 0.5)) is None


def test_budget_is_explicit():
    rows, tiles = sweep.screen_options(
        type("Town", (), dict(code=None, usable=lambda *args: None))(), [[1], [2]], 0
    )
    assert not tiles
    assert rows == [dict(first_stop="deferred_budget")] * 2


def test_funnel_and_controls():
    data = sweep.inputs.cached_payload(sweep.OUT)
    sweep.check(data)
    assert {r["prior_stop"] for r in data["controls"].values()} == {"snow_fail_g02_22", "return"}
    assert (sweep.inputs.ROOT / sweep.PACKET).read_text() == sweep.packet(data["rows"])
    assert sweep.read(sweep.SOURCES)["moj"].keys() == data["towns"].keys()
    (edge,) = [r for r in data["rows"] if r["key"] == sweep.read(sweep.EDGE)["card"]["key"]]
    assert sorted((p["地番"], p["through"]) for p in edge["parcels"]) == [
        ("622-1", True),
        ("622-2", False),
    ]
    edge["parcels"][0]["owner"] = "injected"
    with pytest.raises(ValueError):
        sweep.check(data)


def test_honshu_picks_and_distances():
    import snowrecon_access as access

    picks = sweep.read(Path(__file__).parent / "fixtures/honshu_picks.json")
    cards = sweep.inputs.cached_payload(sweep.inputs.HONSHU_ORDER)["cards"]
    rejected = cards["HON-010"]
    expected = picks["HON-010"]
    assert rejected["order"] == len(cards) and rejected["unscored_reason"]
    assert rejected["operating_resort"]["short_ja"] == expected["resort"]
    assert [x["value"] for x in rejected["fails"]] == [
        expected["national"],
        expected["protection"],
        expected["status"],
    ]
    edge = sweep.inputs.cached_payload(sweep.EDGE)["card"]
    lead = picks[edge["id"]]
    assert cards[edge["id"]]["order"] == 1
    assert edge["registry"] == lead["registry"]
    assert [x["地番"] for x in edge["lots"]] == lead["lots"]
    assert all(edge["rule_refresh"]["morioka"][k] > 0 for k in ("great_circle_km", "road_km"))
    data = sweep.read("docs/snowrecon_access.json")
    refs = data["plots"][edge["id"]]
    origin = access.origin(
        dict(type="GeometryCollection", geometries=[p["geometry"] for p in edge["lots"]])
    )
    assert len(refs) == 22
    for index, distance in zip(refs[::2], refs[1::2]):
        assert round(10 * access.distance(origin, data["points"][index][-2:])) == distance


def test_resort_and_building_screen():
    from snowrecon_honshu_resume import lot_screen

    # The geographic index includes closed areas too. Never infer clearance from status.
    for status in ("operating", "closed"):
        feature = sh.box(0, 0, 1, 1)
        area = rules.share(feature, sh.STRtree([feature]))
        assert rules.resort_land(area), status
    edge = sweep.read(sweep.EDGE)["card"]
    poly = sh.geometry.shape(edge["lots"][0]["geometry"])
    screen = lot_screen(poly, {"osm": [poly], "gsi": None}, 0)
    assert screen["built_on"] and screen["osm"]["area_m2"] > 0
    assert lot_screen(poly, {"osm": None, "gsi": None}, 0)["built_on"] == "unknown"


def test_steep_addition_keeps_pass():
    card = sweep.read(sweep.EDGE)["card"]
    original = dict(
        key=card["key"],
        code=card["code"],
        parcels=card["lots"],
        tier="pass",
        median_m=card["cut"]["robustness"]["median_m"],
    )
    other = next(
        p
        for p in card["site"]["lots"].values()
        if p["地番"] not in {q["地番"] for q in original["parcels"]}
    )
    added = dict(
        original,
        key="extended",
        parcels=original["parcels"] + [other],
        warning=rules.steep(101, True, True),
    )
    sweep.select([original, added])
    assert added["warning"] == "steep_penalty"
    assert original["site"] == "HON-EDGE-01" and added["selected"] == original["key"]
