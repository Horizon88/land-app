"""Read-only checks for the Carbon investigation and Oregon coverage log."""

import hashlib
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
    import snowrecon_carbon116 as lane
    from check_snowrecon_story import safe

x = lane.data("carbon116/carbon")


def test_no_guard_or_digest_edit():
    # The separate scope repair may be integrated on either side of this PR.
    paths = ["tests/test_" + k + ".py" for k in ["result95", "site87", "pending89"]]

    paths.extend(
        "docs/snowrecon_us/sweetgrass/sweetgrass." + ext for ext in ("json", "kml")
    )
    assert (
        hashlib.sha256(b"".join((ROOT / p).read_bytes() for p in paths)).hexdigest()
        in {
            "7c88b2666146d4aab1e3b94b6d9e03ec421ca0123030e7b8f1f5cf9396724c8a",  # main
            "aa6682451d16559959c360f3b67afc6c77d977c88f9578c3790119e8c5c57cc6",  # separate scope PR
        }
    )


def test_block():
    assert x["block"]["county_same"] and x["block"]["state_same"]
    assert not any(r["county_state_entity"] for r in x["block"]["flags"])
    assert len(x["block"]["contacts"]) == 34
    edges = {
        r["lot"]
        for r in x["block"]["contacts"]
        if r["anchor"] == "A" and r["same"] and r["edge_m"] > 0
    }
    assert edges == {"B", "N1", "N2"}
    assert len({r["lots"] for r in x["layouts"]}) == 8
    for r in x["layouts"]:
        if r["lots"] in ("A", "A+B"):
            assert r["floor_m"] == 2538.4987230043735 and r["parts"] == 1
        else:
            assert (
                r["n"] == 5
                and r["floor_m"] is None
                and r["status"] == "insufficient stations"
            )
    for k, v in x["lots"].items():
        assert (v["original_m2"] > v["retained_m2"]) == (k == "N2")
    for k in ("A", "B"):
        flags = x["lots"][k]["assessment"]
        assert not (
            flags["absolute"]
            or flags["relative_flag"]
            or flags["positive_improvement"]
            or flags["building_m2"]
        )


def test_route_and_restrictions():
    assert x["native"]["different"] == 0 and x["native"]["valid"] == 18102798
    assert x["rule10"]["indirect"] == "unresolved" and len(x["rule10"]["areas"]) == 7
    assert sum(r["entity"] + r["mail"] for r in x["rule10"]["areas"]) == 0
    assert [r["envelope_hits"] for r in x["rule10"]["permit_candidates"]] == [0, 0, 0]
    assert x["rule7"]["terms"].startswith("terms_unknown")
    assert x["rule7"]["road_of_record"] == x["rule7"]["winter"] == "unknown"
    assert x["rule7"]["nced"]["pubaccess"] == "XA"
    assert [r["lots"] for r in x["replays"]] == ["A", "A+B"]
    for r in x["replays"]:
        assert r["status"] == "unresolved" and r["start_m"] >= r["fit"]["floor_m"]
        assert r["terrain"]["return_m"] == 172.336669921875
        assert r["terrain"]["road_m"] == 213.84014163389713
        assert r["routes"]["clear"] == {"cat": True, "descent": True}
        assert r["routes"]["exposure"]["area_m2"] == 584 and len(r["travel_km"]) == 7
        assert r["sale"]["status"] == "unknown"
        for v in r["lines"].values():
            assert v["length_m"] == v["lots_m"]["A"] > 0 and v["outside_AB_m"] == 0
            assert len(v["easements_m"]) == 4 and set(v["easements_m"].values()) == {
                v["length_m"]
            }
        assert abs(r["lines"]["connector"]["length_m"] - r["terrain"]["road_m"]) < 1e-6


def test_pins_and_budget():
    b = lane.native.src("snowrecon_us_mt163/layouts")["replayed"][8]
    assert (b["return_m"], b["road_from_stop_m"]) == (
        224.04833984375,
        340.79615208920313,
    )
    w = lane.native.src("ut115/cards")[0]["stop"]
    assert (w["return_m"], w["road_m"]) == (174.94580078125, 405.71623984849856)
    a = lane.data("carbon116/audit")
    assert (
        a["minimum_free"] >= 6 * 2**30
        and a["bytes"] <= 2**29
        and a["pin"] == lane.prev.PIN
    )
    for p in lane.D.iterdir():
        raw = p.read_text()
        if p.suffix == ".json":
            safe(json.loads(raw))
        assert not any(k in raw for k in lane.LOTS)
        assert "lead" not in raw.lower()


def test_pending():
    rows = lane.data("carbon116/oregon")
    assert [r["rank"] for r in rows] == list(range(11, 23))
    for r in rows:
        assert r["status"] == "pending lidar" and not r["controls_pass"]
        assert r["previous_missing"] > 0 and len(r["travel"]) == 7
        assert ("unknown" in r["reason"]) == (r["http"] != 200)
