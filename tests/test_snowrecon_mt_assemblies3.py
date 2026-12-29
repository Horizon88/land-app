import sys
from pathlib import Path
from unittest.mock import patch

import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_mt_assemblies3 as v
    from check_snowrecon_privacy import check_us_metrics


def test_real_fee_offset():
    case = v.read(v.OUT / "example.json")
    data = v.audit(v.asm.OUT)
    row = next(r for r in data["rows"] if v.identity(r) == case["id"])
    assert row["passed"] and row["usfs_adjacent"]
    p = sh.union_all([v.swan.project(data["parcels"][k]) for k in v.members(row)])
    forest = v.swan.project(case["fee"])
    assert v.public_contact(p, forest, 0) == 0
    assert v.public_contact(p, forest, 10) > 0
    for t in v.DISTANCES:
        assert v.public_contact(p, forest, t) == pytest.approx(case["sensitivity"][str(t)], abs=1e-5)


@pytest.mark.parametrize("barrier", ["public", "tribal"])
def test_growth_constraints(barrier):
    parcels = {k: sh.box(k * 20, 0, k * 20 + 20, 20) for k in range(10)}
    parcels[10] = sh.box(0, -10, 19.999, 0)

    def measure(group):
        return len(group) * 10, sh.LineString([(1, 10), (20 * len(group) - 1, 10)])

    def grow(eligible):
        return list(v.growth((0,), parcels, eligible, measure, lambda p: 0))

    extended = grow(lambda k: True)
    assert [len(group) for group, _ in extended] == list(range(2, 9))
    assert all(path[-1]["direction"] == "down" for _, path in extended)
    blocked = sh.STRtree([sh.box(21, 5, 34, 17)])
    empty = sh.STRtree([])
    trees = (blocked, empty, empty) if barrier == "public" else (empty, empty, blocked)
    with patch.object(v.recovery, "context", return_value=trees):
        assert not grow(
            lambda k: not v.recovery.exclusion(parcels[k], {"PropType": "Improved Property"}, "MT")
        )


def test_disconnected_better_run_does_not_count():
    parcels = {0: sh.box(0, 0, 20, 20), 1: sh.box(20, 0, 40, 20)}

    def measure(group):
        return len(group) * 10, sh.LineString([(21, 5), (35, 10)])

    assert not list(v.growth((0,), parcels, lambda k: True, measure, lambda p: 0))


def test_fields():
    assert v.w.FIELDS == v.sweep.FIELDS == "PARCELID,COUNTYCD,GISAcres,PropType,ForestAcres,GrazingAcres"
    with pytest.raises(ValueError):
        v.asm.checked(
            [dict(geometry=None, properties=dict(dict.fromkeys(v.w.FIELDS.split(",")), extra=0))],
            v.w.FIELDS,
        )


def test_prior_decisions():
    assert v.digest(v.decisions()) == "da25c10fe6a007abbfe0143e51820b398dbd718a1fafe3f37523c9d8f703e1ad"
    data = v.read(v.OUT / "seeds.json")
    for path, key in ((v.asm.OUT, "wave1"), (v.w.OUT, "wave2")):
        assert {s["id"] for s in data["rows"] if s["source"] == key} == {
            v.identity(r) for r in v.audit(path)["rows"] if v.return_bound(r)
        }
    prior = set(v.audit(v.asm.OUT)["parcels"]) | set(v.audit(v.w.OUT)["parcels"])
    assert all(prior.isdisjoint(s["parcels"]) for s in data["rows"] if s["source"] == "contact")
    assert (
        data["pool_b"]["screened"] == sum(data["pool_b"]["excluded"].values()) + data["counts"]["contact"]
    )
    assert [data["pool_b"]["sensitivity"][str(t)]["singles"] for t in v.DISTANCES] == [0, 75, 95, 108]


def test_gates():
    row = next(r for r in v.read(v.OUT / "index.json")["rows"] if r["passed"])
    for x, tier in [(145, "discretion"), (144.999, "fail"), (150, "pass")]:
        row["return_15_25_m"] = x
        v.us.apply(row)
        assert row["calibration"]["tier"] == tier
        assert row["passed"] is (tier == "pass")
    v.validate(v.OUT, check_us_metrics)
