"""Ordering tests without external terrain or parcel data."""

from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_tile_plan as plan


def test_shared_tiles_and_deterministic_resume():
    footprints = {"a": {1, 2}, "b": {4, 5, 6}, "c": {1, 2, 3}}
    rows = plan.order([list("abc")], footprints, 3)
    assert rows == plan.order([list("abc")], footprints, 3)
    assert [x["code"] for x in rows] == list("acb")
    assert [x["weight"] for x in rows] == [1, 0.5, 0.75]
    assert [x["new_keys"] for x in rows] == [2, 1, 3]
    assert [x["selected"] for x in rows] == [True, True, False]
    assert (
        sum(
            x["selected"]
            for x in plan.order([list("abc")], footprints, 3, greedy=False)
        )
        == 1
    )


def test_exact_tie_and_stop():
    # Equal priority per key. First rank wins even when the next would fit.
    rows = plan.order([["high", "low"]], {"high": {0, 1}, "low": {0}}, 1)
    assert [x["code"] for x in rows] == ["high", "low"]
    assert [x["new_keys"] for x in rows] == [2, 0]
    assert not any(x["selected"] for x in rows)


def test_overflow_waits_and_duplicates_rejected():
    assert (
        plan.order(
            [["primary"], ["secondary"]], {"primary": {1, 2}, "secondary": {2}}, 2
        )[0]["code"]
        == "primary"
    )
    with pytest.raises(ValueError):
        plan.order([["a", "a"]], {"a": set()}, 1)
