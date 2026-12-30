"""Sweet Grass section 8 and its four neighbours. No changes to R0."""

import hashlib, json, shutil, threading
from pathlib import Path
from http.server import ThreadingHTTPServer
import numpy as np
import rasterio as rio
from rasterio.features import geometry_mask
from affine import Affine
from shapely.ops import transform
import shapely as sh
import requests
import snowrecon_swan as swan
import snowrecon_winter_access as winter
import snowrecon_colorado as co
import snowrecon_lidar_audit_mtwy as audit
from snowrecon_lidar_audit_mtwy import route
from snowrecon_us_gates import ROOT

WORK = Path("/tmp/srsg")
ZONE = "crazy-south"
DECK = ROOT / "docs/snowrecon_us/colorado/montana-index.json"
BASE = next(r for r in route.read(DECK)["rows"] if r["snowrecon_id"] == "MT-510D28D0A6A517B8")
IDS = dict(
    base="40111708101010000",
    north="40111705101010000",
    west="40111707101010000",
    east="40111709101010000",
    south="40111717101010000",
)
GROUPS = [(k,) for k in IDS] + [
    ("base", "north"),
    ("base", "west"),
    ("base", "north", "west"),
    tuple(IDS),
]


def guard():
    if shutil.disk_usage(ROOT).free <= 5 * 2**30:
        raise RuntimeError("disk guard")


def lots():
    features = co.parcels(ZONE)
    by_id = {f["properties"]["PARCELID"]: f for f in features}
    return {k: transform(co.mt.project, sh.geometry.shape(by_id[i]["geometry"])) for k, i in IDS.items()}


def row(names, plots):
    p = sh.union_all([plots[k] for k in names])
    assert p.is_valid and p.geom_type == "Polygon"
    lon, lat = co.mt.inverse(p.centroid.x, p.centroid.y)
    return dict(
        snowrecon_id="-".join(names),
        geometry=sh.geometry.mapping(transform(co.mt.inverse, p)),
        lon=lon,
        lat=lat,
        rule="R0",
        floor_m=BASE["floor_m"],
    )


def acquire():
    guard()
    WORK.mkdir(exist_ok=True)
    audit.WORK = WORK
    audit.guard = guard
    r = row(tuple(IDS), lots())
    audit.metadata(r)
    with ThreadingHTTPServer(("127.0.0.1", 0), audit.Meter) as server, rio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        GDAL_HTTP_MULTIRANGE="YES",
        GDAL_HTTP_MAX_RETRY="0",
        GDAL_HTTP_MULTIPLEX="NO",
        GDAL_CACHEMAX=64000000,
    ):
        server.urls, server.sizes, server.failure = {}, {}, None
        threading.Thread(target=server.serve_forever, daemon=True).start()
        source, grid = audit.window(r, server)
        if not grid:
            raise RuntimeError(source.get("reason"))
        z, t = grid
        guard()
        np.savez(WORK / "grid.npz", z=z, t=tuple(t))
        route.save(WORK / "source.json", source)


PLSS = "https://gis.blm.gov/arcgis/rest/services/Cadastral/BLM_Natl_PLSS_CadNSDI/MapServer/2"


EXCHANGE = "https://www.fs.usda.gov/project/?project=56687"
EASEMENTS = {
    "state": "https://gisservice.mt.gov/arcgis/rest/services/msdi_cadastral_map_v1/MapServer/0",
    "mlr": "https://services3.arcgis.com/mtA9zsG1MSKLQNza/arcgis/rest/services/MLR_CE_Property_Boundaries_view/FeatureServer/0",
}


def easement_check(by_lot):
    """A zero envelope count rules out mapped intersections only. Stop on new evidence."""
    from datetime import datetime, timezone

    bounds = sh.union_all([sh.geometry.shape(lot["geometry"]) for lot in by_lot.values()]).bounds
    params = dict(
        geometry=",".join(map(str, bounds)),
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        spatialRel="esriSpatialRelIntersects",
        where="1=1",
        f="json",
        returnCountOnly="true",
        returnGeometry="false",
    )
    counts = {}
    for layer, url in EASEMENTS.items():
        result = requests.get(url + "/query", params=params, timeout=30)
        result.raise_for_status()
        count = result.json().get("count")
        if type(count) is not int or count != 0:
            raise ValueError(f"Recheck {layer} easement geometry before publication")
        counts[layer] = count
    return dict(bounds=bounds, counts=counts, checked_utc=int(datetime.now(timezone.utc).timestamp()))


