import json, sys, subprocess
from pathlib import Path
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_return_cascades as r
from snowrecon_return_cascades import OUT, read
from snowrecon_rank64 import verdict
from check_snowrecon_story import safe


def test_calibration_before_land(tmp_path, monkeypatch):
    d = read(OUT / "calibration.json")
    assert sum(x["ratio"] is not None for x in d.values()) == 4
    for v in d.values():
        if v["ratio"] is None:
            assert v["vertical_m"] == 0
        else:
            assert v["ratio"] == v["lidar_m"] / v["proxy_m"]
    monkeypatch.setattr(r, "OUT", tmp_path)
    monkeypatch.setattr(r.nw, "fetch", lambda *args: pytest.fail("early network request"))
    for action in [r.land, r.crosscheck]:
        with pytest.raises(FileNotFoundError):
            action()
    r.save(tmp_path / "calibration.json", d)
    with pytest.raises(AssertionError):
        r.crosscheck()


def test_two_node_walk(tmp_path):
    src = r.ROOT / "scripts/snowrecon_return_cascades.cpp"
    sdk = Path("/Library/Developer/CommandLineTools/SDKs/MacOSX15.4.sdk")
    cmd = ["c++", "-std=c++17"]
    if sdk.is_dir():
        cmd += ["-isysroot", str(sdk)]
    subprocess.run(cmd + [str(src), "-o", "walk"], cwd=tmp_path, check=True)
    (tmp_path / "neighbors").write_text("-1 -1 -1 -1 0 1 -1 -1 -1\n-1 -1 -1 0 1 -1 -1 -1 -1\n")
    z = np.full((2, 200, 200), np.nan, np.float32)
    band = np.zeros(z.shape, np.uint8)
    for x in range(165, 231):
        idx = x // 200, 90, x % 200
        z[idx] = 1000 + (180 - x) * (6 if x < 180 else 3)
        band[idx] = 2 if x < 180 else 1

    def run():
        z.tofile(tmp_path / "z")
        band.tofile(tmp_path / "zone")
        return subprocess.check_output(["./walk"], cwd=tmp_path, text=True).splitlines()

    assert len(run()) == 1
    band[1, 90, 0] = 0
    assert not run()
    band[1, 90, 0] = 1
    band[0, 90, :172] = 0
    assert not run()


def test_every_directed_path():
    features = read(OUT / "corridors.geojson")["features"]
    assert len(features) == 4288
    for region in r.MASKS:
        nodes = r.nodes(region)
        rows = [x for x in features if x["properties"]["region"] == region]
        assert len(rows) == (265 if region == "eor" else 4023)
        transform = r.prev.project if region == "cascades" else r.old.project
        for a in rows:
            p = a["properties"]
            assert not {"tier", "score", "pass", "claim"} & p.keys()
            line = np.array(a["geometry"]["coordinates"])
            x, y = transform(*line[:, :2].T)
            pitch = np.degrees(np.arctan(-np.diff(line[:, 2]) / np.hypot(np.diff(x), np.diff(y))))
            assert pitch.min() >= 15 - 1e-7 and pitch.max() <= 25 + 1e-7
            assert p["top_m"] - p["bottom_m"] == p["return_m"] >= 150
            assert line[0, 2] == p["top_m"] and line[-1, 2] == p["bottom_m"] >= p["floor_m"]
            assert p["upper_m"] >= 50 and 0 < p["upper_distance_m"] <= 500
            assert 0 <= p["steep_pct"] <= 100 and p["upper_cells"] > 0
            assert nodes[tuple(p["node"])] == (p["floor_m"], p["n"], p["r2"], p["county"])
            assert all(
                h >= nodes[tuple(key)][0]
                for key, h in zip(np.rint(np.column_stack([x, y]) / 2000) * 2000, line[:, 2])
            )
    order = [(a["properties"]["return_m"], a["properties"]["upper_m"]) for a in features]
    assert order == sorted(order, reverse=True)


def test_shortlist_and_stops():
    top = read(OUT / "top40.json")
    assert [r["ordinal"] for r in top] == list(range(1, 41))
    assert len({r["base_group"] for r in top}) == 14
    assert sum(r["operating_distance_m"] <= 5 for r in top) == 9
    for row in top:
        assert row["sma_public"] and row["public_only"] and row["base_public"]
        assert row["land"] == "public_corridor (no private lot)"
        assert abs(row["length_m"] - row["public_m"]) < 1e-6
        for x in row["intersections"]:
            assert x["eligible_geometry"] == (x["base"] or x["share"] >= 0.5)
        assert row["rule10"] == verdict(dict(inside=False, distance_m=row["operating_distance_m"]), {})
    assert verdict(dict(inside=False, distance_m=5), {}).startswith("not a lead")
    assert (
        verdict(dict(inside=False, distance_m=6), {"lots": {"a": {"irs": "non_club_exempt"}}})
        == "unresolved"
    )
    h = read(OUT / "handoff.json")
    assert h["blocks"] == h["measured"] == h["rule7"] == [] and "403" in h["wa_dnr"]
    assert not any(
        "return_cascades" in str(v) for v in read(r.D / "snowrecon_us_lidar_claims.json").values()
    )


def test_privacy_and_budget():
    for file in [*OUT.glob("*.json"), r.PUBLIC / "cards.json"]:
        safe(read(file))
    runs = read(OUT / "runs.json")
    for log in [read(OUT / "land-sources.json"), *[v["meter"] for v in runs.values()]]:
        assert sum(x["bytes"] for x in log["requests"]) == log["bytes"] <= 2**31
        assert all(min(x["before"], x["after"]) >= 5 * 2**30 for x in log["requests"])
