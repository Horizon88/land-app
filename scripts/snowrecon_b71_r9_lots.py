"""Whole verified lots plus their complete adjoining ring."""

from snowrecon_b71_r9_native import *
from snowrecon_b71_r9_cadastre import verified
from snowrecon_b71_r8_sets import groups, graph


def ring(k, d, route):
    assert not set(read(F)["reserved"]) & set(d["lots"])
    assert xs[k]["status"] in ("abandoned", "disused")
    verified(d["name"])
    line = core.to_metres(sh.LineString(route["lift"]["line"]), 32654)
    track = core.to_metres(sh.LineString(route["vote"]["reference"]), 32654)
    site = sh.union_all([line, track])
    ids = []
    report = {}
    for h, t in d["lots"].items():
        g = core.to_metres(shape(t["geometry"]), 32654)
        report[h] = dict(
            member=t["member"],
            gap=t["gap"],
            area=t["area"],
            stop=t["stop"],
            layers=t["layers"],
            strip=g.buffer(-2.5).is_empty,
            routeM=g.distance(site),
            liftM=g.intersection(line).length,
            returnM=g.intersection(track).length,
        )
        if not t["stop"]:
            ids.append(h)
    ids.sort()
    gs = [shape(d["lots"][i]["geometry"]) for i in ids]
    adj = graph(gs)
    metres = [core.to_metres(g, 32654) for g in gs]
    out = dict(
        name=d["name"],
        count=d["count"],
        lots=report,
        ids=ids,
        edges=[[i, j] for i, a in enumerate(adj) for j in sorted(a) if j > i],
        sets=Counter(map(len, groups(adj))),
    )
    for p, g in [("lift", line), ("return", track)]:
        out[p + "OutsideM"] = g.difference(sh.union_all(metres)).length
    return out


def census():
    results = {}
    for k, d in read(P + "_lots.json").items():
        results[k] = ring(k, d, rows[k])
        print(k, len(results[k]["ids"]), results[k]["sets"], flush=True)
    write(T / "ring", results)


if __name__ == "__main__":
    census()


def subset_bounds(axiom=False):
    setup()
    data = {AX: read(T / "axring")} if axiom else read(T / "ring")
    for k, d in data.items():
        if not d["ids"]:
            continue
        lots = (read(T / "axscreen") if axiom else read(P + "_lots.json")[k])["lots"]
        g = [shape(lots[h]["geometry"]) for h in d["ids"]]
        keys = v.tilekeys(sh.union_all(g))
        if axiom:
            n.tiles.acquire(keys)
        assert all(here(t).exists() for t in keys)
        d["pins"] = {t: hashfile(here(t)) for t in keys}
        h = n.ranges(g)
        m = [core.to_metres(t, 32654) for t in g]
        adjacency = graph(g)
        audit = []
        for group in groups(adjacency):
            z = [h[j] for j in group]
            drop = max(t[1] for t in z) - min(t[0] for t in z) if all(z) else None
            span = n.extent(sh.union_all([m[j] for j in group]))
            audit.append([group, span, drop])
        d.update(heights=h, tests=audit)
        print(
            k,
            len(audit),
            max(a[1] for a in audit),
            max(a[2] or 0 for a in audit),
            sum(l >= 300 and (z is None or z >= 145) for _, l, z in audit),
            flush=True,
        )
    write(T / ("axbounds" if axiom else "bounds"), data)


def extract9(k):
    import snowrecon_b71_r7_cover as cover

    p = T / "paths"
    if not p.exists():
        p.symlink_to(D / "archive-paths.json")
    assert rows[k]["archive"] == "now usable" and xs[k]["status"] in ("abandoned", "disused")
    x = dict(xs[k], window=read(C9)["rows"][k]["window"])
    cover.extract(x)
    f = T / ("lots" + rows[k]["code"])
    d = read(f)
    assert not set(read(F)["reserved"]) & set(d["lots"])
    f.replace(T / ("lots-" + k))


AX = "B71-R6-3c8ed6f366d6"