def shared_private():
    # One grouped count only. Discard the grouping field in memory.
    where = (
        "PARCELID IN ("
        + ",".join("'" + v + "'" for v in IDS.values())
        + ") AND OwnerName IS NOT NULL AND PropType='Vacant Land'"
    )
    fields = json.dumps(
        [dict(statisticType="count", onStatisticField="PARCELID", outStatisticFieldName="lot_count")]
    )
    result = requests.get(
        co.DNRC + "/query",
        params=dict(
            where=where,
            f="json",
            returnGeometry="false",
            groupByFieldsForStatistics="OwnerName",
            outStatistics=fields,
        ),
        timeout=30,
    ).json()
    counts = [f["attributes"]["lot_count"] for f in result["features"]]
    assert sum(counts) == len(IDS) and not result.get("exceededTransferLimit")
    return counts == [len(IDS)]


def context():
    guard()
    p = sh.union_all(list(lots().values()))
    bounds = transform(co.mt.inverse, p.buffer(3300).envelope).bounds
    params = dict(
        geometry=",".join(map(str, bounds)),
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        outSR=4326,
        spatialRel="esriSpatialRelIntersects",
    )
    for name, url, where, fields in [
        ("sections", PLSS, "1=1", "FRSTDIVID,FRSTDIVNO"),
        ("roads_off", swan.ROADLESS, "1=1", "OBJECTID"),
        ("wild", swan.DESIGNATIONS, "Des_Tp='WA'", "OBJECTID"),
        ("context", co.DNRC, "1=1", "PARCELID"),
    ]:
        dest = WORK / (name + ".json")
        if dest.exists():
            continue

        def get(**kw):
            data = requests.get(
                url + "/query", params=dict(params, where=where, **kw), timeout=60
            ).json()
            if "error" in data:
                raise ValueError(name, data["error"]["code"])
            return data

        n = get(f="json", returnCountOnly="true")["count"]
        rows = []
        while len(rows) < n:
            page = get(
                f="geojson",
                outFields=fields,
                geometryPrecision=8,
                orderByFields="OBJECTID",
                resultOffset=len(rows),
                resultRecordCount=500,
            )["features"]
            assert page and all(set(f["properties"]) <= set(fields.split(",")) for f in page)
            rows.extend(page)
        assert len(rows) == n
        print(name, n, flush=True)
        route.save(dest, rows)
    winter.WORK = WORK / "winter"
    winter.WORK.mkdir(exist_ok=True)
    log, features = winter.source("MDT", transform(co.mt.inverse, p.buffer(30000).envelope).bounds)
    route.save(WORK / "mdt.json", dict(status=log["status"], lines=features))
    route.save(WORK / "common.json", shared_private())


def grid():
    with np.load(WORK / "grid.npz") as f:
        return f["z"], Affine(*f["t"])


def terrain():
    plots = eligible()
    whole = lots()
    roads = sh.STRtree(list(co.lines(ZONE)))
    z, t = grid()
    for names in GROUPS:
        guard()
        r = row(names, plots)
        key = r["snowrecon_id"]
        p = sh.union_all([plots[k] for k in names])
        legal = sh.union_all([whole[k] for k in names])
        r["road_m"] = legal.distance(roads.geometries[roads.nearest(legal)])
        x, y, X, Y = p.buffer(15).bounds
        a, b = map(int, ~t * (x, Y))
        c, d = map(int, ~t * (X, y))
        sub = z[b : d + 1, a : c + 1]
        grid_t = t * Affine.translation(a, b)
        m = geometry_mask([p], sub.shape, grid_t, invert=True)
        lo = int(np.where(m, sub, np.inf).argmin())
        hi = int(np.where(m, sub, -np.inf).argmax())
        info = audit.analyse(r, (sub, grid_t))
        info.update(
            low_m=float(sub.flat[lo]),
            high_m=float(sub.flat[hi]),
            tbar=route.chord(sub, p, grid_t, lo, hi),
            parcels=[IDS[k] for k in names],
            acres=legal.area / co.us.ACRE,
            clipped_m2=p.area,
            road_m=r["road_m"],
            floor_m=r["floor_m"],
            lon=r["lon"],
            lat=r["lat"],
        )
        print(
            key,
            info["status"],
            info["failed"],
            info["low_m"],
            info["high_m"],
            info["pct_35p"],
            info["steep_max_run_m"],
            info["return_m"],
            flush=True,
        )
        route.save(WORK / (key + ".clipped"), info)


