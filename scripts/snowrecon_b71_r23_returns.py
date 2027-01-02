"""Check minimal pairs first. Bound impossible returns by giving every node a station."""

from snowrecon_b71_r23_measure import *
from rasterio.features import rasterize
from rasterio.transform import from_origin
import ctypes, math

crb = v.m.belt.crb


def ceiling(item):
    k, g, h = item
    site = v.geo(polygon(k, g))
    p = v.local(site)
    raw, tf = v.source(site, v.tilekeys(site))[:2]
    w, s, e, north = p.bounds
    x = math.floor(w / 2) * 2 - 12
    y = math.ceil(north / 2) * 2 + 12
    shape = (int((y - s) / 2) + 8, int((e - x) / 2) + 8)
    a, b = np.where(rasterize([p], out_shape=shape, transform=from_origin(x - 1, y + 1, 2, 2)))
    # Relax chord containment and runout only for an upper bound. No route
    # from this graph can be used to qualify a site.
    bits = np.zeros(shape, "uint32")
    bits[a, b] = 4095
    values = []
    for step in (2, 3, 4, 5):
        for off in v.m.lidar.OFFSETS:
            grid, dst, _ = v.r3.masked(site, raw, tf, step, off)
            u, w = (~dst) * (x + 2 * b, y - 2 * a)
            z = np.full(shape, np.nan)
            z[a, b] = fit.map_coordinates(grid, [w - 0.5, u - 0.5], order=1, mode="nearest")
            run = np.full(shape, -1, "int32")
            line = run.copy()
            run[a, b] = -2
            drop = ctypes.c_double()
            crb.solver()(
                z.size,
                z.shape[1],
                z.ctypes.data,
                bits.ctypes.data,
                run.ctypes.data,
                line.ctypes.data,
                ctypes.byref(drop),
            )
            values.append(drop.value)
    return h, values


def subsets(t):
    for x in doc("b71_r12")["north"]:
        g = sorted(h for h, a in x["land"]["lots"].items() if a["member"])
        assert len(g) == 2 and set(g) <= set(t["ids"])
        yield x["id"], g


def run23():
    c = start()
    k = "06322"
    t = c["towns"][k]
    m.roads(t)
    rows = read(D23 / ("results" + k))
    pairs = dict(subsets(t))
    shrunk = {}
    todo = []
    for job in jobs23(k, t):
        _, g, h = job
        if rows[h]["reason"] != "fit":
            continue
        pair = next((j for j, s in pairs.items() if set(s) <= set(g)), None)
        if pair:
            shrunk[h] = pair
        else:
            assert not rows[h]["unavailable"] and not rows[h]["voidPixels"]
            todo.append(job)
    write(D23 / "shrunk", shrunk)
    print(len(shrunk), len(todo), flush=True)
    crb.solver()
    with mp.get_context("fork").Pool(5) as pool:
        out = {}
        for h, d in pool.imap(ceiling, todo):
            out[h] = d
            if len(out) % 50 == 0:
                print(len(out), max(np.median(a) for a in out.values()), flush=True)
                write(D23 / "ceilings", out)
        write(D23 / "ceilings", out)


if __name__ == "__main__":
    run23()
