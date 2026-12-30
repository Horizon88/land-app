"""Offline diligence for one held site. No contact, ownership data or gate changes."""

import math, os
from scipy.spatial.distance import pdist
from pathlib import Path
import numpy as np
import shapely as sh
from scipy.ndimage import map_coordinates
from scipy.sparse.csgraph import dijkstra
import snowrecon_honshu_gassan as g
import snowrecon_honshu_rules as rules
import snowrecon_routes as routes
import snowrecon_tbar as lift
from snowrecon_honshu_closed import read, write, belt, inputs, order, OLD

ROOT = OLD / "gassan"
CACHE = Path(os.environ.get("TSUKIOKA_CACHE", Path.home() / ".cache/snowrecon/tsukioka"))
PINS = "scripts/snowrecon_tsukioka_sources.json"
OUT = "docs/snowrecon_tsukioka.json"
STEP = 3


def verify(path, h):
    if belt.digest(path) != h:
        raise ValueError(path)


def vegetation(crs):
    parts = {}
    for f in read(CACHE / "vegetation")["features"]:
        p = f["properties"]
        key = tuple(p[k] for k in ("凡例コード", "凡例名", "作成年度"))
        parts.setdefault(key, []).append(
            g.core.to_metres(sh.make_valid(sh.geometry.shape(f["geometry"])), crs)
        )
    return {k: sh.union_all(v) for k, v in sorted(parts.items())}


def tbar(poly, z, dst):
    def height(xy):
        x, y = ~dst * (xy[..., 0], xy[..., 1])
        return map_coordinates(z, [y - 0.5, x - 0.5], order=1, cval=np.nan)

    found, d = lift.search(poly, height, diagnose=True)
    out = dict(
        fits=bool(found),
        reason=d.get("reason"),
        max_span_m=float(pdist(np.asarray(poly.convex_hull.exterior.coords)).max()),
    )
    if "profile" in d:
        length = d["length"]
        a = np.array(d["profile"])
        gain = float(a[-1] - a[0])
        sides = np.array(d["sides"])
        out.update(
            length_m=length,
            gain_m=gain,
            mean_deg=math.degrees(math.atan2(gain, length)),
            pitch_deg=float(np.degrees(np.arctan(np.diff(a) * ((len(a) - 1) / length))).max()),
            cross_deg=float(
                np.degrees(np.arctan(np.abs(sides[0] - sides[1]) / (2 * lift.CLEARANCE))).max()
            ),
        )
    return out


def extrema(z, mask):
    return [np.unravel_index(np.where(mask, z * sign, np.inf).argmin(), z.shape) for sign in (1, -1)]


def line(path, dst):
    return sh.LineString([dst * (j + 0.5, i + 0.5) for i, j in path])


def route(z, mask, dst, ends, area, limit=25):
    # Edges must stay inside the allowed polygon too, including diagonal steps.
    dem = np.where(mask, z, np.nan)
    graph, ids = routes.grade_graph(dem, STEP, limit)
    start, end = (ids[p] for p in ends)
    sh.prepare(area)
    while True:
        dist, pred = dijkstra(graph, directed=False, indices=start, return_predecessors=True)
        if not np.isfinite(dist[end]):
            return None
        path = [end]
        while path[-1] != start:
            path.append(pred[path[-1]])
        cells = np.column_stack(np.unravel_index(path[::-1], z.shape))
        ls = line(cells, dst)
        if area.covers(ls):
            return cells
        for u, v, a, b in zip(path[::-1], path[-2::-1], cells, cells[1:]):
            if not area.covers(line([a, b], dst)):
                graph[min(u, v), max(u, v)] = 0
        graph.eliminate_zeros()


def efficiency(path, z, dst):
    if path is None:
        return None
    km = line(path, dst).length / 1000
    profile = z[tuple(path.T)]
    rise = float(profile[-1] - profile[0])
    angles = np.degrees(
        np.arctan(np.abs(np.diff(profile)) / (STEP * np.linalg.norm(np.diff(path, axis=0), axis=1)))
    )
    return dict(
        km=km,
        vertical_m=rise,
        round_trip_m_per_km=rise / (2 * km),
        max_deg=float(angles.max()),
        outside_m=0,
    )


