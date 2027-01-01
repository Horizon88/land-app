from snowrecon_r167 import *
from snowrecon_r160_roads import available, network
from snowrecon_r161_finish import land, CACHE
from snowrecon_field102 import permitted_footprint


def roads():
    guard()
    files = available()
    pins = {}
    for f in sorted(Path("docs").glob("snowrecon_r16[0-6]*json")):
        x = read(f)
        for d in [x, x.get("first", {}), x.get("holds", {})]:
            for key in ("pins", "legacyPins"):
                for k, h in d.get(key, {}).items():
                    if k.startswith("16/"):
                        assert pins.setdefault(k, h) == h
    for k, h in pins.items():
        for f in [
            files.get(k),
            *(
                Path.home() / ".cache/snowrecon" / s / k.replace("/", "-")
                for s in ("r160", "r162", "r163")
            ),
        ]:
            if f and f.exists() and sha(f.read_bytes()) == h:
                files[k] = f
                break
        else:
            if h == sha(b""):
                (T / "empty").touch()
                files[k] = T / "empty"
            else:
                raise ValueError(k)
    tree, refs = network(pins, files)
    print(len(pins), len(refs), Counter(t for k, t in refs), flush=True)
    save("roads", (tree, refs, pins))
    mask = sh.union_all(
        [g.envelope.buffer(0.04).envelope for g in geo(tree.geometries)]
    )
    save("mask", mask)
    print([s.bounds for s in sh.get_parts(mask)], flush=True)


def masks():
    guard()
    mask = load("mask")
    pins = read(inp.HOK_B71_CENSUS)["sources"]
    for name in ("hoan", "kokuyu", "A45"):
        if (T / name).exists():
            continue
        src = land.D / "A45shp.zip" if name == "A45" else CACHE / "A13-15_01_GML.zip"
        assert sha(src.read_bytes()) == pins[src.name]["sha256"]
        geoms = (
            list(land.layer(src, mask, code="SectionofUnit"))
            if name == "A45"
            else land.load_kind(src, name, mask, simplify=False, windowed=True)
        )
        save(name, geoms)
        print(name, len(geoms), flush=True)


def maps():
    import osmium
    from collections import defaultdict

    src = CACHE / "hokkaido.osm.pbf"
    assert (
        m.digest(src)
        == "22298a262208d08ef33dcc3db88101d0239202f3df9e1c89ffe0160e935bde03"
    )
    assert m.digest(land.SKI) == land.SKI.stem
    mask = local(load("mask"))
    w, b, e, n = geo(mask).bounds
    out = defaultdict(list)
    for way in (
        osmium.FileProcessor(src)
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(
            osmium.filter.KeyFilter(
                "building",
                "piste:type",
                "aerialway",
                "landuse",
                "residential",
                "leisure",
                "tourism",
                "highway",
                "waterway",
            )
        )
    ):
        if len(way.nodes) < 2:
            continue
        p = way.nodes[0]
        if not (w - 0.05 <= p.lon <= e + 0.05 and b - 0.05 <= p.lat <= n + 0.05):
            continue
        t = way.tags
        labels = []
        if t.get("building") not in (None, "no"):
            labels.append("building")
        if t.get("piste:type"):
            labels.append("piste")
        if t.get("aerialway"):
            labels.append("lift")
        if t.get("landuse") == "winter_sports" or t.get("leisure") == "ski_resort":
            labels.append("winter")
        if (
            t.get("landuse") == "residential"
            or t.get("residential")
            or t.get("tourism") in ("chalet", "resort")
        ):
            labels.append("development")
        if t.get("highway") or t.get("waterway"):
            labels.append("strip")
        if not labels:
            continue
        line = sh.LineString([(v.lon, v.lat) for v in way.nodes])
        for tag in labels:
            g = (
                sh.make_valid(sh.Polygon(line))
                if tag in ("building", "winter", "development")
                and way.is_closed()
                and len(way.nodes) > 3
                else line
            )
            out[tag].append(g)
    out["ski"] = [
        (f["properties"].get("name"), sh.geometry.shape(f["geometry"]))
        for f in read(land.SKI)["features"]
        if f["geometry"]
        and f["properties"].get("status") == "operating"
        and sh.geometry.shape(f["geometry"]).intersects(
            geo(mask.envelope.buffer(20000))
        )
    ]
    print({k: len(v) for k, v in out.items()})
    save("mapdata", dict(out))


