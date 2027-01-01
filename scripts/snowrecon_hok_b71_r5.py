"""Offline block dossiers. No title queries."""

import os

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/b71r5")
from snowrecon_hok_b71_r4_report import *
import osmium, itertools
from scipy.sparse.csgraph import dijkstra
from scipy.sparse import csr_matrix

OUT5 = "docs/snowrecon_hok_b71_r5.json"
scope5 = read("scripts/snowrecon_hok_b71_r5_scope.json")
parent = read(OUT4)
priorities = sorted(
    [next(x for x in parent["covers"] if x["id"] == c["id"]) for c in parent["cards"]],
    key=lambda x: x["road"]["m"],
)


def shape5(x):
    return sh.union_all([sh.geometry.shape(g) for g in x["members"]])


zone = sh.union_all([shape5(x) for x in parent["covers"]])


def extract():
    old.guard()
    osmfile = T / "hokkaido.osm.pbf"
    assert m.digest(osmfile) == "22298a262208d08ef33dcc3db88101d0239202f3df9e1c89ffe0160e935bde03"
    local = []
    rows = []
    box = zone.envelope.buffer(0.12)
    for w in (
        osmium.FileProcessor(osmfile)
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(
            osmium.filter.KeyFilter(
                "highway",
                "building",
                "landuse",
                "residential",
                "aerialway",
                "piste:type",
                "waterway",
                "tourism",
                "place",
                "leisure",
            )
        )
    ):
        if len(w.nodes) < 2:
            continue
        p = w.nodes[0]
        if not (139.7 < p.lon < 142.7 and 42 < p.lat < 43.6):
            continue
        h = w.tags.get("highway")
        ok = h in m.few.b.routes.ROADS | {
            "service",
            "track",
            "tertiary_link",
            "secondary_link",
            "primary_link",
            "motorway_link",
            "trunk_link",
            "living_street",
            "road",
        } and not any(
            w.tags.get(k) in ("no", "private", "agricultural", "forestry", "delivery")
            for k in ("motor_vehicle", "vehicle", "access")
        )
        near = box.contains(sh.Point(p.lon, p.lat))
        if not ok and not near:
            continue
        pts = [(n.lon, n.lat) for n in w.nodes]
        if near:
            line = sh.LineString(pts)
            if line.intersects(box):
                tags = {
                    k: w.tags[k]
                    for k in (
                        "building",
                        "landuse",
                        "residential",
                        "aerialway",
                        "piste:type",
                        "waterway",
                        "highway",
                        "tourism",
                        "leisure",
                    )
                    if k in w.tags
                }
                if any("別荘" in t.v or "リゾート" in t.v for t in w.tags):
                    tags["development"] = True
                local.append((w.id, tags, line))
        if ok:
            o = w.tags.get("oneway")
            direction = (
                -1
                if o == "-1"
                else int(
                    o in ("yes", "true", "1")
                    or (not o and (w.tags.get("junction") == "roundabout" or h == "motorway"))
                )
            )
            rows.append((w.id, h, direction, [(n.ref, *pt) for n, pt in zip(w.nodes, pts)]))
    print(len(rows), len(local), flush=True)
    for k, v in [("network", rows), ("local", local)]:
        (T / k).write_bytes(pickle.dumps(v))


D5 = Path.home() / ".cache/snowrecon/hok-b71-r5"
D5.mkdir(exist_ok=True, parents=True)


def location5(k):
    f = locate(k)
    return f if f.exists() else D5 / f.name


def fetch5(keys):
    import urllib.request, urllib.error, threading

    lock = threading.Lock()
    stop = threading.Event()

    def get(k):
        if stop.is_set():
            return
        old.guard()
        f = location5(k)
        if f.exists():
            return
        z, x, y = map(int, k.split("/"))
        url = (
            m.r.dem.GSI.format(layer="dem1a_png", z=z, x=x, y=y)
            if z == 17
            else m.few.b.scan.RDCL_URL.format(k)
        )
        for n in range(2):
            try:
                with urllib.request.urlopen(
                    urllib.request.Request(url, headers={"User-Agent": m.r.dem.UA}), timeout=30
                ) as res:
                    raw = res.read()
                break
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    raw = b""
                    break
                if e.code in (401, 403):
                    stop.set()
                    raise
                if n:
                    raise
            except OSError:
                if n:
                    raise
        assert not raw or (
            raw.startswith(b"\x89PNG") if z == 17 else json.loads(raw)["type"] == "FeatureCollection"
        )
        f.write_bytes(raw)

    for prefix, glob, limit in [("17/", "dem1a*", 3000), ("16/", "16-*", 300)]:
        todo = sorted(k for k in set(keys) if k.startswith(prefix) and not location5(k).exists())
        left = limit - len(list(D5.glob(glob)))
        print(prefix, len(todo), left, flush=True)
        if todo:
            with ThreadPoolExecutor(2) as pool:
                list(pool.map(get, todo[:left]))


