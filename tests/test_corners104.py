"""Offline review of the remainder and Cascades, including holds and control lots."""

import json, sys, re
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "docs/snowrecon_us/corners104"
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    import snowrecon_cascades104 as west
    import snowrecon_remainder104 as mt
    from check_snowrecon_story import safe


def read(stem):
    return json.loads((D / (stem + ".json")).read_bytes())


def test_ranking():
    x = read("ranking")
    peaks = read("../edge102/peaks")
    old = read("../edge102/blocks")
    assert mt.rank_key(old[0], peaks[old[0]["corner"]]) is None
    assert x["excluded"][old[0]["corner"]]["reason"] == "implausible extrapolation"
    assert x["order"] == [v["corner"] for v in old[20:]]
    assert len(x["order"]) == 5956
    assert (
        x["benchmark"]["corner"] == mt.WEST
        and x["benchmark"]["cell_gap_m"] == 0.9009776540697114
    )
    assert set(x["benchmark"]["lots"]) == set(read("../edge102/benchmark")["lots"])
    assert x["source"] == read("../edge102/strips")
    batches = read("batches")
    rows = read("layouts")
    assert len(rows) == 1495 and len(read("neighbours")) == 500
    for j, b in enumerate(batches):
        subset = [
            v
            for v in rows.values()
            if any(b["first"] <= n <= b["last"] for n in v["ranks"])
        ]
        assert (
            b["first"] == 21 + 25 * j and b["last"] == 45 + 25 * j and b["blocks"] == 25
        )
        assert b["layouts"] == len(subset)
        assert b["coarse"] == sum("best" in v.get("screen", {}) for v in subset)
        assert b["streak"] == (
            0 if b["coarse"] else 1 + (batches[j - 1]["streak"] if j else 0)
        )
    assert [v["streak"] for v in batches[-4:]] == [0, 1, 2, 3]
    assert max(v["streak"] for v in batches[:-1]) < 3
    assert not rows.keys() & read("citations")["closed"].keys()


def test_masks():
    sh = mt.sh
    lot = sh.box(0, 0, 100, 100)
    next_lot = sh.box(100, 0, 200, 100)
    layers = {"pad": sh.box(95.1, 0, 100, 100), "sma": sh.box(99.9, 0, 100, 100)}
    p, z = mt.permitted_footprint(lot, layers)
    assert p.equals(lot) and mt.c.contact(p, next_lot)["connected"]
    layers["tribal"] = sh.box(0, 0, 5.1, 100)
    q, v = mt.permitted_footprint(lot, layers)
    assert q.equals(sh.box(5.1, 0, 100, 100)) and v["pad"] == z["pad"]
    for other in (sh.box(100, 100, 200, 200), sh.box(100.01, 0, 200, 100)):
        assert not mt.c.contact(lot, other)["connected"]


def test_cascades():
    summary = read("summary")
    counties = summary["counties"]
    assert {v["county"] for v in counties.values() if v["status"] != "processed"} == {
        "Coos",
        "Curry",
    }
    assert sum(v.get("counts", {}).get("strip", 0) for v in counties.values()) == 134122
    assert west.grouping("53033", {"group": 1}) == "contact_only"
    assert west.grouping("41005", {"group": None}) == "ownership_unverified"
    peaks = {}
    for st in ["OR", "WA"]:
        p = read(st + "-corners")
        assert len(p) == sum(
            v.get("counts", {}).get("within12", 0)
            for v in counties.values()
            if v["state"] == st
        )
        peaks.update(p)
    ranked = read("west-blocks")
    assert sum(x["corner_count"] for x in ranked) == 8047
    assert [x["rank"] for x in ranked if "rank" in x] == list(range(1, 21))
    for x in ranked:
        p = peaks[x["corner"]]
        assert p["cell_gap_m"] <= 5 and p["floor_triage"]["n"] >= 5
        if x["grouping"] != "comparison matched":
            assert len(x["members"]) == 1 and "rank" not in x
    assert len(read("west-neighbours")) == 20
    assert len(read("citations")["closure"]["OR"]) == 22
    assert all(x["status"] == "processed" for x in counties.values() if x.get("counts"))


def test_results():
    for prefix, count, limit in [("", 1495, 15), ("west-", 154, 10)]:
        rows = read(prefix + "layouts")
        layers = read(prefix + "boundary")
        assert len(rows) == count == len({frozenset(x["lots"]) for x in rows.values()})
        flags = [v["land"] == west.EX for v in rows.values()]
        assert flags == sorted(flags)
        assert sum("grid" in x for x in rows.values()) == 7 <= limit
        for x in rows.values():
            assert not x["claim"] and not x["promote"] and 1 <= len(x["lots"]) <= 3
            assert len(x["travel_km"]) == 7 and x["reason"] not in ("pass", "queued")
            if "screen" in x:
                assert x["screen"]["threshold_m"] == 150 / mt.paths.ratio["p90"]
                assert all(
                    max(z["width_m"], z["depth_m"]) <= 5
                    for i in x["lots"]
                    for z in layers[i]["sources"].values()
                )
            if "measurement" in x:
                assert x["land"] != west.EX and x["fit"]["status"] == "qualified"
                assert (
                    x["screen"]["best"]["above_m"] >= 150
                    and x["screen"]["best"]["upper_m"] >= 50
                )
                assert not x["native"]["missing"] and all(
                    t["different"] == 0 and t["resolution_m"] == 1
                    for t in x["identity"]
                )
    trio = [v for v in read("layouts").values() if 96 in v["ranks"]]
    assert len(trio) == 5 and {v["fit"]["floor_m"] for v in trio} == {
        1946.9524480597918
    }
    (row,) = [v for v in trio if "measurement" in v]
    m = row["measurement"]
    assert (
        m["return_m"] == 241.3802490234375
        and m["cat_clear"]
        and m["return_line_clear"]
        and row["reason"] == "steep terrain review"
    )
    assert len(read("handoff")) == 7
    controls = read("summary")["controls"]
    assert all(v["land"] == west.EX for v in controls)
    assert any(len(v.get("features", [])) == 26 for v in controls)
    assert {384, 459} <= {v.get("rank") for v in controls}


def test_release():
    for file in D.iterdir():
        body = file.read_text()
        safe(json.loads(body) if file.suffix == ".json" else body)
        assert not re.search(
            r'"(Owner\w*|grantee|holder_name|address|mailing|street|zip)"\s*:',
            body,
            re.I,
        )
    for v in read("requests").values():
        assert (
            sum(x.get("bytes", 0) for x in v["requests"])
            <= v["reserved"]
            <= v["limit"]
            == 2**30
        )
        assert all(
            x["free_bytes"] >= 6 * 2**30 and "?" not in x["url"] for x in v["requests"]
        )
    for v in read("disk").values():
        assert min(v["before"], v["after"]) >= 6 * 2**30 and v.get("removed", True)
