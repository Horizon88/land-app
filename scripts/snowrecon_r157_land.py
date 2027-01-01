"""Recheck both towns with the Run 156 layers."""

from snowrecon_r157 import *
from snowrecon_r156 import osmium, layers, folder

frozen = read("scripts/snowrecon_r157_subsets.json")
gs = {k: pool[k] for k in frozen["reserve"]}


def masks():
    p = folder / "hokkaido.osm.pbf"
    assert (
        digest(p) == "22298a262208d08ef33dcc3db88101d0239202f3df9e1c89ffe0160e935bde03"
    )
    mask = sh.box(*sh.total_bounds(list(gs.values()))).buffer(0.001)
    features = defaultdict(list)
    for w in (
        osmium.FileProcessor(p)
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(
            osmium.filter.KeyFilter(
                "highway", "waterway", "building", "aerialway", "piste:type", "landuse"
            )
        )
    ):
        if (
            len(w.nodes) < 2
            or not 139.8 < w.nodes[0].lon < 143
            or not 42 < w.nodes[0].lat < 44
        ):
            continue
        line = sh.LineString([(n.lon, n.lat) for n in w.nodes])
        if not mask.intersects(line):
            continue
        t = w.tags
        if t.get("highway") in few.b.routes.ROADS | {
            "track",
            "service",
            "living_street",
        } or t.get("waterway") in {"river", "stream", "canal", "drain", "ditch"}:
            features["strip"].append(line)
        if t.get("piste:type") or t.get("aerialway"):
            features["piste"].append(line)
        if w.is_closed() and len(w.nodes) > 3:
            if t.get("building") not in (None, "no"):
                features["building"].append(sh.make_valid(sh.Polygon(line)))
            if t.get("landuse") == "winter_sports":
                features["resort"].append(sh.make_valid(sh.Polygon(line)))
    assert digest(layers.SKI) == layers.SKI.stem
    features["resort"].extend(
        sh.geometry.shape(f["geometry"])
        for f in read(layers.SKI)["features"]
        if f["geometry"]
        and f["properties"].get("status") == "operating"
        and mask.intersects(sh.geometry.shape(f["geometry"]))
    )
    f = folder / "A13-15_01_GML.zip"
    assert digest(f) == c["sources"][f.name]["sha256"]
    for k in ("hoan", "kokuyu"):
        features[k] = list(layers.load_kind(f, k, mask, simplify=False, windowed=True))
    f = layers.D / "A45shp.zip"
    assert digest(f) == c["sources"][f.name]["sha256"]
    features["A45"] = list(layers.layer(f, mask, code="SectionofUnit"))
    print({k: len(v) for k, v in features.items()})
    save("land157", features)


def screen():
    layers0 = {k: sh.STRtree(v) for k, v in load("land157").items()}
    metric = {k: local(g) for k, g in gs.items()}
    parcels = {}
    zone, blocked = lane8()

    def register(k):
        if k in parcels:
            return not parcels[k]["stops"]
        g = gs[k]
        stops = {}
        if k in blocked or zone.query(metric[k], predicate="intersects").size:
            stops["reserved"] = True
        for label, tree0 in layers0.items():
            if label == "strip":
                continue
            hits = tree0.query(g, predicate="intersects")
            if len(hits):
                cut = local(
                    sh.union_all(
                        [g.intersection(x) for x in tree0.geometries.take(hits)]
                    )
                )
                if cut.area or label == "piste":
                    stops[label] = dict(area=cut.area, length=cut.length)
                if cut.area:
                    width = max(
                        2 * polylabel(v, tolerance=0.0005).distance(v.boundary)
                        for v in sh.get_parts(cut)
                        if v.area
                    )
                    stops[label].update(
                        width=width,
                        pct=100 * cut.area / metric[k].area,
                        review=width <= 5,
                    )
        parcels[k] = dict(
            stops=stops, area=metric[k].area, geometry=sh.geometry.mapping(g)
        )
        return not stops

    for k in list(gs):
        register(k)
    edges = {}
    for town, v in [
        (
            land.gs,
            set(k for lots in scope157["growth"].values() for k in lots)
            | set(scope157["blocks"]["8003"]),
        ),
        (load("geom01205"), scope157["blocks"]["1518"]),
    ]:
        names = list(town)
        arr = local(np.array(list(town.values())))
        tree = sh.STRtree(arr)
        for a in sorted(v):
            g = metric[a]
            edges[a] = {}
            for j in tree.query(g, predicate="dwithin", distance=5):
                b = names[j]
                if a == b:
                    continue
                if b not in metric:
                    gs[b] = town[b]
                    metric[b] = arr[j]
                    register(b)
                h = metric[b]
                gap = g.distance(h)
                cut = g.intersection(h)
                edges[a][b] = dict(
                    gap=gap,
                    edge=g.boundary.intersection(h.boundary).length,
                    area=cut.area,
                    strip=bool(
                        gap
                        and layers0["strip"]
                        .query(geo(sh.shortest_line(g, h)), predicate="intersects")
                        .size
                    ),
                )
    print(
        [
            (k[:8], p["stops"])
            for k, p in parcels.items()
            if p["stops"] and any(k in v for v in scope157["blocks"].values())
        ],
        flush=True,
    )
    dump(T / "land", dict(parcels=parcels, edges=edges))


if __name__ == "__main__":
    masks()
    screen()
