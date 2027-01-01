"""Native bounds, direct road proof and limited GSI acquisition."""

from snowrecon_r160_roads import *
from snowrecon_r159 import disk
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen
from urllib.error import HTTPError
from rasterio.features import geometry_mask

D = Path.home() / ".cache/snowrecon/r160"
D.mkdir(exist_ok=True)


def keys(g):
    l, t, r, b = m.lidar.tile_bounds(g, 17)
    return [f"17/{x}/{y}" for x in range(l, r + 1) for y in range(t, b + 1)]


def acquire(queue):
    assert (
        len([k for k in queue if k.startswith("16/")]) <= 150
        and len([k for k in queue if k.startswith("17/")]) <= 1500
    )

    def one(k):
        road = k.startswith("16/")
        f = D / (k.replace("/", "-") + ("" if road else ".png"))
        if f.exists():
            return f
        url = (
            m.few.b.scan.RDCL_URL.format(k)
            if road
            else m.r.dem.GSI.format(
                layer="dem1a_png", **dict(zip(["z", "x", "y"], k.split("/")))
            )
        )
        for i in range(2):
            try:
                with urlopen(url, timeout=20) as r:
                    raw = r.read()
                assert (
                    json.loads(raw)["type"] == "FeatureCollection"
                    if road
                    else raw.startswith(b"\x89PNG")
                )
                break
            except HTTPError as e:
                if e.code == 404:
                    raw = b""
                    break
                if e.code < 500 or i:
                    raise
            except OSError:
                if i:
                    raise
        f.write_bytes(raw)
        return f

    with ThreadPoolExecutor(2) as pool:
        for j in range(0, len(queue), 30):
            batch = queue[j : j + 30]
            free = disk()
            with (T / "disk").open("a") as log:
                print(batch[0], len(batch), free, file=log)
            files.update(zip(batch, pool.map(one, batch)))


files = available()
m.native = lambda k: files["/".join(map(str, k))]
m.lidar.load = m.load


def bounds(poly):
    g = geo(poly)
    ks = keys(g)
    missing = [k for k in ks if k not in files]
    if missing:
        return dict(missing=missing)
    raw, tf, cov, _, _, inside, void = m.lidar.surface(g, masks=True)
    halo = geometry_mask(
        [m.core.to_metres(geo(poly.buffer(18)), 3857)],
        raw.shape,
        tf,
        invert=True,
        all_touched=True,
    )
    vals = raw[halo]
    if not len(vals) or not np.isfinite(vals).all():
        return dict(
            coverage=cov, void=int(void.sum()), haloVoid=int(np.isnan(vals).sum())
        )
    if not inside.any():
        return dict(coverage=0)
    y, x = np.unravel_index(np.argmin(np.where(inside, raw, np.inf)), raw.shape)
    p = list(m.core.transformer(3857, 4326)(*(tf * (x + 0.5, y + 0.5))))
    return dict(
        coverage=cov,
        lo=float(vals.min()),
        hi=float(vals.max()),
        point=p,
        z=float(raw[y, x]),
    )


def prepare():
    a, g, ids, *_ = load("blocks")
    seq = load("ordered")
    by = load("by")
    pieces = {}
    for f in T.glob("01???"):
        pieces.update(load(f.name))
    outer = list(dict.fromkeys(k for i in seq if i.startswith("O") for k in ids[i]))
    print("outer", len(outer), flush=True)
    parts = {k: local(pieces[k]) for k in outer}
    for i in seq:
        if i.startswith("H"):
            parts[i] = g[i]
    queue = []
    for i in seq:
        if i.startswith("A"):
            continue
        for k in keys(geo(g[i])):
            if k not in files and k not in queue and len(queue) < 1500:
                queue.append(k)
    print("dem", len(queue), flush=True)
    write(T / "dem", queue)
    acquire(queue)
    save("files2", files)
    data = {}
    for j, (i, h) in enumerate(parts.items()):
        if j % 20 == 0:
            print(j, len(parts), flush=True)
        data[i] = bounds(h)
    write(T / "bounds", data)


if __name__ == "__main__":
    prepare()


def complete_roads():
    """Replay the supplemental road keys for the last unproven inset."""
    files.update(load("files2"))
    extra = read(inp.R160)["newRoad"][:21]
    write(T / "extra", extra)
    acquire(extra)
    save("extraFiles", files)
