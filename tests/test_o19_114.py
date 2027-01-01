"""No historical promotion, no below-floor discretion, no implicit road rights."""

import sys
from pathlib import Path
from unittest.mock import patch
from copy import deepcopy
import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    from snowrecon_publish_o19_114 import classify, verified, D, read
    from check_snowrecon_story import safe


def get(k):
    return read(D / f"{k}.json")


def test_native_only():
    grid = get("basin/native")[0]
    assert verified(grid) and len(grid["tests"]) == 2
    assert (
        grid["info"]["sha256"]
        == "8d39719269aa58035988259f79f4bd37a0555bae62d9d65f3afdd743fd62342a"
    )
    rows = get("comparison")
    assert len(rows) == 6 and rows["3"]["delta"]["cat"] == 1
    for i, c in rows.items():
        v = get("stop-" + i)
        route = get("route-" + i)
        high = get("summits")[i]
        assert classify(None, v, route, high) == "historical_unconfirmed"
        bad = deepcopy(grid)
        bad["tests"][0]["different"] = 1
        assert classify(bad, v, route, high) == "historical_unconfirmed"
        assert (
            classify(grid, v, route, high)
            == c["label"]
            == "terrain gates met (steep review)"
        )
        assert classify(grid, v, dict(route, clear=False), high) == "route unresolved"
        v["terrain"]["road_m"] = 1000.001
        assert "road" in classify(grid, v, route, high)
        assert v["best"] == v["longest"] and c["within"] == 44
        assert v["fit"]["stations"] == get("route-fit")["stations"]
        assert c["native"]["return_m"] == 172.4990234375 and c["native"]["D8_m2"] == 184
        assert len(c["travel"]) == 7 and len(c["lots"]) <= 5
        assert all(
            c["delta"][k] == x - c["historical"][k] for k, x in c["native"].items()
        )
    assert rows["1"]["native"]["days"] == 6.011474827264323
    assert rows["1"]["delta"]["D8_m2"] == 5
    assert rows["1"]["native"]["supported_m"] == 197.19800184183623


def test_floor():
    f = get("floor")
    assert len(f["stations"]) == 7 and all(
        x["km"] <= 60 and x["ghcn"].startswith("USS") and len(x["sha256"]) == 64
        for x in f["stations"]
    )
    assert f["route"]["n"] == 6 and f["margin_m"] == -44.985198910878125
    assert f["full"]["n"] == 7 and f["sensitivity_m"] == 38.56458348510114
    assert (
        next(x for x in f["stations"] if x["id"] == "735:ID:SNTL")["floor_m"]
        == f["route"]["floor_m"]
    )
    # Rank 15 from #712 at 0edd6ec8 and the unchanged Q03 track.
    for head, floor in [
        (1934.6490478515625, 2120.5685980673557),
        (f["start_m"], f["route"]["floor_m"]),
    ]:
        v = get("stop-1")
        v["best"]["start_m"] = head
        v["fit"]["floor_m"] = floor
        v["terrain"]["return_m"] = 147.9609375
        assert (
            classify(get("basin/native")[0], v, get("route-1"), get("summits")["1"])
            == "start_below_floor"
        )
    ranks = read(D.parents[1] / "mtfinish/summary.json")["ranks"]
    a = ranks[1]["paired"]["retained"]
    assert (a["drop_m"], a["road_m"]) == (162.933349609375, 298.75053301348777)
    assert all(
        x["return_margin_m"] < 0 and x["vertical_margin_m"] < -5 for x in ranks[14:16]
    )


def test_access_and_controls():
    assert all(not any(v.values()) for v in get("control")["lots"].values())
    assert get("operator-check")["checks"] == [dict(entity=False, mail=False)]
    assert all(
        get("title")[k]["area_m2"] == 0
        for k in ["NCED", "MT", "PAD", "exchange", "ROW"]
    )
    crossing = get("crossing")
    assert sum(x["length_m"] for x in crossing["parts"]) == pytest.approx(
        crossing["coverage_m"]
    )
    assert [x["block"] for x in crossing["parts"]] == [
        "O19-A",
        "different",
        "different",
    ]
    assert all(x["public_right"] == "no_record_found" for x in crossing["parts"])
    assert get("approach/site")["outside_pair_m"] > 177
    assert get("original/roads")["segments"][0]["length_m"] == pytest.approx(
        16241.50146694703, abs=0.001
    )
    assert all(
        x["winter"] == "unresolved" for x in get("approach/roads")["segments"][:-1]
    )


def test_privacy_disk():
    for file in D.rglob("*.json"):
        safe(read(file))
    for suffix in ["md", "html"]:
        s = (D.parent / ("mt-o19-native." + suffix)).read_text()
        safe(s)
        assert "lead" not in s.lower() and "start_below_floor" in s
    assert get("disk")["removed"] and get("disk")["metered"] < 2**30
    assert all(
        x["free_bytes"] >= 6 * 2**30 and "?" not in x["url"]
        for log in get("requests").values()
        for x in log["requests"]
    )