def structures9():
    import osmium

    src = Path("/tmp/hbnew/chubu.pbf")
    regions = [radius(xs[AX])]
    zone = sh.union_all(regions).buffer(0.06)
    sh.prepare(zone)
    out = defaultdict(list)
    for f in (
        osmium.FileProcessor(src)
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(
            osmium.filter.KeyFilter("building", "landuse", "abandoned:building", "disused:building")
        )
    ):
        if (
            not f.is_closed()
            or len(f.nodes) < 4
            or not sh.contains_xy(zone, f.nodes[0].lon, f.nodes[0].lat)
        ):
            continue
        if (
            f.tags.get("abandoned:building")
            or f.tags.get("disused:building")
            or f.tags.get("building") in ("ruins", "abandoned", "disused")
        ):
            kind = "derelict"
        elif f.tags.get("building") not in (None, "no"):
            kind = "building"
        elif f.tags.get("landuse") in ("residential", "winter_sports"):
            kind = "development"
        else:
            continue
        out[kind].append(sh.Polygon([(q.lon, q.lat) for q in f.nodes]).buffer(0).wkb_hex)
    write(T / "structures3", dict(pin=hashfile(src), layers=out))


def screen():
    osm = read(T / "structures3")
    results = {}
    held = set(read(F)["reserved"])
    for x in [xs[AX]]:
        k = x["id"]
        f = T / ("lots-" + k)
        if not f.exists():
            continue
        pre = x["pref"]
        assert pre in ("15", "20")
        d = read(f)
        results[k] = d
        lots = d["lots"]
        assert not set(lots) & held
        if not lots:
            d.update(status="No intersecting georeferenced lot", ids=[], counts={})
            continue
        zone = sh.union_all([shape(t["geometry"]) for t in lots.values()])
        pins = read(T / ("land" + pre))["pins"]
        layers = {name: [sh.from_wkb(w) for w in group] for name, group in osm["layers"].items()}
        layers["operating"] = [shape(a["geometry"]) for a in x["near"]]
        for name, kind, suffix in [
            ("protection", "A13", "10.shp"),
            ("national", "A13", "08.shp"),
            ("A45", "A45", "sectionofunit.shp"),
        ]:
            path = resource(pre, kind)
            assert hashfile(path) == pins[path.name]
            layers[name] = list(r.vector(path, zone, suffix))
        trees = {n: sh.STRtree(parts) for n, parts in layers.items()}
        for h, t in lots.items():
            g = shape(t["geometry"])
            t.update(stop=None, layers={})
            for n, tree in trees.items():
                hit = core.to_metres(cut(g, tree.geometries[tree.query(g)]), 32654)
                if not hit.area:
                    continue
                strip = hit.buffer(-2.5).is_empty
                t["layers"][n] = dict(m2=hit.area, strip=strip)
                if n == "derelict" or strip and n in ("national", "A45"):
                    continue
                if not t["stop"]:
                    t["stop"] = n
    write(T / "axscreen", results[AX])


def ax_census():
    from snowrecon_b71_r7_report import decide

    d = read(T / AX)
    q = decide(d, read(T / "roads")[AX])
    i = q["index"]
    d.update(vote=d["votes"][i], lift=d["lines"][i])
    write(T / "axring", ring(AX, read(T / "axscreen"), d))


def alignments():
    setup()
    a = read(T / "axbounds")[AX]
    lots = read(T / "axscreen")["lots"]
    for pos, (group, length, drop) in enumerate(a["tests"]):
        if length < 300 or (drop is not None and drop < 145):
            continue
        g = sh.union_all([shape(lots[a["ids"][j]]["geometry"]) for j in group])
        assert g.is_valid
        print(pos, group, length, drop, flush=True)
        d = n.native.measure(dict(xs[AX], window=mapping(g)), dict(geometry=mapping(g)))
        print(
            d["verdict"],
            d.get("reason"),
            d.get("margin"),
            d.get("valid"),
            d.get("pixels"),
            Counter(t["status"] for t in d.get("votes", [])),
            flush=True,
        )
        write(T / ("alignment" + str(pos)), d)
