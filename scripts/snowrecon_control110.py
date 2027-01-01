"""Benchmark on the published USGS grid, retaining intermediate endpoints."""

from snowrecon_report110 import (
    stage,
    US,
    D,
    save,
    read,
    patch,
    r,
    native,
    sh,
    np,
    sweep,
)
import snowrecon_sweetgrass as sg


def run():
    folder = stage("sweet")
    sg.WORK = sg.audit.WORK = folder
    ref = read(sg.OUT)

    def metadata(job):
        save(folder / (job["snowrecon_id"] + ".json"), ref["source"]["products"])

    def chunk(method, url, headers, count, expected):
        if not count:
            return native.size(url).headers, b""
        return native.chunk(method, url, headers, count, expected)

    with patch.object(sg.audit, "metadata", metadata), patch.object(
        sg.audit, "fetch_range", chunk
    ), patch.object(sg, "guard", r.guard):
        if not (folder / "grid.npz").exists():
            sg.acquire()
    assert read(folder / "source.json") == ref["source"]
    z, t = sg.grid()
    plots = sg.eligible()
    names = ["base", "north", "west"]
    job = sg.row(names, plots)
    p = sh.union_all([plots[k] for k in names])
    x, y, X, Y = p.buffer(15).bounds
    a, b = map(int, ~t * (x, Y))
    c, d = map(int, ~t * (X, y))
    z = z[b : d + 1, a : c + 1]
    t = t * sg.Affine.translation(a, b)
    _, p, _ = sweep.rt.project(job)
    mask = sweep.geometry_mask([p], z.shape, t, invert=True)
    u, v, _, g = sweep.rt.links(z, mask, p, t)
    angle = sweep.base_angle(z)
    band = (angle >= 15) & (angle <= 25)
    ok = band.flat[u] & band.flat[v] & (abs(g) >= 15) & (abs(g) <= 25)
    high = np.where(g[ok] > 0, v[ok], u[ok])
    low = np.where(g[ok] > 0, u[ok], v[ok])
    starts, _ = sweep.highest(z, high, low)
    stops = np.unique(low)
    drop = float((z.flat[starts[stops]] - z.flat[stops]).max())
    print(drop)
    assert drop == ref["rows"]["base-north-west"]["return_m"]
    save(
        D / "benchmark.json",
        dict(
            lots=[sg.IDS[k] for k in names],
            drop_m=drop,
            ends=len(stops),
            source_matches=True,
        ),
    )


if __name__ == "__main__":
    run()
