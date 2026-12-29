"""D2 diagnostic. Run build with #259 inputs and access to USGS 3DEP."""

import json, math, subprocess, sys
from pathlib import Path
from unittest.mock import patch
import numpy as np
import rasterio as rio
from rasterio.warp import reproject, Resampling, transform_bounds
from rasterio.windows import from_bounds, Window
import shapely as sh
from shapely.ops import transform
import snowrecon_base_usfs_shadow as old
from snowrecon_base_usfs_shadow import mt, us, ev, guard, write, public_contact

BASE = "06f9936e69d4b63812e72c7fda1baa5683452457"
OUT = old.ROOT / "data/snowrecon_us_base_usfs_shadow_2.json"
PLAN = OUT.with_suffix(".plan.json")
DIR = old.ROOT / "docs/snowrecon_us/base-usfs"
LIMIT = 1500_000_000
TNM = "https://tnmaccess.nationalmap.gov/api/v1/products"
original = json.loads(old.OUT.read_text())
seeds = json.loads(old.PLAN.read_text())
pending = [r for r in seeds["seeds"] if r["id"] in seeds["not_scanned"]]


def jobs(records):
    want = {(r["pr"], r["id"]): r for r in records}
    for pr in sorted({k[0] for k in want}):
        for r, parts, poly in old.rows(pr):
            rec = want.get((pr, r["snowrecon_id"]))
            if rec:
                if rec["parcels"] != parts:
                    raise ValueError("Parcel drift")
                yield rec, r, poly()


def space(tmp, extra=0):
    used = sum(p.stat().st_size for p in tmp.iterdir())
    if used + extra > LIMIT or guard() - extra < 5 * 2**30:
        raise RuntimeError("Disk guard")
    return used


def download(tmp, url, path):
    space(tmp, 800000000)
    try:
        subprocess.run(
            [
                "curl",
                "--fail",
                "-LsS",
                "--retry",
                "2",
                "--max-time",
                "480",
                "--max-filesize",
                "800000000",
                url,
                "-o",
                str(path),
            ],
            check=True,
            capture_output=True,
        )
    except subprocess.CalledProcessError as e:
        path.unlink(missing_ok=True)
        if e.returncode == 23:
            raise
        raise OSError(e.stderr.decode().strip()) from e


def crop(path, target, area):
    # Retain native pixel alignment plus a generous halo for #259's rounded windows.
    with rio.open(path) as src:
        w = from_bounds(*transform_bounds(mt.CRS, src.crs, *area.bounds), src.transform)
        w = Window(
            math.floor(w.col_off) - 2,
            math.floor(w.row_off) - 2,
            math.ceil(w.width) + 5,
            math.ceil(w.height) + 5,
        ).intersection(Window(0, 0, src.width, src.height))
        with rio.open(
            target,
            "w",
            driver="GTiff",
            width=w.width,
            height=w.height,
            count=1,
            dtype=src.dtypes[0],
            crs=src.crs,
            nodata=src.nodata,
            transform=src.window_transform(w),
        ) as dst:
            dst.write(src.read(1, window=w), 1)


def scan(tmp):
    plan = dict(free_before=guard(), peak_scratch_bytes=0, tiles={}, not_scanned={}, sha256={})
    results = []
    for state in ("MT", "ID", "WY", "WA"):
        items = list(jobs([r for r in pending if r["area"].endswith(state)]))
        paths = {}
        for k in sorted({k for rec, _, _ in items for k in rec["tiles"]}):
            cached = old.local(k)
            url = mt.AWS + k + "/" + cached.name
            path = cached if cached.exists() else tmp / (k + ".tif")
            print(state, k, flush=True)
            if not path.exists():
                try:
                    download(tmp, url, path)
                except OSError as e:
                    for rec, _, _ in items:
                        if k in rec["tiles"]:
                            plan["not_scanned"].setdefault(rec["id"], []).append([url, str(e)])
                    continue
            plan["tiles"][k] = dict(url=url, sha256=us.file_digest(path))
            if path == cached:
                paths[k] = path
            else:
                paths[k] = tmp / (k + "-crop.tif")
                area = sh.box(*sh.total_bounds([p for rec, _, p in items if k in rec["tiles"]])).buffer(
                    5500
                )
                space(tmp, 150000000)
                crop(path, paths[k], area)
                plan["peak_scratch_bytes"] = max(plan["peak_scratch_bytes"], space(tmp))
                path.unlink()
        ready = [
            (dict(rec, missing=[], unlisted=[]), r, p)
            for rec, r, p in items
            if rec["id"] not in plan["not_scanned"]
        ]
        with patch.object(old, "local", paths.__getitem__):
            batch = list(old.analyze(state, ready)) if ready else []
            old.controls(batch)
            results.extend(batch)
        for path in paths.values():
            if path.parent == tmp:
                path.unlink()
        write(tmp / "pending.json", results)
        write(PLAN, plan)
    with patch.object(old, "BASE", BASE):
        prior = old.previous()
    for r in results:
        if "tier" in r:
            r["prior_members"] = [k for k in r["parcels"] if (r["area"][-2:], k) in prior]
    write(tmp / "pending.json", results)


