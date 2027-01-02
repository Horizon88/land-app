from layers128 import *
import fiona, heapq, numpy as np
from collections import defaultdict
from shapely.ops import substring

fwd = Transformer.from_crs(4326, 32613, always_xy=True).transform
inv = Transformer.from_crs(32613, 4326, always_xy=True).transform


def shape(k):
    return sh.union_all(
        [
            sh.make_valid(transform(fwd, sh.geometry.shape(x["geometry"])))
            for x in read(m.W / k)
            if x["geometry"]
        ]
    )


def rebuild():
    a = shape("A")
    county = shape("countyLines")
    edges = []
    primary = []
    with fiona.open(
        "zip://" + str(Path.home() / ".cache/snowrecon/us/tl_2025_56007_roads.zip")
    ) as src:
        for r in src.filter(bbox=transform(inv, a).buffer(0.18).bounds):
            if r.properties["MTFCC"] in ["S1100", "S1200", "S1400", "S1500"]:
                edges.append(transform(fwd, sh.geometry.shape(r.geometry)))
                if r.properties["MTFCC"] != "S1500":
                    primary.append(edges[-1])
    roads = sh.union_all(primary)
    target = carbon("native")[0]["terrain"]["road_m"]
    # Search native half-cell centres along the exact distance contour.
    boundary = roads.intersection(a.buffer(300)).buffer(target, quad_segs=128).boundary
    pts = []
    for line in sh.get_parts(boundary):
        for x, y in sh.get_coordinates(sh.segmentize(line, 0.35)):
            pts.extend(
                (round(x - d) + d, round(y - h) + h) for d in [0, 0.5] for h in [0, 0.5]
            )
    p = sh.points(list(set(pts)))
    p = p[sh.covers(a, p)]
    tree = sh.STRtree(sh.get_parts(roads))
    idx, dist = tree.query_nearest(p, return_distance=True)
    hits = p[idx[0][abs(dist - target) < 1e-6]]
    print("matches", len(hits), flush=True)
    (stop,) = sh.get_parts(sh.union_all(hits))
    gap = sh.shortest_line(stop, roads)
    assert abs(gap.distance(county) - 4986.568890823059) < 0.1
    start = gap.coords[-1]
    graph = defaultdict(dict)
    for g in sh.get_parts(sh.union_all(edges)):
        for x, y in zip(g.coords, list(g.coords)[1:]):
            seg = sh.LineString([x, y])
            graph[x][y] = graph[y][x] = seg.length
            if seg.distance(sh.Point(start)) < 0.001:
                for k in [x, y]:
                    graph[start][k] = graph[k][start] = sh.Point(start).distance(
                        sh.Point(k)
                    )
    assert graph[start]
    costs = {start: 0}
    queue = [(0, start)]
    parent = {}
    best = (float("inf"), None)
    while queue:
        dist, k = heapq.heappop(queue)
        if dist != costs[k]:
            continue
        d = county.distance(sh.Point(k))
        best = min(best, (d, k))
        if d <= 5:
            best = (d, k)
            break
        for j, w in graph[k].items():
            if costs.get(j, float("inf")) > dist + w:
                costs[j] = dist + w
                parent[j] = k
                heapq.heappush(queue, (dist + w, j))
    d, k = best
    path = [k]
    while k in parent:
        k = parent[k]
        path.append(k)
    line = sh.LineString(path[::-1])
    archive = carbon("access")
    print(line.length, d, flush=True)
    assert (
        abs(line.length - archive["track_m"]) < 1e-5
        and abs(d - archive["county_gap_m"]) < 0.1
    )
    (m.W / "line").write_text(
        json.dumps(
            [
                sh.geometry.mapping(x)
                for x in [
                    gap,
                    line,
                    sh.shortest_line(sh.Point(line.coords[-1]), county),
                ]
            ]
        )
    )


if __name__ == "__main__":
    rebuild()


def ledger():
    gap, line, last = [sh.geometry.shape(x) for x in read(m.W / "line")]
    archive = carbon("access")
    assert archive == carbon("access", "18cec2c9")
    assert carbon("native")[0]["terrain"] == carbon("native", "18cec2c9")[0]["terrain"]
    layers = {
        k: shape(k)
        for k in [
            "classification",
            "routeLines",
            "countyLines",
            "stateSurface",
            "cases",
        ]
    }
    segments = []

    def add(name, g):
        segments.append(
            dict(
                part=name,
                length_m=g.length,
                from_m=sum(x["length_m"] for x in segments),
                status="unknown",
                winter="unknown",
                jurisdiction="unknown",
                layers={
                    k: dict(
                        distance_m=p.distance(g), overlap_m=g.intersection(p).length
                    )
                    for k, p in layers.items()
                },
            )
        )

    add("return stop to mapped track", gap)
    for s in archive["segments"]:
        add(
            s["classification"],
            substring(line, s["from_m"], s["from_m"] + s["length_m"]),
        )
    add("remaining map gap", last)
    assert len(line.coords) == archive["vertices"]
    assert all(r["layers"]["stateSurface"]["overlap_m"] == 0 for r in segments)
    sources = load("sources")
    sources["EDW"] = dict(
        url="https://apps.fs.usda.gov/arcx/rest/services/EDW/EDW_MVUM_01/MapServer/1/query",
        request=10,
        error="network error",
    )
    m.save("sources", sources)
    m.save(
        "carbon",
        dict(
            outcome="report_ready_with_stated_unknowns",
            terms="terms_unknown",
            glo="unknown",
            prior_sources={
                k: carbon("pages")[k]
                for k in ["glo", "MVUM", "OSV", "county", "county2", "county snow"]
            },
            labels=dict(
                classification="ML",
                countyLines="County Road",
                stateSurface="WYO_StateLand",
                viewer="Land and Lease Map Viewer",
                cases="BLM_Natl_MLRS_LUA_ROW",
            ),
            county_direct_m=4986.568890823059,
            track_m=line.length,
            earlier_distinct_approach=info["rule7"]["approach"],
            segments=segments,
            travel=info["replays"][0]["travel_km"],
            line=sh.geometry.mapping(
                transform(inv, sh.line_merge(sh.MultiLineString([gap, line, last])))
            ),
        ),
    )


def old_chain():
    v = load("carbon")
    earlier = read("data/snowrecon_us_carbon86/road.json")
    g = transform(fwd, sh.LineString(earlier["path"]))
    alt = v["earlier_distinct_approach"]
    assert alt["length_m"] == earlier["length_m"]
    alt.update(
        source="data/snowrecon_us_carbon86/road.json",
        status="unknown",
        winter="unknown",
        state_terms="terms_unknown",
    )
    alt["overlays"] = {}
    for key in ["stateSurface", "cases", "countyLines", "classification"]:
        p = shape(key)
        alt["overlays"][key] = dict(
            overlap_m=p.intersection(g).length, distance_m=p.distance(g)
        )
    print(alt)
    m.save("carbon", v)
