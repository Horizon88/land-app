"""Offline OSM base zone and geometry inputs."""

import os

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/b71r2")
from snowrecon_hok_b71 import *
import snowrecon_hok_b71 as first
import snowrecon_hok_b71_measure as old
import snowrecon_hok_b71_r2_scope as scope
import snowrecon_otaru_r142 as prior

CLASSES = "motorway trunk primary secondary tertiary motorway_link trunk_link primary_link secondary_link tertiary_link unclassified residential living_street road service track".split()
OUT2 = "docs/snowrecon_hok_b71_r2.json"


def isolation(c):
    frozen = read(scope.FILE)
    assert m.digest(ex.PATH) == frozen["frozen"]
    ids = eligible(c)
    assert len(ids) == 92763
    shared = {k: v for k, v in frozen["lots"].items() if k in c["lots"] and not c["lots"][k]["stop"]}
    assert not set(ids).intersection(read(ex.PATH)["lots"])
    assert all(v == ["contacts"] for v in shared.values())
    return shared


def parse():
    import multiprocessing

    c = read(CENSUS)
    print(isolation(c), flush=True)
    with multiprocessing.get_context("fork").Pool(4) as pool:
        pool.map(m.parse, [k for k, t in c["towns"].items() if t.get("whole")], 1)


def osm():
    import osmium

    assert m.digest(prior.OSM) == read(CENSUS)["sources"]["hokkaido.pbf"]["sha256"]
    roads = []
    for w in (
        osmium.FileProcessor(prior.OSM)
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(osmium.filter.KeyFilter("highway"))
    ):
        kind = w.tags.get("highway")
        if kind not in CLASSES or len(w.nodes) < 2:
            continue
        if not (139.9 < w.nodes[0].lon < 143 and 42.1 < w.nodes[0].lat < 44.1):
            continue
        roads.append((sh.LineString([(p.lon, p.lat) for p in w.nodes]), kind, w.id))
    print(len(roads))
    (T / "roads").write_bytes(pickle.dumps(roads))


def local(g):
    return core.to_metres(g, 32654)


def geo(g):
    return core.from_metres(g, 32654)


@lru_cache(1)
def roads():
    lines, kinds, ways = zip(*pickle.loads((T / "roads").read_bytes()))
    return sh.STRtree(local(np.asarray(lines))), kinds, ways


def osm_info(pt):
    tree, kinds, ways = roads()
    i = tree.nearest(pt)
    line = tree.geometries[i]
    return dict(
        m=pt.distance(line),
        kind=kinds[i],
        way=ways[i],
        point=list(geo(sh.ops.nearest_points(pt, line)[1]).coords[0]),
    )


def tests(c):
    assert first.controls() == c["controls"]
    m.rdcl_file = old.rd
    d = read(OUT)
    v = min(
        (t["road"]["m"], t["point"]) for x in d["ledger"] for t in x.get("trials", []) if "road" in t
    )
    assert v[0] == old.reach(tuple(v[1]))["m"] == 1987.3910462802137
    info = {}
    for k, q in m.controls().items():
        if k.startswith(("0dbbaa", "f7d373")):
            x = osm_info(local(sh.Point(q["point"])))
            print(k[:12], x, flush=True)
            assert x["m"] <= 1300
            info[k] = dict(base=q["point"], osm=x)
    assert len(info) == 2
    return dict(buffer=info, nearest=v, overlap=isolation(c))


