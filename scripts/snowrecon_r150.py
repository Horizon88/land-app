"""Road-review survey. No live-policy changes."""

import os

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/sr150")
from snowrecon_r149_a4 import *
import snowrecon_bst as bst
import osmium
from scipy.sparse.csgraph import dijkstra
from scipy.sparse import csr_matrix
from snowrecon_r149_land import survey


def data():
    return read(inp.R149)


def extract():
    belt.guard()
    assert digest(source.OSM) == data()["pins"]["hokkaido.pbf"]["sha256"]
    local = []
    rows = []
    box = sh.box(140.76, 43.02, 140.91, 43.14)
    for w in (
        osmium.FileProcessor(source.OSM)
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
        if not (140.3 < p.lon < 142.15 and 42.45 < p.lat < 43.55):
            continue
        h = w.tags.get("highway")
        ok = h in few.b.routes.ROADS | {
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
        near = 140.7 < p.lon < 141 and 42.98 < p.lat < 43.2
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
                    or (
                        not o
                        and (w.tags.get("junction") == "roundabout" or h == "motorway")
                    )
                )
            )
            rows.append(
                (w.id, h, direction, [(n.ref, *pt) for n, pt in zip(w.nodes, pts)])
            )
    print(len(rows), len(local), flush=True)
    for k, v in [("network", rows), ("local", local)]:
        (T / k).write_bytes(pickle.dumps(v))


def cat():
    d = data()
    allowed = project(
        sh.union_all(
            [
                sh.geometry.shape(d["parcels"][i]["geometry"])
                for i in d["lots"] + list(d["neighbours"])
            ]
        )
    )
    out = {}
    for k, x in d["choices"].items():
        a, b = x["line"]["line"]
        window0 = bst.cat_window(a, b, 32654)
        keys = sorted(r.keys(window0, 17))
        with belt.ThreadPoolExecutor(2) as pool:
            list(pool.map(acquire149, keys))
        with patch.object(lidar, "load", loader):
            src = lidar.surface(window0)
            z, tf, _ = lidar.resample(window0, *src[:2], 3)
        ij = np.indices(z.shape)
        z[~sh.contains_xy(allowed, *(tf * (ij[1] + 0.5, ij[0] + 0.5)))] = np.nan
        xy = sh.get_coordinates(project(sh.LineString([a, b])))
        ends = [tuple(reversed(tuple(map(int, ~tf * tuple(pt))))) for pt in xy]

        def coords(i, j):
            return list(core.transformer(32654, 4326)(*(tf * (j + 0.5, i + 0.5))))

        route = bst.b.routes.measure(z, *ends, 3, 25, coords)
        assert route and route["feasible"]
        path = project(sh.LineString(route["path"]))
        print(
            k,
            route["max_grade"],
            path.length,
            path.difference(allowed).length,
            flush=True,
        )
        assert allowed.covers(path)
        cells = bst.b.routes.shortest_path(z, *ends, 3, 25)
        heights = z[tuple(cells.T)]
        lengths = 3 * np.linalg.norm(np.diff(cells, axis=0), axis=1)
        out[k] = dict(
            route,
            length=float(lengths.sum()),
            maxDegrees=float(
                np.degrees(np.arctan2(np.abs(np.diff(heights)), lengths)).max()
            ),
            snap=np.linalg.norm(
                xy - sh.get_coordinates(path)[[0, -1]], axis=1
            ).tolist(),
            pins={"/".join(map(str, j)): digest(file149(j)) for j in keys},
        )
    dump(T / "cat", out)


if __name__ == "__main__":
    T.mkdir(exist_ok=True)
    cat()
    extract()
