import hashlib
import json
from pathlib import Path
import sys
import pytest
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_yubari_ring as run
import snowrecon_tbar as lift
import check_snowrecon_yubari_ring as check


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
    assert run.status(dict(gate="eligible", review=["boundary"])) == "sliver_review"


def test_census():
    edges = {0: {1}, 1: {0, 2, 3}, 2: {1}, 3: {1}}
    records = {i: dict(area=area) for i, area in enumerate((29000, 300, 700, 699))}
    assert list(run.candidates(records, edges)) == [(0, 1, 2)]


def test_report():
    d = json.loads((run.ROOT / run.PRODUCT).read_bytes())
    check.validate(d)
    assert all(p["match"] for p in d["archives"].values())
    assert all(
        "sliver_review" != x["status"] or not x["blocks"]
        for x in d["rejudged"]["parcels"].values()
    )
    assert run.pack(run.unpack(d))["sites"] == d["sites"]


def test_guard():
    with run.native.guarded():
        with pytest.raises(ValueError):
            run.native.allowed("https://example.org/xyz/dem1a_png/17/1/1.png")
        run.native.allowed(
            run.native.PREFIX
            + next(iter(run.b.read(run.inputs.FEWLOT_FURANO)["controls"]))
            + ".png"
        )


def test_overlap_groups_follow_shared_lots_transitively():
    rows = [dict(id=i, lots=lots) for i, lots in enumerate(([0], [1], [0, 1], [2]))]
    assert run.overlap_groups(rows) == [[0, 1, 2], [3]]


def test_lookup_excludes_every_review():
    import csv

    data = json.loads((run.ROOT / run.inputs.YUBARI_RING_CARDS).read_bytes())
    rows = [x for t in data["towns"].values() for x in t["rows"]]
    with (run.ROOT / "data/snowrecon_yubari_ring.csv").open() as f:
        packet = list(csv.DictReader(f))
    assert {r["outline"] for r in packet} == {
        r["id"] for r in rows if r["status"] == "conditional"
    }
    assert all(r["lane"] == "verify-doyu" for r in packet)
    assert [int(r["lot_count"]) for r in packet] == sorted(
        int(r["lot_count"]) for r in packet
    )


def test_airstrip_selection():
    d = run.b.read(run.inputs.YUBARI_RING_CARDS)
    access = run.b.read("docs/snowrecon_access.json")
    sites = [x for t in d["towns"].values() for x in t["rows"]]
    assert sum(x["travel"]["strip"][0] == "Shinshinotsu Gliderport" for x in sites) == 36
    for x in sites:
        row = access["plots"][x["id"]]
        assert access["points"][row[0]][1] == x["travel"]["strip"][0]
        assert row[1] == round(x["travel"]["strip"][1] * 10)
