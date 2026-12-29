"""A completion may change all slopes and D8 directions touching the hole."""

import ast
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import snowrecon_coverage_bounds as cb


def test_adversarial_completions():
    rng = np.random.default_rng(94)
    for i in range(500):
        step = 2 + i % 4
        y, x = np.indices((18, 22))
        z = rng.normal(0, (i % 8) * 0.15, x.shape) + step * (
            x * rng.uniform(-1, 1) + y * rng.uniform(-0.5, 0.5)
        )
        void = rng.random(z.shape) < rng.uniform(0.002, 0.09)
        void[rng.integers(len(y)), rng.integers(y.shape[1])] = True
        inside = rng.random(z.shape) > 0.05
        partial = np.where(void, np.nan, z)
        r = cb.bounded_diagnose(partial, inside, cb.known_mask(partial), step)
        for fill in (rng.normal(0, 50, z.shape), z.min(), z.max(), (x + y) % 2 * 2000 - 1000):
            full = np.where(void, fill, z)
            result, span = cb.lidar.diagnose(full, inside, step)
            assert span >= r["return_lb"]
            assert r["steep_lb"] <= result["steep_max_run_m"] <= r["steep_ub"]
            assert np.ptp(full[inside]) >= r["relief_lb"]
        exact, span = cb.lidar.diagnose(z, inside, step)
        bounds = cb.bounded_diagnose(z, inside, cb.known_mask(z), step)
        assert bounds["return_lb"] == span
        assert bounds["steep_lb"] == bounds["steep_ub"] == exact["steep_max_run_m"]


def test_stencil_and_limits():
    z = np.zeros((7, 7))
    partial = z.copy()
    partial[3, 3] = 0.0001
    known = cb.known_mask(z, partial)
    assert (~known).sum() == 9 and not known[2, 4]
    patches = [dict(area_m2=2500, touches=[])]
    assert cb.eligible(0.99, patches, True) is None
    assert cb.eligible(0.99, patches, False) == "base void"
    patches[0]["area_m2"] += 0.01
    assert cb.eligible(0.99999, patches, True) == "patch size"


@pytest.mark.parametrize(
    "median,expected", [(145.0, "margin"), (144.99, "indeterminate"), (150.0, "certified pass")]
)
def test_margin(median, expected):
    m = dict(
        steep_lb=dict(median=1),
        steep_ub=dict(median=99),
        relief_lb=160,
        return_lb=dict(median=median, p25=135),
    )
    assert cb.classify(m)[0] == expected
    m["relief_lb"] = 140
    assert cb.classify(m)[0] == "indeterminate"
    m["steep_lb"]["median"] = 100
    assert cb.classify(m)[0] == "certified fail"


def test_read_only():
    for path in (ROOT / "scripts").glob("snowrecon_*.py"):
        if path.name == "snowrecon_coverage_bounds.py":
            continue
        tree = ast.parse(path.read_bytes())
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [alias.name for alias in node.names]
                if isinstance(node, ast.ImportFrom) and node.module:
                    names.append(node.module)
                if any(name.split(".")[-1] == "snowrecon_coverage_bounds" for name in names):
                    # Run 96 consumes diagnostics only. Live gate readers remain excluded.
                    assert path.name == "snowrecon_niseko_g02_22.py", path
                    assert isinstance(node, ast.Import) and node.names[0].asname == "bounds"
                    uses = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)
                            and isinstance(n.value, ast.Name) and n.value.id == "bounds"}
                    assert uses <= {"pinned", "patches", "item", "measure", "polygons", "serialize"}
    assert "coverage_certified" not in cb.inputs.policy()


def test_bridge_uses_adjacent_cells_and_reports_source_patches():
    from rasterio.transform import from_origin

    z = np.arange(18.0).reshape(3, 6)
    band = np.zeros(z.shape, bool)
    band[1, [0, 1, 4, 5]] = True
    best = band.copy()
    best[:, 4:] = False
    holes = np.zeros_like(best)
    holes[1, 2:4] = True
    info = dict(band=band, winner=best, unknown=holes, z=z, dst=from_origin(0, 3, 1, 1))
    patches = [cb.sh.box(2, 1, 3, 2), cb.sh.box(3, 1, 4, 2), cb.sh.box(9, 9, 10, 10)]
    result = cb.bridge(info, patches)
    assert result["unknown_cells"] == 2
    assert result["patches"] == [0, 1]
    holes[1, 3] = False
    assert cb.bridge(info, patches)["status"] == "no extending bridge"


