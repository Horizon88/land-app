"""WY #217 delta only. No writes to the existing station set or sweep decisions."""

from collections import Counter, defaultdict
from unittest.mock import patch
import os, hashlib, json, math, re, shutil, zlib
import numpy as np
import shapely as sh
from shapely.ops import transform
from scipy.ndimage import binary_erosion
from pyproj import Geod
import snowrecon_wy_sweep as sweep
import snowrecon_nv_awdb as awdb
import snowrecon_idwy_newsites as grow
from snowrecon_wy_sweep import mt, us, swan, belt, WY, OUT

ROOT = OUT.parents[2]
DATA = ROOT / "data"
CELLS = (174, 190, 191, 206, 207)
REPORT = OUT / "rescreen/report.json"
SHARD = OUT / "rescreen.json"
FIELDS = "parcelnb"


def read(p):
    return json.loads(p.read_bytes())


def guard():
    free = shutil.disk_usage(ROOT).free
    if free <= 4 * 2**30 + 16 * 2**20:
        raise RuntimeError("Disk guard")
    return free


def cached(name, url):
    return (us.sl.CACHE / name).read_text()


def prior_inventory(i, cell, rows):
    # The published index omits some rejected routes, so check both sources.
    indexed = sum(v["zone"] == f"WY-{i}" for v in rows)
    if cell["routed"] or indexed:
        raise ValueError(f"Cell {i} needs a routed-row replay before publishing")
    return dict(
        previously_routed=cell["routed"],
        indexed_rows=indexed,
        crossing_status="not applicable: no prior routed rows",
    )


def audit():
    manual = read(DATA / "snowrecon_us_awdb_manual.json")
    impact = read(DATA / "snowrecon_us_awdb_impact.json")
    if (
        not manual["accepted"]
        or not awdb.accepted(manual["controls"])
        or not manual["manifest_sha256"] == impact["manifest_sha256"] == awdb.MANUAL_SHA256
    ):
        raise ValueError("Unaccepted station inputs")
    baseline = read(OUT / "report.json")
    index = read(OUT / "index.json")
    cells = {v["cell"]: v for v in baseline["cells"]}
    fits = {v["cell"]: v for v in read(OUT / "fits.json")["rows"]}
    result = {}
    for r in impact["other_r0_grids"]:
        i = r["cell"]
        if r["deck"] != "wy-sweep" or i not in CELLS:
            continue
        lat, lon = r["lat"], r["lon"]
        with patch.object(us.sl, "fetch", cached):
            old = us.floor(lat, lon)
            extra = awdb.nearby(lat, lon, manual["stations"])
            new = us.fitted(sorted(old["stations"] + [s["metric"] for s in extra], key=lambda s: s["id"]))
        if (
            awdb.compact(new) != r["after"]
            or awdb.compact(old) != r["before"]
            or fits[i]["floor_m"] != old["floor_m"]
        ):
            raise ValueError("Fit mismatch")
        result[i] = dict(
            cell=i,
            old_floor_m=old["floor_m"],
            new_floor_m=new["floor_m"],
            se_m=new["se_m"],
            stations=r["stations"],
            previously_masked=i not in baseline["unverified_cells"] and (OUT / f"masks/{i}.bin").exists(),
            **prior_inventory(i, cells[i], index["rows"]),
            mode="delta",
        )
    if tuple(result) != CELLS:
        raise ValueError("Cell list")
    return result


def area(mask, grid):
    geod = Geod(ellps="GRS80")

    def pixel(i):
        x, y = grid * (0, i)
        X, Y = grid * (1, i + 1)
        return abs(geod.polygon_area_perimeter([x, X, X, x], [y, y, Y, Y])[0])

    return math.fsum(pixel(i) * int(n) for i, n in enumerate(mask.sum(axis=1)) if n)


