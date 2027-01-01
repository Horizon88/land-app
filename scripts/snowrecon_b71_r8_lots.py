"""Local-only cadastral replay for terrain-ready hills."""

from snowrecon_b71_r8_native import *
import snowrecon_b71_r7_cover as parcel
from snowrecon_b71_r8_hills import windows


def extract8():
    if not (T / "paths").exists():
        (T / "paths").symlink_to(D / "archive-paths.json")
    census = read(C8)["rows"]
    for x in windows():
        k = x["id"]
        if not (T / k).exists() or read(T / k)["verdict"] != "road pending":
            continue
        print(k, x["name"], census[k]["archive"], flush=True)
        if census[k]["archive"] != "now usable" or (T / ("lots-" + k)).exists():
            continue
        assert x["status"] in ("abandoned", "disused")
        parcel.extract(x)
        (T / ("lots" + next(iter(x["towns"])))).replace(T / ("lots-" + k))


if __name__ == "__main__":
    extract8()


def structures8():
    import osmium

    src = Path("/tmp/hbnew/chubu.pbf")
    regions = [
        circle(x)
        for x in points
        if x["id"] in ("B71-R6-105acc07b5fd", "B71-R6-571aa8673811", "B71-R6-df704c5d2784")
    ]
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


def held8():
    raw = subprocess.check_output(
        ["git", "show", "54eb656fc58673ebca5a04e935a75b480ab49ee7:docs/snowrecon_r155.json"]
    )
    held = set(json.loads(raw)["lane8"]["lotHashes"])
    for f, h in read(S8)["files"].items():
        b = subprocess.check_output(["git", "show", BASE + ":" + f])
        assert sha(b) == h
        held.update(m.decode() for m in re.findall(rb"\b[0-9a-f]{64}\b", b))
    return held


def screen():
    osm = read(T / "structures3")
    results = {}
    held = held8()
    for x in windows():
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
        ids = sorted(h for h, t in lots.items() if t["member"] and not t["stop"])
        g = [shape(lots[h]["geometry"]) for h in ids]
        assert len(ids) <= 400
        adj = graph(g)
        counts = Counter(map(len, groups(adj)))
        d.update(
            ids=ids,
            counts=counts,
            osm=osm["pin"],
            edges=[[i, j] for i, a in enumerate(adj) for j in sorted(a) if j > i],
        )
        print(k, len(ids), counts, Counter(t["stop"] for t in lots.values()), flush=True)
    write("docs/snowrecon_b71_r8_lots.json", results)


def test_sets():
    setup()
    data = read("docs/snowrecon_b71_r8_lots.json")
    results = {}
    for k, d in data.items():
        ids = d["ids"]
        if not ids:
            results[k] = dict(audit=[], pins={})
            continue
        g = [shape(d["lots"][h]["geometry"]) for h in ids]
        adj = graph(g)
        whole = sh.union_all(g)
        # Every member contributes exclusive area, so different index sets
        # necessarily represent different unions even with cadastral slivers.
        metres = [core.to_metres(t, 32654) for t in g]
        unique = min(
            t.difference(sh.union_all(metres[:i] + metres[i + 1 :])).area for i, t in enumerate(metres)
        )
        assert unique > 0
        overlap = sum(t.area for t in metres) - sh.union_all(metres).area
        keys = v.tilekeys(whole)
        tiles.acquire(keys)
        assert all(here(t).exists() for t in keys)
        h = ranges(g)
        print(k, len(keys), len(ids), h.count(None), flush=True)
        coords = [core.to_metres(t, 32654) for t in g]
        audit = []
        for row in groups(adj):
            ht = [h[j] for j in row]
            relief = max(z[1] for z in ht) - min(z[0] for z in ht) if all(ht) else None
            if relief is not None and relief < 145:
                audit.append([row, "relief", relief])
                continue
            length = extent(sh.union_all([coords[j] for j in row]))
            if length < 300:
                audit.append([row, "length", length])
            else:
                audit.append([row, "native pending", length])
        print(k, Counter(t[1] for t in audit), flush=True)
        results[k] = dict(
            audit=audit,
            heights=h,
            minExclusiveM2=unique,
            overlapM2=overlap,
            pins={t: hashfile(here(t)) for t in keys},
        )
    write(T / "sets8", results)
