"""Verify route continuity on the standard analysis grid and the native source."""

from snowrecon_mt96 import (
    D,
    stage,
    lots,
    site,
    ids,
    save,
    read,
    f,
    sh,
    transform,
    edge,
    b,
    patch,
)
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from rasterio.features import geometry_mask
from rasterio.transform import rowcol

rt = f.gate.rt


def routes():
    folder = stage("native")
    k = site["grid"]
    job = read(folder / "jobs")[k]
    epsg, p, inv = rt.project(job)
    project = f.n.w.projector(job["lon"])[0]
    geos = {
        i: transform(project, transform(edge.ll, q))
        for i, q in lots().items()
        if i in ids
    }
    data = read(D / "routes.json")
    road = read(D / "roads.json")["segments"][0]["line"][0]
    original = f.n.audit.analyse

    def capture(info, grid):
        z, t = grid
        raw = original(info, grid)
        mask = geometry_mask([p], z.shape, t, invert=True)
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
        run, steep = rt.terrain.steep_runs(z, mask & (slope > 35), t.a)
        assert run == site["measurement"]["steep_max_run_m"]

        def cell(ll):
            return int(np.ravel_multi_index(rowcol(t, *project(*ll)), z.shape))

        top = cell(data["cat"]["polyline"][-1])
        start = cell(data["return_line"]["polyline"][0])
        end = cell(data["return_line"]["polyline"][-1])
        a, bx, length, grade = rt.links(z, mask & ~steep, p, t)

        def path(first, last, limit):
            ok = np.abs(grade) <= limit
            u, v = a[ok], bx[ok]
            idx = np.r_[u, v]
            dest = np.r_[v, u]
            weight = np.tile(length[ok], 2)
            if first == top:
                weight += 10000 * np.maximum(0, z.flat[dest] - z.flat[idx])
            graph = csr_matrix((weight, (idx, dest)), shape=(z.size, z.size))
            dist, parent = dijkstra(graph, indices=first, return_predecessors=True)
            assert np.isfinite(dist[last])
            route = rt.follow(parent, last)[::-1]
            line = rt.describe(route, z, t, p, inv)
            line["uphill_m"] = float(np.maximum(0, np.diff(z.flat[route])).sum())
            return line

        data["connector"] = path(top, start, 25)
        points = rt.coords(t, np.flatnonzero(mask & ~steep), z.shape)
        nearest = np.argmin(np.linalg.norm(points - np.array(project(*road)), axis=1))
        target = int(np.flatnonzero(mask & ~steep)[nearest])
        data["internal"] = path(end, target, 25)
        out = dict(
            capacity=f.gate.us.capacity(
                raw["reachable_ac"], raw["reachable_vertical_m"]
            ),
            reachable_ac=raw["reachable_ac"],
            reachable_vertical_m=raw["reachable_vertical_m"],
            gap_to_road_m=sh.Point(project(*road)).distance(sh.Point(points[nearest])),
            lots={},
            checks={},
        )
        for i, g in geos.items():
            inside = geometry_mask([g], z.shape, t, invert=True)
            out["lots"][i] = dict(
                low_m=float(z[inside].min()),
                high_m=float(z[inside].max()),
                median_deg=float(np.median(slope[inside])),
                gentle_pct=float(100 * (slope[inside] < 15).mean()),
                return_pct=float(
                    100 * ((slope[inside] >= 15) & (slope[inside] <= 25)).mean()
                ),
                area_m2=g.area,
            )
        for mode, line in data.items():
            geo = transform(project, sh.LineString(line["polyline"]))
            hit = geometry_mask([geo], z.shape, t, invert=True, all_touched=True)
            out["checks"][mode] = dict(
                clear=f.n.clear(line, steep, t, p, project),
                sustained_cells=int(steep[hit].sum()),
                by_lot={i: geo.intersection(g).length for i, g in geos.items()},
            )
        save(D / "verification.json", out)
        save(D / "routes.json", data)
        return raw

    (folder / "results" / k).unlink(missing_ok=True)
    with patch.object(f.n.audit, "analyse", capture):
        b.idaho.b.replay(
            (k, dict(extension=False, county=k, fit=site["fit"]), job["geometry"])
        )


if __name__ == "__main__":
    routes()
