"""Frozen evidence checks for the Broadwater extensions."""

import sys
from unittest.mock import patch
from collections import Counter
import pytest

with patch.object(sys, "path", ["scripts", *sys.path]):
    import snowrecon_broadwater114 as b
    from check_snowrecon_story import safe

e = b.read(b.D / "evidence.json")
r = b.read(b.D / "results.json")
p = b.read(b.D / "parcels.json")
rows = r["rows"]


def test_before_extensions():
    assert e["native"] == b.sources["block.info"]["sha256"]
    for i, j in [(0, 0), (1, 8)]:
        v = rows[i]
        for k in ("id", "return_m", "vertical_m", "days", "fit", "exposure"):
            assert v[k] == b.old[j][k]
        assert (
            v["stop_road_m"]
            == b.old[j]["stops"]["best"]["road_m"]
            == [298.75053301348777, 340.79615208920313][i]
        )
        assert v["start_m"] == b.old[j]["stops"]["best"]["start_m"]
        flow = e[f"flow{j}"]
        assert sum(x["cells"] for x in flow) == [86, 4105][i]
        assert max(x.get("entry_m", 0) for x in flow) == [0, 249.711181640625][i]
        for x in flow:
            if x["cells"]:
                assert sum(x["aspect"]) == x["cells"] and 0 <= x["canopy_pct"] <= 100
                assert 30 <= x["slope_deg"][0] <= x["slope_deg"][2] <= 50
        assert flow[-1]["end"] == pytest.approx(
            v["routes"]["return"]["line"]["length_m"], abs=0.001
        )


def test_chain():
    for j in [0, 8]:
        c = e[f"access{j}"]
        crossings = c["crossings"]
        assert crossings[0]["start"] == 0 and crossings[-1]["end"] == c["approach"]
        assert all(a["end"] == d["start"] for a, d in zip(crossings, crossings[1:]))
        assert c["mdt_level"] == 3 and c["plow_gap_m"] < 0.01
        assert sum(
            v["length_m"] for x in crossings for v in x["records"]
        ) == pytest.approx(c["overlap_m"]["row"])
        assert all(
            x["winter"] == "unknown" and x["right"] == "no_record_found"
            for x in crossings
        )
        assert not all(x["block"] == "43-5" for x in crossings)
    assert len(e["endpoints"]) == 2 and all(
        len(v) == 7 for v in e["endpoints"].values()
    )
    assert e["verify"]["distinct_complete_records"] == 1
    assert e["desk"]["Managed Areas"]["0"][0] > 0
    assert not any(
        v["built"] or v["high_value"] or any(v["checks"].values()) for v in p.values()
    )


def test_connected():
    assert len(rows) == len({x["id"] for x in rows}) == 20
    inventory = b.read(b.D / "inventory.json")
    assert Counter(x["reason"] for x in inventory) == {
        "parent control": 2,
        "previous comparison": 5,
        "pending lidar · 20 replay cap": 31,
        "extension": 18,
    }
    for k in b.pair.split("+"):
        for c in p[k]["contacts"]:
            if c["length_m"] and c["same_block"]:
                assert any({k, c["id"]} <= set(v["id"].split("+")) for v in rows)
    for x in rows:
        lots = set(x["id"].split("+"))
        assert 1 <= len(lots) <= 5 and all(p[k]["block"] == "43-5" for k in lots)
        seen = {b.s.root}
        for _ in lots:
            seen |= {
                c["id"]
                for k in seen
                for c in p[k]["contacts"]
                if c["length_m"] > 0 and c["same_block"] and c["id"] in lots
            }
        assert seen == lots
        assert not x["missing"] and x["fit"]["n"] >= 6 and x["fit"]["r2"] >= 0.4
        assert (
            x["start_m"] >= x["fit"]["floor_m"] and x["stop_return_m"] == x["return_m"]
        )
        assert x["return_m"] >= rows[bool(len(lots) > 1)]["return_m"]
        assert x["outcome"] == "thresholds met" and x["stop_road_m"] <= 1000
        assert (
            len(x["travel"]) == 7
            and x["routes"]["cat"]["clear"]
            and x["routes"]["return"]["clear"]
        )
    assert set(r["before"]) == {"123", "125", "131", "132"}
    for n, x in r["before"].items():
        dest = next(v for v in rows if v["code"] == x["after"])
        assert set(x["code"].split("+")) < set(dest["code"].split("+"))
        if n == "132":
            assert x["days"] == 2.7273910431156634 < 3 <= dest["days"]
        else:
            assert x["vertical_m"] == 138.06644071161963 < 150 <= dest["vertical_m"]


def test_limits():
    for deficit in [44.985198910878125, 185.91955021579315]:
        assert b.evaluate(-deficit, 0, 100, 4, 147.9609375, 151, 152) == "floor failure"
    for vertical in [117.54829766499552, 76.63789727437052]:
        assert (
            b.evaluate(1, 0, 100, 4, 149.74169921875, vertical, 200)
            == "terrain shortfall"
        )
    assert b.evaluate(1, 1, 1000, 3, 145, 150, 150) == "M1 review only"
    for gap, days in [(1000.01, 3), (1000, 2.99)]:
        assert b.evaluate(1, 0, gap, days, 150, 150, 150) == "road or capacity failure"
    assert e["minimum_free_bytes"] >= 6 * 2**30 and e["total_bytes"] <= 2**30
    for path in b.D.glob("*.json"):
        safe(b.read(path))
