import hashlib
import sys
from pathlib import Path

import pytest
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_snowrecon_legacy_rejudge as check
import snowrecon_legacy_rejudge as legacy
import snowrecon_tbar as lift
from snowrecon_legacy_rejudge import whole as run


@pytest.mark.parametrize(
    "widths,review",
    [
        ([4.99], True),
        ([5], True),
        ([5.01], False),
        ([1.7, 4.99], True),
        ([4.99, 5.01], False),
        ([5.0001], False),
        ([4.9999], True),
    ],
)
def test_boundary(widths, review):
    pieces = [sh.box(10 * i, 0, 10 * i + w, 15) for i, w in enumerate(widths)]
    diameter = run.width(sh.union_all(pieces))
    assert diameter == pytest.approx(max(widths), abs=0.001)
    assert (diameter <= run.LIMIT) == review


@pytest.mark.parametrize(
    "cat,returns,expected",
    [
        (2, [3], "steep_warning"),
        (0.5, [3], "fail"),
        (2, [0.5, 0.9], "fail"),
        (2, [0.5, 3], "steep_warning"),
        (1, [2], "fail"),
        (2, [1], "fail"),
        (1.0000001, [1.0000001], "steep_warning"),
    ],
)
def test_steep(cat, returns, expected):
    line = lambda y: sh.LineString([(-1, y), (2, y)])
    paths = {str(i): line(y) for i, y in enumerate(returns)}
    assert (
        run.base.avoid(sh.box(0, 0, 1, 1), dict(paths, cat=line(cat)))["verdict"]
        == expected
    )


def test_defaults():
    assert run.base.terrain.SUSTAINED_M == run.inputs.STEEP_LIMIT == 100
    assert (
        lift.TBAR_MIN_LEN,
        lift.TBAR_MAX_LEN,
        lift.TBAR_MIN_GAIN,
        lift.TBAR_MIN_AVG,
        lift.TBAR_MAX_AVG,
        lift.TBAR_MAX_PITCH,
        lift.TBAR_MAX_CROSS,
    ) == (300, 1200, 80, 8, 27, 30, 8)
    assert (
        hashlib.sha256(
            (run.ROOT / "scripts/snowrecon_policy.json").read_bytes()
        ).hexdigest()
        == "6d15d10349b83cf7420e4398f15b2843210e3aa26e5c9ef4988fc65ba3861beb"
    )
    for name, digest in {
        "tbar": "0b1a3f46ce6183316c489da2ffb8bdce443ff3ac46860a6e1b384c6e25f054cb",
        "lidar": "1da966f62f137630c288704766b6494db9eda2346cd116d28cea2718a87b8717",
    }.items():
        assert (
            hashlib.sha256(
                (run.ROOT / f"scripts/snowrecon_{name}.py").read_bytes()
            ).hexdigest()
            == digest
        )


def test_mismatch():
    assert legacy.check_lots(["missing"], {}, {}) == "fingerprint_unresolved"


def test_access():
    table = legacy.b.read("docs/snowrecon_access.json")
    g = sh.geometry.shape(
        legacy.b.read(legacy.inputs.HB035_TOMAMU)["lots"][0]["geometry"]
    )
    travel = legacy.travel(g, table)
    for key, slot in zip(
        ["airstrip", "public", "airline", "major", "town", "city50k", "city100k"],
        [0, 1, 3, 5, 6, 9, 10],
    ):
        assert travel[key][2] == table["plots"]["HB-035"][slot * 2]


def test_reconcile():
    check.check()


def test_scope_and_snow():
    d = legacy.b.read(legacy.REPORT)
    assert len(d["out_of_scope"]) == 246
    stops = [r for r in legacy.all_rows(d) if r["status"] == "snow"]
    assert len(stops) == 33
    for r in stops:
        figures = r["metrics"]["snow_figures"]
        for src in ("G02-12", "G02-22"):
            v = figures[src]
            assert v["pass_cm"] > v["floor_cm"] > v["depth_cm"]
            assert v["pass_gap_cm"] > v["shortfall_cm"] == -v["margin_cm"]


def test_every_serialized_travel_copy_matches_current_inventory():
    doc = legacy.b.read(legacy.REPORT)
    table = legacy.b.read("docs/snowrecon_access.json")

    def copies(value):
        if isinstance(value, dict):
            if "travel" in value:
                yield value
            for child in value.values():
                yield from copies(child)
        elif isinstance(value, list):
            for child in value:
                yield from copies(child)

    seen = set()
    for row in copies(doc):
        geometry = sh.union_all(
            [sh.geometry.shape(doc["lots"][k]["geometry"]) for k in row["lots"]]
        )
        key = legacy.c.digest(geometry)
        assert row["travel"] == legacy.travel(geometry, table)
        assert row["travel"] == doc["cards"][key]["travel"]
        seen.add(key)
    assert seen == set(doc["cards"])
