"""Budget-bounded MT/WY terrain search. A separate scratch directory for regional work."""

import sys, math, ctypes
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import numpy as np
import shapely as sh
from shapely.ops import transform
import rasterio as rio
from rasterio.warp import reproject, Resampling
from affine import Affine
from scipy.spatial import cKDTree
import snowrecon_inholdings70 as a
from snowrecon_inholdings70 import rb, read, save, edge, n
import snowrecon_search_gate2 as gate
import requests

W = edge.ROOT / ".west/g74region"
DOC = a.DOC.parent / "gate74"
OUT = a.OUT.parent / "snowrecon_us_gate74"
CAL = read(DOC / "calibration.json")


def init():
    a.W = W
    a.init()
    n.LIMIT = 2**31 - CAL["meter"]
    OUT.mkdir(exist_ok=True)
    (W / "dem").mkdir(exist_ok=True)
    (W / "windows").mkdir(exist_ok=True)
    assert CAL["ranking"][0]["result"] == "steep terrain review"


def download():
    def get(tile):
        rb.disk()
        file = W / "dem" / ("USGS_13_" + tile + ".tif")
        if file.exists():
            return
        url = edge.mt.AWS + tile + "/" + file.name
        with requests.head(url, timeout=35) as h:
            h.raise_for_status()
            size = int(h.headers["Content-Length"])
        print(tile, size, flush=True)
        tmp = file.with_suffix(".part")

        def piece(offset):
            rb.disk()
            end = min(offset + 12 * 2**20, size) - 1
            n.locked_reserve(end - offset + 1)
            with requests.get(
                url, headers={"Range": f"bytes={offset}-{end}"}, stream=True, timeout=90
            ) as resp:
                assert (
                    resp.status_code == 206
                    and resp.headers["Content-Range"] == f"bytes {offset}-{end}/{size}"
                )
                data = resp.content
                assert len(data) == end - offset + 1
                with tmp.open("r+b") as dst:
                    dst.seek(offset)
                    dst.write(data)

        tmp.touch()
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(piece, range(0, size, 12 * 2**20)))
        with rio.open(tmp) as src:
            assert src.tags(ns="IMAGE_STRUCTURE")["LAYOUT"] == "COG"
        tmp.replace(file)

    for tile in ["n45w111", "n45w108", "n45w110", "n48w114"]:
        get(tile)


def schedule():
    polygons = []
    nodes = []
    for st in a.STATES:
        d = read(a.OUT / (st + ".json"))
        area, halo = gate.search_hint(d, edge.xy)
        region = a.state(st)
        polygons.append(region)
        save(
            OUT / (st + "-hint.geojson"), sh.geometry.mapping(transform(edge.ll, area))
        )
        for i, j, k in d["nodes"]:
            f = d["fits"][k]
            if f["floor_m"] is not None:
                nodes.append((i * 2000, j * 2000, st, k))
        save(W / (st + ".region"), dict(region=region.wkb_hex, halo=halo.wkb_hex))
    save(W / "nodes", nodes)
    region = sh.union_all(polygons)
    jobs = {}
    for x in range(
        math.floor(region.bounds[0] / 12000), math.ceil(region.bounds[2] / 12000)
    ):
        for y in range(
            math.floor(region.bounds[1] / 12000), math.ceil(region.bounds[3] / 12000)
        ):
            box = sh.box(x * 12000, y * 12000, (x + 1) * 12000, (y + 1) * 12000)
            if not region.intersects(box):
                continue
            footprint = transform(edge.ll, box.buffer(3000).envelope)
            jobs[f"{x}_{y}"] = list(edge.terrain_files(footprint))
    save(W / "schedule", jobs)
    print("windows", len(jobs), flush=True)


def source(tile):
    name = "USGS_13_" + tile + ".tif"
    local = edge.mt.CACHE / "dem" / name
    return local if local.exists() else W / "dem" / name


