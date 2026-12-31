"""Coarse ordering only. A coarse shortfall never removes a native trial."""

from snowrecon_r151_blocks import *
from snowrecon_r151_cells import CACHE, acquire
from rasterio.transform import from_origin
from rasterio.features import rasterize
from scipy.ndimage import map_coordinates
from snowrecon_hok_b71 import dsm
import snowrecon_r145_measure as m


def keys(g):
    w, s, e, n = g.buffer(0.001).bounds
    a, b = map(int, core.tile_xy(n, w, 14))
    c, d = map(int, core.tile_xy(s, e, 14))
    return [(14, x, y) for x in range(a, c + 1) for y in range(b, d + 1)]


def prepare():
    rows = read(T / "graph151")["rows"]
    gs = load("blocks")
    ks = sorted({k for g, x in zip(gs, rows) if not x.get("reason") for k in keys(g)})
    print(len(ks), flush=True)
    with belt.ThreadPoolExecutor(2) as pool:
        list(pool.map(acquire, ks))


if __name__ == "__main__":
    prepare()


@lru_cache(128)
def tile(k):
    f = CACHE / ("-".join(map(str, k)) + ".png")
    return core.read_tile(f, True) if f.stat().st_size else np.full((256, 256), np.nan)


def grid4(g, centre):
    ks = keys(geo(g))
    xs, ys = [sorted(set(k[i] for k in ks)) for i in (1, 2)]
    raw = np.block([[tile((14, x, y)) for x in xs] for y in ys])
    w, s, e, n = g.bounds
    tf = from_origin(w - 45, n + 45, 10, 10)
    a, b = np.indices((math.ceil((n - s) / 10) + 10, math.ceil((e - w) / 10) + 10))
    lon, lat = core.transformer(32654, 4326)(*(tf * (b + 0.5, a + 0.5)))
    u = (lon + 180) * 16384 / 360
    v = (1 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) * 8192
    z = map_coordinates(
        raw, [(v - ys[0]) * 256 - 0.5, (u - xs[0]) * 256 - 0.5], order=1, cval=np.nan
    )
    return np.ascontiguousarray(z, dtype=float), tf


# Lane 4 coarse ordering and tile footprints, pinned to 0beb1cbc.
@lru_cache(None)
def dp():
    import ctypes, subprocess

    so = T / "bound.so"
    subprocess.run(
        [
            "c++",
            "-O3",
            "-std=c++17",
            "-shared",
            "-fPIC",
            str(Path(__file__).with_suffix(".cpp")),
            "-o",
            str(so),
        ],
        check=True,
    )
    f = ctypes.CDLL(str(so)).bound
    f.argtypes = [ctypes.c_int] * 2 + [ctypes.c_void_p] * 3
    return f


