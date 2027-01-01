"""Offline US provenance checks."""

import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
with (
    patch.dict(os.environ, SNOW_NEIGHBOUR_WORK=os.devnull),
    patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]),
):
    import snowrecon_provenance115 as lane
    from check_snowrecon_story import safe


def load(name):
    return json.loads((lane.D / (name + ".json")).read_bytes())


def test_inventory_and_identity():
    rows = load("ledger")
    assert len(rows) == len({r["site"] for r in rows}) == 21
    assert sum(r["site"].startswith("Kootenai") for r in rows) == 8
    for x in rows:
        assert len(x["sha256"]) == 64 and int(x["sha256"], 16) > 0
        assert x["source"] and x["method"] and x["flags"] and len(x["travel"]) == 7
        assert set(x["figures"]) == set(x["measurement"]) and len(x["figures"]) == 7
        f = x["fit"]
        assert f["n"] == len(f["stations"]) >= 6 and f["r2"] >= 0.4
        assert x["margin_m"] == x["start_m"] - f["floor_m"]
        assert x["at_floor"] == (x["margin_m"] >= 0)
        if "discretion" in x["status"]:
            assert x["at_floor"] and 0 < 150 - x["figures"]["return_m"] <= 5
        if "identity" in x:
            assert x["identity"]["different"] == 0 and x["identity"]["valid"] > 0
            assert x["previous_fit"]["floor_m"] == x["fit"]["floor_m"]
            assert [
                s if isinstance(s, str) else s["id"]
                for s in x["previous_fit"]["stations"]
            ] == [s["id"] for s in x["fit"]["stations"]]
            assert x["stops"] > 0 and x["method"] == "#689 replay"
    assert {x["site"] for x in rows if not x["at_floor"]} == {"Park", "Ruby", "King"}
    assert all(
        v["built"] and v["high_value"]
        for v in next(r for r in rows if r["site"] == "Cache")["flags"]
    )


def test_deltas_and_exclusions():
    rows = load("changes")
    assert (
        [x["site"] for x in rows]
        == ["Shoshone", "Benewah", "Idaho", "Park", "Ruby", "Carbon", "CarbonPair"]
        == load("audit")["replays"]
    )
    assert not {x["site"] for x in rows} & {
        "MT96",
        "Sweet Grass",
        "Broadwater",
        "MT-O19",
        "Ravalli",
        "Weber",
        "Cache",
        "Summit",
        "Morgan",
        "Wasatch",
        "Oregon",
    }
    for x in rows:
        assert x["floor_delta_m"] == 0
        for k, v in x["old"].items():
            if isinstance(v, bool):
                assert x["delta"][k] == "unchanged" and v == x["new"][k]
            else:
                assert x["delta"][k] == x["new"][k] - v
    park, ruby = [x["check"] for x in rows if x["check"]]
    assert (
        park["margin_m"] == -257.42980343981844
        and park["above_floor"]["return_m"] == 118.640625
    )
    assert (
        ruby["margin_m"] == -164.99746786214428
        and ruby["above_floor"]["road_m"] == 1672.150220811097
    )
    assert park["above_in_reach"] is ruby["above_in_reach"] is None
    assert (
        rows[4]["old"]["return_m"]
        == ruby["above_floor"]["return_m"]
        == 157.402587890625
    )


def test_policy_and_frozen_controls():
    # Morgan 155.479736328125 m alternative and Wasatch from #718.
    assert not lane.eligible("review", 2226.083251953125, 2260.161513643619)
    assert not lane.eligible("ownership_unverified", 2261, 2260)
    f = lane.data("report-ready/o19/floor")
    assert f["margin_m"] == -44.985198910878125
    assert not lane.eligible("review", f["start_m"], f["route"]["floor_m"])
    r = next(x for x in lane.data("queue113/queue") if x["rank"] == 15)
    assert not lane.eligible("review", r["terrain"]["start_m"], r["fit"]["floor_m"])
    rows = {x["site"]: x for x in load("ledger")}
    sg = rows["Sweet Grass"]
    assert sg["fit"] == lane.data("gate74/calibration")["corridor"]["fit"]
    assert sg["fit"]["floor_m"] == 2236.420707153126
    assert (sg["figures"]["return_m"], sg["figures"]["vertical_m"]) == (
        482.558837890625,
        804.4054647218741,
    )
    assert sg["sha256"] == lane.data("idwa110/controls")["sg"]["sha256"]
    assert (rows["MT96"]["figures"]["return_m"], rows["MT96"]["figures"]["road_m"]) == (
        157.9189453125,
        784.0867941459047,
    )
    b = lane.src("snowrecon_us_mt163/layouts")["replayed"][0]
    assert b["rank"] == 122
    for best, expected in [
        (b["stops"]["best"], (162.933349609375, 298.75053301348777)),
        (
            lane.data("report-ready/o19/stop-1")["best"],
            (172.4990234375, 179.29998685675005),
        ),
        (
            lane.data("mtqueue111/stop-105")["best"],
            (163.6060791015625, 359.27110475571095),
        ),
    ]:
        assert (best["drop_m"], best["road_m"]) == expected


def test_privacy_and_budget():
    a = load("audit")
    assert (
        a["bytes"] <= 2**29
        and a["minimum_free"] >= 6 * 2**30
        and a["pin"] == lane.prev.PIN
    )
    assert (
        a["rank4"] == 307.5134723240649
        and lane.data("residual114/review")["status"] == "unresolved"
    )
    ids = set(lane.data("site93/park")["pair"].split("+"))
    for x in lane.data("discretion-id/evidence")["sites"].values():
        ids.update(x["lots"])
    ids.update(lane.data("report-ready/mt96/loop")["lots"])
    ids.update(lane.src("snowrecon_us_carbon83/carbon")["lots"])
    for p in lane.D.iterdir():
        raw = p.read_text()
        if p.suffix == ".json":
            safe(json.loads(raw))
        assert not any(i in raw for i in ids)
        assert "lead" not in raw.lower()
