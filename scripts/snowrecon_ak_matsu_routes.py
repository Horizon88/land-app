"""Private terrain and assembly tests on the same Alaska Albers grid as the road mask."""

import math
from collections import Counter, defaultdict
from functools import lru_cache
from unittest.mock import patch

import numpy as np
import shapely as sh
import snowrecon_ak_matsu as ak
import snowrecon_inholdings as west
import snowrecon_mt_assemblies3 as returns
import snowrecon_mtidwy_assemblies as asm
import snowrecon_us_gates as us
from rasterio.features import geometry_mask
from rasterio.transform import from_origin
from shapely.ops import transform
from snowrecon_terrain import diagnose, segment_return


def evaluate(metrics, validated):
    result = us.evaluate(metrics)
    if result["tier"] in ("pass", "discretion", "unverified") and not validated:
        result.update(tier="unverified", binding_gate="ak_validation")
    return result


def road(g):
    tree = ak.roads()
    return float(g.distance(tree.geometries[tree.nearest(g)]))


@lru_cache(8)
def strip(i, j):
    file = ak.WORK / f"{i}_{j}.npz"
    if file.exists():
        with np.load(file) as data:
            return data["z"]


def surface(poly):
    """Assemble only the required pixels and a halo for fall-line and slope tests."""
    a, b, c, d = poly.bounds
    left, bottom = math.floor(a / 10) - 4, math.floor(b / 10) - 4
    right, top = math.ceil(c / 10) + 4, math.ceil(d / 10) + 4
    if (right - left) * (top - bottom) > 12_000_000:
        raise ValueError("oversize")
    z = np.full((top - bottom, right - left), np.nan, np.float32)
    for i in range(left // 2500, (right - 1) // 2500 + 1):
        for j in range(bottom // 2500, (top - 1) // 2500 + 1):
            tile = strip(i, j)
            if tile is None:
                continue
            x, y = i * 2500, (j + 1) * 2500
            l, r = max(x, left), min(x + 2500, right)
            lo, hi = max(y - 2500, bottom), min(y, top)
            z[top - hi : top - lo, l - left : r - left] = tile[
                y - hi : y - lo, l - x : r - x
            ]
    grid = from_origin(left * 10, top * 10, 10, 10)
    mask = geometry_mask([poly], z.shape, grid, invert=True)
    if not mask.any():
        raise ValueError("no_centre")
    if not np.isfinite(z).all():
        # Complete the slope and 30 m chord halo when a lot crosses a strip edge.
        box = sh.box(left * 10, bottom * 10, right * 10, top * 10)
        key = ak.WORK / (ak.sha(box.wkb) + ".npy")
        if not key.exists():
            values, _, _ = ak.heights(box)
            np.save(key, values)
        z = np.load(key)
    if not np.isfinite(z[mask]).all():
        raise ValueError("off_strip")
    return z, mask, grid


def trace(poly):
    z, mask, grid = surface(poly)
    evidence = {}
    drop = segment_return(z, mask, 10, local=poly, dst=grid, evidence=evidence)
    if not drop:
        return 0, None
    xy = (evidence["path"][:, ::-1] + 0.5) * [grid.a, grid.e] + [grid.c, grid.f]
    return drop, sh.LineString(xy)


def decide(poly, fit, validated, ret):
    z, mask, _grid = surface(poly)
    t, _ = diagnose(z, mask, 10, "IfSAR")
    if not t:
        raise ValueError("incomplete slope")
    low = np.unravel_index(np.where(mask, z, np.inf).argmin(), z.shape)
    high = np.unravel_index(np.where(mask, z, -np.inf).argmax(), z.shape)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 10))))
    m = us.above_floor((z, mask, slope, 100), fit)
    cat = west.route(z, mask, low, high, 10, 25)
    drop = float(z[high]) - float(z[low])
    metrics = dict(
        **m,
        models=us.capacity(m["ski_ac_above_floor"], m["vert_above_floor_m"]),
        road_m=road(poly),
        steep_sustained=t["steep_sustained"],
        return_15_25_m=ret,
        transport=cat["feasible"],
    )
    if drop < us.CFG["minimum_vertical_m"] or fit["floor_m"] is None:
        metrics["drop"] = drop
    outcome = evaluate(metrics, validated)
    lon, lat = ak.inverse(poly.centroid.x, poly.centroid.y)
    return {
        "lat": lat,
        "lon": lon,
        "m2": poly.area,
        "drop": drop,
        "low": float(z[low]),
        "high": float(z[high]),
        "return_15_25_m": ret,
        "road_m": metrics["road_m"],
        "cat": cat,
        "steep_sustained": t["steep_sustained"],
        "steep_max_run_m": t["steep_max_run_m"],
        "floor_m": fit["floor_m"],
        "se_m": fit["se_m"],
        "floor_stations": fit["n"],
        "vert_above_snowline_m": m["vert_above_floor_m"],
        "ski_ac_above_floor": m["ski_ac_above_floor"],
        "capacity_days": metrics["models"][us.CFG["active"]]["days_without_refill"],
        "passed": outcome["tier"] == "pass",
        "tier": outcome["tier"],
        "binding_gate": outcome["binding_gate"],
        "gates": {k: g["pass"] for k, g in outcome["gates"].items()},
        "calibration": outcome,
    }


def graph(polys):
    keys = list(polys)
    tree = sh.STRtree(list(polys.values()))
    edges = defaultdict(set)
    for i, j in tree.query(tree.geometries, predicate="touches").T:
        if i < j and asm.shared(tree.geometries[i], tree.geometries[j]) >= asm.EDGE:
            edges[keys[i]].add(keys[j])
            edges[keys[j]].add(keys[i])
    return edges


