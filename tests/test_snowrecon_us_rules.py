import json
import numpy as np
import pytest
import shapely as sh
from rasterio.transform import from_origin
from scripts import snowrecon_us_rules as rules

ON = dict(steep_review=True, lidar_required=True, overlap_strip_m=5)
HIGH = [450, 450, 160]
CAT = [[50, 450, 0], HIGH]
RETURN = [HIGH, [450, 50, 0]]
GRID = from_origin(0, 500, 100, 100)


def row():
    return dict(
        vert_above_floor_m=160,
        ski_ac_above_floor=100,
        road_m=0,
        steep_sustained=True,
        return_15_25_m=160,
        transport=True,
        models={rules.gates.CFG["active"]: {"days_without_refill": 4}},
        score=80,
        route_geometry=dict(cat=CAT, high_point=HIGH, returns=[RETURN]),
    )


def run(r, i=2, j=2):
    mask = np.zeros((5, 5), bool)
    mask[i, j] = True
    return rules.evaluate(r, flags=ON, sustained_mask=mask, grid=GRID)


def test_avoidance_needs_both_complete_lines():
    r = row()
    v = run(r)
    assert v["tier"] == "pass" and v["gates"]["steep"]["review"] and v["score"] == 60
    assert run(r, 0, 2)["tier"] == run(r, 2, 4)["tier"] == "fail"
    assert run(dict(r, route_geometry=None))["tier"] == "fail"
    for patch in (
        dict(cat=[]),
        dict(returns=[]),
        dict(high_point=[451, 450, 160]),
        dict(cat=[[150, 450, 0], HIGH]),
        dict(returns=[[HIGH, [450, 50, 10.00001]]]),
        dict(returns=[[HIGH, [450, 200, 0]]]),
    ):
        assert (
            run(dict(r, route_geometry=dict(r["route_geometry"], **patch)))["tier"]
            == "fail"
        )
    assert (
        run(
            dict(
                r,
                route_geometry=dict(
                    r["route_geometry"], returns=[RETURN, [HIGH, [50, 450, 0]]]
                ),
            ),
            2,
            4,
        )["tier"]
        == "pass"
    )
    assert rules.evaluate(r)["tier"] == "fail"


def test_discretion():
    assert run(dict(row(), vert_above_floor_m=145))["tier"] == "discretion"
    assert run(dict(row(), vert_above_floor_m=144.999999))["tier"] == "fail"
    assert run(dict(row(), vert_above_floor_m=145, road_m=1001))["tier"] == "fail"
    assert (
        run(
            dict(
                row(),
                vert_above_floor_m=145,
                models={rules.gates.CFG["active"]: {"days_without_refill": None}},
            )
        )["tier"]
        == "unverified"
    )


@pytest.mark.parametrize(
    "width,kind,ok",
    [
        (3, "PRIVATE", True),
        (5, "Taxable", True),
        (6, "PRIVATE", False),
        (3, "NO DATA", False),
        (3, "Allotment", False),
        (3, "Native Allotment", False),
        (3, None, False),
    ],
)
def test_strip(width, kind, ok):
    p = sh.box(0, 0, 100, 100)
    fee = sh.STRtree([sh.box(-10, 0, width, 100)])
    assert rules.public_excluded(p, fee, ("CLASS", kind)) == (True, None)
    excluded, d = rules.public_excluded(p, fee, ("CLASS", kind), flags=ON)
    assert excluded is not ok
    assert d["overlap_m2"] == 100 * width and d["max_width_m"] == pytest.approx(
        width, abs=0.0001
    )
    assert not rules.public_overlap_ok(p, fee.geometries[0], 5, ("UNKNOWN", "PRIVATE"))[
        0
    ]


def test_union_and_lidar():
    p = sh.box(0, 0, 100, 100)
    assert rules.public_excluded(
        p,
        sh.STRtree([sh.box(0, 0, 3, 100), sh.box(3, 0, 6, 100)]),
        ("CLASS", "PRIVATE"),
        flags=ON,
    )[0]
    name = "USGS_1M_12_x43y453_UT_2023SaltLakeCo_C24.tif"
    lonlat = rules.Transformer.from_crs(32612, 4326, always_xy=True).transform
    poly = rules.transform(lonlat, sh.box(431000, 4521000, 432000, 4522000))
    r = dict(row(), steep_sustained=False, geometry=sh.geometry.mapping(poly))
    for status, expected in {
        None: "pending_lidar",
        "no_lidar": "pending_lidar",
        "fails_on_lidar": "fails_on_lidar",
        "weakened": "discretion_on_lidar",
        "confirmed": "pass",
        "confirmed_with_steep_review": "pass",
    }.items():
        v = rules.evaluate(dict(r, lidar_check=status), flags=ON, tiles=[name])
        assert v["tier"] == expected
        assert (
            rules.apply_lidar({"tier": "pass"}, True, {"status": status})["tier"]
            == expected
        )
    for names in ([], None, ["unknown"]):
        assert rules.evaluate(r, flags=ON, tiles=names) == rules.gates.evaluate(r)
    assert rules.coverage(poly, []) is False and rules.coverage(poly, None) is None
    assert rules.apply_lidar({"tier": "discretion"}, True, None)["tier"] == "discretion"


