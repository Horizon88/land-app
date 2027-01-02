"""Native centre graph, four bracketing links per endpoint. Verify returned paths independently."""

from snowrecon_b71_r28_dem import *
import ctypes as ct
from itertools import product


def search(x, extra):
    g = x["group"] + extra
    p = shape24(K, g)
    sh.prepare(p)
    site = v.geo(p)
    keys = sorted({u for h in g for u in v.tilekeys(v.geo(lots24(K)[h]))})
    use = [u for u in keys if tile(u).exists() and tile(u).stat().st_size]
    a, tf = v.source(site, use)[:2]
    a = np.ascontiguousarray(a, dtype=np.float64)
    inside = v.r3.geometry_mask([core.to_metres(site, 3857)], a.shape, tf, invert=True)
    row, col = np.where(inside & np.isfinite(a))
    xx, yy = core.transformer(3857, 32654)(*(tf * (col + 0.5, row + 0.5)))
    valid = sh.contains_xy(p, xx, yy)
    xx, yy = xx[valid], yy[valid]
    pix = (row[valid] * a.shape[1] + col[valid]).astype(np.int32)
    at = np.full(a.shape, -1, np.int32)
    at.flat[pix] = np.arange(len(pix))
    assert not np.any(inside[[0, -1]]) and not np.any(inside[:, [0, -1]])
    stats = dict(
        extra=extra,
        missing=sorted(set(keys) - set(use)),
        void=int((inside & ~np.isfinite(a)).sum()),
        nodes=len(pix),
    )
    ll = [x["lift"][1], x["descent"][0]]

    def link(pt):
        xy = v.local(sh.Point(pt))
        i, j = (~tf) * core.transformer(32654, 3857)(xy.x, xy.y)
        ids = np.full(4, -1, np.int32)
        costs = np.zeros((4, 2))
        for b, (c, r) in enumerate(
            product([math.floor(i - 0.5), math.ceil(i - 0.5)], [math.floor(j - 0.5), math.ceil(j - 0.5)])
        ):
            node = at[r, c]
            if node < 0:
                continue
            seg = sh.LineString([xy, (xx[node], yy[node])])
            if not p.covers(seg):
                continue
            info = grade(a, tf, [pt, v.geo(sh.Point(seg.coords[-1])).coords[0]])
            if info["void"]:
                continue
            ids[b] = node
            costs[b] = info["m"], math.tan(math.radians(info["peak"]))
        return ids, costs

    start, s = link(ll[0])
    end, t = link(ll[1])
    stats["links"] = [int((i >= 0).sum()) for i in [start, end]]
    blocked = np.zeros(len(pix), np.uint8)
    out = np.empty(len(pix), np.int32)
    solver = ct.CDLL(str(D / "path.dylib")).route28

    def ptr(b):
        assert b.flags.c_contiguous
        return ct.c_void_p(b.ctypes.data)

    w = a.shape[1]
    offsets = [dy * w + dx for dy, dx in product([-1, 0, 1], repeat=2) if dx or dy]
    for limit in (math.tan(math.radians(25)), 0):
        while True:
            count = solver(
                w,
                len(pix),
                *map(ptr, [at, pix, xx, yy, a, start, end, s, t, blocked]),
                ct.c_double(limit),
                ptr(out)
            )
            if not count:
                break
            ix = out[:count]
            coords = np.column_stack((xx[ix], yy[ix]))
            lines = sh.linestrings(np.stack([coords[:-1], coords[1:]], axis=1))
            bad = np.flatnonzero(~sh.covers(p, lines))
            if len(bad):
                for b in bad:
                    i, j = ix[b : b + 2]
                    for u, q in [(i, j), (j, i)]:
                        blocked[u] |= 1 << offsets.index(pix[q] - pix[u])
                continue
            path = [ll[0], *list(v.geo(sh.LineString(coords)).coords), ll[1]]
            line = v.local(sh.LineString(path))
            assert line.difference(p).length < 1e-6
            trace = spikes(a, tf, path)
            # A projected midpoint may differ slightly from a native pixel half-step.
            if limit and trace["peak"] > 25:
                pos = np.cumsum(
                    np.ceil(np.linalg.norm(np.diff(sh.get_coordinates(line), axis=0), axis=1))
                )
                for b, _, _ in trace["spikes"]:
                    j = int(np.searchsorted(pos, b, side="right"))
                    if j == 0:
                        start[start == ix[0]] = -1
                    elif j == count:
                        end[end == ix[-1]] = -1
                    else:
                        u, q = ix[j - 1 : j + 1]
                        blocked[u] |= 1 << offsets.index(pix[q] - pix[u])
                continue
            useRole = {h: line.intersection(lots24(K)[h]).length for h in g}
            return dict(
                stats,
                trace=trace,
                path=path,
                catM=useRole,
                added=[h for h in extra if useRole[h] > 1e-6],
            )
    return stats


def run():
    init()
    t = packed(META)["towns"][K]
    for h, x in packed(SCOPE)["sites"].items():
        f = D / ("route" + h)
        if f.exists():
            continue
        assert x["endGap"] == 0
        adj = options(x, t)
        trials = []

        def attempt(extra):
            result = search(x, extra)
            trials.append(result)
            print(
                h[:8],
                len(extra),
                result["void"],
                result.get("trace", {}).get("peak"),
                len(result.get("added", [])),
                flush=True,
            )
            return result

        root = attempt([])
        if root.get("trace", {}).get("peak", 99) > 25:
            sup = attempt(adj)
            if "trace" in sup and 0 < len(sup["added"]) <= 5 - len(x["group"]):
                attempt(sup["added"])
        write(f, trials)


if __name__ == "__main__":
    run()
