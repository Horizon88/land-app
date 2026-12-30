import sys
from pathlib import Path
from unittest.mock import patch
import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_wy_sweep_rescreen as wy


def test_study():
    report = wy.read(wy.REPORT)
    assert wy.read(wy.SHARD)["rows"] == []
    old = wy.read(wy.OUT / "report.json")
    prior = {r["cell"]: r for r in old["cells"]}
    index = wy.read(wy.OUT / "index.json")["rows"]
    impact = wy.read(wy.DATA / "snowrecon_us_awdb_impact.json")
    changes = {
        r["cell"]: r
        for r in impact["other_r0_grids"]
        if r["deck"] == "wy-sweep"
        and r["before"]["floor_m"] is not None
        and r["after"]["floor_m"] is not None
        and r["after"]["floor_m"] < r["before"]["floor_m"]
    }
    assert tuple(r["cell"] for r in report["cells"]) == tuple(sorted(changes)) == wy.CELLS
    for r in report["cells"]:
        i = r["cell"]
        assert r["old_floor_m"] == changes[i]["before"]["floor_m"]
        assert r["new_floor_m"] == changes[i]["after"]["floor_m"]
        assert r["previously_routed"] == prior[i]["routed"] == 0
        assert r["indexed_rows"] == sum(v["zone"] == f"WY-{i}" for v in index) == 0
        assert r["crossing_status"] == "not applicable: no prior routed rows"
        assert r["mode"] == "delta"
        assert r["lower_inclusive_m"] == r["new_floor_m"] + 150
        assert r["upper_exclusive_m"] == r["old_floor_m"] + 150
        assert 0 <= r["outside_public_tribal_m2"] <= r["query_m2"] <= r["band_m2"]
        assert r["dem_sha256"] == old["dem"][r["dem_tile"]]
        assert r["dem_tile"] == ("n45w111" if i == 206 else "n45w110")
        assert r["band_pixels"] >= r["query_pixels"] > 0
        assert len(r["batch_counts"]) == len(r["batch_sha256"]) > 0
        assert max(r["batch_counts"]) <= r["records"] <= sum(r["batch_counts"])
        assert sum(r["classification"].values()) == r["band_parcels"]
        assert not r["classification"].get("private")
    assert report["passes"] == report["new_sites"] == report["routed"] == 0
    assert report["max_vertical_above_floor_m"] is None
    for path, expected in report["unchanged"].items():
        assert wy.us.file_digest(wy.ROOT / path) == expected


def test_fields():
    assert wy.FIELDS == "parcelnb"
    with pytest.raises(ValueError):
        wy.checked(dict(properties=dict(parcelnb="0" * 14, extra=0)))


def test_discretion():
    us = wy.us
    row = dict(
        drop=210,
        road_m=0,
        transport=True,
        steep_sustained=False,
        return_15_25_m=145,
        vert_above_floor_m=160,
        ski_ac_above_floor=160,
        models={us.CFG["active"]: dict(days_without_refill=5)},
    )
    assert us.evaluate(row)["tier"] == "discretion"
    assert us.evaluate(dict(row, return_15_25_m=144.9999))["tier"] == "fail"
    assert us.evaluate(dict(row, vert_above_floor_m=149))["tier"] == "fail"
    assert us.evaluate(dict(row, vert_above_floor_m=None, ski_ac_above_floor=None))["tier"] == "unverified"


def test_no_bridge():
    boxes = {str(i): sh.box(100 * i, 0, 100 * (i + 1), 100) for i in range(10)}
    assert wy.valid_group(tuple(boxes)[:5], boxes, False)
    assert not wy.valid_group(tuple(boxes)[:6], boxes, False)
    assert wy.valid_group(tuple(boxes)[:8], boxes, True)
    assert not wy.valid_group(tuple(boxes)[:9], boxes, True)
    assert not wy.valid_group(("0", "2"), boxes, True)
    assert not wy.valid_group(("0", "2"), boxes, False)
    assert (
        wy.private(
            sh.box(-110, 44, -109.99, 44.01),
            sh.STRtree([]),
            sh.STRtree([wy.swan.project(sh.box(-110, 44, -109.99, 44.01))]),
        )
        == "tribal"
    )


def test_no_network_fits(monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail("unexpected network read")

    monkeypatch.setattr(wy.sweep.requests.sessions.Session, "request", blocked)
    monkeypatch.setattr(wy.us.sl.subprocess, "check_output", blocked)
    monkeypatch.setattr(wy, "cached", lambda name, url: (_ for _ in ()).throw(FileNotFoundError(name)))
    wy.us.inventory.cache_clear()
    with pytest.raises(FileNotFoundError):
        wy.audit()


def test_growth_does_not_cross_an_excluded_lot():
    polys = {str(i): sh.box(30 * i, 0, 30 * i + 30, 30) for i in [0, 1, 3]}
    with patch.object(wy.grow.prev, "best_line", return_value=None), patch.object(
        wy.grow.prev, "crossings", return_value=[]
    ), patch.object(wy.grow.c, "geometry_window", return_value=None), patch.object(
        wy.grow.c, "geometry_mask", return_value=wy.np.ones((1, 1), bool)
    ):
        from unittest.mock import Mock

        ds = Mock()
        ds.read.return_value = wy.np.ones((1, 1))
        groups = {keys for keys, _ in wy.groups(ds, polys, None)}
        assert groups == {("0",), ("1",), ("3",), ("0", "1")}


def test_exclusions_and_privacy():
    with patch.object(sys, "path", [str(wy.ROOT / "scripts"), *sys.path]):
        from check_snowrecon_privacy import check_wy_rescreen
    check_wy_rescreen()
    report = wy.read(wy.REPORT)
    assert report["sources"]["fields"] == ["parcelnb"]
    assert report["band_parcels"] == 2
    assert report["eligible_parcels"] == 0
    fragmented, public = [v for c in report["cells"] for v in c.get("evidence", [])]
    assert fragmented["types"] == ["MultiPolygon"]
    assert public["public_overlap_m2"] > 0
    assert report["disk"]["dem_scratch_bytes"] == 0
    for key in ("free_before_bytes", "free_before_publish_bytes"):
        assert report["disk"][key] > 4 * 2**30


def test_prior_inventory_requires_replay_if_either_source_has_a_route():
    rows = wy.read(wy.OUT / "index.json")["rows"]
    with pytest.raises(ValueError, match="routed-row replay"):
        wy.prior_inventory(206, {"routed": 1}, rows)
    with pytest.raises(ValueError, match="routed-row replay"):
        wy.prior_inventory(int(rows[0]["zone"].split("-")[1]), {"routed": 0}, rows)
