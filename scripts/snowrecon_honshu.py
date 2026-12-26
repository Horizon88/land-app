"""Build Honshu lifecycle leads. Only public OSM geometry and AMX shapes leave the cache."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re

import numpy as np
import shapely as sh
from shapely.affinity import scale
from shapely.geometry import LineString, Polygon, mapping, shape

import snowrecon_context as context
import snowrecon_terrain as terrain
from snowrecon_inputs import payload, stamped
from snowrecon_shard import encode

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
DATA = ROOT / "data"
CACHE = Path(os.environ.get("SNOWRECON_HONSHU_CACHE", "/tmp/sr-honshu"))
BOXES = ("37.5,138.5,41.4,142.2", "35.8,137.5,37.5,139.8")
CODES = ("02", "03", "04", "05", "06", "07", "15", "20")
CLAUSES = ('["disused:landuse"=winter_sports]', '["abandoned:landuse"=winter_sports]',
           '[landuse=winter_sports][disused=yes]', '[landuse=winter_sports][abandoned=yes]',
           '["disused:aerialway"]', '["abandoned:aerialway"]')
# Planner floor in metres, never a score.
HONSHU_MIN_TOP_M = 800


def floor():
    evidence = DATA / "snowrecon_snowline.json"
    if evidence.exists():
        regional = json.loads(evidence.read_bytes())["regions"]["Tohoku"]["floor_m"]
        if regional is not None:
            return regional
    model = os.environ.get("SNOWRECON_MODEL")
    # score.cfg reads config.json. Mirror its 2026-12-23 JP entry for offline rebuilds.
    floors = json.loads((Path(model) / "config.json").read_bytes())["floor_m"] if model else {"JP": 100}
    return next((floors[k] for k in ("Honshu", "Japan", "JP") if k in floors), HONSHU_MIN_TOP_M)


def query(key, q):
    path = CACHE / (key + ".json")
    if not path.exists():
        result = context.overpass(q, timeout=120)
        if result.get("remark") or not result["elements"]:
            raise ValueError("Incomplete Overpass query " + key)
        path.write_bytes(encode(result))
    return json.loads(path.read_bytes())["elements"]


def seeds():
    ways = {}
    station = None
    for i, bounds in enumerate(BOXES):
        clauses = "".join(f"nwr{t}({bounds});" for t in CLAUSES)
        for e in query(str(i), '[out:json][timeout:100];(' + clauses +
                       'node[railway=station][name="盛岡"](39,140,40,142););out geom;'):
            if e["type"] == "node" and e["id"] == 3647437876 and e["tags"]["name"] == "盛岡":
                station = e["lat"], e["lon"]
            if e["type"] == "way":
                ways[e["id"]] = e
    if not station:
        raise ValueError("Missing Morioka station")
    return ways, station


def groups(ways):
    parts = []
    for key, e in sorted(ways.items()):
        tags = e["tags"]
        kind = tags.get("disused:aerialway") or tags.get("abandoned:aerialway")
        if kind in ("station", "pylon"):
            continue
        xy = [(p["lon"], p["lat"]) for p in e["geometry"]]
        g = LineString(xy) if kind else Polygon(xy).buffer(0)
        name = next((tags[k] for k in ("name", "disused:name", "was:name") if tags.get(k)), None)
        parts.append((key, g, name))
    while parts:
        group = [parts.pop(0)]
        for _, g, _ in group:
            local = lambda geom: context.to_metres(geom, g.centroid.y, g.centroid.x)
            a = local(g)
            for part in parts.copy():
                if a.distance(local(part[1])) <= 1000:
                    group.append(part)
                    parts.remove(part)
        group.sort()
        lifts = [g for _, g, _ in group if g.geom_type == "LineString"]
        areas = [g for _, g, _ in group if g.geom_type != "LineString"]
        if areas:
            footprint = sh.union_all(areas)
        else:
            lines = sh.union_all(lifts)
            sx = 111320 * np.cos(np.radians(lines.centroid.y))
            metres = scale(lines, sx, 110540, origin=(0, 0))
            footprint = scale(metres.buffer(150), 1/sx, 1/110540, origin=(0, 0))
        name = next((n for _, g, n in group if n and g in areas), None)
        yield dict(osm_ids=[k for k, _, _ in group], name=name or next((n for _, _, n in group if n), None),
                   lifts=[mapping(g) for g in lifts], footprint=mapping(footprint))


def heights(site):
    samples = terrain.elevation_grid(shape(site["footprint"]))
    if samples is None:
        raise ValueError(f"Missing GSI data {site['osm_ids']}")
    z, inside, _, _, _, inverse, project = samples
    peak = float(z[inside].max())
    ends = [line["coordinates"][i] for line in site["lifts"] for i in (0, -1)]
    if ends:
        x, y = project(np.asarray(ends)).astype(int).T
        h = z[y, x]
        lon, lat = ends[h.argmax()]
        base, top = float(h.min()), float(h.max())
    else:
        y, x = np.unravel_index(np.where(inside, z, -np.inf).argmax(), z.shape)
        lon, lat = inverse(np.array([[x+.5, y+.5]]))[0]
        base, top = float(z[inside].min()), peak
    site.update(base_m=round(base), top_m=round(top), peak=round(peak), lat=lat, lon=lon)
    print(site["osm_ids"][0], site["name"], site["top_m"], lat, lon, flush=True)
    return site


def candidates():
    ways, station = seeds()
    ids = ",".join(map(str, ways))
    codes = "|".join(CODES)
    allowed = query("area", f'[out:json][timeout:90];area["ISO3166-2"~"^JP-({codes})$"]->.p;'
                    f'way(id:{ids})(area.p);out ids;')
    sites = list(groups({e["id"]: ways[e["id"]] for e in allowed}))
    with ThreadPoolExecutor(5) as pool:
        for site in pool.map(heights, sites):
            if site["top_m"] >= floor():
                site["morioka_km"] = round(context.hav_km(station, (site["lat"], site["lon"])), 1)
                yield site


def tiles(g):
    from snowrecon_outlines import xyz
    w, s, e, n = g.bounds
    a, b = xyz(n, w, 14)
    c, d = xyz(s, e, 14)
    return {(x, y) for x in range(a, c+1) for y in range(b, d+1)}


def fude(key):
    from snowrecon_legacy import Reader, read_range, tile
    path = CACHE / ("amx-%s-%s.json" % key)
    if not path.exists():
        geometries = [mapping(g.buffer(0)) for _, g in tile(Reader(read_range), *key) if g]
        path.write_bytes(encode(geometries))
    return [shape(g) for g in json.loads(path.read_bytes())]


def fetch_tiles(sites):
    keys = sorted(set.union(*(tiles(shape(s["footprint"]).buffer(.004)) for s in sites)))
    print(len(keys), "AMX tiles", flush=True)
    with ThreadPoolExecutor(6) as pool:
        for key, result in zip(keys, pool.map(fude, keys)):
            print(key, len(result), flush=True)


def forest_layers(sites):
    import snowrecon_forest as forest
    mask = sh.union_all([shape(s["footprint"]).envelope.buffer(.09) for s in sites])
    sh.prepare(mask)
    layers = {}
    for kind in ("kokuyu", "hoan"):
        path = CACHE / (kind + ".json")
        if not path.exists():
            geoms = []
            for code in CODES:
                source = Path(forest.A13_DIR) / f"A13-15_{code}_GML.zip"
                geoms.extend(forest.load_kind(source, kind, mask))
            path.write_bytes(encode([mapping(g) for g in geoms]))
        layers[kind] = forest.index_of([shape(g) for g in json.loads(path.read_bytes())])
    return layers


def road_extract(sites):
    """Optional Geofabrik OSM extracts avoid a separate Overpass request per plot."""
    import osmium
    import snowrecon_routes as routes
    regions = [routes.CACHE / "osm/tohoku.osm.pbf", CACHE / "chubu.osm.pbf"]
    windows = sh.STRtree([shape(s["footprint"]).envelope.buffer(.15) for s in sites])
    roads = [[] for s in sites]
    for path in regions:
        ways = (osmium.FileProcessor(path).with_locations()
                .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
                .with_filter(osmium.filter.TagFilter(*[("highway", k) for k in context.ROADS])))
        for w in ways:
            if len(w.nodes) < 2 or not context.road_ok(w.tags):
                continue
            line = LineString([(n.lon, n.lat) for n in w.nodes])
            for i in windows.query(line):
                roads[i].append(dict(tags={k: w.tags[k] for k in ("highway", "ref", "name") if k in w.tags},
                                     geometry=[dict(lon=x, lat=y) for x, y in line.coords]))
    for s, rows in zip(sites, roads):
        (CACHE / f"roads-{s['osm_ids'][0]}.json").write_bytes(encode(rows))


def outline(site):
    """Require full lift coverage and reject tile-edge fragments."""
    footprint = shape(site["footprint"])
    target = sh.union_all([shape(g) for g in site["lifts"]]) if site["lifts"] else footprint
    keys = tiles(footprint.buffer(.004))
    lots = [g for key in sorted(keys) for g in fude(key)]
    union = sh.union_all([g for g in lots if g.intersects(target)])
    complete = (not union.is_empty and union.covers(target)
                and tiles(union.buffer(.00001)) <= keys)
    plot = union if complete else footprint
    clip = plot.buffer(.004)
    if complete:
        for key in sorted(tiles(clip) - keys):
            lots.extend(fude(key))
    edges = [g.boundary.intersection(clip) for g in lots if g.intersects(clip)]
    lines = sh.union_all(edges).simplify(.000005) if edges else None
    return sh.set_precision(plot, 1e-6), complete, lines


def diagnostics(site, plot, layers):
    import snowrecon_forest as forest
    import snowrecon_routes as routes
    key = site["osm_ids"][0]
    row, _ = forest.measure(site, plot, **layers)
    blocked = any(plot.intersection(g).area > 0 for layer in layers.values()
                  for g in forest.hits(*layer, plot))
    row["base_clear"] = False if blocked else "unverified"
    row["skithru"] = "unverified"  # Cannot subtract prefectural forest from protection forest.
    metric, masks = terrain.grid(plot)
    source = CACHE / f"roads-{key}.json"
    if source.exists():
        roads = json.loads(source.read_bytes())
    else:
        roads = context.fetch_roads(dict(site, id=f"honshu-{key}"))
    roads = [r for r in roads if r["tags"]["highway"] in context.ROADS]
    # Preselect nearby lines before the more expensive local metric projection.
    if roads:
        distances = sh.distance(plot.boundary, [context.line_of(r) for r in roads])
        roads = [r for r, d in zip(roads, distances) if d <= distances.min()*1.4+.001]
    road = context.nearest_road(site, roads, plot) or {}
    routes.CACHE.mkdir(exist_ok=True, parents=True)
    if road:
        routes.prefetch({key: plot}, {key: road["road_pt"]})
    route = routes.calculate(plot, road.get("road_pt")) or dict(cat=None, tracked=None)
    route["road"] = (routes.road_record(plot, road["road_pt"], road["osm_road_class"], "context")
                     if road else {"reason": "no_eligible_road"})
    return row, metric, masks, road, route


def jma_file(name, url):
    path = CACHE / name
    if not path.exists():
        path.write_bytes(terrain.dem.fetch(url))
    return path.read_text()


def snow(site):
    """AMeDAS element 6 = snow depth. Match JMA's separate normals block by name and location."""
    table = json.loads(jma_file("jma.json", "https://www.jma.go.jp/bosai/amedas/const/amedastable.json"))

    def distance(key):
        ll = [table[key][k][0]+table[key][k][1]/60 for k in ("lat", "lon")]
        return context.hav_km((site["lat"], site["lon"]), ll)

    key = min((k for k, t in table.items() if t["elems"][5] == "1"), key=distance)
    st = table[key]
    site.update(amedas_id=key, amedas_max_cm=None, station=st["kjName"])
    root = "https://www.data.jma.go.jp/stats/etrn/"
    prec = key[:2]
    try:
        page = jma_file("pref"+prec, root+"select/prefecture.php?prec_no="+prec)
        for spec in re.findall(r"viewPoint\('([^)]*)'\)", page):
            kind, block, name, _, d, m, e, n, *_ = spec.split("','")
            if name != st["kjName"] or [int(d), float(m)] != st["lat"] or [int(e), float(n)] != st["lon"]:
                continue
            source = "amd" if kind == "a" else "sfc"
            page = jma_file("normal-"+key, root+f"view/nml_{source}_ym.php?prec_no={prec}"
                            f"&block_no={block}&year=&month=&day=&view=")
            annual = re.search(r'<th scope="row">年</th>(.*?)</tr>', page)
            if annual and "最深積雪" in page:
                cells = re.findall(r"<td[^>]*>(.*?)</td>", annual[1])
                idx = {"amd": 7, "sfc": 14}[source]
                if len(cells) == {"amd": 8, "sfc": 19}[source] and cells[idx].strip().isdigit():
                    site["amedas_max_cm"] = int(cells[idx])
            break
    except OSError as exc:
        print("JMA unavailable", key, exc)


