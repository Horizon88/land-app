import inspect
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
    import snowrecon_rescreen106 as r
    from check_snowrecon_story import safe


def data(key):
    return r.read(r.D / (key + ".json"))


def test_coverage():
    diff = data("diff")
    counts = Counter(x["change"] for x in diff.values())
    assert counts == {
        "newly eligible": 83,
        "still over 5 m": 1752,
        "unchanged eligibility": 2376,
        "unresolved": 5,
    }
    assert set(data("summary")["pr"]) == {
        "594",
        "604",
        "613",
        "622",
        "636",
        "644",
        "651",
        "655",
        "666",
        "669",
        "672",
    }
    assert all(
        x["county"] not in ("Klamath", "Grant", "Umatilla") for x in diff.values()
    )
    for pr, name in [(636, "private91"), (651, "id95"), (666, "king101")]:
        for path in (r.D.parent / name).glob("*/layouts.json"):
            for key, old in r.read(path).items():
                row = diff[f"{pr}/{path.parent.name}/{key}"]
                assert (old["ownership"], old["status"]) == (
                    row["ownership"],
                    row["old"],
                )
    for key, old in r.data("king101/king")["rows"].items():
        assert diff["666/King/" + key]["ownership"] == old["status"]
    assert sum(k.startswith("672/") for k in diff) == 82
    assert len(data("holds")) == 6
    assert all(row["new"] != "pass" for row in diff.values())


def test_original_lot_rule():
    diff = data("diff")
    metrics = data("sources")
    assert sum(map(len, metrics.values())) == 607
    for key, x in diff.items():
        if key.startswith(("669/", "672/")):
            continue
        biggest = max(
            max(v["width_m"], v["depth_m"])
            for i in x["ids"]
            for v in metrics[x["county"]][i].values()
        )
        assert biggest == x["max_m"]
        assert (biggest > 5) == (x["new"] == "boundary review")
        if x["change"] == "newly eligible":
            assert x["ownership"] in ("single", "same record")
            assert x["parts"] == 1 and x["old"] == "fragmented footprint"
            assert min(x["outside_m"].values()) == 0
            assert x["coarse_m"] >= r.scan.MIN and x["upper_m"] >= 50
            assert x["fit"]["status"] == "qualified"
            assert len(x["travel"]) == 7
            assert x["new"] == "fail" or (x["new"] == "pending_lidar" and x["reason"])
    assert all(x["new"] == r.e.EXCLUDED for x in list(diff.values())[-48:])
    assert all(
        x["new"] == "operating land review"
        for x in diff.values()
        if "RP38N14E270010A" in x["ids"]
    )


def test_native():
    diff = data("diff")
    assert len(data("native")) == 15 and len(data("bear")) == 8
    assert set(data("bear")) == {
        i for i, x in r.data("se103/layouts").items() if x["status"] == "pending_lidar"
    }
    for label, maximum in [("native", 132.2279052734375), ("bear", 97.74267578125)]:
        rows = data(label)
        assert max(x["measurement"]["return_m"] for x in rows.values()) == maximum
        for key, x in rows.items():
            t = x["measurement"]
            assert (
                x["status"] == "fail"
                and not t["missing"]
                and t["shortfall_m"] == 150 - t["return_m"]
            )
            assert len(x["travel"]) == 7
            if label == "native":
                row = diff[key]
                checks = data("grids")[row["grid"]]["identity"]
            else:
                row = r.data("se103/layouts")[key]
                checks = r.data("se103/grids")["se103-4"]["identity"]
            assert row["fit"]["floor_m"] == t["fit"]["floor_m"]
            assert sum(v["valid"] for v in checks) > 0 and all(
                v["resolution_m"] == 1 and not v["different"] for v in checks
            )


def test_washington():
    windows = data("windows")
    counts = Counter(x["status"] for c in windows.values() for x in c.values())
    assert counts == {"floor_triage": 158, "inventory": 13}
    for c, table in windows.items():
        for x in table.values():
            assert (x["fit"]["n"] < 5) == (x["status"] == "floor_triage")
            if x["status"] == "inventory":
                assert c in ("Columbia", "Garfield")
                assert len(data("strips")[c]["sha256"]) == 64
    assert len(data("corners")) == 73
    assert len(data("blocks")) == 30
    assert all(x["fit"]["status"] == "floor_near_miss" for x in data("blocks").values())
    assert all(
        x["status"] in ("boundary review", "floor_near_miss")
        for x in data("garfield")["options"].values()
    )
    areas = data("areas")
    assert areas["Spout Springs"]["status"] == "abandoned"
    assert all(
        areas[k]["status"] == "operating"
        for k in ["49° North Mountain Resort", "Bluewood", "Mt. Spokane"]
    )


def test_controls():
    d = data("summary")
    assert d["controls"] == r.read(r.g.ROOT / "data/s2p90/control.json")
    assert d["s2"] == sha256(Path(r.scan.gate.__file__).read_bytes()).hexdigest()
    assert (
        d["private"] == sha256(Path(r.scan.private.__file__).read_bytes()).hexdigest()
    )
    assert (
        d["footprint"]
        == sha256(inspect.getsource(r.shared_footprint).encode()).hexdigest()
        == r.data("se103/summary")["footprint"]
    )
    assert sum(x["bytes"] for x in d["meters"].values()) < 2**30
    assert min(min(x["disk"]) for x in d["meters"].values()) >= 6 * 2**30
    for p in r.D.glob("*.json"):
        safe(r.read(p))
