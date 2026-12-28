"""Synthetic connectivity and budget checks, independent of source archives."""
import sys
from pathlib import Path
from unittest.mock import patch

import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1]/"scripts"), *sys.path]):
    import snowrecon_components as c


def test_dogleg_and_barrier():
    # The highest adjacent lot is a dead end. The lower elbow reaches the top.
    heights = [0, 100, 80, 160]
    edges = [(0, 1), (0, 2), (2, 3)]
    assert max((1, 2), key=heights.__getitem__) == 1
    assert c.groups(range(4), edges) == [[0, 1, 2, 3]]
    assert c.groups([0, 1, 3], [(0, 1)]) == [[0, 1], [3]]


def test_limit_is_explicit():
    budget = c.Budget(tiles=2, components=2)
    assert budget.reserve({1, 2})
    assert not budget.reserve({3})
    assert budget.reserve({1})
    assert not budget.reserve({1})
    assert budget.used == 2


def test_dogleg_dem_and_protection_split(monkeypatch):
    import numpy as np
    # A 19-degree plane climbs through a switch in parcel direction.
    # The higher immediate branch dead-ends after 90 vertical metres.
    y, x = np.indices((170, 170))
    dem = (x + y).astype(float) * 1.25
    start = (x < 30) & (y < 20)
    branch = (x < 30) & (y >= 20) & (y < 50)
    elbow = (x >= 30) & (x < 50) & (y < 20)
    end = (x >= 40) & (x < 50) & (y >= 20)
    assert dem[branch].max() > dem[elbow].max()
    assert c.b.lidar.diagnose(dem, start | branch, 5)[1] < 150
    assert c.b.lidar.diagnose(dem, start | branch | elbow | end, 5)[1] >= 150
    lots = [sh.box(i*100, 0, (i+1)*100, 100) for i in range(3)]
    empty = sh.STRtree([])
    clear, ski = c.bst.roles(lots, sh.STRtree([lots[1]]), empty, empty)
    assert clear == [0, 2] and ski == [1]
    monkeypatch.setattr(c.b.core, "to_metres", lambda g, crs: g)
    assert c.groups(clear, c.b.graph([lots[i] for i in clear], empty)) == [[0], [2]]


def test_minimum_connected_trim_and_regate(monkeypatch):
    monkeypatch.setattr(c.b.core, "to_metres", lambda g, crs: g)
    lots = [sh.box(i*100, 0, (i+1)*100, 100) for i in range(5)]
    band = sh.box(5, 5, 190, 95)
    empty = sh.STRtree([])
    assert next(c.trims(lots, empty, band, None)) == [0, 1, 2]
    monkeypatch.setattr(c, "corridor", lambda g, info: band)
    monkeypatch.setattr(c, "tiles", lambda g: set())
    def check(name, base, upper, indices, pistes, stats, **kwargs):
        assert len(base) == 3 and not upper
        for gate in ("coverage", "road", "floor", "relief"):
            stats[gate] += 1
    monkeypatch.setattr(c.bst, "evaluate", check)
    outcome, candidate = c.retest("fixture", [(g, {}, None) for g in lots], range(5),
                                  sh.union_all(lots), {}, [empty], empty, c.Budget(), False)
    assert outcome["gate"] == "return" and candidate is None


def test_report_and_closed_schema():
    import pytest
    from scripts import check_snowrecon_privacy as privacy
    data = c.inputs.cached_payload(c.inputs.COMPONENTS)
    c.validate(data, {}, {})
    privacy.check_components(data)
    town = next(iter(data["towns"].values()))
    town["rows"][0]["owner"] = "forbidden"
    with pytest.raises(ValueError):
        privacy.check_components(data)
    town["msr"] += 1
    with pytest.raises(ValueError):
        c.validate(data, {}, {})


def test_determinism_and_remaining():
    assert c.groups([4, 2, 3, 1], [(2, 0), (1, 3)]) == [[1, 2], [3, 4]]
    assert c.funnel([{"gate": "limit"}, {"gate": "coverage", "dem1a": "fixture"}])["limit"] == 1


def test_run76_verdict_regression():
    """Explicit opt-in because this reads the pinned MOJ archives and DEM cache."""
    import os
    import pytest
    if not os.environ.get("SNOWRECON_REPLAY_GROWN"):
        pytest.skip("use --regression or set SNOWRECON_REPLAY_GROWN=1")
    with patch.object(sys, "argv", ["snowrecon_components.py", "--regression"]):
        c.main()


def test_hold_back_incomplete_evidence():
    import pytest
    data = c.inputs.cached_payload(c.inputs.COMPONENTS)
    row = next(r for t in data["towns"].values() for r in t["rows"] if r.get("msr"))
    row["coverage"] = 0
    with pytest.raises(ValueError, match="coverage"):
        c.validate(data, {}, {})


