import os
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

with (
    patch.dict(os.environ, SNOW_NEIGHBOUR_WORK=os.devnull),
    patch.object(
        sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
    ),
):
    import snowrecon_king101 as lane
    from check_snowrecon_story import safe


def data(key):
    return lane.read(lane.D / (key + ".json"))


def test_king():
    k = data("king")
    assert k["recorder"] == lane.REC and "No index queries" in k["reason"]
    assert len(k["network"]) == 1 + len(k["assessor_signal"]) == 23
    assert all(status == 200 and size > 0 for status, size in k["network"])
    assert k["rows"].keys() == lane.read(lane.e.D / "closure.json")["king"].keys()
    assert Counter(x["status"] for x in k["rows"].values()) == {
        "contact_only": 253,
        "not_checked": 40,
    }
    for key, v in k["rows"].items():
        assert lane.classify(key.split("+"), k["assessor_signal"]) == v["status"]
        assert "block" not in v
    assert k["Lewis"] == k["Pierce"] == "pending_lidar_final"


def test_first_triage_and_private():
    assert {c: len(lane.eligible(c)) for g in lane.GROUPS.values() for c in g} == {
        "Valley": 42,
        "Boise": 67,
        "Ada": 0,
        "Gem": 9,
        "Owyhee": 48,
    }
    for reg, n, distinct, kept in [("Front", 50, 982, 40), ("Owyhee", 33, 7, 0)]:
        keys = set.union(*(lane.eligible(c) for c in lane.GROUPS[reg]))
        d = data(reg + "/coverage")
        assert len(d["windows"]) == n and d["windows"].keys() <= keys
        assert all(v["valid"] == v["core_cells"] for v in d["windows"].values())
        assert (
            len(d["rejected_upper"]) + d["below_cut"] + kept
            == distinct
            == d["distinct_bottoms"]
        )
        rows = data(reg + "/corridors")
        assert len(rows) == kept
        for row in rows:
            assert row["triage_only"] and row["upper"]["keep"]
            assert row["source_sha256"] == d["windows"][row["window"]]["sha256"]


def test_operating_and_adjacency():
    assert set(data("operating")) == {"Bogus Basin", "Tamarack", "Brundage"}
    contacts = data("Front/contacts")
    for d in contacts.values():
        for x in d["screen"].values():
            assert set(x["gap_m"]) == set(lane.RESORTS)
            assert x["land"] == "unresolved" and not x["inside_or_5m"]
    rows = data("Front/layouts")
    assert len(rows) == 2707
    assert len({tuple(sorted(v["ids"])) for v in rows.values()}) == len(rows)
    for x in rows.values():
        assert x["status"] != "pass" and len(x["ids"]) <= 5 and len(x["travel"]) == 7
        d = contacts[x["county"]]
        assert lane.previous.verified(x["ids"], d)
        if "grid" in x:
            assert all(
                max(v["depth_m"], v["width_m"]) <= 5
                for i in x["ids"]
                for v in d["flags"][i]["layers"].values()
            )
            assert x["fit"]["status"] == "qualified"
    assert len(data("native")) == 10
    for grid in data("grids").values():
        assert grid["identity"] and all(
            v["resolution_m"] == 1 and not v["different"] for v in grid["identity"]
        )


def test_oregon():
    rows = data("fill")
    assert Counter(v["code"] for v in rows) == {"41023": 494, "41059": 64}
    assert not any(v["status"] == "no_10m_window" for v in rows)
    assert sum("corner" in v for v in rows) == 214
    assert sum("terrain" in v for v in rows) == 21
    for x in rows:
        if "terrain" in x:
            t = x["terrain"]
            assert t["threshold_m"] == lane.scan.MIN and not t["missing"]
            assert not any(u["keep"] for u in t["upper"])


def test_controls_meter_privacy():
    s = data("summary")
    assert (
        s["gate_sha256"] == sha256(Path(lane.e.gate.__file__).read_bytes()).hexdigest()
    )
    assert (
        s["module"]
        == lane.scan.PIN
        == sha256(Path(lane.scan.private.__file__).read_bytes()).hexdigest()
    )
    assert s["calibration"] == lane.read(lane.g.ROOT / "data/s2p90/control.json")
    assert min(s["free_bytes"]) >= 6 * 2**30 and sum(s["transfers"].values()) <= 2**30
    assert all(s["cleanup"]["removed_bytes"].values())
    for p in lane.D.rglob("*.json"):
        safe(lane.read(p))


def test_native_controls():
    rows = data("native")
    assert Counter(x["terrain"]["return_m"] for x in rows.values()) == {
        97.007080078125: 8,
        79.7559814453125: 1,
        82.3641357421875: 1,
    }
    for v in rows.values():
        t = v["terrain"]
        assert v["status"] == "fail" and not t["missing"]
        assert t["fit"]["floor_m"] == v["fit"]["floor_m"]
        assert t["shortfall_m"] == 150 - t["return_m"] > 5
    assert len(data("edges")["starts"]) == 40
    assert len(data("sites")) == 40
    assert set(data("prior")) <= set().union(
        *(set(v["flags"]) for v in data("Front/contacts").values())
    )


def test_no_silent_deferrals():
    rows = data("Front/layouts")
    corridors = data("Front/corridors")
    assert all(x["status"] != "deferred" for x in rows.values())
    pending = [v for v in rows.values() if v["status"] == "pending_lidar"]
    assert len(pending) == 805
    for x in pending:
        assert x["reason"].strip()
        rank = x["complete_rank"]
        assert x["outside_m"][str(rank)] == 0
        assert x["coarse_return_m"] == corridors[rank - 1]["drop_m"]