def groups():
    for group in original["states"]["MT"]["sites"]:
        rows = [r for r in original["rows"] if r["id"] in group["ids"]]
        items = list(jobs(rows))
        assert len(items) == len(rows)
        p = sh.union_all([g for _, _, g in items])
        yield group, rows, p


def fine_grid(p):
    x, y, X, Y = old.window(p)
    return old.Affine(3, 0, x, 0, -3, Y), (math.ceil((Y - y) / 3), math.ceil((X - x) / 3))


def lidar(tmp):
    from urllib.parse import urlencode

    plan = json.loads(PLAN.read_text())
    grids = {}
    sources = {}
    plan["lidar"] = {}
    for g, _, p in groups():
        key = g["parcels"][0]
        grid, shape = fine_grid(p)
        grids[key] = (grid, np.full(shape, np.nan, np.float32))
        bounds = old.INVERSE.transform_bounds(*old.window(p))
        query = (
            TNM
            + "?"
            + urlencode(
                dict(
                    bbox=",".join(map(str, bounds)),
                    datasets="Digital Elevation Model (DEM) 1 meter",
                    max=100,
                )
            )
        )
        info = plan["lidar"][key] = dict(query=query, tiles={})
        try:
            payload = json.loads(
                subprocess.check_output(["curl", "-fsSL", "--retry", "2", "--max-time", "60", query])
            )
            assert len(payload["items"]) == payload["total"]
            for item in payload["items"]:
                url = item["downloadURL"]
                assert url.startswith("https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1m/")
                sources.setdefault(url, []).append(key)
        except (subprocess.CalledProcessError, ValueError) as exc:
            info["error"] = str(exc)
    for url, keys in sorted(sources.items()):
        print(url, keys, flush=True)
        tile = tmp / "lidar.tif"
        try:
            download(tmp, url, tile)
            plan["peak_scratch_bytes"] = max(space(tmp), plan["peak_scratch_bytes"])
            sha = us.file_digest(tile)
            with rio.open(tile) as src:
                for key in keys:
                    grid, z = grids[key]
                    dest = np.full_like(z, np.nan)
                    reproject(
                        rio.band(src, 1),
                        dest,
                        dst_transform=grid,
                        dst_crs=mt.CRS,
                        dst_nodata=np.nan,
                        resampling=Resampling.average,
                        warp_mem_limit=32,
                    )
                    valid = np.isfinite(dest)
                    if valid.any():
                        z[valid] = dest[valid]
                        plan["lidar"][key]["tiles"][url] = sha
        except OSError as e:
            if e.errno == 28:
                raise
            for key in keys:
                plan["lidar"][key].setdefault("errors", {})[url] = str(e)
        finally:
            tile.unlink(missing_ok=True)
        write(PLAN, plan)
    for key, (_, z) in grids.items():
        space(tmp, z.nbytes + 1024)
        np.save(tmp / (key + ".npy"), z)
    plan["peak_scratch_bytes"] = max(space(tmp), plan["peak_scratch_bytes"])
    write(PLAN, plan)


