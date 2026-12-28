"""Build display-only SnowRecon terrain metrics and overlay from published plots."""
import argparse
from pathlib import Path
import json
import math

import numpy as np
from rasterio.features import rasterize, shapes
from scipy import ndimage
import shapely as sh
from shapely.geometry import shape

if __package__:
    from .snowrecon_inputs import stamped
    from . import snowrecon_dem as dem
    from .snowrecon_shard import write_terrain
else:
    from snowrecon_inputs import stamped
    import snowrecon_dem as dem
    from snowrecon_shard import write_terrain

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SUSTAINED_M = 100
WORLD = 256 * 2**dem.Z


def steep_runs(elev, steep, metres):
    """D8 steepest descent. Stop at a break, never divert to stay in band."""
    result = np.zeros_like(steep)
    y, x = np.nonzero(steep)
    if not len(y):
        return 0, result
    padded = np.pad(elev.astype(float, copy=False), 1, constant_values=np.nan)
    best = np.zeros(len(y))
    target = np.full(len(y), -1)
    step = np.zeros(len(y))
    index = np.full(padded.shape, -1, dtype=int)
    index[y+1, x+1] = np.arange(len(y))
    height = elev[y, x]
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if not (dy or dx):
                continue
            length = math.hypot(dx, dy)
            drop = (height - padded[y+1+dy, x+1+dx]) / length
            take = drop > best
            best[take] = drop[take]
            target[take] = index[y[take]+1+dy, x[take]+1+dx]
            step[take] = metres * length

    # Strict descent makes the graph acyclic. A cell qualifies if the
    # longest path through it (upstream + downstream) reaches the cutoff.
    down = np.zeros(len(y))
    up = np.zeros(len(y))
    order = np.argsort(height)
    for i in order:
        j = target[i]
        if j >= 0:
            down[i] = step[i] + down[j]
    for i in order[::-1]:
        j = target[i]
        if j >= 0:
            up[j] = max(up[j], up[i] + step[i])
    result[y, x] = up + down >= SUSTAINED_M
    return float(down.max()), result


def diagnose(elev, inside, metres, source):
    """Pixel-centre samples, horizontal run lengths and vertical relief in m."""
    gy, gx = np.gradient(elev, metres)
    angle = np.degrees(np.arctan(np.hypot(gx, gy)))
    if not inside.any() or not np.isfinite(elev[inside]).all() or not np.isfinite(angle[inside]).all():
        return None, {}
    gentle = inside & (angle >= 15) & (angle < 25)
    return_area = gentle
    middle = inside & (angle >= 25) & (angle <= 35)
    steep = inside & (angle > 35)
    run, sustained = steep_runs(elev, steep, metres)
    labels, count = ndimage.label(gentle)  # shared edges, no corner-only links
    vertical = 0
    if count:
        ids = np.arange(1, count+1)
        spans = ndimage.maximum(elev, labels, ids) - ndimage.minimum(elev, labels, ids)
        winner = spans.argmax()
        vertical = spans[winner]
        gentle = labels == ids[winner]

    def pct(mask):
        return round(100 * int(mask.sum()) / int(inside.sum()), 2)

    return dict(pct_15_25=pct(return_area),
                pct_25_35=pct(middle), pct_35p=pct(steep),
                steep_max_run_m=math.floor(run), steep_sustained=run >= SUSTAINED_M,
                return_15_25_m=round(float(vertical)),
                relief_m=round(float(np.ptp(elev[inside]))), dem=source), {
                    "steep": sustained, "return": gentle}


