"""Station agreement, single-point gates and read-only replay evidence."""
import inspect
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
from rasterio.transform import from_origin
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_restation as r
    import snowrecon_tbar as tbar

b = r.b


def test_unique_grids_and_no_chain():
    group = [(i, 0, 0, 150) for i in range(11)]
    group += [(0, 1, 0, 180), (11, 10, 0, 151), (12, 20, 0, 165)]
    assert next(b.lidar.station_votes(group))[1] == 12
    assert not list(b.lidar.station_votes([(0, 0, 0, 149)]))


def test_components_and_coverage(monkeypatch):
    # Two disconnected 20-degree strips with distinct low cells on all grids.
    calls = []
    def sample(g, raw, src, step, offset):
        calls.append((step, offset))
        z = np.tile(np.arange(240)*step*.36, (20, 1))
        inside = np.ones_like(z, dtype=bool)
        inside[7:13] = False
        return z, from_origin(0, 100, 1, 1), inside
    monkeypatch.setattr(b.lidar, "resample", sample)
    monkeypatch.setattr(b.core, "transformer", lambda *_: lambda x,y: (x,y))
    g = sh.box(0, 0, 100, 100)
    assert not b.lidar.stations(g, source=(None, None, .999))
    result = b.lidar.stations(g, source=(None, None, 1))
    assert len(set(calls)) == 16
    assert len({tuple(c["point"]) for c in result}) == 2
    assert all(c["votes"] == 16 for c in result)


@pytest.mark.parametrize("distance,blocked", [(1000, False), (1000.001, True)])
def test_all_gates_use_nearest_station(monkeypatch, distance, blocked):
    assert inspect.signature(b.screen).parameters["station"].default == "coarse"
    g = sh.box(0, 0, 10, 10)
    far, near = [2, 3], [4, 5]
    def verify(*args, evidence, **kw):
        evidence.update(grid=np.arange(4).reshape(2,2), inside=np.ones((2,2), bool),
                        dst=from_origin(0, 10, 1, 1))
        return dict(return_msr=dict(median=150, p25=135), coverage_ratio=1,
                    dem1a_sha256=None, graded_3m=None, graded_5m=None, relief_1a=160, sustained_1a=False)
    monkeypatch.setattr(b.lidar, "prefetch", lambda _: None)
    monkeypatch.setattr(b.lidar, "surface", lambda _: None)
    monkeypatch.setattr(b.lidar, "verify", verify)
    monkeypatch.setattr(b.lidar, "stations", lambda *a, **k: [dict(point=pt, votes=12) for pt in [far,near]])
    monkeypatch.setattr(b, "access", lambda pt, *_: (distance if pt==near else 1200, far))
    monkeypatch.setattr(b, "filter_lots", lambda *args: ([], []))
    monkeypatch.setattr(b, "status", lambda *args: "none")
    with patch.object(b, "floor", return_value="pass") as snow, \
         patch.object(r.bst, "cat_route", return_value={"feasible":True}) as cat, \
         patch.object(r.bst, "lift_line", return_value=({}, sh.LineString([near, far]))) as lift:
        failures, record = b.screen("test", g, {}, [], [], [None]*6, station="dem1a_msr")
    assert ("road" in failures) == blocked
    assert record["station"] == near == snow.call_args.args[1] == lift.call_args.args[-1]
    assert lift.call_args.kwargs["fixed_base"]
    assert cat.call_args_list[0].args[0] == near == cat.call_args_list[1].args[1]


def test_lift_cannot_move_base():
    lot = sh.box(0, 0, 600, 100)
    assert tbar.search(lot, lambda p:p[...,0]*.25, (1,50), fixed_base=True) is None
    lift = tbar.search(lot, lambda p:p[...,0]*.25, (20,50), fixed_base=True)
    assert list(lift[1][0]) == [20,50]


def test_published_inventory():
    data = b.read(r.inputs.BATCH)
    report = b.read(r.inputs.RESTATION)
    assert set(report["controls"]) == set(b.read(r.inputs.POLICY_REPORT)["verified_ids"])
    assert all(data["plots"][pid]["road_m"] == d for pid,d in report["controls"].items())
    for row in report["rows"]:
        if row["source"] == "near":
            old = data["near_misses"][row["row"]]
            assert old["road_m"] == row["previous_m"] and old["failed"] == "road"
        assert (row["lane"] == "verify-doyu") == (row["town"] in b.VERIFY_TOWNS)
        for a in row["attempts"]:
            if a["failed"] == ["consensus"]:
                assert a["max_votes"] < 12 and "station" not in a
                assert not a["owned_access"]