def coarse(g, centre):
    z, tf = grid4(g, centre)
    whole = rasterize([g], out_shape=z.shape, transform=tf).astype(bool)
    perimeter = rasterize(
        [g.boundary], out_shape=z.shape, transform=tf, all_touched=True
    ).astype(bool)
    valid = np.ascontiguousarray(whole & ~perimeter & np.isfinite(z))
    assert not (valid[[0, -1], :].any() or valid[:, [0, -1]].any())
    nxt = np.full(z.shape, -1, np.int32)
    j = dp()(z.shape[1], z.shape[0], z.ctypes.data, valid.ctypes.data, nxt.ctypes.data)
    path = []
    while j >= 0:
        row, col = divmod(j, z.shape[1])
        path.append([*tf * (col + 0.5, row + 0.5), z[row, col]])
        j = int(nxt.flat[j])
    drop = path[-1][2] - path[0][2] if path else 0
    grade = math.degrees(math.atan(drop / sh.LineString(path).length)) if drop else None
    halo = rasterize(
        [g.buffer(18)], out_shape=z.shape, transform=tf, all_touched=True
    ).astype(bool)
    span = np.nanmax(z[halo]) - np.nanmin(z[halo])
    inner = g.buffer(-10)
    length = (
        max(
            (math.hypot(e - w, n - s) for w, s, e, n in sh.bounds(sh.get_parts(inner))),
            default=0,
        )
        if not inner.is_empty
        else 0
    )
    lift = None
    if length >= 300:
        sh.prepare(inner)
        pts = m.free.lift.lattice(inner)
        cols, rows = ~tf * tuple(pts.T)
        zz = map_coordinates(z, [rows - 0.5, cols - 0.5], order=1, mode="nearest")
        i, j = np.where(zz[None, :] - zz[:, None] >= 80)
        gain = zz[j] - zz[i]
        dist = np.linalg.norm(pts[j] - pts[i], axis=1)
        angle = np.degrees(np.arctan(gain / dist))
        ix = np.where((dist >= 300) & (dist <= 1200) & (angle >= 8) & (angle <= 27))[0]
        sh.prepare(inner)
        for k in ix[np.argsort(-gain[ix])]:
            line = sh.LineString([pts[i[k]], pts[j[k]]])
            if inner.covers(line) and g.boundary.distance(line) >= 10 - 1e-7:
                lift = dict(
                    length=dist[k], gain=gain[k], grade=angle[k], line=list(line.coords)
                )
                break
    return dict(
        relief=span,
        drop=drop,
        grade=grade,
        path=path,
        lift=lift,
        diagonal=length,
        ceiling=min(1200, length) * math.tan(math.radians(27)),
    )


def tilekeys(g):
    # Include the gradient halo, not the empty corners of the bounding box.
    keys = old.dem_keys(g)
    shell = g.buffer(0.0004)
    sh.prepare(shell)
    out = []
    for k in keys:
        _, x, y = map(int, k.split("/"))
        w = 360 * x / 131072 - 180
        n, s = [
            math.degrees(math.atan(math.sinh(math.pi * (1 - a / 65536))))
            for a in (y, y + 1)
        ]
        if shell.intersects(sh.box(w, s, w + 360 / 131072, n)):
            out.append(k)
    return out


def rank():
    d = read(T / "graph151")
    gs = load("blocks")
    queue = []
    pins = {}
    for i, (g, x) in enumerate(zip(gs, d["rows"])):
        if "reason" in x:
            continue
        f = T / f"coarse-{i}"
        if not f.exists():
            site = local(g)
            if not site.is_valid:
                site = site.buffer(0)
            y = coarse(site, None)
            p = site.representative_point()
            z, tf = grid4(site, None)
            u, v = ~tf * (p.x, p.y)
            y.update(
                base=list(p.coords[0]), z=float(z[int(v), int(u)]), keys=tilekeys(g)
            )
            dump(f, y)
        x.update(read(f))
        for k in keys(g):
            path = CACHE / ("-".join(map(str, k)) + ".png")
            pins[path.name] = digest(path)
        queue.append(i)
        print(i, x["drop"], len(x["keys"]), flush=True)
    inside = []
    for i in queue:
        x = d["rows"][i]
        lon, lat = geo(sh.Point(x["base"])).coords[0]
        if 140 <= lon < 143 and 42 <= lat < 44:
            inside.append(i)
        else:
            x["view"] = dict(clear=[], reason="outside pinned sightline DSM")
    dump(T / "triples", [d["rows"][i] for i in inside])
    r3.h.views()
    for i, x in zip(inside, read(T / "ranked")):
        d["rows"][i] = x

    def order(i):
        x = d["rows"][i]
        return (
            x["tier"],
            int(x["m"] // 10000),
            -x["drop"],
            not 15 <= (x["grade"] or 0) <= 25,
            not x["view"]["clear"],
            -x["area"],
        )

    d.update(queue=sorted(queue, key=order), pins=pins)
    dump(T / "census", d)


if __name__ == "__main__":
    rank()
