"""Build a local Tohoku network using the same Run 150 access filters."""

from snowrecon_b71_r12_dossier import *
import osmium, pickle


def region_network(k):
    disk()
    gs = lots(k)
    box = sh.box(*sh.total_bounds(gs)).buffer(0.12)
    cx, cy = box.centroid.coords[0]
    osmfile = CACHE / "hok-b71-r10/tohoku.osm.pbf"
    assert hashfile(osmfile) == read(CENSUS)["osm"]["tohoku"]["sha256"]
    rows = []
    local = []
    hazard = previous.hazard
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
    for name, data in [("network", rows), ("local", local)]:
        (T / (name + k)).write_bytes(pickle.dumps(data))


def labels(k):
    src = previous.verified(read(CENSUS)["towns"][k]["file"])
    write(
        T / ("numbers" + k),
        {
            v.m.few.c.digest(part): props["地番"]
            for part, props in v.m.few.b.whole_lots(v.m.r.v.fringe.stream(src))
        },
    )


if __name__ == "__main__":
    for k in sys.argv[1:]:
        region_network(k)
        labels(k)
