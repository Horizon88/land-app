from collect import *
from shapely.ops import transform
from pyproj import Transformer
from collections import defaultdict
import heapq, fiona, re


def contacts():
    rows = []
    geos = t.shapes()
    for key in ["A", "B", "N1", "N2"]:
        p = projected(geos[key])
        others = t.query(t.COUNTY, "name", transform(t.c.edge.ll, p.buffer(6)).bounds)
        for row in read(W / "block")["contacts"]:
            if row["anchor"] != key:
                continue
            hits = [
                r
                for r, g in others
                if abs(p.distance(projected(g)) - row["gap_m"]) < 1e-6
                and abs(
                    p.boundary.intersection(projected(g).boundary).length
                    - row["edge_m"]
                )
                < 1e-6
                and abs(p.intersection(projected(g)).area - row["overlap_m2"]) < 1e-4
            ]
            flags = {
                bool(
                    re.search(
                        r"UNITED STATES|STATE OF WYOMING|STATE LAND|CARBON COUNTY|BOARD OF LAND|USA FOREST|^USA\b",
                        str(r["name"]).upper(),
                    )
                )
                for r in hits
            }
            klass = (
                "same block"
                if row["same"]
                else (
                    "public"
                    if flags == {True}
                    else "other" if flags == {False} else "unknown"
                )
            )
            rows.append(dict(row, group=klass))
    save(D / "contacts.json", rows)
    print(Counter(r["group"] for r in rows))


def roads(anchor="A", out=D):
    f = Transformer.from_crs(4326, 32613, always_xy=True).transform
    county = sh.union_all(
        [transform(f, sh.geometry.shape(g)) for _, g in read(W / "roads")]
    )
    gap = sh.geometry.shape(read(W / "lines")["connection"])
    start = gap.coords[-1]
    edges = []
    with fiona.open(
        "zip://" + str(t.c.edge.mt.CACHE / "tl_2025_56007_roads.zip")
    ) as src:
        for r in src.filter(bbox=t.shapes()["A"].buffer(0.18).bounds):
            if r.properties["MTFCC"] in ["S1100", "S1200", "S1400", "S1500"]:
                edges.append(transform(f, sh.geometry.shape(r.geometry)))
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
    print(line.length, d)
    chain = []
    inv = Transformer.from_crs(32613, 4326, always_xy=True).transform
    for r, g in t.query(t.COUNTY, "pidn", transform(inv, line.buffer(6)).bounds):
        for seg in sh.get_parts(line.intersection(transform(f, g))):
            if seg.length:
                chain.append(
                    dict(
                        classification=(
                            anchor
                            if r["pidn"] == t.LOTS[["A", "B"].index(anchor)]
                            else "other parcel"
                        ),
                        length_m=seg.length,
                        from_m=min(line.project(sh.Point(pt)) for pt in seg.coords),
                    )
                )
    overlay = {}
    for name, layer in t.c.base.maps().items():
        l = projected(transform(inv, line))
        clip = t.c.base.reg.a.clip(layer, l)
        overlay[name] = l.intersection(clip).length if clip is not None else 0
    save(
        out / "access.json",
        dict(
            track_m=line.length,
            county_gap_m=d,
            segments=sorted(chain, key=lambda r: r["from_m"]),
            agency_m_5070=overlay,
            vertices=len(path),
        ),
    )


if __name__ == "__main__":
    roads()
    contacts()