def masks(info):
    old = read(OUT / "report.json")
    cells = {r["cell"]: r for r in old["cells"]}
    land = sweep.state(WY)
    meta, _, geometry, fields = sweep.pad(WY, ["Own_Type"])
    project = belt.Transformer.from_crs(meta["crs"], 4326, always_xy=True).transform
    public = sh.STRtree(
        [transform(project, sh.from_wkb(g)) for g, k in zip(geometry, fields[0]) if k != "PVT"]
    )
    with sweep.fiona.open("zip://" + str(mt.CACHE / swan.TRIBES)) as src:
        tribes = sh.STRtree([sh.geometry.shape(f.geometry) for f in src.filter(bbox=land.bounds)])
    os.environ["SWEEP_IN_MEMORY"] = "1"
    fits = read(OUT / "fits.json")["rows"]
    by_tile = defaultdict(list)
    for i in CELLS:
        (tile,) = sweep.sources(fits[i])
        by_tile[tile].append(i)
    for tile, ids in by_tile.items():
        guard()
        path, digest, mem = sweep.tile(tile)
        try:
            if digest != old["dem"][tile]:
                raise ValueError("DEM mismatch")
            for i in ids:
                guard()
                r = info[i]
                fit = fits[i]
                if fit["cell"] != i:
                    raise ValueError("Bounds")
                b = sweep.bounds(fit)
                cell = sh.box(*b)
                arr, grid = sweep.merge([path], bounds=b)
                z = arr[0].astype(float)
                inside = sweep.raster([land.intersection(cell)], z.shape, grid)
                limit = us.CFG["minimum_vertical_m"]
                low = r["new_floor_m"] + limit
                high = r["old_floor_m"] + limit
                band = inside & (z >= low) & (z < high)
                blocked = np.zeros(z.shape, bool)
                for tree in (public, tribes):
                    blocked |= sweep.raster(tree.geometries[tree.query(cell)], z.shape, grid)
                query = band & ~binary_erosion(blocked, iterations=2)
                if not r["previously_masked"]:
                    raise ValueError("The pinned #217 masks are required")
                packed = (OUT / f"masks/{i}.bin").read_bytes()
                if (
                    hashlib.sha256(packed).hexdigest() != cells[i]["sha256"]
                    or list(grid)[:6] != cells[i]["affine"][:6]
                ):
                    raise ValueError("Original mask mismatch")
                prior = (
                    np.unpackbits(np.frombuffer(zlib.decompress(packed), dtype=np.uint8), count=query.size)
                    .reshape(query.shape)
                    .astype(bool)
                )
                query &= ~prior
                r.update(
                    lower_inclusive_m=low,
                    upper_exclusive_m=high,
                    band_pixels=int(band.sum()),
                    band_m2=area(band, grid),
                    outside_public_tribal_m2=area(band & ~blocked, grid),
                    query_pixels=int(query.sum()),
                    query_m2=area(query, grid),
                    mask_sha256=hashlib.sha256(np.packbits(query)).hexdigest(),
                    dem_tile=tile,
                    dem_sha256=digest,
                )
                print(i, r["band_m2"], r["outside_public_tribal_m2"], r["query_pixels"], flush=True)
                yield i, query, grid
        finally:
            if mem:
                mem.close()


def screened():
    ids = set()
    for cell in read(OUT / "report.json")["cells"]:
        data = read(WY.work / f"parcels-{cell['cell']}.json")
        if len(data["features"]) != cell["features"]:
            raise ValueError("Wrong #217 cache")
        for f in data["features"]:
            if set(f["properties"]) != set(WY.allow_fields.split(",")):
                raise ValueError("Cache fields")
            pid = f["properties"]["parcelnb"]
            if re.fullmatch("[0-9]{14}", pid or ""):
                ids.add(pid)
    return ids


def reserved():
    ids = set(sweep.existing(WY))
    for deck in ("mtidwy-assemblies", "idwy-assemblies-2", "idwy-assemblies-3", "idwy-newsites"):
        ids.update(read(OUT.parent / deck / "assemblies.json")["parcels"])
    return ids


def checked(feature):
    if set(feature["properties"]) != {FIELDS}:
        raise ValueError("Unexpected fields")
    pid = feature["properties"][FIELDS]
    if not re.fullmatch("[0-9]{14}", pid or ""):
        raise ValueError("Parcel ID")
    return pid, sh.geometry.shape(feature["geometry"])


