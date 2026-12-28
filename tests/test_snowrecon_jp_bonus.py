"""Run 5 Backup A. Exercise terrain routing without fetching a tile."""

from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
import pytest

from scripts.check_snowrecon_privacy import check_routes
from scripts.snowrecon_shard import read_routes

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    from snowrecon_routes import measure


def screen(grid, limit=25):
    return measure(
        np.array(grid, dtype=float),
        (0, 0),
        (0, len(grid[0]) - 1),
        10,
        limit,
        lambda y, x: [int(x), int(y)],
    )


def test_vehicle_limits_and_return_distance():
    ramp = [[0, 3, 6]]
    cat = screen(ramp)
    assert cat["cat_route_km"] == 0.02
    assert cat["max_grade"] == 16.7
    assert cat["round_trip_m_per_km"] == 150
    assert screen(ramp, 15) == {"feasible": False}


def test_ridge_detour_and_missing_data():
    assert screen([[0, 10, 0]]) == {"feasible": False}
    assert screen([[0, np.nan, 0]]) is None
    path = screen([[0, 10, 0], [0, 0, 0]], 15)
    assert path["path"] == [[0, 0], [1, 1], [2, 0]]
    assert path["tracked_route_km"] == 0.028
    assert screen([[4]])["round_trip_m_per_km"] is None


def test_route_privacy():
    row = {"cat": screen([[0, 1]]), "tracked": None,
           "road": dict(point=[141, 43], distance_m=0, basis="context", road_class="primary")}
    check_routes({"RN-01": row}, ["RN-01"])
    row["cat"]["extra"] = "unexpected"
    with pytest.raises(ValueError):
        check_routes({"RN-01": row}, ["RN-01"])


def test_published_routes_match_outlines():
    import json
    from shapely.geometry import Point, shape

    docs = Path(__file__).resolve().parents[1] / "docs"
    plots = json.loads((docs / "snowrecon_plots.geojson").read_bytes())["features"]
    routes = read_routes(docs)
    # RB paths use the scoped belt shard, outside the legacy route summary.
    belt = json.loads((docs.parent / "data/snowrecon_resort_belt.json").read_bytes())
    for pid, row in belt["plots"].items():
        if row["marker"]:
            continue
        overlay = json.loads((docs / f"snowrecon_belt/{pid}.json").read_bytes())
        routes[pid] = dict(row["routes"], road=row["road"])
        for kind, path in overlay["paths"].items():
            routes[pid][kind]["path"] = path
    batch = json.loads((docs.parent / "data/snowrecon_batch.json").read_bytes())
    for pid, row in batch["plots"].items():
        overlay = json.loads((docs / f"snowrecon_batch/{pid}.json").read_bytes())
        routes[pid] = row["routes"]
        for kind, path in overlay["paths"].items():
            routes[pid][kind]["path"] = path
    check_routes(routes, [f["properties"]["id"] for f in plots])
    for feature in plots:
        row = routes[feature["properties"]["id"]]
        if not row:
            continue
        lot = shape(feature["geometry"]).buffer(0.000001)
        for vehicle in (row["cat"], row["tracked"]):
            if vehicle and vehicle["feasible"]:
                assert lot.covers(Point(vehicle["path"][-1]))
        if row["tracked"] and row["tracked"]["feasible"]:
            assert row["cat"]["feasible"]
            assert row["cat"]["cat_route_km"] <= row["tracked"]["tracked_route_km"]
