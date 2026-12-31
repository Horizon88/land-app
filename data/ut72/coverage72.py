"""Check for missing state pixels before attempting a source calibration."""

from catalog72 import *
from select71 import candidates
from mosaic import geometry_mask, rasterio, np
from rasterio.warp import reproject, Resampling
import zipfile, hashlib


def tile(a):
    path = WORK / (a["TILE"] + a["EXT"])
    if not path.exists():
        path.write_bytes(get(a["PATH"] + path.name).content)
    return path


def check(i, p):
    tiles = read(OUT / "state.json")[pending()[i]]
    with ThreadPoolExecutor(4) as pool:
        paths = list(pool.map(tile, tiles))
    x, b, r, y = read(W / str(i) / "block.info")["bounds"]
    t = rasterio.transform.from_origin(x, y, 1, 1)
    mask = geometry_mask([p.buffer(5)], (y - b, r - x), t, invert=True)
    z = np.full(mask.shape, np.nan, dtype=np.float32)
    for path in paths:
        (tif,) = [
            s
            for s in zipfile.ZipFile(path).namelist()
            if s.lower().endswith((".tif", ".img"))
        ]
        with rasterio.open("zip://" + str(path.resolve()) + "!" + tif) as src:
            assert src.res == (1, 1)
            reproject(
                rasterio.band(src, 1),
                z,
                dst_transform=t,
                dst_crs="EPSG:32612",
                dst_nodata=np.nan,
                init_dest_nodata=False,
                resampling=Resampling.nearest,
            )
    folder = WORK / ("state" + str(i))
    folder.mkdir(exist_ok=True)
    np.save(folder / "block.npy", z)
    save(folder / "block.info", dict(bounds=[x, b, r, y], epsg=32612))
    return dict(
        required=int(mask.sum()),
        missing=int(np.isnan(z[mask]).sum()),
        sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
    )


if __name__ == "__main__":
    g = candidates()
    results = {}
    for i in [19, 9, 18]:
        k = pending()[i]
        results[k] = check(i, g[k])
        print(i, results[k]["missing"], flush=True)
        save(OUT / "coverage.json", results)
