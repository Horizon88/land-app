from pathlib import Path
import sys
from copy import deepcopy
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_snowrecon_r150 as report


@pytest.fixture(scope="module")
def dossier():
    return report.check()


@pytest.mark.parametrize("change", ["credit", "skip", "stop", "exposure", "missing"])
def test_reject_unsupported_conclusions(dossier, change):
    d = deepcopy(dossier)
    segments = d["choices"]["b"]["access"]["segments"]
    if change == "credit":
        segments[0]["status"] = "confirmed public"
    if change == "skip":
        segments[1]["start"] += 1
    if change == "stop":
        d["parcels"][d["lots"][0]]["m2"]["hoan"] = 1
    if change == "exposure":
        d["a4"]["exposure"]["c"]["cat"]["raw"]["reachedM"] = 0
    if change == "missing":
        d["facilities"]["routes"]["c"].pop("major")
    with pytest.raises(AssertionError):
        report.verify(d, report.read(report.inp.R149))


def test_boundary_contacts_are_preserved(dossier):
    for k in ("b", "c"):
        x = dossier["a4"]["exposure"][k]["runout"]["raw"]
        assert x["reachingCells"] == 2 and x["reachedM"] < 1e-6


def test_approach_and_cadastral_gaps_are_distinct(dossier):
    for k in ("b", "c"):
        x = dossier["crossed"][k]["access"]
        assert x["gap"] == 105.87064719795052
        assert x["gap"] != sum(dossier["choices"][k]["access"]["connectors"])
        assert (
            sum(dossier["parcels"][i]["m2"]["building"] > 0 for i in x["parcels"]) == 1
        )


def test_shared_access_cannot_become_candidate_land(dossier):
    d = deepcopy(dossier)
    d["scope"]["lane4"]["accessOnly"][0] = d["lots"][0]
    with pytest.raises(AssertionError):
        report.verify(d, report.read(report.inp.R149))


def test_rebuilt_lane_must_be_disjoint(dossier):
    d = deepcopy(dossier)
    d["scope"]["lane4"]["intersection"] = d["scope"]["lane4"]["accessOnly"][:1]
    with pytest.raises(AssertionError):
        report.verify(d, report.read(report.inp.R149))