def paths(z, mask, starts, step, ski=False):
    """Multi-source Dijkstra, reversed uphill on the ski leg. No corner cutting."""
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import dijkstra

    loc = np.flatnonzero(mask)
    ids = np.full(mask.shape, -1, np.int32)
    ids.flat[loc] = np.arange(len(loc))
    edges = []
    w = z.shape[1]
    assert not (mask[[0, -1]].any() or mask[:, [0, -1]].any())
    for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
        target = loc + dy * w + dx
        valid = mask.flat[target]
        if dy and dx:
            valid &= mask.flat[loc + dy * w] & mask.flat[loc + dx]
        a, b = loc[valid], target[valid]
        length = step * math.hypot(dy, dx)
        dz = z.flat[b] - z.flat[a]
        if ski:
            up = dz > 0
            cost = length * (1 + abs(np.degrees(np.arctan(abs(dz) / length)) - 20) / 5)
            edges.append((ids.flat[np.where(up, a, b)], ids.flat[np.where(up, b, a)], cost * (dz != 0)))
        else:
            edges.append((ids.flat[a], ids.flat[b], length * (1 + (dz / length) ** 2)))
    i, j, c = [np.concatenate(v) for v in zip(*edges)]
    graph = csr_matrix((c, (i, j)), shape=(len(loc),) * 2)
    graph.eliminate_zeros()
    dist, pred, src = dijkstra(
        graph, directed=ski, indices=ids[starts & mask], min_only=True, return_predecessors=True
    )
    reached = np.zeros_like(mask)
    reached.flat[loc[np.isfinite(dist)]] = True

    def trace(k):
        node = ids.flat[k]
        assert node >= 0 and np.isfinite(dist[node])
        out = []
        while node >= 0:
            out.append(loc[node])
            node = pred[node]
        return out

    drop = None
    if ski:
        # Compare the actual descent to the least-cost base of each reachable start.
        drop = np.full_like(z, -np.inf)
        valid = np.isfinite(dist)
        drop.flat[loc[valid]] = z.flat[loc[valid]] - z.flat[loc[src[valid]]]
    return reached, trace, drop


def route(nodes, z, grid, snap=None):
    from shapely.ops import nearest_points

    y, x = np.unravel_index(nodes, z.shape)
    xy = list(zip(*(grid * (x + 0.5, y + 0.5))))
    if snap is not None:
        pt = nearest_points(sh.Point(xy[-1]), snap)[1]
        xy.append((pt.x, pt.y))
    line = sh.LineString(xy)
    drop = float(z.flat[nodes[0]]) - float(z.flat[nodes[-1]])
    return line, dict(
        polyline=list(transform(mt.inverse, line).coords),
        length_m=line.length,
        vertical_m=drop,
        grade_pct=100 * drop / line.length,
    )


def network(z, slope, grid, parcel, public, safe, roads, h, detached=False):
    step = grid.a
    # Only whole road cells inside the private polygon. Snap last point to the clipped centerline.
    inside = ev.pixels([safe.buffer(-step * 0.72)], z.shape, grid)
    road = roads.intersection(safe.buffer(-step * 0.72))
    if road.is_empty:
        raise ValueError("No private road contact")
    to_road, walk, _ = paths(z, inside, ev.pixels([road], z.shape, grid, True), step)
    band = (slope >= 15) & (slope <= 25)
    # On detached terrain stop at the outer edge. Never interpolate the missing link.
    if detached:
        from snowrecon_public_contact import TOLERANCE

        edge = ev.pixels([safe.buffer(TOLERANCE)], z.shape, grid) & public & ~old.binary_dilation(parcel)
        reachable, descend, drop = paths(z, band & public, edge, step, True)
    else:
        reachable, descend, drop = paths(z, band & (parcel | public), to_road, step, True)
    tops = reachable & public & (z >= h)
    if not tops.any():
        raise ValueError("No above-floor route")
    k = np.argmax(np.where(tops, drop, -np.inf))
    run = descend(k)
    _, ski = route(run, z, grid)
    base = run[-1]
    if detached:
        y, x = np.unravel_index(base, z.shape)
        yy, xx = np.nonzero(to_road)
        base = np.flatnonzero(to_road)[np.argmin((yy - y) ** 2 + (xx - x) ** 2)]
    line, access = route(walk(base), z, grid, road)
    if not safe.covers(line) or not roads.buffer(0.001).covers(sh.Point(line.coords[-1])):
        raise ValueError("Private approach failed")
    if detached:
        return dict(
            detached_approach=ski,
            ski_route=None,
            road_route=access,
            reachable_public_ac=0,
            reachable_vertical_m=0,
            **us.capacity(0, 0, us.CFG["active"]),
        )
    # Retain only public snow cells whose actual downhill path reaches a private road.
    stats = us.above_floor((z, tops, slope, step**2), dict(floor_m=h))
    days = us.capacity(stats["ski_ac_above_floor"], stats["vert_above_floor_m"], us.CFG["active"])
    return dict(
        ski_route=ski,
        road_route=access,
        reachable_public_ac=stats["ski_ac_above_floor"],
        reachable_vertical_m=stats["vert_above_floor_m"],
        **days,
    )


