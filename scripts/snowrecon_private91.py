"""S2-P scheduling, private-only traversal and ranked S3 verification."""

import csv
import hashlib
import json
import math
import sys
import zlib
from functools import lru_cache
from pathlib import Path

import numpy as np
import pyproj
import rasterio as rio
import snowrecon_search_gate2_private as private
from rasterio.warp import Resampling, reproject
from scipy.spatial import cKDTree
from snowrecon_retry90 import D as prior
from snowrecon_retry90 import g, gate, m
from snowrecon_union90_idwa import GROUPS, W, edge, read, save, sh, transform

D = prior.parent / "private91"
PIN = "318accac26f632eb42f3c1928bb7ccc1052cf07f532cc4dc10588281077d7f81"
assert hashlib.sha256(Path(private.__file__).read_bytes()).hexdigest() == PIN
RATIO = read(g.D / "calibration.json")["corridor"]["calibration"]
MIN = 150 / RATIO["p90"]
CACHE = edge.mt.CACHE


def dem(k):
    return next(
        (
            p
            for p in [
                CACHE / "dem" / ("USGS_13_" + k + ".tif"),
                CACHE.parent / "us-controls" / (k + ".tif"),
                Path("/tmp/sr71/sparse") / (k + ".tif"),
                W / (k + ".tif"),
            ]
            if p.is_file()
        ),
        None,
    )


