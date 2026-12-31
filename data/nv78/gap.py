from pathlib import Path
import json, hashlib, rasterio, numpy as np, shapely as sh, edges
from rasterio.features import geometry_mask
from grid import project
from select71 import PRODUCTS

W = edges.W = Path(".west/nv78")
W.mkdir(parents=True, exist_ok=True)
D = Path("data/nv78")


def gap(k):
    m = json.load(open("data/gate76d/nevada.json"))[k]["grid"]
    x, b, r, y = m["bounds"]
    z = np.full((y - b, r - x), np.nan, "f4")
    for a in m["windows"]:
        with rasterio.open(Path(".west/d76") / a["url"].split("/")[-1]) as ds:
            raw = ds.read(
                1, window=rasterio.windows.Window(*a["window"]), masked=True
            ).filled(np.nan)
            fill = np.isfinite(raw) & np.isnan(z)
            assert hashlib.sha256(raw[fill].tobytes()).hexdigest() == a["native_sha256"]
            z[fill] = raw[fill]
    lots = json.load(open(".west/mask70/NV-blocks"))["lots"]
    p = sh.union_all([sh.geometry.shape(lots[i]) for i in k.split("+")])
    mask = geometry_mask(
        [p.buffer(5)], z.shape, rasterio.transform.from_origin(x, y, 1, 1), invert=True
    )
    j, i = np.where(mask & np.isnan(z))
    assert len(i) == 113341
    return (
        [
            int(x + i.min()),
            int(y - j.max() - 1),
            int(x + i.max() + 1),
            int(y - j.min()),
        ],
        z,
        m,
        (j, i),
    )


if __name__ == "__main__":
    a, b = [
        gap(k)[0] for k in json.load(open("data/gate76d/nevada.json")) if "8340014" in k
    ]
    print(a, b, flush=True)
    assert a == b
    ll = project(32611, 4326)
    bbox = ",".join(map(str, (*ll(a[0] - 50, a[1] - 50), *ll(a[2] + 50, a[3] + 50))))
    v = edges.get(
        PRODUCTS,
        params=dict(
            datasets="Lidar Point Cloud (LPC)", bbox=bbox, max=100, outputFormat="JSON"
        ),
    ).json()
    print(v["total"], [(i["title"], i["downloadURL"]) for i in v["items"][:3]])
    (W / "lpc").write_text(json.dumps(v))
