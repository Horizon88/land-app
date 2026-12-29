import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_nv_sweep as nv
    from snowrecon_inputs import cached_payload
    from check_snowrecon_privacy import check_nv_sweep


def test_coverage():
    rows = nv.load("fits.json")["rows"]
    assert [(r["lat"], r["lon"]) for r in rows] == nv.GRID
    plan = nv.load("plan.json")
    assert plan["cells"] == [r["cell"] for r in rows if r["intersects"] and r["floor_m"] is not None]
    assert sum(r["inside"] and r["floor_m"] is not None for r in rows) == 16
    report = nv.load("report.json")
    assert len(report["unverified_cells"]) == 246
    assert set(map(int, report["windows"])) == set(plan["cells"])
    covered = set(plan["cells"]) - set(report["dem_gap"])
    assert {284, 299} <= covered
    assert {int(p.stem) for p in (nv.OUT / "masks").iterdir()} == covered
    for i in plan["cells"]:
        info = report["windows"][str(i)]
        if i in covered:
            nv.verify_mask(nv.OUT / "masks" / f"{i}.bin", rows[i], info)
            assert info["hits"] >= info["records"]
            assert info["records"] == info["screened"] + info["ambiguous"] + info["prior"]
            assert info["screened"] == info["public"] + info["tribal"] + info["private"]
        else:
            assert info["binding_gate"] == "dem_gap" and info["dem_source"] is None
    for k, n in report["totals"].items():
        assert n == sum(w.get(k, 0) for w in report["windows"].values())
    data = cached_payload(nv.PRODUCT)
    assert data["not_scanned"] == [] and set(data["scanned"]) == covered
    assert data["screened"] == report["screened"] == report["totals"]["screened"]
    assert data["passes"] == report["totals"]["pass"] == sum(r["passed"] for r in data["rows"])
    for r in data["rows"]:
        if r["tier"] == "discretion":
            assert not r["passed"] and all(
                g["pass"] is not None for g in r["calibration"]["gates"].values()
            )
    assert report["also_in"]["7070007"] == ["NV-ELKO-7070007-7080091"]
    assert report["peak_scratch_bytes"] < 2 * nv.GIB
    assert abs(report["control"]["low"] - 1929) <= 2 and abs(report["control"]["high"] - 2946) <= 2
    assert len(nv.existing()[1]) == 18
    check_nv_sweep(nv.OUT)


def test_request(monkeypatch, tmp_path):
    monkeypatch.setattr(nv, "WORK", tmp_path)
    monkeypatch.setattr(nv, "OUT", tmp_path)
    (tmp_path / "masks").mkdir()
    (tmp_path / "masks/1.bin").write_bytes(nv.zlib.compress(b"\x80"))
    info = dict(shape=[1, 1], affine=[1, 0, 0, 0, -1, 1])

    def query(p):
        if "returnCountOnly" in p:
            return {"count": 1}
        if "returnIdsOnly" in p:
            return {"objectIds": [1]}
        assert p["outFields"] == "APN,Acres,County,PIN"
        return {"features": []}

    monkeypatch.setattr(nv.sweep, "query", query)
    with pytest.raises(ValueError, match="1, 0"):
        nv.acquire({"cell": 1}, info)


def test_discretion_requires_every_other_gate():
    example = next(r for r in json.loads((nv.c.OUT / "index.json").read_bytes())["rows"] if r["passed"])
    row = dict(
        example["calibration"],
        road_m=example["road_m"],
        drop=example["drop"],
        steep_sustained=False,
        transport=True,
        return_15_25_m=145.0,
    )
    result = nv.us.evaluate(row)
    assert result["tier"] == "discretion"
    assert all(g["pass"] is not None for g in result["gates"].values())
    assert nv.us.evaluate(dict(row, return_15_25_m=144.99))["tier"] == "fail"
    assert nv.us.evaluate(dict(row, floor_m=None, vert_above_floor_m=None))["tier"] == "unverified"


def test_low_disk(monkeypatch, tmp_path):
    monkeypatch.setattr(nv, "WORK", tmp_path)
    with patch.object(nv.shutil, "disk_usage") as usage:
        usage.return_value.free = nv.GIB
        with pytest.raises(SystemExit):
            nv.scan(False)


def test_private_mask_border_and_floor(monkeypatch, tmp_path):
    monkeypatch.setattr(nv, "OUT", tmp_path)
    row = dict(lat=42.04, lon=-115.2, cell=364, floor_m=2304)
    extent = nv.sweep.bounds(row)
    land = nv.sh.box(extent[0], extent[1], extent[2], 42)
    grid = nv.rasterio.transform.from_bounds(*extent, 40, 32)
    z = nv.np.full((32, 40), row["floor_m"] + nv.us.CFG["minimum_vertical_m"])
    z[:, :2] -= 1
    empty = nv.sh.STRtree([])
    blocked = nv.sh.STRtree([nv.transform(nv.mt.project, land)])
    high = nv.mask(row, z, grid, land, empty, empty)
    assert high["query_cells"] == 38 * 12
    for public, tribal in ((blocked, empty), (empty, blocked)):
        info = nv.mask(row, z, grid, land, public, tribal)
        assert 0 < info["query_cells"] < high["high"]
        raw = nv.zlib.decompress((tmp_path / "masks/364.bin").read_bytes())
        bits = nv.np.unpackbits(nv.np.frombuffer(raw, dtype="uint8")).reshape(z.shape)
        assert not bits[:20].any() and not bits[:, :2].any()
        assert not bits[25, 20]


def test_missing_cache_is_not_a_failed_export(monkeypatch, tmp_path):
    rows = nv.load("fits.json")["rows"]
    monkeypatch.setattr(nv, "OUT", tmp_path)
    monkeypatch.setattr(nv, "control", lambda: {})
    monkeypatch.setattr(nv, "screen", lambda stats, cached_only: ([], {}))
    monkeypatch.setattr(nv, "stamped", lambda product, payload: payload)
    nv.publish(rows, [299], {}, 5 * nv.GIB, True)
    report = nv.load("report.json")
    assert report["not_scanned"] == [299] and report["dem_gap"] == []
    assert report["windows"]["299"]["binding_gate"] == "not_scanned"
    nv.publish(rows, [299], {}, 5 * nv.GIB, False)
    report = nv.load("report.json")
    assert report["not_scanned"] == [] and report["dem_gap"] == [299]
    assert report["windows"]["299"]["binding_gate"] == "dem_gap"