def projected(g):
    return sh.make_valid(transform(co.mt.project, sh.geometry.shape(g)))


def land_evidence(plots):
    from collections import Counter

    features, lands = co.acquire((ZONE, BASE))
    land = [f for f in lands if f["properties"]["Own_Type"] != "PVT"]
    pad = sh.STRtree([projected(f["geometry"]) for f in land])
    federal = sh.union_all(
        [pad.geometries[j] for j, f in enumerate(land) if f["properties"]["Own_Name"] == "USFS"]
    )
    tribes = sh.STRtree(list(co.lines(ZONE, True)))
    sections = [
        (f["properties"]["FRSTDIVID"], projected(f["geometry"]))
        for f in route.read(WORK / "sections.json")
    ]
    roadless = sh.union_all([projected(f["geometry"]) for f in route.read(WORK / "roads_off.json")])
    wild = sh.union_all([projected(f["geometry"]) for f in route.read(WORK / "wild.json")])
    mdt = route.read(WORK / "mdt.json")
    maintained = sh.union_all([projected(g) for g in mdt["lines"]])
    out = {}
    with rio.open(co.grid(ZONE)) as ds:
        w, mask = co.relief(ds, ZONE, BASE)
        for names in GROUPS:
            p = sh.union_all([plots[k] for k in names])
            adjacent = {}
            for f in route.read(WORK / "context.json"):
                q = projected(f["geometry"])
                if not p.intersects(q) or q.intersection(federal).area <= q.area * 0.5:
                    continue
                length = p.boundary.intersection(q.boundary).length
                sid = next(sid for sid, g in sections if g.covers(q.representative_point()))
                adjacent[sid] = adjacent.get(sid, 0) + length
            prior = {}
            if len(names) == 1:
                stats = Counter()
                selected, _ = co.private(
                    ZONE,
                    ds,
                    [f for f in features if f["properties"]["PARCELID"] == IDS[names[0]]],
                    pad,
                    tribes,
                    w,
                    mask,
                    stats,
                )
                if not selected:
                    prior["reason"] = next(iter(stats))
                else:
                    t = co.west.terrain(ds, p, *co.point(ZONE))
                    prior = dict(
                        reason="published" if names[0] == "base" else "failed 10 m screen",
                        vertical_m=t["calibration"]["vert_above_floor_m"],
                        days=t["calibration"]["models"]["private_tracked"]["days_without_refill"],
                    )
            else:
                prior = dict(reason="above 200 ha assembly cap", area_ha=p.area / 10000)
            out["-".join(names)] = dict(
                original=prior,
                usfs_sections=adjacent,
                usfs_overlap_m2=p.intersection(federal).area,
                pad_limit_m2=co.mt.overlap_limit(p.area),
                wilderness_m2=p.intersection(wild).area,
                roadless_m2=p.intersection(roadless).area,
                roadless_distance_m=p.distance(roadless) if not roadless.is_empty else None,
                mdt_distance_m=p.distance(maintained) if not maintained.is_empty else None,
                tribal_intersection=bool(len(tribes.query(p, predicate="intersects"))),
            )
    return out


