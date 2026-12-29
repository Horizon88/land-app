import re
import sys
from pathlib import Path
from unittest.mock import patch
import numpy as np
from shapely.ops import transform
import shapely as sh
from rasterio.transform import from_origin

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_bitterroot_base2 as b


def test_frozen_cards_and_diagnostics():
    assert (
        b.us.file_digest(b.ROOT / "index.json")
        == "c5c99a427945643792ad751bec4b9e8cc954c0f0f89db04f5bf50dbac3213ab9"
    )
    data = b.read(b.OUT)
    assert data["passes"] == 0 and data["diagnostic"]
    prior = {r["id"] for r in b.read(b.ROOT / "evidence/base_usfs.json")["rows"]}
    assert len(prior) == 12
    assert set(data["cards"]) == prior.union(b.PRIORITY)
    assert not any(data["sources"]["tribal"]["counts"].values())
    assert data["disk_bytes"]["peak"] <= 1.5 * 2**30
    assert data["sources"]["osv"]
    cards = b.plots()
    for key, r in data["cards"].items():
        assert r["original_12"] == (key in prior)
        assert r["tier"] == "base-usfs" and r["passed"] is False and r["diagnostic"]
        assert r["osv_status"] == "unknown" and r["wilderness_m"] > 0
        assert r["dem"] == "1m" and r["grid_m"] == 3
        (win,) = [w for w in data["sources"]["windows"] if key in w["keys"]]
        assert win["tiles"] and win["sha256"] == r["sha256"] and re.fullmatch("[a-f0-9]{64}", r["sha256"])
        f = r["floors"]
        assert f["R0"]["floor_m"] is None and f["R0"]["vert_above_floor_m"] is None
        assert f["R1"]["label"] == f["R2"]["label"] == "shadow"
        assert f["east_100"]["label"] == "diagnostic"
        assert r["reachable_public_ac"] <= r["public_ski_ac"]
        assert (
            b.us.capacity(r["reachable_public_ac"], r["reachable_vertical_m"], b.us.CFG["active"])[
                "days_without_refill"
            ]
            == r["days_without_refill"]
        )
        assert (
            b.verdict(
                r["public_return"],
                r["private_road"] if (r["transfer_gap_m"] or 0) <= 3 else None,
                r["public_vert_above_floor_m"],
                r["steep_run_m"],
                r["days_without_refill"],
                f["east_100"]["floor_m"],
            )
            == r["verdict"]
            == "not confirmed"
        )
        for name in ["public_return", "private_return", "private_road"]:
            route = r[name]
            if not route:
                continue
            line = transform(b.br.forward, sh.LineString(route["line"]))
            assert abs(line.length - route["length_m"]) < 0.001
            if name.startswith("private"):
                assert cards[key].covers(line)
            if name.endswith("return"):
                assert 15 <= route["min_deg"] <= route["max_deg"] <= 25
            else:
                assert route["max_deg"] <= 25 and r["road_distance_m"] == 0
    assert not re.search(r'"(?:owner|mail|situs|legal|address|value)[^"]*"\s*:', b.OUT.read_text(), re.I)


def test_exclusions_stop_reach_and_corner_cuts():
    grid = from_origin(0, 30, 3, 3)
    shape = (10, 20)
    z = np.tile(np.arange(20, dtype=float), (10, 1))
    for wild, tribal in [([sh.box(30, 0, 60, 30)], []), ([], [sh.box(30, 0, 60, 30)])]:
        mask = b.ev.eligible([sh.box(0, 0, 60, 30)], wild, tribal, shape, grid)
        assert not mask[:, 9:].any()
        d, _ = b.shortest(z, mask, [(3, 1)], 15, 35)
        assert d and all(i < 9 for j, i in d)
    corner = np.eye(2, dtype=bool)
    assert len(b.shortest(np.array([[0, 1], [1, 1.5]]), corner, [(0, 0)], 15, 25)[0]) == 1


def test_routing_and_verdict():
    z = np.tile(np.arange(24, dtype=float), (12, 1))
    mask = np.ones_like(z, dtype=bool)
    edge = mask.copy()
    edge[:, 1:] = False
    ret, _ = b.best_return(z, mask, edge, from_origin(0, 36, 3, 3), 15)
    assert ret["vertical_m"] == 23 and ret["length_m"] == 69
    # A graded pixel alone cannot make a nearly flat traverse intermediate.
    assert b.best_return(z * 0.1, mask, edge, from_origin(0, 36, 3, 3), 0) == (None, None)
    route = dict(vertical_m=150, start_m=2000)
    assert b.verdict(route, True, 160, 99, 3, 1900) == "confirmed"
    assert b.verdict(route, False, 160, 99, 3, 1900) == "weakened"
    assert b.verdict(route, True, 160, 100, 3, 1900) == "weakened"
    assert b.verdict(route, True, 160, 99, 3, 2100) == "not confirmed"