def assign_ids(sites, previous):
    """Allocate once by OSM order. Never silently split, merge or recycle a saved ID."""
    owners = {k: r["snowrecon_id"] for r in previous for k in r["osm_ids"]}
    serial = max((int(pid[4:]) for pid in owners.values()), default=0)
    used = set()
    for s in sorted(sites, key=lambda s: min(s["osm_ids"])):
        matches = {owners[k] for k in s["osm_ids"] if k in owners}
        if len(matches) > 1 or matches & used:
            raise ValueError("OSM split or merge needs review")
        if matches:
            pid = matches.pop()
        else:
            serial += 1
            pid = f"HON-{serial:03d}"
        used.add(pid)
        s["id"] = pid
    if set(owners.values()) - used:
        raise ValueError("Refusing to drop a published site")


def collection(features):
    return dict(type="FeatureCollection", features=features)


def card(site, complete, forest, road):
    from snowrecon_merge import maps_url
    pid = site["id"]
    fields = {k: site[k] for k in ("osm_ids", "name", "lat", "lon", "base_m", "top_m",
                                   "morioka_km", "amedas_id", "amedas_max_cm")}
    return dict(fields, snowrecon_id=pid, deck="honshu", cf="Japan", rg="Honshu", tp="land",
                rb="src:snowrecon", a=pid, u=maps_url(site["lat"], site["lon"], pid),
                t="MOJ assembly" if complete else "OSM footprint, not a parcel",
                lift=bool(site["lifts"]), osm_road_m=road.get("osm_road_m"),
                jp_base=forest["base_clear"], jp_skithru=forest["skithru"],
                desc=f"{len(site['lifts'])} disused lifts · footprint high {site['peak']} m · "
                     f"planner floor {floor()} m · AMeDAS {site['station']} · "
                     f"A13 国有林 {forest['kokuyu_pct']}% · 保安林 {forest['hoan_pct']}%")


