from copy import deepcopy
from pathlib import Path
import sys
from unittest.mock import patch
import urllib.request

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_snowrecon_sapporo_fewlot_ops as checker
import snowrecon_sapporo_fewlot_ops as run


@pytest.fixture(scope="module")
def report():
    return run.inputs.cached_payload(run.inputs.SAPPORO_FEWLOT_OPS)


def test_lift_limits():
    t = run.ops.lift
    assert (
        t.TBAR_MIN_LEN,
        t.TBAR_MAX_LEN,
        t.TBAR_MIN_GAIN,
        t.TBAR_MIN_AVG,
        t.TBAR_MAX_AVG,
        t.TBAR_MAX_PITCH,
        t.TBAR_MAX_CROSS,
    ) == (300, 1200, 80, 8, 27, 30, 8)
    assert (t.CLEARANCE, t.SAMPLE, t.STEP, t.MAX_CELLS) == (10, 30, 20, 400)
    policy = run.inputs.policy()
    assert (
        policy["tbar_role"] == "gate"
        and policy["mesh_src"] == "G02-12"
        and not policy.get("return_graded")
    )


def test_reconciliation(report):
    checker.validate(report)
    assert sorted(r["lot_count"] for r in report["rows"]) == [
        r["lot_count"] for r in report["rows"]
    ]
    for row in report["rows"]:
        assert row["lift"]["reason"] and row["lot_count"] <= 3
        assert row["hash"] == row["lots"][0][:12]
        assert "moj2026_audit" in row["metrics"]["needs"]
        assert row["capacity"]["T1"]["ha"] >= row["capacity"]["T0"]["ha"] - 1e-7
        assert row["access"]["winter"] == "unverified"
        assert len(row["view"]) == 7
        assert all(t["reason"] not in ("missing", "coverage") for t in row["trials"])


def test_minimal_change(report):
    (row,) = [r for r in report["rows"] if r["variant"]]
    v = row["variant"]
    assert v["lot_count"] == 4
    assert run.improves(row["metrics"], v["metrics"]["needs"])
    assert set(row["metrics"]["needs"]) - set(v["metrics"]["needs"]) == {"tbar_flag"}
    assert not run.improves(row["metrics"], row["metrics"]["needs"])
    assert not run.improves(row["metrics"], v["metrics"]["needs"] + ["verify-doyu"])
    assert not run.improves(row["metrics"], ["return_graded"])


@pytest.mark.parametrize(
    "field,value",
    [
        ("road_m", 1000.001),
        ("steep", 100),
        ("lane", "verified"),
        ("graded_3m", 149.999),
    ],
)
def test_no_waiver(report, field, value):
    d = deepcopy(report)
    d["rows"][-1]["variant"]["metrics"][field] = value
    with pytest.raises(ValueError):
        checker.validate(d)


def test_allowlist():
    with patch.object(run.native, "allowed", run.allowed), run.native.guarded():
        for url in [run.AMX, *run.DSM]:
            run.allowed(url)
        for url in (
            "https://www.geospatial.jp/",
            "https://www.moj.go.jp/",
            run.AMX + "?redirect",
            run.AMX.replace("coop/", "coop.example/"),
            next(iter(run.DSM)) + "x",
        ):
            with pytest.raises(ValueError, match="network denied"):
                urllib.request.urlopen(url)