def model(use, base, open_ground, through, diagnostic=False):
    crs = g.core.local_crs(use)
    area = g.core.to_metres(use, crs)
    source = belt.surface(use, 17)
    if source[2] != 1:
        raise ValueError("incomplete DEM1A")
    z, dst, inside = g.c.lidar.resample(use, *source[:2], STEP)
    stats, masks = g.c.terrain.diagnose(z, inside, STEP, "DEM1A")
    ends = extrema(z, inside)
    low, top = ends
    ret = masks["return"]
    re = extrema(z, ret)
    geom_only = route(z, inside, dst, ends, area)
    yy, xx = np.indices(z.shape)
    x, y = dst * (xx + 0.5, yy + 0.5)
    clear = area.intersection(open_ground)
    allowed = inside & sh.contains_xy(clear, x, y)
    # If either endpoint is forest, leaving the lots cannot connect the
    # same endpoints over existing mapped open ground either.
    if allowed[low] or allowed[top]:
        raise ValueError("Update the endpoint evidence")
    natural = route(z, allowed, dst, ends, clear)
    result = dict(
        relief_m=float(z[top] - z[low]),
        return_m=float(z[re[1]] - z[re[0]]),
        tbar=tbar(base, z, dst),
        open_endpoints=[bool(allowed[p]) for p in ends],
        cat_open=efficiency(natural, z, dst),
        cat_terrain_only=efficiency(geom_only, z, dst),
    )
    if diagnostic:
        return result
    # The return metric is a connected patch. Trace its shortest shared-edge path
    # between the measured extremal pixels rather than claiming a surveyed trail.
    from scipy.sparse import csr_matrix

    ids = np.arange(z.size).reshape(z.shape)
    edges = []
    for dim in [0, 1]:
        a, b = [np.take(ids, range(k, z.shape[dim] - 1 + k), axis=dim) for k in [0, 1]]
        match = ret.flat[a] & ret.flat[b]
        edges.extend(zip(a[match], b[match]))
    i, j = zip(*edges)
    graph = csr_matrix((np.ones(len(i)), (i, j)), shape=(z.size, z.size))
    _, pred = dijkstra(graph, directed=False, indices=ids[re[0]], return_predecessors=True)
    path = [ids[re[1]]]
    while path[-1] != ids[re[0]]:
        path.append(pred[path[-1]])
    segments = {
        "return": line(np.column_stack(np.unravel_index(path, z.shape)), dst),
        "fall_transect": line(ends, dst),
    }
    if geom_only is not None:
        segments["cat_terrain_only"] = line(geom_only, dst)
    result["lines"] = {}
    for name, ls in segments.items():
        measured = ls.intersection(through).intersection(area)
        length = measured.length
        opened = measured.intersection(open_ground).length
        result["lines"][name] = dict(
            inside_m=length, open_class_m=opened, open_class_share=opened / length if length else None
        )
    result["diagram"] = {
        name: sh.geometry.mapping(g.core.from_metres(ls, crs)) for name, ls in segments.items()
    }
    return result


def run():
    card = read(order.EDGE)["card"]
    base, upper = map(rules.ledger.geometry, card["lots"])
    g.D = ROOT / "inputs"
    hashes = read(g.PINS)["sha256"]
    for name in ("06-09.wkb", "06-10.wkb", "inputs/06.gis"):
        verify(ROOT / name, hashes[name])
    tree, _ = g.forest("06")
    u = g.core.to_metres(upper, 6678)
    clipped = g.core.from_metres(
        u.difference(sh.union_all(tree.geometries[tree.query(u, predicate="dwithin", distance=11)])),
        6678,
    )
    use = base.union(clipped)
    crs = g.core.local_crs(use)

    def metric(p):
        return g.core.to_metres(p, crs)

    def layer(k):
        tree = sh.STRtree(sh.get_parts(sh.from_wkb((ROOT / ("06-" + k + ".wkb")).read_bytes())))
        hit = tree.query(g.core.to_metres(upper, 32654))
        return g.core.from_metres(sh.union_all(tree.geometries[hit]), 32654)

    protected = layer("10")
    plan = layer("09")
    partial = use.difference(protected)
    belt.CACHE = g.D
    belt.OFFLINE_PINS = set()
    for geom in (use, partial):
        for x, y in belt.tiles(geom, 17):
            name = f"dem1a_png-17-{x}-{y}.png"
            verify(g.D / name, hashes["inputs/" + name])
            belt.OFFLINE_PINS.add(name)
    classes = vegetation(crs)
    opened = sh.union_all([poly for k, poly in classes.items() if k[0] == "250200"])
    cover = []
    for lot, p in zip(card["lots"], (base, upper)):
        mapped = []
        for (code, name, year), poly in classes.items():
            size = metric(p).intersection(poly).area
            if size:
                mapped.append(dict(code=code, label=name, created=year, m2=size))
        cover.append(dict(地番=lot["地番"], classes=mapped, plan_m2=metric(p.intersection(plan)).area))
    live = model(use, metric(base), opened, metric(upper))
    test = model(partial, metric(partial), opened, metric(upper), True)
    test["outside_protection_m2"] = metric(upper.difference(protected)).area
    test["model_area_m2"] = metric(partial).area
    return dict(cover=cover, live=live, partial=test)