def verify_five():
    """Independent native 1 m -> 5 m cross-check. No effect on verdicts."""
    audit.WORK = WORK
    audit.guard = guard
    plots = lots()
    p = plots["north"].union(plots["west"])
    x, y, X, Y = p.buffer(20).bounds
    t = Affine(5, 0, np.floor(x / 5) * 5, 0, -5, np.ceil(Y / 5) * 5)
    z = np.full((int((Y - y) / 5) + 2, int((X - x) / 5) + 2), np.nan, np.float32)
    windows = []
    with ThreadingHTTPServer(("127.0.0.1", 0), audit.Meter) as server, rio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MULTIRANGE="YES", GDAL_HTTP_MAX_RETRY="0"
    ):
        server.urls, server.sizes, server.failure = {}, {}, None
        threading.Thread(target=server.serve_forever, daemon=True).start()
        for source in route.read(WORK / "source.json")["windows"]:
            url = source["url"]
            path = "/" + url.split("amazonaws.com/")[1]
            server.urls[path] = url
            with rio.open(f"/vsicurl/http://127.0.0.1:{server.server_port}" + path) as ds:
                assert ds.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") == "COG"
                box = sh.box(*audit.transform_bounds(32612, ds.crs, x, y, X, Y)).intersection(
                    sh.box(*ds.bounds)
                )
                if box.is_empty:
                    continue
                w = ds.window(*box.bounds).round_offsets().round_lengths()
                windows.append(dict(url=url, window=list(w.flatten())))
                data = ds.read(1, window=w, masked=True).filled(np.nan)
                dst = np.full_like(z, np.nan)
                audit.reproject(
                    data,
                    dst,
                    src_transform=ds.window_transform(w),
                    src_crs=ds.crs,
                    src_nodata=np.nan,
                    dst_transform=t,
                    dst_crs=32612,
                    dst_nodata=np.nan,
                    resampling=audit.Resampling.bilinear,
                )
                np.copyto(z, dst, where=np.isnan(z))
            if np.isfinite(z[geometry_mask([p.buffer(8)], z.shape, t, invert=True)]).all():
                break
    out = dict(windows=windows)
    angle = np.degrees(np.arctan(np.hypot(*np.gradient(z.astype(float), 5))))
    for key in ["north", "west"]:
        m = geometry_mask([plots[key]], z.shape, t, invert=True)
        assert np.isfinite(angle[m]).all()
        out[key] = dict(
            low_m=float(z[m].min()),
            high_m=float(z[m].max()),
            pct_at_least_35=float(100 * (angle[m] >= 35).mean()),
        )
        print(key, out[key], flush=True)
    route.save(WORK / "verify.json", out)


def geo(p):
    return sh.geometry.mapping(transform(co.mt.inverse, p))


def overlap(p, public):
    pieces = []
    for bit in sh.get_parts(p.intersection(public)):
        if bit.area <= 0:
            continue
        lo, hi = 0.0, max(np.ptp(p.bounds[::2]), np.ptp(p.bounds[1::2]))
        point = bit.representative_point()
        while hi - lo > 0.000001:
            mid = (lo + hi) / 2
            inner = bit.intersection(p.buffer(-mid, quad_segs=128))
            if inner.is_empty:
                hi = mid
            else:
                lo = mid
                point = inner.representative_point()
        pieces.append(
            dict(
                area_m2=bit.area,
                max_depth_m=lo,
                deepest_lonlat=co.mt.inverse(point.x, point.y),
                geometry=geo(bit),
                review=not bit.intersects(p.boundary)
                or bit.intersection(p.buffer(-5, quad_segs=128)).area > 0,
            )
        )
    return pieces


def public_land():
    return sh.union_all(
        [
            projected(f["geometry"])
            for f in co.mt.layer("co-" + ZONE, co.bounds(ZONE, 0.03), True)
            if f["properties"]["Own_Type"] != "PVT"
        ]
    )


def eligible():
    public = public_land()
    return {k: p.difference(public) for k, p in lots().items()}


def crossing(z, t, origin, base):
    """Best uninterrupted 15–25° descent that starts in the named lot and ends on section 8."""
    p = origin.union(base)

    def mask(q):
        return geometry_mask([q], z.shape, t, invert=True)

    a, b, length, grade = route.links(z, mask(p), p, t)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
    band = (slope >= 15) & (slope <= 25)
    ok = band.flat[a] & band.flat[b] & (abs(grade) >= 15) & (abs(grade) <= 25)
    low = np.where(grade[ok] > 0, a[ok], b[ok])
    high = np.where(grade[ok] > 0, b[ok], a[ok])
    inside = mask(base)
    top = mask(origin)
    # Reverse search seeded only at base cells. Prevent re-entry into the base on ascent.
    keep = ~(top.flat[low] & inside.flat[high])
    low, high, d = low[keep], high[keep], length[ok][keep]
    seeds = np.unique(low[inside.flat[low]])
    _, rank = np.unique(z.flat[seeds], return_inverse=True)
    graph = route.csr_matrix(
        (np.r_[d, rank * 6 * z.size], (np.r_[low, np.full(len(seeds), z.size)], np.r_[high, seeds])),
        shape=(z.size + 1, z.size + 1),
    )
    dist, parent = route.dijkstra(graph, indices=z.size, return_predecessors=True)
    nodes = np.flatnonzero(top.ravel() & np.isfinite(dist[:-1]) & (z.ravel() >= BASE["floor_m"]))
    if not len(nodes):
        return None
    start = min(nodes, key=lambda i: (z.flat[route.follow(parent, i)[-2]] - z.flat[i], dist[i]))
    return route.describe(route.follow(parent, start)[:-1], z, t, p, co.mt.inverse)


