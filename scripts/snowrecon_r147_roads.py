"""Only fully snow-qualified native return passes may request road tiles."""

import snowrecon_r147 as s
from snowrecon_r147 import *


@lru_cache(None)
def file(k):
    f = rdcl_file(k)
    return (
        f
        if f.exists()
        and (not f.stat().st_size or f.read_bytes().lstrip().startswith(b"{"))
        else STORE / k.replace("/", "-")
    )


def fetch(k):
    belt.guard()
    f = file(k)
    if not f.exists():
        try:
            data = r.dem.fetch(few.b.scan.RDCL_URL.format(k), tries=2)
        except r.HTTPError as e:
            if e.code != 404:
                raise
            data = b""
        if data:
            assert json.loads(data)["type"] == "FeatureCollection"
        f.write_bytes(data)


def osm():
    import osmium
    import snowrecon_otaru_r142 as a

    assert digest(a.OSM) == read(inp.LANDUSE)["sources"]["hokkaido.pbf"]["sha256"]
    s.setup()
    box = sh.box(*sh.total_bounds([s.pp[i] for i in read(T / "graph")["ids"]])).buffer(
        0.15
    )
    sh.prepare(box)
    out = []
    for w in (
        osmium.FileProcessor(a.OSM)
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(osmium.filter.KeyFilter("highway"))
    ):
        if (
            len(w.nodes) < 2
            or w.tags.get("highway") not in few.b.routes.ROADS
            or not few.b.routes.eligible(w.tags)
        ):
            continue
        g = sh.LineString([(p.lon, p.lat) for p in w.nodes])
        if g.intersects(box):
            out.append((w.id, g))
    (T / "ways").write_bytes(pickle.dumps(out))


@lru_cache(None)
def osm_index():
    ways = pickle.loads((T / "ways").read_bytes())
    ids, geoms = zip(*ways)
    return ids, sh.STRtree(core.to_metres(np.array(geoms), 32654))


@lru_cache(512)
def public_index(keys):
    with patch.object(m, "rdcl_file", file):
        pairs = [pair for k in keys for pair in roads(k)]
    if not pairs:
        return None
    geoms, kinds = zip(*pairs)
    return kinds, sh.STRtree(geoms)


def classify(metres):
    if metres is None:
        return "road unknown"
    if metres <= 1000:
        return "road pass"
    if metres <= 1300:
        return "road near miss"
    return "road over 1300"


def compare(pt, online=False):
    point = core.to_metres(sh.Point(pt), 32654)
    ids, tree = osm_index()
    j = tree.nearest(point)
    out = dict(osm=tree.geometries[j].distance(point), way=ids[j], m=None)
    for radius in (1350, 2700, 5400, 10800):
        keys = tuple(road_keys(pt, radius))
        todo = [k for k in keys if not file(k).exists()]
        if todo and online and len(list(STORE.glob("16-*"))) + len(todo) <= 300:
            with belt.ThreadPoolExecutor(2) as pool:
                list(pool.map(fetch, todo))
        if any(not file(k).exists() for k in keys):
            break
        out["radius"] = radius
        out["window"] = [keys[0], keys[-1]]
        index = public_index(keys)
        if index:
            kinds, t = index
            i = t.nearest(point)
            dist = t.geometries[i].distance(point)
            if dist <= radius - 10:
                out.update(m=dist, kind=kinds[i], margin=1000 - dist)
                break
    out["status"] = classify(out["m"])
    return out


def stations(online=False):
    s.core.transformer = lru_cache(96)(s.core.transformer)
    values = depths(read(CENSUS)["rows"])
    score = {}
    snowdata = {}
    for _, _, _, j, group in read(T / "order147"):
        f = result_file(j)
        if not f.exists():
            continue
        x = read(f)
        if "line" not in x:
            continue
        for i, a, b, v, l in [
            [-1, x["median"], x["p25"], x["votes"], x["line"]],
            *x.get("review", []),
        ]:
            pt = l["line"][0]
            k = (*pt, l["base_m"])
            if k not in snowdata:
                snowdata[k] = snow(pt, k[-1], "Shiribeshi", values)
            if a < 150 or b < 135 or v < 12 or not snowdata[k]["strict"] or k in score:
                continue
            score[k] = compare(pt, online)
            if score[k]["status"] != "road over 1300":
                print(j, k, score[k], flush=True)
    print(
        "stations",
        len(snowdata),
        len(score),
        collections.Counter(x["status"] for x in score.values()),
        flush=True,
    )
    dump(T / "stations", [dict(**v, road=score.get(k)) for k, v in snowdata.items()])
