"""Run 150 mapped network and neighbourhood checks for the Uonuma survey."""

from snowrecon_b71_r10_native import *
import snowrecon_hok_b71_r5_a4 as hazard


def extract(zone):
    disk()
    osmfile = Path("/tmp/hbnew/chubu.pbf")
    assert hashfile(osmfile) == "6c8d0bc39a14086bc6b7f20d90e6af75b05f1c274d880f629881e355feb566c2"
    local = []
    rows = []
    box = zone.envelope.buffer(0.12)
    cx, cy = zone.centroid.coords[0]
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
        if not (abs(p.lon - cx) < 1.25 and abs(p.lat - cy) < 1.25):
            continue
        h = w.tags.get("highway")
        ok = h in hazard.m.few.b.routes.ROADS | {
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


def nearby(g):
    return [
        (t["properties"].get("name") or "Unnamed area", sh.force_2d(shape(t["geometry"])))
        for t in read(SKI)["features"]
        if t["properties"].get("status") == "operating"
        and t.get("geometry")
        and shape(t["geometry"]).intersects(g.envelope.buffer(0.3))
    ]


def routed(q, rd):
    h = q["shape"]
    d = read(T / ("result" + h))
    t = d["votes"][rd["index"]]
    x = dict(
        id=h,
        point=rd["base"],
        trial=t,
        lift=d["lines"][rd["index"]],
        road=rd,
        keys=q["keys"],
        members=list(map(mapping, lots(q["k"])[q["group"]])),
    )
    write(T / "short", [x])
    with patch.object(v, "resorts", lambda: nearby(site(q))):
        v.resort([x])
    v.routes5()
    x = read(T / "routed")[0]
    for route in x["route"].values():
        for seg in route.get("segments", []):
            seg["source"] = "Chubu OSM"
    write(T / "routed", [x])


def cover(ll):
    if not ll:
        return np.array([]), None
    url = read(v.m.inp.R144)["snow"]["cover"][0]["url"].replace("N42E138", "N36E138")
    asset = {
        "href": url,
        "header": 262144,
        "proj:transform": [1 / 12000, 0, 138, 0, -1 / 12000, 39],
        "raster:bands": [{}],
    }
    assert all(138 <= x < 141 and 36 <= y < 39 for x, y in ll)

    def get(*args):
        disk()
        return hazard.window(*args)

    with patch.object(hazard.melt, "window", get), patch.object(
        hazard.melt.Image, "MAX_IMAGE_PIXELS", 1400000000
    ):
        return hazard.melt.pixels(asset, np.asarray(ll), True)


def catchment():
    setup()

    def fetch(keys):
        disk()
        n.tiles.acquire(keys)

    with patch.object(hazard, "start5", setup), patch.object(hazard, "fetch5", fetch), patch.object(
        hazard, "cover", cover
    ):
        hazard.execute()


def numbers(q):
    src = verified(read(CENSUS)["towns"][q["k"]]["file"])
    g = site(q)
    area = g.envelope.buffer(0.06)
    sh.prepare(area)
    # Retain numbers only for subsequent crossing tests, never address fields.
    table = {}
    for part, props in v.m.few.b.whole_lots(v.m.r.v.fringe.stream(src)):
        if area.intersects(part):
            table[v.m.few.c.digest(part)] = props["地番"]
    write(T / "numbers", table)


def neighbourhood(q, x, cat):
    k = q["k"]
    g = site(q)
    m = v.local(g)
    allparts = whole(k)
    flags = np.asarray(read(T / ("land" + k))["flags"])
    active = np.flatnonzero(flags == "")
    own = set(active[q["group"]])
    points = x["route"]["gate"]
    paths = v.paths5(x)
    if cat.get("path"):
        paths["cat"] = v.local(sh.LineString(cat["path"]))
    access = paths["access"]
    road = (
        v.local(sh.LineString(points["line"]))
        if len(points["line"]) > 1
        else v.local(sh.Point(points["line"][0]))
    )
    mask = sh.union_all([m.buffer(5.1), access]).envelope.buffer(1)
    hits = sh.STRtree(allparts).query(v.geo(mask), predicate="intersects")
    labels = read(T / "numbers")
    neighbours = {}
    used = []
    for i in sorted(hits):
        raw = allparts[i]
        part = v.local(raw)
        if part.distance(m) > 5 and not part.intersects(access):
            continue
        h = v.m.few.c.digest(raw)
        assert h in labels
        other = m.difference(part) if i in own else m
        cut = part.intersection(other)
        length = part.intersection(access).length
        mapped = part.intersection(road).length
        neighbours[h] = dict(
            number=labels[h],
            member=i in own,
            stop=flags[i] or None,
            area=part.area,
            gap=part.distance(other),
            shared=part.boundary.intersection(other.boundary).length,
            overlap=cut.area,
            strip=bool(cut.area and cut.buffer(-2.5).is_empty),
            narrow=part.buffer(-2.5).is_empty,
            access=length,
            mapped=mapped,
            roles=[j for j, p in paths.items() if p.intersects(part)],
            geometry=mapping(raw),
        )
        if length:
            used.append(part)
    district = v.geo(m.buffer(100).envelope)
    areas = {}
    removed = []
    for name, tree in layers(k[:2], district):
        assert tree is not None
        clipped = v.local(sh.union_all(sh.intersection(tree.geometries[tree.query(g)], g)))
        areas[name] = clipped.area
        if clipped.area:
            removed.append(clipped)
    subsets = []
    for count in (1, 2):
        for group in itertools.combinations(q["group"], count):
            sub = sh.union_all(lots(k)[list(group)])
            span = n.extent(v.local(sub))
            test = dict(group=group, span=span)
            if span >= 300:
                t = measure(
                    dict(k=k, group=list(group), shape=v.m.few.c.digest(sub), keys=v.tilekeys(sub))
                )
                assert t["verdict"] != "road pending"
                test.update(verdict=t["verdict"], reason=t["reason"], margin=t.get("margin"))
            subsets.append(test)
    write(
        T / "neighbours",
        dict(
            lots=neighbours,
            area=m.area,
            clearable=m.difference(sh.union_all(removed)).area,
            overlap=areas,
            unplaced=access.difference(sh.union_all(used)).length,
            subsets=subsets,
        ),
    )


if __name__ == "__main__":
    setup()
    queue = read(CENSUS)["order"] + read(T / "growth")
    good, _ = nearest(queue)
    q = next(t for t in good if t["k"] == "15225")
    for arg in sys.argv[1:]:
        if arg == "extract":
            extract(site(q))
        elif arg == "numbers":
            numbers(q)
        elif arg == "route":
            routed(q, read(T / "roads")[q["shape"]][0])
        elif arg == "hazards":
            catchment()
        elif arg == "neighbours":
            neighbourhood(q, read(T / "routed")[0], read(T / ("haz-" + q["shape"]))["cat"])
        else:
            raise ValueError(arg)
