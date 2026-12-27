import sys
from pathlib import Path
from unittest.mock import patch

import json

import numpy as np
from scipy.ndimage import gaussian_filter1d
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_batch as batch
    import snowrecon_inputs as inputs
    import snowrecon_lidar as lidar
    import snowrecon_merge as merge


def test_benches_break_return():
    # Each 30 m cycle has a six metre flat followed by a 24 m ramp.
    x = np.arange(480)
    native = np.tile(10 * (x // 30) + np.maximum(x % 30 - 5, 0) * (10 / 24), (30, 1))
    coarse = gaussian_filter1d(native, 6, mode="nearest").reshape(6, 5, 96, 5).mean((1, 3))
    fine = native.reshape(10, 3, 160, 3).mean((1, 3))
    assert lidar.terrain.diagnose(coarse, np.ones_like(coarse, bool), 5, "coarse")[0]["return_15_25_m"] >= 150
    with patch.object(lidar, "surface", return_value=(native, None, 1, 160, "a"*64)), \
         patch.object(lidar, "resample", return_value=(fine, None, np.ones_like(fine, bool))), \
         patch.object(lidar.terrain, "diagnose", wraps=lidar.terrain.diagnose) as diagnose:
        result = lidar.verify(sh.box(0, 0, 1, 1))
    assert diagnose.call_count == 16
    assert result["return_1a"] < 150
    assert inputs.terrain_failure(result) == "return"


def test_partial_not_exported():
    with patch.object(lidar, "surface", return_value=(None, None, .99, 140, "a"*64)):
        result = lidar.verify(None)
    assert result["terrain_basis"] == "dem5a (no lidar)"
    assert inputs.terrain_failure(result) == "pending"
    assert len(inputs.batch_csv({"HB-001": result}, []).splitlines()) == 1


def test_no_special_cases():
    assert not hasattr(batch, "reviewed_" + "relief")

def test_reverify_isolated(tmp_path, monkeypatch):
    data = batch.read(inputs.BATCH)
    before = json.loads(json.dumps(data))
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(batch, "ROOT", tmp_path)
    monkeypatch.setattr(batch, "read", lambda path: data if path == inputs.BATCH else
                        json.loads((inputs.ROOT / path).read_bytes()))
    monkeypatch.setattr(batch, "excluded", lambda: set())
    with patch.object(batch, "verify_terrain") as verify:
        batch.reverify()
    assert verify.call_count == len(before["plots"])
    assert json.loads((tmp_path / inputs.BATCH).read_bytes()) == before
    assert {p.name for p in (tmp_path / "data").iterdir()} == {
        "snowrecon_batch.json", "snowrecon_handoff_batch.csv"}


def test_gate_boundaries_and_provenance():
    import pytest
    data = batch.read(inputs.BATCH)
    row = data["plots"]["HB-001"]
    exact = dict(row, return_msr=dict(median=150, p25=135), relief_1a=150, steep_msr=dict(median=99))
    assert inputs.terrain_failure(exact) is None
    for field, value, gate in (("return_msr", dict(median=149.99, p25=135), "return"), ("relief_1a", 149.99, "relief"),
                               ("steep_msr", dict(median=100), "steep"), ("coverage_ratio", .999999, "pending")):
        assert inputs.terrain_failure(dict(exact, **{field: value})) == gate
    row["dem1a_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="DEM1A provenance"):
        inputs.payload(inputs.BATCH, data)


def test_daily_ranks_survive_terrain_refresh():
    source = dict(deck="hokkaido-batch", batch={"drop": 170})
    updated = dict(source, batch=dict(source["batch"], return_1a=120))
    assert merge.merge_card(dict(source, rank_score=0), updated, set(source)) == dict(updated, rank_score=0)


def test_msr_gate():
    row = dict(terrain_basis="dem1a", coverage_ratio=1, relief_1a=190,
               return_single_3m=140, return_1a=140, steep_msr=lidar.summary([0]*16))
    for values, expected in (([160]*4+[140]+[160]*11, None), ([120]*16, "return"),
                             ([120]*5+[152]*11, "return")):
        row["return_msr"] = lidar.summary(values)
        assert inputs.terrain_failure(row) == expected
    row.update(return_single_3m=170, return_1a=170)
    assert inputs.terrain_failure(row) == "return"
    row.update(return_msr=lidar.summary([160]*16), steep_msr=lidar.summary([99]*8+[101]*8))
    assert inputs.terrain_failure(row) == "steep"
    row.update(steep_msr=lidar.summary([99]*9+[101]*7))
    assert inputs.terrain_failure(row) is None


def test_msr_synthetic_slopes(monkeypatch):
    # Give the original 3 m grid a shorter connected ramp. Exercise the
    # actual component diagnostic on all 16 samples, including the outlier.
    def ramp(g, raw, src, step, offset):
        span = 140 if step == 3 and offset == (0, 0) else 160
        z = np.tile(np.linspace(0, span, round(span * 3 / step) + 1), (8, 1))
        return z, None, np.ones_like(z, bool)

    monkeypatch.setattr(lidar, "resample", ramp)
    monkeypatch.setattr(lidar, "surface", lambda g: (None, None, 1, 160, "a"*64))
    row = lidar.verify(None)
    assert row["return_single_3m"] == 140
    assert row["return_msr"]["median"] == 160
    assert inputs.terrain_failure(row) is None


def test_msr_real_resampling_is_repeatable(monkeypatch):
    from rasterio.transform import from_origin
    # Synthetic 1 m raster in projected coordinates with a 120 m drop.
    native = np.tile(np.arange(400, dtype=float) / 3, (70, 1))
    g = sh.box(0, 0, 360, 30)
    monkeypatch.setattr(lidar.core, "local_crs", lambda g: 3857)
    monkeypatch.setattr(lidar.core, "to_metres", lambda g, crs: g)
    monkeypatch.setattr(lidar, "surface", lambda g: (native, from_origin(-20, 50, 1, 1), 1, 120, "a"*64))
    result = lidar.msr(g)
    assert result == lidar.msr(g)
    values = result["return_msr"]["estimates"]
    assert len(values) == 16 and all(117 <= x <= 121 for x in values)
    assert result["return_msr"]["stable"]
    assert not lidar.natural_pass(result["return_msr"])
    origins = {lidar.dem1a_grid(g, 3, offset)[1] for offset in lidar.OFFSETS}
    assert len(origins) == 4


def test_graded_needs_both_grids():
    row = dict(batch.read(inputs.BATCH)["plots"]["HB-021"], graded_3m=150, graded_5m=150)
    assert inputs.terrain_failure(row) is None
    for key in ("graded_3m", "graded_5m"):
        assert inputs.terrain_failure(dict(row, **{key: 149})) == "track"
    assert not inputs.ready(row, {})
