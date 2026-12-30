from pathlib import Path
import sys
from copy import deepcopy

import numpy as np
import pytest
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_sweetgrass_niseko as run
from check_snowrecon_sweetgrass_niseko import check


@pytest.mark.parametrize(
    "cat,down,result",
    [
        (11, 20, "steep_warning"),
        (11, 0, "fail"),
        (0, 11, "fail"),
        (0.000001, 0.000001, "steep_warning"),
        (1, -1, "fail"),
    ],
)
def test_direct_contact(cat, down, result):
    patch = sh.box(0, 0, 5, 5)
    paths = {name: sh.LineString([(-20, -y), (20, -y)]) for name, y in (("cat", cat), ("natural", down))}
    assert run.avoid(patch, paths)["verdict"] == result


def test_cat_and_one_clear_descent_required():
    mask = sh.box(0, 0, 5, 5)
    hit = sh.LineString([(-1, 1), (6, 1)])
    clear = sh.LineString([(-1, -1), (6, -1)])
    paths = dict(cat=clear, return_track=hit, graded_5m_track=clear)
    assert run.avoid(mask, paths)["verdict"] == "steep_warning"
    assert run.avoid(mask, dict(paths, cat=hit))["verdict"] == "fail"
    assert run.avoid(mask, dict(paths, graded_5m_track=hit))["verdict"] == "fail"
    for missing in (dict(cat=clear), dict(natural=clear), dict(cat=clear, natural=sh.LineString())):
        assert run.avoid(mask, missing)["verdict"] == "fail"


def test_live_gate_unchanged():
    grid = np.tile(np.arange(110, dtype=float), (8, 1))
    metrics, masks = run.terrain.diagnose(grid, np.ones_like(grid, bool), 1, "synthetic")
    assert metrics["steep_sustained"] and masks["steep"].any()
    assert run.terrain.SUSTAINED_M == 100 and run.inputs.STEEP_LIMIT == 100
    assert "steep_avoid_buffer_m" not in run.RULES


def test_adjoining_edge_gap_and_corner():
    core = sh.box(0, 0, 10, 10)
    crs = run.core.local_crs(core)

    def geo(g):
        return run.core.from_metres(g, crs)

    # Synthetic geometry only. Use the same local CRS chosen by the graph.
    g = geo(sh.box(500000, 1000, 500010, 1010))
    parts = [
        (p, None, None)
        for p in [
            g,
            geo(sh.box(500010, 1000, 500020, 1010)),
            geo(sh.box(500010, 1010, 500015, 1015)),
            geo(sh.box(500025, 1000, 500035, 1010)),
        ]
    ]
    index = sh.STRtree([p[0] for p in parts])
    road = sh.STRtree([geo(sh.LineString([(500010, 1000), (500025, 1000)]))])
    assert set(run.graph_for(g, index, parts, sh.STRtree([]))) == {1}
    assert set(run.graph_for(g, index, parts, road)) == {1, 3}


def test_one_shortfall_only():
    assert run.vertical(dict(relief_1a=150, median=145, p25=135))[1]["shortfall_m"] == "5"
    assert run.vertical(dict(relief_1a=150, median=145, p25=134)) == (None, None)


def test_bundle():
    report = run.b.read(run.inputs.SWEETGRASS_NISEKO)
    check(report)
    trials = {t["outline"][:12]: t for t in report["trials"] if t.get("outline")}
    single = trials["3947a77535e0"]
    assert single["status"] == "steep_warning" and single["live"] == "steep"
    assert single["outline"] in report["sites"] and single["outline"] not in run.packet(report)
    assert trials["1dc6539b2449"]["gate"] == "steep"
    for key in ("26b1b0510888", "3584d4bf0478"):
        assert trials[key]["selection"] == "base_only_addition"
        assert trials[key]["outline"] not in report["sites"]
    changed = deepcopy(report)
    changed["rows"].pop()
    with pytest.raises(ValueError, match="ledger"):
        check(changed)
    with pytest.raises(ValueError, match="selection"):
        check(dict(report, sites=[]))


def test_host_restriction():
    with pytest.raises(ValueError):
        run.native.allowed("https://www.geospatial.jp/")