def acquire(mask, grid, old, stats):
    fields = sorted(old)
    where = " AND ".join(
        "parcelnb NOT IN (" + ",".join(map(repr, fields[j : j + 450])) + ")"
        for j in range(0, len(fields), 450)
    )
    objects = set()
    stats["batch_counts"] = []
    stats["excluded_ids"] = len(fields)
    stats["excluded_ids_sha256"] = hashlib.sha256(where.encode()).hexdigest()
    stats["batch_sha256"] = []
    for batch in sweep.batches(mask, grid):
        guard()
        stats["batch_sha256"].append(hashlib.sha256(batch.encode()).hexdigest())
        params = dict(
            geometryType="esriGeometryPolygon", geometry=batch, inSR=4326, outSR=4326, where=where, f="json"
        )
        n = sweep.query(WY, dict(params, returnCountOnly="true"))["count"]
        stats["batch_counts"].append(n)
        if n:
            ids = sweep.query(WY, dict(params, returnIdsOnly="true"))["objectIds"]
            if len(set(ids)) != n:
                raise ValueError("Truncated IDs")
            objects.update(ids)
    print(stats["cell"], stats["batch_counts"], flush=True)
    polygons = sh.STRtree(
        [
            sh.make_valid(sh.geometry.shape(g))
            for g, _ in sweep.shapes(mask.astype("uint8"), mask=mask, transform=grid)
        ]
    )
    found = defaultdict(list)
    stats.update(records=len(objects), off_mask=0)
    for j in range(0, len(objects), 300):
        group = sorted(objects)[j : j + 300]
        page = sweep.query(
            WY,
            dict(
                f="geojson",
                objectIds=",".join(map(str, group)),
                outSR=4326,
                outFields=FIELDS,
                geometryPrecision=8,
            ),
        )
        if len(page["features"]) != len(group):
            raise ValueError("Truncated geometry")
        for f in page["features"]:
            pid, g = checked(f)
            if pid in old:
                raise ValueError("Duplicate #217 ID")
            if not polygons.query(g, predicate="intersects").size:
                stats["off_mask"] += 1
                continue
            found[pid].append(g)
    stats["band_parcels"] = len(found)
    return found


def private(g, public, tribal):
    if g.is_empty or g.geom_type != "Polygon" or not g.is_valid:
        return "fragmented"
    p = swan.project(g)
    if len(tribal.query(p, predicate="intersects")):
        return "tribal"
    if any(not p.touches(public.geometries[k]) for k in public.query(p, predicate="intersects")):
        return "public"
    return "private"


def screen(info):
    old = screened()
    prior = reserved()
    seen = set()
    pool = {}
    area = sh.box(-110.4, 44.04, -109.2, 45.0)
    tribal = sh.STRtree([g for _, g in belt.tiger(swan.TRIBES, area)])
    public, usfs = sweep.fee(WY)
    for i, mask, grid in masks(info):
        r = info[i]
        counts = Counter()
        r["evidence"] = []
        for pid, parts in acquire(mask, grid, old, r).items():
            if pid in seen or pid in prior or pid[:12] in prior:
                result = "prior"
            elif len(parts) != 1:
                result = "fragmented"
            else:
                result = private(parts[0], public, tribal)
            counts[result] += 1
            if result == "private":
                pool[pid] = (i, parts[0])
            proof = dict(
                parcelnb=pid,
                classification=result,
                types=[p.geom_type for p in parts],
                valid=[bool(p.is_valid) for p in parts],
                geometry_sha256=[hashlib.sha256(p.wkb).hexdigest() for p in parts],
            )
            if result == "public":
                p = swan.project(parts[0])
                proof["public_overlap_m2"] = float(
                    p.intersection(
                        sh.union_all(public.geometries[public.query(p, predicate="intersects")])
                    ).area
                )
            r["evidence"].append(proof)
            seen.add(pid)
        r["classification"] = dict(counts)
        print(i, counts, flush=True)
    return pool


def valid_group(group, polys, directed):
    cap = grow.prev.CAP if directed else grow.first.MAX_PARTS
    if not 1 <= len(group) <= cap or len(set(group)) != len(group):
        return False
    p = sh.union_all([polys[k] for k in group])
    return (
        p.geom_type == "Polygon"
        and p.is_valid
        and grow.first.connected(group, grow.first.connections(group, polys))
    )


def groups(ds, polys, roads):
    starts = [dict(id="GAP18-" + k, parcels=[k]) for k in sorted(polys)]
    edges = defaultdict(list)
    for link in grow.first.connections(sorted(polys), polys):
        a, b = link["left"], link["right"]
        edges[a].append(b)
        edges[b].append(a)
    net = dict(skipped={}, parts=polys, edges=edges)
    seen = set()
    for _, group, path, p in grow.extensions(ds, polys, net, starts, roads):
        if group not in seen and valid_group(group, polys, bool(path)):
            seen.add(group)
            yield group, p