def verdict(r):
    if not r.get("road_route") or not r.get("ski_route") or not r["reachable_public_ac"]:
        return "not confirmed"
    if (
        r["ski_route"]["vertical_m"] < us.CFG["minimum_return_m"]
        or r["reachable_vertical_m"] < us.CFG["minimum_vertical_m"]
        or r["days_without_refill"] < us.CFG["capacity_target_days"]
        or r["steep_run_m"] >= old.SUSTAINED_M
    ):
        return "weakened"
    return "confirmed"


def terrain(tmp, key, p):
    grid, shape = fine_grid(p)
    target = tmp / (key + ".npy")
    if target.exists():
        z = np.load(target)
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 3))))
        if np.isfinite(slope[ev.pixels([p.buffer(3000, quad_segs=64)], shape, grid)]).all():
            return grid, z, slope, "1m averaged to 3m"
    return (*old.elevation(old.window(p), old.needed(old.window(p))), "10m")


def land(p):
    region = transform(mt.inverse, p.buffer(5000))
    with patch.object(old.belt, "footprints", lambda: {"D2": region}):
        public, forest = old.belt.public_land()
    tribes = [g for _, g in old.belt.tiger(old.swan.TRIBES, region)]
    return region, public, forest, tribes


def private_area(p, excluded):
    return p.difference(sh.union_all(excluded))


def dossier(tmp, group, rows, p, wild):
    key = group["parcels"][0]
    region, public, forest, tribes = land(p)
    grid, z, slope, dem = terrain(tmp, key, p)
    bounds = old.window(p)
    exclude = old.crops(wild, bounds) + tribes
    safe = private_area(p, exclude + old.crops(public, bounds))
    parcel = ev.pixels([safe], z.shape, grid)
    fee = ev.eligible(old.crops(forest, bounds), exclude, [], z.shape, grid)
    area = ev.pixels([p.buffer(3000, quad_segs=64)], z.shape, grid)
    mask = old.connected(area & fee, parcel)
    gap = float(safe.distance(forest.geometries[forest.nearest(safe)]))
    h = max(r["floor_m"] for r in rows)
    step = grid.a
    mid = (slope >= 15) & (slope <= 25)
    edge = mask & old.binary_dilation(parcel)
    _, ret = ev.returns(z, mid & mask, edge, h)
    _, priv = ev.returns(z, mid & parcel, parcel, h)
    stats = (
        us.above_floor((z, mask, slope, step**2), dict(floor_m=h))
        if mask.any()
        else dict(vert_above_floor_m=0, ski_ac_above_floor=0)
    )
    steep = float(old.steep_runs(z, (mask | parcel) & (slope > 35), step)[0])
    code = {"Gallatin": "031", "Granite": "039", "Madison": "057"}[rows[0]["area"].split(",")[0]]
    file = "tl_2025_30" + code + "_roads.zip"
    roads = sh.union_all(
        [
            g
            for a, g in old.belt.tiger(file, region)
            if a["MTFCC"] in ("S1100", "S1200", "S1400") and g.intersects(safe)
        ]
    )
    print(key, dem, int(mask.sum()), roads.length, flush=True)
    routed = network(
        z,
        slope,
        grid,
        parcel,
        mask if mask.any() else area & fee,
        safe,
        roads,
        h,
        detached=not mask.any(),
    )
    center = p.representative_point()
    lon, lat = mt.inverse(center.x, center.y)
    info = dict(
        snowrecon_id="D2-" + key,
        also_in=group["ids"],
        parcels=group["parcels"],
        control=not group["new"],
        area=rows[0]["area"],
        lon=lon,
        lat=lat,
        m2=p.area,
        tier="base-usfs",
        passed=False,
        diagnostic=True,
        dem=dem,
        floor_m=h,
        usfs_gap_m=gap,
        edge_connected=bool(mask.any()),
        contact_m=public_contact(p, forest),
        private_return_m=priv,
        public_return_m=ret,
        public_vert_above_floor_m=stats["vert_above_floor_m"],
        public_ski_ac=stats["ski_ac_above_floor"],
        steep_run_m=steep,
        previous_steep_range_m=[
            min(r["steep_run_m"] for r in rows),
            max(r["steep_run_m"] for r in rows),
        ],
        osv_status="unknown",
        roads=file,
        **routed,
    )
    info["road_m"] = float(roads.distance(safe))
    info["steep_sustained"] = steep >= old.SUSTAINED_M
    info["osv_source"] = "USFS Region 1 map guides and Winter ROS 2022 coverage check"
    info["verdict"] = verdict(info)
    print(
        info["verdict"],
        (info["ski_route"] or info["detached_approach"])["vertical_m"],
        info["road_route"]["length_m"],
        info["days_without_refill"],
        flush=True,
    )
    return info