def screen():
    guard()
    prior = read(inp.HOK_B71_R4_CENSUS)["towns"]
    tree, refs, pins = load("roads")
    gs = {}
    codes = {}
    for f in sorted(T.glob("lots01???")):
        code = f.name[-5:]
        v = load(f.name)
        assert len(v) == prior[code]["whole"] - prior[code]["outside"]
        if prior[code]["town"] in {town for _, town in m.few.b.japan.LISTED}:
            continue
        gs.update(v)
        codes.update(dict.fromkeys(v, code))
    idx = sorted(gs)
    arr = np.array([gs[k] for k in idx])
    grid = sh.STRtree(arr)
    p = local(arr)
    roads = tree.nearest(p)
    ds = sh.distance(p, tree.geometries[roads])
    seeds = set(np.flatnonzero(ds <= 1000).tolist())
    # Untrimmed intersects is a superset of every 1-5 lot path on trimmed land.
    live = set(seeds)
    frontier = live
    for _ in range(4):
        found = set(grid.query(arr[list(frontier)], predicate="intersects")[1].tolist())
        frontier = found - live
        live.update(frontier)
    print(
        "seed",
        len(seeds),
        "pool",
        len(live),
        Counter(codes[idx[i]] for i in live),
        flush=True,
    )
    active = np.array(sorted(live))
    mask = sh.box(*sh.total_bounds(arr[active])).buffer(0.001)
    save("area167", mask)
    assert sh.covers(load("mask"), arr[active]).all()
    save("pool", (idx, codes, arr, active, ds))


def overlay():
    guard()
    idx, codes, arr, active, ds = load("pool")
    maps = load("mapdata")
    maps["resort"] = [g for _, g in maps.pop("ski")]
    trees = {
        k: sh.STRtree(maps[k])
        for k in ("resort", "winter", "lift", "piste", "building")
    }
    pub = {k: sh.STRtree(load(k)) for k in ("hoan", "kokuyu", "A45")}
    evidence = {}
    gs = {}
    mask = load("mask")
    for h, i in enumerate(active):
        k = idx[i]
        g = arr[i]
        z = local(g)
        zones = {}
        for tag, t in pub.items():
            hit = t.query(g, predicate="intersects")
            if len(hit):
                zones[tag] = local(
                    sh.union_all(
                        [
                            v.intersection(g.envelope.buffer(0.001))
                            for v in t.geometries.take(hit)
                        ]
                    )
                )
        raw, proof = permitted_footprint(z, zones)
        if not raw.equals(z):
            g = geo(raw)
        rec = evidence[k] = dict(code=codes[k], public=proof, area=raw.area, stops={})
        if raw.is_empty:
            rec["stops"]["empty"] = 0
            continue
        for tag, t in trees.items():
            hit = t.query(g, predicate="intersects")
            if len(hit):
                cut = local(sh.union_all(sh.intersection(t.geometries[hit], g)))
                if tag != "building" or cut.area > 0:
                    rec["stops"][tag] = [len(hit), cut.area, cut.length]
        if not rec["stops"]:
            gs[k] = g
        if h % 5000 == 0:
            print(h, len(gs), flush=True)
    save("eligible", (gs, evidence))


def graph():
    guard()
    gs, evidence = load("eligible")
    tree, refs, pins = load("roads")
    ids = sorted(gs)
    arr = np.array([gs[k] for k in ids])
    p = local(arr)
    d = sh.distance(p, tree.geometries[tree.nearest(p)])
    seeds = set(np.flatnonzero(d <= 1000).tolist())
    a, b = sh.STRtree(arr).query(arr, predicate="intersects")
    keep = a < b
    a, b = a[keep], b[keep]
    cut = sh.intersection(arr[a], arr[b])
    ok = sh.length(cut) > 0
    for i in np.flatnonzero(sh.area(cut) > 0):
        ok[i] = local(cut[i]).buffer(-2.5).is_empty
    adj = [set() for k in ids]
    for i, j in zip(a[ok].tolist(), b[ok].tolist()):
        adj[i].add(j)
        adj[j].add(i)
    print(
        len(ids),
        len(seeds),
        sum(ok),
        Counter(evidence[ids[i]]["code"] for i in seeds),
        sorted(map(len, adj))[-15:],
        flush=True,
    )
    save("graph167", (ids, arr, p, d, seeds, adj))
    with (T / "graph.txt").open("w") as f:
        for i, g in enumerate(adj):
            print(int(i in seeds), *sorted(g), file=f)


if __name__ == "__main__":
    import sys

    globals()[sys.argv[1]]()
