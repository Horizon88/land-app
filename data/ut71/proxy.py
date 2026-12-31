"""Maximum strictly downhill vertical through 15–25 degree cells, above own floor."""

from native import *
from rasterio.features import geometry_mask
from rasterio.transform import from_origin
from scipy.ndimage import label, minimum, maximum


@lru_cache(None)
def src(k):
    return rasterio.open(W / (k + ".tif"))


def raster(g):
    a, b, c, d = g.bounds
    x, y = math.floor(a * 10800) - 2, math.ceil(d * 10800) + 2
    w, h = math.ceil(c * 10800) - x + 2, y - math.floor(b * 10800) + 2
    t = from_origin(x / 10800, y / 10800, 1 / 10800, 1 / 10800)
    z = np.full((h, w), np.nan)
    for k, i, j in jobs([transform(xy, g)]):
        assert (W / f"{k}.{i}-{j}").exists(), (k, i, j)
    for k in tiles(sh.box(x / 10800, (y - h) / 10800, (x + w) / 10800, y / 10800)):
        if not (W / (k + ".tif")).exists():
            continue
        ds = src(k)
        left = -int(k[4:]) * 10800
        top = int(k[1:3]) * 10800
        l = max(x, left)
        r = min(x + w, left + 10800)
        u = min(y, top)
        v = max(y - h, top - 10800)
        if l >= r or u <= v:
            continue
        win = rasterio.windows.Window(l - left + 6, top - u + 6, r - l, u - v)
        data = ds.read(1, window=win, masked=True).filled(np.nan)
        z[y - u : y - v, l - x : r - x] = data
    return z, t


def descent(z, band, dx, dy):
    good = np.flatnonzero(band)
    if not len(good):
        return 0.0, 0.0
    w = z.shape[1]
    a = z.ravel()
    base = a.copy()
    strict = a.copy()
    shifts = [
        (j * w + i, math.hypot(dx * i, dy * j))
        for i in (-1, 0, 1)
        for j in (-1, 0, 1)
        if i or j
    ]
    flat = band.ravel()
    low, high = np.tan(np.radians([15, 25]))
    for i in good[np.argsort(a[good])]:
        for delta, length in shifts:
            j = i + delta
            if flat[j] and a[j] < a[i]:
                base[i] = min(base[i], base[j])
                if low <= (a[i] - a[j]) / length <= high:
                    strict[i] = min(strict[i], strict[j])
    return max(a[good] - base[good]), max(a[good] - strict[good])


def proxy(p):
    g = sh.make_valid(transform(inv, p))
    center = g.centroid.coords[0]
    f = local(*center)
    row = dict(origin=center, fit=f)
    if not qualifies(f):
        return dict(**row, reason="own R0")
    z, t = raster(g)
    inside = geometry_mask([g], z.shape, t, invert=True)
    if not inside.any():
        return dict(**row, reason="no pixel center")
    dx = 111320 * np.cos(np.radians(center[1])) / 10800
    dy = 111120 / 10800
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, dy, dx))))
    assert np.isfinite(slope[inside]).all() and np.isfinite(z[inside]).all()
    floor = f["floor_m"]
    band = inside & (slope >= 15) & (slope <= 25) & (z >= floor)
    drop, strict = descent(z, band, dx, dy)
    hi = z[inside].max()
    lo = z[inside].min()
    return dict(
        **row,
        proxy_m=drop,
        grade_constrained_m=strict,
        high_m=hi,
        low_m=lo,
        vertical_m=max(0.0, hi - max(lo, floor)),
        steep_share=float((slope[inside] > 35).mean()),
        reason="triage only",
    )


def rank(r):
    return (-r.get("proxy_m", -1), -r.get("vertical_m", -1))


def run():
    out = {}
    for k, v in load(W / "remain.gz").items():
        out[k] = proxy(sh.geometry.shape(v))
    dump(W / "first.gz", out)
    print(
        [
            (k, r.get("proxy_m"), r.get("vertical_m"))
            for k, r in sorted(out.items(), key=lambda a: rank(a[1]))[:18]
        ]
    )


if __name__ == "__main__":
    run()