def start5():
    h.location = location5
    h.init()
    return read(C4)


def initial():
    start5()
    pin = read(LEDGER4)["pins"]
    keys = set(k for x in parent["covers"] for k in x["keys"])
    fetch5(keys)
    assert all(m.digest(location5(k)) == pin[k] for k in keys)


def resort(group=None, dest="rule10"):
    layers = collections.defaultdict(list)
    for i, t, line in load("local"):
        closed = line.is_ring
        g = sh.Polygon(line).buffer(0) if closed else line
        if closed and t.get("building") not in (None, "no"):
            layers["buildings"].append(g)
        if t.get("piste:type"):
            layers["pistes"].append(line)
        if t.get("aerialway"):
            layers["lifts"].append(line)
        if (
            t.get("landuse") in ("residential", "winter_sports", "commercial")
            or t.get("tourism") == "resort"
            or t.get("leisure") == "resort"
            or "development" in t
            or "residential" in t
        ):
            layers["development"].append(g)
    ski = resorts()
    out = {}
    for x in group or parent["covers"]:
        site = local(shape5(x))
        ring = site.buffer(500).difference(site)
        result = {}
        for k, parts in layers.items():
            tree = sh.STRtree(parts)
            hits = local(tree.geometries[tree.query(geo(site.buffer(501)), predicate="intersects")])
            result[k] = [int(sh.intersects(hits, a).sum()) for a in (site, ring)]
            if k == "buildings":
                result["density"] = [
                    sh.union_all(sh.intersection(hits, a)).area / a.area for a in (site, ring)
                ]
        near = sorted((site.distance(local(g)), name) for name, g in ski)
        result["areas"] = [v for v in near if v[0] <= 15000]
        result["inside"] = any(v[0] == 0 for v in near) or any(
            result[k][0] for k in ("development", "lifts", "pistes")
        )
        result["nearestGeometry"] = sh.geometry.mapping(
            next(g for name, g in ski if name == near[0][1]).simplify(0.00002)
        )
        print(
            x["id"][:8],
            result["areas"][:1],
            result["buildings"],
            result["development"],
            result["inside"],
        )
        out[x["id"]] = result
    dump(T / dest, out)


def parts5():
    return {i: sh.geometry.shape(g) for x in parent["covers"] for i, g in zip(x["group"], x["members"])}


def subsets():
    d = start5()
    parts = parts5()
    pairs = {tuple(p) for p in d["edges"] if p[0] in parts and p[1] in parts}
    checks = read(T / "rule10")
    rows = {}
    for x in parent["covers"]:
        if x["status"] != "road review" or checks[x["id"]]["inside"]:
            continue
        for n in (1, 2, 3):
            for group in itertools.combinations(x["group"], n):
                row = rows.setdefault(group, dict(group=group, parents=[]))
                row["parents"].append(x["id"])
    for group, row in rows.items():
        site = sh.union_all([parts[j] for j in group])
        row.update(area=local(site).area, id=m.r.gid(site))
        if sum(p in pairs for p in itertools.combinations(group, 2)) < len(group) - 1:
            row.update(stage="disconnected")
            continue
        if row["area"] < 30000:
            row.update(stage="area", margin=30000 - row["area"])
            continue
        keys = tilekeys(site)
        if not acquire(keys, False):
            row.update(stage="uncached", missing=[k for k in keys if not location5(k).exists()])
            continue
        fit = row["fit"] = fit4(site, keys)
        if "lines" not in fit:
            row.update(stage=fit.get("pending") or fit["reason"])
            continue
        trials = row["trials"] = evaluate(site, keys, fit)
        row["stage"] = trials[0]["status"]
        print(group, row["stage"], trials[0]["median"], flush=True)
        dump(T / "partial", list(rows.values()))
    dump(T / "subsets", list(rows.values()))


