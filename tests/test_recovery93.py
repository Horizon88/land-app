import os
import sys
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

with (
    patch.dict(os.environ, SNOW_NEIGHBOUR_WORK=os.devnull),
    patch.object(
        sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
    ),
):
    import snowrecon_recovery93 as lane
    from check_snowrecon_story import safe


def data(name):
    return lane.read(lane.D / (name + ".json"))


def test_pierce():
    assert lane.strict(99, 100, [-0.5, 0.5])
    assert not lane.strict(100, 100, [])
    assert not lane.strict(98, 100, [0])
    assert not lane.strict(100, 100, [0, -0.50001])
    old = lane.read(lane.where("South Cascades") / "layouts.json")
    d = data("pierce")
    assert len(d) == 4
    for key, v in d.items():
        assert v["missing"] == old[key]["terrain"]["missing"] == v["required"]
        assert not v["dem"] and v["lpc"] and v["status"] == "pending_lidar_final"
        assert len(v["travel"]) == 7 and v["check"]["polygon_m"]["Crystal Mountain"] > 5
        assert all(
            not x["accepted"] and x["control_cells"] == 0
            for x in v["projects"].values()
        )
        assert not set(v["projects"]).intersection(data("pierce-projects")["projects"])


def test_native():
    d = data("kootenai")
    grid = lane.read(lane.scan.D / "grids.json")["native91-01"]["info"]
    assert all(d["grid"][n] == grid[n] for n in ("bounds", "epsg", "sha256"))
    assert d["identity"] and all(
        v["resolution_m"] == 1 and not v["different"] for v in d["identity"]
    )
    assert len(d["neighbors"]) == 4 and len(d["layouts"]) == 15
    for links in d["neighbors"].values():
        assert all(
            e["lot"] in d["neighbors"]
            for e in links
            if e["same_record"] and e["shared_m"]
        )
    assert d["proof"]["starts"] == 90123 and not d["proof"]["starts_at_150"]
    assert d["proof"]["best_m"] == 143.494384765625
    assert sum(v["status"] == "disconnected" for v in d["layouts"].values()) == 1
    for v in d["layouts"].values():
        assert len(v["travel"]) == 7
        if "terrain" in v:
            assert not v["terrain"]["missing"]
            assert v["fit"]["floor_m"] == v["terrain"]["fit"]["floor_m"]
            assert v["short_m"] == 150 - v["terrain"]["return_m"] > 5
            assert v["status"] == "no_same_owner_recovery"


def test_manual():
    src = data("sources")
    assert src["counties"]["Custer"]["alternate"]["count"] == 6628
    assert src["counties"]["Lemhi"]["county_http_error"] == 403
    paths = data("Salmon/corridors")
    c = data("Salmon/coverage")
    assert len(paths) == 40 and len(c["windows"]) == 206
    assert (
        len(paths) + len(c["rejected_upper"]) + c["below_cut"] == c["distinct_bottoms"]
    )
    assert sum(bool(t["custer"]["polygons"]) for t in paths) == 26
    for x in paths:
        assert (
            x["basis"] == "private_by_exclusion"
            and x["ownership"] == "ownership_unverified"
        )
        assert x["status"] == "manual ownership review" and x["triage_only"]
        assert not set(x).intersection(
            {"ids", "lots", "block", "candidate", "tier", "same_record"}
        )
        assert x["source_sha256"] == c["windows"][x["window"]]["sha256"]
        assert len(x["travel"]) == 7


def test_controls():
    s = data("summary")
    assert (
        s["private_module"]
        == sha256(Path(lane.scan.private.__file__).read_bytes()).hexdigest()
    )
    assert s["modes"]["modes"]["S2"] == s["modes"]["modes"]["S2-P"]
    assert s["controls"][-1]["label"] == "Yellowstone Club"
    assert all(v["land"] == lane.g.gate.EXCLUDED for v in s["controls"][1:])
    assert 0 < s["bytes"] <= 2**31 and min(s["free_bytes"]) >= 6 * 2**30
    for p in lane.D.rglob("*.json"):
        safe(lane.read(p))
