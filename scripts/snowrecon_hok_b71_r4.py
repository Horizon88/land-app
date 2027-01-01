"""B71 survey. Only hashed parcel identities leave private scratch."""

import os

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/b71r4")
from snowrecon_hok_b71_r2 import *
import snowrecon_hok_b71_r3 as r3
import snowrecon_hok_b71_r4_scope as frozen
from rasterio.features import rasterize
from rasterio.transform import from_origin
from scipy.sparse.csgraph import connected_components
from scipy.sparse import coo_matrix
import multiprocessing as mp

C4 = "docs/snowrecon_hok_b71_r4_census.json"
OUT4 = "docs/snowrecon_hok_b71_r4.json"
CENTRES = read(CENSUS)["centres"]


def save(key, v):
    (T / key).write_bytes(pickle.dumps(v, protocol=5))


def load(key):
    return pickle.loads((T / key).read_bytes())


def circle():
    # Densified geodesic rims, with a one metre guard for polygon chords.
    angles = np.arange(3600) / 10
    return sh.union_all(
        [
            sh.Polygon(
                np.column_stack(
                    m.Geod(ellps="WGS84").fwd(
                        np.full_like(angles, x),
                        np.full_like(angles, y),
                        angles,
                        np.full_like(angles, 40001),
                    )[:2]
                )
            )
            for x, y in CENTRES.values()
        ]
    )


def vector(file, zone, suffix=".shp", code=None):
    import zipfile, pyogrio.raw

    with zipfile.ZipFile(file) as archive:
        names = [a for a in archive.namelist() if a.lower().endswith(suffix) and (not code or code in a)]
    assert names
    for name in names:
        raw = pyogrio.raw.read(f"/vsizip/{file.resolve()}/{name}", columns=[], bbox=zone.bounds)[2]
        arr = sh.from_wkb(raw)
        arr = arr[sh.intersects(zone, arr)]
        bad = ~sh.is_valid(arr)
        arr[bad] = sh.buffer(arr[bad], 0)
        yield from arr


def layers():
    assert prior.pins() == read(CENSUS)["sources"]
    zone = sh.box(*circle().bounds).buffer(0.06)
    sh.prepare(zone)
    A = m.few.b.japan.CACHE
    for k in ("hoan", "kokuyu", "A45", "private_plan", "agriculture", "farmland", "A09", "A29"):
        if (T / k).exists():
            continue
        if k in ("hoan", "kokuyu", "private_plan"):
            parts = prior.load_kind(A / "A13-15_01_GML.zip", k, zone, simplify=False, windowed=True)
        elif k in ("agriculture", "farmland"):
            parts = list(
                vector(A / "A12-15_01_GML.zip", zone, "05.shp" if k == "agriculture" else "06.shp")
            )
        else:
            parts = list(
                (vector if k == "A45" else prior.layer)(
                    prior.D / ("A45shp.zip" if k == "A45" else k + ".zip"),
                    zone,
                    code="SectionofUnit" if k == "A45" else None,
                )
            )
        # Divide very large polygons into non-overlapping spatial index pieces.
        small = []
        for g in parts:
            if sh.get_num_coordinates(g) < 1000:
                small.append(g)
                continue
            x, y, u, v = g.bounds
            for a in np.arange(math.floor(x * 20), math.ceil(u * 20)):
                for b in np.arange(math.floor(y * 20), math.ceil(v * 20)):
                    q = sh.clip_by_rect(g, a / 20, b / 20, (a + 1) / 20, (b + 1) / 20)
                    if not q.is_empty:
                        small.append(q if q.is_valid else q.buffer(0))
        save(k, small)
        print(k, len(small), flush=True)


REASONS = [
    "eligible",
    "道有林 hold",
    "hoan",
    "kokuyu",
    "A45",
    "building",
    "resort",
    "winter",
    "piste",
    "lift",
    "prior scope",
    "claimed",
    "洞爺湖町 snow hold",
]
WARN = ["private_plan", "agriculture", "farmland", "A09", "A29"]


