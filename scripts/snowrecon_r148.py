"""Akaigawa road evidence and the strict-zone missing-set inventory."""

import os

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/sr148")
from snowrecon_r147 import *
import snowrecon_r147 as prev
import snowrecon_r147_roads as rd
import snowrecon_otaru_r142 as source


def bases():
    return [x for x in read(inp.R147)["stations"] if x["road"]]


def project(g):
    return core.to_metres(g, 32654)


def geo(g):
    return core.from_metres(g, 32654)


def ways():
    import osmium

    belt.guard()
    assert digest(source.OSM) == read(inp.LANDUSE)["sources"]["hokkaido.pbf"]["sha256"]
    points = project(sh.points([v["point"] for v in bases()]))
    tree = sh.STRtree(points)
    window = geo(sh.box(*sh.total_bounds(points)).buffer(1100))
    sh.prepare(window)
    out = {}
    roads0 = []
    for w in (
        osmium.FileProcessor(source.OSM)
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(osmium.filter.KeyFilter("highway"))
    ):
        if len(w.nodes) < 2:
            continue
        g = sh.LineString([(p.lon, p.lat) for p in w.nodes])
        if few.b.routes.eligible(w.tags):
            roads0.append((w.id, g))
        if not window.intersects(g):
            continue
        line = project(g)
        hits = tree.query(line, predicate="dwithin", distance=1000)
        if not len(hits):
            continue
        tags = {
            k: w.tags[k]
            for k in (
                "highway",
                "name",
                "ref",
                "surface",
                "access",
                "motor_vehicle",
                "seasonal",
                "winter_service",
            )
            if k in w.tags
        }
        t = w.timestamp
        out[w.id] = dict(
            tags=tags,
            edited=t.date().isoformat() if t and t.year > 1970 else None,
            count=len(hits),
            nearest=float(sh.distance(line, points[hits]).min()),
            line=sh.get_coordinates(g).tolist(),
        )
    print(len(out), len(roads0))
    dump(T / "ways148", out)
    (T / "osm148").write_bytes(pickle.dumps(roads0))


def missing_rows():
    d = read(CENSUS)
    v = read(inp.R146)
    ids, _, q = queues(d, read(RESULT))
    co = np.array([x[:2] for x in v["coarse"]["z"]] + [[np.inf, -np.inf]])
    nh = np.array(
        [x or [np.nan, np.nan] for x in v["nativeBounds"]] + [[np.inf, -np.inf]]
    )
    h = co[q, 1].max(1) - co[q, 0].min(1)
    keep = (h < 145) & np.isnan(nh[q, 0].min(1))
    q, h = q[keep], h[keep]
    assert len(q) == 191595
    return d, ids, q, h


def screen148():
    prev.setup()
    d, ids, q, h = missing_rows()
    idx = sorted(set(map(int, q.flat)) - {-1})
    p = np.array([prev.pp[ids[i]] for i in idx])
    local = project(p)
    ways0 = pickle.loads((T / "osm148").read_bytes())
    tree = sh.STRtree([g for i, g in ways0])
    keys = tree.query(sh.box(*sh.total_bounds(p)).buffer(0.12), predicate="intersects")
    roads0 = sh.STRtree(project(tree.geometries.take(keys)))
    dist = sh.distance(local, roads0.geometries.take(roads0.nearest(local)))
    by_id = np.full(len(ids) + 1, np.inf)
    by_id[idx] = dist
    near = by_id[q].min(1)
    ks = collections.Counter()
    for g in local[dist <= 1300]:
        ks.update(
            road_keys(
                list(geo(g).centroid.coords[0]),
                1000 + max(np.ptp(sh.get_coordinates(g), axis=0)),
            )
        )
    print(
        len(idx),
        len(ks),
        sum(not rd.file(k).exists() for k in ks),
        int((near <= 1300).sum()),
        np.percentile(near, [0, 50, 100]),
        flush=True,
    )
    print(
        collections.Counter(
            d["towns"][d["lots"][ids[i]]["code"]]["town"] for i in q[:, 0]
        )
    )
    dump(T / "screen148", dict(dist=dict(zip(map(str, idx), dist)), keys=ks))


RDIR = Path.home() / ".cache/snowrecon/r148"


