"""Lift eligibility, feasibility and the audited preview are separate decisions."""
from collections import Counter
from pathlib import Path
import sys
from unittest.mock import patch

from affine import Affine
import numpy as np
import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1]/"scripts"), *sys.path]):
    import snowrecon_tbar as lift
    import snowrecon_tbar_decision as decision


def report():
    return decision.inputs.cached_payload(decision.inputs.TBAR_DECISION)


def test_search_does_not_change():
    def height(xy):
        return xy[..., 0] * .3
    for width, reason in [(180, "short"), (500, None)]:
        base = sh.box(0, 0, width, 180)
        old = lift.search(base, height)
        result, info = lift.search(base, height, diagnose=True)
        assert info["reason"] == reason
        if old is None:
            assert result is None and reason
        else:
            assert old[0] == result[0] and old[0]["tbar_len_m"] == info["length_m"]
            np.testing.assert_array_equal(old[1], result[1])
    assert lift.search(sh.box(0, 0, 25, 25), height, diagnose=True)[1]["reason"] == "no_pair"


@pytest.mark.parametrize("change,reason", [
    (dict(length=299), "short"), (dict(length=1201), "long"), (dict(gain=79), "gain"),
    (dict(avg=28), "avg"), (dict(pitch=[31]), "pitch"), (dict(pitch=[-1]), "pitch"),
    (dict(cross=[9]), "cross"), (dict(clear=False), "clearance")])
def test_limits(change, reason):
    limits = dict(length=300, gain=80, avg=8, pitch=[0,30], cross=[8], clear=True)
    assert lift.first_limit(**limits) is None
    assert lift.first_limit(**{**limits, **change}) == reason


@pytest.mark.parametrize("role", ["gate", "flag"])
@pytest.mark.parametrize("cat", [False, True])
def test_both_screens(monkeypatch, role, cat):
    # Real public whole lot supplies location and reference. Stub terrain and gates only.
    b, bst = decision.b, decision.bst
    row = next(iter(report()["rows"].values()))
    m = row["map"]
    g = sh.geometry.shape(m["base"])
    lower = [(g, m["parcels"][0], row["dem"])]
    policy = dict(b.inputs.policy(), tbar_role=role)
    road = m["cat"][0]
    for name, result in dict(access=(row["road_m"],road), floor="pass", status="none", ski_overlap=False).items():
        monkeypatch.setattr(b, name, lambda *a, result=result, **kw: result)
    monkeypatch.setattr(b.inputs, "policy", lambda: policy)
    monkeypatch.setattr(lift, "calculate", lambda *a, **kw: ({"tbar_ok": False}, None))
    monkeypatch.setattr(b.routes, "prefetch", lambda *a: None)
    monkeypatch.setattr(b.routes, "calculate", lambda *a: {"cat": {"feasible": cat}})
    p = dict(terrain=dict(steep_sustained=False, steep_max_run_m=row["steep"],
                          return_15_25_m=min(row["graded"])), run=m["cat"], drop=row["relief"])
    failures, summary = b.screen(row["town"], g, p, lower, [], [None]*6, summary_only=True)
    assert ("cat" in failures) == (not cat)
    assert ("tbar" in failures) == (role == "gate")
    if not failures:
        assert summary["tbar"] is False and summary["cat"]

    def verify(*args, evidence, **kw):
        mask = np.ones((2,2), dtype=bool)
        evidence.update(grid=np.arange(4).reshape(2,2), dst=Affine.identity(), inside=mask, grade_mask=mask)
        return dict(terrain_basis="dem1a", relief_1a=row["relief"], sustained_1a=False,
                    return_msr=dict(median=row["median"], p25=row["p25"]), graded_1a=min(row["graded"]))
    monkeypatch.setattr(b.lidar, "prefetch", lambda *a: None)
    monkeypatch.setattr(b.lidar, "verify", verify)
    monkeypatch.setattr(bst, "cat_route", lambda *a: {"feasible": cat})
    monkeypatch.setattr(bst, "lift_line", lambda *a: None)
    def run(settings):
        stats = Counter()
        result = bst.evaluate(row["town"], lower, [], [None]*6, None, stats, component=dict(graded=True),
                              policy=settings)
        return bool(result), stats
    assert run(None) == run(policy)
    assert run(None)[0] == (cat and role == "flag")


def test_decision():
    data = report()
    decision.validate(data)
    assert [(s["verified"], s["kamikawa_v2"]) for s in data["scenarios"]] == [(5,5),(8,9),(5,5),(12,13)]
    assert not decision.inputs.lift_pass(None, {"tbar_role":"flag"})
    for row in data["rows"].values():
        for lot in row.get("map", {}).get("parcels", []):
            assert set(lot) == {"所在", "地番", "geometry"}
    r = next(iter(data["rows"].values()))
    r["lift"]["gain_m"] += 1
    with pytest.raises(ValueError):
        decision.validate(data)
