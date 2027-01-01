"""Bound each permitted component independently using local GSI z14 data only."""

from snowrecon_b71_r15_dossier import *
from scipy.spatial.distance import pdist
import snowrecon_b71_r10_bounds as coarse15

L = T / "lane16"
L.mkdir(exist_ok=True)
P16 = "docs/snowrecon_b71_r16"


@lru_cache(None)
def prior15():
    return read(P15 + ".json")


@lru_cache(None)
def known():
    return {
        name: pin
        for k, x in census()["towns"].items()
        if not k.startswith("01")
        for name, pin in x.get("coarsePins", {}).items()
    }


pins16 = {}


@lru_cache(128)
def elevation(i, j, scale):
    tag = "dem5a_png" if scale == 2 else "dem_png"
    name = f"{13+scale}-{i}-{j}.png"
    full = tag + "-" + name
    folders = [
        CACHE / d
        for d in (
            "tohoku-sweep",
            "honshu-amx/dem",
            "closed",
            "preserved-pr197-scan/p1",
            "preserved-pr197-scan/gassan/inputs",
            "honshu-retry",
        )
    ]
    folders.append(Path(os.environ["SNOWRECON_DEM_CACHE"]))
    p = coarse15.path((i, j)) if scale == 1 else folders[0] / full
    if not p.exists():
        p = next((d / full for d in folders if (d / full).is_file()), p)
    if not p.exists() or not p.stat().st_size:
        pins16[name] = None
        return
    digest = hashfile(p)
    assert known().get(name, digest) == digest, name
    pins16[name] = digest
    return core.read_tile(p, True)


def envelope(g):
    # Enclose the footprint plus 18 m, taking ALL pixels, even outside its edges.
    a, b, c, d = g.bounds
    xy = core.transformer(32654, 3857)(
        [a - 18, a - 18, c + 18, c + 18], [b - 18, d + 18, b - 18, d + 18]
    )
    x, y = np.array(xy) * np.array([[1], [-1]]) * (2**22 / (2 * math.pi * 6378137)) + 2**21
    l, r = math.floor(min(x)) - 1, math.ceil(max(x)) + 1
    t, s = math.floor(min(y)) - 1, math.ceil(max(y)) + 1
    for scale in (1, 2):
        pair = window(l * scale, t * scale, r * scale, s * scale, scale)
        if pair:
            return [l, t, r, s, scale, *pair]
    return [l, t, r, s, 0, None, None]


def window(l, t, r, s, scale):
    lo, hi = math.inf, -math.inf
    gap = False
    for i in range(l // 256, (r - 1) // 256 + 1):
        for j in range(t // 256, (s - 1) // 256 + 1):
            z = elevation(i, j, scale)
            if z is None:
                gap = True
                continue
            a = z[max(0, t - j * 256) : s - j * 256, max(0, l - i * 256) : r - i * 256]
            if not np.isfinite(a).all():
                gap = True
                continue
            lo = min(lo, float(a.min()))
            hi = max(hi, float(a.max()))
    return None if gap else [lo, hi]


def bound16(k):
    target = L / ("screen" + k)
    if target.exists():
        return
    a = prior15()["towns"][k]
    needed = {i for i, c in enumerate(a["final"]) if a["labels"][c][0] == "unresolved (native coverage)"}
    out = {}
    pins16.clear()
    for q in read(W / ("cases" + k))["queue"]:
        if q["row"] not in needed:
            continue
        h = q["shape"]
        if h in out:
            continue
        g = union(k, q["group"])
        if "piece" in q:
            g = sh.get_parts(g)[q["piece"]]
        assert g.geom_type == "Polygon"
        inside = g.buffer(-10)
        span = max(
            (
                float(pdist(sh.get_coordinates(p.convex_hull)).max())
                for p in sh.get_parts(inside)
                if not p.is_empty
            ),
            default=0.0,
        )
        box = envelope(g)
        mesh = (
            sorted(cells(v.geo(g)))
            if span >= 300 and box[-1] != None and box[-1] - box[-2] >= 140
            else []
        )
        out[h] = [mesh, span, *box, None if box[-1] is None else box[-1] - box[-2]]
    write(target, dict(data=out, pins=pins16))
    print(
        k,
        len(needed),
        len(out),
        sum(x[-1] is None for x in out.values()),
        sum(x[1] >= 300 and (x[-1] or 0) >= 140 for x in out.values()),
        flush=True,
    )


if __name__ == "__main__":
    d = prior15()
    known()
    order = sorted(
        d["towns"], key=lambda k: -d["towns"][k]["after"].get("unresolved (native coverage)", 0)
    )
    with mp.get_context("fork").Pool(4, maxtasksperchild=1) as pool:
        list(pool.imap_unordered(bound16, order))
