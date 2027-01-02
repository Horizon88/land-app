import json
from pathlib import Path
from measure import E, read, prior, verdict
from check_snowrecon_story import safe


def test_stops():
    r = read(E / "road.json")
    assert r["outcome"] == "no_road_lot_available"
    assert {v["lot"] for v in r["edges"] if v["same"] and v["edge_m"] > 0} == {
        "B",
        "N2",
    }
    assert len(r["layouts"]) == 4
    for v in r["layouts"]:
        assert (
            v["after_m"] == v["before_m"] == 1594.9275455761813
            and v["added_on_gap_m"] == 0
        )
        assert ("source" in v) == (v["fit"]["n"] == 6)


def test_guards():
    b = read(E / "b.json")

    def decision(
        road=1000, n=6, start=b["start_m"], verified=True, native=True, clear=True
    ):
        return verdict(
            dict(b["inputs"], road_m=road),
            dict(b["fit"], n=n),
            {},
            start,
            verified,
            native,
            clear,
        )

    assert decision(road=1000.00001) == "road_reach_short"
    assert decision(start=b["fit"]["floor_m"] - 0.001) == "start_below_floor"
    assert decision(verified=False) == "ownership_unverified"
    assert decision(native=False) == "pending_lidar"
    assert decision(n=5) == "no qualifying floor"
    assert decision(clear=False) == "route unresolved"


def test_standalone():
    b = read(E / "b.json")
    assert b["free_component_fit"]["floor_m"] == b["fit"]["floor_m"]
    assert b["margin_m"] == 214.20586155243745
    assert b["result"] == b["evaluation"]["tier"] == "fail"
    gates = b["evaluation"]["gates"]
    assert {k for k, r in gates.items() if r["pass"] == False} == {
        "capacity",
        "intermediate",
    }
    assert gates["capacity"]["value"] == 2.434531705172162
    assert b["clear"] and set(b["lines"]) == {"connection", "cat", "descent"}
    for line in b["lines"].values():
        assert (
            len(line["polyline"]) >= 2
            and line["off_B_m"] == 0
            and not any(line["overlap_m"].values())
        )
    assert b["exposure"]["area_m2"] == 4547
    a = read(E / "access.json")
    assert abs(sum(r["length_m"] for r in a["segments"]) - a["track_m"]) < 1e-6
    assert a["segments"][0]["classification"] == "B"


def test_origin_and_disk():
    card = read(Path("docs/snowrecon_us/peaks120/peaks.json"))["plots"][
        "D-us-peaks118-29a31f0766ff9e93"
    ]
    assert card["origin"]["point"] == read(prior / "native.json")[0]["high"]["point"]
    assert card["peak"]["distance_m"] == 4092.2575798638977
    assert card["association"] == "unresolved"
    assert all(r["delta_200m"] < 0 for r in read(E / "sector.json"))
    for f in E.glob("*.json"):
        safe(read(f))
    assert all(
        t["events"] == ["fetched", "used", "deleted"] for t in read(E / "tiles.json")
    )
    log = read(E / "requests.json")
    assert (
        min(e["free"] for e in log) > 6 * 2**30 and sum(e["bytes"] for e in log) < 2**30
    )