def setup():
    global engine, tree, points, fits, regions
    rb.W = W
    engine = ctypes.CDLL(str(W / "scan.so"))
    engine.scan.argtypes = [
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_double,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    engine.upper74.argtypes = [
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_void_p,
    ]
    engine.scan.restype = engine.upper74.restype = None
    points = read(W / "nodes")
    tree = cKDTree([v[:2] for v in points])
    fits = {s: read(a.OUT / (s + ".json"))["fits"] for s in a.STATES}
    regions = {s: sh.from_wkb(read(W / (s + ".region"))["region"]) for s in a.STATES}
    for q in regions.values():
        sh.prepare(q)


def scan(job):
    key, tiles = job
    dest = W / "windows" / key
    if dest.exists():
        return
    x, y = map(int, key.split("_"))
    t = Affine(10, 0, x * 12000 - 3000, 0, -10, (y + 1) * 12000 + 3000)
    z = np.full((1800, 1800), np.nan, np.float32)
    for tile in tiles:
        src = source(tile)
        if not src.exists():
            continue
        rb.disk()
        with rio.open(src) as ds:
            reproject(
                rio.band(ds, 1),
                z,
                dst_crs=5070,
                dst_transform=t,
                dst_nodata=np.nan,
                resampling=Resampling.bilinear,
                init_dest_nodata=False,
            )
    core = z[300:-300, 300:-300]
    cells = int(np.isfinite(core).sum())
    if not cells:
        return
    if np.nanmax(z) - np.nanmin(z) < 150 / CAL["corridor"]["calibration"]["p90"]:
        save(dest, dict(cells=cells, counts=[0] * 3, paths=[]))
        return
    link = np.full(z.shape, -1, np.int32)
    sink = np.full_like(link, -1)
    counts = np.zeros(3, np.int32)
    cal = CAL["corridor"]["calibration"]
    engine.scan(
        z.ctypes.data,
        1800,
        1800,
        150 / cal["p90"],
        link.ctypes.data,
        sink.ctypes.data,
        counts.ctypes.data,
    )
    idx = np.flatnonzero(sink >= 0)
    sy, sx = np.divmod(sink.flat[idx], 1800)
    idx = idx[(sy >= 300) & (sy < 1500) & (sx >= 300) & (sx < 1500)]
    if len(idx):
        drops = z.flat[idx] - z.flat[sink.flat[idx]]
        idx = idx[np.argsort(-drops, kind="stable")]
    seen = set()
    selected = []
    peaks = np.empty(2)
    for i in idx:
        j = int(sink.flat[i])
        if j in seen:
            continue
        engine.upper74(z.ctypes.data, 1800, 1800, int(i), peaks.ctypes.data)
        if peaks[1] < 50:
            continue
        top = t * (int(i % 1800) + 0.5, int(i // 1800) + 0.5)
        bottom = t * (j % 1800 + 0.5, j // 1800 + 0.5)
        st = next((s for s, q in regions.items() if sh.contains_xy(q, *bottom)), None)
        if st is None:
            continue
        _, p = tree.query(top)
        nx, ny, s, f = points[p]
        floor = fits[s][f]
        if peaks[0] - floor["floor_m"] < 150:
            continue
        seen.add(j)
        line = gate.rt.follow(link.ravel(), int(i))
        drop = float(z.flat[i]) - float(z.flat[j])
        selected.append(
            dict(
                id=f"{key}.{j}",
                state=st,
                drop_m=drop,
                upper_m=float(peaks[1]),
                high_m=float(peaks[0]),
                top_m=float(z.flat[i]),
                bottom_m=float(z.flat[j]),
                node=[nx, ny, s, f],
                floor_m=floor["floor_m"],
                n=floor["n"],
                r2=floor["r2"],
                line=line,
            )
        )
    save(dest, dict(cells=cells, counts=counts.tolist(), paths=selected))
    if selected:
        print(key, len(idx), len(selected), selected[0]["drop_m"], flush=True)


def run():
    from multiprocessing import get_context

    jobs = read(W / "schedule")
    present = {k for v in jobs.values() for k in v if source(k).exists()}
    print("available", sorted(present), flush=True)
    tasks = [
        (k, v)
        for k, v in jobs.items()
        if set(v) & present and not (W / "windows" / k).exists()
    ]
    tasks.sort(key=lambda kv: -len(set(kv[1]) & present))
    print(len(tasks), flush=True)
    with get_context("spawn").Pool(4, initializer=setup) as pool:
        list(pool.imap_unordered(scan, tasks))


def suspended():
    near = {}
    for path in edge.ROOT.glob("data/snowrecon_us_rank_mt*/sites.json"):
        for k, r in read(path).items():
            f = r.get("fit")
            if (
                not f
                or gate.floor_status(f) != "floor_near_miss"
                or "MT-" not in k
                and "WY-" not in k
            ):
                continue
            near[k] = dict(
                source=str(path.relative_to(edge.ROOT)),
                lots=r["lots"],
                fit=dict(f, status="floor_near_miss"),
                getting_there_km=r.get("getting_there_km"),
                promote=False,
            )
    save(OUT / "floor_near_miss.json", near)
    print("historical near", len(near))
    save(
        OUT / "suspended.json",
        dict(
            regional={
                "549": "pending_regate (v20.74)",
                "554": "pending_regate (v20.74)",
            },
            per_site="unchanged",
            claims=[],
        ),
    )


def prior():
    from functools import lru_cache

    @lru_cache(None)
    def deck(name):
        d = read(edge.ROOT / name.split(":")[-1])
        return {
            v.get("snowrecon_id"): v.get("geometry")
            for v in (d["rows"] if isinstance(d, dict) else d)
        }

    geos = {}
    for r in read(edge.ROOT / "data/snowrecon_us_lidar_audit_mtwy.json")["rows"]:
        if r["lidar_check"].get("return_m") is None:
            continue
        p = deck(r["file"]).get(r["id"])
        if p:
            geos[r["id"]] = p
    geos.update(read(a.OUT / "footprints.json"))
    sg = read(a.DOC.parent / "sweetgrass/sweetgrass.json")
    geos[sg["card"]["snowrecon_id"]] = sg["card"]["geometry"]
    save(W / "measured", geos)
    print("measured", len(geos))


def features():
    import json, gzip

    tiles = sorted(
        {s for v in read(W / "schedule").values() for s in v if source(s).exists()}
    )
    paths = []
    cells = 0
    stages = np.zeros(3, np.int64)
    windows = []
    for f in sorted((W / "windows").iterdir()):
        d = read(f)
        paths.extend(d["paths"])
        cells += d["cells"]
        stages += d["counts"]
        windows.append(f.name)
    print("corridors", len(paths), flush=True)
    paths.sort(key=lambda v: (-v["drop_m"], -v["upper_m"], v["id"]))
    geo = read(W / "measured")
    tree = sh.STRtree([sh.make_valid(sh.geometry.shape(g)) for g in geo.values()])
    ranked = []
    counts = Counter()
    coverage = Counter()

    with gzip.GzipFile(
        filename=str(OUT / "paths.jsonl.gz"), mode="wb", mtime=0, compresslevel=4
    ) as gz:

        for j, r in enumerate(paths):
            x, y = map(int, r["id"].split(".")[0].split("_"))
            t = Affine(10, 0, x * 12000 - 3000, 0, -10, (y + 1) * 12000 + 3000)
            route = r.pop("line")
            points = gate.rt.coords(t, np.asarray(route), (1800, 1800))
            line = sh.LineString(points).simplify(0)
            ll = sh.transform(
                line, lambda xy: np.column_stack(edge.ll(xy[:, 0], xy[:, 1]))
            )
            counts[r["state"]] += 1
            hits = tree.query(ll, predicate="covered_by")
            r.update(gate.shortlist(r["drop_m"], CAL["corridor"]["calibration"]))
            if len(hits):
                r["prior"] = [list(geo)[i] for i in hits]
                coverage[r["state"]] += 1
            if not len(hits) and len(ranked) < 40:
                ranked.append(
                    dict(type="Feature", geometry=sh.geometry.mapping(ll), properties=r)
                )
            f = dict(r, line=route)
            gz.write(
                json.dumps(f, separators=(",", ":"), allow_nan=False).encode() + b"\n"
            )

    save(DOC / "corridors.geojson", dict(type="FeatureCollection", features=ranked))
    save(
        OUT / "coverage.json",
        dict(
            padded_origins=stages.tolist(),
            states=counts,
            cited=coverage,
            tiles=tiles,
            windows=windows,
            scheduled=len(read(W / "schedule")),
            unavailable=sorted(
                {s for v in read(W / "schedule").values() for s in v} - set(tiles)
            ),
            read_cells=cells,
        ),
    )
    print(counts, coverage, flush=True)


def lot_check(task):
    import json

    f = task
    st = f["properties"]["state"]
    line = sh.geometry.shape(f["geometry"])
    path = W / "checks" / f["properties"]["id"]
    if path.exists():
        return
    p = transform(edge.xy, line)
    api = a.post(
        st,
        geometry=json.dumps(
            dict(paths=[list(line.coords)], spatialReference=dict(wkid=4326)),
            separators=(",", ":"),
        ),
        geometryType="esriGeometryPolyline",
        inSR=4326,
        spatialRel="esriSpatialRelIntersects",
        returnIdsOnly="true",
    )
    ids = list(map(str, api["objectIds"] or []))
    table = {}
    for batch in a.chunks(ids, 70):
        for i, pid, kind, token, pub, g in a.getlots(st, batch):
            lot = edge.polygon(transform(edge.xy, sh.geometry.shape(g)))
            length = p.intersection(lot).length
            base = lot.covers(sh.Point(p.coords[-1]))
            reason = "candidate"
            if pub or (st == "MT" and kind not in ("Improved Property", "Vacant Land")):
                reason = "public or non-private class"
            elif not token:
                reason = "ownership unverified"
            elif not edge.valid_id(pid) or pid == "99999999999999999":
                reason = "no unique parcel ID"
            elif not base and length < p.length / 2:
                reason = "less than half and no base"
            table[i] = dict(
                pid=pid if edge.valid_id(pid) and pid != "99999999999999999" else None,
                length_m=length,
                share=length / p.length,
                base=base,
                reason=reason,
            )
            if reason == "candidate":
                table[i]["geometry"] = lot.wkb_hex
    save(path, dict(st=st, parcels=table, length_m=p.length))
    print(path.name, len(ids), Counter(v["reason"] for v in table.values()), flush=True)


def intersect():
    (W / "checks").mkdir(exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lot_check, read(DOC / "corridors.geojson")["features"]))


def neighbours():
    from unittest.mock import patch

    for st in a.STATES:
        geo = {}
        for f in (W / "checks").iterdir():
            d = read(f)
            if d["st"] == st:
                for i, r in d["parcels"].items():
                    if r["reason"] == "candidate":
                        geo[i] = dict(original=r["geometry"])
        save(W / (st + ".geo"), geo)
    for depth in range(3):
        if depth:
            layers()
        with patch.object(a, "seeds", lambda st: list(read(W / (st + ".geo")))):
            a.ring()


def layers():
    from unittest.mock import patch

    for st in a.STATES:
        geo = read(W / (st + ".geo"))
        for v in list(geo):
            for i, r in read(W / (st + ".work") / (v + ".ring")).items():
                if "shape" in r:
                    geo[i] = dict(original=r["shape"])
        inv = {}
        for i, d in geo.items():
            q = sh.from_wkb(d["original"])
            p, pad = a.private(st, q)
            d["private"] = p.wkb_hex
            inv[i] = dict(pad=pad)
            print(
                i,
                pad,
                q.distance(a.surfaces(st)[0].geometries[a.surfaces(st)[0].nearest(q)]),
                gate.site_fit(transform(edge.ll, q))["status"],
                flush=True,
            )
        save(W / (st + ".geo"), geo)
        save(W / (st + "-inventory.json"), inv)
        with patch.object(a, "OUT", W):
            for i in geo:
                a.layer_check((st, i))


def blocks():
    st = "MT"
    archive = edge.mt.CACHE / "bigbelt-seam/mt.zip"
    _, _, raw, cols = edge.pyogrio.raw.read(
        f"/vsizip/{archive}/PADUS4_0_StateMT.gdb",
        layer="PADUS4_0Fee_State_MT",
        columns=["Mang_Name"],
    )
    tree = sh.STRtree(sh.get_parts(sh.from_wkb(raw[np.isin(cols[0], ["USFS", "BLM"])])))
    graph = {}
    roots = set()
    for f in (W / "checks").iterdir():
        for i, r in read(f)["parcels"].items():
            if r["reason"] == "candidate":
                roots.add(i)
    parts = {}
    rings = {}
    for i in read(W / "MT.geo"):
        ring = read(W / "MT.work" / (i + ".ring"))
        for row in ring.values():
            row.pop("shape", None)
            row["boundary"] = row.pop("contact")
        d = a.land(st, i)
        p = parts[i] = sh.from_wkb(d["private"])
        gap = p.distance(tree.geometries[tree.nearest(p)])
        sma = []
        for f in W.glob("sma*.json"):
            v = read(f)
            if v["properties"]["ADMIN_AGENCY_CODE"] in ("USFS", "BLM"):
                g = sh.clip_by_rect(
                    sh.geometry.shape(v["geometry"]),
                    *transform(edge.ll, p).buffer(0.01).bounds,
                )
                if not g.is_empty:
                    sma.append(p.distance(transform(edge.xy, g)))
        eligible = gap <= 5 and sma and min(sma) <= 5 and a.m.permitted(d["sources"])
        if eligible:
            graph[i] = {k for k, r in ring.items() if r["reason"] == "same block"}
        rings[i] = dict(
            pid=ring[i]["pid"],
            sources=d["sources"],
            pad_gap_m=gap,
            sma_gap_m=min(sma, default=None),
            fit=gate.site_fit(transform(edge.ll, p)),
            neighbours=ring,
            reason=(
                "eligible"
                if eligible
                else (
                    "no dual federal edge within 5 m"
                    if a.m.permitted(d["sources"])
                    else "boundary review"
                )
            ),
        )
        print(
            i,
            gap,
            min(sma, default=None),
            rings[i]["reason"],
            rings[i]["fit"]["status"],
            flush=True,
        )
    save(OUT / "rings.json", rings)
    for k in graph:
        graph[k].intersection_update(graph)
    jobs = {}
    layouts = {}
    for group in gate.same_owner(
        graph, dict.fromkeys(graph, 1), roots.intersection(graph)
    ):
        ids = sorted(rings[i]["pid"] for i in group)
        key = edge.bid(st, ids)
        q = sh.union_all([parts[i] for i in group])
        geo = transform(edge.ll, q)
        f = gate.site_fit(geo)
        layouts[key] = dict(
            state=st, lots=ids, objects=group, fit=f, claim=False, promote=False
        )
        if q.geom_type != "Polygon":
            layouts[key].update(reason="disconnected after clip", pieces=len(q.geoms))
        elif f["status"] == "qualified":
            jobs[key] = n.row(key, geo)
        else:
            layouts[key].update(reason=f["status"])
    save(W / "layouts", layouts)
    save(W / "jobs", jobs)
    print("jobs", list(jobs), flush=True)


def publish():
    rb.disk()
    rings = read(OUT / "rings.json")
    rows = read(W / "layouts")
    shapes = {i: sh.from_wkb(a.land("MT", i)["private"]) for i in rings}
    for k, v in rows.items():
        shapes[k] = sh.union_all([shapes[i] for i in v["objects"]])
    items = [
        [k, None, None, sh.geometry.mapping(transform(edge.ll, p))]
        for k, p in shapes.items()
    ]
    data = n.access.build(
        a.Path.home() / ".cache/snowrecon/story/access", [("audit", items)]
    )
    for k, r in rings.items():
        r["getting_there_km"] = n.travel(data, k)
        for j, v in r["neighbours"].items():
            if v["reason"] == "same block":
                v["edge_review"] = (
                    rings[j]["reason"]
                    if j in rings
                    else "outside three-lot search depth"
                )
    save(OUT / "rings.json", rings)
    for k, r in rows.items():
        r["getting_there_km"] = n.travel(data, k)
        if (W / k / "result").exists():
            r.update(read(W / k / "result"))
            assert r["lidar"]["assessment"] == "fail"
            r.update(
                reason="failed shared gates",
                rule10="unresolved · failed terrain before clearance",
            )
    land = {}
    for f in read(DOC / "corridors.geojson")["features"]:
        v = f["properties"]
        k = v["id"]
        d = read(W / "checks" / k)
        assert d["st"] == "MT" and d["parcels"]
        line = transform(edge.xy, sh.geometry.shape(f["geometry"]))
        _, public = a.surfaces(d["st"])
        pad = a.clip(public, line)
        d.update(
            pad_public_m=line.intersection(pad).length,
            outside_pad_m=line.difference(pad).length,
        )
        ids = [i for i, p in d["parcels"].items() if p["reason"] == "candidate"]
        for p in d["parcels"].values():
            p.pop("geometry", None)
        if ids:
            d["reason"] = "private base"
            d["layouts"] = [
                key for key, row in rows.items() if set(row["objects"]) & set(ids)
            ]
            d["anchors"] = {i: rings[i]["reason"] for i in ids}
        elif d["outside_pad_m"] == 0:
            d["reason"] = "public_corridor (no private lot)"
        else:
            kinds = {
                kind
                for i, pid, kind, token, pub, g in a.getlots("MT", list(d["parcels"]))
            }
            assert kinds == {"Tribal Property"}
            d["reason"] = "tribal property (no private lot)"
        land[k] = d
    coverage = read(OUT / "coverage.json")
    log = list(map(int, (W / "disk").read_text().split()))
    total = int((W / "bytes").read_text()) + CAL["meter"]
    assert min(log) >= 5 * 2**30 and total <= 2**31
    save(
        OUT / "run.json",
        dict(
            free_bytes=log,
            bytes=total,
            calibration_bytes=CAL["meter"],
            parcel_sources=a.URL,
            sma=a.m.top.SMA,
            state=a.b.STATE,
        ),
    )
    save(OUT / "handoff.json", dict(claims=[], leads=[], promotions=[]))
    save(
        DOC / "results.json",
        dict(
            status="pending_regate (v20.74)",
            states=coverage["states"],
            origins=coverage["padded_origins"],
            cited=coverage["cited"],
            windows=len(coverage["windows"]),
            scheduled=coverage["scheduled"],
            no_10m_window=coverage["unavailable"],
            meter=total,
            minimum_free=min(log),
            land=land,
            layouts=rows,
            near=read(OUT / "floor_near_miss.json"),
            rings=rings,
        ),
    )
    print(Counter(d["reason"] for d in land.values()), total, min(log))


if __name__ == "__mp_main__":
    rb.W = a.b.W = a.e.WORK = W
    n.LIMIT = 2**31 - CAL["meter"]
if __name__ == "__main__":
    init()
    commands = {
        f.__name__: f
        for f in (
            download,
            schedule,
            run,
            suspended,
            prior,
            features,
            intersect,
            neighbours,
            layers,
            blocks,
            a.acquire,
            a.measure,
            publish,
        )
    }
    for cmd in sys.argv[1:]:
        commands[cmd]()
