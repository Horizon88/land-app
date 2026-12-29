"""Run 101 budget, ordering, provenance and publication tests."""

import copy
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_snowrecon_rankoshi_finish as check
import snowrecon_rankoshi_finish as run


def test_scope():
    a, b = run.scope()
    assert len(a) == 103 and len(b) == 17
    assert all(r["gate"] == "limit" for r in a + b)


def test_greedy_overlap_and_priorities():
    rows = [
        ({"code": k, "cm22": s, "niseko_km": d, "relief_5a": h}, set(keys))
        for k, s, d, h, keys in [
            ("first", 10, 8, 1, [1]),
            ("shared", 1, 12, 2, [1, 2]),
            ("far", 4, 5, 2, [3, 4]),
            ("low", 4, 3, 1, [5, 6]),
            ("high", 4, 3, 2, [7, 8]),
            ("snow", 5, 6, 1, [9, 10]),
        ]
    ]
    for work in (rows, rows[::-1]):
        cap = run.c.Budget(4, 6)
        result = []
        for r, _ in run.greedy(copy.deepcopy(work), cap):
            result.append((r["code"], cap.reserve(set(r["keys"]))))
        assert result == [
            ("first", True),
            ("shared", True),
            ("snow", True),
            ("high", False),
            ("low", False),
            ("far", False),
        ]
        assert cap.used == 3 and len(cap.keys) == 4


def test_guard(monkeypatch):
    monkeypatch.setattr(run.shutil, "disk_usage", lambda _: SimpleNamespace(free=1500 * run.MB - 1))
    with pytest.raises(ValueError, match="free"):
        run.guard()


def test_bounded_cache(monkeypatch):
    with pytest.raises(ValueError, match="tile cache"):
        run.Tiles(401 * run.MB)
    raw = run.io.BytesIO()
    run.Image.new("RGB", (256, 256)).save(raw, format="PNG")
    monkeypatch.setattr(run.b.lidar.dem, "fetch", lambda url: raw.getvalue())
    monkeypatch.delenv("SNOWRECON_DEM_CACHE", raising=False)
    cache = run.Tiles(run.MB)
    for i in range(3):
        cache.load(i, 0, 17)
    assert len(cache.cache) == 1 and len(cache.pins) == 3 and cache.peak <= run.MB


def test_report_and_packet():
    check.main()


@pytest.mark.parametrize("key", ["order", "new_keys", "cm22"])
def test_reject_drift(key):
    d = run.inputs.cached_payload(run.inputs.RANKOSHI_FINISH)
    a = d["groups"][run.A]
    a["rows"][0][key] += 1
    with pytest.raises(ValueError, match="drift"):
        check.validate(run.A, run.scope()[0], a)