def build():
    from snowrecon_polygons import feature
    from snowrecon_shard import read_routes, read_terrain, terrain_files, write_routes, write_terrain
    CACHE.mkdir(parents=True, exist_ok=True)
    sites = list(candidates())
    decks = json.loads((DATA / "snowrecon_decks.json").read_bytes())
    assign_ids(sites, [r for r in decks["cards"] if r["deck"] == "honshu"])
    decks["cards"] = [r for r in decks["cards"] if r["deck"] != "honshu"]
    fetch_tiles(sites)
    layers = forest_layers(sites)
    if (CACHE / "chubu.osm.pbf").exists() and any(
            not (CACHE / f"roads-{s['osm_ids'][0]}.json").exists() for s in sites):
        road_extract(sites)
    plots = json.loads((DOCS / "snowrecon_plots.geojson").read_bytes())
    plots["features"] = [f for f in plots["features"] if f["properties"]["deck"] != "honshu"]
    metrics = payload("data/snowrecon_terrain.json", json.loads((DATA / "snowrecon_terrain.json").read_bytes()))
    features = [f for path in terrain_files(DOCS, metrics) if not path.stem.startswith("HON-")
                for f in read_terrain(path)["features"]]
    routes = read_routes(DOCS)
    forests = json.loads((DATA / "snowrecon_forest.json").read_bytes())
    roads = json.loads((DATA / "snowrecon_context.json").read_bytes())
    (DOCS / "snowrecon_lifts").mkdir(exist_ok=True)
    cards = []
    for site in sites:
        pid = site["id"]
        plot, complete, lines = outline(site)
        forests[pid], metrics[pid], masks, roads[pid], routes[pid] = diagnostics(site, plot, layers)
        snow(site)
        cards.append(card(site, complete, forests[pid], roads[pid]))
        plots["features"].append(feature(mapping(plot), dict(id=pid, label=pid, deck="honshu")))
        for kind, g in masks.items():
            features.append(dict(type="Feature", properties={"id": pid, "class": kind}, geometry=g))
        neighbors = []
        if lines is not None and not lines.is_empty:
            neighbors.append(feature(mapping(sh.set_precision(lines, 1e-6)), dict(forest=False)))
        (DOCS / f"snowrecon_neighbors/{pid}.geojson").write_bytes(encode(collection(neighbors)))
        lifts = [feature(dict(type="MultiLineString", coordinates=[g["coordinates"] for g in site["lifts"]]),
                         dict(id=pid))] if site["lifts"] else []
        (DOCS / f"snowrecon_lifts/{pid}.geojson").write_bytes(encode(collection(lifts)))
        print(pid, site["osm_ids"], complete, forests[pid]["base_clear"], flush=True)
    for rank, row in enumerate(sorted(cards, key=lambda r: (-r["top_m"], r["morioka_km"])), 1):
        decks["cards"].append(dict(row, deck_rank=rank))
    (DOCS / "snowrecon_plots.geojson").write_bytes(encode(plots).rstrip())
    for name, value in (("context", roads), ("forest", forests), ("decks", decks)):
        value = stamped(f"data/snowrecon_{name}.json", value)
        (DATA / f"snowrecon_{name}.json").write_text(
            json.dumps(value, ensure_ascii=False, indent=None if name == "context" else 1) + "\n")

    (DATA / "snowrecon_terrain.json").write_bytes(encode(stamped("data/snowrecon_terrain.json", metrics)))
    write_terrain(DOCS, metrics, features)
    write_routes(DOCS, routes)


if __name__ == "__main__":
    build()