def window(g, buffer):
    w, s, e, n = geo(g.buffer(buffer)).bounds
    a, b = map(int, core.tile_xy(n, w, 16))
    c, d = map(int, core.tile_xy(s, e, 16))
    return [f"16/{i}/{j}" for i in range(a, c + 1) for j in range(b, d + 1)]


@lru_cache(None)
def rfile(k):
    f = rd.file(k)
    for folder in ("hok-b71", "hok-b71-r2"):
        t = RDIR.parent / folder / k.replace("/", "-")
        if not f.exists() and t.exists():
            return t
    return f if f.exists() else RDIR / k.replace("/", "-")


def acquire148(k):
    f = rfile(k)
    if f.exists():
        return
    belt.guard()
    try:
        data = r.dem.fetch(few.b.scan.RDCL_URL.format(k), tries=2)
    except r.HTTPError as e:
        if e.code != 404:
            raise
        data = b""
    if data:
        assert json.loads(data)["type"] == "FeatureCollection"
    f.write_bytes(data)


def getroads(keys, limit):
    RDIR.mkdir(exist_ok=True, parents=True)
    belt.phase("road windows")
    todo = [k for k in keys if not rfile(k).exists()]
    n = len(list(RDIR.glob("16-*")))
    print(len(keys), len(todo), n, limit, flush=True)
    with belt.ThreadPoolExecutor(2) as pool:
        list(pool.map(acquire148, todo[: max(0, limit - n)]))
    return {k: digest(rfile(k)) for k in keys if rfile(k).exists()}


def features(keys):
    for k in keys:
        f = rfile(k)
        if not f.stat().st_size:
            continue
        for i, x in enumerate(read(f)["features"]):
            if x["geometry"]["type"] == "LineString":
                yield k, i, x["properties"], project(belt.shape(x["geometry"]))


def nearby():
    core.transformer = lru_cache(96)(core.transformer)
    pts = project(sh.points([x["point"] for x in bases()]))
    w = read(T / "ways148")
    lines = {i: project(sh.LineString(x["line"])) for i, x in w.items()}
    keys = sorted({k for g in lines.values() for k in window(g, 11)})
    pins = getroads(keys, 150)
    assert len(pins) == len(keys)
    rows = list(features(pins))
    tree = sh.STRtree([r[3] for r in rows])
    classes = collections.Counter()
    for i, line in lines.items():
        row = w[i]
        row.update(status="unknown", winter="unknown", gsi=[])
        for j in sorted(tree.query(line, predicate="dwithin", distance=10)):
            k, idx, p, g = rows[j]
            why = (
                "public"
                if few.b.scan.public_rdcl(p)
                else (
                    "span-to"
                    if p.get("lfSpanTo")
                    else (
                        "mixed"
                        if p.get("rdCtg") == "市区町村道等"
                        else (
                            "other class"
                            if p.get("rdCtg") not in {"市町村道", "都道府県道", "国道"}
                            else "state"
                        )
                    )
                )
            )
            classes[why] += 1
            row["gsi"].append(
                dict(
                    key=k,
                    index=idx,
                    metres=g.distance(line),
                    reason=why,
                    **{a: p.get(a) for a in ["rdCtg", "state", "rnkWidth", "lfSpanTo"]},
                )
            )
        dist = sh.distance(pts, line)
        assert (dist <= 1000).sum() == row["count"]
        row["within"] = {int(j): float(dist[j]) for j in np.where(dist <= 1000)[0]}
    print(classes)
    dump(
        T / "roads148",
        dict(ways=w, pins=pins, new=sum(rfile(k).parent == RDIR for k in keys)),
    )


def tile_geom(k):
    z, x, y = map(int, k.split("/"))

    def lon(i):
        return i * 360 / 2**z - 180

    def lat(i):
        return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * i / 2**z))))

    return project(sh.box(lon(x), lat(y + 1), lon(x + 1), lat(y)))


