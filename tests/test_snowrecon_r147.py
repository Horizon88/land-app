"""Regressions for the strict-zone, no-relaxation decision."""

from pathlib import Path
import sys
from unittest.mock import patch
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_snowrecon_r147 as survey


@pytest.fixture(scope="module")
def report():
    return survey.check()


def test_exhaustion(report):
    rows = list(report["capped"].values())
    assert len(rows) == 1778
    assert sum(x["tested"] - 200 for x in rows) == 1834101
    assert sum(x["remaining"] for x in rows) == 0
    additional = [x for x in report["cases"].values() if x.get("tested", 0) > 200]
    assert len(additional) == 51
    assert sum(x["remaining"] for x in additional) == 19
    assert sum(x["tested"] - 200 for x in additional) == 77186
    assert all(x["tested"] == min(2000,x["total"]) for x in additional)


def test_jurisdiction_and_reservations(report):
    assert report["isolation"]["overlap"] == 0
    assert report["isolation"]["strict"] == 23216
    assert "reserved parent" in report["exceptions"].values()
    assert report["land"]["道有林 unresolved (municipal hold)"] == 11496
    assert report["claimCoverage"]["measured"] == 31390
    assert report["priorClaims"]["view-first pending"] == 2363


def test_census_reconciles(report):
    assert report["enumeration"] == [129021146, 122698925, 6322221]
    assert report["claimsTotal"] == 6322219
    assert report["coverage"]["unresolved"] == 191595
    assert len(report["coverage"]["pins"]) == 101
    assert report["claimCoverage"]["unknown"] == 81968


def test_keep_all_areas(report):
    assert set(report["top"]) <= report["context"]["areas"].keys()
    assert (
        sum(a["missingSamples"] > 0 for a in report["context"]["areas"].values()) == 10
    )
    for a in report["context"]["areas"].values():
        assert 0 <= a["missingSamples"] <= a["nativeSamples"]
        assert a["sets"] == sum(a["counts"].values())


def test_road_limit():
    with patch.dict("os.environ", {}, clear=False):
        from snowrecon_r147_roads import classify
    assert classify(1000) == "road pass"
    assert classify(1000.000001) == classify(1300) == "road near miss"
    assert classify(1300.000001) == "road over 1300"
    assert classify(None) == "road unknown"


def test_edmund_decisions(report):
    text = (survey.inp.ROOT / "docs/snowrecon_r147.html").read_text()
    assert "小樽 waits" in text and "伊達 remains on hold" in text
    assert report["decision"][-1][1:3] == [0, 0]
    for x in report["stations"]:
        if x["road"]:
            assert x["votes"] >= 12 and x["median"] >= 150 and x["p25"] >= 135
            assert x["road"]["m"] > 1000
