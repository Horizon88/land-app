"""Regression checks for the onward walk and capacity continuation."""

from pathlib import Path
import sys
from unittest.mock import patch
from collections import Counter
import pytest

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    from snowrecon_publish_onward116 import D, B, P, read, chain, measured, remaining
    from snowrecon_publish_block115 import status
    from check_snowrecon_story import safe


def test_native():
    rows = measured()
    assert rows == read(D / "measured.json") and len(rows) == 12
    assert [x["lots"] for x in rows] == [x["lots"] for x in remaining()[:12]]
    assert read(D / "queue.json") == remaining()[12:]
    assert all("native" not in x and "replay" not in x for x in remaining()[12:])
    assert Counter(x["native"]["days"] for x in rows) == {
        8.202177766256947: 5,
        7.319816226948347: 7,
    }
    for x in rows:
        raw = read(D / f"stop-{x['replay']}.json")
        assert x["native"] == raw["terrain"]
        assert (
            x["native"]["return_m"] == 172.4990234375
            and x["native"]["road_m"] == 179.29998685675005
        )
        assert x["exposure_m2"] == 184 and x["margin_m"] == 90.30957410746123
        assert (
            x["label"] == "terrain gates met (steep review)" and len(x["travel"]) == 7
        )
    small = read(D / "steep.json")
    assert small[2]["steep_m2"] < small[-1]["steep_m2"]
    assert all(row["steep_pct"] > small[-1]["steep_pct"] for row in small[:-1])
    assert (
        small[2]["days"] == 9.015862373340758
        and small[-1]["days"] == 11.299598532890144
    )


def test_chain():
    rows = chain()
    assert rows == read(D / "segments.json") and len(rows) == 7
    assert [
        i["segment"] for i in rows if i["road_record"] == "private_no_record_found"
    ] == [4, 5]
    for x in rows:
        assert x["road_record"] in ("unknown", "private_no_record_found")
        assert x["mlrs_m"] == 0 and x["forest_designation"] == "unknown"
        assert sum(x["cadastral_m"].values()) == pytest.approx(x["length_m"], abs=1e-6)
    assert rows[5]["inventory_within_15m"]["COUNTY ROAD"] == 9401.373131014558
    assert all(x["winter"] == "unresolved" for x in rows[:-1])
    assert (
        rows[-1]["winter"] == "published service"
        and rows[-1]["road_record"] == "unknown"
    )
    assert read(D / "county.json")["public"]["coverage"]["USFS"][0] == 177.4670637777222
    for key in ["usfs", "mvum"]:
        assert len(read(D / "federal.json")[key]["times"]) == 2


def test_pins():
    # Read-only merged copies of #727 a77a1832 and #726 16744cac.
    assert (
        "| primary | A+B+H | 224.04833984375 | 340.79615208920313 |"
        in (P.parent / "mt-43159405-163.md").read_text()
    )
    assert any(
        len(x["lots"]) == 3
        and (x["stops"].get("best") or {}).get("return_m") == 174.94580078125
        and x["stops"]["best"]["road_m"] == 405.71623984849856
        for x in read(ROOT / "data/ut115/layouts.json")
    )
    for gap in [
        -257.42980343981844,
        -164.99746786214428,
        read(P / "floor.json")["margin_m"],
    ]:
        assert status(True, gap, "discretion") == "start_below_floor"
    assert status(False, 45, "discretion") == "ownership_unverified"


def test_private():
    safe((D / "README.md").read_text())
    for f in D.rglob("*.json"):
        safe(read(f))
    disk = read(D / "disk.json")
    assert disk["removed"] and disk["metered"] <= disk["limit"] == 2**29
    denied = {x["url"] for x in read(B / "pages.json") if x["http"] in (401, 403)}
    assert all(
        x["free_bytes"] >= 6 * 2**30 and x["url"] not in denied and "?" not in x["url"]
        for log in read(D / "requests.json").values()
        for x in log["requests"]
    )
