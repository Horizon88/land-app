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
    import snowrecon_se103 as b
    from check_snowrecon_story import safe


def data(name):
    return b.read(b.D / (name + ".json"))


def test_scope():
    north = [
        "Adams",
        "Blaine",
        "Boundary",
        "Benewah",
        "Bonner",
        "Clark",
        "Clearwater",
        "Custer",
        "Butte",
        "Boise",
        "Kootenai",
        "Idaho",
        "Lemhi",
        "Shoshone",
        "Valley",
    ]
    assert not any(b.allowed(c) for c in north)
    strips = data("strips")
    assert (
        strips["Cassia"]["status"] == "floor_triage"
        and strips["Cassia"]["windows"] == 97
    )
    assert (
        data("gem")["secure_requests"] == 0
        and data("gem")["status"] == "no_open_parcel_geometry"
    )
    assert all(b.allowed(x["county"]) for x in data("peaks").values())
    assert all("rows" not in v for v in strips.values())
    assert len([c for c in strips if b.allowed(c)]) == 11
    for c, s in strips.items():
        if b.allowed(c):
            assert len(s["sha256"]) == 64 and s["within_km"] == sum(
                s["counts"].values()
            )
            assert s["features"] == data("sources")[c]["count"]
            assert not s["null_geometry"]


def test_parcel_boundaries_and_corners():
    peaks = data("peaks")
    assert len(peaks) == len({(x["county"], x["oid"]) for x in peaks.values()}) == 3963
    assert len(peaks) == sum(
        v.get("counts", {}).get("edge", 0) for v in data("strips").values()
    )
    assert sum(x.get("cell_gap_m", 6) <= 5 for x in peaks.values()) == 2087
    for v in peaks.values():
        if "fit" in v:
            assert (v["status"] == "floor_triage") == (v["fit"]["n"] < 5)
    assert len(data("blocks")) == 1328
    selected = [x for x in data("blocks") if "rank" in x]
    assert len({x["block"] for x in selected}) == 16


def test_records_resorts():
    records = data("neighbors")
    assert set(b.previous.TARGETS) == set(data("operating"))
    assert {"Grand Targhee", "Beaver Mountain"} <= set(data("operating"))
    for v in records.values():
        assert set(v["gap_m"]) == set(data("operating"))
        if v["inside_or_5m"] or v["operating_name"]:
            assert v["land"] == b.e.EXCLUDED
        for j in v["neighbors"]:
            assert not v["hold"] and not records[j]["hold"]
            assert any(
                x["feature"] == j and x["shared_m"] > 0 and x["same_record"]
                for x in v["contacts"]
            )
    assert not b.clean_token("UNKNOWN")


def test_gate_and_missing_cases():
    rows = data("layouts")
    assert len(rows) == 82
    assert len({frozenset(x["lots"]) for x in rows.values()}) == len(rows)
    counts = Counter(x["status"] for x in rows.values())
    assert counts == data("summary")["outcomes"]
    assert not counts["pass"] and not counts["deferred"]
    assert len([x for x in rows.values() if "grid" in x]) == 10
    assert len({x["rank"] for x in rows.values() if "grid" in x}) == 1
    for x in rows.values():
        assert len(x["travel"]) == 7 and len(x["lots"]) <= 3
        t = x["terrain"]
        assert not t["missing"] and t["threshold_m"] == b.scan.MIN
        if x["status"] == "pending_lidar":
            assert x["reason"] and t["best_m"] >= b.scan.MIN
        if "grid" in x:
            assert (
                x["parts"] == 1
                and x["edge_max_m"] <= 5
                and x["fit"]["status"] == "qualified"
            )
            assert any(y["keep"] for y in t["upper"])
            n = x["native"]
            if not n["missing"]:
                checks = data("grids")[x["grid"]]["identity"]
                assert checks and all(
                    q["resolution_m"] == 1 and not q["different"] for q in checks
                )
                assert n["fit"]["floor_m"] == x["fit"]["floor_m"]
                assert n["shortfall_m"] == 150 - n["return_m"]


def test_privacy_meter_controls():
    d = data("summary")
    assert (
        d["footprint"]
        == "f18158854768b0b087cf533154a38e8d5ad530fb0c08622d86e2da5a7fb00734"
    )
    assert d["gate"] == sha256(Path(b.scan.gate.__file__).read_bytes()).hexdigest()
    assert (
        d["private"] == sha256(Path(b.scan.private.__file__).read_bytes()).hexdigest()
    )
    assert d["calibration"] == b.read(b.g.ROOT / "data/s2p90/control.json")
    assert sum(d["transfers"].values()) < 2**30 and min(d["disk"]) >= 6 * 2**30
    assert d["cleanup"]["removed_bytes"] > 0
    for p in b.D.glob("*.json"):
        safe(b.read(p))


def test_permitted_footprint():
    box = b.sh.box
    p, q = box(0, 0, 20, 100), box(20, 0, 40, 100)
    for detailed in [False, True]:
        for width in [4.9, 5, 5.1]:
            layers = {
                "pad": box(20 - width, 0, 20 + width, 100),
                "sma": box(0, 0, 40, 0.1),
            }
            a, metrics = b.permitted_footprint(p, layers, detailed=detailed)
            c, _ = b.permitted_footprint(q, layers, detailed=detailed)
            if width <= 5:
                assert a.equals(p) and c.equals(q)
                assert a.boundary.intersection(c.boundary).length == 100
            else:
                assert a.equals(p.difference(layers["pad"]))
                assert c.equals(q.difference(layers["pad"]))
                assert a.disjoint(c)
            if detailed:
                assert abs(metrics["pad"]["width_m"] - width) < 1e-5
                assert abs(metrics["sma"]["width_m"] - 0.1) < 1e-5


def test_original_outlines():
    changes = data("comparison")
    assert sum(x["old"] is not None for x in changes.values()) == 82
    for key, x in data("layouts").items():
        change = changes[key]
        assert change["new"]["status"] == x["status"]
        assert set(change["sources"]) == set(x["ids"])
        if x["edge_max_m"] <= 5:
            assert x["status"] != "boundary review"
            assert x["parts"] == len(change["original_parts_m2"])
            assert abs(x["area_m2"] - sum(change["original_parts_m2"])) < 1e-6
    lot = changes["Caribou-6114"]
    assert lot["original_shared_m"] == 0 and len(lot["original_parts_m2"]) == 2
    assert lot["new"]["area_m2"] > lot["old"]["area_m2"]