def basepoints():
    pts = {tuple(t["base"]["point"]) for x in parent["covers"] for t in x["native"]}
    for x in read(T / "subsets"):
        for t in x.get("trials", []):
            pts.add(tuple(x["fit"]["lines"][t["indices"][0]]["line"][0]))
    return sorted(pts)


def roads5():
    start5()
    pts = basepoints()
    allkeys = set()
    for pt in pts:
        allkeys.update(m.road_keys(pt, 3800))
    xy = local(sh.points(pts))
    tree = sh.STRtree(xy)
    work = sorted((h.window(k).distance(xy[tree.nearest(h.window(k))]), k) for k in allkeys)
    for rad in (1002, 2100, 2750, 3400, 3800):
        keys = [k for dist, k in work if dist <= rad]
        fetch5(keys)
        valid = [k for k in keys if location5(k).exists()]
        roads = [(g, kind, k) for k in valid for g, kind in m.roads(k)]
        if not roads:
            continue
        rt = sh.STRtree([g for g, kind, k in roads])
        idx = rt.nearest(xy)
        dist = sh.distance(xy, rt.geometries[idx])
        print(rad, len(pts), min(dist), max(dist), flush=True)
        if max(dist) < rad - 2:
            break
    ways = {}
    for i, t, line in load("local"):
        if t.get("highway"):
            ways["osm/" + str(i)] = (local(line), t["highway"])
    for k in valid:
        f = location5(k)
        if f.stat().st_size:
            for j, feat in enumerate(read(f)["features"]):
                if feat["geometry"]["type"] != "LineString":
                    continue
                ways[k + "/" + str(j)] = (
                    local(sh.geometry.shape(feat["geometry"])),
                    feat["properties"].get("rdCtg"),
                )
    wk = list(ways)
    wt = sh.STRtree([ways[k][0] for k in wk])
    omitted = [h.window(k) for k in allkeys if k not in set(valid)]
    mt = sh.STRtree(omitted)
    result = {}
    used = set()
    for pt, p, j, r in zip(pts, xy, idx, dist):
        near = {
            wk[n]: p.distance(wt.geometries[n]) for n in wt.query(p, predicate="dwithin", distance=1000)
        }
        used.update(near)
        gap = min(3798, p.distance(omitted[mt.nearest(p)]) - 2) if omitted else 3798
        g, kind, k = roads[j]
        result[str(list(pt))] = dict(
            m=r,
            kind=kind,
            key=k,
            point=list(geo(sh.ops.nearest_points(p, g)[1]).coords[0]),
            lower=max(0, min(r, gap)),
            exact=bool(gap >= r),
            ways=near,
        )
    print("exact", sum(t["exact"] for t in result.values()), "near", len(used))
    dump(
        T / "roads5",
        dict(
            data=result,
            ways={
                k: dict(
                    kind=ways[k][1],
                    status="unknown",
                    source="official road search",
                    line=list(geo(ways[k][0]).coords),
                )
                for k in sorted(used)
            },
            pins={k: m.digest(location5(k)) for k in valid},
        ),
    )


def control5():
    start5()
    ledger = read(LEDGER4)
    result = {}
    for x in parent["covers"]:
        g = shape5(x)
        t = x["trial"]
        src = source(g, x["keys"])
        with patch.object(old.batch, "raw", lambda bounds: src):
            vote = r3.vote(g, dict(lines=[x["lift"]]))[0]
        assert vote["drops"] == t["drops"] and vote["base"] == t["base"]
        result[x["id"]] = [vote["median"], vote["p25"], vote["votes"]]
        print(x["id"][:8], result[x["id"]], flush=True)
    for i, t in parent["misses"].items():
        assert ledger["replay"]["returns"][i] == t["drops"]
        assert np.median(t["drops"]) == t["median"] and np.percentile(t["drops"], 25) == t["p25"]
    dump(T / "controls5", result)


