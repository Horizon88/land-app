"""Offline guards for Honshu source grouping, plot identity and parcel promotion."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest
from shapely.geometry import box, shape

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_honshu as hon
sys.path.pop(0)


def test_rank_swap_cannot_move_a_saved_note():
    sites = [{"osm_ids": [42, 51]}, {"osm_ids": [10]}]
    hon.assign_ids(sites, [])
    assert [r["id"] for r in sites] == ["HON-002", "HON-001"]
    old = [dict(snowrecon_id=r["id"], osm_ids=r["osm_ids"]) for r in sites]
    new = [{"osm_ids": [1]}, {"osm_ids": [10]}, {"osm_ids": [41, 42]}]
    hon.assign_ids(new, old)
    assert [r["id"] for r in new] == ["HON-003", "HON-001", "HON-002"]
    with pytest.raises(ValueError, match="split or merge"):
        hon.assign_ids([{"osm_ids": [10, 51]}], old)


def test_floor_precedence(tmp_path, monkeypatch):
    monkeypatch.setenv("SNOWRECON_MODEL", str(tmp_path))
    for floors, expected in [({}, 800), ({"JP": 100}, 100), ({"Japan": 200, "Honshu": 900}, 900)]:
        (tmp_path / "config.json").write_text(json.dumps({"floor_m": floors}))
        assert hon.floor() == expected


def test_transitive_cluster_and_incomplete_parcels():
    def lift(x):
        return dict(tags={"disused:aerialway": "chair_lift"},
                    geometry=[dict(lat=y, lon=x) for y in (39.8, 39.802)])
    first, other = hon.groups({3: lift(140.02), 2: lift(140.01), 1: lift(140), 4: lift(140.05)})
    assert first["osm_ids"] == [1, 2, 3] and other["osm_ids"] == [4]
    with patch.object(hon, "fude", return_value=[box(139.999, 39.799, 140.001, 39.803)]):
        g, ok, edges = hon.outline(first)
        assert not ok and not edges.is_empty and g.intersects(shape(first["footprint"]))


def test_published_geometries_and_order():
    rows = [r for r in json.loads((hon.DATA / "snowrecon_decks.json").read_bytes())["cards"]
            if r["deck"] == "honshu"]
    assert rows == sorted(rows, key=lambda r: (-r["top_m"], r["morioka_km"]))
    assert all(r["jp_base"] is not True for r in rows)
    assert any({261598040, 261598055, 967615735} <= set(r["osm_ids"]) for r in rows)
    plots = json.loads((hon.DOCS / "snowrecon_plots.geojson").read_bytes())["features"]
    by_id = {f["properties"]["id"]: shape(f["geometry"]) for f in plots}
    for r in rows:
        pid = r["snowrecon_id"]
        lifts = json.loads((hon.DOCS / f"snowrecon_lifts/{pid}.geojson").read_bytes())
        line = shape(lifts["features"][0]["geometry"])
        # An OSM resort boundary can exclude part of a retired alignment.
        assert by_id[pid].intersects(line)
        if r["t"] == "MOJ assembly":
            assert by_id[pid].buffer(.000002).covers(line)