def road_scan():
    """Public way tags only. Never serialize contributors or unfiltered tags."""
    import osmium

    point = sh.Point(read(order.EDGE)["card"]["cut"]["low"])
    crs = g.core.local_crs(point)
    pt = g.core.to_metres(point, crs)
    ways = (
        osmium.FileProcessor(rules.pinned("tohoku.pbf"))
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(osmium.filter.TagFilter(*[("highway", k) for k in routes.ROADS]))
    )
    rows = []
    for w in ways:
        if len(w.nodes) < 2 or not routes.eligible(w.tags):
            continue
        if not any(abs(n.lon - point.x) < 0.025 and abs(n.lat - point.y) < 0.025 for n in w.nodes):
            continue
        geom = g.core.to_metres(sh.LineString([(n.lon, n.lat) for n in w.nodes]), crs)
        rows.append(
            (pt.distance(geom), w.id, w.tags.get("highway"), w.tags.get("name"), w.tags.get("ref"))
        )
    nearest = min(rows)
    local = min(p for p in rows if p[2] == "residential")
    return [dict(offset_m=m, way=i, highway=k, name=n, ref=r) for m, i, k, n, r in [nearest, local]]


def dossier(data, roads):
    card = read(order.EDGE)["card"]
    base, upper = card["lots"]
    live = data["live"]
    if abs(roads[0]["offset_m"] - card["cut"]["road_m"]) > 1e-6 or roads[0]["highway"] != "motorway":
        raise ValueError("Recheck road identification")
    if live["relief_m"] != card["cut"]["relief_m"] or live["return_m"] != card["cut"]["return_m"]:
        raise ValueError("Different cut footprint")
    if live["cat_open"] or live["tbar"]["fits"] or not live["cat_terrain_only"]:
        raise ValueError("Review transport decision")
    if any(v["open_class_m"] for v in live["lines"].values()):
        raise ValueError("Reconsider canopy classification")
    part = data["partial"]
    protected = card["rule_refresh"]["lots"][1]["areas_m2"]["10"]
    remaining = upper["area_m2"] - protected
    if abs(remaining - part["outside_protection_m2"]) > 1:
        raise ValueError("Protection area mismatch")
    part.update(
        remaining_m2=remaining,
        remaining_pct=100 * remaining / upper["area_m2"],
        combined_before_national_cut_m2=base["area_m2"] + remaining,
        shortfall_m=max(0, 150 - part["return_m"]),
    )

    def decision(verdict, refs, **facts):
        return dict(verdict=verdict, sources=refs.split(), **facts)

    return dict(
        id=card["id"],
        key=card["key"],
        registry="hold",
        pref_forest="verify via registry",
        canopy=decision(
            "forest_glade_unknown",
            "vegetation vinfo mstory",
            cover=data["cover"],
            lines=live["lines"],
            photo_read="Continuous tree cover appears across the upper lot. No continuous open descent or climb is visible. Tree spacing and winter clearance need a field check.",
            capture_date=None,
            tile_modified="2025-08-13",
        ),
        transport=decision(
            "no_confirmed_no_clearing_route",
            "vegetation",
            **{k: v for k, v in live.items() if k != "lines"},
            base_m2=base["area_m2"],
            lift_search_lot=base["地番"],
            travel_only=upper["地番"],
            proposed_works=[],
        ),
        partial=decision("requires_subdivision_or_partial_clearing_review", "pland legal", **part),
        forest=decision(
            "verify via registry",
            "dataset p1 pcat geo geo2 statforest forest5",
            note="District references do not identify these lots. No parcel-level exclusion established.",
        ),
        winter=decision(
            "unknown",
            "plow plowplan plowmap",
            roads=roads,
            road_m=card["cut"]["road_m"],
            note="Town plan names 月岡入間線 and 月岡山岸線. No confirmed connection from either lot to a plowed road.",
        ),
        land=decision(
            "unknown",
            "court auctionsearch sale tb news news2",
            sale="unknown",
            easements="unknown",
            grouping="unknown",
            inquiry=dict(
                status="unsent",
                municipality=card["code"],
                lots=[{k: p[k] for k in ("所在", "地番")} for p in card["lots"]],
                checks=["甲区 区分のみ", "乙区 地上権・分収"],
            ),
        ),
    )