def segment_return(elev, inside, metres, *, local=None, dst=None, evidence=None):
    """Follow the fall line in exact 30 m chords from each in-mask grid centre.

    Choose steepest descent before testing pitch or containment. Never steer
    across a steep face to manufacture an easy grade. Sample bilinearly on
    the same grid as M0. In production test the entire chord against the
    original polygon (including holes), not just its raster endpoints.
    """
    angle = np.arange(16) * np.pi / 8
    directions = np.stack([np.sin(angle), np.cos(angle)], axis=1)
    points = np.argwhere(inside & np.isfinite(elev)).astype(float)
    start = height = elev[tuple(points.astype(int).T)]
    first = previous = None
    best = 0.
    path = points[:, None, :]
    if local is not None:
        sh.prepare(local)
    while len(points):
        ends = points[:, None, :] + directions * (30 / metres)
        samples = ndimage.map_coordinates(elev, ends.transpose(2, 0, 1), order=1,
                                           output=float, cval=np.inf)
        samples[~np.isfinite(samples)] = np.inf
        heading = samples.argmin(axis=1)
        ids = np.arange(len(points))
        bottom = samples[ids, heading]
        pitch = np.degrees(np.arctan((height - bottom) / 30))
        ok = (pitch >= 15) & (pitch <= 25)
        if previous is not None:
            # 22.5 degrees per bin. Retain forward progress relative to
            # the first chord even across a series of smaller turns.
            def turn(a):
                return np.abs((heading - a + 8) % 16 - 8)
            ok &= (turn(previous) <= 2) & (turn(first) < 4)
        keep = ids[ok]
        if not len(keep):
            break
        edge = np.stack((points[keep], ends[keep, heading[keep]]), axis=1)
        if local is not None:
            xy = (edge[:, :, ::-1] + .5) * [dst.a, dst.e] + [dst.c, dst.f]
            valid = sh.covers(local, sh.linestrings(xy))
        else:
            probes = np.linspace(*edge.transpose(1, 0, 2), math.ceil(60 / metres)+1)
            valid = ndimage.map_coordinates(inside, probes.transpose(2, 0, 1), order=0).all(axis=0)
        keep = keep[valid]
        if not len(keep):
            break
        points = ends[keep, heading[keep]]
        height, start = bottom[keep], start[keep]
        previous = heading[keep]
        first = previous if first is None else first[keep]
        drops = start - height
        if evidence is not None:
            path = np.concatenate((path[keep], points[:, None, :]), axis=1)
            if drops.max() > best:
                evidence["path"] = path[drops.argmax()]
        best = max(best, float(drops.max()))
    return best


