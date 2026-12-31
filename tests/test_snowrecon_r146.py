"""Offline checks independent of survey scratch and local archives."""

from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_snowrecon_r146 as check


@pytest.fixture(scope="module")
def report():
    return check.check()


def test_coverage(report):
    assert report["below"] + report["missing"] + len(report["ledger"]) == 34983 + 552112
    assert all(len(row[0]) <= 5 for row in report["ledger"])
    assert report["limits"] == {"newRoad": 0, "newDEM": 0}
    assert all(v["complete"] == v["fit"] for v in report["counts"].values())


def test_exact_closure(report):
    for x in report["closures"].values():
        assert x["median"] - 150 == x["margins"]["median"]
        assert x["p25"] - 135 == x["margins"]["p25"]
        assert 1000 - x["road"] == x["margins"]["road"]
        assert all(0 <= n["gap"] <= 5 for n in x["contacts"].values())


def test_no_release_by_absence(report):
    assert not report["forest"]["matches"]
    assert report["forest"]["towns"]["倶知安町"] == {"held": 14112, "released": 0}
    assert sum(report["claims"].values()) == 19161


def test_map(report):
    assert len(report["mesh"]["cells"]) == 1671
    for i in report["mesh"]["top"]:
        x = report["mesh"]["cells"][i]
        assert x["ha"]["screen clear"] > 0 and x["prescreenLots"] >= 0
        assert x["near"] == min(x["km"]["niseko"], x["km"]["rusutsu"])
        assert sum(x["candidate"]["samples"]) == 1089
