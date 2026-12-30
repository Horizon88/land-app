import hashlib
import sys
from pathlib import Path

import pytest
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_snowrecon_furano_rusutsu_fringe as check
import snowrecon_tbar as lift
import snowrecon_yubari_ring as run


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
    assert run.RULES["steep_buffer_m"] == 0 and run.LIMIT == 5


@pytest.mark.parametrize("height,allowed", [(145, True), (144.99, False)])
def test_discretion(height, allowed):
    result = run.mid.hb.review(
        {"Return median": (height, 150)}, floor="pass", other_gates=True
    )
    assert (result["tier"] == "discretion") == allowed


def test_local_pins():
    shared = run.ROOT / "scripts/snowrecon_moj2026.json"
    assert (
        hashlib.sha256(shared.read_bytes()).hexdigest()
        == "74f239931a43e64bb6262ef663deb703a00838ab7b2474017899f29a17861f60"
    )
    assert (
        "scripts/snowrecon_moj2026.json"
        not in (run.ROOT / "scripts/snowrecon_furano_rusutsu_fringe.py").read_text()
    )


def test_access():
    g = sh.geometry.shape(run.b.read(run.inputs.HB035_TOMAMU)["lots"][0]["geometry"])
    table = run.b.read("docs/snowrecon_access.json")
    selected = run.getting_there(g, table, "HB-035")
    assert len(selected) == 7
    for (place, km), slot in zip(selected.values(), [0, 1, 3, 5, 6, 9, 10]):
        index = table["plots"]["HB-035"][2 * slot]
        assert table["points"][index][1 if slot < 6 else 0] == place
        assert abs(km - table["plots"]["HB-035"][2 * slot + 1] / 10) < 0.051


def test_reconcile():
    check.check()


def test_town_gaps():
    d = run.b.read(run.inputs.FURANO_RUSUTSU_FRINGE)
    assert set(d["listed"]) == {"千歳市", "三笠市"}
    assert [len(d["queue"][n]["amx_gap"]) for n in check.run.TOWNS] == [155, 51, 5]
    if d["phase"] == "A":
        assert not d["sites"]
        t = d["towns"]["三笠市"]
        assert len(t["rows"]) == 2075
        assert all(r["gate"] == "coarse_relief" for r in t["rows"])
