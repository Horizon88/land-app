"""Verify the shorter loop and track economics on each qualifying footprint."""

from snowrecon_sweep109 import (
    rt,
    window,
    stage,
    W,
    D,
    options,
    save,
    read,
    sh,
    np,
    geometry_mask,
    reproject,
    Resampling,
    base_angle,
)
from snowrecon_reach109 import ids, f, key, prior, b, transform
from scipy.sparse.csgraph import connected_components
from rasterio.transform import rowcol


def smaller(z, t):
    out = np.empty((z.shape[0] // 3, z.shape[1] // 3), np.float32)
    ts = t * rt.Affine.scale(3)
    reproject(
        z,
        out,
        src_transform=t,
        dst_transform=ts,
        src_crs=32612,
        dst_crs=32612,
        src_nodata=np.nan,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    return out.astype(float), ts


def linework(z, t, p, inv, edges, tip, foot):
    a, d, L, grade = edges
    good = (abs(grade) >= 15) & (abs(grade) <= 25)
    angle = base_angle(z)
    band = (angle >= 15) & (angle <= 25)
    good &= band.flat[a] & band.flat[d]
    high = np.where(grade[good] > 0, d[good], a[good])
    low = np.where(grade[good] > 0, a[good], d[good])
    dag = rt.csr_matrix((L[good], (high, low)), shape=(z.size, z.size))
    _, prev = rt.dijkstra(dag, indices=tip, return_predecessors=True)
    down = rt.follow(prev, foot)[::-1]
    assert down[0] == tip
    return dict(
        cat=rt.describe(rt.ascent(edges, z, foot, tip, 25), z, t, p, inv),
        descent=rt.describe(down, z, t, p, inv),
    )


def run():
    stage("loops")
    assert all(x["land"] == "unresolved" for x in read(D / "land.json").values())
    ref = read(D / "layouts.json")[key]["best"]
    out = {}
    for i, (k, x) in enumerate(options.items()):
        if ids[-1] not in x["lots"]:
            continue
        z, t, job, p, inv = window(i)
        z, t = smaller(z, t)
        project = f.n.w.projector(job["lon"])[0]

        def cell(pt):
            return int(np.ravel_multi_index(rowcol(t, *project(*pt)), z.shape))

        foot, tip = cell(ref["bottom"]), cell(ref["head"])
        mask = geometry_mask([p], z.shape, t, invert=True)
        slope = base_angle(z)
        run, sust = rt.terrain.steep_runs(z, mask & (slope > 35), 3)
        edges = rt.links(z, mask, p, t)
        if k == ids[-1]:
            routes = linework(z, t, p, inv, rt.links(z, mask & ~sust, p, t), tip, foot)
            save(D / "short.json", routes)
        assert all(f.n.clear(line, sust, t, p, project) for line in routes.values())
        assert routes["descent"]["vertical_m"] == ref["drop_m"]
        a, d, L, g = edges
        ok = abs(g) <= 25
        graph = rt.csr_matrix((L[ok], (a[ok], d[ok])), shape=(z.size, z.size))
        _, labels = connected_components(graph, directed=False)
        reach = mask & (labels.reshape(z.shape) == labels[foot])
        high = int(np.where(mask, z, -np.inf).argmax())
        acc = rt.us.above_floor((z, reach, slope, 9), x["fit"])
        ac = acc["ski_ac_above_floor"]
        days = rt.us.capacity(ac, acc["vert_above_floor_m"])["private_tracked"][
            "days_without_refill"
        ]
        out[k] = dict(
            days=days,
            acres=ac,
            vertical_m=acc["vert_above_floor_m"],
            relief_m=float(z[mask].max() - z[mask].min()),
            peak_reachable=bool(reach.flat[high]),
            clear=True,
            steep_pct=float(100 * (slope[mask] > 35).mean()),
            longest_m=run,
        )
        print(i, days, run, flush=True)
        save(D / "capacity.json", out)
        del graph, edges, a, d, L, g


if __name__ == "__main__":
    run()
