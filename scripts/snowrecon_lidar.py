"""Native GSI DEM1A coverage and relief, metric grids for terrain and tracks."""
import hashlib
import math
import os
from pathlib import Path
from urllib.error import HTTPError

import numpy as np
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.warp import reproject, Resampling
import shapely as sh

import snowrecon_core as core
from snowrecon_inputs import BST_LANES, natural_pass, RETURN_MIN, RETURN_P25_MIN, STEEP_LIMIT
import snowrecon_dem as dem
import snowrecon_terrain as terrain


def load(x, y, z, layer="dem1a_png"):
    # The shared loader reads the offline cache but does not populate it.
    folder = os.environ.get("SNOWRECON_DEM_CACHE")
    path = Path(folder) / f"{layer}-{z}-{x}-{y}.png" if folder else None
    url = dem.GSI.format(layer=layer, z=z, x=x, y=y)
    tile = core.dem_tile(x, y, z, layer=layer)
    if tile is None:
        if path and path.exists() and not path.stat().st_size:
            return None
        try:
            dem.fetch(url)
        except HTTPError as exc:
            if exc.code != 404:
                raise
        else:
            raise ValueError(f"unreadable {layer} tile {x}/{y}")
    if path and not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(dem.raw_tile(url) if tile is not None else b"")
    return tile


def tile_bounds(g, z):
    # Include the gradient halo in both prefetch and verification.
    west, south, east, north = g.buffer(.0004).bounds
    left, top = map(int, core.tile_xy(north, west, z))
    right, bottom = map(int, core.tile_xy(south, east, z))
    return left, top, right, bottom


def prefetch(g):
    """Warm the shared tile cache before serial surface assembly."""
    from concurrent.futures import ThreadPoolExecutor
    left, top, right, bottom = tile_bounds(g, 17)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda xy: load(*xy, 17) is not None,
                      ((x, y) for y in range(top, bottom+1) for x in range(left, right+1))))


def surface(g, layer="dem1a_png", *, masks=False, tile_keys=None):
    z = 17 if layer == "dem1a_png" else 15
    left, top, right, bottom = tile_bounds(g, z)
    raw = np.full(((bottom-top+1)*256, (right-left+1)*256), np.nan)
    digest = hashlib.sha256()
    inside = np.zeros(raw.shape, bool) if masks else None
    total = count = 0
    low, high = np.inf, -np.inf
    offset = (np.arange(256) + .5) / 256
    sh.prepare(g)
    for y in range(top, bottom+1):
        for x in range(left, right+1):
            if tile_keys is not None and (x, y) not in tile_keys:
                continue
            tile = load(x, y, z) if z == 17 else load(x, y, z, layer)
            digest.update(f"{z}/{x}/{y}:".encode())
            digest.update(b"404" if tile is None else tile.astype("<f8", copy=False).tobytes())
            lon = (x + offset) * 360 / 2**z - 180
            lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * (y + offset) / 2**z))))
            mask = sh.contains_xy(g, lon[None, :], lat[:, None])
            total += int(mask.sum())
            if masks:
                i, j = (y-top)*256, (x-left)*256
                inside[i:i+256, j:j+256] = mask
            if tile is not None:
                values = tile[mask & np.isfinite(tile)]
                if values.size:
                    count += values.size
                    low, high = min(low, values.min()), max(high, values.max())
                i, j = (y-top)*256, (x-left)*256
                raw[i:i+256, j:j+256] = tile
    size = 2 * math.pi * 6378137
    pixel = size / 2**(z+8)
    src = from_origin(size*(left/2**z-.5), size*(.5-top/2**z), pixel, pixel)
    relief = round(float(high-low), 2) if count else None
    result = raw, src, count / total if total else 0, relief, digest.hexdigest()
    return (*result, inside, inside & ~np.isfinite(raw)) if masks else result


def resample(g, raw, src, step, origin_offset=(0, 0), *, src_crs=3857):
    crs = core.local_crs(g)
    local = core.to_metres(g, crs)
    w, s, e, n = local.bounds
    x, y = math.floor(w/step)-1, math.ceil(n/step)+1
    dx, dy = origin_offset
    dst = from_origin((x-dx)*step, (y+dy)*step, step, step)
    grid = np.full((y-math.floor(s/step)+1+math.ceil(dy), math.ceil(e/step)-x+1+math.ceil(dx)), np.nan)
    reproject(raw, grid, src_transform=src, src_crs=src_crs, dst_transform=dst, dst_crs=crs,
              src_nodata=np.nan, dst_nodata=np.nan, resampling=Resampling.average)
    inside = rasterize([local], out_shape=grid.shape, transform=dst).astype(bool)
    return grid, dst, inside


