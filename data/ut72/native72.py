"""Measure only complete aligned USGS 1 m windows. Never mix projects."""

from catalog72 import OUT, WORK, pending, read, save, D, ThreadPoolExecutor
import mosaic
from measure import candidates, nw, np, sh, transform, inv, rasterio, roads


def run():
    g = candidates()
    mosaic.W = WORK
    with ThreadPoolExecutor(6) as pool:
        for i, k in pending().items():
            urls = [
                s
                for s in read(OUT / "inventory.json")["windows"][k]
                if any(
                    a in s for a in ("/UT_Northern_QL2_2018/", "/UT_Central_QL2_2018/")
                )
            ]
            if not urls:
                continue
            folder = WORK / str(i)
            if (folder / "result").exists():
                continue
            p = g[k]
            mosaic.acquire(i, p, urls, pool)
            meta = read(folder / "block.info")
            print(i, meta["missing"], flush=True)
            if meta["missing"]:
                continue
            z = np.load(folder / "block.npy", mmap_mode="r")
            x, _, _, y = meta["bounds"]
            t = rasterio.transform.from_origin(x, y, 1, 1)
            r = nw.measure(folder, k, sh.make_valid(transform(inv, p)), z, t, roads(p))
            assert r["fit"] == read(D / "cards.json")[k]["fit"]
            save(folder / "result", r)
            print(k, r.get("assessment"), r.get("return_m"), flush=True)


if __name__ == "__main__":
    run()
