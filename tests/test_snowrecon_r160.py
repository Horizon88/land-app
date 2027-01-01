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
