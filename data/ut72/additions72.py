"""Compare each connected eligible Davis third lot without inferring ownership."""

from catalog72 import *
from measure import nw, roads, sh, np, rasterio, transform, inv, load
from select71 import PRODUCTS
import mosaic


def additions():
    pair = {"040570001", "040580022"}
    ext = load(D / "extensions.json.gz")
    labels = sorted(
        k
        for k in ext
        if k.startswith("Davis|")
        and pair < set(k.split("|")[1].split("+"))
        and k.count("+") == 2
    )
    return dict(enumerate(labels, 101))


def run():
    mosaic.W = WORK
    geo = load(W / "blocks.gz")
    with ThreadPoolExecutor(6) as pool:
        for i, k in additions().items():
            p = sh.union_all(
                [
                    sh.geometry.shape(geo["Davis|" + s])
                    for s in k.split("|")[1].split("+")
                ]
            )
            d = get(
                PRODUCTS,
                params=dict(
                    datasets="Digital Elevation Model (DEM) 1 meter",
                    bbox=",".join(map(str, transform(inv, p.buffer(70)).bounds)),
                    max=500,
                    outputFormat="JSON",
                ),
            ).json()
            assert not d["errors"] and len(d["items"]) == d["total"]
            urls = sorted(
                v["downloadURL"] for v in d["items"] if "_1M_12_" in v["downloadURL"]
            )
            mosaic.acquire(i, p, urls, pool)
            folder = WORK / str(i)
            meta = read(folder / "block.info")
            if meta["missing"]:
                continue
            x, _, _, y = meta["bounds"]
            z = np.load(folder / "block.npy", mmap_mode="r")
            r = nw.measure(
                folder,
                k,
                sh.make_valid(transform(inv, p)),
                z,
                rasterio.transform.from_origin(x, y, 1, 1),
                roads(p),
            )
            assert r["fit"] == load(D / "extensions.json.gz")[k]["fit"]
            save(folder / "result", r)
            print(i, r["return_m"], r["assessment"], flush=True)


if __name__ == "__main__":
    run()
