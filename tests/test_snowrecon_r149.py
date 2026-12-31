from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_snowrecon_r149 as report


@pytest.fixture(scope="module")
def dossier():
    return report.check()


def test_no_credit_for_mapped_ways(dossier):
    x = dossier["choices"]["b"]
    assert x["distance"] < 1000 < x["road"]["m"]
    assert dossier["ways"][x["way"]]["status"] == "unknown"
    assert dossier["confirmedDistance"] == dossier["choices"]["c"]["road"]["m"]


def test_no_smaller_alternative(dossier):
    assert (
        max(x.get("best", 0) for x in dossier["trials"] if x["reason"] != "road review")
        == 140.60479552672183
    )


def test_access_exposure(dossier):
    assert dossier["a4"]["exposure"]["c"]["approach"]["reaches"]
    assert dossier["a4"]["exposure"]["b"]["road"]["reaches"]
    assert dossier["crossed"]["c"]["approach"]["unmapped"] == 68.12127427718956
    assert all(
        x["touches_steep"] and not x["touches_sustained"]
        for x in dossier["a4"]["terrain"].values()
    )