def nearby(key, edges):
    pool = {key}
    for _ in range(returns.CAP - 1):
        more = pool.union(*(edges[k] for k in pool))
        if more == pool:
            break
        pool = more
    return sorted(pool)


def growth(seed, local, top):
    yield from asm.grow((seed,), local, lambda _: True, top.__getitem__)


def extensions(seed, local, measure):
    with patch.object(returns.mt, "inverse", ak.inverse):
        yield from returns.growth(seed, local, lambda _: True, measure, road)


def rank_groups(polys, classes):
    """Use each member once as a high-point seed, then extend improving return lines."""
    minima = {}
    maxima = {}
    excluded = Counter()
    for k, p in sorted(polys.items()):
        try:
            z, mask, _ = surface(p)
        except ValueError as exc:
            excluded[str(exc)] += 1
            continue
        v = z[mask]
        minima[k], maxima[k] = float(v.min()), float(v.max())
    valid = {k: polys[k] for k in minima}
    edges = graph(valid)
    seen = set()

    @lru_cache(5000)
    def measure(group):
        return trace(sh.union_all([polys[k] for k in group]))

    def relief(group):
        return max(maxima[k] for k in group) - min(minima[k] for k in group)

    limit = us.screening_relief_m()
    stats = Counter()

    def consider(group, mode):
        if group in seen:
            return
        seen.add(group)
        stats[mode] += 1
        if all(classes[k] == "native_corporation" for k in group):
            stats["native_only"] += 1
            return
        if relief(group) < limit:
            stats["short_relief"] += 1
            return
        yield group, mode, measure(group)[0]

    extended = set()
    for seed in sorted(valid):
        yield from consider((seed,), "singles")
        if not edges[seed]:
            continue
        neighbors = nearby(seed, edges)
        if relief(neighbors) < limit:
            stats["short_neighborhood"] += 1
            continue
        local = {k: valid[k] for k in neighbors}
        for group in growth(seed, local, maxima):
            yield from consider(group, "high_point")
        for group in [(seed,)] + [
            tuple(sorted([seed, k])) for k in sorted(edges[seed])
        ]:
            if group in extended:
                continue
            extended.add(group)
            for new, _path in extensions(group, local, measure):
                yield from consider(new, "return_directed")
    yield None, dict(stats), dict(excluded)


def assess(polys, classes, fit_at):
    totals = Counter()
    reasons = Counter()
    survivors = []
    rejects = []
    for group, mode, ret in rank_groups(polys, classes):
        if group is None:
            return (
                {
                    "counts": mode,
                    "dem_exclusions": ret,
                    "tiers": totals,
                    "binding_gates": reasons,
                },
                survivors,
                rejects,
            )
        poly = sh.union_all([polys[k] for k in group])
        if poly.geom_type != "Polygon" or not asm.connected(
            group, asm.connections(group, polys)
        ):
            reasons["disconnected"] += 1
            continue
        fit, validated = fit_at(poly.centroid)
        try:
            row = decide(poly, fit, validated, ret)
        except ValueError as exc:
            if str(exc) != "incomplete slope":
                raise
            reasons[str(exc)] += 1
            continue
        totals[row["tier"]] += 1
        if row["binding_gate"]:
            reasons[row["binding_gate"]] += 1
        row.update(
            ak_validation="validated" if validated else "not_validated",
            ak_region="Southcentral",
            area="Mat-Su, Alaska",
            deck="west-us",
            snowrecon_id="AK-MSU-" + ak.sha("+".join(group).encode())[:16].upper(),
            parcel=" + ".join(group),
            winter_status="unknown",
            mode=mode,
            ownership="native_corporation"
            if any(classes[k] == "native_corporation" for k in group)
            else "private",
        )
        (rejects if row["tier"] in ("fail", "near") else survivors).append(row)


def card(row, polys, context):
    ids = row["parcel"].split(" + ")
    parts = [polys[k] for k in ids]
    poly = sh.union_all(parts)
    window = sh.box(*poly.bounds).buffer(450)
    bounds = []
    for idx in context.query(window, predicate="intersects"):
        g = context.geometries[idx]
        if any(p.equals(g) for p in parts):
            continue
        for line in sh.get_parts(g.boundary.intersection(window)):
            if line.geom_type == "LineString" and line.length:
                bounds.append(list(transform(ak.inverse, line).coords))
    return dict(
        row,
        geometry=transform(ak.inverse, poly).__geo_interface__,
        parcels=[transform(ak.inverse, p).__geo_interface__ for p in parts],
        neighbors={"type": "MultiLineString", "coordinates": bounds},
    )


def fit_at(point):
    control = ak.read(ak.OUT / "matsu/ak0.json")
    lon, lat = ak.inverse(point.x, point.y)
    sample = [
        s
        for s in control["stations"]
        if us.sl.distance((lat, lon), (s["lat"], s["lon"])) <= us.CFG["radius_km"]
    ]
    fit = us.fitted(sample)
    h = fit["floor_m"]
    if h is not None and (
        h <= 0
        or all(s["snow_days"] > us.D_STAR for s in sample)
        or max(
            min(s["elev_m"] for s in sample) - h, h - max(s["elev_m"] for s in sample)
        )
        > 300
    ):
        fit.update(floor_m=None, se_m=None, basis="unverified")
    return fit, control["verdict"] == "validated"
