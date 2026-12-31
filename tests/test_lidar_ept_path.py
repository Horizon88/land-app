"""Offline tests. The optional PDAL regression uses only a synthetic local point fixture."""

import hashlib, json, os, shutil, subprocess, sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_lidar_ept_path as e
import snowrecon_us_gates as gates


def read(name):
    return json.loads((e.OUT / (name + ".json")).read_bytes())


def test_paired_sources():
    proof = read("sources")
    for k in ("ept", "ugrc"):
        check = proof["equivalence"][k]
        assert check["accepted"] == e.accepted(check["controls"])
        for row, ref in zip(check["controls"], e.controls()):
            assert row["id"] == ref["id"] and row["bounds"] == ref["source"]["bounds"]
            assert row["cog"] == {key: ref["metrics"][key] for key in row["cog"]}
            if row["gaps"]:
                assert not row["accepted"]
            else:
                for key, v in e.compare(row["cog"], row["observed"]).items():
                    assert row[key] == v
    assert proof["equivalence"]["ugrc"]["accepted"]
    assert not e.accepted([dict(id="same", accepted=True)] * 2)
    assert proof["portals"]["wa"]["http"] == 403
    assert all(
        x.get("accepted") or x.get("reason") or x.get("controls") for x in proof["equivalence"].values()
    )


def test_tolerance():
    ref = dict(return_m=151, vert_above_floor_m=150, steep_max_run_m=99.9)
    assert e.compare(ref, dict(ref, return_m=150.5))["accepted"]
    for delta in [
        dict(return_m=150.49999),
        dict(vert_above_floor_m=150.50001),
        dict(steep_max_run_m=100),
    ]:
        assert not e.compare(ref, dict(ref, **delta))["accepted"]


def test_meter(tmp_path, monkeypatch):
    log = read("meter")
    assert 0 < log["reserved_bytes"] <= 2**31 and log["minimum"] >= 5 * 2**30
    monkeypatch.setattr(e, "WORK", tmp_path)
    monkeypatch.setattr(shutil, "disk_usage", lambda _: type("Usage", (), dict(free=5 * 2**30)))
    e.charge(2**31)
    with pytest.raises(RuntimeError, match="meter"):
        e.charge(1)
    monkeypatch.setattr(shutil, "disk_usage", lambda _: type("Usage", (), dict(free=5 * 2**30 - 1)))
    with pytest.raises(RuntimeError, match="disk"):
        e.guard()


def test_ground_only_and_repeatability(tmp_path):
    cfg = e.pipeline("ept.json", (400000, 4500000, 400002, 4500002), "target.tif")
    assert cfg[0]["type"] == "readers.ept" and cfg[1]["expression"] == "Classification == 2"
    assert cfg[-1]["resolution"] == 1 and cfg[-1]["output_type"] == "idw"
    pdal = os.getenv("PDAL") or shutil.which("pdal")
    if not pdal:
        pytest.skip("requires PDAL")
    import rasterio

    source = tmp_path / "fixture.csv"
    cfg[0] = dict(type="readers.text", filename=str(source), override_srs="EPSG:32612")

    def build(extra):
        source.write_text(
            "X,Y,Z,Classification\n400000.5,4500000.5,7,2\n400001.5,4500001.5,9,2\n" + extra
        )
        subprocess.run(
            [pdal, "pipeline", "--stdin"], input=json.dumps(cfg).encode(), cwd=tmp_path, check=True
        )
        with rasterio.open(tmp_path / "target.tif") as src:
            grid = src.read(1)
            assert grid.shape == (2, 2) and grid.min() == 7 and grid.max() == 9
            return hashlib.sha256(grid.tobytes()).hexdigest()

    assert build("") == build("400000.5,4500000.5,900,6\n") == build("")


@pytest.mark.parametrize(
    "m,tier", [(145, "discretion"), (144.999, "fail"), (149.999, "discretion"), (150, "pass")]
)
def test_unrounded(m, tier):
    v = gates.evaluate(
        dict(
            vert_above_floor_m=155,
            ski_ac_above_floor=100,
            road_m=0,
            steep_sustained=False,
            return_15_25_m=m,
            transport=True,
            models={gates.CFG["active"]: dict(days_without_refill=4)},
        )
    )
    assert v["tier"] == tier
    if tier == "discretion":
        assert v["shortfall"]["value"] == m


def test_ledger():
    d = read("layouts")
    seen = set()
    for uid, g in d["parents"].items():
        for r in g["alternatives"]:
            assert r["parent"] == uid and "tier" not in r and r["travel_km"]
            key = (uid, r["lots"], r["floor_m"])
            assert key not in seen
            seen.add(key)
            v = r["result"]
            if v["status"] == "pending":
                assert "NV-" in uid and v["reason"] and "vertical_m" not in v
            else:
                assert r["source"] == "UGRC" and v["status"] == "measured" and not v["boundary_review"]
                assert v["vertical_m"] == v["gates"]["floor"]["value"]
                assert v["return_m"] == v["gates"]["intermediate"]["value"]
                if v["assessment"] != "fail":
                    assert v["both_clear"] and all(
                        v[k]["inside"] and not v[k]["sustained_hits"] for k in ["cat", "descent"]
                    )
                    assert (v["assessment"] == "pass") == all(x["pass"] for x in v["gates"].values())
    assert len(seen) == d["before_pending"] == 318
    assert sum("NV-" in k[0] for k in seen) == d["after_pending"] == 257
    assert len(d["top"]) == 2 and all(
        v["reason"] and v["status"] == "pending" for v in d["top"].values()
    )


def test_parent_decisions_unchanged():
    baseline = {
        "FSE-28-MT-BC5A753D7453A623": ("pending_lidar", False),
        "FSE-32-MT-4143A39BE946148E": ("pending_lidar", False),
        "OBW-NV-40878908197ABB81": ("pending_lidar", False),
        "OBW-UT-320BEED9961412A3": ("pass", True),
    }
    public = e.ROOT / "docs/snowrecon_us"
    actual = {}
    for name in ("fs-edge/mt", "owner-blocks/west/ut/layouts", "lidar-id-south-nv"):
        for row in json.loads((public / (name + ".json")).read_bytes())["rows"]:
            key = row["snowrecon_id"]
            if key in baseline:
                actual[key] = row["tier"], row["passed"]
    assert actual == baseline
    assert set(json.loads((public / "lidar-ept.json").read_bytes())) == set(baseline) | {
        "NV-ELKO-7070007-7080091", "R2-NV-8090013", "OBW-OR-7806973CAEF2CAD3",
        "PNW-53053-0718201000", "FSE-289-WA-A5A35121B8C52BC3", "FSE-309-WA-180C68A6D254C193",
        "WEC-41017-1710000000103", "WEC-41017-1710000000101",
        "WEC-41017-1610000001011-1710000000101", "WEC-41017-1710000000100-1710000000101",
        "WEC-41017-1710000000101-1710000000103", "WEC-41017-1710000000101-1710000000104",
    }
