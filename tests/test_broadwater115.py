"""Free-source limits and the 31-row Broadwater continuation."""

import sys
from unittest.mock import patch
import pytest

with patch.object(sys, "path", ["scripts", *sys.path]):
    import snowrecon_broadwater115 as x
    from check_snowrecon_story import safe
d = x.read(x.D / "evidence.json")
data = x.read(x.D / "layouts.json")
rows = data["queue"]
run = x.read(x.D / "run.json")


def test_title_and_access():
    assert len(d["title"]) == 10
    for item in d["title"].values():
        assert (
            item["current_deed"]
            == item["reservations"]
            == item["document"]
            == "unknown"
        )
    assert len(d["trust_ring"]) == 31
    assert d["forecast"]["nearest_m"] == 42618.39391397337
    managed = x.e["verify"]["managed"]
    assert len(managed) == 2 and managed[0]["area_m2"] == managed[1]["area_m2"]
    assert d["records"]["Withdrawals"]["lots_m2"]["A"] < managed[0]["area_m2"]
    for key, chain in d["approaches"].items():
        c = chain["crossings"]
        assert c[-1]["end"] == chain["mdt_at_m"] and c[0]["start"] == 0
        assert all(
            v["winter"] == "unknown"
            and v["road"] in ["private_no_record_found", "unknown"]
            for v in c
        )
        assert all(v["source"] == "TIGER S1400" for v in c[1:])
        assert sum(v["grant_m"] for v in c) == pytest.approx(277.81387718911856)
        assert all(a["end"] == b["start"] for a, b in zip(c, c[1:]))
        assert (
            c[-1]["recorded_class"] == "government"
            and c[-2]["recorded_class"] == "unknown"
        )
    assert not set(v["url"] for v in d["old_blocks"]).intersection(
        v["url"] for v in d["pages"]
    )
    assert sum(v["kind"] == "sale" and v["http"] == 200 for v in d["pages"]) == 4
    assert all(
        v["result"] == "no_direct_match" and v["indirect"] == "unresolved"
        for v in d["checks"].values()
    )


def test_gate():
    v = rows[0]
    for gap in (44.985198910878125, 185.91955021579315, 0.01):
        assert (
            x.decision(dict(v, start_m=v["fit"]["floor_m"] - gap, return_m=155.48))
            == "floor failure"
        )
    assert x.decision(dict(v, return_m=149), verified=False) == "ownership_unverified"
    assert x.decision(dict(v, return_m=149)) == "M1 review only"
    for k, n in [("stop_road_m", 1000.1), ("days", 2.99)]:
        assert x.decision(dict(v, **{k: n})) == "road or capacity failure"
    assert x.decision(dict(v, return_m=149, vertical_m=149)) == "terrain shortfall"


def test_native():
    assert [r["code"] for r in rows] == [r["code"] for r in x.pending()]
    assert len(rows) == 31 and len(data["controls"]) == 2
    assert [(r["return_m"], r["stop_road_m"]) for r in data["controls"]] == [
        (162.933349609375, 298.75053301348777),
        (224.04833984375, 340.79615208920313),
    ]
    assert run["native"] == x.e["native"] and run["controls"] == x.e["controls"]
    assert all(
        "days" not in v and v["status"].startswith("pending lidar") for v in rows[18:]
    )
    for v in rows[:18]:
        assert v["missing"] == 0 and v["fit"]["n"] >= 6 and v["fit"]["r2"] >= 0.4
        assert all(t["ghcn"].startswith("USS") for t in v["fit"]["stations"])
        assert v["start_m"] >= v["fit"]["floor_m"] and v["status"] == x.decision(v)
        assert v["stop_road_m"] <= 1000 and v["return_m"] >= 224.04833984375
        assert len(v["travel"]) == 7
    assert set(data["recovery"]) == {"123", "125", "131", "132"}
    assert data["primary"] == "A+B+H" and data["alternative"] == "A+B+C+H+I"
    options = x.options(data)
    assert x.choose([*rows[:18], *x.prev["rows"]]) == options["primary"]
    assert options["primary"]["days"] == 16.549615801234065
    assert options["alternative"]["days"] == 18.460137189640538
    for v in options.values():
        assert (
            v["routes"]["return"]["line"]["polyline"][-1]
            == x.b.sources["crossing_pair"]["line"][0]
        )
        assert all(v["routes"][k]["clear"] for k in ["cat", "return"])
    assert (
        x.read(x.s.DOC / "o19/comparison.json")["1"]["native"]["road_m"]
        == 179.29998685675005
    )


def test_flow_and_privacy():
    flows = x.read(x.D / "flow.json")
    for v in [*rows[:18], *x.options(data).values()]:
        segments = flows[v["code"]]
        assert (
            sum(s["cells"] for s in segments)
            == v["exposure"]["avalanche_exposure"]["area_m2"]
        )
        for s in segments:
            if s["cells"]:
                assert (
                    sum(s["aspect"]) == s["cells"]
                    and 0 <= s["canopy_pct"] <= 100
                    and s["entry_m"] >= 0
                )
    assert flows["A+B+H"] == flows["A+B+C+H+I"] == flows["A+B"]
    assert run["total_bytes"] < 2**29
    assert min(r["free"] for r in run["requests"]) >= 6 * 2**30
    for path in x.D.glob("*.json"):
        safe(x.read(path))
        assert "price" not in path.read_text().lower()
