"""Offline grid and active-target contract."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import shards  # Loaded lazily when verifying the SnowRecon view.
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
    assert targets == dict(version=3, policy="active", open=["65421614"], unknown=["65421616"],
                           open_except_parcels=[], limit=[])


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
    assert grid.audit(rows, plots, set())["inconsistencies"] == [0]
    with pytest.raises(ValueError):
        grid.audit(rows, plots[:-1], set())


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


def test_published_marker_is_a_mandatory_open_base():
    plot = grid.read(grid.scan.PRODUCT)["plots"]["RB-001"]
    code = grid.snow.mesh_code(*plot["run"][-1][::-1])
    assert code == plot["mesh_code"] == "64404649"
    belt = grid.belt_bases()
    assert code in belt
    targets = grid.scan.target_cells(grid.ROOT / grid.TARGETS, "open")
    assert belt <= targets.keys()
    mask = grid.scan.target_areas({plot["town"]: grid.snow.mesh_cell(code).buffer(.1)}, targets)
    assert mask[plot["town"]].covers(grid.sh.LineString(plot["run"]))
    # A published marker must remain reachable even if it isn't six-gate verified.
    rows = {k: dict(active="pass", screen="open") for k in belt}
    assert grid.audit(rows, [], belt)["audited"] == len(belt)
    for screen in ("limit", "unknown", "no_parcel", "forest"):
        rows[code]["screen"] = screen
        with pytest.raises(ValueError, match=code):
            grid.audit(rows, [], belt)
    del rows[code]
    with pytest.raises(ValueError, match=code):
        grid.audit(rows, [], belt)


def test_control_precedes_sample_and_limit_survivors_remain_selectable(monkeypatch):
    # A single slot would normally sample the first code.
    control = grid.read(grid.scan.PRODUCT)["plots"]["RB-001"]["mesh_code"]
    other = min(k for k in grid.read(grid.TARGETS)["open"] if k < control)
    rows = {k: dict(town="A", active="pass", v1="pass", v2="pass", screen="pending")
            for k in (other, control)}
    monkeypatch.setitem(grid.LIMITS, "stage2", 1)
    monkeypatch.setattr(grid, "exclusions", lambda bounds: [grid.sh.STRtree([])]*2)
    monkeypatch.setattr(grid.scan.honshu, "tiles", lambda box: set())
    assert grid.stage_two(rows, {control}) == (1, 0)
    assert rows[control]["screen"] == "no_parcel"
    _, targets = grid.summarize(rows)
    assert targets["open_except_parcels"] == [control]
    assert targets["limit"] == [other]


def test_scan_target_kinds_and_batch_union():
    path = grid.ROOT / grid.TARGETS
    product = grid.read(grid.GRID)
    for kind, screens in grid.scan.TARGET_SCREENS.items():
        expected = {code for group in product["cells"] if group["active"] == "pass"
                    and group["screen"] in screens for code in group["codes"]}
        assert expected and grid.scan.target_cells(path, kind).keys() == expected
    batch = grid.scan.target_cells(path, "open,open_except_parcels")
    data = grid.read(grid.TARGETS)
    assert batch.keys() == set(data["open"] + data["open_except_parcels"])
    assert not set(batch).intersection(data["limit"])
    with pytest.raises(ValueError, match="invalid target kind"):
        grid.scan.target_cells(path, "open,invalid")


def test_municipality_extension_keeps_existing_cells_and_regionless_verdict(monkeypatch):
    product = grid.read(grid.GRID)
    old = next(g for g in product["cells"] if g["town"] == "枝幸町" and g["screen"] == "open")
    new = next(g for g in product["cells"] if g["town"] == "稚内市" and g["region"] is None)
    code, added = old["codes"][0], new["codes"][0]
    monkeypatch.setattr(grid.snow, "plots", lambda: {})
    monkeypatch.setattr(grid.snow, "nearest_region", lambda point, seeds: None)
    rows = grid.initial({added: ("稚内市", False)}, {}, {})
    assert all(rows[added][v] == "n/a" for v in grid.VERSIONS)
    rows[code] = dict(old, screen="pending")
    grid.extend(rows, {"cells": [old]})
    assert len(rows) == len(old["codes"]) + 1
    assert grid.encode(dict(rows[code], codes=old["codes"])) == grid.encode(old)
    rows[code] = dict(rows[code], town="稚内市")
    with pytest.raises(ValueError, match="changed grid"):
        grid.extend(rows, {"cells": [old]})
