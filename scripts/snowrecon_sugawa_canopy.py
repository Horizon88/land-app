"""Offline Sugawa advisory. Cache the two pinned objects by basename in CACHE."""

import json
import math
from pathlib import Path

import snowrecon_inputs as inputs
from snowrecon_tsukioka_canopy import classify, measure, read

OUT = "docs/snowrecon_sugawa_canopy.json"
PINS = "scripts/snowrecon_sugawa_canopy_sources.json"
CACHE = Path.home() / ".cache/snowrecon/sugawa-canopy"
SITE = "HON-SW-3946e2f5"
LOTS = ["1098-11", "1098-12"]
LINES = {"return", "cat", "descent"}


def require(ok):
    if not ok:
        raise ValueError("Invalid Sugawa canopy evidence")


def descent(z, dst, mask, safe, area):
    """Shortest strictly downhill path. Reject crossing a parcel gap even diagonally."""
    import numpy as np
    import snowrecon_tsukioka as ts

    low, high = ts.extrema(z, mask)
    graph, ids = ts.routes.grade_graph(np.where(safe, z, np.nan), 3, 35)
    edges = (graph + graph.T).tocoo()
    edges.data[z.flat[edges.row] <= z.flat[edges.col]] = 0
    edges.eliminate_zeros()
    dist, pred = ts.dijkstra(edges.tocsr(), indices=ids[high], return_predecessors=True)
    require(np.isfinite(dist[ids[low]]))
    path = [ids[low]]
    while path[-1] != ids[high]:
        path.append(pred[path[-1]])
    require(np.all(np.diff(z.flat[path[::-1]]) < 0))
    line = ts.line(np.column_stack(np.unravel_index(path[::-1], z.shape)), dst)
    require(area.covers(line))
    return line


def traces():
    import shapely as sh
    import snowrecon_honshu_belt_sweep as belt
    from snowrecon_tsukioka import verify

    s = belt.s
    belt.setup()
    pins = read("scripts/snowrecon_honshu_belt_sweep_sources.json")
    (row,) = [
        r for r in read("docs/snowrecon_honshu_belt_sweep.json")["rows"]
        if r["site"] == SITE and r["key"] == r["selected"]
    ]
    require(row["code"] == "15225")
    require(row["cat_terrain_only"]["km"] == 1.7703443712397882)
    require([p["地番"] for p in row["parcels"] if p["through"]] == LOTS)
    path = belt.P / "15225.lots"
    verify(path, pins["sources"][path.name])
    with path.open() as f:
        lots = {i: json.loads(line) for i, line in enumerate(f) if i in row["lot_indices"]}
    polygons = {}
    # The ledger groups base lots first. Indices follow extract order.
    labels = [{"所在": p["所在"], "地番": p["地番"]} for p in row["parcels"]]
    for label, wkb in lots.values():
        require(label in labels)
        polygons[label["地番"]] = sh.from_wkb(wkb)
    require(len(polygons) == 4)
    poly = sh.union_all(list(polygons.values()))
    crs = s.core.local_crs(poly)
    area = s.core.to_metres(poly, crs)
    clips = {k: s.core.to_metres(polygons[k], crs) for k in LOTS}
    for key in s.keys(poly, 17):
        tile = belt.a.existing(key)
        verify(tile, pins["tiles"][tile.name])
    source = s.mosaic(s.lidar.tile_bounds(poly, 17))
    z, dst, mask = s.lidar.resample(poly, *source[:2], 3)
    _, masks = s.g.c.terrain.diagnose(z, mask, 3, "DEM1A")
    routes = {
        k: s.core.to_metres(sh.geometry.shape(row["routes"][name]), crs)
        for k, name in (("return", "connected_return"), ("cat", "cat"))
    }
    require(abs(routes["cat"].length - 1000 * row["cat_terrain_only"]["km"]) < 1e-6)
    routes["descent"] = descent(z, dst, mask, mask & ~masks["steep"], area)
    return crs, clips, routes


def lot_sample(grid, crs, polygon):
    from rasterio.mask import mask
    from snowrecon_honshu_sweep import core

    projected = core.to_metres(polygon, grid.crs, source=crs)
    samples, _ = mask(grid, [projected], crop=True, filled=False, indexes=1)
    heights = samples.compressed()
    count = int((heights < 2).sum())
    return dict(pixels=len(heights), under_2m_pixels=count, under_2m_share=count / len(heights))