def dem1a_grid(geom, res_m=3, origin_offset=(0, 0)):
    raw, src, ratio, _, _ = surface(geom)
    grid, transform, _ = resample(geom, raw, src, res_m, origin_offset)
    return grid, transform, ratio


def forest_dem_grid(geom, res_m=3, origin_offset=(0, 0), *, path, entry):
    from snowrecon_forest_dem import forest_surface
    raw, src, ratio, _, _ = forest_surface(geom, path, entry)
    grid, transform, _ = resample(geom, raw, src, res_m, origin_offset, src_crs=entry["epsg"])
    return grid, transform, ratio


def diagnose(grid, inside, step, *, evidence=None):
    metrics, masks = terrain.diagnose(grid, inside, step, "DEM1A")
    if not metrics:
        return None, None
    if evidence is not None:
        evidence["return_mask"] = masks["return"]
    heights = grid[masks["return"]]
    return metrics, float(np.ptp(heights)) if heights.size else 0.0


# Require a typical 150 m descent and a lower quartile within 10% of it.
# The 30 m IQR describes sensitivity only. Steepness keeps the 100 m limit.
STABLE_IQR = 30
OFFSETS = ((0, 0), (.5, 0), (0, .5), (.5, .5))


def summary(values):
    lo, median, hi = map(float, np.percentile(values, [25, 50, 75]))
    return dict(median=median, p25=lo, p75=hi, min=min(values), max=max(values),
                stable=hi-lo <= STABLE_IQR, estimates=values)


def msr(geom, resolutions=(2, 3, 4, 5), origins=4, *, source=None, evidence=None, src_crs=None, metric="pixel"):
    if metric not in ("pixel", "segment30"):
        raise ValueError(metric)
    if metric == "segment30":
        local = core.to_metres(geom, core.local_crs(geom))
    source = surface(geom) if source is None else source
    if source[2] != 1:
        return None
    spans, runs = [], []
    for step in resolutions:
        for offset in OFFSETS[:origins]:
            grid, dst, inside = resample(geom, *source[:2], step, offset, **({"src_crs": src_crs} if src_crs else {}))
            original = step == 3 and offset == (0, 0)
            metrics, span = diagnose(grid, inside, step, evidence=evidence if original else None)
            if not metrics:
                return None
            if metric == "segment30":
                span = terrain.segment_return(grid, inside, step, local=local, dst=dst,
                                              evidence=evidence if original else None)
            spans.append(span)
            runs.append(metrics["steep_max_run_m"])
            if original and evidence is not None:
                evidence.update(grid=grid, dst=dst, inside=inside, metrics=metrics,
                                return_single_3m=span)
    return dict(return_msr=summary(spans), steep_msr=summary(runs))


def graded_multi(geom, graded=None, *, source=None, graded_within=None, evidence=None):
    if graded is None:
        from snowrecon_batch import graded_return as graded
    source = surface(geom) if source is None else source
    result = dict(graded_3m=None, graded_5m=None, graded_1a=None)
    if source[2] != 1:
        return result
    domain = geom if graded_within is None else graded_within
    if graded_within is not None and not geom.covers(domain):
        raise ValueError("grading outside assembly")
    crs = core.local_crs(geom)
    for step in (3, 5):
        grid, dst, mask = resample(geom, *source[:2], step)
        if graded_within is not None:
            local = core.to_metres(domain, crs)
            mask &= rasterize([local], out_shape=grid.shape, transform=dst).astype(bool)
            if evidence is not None and step == 3:
                evidence["grade_mask"] = mask
        if not mask.any() or np.ptp(grid[mask]) < RETURN_MIN:
            continue

        def inverse(coords):
            return np.column_stack(core.transformer(crs, 4326)(*(dst * tuple(coords.T))))

        track = graded(domain, samples=(grid, mask, step, "DEM1A", None, inverse))
        result[f"graded_{step}m"] = track.get("return_graded_m")
        if evidence is not None and step == 3:
            evidence.update(track)
        elif evidence is not None and track.get("return_track"):
            evidence["graded_5m_track"] = track["return_track"]
    if (result["graded_3m"] is not None and result["graded_5m"] is not None):
        result["graded_1a"] = min(result["graded_3m"], result["graded_5m"])
    return result