def elevation_grid(poly, *, stitch=dem.stitch, allow_voids=False):
    """Work in global z15 pixel coordinates, retaining a gradient halo."""
    west, south, east, north = poly.bounds
    left, top = dem.tile_xy(north, west, dem.Z)
    right, bottom = dem.tile_xy(south, east, dem.Z)
    x0, y0 = math.floor(left*256)-1, math.floor(top*256)-1
    x1, y1 = math.ceil(right*256)+1, math.ceil(bottom*256)+1
    bounds = x0//256, y0//256, (x1-1)//256, (y1-1)//256
    if west < 0:
        source = "Terrarium"
        raw = stitch(lambda x, y: dem.TERRARIUM.format(z=dem.Z, x=x, y=y),
                         *bounds, dem.decode_terrarium)
    else:
        source = "DEM5A"
        raw = stitch(lambda x, y: dem.GSI.format(layer="dem5a_png", z=dem.Z, x=x, y=y),
                         *bounds, dem.decode_gsi)
    x, y = x0 % 256, y0 % 256
    elev = raw[y:y+y1-y0, x:x+x1-x0]

    def project(coords):
        lon, lat = coords.T
        return np.column_stack(((lon+180)*WORLD/360-x0,
                (1-np.arcsinh(np.tan(np.radians(lat)))/np.pi)*WORLD/2-y0))

    def inverse(coords):
        x, y = coords.T
        return np.column_stack(((x+x0)*360/WORLD-180,
                np.degrees(np.arctan(np.sinh(np.pi*(1-2*(y+y0)/WORLD))))))

    pixels = sh.transform(poly, project)
    inside = rasterize([pixels], out_shape=elev.shape).astype(bool)
    needed = ndimage.binary_dilation(inside, structure=np.ones((3, 3)))
    missing = needed & ~np.isfinite(elev)
    if west > 0 and missing.any():
        # Interpolate at pixel centres across tile seams, avoiding artificial
        # cliffs from nearest-neighbour expansion of the coarser mesh.
        a, b = (x0-2)//512, (y0-2)//512
        coarse = stitch(lambda x, y: dem.GSI.format(layer="dem_png", z=dem.Z-1, x=x, y=y),
                            a, b, (x1+1)//512, (y1+1)//512, dem.decode_gsi)
        rows, cols = np.nonzero(missing)
        elev[missing] = ndimage.map_coordinates(coarse, [
            (rows+y0)/2 - .25 - b*256, (cols+x0)/2 - .25 - a*256], order=1)
        source = "DEM5A+DEM10B" if (inside & ~missing).any() else "DEM10B"
    if not allow_voids and not np.isfinite(elev[needed]).all():
        return None
    metres = 40075016.686 * math.cos(math.radians((south+north)/2)) / WORLD
    return elev, inside, metres, source, pixels, inverse, project


def base_point(poly, centre):
    # At a boundary, ordinary rounding can move a centre outside the plot.
    # Adjacent 5-decimal grid points are still within the same z15 pixel.
    lon, lat = centre.round(5)
    if poly.contains(sh.Point(lon, lat)):
        return [float(lon), float(lat)]
    candidates = [(round(float(lon + dx*1e-5), 5), round(float(lat + dy*1e-5), 5))
                  for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
    inside = [pt for pt in candidates if poly.contains(sh.Point(pt))]
    if not inside and poly.contains(sh.Point(centre)):
        # Narrow cadastral strips can contain the exact DEM centre but no
        # nearby 5-decimal point. Preserve the measured coordinate.
        return centre.tolist()
    return list(min(inside, key=lambda pt: math.dist(pt, centre)))


def minimum(poly, samples):
    elev, inside, _, _, _, inverse, _ = samples
    heights = elev[inside]
    index = heights.argmin()
    y, x = np.unravel_index(np.flatnonzero(inside)[index], inside.shape)
    centre = inverse(np.array([[x + .5, y + .5]]))[0]
    return float(heights[index]), base_point(poly, centre)


def grid(poly, *, metrics_only=False, **grid_options):
    samples = elevation_grid(poly, **grid_options)
    if samples is None:
        return None, {}
    elev, inside, metres, source, pixels, inverse, _ = samples
    record, masks = diagnose(elev, inside, metres, source)
    if record is not None:
        height, point = minimum(poly, samples)
        record.update(base_m=round(height), top_m=round(float(elev[inside].max())),
                      base_pt=point)
    if metrics_only:
        return record, {}
    overlays = {}
    for kind, mask in masks.items():
        if not mask.any():
            continue
        parts = [shape(g) for g, _ in shapes(mask.astype('uint8'), mask=mask)]
        area = sh.union_all(sh.simplify(sh.buffer(parts, 0), 1.25))
        area = sh.intersection(area, pixels)
        geom = sh.set_precision(sh.transform(area, inverse), 1e-6)
        if not geom.is_empty:
            overlays[kind] = json.loads(sh.to_geojson(geom))
    return record, overlays


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--metrics-only", action="store_true",
                        help="Keep existing overlay shards. Run merge afterwards to publish metrics.")
    args = parser.parse_args()
    plots = json.loads((DOCS / "snowrecon_plots.geojson").read_bytes())["features"]
    metrics, features = {}, []
    for ft in plots:
        if ft["properties"]["deck"] == "resort-belt":
            continue  # Scoped diagnostics are published by snowrecon_scan.
        pid = ft["properties"]["id"]
        record, overlays = grid(sh.make_valid(shape(ft["geometry"])), metrics_only=args.metrics_only)
        metrics[pid] = record
        for kind, geometry in overlays.items():
            features.append(dict(type="Feature", properties={"id": pid, "class": kind},
                                 geometry=geometry))
        print(pid, record and record["dem"], flush=True)
    path = ROOT / "data/snowrecon_terrain.json"
    summary = stamped("data/snowrecon_terrain.json", metrics)
    if args.metrics_only:
        previous = json.loads(path.read_bytes())
        if previous["_inputs"] != summary["_inputs"]:
            raise ValueError("Outlines changed. Rebuild the overlay shards too.")
    path.write_text(json.dumps(summary, separators=(",", ":"), allow_nan=False) + "\n")
    if not args.metrics_only:
        write_terrain(DOCS, metrics, features)


if __name__ == "__main__":
    main()