def advisory(lines, lots):
    return dict(
        id=SITE, source=read(PINS)["source"], lines=lines, lots=lots,
        method=(
            "Selected four lots. Clip the saved connected return and cat and a modelled descent "
            "to the two ski-through lots. Descent is the shortest strictly downhill DEM1A "
            "3 m eight-neighbour path from site high to low outside the sustained steep mask "
            "with edge grades at most 35 degrees. No field route is implied. "
            "Count distinct native pixels crossed for positive length. Split UTM runs at pixel "
            "boundaries. Zero lot length means no trace sample. Height percentiles p10/p25/p50/p75/p90. "
            "Whole-lot counts use pixel centres and do not affect the advisory. "
            "Lowest trace share determines class (open >=80%, gladed_possible >=40%)."
        ),
        ski_through_canopy=classify(min(m["under_2m_share"] for m in lines.values())),
    )


def build():
    import rasterio
    import shapely as sh
    from snowrecon_honshu_sweep import core
    from snowrecon_tsukioka import verify

    pins = read(PINS)
    for name, digest in pins["sha256"].items():
        verify(CACHE / Path(name).name, digest)
    crs, clips, routes = traces()
    source = pins["source"]
    dates = [source["acquisition_start"], source["acquisition_end"]]
    footprints = {}
    through = sh.union_all(list(clips.values()))
    extent = core.from_metres(through, crs)
    for f in read(CACHE / "133000321.geojson")["features"]:
        day = f["properties"]["acq_date"]
        if day in dates:
            geom = sh.from_geojson(json.dumps(f["geometry"]))
            if geom.intersects(extent):
                footprints[day] = geom
    require(sh.union_all(list(footprints.values())).covers(extent))

    def dates_for(geometry):
        geo = core.from_metres(geometry, crs)
        return sorted(day for day, f in footprints.items() if f.intersects(geo))

    lines = {}
    with rasterio.open(CACHE / "133000321.tif") as grid:
        lots = {
            k: dict(**lot_sample(grid, crs, g), imagery_dates=dates_for(g))
            for k, g in clips.items()
        }
        for key, line in routes.items():
            inside = line.intersection(through)
            metrics = measure(grid, crs, inside)
            if metrics["under_2m_share"] == 1:
                metrics["longest_under_2m_m"] = inside.length
            lines[key] = dict(
                **metrics, full_length_m=line.length, imagery_dates=dates_for(inside),
                lot_lengths_m={k: line.intersection(g).length for k, g in clips.items()},
            )
    return advisory(lines, lots)


def check(data):
    lines, lots = data["lines"], data["lots"]
    require(set(lines) == LINES and set(lots) == set(LOTS))
    require(data == advisory(lines, lots))
    start, end = (data["source"]["acquisition_" + k] for k in ("start", "end"))
    common = {"pixels", "under_2m_pixels", "under_2m_share", "imagery_dates"}
    for name, m in {**lots, **lines}.items():
        count, total = m["under_2m_pixels"], m["pixels"]
        require(type(total) is int and type(count) is int and total > 0 and 0 <= count <= total)
        require(m["under_2m_share"] == count / total)
        require(m["imagery_dates"] == ([start, end] if name == "1098-12" else [start]))
        if name in LOTS:
            require(set(m) == common)
            continue
        require(set(m) == common | {
            "length_m", "longest_under_2m_m", "height_percentiles_m", "ski_through_canopy",
            "full_length_m", "lot_lengths_m",
        })
        require(m["ski_through_canopy"] == classify(count / total))
        require(0 <= m["longest_under_2m_m"] <= m["length_m"] <= m["full_length_m"] < math.inf)
        require(m["lot_lengths_m"] == {"1098-11": 0, "1098-12": m["length_m"]})
        h = m["height_percentiles_m"]
        require(len(h) == 5 and h == sorted(h) and 0 <= min(h) <= max(h) <= 255)
    require(abs(lines["cat"]["full_length_m"] - 1770.3443712397882) < 1e-6)


if __name__ == "__main__":
    result = build()
    check(result)
    (inputs.ROOT / OUT).write_text(
        json.dumps(inputs.stamped(OUT, result), ensure_ascii=False, sort_keys=True,
                   indent=2, allow_nan=False) + "\n"
    )
