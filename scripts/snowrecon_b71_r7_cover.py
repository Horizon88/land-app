"""Resolve numbered lots locally before querying or measuring neighbours."""

from snowrecon_b71_r7_tiles import *
from snowrecon_b71_r7_archives import OUT


def extract(x):
    (code,) = x["towns"]
    a = read(OUT)
    choices = [
        (n, r) for n in a["towns"][code]["choices"] for r in a["files"].get(n, []) if r["matches"]
    ]
    assert len({r["sha256"] for n, r in choices}) == 1
    name, row = choices[0]
    path = Path(read(T / "paths")[row["pathKey"]])
    assert path.name == name and path.stat().st_size == row["size"] and hashfile(path) == row["sha256"]
    whole = [g for g, _ in v.m.few.b.whole_lots(v.m.r.v.fringe.stream(path))]
    g = shape(x["window"])
    crs = core.local_crs(g)
    site = core.to_metres(g, crs)
    lots = {}
    tree = sh.STRtree(whole)
    ix = tree.query(g, predicate="intersects")
    member = sh.union_all([core.to_metres(whole[i], crs) for i in ix])
    for j in sorted(
        {int(i) for a in ix for i in tree.query(whole[a], predicate="dwithin", distance=0.0001)}
    ):
        p = whole[j]
        q = core.to_metres(p, crs)
        dist = member.distance(q)
        if dist <= 5:
            lots[v.m.few.c.digest(p)] = dict(
                member=j in ix,
                gap=dist,
                area=q.area,
                intersection=q.intersection(site).area,
                geometry=mapping(p),
            )
    print(name, len(whole), len(ix), len(lots), site.area, member.intersection(site).area)
    write(T / ("lots" + code), dict(name=name, count=len(whole), lots=lots))


if __name__ == "__main__":
    for x in seeds():
        if (T / x["id"]).exists() and read(T / x["id"])["verdict"] == "road pending":
            extract(x)


def structures():
    import osmium

    p = Path("/tmp/hbnew/chubu.pbf")
    group = read(T / "lots15461")["lots"]
    zone = sh.box(*sh.total_bounds([shape(t["geometry"]) for t in group.values()])).buffer(0.05)
    layers = defaultdict(list)
    for f in (
        osmium.FileProcessor(p)
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(
            osmium.filter.KeyFilter("building", "landuse", "abandoned:building", "disused:building")
        )
    ):
        if not f.is_closed() or len(f.nodes) < 4:
            continue
        if not sh.contains_xy(zone, f.nodes[0].lon, f.nodes[0].lat):
            continue
        if (
            f.tags.get("abandoned:building")
            or f.tags.get("disused:building")
            or f.tags.get("building") in ("ruins", "abandoned", "disused")
        ):
            k = "derelict"
        elif f.tags.get("building") not in (None, "no"):
            k = "building"
        elif f.tags.get("landuse") in ("residential", "winter_sports"):
            k = "development"
        else:
            continue
        layers[k].append(sh.Polygon([(pt.lon, pt.lat) for pt in f.nodes]).buffer(0).wkb_hex)
    write(T / "buildings", dict(pin=hashfile(p), layers=layers))
    print({k: len(vv) for k, vv in layers.items()})


def forest():
    group = read(T / "lots15461")["lots"]
    zone = sh.union_all([shape(v["geometry"]) for v in group.values()])
    pins = read(T / "land15")["pins"]
    layers = {}
    for label, a, suffix in [
        ("protection", "A13", "10.shp"),
        ("national", "A13", "08.shp"),
        ("A45", "A45", "sectionofunit.shp"),
    ]:
        p = resource("15", a)
        assert hashfile(p) == pins[p.name]
        layers[label] = [g.intersection(zone).wkb_hex for g in r.vector(p, zone, suffix)]
    write(T / "forest", layers)


def cover():
    d = read(T / "lots15461")
    b = read(T / "buildings")
    layers = {**read(T / "forest"), **b["layers"]}
    x = next(x for x in seeds() if x["id"] == "B71-R6-ef4c692cb508")
    layers["operating"] = [shape(a["geometry"]).wkb_hex for a in x["near"]]
    rows = d["lots"]
    d["osm"] = b["pin"]
    src = read(SCOPE)

    def reserved(name):
        raw = subprocess.check_output(["git", "show", OTHER + ":" + name])
        assert sha(raw) == src["remote"][name]
        return json.loads(raw)

    held = set(reserved("docs/snowrecon_r153_census.json")["ids"]) | set(
        reserved("docs/snowrecon_r153.json")["hokHashes"]
    )
    assert not set(rows) & held and fingerprint(sorted(held)) == src["heldHash"]
    trees = {k: sh.STRtree([sh.from_wkb(w) for w in wkbs]) for k, wkbs in layers.items()}
    candidates = []
    allmembers = []
    for k, t in rows.items():
        g = shape(t["geometry"])
        t.update(stop=None, layers={})
        for name, tree in trees.items():
            hit = core.to_metres(cut(g, tree.geometries[tree.query(g)]), 32654)
            if not hit.area:
                continue
            strip = hit.buffer(-2.5).is_empty
            t["layers"][name] = dict(m2=hit.area, strip=strip)
            if name == "derelict" or strip and name in ("national", "A45"):
                continue
            if not t["stop"]:
                t["stop"] = name
        if t["member"]:
            allmembers.append(core.to_metres(g, 32654))
            if not t["stop"]:
                candidates.append(allmembers[-1])
    allg = sh.union_all(allmembers)
    eligible = sh.union_all(candidates)
    m = read(T / x["id"])
    gaps = []
    for t in m["votes"]:
        if t["status"] != "road pending":
            continue
        lift = core.to_metres(sh.LineString(m["lines"][t["index"]]["line"]), 32654).buffer(10)
        track = core.to_metres(sh.LineString(t["reference"]), 32654)
        gaps.append(
            dict(
                index=t["index"],
                outsideAllM=track.difference(allg).length,
                outsideEligibleM=track.difference(eligible).length,
                liftGapM2=lift.difference(eligible).area,
            )
        )
    assert len(gaps) == 595 and min(t["outsideAllM"] for t in gaps) > 0
    d.update(
        eligible=len(candidates),
        gaps=gaps,
        reason="Every reference return has a gap even across all intersecting lots. No subset of one to five lots can contain it.",
    )
    print(
        len(candidates),
        Counter(t["stop"] for t in rows.values()),
        min(t["outsideEligibleM"] for t in gaps),
    )
    write(T / "cover", d)
