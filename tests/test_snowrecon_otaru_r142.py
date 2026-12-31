from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_snowrecon_otaru_r142 as verify


@pytest.fixture(scope="module")
def survey():
    return verify.check()


def test_tie_break(survey):
    first, second, third = survey["rows"][:3]
    assert [a["id"][:12] for a in (first, second, third)] == [
        "f7d3736202f7",
        "b0c30781c359",
        "6ffb780bedef",
    ]
    assert second["delta"] == [0, 0, 0, 0, 1]
    assert third["delta"][0] == 1


def test_route_hazard_counts_once(survey):
    for i, x in enumerate(survey["rows"]):
        hits = {k for k, q in x["dependencies"].items() if q["hazard_m"] > 0}
        assert hits == ({"cat 1", "road"} if i >= 2 else set())
        assert x["questions"].count("Mapped hazard") == int(bool(hits))
        assert all(x["dependencies"][k]["unmapped_m"] == 0 for k in ("return", "lift"))
        assert x["dependencies"]["road"]["unmapped_m"] > 0


def test_unresolved_strips(survey):
    assert {v["地番"] for v in survey["strips"].values()} == {
        "326",
        "327",
        "323-3",
        "78-9",
        "329-3",
        "329-1",
        "325-1",
        "325-2",
    }
    assert {
        x["ref"]["地番"] for x in survey["parcels"].values() if x["zones"]["hoan"]
    } == {"168-1", "171-16"}


def test_complete_trials(survey):
    assert len(survey["trial_evidence"]) == 120
    for trial in survey["trials"]:
        if "stop" in trial:
            assert len(trial["lots"]) == 6 and trial["stop"] == "6 lots > 5"
        else:
            assert trial["reason"] and trial["shape"] in survey["trial_evidence"]


def test_no_private_packet():
    assert "r142_otaru_registry_plan.csv" in Path(".gitignore").read_text().splitlines()
    assert not Path("docs/r142_otaru_registry_plan.csv").exists()