def window(i, j):
    bounds = transform(
        edge.xy, sh.box(i / 10, j / 10, (i + 1) / 10, (j + 1) / 10)
    ).bounds
    x, y, X, Y = [
        int(fn(v / 10)) * 10
        for v, fn in zip(bounds, [math.floor, math.floor, math.ceil, math.ceil])
    ]
    t = rio.transform.from_origin(x - 3000, Y + 3000, 10, 10)
    z = np.full((600 + (Y - y) // 10, 600 + (X - x) // 10), np.nan)
    tiles = []
    for lon in range(math.floor(i / 10 - 0.06), math.ceil((i + 1) / 10 + 0.06)):
        for lat in range(math.floor(j / 10 - 0.05), math.ceil((j + 1) / 10 + 0.05)):
            k = f"n{lat + 1}w{-lon}"
            src = dem(k)
            if not src:
                continue
            with rio.open(src) as ds:
                if ds.width < 10000 or ds.height < 10000:
                    continue
                a = np.empty_like(z)
                try:
                    reproject(
                        rio.band(ds, 1),
                        a,
                        dst_transform=t,
                        dst_crs=5070,
                        dst_nodata=np.nan,
                        resampling=Resampling.bilinear,
                    )
                except rio.errors.WarpOperationError:
                    continue
                np.copyto(z, a, where=~np.isfinite(z))
                tiles.append(k)
    return z, t, tiles


def polygon(files, i, j):
    parts = []
    for a in range(i - 1, i + 2):
        for d in range(j - 1, j + 2):
            for p in files.get((a, d), []):
                q = sh.from_wkb(p.read_bytes())
                if a != i or d != j:
                    q = sh.clip_by_rect(
                        q,
                        i / 10 - 0.035,
                        j / 10 - 0.022,
                        (i + 1) / 10 + 0.035,
                        (j + 1) / 10 + 0.022,
                    )
                if q.area:
                    parts.append(sh.make_valid(q))
    x = sh.union_all(parts)
    x = sh.transform(x, lambda xy: np.column_stack(edge.xy(*xy.T)))
    items = sh.get_parts(sh.make_valid(x))
    return sh.union_all(items[sh.area(items) > 0])


def scan(task):
    region, i, j, files = task
    path = W / region / f"{i}_{j}.z"
    if path.exists():
        return
    z, t, tiles = window(i, j)
    core = z[300:-300, 300:-300]
    finite = np.isfinite(core)
    r = {
        "tiles": tiles,
        "core_cells": int(core.size),
        "valid": int(finite.sum()),
        "origins": 0,
        "paths": [],
    }
    if not finite.any():
        r["status"] = "missing DEM"
    elif np.nanmax(z) - np.nanmin(z) < MIN:
        r["status"] = "insufficient relief even with halo"
    else:
        p = polygon(files, i, j).intersection(
            sh.box(*rio.transform.array_bounds(*z.shape, t)).buffer(-1010)
        )
        digest = private.source_hash(p)
        r.update(status="scanned", sha256=digest)
        assert sh.box(*rio.transform.array_bounds(*z.shape, t)).covers(
            private.upper_extent(p)
        )
        seen = set()
        for x in private.paths(z, t, private=p, source_sha256=digest, min_drop=MIN):
            cells = x["cells"]
            a = cells[0]
            y0, x0 = divmod(a, z.shape[1])
            if not (300 <= y0 < z.shape[0] - 300 and 300 <= x0 < z.shape[1] - 300):
                continue
            lon, lat = edge.ll(t.c + 10 * x0 + 5, t.f - 10 * y0 - 5)
            if not (i / 10 <= lon < (i + 1) / 10 and j / 10 <= lat < (j + 1) / 10):
                continue
            r["origins"] += 1
            if cells[-1] in seen:
                continue
            seen.add(cells[-1])
            coords = (
                gate.rt.coords(t, [cells[0], cells[-1]], z.shape).astype(int).tolist()
            )
            r["paths"].append([x["drop_m"], *coords, cells])
    path.write_bytes(zlib.compress(json.dumps(r, separators=(",", ":")).encode()))
    print(region, i, j, r["valid"], len(r["paths"]), flush=True)


def files(region):
    from collections import defaultdict

    out = defaultdict(list)
    for county in GROUPS[region]:
        root = W / ("union-" + county)
        assert (root / "result").exists(), county
        assert (
            read(root / "result")["sha256"]
            == read(prior / "unions.json")["groups"][region]["counties"][county][
                "sha256"
            ]
        ), county
        for p in root.glob("*_*"):
            out[tuple(map(int, p.name.split("_")))].append(p)
    return out


def run(region):
    import multiprocessing as mp

    (W / region).mkdir(exist_ok=True)
    table = files(region)
    tasks = [
        (
            region,
            i,
            j,
            {
                (a, d): table.get((a, d), [])
                for a in range(i - 1, i + 2)
                for d in range(j - 1, j + 2)
            },
        )
        for i, j in sorted(table)
    ]
    with mp.get_context("spawn").Pool(2) as pool:
        list(pool.imap_unordered(scan, tasks))


@lru_cache(None)
def stations(wa):
    if wa:
        project = pyproj.Transformer.from_crs(32610, 5070, always_xy=True).transform
        with (g.ROOT / "data/snowrecon_us_cascades/nodes.csv").open() as h:
            rows = [
                [
                    *project(float(x["easting"]), float(x["northing"])),
                    int(x["n"]),
                    float(x["r2"]),
                    float(x["floor_m"]),
                ]
                for x in csv.DictReader(h)
                if x["floor_m"] and int(x["n"]) >= 6 and float(x["r2"]) >= 0.4
            ]
    else:
        rows = [
            x[:5]
            for x in read(m.OUT / "nodes.json")["nodes"]
            if x[4] is not None and x[2] >= 6 and x[3] >= 0.4
        ]
    return rows, cKDTree([v[:2] for v in rows])


def rank(region):
    table = files(region)
    candidates = {}
    log = {}
    root = D / region.replace(" ", "-")
    root.mkdir(parents=True, exist_ok=True)
    for i, j in sorted(table):
        file = W / region / f"{i}_{j}.z"
        data = json.loads(zlib.decompress(file.read_bytes()))
        paths = data.pop("paths")
        log[file.stem] = dict(data, bottoms=len(paths))
        for drop, top, bottom, cells in paths:
            key = tuple(bottom)
            if key not in candidates or candidates[key][0] < drop:
                candidates[key] = (drop, top, i, j, cells)
    rows, kd = stations(region.endswith("Cascades"))

    @lru_cache(1)
    def selected(i, j):
        z, t, _ = window(i, j)
        p = polygon(table, i, j).intersection(
            sh.box(*rio.transform.array_bounds(*z.shape, t)).buffer(-1010)
        )
        assert private.source_hash(p) == log[f"{i}_{j}"]["sha256"]
        sh.prepare(p)
        return z, t, p

    ranked = []
    rejects = []
    ordered = sorted(candidates.items(), key=lambda item: -item[1][0])
    from collections import defaultdict

    for offset in range(0, len(ordered), 500):
        chunks = defaultdict(list)
        results = {}
        for ix, (bottom, (drop, top, i, j, cells)) in enumerate(
            ordered[offset : offset + 500]
        ):
            chunks[i, j].append((ix, bottom, drop, top, cells))
        for (i, j), items in chunks.items():
            z, t, _tiles = window(i, j)
            for ix, bottom, drop, top, cells in items:
                dist, idx = kd.query(top)
                node = rows[idx]
                assert z.flat[cells[0]] - z.flat[cells[-1]] == drop
                upper = gate.upper(z, t, cells[0], node[4], provisional=True)
                rec = dict(
                    top=top,
                    bottom=bottom,
                    drop_m=drop,
                    window=f"{i}_{j}",
                    node=node,
                    node_distance_m=dist,
                    upper=upper,
                    **gate.shortlist(drop, RATIO),
                )
                if upper["keep"]:
                    xy = gate.rt.coords(t, cells, z.shape)
                    line = sh.LineString(xy)
                    y, x = divmod(cells[-1], z.shape[1])
                    rec.update(
                        source_sha256=log[rec["window"]]["sha256"],
                        inside_m=line.length,
                        edge_review=not np.isfinite(
                            z[y - 1 : y + 2, x - 1 : x + 2]
                        ).all(),
                        line=xy.astype(int).tolist(),
                    )
                results[ix] = rec
        for ix in sorted(results):
            rec = results[ix]
            if not rec["upper"]["keep"]:
                rejects.append(rec)
            else:
                ranked.append(dict(rec, rank=len(ranked) + 1))
            if len(ranked) == 40:
                break
        print(region, offset, len(ranked), flush=True)
        if len(ranked) == 40:
            break
    for rec in sorted(ranked, key=lambda r: r["window"]):
        i, j = map(int, rec["window"].split("_"))
        _, _, p = selected(i, j)
        assert p.covers(sh.LineString(rec["line"]))
        rec["edge_review"] |= p.boundary.distance(sh.Point(rec["bottom"])) <= 10
    save(root / "corridors.json", ranked)
    save(
        root / "coverage.json",
        {
            "windows": log,
            "distinct_bottoms": len(candidates),
            "rejected_upper": rejects,
            "below_cut": len(candidates) - len(ranked) - len(rejects),
        },
    )
    print(region, len(candidates), len(rejects), len(ranked), flush=True)


if __name__ == "__main__":
    W.mkdir(exist_ok=True)
    for region in sys.argv[2:]:
        {"scan": run, "rank": rank}[sys.argv[1]](region)
