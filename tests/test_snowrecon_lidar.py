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
    diagnose.assert_called_once()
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
    exact = dict(row, return_1a=150, relief_1a=150, steep_1a=99)
    assert inputs.terrain_failure(exact) is None
    for field, value, gate in (("return_1a", 149.99, "return"), ("relief_1a", 149.99, "relief"),
                               ("steep_1a", 100, "steep"), ("coverage_ratio", .999999, "pending")):
        assert inputs.terrain_failure(dict(exact, **{field: value})) == gate
    row["dem1a_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="DEM1A provenance"):
        inputs.payload(inputs.BATCH, data)


def test_daily_ranks_survive_terrain_refresh():
    source = dict(deck="hokkaido-batch", batch={"drop": 170})
    updated = dict(source, batch=dict(source["batch"], return_1a=120))
    assert merge.merge_card(dict(source, rank_score=0), updated, set(source)) == dict(updated, rank_score=0)
