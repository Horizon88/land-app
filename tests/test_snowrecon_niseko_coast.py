import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_niseko_coast as run
import check_snowrecon_niseko_coast as check
from snowrecon_niseko_coast import sh, b, inputs, base


@pytest.fixture(scope="module")
def report():
    return b.read(inputs.NISEKO_COAST)


def test_report(report):
    check.validate(report)


@pytest.mark.parametrize(
    "cat,returns,warning",
    [
        (2, [2], True),
        (1, [2], False),
        (0.5, [2], False),
        (2, [1, 0.5], False),
        (2, [0.5, 1.000001], True),
    ],
)
def test_steep(cat, returns, warning):
    def path(y):
        return sh.LineString([(-1, y), (2, y)])

    result = base.avoid(
        sh.box(0, 0, 1, 1),
        dict(cat=path(cat), **{str(i): path(y) for i, y in enumerate(returns)}),
    )
    assert (result["verdict"] == "steep_warning") == warning


@pytest.mark.parametrize("width,review", [(4.99, True), (5, True), (5.01, False)])
def test_seam(width, review, report):
    assert (
        base.width(sh.box(0, 0, width, 10))
        <= report["rules"]["sliver_review_max_width_m"]
    ) == review


def test_edge_and_overlap(report):
    assert any(r["edge"] for _, t in run.groups(report) for r in t["rows"])
    for r in report["slivers"].values():
        assert any(v[2] <= 5 for v in r.values())
    assert (
        sum(
            r.get("prior_gate") == "geometry"
            for t in report["towns"].values()
            for r in t["rows"]
        )
        == 39
    )


def test_known_access():
    table = b.read("docs/snowrecon_access.json")
    selected = next(
        x
        for x in b.read("docs/snowrecon_plots.geojson")["features"]
        if x["properties"]["id"] in table["plots"]
        and x["geometry"]["type"] in ("Polygon", "MultiPolygon")
    )
    check.check_access(
        table, selected["properties"]["id"], sh.geometry.shape(selected["geometry"])
    )


def test_pins():
    for filename, pin in {
        "policy.json": "6d15d10349b83cf7420e4398f15b2843210e3aa26e5c9ef4988fc65ba3861beb",
        "tbar.py": "0b1a3f46ce6183316c489da2ffb8bdce443ff3ac46860a6e1b384c6e25f054cb",
        "lidar.py": "1da966f62f137630c288704766b6494db9eda2346cd116d28cea2718a87b8717",
    }.items():
        assert run.view.digest(run.ROOT / "scripts" / ("snowrecon_" + filename)) == pin


def test_network():
    with pytest.raises((ValueError, RuntimeError)):
        run.ring.allowed("https://www.geospatial.jp/ckan/")


def test_kuromatsunai(report):
    t = report["towns"]["黒松内町"]
    assert len(t["records"]) == 176
    assert sum(t["area_screen"]["reasons"].values()) == 148
    for scope in ("original", "with_reviews"):
        largest = max(x["maximum"]["area_m2"] for x in t["area_screen"][scope].values())
        assert round(largest, 2) == 26852.30


def test_return_binds(report):
    r = next(
        r for r in report["towns"]["積丹町"]["rows"] if r.get("prior_gate") == "road"
    )
    assert r["status"] == "fail"
    assert r["shortfalls"]["median"] == 150 - r["median"]
    assert r["shortfalls"]["road_m"] == r["road_m"] - 1000
