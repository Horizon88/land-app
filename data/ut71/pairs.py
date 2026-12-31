"""Retain singles while checking an improved return or additional capacity."""

from measure import *
from extensions import basis


def proposals():
    geo = load(W / "blocks.gz")
    options = load(W / "extensions.gz")
    seen = set()
    for i, k in targets():
        if not (W / str(i) / "result").exists():
            continue
        c, root = k.split("|")
        candidates = []
        for label, r in options.items():
            county, pids = label.split("|")
            keys = pids.split("+")
            if county != c or root not in keys or len(keys) > 3 or "proxy_m" not in r:
                continue
            if c in ("Cache", "Weber"):
                if not (W / "records").exists():
                    continue
                records = read(W / "records")["counties"][c]["lots"]
                if basis(keys, records) != "same_owner":
                    continue
            candidates.append((label, r))
        if not candidates:
            continue
        label, row = min(
            candidates,
            key=lambda entry: (
                -entry[1]["proxy_m"],
                entry[0].count("+"),
                -entry[1]["vertical_m"],
            ),
        )
        if label in seen:
            continue
        seen.add(label)
        g = sh.union_all(
            [
                sh.geometry.shape(geo[c + "|" + pid])
                for pid in label.split("|")[1].split("+")
            ]
        )
        yield 100 + i, label, g, row


def run():
    with ThreadPoolExecutor(6) as pool:
        for i, k, p, row in proposals():
            folder = W / str(i)
            if (folder / "result").exists():
                continue
            path = W / f"{i}.tiles"
            if not path.exists():
                d = get(
                    PRODUCTS,
                    params=dict(
                        datasets="Digital Elevation Model (DEM) 1 meter",
                        bbox=",".join(map(str, transform(inv, p.buffer(10)).bounds)),
                        max=500,
                        outputFormat="JSON",
                    ),
                ).json()
                assert not d["errors"] and d["total"] == len(d["items"])
                save(
                    path,
                    sorted(
                        {
                            v["downloadURL"]
                            for v in d["items"]
                            if "_1M_12_" in v["downloadURL"]
                        }
                    ),
                )
            acquire(i, p, read(path), pool)
            meta = read(folder / "block.info")
            if meta["missing"]:
                continue
            z = np.load(folder / "block.npy", mmap_mode="r")
            x, _, _, y = meta["bounds"]
            t = rasterio.transform.from_origin(x, y, 1, 1)
            r = nw.measure(folder, k, sh.make_valid(transform(inv, p)), z, t, roads(p))
            assert r["fit"] == row["fit"]
            save(folder / "result", r)
            print(i, k, r.get("return_m"), r.get("assessment"), flush=True)


if __name__ == "__main__":
    run()