def needed():
    prev.setup()
    d, ids, q, h = missing_rows()
    idx = sorted(set(map(int, q.flat)) - {-1})
    p = project(np.array([prev.pp[ids[i]] for i in idx]))
    ks = sorted({k for g in p for k in window(g, 1002)})
    tile = sh.STRtree([tile_geom(k) for k in ks])
    keys = {
        str(i): [
            ks[j] for j in sorted(tile.query(g, predicate="dwithin", distance=1001))
        ]
        for i, g in zip(idx, p)
    }
    counts = collections.Counter(k for a in keys.values() for k in a)
    print(len(counts), sum(not rfile(k).exists() for k in counts), flush=True)
    dump(T / "needed", keys)
    existing = [k for k in counts if rfile(k).exists()]
    lines = [g for k, j, x, g in features(existing) if few.b.scan.public_rdcl(x)]
    tree = sh.STRtree(lines)
    dist = sh.distance(p, tree.geometries.take(tree.nearest(p)))
    full = np.full(len(ids) + 1, np.inf)
    full[idx] = dist
    needs = q[full[q].min(1) > 1000]
    gaps = {
        k
        for i in set(map(int, needs.flat))
        if i >= 0
        for k in keys[str(i)]
        if not rfile(k).exists()
    }
    print(len(needs), len(gaps), len(lines))


def gate_windows():
    prev.setup()
    d, ids, q, h = missing_rows()
    idx = sorted(set(map(int, q.flat)) - {-1})
    parts = np.array([prev.pp[ids[i]] for i in idx])
    local = project(parts)
    keys = read(T / "needed")
    allkeys = sorted({k for a in keys.values() for k in a})
    # Area-weighted centroids. Recompute unions near band boundaries.
    terms = np.zeros((len(ids) + 1, 3))
    area = sh.area(parts)
    terms[idx] = np.column_stack(
        (area, sh.get_coordinates(sh.centroid(parts)) * area[:, None])
    )
    vals = terms[q].sum(axis=1)
    c = vals[:, 1:] / vals[:, 0:1]
    geod = Geod(ellps="WGS84")
    km = np.minimum.reduce(
        [
            geod.inv(*c.T, *np.tile(pt, (len(q), 1)).T)[2] / 1000
            for k, pt in belt.lifts().items()
            if k in ("niseko", "rusutsu")
        ]
    )
    for j in np.flatnonzero(np.abs(km / 10 - np.rint(km / 10)) < 0.001):
        km[j] = min(
            belt.distances(
                sh.union_all([prev.pp[ids[i]] for i in q[j] if i >= 0])
            ).values()
        )
    bands = (km // 10).astype(int)
    order = np.lexsort(((q >= 0).sum(1), -h, bands))
    np.savez(T / "stage", q=q, h=h, bands=bands, order=order)
    loaded = set()
    distances = np.full(len(ids) + 1, np.inf)
    while True:
        available = {k for k in allkeys if rfile(k).exists()}
        if available - loaded:
            roads1 = [
                g
                for k, j, x, g in features(sorted(available - loaded))
                if few.b.scan.public_rdcl(x)
            ]
            if roads1:
                tree = sh.STRtree(roads1)
                distances[idx] = np.minimum(
                    distances[idx],
                    sh.distance(local, tree.geometries.take(tree.nearest(local))),
                )
            loaded = available
        missing = {int(i): set(a) - available for i, a in keys.items()}
        missing[-1] = set()
        incomplete = np.zeros(len(ids) + 1, bool)
        for i, a in missing.items():
            incomplete[i] = bool(a)
        outside = distances[q].min(1) > 1000
        pending = outside & incomplete[q].any(1)
        print(
            "buffered",
            int((~outside).sum()),
            "pending",
            pending.sum(),
            "defer",
            (outside & ~pending).sum(),
            flush=True,
        )
        budget = 250 - len(list(RDIR.glob("16-*")))
        if not pending.any() or budget <= 0:
            break
        # Finish high priority windows first. Share all new road segments immediately.
        todo = []
        for j in order[pending[order]]:
            for i in q[j]:
                for k in sorted(missing[i]):
                    if k not in todo:
                        todo.append(k)
            if len(todo) >= 30:
                break
        getroads(todo[: min(30, budget)], 250)
    dump(
        T / "gate",
        dict(
            pins={k: digest(rfile(k)) for k in sorted(loaded)},
            new=len(list(RDIR.glob("16-*"))),
            missing={i: sorted(a) for i, a in missing.items() if a},
            dist={i: float(distances[i]) for i in idx if np.isfinite(distances[i])},
        ),
    )
    np.save(T / "status", np.where(pending, 2, outside.astype(int)))


if __name__ == "__main__":
    prev.prepare()
    ways()
    nearby()
    screen148()
    needed()
    gate_windows()