def choose():
    d = start5()
    rd = read(T / "roads5")["data"]
    for x in parent["covers"]:
        assert rd[str(x["trial"]["base"]["point"])]["m"] == x["road"]["m"]
    rows = read(T / "subsets")
    pts = basepoints()
    old.d["cells"] = set(old.d["cells"]) | {m.opp.snow.mesh_code(*p[::-1]) for p in pts}
    parts = parts5()
    choices = []
    for x in rows:
        if not x.get("trials"):
            continue
        lines = x["fit"]["lines"]
        g = sh.union_all([parts[i] for i in x["group"]])
        for t in x["trials"]:
            line = lines[t["indices"][0]]
            p = line["line"][0]
            b = t["base"] = snow4(p, line["base_m"])
            road = rd[str(p)]
            assert road["exact"] and road["m"] > 1000
            t["roadM"] = road["m"]
            t["outcome"] = (
                "return and road"
                if t["status"] != "pass"
                else "snow and road" if b["live"] != "pass" else "road review"
            )
            t["label"] = old.label(b)
        seq = sorted(
            (t for t in x["trials"] if t["outcome"] == "road review"),
            key=lambda t: (t["roadM"], -t["median"]),
        )
        x["stage"] = "return and road" if not seq else "road review"
        if not seq:
            continue
        src = source(g, tilekeys(g))
        for t in seq:
            line = lines[t["indices"][0]]
            with patch.object(old.batch, "raw", lambda bounds: src):
                vote = r3.vote(g, dict(lines=[line]))[0]
            assert vote["drops"] == t["drops"]
            if vote["status"] != "road pending":
                t["outcome"] = vote["status"]
                continue
            key = x["id"]
            b = t["base"]
            r = rd[str(b["point"])]
            ref = reference(g, tilekeys(g))(b["point"])
            grade = math.degrees(math.atan2(ref["drop"], local(sh.LineString(ref["path"])).length))
            parent0 = next(v for v in parent["covers"] if v["id"] == x["parents"][0])
            choices.append(
                dict(
                    id=key,
                    group=x["group"],
                    lots=[d["ids"][i] for i in x["group"]],
                    members=[sh.geometry.mapping(parts[i]) for i in x["group"]],
                    town=parent0["town"],
                    block=parent0["block"],
                    area=local(g).area,
                    lift=line,
                    grade=grade,
                    trial=vote,
                    road=r,
                    point=b["point"],
                    keys=tilekeys(g),
                    reference=ref,
                )
            )
            print(key[:8], x["group"], t["median"], b["mesh"], r["m"], grade, flush=True)
            break
    dump(T / "subsetResults", rows)
    dump(
        T / "short",
        sorted(
            choices,
            key=lambda x: (
                x["road"]["m"],
                -x["trial"]["median"],
                not 15 <= x["grade"] <= 25,
                len(x["lots"]),
            ),
        ),
    )