def run_sites(tmp):
    wild = old.land("MT", "wilderness")
    for group, rows, p in groups():
        guard()
        info = dossier(tmp, group, rows, p, wild)
        write(tmp / (group["parcels"][0] + ".json"), info)


def publish(tmp):
    from snowrecon_inputs import stamped
    from shapely.geometry import mapping

    plan = json.loads(PLAN.read_text())
    measured = json.loads((tmp / "pending.json").read_text())
    assert sorted([r["id"] for r in measured] + list(plan["not_scanned"])) == sorted(
        seeds["not_scanned"]
    )
    states = old.summary({"seeds": pending}, measured)
    del states["OR"]
    sites = []
    cards = []
    library = {k: v for pr in (240, 247) for k, v in old.source(pr, "assemblies")["parcels"].items()}
    for g, rows, p in groups():
        key = g["parcels"][0]
        r = json.loads((tmp / (key + ".json")).read_text())
        if r["dem"] == "10m":
            r["tiles"] = {
                old.local(k).name: us.file_digest(old.local(k)) for k in old.needed(old.window(p))
            }
        else:
            r["tiles"] = plan["lidar"][key]["tiles"]
        assert r["tiles"] and r["verdict"] == verdict(r)
        sites.append(r)
        outline = mapping(transform(mt.inverse, p))
        near = [
            v for k, v in library.items() if k in g["parcels"] or p.distance(old.swan.project(v)) < 500
        ]
        cards.append(
            dict(r, geometry=outline, neighbors=dict(type="GeometryCollection", geometries=near))
        )
    for file in [old.swan.TRIBES, *[old.ARCHIVES[s] for s in states], *[r["roads"] for r in sites]]:
        plan["sha256"][file] = us.file_digest(mt.CACHE / file)
    write(PLAN, plan)
    shared = dict(
        diagnostic=True,
        baseline=BASE,
        permit=original["permit"],
        states=states,
        osv_source=dict(
            status="unknown",
            maps=[
                "https://www.fs.usda.gov/r01/" + s + "/maps-guides" for s in ("custergallatin", "bdnf")
            ],
            result="Both Forest Service map guides returned HTTP 403. ArcGIS public feature service search for snowmobile, over snow or winter travel with Gallatin or Beaverhead-Deerlodge returned only CGNF Boundary (ab5e48c8597947daa8c786dc51e886a1). Its Winter ROS 2022 extent excludes these sites. No designation verified.",
        ),
        method="Union of each #259 parcel group using the highest member R0 floor. PAD-US 4.0 fee and wilderness, TIGER 2025 AIANNH and roads. Least-cost downhill on 15–25 degree cells to road-connected private land. Capacity uses only reachable above-floor public cells. No R0 changes.",
    )
    disk = dict(
        free_before=plan["free_before"],
        free_after=guard(),
        peak_scratch_bytes=max(space(tmp), plan["peak_scratch_bytes"]),
        scratch_limit_bytes=LIMIT,
    )
    write(
        OUT,
        stamped(
            OUT.relative_to(old.ROOT).as_posix(), dict(shared, rows=measured, sites=sites, disk=disk)
        ),
    )
    write(
        DIR / "index.json", stamped("docs/snowrecon_us/base-usfs/index.json", dict(shared, rows=cards))
    )


if __name__ == "__main__":
    import tempfile

    if sys.argv[1:] != ["build"]:
        raise SystemExit("Specify build")
    with tempfile.TemporaryDirectory() as folder, rio.Env(GDAL_CACHEMAX=32 * 1024**2):
        tmp = Path(folder)
        scan(tmp)
        lidar(tmp)
        run_sites(tmp)
        publish(tmp)