def test_unknown_collar_matters_even_with_complete_interior():
    z = np.arange(64.0).reshape(8, 8)
    inside = np.zeros(z.shape, bool)
    inside[1:-1, 1:-1] = True
    z[0, 3] = np.nan
    assert np.isfinite(z[inside]).all()
    known = cb.known_mask(z)
    assert not known[1, 3] and known[2, 3]
    limits = cb.bounded_diagnose(z, inside, known, 3)
    for height in [-1000, 1000]:
        metrics, span = cb.lidar.diagnose(np.nan_to_num(z, nan=height), inside, 3)
        assert limits["return_lb"] <= span
        assert metrics["steep_max_run_m"] <= limits["steep_ub"]


def test_graded_pair_and_discretion_are_distinct():
    row = dict(
        steep_lb=dict(median=20),
        steep_ub=dict(median=80),
        relief_lb=190,
        return_lb=dict(median=90, p25=85),
        graded_3m=149,
        graded_5m=149,
    )
    assert cb.classify(row)[0] == "indeterminate"
    row["graded_5m"] = 150
    assert cb.classify(row)[:2] == ("margin", "graded")
    row["graded_3m"] = 150
    assert cb.classify(row)[:2] == ("certified pass", "graded")
    row["steep_ub"]["median"] = 100
    assert cb.classify(row)[0] == "indeterminate"


@pytest.mark.parametrize(
    "floor,capacity,tier",
    [
        ("pass", True, "discretion"),
        ("pass", None, "unverified"),
        (None, True, "unverified"),
        ("marginal", True, "unverified"),
        (None, None, "unverified"),
        ("fail", True, "fail"),
        ("pass", False, "fail"),
    ],
)
def test_review_requires_verified_floor_and_capacity(floor, capacity, tier):
    gates = dict.fromkeys(
        "whole area seams forest_farm land_use ski road summit cat boundary permit audit".split(), True
    )
    row = dict(
        steep_lb=dict(median=20),
        steep_ub=dict(median=80),
        relief_lb=170,
        return_lb=dict(median=145.001, p25=140),
        floor=floor,
        gates=dict(gates, capacity=capacity),
    )
    row["terrain"], row["mode"], row["miss"] = cb.classify(row)
    assert row["terrain"] == "margin"
    assert cb.margin_review(row) == tier
    assert row["miss"]["shortfall_m"] == "4.999"
    row["gates"]["cat"] = False
    assert cb.margin_review(row) == "fail"


def test_capacity_evidence_is_outline_specific(monkeypatch):
    card = cb.inputs.cached_payload(cb.inputs.CURRENT_CARDS)["cards"][0].copy()
    outline = cb.c.digest(cb.sh.geometry.shape(card["map"]["base"]))
    monkeypatch.setattr(cb.inputs, "cached_payload", lambda product: {"cards": [card]})
    card.update(capacity_days=4, storm_days=3, lasts_to_refill=True)
    assert cb.capacity_gate(outline) is True
    assert cb.capacity_gate("unmatched") is None
    card.update(capacity_days=None)
    assert cb.capacity_gate(outline) is None
    card.update(capacity_days=2, lasts_to_refill=False)
    assert cb.capacity_gate(outline) is False


def test_registered_product_tracks_packet_and_builder(tmp_path):
    import shutil
    from snowrecon_stale import changes

    product = cb.inputs.COVERAGE_BOUNDS
    paths, command = cb.inputs.PRODUCTS[product]
    assert command == "coverage_bounds.py"
    for key in (*paths, product):
        target = tmp_path / key
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / key, target)
    assert not changes(product, tmp_path)
    for key in (cb.inputs.COVERAGE_PACKET, "scripts/snowrecon_coverage_bounds.py"):
        path = tmp_path / key
        raw = path.read_bytes()
        path.write_bytes(raw + b"\n")
        assert changes(product, tmp_path) == [key]
        path.write_bytes(raw)
