"""Bound private access by the nearest road inside the permitted land, then route without easements."""

from snowrecon_reach109 import (
    D,
    W,
    prior,
    options,
    key,
    ids,
    read,
    save,
    f,
    sh,
    transform,
    np,
    stage,
    shapes,
    edge,
)
from snowrecon_sweep109 import rt, window, geometry_mask, base_angle
from snowrecon_loop109 import smaller
from rasterio.transform import rowcol


def run():
    stage("private")
    data = read(D / "layouts.json")
    project = f.n.w.projector(-111)[0]
    lots = {k: transform(project, transform(edge.ll, v)) for k, v in shapes().items()}
    roads = f.n.roads(
        sh.geometry.shape(read(W / "native/jobs")["full"]["geometry"]), -111
    )
    zone = sh.union_all(
        [
            transform(project, sh.geometry.shape(v["geometry"]))
            for v in read(D / "title.json").values()
            if "geometry" in v
        ]
    )
    old = transform(
        project, sh.LineString(read(prior / "routes.json")["internal"]["polyline"])
    )
    last = sh.Point(old.coords[-1])
    roots = {
        "original": sh.Point(old.coords[0]),
        "short": sh.Point(project(*data[key]["best"]["bottom"])),
    }
    report = {}
    for k, p in lots.items():
        road = p.intersection(roads)
        report[k] = dict(
            road_m=p.distance(roads),
            inside_length_m=road.length,
            clear_length_m=road.difference(zone).length,
            track_end_to_lot_m=last.distance(p),
            direct_m={
                name: q.distance(road) if not road.is_empty else None
                for name, q in roots.items()
            },
        )
    pair = sh.union_all([lots[i] for i in ids[1:]])
    contact = pair.intersection(roads)
    official = sh.Point(project(*read(prior / "roads.json")["segments"][0]["line"][0]))
    close = sh.shortest_line(last, contact)
    gap = dict(
        designated_m=last.distance(official),
        nearest_m=close.length,
        inside=pair.covers(close),
        overlap_m=close.intersection(zone).length,
        track_overlap_m=old.intersection(zone).length,
    )
    print(report, gap, flush=True)
    save(D / "lots.json", dict(lots=report, gap=gap))
    # For every qualifying road endpoint, even the closest possible private
    # connection is longer than 1 km. No grade assumption is needed for this bound.
    bounds = {}
    for i, k in enumerate(options):
        if not data[k]["within"]:
            continue
        z, t, *_ = window(i)
        term = read(W / "native" / ("clears" + str(i)))["ends"]
        pts = sh.points(
            rt.coords(t * rt.Affine.scale(3), term, (z.shape[0] // 3, z.shape[1] // 3))
        )
        line = sh.union_all([lots[j] for j in data[k]["lots"]]).intersection(roads)
        d = sh.distance(pts, line)
        assert line.is_empty or min(d) > 1000
        bounds[k] = dict(
            count=len(pts),
            nearest_private_m=None if line.is_empty else float(min(d)),
            within_private=0,
            nearest_mapped_m=float(sh.distance(pts, roads).min()),
        )
    save(D / "bounds.json", bounds)
    z, t, job, p, inv = window(list(options).index(key))
    z, t = smaller(z, t)
    private = pair.difference(zone)
    mask = geometry_mask([private], z.shape, t, invert=True)
    _, held = rt.terrain.steep_runs(z, mask & (base_angle(z) > 35), 3)
    mask &= ~held
    a, d, L, g = rt.links(z, mask, private, t)
    ok = abs(g) <= 25
    graph = rt.csr_matrix((L[ok], (a[ok], d[ok])), shape=(z.size, z.size))
    goal = contact.difference(zone)
    allowed = geometry_mask([goal.buffer(2.13)], z.shape, t, invert=True)
    candidates = np.flatnonzero(mask & allowed)
    ends = sh.points(rt.coords(t, candidates, z.shape))
    links = sh.shortest_line(ends, goal)
    valid = sh.covers(private, links) & ~sh.intersects(links, zone)
    candidates = candidates[valid]
    links = links[valid]
    routes = {}
    for name, start in roots.items():
        i = np.ravel_multi_index(rowcol(t, start.x, start.y), z.shape)
        dist, parent = rt.dijkstra(
            graph, indices=i, directed=False, return_predecessors=True
        )
        j = int(np.argmin(dist[candidates] + sh.length(links)))
        end = candidates[j]
        assert np.isfinite(dist[end])
        line = rt.describe(rt.follow(parent, end)[::-1], z, t, private, inv)
        geo = transform(project, sh.LineString(line["polyline"]))
        assert not geo.intersects(zone) and private.covers(geo)
        routes[name] = dict(
            length_m=line["length_m"],
            max_deg=line["max_deg"],
            polyline=line["polyline"],
            gap_m=links[j].length,
            overlap_m=geo.intersection(zone).length,
            road_point=inv(*links[j].coords[-1]),
        )
        print(name, line["length_m"], links[j].length, flush=True)
    save(D / "variants.json", routes)


if __name__ == "__main__":
    run()