def exposure_grid(z, t):
    """D8 downslope links over the full window, independent of parcel boundaries."""
    ids = np.arange(z.size, dtype=np.int32).reshape(z.shape)
    down = ids.copy()
    best = np.zeros_like(z)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if not (dx or dy):
                continue
            grade = (z - np.roll(z, (-dy, -dx), (0, 1))) / np.hypot(dx, dy)
            take = grade > best
            down[take] = ids[take] + dy * z.shape[1] + dx
            best[take] = grade[take]
    down[[0, -1]] = ids[[0, -1]]
    down[:, [0, -1]] = ids[:, [0, -1]]
    steep = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a)))) > 35
    return down.ravel(), steep.ravel()


def exposure(line, z, t, links):
    from rasterio.features import shapes

    if not line:
        return None
    trace = projected(sh.LineString(line["polyline"]).__geo_interface__)
    hit = geometry_mask([trace], z.shape, t, invert=True, all_touched=True).ravel()
    down, steep = links
    dest = down.copy()
    dest[hit] = np.flatnonzero(hit)
    # Pointer doubling to the first return cell or a sink.
    for _ in range(int(np.ceil(np.log2(z.size)))):
        nxt = dest[dest]
        if np.array_equal(nxt, dest):
            break
        dest = nxt
    above = steep & ~hit & hit[dest]
    rise = z.ravel()[above] - z.ravel()[dest[above]]
    patches = [
        geo(sh.geometry.shape(g).simplify(1))
        for g, v in shapes(
            above.reshape(z.shape).astype("uint8"), mask=above.reshape(z.shape), transform=t
        )
    ]
    return dict(
        overhead=bool(above.any()),
        area_m2=int(above.sum()) * 9,
        max_rise_m=float(rise.max()) if rise.size else None,
        patches=patches,
    )


def routes():
    z, t = grid()
    plots = eligible()
    links = exposure_grid(z, t)
    for names in GROUPS:
        guard()
        key = "-".join(names)
        result = route.read(WORK / (key + ".clipped"))
        desc = {}
        if names in [("base", "north"), ("base", "west")]:
            line = crossing(z, t, plots[names[1]], plots["base"])
            print(key, line and line["vertical_m"], flush=True)
            desc = dict(descent=line, descent_exposure=exposure(line, z, t, links))
        desc["return_exposure"] = exposure(result["return_line"], z, t, links)
        route.save(WORK / (key + ".routes"), desc)


OUT = DECK.parent.parent / "sweetgrass" / "sweetgrass.json"