@pytest.mark.parametrize(
    "deck", ["clearwater", "id-sweep", "mtidwy-assemblies", "pnw-sweep", "wy-sweep"]
)
def test_published_bytes(deck):
    assert not any(rules.FLAGS.values())
    path = rules.US / deck / "index.json"
    data = json.loads(path.read_bytes())["rows"]
    before = json.dumps(data, allow_nan=False).encode()
    assert data
    for r in data:
        r["calibration"].update(rules.evaluate(rules.inputs(r)))
    assert json.dumps(data, allow_nan=False).encode() == before


def test_report_and_sweet_grass():
    d = json.loads(rules.OUT.read_bytes())
    card = d["benchmark"]
    assert set(card["lots"]) == rules.TRIO and card["review"]
    assert (
        card["sustained_cells_touched"]["cat"]
        == card["sustained_cells_touched"]["return"]
        == 0
    )
    assert (
        card["after"] == "confirmed_with_steep_review"
        and card["original_lidar_check"] == "fails_on_lidar"
    )
    assert d["defaults"] == rules.FLAGS and d["simulation"] == ON
    seen = set()
    for state, buckets in d["states"].items():
        for bucket, ids in buckets.items():
            assert d["counts"][state][bucket] == len(ids)
            for key in ids:
                item = d["rows"][key]
                assert key not in seen and item["state"] == state
                seen.add(key)
                if bucket == "pass_to_pending_lidar":
                    assert item["before"] == "pass" and item["after"] == "pending_lidar"
                    assert item["coverage_1m"] is True and d["tnm"]["tiles_by_id"][key]
                    assert item.get("lidar_check") in (None, "no_lidar")
                if bucket == "pass_to_fails_on_lidar":
                    assert item["lidar_check"] == item["after"] == "fails_on_lidar"
                if bucket == "pass_to_discretion_on_lidar":
                    assert (
                        item["lidar_check"] == "weakened"
                        and item["after"] == "discretion_on_lidar"
                    )
                    miss = item["lidar_shortfall"]
                    assert -5 <= miss["margin"] == miss["value"] - miss["threshold"] < 0
                if bucket == "unchanged":
                    assert item["before"] == item["after"]
    assert seen == set(d["rows"])
    for bucket, n in {
        "pass_to_pending_lidar": 170,
        "pass_to_fails_on_lidar": 95,
        "pass_to_discretion_on_lidar": 3,
    }.items():
        assert sum(state[bucket] for state in d["counts"].values()) == n
    assert set(d["tnm"]["tiles_by_id"]) == {
        k for k, v in d["rows"].items() if v["before"] == "pass"
    }


def test_offline_coverage_replay():
    d = json.loads(rules.OUT.read_bytes())
    for _, _, key, row in rules.rows():
        if key not in d["tnm"]["tiles_by_id"]:
            continue
        item = d["rows"][key]
        actual = rules.coverage(
            rules.shape(row["geometry"]), d["tnm"]["tiles_by_id"][key]
        )
        assert actual is item["coverage_1m"]
        assert (
            rules.apply_lidar(
                {"tier": item["before"]}, actual, item.get("lidar_check")
            )["tier"]
            == item["after"]
        )


def test_steep_only_requires_lidar_routes_and_all_other_gates():
    gates = {
        key: {"pass": key != "steep"}
        for key in ("steep", "floor", "road", "transport", "capacity", "intermediate")
    }
    check = dict(
        status="fails_on_lidar",
        failed={"steep": -1},
        gates=gates,
        cat=dict(polyline=CAT, grade_deg=[20], vertical_m=160),
        return_line=dict(polyline=list(reversed(CAT)), grade_deg=[-20], vertical_m=160),
        sustained_cells_touched={"cat": 0, "return": 0},
    )
    assert rules.lidar_status(check) == "fails_on_lidar"
    assert rules.lidar_status(check, steep_review=True) == "confirmed_with_steep_review"
    for patch in (
        dict(cat=None),
        dict(return_line=None),
        dict(failed={"steep": -1, "road": -1}),
        dict(gates=dict(gates, capacity={"pass": None})),
        dict(sustained_cells_touched={"cat": 1, "return": 0}),
        dict(sustained_cells_touched={"cat": 0}),
    ):
        assert (
            rules.lidar_status(dict(check, **patch), steep_review=True)
            == "fails_on_lidar"
        )
