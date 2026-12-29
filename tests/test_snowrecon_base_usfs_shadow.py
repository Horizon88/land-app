import json
from pathlib import Path
import re
import sys
from unittest.mock import patch
import numpy as np
import pytest
from affine import Affine
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_base_usfs_shadow as d


@pytest.mark.parametrize("kind", ["wilderness", "tribal"])
def test_excluded_pixels_and_halo_cannot_change_metrics(kind):
    # 20° fall line toward the parcel. Alter every excluded elevation.
    shape = (84, 44)
    grid = Affine(10, 0, 0, 0, -10, 840)
    fee = [sh.box(20, 120, 420, 800)]
    barrier = sh.box(150, 240, 230, 620)
    wild = [barrier] if kind == "wilderness" else []
    tribal = [barrier] if kind == "tribal" else []
    parcel = d.ev.pixels([sh.box(20, 30, 420, 120)], shape, grid)
    mask = d.connected(d.ev.eligible(fee, wild + tribal, [], shape, grid), parcel)
    touched = d.ev.pixels([barrier], shape, grid, True)
    assert mask.any() and not mask[d.binary_dilation(touched, structure=np.ones((3, 3)))].any()
    z = np.broadcast_to(2000.0 - np.arange(84)[:, None] * 3.6, shape).copy()

    def evaluate():
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 10))))
        return d.measure(
            z,
            slope,
            parcel,
            mask,
            dict(
                floor_m=1650,
                road_m=500,
                return_15_25_m=0,
                gates={"intermediate": {"pass": False}, "transport": {"pass": True}},
            ),
        )

    first = evaluate()
    z[touched] = 9000
    assert first == evaluate()
    assert first["public_return_m"] > 150


def test_no_diagonal_or_gap_bridge():
    a = np.zeros((10, 10), bool)
    a[4:6, 3:5] = True
    land = np.zeros_like(a)
    land[4:6, 5:7] = True
    land[6, 7] = True
    land[1:3, 1:3] = True
    assert d.connected(land, a).sum() == 4


def test_coverage_and_gates():
    d.validate()
    plan = json.loads(d.PLAN.read_text())
    live = json.loads(d.OUT.read_text())
    assert set(map(int, plan["by_source"])) == set(d.DECKS)
    for pr, c in plan["by_source"].items():
        assert c["total"] == sum(c["seeds"].values()) + sum(c["excluded"].values())
        assert all(x in d.GATES for x in c["seeds"])
    assert set(plan["not_scanned"]) == {r["id"] for r in plan["seeds"] if not d.ready(r)}
    for r in live["rows"]:
        assert r["contact_m"] > 0 and d.ready(r)
        assert r["road_m"] <= d.us.CFG["road_limit_m"] and r["floor_m"] is not None
        assert r["wilderness_m"] >= 0 and r["osv_status"] == "unknown" and r["osv_source"]
        if "tier" in r:
            assert r["tier"] == "base-usfs" and r["passed"] is False
            assert r["combined_return_m"] >= d.us.CFG["minimum_return_m"]
            assert r["combined_vertical_m"] >= d.us.CFG["minimum_vertical_m"]
            assert r["capacity_days"] >= d.us.CFG["capacity_target_days"]
            assert r["steep_run_m"] < d.SUSTAINED_M
            assert set(r["cured"]) == set(r["original_misses"])


def test_diagnostic_writes_only_data(monkeypatch):
    targets = []
    monkeypatch.setattr(d, "write", lambda path, data: targets.append(path))
    monkeypatch.setattr(d, "guard", lambda: 6 * 2**30)
    monkeypatch.setattr(d, "controls", lambda rows: None)
    monkeypatch.setattr(d, "previous", lambda: set())
    monkeypatch.setattr(d.us, "file_digest", lambda path: "test")
    with patch.object(Path, "read_text", return_value='{"seeds":[],"free_before":6442450944}'):
        d.publish([])
    assert set(targets) == {d.PLAN, d.OUT}
    assert all(p.parent == d.ROOT / "data" for p in targets)
    for p in targets:
        assert not re.search(
            r"owner|mail_|situs|lgl_descr|home_exmpt|displaynam|attentionl|deed|lastsell|locationad|actualvalu|assessedva",
            p.read_text(),
            re.I,
        )


def test_guard_and_sites(monkeypatch):
    monkeypatch.setattr(d.shutil, "disk_usage", lambda path: type("Disk", (), {"free": 5 * 2**30 - 1}))
    with pytest.raises(RuntimeError):
        d.guard()
    assert d.sites([dict(parcels=s) for s in ("ab", "cd", "bc", "e")]) == [["a", "b", "c", "d"], ["e"]]