IMAGE = "docs/evidence/tsukioka-z17.jpg"


def diagram(lines, card):
    """Derived illustration only. All lengths are measured on the projected grid."""
    from PIL import Image, ImageDraw
    from io import BytesIO

    tiles = read("scripts/snowrecon_honshu_edge_sources.json")["aerial"]
    keys = [tuple(map(int, k[:-4].split("/"))) for k in tiles]
    left, top = np.min(keys, axis=0)[1:]
    right, bottom = np.max(keys, axis=0)[1:]
    image = Image.new("RGB", (256 * (right - left + 1), 256 * (bottom - top + 1)))
    for k, (_, x, y) in zip(tiles, keys):
        name = CACHE / k.replace("/", "-")
        verify(name, tiles[k])
        with Image.open(name) as part:
            image.paste(part, (256 * (x - left), 256 * (y - top)))
    draw = ImageDraw.Draw(image)

    def stroke(coords, color, width):
        pixels = [
            (
                ((x + 180) / 360 * 2**17 - left) * 256,
                ((1 - math.asinh(math.tan(math.radians(y))) / math.pi) * 2**16 - top) * 256,
            )
            for x, y in coords
        ]
        draw.line(pixels, fill="#182021", width=width + 2)
        draw.line(pixels, fill=color, width=width)

    for p in card["lots"]:
        stroke(p["geometry"]["coordinates"][0], "white", 3)
    for key, color in [("cat_terrain_only", "#ffb744"), ("return", "#51ffff")]:
        stroke(lines[key]["coordinates"], color, 5)
    buf = BytesIO()
    image.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def build():
    pins = read(PINS)
    if any(
        not m["modified"].startswith("Wed, 13 Aug 2025")
        for k, m in pins["sources"].items()
        if k.endswith(".jpg")
    ):
        raise ValueError("Review GSI tile dates")
    for name, meta in pins["sources"].items():
        if "sha256" in meta:
            verify(CACHE / name, meta["sha256"])
    verify(CACHE / "roads.json", pins["road_result_sha256"])
    if read(CACHE / "vegetation")["properties"]["exceededTransferLimit"]:
        raise ValueError("incomplete vegetation query")
    data = run()
    image = diagram(data["live"].pop("diagram"), read(order.EDGE)["card"])
    report = dossier(data, read(CACHE / "roads.json"))
    report["evidence"] = {
        k: pins["sources"][k]["url"]
        for item in report.values()
        if isinstance(item, dict)
        for k in item["sources"]
    }
    report["osm"] = pins["roads"]
    return report, image


def check(d):
    from hashlib import sha256

    if (
        d["registry"] != "hold"
        or d["pref_forest"] != "verify via registry"
        or d["land"]["inquiry"]["status"] != "unsent"
    ):
        raise ValueError("hold")
    if d["transport"]["proposed_works"] or d["transport"]["cat_open"] or d["transport"]["tbar"]["fits"]:
        raise ValueError("no clearing")
    if d["partial"]["verdict"] != "requires_subdivision_or_partial_clearing_review":
        raise ValueError("diagnostic only")
    verify(inputs.ROOT / PINS, REVIEWED_SOURCES)
    if sha256(order.encode(d).encode()).hexdigest() != REVIEWED:
        raise ValueError("Unreviewed Tsukioka evidence")


REVIEWED_SOURCES = "dafa720261b7fd5a427ac811092b5564fcd0338b5fe56b0ae75ad4f25aebb980"
REVIEWED = "2bbe57700760e53ef4f102b2bdc6850bb587ea49305c77ba02dfb2d5a7daa581"

if __name__ == "__main__":
    import sys

    if "--roads" in sys.argv:
        write(CACHE / "roads.json", road_scan())
    else:
        report, image = build()
        check(report)
        (inputs.ROOT / IMAGE).write_bytes(image)
        write(inputs.ROOT / OUT, inputs.stamped(OUT, report))