def prepare():
    import hashlib

    c = read(CENSUS)
    zone = circle()
    sh.prepare(zone)
    refs, used = m.claims()
    banned = frozen.excluded()
    for code, t in c["towns"].items():
        if not t.get("whole") or (T / ("pool" + code)).exists():
            continue
        if not (T / ("whole-" + code)).exists():
            continue
        assert m.archive(code)[1]["sha256"] == t["sha256"]
        raw = load("whole-" + code)
        assert len(raw) == t["whole"]
        arr = np.asarray([g for g, p in raw])
        ix = np.where(sh.intersects(zone, arr))[0]
        gs = arr[ix]
        ids = [
            hashlib.sha256(w).hexdigest()
            for w in sh.to_wkb(sh.normalize(sh.transform(gs, lambda a: np.round(a, 6))), byte_order=1)
        ]
        assert len(set(ids)) == len(ids)
        if ids:
            assert ids[0] == m.few.c.digest(gs[0])
        flags = np.zeros(len(ids), np.uint8)
        if t["town"] in {n for _, n in m.few.b.japan.LISTED}:
            flags[:] = 1
        elif t["town"] == "洞爺湖町":
            flags[:] = 12
        else:
            for j, k in enumerate(ids):
                if k in banned:
                    flags[j] = 10
                elif k in used or m.few.bst.parcel_keys(t["town"], [raw[ix[j]][1]]) & refs:
                    flags[j] = 11
        edge = np.where(~sh.covers(zone, gs))[0]
        save("pool" + code, (gs, ids, flags, edge))
        print(code, len(ids), len(edge), flush=True)


def index(k):
    parts = load(k)
    sh.prepare(parts)
    return sh.STRtree(parts)


def hits(tree, gs, name):
    # Intersections must have area except for linear ski infrastructure.
    i, j = tree.query(gs)
    parts = tree.geometries.take(j)
    mask = sh.intersects(parts, gs[i])
    if name not in ("piste", "lift"):
        a, b = i[mask], j[mask]
        covered = sh.covers(tree.geometries[b], gs[a])
        ix = np.where(~covered)[0]
        covered[ix] = ~sh.touches(tree.geometries[b[ix]], gs[a[ix]])
        return np.unique(a[covered])
    return np.unique(i[mask])


def screen():
    for k in ("hoan", "kokuyu", "A45", "building", "resort", "winter", "piste", "lift"):
        if not (T / k).exists():
            break
        tree = index(k)
        for p in sorted(T.glob("pool0*")):
            code = p.name[4:]
            out = "stop" + code + k
            if (T / out).exists():
                continue
            gs, ids, flags, edge = load(p)
            if not len(gs):
                save(out, [])
                continue
            for prev in REASONS[2 : REASONS.index(k)]:
                flags[load("stop" + code + prev)] = REASONS.index(prev)
            ix = np.where(flags == 0)[0]
            save(out, ix[hits(tree, gs[ix], k)] if len(ix) else [])
        del tree
        print("screen", k, flush=True)


def osm_index():
    for k, v in load("osm").items():
        if k != "strip":
            save(k, v)


def town_data(code):
    gs, ids, flags, edge = load("pool" + code)
    for k in REASONS[2:10]:
        flags[load("stop" + code + k)] = REASONS.index(k)
    return gs, ids, flags, edge


def graph4():
    c = read(CENSUS)
    towns = {}
    labels = []
    hashes = []
    parts = []
    for code, t in c["towns"].items():
        if not t.get("whole"):
            continue
        gs, ids, flags, edge = town_data(code)
        ix = np.where(flags == 0)[0]
        towns[code] = dict(
            town=t["town"],
            whole=t["whole"],
            outside=t["whole"] - len(gs),
            edges=len(edge),
            counts=collections.Counter(REASONS[f] for f in flags),
        )
        labels.extend([code] * len(ix))
        hashes.extend(ids[i] for i in ix)
        parts.extend(gs[ix])
    assert not set(hashes).intersection(frozen.excluded())
    arr = np.asarray(parts)
    print("retained", len(arr), len(set(hashes)), flush=True)
    assert len(set(hashes)) == len(arr)
    a, b = sh.STRtree(arr).query(arr, predicate="intersects")
    keep = a < b
    a, b = a[keep], b[keep]
    print("pairs", len(a), flush=True)
    pairs = []
    overlaps = []
    for i in range(0, len(a), 20000):
        x = a[i : i + 20000]
        y = b[i : i + 20000]
        cut = sh.intersection(arr[x], arr[y])
        ok = sh.length(cut) > 0
        for j in np.where(sh.area(cut) > 0)[0]:
            g = local(cut[j])
            ok[j] = g.buffer(-2.5).is_empty
            overlaps.append([int(x[j]), int(y[j]), g.area, bool(ok[j])])
        pairs.extend(zip(x[ok].tolist(), y[ok].tolist()))
    x, y = zip(*pairs)
    n, block = connected_components(
        coo_matrix((np.ones(len(x)), (x, y)), shape=(len(arr),) * 2), directed=False
    )
    groups = [[] for i in range(n)]
    for i, j in enumerate(block):
        groups[j].append(i)
    print(n, "blocks", len(pairs), "edges", len(overlaps), "overlaps", flush=True)
    save("eligible", arr)
    save(
        "graph4",
        dict(towns=towns, labels=labels, ids=hashes, edges=pairs, overlaps=overlaps, groups=groups),
    )
    geoms = [sh.union_all(arr[row]) if len(row) > 1 else arr[row[0]] for row in groups]
    save("blocks", geoms)
    areas = sh.area(local(np.asarray(geoms)))
    print(
        ">=3ha",
        sum(areas >= 30000),
        sorted([(round(a / 1e4, 2), len(groups[i]), i) for i, a in enumerate(areas)], reverse=True)[:12],
        flush=True,
    )