def zone():
    c = read(CENSUS)
    control = tests(c)
    tree = roads()[0]
    keys = [k for k, x in c["cells"].items() if x["belt"]]
    cells = local(np.array([m.opp.snow.mesh_cell(k) for k in keys]))
    (_, j), dist = tree.query_nearest(cells, return_distance=True, all_matches=False)
    muni = m.municipalities()
    names = [(k, v["town"]) for k, v in c["towns"].items()]
    borders = sh.STRtree(local(np.array([muni[k] for k in names])))
    centres = local(sh.points(list(c["centres"].values())))
    zones = {}
    areas = collections.Counter()
    for ix, (key, g, i, r) in enumerate(zip(keys, cells, j, dist)):
        band = int(min(sh.distance(centres, g.centroid)) // 10000)
        item = zones[key] = dict(band=band, m=float(r))
        if r > 1300:
            item["reason"] = "no mapped road within 1,300 m"
            continue
        x, y, u, v = g.bounds
        xy = np.stack(
            np.meshgrid(
                np.arange(math.ceil(x / 120) * 120, u, 120), np.arange(math.ceil(y / 120) * 120, v, 120)
            ),
            axis=-1,
        ).reshape(-1, 2)
        pts = sh.points(xy)
        pts = pts[sh.covers(g, pts)]
        (_, jj), dd = tree.query_nearest(pts, return_distance=True, all_matches=False)
        inside = pts[dd <= 1300]
        item["samples"] = len(pts)
        item["inside"] = len(inside)
        item["ha"] = g.area / 1e4 * len(inside) / len(pts)
        if not len(inside):
            inside = np.array([sh.ops.nearest_points(g, tree.geometries[i])[0]])
        else:
            a, b = borders.query(inside, predicate="within")
            for code, n in collections.Counter(names[k][0] for k in b).items():
                areas[code] += g.area / 1e4 * n / len(pts)
        item["bases"] = sh.get_coordinates(inside).tolist()
        if ix % 500 == 0:
            print(ix, flush=True)
    print(
        len(keys),
        sum(len(x.get("bases", [])) for x in zones.values()),
        sum("bases" in x for x in zones.values()),
    )
    dump(T / "zone", dict(control=control, cells=zones, ha=areas))


def lots():
    c = read(CENSUS)
    ids = eligible(c)
    extra = isolation(c)
    geoms = {}
    index = roads()[0]
    counts = collections.Counter()
    info = {}
    for code, t in c["towns"].items():
        if not t.get("whole"):
            continue
        p = T / ("whole-" + code)
        assert p.exists(), p
        assert m.archive(code)[1]["sha256"] == t["sha256"]
        raw = pickle.loads(p.read_bytes())
        assert len(raw) == t["whole"]
        subset = {m.few.c.digest(a): a for a, b in raw}
        relevant = [k for k in ids if c["lots"][k]["code"] == code]
        geoms.update({k: subset[k] for k in subset if k in c["lots"]})
        if not relevant:
            continue
        gs = local(np.array([subset[k] for k in relevant]))
        (_, j), dd = index.query_nearest(gs, return_distance=True, all_matches=False)
        lon, lat = sh.get_coordinates(sh.centroid(np.array([subset[k] for k in relevant]))).T
        dist = np.min(
            [
                m.Geod(ellps="WGS84").inv(lon, lat, np.full_like(lon, x), np.full_like(lat, y))[2]
                for x, y in c["centres"].values()
            ],
            axis=0,
        )
        for k, r, km in zip(relevant, dd, dist):
            status = (
                "contact hold"
                if k in extra
                else "no mapped road within 1,300 m" if r > 1300 else "buffer"
            )
            counts[f"{code}/{int(km//10000)}/{status}"] += 1
            info[k] = [float(r), int(km // 10000)]
        print(code, len(relevant), flush=True)
    assert len(info) == len(ids)
    (T / "geoms").write_bytes(pickle.dumps(geoms))
    dump(T / "lots", dict(counts=counts, distances=[info[k] for k in ids]))


def raster():
    from rasterio.warp import reproject, Resampling

    source = np.block([[dsm(i, j)[0] for i in [140, 141, 142]] for j in [43, 42]])
    transform = dsm(140, 43)[1]
    for name, (lon, lat) in read(CENSUS)["centres"].items():
        x, y = core.transformer(4326, 32654)(lon, lat)
        x, y = round(x / 120) * 120 - 43200, round(y / 120) * 120 + 43200
        grid = np.lib.format.open_memmap(
            T / (name + ".npy"), mode="w+", shape=(8641, 8641), dtype="float32"
        )
        reproject(
            source,
            grid,
            src_crs=4326,
            src_transform=transform,
            dst_crs=32654,
            dst_transform=rasterio.transform.from_origin(x - 5, y + 5, 10, 10),
            dst_nodata=np.nan,
            resampling=Resampling.bilinear,
        )
        dump(T / name, [x, y])
        del grid


def population():
    c = read(CENSUS)
    ids = eligible(c)
    isolation(c)
    dist = read(T / "lots")["distances"]
    outside = {j for j, (r, b) in enumerate(dist) if r > 1300}

    def sub(nodes):
        import tempfile

        sub = dict(
            c,
            edges=[
                sorted(nodes.intersection(e)) if i in nodes else [] for i, e in enumerate(c["edges"])
            ],
        )
        with tempfile.TemporaryDirectory(dir=T) as wd:
            sub["counts"] = compile_sets(sub, wd, 10000)
        reconcile(sub, {k: v for k, v in c["aliases"].items() if set(map(int, k.split(","))) <= nodes})
        # Isolated vertices not in the induced graph still contribute singletons.
        summary = collections.Counter()
        for k, n in sub["counts"].items():
            code, size, reason = k.split("/")
            if size != "1":
                summary[reason] += n
        for i in nodes:
            row = c["lots"][ids[i]]
            if row["area"] >= 30000 and bounds(row["z"])["length"] >= 300:
                summary["queue" if bounds(row["z"])["relief"] >= 145 else "unresolved"] += 1
        return summary

    no = sub(outside)
    no["incomplete"] = sum(
        set(x["group"]) <= outside for x in read(OUT)["ledger"] if x["stage"] == "void"
    )
    print(no, flush=True)
    dump(T / "defer", no)


def setup():
    old.d = read(CENSUS)
    old.ids = eligible(old.d)
    pp = pickle.loads((T / "geoms").read_bytes())
    old.g = np.asarray([pp[k] for k in old.ids])
    m.native = old.native
    m.rdcl_file = old.rd
    m.lidar.load = m.load
    return pp


def repeat(x):
    row = x["group"]
    site = old.shape(row)
    assert m.r.gid(site) == x["id"]
    y = old.measure(row)
    assert y["stage"] == x["stage"]
    assert x["profiled"] == y["profiled"]
    if "trials" in x:
        assert [(v["point"], v["median"], v["p25"], v["votes"]) for v in x["trials"]] == [
            (v["point"], v["median"], v["p25"], v["votes"]) for v in y["trials"]
        ]
    else:
        assert y["reason"] == x["reason"] and y["margin"] == x["margin"]
    return x["id"]


def replay():
    import multiprocessing

    setup()
    old.batch.compile_solver()
    old.snow_values()
    result = {}
    todo = []
    for x in read(OUT)["ledger"]:
        if x["stage"] == "void":
            continue
        ds = [osm_info(local(sh.Point(t["point"])))["m"] for t in x.get("trials", [])]
        result[x["id"]] = min(ds, default=None)
        if not ds or min(ds) <= 1300:
            todo.append(x)
    print(len(todo), "replay", flush=True)
    with multiprocessing.get_context("fork").Pool(4) as workers:
        for j, k in enumerate(workers.imap(repeat, todo)):
            if j % 10 == 0:
                print(j, k[:10], flush=True)
    dump(T / "replay", result)


@lru_cache(None)
def engine():
    import ctypes, subprocess

    lib = T / "lines.so"
    subprocess.run(
        [
            "c++",
            "-O3",
            "-std=c++17",
            "-fPIC",
            "-shared",
            str(Path(__file__).with_suffix(".cpp")),
            "-o",
            str(lib),
        ],
        check=True,
    )
    f = ctypes.CDLL(str(lib)).search
    p = ctypes.c_void_p
    f.argtypes = [p, ctypes.c_double, ctypes.c_double, ctypes.c_int, p, p, p]
    f.restype = None
    return f


@lru_cache(None)
def terrain(name):
    return np.load(T / (name + ".npy"), mmap_mode="r"), read(T / name)


def return_grade(drop, track):
    return math.degrees(math.atan2(drop, sh.LineString(track).length))


def coarse_reason(halo):
    # Coarse relief can understate the native drop. Preserve the discretion band.
    return "unresolved_near_miss" if halo >= 140 else "return below 145 m"


def scan(key, pts):
    from itertools import groupby

    centre = np.array(local(m.opp.snow.mesh_cell(key)).centroid.coords[0])
    name = min(centres, key=lambda k: np.linalg.norm(centres[k] - centre))
    grid, (x, y) = terrain(name)
    rec = dict(samples=len(pts), void=0, connected=0, halo=0, lift=0, gain=None, cross=None, triple=0)
    triples = []

    def offset(p):
        return tuple(round(u % 30, 6) for u in p)

    for _, points in groupby(sorted(pts, key=offset), offset):
        a = np.array(list(points))
        pix = np.ascontiguousarray((a - [x, y]) / [10, -10], dtype=float)
        start = pix[0] + 3 * (np.round(((centre - [x, y]) / [10, -10] - pix[0]) / 3) - 62)
        result = np.zeros((len(a), 14))
        tracks = np.zeros((len(a), 512), dtype=np.int16)
        engine()(
            grid.ctypes.data, *start, len(a), pix.ctypes.data, result.ctypes.data, tracks.ctypes.data
        )
        for p, r, path in zip(a, result, tracks):
            z, drop, gain, fit, cross, run, n, lo, hi, spread, length, az, side, top = r
            if not np.isfinite(z):
                rec["void"] += 1
                continue
            assert 0 < n < 512
            rec["connected"] = max(rec["connected"], drop)
            rec["halo"] = max(rec["halo"], spread)
            if gain >= 0:
                rec["gain"] = max(rec["gain"] or 0, gain)
            if cross < 1e6:
                rec["cross"] = min(rec["cross"] if rec["cross"] is not None else 1e6, cross)
            if fit < 0:
                continue
            rec["lift"] += 1
            if spread < 145:
                continue
            if drop == 0:
                continue
            rec["triple"] += 1
            a0 = math.radians(az)
            end = p + length * np.array([math.cos(a0), -math.sin(a0)])
            seq = path[: int(n)].astype(int)
            track = (start + 3 * np.column_stack((seq % 125, seq // 125))) * [10, -10] + [x, y]
            assert np.linalg.norm(track[0] - p) < 1e-4
            track[0] = p
            grade = return_grade(drop, track[int(run) :])
            triples.append(
                dict(
                    mesh=key,
                    base=p.tolist(),
                    z=z,
                    end=end.tolist(),
                    length=length,
                    gain=fit,
                    cross=side,
                    drop=drop,
                    bound=spread,
                    grade=grade,
                    run=int(run),
                    path=track.tolist(),
                )
            )
    rec["reason"] = (
        "triple"
        if triples
        else (
            "DEM void"
            if rec["void"] == len(pts)
            else (
                coarse_reason(rec["halo"])
                if rec["halo"] < 145
                else "no sampled lift" if not rec["lift"] else "no common base"
            )
        )
    )
    return rec, triples


def search():
    global centres
    c = read(CENSUS)
    z = read(T / "zone")
    centres = {k: np.array(local(sh.Point(p)).coords[0]) for k, p in c["centres"].items()}
    pp = pickle.loads((T / "geoms").read_bytes())
    excluded = isolation(c)
    anchors = local(
        np.array(
            [
                pp[k].representative_point()
                for k in eligible(c)
                if k not in excluded and c["lots"][k]["area"] >= 30000
            ]
        )
    )
    (_, ii), dd = roads()[0].query_nearest(anchors, return_distance=True, all_matches=False)
    for p in anchors[dd <= 1300]:
        q = geo(p)
        key = m.opp.snow.mesh_code(q.y, q.x)
        cell = z["cells"].get(key, {})
        if "bases" in cell:
            cell["bases"].append(list(p.coords[0]))
    triples = []
    for j, (key, v) in enumerate(z["cells"].items()):
        if "bases" not in v:
            continue
        row, items = scan(key, v.pop("bases"))
        v.update(row)
        triples.extend(items)
        if j % 500 == 0:
            print(j, len(triples), flush=True)
    dump(T / "cells", z)
    dump(T / "triples", triples)
    print("triples", len(triples))


def minimal(required, hits, polys, edges):
    # Anchor at a parcel covering the base, grow connected components in breadth order.
    todo = {(i,) for i in hits if polys[i].covers(required.geoms[0])}
    good = []
    under = 0
    small = 0
    for n in range(1, 6):
        follow = set()
        for row in sorted(todo):
            site = sh.union_all(polys[list(row)])
            if site.covers(required):
                if site.area >= 30000:
                    good.append((n, site.area, row))
                    continue
                under += 1
                small = max(small, site.area)
            if n < 5:
                for i in {i for j in row for i in edges[j]} - set(row):
                    follow.add(tuple(sorted((*row, i))))
        if len(good) >= 4:
            break
        todo = follow
    return [list(r) for _, a, r in sorted(good)[:4]], len(good), under, small


def cover(item):
    base = sh.Point(item["base"])
    lift = sh.LineString([item["base"], item["end"]]).buffer(10, quad_segs=32)
    track = sh.LineString(item["path"])
    target = sh.GeometryCollection([base, lift, track])
    hits = tree.query(target, predicate="intersects")
    legal = [int(j) for j in hits if j < len(retained)]
    block = collections.defaultdict(list)
    for j in hits:
        if j >= len(retained):
            block[reason[j]].append(tree.geometries[j])
    inside = sh.union_all(tree.geometries.take(np.array(legal, dtype=int)))
    v = dict(
        available=len(legal),
        uncovered_m2=lift.difference(inside).area,
        uncovered_m=track.difference(inside).length,
        blocked={},
    )
    for k, parts in block.items():
        cut = sh.union_all(parts)
        v["blocked"][k] = [lift.intersection(cut).area, track.intersection(cut).length]
    allparts = sh.union_all(tree.geometries.take(hits))
    v["unmapped"] = [lift.difference(allparts).area, track.difference(allparts).length]
    if not inside.covers(target):
        v["reason"] = "no clearable cover"
        return v
    found, n, under, largest = minimal(target, legal, tree.geometries, links)
    v.update(
        choices=[[original[i] for i in row] for row in found], found=n, under=under, largestUnder=largest
    )
    v["reason"] = "covered" if found else "no clearable cover"
    return v


def covers():
    import multiprocessing

    global retained, tree, reason, links, original
    d = read(CENSUS)
    ids = eligible(d)
    hold = isolation(d)
    retained = [k for k in ids if k not in hold]
    ix = {k: i for i, k in enumerate(retained)}
    original = [i for i, k in enumerate(ids) if k not in hold]
    links = [[ix[ids[j]] for j in d["edges"][i] if ids[j] in ix] for i in original]
    assert not set(retained).intersection(read(scope.FILE)["lots"])
    pp = pickle.loads((T / "geoms").read_bytes())
    names = retained + sorted(set(pp) - set(retained))
    polys = local(np.array([pp[k] for k in names]))
    bad = ~sh.is_valid(polys)
    polys[bad] = sh.buffer(sh.make_valid(polys[bad]), 0)
    tree = sh.STRtree(polys)
    reason = ["contact hold" if k in hold else d["lots"][k]["stop"] for k in names]
    entries = read(T / "triples")
    with multiprocessing.get_context("fork").Pool(3) as workers:
        results = list(workers.imap(cover, entries, 32))
    print(collections.Counter(x["reason"] for x in results))
    dump(T / "covers", results)