def routes5():
    folder = Path.home() / ".cache/snowrecon/story/access"
    access = old.report.prior.access
    access.sources(folder)
    group = read(T / "short")
    table = access.build(
        folder,
        [("p1-wholesite", [[x["id"], None, None, sh.geometry.mapping(shape5(x))] for x in group])],
    )
    starts = {}
    ends = {}
    for x in group:
        key = x["id"]
        x["travel"] = getting_there(shape5(x), table, key)
        starts[key] = ends[key] = x["point"]
        for k, i in zip(x["travel"], [0, 1, 3, 5, 6, 9, 10]):
            ends[key + "/" + k] = table["points"][table["plots"][key][2 * i]][-2:]
        ends[key + "/gate"] = x["road"]["point"]
    ways = pickle.loads((T / "network").read_bytes())
    ids, hw, one, seq = zip(*ways)
    del ways
    counts = np.array(list(map(len, seq)))
    nodes = np.array([p for a in seq for p in a])
    del seq
    xy = np.column_stack(core.transformer(4326, 32654)(*nodes[:, 1:].T))
    names, idx, inv = np.unique(nodes[:, 0].astype(np.int64), return_index=True, return_inverse=True)
    del nodes
    u = np.arange(len(xy))
    keep = np.ones(len(xy), bool)
    keep[counts.cumsum() - 1] = False
    u = u[keep]
    wayidx = np.repeat(np.arange(len(ids)), counts - 1)
    a, b = xy[u], xy[u + 1]
    p = xy[idx]
    u, v = inv[u], inv[u + 1]
    delta = b - a
    length = np.linalg.norm(delta, axis=1)
    # Insert snap points into their actual edge. Shared IDs alone join ways.
    cuts = collections.defaultdict(list)
    snap = {}
    extra = []
    for k, ll in ends.items():
        q = local(sh.Point(ll))
        q = np.array(q.coords[0])
        hits = np.flatnonzero(
            (np.abs(a[:, 0] - q[0]) < 5000) & (np.abs(a[:, 1] - q[1]) < 5000) & (length > 0)
        )

        t = np.clip(((q - a[hits]) * delta[hits]).sum(1) / length[hits] ** 2, 0, 1)
        foot = a[hits] + t[:, None] * delta[hits]
        dist = np.linalg.norm(q - foot, axis=1)
        i = dist.argmin()
        j = hits[i]
        node = u[j] if t[i] == 0 else v[j] if t[i] == 1 else len(p) + len(extra)
        if node >= len(p):
            extra.append(foot[i])
            cuts[j].append((t[i], node))
        snap[k] = dict(node=int(node), metres=float(dist[i]), point=ll, way=ids[wayidx[j]])
    p = np.vstack([p, *extra])
    links = []
    mask = np.ones(len(u), bool)
    for j, c in cuts.items():
        mask[j] = False
        path = [u[j]] + [i for t, i in sorted(c)] + [v[j]]
        links.extend((s, t, wayidx[j]) for s, t in zip(path, path[1:]))
    a0, b0, w0 = np.array(links).T
    u = np.r_[u[mask], a0]
    v = np.r_[v[mask], b0]
    wayidx = np.r_[wayidx[mask], w0]
    direction = np.array(one)[wayidx]
    src = np.r_[u[direction >= 0], v[direction <= 0]]
    dst = np.r_[v[direction >= 0], u[direction <= 0]]
    w = np.r_[wayidx[direction >= 0], wayidx[direction <= 0]]
    keys, first = np.unique(src * len(p) + dst, return_index=True)
    src, dst, w = src[first], dst[first], w[first]
    graph = csr_matrix((np.linalg.norm(p[src] - p[dst], axis=1), (src, dst)), shape=(len(p), len(p)))
    result = {}
    for label in starts:
        start = snap[label]["node"]
        dist, prev = dijkstra(graph, indices=start, return_predecessors=True)
        result[label] = {}
        for k, x in snap.items():
            if not k.startswith(label + "/"):
                continue
            end = x["node"]
            if not np.isfinite(dist[end]):
                result[label][k.split("/")[-1]] = dict(reason="no directed path to closest mapped edge")
                continue
            path = [end]
            while path[-1] != start:
                path.append(int(prev[path[-1]]))
            path = path[::-1]
            ll = np.column_stack(core.transformer(32654, 4326)(*p[path].T)).tolist()
            edges = w[np.searchsorted(keys, np.array(path[:-1]) * len(p) + path[1:])]
            segments = []
            for i, j in enumerate(edges):
                if not segments or segments[-1]["way"] != ids[j]:
                    segments.append(
                        dict(
                            way=ids[j],
                            highway=hw[j],
                            start=i,
                            end=i + 1,
                            status="unknown",
                            source="hokkaido.pbf",
                        )
                    )
                else:
                    segments[-1]["end"] = i + 1
            result[label][k.split("/")[-1]] = dict(
                metres=float(dist[end]),
                connectors=[snap[label]["metres"], x["metres"]],
                line=ll,
                segments=segments,
            )
        print(label, [(k, x.get("metres")) for k, x in result[label].items()], flush=True)

    for x in group:
        x["route"] = result[x["id"]]
        for k, v in x["route"].items():
            v["target"] = ends[x["id"] + "/" + k]
        print(x["id"][:8], x["route"]["gate"].get("connectors"))
    dump(T / "routed", group)


def access5(x):
    gate = x["route"]["gate"]
    return local(sh.LineString([x["point"], *gate["line"], gate["target"]]))


def paths5(x):
    return dict(
        base=local(sh.Point(x["point"])),
        lift=local(sh.LineString(x["lift"]["line"])),
        descent=local(sh.LineString(x["trial"]["reference"])),
        access=access5(x),
    )


def box5(x, radius):
    return geo(sh.union_all(list(paths5(x).values())).buffer(radius).envelope)


def coverage():
    start5()
    for x in read(T / "routed")[:3]:
        keys = tilekeys(box5(x, 500))
        fetch5(keys)
        print(x["id"][:8], len(keys), flush=True)