def historical():
    c = read(CENSUS)
    earlier = tests(c)
    assert json.loads(json.dumps(earlier)) == read(OUT2)["controls"]
    ids = eligible(c)
    x = min(
        (x for x in read(OUT)["ledger"] if x["stage"] == "road"),
        key=lambda x: min(t["road"]["m"] for t in x["trials"] if "road" in t),
    )
    keys = [ids[i] for i in x["group"]]
    parts = {}
    for code in {c["lots"][k]["code"] for k in keys}:
        gs, hashes, _, _ = load("pool" + code)
        parts.update({k: gs[hashes.index(k)] for k in keys if k in hashes})
    site = sh.union_all([parts[k] for k in keys])
    assert m.r.gid(site) == x["id"]
    control = bounds(envelope(site))
    assert control["length"] >= 300 and control["gain"] >= 80 and control["relief"] >= 145
    r3.start()
    med = []
    for item in read(OUT2)["cards"]:
        g = sh.union_all([sh.geometry.shape(p) for p in item["members"]])
        q = m.belt.station_measurer(g, m.surface(g))(item["base"]["point"])
        assert q["median"] == 193.99702364375156
    for item in read(r3.OUT3)["cards"]:
        if "trial" not in item:
            continue
        g = sh.union_all([sh.geometry.shape(p) for p in item["members"]])
        q = r3.vote(g, dict(lines=[item["lift"]]))[0]
        assert (
            q["median"] == item["trial"]["median"]
            and q["base"]["mesh"]["G02-12"] == 91
            and q["status"] == "snow"
        )
        med.append(q["median"])
        print(item["id"][:8], q["median"], flush=True)
    assert len(med) == 7 and min(med) == 189.08493894308512 and max(med) == 210.3272144184482
    dump(
        T / "historical",
        dict(
            prescreen=c["controls"],
            road=earlier["nearest"],
            roadBounds=control,
            median=q["median"],
            snow91=med,
            prior193=193.99702364375156,
        ),
    )


def loss():
    # One first-stop label per 30 m cell centre. Keep intact parcels at the boundary.
    zone = local(circle())
    tiles = {}
    for key in CENTRES:
        grid, (x, y) = terrain(key)
        tf = from_origin(x - 15, y + 15, 30, 30)
        sample = grid[::3, ::3].astype(float)
        dy, dx = np.gradient(sample, 30)
        slope = np.degrees(np.arctan(np.hypot(dx, dy)))
        tiles[key] = (tf, np.zeros(slope.shape, dtype="uint8"), (slope >= 15) & (slope <= 35))
    for p in sorted(T.glob("pool0*")):
        gs, ids, flags, edge = town_data(p.name[4:])
        if not len(gs):
            continue
        arr = local(gs)
        for name, (tf, mask, steep) in tiles.items():
            ix = np.where(sh.intersects(sh.box(*rasterio.transform.array_bounds(*mask.shape, tf)), arr))[
                0
            ]
            if len(ix):
                rasterize([(arr[j], int(flags[j]) + 1) for j in ix], out=mask, transform=tf)
        print(p.name, flush=True)
    total = collections.Counter()
    taken = None
    for name, (tf, mask, steep) in tiles.items():
        box = sh.box(*rasterio.transform.array_bounds(*mask.shape, tf))
        keep = zone.intersection(box)
        if taken is not None:
            keep = keep.difference(taken)
        taken = box if taken is None else taken.union(box)
        valid = rasterize([keep], out_shape=mask.shape, transform=tf).astype(bool)
        count = np.bincount(mask[steep & valid])
        for j, v in enumerate(count):
            total[REASONS[j - 1] if j else "outside verified lot coverage"] += int(v)
    dump(T / "loss", total)


