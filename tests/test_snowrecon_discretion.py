"""Only one unrounded vertical exception. All other holds survive."""

import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_hokkaido_wholelot as d
    from check_snowrecon_discretion import privacy

GATES = dict.fromkeys(d.GATES, True)
GATES["snow"] = "pass"


@pytest.mark.parametrize(
    "value,expected",
    [
        (144.99, "held"),
        (144.99999, "held"),
        (145, "discretion"),
        (149.99999, "discretion"),
        (150, "conditional"),
    ],
)
def test_median(value, expected):
    assert d.classify(dict(relief=170, median=value, p25=140), GATES) == expected


def test_lower_quartile_and_honshu():
    for q, result in [
        (129.99, "held"),
        (130, "discretion"),
        (134.99, "discretion"),
        (135, "conditional"),
    ]:
        assert d.classify(dict(relief=160, median=155, p25=q), GATES) == result
    assert d.classify(dict(relief=150, median=149, p25=134), GATES) == "held"
    assert d.classify(dict(relief=147, median=78, p25=135), GATES) == "held"
    assert d.classify(dict(relief=147, median=155, p25=135), GATES) == "discretion"


def test_graded_only_with_recorded_need():
    v = dict(relief=170, graded_3m=146, graded_5m=150)
    assert d.classify(v, GATES) == "re-measure needed"
    assert d.classify(v, GATES, ["graded"]) == "discretion"
    assert d.classify(dict(v, graded_5m=149), GATES, ["graded"]) == "held"
    assert d.classify(dict(v, graded_5m=None), GATES, ["graded"]) == "re-measure needed"
    assert d.classify(v, dict(GATES, tbar=False), ["graded", "tbar_flag"]) == "held"
    assert (
        d.classify(dict(v, graded_3m=150), dict(GATES, tbar=False), ["graded", "tbar_flag"])
        == "conditional"
    )


@pytest.mark.parametrize("k", d.GATES)
def test_no_other_exception(k):
    v = dict(relief=180, median=149, p25=141)
    expected = "unverified" if k == "current_snow" else "held"
    assert d.classify(v, dict(GATES, **{k: False})) == expected
    assert d.classify(v, {i: t for i, t in GATES.items() if i != k}) == expected
    for snow in ("marginal", "unverified", None):
        assert d.classify(v, dict(GATES, snow=snow)) == "unverified"
        assert d.classify(v, dict(GATES, snow=snow, cat=False)) == "held"
    assert d.classify(v, dict(GATES, snow="fail")) == "held"


def test_budget():
    g = sh.Point(0, 0)
    budget = d.Budget()
    with patch.object(d.c, "tiles", return_value=set(range(600))):
        for k in ("a", "b"):
            assert all(budget.take(g, parent=k) for _ in range(40))
            assert not budget.take(g, parent=k)
        assert not budget.take(g)
    with patch.object(d.c, "tiles", return_value={601}):
        assert not budget.take(g, 0)
    assert budget.summary()["overflow"] == {"variants": 2, "msr": 1, "tiles": 1}


def test_mirror():
    assert d.MARGIN == 5
    p = d.ROOT / "scripts/snowrecon_us_gates.json"
    assert d.MARGIN == d.hb.MARGIN == json.loads(p.read_bytes())["discretion_margin_m"]


def test_closed_privacy():
    with pytest.raises(ValueError):
        privacy('{"owner_name":""}')
    privacy('{"所在":"","地番":""}')


def test_normal_change_holds_lookup():
    row = dict(
        needs=[],
        values=dict(relief=160, median=148, p25=137),
        attempts=[dict(snow={"G02-22": {"verdict": "fail"}}, gates=GATES.copy())],
    )
    d.decide(row)
    assert row["tier"] == "unverified" and not row["needs"]
    row["snow"]["G02-22"]["verdict"] = "pass"
    d.decide(row)
    assert row["tier"] == "discretion" and row["needs"] == ["discretion"]


def test_coarse_readings_only_select_replay():
    assert d.coarse_band({"lidar_grids": [{"return_m": 140}]})
    assert not d.coarse_band({"return_m": 150})
    assert d.classify({"return_m": 149}, GATES) == "re-measure needed"
    assert (
        d.classify(dict(relief=170, median=149, p25=148), dict(GATES, tbar=None), ["tbar_flag"])
        == "held"
    )
