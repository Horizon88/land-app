import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import pytest
from check_snowrecon_r160 import read, inp, partition, roads, frontier, CENSUS


def test_lane_exclusion_and_no_silent_drop():
    c, d = read(CENSUS), read(inp.R160)
    partition(c, d)
    c["reserved"].append(c["ids"][0])
    c["reserved"].pop(0)
    with pytest.raises(AssertionError):
        partition(c, d)
    d["results"].popitem()
    with pytest.raises(AssertionError):
        partition(read(CENSUS), d)


def test_road_review_uses_the_lift_base():
    d = read(inp.R160)
    roads(d)
    x = next(iter(d["reviews"].values()))
    x["road"] -= 1
    x["penalty"] -= 1
    with pytest.raises(AssertionError):
        roads(d)


def test_no_promotion_or_softening():
    d = read(inp.R160)
    frontier(d)
    d["passes"].append(
        next(k for k, x in read(CENSUS)["rows"].items() if x["area"] < 30000)
    )
    with pytest.raises(AssertionError):
        frontier(d)
    d["passes"].clear()
    d["trials"][d["order"][0]]["margin"] = 0
    with pytest.raises(AssertionError):
        frontier(d)


def test_public_slivers_are_source_specific():
    from snowrecon_r160_rules import stops, measure

    sources = {
        "hoan": measure(49, 20, 100),
        "kokuyu": measure(50, 20, 100),
        "A45": measure(51, 20, 100),
    }
    assert [v["width"] for v in sources.values()] == [4.9, 5.0, 5.1]
    assert stops(sources) == ["A45"]
    del sources["A45"]
    assert not stops(sources)
    assert stops(dict(sources, building=measure(0.01, 1, 100))) == ["building"]


def test_restored_contact_and_cap():
    delta = read("docs/snowrecon_r160_slivers.json")
    k = next(k for k in delta["lots"] if k.startswith("70c213d5"))
    v = delta["lots"][k]
    assert not v["blocked"] and v["sources"]["hoan"]["width"] == 0.058480734138959406
    assert k not in read(CENSUS)["stops"]
    assert sum(x["count"] == 6 for x in v["extensions"].values()) == 16
    trials = [
        delta["outcomes"][x["outcome"]]
        for x in v["extensions"].values()
        if x["count"] <= 5
    ]
    assert len(trials) == 13 and all(
        k in x["members"] and x["status"] == "outside corridor" for x in trials
    )
