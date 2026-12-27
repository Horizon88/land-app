import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
import pytest
import rasterio
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_forest_dem as forest
    import snowrecon_inputs as inputs
    import snowrecon_lidar as lidar


def test_source_requirements():
    with pytest.raises(ValueError, match="licence"):
        forest.validate({})
    for datum in (None, "ellipsoidal"):
        with pytest.raises(ValueError, match="datum"):
            forest.validate(dict(licence="CC-BY", vertical_datum=datum))


def test_window_reprojection(tmp_path):
    path = tmp_path / "sample.tif"
    with rasterio.open(path, "w", driver="GTiff", height=512, width=512, count=1,
                       dtype="float32", transform=rasterio.transform.from_origin(-256, 256, 1, 1),
                       crs="EPSG:6680", nodata=-9999) as ds:
        ds.write(np.full((512, 512), 42, dtype="float32"), 1)
    entry = dict(licence="CC0", resolution_m=1, epsg=6680, vertical_datum="TP/JGD2011",
                 bytes=path.stat().st_size, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    geom = lidar.core.from_metres(sh.box(-30, -30, 30, 30), 6680)
    raw, *_ = forest.forest_surface(geom, path, entry)
    assert max(raw.shape) < 150
    grid, dst, ratio = lidar.forest_dem_grid(geom, path=path, entry=entry)
    assert ratio == 1 and dst.a == 3 and np.allclose(grid, 42)
    edge = lidar.core.from_metres(sh.box(250, 0, 270, 20), 6680)
    assert 0 < forest.forest_surface(edge, path, entry)[2] < 1
    with pytest.raises(ValueError, match="hash"):
        forest.forest_surface(geom, path, dict(entry, sha256="0"*64))


def test_medians():
    assert not forest.cross_check([])
    assert forest.cross_check([((200, 170), (203, 160))])
    for diff in [(4, 0), (0, 11), (float("nan"), 0)]:
        assert not forest.cross_check([((0, 0), diff), ((0, 0), tuple(-x for x in diff))])


def test_policy_and_evidence(tmp_path, monkeypatch):
    entry = dict(id="sample", licence="CC0", resolution_m=1, vertical_datum="TP/JGD2011", sha256="a"*64)
    report = tmp_path / "manifest.json"
    monkeypatch.setattr(forest, "MANIFEST", report)
    report.write_text(json.dumps(dict(sources=[entry], accepted=["sample"],
                                      pairs=[dict(id="sample", values=[[200, 170], [201, 169]])])))
    row = dict(terrain_basis="rinya-laser", lane="base+skithrough", return_mode="natural",
               coverage_ratio=1, relief_1a=200, base_clear=True, base_ha=4, skithru_ha=2,
               base_parcels=[{}], skithru_parcels=[{}], return_msr=lidar.summary([170]*16),
               steep_msr=lidar.summary([40]*16), cat=True, tbar=True, road_m=100,
               floor="pass", land_use="none", permit="light", manifest_id="sample", forest_sha256="a"*64)
    policy = dict(allow_skithrough=True, accept_rinya_laser=True)
    assert inputs.ready(row, policy)
    assert not inputs.ready(row, dict(allow_skithrough=True))
    assert not inputs.ready(row, dict(accept_rinya_laser=True))
    assert inputs.terrain_failure(dict(row, coverage_ratio=.99)) == "pending"
    assert inputs.terrain_failure(dict(row, forest_sha256="b"*64)) == "pending"


def test_pinned_coverage_and_registry_hold():
    audit = json.loads(forest.MANIFEST.read_text())
    assert len({(r["town"], r["base_ordinal"]) for r in audit["pending"]}) == 27
    assert not audit["accepted"] and not audit["pairs"]
    for row in audit["pending"]:
        assert row["coverage"].keys() == row["sha256"].keys() == {
            "dem1a_png", "dem5a_png", "dem5b_png", "dem5c_png"}
        assert row["coverage"]["dem5a_png"] < 1
        assert (row["coverage"]["dem1a_png"] == 1) == (row["reason"] == "empty diagnosis")
        assert (not any(row["coverage"].values())) == (row["reason"] == "absent")
        assert not row["intersections"]
    hold = audit["registry_review"]
    assert hold["base_clear"] == "unverified" and hold["handoff_lane"] == "verify-doyu"
    assert not lidar.natural_pass(hold["return_msr"])
    assert not inputs.ready(hold, dict(allow_skithrough=True, return_graded=True))
