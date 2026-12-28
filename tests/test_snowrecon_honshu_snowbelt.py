from collections import Counter
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_honshu_snowbelt as belt


def test_buffer_and_positive_farm_overlap():
    forest = sh.STRtree([sh.box(-1, 0, 0, 1)])
    lots = np.array([sh.box(x, 0, x + 1, 1) for x in (-0.1, 0, 30, 30.01)])
    assert belt.has_overlap(forest, lots, 30).tolist() == [True, True, True, False]
    assert belt.has_overlap(forest, lots).tolist() == [True, False, False, False]


def test_separate_lanes_and_connectors():
    pool = []
    for i in range(9):
        x = 138 + i * 0.001
        g = sh.box(x, 37, 138 + (i + 1) * 0.001, 37.001)
        pool.append([{}, g.wkb_hex, i == 0, 9900])
    groups = belt.grow(pool, [])
    assert max(map(len, groups)) == 6
    assert all(not pool[g[0]][2] for g in groups)
    assert len([g for g in groups if 0 in g]) == 1
    assert sum(1 in g for g in groups) == 2
    assert belt.grow(pool[:1], []) == []
    assert belt.grow(pool[1:3], []) == []
    # An abandoned way's buffer also starts sub-2ha groups.
    window = {"geometry": sh.geometry.mapping(sh.from_wkb(pool[1][1]))}
    assert belt.grow(pool[1:3], [window]) == [[0, 1]]


def test_residuals_and_stations():
    data = belt.read(belt.OUT)["calibration"]
    assert belt.residuals([{"residual_cm": n} for n in [None, -9, 0, 4, 10]]) == dict(
        n=4, median_cm=2, mad_cm=5
    )
    assert data["stats"] == belt.residuals(data["stations"])
    assert data["stats"]["n"] >= 20
    assert data["fit"]["n_major"] == sum(m["base_mesh_cm"] is not None for m in data["majors"])
    for pref in belt.PREFS[1:]:
        assert data["by_pref"][pref] == belt.residuals([s for s in data["stations"] if s["pref"] == pref])
    for station in data["stations"]:
        if station["mesh_cm"] is not None:
            assert station["residual_cm"] == station["annual_cm"] - station["mesh_cm"]


def test_backup_origins():
    offsets = []

    def resample(g, raw, src, step, offset):
        assert step == 5
        offsets.append(offset)
        return None, None, None

    with patch.object(belt.lidar, "resample", resample), patch.object(
        belt.lidar, "diagnose", return_value=({"steep_max_run_m": 99}, 150)
    ):
        assert belt.robust(None, (None, None), 5)["passed"]
    assert len(set(offsets)) == 16


def test_moj_mismatch_excludes_town(tmp_path, monkeypatch):
    monkeypatch.setattr(belt, "CACHE", tmp_path)
    monkeypatch.setattr(belt, "SOURCES", tmp_path / "pins")
    name = "15225-1106-2026.zip"
    path = tmp_path / name
    path.write_bytes(b"test")
    belt.save(belt.SOURCES, {name: {"sha256": belt.digest(path)}})
    assert "15225" not in belt.validate_sources()
    path.write_bytes(b"changed")
    assert "15225" in belt.validate_sources()
    path.unlink()
    assert "15225" in belt.validate_sources()


def test_published_rows_and_privacy():
    data = belt.batch.inputs.cached_payload(str(belt.OUT))
    belt.check(data)
    assert set(data["towns"]) == set(belt.CODES)
    assert len(data["towns"]) == 28
    assert data["discretion_margin_m"] == 5
    assert data["discretion_cards"] == []
    counts = Counter(r["code"] for r in data["rows"])
    for code, t in data["towns"].items():
        assert t["lots"] >= t["p1_lots"] >= t["seeds"] == counts[code]
        assert t["terrain_passes"] == sum(
            t["first_stops"].get(k, 0) for k in ("pending", "provisional", "registry")
        )
    assert data["dem1a_gaps"] == sum(r["coverage1"] < 1 for r in data["rows"])
    assert (data["primary"] == "DEM5A") == (data["dem1a_gaps"] > 0.4 * len(data["rows"]))
    for row in data["rows"]:
        assert row["base_status"] == "P1 (pending acceptance)"
        assert set(row["gates"]) == {f"G{i}" for i in range(9)}
        assert row["provisional_dem"] == (row["dem"] != "DEM1A")
        assert row["lane"] == ("base+ski-through" if any(p["through"] for p in row["parcels"]) else "strict")
        assert all(
            row[k] in (None, "pass", "fail", "marginal")
            for k in (
                "snow_g02_12_v1",
                "snow_g02_12_v2",
                "snow_g02_22_v1",
                "snow_g02_22_v2",
                "snow_regional_g02_22",
            )
        )
        if row["p1_candidate"]:
            assert row["robustness"]["passed"] and row["dem"] == "DEM1A"
        assert belt.union(row["parcels"]).geom_type == "Polygon"
    data["rows"][0]["parcels"][0]["owner"] = None
    with pytest.raises(ValueError, match="unexpected snowbelt field"):
        belt.check(data)