def route(pool):
    if not pool:
        return []
    # Only the terrain calibration receives the manual additions. Historic
    # storm intervals still come from #217's cached GHCN series.
    stations = read(DATA / "snowrecon_us_awdb_manual.json")["stations"]
    measure, base = us.measure, us.floor

    def new_floor(lat, lon):
        extra = awdb.nearby(lat, lon, stations)
        return us.fitted(
            sorted(base(lat, lon)["stations"] + [s["metric"] for s in extra], key=lambda s: s["id"])
        )

    def calibrated(terrain, lat, lon):
        with patch.object(us, "floor", new_floor):
            return measure(terrain, lat, lon)

    public, forest = sweep.fee(WY)
    rows = []
    for i in CELLS:
        polys = {k: swan.project(g) for k, (cell, g) in pool.items() if cell == i}
        if not polys:
            continue
        guard()
        box = transform(mt.inverse, sh.box(*sh.total_bounds(list(polys.values())))).envelope
        counties = [
            (a["GEOID"], a["NAME"], p)
            for a, p in belt.tiger("tl_2025_us_county.zip", box)
            if a["STATEFP"] == "56"
        ]
        roads = sweep.roads(box, [code for code, _, _ in counties])
        with sweep.terrain(box, read(OUT / "report.json")["dem"]) as (ds, _), patch.object(
            us, "measure", calibrated
        ), patch.object(us.sl, "fetch", cached):
            for group, p in groups(ds, polys, roads):
                county = next(name for _, name, c in counties if c.covers(p.centroid))
                road = p.distance(roads.geometries[roads.nearest(p)])
                w = sweep.geometry_window(ds, [p])
                z = ds.read(1, window=w)
                samples = z[sweep.geometry_mask([p], z.shape, ds.window_transform(w), invert=True)]
                if not samples.size or not np.isfinite(samples).all():
                    raise ValueError("DEM void")
                drop = float(samples.max()) - float(samples.min())
                row = belt.measure(ds, p, group, f"WY-{i}", county, road, public, forest, drop)
                row.update(
                    area=county + ", WY",
                    winter_status="unknown",
                    snowrecon_id="WY-DELTA-" + "-".join(group),
                    geometry=transform(mt.inverse, p).__geo_interface__,
                    neighbors=swan.neighbors(list(polys.items()), group, p),
                )
                rows.append(row)
    return rows


def publish(info, pool, initial):
    rows = route(pool)
    sites = swan.pass_sites(rows)
    tiers = Counter(r["tier"] for r in rows)
    unchanged = [OUT / name for name in ("index.json", "report.json", "fits.json")]
    unchanged += [
        OUT.parent / name / "index.json"
        for name in (
            "wy-ranch",
            "mtidwy-assemblies",
            "idwy-assemblies-2",
            "idwy-assemblies-3",
            "idwy-newsites",
        )
    ]
    unchanged += [
        OUT.parent / "wyoming/screen.json",
        ROOT / "scripts/snowrecon_us_gates.json",
        ROOT / "scripts/snowrecon_us_gates.py",
    ]
    report = dict(
        cells=list(info.values()),
        reevaluated_rows=sum(c["previously_routed"] for c in info.values()),
        band_parcels=sum(info[i]["band_parcels"] for i in CELLS),
        eligible_parcels=len(pool),
        routed=len(rows),
        tiers={k: tiers[k] for k in ("pass", "discretion", "near", "unverified", "fail")},
        passes=tiers["pass"],
        distinct_pass_sites=len(sites),
        new_sites=len(sites),
        binding_gates=dict(Counter(r["binding_gate"] for r in rows if r["binding_gate"])),
        max_vertical_above_floor_m=max(
            (r["vert_above_snowline_m"] for r in rows if r["vert_above_snowline_m"] is not None),
            default=None,
        ),
        sources=dict(
            parcel_service=WY.source,
            fields=[FIELDS],
            pad_sha256=WY.digest,
            tribal_sha256=us.file_digest(mt.CACHE / swan.TRIBES),
            manual_manifest=awdb.MANUAL_SHA256,
        ),
        unchanged={p.relative_to(ROOT).as_posix(): us.file_digest(p) for p in unchanged},
        disk=dict(free_before_bytes=initial, free_before_publish_bytes=guard(), dem_scratch_bytes=0),
    )
    mt.save(SHARD, dict(rows=[r for r in rows if r["tier"] != "fail"], new_sites=len(sites)))
    mt.save(REPORT, sweep.stamped(REPORT.relative_to(ROOT).as_posix(), report))


def main():
    initial = guard()
    info = audit()
    pool = screen(info)
    publish(info, pool, initial)


if __name__ == "__main__":
    main()
