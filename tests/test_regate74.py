"""MT/WY regional evidence, separate from the shared calibration."""

import gzip
import json
import sys
from pathlib import Path
from unittest.mock import patch
from collections import Counter

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_regate74 as r
    from check_snowrecon_story import safe

d = r.read(r.DOC / "results.json")


def test_archive():
    cal = r.CAL["corridor"]["calibration"]
    ranked = []
    states = Counter()
    previous = float("inf")
    with gzip.open(r.OUT / "paths.jsonl.gz") as archive:
        for raw in archive:
            v = json.loads(raw)
            assert previous >= v["rank_m"] == v["drop_m"] * cal["median"]
            assert v["drop_m"] * cal["p90"] >= 150
            assert v["high_m"] - v["floor_m"] >= 150 and v["upper_m"] >= 50
            assert v["triage_only"] and v["line"][-1] == int(v["id"].split(".")[1])
            if not v.get("prior") and len(ranked) < 40:
                ranked.append(v["id"])
            states[v["state"]] += 1
            previous = v["rank_m"]
    assert states == d["states"] == {"MT": 93726, "WY": 17153}
    assert (
        ranked
        == list(d["land"])
        == [
            f["properties"]["id"]
            for f in r.read(r.DOC / "corridors.geojson")["features"]
        ]
    )
    assert Counter(v["reason"] for v in d["land"].values()) == {
        "private base": 4,
        "public_corridor (no private lot)": 34,
        "tribal property (no private lot)": 2,
    }


def test_private():
    for v in d["layouts"].values():
        assert not v["claim"] and not v["promote"] and v["getting_there_km"]
        assert len(v["lots"]) <= 5
        for i in v["objects"]:
            part = d["rings"][i]
            assert max(part["pad_gap_m"], part["sma_gap_m"]) <= 5
            assert r.a.m.permitted(part["sources"])
            assert part["neighbours"][i]["reason"] == "anchor"
        if "lidar" not in v:
            assert v["reason"] == r.gate.floor_status(v["fit"]) == "no_R0_floor"
            continue
        m = v["lidar"]
        assert m["fit"]["floor_m"] == v["fit"]["floor_m"]
        assert m["assessment"] == "fail" and not m["gates"]["floor"]["pass"]
        assert m["gates"]["intermediate"]["threshold"] == 150 and not m["missing"]
        assert (
            m["routes"].keys() >= {"cat", "return"}
            and "avalanche_exposure" in m["exposure"]
        )
        assert v["native"] and v["grid"]["missing"] == 0
    assert sum("lidar" in v for v in d["layouts"].values()) == 3
    assert d["rings"]["35366998"]["pad_gap_m"] == 5.290810134013141
    assert d["rings"]["35366998"]["reason"] != "eligible"
    assert len(d["near"]) == 23
    for v in d["near"].values():
        assert not v["promote"] and r.gate.floor_status(v["fit"]) == "floor_near_miss"
        assert len(v["fit"]["stations"]) == v["fit"]["n"]


def test_privacy_meter_and_holds():
    safe(d)
    for f in r.OUT.glob("*.json"):
        safe(r.read(f))
    assert not any(r.read(r.OUT / "handoff.json").values())
    assert set(r.read(r.OUT / "suspended.json")["regional"].values()) == {
        "pending_regate (v20.74)"
    }
    assert d["minimum_free"] >= 5 * 2**30 and d["meter"] <= 2**31
    assert d["windows"] < d["scheduled"] and d["no_10m_window"]


def test_adding_steep_land_keeps_original():
    graph = {"original": {"steep"}, "steep": {"original"}}
    assert r.gate.same_owner(graph, dict.fromkeys(graph, 1), {"original"}) == [
        ("original",),
        ("original", "steep"),
    ]


def test_native_corridor_matches_unmasked_graph(tmp_path):
    import ctypes, subprocess, shutil
    import pytest
    import numpy as np
    from affine import Affine

    if not shutil.which("c++"):
        pytest.skip("Native scan needs a C++17 compiler")
    lib = tmp_path / "scan.so"
    args = ["c++", "-std=c++17", "-O2", "-shared", "-fPIC"]
    sdk = Path("/Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk")
    if sys.platform == "darwin" and sdk.exists():
        args += ["-isysroot", str(sdk)]
    subprocess.run(
        [*args, str(r.edge.ROOT / "scripts/snowrecon_gate74.cpp"), "-o", str(lib)],
        check=True,
    )
    engine = ctypes.CDLL(str(lib))
    t = Affine(10, 0, 0, 0, -10, 50)
    z = np.tile(
        np.r_[2400 + np.arange(10, 0, -1) * 8, 2400 - np.arange(65) * 3.5], (5, 1)
    ).astype("float32")
    path = next(r.gate.paths(z, t))
    links = np.full(z.shape, -1, np.int32)
    sink = links.copy()
    counts = np.zeros(3, np.int32)
    peaks = np.empty(2)
    ptr = lambda a: ctypes.c_void_p(a.ctypes.data)
    engine.scan(
        ptr(z),
        75,
        5,
        ctypes.c_double(150 / r.CAL["corridor"]["calibration"]["p90"]),
        ptr(links),
        ptr(sink),
        ptr(counts),
    )
    i = int(path["cells"][0])
    j = sink.flat[i]
    assert j >= 0 and z.flat[i] - z.flat[j] == path["drop_m"] and z.flat[j] < 2236
    engine.upper74(ptr(z), 75, 5, i, ptr(peaks))
    upper = r.gate.upper(z, t, i, 2236)
    assert upper["keep"] and list(peaks) == [upper["high_m"], upper["upper_m"]]
