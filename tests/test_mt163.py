"""Broadwater evidence tests. All checks use public artifacts."""

import re
import hashlib
import json
import sys
from pathlib import Path
from unittest.mock import patch

with patch.object(sys, "path", ["scripts", *sys.path]):
    import snowrecon_mt163 as s
    from check_snowrecon_story import safe

data = s.read(s.D / "layouts.json")
rows = data["replayed"]
lots = s.read(s.D / "parcels.json")
sources = s.read(s.D / "sources.json")
run = s.read(s.D / "run.json")


def test_scoped_capacity():
    assert len(rows) == 10 and [x["rank"] for x in rows[:7]] == [
        122,
        124,
        126,
        127,
        128,
        129,
        130,
    ]
    assert [r["id"] for r in rows] == s.layouts()
    assert (
        data["original"]
        == max(rows[:7], key=lambda r: r["days"])["id"]
        == rows[1]["id"]
    )
    assert data["selected"] == max(rows, key=lambda r: r["days"])["id"] == rows[8]["id"]
    assert rows[8]["days"] == 9.753691645594234 and rows[1]["days"] == 6.224866127581905
    assert (
        rows[0]["days"] == 4.081928655629677
        and rows[0]["vertical_m"] == 151.36401392177277
    )
    assert rows[0]["fit"]["n"] == 8 and rows[0]["fit"]["r2"] == 0.796702856565152
    assert sources["block.info"]["sha256"] == s.rows[122]["sha256"]
    for i, r in enumerate(rows):
        assert r["required"] > 0 and r["missing"] == 0
        assert r["fit"]["n"] >= 6 and r["fit"]["r2"] >= 0.4
        assert len(r["travel"]) == 7 and r["matched_count"] == 1
        assert r["return_m"] >= rows[0]["return_m"]
        assert r["routes"]["cat"]["clear"] and r["routes"]["return"]["clear"]
        assert r["exposure"]["avalanche_exposure"]["area_m2"] == (
            4105 if i == 8 else 86
        )
        assert r["retained_parent"] == s.root and len(r["id"].split("+")) <= 5
        if i < 7:
            assert (r["return_m"], r["road_from_stop_m"]) == (
                162.933349609375,
                298.75053301348777,
            )
    assert rows[9]["vertical_m"] == 138.06644071161963
    assert rows[8]["stops"]["best"]["start_m"] >= rows[8]["fit"]["floor_m"]
    assert rows[8]["stops"]["closest"]["road_m"] == 17.81254879553771
    assert rows[8]["road_from_stop_m"] == 340.79615208920313
    alt = data["alternative129"]
    assert alt["unrestricted_top_m"] < alt["floor_m"] < alt["retained"]["top_m"]


def test_neighbours_and_route():
    contacts = lots[s.root]["contacts"]
    assert len(contacts) == 7 and sum(v["length_m"] > 0 for v in contacts) == 5
    edges = {c["id"] for c in contacts if c["same_block"] and c["length_m"] > 0}
    assert len(edges) == 4
    assert edges == {
        r["id"].split("+")[1] for r in rows if len(r["id"].split("+")) == 2
    }
    for v in lots.values():
        assert not any(v["checks"].values())
        assert all(max(c["width_m"], c["depth_m"]) <= 5 for c in v["boundary"].values())
        assert not v["built"] and not v["high_value"] and not v["subdivision"]
        assert v["rule10"]["land"] == "unresolved" and v["rule10"]["gap_m"] > 25000
    for k, i in [("crossing", 0), ("crossing_pair", 8)]:
        r = sources[k]
        assert r["start_m"] == 0 and r["end_m"] == rows[i]["road_from_stop_m"]
        assert r["block"] == lots[r["lot"]]["block"] == lots[s.root]["block"]
        assert r["legal"] == "no_record_found" and r["winter"] == "unresolved"
    assert sources["bases"]["trigger_count"] == 0
    assert len(sources["bases"]["comparisons"]) == 4
    assert all(
        c["mail_match"] is False and c["name_match"] is False
        for c in sources["bases"]["comparisons"]
    )
    assert all(x is None for x in sources["permit"]["gaps"].values())
    for name in ("NCED", "MSL", "cadastral"):
        d = sources["overlays"][name]
        assert len(d["lines"]) == 10 and all(
            v == {"cat": 0, "return": 0} for v in d["lines"].values()
        )


def test_controls_retries_and_privacy():
    for f in s.D.glob("*.json"):
        safe(s.read(f))
    assert run["controls"] == s.read(s.a.D / "controls.json")
    assert run["total_bytes"] == sum(run["by_host"].values()) <= 2**30
    assert run["minimum_free_bytes"] >= 6 * 2**30
    assert (
        run["ravalli"]["sha256"]
        == hashlib.sha256((s.DOC / "ravalli/stop-100.json").read_bytes()).hexdigest()
    )
    assert [v["number"] for v in sources["oregon"]] == list(range(11, 23))
    assert sum(r["response"] == "HTTP 504" for r in sources["oregon"]) == 7
    assert all(
        v["timestamp"].endswith("+00:00") and v["status"] == "pending lidar"
        for v in sources["oregon"]
    )
    for ext in ("md", "html"):
        text = (s.DOC / ("mt-43159405-163." + ext)).read_text()
        assert not re.search(r"\bleads?\b", text, re.I)
        assert "9.753691645594234" in text and "1922.4854736328125" in text
