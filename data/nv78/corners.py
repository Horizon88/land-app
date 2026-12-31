from measure78 import *
from rasterio.features import geometry_mask
from nv import safeids, piece


def corner(k, p, tree):
    f = lots.stem("NV", k)
    meta = read(f.with_suffix(".lidar"))["grid"]
    rect = p.envelope.buffer(50).envelope
    nf = local(tree, rect)
    sma = [q for m, q in map(piece, safeids(rect.bounds)) if m == "USFS"]
    if sma:
        nf = sh.union_all(
            [nf] + [sh.make_valid(sh.clip_by_rect(q, *rect.bounds)) for q in sma]
        )
    if nf.is_empty or p.distance(nf) > 5:
        return dict(within_5m=False)
    x, b, r, y = meta["bounds"]
    z = np.full((y - b, r - x), np.nan, "f4")
    for w in meta["windows"]:
        with rasterio.open(W / w["url"].split("/")[-1]) as ds:
            window = rasterio.windows.Window(*w["window"])
            raw = ds.read(1, window=window, masked=True).filled(np.nan)
            t = ds.window_transform(window)
            j, i = round(y - t.f), round(t.c - x)
            dest = z[j : j + raw.shape[0], i : i + raw.shape[1]]
            fill = np.isfinite(raw) & np.isnan(dest)
            assert lidar.sha256(raw[fill].tobytes()).hexdigest() == w["native_sha256"]
            dest[fill] = raw[fill]
    mask = geometry_mask(
        [p.intersection(nf.buffer(5, quad_segs=128))],
        z.shape,
        rasterio.transform.from_origin(x, y, 1, 1),
        invert=True,
    )
    z[~mask] = np.nan
    if not np.isfinite(z).any():
        return dict(within_5m=True, cell="no valid centre")
    j, i = np.unravel_index(np.nanargmax(z), z.shape)
    pt = sh.Point(x + i + 0.5, y - j - 0.5)
    assert p.covers(pt) and nf.distance(pt) <= 5
    return dict(
        within_5m=True,
        cell=list(pt.coords[0]),
        elevation_m=float(z[j, i]),
        distance_m=nf.distance(pt),
    )


if __name__ == "__main__":
    tree = padtrees()[1]
    for f in W.glob("NV-*.lidar"):
        if f.with_suffix(".corner").exists():
            continue
        k = next(
            (
                k
                for k in queue("NV") + read(W / "extras")
                if lots.stem("NV", k).stem == f.stem
            ),
            None,
        )
        if k:
            write(
                f.with_suffix(".corner"),
                corner(k, sh.from_wkb(f.with_suffix(".wkb").read_bytes()), tree),
            )