@pytest.mark.parametrize(
    "through,backup,stop", [(False, False, "pending"), (False, True, "provisional"), (True, False, "registry")]
)
def test_terrain_pass_never_releases_title(monkeypatch, through, backup, stop):
    # Exercise branches absent in the published negative scan, without adding a fictitious parcel.
    row = next(
        r for r in belt.read(belt.OUT)["rows"] if r["lane"] == ("base+ski-through" if through else "strict")
    )
    lots = row["parcels"]
    base = belt.union([p for p in lots if not p["through"]])
    monkeypatch.setattr(belt, "surface", lambda g, z: (None, None, 1))
    monkeypatch.setattr(
        belt.lidar,
        "resample",
        lambda *args: (np.array([[0.0, 50.0], [100.0, 150.0]]), 1, np.ones((2, 2), bool)),
    )
    monkeypatch.setattr(
        belt.terrain,
        "diagnose",
        lambda *args: (
            dict(relief_m=150, steep_sustained=False, steep_max_run_m=99, return_15_25_m=150),
            {"return": np.ones((2, 2), bool)},
        ),
    )
    monkeypatch.setattr(belt.core, "from_metres", lambda *args: base.representative_point())
    monkeypatch.setattr(belt, "road_index", lambda code: None)
    monkeypatch.setattr(belt.batch, "access", lambda *args: (1000, True))
    monkeypatch.setattr(belt, "robust", lambda *args: dict(passed=True))
    result = belt.measure(row["code"], lots, "notice", 1, backup)
    assert result["first_stop"] == stop
    assert result["p1_candidate"] == (stop == "pending")
    assert result["registry"] == {"status": "hold"}
    assert len(belt.packet([result]).splitlines()) == (1 + len(lots) if through else 1)


@pytest.mark.parametrize("reason", ["relief", "return"])
@pytest.mark.parametrize(
    "value,gap", [(144, None), (144.999, None), (145, "5"), (149, "1"), (149.875, "0.125"), (150, None)]
)
def test_exact_discretion_boundary(reason, value, gap):
    gate, field = belt.VERTICAL_GATES[reason]
    gates = {f"G{i}": True for i in range(9)}
    gates[gate] = value >= 150
    row = dict(
        first_stop=reason,
        gates=gates,
        relief_m=150,
        return_m=150,
        key="test",
        dem="DEM1A",
        lane="strict",
        provisional_dem=False,
        robustness={"passed": True, "median_m": 150, "p25_m": 135, "max_steep_m": 99},
        snow_v2="pass",
    )
    row[field] = value
    cards = belt.discretion_cards([row])
    if gap is None:
        assert not cards
        return
    (card,) = cards
    assert card["tier"] == "discretion" and card["shortfall_m"] == gap
    assert card["caption"] == f"{reason} {value} m - {gap} m under 150 m, included by discretion"
    assert row["gates"][gate] is False
    for other in set(gates) - {gate}:
        assert not belt.discretion_cards([dict(row, gates={**gates, other: False})])
    for change in (
        dict(snow_v2=None),
        dict(snow_v2="marginal"),
        dict(robustness=None),
        dict(robustness={"passed": False}),
        dict(robustness=dict(row["robustness"], median_m=144.999)),
        dict(robustness=dict(row["robustness"], p25_m=129.999)),
        dict(robustness=dict(row["robustness"], max_steep_m=100)),
        dict(provisional_dem=True),
        dict(lane="base+ski-through"),
    ):
        assert not belt.discretion_cards([dict(row, **change)])


def test_measure_147_return_to_discretion_card(monkeypatch):
    row = next(r for r in belt.read(belt.OUT)["rows"] if r["lane"] == "strict")
    lots = row["parcels"]
    point = belt.union(lots).representative_point()
    monkeypatch.setattr(belt, "surface", lambda *args: (None, None, 1))
    grid = np.array([[0.0, 50.0], [147.0, 160.0]])
    monkeypatch.setattr(belt.lidar, "resample", lambda *args: (grid, 1, np.ones_like(grid, bool)))
    monkeypatch.setattr(
        belt.terrain,
        "diagnose",
        lambda *args: (dict(steep_sustained=False, steep_max_run_m=99), {"return": grid <= 147}),
    )
    monkeypatch.setattr(belt.core, "from_metres", lambda *args: point)
    monkeypatch.setattr(belt, "road_index", lambda code: None)
    monkeypatch.setattr(belt.batch, "access", lambda *args: (200, True))
    monkeypatch.setattr(
        belt.lidar,
        "msr",
        lambda *args, **kwargs: dict(
            return_msr={"estimates": [130] * 5 + [147] * 11}, steep_msr={"estimates": [99] * 16}
        ),
    )
    result = belt.measure(row["code"], lots, "notice", 1, False)
    monkeypatch.setattr(belt, "depth_table", lambda cells, edition: dict.fromkeys(cells, 300))
    belt.snow([result], belt.read(belt.OUT)["calibration"])
    assert result["first_stop"] == "return" and not result["robustness"]["passed"]
    assert not result["gates"]["G6"] and not result["p1_candidate"]
    (card,) = belt.discretion_cards([result])
    assert card["tier"] == "discretion"
    assert card["measured_m"] == card["median_m"] == 147
    assert card["p25_m"] == 130 and card["shortfall_m"] == "3.0"


def test_rebuild_forest_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(belt, "CACHE", tmp_path)
    parts = [sh.box(138, 37, 138.1, 37.1), sh.box(138.2, 37, 138.3, 37.1)]
    monkeypatch.setattr(belt, "shape_files", lambda pref, layer: iter(parts))
    belt.slice_layers("15")
    assert all(len(tree.geometries) == 2 for tree in belt.forest("15").values())
    belt.forest.cache_clear()