@lru_cache(None)
def dp():
    import ctypes, subprocess

    so = T / "bound.so"
    subprocess.run(
        [
            "c++",
            "-O3",
            "-std=c++17",
            "-shared",
            "-fPIC",
            str(Path(__file__).with_suffix(".cpp")),
            "-o",
            str(so),
        ],
        check=True,
    )
    f = ctypes.CDLL(str(so)).bound
    f.argtypes = [ctypes.c_int] * 2 + [ctypes.c_void_p] * 3
    return f


def grid4(g, centre):
    w, s, e, n = g.bounds
    grid, (x, y) = terrain(centre)
    i, j = int((w - x) // 10) - 5, int((y - n) // 10) - 5
    a, b = int((e - x) // 10) + 6, int((y - s) // 10) + 6
    tf = from_origin(x + 10 * i - 5, y - 10 * j + 5, 10, 10)
    if i >= 0 and j >= 0 and a <= grid.shape[1] and b <= grid.shape[0]:
        z = grid[j:b, i:a].astype(float)
    else:
        from rasterio.warp import reproject, Resampling

        z = np.empty((b - j, a - i))
        source = np.block([[dsm(u, v)[0] for u in (140, 141, 142)] for v in (43, 42)])
        reproject(
            source,
            z,
            src_crs=4326,
            src_transform=dsm(140, 43)[1],
            dst_crs=32654,
            dst_transform=tf,
            dst_nodata=np.nan,
            resampling=Resampling.bilinear,
        )
    return z, tf


def coarse(g, centre):
    z, tf = grid4(g, centre)
    whole = rasterize([g], out_shape=z.shape, transform=tf).astype(bool)
    perimeter = rasterize([g.boundary], out_shape=z.shape, transform=tf, all_touched=True).astype(bool)
    valid = np.ascontiguousarray(whole & ~perimeter & np.isfinite(z))
    assert not (valid[[0, -1], :].any() or valid[:, [0, -1]].any())
    nxt = np.full(z.shape, -1, np.int32)
    j = dp()(z.shape[1], z.shape[0], z.ctypes.data, valid.ctypes.data, nxt.ctypes.data)
    path = []
    while j >= 0:
        row, col = divmod(j, z.shape[1])
        path.append([*tf * (col + 0.5, row + 0.5), z[row, col]])
        j = int(nxt.flat[j])
    drop = path[-1][2] - path[0][2] if path else 0
    grade = math.degrees(math.atan(drop / sh.LineString(path).length)) if drop else None
    halo = rasterize([g.buffer(18)], out_shape=z.shape, transform=tf, all_touched=True).astype(bool)
    span = np.nanmax(z[halo]) - np.nanmin(z[halo])
    inner = g.buffer(-10)
    length = (
        max((math.hypot(e - w, n - s) for w, s, e, n in sh.bounds(sh.get_parts(inner))), default=0)
        if not inner.is_empty
        else 0
    )
    lift = None
    if length >= 300:
        sh.prepare(inner)
        pts = m.free.lift.lattice(inner)
        cols, rows = ~tf * tuple(pts.T)
        zz = map_coordinates(z, [rows - 0.5, cols - 0.5], order=1, mode="nearest")
        i, j = np.where(zz[None, :] - zz[:, None] >= 80)
        gain = zz[j] - zz[i]
        dist = np.linalg.norm(pts[j] - pts[i], axis=1)
        angle = np.degrees(np.arctan(gain / dist))
        ix = np.where((dist >= 300) & (dist <= 1200) & (angle >= 8) & (angle <= 27))[0]
        sh.prepare(inner)
        for k in ix[np.argsort(-gain[ix])]:
            line = sh.LineString([pts[i[k]], pts[j[k]]])
            if inner.covers(line) and g.boundary.distance(line) >= 10 - 1e-7:
                lift = dict(length=dist[k], gain=gain[k], grade=angle[k], line=list(line.coords))
                break
    return dict(
        relief=span,
        drop=drop,
        grade=grade,
        path=path,
        lift=lift,
        diagonal=length,
        ceiling=min(1200, length) * math.tan(math.radians(27)),
    )


def tilekeys(g):
    # Include the gradient halo, not the empty corners of the bounding box.
    keys = old.dem_keys(g)
    shell = g.buffer(0.0004)
    sh.prepare(shell)
    out = []
    for k in keys:
        _, x, y = map(int, k.split("/"))
        w = 360 * x / 131072 - 180
        n, s = [math.degrees(math.atan(math.sinh(math.pi * (1 - a / 65536)))) for a in (y, y + 1)]
        if shell.intersects(sh.box(w, s, w + 360 / 131072, n)):
            out.append(k)
    return out


def bounds4():
    blocks = load("blocks")
    areas = sh.area(local(np.asarray(blocks)))
    out = {}
    for i in np.where(areas >= 30000)[0]:
        progress = T / f"progress{i}"
        if progress.exists():
            out[int(i)] = read(progress)
            continue
        print(i, flush=True)
        g = blocks[i]
        km = m.belt.distances(g)
        key = min(km, key=km.get)
        site = local(g)
        if not site.is_valid:
            site = site.buffer(0)
        row = coarse(site, key)
        p = site.representative_point()
        z, tf = grid4(site, key)
        u, v = ~tf * (p.x, p.y)
        row.update(km=km, keys=tilekeys(g), area=areas[i], base=list(p.coords[0]), z=z[int(v), int(u)])
        dump(progress, row)
        out[int(i)] = row
        if len(out) % 100 == 0:
            print(len(out), flush=True)
    dump(T / "coarse", out)
    dump(T / "triples", list(out.values()))
    r3.h.views()
    dump(T / "rank4", dict(zip(out, read(T / "ranked"))))


def order4(x):
    return (
        x["band"],
        -x["drop"],
        not (15 <= (x["grade"] or 0) <= 25),
        not x["view"]["clear"],
        -max(v for v in x["view"]["margins"].values() if v is not None),
        -x["area"],
    )


def census4():
    data = load("graph4")
    rows = read(T / "rank4")
    before = read(T / "coarse")
    areas = sh.area(local(np.asarray(load("blocks"))))
    keys = set()
    for i, group in enumerate(data["groups"]):
        k = str(i)
        a = areas[i]
        band = "<3" if a < 30000 else "3–10" if a < 100000 else "10–100" if a < 1000000 else "≥100"
        x = rows.setdefault(k, dict(area=a))
        towns = sorted({data["labels"][j] for j in group})
        x.update(towns=towns, size=band)
        for code in towns:
            counts = data["towns"][code].setdefault("blocks", {})
            counts[band] = counts.get(band, 0) + 1
        if a < 30000:
            x.update(stop="area", margin=30000 - a)
        else:
            x["km"] = before[k]["km"]
            x["band"] = int(min(x["km"].values()) // 10) * 10
            if x["diagonal"] < 300:
                x.update(stop="inset diagonal", margin=300 - x["diagonal"])
            else:
                keys.update(x["keys"])
    queue = sorted([i for i, x in rows.items() if "stop" not in x], key=lambda i: order4(rows[i]))
    cached = [k for k in sorted(keys) if r3.location(k).exists()]
    census = dict(
        data,
        rows=rows,
        queue=queue,
        cached=cached,
        projected=len(keys),
        loss30m=read(T / "loss"),
        controls=read(T / "historical"),
        prior=dict(lines=9408, reason="no eligible cover; terrain not fetched"),
    )
    assert len(data["towns"]) == 37 and not set(data["ids"]) & frozen.excluded()
    print(len(queue), len(keys), len(cached), queue[:12])
    dump(C4, m.inp.stamped(C4, census))


if __name__ == "__main__":
    import sys

    stages = [
        parse,
        m.osm_layers,
        osm,
        raster,
        prepare,
        osm_index,
        layers,
        screen,
        graph4,
        historical,
        loss,
        bounds4,
        census4,
    ]
    {f.__name__: f for f in stages}[sys.argv[1]]()
