"""Audit cross-zone windows against exact centre samples and retain the old hash as a control."""

from snowrecon_mtnative111 import (
    D,
    W,
    grids,
    stage,
    f,
    b,
    read,
    save,
    patch,
    np,
    native,
    requests,
    Transformer,
    transform,
    sh,
    hashlib,
)
import rasterio as rio
from rasterio.warp import reproject, Resampling


def exact(raw, dest, **kwargs):
    inv = Transformer.from_crs(
        kwargs["dst_crs"], kwargs["src_crs"], always_xy=True
    ).transform
    t = kwargs["dst_transform"]
    s = ~kwargs["src_transform"]
    dest.fill(np.nan)
    for y in range(0, len(dest), 128):
        part = dest[y : y + 128]
        j, i = np.indices(part.shape)
        u, v = s * inv(*(t * (i + 0.5, j + y + 0.5)))
        good = (u >= 0) & (v >= 0) & (u < raw.shape[1]) & (v < raw.shape[0])
        part[good] = raw[v[good].astype(int), u[good].astype(int)]


def historical(folder, frame):
    x, y, X, Y = frame["bounds"]
    t = rio.Affine(1, 0, x, 0, -1, Y)
    z = np.full((Y - y, X - x), np.nan, np.float32)
    for row in frame["windows"]:
        with rio.open(folder / "tiles-grid0" / row["url"].split("/")[-1]) as ds:
            win = rio.windows.Window(*row["window"])
            a = ds.read(1, window=win, masked=True).filled(np.nan)
            dst = np.full_like(z, np.nan)
            reproject(
                a,
                dst,
                src_transform=ds.window_transform(win),
                src_crs=ds.crs,
                dst_transform=t,
                dst_crs=frame["epsg"],
                src_nodata=np.nan,
                dst_nodata=np.nan,
                resampling=Resampling.nearest,
            )
            np.copyto(z, dst, where=np.isnan(z))
    assert hashlib.sha256(z.tobytes()).hexdigest() == frame["sha256"]
    return z


def run():
    folder = stage("chain")
    frames = grids("chain")
    name = "grid0"
    frame = frames[0]
    inv = Transformer.from_crs(frame["epsg"], 4326, always_xy=True).transform
    area = transform(inv, sh.box(*frame["bounds"]).buffer(-61))
    products = [w["url"] for w in frame["windows"] if w.get("window")]
    save(folder / "jobs", {name: dict(f.n.row(name, area), preferred=products)})
    save(folder / "grid0.json", products)
    with patch.object(requests, "head", native.size), patch.object(
        f.n.audit, "fetch_range", native.chunk
    ), patch.object(f.n.audit, "metadata", lambda job: None), patch.object(
        b.a.e, "reproject", exact
    ):
        if not (folder / "grid0.identity").exists():
            b.window(name)
    info = read(folder / "grid0.info")
    tests = read(folder / "grid0.identity")
    assert info["bounds"] == frames[0]["bounds"] and all(
        v["valid"] and v["different"] == 0 and v["resolution_m"] == 1 for v in tests
    )
    baseline = historical(folder, frames[0])
    x, _, _, Y = frames[0]["bounds"]
    for frame in frames[1:]:
        l, h, r, t = frame["bounds"]
        baseline[Y - t : Y - h, l - x : r - x] = historical(folder, frame)
    digest = hashlib.sha256(baseline.tobytes()).hexdigest()
    from snowrecon_mtnative111 import DATA

    published = read(DATA / "snowrecon_us_rank_mt63/chain.json")["grid"]["sha256"]
    z = np.load(folder / "grid0.npy", mmap_mode="r")
    np.save(folder / "historic.npy", baseline)
    report = dict(
        info=info,
        tests=tests,
        historical=digest,
        published=published,
        components=[g["sha256"] for g in frames],
        different=int((~np.isclose(z, baseline, rtol=0, atol=0, equal_nan=True)).sum()),
    )
    save(D / "chain/native.json", [report])
    print(report["different"])


if __name__ == "__main__":
    run()
