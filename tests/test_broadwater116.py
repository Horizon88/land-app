"""Offline checks for the final Broadwater native replays."""

from collections import Counter
import sys
from unittest.mock import patch

with patch.object(sys, "path", ["scripts", *sys.path]):
    import snowrecon_broadwater116 as m
    from check_snowrecon_story import safe

rows = m.read(m.D / "results.json")
run = m.read(m.D / "run.json")
evidence = m.read(m.D / "evidence.json")


def test_inventory():
    assert len(rows) == 13
    assert [(r["code"], r["fit"]) for r in rows] == [
        (r["code"], r["fit"]) for r in m.prior["queue"][18:]
    ]
    assert Counter(v["status"] for v in rows) == {
        "thresholds met": 7,
        "steep terrain review": 5,
        "terrain shortfall": 1,
    }
    flow = m.read(m.D / "flow.json")
    for v in rows:
        assert v["missing"] == 0 and v["fit"]["n"] >= 6 and v["fit"]["r2"] >= 0.4
        assert all(s["ghcn"].startswith("USS") for s in v["fit"]["stations"])
        assert v["start_m"] >= v["fit"]["floor_m"] and m.x.decision(v) == v["status"]
        assert len(v["travel"]) == 7 and all(
            v["routes"][k]["clear"] for k in ("cat", "return")
        )
        assert (
            v["cells"]["drop_m"] == v["return_m"]
            and v["cells"]["road_m"] == v["stop_road_m"]
        )
        segments = flow[v["code"]]
        assert (
            sum(s["cells"] for s in segments)
            == v["exposure"]["avalanche_exposure"]["area_m2"]
        )
        assert all(
            sum(s["aspect"]) == s["cells"] and 0 <= s["canopy_pct"] <= 100
            for s in segments
            if s["cells"]
        )
    assert (
        next(v for v in rows if v["code"] == "A+C+J")["vertical_m"]
        == 138.06644071161963
    )
    assert m.x.choose(m.x.prev["rows"] + m.prior["queue"][:18] + rows) == m.primary
    assert m.primary["code"] == "A+B+H"


def test_eligible_stops():
    filtered = {v["code"]: v for v in rows if "below_floor" in v}
    assert set(filtered) == {"A+C+I", "A+C+E+I+J", "A+C+E+I", "A+C+I+J"}
    for code, v in filtered.items():
        assert v["below_floor"]["short_m"] == 2.5263786105383588
        assert v["unfiltered_stops"]["best"]["drop_m"] == 189.3310546875
        assert v["start_m"] == 2233.224365234375
        assert (v["return_m"], v["stop_road_m"]) == (
            181.16845703125,
            352.89999161346134,
        )
        assert (v["cells"]["start_cell"], v["cells"]["stop_cell"]) == (
            (1019148, 812492) if "J" in code else (696132, 555008)
        )
    r = dict(rows[0], return_m=145)
    for gap in [257.42980343981844, 164.99746786214428, 44.985198910878125, 0.01]:
        assert (
            m.x.decision(dict(r, start_m=r["fit"]["floor_m"] - gap)) == "floor failure"
        )
    assert m.x.decision(r, verified=False) == "ownership_unverified"
    assert m.x.decision(r) == "M1 review only"
    assert m.x.decision(dict(r, vertical_m=149)) == "terrain shortfall"
    for key, value in [("stop_road_m", 1000.01), ("days", 2.99)]:
        assert m.x.decision(dict(r, **{key: value})) == "road or capacity failure"


def test_sources():
    assert len(evidence["services"]) == 3
    for s in evidence["services"].values():
        times = [a["date"] for a in s["attempts"]]
        assert len(set(times)) == 3 and times == sorted(times)
        assert s["result"] == "unknown" and all(
            a["status"] == "ConnectTimeout" for a in s["attempts"]
        )
    w = evidence["withdrawal"]
    assert w["order"] == w["private_applicability"] == "unknown"
    assert "Withdrawn lands in Federal ownership" in w["scope"]["scope"]
    assert [r["code"] for r in w["records"] if r["status"] == "Authorized"] == [
        "232113"
    ]
    assert w["overlap"]["A+B+H"] == dict(
        area_m2=7746330.824543144,
        cat=2682.4844148187776,
        **{"return": 614.8082245857313}
    )
    assert len(evidence["sale"]) == 4 and all(
        v["http"] == 200 and not v["hits"] for v in evidence["sale"]
    )
    assert len(evidence["patents"]) == 10 and all(
        v["document"] == "unknown" for v in evidence["patents"]
    )
    assert evidence["forecast"]["primary"]["gap_m"] == 45804.620021632036


def test_controls_and_meter():
    assert run["native"] == m.x.e["native"]
    for r in [*m.x.prev["rows"][:2], m.primary]:
        assert all(r[k] == v for k, v in run["controls"][r["code"]].items())
    assert run["references"]["Weber"] == [174.94580078125, 405.71623984849856]
    assert run["bytes"] == 188735162 < 2**29
    assert min(r["free"] for r in run["requests"]) >= 6 * 2**30
    for p in m.D.glob("*.json"):
        safe(m.read(p))