def verify(geom, *, graded=None, graded_within=None, evidence=None, source=None):
    source = surface(geom) if source is None else source
    _, _, ratio, relief, digest = source
    result = dict(coverage_ratio=ratio, terrain_basis="dem5a (no lidar)", dem1a_sha256=digest,
                  relief_1a=relief, return_1a=None, steep_1a=None, sustained_1a=None, graded_1a=None,
                  return_single_3m=None, return_msr=None, steep_msr=None, graded_3m=None, graded_5m=None)
    info = {} if evidence is None else evidence
    stats = msr(geom, source=source, evidence=info)
    if not stats:
        return result
    single = info["return_single_3m"]
    result.update(stats, terrain_basis="dem1a", return_1a=single, return_single_3m=single,
                  steep_1a=info["metrics"]["steep_max_run_m"],
                  sustained_1a=stats["steep_msr"]["median"] >= STEEP_LIMIT)
    if graded:
        # A natural BST keeps its original overlay and needs no graded construction.
        track_info = info if not natural_pass(stats["return_msr"]) else {}
        result.update(graded_multi(geom, graded, source=source, graded_within=graded_within,
                                   evidence=track_info))
        if graded_within is not None:
            info["grade_mask"] = track_info["grade_mask"]
    return result


def lidar_grids(g):
    """Retain the earlier 5/10 m cross-checks and native tie bounds."""
    raw, src, *_ = surface(g)
    results = []
    for step in (5, 10):
        grid, _, inside = resample(g, raw, src, step)
        # Missing pixels outside the outline matter only where needed for
        # the gradient. Keep partial-grid diagnostics separate from coverage.
        gy, gx = np.gradient(grid, step)
        valid = inside & np.isfinite(grid) & np.isfinite(gx) & np.isfinite(gy)
        metrics, span = diagnose(grid, valid, step)
        results.append(dict(step_m=step, cells=int(inside.sum()), valid=int(valid.sum()), covered=int((inside & np.isfinite(grid)).sum()),
                            return_m=span or 0.0,
                            steep_m=metrics["steep_max_run_m"] if metrics else None))

    def sample(lonlat):
        mx, my = core.transformer(4326, 3857)(*lonlat.T)
        col, row = (~src) * (mx, my)
        # DEM5A centres fall at four-way native pixel ties. Bound every
        # possible nearest sample, including rounding on either axis.
        i, j = np.rint(row).astype(int), np.rint(col).astype(int)
        corners = np.stack([raw[i + dy, j + dx] for dy in (-1, 0) for dx in (-1, 0)])
        return corners.mean(axis=0), corners.min(axis=0), corners.max(axis=0)

    return results, sample


# Limit inference to the last 1% and cap any contiguous hole at 0.25 ha.
MIN_COVERAGE = .99
MAX_VOID_M2 = 2500
# Keep a vertical safety margin even when the coarse DEM agrees exactly.
MIN_DELTA_M = 5


def void_patches(gaps, inside, pixel_area):
    from scipy import ndimage
    # Corner neighbours count together for the size cap and edge contact.
    kernel = np.ones((3, 3), bool)
    labels, count = ndimage.label(gaps, kernel)
    sizes = np.bincount(labels.ravel())
    edge = set(labels[gaps & ~ndimage.binary_erosion(inside, kernel)])
    return labels, [dict(area_m2=math.ceil(sizes[i]*pixel_area*100)/100,
                         edge=i in edge, touches=[]) for i in range(1, count+1)]


def gap_eligible(ratio, patches):
    return MIN_COVERAGE <= ratio < 1 and bool(patches) and all(
        0 < p["area_m2"] <= MAX_VOID_M2 and not p["touches"] for p in patches)


def gap_verdict(low_failures, high_failures):
    if low_failures and high_failures:
        return "near-miss"
    return "bounded uncertain" if low_failures or high_failures else "bounded pass"


