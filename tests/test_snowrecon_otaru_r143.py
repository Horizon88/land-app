from collections import Counter
from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_snowrecon_otaru_r143 as verify


@pytest.fixture(scope="module")
def dossier():
    return verify.check()


def test_primary_same_year_disagreement(dossier):
    site = next(
        v for k, v in dossier["snow"]["sites"].items() if k.startswith("f7d3736202f7")
    )
    assert (site["difference"]["hits"], site["difference"]["n"]) == (42, 42)
    assert (site["matched_lapse"]["hits"], site["matched_lapse"]["n"]) == (5, 42)
    assert (site["lapse"]["hits"], site["lapse"]["n"]) == (14, 136)
    assert site["difference"]["verdict"] == "Confirmed"
    assert site["matched_lapse"]["verdict"] == "Below"


def test_all_contacts_remain_provisional(dossier):
    assert Counter(x["status"] for x in dossier["access"]["strips"].values()) == {
        "likely road": 5,
        "unknown": 3,
    }


def test_base_and_return_are_separate(dossier):
    site = next(
        v
        for k, v in dossier["terrain"]["segments"].items()
        if k.startswith("f7d3736202f7")
    )
    assert not site["base"]["reaches"]
    assert site["return"]["longest_m"] == pytest.approx(67.88225099390856)


def test_no_double_count_or_promotion(dossier):
    rows = dossier["backup"]["rows"]
    assert sum(len(x["history"]) for x in rows) == 86
    assert sum("biei" in x["history"] and "base" in x["history"] for x in rows) == 25
    distances = [min(x["km"].values()) for x in rows]
    assert distances == sorted(distances)
    assert rows[0]["town"] == "伊達市" and distances[0] < 40
    assert sum(x["verdict"] == "Supported" and not x["stops"] for x in rows) == 17


def test_no_filling_sinks_or_voids():
    pytest.importorskip("osmium", reason="Native Run 142 terrain replay dependency")
    import numpy as np
    from snowrecon_otaru_r143 import flow, summary

    dest, _ = flow(np.array([[3.0, 1.0], [np.nan, 0.5]]))
    assert dest.tolist() == [1, 3, -1, -1]
    assert summary({})["verdict"] == "still open"
    assert summary({1: 159.41})["verdict"] == "Confirmed"
    assert summary({1: 159.409})["verdict"] == "Below"
