"""Offline grid and active-target contract."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_opportunity as grid


def test_floor_gates_and_active_targets(monkeypatch):
    op = dict(eligible=True, threshold=85, se=13, basis="mesh_cm")
    fit = dict(mesh_src="G02-12", mesh_cm_star=142, mesh_se_cm=5, floor_v2=op)
    monkeypatch.setattr(grid.snow, "POLICY", {"SNOWRECON_FLOOR_POLICY": "v1",
                                              "regions": {"Kamikawa": "v2"}})
    first = grid.labels("Kamikawa", fit, 100)
    assert first == dict(v1="fail", v2="pass", active="pass")
    assert grid.labels("Kamikawa", fit, 90)["active"] == "marginal"
    op["eligible"] = False
    second = grid.labels("North44", fit, 100)
    assert set(second.values()) == {"fail"}
    assert set(grid.labels(None, {}, None).values()) == {"n/a"}
    assert set(grid.labels("North44", fit, None).values()) == {grid.MISSING}
    assert grid.labels("Iwate", dict(floor_m=900, se_m=50), None, 950)["active"] == "pass"
    rows = {"65421614": dict(town="A", screen="open", **first),
            "65421615": dict(town="A", screen="open", **second),
            "65421616": dict(town="A", screen="unknown", **first)}
    out, targets = grid.summarize(rows)
    assert out["counts"]["A"] == dict(v1=0, v2=1, active=1)
    assert targets == dict(version=1, policy="active", open=["65421614"], unknown=["65421616"])


def test_caps_and_conflicts():
    usage = dict(stage1=6000, stage2=800, tiles=1200)
    raw = grid.bounded({}, usage)
    assert json.loads(raw)["usage"] == usage and usage["bytes"] == len(raw)
    for key in ("stage1", "stage2", "tiles"):
        with pytest.raises(ValueError):
            grid.bounded({}, {**usage, key: usage[key]+1})
    with pytest.raises(ValueError):
        grid.bounded({"test": "x"*600000}, usage)
    rows = {k: dict(active="pass", screen="open" if k else "road") for k in range(10)}
    plots = [(None, k) for k in rows]
    assert grid.audit(rows, plots)["inconsistencies"] == [0]
    with pytest.raises(ValueError):
        grid.audit(rows, plots[:-1])


def test_mesh_fetch_is_opt_in(monkeypatch, tmp_path):
    monkeypatch.setattr(grid.snow, "CACHE", tmp_path)
    monkeypatch.setattr(grid.snow, "mesh", lambda: {"sha256": {"6542": "digest"}})
    monkeypatch.setattr(grid.snow, "load_mesh", lambda codes, hashes: codes)
    codes = {"65421614", "66421614"}
    assert grid.depths(codes, False) == set()
    assert grid.depths(codes, True) == {"65421614"}


def test_published_products():
    grid.check_products()
    codes = grid.scan.target_cells(grid.ROOT / grid.TARGETS, "open")
    for code in codes:
        p = grid.snow.mesh_cell(code).centroid
        assert grid.snow.mesh_code(p.y, p.x) == code


@pytest.mark.parametrize("change", [
    {"owner": "unexpected"},
    {"town": "unexpected"},
    {"codes": ["99999999"]},
    {"active": "maybe"},
    {"v2": "marginal", "v1": "pass", "active": "pass", "region": "Shiribeshi"},
])
def test_reject_unreviewed_fields_and_invalid_cells(monkeypatch, change):
    import snowrecon_inputs as inputs

    product = inputs.cached_payload(grid.GRID)
    targets = inputs.cached_payload(grid.TARGETS)
    product["cells"][0].update(change)
    monkeypatch.setattr(inputs, "cached_payload", {grid.GRID: product, grid.TARGETS: targets}.__getitem__)
    with pytest.raises(ValueError):
        grid.check_products()