def bounded_surfaces(raw, labels, patches, coarse, *, forest=None):
    """Vectors are in native gap order. Forest requires prevalidated paired evidence."""
    from scipy import ndimage
    gaps = labels > 0
    ids = labels[gaps]
    if forest is None:
        nearest = ndimage.distance_transform_edt(~np.isfinite(raw), return_distances=False,
                                                 return_indices=True)
        fill = raw[tuple(nearest[:, gaps])]
        errors = abs(fill - coarse)
    else:
        fill, calibration = forest
        errors = np.full(fill.shape, calibration + 2.)
    if not np.isfinite(fill).all() or not np.isfinite(errors).all():
        raise ValueError("missing gap reference")
    delta = np.full(len(patches)+1, float(MIN_DELTA_M))
    np.maximum.at(delta, ids, errors)
    for p, d in zip(patches, delta[1:]):
        p["delta_m"] = math.ceil(d*100)/100
    low, high = raw.copy(), raw.copy()
    bound = np.ceil(delta[ids]*100)/100
    low[gaps], high[gaps] = fill-bound, fill+bound
    return low, high


def gap_samples(geom, gaps, layer, zoom):
    """Sample the parent GSI pixel containing each missing native centre."""
    a, b, *_ = tile_bounds(geom, 17)
    i, j = np.nonzero(gaps)
    x, y = (a*256+j) >> (17-zoom), (b*256+i) >> (17-zoom)
    result = np.full(len(i), np.nan)
    for tx, ty in sorted(set(zip(x//256, y//256))):
        tile = load(int(tx), int(ty), zoom, layer)
        if tile is not None:
            select = (x//256 == tx) & (y//256 == ty)
            result[select] = tile[y[select]%256, x[select]%256]
    return result


def forest_reference(geom, src, missing):
    """Use a pinned, datum-checked raster only after paired calibration and opt-in."""
    import json
    import snowrecon_forest_dem as forestry
    folder = os.environ.get("SNOWRECON_FOREST_CACHE")
    policy = Path(__file__).with_name("snowrecon_policy.json")
    if not folder or json.loads(policy.read_bytes()).get("accept_rinya_laser") is not True:
        return None
    manifest = json.loads(forestry.MANIFEST.read_bytes())
    for entry in manifest["sources"]:
        proof = dict(lane="base+skithrough", return_mode="natural", manifest_id=entry["id"],
                     forest_sha256=entry["sha256"])
        if not forestry.trusted(proof):
            continue
        error = entry["calibration_error_m"]
        if not math.isfinite(error) or error < 0:
            raise ValueError("invalid Forestry calibration")
        path = Path(folder) / (entry["sha256"] + ".tif")
        raw, transform, *_ = forestry.forest_surface(geom, path, entry)
        i, j = np.nonzero(missing)
        xy = core.transformer(3857, entry["epsg"])(*(src * (j+.5, i+.5)))
        x, y = (~transform) * xy
        col, row = np.floor(x).astype(int), np.floor(y).astype(int)
        if ((col >= 0) & (row >= 0) & (col < raw.shape[1]) & (row < raw.shape[0])).all():
            values = raw[row, col]
            if np.isfinite(values).all():
                return values, error, entry["sha256"]
    return None


def verify_bounded(geom, base, town, roads, *, source=None, evidence=None, region=None):
    """Keep actual coverage separate from the two complete diagnostic surfaces."""
    from rasterio.features import shapes
    from scipy import ndimage
    import snowrecon_batch as batch
    import snowrecon_bst as bst

    raw, src, ratio, _, digest, inside, gaps = surface(geom, masks=True) if source is None else source
    crs = core.local_crs(geom)
    local = core.to_metres(base, crs)
    # Measure native cell footprints in the same UTM zone as the assembly.
    labels, patches = void_patches(gaps, inside, 1)
    pieces = [[] for p in patches]
    for polygon, label in shapes(labels, mask=gaps, transform=src):
        pieces[int(label)-1].append(sh.geometry.shape(polygon))
    outlines = [sh.union_all(parts) for parts in pieces]
    for p, outline in zip(patches, outlines):
        p["area_m2"] = math.ceil(core.to_metres(outline, crs, 3857).area*100)/100
    if evidence is not None:
        evidence["outlines"] = [core.from_metres(g, 3857) for g in outlines]
    mask_sha = hashlib.sha256(str((raw.shape, tuple(src))).encode() + np.packbits(gaps).tobytes())
    report = dict(coverage_ratio=ratio, dem1a_sha256=digest, mask_sha256=mask_sha.hexdigest(),
                  gap_pixels=int(gaps.sum()), gap_m2=round(sum(p["area_m2"] for p in patches), 2),
                  patches=patches, eligible=False, verdict="ineligible")
    fallback = gap_samples(geom, gaps, "dem1a_png", 16)
    report["z16_finite"] = int(np.isfinite(fallback).sum())
    if not gap_eligible(ratio, patches):
        return report
    # Gradients need neighbouring cells outside the assembly. Bracket that
    # collar separately, never counting it as in-lot coverage or relief.
    halo = ndimage.maximum_filter(inside, size=33) & ~inside & ~np.isfinite(raw)
    all_missing = gaps | halo
    bounds = patches.copy()
    if halo.any():
        labels[halo] = len(patches)+1
        bounds.append({})
    coarse = gap_samples(geom, all_missing, "dem_png", 14)
    report["reference_sha256"] = hashlib.sha256(coarse.astype("<f8").tobytes()).hexdigest()
    forest = forest_reference(geom, src, all_missing)
    if forest:
        report["forest_sha256"] = forest[2]
    low, high = bounded_surfaces(raw, labels, bounds, coarse, forest=forest[:2] if forest else None)
    if halo.any():
        report["halo_delta_m"] = bounds[-1]["delta_m"]
    i, j = np.nonzero(all_missing)
    xy = src * (j+.5, i+.5)
    base_mask = rasterize([core.to_metres(base, 3857)], out_shape=raw.shape, transform=src).astype(bool)
    base_mask &= inside

    def check(side, grid):
        info = {}
        relief = float(np.ptp(grid[inside]))
        metrics = verify(geom, graded=batch.graded_return, graded_within=base, evidence=info,
                         source=(grid, src, 1, relief, digest))
        band = np.percentile(grid[base_mask], 10)
        for label in np.unique(labels[base_mask & gaps & (grid <= band)]):
            patches[label-1]["touches"].append(side + "/base")
        if not metrics["return_msr"]:
            return dict(relief_m=relief, failures=["no diagnosis"])
        arr, dst, mask, lot = (info[k] for k in ("grid", "dst", "grade_mask", "inside"))

        def point(index):
            y, x = np.unravel_index(index, arr.shape)
            return list(core.transformer(crs, 4326)(*(dst * (x+.5, y+.5))))

        bottom = point(np.where(mask, arr, np.inf).argmin())
        top = point(np.where(lot, arr, -np.inf).argmax())
        distance, road = batch.access(bottom, roads)
        floor = batch.floor(town, bottom, **(
            dict(region=region) if region else dict(region="Kamikawa", version="v2") if town in bst.PREVIEW else {}))
        cat = bst.cat_route(road, top, crs, fill=(xy, grid[all_missing])) if road else None
        lift = bst.lift_line(local, arr, dst, crs, road) if road else None
        track = info.get("return_track")
        line = sh.geometry.shape(track["geometry"]) if track else None
        other = info.get("graded_5m_track")
        for name, path in (("tbar", lift[1] if lift else None), ("track", line),
                           ("track", sh.geometry.shape(other["geometry"]) if other else None)):
            if path is not None:
                projected = core.to_metres(path, 3857)
                for p, outline in zip(patches, outlines):
                    if outline.intersects(projected) and side + "/" + name not in p["touches"]:
                        p["touches"].append(side + "/" + name)
        if evidence is not None:
            evidence[side] = (metrics, info, bottom, top, distance, cat, lift)
        result = dict(relief_m=relief, median=metrics["return_msr"]["median"],
                      p25=metrics["return_msr"]["p25"], steep=metrics["steep_msr"]["median"],
                      graded_3m=metrics["graded_3m"], graded_5m=metrics["graded_5m"],
                      uphill=bool(arr[mask].max() < arr[lot].max()), floor=floor,
                      road_m=distance if road else None, cat=cat and cat["feasible"],
                      cat_km=cat and cat.get("cat_route_km"),
                      tbar=bool(lift and bst.contained(base, lift[1], line)))
        result["failures"] = bound_failures(result)
        return result

    report["low"], report["high"] = check("low", low), check("high", high)
    report["eligible"] = gap_eligible(ratio, patches) and all(
        "no diagnosis" not in report[k]["failures"] for k in ("low", "high"))
    if report["eligible"]:
        report["verdict"] = gap_verdict(report["low"]["failures"], report["high"]["failures"])
    return report


def bound_failures(r):
    gates = {"relief": r["relief_m"] >= RETURN_MIN,
             "return": natural_pass(r) or min(r["graded_3m"] or 0, r["graded_5m"] or 0) >= RETURN_MIN,
             "steep": r["steep"] < STEEP_LIMIT, "uphill": r["uphill"],
             "floor": r["floor"] == "pass", "road": r["road_m"] is not None and r["road_m"] <= 1000,
             "cat": r["cat"], "tbar": r["tbar"]}
    return [k for k, ok in gates.items() if not ok]


def bounded_pass(report):
    """Recompute the two decisions before trusting stored evidence."""
    try:
        if (report["verdict"] != "bounded pass" or report["eligible"] is not True
                or not gap_eligible(report["coverage_ratio"], report["patches"])
                or any(p["delta_m"] < MIN_DELTA_M for p in report["patches"])):
            return False
        return all(r["failures"] == [] and not bound_failures(r)
                   for r in (report["low"], report["high"]))
    except (KeyError, TypeError):
        return False


def accepted_bound(row, policy):
    report = row.get("bounded")
    return (policy.get("accept_bounded_voids") is True and row.get("lane") in BST_LANES
            and bounded_pass(report)
            and ("forest_sha256" not in report or policy.get("accept_rinya_laser") is True)
            and report["coverage_ratio"] == row.get("coverage_ratio")
            and report.get("dem1a_sha256") == row.get("dem1a_sha256")
            and bool(row.get("dem1a_sha256"))
            and all((natural_pass(r) if row.get("return_mode") == "natural" else
                     min(r["graded_3m"] or 0, r["graded_5m"] or 0) >= RETURN_MIN)
                    for r in (report["low"], report["high"])))


def station_votes(bottoms):
    """One vote per grid around an observed bottom, never a chained cluster."""
    for _, x, y, drop in bottoms:
        if drop < RETURN_MIN:
            continue
        votes = {}
        for grid, a, b, span in bottoms:
            distance = math.hypot(a-x, b-y)
            if distance <= 10:
                votes[grid] = min(votes.get(grid, (math.inf, 0)), (distance, -span))
        spans = summary([-v for _, v in votes.values()])
        yield (x, y), len(votes), spans


def stations(geom, *, source=None, diagnostics=None):
    """All edge-connected 15–25° return components on the same 16 MSR grids."""
    from scipy import ndimage
    raw, src, coverage, *_ = surface(geom) if source is None else source
    if coverage != 1:
        return []
    crs = core.local_crs(geom)
    inverse = core.transformer(crs, 4326)
    bottoms, maxima = [], []
    for step in (2, 3, 4, 5):
        for offset in OFFSETS:
            z, dst, inside = resample(geom, raw, src, step, offset)
            angle = np.degrees(np.arctan(np.hypot(*np.gradient(z, step))))
            if not inside.any() or not np.isfinite(angle[inside]).all():
                return []
            labels, count = ndimage.label(inside & (angle >= 15) & (angle < 25))
            if not count:
                maxima.append(0.)
                continue
            ids = np.arange(1, count+1)
            spans = ndimage.maximum(z, labels, ids) - ndimage.minimum(z, labels, ids)
            maxima.append(float(spans.max()))
            for k in np.flatnonzero(spans >= RETURN_MIN):
                y, x = ndimage.minimum_position(z, labels, ids[k])
                xy = dst * (x+.5, y+.5)
                bottoms.append(((step, offset), *xy, float(spans[k])))
    result = []
    if not natural_pass(summary(maxima)):
        return []
    for xy, votes, spans in station_votes(bottoms):
        point = list(inverse(*xy))
        if not geom.covers(sh.Point(point)):
            continue
        item = dict(point=point, votes=votes, median=spans["median"], p25=spans["p25"])
        if diagnostics is not None:
            diagnostics.append(item)
        if votes >= 12 and natural_pass(spans):
            result.append(item)
    return result
