"""Priority resume uses the standard screens without revisiting earlier decisions."""
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_opportunity as grid


def test_order_and_scope(monkeypatch):
    rows = {str(i): dict(town="A" if i < 500 else "B", screen="limit") for i in reversed(range(1000))}
    fixed = {"open": dict(town="A", screen="open"), "forest": dict(town="B", screen="forest"),
             "outside": dict(town="C", screen="limit"), "unknown": dict(town="B", screen="unknown")}
    before = grid.encode(fixed)
    rows.update(fixed)
    calls = []

    def screen(batch, **kwargs):
        calls.append(list(batch))
        for r in batch.values():
            assert r["screen"] == "pending"
            r["screen"] = "open"
        return len(batch), 1

    monkeypatch.setattr(grid, "stage_two", screen)
    usage = grid.resume(rows, ["B", "A"], ["limit"])
    assert usage["passes"] == 2 and list(map(len, calls)) == [800, 200]
    assert sum(calls, []) == sorted(map(str, range(1000)), key=lambda c: (int(c) < 500, c))
    assert grid.encode({k: rows[k] for k in fixed}) == before


def test_resume_cap_and_doyu(monkeypatch):
    monkeypatch.setattr(grid, "RESUME_CAP", 1)
    monkeypatch.setattr(grid, "exclusions", lambda bounds: [])
    monkeypatch.setattr(grid.scan.honshu, "tiles", lambda box: set())
    rows = {code: dict(town="A", screen="limit") for code in ["65421614", "65421615"]}
    grid.resume(rows, ["A"], ["limit"])
    assert [r["screen"] for r in rows.values()] == ["no_parcel", "limit"]
    with pytest.raises(ValueError, match="listed"):
        grid.resume(rows, ["蘭越町"], ["limit"])


def test_fallback_is_screen_only(monkeypatch):
    import snowrecon_inputs as inputs
    rows = {"65421614": dict(town="A", screen="unknown")}
    monkeypatch.setattr(grid.scan, "road_index", lambda: grid.sh.STRtree([grid.snow.mesh_cell("65421614")]))
    monkeypatch.setattr(grid, "exclusions", lambda bounds: [])
    monkeypatch.setattr(grid.scan.honshu, "tiles", lambda box: set())
    monkeypatch.setattr(grid, "resume_tile", lambda z, x, y: None if z == 15 else
                        grid.np.arange(256 * 256).reshape(256, 256))
    grid.resume(rows, ["A"], ["unknown"])
    row = rows["65421614"]
    assert row == dict(town="A", screen="no_parcel", resumed_from="unknown", elev_src="DEM10B")
    assert inputs.terrain_failure(row) == "pending"


def test_mixed_void_and_retry(monkeypatch):
    rows = {"65421614": dict(town="A", screen="unknown")}
    monkeypatch.setattr(grid.scan, "road_index", lambda: None)
    monkeypatch.setattr(grid, "resume_tile", lambda *args: None)
    usage = grid.resume(rows, ["A"], ["unknown"])
    assert usage["stage2"] == 0
    assert rows["65421614"]["screen"] == "unknown"
    assert rows["65421614"]["elev_src"] == "void"
    assert grid.resume(rows, ["A"], ["unknown"])["passes"] == 0


def test_cumulative_budgets(monkeypatch):
    rows = {k: dict(town="A", screen="limit") for k in ["65421614", "65421615"]}
    monkeypatch.setattr(grid, "RESUME_BYTES", 1)
    assert grid.resume(rows, ["A"], ["limit"])["passes"] == 0
    monkeypatch.setattr(grid, "RESUME_BYTES", 1000)
    monkeypatch.setattr(grid, "RESUME_TILES", 1)
    monkeypatch.setattr(grid, "exclusions", lambda bounds: [])
    monkeypatch.setattr(grid.scan.honshu, "tiles", lambda box: {(box.centroid.x, box.centroid.y)})
    usage = grid.resume(rows, ["A"], ["limit"])
    assert usage["tiles"] == 1
    assert [r["screen"] for r in rows.values()] == ["parcel_unknown", "limit"]


def test_published_resume_scope():
    rows = grid.extend({}, grid.read(grid.GRID))
    original = grid.original_rows(rows)
    towns = set("留寿都村 赤井川村 共和町 仁木町 壮瞥町 洞爺湖町 上富良野町 美瑛町 富良野市".split())
    assert rows.keys() - original.keys() == grid.A13_EXTENSION
    assert len(grid.A13_EXTENSION) == 32
    assert all(rows[k]["town"] in grid.OUTSIDE_TOWNS for k in grid.A13_EXTENSION)
    from snowrecon_bst import PROVEN
    towns.update(PROVEN)
    for code, prior in original.items():
        if prior["town"] in towns and prior["screen"] in ("limit", "unknown"):
            assert rows[code]["resumed_from"] == prior["screen"]
            assert rows[code]["screen"] != "limit"
            assert ("elev_src" in rows[code]) == (prior["screen"] == "unknown")
        elif prior["town"] in grid.OUTSIDE_TOWNS:
            assert prior["screen"] == "doyu"
            current = rows[code].copy()
            assert current.pop("doyu_screen") in {"inside", "partial", "whole"}
            assert dict(current, screen="doyu") == prior
        else:
            assert grid.encode(rows[code]) == grid.encode(prior)
    targets = grid.read(grid.TARGETS)
    assert targets["v2"] == grid.summarize(original, version=2)[1]
    for kind in ("open", "open_except_parcels"):
        assert set(targets["v2"][kind]) <= set(targets[kind])
    code = next(k for k, r in rows.items() if r["screen"] == "snow" and "doyu_screen" not in r)
    rows[code] = dict(rows[code], screen="open")
    with pytest.raises(ValueError, match="changed v2"):
        grid.original_rows(rows)