def test_component_does_not_use_bounded_bst_path(monkeypatch):
    from collections import Counter
    b = c.b
    monkeypatch.setattr(b.core, "local_crs", lambda g: None)
    monkeypatch.setattr(b.core, "to_metres", lambda g, crs: g)
    monkeypatch.setattr(b, "ski_overlap", lambda *a: False)
    monkeypatch.setattr(b, "status", lambda *a: "none")
    monkeypatch.setattr(b, "read", lambda *a: {"accept_bounded_voids": True})
    monkeypatch.setattr(b.lidar, "prefetch", lambda *a: None)
    monkeypatch.setattr(b.lidar, "verify", lambda *a, **kw: dict(
        coverage_ratio=b.lidar.MIN_COVERAGE, terrain_basis="dem5a (no lidar)",
        relief_1a=None, graded_3m=None, graded_5m=None, dem1a_sha256=None))
    def bounded(*args, **kwargs):
        raise AssertionError("component entered bounded BST publication")
    monkeypatch.setattr(b.lidar, "verify_bounded", bounded)
    stats = Counter()
    assert c.bst.evaluate("fixture", [(sh.box(0, 0, 200, 200), {}, None)], [], [], None,
                          stats, component={"graded": False},
                          trim=dict(lane="component", region="Shiribeshi")) is None
    assert stats["partial_coverage"] == 1 and c.reason(stats) == "coverage"


def test_component_cells_follow_active_grid():
    data = c.inputs.cached_payload(c.inputs.COMPONENTS)
    screens = set.union(*(c.b.scan.TARGET_SCREENS[k] for k in c.b.NORTH_KINDS))
    cells = c.b.read(c.inputs.GRID)["cells"]
    for town, summary in data["towns"].items():
        assert summary["cells"] == sum(len(r["codes"]) for r in cells if r["town"] == town
                                       and r["active"] == "pass" and r["screen"] in screens)


def test_compare_keeps_trim_verdict_on_cache_hits(monkeypatch, capsys):
    base = [(sh.box(0, 0, 1, 1), {}, None)]
    monkeypatch.setattr(c, "windows", lambda *args, **kwargs: [])
    monkeypatch.setattr(c, "source_data", lambda ws: [("fixture", base, {}, [None, None], None, None)])
    monkeypatch.setattr(c, "replay", lambda *a: [(k, base, "return", None) for k in ("1", "2")])
    monkeypatch.setattr(c.b.scan, "zone", lambda *a: base[0][0])
    monkeypatch.setattr(c.b, "filter_lots", lambda *a: ([0], []))
    monkeypatch.setattr(c.b, "ski_overlap", lambda *a: False)
    monkeypatch.setattr(c.b, "status", lambda *a: "none")
    monkeypatch.setattr(c.b, "graph", lambda *a: [])
    monkeypatch.setattr(c, "tiles", lambda *a: set())
    monkeypatch.setattr(c.b.lidar, "prefetch", lambda *a: None)
    monkeypatch.setattr(c.b.lidar, "verify", lambda *a, **kw: dict(return_msr=dict(median=150, p25=135)))
    with patch.object(c, "retest", return_value=({"gate": "floor"}, None)) as retest:
        c.compare("fixture")
    retest.assert_called_once()
    assert capsys.readouterr().out.count("True [150, 135] trim floor") == 2


def test_grid_stamp_ignores_only_daily_age(tmp_path):
    import json
    from scripts.shards import encode_view
    from scripts import snowrecon_inputs as inputs
    manifest = tmp_path / inputs.VIEW_MANIFEST
    manifest.parent.mkdir(parents=True)
    cards = c.b.read("docs/" + c.b.read(inputs.VIEW_MANIFEST)["views"]["snowrecon"]["path"])
    card = next(r for r in cards if r.get("deck") != "hokkaido-batch" and "days_on_market" in r)

    def stamp():
        view, raw = encode_view(cards)
        (tmp_path / "docs" / view["path"]).write_bytes(raw)
        manifest.write_text(json.dumps({"views": {"snowrecon": view}}))
        return inputs.stamp([inputs.VIEW_MANIFEST], tmp_path)

    baseline = stamp()
    card["days_on_market"] += 1
    assert stamp() == baseline
    card["lat"] = None
    assert stamp() != baseline


def test_batch_daily_history_is_closed():
    import pytest
    from scripts.check_snowrecon_privacy import checked_hb_history
    history = dict(first_seen="2026-12-28", days_on_market=0, price_drops=[], total_drop_pct=0)
    assert checked_hb_history(dict(history, another_field=True)) == {"another_field": True}
    for invalid in ({"price_drops": ["text"]}, {"first_seen": "text"}, {"days_on_market": True},
                    {"total_drop_pct": False}, {"days_on_market": -1}):
        with pytest.raises(ValueError):
            checked_hb_history(dict(history, **invalid))
    with pytest.raises(ValueError):
        checked_hb_history({"first_seen": history["first_seen"]})
