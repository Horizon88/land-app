"""Read-only replay of the route layers and the six Run 84 trials."""

import json
import re

import numpy as np
import shapely as sh
from rasterio.features import rasterize

import snowrecon_bst as bst
import snowrecon_inputs as inputs
import snowrecon_route_layers as routes
import snowrecon_tbar_decision as decision
from snowrecon_route_layers import batch, core, lidar, require


def replay_lifts():
    data = inputs.cached_payload(inputs.TBAR_DECISION)
    decision.validate(data)
    targets, pins, _ = decision.inventory()
    # Two rejected rows have no display geometry. Rebuild the base and
    # ski-through union from the original pinned MOJ lots.
    absent = {k: pins[k] for k, v in data["rows"].items() if "map" not in v}
    restored = dict(decision.restore(targets, absent))
    roads = batch.scan.road_index()
    for key, r in data["rows"].items():
        if key in restored:
            _, parts, _, g = restored[key]
            base = sh.union_all([p[0] for p in parts])
        else:
            base = g = sh.geometry.shape(r["map"]["base"])
        crs = core.local_crs(g)
        local = core.to_metres(base, crs)
        src = lidar.surface(g)
        require(src[4] == r["dem"], key + " tiles")
        grid, dst, inside = lidar.resample(g, *src[:2], 3)
        mask = inside & rasterize([local], out_shape=grid.shape, transform=dst).astype(bool)
        y, x = np.unravel_index(np.where(mask, grid, np.inf).argmin(), grid.shape)
        low = core.transformer(crs, 4326)(*(dst * (x + 0.5, y + 0.5)))
        _, road = batch.access(low, roads)
        args = local, grid, dst, crs, road
        require(bst.lift_line(*args) is None, key + " default fit")
        require(bst.lift_line(*args, diagnose=True) == r["lift"], key + " profile")
        print(key[:12], r["lift"]["reason"], "Run 84 default and diagnostic match", flush=True)


def check_files():
    files = {p.stem: p for p in routes.FOLDER.glob("*.geojson")}
    require(set(files) == set(routes.IDS), "site inventory")
    report = json.loads(routes.SUMMARY.read_bytes())
    require(report["_inputs"] == routes.stamps(), "stale route inputs")
    for path in [routes.SUMMARY, *files.values()]:
        require(not re.search("owner|所有者|氏名|登記名義|住所", path.read_text(), re.I), path.name)
    expected, layers = routes.build()
    require(routes.encode(expected) == routes.SUMMARY.read_text(), "route summary drift")
    for key, path in files.items():
        require(routes.encode(layers[key]) == path.read_text(), key + " feature drift")
        for f in layers[key]["features"]:
            require(sh.geometry.shape(f["geometry"]).is_valid, key + " invalid geometry")
        for name in ("natural", "graded"):
            run = best = 0
            for f in layers[key]["features"]:
                p = f["properties"]
                if p.get("route") != name:
                    continue
                require(
                    0 < p["length"] <= 10 and routes.pitch_class(p["degrees"]) == p["band"],
                    key + " pitch",
                )
                run = run + p["drop"] if p["band"] == 2 else 0
                best = max(best, run)
            require(
                abs(best - report["sites"][key]["routes"][name]["longest"]) < 0.02, key + " segment span"
            )
    print("Five route layers match DEM, tracks, MOJ clearance, lift profiles and privacy checks.")


if __name__ == "__main__":
    check_files()
    replay_lifts()
