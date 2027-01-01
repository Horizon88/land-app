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
    import snowrecon_blocks91 as b
    from check_snowrecon_story import safe


def data(name):
    return b.read(b.D / (name + ".json"))


def test_pins():
    s = data("summary")
    assert (
        s["private_module"] == sha256(Path(b.private.__file__).read_bytes()).hexdigest()
    )
    assert s["calibration"] == b.read(b.g.ROOT / "data/s2p90/control.json")
    assert s["calibration"]["modes"]["S2"] == s["calibration"]["modes"]["S2-P"]
    assert s["controls"][-1]["label"] == "Yellowstone Club"
    assert all(x["land"] == b.gate.EXCLUDED for x in s["controls"][1:])
    assert 0 < s["bytes"] <= 2**31 and min(s["free_bytes"]) >= 6 * 2**30
    for p in b.D.rglob("*.json"):
        safe(b.read(p))


def test_triage():
    s = data("summary")
    assert sum(v["previous"] for v in s["groups"].values()) + s["prior_outside"] == 80
    assert len(data("sites")) == 192
    assert s["groups"]["Salmon"]["selected"] is None
    for region, v in s["groups"].items():
        assert v["sha256"] == b.read(b.r.D / "unions.json")["groups"][region]["sha256"]
        if region == "Salmon":
            continue
        folder = b.where(region)
        c = b.read(folder / "coverage.json")
        paths = b.read(folder / "corridors.json")
        assert v["selected"] == len(paths) <= 40
        assert (
            len(paths) + len(c["rejected_upper"]) + c["below_cut"]
            == c["distinct_bottoms"]
        )
        assert sorted(paths, key=lambda x: -x["rank_m"]) == paths
        for x in paths:
            assert x["keep"] and x["triage_only"] and x["upper"]["keep"]
            assert x["source_sha256"] == c["windows"][x["window"]]["sha256"]
            assert b.sh.LineString(x["line"]).length == x["inside_m"]


def test_blocks():
    reserved = b.read(b.D.parent / "id79/review.json")["rows"]
    layouts = {}
    for p in b.D.glob("*/layouts.json"):
        d = b.read(p.with_name("contacts.json"))
        for k, x in b.read(p).items():
            layouts[k] = x
            ids = x["ids"]
            assert 1 <= len(ids) <= 5 and "+".join(ids) not in reserved
            assert len(x["travel"]) == 7 and x["status"] != "pass"
            evidence = d[x["county"]]
            if len(ids) > 1:
                assert all(set(ids) <= set(evidence["groups"][i]) for i in ids)
            if "grid" not in x:
                continue
            assert all(isinstance(evidence["contacts"][i], list) for i in ids)
            assert b.gate.floor_status(x["fit"]) == "qualified"
            assert min(x["outside_m"].values()) == 0
            for i in ids:
                layers = evidence["flags"][i]["layers"]
                assert len(layers) >= 3
                assert all(
                    max(a["depth_m"], a["width_m"]) <= 5 for a in layers.values()
                )
            t = x["terrain"]
            if t["missing"]:
                assert x["status"] == "pending_lidar"
                continue
            checks = data("grids")[x["grid"]]["identity"]
            assert checks and all(
                y["resolution_m"] == 1 and y["different"] == 0 for y in checks
            )
            assert t["shortfall_m"] == 150 - t["return_m"] > 5
            assert t["fit"]["floor_m"] == x["fit"]["floor_m"]
            if t["return_m"] == 143.494384765625:
                assert any(
                    "docs/snowrecon_us/id73/index.json" in refs
                    for refs in x["previous"].values()
                )
    assert len(layouts) == 544
    assert Counter(x["status"] for x in layouts.values()) == data("summary")["layouts"]
    assert len([v for v in layouts.values() if "grid" in v]) == 15
    assert sum(v["status"] == "pending_lidar" for v in layouts.values()) == 4