def review_card(rows, plots):
    """Add one review key without changing the audit or the pass census."""
    key = "base-north-west"
    r = rows[key]
    names = r["lots"]
    assert not r["boundary_review"] and set(r["failed"]) == {"steep"}
    assert all(g["pass"] for k, g in r["gates"].items() if k != "steep")
    assert route.read(WORK / "common.json") is True
    z, t = grid()
    clipped = eligible()
    p = sh.union_all([clipped[k] for k in names])
    inside = geometry_mask([p], z.shape, t, invert=True)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
    run, sustained = route.terrain.steep_runs(z, inside & (slope > 35), t.a)
    assert run == r["steep_max_run_m"] == rows["north"]["steep_max_run_m"]
    lines = {"cat": r["cat"], "return": r["return_line"], "west_descent": rows["base-west"]["descent"]}
    assert lines["return"]["polyline"] == rows["base-north"]["descent"]["polyline"]
    assert lines["return"]["polyline"][-1] == lines["cat"]["polyline"][0]

    def cell(point):
        x, y = ~t * co.mt.project(*point)
        return int(y) * z.shape[1] + int(x)

    # Independent loop to the return start. Keep the audit summit path unchanged.
    descent = lines["return"]["polyline"]
    edges = route.links(z, inside & ~sustained, p, t)
    nodes = route.ascent(edges, z, cell(descent[-1]), cell(descent[0]), 25)
    lines["loop_cat"] = route.describe(nodes, z, t, p, co.mt.inverse)
    hits = {}
    for label, line in lines.items():
        trace = projected(sh.LineString(line["polyline"]).__geo_interface__)
        assert p.covers(trace)
        cells = geometry_mask([trace], z.shape, t, invert=True, all_touched=True)
        hits[label] = int((cells & sustained).sum())
    print(hits, lines["loop_cat"]["length_m"], flush=True)
    assert not any(hits.values())
    r["loop_cat"] = lines["loop_cat"]
    whole = sh.union_all([plots[k] for k in names])
    pid = "+".join(sorted(r["parcels"]))
    uid = hashlib.sha256(("Sweet Grass:" + pid).encode()).hexdigest()[:16].upper()
    lon, lat = co.mt.inverse(whole.centroid.x, whole.centroid.y)
    return dict(
        snowrecon_id="MT-" + uid,
        area="Sweet Grass, MT",
        parcel=pid,
        lat=lat,
        lon=lon,
        m2=whole.area,
        geometry=geo(whole),
        parcel_shapes=[geo(plots[k]) for k in names],
        sweetGrass=key,
        tier="steep terrain review",
        sustained_cells_touched=hits,
        longest_lot="north",
        pct_25_35=float(100 * ((slope[inside] >= 25) & (slope[inside] < 35)).mean()),
        pct_ge35=float(100 * (slope[inside] >= 35).mean()),
    )


def publish():
    guard()
    plots = lots()
    land = land_evidence(plots)
    public = public_land()
    by_lot = {}
    for name, p in plots.items():
        parts = overlap(p, public)
        by_lot[name] = dict(
            parcel=IDS[name],
            geometry=geo(p),
            strips=parts,
            boundary_review=any(bit["review"] for bit in parts),
        )
    rows = {}
    for names in GROUPS:
        key = "-".join(names)
        data = route.read(WORK / (key + ".clipped"))
        data.update(route.read(WORK / (key + ".routes")), land=land[key], lots=names)
        data["boundary_review"] = any(by_lot[k]["boundary_review"] for k in names)
        data["steep_margin_m"] = route.terrain.SUSTAINED_M - data["steep_max_run_m"]
        if data["boundary_review"]:
            data["status"] = "boundary_review"
        assert not land[key]["tribal_intersection"]
        rows[key] = data
    surroundings = route.read(WORK / "context.json")
    assert all(any(f["properties"]["PARCELID"] == v for f in surroundings) for v in IDS.values())
    neighbors = [f["geometry"] for f in surroundings if f["properties"]["PARCELID"] not in IDS.values()]
    route.save(
        OUT,
        dict(
            card=review_card(rows, plots),
            base_id=BASE["snowrecon_id"],
            same_private=route.read(WORK / "common.json"),
            lots=by_lot,
            rows=rows,
            neighbors=dict(type="GeometryCollection", geometries=neighbors),
            verify_5m=route.read(WORK / "verify.json"),
            source=route.read(WORK / "source.json"),
            bytes_reserved=int((WORK / "bytes").read_text()),
            easement_check=easement_check(by_lot),
            winter_access="unknown",
            sale_status="unknown",
            sources=dict(
                exchange=EXCHANGE,
                easements=EASEMENTS,
                cadastral=co.DNRC,
                pad=co.west.PAD,
                plss=PLSS,
                roadless=swan.ROADLESS,
                wilderness=swan.DESIGNATIONS,
                roads="TIGER/Line 2025 S1100 S1200 S1400",
                winter=winter.LAYERS["MDT"][0],
                winter_status=route.read(WORK / "mdt.json")["status"],
            ),
        ),
    )


if __name__ == "__main__":
    import sys

    for stage in sys.argv[1:] or ["acquire", "context", "verify_five", "terrain", "routes", "publish"]:
        dict(
            acquire=acquire,
            context=context,
            verify_five=verify_five,
            terrain=terrain,
            routes=routes,
            publish=publish,
        )[stage]()
