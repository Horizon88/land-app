"""Reachable terrain is a comparison, never a new approval."""

import copy
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    import snowrecon_capacity_frontier as f
    import snowrecon_inputs as inputs


@pytest.fixture(autouse=True)
def scripts(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))


def test_cat_graph_matches_route_and_reach():
    grid = np.zeros((2, 1002))
    dist = f.cat_distances(grid, (0, 0))
    assert dist[0, 1000] == 3000 and np.isinf(dist[0, 1001])
    grid[:, 1] = 3
    assert np.isinf(f.cat_distances(grid, (0, 0))[0, 2])
    assert not f.b.routes.measure(grid, (0, 0), (0, 2), 3, 25, lambda *a: a)["feasible"]


def test_continuous_descent_stops_at_saddle_and_void():
    grid = np.array([[0, 1, 2, 1, 4], [0, 1, np.nan, 3, 4]])
    mask = np.ones_like(grid, dtype=bool)
    base = grid == 0
    reach = f.uphill(grid, mask, base)
    assert reach.tolist() == [[True, True, True, False, False], [True, True, False, False, False]]


def test_growth_caps_whole_lots_and_no_jump(monkeypatch):
    edges = {0: {1}, 1: {0, 2}, 2: {1}}
    assert f.connected({0}, {2}, edges) == {0}
    assert f.bounded({0}, {1, 2}, edges, [800, 800, 1], [0, 1, 2]) == ({0}, 1)
    assert f.bounded({0}, {1, 2}, edges, [1, 1, 1], [0, 3000, 3001]) == ({0, 1}, 0)
    monkeypatch.setattr(f, "MAX_LOTS", 2)
    assert f.bounded({0}, {1, 2}, edges, [1, 1, 1], [0, 10, 20]) == ({0, 1}, 1)


def test_inverse_and_unavailable():
    assert f.estimates(30, 2, 12) == dict(required_ha=180, rider_laps=12, lasts_to_refill=False)
    assert all(v is None for v in f.estimates(30, None, 12).values())
    assert f.estimates(30, 12, 12)["lasts_to_refill"]


def test_class_and_nesting_fail_closed():
    report = inputs.cached_payload(inputs.FRONTIER)
    source = f.b.read(inputs.CAPACITY_SOURCES)
    record = next(s for s in report["sites"].values() if "extension" in s["tiers"][3])
    base = {item[0] for item in record["tiers"][0]["lots"]}
    ledger = source["roles"][record["town"]]
    fake = copy.deepcopy(record["tiers"][3])
    fake.update(tier=2, informational=False)
    with pytest.raises(ValueError, match="role"):
        f.validate_record(fake, 2, base, base, ledger)
    fake = copy.deepcopy(record["tiers"][1])
    with pytest.raises(ValueError, match="nested"):
        f.validate_record(fake, 1, set(ledger) | {"absent"}, base, ledger)
    fake["observer"] = report["sites"]["HB-029"]["tiers"][0]["observer"]
    with pytest.raises(ValueError, match="summit"):
        f.validate_record(fake, 1, base, base, ledger)


def test_committed_products_are_read_only():
    paths = [
        inputs.POLICY,
        inputs.BATCH,
        inputs.PREVIEW_CSV,
        "data/snowrecon_handoff_batch.csv",
        "data/snowrecon_handoff_conditional.csv",
    ]
    before = [(inputs.ROOT / p).read_bytes() for p in paths]
    f.check()
    assert before == [(inputs.ROOT / p).read_bytes() for p in paths]
    sites = inputs.cached_payload(inputs.FRONTIER)["sites"]
    assert len(sites) == 13
    assert all(len(s["tiers"]) == 4 for s in sites.values())
    for product in (inputs.FRONTIER, inputs.CAPACITY_AREAS):
        text = (inputs.ROOT / product).read_text()
        assert not any(
            k in text for k in ("所在", "地番", "所有者", "氏名", "登記名義", "住所", "owner")
        )
    for r in inputs.cached_payload(inputs.CAPACITY_AREAS)["areas"]:
        assert not r["informational"] and all(lot[1] < 3 for lot in r["lots"])


def test_final_area_overlap_includes_expansion_and_rejects_drift():
    report = copy.deepcopy(inputs.cached_payload(inputs.CAPACITY_AREAS))
    areas = report["areas"]
    assert {i: r["overlaps"] for i, r in enumerate(areas, 1) if r["overlaps"]} == {
        4: {"HB-001": {"base": 1, "expansion": 1}, "HB-021": {"base": 0, "expansion": 1}},
        9: {"HB-029": {"base": 2, "expansion": 16}},
        17: {"HB-007": {"base": 2, "expansion": 4}},
    }
    del areas[3]["overlaps"]["HB-021"]
    with pytest.raises(ValueError, match="HB overlap"):
        f.validate(report, inputs.CAPACITY_AREAS)
